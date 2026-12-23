from collections import defaultdict
from typing import Dict, List, Optional, Protocol, Tuple

from src.data.match_order import season_order
from src.data.playoffs import Predictor
from src.data.playoffs import process_year as process_year_playoffs
from src.data.utils import objs_type
from src.db.models import Event, Match, TeamEvent, TeamYear
from src.models.epa.main import EPA
from src.types.enums import CompLevel
from src.utils.utils import get_team_event_key, get_team_year_key


class Point(Protocol):
    """A saved point to rate the season on from (``src/watcher/engine.py``)."""

    def resume(
        self,
        objs: objs_type,
        all_team_years: Dict[int, Dict[int, TeamYear]],
        order: List[Match],
    ) -> Tuple[EPA, int]:
        """The model as the matches before the point left it, with those matches,
        team events and team years given what rating them wrote; and the place in
        ``order`` of the first match after the point. Raises when the point does
        not hold for ``objs``."""
        ...


class Take(Protocol):
    """Where to take a saved point while rating the season, and taking it."""

    def index(self, order: List[Match]) -> int:
        """The place in ``order`` of the first match after the point to take."""
        ...

    def reached(
        self, objs: objs_type, model: EPA, order: List[Match], index: int
    ) -> None:
        """Called once, with the model after exactly the matches before ``index``."""
        ...


def process_year(
    objs: objs_type,
    all_team_years: Dict[int, Dict[int, TeamYear]],
    point: Optional[Point] = None,
    take: Optional[Take] = None,
) -> objs_type:
    """Rates the season match by match in the season's order. With ``point``, the
    matches before it are not rated again: the model and what rating them wrote come
    from the point. With ``take``, a saved point is taken on the way. With neither,
    the season is rated from its start."""
    return rate_season(objs, all_team_years, point, take)[0]


def rate_season(
    objs: objs_type,
    all_team_years: Dict[int, Dict[int, TeamYear]],
    point: Optional[Point],
    take: Optional[Take],
) -> Tuple[objs_type, EPA]:
    """``process_year``, giving back the model too, as the season's last match left it."""
    year = objs[0]
    team_years = objs[1]
    events = objs[2]
    team_events = objs[3]
    matches = objs[4]

    match_events: Dict[str, Event] = {}
    match_team_events: Dict[str, Dict[int, TeamEvent]] = defaultdict(dict)
    match_team_years: Dict[str, Dict[int, TeamYear]] = defaultdict(dict)
    for match in matches.values():
        match_events[match.key] = events[match.event]
        red_teams, blue_teams = match.get_teams()
        for team in red_teams + blue_teams:
            team_event_key = get_team_event_key(team, match.event)
            match_team_events[match.key][team] = team_events[team_event_key]
            team_year_key = get_team_year_key(team, match.year)
            match_team_years[match.key][team] = team_years[team_year_key]

    model = EPA()

    if point is None:
        model.start_season(year, all_team_years, team_years)
        # The season's order (src/data/match_order.py): each event's schedule,
        # placed by the times that agree with it.
        order = season_order(objs)
        first = 0
    else:
        order = season_order(objs)
        model, first = point.resume(objs, all_team_years, order)

    taking = None if take is None else take.index(order)
    if taking is not None and not first <= taking <= len(order):
        raise ValueError(
            f"the point to take ({taking}) is not between the point resumed from "
            f"({first}) and the season's end ({len(order)})"
        )

    for i in range(first, len(order)):
        if take is not None and i == taking:
            take.reached(objs, model, order, i)
        curr_match = order[i]
        curr_event = match_events[curr_match.key]
        curr_team_events = match_team_events[curr_match.key]
        curr_team_years = match_team_years[curr_match.key]
        model.process_match(
            curr_match,
            curr_event,
            curr_team_events,
            curr_team_years,
        )
    if take is not None and taking == len(order):
        take.reached(objs, model, order, len(order))

    # Records TeamEvent EPA stats if no matches played yet.
    #
    # Run it inside the event's sandbox so an offseason team event records
    # that event's evolved fork; outside the sandbox it would overwrite the
    # fork with the team's frozen season rating. (qual_count counts offseason
    # matches since community round 1, item 15; before that it was 0 for every
    # offseason team event and this fallback fired for all of them.)
    for team_event in team_events.values():
        with model._sandbox(events[team_event.event]):
            if team_event.qual_count == 0:
                model.post_record_team(team_event.team, team_event, None)

    # Playoff names, chips, alliances, Win Event: predicted with this model in
    # its state after the replay (src/data/playoffs.py).
    objs = process_year_playoffs(objs, make_predictor(model))

    return objs, model


def make_predictor(model: EPA) -> Predictor:
    """The EPA model's own predict_match for any three robots against any
    three at an event, inside the event's sandbox for offseason events.
    Returns (red_score, blue_score, red_win_prob)."""

    def predict(event: Event, red: List[int], blue: List[int]):
        red3 = list(red) + [None] * (3 - len(red))
        blue3 = list(blue) + [None] * (3 - len(blue))
        match = Match(
            key=f"{event.key}_sf1m1",
            year=event.year,
            event=event.key,
            elim=True,
            comp_level=CompLevel.SEMI,
            set_number=1,
            match_number=1,
            red_1=red3[0],
            red_2=red3[1],
            red_3=red3[2],
            blue_1=blue3[0],
            blue_2=blue3[1],
            blue_3=blue3[2],
            red_dq="",
            red_surrogate="",
            blue_dq="",
            blue_surrogate="",
        )
        with model._sandbox(event):
            win_prob, red_pred, blue_pred = model.predict_match(match, event)
        return float(red_pred.score), float(blue_pred.score), float(win_prob)

    return predict
