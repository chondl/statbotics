"""Playoffs: names, rounds, alliance chips, alliance list, Win Event.

One owner for the site's playoff rules (community round 1, items 1 and 12):

- the site's match names (`display_name`), `playoff_round` and `bracket`,
  from the year, the event's TBA playoff type, level, set and match. The
  public API's `match_name` keeps `get_match_name` (owner choice 13);
- alliance chips on each playoff match (`red_alliance`, `blue_alliance`);
- `TeamEvent.elim_alliance` / `is_captain` from the stored alliance list;
- Win Event per alliance and the Round 1 predictions, from the EPA model's
  own `predict_match` played through the whole bracket (exact enumeration);
- the event file's `alliances`, `playoff_groups`, `round_1_predictions`.

The stored alliance list (`Event.alliances`) is TBA's, normalized by
`read_tba.parse_alliances`: `[{"name": str | None, "picks": [int],
"backup": {"in": int, "out": int} | None}]` in TBA's order, which is bracket
order. The alliance number is the 1-based list position, never parsed from
the name.

TBA PlayoffType values used here: 10 double elimination of 8 alliances,
11 double elimination of 4, 9 a best-of-three final between 2, 4 round robin
of 6, 3 the 2015 average-score format, 0 / 1 / 2 brackets of 8 / 16 / 4,
6 / 7 finals only, 8 custom, 5 the old double elimination.
"""

import re
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.data import trailing
from src.data.match_order import in_event_order
from src.data.utils import objs_type
from src.db.models import Event, Match, TeamEvent
from src.tba.constants import PLACEHOLDER_TEAMS
from src.types.enums import CompLevel, EventStatus, MatchStatus, MatchWinner

_PLACEHOLDERS = frozenset(PLACEHOLDER_TEAMS)

# (red_score, blue_score, red_win_prob) for red alliance teams against blue
# alliance teams at an event, from the EPA model in its state after the
# replay. See src/data/epa/calc.py.
Predictor = Callable[[Event, List[int], List[int]], Tuple[float, float, float]]

DOUBLE_ELIM_8 = 10
DOUBLE_ELIM_4 = 11
BRACKET_2 = 9
ROUND_ROBIN_6 = 4
AVG_SCORE_8 = 3

# Alliances a complete list holds, by playoff type (Win Event formats only).
BRACKET_SIZE = {DOUBLE_ELIM_8: 8, DOUBLE_ELIM_4: 4, BRACKET_2: 2}

_ALLIANCE_NAME = re.compile(r"^Alliance (\d+)$")

"""
BRACKETS

A set is (set_number, red source, blue source); a source is ("S", seed),
("W", set) or ("L", set). TBA's DOUBLE_ELIM_MAPPING for 8 alliances; the
4-alliance routing is the one observed at 2026micmp and 2026orwv.
"""

Source = Tuple[str, int]
SetSpec = Tuple[int, Source, Source]

_DE8_SETS: List[SetSpec] = [
    (1, ("S", 1), ("S", 8)),
    (2, ("S", 4), ("S", 5)),
    (3, ("S", 2), ("S", 7)),
    (4, ("S", 3), ("S", 6)),
    (5, ("L", 1), ("L", 2)),
    (6, ("L", 3), ("L", 4)),
    (7, ("W", 1), ("W", 2)),
    (8, ("W", 3), ("W", 4)),
    (9, ("L", 7), ("W", 6)),
    (10, ("L", 8), ("W", 5)),
    (11, ("W", 7), ("W", 8)),
    (12, ("W", 10), ("W", 9)),
    (13, ("L", 11), ("W", 12)),
]
_DE4_SETS: List[SetSpec] = [
    (1, ("S", 1), ("S", 4)),
    (2, ("S", 2), ("S", 3)),
    (3, ("W", 1), ("W", 2)),
    (4, ("L", 1), ("L", 2)),
    (5, ("L", 3), ("W", 4)),
]
BRACKETS: Dict[int, Tuple[List[SetSpec], Tuple[Source, Source]]] = {
    DOUBLE_ELIM_8: (_DE8_SETS, (("W", 11), ("W", 13))),
    DOUBLE_ELIM_4: (_DE4_SETS, (("W", 3), ("W", 5))),
    BRACKET_2: ([], (("S", 1), ("S", 2))),
}

