"""What a cycle hands its writers, in what order, and how the writers write (the
design, "What is written, in what order"; the details, "Writing", "Coalescing",
"Failures", "The purge").

The cycle's own rules are tested in the small world of `tests/watcher_fakes.py`; what
the real sinks write (only changed rows and files, a failed write written again, the
purge list) is tested on the slice (`tests/watcher_harness.py`), since only the real
row store protocol, renderers and index show it.
"""

import os
import threading
from datetime import datetime, timedelta, timezone

from src import failures
from src.google import site_store
from src.watcher.config import GRANT_STARTER, Settings
from src.watcher.grant import Grant
from src.watcher.writers import Batch, Outcome, Writer
from tests import watcher_fakes as wf
from tests.watcher_harness import Slice

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc).timestamp()


def scored(answers, event, n, teams, score, posted=None):
    answers[f"event/{event}/matches"][n - 1] = wf.match(event, n, teams, score, posted)


def submissions(w):
    """Every batch handed to a writer, in the order handed over: (writer, step, keys)."""
    log = []
    for writer in (w.rows_writer, w.files_writer):
        original = writer.submit

        def submit(batch, writer=writer, original=original):
            log.append((writer.name, batch.step, set(batch.items)))
            original(batch)

        writer.submit = submit
    return log


def test_cycle_does_not_wait_for_uploads(monkeypatch):
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    w.files.gate = threading.Event()
    with wf.running(w):
        w.rebuild()
        w.cycle()  # returns with every file write still held
        assert w.files.batches == [] and w.files_writer.pending_keys()
        scored(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        figures = w.cycle()  # and the next cycle does not wait either
        assert w.files.batches == []
        assert figures["upload_queue"] == len(w.files_writer.pending_keys()) > 0  # on its line
        w.files.gate.set()
        w.drain()
    assert len(w.files.batches) >= 2 and not w.files_writer.pending_keys()


def test_own_changes_first(monkeypatch):
    """A score's own rows, then the playing rows (none here: no other team has played) and
    the start-only rows, then its own files, then the season-wide files
    (`tests/test_watcher_handover.py` holds the order); each writer writes them in that
    order."""
    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        log = submissions(w)
        scored(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()
        w.drain()
    assert [(name, step) for name, step, _ in log] == [
        ("rows", "own"), ("rows", "season"), ("rows", "season"), ("files", "own"), ("files", "season")
    ]
    own_rows, playing_rows, start_only_rows, own_files, season_files = (keys for _, _, keys in log)
    assert (2026, "matches", "2026aaa_qm1") in own_rows
    assert {(2026, "team_years", f"{t}_2026") for t in wf.A_TEAMS} <= own_rows
    assert playing_rows == set()
    assert {(2026, "team_years", f"{t}_2026") for t in wf.B_TEAMS} <= start_only_rows
    assert {"event/2026aaa", "team_years/2026"} <= own_files and "event/2026bbb" not in own_files
    assert {f"team/{t}" for t in wf.B_TEAMS} <= season_files
    assert [b.step for b in w.rows.batches[-2:]] == ["own", "season"]


def test_record_parts_one_per_cycle(monkeypatch):
    """Each cycle writes its own lines of the record of seen and written changes as a new
    part, never rewriting an earlier one, so a cycle's writes do not grow with the day;
    the parts joined in order are the whole record."""
    from src.watcher import journal

    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    writes = []
    original = w.store.write

    def write(key, body, if_match):
        writes.append((key, body, if_match))
        return original(key, body, if_match)

    w.store.write = write
    with wf.running(w):
        w.rebuild()
        for n in range(1, 5):
            tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10 * n)
            clock.move(30)
            w.cycle()
            w.drain()
    seen = [(k, b, m) for k, b, m in writes if k.startswith(journal.prefix(2026, journal.SEEN))]
    assert len(seen) == 4 and len({k for k, _, _ in seen}) == 4 and all(m is None for _, _, m in seen)
    assert all(b.count(b"\n") <= 4 for _, b, _ in seen)  # a cycle's own lines only
    parts = journal.read(_Listing(w.store), 2026, journal.SEEN)
    assert b"".join(parts) == b"".join(b for _, b, _ in seen)


def test_writes_drained_at_the_stop_are_recorded(monkeypatch):
    """A score seen in the last cycle before a stop, its writes waited for by the stop's
    drain, has its row and file in the record of written changes: the rehearsal's rule 1
    reads only that record, and a write the record lacks reads as never written. (The
    contained whole-day run found the changes seen just before each stop missing.)"""
    from src.watcher import journal

    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10)
        clock.move(30)
        w.cycle()  # hands the score's writes over; they finish after the cycle's flush
        w.stop()
        w.drain()
    written = b"".join(journal.read(_Listing(w.store), 2026, journal.WRITTEN))
    assert b'"row": "matches/2026aaa_qm1"' in written and b'"path": "event/2026aaa"' in written


