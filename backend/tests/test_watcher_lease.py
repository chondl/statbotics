"""One writer at a time (the details, "Starting, deploys and restarts", the write right):
nothing is written without a held right, and a conditional write that meets another
writer's version is ``watcher-lease-lost``, never read again and applied again."""

from datetime import datetime, timedelta, timezone

from src.row_store import record
from src.watcher import files as files_mod
from src.watcher import store
from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from tests import watcher_fakes as wf
from tests.watcher_harness import SEASON, Slice

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)


class GrantFake:
    """The grant's answers to the container: the right given only while ``give`` is set,
    with numbers that only grow."""

    def __init__(self, clock: wf.Clock) -> None:
        self.clock = clock
        self.give = False
        self.holder = 0
        self.calls = []

    def post(self, path, body):
        self.calls.append(path)
        if path == "/lease":
            if not self.give:
                return 409, {"detail": "held by instance i0"}
            self.holder += 1
            return 200, {"holder": self.holder, "until_ms": self.clock.ms() + 30_000}
        if path == "/lease/renew":
            if not self.give:
                return 409, {"detail": "not the holder"}
            return 200, {"until_ms": self.clock.ms() + 30_000}
        raise AssertionError(path)


def test_no_write_without_right(monkeypatch):
    """A new instance rebuilds and cycles without writing while another holds the right
    (the handover's first step); given the right, it reads the records again and writes
    every difference; a right that lapses (not renewed) stops its writes again."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    fake = GrantFake(clock)
    grant = Grant("i1", post=fake.post)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=Settings(grant=GRANT_STARTER, renew_s=10), grant=grant)
    with wf.running(w):
        w.rebuild()
        loads = w.rows.loads
        for _ in range(2):
            w.cycle()
            clock.move(30)
        w.drain()
        assert w.rows.batches == [] and w.files.batches == []
        assert w.ready
        fake.give = True  # the old instance has stopped and released: the grant gives it
        w.cycle()
        w.drain()
        assert w.rows.loads == loads + 1 and w.files.loads >= 2  # read again before writing
        assert w.rows.batches and w.files.batches and grant.holder() == 1
        fake.give = False  # the grant moved the right on: renewals are refused
        written = len(w.rows.batches)
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()
        w.drain()
    assert len(w.rows.batches) == written and not grant.held(clock.ms())


def test_publish_carries_the_holder(row_store, monkeypatch):
    """A publish opened by a watcher holding the grant's right carries its number, which
    the row store's holder check compares; the plain process's carries none."""
    import json

    from src.row_store.send import publish_meta
    from src.watcher.grant import Alone
    from src.watcher.rows import HolderClient

    bodies = []
    handle = row_store.handle

    def seen(method, path, headers, body):
        if path.endswith("/publish"):
            bodies.append(json.loads(body))
        return handle(method, path, headers, body)

    monkeypatch.setattr(row_store, "handle", seen)
    from src import settings

    url = settings.LOCAL_DEFAULTS["ROW_STORE_URL"]
    HolderClient(url, "row-store-token-for-tests", lambda: 7).begin("watcher", publish_meta())
    HolderClient(url, "row-store-token-for-tests", Alone().holder).begin("watcher", publish_meta())
    assert [b.get("holder") for b in bodies] == [7, None] and "holder" not in bodies[1]


def test_records_conflict_is_lease_lost(monkeypatch, tmp_path, row_store, failures_seen):
    """Another writer's copy of a row store record, or of the private manifest, found at
    the watcher's next write: ``watcher-lease-lost``, and the watcher writes nothing more."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        key = record.record_key("main", "matches", SEASON)
        got = store.read(key)
        store.write(key, got.body + b" ", got.etag)  # another watcher wrote it
        got = store.read(files_mod.manifest_key(SEASON))
        store.write(files_mod.manifest_key(SEASON), got.body + b" ", got.etag)
        sl.move(900)
        w.cycle()
        w.drain()
        assert w.lost()
        upserted = w.rows.upserted
        sl.move(900)
        w.cycle()
        w.drain()
    lost = {f[3] for f in failures_seen if f[1:3] == ("fail", "watcher-lease-lost")}
    assert lost == {"row_store/main", "watcher/manifest"}
    assert w.rows.upserted == upserted
