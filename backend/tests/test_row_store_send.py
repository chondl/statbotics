"""Sending a publish's changed rows (interfaces, sections 5, 6.3 and 6.4), against the
row store's fake: only the rows whose hash changed, deletes of rows gone, batches
bounded and paced table by table, the budget, refusals, the switch, and the last-sent
record."""

import json

import pytest
import requests
from requests.adapters import BaseAdapter

import src.google.storage as storage
from src import failures
from src.row_store import client as rc
from src.row_store import record
from src.row_store import send as sd
from src.row_store.rows import Row, row_hash
from src.row_store.schema import schema
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.slept.append(round(s, 6))
        self.t += s


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setattr(rc, "_sleep", c.sleep)
    monkeypatch.setenv("ROW_STORE_RETRY_S", "1")
    monkeypatch.setenv("ROW_STORE_TIMEOUT_S", "10")
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0.05")
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "500")
    return c


class Recording(BaseAdapter):
    """The fake behind a transport that records each call, takes ``cost`` seconds of
    the clock per call, and answers ``refuse_at`` (call index -> status) instead."""

    def __init__(self, fake, clock, cost=0.0, refuse_at=None):
        self.inner = fake.adapter()
        self.clock = clock
        self.cost = cost
        self.refuse_at = dict(refuse_at or {})
        self.calls = []

    def send(self, request, **kwargs):  # type: ignore[override]
        i = len(self.calls)
        body = json.loads(request.body) if request.body else None
        self.calls.append((request.method, request.path_url, body))
        self.clock.t += self.cost
        if i in self.refuse_at:
            response = requests.Response()
            response.status_code = self.refuse_at[i]
            response._content = b'{"detail":"refused"}'
            response.request = request
            return response
        return self.inner.send(request, **kwargs)

    def close(self):
        return None