def test_a_drain_at_the_moment_of_a_cycle_writes_a_part_of_its_own(monkeypatch):
    """A cycle that writes a part of the record of written changes, then a drain at the same
    moment that has lines of its own (the stop after a cycle, a test's drain), write two
    parts: a part's name is the flush's, never the cycle's alone, so the second is no
    conflict with the first (which would read as another writer and end the run)."""
    from concurrent.futures import wait

    from src.watcher import journal

    clock = wf.Clock(monkeypatch, T0)
    w, tba = wf.world(monkeypatch, wf.two_events())
    with wf.running(w):
        w.rebuild()
        w.drain()
        tba.answers["event/2026aaa/matches"][0] = wf.match("2026aaa", 1, wf.A_TEAMS, 10)
        clock.move(30)
        w.cycle()
        # The first score's writes finish before the next cycle, which takes them and
        # writes their lines; that cycle's own writes are taken by the drain after it.
        wait(list(w.rows_writer._futures) + list(w.files_writer._futures))
        tba.answers["event/2026aaa/matches"][1] = wf.match("2026aaa", 2, wf.A_TEAMS, 20)
        clock.move(30)
        w.cycle()
        w.drain()
        assert not w.lost()
    written = b"".join(journal.read(_Listing(w.store), 2026, journal.WRITTEN))
    assert b'"row": "matches/2026aaa_qm1"' in written and b'"row": "matches/2026aaa_qm2"' in written


class _Listing:
    """The fake store's objects with the bucket surface `journal.read` reads."""

    def __init__(self, store):
        self.store = store

    def list(self, prefix):
        return [(k, None) for k in sorted(self.store.objects) if k.startswith(prefix)]

    def get(self, key):
        return self.store.objects[key][0]


def test_newer_value_replaces_pending():
    """A newer batch takes the same key out of every batch still waiting; the one in flight
    finishes first. So a writer never writes an older value after a newer one. A newer own
    batch goes ahead of the season-wide batch waiting."""
    gate, started = threading.Event(), threading.Event()
    written = []

    def write(batch):
        started.set()
        gate.wait()
        written.append(dict(batch.items))
        return Outcome(batch=batch, written=set(batch.items), failed=set(), done_ms=0)

    with failures.run("watcher", long=True) as run:
        writer = Writer("rows", write, lambda: run)
        writer.submit(Batch("own", 1, {"a": 1}))  # in flight, held at the gate
        started.wait()
        writer.submit(Batch("season", 1, {"a": 2, "b": 1}))
        writer.submit(Batch("own", 2, {"a": 3}))
        gate.set()
        done = writer.drain()
        writer.close()
    assert written == [{"a": 1}, {"a": 3}, {"b": 1}]
    assert [o.batch.cycle for o in done] == [1, 2, 1]


