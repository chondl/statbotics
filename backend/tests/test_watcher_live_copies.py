"""The live copies follow the clock, whether or not a cycle writes the index (the
watcher-in-production design, "Live copies follow the clock"; its details, "Live copies
every cycle").

What this shows that no faster test can: the watcher's sync, over the real copy record
and the real live set (`site_store.desired_live_copies` over the events file the index
names), gives an event entering its window its live copy at the next cycle, and the
copies it makes are purged at the watcher's data address, on the slice.
"""

from datetime import datetime, timedelta, timezone

from src.google import site_store
from src.site.freshness import event_window
from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from src.watcher.writers import Batch
from tests.watcher_harness import SEASON, Slice

DATA = "https://data-statbotics.popcornpenguins.com"


def _live(path):
    return site_store._backend().get(site_store.live_key(path))


def test_live_copy_follows_the_clock(monkeypatch, tmp_path, row_store):
    """The calendar a day before the slice's events: the first cycle writes the index and
    no event has a live copy. The calendar then reaches the first event's window with
    nothing new at TBA and no file to write (the render hands nothing over, so no index
    is written): the next cycle gives that event its live copy without a score, and asks
    the grant to purge exactly the live copies it changed."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    recorded = start + timedelta(hours=3)
    events = [e for e in sl.rec.json(f"events/{SEASON}") if isinstance(e, dict)]
    windows = {e["key"]: event_window(e["start_date"], e["end_date"]) for e in events}
    opens = min(w[0] for w in windows.values() if w is not None)
    before = datetime.fromtimestamp(opens / 1000 - 3600, tz=timezone.utc)
    sl.at(before)
    sl.shift_by = before - recorded  # TBA answers as at the recorded moment throughout

    purges = []

    def post(path, body):
        if path == "/purge":
            purges.append(body["urls"])
            return 200, {}
        if path in ("/lease", "/lease/renew"):
            return 200, {"holder": 1, "until_ms": int(sl.now.timestamp() * 1000) + 60_000}
        raise AssertionError(path)

    w = sl.watcher(Settings(grant=GRANT_STARTER), grant=Grant("i1", post=post), data_url=DATA)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert site_store.read_index() is not None
        assert [k for k in windows if _live(f"event/{k}") is not None] == []

        # An hour into the first window, TBA unchanged and nothing for the files writer.
        after = datetime.fromtimestamp(opens / 1000 + 3600, tz=timezone.utc)
        sl.shift_by += after - sl.now
        sl.at(after)
        index_before = site_store.index_etag()
        purges.clear()
        monkeypatch.setattr(w.files, "render", lambda year, prev, inputs: {})
        w.cycle()
        w.drain()
        assert site_store.index_etag() == index_before  # no index was written

    now_ms = int(after.timestamp() * 1000)
    entered = sorted(k for k, win in windows.items() if win is not None and win[0] <= now_ms < win[1])
    assert entered
    named = w.files.published()
    for key in entered:
        assert _live(f"event/{key}") == site_store.mirror_get(named[f"event/{key}"])
    # The purge names each live copy the sync made, at the watcher's data address.
    assert purges == [[f"{DATA}/{site_store.live_key(f'event/{k}')}" for k in entered]]


def _inside_a_window(monkeypatch, tmp_path, row_store):
    """A watcher whose first cycle ran an hour into the slice's first event window (its live
    copies made), and an event key in the live set."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    recorded = start + timedelta(hours=3)
    events = [e for e in sl.rec.json(f"events/{SEASON}") if isinstance(e, dict)]
    windows = {e["key"]: event_window(e["start_date"], e["end_date"]) for e in events}
    opens = min(w[0] for w in windows.values() if w is not None)
    inside = datetime.fromtimestamp(opens / 1000 + 3600, tz=timezone.utc)
    sl.at(inside)
    sl.shift_by = inside - recorded

    def post(path, body):
        if path == "/purge":
            return 200, {}
        if path in ("/lease", "/lease/renew"):
            return 200, {"holder": 1, "until_ms": int(sl.now.timestamp() * 1000) + 60_000}
        raise AssertionError(path)

    w = sl.watcher(Settings(grant=GRANT_STARTER), grant=Grant("i1", post=post), data_url=DATA)
    now_ms = int(inside.timestamp() * 1000)
    key = sorted(k for k, win in windows.items() if win is not None and win[0] <= now_ms < win[1])[0]
    return sl, w, now_ms, f"event/{key}"


def test_sync_in_the_index_gap_copies_nothing_older(monkeypatch, tmp_path, row_store):
    """A cycle's sync (the cycle's thread) that runs while the files writer has written the
    index and its live copies but not yet kept the manifest object puts no older version back:
    the live copy stays the version the new index names. (Without it, the sync read the copy
    record the index's sync had just written and the manifest before the index, copied the
    older version over and won its conditional record write.)"""
    sl, w, now_ms, path = _inside_a_window(monkeypatch, tmp_path, row_store)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        old = _live(path)
        assert old is not None and old == site_store.mirror_get(w.files.published()[path])
        keep = w.files._keep_manifest

        def keep_after_a_sync(manifest):
            w.files.sync_live(now_ms)  # the cycle's thread, in the gap
            return keep(manifest)

        monkeypatch.setattr(w.files, "_keep_manifest", keep_after_a_sync)
        newer = old + b" newer"
        w.files.write(Batch(step="season", cycle=99, items={path: newer}))
        assert site_store.mirror_get(w.files.published()[path]) == newer
        assert _live(path) == newer
        monkeypatch.setattr(w.files, "_keep_manifest", keep)
        # A cycle's sync reads the live seasons' events lists once (and the copy record once).
        real_events, real_record, reads = site_store._live_events, site_store._read_record, []
        monkeypatch.setattr(site_store, "_live_events", lambda *a: reads.append("events") or real_events(*a))
        monkeypatch.setattr(site_store, "_read_record", lambda *a: reads.append("record") or real_record(*a))
        w.files.sync_live(now_ms)
        assert reads == ["record", "events"]
        assert _live(path) == newer


def test_sync_follows_the_index_written_when_its_live_copies_failed(monkeypatch, tmp_path, row_store):
    """An index written whose live copies then failed (the manifest object not kept, the batch
    handed over again): the next cycle's sync brings the live copies to that index, the one
    pages read, never back to the version before it."""
    sl, w, now_ms, path = _inside_a_window(monkeypatch, tmp_path, row_store)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        old = _live(path)
        real = site_store.sync_live_copies
        calls = []

        def fail_once(manifest, **kw):
            calls.append(1)
            if len(calls) == 1:
                raise site_store.LiveCopiesBehind("live copies failed: planted", site_store._wall_ms())
            return real(manifest, **kw)

        monkeypatch.setattr(site_store, "sync_live_copies", fail_once)
        newer = old + b" newer"
        out = w.files.write(Batch(step="season", cycle=99, items={path: newer}))
        assert path in out.failed and _live(path) == old
        w.files.sync_live(now_ms)
        indexed = site_store.read_index()
        assert indexed is not None
        assert _live(path) == newer
