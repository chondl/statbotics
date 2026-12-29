"""The failure record (interfaces 3).

Every pipeline entry point runs inside ``run(source)``; what goes wrong in it
is recorded with ``Run.fail`` (a failure) or ``Run.note`` (a note). Each source
has one object, ``failures/{source}.json``, in the private bucket
(``site_store.private()``), written once at a run's end and, for long runs,
once at its start, each write conditional on the ETag read. The failure check
(``verdict``) reads the objects and judges each source by the rules of
``sources.json``: ``late``, ``failed``, ``not-finished`` or
``record-unreadable``.

A failure first recorded is one Sentry error; a repeat while it stands, and
every note, a Sentry log line (F13.2). A failure or note carries only a kind
and a subject that matches ``SUBJECT_PATTERNS``, never error text, so nothing
the failure check or ``/info`` shows can hold a key or a host (F13.3).

Every run that is not joined to another sends a run line at its start and
one at its finish, the finish line with the run's outcome, time and work
figures (``count``, ``gauge``; ``src/failures/run_lines.py``), even when an
exception stops it; a figure that crosses a leading indicator's threshold is
a note of its own kind, sent once while it stands (the run lines design).
"""

import contextvars
import copy
import json
import re
import secrets
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

from src.failures import figures, run_lines, sentry
from src.failures import open_runs
from src import writer_state

# The API's leading indicator (src/failures/api_lines.py), a note recorded
# outside any run (``record_note``) against the source ``api``.
API_TRENDS = ("api-slow",)

KINDS_FAILURE = (
    "read-failed",
    "write-failed",
    "render-failed",
    "snapshot-unreadable",
    "live-copy-behind",
    "health-check-failed",
    "tba-rejected",
    "tba-unreadable",
    "tba-gone",
    "run-failed",
    # The publish step to the row store (src/row_store/send.py): a send or commit
    # the row store refused or did not answer, after its retries; the check after a
    # publish found a table's count or checksum different.
    "row-store-failed",
    "row-store-differs",
    # Rows of a season (or the teams) a publish planned and the row store has not had
    # for over send.OWED_MAX_S (26 h; subject row_store/{entry}): the daily sweep did not
    # pay the debt; or a live entry's rows whose inputs changed not had for over
    # send.OWED_LIVE_S (15 min; subject row_store/{entry}/changed): the ticks did not.
    "row-store-owed",
    # The match-day watcher (src/watcher/): a change at TBA whose rows were not committed
    # 270 s, or whose files were not purged 235 s, after it appeared (subject the match,
    # match/{key}, or the path); the nightly pass found a row or file the watcher computed
    # differently from the whole season on the same answers (subject the table or file);
    # an event every ask of which failed for WATCHER_BLIND_S (subject the event); a
    # conditional write of the row store's records, the ledger or the private manifest
    # met another writer's version (subject the key's place).
    "watcher-behind",
    "watcher-differs",
    "watcher-blind",
    "watcher-lease-lost",
    # The starter (watcher-starter/): Cloudflare did not accept a purge of the fixed
    # addresses a cycle wrote (subject purge); the request list broke its contract and was
    # refused whole (subject the list's key); a request asked a past-season run of a live
    # season and was dropped (subject the season); the watcher refused a past-season
    # result, kept and offered again each cycle (subject watcher).
    "purge-failed",
    "requests-refused",
    "request-refused",
    "past-refused",
    # A past-season run's container ended without its result (source past-season-run,
    # subject the season); the grant runs the request once more, then drops it.
    "past-run-ended",
)
KINDS_NOTE = (
    "snapshot-absent",
    "snapshot-refused",
    "tba-unavailable",
    "tba-limited",
    "evidence-refused",
    "health-check-noted",
    # A publish stopped at ROW_STORE_SEND_BUDGET_S with rows still to build or send,
    # owed on the ledger (its log line gives the count) and paid by the next publish of
    # the season or the daily sweep; or a complete send that left no time for its check.
    "row-store-behind",
) + run_lines.TRENDS + API_TRENDS
REASONS = ("late", "failed", "not-finished", "record-unreadable")

# A failure's Sentry title (the report rule, DEPLOY.md "What a report says"):
# what happened, to what, and where, as "<head>: <what> (<source>)". Per
# kind: the head, the rest with a subject ({} is the subject in words) and
# the rest without one.
TITLES = {
    "read-failed": ("Update stopped", "could not read {}", "could not read a file"),
    "write-failed": ("Update stopped", "could not write {}", "could not write a file"),
    "render-failed": ("File not rebuilt", "could not build {}", "could not build a file"),
    "snapshot-unreadable": (
        "Snapshot unreadable",
        "could not read the snapshot of {}",
        "could not read a snapshot",
    ),
    "live-copy-behind": (
        "Live copies behind",
        "they have differed from the index for over 15 minutes",
        "they have differed from the index for over 15 minutes",
    ),
    "health-check-failed": ("Health check failed", "{}", "a check failed"),
    "tba-rejected": ("TBA refused the mirror's key", "reading {}", "reading TBA"),
    "tba-unreadable": ("TBA answer not readable", "{}", "an answer"),
    "tba-gone": (
        "TBA no longer has it",
        "404 for {}; the stored answer stays",
        "404 for a path the mirror holds; the stored answer stays",
    ),
    "run-failed": ("Update stopped", "an error no code caught, {}", "an error no code caught"),
    "row-store-failed": (
        "Row store not updated",
        "{} refused or not answered",
        "a send refused or not answered",
    ),
    "row-store-differs": (
        "Row store differs",
        "{} is not as the tables hold it",
        "a table is not as the tables hold it",
    ),
    "row-store-owed": (
        # {bound}: run_lines.owed_bound, by the subject.
        "Row store behind for over {bound}",
        "{} has rows the row store has not had",
        "rows the row store has not had",
    ),
    "watcher-behind": (
        "Watcher behind",
        "{} not written within its time after it appeared at TBA",
        "a change not written within its time after it appeared at TBA",
    ),
    "watcher-differs": (
        "Watcher differs",
        "{} is not what the whole season computes from the same answers",
        "a row or file is not what the whole season computes from the same answers",
    ),
    "watcher-blind": (
        "Watcher blind",
        "every question about {} went unanswered",
        "every question about an event went unanswered",
    ),
    "watcher-lease-lost": (
        "Watcher lost its write right",
        "another writer wrote {} first",
        "another writer wrote first",
    ),
    "purge-failed": (
        "Purge failed",
        "Cloudflare did not take the purge of {}",
        "Cloudflare did not take a purge",
    ),
    "requests-refused": (
        "Request list refused",
        "{} breaks its rules, so no request is taken",
        "the request list breaks its rules, so no request is taken",
    ),
    "request-refused": (
        "Request dropped",
        "a past-season run of {} was asked while it is live",
        "a past-season run of a live season was asked",
    ),
    "past-refused": (
        "Past-season result refused",
        "{} refused it; it is offered again each cycle",
        "the watcher refused it; it is offered again each cycle",
    ),
    "past-run-ended": (
        "Past-season run ended without a result",
        "the run of {} ended before it reported",
        "a run ended before it reported",
    ),
}
# The first thing to do, where it is known: the report's second line.
FIRST_STEPS = {"health-check-failed": "First step: run `make health-check-live`."}
FAILURE_CHECK_FIRST_STEP = "First step: run `make failure-check`."


def _in_words(subject: str) -> str:
    """A subject as a title says it: a season, an event, or a file's path."""
    if re.fullmatch(r"\d{4}", subject):
        return f"season {subject}"
    if re.fullmatch(r"\d{4}[a-z0-9]+", subject):
        return f"event {subject}"
    return subject


def title(source: str, kind: str, subject: Optional[str]) -> str:
    """A failure's Sentry title, e.g. ``Update stopped: could not write
    manifest.json (cycle-current)``."""
    head, with_subject, without = TITLES[kind]
    what = without if subject is None else with_subject.format(_in_words(subject))
    return f"{head.format(bound=run_lines.owed_bound(subject))}: {what} ({source})"


# A leading indicator's note title (run_lines.TRENDS), by the same rule; its log
# line is sent once while the note stands. ``{share}`` is the source's slow
# share in words.
NOTE_TITLES = {
    "run-slow": ("Run slow", "it used {share} of its time limit or more"),
    "memory-high": (
        "Memory high",
        f"the process used {int(run_lines.MEMORY_SHARE * 100)}% of its memory limit or more",
    ),
    "store-retrying": ("Store retrying", "store calls failed and were tried again"),
    "collection-backlog": (
        "Collection backlog",
        f"{run_lines.COLLECTION_BACKLOG:,} objects or more were found to delete",
    ),
    # api_lines.NOTE_P90_S; a test keeps the two equal.
    "api-slow": ("API slow", "90% of requests took over 5 s in five minutes"),
}


