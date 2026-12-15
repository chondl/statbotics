"""Health checks over event data (item 17), supplied by the event-data unit.

Each function takes the cycle's objects and the year and returns one
InvariantResult (name, count of failures, up to five example keys). The
publishing side (src/data/invariants.py) registers them, runs them at the end
of each cycle and logs `HEALTH FAIL invariant {name} …` for a nonzero count.
"""

import calendar
import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Dict, FrozenSet, List, Optional, Set
from zoneinfo import available_timezones

from src.data import trailing
from src.data.invariants import Invariant, InvariantResult
from src.data.utils import objs_type
from src.tba.constants import VALID_DISTRICTS
from src.types.enums import EventStatus, MatchStatus

MAX_EXAMPLES = 5

# An event still Ongoing this many days after its end date is stuck.
PAST_END_DAYS = 1


Results = List[InvariantResult]


def _result(name: str, failing: List[str]) -> Results:
    """The contract's Invariant returns a list; each check here gives one."""
    failing = sorted(set(failing))
    return [InvariantResult(name, len(failing), failing[:MAX_EXAMPLES])]


def live_event_past_end_not_completed(
    objs: objs_type, year: int, today: Optional[str] = None
) -> Results:
    """A live year's event that ended more than a day ago (UTC) and is not
    Completed."""
    failing: List[str] = []
    if trailing.is_live_year(year):
        today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        cutoff = (
            datetime.strptime(today, "%Y-%m-%d") - timedelta(days=PAST_END_DAYS)
        ).strftime("%Y-%m-%d")
        for event in objs[2].values():
            if event.status == EventStatus.ONGOING and event.end_date < cutoff:
                failing.append(event.key)
    return _result("live_event_past_end_not_completed", failing)


def _played(objs: objs_type, elim_only: bool = False) -> Set[str]:
    """Team event keys ("{team}_{event}") of every robot on the field in a
    played match (not disqualified, not a surrogate)."""
    out: Set[str] = set()
    for m in objs[4].values():
        if m.status != MatchStatus.COMPLETED or m.winner is None:
            continue
        if elim_only and not m.elim:
            continue
        skip = set(m.get_red_dqs() + m.get_blue_dqs())
        skip |= set(m.get_red_surrogates() + m.get_blue_surrogates())
        for t in m.get_red() + m.get_blue():
            if t not in skip:
                out.add(f"{t}_{m.event}")
    return out


def played_team_without_record(objs: objs_type, year: int) -> Results:
    """A team that played a decided match at an event (offseason included)
    whose team event has no record."""
    failing = [
        key
        for key in _played(objs)
        if key in objs[3] and (objs[3][key].count or 0) == 0
    ]
    return _result("played_team_without_record", failing)


def playoff_team_without_alliance(objs: objs_type, year: int) -> Results:
    """A team that played a playoff match at an event whose alliance list is
    stored, with no alliance on its team event."""
    failing: List[str] = []
    for key in _played(objs, elim_only=True):
        te = objs[3].get(key)
        event = objs[2].get(key.split("_", 1)[1])
        if te is None or event is None or event.alliances is None:
            continue
        if te.elim_alliance is None:
            failing.append(key)
    return _result("playoff_team_without_alliance", failing)


def epa_pre_elim_mismatch(objs: objs_type, year: int) -> Results:
    """EPA after qualifications differs from the EPA the team's first playoff
    match was predicted from (by more than rounding)."""
    first_playoff: Dict[str, Optional[float]] = {}
    played_qual: Set[str] = set()
    for m in sorted(objs[4].values(), key=lambda m: m.time or 0):
        if not m.elim:
            for team_str in m.epas or {}:
                played_qual.add(f"{team_str}_{m.event}")
            continue
        for team_str, pre in (m.pre_epas or {}).items():
            first_playoff.setdefault(f"{team_str}_{m.event}", pre.get("epa"))
    failing: List[str] = []
    for key, pre in first_playoff.items():
        te = objs[3].get(key)
        # No qualification match played: nothing to compare.
        if te is None or pre is None or key not in played_qual:
            continue
        if abs((te.epa_pre_elim or 0) - pre) > 0.011:
            failing.append(key)
    return _result("epa_pre_elim_mismatch", failing)


def unknown_district(objs: objs_type, year: int) -> Results:
    """A district TBA names that the code does not know (F2.4): the event
    reader flattens it to no district, so it shows here through the team
    years, which carry TBA's abbreviation, and any event that kept one. The
    examples are the districts, to add to ``VALID_DISTRICTS``."""
    named = [ty.district for ty in objs[1].values()]
    named += [e.district for e in objs[2].values()]
    return _result(
        "unknown_district",
        [d for d in named if d is not None and d not in VALID_DISTRICTS],
    )


def _date(value: Optional[str]) -> Optional[date]:
    """The calendar date ``YYYY-MM-DD`` names, or None when it names none."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", value) if isinstance(value, str) else None
    if m is None:
        return None
    y, mo, d = (int(g) for g in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]):
        return None
    return date(y, mo, d)


def event_without_valid_dates(objs: objs_type, year: int) -> Results:
    """An event whose start or end is not a calendar date, or ends before it
    starts (F6.3): its window, and so its freshness, cannot be judged."""
    failing = []
    for event in objs[2].values():
        start, end = _date(event.start_date), _date(event.end_date)
        if start is None or end is None or end < start:
            failing.append(event.key)
    return _result("event_without_valid_dates", failing)


@lru_cache(maxsize=1)
def _zones() -> FrozenSet[str]:
    """Every IANA zone name (the system's and the ``tzdata`` package's)."""
    return frozenset(available_timezones())


def _zone_known(name: str) -> bool:
    return name in _zones()


def invalid_time_zone(objs: objs_type, year: int) -> Results:
    """An event whose time zone is set and is not a known IANA zone (F6.4):
    pages fall back to the UTC date for it. The fix is an entry in the event
    correction table. An event with no zone uses the UTC date by design."""
    failing = [
        event.key
        for event in objs[2].values()
        if event.timezone is not None and not _zone_known(event.timezone)
    ]
    return _result("invalid_time_zone", failing)


# Found by name by src/data/invariants.py, which runs each at the end of
# every cycle.
INVARIANTS: List[Invariant] = [
    live_event_past_end_not_completed,
    played_team_without_record,
    playoff_team_without_alliance,
    epa_pre_elim_mismatch,
]

# The checks of what TBA's event data names (F2.4, F6.3, F6.4), found by
# name with INVARIANTS and run after them.
SHAPE_INVARIANTS: List[Invariant] = [
    unknown_district,
    event_without_valid_dates,
    invalid_time_zone,
]


def event_invariants(objs: objs_type, year: int) -> Results:
    """Every event-data health check, in one call."""
    return [result for check in INVARIANTS for result in check(objs, year)]
