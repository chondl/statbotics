"""Lateness counted from a change's appearance at TBA, a silent watcher and a blind event
(the design, "Failures stay visible"; the details, "Failures")."""

import json
from datetime import datetime, timedelta, timezone

from src import failures
from src.google import site_store
from src.watcher.config import GRANT_NONE, Settings
from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)


def test_behind_from_post_result_time(monkeypatch, failures_seen):
    """A score whose rows are committed more than 270 s after TBA's own posting time is
    ``watcher-behind``, however soon the watcher saw it; one committed within it is not.
    The cycle line carries the lateness."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        now_s = int(clock.t)
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 40, posted=now_s - 300)
        tba.answers["event/2026bbb/matches"][0] = wf.match("2026bbb", 1, wf.B_TEAMS, 40, posted=now_s - 10)
        w.cycle()
        w.drain()  # rows and files written now, 300 s and 10 s after posting
        w.cycle()  # the next cycle takes what the writers finished and judges it
    behind = {f[3] for f in failures_seen if f[1:3] == ("fail", "watcher-behind")}
    assert behind == {"match/2026aaa_qm1"}
    assert w.pending == {}


def test_behind_while_unwritten(monkeypatch, failures_seen):
    """A score not yet written when its deadline passes is behind at once, not when its
    write finally lands."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        import threading

        w.rows.gate = threading.Event()
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 40, posted=int(clock.t))
        w.cycle()
        assert not [f for f in failures_seen if f[2] == "watcher-behind"]
        clock.move(271)
        w.cycle()
        assert ("watcher", "fail", "watcher-behind", "match/2026aaa_qm1") in failures_seen
        w.rows.gate.set()
        w.drain()


def _calendar(private, windows):
    private.put(
        failures.CALENDAR_KEY,
        # As the grant writes it, at T0 (its age judges the source `starter`, not tested here).
        json.dumps({"schema": 1, "watch_windows": windows, "written_ms": int(T0.timestamp() * 1000)}).encode(),
        site_store.PRIVATE_CACHE,
        "application/json",
    )


def test_late_without_cycles(monkeypatch, private):
    """On a watch day (the grant's calendar), a watcher with no finished cycle for 145 s is
    ``late`` at the failure check; outside every watch window it is not judged."""
    at = [T0]
    monkeypatch.setattr(failures, "now", lambda: at[0])
    t0_ms = int(T0.timestamp() * 1000)
    _calendar(private, [[t0_ms - 3_600_000, t0_ms + 3_600_000]])
    with failures.run("watcher", long=True) as run:
        run.checkpoint()  # a cycle finished at T0
        at[0] = T0 + timedelta(seconds=140)
        assert not [i for i in failures.verdict(at[0]).failing if i.source == "watcher"]
        at[0] = T0 + timedelta(seconds=146)
        late = [i for i in failures.verdict(at[0]).failing if i.source == "watcher"]
        assert [(i.reason, i.at) for i in late] == [("late", "2026-03-21T18:02:25Z")]
        assert failures.check_title(late[0]) == "Watcher late: watcher has finished no cycle for 145 s on a watch day"
        run.checkpoint()  # the next cycle finished: no longer late
        assert not [i for i in failures.verdict(at[0]).failing if i.source == "watcher"]
        _calendar(private, [[t0_ms - 7_200_000, t0_ms - 3_600_000]])
        at[0] = T0 + timedelta(hours=2)
        assert not [i for i in failures.verdict(at[0]).failing if i.source == "watcher"]
        private.put(failures.CALENDAR_KEY, b"not json", site_store.PRIVATE_CACHE, "application/json")
        assert [i.reason for i in failures.verdict(at[0]).failing if i.source == "calendar"] == ["record-unreadable"]


def test_cycle_lines_have_their_own_ceiling(monkeypatch, run_lines):
    """Each cycle is one line of source ``watcher``, event ``cycle``, with the interface's
    figures, under ``WATCHER_CYCLE_LINES_PER_DAY`` and outside the run lines' ceiling;
    each cycle also writes the run's record (its checkpoint), which the failure check
    judges lateness by."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE, cycle_lines_per_day=2))
    with wf.running(w):
        w.rebuild()
        for _ in range(3):
            w.cycle()
            clock.move(30)
        record = json.loads(site_store.PRIVATE_FAKE.get("failures/watcher.json"))
        assert record["last_finished"] is not None
        w.drain()
    cycles = [line["attributes"] for line in run_lines if line["attributes"].get("event") == "cycle"]
    assert len(cycles) == 2 and w.lines.held == 1
    assert set(cycles[0]) >= {
        "source", "cycle", "cycle_s", "changes", "scores_seen", "rows_upserted", "rows_written",
        "files_written", "class_a", "behind_s",
    }
    assert cycles[0]["source"] == "watcher"


def test_blind_event(monkeypatch, failures_seen):
    """An event every ask of which has failed for 145 s is ``watcher-blind``; the event
    keeps its last answers meanwhile, and the other event is not blind."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE, blind_s=145))
    with wf.running(w):
        w.rebuild()
        w.cycle()
        tba.down |= {"event/2026aaa/matches", "event/2026aaa/teams/simple"}
        for _ in range(4):
            clock.move(30)
            w.cycle()
        assert not [f for f in failures_seen if f[2] == "watcher-blind"]  # 90 s since the first failed ask
        clock.move(60)  # 150 s
        w.cycle()
        w.drain()
    blind = [f[3] for f in failures_seen if f[1:3] == ("fail", "watcher-blind")]
    assert blind == ["2026aaa"]
    assert ("watcher", "note", "tba-unavailable", "2026aaa") in failures_seen
    assert w.answers.data("event/2026aaa/matches") is not None
