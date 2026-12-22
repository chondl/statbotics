"""The conductor of the match-day rehearsal (the design, "How it is started", "The
observations", "How it fails"). A whole run goes by on a clock the test moves, every call
answered at once by fake servers."""
import json
from datetime import date, datetime

import pytest

from matchday import conductor as cd
from matchday import observations as obs
from matchday.load import Send
from matchday.stand_in.timeline import Appearance
from src.clock import parse_plan
from tests.fake_gcs import FakeBucket

PLAN_JSON = {"start_wall": "2027-01-05T16:00:00Z",
             "segments": [{"from": "2026-03-22T04:00:00Z", "to": "2026-03-22T04:20:00Z", "rate": 1},
                          {"from": "2026-03-22T04:20:00Z", "to": "2026-03-22T05:50:00Z", "rate": 6}]}
PLAN = parse_plan(json.dumps(PLAN_JSON))
ADDRESS = "api-matchday.example"
PIPELINE = "https://pipeline.example"
STAND_IN = "https://stand-in.example"
TOKEN = "test-token"
JSON = {"content-type": "application/json"}


def utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def wall(text):
    return utc(text).timestamp()


class Clock:
    def __init__(self, s):
        self.s = s

    def now_s(self):
        return self.s

    def wait(self, seconds, wake):
        self.s += seconds


class Servers:
    """The pipeline, the stand-in and the rehearsal Worker, answering by the clock."""

    def __init__(self, clock):
        self.clock = clock
        self.sent = []
        self.gate = lambda t: {"status": "skipped"}
        self.gate_http = lambda t: 200
        self.unrecorded = lambda t: []
        self.meta = lambda t: (200, {"in_force": 3, "writing": None, "committed_at": "2027-01-05T15:00:00.000Z"})
        self.visible_from = wall("2027-01-05T16:12:00Z")

    def __call__(self, method, url, headers, timeout):
        t = self.clock.now_s()
        self.sent.append((t, method, url, dict(headers), timeout))
        if url == f"{PIPELINE}/v3/site/update_curr_year":
            return cd.Answer(self.gate_http(t), JSON, json.dumps(self.gate(t)).encode(), 0.3)
        if url.startswith(f"{PIPELINE}/v3/data/"):
            return cd.Answer(200, JSON, b'{"status": "success"}', 40.0)
        if url == f"{STAND_IN}/_stand-in/unrecorded":
            return cd.Answer(200, JSON, json.dumps(self.unrecorded(t)).encode(), 0.01)
        if url == f"https://{ADDRESS}/_row-store/main/meta":
            assert headers["authorization"] == f"Bearer {TOKEN}"
            status, meta = self.meta(t)
            return cd.Answer(status, JSON, json.dumps(meta).encode(), 0.05)
        path = url[len(f"https://{ADDRESS}"):]
        if path == "/v3/match/2026casj_qm1":
            score = (101, 90) if t >= self.visible_from else (None, None)
            body = json.dumps({"result": {"red_score": score[0], "blue_score": score[1]}}).encode()
            return cd.Answer(200, {"x-row-store-rows-read": "1"}, body, 0.1)
        if path.startswith("/v3/matches?year=2026&limit=1000"):
            return cd.Answer(429, JSON, b'{"detail": "Too Many Requests"}', 30.0)
        if path == "/v3/event/2026casj":
            return cd.Answer(200, JSON, b"{}", 0.02)  # from Cloudflare's cache: no row store headers
        return cd.Answer(None, {}, b"", 60.0)


def config():
    return cd.Config(run="2026-03-22-20270105T1600Z", day=date(2026, 3, 22), address=ADDRESS, pipeline="google",
                     pipeline_url=PIPELINE, stand_in=STAND_IN, plan=PLAN, plan_json=PLAN_JSON, disturbances_json={"seed": 1},
                     window=(utc("2026-03-22T04:00:00Z"), utc("2026-03-22T05:50:00Z")),
                     real_pace=(utc("2026-03-22T04:00:00Z"), utc("2026-03-22T04:20:00Z")), release="abc123",
                     traffic_file="traffic/sample.jsonl.gz", multiplier=5, row_store_token=TOKEN)


