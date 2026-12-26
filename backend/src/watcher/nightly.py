"""The nightly pass (the design, "The nightly pass"; the details, "The nightly pass").

`check` takes the answers the watcher froze (``watcher/{year}/frozen.json.zst``) and the
digests of every row and file it computed for them, computes each live season whole from
the same answers with the tick's own steps, builds every row and renders every file, and
compares: each table or file that differs is ``watcher-differs`` naming it, the season
figures file and the team figures parts among them (rendered by the same renderers under
the same ``SEASON_WIDE_FIELDS``). The four Upcoming files are left out of the comparison:
they follow the clock of their render.

`new_answers` then asks TBA afresh, without condition, for every event of each live
season, and gives each path whose body differs from the frozen answer with its digest:
a change for the watcher, no failure.

`tables` writes each season's tables (Parquet, as `src/google/parquet.py` builds them)
to ``watcher/parquet/{year}/{table}.parquet``.

The jobs that leave Google at the writer switch (the watcher-in-production design, "Where
Google's jobs go"; its details, "Where each job goes") run here too, after the check:

- `health`: the health checks (`src/data/invariants.py`) over each live season the check
  computed whole, recorded in the pass's own run (``health-check-failed`` naming the season,
  ``health-check-noted`` per event), daily rather than every cycle: the checks find faults in
  TBA's data, whose repair is a person's.
- `keep_frozen` and `keep_index`: the frozen answers the check compared, kept under the
  night's date (``watcher/{year}/frozen/{date}.json.zst``), and the watcher's manifest object
  (``watcher/index/{date}.json``), which the removal at G1 reads for an index at least 7 days
  old. Both kept, as everything is kept at first.
- `icons`: the live seasons' icon files and icon sheets, as the icon update writes them
  (`src/data/avatars.py`, `src/google/icons.py`), its state in the private bucket
  (``watcher/avatars/{year}``, ``watcher/avatars/last_full``, the bytes the adoption copies
  from ``state/avatars/``) and its files in R2 only.
- the recheck of one past season (`src/watcher/sweep.py`), which queues a past-season run
  for a season TBA changed.

`run_pass` is the whole pass, in that order, the report to the grant before the icons and
the recheck so that the watcher's repairs never wait on them. Over a recorded match day (the
rehearsal's stand-in, `recorded_match_day`) the icons and the recheck are left out: their
paths are outside every match day's recording.
"""

import base64
import hashlib
import json
import zlib
from dataclasses import dataclass, field
from datetime import date as Date
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import orjson
import zstandard

from src import failures, settings
from src.data import avatars
from src.data import invariants as invariants_mod
from src.data.utils import objs_type
from src.db.models import Team
from src.google import icons as icons_mod
from src.google import parquet, site_store, storage
from src.google.publish import content_hash
from src.google.store_calls import subject_of
from src.google.year_path import year_from_path
from src.row_store import record, send
from src.watcher import asking, files as files_mod, season
from src.watcher import grant as grant_mod
from src.watcher import sweep as sweep_mod
from src.watcher.answers import Answers, Held, body_sha
from src.watcher.asking import Ask
from src.watcher.past import Past, live_years
from src.watcher.rows import names
from src.watcher.watcher import frozen_key

AVATARS_PREFIX = "watcher/avatars/"
LAST_FULL_KEY = AVATARS_PREFIX + "last_full"
# A full fetch of a season's avatars, every answer asked without its ETag, when the last one
# is this many nights old (TBA's ETags are not content fingerprints; `avatars.FULL_FETCH_EVERY`).
FULL_FETCH_DAYS = avatars.FULL_FETCH_EVERY.days


@dataclass
class Frozen:
    year: int
    cycle: int
    answers: Dict[str, str]
    rows: Dict[str, str]
    files: Dict[str, str]
    raw: bytes = b""  # the object's bytes as read, kept under the night's date


@dataclass
class Result:
    differs: List[str] = field(default_factory=list)
    changed: Dict[str, str] = field(default_factory=dict)
    frozen: List[Frozen] = field(default_factory=list)  # what the check compared


