"""Health checks over event data (item 17), supplied by the event-data unit.

Each function takes the cycle's objects and the year and returns one
InvariantResult (name, count of failures, up to five example keys, and the
events noted: at a settled off-season event, data TBA lacks is a note, not a
failure; requirements F14). The
publishing side (src/data/invariants.py) registers them, runs them at the end
of each cycle and logs `HEALTH FAIL invariant {name} …` for a nonzero count.
"""

import calendar
import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple
from zoneinfo import available_timezones

from src import clock
from src.data import trailing
from src.data.invariants import Invariant, InvariantResult
from src.data.utils import objs_type
from src.data.match_order import ROUNDS, frame, season_order, season_placement, sets_in_order
from src.db.models import Event, Match
from src.site.freshness import is_settled
from src.tba.constants import PLACEHOLDER_TEAMS, VALID_DISTRICTS
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus

_PLACEHOLDERS = frozenset(PLACEHOLDER_TEAMS)

MAX_EXAMPLES = 5

# An event still Ongoing this many days after its end date is stuck.
PAST_END_DAYS = 1


Results = List[InvariantResult]


def _result(name: str, failing: List[str], noted: Iterable[str] = ()) -> Results:
    """The contract's Invariant returns a list; each check here gives one."""
    failing = sorted(set(failing))
    return [
        InvariantResult(
            name, len(failing), failing[:MAX_EXAMPLES], tuple(sorted(set(noted))), tuple(failing)
        )
    ]


def _now_ms() -> int:
    """The checks' clock, the calendar clock in ms (tests replace it)."""
    return clock.now_ms()


def _settled_offseason(event: Event, now_ms: int) -> bool:
    """An off-season event that has settled: from then on the mirror goes
    with the data it has, and what TBA lacks for it is not a failure (owner
    decision, the requirements' "Settled events")."""
    return event.type == EventType.OFFSEASON and is_settled(
        event.start_date, event.end_date, now_ms
    )


