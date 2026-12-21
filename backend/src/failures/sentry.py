"""Reporting to Sentry from the server and its jobs (interfaces 5.1).

``error`` is one Sentry error (with the traceback of the exception it is
given), ``log`` one Sentry log line. Both build the event here, remove what
must not leave the server (``scrub``), and hand it to ``SENDER``, which tests
replace (fixture ``sentry_sent``). ``route_error`` caps an uncaught error at
``SENTRY_ERRORS_PER_DAY`` errors a day for each distinct error in this
process; past the cap it is a log line. A run of the failure record sends at
most ``SENTRY_ERRORS_PER_RUN`` errors (``src/failures``, ``Run``).

``run_line`` is one run line (``src/failures/run_lines.py``): level info,
structured attributes, sent through ``RUN_LINE_SENDER`` under
``RUN_LINES_PER_DAY``; ``flush_run_lines`` sends what the SDK holds before a
run returns.

``init`` starts ``sentry-sdk`` with the release's commit, no personal data and
no frame variables; with ``SENTRY_DSN`` empty (local runs, tests) it starts
nothing and the SDK sends nothing. Sentry being down never fails a run: a
send that fails or times out is printed and dropped (F13.4).
"""

import re
import sys
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, cast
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
# A storage address's query string and fragment, removed by host: at R2 one could
# only be a request signature; at Google's storage a resumable upload's address
# carries ``upload_id``, which stands for authorisation to write that object for up
# to a week, and a signed address ``X-Goog-Signature``. Other addresses keep theirs
# (F13.3: the mirror's addresses carry no personal data and no secret; a secret
# value is removed wherever it appears).
STORAGE_QUERY = re.compile(
    r"(https?://(?:[A-Za-z0-9-]+\.)*(?:r2\.cloudflarestorage\.com|storage\.googleapis\.com)"
    r"[^\s?#]*)[?#][^\s]*"
)

# The client options events are built with: no frame variables.
_OPTIONS = _get_options(include_local_variables=False)


def _scrub_text(text: str, secrets: Tuple[str, ...]) -> str:
    for secret in secrets:
        text = text.replace(secret, REMOVED)
    return R2_HOST.sub(REMOVED, STORAGE_QUERY.sub(r"\1", text))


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
# Counted from several threads (a run's, its progress thread, the API latency
# lines' sender and watchdog), so under a lock: a lost count would hide a drop.
DROPS = 0
_drops_lock = threading.Lock()


def _dropped() -> None:
    global DROPS
    with _drops_lock:
        DROPS += 1


def _sdk_send(event: Dict[str, Any]) -> None:
    if event.get("type") == "log":
        if event.get("level") == "info":
            sentry_logger.info(event["body"], attributes=event["attributes"])
        else:
            sentry_logger.warning(event["body"], attributes=event["attributes"])
    else:
        sentry_sdk.capture_event(cast(Any, event))


# Every event goes through this; tests replace it (fixture ``sentry_sent``).
SENDER: Callable[[dict], None] = _sdk_send
# Every run line goes through this; tests replace it (fixture ``run_lines``).
RUN_LINE_SENDER: Callable[[dict], None] = _sdk_send


def _send(event: Dict[str, Any], sender: Optional[Callable[[dict], None]] = None) -> None:
    try:
        (sender or SENDER)(event)
    except Exception as e:
        _dropped()
        print(f"sentry: not sent: {type(e).__name__}")


# Start, finish and skip lines this process sends in one UTC day at most: a
# normal day sends about 600, an event day under 2,000; a loop that starts
# runs without end is cut here (3,000 lines a day of about 1.1 KB billed is
# about 2% of the free plan's 5 GB a month). Progress lines have a ceiling of
# their own, the setting RUN_PROGRESS_LINES_PER_DAY (1,500: one run open all
# day sends 1,440), so a stuck run's progress lines never take a finish line's
# place; together at most 4,500 run lines a day (about 5 MB). Past either a
# line is printed, not sent, and counted in RUN_LINES_HELD.
RUN_LINES_PER_DAY = 3000
RUN_LINES_HELD = 0
_run_line_day: Dict[Tuple[str, bool], int] = {}
_run_line_lock = threading.Lock()
# A run's last line waits this long at most for the SDK to send what it
# holds, so the line leaves the process while Cloud Run still gives it CPU
# (inside the request); Sentry down costs a run no more than this.
RUN_FLUSH_S = 2.0