def read_frozen(store: Any, year: int) -> Frozen:
    got = store.read(frozen_key(year))
    if got is None:
        raise FileNotFoundError(f"{frozen_key(year)} is absent: the watcher has frozen nothing for {year}")
    body = json.loads(zstandard.ZstdDecompressor().decompress(got.body))
    return Frozen(
        year=body["year"], cycle=body["cycle"], answers=body["answers"], rows=body["rows"], files=body["files"],
        raw=got.body,
    )


def held_answers(frozen: List[Frozen]) -> Answers:
    answers = Answers()
    for f in frozen:
        for path, text in f.answers.items():
            raw = text.encode("utf-8")
            answers.held[path] = Held(data=json.loads(text), raw=raw, etag=None, sha=body_sha(raw), seen_ms=0)
    return answers


def whole(year: int, objs: objs_type, teams: Optional[List[Team]]) -> Dict[str, str]:
    """``table/key`` -> hash of every row of the season, built whole."""
    tables = names(year, teams)
    empty = {t: record.Held(rows={}, inputs={}) for t in tables}
    plan = send.plan_publish(year, objs, teams, tables, empty)
    out: Dict[str, str] = {}
    for table, tp in plan.items():
        for k, row in tp.build(sorted(tp.keys)).items():
            out[f"{table}/{k}"] = row.h
    return out


def published_files(years: List[int]) -> Dict[str, str]:
    """What is published, path -> content digest, as pages read it: each file the index in
    the site bucket names (``manifest.bin`` and its team parts; a versioned key carries its
    content's digest) and each fixed-name file of ``years`` as the bucket holds it."""
    import json
    import zlib

    from src.google import site_store
    from src.google.publish import Manifest

    raw = site_store.read_index()
    if raw is None:
        raise FileNotFoundError(f"the site bucket holds no {site_store.INDEX_KEY}: nothing is published")
    index = json.loads(zlib.decompress(raw))
    blobs: Dict[str, str] = dict(index["blobs"])
    for key in index["team_parts"].values():
        part = site_store.mirror_get(key)
        if part is None:
            raise FileNotFoundError(f"the index names {key}, which the site bucket does not hold")
        blobs.update(json.loads(zlib.decompress(part))["blobs"])
    named = Manifest(blobs=blobs)
    out = {p: named.hash_for(p) or "" for p in blobs}
    for year in years:
        for path in files_mod.fixed_paths(year):
            data = site_store.mirror_get(path)
            if data is not None:
                out[path] = content_hash(data)
    return out


def published_rows(year: int, expected: Dict[str, Dict[str, str]], client: Any) -> Set[str]:
    """The tables of ``year`` whose published rows are not ``expected`` (table -> k -> h):
    the row store's count and checksum (``send.check_season``, which records
    ``row-store-differs``), or the last-sent record the watcher wrote."""
    differ = set(send.check_season(year, expected, client))
    for table, rows in expected.items():
        if record.read_held(send.STORE, table, send.season_of(table, year)).rows != rows:
            differ.add(table)
    return differ


def _client() -> Any:
    from src import settings
    from src.row_store.client import RowStoreClient

    return RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), send.STORE)


