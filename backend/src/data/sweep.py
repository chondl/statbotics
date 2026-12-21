"""Daily historical-year TBA revalidation sweep (cache design §2.3).

Cloud Scheduler hits /v3/data/revalidate_tba once a day; each hit sweeps
exactly ONE historical year — round-robin over 2002..CURR_YEAR-1 with 2021
skipped — using SERIAL conditional GETs: one request in flight, ever, per
the 2026-07-21 user decision on TBA politeness. Never parallelize this. The
round-robin cursor lives in the global archive's manifest (reserved
__sweep__ key) so it survives process restarts and redeploys.

Change handling: a 304 refreshes last_validated only. A 200 rewrites the
local pickle immediately, but the new etag is recorded in the manifest ONLY
after the year's full reprocess succeeds — a failed reprocess leaves the old
etag stored, so the next visit of the year re-detects the change and retries.
Revalidation can therefore never update the stored cache while leaving
published data (Parquet / DB / blobs) stale.

TBA's answers are read by the shared reader (src.tba.main, requirements F2),
so an answer means the same here as in every other reader. A fault leaves
the path's pickle and etag as they were, so the next visit of the season
asks again: an outage or a 429 is a note naming the season (``unanswered``
in the response); a 401 or 403 is the failure ``tba-rejected`` naming the
season, and the visit asks nothing more; an answer it cannot read is
``tba-unreadable``, kept as evidence. A 404 for a held path is ``tba-gone``
naming the path (``gone`` in the response): its stored answer and all that
was published from it stay, and the failure stands until TBA answers the
path again or a person settles it (src/tba/settled_paths.json). A settled
path is not asked, and every run of any source clears the settled paths'
failures; a path answered again clears in every source's record.

A run that recorded a failure answers 500 (``"failed": True``); notes alone
answer 200. A reprocess that records a failure fails the sweep's run
(job-tba-sweep) for the season, and one that raises goes up after the
cursor moves on. Archives are only persisted through tba_cache.persist().
"""

import os
from typing import Any, Dict, List, Optional, Tuple

import src.data.main as data_main
import src.tba.main as tba_main
from src import failures
from src.constants import CURR_YEAR
from src.data import trailing
from src.data.pipeline_lock import try_hold
from src.row_store.send import pay_owed
from src.tba import cache as tba_cache
from src.tba.utils import dump_cache

SWEEP_START_YEAR = 2002
SKIP_YEARS = {2021}  # season cancelled; reset_all_years skips it too (§4)
# Failures a reprocess records after its season's files and snapshot are
# published: the season stays failing, but reprocessing it again changes nothing,
# so its etags are recorded.
AFTER_THE_PUBLISH = ("health-check-failed", "row-store-failed", "row-store-differs", "row-store-owed")


def normalize_cursor(year: Optional[int]) -> int:
    """Clamp a stored cursor to a sweepable historical year: missing or
    out-of-range restarts at the oldest year; skip years and live years (the
    trailing year while its window is open: nothing but trailing cycles may
    write it) advance."""
    if year is None or year < SWEEP_START_YEAR or year >= CURR_YEAR:
        year = SWEEP_START_YEAR
    while year in SKIP_YEARS or trailing.is_live_year(year):
        year += 1
        if year >= CURR_YEAR:
            year = SWEEP_START_YEAR
    return year


def next_sweep_year(year: int) -> int:
    """Round-robin successor: +1, skipping 2021, wrapping from CURR_YEAR-1
    back to the oldest year."""
    return normalize_cursor(year + 1)


def revalidate_tba() -> Dict[str, Any]:
    """Sweep one historical year; reprocess it if anything changed. Skips
    (cursor untouched, nothing recorded) while another pipeline holds
    PIPELINE_LOCK. Runs as job-tba-sweep with the season it revalidates; a
    run that recorded a failure says so with "failed": True (the route
    answers 500)."""
    with try_hold() as held:
        if not held:
            print("PIPELINE BUSY: skipped revalidate_tba")
            failures.skipped("job-tba-sweep")
            return {"status": "busy"}
        try:
            year = _sweep_year()
        except Exception:
            # The season is not known: the run records the failure without it.
            with failures.run("job-tba-sweep", long=True):
                raise
        with failures.run("job-tba-sweep", long=True, season=year) as run:
            result = _revalidate_tba_held(year, run)
            # What any publish left owed to the row store, every season's, paid with
            # no budget, so no season stays behind waiting for its next publish.
            pay_owed()
        if run.failed:
            result["failed"] = True
        return result


def _sweep_year() -> int:
    tba_cache.hydrate()  # global archive: the cursor (+ teams etag state)
    return normalize_cursor(tba_cache.sweep_cursor())