def reset_run_lines() -> None:
    global RUN_LINES_HELD
    with _run_line_lock:
        _run_line_day.clear()
        RUN_LINES_HELD = 0


def run_line(message: str, attributes: Dict[str, Any], progress: bool = False) -> bool:
    """One run line: a Sentry log line at level info with structured
    attributes, scrubbed like every report, under RUN_LINES_PER_DAY, or, for a
    progress line, under RUN_PROGRESS_LINES_PER_DAY. False when held back by
    its ceiling."""
    global RUN_LINES_HELD
    from src import failures

    if progress:
        name, ceiling = "RUN_PROGRESS_LINES_PER_DAY", int(settings.tunable("RUN_PROGRESS_LINES_PER_DAY"))
    else:
        name, ceiling = "RUN_LINES_PER_DAY", RUN_LINES_PER_DAY
    day = failures.now().strftime("%Y-%m-%d")
    with _run_line_lock:
        n = _run_line_day.get((day, progress), 0) + 1
        for stale in [k for k in _run_line_day if k[0] != day]:
            del _run_line_day[stale]
        _run_line_day[(day, progress)] = n
        held = n > ceiling
        if held:
            RUN_LINES_HELD += 1
    if held:
        if n == ceiling + 1:
            what = "progress lines" if progress else "run lines"
            print(f"sentry: {what} past {name} ({ceiling}) on {day}; held back")
        return False
    attrs = {"part": "pipeline", **attributes}
    attrs["release"] = settings.required("RELEASE_COMMIT")
    _send(scrub({"type": "log", "level": "info", "body": message, "attributes": attrs}), RUN_LINE_SENDER)
    return True


# Every API latency line goes through this; tests replace it (fixture
# ``api_lines``).
API_LINE_SENDER: Callable[[dict], None] = _sdk_send


def api_line(message: str, attributes: Dict[str, Any], level: str = "info") -> None:
    """One API latency line (``src/failures/api_lines.py``): a Sentry log line
    with structured attributes and tag ``part: server``, scrubbed like every
    report. Its daily ceiling is the caller's (``API_LINES_PER_DAY``,
    ``API_STALLS_PER_DAY``)."""
    attrs = {"part": "server", **attributes}
    attrs["release"] = settings.required("RELEASE_COMMIT")
    _send(scrub({"type": "log", "level": level, "body": message, "attributes": attrs}), API_LINE_SENDER)


def flush_run_lines() -> None:
    """Hand what the SDK holds to Sentry, waiting RUN_FLUSH_S at most. The
    SDK's log batcher sends by itself only every five seconds, from a thread
    Cloud Run stops giving CPU once the request has answered; a flush inside
    the request is what makes a run's last line leave the process. A no-op
    when the SDK is not started (SENTRY_DSN empty).

    Four threads flush (a run's, its progress thread, the API latency lines'
    sender and watchdog), and the SDK's own flush holds its worker's lock
    for all of its wait, so flushes queue behind each other: against a hung
    Sentry the fourth would wait four times RUN_FLUSH_S. The wait for a
    flush already under way counts toward this caller's RUN_FLUSH_S; when it
    is spent, the caller goes on, its lines left to the SDK (sent with the
    flush under way or the next one)."""
    deadline = time.monotonic() + RUN_FLUSH_S
    if not _flush_lock.acquire(timeout=RUN_FLUSH_S):
        print(f"sentry: flush not started in RUN_FLUSH_S ({RUN_FLUSH_S} s): another flush is waiting on Sentry")
        return
    try:
        sentry_sdk.flush(timeout=max(0.0, deadline - time.monotonic()))
    finally:
        _flush_lock.release()


