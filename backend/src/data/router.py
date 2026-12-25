import time
import traceback
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import JSONResponse

import src.constants as constants
from src import clock, failures, settings
from src.data import avatars
from src.data import main as data_main
from src.data import sweep
from src.data import trailing
from src.data.pipeline_lock import PIPELINE_LOCK, try_hold
from src.data.main import refresh_teams, reset_all_years, update_curr_year
from src.data.sweep import revalidate_tba
from src.data.tba import check_year_partial as check_year_partial_tba
from src.google.snapshot import Absent, Loaded, Refused, Unreadable, read_snapshot
from src.google import site_store
from src.google import storage as gcs_storage
from src.google.storage import gc_versioned_blobs
from src.site import home

data_router = APIRouter()
site_router = APIRouter()

# Every pipeline route is a plain `def` (F4.9): FastAPI runs it in its
# threadpool, so the server answers, and gunicorn's worker heartbeat goes on,
# while any pipeline runs. Each enters its run of the failure record
# (src/failures; interfaces 3.3): a route answers 500 when its run recorded a
# failure or an exception escaped it; notes never make it 5xx. A route that
# skips because PIPELINE_LOCK is held tries the lock before it enters its run,
# so a busy skip writes nothing to the record; it sends one run line
# (failures.skipped), so a skipped daily job is seen the day it happens.
#
# Every route here that writes calls settings.refuse_when_watcher_writes first, before any lock,
# run or store call (the watcher-in-production plan, interface 2): under DATA_WRITER=watcher it
# answers 409 `watcher-writes` (main.refuse_watcher_writes) and writes nothing.
# tests/test_watcher_writes_refusal.py finds every route that can reach a store write and fails
# on one that does not refuse first.


@data_router.get("/")
def read_root():
    return {"name": "Data Router"}


# The current-year endpoints answer {"status": "busy"} when another pipeline
# holds PIPELINE_LOCK and the cycle was skipped: a skip is never reported as
# success.
BUSY_RESPONSE = {"status": "busy"}


def _answer(result: Dict[str, Any], failed: bool) -> Any:
    """``result``, as a 500 when the route's run recorded a failure."""
    if failed:
        return JSONResponse(status_code=500, content={**result, "status": "error"})
    return result


def _held_run(source: str, work: Any) -> Any:
    """Run ``work`` holding PIPELINE_LOCK inside a long run of ``source``;
    busy (writing nothing) when another pipeline holds the lock. A cycle
    that stops or fails leaves the gate's probe due (_probe_due_again)."""
    with try_hold() as held:
        if not held:
            print(f"PIPELINE BUSY: skipped {source}")
            failures.skipped(source)
            return dict(BUSY_RESPONSE)
        try:
            with failures.run(source, long=True) as run:
                result = work()
        except BaseException:
            if source == "cycle-current":
                _probe_due_again()
            raise
        if run.failed and source == "cycle-current":
            _probe_due_again()
        return _answer(result, run.failed)


# refresh_tba=true (TBA cache design §2.3 "manual force") bypasses the cache
# manifest for the run: every TBA path is fetched unconditionally (etag-less)
# and the cache archives are rebuilt. For known upstream corrections.


def _reset_all_years(refresh_tba: bool) -> Dict[str, Any]:
    reset_all_years(refresh_tba=refresh_tba)
    return {"status": "success"}


# Holds PIPELINE_LOCK like every other pipeline, so no tick or job runs beside
# a rebuild of every season; busy (writing nothing) when one already runs.
@data_router.get("/reset_all_years")
def reset_all_years_endpoint(refresh_tba: bool = False):
    settings.refuse_when_watcher_writes("reset_all_years")
    return _held_run("cycle-current", lambda: _reset_all_years(refresh_tba))


def _reset_curr_year(refresh_tba: bool) -> Dict[str, Any]:
    update_curr_year(partial=False, tba_partial=False, refresh_tba=refresh_tba)
    refresh_teams()
    return {"status": "success"}


@data_router.get("/reset_curr_year")
def reset_curr_year_endpoint(refresh_tba: bool = False):
    settings.refuse_when_watcher_writes("reset_curr_year")
    return _held_run("cycle-current", lambda: _reset_curr_year(refresh_tba))


def _update_curr_year(tba_partial: bool) -> Dict[str, Any]:
    update_curr_year(partial=True, tba_partial=tba_partial)
    return {"status": "success"}


