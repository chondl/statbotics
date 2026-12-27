"""The records are read again only when no write is in flight (`Watcher._read_again`).

Seen in production on Sat 2026-12-26 (the writer switch's second ship, release 63dd22a8): the
switch queues a `resync` for the new watcher; its second cycle read the records again at its
start (17:50:36 PT) while the files writer was still writing the first cycle's 354 files. Its
index write landed between `Files.load`'s read of the index's ETag and the moment it set it,
so the older ETag replaced the newer one, and the next index write (17:50:47) was refused as
another writer's: `watcher-lease-lost` on `watcher/index` with no other writer (Sentry
STATBOTICS-SERVER-16; the mechanism in
test_watcher_right.py::test_a_read_again_that_overlaps_an_index_write_loses_the_right).

The test needs no clock: the write is held at a gate, the cycle runs in a thread, and the
test releases the gate once the cycle has either read the records again (the fault) or begun
to wait for the writers (the fix).
"""

import threading
from datetime import datetime, timezone

from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc).timestamp()


class TrackedFiles(wf.FakeFiles):
    """The fake files writer, counting the writes in flight and noting how many were in
    flight at each read of the records."""

    def __init__(self) -> None:
        super().__init__()
        self.in_flight = 0
        self.in_flight_at_load = []
        self.loaded = threading.Event()

    def write(self, batch):
        with self.lock:
            self.in_flight += 1
        try:
            return super().write(batch)
        finally:
            with self.lock:
                self.in_flight -= 1

    def load(self, *args):
        with self.lock:
            self.in_flight_at_load.append(self.in_flight)
        self.loaded.set()
        super().load(*args)


def test_a_resync_reads_the_records_again_only_after_every_write_in_flight(monkeypatch):
    clock = wf.Clock(monkeypatch, T0)
    files = TrackedFiles()
    w, tba = wf.world(monkeypatch, wf.two_events(), files=files)
    waiting = threading.Event()
    for writer in (w.rows_writer, w.files_writer):
        original = writer.drain

        def drain(original=original):
            waiting.set()
            return original()

        writer.drain = drain
    with wf.running(w):
        w.rebuild()
        files.gate = threading.Event()
        w.cycle()  # the first cycle hands its files over; the write is held at the gate
        assert files.in_flight == 1
        files.loaded.clear()
        w.resync()
        clock.move(30)
        second = threading.Thread(target=w.cycle)
        second.start()
        # Either the cycle reads the records again at once (a write still in flight), or it
        # first waits for the writers: both end the wait, so the test never hangs.
        while not (files.loaded.wait(0.01) or waiting.is_set()):
            pass
        files.gate.set()
        second.join()
        w.drain()
    assert files.in_flight_at_load[-1] == 0, files.in_flight_at_load
