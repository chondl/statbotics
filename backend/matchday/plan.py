"""The run's clock plan and disturbances, computed from the recording (the match-day
rehearsal's design, "The clock plan" and "The disturbances"): the day's window, the four
consecutive whole hours of it holding the most appearances at rate 1 (the real-pace hours),
the rest at rate 3, and the clump and slow hours as the second and third real-pace hours.

Signatures only (step 0); unit S writes the bodies.
"""
from datetime import date, datetime
from typing import Tuple

from matchday.recording import Recording
from matchday.stand_in.timeline import Disturbances
from src.clock import Plan

REAL_PACE_RATE = 1
FAST_RATE = 3
REAL_PACE_HOURS = 4


def make_plan(rec: Recording, day: date, start_wall: datetime) -> Tuple[Plan, Disturbances]:
    """The plan whose rehearsal clock starts moving at `start_wall`, and the disturbances
    placed in it, with the seed and values of `matchday.env`'s disturbance defaults."""
    raise NotImplementedError("unit S")


def real_pace_hours(plan: Plan) -> Tuple[datetime, datetime]:
    """The plan's rate-1 stretch, `[from, to)` in rehearsal time."""
    raise NotImplementedError("unit S")
