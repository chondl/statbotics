"""The nine match boards of the Records page: their one definition (R4.1).

Every place that ranks matches for a record uses ``match_boards``: the record
files (``records/{year}/matches`` and the holders file, src/site/records_files.py),
the Noteworthy file (``noteworthy_matches/{year}``, src/site/noteworthy.py) and
the server's filtered answer (src/site/match.py). The rules are those of the
Records design note, as corrected by the details' section 4:

- A board's pool is the season's completed matches of the events in scope
  (``Scope``). Offseason events are in scope only when the week is the
  Offseason week, and then alone (R4.0).
- Scores are each side's score without fouls from 2016, the full score before
  (``score_fields``); the losing score is always the full score. On the six
  score boards a missing value sorts last; on every board ties go to the
  earlier match in the season's order (``src/data/match_order.py``), not by
  ``Match.time``.
- Biggest upsets, Biggest blowouts and Closest playoff finishes leave out a
  match with a disqualified team or a placeholder team (``PLACEHOLDER_TEAMS``)
  and a match with no winner. Closest playoff finishes holds playoff matches
  only, whatever the scope's comp level.

``match_record_row`` turns a ranked match into the file's MatchRow.
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.data.match_order import placement
from src.db.models import Event, Match
from src.site.home import match_row
from src.tba import breakdown as tba_breakdown
from src.tba.constants import PLACEHOLDER_TEAMS
from src.types.enums import EventType, MatchStatus

TOP = 30
# Offseason events are ingested at week 9; the site's week filter labels it
# "Offseason".
OFFSEASON_WEEK = 9
CA_HALVES = ("norcal", "socal")
PLACEHOLDERS = frozenset(PLACEHOLDER_TEAMS)

SCORE_BOARDS = ("high_score", "combined_score", "losing_score")
PART_BOARDS = ("high_auto_score", "high_teleop_score", "high_endgame_score")
NEW_BOARDS = ("upsets", "blowouts", "closest_playoff")
# The six boards of the Noteworthy file and of the server's answer as built.
NOTEWORTHY_BOARDS = SCORE_BOARDS + PART_BOARDS
MATCH_BOARDS = SCORE_BOARDS + PART_BOARDS + NEW_BOARDS
_PART = {"high_auto_score": "auto", "high_teleop_score": "teleop", "high_endgame_score": "endgame"}


def has_breakdown(year: int) -> bool:
    """The season's game has a score breakdown: from 2016, once its
    ``clean_breakdown_{year}`` exists (a placeholder season, such as 2027
    before kickoff, has none)."""
    return year >= 2016 and f"clean_breakdown_{year}" in vars(tba_breakdown)


def is_offseason(event: Event) -> bool:
    return event.type == EventType.OFFSEASON


@dataclass(frozen=True)
class Scope:
    """The filters of a match or event board. ``week`` 1-8 is a season week,
    ``OFFSEASON_WEEK`` the offseason events alone, None every season week.
    ``district`` takes the District filter's values: a district code,
    ``regionals`` (no district) or a California half."""

    week: Optional[int] = None
    country: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    elim: Optional[bool] = None


DEFAULT_SCOPE = Scope()


def event_in_scope(event: Event, scope: Scope) -> bool:
    if scope.week == OFFSEASON_WEEK:
        if not is_offseason(event):
            return False
    elif is_offseason(event) or (scope.week is not None and event.week != scope.week):
        return False
    if scope.country is not None and event.country != scope.country:
        return False
    if scope.state is not None and event.state != scope.state:
        return False
    if scope.district == "regionals":
        return event.district is None
    if scope.district in CA_HALVES:
        return event.district == "ca" and event.ca_half == scope.district
    return scope.district is None or event.district == scope.district


def score_fields(year: int) -> Tuple[str, str]:
    return ("red_score", "blue_score") if year < 2016 else ("red_no_foul", "blue_no_foul")


def _greatest(a: Optional[float], b: Optional[float]) -> Optional[float]:
    present = [v for v in (a, b) if v is not None]
    return max(present) if present else None


def _least(a: Optional[float], b: Optional[float]) -> Optional[float]:
    present = [v for v in (a, b) if v is not None]
    return min(present) if present else None


def _side_of(red: Optional[float], blue: Optional[float], higher: bool) -> Optional[str]:
    """The side whose number is higher (or lower); None when equal or both
    missing; the present one when only one is."""
    if red is None and blue is None:
        return None
    if red is None:
        return "blue"
    if blue is None:
        return "red"
    if red == blue:
        return None
    return ("red" if red > blue else "blue") if higher else ("red" if red < blue else "blue")


# A board's value on a match: (value, value_side, red_value, blue_value).
Value = Tuple[Optional[float], Optional[str], Optional[float], Optional[float]]


def _sides(m: Match, red: str, blue: str) -> Tuple[Optional[float], Optional[float]]:
    """Each side's ``red``/``blue`` field. A side whose full score is 0
    scored 0 in every part, without fouls included: from 2016 the pipeline
    stores no breakdown for it (``clean_breakdown`` skips a score of 0), so
    its 0 is taken from the full score. A side that scored and has no
    breakdown stays unknown (None)."""

    def side(field: str, score: Optional[int]) -> Optional[float]:
        value = getattr(m, field)
        return 0 if value is None and score == 0 else value

    return side(red, m.red_score), side(blue, m.blue_score)


def board_value(board: str, m: Match, year: int) -> Value:
    if board == "high_score":
        r, b = _sides(m, *score_fields(year))
        return _greatest(r, b), _side_of(r, b, True), r, b
    if board == "combined_score":
        r, b = _sides(m, *score_fields(year))
        return (None if r is None or b is None else r + b), None, r, b
    if board == "losing_score":
        r, b = m.red_score, m.blue_score
        return _least(r, b), _side_of(r, b, False), r, b
    if board in _PART:
        part = _PART[board]
        r, b = _sides(m, f"red_{part}", f"blue_{part}")
        return _greatest(r, b), _side_of(r, b, True), r, b
    winner = _winner(m)
    if board == "upsets":
        return round(_winner_chance(m) * 100, 1), winner, None, None
    if board in ("blowouts", "closest_playoff"):
        return _margin(m), winner, None, None
    raise KeyError(board)


def _winner(m: Match) -> Optional[str]:
    w = m.winner
    return w.value if w is not None and w in ("red", "blue") else None


def _winner_chance(m: Match) -> float:
    p = m.epa_win_prob
    return p if _winner(m) == "red" else 1 - p


def _margin(m: Match) -> float:
    return abs(m.red_score - m.blue_score)


def _clean_result(m: Match) -> bool:
    """A match the three result boards may rank: won by one side, with full
    scores, no disqualified team and no placeholder team."""
    if _winner(m) is None or m.red_score is None or m.blue_score is None:
        return False
    if m.get_red_dqs() or m.get_blue_dqs():
        return False
    return not (set(m.get_red()) | set(m.get_blue())) & PLACEHOLDERS


def _top(pool: List[Match], key: Callable[[Match], Any]) -> List[Match]:
    return sorted(pool, key=key)[:TOP]


def match_boards(
    matches: List[Match], events: Dict[str, Event], year: int, scope: Scope
) -> Dict[str, List[Match]]:
    """Each board's ranked matches, at most ``TOP``. The part boards are
    present from 2016 (as the Noteworthy file and the server's answer have
    them); a record file offers them only when ``has_breakdown``."""
    in_scope = {k for k, e in events.items() if event_in_scope(e, scope)}
    # "The earlier match" is the season's order (src/data/match_order.py),
    # never Match.time, computed over every completed match of the season
    # whatever the scope, so the record files and the server's filtered
    # answer, which reads completed matches only, break ties alike.
    played = [m for m in matches if m.status == MatchStatus.COMPLETED]
    order, _ = placement(year, events, played)
    completed = [m for m in played if m.event in in_scope]
    pool = [m for m in completed if scope.elim is None or m.elim == scope.elim]

    def ranked_by_value(board: str) -> List[Match]:
        def key(m: Match) -> Any:
            v = board_value(board, m, year)[0]
            return (v is None, -(v or 0), order[m.key])

        return _top(pool, key)

    out: Dict[str, List[Match]] = {b: ranked_by_value(b) for b in SCORE_BOARDS}
    if year >= 2016:
        out.update({b: ranked_by_value(b) for b in PART_BOARDS})
    clean = [m for m in pool if _clean_result(m)]
    out["upsets"] = _top(
        [m for m in clean if m.epa_win_prob is not None],
        lambda m: (_winner_chance(m), order[m.key]),
    )
    out["blowouts"] = _top(clean, lambda m: (-_margin(m), order[m.key]))
    playoffs = [m for m in completed if m.elim and _clean_result(m)]
    out["closest_playoff"] = _top(
        playoffs, lambda m: (_margin(m), -(m.red_score + m.blue_score), order[m.key])
    )
    return out


def match_record_row(board: str, m: Match, event: Event, year: int) -> Dict[str, Any]:
    """A MatchRow: MatchRowData plus the event, the week (9 offseason), the
    comp level, the video and the board's value."""
    value, side, red_value, blue_value = board_value(board, m, year)
    return {
        **match_row(m),
        "event": m.event,
        "event_name": event.name,
        "week": event.week,
        "elim": m.elim,
        "video": m.video,
        "value": value,
        "value_side": side,
        "red_value": red_value,
        "blue_value": blue_value,
    }


