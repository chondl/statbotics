"""The run's clock plan and disturbances, computed from the recording (the match-day
rehearsal's design, "The clock plan" and "The disturbances"): the day's window, the four
consecutive whole hours of it holding the most appearances at rate 1 (the real-pace hours),
the rest at rate 3, and the clump and slow hours as the second and third real-pace hours.

The disturbances' seed and values are `matchday.env`'s defaults (`MATCHDAY_SEED`,
`MATCHDAY_CLUMP_RELEASE_EVERY_S`, `MATCHDAY_SLOW_*`, `MATCHDAY_CORRECTIONS_*`), read from
`matchday/matchday.env` (`matchday.names`).

`python -m matchday.plan --recording LOCATION --day DAY --start START --project P` prints the run's plan,
disturbances, window and real-pace hours as one JSON object: the command (`make matchday`,
its step `plan`) reads it.
"""
import argparse
import json
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from matchday.names import ENV_FILE, env_values
from matchday.recording import Recording
from matchday.stand_in import timeline
from matchday.stand_in.disturb import unit
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Posting, Postings, Slow
from src.clock import Plan, Segment

REAL_PACE_RATE = 1
FAST_RATE = 3
REAL_PACE_HOURS = 4
# A watcher run's stopped stretch is the first 1/STOPPED_SHARE of the real-pace hours, and
# its deliberate restart at RESTART_AT of them (`watcher_stretches`).
STOPPED_SHARE = 4
RESTART_AT = 7 / 8

HOUR = timedelta(hours=1)


def _densest(times, start: datetime, end: datetime) -> datetime:
    """The start of the four consecutive whole hours inside `[start, end)` holding the most
    of `times`; the earliest of equals."""
    first = start.replace(minute=0, second=0, microsecond=0)
    if first < start:
        first += HOUR
    best, best_count = None, -1
    h = first
    while h + REAL_PACE_HOURS * HOUR <= end:
        count = sum(1 for t in times if h <= t < h + REAL_PACE_HOURS * HOUR)
        if count > best_count:
            best, best_count = h, count
        h += HOUR
    if best is None:
        raise ValueError(f"the window {start.isoformat()} to {end.isoformat()} holds no {REAL_PACE_HOURS} whole hours")
    return best


def watcher_stretches(real_pace: Tuple[datetime, datetime]) -> Tuple[Tuple[datetime, datetime], datetime]:
    """A watcher run's two moments inside the real-pace hours (rehearsal times): the stretch
    in which the conductor stops the watcher, the first quarter of them (the first hour of
    four), and the deliberate restart, at seven eighths of them (mid-afternoon on
    2026-03-21, after the clump and slow hours)."""
    lo, hi = real_pace
    span = hi - lo
    return (lo, lo + span / STOPPED_SHARE), lo + span * RESTART_AT


def draw_postings(rec: Recording, day: date, seed: int, real_pace: Tuple[datetime, datetime]) -> Postings:
    """The posting scenario: each event of `timeline.next_week_events`, in key order, posts
    its team list and then its schedule at times drawn from `seed`; every other event inside
    the stopped stretch, the rest in the real-pace hours after it, so half the postings meet
    a stopped watcher."""
    (stop_from, stop_to), _ = watcher_stretches(real_pace)
    events = []
    for i, key in enumerate(timeline.next_week_events(rec, day)):
        lo, hi = (stop_from, stop_to) if i % 2 == 0 else (stop_to, real_pace[1])
        span = (hi - lo).total_seconds()
        teams = lo + timedelta(seconds=int(unit(seed, "posting-teams", key) * span))
        schedule = teams + timedelta(seconds=int(unit(seed, "posting-schedule", key) * (hi - teams).total_seconds()))
        events.append(Posting(key, teams, schedule))
    return Postings(stop_from, stop_to, tuple(events))


# The short plans (`short_segments`), for the short measurement in a container: the day's
# window at the fastest rate but for one real-pace stretch of 48 minutes, whose first quarter is
# the conductor's stopped stretch and whose seven eighths is its restart (`watcher_stretches`),
# so the watcher runs about 30 minutes of the stretch it is placed on at real pace and starts
# three times (the deploy, after the stopped stretch, the restart).
SHORT_REAL_PACE = timedelta(minutes=48)  # stopped 12 minutes, restart at 42
SHORT_BUSY = timedelta(minutes=30)  # the densest stretch the watcher runs through
FAST_SHORT_RATE = 6
# How long after the real pace the measurement ends: the restarted watcher's rebuild (about 2
# minutes) and a few of its cycles fall inside the real pace; this takes its last batches.
SHORT_AFTER = timedelta(minutes=3)


def _densest_span(times, start: datetime, end: datetime, span: timedelta) -> datetime:
    """The start, on a whole minute, of the `span` inside `[start, end)` holding the most of
    `times`; the earliest of equals."""
    t = start.replace(second=0, microsecond=0)
    if t < start:
        t += timedelta(minutes=1)
    best, best_count = None, -1
    while t + span <= end:
        count = sum(1 for x in times if t <= x < t + span)
        if count > best_count:
            best, best_count = t, count
        t += timedelta(minutes=1)
    if best is None:
        raise ValueError(f"the window {start.isoformat()} to {end.isoformat()} holds no {span}")
    return best


