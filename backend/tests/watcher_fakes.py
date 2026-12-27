"""A small world for the watcher's cycle, every part of it a fake, so a test of the cycle's
own rules (order, coalescing, the right, lateness, the calls) runs in milliseconds.

- ``TinyTBA``: answers by path, mounted on `src.tba.main.session`; ETags by content.
- ``FakeRows``, ``FakeFiles``: the two sinks the watcher hands work to. A row or a file is
  a key and a value; the rows' ``plan`` and ``build`` and the files' ``render`` give the
  keys whose value differs from what was last handed over, as the real sinks do by digest. ``gate`` holds every write until set;
  ``failing`` makes those keys' writes fail (put back for the next cycle).
- ``compute``: the season from the held answers: one event per key of ``events/{year}``,
  its matches from ``event/{key}/matches``, a team event and a team year per team named.
"""

import hashlib
import json
import threading
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Set, Tuple

import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

import src.tba.main as tba_main
from src import clock
from src.watcher.answers import Answers
from src.watcher.config import GRANT_NONE, Settings
from src.watcher.grant import Alone
from src.watcher.watcher import Watcher
from src.watcher.writers import Batch, Outcome

YEAR = 2026


class TinyTBA(BaseAdapter):
    def __init__(self, answers: Dict[str, Any]) -> None:
        super().__init__()
        self.answers = dict(answers)
        self.down: Set[str] = set()
        self.asks: List[Tuple[str, Optional[str]]] = []

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        path = request.url[len(tba_main.read_prefix) :].partition("?")[0]
        sent = request.headers.get("If-None-Match")
        self.asks.append((path, sent))
        r = requests.Response()
        r.url, r.request, r.encoding = request.url, request, "utf-8"
        if path in self.down:
            r.status_code, r._content, r.headers = 503, b"", CaseInsensitiveDict()
            return r
        if path not in self.answers:
            r.status_code, r._content, r.headers = 404, b"", CaseInsensitiveDict()
            return r
        body = json.dumps(self.answers[path], sort_keys=True).encode()
        etag = 'W/"' + hashlib.sha256(body).hexdigest()[:16] + '"'
        if sent == etag:
            r.status_code, r._content = 304, b""
        else:
            r.status_code, r._content = 200, body
        r.headers = CaseInsensitiveDict({"ETag": etag})
        return r

    def close(self) -> None:
        return None


def match(event: str, n: int, teams: List[int], score: int = -1, posted: Optional[int] = None) -> Dict[str, Any]:
    red, blue = teams[:3], teams[3:6]
    return {
        "key": f"{event}_qm{n}",
        "comp_level": "qm",
        "alliances": {
            "red": {"score": score, "team_keys": [f"frc{t}" for t in red]},
            "blue": {"score": score, "team_keys": [f"frc{t}" for t in blue]},
        },
        "post_result_time": posted,
    }


def _obj(**kw: Any) -> SimpleNamespace:
    key = kw.pop("pk")
    o = SimpleNamespace(**kw)
    o.pk = lambda key=key: key
    return o


def compute(year: int, answers: Answers, teams: List[Any], seed: Any) -> Tuple[List[Any], Any]:
    """The season of the held answers: each match's value is its scores."""
    events, matches, team_events, team_years = {}, {}, {}, {}
    for e in answers.data(f"events/{year}") or []:
        key = e["key"]
        events[key] = _obj(pk=key, key=key, week=e.get("week", 2))
        for m in answers.data(f"event/{key}/matches") or []:
            teams_in = [int(t[3:]) for c in ("red", "blue") for t in m["alliances"][c]["team_keys"]]
            matches[m["key"]] = _obj(
                pk=m["key"], key=m["key"], event=key,
                score=(m["alliances"]["red"]["score"], m["alliances"]["blue"]["score"]),
            )
            played = m["alliances"]["red"]["score"] >= 0
            for t in teams_in:
                team_events[f"{t}_{key}"] = _obj(pk=f"{t}_{key}", team=t, event=key)
                ty = team_years.setdefault(f"{t}_{year}", _obj(pk=f"{t}_{year}", team=t, count=0))
                ty.count += played
        for row in answers.data(f"event/{key}/teams/simple") or []:
            t = int(row["key"][3:])
            team_events[f"{t}_{key}"] = _obj(pk=f"{t}_{key}", team=t, event=key)
            team_years.setdefault(f"{t}_{year}", _obj(pk=f"{t}_{year}", team=t, count=0))
    return teams, (SimpleNamespace(year=year), team_years, events, team_events, matches, {})


def season_total(objs: Any) -> int:
    return sum(max(0, s) for m in objs[4].values() for s in m.score)


