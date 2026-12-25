"""The work figures a run's progress and finish lines carry (the run lines design,
docs/superpowers/specs/2026-12-15-pipeline-run-lines-design.md).

Pipeline code adds to the run open on its thread with ``failures.count(name,
n)`` (a counter: the run's total) and ``failures.gauge(name, value)`` (a
gauge: the last value set). Every name is declared once in ``FIGURES``; an
undeclared name raises ``ValueError``, and a test checks that every name the
code uses is a literal declared here, so production never meets one.
Outside a run (a script, a test of one function) counting does nothing.

``SOURCE_FIGURES`` lists the figures each source's finish line always
carries, 0 when nothing was counted, so a zero is never confused with a
figure that was not measured. Any other figure counted in a run is carried
too (a sweep that reprocesses a season carries the reprocess's figures).

The store figures (calls to Google's storage and R2) are counted by hooks on
the two clients (``store_call``), for every run open in the process while
the call was made: the blob collection and the icon update take no pipeline
lock, so a tick that runs beside them is counted in both.
"""

import threading
from dataclasses import dataclass
from typing import Dict, List, Tuple

COUNT = "count"
GAUGE = "gauge"


@dataclass(frozen=True)
class Figure:
    kind: str
    help: str


_TBA = ("tba_200", "tba_304", "tba_404", "tba_429", "tba_fault")

FIGURES: Dict[str, Figure] = {
    # The Blue Alliance, by its answer (src/tba/main.py read_answer).
    "tba_200": Figure(COUNT, "TBA answers with data"),
    "tba_304": Figure(COUNT, "TBA answers 304: unchanged since the etag"),
    "tba_404": Figure(COUNT, "TBA answers 404: no such thing"),
    "tba_429": Figure(COUNT, "TBA answers 429: limited"),
    "tba_fault": Figure(COUNT, "TBA requests with no answer, a 5xx, a refusal or an unreadable answer"),
    # The tick (src/data/router.py).
    "probes": Figure(COUNT, "seasons probed at TBA for new data"),
    "probes_changed": Figure(COUNT, "probes that saw new data"),
    "scheduled": Figure(COUNT, "cycles and chains the tick started"),
    "idle": Figure(GAUGE, "1 when the tick probed nothing: no event within its dates and the hourly probe not due"),
    # The live copies (src/google/site_store.py).
    "live_copied": Figure(COUNT, "live copies written"),
    "live_deleted": Figure(COUNT, "live copies deleted"),
    # A cycle or reprocess (src/data/main.py, src/google/storage.py).
    "full": Figure(GAUGE, "1 for a full cycle, 0 for a partial one"),
    "events": Figure(GAUGE, "events in the season's data"),
    "matches": Figure(GAUGE, "matches in the season's data"),
    "files_built": Figure(COUNT, "prepared files built"),
    "files_unchanged": Figure(COUNT, "prepared files built with the bytes already published, so not written"),
    "files_written": Figure(COUNT, "objects written by a publish (prepared files and tables)"),
    "bytes_written": Figure(COUNT, "bytes of those objects"),
    "index_entries": Figure(GAUGE, "entries of the index (manifest.json) after its write"),
    "snapshot_bytes": Figure(GAUGE, "size of the state snapshot written"),
    "health_checks": Figure(COUNT, "health checks run"),
    "health_checks_failed": Figure(COUNT, "health checks that failed"),
    # The blob collection (src/google/storage.py gc_versioned_blobs).
    "objects_listed": Figure(GAUGE, "versioned objects listed"),
    "objects_referenced": Figure(GAUGE, "listed objects the index names"),
    "objects_in_grace": Figure(GAUGE, "listed objects no index names, kept because the index stopped naming them less than the grace ago"),
    "objects_stale": Figure(GAUGE, "listed objects to delete"),
    "objects_deleted": Figure(COUNT, "objects deleted"),
    "backlog_left": Figure(GAUGE, "objects to delete that are not yet deleted"),
    "bytes_freed": Figure(GAUGE, "bytes of the objects to delete"),
    "team_parts_deleted": Figure(COUNT, "R2 team part files deleted"),
    "evidence_deleted": Figure(COUNT, "TBA evidence objects of closed seasons deleted"),
    # The sweep (src/data/sweep.py).
    "paths_checked": Figure(COUNT, "TBA paths of the season revalidated"),
    "paths_changed": Figure(COUNT, "paths TBA answered with new data"),
    "paths_unanswered": Figure(COUNT, "paths TBA did not answer readably"),
    "paths_gone": Figure(COUNT, "paths the mirror holds that TBA answered 404 for (tba-gone)"),
    # The team refresh (src/data/main.py).
    "teams_read": Figure(GAUGE, "teams TBA listed"),
    "teams_changed": Figure(GAUGE, "teams with a changed field, republished"),
    # The icon update (src/data/avatars.py).
    "avatars_read": Figure(COUNT, "team avatars found at TBA"),
    "avatar_paths_failed": Figure(COUNT, "TBA media paths not answered"),
    "icon_files_written": Figure(COUNT, "icon files written"),
    "icon_sheets_written": Figure(COUNT, "icon sheets written"),
    "icon_sheets_deleted": Figure(COUNT, "icon sheets no index names, deleted"),
    # The publish step to the row store (src/row_store/send.py, client.py).
    "row_store_built": Figure(COUNT, "rows built for the row store (those whose inputs or code changed)"),
    "row_store_sampled": Figure(COUNT, "rows not built, built after the check and compared with the record"),
    "row_store_owed": Figure(GAUGE, "rows the ledger of what is owed holds, every season's"),
    "row_store_owed_age_s": Figure(GAUGE, "seconds since the ledger entry that has owed longest last owed nothing"),
    "row_store_upserts": Figure(COUNT, "rows sent to the row store as new or changed"),
    "row_store_deletes": Figure(COUNT, "rows deleted from the row store"),
    "row_store_rows_written": Figure(COUNT, "rows the row store reports written (its rowsWritten)"),
    "row_store_batches": Figure(COUNT, "batches sent to the row store"),
    "row_store_retries": Figure(COUNT, "calls to the row store answered only on a later try"),
    "row_store_checked": Figure(COUNT, "tables the check after a publish compared with the row store"),
    "row_store_differs": Figure(COUNT, "tables whose count or checksum differed in the row store"),
    "row_store_send_s": Figure(GAUGE, "seconds the last send to the row store took, its check included"),
    "row_store_digested": Figure(
        COUNT, "rows whose input digest was computed again (their values differ from the ones last digested)"
    ),
    "row_store_plan_s": Figure(
        GAUGE, "seconds the last publish step spent reading its records and digesting the season before its first call"
    ),
    "row_store_owed_read_s": Figure(
        GAUGE, "seconds the tick's payment of live debts spent reading the pipeline tables, inside its budget"
    ),
}

