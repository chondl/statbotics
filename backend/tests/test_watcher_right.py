"""The write right, held and used (the details, "Starting, deploys and restarts", the write
right): how long a right lasts is judged on the wall clock, it is renewed independently of
the cycle, and no write a second watcher could make wrongly is made without it.

The grant here is `lease.ts`'s rule in Python (`LeaseModel`): a right lasts the lease from
its last renewal on the grant's own wall clock; a renewal after it ran out is refused (409);
``/lease`` after it ran out gives a higher number.
"""

import json
from datetime import datetime, timezone

import pytest

from src import failures
from src.google import site_store
from src.google.publish import Manifest, content_hash
from src.watcher import files as files_mod
from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant, Keeper
from src.watcher.uploads import Uploads
from src.watcher.writers import Batch
from tests import watcher_fakes as wf

T0 = datetime(2026, 12, 23, 18, 0, tzinfo=timezone.utc)
LEASE_S = Settings().lease_s


class LeaseModel:
    """`watcher-starter/src/lease.ts`, on the wall clock ``wall_ms``."""

    def __init__(self, wall_ms, lease_s: float = LEASE_S) -> None:
        self.wall_ms = wall_ms
        self.lease_ms = int(lease_s * 1000)
        self.right = None  # (holder, until_ms, instance)
        self.highest = 0
        self.calls = []
        self.silent = False

    def post(self, path, body):
        if self.silent:
            import requests

            raise requests.Timeout("no answer")
        now = self.wall_ms()
        held = self.right if self.right is not None and self.right[1] > now else None
        if path == "/lease":
            if held is not None and held[2] != body["instance"]:
                self.calls.append(("lease", 409))
                return 409, {"detail": "another holds the write right", "holder": held[0]}
            holder = held[0] if held else self.highest + 1
            self.highest = holder
            self.right = (holder, now + self.lease_ms, body["instance"])
            self.calls.append(("lease", 200))
            return 200, {"holder": holder, "until_ms": now + self.lease_ms}
        if path == "/lease/renew":
            if held is None or held[0] != body["holder"] or held[2] != body["instance"]:
                self.calls.append(("renew", 409))
                return 409, {"detail": "holds no write right", "holder": None}
            self.right = (held[0], now + self.lease_ms, held[2])
            self.calls.append(("renew", 200))
            return 200, {"holder": held[0], "until_ms": now + self.lease_ms}
        raise AssertionError(path)


def test_right_is_judged_on_the_wall_clock_under_a_clock_plan(monkeypatch):
    """Under a clock plan the calendar clock reads March while the wall clock reads
    December: the right still runs out by the wall clock, and writes stop when less than
    half the lease is left. (Judged on the calendar clock, it never ran out.)"""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    plan = {"start_wall": "2027-01-01T00:00:00Z",
            "segments": [{"from": "2026-03-21T13:00:00Z", "to": "2026-03-21T23:00:00Z", "rate": 1}]}
    monkeypatch.setenv("CLOCK_PLAN", json.dumps(plan))
    model = LeaseModel(clock.ms)
    grant = Grant("i1", post=model.post)
    assert grant.take() and grant.held() and grant.writable()
    clock.move(LEASE_S / 2 + 1)
    assert grant.held() and not grant.writable()
    clock.move(LEASE_S / 2)
    assert not grant.held()
    assert grant.renew() is False and grant.right is None  # the grant agrees: it ran out


