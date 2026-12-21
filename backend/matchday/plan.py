"""The run's clock plan and disturbances, computed from the recording (the match-day
rehearsal's design, "The clock plan" and "The disturbances"): the day's window, the four
consecutive whole hours of it holding the most appearances at rate 1 (the real-pace hours),
the rest at rate 3, and the clump and slow hours as the second and third real-pace hours.

The disturbances' seed and values are `matchday.env`'s defaults (`MATCHDAY_SEED`,
`MATCHDAY_CLUMP_RELEASE_EVERY_S`, `MATCHDAY_SLOW_*`, `MATCHDAY_CORRECTIONS_*`), read from the
file in the checkout: the plan is computed by the rig and the contained rehearsal, which run
from the checkout.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Tuple

from matchday.recording import Recording
from matchday.stand_in import timeline
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Slow
from src.clock import Plan, Segment

REAL_PACE_RATE = 1
FAST_RATE = 3
REAL_PACE_HOURS = 4

ENV_FILE = Path(__file__).resolve().parents[2] / "docs" / "superpowers" / "rig" / "deploy" / "matchday.env"
HOUR = timedelta(hours=1)


def env_values(path: Path = ENV_FILE) -> Dict[str, str]:
    """The `NAME=value` lines of `matchday.env`."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, sep, value = line.partition("=")
            if not sep:
                raise ValueError(f"{path}: not NAME=value: {line!r}")
            out[name.strip()] = value.strip()
    return out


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


def make_plan(rec: Recording, day: date, start_wall: datetime,
              env: Path = ENV_FILE) -> Tuple[Plan, Disturbances]:
    """The plan whose rehearsal clock starts moving at `start_wall`, and the disturbances
    placed in it, with the seed and values of `matchday.env`'s disturbance defaults."""
    start, end = timeline.day_window(rec, day)
    times = [t for _, t in timeline.day_matches(rec, day)]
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
