"""The builders of the `teams/all`, `team/{n}` and `team/{n}/{year}` prepared files
(src/google/storage.py).

The page routes that served the same shapes went with the way back (F3.1).
"""

from typing import Any, Dict, List, Optional

from src.db.models import Match, Team, TeamEvent, TeamYear, Year


def _read_all_teams(teams: List[Team]) -> List[Dict[str, Any]]:
    return [{"team": x.team, "name": x.name, "active": x.active} for x in teams]


def _read_team(team: Team, team_years: List[TeamYear]) -> Dict[str, Any]:
    team_years = sorted(team_years, key=lambda x: x.year)
    team_year_stats = [
        {
            "year": x.year,
            "team": x.team,
            "norm_epa": x.norm_epa,
            "unitless_epa": x.unitless_epa,
            "epa_rank": x.total_epa_rank,
            "epa_percentile": x.total_epa_percentile,
            "country_epa_rank": x.country_epa_rank,
            "country_epa_percentile": x.country_epa_percentile,
            "district_epa_rank": x.district_epa_rank,
            "district_epa_percentile": x.district_epa_percentile,
            "state_epa_rank": x.state_epa_rank,
            "state_epa_percentile": x.state_epa_percentile,
            "ca_half": x.ca_half,
            "ca_half_epa_rank": x.ca_half_epa_rank,
            "ca_half_epa_percentile": x.ca_half_epa_percentile,
        }
        for x in team_years
    ]

    return {
        "team": team.to_dict(),
        "team_years": team_year_stats,
    }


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
