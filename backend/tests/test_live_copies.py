"""Live copies and the copy record (page-load contract 3.3): fixed-address
copies of the unsettled events of the live years, the current season's 11
season parts and its top-100 file, kept by ``site_store.sync_live_copies``
after each index write and at each gate call. The clock is a test setting."""

import asyncio
import json
import zlib
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.constants as constants
import src.data.router as dr
import src.google.storage as storage
from src import clock, failures
from src.data.pipeline_lock import PIPELINE_LOCK
from src.google import site_store
from src.google.publish import content_hash, versioned_key
from src.google.team_parts import TEAM_PART_STARTS
from tests.fake_gcs import FakeBucket

CURR = 2027
TOP = f"team_years/{CURR}.limit=100.metric=epa"
PARTS = [f"team_years/{CURR}.part={s}" for s in TEAM_PART_STARTS]

# 2027aaa runs Fri 03-05 to Sun 03-07: unsettled from Thu 03-04 10:00 UTC
# until Wed 03-10 12:00 UTC. 2027bbb ran in January. 2026ccc is a trailing
# offseason event in early March.
EVENTS = {
    CURR: [
        {"key": "2027aaa", "start_date": "2027-03-05", "end_date": "2027-03-07"},
        {"key": "2027bbb", "start_date": "2027-01-08", "end_date": "2027-01-09"},
    ],
    CURR - 1: [{"key": "2026ccc", "start_date": "2027-03-06", "end_date": "2027-03-06"}],
}


def ms(*args):
    return int(datetime(*args, tzinfo=timezone.utc).timestamp() * 1000)


IN_AAA = ms(2027, 3, 6, 12)
BEFORE_AAA = ms(2027, 3, 4, 9)
AFTER_AAA = ms(2027, 3, 10, 12)


def zj(data):
    return zlib.compress(json.dumps(data).encode())


class Clock:
    now = IN_AAA


