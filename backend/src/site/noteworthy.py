"""The unfiltered Noteworthy file of a season and the current season's
Upcoming files, from in-memory objects (contract 3.6, F1.8).

Every season renders ``noteworthy_matches/{year}`` here, from the
pipeline's own objects: DuckDB would read the previous cycle's Parquet, and
a read that can fail. The
rule is ``db_duckdb.main.get_noteworthy_matches`` with no filter: completed
matches of the year at events other than offseason events, top 30 per
board, ties by match time. Scores are ``*_no_foul`` from 2016 (``*_score``
before), the losing score is always ``*_score``, and a missing value sorts
last (DuckDB's ``greatest``/``least`` skip NULLs; ``+`` with a NULL is NULL).
A live season's file also carries ``unsettled``, the windows of the events the
boards are drawn from (``render_noteworthy(live=True)``).
"""

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.db.models import Match
from src.site.freshness import season_windows
from src.types.enums import EventStatus, EventType, MatchStatus

TOP = 30


def _greatest(*values: Optional[float]) -> Optional[float]:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _least(*values: Optional[float]) -> Optional[float]:
    present = [v for v in values if v is not None]
    return min(present) if present else None


def _sum(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else a + b


def _top(matches: List[Match], value: Callable[[Match], Optional[float]]) -> List[Match]:
    def key(m: Match) -> Any:
        v = value(m)
        return (v is None, -(v or 0), m.time)

    return sorted(matches, key=key)[:TOP]


def noteworthy_matches(objs: Any) -> Dict[str, List[Match]]:
    """The boards of one season as Match lists."""
    year = objs[0].year
    events = objs[2]
    matches = [
        m
        for m in objs[4].values()
        if m.status == MatchStatus.COMPLETED
        and m.event in events
        and events[m.event].type != EventType.OFFSEASON
    ]
    red = "red_score" if year < 2016 else "red_no_foul"
    blue = "blue_score" if year < 2016 else "blue_no_foul"

    def field(name: str) -> Callable[[Match], Optional[float]]:
        return lambda m: getattr(m, name)

    out: Dict[str, List[Match]] = {
        "high_score": _top(matches, lambda m: _greatest(field(red)(m), field(blue)(m))),
        "combined_score": _top(matches, lambda m: _sum(field(red)(m), field(blue)(m))),
        "losing_score": _top(matches, lambda m: _least(m.red_score, m.blue_score)),
    }
    if year >= 2016:
        for part in ("auto", "teleop", "endgame"):
            out[f"high_{part}_score"] = _top(
                matches,
                lambda m, p=part: _greatest(getattr(m, f"red_{p}"), getattr(m, f"blue_{p}")),
            )
    return out


def render_noteworthy(objs: Any, live: bool = False) -> Dict[str, Any]:
    """``noteworthy_matches/{year}``'s payload: today's keys, Match.to_dict
    rows. ``live`` (the current season, and the trailing season while it is
    live): the windows of the events the boards are drawn from, every event
    but offseason ones, as ``unsettled`` (F6.3), so a page reads the file
    fresh only while one of them is open. A past season's file carries none."""
    out: Dict[str, Any] = {
        board: [m.to_dict() for m in ms] for board, ms in noteworthy_matches(objs).items()
    }
    if live:
        drawn_from = [e for e in objs[2].values() if e.type != EventType.OFFSEASON]
        out["unsettled"] = season_windows(drawn_from)
    return out


# The current season's four Upcoming files, ``upcoming_matches.limit=20.
# metric={metric}``, from the cycle's own objects (F1.8): the rule of
# ``db_duckdb.main.get_upcoming_matches`` with no filter and ``minutes=-1``:
# the season's upcoming matches predicted from five minutes ago to seven days
# after it, 20 of them. ``predicted_time`` orders by predicted time;
# ``max_epa`` and ``sum_epa`` by the larger or the summed predicted score,
# highest first; ``diff_epa`` by the predicted margin, smallest first. A
# missing value sorts last, ties by match time.
UPCOMING_METRICS = ("predicted_time", "max_epa", "sum_epa", "diff_epa")
UPCOMING_LIMIT = 20
UPCOMING_FROM_S = 5 * 60
UPCOMING_SPAN_S = 7 * 24 * 60 * 60


def _upcoming_value(m: Match, metric: str) -> Optional[float]:
    red, blue = m.epa_red_score_pred, m.epa_blue_score_pred
    if metric == "predicted_time":
        return m.predicted_time
    if metric == "max_epa":
        return _greatest(red, blue)
    if metric == "sum_epa":
        return _sum(red, blue)
    return None if red is None or blue is None else abs(red - blue)


def _upcoming_value_of(row: Dict[str, Any], metric: str) -> Optional[float]:
    """``_upcoming_value`` of a published ``Match.to_dict`` row."""
    red, blue = row["pred"]["red_score"], row["pred"]["blue_score"]
    if metric == "predicted_time":
        return row["predicted_time"]
    if metric == "max_epa":
        return _greatest(red, blue)
    if metric == "sum_epa":
        return _sum(red, blue)
    return None if red is None or blue is None else abs(red - blue)


def upcoming_events(events: List[Dict[str, Any]], now_s: float) -> List[str]:
    """The keys of a published events list (``events/{year}``'s rows) whose
    matches can be in an Upcoming file at ``now_s``: an event not yet
    completed that starts no later than the day after the files' span ends.
    A completed event has no match left to play."""
    last = datetime.fromtimestamp(now_s + UPCOMING_SPAN_S + 86400, tz=timezone.utc).date()
    return [
        e["key"]
        for e in events
        if e["status"] in (EventStatus.UPCOMING.value, EventStatus.ONGOING.value)
        and isinstance(e["start_date"], str)
        and e["start_date"] <= last.isoformat()
    ]


def render_upcoming(
    objs: Any, now_s: float, others: Sequence[Tuple[Dict[str, Any], str]] = ()
) -> Dict[str, List[dict]]:
    """Each Upcoming file's payload by metric: ``{"match", "event_name"}``
    rows, as the site route answered. ``others``: the other live season's
    matches, as its published event files hold them, with their event's
    name (leftover 5.2: while the trailing season is live, its events being
    played belong in the same files); both seasons' matches are ranked
    together by the same rule."""
    events = objs[2]
    start = int(now_s) - UPCOMING_FROM_S

    def in_span(status: Any, predicted: Optional[float]) -> bool:
        return (
            status == MatchStatus.UPCOMING.value
            and predicted is not None
            and start < predicted < start + UPCOMING_SPAN_S
        )

    # (value of each metric, match time, the row): own Match objects are
    # turned into rows only once chosen.
    pool: List[Tuple[Callable[[str], Optional[float]], int, Callable[[], dict]]] = [
        (
            lambda metric, m=m: _upcoming_value(m, metric),
            m.time,
            lambda m=m: {"match": m.to_dict(), "event_name": events[m.event].name},
        )
        for m in objs[4].values()
        if in_span(_enum_value(m.status), m.predicted_time) and m.event in events
    ]
    pool += [
        (
            lambda metric, row=row: _upcoming_value_of(row, metric),
            row["time"],
            lambda row=row, name=name: {"match": row, "event_name": name},
        )
        for row, name in others
        if in_span(row["status"], row["predicted_time"])
    ]
    out: Dict[str, List[dict]] = {}
    for metric in UPCOMING_METRICS:
        highest_first = metric in ("max_epa", "sum_epa")

        def key(c: Any, metric: str = metric, highest_first: bool = highest_first) -> Any:
            v = c[0](metric)
            return (v is None, -(v or 0) if highest_first else (v or 0), c[1])

        out[metric] = [c[2]() for c in sorted(pool, key=key)[:UPCOMING_LIMIT]]
    return out


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)
