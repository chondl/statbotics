"""The check after a publish (interfaces, sections 5 and 6.3): the row store's count
and checksum of each table the publish sent, against the rows the pipeline built."""

import json

import pytest
import requests

from src import failures
from src.row_store import client as rc
from src.row_store import send as sd
from src.row_store.rows import Row, row_hash
from tests.fake_row_store import FakeRowStore

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.setattr(rc, "_sleep", lambda s: None)
    fake = FakeRowStore(TOKEN)

    def session():
        s = requests.Session()
        s.mount(URL, fake.adapter())
        return s

    monkeypatch.setattr(rc, "new_session", session)
    return fake


def _team_row(team, name="x"):
    cols = {c: None for c in ("team", "name", "country", "state", "rookie_year", "district", "active",
                              "last_active_year", "wins", "losses", "ties", "count", "winrate", "city",
                              "postal_code", "ca_half", "norm_epa", "norm_epa_recent", "norm_epa_mean",
                              "norm_epa_max")}
    cols.update({"team": team, "name": name})
    body = json.dumps({"team": team, "name": name})
    return Row(k=str(team), ord=str(team), cols=cols, h=row_hash(str(team), cols, body), body=body)


def _year_row(year):
    cols = {"year": year, "cols": "{}"}
    o = f"{year:04d}\t{year}"
    return Row(k=str(year), ord=o, cols=cols, h=row_hash(o, cols, "{}"), body="{}")


def _sent(store):
    tables = {"year": {"2026": _year_row(2026)}, "teams": {r.k: r for r in (_team_row(254), _team_row(604))}}
    client = rc.RowStoreClient(URL, TOKEN)
    sd.send_season(2026, tables, previous=lambda t, y: {}, client=client, source="tick", budget_s=None)
    return tables, client


def test_a_check_that_agrees_records_nothing(store, failures_seen):
    tables, client = _sent(store)
    with failures.run("cycle-current", long=True) as run:
        assert sd.check_season(2026, sd.hashes(tables), client) == []
    assert not run.failed and run.figures["row_store_checked"] == 2
    assert [s for s in failures_seen if s[1] != "start"] == []


def test_a_differing_count_or_checksum_records_row_store_differs(store, failures_seen):
    tables, client = _sent(store)
    with failures.run("cycle-current", long=True) as run:
        # A row the row store does not hold: the count differs.
        tables["teams"]["1678"] = _team_row(1678)
        assert sd.check_season(2026, sd.hashes(tables), client) == ["teams"]
        # The same count, one row's hash not the one sent: the checksum differs.
        del tables["teams"]["1678"]
        tables["teams"]["604"] = _team_row(604, name="renamed")
        tables["year"]["2026"] = _year_row(2026)
        assert sd.check_season(2026, sd.hashes(tables), client) == ["teams"]
    assert failures_seen.count(("cycle-current", "fail", "row-store-differs", "row_store/teams")) == 2
    assert run.failed and run.figures["row_store_differs"] == 2 and run.figures["row_store_checked"] == 4


def test_an_incomplete_send_runs_no_check(store, monkeypatch, failures_seen):
    tables = {"year": {"2026": _year_row(2026)}}
    checked = []
    monkeypatch.setattr(sd, "check_season", lambda *a: checked.append(a) or [])
    monkeypatch.setenv("ROW_STORE_URL", URL)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setattr(sd, "_table_names", lambda teams, only: ["year"])
    monkeypatch.setattr(sd, "plan_publish", lambda year, objs, teams, names, held, built=None: sd.prebuilt(tables))
    monkeypatch.setattr(sd, "_index_generation", lambda: None)
    monkeypatch.setattr(
        sd.record, "read_held", lambda store_name, table, year: sd.record.Held({}, {})
    )
    monkeypatch.setattr(sd, "record_owed", lambda *a: None)
    monkeypatch.setattr(sd.record, "update_record", lambda *a: None)

    def stopped(*a, **k):
        return sd.SendResult(tables={"year": {"upserts": 0, "deletes": 0, "rows_written": 0, "batches": 0}},
                             acknowledged={"year": {}}, settled={"year": {}}, complete=False, publish=1,
                             stopped_at="year")

    monkeypatch.setattr(sd, "send_plan", stopped)
    with failures.run("cycle-current", long=True):
        sd.publish_rows(2026, None, None)  # type: ignore[arg-type]
    assert checked == []
    assert ("cycle-current", "note", "row-store-behind", "row_store/year/2026") in failures_seen

    monkeypatch.setattr(
        sd, "send_plan",
        lambda *a, **k: sd.SendResult(tables={}, acknowledged={}, built={"year": {"2026": tables["year"]["2026"].h}},
                                      complete=True, publish=2),
    )
    with failures.run("cycle-current", long=True):
        sd.publish_rows(2026, None, None)  # type: ignore[arg-type]
    assert len(checked) == 1
