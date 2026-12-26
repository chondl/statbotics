"""`make freeze-measure`'s recording (`matchday.freeze_measure.posted_only`): the whole season
less the events whose scored matches carry no post time, which the stand-in cannot place at a
moment after they start (`timeline.Unposted`); every other path as recorded."""

import json

from matchday.freeze_measure import line, posted_only
from matchday.recording import Recording, manifest_of


def _match(key, score, posted):
    return {"key": key, "alliances": {"red": {"score": score}, "blue": {"score": score}}, "post_result_time": posted}


def test_the_events_with_unposted_scores_leave_the_season_with_their_paths():
    answers = {
        "events/2026": [{"key": "2026casj"}, {"key": "2026isrtp"}, {"key": "2026txhou"}],
        "event/2026casj/matches": [_match("2026casj_qm1", 50, 1774000000)],
        "event/2026casj/rankings": None,
        "event/2026isrtp/matches": [_match("2026isrtp_qm1", 40, None)],
        "event/2026isrtp/rankings": None,
        "event/2026txhou/matches": [_match("2026txhou_qm1", -1, None)],  # unscored: placed
        "teams/0": [],
    }
    raw = {p: (200, json.dumps(v).encode("utf-8")) for p, v in answers.items()}
    rec = Recording(manifest_of(2026, "2026-12-21T00:00:00Z", "test", (100,), raw), {p: b for p, (_, b) in raw.items()})
    kept, unposted = posted_only(rec)
    assert unposted == ["2026isrtp"]
    assert [e["key"] for e in kept.json("events/2026")] == ["2026casj", "2026txhou"]
    assert kept.paths() == sorted(p for p in answers if not p.startswith("event/2026isrtp/"))
    assert kept.answer("event/2026casj/matches") == rec.answer("event/2026casj/matches")


def test_the_line_names_the_parts_and_the_wait_a_held_call_would_have():
    r = {"ask_ms": 0.4, "freeze_s": 0.39, "cycle_s": 11.2, "held_s": 30.4,
         "parts": {"drain_s": 0.0, "digest_s": 0.0, "encode_s": 0.35, "write_s": 0.04, "bytes": 7759082}}
    assert line(r) == ("freeze-measure: ask answered in 0.4 ms; freeze 0.39 s (drain 0.0, digests 0.0, encode 0.35,"
                       " write 0.04), 7759082 bytes; a cycle 11.2 s; held open the call would have waited up to"
                       " 30.4 s, against the grant's 10 s")
