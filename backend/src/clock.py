"""The calendar clock (the match-day rehearsal's design, "The rehearsal clock").

The pipeline reads time for two purposes. A **calendar reading** asks what moment of the
season it is (which events are in play, whether an event has started, ended or settled,
which matches are upcoming, the trailing window, the stamps written into files) and goes
through this module: `now()`, `now_ms()`, `naive()`. A **duration** asks how long something
took or has waited (budgets, bounds, time-outs, retry waits, graces) and stays on the wall
clock. `tests/test_clock_guard.py` holds every wall-clock read in `backend/src` to one or
the other.

With the setting `CLOCK_PLAN` unset (production) the calendar clock is the wall clock. Set,
it is the rehearsal clock that the plan maps the wall clock to:

  {"start_wall": "2027-01-05T16:00:00Z",
   "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3}, ...]}

Before `start_wall` the rehearsal clock holds at the first segment's `from`; from then it runs
through the segments in turn, each at its `rate` (rehearsal seconds per wall second, an
integer from 1 to 6); after the last segment it holds at its `to`. Segments are contiguous
and in order; anything else is `BadSetting`.

The stand-in (`backend/matchday/stand_in`) and the conductor read the same plan through
`parse_plan`, `rehearsal_time` and `wall_time`, which are pure.

Standard library only.
"""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Tuple

from src import settings
from src.settings import BadSetting

MIN_RATE = 1
MAX_RATE = 6

# The wall clock the calendar clock reads, in seconds since the epoch; tests set it.
_wall_s: Callable[[], float] = time.time


@dataclass(frozen=True)
class Segment:
    """One stretch of the rehearsal clock: from `start` to `end` (rehearsal times, UTC,
    aware) at `rate` rehearsal seconds per wall second. JSON keys `from`, `to`, `rate`."""

    start: datetime
    end: datetime
    rate: int

    @property
    def wall_length(self) -> timedelta:
        return (self.end - self.start) / self.rate


@dataclass(frozen=True)
class Plan:
    """The clock plan: when the rehearsal clock starts moving (`start_wall`, a wall time,
    UTC, aware) and its segments, contiguous and in order."""

    start_wall: datetime
    segments: Tuple[Segment, ...]

    @property
    def start(self) -> datetime:
        """The rehearsal time the clock holds at before `start_wall`."""
        return self.segments[0].start

    @property
    def end(self) -> datetime:
        """The rehearsal time the clock holds at after its last segment."""
        return self.segments[-1].end

    @property
    def end_wall(self) -> datetime:
        """The wall time at which the last segment ends."""
        return self.start_wall + sum((s.wall_length for s in self.segments), timedelta())


def _utc(value: object, where: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise BadSetting(f"CLOCK_PLAN: {where} is not a UTC time ending in Z: {value!r}")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise BadSetting(f"CLOCK_PLAN: {where} is not a time: {value!r}") from None
    return parsed


def parse_plan(text: str) -> Plan:
    """The plan in `text` (the setting `CLOCK_PLAN`'s JSON). Raises `BadSetting` naming what
    is wrong: not JSON, an unknown or missing key, a time not in UTC, no segment, a segment
    that is empty or runs backwards, a rate that is not an integer from 1 to 6, or segments
    that are not contiguous and in order."""
    try:
        data = json.loads(text)
    except ValueError:
        raise BadSetting("CLOCK_PLAN: not JSON") from None
    if not isinstance(data, dict) or set(data) != {"start_wall", "segments"}:
        raise BadSetting("CLOCK_PLAN: an object with exactly the keys start_wall and segments is needed")
    start_wall = _utc(data["start_wall"], "start_wall")
    raw = data["segments"]
    if not isinstance(raw, list) or not raw:
        raise BadSetting("CLOCK_PLAN: segments is not a list of at least one segment")
    segments = []
    for i, s in enumerate(raw):
        if not isinstance(s, dict) or set(s) != {"from", "to", "rate"}:
            raise BadSetting(f"CLOCK_PLAN: segment {i} needs exactly the keys from, to and rate")
        rate = s["rate"]
        if isinstance(rate, bool) or not isinstance(rate, int) or not MIN_RATE <= rate <= MAX_RATE:
            raise BadSetting(f"CLOCK_PLAN: segment {i}'s rate is not an integer from {MIN_RATE} to {MAX_RATE}")
        seg = Segment(_utc(s["from"], f"segment {i}'s from"), _utc(s["to"], f"segment {i}'s to"), rate)
        if seg.end <= seg.start:
            raise BadSetting(f"CLOCK_PLAN: segment {i} does not end after it starts")
        if segments and segments[-1].end != seg.start:
            raise BadSetting(f"CLOCK_PLAN: segment {i} does not start where segment {i - 1} ends")
        segments.append(seg)
    return Plan(start_wall, tuple(segments))


def rehearsal_time(plan: Plan, wall: datetime) -> datetime:
    """The rehearsal clock's time at the wall time `wall` (aware)."""
    if wall <= plan.start_wall:
        return plan.start
    left = wall - plan.start_wall
    for seg in plan.segments:
        if left < seg.wall_length:
            return seg.start + left * seg.rate
        left -= seg.wall_length
    return plan.end


def wall_time(plan: Plan, rehearsal: datetime) -> datetime:
    """The wall time at which the moving rehearsal clock reads `rehearsal` (aware): for the
    plan's start, `start_wall`; for its end, `end_wall`. Raises `ValueError` for a time
    outside the plan, which the clock never reads while it moves."""
    if rehearsal < plan.start or rehearsal > plan.end:
        raise ValueError(f"{rehearsal.isoformat()} is outside the plan ({plan.start.isoformat()} to "
                         f"{plan.end.isoformat()})")
    wall = plan.start_wall
    for seg in plan.segments:
        if rehearsal <= seg.end:
            return wall + (rehearsal - seg.start) / seg.rate
        wall += seg.wall_length
    raise AssertionError("unreachable: the plan's end was checked")


# The last value of `CLOCK_PLAN` parsed and its plan, so a value is parsed once.
_parsed: Tuple[str, Optional[Plan]] = ("", None)


def plan_in_force() -> Optional[Plan]:
    """The plan of the setting `CLOCK_PLAN`, parsed once per value; None when it is unset or
    empty (production). A malformed plan raises `BadSetting`."""
    global _parsed
    text = settings.tunable("CLOCK_PLAN")
    if text != _parsed[0]:
        _parsed = (text, parse_plan(text) if text else None)
    return _parsed[1]


def now() -> datetime:
    """The calendar clock: the moment of the season, UTC, aware. The wall clock (`_wall_s`)
    when no plan is in force, else `rehearsal_time(plan, wall)`."""
    wall = wall_now()
    plan = plan_in_force()
    return wall if plan is None else rehearsal_time(plan, wall)


def now_ms() -> int:
    """`now()` in whole milliseconds since the epoch."""
    return int(now().timestamp() * 1000)


def naive() -> datetime:
    """`now()` in UTC without its zone, for the sites that read `datetime.now()` on a
    machine whose zone is UTC; with no plan in force it equals `datetime.now()` there."""
    return now().replace(tzinfo=None)


def wall_now() -> datetime:
    """The wall clock (`_wall_s`), UTC, aware: what the rehearsal clock is mapped from."""
    return datetime.fromtimestamp(_wall_s(), timezone.utc)
