from typing import Dict, List, NotRequired, Optional, TypedDict, Union

from src.types.enums import CompLevel, EventType, MatchStatus, MatchWinner


class TeamDict(TypedDict):
    team: int
    name: str
    rookie_year: int
    country: Optional[str]
    state: Optional[str]
    city: Optional[str]
    postal_code: Optional[str]


class EventDict(TypedDict):
    year: int
    key: str
    name: str
    country: Optional[str]
    state: Optional[str]
    district: Optional[str]
    start_date: str
    end_date: str
    time: int
    type: EventType
    week: int
    video: Optional[str]
    timezone: Optional[str]
    playoff_type: Optional[int]
    first_event_code: Optional[str]
    webcasts: List[Dict[str, Optional[str]]]
    city: Optional[str]
    # True for an offseason event whose quality filters TBA did not answer
    # readably this time: the caller keeps it only if it was included before
    # (requirements F2.1).
    unjudged: NotRequired[bool]


class AllianceDict(TypedDict):
    """One alliance as TBA lists it, normalized. A partial list during
    alliance selection carries only picks (no name, no backup)."""

    name: Optional[str]
    picks: List[int]
    backup: Optional[Dict[str, int]]


class BreakdownDict(TypedDict):
    score: Optional[int]
    no_foul_points: Optional[int]
    foul_points: Optional[int]
    auto_points: Optional[int]
    teleop_points: Optional[int]
    endgame_points: Optional[int]
    rp_1: Optional[bool]
    rp_2: Optional[bool]
    rp_3: Optional[bool]
    tiebreaker: Optional[int]
    comp_0: Optional[Union[int, float]]
    comp_1: Optional[Union[int, float]]
    comp_2: Optional[Union[int, float]]
    comp_3: Optional[Union[int, float]]
    comp_4: Optional[Union[int, float]]
    comp_5: Optional[Union[int, float]]
    comp_6: Optional[Union[int, float]]
    comp_7: Optional[Union[int, float]]
    comp_8: Optional[Union[int, float]]
    comp_9: Optional[Union[int, float]]


empty_breakdown: BreakdownDict = {
    "score": 0,
    "no_foul_points": None,
    "foul_points": None,
    "auto_points": None,
    "teleop_points": None,
    "endgame_points": None,
    "rp_1": False,
    "rp_2": False,
    "rp_3": False,
    "tiebreaker": None,
    "comp_0": None,
    "comp_1": None,
    "comp_2": None,
    "comp_3": None,
    "comp_4": None,
    "comp_5": None,
    "comp_6": None,
    "comp_7": None,
    "comp_8": None,
    "comp_9": None,
}


class MatchDict(TypedDict):
    event: str
    key: str
    comp_level: CompLevel
    set_number: int
    match_number: int
    status: MatchStatus
    video: Optional[str]
    red_1: int
    red_2: int
    red_3: Optional[int]
    red_dq: str
    red_surrogate: str
    blue_1: int
    blue_2: int
    blue_3: Optional[int]
    blue_dq: str
    blue_surrogate: str
    winner: Optional[MatchWinner]
    time: int
    predicted_time: Optional[int]
    red_score: Optional[int]
    blue_score: Optional[int]
    red_score_breakdown: BreakdownDict
    blue_score_breakdown: BreakdownDict
