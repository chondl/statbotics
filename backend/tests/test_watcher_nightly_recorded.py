"""The nightly pass over a recorded match day (the rehearsal's stand-in): it asks only paths a
match day's recording holds, so the rehearsal's pass completes, and a path the recording does
not hold still fails it.

The short measurement of Fri 2026-12-25 saw the rehearsal's nightly pass fail at its icons:
the stand-in answered `event/{key}/team_media` 422 (not recorded) for every event. The
recording is `matchday/record.py`'s, which declares what it fetches: the live season's
`events`, `districts`, each district's teams, each event's four paths and the team pages. The
icons ask team media and the recheck a past season's paths: production's nightly jobs, whose
inputs no match day's recording holds. The tests build a recording with the recorder itself,
so its declared paths are the ones the rehearsal's recording has.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List

import requests
from requests.adapters import BaseAdapter

import src.constants as constants
import src.tba.main as tba_main
from matchday import record as record_mod
from src import failures
from src.watcher import nightly
from src.watcher.answers import Answers
from src.watcher.asking import Ask
from tests import watcher_fakes as wf

STAND_IN = "http://stand-in.example/api/v3/"
NOW = datetime(2026, 3, 21, 11, 0, tzinfo=timezone.utc)
NIGHT = NOW.date().isoformat()


def tba_answers() -> Dict[str, Any]:
    """A small season as TBA answers it: two events, one district, teams pages."""
    answers = dict(wf.two_events())
    answers["districts/2026"] = [{"key": "2026fim"}]
    answers["district/2026fim/teams"] = [{"key": "frc1"}]
    for key in ("2026aaa", "2026bbb"):
        answers[f"event/{key}/rankings"] = None
        answers[f"event/{key}/alliances"] = None
    answers["teams/0"] = [{"key": "frc1", "team_number": 1}]
    return answers


def recording() -> Dict[str, bytes]:
    """The recorder's own recording of `tba_answers` (`record.record`): its declared paths."""
    answers = tba_answers()

    def fetch(path: str):
        if path.startswith("teams/") and path not in answers:
            return 200, b"[]", 1
        return 200, json.dumps(answers[path]).encode("utf-8"), 1

    _, bodies = record_mod.record(fetch, 2026, "2026-03-22T00:00:00Z", "test")
    return bodies


class StandIn(BaseAdapter):
    """The stand-in's rule for the paths: a recorded path's body, 422 for any other
    (`matchday/stand_in/app.py`), every path asked kept."""

    def __init__(self, bodies: Dict[str, bytes]) -> None:
        super().__init__()
        self.bodies = bodies
        self.asked: List[str] = []
        self.unrecorded: List[str] = []

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        path = request.url[len(STAND_IN):].split("?")[0]
        self.asked.append(path)
        r = requests.Response()
        r.request = request
        r.url = request.url
        if path in self.bodies:
            r.status_code = 200
            r._content = self.bodies[path]
        else:
            self.unrecorded.append(path)
            r.status_code = 422
            r._content = json.dumps({"stand_in": "not recorded", "path": path}).encode("utf-8")
        r.headers["Content-Type"] = "application/json"
        return r

    def close(self) -> None:
        pass


def at_the_stand_in(monkeypatch, bodies: Dict[str, bytes]) -> StandIn:
    stand_in = StandIn(bodies)
    session = requests.Session()
    session.mount(STAND_IN, stand_in)
    # A rehearsal process: TBA_URL is the stand-in's (read by `settings.tba_url` at call time;
    # the reader took its prefix from it at import).
    monkeypatch.setenv("TBA_URL", STAND_IN)
    monkeypatch.setattr(tba_main, "read_prefix", STAND_IN)
    monkeypatch.setattr(tba_main, "session", session)
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    return stand_in