def conduct(sends=(), appearances=(), setup=None, started="2027-01-05T15:59:00Z"):
    clock = Clock(wall(started))
    servers = Servers(clock)
    if setup:
        setup(servers)
    bucket = FakeBucket()
    c = cd.Conductor(config(), http=servers, clock=clock, bucket=bucket, threads=False)
    code = c.run(list(sends), list(appearances), left_out_later_season=2)
    run = config().run
    return code, servers, {name: obs.read_file(bucket, run, name) for name in obs.FILES}, obs.read_run(bucket, run)


def test_ticks_and_daily_jobs():
    code, servers, files, info = conduct()
    assert code == 0 and info.stopped is None
    ticks = [x for x in servers.sent if x[2].endswith("/v3/site/update_curr_year")]
    # Every five wall minutes on the minute, from the plan's start to its end (16:35).
    assert [datetime.utcfromtimestamp(x[0]).strftime("%H:%M:%S") for x in ticks] == [
        f"16:{m:02d}:00" for m in range(0, 40, 5)]
    assert {x[3]["user-agent"] for x in ticks} == {"Google-Cloud-Scheduler statbotics-matchday/1 kind=tick c=conductor"}
    # The blob collection (04:30 UTC) is in the window, sent at its rehearsal time; the TBA
    # sweep (05:30) reads paths outside the recording and is named as not sent.
    jobs = [x for x in servers.sent if "/v3/data/" in x[2]]
    assert [(x[0], x[2]) for x in jobs] == [(wall("2027-01-05T16:21:40Z"), f"{PIPELINE}/v3/data/gc_blobs")]
    assert info.daily_jobs_not_sent == ("job-tba-sweep",)
    assert (info.pipeline, info.pipeline_host, info.left_out_later_season) == ("google", PIPELINE, 2)
    lines = files["ticks"]
    assert len(lines) == 9
    gc = next(x for x in lines if x.route == "/v3/data/gc_blobs")
    assert (gc.wall, gc.rehearsal, gc.http, gc.status, gc.seconds) == (
        "2027-01-05T16:21:40.000Z", "2026-03-22T04:30:00.000Z", 200, "success", 40.0)
    assert lines[0].rehearsal == "2026-03-22T04:00:00.000Z" and lines[0].status == "skipped"

    # While the starting data is made: a tick a minute until one answers skipped with no
    # cycle running.
    clock = Clock(wall("2027-01-05T15:00:00Z"))
    servers = Servers(clock)
    answers = iter([{"status": "backgrounded", "reason": "snapshot-absent"},
                    {"status": "skipped", "reason": "pipeline-busy"}, {"status": "skipped"}])
    servers.gate = lambda t: next(answers)
    assert cd.morning(PIPELINE, STAND_IN, http=servers, clock=clock) == 0
    gate = [x for x in servers.sent if x[2].startswith(PIPELINE)]
    assert [x[0] - wall("2027-01-05T15:00:00Z") for x in gate] == [0, 60, 120]
    # The stand-in's list of unrecorded paths is read after every morning tick: a path the
    # morning asked and the recording lacks stops it, before a redeploy could forget it.
    assert sum(1 for x in servers.sent if x[2] == f"{STAND_IN}/_stand-in/unrecorded") == 3
    clock = Clock(wall("2027-01-05T15:00:00Z"))
    servers = Servers(clock)
    servers.gate = lambda t: {"status": "backgrounded", "reason": "snapshot-absent"}
    servers.unrecorded = lambda t: ["district/2026zz/teams"]
    assert cd.morning(PIPELINE, STAND_IN, http=servers, clock=clock) == 1


