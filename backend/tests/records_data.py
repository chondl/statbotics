"""Small made-up seasons for the Records tests: no real team, event or
result is used."""

import calendar
from typing import Any, Dict, List, Optional

from src.db.models import Event, Match, Team, TeamEvent, TeamYear, Year
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus, MatchWinner


def event(key: str, year: int, week: int = 1, offseason: bool = False, **kw: Any) -> Event:
    fields = dict(
        key=key, year=year, name=f"Event {key}", time=0, country="USA", state="CA",
        district=None, start_date=f"{year}-03-01", end_date=f"{year}-03-03",
        type=EventType.OFFSEASON if offseason else EventType.REGIONAL,
        week=9 if offseason else week, status=EventStatus.COMPLETED,
    )
    fields.update(kw)
    return Event(**fields)


_serial = 0
DAY_S = 86400


def label(m: Match) -> str:
    return m.display_name


def match(
    key: str,
    event_key: str,
    year: int,
    red: List[int],
    blue: List[int],
    red_score: Optional[int],
    blue_score: Optional[int],
    time: int,
    red_prob: Optional[float] = 0.5,
    status: MatchStatus = MatchStatus.COMPLETED,
    elim: bool = False,
    winner: Optional[str] = "auto",
    **kw: Any,
) -> Match:
    if winner == "auto":
        if red_score is None or blue_score is None:
            winner = None
        else:
            winner = "red" if red_score > blue_score else "blue" if blue_score > red_score else "tie"
    pred = None if red_prob is None else ("red" if red_prob >= 0.5 else "blue")
    # ``key`` is the match's label (its display name); its key is a real
    # key shape of its event.
    global _serial
    _serial += 1
    # A time under a day counts in seconds from the events' first day, so it
    # lies in the event's frame and the season's order
    # (src/data/match_order.py) keeps it; the match number follows the time,
    # as a schedule's does.
    at = calendar.timegm((year, 3, 1, 0, 0, 0)) + time if 0 <= time < DAY_S else time
    fields = dict(
        key=f"{event_key}_{'sf1m' if elim else 'qm'}{_serial}", display_name=key, year=year, event=event_key, week=1, elim=elim,
        comp_level=CompLevel.SEMI if elim else CompLevel.QUAL, set_number=1,
        match_number=time + 1 if 0 <= time < DAY_S else _serial,
        time=at, predicted_time=at, status=status, video=None,
        red_1=red[0], red_2=red[1], red_3=red[2] if len(red) > 2 else None,
        blue_1=blue[0], blue_2=blue[1], blue_3=blue[2] if len(blue) > 2 else None,
        red_dq="", red_surrogate="", blue_dq="", blue_surrogate="",
        winner=None if winner is None else MatchWinner(winner),
        red_score=red_score, blue_score=blue_score,
        red_no_foul=red_score, blue_no_foul=blue_score,
        epa_win_prob=red_prob, epa_winner=None if pred is None else MatchWinner(pred),
        epa_red_score_pred=50.0, epa_blue_score_pred=50.0,
    )
    fields.update(kw)
    return Match(**fields)


def team_year(team: int, year: int, epa: float = 50.0, count: int = 0, **kw: Any) -> TeamYear:
    fields = dict(
        team=team, year=year, name=f"Team {team}", country="USA", state="CA", district=None,
        epa=epa, epa_start=epa, count=count, auto_epa=epa / 4, teleop_epa=epa / 2,
        endgame_epa=epa / 4, rp_1_epa=0.5, rp_2_epa=0.25, rp_3_epa=0.1,
    )
    fields.update(kw)
    return TeamYear(**fields)


def year_obj(year: int) -> Year:
    return Year(year=year, score_mean=60.0, score_sd=20.0, no_foul_mean=55.0,
                epa_99p=90.0, epa_90p=70.0, epa_75p=60.0, epa_25p=30.0)


def objs(
    year: int,
    events: List[Event],
    matches: List[Match],
    team_years: Optional[List[TeamYear]] = None,
) -> Any:
    """A season's pipeline objects. Team years and team events default to
    one per team and event the matches name, the team year's count being
    its season matches."""
    by_event: Dict[str, set] = {}
    counts: Dict[int, int] = {}
    season = {e.key for e in events if e.type != EventType.OFFSEASON}
    for m in matches:
        teams = set(m.get_red()) | set(m.get_blue())
        by_event.setdefault(m.event, set()).update(teams)
        if m.status == MatchStatus.COMPLETED and m.winner is not None and m.event in season:
            for t in teams:
                counts[t] = counts.get(t, 0) + 1
    tys = {ty.team: ty for ty in team_years or []}
    for teams in by_event.values():
        for t in teams:
            tys.setdefault(t, team_year(t, year, count=counts.get(t, 0)))
    tes = {
        f"{t}-{key}": TeamEvent(team=t, year=year, event=key, time=0, team_name=f"Team {t}",
                                event_name=key, type=EventType.REGIONAL, week=1,
                                status=EventStatus.COMPLETED, first_event=False)
        for key, teams in by_event.items()
        for t in teams
    }
    return (
        year_obj(year),
        {f"{ty.team}_{year}": ty for ty in tys.values()},
        {e.key: e for e in events},
        tes,
        {m.key: m for m in matches},
        {},
    )


def earlier_for(o: Any) -> Dict[int, Dict[int, TeamYear]]:
    """An EPA seed in which every team of the season ``o`` has a team year,
    with a ``norm_epa``, in the season before: every start came from an
    earlier season."""
    year = o[0].year
    return {year - 1: {ty.team: team_year(ty.team, year - 1, norm_epa=1500.0) for ty in o[1].values()}}


def teams_rows(nums: List[int]) -> List[Team]:
    return [Team(team=n, name=f"Team {n}", country="USA", state="CA") for n in nums]