def test_newer_value_keeps_place():
    """The rows writer (in-place coalescing): a newer value replaces a waiting one at the
    waiting one's place, with the earlier appearance kept, so a row waiting is written within
    one drain of what waited with it, however often newer values come; a value already in
    flight finishes and the newer one follows; an own batch still takes its rows from the
    season-wide batches behind it. The files writer keeps the rule above (an index follows
    its files)."""
    gate, started = threading.Event(), threading.Event()
    written = []

    def write(batch):
        started.set()
        gate.wait()
        written.append((batch.step, dict(batch.items), dict(batch.appeared_ms)))
        return Outcome(batch=batch, written=set(batch.items), failed=set(), done_ms=0)

    with failures.run("watcher", long=True) as run:
        writer = Writer("rows", write, lambda: run, in_place=True)
        writer.submit(Batch("season", 1, {"a": 1, "x": 1}))  # in flight, held at the gate
        started.wait()
        writer.submit(Batch("season", 1, {"b": 1, "c": 1}, {"b": 100}))
        writer.submit(Batch("season", 1, {"d": 1}))
        writer.submit(Batch("season", 2, {"a": 2, "b": 2, "d": 2, "e": 2}, {"b": 200}))
        writer.submit(Batch("own", 3, {"c": 3}))
        gate.set()
        writer.drain()
        writer.close()
    assert written == [
        ("season", {"a": 1, "x": 1}, {}),
        ("own", {"c": 3}, {}),
        ("season", {"b": 2}, {"b": 100}),
        ("season", {"d": 2}, {}),
        ("season", {"a": 2, "e": 2}, {}),
    ]


def test_own_rows_ahead_of_waiting_batches(monkeypatch, row_store):
    """A score's own rows handed over while a season-wide publish is under way go ahead of
    its batches still waiting: the season-wide publish commits what it sent at the next batch
    boundary, the own rows' publish is sent and committed, then the rest of the season-wide
    rows in a publish of their own. Every row is in the row store and the record at the end."""
    from src import settings
    from src.row_store import client as rc
    from src.row_store import record
    from src.row_store.rows import Row
    from src.watcher.rows import HolderClient, Rows
    from tests.conftest import ROW_STORE_TEST_TOKEN

    monkeypatch.setenv("ROW_STORE_RECORDS", "r2")  # the watcher's records, in the private bucket
    tables = row_store.schema["tables"]["matches"]["stored"] + row_store.schema["extra"].get("matches", [])

    def row(k):
        return Row(k=k, ord=k, cols={**{c: None for c, _ in tables}, "year": 2026}, h=f"h-{k}", body="{}")

    client = HolderClient(settings.LOCAL_DEFAULTS["ROW_STORE_URL"], ROW_STORE_TEST_TOKEN, lambda: None)
    rows = Rows(client, batch_rows=2, pause_s=0.05)
    rows.written[(2026, "matches")] = record.Held({}, {})
    rows.planned[(2026, "matches")] = record.Held({}, {})
    season = {(2026, "matches", f"s{i}"): (row(f"s{i}"), None) for i in range(6)}
    own = {(2026, "matches", "o1"): (row("o1"), None)}
    with failures.run("watcher", long=True) as run:
        writer = Writer("rows", rows.write, lambda: run)
        rows.own_waiting = writer.own_waiting

        handed = []

        def pause(seconds):  # the pause after the season-wide publish's first batch
            if not handed:
                handed.append(seconds)
                writer.submit(Batch("own", 2, dict(own)))

        monkeypatch.setattr(rc, "_sleep", pause)
        writer.submit(Batch("season", 1, dict(season)))
        done = writer.drain()
        writer.close()
    assert [(o.batch.step, sorted(k for _, _, k in o.written)) for o in done] == [
        ("season", ["s0", "s1"]), ("own", ["o1"]), ("season", ["s2", "s3", "s4", "s5"])
    ]
    assert done[0].rest and not done[0].failed
    held = row_store.stores["main"]
    assert held.in_force == 3 and set(held.rows["matches"]) == {f"s{i}" for i in range(6)} | {"o1"}
    assert set(rows.written[(2026, "matches")].rows) == set(held.rows["matches"])


def test_watcher_runs_its_uploads_in_a_process_of_their_own(monkeypatch, row_store):
    """The watcher's entry builds its files writer on the upload process, its puts at a time
    and its row batches from the settings; the process is started and stopped with the
    watcher; and the slowest put since the last cycle line is on the next one."""
    from src.watcher import uploads
    from src.watcher.__main__ import build
    from src.watcher.config import GRANT_NONE

    s = Settings(grant=GRANT_NONE, upload_workers=64, row_batch_rows=1000, row_pause_s=0.01)
    w = build(s, wf.FakeStore(), "i1")
    assert (w.files.uploads.separate, w.files.uploads.workers) == (True, 64)
    assert (w.rows.batch_rows, w.rows.pause_s) == (1000, 0.01)

    fake, _ = wf.world(monkeypatch, wf.two_events())
    fake.start()
    fake.keeper.stop()
    fake.close()
    assert fake.files.started and fake.files.closed

    ticks = iter([0.0, 0.25, 1.0, 1.1])
    monkeypatch.setattr(uploads, "_monotonic", lambda: next(ticks))
    up = uploads.Uploads(1, separate=False)
    up.allow_until(uploads.NO_END)
    answer = up.put([("a", b"1", "c"), ("b", b"2", "c")])
    assert answer["written"] == ["a", "b"] and answer["slowest_s"] == 0.25


