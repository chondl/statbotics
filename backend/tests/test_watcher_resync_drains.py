"""The records are read again only when no write is in flight (`Watcher._quiet_records`).

Seen in production on Sat 2026-12-26 (the writer switch's second ship, release 63dd22a8): the
switch queues a `resync` for the new watcher; its second cycle read the records again at its
start (17:50:36 PT) while the files writer was still writing the first cycle's 354 files. Its
index write landed between `Files.load`'s read of the index's ETag and the moment it set it,
so the older ETag replaced the newer one, and the next index write (17:50:47) was refused as
another writer's: `watcher-lease-lost` on `watcher/index` with no other writer (Sentry
STATBOTICS-SERVER-16; the mechanism in
test_watcher_right.py::test_a_read_again_that_overlaps_an_index_write_loses_the_right). The
same shape, a record read again while a write of it may land, is the past-season install's
re-read of a season's row records (`Rows.past_season`; the review of pull request 214, M1).

The tests need no clock and no real wait: a write is held at a gate, the step runs in a
thread, and the test releases the gate once the step has either read the records again (the
fault) or begun to wait for the writers (the fix); a step that raises ends the wait too, and
its exception is raised here.
"""

import threading
from datetime import datetime, timedelta, timezone

from src.watcher.config import GRANT_NONE, Settings
from src.watcher.watcher import Installing
from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc).timestamp()


class InFlight:
    """Counts a sink's writes in flight and notes how many were in flight at each read."""

    def track(self, sink):
        sink.in_flight = 0
        sink.in_flight_at_read = []
        write = sink.write

        def counted(batch):
            with sink.lock:
                sink.in_flight += 1
            try:
                return write(batch)
            finally:
                with sink.lock:
                    sink.in_flight -= 1

        sink.write = counted
        return sink


def run_until_read_or_wait(step, read_seen, writers, gates):
    """Run `step` in a thread; once it has read the records (`read_seen`), begun to wait for a
    writer, or ended, open `gates`; then join it and raise what it raised."""
    either = threading.Event()
    raised = []
    for writer in writers:
        original = writer.drain_within

        def drain_within(timeout_s, original=original):
            either.set()
            return original(timeout_s)

        writer.drain_within = drain_within
    read_seen.append(either)

    def target():
        try:
            step()
        except BaseException as e:  # raised here after the join
            raised.append(e)
        finally:
            either.set()

    t = threading.Thread(target=target)
    t.start()
    either.wait()
    for gate in gates:
        gate.set()
    t.join()
    if raised:
        raise raised[0]


def test_a_resync_reads_the_records_again_only_after_every_write_in_flight(monkeypatch):
    clock = wf.Clock(monkeypatch, T0)
    files = InFlight().track(wf.FakeFiles())
    w, tba = wf.world(monkeypatch, wf.two_events(), files=files)
    signals = []
    load = files.load

    def noted_load(*args):
        files.in_flight_at_read.append(files.in_flight + len(w.files_writer.pending_keys()))
        for s in signals:
            s.set()
        load(*args)

    files.load = noted_load
    with wf.running(w):
        w.rebuild()
        files.gate = threading.Event()
        w.cycle()  # the first cycle hands its files over; the write is held at the gate
        assert w.files_writer.pending_keys()
        w.resync()
        clock.move(30)
        run_until_read_or_wait(w.cycle, signals, [w.rows_writer, w.files_writer], [files.gate])
        w.drain()
    assert files.in_flight_at_read[-1] == 0, files.in_flight_at_read
    assert w.last_read_again_s >= 0.0


