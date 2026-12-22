"""The calendar clock (the match-day rehearsal's design, "The clock plan"): the plan's part,
then the calendar readings (`now`, `now_ms`, `naive`) with the setting `CLOCK_PLAN` unset
(production) and set."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from src import clock
from src.settings import BadSetting

PLAN = {
    "start_wall": "2027-01-05T16:00:00Z",
    "segments": [
        {"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3},
        {"from": "2026-03-21T16:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1},
        {"from": "2026-03-21T20:00:00Z", "to": "2026-03-22T04:15:00Z", "rate": 3},
    ],
}


def t(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def plan(**changes):
    return clock.parse_plan(json.dumps({**PLAN, **changes}))


def test_plan_maps_wall_to_rehearsal():
    p = plan()
    assert clock.rehearsal_time(p, t("2027-01-05T15:00:00Z")) == t("2026-03-21T13:30:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T16:00:00Z")) == t("2026-03-21T13:30:00Z")
    # 2.5 rehearsal hours at rate 3 take 50 wall minutes.
    assert clock.rehearsal_time(p, t("2027-01-05T16:10:00Z")) == t("2026-03-21T14:00:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T16:50:00Z")) == t("2026-03-21T16:00:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T17:50:00Z")) == t("2026-03-21T17:00:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T20:50:00Z")) == t("2026-03-21T20:00:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T20:51:00Z")) == t("2026-03-21T20:03:00Z")
    # 8.25 rehearsal hours at rate 3 take 2 h 45 min: the plan ends at 23:35 wall.
    assert p.end_wall == t("2027-01-05T23:35:00Z")
    assert clock.rehearsal_time(p, t("2027-01-05T23:35:00Z")) == t("2026-03-22T04:15:00Z")
    assert clock.rehearsal_time(p, t("2027-01-06T09:00:00Z")) == t("2026-03-22T04:15:00Z")


def test_wall_time_inverts_rehearsal_time():
    p = plan()
    wall = p.start_wall
    while wall <= p.end_wall:
        assert clock.wall_time(p, clock.rehearsal_time(p, wall)) == wall
        wall += timedelta(seconds=37)
    assert clock.wall_time(p, p.start) == p.start_wall
    assert clock.wall_time(p, p.end) == p.end_wall
    with pytest.raises(ValueError):
        clock.wall_time(p, p.start - timedelta(seconds=1))
    with pytest.raises(ValueError):
        clock.wall_time(p, p.end + timedelta(seconds=1))


@pytest.mark.parametrize("text", [
    "not json",
    json.dumps([]),
    json.dumps({**PLAN, "extra": 1}),
    json.dumps({"segments": PLAN["segments"]}),
    json.dumps({**PLAN, "start_wall": "2027-01-05T16:00:00"}),
    json.dumps({**PLAN, "start_wall": "2027-01-05T16:00:00+01:00"}),
    json.dumps({**PLAN, "segments": []}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T13:30:00Z", "rate": 1}]}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 7}]}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 0}]}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 1.5}]}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": True}]}),
    json.dumps({**PLAN, "segments": [{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z"}]}),
    json.dumps({**PLAN, "segments": [PLAN["segments"][0], PLAN["segments"][2]]}),
    json.dumps({**PLAN, "segments": [PLAN["segments"][1], PLAN["segments"][0]]}),
])
def test_malformed_plan_is_bad_setting(text):
    with pytest.raises(BadSetting):
        clock.parse_plan(text)


WALL = t("2027-01-05T17:50:00.250Z")


@pytest.fixture
def wall(monkeypatch):
    """The wall clock held at WALL, and no plan unless a test sets one."""
    monkeypatch.delenv("CLOCK_PLAN", raising=False)
    monkeypatch.setattr(clock, "_wall_s", lambda: WALL.timestamp())


def test_unset_plan_reads_the_wall_clock(wall, monkeypatch):
    assert clock.plan_in_force() is None
    assert clock.now() == WALL and clock.now().tzinfo == timezone.utc
    assert clock.now_ms() == int(WALL.timestamp() * 1000)
    assert clock.naive() == WALL.replace(tzinfo=None)
    # An empty setting is the wall clock too.
    monkeypatch.setenv("CLOCK_PLAN", "")
    assert clock.plan_in_force() is None
    assert clock.now() == WALL


def test_unset_plan_gives_the_values_of_the_calls_it_replaced(monkeypatch):
    """The real wall clock: now() is datetime.now(timezone.utc), now_ms() its whole ms, and
    naive() datetime.now() on a machine whose zone is UTC (as the suite's and Cloud Run's)."""
    monkeypatch.delenv("CLOCK_PLAN", raising=False)
    before = datetime.now(timezone.utc)
    got, got_ms, got_naive = clock.now(), clock.now_ms(), clock.naive()
    after = datetime.now(timezone.utc)
    assert before <= got <= after
    assert int(before.timestamp() * 1000) <= got_ms <= int(after.timestamp() * 1000)
    assert got_naive.tzinfo is None
    assert before.replace(tzinfo=None) <= got_naive <= after.replace(tzinfo=None)


def test_a_plan_moves_the_calendar_and_not_the_wall(wall, monkeypatch):
    monkeypatch.setenv("CLOCK_PLAN", json.dumps(PLAN))
    assert clock.now() == t("2026-03-21T17:00:00.250Z")
    assert clock.now_ms() == int(t("2026-03-21T17:00:00.250Z").timestamp() * 1000)
    assert clock.naive() == datetime(2026, 3, 21, 17, 0, 0, 250000)
    assert clock.wall_now() == WALL


def test_the_plan_is_parsed_once_per_value(wall, monkeypatch):
    monkeypatch.setenv("CLOCK_PLAN", json.dumps(PLAN))
    first = clock.plan_in_force()
    assert clock.plan_in_force() is first
    monkeypatch.setenv("CLOCK_PLAN", json.dumps({**PLAN, "start_wall": "2027-01-05T17:00:00Z"}))
    assert clock.plan_in_force() is not first
    assert clock.now() == t("2026-03-21T16:00:00.250Z")


def test_a_malformed_plan_stops_every_calendar_reading(wall, monkeypatch):
    monkeypatch.setenv("CLOCK_PLAN", json.dumps({**PLAN, "segments": []}))
    for read in (clock.plan_in_force, clock.now, clock.now_ms, clock.naive):
        with pytest.raises(BadSetting, match="^CLOCK_PLAN: "):
            read()


def test_plan_fields():
    p = plan()
    assert p.start_wall == t("2027-01-05T16:00:00Z") and p.start_wall.tzinfo == timezone.utc
    assert [s.rate for s in p.segments] == [3, 1, 3]
    assert (p.start, p.end) == (t("2026-03-21T13:30:00Z"), t("2026-03-22T04:15:00Z"))
