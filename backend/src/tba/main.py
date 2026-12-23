"""The one place the server reaches The Blue Alliance, and how its answers
are read (requirements F2).

Every answer is read for what it says. ``read_answer`` turns one HTTP answer
into data, a 304 (``True``), "no such thing" (``False``: a 404) or one of the
``TBAFault`` kinds below, raised:

| Answer | Fault | Recorded as |
|---|---|---|
| 5xx, a timeout, no answer | ``TBAUnavailable`` | note ``tba-unavailable`` |
| 429 | ``TBALimited`` | note ``tba-limited`` |
| 401, 403 | ``TBARejected`` | failure ``tba-rejected`` |
| anything else it cannot read | ``TBAUnreadable`` | failure ``tba-unreadable``, kept as evidence |

The caller decides what an unanswered read means for its decision (F2.1: the
decision stays as it was); ``record`` writes the fault to the failure record
of the run in progress, and ``answered`` does both for a read whose decision
can wait.

A 404 for a path the mirror holds (its stored answer, the pickle) means TBA
no longer has what it had: no error answer removes stored or published data,
so the stored answer stays and ``gone`` records the failure ``tba-gone``
naming the path (F2.2). It stands until TBA answers that path again
(``answered_again``) or a person settles it in ``settled_paths.json``, and
then clears from every source's record, whichever source recorded it.
"""

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, TypeVar, Union

import requests
from requests import Session

from src import failures, settings
from src.tba import cache as tba_cache
from src.tba import evidence
from src.tba.utils import dump_cache, load_cache

# The address every TBA read starts with: the setting TBA_URL, TBA's own address when
# unset (production); a malformed value stops the import naming the setting.
read_prefix = settings.tba_url()

# Local pickle-cache root. Resolved once at import; override via TBA_CACHE_DIR.
TBA_CACHE_DIR = settings.tunable("TBA_CACHE_DIR")

# Seconds a request waits for TBA's answer; past it the read is an outage.
TIMEOUT_S = 30.0

# The key is the setting TBA_AUTH_KEY only; no key is written in the source.
session = Session()
session.headers.update(
    {"X-TBA-Auth-Key": settings.required("TBA_AUTH_KEY"), "X-TBA-Auth-Id": ""}
)


def _settled() -> frozenset:
    raw = json.loads((Path(__file__).parent / "settled_paths.json").read_text(encoding="utf-8"))
    return frozenset(entry["path"] for entry in raw["settled"])


# Paths a person has settled after TBA stopped answering them (each with the
# date and the reason, in settled_paths.json): the sweep no longer asks them,
# their stored answer stays, and a 404 for one is no failure.
SETTLED = _settled()

_SUBJECT_EVENT = re.compile(r"\d{4}[a-z0-9]+")
_SUBJECT_YEAR = re.compile(r"\d{4}")


def subject_of(path: str) -> Optional[str]:
    """The failure record's subject for a TBA path: its first event key
    (``event/2026casf/matches`` -> ``2026casf``), else its first season
    (``events/2027`` -> ``2027``), else None."""
    segments = path.strip("/").split("/")
    for segment in segments:
        if _SUBJECT_EVENT.fullmatch(segment) and not segment.isdigit():
            return segment
    for segment in segments:
        if _SUBJECT_YEAR.fullmatch(segment):
            return segment
    return None


class TBAFault(Exception):
    """TBA's answer to one path when it is neither data, a 304 nor "no such
    thing". ``kind`` is the failure record's kind."""

    kind = ""

    def __init__(
        self,
        path: str,
        status: Optional[int],
        raw: bytes = b"",
        headers: Optional[Any] = None,
        cause: Optional[str] = None,
        elapsed_s: Optional[float] = None,
    ) -> None:
        unanswered = "" if cause is None else f" ({cause} after {elapsed_s} s)"
        super().__init__(f"TBA answered {status or 'nothing'} for {path}{unanswered}")
        self.path = path
        self.status = status
        self.raw = raw
        self.headers = evidence.answer_headers(headers)
        # A read with no answer (_get_tba): what kind of fault, and how long it took.
        self.cause = cause
        self.elapsed_s = elapsed_s

    @property
    def subject(self) -> Optional[str]:
        return subject_of(self.path)

    def log_attrs(self) -> Dict[str, Any]:
        """The attributes of its note's log line: a read with no answer gives
        its ``cause`` and ``elapsed_s``; an answer gives none."""
        if self.cause is None:
            return {}
        return {"cause": self.cause, "elapsed_s": self.elapsed_s}


class TBAUnavailable(TBAFault):
    kind = "tba-unavailable"


class TBALimited(TBAFault):
    kind = "tba-limited"


class TBARejected(TBAFault):
    kind = "tba-rejected"

    @property
    def subject(self) -> Optional[str]:
        return None  # the key is refused, not one event