def _client(monkeypatch, adapter):
    def session():
        s = requests.Session()
        s.mount(URL, adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    return rc.RowStoreClient(URL, TOKEN)


def _year_row(year, body="{}"):
    cols = {"year": year, "cols": "{}"}
    o = f"{year:04d}\t{year}"
    return Row(k=str(year), ord=o, cols=cols, h=row_hash(o, cols, body), body=body)


def _event_row(key, year=2026, name="x"):
    cols = {c: None for c, _ in schema()["tables"]["events"]["stored"]}
    cols.update({"key": key, "year": year, "name": name})
    o = f"{year:04d}\t{key}"
    body = json.dumps({"key": key, "name": name})
    return Row(k=key, ord=o, cols=cols, h=row_hash(o, cols, body), body=body)


def _tables(n_events, name="x"):
    return {
        "year": {"2026": _year_row(2026)},
        "events": {r.k: r for r in (_event_row(f"2026e{i:04d}", name=name) for i in range(n_events))},
    }


def _nothing(table, year):
    return {}


def _calls(adapter, kind):
    return [c for c in adapter.calls if c[1].endswith(kind)]


def test_a_publish_sends_exactly_the_rows_whose_hash_changed_and_deletes_the_rows_gone(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Recording(fake, clock)
    client = _client(monkeypatch, adapter)
    first = _tables(5)
    r1 = sd.send_season(2026, first, previous=_nothing, client=client, source="cycle-current", budget_s=15)
    assert r1.complete and r1.tables["events"]["upserts"] == 5 and r1.tables["year"]["upserts"] == 1
    previous = {t: {k: h for k, h in r1.acknowledged[t].items()} for t in r1.acknowledged}

    second = _tables(4)
    changed = _event_row("2026e0001", name="renamed")
    second["events"][changed.k] = changed
    adapter.calls.clear()
    r2 = sd.send_season(
        2026, second, previous=lambda t, y: previous.get(t, {}), client=client, source="cycle-current", budget_s=15
    )
    rows_calls = _calls(adapter, "/rows")
    assert [c[2]["table"] for c in rows_calls] == ["events"]
    body = rows_calls[0][2]
    assert [u["k"] for u in body["upserts"]] == ["2026e0001"]
    assert body["deletes"] == ["2026e0004"]
    assert r2.complete and r2.acknowledged["events"] == {"2026e0001": changed.h, "2026e0004": None}
    assert r2.acknowledged["year"] == {}
    assert r2.tables["events"] == {"upserts": 1, "deletes": 1, "rows_written": 2, "batches": 1}
    assert _calls(adapter, "/commit")
    assert fake.stores["main"].in_force == r2.publish
    assert sorted(fake.stores["main"].rows["events"]) == sorted(second["events"])


def test_an_unchanged_season_opens_and_commits_a_publish_with_no_batch(monkeypatch, clock):
    fake = FakeRowStore(TOKEN)
    adapter = Recording(fake, clock)
    client = _client(monkeypatch, adapter)
    tables = _tables(3)
    sent = {t: {k: r.h for k, r in rows.items()} for t, rows in tables.items()}
    result = sd.send_season(2026, tables, previous=lambda t, y: sent[t], client=client, source="tick", budget_s=15)
    assert result.complete and _calls(adapter, "/rows") == []
    assert [c[1] for c in adapter.calls] == ["/_row-store/main/publish", f"/_row-store/main/publish/{result.publish}/commit"]


def test_batches_hold_at_most_row_store_batch_rows_and_go_table_by_table_with_a_pause_after_each(
    monkeypatch, clock
):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "4")
    fake = FakeRowStore(TOKEN)
    adapter = Recording(fake, clock)
    client = _client(monkeypatch, adapter)
    tables = _tables(10)
    # Given out of the interfaces' order: sent in it all the same.
    tables = {"events": tables["events"], "year": tables["year"]}
    previous = {"events": {"2026gone1": "0" * 16, "2026gone2": "0" * 16}}
    result = sd.send_season(
        2026, tables, previous=lambda t, y: previous.get(t, {}), client=client, source="tick", budget_s=None
    )
    rows_calls = _calls(adapter, "/rows")
    assert [c[2]["table"] for c in rows_calls] == ["year", "events", "events", "events"]
    assert [len(c[2]["upserts"]) + len(c[2]["deletes"]) for c in rows_calls] == [1, 4, 4, 4]
    assert clock.slept == [0.05] * 4
    assert result.tables["events"]["batches"] == 3 and result.tables["events"]["deletes"] == 2
    assert sd.TABLE_ORDER == ("year", "events", "team_years", "team_events", "matches", "teams")


def test_a_send_stopped_by_the_budget_commits_what_was_sent_returns_incomplete_and_lists_the_acknowledged_rows(
    monkeypatch, clock
):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "2")
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    fake = FakeRowStore(TOKEN)
    adapter = Recording(fake, clock, cost=2.0)
    client = _client(monkeypatch, adapter)
    tables = _tables(20)
    result = sd.send_season(2026, tables, previous=_nothing, client=client, source="tick", budget_s=15)
    assert not result.complete
    # 2 s a call: the opening, then batches while more than the slowest call is
    # left, then the commit inside the budget.
    assert clock.t - 1000.0 <= 15.0
    assert _calls(adapter, "/commit")
    sent = [u["k"] for c in _calls(adapter, "/rows") for u in c[2]["upserts"]]
    acknowledged = [k for t in result.acknowledged for k in result.acknowledged[t]]
    assert sorted(acknowledged) == sorted(sent) and 0 < len(sent) < 21
    assert fake.stores["main"].in_force == result.publish


def test_a_refusal_raises_with_the_acknowledged_rows_attached(monkeypatch, clock):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "2")
    fake = FakeRowStore(TOKEN)
    # Calls: 0 the opening, 1 and 2 two batches, 3 refused.
    adapter = Recording(fake, clock, refuse_at={3: 400})
    client = _client(monkeypatch, adapter)
    with pytest.raises(rc.RowStoreRefused) as caught:
        sd.send_season(2026, _tables(9), previous=_nothing, client=client, source="tick", budget_s=15)
    result = caught.value.result
    assert caught.value.table == "events"
    assert not result.complete and result.publish == 1
    acknowledged = {k for t in result.acknowledged for k in result.acknowledged[t]}
    assert acknowledged == {"2026", "2026e0000", "2026e0001"}
    assert _calls(adapter, "/commit") == []


