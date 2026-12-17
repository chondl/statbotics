"""The API latency lines (docs/superpowers/specs/2026-12-15-api-latency-lines-design.md):
the slow-request line, the latency summary line, the loop-stall lines and the
leading indicator ``api-slow``.

Lines are read from the ``api_lines`` fixture (conftest). Every clock is the
test's: durations on ``api_lines._mono`` (and the open runs' clock), intervals
and days on ``api_lines._wall``. No test waits out an interval or a second: the
waits below are bounded by HANG_S only for a broken test, and end on an event.
"""

import asyncio
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import main
import src.api.team as api_team
from src import failures
from src.failures import api_lines as al, open_runs, sentry

HANG_S = 10  # bounds only a broken test
T0 = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
# The start of a five-minute interval (wall clock, seconds since the epoch).
WALL0 = 1797300000.0
BACKEND = Path(__file__).resolve().parents[1]


class Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clocks(monkeypatch):
    mono, wall = Clock(1000.0), Clock(WALL0 + 10)
    monkeypatch.setattr(al, "_mono", mono)
    monkeypatch.setattr(al, "_wall", wall)
    monkeypatch.setattr(open_runs, "_clock", mono)
    monkeypatch.setattr(failures, "now", lambda: T0)
    al.reset_for_tests()
    return SimpleNamespace(mono=mono, wall=wall)


def settle() -> None:
    """Wait until the sender has sent everything handed to it (it runs jobs in order)."""
    al.LATENCY.sender.submit(lambda: None).result(HANG_S)


def by_event(lines, event):
    return [line for line in lines if line["attributes"]["event"] == event]


def request(clocks, template, seconds, status=200, *, path=None, query=b"", headers=()):
    """One request counted directly, as the middleware counts it."""
    lat = al.LATENCY
    arrival = lat.arrive()
    clocks.mono.t += seconds
    scope = {
        "type": "http",
        "method": "GET",
        "path": path or template,
        "query_string": query,
        "headers": list(headers),
        "route": SimpleNamespace(path=template),
    }
    return lat.depart(arrival, scope, status, 10, clocks.mono.t)


@pytest.fixture
def slow_team(monkeypatch, clocks):
    """``/v3/team/{n}`` answering after a set number of seconds (the team read moves the
    clock), 404 as it answers a team it does not hold."""
    box = {"seconds": 0.0}

    def get_team(team):
        clocks.mono.t += box["seconds"]
        return None

    monkeypatch.setattr(api_team, "get_team", get_team)
    return box


# --- the figures -----------------------------------------------------------------


def test_every_route_of_the_app_has_its_family():
    families = {r.path: al.family(r.path) for r in main.app.routes}
    assert set(families.values()) <= set(al.FAMILIES)
    expected = {
        "/v3/team/{team}": "team",
        "/v3/teams": "teams",
        "/v3/team_year/{team}/{year}": "team_year",
        "/v3/team_years": "team_year",
        "/v3/events": "event",
        "/v3/team_events": "team_event",
        "/v3/matches": "match",
        "/v3/years": "year",
        "/v3/site/noteworthy_matches/{year}": "noteworthy",
        "/v3/site/upcoming_matches": "upcoming",
        "/info": "info",
        "/v3/data/failures": "failure_check",
        "/v3/data/update_curr_year": "pipeline",
        "/v3/data/gc_blobs": "pipeline",
        "/v3/site/update_curr_year": "pipeline",
        "/docs": "docs",
        "/openapi.json": "docs",
        "/": "docs",
        "/v3/": "other",
    }
    assert {p: families[p] for p in expected} == expected
    assert al.family(None) == "other"
    assert al.family("/v3/team_matches") == "team_match"


def test_each_bound_is_in_its_bucket_and_percentiles_are_read_inside_the_bucket():
    h = al.Histogram()
    for s in (0.05, 0.0501, 1.0, 400.0):
        h.add(s, 200)
    assert dict(zip(al.BUCKETS, h.counts)) == {
        **{b: 0 for b in al.BUCKETS}, "b_0_05": 1, "b_0_1": 1, "b_1": 1, "b_inf": 1,
    }
    # Ten requests between 0.1 and 0.25 s: the median halfway through the bucket.
    assert al.percentile([0, 0, 10] + [0] * 9, 0.5, 0.25) == 0.175
    # The bucket holding the maximum ends at it.
    assert al.percentile([0, 0, 0, 1] + [0] * 8, 0.5, 0.3) == 0.275
    assert al.percentile([0] * 11 + [2], 0.99, 140.0) <= 140.0
    assert al.percentile([0] * 12, 0.5, 0.0) == 0.0


# --- the slow-request line ----------------------------------------------------------


def test_a_slow_request_through_the_app_sends_one_slow_line(api_lines, slow_team, clocks):
    open_runs.opened(1, "cycle-current", "ab12cd34")
    clocks.mono.t += 41
    slow_team["seconds"] = 3.8
    client = TestClient(main.app)
    answer = client.get(
        "/v3/team/90001?year=2026",
        headers={"CF-Worker": "popcornpenguins.com", "User-Agent": "statbotics-py/3"},
    )
    assert answer.status_code == 404 and answer.json() == {"detail": "Team 90001 not found"}
    settle()
    [line] = api_lines
    assert line["level"] == "info"
    assert line["body"] == (
        "Slow API answer: GET /v3/team/{team} took 3.8 s while cycle-current was running"
        " (answered 404, 0 in flight)"
    )
    a = line["attributes"]
    assert {k: a[k] for k in (
        "part", "event", "route", "family", "path", "method", "status", "duration_s", "front_door",
        "cf_worker", "client", "instance", "first_request", "in_flight", "pipeline_open",
        "pipeline_run", "pipeline_open_s", "timed_from",
    )} == {
        "part": "server", "event": "slow", "route": "/v3/team/{team}", "family": "team",
        "path": "/v3/team/90001?year=2026", "method": "GET", "status": 404, "duration_s": 3.8,
        "front_door": "primary", "cf_worker": "popcornpenguins.com", "client": "statbotics-py/3",
        "instance": "local", "first_request": True, "in_flight": 0, "pipeline_open": "cycle-current",
        "pipeline_run": "ab12cd34", "pipeline_open_s": 41.0, "timed_from": "app",
    }
    assert a["response_bytes"] == len(answer.content) and a["release"] == "0" * 40
    assert {"revision", "instance_age_s", "loop_stall_s"} <= set(a)


