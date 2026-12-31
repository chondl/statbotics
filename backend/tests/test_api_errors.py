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


def _swept_routes():
    """Every route a caller can ask with a number or a text, with a value for each
    path parameter that names nothing the fixture holds. The pipeline's own routes under
    ``/v3/data`` (bar the failure check) start work and take only flags; they are left
    out. A new route is swept without being named here."""
    from fastapi.routing import APIRoute

    filler = {int: "1", str: "x"}
    for route in main.app.routes:
        if not isinstance(route, APIRoute) or (
            route.path.startswith("/v3/data/") and route.path != "/v3/data/failures"
        ):
            continue
        d = route.dependant
        path = route.path
        for p in d.path_params:
            path = path.replace("{" + p.name + "}", filler[p.field_info.annotation])
        for kind, params in (("path", d.path_params), ("query", d.query_params)):
            for p in params:
                base = getattr(p.field_info.annotation, "__args__", (p.field_info.annotation,))[0]
                if base in (int, str):
                    yield route.path, path, kind, p.name, base


# Numbers no table holds and SQL cannot take (past a 64-bit integer at either end,
# past DuckDB's 128-bit integers, below zero), and a text with the characters a query
# string can carry into SQL. A path number past a signed 128-bit integer once answered
# 500 (Sentry STATBOTICS-SERVER-T, -V, -W, -Z; the synthetic test's `path-integer-too-large`).
_BAD_INTS = [
    "-1",
    "0",
    str(2**31),
    str(2**63),
    str(2**64),
    str(-(2**63) - 1),
    str(2**127),
    str(2**128),
    str(-(2**127) - 1),
    str(10**60),
]
_BAD_STRS = ["'; select 1 --", "%_\\\"", "x" * 5000]


def _sweep_cases():
    for pattern, path, kind, name, base in _swept_routes():
        for value in _BAD_INTS if base is int else _BAD_STRS:
            if kind == "path":
                url = pattern
                for seg in pattern.split("/"):
                    if seg.startswith("{"):
                        url = url.replace(seg, value if seg == "{" + name + "}" else "1")
            else:
                url = f"{path}?{name}={value}"
            yield pytest.param(url, id=f"{pattern} {name}={value[:20]}")


@pytest.fixture
def with_year_table(parquet):  # noqa: F811 - the fixture above
    """The fixture's season with its ``year`` table too, so ``/v3/years`` reads SQL."""
    from src.db.models import Year
    from src.db.models.year import YearORM
    from tests.test_district_halves_filter import _write

    _write(parquet, 2026, "year", [Year(year=2026)], YearORM)


@pytest.mark.parametrize("url", list(_sweep_cases()))
def test_no_parameter_value_a_caller_can_send_is_a_server_error(
    client, with_year_table, sentry_sent, url
):
    """A request that is itself wrong (a number out of every table's range, an offset
    past what SQL takes, a negative limit, a text with SQL's characters) answers a
    client error and sends nothing to Sentry. The bounds live in one place
    (``src/api/query.py``)."""
    resp = client.get(url)
    assert resp.status_code < 500, resp.text[:300]
    assert sentry_sent == []


@pytest.mark.parametrize(
    "path, detail",
    [
        (f"/v3/team/{2**127}", f"Team {2**127} not found"),
        (f"/v3/year/{2**128}", f"Year {2**128} not found"),
        (f"/v3/team_year/{2**127}/2026", f"Team year {2**127} 2026 not found"),
        (f"/v3/team_year/254/{2**128}", f"Team year 254 {2**128} not found"),
        (f"/v3/team_event/{2**128}/2026txhou", f"Team event {2**128} 2026txhou not found"),
        (f"/v3/team/{-(2**127) - 1}", f"Team {-(2**127) - 1} not found"),
    ],
)
def test_a_path_number_no_column_can_hold_names_nothing_and_answers_404(
    client, sentry_sent, path, detail
):
    """A path number past a 64-bit integer names no row, as any other number no row has:
    404 with the route's not-found body, the API Worker's answer for it too."""
    resp = client.get(path)
    assert (resp.status_code, resp.json()) == (404, {"detail": detail})
    assert sentry_sent == []


@pytest.mark.parametrize(
    "url, name",
    [
        ("/v3/events?offset=9223372036854775808", "offset"),
        ("/v3/site/upcoming_matches?limit=-1", "limit"),
        ("/v3/site/upcoming_matches?limit=100000", "limit"),
        ("/v3/site/upcoming_matches?minutes=-2", "minutes"),
        ("/v3/teams?offset=1000000001", "offset"),
        ("/v3/site/noteworthy_matches/2026?week=10", "week"),  # 9 is offseason
    ],
)
def test_a_number_out_of_range_answers_422_naming_the_parameter(client, sentry_sent, url, name):
    resp = client.get(url)
    assert resp.status_code == 422
    (error,) = resp.json()["detail"]
    assert error["loc"][-1] == name and error["msg"]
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
