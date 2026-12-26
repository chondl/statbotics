import gzip
import traceback
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import orjson

import src.constants as constants
from google.api_core.exceptions import NotFound, PreconditionFailed
from google.cloud import storage
from src import clock, failures, settings
from src.constants import HIST_EPOCH
from src.failures import figures
from src.data import trailing
from src.data.backend import get_events as get_events_db
from src.data.backend import get_team_years as get_team_years_db
from src.data.utils import nan_safe_eq, objs_type
from src.db.models.team import Team
from src.google.publish import (
    MANIFEST_OBJECT,
    VERSION_PREFIX,
    Manifest,
    UploadPlan,
    content_hash,
    plan_uploads,
    versioned_key,
)
from src.google import site_store, state_objects
from src.google.store_calls import read_tables, record
from src.google.team_parts import TEAM_PART_STARTS, build_r2_index, team_part_start
from src.site.event import _read_all_events, _read_event, _read_events, _read_team_to_events
from src.site.freshness import event_window, season_windows
from src.site.home import _places
from src.types.enums import EventType
from src.site.noteworthy import (
    UPCOMING_LIMIT,
    render_noteworthy,
    render_upcoming,
    upcoming_events,
    upcoming_seasons,
)
from src.site.season_figures import (
    CURRENT_ROW_KEPT,
    TEAM_EVENT_EPA_KEYS_LEFT_OUT,
    TEAM_KEYS_LEFT_OUT,
    event_digests,
    season_figures,
    season_figures_path,
    team_figures_parts,
    team_figures_path,
    team_year_row,
)
from src.site.team import _read_all_teams, _read_team, _read_team_year
from src.site.team_year import _read_team_years

# GCS bucket names are globally unique, so staging cannot reuse site_v1 /
# site_dev_v1. The service and its jobs hold GCS_BUCKET
# (statbotics-staging-site); local runs default to site_dev_v1. Read when the
# bucket is opened (``_bucket``), not at import: the watcher imports this
# module's renderers and holds no Google bucket or credential.

# Uploads are network-bound: each object goes to Google's storage and to the R2
# mirror, so the default pool (CPU count + 4) leaves a publish waiting on the wire.
UPLOAD_WORKERS = 32

IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
# No page reads manifest.json (pages read R2's manifest.bin); the pipeline
# reads it back, so no cache may hold it (src/google/state_objects.py).
MANIFEST_CACHE = state_objects.NO_STORE

# The blob collection (gc_versioned_blobs) deletes a versioned file, or an R2
# team part file, only once BLOB_GRACE has passed since the index stopped
# naming it. A page resolves a file through an index it read at most a minute
# before (the reader's INDEX_TTL_MS, frontend/src/api/core/reader.ts), asked
# with "no-cache" past a browser's copy, which Cloudflare's edge may serve up
# to the max-age manifest.bin is written with (site_store.INDEX_CACHE, 60 s):
# about two minutes in all. A browser keeps its own copy of the index for the
# zone's Browser Cache TTL, which rewrites that max-age to 4 hours (seen Fri
# 12-11); no page resolves a live season's file from that copy today, and the
# grace covers it anyway, Cloudflare's minute added, twice over (8 h 2 min).
# A test checks it against the header, the zone's TTL as the pages' fake data
# address serves it, and the reader's TTL.
INDEX_EDGE_S = int(site_store.INDEX_CACHE.split("max-age=")[1])
INDEX_BROWSER_S = 14400
BLOB_GRACE = timedelta(seconds=2 * (INDEX_EDGE_S + INDEX_BROWSER_S))
# The collection's record, in the pipeline's store: the first run that saw
# each file unnamed (epoch seconds). Counted from the file's creation instead,
# the grace let a run delete a file the index had named for days and had
# replaced minutes before (Tue 12-15).
COLLECTION_RECORD = "state/blob_collection"
COLLECTION_RECORD_SCHEMA = 1
GC_BATCH_SIZE = 1000
# Google deletes one object per request: parallel, as uploads are.
GC_DELETE_WORKERS = 32


def compress(data: Any) -> bytes:
    # orjson for speed; OPT_NON_STR_KEYS coerces int dict keys (e.g. the
    # team_to_events blob) to strings exactly as stdlib json does. Wire format
    # is unchanged: zlib-compressed JSON with no Content-Encoding, decoded by
    # pako.inflate + JSON.parse on the frontend. Note orjson serializes NaN as
    # null (stdlib's NaN literal would break JSON.parse anyway), so site-blob
    # data must never contain NaN.
    json_bytes = orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS)
    return zlib.compress(json_bytes)


def _bucket() -> Any:
    client = storage.Client()
    # Every answer of Google's storage is counted in the run lines.
    figures.count_gcs(client._http)
    return client.bucket(settings.required("GCS_BUCKET"))


def _upload_bytes(
    bucket: Any, object_name: str, data: bytes, cache_control: Optional[str]
) -> None:
    blob = bucket.blob(object_name)
    if cache_control is not None:
        blob.cache_control = cache_control
    blob.upload_from_string(data, "application/octet-stream")


def is_site_object(object_name: str) -> bool:
    """Objects a page reads, which the R2 mirror holds: versioned site blobs
    and hist blobs. Parquet (read only by the API's DuckDB) stays in Google's
    storage."""
    return (
        object_name.startswith(f"{VERSION_PREFIX}/") or object_name.startswith("hist/")
    ) and not object_name.startswith(f"{VERSION_PREFIX}/parquet/")


class UploadFailed(Exception):
    """An object of a publish could not be written to one of the stores;
    ``path`` names it. Raised from the upload pool, recorded by ``_publish``
    in the calling thread (the run of the failure record is per thread)."""

    def __init__(self, path: str, error: BaseException) -> None:
        super().__init__(f"{path}: {type(error).__name__}: {error}")
        self.path = path
        self.error = error


