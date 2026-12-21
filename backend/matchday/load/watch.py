"""The score watches (the design, "The client load", kind `watch`, and rule 3).

From each appearance, `GET /v3/match/{key}` every 15 s until the answer shows the score
that appeared (for a correction, the recorded score), at most 30 minutes; one client per
event. A poll answered 429, or not answered, is followed by the next poll; only a watch
ended at 30 minutes leaves the score without a visible time, which the report reads as too
little evidence.
"""
import json
from dataclasses import dataclass
from typing import Optional

from matchday.load import iso
from matchday.observations import Score
from matchday.stand_in.timeline import Appearance

POLL_S = 15
LIMIT_S = 1800


def path(match: str) -> str:
    return f"/v3/match/{match}"


def shows(status: Optional[int], body: bytes, red: int, blue: int) -> bool:
    """True when an answer of the match route shows the score `red`, `blue`."""
    if status != 200:
        return False
    result = json.loads(body)["result"]
    return result["red_score"] == red and result["blue_score"] == blue


@dataclass
class Watch:
    """One appearance's watch. `appeared_s` is the wall time of the appearance."""

    appearance: Appearance
    appeared_s: float
    polls: int = 0
    visible_s: Optional[float] = None
    ended: bool = False

    @property
    def client(self) -> str:
        return self.appearance.event

    def first_poll_s(self) -> float:
        return self.appeared_s

    def answered(self, sent_s: float, answered_s: float, status: Optional[int], body: bytes) -> Optional[float]:
        """Takes a poll's answer; the wall time of the next poll, or None when the watch has
        ended (the score shown, or the next poll would be 30 minutes or more after the
        appearance)."""
        if self.ended:
            raise ValueError(f"watch: {self.appearance.match} answered after it ended")
        self.polls += 1
        if shows(status, body, self.appearance.red_score, self.appearance.blue_score):
            self.visible_s = answered_s
            self.ended = True
            return None
        nxt = max(sent_s + POLL_S, answered_s)
        if nxt >= self.appeared_s + LIMIT_S:
            self.ended = True
            return None
        return nxt

    def score(self, appeared_rehearsal: str) -> Score:
        if not self.ended:
            raise ValueError(f"watch: {self.appearance.match} has not ended")
        return Score(match=self.appearance.match, correction=self.appearance.correction,
                     appeared_wall=iso(self.appeared_s), appeared_rehearsal=appeared_rehearsal,
                     visible_wall=None if self.visible_s is None else iso(self.visible_s), polls=self.polls)
