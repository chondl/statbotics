"""The recorded traffic, replayed (the design, "The client load", kind `recorded`).

The busiest day of the recorded traffic (`matchday.traffic`'s export), its public API
requests in their order and spacing, at `multiplier` times the recorded rate: a request
recorded `s` seconds after the day's 00:00 UTC is sent `s / multiplier` seconds after the
run's start. The day so compressed is shorter than the run (a day at five times lasts
4 h 48 min of wall time), so it is sent again from its start until the run ends. Each
recorded client id is its own client.

A request naming a season after the rehearsal's (a `year`, an event key or a match key of
a later season) asks for something the season of the rehearsal never holds; it is left out
and counted.
"""
import gzip
import json
import re
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Tuple

from matchday.load import Send
from matchday.traffic import template_of

DAY_S = 86_400
# The path values and query parameters that name a season, by the route's own names: a
# team number is four digits too, so nothing else is read as one.
SEASON_PARAMS = ("year", "event", "match")
_LEADING_YEAR = re.compile(r"^(\d{4})")


@dataclass(frozen=True)
class Line:
    """One line of the export that the replay reads."""

    time: str
    method: str
    path: str
    query: str
    client: str


@dataclass(frozen=True)
class Replay:
    """What the replay sends, the day it was taken from and how many of that day's
    requests were left out for naming a later season."""

    day: str
    day_requests: int
    sends: Tuple[Send, ...]
    left_out_later_season: int


def read_export(body: bytes) -> List[Line]:
    """The lines of an export (gzip of JSON lines)."""
    out = []
    for text in gzip.decompress(body).decode("utf-8").splitlines():
        d = json.loads(text)
        out.append(Line(d["time"], d["method"], d["path"], d["query"], d["client"]))
    return out


def busiest_day(lines: Iterable[Line]) -> Tuple[str, int]:
    """The UTC day holding the most requests (the earlier day on a tie), and its count."""
    counts = Counter(x.time[:10] for x in lines)
    if not counts:
        raise ValueError("recorded: the export holds no request")
    day = min(counts, key=lambda d: (-counts[d], d))
    return day, counts[day]


def names_later_season(line: Line, season: int) -> bool:
    """True when the request names a season after `season`."""
    template = template_of(line.path)
    if template is None:
        raise ValueError(f"recorded: {line.path!r} is no public route; the export holds only public routes")
    named: Dict[str, str] = {}
    values = re.sub("/+", "/", line.path).strip("/").split("/")
    for t, v in zip(template.strip("/").split("/"), values):
        if t.startswith("{"):
            named[t[1:-1]] = v
    for k, v in urllib.parse.parse_qsl(line.query, keep_blank_values=True):
        named[k] = v
    for k in SEASON_PARAMS:
        m = _LEADING_YEAR.match(named[k]) if k in named else None
        if m is not None and int(m.group(1)) > season:
            return True
    return False


def _seconds_into_day(time: str) -> float:
    if not time.endswith("Z"):
        raise ValueError(f"recorded: a time not in UTC: {time!r}")
    t = datetime.fromisoformat(time[:-1] + "+00:00")
    return t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6


def plan(lines: List[Line], season: int, multiplier: int, start_s: float, end_s: float) -> Replay:
    """The recorded sends from the wall time `start_s` until `end_s`."""
    if multiplier < 1:
        raise ValueError(f"recorded: the multiplier {multiplier} is not a positive integer")
    day, count = busiest_day(lines)
    kept: List[Line] = []
    left_out = 0
    for x in lines:
        if x.time[:10] != day:
            continue
        if names_later_season(x, season):
            left_out += 1
            continue
        kept.append(x)
    period = DAY_S / multiplier
    offsets = sorted((_seconds_into_day(x.time) / multiplier, i) for i, x in enumerate(kept))
    sends: List[Send] = []
    base = start_s
    while base < end_s and offsets:
        for off, i in offsets:
            at = base + off
            if at >= end_s:
                break
            x = kept[i]
            path = x.path + (f"?{x.query}" if x.query else "")
            sends.append(Send(at, "recorded", x.client, path, x.method))
        base += period
    return Replay(day, count, tuple(sends), left_out)
