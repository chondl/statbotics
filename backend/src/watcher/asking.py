"""What the watcher asks TBA each cycle: the asking tiers (the design, "What is asked,
every day of a live season"; the details, "Asking TBA").

Pure: the events of a season, the calendar clock and when each path was last asked go
in, the asks of this cycle come out. `Answers` asks them.

| What | How often | Condition |
|---|---|---|
| `events/{year}` | every cycle | `If-None-Match` |
| matches and team list, events playing or starting within `near_days` | every cycle | matches with, team lists without |
| the same, events starting within `mid_days` | every `mid_s` | as above |
| the same, events further out | every `far_s` | as above |
| matches of events ended and not settled | every `ended_s` | `If-None-Match` |
| rankings and alliances | when the event's matches changed | `If-None-Match` |
| rankings, events in their watch window with a match scored | every cycle | `If-None-Match` |
| alliances, the same with their qualification matches over or none | every cycle | `If-None-Match` |
| alliances | every cycle while they are chosen | `If-None-Match` |

An event without two valid dates is asked as a playing one.

Team lists are asked without a condition: TBA's ETag for `teams/simple` stayed the same
while a list went from 0 to 30 teams (`backend/CLAUDE.md`, "TBA ETags are NOT content
fingerprints").
"""

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.site import freshness
from src.watcher.config import Settings

DAY_MS = 24 * 3_600_000
HOUR_MS = 3_600_000
# A watch day's window around an event: from 14 h before its first day (00:00 UTC) to
# 12 h after its last (24 h + 12 h after its end date's 00:00 UTC), the window the
# mirror already uses (`src/site/freshness.py`, the gate's widening).
WATCH_BEFORE_MS = 14 * HOUR_MS
WATCH_AFTER_MS = 36 * HOUR_MS

PLAYING = "playing"  # in its watch window, or starting within near_days
MID = "mid"
FAR = "far"
ENDED = "ended"  # past its watch window, not settled
SETTLED = "settled"  # asked by the nightly pass only


@dataclass(frozen=True)
class Ask:
    path: str
    conditional: bool


def events_path(year: int) -> str:
    return f"events/{year}"


def matches_path(key: str) -> str:
    return f"event/{key}/matches"


def teams_path(key: str) -> str:
    return f"event/{key}/teams/simple"


def rankings_path(key: str) -> str:
    return f"event/{key}/rankings"


def alliances_path(key: str) -> str:
    return f"event/{key}/alliances"


def districts_path(year: int) -> str:
    return f"districts/{year}"


def every_path(events: List[Dict[str, Any]]) -> List[Ask]:
    """Every event path the season's ingest reads, without condition: the rebuild's asks,
    and the nightly pass's (matches first)."""
    keys = sorted(e["key"] for e in events)
    asks = [Ask(matches_path(k), False) for k in keys]
    for k in keys:
        asks += [Ask(teams_path(k), False), Ask(rankings_path(k), False), Ask(alliances_path(k), False)]
    return asks


def district_team_asks(districts: Any) -> List[Ask]:
    """Each district's team list (the ingest reads them for the team years' districts)."""
    if not isinstance(districts, list):
        return []
    return [Ask(f"district/{d['key']}/teams", False) for d in districts if isinstance(d, dict) and "key" in d]


def event_of(path: str) -> Optional[str]:
    """The event a path is about (``event/2026casf/matches`` -> ``2026casf``)."""
    parts = path.split("/")
    return parts[1] if len(parts) >= 3 and parts[0] == "event" else None