def test_uploads_in_own_process(monkeypatch, tmp_path, failures_seen):
    """The upload process, a real second process, since only one shows that a fresh
    interpreter opens its own bucket through `site_store`, takes its batches and the right
    over its pipe and answers them, and that its end is seen. The batch reaches the bucket
    from the process; a put that fails there is ``write-failed`` naming the path; the index
    is written only after the batch's answer; a put the right no longer allows is not made
    (and kept, with no failure); and a process that ended is ``UploadsDied``, never a silent
    stop of uploads."""
    import zlib
    from urllib.parse import quote

    import pytest

    import src.constants as constants
    from src.watcher.files import Files
    from src.watcher.uploads import FolderMirror, Uploads, UploadsDied

    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    folder = tmp_path / "bucket"
    folder.mkdir()
    (folder / quote("home/live.bin", safe="")).mkdir()  # a put of home/live fails there
    bucket = FolderMirror(str(folder))
    f = Files(wf.FakeStore(), Grant("i1", post=lambda p, b: (200, {})), None, Uploads(4, separate=True, folder=str(folder)))
    f.header = dict(wf.TEST_HEADER)
    f.load([2026])
    at_index = []
    site_store.FAKE.before_put.append(lambda key: at_index.append(bucket.keys()) if key == site_store.INDEX_KEY else None)

    def hand_over(items):
        out = f.rendered()
        out.files.update({p: zlib.compress(repr(v).encode()) for p, v in items.items()})
        return f.changed(out)

    f.start()
    try:
        with failures.run("watcher", long=True):
            out = f.write(Batch("own", 1, hand_over({"event/2026aaa": 1, "home/live": 1})))
            key = site_store.r2_key(f.manifest.blobs["event/2026aaa"])
            assert out.written == {"event/2026aaa"} and out.failed == {"home/live"}
            assert bucket.keys() == [key] and at_index == [[key]]
            # The cycle line reads the process's own memory by its id.
            from src.watcher.lines import process_memory_mb

            pid = f.upload_pid()
            assert pid is not None and pid != os.getpid()
            assert process_memory_mb(str(pid))["peak"] > 0
            f.write_until = lambda: 0.0  # the right ends: the process starts no put
            out = f.write(Batch("own", 2, hand_over({"event/2026aaa": 2})))
            assert out.written == set() and bucket.keys() == [key] and "event/2026aaa" in f.unwritten
            f.uploads._proc.kill()
            f.uploads._proc.wait()
            f.write_until = lambda: float("inf")
            with pytest.raises(UploadsDied, match="exit code -9"):
                f.write(Batch("own", 3, hand_over({"event/2026aaa": 3})))
    finally:
        f.close()
    assert ("watcher", "fail", "write-failed", "home/live") in failures_seen
    assert [s[3] for s in failures_seen if s[2] == "write-failed"] == ["home/live"]


def test_manifest_object_key_is_season_independent(monkeypatch):
    """The manifest object is one key whatever the season: a watcher started after a season
    prep (``CURR_YEAR`` one higher) reads the index the watcher of the season before kept
    (or the adoption copied), never an empty one (the details, "The first start over
    production's full state", "The key")."""
    import src.constants as constants
    from src.google.publish import Manifest
    from src.watcher import files as files_mod, store
    from src.watcher.grant import Alone
    from src.watcher.uploads import Uploads

    kept = Manifest(blobs={"events/2026": "v2/events/2026.aaaa", "event/2026arli": "v2/event/2026arli.bbbb"})
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    store.write(files_mod.manifest_key(), kept.to_json().encode("utf-8"), None)
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)  # the season prep
    f = files_mod.Files(store, Alone(), None, Uploads(1, separate=False))
    f.header = dict(wf.TEST_HEADER)
    f.load([2027])
    assert f.published() == kept.blobs
    assert f.manifest_etag is not None  # its next write is over the version read
    assert files_mod.manifest_key() == "watcher/manifest.json"