def test_the_threshold_is_the_setting_api_slow_s(api_lines, clocks, monkeypatch):
    request(clocks, "/v3/team_years", 0.9)
    settle()
    assert api_lines == []
    monkeypatch.setenv("API_SLOW_S", "0.5")
    al.reset_for_tests()
    request(clocks, "/v3/team_years", 0.9)
    settle()
    assert [line["body"] for line in api_lines] == ["Slow API answer: GET /v3/team_years took 0.90 s (0 in flight)"]


def test_a_secret_value_in_a_query_string_is_removed_from_the_slow_line(api_lines, clocks, monkeypatch):
    monkeypatch.setenv("TBA_AUTH_KEY", "planted-tba-key-777")
    request(clocks, "/v3/matches", 2.0, path="/v3/matches", query=b"year=2026&key=planted-tba-key-777")
    settle()
    [line] = api_lines
    assert line["attributes"]["path"] == "/v3/matches?year=2026&key=[removed]"
    assert "planted-tba-key-777" not in repr(line)


def test_the_front_door_is_read_from_cloudflare_s_worker_header(api_lines, clocks):
    request(clocks, "/v3/matches", 2.0, headers=[(b"cf-worker", b"iterativerefinement.com")])
    request(clocks, "/v3/matches", 2.0)
    request(clocks, "/v3/matches", 2.0, headers=[(b"cf-worker", b"example.com")])
    settle()
    assert [line["attributes"]["front_door"] for line in api_lines] == ["legacy", "direct", "unknown"]
    assert [line["attributes"]["first_request"] for line in api_lines] == [True, False, False]


def test_the_time_waited_in_the_loop_after_the_server_read_the_request_is_counted(api_lines, clocks):
    from src.serving import RECEIVED, Read

    token = RECEIVED.set(Read(clocks.mono.t - 17.0, 0.0))
    try:
        request(clocks, "/v3/matches", 0.75)
    finally:
        RECEIVED.reset(token)
    settle()
    [line] = api_lines
    assert line["attributes"]["duration_s"] == 17.75
    assert (line["attributes"]["timed_from"], line["attributes"]["waited_s"]) == ("read", 0.0)


def hold(lat, clocks, seconds):
    """The loop held ``seconds`` while the watchdog runs on time: the clock
    moves in watchdog steps and the watchdog reads at each."""
    lat.watchdog.observe(clocks.mono.t)
    end = clocks.mono.t + seconds
    while clocks.mono.t < end - 1e-9:
        clocks.mono.t = min(end, clocks.mono.t + al.WATCH_S)
        lat.watchdog.observe(clocks.mono.t)


def test_a_request_read_after_a_stall_counts_the_stall_as_its_wait_an_upper_bound(api_lines, clocks):
    """Review finding 2: the loop held 14 s, then the request read. Its line
    and its interval's summary count the stall as its wait, marked as an
    upper bound: the time the watchdog saw the loop held (from when its beat
    was due), no longer than since the loop was last seen running."""
    from src.serving import RECEIVED

    lat = al.LATENCY
    lat._beat()
    clocks.mono.t += 0.3
    assert lat.seen_at(clocks.mono.t) == 0.0  # the loop seen running: no wait
    hold(lat, clocks, 14.0)  # the loop held: nothing read, no beat
    read = read_at(clocks.mono.t, lat.seen_at(clocks.mono.t))
    assert read.waited_s == 13.8  # seen held from its beat's due time, 0.5 s after the beat
    lat.read_started(read)
    token = RECEIVED.set(read)
    try:
        request(clocks, "/v3/matches", 0.5)
    finally:
        RECEIVED.reset(token)
    settle()
    [line] = api_lines
    a = line["attributes"]
    assert (a["timed_from"], a["waited_s"], a["duration_s"]) == ("stall", 13.8, 14.3)
    assert line["body"] == (
        "Slow API answer: GET /v3/matches took up to 14.3 s, 13.8 s of it unread behind a stall (0 in flight)"
    )
    assert lat.in_flight == 0


def read_at(t, waited):
    """A request as the stamped protocol first saw it."""
    from src.serving import Read

    return Read(t, waited)


def test_everything_first_seen_in_the_turns_after_a_stall_shares_its_bound(clocks):
    """The heartbeat late: a stall is ending in this loop turn, and every
    request first seen in it may have waited from the loop's last sign of
    life; so may one first seen within AFTER_STALL_S of the stall's end (a
    connection accepted during it). Later, nothing."""
    lat = al.LATENCY
    lat._beat()
    clocks.mono.t += 0.2
    assert lat.seen_at(clocks.mono.t) == 0.0
    hold(lat, clocks, 3.0)  # seen held 2.7 s, from the beat's due time
    assert lat.seen_at(clocks.mono.t) == 2.7
    clocks.mono.t += 0.01  # a second read in the same turn: the same bound
    assert lat.seen_at(clocks.mono.t) == 2.7
    lat._beat()  # the stall ends: 2.71 s late, 2.7 s of it seen
    assert lat._take_stalls(None) == (pytest.approx(2.7), 1)
    clocks.mono.t += 0.05
    assert lat.seen_at(clocks.mono.t) == 2.75  # the stall, and the turns since its end
    clocks.mono.t += al.AFTER_STALL_S
    assert lat.seen_at(clocks.mono.t) == 0.0


