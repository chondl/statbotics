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

import re
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

import src.constants as constants
from src import clock, failures
from src.data import trailing
from src.data.locations import FIRST_PLACES_YEAR
from src.site import events_order_publish, home, records_files, records_publish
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


def same_season(objs: objs_type, prev_objs: Optional[objs_type]) -> bool:
    """Whether no object of the season changed since ``prev_objs``."""
    return prev_objs is not None and all(
        nan_safe_eq(list(objs[i].values()) if i else objs[0], list(prev_objs[i].values()) if i else prev_objs[0])
        for i in range(5)
    )


def render_trailing(year: int, objs: objs_type, teams: List[Team], prev_objs: Optional[objs_type], out: storage.Rendered) -> None:
    """A trailing live season's files, as its trailing publish renders them, when any of
    its objects changed."""
    if same_season(objs, prev_objs):
        return
    storage.render_site_blobs(year, objs, teams, live=True, out=out)


# --- the fixed-name files and events/all ----------------------------------------------
#
# What the tick's publish writes beside the files its index names, from the same objects
# (src/data/main.py publish_curr_year and the trailing publish): the home files
# (src/site/home.py publish_home, current season), each live season's record files and,
# once the All time pair is started, its two files (src/site/records_publish.py), each
# live season's Events order files (src/site/events_order_publish.py), and events/all
# (every season's events, past ones from the copy). Fixed-name files are written at their
# own address (``site_store.mirror_put``), outside the index, and purged when written.

HOME_PATHS = [home.LISTING, home.LIVE]
_FIXED = re.compile(r"^(home/|records/|team_to_events/\d{4}$|event_places/\d{4}$)")


def purge_urls(data_url: str, indexed: bool, live_written: List[str], fixed_written: List[str]) -> List[str]:
    """The addresses a cycle asks the grant to purge: ``manifest.bin`` when the index was
    written, then each live copy written, then each fixed-name file written, all at the data
    address. Each is a file pages read at an address that does not change, with an edge copy
    of 60 s, so the design's lateness counts it as purged when written; the starter purges
    exactly these (``watcher-starter/src/purge.ts``), in requests of at most 100, and the
    shared contract ``tests/data/watcher_grant_contract.json`` holds both sides to them."""
    return (
        ([f"{data_url}/{INDEX_KEY}"] if indexed else [])
        + [f"{data_url}/{site_store.live_key(p)}" for p in live_written]
        + [f"{data_url}/{site_store.r2_key(p)}" for p in fixed_written]
    )


def is_fixed(path: str) -> bool:
    """A fixed-name prepared file: written at its own address, not named by the index."""
    return _FIXED.match(path) is not None


def fixed_cache(path: str) -> str:
    if path.startswith("home/"):
        return home.HOME_CACHE
    if path.startswith("records/"):
        return records_publish.RECORDS_CACHE
    return events_order_publish.EVENTS_ORDER_CACHE


@dataclass
class Inputs:
    """What a cycle renders from beside the season's own objects: the published teams (after
    post_process and the prune), the teams last rendered, the past seasons, the past team
    years by team, every live season's objects and each live season's EPA seed."""

    teams: List[Team]
    prev_teams: Optional[List[Team]]
    past: Any
    past_by_team: Dict[int, List[TeamYear]]
    live: Dict[int, objs_type]
    seeds: Dict[int, Dict[int, Dict[int, TeamYear]]]


def all_events(past: Any, live: Dict[int, objs_type]) -> List[Any]:
    """Every season's events in the tables' order: past seasons as copied, then each live
    season's in its table's order (``parquet.build_parquet``: the objects' order)."""
    out = list(past.events)
    for year in sorted(live):
        out += list(live[year][2].values())
    return out


def home_files(objs: objs_type, teams: List[Team], stored: Dict[str, Any], prev_season: Dict[str, Any]) -> Dict[str, Any]:
    """The two home files as ``home.publish_home`` writes them over ``stored`` (the files as
    last written): the listing with its ``changed_at`` kept while it is unchanged, the live
    file with ``checked_at`` now and ``changed_at`` kept while its events are unchanged."""
    import orjson

    now = clock.now()
    stamp = now.isoformat()
    starts = [e.start_date for e in objs[2].values()]
    last = prev_season if not starts or now.date().isoformat() < min(starts) else None
    listing = home.build_listing(objs, teams, now.date(), None, lambda y: last)
    events = home.build_live_events(objs, list(listing["events"]))
    old_listing = stored.get(home.LISTING)
    old_body = dict(old_listing or {})
    old_body.pop("changed_at", None)
    if old_listing is None or old_body != orjson.loads(orjson.dumps(listing)):
        listing_out = {"year": listing["year"], "changed_at": stamp, **listing}
    else:
        listing_out = old_listing
    old_live = stored.get(home.LIVE)
    same = old_live is not None and old_live.get("events") == orjson.loads(orjson.dumps(events))
    live = {
        "year": listing["year"],
        "changed_at": old_live.get("changed_at") if same and old_live else stamp,
        "checked_at": stamp,
        "events": events,
        "unsettled": listing["unsettled"],
    }
    return {home.LISTING: listing_out, home.LIVE: live}


