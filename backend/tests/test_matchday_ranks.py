"""Rankings rebuilt from the appeared qualification matches (the match-day rehearsal's design,
"What it serves at a moment"; `matchday/stand_in/ranks.py`)."""
import json
from datetime import timedelta

from matchday.stand_in import ranks, timeline
from tests.test_matchday_stand_in import AGE, SECOND, quiet, rec, recorded, served, utc  # noqa: F401

EVENTS = ("2026arli", "2026txwac", "2026txmca")


def quals(rec, event):
    return [m for m in recorded(rec, f"event/{event}/matches") if m["comp_level"] == "qm"]


def test_rebuilt_ranks_equal_tba_final_ranks(rec):
    # Every row whole: rank, record, matches played, sort orders, total ranking points.
    # Over the whole recording of Mon 2026-12-21, all 208 season events with rankings rebuild
    # equal to TBA's; the slice holds three of them.
    for event in EVENTS:
        final = recorded(rec, f"event/{event}/rankings")
        assert ranks.rebuild(quals(rec, event), final) == final, event


def test_a_disqualified_team_counts_the_match_played_and_nothing_else(rec):
    matches = quals(rec, "2026txwac")
    final = recorded(rec, "event/2026txwac/rankings")
    match = json.loads(json.dumps(matches[0]))
    team = match["alliances"]["red"]["team_keys"][0]
    match["alliances"]["red"]["dq_team_keys"] = [team]
    row = next(r for r in ranks.rebuild([match], final)["rankings"] if r["team_key"] == team)
    assert row["matches_played"] == 1 and row["dq"] == 1
    assert row["record"] == {"wins": 0, "losses": 0, "ties": 0}
    assert row["sort_orders"] == [0.0] * 6 and row["extra_stats"] == [0]


def test_rankings_through_the_day(rec):
    event = "2026txwac"
    path = f"event/{event}/rankings"
    ordered = sorted(quals(rec, event), key=lambda m: m["post_result_time"])
    first, last = utc(ordered[0]["post_result_time"]), utc(ordered[-1]["post_result_time"])
    assert served(rec, path, first - SECOND) is None
    # Between the first and the last appearance: rebuilt from the matches that have appeared.
    at = utc(ordered[30]["post_result_time"]) + AGE
    seen = at - timedelta(seconds=timeline.disturb.edge_age_s(quiet().seed, path, at))
    appeared = [m for m in ordered if utc(m["post_result_time"]) <= seen]
    mid = served(rec, path, at)
    assert mid == ranks.rebuild(appeared, recorded(rec, path))
    assert mid["sort_order_info"] == recorded(rec, path)["sort_order_info"]
    played = sum(r["matches_played"] for r in mid["rankings"])
    assert played == 6 * len(appeared) < sum(r["matches_played"] for r in recorded(rec, path)["rankings"])
    # From the last qualification appearance on, as recorded, byte for byte.
    assert timeline.answer(rec, path, last + AGE, quiet()).body == rec.answer(path)[1]