def test_keeper_renews_through_a_cycle_longer_than_the_lease(monkeypatch):
    """Renewed every WATCHER_RENEW_S from its own thread (stepped here), the right outlasts a
    cycle of twice the lease: one ``/lease``, writes allowed throughout."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    s = Settings(grant=GRANT_STARTER)
    grant = Grant("i1", post=model.post, lease_s=s.lease_s)
    keeper = Keeper(grant, s.renew_s)
    assert grant.take()
    for _ in range(int(2 * s.lease_s / s.renew_s)):
        clock.move(s.renew_s)
        keeper.step()
        assert grant.writable()
    assert [c for c in model.calls if c[0] == "lease"] == [("lease", 200)]


def test_settings_hold_renewal_inside_the_lease():
    with pytest.raises(Exception, match="WATCHER_RENEW_S"):
        Settings(lease_s=30, renew_s=11)
    assert Settings().renew_s * 3 <= Settings().lease_s


def test_cycles_keep_one_right(monkeypatch):
    """Six 30 s cycles with the keeper renewing between them: one holder number, every
    cycle's change written, the records read at the rebuild and when the right was given,
    never again."""
    clock = wf.Clock(monkeypatch, T0.replace(month=3, day=21).timestamp())
    model = LeaseModel(clock.ms)
    s = Settings(grant=GRANT_STARTER)
    grant = Grant("i1", post=model.post, lease_s=s.lease_s)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=s, grant=grant)
    with wf.running(w):
        w.rebuild()
        for n in range(1, 7):
            tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10 * n)
            batches = len(w.rows.batches)
            w.cycle()
            w.drain()
            assert len(w.rows.batches) > batches
            for _ in range(3):
                clock.move(10)
                w.keeper.step()
    assert grant.holder() == 1 and [c for c in model.calls if c[0] == "lease"] == [("lease", 200)]
    assert w.rows.loads == 2


def test_unanswered_grant_writes_nothing_and_goes_blind(monkeypatch, failures_seen):
    """A grant that does not answer proves no right: the watcher keeps cycling, writes
    nothing, asks again, and after WATCHER_BLIND_S records ``watcher-blind``
    (``starter/lease``); answered again, it takes the right and writes."""
    clock = wf.Clock(monkeypatch, T0.replace(month=3, day=21).timestamp())
    model = LeaseModel(clock.ms)
    model.silent = True
    s = Settings(grant=GRANT_STARTER, blind_s=145)
    grant = Grant("i1", post=model.post, lease_s=s.lease_s)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=s, grant=grant)
    with wf.running(w):
        w.rebuild()
        for _ in range(6):
            w.cycle()
            clock.move(30)
        w.drain()
        assert w.rows.batches == [] and w.files.batches == []
        model.silent = False
        w.cycle()
        w.drain()
    assert ("watcher", "fail", "watcher-blind", "starter/lease") in failures_seen
    assert w.rows.batches and grant.holder() == 1


def test_unanswered_purge_is_not_purged(monkeypatch):
    """A purge the grant does not answer is not accepted (None, never 200), and leaves the
    watcher running."""
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    model.silent = True
    assert Grant("i1", post=model.post).purge(["https://data.example/manifest.bin"]) is None


def test_lost_right_empties_the_queue(monkeypatch):
    """Batches waiting behind a slow write when the right is lost are never written."""
    import threading

    clock = wf.Clock(monkeypatch, T0.replace(month=3, day=21).timestamp())
    model = LeaseModel(clock.ms)
    s = Settings(grant=GRANT_STARTER)
    grant = Grant("i1", post=model.post, lease_s=s.lease_s)
    w, tba = wf.world(monkeypatch, wf.two_events(), s=s, grant=grant)
    w.files.gate = threading.Event()
    with wf.running(w):
        w.rebuild()
        w.cycle()  # the first batches: the first in flight, held at the gate
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.keeper.step()
        w.cycle()  # more queued behind it
        assert w.files_writer.pending_keys()
        model.right = (99, clock.ms() + 60_000, "i2")  # the grant gave the right to another
        clock.move(30)
        w.keeper.step()  # the renewal is refused: the right is gone
        w.cycle()
        w.files.gate.set()
        w.drain()
    assert len(w.files.batches) == 1


# --- the files writer asks the right; the index only over its own version ------------


def _files(monkeypatch):
    """A real files writer over the fakes, its manifest object in a fake store."""
    import src.constants as constants

    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    store = wf.FakeStore()
    f = files_mod.Files(store, Grant("i1", post=lambda p, b: (200, {})), None, Uploads(4, separate=False))
    f.header = dict(wf.TEST_HEADER)
    f.load([2026])
    return f, store


def _zjson(value):
    import zlib

    return zlib.compress(json.dumps(value).encode())


def _hand_over(f, items):
    out = f.rendered()
    out.files.update(items)
    return f.changed(out)


def test_no_right_no_write(monkeypatch):
    """A batch met without the right writes nothing at all (no versioned file, no index, no
    fixed-name file) and is kept to be handed over again."""
    f, store = _files(monkeypatch)
    f.may_write = lambda: False
    items = _hand_over(f, {"event/2026aaa": _zjson({"a": 1}), "home/live": _zjson({"b": 1})})
    puts = len(site_store.FAKE.puts)
    with failures.run("watcher", long=True):
        out = f.write(Batch("own", 1, items))
    assert site_store.FAKE.puts[puts:] == [] and store.objects == {}
    assert out.written == set() and set(f.unwritten) == set(items)


def test_older_holder_does_not_overwrite_the_index(monkeypatch, failures_seen):
    """Another watcher wrote the index after this one read it: this one's index write is
    refused (``watcher-lease-lost``, ``watcher/index``), and neither its manifest object nor
    any fixed-name file is written after it."""
    f, store = _files(monkeypatch)
    site_store.FAKE.put(site_store.INDEX_KEY, b"another watcher's index", site_store.INDEX_CACHE)
    items = _hand_over(f, {"event/2026aaa": _zjson({"a": 1}), "home/live": _zjson({"b": 1})})
    with failures.run("watcher", long=True):
        out = f.write(Batch("own", 1, items))
    assert site_store.FAKE.get(site_store.INDEX_KEY) == b"another watcher's index"
    assert site_store.FAKE.get(site_store.r2_key("home/live")) is None
    assert store.objects == {} and f.lost and out.written == set()
    assert ("watcher", "fail", "watcher-lease-lost", "watcher/index") in failures_seen


def test_own_index_is_written_over(monkeypatch):
    """The index this watcher wrote is its version for the next write."""
    f, store = _files(monkeypatch)
    with failures.run("watcher", long=True):
        f.write(Batch("own", 1, _hand_over(f, {"event/2026aaa": _zjson({"a": 1})})))
        out = f.write(Batch("own", 2, _hand_over(f, {"event/2026aaa": _zjson({"a": 2})})))
    assert out.written == {"event/2026aaa"} and not f.lost


def test_a_read_again_that_overlaps_an_index_write_loses_the_right(monkeypatch, failures_seen):
    """The mechanism of production's Sat 2026-12-26 17:50:47 PT `watcher-lease-lost` on
    `watcher/index` (Sentry STATBOTICS-SERVER-16): `Files.load` reads the index's ETag, then
    every fixed-name file (seconds in production), and only then sets it. An index write that
    lands in between is overwritten by the older ETag, and this watcher's next index write is
    refused as another writer's, with no other writer. (`Watcher._read_again` must therefore
    never run while a write is in flight: test_watcher_resync_drains.py.)"""
    f, store = _files(monkeypatch)
    with failures.run("watcher", long=True):
        f.write(Batch("own", 1, _hand_over(f, {"event/2026aaa": _zjson({"a": 1})})))
        read_before = site_store.index_etag()
        # A batch handed over before the read again lands its index write while `load` is
        # reading the fixed-name files: `load` then sets the ETag it read before that write.
        f.write(Batch("own", 2, _hand_over(f, {"event/2026aaa": _zjson({"a": 2})})))
        with monkeypatch.context() as m:
            m.setattr(site_store, "index_etag", lambda: read_before)
            f.load([2026])
        out = f.write(Batch("own", 3, _hand_over(f, {"event/2026aaa": _zjson({"a": 3})})))
    assert f.lost and out.written == set()
    assert ("watcher", "fail", "watcher-lease-lost", "watcher/index") in failures_seen


def test_failed_second_version_is_written_at_the_next_cycle(monkeypatch, failures_seen):
    """A published file's next version refused once is handed over again at the next cycle,
    though nothing it is built from changed again, and written; its ``write-failed`` then
    clears."""
    f, store = _files(monkeypatch)
    path = "event/2026aaa"
    v2 = _zjson({"a": 2})
    refused = {"left": 1}
    with failures.run("watcher", long=True):
        f.write(Batch("own", 1, _hand_over(f, {path: _zjson({"a": 1})})))
        first = f.manifest.blobs[path]

        def fail_once(key):
            if key.startswith("v2/event/2026aaa") and refused["left"]:
                refused["left"] -= 1
                raise site_store.MirrorWriteError("refused once")

        site_store.FAKE.before_put.append(fail_once)
        out = f.write(Batch("own", 2, _hand_over(f, {path: v2})))
        assert out.failed == {path} and f.manifest.blobs[path] == first
        again = _hand_over(f, {})  # the next cycle renders nothing: no input changed
        assert again == {path: v2}
        f.write(Batch("own", 3, again))
    assert f.manifest.hash_for(path) == content_hash(v2) and f.unwritten == {}
    assert ("watcher", "fail", "write-failed", path) in failures_seen
    assert ("watcher", "clear", "write-failed", path) in failures_seen


# --- the upload process asks the right before every put ------------------------------


def test_upload_process_starts_no_put_after_the_right_is_lost(monkeypatch, failures_seen):
    """The upload process asks before each put until when the right allows one. A right the
    grant refuses while a batch is under way (its renewal answered 409) stops every put not
    yet started; the put in flight finishes, and nothing after the puts (the index, the
    fixed-name files) is written. The files are kept to be handed over again, with no
    failure recorded."""
    import src.constants as constants

    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    clock = wf.Clock(monkeypatch, T0.timestamp())
    model = LeaseModel(clock.ms)
    grant = Grant("i1", post=model.post)
    assert grant.take()
    store = wf.FakeStore()
    # One put at a time, so "not yet started" is exact.
    f = files_mod.Files(store, grant, None, Uploads(1, separate=False))
    f.header = dict(wf.TEST_HEADER)
    f.load([2026])
    f.may_write = grant.writable
    f.write_until = grant.writable_until_ms
    grant.listeners.append(lambda: f.allow_until(grant.writable_until_ms()))
    items = _hand_over(f, {**{f"event/2026a{c}": _zjson({"a": c}) for c in "abc"}, "home/live": _zjson({"b": 1})})
    started = []

    def lose_the_right_at_the_first_put(key):
        if not started:
            started.append(key)
            model.right = (99, clock.ms() + 60_000, "i2")  # the grant gave the right to another
            grant.renew()  # refused: the right is gone, and the upload process is told

    site_store.FAKE.before_put.append(lose_the_right_at_the_first_put)
    with failures.run("watcher", long=True):
        out = f.write(Batch("own", 1, items))
    assert site_store.FAKE.puts == started  # the put in flight, and no other
    assert out.written == set() and set(f.unwritten) == set(items)
    assert store.objects == {} and site_store.FAKE.get(site_store.r2_key("home/live")) is None
    assert not [s for s in failures_seen if s[2] == "write-failed"]


def test_watcher_tells_the_upload_process_every_change_of_the_right(monkeypatch):
    """Until when the upload process may start a put follows the right: the right's end less
    half the lease once given and at each renewal, 0 when a renewal is refused, and 0 at once
    when a write meets another writer's version, whatever the grant says."""
    clock = wf.Clock(monkeypatch, T0.replace(month=3, day=21).timestamp())
    model = LeaseModel(clock.ms)
    s = Settings(grant=GRANT_STARTER)
    grant = Grant("i1", post=model.post, lease_s=s.lease_s)
    w, _ = wf.world(monkeypatch, wf.two_events(), s=s, grant=grant)
    half_ms = s.lease_s * 1000 / 2
    with wf.running(w):
        w.rebuild()
        w.cycle()
        assert w.files.allowed_until == clock.ms() + s.lease_s * 1000 - half_ms
        clock.move(10)
        w.keeper.step()
        assert w.files.allowed_until == clock.ms() + s.lease_s * 1000 - half_ms
        model.right = (99, clock.ms() + 60_000, "i2")
        w.keeper.step()  # refused
        assert w.files.allowed_until == 0
        model.right = None
        clock.move(60)
        w.cycle()  # given again
        assert w.files.allowed_until > 0
        w.rows.lost = True  # a row store write met a newer holder's
        w.rows.on_lost()
        assert w.files.allowed_until == 0
        w.drain()