@data_router.get("/update_curr_year")
def update_curr_year_endpoint():
    settings.refuse_when_watcher_writes("update_curr_year")
    return _held_run("cycle-current", lambda: _update_curr_year(True))


@data_router.get("/update_curr_year_debug")
def update_curr_year_debug_endpoint():
    settings.refuse_when_watcher_writes("update_curr_year_debug")
    return _held_run("cycle-current", lambda: _update_curr_year(False))


# Daily historical revalidation sweep (TBA cache design §2.3): the
# statbotics-tba-sweep Cloud Scheduler job (05:30 UTC) GETs this once a day.
# One historical year per hit, round-robin, serial conditional GETs; if the
# year actually changed it is fully reprocessed in-request (minutes — same
# in-request model as reset_curr_year). revalidate_tba enters its own run
# (job-tba-sweep, with the season once known) after taking the lock.
@data_router.get("/revalidate_tba")
def revalidate_tba_endpoint():
    settings.refuse_when_watcher_writes("revalidate_tba")
    result = revalidate_tba()
    return _answer(result, bool(result.pop("failed", False)))


def _refresh_teams() -> Dict[str, Any]:
    return {"status": "success", **refresh_teams()}


@data_router.get("/refresh_teams")
def refresh_teams_endpoint():
    settings.refuse_when_watcher_writes("refresh_teams")
    return _held_run("job-team-refresh", _refresh_teams)


# Daily avatar fetch for the live seasons (items 5, 6): rewrites the icon
# files holding a changed avatar. Conditional requests, plus a full fetch
# once a week, decided by the job itself (full=true|false overrides). Takes
# no pipeline lock: it touches nothing a cycle writes.
@data_router.get("/update_icons")
def update_icons_endpoint(full: Optional[bool] = None):
    settings.refuse_when_watcher_writes("update_icons")
    with failures.run("job-icon-update", long=True) as run:
        result = {"status": "success", **avatars.update_live_icons(full=full)}
    return _answer(result, run.failed)


@data_router.get("/gc_blobs")
def gc_blobs_endpoint(dry_run: bool = False):
    """The grace is the collection's own (storage.BLOB_GRACE), counted from
    when the index stopped naming a file; no request shortens it."""
    settings.refuse_when_watcher_writes("gc_blobs")
    with failures.run("job-blob-collection", long=True) as run:
        result = {"status": "success", **gc_versioned_blobs(dry_run=dry_run)}
    return _answer(result, run.failed)


# Trailing-year cycles and window close (trailing-year refresh spec §5, §7).
# Both take the pipeline lock and enter their run (cycle-trailing)
# themselves, and return {"status": "busy"} when another pipeline holds it;
# a run that recorded a failure says so with "failed".
def _trailing_answer(work: Any) -> Any:
    """``work``'s answer; a trailing cycle or window close that stops or
    fails leaves the gate's probe due (_probe_due_again)."""
    try:
        result = work()
    except BaseException:
        _probe_due_again()
        raise
    failed = bool(result.pop("failed", False))
    if failed:
        _probe_due_again()
    return _answer(result, failed)


@data_router.get("/update_trailing_year")
def update_trailing_year_endpoint(full: bool = False):
    settings.refuse_when_watcher_writes("update_trailing_year")
    return _trailing_answer(lambda: data_main.update_trailing_year(full=full))


@data_router.get("/close_trailing_year")
def close_trailing_year_endpoint():
    settings.refuse_when_watcher_writes("close_trailing_year")
    return _trailing_answer(data_main.close_trailing_year)


# The tick's own calls say so (main.RunTrigger): their runs' lines carry
# trigger "tick"; and they carry the pipeline's user agent
# (data_main.pipeline_headers).
TICK = "tick"


def update_curr_year_background():
    requests.get(f"{constants.backend_url()}/v3/data/update_curr_year", headers=data_main.pipeline_headers(TICK))


def update_trailing_year_background(full: bool):
    requests.get(
        f"{constants.backend_url()}/v3/data/update_trailing_year?full={int(full)}",
        headers=data_main.pipeline_headers(TICK),
    )


def close_trailing_year_background():
    requests.get(f"{constants.backend_url()}/v3/data/close_trailing_year", headers=data_main.pipeline_headers(TICK))