@pytest.fixture
def rig(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    # The wall clock; with no plan the calendar clock reads it too.
    monkeypatch.delenv("CLOCK_PLAN", raising=False)
    monkeypatch.setattr(clock, "_wall_s", lambda: Clock.now / 1000)
    Clock.now = IN_AAA
    return bucket


def publish(bucket, files):
    """Write each logical path's bytes as a versioned object to Google and R2,
    then the index through update_manifest (which syncs the live copies)."""
    keys = {}
    for path, data in files.items():
        body = zj(data)
        key = versioned_key(path, content_hash(body))
        bucket.put(key, body)
        site_store.mirror_put(key, body, site_store.IMMUTABLE_CACHE)
        keys[path] = key
    return storage.update_manifest(lambda m: m.blobs.update(keys), bucket)


def season_files(version=1, with_trailing=True):
    files = {
        TOP: {"v": version},
        f"team_years/{CURR}": {"v": version},
        "team/254": {"v": version},
        f"events/{CURR}": {"events": EVENTS[CURR]},
        "event/2027aaa": {"v": version},
        "event/2027bbb": {"v": version},
    }
    files.update({p: {"part": p, "v": version} for p in PARTS})
    if with_trailing:
        files.update(
            {
                f"events/{CURR - 1}": {"events": EVENTS[CURR - 1]},
                "event/2026ccc": {"v": version},
                f"team_years/{CURR - 1}.limit=100.metric=epa": {"v": version},
            }
        )
    return files


def record(mirror):
    return json.loads(zlib.decompress(mirror.objects[site_store.RECORD_KEY]))["copies"]


def live_paths(mirror):
    return sorted(
        k[len("live/") : -len(".bin")]
        for k in mirror.objects
        if k.startswith("live/") and k != site_store.RECORD_KEY
    )


def test_desired_set_unsettled_live_year_events_11_season_parts_current_top_100_only():
    blobs = {p: f"v2/{p}.h" for p in season_files()}
    desired = site_store.desired_live_copies(blobs, EVENTS, CURR, IN_AAA)
    assert desired == {p: f"v2/{p}.h" for p in [TOP, *PARTS, "event/2027aaa", "event/2026ccc"]}
    assert len(PARTS) == 11
    # Outside every window only the season-wide files stay.
    assert set(site_store.desired_live_copies(blobs, EVENTS, CURR, AFTER_AAA)) == {TOP, *PARTS}
    # An event without valid dates gets no live copy.
    odd = {CURR: [{"key": "2027aaa", "start_date": "", "end_date": "2027-03-07"}]}
    assert "event/2027aaa" not in site_store.desired_live_copies(blobs, odd, CURR, IN_AAA)
    assert site_store.live_key("event/2027aaa") == "live/event/2027aaa.bin"


def test_copies_are_byte_identical_max_age_60_written_after_manifest_bin(rig, mirror, trailing_open):
    m = publish(rig, season_files())
    assert live_paths(mirror) == sorted([TOP, *PARTS, "event/2027aaa", "event/2026ccc"])
    for path in live_paths(mirror):
        key = site_store.live_key(path)
        assert mirror.objects[key] == mirror.objects[m.blobs[path] + ".bin"]
        assert mirror.metadata[key] == {
            "cache_control": "public, max-age=60",
            "content_type": "application/octet-stream",
        }
    first_live = min(mirror.puts.index(site_store.live_key(p)) for p in live_paths(mirror))
    assert mirror.puts.index("manifest.bin") < first_live
    assert record(mirror) == {p: m.blobs[p] for p in live_paths(mirror)}
    assert mirror.metadata[site_store.RECORD_KEY]["cache_control"] == "private, max-age=0"


def test_only_changed_versions_are_copied(rig, mirror, trailing_open):
    publish(rig, season_files())
    before = len(mirror.copies)
    publish(rig, {"event/2027aaa": {"v": 2}, "event/2027bbb": {"v": 2}, "team/254": {"v": 2}})
    assert [dst for _, dst in mirror.copies[before:]] == ["live/event/2027aaa.bin"]
    assert json.loads(zlib.decompress(mirror.objects["live/event/2027aaa.bin"])) == {"v": 2}


def test_a_new_process_with_a_current_record_copies_nothing(rig, mirror, trailing_open):
    m = publish(rig, season_files())
    before = len(mirror.copies)
    assert site_store.sync_live_copies(m) == {"copied": 0, "deleted": 0}
    assert len(mirror.copies) == before


def test_an_absent_record_copies_the_whole_desired_set_once(rig, mirror, trailing_open):
    m = publish(rig, season_files())
    del mirror.objects[site_store.RECORD_KEY]
    assert site_store.sync_live_copies(m) == {"copied": 14, "deleted": 0}
    assert site_store.sync_live_copies(m) == {"copied": 0, "deleted": 0}


def test_an_event_that_became_settled_is_deleted_and_leaves_the_record(rig, mirror, trailing_open):
    m = publish(rig, season_files())
    Clock.now = AFTER_AAA
    assert site_store.sync_live_copies(m) == {"copied": 0, "deleted": 2}
    assert "live/event/2027aaa.bin" not in mirror.objects
    assert "live/event/2026ccc.bin" not in mirror.objects
    assert set(record(mirror)) == {TOP, *PARTS}


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.setattr(dr, "_probe_due_now", lambda: False)
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app)


def test_the_gate_call_syncs_an_event_entering_its_window_with_no_publish(rig, mirror, gate):
    Clock.now = BEFORE_AAA
    publish(rig, season_files(with_trailing=False))
    assert "live/event/2027aaa.bin" not in mirror.objects
    Clock.now = IN_AAA
    assert gate.get("/v3/site/update_curr_year").json()["reason"] == "idle"
    assert "live/event/2027aaa.bin" in mirror.objects


def test_the_sync_is_skipped_while_pipeline_lock_is_held(rig, mirror, gate):
    Clock.now = BEFORE_AAA
    publish(rig, season_files(with_trailing=False))
    Clock.now = IN_AAA
    assert PIPELINE_LOCK.acquire(blocking=False)
    try:
        assert gate.get("/v3/site/update_curr_year").json()["reason"] == "pipeline-busy"
    finally:
        PIPELINE_LOCK.release()
    assert "live/event/2027aaa.bin" not in mirror.objects


