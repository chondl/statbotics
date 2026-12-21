"""What the stand-in answers at a moment (the match-day rehearsal's design, "What it serves at
a moment" and "The disturbances"). One pure function decides it, so the HTTP service, the
contained rehearsal and the conductor's score watches read the same decisions.

Signatures only (step 0); unit S writes the bodies.
"""
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional, Tuple

from matchday.recording import Recording


@dataclass(frozen=True)
class Clump:
    """The clump hour: a score whose appearance falls in `[start, end)` (rehearsal times)
    appears at the next multiple of `release_every_s` from `start`. JSON `from`, `to`,
    `release_every_s`."""

    start: datetime
    end: datetime
    release_every_s: int


@dataclass(frozen=True)
class Slow:
    """The slow hour: in `[start, end)` each answer waits an extra time drawn from a
    log-normal of median `extra_ms_p50` and 95th percentile `extra_ms_p95`; a share
    `no_answer_share` of answers is never sent. JSON `from`, `to`, `extra_ms_p50`,
    `extra_ms_p95`, `no_answer_share`."""

    start: datetime
    end: datetime
    extra_ms_p50: int
    extra_ms_p95: int
    no_answer_share: float


@dataclass(frozen=True)
class Corrections:
    """A share of scores first appears with the red score one point higher, and as recorded
    `after_s` later. JSON `share`, `after_s`."""

    share: float
    after_s: int


@dataclass(frozen=True)
class Disturbances:
    """The setting `STAND_IN_DISTURBANCES` (JSON `{"seed", "clump", "slow", "corrections"}`);
    every draw comes from `seed`, so a run repeats exactly."""

    seed: int
    clump: Clump
    slow: Slow
    corrections: Corrections


def parse_disturbances(text: str) -> Disturbances:
    """The disturbances in `text`; raises `src.settings.BadSetting` naming what is wrong."""
    raise NotImplementedError("unit S")


@dataclass(frozen=True)
class Answer:
    """The stand-in's answer to one read: HTTP `status` and `body`, its weak `etag`
    (`W/"<40 hex>"`), the time to wait before answering (`wait_ms`, the drawn answer time and
    any slow-hour wait), and `no_answer`, true when the answer is never sent."""

    status: int
    body: bytes
    etag: str
    wait_ms: int
    no_answer: bool


@dataclass(frozen=True)
class Appearance:
    """A score's appearance: the earliest moment (`at`, rehearsal time) any reader asking
    afresh could see it, after the disturbances. `correction` true for a correction's
    appearance (the recorded score after a wrong one); `red_score` and `blue_score` the
    score shown from `at`."""

    match: str
    event: str
    at: datetime
    correction: bool
    red_score: int
    blue_score: int


def answer(rec: Recording, path: str, at: datetime, dist: Disturbances) -> Optional[Answer]:
    """The answer to `GET /api/v3/{path}` at the rehearsal time `at`; None when the
    recording does not hold `path` (the HTTP service answers 422 and lists it)."""
    raise NotImplementedError("unit S")


def appearances(rec: Recording, day: date, dist: Disturbances) -> List[Appearance]:
    """Every appearance of the day's matches (a match is of the day when its scheduled time
    falls on `day` in its event's time zone, UTC for an event with none), corrections
    included, in order of `at`."""
    raise NotImplementedError("unit S")


def day_window(rec: Recording, day: date) -> Tuple[datetime, datetime]:
    """The day's window in UTC: from 30 minutes before its first appearance to 15 minutes
    after its last."""
    raise NotImplementedError("unit S")
