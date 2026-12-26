#!/usr/bin/env python3
"""The switch record, the rig's side (the watcher-in-production plan, interfaces 1, 8 and 13; the
contract backend/tests/data/writer_state_contract.json). Standard library only.

`watcher/writer_state.json` in the private bucket is the one record of which writer production
has and how far a writer switch or a way back has gone. Only the ship's steps
`writer-switch-prepare` and `writer-switch` (writer_switch.py) write it, through this module:
`read` it, `advance` it by one step, `write` it over the ETag read (If-None-Match: * while
absent). The server reads it with backend/src/writer_state.py, held to the same contract.

- `advance(record, step, now, release, bounds)`: the record after `step` completes, or
  `BadMove` for a move the contract does not list (a step out of order, a step of the way back
  that does not apply, a switch begun from a record that is not a settled tick whose index the
  tick wrote last). It sets the step's fields (`holder`, `starter`, `index_last_written_by`),
  the release and the time, and `bound_at`, the time plus the bound of the next step that
  applies (`STEP_BOUND`, seconds from `bounds`, which a test sets small).
- `remaining(record)`: the steps of the way back left to take, in order.
- `holder(record)`, `late(record, now)`: as the server's reader.
- `WATCHER_RUNS`: the value of WATCHER_RUNS the Makefile derives from each DATA_WRITER.
"""
import json
import re
import time
from datetime import datetime, timezone

import r2_api

KEY = "watcher/writer_state.json"
SCHEMA = 1
STEPS = {
    "tick": ("settled",),
    "watcher": ("settled",),
    "switching": ("prepared", "refusing", "paused", "drained", "adopted", "holder", "starter", "first-cycle"),
    # The full cycle before the scheduler jobs resume: a tick before it would publish the index
    # from Google's state at the switch, older than the watcher's.
    "returning": ("begun", "starter-removed", "returned", "holder-none", "rolled", "full-cycle", "resumed"),
}
SETTLED = {
    "tick": {"index_last_written_by": "tick", "holder": "none", "starter": "absent"},
    "watcher": {"index_last_written_by": "watcher", "holder": "required", "starter": "deployed"},
}
ABSENT = {"schema": SCHEMA, "writer": "tick", "step": "settled", "index_last_written_by": "tick", "holder": "none",
          "starter": "absent", "release": None, "at": None, "bound_at": None}
FIELDS = tuple(ABSENT)
WATCHER_RUNS = {"tick": "none", "watcher": "starter"}
# The grant's calendar (watcher-starter/src/grant.ts CALENDAR_KEY), and the age past which it
# names a grant that does not cycle (the failure check judges the source `starter` late past the
# same age, `calendar-age`).
CALENDAR_KEY = "watcher/calendar.json"
CALENDAR_FRESH_S = 150
# The seconds each step may take (settings of writer_switch.py; the contract's `bounds`).
BOUNDS = {
    "WRITER_SWITCH_READ_S": 15,
    "WRITER_SWITCH_DRAIN_S": 3615,
    "WRITER_SWITCH_FIRST_CYCLE_S": 900,
    "WRITER_SWITCH_STARTER_GONE_S": 600,
    "WRITER_SWITCH_ROLL_S": 900,
    "WRITER_SWITCH_STEP_S": 600,
    "WRITER_SWITCH_ADOPT_S": 1800,
    "WRITER_SWITCH_RETURN_S": 1800,
    "WRITER_SWITCH_FULL_CYCLE_S": 1800,
    "HANDOVER_CHECK_S": 600,
}
STEP_BOUND = {
    "prepared": "WRITER_SWITCH_STEP_S", "refusing": "WRITER_SWITCH_ROLL_S", "paused": "WRITER_SWITCH_STEP_S",
    "drained": "WRITER_SWITCH_DRAIN_S", "adopted": "WRITER_SWITCH_ADOPT_S", "holder": "WRITER_SWITCH_STEP_S",
    "starter": "WRITER_SWITCH_STEP_S", "first-cycle": "WRITER_SWITCH_FIRST_CYCLE_S",
    "begun": "WRITER_SWITCH_STEP_S", "starter-removed": "WRITER_SWITCH_STARTER_GONE_S", "returned": "WRITER_SWITCH_RETURN_S",
    "holder-none": "WRITER_SWITCH_STEP_S", "rolled": "WRITER_SWITCH_ROLL_S", "resumed": "WRITER_SWITCH_STEP_S",
    "full-cycle": "WRITER_SWITCH_FULL_CYCLE_S", "settled": "WRITER_SWITCH_STEP_S",
}
# Fields a step sets when it completes.
# `index_last_written_by` becomes `watcher` at the step holder, the last step before the starter's
# deploy begins: from then on a watcher may write production (a ship that dies inside the deploy
# leaves the record at holder), so every put-back from there runs the return job and the full
# cycle; a return job with nothing to return copies nothing.
EFFECTS = {
    "holder": {"holder": "required", "index_last_written_by": "watcher"},
    "starter": {"starter": "deployed"},
    "starter-removed": {"starter": "absent"},
    "holder-none": {"holder": "none"},
    "full-cycle": {"index_last_written_by": "tick"},
}
# When a step of the way back is taken at all, read from the record as it stands.
APPLIES = {
    # A starter the record does not name may exist from the step holder on (index the watcher's).
    "starter-removed": lambda r: r["starter"] == "deployed" or r["index_last_written_by"] == "watcher",
    "returned": lambda r: r["index_last_written_by"] == "watcher",
    "holder-none": lambda r: r["holder"] == "required",
    "full-cycle": lambda r: r["index_last_written_by"] == "watcher",
}