def render_fixed(
    year: int, objs: objs_type, prev_objs: Optional[objs_type], inputs: Inputs, stored: Dict[str, Any],
    summaries: Dict[int, Any], out: storage.Rendered,
) -> None:
    """The season's fixed-name files and, for the current season, events/all and the home
    files, into ``out``; each live season's record summary into ``summaries``."""
    changed = not same_season(objs, prev_objs)
    if year == constants.CURR_YEAR:
        # Both small, and the live home file changes at every publish (``checked_at``).
        out.one("events/all", lambda: storage._read_all_events(all_events(inputs.past, inputs.live)))

        def home_now() -> Dict[str, Any]:
            built = home_files(objs, inputs.teams, stored, inputs.past.prev_season)
            stored.update(built)
            return built

        out.many(HOME_PATHS, home_now)
    if changed:
        names = records_files.paths(year) + [records_files.summary_key(year)]
        out.many(names, lambda: records_files.season_files(objs, True, inputs.seeds[year]))
        if records_files.summary_key(year) in out.files:
            summaries[year] = orjson_loads(out.files.pop(records_files.summary_key(year)))
        out.one(events_order_publish.team_to_events_path(year), lambda: events_order_publish.team_to_events_file(objs, True))
        if year >= FIRST_PLACES_YEAR:
            out.one(events_order_publish.event_places_path(year), lambda: events_order_publish.event_places_file(objs, True))
    if inputs.past.all_time_started and year == constants.CURR_YEAR:
        held = {**inputs.past.summaries, **summaries}
        by_num = {t.team: t for t in inputs.teams}

        def all_time() -> Dict[str, Any]:
            missing = [y for y in records_publish.seasons() if y not in held]
            if missing:
                raise records_publish.SeasonsMissing(f"no team records for seasons {missing}")
            live = [y for y in held if trailing.is_live_year(y)]
            return records_files.all_time_files([held[y] for y in records_publish.seasons()], by_num, live)

        out.many(records_files.ALL_TIME_PATHS, all_time)


def render_whole(year: int, inputs: Inputs, summaries: Dict[int, Any]) -> storage.Rendered:
    """Every prepared file of ``year`` rendered from nothing published (the nightly pass);
    ``summaries`` gathers the live seasons' record summaries, rendered oldest first."""
    out = storage.Rendered(Manifest())
    objs = inputs.live[year]
    if year == constants.CURR_YEAR:
        others = [o for y, o in sorted(inputs.live.items()) if y != year]
        upcoming = other_upcoming(others[0] if others else None, clock.now().timestamp())
        render_current(year, objs, inputs.teams, inputs.past_by_team, None, None, {}, upcoming, out)
    else:
        render_trailing(year, objs, inputs.teams, None, out)
    render_fixed(year, objs, None, inputs, {}, summaries, out)
    return out


def fixed_paths(year: int) -> List[str]:
    """Every fixed-name file a cycle of ``year`` may write."""
    out = records_files.paths(year) + events_order_publish.paths(year)
    if year == constants.CURR_YEAR:
        out += HOME_PATHS + list(records_files.ALL_TIME_PATHS)
    return out