def note_title(source: str, kind: str) -> str:
    """A leading indicator's note title, e.g. ``Run slow: it used 15% of its time
    limit or more (tick)``."""
    head, what = NOTE_TITLES[kind]
    share = run_lines.SLOW_SHARE.get(source, run_lines.SLOW_SHARE_DEFAULT)
    return f"{head}: {what.format(share=f'{round(share * 100)}%')} ({source})"


def _duration(minutes: int) -> str:
    return f"{minutes // 60} h" if minutes % 60 == 0 else f"{minutes} min"


def check_title(item: "Item") -> str:
    """The Sentry title of an item the failure check finds newly failing."""
    src = SOURCES.get(item.source)
    if item.reason == "late" and src is not None:
        late = src.late
        if late["rule"] == "switch-bound":
            return "Writer switch late: the switch record has not moved past its step by its bound"
        if late["rule"] == "calendar-age":
            return f"Starter late: the grant has written no calendar for {late['seconds']} s"
        if late["rule"] == "watch-day":
            return (
                f"Watcher late: {item.source} has finished no cycle for "
                f"{late['seconds']} s on a watch day"
            )
        if late["rule"] == "change-seen":
            return (
                f"Cycle late: {item.source} has not finished "
                f"{_duration(late['minutes'])} after a change at TBA was seen"
            )
        return f"Job late: {item.source} has not finished for {_duration(late['minutes'])}"
    if item.reason == "not-finished" and src is not None:
        return (
            f"Run not finished: {item.source} started and has not finished "
            f"within {_duration(src.late['minutes'])}"
        )
    if item.reason == "failed" and item.kind is not None:
        return f"Failure check failing: {title(item.source, item.kind, item.subject)}"
    if item.reason == "no-start":
        return f"Judging not started: {item.source} has no judging start in {STARTED_KEY}"
    key = {
        "_started": STARTED_KEY, "pause": PAUSE_KEY, "calendar": CALENDAR_KEY, SWITCH_RECORD: writer_state.KEY
    }.get(item.source, _key(item.source))
    return f"Failure record unreadable: {key}"
SUBJECT_PATTERNS = (r"\d{4}", r"\d{4}[a-z0-9]+", r"[a-z_]+(/[A-Za-z0-9_.=\-]+)*")

SCHEMA = 1
PREFIX = "failures/"
STARTED_KEY = "failures/_started.json"
PAUSE_KEY = "failures/pause.json"
ALERTED_KEY = "failures/_alerted.json"
# The grant's calendar (watcher-starter/): ``{"schema": 1, "watch_windows": [[from_ms,
# until_ms], ...], ...}``, the watch windows of every event of the live seasons on the
# calendar clock, with the grant's state beside them (the shape:
# tests/data/watcher_grant_contract.json). The failure check judges the watcher's lateness
# (the rule ``watch-day``) only inside one, and the starter's (the rule ``calendar-age``) by
# the calendar's ``written_ms``: the grant writes it every cycle, so an old one is a grant
# that stopped. The starter's own failures and notes are its record,
# ``failures/starter.json``, read like every source's.
CALENDAR_KEY = "watcher/calendar.json"
CONTENT_TYPE = "application/json"

# Tries of a conditional write that loses to another writer.
TRIES = 5
# Seconds between those tries; tests set 0.
RETRY_WAIT_S: float = 1.0
# Seconds between two writes of one object by this process (R2's documented
# limit is one write a second per object, believed); tests set 0.
MIN_WRITE_GAP_S: float = 1.0
# Notes dropped this long after they last occurred.
NOTE_DROP = {
    "tba-unavailable": timedelta(days=7),
    "tba-limited": timedelta(days=7),
    "health-check-noted": timedelta(days=7),
    **{kind: timedelta(days=7) for kind in run_lines.TRENDS},
    **{kind: timedelta(days=7) for kind in API_TRENDS},
}
# What started a run, for its run lines: the request's
# ``X-Statbotics-Trigger`` (the server calling itself: ``tick``, ``chain``),
# Cloud Scheduler's user agent (``scheduler``), any other request (``hand``);
# without a request, a Cloud Run job (``job``). Set per request by main.py.
TRIGGERS = ("scheduler", "tick", "chain", "hand", "job")
TRIGGER: contextvars.ContextVar[str] = contextvars.ContextVar("statbotics_trigger", default="job")


def trigger_of(headers: Dict[str, str]) -> str:
    """A request's trigger from its headers (lower-case names)."""
    own = headers.get("x-statbotics-trigger", "")
    if own in ("tick", "chain"):
        return own
    if headers.get("user-agent", "").startswith("Google-Cloud-Scheduler"):
        return "scheduler"
    return "hand"


# A failure that stays until it is cleared, whatever its source's window.
UNTIL_CLEARED = ("render-failed", "tba-gone")
# A failure that names a path and clears by its own rule, not with its
# season: it does not stop the run's season counting as successful, so it
# holds no season-named failure of its source standing with it. ``tba-gone``
# recurs at every visit of its season until it clears.
NOT_THE_SEASON = ("tba-gone",)
# How long a stored failure, and an entry of ``_alerted.json``, is kept after
# it was last seen, beyond its visibility: longer than any gap between two
# runs of a source (daily jobs, hourly probes, cycles hours apart), so a
# fault that keeps recurring is reported once (F13.2). The failure check
# judges by visibility alone.
RETAIN = timedelta(days=7)
# An ``_alerted.json`` entry still failing has its time moved at most this
# often, so the failure check does not write the object at every call.
ALERT_REFRESH = timedelta(days=1)
# Failures of these kinds first recorded in one run are one Sentry error per
# fault (error type and the line it was raised at), carrying their count and
# a sample of their subjects, sent at the run's end; each is also a log line.
# One renderer fault met by every team's file is then one error, not one per
# file (F13.2).
GROUPED_KINDS = ("render-failed",)
# Subjects a grouped error names.
GROUP_SAMPLE = 5

_sleep: Callable[[float], None] = time.sleep
_monotonic: Callable[[], float] = time.monotonic
# A run's duration, for its run lines; tests set it.
_run_clock: Callable[[], float] = time.monotonic

# Test hook, off (None) outside tests: (source, "start", None, None) at every
# run's entry, joined runs included, and (source, "fail" | "note" | "clear",
# kind, subject) on every call. The conftest fixture ``failures_seen`` sets
# it to a new list per test.
OBSERVED: Optional[List[Tuple[str, str, Optional[str], Optional[str]]]] = None

# Called with the run at every run's entry, joined runs excepted, whatever
# its source. The reader of TBA registers one (src/tba/main.py): a settled
# path's ``tba-gone`` clears at the next run of any source.
OPEN_HOOKS: List[Callable[["Run"], None]] = []
# Failures this process has cleared from every source's record with
# ``once=True`` (``Run.clear_everywhere``): not read for again.
_CLEARED_ELSEWHERE: Set[Tuple[str, Optional[str]]] = set()


def _observe(source: str, call: str, kind: Optional[str], subject: Optional[str]) -> None:
    if OBSERVED is not None:
        OBSERVED.append((source, call, kind, subject))


@dataclass(frozen=True)
class Source:
    name: str
    job: Optional[str]
    schedule: Optional[str]
    route: Optional[str]
    deadline_s: Optional[int]
    late: dict
    visible: dict
    # For a source of the match-day watcher: the values of the setting WATCHER_RUNS under
    # which it runs; None for every other source (judged everywhere).
    where: Optional[Tuple[str, ...]] = None
    # The longest the request or Cloud Run job that carries one of its runs can last (the
    # service's request limit, a job's task time-out): after last_started plus this, a run left
    # open by a failure or a kill can write nothing more (run_open). None for the sources the
    # server's requests and jobs do not carry.
    open_s: Optional[int] = None


def _load_sources() -> Dict[str, Source]:
    table = json.loads(Path(__file__).with_name("sources.json").read_text())
    return {
        s["name"]: Source(
            name=s["name"],
            job=s.get("job"),
            schedule=s.get("schedule"),
            route=s.get("route"),
            deadline_s=s.get("deadline_s"),
            late=s["late"],
            visible=s["visible"],
            where=None if "where" not in s else tuple(s["where"]),
            open_s=s.get("open_s"),
        )
        for s in table["sources"]
    }


