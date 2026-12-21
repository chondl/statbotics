"""The disturbances (the match-day rehearsal's design, "The disturbances")."""
from datetime import date, datetime, timedelta, timezone

import pytest

from matchday.stand_in import disturb, timeline
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Slow
from src.settings import BadSetting
from tests.test_matchday_stand_in import AGE, SECOND, by_key, quiet, rec, recorded, served, utc  # noqa: F401

DAY = date(2026, 3, 21)
PATH = "event/2026txwac/matches"


def with_(dist, **parts):
    return Disturbances(parts.get("seed", dist.seed), parts.get("clump", dist.clump), parts.get("slow", dist.slow),
                        parts.get("corrections", dist.corrections))


def test_clump_releases_held_scores_together(rec):
    start = datetime(2026, 3, 20, 16, tzinfo=timezone.utc)  # txwac's Friday qualifications
    dist = with_(quiet(), clump=Clump(start, start + timedelta(hours=1), 900))
    releases = [start + timedelta(seconds=900 * i) for i in range(5)]
    inside = [m for m in recorded(rec, PATH)
              if m["comp_level"] == "qm" and start <= utc(m["post_result_time"]) < start + timedelta(hours=1)]
    assert len(inside) >= 4
    tl = timeline._timeline(rec, "2026txwac", dist)
    for m in inside:
        at = tl.appearance[m["key"]]
        assert at in releases and at >= utc(m["post_result_time"]) and at - utc(m["post_result_time"]) < timedelta(seconds=900)
    # Several scores held, then shown together at one release.
    assert max(sum(1 for m in inside if tl.appearance[m["key"]] == r) for r in releases) >= 2
    held = sorted(inside, key=lambda m: m["post_result_time"])[0]
    release = tl.appearance[held["key"]]
    assert by_key(served(rec, PATH, release - SECOND, dist))[held["key"]]["alliances"]["red"]["score"] == -1
    assert by_key(served(rec, PATH, release + AGE, dist))[held["key"]] == held
    # Outside the hour nothing moves; the appearances list carries the moved times.
    outside = [m for m in recorded(rec, PATH) if m["key"] not in {i["key"] for i in inside}
               and m.get("post_result_time")]
    assert all(tl.appearance[m["key"]] == utc(m["post_result_time"]) for m in outside)
    listed = {a.match: a.at for a in timeline.appearances(rec, DAY, with_(quiet(), clump=Clump(
        datetime(2026, 3, 21, 18, tzinfo=timezone.utc), datetime(2026, 3, 21, 19, tzinfo=timezone.utc), 900)))}
    assert all(t.minute % 15 == 0 and t.second == 0 for t in listed.values()
               if datetime(2026, 3, 21, 18, tzinfo=timezone.utc) < t <= datetime(2026, 3, 21, 19, tzinfo=timezone.utc))