def reset_curr_year_background():
    requests.get(f"{constants.backend_url()}/v3/data/reset_curr_year", headers=data_main.pipeline_headers(TICK))


def pay_owed_background():
    requests.get(f"{constants.backend_url()}/v3/data/pay_owed", headers=data_main.pipeline_headers(TICK))


def chain_gate_pending() -> bool:
    """The manifest's chain_pending: a trailing or past-year team_years
    change whose chained current-year re-render has not published (it
    crashed, was skipped as busy, or was never sent). Raises on a manifest
    read failure (the gate records it)."""
    if data_main.DISABLE_GCS:
        return False
    manifest = gcs_storage.read_manifest()
    return manifest is not None and manifest.chain_pending


def failure_kind(e: BaseException) -> str:
    """The failure record's kind for an exception a gate probe raised: the
    store's kind of what failed, else run-failed (interfaces 3.3)."""
    if isinstance(e, gcs_storage.ManifestReadError):
        return "read-failed"
    if isinstance(e, site_store.MirrorWriteError):
        return "write-failed"
    return "run-failed"


def _note_snapshot(state: Any, year: int) -> None:
    """An absent or refused snapshot is a note; the caller starts a full
    cycle of that season (F4.6)."""
    kind = "snapshot-absent" if isinstance(state, Absent) else "snapshot-refused"
    failures.current().note(kind, str(year))


def trailing_gate_action() -> Optional[str]:
    """What the gate should do for the trailing year: "close" when window
    close would act; None when the window is closed otherwise; "full" when
    the manifest's trailing_year marker is not the trailing year (bootstrap)
    or the trailing snapshot is absent or refused [D8]; "partial" when the
    trailing year's TBA probe sees new data; else None. An unreadable
    trailing snapshot fails the tick (recorded) and yields None: the next
    tick tries again. Raises on a manifest read failure (the gate records
    it)."""
    year = trailing.trailing_year()
    if data_main.DISABLE_GCS:
        return None
    manifest = gcs_storage.read_manifest()
    if not trailing.trailing_window_open():
        return "close" if data_main.close_would_act(manifest, year) else None
    if manifest is None or manifest.trailing_year != year:
        return "full"
    state = read_snapshot(year)
    if isinstance(state, Unreadable):
        failures.current().fail("snapshot-unreadable", str(year))
        return None
    if isinstance(state, (Absent, Refused)):
        _note_snapshot(state, year)
        return "full"
    assert isinstance(state, Loaded)
    event_objs = list(state.objs[2].values())
    etags = list(state.objs[5].values())
    _remember_windows(year, event_objs)
    if _probe(year, event_objs, etags):
        return "partial"
    return None


def _probe(year: int, event_objs: List[Any], etags: List[Any]) -> bool:
    """One season's TBA probe, counted in the tick's run line."""
    failures.count("probes")
    changed = bool(check_year_partial_tba(year, event_objs, etags))
    if changed:
        failures.count("probes_changed")
    return changed


def _start(background_tasks: BackgroundTasks, call: Any, *args: Any) -> None:
    """A cycle or chain the tick starts after it answers, counted in its run
    line. Starlette runs a background task after the answer, when Cloud Run
    throttles the processor (no request is open), so ``call`` is always one of
    the server's own calls above: it only sends the request, and the work runs
    inside that request, which answers when the work is done."""
    failures.count("scheduled")
    background_tasks.add_task(call, *args)


def _probe_failed(name: str, e: BaseException, season: int) -> None:
    """A gate probe that failed, recorded in the tick's run with the store's
    kind (else run-failed); the caller raises it, so the tick stops there and
    answers 5xx, and the next tick probes again."""
    traceback.print_exc()
    print(f"{name}: probe failed ({type(e).__name__}); the tick stops")
    failures.current().fail(failure_kind(e), str(season))


def _schedule_trailing(background_tasks: BackgroundTasks) -> Optional[str]:
    """Evaluate the trailing action and schedule its self-call. A probe
    that fails is recorded in the tick's run and raised (_probe_failed)."""
    try:
        action = trailing_gate_action()
    except Exception as e:
        _probe_failed("TRAILING GATE", e, trailing.trailing_year())
        raise
    if action == "close":
        _start(background_tasks, close_trailing_year_background)
    elif action in ("full", "partial"):
        _start(background_tasks, update_trailing_year_background, action == "full")
    if action is not None:
        # Each trailing action is a cycle-trailing run the tick expects.
        failures.change_seen(trailing.trailing_year())
    return action


