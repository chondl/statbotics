"""The unfiltered Noteworthy file of a season, from in-memory objects
(contract 3.6).

Past and trailing years render ``noteworthy_matches/{year}`` here, from the
pipeline's own objects: DuckDB would read the previous cycle's Parquet. The
rule is ``db_duckdb.main.get_noteworthy_matches`` with no filter: completed
matches of the year at events other than offseason events, top 30 per
board, ties by match time. Scores are ``*_no_foul`` from 2016 (``*_score``
before), the losing score is always ``*_score``, and a missing value sorts
last (DuckDB's ``greatest``/``least`` skip NULLs; ``+`` with a NULL is NULL).
The current year keeps today's DuckDB render.
"""

from typing import Any, Callable, Dict, List, Optional

from src.db.models import Match
from src.site.match import _read_noteworthy_matches
from src.types.enums import EventType, MatchStatus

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


def render_noteworthy(objs: Any) -> Dict[str, List[dict]]:
    """``noteworthy_matches/{year}``'s payload: today's keys, Match.to_dict
    rows."""
    return _read_noteworthy_matches(noteworthy_matches(objs))
