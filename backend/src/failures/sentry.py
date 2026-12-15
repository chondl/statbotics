"""Reporting to Sentry from the server and its jobs (interfaces 5.1).

Step 0 stub: every function does nothing. U1 implements them with
``sentry-sdk``: ``init`` with the release and no personal data, the
``before_send`` scrubbing, the daily cap on route errors, and
``python -m src.failures.sentry --test``.
"""

import sys
from typing import Callable, Dict, List, Optional, Tuple

# Every event the server would send. Tests replace it (fixture ``sentry_sent``);
# the default keeps what it is given in a list no test reads.
_KEPT: List[dict] = []
SENDER: Callable[[dict], None] = _KEPT.append

# The route-error cap's counts: (type, message, top frame, UTC day) -> errors sent.
_ROUTE_COUNTS: Dict[Tuple[str, str, str, str], int] = {}


def reset_route_cap() -> None:
    _ROUTE_COUNTS.clear()


def init() -> None:
    """Idempotent; a no-op when ``SENTRY_DSN`` is empty."""


def error(
    exc: Optional[BaseException],
    message: str,
    *,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
) -> None:
    """One Sentry error with the traceback of ``exc`` when given."""


def log(
    message: str,
    *,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
) -> None:
    """One Sentry log line."""


def route_error(exc: BaseException) -> None:
    """An uncaught route error: an error up to the day's cap, then a log line."""


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        init()
        error(None, "server test error")
        sys.exit(0)
    print("usage: python -m src.failures.sentry --test")
    sys.exit(2)
