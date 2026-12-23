"""The watcher's prepared files (the details, "Writing", "Prepared files", "The purge").

**Rendering by input digest.** A file is rendered when an object it is built from
changed since the cycle before, by the renderers the tick's publish calls and the same
rule as its change gate (`storage.write_objs`): ``teams/all`` from the teams; the
current season's team lists and parts, ``events/{year}``, ``team_to_events``, each
``event/{key}``, each ``team/{num}`` (`storage._team_render_set`), the Noteworthy file
and the four Upcoming files (which follow the clock, and are rendered every cycle). A
trailing live season's files are rendered as its trailing publish renders them
(`storage.render_site_blobs(..., live=True)`), when any of its objects changed. Given no
earlier objects, every file is rendered (the rebuild, and the comparison with the tick's
whole-season publish). A file whose builder raises keeps its last copy and is
``render-failed``, as built (`storage.Rendered`).

**Writing.** A rendered file whose content differs from the one last handed over goes to
the files writer. A batch of files is uploaded through `site_store.mirror_put` (32 at a
time), then the index is written (`site_store.publish_index`: the team parts,
``manifest.bin``, then the live copies), then the manifest object is kept in the private
bucket (``watcher/{year}/manifest.json``), conditional on the ETag last written: a
conflict there is ``watcher-lease-lost``, never re-read and re-applied. Then the fixed
addresses written (``manifest.bin`` and the live copies whose version changed) are
purged through the grant. A file whose upload failed is ``write-failed`` naming it (the
mirror's own tries as built); the index is not written for it, and its digest goes back
to the one published, so the next cycle writes it.
"""

import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from typing import Any, Dict, List, Optional, Set, Tuple

import src.constants as constants
from src import clock, failures
from src.data.utils import nan_safe_eq, objs_type
from src.db.models import Team, TeamYear
from src.google import site_store, storage
from src.google.publish import Manifest, content_hash, plan_uploads
from src.google.store_calls import record
from src.google.team_parts import TEAM_PART_STARTS
from src.site.event import _read_event, _read_events, _read_team_to_events
from src.site.home import _places
from src.site.noteworthy import render_noteworthy, render_upcoming, upcoming_events
from src.site.team import _read_all_teams, _read_team
from src.watcher.writers import Batch, Outcome

# The live copies and the index are fixed addresses with an edge lifetime: what a cycle
# writes of them is purged.
INDEX_KEY = site_store.INDEX_KEY


def manifest_key(year: int) -> str:
    return f"watcher/{year}/manifest.json"


class R2Read:
    """The reads `site_store.publish_index` makes of the files it names (the live years'
    event lists), from the site bucket in R2: the watcher holds no Google bucket."""

    class _Blob:
        def __init__(self, key: str) -> None:
            self.key = key

        def download_as_bytes(self) -> bytes:
            data = site_store.mirror_get(self.key)
            if data is None:
                raise FileNotFoundError(f"R2 holds no {self.key}")
            return data

    def blob(self, key: str) -> "R2Read._Blob":
        return R2Read._Blob(key)


def season_paths(year: int) -> List[str]:
    return [f"team_years/{year}", f"team_years/{year}.limit=100.metric=epa"] + [
        f"team_years/{year}.part={s}" for s in TEAM_PART_STARTS
    ]


def _by(items: List[Any], attr: str) -> Dict[Any, List[Any]]:
    out: Dict[Any, List[Any]] = defaultdict(list)
    for x in items:
        out[getattr(x, attr)].append(x)
    return out