def _upload_site(
    bucket: Any, object_name: str, data: bytes, cache_control: Optional[str]
) -> None:
    """Upload to Google's storage, then mirror a site object to R2. A failed
    write raises UploadFailed, before any index is written."""
    try:
        _upload_bytes(bucket, object_name, data, cache_control)
        if is_site_object(object_name):
            site_store.mirror_put(object_name, data, cache_control or IMMUTABLE_CACHE)
    except Exception as e:
        raise UploadFailed(object_name, e) from e


def upload_file_to_gcs(data: Any, object_name: str) -> None:
    _upload_bytes(_bucket(), object_name, compress(data), None)


class ManifestReadError(Exception):
    """manifest.json exists (or may exist) but could not be read or parsed.
    Writers must abort: planning from an empty manifest would erase
    hist_epochs and every carried-forward blob entry."""


class ManifestConflictError(Exception):
    """update_manifest lost the generation race on every attempt."""


# Conditional-write retries after the first attempt (spec §9: bounded, then
# fail loudly into /info).
MANIFEST_RETRIES = 5
# update_manifest calls that exhausted their retries since process start.
manifest_conflicts = 0


def _parse_manifest(raw: bytes) -> Manifest:
    # The object is stored gzip-compressed with Content-Encoding: gzip; the
    # client normally transcodes, but accept raw gzip bytes too.
    try:
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        return Manifest.from_json(raw)
    except Exception as e:
        raise ManifestReadError(f"manifest unparseable: {e}") from e


def read_manifest(bucket: Any = None) -> Optional[Manifest]:
    """The live manifest, read by generation (``state_objects.read``); None
    only when it does not exist. Any other failure, a read that would get an
    older copy included, raises ManifestReadError (fail closed)."""
    try:
        bucket = bucket or _bucket()
        pinned = state_objects.read(bucket, MANIFEST_OBJECT)
    except Exception as e:
        raise ManifestReadError(f"manifest read failed: {e}") from e
    return None if pinned is None else _parse_manifest(pinned[0])


def _read_manifest_pinned(bucket: Any) -> Optional[Tuple[Manifest, int]]:
    """(manifest, generation) read pinned to one generation, (Manifest(), 0)
    when absent, or None when the pinned generation vanished (retry). A live
    generation older than one this process wrote, or an answer naming
    another generation, raises ManifestReadError."""
    try:
        generation = state_objects.live_generation(bucket, MANIFEST_OBJECT)
    except Exception as e:
        raise ManifestReadError(f"manifest metadata read failed: {e}") from e
    if generation is None:
        return Manifest(), 0
    blob = bucket.blob(MANIFEST_OBJECT, generation=generation)
    try:
        raw = blob.download_as_bytes()
    except NotFound:
        return None
    except Exception as e:
        raise ManifestReadError(f"manifest read failed: {e}") from e
    if blob.generation != generation:
        raise ManifestReadError(f"manifest read asked for generation {generation}, the answer was {blob.generation}")
    return _parse_manifest(raw), generation


def update_manifest(
    mutate: Callable[[Manifest], None], bucket: Any = None, index: bool = True
) -> Manifest:
    """The only way manifest.json is written. Reads one pinned generation,
    applies ``mutate`` (must be idempotent: it is re-applied to a fresh copy
    on every retry), stamps cycle and the global hist_epoch, drops
    hist_epochs entries the global epoch supersedes, and writes with
    if_generation_match. Retries MANIFEST_RETRIES times on a lost race, then
    raises ManifestConflictError.

    Inside a run of the failure record (every pipeline entry point), a read
    that fails is recorded as ``read-failed`` and a write that fails or keeps
    losing as ``write-failed`` (subject ``manifest``), and the error raised:
    the cycle stops there (F1.1)."""
    bucket = bucket or _bucket()
    for _ in range(1 + MANIFEST_RETRIES):
        try:
            pinned = _read_manifest_pinned(bucket)
        except ManifestReadError:
            record("read-failed", MANIFEST_OBJECT)
            raise
        if pinned is None:
            continue
        manifest, generation = pinned
        prev_epoch = manifest.hist_epoch
        mutate(manifest)
        manifest.cycle = clock.now().isoformat()
        manifest.hist_epoch = max(prev_epoch, HIST_EPOCH)
        manifest.hist_epochs = {
            y: e for y, e in manifest.hist_epochs.items() if e > manifest.hist_epoch
        }
        blob = bucket.blob(MANIFEST_OBJECT)
        blob.cache_control = MANIFEST_CACHE
        blob.content_encoding = "gzip"
        try:
            blob.upload_from_string(
                gzip.compress(manifest.to_json().encode("utf-8")),
                "application/json",
                if_generation_match=generation,
            )
        except PreconditionFailed:
            continue  # another writer won: re-read and re-apply
        except Exception:
            record("write-failed", MANIFEST_OBJECT)
            raise
        state_objects.wrote(MANIFEST_OBJECT, blob.generation)
        # The R2 index (manifest.bin and its team parts) follows the Google
        # index it is built from, so it never names an object R2 lacks; the
        # live copies follow manifest.bin. Not with ``index=False`` (the way
        # back's return job: the R2 index is the watcher's, newer than this one
        # until the tick's full cycle publishes its own).
        if index:
            site_store.publish_index(manifest, bucket)
        failures.gauge("index_entries", len(manifest.blobs))
        return manifest
    else:
        raise _manifest_conflict()


def _manifest_conflict() -> ManifestConflictError:
    global manifest_conflicts
    manifest_conflicts += 1
    record("write-failed", MANIFEST_OBJECT)
    return ManifestConflictError(
        f"manifest write lost the generation race {1 + MANIFEST_RETRIES} times"
    )


def _publish(
    plan: UploadPlan,
    mutate: Optional[Callable[[Manifest], None]] = None,
) -> Manifest:
    """Upload the plan's objects, then commit its manifest delta (plus any
    extra ``mutate``, applied after the delta) in one update_manifest. An
    exception raised by ``mutate`` aborts the manifest write. An object that
    cannot be written is recorded as ``write-failed`` with its path and its
    error raised: the cycle stops before the index (F1.1). Only versioned
    objects are written: no unversioned copy of a logical path."""
    bucket = _bucket()
    upload_plan(plan, bucket)

    # manifest is written last so readers always resolve a complete blob set
    def apply(manifest: Manifest) -> None:
        plan.apply(manifest)
        if mutate is not None:
            mutate(manifest)

    return update_manifest(apply, bucket)


