"""The order of a season's matches: the order the EPA replay rates them in, and
every other reader that needs the order matches were played in (owner
decisions, Tue 2026-12-15). Computed where it is needed, never stored:
``Match.time`` stays TBA's scheduled time (or the reader's stand-in where TBA
gives none), which the API and the files publish.

Within an event, the schedule decides what it knows and TBA's times decide the
rest:

- qualification matches by match number, then each playoff round in turn
  (eighths, quarters, semis, finals);
- within a playoff round, a set's matches by match number (``sf9m2`` replays
  ``sf9m1``); in the 8-alliance double elimination bracket the sets in set
  order (``sets_in_order``);
- anything else (the order of a round's sets in other formats: best of three,
  two-match series like ``2026azrl``, 4-alliance brackets, round robins) by
  TBA's time.

So the order never depends on a time where the schedule knows better: TBA's
times go wrong in blocks (2025alhu's qualification matches 59 to 81 keep
Saturday times though played Friday; 2024micmp2's playoffs carry Friday times;
2019isde3's qualifications are twelve hours late; 2006nh's playoffs are timed in
1900; 2026miwyo's finals have none). The time played (``actual_time``) is not
used.

Each match then gets a place in the season's order, a key ``(anchor, event,
index)``. The matches whose times form the longest run that agrees with the
event's order (and lie in the event's frame) are anchored at their own times;
every other match is anchored at the kept match before it (before the first
kept match, at the first kept match, its index putting it first), so one wrong
time moves only itself. An event with no usable time is anchored at its first day.
Every anchor is a kept time or the event's first day, so no match leaves its
event's frame or its season.
"""

import bisect
import calendar
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from src.db.models import Event, Match
from src.types.enums import CompLevel

ROUNDS = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}
# TBA's playoff_type of the 8-alliance double elimination bracket (also
# src/data/playoffs.py, which imports this module).
DOUBLE_ELIM_8 = 10
DAY_S = 24 * 3600
# The frame is the event's dates widened by this much on each side: TBA's dates
# are themselves wrong at times (2019nyli2 played 2.3 days after its listed end;
# 2014abca a day after).
FRAME_MARGIN_S = 3 * DAY_S

Key = Tuple[int, str, int]


def _level(m: Match) -> str:
    return CompLevel(m.comp_level).value