# (round, bracket) per set number.
_DE8_ROUNDS: Dict[int, Tuple[str, str]] = {
    1: ("r1", "upper"),
    2: ("r1", "upper"),
    3: ("r1", "upper"),
    4: ("r1", "upper"),
    5: ("r2", "lower"),
    6: ("r2", "lower"),
    7: ("r2", "upper"),
    8: ("r2", "upper"),
    9: ("r3", "lower"),
    10: ("r3", "lower"),
    11: ("r4", "upper"),
    12: ("r4", "lower"),
    13: ("r5", "lower"),
}
_DE4_ROUNDS: Dict[int, Tuple[str, str]] = {
    1: ("r1", "upper"),
    2: ("r1", "upper"),
    3: ("r2", "upper"),
    4: ("r2", "lower"),
    5: ("r3", "lower"),
}

_LOSER_LOWER = "loser moves to the lower bracket"
_LOSER_OUT = "loser is eliminated"
_WINNER_FINALS = "winner goes to the Finals"
_BEST_OF_THREE = "best of three"


def _group(round_: str, bracket: Optional[str], label: str, note: Optional[str]):
    return {"round": round_, "bracket": bracket, "label": label, "note": note}


_FINALS_BO3 = _group("finals", None, "Finals", _BEST_OF_THREE)
_GROUPS: Dict[int, List[Dict[str, Any]]] = {
    DOUBLE_ELIM_8: [
        _group("r1", "upper", "Round 1 · Upper bracket", _LOSER_LOWER),
        _group("r2", "lower", "Round 2 · Lower bracket", _LOSER_OUT),
        _group("r2", "upper", "Round 2 · Upper bracket", _LOSER_LOWER),
        _group("r3", "lower", "Round 3 · Lower bracket", _LOSER_OUT),
        _group("r4", "upper", "Round 4 · Upper bracket final", _WINNER_FINALS),
        _group("r4", "lower", "Round 4 · Lower bracket", _LOSER_OUT),
        _group("r5", "lower", "Round 5 · Lower bracket final", _WINNER_FINALS),
        _FINALS_BO3,
    ],
    DOUBLE_ELIM_4: [
        _group("r1", "upper", "Round 1 · Upper bracket", _LOSER_LOWER),
        _group("r2", "upper", "Round 2 · Upper bracket final", _WINNER_FINALS),
        _group("r2", "lower", "Round 2 · Lower bracket", _LOSER_OUT),
        _group("r3", "lower", "Round 3 · Lower bracket final", _WINNER_FINALS),
        _FINALS_BO3,
    ],
    BRACKET_2: [_FINALS_BO3],
    ROUND_ROBIN_6: [
        _group("round_robin", None, "Round Robin", None),
        _group("finals", None, "Finals", None),
    ],
    AVG_SCORE_8: [
        _group("quarters", None, "Quarterfinals", None),
        _group("semis", None, "Semifinals", None),
        _group("finals", None, "Finals", None),
    ],
}
_BRACKET_GROUPS = {
    "eighths": _group("eighths", None, "Eighthfinals", None),
    "quarters": _group("quarters", None, "Quarterfinals", None),
    "semis": _group("semis", None, "Semifinals", None),
    "finals": _group("finals", None, "Finals", None),
}
# Bracket formats: 1 has 16 alliances, 0 has 8, 2 has 4; finals-only 6 and 7.
_BRACKET_ROUNDS: Dict[int, List[str]] = {
    1: ["eighths", "quarters", "semis", "finals"],
    0: ["quarters", "semis", "finals"],
    2: ["semis", "finals"],
    6: ["finals"],
    7: ["finals"],
}
_LEVEL_ROUND = {
    CompLevel.EIGHTH: "eighths",
    CompLevel.QUARTER: "quarters",
    CompLevel.SEMI: "semis",
    CompLevel.FINAL: "finals",
}
_LEVEL_WORD = {
    CompLevel.EIGHTH: "Eighths",
    CompLevel.QUARTER: "Quarters",
    CompLevel.SEMI: "Semis",
}

"""
NAMES, ROUNDS, GROUPS
"""


def is_2015_playoff(year: int, event_key: str) -> bool:
    """TBA's EventHelper.is_2015_playoff: the average-score playoffs."""
    return year == 2015 and event_key[4:] not in ("cc", "cacc", "mttd")


