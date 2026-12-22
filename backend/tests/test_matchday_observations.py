"""The observations' part folders (the match-day rehearsal's design, "The observations")."""
import pytest

from matchday import observations as obs
from tests.fake_gcs import FakeBucket

RUN = "2026-03-21-20270105T1600Z"


class Wall:
    def __init__(self):
        self.s = 1_800_000_000.0

    def __call__(self):
        return self.s


def tick(i):
    return obs.Tick(wall=f"2027-01-05T16:{i:02d}:00Z", rehearsal="2026-03-21T13:30:00Z",
                    route="/v3/site/update_curr_year", http=200, status="skipped", reason=None, seconds=0.4)


def test_round_trip():
    bucket, wall = FakeBucket(), Wall()
    w = obs.PartWriter(bucket, RUN, "ticks", wall)
    sent = []
    for i in range(7):
        sent.append(tick(i))
        w.add(sent[-1])
        wall.s += 25
    w.flush()
    names = sorted(b.name for b in bucket.list_blobs(prefix=f"runs/{RUN}/ticks/"))
    # Each part holds at most a minute's lines: 25 s apart, three lines a part.
    assert names == [f"runs/{RUN}/ticks/00000{i}.jsonl" for i in range(3)]
    assert obs.read_file(bucket, RUN, "ticks") == sent

    reqs = obs.PartWriter(bucket, RUN, "requests", wall)
    r = obs.Request(wall="2027-01-05T17:00:00Z", kind="recorded", client="3f9c0a1b2d4e", size="bulk",
                    path="/v3/matches?year=2026", status=None, seconds=30.0, cached=False, queued=True,
                    late_s=0.25, loop_late_s=0.1, error="ReadTimeout")
    reqs.add(r)
    reqs.flush()
    assert obs.read_file(bucket, RUN, "requests") == [r]

    info = obs.RunInfo(run=RUN, day="2026-03-21", window=("2026-03-21T13:30:00Z", "2026-03-22T04:15:00Z"),
                       release="ecd2c474a1b2", pipeline="google", pipeline_host="pipeline.example",
                       plan={"start_wall": "x"}, disturbances={"seed": 1}, traffic_file="traffic/a.jsonl.gz",
                       multiplier=5, left_out_later_season=3,
                       real_pace_hours=("2026-03-21T16:00:00Z", "2026-03-21T20:00:00Z"),
                       daily_jobs_not_sent=(), stopped=None)
    obs.write_run(bucket, info)
    assert obs.read_run(bucket, RUN) == info


def test_a_missing_part_is_refused():
    bucket, wall = FakeBucket(), Wall()
    w = obs.PartWriter(bucket, RUN, "ticks", wall)
    for i in range(3):
        w.add(tick(i))
        wall.s += 61
    w.flush()
    bucket.blob(f"runs/{RUN}/ticks/000001.jsonl").delete()
    with pytest.raises(ValueError):
        obs.read_file(bucket, RUN, "ticks")


def test_a_line_of_another_file_is_refused():
    w = obs.PartWriter(FakeBucket(), RUN, "scores", Wall())
    with pytest.raises(TypeError):
        w.add(tick(0))
