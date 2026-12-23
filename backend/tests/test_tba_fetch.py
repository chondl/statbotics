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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import src.data.tba as data_tba
import src.tba.main as tba_main
import src.tba.read_tba as read_tba
from src import clock, failures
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


def test_tba_url_names_every_read(monkeypatch):
    """The setting TBA_URL is the address every TBA read starts with: unset, TBA's own;
    set (the match-day rehearsal's stand-in), every read goes there. `_get_tba` is the one
    place that asks TBA, and no other source file names TBA's API address."""
    stand_in = "https://stand-in.example/api/v3/"
    try:
        monkeypatch.delenv("TBA_URL", raising=False)
        importlib.reload(tba_main)
        assert tba_main.read_prefix == "https://www.thebluealliance.com/api/v3/"
        monkeypatch.setenv("TBA_URL", stand_in)
        importlib.reload(tba_main)
        fake = FakeSession([FakeResponse(200, json_data=[]), FakeResponse(304)])
        monkeypatch.setattr(tba_main, "session", fake)
        tba_main._get_tba("events/2026")
        tba_main._get_tba("event/2026txhou/matches", etag='W/"a"')
        assert [url for url, _ in fake.calls] == [
            stand_in + "events/2026",
            stand_in + "event/2026txhou/matches",
        ]
    finally:
        monkeypatch.delenv("TBA_URL", raising=False)
        importlib.reload(tba_main)
    src = Path(__file__).resolve().parents[1] / "src"
    naming = [
        str(p.relative_to(src))
        for p in src.rglob("*.py")
        if "thebluealliance.com/api" in p.read_text(encoding="utf-8")
    ]
    assert naming == ["settings.py"]
    readers = [
        str(p.relative_to(src))
        for p in src.rglob("*.py")
        if re.search(r"\bsession\.get\(", p.read_text(encoding="utf-8"))
    ]
    assert readers == ["tba/main.py"]
    # The prefix is named by the reader and by the match-day watcher's season
    # (`watcher/season.py`), which mounts its held answers on the reader's session at that
    # prefix and asks TBA nothing itself: a path it does not hold goes on to the session's
    # own transport, from the request `ask` built.
    prefixed = sorted(
        str(p.relative_to(src)) for p in src.rglob("*.py") if re.search(r"\bread_prefix\b", p.read_text(encoding="utf-8"))
    )
    assert prefixed == ["tba/main.py", "watcher/season.py"]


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


@pytest.mark.parametrize(
    "raised, cause",
    [
        (requests.ReadTimeout("read timed out"), "slow-answer"),
        (requests.ConnectTimeout("connect timed out"), "connection"),
        (requests.ConnectionError("name or service not known"), "connection"),
        (requests.exceptions.ChunkedEncodingError("broken"), "ChunkedEncodingError"),
    ],
)
def test_an_outage_s_note_line_gives_its_cause_and_the_time_taken(monkeypatch, sentry_sent, raised, cause):
    """A read with no answer says whether TBA took it and was slow to answer
    or no connection was made, and how long it took; a log line, no mail."""
    ticks = iter([100.0, 130.25])
    monkeypatch.setattr(tba_main, "_monotonic", lambda: next(ticks))

    class Failing:
        headers: dict = {}

        def get(self, url, headers=None, timeout=None):
            raise raised

    monkeypatch.setattr(tba_main, "session", Failing())
    with failures.run("job-tba-sweep"):
        with pytest.raises(tba_main.TBAUnavailable) as fault:
            tba_main._get_tba("event/2027casf/matches")
        assert (fault.value.cause, fault.value.elapsed_s) == (cause, 30.25)
        assert str(fault.value).endswith(f"({cause} after 30.25 s)")
        tba_main.record(fault.value)
    [line] = [e for e in sentry_sent if e["type"] == "log" and e["attributes"].get("kind") == "tba-unavailable"]
    assert line["attributes"]["cause"] == cause
    assert line["attributes"]["elapsed_s"] == 30.25
    assert line["attributes"]["subject"] == "2027casf"
    assert not [e for e in sentry_sent if e["type"] != "log"]


def test_an_answer_s_fault_gives_no_cause():
    with pytest.raises(tba_main.TBAUnavailable) as fault:
        tba_main.read_answer("events/2027", response(503, b"{}"))
    assert fault.value.log_attrs() == {}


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
    """The calendar clock held at ``when`` (naive, UTC)."""
    monkeypatch.setattr(clock, "_wall_s", lambda: when.replace(tzinfo=timezone.utc).timestamp())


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