def display_name(
    year: int,
    playoff_type: Optional[int],
    event_key: str,
    comp_level: str,
    set_number: int,
    match_number: int,
) -> str:
    """The site's match name: TBA's verbose names (the ones announced in the
    venue), with "(Overtime)" on finals 4 to 6 of a double elimination and
    "Round Robin Match N" for round-robin playoffs."""
    level = CompLevel(comp_level)
    if level == CompLevel.QUAL:
        return f"Quals {match_number}"
    if level == CompLevel.FINAL:
        name = f"Finals {match_number}"
        if playoff_type in (DOUBLE_ELIM_8, DOUBLE_ELIM_4) and match_number >= 4:
            name += " (Overtime)"
        return name
    if playoff_type in (DOUBLE_ELIM_8, DOUBLE_ELIM_4):
        name = f"Playoff Match {set_number}"
        if match_number > 1:
            name += f" (Play {match_number})"
        return name
    if playoff_type == ROUND_ROBIN_6 and level == CompLevel.SEMI:
        return f"Round Robin Match {match_number}"
    if is_2015_playoff(year, event_key) and level in _LEVEL_WORD:
        return f"{_LEVEL_WORD[level]} {match_number}"
    word = _LEVEL_WORD.get(level, str(comp_level))
    return f"{word} {set_number} Match {match_number}"


def playoff_round(
    playoff_type: Optional[int], comp_level: str, set_number: int
) -> Tuple[Optional[str], Optional[str]]:
    """(playoff_round, bracket) for a match; (None, None) for quals."""
    level = CompLevel(comp_level)
    if level == CompLevel.QUAL or level == CompLevel.INVALID:
        return None, None
    if level == CompLevel.FINAL:
        return "finals", None
    if playoff_type == DOUBLE_ELIM_8 and set_number in _DE8_ROUNDS:
        return _DE8_ROUNDS[set_number]
    if playoff_type == DOUBLE_ELIM_4 and set_number in _DE4_ROUNDS:
        return _DE4_ROUNDS[set_number]
    if playoff_type == ROUND_ROBIN_6 and level == CompLevel.SEMI:
        return "round_robin", None
    return _LEVEL_ROUND.get(level), None


def playoff_groups(playoff_type: Optional[int]) -> Optional[List[Dict[str, Any]]]:
    """Every group of the format in play order; None when TBA gives no type."""
    if playoff_type is None:
        return None
    if playoff_type in _GROUPS:
        return [dict(g) for g in _GROUPS[playoff_type]]
    rounds = _BRACKET_ROUNDS.get(playoff_type, ["eighths", "quarters", "semis", "finals"])
    return [dict(_BRACKET_GROUPS[r]) for r in rounds]


"""
ALLIANCES
"""


def is_division(alliances: Optional[List[Dict[str, Any]]]) -> bool:
    """True when any alliance name is not "Alliance N" (division alliances)."""
    return any(
        a.get("name") is not None and not _ALLIANCE_NAME.match(a["name"])
        for a in alliances or []
    )


def alliance_name(alliance: Dict[str, Any], number: int) -> str:
    return alliance.get("name") or f"Alliance {number}"


def chips(alliances: Optional[List[Dict[str, Any]]]) -> List[str]:
    """Chip text per alliance, in list order: "A{number}" for numbered (or
    unnamed) alliances; a division's first three letters, upper-cased,
    lengthened letter by letter until unique within the event."""
    alliances = alliances or []
    out: List[str] = []
    letters: Dict[int, str] = {}
    for i, a in enumerate(alliances):
        name = a.get("name")
        if name is None or _ALLIANCE_NAME.match(name):
            out.append(f"A{i + 1}")
        else:
            letters[i] = re.sub(r"[^A-Za-z0-9]", "", name).upper() or f"A{i + 1}"
            out.append("")
    length = {i: 3 for i in letters}
    while True:
        for i, word in letters.items():
            out[i] = word[: length[i]]
        seen: Dict[str, List[int]] = defaultdict(list)
        for i, chip in enumerate(out):
            seen[chip].append(i)
        grow = [
            i
            for idxs in seen.values()
            if len(idxs) > 1
            for i in idxs
            if i in letters and length[i] < len(letters[i])
        ]
        if not grow:
            return out
        for i in grow:
            length[i] += 1


def is_complete(
    alliances: Optional[List[Dict[str, Any]]], playoff_type: Optional[int]
) -> bool:
    """As many alliances as the bracket, each with at least three teams.
    Whether TBA marks a list complete is not known, so it is counted."""
    size = BRACKET_SIZE.get(playoff_type or -1)
    if size is None or alliances is None or len(alliances) != size:
        return False
    return all(len(a.get("picks") or []) >= 3 for a in alliances)


