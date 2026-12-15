"""How the publish path treats a call to one of the stores that fails (F1.1,
F1.10).

A call to Google's storage or R2 that still fails after its retries stops
the cycle where it is: the failure is recorded in the running entry point's
run of the failure record (``read-failed`` or ``write-failed``, with the
file's path as its subject) and the exception goes on up, so nothing more of
the cycle is written and no snapshot is (the snapshot is the cycle's last
write, F1.4). The next tick sees the same change and runs the cycle again.

A read of the API's tables (Parquet through DuckDB) is tried again after the
waits ``PUBLISH_READ_RETRY_S`` (``5,10,20`` seconds), because the tables
re-sync for up to 30 s after a write; a read still failing after the last
wait stops the cycle the same way.
"""

import re
import time
from typing import Callable, List, Optional, TypeVar

from src import settings

T = TypeVar("T")

_DIGEST = re.compile(r"\.[0-9a-f]{12}$")


def _fits(candidate: str) -> bool:
    # Imported here: the failure record reads the private bucket through
    # site_store, which uses this module.
    from src import failures

    return any(re.fullmatch(p, candidate) for p in failures.SUBJECT_PATTERNS)


def subject_of(path: str) -> Optional[str]:
    """The failure record's subject for a store path: the logical path of a
    prepared file (``v2/`` and its digest, or ``.bin``, dropped), or its
    part before the first dot when the whole does not fit the subject
    grammar (``upcoming_matches.limit=20…`` -> ``upcoming_matches``). None
    for a path that fits neither."""
    logical = path[len("v2/") :] if path.startswith("v2/") else path
    logical = _DIGEST.sub("", logical)
    if logical.endswith(".bin"):
        logical = logical[: -len(".bin")]
    for candidate in (logical, logical.split(".", 1)[0]):
        if _fits(candidate):
            return candidate
    return None


def record(kind: str, path: str) -> None:
    """Record a failed store call in the running entry point's run. The
    caller raises the store's own exception after it."""
    from src import failures

    print(f"STORE CALL FAILED: {kind} {path}")
    failures.current().fail(kind, subject_of(path))


def read_waits() -> List[float]:
    """The waits between tries of a table read, in seconds."""
    return [float(w) for w in settings.tunable("PUBLISH_READ_RETRY_S").split(",") if w.strip()]


def read_tables(path: str, read: Callable[[], T]) -> T:
    """``read()`` of the API's tables for the prepared file at ``path``,
    tried again after each of ``read_waits()``; after the last it is
    recorded as ``read-failed`` and its exception raised."""
    waits = read_waits()
    error: Optional[BaseException] = None
    for attempt in range(len(waits) + 1):
        try:
            return read()
        except Exception as e:
            error = e
            print(f"TABLE READ FAILED for {path} (try {attempt + 1}): {type(e).__name__}: {e}")
            if attempt < len(waits):
                time.sleep(waits[attempt])
    raise _failed_read(path, error)


def _failed_read(path: str, error: Optional[BaseException]) -> BaseException:
    record("read-failed", path)
    assert error is not None
    return error