def test_a_summary_states_its_interval_s_stalls_and_the_requests_read_after_one(api_lines, clocks):
    from src.serving import RECEIVED

    lat = al.LATENCY
    lat._beat()
    hold(lat, clocks, 8.0)
    reads = [read_at(clocks.mono.t, lat.seen_at(clocks.mono.t)) for _ in range(2)]
    lat._beat()
    for read in reads:
        lat.read_started(read)
    for read in reads:
        token = RECEIVED.set(read)
        try:
            request(clocks, "/v3/team_year/{team}/{year}", 0.1)
        finally:
            RECEIVED.reset(token)
    request(clocks, "/v3/team_year/{team}/{year}", 0.1)
    clocks.wall.t += 300
    request(clocks, "/info", 0.1).result(HANG_S)
    [line] = [x for x in by_event(api_lines, "summary") if x["attributes"]["family"] == "team_year"]
    a = line["attributes"]
    assert (a["stalled_s"], a["stalls"], a["read_after_stall"], a["waited_max_s"]) == (7.5, 1, 2, 7.5)
    assert line["body"].startswith("API latency: team_year, 3 requests in 5 min,")
    assert line["body"].endswith(
        "max 7.7 s (no run open; the loop stalled 7.5 s, 2 requests read after a stall: their times are upper bounds)"
    )


# --- a stalled loop told from a frozen or starved process (re-review finding 1) ---------------


def _summary_of_next_interval(api_lines, clocks):
    clocks.wall.t += 300
    request(clocks, "/info", 0.01).result(HANG_S)
    return [x["attributes"] for x in by_event(api_lines, "summary")]


def test_a_true_stall_is_the_loop_held_while_the_watchdog_runs(api_lines, clocks):
    """The loop blocked 10 s, the watchdog reading on time: the request read
    in the stall's last turn waited up to the 9.5 s the watchdog saw, the
    stall is booked, and with a request in flight the stall lines are sent."""
    lat = al.LATENCY
    lat.loop_thread = threading.get_ident()
    lat._beat()
    lat.in_flight = 1
    lat.watchdog.check()
    for _ in range(100):
        clocks.mono.t += al.WATCH_S
        lat.watchdog.check()
    assert lat.seen_at(clocks.mono.t) == 9.5
    lat._beat()
    lat.watchdog.check()
    assert [x["attributes"]["event"] for x in api_lines] == ["stall-start", "stall-end"]
    assert api_lines[1]["attributes"]["stall_s"] == 9.5
    lat.in_flight = 0
    request(clocks, "/v3/matches", 0.01)
    a = [x for x in _summary_of_next_interval(api_lines, clocks) if x["family"] == "match"][0]
    assert (a["stalled_s"], a["stalls"]) == (9.5, 1)


def test_a_frozen_process_is_no_stall_and_its_first_requests_waited_nothing(api_lines, clocks, failures_seen):
    """Cloud Run gives the process no CPU between requests: the loop and the
    watchdog both stop. The reviewer's case: twelve requests 10 s apart, each
    0.05 s, with no beat or reading between them. No request carries a wait,
    no stall is booked or sent, no slow line and no ``api-slow``."""
    from src.serving import RECEIVED

    lat = al.LATENCY
    lat.loop_thread = threading.get_ident()
    lat._beat()
    lat.watchdog.check()
    for _ in range(12):
        clocks.mono.t += 10.0  # frozen: neither thread runs
        read = read_at(clocks.mono.t, lat.seen_at(clocks.mono.t))
        assert read.waited_s == 0.0
        lat.read_started(read)
        lat.watchdog.check()  # thawed with a request in flight: its step was late
        token = RECEIVED.set(read)
        try:
            request(clocks, "/v3/matches", 0.05)
        finally:
            RECEIVED.reset(token)
        lat._beat()
    settle()
    assert api_lines == []
    a = [x for x in _summary_of_next_interval(api_lines, clocks) if x["family"] == "match"][0]
    assert (a["count"], a["stalled_s"], a["stalls"], a["read_after_stall"]) == (12, 0.0, 0, 0)
    assert a["p90_s"] <= 0.05
    assert not [s for s in failures_seen if s[2] == al.NOTE_KIND]


def test_the_first_request_after_a_cold_start_waited_nothing(clocks):
    lat = al.LATENCY
    assert lat.seen_at(clocks.mono.t) == 0.0  # no beat yet
    lat._beat()
    clocks.mono.t += 30.0  # started, then frozen until the first request
    assert lat.seen_at(clocks.mono.t) == 0.0


def test_a_starved_process_is_no_stall(api_lines, clocks):
    """The loop and the watchdog both run, but rarely (the process starved
    of CPU): each of the watchdog's steps is late, so nothing it reads is
    evidence that the loop alone was held."""
    lat = al.LATENCY
    lat.loop_thread = threading.get_ident()
    lat.in_flight = 1
    lat._beat()
    for _ in range(10):
        clocks.mono.t += 2.0
        lat.watchdog.check()
        assert lat.seen_at(clocks.mono.t) == 0.0
        lat._beat()
    assert lat._take_stalls(None) == (0.0, 0)
    assert api_lines == []


def test_a_stall_that_begins_just_before_a_freeze_counts_only_what_the_watchdog_saw(api_lines, clocks):
    """The loop held 3 s with the watchdog reading, then the process frozen
    for ten minutes: the stall is the 2.5 s the watchdog saw, never the
    freeze."""
    lat = al.LATENCY
    lat.loop_thread = threading.get_ident()
    lat._beat()
    hold(lat, clocks, 3.0)
    clocks.mono.t += 600.0  # frozen
    lat.watchdog.check()
    assert lat.seen_at(clocks.mono.t) == 2.5
    lat._beat()
    assert lat._take_stalls(None) == (pytest.approx(2.5), 1)
    clocks.mono.t += 0.05
    assert lat.seen_at(clocks.mono.t) == 2.55