def upload_plan(plan: UploadPlan, bucket: Any = None) -> None:
    """The plan's objects, before any manifest write names them; an object
    that cannot be written is recorded ``write-failed`` and its error raised."""
    bucket = bucket or _bucket()
    jobs: List[Any] = [(versioned, data, IMMUTABLE_CACHE) for versioned, data in plan.uploads.items()]
    if jobs:
        with ThreadPoolExecutor(max_workers=UPLOAD_WORKERS) as executor:
            try:
                list(executor.map(lambda job: _upload_site(bucket, *job), jobs))
            except UploadFailed as e:
                record("write-failed", e.path)
                raise e.error
        failures.count("files_written", len(jobs))
        failures.count("bytes_written", sum(len(data) for _, data, _ in jobs))


def _fold_parquet(
    plan: UploadPlan, prev: Optional[Manifest], parquet: Dict[str, bytes]
) -> None:
    """Add Parquet tables whose digest changed to the plan's uploads and
    manifest delta."""
    prev_manifest = prev or Manifest()
    for logical, data in parquet.items():
        digest = content_hash(data)
        if prev_manifest.hash_for(logical) != digest:
            key = versioned_key(logical, digest)
            plan.uploads[key] = data
            plan.blob_updates[logical] = key


def _team_render_set(
    curr_ty: Dict[int, Any],
    orig_ty: Optional[Dict[int, Any]],
    teams_by_num: Dict[int, Team],
    orig_teams_by_num: Optional[Dict[int, Team]],
    prev_blobs: Dict[str, str],
) -> Set[int]:
    """Team numbers whose team/{num} blob must be (re)rendered this cycle.

    A team blob is a pure function of (team row, that team's team_years).
    Historical team_years never change on partial cycles — reprocess-year
    chains a full current-year re-render in code (see
    docs/superpowers/rig/deploy/Makefile, REPROCESS_DRIVER) — so a blob can
    only change when the team's current-year TeamYear or its team row changed
    since cycle start, or when it was never published. Correctness rule: a
    blob must NEVER be stale — when a baseline is missing, render.

    Every team in ``teams/all`` has a team page, so every listed team gets a
    team/{num}, inactive teams included: a page reads only static files, and a
    team with no record in the current season still has its years. A listed
    team never published is rendered on any cycle; a full rebuild renders
    every listed team (it follows a past season's reprocess, the one change
    an inactive team's blob can see), and the digest skip uploads only the
    blobs that changed.

    Under ``SEASON_WIDE_FIELDS=left_out`` the file holds no season-wide figure, so the
    team row and the current-year TeamYear are compared as the file carries them
    (``_team_file_inputs``, ``_current_row_inputs``): a change of ranks, percentiles or
    normalised EPA alone renders nothing.
    """
    unpublished = {num for num in teams_by_num if f"team/{num}" not in prev_blobs}
    if orig_ty is None:
        # Full rebuild: no baseline, render every current-year and listed team.
        return set(curr_ty) | set(teams_by_num)
    left_out = settings.season_wide_left_out()

    def differs(a: Any, b: Any, inputs: Callable[[Any], Any]) -> bool:
        if nan_safe_eq(a, b):
            return False
        return not left_out or not nan_safe_eq(inputs(a), inputs(b))

    # Candidates span orig teams too: a team whose current-year TeamYear was
    # removed (e.g. TBA registration removal) must re-render to drop the year
    # row.
    candidates = set(curr_ty) | set(orig_ty)

    if orig_teams_by_num is None:
        # No team-row baseline (e.g. a partial cycle whose snapshot read
        # failed and fell back to DB team rows): cannot prove any team row
        # unchanged, so render every candidate.
        return candidates | unpublished

    render: Set[int] = set(unpublished)
    for num in candidates:
        if (
            f"team/{num}" not in prev_blobs  # never published
            or differs(curr_ty.get(num), orig_ty.get(num), _current_row_inputs)  # TY changed
            or differs(
                teams_by_num.get(num), orig_teams_by_num.get(num), _team_file_inputs
            )  # team row changed
        ):
            render.add(num)
    return render


def _team_file_inputs(team: Optional[Team]) -> Any:
    """What ``team/{n}`` carries of a team row under ``left_out``."""
    if team is None:
        return None
    return {k: v for k, v in team.to_dict().items() if k not in TEAM_KEYS_LEFT_OUT}


def _current_row_inputs(ty: Any) -> Any:
    """What ``team/{n}`` carries of the current-year TeamYear under ``left_out``."""
    if ty is None:
        return None
    row = team_year_row(ty)
    return {k: row[k] for k in CURRENT_ROW_KEPT}


def _team_event_inputs(team_events: List[Any]) -> List[Any]:
    """What ``event/{key}`` of a live season carries of its team events under
    ``left_out``: each without ``epa.norm``."""
    return [
        {**d, "epa": {k: v for k, v in d["epa"].items() if k not in TEAM_EVENT_EPA_KEYS_LEFT_OUT}}
        for d in (te.to_dict() for te in team_events)
    ]


def event_inputs_changed(
    event: Any, matches: List[Any], team_events: List[Any],
    prev_event: Any, prev_matches: List[Any], prev_team_events: List[Any],
) -> bool:
    """Whether a current-season ``event/{key}`` must be rendered again for a change of its
    own objects: the event, its matches or its team events (the tick's gate in
    ``write_objs``; the watcher decides the same from its input digests,
    ``files.Changes``). Under
    ``SEASON_WIDE_FIELDS=left_out`` the team events are compared as the file carries them,
    without their normalised EPA, so a season-wide change alone renders nothing."""
    if not nan_safe_eq(event, prev_event) or not nan_safe_eq(matches, prev_matches):
        return True
    if nan_safe_eq(team_events, prev_team_events):
        return False
    if not settings.season_wide_left_out():
        return True
    return not nan_safe_eq(_team_event_inputs(team_events), _team_event_inputs(prev_team_events))