def live_event_past_end_not_completed(
    objs: objs_type, year: int, today: Optional[str] = None
) -> Results:
    """A live year's event still Ongoing when it should be Completed: an
    in-season event that ended more than a day ago (UTC), and any event once
    it has settled (the cycle's ``settle`` should have completed it). An
    off-season event still Ongoing before it settles is not a failure: its
    playoffs may never be entered at TBA."""
    failing: List[str] = []
    if trailing.is_live_year(year):
        if today is None:
            now_ms = _now_ms()
            today = datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime(
                "%Y-%m-%d"
            )
        else:
            now_ms = calendar.timegm(datetime.strptime(today, "%Y-%m-%d").timetuple()) * 1000
        cutoff = (
            datetime.strptime(today, "%Y-%m-%d") - timedelta(days=PAST_END_DAYS)
        ).strftime("%Y-%m-%d")
        for event in objs[2].values():
            if event.status != EventStatus.ONGOING:
                continue
            if is_settled(event.start_date, event.end_date, now_ms):
                failing.append(event.key)
            elif event.type != EventType.OFFSEASON and event.end_date < cutoff:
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
    stored, with no alliance on its team event. A robot that played in
    another's place has the alliance of the side it played on
    (``playoffs.apply_to_team_events``), so what is left is a robot no
    alliance can be found for: a placeholder robot, or an alliance missing
    from TBA's list. At a settled off-season event that is TBA's data, which
    the mirror goes with: a note naming the event, not a failure. At an
    in-season event, or before the event settles, it fails."""
    failing: List[str] = []
    noted: List[str] = []
    now_ms = _now_ms()
    for key in _played(objs, elim_only=True):
        te = objs[3].get(key)
        event = objs[2].get(key.split("_", 1)[1])
        if te is None or event is None or event.alliances is None:
            continue
        if te.elim_alliance is None:
            if _settled_offseason(event, now_ms):
                noted.append(event.key)
            else:
                failing.append(key)
    return _result("playoff_team_without_alliance", failing, noted)


def epa_pre_elim_mismatch(objs: objs_type, year: int) -> Results:
    """EPA after qualifications differs from the EPA the team's first playoff
    match was predicted from (by more than rounding)."""
    first_playoff: Dict[str, Optional[float]] = {}
    played_qual: Set[str] = set()
    for m in season_order(objs):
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


def _schedule_breaks(seq: List[Match], sets_ordered: bool) -> List[str]:
    """The matches of one event's sequence that break its schedule: a
    qualification match after a later-numbered one, a round after a later
    round, a set's match after its next, and where set numbers are the play
    order (``sets_in_order``) a set started before the set ahead of it."""
    out: List[str] = []
    last_round, last_qual = -1, 0
    set_last: Dict[Tuple[int, int], int] = {}
    started: Dict[int, int] = {}
    for m in seq:
        rank = ROUNDS[CompLevel(m.comp_level).value]
        if rank < last_round:
            out.append(m.key)
        last_round = max(last_round, rank)
        if rank == 0:
            if m.match_number < last_qual:
                out.append(m.key)
            last_qual = max(last_qual, m.match_number)
            continue
        if set_last.get((rank, m.set_number), 0) > m.match_number:
            out.append(m.key)
        if (rank, m.set_number) not in set_last:
            if sets_ordered and started.get(rank, 0) > m.set_number:
                out.append(m.key)
            started[rank] = max(started.get(rank, 0), m.set_number)
        set_last[(rank, m.set_number)] = m.match_number
    return out


def _comes_before(a: Event, b: Event) -> bool:
    """Whether a team's matches at ``a`` all come before its matches at
    ``b``: ``a`` ends before ``b`` starts, or ``b`` is the one-day finals of
    the divisions ``a`` belongs to (in-season events, ``a`` longer, ending
    the day ``b`` is held: championship divisions and Einstein, district
    championship divisions and their finals). Off-season events on the same
    day are left alone: TBA lists one team at two of them (5125 at 2025mogw
    and 2025witw on 10-11)."""
    if a.end_date < b.start_date:
        return True
    in_season = EventType.OFFSEASON not in (a.type, b.type)
    return (
        in_season
        and a.end_date == b.start_date == b.end_date
        and a.start_date < a.end_date
    )


def match_order(objs: objs_type, year: int) -> Results:
    """The season's order (``src/data/match_order.py``) out of place: a
    match placed outside its event's frame or its season; an event's
    matches out of its schedule's order; or a team's matches at an event
    rated after its matches at an event that comes after it
    (``_comes_before``: a division before Einstein, a team's events in the
    order of their dates; placeholder robots 9970-9999 play everywhere and
    are left out). The examples are the matches. The events whose times the
    order did not all keep are noted, with the counts in a log line."""
    keys, placed = season_placement(objs)
    by_event: Dict[str, List[Match]] = {}
    for m in objs[4].values():
        by_event.setdefault(m.event, []).append(m)
    failing: List[str] = []
    for key, matches in by_event.items():
        first, last = frame(year, objs[2].get(key))
        seq = sorted(matches, key=lambda m: keys[m.key])
        failing += [m.key for m in seq if not first <= keys[m.key][0] <= last]
        failing += _schedule_breaks(seq, sets_in_order(objs[2].get(key)))
    # Per team and event: the first and last key of its matches there.
    spans: Dict[Tuple[int, str], Tuple[Any, Any, str]] = {}
    for m in objs[4].values():
        for team in m.get_red() + m.get_blue():
            if team in _PLACEHOLDERS:
                continue
            k = keys[m.key]
            span = spans.get((team, m.event))
            if span is None or k > span[1]:
                span = (k if span is None else span[0], k, m.key)
            elif k < span[0]:
                span = (k, span[1], span[2])
            spans[(team, m.event)] = span
    by_team: Dict[int, List[str]] = {}
    for team, event_key in spans:
        by_team.setdefault(team, []).append(event_key)
    for team, event_keys in by_team.items():
        for a in event_keys:
            for b in event_keys:
                ea, eb = objs[2].get(a), objs[2].get(b)
                if a == b or ea is None or eb is None:
                    continue
                if not (_date(ea.end_date) and _date(eb.start_date)):
                    continue
                if _comes_before(ea, eb) and spans[(team, a)][1] > spans[(team, b)][0]:
                    failing.append(spans[(team, a)][2])
    for event_key, n in sorted(placed.items()):
        print(f"MATCH ORDER {event_key} times_not_kept={n}")
    return _result("match_order", failing, placed.keys())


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
    match_order,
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
