"""The answers the watcher holds: TBA's newest answer to every path it asks, with its
body as TBA sent it, its ETag, the body's SHA-256 and when that body was first seen.

`ask` asks a round of paths, up to `ASK_WORKERS` at a time, through TBA's session
(`src.tba.main.session`, where the tests mount the stand-in), reads each answer with
`src.tba.main.read_answer` as every TBA read is read, and returns the paths whose body
changed. The season is computed from these answers (`season.compute_season`, which
serves them to the tick's own reader through the same session).

An ask TBA does not answer readably is recorded as built (`tba_main.answered`: a note for
an outage or a 429, a failure otherwise) and the path keeps its last answer; the time of
its first failed ask is kept, and an event every asked path of which has failed for
`blind_s` is `watcher-blind` (`blind_events`).
"""

import hashlib
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union

import requests

import src.tba.main as tba_main
from src.watcher.asking import Ask, event_of

# TBA asked 10 at a time (the details, "Asking TBA": about 5 s a cycle).
ASK_WORKERS = 10

# (data, etag, raw body); (True, etag, None) for a 304, (False, None, None) for a 404.
Got = Tuple[Union[Any, bool], Optional[str], Optional[bytes]]


@dataclass
class Held:
    data: Any
    raw: bytes
    etag: Optional[str]
    sha: str
    seen_ms: int


def body_sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def get(path: str, etag: Optional[str]) -> Got:
    """One ask. A fault raises its ``TBAFault``, as ``tba_main._get_tba`` does."""
    headers = {} if etag is None else {"If-None-Match": etag}
    started = tba_main._monotonic()
    try:
        response = tba_main.session.get(tba_main.read_prefix + path, headers=headers, timeout=tba_main.TIMEOUT_S)
    except requests.RequestException as e:
        elapsed_s = round(tba_main._monotonic() - started, 3)
        raise tba_main.TBAUnavailable(path, None, cause=tba_main.unanswered_cause(e), elapsed_s=elapsed_s) from e
    data, new_etag = tba_main.read_answer(path, response, etag)
    raw = response.content if response.status_code == 200 else None
    return data, new_etag, raw


class Answers:
    def __init__(self) -> None:
        self.held: Dict[str, Held] = {}
        self.asked_ms: Dict[str, int] = {}
        # path -> the time of the first failed ask since it was last answered
        self.failing_since: Dict[str, int] = {}
        # event -> the first failed ask about it since any of its paths was last answered
        self.event_failing_since: Dict[str, int] = {}
        self.lock = threading.Lock()

    def data(self, path: str) -> Any:
        held = self.held.get(path)
        return None if held is None else held.data

    def digests(self) -> Dict[str, str]:
        return {p: h.sha for p, h in self.held.items()}

    def ask(self, asks: List[Ask], now_ms: int) -> List[str]:
        """Ask every path of ``asks``; the paths whose body changed, in the order asked."""
        if not asks:
            return []
        with ThreadPoolExecutor(max_workers=ASK_WORKERS) as pool:
            futures: List[Tuple[Ask, Future]] = [(a, pool.submit(get, a.path, self._etag(a))) for a in asks]
            changed: List[str] = []
            for a, future in futures:
                # The fault, if any, is raised and recorded here, in the run's thread.
                got = tba_main.answered(future.result)
                self.asked_ms[a.path] = now_ms
                if self.take(a.path, got, now_ms):
                    changed.append(a.path)
        return changed

    def _etag(self, a: Ask) -> Optional[str]:
        held = self.held.get(a.path)
        return held.etag if a.conditional and held is not None else None

    def take(self, path: str, got: Union[Got, tba_main.Unanswered], now_ms: int) -> bool:
        """One answer into what is held; True when its body changed."""
        event = event_of(path)
        if isinstance(got, tba_main.Unanswered):
            self.failing_since.setdefault(path, now_ms)
            if event is not None:
                self.event_failing_since.setdefault(event, now_ms)
            return False
        self.failing_since.pop(path, None)
        if event is not None:
            self.event_failing_since.pop(event, None)
        data, etag, raw = got
        held = self.held.get(path)
        if data is True:
            if held is not None:
                held.etag = etag
            tba_main.answered_again(path)
            return False
        if data is False:
            if held is not None:
                # TBA no longer has a path the watcher holds: the answer stays (F2.2).
                tba_main.gone(path)
            return False
        tba_main.answered_again(path)
        assert raw is not None
        sha = body_sha(raw)
        if held is not None and held.sha == sha:
            held.etag = etag
            return False
        with self.lock:
            self.held[path] = Held(data=data, raw=raw, etag=etag, sha=sha, seen_ms=now_ms)
        return True

    def blind_events(self, now_ms: int, blind_s: float) -> List[str]:
        """Events every ask about which has failed for ``blind_s`` or longer: asked and
        unanswered since then, with no answer to any of their paths in between."""
        return sorted(k for k, since in self.event_failing_since.items() if now_ms - since >= blind_s * 1000)