def test_a_past_season_s_rows_are_read_again_only_after_the_rows_writer_is_quiet(monkeypatch):
    """`Rows.past_season` reads the season's last-sent records again: done while the rows
    writer still writes that season, a record write landing between its forget and its read
    would leave the older ETag held (the review of pull request 214, M1)."""
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    rows = InFlight().track(w.rows)
    signals = []

    def past_season(year, store, whole):
        rows.in_flight_at_read.append(rows.in_flight + len(w.rows_writer.pending_keys()))
        for s in signals:
            s.set()
        return {}

    rows.past_season = past_season
    with wf.running(w):
        w.rebuild()
        rows.gate = threading.Event()
        w.cycle()  # the first cycle's rows are held at the gate
        assert w.rows_writer.pending_keys()
        w.installs.append(Installing(result={"year": 2025, "serial": 1, "rows": "whole"}))
        clock.move(30)
        run_until_read_or_wait(lambda: w._hand_over_past(2), signals, [w.rows_writer, w.files_writer], [rows.gate])
        w.drain()
    assert rows.in_flight_at_read == [0], rows.in_flight_at_read


def test_writers_busy_past_the_bound_defer_the_read_again_and_hand_nothing_over_on_old_records(monkeypatch):
    """The wait is bounded (`Settings.read_again_wait_s`; the review of pull request 214, M2):
    with the writers still busy at the bound, the resync stays asked, a past season's rows
    wait, and the records are not read; the wait is on the line; once the writers are quiet
    the next cycle reads them again."""
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_NONE, read_again_wait_s=0.0))
    loads = []
    load = w.files.load
    w.files.load = lambda *a: (loads.append(1), load(*a))[1]
    with wf.running(w):
        w.rebuild()
        w.files.gate = threading.Event()
        w.cycle()
        assert w.files_writer.pending_keys()
        read_before = len(loads)
        w.resync()
        w.installs.append(Installing(result={"year": 2025, "serial": 1, "rows": "whole"}))
        w.rows.past_season = lambda *a: {}
        clock.move(30)
        figures = w.cycle()
        assert len(loads) == read_before and w.resync_next  # not read; still asked
        assert w.installs[-1].rows is None  # the past season's rows wait
        assert "read_again_s" in figures and figures["behind_s"] >= 0
        w.files.gate.set()
        w.drain()
        clock.move(30)
        w.cycle()
        assert len(loads) == read_before + 1 and not w.resync_next


def test_the_real_files_writer_keeps_its_index_through_a_resync_while_its_index_write_is_in_flight(
    monkeypatch, tmp_path, row_store, failures_seen
):
    """The production sequence with the real `Files` and its writer thread (the review of pull
    request 214, L4 and its rehearsal assertion 1): the first cycle's index write is held in
    flight, a resync's cycle reads the records again, and afterwards the watcher holds the
    index's ETag as the bucket gives it, a third cycle's index write succeeds, and no lease is
    lost."""
    from src.google import site_store
    from tests.watcher_harness import Slice

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    release = threading.Event()
    held = threading.Event()

    def hold_index(key):
        if key == site_store.INDEX_KEY and not release.is_set():
            held.set()
            release.wait()

    signals = []
    load = w.files.load

    def noted_load(*args):
        for s in signals:
            s.set()
        load(*args)

    with sl.running(w):
        w.rebuild()
        site_store.FAKE.before_put.append(hold_index)
        w.files.load = noted_load
        w.cycle()  # its files and index handed over; the index write held in its thread
        assert w.files_writer.pending_keys()
        held.wait()  # the index write has reached the bucket and is held there
        # Production's interleaving: the index write lands between the read again's read of
        # the index's ETag and its setting of it (seconds of fixed-name reads in production).
        real_index_etag = site_store.index_etag

        def index_etag_then_the_write_lands():
            got = real_index_etag()
            release.set()
            w.files_writer.drain_within(None)
            return got

        monkeypatch.setattr(site_store, "index_etag", index_etag_then_the_write_lands)
        w.resync()
        sl.move(30)
        run_until_read_or_wait(w.cycle, signals, [w.rows_writer, w.files_writer], [release])
        w.drain()
        assert held.is_set()  # the index write was in flight when the resync's cycle began
        sl.move(300)
        w.cycle()
        w.drain()
        assert not w.lost()
        assert w.files.index_etag == site_store.FAKE.etag(site_store.INDEX_KEY)
    assert not [f for f in failures_seen if f[2] == "watcher-lease-lost"]


