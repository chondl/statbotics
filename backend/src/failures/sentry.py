"""Reporting to Sentry from the server and its jobs (interfaces 5.1).

``error`` is one Sentry error (with the traceback of the exception it is
given), ``log`` one Sentry log line. Both build the event here, remove what
must not leave the server (``scrub``), and hand it to ``SENDER``, which tests
replace (fixture ``sentry_sent``). ``route_error`` caps an uncaught error at
``SENTRY_ERRORS_PER_DAY`` errors a day for each distinct error in this
process; past the cap it is a log line. A run of the failure record sends at
most ``SENTRY_ERRORS_PER_RUN`` errors (``src/failures``, ``Run``).

``init`` starts ``sentry-sdk`` with the release's commit, no personal data and
no frame variables; with ``SENTRY_DSN`` empty (local runs, tests) it starts
nothing and the SDK sends nothing. Sentry being down never fails a run: a
send that fails or times out is printed and dropped (F13.4).
"""

import re
import sys
import threading
import traceback
from typing import Any, Callable, Dict, Optional, Tuple, cast
from urllib.parse import urlsplit

import sentry_sdk
from sentry_sdk import logger as sentry_logger
from sentry_sdk.client import _get_options
from sentry_sdk.transport import HttpTransport
from sentry_sdk.utils import event_from_exception

from src import settings