SOURCES: Dict[str, Source] = _load_sources()


def run_open(source: str, record: Optional[Dict[str, Any]], at: datetime) -> bool:
    """Whether ``source``'s record holds a run open at ``at`` (the watcher-in-production plan,
    interface 14; ``tests/data/run_open_vectors.json``): its ``last_started`` is after its
    ``last_finished`` (or it has none) and ``at`` is before ``last_started`` plus the source's
    ``open_s``. A run that failed or was killed never writes ``last_finished``
    (``_apply_end``), so the window closes it. A source without ``open_s`` raises
    ``KeyError`` naming it: its runs are not carried by the server, and its record cannot
    say."""
    open_s = SOURCES[source].open_s
    if open_s is None:
        raise KeyError(f"{source}: no open_s in sources.json, so its record cannot say whether a run is open")
    if record is None or record["last_started"] is None:
        return False
    started, finished = record["last_started"], record["last_finished"]
    if finished is not None and parse_iso(finished) >= parse_iso(started):
        return False
    return at < parse_iso(started) + timedelta(seconds=open_s)


def judged_sources() -> Dict[str, Source]:
    """The sources this process judges and shows (the failure check, ``/info``, and the
    records a cleared failure is removed from): every source but those of a watcher not
    configured to run here (``Source.where`` against the setting ``WATCHER_RUNS``). Before
    the cutover production runs no watcher, so it reads and judges no watcher source."""
    from src import settings

    runs = settings.watcher_runs()
    return {n: s for n, s in SOURCES.items() if s.where is None or runs in s.where}


# The item's source of a switch record that does not parse (``record-unreadable``).
SWITCH_RECORD = "writer_state"


def judged_by_record() -> bool:
    """Whether this process judges by the switch record (the watcher-in-production design,
    "Failures, the judging of sources"): production, the server and its jobs given
    ``PROD=True`` and none of the rehearsal's settings. A rehearsal process and a local run
    judge by ``sources.json``'s ``where`` as before (``judged_sources``)."""
    from src import settings

    return settings.mode() == "production" and not settings.rehearsal()


def _switch_record() -> Tuple[str, Optional[Dict[str, Any]]]:
    """``("ok", record)``, an absent record read as a settled tick (``writer_state.ABSENT``), or
    ``("unreadable", None)``."""
    state, record = _state(writer_state.KEY, writer_state.parse)
    if state == "absent":
        return "ok", dict(writer_state.ABSENT)
    return state, record


def checked_sources() -> Tuple[Dict[str, Source], Optional[Dict[str, Any]], bool]:
    """``(sources, switch record, unreadable)``: the sources the failure check and ``/info``
    judge and show, the switch record read (for the rule ``switch-bound``), and whether it
    could not be read. In production the group the record names
    (``writer_state.GROUPS[writer_state.judged_group(record)]``): the tick's sources under
    ``tick``, the starter's and the watcher's under ``watcher``, ``writer-switch`` alone under
    ``switching`` and ``returning``; a record that does not parse judges none (its own item
    makes the check 503). Elsewhere ``judged_sources()``."""
    state, record = _switch_record()
    if judged_by_record():
        if record is None:
            return {}, None, True
        group = writer_state.GROUPS[writer_state.judged_group(record)]
        return {n: s for n, s in SOURCES.items() if n in group}, record, False
    return judged_sources(), record, state == "unreadable"


@dataclass(frozen=True)
class Item:
    source: str
    reason: str
    kind: Optional[str]
    subject: Optional[str]
    at: Optional[str]


@dataclass(frozen=True)
class Verdict:
    ok: bool
    failing: Tuple[Item, ...]
    standing: Tuple[Item, ...]
    paused_until: Optional[str]
    checked: str


class RecordUnwritable(Exception):
    """The record could not be written after its tries."""


class RecordUnreadable(RecordUnwritable):
    """A stored object is not a record this code reads; nothing is written
    over it."""


def now() -> datetime:
    """The clock; tests replace it."""
    return datetime.now(timezone.utc)


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _key(source: str) -> str:
    return f"{PREFIX}{source}.json"


_SUBJECTS = tuple(re.compile(p) for p in SUBJECT_PATTERNS)


def _check(kind: str, kinds: Tuple[str, ...], subject: Optional[str]) -> None:
    if kind not in kinds:
        raise ValueError(f"unknown kind here: {kind}")
    if subject is not None and not any(p.fullmatch(subject) for p in _SUBJECTS):
        raise ValueError(f"subject matches no pattern: {subject!r}")


# --- the stored objects --------------------------------------------------------


def _private() -> Any:
    from src.google import site_store

    return site_store.private()


def _json(raw: bytes, key: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError as e:
        raise RecordUnreadable(f"{key}: not JSON") from e


def _is_iso(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value) is not None


def _entries_ok(entries: Any) -> bool:
    return isinstance(entries, list) and all(
        isinstance(e, dict)
        and isinstance(e.get("kind"), str)
        and (e.get("subject") is None or isinstance(e.get("subject"), str))
        and _is_iso(e.get("first"))
        and _is_iso(e.get("last"))
        and isinstance(e.get("count"), int)
        for e in entries
    )


def _parse_record(raw: bytes, source: str) -> Dict[str, Any]:
    """A source's object (interfaces 3.2); unknown keys are kept and ignored."""
    obj = _json(raw, _key(source))
    if not (
        isinstance(obj, dict)
        and obj.get("schema") == SCHEMA
        and obj.get("source") == source
        and all(k in obj for k in ("last_started", "last_finished", "failures", "notes"))
        and all(obj[k] is None or _is_iso(obj[k]) for k in ("last_started", "last_finished"))
        and _entries_ok(obj["failures"])
        and _entries_ok(obj["notes"])
        and all(
            isinstance(obj.get(k, {}), dict)
            and all(_is_iso(v) for v in obj.get(k, {}).values())
            for k in ("last_ok_by_season", "change_seen")
        )
    ):
        raise RecordUnreadable(f"{_key(source)}: not a schema {SCHEMA} record")
    return obj


def _parse_started(raw: bytes) -> Dict[str, Any]:
    """``{"schema": 1, "started": iso, "sources": {name: iso}}``; ``sources`` (each source's
    judging start, the watcher-in-production plan, interface 3) may be absent in a file written
    before it."""
    obj = _json(raw, STARTED_KEY)
    if not (
        isinstance(obj, dict)
        and obj.get("schema") == SCHEMA
        and _is_iso(obj.get("started"))
        and isinstance(obj.get("sources", {}), dict)
        and all(isinstance(k, str) and _is_iso(v) for k, v in obj.get("sources", {}).items())
    ):
        raise RecordUnreadable(f"{STARTED_KEY}: not a schema {SCHEMA} object")
    return obj


def _parse_pause(raw: bytes) -> Dict[str, Any]:
    obj = _json(raw, PAUSE_KEY)
    if not (isinstance(obj, dict) and obj.get("schema") == SCHEMA and _is_iso(obj.get("until"))):
        raise RecordUnreadable(f"{PAUSE_KEY}: not a schema {SCHEMA} object")
    return obj


def _parse_calendar(raw: bytes) -> Dict[str, Any]:
    obj = _json(raw, CALENDAR_KEY)
    windows = obj.get("watch_windows") if isinstance(obj, dict) else None
    if not (
        isinstance(obj, dict)
        and obj.get("schema") == SCHEMA
        and isinstance(windows, list)
        and all(
            isinstance(w, list) and len(w) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in w)
            for w in windows
        )
        and isinstance(obj.get("written_ms"), int)
        and not isinstance(obj.get("written_ms"), bool)
    ):
        raise RecordUnreadable(f"{CALENDAR_KEY}: not a schema {SCHEMA} object with watch_windows and written_ms")
    return obj


def _parse_alerted(raw: bytes) -> Dict[str, Any]:
    obj = _json(raw, ALERTED_KEY)
    if not (
        isinstance(obj, dict)
        and obj.get("schema") == SCHEMA
        and isinstance(obj.get("alerted"), dict)
        and all(_is_iso(v) for v in obj["alerted"].values())
    ):
        raise RecordUnreadable(f"{ALERTED_KEY}: not a schema {SCHEMA} object")
    return obj


