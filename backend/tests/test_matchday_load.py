"""The client load of the match-day rehearsal (the design, "The client load")."""
import gzip
import json
import threading
from datetime import datetime
from pathlib import Path
from queue import Queue
from urllib.parse import parse_qsl, urlsplit

from matchday.conductor import CLIENT_CAP, IN_FLIGHT, ClientCounts, Lane
from matchday.load import bursts, recorded, size_of, user_agent, written
from matchday.load.watch import Watch
from matchday.stand_in.timeline import Appearance
from matchday.traffic import template_of
from src.clock import parse_plan

DATA = Path(__file__).resolve().parent / "data"
SAMPLE = DATA / "matchday_traffic_sample.jsonl"
START = 1_800_000_000.0  # a wall time in seconds
PLAN = parse_plan(json.dumps({
    "start_wall": "2027-01-05T16:00:00Z",
    "segments": [{"from": "2026-03-21T16:00:00Z", "to": "2026-03-21T16:30:00Z", "rate": 1},
                 {"from": "2026-03-21T16:30:00Z", "to": "2026-03-21T17:30:00Z", "rate": 3}]}))


def utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def appearance(match, at, red=100, blue=90, correction=False):
    return Appearance(match=match, event=match.split("_")[0], at=utc(at), correction=correction,
                      red_score=red, blue_score=blue)


def test_recorded_traffic_at_five_times():
    lines = recorded.read_export(gzip.compress(SAMPLE.read_bytes()))
    # One pass of the day at five times lasts 17,280 s; the run here is a pass and a half.
    replay = recorded.plan(lines, 2026, 5, START, START + 1.5 * 17_280)
    assert (replay.day, replay.day_requests) == ("2026-12-16", 7)
    # A later season by year, by event key in the query and by year in the path; team 2027
    # is a team, not a season.
    assert replay.left_out_later_season == 3
    got = [(s.at_s - START, s.client, s.method, s.path) for s in replay.sends]
    assert got == [
        (2.0, "aaaaaaaaaaaa", "GET", "/v3/team_years?year=2026&limit=1000&offset=0"),
        (4.0, "aaaaaaaaaaaa", "GET", "/v3/team/2027"),
        (8_640.0, "cccccccccccc", "GET", "/v3/event/2026casj"),
        (17_278.0, "aaaaaaaaaaaa", "HEAD", "/v3/"),
        # The day again from its start, until the run's end.
        (17_282.0, "aaaaaaaaaaaa", "GET", "/v3/team_years?year=2026&limit=1000&offset=0"),
        (17_284.0, "aaaaaaaaaaaa", "GET", "/v3/team/2027"),
    ]
    assert {s.kind for s in replay.sends} == {"recorded"}


def test_clients_per_kind():
    assert user_agent("recorded", "aaaaaaaaaaaa") == "statbotics-matchday/1 kind=recorded c=aaaaaaaaaaaa"
    assert user_agent("written", "2026casj") == "statbotics-matchday/1 kind=written c=2026casj"
    assert user_agent("burst", "burst") == "statbotics-matchday/1 kind=burst c=burst"
    assert user_agent("watch", "2026casj") == "statbotics-matchday/1 kind=watch c=2026casj"
    # The tick carries Cloud Scheduler's user agent first, as the pipeline reads it.
    assert user_agent("tick", "conductor").startswith("Google-Cloud-Scheduler statbotics-matchday/1 kind=tick")
    apps = [appearance("2026casj_qm1", "2026-03-21T16:00:00Z"), appearance("2026txhou_qm1", "2026-03-21T16:01:00Z")]
    teams = {"2026casj_qm1": list("123456"), "2026txhou_qm1": list("789012")}
    assert {(s.kind, s.client) for s in written.plan(apps, teams, PLAN, 1)} == {
        ("written", "2026casj"), ("written", "2026txhou")}
    assert {(s.kind, s.client) for s in bursts.plan(START, START + 1, 2026)} == {("burst", "burst")}
    assert Watch(apps[0], START).client == "2026casj"


def test_sizes_as_the_worker_classes():
    assert size_of("/v3/matches?year=2026&limit=1000&offset=0") == "bulk"
    assert size_of("/v3/matches?limit=1000&limit=10") == "ordinary"  # the last value counts
    assert size_of("/v3/matches?limit=10") == "ordinary"
    assert size_of("/v3/match/2026casj_qm1?limit=1000") == "ordinary"  # not a list route


