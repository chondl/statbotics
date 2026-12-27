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
    monkeypatch.setenv("WATCHER_RUNS", "starter")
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


# The sources of cph-staging's failure check, before the watcher: production judges and
# shows these and nothing more until a watcher is configured to run (WATCHER_RUNS).
PRODUCTION_SOURCES = [
    "tick", "cycle-current", "cycle-trailing", "job-blob-collection", "job-tba-sweep",
    "job-team-refresh", "job-icon-update", "job-reprocess", "job-row-store-fill", "job-replay",
    "job-season-figures-fill", "api",
]


def _quiet_production(private, now):
    """A record as production has it: begun three days ago, every scheduled source just
    finished, no watcher record, no calendar."""
    private.put("failures/_started.json", json.dumps({"schema": 1, "started": "2026-12-13T03:00:00Z"}).encode(),
                site_store.PRIVATE_CACHE, "application/json")
    for name in PRODUCTION_SOURCES:
        if failures.SOURCES[name].late.get("rule") == "no-finish":
            with failures.run(name, long=name != "tick"):
                pass


def test_production_judges_no_watcher_source(monkeypatch, private):
    """Before the cutover no watcher runs in production (``WATCHER_RUNS`` unset, ``none``):
    the failure check and ``/info`` answer exactly as with cph-staging's sources (no
    watcher source judged, read or shown, no calendar read), so ``watcher-nightly`` is not
    late though no nightly pass ever ran; where the watcher runs in containers it is."""
    now = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(failures, "now", lambda: now)
    monkeypatch.delenv("WATCHER_RUNS", raising=False)
    _quiet_production(private, now)
    reads = len(private.gets)
    v, info = failures.verdict(now), failures.public_record()
    read = set(private.gets[reads:])
    assert v.ok and v.failing == ()
    assert set(info) <= set(PRODUCTION_SOURCES)
    assert failures.CALENDAR_KEY not in read
    assert not {k for k in read if k.startswith(("failures/watcher", "failures/starter"))}
    # The same answers as a failure check that knows only cph-staging's sources.
    every = failures.SOURCES
    monkeypatch.setattr(failures, "SOURCES", {n: every[n] for n in PRODUCTION_SOURCES})
    assert (failures.verdict(now), failures.public_record()) == (v, info)
    monkeypatch.setattr(failures, "SOURCES", every)
    monkeypatch.setenv("WATCHER_RUNS", "starter")
    late = [(i.source, i.reason) for i in failures.verdict(now).failing]
    assert late == [("watcher-nightly", "late")]
    monkeypatch.setenv("WATCHER_RUNS", "plain")
    assert failures.verdict(now).ok  # the plain process runs no nightly pass and no starter


def test_writes_finish_inside_their_day(monkeypatch):
    """At UTC midnight the day's run ends only after its writes finished, so what they
    record is in the run they were handed over in."""
    from src.watcher import __main__ as main_mod
    from src.watcher.server import Calls

    clock = wf.Clock(monkeypatch, datetime(2026, 3, 21, 23, 59, 0, tzinfo=timezone.utc).timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events())
    events = []
    open_run = failures.run
    from contextlib import contextmanager

    @contextmanager
    def recorded(source, **kw):
        with open_run(source, **kw) as run:
            events.append("open")
            yield run
        events.append("close")

    monkeypatch.setattr(failures, "run", recorded)
    real_drain = w.drain
    monkeypatch.setattr(w, "drain", lambda: (events.append("drain"), real_drain())[1])
    cycles = []

    def wait(seconds):
        cycles.append(clock.t)
        clock.move(30)
        if len(cycles) == 4:
            w.stop()

    main_mod.loop(w, Calls(), w.s, wait, monotonic=lambda: clock.t)
    # Each day's run closes straight after a drain. A read again (the right newly given at
    # the first cycle) drains too, inside the run (tests/test_watcher_resync_drains.py).
    assert [e for e in events if e != "drain"] == ["open", "close", "open", "close"]
    assert all(events[i - 1] == "drain" for i, e in enumerate(events) if e == "close")


