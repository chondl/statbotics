"""The watcher's cycle lines (the details, "Failures", "Lines"; the interface of units 4
and 5).

Each cycle sends one line of its own, source ``watcher``, event ``cycle``, with
``cycle_s``, ``changes``, ``scores_seen``, ``rows_upserted``, ``rows_written``,
``files_written``, ``class_a``, ``behind_s``, and the upload process's figures:
``slowest_put_s`` (its slowest put since the line before) and ``upload_queue`` (the files
waiting for the files writer or in its batch in flight), and ``row_code``, the code the
process builds rows with (`row_code`). For the measurement in a container it also carries
each step's seconds, the rows writer's send seconds, the rebuild's seconds and the memory of
the watcher and, when it runs apart, of the upload process (`FIELDS`, `UPLOAD_FIELDS`). The lines have their own daily ceiling,
``WATCHER_CYCLE_LINES_PER_DAY`` (a day of 30 s cycles), outside the run lines' ceiling;
a line past it is printed and counted, not sent.
"""

import threading
from datetime import datetime
from typing import Any, Dict, Optional

from src import settings
from src.failures import sentry

FIELDS = (
    "cycle_s",
    "changes",
    "scores_seen",
    "rows_upserted",
    "rows_written",
    "files_written",
    "class_a",
    "behind_s",
    # Seconds the cycle waited for the writers before reading the records again
    # (`Watcher._quiet_records`); 0 when it read nothing again.
    "read_again_s",
    "slowest_put_s",
    "upload_queue",
    # The cycle's steps in seconds (wall), in the order the cycle takes them: asking TBA,
    # computing the seasons, finding the changed rows (`Rows.plan`), building them
    # (`Rows.build`), rendering the files, and handing batches to the writers.
    "ask_s",
    "compute_s",
    "plan_s",
    "build_s",
    "render_s",
    "handover_s",
    # Seconds the rows writer spent sending since the line before (`Rows.send_s`).
    "rows_send_s",
    # The process's rebuild, in seconds, the same on each of its lines: it tells the
    # process's lines apart from another start's and shows the host's speed.
    "rebuild_s",
    # The watcher process's resident memory now and its peak (`/proc`, VmRSS and VmHWM).
    "watcher_rss_mb",
    "watcher_peak_mb",
)
# The upload process's memory, on the line whenever the uploads run in a process of their
# own (`Uploads.pid`): its resident memory now and its peak.
UPLOAD_FIELDS = ("upload_rss_mb", "upload_peak_mb")


def process_memory_mb(pid: str) -> Dict[str, float]:
    """A process's resident memory now (``rss``) and its peak (``peak``), in MB, from Linux's
    ``/proc/{pid}/status`` (``self`` for this process)."""
    found: Dict[str, float] = {}
    with open(f"/proc/{pid}/status", encoding="utf-8") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                found["rss"] = round(int(line.split()[1]) / 1024, 1)
            elif line.startswith("VmHWM:"):
                found["peak"] = round(int(line.split()[1]) / 1024, 1)
    if set(found) != {"rss", "peak"}:
        raise RuntimeError(f"/proc/{pid}/status holds no VmRSS or VmHWM")
    return found


def row_code() -> str:
    """The code this process builds rows with, ``<inputs_version>/<digest_version>``
    (`src.row_store.rows`), as the adoption's ``ADOPT row-code`` line gives the tick's: the
    writer switch prints the first production cycle's beside the adopted records'."""
    from src.row_store import rows

    return f"{rows.inputs_version()}/{rows.digest_version()}"


class CycleLines:
    def __init__(self, per_day: int) -> None:
        self.per_day = per_day
        self.held = 0
        self._day: Optional[str] = None
        self._sent = 0
        self._lock = threading.Lock()

    def send(self, cycle: int, attrs: Dict[str, Any], at: datetime) -> bool:
        """One cycle's line; False when held back by the ceiling."""
        missing = [f for f in FIELDS if f not in attrs]
        if missing:
            raise ValueError(f"a cycle line without {missing}")
        day = at.strftime("%Y-%m-%d")
        with self._lock:
            if day != self._day:
                self._day, self._sent = day, 0
            self._sent += 1
            over = self._sent > self.per_day
            if over:
                self.held += 1
        message = (
            f"watcher cycle {cycle}: {attrs['cycle_s']} s, {attrs['changes']} changes, "
            f"{attrs['rows_upserted']} rows, {attrs['files_written']} files, "
            f"slowest put {attrs['slowest_put_s']} s, {attrs['upload_queue']} files waiting"
        )
        if over:
            if self._sent == self.per_day + 1:
                print(f"watcher: cycle lines past WATCHER_CYCLE_LINES_PER_DAY ({self.per_day}) on {day}; held back")
            return False
        body = {
            "part": "pipeline",
            "source": "watcher",
            "event": "cycle",
            "cycle": cycle,
            **{f: attrs[f] for f in FIELDS},
            **{f: attrs[f] for f in UPLOAD_FIELDS if f in attrs},
            "row_code": row_code(),
            "release": settings.required("RELEASE_COMMIT"),
        }
        print(f"WATCHER {message}")
        sentry._send(
            sentry.scrub({"type": "log", "level": "info", "body": message, "attributes": body}),
            sentry.RUN_LINE_SENDER,
        )
        return True
