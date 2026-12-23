from typing import Dict, List, Optional, Tuple

from src.constants import EPS
from src.db.models import TeamYear, Year
from src.models.epa.constants import (
    INIT_PENALTY,
    NORM_MEAN,
    NORM_SD,
    YEAR_ONE_WEIGHT,
)
from src.models.epa.math import EPARating, inv_unit_sigmoid


def get_constants(year: Year) -> Tuple[int, float, float]:
    """The season's team count per alliance, score mean and spread, from ``year`` as it
    stands. Not cached: a ``Year`` is equal to and hashes as any other of its season
    (``Model.__eq__`` compares keys), and the averaging step changes it in place, so a
    cache keyed by it gave a process that computes a season more than once the first
    computation's averages."""
    num_teams = 2 if year.year <= 2004 else 3
    curr_mean = year.no_foul_mean or year.score_mean or 0
    curr_sd = year.score_sd or 0

    return num_teams, curr_mean, curr_sd


def earlier_team_years(
    team: int, year_num: int, all_team_years: Dict[int, Dict[int, TeamYear]]
) -> Tuple[Optional[TeamYear], Optional[TeamYear]]:
    """The team's two latest team years among the four seasons before
    ``year_num``: the earlier seasons a season's starting EPA is made from
    (``EPA.start_season``)."""
    past: List[TeamYear] = []
    for past_year in range(year_num - 1, year_num - 5, -1):
        team_year = all_team_years.get(past_year, {}).get(team, None)
        if team_year is not None:
            past.append(team_year)
    return (past[0] if past else None, past[1] if len(past) > 1 else None)


def starts_from_earlier_season(
    team_year_1: Optional[TeamYear], team_year_2: Optional[TeamYear]
) -> bool:
    """Whether ``get_init_epa`` makes the start from an earlier season of
    the team's own: one of the two team years it is given has a
    ``norm_epa``. Otherwise the start is the default every team with no
    earlier season shares."""
    return any(ty is not None and ty.norm_epa is not None for ty in (team_year_1, team_year_2))


def get_init_epa(
    year: Year,
    team_year_1: Optional[TeamYear],
    team_year_2: Optional[TeamYear],
    mean_reversion: float,
) -> EPARating:
    num_teams, year_mean, year_sd = get_constants(year)

    INIT_EPA = NORM_MEAN - INIT_PENALTY * NORM_SD
    norm_epa_1 = norm_epa_2 = INIT_EPA
    if team_year_1 is not None and team_year_1.norm_epa is not None:
        norm_epa_1 = team_year_1.norm_epa
    if team_year_2 is not None and team_year_2.norm_epa is not None:
        norm_epa_2 = team_year_2.norm_epa

    prev_norm_epa = YEAR_ONE_WEIGHT * norm_epa_1 + (1 - YEAR_ONE_WEIGHT) * norm_epa_2
    curr_norm_epa = (1 - mean_reversion) * prev_norm_epa + mean_reversion * INIT_EPA

    curr_epa_z_score = (curr_norm_epa - NORM_MEAN) / NORM_SD

    # enforces starting EPA >= 0
    curr_epa_z_score = max(-year_mean / num_teams / year_sd, curr_epa_z_score)

    mean = year.get_mean_components()
    sd_frac = (year_sd or 0) / (year_mean or 1)
    sd = mean * sd_frac

    if year.year >= 2016:
        # For ranking points, take inv sigmoid since later we will apply sigmoid
        mean[4] = max(-1, inv_unit_sigmoid(max(EPS, min(1 - EPS, mean[4]))))
        mean[5] = max(-1, inv_unit_sigmoid(max(EPS, min(1 - EPS, mean[5]))))
        mean[6] = max(-1, inv_unit_sigmoid(max(EPS, min(1 - EPS, mean[6]))))

    curr_epa_mean = mean / num_teams + sd * curr_epa_z_score

    return EPARating(curr_epa_mean)
