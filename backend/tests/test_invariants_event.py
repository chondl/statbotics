"""Event-data health checks (item 17) over fixed objects."""

from src.data import invariants_event as inv
from src.data.utils import create_objs
from src.db.models import Event, Match, TeamEvent
from src.types.enums import CompLevel, EventStatus, MatchStatus

ALLIANCES = [{"name": "Alliance 1", "picks": [1, 2, 3], "backup": None},
             {"name": "Alliance 2", "picks": [4, 5, 6], "backup": None}]


def match(key, elim, pre=None, post=None):
    return Match(
        key=key, year=2027, event="2027x", elim=elim,
        comp_level=CompLevel.FINAL if elim else CompLevel.QUAL, set_number=1,
        # 2027-03-01 00:00 UTC and a second later: inside the season's year
        # (the check match_order).
        match_number=1, time=1803859201 if elim else 1803859200, status=MatchStatus.COMPLETED,
        red_1=1, red_2=2, red_3=3, blue_1=4, blue_2=5, blue_3=6, red_dq="",
        red_surrogate="", blue_dq="", blue_surrogate="", winner="red",
        pre_epas={str(t): {"epa": pre} for t in range(1, 7)} if pre else None,
        epas={str(t): {"epa": post} for t in range(1, 7)} if post else None,
    )


def objs_with(event, matches, team_events):
    objs = create_objs(2027)
    objs[2][event.key] = event
    objs[4].update({m.key: m for m in matches})
    objs[3].update({f"{te.team}_{te.event}": te for te in team_events})
    return objs


def team_events(**kw):
    return [TeamEvent(team=t, year=2027, event="2027x", **kw) for t in range(1, 7)]


def by_name(results):
    return {r.name: (r.count, r.examples) for r in results}


def test_all_pass_on_consistent_objects():
    event = Event(key="2027x", year=2027, status=EventStatus.COMPLETED,
                  end_date="2027-03-01", alliances=ALLIANCES)
    tes = team_events(count=2, epa_pre_elim=50.0)
    for te in tes:
        te.elim_alliance = "Alliance 1" if te.team <= 3 else "Alliance 2"
    objs = objs_with(event, [match("2027x_qm1", False, 40.0, 50.0),
                             match("2027x_f1m1", True, 50.0, 52.0)], tes)
    results = inv.event_invariants(objs, 2027)
    assert {r.name for r in results} == {
        "live_event_past_end_not_completed", "played_team_without_record",
        "playoff_team_without_alliance", "epa_pre_elim_mismatch", "match_order",
    }
    assert all(r.count == 0 for r in results)


def test_each_failure_is_reported_with_examples():
    event = Event(key="2027x", year=2027, status=EventStatus.ONGOING,
                  end_date="2027-03-01", alliances=ALLIANCES)
    tes = team_events(count=0, epa_pre_elim=48.0)
    objs = objs_with(event, [match("2027x_qm1", False, 40.0, 50.0),
                             match("2027x_f1m1", True, 50.0, 52.0)], tes)
    results = by_name(inv.event_invariants(objs, 2027))
    past_end = inv.live_event_past_end_not_completed(objs, 2027, today="2027-03-10")
    assert (past_end[0].count, past_end[0].examples) == (1, ["2027x"])
    assert results["played_team_without_record"][0] == 6
    assert len(results["played_team_without_record"][1]) == 5
    assert results["playoff_team_without_alliance"][0] == 6
    assert results["epa_pre_elim_mismatch"][0] == 6
