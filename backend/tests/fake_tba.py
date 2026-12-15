"""A fake The Blue Alliance that replays recorded answers by path.

It replaces `src.tba.main._get_tba`, the one function that reaches TBA, so
every reader above it (`get_tba`'s pickle cache and etag manifest,
`read_tba`, `src/data/tba.py`) runs as in production. Answers come from
`tests/data/tba/<path>.json` (see the README there for what was recorded and
when), or from a test's own `answer()` / `sequence()`. A path set with
`status()` or `timeout()` answers through `src.tba.main.read_answer`, the
code that reads every real answer, so the fake raises exactly what a real
answer of that status would.

What it serves, and how far each behaviour is known, in two lists:
`SEEN` (observed from TBA, with the date and the recording) and `BELIEVED`
(taken from TBA's documentation or assumed). The believed ones are the first
suspects when production disagrees.

Use:

    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.sequence("event/2026isios/alliances", [rec("alliances-20261208T003558"), ...])
    fake.advance("event/2026isios/alliances")
    fake.status("event/2026casf/matches", 503)
    fake.timeout("events/2027")
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple, Union

import src.tba.main as tba_main

DATA = Path(__file__).parent / "data" / "tba"
RECORDINGS = DATA / "recordings"

SEEN = [
    "Recorded answers, byte for byte, as JSON (the fixtures; README in tests/data/tba)",
    "`null` alliances during qualifications, HTTP 200: 2026isios 00:35 PT Tue 12-08 "
    "(recordings/2026isios/alliances-20261208T003558.json)",
    "A partial alliance list during selection, picks only, no name or backup: "
    "2026isios 01:16 PT Tue 12-08 (alliances-20261208T011601.json)",
    "All alliances at once with the playoff schedule: 2026isios 02:11 PT Tue 12-08 "
    "(alliances-20261208T021105.json; offseason only)",
    "Finished lists with `name` \"Alliance N\" and `backup` (2026cancmp); 2026isios kept "
    "no names even after the event",
    "Off-season events long after their end (fetched Tue 12-15): playoffs never entered "
    "(2026catstd), playoff matches never scored (2026kylou sf8m1, -1), finals with `time` "
    "null (2026miwyo), lists naming no `backup` for robots that played (2026sunshow), "
    "an alliance missing from the list (2026nydix)",
    "`time` is the schedule, not kept up to date: 2025alhu's qm59-qm81, played Friday "
    "evening, keep Saturday times among the playoffs (fetched Tue 12-15, "
    "event/2025alhu/matches.json); 2024micmp2's playoffs a day early, 2019isde3's "
    "qualifications 12 hours late, 2006nh's playoffs in 1900; a replay keeps one record "
    "with its slot's `time` and the replay's result (2024lake qm13); all recorded Tue 12-15",
]

BELIEVED = [
    "Alliances arriving one pick at a time at official events; synthesise with `answer()`",
    "ETag = a digest of the answer, 304 when If-None-Match matches: a simplification, "
    "TBA's ETags are NOT content fingerprints (backend/CLAUDE.md); tests that need a "
    "stale ETag set it with `etag()`",
    "A path with no recording answers 404 (get_tba sees False: no such thing)",
    "401 when the X-TBA-Auth-Key header is missing or not a key, 403 when the key is "
    "refused, as TBA's API documentation describes them; set with `status()`",
    "429 when a caller sends too many requests, as TBA documents its rate limit; set "
    "with `status()`",
    "5xx while TBA or its CDN is down, and a request that gets no answer within the "
    "client's timeout; set with `status()` and `timeout()`",
]

_MISSING = object()


def load(path: str) -> Any:
    """A recorded answer by TBA path ("event/2026cancmp/alliances")."""
    return json.loads((DATA / f"{path}.json").read_text())


def rec(event: str, name: str) -> Any:
    """A timed recording ("2026isios", "alliances-20261208T011601")."""
    return json.loads((RECORDINGS / event / f"{name}.json").read_text())


def digest(body: Any) -> str:
    raw = json.dumps(body, sort_keys=True).encode()
    return 'W/"' + hashlib.sha1(raw).hexdigest()[:16] + '"'


def response(
    code: int, raw: bytes = b"", headers: Optional[Dict[str, str]] = None
) -> Any:
    """A response as `requests` gives one: status, headers, body bytes and
    `json()` (which raises ValueError on a body that is not JSON)."""
    return SimpleNamespace(
        status_code=code,
        headers=dict(headers or {}),
        content=raw,
        json=lambda: json.loads(raw.decode("utf-8")),
    )


class FakeTBA:
    def __init__(self) -> None:
        self.sequences: Dict[str, List[Any]] = {}
        self.positions: Dict[str, int] = {}
        self.etags: Dict[str, str] = {}
        self.statuses: Dict[str, Any] = {}
        self.timeouts: set = set()
        self.calls: List[Tuple[str, Optional[str]]] = []

    @classmethod
    def install(cls, monkeypatch: Any, cache_dir: Union[str, Path]) -> "FakeTBA":
        fake = cls()
        monkeypatch.setattr(tba_main, "_get_tba", fake.get)
        monkeypatch.setattr(tba_main, "TBA_CACHE_DIR", str(cache_dir))
        return fake

    def answer(self, path: str, body: Any) -> None:
        """Serve one fixed answer for a path (a synthesised one is marked
        as such by the test that sets it)."""
        self.sequence(path, [body])

    def sequence(self, path: str, bodies: List[Any]) -> None:
        """Serve these answers in turn; `advance` moves to the next."""
        self.sequences[path] = list(bodies)
        self.positions[path] = 0
        self.statuses.pop(path, None)
        self.timeouts.discard(path)

    def advance(self, path: str) -> None:
        self.positions[path] = min(
            self.positions[path] + 1, len(self.sequences[path]) - 1
        )

    def etag(self, path: str, value: str) -> None:
        """Pin a path's ETag whatever its content (TBA's ETags are not
        fingerprints)."""
        self.etags[path] = value

    def status(
        self,
        path: str,
        code: int,
        raw: bytes = b"",
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        """Answer this path with this HTTP status (and body bytes), read by
        the production reader until the path is set again."""
        self.statuses[path] = response(code, raw, headers)
        self.timeouts.discard(path)

    def timeout(self, path: str) -> None:
        """The request for this path gets no answer within the timeout."""
        self.timeouts.add(path)
        self.statuses.pop(path, None)

    def body(self, path: str) -> Any:
        if path in self.sequences:
            return self.sequences[path][self.positions[path]]
        file = DATA / f"{path}.json"
        if not file.exists():
            return _MISSING
        return json.loads(file.read_text())

    def current_etag(self, path: str) -> Optional[str]:
        body = self.body(path)
        if body is _MISSING:
            return None
        return self.etags.get(path) or digest(body)

    def get(self, url: str, etag: Optional[str] = None) -> Tuple[Any, Optional[str]]:
        self.calls.append((url, etag))
        if url in self.timeouts:
            raise tba_main.TBAUnavailable(url, None)
        if url in self.statuses:
            return tba_main.read_answer(url, self.statuses[url], etag)
        body = self.body(url)
        if body is _MISSING:
            return tba_main.read_answer(url, response(404), etag)
        new_etag = self.current_etag(url)
        if etag is not None and etag == new_etag:
            return True, etag
        return json.loads(json.dumps(body)), new_etag

    def paths(self) -> List[str]:
        return [url for url, _ in self.calls]
