"""Unsettled windows of events and the season windows of a season
(page-load contract 2.1, 2.2). Stdlib only.

An event is unsettled from 14 hours before its start date (00:00 UTC) until
84 hours after its end date (00:00 UTC): the gate's own widening for every
time zone (-14 h, +24 h + 12 h) plus 48 hours of settling. After its window
it is settled, and from then on it is Completed (``src/data/tba.py``
``settle``). A season's windows
are its events' windows, sorted and merged where they touch or overlap; a
season-wide file carries them as ``unsettled`` so a page can tell, with no
extra request, whether the file may still change.

The frontend's ``src/api/core/freshness.ts`` holds the same rule; both
suites check ``tests/data/freshness_vectors.json``.
"""

import calendar
import re
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple

HOUR_MS = 3_600_000
BEFORE_START_MS = 14 * HOUR_MS
AFTER_END_MS = (24 + 12 + 48) * HOUR_MS

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _midnight_ms(value: Any) -> Optional[int]:
    """00:00 UTC of a ``YYYY-MM-DD`` calendar date, in ms; None for anything
    else (an event without valid dates fails a health check, F6.3)."""
    if not isinstance(value, str) or not _DATE.match(value):
        return None
    year, month, day = (int(part) for part in value.split("-"))
    if not (datetime.min.year <= year and 1 <= month <= 12):
        return None
    if not 1 <= day <= calendar.monthrange(year, month)[1]:
        return None
    midnight = datetime(year, month, day, tzinfo=timezone.utc)
    return int(midnight.timestamp()) * 1000


def event_window(start_date: Any, end_date: Any) -> Optional[Tuple[int, int]]:
    """``(from_ms, until_ms)`` of one event; None when either date is not a
    valid ``YYYY-MM-DD``."""
    start = _midnight_ms(start_date)
    end = _midnight_ms(end_date)
    if start is None or end is None:
        return None
    return start - BEFORE_START_MS, end + AFTER_END_MS


def is_settled(start_date: Any, end_date: Any, now_ms: int) -> bool:
    """Whether the event has settled at ``now_ms``: its unsettled window has
    ended. An event without two valid dates never settles (it fails the
    health check ``event_without_valid_dates``)."""
    window = event_window(start_date, end_date)
    return window is not None and now_ms >= window[1]


def _field(event: Any, name: str) -> Any:
    if isinstance(event, dict):
        return event.get(name)
    return getattr(event, name, None)


def season_windows(events: List[Any]) -> List[List[int]]:
    """The merged windows of every event (objects or dicts with ``key``,
    ``start_date``, ``end_date``). An event without two valid dates is left
    out, with a warning."""
    windows: List[Tuple[int, int]] = []
    for event in events:
        window = event_window(_field(event, "start_date"), _field(event, "end_date"))
        if window is None:
            print(f"WARNING: event without dates {_field(event, 'key')}")
            continue
        windows.append(window)
    windows.sort()
    merged: List[List[int]] = []
    for lo, hi in windows:
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged
