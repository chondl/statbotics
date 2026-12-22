"""The written requests (the design, "The client load", kind `written`): what readers of a
match day are taken to ask, one client per event.

- For each appearance, at random moments over the next ten rehearsal minutes: the match,
  its event, each of its six teams' team event and matches at the event, and the event's
  matches (15 requests).
- For each event in play, every rehearsal minute at a random moment: the event and its team
  events. An event is in play from its first appearance of the day to its last.

Times are planned in rehearsal time and sent at the wall time the plan maps them to, so in
the fast hours the same requests come three times as often. Every draw comes from `seed`.
"""
import json
import random
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Mapping, Sequence

from matchday.load import Send
from matchday.stand_in.timeline import Appearance
from src.clock import Plan, wall_time

SPREAD_S = 600
MINUTE_S = 60


def appearance_paths(match: str, event: str, teams: Sequence[str]) -> List[str]:
    """The requests that follow one appearance."""
    paths = [f"/v3/match/{match}", f"/v3/event/{event}"]
    for team in teams:
        paths.append(f"/v3/team_event/{team}/{event}")
        paths.append(f"/v3/matches?team={team}&event={event}")
    paths.append(f"/v3/matches?event={event}")
    return paths


def minute_paths(event: str) -> List[str]:
    """The requests of each rehearsal minute an event is in play."""
    return [f"/v3/event/{event}", f"/v3/team_events?event={event}"]


def teams_of_matches(matches_json: Sequence[Mapping[str, Any]]) -> Dict[str, List[str]]:
    """Each match's teams, by match key, from TBA's answer for an event's matches: the red
    alliance's then the blue's, as the API names them (`frc254` is `254`)."""
    out: Dict[str, List[str]] = {}
    for m in matches_json:
        teams = []
        for side in ("red", "blue"):
            for key in m["alliances"][side]["team_keys"]:
                if not key.startswith("frc"):
                    raise ValueError(f"written: {m['key']} names a team key {key!r} not starting frc")
                teams.append(key[3:])
        out[m["key"]] = teams
    return out


def teams_from_recording(answer: Callable[[str], Any], events: Sequence[str]) -> Dict[str, List[str]]:
    """Each match's teams for `events`, read from the recording's final answers
    (`Recording.answer`). An event whose matches the recording does not hold as a 200 is
    refused: its written requests could not be made."""
    out: Dict[str, List[str]] = {}
    for event in events:
        got = answer(f"event/{event}/matches")
        if got is None or got[0] != 200:
            raise ValueError(f"written: the recording holds no answer 200 for event/{event}/matches: {got and got[0]}")
        out.update(teams_of_matches(json.loads(got[1])))
    return out


def plan(appearances: Sequence[Appearance], teams: Mapping[str, Sequence[str]], clock_plan: Plan,
         seed: int) -> List[Send]:
    """The written sends, sorted by time."""
    rng = random.Random(seed)
    end = clock_plan.end
    sends: List[Send] = []

    def at(r: datetime) -> float:
        return wall_time(clock_plan, min(r, end)).timestamp()

    for a in appearances:
        for path in appearance_paths(a.match, a.event, teams[a.match]):
            sends.append(Send(at(a.at + timedelta(seconds=rng.uniform(0, SPREAD_S))), "written", a.event, path))
    spans: Dict[str, List[datetime]] = {}
    for a in appearances:
        span = spans.setdefault(a.event, [a.at, a.at])
        span[0], span[1] = min(span[0], a.at), max(span[1], a.at)
    for event in sorted(spans):
        first, last = spans[event]
        minute = first
        while minute <= last:
            for path in minute_paths(event):
                sends.append(Send(at(minute + timedelta(seconds=rng.uniform(0, MINUTE_S))), "written", event, path))
            minute += timedelta(seconds=MINUTE_S)
    sends.sort()
    return sends
