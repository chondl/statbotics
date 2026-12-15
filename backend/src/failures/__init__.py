"""The failure record (interfaces 3).

Every pipeline entry point runs inside ``run(source)``; what goes wrong in it
is recorded with ``Run.fail`` (a failure) or ``Run.note`` (a note), and the
failure check (``verdict``) reads the record.

Step 0 stub: a run keeps its failures and notes in memory, feeds the test
hook ``OBSERVED`` and joins a run already open on its thread; ``verdict``
answers ok. U1 writes the record to the private bucket, the failure check
and the reporting to Sentry.
"""

import json
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

KINDS_FAILURE = (
    "read-failed",
    "write-failed",
    "render-failed",
    "snapshot-unreadable",
    "live-copy-behind",
    "health-check-failed",
    "tba-rejected",
    "tba-unreadable",
    "run-failed",
)
KINDS_NOTE = (
    "snapshot-absent",
    "snapshot-refused",
    "tba-unavailable",
    "tba-limited",
    "evidence-refused",
)
REASONS = ("late", "failed", "not-finished", "record-unreadable")
SUBJECT_PATTERNS = (r"\d{4}", r"\d{4}[a-z0-9]+", r"[a-z_]+(/[A-Za-z0-9_.=\-]+)*")

# Seconds between tries of a record write that lost its condition; tests set 0.
RETRY_WAIT_S: float = 1.0

# Test hook: (source, "start", None, None) at every run's entry, joined runs
# included, and (source, "fail" | "note" | "clear", kind, subject) on every
# call. The conftest fixture ``failures_seen`` returns it emptied per test.
OBSERVED: List[Tuple[str, str, Optional[str], Optional[str]]] = []


@dataclass(frozen=True)
class Source:
    name: str
    job: Optional[str]
    schedule: Optional[str]
    route: Optional[str]
    deadline_s: Optional[int]
    late: dict
    visible: dict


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
        )
        for s in table["sources"]
    }


SOURCES: Dict[str, Source] = _load_sources()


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


def now() -> datetime:
    """The clock; tests replace it."""
    return datetime.now(timezone.utc)


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_SUBJECTS = tuple(re.compile(p) for p in SUBJECT_PATTERNS)


def _check(kind: str, kinds: Tuple[str, ...], subject: Optional[str]) -> None:
    if kind not in kinds:
        raise ValueError(f"unknown kind here: {kind}")
    if subject is not None and not any(p.fullmatch(subject) for p in _SUBJECTS):
        raise ValueError(f"subject matches no pattern: {subject!r}")


def _add(entries: List[Dict[str, Any]], kind: str, subject: Optional[str]) -> None:
    at = iso(now())
    for e in entries:
        if e["kind"] == kind and e["subject"] == subject:
            e["last"] = at
            e["count"] += 1
            return
    entries.append({"kind": kind, "subject": subject, "first": at, "last": at, "count": 1})


class Run:
    """One run of a source. Its calls are recorded in this run's record."""

    def __init__(self, source: str, long: bool, season: Optional[int]) -> None:
        self.source = source
        self.long = long
        self.season = season
        self.failed = False
        self.failures: List[Dict[str, Any]] = []
        self.notes: List[Dict[str, Any]] = []
        self.cleared: List[Tuple[str, Optional[str]]] = []
        self.change_seen: Dict[str, str] = {}

    def fail(self, kind: str, subject: Optional[str] = None) -> None:
        _check(kind, KINDS_FAILURE, subject)
        OBSERVED.append((self.source, "fail", kind, subject))
        _add(self.failures, kind, subject)
        self.failed = True

    def note(self, kind: str, subject: Optional[str] = None) -> None:
        _check(kind, KINDS_NOTE, subject)
        OBSERVED.append((self.source, "note", kind, subject))
        _add(self.notes, kind, subject)

    def clear(self, kind: str, subject: Optional[str] = None) -> None:
        _check(kind, KINDS_FAILURE + KINDS_NOTE, subject)
        OBSERVED.append((self.source, "clear", kind, subject))
        self.cleared.append((kind, subject))


_local = threading.local()
_lock = threading.Lock()
# Step 0's in-memory record: source -> the public part of its object (3.2).
_MEMORY: Dict[str, Dict[str, Any]] = {}


def reset_for_tests() -> None:
    with _lock:
        _MEMORY.clear()


def _record(source: str) -> Dict[str, Any]:
    return _MEMORY.setdefault(
        source,
        {
            "last_started": None,
            "last_finished": None,
            "last_ok_by_season": {},
            "failures": [],
            "notes": [],
        },
    )


def _store(r: Run, normal: bool) -> None:
    with _lock:
        rec = _record(r.source)
        rec["failures"] = [
            e for e in rec["failures"] if (e["kind"], e["subject"]) not in r.cleared
        ]
        for e in r.failures:
            _add(rec["failures"], e["kind"], e["subject"])
        for e in r.notes:
            _add(rec["notes"], e["kind"], e["subject"])
        if normal:
            rec["last_finished"] = iso(now())
            if r.season is not None and not r.failed:
                rec["last_ok_by_season"][str(r.season)] = rec["last_finished"]


@contextmanager
def run(source: str, *, long: bool = False, season: Optional[int] = None) -> Iterator[Run]:
    if source not in SOURCES:
        raise KeyError(f"unknown source: {source}")
    OBSERVED.append((source, "start", None, None))
    outer: Optional[Run] = getattr(_local, "run", None)
    if outer is not None:
        yield outer  # joins: its calls go to the outer run, it writes nothing
        return
    r = Run(source, long, season)
    if long:
        with _lock:
            _record(r.source)["last_started"] = iso(now())
    _local.run = r
    try:
        yield r
    except BaseException:
        r.fail("run-failed", None if season is None else str(season))
        _local.run = None
        _store(r, normal=False)
        raise
    _local.run = None
    _store(r, normal=True)


def current() -> Run:
    """The run open on this thread; raises outside a run."""
    r: Optional[Run] = getattr(_local, "run", None)
    if r is None:
        raise RuntimeError("no failure-record run is open on this thread")
    return r


def change_seen(season: int) -> None:
    """Inside the tick's run: a change at TBA for this season was seen."""
    current().change_seen[str(season)] = iso(now())


def verdict(now: datetime, since: Optional[datetime] = None) -> Verdict:
    """The failure check's answer; never raises. Step 0: always ok."""
    return Verdict(ok=True, failing=(), standing=(), paused_until=None, checked=iso(now))


def public_record() -> dict:
    """``/info`` FAILURES: each source's record without ``change_seen``; never raises."""
    with _lock:
        return json.loads(json.dumps(_MEMORY))
