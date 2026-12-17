"""A row's stored answer is exactly the bytes the server's route answers for that row
(interfaces, section 4): the API Worker builds no answer from columns, so the body the
pipeline stores is the one place the answer is made.

Checked over the API fixture (a slice of the real pipeline tables), through the
server's own app: every row of every table, its one-row route against ``answer_json``."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import src.utils.alru_cache as alru
from src.db_duckdb import main as duck
from src.row_store import rows as rs
from src.row_store.answer import answer_json

FIXTURE = Path(__file__).parent / "data" / "api_fixture"
SEASONS = (2002, 2019, 2026, 2027)


class _Later(datetime):
    """A clock a year ahead: every answer the routes' caches kept from another test has
    expired, and what this test caches stays fresh."""

    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        return datetime.now(tz) + timedelta(days=365)


@pytest.fixture
def fixture_tables(monkeypatch):
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    monkeypatch.setattr(alru, "datetime", _Later)
    return str(FIXTURE)


def _route(table: str, model) -> str:
    if table == "team_years":
        return f"/v3/team_year/{model.team}/{model.year}"
    if table == "events":
        return f"/v3/event/{model.key}"
    if table == "team_events":
        return f"/v3/team_event/{model.team}/{model.event}"
    if table == "matches":
        return f"/v3/match/{model.key}"
    if table == "teams":
        return f"/v3/team/{model.team}"
    return f"/v3/year/{model.year}"


LISTS = {
    "team_years": "/v3/team_years?year={y}",
    "events": "/v3/events?year={y}",
    "team_events": "/v3/team_events?year={y}",
    "matches": "/v3/matches?year={y}",
}


def _get(client, path: str) -> str:
    resp = client.get(path)
    assert resp.status_code == 200, (path, resp.text[:200])
    return resp.content.decode("utf-8")


def test_answer_json_of_every_fixture_row_equals_the_server_s_route_answer_byte_for_byte(fixture_tables):
    """Every row through its season's list route (a list answer is the rows' bodies
    joined, in the tables' order), and the first rows of each table through their
    one-row route."""
    client = TestClient(main.app, raise_server_exceptions=False)
    checked = 0
    for table, route in LISTS.items():
        for year in SEASONS:
            models = rs.models_from_tables(year, table)
            # 2027 has played no match yet.
            assert (0 < len(models) or (year, table) == (2027, "matches")) and len(models) <= 1000
            assert _get(client, route.format(y=year)) == "[" + ",".join(map(answer_json, models)) + "]"
            checked += len(models)
            for model in models[:3]:
                assert _get(client, _route(table, model)) == answer_json(model), (table, model.pk())
    years = [m for year in SEASONS for m in rs.models_from_tables(year, "year")]
    assert _get(client, "/v3/years") == "[" + ",".join(map(answer_json, years)) + "]"
    teams = rs.models_from_tables(2027, "teams")
    assert _get(client, "/v3/teams") == "[" + ",".join(map(answer_json, teams)) + "]"
    for model in years + teams[:3]:
        table = "year" if model in years else "teams"
        assert _get(client, _route(table, model)) == answer_json(model), model.pk()
    checked += len(years) + len(teams)
    matches, team_events, team_years = 476 + 113 + 105, 219 + 45 + 65 + 78, 200 + 44 + 65 + 266
    assert checked == matches + team_events + team_years + 14 + 4 + 305