def team_to_alliance(alliances: Optional[List[Dict[str, Any]]]) -> Dict[int, int]:
    """Team -> alliance number, over picks and the backup robot called in."""
    out: Dict[int, int] = {}
    for i, a in enumerate(alliances or []):
        teams = list(a.get("picks") or [])
        backup = a.get("backup")
        if backup and backup.get("in") is not None:
            teams.append(backup["in"])
        for t in teams:
            out.setdefault(t, i + 1)
    return out


def side_alliance(teams: List[int], t2a: Dict[int, int]) -> Optional[int]:
    """A side's alliance, by its first robot found among picks and backup
    (TBA's findAllianceNumber does the same)."""
    for t in teams:
        if t in t2a:
            return t2a[t]
    return None


def _winner_number(match: Match, red: Optional[int], blue: Optional[int]):
    if match.status != MatchStatus.COMPLETED:
        return None
    winner = match.winner or match.get_winner()
    if winner == MatchWinner.RED:
        return red
    if winner == MatchWinner.BLUE:
        return blue
    return None


def alliance_records(
    alliances: Optional[List[Dict[str, Any]]], matches: List[Match]
) -> List[Optional[Dict[str, int]]]:
    """Playoff record per alliance; None before its first played playoff
    match."""
    alliances = alliances or []
    t2a = team_to_alliance(alliances)
    records: List[Optional[Dict[str, int]]] = [None] * len(alliances)
    for m in matches:
        if not m.elim or m.status != MatchStatus.COMPLETED:
            continue
        winner = m.winner or m.get_winner()
        if winner is None:
            continue
        for side, teams in (("red", m.get_red()), ("blue", m.get_blue())):
            num = side_alliance(teams, t2a)
            if num is None:
                continue
            rec = records[num - 1] or {"wins": 0, "losses": 0, "ties": 0}
            if winner == MatchWinner.TIE:
                rec["ties"] += 1
            elif winner == side:
                rec["wins"] += 1
            else:
                rec["losses"] += 1
            records[num - 1] = rec
    return records


"""
WIN EVENT
"""


def _series(p: float, wins_a: int, wins_b: int, need: int = 2) -> float:
    """Chance that A takes a best-of-three from wins (wins_a, wins_b)."""
    if wins_a >= need:
        return 1.0
    if wins_b >= need:
        return 0.0
    return p * _series(p, wins_a + 1, wins_b, need) + (1 - p) * _series(
        p, wins_a, wins_b + 1, need
    )


def win_event_chances(
    playoff_type: int,
    p_win: Callable[[int, int], float],
    set_results: Optional[Dict[int, int]] = None,
    finals_wins: Optional[Dict[int, int]] = None,
) -> Dict[int, float]:
    """Each alliance's chance to win the event: every outcome of the bracket
    enumerated exactly, played sets fixed to their winners.

    p_win(a, b) is the chance alliance a (red) beats alliance b (blue) in one
    match. set_results maps a played set to its winning alliance;
    finals_wins counts finals matches won so far per alliance. The finals are
    best of three; overtime finals and EPA moving during the playoffs are
    ignored."""
    sets, (fin_a, fin_b) = BRACKETS[playoff_type]
    set_results = set_results or {}
    finals_wins = finals_wins or {}
    chances: Dict[int, float] = defaultdict(float)
    cache: Dict[Tuple[int, int], float] = {}

    def p(a: int, b: int) -> float:
        if (a, b) not in cache:
            cache[(a, b)] = p_win(a, b)
        return cache[(a, b)]

    def resolve(src: Source, won: Dict[int, int], lost: Dict[int, int]) -> int:
        kind, n = src
        if kind == "S":
            return n
        return won[n] if kind == "W" else lost[n]

    def walk(i: int, won: Dict[int, int], lost: Dict[int, int], prob: float):
        if prob == 0:
            return
        if i == len(sets):
            a, b = resolve(fin_a, won, lost), resolve(fin_b, won, lost)
            pa = _series(p(a, b), finals_wins.get(a, 0), finals_wins.get(b, 0))
            chances[a] += prob * pa
            chances[b] += prob * (1 - pa)
            return
        set_number, src_a, src_b = sets[i]
        a, b = resolve(src_a, won, lost), resolve(src_b, won, lost)
        known = set_results.get(set_number)
        if known in (a, b):
            outcomes = [(known, b if known == a else a, 1.0)]
        else:
            pa = p(a, b)
            outcomes = [(a, b, pa), (b, a, 1 - pa)]
        for winner, loser, q in outcomes:
            won[set_number], lost[set_number] = winner, loser
            walk(i + 1, won, lost, prob * q)
        won.pop(set_number, None)
        lost.pop(set_number, None)

    walk(0, {}, {}, 1.0)
    return dict(chances)


