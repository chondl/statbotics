"""The routes of the filtered Upcoming Matches tab and the filtered Noteworthy tab
(the tenet's two exceptions, F3.2; the filtered match boards of the Records
page read the second), and the builders of the matching prepared files
(src/google/storage.py, src/site/noteworthy.py, src/site/records.py).

No route serves the match page's shape: pages read the prepared files (F3.1).
"""

from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter

from src.api.query import noteworthy_week_query, upcoming_limit_query, upcoming_minutes_query
from src.db.models import Match
from src.site.backend import (
    get_completed_matches,
    get_events,
    get_matches_by_key,
    get_upcoming_matches,
)
from src.site.records import RULE_FIELDS, Scope, filtered_answer

router = APIRouter()

# What the two routes take; any other value is the caller's error (422).
Elim = Optional[Literal["qual", "elim"]]
UpcomingMetric = Literal["predicted_time", "max_epa", "sum_epa", "diff_epa", "time"]


def _read_upcoming_matches(
    upcoming_matches: List[Tuple[Match, str]],
) -> List[Dict[str, Any]]:
    return [{"match": m.to_dict(), "event_name": e} for m, e in upcoming_matches]


@router.get("/upcoming_matches")
async def read_upcoming_matches(
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    elim: Elim = None,
    minutes: int = upcoming_minutes_query,
    limit: int = upcoming_limit_query,
    metric: UpcomingMetric = "predicted_time",
    no_cache: bool = False,
) -> Any:
    upcoming_matches = get_upcoming_matches(
        country=country,
        state=state,
        district=district,
        elim={None: None, "qual": False, "elim": True}[elim],
        minutes=minutes,
        limit=limit,
        metric=metric,
    )

    return _read_upcoming_matches(upcoming_matches)


@router.get("/noteworthy_matches/{year}")
async def read_noteworthy_matches(
    year: int,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    elim: Elim = None,
    week: Optional[int] = noteworthy_week_query,
    no_cache: bool = False,
) -> Any:
    # The match boards' one definition (R4.1) over the season's completed
    # matches, read with the fields the rules use; the ranked ones whole.
    # No cache and no time limit (R4.4a).
    scope = Scope(
        week=week,
        country=country,
        state=state,
        district=district,
        elim={None: None, "qual": False, "elim": True}[elim],
    )
    events = {e.key: e for e in get_events(year=year)}
    matches = get_completed_matches(year, RULE_FIELDS)
    return filtered_answer(
        year, scope, matches, events, lambda keys: get_matches_by_key(year, keys)
    )
