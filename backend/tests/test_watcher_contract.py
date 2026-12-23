"""The watcher's half of its contracts with the starter and with the row store's holder
check (``tests/data/watcher_grant_contract.json``, ``tests/data/row_store_holder_contract.json``;
the other halves are ``watcher-starter/test/contract.test.ts`` and
``api-worker/test/row_store/holder_contract.test.ts``).

What these show that no test of one side can: the watcher's client sends exactly the
requests the starter and the row store are held to answer, and reads exactly the answers
they are held to give, so a route, body, status or shape changed on one side alone fails a
contained test on that side."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src import failures, settings
from src.google import site_store
from src.row_store import record
from src.row_store.rows import Row
from src.row_store.schema import version as schema_version
from src.watcher import asking, server
from src.watcher.config import GRANT_STARTER
from src.watcher.grant import Grant, report_nightly
from src.watcher.rows import HolderClient, HolderOlder, Rows

DATA = Path(__file__).parent / "data"
GRANT = json.loads((DATA / "watcher_grant_contract.json").read_text())
HOLDER = json.loads((DATA / "row_store_holder_contract.json").read_text())


def _ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def test_the_grant_client_sends_and_reads_as_written():
    """The client's take, renew and purge, in the contract's order: each request as
    written, each answer read to the outcome it means (a 409 renewal loses the right)."""
    exchanges = [x for x in GRANT["watcher_to_grant"]["exchanges"] if x["client"] is not None]
    pending = list(exchanges)

    def post(path, body):
        x = pending.pop(0)
        assert (path, body) == (x["path"], x["body"])
        return x["status"], x["answer"]

    wall = [_ms(GRANT["watcher_to_grant"]["start"])]
    grant = Grant(GRANT["watcher_instance"], post=post, now_ms=lambda: wall[0])
    for x in exchanges:
        wall[0] += x["advance_ms"]
        if x["client"] == "take":
            assert grant.take() is True
            assert (grant.holder(), grant.right.until_ms) == (x["answer"]["holder"], x["answer"]["until_ms"])
            assert grant.held()
        elif x["client"] == "renew":
            assert grant.renew() is (x["status"] == 200)
            assert grant.held() is (x["status"] == 200)
        elif x["client"] == "purge":
            data_url = GRANT["container_env"]["WATCHER_DATA_URL"]
            # The addresses as the watcher's files build them (files.Files: the index, then
            # each live copy written), at the data address the grant gives the container.
            urls = [f"{data_url}/{site_store.INDEX_KEY}"] + [f"{data_url}/{site_store.live_key(p)}" for p in x["live_paths"]]
            assert urls == x["body"]["urls"]
            assert grant.purge(urls) == 200
    assert pending == []


def test_the_nightly_report_sends_as_written():
    sent = []
    exchanges = [x for x in GRANT["nightly_to_grant"]["exchanges"] if x["client"] == "report_nightly"]

    def post(path, body):
        sent.append((path, body))
        x = exchanges[len(sent) - 1]
        return x["status"], x["answer"]

    changed = exchanges[0]["body"]["paths"]
    report_nightly(GRANT["nightly_to_grant"]["differs"], changed, post=post)
    assert sent == [(x["path"], x["body"]) for x in exchanges]


class _Watcher:
    ready = True

    def stop(self):
        pass

    def resync(self):
        pass

    def changed_paths(self, paths):
        self.paths = paths

    def freeze(self):
        return "watcher/2026/frozen.json.zst"


class _Calls(server.Calls):
    def put(self, work):
        from concurrent.futures import Future

        done = Future()
        done.set_result(work())
        return done


def test_the_watcher_answers_the_grants_calls_as_written():
    for call in GRANT["grant_to_container"]:
        body = b"" if call["body"] is None else json.dumps(call["body"]).encode()
        status, _ = server.answer(_Watcher(), _Calls(), call["method"], call["path"], body)
        assert status == call["status"], call


def test_the_container_settings_are_the_ones_the_watcher_reads(monkeypatch):
    for name, value in GRANT["container_env"].items():
        monkeypatch.setenv(name, value)
    assert settings.required("WATCHER_GRANT") == GRANT_STARTER
    assert settings.required("WATCHER_INSTANCE") == GRANT["watcher_instance"]
    assert settings.required("WATCHER_DATA_URL") == f"https://{GRANT['data_address']}"


def test_the_calendar_is_read_as_written(private):
    """The failure check takes the calendar the grant writes, and its watch windows are the
    watcher's own (``asking.watch_window``) for the same events."""
    c = GRANT["calendar"]
    windows = sorted(w for w in (asking.watch_window(e) for e in c["events"]) if w is not None)
    assert [list(w) for w in windows] == c["body"]["watch_windows"]
    assert failures._parse_calendar(json.dumps(c["body"]).encode())["watch_windows"] == c["body"]["watch_windows"]
    assert c["key"] == failures.CALENDAR_KEY


