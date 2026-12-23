"""The change watches of a watcher run (the watcher's design details, "The rehearsal's rules
for the watcher", rules 3, 5 and 6).

From each change's appearance at the stand-in (a score's, a correction's, a team list or a
schedule posted), two watches run side by side until each shows the change, at most 30
minutes:

- **The API**, every 15 s, as the client `watch` of the change's event: a score at
  `GET /v3/match/{key}` (the score that appeared, for a correction the recorded one), a team
  list at `GET /v3/team_events?event={event}&limit=1` (a row), a schedule at
  `GET /v3/matches?event={event}&limit=1` (a row).
- **The prepared file**, every 15 s: the event's file `event/{event}` read as a page reads it,
  at its live copy (`live/event/{event}.bin`) for an event in play, through the index
  (`manifest.bin`, then the version it names) for a posted event, which is not yet in the
  live set; at the rehearsal's data address through Cloudflare's edge, or, in a run with no
  starter to purge, at the site bucket itself (`FileReader`). The file shows a score when
  its match carries it, a team list when it lists a team event, a schedule when it lists
  the first qualification match.

A poll not answered, or answered other than 200, is followed by the next poll; only a watch
ended at 30 minutes leaves the change without its time, which the report reads as too
little evidence.
"""
import json
import zlib
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from matchday.load import iso
from matchday.load.watch import LIMIT_S, POLL_S
from matchday.observations import Change

INDEX_NAME = "manifest"  # the index, `manifest.bin` (`site_store.INDEX_KEY`)
SUFFIX = ".bin"
LIVE_PREFIX = "live/"


def api_path(kind: str, key: str, event: str) -> str:
    if kind in ("score", "correction"):
        return f"/v3/match/{key}"
    table = "team_events" if kind == "teams" else "matches"
    return f"/v3/{table}?event={event}&limit=1"


def api_shows(kind: str, status: Optional[int], body: bytes, red: Optional[int], blue: Optional[int]) -> bool:
    if status != 200:
        return False
    data = json.loads(body)
    if kind in ("score", "correction"):
        return data["result"]["red_score"] == red and data["result"]["blue_score"] == blue
    return isinstance(data, list) and len(data) > 0


def file_shows(kind: str, key: str, event: str, data: Dict[str, Any], red: Optional[int],
               blue: Optional[int]) -> bool:
    """Whether the event file `data` shows the change."""
    if kind in ("score", "correction"):
        match = next((m for m in data["matches"] if m["key"] == key), None)
        return match is not None and match["result"]["red_score"] == red and match["result"]["blue_score"] == blue
    if kind == "teams":
        return len(data["team_events"]) > 0
    return any(m["key"] == f"{event}_qm1" for m in data["matches"])


class FileReader:
    """Reads a prepared file as a page does, from `get(name) -> bytes or None`: the object
    `{name}.bin` of the site bucket (`site_store`'s rule: every object a page reads ends in
    `.bin`), None when the store holds no such object. `at` names where `get` reads: `edge`
    (the rehearsal's data address) or `bucket` (the site bucket)."""

    def __init__(self, get: Callable[[str], Optional[bytes]], at: str) -> None:
        if at not in ("edge", "bucket"):
            raise ValueError(f"changes: no place {at!r}; a file is read at the edge or the bucket")
        self.get, self.at = get, at

    def read(self, path: str, via: str) -> Optional[Dict[str, Any]]:
        """The file `path` at its live copy (`via` `live`) or through the index (`index`);
        None while the store holds no copy of it."""
        if via == "live":
            body = self.get(f"{LIVE_PREFIX}{path}")
        else:
            index = self.get(INDEX_NAME)
            if index is None:
                return None
            # The index's `blobs` name the current version of every file but the team files,
            # which an event file is not (`team_parts.build_r2_index`).
            version = json.loads(zlib.decompress(index))["blobs"].get(path)
            body = None if version is None else self.get(version)
        return None if body is None else json.loads(zlib.decompress(body))


def edge_get(http: Callable, address: str, user_agent: str, timeout_s: float) -> Callable[[str], Optional[bytes]]:
    """`get` at the rehearsal's data address through Cloudflare's edge: the body of a 200,
    None for a 404 (no such object yet) or any other answer, which the watch reads again at
    its next poll."""

    def get(name: str) -> Optional[bytes]:
        answer = http("GET", f"https://{address}/{name}{SUFFIX}", {"user-agent": user_agent}, timeout_s)
        return answer.body if answer.status == 200 else None

    return get


@dataclass
class ChangeWatch:
    """One change's two watches. `appeared_s` is the wall time of its appearance; `red`,
    `blue` the score a score's watch waits for."""

    kind: str
    key: str
    event: str
    appeared_s: float
    appeared_rehearsal: str
    stopped: bool
    via: str
    at: str
    red: Optional[int] = None
    blue: Optional[int] = None
    api_polls: int = 0
    file_polls: int = 0
    api_s: Optional[float] = None
    file_s: Optional[float] = None
    api_ended: bool = False
    file_ended: bool = False

    @property
    def client(self) -> str:
        return self.event

    @property
    def done(self) -> bool:
        return self.api_ended and self.file_ended

    def api_path(self) -> str:
        return api_path(self.kind, self.key, self.event)

    def _next(self, sent_s: float, answered_s: float) -> Optional[float]:
        nxt = max(sent_s + POLL_S, answered_s)
        return None if nxt >= self.appeared_s + LIMIT_S else nxt

    def answered(self, sent_s: float, answered_s: float, status: Optional[int], body: bytes) -> Optional[float]:
        """Takes an API poll's answer; the wall time of the next poll, or None when the API
        watch has ended."""
        if self.api_ended:
            raise ValueError(f"changes: the API watch of {self.key} answered after it ended")
        self.api_polls += 1
        if api_shows(self.kind, status, body, self.red, self.blue):
            self.api_s, self.api_ended = answered_s, True
            return None
        nxt = self._next(sent_s, answered_s)
        self.api_ended = nxt is None
        return nxt

    def read(self, sent_s: float, read_s: float, data: Optional[Dict[str, Any]]) -> Optional[float]:
        """Takes a file read; the wall time of the next read, or None when the file watch has
        ended."""
        if self.file_ended:
            raise ValueError(f"changes: the file watch of {self.key} read after it ended")
        self.file_polls += 1
        if data is not None and file_shows(self.kind, self.key, self.event, data, self.red, self.blue):
            self.file_s, self.file_ended = read_s, True
            return None
        nxt = self._next(sent_s, read_s)
        self.file_ended = nxt is None
        return nxt

    def change(self) -> Change:
        if not self.done:
            raise ValueError(f"changes: the watches of {self.key} have not ended")
        return Change(kind=self.kind, key=self.key, event=self.event, appeared_wall=iso(self.appeared_s),
                      appeared_rehearsal=self.appeared_rehearsal, stopped=self.stopped,
                      api_wall=None if self.api_s is None else iso(self.api_s),
                      file_wall=None if self.file_s is None else iso(self.file_s), file_via=self.via,
                      file_at=self.at, api_polls=self.api_polls, file_polls=self.file_polls)