def test_a_stall_that_ends_after_an_interval_s_boundary_is_on_the_next_interval_s_lines(api_lines, clocks):
    """Re-review finding 7: a stall is booked to the interval it ended in."""
    lat = al.LATENCY
    request(clocks, "/v3/matches", 0.01)
    lat._beat()
    hold(lat, clocks, 8.0)
    clocks.wall.t += 300  # the stall ends in the next interval
    lat._beat()
    request(clocks, "/v3/matches", 0.01).result(HANG_S)  # closes the first interval
    [first] = by_event(api_lines, "summary")
    assert (first["attributes"]["stalled_s"], first["attributes"]["stalls"]) == (0.0, 0)
    second = _summary_of_next_interval(api_lines, clocks)[1:]
    assert {(x["stalled_s"], x["stalls"]) for x in second} == {(7.5, 1)}


def test_requests_are_in_flight_from_their_read_not_from_their_turn_in_the_loop(api_lines, clocks):
    """Review finding 3: three requests read in one loop turn; the third's
    middleware runs after the first two have answered, and still finds them
    in flight as they were when it was read."""
    from src.serving import RECEIVED

    lat = al.LATENCY
    reads = [read_at(clocks.mono.t, 0.0) for _ in range(3)]
    for read in reads:
        lat.read_started(read)
    assert lat.in_flight == 3
    for read in reads:
        token = RECEIVED.set(read)
        try:
            request(clocks, "/v3/matches", 1.0)
        finally:
            RECEIVED.reset(token)
    settle()
    assert [x["attributes"]["in_flight"] for x in api_lines] == [0, 1, 2]
    assert [x["attributes"]["duration_s"] for x in api_lines] == [1.0, 2.0, 3.0]
    assert lat.in_flight == 0


def test_a_pipelined_request_is_timed_from_its_own_start_not_the_earlier_read(api_lines, clocks):
    """Review finding 9: h11 starts a pipelined request from the earlier
    request's task, whose Read it inherits. The middleware takes a Read once."""
    from src.serving import RECEIVED

    lat = al.LATENCY
    read = read_at(clocks.mono.t, 0.0)
    lat.read_started(read)
    token = RECEIVED.set(read)
    try:
        request(clocks, "/v3/matches", 1.0)
        clocks.mono.t += 0.6
        request(clocks, "/v3/matches", 1.0)
    finally:
        RECEIVED.reset(token)
    settle()
    assert [(x["attributes"]["timed_from"], x["attributes"]["duration_s"]) for x in api_lines] == [
        ("read", 1.0), ("app", 1.0)]
    assert lat.in_flight == 0


def test_no_caller_can_make_a_slow_line_longer_than_its_bound(api_lines, clocks):
    """Review finding 4: every value a caller sends is cut to a fixed size in
    UTF-8 bytes and the method is from a known set, so a slow line holds at
    most MAX_LINE_BYTES whatever the request (h11 takes about 16 KB of
    headers)."""
    import json

    huge = "\U0001F600" * 4000
    lat = al.LATENCY
    arrival = lat.arrive()
    clocks.mono.t += 2.0
    scope = {
        "type": "http", "method": "X" * 4000, "path": "/v3/" + huge,
        "query_string": ("q=" + "%F0" * 4000).encode(),
        "headers": [(b"cf-worker", huge.encode("utf-8")), (b"user-agent", ("ÿ" * 8000).encode("latin-1"))],
        "route": None,
    }
    lat.depart(arrival, scope, 404, 10, clocks.mono.t)
    open_runs.opened(1, "cycle-current", "ab12cd34")
    open_runs.opened(2, "job-blob-collection", "cd34ab12")
    settle()
    [line] = api_lines
    a = line["attributes"]
    assert a["method"] == "OTHER" and a["route"] == "unmatched"
    assert len(a["path"].encode()) <= al.PATH_BYTES and len(a["client"].encode()) <= al.CLIENT_BYTES
    assert len(a["cf_worker"].encode()) <= al.CF_WORKER_BYTES
    size = len(json.dumps({"body": line["body"], "attributes": a}, ensure_ascii=False).encode())
    assert size <= al.MAX_LINE_BYTES, size


def test_a_slow_line_carries_the_longest_stall_of_the_loop_during_the_request(api_lines, clocks):
    lat = al.LATENCY
    lat.last_beat = clocks.mono.t
    lat._stalls.append((clocks.mono.t - 50, 3.0))  # before the request: not counted
    arrival = lat.arrive()
    clocks.mono.t += 1.0
    lat._beat()  # on time
    hold(lat, clocks, 6.0)
    lat._beat()  # 5.5 s late: the loop did not run while the watchdog did
    clocks.mono.t += 0.5
    scope = {"type": "http", "method": "GET", "path": "/v3/events", "headers": [],
             "route": SimpleNamespace(path="/v3/events")}
    lat.depart(arrival, scope, 200, 5, clocks.mono.t)
    settle()
    assert api_lines[0]["attributes"]["loop_stall_s"] == 5.5


def test_the_pipeline_s_own_requests_send_no_slow_line(api_lines, clocks):
    request(clocks, "/v3/site/update_curr_year", 30.0)
    request(clocks, "/v3/data/gc_blobs", 600.0)
    settle()
    assert api_lines == []


