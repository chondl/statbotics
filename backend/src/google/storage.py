import gzip
import time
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
from src import failures, settings
from src.constants import HIST_EPOCH
from src.failures import figures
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
from src.google import site_store
from src.google.store_calls import read_tables, record
from src.google.team_parts import TEAM_PART_STARTS, build_r2_index, team_part_start
from src.site.event import _read_all_events, _read_event, _read_events
from src.site.freshness import event_window, season_windows
from src.site.noteworthy import UPCOMING_LIMIT, render_noteworthy, render_upcoming
from src.site.team import _read_all_teams, _read_team, _read_team_year
from src.site.team_year import _read_team_years

# GCS bucket names are globally unique, so staging cannot reuse site_v1 /
# site_dev_v1. The service and its jobs hold GCS_BUCKET
# (statbotics-staging-site); local runs default to site_dev_v1.
BUCKET_NAME = settings.required("GCS_BUCKET")

# Uploads are network-bound: each object goes to Google's storage and to the R2
# mirror, so the default pool (CPU count + 4) leaves a publish waiting on the wire.
UPLOAD_WORKERS = 32

IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
MANIFEST_CACHE = "public, max-age=60"

GC_GRACE_HOURS = 48
GC_BATCH_SIZE = 100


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
    return client.bucket(BUCKET_NAME)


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
    """The live manifest; None only when it does not exist. Any other failure
    raises ManifestReadError (fail closed)."""
    try:
        bucket = bucket or _bucket()
        raw = bucket.blob(MANIFEST_OBJECT).download_as_bytes()
    except NotFound:
        return None
    except Exception as e:
        raise ManifestReadError(f"manifest read failed: {e}") from e
    return _parse_manifest(raw)


def _read_manifest_pinned(bucket: Any) -> Optional[Tuple[Manifest, int]]:
    """(manifest, generation) read pinned to one generation, (Manifest(), 0)
    when absent, or None when the pinned generation vanished (retry)."""
    try:
        live = bucket.get_blob(MANIFEST_OBJECT)
    except Exception as e:
        raise ManifestReadError(f"manifest metadata read failed: {e}") from e
    if live is None:
        return Manifest(), 0
    generation = live.generation
    try:
        raw = bucket.blob(MANIFEST_OBJECT, generation=generation).download_as_bytes()
    except NotFound:
        return None
    except Exception as e:
        raise ManifestReadError(f"manifest read failed: {e}") from e
    return _parse_manifest(raw), generation