class FakePast:
    index_header = {"hist_epoch": 1, "hist_epochs": {}}
    # Every season the copy holds (none of their team years): a trailing season is live only
    # while its window is open (`past.live_years`).
    by_year: Dict[int, Dict[int, Any]] = {y: {} for y in range(2002, 2100)}

    def seed(self, year: int, live: Any) -> Dict[int, Any]:
        return {}

    def by_team(self, years: List[int]) -> Dict[int, List[Any]]:
        return {}


class _Sink:
    def __init__(self) -> None:
        self.planned: Dict[Any, Any] = {}
        self.written: Dict[Any, Any] = {}
        self.batches: List[Batch] = []
        self.gate: Optional[threading.Event] = None
        self.failing: Set[Any] = set()
        self.lost = False
        self.loads = 0
        self.lock = threading.Lock()

    def load(self, *args: Any) -> None:
        self.loads += 1
        with self.lock:
            self.planned = dict(self.written)

    def _changed(self, values: Dict[Any, Any]) -> Dict[Any, Any]:
        with self.lock:
            out = {k: v for k, v in values.items() if self.planned.get(k) != v}
            self.planned.update(out)
        return out

    def write(self, batch: Batch) -> Outcome:
        if self.gate is not None:
            self.gate.wait()
        with self.lock:
            self.batches.append(batch)
            failed = {k for k in batch.items if k in self.failing}
            for k, v in batch.items.items():
                if k in failed:
                    if self.planned.get(k) == v:
                        if k in self.written:
                            self.planned[k] = self.written[k]
                        else:
                            self.planned.pop(k, None)
                else:
                    self.written[k] = v
        return Outcome(batch=batch, written=set(batch.items) - failed, failed=failed, done_ms=clock.now_ms(), extra=self.extra())

    def extra(self) -> Dict[str, Any]:
        return {}


class FakeRows(_Sink):
    upserted = 0
    rows_written = 0
    send_s = 0.0

    def plan(self, year: int, objs: Any, teams: Any) -> SimpleNamespace:
        """The keys whose value differs from what was last handed over (`Rows.plan`)."""
        values = {(year, "matches", k): m.score for k, m in objs[4].items()}
        values.update({(year, "events", k): len([m for m in objs[4].values() if m.event == k]) for k in objs[2]})
        # A season-wide figure: every team year carries the season's total.
        total = season_total(objs)
        values.update({(year, "team_years", k): total for k in objs[1]})
        with self.lock:
            keys = {k for k, v in values.items() if self.planned.get(k) != v}
        tables: Dict[str, Dict[str, str]] = {}
        for (_, table, k), v in values.items():
            tables.setdefault(table, {})[k] = str(v)
        return SimpleNamespace(values=values, keys=keys, digests=lambda: tables)

    def build(self, plan: SimpleNamespace, keys: Set[Any]) -> Dict[Any, Any]:
        """These keys of the plan, built (`Rows.build`)."""
        return self._changed({k: plan.values[k] for k in plan.keys & set(keys)})

    def changed(self, year: int, objs: Any, teams: Any) -> Dict[Any, Any]:
        p = self.plan(year, objs, teams)
        return self.build(p, p.keys)

    def hashes(self, year: int) -> Dict[str, str]:
        return {f"{t}/{k}": str(v) for (y, t, k), v in self.planned.items() if y == year}


class FakeFiles(_Sink):
    files_written = 0
    class_a = 0

    def __init__(self, purges: Optional[bool] = None) -> None:
        super().__init__()
        self.purged = purges
        # Until when the upload process may start a put, as the watcher last told it.
        self.allowed_until: Optional[float] = None
        self.started = self.closed = False

    def allow_until(self, ms: float) -> None:
        self.allowed_until = ms

    def sync_live(self, now_ms: int) -> List[str]:
        """The live copies (interface 10): the fake holds none, so none changes."""
        return []

    def unwritten_index(self) -> Dict[str, Any]:
        """An index batch whose write failed: the fake's writes never fail."""
        return {}

    def index_batch(self, fixed: Dict[str, bytes]) -> Dict[str, bytes]:
        """The items that write the index though no file changed (`Files.index_batch`)."""
        return {"manifest.bin": b"", **fixed}

    def take_slowest_put(self) -> float:
        return 0.0

    def upload_pid(self) -> Optional[int]:
        """The fake's puts run in the writer's thread: no upload process of its own."""
        return None

    def start(self) -> None:
        self.started = True

    def close(self) -> None:
        self.closed = True

    def render(self, year: int, prev: Any, inputs: Any) -> Dict[str, Any]:
        objs = inputs.live[year]
        values = {f"event/{k}": str(sorted((m.key, m.score) for m in objs[4].values() if m.event == k)) for k in objs[2]}
        values[f"events/{year}"] = str(sorted(objs[2]))
        # Season-wide figures: every team's file and the season list carry the total.
        total = season_total(objs)
        values.update({f"team/{te.team}": f"{te.event}:{total}" for te in objs[3].values()})
        values[f"team_years/{year}"] = str(total)
        return self._changed(values)

    def digests(self) -> Dict[str, str]:
        return {k: str(v) for k, v in self.planned.items()}

    def published(self) -> Dict[str, str]:
        return {}

    def extra(self) -> Dict[str, Any]:
        return {"purged": self.purged}