def played_results(
    matches: List[Match], t2a: Dict[int, int]
) -> Tuple[Dict[int, int], Dict[int, int]]:
    """(set winner per played double-elimination set, finals wins per
    alliance). A replayed set ("Play 2") takes its last decided match."""
    set_results: Dict[int, int] = {}
    finals_wins: Dict[int, int] = defaultdict(int)
    for m in sorted(matches, key=lambda m: (m.set_number, m.match_number)):
        if not m.elim:
            continue
        red = side_alliance(m.get_red(), t2a)
        blue = side_alliance(m.get_blue(), t2a)
        winner = _winner_number(m, red, blue)
        if winner is None:
            continue
        if m.comp_level == CompLevel.FINAL:
            finals_wins[winner] += 1
        else:
            set_results[m.set_number] = winner
    return set_results, dict(finals_wins)


def finals_decided(matches: List[Match], t2a: Dict[int, int]) -> bool:
    _, finals_wins = played_results(matches, t2a)
    return any(w >= 2 for w in finals_wins.values())


def fielded_teams(
    alliance: Dict[str, Any],
    number: int,
    event: Event,
    matches: List[Match],
    t2a: Dict[int, int],
) -> List[int]:
    """The three robots an alliance is predicted to field: those of its
    latest played playoff match in the season's order, else captain, pick 1
    and pick 2 (the backup robot in place of the one it replaced)."""
    for m in reversed(in_event_order(matches, event)):  # latest played first
        if not m.elim or m.status != MatchStatus.COMPLETED:
            continue
        for teams in (m.get_red(), m.get_blue()):
            if side_alliance(teams, t2a) == number:
                return teams[:3]
    picks = list(alliance.get("picks") or [])
    backup = alliance.get("backup")
    if backup and backup.get("out") in picks:
        picks[picks.index(backup["out"])] = backup["in"]
    return picks[:3]


ROUND_1_PAIRS: Dict[int, List[Tuple[int, int, int]]] = {
    playoff_type: [
        (s, a[1], b[1]) for s, a, b in sets if a[0] == "S" and b[0] == "S"
    ]
    or [(1, fin[0][1], fin[1][1])]
    for playoff_type, (sets, fin) in BRACKETS.items()
}


def event_predictions(
    event: Event,
    matches: List[Match],
    predictor: Predictor,
    live: bool,
) -> Tuple[Optional[List[float]], Optional[List[Dict[str, Any]]]]:
    """(win_event per alliance, Round 1 predictions), or (None, None) unless
    the list is complete, the year is live, the playoffs are unfinished and
    the format is one of 10, 11, 9."""
    alliances = event.alliances
    playoff_type = event.playoff_type
    if (
        not live
        or playoff_type not in BRACKETS
        or not is_complete(alliances, playoff_type)
        or event.status == EventStatus.COMPLETED
    ):
        return None, None
    assert alliances is not None and playoff_type is not None
    t2a = team_to_alliance(alliances)
    if finals_decided(matches, t2a):
        return None, None

    teams = {
        i + 1: fielded_teams(a, i + 1, event, matches, t2a) for i, a in enumerate(alliances)
    }
    preds: Dict[Tuple[int, int], Tuple[float, float, float]] = {}

    def predict(a: int, b: int) -> Tuple[float, float, float]:
        if (a, b) not in preds:
            preds[(a, b)] = predictor(event, teams[a], teams[b])
        return preds[(a, b)]

    set_results, finals_wins = played_results(matches, t2a)
    chances = win_event_chances(
        playoff_type, lambda a, b: predict(a, b)[2], set_results, finals_wins
    )
    win_event = [round(chances.get(i + 1, 0.0), 4) for i in range(len(alliances))]

    round_1: List[Dict[str, Any]] = []
    for set_number, red, blue in ROUND_1_PAIRS[playoff_type]:
        red_score, blue_score, red_win_prob = predict(red, blue)
        round_1.append(
            {
                "set_number": set_number,
                "red": red,
                "blue": blue,
                "red_score": round(red_score, 1),
                "blue_score": round(blue_score, 1),
                "red_win_prob": round(red_win_prob, 4),
            }
        )
    return win_event, round_1


"""
PIPELINE STEP AND EVENT FILE
"""


