"""The builders of the `events/all`, `events/{year}` and `event/{key}` prepared files
(src/google/storage.py).

No route serves these shapes: pages read the prepared files (F3.1).
"""

from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Tuple

from src import settings
from src.data import trailing
from src.data.playoffs import event_file_additions
from src.db.models import Event, Match, TeamEvent, Year
from src.site.freshness import season_windows
from src.site.season_figures import event_file_left_out
from src.types.enums import EventStatus


def _read_all_events(events: List[Event]) -> List[Dict[str, Any]]:
    return [{"key": x.key, "name": x.name} for x in events]


PlaceLookup = Callable[[str], Optional[Tuple[float, float, Optional[str]]]]


def coordinates(place: PlaceLookup, key: str) -> Dict[str, Optional[float]]:
    """An event's ``lat`` and ``lng`` as the prepared files carry them (the
    home listing and the current season's events file): the location
    table's values, null when not known."""
    where = place(key)
    return {"lat": where[0] if where else None, "lng": where[1] if where else None}


def _read_events(
    year_obj: Year, events: List[Event], place: Optional[PlaceLookup] = None
) -> Dict[str, Any]:
    """``place`` (the current season only; ``home._places``): each event also
    carries ``lat`` and ``lng`` from the location tables, null when not
    known, as the home listing names them. Past seasons' files keep their
    bytes."""
    events = sorted(events, key=lambda x: x.time)
    rows = []
    for x in events:
        if x.status == EventStatus.INVALID:
            continue
        row = x.to_dict()
        if place is not None:
            row.update(coordinates(place, x.key))
        rows.append(row)
    return {"year": year_obj.to_dict(), "events": rows}


def _read_team_to_events(
    year_obj: Year, events: List[Event], team_events: List[TeamEvent]
) -> Dict[str, Any]:
    """``team_to_events``, the current season's file of each team's events,
    read by the Events page for a reader who follows a team. ``teams`` maps
    each team to its events; ``unsettled`` (F6.3) holds the season windows of
    the events ``events/{year}`` holds, so the page judges this file by the
    same freshness as the season's events file (R3.6)."""
    teams: Dict[int, List[str]] = defaultdict(list)
    for team_event in team_events:
        teams[team_event.team].append(team_event.event)
    listed = _read_events(year_obj, events)["events"]
    return {"teams": dict(teams), "unsettled": season_windows(listed)}


def _build_team_matches_from_matches(matches: List[Match]) -> List[Dict[str, Any]]:
    """Build per-team match entries from Match.pre_epas and Match.epas."""
    team_matches = []
    for match in matches:
        if not match.pre_epas:
            continue
        red_teams = set(match.get_red())
        for team_str, pre_data in match.pre_epas.items():
            team_num = int(team_str)
            alliance = "red" if team_num in red_teams else "blue"
            post_data = (match.epas or {}).get(team_str, {})
            team_matches.append(
                {
                    "match": match.key,
                    "event": match.event,
                    "team": team_num,
                    "alliance": alliance,
                    "time": match.time,
                    "week": match.week,
                    "elim": match.elim,
                    "status": match.status,
                    **pre_data,
                    "post_epa": post_data.get("epa"),
                }
            )
    return team_matches


def _read_event(
    year_obj: Year,
    event: Event,
    matches: List[Match],
    team_events: List[TeamEvent],
) -> Dict[str, Any]:
    """``event/{key}``. Under ``SEASON_WIDE_FIELDS=left_out`` a live season's file leaves out
    the old fields (``season_figures.event_file_left_out``: ``year`` and each team event's
    ``epa.norm``, which its season figures file carries); a past season's keeps every field."""
    matches = sorted(matches, key=lambda x: x.time)
    team_matches = _build_team_matches_from_matches(matches)

    data = {
        "event": event.to_dict(),
        "matches": [x.to_dict() for x in matches],
        "team_events": [x.to_dict() for x in team_events],
        "team_matches": team_matches,
        "year": year_obj.to_dict(),
        # alliances, playoff_groups, round_1_predictions (contract 1.3)
        **event_file_additions(event, matches),
    }
    if settings.season_wide_left_out() and trailing.is_live_year(year_obj.year):
        return event_file_left_out(data)
    return data