def render_current(
    year: int,
    objs: objs_type,
    teams: List[Team],
    past_by_team: Dict[int, List[TeamYear]],
    prev_objs: Optional[objs_type],
    prev_teams: Optional[List[Team]],
    published: Dict[str, str],
    others: List[Tuple[Dict[str, Any], str]],
    out: storage.Rendered,
) -> None:
    """The current season's files whose objects changed since ``prev_objs`` (every file
    when it is None), into ``out``."""
    year_obj = objs[0]
    team_years = list(objs[1].values())
    events = list(objs[2].values())
    team_events = list(objs[3].values())
    whole = prev_objs is None

    def changed(i: int) -> bool:
        if whole:
            return True
        if i == 0:
            return not nan_safe_eq(objs[0], prev_objs[0])  # type: ignore[index]
        return not nan_safe_eq(list(objs[i].values()), list(prev_objs[i].values()))  # type: ignore[index]

    if whole or prev_teams is None or not nan_safe_eq(teams, prev_teams):
        out.one("teams/all", lambda: _read_all_teams(teams))
    if changed(1) or changed(2) or changed(3) or changed(0):
        out.many(
            season_paths(year),
            lambda: storage.season_lists(year, year_obj, team_years, events, team_events),
        )
    if changed(2) or changed(0):
        out.one(f"events/{year}", lambda: _read_events(year_obj, events, place=_places(year)))
    if changed(2) or changed(3) or changed(0):
        out.one("team_to_events", lambda: _read_team_to_events(year_obj, events, team_events))

    matches_by_event = _by(list(objs[4].values()), "event")
    tes_by_event = _by(team_events, "event")
    prev_events = {} if whole else prev_objs[2]  # type: ignore[index]
    prev_matches = defaultdict(list) if whole else _by(list(prev_objs[4].values()), "event")  # type: ignore[index]
    prev_tes = defaultdict(list) if whole else _by(list(prev_objs[3].values()), "event")  # type: ignore[index]
    year_changed = changed(0)
    for event in events:
        path = f"event/{event.key}"
        if (
            whole
            or year_changed
            or path not in published
            or path in out.retry
            or not nan_safe_eq(event, prev_events.get(event.pk()))
            or not nan_safe_eq(matches_by_event[event.key], prev_matches[event.key])
            or not nan_safe_eq(tes_by_event[event.key], prev_tes[event.key])
        ):
            out.one(
                path,
                lambda event=event: _read_event(
                    year_obj, event, matches_by_event.get(event.key, []), tes_by_event.get(event.key, [])
                ),
            )

    curr_ty = {ty.team: ty for ty in team_years}
    orig_ty = None if whole else {ty.team: ty for ty in prev_objs[1].values()}  # type: ignore[index]
    teams_by_num = {t.team: t for t in teams}
    orig_teams = None if whole or prev_teams is None else {t.team: t for t in prev_teams}
    nums = storage._team_render_set(curr_ty, orig_ty, teams_by_num, orig_teams, published) | {
        int(p[len("team/") :]) for p in out.retry if p.startswith("team/") and p.count("/") == 1
    }
    for num in sorted(nums):
        team_obj = teams_by_num.get(num)
        if team_obj is None:
            continue
        years = list(past_by_team.get(num, [])) + ([curr_ty[num]] if num in curr_ty else [])
        out.one(f"team/{num}", lambda team_obj=team_obj, years=years: _read_team(team_obj, years))

    if changed(4) or changed(2) or changed(0):
        out.one(f"noteworthy_matches/{year}", lambda: render_noteworthy(objs, live=True))
    now_s = clock.now().timestamp()
    out.many(
        list(storage.UPCOMING_PATHS.values()),
        lambda: {storage.UPCOMING_PATHS[m]: rows for m, rows in render_upcoming(objs, now_s, others).items()},
    )


def other_upcoming(objs: Optional[objs_type], now_s: float) -> List[Tuple[Dict[str, Any], str]]:
    """The other live season's upcoming matches for the Upcoming files, as its event files
    hold them, from the watcher's own objects of it (the tick reads its published files)."""
    if objs is None:
        return []
    year_obj = objs[0]
    events = list(objs[2].values())
    rows = _read_events(year_obj, events)["events"]
    matches_by_event = _by(list(objs[4].values()), "event")
    tes_by_event = _by(list(objs[3].values()), "event")
    by_key = {e.key: e for e in events}
    out: List[Tuple[Dict[str, Any], str]] = []
    for key in upcoming_events(rows, now_s):
        page = _read_event(year_obj, by_key[key], matches_by_event.get(key, []), tes_by_event.get(key, []))
        out += [(m, page["event"]["name"]) for m in page["matches"]]
    return out