# Settings whose values never leave the server.
SECRET_SETTINGS = ("TBA_AUTH_KEY", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")
REMOVED = "[removed]"
R2_HOST = re.compile(r"([A-Za-z0-9-]+\.)*r2\.cloudflarestorage\.com")
# A storage address's query string and fragment: one there could only be a request
# signature. Other addresses keep theirs (F13.3: the mirror's addresses carry no
# personal data and no secret; a secret value is removed wherever it appears).
R2_QUERY = re.compile(r"(https?://(?:[A-Za-z0-9-]+\.)*r2\.cloudflarestorage\.com[^\s?#]*)[?#][^\s]*")

# The client options events are built with: no frame variables.
_OPTIONS = _get_options(include_local_variables=False)


def _scrub_text(text: str, secrets: Tuple[str, ...]) -> str:
    for secret in secrets:
        text = text.replace(secret, REMOVED)
    return R2_HOST.sub(REMOVED, R2_QUERY.sub(r"\1", text))


def _secrets() -> Tuple[str, ...]:
    return tuple(v for v in (settings.required(n) for n in SECRET_SETTINGS) if v)


def scrub(value: Any, secrets: Optional[Tuple[str, ...]] = None) -> Any:
    """Every string in ``value`` with each secret setting's value and every
    Cloudflare R2 storage host replaced by ``[removed]``."""
    secrets = _secrets() if secrets is None else secrets
    if isinstance(value, str):
        return _scrub_text(value, secrets)
    if isinstance(value, dict):
        return {scrub(k, secrets): scrub(v, secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, secrets) for v in value]
    return value


def before_send(event: Any, hint: Any = None) -> Any:
    """Of the request only its path and query string; no header, cookie, user or
    secret (F13.3)."""
    event = dict(event)
    event.pop("user", None)
    request = event.pop("request", None)
    if isinstance(request, dict) and isinstance(request.get("url"), str):
        u = urlsplit(request["url"])
        event["request"] = {"url": u.path + (f"?{u.query}" if u.query else "")}
    return scrub(event)


def _before_send_log(log: Any, hint: Any = None) -> Any:
    return scrub(log)


# What the SDK reports lost item by item: an error or a log line.
_COUNTED = ("error", "log_item")


class _PrintingTransport(HttpTransport):
    """The SDK's transport, printing and counting every error and log line it
    loses, once each. The SDK records each lost item with ``record_lost_event``
    (a failed send, a full queue, a rate limit it holds back for, a log line
    held back past the batch's limit); a 429 alone is reported only through
    ``on_dropped_event``, since Sentry records that loss itself."""

    # A failed send's own reason (``network``, ``status_500``) while its items
    # are recorded lost; the SDK records them all as ``network_error``.
    _loss: Optional[str] = None

    def _handle_request_error(self, envelope: Any, loss_reason: str = "network", record_reason: str = "network_error") -> None:
        self._loss = loss_reason
        try:
            super()._handle_request_error(envelope, loss_reason, record_reason)
        finally:
            self._loss = None

    def on_dropped_event(self, reason: str) -> None:
        if reason == "status_429":
            _dropped()
            print(f"sentry: not sent: {reason}")

    def record_lost_event(
        self, reason: str, data_category: Any = None, item: Any = None, *, quantity: int = 1
    ) -> None:
        category = item.data_category if item is not None else data_category
        if category in _COUNTED:
            _dropped()
            print(f"sentry: not sent: {self._loss or reason} ({category})")
        super().record_lost_event(reason, data_category, item, quantity=quantity)


# Sends this process dropped (the transport's count): `--test` fails on one.
DROPS = 0


def _dropped() -> None:
    global DROPS
    DROPS += 1


def _sdk_send(event: Dict[str, Any]) -> None:
    if event.get("type") == "log":
        sentry_logger.warning(event["body"], attributes=event["attributes"])
    else:
        sentry_sdk.capture_event(cast(Any, event))


# Every event goes through this; tests replace it (fixture ``sentry_sent``).
SENDER: Callable[[dict], None] = _sdk_send


def _send(event: Dict[str, Any]) -> None:
    try:
        SENDER(event)
    except Exception as e:
        _dropped()
        print(f"sentry: not sent: {type(e).__name__}")


_init_lock = threading.Lock()
_initialized = False


def init() -> None:
    """Idempotent; a no-op when ``SENTRY_DSN`` is empty."""
    global _initialized
    with _init_lock:
        if _initialized:
            return
        _initialized = True
        dsn = settings.required("SENTRY_DSN")
        if dsn == "":
            return
        from sentry_sdk.integrations.atexit import AtexitIntegration

        sentry_sdk.init(
            dsn=dsn,
            release=settings.required("RELEASE_COMMIT"),
            send_default_pii=False,
            include_local_variables=False,
            # The machine's name says nothing an error needs.
            server_name="",
            before_send=before_send,
            before_send_log=_before_send_log,
            enable_logs=True,
            # Uncaught route errors reach Sentry only through route_error (its
            # cap); no integration captures anything by itself.
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[AtexitIntegration()],
            transport=_PrintingTransport,
        )


def _tags(source: Optional[str], kind: Optional[str], subject: Optional[str]) -> Dict[str, str]:
    given = {"source": source, "kind": kind, "subject": subject}
    return {k: v for k, v in given.items() if v is not None}


def error(
    exc: Optional[BaseException],
    message: str,
    *,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """One Sentry error with the traceback of ``exc`` when given; ``extra``
    (counts, subjects, never error text) goes with it."""
    event: Dict[str, Any] = {"level": "error"}
    if exc is not None:
        event = dict(event_from_exception(exc, _OPTIONS)[0])
    event["message"] = message
    event["release"] = settings.required("RELEASE_COMMIT")
    event["tags"] = _tags(source, kind, subject)
    if extra is not None:
        event["extra"] = extra
    _send(before_send(event))


def log(
    message: str,
    *,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
) -> None:
    """One Sentry log line."""
    attributes: Dict[str, str] = _tags(source, kind, subject)
    attributes["release"] = settings.required("RELEASE_COMMIT")
    _send(scrub({"type": "log", "level": "warn", "body": message, "attributes": attributes}))


# The route-error cap's counts: (type, top frame, UTC day) -> errors. The text
# is left out of the key: a text that varies (a caller's value in it) would
# make every call a new error.
_ROUTE_COUNTS: Dict[Tuple[str, str, str], int] = {}
_route_lock = threading.Lock()
_REPORTED = "_statbotics_reported"


def reset_route_cap() -> None:
    with _route_lock:
        _ROUTE_COUNTS.clear()


def _top_frame(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return ""
    f = frames[-1]
    return f"{f.filename}:{f.name}:{f.lineno}"


def fault_of(exc: Optional[BaseException]) -> str:
    """One fault's name: the error's type and the function and line it was
    raised at, never its text. Empty without an error."""
    if exc is None:
        return ""
    frames = traceback.extract_tb(exc.__traceback__)
    where = "" if not frames else f" at {frames[-1].name}:{frames[-1].lineno}"
    return f"{type(exc).__name__}{where}"


def mark_reported(exc: BaseException) -> None:
    """``exc`` is accounted for (a repeat of a standing failure, sent as a log
    line): ``route_error`` sends nothing for it when it reaches a route."""
    setattr(exc, _REPORTED, True)


def route_error(
    exc: BaseException,
    *,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
) -> None:
    """An error no code caught: a Sentry error up to SENTRY_ERRORS_PER_DAY a
    day for each distinct (type, top frame) in this process, then a log line.
    An exception already reported (a run's, re-raised through its route) is
    not reported again."""
    if getattr(exc, _REPORTED, False):
        return
    setattr(exc, _REPORTED, True)
    from src import failures

    day = failures.now().strftime("%Y-%m-%d")
    name = type(exc).__name__
    key = (name, _top_frame(exc), day)
    with _route_lock:
        n = _ROUTE_COUNTS.get(key, 0) + 1
        _ROUTE_COUNTS[key] = n
    message = f"{name}: {exc}"
    if n <= int(settings.tunable("SENTRY_ERRORS_PER_DAY")):
        error(exc, message, source=source, kind=kind, subject=subject)
    else:
        log(message, source=source, kind=kind, subject=subject)


def main(argv: Tuple[str, ...]) -> int:
    """``--test [--mark M]``: one test error and one test log line, both ending
    in ``M`` when given (``make sentry-test`` reads the log line back by it)."""
    if argv[:1] == ("--test",) and len(argv) in (1, 3) and argv[1:2] in ((), ("--mark",)):
        mark = "" if len(argv) == 1 else f" {argv[2]}"
        # The test's job is to prove delivery: a send dropped or refused fails it.
        init()
        before = DROPS
        error(None, f"server test error{mark}")
        log(f"server test log line{mark}", kind="test")
        sentry_sdk.flush()
        return 0 if DROPS == before else 1
    print("usage: python -m src.failures.sentry --test [--mark MARK]")
    return 2


if __name__ == "__main__":
    sys.exit(main(tuple(sys.argv[1:])))