def _state(key: str, parse: Callable[[bytes], Dict[str, Any]]) -> Tuple[str, Optional[Dict[str, Any]]]:
    """``("absent" | "ok" | "unreadable", object)`` for the failure check and
    ``/info``, which never raise: an object that cannot be read, or a private
    bucket that does not answer, is ``record-unreadable`` in their answer, and
    the full error goes to the server's log."""
    try:
        got = _private().get_tagged(key)
        if got is None:
            return "absent", None
        return "ok", parse(got[0])
    except Exception:
        traceback.print_exc()
        return "unreadable", None


_pace_lock = threading.Lock()
_last_put: Dict[str, float] = {}


def _pace(key: str) -> None:
    """No object is written twice within MIN_WRITE_GAP_S by this process."""
    with _pace_lock:
        t = _monotonic()
        last = _last_put.get(key)
        if last is not None and t - last < MIN_WRITE_GAP_S:
            _sleep(MIN_WRITE_GAP_S - (t - last))
            t = last + MIN_WRITE_GAP_S
        _last_put[key] = t


def _write(
    key: str,
    parse: Callable[[bytes], Dict[str, Any]],
    apply: Callable[[Optional[Dict[str, Any]]], Optional[Dict[str, Any]]],
) -> bool:
    """Read the object, apply this writer's own change, and put it on the
    condition that nobody wrote it meanwhile; on a lost condition re-read and
    re-apply, up to TRIES times RETRY_WAIT_S apart. ``apply`` returns None
    when there is nothing to write. True when this call wrote."""
    from src.google.site_store import PRIVATE_CACHE, RecordConflict

    store = _private()
    for attempt in range(TRIES):
        if attempt:
            _sleep(RETRY_WAIT_S)
        got = store.get_tagged(key)
        current = None if got is None else parse(got[0])
        new = apply(copy.deepcopy(current))
        if new is None:
            return False
        _pace(key)
        try:
            store.put(
                key,
                json.dumps(new, sort_keys=True).encode(),
                PRIVATE_CACHE,
                CONTENT_TYPE,
                if_match=None if got is None else got[1],
                if_none_match=got is None,
            )
            return True
        except RecordConflict:
            continue
    raise RecordUnwritable(f"{key}: lost {TRIES} conditional writes in a row")


# --- the visibility rules ------------------------------------------------------


def _visible(
    source: Source, entry: Dict[str, Any], at: datetime, ok_by_season: Dict[str, str]
) -> bool:
    """Whether a stored failure still counts at ``at`` (sources.json's
    ``visible``; ``render-failed`` until cleared; a swept season until that
    season next reprocesses successfully)."""
    if source.visible.get("counted") is False:
        return False
    if entry["kind"] in UNTIL_CLEARED:
        return True
    last = parse_iso(entry["last"])
    if source.visible.get("until") == "season-reprocessed":
        subject = entry["subject"]
        if subject is not None and re.fullmatch(r"\d{4}", subject):
            ok = ok_by_season.get(subject)
            return ok is None or parse_iso(ok) <= last
        return at <= last + timedelta(minutes=source.late["minutes"])
    return at <= last + timedelta(minutes=source.visible["minutes"])


def _retained(
    source: Source, entry: Dict[str, Any], at: datetime, ok_by_season: Dict[str, str]
) -> bool:
    """Whether a stored failure is kept in its object: while it is visible,
    and for RETAIN after it last occurred. A kept failure that occurs again
    is a repeat (a Sentry log line), not a new failure."""
    return _visible(source, entry, at, ok_by_season) or at <= parse_iso(entry["last"]) + RETAIN


def _note_kept(entry: Dict[str, Any], at: datetime) -> bool:
    drop = NOTE_DROP.get(entry["kind"])
    return drop is None or at <= parse_iso(entry["last"]) + drop


def _merge(entries: List[Dict[str, Any]], mine: Dict[str, Any]) -> None:
    for e in entries:
        if e["kind"] == mine["kind"] and e["subject"] == mine["subject"]:
            e["first"] = min(e["first"], mine["first"])
            e["last"] = max(e["last"], mine["last"])
            e["count"] += mine["count"]
            return
    entries.append(dict(mine))


def _blank(source: str) -> Dict[str, Any]:
    obj: Dict[str, Any] = {
        "schema": SCHEMA,
        "source": source,
        "last_started": None,
        "last_finished": None,
        "failures": [],
        "notes": [],
    }
    return obj


def _later(a: Optional[str], b: str) -> str:
    return b if a is None or b > a else a


def _latest(*times: Optional[datetime]) -> Any:
    """The latest of the times given that are not None; None when every one is."""
    present = [t for t in times if t is not None]
    return max(present) if present else None


# --- a run ---------------------------------------------------------------------


