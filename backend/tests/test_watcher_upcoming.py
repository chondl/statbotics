"""Team lists and schedules posted before an event's matches (constraint 6; the design,
"What is asked"; the details, "Asking TBA", who asks): a posting reaches rows and files at
the next cycle, and the paths the starter saw change are followed until the watcher's
own answers show them."""

import hashlib
import json
from datetime import datetime, timezone

from src.watcher.config import GRANT_NONE, Settings
from src.watcher.server import Calls, answer
from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
NEXT = {"key": "2026ccc", "start_date": "2026-03-26", "end_date": "2026-03-28", "week": 3}
C_TEAMS = [21, 22, 23, 24, 25, 26]


def answers_with_next_week():
    answers = wf.two_events()
    answers["events/2026"].append(NEXT)
    answers["event/2026ccc/matches"] = []
    answers["event/2026ccc/teams/simple"] = []
    return answers


def test_posted_team_list(monkeypatch):
    """An event five days out: its team list goes from empty to posted (its ETag kept, as
    TBA's was), and the next cycle writes the teams' rows and files."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, answers_with_next_week())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        tba.answers["event/2026ccc/teams/simple"] = [{"key": f"frc{t}"} for t in C_TEAMS]
        clock.move(30)
        figures = w.cycle()
        w.drain()
    assert figures["changes"] == 1
    last_rows = w.rows.batches[-2:]
    assert {(2026, "team_years", f"{t}_2026") for t in C_TEAMS} <= set().union(*(b.items for b in last_rows))
    assert {f"team/{t}" for t in C_TEAMS} <= set().union(*(b.items for b in w.files.batches[-2:]))
    assert all(e is None for p, e in tba.asks if p == "event/2026ccc/teams/simple")


def test_posted_schedule(monkeypatch):
    """The same event's qualification schedule, unscored, posted: written at the next
    cycle (its matches' rows and the event's file)."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, answers_with_next_week())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        tba.answers["event/2026ccc/matches"] = [wf.match("2026ccc", 1, C_TEAMS), wf.match("2026ccc", 2, C_TEAMS)]
        clock.move(30)
        w.cycle()
        w.drain()
    rows = set().union(*(b.items for b in w.rows.batches[-2:]))
    assert {(2026, "matches", "2026ccc_qm1"), (2026, "matches", "2026ccc_qm2")} <= rows
    assert "event/2026ccc" in set().union(*(b.items for b in w.files.batches[-2:]))


def test_changed_paths_until_seen(monkeypatch, failures_seen):
    """Started by the starter for a changed path on a day without play: the watcher asks
    that path itself, without condition, every cycle, until its answer carries the
    starter's digest (TBA's cache may answer it an older copy for up to 61 s), writes it,
    and is then done. A path still differing ``blind_s`` after the start is
    ``watcher-blind``."""
    clock = wf.Clock(monkeypatch, datetime(2026, 2, 1, 18, 0, tzinfo=timezone.utc).timestamp())
    answers = {"events/2026": [NEXT], "event/2026ccc/matches": [], "event/2026ccc/teams/simple": []}
    w, tba = wf.world(monkeypatch, answers, s=Settings(grant=GRANT_NONE, blind_s=145))
    posted = [{"key": f"frc{t}"} for t in C_TEAMS]
    sha = hashlib.sha256(json.dumps(posted, sort_keys=True).encode()).hexdigest()
    with wf.running(w):
        w.rebuild()
        assert answer(w, Calls(), "GET", "/ready", b"")[0] == 200  # the grant sees it ready
        assert answer(w, Calls(), "POST", "/changed", json.dumps({"paths": {"event/2026ccc/teams/simple": sha}}).encode())[0] == 200
        w.cycle()  # TBA's cache still answers the empty list
        w.drain()
        assert w.followed and not w.done(watch_day=False)
        clock.move(30)
        tba.answers["event/2026ccc/teams/simple"] = posted
        w.cycle()
        assert not w.followed
        clock.move(30)
        w.cycle()  # nothing new, and everything written
        w.drain()
        assert w.done(watch_day=False) and not w.done(watch_day=True)
        # A path that never shows its digest goes blind.
        answer(w, Calls(), "POST", "/changed", json.dumps({"paths": {"event/2026ccc/matches": "0" * 64}}).encode())
        for _ in range(6):
            clock.move(30)
            w.cycle()
    asks = [e for p, e in tba.asks if p == "event/2026ccc/teams/simple"]
    assert asks and all(e is None for e in asks)
    assert ("watcher", "fail", "watcher-blind", "2026ccc") in failures_seen