def test_a_failed_copy_stops_the_cycle_keeps_the_record_entry_and_the_next_sync_repeats_it(
    rig, mirror, trailing_open, capsys, failures_seen
):
    m1 = publish(rig, season_files())

    def fail(key):
        if key == "live/event/2027aaa.bin":
            raise RuntimeError("R2 unavailable")

    mirror.before_put.append(fail)
    # The index is committed; the failed sync stops the cycle there (no
    # snapshot follows), and is no failure before 15 minutes (F1.1, F1.5).
    with pytest.raises(site_store.LiveCopiesBehind):
        with failures.run("cycle-current", long=True):
            publish(rig, {"event/2027aaa": {"v": 2}})
    assert "LIVE COPIES FAILED" in capsys.readouterr().out
    assert ("cycle-current", "fail", "live-copy-behind", "live") not in failures_seen
    m2 = storage.read_manifest(rig)
    assert record(mirror)["event/2027aaa"] == m1.blobs["event/2027aaa"]
    with pytest.raises(site_store.MirrorWriteError, match="live/event/2027aaa.bin"):
        site_store.sync_live_copies(m2)
    assert record(mirror)["event/2027aaa"] == m1.blobs["event/2027aaa"]
    mirror.before_put.remove(fail)
    assert site_store.sync_live_copies(m2) == {"copied": 1, "deleted": 0}
    assert record(mirror)["event/2027aaa"] == m2.blobs["event/2027aaa"]


def test_a_failed_delete_keeps_the_record_entries_and_raises_live_copies_behind(
    rig, mirror, trailing_open, monkeypatch
):
    """The delete handler of sync_live_copies (F1.5): the copies of events
    that left the live set stay in the record, with behind_since, and the
    sync raises, so a cycle stops and the next sync deletes them again."""
    m = publish(rig, season_files())
    Clock.now = AFTER_AAA
    real_delete = mirror.delete

    def refuse(keys):
        raise RuntimeError("R2 unavailable")

    monkeypatch.setattr(mirror, "delete", refuse)
    with pytest.raises(site_store.LiveCopiesBehind, match="delete of 2 live copies") as behind:
        site_store.sync_live_copies(m)
    assert behind.value.since_ms == AFTER_AAA
    assert {"event/2027aaa", "event/2026ccc"} <= set(record(mirror))
    assert full_record(mirror)["behind_since"] == AFTER_AAA
    monkeypatch.setattr(mirror, "delete", real_delete)
    assert site_store.sync_live_copies(m) == {"copied": 0, "deleted": 2}
    assert set(record(mirror)) == {TOP, *PARTS}


def full_record(mirror):
    return json.loads(zlib.decompress(mirror.objects[site_store.RECORD_KEY]))


def test_a_differing_live_copy_is_repaired_at_the_tick_and_is_a_failure_after_15_minutes(
    rig, mirror, gate, failures_seen
):
    """F1.5: a live copy that differs from the index is repaired at the next
    tick; while it cannot be, the tick goes on (it is no failure) until it
    has differed for 15 minutes, then it is ``live-copy-behind``. The time
    it started to differ is kept in the copy record, so a restart or the
    second instance counts from the same moment."""
    publish(rig, season_files(with_trailing=False))

    def fail(key):
        if key == "live/event/2027aaa.bin":
            raise RuntimeError("R2 unavailable")

    mirror.before_put.append(fail)
    with pytest.raises(site_store.LiveCopiesBehind):
        with failures.run("cycle-current", long=True):
            publish(rig, {"event/2027aaa": {"v": 2}})
    started = full_record(mirror)["behind_since"]
    assert started == IN_AAA

    def behind_at_tick():
        return [e for e in failures_seen if e[0] == "tick" and e[2] == "live-copy-behind"]

    # 14 minutes on: the tick tries, fails again, and answers 200.
    Clock.now = IN_AAA + 14 * 60 * 1000
    assert gate.get("/v3/site/update_curr_year").status_code == 200
    assert behind_at_tick() == []
    assert full_record(mirror)["behind_since"] == started

    # 15 minutes on: a failure of the tick.
    Clock.now = IN_AAA + 15 * 60 * 1000
    assert gate.get("/v3/site/update_curr_year").status_code == 500
    assert behind_at_tick() == [("tick", "fail", "live-copy-behind", "live")]

    # R2 answers again: the next tick repairs the copy and the record drops
    # the time.
    mirror.before_put.remove(fail)
    Clock.now = IN_AAA + 16 * 60 * 1000
    assert gate.get("/v3/site/update_curr_year").status_code == 200
    m = storage.read_manifest(rig)
    assert mirror.objects["live/event/2027aaa.bin"] == mirror.objects[m.blobs["event/2027aaa"] + ".bin"]
    assert "behind_since" not in full_record(mirror)