def _advance(year: int, result: Dict[str, Any]) -> None:
    """Move the round-robin cursor on and persist the archives (the cursor
    is in the global one)."""
    next_year = next_sweep_year(year)
    tba_cache.set_sweep_cursor(next_year)
    result["next_year"] = next_year
    tba_cache.persist()  # cursor (global) + any dirty year archive


def _unanswered(year: int, run: Any, fault: Any) -> None:
    """Record a fault the way the shared reader does, naming the season
    where the reader names an event: a note for an outage or a 429, the
    failure ``tba-rejected`` for a refused key, and ``tba-unreadable`` (with
    the answer kept as evidence) for one it cannot read."""
    if isinstance(fault, tba_main.TBAUnreadable):
        tba_main.record(fault)
    elif fault.kind in failures.KINDS_NOTE:
        run.note(fault.kind, str(year), attrs=fault.log_attrs())
    else:
        run.fail(fault.kind, str(year))


def _revalidate_tba_held(year: int, run: Any) -> Dict[str, Any]:
    tba_cache.hydrate(year)
    # A settled path's failure clears at the sweep's next run, whichever
    # season it visits.
    tba_main.clear_settled()

    result: Dict[str, Any] = {"status": "success", "year": year, "reprocessed": False}
    errors: List[str] = []
    unanswered: List[str] = []
    gone: List[str] = []

    held = tba_cache.manifest_paths(str(year))
    if not held:
        # Cold year: no manifest means nothing to revalidate (a full-history
        # rebuild seeds it). The cursor still advances — one year per day.
        print(f"TBA sweep: no manifest for {year} (cold); skipping")
        result["status"] = "skipped"
        _advance(year, result)
    else:
        paths = [url for url in held if url not in tba_main.SETTLED]
        changed: List[Tuple[str, Optional[str]]] = []
        for url in paths:  # SERIAL by design — see module docstring
            etag = tba_cache.stored_etag(url)
            failures.count("paths_checked")
            try:
                data, new_etag = tba_main._get_tba(url, etag)
            except tba_main.TBAFault as fault:
                # TBA did not answer this path readably (F2.1, F2.3): the
                # path's pickle and etag stay, so the next visit of the
                # season asks again.
                _unanswered(year, run, fault)
                failures.count("paths_unanswered")
                unanswered.append(url)
                if isinstance(fault, tba_main.TBARejected):
                    break  # the key is refused: so would every other path be
                continue
            if data is False:
                # 404: TBA no longer has a path the mirror holds. Its pickle,
                # its etag and all published from it stay (F2.2).
                tba_main.gone(url)
                failures.count("paths_gone")
                gone.append(url)
                continue
            tba_main.answered_again(url)
            if data is True:
                # 304: the stored pickle is still current.
                tba_cache.record_not_modified(url, new_etag)
            elif dump_cache(os.path.join(tba_main.TBA_CACHE_DIR, url), data):
                # 200: the pickle now holds the new data. Recording the etag
                # is deferred until the reprocess lands (module docstring).
                failures.count("paths_changed")
                changed.append((url, new_etag))
            else:
                errors.append(url)  # pickle write failed; etag not recorded

        result["checked"] = len(paths)
        result["unanswered"] = unanswered
        result["gone"] = gone
        result["changed"] = len(changed)
        result["changed_paths"] = [url for url, _ in changed]
        if changed:
            print(f"TBA sweep: {year} changed ({len(changed)} paths); reprocessing")
            # The reprocess joins this run: a failure it records, or an
            # exception it raises, fails the sweep for the season, and the
            # season stays failing until it reprocesses successfully. Its
            # etags stay unrecorded, so the next visit retries. An exception
            # goes up (the route answers 5xx) after the cursor moves on, so
            # one failing season does not hold the sweep of the others. A
            # health check failure is the exception: it is recorded after the
            # publish (invariants.run_invariants), so the reprocess did its
            # work and its etags are recorded; the season stays failing, and
            # reprocessing it again at every visit would change nothing. The
            # row store's failures are in the same position (the publish step
            # runs after the season's files and snapshot are written).
            counts_before = {k: e["count"] for k, e in run.failures.items()}
            try:
                data_main.reprocess_year(year)
            finally:
                _advance(year, result)
            work_failed = any(
                e["count"] > counts_before.get(k, 0)
                for k, e in run.failures.items()
                if k[0] not in AFTER_THE_PUBLISH
            )
            if work_failed:
                errors.append(f"reprocess:{year}")
            else:
                for url, new_etag in changed:
                    tba_cache.record_success(url, new_etag)
                result["reprocessed"] = True
                tba_cache.persist()  # the recorded etags
        else:
            _advance(year, result)

    if errors:
        result["status"] = "error"
        result["errors"] = errors
    return result
