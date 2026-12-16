"""A request the mirror cannot answer because it asks for something that is
not there, or asks in a way the API does not take, is the client's error: a
4xx with a short body saying what was wrong, and nothing at Sentry. An
exception in a request is the server's error: a 500, and a Sentry error with
one issue per route pattern and cause, whatever the address asked.

Until Wed 2026-12-16 every public route wrapped its body in a catch that
turned any exception into a 500 with ``{}`` or ``[]`` and only logged it: a
season, match or team year the mirror does not hold answered 500 (about 1,550
answers in the week to Wed 12-16, every one of them a request for something
absent), and a real fault in a request never reached Sentry."""

import pytest
from fastapi.testclient import TestClient

import main
from tests.test_district_halves_filter import parquet  # noqa: F401 - the fixture


@pytest.fixture
def client(parquet):  # noqa: F811 - the fixture above
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "path, detail",
    [
        # 2021 is in no table: the mirror has no season 2021.
        ("/v3/year/2021", "Year 2021 not found"),
        ("/v3/team_year/4270/2021", "Team year 4270 2021 not found"),
        # The season exists; the team played none of it.
        ("/v3/team_year/9497/2026", "Team year 9497 2026 not found"),
        # An off-season event of a season before 2025 is not ingested.
        ("/v3/match/2018iri_qm14", "Match 2018iri_qm14 not found"),
        ("/v3/match/1", "Match 1 not found"),
        ("/v3/event/2011casj", "Event 2011casj not found"),
        ("/v3/team_event/254/2026txhou", "Team event 254 2026txhou not found"),
        ("/v3/team/9497", "Team 9497 not found"),
    ],
)
def test_a_request_for_something_the_mirror_does_not_hold_answers_404_and_sends_nothing(
    client, sentry_sent, path, detail
):
    resp = client.get(path)
    assert (resp.status_code, resp.json()) == (404, {"detail": detail})
    assert sentry_sent == []


@pytest.mark.parametrize(
    "path, metric, table",
    [
        ("/v3/team_years?year=2026&metric=comp_15_epa&limit=2", "comp_15_epa", "team_years"),
        ("/v3/team_years?year=2026&metric=epa.breakdown.auto_points", "epa.breakdown.auto_points", "team_years"),
        ("/v3/teams?metric=nope", "nope", "teams"),
        ("/v3/matches?year=2026&metric=nope", "nope", "matches"),
    ],
)
def test_a_metric_that_is_no_column_answers_400_and_sends_nothing(client, sentry_sent, path, metric, table):
    resp = client.get(path)
    assert resp.status_code == 400
    assert resp.json() == {"detail": f"metric {metric} is not a column of {table}"}
    assert sentry_sent == []


def test_a_metric_that_is_a_column_still_sorts(client):
    resp = client.get("/v3/team_years?year=2026&metric=epa&limit=2")
    assert resp.status_code == 200
    assert [r["team"] for r in resp.json()] == [4414, 254]


@pytest.mark.parametrize(
    "path",
    ["/v3/site/upcoming_matches?elim=bogus", "/v3/site/noteworthy_matches/2026?elim=x"],
)
def test_the_filtered_routes_refuse_an_unknown_elim_with_422(client, sentry_sent, path):
    assert client.get(path).status_code == 422
    assert sentry_sent == []


def _broken(*args, **kwargs):
    raise RuntimeError("the year table cannot be read")


def test_an_exception_in_a_request_answers_500_and_is_one_sentry_issue_per_route_and_cause(
    client, sentry_sent, monkeypatch
):
    monkeypatch.setattr("src.api.year.get_year", _broken)
    first = client.get("/v3/year/2019?x=1")
    second = client.get("/v3/year/2020")
    assert (first.status_code, second.status_code) == (500, 500)
    assert first.json() == {"detail": "Internal Server Error"}
    assert len(sentry_sent) == 2
    a, b = sentry_sent
    # Grouped by the route's pattern and the error's type and function, never by the address.
    assert a["fingerprint"] == b["fingerprint"] == ["api-request", "/v3/year/{year}", "RuntimeError", "_broken"]
    assert a["exception"]["values"][-1]["value"] == (
        "API request failed: /v3/year/{year} — the year table cannot be read"
    )
    assert a["tags"] == {"part": "server", "subject": "/v3/year/{year}"}
    # The request's own path and query string go with the error (F13.3).
    assert a["request"] == {"url": "/v3/year/2019?x=1"}
    assert b["request"] == {"url": "/v3/year/2020"}
    assert a["release"]


def test_a_season_whose_table_index_lacks_a_table_is_a_server_error(client, sentry_sent):
    """The fixture's season 2026 has tables but no ``year`` table: a fault of
    the writer (F1.7), so 500 and Sentry, never a 404."""
    resp = client.get("/v3/year/2026")
    assert resp.status_code == 500
    assert sentry_sent[0]["fingerprint"] == ["api-request", "/v3/year/{year}", "TableMissing", "_source"]