def _schedule_chain(
    background_tasks: BackgroundTasks,
    trailing_action: Optional[str],
    curr_cycle_started: bool = False,
) -> bool:
    """Schedule GET /v3/data/reset_curr_year when the manifest's
    chain_pending is set and the pipeline lock is free. Skipped when a
    trailing action was scheduled (that request reads chain_pending after
    its work and chains itself) or the gate already started a full
    current-season cycle. Inside the tick's run a set chain_pending is a
    change seen for the current season whether or not it is scheduled here,
    and a failed manifest read is recorded and raised (_probe_failed)."""
    try:
        pending = chain_gate_pending()
    except Exception as e:
        _probe_failed("CHAIN GATE", e, constants.CURR_YEAR)
        raise
    if not pending:
        return False
    failures.change_seen(constants.CURR_YEAR)
    if trailing_action is not None or curr_cycle_started or PIPELINE_LOCK.locked():
        return False
    _start(background_tasks, reset_curr_year_background)
    return True


def _schedule_trailing_and_chain(
    background_tasks: BackgroundTasks, curr_cycle_started: bool = False
) -> Dict[str, Any]:
    action = _schedule_trailing(background_tasks)
    return {
        "trailing": action,
        "chain": _schedule_chain(background_tasks, action, curr_cycle_started),
    }


# Refresh cadence (owner choice 5, community round 1). Cloud Scheduler calls
# the gate every five minutes (deploy.sh step_scheduler, statbotics-update).
# A tick probes TBA when an event of a live year is within its dates, or when
# an hour has passed since the last probe in this process; otherwise it
# answers {"status": "skipped", "reason": "idle"} without reading anything.
# A tick that stopped or failed, and a cycle that stopped or failed, leave
# the probe due, so the next tick tries again (_probe_due_again).
# No page triggers a refresh. "Within its dates" is the browser's
# UTC fallback window (contract 5.3), wide enough for every time zone:
# start <= date(now + 14 h) and end >= date(now - 12 h).
IDLE_PROBE_INTERVAL_S = 3600 - 150  # hourly; absorbs scheduler jitter

# Event date windows of the live years, from the snapshots the last probes
# read: year -> [(start_date, end_date)]. Empty until the first probe.
_event_windows: Dict[int, List[Tuple[str, str]]] = {}
_last_probe_mono: float = float("-inf")


def _remember_windows(year: int, events: List[Any]) -> None:
    _event_windows[year] = [(e.start_date, e.end_date) for e in events]


def events_in_play(windows: List[Tuple[str, str]], now: datetime) -> bool:
    hi = (now + timedelta(hours=14)).date().isoformat()
    lo = (now - timedelta(hours=12)).date().isoformat()
    return any(start <= hi and end >= lo for start, end in windows)


def probe_due(
    windows: Optional[List[Tuple[str, str]]],
    last_probe_mono: float,
    now: datetime,
    now_mono: float,
) -> bool:
    """Whether this gate tick probes TBA: always when nothing is known yet
    (``windows`` None, a fresh process), when an hour has passed since the
    last probe, or when an event is within its dates."""
    if windows is None:
        return True
    if now_mono - last_probe_mono >= IDLE_PROBE_INTERVAL_S:
        return True
    return events_in_play(windows, now)


def _live_windows() -> Optional[List[Tuple[str, str]]]:
    years = [constants.CURR_YEAR]
    if trailing.trailing_window_open():
        years.append(trailing.trailing_year())
    if constants.CURR_YEAR not in _event_windows:
        return None
    return [w for y in years for w in _event_windows.get(y, [])]


def _probe_due_now() -> bool:
    return probe_due(
        _live_windows(),
        _last_probe_mono,
        clock.now(),
        time.monotonic(),
    )


def _probe_due_again() -> None:
    """A tick, or a cycle a tick scheduled, that stopped or failed leaves the
    probe due: the next five-minute tick probes again and, seeing the same
    change, runs the stopped work again whole. A fault that persists costs one
    probe per tick, plus one re-run of the stopped cycle (ticks while it runs
    skip as busy): the load of a tick while an event is within its dates."""
    global _last_probe_mono
    _last_probe_mono = float("-inf")