def orjson_loads(data: bytes) -> Any:
    import zlib

    import orjson

    return orjson.loads(zlib.decompress(data))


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
        # fixed-name path -> the content digest at its address (the published state)
        self.fixed: Dict[str, str] = {}
        # The home files as last written (home_files keeps their stamps from them).
        self.home_stored: Dict[str, Any] = {}
        # Each live season's record summary, for the All time pair.
        self.summaries: Dict[int, Any] = {}
        self.lost = False
        self.files_written = 0
        self.class_a = 0

    def load(self, years: Optional[List[int]] = None) -> None:
        """The private manifest object and the fixed-name files of the live seasons
        (``years``), read at the start and again at a handover."""
        got = self.store.read(manifest_key(constants.CURR_YEAR))
        fixed: Dict[str, bytes] = {}
        for year in years or [constants.CURR_YEAR]:
            for path in fixed_paths(year):
                data = site_store.mirror_get(path)
                if data is not None:
                    fixed[path] = data
        with self._lock:
            if got is None:
                self.manifest, self.manifest_etag = Manifest(), None
            else:
                self.manifest, self.manifest_etag = Manifest.from_json(got.body), got.etag
            self.planned = {p: self.manifest.hash_for(p) or "" for p in self.manifest.blobs}
            self.fixed = {p: content_hash(d) for p, d in fixed.items()}
            self.planned.update(self.fixed)
            self.home_stored = {p: orjson_loads(fixed[p]) for p in HOME_PATHS if p in fixed}

    def published(self) -> Dict[str, str]:
        with self._lock:
            return dict(self.manifest.blobs)

    def rendered(self) -> storage.Rendered:
        with self._lock:
            return storage.Rendered(deepcopy(self.manifest))

    def render(self, year: int, prev_objs: Optional[objs_type], inputs: Inputs) -> Dict[str, bytes]:
        """The season's files whose objects changed (every file when ``prev_objs`` is
        None), its fixed-name files, and for the current season events/all and the home
        files: those whose content differs from the one last handed over."""
        out = self.rendered()
        objs = inputs.live[year]
        if year == constants.CURR_YEAR:
            others = [o for y, o in sorted(inputs.live.items()) if y != year]
            upcoming = other_upcoming(others[0] if others else None, clock.now().timestamp())
            render_current(
                year, objs, inputs.teams, inputs.past_by_team, prev_objs, inputs.prev_teams,
                self.published(), upcoming, out,
            )
        else:
            render_trailing(year, objs, inputs.teams, prev_objs, out)
        render_fixed(year, objs, prev_objs, inputs, self.home_stored, self.summaries, out)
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
        fixed = {p: d for p, d in batch.items.items() if is_fixed(p)}
        files: Dict[str, bytes] = {p: d for p, d in batch.items.items() if not is_fixed(p)}
        with self._lock:
            prev = deepcopy(self.manifest)
        plan = plan_uploads(files, prev, clock.now().isoformat())
        logical_of = {key: logical for logical, key in plan.blob_updates.items()}
        jobs = {key: (key, data, site_store.IMMUTABLE_CACHE) for key, data in plan.uploads.items()}
        jobs.update({path: (path, data, fixed_cache(path)) for path, data in fixed.items()})
        logical_of.update({path: path for path in fixed})
        failed: Set[str] = set()
        with ThreadPoolExecutor(max_workers=site_store.COPY_WORKERS) as pool:
            futures = {key: pool.submit(site_store.mirror_put, *job) for key, job in jobs.items()}
        for key, future in futures.items():
            error = future.exception()
            if error is None:
                continue
            if not isinstance(error, site_store.MirrorWriteError):
                raise error
            # The mirror's own tries are spent: the file is recorded and left out of the
            # index (a fixed-name file keeps its last copy); pages keep its last version
            # until the next cycle writes it.
            record("write-failed", logical_of[key])
            failed.add(logical_of[key])
        for logical in failed:
            plan.blob_updates.pop(logical, None)
        written_keys = [k for k in jobs if logical_of[k] not in failed]
        uploaded = len(written_keys)
        failures.count("files_written", uploaded)
        failures.count("bytes_written", sum(len(jobs[k][1]) for k in written_keys))
        fixed_written = sorted(p for p in fixed if p not in failed)
        with self._lock:
            for p in fixed_written:
                self.fixed[p] = content_hash(fixed[p])
        live_written: List[str] = []
        indexed = bool(files)
        if indexed:
            new = deepcopy(prev)
            plan.apply(new)
            new.cycle = clock.now().isoformat()
            now_ms = clock.now_ms()
            bucket = R2Read()
            before_live = site_store.desired_live_copies(
                prev.blobs, site_store._live_events(prev, now_ms, bucket), constants.CURR_YEAR, now_ms
            ) if prev.blobs else {}
            if not self._index(new, bucket):
                return self._settle(batch, set(fixed_written), set(files) | failed, {"purged": False, "class_a": uploaded})
            after_live = site_store.desired_live_copies(
                new.blobs, site_store._live_events(new, now_ms, bucket), constants.CURR_YEAR, now_ms
            )
            if not self._keep_manifest(new):
                return self._settle(batch, set(fixed_written), set(files) | failed, {"purged": False, "class_a": uploaded})
            live_written = sorted(
                {p for p, key in after_live.items() if before_live.get(p) != key} | (set(before_live) - set(after_live))
            )
        written = {p for p in batch.items if p not in failed}
        extra: Dict[str, Any] = {
            "class_a": uploaded + (1 + len(live_written) if indexed else 0),
            "live": live_written,
            "purged": None,
        }
        if self.grant.purges and self.data_url is not None and (indexed or fixed_written):
            urls = purge_urls(self.data_url, indexed, live_written, fixed_written)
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
                    published = self.fixed.get(path) if is_fixed(path) else self.manifest.hash_for(path)
                    self.planned[path] = published or ""
            self.files_written += len(written)
            self.class_a += int(extra.get("class_a", 0))
        return Outcome(batch=batch, written=written, failed=failed, done_ms=clock.now_ms(), extra=extra)