def _held_state(objs):
    """What a cycle keeps of 2026isios: its status and alliances, its
    matches and its ranks."""
    event = objs[2]["2026isios"]
    return (event.status, event.alliances, sorted(objs[4]), _ranks(objs))


ISIOS_HELD = ("events/2026", "event/2026isios/matches", RANKINGS, "event/2026isios/alliances")


def test_a_404_for_a_held_path_keeps_what_is_stored_at_the_tick(isios, failures_seen):
    """The owner's decision (Tue 2026-12-15): no error answer from TBA
    removes stored or published data. A 404 for a path the mirror holds is
    a failure naming the path (tba-gone); the partial cycle keeps all it has."""
    teams: list = []
    objs, _ = _cycle(create_objs(2026), teams)
    before = _held_state(objs)
    assert before[2] and before[3]

    for path in ISIOS_HELD:
        isios.status(path, 404)
    objs, run = _cycle(objs, teams)
    assert _held_state(objs) == before
    assert run.failed is True
    for path in ISIOS_HELD:
        assert ("cycle-current", "fail", "tba-gone", path) in failures_seen

    # TBA answering the path again clears its failure.
    failures_seen.clear()
    isios.answer("event/2026isios/matches", rec("2026isios", "matches-simple-20261208T011101"))
    _cycle(objs, teams)
    assert ("cycle-current", "clear", "tba-gone", "event/2026isios/matches") in failures_seen


def test_a_404_for_a_held_path_keeps_what_is_stored_in_a_full_cycle(isios, failures_seen):
    """A full cycle builds from TBA's answers: a 404 for a held path builds
    from the stored answer, so the event keeps its matches."""
    with failures.run("cycle-current", long=True):
        _, first = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    before = _held_state(first)
    assert before[2]

    isios.status("event/2026isios/matches", 404)
    with failures.run("cycle-current", long=True) as run:
        _, again = data_tba.process_year(2026, [], create_objs(2026), partial=False, cache=False)
    assert _held_state(again) == before
    assert run.failed is True
    assert ("cycle-current", "fail", "tba-gone", "event/2026isios/matches") in failures_seen


def test_a_first_404_for_something_never_held_is_no_such_thing(monkeypatch, tmp_path, failures_seen):
    fake = FakeTBA.install(monkeypatch, tmp_path)
    with failures.run("tick") as run:
        assert read_tba.get_event_alliances("2026nothere", cache=False) == (True, None)
        assert read_tba.get_event_rankings("2026nothere", cache=False) == ({}, None)
    assert fake.paths() == ["event/2026nothere/alliances", "event/2026nothere/rankings"]
    assert run.failed is False


TEAM_PAGE = [
    {"key": "frc254", "nickname": "The Cheesy Poofs", "rookie_year": 1999,
     "country": "USA", "state_prov": "California", "city": "San Jose", "postal_code": "95126"},
]


@pytest.fixture
def team_pages(monkeypatch, tmp_path):
    """TBA's team list as the team refresh reads it: one page, then 404s
    (synthesised; the page's fields as TBA's /teams/{page} gives them)."""
    import src.tba.cache as tba_cache

    monkeypatch.setattr(tba_cache, "_download_archive", lambda name: None)
    monkeypatch.setattr(tba_cache, "_upload_archive", lambda name, data: None)
    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.answer("teams/0", TEAM_PAGE)
    return fake


def test_the_team_refresh_keeps_a_held_page_tba_no_longer_has(team_pages, failures_seen):
    with failures.run("job-team-refresh"):
        first = [t.team for t in data_tba.load_teams(cache=False)]
    assert first == [254]

    team_pages.status("teams/0", 404)
    with failures.run("job-team-refresh") as run:
        assert [t.team for t in data_tba.load_teams(cache=False)] == first
    assert run.failed is True
    assert ("job-team-refresh", "fail", "tba-gone", "teams/0") in failures_seen


@pytest.mark.parametrize("code", [401, 403])
def test_a_refused_key_fails_the_team_refresh_as_tba_rejected(team_pages, failures_seen, code):
    import src.data.main as data_main

    team_pages.status("teams/0", code)
    with pytest.raises(tba_main.TBARejected):
        with failures.run("job-team-refresh"):
            data_main._refresh_teams_held()
    assert ("job-team-refresh", "fail", "tba-rejected", None) in failures_seen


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
