"""The builder of the `team_years/{year}` prepared files (src/google/storage.py).

The page routes that served the same shapes went with the way back (F3.1).
"""

from typing import Any, Dict, List

from src.constants import CURR_YEAR
from src.db.models import TeamYear, Year


def _read_team_years(
    year: int, year_obj: Year, team_years: List[TeamYear]
) -> Dict[str, Any]:
    team_years = [x for x in team_years if x.count > 0 or year >= CURR_YEAR]

    return {
        "team_years": [x.to_dict() for x in team_years],
        "year": year_obj.to_dict(),
    }