def short_segments(times, start: datetime, end: datetime, short: str) -> List[Segment]:
    """A short plan's two segments: `busy` places the watcher's running stretch (after the
    stopped quarter) on the densest `SHORT_BUSY` of the day's appearances; a UTC time
    (`2026-03-07T14:03:00Z`) starts the running stretch there, for a stretch the operator
    chooses, such as the first scores of week 1's first Saturday in North America."""
    stopped = SHORT_REAL_PACE / STOPPED_SHARE
    if short == "busy":
        running_from = _densest_span(times, start, end, SHORT_BUSY)
    elif short.endswith("Z"):
        running_from = datetime.fromisoformat(short.replace("Z", "+00:00"))
    else:
        raise ValueError(f"short plan {short!r} is neither busy nor a UTC time ending in Z")
    real = running_from - stopped
    real_end = real + SHORT_REAL_PACE
    if real <= start or real_end >= end:
        raise ValueError(f"the short plan's real pace {real.isoformat()} to {real_end.isoformat()} leaves the"
                         f" day's window {start.isoformat()} to {end.isoformat()}")
    # The plan spans the whole window: the conductor places every appearance of the day on the
    # wall clock (`clock.wall_time` refuses a time outside the plan). The stretches around the
    # real pace go at the fastest rate, and the measurement ends a few minutes after the real
    # pace (DEPLOY.md §12, "The short measurement").
    return [Segment(start, real, FAST_SHORT_RATE), Segment(real, real_end, REAL_PACE_RATE),
            Segment(real_end, end, FAST_SHORT_RATE)]


def make_plan(rec: Recording, day: date, start_wall: datetime,
              env: Path = ENV_FILE, watcher: bool = False, short: Optional[str] = None) -> Tuple[Plan, Disturbances]:
    """The plan whose rehearsal clock starts moving at `start_wall`, and the disturbances
    placed in it, with the seed and values of `matchday.env`'s disturbance defaults; for a
    run of the watcher (`watcher`), with the posting scenario (`draw_postings`); with `short`,
    one of the short plans (`short_segments`) in place of the day's."""
    start, end = timeline.day_window(rec, day)
    times = [t for _, t in timeline.day_matches(rec, day)]
    if short is not None:
        segments = short_segments(times, start, end, short)
        real, real_end = segments[1].start, segments[1].end
    else:
        real = _densest(times, start, end)
        real_end = real + REAL_PACE_HOURS * HOUR
        segments = []
        if start < real:
            segments.append(Segment(start, real, FAST_RATE))
        segments.append(Segment(real, real_end, REAL_PACE_RATE))
        if real_end < end:
            segments.append(Segment(real_end, end, FAST_RATE))
    v = env_values(env)
    dist = Disturbances(
        seed=int(v["MATCHDAY_SEED"]),
        clump=Clump(real + HOUR, real + 2 * HOUR, int(v["MATCHDAY_CLUMP_RELEASE_EVERY_S"])),
        slow=Slow(real + 2 * HOUR, real + 3 * HOUR, int(v["MATCHDAY_SLOW_EXTRA_MS_P50"]),
                  int(v["MATCHDAY_SLOW_EXTRA_MS_P95"]), float(v["MATCHDAY_SLOW_NO_ANSWER_SHARE"])),
        corrections=Corrections(float(v["MATCHDAY_CORRECTIONS_SHARE"]), int(v["MATCHDAY_CORRECTIONS_AFTER_S"])),
    )
    if watcher:
        dist = replace(dist, postings=draw_postings(rec, day, dist.seed, (real, real_end)))
    return Plan(start_wall.astimezone(timezone.utc), tuple(segments)), dist


def real_pace_hours(plan: Plan) -> Tuple[datetime, datetime]:
    """The plan's rate-1 stretch, `[from, to)` in rehearsal time."""
    real = [s for s in plan.segments if s.rate == REAL_PACE_RATE]
    if len(real) != 1:
        raise ValueError(f"the plan holds {len(real)} stretches at rate {REAL_PACE_RATE}, not one")
    return real[0].start, real[0].end


def _z(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def plan_json(plan: Plan) -> str:
    """The setting `CLOCK_PLAN`'s JSON for `plan` (`src.clock.parse_plan` reads it back)."""
    return json.dumps({"start_wall": _z(plan.start_wall),
                       "segments": [{"from": _z(s.start), "to": _z(s.end), "rate": s.rate} for s in plan.segments]})


def run_plan(rec: Recording, day: date, start_wall: datetime, watcher: bool = False,
             short: Optional[str] = None) -> Dict[str, Any]:
    """What the command reads: the plan and the disturbances (each the JSON of its setting),
    the day's window and the real-pace hours; for a watcher run, the disturbances hold the
    posting scenario, and the stopped stretch and the restart are given too."""
    plan, dist = make_plan(rec, day, start_wall, watcher=watcher, short=short)
    out = {"plan": json.loads(plan_json(plan)),
           "disturbances": json.loads(timeline.dump_disturbances(dist)),
           "window": [_z(t) for t in timeline.day_window(rec, day)],
           "real_pace_hours": [_z(t) for t in real_pace_hours(plan)]}
    if watcher:
        (stop_from, stop_to), restart = watcher_stretches(real_pace_hours(plan))
        out.update(stopped=[_z(stop_from), _z(stop_to)], restart=_z(restart))
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.plan", description=__doc__.splitlines()[0])
    ap.add_argument("--recording", required=True, help="the recording's location, ending in /")
    ap.add_argument("--day", required=True, type=date.fromisoformat)
    ap.add_argument("--start", required=True, help="start_wall, ISO 8601 in UTC")
    ap.add_argument("--project", required=True, help="the Google project the recording is read in (the rig's PROJECT_ID)")
    ap.add_argument("--watcher", action="store_true", help="a watcher run: the posting scenario, the stopped"
                                                           " stretch and the restart")
    ap.add_argument("--short", help="a short plan (`short_segments`: busy, or a UTC time) in place of the day's")
    a = ap.parse_args(argv)
    start = datetime.fromisoformat(a.start.replace("Z", "+00:00"))
    print(json.dumps(run_plan(Recording.open(a.recording, project=a.project), a.day, start, watcher=a.watcher,
                              short=a.short)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