_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_RELEASE = re.compile(r"[0-9a-f]{40}")


class BadRecord(Exception):
    """The stored record, or one about to be written, is not a schema-1 switch record."""


class BadMove(Exception):
    """A move of the record the contract does not list."""


class Lost(Exception):
    """The record changed since it was read (another writer): nothing was written."""


def iso(seconds):
    """An epoch time in seconds as ISO 8601 UTC to the second (fractions dropped)."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def _problem(obj):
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


def parse(raw):
    try:
        obj = json.loads(raw)
    except ValueError as e:
        raise BadRecord(f"{KEY}: not JSON ({e})") from None
    problem = _problem(obj)
    if problem is not None:
        raise BadRecord(f"{KEY}: {problem}")
    return obj


def holder(record):
    return record["holder"]


def late(record, now):
    if record["writer"] in SETTLED:
        return False
    return now > datetime.strptime(record["bound_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def remaining(record):
    """The steps of the way back still to take from a `returning` record, in order."""
    if record["writer"] != "returning":
        raise BadMove(f"{record['writer']} is not returning")
    steps = STEPS["returning"]
    left, probe = [], dict(record)
    for step in steps[steps.index(record["step"]) + 1:]:
        if APPLIES.get(step, lambda r: True)(probe):
            left.append(step)
            probe.update(EFFECTS.get(step, {}))
    return left


def _next_after(record):
    """The next step that applies after `record` (the step whose bound `bound_at` is), or
    `settled`."""
    writer, step = record["writer"], record["step"]
    if writer == "switching":
        steps = STEPS["switching"]
        i = steps.index(step)
        return steps[i + 1] if i + 1 < len(steps) else "settled"
    if writer == "returning":
        left = remaining(record)
        return left[0] if left else "settled"
    return None


def advance(record, step, now, release, bounds):
    """The record after `step` completes (see the module's text); `BadMove` otherwise."""
    writer, at = record["writer"], record["step"]
    if step == "prepared":
        if (writer, at, record["index_last_written_by"]) != ("tick", "settled", "tick"):
            raise BadMove(f"a switch begins only from a settled tick that wrote the index last, not {writer} {at}")
        to = "switching"
    elif step == "begun":
        if writer not in ("switching", "watcher"):
            raise BadMove(f"a way back begins only from switching or watcher, not {writer}")
        to = "returning"
    elif step == "settled":
        if _next_after(record) != "settled":
            raise BadMove(f"{writer} {at} does not settle: {_next_after(record)} is next")
        to = {"switching": "watcher", "returning": "tick"}.get(writer)
        if to is None:
            raise BadMove(f"{writer} is already settled")
    else:
        if writer not in ("switching", "returning") or _next_after(record) != step:
            raise BadMove(f"{step} does not follow {writer} {at}")
        to = writer
    moved = dict(record, **EFFECTS.get(step, {}))
    moved.update(writer=to, step=step, release=release, at=iso(now.timestamp()))
    nxt = _next_after(moved)
    moved["bound_at"] = None if nxt is None else iso(now.timestamp() + bounds[STEP_BOUND[nxt]])
    return moved


def resume(record, now, release, bounds):
    """A way back taken up again by a later ship: the same step, with the next step's bound
    counted from now. The bound an earlier ship set has passed (that ship failed at it), and
    left as it is it would fail every later ship at once; `BadMove` for any record but a
    `returning` one."""
    if record["writer"] != "returning":
        raise BadMove(f"only a way back is resumed, not {record['writer']} {record['step']}")
    moved = dict(record, release=release, at=iso(now.timestamp()))
    nxt = _next_after(moved)
    moved["bound_at"] = None if nxt is None else iso(now.timestamp() + bounds[STEP_BOUND[nxt]])
    return moved


def read(api):
    """(record, ETag): the stored record, or ABSENT (a copy) and None when there is none."""
    got = api.get_tagged(KEY)
    if got is None:
        return dict(ABSENT), None
    raw, etag = got
    return parse(raw), etag


def write(api, record, etag):
    """Write `record` over `etag` (None: only while absent); answers the new ETag. A record
    that breaks the contract is `BadRecord` and is not written; a lost condition is `Lost`."""
    problem = _problem(record)
    if problem is not None:
        raise BadRecord(f"{KEY}: not written: {problem}")
    try:
        return api.put_conditional(KEY, json.dumps(record, sort_keys=True).encode(), etag)
    except r2_api.Conflict as e:
        raise Lost(str(e)) from None