def test_slow_lines_past_the_day_s_ceiling_are_held_counted_and_printed_once(
    api_lines, clocks, monkeypatch, capsys
):
    monkeypatch.setenv("API_LINES_PER_DAY", "2")
    al.reset_for_tests()
    for _ in range(4):
        request(clocks, "/v3/matches", 2.0)
    settle()
    assert len(by_event(api_lines, "slow")) == 2
    assert capsys.readouterr().out.count("past API_LINES_PER_DAY (2)") == 1
    clocks.wall.t += 300
    request(clocks, "/v3/matches", 0.1)
    settle()
    assert {line["attributes"]["slow_lines_held"] for line in by_event(api_lines, "summary")} == {2}
    # A new UTC day starts again.
    clocks.wall.t += 86400
    request(clocks, "/v3/matches", 2.0)
    settle()
    assert len(by_event(api_lines, "slow")) == 3


# --- the latency summary line -----------------------------------------------------------


def test_an_interval_s_lines_are_written_when_it_ends_one_per_family_and_state(api_lines, clocks):
    for s in (0.04, 0.2, 0.3, 1.5):
        request(clocks, "/v3/team_year/{team}/{year}", s)
    request(clocks, "/v3/team_year/{team}/{year}", 0.3, status=429)
    open_runs.opened(1, "cycle-current", "ab12cd34")
    request(clocks, "/v3/team_year/{team}/{year}", 9.0, status=503)
    open_runs.closed(1)
    request(clocks, "/v3/data/failures", 1.2)
    settle()
    assert by_event(api_lines, "summary") == []
    clocks.wall.t += 300
    done = request(clocks, "/info", 0.1)
    assert done is not None
    done.result(HANG_S)
    lines = by_event(api_lines, "summary")
    assert [(x["attributes"]["family"], x["attributes"]["state"]) for x in lines] == [
        ("failure_check", "none"), ("team_year", "none"), ("team_year", "open"),
    ]
    a = lines[1]["attributes"]
    assert a["interval_start"] == "2026-12-15T02:00:00Z" and a["interval_s"] == 300
    assert (a["count"], a["count_5xx"], a["count_4xx"], a["count_429"]) == (5, 0, 1, 1)
    assert {b: a[b] for b in al.BUCKETS if a[b]} == {"b_0_05": 1, "b_0_25": 1, "b_0_5": 2, "b_2": 1}
    assert sum(a[b] for b in al.BUCKETS) == a["count"]
    # The median's rank (2.5) falls in the 0.25 to 0.5 s bucket's two requests; the 90th's
    # (4.5) in the 1 to 2 s bucket, which ends at the maximum.
    assert (a["max_s"], a["p50_s"], a["p90_s"]) == (1.5, 0.312, 1.25)
    assert a["part"] == "server" and a["instance"] == "local" and "sentry_drops" in a
    assert lines[1]["body"] == (
        "API latency: team_year, 5 requests in 5 min, median 0.31 s, 90% 1.2 s, max 1.5 s (no run open)"
    )
    assert lines[2]["attributes"]["count_5xx"] == 1


def test_an_idle_interval_writes_nothing(api_lines, clocks):
    request(clocks, "/v3/matches", 0.2)
    clocks.wall.t += 3 * 300
    request(clocks, "/v3/matches", 0.2).result(HANG_S)
    [line] = by_event(api_lines, "summary")
    assert line["attributes"]["interval_start"] == "2026-12-15T02:00:00Z"
    assert line["attributes"]["count"] == 1


def test_a_clean_shutdown_sends_the_open_interval_s_lines(api_lines, clocks):
    request(clocks, "/v3/matches", 0.2)
    request(clocks, "/v3/events", 0.2)
    asyncio.run(al.shutdown())
    assert sorted(x["attributes"]["family"] for x in by_event(api_lines, "summary")) == ["event", "match"]
    asyncio.run(al.shutdown())  # nothing left: nothing sent
    assert len(by_event(api_lines, "summary")) == 2


def test_the_interval_is_the_setting_api_summary_s(api_lines, clocks, monkeypatch):
    monkeypatch.setenv("API_SUMMARY_S", "60")
    al.reset_for_tests()
    request(clocks, "/v3/matches", 0.2)
    clocks.wall.t += 60
    request(clocks, "/v3/matches", 0.2).result(HANG_S)
    [line] = by_event(api_lines, "summary")
    assert line["attributes"]["interval_s"] == 60


def test_an_error_no_route_caught_is_counted_as_a_500(api_lines, clocks, monkeypatch):
    def broken():
        raise LookupError("no manifest")

    monkeypatch.setattr(main, "_read_hist_epochs", broken)
    answer = TestClient(main.app, raise_server_exceptions=False).get("/info")
    assert answer.status_code == 500
    asyncio.run(al.shutdown())
    [line] = by_event(api_lines, "summary")
    assert (line["attributes"]["family"], line["attributes"]["count_5xx"]) == ("info", 1)


# --- the leading indicator ---------------------------------------------------------------


def test_a_slow_interval_of_the_public_api_records_api_slow_sent_once_while_it_stands(
    api_lines, clocks, sentry_sent, failures_seen
):
    for _ in range(2):
        for _ in range(10):
            request(clocks, "/v3/matches", 6.0)
        clocks.wall.t += 300
        request(clocks, "/v3/matches", 0.1).result(HANG_S)
    assert failures_seen.count(("api", "note", "api-slow", None)) == 2
    assert [e["body"] for e in sentry_sent] == ["API slow: 90% of requests took over 5 s in five minutes (api)"]
    assert sentry_sent[0]["attributes"]["part"] == "server"
    [note] = failures.public_record()["api"]["notes"]
    assert (note["kind"], note["count"]) == ("api-slow", 2)
    # Never a failure: the failure check does not count the source.
    assert [i for i in failures.verdict(T0).failing if i.source == "api"] == []