_ROW_STORE = (
    "row_store_built", "row_store_sampled", "row_store_owed", "row_store_owed_age_s", "row_store_upserts", "row_store_deletes", "row_store_rows_written", "row_store_batches",
    "row_store_retries", "row_store_checked", "row_store_differs", "row_store_send_s",
)

_CYCLE = (
    "full", "events", "matches", *_TBA, "files_built", "files_unchanged", "files_written",
    "bytes_written", "index_entries", "live_copied", "live_deleted", "health_checks",
    "health_checks_failed", "snapshot_bytes", *_ROW_STORE,
)

SOURCE_FIGURES: Dict[str, Tuple[str, ...]] = {
    "tick": (
        "probes", "probes_changed", "scheduled", "idle", *_TBA, "live_copied", "live_deleted", "row_store_owed_read_s",
    ),
    "cycle-current": _CYCLE,
    "cycle-trailing": _CYCLE,
    "job-row-store-fill": _ROW_STORE,
    "job-replay": _ROW_STORE,
    "job-season-figures-fill": ("files_written", "bytes_written"),
    "job-blob-collection": (
        "objects_listed", "objects_referenced", "objects_in_grace", "objects_stale",
        "objects_deleted", "backlog_left", "bytes_freed", "team_parts_deleted", "evidence_deleted",
    ),
    "job-tba-sweep": ("paths_checked", "paths_changed", "paths_unanswered", "paths_gone", *_TBA),
    "job-team-refresh": ("teams_read", "teams_changed", *_TBA, "files_written", "bytes_written", *_ROW_STORE),
    "job-icon-update": (
        "avatars_read", "avatar_paths_failed", "icon_files_written", "icon_sheets_written",
        "icon_sheets_deleted", *_TBA,
    ),
    "job-reprocess": (
        "events", "matches", *_TBA, "files_built", "files_written", "bytes_written",
        "health_checks", "health_checks_failed", *_ROW_STORE,
    ),
    # The match-day watcher (src/watcher/): a day's run of its cycles, and the nightly
    # pass; each cycle's own figures are on its cycle line (src/watcher/lines.py).
    "watcher": (*_TBA, "files_built", "files_unchanged", "files_written", "bytes_written", "live_copied", "live_deleted"),
    "watcher-nightly": (*_TBA,),
    # The starter's record is written by the starter itself (watcher-starter/).
    "starter": (),
    # A past-season run (src/watcher/past_run.py): TBA asked serially, the season's files.
    "past-season-run": (*_TBA, "files_built", "files_written", "bytes_written"),
    # The adoption and the return job (src/watcher/adopt.py, return_to_tick.py): copies only.
    "writer-switch-jobs": (),
}


