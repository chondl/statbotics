"""The builders of the `teams/all`, `team/{n}` and `team/{n}/{year}` prepared files
(src/google/storage.py).

No route serves these shapes: pages read the prepared files (F3.1).
"""

from typing import Any, Dict, List, Optional

import src.constants as constants
from src import settings
from src.db.models import Match, Team, TeamEvent, TeamYear, Year
from src.site.season_figures import team_file_left_out, team_year_row


def _read_all_teams(teams: List[Team]) -> List[Dict[str, Any]]:
    return [{"team": x.team, "name": x.name, "active": x.active} for x in teams]


def _read_team(team: Team, team_years: List[TeamYear]) -> Dict[str, Any]:
    """``team/{n}``: each season's row is ``season_figures.team_year_row``, the row the team
    figures parts carry. Under ``SEASON_WIDE_FIELDS=left_out`` the file leaves out the old
    fields (``season_figures.team_file_left_out``: ``team.norm_epa``, and of the current
    season's row all but ``year``, ``team`` and ``ca_half``); every other season's row stays
    whole."""
    team_years = sorted(team_years, key=lambda x: x.year)
    data = {
        "team": team.to_dict(),
        "team_years": [team_year_row(x) for x in team_years],
    }
    if settings.season_wide_left_out():
        return team_file_left_out(data, constants.CURR_YEAR)
    return data


def _read_team_year(
    year_obj: Year,
    team: Team,
    team_year: TeamYear,
    team_events: List[TeamEvent],
    matches: List[Match],
) -> Dict[str, Any]:
    matches = sorted(matches, key=lambda x: x.time)

    event_times: Dict[str, Optional[int]] = {e.event: None for e in team_events}
    for m in matches:
        event_time = event_times.get(m.event, None)
        if event_time is None or m.time < event_time:
            event_times[m.event] = m.time

    team_events = sorted(
        team_events, key=lambda x: (x.week, event_times[x.event] or x.time)
    )

    team_matches = sorted(team_year.team_matches or [], key=lambda x: x["time"])

    return {
        "year": year_obj.to_dict(),
        "team": team.to_dict(),
        "team_year": team_year.to_dict(),
        "team_events": [x.to_dict() for x in team_events],
        "matches": [x.to_dict() for x in matches],
        "team_matches": [{"team": team.team, **tm} for tm in team_matches],
    }