def season_lists(
    year: int,
    year_obj: Any,
    team_years: List[Any],
    events: List[Any],
    team_events: List[Any],
) -> Dict[str, Any]:
    """The current season's team lists: ``team_years/{year}``, its top-100
    file and the 11 season parts ``team_years/{year}.part={start}``, each
    with the season windows as ``unsettled``.

    A season part holds the season list's rows of the teams whose part
    start (``team_part_start``, so a packed id sits with its team) is
    ``start``, in the season list's order, each with ``event_keys``: the
    team's events of the season, sorted. A current-season team page reads
    its part, then the event files those keys name. ``event_windows`` maps
    each event its rows name to that event's unsettled window (``event_window``;
    an event without two valid dates is left out, as from ``unsettled``), so the
    page reads an unsettled event at its live copy and a settled one through
    the index, one request each, with no probe.

    Beside them, the season's 11 team figures parts
    ``team_figures/{year}.part={start}`` (``season_figures.team_figures_parts``),
    versioned and named by the index with the season parts (``season_list_paths``)."""
    windows = season_windows(events)
    window_of = {e.key: event_window(e.start_date, e.end_date) for e in events}
    full = _read_team_years(year, year_obj, team_years)
    top = _read_team_years(year, year_obj, sorted(team_years, key=lambda x: -x.epa)[:100])

    keys_by_team: Dict[int, Set[str]] = defaultdict(set)
    for te in team_events:
        keys_by_team[te.team].add(te.event)
    rows: Dict[int, List[Dict[str, Any]]] = {s: [] for s in TEAM_PART_STARTS}
    for row in full["team_years"]:
        rows[team_part_start(row["team"])].append(
            {**row, "event_keys": sorted(keys_by_team.get(row["team"], ()))}
        )

    out: Dict[str, Any] = {
        f"team_years/{year}": {**full, "unsettled": windows},
        f"team_years/{year}.limit=100.metric=epa": {**top, "unsettled": windows},
    }
    for start in TEAM_PART_STARTS:
        keys = sorted({k for row in rows[start] for k in row["event_keys"]})
        out[f"team_years/{year}.part={start}"] = {
            "year": full["year"],
            "start": start,
            "team_years": rows[start],
            "unsettled": windows,
            "event_windows": {
                k: list(window_of[k]) for k in keys if window_of.get(k) is not None
            },
        }
    out.update(team_figures_parts(year, team_years))
    return out


def team_figures_paths(year: int) -> List[str]:
    return [team_figures_path(year, s) for s in TEAM_PART_STARTS]


def season_list_paths(year: int) -> List[str]:
    """Every file ``season_lists`` builds for ``year``."""
    return (
        [f"team_years/{year}", f"team_years/{year}.limit=100.metric=epa"]
        + [f"team_years/{year}.part={s}" for s in TEAM_PART_STARTS]
        + team_figures_paths(year)
    )


class Rendered:
    """The files a publish built, by logical path, and those it could not
    build from the data it read (F1.9).

    A file whose builder raises keeps its last copy: it is left out of the
    upload, recorded as ``render-failed`` naming it, and written into the
    index's ``render_failed`` list, so every later cycle builds it again,
    changed or not; a file of that list that builds is cleared. Every other
    file publishes. The cycle carries on: one bad event or team page must
    not freeze every other page."""

    def __init__(self, prev: Optional[Manifest]) -> None:
        self.files: Dict[str, bytes] = {}
        self.failed: Set[str] = set()
        self.retry: Set[str] = set(prev.render_failed) if prev else set()

    def one(self, path: str, build: Callable[[], Any]) -> None:
        self.many([path], lambda: {path: build()})

    def many(self, paths: List[str], build: Callable[[], Dict[str, Any]]) -> None:
        """``build()`` returns several files at once; when it raises, each of
        ``paths`` fails."""
        from src.google.store_calls import subject_of

        try:
            built = {p: compress(data) for p, data in build().items()}
        except Exception:
            traceback.print_exc()
            for path in paths:
                print(f"RENDER FAILED: {path}; its last copy stays")
                failures.current().fail("render-failed", subject_of(path))
                self.failed.add(path)
            return
        self.files.update(built)
        failures.count("files_built", len(built))

    def apply(self, manifest: Manifest) -> None:
        """The index's ``render_failed`` after this publish: what it built
        leaves the list, what failed joins it; other seasons' entries stay."""
        manifest.render_failed = sorted(
            (set(manifest.render_failed) - set(self.files)) | self.failed
        )

    def clear_built(self) -> None:
        """A file of the list that built this time: its failure clears."""
        from src.google.store_calls import subject_of

        for path in sorted(self.retry & set(self.files)):
            failures.current().clear("render-failed", subject_of(path))


UPCOMING_PATHS = {
    m: f"upcoming_matches.limit={UPCOMING_LIMIT}.metric={m}"
    for m in ("predicted_time", "max_epa", "sum_epa", "diff_epa")
}


def _read_published(prev: Manifest, logical: str) -> Any:
    """A prepared file as the index names it; a read that fails is recorded
    (``read-failed``) and stops the publish (F1.1)."""
    try:
        return orjson.loads(zlib.decompress(_bucket().blob(prev.blobs[logical]).download_as_bytes()))
    except Exception:
        record("read-failed", logical)
        raise


def other_season_upcoming(
    prev: Optional[Manifest], year: Optional[int], now_s: float
) -> List[Tuple[Dict[str, Any], str]]:
    """The upcoming matches of the other live season ``year`` (None when it is
    not live), with their event names, from its published files: its events
    list, then the event file of each event whose matches can be in an
    Upcoming file (``upcoming_events``). A week with no such event reads
    only the events list. A season with no events list published yet has no
    match to add."""
    if year is None or prev is None or f"events/{year}" not in prev.blobs:
        return []
    events = _read_published(prev, f"events/{year}")["events"]
    out: List[Tuple[Dict[str, Any], str]] = []
    for key in upcoming_events(events, now_s):
        page = _read_published(prev, f"event/{key}")
        out += [(m, page["event"]["name"]) for m in page["matches"]]
    return out


