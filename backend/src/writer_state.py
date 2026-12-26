"""The switch record, read by the server's side (the watcher-in-production plan, interface 13;
the design details, "The switch record"; the contract ``tests/data/writer_state_contract.json``).

``watcher/writer_state.json`` in the private bucket is the one record of which writer production
has and how far a writer switch or a way back has gone. Only the ship's steps
``writer-switch-prepare`` and ``writer-switch`` write it (the rig's ``writer_state.py``, conditional
on its ETag); this module reads it, for the failure check's judged group (unit 1) and the
adoption's permission (unit 3). Nothing here writes, and nothing reads the starter's presence
or the live revision to learn the state.

Standard library only besides the bucket handed in (``site_store.private()``: ``get_tagged``).
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

KEY = "watcher/writer_state.json"
SCHEMA = 1
STEPS: Dict[str, Tuple[str, ...]] = {
    "tick": ("settled",),
    "watcher": ("settled",),
    "switching": ("prepared", "refusing", "paused", "drained", "adopted", "holder", "starter", "first-cycle"),
    # The full cycle before the scheduler jobs resume: a tick before it would publish the index
    # from Google's state at the switch, older than the watcher's.
    "returning": ("begun", "starter-removed", "returned", "holder-none", "rolled", "full-cycle", "resumed"),
}
# What a settled record holds besides its writer.
SETTLED: Dict[str, Dict[str, str]] = {
    "tick": {"index_last_written_by": "tick", "holder": "none", "starter": "absent"},
    "watcher": {"index_last_written_by": "watcher", "holder": "required", "starter": "deployed"},
}
# Absent, the record is production before W1's first writer-switch: the tick writes.
ABSENT: Dict[str, Any] = {
    "schema": SCHEMA,
    "writer": "tick",
    "step": "settled",
    "index_last_written_by": "tick",
    "holder": "none",
    "starter": "absent",
    "release": None,
    "at": None,
    "bound_at": None,
}
FIELDS = tuple(ABSENT)
# The sources the production failure check judges under each value of ``writer``.
BY_WRITER = {"tick": "tick", "watcher": "watcher", "switching": "writer-switch", "returning": "writer-switch"}
GROUPS: Dict[str, Tuple[str, ...]] = {
    "tick": (
        "tick",
        "cycle-current",
        "cycle-trailing",
        "job-blob-collection",
        "job-tba-sweep",
        "job-team-refresh",
        "job-icon-update",
        "job-reprocess",
        "job-row-store-fill",
        "job-replay",
        "job-season-figures-fill",
        "api",
    ),
    "watcher": ("watcher", "watcher-nightly", "starter", "past-season-run", "api"),
    "writer-switch": ("writer-switch",),
}

_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_RELEASE = re.compile(r"[0-9a-f]{40}")


class BadRecord(Exception):
    """The stored record is not a schema-1 switch record; ``str(e)`` says what is wrong. Never
    read as any state: a reader that meets it fails (the failure check's
    ``record-unreadable``, the adoption's refusal)."""


def _problem(obj: Any) -> Optional[str]:
    if not isinstance(obj, dict):
        return "not an object"
    if sorted(obj) != sorted(FIELDS):
        return f"fields {sorted(obj)} are not {sorted(FIELDS)}"
    if obj["schema"] != SCHEMA:
        return f"schema {obj['schema']!r} is not {SCHEMA}"
    writer = obj["writer"]
    if writer not in STEPS:
        return f"writer {writer!r} is not one of {', '.join(STEPS)}"
    if obj["step"] not in STEPS[writer]:
        return f"step {obj['step']!r} is not a step of {writer}"
    for name, values in (("index_last_written_by", ("tick", "watcher")), ("holder", ("none", "required")),
                         ("starter", ("absent", "deployed"))):
        if obj[name] not in values:
            return f"{name} {obj[name]!r} is not one of {', '.join(values)}"
    if not (isinstance(obj["release"], str) and _RELEASE.fullmatch(obj["release"])):
        return f"release {obj['release']!r} is not a commit"
    if not (isinstance(obj["at"], str) and _ISO.fullmatch(obj["at"])):
        return f"at {obj['at']!r} is not a UTC time"
    settled = writer in SETTLED
    if settled and obj["bound_at"] is not None:
        return f"a settled record ({writer}) has a bound"
    if not settled and not (isinstance(obj["bound_at"], str) and _ISO.fullmatch(obj["bound_at"])):
        return f"a record in progress ({writer}) has no bound"
    if settled and any(obj[k] != v for k, v in SETTLED[writer].items()):
        return f"a settled {writer} holds {[obj[k] for k in SETTLED[writer]]}, not {list(SETTLED[writer].values())}"
    return None


def parse(raw: bytes) -> Dict[str, Any]:
    """The stored record, checked; anything else raises ``BadRecord``."""
    try:
        obj = json.loads(raw)
    except ValueError as e:
        raise BadRecord(f"{KEY}: not JSON ({e})") from e
    problem = _problem(obj)
    if problem is not None:
        raise BadRecord(f"{KEY}: {problem}")
    return obj


def read(bucket: Any) -> Tuple[Dict[str, Any], Optional[str]]:
    """``(record, etag)``: the stored record and its ETag, or ``ABSENT`` (a copy) and None when
    there is none. A record that does not parse raises ``BadRecord``."""
    got = bucket.get_tagged(KEY)
    if got is None:
        return dict(ABSENT), None
    raw, etag = got
    return parse(raw), etag


def holder(record: Dict[str, Any]) -> str:
    """The holder the production API Worker must have: the record's ``holder``, which only the
    switch's steps ``holder`` and ``holder-none`` change."""
    return str(record["holder"])


def judged_group(record: Dict[str, Any]) -> str:
    """The group of sources the production failure check judges under this record."""
    return BY_WRITER[record["writer"]]


def late(record: Dict[str, Any], now: datetime) -> bool:
    """Whether the source ``writer-switch`` is late: the record is in progress and ``now`` is
    past its ``bound_at``."""
    if record["writer"] in SETTLED:
        return False
    bound = datetime.strptime(record["bound_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return now > bound
