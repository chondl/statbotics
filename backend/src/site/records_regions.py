"""The four event and region boards of a season (R4.1).

- Most unpredictable events: events with ``EVENT_MIN_MATCHES`` completed
  matches, by how often the pre-match pick of the winner was right (a tie is
  a wrong pick), lowest first; equal accuracy, more matches first. The
  ``all`` variant holds season events, ``offseason`` offseason events alone.
- Best team of each region: each US state, Canadian province and other
  country by the EPA of its highest-rated team.
- Strongest countries: countries with ``BEST_N`` teams, by the mean EPA of
  their ``BEST_N`` best teams.
- Districts against regionals: each district, and the teams in none as one
  row (``district`` null), by the median EPA of their teams.

A region board's teams are the season's teams with a season match, at their
home that season; placeholder teams are never counted.
"""

from collections import defaultdict
from statistics import median
from typing import Any, Dict, List, Optional, Tuple

from src.db.models import Event, Match, TeamEvent, TeamYear
from src.site.records import PLACEHOLDERS, is_offseason
from src.types.enums import MatchStatus

EVENT_MIN_MATCHES = 50
BEST_N = 8
TOP_100 = 100
# Countries whose teams are placed by state or province.
STATE_COUNTRIES = ("USA", "Canada")


def _r1(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x, 1)


def unpredictable_events(
    events: Dict[str, Event], team_events: List[TeamEvent], matches: List[Match]
) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Optional[float]]]:
    """(the board's variants, ``accuracy_median`` per variant)."""
    played: Dict[str, List[Match]] = defaultdict(list)
    for m in matches:
        if m.status == MatchStatus.COMPLETED and m.event in events:
            played[m.event].append(m)
    teams: Dict[str, set] = defaultdict(set)
    for te in team_events:
        if te.team not in PLACEHOLDERS:
            teams[te.event].add(te.team)
    variants: Dict[str, List[Tuple[float, Dict[str, Any]]]] = {"all": [], "offseason": []}
    for key, ms in played.items():
        if len(ms) < EVENT_MIN_MATCHES:
            continue
        e = events[key]
        correct = sum(
            1
            for m in ms
            if m.winner is not None
            and m.winner in ("red", "blue")
            and m.epa_winner is not None
            and m.epa_winner == m.winner
        )
        accuracy = correct / len(ms)
        row = {
            "event": key,
            "name": e.name,
            "week": e.week,
            "city": e.city,
            "country": e.country,
            "state": e.state,
            "district": e.district,
            "ca_half": e.ca_half,
            "teams": len(teams[key]),
            "matches": len(ms),
            "correct": correct,
            "accuracy": round(accuracy * 100, 1),
        }
        variants["offseason" if is_offseason(e) else "all"].append((accuracy, row))
    boards: Dict[str, List[Dict[str, Any]]] = {}
    medians: Dict[str, Optional[float]] = {}
    for variant, rows in variants.items():
        rows.sort(key=lambda r: (r[0], -r[1]["matches"], r[1]["event"]))
        boards[variant] = [row for _, row in rows]
        medians[variant] = round(median(a for a, _ in rows) * 100, 1) if rows else None
    return boards, medians


def _played(team_years: Dict[int, TeamYear]) -> List[TeamYear]:
    return [ty for ty in team_years.values() if ty.count > 0 and ty.team not in PLACEHOLDERS]


def _best(tys: List[TeamYear]) -> TeamYear:
    return min(tys, key=lambda ty: (-ty.epa, ty.team))


def _best_n(tys: List[TeamYear]) -> float:
    top = sorted((ty.epa for ty in tys), reverse=True)[:BEST_N]
    return sum(top) / len(top)


def region_of(ty: TeamYear) -> Optional[Tuple[str, str, Optional[str]]]:
    """A played team's region on Best team of each region: its state or
    province in the USA and Canada, else its country. None when the team's
    home that season does not name one (no country, or a US or Canadian
    team with no state): The Blue Alliance left it out (seen: teams 46 in
    2009 and 3420 in 2010 have no country; no US or Canadian team with a
    season match lacks its state, 2002 to 2026). Such a team is in no region
    row, and each build prints it (``RECORDS {year} region: …``)."""
    if ty.country is None:
        return None
    if ty.country in STATE_COUNTRIES:
        return None if ty.state is None else ("state", ty.country, ty.state)
    return ("country", ty.country, None)


def _unplaced(ty: TeamYear, boards: str) -> None:
    print(
        f"RECORDS {ty.year} region: team {ty.team} has no "
        f"{'country' if ty.country is None else 'state'} that season; left out of {boards}"
    )


def best_team_by_region(team_years: Dict[int, TeamYear]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str, Optional[str]], List[TeamYear]] = defaultdict(list)
    for ty in _played(team_years):
        region = region_of(ty)
        if region is None:
            _unplaced(ty, "Best team of each region")
        else:
            groups[region].append(ty)
    rows = []
    for (kind, country, state), tys in groups.items():
        best = _best(tys)
        rows.append(
            {
                "kind": kind,
                "country": country,
                "state": state,
                "team": best.team,
                "name": best.name,
                "epa": _r1(best.epa),
                "teams": len(tys),
                "_epa": best.epa,
            }
        )
    rows.sort(key=lambda r: (-r["_epa"], -r["teams"], r["country"], r["state"] or ""))
    return [{k: v for k, v in r.items() if k != "_epa"} for r in rows]


def strongest_countries(team_years: Dict[int, TeamYear]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[TeamYear]] = defaultdict(list)
    for ty in _played(team_years):
        if ty.country is None:
            _unplaced(ty, "Strongest countries")
        else:
            groups[ty.country].append(ty)
    rows = []
    for country, tys in groups.items():
        if len(tys) < BEST_N:
            continue
        best = _best(tys)
        rows.append(
            (
                _best_n(tys),
                {
                    "country": country,
                    "teams": len(tys),
                    "best8": _r1(_best_n(tys)),
                    "median": _r1(median(ty.epa for ty in tys)),
                    "team": best.team,
                    "name": best.name,
                    "epa": _r1(best.epa),
                },
            )
        )
    rows.sort(key=lambda r: (-r[0], r[1]["country"]))
    return [row for _, row in rows]


def districts_vs_regionals(team_years: Dict[int, TeamYear]) -> List[Dict[str, Any]]:
    played = _played(team_years)
    top = {ty.team for ty in sorted(played, key=lambda ty: (-ty.epa, ty.team))[:TOP_100]}
    groups: Dict[Optional[str], List[TeamYear]] = defaultdict(list)
    for ty in played:
        groups[ty.district].append(ty)
    rows = []
    for district, tys in groups.items():
        best = _best(tys)
        med = median(ty.epa for ty in tys)
        rows.append(
            (
                med,
                {
                    "district": district,
                    "teams": len(tys),
                    "median": _r1(med),
                    "best8": _r1(_best_n(tys)),
                    "team": best.team,
                    "name": best.name,
                    "epa": _r1(best.epa),
                    "top100": sum(1 for ty in tys if ty.team in top),
                },
            )
        )
    rows.sort(key=lambda r: (-r[0], r[1]["district"] or ""))
    return [row for _, row in rows]