# Every Match field ``match_boards`` reads: the server's filtered answer
# ranks matches read with these alone (a test holds the two to the same
# ranking), then reads the ranked matches whole.
RULE_FIELDS = (
    "key", "event", "status", "elim", "time", "comp_level", "set_number", "match_number",
    "winner", "epa_win_prob",
    "red_score", "blue_score", "red_no_foul", "blue_no_foul",
    "red_auto", "blue_auto", "red_teleop", "blue_teleop", "red_endgame", "blue_endgame",
    "red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3", "red_dq", "blue_dq",
)


def filtered_answer(
    year: int,
    scope: Scope,
    matches: List[Match],
    events: Dict[str, Event],
    whole: Callable[[List[str]], List[Match]],
) -> Dict[str, Any]:
    """The server's filtered answer (R4.4): the six Noteworthy keys and
    the three new boards as ``Match.to_dict`` rows, and ``records``, the
    nine boards as the record files' MatchRows. ``matches`` may hold only
    ``RULE_FIELDS``; ``whole`` reads the ranked matches whole by key."""
    boards = match_boards(matches, events, year, scope)
    by_key = {m.key: m for m in whole(sorted({m.key for ms in boards.values() for m in ms}))}
    full = {b: [by_key[m.key] for m in ms] for b, ms in boards.items()}
    out: Dict[str, Any] = {b: [m.to_dict() for m in ms] for b, ms in full.items()}
    out["records"] = record_boards(full, events, year)
    return out


def record_boards(
    boards: Dict[str, List[Match]], events: Dict[str, Event], year: int
) -> Dict[str, List[Dict[str, Any]]]:
    """``match_boards``' lists as the record files' ``boards``: MatchRows, the
    part boards only when the season has a breakdown."""
    offered = MATCH_BOARDS if has_breakdown(year) else SCORE_BOARDS + NEW_BOARDS
    return {
        b: [match_record_row(b, m, events[m.event], year) for m in boards[b]] for b in offered
    }