# --- the real sinks, on the slice ----------------------------------------------------


def test_writes_only_changed_rows(monkeypatch, tmp_path, row_store):
    """A cycle with nothing new sends no row; a cycle with new scores sends exactly the
    rows whose content changed."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        held = row_store.stores["main"].rows
        before = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items()}
        upserted, send_s = w.rows.upserted, w.rows.send_s
        assert send_s > 0  # the first cycle's publish was timed
        w.cycle()  # the same moment: nothing new
        w.drain()
        assert w.rows.upserted == upserted and w.rows.send_s == send_s  # no publish, no seconds
        sl.move(900)
        figures = w.cycle()
        w.drain()
    assert figures["scores_seen"] >= 1
    after = {(t, k): r["h"] for t, rows in held.items() for k, r in rows.items()}
    changed = {k for k in after if before.get(k) != after[k]}
    assert changed and w.rows.upserted - upserted == len(changed)
    assert len(changed) < len(after) / 2


def test_renders_only_changed_files(monkeypatch, tmp_path, row_store):
    """Only the files whose objects changed are rendered, and only those whose content
    changed are uploaded."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    built = []
    original = w.files.changed

    def changed(out):
        built.append(set(out.files))
        return original(out)

    w.files.changed = changed
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        everything = built[-1]
        written = w.files.files_written
        w.cycle()  # nothing new: only the files that follow the clock are rendered
        w.drain()
        timed = {"home/listing", "home/live"}
        assert built[-1] == {p for p in everything if p.startswith("upcoming_matches") or p in timed}
        # and nothing is written at the same moment (the home's live file carries the
        # clock, checked_at, so a later cycle writes it, as the tick does)
        assert w.files.files_written == written
        sl.move(900)
        w.cycle()
        w.drain()
    assert built[-1] < everything
    assert 0 < w.files.files_written - written <= len(built[-1])


def test_failed_file_recorded_and_written_next_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    put = site_store.mirror_put
    refused = []

    def flaky(key, data, cache_control):
        if key.startswith("v2/event/2026arli.") and not refused:
            refused.append(key)
            raise site_store.MirrorWriteError(f"R2 put {key} failed")
        put(key, data, cache_control)

    monkeypatch.setattr(site_store, "mirror_put", flaky)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert refused and ("watcher", "fail", "write-failed", "event/2026arli") in failures_seen
        assert "event/2026arli" not in w.files.published()
        w.cycle()  # nothing new at TBA: the file is written again
        w.drain()
    assert w.files.published()["event/2026arli"] == refused[0]


def test_held_together_keeps_a_season_s_figures_and_event_files_in_one_index_write():
    """A failed event file holds back its season's season figures file and event files, and
    a failed season figures file its season's event files; other seasons and kinds go on."""
    from src.watcher.files import held_together

    batch = {"event/2026arli", "event/2026casj", "season_figures/2026", "team/254",
             "event/2025casj", "season_figures/2025"}
    assert held_together(batch, {"event/2026arli"}) == {"event/2026arli", "event/2026casj", "season_figures/2026"}
    assert held_together(batch, {"season_figures/2025"}) == {"season_figures/2025", "event/2025casj"}
    assert held_together(batch, {"team/254"}) == {"team/254"}


