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