# One SDK flush at a time (``flush_run_lines``).
_flush_lock = threading.Lock()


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
    title: str,
    *,
    part: str,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
    fingerprint: Optional[List[str]] = None,
    first_step: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    request_url: Optional[str] = None,
    environment: Optional[str] = None,
) -> None:
    """One Sentry error, titled by the report rule (DEPLOY.md, "What a report
    says"): ``title`` says in plain words what happened, to what, and the
    cause where known; ``first_step``, when one is known, is the message's
    second line. ``extra`` (counts, subjects, never error text) goes with it.
    ``environment`` ``test`` marks a test report (the issue hygiene design).

    With ``exc``, the event carries its traceback and Sentry groups it by that
    stack trace and the error's type, as before; Sentry titles such an issue
    ``<type>: <value>``, so the title is put at the head of the error's value
    (a value does not take part in grouping when a stack trace does). Without
    ``exc``, Sentry would group by the message's text, so the caller gives a
    ``fingerprint`` that names the fault and no title wording."""
    event: Dict[str, Any] = {"level": "error"}
    if exc is not None:
        event = dict(event_from_exception(exc, _OPTIONS)[0])
        main = event["exception"]["values"][-1]
        text = main.get("value")
        main["value"] = f"{title} — {text}" if text else title
    elif fingerprint is None:
        raise ValueError("a report with no error names its fault by a fingerprint")
    if fingerprint is not None:
        event["fingerprint"] = fingerprint
    event["message"] = title if first_step is None else f"{title}\n{first_step}"
    event["release"] = settings.required("RELEASE_COMMIT")
    event["tags"] = {"part": part, **_tags(source, kind, subject), **(tags or {})}
    if extra is not None:
        event["extra"] = extra
    if environment is not None:
        event["environment"] = environment
    if request_url is not None:
        # before_send keeps its path and query string alone.
        event["request"] = {"url": request_url}
    _send(before_send(event))


def log(
    message: str,
    *,
    part: str,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
    extra: Optional[Dict[str, Union[str, float]]] = None,
) -> None:
    """One Sentry log line, its attributes named like an error's tags, with
    ``extra`` attributes beside them (a fault's cause and time, never text
    from outside)."""
    attributes: Dict[str, Union[str, float]] = {"part": part, **_tags(source, kind, subject), **(extra or {})}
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
    title: str,
    part: str,
    source: Optional[str] = None,
    kind: Optional[str] = None,
    subject: Optional[str] = None,
    request_url: Optional[str] = None,
    fingerprint: Optional[List[str]] = None,
) -> None:
    """An error no code caught: a Sentry error titled ``title`` up to
    SENTRY_ERRORS_PER_DAY a day for each distinct (type, top frame, subject) in this
    process, then a log line. An exception already reported (a run's,
    re-raised through its route) is not reported again. ``request_url``,
    the failing request's address, goes with the error as its path and
    query string (``before_send``); ``fingerprint``, when given, is the
    issue it belongs to (``main.report_route_error``: route pattern and
    cause)."""
    if getattr(exc, _REPORTED, False):
        return
    setattr(exc, _REPORTED, True)
    from src import failures

    day = failures.now().strftime("%Y-%m-%d")
    name = type(exc).__name__
    # The subject too (a route's pattern), as the route error's fingerprint has it: one
    # route's errors must not use up the cap of another route's issue.
    key = (name, _top_frame(exc), subject, day)
    with _route_lock:
        n = _ROUTE_COUNTS.get(key, 0) + 1
        _ROUTE_COUNTS[key] = n
    message = f"{name}: {exc}"
    if n <= int(settings.tunable("SENTRY_ERRORS_PER_DAY")):
        error(exc, title, part=part, source=source, kind=kind, subject=subject, request_url=request_url,
              fingerprint=fingerprint)
    else:
        log(message, part=part, source=source, kind=kind, subject=subject)


def main(argv: Tuple[str, ...]) -> int:
    """``--test [--mark M]``: one test error and one test log line, both ending
    in ``M`` when given (``make sentry-test`` reads the log line back by it)."""
    if argv[:1] == ("--test",) and len(argv) in (1, 3) and argv[1:2] in ((), ("--mark",)):
        mark = "" if len(argv) == 1 else f" {argv[2]}"
        # The test's job is to prove delivery: a send dropped or refused fails it.
        init()
        before = DROPS
        release = settings.required("RELEASE_COMMIT")
        error(
            None,
            f"Test report from the server (release {release[:12]}){mark}",
            part="server",
            kind="test",
            # One issue for every test report, whatever its release or mark.
            fingerprint=["server test error"],
            environment="test",
        )
        log(f"Test log line from the server (release {release[:12]}){mark}", part="server", kind="test")
        sentry_sdk.flush()
        return 0 if DROPS == before else 1
    print("usage: python -m src.failures.sentry --test [--mark MARK]")
    return 2


if __name__ == "__main__":
    sys.exit(main(tuple(sys.argv[1:])))