def test_a_copy_record_that_cannot_be_written_is_a_failure_at_once(
    rig, mirror, trailing_open, failures_seen
):
    """When the sync cannot write its copy record, the time the copies
    started to differ cannot be kept: ``live-copy-behind`` at once."""
    publish(rig, season_files())

    def fail(key):
        if key == site_store.RECORD_KEY:
            raise RuntimeError("R2 unavailable")

    mirror.before_put.append(fail)
    with pytest.raises(site_store.MirrorWriteError, match="copy record"):
        with failures.run("cycle-current", long=True):
            publish(rig, {"event/2027aaa": {"v": 2}})
    assert ("cycle-current", "fail", "live-copy-behind", "live") in failures_seen


def test_live_set_follows_the_calendar_and_bound_the_wall(
    rig, mirror, trailing_open, monkeypatch, failures_seen
):
    """Under a clock plan (the match-day rehearsal) the live set is chosen by the calendar
    clock, while behind_since and the 15-minute bound count wall time: a plan running six
    times faster than the wall neither makes a failure sooner nor delays one."""
    wall0 = ms(2027, 1, 5, 16)
    plan = {"start_wall": "2027-01-05T16:00:00Z",
            "segments": [{"from": "2027-03-06T12:00:00Z", "to": "2027-03-11T00:00:00Z", "rate": 6}]}
    monkeypatch.setenv("CLOCK_PLAN", json.dumps(plan))
    Clock.now = wall0  # the calendar reads IN_AAA
    publish(rig, season_files())
    assert {"event/2027aaa", "event/2026ccc"} <= set(record(mirror))

    def fail(key):
        if key == "live/event/2027aaa.bin":
            raise RuntimeError("R2 unavailable")

    mirror.before_put.append(fail)
    with pytest.raises(site_store.LiveCopiesBehind):
        with failures.run("cycle-current", long=True):
            publish(rig, {"event/2027aaa": {"v": 2}})
    assert full_record(mirror)["behind_since"] == wall0

    behind = site_store.LiveCopiesBehind("live copies failed", wall0)

    def recorded():
        return [e for e in failures_seen if e[1] == "fail" and e[2] == "live-copy-behind"]

    # 14 wall minutes on (84 minutes of the calendar): not yet a failure.
    Clock.now = wall0 + 14 * 60 * 1000
    with failures.run("cycle-current", long=True):
        site_store.live_copies_failed(behind)
    assert recorded() == []
    # 15 wall minutes on: a failure.
    Clock.now = wall0 + 15 * 60 * 1000
    with failures.run("cycle-current", long=True):
        site_store.live_copies_failed(behind)
    assert recorded() == [("cycle-current", "fail", "live-copy-behind", "live")]

    # 16 wall hours on the calendar reads AFTER_AAA: both events left the live set.
    mirror.before_put.remove(fail)
    Clock.now = wall0 + 16 * 3600 * 1000
    assert site_store.sync_live_copies(storage.read_manifest(rig)) == {"copied": 0, "deleted": 2}
    assert set(record(mirror)) == {TOP, *PARTS}


