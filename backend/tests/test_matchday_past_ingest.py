"""A past-season run's ingest over the stand-in holding two recordings: the 2026 slice as the
main recording and a 2025 recording made by the past-season recorder (`matchday.record_past`,
its command line, into the suite's fake rehearsal bucket) from a small planted archive in
production's form. The run's own asking (`src.watcher.past_run.ask_season`, which asks TBA's
team pages, the season's events and districts, every event's four paths and every district's
team list, and stops at the first path not answered) is driven through the stand-in's HTTP
application with the reader's own session.

What it shows that no faster test can: the recorder's output, the stand-in's ownership of
paths and the past-season run's list of paths are three programs; only the run asking the
stand-in over the recorder's recording shows they agree, so an observation run can watch a
past-season run of 2025 ingest to its end."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict
from starlette.testclient import TestClient

import src.tba.main as tba_main
from matchday import record_past
from matchday import recording as rec_mod
from matchday.recording import Recording
from matchday.stand_in.app import StandIn, make_app
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Slow
from src import failures
from src.clock import Plan, Segment
from src.watcher import past_run, season
from tests import past_archive
from tests.fake_gcs import FakeBucket

SLICE = Path(__file__).parent / "data" / "matchday" / "2026-03-21"
NOON = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)
FAR = datetime(2020, 1, 1, tzinfo=timezone.utc)
KEY = "stand-in-key"
PREFIX = "http://stand-in.test/api/v3/"
INTO = "gs://statbotics-matchday/recordings/2025/"


class App(BaseAdapter):
    """The reader's session sent to the stand-in's HTTP application."""

    def __init__(self, client: TestClient) -> None:
        super().__init__()
        self.client = client

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        got = self.client.get("/api/v3/" + request.url[len(PREFIX):], headers=dict(request.headers))
        r = requests.Response()
        r.status_code = got.status_code
        r.headers = CaseInsensitiveDict(got.headers)
        r._content = got.content
        r.encoding = "utf-8"
        r.url = request.url
        r.request = request
        return r

    def close(self) -> None:
        return None


def recorded_2025(tmp_path, leave_out=(), fetch=None):
    """The planted archive in production's bucket, made into a recording by the recorder's
    command line (the paths it lacks asked of `fetch`, TBA's stand-in here), read back from the
    rehearsal bucket as the stand-in opens it."""
    prod, rehearsal = FakeBucket(), FakeBucket()
    prod.name, rehearsal.name = "statbotics-staging-site", "statbotics-matchday"
    prod.put(record_past.archive_object(2025), past_archive.pack(tmp_path / "cache", past_archive.answers(), leave_out))
    buckets = {prod.name: prod, rehearsal.name: rehearsal}
    record_past.main(["--season", "2025", "--production", prod.name, "--into", INTO, "--project", "p"],
                     open_bucket=lambda name, project: buckets[name], fetch=fetch, now=lambda: "2026-12-26T13:00:00Z")
    return Recording.open(INTO, bucket=rehearsal)


@pytest.fixture
def stand_in_with(monkeypatch):
    def start(past):
        quiet = Disturbances(1, Clump(FAR, FAR, 900), Slow(FAR, FAR, 500, 3000, 0.0), Corrections(0.0, 600))

        async def no_wait(s):
            return None

        s = StandIn(KEY, Plan(NOON, (Segment(NOON, NOON.replace(year=2027), 1),)), quiet,
                    opener=lambda: Recording.open(str(SLICE)), past_opener=lambda: (past,),
                    wall=lambda: NOON, sleep=no_wait)
        client = TestClient(make_app(s))
        client.__enter__()
        session = requests.Session()
        session.headers["X-TBA-Auth-Key"] = KEY
        session.mount(PREFIX, App(client))
        monkeypatch.setattr(tba_main, "session", session)
        monkeypatch.setattr(tba_main, "read_prefix", PREFIX)
        return s, client

    started = []
    yield lambda past: started.append(start(past)) or started[-1]
    for _, client in started:
        client.__exit__(None, None, None)


def test_a_past_season_run_s_ingest_asks_every_path_and_the_stand_in_answers_each(tmp_path, monkeypatch, stand_in_with):
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    past = recorded_2025(tmp_path)
    s, client = stand_in_with(past)
    answers = past_run.ask_season(2025, 0)
    expected = set(season.team_pages()) | set(past_archive.answers())
    assert set(answers.held) == expected
    for path in past.paths():
        assert answers.held[path].raw == past.answer(path)[1], path
    # TBA's team pages from the main recording, the season's paths from the 2025 recording.
    assert answers.held["teams/0"].raw == s.recording.answer("teams/0")[1]
    assert client.get("/_stand-in/unrecorded").json() == []


def test_a_path_the_archive_lacks_is_asked_of_tba_and_the_run_ingests_to_its_end(tmp_path, monkeypatch, stand_in_with):
    # Production's archive of 2025 lacked 296 paths the run asks (Sat 2026-12-26), each of which
    # stopped the run over the stand-in: the recorder asks each of TBA, so the run asks every
    # path and the stand-in answers each, TBA's bytes for the completed one.
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    lacking = "event/2025bbb/rankings"
    tba_body = record_past.body_of(past_archive.answers()[lacking])
    asked = []
    past = recorded_2025(tmp_path, leave_out=[lacking], fetch=lambda path: asked.append(path) or (200, tba_body, 20))
    assert asked == [lacking]
    _, client = stand_in_with(past)
    answers = past_run.ask_season(2025, 0)
    assert answers.held[lacking].raw == tba_body
    assert client.get("/_stand-in/unrecorded").json() == []


def test_a_path_the_recording_lacks_stops_the_run_and_is_listed(tmp_path, monkeypatch, stand_in_with):
    # A recording without a path the run asks (here one made from the archive alone, before its
    # completion) stops the run: the stand-in answers it "not recorded" and the run, which
    # computes no season from fewer answers, stops.
    monkeypatch.setenv("RELEASE_COMMIT", "f" * 40)
    raw = past_archive.pack(tmp_path / "cache", past_archive.answers(), ["event/2025bbb/rankings"])
    got = record_past.convert(raw, 2025, "2026-12-20T09:30:05Z", "rec")
    rehearsal = FakeBucket()
    rehearsal.name = "statbotics-matchday"
    rec_mod.write(INTO, got.manifest, got.bodies, bucket=rehearsal)
    _, client = stand_in_with(Recording.open(INTO, bucket=rehearsal))
    with pytest.raises(past_run.Unanswered, match="event/2025bbb/rankings"):
        with failures.run(past_run.SOURCE, season=2025):
            past_run.ask_season(2025, 0)
    assert client.get("/_stand-in/unrecorded").json() == ["event/2025bbb/rankings"]