def test_stops_and_says_why():
    def gate_fails(servers):
        servers.gate_http = lambda t: 503 if t >= wall("2027-01-05T16:10:00Z") else 200

    code, servers, files, info = conduct(setup=gate_fails)
    assert code == 1
    assert info.stopped == "the pipeline's gate answered 5xx or nothing 3 ticks running (last 503)"
    assert [x.http for x in files["ticks"]] == [200, 200, 503, 503, 503]

    # A conductor that starts after the plan's start refuses the run: nothing is sent.
    code, servers, files, info = conduct(started="2027-01-05T16:05:00Z")
    assert code == 1 and info.stopped.startswith("the conductor started 300 s after the plan's start")
    assert servers.sent == []

    # A tick no answer came to counts as a 5xx does: nothing never lets the run go on.
    def gate_silent(servers):
        servers.gate_http = lambda t: (None if t >= wall("2027-01-05T16:15:00Z") else 503) \
            if t >= wall("2027-01-05T16:10:00Z") else 200

    code, servers, files, info = conduct(setup=gate_silent)
    assert code == 1 and info.stopped.endswith("3 ticks running (last None)")

    def unrecorded(servers):
        servers.unrecorded = lambda t: ["team/frc9999/media/2026"] if t >= wall("2027-01-05T16:05:00Z") else []

    code, _, files, info = conduct(setup=unrecorded)
    assert code == 1 and len(files["ticks"]) == 2
    assert info.stopped == "the stand-in was asked a path it has not recorded: team/frc9999/media/2026 (1 in all)"

    def meta_refused(servers):
        servers.meta = lambda t: (401, {"detail": "no"}) if t >= wall("2027-01-05T16:00:10Z") else (
            200, {"in_force": 3, "writing": None, "committed_at": None})

    code, servers, _, info = conduct(setup=meta_refused)
    assert code == 1
    assert info.stopped == ("the rehearsal address is not answered by the rehearsal Worker's test address"
                            " (its meta read answered 401)")
    assert max(x[0] for x in servers.sent) == wall("2027-01-05T16:00:10Z")  # nothing sent after the stop


def test_no_answer_is_status_none():
    import requests

    class Session:
        def __init__(self, raises):
            self.raises = raises

        def request(self, method, url, **kw):
            raise self.raises

    ticks = iter([0.0, 30.0, 100.0, 101.0, 200.0])
    http = cd.RequestsHttp(now_s=lambda: next(ticks))
    http._local.session = Session(requests.Timeout("read timed out"))
    assert http("GET", "https://x.example/v3/", {}, 30) == cd.Answer(None, {}, b"", 30.0, "Timeout")
    http._local.session = Session(requests.ConnectionError("refused"))
    assert http("GET", "https://x.example/v3/", {}, 30) == cd.Answer(None, {}, b"", 1.0, "ConnectionError")
    # A body cut off mid-answer is no answer too, named, and never ends the run.
    ticks = iter([0.0, 2.0, 3.0])
    http = cd.RequestsHttp(now_s=lambda: next(ticks))
    http._local.session = Session(requests.exceptions.ChunkedEncodingError("cut off"))
    assert http("GET", "https://x.example/v3/", {}, 30) == cd.Answer(None, {}, b"", 2.0, "ChunkedEncodingError")
    # Anything else is no part of "no answer" and goes up.
    http._local.session = Session(ValueError("a defect"))
    with pytest.raises(ValueError):
        http("GET", "https://x.example/v3/", {}, 30)