def render_trailing(year: int, objs: objs_type, teams: List[Team], prev_objs: Optional[objs_type], out: storage.Rendered) -> None:
    """A trailing live season's files, as its trailing publish renders them, when any of
    its objects changed."""
    if prev_objs is not None and all(
        nan_safe_eq(list(objs[i].values()) if i else objs[0], list(prev_objs[i].values()) if i else prev_objs[0])
        for i in range(5)
    ):
        return
    storage.render_site_blobs(year, objs, teams, live=True, out=out)


class Files:
    def __init__(self, store: Any, grant: Any, data_url: Optional[str]) -> None:
        self.store = store
        self.grant = grant
        self.data_url = data_url.rstrip("/") if data_url else None
        self._lock = threading.Lock()
        self.manifest = Manifest()
        self.manifest_etag: Optional[str] = None
        # logical path -> the content digest last handed over (planned) and published
        self.planned: Dict[str, str] = {}
        self.lost = False
        self.files_written = 0
        self.class_a = 0

    def load(self) -> None:
        """The private manifest object, read at the start and again at a handover."""
        got = self.store.read(manifest_key(constants.CURR_YEAR))
        with self._lock:
            if got is None:
                self.manifest, self.manifest_etag = Manifest(), None
            else:
                self.manifest, self.manifest_etag = Manifest.from_json(got.body), got.etag
            self.planned = {p: self.manifest.hash_for(p) or "" for p in self.manifest.blobs}

    def published(self) -> Dict[str, str]:
        with self._lock:
            return dict(self.manifest.blobs)

    def rendered(self) -> storage.Rendered:
        with self._lock:
            return storage.Rendered(deepcopy(self.manifest))

    def render(
        self,
        year: int,
        objs: objs_type,
        teams: List[Team],
        prev_objs: Optional[objs_type],
        prev_teams: Optional[List[Team]],
        past_by_team: Dict[int, List[TeamYear]],
        other_objs: Optional[objs_type],
    ) -> Dict[str, bytes]:
        """The season's files whose objects changed (every file when ``prev_objs`` is
        None), those whose content differs from the one last handed over."""
        out = self.rendered()
        if year == constants.CURR_YEAR:
            others = other_upcoming(other_objs, clock.now().timestamp())
            render_current(year, objs, teams, past_by_team, prev_objs, prev_teams, self.published(), others, out)
        else:
            render_trailing(year, objs, teams, prev_objs, out)
        return self.changed(out)

    def changed(self, out: storage.Rendered) -> Dict[str, bytes]:
        """The rendered files whose content differs from the one last handed over."""
        changed: Dict[str, bytes] = {}
        out.clear_built()
        with self._lock:
            for path, data in out.files.items():
                digest = content_hash(data)
                if self.planned.get(path) != digest:
                    changed[path] = data
                    self.planned[path] = digest
        return changed

    def digests(self) -> Dict[str, str]:
        with self._lock:
            return dict(self.planned)

    def write(self, batch: Batch) -> Outcome:
        """Upload the batch's files, then the index, the manifest object and the purge
        (the writer's thread)."""
        files: Dict[str, bytes] = batch.items
        with self._lock:
            prev = deepcopy(self.manifest)
        plan = plan_uploads(files, prev, clock.now().isoformat())
        logical_of = {key: logical for logical, key in plan.blob_updates.items()}
        failed: Set[str] = set()
        with ThreadPoolExecutor(max_workers=site_store.COPY_WORKERS) as pool:
            futures = {
                key: pool.submit(site_store.mirror_put, key, data, site_store.IMMUTABLE_CACHE)
                for key, data in plan.uploads.items()
            }
        for key, future in futures.items():
            error = future.exception()
            if error is None:
                continue
            if not isinstance(error, site_store.MirrorWriteError):
                raise error
            # The mirror's own tries are spent: the file is recorded and left out of the
            # index; pages keep its last version until the next cycle writes it.
            record("write-failed", logical_of[key])
            failed.add(logical_of[key])
        for logical in failed:
            plan.blob_updates.pop(logical)
        uploaded = len(plan.uploads) - len(failed)
        failures.count("files_written", uploaded)
        failures.count("bytes_written", sum(len(d) for k, d in plan.uploads.items() if logical_of[k] not in failed))
        new = deepcopy(prev)
        plan.apply(new)
        new.cycle = clock.now().isoformat()
        now_ms = clock.now_ms()
        bucket = R2Read()
        before_live = site_store.desired_live_copies(
            prev.blobs, site_store._live_events(prev, now_ms, bucket), constants.CURR_YEAR, now_ms
        ) if prev.blobs else {}
        if not self._index(new, bucket):
            return self._settle(batch, set(), set(files), {"purged": False, "class_a": uploaded})
        after_live = site_store.desired_live_copies(
            new.blobs, site_store._live_events(new, now_ms, bucket), constants.CURR_YEAR, now_ms
        )
        if not self._keep_manifest(new):
            return self._settle(batch, set(), set(files), {"purged": False, "class_a": uploaded})
        live_written = sorted(
            {p for p, key in after_live.items() if before_live.get(p) != key} | (set(before_live) - set(after_live))
        )
        written = {p for p in files if p not in failed}
        extra: Dict[str, Any] = {
            "class_a": uploaded + 1 + len(live_written),
            "live": live_written,
            "purged": None,
        }
        if self.grant.purges and self.data_url is not None:
            urls = [f"{self.data_url}/{INDEX_KEY}"] + [
                f"{self.data_url}/{site_store.live_key(p)}" for p in live_written
            ]
            extra["urls"] = urls
            extra["purged"] = self.grant.purge(urls) == 200
        return self._settle(batch, written, failed, extra)

    def _index(self, manifest: Manifest, bucket: R2Read) -> bool:
        try:
            site_store.publish_index(manifest, bucket=bucket)
        except site_store.MirrorWriteError as e:
            # Recorded by publish_index (write-failed with its key, or live-copy-behind);
            # nothing of the batch is named by an index, so the next cycle writes it all
            # again (the design, "Failures stay visible"; kept, allowed_fallbacks.json).
            print(f"WATCHER FILES: index not written: {e}")
            return False
        return True

    def _keep_manifest(self, manifest: Manifest) -> bool:
        key = manifest_key(constants.CURR_YEAR)
        try:
            etag = self.store.write(key, manifest.to_json().encode("utf-8"), self.manifest_etag)
        except self.store.StoreConflict:
            # Another writer kept the manifest object since this watcher last did: its
            # right is gone. Never re-read and re-applied (the details, "The write
            # right"); the watcher stops writing (kept, allowed_fallbacks.json).
            failures.current().fail("watcher-lease-lost", "watcher/manifest")
            self.lost = True
            return False
        with self._lock:
            self.manifest, self.manifest_etag = manifest, etag
        return True

    def _settle(self, batch: Batch, written: Set[str], failed: Set[str], extra: Dict[str, Any]) -> Outcome:
        with self._lock:
            for path in failed:
                data = batch.items[path]
                if self.planned.get(path) == content_hash(data):
                    self.planned[path] = self.manifest.hash_for(path) or ""
            self.files_written += len(written)
            self.class_a += int(extra.get("class_a", 0))
        return Outcome(batch=batch, written=written, failed=failed, done_ms=clock.now_ms(), extra=extra)