def check(
    store: Any, years: List[int], curr: int, client: Any = None
) -> Tuple[Result, Dict[int, objs_type], List[Team], Answers]:
    """The comparison on the frozen answers, with what the watcher computed (its frozen
    digests) and with what is published (the files in the site bucket, the row store and
    its last-sent records); the seasons as computed, for `tables`. A file the index still
    names that the season no longer renders (an event TBA dropped) is not compared: the
    tick's publish keeps such an entry too."""
    client = client or _client()
    published = published_files(years)
    frozen = [read_frozen(store, y) for y in years]
    answers = held_answers(frozen)
    past = Past.read(store)
    computed: Dict[int, objs_type] = {}
    season_teams: Dict[int, List[Team]] = {}
    seeds: Dict[int, Any] = {}
    for year in sorted(years):
        live = {y: {ty.team: ty for ty in o[1].values()} for y, o in computed.items()}
        seeds[year] = past.seed(year, live)
        season_teams[year], computed[year] = season.compute_season(year, answers, season.load_teams(answers), seeds[year])
    teams = season.published_teams(season_teams[curr], computed, past)
    result = Result(frozen=frozen)
    # Files that follow the clock of their render: the Upcoming files and the home files'
    # stamps. They are not compared.
    timed = set(storage.UPCOMING_PATHS.values()) | set(files_mod.HOME_PATHS)
    summaries: Dict[int, Any] = {}
    for f in sorted(frozen, key=lambda f: f.year):
        objs = computed[f.year]
        rows = whole(f.year, objs, teams if f.year == curr else None)
        tables: Set[str] = {k.split("/", 1)[0] for k in set(rows) ^ set(f.rows)}
        tables |= {k.split("/", 1)[0] for k in rows if f.rows.get(k) not in (None, rows[k])}
        expected: Dict[str, Dict[str, str]] = {t: {} for t in names(f.year, teams if f.year == curr else None)}
        for k, h in rows.items():
            table, key = k.split("/", 1)
            expected[table][key] = h
        tables |= published_rows(f.year, expected, client)
        for table in sorted(tables):
            subject = send.subject(table, f.year)
            result.differs.append(subject)
            failures.current().fail("watcher-differs", subject)
        inputs = files_mod.Inputs(
            teams=teams if f.year == curr else season_teams[f.year], prev_teams=None, past=past,
            past_by_team=past.by_team(years), live=computed, seeds=seeds,
        )
        out = files_mod.render_whole(f.year, inputs, summaries)
        mine = {p: content_hash(d) for p, d in out.files.items() if p not in timed}
        theirs = {p: d for p, d in f.files.items() if p not in timed and _of(p, f.year, curr)}
        for path in sorted(mine):
            if mine[path] != theirs.get(path) or mine[path] != published.get(path):
                result.differs.append(path)
                failures.current().fail("watcher-differs", subject_of(path))
    return result, computed, teams, answers


def _of(path: str, year: int, curr: int) -> bool:
    """Whether a file is of ``year``'s render (the current season's render holds the
    season-less files). The season of a path is the path grammar's (``year_from_path``),
    which knows every season's family: the trailing season's season figures file and team
    figures parts are compared in its own render."""
    y = year_from_path(path)
    return y == year or (y is None and year == curr)


def new_answers(frozen_answers: Answers, years: List[int], now_ms: int) -> Dict[str, str]:
    """Every event of each live season asked afresh, without condition; the paths whose
    body differs from the frozen answer, with their digests."""
    fresh = Answers()
    # TBA's team list and each season's districts and their team lists, which the cycle
    # does not ask (they change a few times a season): a change reaches the watcher here.
    asks: List[Ask] = [Ask(p, False) for p in season.team_pages()]
    for year in years:
        asks += [Ask(asking.events_path(year), False), Ask(asking.districts_path(year), False)]
        events = frozen_answers.data(asking.events_path(year)) or []
        asks += asking.every_path([e for e in events if isinstance(e, dict) and e.get("key")])
        asks += asking.district_team_asks(frozen_answers.data(asking.districts_path(year)))
    fresh.ask(asks, now_ms)
    out: Dict[str, str] = {}
    for path, held in fresh.held.items():
        before = frozen_answers.held.get(path)
        if before is None or before.sha != held.sha:
            out[path] = held.sha
    return out


def tables(store: Any, computed: Dict[int, objs_type], teams: List[Team]) -> List[str]:
    """Each season's tables to the private bucket; the keys written."""
    written = []
    for year, objs in sorted(computed.items()):
        for logical, data in parquet.build_parquet(year, objs, teams).uploads.items():
            key = "watcher/" + logical
            got = store.read(key)
            store.write(key, data, None if got is None else got.etag)
            written.append(key)
    return written


# --- the health checks -------------------------------------------------------------------


def health(
    computed: Dict[int, objs_type], invariants: Optional[List[Callable[..., Any]]] = None
) -> Dict[int, List[str]]:
    """Every health check (or ``invariants``) over each season computed, recorded in the
    run this thread is in (`invariants.run_invariants`); season -> the checks that failed."""
    return {year: sorted(invariants_mod.run_invariants(objs, year, invariants)) for year, objs in sorted(computed.items())}


# --- the dated copies --------------------------------------------------------------------


def frozen_dated_key(year: int, night: str) -> str:
    return f"watcher/{year}/frozen/{night}.json.zst"


def index_dated_key(night: str) -> str:
    return f"watcher/index/{night}.json"