# The index header a test that makes `Files` itself sets (the watcher sets its own before any
# index can be handed over: `Files.header`, `HeaderUnset`).
TEST_HEADER: Dict[str, Any] = {"hist_epoch": 1, "hist_epochs": {}, "trailing_year": None, "trailing_windows": {}}


class FakeStore:
    """The store's interface over a dict, with ETags."""

    class StoreConflict(Exception):
        pass

    def __init__(self) -> None:
        self.objects: Dict[str, Tuple[bytes, str]] = {}
        self.n = 0

    def read(self, key: str) -> Optional[SimpleNamespace]:
        got = self.objects.get(key)
        return None if got is None else SimpleNamespace(body=got[0], etag=got[1])

    def write(self, key: str, body: bytes, if_match: Optional[str]) -> str:
        held = self.objects.get(key)
        if (held is None) != (if_match is None) or (held is not None and held[1] != if_match):
            raise FakeStore.StoreConflict(key)
        self.n += 1
        etag = f"e{self.n}"
        self.objects[key] = (body, etag)
        return etag


A_TEAMS = [1, 2, 3, 4, 5, 6]
B_TEAMS = [7, 8, 9, 10, 11, 12]


def two_events(week_a: int = 2) -> Dict[str, Any]:
    """Two events playing on Sat 2026-03-21, two scheduled matches each, none scored."""
    return {
        "events/2026": [
            {"key": "2026aaa", "start_date": "2026-03-19", "end_date": "2026-03-21", "week": week_a},
            {"key": "2026bbb", "start_date": "2026-03-19", "end_date": "2026-03-21", "week": 2},
        ],
        "event/2026aaa/matches": [match("2026aaa", 1, A_TEAMS), match("2026aaa", 2, A_TEAMS)],
        "event/2026bbb/matches": [match("2026bbb", 1, B_TEAMS), match("2026bbb", 2, B_TEAMS)],
        "event/2026aaa/teams/simple": [{"key": f"frc{t}"} for t in A_TEAMS],
        "event/2026bbb/teams/simple": [{"key": f"frc{t}"} for t in B_TEAMS],
    }


class Clock:
    """The calendar clock the tests move (`clock._wall_s`)."""

    def __init__(self, monkeypatch: Any, at: float) -> None:
        self.t = at
        monkeypatch.setattr(clock, "_wall_s", lambda: self.t)

    def move(self, seconds: float) -> None:
        self.t += seconds

    def ms(self) -> int:
        return int(self.t * 1000)


def running(w: Watcher) -> Any:
    from contextlib import contextmanager

    from src import failures

    @contextmanager
    def ctx() -> Any:
        with failures.run("watcher", long=True) as run:
            w.run = run
            yield w

    return ctx()


def world(monkeypatch: Any, answers: Dict[str, Any], s: Optional[Settings] = None, grant: Any = None,
          files: Optional[FakeFiles] = None, hold_frozen: Any = None) -> Tuple[Watcher, TinyTBA]:
    """A watcher over a tiny TBA and the fake sinks; the current season pinned to 2026. Its
    rebuild freezes nothing unless ``hold_frozen`` is given (a freeze lasts the process's
    life, and the suite's process runs many watchers)."""
    import src.constants as constants

    monkeypatch.setattr(constants, "CURR_YEAR", YEAR)
    tba = TinyTBA(answers)
    session = requests.Session()
    session.mount(tba_main.read_prefix, tba)
    monkeypatch.setattr(tba_main, "session", session)
    w = Watcher(
        s or Settings(grant=GRANT_NONE),
        answers=Answers(),
        grant=grant or Alone(),
        rows=FakeRows(),
        files=files or FakeFiles(),
        store=FakeStore(),
        past=FakePast,
        compute=compute,
        load_teams=lambda answers: [],
        team_pages=lambda: [],
        published_teams=lambda teams, live, past: teams,
        hold_frozen=hold_frozen or (lambda: None),
    )
    return w, tba
