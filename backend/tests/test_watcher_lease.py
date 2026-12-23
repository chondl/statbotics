"""One writer at a time (the details, "Starting, deploys and restarts", the write right):
nothing is written without a held right, and a conditional write that meets another
writer's version is ``watcher-lease-lost``, never read again and applied again."""

from datetime import datetime, timedelta, timezone

from src.google import site_store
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
            return 200, {"holder": self.holder, "until_ms": self.clock.ms() + 60_000}
        if path == "/lease/renew":
            if not self.give:
                return 409, {"detail": "not the holder"}
            return 200, {"until_ms": self.clock.ms() + 60_000}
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
        clock.move(10)
        w.keeper.step()  # the renewal, from the keeper's thread
        w.cycle()
        w.drain()
    assert len(w.rows.batches) == written and not grant.held()


def test_own_records_conflict_is_lease_lost(monkeypatch, failures_seen):
    """A part of the watcher's record of seen and written changes, or its freeze, met by
    another writer's version: ``watcher-lease-lost`` (another watcher holds the right),
    and this watcher writes nothing more; a watcher not holding the right freezes nothing
    (the call answers 409, and the grant asks the holder)."""
    from src.watcher.server import Calls, answer

    clock = wf.Clock(monkeypatch, T0.timestamp())
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert w.freeze() is not None
        key = next(k for k in w.store.objects if k.endswith("frozen.json.zst"))
        w.store.objects[key] = (b"another watcher's freeze", "elsewhere")
        assert w.freeze() is None and w.lost()
        # The call is answered 409: the grant asks the watcher that holds the right.
        from concurrent.futures import Future

        class AtOnce(Calls):
            """The cycle's thread taking the call at once."""

            def put(self, work):
                done: Future = Future()
                done.set_result(work())
                return done

        assert answer(w, AtOnce(), "POST", "/freeze", b"")[0] == 409
    assert ("watcher", "fail", "watcher-lease-lost", "watcher/frozen") in failures_seen

    w2, tba2 = wf.world(monkeypatch, wf.two_events())
    original = w2.store.write

    def taken(key, body, if_match):
        if "/seen/" in key:
            raise wf.FakeStore.StoreConflict(key)
        return original(key, body, if_match)

    w2.store.write = taken
    with wf.running(w2):
        w2.rebuild()
        tba2.answers["event/2026bbb/matches"][0] = wf.match("2026bbb", 1, wf.B_TEAMS, 30)
        w2.cycle()  # a change seen: its part is written, and found taken
        w2.drain()
        assert w2.lost()
        batches = len(w2.rows.batches)
        tba2.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w2.cycle()
        w2.drain()
    assert ("watcher", "fail", "watcher-lease-lost", "watcher/seen") in failures_seen
    assert len(w2.rows.batches) == batches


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
        index = site_store.FAKE.get(site_store.INDEX_KEY)
        puts = len(site_store.FAKE.puts)
        sl.move(900)
        w.cycle()
        w.drain()
    # The two writers run at once: whichever met the other writer's version first stopped
    # both.
    lost = {f[3] for f in failures_seen if f[1:3] == ("fail", "watcher-lease-lost")}
    assert lost and lost <= {"row_store/main", "watcher/manifest"}
    assert w.rows.upserted == upserted
    assert site_store.FAKE.get(site_store.INDEX_KEY) == index and site_store.FAKE.puts[puts:] == []