def _keep(store: Any, key: str, body: bytes) -> bool:
    """``body`` at ``key``; False when the key already holds it. A pass run again the same
    night writes over its earlier copy (over the ETag read)."""
    got = store.read(key)
    if got is not None and got.body == body:
        return False
    store.write(key, body, None if got is None else got.etag)
    return True


def keep_frozen(store: Any, frozen: List[Frozen], night: str) -> List[str]:
    """The frozen answers the check compared, byte for byte, under the night's date; the keys
    written."""
    return [frozen_dated_key(f.year, night) for f in frozen if _keep(store, frozen_dated_key(f.year, night), f.raw)]


def keep_index(store: Any, night: str) -> Optional[str]:
    """The watcher's manifest object under the night's date; the key, or None when the key
    already holds it. An absent manifest object is an error: the adoption writes it at the
    writer switch and every watcher keeps it, so it exists every night after (a watcher
    running or not)."""
    source = files_mod.manifest_key()
    got = store.read(source)
    if got is None:
        raise FileNotFoundError(f"{source} is absent: no watcher has written an index to keep")
    key = index_dated_key(night)
    return key if _keep(store, key, got.body) else None


# --- the icons ---------------------------------------------------------------------------


def avatars_key(year: int) -> str:
    return f"{AVATARS_PREFIX}{year}"


def _read_state(store: Any, key: str) -> Tuple[Any, Optional[str]]:
    """An avatar state object (zlib JSON, as the icon update writes it) and its ETag."""
    got = store.read(key)
    return (None, None) if got is None else (orjson.loads(zlib.decompress(got.body)), got.etag)


def _write_state(store: Any, key: str, data: Any, etag: Optional[str]) -> str:
    return store.write(key, zlib.compress(orjson.dumps(data)), etag)


def _r2_read(what: str, call: Callable[[], Any]) -> Any:
    """A read of the site bucket; one that fails is ``read-failed`` naming ``what``, raised."""
    try:
        return call()
    except Exception:
        failures.current().fail("read-failed", what)
        raise


class _SheetObject:
    """An object of the site bucket as `icons` reads one of Google's (``name``,
    ``md5_hash``, ``time_created``, ``download_as_bytes``)."""

    def __init__(self, name: str, key: str, data: Optional[bytes] = None, created: Optional[datetime] = None) -> None:
        self.name = name
        self._key = key
        self._data = data
        self._created = created

    def download_as_bytes(self) -> bytes:
        if self._data is None:
            data = _r2_read(self.name, lambda: site_store._backend().get(self._key))
            if data is None:
                raise LookupError(f"{self._key} was listed in R2 and then not found")
            self._data = data
        return self._data

    @property
    def md5_hash(self) -> str:
        return base64.b64encode(hashlib.md5(self.download_as_bytes()).digest()).decode("ascii")

    @property
    def time_created(self) -> Optional[datetime]:
        if self._created is None:
            listed = _r2_read(self.name, lambda: site_store._backend().list(self._key))
            self._created = dict(listed).get(self._key)
        return self._created


class _NoCopy:
    """The Google copy `icons` makes after each R2 write: not kept. R2 holds the one copy of
    every icon sheet and index, written by the call just before this one."""

    cache_control: Optional[str] = None

    def upload_from_string(self, data: bytes, content_type: str) -> None:
        return None


class SheetBucket:
    """The bucket `icons.write_sheets`, `sheets_for_seasons_without` and `gc_sheets` take,
    over the site bucket in R2 alone: a sheet index ``icon_sheets/{year}/{start}`` is the R2
    object at its key plus ``.bin``, a sheet image the object at its own key. Each of those
    calls writes and deletes in R2 first (``site_store.mirror_put``, ``put_image``,
    ``delete_images``), so the writes and deletes this bucket is given after them are already
    done (`_NoCopy`, `delete_blobs`)."""

    @staticmethod
    def _key(name: str) -> str:
        return name if name.endswith(icons_mod.SHEET_SUFFIX) else site_store.r2_key(name)

    def get_blob(self, name: str) -> Optional[_SheetObject]:
        key = self._key(name)
        data = _r2_read(name, lambda: site_store._backend().get(key))
        return None if data is None else _SheetObject(name, key, data=data)

    def blob(self, name: str) -> _NoCopy:
        return _NoCopy()

    def list_blobs(self, prefix: str) -> List[_SheetObject]:
        listed = _r2_read(prefix, lambda: site_store._backend().list(prefix))
        out = []
        for key, created in listed:
            name = key[: -len(site_store.SUFFIX)] if key.endswith(site_store.SUFFIX) else key
            out.append(_SheetObject(name, key, created=created))
        return out

    def delete_blobs(self, blobs: List[Any]) -> None:
        return None


