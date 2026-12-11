# STUB written by BE-2 for the icon files' split (contract 2.3). BE-3 owns
# this module (shared with the manifest's team parts, 3.3): keep BE-3's
# version at merge.
import bisect
from typing import List

TEAM_PART_STARTS: List[int] = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]


def team_part_start(num: int) -> int:
    """The part holding a team: start <= (num % 65536) < next start. Packed
    second-robot ids (604B) go with their team number."""
    i = bisect.bisect_right(TEAM_PART_STARTS, num % 65536) - 1
    return TEAM_PART_STARTS[i]
