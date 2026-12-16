"""The runs open in this process (the API latency lines design, "The
slow-request line"): source, run id and start of each run of the failure
record, written by ``failures.run`` as a run starts and ends, read by the API
latency lines to say which pipeline run was open when a request arrived.

Standard library only and no import of the failure record, so the request
path reads it for the cost of a list copy under a lock that a run holds only
for a dictionary insert or delete.
"""

import threading
import time
from typing import Callable, Dict, List, Tuple

# The clock a run's start is read on; tests set it.
_clock: Callable[[], float] = time.monotonic

_lock = threading.Lock()
# id(run) -> (source, run id, start on ``_clock``).
_open: Dict[int, Tuple[str, str, float]] = {}


def opened(key: int, source: str, run_id: str) -> None:
    with _lock:
        _open[key] = (source, run_id, _clock())


def closed(key: int) -> None:
    with _lock:
        _open.pop(key, None)


def snapshot() -> List[Tuple[str, str, float]]:
    """The open runs, oldest first."""
    with _lock:
        runs = list(_open.values())
    runs.sort(key=lambda r: r[2])
    return runs


def reset_for_tests() -> None:
    with _lock:
        _open.clear()