def test_written_requests_are_routes():
    routes = {r["path"]: set(r["query_params"]) for r in json.loads((DATA / "api_routes.json").read_text())}
    matches = [{"key": "2026casj_qm1", "alliances": {"red": {"team_keys": ["frc1", "frc2", "frc3"]},
                                                     "blue": {"team_keys": ["frc4", "frc5", "frc254"]}}}]
    teams = written.teams_of_matches(matches)
    assert teams == {"2026casj_qm1": ["1", "2", "3", "4", "5", "254"]}
    # One appearance at real pace, one in the fast stretch; the event is in play between.
    apps = [appearance("2026casj_qm1", "2026-03-21T16:10:00Z"),
            appearance("2026casj_qm1", "2026-03-21T16:40:00Z")]
    sends = written.plan(apps, teams, PLAN, seed=7)
    for s in sends:
        split = urlsplit(s.path)
        template = template_of(split.path)
        assert template in routes, s.path
        assert {k for k, _ in parse_qsl(split.query)} <= routes[template], s.path
    per_appearance = len(written.appearance_paths("2026casj_qm1", "2026casj", teams["2026casj_qm1"]))
    assert per_appearance == 15
    minutes = 31  # 16:10 to 16:40 inclusive
    assert len(sends) == 2 * per_appearance + 2 * minutes
    # Each appearance's requests fall in its next ten rehearsal minutes: ten wall minutes at
    # real pace, a third of that in the fast stretch.
    first = utc("2027-01-05T16:10:00Z").timestamp()
    fast = utc("2027-01-05T16:33:20Z").timestamp()  # 16:40 rehearsal
    only_after = [s.at_s for s in sends if s.path.startswith(("/v3/match/", "/v3/team_event/", "/v3/matches"))]
    assert len(only_after) == 28
    assert sum(1 for t in only_after if first <= t < first + 600) == 14
    assert sum(1 for t in only_after if fast <= t < fast + 200) == 14
    assert sends == sorted(sends)
    assert sends == written.plan(apps, teams, PLAN, seed=7)  # the same seed, the same plan


def test_bursts_33_pages():
    sends = bursts.plan(START, START + 1500, 2026)
    assert sorted({s.at_s - START for s in sends}) == [0.0, 600.0, 1200.0]
    first = [s for s in sends if s.at_s == START]
    assert len(first) == 33
    assert [s.path for s in first][::32] == ["/v3/matches?year=2026&limit=1000&offset=0",
                                             "/v3/matches?year=2026&limit=1000&offset=32000"]
    assert {size_of(s.path) for s in sends} == {"bulk"}


def match_answer(red, blue):
    return json.dumps({"key": "2026casj_qm1", "result": {"red_score": red, "blue_score": blue}}).encode()


def test_watch_ends_when_score_shows():
    w = Watch(appearance("2026casj_qm1", "2026-03-21T16:10:00Z", red=101, blue=90, correction=False), START)
    assert w.first_poll_s() == START
    assert w.answered(START, START + 0.2, 200, match_answer(None, None)) == START + 15
    # A 429 is followed by the next poll; a slow answer by a poll at once.
    assert w.answered(START + 15, START + 15.1, 429, b'{"detail": "Too Many Requests"}') == START + 30
    assert w.answered(START + 30, START + 50, None, b"") == START + 50
    # The recorded score is not the one that appeared (a correction's wrong score first).
    assert w.answered(START + 50, START + 50.3, 200, match_answer(100, 90)) == START + 65
    assert w.answered(START + 65, START + 65.4, 200, match_answer(101, 90)) is None
    s = w.score("2026-03-21T16:10:00.000Z")
    assert (s.visible_wall, s.polls, s.correction) == ("2027-01-15T08:01:05.400Z", 5, False)

    never = Watch(appearance("2026casj_qm2", "2026-03-21T16:20:00Z"), START)
    t, polls = START, 0
    while t is not None:
        t, polls = never.answered(t, t + 0.1, 200, match_answer(None, None)), polls + 1
    assert polls == 120  # every 15 s for 30 minutes
    assert never.score("2026-03-21T16:20:00.000Z").visible_wall is None


def test_in_flight_cap():
    results, wake = Queue(), threading.Event()
    lane = Lane(IN_FLIGHT, results, wake)
    inside, most, release = [0], [0], threading.Event()
    cond = threading.Condition()

    def call():
        with cond:
            inside[0] += 1
            most[0] = max(most[0], inside[0])
            cond.notify_all()
        release.wait(5)
        with cond:
            inside[0] -= 1
        return 1

    for i in range(100):
        lane.submit(i, call)
    with cond:
        assert cond.wait_for(lambda: inside[0] == IN_FLIGHT, timeout=5)
    assert most[0] == IN_FLIGHT
    release.set()
    lane.shutdown()
    assert results.qsize() == 100 and most[0] == IN_FLIGHT

    # A client's requests past the rehearsal Worker's cap wait in its queue.
    counts = ClientCounts()
    key = ("burst", "burst")
    assert [counts.enter(key) for _ in range(CLIENT_CAP + 2)] == [False] * CLIENT_CAP + [True, True]
    assert counts.enter(("watch", "2026casj")) is False
    for _ in range(CLIENT_CAP + 2):
        counts.leave(key)
    assert counts.enter(key) is False
