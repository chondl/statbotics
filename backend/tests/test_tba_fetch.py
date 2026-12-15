"""Fetch-layer hygiene tests (TBA cache design §3 items 1, 2, 4, 5), and
TBA's answers read for what they say (requirements F2.1 to F2.3, F5.5).

Covers: per-request conditional headers, the check_year_partial alliances
ETag lookup, the TBA_CACHE_DIR env var, dump_cache OSError logging, each
kind of answer, and what an outage, a refusal or an unreadable ranking row
does to a cycle and to the viability probe.
"""

import importlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import src.data.tba as data_tba
import src.tba.main as tba_main
import src.tba.read_tba as read_tba
from src import failures
from src.data.utils import create_objs
from src.db.models import ETag
from src.tba.utils import dump_cache
from src.types.enums import EventStatus
from tests.fake_tba import FakeTBA, load, rec, response


class FakeResponse:
    def __init__(self, status_code, json_data=None, headers=None):
        self.status_code = status_code
        self._json = json_data
        self.headers = headers or {}
        self.content = json.dumps(json_data).encode()

    def json(self):
        return self._json


class FakeSession:
    """Captures per-call headers and mimics requests.Session.get."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, headers=None, **kwargs):
        self.calls.append((url, dict(headers or {})))
        return self.responses.pop(0)


"""
1. Per-request conditional headers
"""


def test_etag_not_leaked_to_later_requests(monkeypatch):
    fake = FakeSession(
        [
            FakeResponse(304),
            FakeResponse(200, json_data={"a": 1}, headers={"ETag": 'W/"new"'}),
        ]
    )
    monkeypatch.setattr(tba_main, "session", fake)

    # First call: conditional GET that 304s.
    data, etag = tba_main._get_tba("event/2026iri/matches", etag='W/"old"')
    assert data is True and etag == 'W/"old"'
    assert fake.calls[0][1].get("If-None-Match") == 'W/"old"'

    # Second call with etag=None must NOT carry If-None-Match.
    data, etag = tba_main._get_tba("events/2026", etag=None)
    assert data == {"a": 1} and etag == 'W/"new"'
    assert "If-None-Match" not in fake.calls[1][1]

    # And the shared session's own headers must never be mutated.
    assert "If-None-Match" not in fake.headers


"""
2. check_year_partial alliances ETag lookup
"""


def _mk_event(key):
    today = datetime.now()
    return SimpleNamespace(
        key=key,
        time=0,
        status=EventStatus.ONGOING,
        start_date=(today - timedelta(days=1)).strftime("%Y-%m-%d"),
        end_date=(today + timedelta(days=1)).strftime("%Y-%m-%d"),
        qual_matches=10,
        current_match=10,
    )


def test_check_year_partial_alliances_uses_alliances_etag(monkeypatch):
    key = "2026iri"
    etags = [
        ETag(2026, "2026/events", "E-events"),
        ETag(2026, key + "/matches", "E-matches"),
        ETag(2026, key + "/rankings", "E-rankings"),
        ETag(2026, key + "/alliances", "E-alliances"),
    ]
    seen = {}

    def fake_events(year, etag=None, cache=True):
        seen["events"] = etag
        return [], etag

    def fake_matches(year, event, time, etag=None, cache=True):
        seen["matches"] = etag
        return [], etag

    def fake_rankings(event, etag=None, cache=True):
        seen["rankings"] = etag
        return {}, etag

    def fake_alliances(event, etag=None, cache=True):
        seen["alliances"] = etag
        return ({}, {}), etag

    monkeypatch.setattr(data_tba, "get_events_tba", fake_events)
    monkeypatch.setattr(data_tba, "get_event_matches_tba", fake_matches)
    monkeypatch.setattr(data_tba, "get_event_rankings_tba", fake_rankings)
    monkeypatch.setattr(data_tba, "get_event_alliances_tba", fake_alliances)
    # Hermetic: the dropped-offseason candidate sweep would read real cache
    # state / hit TBA.
    monkeypatch.setattr(data_tba, "get_raw_offseason_events_tba", lambda year: [])

    changed = data_tba.check_year_partial(2026, [_mk_event(key)], etags)

    assert changed is False  # all ETags matched
    assert seen["events"] == "E-events"
    assert seen["matches"] == "E-matches"
    assert seen["rankings"] == "E-rankings"
    assert seen["alliances"] == "E-alliances"


"""
3. TBA_CACHE_DIR env var
"""


def test_cache_dir_env_var_honored(tmp_path, monkeypatch):
    monkeypatch.setenv("TBA_CACHE_DIR", str(tmp_path))
    importlib.reload(tba_main)
    try:
        monkeypatch.setattr(
            tba_main, "_get_tba", lambda url, etag=None: ({"x": 1}, 'W/"e"')
        )
        data, _ = tba_main.get_tba("events/2026", cache=True)
        assert data == {"x": 1}
        assert (tmp_path / "events" / "2026" / "data.p").exists()

        # Second call must be served from the cache, not the network.
        def boom(url, etag=None):
            raise AssertionError("network hit on cache hit")

        monkeypatch.setattr(tba_main, "_get_tba", boom)
        data, etag = tba_main.get_tba("events/2026", cache=True)
        assert data == {"x": 1} and etag is None
    finally:
        monkeypatch.delenv("TBA_CACHE_DIR")
        importlib.reload(tba_main)


"""
4. dump_cache logs OSError
"""


def test_dump_cache_logs_oserror(tmp_path, capsys):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    bad_path = str(blocker / "sub")

    assert dump_cache(bad_path, {"x": 1}) is False  # must not raise

    out = capsys.readouterr().out
    assert bad_path in out


"""
5. Each answer read for what it says (F2)
"""


@pytest.mark.parametrize(
    "status, fault",
    [
        (500, "TBAUnavailable"),
        (503, "TBAUnavailable"),
        (429, "TBALimited"),
        (401, "TBARejected"),
        (403, "TBARejected"),
        (400, "TBAUnreadable"),
        (302, "TBAUnreadable"),
    ],
)
def test_each_answer_is_read_for_what_it_says(status, fault):
    # By name: test_cache_dir_env_var_honored reloads the module.
    with pytest.raises(getattr(tba_main, fault)):
        tba_main.read_answer("events/2027", response(status, b"{}"))


def test_data_a_304_and_no_such_thing_are_answers():
    ok = response(200, b"[1]", {"ETag": 'W/"a"'})
    assert tba_main.read_answer("events/2027", ok) == ([1], 'W/"a"')
    assert tba_main.read_answer("events/2027", response(304), 'W/"a"') == (True, 'W/"a"')
    assert tba_main.read_answer("events/2027", response(404)) == (False, None)
    with pytest.raises(tba_main.TBAUnreadable):
        tba_main.read_answer("events/2027", response(200, b"<html>"))


def test_a_request_with_no_answer_is_an_outage(monkeypatch):
    class Silent:
        headers: dict = {}

        def get(self, url, headers=None, timeout=None):
            assert timeout == tba_main.TIMEOUT_S
            raise requests.Timeout("read timed out")

    monkeypatch.setattr(tba_main, "session", Silent())
    with pytest.raises(tba_main.TBAUnavailable):
        tba_main._get_tba("events/2027")


def test_a_reader_finds_the_run_open_on_its_thread_and_none_outside_one(failures_seen):
    """The seam between the TBA readers and the failure record: ``open_run``
    asks ``failures.in_run()``; ``failures.current()`` raises outside a run."""
    with pytest.raises(RuntimeError):
        failures.current()
    assert tba_main.open_run() is None
    with failures.run("job-team-refresh") as run:
        assert tba_main.open_run() is run
        tba_main.clear_unreadable("2027casf")
    assert ("job-team-refresh", "clear", "tba-unreadable", "2027casf") in failures_seen


def test_no_tba_key_in_the_backend_s_source():
    src = Path(__file__).resolve().parents[1] / "src"
    literal = re.compile(r"""["'][A-Za-z0-9]{64}["']""")
    found = [
        str(p.relative_to(src))
        for p in src.rglob("*.py")
        if literal.search(p.read_text(encoding="utf-8"))
    ]
    assert found == []


"""
6. What an outage, a refusal or an unreadable row does to a cycle
"""

ISIOS_LIVE = datetime(2026, 12, 8, 1, 30)
RANKINGS = "event/2026isios/rankings"


def _freeze(monkeypatch, when):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return when

    monkeypatch.setattr(read_tba, "datetime", Frozen)
    monkeypatch.setattr(data_tba, "datetime", Frozen)


@pytest.fixture
def isios(monkeypatch, tmp_path, trailing_open):
    """2026isios during its qualifications, read by partial cycles."""
    _freeze(monkeypatch, ISIOS_LIVE)
    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.answer("events/2026", [e for e in load("events/2026") if e["key"] == "2026isios"])
    quals = rec("2026isios", "matches-simple-20261208T011101")
    teams = sorted({t for m in quals for s in ("red", "blue") for t in m["alliances"][s]["team_keys"]})
    fake.answer("event/2026isios/teams/simple", [{"key": t} for t in teams])
    fake.answer("event/2026isios/matches", quals)
    fake.answer(RANKINGS, rec("2026isios", "rankings-20261208T012324"))
    fake.answer("event/2026isios/alliances", None)
    return fake


def _cycle(objs, teams):
    with failures.run("cycle-current", long=True) as run:
        new_teams, objs = data_tba.process_year(2026, teams, objs, partial=True, cache=False)
    teams.extend(new_teams)
    return objs, run


def _ranks(objs):
    return {te.team: te.rank for te in objs[3].values() if te.event == "2026isios"}


def test_an_outage_keeps_the_stored_rankings(isios, failures_seen):
    teams: list = []
    objs, _ = _cycle(create_objs(2026), teams)
    before = _ranks(objs)
    assert before and all(r is not None for r in before.values())

    isios.status(RANKINGS, 503)
    objs, run = _cycle(objs, teams)
    assert _ranks(objs) == before
    assert ("cycle-current", "note", "tba-unavailable", "2026isios") in failures_seen
    assert run.failed is False

    isios.timeout(RANKINGS)
    objs, _ = _cycle(objs, teams)
    assert _ranks(objs) == before


@pytest.mark.parametrize("code", [401, 403])
def test_a_401_or_403_is_tba_rejected(isios, failures_seen, code):
    teams: list = []
    objs, _ = _cycle(create_objs(2026), teams)
    before = (dict(objs[2]), _ranks(objs))

    for path in ("events/2026", "event/2026isios/matches", RANKINGS, "event/2026isios/alliances"):
        isios.status(path, code)
    objs, run = _cycle(objs, teams)
    assert run.failed is True
    assert ("cycle-current", "fail", "tba-rejected", None) in failures_seen
    assert (dict(objs[2]), _ranks(objs)) == before  # nothing dropped


def test_an_unidentifiable_ranking_row_is_a_failure(isios, failures_seen, private):
    answer = rec("2026isios", "rankings-20261208T012324")
    answer["rankings"][3]["team_key"] = "frc??"
    del answer["rankings"][5]["team_key"]
    isios.answer(RANKINGS, answer)
    teams: list = []
    objs, run = _cycle(create_objs(2026), teams)

    ranks = _ranks(objs)
    good = [r for i, r in enumerate(answer["rankings"]) if i not in (3, 5)]
    assert all(ranks[int(r["team_key"][3:])] == r["rank"] for r in good)
    assert ("cycle-current", "fail", "tba-unreadable", "2026isios") in failures_seen
    assert run.failed is True
    assert [k for k, _ in private.list("evidence/tba/") if "/event/2026isios/rankings." in k]


def test_an_outage_leaves_the_viability_probe_without_a_result(
    monkeypatch, tmp_path, failures_seen
):
    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.timeout("event/2026wvx/teams/simple")
    with failures.run("tick"):
        assert read_tba.probe_offseason_event("2026wvx") is None
    assert ("tick", "note", "tba-unavailable", "2026wvx") in failures_seen

    # The gate takes no result as no change: it neither fires nor drops it.
    today = datetime.now()
    candidate = {
        "key": "2026wvx",
        "start_date": today.strftime("%Y-%m-%d"),
        "end_date": (today + timedelta(days=1)).strftime("%Y-%m-%d"),
    }
    monkeypatch.setattr(data_tba, "get_events_tba", lambda year, etag=None, cache=True: ([], etag))
    monkeypatch.setattr(data_tba, "get_raw_offseason_events_tba", lambda year: [candidate])
    fake.status("event/2026wvx/teams/simple", 429)
    with failures.run("tick"):
        assert data_tba.check_year_partial(2026, [], []) is False
    assert ("tick", "note", "tba-limited", "2026wvx") in failures_seen

    # An unreadable answer leaves the event unjudged too, as a failure.
    fake.status("event/2026wvx/teams/simple", 418, b'{"x": 1}')
    with failures.run("tick") as run:
        assert read_tba.probe_offseason_event("2026wvx") is None
    assert run.failed is True
