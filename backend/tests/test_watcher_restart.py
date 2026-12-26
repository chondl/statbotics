"""Starting and restarting (the details, "Starting, deploys and restarts"): nothing is
written before the rebuild ends, and a watcher stopped in the middle of a cycle, with
writes in flight, is followed by one whose rebuild ends equal to the tick's publish."""

import threading
from datetime import datetime, timedelta, timezone

import pytest

from src.google import state_objects
from src.row_store import rows as rs
from src.watcher.server import Calls, answer
from src.watcher.writers import Outcome
from tests import watcher_fakes as wf
from tests.watcher_harness import Slice, differences

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)


def test_no_write_before_ready(monkeypatch):
    wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events())
    calls = Calls()
    assert answer(w, calls, "GET", "/ready", b"") == (503, {"ready": False})
    with wf.running(w):
        with pytest.raises(RuntimeError, match="before the rebuild ended"):
            w.cycle()
        w.rebuild()
        assert w.rows.batches == [] and w.files.batches == [] and w.store.objects == {}
        assert answer(w, calls, "GET", "/ready", b"") == (200, {"ready": True, "live_years": w.years()})
        w.cycle()
        w.drain()
    assert w.rows.batches and w.files.batches


def test_stop_mid_cycle_then_restart_equals_whole_season(monkeypatch, tmp_path, row_store):
    """The first watcher's cycle hands its writes over and the process stops while they
    are in flight (its files never land); a new process rebuilds from what was
    published, and its first cycle writes every difference."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    first = sl.watcher()
    gate, dead = threading.Event(), threading.Event()

    def holding(write):
        def held(batch):
            gate.wait()
            if dead.is_set():
                return Outcome(batch=batch, written=set(), failed=set(), done_ms=0)
            return write(batch)

        return held

    first.files_writer._write = holding(first.files.write)
    first.rows_writer._write = holding(first.rows.write)
    with sl.running(first):
        first.rebuild()
        gate.set()
        first.cycle()
        first.drain()
        gate.clear()
        sl.move(900)
        first.cycle()  # its files are held in flight when the process stops
    dead.set()
    # A new process: nothing of the first one's memory.
    state_objects.reset_for_tests()
    rs.reset_for_tests()
    sl.move(60)
    second = sl.watcher()
    with sl.running(second):
        second.rebuild()
        second.cycle()
        second.drain()
        mine_rows, mine_files = sl.published()
        theirs_rows, theirs_files = sl.tick_publish(second.answers, second.past)
    gate.set()
    first.close()
    assert [(k, mine_rows.get(k), theirs_rows.get(k)) for k in differences(mine_rows, theirs_rows)] == []
    assert differences(mine_files, theirs_files) == []