def test_failed_event_file_holds_back_its_season_figures_file(monkeypatch, tmp_path, row_store, failures_seen):
    """Choice 3: the index never names a season figures file beside event files of other
    digests than it names. An event file whose put fails leaves the season's season figures
    file out of that index write; at the next cycle both are written, and agree."""
    import json
    import zlib

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    put = site_store.mirror_put
    refused = []

    def flaky(key, data, cache_control):
        if key.startswith("v2/event/2026arli.") and not refused:
            refused.append(key)
            raise site_store.MirrorWriteError(f"R2 put {key} failed")
        put(key, data, cache_control)

    def agree():
        index = w.files.published()
        figures = json.loads(zlib.decompress(site_store.mirror_get(index["season_figures/2026"])))
        named = {p[len("event/"):]: k.rsplit(".", 1)[-1] for p, k in index.items() if p.startswith("event/2026")}
        return figures["event_digests"] == named

    monkeypatch.setattr(site_store, "mirror_put", flaky)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert refused
        index = w.files.published()
        assert "event/2026arli" not in index and "season_figures/2026" not in index
        assert not any(p.startswith("event/2026") for p in index)
        w.cycle()
        w.drain()
    assert w.files.published()["event/2026arli"] == refused[0]
    assert agree()


def test_failed_rows_sent_next_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    handle = row_store.handle
    refusals = []

    def refusing(method, path, headers, body):
        if path.endswith("/rows") and len(refusals) < 3:
            refusals.append(path)
            return 503, {"detail": "unavailable"}
        return handle(method, path, headers, body)

    monkeypatch.setattr(row_store, "handle", refusing)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert any(f[1:3] == ("fail", "row-store-failed") for f in failures_seen)
        w.cycle()
        w.drain()
    mine, theirs = sl.published()[0], sl.tick_publish(w.answers, w.past)[0]
    assert mine == theirs


def test_purge_list(monkeypatch, tmp_path, row_store):
    """After each index write the fixed addresses written, and only those, are purged at
    the watcher's own data address: ``manifest.bin`` and the live copies whose version
    changed; never a versioned file."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    purges = []

    def post(path, body):
        if path == "/purge":
            purges.append(body["urls"])
            return 200, {}
        if path in ("/lease", "/lease/renew"):
            return 200, {"holder": 1, "until_ms": int(sl.now.timestamp() * 1000) + 60_000}
        raise AssertionError(path)

    data = "https://data-matchday-statbotics.popcornpenguins.com"
    grant = Grant("i1", post=post)
    w = sl.watcher(Settings(grant=GRANT_STARTER), grant=grant, data_url=data)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        first = list(purges)
        sl.move(900)
        w.cycle()
        w.drain()
    # The index first, whenever a batch wrote it; a batch of fixed-name files alone names those.
    assert first and all(urls[0] == f"{data}/manifest.bin" or f"{data}/manifest.bin" not in urls for urls in purges)
    assert any(f"{data}/home/live.bin" in urls for urls in purges)
    from src.watcher.files import is_fixed

    for urls in purges:
        assert all(u.startswith(f"{data}/") for u in urls)
        names = [u[len(data) + 1 :] for u in urls]
        assert all(
            n == "manifest.bin" or n.startswith("live/") or (n.endswith(".bin") and is_fixed(n[: -len(".bin")]))
            for n in names
        ), names
        assert len(urls) <= 100
    later = purges[len(first):]
    assert any(f"{data}/live/event/2026arli.bin" in urls for urls in later)
    assert all(f"{data}/live/event/2026txmca.bin" not in urls for urls in later)


# --- the past seasons as held -----------------------------------------------------------

PAST_YEARS = (2019, 2022, 2023, 2024, 2025)


def rich_past_seasons(sl) -> None:
    """Five past seasons for the slice's teams with every column the watcher reads filled
    and varied (absent values, both California halves, districts, records, ranks and
    percentiles at full precision; a team missing from some seasons), written to the tick's
    tables and copied to the private bucket again, as a past-season reprocess does."""
    from src.db.models import TeamYear, Year
    from src.google import parquet
    from src.watcher import seed_copy
    from tests.watcher_harness import slice_teams

    teams = slice_teams(sl.rec)
    for year in PAST_YEARS:
        team_years = {}
        for n, t in sorted(teams.items()):
            h = (n * 7919 + year * 104729) % 1000
            if h % 13 == 0:
                continue  # not in this season
            team_years[f"{n}_{year}"] = TeamYear(
                team=n, year=year, name=t.name, country=t.country, state=t.state, rookie_year=t.rookie_year,
                norm_epa=None if h % 11 == 0 else 1200 + h * 0.6180339887498949,
                unitless_epa=1500 + h / 7,
                total_epa_rank=None if h % 7 == 0 else h + 1, total_epa_percentile=None if h % 7 == 0 else h / 999,
                country_epa_rank=h % 400 + 1, country_epa_percentile=(h % 400) / 401,
                district_epa_rank=None if h % 3 else h % 90 + 1, district_epa_percentile=None if h % 3 else (h % 90) / 91,
                state_epa_rank=h % 60 + 1, state_epa_percentile=(h % 60) / 61,
                district=None if h % 3 else ("ca" if h % 2 else "fim"),
                ca_half=("norcal", "socal", None)[h % 3] if year == 2025 else None,
                ca_half_epa_rank=h % 50 + 1 if year == 2025 and h % 3 < 2 else None,
                ca_half_epa_percentile=(h % 50) / 51 if year == 2025 and h % 3 < 2 else None,
                wins=h % 40, losses=h % 30, ties=h % 3, count=h % 40 + h % 30 + h % 3,
            )
        parquet.write_parquet(year, (Year(year=year), team_years, {}, {}, {}, {}), list(teams.values()))
    with failures.run("job-reprocess", long=True):
        index = seed_copy.pipeline_index()
        seed_copy.copy_past_seasons(index)
        seed_copy.copy_past_inputs(index)


def past_as_objects(held):
    """The same past seasons as the pipeline's ``TeamYear`` objects, every column, read
    from the copy by the pipeline's own reader (``db_duckdb``), the form the tick's render
    reads them in; every other past input as held."""
    import os
    import tempfile
    from collections import defaultdict

    from src.db_duckdb import main as duck
    from src.db_duckdb.schema import SPECS
    from src.watcher import past as past_mod, store

    model_cls, orm = SPECS["team_years"]
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "team_years.parquet")
        with open(path, "wb") as f:
            f.write(store.read(past_mod.KEY).body)
        objects = duck._query(model_cls, orm, f"read_parquet('{path}')", [], [])
    by_year = defaultdict(dict)
    for ty in objects:
        by_year[ty.year][ty.team] = ty
    return past_mod.Past(
        dict(by_year), events=held.events, team_event_teams=held.team_event_teams, summaries=held.summaries,
        all_time_started=held.all_time_started, prev_season=held.prev_season, index_header=held.index_header,
    )


def every_file(w):
    """Every prepared file of every live season, rendered whole from the watcher's state."""
    from src import constants
    from src.watcher import files as files_mod

    out, summaries = {}, {}
    for year in sorted(w.years()):
        inputs = files_mod.Inputs(
            teams=w.teams if year == constants.CURR_YEAR else w.season_teams[year], prev_teams=None,
            past=w.past, past_by_team=w._past_by_team(), live=dict(w.objs), seeds=w.seeds,
        )
        out.update(files_mod.render_whole(year, inputs, summaries).files)
    return out