def _stamp_home_checked() -> None:
    """A successful probe found nothing new: the home live file's
    checked_at moves (the cycle writes it otherwise). A read or write that
    fails is recorded in the tick's run with the file's path and raised: the
    tick answers 5xx, and the next tick probes and stamps it again."""
    home.stamp_checked()


def _sync_live_copies() -> None:
    """Every gate tick brings the live copies in line with the index at this
    moment, so an event gets its live copy when it enters its unsettled
    window and loses it when it settles, with no publish. Skipped while a
    pipeline holds the lock (its own index write syncs). The copy record is
    read before the index (site_store.sync_live_copies_at_gate). A copy that
    fails is repaired at the next tick and is a failure once it has differed
    for 15 minutes (F1.5); a read of the copy record or the index that fails
    stops the tick, recorded."""
    with try_hold() as held:
        if not held:
            return
        try:
            site_store.sync_live_copies_at_gate(gcs_storage.read_manifest)
        except Exception as e:
            _probe_failed("LIVE COPIES", e, constants.CURR_YEAR)
            raise


ROW_STORE_KINDS = frozenset({"row-store-failed", "row-store-owed", "row-store-differs"})

GATE_BUSY = {"status": "skipped", "reason": "pipeline-busy", "trailing": None, "chain": False}


@site_router.get("/update_curr_year")
def update_curr_year_site_endpoint(background_tasks: BackgroundTasks, force: bool = False):
    settings.refuse_when_watcher_writes("gate")
    # A pipeline is running in this process (a trailing cycle, window close,
    # the sweep, a full reset): its publishes are mid-flight, so neither probe
    # can read a settled baseline. Skip without probing, and without entering
    # the tick's run; the next tick runs.
    if PIPELINE_LOCK.locked():
        failures.skipped("tick")
        return dict(GATE_BUSY)
    # Raising drops the background tasks (Starlette runs them only after a
    # response is sent), so a tick whose end write fails answers 500 with
    # them attached: the cycle a probe scheduled must not wait for the next
    # probe behind the record's failure.
    result: Dict[str, Any] = {}
    try:
        with failures.run("tick") as run:
            result = _gate(background_tasks, force)
    except failures.RecordUnwritable as e:
        # The tick's end write failed: the tick fails (it answers 500 and
        # turns late in the failure check); its traceback is in the log.
        _probe_due_again()
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={**result, "status": "error", "error": type(e).__name__},
            background=background_tasks,
        )
    except BaseException:
        # A probe or a store call that raised has stopped the tick (it goes
        # up, recorded, and the server answers 500 with nothing scheduled).
        _probe_due_again()
        raise
    # A failure recorded without a raise (an unreadable snapshot, F4.6)
    # answers 500 with what the tick did schedule. The row store's own failures (its
    # payment refused or not answered, a debt past its bound) leave the probe as it was:
    # probing TBA again brings the row store nothing (the phase 3 review's finding 2).
    if run.failed:
        if any(kind not in ROW_STORE_KINDS for kind, _ in run.failures):
            _probe_due_again()
        return JSONResponse(
            status_code=500, content={**result, "status": "error"}, background=background_tasks
        )
    return result


def _gate(background_tasks: BackgroundTasks, force: bool) -> Dict[str, Any]:
    _sync_live_copies()
    # The five-minute tick between hourly probes while no event is within
    # its dates. force=1 (make update-curr-year) always probes.
    if not force and not _probe_due_now():
        failures.gauge("idle", 1)
        _pay_live_debts()
        return {"status": "skipped", "reason": "idle", "trailing": None, "chain": False}
    global _last_probe_mono
    _last_probe_mono = time.monotonic()
    try:
        result = _curr_year_gate(background_tasks)
    except Exception as e:
        _probe_failed("CURRENT GATE", e, constants.CURR_YEAR)
        raise
    # Scheduled after the current-year task: background tasks run in order,
    # so a current-year cycle finishes before the trailing call arrives.
    started = result.get("reason") in ("snapshot-absent", "snapshot-refused")
    result.update(_schedule_trailing_and_chain(background_tasks, curr_cycle_started=started))
    if background_tasks.tasks:
        # A cycle (or chain) this tick scheduled publishes first; the payment follows it,
        # never ahead of it, and reads the tables the cycle left (the phase 3 review's
        # finding 2). Background tasks run in order, each self-call answered when its
        # cycle has ended. The payment is a self-call too (GET /v3/data/pay_owed): run
        # in the background task itself, after the tick's answer, it had no processor
        # and held the pipeline lock for half an hour (the match-day rehearsal, Tue
        # 2026-12-22).
        background_tasks.add_task(pay_owed_background)
    else:
        _pay_live_debts()
    return result