def test_api_slow_needs_ten_requests_and_ignores_other_families(api_lines, clocks, failures_seen):
    for _ in range(9):
        request(clocks, "/v3/matches", 6.0)
    for _ in range(5):
        request(clocks, "/info", 60.0)
    clocks.wall.t += 300
    request(clocks, "/v3/matches", 0.1).result(HANG_S)
    assert ("api", "note", "api-slow", None) not in failures_seen


def test_the_note_s_title_names_the_threshold_the_code_uses():
    title = failures.note_title("api", "api-slow")
    assert title == "API slow: 90% of requests took over 5 s in five minutes (api)"
    assert f"over {al.NOTE_P90_S:g} s" in title
    assert al.NOTE_KIND in failures.API_TRENDS and al.NOTE_SOURCE in failures.SOURCES


# --- what a line never does ------------------------------------------------------------------


def test_a_hung_sentry_holds_no_answer(api_lines, clocks, monkeypatch):
    release, entered = threading.Event(), threading.Event()

    def hang(event):
        entered.set()
        release.wait(HANG_S)

    monkeypatch.setattr(sentry, "API_LINE_SENDER", hang)
    monkeypatch.setattr(sentry, "RUN_FLUSH_S", 0.05)
    client = TestClient(main.app)
    try:
        assert client.get("/").json() == {"Hello": "World"}
        clocks.wall.t += 300
        # This request closes the interval; its lines' send hangs, and the answer is as ever.
        assert client.get("/").json() == {"Hello": "World"}
        assert entered.wait(HANG_S) and not release.is_set()
    finally:
        release.set()


def test_sentry_refusing_a_line_is_counted_and_changes_no_answer(clocks, monkeypatch, slow_team):
    def refuse(event):
        raise ConnectionError("sentry down")

    monkeypatch.setattr(sentry, "API_LINE_SENDER", refuse)
    before = sentry.DROPS
    slow_team["seconds"] = 2.0
    answer = TestClient(main.app).get("/v3/team/90002")
    settle()
    assert answer.status_code == 404 and answer.json() == {"detail": "Team 90002 not found"}
    assert sentry.DROPS == before + 1


def test_a_line_that_cannot_be_built_changes_no_answer(clocks, monkeypatch, capsys):
    def broken(template):
        raise RuntimeError("a fault in the line's own code")

    monkeypatch.setattr(al, "family", broken)
    before = sentry.DROPS
    answer = TestClient(main.app).get("/")
    assert answer.json() == {"Hello": "World"}
    assert sentry.DROPS == before + 1
    assert "sentry: not sent: API latency line" in capsys.readouterr().out


def test_the_instance_is_read_once_from_the_metadata_server_in_production(monkeypatch, capsys):
    calls = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"00c61b117cabcdef0123456789"

    def urlopen(req, timeout):
        calls.append((req.full_url, req.get_header("Metadata-flavor"), timeout))
        return Answer()

    monkeypatch.setattr(al, "_instance", [])
    monkeypatch.setattr(al.settings, "mode", lambda: "production")
    monkeypatch.setattr(al, "_urlopen", urlopen)
    assert al.instance() == "00c61b117cab"
    assert al.instance() == "00c61b117cab"
    assert calls == [(al.METADATA_URL, "Google", al.METADATA_TIMEOUT_S)]


def test_an_instance_the_metadata_server_does_not_name_is_unread_and_printed(monkeypatch, capsys):
    def urlopen(req, timeout):
        raise OSError("no metadata server")

    monkeypatch.setattr(al, "_instance", [])
    monkeypatch.setattr(al.settings, "mode", lambda: "production")
    monkeypatch.setattr(al, "_urlopen", urlopen)
    assert al.instance() == "unread"
    assert "API LINES instance not read from the metadata server: OSError" in capsys.readouterr().out


# --- the loop-stall lines ------------------------------------------------------------------


def test_a_stall_of_the_event_loop_sends_its_stack_and_its_end(api_lines, clocks, monkeypatch):
    """A real event loop, blocked by the test on an event: the watchdog, reading only,
    names the blocking call."""
    monkeypatch.setattr(al, "BEAT_S", 0.01)
    lat = al.LATENCY
    loop = asyncio.new_event_loop()
    started = threading.Event()

    def serve():
        asyncio.set_event_loop(loop)

        async def begin():
            al.start()
            started.set()

        loop.run_until_complete(begin())
        loop.run_forever()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    entered, release = threading.Event(), threading.Event()

    def blocked_on_the_test_s_event():
        entered.set()
        release.wait(HANG_S)

    def watch(seconds):
        """The watchdog's readings, on time, for ``seconds`` of the test's clock."""
        for _ in range(round(seconds / al.WATCH_S)):
            clocks.mono.t += al.WATCH_S
            lat.watchdog.check()

    try:
        assert started.wait(HANG_S)
        lat.watchdog.stop()  # the test takes the watchdog's readings itself
        open_runs.opened(1, "job-blob-collection", "0badf00d")
        lat.in_flight = 3
        loop.call_soon_threadsafe(blocked_on_the_test_s_event)
        assert entered.wait(HANG_S)
        lat.watchdog.check()
        watch(5.0)
        assert api_lines == []  # seen held 4.99 s: not yet API_STALL_S
        watch(0.1)
        watch(0.9)  # still stalled: one line
        [start] = api_lines
        assert start["level"] == "warning"
        assert start["body"] == (
            "Server stalled: its request thread has not run for 5 s while job-blob-collection"
            " was running (3 in flight)"
        )
        a = start["attributes"]
        assert (a["event"], a["stall_s"], a["in_flight"], a["pipeline_run"]) == ("stall-start", 5.1, 3, "0badf00d")
        # Innermost first: the event's wait, then the call that waits on it.
        # One attribute per frame (stack_00 innermost), no joined stack.
        assert "stack" not in a
        frames = [a[f"stack_{i:02d}"] for i in range(a["frames"])]
        assert f"stack_{a['frames']:02d}" not in a
        assert frames[0].startswith("threading.py:")
        assert any(f.endswith(" blocked_on_the_test_s_event") for f in frames[:3])
        assert a["frames"] <= al.STACK_FRAMES and a["part"] == "server"
        watch(834.0)
        lat.beaten.clear()
        release.set()
        assert lat.beaten.wait(HANG_S)
        lat.watchdog.check()
        end = api_lines[1]
        assert end["body"] == "Server stall ended: its request thread did not run for 14 min (3 in flight)"
        assert (end["attributes"]["event"], end["attributes"]["stall_s"]) == ("stall-end", 840.0)  # 839.99 seen
        assert end["attributes"]["stall"] == a["stall"]
    finally:
        release.set()
        loop.call_soon_threadsafe(loop.stop)
        thread.join(HANG_S)
        lat.stop_beat()
        loop.close()