def update_manifest(
    mutate: Callable[[Manifest], None], bucket: Any = None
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
        manifest.cycle = datetime.now(timezone.utc).isoformat()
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
        # The R2 index (manifest.bin and its team parts) follows the Google
        # index it is built from, so it never names an object R2 lacks; the
        # live copies follow manifest.bin.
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

    # manifest is written last so readers always resolve a complete blob set
    def apply(manifest: Manifest) -> None:
        plan.apply(manifest)
        if mutate is not None:
            mutate(manifest)

    return update_manifest(apply, bucket)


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
    """
    unpublished = {num for num in teams_by_num if f"team/{num}" not in prev_blobs}
    if orig_ty is None:
        # Full rebuild: no baseline, render every current-year and listed team.
        return set(curr_ty) | set(teams_by_num)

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
            or not nan_safe_eq(curr_ty.get(num), orig_ty.get(num))  # TY changed
            or not nan_safe_eq(
                teams_by_num.get(num), orig_teams_by_num.get(num)
            )  # team row changed
        ):
            render.add(num)
    return render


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
    the index, one request each, with no probe."""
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
    return out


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

    # team_years/{CURR_YEAR}, its top-100 file and its 11 season parts
    team_years = list(objs[1].values())
    out.many(
        [f"team_years/{year}", f"team_years/{year}.limit=100.metric=epa"]
        + [f"team_years/{year}.part={s}" for s in TEAM_PART_STARTS],
        lambda: season_lists(
            year, year_obj, team_years, list(objs[2].values()), list(objs[3].values())
        ),
    )

    # events/all, from the API's tables: retried, then the cycle stops.
    all_events = read_tables("events/all", get_events_db)
    out.one("events/all", lambda: _read_all_events(all_events))

    # events/{CURR_YEAR}
    events = list(objs[2].values())
    out.one(f"events/{year}", lambda: _read_events(year_obj, events))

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
        event_changed = (
            not nan_safe_eq(event, orig_events.get(event.pk()))
            or not nan_safe_eq(event_to_matches[event.key], orig_matches[event.key])
            or not nan_safe_eq(
                event_to_team_events[event.key], orig_team_events[event.key]
            )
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

    # team_to_events
    team_to_events = defaultdict(list)
    for team_event in objs[3].values():
        team_to_events[team_event.team].append(team_event.event)
    out.one("team_to_events", lambda: team_to_events)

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
    # cycle's own objects (F1.8): no read that can fail.
    out.one(f"noteworthy_matches/{year}", lambda: render_noteworthy(objs))
    upcoming_paths = {
        m: f"upcoming_matches.limit={UPCOMING_LIMIT}.metric={m}"
        for m in ("predicted_time", "max_epa", "sum_epa", "diff_epa")
    }
    out.many(
        list(upcoming_paths.values()),
        lambda: {
            upcoming_paths[m]: rows for m, rows in render_upcoming(objs, time.time()).items()
        },
    )

    cycle = datetime.now(timezone.utc).isoformat()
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
    cycle = datetime.now(timezone.utc).isoformat()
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


def gc_versioned_blobs(
    grace_hours: int = GC_GRACE_HOURS, dry_run: bool = False
) -> Dict[str, Any]:
    """The nightly blob collection, inside its run (job-blob-collection):
    the TBA evidence of closed seasons in the private bucket (F2.5), then
    the versioned objects and team part files no index names. Without a
    readable manifest nothing is provably unreferenced: it deletes nothing
    there and fails, recorded. It deletes only under ``v2/`` in Google's
    storage, their R2 copies and R2's team part files: never ``icons/``,
    ``hist/`` or a fixed-name file."""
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
    referenced = set(manifest.blobs.values())
    cutoff = datetime.now(timezone.utc) - timedelta(hours=grace_hours)

    scanned = 0
    kept = 0
    named = 0
    freed = 0
    stale: List[Any] = []
    for blob in bucket.list_blobs(prefix=f"{VERSION_PREFIX}/"):
        scanned += 1
        created = blob.time_created
        if blob.name in referenced:
            named += 1
        if blob.name in referenced or (created is not None and created > cutoff):
            kept += 1
            continue
        stale.append(blob)
        freed += blob.size or 0
    # The run line's figures; the backlog left falls as each batch goes, so
    # a run stopped part way says how much it left.
    failures.gauge("objects_listed", scanned)
    failures.gauge("objects_referenced", named)
    failures.gauge("objects_in_grace", kept - named)
    failures.gauge("objects_stale", len(stale))
    failures.gauge("bytes_freed", freed)
    failures.gauge("backlog_left", len(stale))

    if not dry_run:
        for i in range(0, len(stale), GC_BATCH_SIZE):
            batch = stale[i : i + GC_BATCH_SIZE]
            bucket.delete_blobs(batch)
            # The R2 copies go with them.
            site_store.mirror_delete(
                [b.name for b in batch if is_site_object(b.name)]
            )
            failures.count("objects_deleted", len(batch))
            failures.gauge("backlog_left", len(stale) - i - len(batch))

    # Team part files live only in R2: keep the ones the current index names.
    _, parts = build_r2_index(manifest)
    part_gc = site_store.gc_team_parts(set(parts), cutoff, dry_run)
    failures.count("team_parts_deleted", 0 if dry_run else part_gc["deleted"])

    print(
        f"GC {VERSION_PREFIX}/: scanned {scanned}, kept {kept}, "
        f"deleted {len(stale)}{' (dry run)' if dry_run else ''}, freed {freed} bytes; "
        f"R2 team parts scanned {part_gc['scanned']}, deleted {part_gc['deleted']}"
    )
    return {
        "scanned": scanned,
        "kept": kept,
        "deleted": len(stale),
        "bytes_freed": freed,
        "dry_run": dry_run,
        "team_parts_deleted": part_gc["deleted"],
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

    ``live`` (the trailing publish, while the trailing season is a live
    season): the season list and its top-100 file carry the season windows
    as ``unsettled`` (F6.3), as the current season's do. A past season's
    files carry none, so their bytes, and its year epoch, do not move.

    ``out`` (the trailing publish): files are built through it, so one that
    cannot be built keeps its last copy (F1.9); without it a builder that
    raises stops the render.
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
            windows = season_windows(events)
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
            lambda: {f"noteworthy_matches/{year}": render_noteworthy(objs)},
        ),
    ]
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
    for ty in team_years:
        team_obj = teams_by_num.get(ty.team)
        if team_obj is None:
            continue
        path = f"team/{ty.team}/{year}"
        builds.append(
            (
                [path],
                lambda path=path, ty=ty, team_obj=team_obj: {
                    path: _read_team_year(
                        year_obj,
                        team_obj,
                        ty,
                        team_events_by_team.get(ty.team, []),
                        matches_by_team.get(ty.team, []),
                    )
                },
            )
        )

    if out is None:
        # A past season publishes whole under its year epoch: a file that
        # cannot be built stops the reprocess (no epoch may lack a page).
        return {path: compress(data) for _, build in builds for path, data in build().items()}
    for paths, build in builds:
        out.many(paths, build)
    return out.files