def test_a_resync_over_equal_data_writes_the_index_under_the_right(monkeypatch, tmp_path, row_store):
    """A resync's cycle writes the index and the watcher's manifest object even when nothing
    differs, so the watcher proves its right by a conditional write at once: the writer switch
    settles only on that write (`writer_switch.py` `_settle_evidence`). The switch rehearsal's
    run 3 (Sat 2026-12-26) waited for the day's first score; an offseason switch would wait
    out its bound and put the tick back."""
    from src.google import site_store
    from src.watcher import files as files_mod
    from tests.watcher_harness import Slice

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start - timedelta(hours=10))  # before the day's play: nothing changes
    w = sl.watcher()
    index_puts = []
    with sl.running(w):
        w.rebuild()
        site_store.FAKE.before_put.append(lambda key: key == site_store.INDEX_KEY and index_puts.append(key))
        for _ in range(2):
            w.cycle()
            w.drain()
            sl.move(30)
        settled = len(index_puts)
        manifest = w.store.read(files_mod.manifest_key())
        w.cycle()  # equal data: nothing written
        w.drain()
        assert len(index_puts) == settled
        sl.move(30)
        w.resync()
        w.cycle()
        w.drain()
        assert len(index_puts) == settled + 1
        assert w.store.read(files_mod.manifest_key()) != manifest
        assert not w.lost()


def test_a_resync_before_the_first_hand_over_writes_the_index_with_its_header(monkeypatch, tmp_path, row_store):
    """The second review of pull request 214, H-A (its probe): a new process handed a resync
    before its first cycle's hand-over wrote the forced index with the default header, every past
    season's year epoch dropped and no trailing season."""
    import json

    from src.watcher import files as files_mod
    from src.watcher import seed_copy, store
    from tests.watcher_harness import Slice

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start - timedelta(hours=10))
    got = store.read(seed_copy.INDEX_HEADER_KEY)
    header = json.loads(got.body)
    header["hist_epochs"] = {"2025": 99}
    store.write(seed_copy.INDEX_HEADER_KEY, json.dumps(header, sort_keys=True).encode(), got.etag)
    a = sl.watcher()
    with sl.running(a):
        a.rebuild()
        for _ in range(2):
            a.cycle()
            a.drain()
            sl.move(30)
        before = json.loads(a.store.read(files_mod.manifest_key()).body)
    b = sl.watcher()  # a successor process, handed a resync before its first cycle
    with sl.running(b):
        b.rebuild()
        b.resync()
        b.cycle()
        b.drain()
        after = json.loads(b.store.read(files_mod.manifest_key()).body)
    assert before["hist_epochs"] == {"2025": 99}
    assert (after["hist_epochs"], after["trailing_year"]) == (before["hist_epochs"], before["trailing_year"])
    assert after["cycle"] != before["cycle"]  # the forced write happened


def test_an_index_cannot_be_handed_over_before_its_header_is_set():
    """H-A at its cause: `Files.index_batch` refuses while the header is unset, so no order of
    calls can publish an index with a default header."""
    import pytest

    from src.watcher import files as files_mod

    f = files_mod.Files.__new__(files_mod.Files)
    f.header = None
    with pytest.raises(files_mod.HeaderUnset):
        f.index_batch({})


def test_a_read_again_forgets_the_frozen_files_etags(monkeypatch):
    """The review of pull request 214, L1: the frozen files' ETags, read once a process, are
    read again with the records, so a freeze after another holder froze writes over that
    holder's version, not a stale one."""
    wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w._frozen_etags["watcher/2026/frozen.json.zst"] = '"stale"'
        assert w._read_again()
    assert w._frozen_etags == {}