def test_publishes_seen_at_the_row_store():
    w = cd.PublishWatcher()
    assert w.see("t0", {"in_force": 3, "writing": None, "committed_at": "c3"}) == []
    assert w.see("t1", {"in_force": 3, "writing": 4, "committed_at": "c3"}) == []
    assert w.see("t2", {"in_force": 3, "writing": 4, "committed_at": "c3"}) == []
    assert w.see("t3", {"in_force": 4, "writing": None, "committed_at": "c4"}) == [obs.Publish(4, "t1", "c4")]
    # Opened and committed between two reads: its window starts at the read before.
    assert w.see("t4", {"in_force": 5, "writing": None, "committed_at": "c5"}) == [obs.Publish(5, "t3", "c5")]
    # Seen open, then passed over by a later publish's commit.
    assert w.see("t5", {"in_force": 5, "writing": 6, "committed_at": "c5"}) == []
    assert w.see("t6", {"in_force": 5, "writing": 7, "committed_at": "c5"}) == []
    assert w.see("t7", {"in_force": 7, "writing": None, "committed_at": "c7"}) == [
        obs.Publish(6, "t5", None), obs.Publish(7, "t6", "c7")]
    assert w.see("t8", {"in_force": 7, "writing": 8, "committed_at": "c7"}) == []
    assert w.end() == [obs.Publish(8, "t8", None)]


def test_requests_scores_and_publishes_recorded():
    def publishes(servers):
        def meta(t):
            if t < wall("2027-01-05T16:11:00Z"):
                return 200, {"in_force": 3, "writing": None, "committed_at": "c3"}
            if t < wall("2027-01-05T16:11:30Z"):
                return 200, {"in_force": 3, "writing": 4, "committed_at": "c3"}
            return 200, {"in_force": 4, "writing": None, "committed_at": "2027-01-05T16:11:31.000Z"}

        servers.meta = meta

    start = wall("2027-01-05T16:00:00Z")
    sends = [Send(start + 30, "recorded", "aaaaaaaaaaaa", "/v3/event/2026casj"),
             Send(start + 31, "burst", "burst", "/v3/matches?year=2026&limit=1000&offset=0"),
             Send(start + 32, "written", "2026casj", "/v3/team/254"),
             Send(wall("2027-01-05T16:40:00Z"), "recorded", "aaaaaaaaaaaa", "/v3/event/2026casj")]  # past the end
    app = Appearance(match="2026casj_qm1", event="2026casj", at=utc("2026-03-22T04:10:00Z"), correction=False,
                     red_score=101, blue_score=90)
    code, servers, files, info = conduct(sends, [app], setup=publishes)
    assert code == 0
    reqs = files["requests"]
    plain = [(r.kind, r.client, r.size, r.status, r.cached, r.queued) for r in reqs if r.kind != "watch"]
    assert plain == [("recorded", "aaaaaaaaaaaa", "ordinary", 200, True, False),
                     ("burst", "burst", "bulk", 429, False, False),
                     ("written", "2026casj", "ordinary", None, False, False)]
    watches = [r for r in reqs if r.kind == "watch"]
    # Polls every 15 s from the appearance (16:10) until the score shows from 16:12.
    assert len(watches) == 9 and watches[-1].wall == "2027-01-05T16:12:00.000Z"
    assert {(r.client, r.cached) for r in watches} == {("2026casj", False)}
    assert files["scores"] == [obs.Score(match="2026casj_qm1", correction=False,
                                         appeared_wall="2027-01-05T16:10:00.000Z",
                                         appeared_rehearsal="2026-03-22T04:10:00.000Z",
                                         visible_wall="2027-01-05T16:12:00.100Z", polls=9)]
    assert files["publishes"] == [obs.Publish(4, "2027-01-05T16:11:00.000Z", "2027-01-05T16:11:31.000Z")]
    ua = {x[3]["user-agent"] for x in servers.sent if "/v3/team/254" in x[2]}
    assert ua == {"statbotics-matchday/1 kind=written c=2026casj"}
    # The run goes on until the watch's 30 minutes could have passed: ticks to 16:40.
    assert max(x[0] for x in servers.sent if "update_curr_year" in x[2]) == wall("2027-01-05T16:40:00Z")
