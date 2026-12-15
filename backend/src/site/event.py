"""The builders of the `events/all`, `events/{year}` and `event/{key}` prepared files
(src/google/storage.py).

No route serves these shapes: pages read the prepared files (F3.1).
"""

from typing import Any, Callable, Dict, List, Optional, Tuple

from src.data.playoffs import event_file_additions
from src.db.models import Event, Match, TeamEvent, Year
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
    matches = sorted(matches, key=lambda x: x.time)
    team_matches = _build_team_matches_from_matches(matches)

    return {
        "event": event.to_dict(),
        "matches": [x.to_dict() for x in matches],
        "team_events": [x.to_dict() for x in team_events],
        "team_matches": team_matches,
        "year": year_obj.to_dict(),
        # alliances, playoff_groups, round_1_predictions (contract 1.3)
        **event_file_additions(event, matches),
    }