LAST_FULL_TRIES = 5


def _record_full_fetch(store: Any, year: int, night: str) -> None:
    """``year``'s full fetch on ``night`` into ``watcher/avatars/last_full``, read just before
    and written over the ETag read: a past-season run and a nightly pass may each record a
    season's at once (each its own season), so a write that lost to the other is read again
    and made again, ``LAST_FULL_TRIES`` in all, then raised."""
    from src.watcher.store import StoreConflict

    for _ in range(LAST_FULL_TRIES):
        state, etag = _read_state(store, LAST_FULL_KEY)
        state = dict(state or {})
        state[str(year)] = night
        try:
            _write_state(store, LAST_FULL_KEY, state, etag)
            return
        except StoreConflict:
            continue
    raise StoreConflict(f"{LAST_FULL_KEY}: changed under each of {LAST_FULL_TRIES} tries; {year}'s full fetch not recorded")


def _media(path: str, etag: Optional[str]) -> Any:
    from src.tba.read_tba import get_media

    return get_media(path, etag)


def _full_due(last: Optional[str], night: str) -> bool:
    return last is None or (Date.fromisoformat(night) - Date.fromisoformat(last[:10])).days >= FULL_FETCH_DAYS


def icons(
    store: Any, computed: Dict[int, objs_type], night: str, fetch: Optional[avatars.Fetch] = None,
    full: Optional[bool] = None,
) -> Dict[str, Any]:
    """Each live season's avatars from TBA and its icon files and sheets, oldest season first
    (a current-season team without an avatar takes the trailing season's icon), as the icon
    update does for the live seasons (`avatars.update_live_icons`, `update_icons`), the
    season's events and teams from the season the check computed; then the sheets of any
    season with icon files and no sheet index of some part, and the deletion of sheet images
    no index names after their grace. A full fetch every `FULL_FETCH_DAYS` nights; otherwise
    each answer asked with the ETag of the last. ``full=True``: a full fetch whatever the last
    (a past-season run's own season, as the reprocess job's `avatars.write_past_icons`)."""
    fetch = fetch or _media
    bucket = SheetBucket()
    last_full, _ = _read_state(store, LAST_FULL_KEY)
    last_full = last_full or {}
    out: Dict[str, Any] = {"years": []}
    forced = full
    for year in sorted(computed):
        objs = computed[year]
        full = _full_due(last_full.get(str(year)), night) if forced is None else forced
        state, etag = _read_state(store, avatars_key(year))
        old_paths: Dict[str, Any] = (state or {"paths": {}})["paths"]
        new_paths: Dict[str, Any] = {}
        failed = 0
        paths = avatars.season_paths(
            year, objs[2].keys(), {te.team for te in objs[3].values()}, {ty.team for ty in objs[1].values()}
        )
        for path in paths:
            previous = old_paths.get(path)
            answer, new_etag = fetch(path, None if full or previous is None else previous.get("etag"))
            if answer is True and previous is not None:
                new_paths[path] = previous
            elif answer is True or answer is False:
                # A 404, or TBA did not answer readably (recorded by `get_media`): the
                # path's earlier icons, if any, stay.
                failed += 1
                if previous is not None:
                    new_paths[path] = previous
            else:
                converted: Dict[str, Any] = {}
                for team, b64 in avatars.extract_avatars(answer).items():
                    entry = avatars.make_icon(b64)
                    if entry is None:
                        print(f"ICONS {year} refused avatar of team {team} ({path})")
                        continue
                    converted[str(team)] = entry
                new_paths[path] = {"etag": new_etag, "icons": converted}
        found: Dict[int, Any] = {}
        for path in sorted(new_paths):
            for team, entry in new_paths[path]["icons"].items():
                found[int(team)] = entry
        earlier = (icons_mod.read_icon_files(year - 1) if year > avatars.FIRST_AVATAR_YEAR else None) or {}
        entries: Dict[int, Any] = {}
        for team in {ty.team for ty in objs[1].values()}:
            entry = found.get(team % 65536) or earlier.get(str(team % 65536))
            if entry is not None:
                entries[team] = entry
        written = icons_mod.write_icon_files(year, entries)
        sheets = icons_mod.write_sheets(year, entries, bucket)
        _write_state(store, avatars_key(year), {"paths": new_paths}, etag)
        if full:
            last_full[str(year)] = night
            _record_full_fetch(store, year, night)
        failures.count("avatars_read", len(found))
        failures.count("avatar_paths_failed", failed)
        failures.count("icon_files_written", len(written))
        failures.count("icon_sheets_written", len(sheets))
        print(
            f"ICONS {year} full={full} avatars={len(found)} teams={len(entries)} "
            f"written={len(written)} sheets={len(sheets)} failed={failed}"
        )
        out["years"].append({"year": year, "full": full, "written": written, "sheets": sheets, "failed": failed})
    out["sheets_built"] = icons_mod.sheets_for_seasons_without(bucket)
    deleted = icons_mod.gc_sheets(bucket)
    failures.count("icon_sheets_deleted", len(deleted))
    out["sheets_deleted"] = deleted
    if out["sheets_built"] or deleted:
        print(f"ICON SHEETS built for {out['sheets_built']}, deleted {len(deleted)} unnamed")
    return out