class TBAUnreadable(TBAFault):
    kind = "tba-unreadable"


def read_answer(
    url: str, response: Any, etag: Optional[str] = None
) -> Tuple[Union[Any, bool], Optional[str]]:
    """One HTTP answer, read for what it says: ``(data, etag)``, ``(True,
    etag)`` for a 304 to a conditional request, ``(False, None)`` for a 404;
    any other answer raises its ``TBAFault``."""
    status = response.status_code
    # Each answer is counted by its kind in the run line's figures.
    if status == 304 and etag is not None:
        failures.count("tba_304")
        return True, etag
    if status == 200:
        try:
            data = response.json()
        except ValueError as e:
            failures.count("tba_fault")
            raise TBAUnreadable(url, status, response.content, response.headers) from e
        failures.count("tba_200")
        return data, response.headers.get("ETag")
    if status == 404:
        failures.count("tba_404")
        return False, None
    if status == 429:
        failures.count("tba_429")
        raise TBALimited(url, status)
    failures.count("tba_fault")
    if status in (401, 403):
        raise TBARejected(url, status)
    if status >= 500:
        raise TBAUnavailable(url, status)
    raise TBAUnreadable(url, status, response.content, response.headers)


def _get_tba(
    url: str, etag: Optional[str] = None
) -> Tuple[Union[Any, bool], Optional[str]]:
    return read_answer(url, ask(url, etag), etag)


def ask(url: str, etag: Optional[str] = None) -> requests.Response:
    """The one place that asks TBA: TBA's answer to ``url`` (under ``read_prefix``), unread,
    or ``TBAUnavailable`` when there is none. ``_get_tba`` reads it; the match-day watcher
    reads it and keeps its body (``src/watcher/answers.py``)."""
    # Conditional headers are per-request: requests merges them with the
    # session headers for this call only, so the shared session is never
    # left carrying a stale If-None-Match.
    headers = {} if etag is None else {"If-None-Match": etag}
    started = _monotonic()
    try:
        return session.get(read_prefix + url, headers=headers, timeout=TIMEOUT_S)
    except requests.RequestException as e:
        failures.count("tba_fault")
        elapsed_s = round(_monotonic() - started, 3)
        raise TBAUnavailable(url, None, cause=unanswered_cause(e), elapsed_s=elapsed_s) from e


# The clock a read is timed by (tests set it).
_monotonic = time.monotonic


def unanswered_cause(e: requests.RequestException) -> str:
    """Why a read had no answer: ``slow-answer`` when TBA took the request and
    did not answer within TIMEOUT_S (a read time-out), ``connection`` when no
    connection was made or it broke (a connect time-out, a name not found, a
    reset, TLS), else the exception's class name."""
    if isinstance(e, requests.ReadTimeout):
        return "slow-answer"
    if isinstance(e, requests.ConnectionError):
        return "connection"
    return type(e).__name__


def record(fault: TBAFault) -> None:
    """Write a fault to the failure record of the run in progress: a note
    for an outage or a 429, a failure otherwise; an unreadable answer is
    also kept as evidence (F2.5)."""
    run = failures.current()
    if fault.kind in failures.KINDS_NOTE:
        run.note(fault.kind, fault.subject, attrs=fault.log_attrs())
        return
    run.fail(fault.kind, fault.subject)
    if isinstance(fault, TBAUnreadable):
        evidence.keep(fault.path, fault.status, fault.raw, fault.headers, fault.subject)


def unreadable(path: str, data: Any) -> None:
    """A part of a readable answer that the code cannot read (a match or a
    ranking row, F2.3): a failure naming the event, and the answer kept as
    evidence. The caller leaves that part out."""
    subject = subject_of(path)
    failures.current().fail("tba-unreadable", subject)
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    evidence.keep(path, 200, raw, None, subject)


def open_run() -> Optional[failures.Run]:
    """The run in progress, or None outside one: a script, or a test of a
    reader alone, records nothing, so it has nothing to clear."""
    return failures.current() if failures.in_run() else None


def readable(path: str) -> None:
    """A whole answer for an event was read: its ``tba-unreadable`` failure
    clears (F2.3)."""
    clear_unreadable(subject_of(path))


def clear_unreadable(subject: Optional[str]) -> None:
    """Clear an event's ``tba-unreadable`` failure in the run in progress."""
    run = open_run()
    if run is not None:
        run.clear("tba-unreadable", subject)


def gone(path: str) -> None:
    """TBA answered 404 for a path the mirror holds: the caller keeps the
    stored answer, and the run in progress records ``tba-gone`` naming the
    path, unless a person has settled it. Outside a run (a script) the line
    in the log is the record."""
    print(f"TBA GONE {path}: TBA answered 404 for a path the mirror holds; the stored answer stays")
    run = open_run()
    if run is None:
        return
    if path in SETTLED:
        run.clear("tba-gone", path)
    else:
        run.fail("tba-gone", path)


