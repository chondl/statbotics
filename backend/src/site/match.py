"""The routes of the filtered Upcoming Matches tab and the filtered Noteworthy tab
(the tenet's two exceptions, F3.2), and the builders of the matching prepared
files (src/google/storage.py, src/site/noteworthy.py).

No route serves the match page's shape: pages read the prepared files (F3.1).
"""

from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter
from fastapi.responses import Response

from src.db.models import Match
from src.site.backend import get_noteworthy_matches, get_upcoming_matches
from src.utils.decorators import (
    async_fail_gracefully_plural,
    async_fail_gracefully_singular,
)

router = APIRouter()


def _read_upcoming_matches(
    upcoming_matches: List[Tuple[Match, str]],
) -> List[Dict[str, Any]]:
    return [{"match": m.to_dict(), "event_name": e} for m, e in upcoming_matches]


@router.get("/upcoming_matches")
@async_fail_gracefully_plural
async def read_upcoming_matches(
    response: Response,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    elim: Optional[str] = None,
    minutes: int = -1,
    limit: int = 100,
    metric: str = "predicted_time",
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


def _read_noteworthy_matches(
    noteworthy_matches: Dict[str, List[Match]],
) -> Dict[str, Any]:
    return {k: [x.to_dict() for x in v] for k, v in noteworthy_matches.items()}


@router.get("/noteworthy_matches/{year}")
@async_fail_gracefully_singular
async def read_noteworthy_matches(
    response: Response,
    year: int,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    elim: Optional[str] = None,
    week: Optional[int] = None,
    no_cache: bool = False,
) -> Any:
    noteworthy_matches = get_noteworthy_matches(
        year=year,
        country=country,
        state=state,
        district=district,
        elim={None: None, "qual": False, "elim": True}[elim],
        week=week,
    )

    return _read_noteworthy_matches(noteworthy_matches)