def watch_window(event: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    """``(from_ms, until_ms)`` of an event's watch window; None without two valid dates."""
    window = freshness.event_window(event.get("start_date"), event.get("end_date"))
    if window is None:
        return None
    start_ms = window[0] + freshness.BEFORE_START_MS
    end_ms = window[1] - freshness.AFTER_END_MS
    return start_ms - WATCH_BEFORE_MS, end_ms + WATCH_AFTER_MS


def tier(event: Dict[str, Any], now_ms: int, s: Settings) -> str:
    """The tier an event is asked by at ``now_ms``. An event without two valid dates (the
    health check ``event_without_valid_dates`` names it; the calendar's ``undated``) is
    asked every cycle, as the starter asks it and the tick's full read reads it."""
    window = watch_window(event)
    if window is None:
        return PLAYING
    if freshness.is_settled(event.get("start_date"), event.get("end_date"), now_ms):
        return SETTLED
    if now_ms >= window[1]:
        return ENDED
    start_ms = window[0] + WATCH_BEFORE_MS
    if now_ms >= window[0] or start_ms - now_ms <= s.near_days * DAY_MS:
        return PLAYING
    if start_ms - now_ms <= s.mid_days * DAY_MS:
        return MID
    return FAR


def interval_s(kind: str, s: Settings) -> float:
    return {PLAYING: 0.0, MID: s.mid_s, ENDED: s.ended_s, FAR: s.far_s}[kind]


def is_watch_day(events: Iterable[Dict[str, Any]], now_ms: int) -> bool:
    """Whether some event is within its watch window at ``now_ms``."""
    for event in events:
        window = watch_window(event)
        if window is not None and window[0] <= now_ms < window[1]:
            return True
    return False


def _due(path: str, every_s: float, now_ms: int, last_asked: Dict[str, int]) -> bool:
    last = last_asked.get(path)
    return last is None or every_s <= 0 or now_ms - last >= every_s * 1000


def first_asks(
    year: int, events: List[Dict[str, Any]], now_ms: int, last_asked: Dict[str, int], s: Settings
) -> List[Ask]:
    """A cycle's first round: the season's event list, then each event's matches and
    team list by its tier (matches first, so their answers come back first)."""
    asks = [Ask(events_path(year), True)]
    team_lists: List[Ask] = []
    for event in sorted(events, key=lambda e: e["key"]):
        kind = tier(event, now_ms, s)
        if kind == SETTLED:
            continue
        key, every = event["key"], interval_s(kind, s)
        if _due(matches_path(key), every, now_ms, last_asked):
            asks.append(Ask(matches_path(key), True))
        if kind != ENDED and _due(teams_path(key), every, now_ms, last_asked):
            team_lists.append(Ask(teams_path(key), False))
    return asks + team_lists


def follow_asks(changed_events: Iterable[str], choosing: Iterable[str]) -> List[Ask]:
    """A cycle's second round: rankings and alliances of each event whose matches
    changed, and the alliances of each event choosing them."""
    changed = sorted(set(changed_events))
    asks = [Ask(rankings_path(k), True) for k in changed]
    asks += [Ask(alliances_path(k), True) for k in sorted(set(changed) | set(choosing))]
    return asks


def standing_asks(events: List[Dict[str, Any]], now_ms: int, matches_of: Any) -> List[Ask]:
    """Every cycle, as the tick reads an active event's rankings and alliances before its
    matches shortcut (`src/data/tba.py` `check_year_partial`): within each event's watch
    window, its rankings once a match is scored, its alliances once its qualification
    matches are all scored or when it has none. ``matches_of(key)``: the event's held
    matches. TBA's cache can answer an event's rankings older than its matches; asked
    every cycle, a rankings change without a match change is seen within a cycle of TBA."""
    asks: List[Ask] = []
    for event in sorted(events, key=lambda e: e["key"]):
        window = watch_window(event)
        if window is None or not window[0] <= now_ms < window[1]:
            continue
        key = event["key"]
        matches = matches_of(key)
        matches = [m for m in matches if isinstance(m, dict)] if isinstance(matches, list) else []
        if any(_scored(m) for m in matches):
            asks.append(Ask(rankings_path(key), True))
        quals = [m for m in matches if m.get("comp_level") == "qm"]
        if not quals or all(_scored(m) for m in quals):
            asks.append(Ask(alliances_path(key), True))
    return asks


def _scored(match: Dict[str, Any]) -> bool:
    alliances = match.get("alliances") or {}
    scores = [(alliances.get(c) or {}).get("score") for c in ("red", "blue")]
    return all(isinstance(x, (int, float)) and x >= 0 for x in scores)


def choosing_alliances(matches: Any) -> bool:
    """An event between its last qualification match and its first playoff match: every
    qualification match scored, no playoff match scored."""
    if not isinstance(matches, list):
        return False
    quals = [m for m in matches if isinstance(m, dict) and m.get("comp_level") == "qm"]
    playoffs = [m for m in matches if isinstance(m, dict) and m.get("comp_level") not in (None, "qm")]
    return bool(quals) and all(_scored(m) for m in quals) and not any(_scored(m) for m in playoffs)