def answered_again(path: str) -> None:
    """TBA answered a path (data or a 304): its ``tba-gone`` failure, if any,
    clears in the run in progress and in every other source's record, so a
    failure recorded by a source that no longer reads the path (the tick
    after its event completed, a trailing cycle after the window closed)
    clears when any source reads it."""
    run = open_run()
    if run is not None:
        run.clear_everywhere("tba-gone", path)


def clear_settled() -> None:
    """Clear every settled path's ``tba-gone`` in the run in progress."""
    run = open_run()
    if run is not None:
        _clear_settled_in(run)


def _clear_settled_in(run: failures.Run) -> None:
    """Every settled path's ``tba-gone`` clears in ``run`` and, once per
    process, in every other source's record (SETTLED is code: no run of this
    release records a settled path)."""
    for path in sorted(SETTLED):
        run.clear_everywhere("tba-gone", path, once=True)


# At the entry of every run, whatever its source: settling a path and
# shipping clears its failure at the next run, whichever source recorded it.
failures.OPEN_HOOKS.append(_clear_settled_in)


class Unanswered:
    """What ``answered`` gives when TBA did not answer readably. Test with
    ``isinstance(x, tba_main.Unanswered)``, read from the module at the call."""

    def __repr__(self) -> str:
        return "UNANSWERED"


UNANSWERED = Unanswered()

T = TypeVar("T")


def answered(read: Callable[[], T]) -> Union[T, Unanswered]:
    """``read()``, or ``UNANSWERED`` when TBA did not answer it readably; the
    fault is recorded in the run in progress. The caller keeps the decision
    the read would have informed as it was (F2.1)."""
    try:
        return read()
    except TBAFault as fault:
        record(fault)
        return UNANSWERED


def recorded(read: Callable[[], T]) -> T:
    """``read()``; a fault is recorded in the run in progress, then raised:
    for a read with nothing stored to keep (a full cycle builds from TBA)."""
    try:
        return read()
    except TBAFault as fault:
        record(fault)
        raise


def get_tba(
    url: str, etag: Optional[str] = None, cache: bool = True, fresh: bool = False
) -> Tuple[Union[Any, bool], Optional[str]]:
    cache_path = os.path.join(TBA_CACHE_DIR, url)
    # REFRESH_TBA (design §2.3): bypass every cache/etag layer — the fetch is
    # unconditional and the 200 below rebuilds the pickle + manifest state.
    # fresh=True is the per-call equivalent, for paths where TBA's etags
    # cannot be trusted as content fingerprints (2026wvrox: a roster went
    # 0 -> 30 teams without the teams/simple etag changing, so conditional
    # revalidation 304'd against stale data forever).
    force = tba_cache.force_refresh() or fresh
    has_pickle = os.path.exists(cache_path + "/data.p")
    if cache and has_pickle and not force:
        # Cache Hit: no network, no manifest change
        return load_cache(cache_path), None

    # Manifest-backed conditional GET (design §2.2): when the caller passes
    # no etag and the cached pickle exists to satisfy a 304, revalidate with
    # the stored etag instead of refetching unconditionally. Explicit-etag
    # callers (partial cycles) are untouched — dual-write with objs[5]/DB.
    send_etag = None if force else etag
    from_manifest = False
    if not force and etag is None and has_pickle:
        send_etag = tba_cache.stored_etag(url)
        from_manifest = send_etag is not None

    # A fault raises here, leaving the pickle and the manifest as they were.
    data, new_etag = _get_tba(url, send_etag)

    if data is False and has_pickle:
        # A 404 for a path the mirror holds: TBA no longer has it. No error
        # answer removes stored or published data (the owner's decision, Tue
        # 2026-12-15), so the stored answer stays, as unchanged, and the
        # failure names the path until someone decides (F2.2).
        gone(url)
        return load_cache(cache_path), None
    if data is not False:
        answered_again(url)

    # Either Etag (304) or no such thing (404, for a path never held)
    if type(data) is bool:
        if data is True:
            tba_cache.record_not_modified(url, new_etag)
            if from_manifest:
                # The caller sent no etag and expects data; serve the pickle
                # the 304 just validated.
                return load_cache(cache_path), new_etag
        return data, new_etag

    # Cache Miss: rewrite pickle + manifest etag state. If the pickle write
    # failed, the manifest must not claim the new etag for the old pickle —
    # a later manifest-backed 304 would then serve stale data. The returned
    # (data, new_etag) for the DB/objs[5] flow is unaffected: its etag
    # describes the response body the caller already holds.
    if dump_cache(cache_path, data):
        tba_cache.record_success(url, new_etag)
    return data, new_etag