def frozen_answers(bodies: Dict[str, bytes]) -> Answers:
    """What the watcher froze: the season's event list and districts, as recorded."""
    held = Answers()
    held.ask([Ask("events/2026", False), Ask("districts/2026", False)], 0)
    return held


def test_the_pass_over_a_recorded_day_asks_only_recorded_paths(monkeypatch, failures_seen):
    """TBA asked afresh over the recording: every path asked is one the recorder fetched, none
    unrecorded, nothing failed."""
    bodies = recording()
    stand_in = at_the_stand_in(monkeypatch, bodies)
    with failures.run("watcher-nightly", long=True):
        held = frozen_answers(bodies)
        nightly.new_answers(held, [2026], 0)
    assert stand_in.unrecorded == []
    assert set(stand_in.asked) <= set(bodies)
    assert not [f for f in failures_seen if f[1] == "fail"]


def test_a_path_the_recording_lacks_still_fails(monkeypatch, failures_seen):
    """No fallback: an event path missing from the recording is answered 422 by the stand-in
    and fails the pass's run (``tba-unreadable`` naming the event), as the measurement's
    pass failed at the icons."""
    bodies = recording()
    del bodies["event/2026aaa/rankings"]
    stand_in = at_the_stand_in(monkeypatch, bodies)
    with failures.run("watcher-nightly", long=True):
        held = frozen_answers(bodies)
        nightly.new_answers(held, [2026], 0)
    assert stand_in.unrecorded == ["event/2026aaa/rankings"]
    assert ("watcher-nightly", "fail", "tba-unreadable", "2026aaa") in failures_seen


def _whole_pass(monkeypatch) -> List[Any]:
    """`run_pass` with its parts recorded in order (as test_watcher_nightly's order test)."""
    from src.watcher import store, sweep

    order: List[Any] = []
    computed = {2026: object()}
    frozen = [nightly.Frozen(year=2026, cycle=1, answers={}, rows={}, files={}, raw=b"x")]
    monkeypatch.setattr(nightly, "check", lambda st, years, curr, client=None: (
        nightly.Result(frozen=frozen), computed, [], nightly.Answers()))
    monkeypatch.setattr(nightly, "health", lambda c: order.append("health") or {})
    monkeypatch.setattr(nightly, "keep_frozen", lambda st, f, d: order.append("frozen") or [])
    monkeypatch.setattr(nightly, "keep_index", lambda st, d: order.append("index"))
    monkeypatch.setattr(nightly, "new_answers", lambda a, y, n: order.append("new_answers") or {})
    monkeypatch.setattr(nightly, "tables", lambda st, c, t: order.append("tables") or [])
    monkeypatch.setattr(nightly, "icons", lambda st, c, d: order.append("icons"))
    monkeypatch.setattr(sweep, "recheck", lambda st, now: order.append("recheck") or sweep.Visit(year=2019))
    monkeypatch.setattr(nightly, "live_years", lambda curr, past: [2026])
    monkeypatch.setattr(nightly.Past, "read", classmethod(lambda cls, st: None))
    nightly.run_pass(store, 2026, NOW, post=lambda p, b: (order.append(("report", p)), (200, {}))[1])
    return order


def test_over_a_recorded_day_the_icons_and_the_recheck_are_left_out(monkeypatch, capsys):
    """At the stand-in the pass runs every step up to the report, then neither the icons (team
    media) nor the recheck (a past season): the measurement's pass failed at the first."""
    at_the_stand_in(monkeypatch, recording())
    order = _whole_pass(monkeypatch)
    assert order == ["health", "frozen", "index", "new_answers", "tables"]
    assert "left_out=icons,recheck" in capsys.readouterr().out


def test_at_tba_the_pass_runs_the_icons_and_the_recheck(monkeypatch):
    """Production's pass (TBA's own address) is unchanged: the icons and the recheck run."""
    monkeypatch.delenv("TBA_URL", raising=False)
    order = _whole_pass(monkeypatch)
    assert order[-2:] == ["icons", "recheck"]