def upcoming_files(
    objs: objs_type, prev: Optional[Manifest], other_year: Optional[int]
) -> Tuple[List[str], Callable[[], Dict[str, Any]]]:
    """The four Upcoming files' paths and builder: this season's upcoming
    matches with those of ``other_year``, the other live season (leftover
    5.2). The other season's files are read here, before building, so a
    failed read stops the publish rather than keeping the files' last copy."""
    now_s = clock.now().timestamp()
    others = other_season_upcoming(prev, other_year, now_s)
    return list(UPCOMING_PATHS.values()), lambda: {
        UPCOMING_PATHS[m]: rows for m, rows in render_upcoming(objs, now_s, others).items()
    }


def current_season_upcoming(prev: Optional[Manifest]) -> Dict[str, bytes]:
    """The four Upcoming files with the current season's matches alone, read
    from its published files: window close writes them, so no match of the
    retired season stays in them until the current season's next publish."""
    now_s = clock.now().timestamp()
    others = other_season_upcoming(prev, constants.CURR_YEAR, now_s)
    no_own = (None, {}, {}, {}, {}, {})
    return {
        UPCOMING_PATHS[m]: compress(rows)
        for m, rows in render_upcoming(no_own, now_s, others).items()
    }


def _read_prev_manifest() -> Optional[Manifest]:
    """The live manifest a publish plans from; a read that fails is
    recorded and stops the publish: the event and team gates would
    otherwise treat every file as unpublished."""
    try:
        return read_manifest()
    except ManifestReadError:
        record("read-failed", MANIFEST_OBJECT)
        raise


def write_objs(
    objs: objs_type,
    orig_objs: Optional[objs_type],
    teams: List[Team],
    parquet: Optional[Dict[str, bytes]] = None,
    orig_teams: Optional[List[Team]] = None,
    mutate: Optional[Callable[[Manifest], None]] = None,
) -> None:
    """Current-year site publish. ``teams`` is the cycle's teams list,
    always given (F1.2). ``mutate`` is applied inside the same manifest
    write (publish_curr_year clears chain_pending with it). A read or write
    of a store that fails stops the publish, recorded (F1.1); a file that
    cannot be built keeps its last copy (``Rendered``, F1.9)."""
    if teams is None:
        raise ValueError("a current-season publish is given the teams list")
    year = constants.CURR_YEAR
    year_obj = objs[0]

    # A ManifestReadError stops the cycle (recorded).
    prev = _read_prev_manifest()
    prev_blobs = prev.blobs if prev else {}
    out = Rendered(prev)

    # teams/all
    out.one("teams/all", lambda: _read_all_teams(teams))

    # team_years/{CURR_YEAR}, its top-100 file, its 11 season parts and its 11 team
    # figures parts
    team_years = list(objs[1].values())
    out.many(
        season_list_paths(year),
        lambda: season_lists(
            year, year_obj, team_years, list(objs[2].values()), list(objs[3].values())
        ),
    )

    # events/all, from the API's tables: retried, then the cycle stops.
    all_events = read_tables("events/all", get_events_db)
    out.one("events/all", lambda: _read_all_events(all_events))

    # events/{CURR_YEAR}, with each event's coordinates for the Events page
    # (only the current season's: past files keep their bytes)
    events = list(objs[2].values())
    out.one(f"events/{year}", lambda: _read_events(year_obj, events, place=_places(year)))

    # event/{event.key}
    event_to_matches = defaultdict(list)
    event_to_team_events = defaultdict(list)
    for m in objs[4].values():
        event_to_matches[m.event].append(m)
    for te in objs[3].values():
        event_to_team_events[te.event].append(te)

    orig_events = orig_objs[2] if orig_objs else {}
    orig_matches: Dict[str, List[Any]] = defaultdict(list)
    orig_team_events: Dict[str, List[Any]] = defaultdict(list)
    if orig_objs is not None:
        for m in orig_objs[4].values():
            orig_matches[m.event].append(m)
        for te in orig_objs[3].values():
            orig_team_events[te.event].append(te)

    for event in events:
        logical = f"event/{event.key}"
        event_changed = event_inputs_changed(
            event, event_to_matches[event.key], event_to_team_events[event.key],
            orig_events.get(event.pk()), orig_matches[event.key], orig_team_events[event.key],
        )
        if event_changed or logical not in prev_blobs or logical in out.retry:
            out.one(
                logical,
                lambda event=event: _read_event(
                    year_obj,
                    event,
                    event_to_matches.get(event.key, []),
                    event_to_team_events.get(event.key, []),
                ),
            )

    # season_figures/{CURR_YEAR}: its `year`, normalised-EPA table and the digest of every
    # event file this publish's index names, so built after the event files (the digest
    # skip uploads it only when one of them changed)
    out.one(
        season_figures_path(year),
        lambda: season_figures(objs, event_digests([e.key for e in events], out.files, (prev or Manifest()).hash_for)),
    )

    # team_to_events, with the windows of events/{CURR_YEAR} (the Events page)
    out.one(
        "team_to_events",
        lambda: _read_team_to_events(year_obj, events, list(objs[3].values())),
    )

    # team/{team.team} — gated: on partial cycles only render teams whose blob
    # could have changed (current-year TeamYear or team row vs cycle start, or
    # never published). Full cycles (orig_objs None) render everything.
    curr_ty = {ty.team: ty for ty in team_years}
    orig_ty = (
        None if orig_objs is None else {ty.team: ty for ty in orig_objs[1].values()}
    )
    teams_by_num = {t.team: t for t in teams}
    orig_teams_by_num = None if orig_teams is None else {t.team: t for t in orig_teams}
    render_nums = _team_render_set(
        curr_ty, orig_ty, teams_by_num, orig_teams_by_num, prev_blobs
    ) | {int(p[len("team/") :]) for p in out.retry if p.startswith("team/") and p.count("/") == 1}
    if render_nums:
        # The all-years read exists only to feed team pages; quiet cycles
        # where the gate renders none skip it. Retried, then the cycle stops.
        all_team_years = read_tables("team", get_team_years_db)
        team_years_by_team: Dict[int, List[Any]] = defaultdict(list)
        for ty in all_team_years:
            if ty.year != year:
                team_years_by_team[ty.team].append(ty)
        for ty in team_years:
            team_years_by_team[ty.team].append(ty)
        for num in sorted(render_nums):
            team_obj = teams_by_num.get(num)
            if team_obj is None:
                # Not in teams/all: the team has no team page to write.
                continue
            out.one(
                f"team/{num}",
                lambda team_obj=team_obj, num=num: _read_team(
                    team_obj, team_years_by_team.get(num, [])
                ),
            )

    # noteworthy_matches/{year} and the four Upcoming files, from the
    # cycle's own objects (F1.8): no read of the API's tables. While the
    # trailing season is live, the Upcoming files also hold its matches,
    # read from its published files (leftover 5.2).
    out.one(f"noteworthy_matches/{year}", lambda: render_noteworthy(objs, live=True))
    others = [y for y in upcoming_seasons() if y != year]
    out.many(*upcoming_files(objs, prev, others[0] if others else None))

    cycle = clock.now().isoformat()
    plan = plan_uploads(out.files, prev, cycle)
    if parquet:
        # Fold parquet into the same manifest so the cycle writes it exactly once,
        # last: DuckDB and the frontend never disagree by a cycle, and a partial
        # read can never clobber the site-blob references.
        _fold_parquet(plan, prev, parquet)

    def apply(manifest: Manifest) -> None:
        out.apply(manifest)
        if mutate is not None:
            mutate(manifest)

    _publish(plan, mutate=apply)
    out.clear_built()