def test_requests_sent_while_a_real_loop_is_blocked_carry_the_block_as_their_wait(api_lines, monkeypatch):
    """A real uvicorn server (the stamped protocol, the middleware, the
    heartbeat) whose event loop the test blocks on an event while requests
    arrive: two on connections already open, one on a connection opened
    during the block. Shows what the fake clocks cannot: that the protocol
    first sees them only after the block, in the turns the heartbeat marks as
    after a stall, so each line counts the block as its wait, the summary
    counts them, and the requests read in one turn are in flight together.

    The watchdog's readings are the test's, not its thread's: one when the
    loop is blocked, one after the block's sleep, and a late reading counts
    (WATCH_SLACK_S past any wait). So the hold it sees is at least the sleep
    however busy the machine, and none is seen outside the block: the test
    does not pass or fail by how promptly a thread is scheduled."""
    import socket
    import time

    import uvicorn

    from src import serving

    block_s = 0.4
    monkeypatch.setattr(al, "BEAT_S", 0.02)
    monkeypatch.setattr(al, "WATCH_S", 0.01)
    monkeypatch.setattr(al, "WATCH_SLACK_S", HANG_S)
    lat = al.reset_for_tests(al.Conf(slow_s=0.0, summary_s=300, stall_s=60.0, lines_per_day=100, stalls_per_day=10))

    async def inner(scope, receive, send):
        if scope["type"] != "http":
            return
        time.sleep(0.01)  # a read that never yields, as the public API's
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
        await send({"type": "http.response.body", "body": b"ok"})

    entered, release = threading.Event(), threading.Event()

    def blocked_on_the_test_s_event():
        entered.set()
        release.wait(HANG_S)

    def ask(sock):
        sock.sendall(b"GET /v3/matches HTTP/1.1\r\nHost: x\r\n\r\n")

    def answer(sock):
        got = b""
        while not got.endswith(b"ok"):
            got += sock.recv(4096)

    async def serve():
        config = uvicorn.Config(al.ApiLatency(inner), host="127.0.0.1", port=0, http=serving.StampedProtocol,
                                lifespan="off", log_level="error")
        server = uvicorn.Server(config)
        config.load()
        server.lifespan = config.lifespan_class(config)
        await server.startup()
        loop = asyncio.get_running_loop()
        lat.start_beat(loop)
        port = server.servers[0].sockets[0].getsockname()[1]

        def client():
            kept = [socket.create_connection(("127.0.0.1", port), timeout=HANG_S) for _ in range(2)]
            for sock in kept:  # set up and answered outside any stall
                ask(sock)
                answer(sock)
            loop.call_soon_threadsafe(blocked_on_the_test_s_event)
            assert entered.wait(HANG_S)
            lat.watchdog.check()  # a stall is the loop held between two readings
            for sock in kept:
                ask(sock)
            new = socket.create_connection(("127.0.0.1", port), timeout=HANG_S)
            ask(new)
            time.sleep(block_s)
            lat.watchdog.check()
            release.set()
            for sock in kept + [new]:
                answer(sock)
                sock.close()

        try:
            await loop.run_in_executor(None, client)
        finally:
            release.set()
            lat.stop_beat()
            server.should_exit = True
            await server.shutdown()
        await al.shutdown()

    try:
        asyncio.run(serve())
        settle()
        slow = by_event(api_lines, "slow")
        assert len(slow) == 5
        before, after = [x["attributes"] for x in slow[:2]], [x["attributes"] for x in slow[2:]]
        # Outside the block the watchdog read nothing, so no wait is counted; in
        # it, the hold is at least the sleep less one heartbeat.
        assert all(a["waited_s"] == 0 and a["timed_from"] == "read" and a["in_flight"] == 0 for a in before), before
        assert all(a["timed_from"] == "stall" and a["waited_s"] >= block_s / 2 for a in after), after
        assert all(a["duration_s"] >= a["waited_s"] for a in after)
        assert sorted(a["in_flight"] for a in after[:2]) == [0, 1]  # read in one turn
        [summary] = by_event(api_lines, "summary")
        s = summary["attributes"]
        assert (s["count"], s["read_after_stall"]) == (5, 3)
        assert s["stalls"] >= 1 and s["stalled_s"] >= block_s / 2
        assert lat.in_flight == 0
    finally:
        al.reset_for_tests()


def test_an_api_slow_note_that_cannot_be_recorded_is_printed_counted_and_changes_no_answer(
    api_lines, clocks, monkeypatch, capsys
):
    """Review finding 11: the note's record write fails (``RecordUnwritable``);
    the interval's lines are sent, the fault is printed and counted in
    ``sentry_drops``, and the request that closed the interval is answered."""
    def unwritable(source, kind):
        raise failures.RecordUnwritable("failures/api.json")

    monkeypatch.setattr(failures, "record_note", unwritable)
    for _ in range(10):
        request(clocks, "/v3/matches", 6.0)
    before = sentry.DROPS
    clocks.wall.t += 300
    request(clocks, "/v3/matches", 0.1).result(HANG_S)
    assert [x["attributes"]["family"] for x in by_event(api_lines, "summary")] == ["match"]
    assert sentry.DROPS == before + 1
    printed = capsys.readouterr()
    assert "RecordUnwritable" in printed.err and "sentry: not sent: API latency line" in printed.out


