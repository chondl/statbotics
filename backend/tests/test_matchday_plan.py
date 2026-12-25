"""The run's clock plan and disturbances from the recording (the match-day rehearsal's design,
"The clock plan"; `matchday/plan.py`)."""
from datetime import date, datetime, timedelta, timezone

from matchday import plan as plan_mod
from matchday.stand_in import timeline
from src import clock
from tests.test_matchday_stand_in import rec, recorded, utc  # noqa: F401

DAY = date(2026, 3, 21)
HOUR = timedelta(hours=1)


def test_window_and_densest_hours(rec):
    # The day: matches scheduled on 2026-03-21 in their event's zone; the window from 30
    # minutes before the first appearance to 15 minutes after the last.
    posted = [utc(m["post_result_time"]) for e in ("2026arli", "2026txwac")
              for m in recorded(rec, f"event/{e}/matches")
              if datetime.fromtimestamp(m["time"], timezone(timedelta(hours=-5))).date() == DAY]
    start, end = timeline.day_window(rec, DAY)
    assert (start, end) == (min(posted) - timedelta(minutes=30), max(posted) + timedelta(minutes=15))
    assert len(timeline.day_matches(rec, DAY)) == len(posted)
    assert not any(m[0].startswith("2026txmca") for m in timeline.day_matches(rec, DAY))

    wall = datetime(2027, 1, 5, 16, tzinfo=timezone.utc)
    plan, dist = plan_mod.make_plan(rec, DAY, wall)
    real_from, real_to = plan_mod.real_pace_hours(plan)
    assert real_to - real_from == 4 * HOUR and real_from.minute == real_from.second == 0
    assert start <= real_from and real_to <= end

    def count(h):
        return sum(1 for t in posted if h <= t < h + 4 * HOUR)

    # The four whole hours holding the most appearances; no other four whole hours hold more.
    h = start.replace(minute=0, second=0) + HOUR
    while h + 4 * HOUR <= end:
        assert count(h) <= count(real_from)
        h += HOUR
    # Rate 3 around them, rate 1 inside; contiguous over the window.
    assert [(s.start, s.end, s.rate) for s in plan.segments] == [
        (start, real_from, 3), (real_from, real_to, 1), (real_to, end, 3)]
    assert plan.start_wall == wall
    # The clump and slow hours are the second and third real-pace hours, with matchday.env's values.
    assert (dist.clump.start, dist.clump.end) == (real_from + HOUR, real_from + 2 * HOUR)
    assert (dist.slow.start, dist.slow.end) == (real_from + 2 * HOUR, real_from + 3 * HOUR)
    env = plan_mod.env_values()
    assert dist.seed == int(env["MATCHDAY_SEED"])
    assert dist.clump.release_every_s == int(env["MATCHDAY_CLUMP_RELEASE_EVERY_S"])
    assert (dist.slow.extra_ms_p50, dist.slow.extra_ms_p95, dist.slow.no_answer_share) == (
        int(env["MATCHDAY_SLOW_EXTRA_MS_P50"]), int(env["MATCHDAY_SLOW_EXTRA_MS_P95"]),
        float(env["MATCHDAY_SLOW_NO_ANSWER_SHARE"]))
    assert (dist.corrections.share, dist.corrections.after_s) == (
        float(env["MATCHDAY_CORRECTIONS_SHARE"]), int(env["MATCHDAY_CORRECTIONS_AFTER_S"]))
    # The settings' JSON reads back through the pipeline's and the stand-in's parsers.
    assert clock.parse_plan(plan_mod.plan_json(plan)) == plan
    assert timeline.parse_disturbances(timeline.dump_disturbances(dist)) == dist
    assert clock.rehearsal_time(plan, wall) == start
    assert clock.rehearsal_time(plan, plan.end_wall) == end
    # The tick's runs carry no posting scenario.
    assert dist.postings is None


def test_a_watcher_run_s_postings_stopped_stretch_and_restart(rec):
    wall = datetime(2027, 1, 5, 16, tzinfo=timezone.utc)
    plan, dist = plan_mod.make_plan(rec, DAY, wall, watcher=True)
    real_from, real_to = plan_mod.real_pace_hours(plan)
    (stop_from, stop_to), restart = plan_mod.watcher_stretches((real_from, real_to))
    # The stopped stretch is the first real-pace hour; the restart mid-afternoon, after the
    # clump and slow hours.
    assert (stop_from, stop_to) == (real_from, real_from + HOUR)
    assert restart == real_from + timedelta(hours=3.5) and restart >= dist.slow.end
    p = dist.postings
    assert (p.stopped_from, p.stopped_to) == (stop_from, stop_to)
    # The slice's one event of the next week posts its team list, then its schedule, inside
    # the stopped stretch (the first event of the sorted list does), drawn from the seed.
    (only,) = p.events
    assert only.event == "2026txman" and stop_from <= only.teams_at <= only.schedule_at < stop_to
    assert plan_mod.make_plan(rec, DAY, wall, watcher=True)[1] == dist
    assert timeline.parse_disturbances(timeline.dump_disturbances(dist)) == dist
    assert [a.stopped for a in timeline.posting_appearances(dist)] == [True, True]


def test_the_short_plans(rec):
    """A short plan: the day's window at rate 6 but for 48 real-pace minutes whose first 12
    the watcher is stopped and at whose 42nd it restarts, so its 30 running minutes are the
    densest 30 of the day (`busy`) or start at the time given; the conductor's own readings
    (every appearance on the wall clock, the real-pace stretch, the stopped stretch, the
    restart) read it unchanged."""
    wall = datetime(2027, 1, 5, 16, tzinfo=timezone.utc)
    start, end = timeline.day_window(rec, DAY)
    times = [t for _, t in timeline.day_matches(rec, DAY)]
    plan, dist = plan_mod.make_plan(rec, DAY, wall, watcher=True, short="busy")
    lead, real, tail = plan.segments
    assert (lead.rate, real.rate, tail.rate) == (6, 1, 6)
    assert (lead.start, lead.end, tail.start, tail.end) == (start, real.start, real.end, end)
    assert real.end - real.start == timedelta(minutes=48)
    for a in timeline.appearances(rec, DAY, dist):
        clock.wall_time(plan, a.at)  # the conductor places each; none is outside the plan
    (stop_from, stop_to), restart = plan_mod.watcher_stretches(plan_mod.real_pace_hours(plan))
    assert (stop_from, stop_to - stop_from, restart) == (real.start, timedelta(minutes=12), stop_to + 30 * timedelta(minutes=1))

    def count(t):
        return sum(1 for x in times if t <= x < t + timedelta(minutes=30))

    assert stop_to.second == 0 and count(stop_to) > 0
    t = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
    while t + timedelta(minutes=30) <= end:
        assert count(t) <= count(stop_to)
        t += timedelta(minutes=1)
    assert dist.postings is not None and (dist.postings.stopped_from, dist.postings.stopped_to) == (stop_from, stop_to)
    assert clock.parse_plan(plan_mod.plan_json(plan)) == plan

    at = (start + 2 * HOUR).replace(second=0, microsecond=0)
    placed, _ = plan_mod.make_plan(rec, DAY, wall, watcher=True, short=at.strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert plan_mod.watcher_stretches(plan_mod.real_pace_hours(placed))[0][1] == at
    import pytest

    with pytest.raises(ValueError, match="leaves the day's window"):
        plan_mod.make_plan(rec, DAY, wall, watcher=True, short=(start + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    with pytest.raises(ValueError, match="neither busy nor a UTC time"):
        plan_mod.make_plan(rec, DAY, wall, watcher=True, short="soon")