def test_nothing_changed_three_reads_no_write(rig, mirror, trailing_open):
    m = publish(rig, season_files())
    puts, deletes, gets, downloads = (
        len(mirror.puts), len(mirror.deletes), len(mirror.gets), len(rig.downloads)
    )
    assert site_store.sync_live_copies(m) == {"copied": 0, "deleted": 0}
    assert len(mirror.puts) == puts and len(mirror.deletes) == deletes
    assert (len(mirror.gets) - gets) + (len(rig.downloads) - downloads) == 3


# Two processes sync at once during the rebuild: a reprocess job after its
# index write and the service at its gate tick. Each sync below runs inside
# the other at the worst moment, through the fake's before_put hook.


def versions(rig, monkeypatch, trailing=False):
    """Three published versions of event/2027aaa: v0 synced (record and
    live copy hold it), then v1 and v2 published with no sync."""
    publish(rig, season_files(with_trailing=trailing))
    with monkeypatch.context() as m:
        m.setattr(site_store, "sync_live_copies", no_sync)
        m1 = publish(rig, {"event/2027aaa": {"v": 11}})
        m2 = publish(rig, {"event/2027aaa": {"v": 12}})
    return m1, m2


def no_sync(manifest, now_ms=None, bucket=None, record=None):
    return {"copied": 0, "deleted": 0}


def run_inside(mirror, key, other):
    """Run ``other`` once, just before the next write to ``key``."""

    def hook(k):
        if k == key:
            mirror.before_put.remove(hook)
            other()

    mirror.before_put.append(hook)


def live_bytes(mirror, path):
    return mirror.objects.get(site_store.live_key(path))


def test_interleaved_syncs_never_record_a_stale_copy_and_the_next_sync_repairs_it(
    rig, mirror, monkeypatch
):
    m1, m2 = versions(rig, monkeypatch)
    path = "event/2027aaa"
    # The job (older index) reads the record and is about to copy v1; the
    # service (newer index) syncs completely first: copies v2, records v2.
    # Then the job's copy of v1 lands over it.
    run_inside(mirror, site_store.live_key(path), lambda: site_store.sync_live_copies(m2))
    site_store.sync_live_copies(m1)
    assert live_bytes(mirror, path) == mirror.objects[m1.blobs[path] + ".bin"]
    # The live copy is stale against the newer index; the record must not
    # claim it holds the newer version.
    assert record(mirror)[path] != m2.blobs[path]
    # A later sync by either process repairs it.
    assert site_store.sync_live_copies(m2) == {"copied": 1, "deleted": 0}
    assert live_bytes(mirror, path) == mirror.objects[m2.blobs[path] + ".bin"]
    assert record(mirror)[path] == m2.blobs[path]
    assert site_store.sync_live_copies(m2) == {"copied": 0, "deleted": 0}


def test_a_newer_record_written_over_an_older_copy_is_not_trusted(rig, mirror, monkeypatch):
    m1, m2 = versions(rig, monkeypatch)
    path = "event/2027aaa"
    # The service (newer index) has copied v2 and is about to write its
    # record; the job (older index) syncs completely in between: its copy of
    # v1 lands over v2 and it records v1. Then the service writes its record.
    run_inside(mirror, site_store.RECORD_KEY, lambda: site_store.sync_live_copies(m1))
    site_store.sync_live_copies(m2)
    assert live_bytes(mirror, path) == mirror.objects[m1.blobs[path] + ".bin"]
    assert record(mirror)[path] != m2.blobs[path]
    assert site_store.sync_live_copies(m2) == {"copied": 1, "deleted": 0}
    assert live_bytes(mirror, path) == mirror.objects[m2.blobs[path] + ".bin"]


def test_the_older_sync_writing_its_record_last_does_not_win(rig, mirror, monkeypatch):
    m1, m2 = versions(rig, monkeypatch)
    path = "event/2027aaa"
    # The job has copied v1 and is about to write its record; the service
    # copies v2 and records it first. The job's record write must not put
    # v1 over a record whose live copy now holds v2, nor leave v2 recorded
    # if its own copy could have landed last.
    run_inside(mirror, site_store.RECORD_KEY, lambda: site_store.sync_live_copies(m2))
    site_store.sync_live_copies(m1)
    site_store.sync_live_copies(m2)
    assert live_bytes(mirror, path) == mirror.objects[m2.blobs[path] + ".bin"]
    assert record(mirror)[path] == m2.blobs[path]