def publish_team_artifacts(
    teams: List[Team], changed_nums: Set[int], all_team_years: List[Any]
) -> None:
    """Targeted publish for db-less refresh_teams (DB retirement Phase 1 item
    4): renders teams/all plus team/{num} for exactly changed_nums, folds the
    current-year teams Parquet table into the same manifest write, and carries
    every other blob forward untouched. One manifest write, same invariants as
    write_objs (versioned uploads first, manifest last)."""
    # Local import: parquet.py imports this module at load time.
    from src.db.models.team import TeamORM
    from src.google.parquet import parquet_logical, serialize_table

    rendered: Dict[str, bytes] = {"teams/all": compress(_read_all_teams(teams))}

    team_years_by_team: Dict[int, List[Any]] = defaultdict(list)
    for ty in all_team_years:
        team_years_by_team[ty.team].append(ty)
    teams_by_num = {t.team: t for t in teams}
    for num in changed_nums:
        team_obj = teams_by_num.get(num)
        if team_obj is None:
            continue
        rendered[f"team/{num}"] = compress(
            _read_team(team_obj, team_years_by_team.get(num, []))
        )

    # A ManifestReadError stops refresh_teams (recorded) rather than
    # planning from an empty manifest.
    prev = _read_prev_manifest()
    cycle = clock.now().isoformat()
    plan = plan_uploads(rendered, prev, cycle)

    team_rows: List[Any] = list(teams)
    _fold_parquet(
        plan,
        prev,
        {
            parquet_logical(constants.CURR_YEAR, "teams"): serialize_table(
                team_rows, TeamORM
            )
        },
    )

    _publish(plan)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _read_collection_record(bucket: Any, dry_run: bool) -> Tuple[Dict[str, int], int]:
    """(the collection record's entries, its generation); ({}, 0) when it
    does not exist, so every unnamed file's grace starts at this run. A read
    that fails is recorded ``read-failed`` and raised: the run deletes
    nothing. A record that cannot be parsed is the same failure, and is
    replaced first by an empty one (not in a dry run), so the next run
    starts every clock again (it never reads as "delete everything")."""
    try:
        pinned = state_objects.read(bucket, COLLECTION_RECORD)
    except Exception:
        record("read-failed", COLLECTION_RECORD)
        raise
    if pinned is None:
        print(f"GC {VERSION_PREFIX}/: no collection record; every unnamed file's grace starts now")
        return {}, 0
    raw, generation = pinned
    try:
        body = orjson.loads(zlib.decompress(raw))
        if body["schema"] != COLLECTION_RECORD_SCHEMA:
            raise ValueError(f"collection record schema {body['schema']}")
        entries = {str(k): int(v) for k, v in body["unnamed"].items()}
    except Exception:
        record("read-failed", COLLECTION_RECORD)
        if not dry_run:
            _write_collection_record(bucket, {}, generation)
        raise
    return entries, generation


def _write_collection_record(bucket: Any, entries: Dict[str, int], generation: int) -> None:
    """Write the record only if it is still the generation this run read (0:
    absent). Another collection running at once wins or loses here, before
    either deletes anything: the loser's write fails, recorded
    ``write-failed``, and it deletes nothing."""
    body = {"schema": COLLECTION_RECORD_SCHEMA, "unnamed": dict(sorted(entries.items()))}
    try:
        state_objects.upload(
            bucket,
            COLLECTION_RECORD,
            zlib.compress(orjson.dumps(body)),
            "application/octet-stream",
            if_generation_match=generation,
        )
    except Exception:
        record("write-failed", COLLECTION_RECORD)
        raise


def unnamed_since(
    listed: List[Tuple[str, Optional[datetime]]],
    named: Set[str],
    stored: Dict[str, int],
    now: datetime,
) -> Tuple[Dict[str, int], List[str]]:
    """The collection rule. ``listed``: every file it may delete, with its
    creation time; ``named``: what the index names; ``stored``: the record,
    the first run that saw each file unnamed. Returns (the new record, the
    files due for deletion).

    A file the index names is never due and leaves the record. An unnamed
    file is first seen now unless the record already holds it from a run
    after its creation (a file written again since, because a publish named
    it again, starts again). It is due once it was first seen BLOB_GRACE
    ago; until then it stays in the record."""
    record_out: Dict[str, int] = {}
    due: List[str] = []
    now_s = int(now.timestamp())
    for key, created in listed:
        if key in named:
            continue
        first = stored.get(key)
        if first is None or created is None or created.timestamp() > first:
            first = now_s
        if now_s - first >= BLOB_GRACE.total_seconds():
            due.append(key)
        else:
            record_out[key] = first
    return record_out, due