def _stalled(lat, clocks, seconds):
    """The loop held ``seconds`` while the watchdog reads on time, then the
    loop running again."""
    lat.last_beat = clocks.mono.t
    lat.watchdog.check()
    for _ in range(round(seconds / al.WATCH_S)):
        clocks.mono.t += al.WATCH_S
        lat.watchdog.check()
    lat.last_beat = clocks.mono.t
    lat.watchdog.check()


def test_stalls_are_one_pair_a_minute_and_held_past_the_day_s_ceiling(api_lines, clocks, monkeypatch):
    monkeypatch.setenv("API_STALLS_PER_DAY", "2")
    lat = al.reset_for_tests()
    lat.loop_thread = threading.get_ident()
    lat.in_flight = 1
    _stalled(lat, clocks, 6)
    _stalled(lat, clocks, 6)  # within the minute: folded
    clocks.mono.t += 60
    _stalled(lat, clocks, 6)
    assert [x["attributes"]["event"] for x in api_lines] == ["stall-start", "stall-end"] * 2
    assert api_lines[2]["attributes"]["stalls_folded"] == 1
    clocks.mono.t += 60
    _stalled(lat, clocks, 6)  # past the day's two pairs
    assert len(api_lines) == 4 and lat.watchdog.held == 1
    request(clocks, "/v3/matches", 0.1)
    clocks.wall.t += 300
    request(clocks, "/v3/matches", 0.1).result(HANG_S)
    assert by_event(api_lines, "summary")[0]["attributes"]["stall_pairs_held"] == 1


def test_no_stall_line_without_a_request_in_flight(api_lines, clocks):
    lat = al.LATENCY
    lat.loop_thread = threading.get_ident()
    _stalled(lat, clocks, 600)
    assert api_lines == []


def test_the_stack_is_bounded_and_carries_no_variables():
    def deep(n):
        if n == 0:
            return al.stack_of(threading.get_ident())
        return deep(n - 1)

    frames = deep(60)
    assert len(frames) == al.STACK_FRAMES
    assert all(f.endswith(" deep") for f in frames[1:])
    assert all(":" in f and "=" not in f for f in frames)


def test_each_frame_of_a_stall_s_stack_is_its_own_attribute():
    # Sentry's server-side scrubber replaces a whole value that contains a word such as
    # "auth", "secret" or "credentials" with "[Filtered]" (the stall of Tue 12-15 17:53 PT
    # arrived so): a frame in google/auth/… must cost that frame alone, not the stack.
    frames = ["google/auth/transport/requests.py:193 refresh", "src/google/storage.py:120 list_blobs",
              "main.py:66 __call__"]
    attrs = al.stack_attributes(frames)
    assert attrs == {"stack_00": frames[0], "stack_01": frames[1], "stack_02": frames[2], "frames": 3}
    assert sum("auth" in v for v in attrs.values() if isinstance(v, str)) == 1
    assert al.stack_attributes([]) == {"frames": 0}


def test_a_stall_s_frames_are_scrubbed_of_secrets_like_every_line(api_lines, monkeypatch):
    monkeypatch.setattr(sentry, "_secrets", lambda: ("s3cr3tvalue",))
    sentry.api_line("Server stalled", al.stack_attributes(["x/s3cr3tvalue.py:1 f", "main.py:2 g"]))
    [line] = api_lines
    assert line["attributes"]["stack_00"] == "x/[removed].py:1 f"
    assert line["attributes"]["stack_01"] == "main.py:2 g"


# --- the open runs ------------------------------------------------------------------------


def test_a_run_is_open_from_its_start_to_its_end_and_a_joined_run_adds_none(clocks):
    assert open_runs.snapshot() == []
    with failures.run("tick") as run:
        with failures.run("cycle-current"):
            assert open_runs.snapshot() == [("tick", run.id, clocks.mono.t)]
    assert open_runs.snapshot() == []
    with pytest.raises(LookupError):
        with failures.run("tick"):
            raise LookupError("stopped")
    assert open_runs.snapshot() == []


# --- the server process ------------------------------------------------------------------


def test_the_image_starts_gunicorn_with_the_stamping_worker():
    from src import serving

    assert "-k src.serving.Worker " in (BACKEND / "Dockerfile").read_text()
    assert serving.Worker.CONFIG_KWARGS["http"] is serving.StampedProtocol


def test_the_stamped_protocol_gives_each_request_the_moment_it_was_read():
    """A real uvicorn server on a local port with the stamped protocol: the app sees
    when its request's bytes were read."""
    import time

    import uvicorn

    from src import serving

    seen = []

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        seen.append((serving.RECEIVED.get(), time.monotonic()))
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def main_():
        config = uvicorn.Config(app, host="127.0.0.1", port=0, http=serving.StampedProtocol,
                                lifespan="off", log_level="error")
        server = uvicorn.Server(config)
        config.load()
        server.lifespan = config.lifespan_class(config)  # as Server.serve does
        await server.startup()
        port = server.servers[0].sockets[0].getsockname()[1]
        before = time.monotonic()
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        await writer.drain()
        answer = await asyncio.wait_for(reader.read(), HANG_S)
        writer.close()
        server.should_exit = True
        await server.shutdown()
        return before, answer

    before, answer = asyncio.run(main_())
    assert answer.startswith(b"HTTP/1.1 200")
    [(received, at_app)] = seen
    assert received is not None and before <= received.t <= at_app and received.counted