class Run:
    """One run of a source. Its calls are written to its source's object."""

    def __init__(self, source: str, long: bool, season: Optional[int]) -> None:
        self.source = source
        self.long = long
        self.season = season
        self.failed = False
        # Whether the run's season failed: any failure but NOT_THE_SEASON's.
        self.season_failed = False
        self.started = iso(now())
        self.failures: Dict[Tuple[str, Optional[str]], Dict[str, Any]] = {}
        self.notes: Dict[Tuple[str, Optional[str]], Dict[str, Any]] = {}
        self.cleared: Set[Tuple[str, Optional[str]]] = set()
        self.cleared_elsewhere: Set[Tuple[str, Optional[str]]] = set()
        self._once_elsewhere: Set[Tuple[str, Optional[str]]] = set()
        self.change_seen: Dict[str, str] = {}
        # Failures a checkpoint wrote and took out of ``failures`` (``checkpoint``).
        self.checkpointed: Set[Tuple[str, Optional[str]]] = set()
        self._stored: Optional[Set[Tuple[str, Optional[str]]]] = None
        self._sent: Set[Tuple[str, Optional[str]]] = set()
        # (kind, fault) -> the first error, the count and a sample of subjects.
        self._groups: Dict[Tuple[str, str], Dict[str, Any]] = {}
        # Sentry errors this run sent, and those held back past its limit.
        self._errors_sent = 0
        self._errors_held = 0
        # The run lines: what started it, its clock, its figures.
        self.trigger = TRIGGER.get()
        self.id = secrets.token_hex(4)
        self._t0 = _run_clock()
        self.figures: Dict[str, float] = {}
        self._store = figures.open_store_figures()
        self._stored_notes: Set[Tuple[str, Optional[str]]] = set()
        self._trends_sent: Set[str] = set()
        self.outcome: Optional[str] = None
        self.closing: Dict[str, Any] = {}
        self.instance_age_s, self.cold = run_lines.started_one()
        # Held while the run's thread changes its figures, failures or notes,
        # and while a progress line copies them from its own thread: the copy
        # is the run as it stood at one moment, never half of one change.
        self._lock = threading.Lock()
        # Held while a progress line is built and handed to the SDK, and while
        # ``_close`` sets the outcome (``_progress_line``). Taken before
        # ``_lock``, never after it.
        self._lines_lock = threading.Lock()

    def _add(self, entries: Dict[Tuple[str, Optional[str]], Dict[str, Any]], kind: str, subject: Optional[str]) -> None:
        at = iso(now())
        with self._lock:
            e = entries.get((kind, subject))
            if e is None:
                entries[(kind, subject)] = {"kind": kind, "subject": subject, "first": at, "last": at, "count": 1}
            else:
                e["last"] = at
                e["count"] += 1

    def _standing(self) -> Set[Tuple[str, Optional[str]]]:
        """The failures the stored object already holds (visible, or kept for
        RETAIN after they last occurred): a repeat of one is a log line."""
        if self._stored is None:
            got = _private().get_tagged(_key(self.source))
            self._stored = set()
            if got is not None:
                obj = _parse_record(got[0], self.source)
                src = SOURCES[self.source]
                at = now()
                ok = dict(obj.get("last_ok_by_season", {}))
                self._stored = {
                    (e["kind"], e["subject"]) for e in obj["failures"] if _retained(src, e, at, ok)
                }
                self._stored_notes = {
                    (e["kind"], e["subject"]) for e in obj["notes"] if _note_kept(e, at)
                }
        return self._stored

    def _repeat(self, kind: str, subject: Optional[str]) -> bool:
        """Whether this failure was already reported, in this run or stored;
        the first call that is not marks it reported."""
        key = (kind, subject)
        if key in self._sent or key in self._standing():
            return True
        self._sent.add(key)
        return False

    def _report(self, kind: str, subject: Optional[str], exc: Optional[BaseException]) -> None:
        message = f"{self.source}: {kind}" + ("" if subject is None else f" {subject}")
        if self._repeat(kind, subject):
            sentry.log(message, part="pipeline", source=self.source, kind=kind, subject=subject)
            return
        if kind in GROUPED_KINDS:
            sentry.log(message, part="pipeline", source=self.source, kind=kind, subject=subject)
            group = self._groups.setdefault(
                (kind, sentry.fault_of(exc)), {"exc": exc, "count": 0, "sample": []}
            )
            group["count"] += 1
            if len(group["sample"]) < GROUP_SAMPLE:
                group["sample"].append(subject)
            return
        self._error(exc, title(self.source, kind, subject), kind, subject)

    def _limit(self) -> bool:
        """Whether this run has sent its SENTRY_ERRORS_PER_RUN errors; one
        more is then counted as held back."""
        from src import settings

        if self._errors_sent < int(settings.tunable("SENTRY_ERRORS_PER_RUN")):
            self._errors_sent += 1
            return False
        self._errors_held += 1
        return True

    def _error(
        self,
        exc: Optional[BaseException],
        text: str,
        kind: str,
        subject: Optional[str],
        extra: Optional[Dict[str, Any]] = None,
        fault: str = "",
    ) -> None:
        """A Sentry error titled ``text``, or past the run's limit a log line
        (whose text stays ``source: kind subject``). Without an error, the
        fingerprint names the fault: the source, the kind, and the subject or
        the grouped fault."""
        if self._limit():
            message = f"{self.source}: {kind}" + ("" if subject is None else f" {subject}")
            sentry.log(message, part="pipeline", source=self.source, kind=kind, subject=subject)
            return
        sentry.error(
            exc,
            text,
            part="pipeline",
            source=self.source,
            kind=kind,
            subject=subject,
            extra=extra,
            fingerprint=None if exc is not None else ["pipeline", self.source, kind, subject or fault],
            first_step=FIRST_STEPS.get(kind),
        )

    def _send_held(self) -> None:
        """At the run's end: one error per group of failures, then, when the
        run's limit held errors back, one error saying how many."""
        groups, self._groups = self._groups, {}
        for (kind, fault), group in groups.items():
            count, sample = group["count"], group["sample"]
            subject = sample[0] if count == 1 else None
            if count == 1:
                text = title(self.source, kind, subject)
            else:
                head, with_subject, _ = TITLES[kind]
                files = f"{count} files, {sample[0]} among them"
                text = f"{head}: {with_subject.format(files)} ({self.source})"
            self._error(
                group["exc"], text, kind, subject, extra={"count": count, "sample": sample}, fault=fault
            )
        if self._errors_held:
            held, self._errors_held = self._errors_held, 0
            sentry.error(
                None,
                f"Errors held back: {held} more from {self.source} not sent "
                "(SENTRY_ERRORS_PER_RUN); see the log lines",
                part="pipeline",
                source=self.source,
                fingerprint=["pipeline", self.source, "held-back"],
            )

    def fail(self, kind: str, subject: Optional[str] = None) -> None:
        _check(kind, KINDS_FAILURE, subject)
        _observe(self.source, "fail", kind, subject)
        self._add(self.failures, kind, subject)
        self.cleared.discard((kind, subject))
        self.cleared_elsewhere.discard((kind, subject))
        self.failed = True
        if kind not in NOT_THE_SEASON:
            self.season_failed = True
        self._report(kind, subject, sys.exc_info()[1])

    def note(
        self, kind: str, subject: Optional[str] = None, attrs: Optional[Dict[str, Any]] = None
    ) -> None:
        """A note; ``attrs`` go on its Sentry log line alone (a TBA fault's
        ``cause`` and ``elapsed_s``), never into the record."""
        _check(kind, KINDS_NOTE, subject)
        _observe(self.source, "note", kind, subject)
        self._add(self.notes, kind, subject)
        message = f"{self.source}: {kind}" + ("" if subject is None else f" {subject}")
        sentry.log(message, part="pipeline", source=self.source, kind=kind, subject=subject, extra=attrs)

    def _trend(self, kind: str) -> None:
        """A leading indicator crossed: a note of its kind, recorded like any
        note, whose Sentry log line is sent only when the stored record does
        not already hold it (sent once while it stands)."""
        _check(kind, KINDS_NOTE, None)
        _observe(self.source, "note", kind, None)
        self._add(self.notes, kind, None)
        self._standing()
        if (kind, None) in self._stored_notes or kind in self._trends_sent:
            return
        self._trends_sent.add(kind)
        sentry.log(note_title(self.source, kind), part="pipeline", source=self.source, kind=kind)

    def _close(self, stopped_by: Optional[BaseException]) -> None:
        """At the run's end, before its record is written: its time, its
        figures and the process's, the leading indicators it crosses (each a
        note), and its outcome (``ok``, ``failed``, or ``stopped`` when an
        exception left it)."""
        if self.outcome is not None:
            return
        figures.close_store_figures(self._store)
        attrs = self._measure()
        for kind in run_lines.trends(self.source, attrs):
            self._trend(kind)
        self.closing = attrs
        self.stopped_by = None if stopped_by is None else type(stopped_by).__name__
        # A progress line being handed to the SDK is let finish first, so the
        # finish line follows it; a send that does not return within
        # LINES_WAIT_S (a Sentry that does not take it) never holds the run.
        took = self._lines_lock.acquire(timeout=LINES_WAIT_S)
        self.outcome = "stopped" if stopped_by is not None else ("failed" if self.failed else "ok")
        if took:
            self._lines_lock.release()
        else:
            print(f"RUN {self.source}: a progress line still in its send after {LINES_WAIT_S} s; the run closes")

    def _measure(self) -> Dict[str, Any]:
        """The run's time, the process's figures, the stores' and the work
        figures counted so far (the finish and progress lines)."""
        seconds = max(0.0, _run_clock() - self._t0)
        limit = run_lines.limit_s(SOURCES[self.source])
        attrs: Dict[str, Any] = {
            "duration_s": round(seconds, 1),
            "limit_s": limit,
            "limit_share": round(seconds / limit, 3),
            "instance_age_s": self.instance_age_s,
            "cold": self.cold,
            # A figure that cannot be read is left out and named in
            # ``unread``; it never fails or changes the run.
            **run_lines.process_figures(),
        }
        attrs.update(self._store.as_attributes())
        with self._lock:
            counted = dict(self.figures)
        attrs.update(run_lines.figure_attributes(self.source, counted))
        return attrs

    def _progress_line(self) -> None:
        """A progress line: the finish line's attributes as the run stands,
        with ``event`` ``progress`` and ``outcome`` ``running``. It records
        nothing: no note, no outcome. None once the run's outcome is set: it
        is built and handed to the SDK under ``_lines_lock``, which ``_close``
        takes to set the outcome, so no progress line follows the finish
        line or says ``running`` of a closed run."""
        with self._lines_lock:
            if self.outcome is not None:
                return
            self._send_progress_line()

    def _send_progress_line(self) -> None:
        measured = self._measure()
        with self._lock:
            failures_n = sum(int(e["count"]) for e in self.failures.values())
            notes_n = sum(int(e["count"]) for e in self.notes.values())
            failure_kinds = run_lines.kinds_text(self.failures)
            note_kinds = run_lines.kinds_text(self.notes)
            counted = dict(self.figures)
        attrs: Dict[str, Any] = {
            "source": self.source,
            "event": "progress",
            "run": self.id,
            "trigger": self.trigger,
            "outcome": "running",
            "failures": failures_n,
            "notes": notes_n,
            "failure_kinds": failure_kinds,
            "note_kinds": note_kinds,
            "errors_sent": self._errors_sent,
            "sentry_drops": sentry.DROPS,
            "run_lines_held": sentry.RUN_LINES_HELD,
            **measured,
        }
        if self.season is not None:
            attrs["season"] = self.season
        message = run_lines.progress_message(
            self.source, float(measured["duration_s"]), counted, self.season
        )
        sentry.run_line(message, attrs, progress=True)

    def _start_line(self) -> None:
        attrs: Dict[str, Any] = {
            "source": self.source,
            "event": "start",
            "run": self.id,
            "trigger": self.trigger,
            "instance_age_s": self.instance_age_s,
            "cold": self.cold,
        }
        if self.season is not None:
            attrs["season"] = self.season
        sentry.run_line(run_lines.start_message(self.source, self.trigger, self.season), attrs)

    def _finish_line(self, stopped_by: Optional[BaseException]) -> None:
        self._close(stopped_by)
        if stopped_by is not None:
            # An exception left the run, or its record could not be read or
            # written after the work was done.
            self.outcome = "stopped"
        if isinstance(stopped_by, RecordUnwritable):
            self.stopped_by = "the failure record could not be read or written"
        failed = [k for k in self.failures] + sorted(
            self.checkpointed - set(self.failures), key=lambda k: (k[0], k[1] or "")
        )
        attrs: Dict[str, Any] = {
            "source": self.source,
            "event": "finish",
            "run": self.id,
            "trigger": self.trigger,
            "outcome": self.outcome,
            "failures": sum(int(e["count"]) for e in self.failures.values()),
            "notes": sum(int(e["count"]) for e in self.notes.values()),
            "failure_kinds": run_lines.kinds_text(self.failures),
            "note_kinds": run_lines.kinds_text(self.notes),
            "errors_sent": self._errors_sent,
            "sentry_drops": sentry.DROPS,
            "run_lines_held": sentry.RUN_LINES_HELD,
            **self.closing,
        }
        if self.season is not None:
            attrs["season"] = self.season
        message = run_lines.finish_message(
            self.source,
            str(self.outcome),
            float(self.closing["duration_s"]),
            self.figures,
            self.season,
            failed,
            sorted({k for k, _ in self.notes}),
            self.stopped_by,
        )
        if "unread" in self.closing:
            message += f" (figures not read: {self.closing['unread']})"
        print(f"RUN {message}")
        sentry.run_line(message, attrs)

    def clear(self, kind: str, subject: Optional[str] = None) -> None:
        _check(kind, KINDS_FAILURE + KINDS_NOTE, subject)
        _observe(self.source, "clear", kind, subject)
        with self._lock:
            self.failures.pop((kind, subject), None)
            self.notes.pop((kind, subject), None)
        self.cleared.add((kind, subject))

    def clear_everywhere(self, kind: str, subject: Optional[str] = None, *, once: bool = False) -> None:
        """Clear a failure in this run and, after its end write, in every
        other source's record that holds it: for a failure about the world,
        not the source (``tba-gone``: TBA answers the path again, or a
        person settled it), which a source that no longer reads its subject
        could never clear. ``once``: this process clears it elsewhere once
        (a failure no run records any more, such as a settled path's)."""
        self.clear(kind, subject)
        key = (kind, subject)
        if not (once and key in _CLEARED_ELSEWHERE):
            self.cleared_elsewhere.add(key)
            if once:
                self._once_elsewhere.add(key)

    def _write_elsewhere(self) -> None:
        """Remove the failures cleared everywhere from every other source's
        record, written only where one is held (a read of each record, no
        read at all when the run cleared none)."""
        gone = set(self.cleared_elsewhere)
        if not gone:
            return
        for name in sorted(judged_sources()):
            if name == self.source:
                continue

            def apply(current: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
                if current is None:
                    return None
                kept = [e for e in current["failures"] if (e["kind"], e["subject"]) not in gone]
                if len(kept) == len(current["failures"]):
                    return None
                current["failures"] = kept
                return current

            _write(_key(name), lambda raw, name=name: _parse_record(raw, name), apply)
        _CLEARED_ELSEWHERE.update(self._once_elsewhere)

    def _escaped_subject(self) -> Optional[str]:
        return None if self.season is None else str(self.season)

    def _escaped(self, exc: BaseException) -> None:
        """An exception leaves the run: ``run-failed``, one Sentry error under
        the route cap when first recorded, a log line while it stands, like
        any failure (interfaces 3.3, F13.2). Reading the stored object can
        raise; the caller then reports the exception under the route cap."""
        subject = self._escaped_subject()
        _observe(self.source, "fail", "run-failed", subject)
        self._add(self.failures, "run-failed", subject)
        self.failed = True
        self.season_failed = True
        if self._repeat("run-failed", subject) or self._limit():
            sentry.mark_reported(exc)
            message = f"{self.source}: run-failed" + ("" if subject is None else f" {subject}")
            sentry.log(
                f"{message}: {type(exc).__name__}",
                part="pipeline",
                source=self.source,
                kind="run-failed",
                subject=subject,
            )
            return
        sentry.route_error(
            exc,
            title=title(self.source, "run-failed", subject),
            part="pipeline",
            source=self.source,
            kind="run-failed",
            subject=subject,
        )

    def _apply_start(self, current: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        obj = current or _blank(self.source)
        obj["last_started"] = _later(obj["last_started"], self.started)
        return obj

    def _apply_end(self, current: Optional[Dict[str, Any]], normal: bool, at: datetime) -> Dict[str, Any]:
        obj = current or _blank(self.source)
        t = iso(at)
        src = SOURCES[self.source]
        obj["failures"] = [e for e in obj["failures"] if (e["kind"], e["subject"]) not in self.cleared]
        obj["notes"] = [e for e in obj["notes"] if (e["kind"], e["subject"]) not in self.cleared]
        for e in self.failures.values():
            _merge(obj["failures"], e)
        for e in self.notes.values():
            _merge(obj["notes"], e)
        if self.change_seen:
            seen = obj.setdefault("change_seen", {})
            for season, when in self.change_seen.items():
                seen[season] = _later(seen.get(season), when)
        if normal:
            obj["last_finished"] = _later(obj["last_finished"], t)
            if self.season is not None and not self.season_failed:
                obj.setdefault("last_ok_by_season", {})[str(self.season)] = t
        if self.outcome is not None:
            last = obj.get("last_run")
            if not (isinstance(last, dict) and isinstance(last.get("at"), str) and last["at"] > t):
                obj["last_run"] = {
                    "at": t,
                    "outcome": self.outcome,
                    "duration_s": self.closing["duration_s"],
                }
        ok = dict(obj.get("last_ok_by_season", {}))
        obj["failures"] = [e for e in obj["failures"] if _retained(src, e, at, ok)]
        obj["notes"] = [e for e in obj["notes"] if _note_kept(e, at)]
        return obj

    def checkpoint(self) -> None:
        """A step of a long run finished (the watcher's cycle): what the run has
        recorded so far is written to its object, with ``last_finished`` now, so the
        failure check sees it at once and judges the run's lateness by its steps. What
        is written leaves the run's own entries (a later write merges counts), and a
        failure already reported stays a repeat. The run's end writes the rest."""
        at = now()
        with self._lock:
            failures_now, notes_now = dict(self.failures), dict(self.notes)
            cleared = set(self.cleared)

        def apply(current: Optional[Dict[str, Any]]) -> Dict[str, Any]:
            obj = current or _blank(self.source)
            obj["failures"] = [e for e in obj["failures"] if (e["kind"], e["subject"]) not in cleared]
            obj["notes"] = [e for e in obj["notes"] if (e["kind"], e["subject"]) not in cleared]
            for e in failures_now.values():
                _merge(obj["failures"], e)
            for e in notes_now.values():
                _merge(obj["notes"], e)
            obj["last_finished"] = _later(obj["last_finished"], iso(at))
            return obj

        _write(_key(self.source), self._parse, apply)
        with self._lock:
            self.checkpointed |= set(failures_now)
            for key, e in failures_now.items():
                if self.failures.get(key) is e:
                    del self.failures[key]
            for key, e in notes_now.items():
                if self.notes.get(key) is e:
                    del self.notes[key]

    def _write_start(self) -> None:
        _write(_key(self.source), self._parse, self._apply_start)

    def _write_end(self, normal: bool) -> None:
        at = now()
        _write(_key(self.source), self._parse, lambda cur: self._apply_end(cur, normal, at))

    def _parse(self, raw: bytes) -> Dict[str, Any]:
        return _parse_record(raw, self.source)


_local = threading.local()


def reset_for_tests() -> None:
    with _pace_lock:
        _last_put.clear()
    _CLEARED_ELSEWHERE.clear()


@contextmanager
def run(source: str, *, long: bool = False, season: Optional[int] = None) -> Iterator[Run]:
    """One run of ``source``; a run entered while this thread is in one joins
    it (its calls go to the outer run, it writes nothing, its season is
    ignored)."""
    if source not in SOURCES:
        raise KeyError(f"unknown source: {source}")
    _observe(source, "start", None, None)
    outer: Optional[Run] = getattr(_local, "run", None)
    if outer is not None:
        yield outer
        return
    r = Run(source, long, season)
    open_runs.opened(id(r), source, r.id)
    for hook in OPEN_HOOKS:
        hook(r)
    _emit(r._start_line, flush=long)
    progress = _Progress(r)
    stopped_by: Optional[BaseException] = None
    try:
        if long:
            _unwritable_on_error(r._write_start)
        _local.run = r
        try:
            yield r
        except BaseException as exc:
            _local.run = None
            try:
                r._escaped(exc)
                r._close(exc)
                r._send_held()
                r._write_end(normal=False)
                r._write_elsewhere()
            except Exception as record_error:
                # The record could not be read or written. The run's own error
                # stays the one raised, reported under the route cap unless
                # already reported; the record's error is in the log and chained
                # to it.
                traceback.print_exc()
                r._send_held()
                subject = r._escaped_subject()
                sentry.route_error(
                    exc,
                    title=title(source, "run-failed", subject),
                    part="pipeline",
                    source=source,
                    kind="run-failed",
                    subject=subject,
                )
                raise exc from record_error
            raise
        _local.run = None
        _unwritable_on_error(lambda: r._close(None))
        r._send_held()
        _unwritable_on_error(lambda: r._write_end(normal=True))
        _unwritable_on_error(r._write_elsewhere)
    except BaseException as e:
        stopped_by = e
        raise
    finally:
        _local.run = None
        progress.stop()
        open_runs.closed(id(r))
        figures.close_store_figures(r._store)
        _emit(lambda: r._finish_line(stopped_by), flush=True)


# How long a closing run waits for a progress line being handed to the SDK
# (``Run._close``); tests of a hung send set it small.
LINES_WAIT_S: float = sentry.RUN_FLUSH_S


# The wait between two progress lines; tests replace it to drive the interval
# themselves. True when the run has closed (``stop`` set) instead.
def _progress_wait(stop: threading.Event, seconds: float) -> bool:
    return stop.wait(seconds)


# Whether a progress line is being sent, in any run of the process. While one
# is (a Sentry that does not answer), every other run's progress line is
# dropped and counted, so a hung Sentry holds at most one progress thread in a
# send however many runs pass meanwhile.
_progress_sending = threading.Lock()


class _Progress:
    """The progress lines of one open run: a daemon thread that sends one
    each RUN_PROGRESS_S while the run is open, flushed at once like the start
    line, so a run stopped or killed at its limit leaves its figures so far.
    It reads the run under the run's lock and takes no other lock of the
    pipeline; it changes nothing the run does or records; ``stop`` (in the
    run's ``finally``, so also when the run raises) ends it without waiting
    for it. A run shorter than the interval sends none."""

    def __init__(self, run_: Run) -> None:
        from src import settings

        self._run = run_
        self._stop = threading.Event()
        self._seconds = float(settings.tunable("RUN_PROGRESS_S"))
        self._thread = threading.Thread(
            target=self._loop, name=f"run-progress-{run_.source}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not _progress_wait(self._stop, self._seconds):
            if self._stop.is_set():
                return
            if not _progress_sending.acquire(blocking=False):
                sentry._dropped()
                print("sentry: not sent: progress line (a progress line is still being sent)")
                continue
            try:
                _emit(self._run._progress_line, flush=True)
            finally:
                _progress_sending.release()


def _emit(line: Callable[[], None], flush: bool) -> None:
    """Build and send a run line, then, when ``flush``, hand what the SDK
    holds to Sentry (bounded by RUN_FLUSH_S). A line never changes what the
    run does: one that cannot be built is printed with its traceback and
    counted as a drop (DROPS), and the run, its record and its route's
    answer are unchanged (the run lines design, "What a line never does")."""
    try:
        line()
        if flush:
            sentry.flush_run_lines()
    except Exception:
        traceback.print_exc()
        sentry._dropped()
        print("sentry: not sent: run line")


def count(name: str, n: float = 1) -> None:
    """Add ``n`` to the counter ``name`` (declared in figures.FIGURES) of the
    run open on this thread; nothing outside a run. Count in the thread that
    entered the run, never in a pool's worker (the run is per thread)."""
    figures.check(name, figures.COUNT)
    r: Optional[Run] = getattr(_local, "run", None)
    if r is not None:
        with r._lock:
            r.figures[name] = r.figures.get(name, 0) + n


def gauge(name: str, value: float, season: Optional[int] = None) -> None:
    """Set the gauge ``name`` (declared in figures.FIGURES) of the run open
    on this thread; nothing outside a run. With ``season``, the value is of
    that season and is not set in a run of another season: the reprocess
    job of 2025 chains the current season's re-render inside its run, whose
    figures (2027's events and matches) are not the job's."""
    figures.check(name, figures.GAUGE)
    r: Optional[Run] = getattr(_local, "run", None)
    if r is not None and (season is None or r.season is None or r.season == season):
        with r._lock:
            r.figures[name] = value


def skipped(source: str, reason: str = "pipeline-busy") -> None:
    """A run of ``source`` that did not start because another pipeline held
    the lock: one run line, and nothing written to the record (a busy skip is
    not a run)."""
    if source not in SOURCES:
        raise KeyError(f"unknown source: {source}")
    trigger = TRIGGER.get()

    def line() -> None:
        sentry.run_line(
            f"{source} skipped ({trigger}): pipeline busy",
            {"source": source, "event": "skipped", "trigger": trigger, "reason": reason},
        )

    _emit(line, flush=True)


def record_note(source: str, kind: str) -> None:
    """A note recorded outside any run: the API's leading indicator
    ``api-slow`` (the API latency lines design), written to its source's
    record as a run's note is (merged, kept NOTE_DROP after it last occurred)
    and, like a run's leading indicator, a Sentry log line titled by the
    report rule only when the record did not already hold it (sent once
    while it stands). Never a failure. A record that cannot be written
    raises (``RecordUnwritable``)."""
    if source not in SOURCES:
        raise KeyError(f"unknown source: {source}")
    _check(kind, KINDS_NOTE, None)
    _observe(source, "note", kind, None)
    at = now()
    t = iso(at)
    standing: List[bool] = []

    def apply(current: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        obj = current or _blank(source)
        standing[:] = [any(e["kind"] == kind and e["subject"] is None and _note_kept(e, at) for e in obj["notes"])]
        _merge(obj["notes"], {"kind": kind, "subject": None, "first": t, "last": t, "count": 1})
        obj["notes"] = [e for e in obj["notes"] if _note_kept(e, at)]
        return obj

    _write(_key(source), lambda raw: _parse_record(raw, source), apply)
    if not standing[0]:
        sentry.log(note_title(source, kind), part="server", source=source, kind=kind)


def _unwritable_on_error(write: Callable[[], None]) -> None:
    try:
        write()
    except RecordUnwritable:
        raise
    except Exception as e:
        raise RecordUnwritable(f"the failure record could not be written: {type(e).__name__}") from e


@contextmanager
def joined(r: Run) -> Iterator[Run]:
    """Make ``r``, a run open on another thread, the run of this thread meanwhile: for
    a long run's own worker threads (the watcher's writers), whose failures, notes and
    figures belong to it. The run's lock guards every change, so its threads may
    record at once."""
    outer: Optional[Run] = getattr(_local, "run", None)
    if outer is not None and outer is not r:
        raise RuntimeError(f"this thread is already in a run of {outer.source}")
    _local.run = r
    try:
        yield r
    finally:
        _local.run = outer


def current() -> Run:
    """The run open on this thread; raises outside a run."""
    r: Optional[Run] = getattr(_local, "run", None)
    if r is None:
        raise RuntimeError("no failure-record run is open on this thread")
    return r


def in_run() -> bool:
    """Whether this thread is in a run."""
    return getattr(_local, "run", None) is not None


def change_seen(season: int) -> None:
    """Inside the tick's run: a change at TBA for this season was seen;
    written into ``tick.json`` with the tick's end write."""
    r = current()
    if r.source != "tick":
        raise ValueError(f"change_seen belongs to the tick's run, not {r.source}")
    r.change_seen[str(season)] = iso(now())


# --- the failure check -----------------------------------------------------------


def _curr_year() -> int:
    from src import constants

    return constants.CURR_YEAR


def verdict(now: datetime, since: Optional[datetime] = None) -> Verdict:
    """The failure check's answer; never raises (an object it cannot read is
    ``record-unreadable``). The sources judged are ``checked_sources()``'s: in production
    the group the switch record names, each rule counting from the later of its own time and
    the source's judging start (``_started.json``'s ``sources``), a judged source without one
    the item ``no-start``, and ``writer-switch`` late past the record's ``bound_at``."""
    failing: List[Item] = []
    standing: List[Item] = []

    def add(item: Item, first: Optional[str]) -> None:
        if since is not None and first is not None and parse_iso(first) < since:
            standing.append(item)
        else:
            failing.append(item)

    st_state, st = _state(STARTED_KEY, _parse_started)
    if st_state != "ok":
        failing.append(Item("_started", "record-unreadable", None, None, None))
    base = None if st is None else parse_iso(st["started"])

    p_state, pause = _state(PAUSE_KEY, _parse_pause)
    paused_until: Optional[str] = None
    if p_state == "unreadable":
        failing.append(Item("pause", "record-unreadable", None, None, None))
    elif pause is not None and parse_iso(pause["until"]) > now:
        paused_until = pause["until"]

    by_record = judged_by_record()
    judged, switch, switch_unreadable = checked_sources()
    if switch_unreadable:
        failing.append(Item(SWITCH_RECORD, "record-unreadable", None, None, None))
    # Each source's judging start (interface 3), read only where the switch record decides.
    starts: Dict[str, str] = {} if st is None else dict(st.get("sources", {}))
    records: Dict[str, Optional[Dict[str, Any]]] = {}
    for name in judged:
        state, obj = _state(_key(name), lambda raw, n=name: _parse_record(raw, n))
        if state == "unreadable":
            failing.append(Item(name, "record-unreadable", None, None, None))
            continue
        records[name] = obj

    ok_by_season: Dict[str, str] = {}
    # The sources that rebuild a past season: the server's two jobs, and the watcher's run.
    for name in ("job-tba-sweep", "job-reprocess", "past-season-run"):
        for season, t in ((records.get(name) or {}).get("last_ok_by_season") or {}).items():
            ok_by_season[season] = _later(ok_by_season.get(season), t)

    windows: List[List[int]] = []
    calendar_written: Optional[datetime] = None
    if any(s.late.get("rule") in ("watch-day", "calendar-age") for s in judged.values()):
        c_state, calendar = _state(CALENDAR_KEY, _parse_calendar)
        if c_state == "unreadable":
            failing.append(Item("calendar", "record-unreadable", None, None, None))
        elif calendar is not None:
            windows = calendar["watch_windows"]
            calendar_written = datetime.fromtimestamp(calendar["written_ms"] / 1000, tz=timezone.utc)

    def watch_day(at: datetime) -> bool:
        # The windows are on the calendar clock, as the grant reads it (the rehearsal clock
        # under CLOCK_PLAN); ``at`` is the wall clock's.
        from src import clock

        plan = clock.plan_in_force()
        at_ms = int((at if plan is None else clock.rehearsal_time(plan, at)).timestamp() * 1000)
        return any(start <= at_ms < until for start, until in windows)

    tick_seen: Dict[str, str] = dict((records.get("tick") or {}).get("change_seen") or {})
    curr = str(_curr_year())

    for name, src in judged.items():
        if name not in records or src.visible.get("counted") is False:
            continue
        obj = records[name]
        finished = None if obj is None else obj["last_finished"]
        start = None if obj is None else obj["last_started"]
        rule = src.late["rule"]

        for e in [] if obj is None else obj["failures"]:
            if _visible(src, e, now, ok_by_season):
                add(Item(name, "failed", e["kind"], e["subject"], e["last"]), e["first"])

        if rule == "switch-bound":
            # The switch record in progress past its step's bound: a ship that died mid-switch
            # or a step that hangs. Judged from the record alone, never held by a pause window
            # (the switch pauses the scheduler jobs with none, so nothing is hidden).
            if switch is not None and writer_state.late(switch, now):
                add(Item(name, "late", None, None, switch["bound_at"]), switch["bound_at"])
            continue

        # Where the switch record decides, every rule counts from the later of its own time
        # and the source's judging start, which each move of the record writes for the group
        # it starts judging; a judged source without one is failing. Elsewhere, as before:
        # the global start for a source that never finished, and no start otherwise.
        entry: Optional[datetime] = None
        if by_record:
            if name not in starts:
                add(Item(name, "no-start", None, None, None), None)
                continue
            entry = parse_iso(starts[name])
        finished_t = None if finished is None else parse_iso(finished)

        if rule != "never" and start is not None and (finished is None or finished < start):
            at = _latest(parse_iso(start), entry) + timedelta(minutes=src.late["minutes"])
            if now > at:
                add(Item(name, "not-finished", None, None, iso(at)), iso(at))

        if paused_until is not None:
            continue
        ref: Optional[datetime] = None
        if rule == "no-finish":
            ref = _latest(finished_t, entry) if by_record else (finished_t if finished_t is not None else base)
            if ref is not None:
                ref += timedelta(minutes=src.late["minutes"])
        elif rule == "change-seen":
            seasons = [curr] if name == "cycle-current" else [s for s in tick_seen if s != curr]
            pending = [
                parse_iso(tick_seen[s])
                for s in seasons
                if s in tick_seen and (finished is None or finished < tick_seen[s])
            ]
            if pending:
                ref = _latest(min(pending), entry) + timedelta(minutes=src.late["minutes"])
        elif rule == "calendar-age":
            # The grant writes the calendar at every cycle, on the wall clock: one older than
            # the rule's seconds is a grant that stopped cycling. Where the record decides, no
            # calendar is a starter late from its judging start; elsewhere, not judged.
            ref = _latest(calendar_written, entry)
            if ref is not None:
                ref += timedelta(seconds=src.late["seconds"])
        elif rule == "watch-day" and watch_day(now):
            # The watcher's run finishes a step at every cycle (``Run.checkpoint``). Where the
            # record decides, a watcher with no cycle yet is late from its judging start.
            ref = _latest(finished_t, entry)
            if ref is not None:
                ref += timedelta(seconds=src.late["seconds"])
        if ref is not None and now > ref:
            add(Item(name, "late", None, None, iso(ref)), iso(ref))

    return Verdict(
        ok=not failing,
        failing=tuple(failing),
        standing=tuple(standing),
        paused_until=paused_until,
        checked=iso(now),
    )


def alert(v: Verdict) -> None:
    """One Sentry error per ``{source}:{reason}`` newly in ``failing``,
    remembered in ``failures/_alerted.json`` with the time it was last seen
    failing (moved at most every ALERT_REFRESH); an entry leaves RETAIN after
    that, so an item that leaves ``failing`` and comes back meanwhile is no
    new error, however often the check is asked. Only the writer that wins
    the conditional write sends."""
    items = {f"{i.source}:{i.reason}": i for i in v.failing}
    new: List[str] = []
    checked = parse_iso(v.checked)

    def apply(current: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        stored = {} if current is None else current["alerted"]
        kept: Dict[str, str] = {}
        for k, t in stored.items():
            seen = parse_iso(t)
            if k in items:
                kept[k] = t if checked < seen + ALERT_REFRESH else v.checked
            elif checked <= seen + RETAIN:
                kept[k] = t
        new[:] = [k for k in items if k not in stored]
        for k in new:
            kept[k] = v.checked
        if current is not None and kept == stored:
            return None
        if current is None and not kept:
            return None
        return {"schema": SCHEMA, "alerted": kept}

    if not _write(ALERTED_KEY, _parse_alerted, apply):
        return
    for k in new:
        i = items[k]
        sentry.error(
            None,
            check_title(i),
            part="pipeline",
            source=i.source,
            kind=i.kind,
            subject=i.subject,
            # One issue per source and reason, as the alert itself is sent.
            fingerprint=["failure-check", i.source, i.reason],
            first_step=FAILURE_CHECK_FIRST_STEP,
            tags={"reason": i.reason},
        )


def public_record() -> dict:
    """``/info`` FAILURES: each source's record without ``change_seen`` and
    with only the failures still visible (a failure kept past its visibility
    only to judge a repeat is left out); ``{"unreadable": true}`` for an
    object that cannot be read; never raises."""
    out: Dict[str, Any] = {}
    at = now()
    judged, _, switch_unreadable = checked_sources()
    if switch_unreadable:
        out[SWITCH_RECORD] = {"unreadable": True}
    for name, src in judged.items():
        state, obj = _state(_key(name), lambda raw, n=name: _parse_record(raw, n))
        if state == "unreadable":
            out[name] = {"unreadable": True}
        elif obj is not None:
            ok = dict(obj.get("last_ok_by_season", {}))
            shown = dict(obj, failures=[e for e in obj["failures"] if _visible(src, e, at, ok)])
            out[name] = {
                k: shown[k]
                for k in (
                    "last_started", "last_finished", "last_run", "last_ok_by_season", "failures", "notes"
                )
                if k in shown
            }
    return out