def _midnight(date: Any) -> Optional[int]:
    """00:00 UTC of a ``YYYY-MM-DD`` date, or None when it names no calendar
    date (the frame is then the season's; ``event_without_valid_dates``
    fails)."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", date) if isinstance(date, str) else None
    if m is None:
        return None
    y, mo, d = (int(g) for g in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]):
        return None
    return calendar.timegm((y, mo, d, 0, 0, 0))


def frame(year: int, event: Optional[Event]) -> Tuple[int, int]:
    """``(first, last)`` second a match of the event may be placed at: its
    season's year (UTC), and its dates widened by ``FRAME_MARGIN_S`` when it
    has two valid dates."""
    first = calendar.timegm((year, 1, 1, 0, 0, 0))
    last = calendar.timegm((year + 1, 1, 1, 0, 0, 0)) - 1
    start = None if event is None else _midnight(event.start_date)
    end = None if event is None else _midnight(event.end_date)
    if start is not None and end is not None:
        first = max(first, start - FRAME_MARGIN_S)
        last = min(last, end + DAY_S + FRAME_MARGIN_S)
    return first, last


def _first_day(year: int, event: Optional[Event], bounds: Tuple[int, int]) -> int:
    start = None if event is None else _midnight(event.start_date)
    day = bounds[0] if start is None else start
    return min(max(day, bounds[0]), bounds[1])


def _usable(t: Any, bounds: Tuple[int, int]) -> bool:
    return isinstance(t, int) and not isinstance(t, bool) and bounds[0] <= t <= bounds[1]


def sets_in_order(event: Optional[Event]) -> bool:
    """Whether the event's set numbers are the order its sets are played in:
    the 8-alliance double elimination bracket of every season since 2023
    (TBA's ``playoff_type`` 10). Elsewhere a round's sets either share no
    robot (best of three, two-match series) or follow an order the numbers do
    not give (2026miwyo's 4-alliance bracket played sf4 before sf3), and TBA's
    times order them."""
    return event is not None and event.playoff_type == DOUBLE_ELIM_8


def event_sequence(
    matches: Iterable[Match], bounds: Tuple[int, int], sets_ordered: bool = False
) -> List[Match]:
    """An event's matches in the order they were played, as far as the
    schedule knows it (the module's rules), TBA's times deciding the rest.
    A match with no usable time is taken as soon as the schedule allows."""
    by_round: Dict[int, List[Match]] = {}
    for m in matches:
        by_round.setdefault(ROUNDS[_level(m)], []).append(m)
    out: List[Match] = []
    for rank in sorted(by_round):
        members = by_round[rank]
        if rank == 0:
            out.extend(sorted(members, key=lambda m: (m.match_number, m.key)))
            continue
        sets: Dict[int, List[Match]] = {}
        for m in sorted(members, key=lambda m: (m.set_number, m.match_number, m.key)):
            sets.setdefault(m.set_number, []).append(m)
        order = sorted(sets)
        heads = {s: 0 for s in order}
        started = 0  # sets whose first match is taken, in set order
        while any(heads[s] < len(sets[s]) for s in order):
            ready = [
                s for i, s in enumerate(order)
                if heads[s] < len(sets[s])
                and (heads[s] > 0 or not sets_ordered or i == started)
            ]

            def priority(s: int) -> Tuple[int, int, int]:
                m = sets[s][heads[s]]
                t = m.time if _usable(m.time, bounds) else -(2**62)
                return (t, m.set_number, m.match_number)

            s = min(ready, key=priority)
            if heads[s] == 0:
                started += 1
            out.append(sets[s][heads[s]])
            heads[s] += 1
    return out


def _kept(seq: Sequence[Match], bounds: Tuple[int, int]) -> List[bool]:
    """Which matches keep their time: the longest run of usable times that
    never decreases along the sequence (the earliest such run on ties)."""
    idx = [i for i, m in enumerate(seq) if _usable(m.time, bounds)]
    tails: List[int] = []  # time at the end of the best run of each length
    tail_at: List[int] = []  # index in seq of that end
    back: Dict[int, int] = {}
    for i in idx:
        t = seq[i].time
        j = bisect.bisect_right(tails, t)
        back[i] = tail_at[j - 1] if j > 0 else -1
        if j == len(tails):
            tails.append(t)
            tail_at.append(i)
        else:
            tails[j] = t
            tail_at[j] = i
    kept = [False] * len(seq)
    i = tail_at[-1] if tail_at else -1
    while i >= 0:
        kept[i] = True
        i = back[i]
    return kept


def event_keys(
    matches: Iterable[Match], year: int, event: Optional[Event]
) -> Tuple[Dict[str, Key], int]:
    """Each match's key in the season's order, and how many matches did not
    keep their time (the event's overrides)."""
    bounds = frame(year, event)
    seq = event_sequence(matches, bounds, sets_in_order(event))
    kept = _kept(seq, bounds)
    name = "" if not seq else seq[0].event
    keys: Dict[str, Key] = {}
    kept_idx = [i for i, k in enumerate(kept) if k]
    if not kept_idx:
        # No usable time at all: from the event's first day, in its order.
        day = _first_day(year, event, bounds)
        for i, m in enumerate(seq):
            keys[m.key] = (day, name, i)
        return keys, len(seq)
    # Anchors never decrease along the sequence, so (anchor, event, index)
    # keeps the event's order, including a kept time equal to the anchor of
    # the placed matches before it.
    anchor = seq[kept_idx[0]].time  # the matches before the first kept one
    for i, m in enumerate(seq):
        if kept[i]:
            anchor = m.time
        keys[m.key] = (anchor, name, i)
    return keys, kept.count(False)


def season_keys(objs: Any) -> Dict[str, Key]:
    """Every match's key in the season's order (``objs``: the cycle's
    objects)."""
    return season_placement(objs)[0]


def season_placement(objs: Any) -> Tuple[Dict[str, Key], Dict[str, int]]:
    """Every match's key, and per event the number of matches that did not
    keep their time."""
    return placement(objs[0].year, objs[2], objs[4].values())


def placement(
    year: int, events: Dict[str, Event], matches: Iterable[Match]
) -> Tuple[Dict[str, Key], Dict[str, int]]:
    """``season_placement`` of the matches given, grouped by event (each
    event's order is computed from the matches of it given, so a reader that
    holds only some of an event's matches orders them among themselves)."""
    by_event: Dict[str, List[Match]] = {}
    for m in matches:
        by_event.setdefault(m.event, []).append(m)
    keys: Dict[str, Key] = {}
    placed: Dict[str, int] = {}
    for event_key, event_matches in by_event.items():
        k, n = event_keys(event_matches, year, events.get(event_key))
        keys.update(k)
        if n:
            placed[event_key] = n
    return keys, placed


def season_order(objs: Any) -> List[Match]:
    """The season's matches in the order the EPA replay rates them."""
    keys = season_keys(objs)
    return sorted(objs[4].values(), key=lambda m: keys[m.key])


def in_event_order(matches: Iterable[Match], event: Optional[Event]) -> List[Match]:
    """One event's matches in the order they were played (``event_sequence``),
    for readers that ask about sequence: which match came last, which side a
    robot first played on. ``event`` is required (``None`` only for an event
    the season does not list), so every reader orders an event as the
    season's order does: its frame and, in the 8-alliance double elimination
    bracket, its sets in set order."""
    ms = list(matches)
    if not ms:
        return ms
    return event_sequence(ms, frame(ms[0].year, event), sets_in_order(event))
