"""The recorder and the recording's form (the match-day rehearsal's design, "The recording")."""
import ast
import inspect
import json

import pytest

from matchday import record, recording
from matchday.recording import Recording
from src.tba import read_tba
from tests.fake_gcs import FakeBucket


def dumps(data):
    return json.dumps(data).encode()


EVENTS = [
    {"key": "2026aaa", "district": {"key": "2026dd", "abbreviation": "dd"}},
    {"key": "2026bbb", "district": None},
]


class FakeTBA:
    """TBA as the recorder meets it: bodies by path, a status by path, and a time each."""

    def __init__(self, teams_pages=2):
        self.bodies = {
            "events/2026": dumps(EVENTS),
            "districts/2026": dumps([{"key": "2026dd", "abbreviation": "dd"}]),
            "district/2026dd/teams": dumps([{"key": "frc1"}, {"key": "frc2"}]),
        }
        for e in EVENTS:
            k = e["key"]
            self.bodies[f"event/{k}/matches"] = dumps([{"key": f"{k}_qm1"}])
            self.bodies[f"event/{k}/rankings"] = b"null"
            self.bodies[f"event/{k}/alliances"] = b"null"
            self.bodies[f"event/{k}/teams/simple"] = dumps([{"key": "frc1"}, {"key": "frc3"}])
        for page in range(60):
            teams = [{"key": f"frc{page * 10 + i}"} for i in range(1, 4)] if page < teams_pages else []
            self.bodies[f"teams/{page}"] = dumps(teams)
        self.statuses = {"event/2026bbb/rankings": 404}
        self.asked = []

    def __call__(self, path):
        self.asked.append(path)
        status = self.statuses.get(path, 200)
        body = b'{"Errors":[{"path":"not found"}]}' if status == 404 else self.bodies[path]
        return status, body, 100 + len(self.asked)


def test_recorder_keeps_status_and_bytes(tmp_path):
    tba = FakeTBA()
    manifest, bodies = record.record(tba, 2026, "2026-12-22T18:00:00Z", "abcdef012345")
    # Every path family of the design, once each.
    assert len(tba.asked) == len(set(tba.asked)) == len(bodies)
    assert {"events/2026", "districts/2026", "district/2026dd/teams"} <= set(bodies)
    for k in ("2026aaa", "2026bbb"):
        for tail in ("matches", "rankings", "alliances", "teams/simple"):
            assert f"event/{k}/{tail}" in bodies
    # Bytes as TBA sent them, the status kept, a 404 kept as a 404.
    assert bodies["event/2026aaa/matches"] == tba.bodies["event/2026aaa/matches"]
    assert manifest.paths["event/2026bbb/rankings"].status == 404
    assert manifest.paths["event/2026aaa/rankings"].status == 200
    assert manifest.paths["events/2026"].sha256 == recording.sha256(tba.bodies["events/2026"])
    assert list(manifest.answer_ms) == [100 + i for i in range(1, len(tba.asked) + 1)]
    # Written and opened again, locally and in a bucket, it answers the same.
    recording.write(str(tmp_path), manifest, bodies)
    bucket = FakeBucket()
    recording.write("gs://inputs/recordings/2026/", manifest, bodies, bucket=bucket)
    assert "recordings/2026/event/2026aaa/matches.json" in bucket.objects
    for rec in (Recording.open(str(tmp_path)), Recording.open("gs://inputs/recordings/2026", bucket=bucket)):
        assert rec.manifest == manifest
        assert rec.answer("event/2026bbb/rankings") == (404, b'{"Errors":[{"path":"not found"}]}')
        assert rec.answer("event/2026zzz/matches") is None
        assert rec.paths() == sorted(bodies)


def test_team_pages_until_empty_and_every_page_the_pipeline_reads():
    few = FakeTBA(teams_pages=2)
    _, bodies = record.record(few, 2026, "2026-12-22T18:00:00Z", "x")
    assert sorted(int(p.split("/")[1]) for p in bodies if p.startswith("teams/")) == list(range(50))
    many = FakeTBA(teams_pages=52)
    _, bodies = record.record(many, 2026, "2026-12-22T18:00:00Z", "x")
    assert max(int(p.split("/")[1]) for p in bodies if p.startswith("teams/")) == 52


def test_team_pages_match_the_pipeline():
    # read_tba.get_teams reads `for i in range(TEAM_PAGES)`.
    tree = ast.parse(inspect.getsource(read_tba.get_teams))
    ranges = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "range"]
    assert [ast.literal_eval(r.args[0]) for r in ranges] == [record.TEAM_PAGES]


def test_an_outage_stops_the_recording():
    tba = FakeTBA()
    tba.statuses["event/2026aaa/alliances"] = 503
    with pytest.raises(record.Unrecordable, match="503 for event/2026aaa/alliances"):
        record.record(tba, 2026, "2026-12-22T18:00:00Z", "x")


def test_open_refuses_a_body_that_does_not_match(tmp_path):
    manifest, bodies = record.record(FakeTBA(), 2026, "2026-12-22T18:00:00Z", "x")
    recording.write(str(tmp_path), manifest, bodies)
    (tmp_path / "events" / "2026.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="events/2026"):
        Recording.open(str(tmp_path))
    (tmp_path / "events" / "2026.json").unlink()
    with pytest.raises(FileNotFoundError):
        Recording.open(str(tmp_path))


def test_trim_keeps_the_chosen_events_whole():
    manifest, bodies = record.record(FakeTBA(), 2026, "2026-12-22T18:00:00Z", "x")
    rec = Recording(manifest, bodies)
    m2, b2 = record.trim(rec, ["2026aaa"])
    assert json.loads(b2["events/2026"]) == [EVENTS[0]]
    assert json.loads(b2["districts/2026"]) == [{"key": "2026dd", "abbreviation": "dd"}]
    for tail in ("matches", "rankings", "alliances", "teams/simple"):
        assert b2[f"event/2026aaa/{tail}"] == bodies[f"event/2026aaa/{tail}"]
    assert not any("2026bbb" in p for p in b2)
    # Team pages keep only the teams named by the event and its district.
    assert json.loads(b2["teams/0"]) == [{"key": "frc1"}, {"key": "frc2"}, {"key": "frc3"}]
    assert json.loads(b2["teams/1"]) == []
    assert m2.fetched_at == manifest.fetched_at and m2.answer_ms == manifest.answer_ms
    Recording(m2, b2)  # every SHA-256 matches