def _delete_listed(bucket: Any, name: str, generation: Optional[int]) -> Optional[str]:
    """Delete the generation of ``name`` the collection listed; None when it
    is gone, or was written again since (a publish named it again: the new
    generation stays)."""
    try:
        bucket.blob(name, generation=generation).delete()
    except NotFound:
        return None
    return name


def gc_versioned_blobs(dry_run: bool = False, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The nightly blob collection, inside its run (job-blob-collection):
    the TBA evidence of closed seasons in the private bucket (F2.5), then
    the versioned objects and team part files the index has not named for
    BLOB_GRACE (``unnamed_since``, its record ``COLLECTION_RECORD``).
    Without a readable manifest nothing is provably unreferenced, and
    without a readable record nothing is provably past its grace: it deletes
    nothing there and fails, recorded. It deletes only under ``v2/`` in
    Google's storage, their R2 copies and R2's team part files: never
    ``icons/``, ``hist/`` or a fixed-name file. ``now``: the clock (tests)."""
    now = now or _now()
    from src.data import trailing

    live = {constants.CURR_YEAR}
    if trailing.trailing_window_open():
        live.add(trailing.trailing_year())
    evidence = site_store.gc_evidence(live, dry_run)
    print(f"GC evidence: scanned {evidence['scanned']}, deleted {evidence['deleted']}")
    failures.count("evidence_deleted", evidence["deleted"])

    bucket = _bucket()
    try:
        manifest = read_manifest(bucket)
    except ManifestReadError:
        print(f"GC {VERSION_PREFIX}/: refused, the manifest is unreadable")
        record("read-failed", MANIFEST_OBJECT)
        raise
    if manifest is None:
        print(f"GC {VERSION_PREFIX}/: refused, no manifest")
        failures.current().fail("run-failed")
        return {"status": "refused", "reason": "no manifest"}
    stored, generation = _read_collection_record(bucket, dry_run)

    # Named: every file the index names, and the team part files (R2 only)
    # its manifest.bin names.
    _, parts = build_r2_index(manifest)
    named = set(manifest.blobs.values()) | set(parts)
    listed = {b.name: b for b in bucket.list_blobs(prefix=f"{VERSION_PREFIX}/")}
    part_files = site_store.list_team_parts()
    entries, due = unnamed_since(
        [(n, b.time_created) for n, b in listed.items()] + part_files, named, stored, now
    )
    due_blobs = [listed[k] for k in due if k in listed]
    due_parts = [k for k in due if k not in listed]
    freed = sum(b.size or 0 for b in due_blobs)
    # The run line's figures, of the versioned objects (the team part files
    # are team_parts_deleted): listed, named by the index, unnamed and still
    # in their grace (in the record), due for deletion. The backlog left
    # falls as each batch goes, so a run stopped part way says how much it
    # left.
    failures.gauge("objects_listed", len(listed))
    failures.gauge("objects_referenced", sum(1 for n in listed if n in named))
    failures.gauge("objects_in_grace", sum(1 for n in entries if n in listed))
    failures.gauge("objects_stale", len(due_blobs))
    failures.gauge("bytes_freed", freed)
    failures.gauge("backlog_left", len(due_blobs))

    deleted: List[str] = []
    if dry_run:
        deleted = [b.name for b in due_blobs]
    else:
        # The record first: a collection running at once loses here and
        # deletes nothing; a run that stops while deleting leaves files the
        # record no longer holds, whose grace the next run starts again.
        _write_collection_record(bucket, entries, generation)
        with ThreadPoolExecutor(max_workers=GC_DELETE_WORKERS) as executor:
            for i in range(0, len(due_blobs), GC_BATCH_SIZE):
                batch = due_blobs[i : i + GC_BATCH_SIZE]
                gone = [
                    n
                    for n in executor.map(lambda b: _delete_listed(bucket, b.name, b.generation), batch)
                    if n is not None
                ]
                # The R2 copies of what Google deleted go with them.
                site_store.mirror_delete([n for n in gone if is_site_object(n)])
                deleted.extend(gone)
                failures.count("objects_deleted", len(gone))
                failures.gauge("backlog_left", len(due_blobs) - i - len(batch))
        site_store.delete_team_parts(due_parts)
        failures.count("team_parts_deleted", len(due_parts))

    print(
        f"GC {VERSION_PREFIX}/: scanned {len(listed)}, unnamed within the grace {len(entries)}, "
        f"deleted {len(deleted)}{' (dry run)' if dry_run else ''}, freed {freed} bytes; "
        f"R2 team parts scanned {len(part_files)}, deleted {len(due_parts)}"
    )
    return {
        "scanned": len(listed),
        "kept": len(listed) - len(deleted),
        "deleted": len(deleted),
        "bytes_freed": freed,
        "dry_run": dry_run,
        "team_parts_deleted": len(due_parts),
        "evidence_deleted": evidence["deleted"],
    }


def _top_100(season_list: Dict[str, Any]) -> Dict[str, Any]:
    """A past or trailing season's top-100 file: the season list's 100 rows
    of highest EPA, ties in the list's order (a stable sort)."""

    def order(row: Dict[str, Any]) -> Tuple[bool, float]:
        epa = row["epa"]["total_points"]
        return (epa is None, -(epa or 0.0))

    rows = sorted(season_list["team_years"], key=order)[:100]
    return {"team_years": rows, "year": season_list["year"]}


def render_site_blobs(
    year: int,
    objs: objs_type,
    teams: List[Team],
    live: bool = False,
    out: Optional[Rendered] = None,
    digest_of: Optional[Callable[[str], Optional[str]]] = None,
) -> Dict[str, bytes]:
    """Render one past year's site blobs from in-memory pipeline objects:
    logical path -> compressed payload. Render only, no GCS access;
    year_epoch.publish_past_year decides what, if anything, to upload.

    The object families and paths are those the retired backfill_blobs.py
    operator script rendered (DB retirement Phase 3):

        team_years/{year}    _read_team_years
        team_years/{year}.limit=100.metric=epa  _top_100 (added for page
                                               load; backfill_blobs never
                                               rendered it)
        events/{year}        _read_events
        event/{key}          _read_event      (one per event)
        team/{num}/{year}    _read_team_year  (one per TeamYear with a
                                               known team row)
        noteworthy_matches/{year}  render_noteworthy (unfiltered, from these
                                               objects, not DuckDB)
        season_figures/{year}  season_figures.season_figures
        team_figures/{year}.part={start}  season_figures.team_figures_parts
                                               (``live`` only)

    ``live`` (the trailing publish, while the trailing season is a live
    season): every file a page judges by its windows carries them as
    ``unsettled`` (F6.3): the season list and its top-100 file the season
    windows, as the current season's do; each ``team/{num}/{year}`` the
    windows of the team's own events (offseason EPA is sandboxed per event,
    so nothing else changes a team's season file, and a team that plays no
    more events is settled while others still play); the Noteworthy file
    those of the events it is drawn from. A past season's files carry none,
    so their bytes, and its year epoch, do not move.

    ``out`` (the trailing publish): files are built through it, so one that
    cannot be built keeps its last copy (F1.9); without it a builder that
    raises stops the render.

    ``digest_of`` (``live`` only): the digest of the version of a logical path the
    render publishes over (``season_figures.event_digests``), which the season
    figures file names for an event file that could not be built and keeps its last
    copy.
    """
    # Input lists in the objs dicts' natural order, never sorted here:
    # renderers that need a specific order sort internally
    # (_read_events/_read_event by time); the rest are order-preserving, so
    # payload bytes are a pure function of these lists and match the bytes
    # already published under hist/ (an unchanged year advances no epoch).
    year_obj = objs[0]
    team_years = list(objs[1].values())
    events = list(objs[2].values())
    team_events = list(objs[3].values())
    matches = list(objs[4].values())
    teams_by_num = {t.team: t for t in teams}

    matches_by_event: Dict[str, List[Any]] = defaultdict(list)
    team_events_by_event: Dict[str, List[Any]] = defaultdict(list)
    for m in matches:
        matches_by_event[m.event].append(m)
    for te in team_events:
        team_events_by_event[te.event].append(te)

    matches_by_team: Dict[int, List[Any]] = defaultdict(list)
    for m in matches:
        for num in set(m.get_red()) | set(m.get_blue()):
            matches_by_team[num].append(m)
    team_events_by_team: Dict[int, List[Any]] = defaultdict(list)
    for te in team_events:
        team_events_by_team[te.team].append(te)

    def season_files() -> Dict[str, Any]:
        season_list = _read_team_years(year, year_obj, team_years)
        top_100 = _top_100(season_list)
        if live:
            # The windows of the events that can change these files: the season
            # events. An offseason event changes no season figure and, outside
            # the current season, no row (only teams with a season match are
            # listed, and no row names a next event).
            windows = season_windows([e for e in events if e.type != EventType.OFFSEASON])
            season_list = {**season_list, "unsettled": windows}
            top_100 = {**top_100, "unsettled": windows}
        return {
            f"team_years/{year}": season_list,
            f"team_years/{year}.limit=100.metric=epa": top_100,
        }

    builds: List[Tuple[List[str], Callable[[], Dict[str, Any]]]] = [
        ([f"team_years/{year}", f"team_years/{year}.limit=100.metric=epa"], season_files),
        ([f"events/{year}"], lambda: {f"events/{year}": _read_events(year_obj, events)}),
        (
            [f"noteworthy_matches/{year}"],
            lambda: {f"noteworthy_matches/{year}": render_noteworthy(objs, live=live)},
        ),
    ]
    if live:
        # The team figures parts exist for live seasons only (the trailing season's, so a
        # page of the previous build finds its season's part through the carry period).
        builds.append((team_figures_paths(year), lambda: team_figures_parts(year, team_years)))
    for event in events:
        path = f"event/{event.key}"
        builds.append(
            (
                [path],
                lambda path=path, event=event: {
                    path: _read_event(
                        year_obj,
                        event,
                        matches_by_event.get(event.key, []),
                        team_events_by_event.get(event.key, []),
                    )
                },
            )
        )
    events_by_key = {e.key: e for e in events}

    # The season figures file goes where its event files go: through the index while the
    # season is live, under its year epoch once it is past (so window close and every
    # reprocess write it there with them). While live it names the digest of every event
    # file (`season_figures.event_digests`), so it is built after them: from the bytes built
    # here, else (an event file that could not be built keeps its last copy) the copy
    # `published` names. A past season's names none, so its bytes do not move.
    built: Dict[str, bytes] = {}

    def figures_file() -> Dict[str, Any]:
        files = out.files if out is not None else built
        digests = event_digests(list(events_by_key), files, digest_of or (lambda path: None)) if live else None
        return {season_figures_path(year): season_figures(objs, digests)}

    builds.append(([season_figures_path(year)], figures_file))

    def team_year_file(ty: Any, team_obj: Team) -> Dict[str, Any]:
        own_events = team_events_by_team.get(ty.team, [])
        page = _read_team_year(
            year_obj, team_obj, ty, own_events, matches_by_team.get(ty.team, [])
        )
        if live:
            page["unsettled"] = season_windows([events_by_key[te.event] for te in own_events])
        return page

    for ty in team_years:
        team_obj = teams_by_num.get(ty.team)
        if team_obj is None:
            continue
        path = f"team/{ty.team}/{year}"
        builds.append(
            (
                [path],
                lambda path=path, ty=ty, team_obj=team_obj: {
                    path: team_year_file(ty, team_obj)
                },
            )
        )

    if out is None:
        # A past season publishes whole under its year epoch: a file that
        # cannot be built stops the reprocess (no epoch may lack a page).
        for _, build in builds:
            built.update({path: compress(data) for path, data in build().items()})
        return built
    for paths, build in builds:
        out.many(paths, build)
    return out.files