def apply_to_matches(event: Event, matches: List[Match]) -> None:
    """Names, rounds and chips on every match of one event."""
    chip_list = chips(event.alliances)
    t2a = team_to_alliance(event.alliances)
    for m in matches:
        m.display_name = display_name(
            m.year,
            event.playoff_type,
            event.key,
            m.comp_level,
            m.set_number,
            m.match_number,
        )
        m.playoff_round, m.bracket = playoff_round(
            event.playoff_type, m.comp_level, m.set_number
        )
        m.red_alliance, m.blue_alliance = None, None
        if m.elim:
            red = side_alliance(m.get_red(), t2a)
            blue = side_alliance(m.get_blue(), t2a)
            m.red_alliance = None if red is None else chip_list[red - 1]
            m.blue_alliance = None if blue is None else chip_list[blue - 1]


def apply_to_team_events(
    event: Event, team_events: List[TeamEvent], matches: List[Match]
) -> None:
    """TeamEvent.elim_alliance (the alliance's name, or "Alliance N") and
    is_captain, from the stored list. A robot the list does not name that
    played a playoff match in another's place (TBA's lists at off-season
    events often name no backup: 10695 at 2026isios, 4186 and 10339 at
    2026sunshow) is on the alliance of the side it played on, found by the
    side's listed robots, not a captain. A placeholder robot (9970-9999) plays
    for whichever alliance lacks a robot, so it is on none. Teams on no
    alliance get None."""
    if event.alliances is None:
        return
    by_team: Dict[int, Tuple[str, bool]] = {}
    names = [alliance_name(a, i + 1) for i, a in enumerate(event.alliances)]
    for i, a in enumerate(event.alliances):
        for j, t in enumerate(a.get("picks") or []):
            by_team.setdefault(t, (names[i], j == 0))
        backup = a.get("backup")
        if backup and backup.get("in") is not None:
            by_team.setdefault(backup["in"], (names[i], False))
    t2a = team_to_alliance(event.alliances)
    for m in in_event_order(matches, event):
        if not m.elim or m.status != MatchStatus.COMPLETED:
            continue
        for side in (m.get_red(), m.get_blue()):
            number = side_alliance(side, t2a)
            if number is None:
                continue
            for t in side:
                if t not in _PLACEHOLDERS:
                    by_team.setdefault(t, (names[number - 1], False))
    for te in team_events:
        te.elim_alliance, te.is_captain = by_team.get(te.team, (None, None))


def process_year(objs: objs_type, predictor: Optional[Predictor]) -> objs_type:
    """Run after the EPA replay, every cycle, over every event."""
    events = objs[2]
    matches_by_event: Dict[str, List[Match]] = defaultdict(list)
    for m in objs[4].values():
        matches_by_event[m.event].append(m)
    tes_by_event: Dict[str, List[TeamEvent]] = defaultdict(list)
    for te in objs[3].values():
        tes_by_event[te.event].append(te)

    live = trailing.is_live_year(objs[0].year)
    for event in events.values():
        matches = matches_by_event[event.key]
        apply_to_matches(event, matches)
        apply_to_team_events(event, tes_by_event[event.key], matches)
        event.win_event, event.round_1_predictions = None, None
        if predictor is not None:
            event.win_event, event.round_1_predictions = event_predictions(
                event, matches, predictor, live
            )
    return objs


def event_file_additions(event: Event, matches: List[Match]) -> Dict[str, Any]:
    """The event file's `alliances`, `playoff_groups`, `round_1_predictions`
    (interface contract 1.3)."""
    alliances_out: Optional[Dict[str, Any]] = None
    if event.alliances is not None:
        chip_list = chips(event.alliances)
        records = alliance_records(event.alliances, matches)
        win_event = event.win_event
        complete = is_complete(event.alliances, event.playoff_type)
        entries = []
        for i, a in enumerate(event.alliances):
            entries.append(
                {
                    "number": i + 1,
                    "name": a.get("name"),
                    "chip": chip_list[i],
                    "teams": list(a.get("picks") or []),
                    "backup": a.get("backup"),
                    "win_event": (
                        win_event[i]
                        if complete and win_event and i < len(win_event)
                        else None
                    ),
                    "record": records[i],
                }
            )
        alliances_out = {
            "complete": complete,
            "division": is_division(event.alliances),
            "list": entries,
        }
    return {
        "alliances": alliances_out,
        "playoff_groups": playoff_groups(event.playoff_type),
        "round_1_predictions": event.round_1_predictions if event.win_event else None,
    }