def test_a_watcher_that_lost_its_right_ends_with_a_status_the_starter_judges_unclean(monkeypatch):
    """The review of pull request 214, H2: a watcher stopped by a lost write right exited 0, a
    clean end, so on a day without play the starter started no successor and production had no
    writer. It now ends with LOST_EXIT; one that stopped otherwise ends 0."""
    from src.watcher import __main__ as main_mod
    from src.watcher.server import Calls

    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events())

    def wait(seconds):
        clock.move(30)
        w.files.lost = True  # a conditional write met a version this watcher did not write

    main_mod.loop(w, Calls(), w.s, wait, monotonic=lambda: clock.t)
    assert w.stopping and main_mod.exit_status(w) == main_mod.LOST_EXIT != 0
    w2, _ = wf.world(monkeypatch, wf.two_events())
    w2.stop()
    assert main_mod.exit_status(w2) == 0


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
    # The row code this watcher builds rows with, which the writer switch prints beside the
    # adopted records' at the first production cycle.
    from src.row_store import rows

    assert cycles[0]["row_code"] == f"{rows.inputs_version()}/{rows.digest_version()}"


def test_cycle_lines_carry_step_seconds_memory_and_send_seconds(monkeypatch, run_lines):
    """The short measurement reads each step's seconds, the rebuild's, the rows writer's
    send seconds and the watcher's memory from the cycle lines; the upload process's memory
    only when it runs in a process of its own (here the fake's puts run in its thread)."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    ticks = iter(range(0, 10_000))
    w, _ = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE))
    w._monotonic = lambda: float(next(ticks))
    w.rows.send_s = 0.0
    plan = w.rows.plan

    def plan_while_sending(*args):
        # The rows writer sends beside the cycle: 2.5 s of sending land inside this cycle.
        w.rows.send_s += 2.5
        return plan(*args)

    w.rows.plan = plan_while_sending
    with wf.running(w):
        w.rebuild()
        w.rows.send_s = 1.0
        w.cycle()
        clock.move(30)
        w.drain()
    (line,) = [l["attributes"] for l in run_lines if l["attributes"].get("event") == "cycle"]
    for name in ("ask_s", "compute_s", "plan_s", "build_s", "render_s", "handover_s"):
        assert line[name] >= 1.0, name  # each step read the moving clock at least twice
    assert line["rebuild_s"] >= 1.0
    assert line["rows_send_s"] == 3.5  # 1.0 s sent after the start, 2.5 s during the cycle
    assert 0 < line["watcher_rss_mb"] <= line["watcher_peak_mb"]
    assert "upload_rss_mb" not in line and "upload_peak_mb" not in line


def test_a_cycle_line_counts_what_the_writers_wrote_since_the_line_before(monkeypatch, run_lines):
    """The writers write beside the cycles and between them; each write is on exactly one
    line: the next one, whenever it was done (the first container run's lines showed none of
    the 8,921 files its run line counted, all written between two cycles)."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE))
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.rows.upserted, w.rows.send_s, w.files.files_written = 500, 1.5, 61  # between the cycles
        clock.move(30)
        w.cycle()
        clock.move(30)
        w.cycle()
        w.drain()
    lines = [l["attributes"] for l in run_lines if l["attributes"].get("event") == "cycle"]
    assert [(l["rows_upserted"], l["rows_send_s"], l["files_written"]) for l in lines] == [
        (0, 0.0, 0), (500, 1.5, 61), (0, 0.0, 0)]


def test_process_memory_reads_proc_status(tmp_path):
    import pytest

    from src.watcher.lines import process_memory_mb

    got = process_memory_mb("self")
    assert 0 < got["rss"] <= got["peak"]
    with pytest.raises(FileNotFoundError):
        process_memory_mb("0")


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