# --- publish_rows: the switch and the last-sent record ---------------------------


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


def test_with_row_store_send_0_nothing_is_sent_and_nothing_recorded(monkeypatch, gcs, failures_seen):
    monkeypatch.setenv("ROW_STORE_SEND", "0")

    def refuse():
        raise AssertionError("a session was made")

    monkeypatch.setattr(rc, "new_session", refuse)
    with failures.run("cycle-current", long=True) as run:
        sd.publish_rows(2026, None, None)  # type: ignore[arg-type]
    assert [n for n, _ in gcs.writes if n.startswith("state/row_store")] == []
    assert not run.failed and [s for s in failures_seen if s[1] != "start"] == []


def test_the_last_sent_record_takes_every_acknowledged_row_by_generation_no_store(gcs):
    assert record.record_key("main", "events", 2026) == "state/row_store/main/2026/events.json"
    assert record.record_key("main", "teams", None) == "state/row_store/main/teams.json"
    assert record.read_record("main", "events", 2026) == {}
    record.update_record("main", "events", 2026, 3, {"a": "1" * 16, "b": "2" * 16})
    record.update_record("main", "events", 2026, 4, {"a": None, "c": "3" * 16})
    assert record.read_record("main", "events", 2026) == {"b": "2" * 16, "c": "3" * 16}
    stored = json.loads(gcs.objects["state/row_store/main/2026/events.json"])
    assert stored == {"schema": 1, "publish": 4, "rows": {"b": "2" * 16, "c": "3" * 16}}
    assert {cc for n, cc in gcs.writes if n.startswith("state/row_store")} == {"no-store"}
    # Another store keeps its own record.
    assert record.read_record("replay", "events", 2026) == {}


def test_the_record_keeps_input_digests_beside_the_hashes_they_were_built_with(gcs):
    held = record.read_held("main", "events", 2026)
    assert held.rows == {} and held.inputs == {}
    record.update_record("main", "events", 2026, 3, {"a": "1" * 16, "b": "2" * 16}, held, {"a": "da:v1", "b": "db:v1"})
    held = record.read_held("main", "events", 2026)
    assert held.rows == {"a": "1" * 16, "b": "2" * 16} and held.inputs == {"a": "da:v1", "b": "db:v1"}
    # A row sent again without its digest settled loses the digest; a deleted row too;
    # a row built whose hash the record holds already gains its new one.
    record.update_record("main", "events", 2026, 4, {"a": "3" * 16, "b": None}, held, {})
    held = record.read_held("main", "events", 2026)
    assert held.rows == {"a": "3" * 16} and held.inputs == {}
    record.update_record("main", "events", 2026, 5, {}, held, {"a": "da:v2"})
    assert record.read_held("main", "events", 2026).inputs == {"a": "da:v2"}
    assert record.read_record("main", "events", 2026) == {"a": "3" * 16}
    # Nothing to take in: no write.
    writes = len(gcs.writes)
    record.update_record("main", "events", 2026, 6, {}, record.read_held("main", "events", 2026), {"a": "da:v2"})
    assert len(gcs.writes) == writes


def test_the_ledger_of_what_is_owed_reads_empty_when_absent_and_refuses_another_shape(gcs):
    assert record.read_owed("main") == {}
    record.write_owed("main", {"2019": {"since": 1.0, "rows": 3, "changed": 1}})
    assert record.read_owed("main") == {"2019": {"since": 1.0, "rows": 3, "changed": 1}}
    gcs.objects["state/row_store/replay/owed.json"] = json.dumps({"schema": 1, "owed": {"2019": {"rows": 3}}}).encode()
    with pytest.raises(record.RecordUnavailable):
        record.read_owed("replay")


def test_the_last_sent_record_replaced_with_every_row_by_the_fill(gcs):
    record.update_record("main", "events", 2026, 3, {"a": "1" * 16})
    record.replace_record("main", "events", 2026, 7, {"z": "9" * 16})
    assert record.read_record("main", "events", 2026) == {"z": "9" * 16}
