"""The bursts (the design, "The client load", kind `burst`): every ten wall minutes in the
real-pace hours, the season's matches in 33 pages of 1,000 at once, the shape of the
heaviest real client. One client; the rehearsal Worker's limits queue all but 4 of each
burst, as they queue the real one.
"""
from typing import List

from matchday.load import Send

EVERY_S = 600
PAGES = 33
PAGE_ROWS = 1000
CLIENT = "burst"


def page_paths(season: int) -> List[str]:
    return [f"/v3/matches?year={season}&limit={PAGE_ROWS}&offset={i * PAGE_ROWS}" for i in range(PAGES)]


def plan(start_s: float, end_s: float, season: int) -> List[Send]:
    """The bursts from the wall time `start_s` (the real-pace hours' start) to `end_s` (their
    end, not included)."""
    sends: List[Send] = []
    at = start_s
    while at < end_s:
        sends.extend(Send(at, "burst", CLIENT, p) for p in page_paths(season))
        at += EVERY_S
    return sends