def test_the_watch_windows_are_judged_on_the_calendar_clock(private, monkeypatch):
    """The grant's windows are calendar times: under a clock plan the failure check judges
    the wall time's rehearsal time against them, so a rehearsal's watcher is judged late on
    the rehearsal's watch day, and not by the wall's date."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")  # where the starter runs a watcher
    c = GRANT["calendar"]
    private.put(failures.CALENDAR_KEY, json.dumps(c["body"]).encode(), site_store.PRIVATE_CACHE, "application/json")
    wall = datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)
    at = [wall]
    monkeypatch.setattr(failures, "now", lambda: at[0])
    plan = {"start_wall": "2026-12-23T00:00:00Z", "segments": [{"from": "2026-03-21T17:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1}]}
    late = lambda: [i.reason for i in failures.verdict(at[0]).failing if i.source == "watcher"]  # noqa: E731
    with failures.run("watcher", long=True) as run:
        run.checkpoint()
        at[0] = wall.replace(minute=5)
        monkeypatch.delenv("CLOCK_PLAN", raising=False)
        assert late() == []  # the wall's 2026-12-23 is no watch day
        monkeypatch.setenv("CLOCK_PLAN", json.dumps(plan))
        assert late() == ["late"]  # its rehearsal time, 2026-03-21 18:05, is
        run.checkpoint()


def test_the_starter_record_is_read_as_written(private, monkeypatch):
    """The source ``starter``'s record parses as every source's does, and its failure
    counts at the failure check while it is visible."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")  # where the starter runs a watcher
    r = GRANT["starter_record"]
    assert r["key"] == failures._key("starter")
    private.put(r["key"], json.dumps(r["body"]).encode(), site_store.PRIVATE_CACHE, "application/json")
    failures._parse_record(json.dumps(r["body"]).encode(), "starter")
    at = datetime(2026, 3, 21, 18, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(failures, "now", lambda: at)
    starter = [(i.reason, i.kind, i.subject) for i in failures.verdict(at).failing if i.source == "starter"]
    assert starter == [("failed", "purge-failed", "purge")]


class _Answer:
    def __init__(self, status, body):
        self.status_code = status
        self.text = json.dumps(body)

    def json(self):
        return json.loads(self.text)


class _Session:
    def __init__(self, status, body):
        self.answer = _Answer(status, body)
        self.sent = []

    def request(self, method, url, data=None, headers=None, timeout=None):
        self.sent.append((method, url, json.loads(data)))
        return self.answer


def _client(holder, status, answer):
    c = HolderClient("http://row-store.test", "token-for-tests", lambda: holder)
    c._session = _Session(status, answer)
    return c


def test_the_publish_openings_are_sent_and_read_as_written():
    for o in HOLDER["openings"]:
        body = {**o["body"], "schema": schema_version()}
        meta = {k: v for k, v in body.items() if k not in ("source", "holder")}
        c = _client(o["holder"], o["status"], o.get("answer", {"publish": 1, "in_force": 0}))
        if o["client"] == "lease-lost":
            with pytest.raises(HolderOlder):
                c.begin("watcher", meta)
        else:
            assert c.begin("watcher", meta) == 1
        assert c._session.sent == [("POST", "http://row-store.test/_row-store/main/publish", body)]


def test_an_older_holder_refused_is_lease_lost(failures_seen):
    """The row store's refusal of an older holder stops the watcher's writes as
    ``watcher-lease-lost``, not as a row store failure retried next cycle."""
    o = next(o for o in HOLDER["openings"] if o["client"] == "lease-lost")
    rows = Rows(_client(o["holder"], o["status"], o["answer"]))
    rows.written[(2026, "year")] = record.Held({}, {})
    rows.planned[(2026, "year")] = record.Held({}, {})
    row = Row(k="2026", ord="0", cols={}, h="h1", body="{}")
    with failures.run("watcher", long=True):
        rows._publish(2026, {"year": {"2026": (row, "d:v:g")}})
    assert rows.lost
    assert ("watcher", "fail", "watcher-lease-lost", "row_store/holder") in failures_seen
    assert not [f for f in failures_seen if f[2] == "row-store-failed"]
