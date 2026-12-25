"""The watcher's cycle lines (the details, "Failures", "Lines"; the interface of units 4
and 5).

Each cycle sends one line of its own, source ``watcher``, event ``cycle``, with
``cycle_s``, ``changes``, ``scores_seen``, ``rows_upserted``, ``rows_written``,
``files_written``, ``class_a``, ``behind_s``, and the upload process's figures:
``slowest_put_s`` (its slowest put since the line before) and ``upload_queue`` (the files
waiting for the files writer or in its batch in flight), and ``row_code``, the code the
process builds rows with (`row_code`). The lines have their own daily ceiling,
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
    "slowest_put_s",
    "upload_queue",
)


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
            "row_code": row_code(),
            "release": settings.required("RELEASE_COMMIT"),
        }
        print(f"WATCHER {message}")
        sentry._send(
            sentry.scrub({"type": "log", "level": "info", "body": message, "attributes": body}),
            sentry.RUN_LINE_SENDER,
        )
        return True