def test_slow_hour_waits_and_drops_by_seed(rec):
    start = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)
    slow = Slow(start, start + timedelta(hours=1), 500, 3000, 0.1)
    dist = with_(quiet(), slow=slow)
    path = "districts/2026"  # a small body: the waits are the same for every path
    reads = [start + timedelta(seconds=7 * i) for i in range(500)]
    answers = [timeline.answer(rec, path, at, dist) for at in reads]
    base = [disturb.answer_ms(dist.seed, rec.manifest.answer_ms, path, at) for at in reads]
    extra = sorted(a.wait_ms - b for a, b in zip(answers, base))
    assert 350 < extra[len(extra) // 2] < 700  # median about 500 ms
    assert 1800 < extra[int(len(extra) * 0.95)] < 4500  # 95th percentile about 3 s
    dropped = sum(a.no_answer for a in answers)
    assert 25 < dropped < 80  # a share of about 0.1
    # Outside the hour: the drawn answer time alone, every answer sent.
    after = [timeline.answer(rec, path, start + timedelta(hours=1, seconds=7 * i), dist) for i in range(100)]
    assert not any(a.no_answer for a in after)
    assert all(a.wait_ms in rec.manifest.answer_ms for a in after)


def test_correction_appears_wrong_then_right(rec):
    dist = with_(quiet(), corrections=Corrections(1.0, 600))
    match = by_key(recorded(rec, PATH))["2026txwac_qm50"]
    posted = utc(match["post_result_time"])
    wrong = by_key(served(rec, PATH, posted + AGE, dist))["2026txwac_qm50"]
    assert wrong["alliances"]["red"]["score"] == match["alliances"]["red"]["score"] + 1
    assert wrong["alliances"]["blue"]["score"] == match["alliances"]["blue"]["score"]
    right_from = posted + timedelta(seconds=600)
    assert by_key(served(rec, PATH, right_from - SECOND, dist))["2026txwac_qm50"] == wrong
    assert by_key(served(rec, PATH, right_from + AGE, dist))["2026txwac_qm50"] == match
    mine = [a for a in timeline.appearances(rec, DAY, dist) if a.match == "2026txwac_qm50"]
    red, blue = match["alliances"]["red"]["score"], match["alliances"]["blue"]["score"]
    assert [(a.at, a.correction, a.red_score, a.blue_score) for a in mine] == [
        (posted, False, red + 1, blue), (right_from, True, red, blue)]
    # The share is drawn across the day: about 1% at the design's value.
    share = with_(quiet(), corrections=Corrections(0.2, 600))
    every = timeline.appearances(rec, DAY, share)
    corrected = sum(a.correction for a in every)
    assert 0.1 < corrected / (len(every) - corrected) < 0.3


def test_same_seed_same_answers(rec):
    start = datetime(2026, 3, 21, 18, tzinfo=timezone.utc)
    dist = Disturbances(7, Clump(start, start + timedelta(hours=1), 900),
                        Slow(start, start + timedelta(hours=1), 500, 3000, 0.05), Corrections(0.2, 600))
    reads = [start + timedelta(seconds=97 * i) for i in range(40)]
    once = [timeline.answer(rec, PATH, at, dist) for at in reads]
    again = [timeline.answer(rec, PATH, at, with_(dist)) for at in reads]
    assert once == again
    assert timeline.appearances(rec, DAY, dist) == timeline.appearances(rec, DAY, with_(dist))
    other = [timeline.answer(rec, PATH, at, with_(dist, seed=8)) for at in reads]
    assert other != once


def test_disturbances_setting_round_trip_and_refusals():
    start = datetime(2026, 3, 21, 17, tzinfo=timezone.utc)
    dist = Disturbances(20260321, Clump(start, start + timedelta(hours=1), 900),
                        Slow(start + timedelta(hours=1), start + timedelta(hours=2), 500, 3000, 0.002),
                        Corrections(0.01, 600))
    text = timeline.dump_disturbances(dist)
    assert timeline.parse_disturbances(text) == dist
    design = ('{"seed": 20260321, "clump": {"from": "2026-03-21T17:00:00Z", "to": "2026-03-21T18:00:00Z", '
              '"release_every_s": 900}, "slow": {"from": "2026-03-21T18:00:00Z", "to": "2026-03-21T19:00:00Z", '
              '"extra_ms_p50": 500, "extra_ms_p95": 3000, "no_answer_share": 0.002}, '
              '"corrections": {"share": 0.01, "after_s": 600}}')
    assert timeline.parse_disturbances(design) == dist
    for bad in ("", "[]", design.replace('"seed": 20260321, ', ""), design.replace("17:00:00Z", "17:00:00"),
                design.replace('"share": 0.01', '"share": 2'), design.replace('"extra_ms_p95": 3000', '"extra_ms_p95": 100'),
                design.replace('"to": "2026-03-21T18:00:00Z", "release', '"to": "2026-03-21T16:00:00Z", "release')):
        with pytest.raises(BadSetting):
            timeline.parse_disturbances(bad)
