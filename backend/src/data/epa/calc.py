from collections import defaultdict
from typing import Dict, List

from src.data.match_order import season_order
from src.data.playoffs import Predictor
from src.data.playoffs import process_year as process_year_playoffs
from src.data.utils import objs_type
from src.db.models import Event, Match, TeamEvent, TeamYear
from src.models.epa.main import EPA
from src.types.enums import CompLevel
from src.utils.utils import get_team_event_key, get_team_year_key


def process_year(
    objs: objs_type, all_team_years: Dict[int, Dict[int, TeamYear]]
) -> objs_type:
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

    model.start_season(year, all_team_years, team_years)
    # The season's order (src/data/match_order.py): each event's schedule,
    # placed by the times that agree with it.
    for curr_match in season_order(objs):
        curr_event = match_events[curr_match.key]
        curr_team_events = match_team_events[curr_match.key]
        curr_team_years = match_team_years[curr_match.key]
        model.process_match(
            curr_match,
            curr_event,
            curr_team_events,
            curr_team_years,
        )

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

    return objs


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
