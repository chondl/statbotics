"""The builders of the `events/all`, `events/{year}` and `event/{key}` prepared files
(src/google/storage.py).

The page routes that served the same shapes went with the way back (F3.1).
"""

from typing import Any, Dict, List

from src.data.playoffs import event_file_additions
from src.db.models import Event, Match, TeamEvent, Year
from src.types.enums import EventStatus


def _read_all_events(events: List[Event]) -> List[Dict[str, Any]]:
    return [{"key": x.key, "name": x.name} for x in events]


def _read_events(year_obj: Year, events: List[Event]) -> Dict[str, Any]:
    events = sorted(events, key=lambda x: x.time)
    return {
        "year": year_obj.to_dict(),
        "events": [x.to_dict() for x in events if x.status != EventStatus.INVALID],
    }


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
