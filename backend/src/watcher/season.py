"""A live season computed whole from the answers the watcher holds (the design, "What is
computed"; the details, "Computing" and "Interfaces between the units").

`compute_season` runs the tick's own steps, unchanged and in the tick's order
(`src/data/main.py` `process_year`): the ingest `src/data/tba.py` `process_year` (a
full read), `apply_locations`, `avg`, `wins` and `src/data/epa/main.py` `process_year`.
The ingest reads TBA through its session (`src.tba.main.session`); while it runs, the
session answers every path the watcher holds from its held answer (`HeldTransport`),
with the TBA reader's caches bypassed (the reader's own force flag, `REFRESH_TBA`), so
the season is the one the tick's full cycle builds from the same answers. A path the
watcher does not hold (a district's team list, a new event's paths before its first ask,
an offseason event's quality probes inside its window) goes on to TBA through the
session's own transport, as the tick's reader asks it.
"""

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Tuple  # noqa: F401

import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

import src.tba.main as tba_main
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.locations import apply_locations
from src.data.tba import load_teams as load_teams_tba
from src.data.tba import process_year as process_year_tba
from src.data.utils import create_objs, objs_type
from src.data.wins import process_year as process_year_wins
from src.db.models import Team, TeamYear
from src.models.epa.init import get_constants
from src.tba import cache as tba_cache
from src.watcher.answers import Answers

Seed = Dict[int, Dict[int, TeamYear]]


class HeldTransport(BaseAdapter):
    """The session's transport while a season is computed: a path the watcher holds is
    answered from its held answer, any other goes on through ``under``."""

    def __init__(self, answers: Answers, under: BaseAdapter) -> None:
        super().__init__()
        self.answers = answers
        self.under = under
        self.served = 0
        self.passed = 0

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        path = request.url[len(tba_main.read_prefix) :].partition("?")[0]
        held = self.answers.held.get(path)
        if held is None:
            self.passed += 1
            return self.under.send(request, **kwargs)
        self.served += 1
        response = requests.Response()
        response.status_code = 200
        response.headers = CaseInsensitiveDict({} if held.etag is None else {"ETag": held.etag})
        response._content = held.raw
        response.encoding = "utf-8"
        response.url = request.url
        response.request = request
        return response

    def close(self) -> None:
        return None


@contextmanager
def serving(answers: Answers) -> Iterator[HeldTransport]:
    """The held answers served through TBA's session, the reader's caches bypassed."""
    prefix = tba_main.read_prefix
    session = tba_main.session
    under = session.get_adapter(prefix)
    transport = HeldTransport(answers, under)
    was_forced = tba_cache.force_refresh()
    session.mount(prefix, transport)
    tba_cache.set_force_refresh(True)
    try:
        yield transport
    finally:
        tba_cache.set_force_refresh(was_forced)
        session.mount(prefix, under)


def team_pages() -> List[str]:
    """The pages of TBA's team list the tick's reader reads (`read_tba.get_teams`)."""
    return [f"teams/{i}" for i in range(50)]


def load_teams(answers: Answers) -> List[Team]:
    """Every team, by the tick's reader, from the held team pages."""
    with serving(answers):
        return load_teams_tba(cache=False)


def published_teams(teams: List[Team], live: Dict[int, objs_type], past: Any) -> List[Team]:
    """The teams the current season publishes (``teams/all``, the team files, the teams
    table), as the tick's full cycle makes them (``src/data/main.py``
    ``_update_curr_year_held`` and ``publish_curr_year``): ``post_process`` over every
    season's team years (past seasons from the copy, live ones from their computation),
    then the prune of teams with no team event in any season."""
    from src.data.main import post_process
    from src.data.teams import prune_teams

    all_team_years: Seed = {y: dict(tys) for y, tys in past.by_year.items() if y not in live}
    for y, objs in live.items():
        all_team_years[y] = {ty.team: ty for ty in objs[1].values()}
    teams = post_process(teams, all_team_years)
    event_teams = set(past.team_event_teams) | {te.team for objs in live.values() for te in objs[3].values()}
    return prune_teams(teams, event_teams)


def compute_season(
    year: int, answers: Answers, teams: List[Team], all_team_years: Seed
) -> Tuple[List[Team], objs_type]:
    """The season whole, by the tick's own steps in the tick's order, and the teams list
    with any team the season names that it did not hold. No rating code is changed."""
    held = list(teams)
    with serving(answers):
        new_teams, objs = process_year_tba(year, held, create_objs(year), False, False)
    apply_locations(objs, year)
    year_obj = process_year_avg(objs[0], list(objs[4].values()))
    objs = (year_obj, *objs[1:])
    objs = process_year_wins(objs)
    # The rating code caches `get_constants` by the season's `Year` for the life of the
    # process, as the tick's server does. A `Year` hashes by its season and compares by
    # every field, and every computation builds a new one, so the cache answers each
    # computation with its own averages (only the same object changed after it was cached
    # would get older ones back, and no computation reuses one); but it keeps every `Year`
    # it was given. The watcher computes the season every cycle, so it empties the cache
    # first and holds one.
    get_constants.cache_clear()
    objs = process_year_epa(objs, all_team_years)
    return held + new_teams, objs
