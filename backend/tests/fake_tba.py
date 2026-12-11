"""A fake The Blue Alliance that replays recorded answers by path.

It replaces `src.tba.main._get_tba`, the one function that reaches TBA, so
every reader above it (`get_tba`'s pickle cache and etag manifest,
`read_tba`, `src/data/tba.py`) runs as in production. Answers come from
`tests/data/tba/<path>.json` (see the README there for what was recorded and
when), or from a test's own `answer()` / `sequence()`.

What it serves, and how far each behaviour is known:

| Behaviour | Seen or believed |
|---|---|
| Recorded answers, byte for byte, as JSON | Observed (the fixtures) |
| `null` alliances during qualifications, HTTP 200 | Observed, 2026isios 00:35 Tue 12-08 |
| A partial alliance list during selection: picks only, no name/backup | Observed, 2026isios 01:16 Tue 12-08 |
| All alliances at once with the playoff schedule | Observed, 2026isios 02:11 Tue 12-08 (offseason only) |
| Alliances arriving one pick at a time at official events | Believed; synthesise with `answer()` |
| Finished lists with `name` "Alliance N" and `backup` | Observed (2026cancmp); 2026isios kept no names even after the event |
| ETag = a digest of the answer, 304 when If-None-Match matches | Believed simplification: TBA's ETags are NOT content fingerprints (backend/CLAUDE.md); tests that need a stale ETag set it with `etag()` |
| A path with no recording answers non-200 (get_tba sees False) | Believed |

Use:

    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.sequence("event/2026isios/alliances", [rec("alliances-20261208T003558"), ...])
    fake.advance("event/2026isios/alliances")
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import src.tba.main as tba_main

DATA = Path(__file__).parent / "data" / "tba"
RECORDINGS = DATA / "recordings"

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


class FakeTBA:
    def __init__(self) -> None:
        self.sequences: Dict[str, List[Any]] = {}
        self.positions: Dict[str, int] = {}
        self.etags: Dict[str, str] = {}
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

    def advance(self, path: str) -> None:
        self.positions[path] = min(
            self.positions[path] + 1, len(self.sequences[path]) - 1
        )

    def etag(self, path: str, value: str) -> None:
        """Pin a path's ETag whatever its content (TBA's ETags are not
        fingerprints)."""
        self.etags[path] = value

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
        body = self.body(url)
        if body is _MISSING:
            return False, None
        new_etag = self.current_etag(url)
        if etag is not None and etag == new_etag:
            return True, etag
        return json.loads(json.dumps(body)), new_etag

    def paths(self) -> List[str]:
        return [url for url, _ in self.calls]
