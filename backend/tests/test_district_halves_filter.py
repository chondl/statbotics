"""district=norcal|socal (item 7): district == "ca" AND ca_half == value, in
the public API's reads (DuckDB over Parquet written by the pipeline's own
serializer) and in the site's Matches filter. A season whose Parquet predates
the ca_half column answers no rows rather than an error."""

import io
import os

import pyarrow.parquet as pq
import pytest

from src.db_duckdb import main as duck
from src.db.models import Event, Match, Team, TeamEvent, TeamYear
from src.db.models.event import EventORM
from src.db.models.match import MatchORM
from src.db.models.team import TeamORM
from src.db.models.team_event import TeamEventORM
from src.db.models.team_year import TeamYearORM
from src.google.parquet import serialize_table
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus


def _event(key, district, half):
    return Event(
        key=key, year=2026, name=key, time=0, country="USA", state="CA",
        district=district, ca_half=half, start_date="2026-03-01",
        end_date="2026-03-03", type=EventType.DISTRICT, week=1,
        status=EventStatus.COMPLETED,
    )


def _ty(team, district, half):
    return TeamYear(
        year=2026, team=team, name=str(team), country="USA", state="CA",
        district=district, ca_half=half, epa=float(team),
    )


def _te(team, event, district):
    return TeamEvent(
        team=team, year=2026, event=event, time=0, team_name=str(team),
        event_name=event, country="USA", state="CA", district=district,
        type=EventType.DISTRICT, week=1, status=EventStatus.COMPLETED,
    )


def _match(key, event):
    return Match(
        key=key, year=2026, event=event, week=1, elim=False,
        comp_level=CompLevel.QUAL, set_number=1, match_number=1, time=0,
        status=MatchStatus.COMPLETED, video=None, red_1=254, red_2=1, red_3=2,
        blue_1=3, blue_2=4, blue_3=5, red_dq="", red_surrogate="", blue_dq="",
        blue_surrogate="",
    )


EVENTS = [
    _event("2026cancmp", "ca", "norcal"),
    _event("2026cascmp", "ca", "socal"),
    _event("2026txhou", "fit", None),
]
TEAM_YEARS = [_ty(254, "ca", "norcal"), _ty(4414, "ca", "socal"), _ty(118, "fit", None)]
TEAMS = [
    Team(team=254, name="a", district="ca", ca_half="norcal"),
    Team(team=4414, name="b", district="ca", ca_half="socal"),
    Team(team=118, name="c", district="fit", ca_half=None),
]
TEAM_EVENTS = [
    _te(254, "2026cancmp", "ca"),
    _te(4414, "2026cascmp", "ca"),
    _te(118, "2026txhou", "fit"),
]
MATCHES = [
    _match("2026cancmp_qm1", "2026cancmp"),
    _match("2026cascmp_qm1", "2026cascmp"),
    _match("2026txhou_qm1", "2026txhou"),
]


def _write(base, year, table, objs, orm, drop=None):
    d = os.path.join(base, duck.PARQUET_PREFIX, str(year))
    os.makedirs(d, exist_ok=True)
    data = serialize_table(objs, orm)
    if drop:
        t = pq.read_table(io.BytesIO(data))
        t = t.drop([drop])
        pq.write_table(t, os.path.join(d, f"{table}.parquet"))
    else:
        with open(os.path.join(d, f"{table}.parquet"), "wb") as f:
            f.write(data)


@pytest.fixture
def parquet(tmp_path, monkeypatch):
    base = str(tmp_path)
    _write(base, 2026, "events", EVENTS, EventORM)
    _write(base, 2026, "team_years", TEAM_YEARS, TeamYearORM)
    _write(base, 2026, "teams", TEAMS, TeamORM)
    _write(base, 2026, "team_events", TEAM_EVENTS, TeamEventORM)
    _write(base, 2026, "matches", MATCHES, MatchORM)
    monkeypatch.setattr(duck, "_sync", lambda: base)
    monkeypatch.setattr(duck, "_con", None)
    return base


def test_teams(parquet):
    assert [t.team for t in duck.get_teams(district="norcal")] == [254]
    assert [t.team for t in duck.get_teams(district="socal")] == [4414]
    assert sorted(t.team for t in duck.get_teams(district="ca")) == [254, 4414]


def test_team_years(parquet):
    assert [t.team for t in duck.get_team_years(year=2026, district="norcal")] == [254]
    assert [t.team for t in duck.get_team_years(year=2026, district="socal")] == [4414]
    assert [t.team for t in duck.get_team_years(year=2026, district="fit")] == [118]


def test_events(parquet):
    assert [e.key for e in duck.get_events(year=2026, district="norcal")] == ["2026cancmp"]
    assert [e.key for e in duck.get_events(year=2026, district="socal")] == ["2026cascmp"]


def test_team_events_join_through_the_event(parquet):
    got = duck.get_team_events(year=2026, district="norcal")
    assert [(te.team, te.event) for te in got] == [(254, "2026cancmp")]


def test_matches_join_through_the_event(parquet):
    got = duck.get_matches(year=2026, district="socal")
    assert [m.key for m in got] == ["2026cascmp_qm1"]
    assert len(duck.get_matches(year=2026, district="fit")) == 1
    assert len(duck.get_matches(year=2026)) == 3


def test_a_season_written_before_the_column_answers_no_rows(tmp_path, monkeypatch):
    base = str(tmp_path)
    _write(base, 2025, "team_years", TEAM_YEARS, TeamYearORM, drop="ca_half")
    _write(base, 2025, "events", EVENTS, EventORM, drop="ca_half")
    _write(base, 2025, "matches", MATCHES, MatchORM)
    monkeypatch.setattr(duck, "_sync", lambda: base)
    monkeypatch.setattr(duck, "_con", None)
    assert duck.get_team_years(year=2025, district="norcal") == []
    assert duck.get_events(year=2025, district="socal") == []
    assert duck.get_matches(year=2025, district="socal") == []
    # The fixture rows say 2026; read the 2025 folder through the glob.
    assert len(duck.get_team_years(district="ca")) == 2
    # The Noteworthy leaderboards join matches to events the same way.
    noteworthy = duck.get_noteworthy_matches(2025, None, None, "norcal", None, None)
    assert noteworthy and all(rows == [] for rows in noteworthy.values())
    monkeypatch.setattr(duck, "CURR_YEAR", 2025)
    assert duck.get_upcoming_matches(None, None, "socal", None, -1, 10, "time") == []


@pytest.mark.parametrize(
    "path,field,expected",
    [
        ("/v3/teams?district=norcal", "team", [254]),
        ("/v3/team_years?year=2026&district=socal", "team", [4414]),
        ("/v3/events?year=2026&district=norcal", "key", ["2026cancmp"]),
        ("/v3/team_events?year=2026&district=socal", "event", ["2026cascmp"]),
        ("/v3/matches?year=2026&district=norcal", "key", ["2026cancmp_qm1"]),
    ],
)
def test_public_api_accepts_the_halves(parquet, path, field, expected):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.api.router import router

    app = FastAPI()
    app.include_router(router, prefix="/v3")
    resp = TestClient(app).get(path)
    assert resp.status_code == 200
    assert [row[field] for row in resp.json()] == expected


def test_site_matches_filter():
    where, params = duck._event_filters(None, None, "norcal")
    assert where == ["e.district = ?", "e.ca_half = ?"]
    assert params == ["ca", "norcal"]
    where, params = duck._event_filters("USA", None, "ca")
    assert where == ["e.country = ?", "e.district = ?"]
    assert params == ["USA", "ca"]