def test_held_past_seasons_render_identical_bytes(monkeypatch, tmp_path, row_store):
    """Every prepared file rendered from the past seasons as held (``PastTeamYear``) is
    byte for byte the file rendered from them as the pipeline's ``TeamYear`` objects, the
    form the tick's render reads every season in. What this shows that no faster test can:
    through the real computation and renderers, the held columns give the same EPA seed,
    the same teams' career figures (``teams/all``, the team files) and the same team
    files' earlier years."""
    from src.watcher.past import Past, PastTeamYear
    from src.watcher import store

    sl = Slice(monkeypatch, tmp_path, row_store)
    rich_past_seasons(sl)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    held = Past.read(store)
    assert sorted(held.by_year) == list(PAST_YEARS)
    assert all(type(ty) is PastTeamYear for tys in held.by_year.values() for ty in tys.values())
    objects = past_as_objects(held)
    rendered = {}
    for name, past in (("held", held), ("objects", objects)):
        w = sl.watcher(past=lambda past=past: past)
        with sl.running(w):
            w.rebuild()
            rendered[name] = every_file(w)
    team_files = [p for p in rendered["objects"] if p.startswith("team/") and p.count("/") == 1]
    assert len(team_files) > 100 and "teams/all" in rendered["objects"]
    assert set(rendered["held"]) == set(rendered["objects"])
    assert [p for p in rendered["objects"] if rendered["held"][p] != rendered["objects"][p]] == []