# --- the whole pass ----------------------------------------------------------------------


def run_pass(store: Any, curr: int, now: datetime, post: Optional[Callable[..., Any]] = None) -> Result:
    """The nightly pass, inside its run (source ``watcher-nightly``): the check, the health
    checks, the dated copies, TBA asked afresh, the tables, the report to the grant, the icons
    and the recheck of one past season. The seasons it computes are the watcher's
    (`past.live_years`, from the past copy). ``now``: the calendar time of the pass (its night
    is its UTC date). On a night with no watcher running, the frozen answers are those the
    last watcher wrote when it stopped (`Watcher.finish`), after its last writes."""
    night = now.astimezone(timezone.utc).date().isoformat()
    with failures.run("watcher-nightly", long=True):
        years = live_years(curr, Past.read(store))
        result, computed, teams, answers = check(store, years, curr)
        health(computed)
        keep_frozen(store, result.frozen, night)
        keep_index(store, night)
        result.changed = new_answers(answers, years, int(now.timestamp() * 1000))
        tables(store, computed, teams)
        grant_mod.report_nightly(result.differs, result.changed, post=post)
        if recorded_match_day():
            # The stand-in serves a recorded match day, which holds only the live season's
            # paths (`matchday/record.py`): the icons ask `team_media` and team media paths,
            # the recheck a past season's, none of which a match day's recording holds.
            print(f"WATCHER NIGHTLY differs={len(result.differs)} changed={len(result.changed)} "
                  f"left_out={','.join(LEFT_OUT_ON_A_RECORDED_DAY)} (TBA is a recorded match day)")
            return result
        icons(store, computed, night)
        visit = sweep_mod.recheck(store, now)
        print(
            f"WATCHER NIGHTLY differs={len(result.differs)} changed={len(result.changed)} "
            f"past_season={visit.year} past_queued={'yes' if visit.queued else 'no'}"
        )
    return result


# The steps a pass over a recorded match day leaves out: the paths each asks are outside every
# match day's recording (`recorded_match_day`).
LEFT_OUT_ON_A_RECORDED_DAY = ("icons", "recheck")


def recorded_match_day() -> bool:
    """Whether TBA is the rehearsal's stand-in for a recorded match day: ``TBA_URL`` is not TBA's
    own address (a setting only a rehearsal process may hold, `settings.rehearsal_problems`).
    The stand-in answers a path its recording does not hold 422, which fails the read; so the
    pass there runs only the steps whose paths a match day's recording holds, and the icons and
    the past season's recheck (production's nightly jobs) are left out, named on the pass's
    line. Every other path the pass asks still fails when the recording lacks it."""
    return settings.tba_url() != settings.TUNABLE_DEFAULTS["TBA_URL"]
