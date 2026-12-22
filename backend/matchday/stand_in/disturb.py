"""The disturbances' draws (the match-day rehearsal's design, "The disturbances"): the clump
hour, the slow hour's waits and unanswered share, the corrections, the answer times and the
edge age. Every draw is a pure function of the seed and what it is drawn for, so a run
repeats exactly and the HTTP service, the contained rehearsal and the conductor agree.
"""
import hashlib
import math
from datetime import datetime, timedelta
from statistics import NormalDist
from typing import Sequence

EDGE_MAX_AGE_S = 61
_Z95 = NormalDist().inv_cdf(0.95)


def unit(seed: int, *what: object) -> float:
    """A number in [0, 1) drawn from the seed for `what`."""
    raw = hashlib.sha256(repr((seed,) + what).encode("utf-8")).digest()
    return int.from_bytes(raw[:8], "big") / 2**64


def clumped(at: datetime, start: datetime, end: datetime, release_every_s: int) -> datetime:
    """An appearance moved by the clump hour `[start, end)`: inside it, the next multiple of
    `release_every_s` from `start` (a moment on a multiple stays); outside it, unchanged."""
    if not start <= at < end:
        return at
    since = (at - start).total_seconds()
    steps = math.ceil(since / release_every_s)
    return start + timedelta(seconds=steps * release_every_s)


def corrected(seed: int, match: str, share: float) -> bool:
    """Whether `match`'s score first appears one red point high."""
    return unit(seed, "correction", match) < share


def edge_age_s(seed: int, path: str, at: datetime) -> int:
    """The age of the body served for `path` at `at`, drawn per path and per minute, from 0
    to 61 s."""
    minute = int(at.timestamp() // 60)
    return int(unit(seed, "age", path, minute) * (EDGE_MAX_AGE_S + 1))


def answer_ms(seed: int, measured: Sequence[int], path: str, at: datetime) -> int:
    """An answer time drawn from TBA's measured ones."""
    if not measured:
        raise ValueError("the recording holds no measured answer time")
    return int(measured[int(unit(seed, "answer", path, at.timestamp()) * len(measured))])


def slow_extra_ms(seed: int, p50: int, p95: int, path: str, at: datetime) -> int:
    """The slow hour's extra wait: a log-normal of median `p50` and 95th percentile `p95`."""
    sigma = math.log(p95 / p50) / _Z95
    u = min(max(unit(seed, "slow", path, at.timestamp()), 1e-12), 1 - 1e-12)
    return int(round(p50 * math.exp(sigma * NormalDist().inv_cdf(u))))


def unanswered(seed: int, share: float, path: str, at: datetime) -> bool:
    """Whether the answer to `path` at `at` is never sent."""
    return unit(seed, "no-answer", path, at.timestamp()) < share
