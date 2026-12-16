"""Location tables: California halves (NorCal / SoCal) and event coordinates.

The tables are code: backend/scripts/make_location_tables.py writes one per
season (src/data/locations/{year}.json) from FIRST's team and event search,
at season preparation and through the weekly workflow
(.github/workflows/location-tables.yml). The running mirror only reads them;
it fetches no address and computes no half. There is no half before 2026,
the first season California was a FIRST district (choice 7): the tables of
2012 to 2025 hold event coordinates alone, for a past season's Events page
(``event_places/{year}``, src/site/events_order_publish.py). There is no
table before 2012.
"""

import json
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple

import src.constants as constants
from src.data.invariants import InvariantResult
from src.data.utils import objs_type
from src.db.models import Team
from src.types.enums import EventStatus

TABLES_DIR = Path(__file__).resolve().parent / "locations"

FIRST_HALF_YEAR = 2026
# The first season with event coordinates (FIRST's event search places
# events from 2012); the tables of 2012 to 2025 list events alone.
FIRST_PLACES_YEAR = 2012

# Home page candidates (contract 3.5): start_date <= today + 5 days and
# end_date >= today - 1 day.
LISTED_AHEAD_DAYS = 5
LISTED_BEHIND_DAYS = 1

MAX_EXAMPLES = 5


class Locations(NamedTuple):
    year: int
    teams: Dict[str, str]
    events: Dict[str, Dict[str, Any]]


@lru_cache(maxsize=None)
def load_locations(year: int) -> Optional[Locations]:
    """The season's table, or None when there is none (every year before
    2012, 2021, and a season whose table has not been made). A table of a
    season before 2026 holds event coordinates alone: no team, no half."""
    path = TABLES_DIR / f"{year}.json"
    if year < FIRST_PLACES_YEAR or not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    return Locations(year=raw["year"], teams=raw["teams"], events=raw["events"])


def team_half(loc: Optional[Locations], team: int) -> Optional[str]:
    if loc is None:
        return None
    return loc.teams.get(str(team))


def event_place(
    loc: Optional[Locations], key: str
) -> Optional[Tuple[float, float, Optional[str]]]:
    """(lat, lng, ca_half) of an event, or None when the table lacks it or
    has no coordinates for it."""
    if loc is None:
        return None
    entry = loc.events.get(key)
    if entry is None or entry.get("lat") is None or entry.get("lng") is None:
        return None
    return (entry["lat"], entry["lng"], entry.get("ca_half"))


def _event_half(loc: Optional[Locations], key: str) -> Optional[str]:
    if loc is None:
        return None
    entry = loc.events.get(key)
    return None if entry is None else entry.get("ca_half")


def latest_team_half(team: int, curr_year: Optional[int] = None) -> Optional[str]:
    """A team's half on its Team row: from the newest table that lists it.
    The current season is read at call time (default: constants.CURR_YEAR)."""
    if curr_year is None:
        curr_year = constants.CURR_YEAR
    for year in range(curr_year, FIRST_HALF_YEAR - 1, -1):
        loc = load_locations(year)
        if loc is not None and str(team) in loc.teams:
            return loc.teams[str(team)]
    return None


def apply_locations(
    objs: objs_type, year: int, teams: Optional[Iterable[Team]] = None
) -> None:
    """Set ca_half on the year's TeamYear and Event objects (and on the Team
    rows when given). A team-year has a half only in the California district;
    an event only when the table gives one (California district events).
    Every value is written, None where no half applies. A season before
    2026 has no half, so its table (event coordinates alone, read only for
    ``event_places/{year}``) is not read here: a malformed one fails that
    file alone, recorded ``render-failed``, never the season's recompute."""
    loc = load_locations(year) if year >= FIRST_HALF_YEAR else None
    for ty in objs[1].values():
        ty.ca_half = team_half(loc, ty.team) if ty.district == "ca" else None
    for event in objs[2].values():
        event.ca_half = _event_half(loc, event.key)
    for team in teams or []:
        team.ca_half = latest_team_half(team.team)


def _result(name: str, keys: List[str]) -> List[InvariantResult]:
    if not keys:
        return []
    keys = sorted(keys)
    return [InvariantResult(name=name, count=len(keys), examples=keys[:MAX_EXAMPLES])]


def location_invariants(
    objs: objs_type, year: int, today: Optional[date] = None
) -> List[InvariantResult]:
    """ca_team_without_half: a California district team-year with no half.
    listed_event_without_coordinates: an event that could be on the home page
    (not completed, within the candidate window) with no coordinates.
    Only failing checks are returned; none before 2026."""
    if year < FIRST_HALF_YEAR:
        return []
    loc = load_locations(year)
    unplaced = [
        str(ty.team)
        for ty in objs[1].values()
        if ty.district == "ca" and ty.ca_half is None
    ]

    today = today or datetime.now(timezone.utc).date()
    ahead = (today + timedelta(days=LISTED_AHEAD_DAYS)).isoformat()
    behind = (today - timedelta(days=LISTED_BEHIND_DAYS)).isoformat()
    no_place = [
        e.key
        for e in objs[2].values()
        if e.status != EventStatus.COMPLETED
        and e.start_date <= ahead
        and e.end_date >= behind
        and event_place(loc, e.key) is None
    ]
    return _result("ca_team_without_half", unplaced) + _result(
        "listed_event_without_coordinates", no_place
    )