@data_router.get("/pay_owed")
def pay_owed_endpoint():
    """The payment of a tick that scheduled a cycle, after it, in a tick run of its own
    (the tick's run ended when it answered), inside this request: the tick's last
    background task calls it and it answers when the payment has ended."""
    settings.refuse_when_watcher_writes("pay_owed")
    with failures.run("tick") as run:
        _pay_live_debts()
    return _answer({"status": "success"}, run.failed)


# The clock the daily jobs' minutes are read against (UTC, as Cloud Scheduler runs them:
# deploy.sh step_scheduler's --time-zone=Etc/UTC): the calendar clock, which in the
# match-day rehearsal is the conductor's rehearsal clock; tests set it.
def _utc_now() -> datetime:
    return clock.now()


def daily_job_minutes() -> set:
    """(hour, minute) in UTC of each daily job's schedule in sources.json (``M H * * *``)."""
    out = set()
    for source in failures.SOURCES.values():
        fields = (source.schedule or "").split()
        if len(fields) == 5 and fields[2:] == ["*", "*", "*"] and fields[0].isdigit() and fields[1].isdigit():
            out.add((int(fields[1]), int(fields[0])))
    return out


def _pay_live_debts() -> None:
    """Every tick, after its probes (none on an idle tick), pays the rows whose inputs
    changed that the live seasons and the teams table owe the row store, within one
    ROW_STORE_SEND_BUDGET_S, while it holds the pipeline lock (interfaces 16.8 and
    "Settled after the preparatory ship"): a changed row a publish's budget stopped, or
    one whose send failed, is paid within minutes, and one three ticks have not paid is
    row-store-owed; rows owed only for a release are the season's next publish's and the
    sweep's. A tick that scheduled a cycle pays after it, inside a request of the
    payment's own (``pay_owed_endpoint``). Another holder of the lock (a cycle, the sweep)
    is publishing, and its own publish pays its season: the tick pays nothing and the
    debts keep their age. In the minute a daily job starts (``daily_job_minutes``, the
    second a tick starts too) the tick pays nothing, so the job finds the lock free and
    does not skip its day (the phase 3 review's finding 7); the next tick pays. Without
    Google's storage (DISABLE_GCS, local only) no publish sends, so there is no ledger."""
    if data_main.DISABLE_GCS:
        return
    now = _utc_now()
    if (now.hour, now.minute) in daily_job_minutes():
        print(f"ROW STORE tick: a daily job starts at {now:%H:%M} UTC; nothing paid")
        return
    with try_hold() as held:
        if not held:
            print("ROW STORE tick: the pipeline lock is held; nothing paid")
            return
        sweep.pay_owed(store="main", live_only=True)


def _curr_year_gate(background_tasks: BackgroundTasks) -> Dict[str, Any]:
    """The current season's half of the gate, by the snapshot's state (F4.6):
    absent or refused starts a full cycle (as `make reprocess-curr-year`
    does); unreadable fails the tick, and the next tick tries again; loaded
    probes TBA against the snapshot's etags and backgrounds a partial cycle
    on new data."""
    year = constants.CURR_YEAR
    state = read_snapshot(year)
    if isinstance(state, Unreadable):
        failures.current().fail("snapshot-unreadable", str(year))
        return {"status": "error", "reason": "snapshot-unreadable"}
    if isinstance(state, (Absent, Refused)):
        _note_snapshot(state, year)
        failures.change_seen(year)
        _start(background_tasks, reset_curr_year_background)
        reason = "snapshot-absent" if isinstance(state, Absent) else "snapshot-refused"
        return {"status": "backgrounded", "reason": reason}
    assert isinstance(state, Loaded)
    event_objs = list(state.objs[2].values())
    etags = list(state.objs[5].values())
    _remember_windows(year, event_objs)
    is_new_data = _probe(year, event_objs, etags)
    if not is_new_data:
        _stamp_home_checked()
        return {"status": "skipped"}

    failures.change_seen(year)
    _start(background_tasks, update_curr_year_background)
    return {"status": "backgrounded"}