def check(name: str, kind: str) -> None:
    figure = FIGURES.get(name)
    if figure is None:
        raise ValueError(f"undeclared figure: {name}")
    if figure.kind != kind:
        raise ValueError(f"{name} is a {figure.kind}, not a {kind}")


# --- the store figures -----------------------------------------------------------

STORES = ("gcs", "r2")


class StoreFigures:
    """One run's calls to the two stores: calls, faults (GCS: answers 408,
    429 or 5xx, each of which its client retries) or retries (R2: attempts
    beyond the first, from the answer's metadata), and the slowest call."""

    def __init__(self) -> None:
        self.calls = {s: 0 for s in STORES}
        self.retries = {s: 0 for s in STORES}
        self.slowest = {s: 0.0 for s in STORES}

    def as_attributes(self) -> Dict[str, float]:
        # Under the lock store_call holds while it adds: a progress line reads
        # these from its own thread while calls are still being counted.
        with _open_lock:
            return {
                "gcs_calls": self.calls["gcs"],
                "gcs_faults": self.retries["gcs"],
                "gcs_slowest_s": round(self.slowest["gcs"], 1),
                "r2_calls": self.calls["r2"],
                "r2_retries": self.retries["r2"],
                "r2_slowest_s": round(self.slowest["r2"], 1),
            }


_open_lock = threading.Lock()
_open: List[StoreFigures] = []


def open_store_figures() -> StoreFigures:
    figures = StoreFigures()
    with _open_lock:
        _open.append(figures)
    return figures


def close_store_figures(figures: StoreFigures) -> None:
    with _open_lock:
        if figures in _open:
            _open.remove(figures)


def store_call(store: str, seconds: float, retries: int) -> None:
    """One call to a store, added to every open run."""
    with _open_lock:
        for f in _open:
            f.calls[store] += 1
            f.retries[store] += retries
            if seconds > f.slowest[store]:
                f.slowest[store] = seconds


def store_retried(store: str) -> None:
    """A call the caller makes again itself, which its client did not retry (R2's 429
    to a second write of a key within a second: ``R2Mirror.put``), added to every open
    run's retries, so the note ``store-retrying`` counts it with the client's own."""
    with _open_lock:
        for f in _open:
            f.retries[store] += 1


def _gcs_answer(response, *args, **kwargs):
    """A requests response hook on Google's storage client's session."""
    status = response.status_code
    fault = 1 if status in (408, 429) or status >= 500 else 0
    store_call("gcs", response.elapsed.total_seconds(), fault)
    return response


def count_gcs(session) -> None:
    """Count every answer of Google's storage on ``session`` (a requests
    session: the storage client's ``_http``)."""
    hooks = session.hooks.setdefault("response", [])
    if _gcs_answer not in hooks:
        hooks.append(_gcs_answer)


_T0 = "statbotics_run_lines_t0"


def _r2_before(context=None, **kwargs) -> None:
    if context is not None:
        context[_T0] = _clock()


def _r2_after(context=None, parsed=None, **kwargs) -> None:
    t0 = None if context is None else context.get(_T0)
    seconds = 0.0 if t0 is None else _clock() - t0
    meta = (parsed or {}).get("ResponseMetadata", {}) if isinstance(parsed, dict) else {}
    store_call("r2", seconds, int(meta.get("RetryAttempts", 0)))


def _r2_error(context=None, **kwargs) -> None:
    _r2_after(context=context)


def count_r2(client) -> None:
    """Count every call of an S3 client (R2): its time, and its retries."""
    events = client.meta.events
    events.register("before-call.s3", _r2_before)
    events.register("after-call.s3", _r2_after)
    events.register("after-call-error.s3", _r2_error)


def _clock() -> float:
    import time

    return time.monotonic()