def test_a_copy_made_while_another_sync_deletes_it_is_deleted_at_the_next_sync(
    rig, mirror, monkeypatch
):
    m1, m2 = versions(rig, monkeypatch)
    path = "event/2027aaa"
    # The service, after the event settled, deletes its live copy; before its
    # record write, a job whose clock still had the event unsettled copies
    # it again and records it.
    run_inside(
        mirror,
        site_store.RECORD_KEY,
        lambda: site_store.sync_live_copies(m2, now_ms=IN_AAA),
    )
    site_store.sync_live_copies(m2, now_ms=AFTER_AAA)
    assert site_store.sync_live_copies(m2, now_ms=AFTER_AAA)["deleted"] == 1
    assert live_bytes(mirror, path) is None
    assert path not in record(mirror)


def test_two_first_syncs_with_no_record(rig, mirror, monkeypatch):
    m1, m2 = versions(rig, monkeypatch)
    del mirror.objects[site_store.RECORD_KEY]
    path = "event/2027aaa"
    run_inside(mirror, site_store.live_key(path), lambda: site_store.sync_live_copies(m2))
    site_store.sync_live_copies(m1)
    site_store.sync_live_copies(m2)
    assert live_bytes(mirror, path) == mirror.objects[m2.blobs[path] + ".bin"]
    for p, key in record(mirror).items():
        assert live_bytes(mirror, p) == mirror.objects[key + ".bin"]


def test_the_gate_reads_the_record_before_the_index(rig, mirror, gate, monkeypatch):
    publish(rig, season_files(with_trailing=False))
    with monkeypatch.context() as m:
        m.setattr(site_store, "sync_live_copies", no_sync)
        m1 = publish(rig, {"event/2027aaa": {"v": 11}})
        m2 = publish(rig, {"event/2027aaa": {"v": 12}})
    path = "event/2027aaa"

    # The gate reads the older index m1; the job then syncs m2 completely.
    def read_old_index():
        site_store.sync_live_copies(m2)
        return m1

    monkeypatch.setattr(storage, "read_manifest", read_old_index)
    gate.get("/v3/site/update_curr_year")
    # The gate's record was read before the job's write, so its record write
    # loses and the path it copied is marked unknown, never recorded as v1.
    assert record(mirror)[path] == site_store.UNKNOWN_VERSION
    assert site_store.sync_live_copies(m2) == {"copied": 1, "deleted": 0}
    assert live_bytes(mirror, path) == mirror.objects[m2.blobs[path] + ".bin"]


def test_a_failed_record_read_at_the_gate_stops_the_tick(rig, mirror, gate, failures_seen):
    publish(rig, season_files(with_trailing=False))

    def fail(key):
        raise TimeoutError("R2 read timed out")

    mirror.get_tagged = fail
    with pytest.raises(TimeoutError):
        gate.get("/v3/site/update_curr_year")
    assert ("tick", "fail", "run-failed", str(CURR)) in failures_seen


def test_the_gate_syncs_off_the_event_loop(rig, mirror, gate, monkeypatch):
    # A slow R2 must hold a worker thread, never the loop that answers the API.
    seen = []

    def sync(read_manifest):
        try:
            asyncio.get_running_loop()
            seen.append("event loop")
        except RuntimeError:
            seen.append("thread")
        seen.append(PIPELINE_LOCK.locked())

    monkeypatch.setattr(site_store, "sync_live_copies_at_gate", sync)
    assert gate.get("/v3/site/update_curr_year").json()["reason"] == "idle"
    assert seen == ["thread", True]
    assert not PIPELINE_LOCK.locked()


def test_the_r2_client_gives_up_on_a_silent_connection():
    client = site_store.R2Mirror("account", "key", "secret", "bucket")._client
    assert client.meta.config.connect_timeout == 5
    assert client.meta.config.read_timeout == 20
