"""The pipeline's reads of its own objects never use an older cached copy.

Google's storage may serve a publicly readable object from its cache, older
than the last write, for up to the object's ``max-age``. The fake bucket
stands for that cache with ``stale_unpinned``: a download that names no
generation gets the generation before the live one. Each test writes an
older and a newer copy, turns the cache on, and shows the reader gets the
newer one or fails, recorded; never the older one.
"""

import pickle
import zlib

import orjson
import pytest
import zstandard

import src.constants as constants
import src.google.snapshot as snap
from src import failures
from src.db.models import ETag, Event, Team, TeamYear, Year
from src.google import state_objects
from src.types.enums import EventStatus, EventType
from tests.fake_gcs import FakeBucket


def season(marker: float, name: str = "Old Name"):
    """A current-season snapshot whose team 254 has EPA ``marker``."""
    year = constants.CURR_YEAR
    event = Event(key=f"{year}cc", year=year, name="Chezy Champs", type=EventType.OFFSEASON,
                  status=EventStatus.UPCOMING, week=9)
    objs = (
        Year(year=year),
        {f"254_{year}": TeamYear(team=254, year=year, epa=marker)},
        {event.key: event},
        {},
        {},
        {f"/events/{year}": ETag(year=year, path=f"/events/{year}", etag=f"e{marker}")},
    )
    return objs, [Team(team=254, name=name, active=True)]


def marker_of(objs) -> float:
    return objs[1][f"254_{constants.CURR_YEAR}"].epa


def old_fingerprint(objs, teams) -> bytes:
    """A snapshot as the code before a model change wrote it."""
    payload = {"schema": snap.SNAPSHOT_SCHEMA, "fingerprint": "a6d3" + "0" * 12,
               "year": objs[0].year, "teams": teams, "objs": objs}
    return zstandard.ZstdCompressor(level=3).compress(pickle.dumps(payload, protocol=5))


@pytest.fixture
def bucket(monkeypatch):
    from src.google import storage

    b = FakeBucket()
    monkeypatch.setattr(snap, "_bucket", lambda: b)
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def older_then_newer(bucket, older: bytes):
    """The older snapshot in place (another writer), then this process's full
    cycle writes the newer one; the cache then serves the older."""
    key = snap.snapshot_key(constants.CURR_YEAR)
    bucket.put(key, older)
    snap.write_snapshot(constants.CURR_YEAR, *season(2.0))
    bucket.stale_unpinned = True
    assert bucket.blob(key).download_as_bytes() == older  # the cache holds the older


# ------------------------------------------------------------------ reads


def test_a_read_names_the_live_generation_and_never_gets_the_cached_older(bucket):
    bucket.put("state/x", b"older")
    g = bucket.put("state/x", b"newer")
    bucket.stale_unpinned = True
    assert bucket.blob("state/x").download_as_bytes() == b"older"
    assert state_objects.read(bucket, "state/x") == (b"newer", g)
    assert bucket.downloads[-1] == ("state/x", g)
    assert state_objects.read(bucket, "state/absent") is None


def test_a_generation_older_than_one_this_process_wrote_is_a_stale_read(bucket):
    blob = state_objects.upload(bucket, "state/x", b"newer", "application/octet-stream")
    older = bucket.blob("state/x", generation=blob.generation - 1)
    bucket.get_blob = lambda name: older
    with pytest.raises(state_objects.StaleRead, match="older than"):
        state_objects.read(bucket, "state/x")


def _replace_on_download(bucket, name, times):
    """A concurrent writer: the first ``times`` downloads find the generation
    they asked for replaced (without object versioning, the production
    bucket, a replaced generation is gone and its download answers 404)."""
    count = [0]

    def replaced(blob):
        if count[0] >= times:
            return
        count[0] += 1
        old = bucket.generation_of(name)
        bucket.put(name, f"write {count[0]}".encode())
        del bucket.history[(name, old)]

    bucket.before_download.append(replaced)
    return count


def test_a_generation_replaced_during_the_read_is_read_again_at_the_live_generation(bucket):
    """A concurrent writer, not an older copy: the read takes the live
    generation again and returns the newer bytes."""
    bucket.put("state/x", b"one")
    _replace_on_download(bucket, "state/x", 2)
    data, generation = state_objects.read(bucket, "state/x")
    assert data == b"write 2"
    assert generation == bucket.generation_of("state/x")


def test_a_generation_replaced_at_every_try_is_a_stale_read_after_three(bucket):
    bucket.put("state/x", b"one")
    count = _replace_on_download(bucket, "state/x", 99)
    with pytest.raises(state_objects.StaleRead, match="replaced"):
        state_objects.read(bucket, "state/x")
    assert count[0] == state_objects.READ_TRIES == 3


def test_an_answer_naming_another_generation_is_a_stale_read(bucket):
    g = bucket.put("state/x", b"one")
    bucket.history[("state/x", g + 100)] = b"one"

    def other_generation(blob):
        blob.generation = g + 100

    bucket.before_download.append(other_generation)
    with pytest.raises(state_objects.StaleRead, match="the answer was"):
        state_objects.read(bucket, "state/x")


def test_a_stale_snapshot_read_is_recorded_read_failed_and_unreadable(bucket, failures_seen):
    snap.write_snapshot(constants.CURR_YEAR, *season(2.0))
    key = snap.snapshot_key(constants.CURR_YEAR)
    older = bucket.blob(key, generation=bucket.generation_of(key) - 1)
    bucket.get_blob = lambda name: older
    with failures.run("tick"):
        state = snap.read_snapshot(constants.CURR_YEAR)
    assert state == snap.Unreadable("StaleRead")
    assert ("tick", "fail", "read-failed", key) in failures_seen


# -------------------------------------------------- writes: the copy keeps it


def test_the_snapshot_s_copy_carries_no_store_and_its_generation_is_noted(bucket):
    snap.write_snapshot(constants.CURR_YEAR, *season(2.0))
    key = snap.snapshot_key(constants.CURR_YEAR)
    assert bucket.metadata[key]["cache_control"] == "no-store"
    assert [n for n in bucket.objects if n.endswith(".tmp")] == []
    assert state_objects._written[key] == bucket.generation_of(key)
    # The deleted temporary object is not kept in the process's memory.
    assert list(state_objects._written) == [key]


def test_the_manifest_is_written_no_store_and_read_by_generation(bucket):
    from src.google import storage
    from src.google.publish import MANIFEST_OBJECT, Manifest

    bucket.put(MANIFEST_OBJECT, Manifest(blobs={"a": "v2/a.old"}).to_json().encode())
    storage.update_manifest(lambda m: m.blobs.update({"a": "v2/a.new"}))
    bucket.stale_unpinned = True
    assert storage.read_manifest().blobs["a"] == "v2/a.new"
    assert bucket.metadata[MANIFEST_OBJECT]["cache_control"] == "no-store"


def test_a_tba_cache_archive_is_written_no_store_and_read_by_generation(bucket, failures_seen):
    """The other tests of the TBA cache stand in for these two functions;
    this one runs them against the fake bucket."""
    import src.tba.cache as tba_cache

    bucket.put("tba-cache/2027.tar.gz", b"older")
    tba_cache._upload_archive("2027", b"newer")
    bucket.stale_unpinned = True
    assert tba_cache._download_archive("2027") == b"newer"
    assert bucket.metadata["tba-cache/2027.tar.gz"]["cache_control"] == "no-store"
    assert tba_cache._download_archive("absent") is None

    older = bucket.blob("tba-cache/2027.tar.gz", generation=bucket.generation_of("tba-cache/2027.tar.gz") - 1)
    bucket.get_blob = lambda name: older
    with failures.run("cycle-current", long=True):
        with pytest.raises(state_objects.StaleRead):
            tba_cache._download_archive("2027")
    assert ("cycle-current", "fail", "read-failed", None) in failures_seen


def test_a_tba_cache_archive_that_could_not_be_read_is_read_again_at_the_next_run(bucket, monkeypatch, tmp_path):
    """A hydrate that fails leaves the archive unread for this run only (and
    persists nothing of it meanwhile): the next run's hydrate reads it again,
    and once read it can be persisted."""
    import src.tba.cache as tba_cache

    monkeypatch.setattr(tba_cache, "_gcs_disabled", lambda: False)
    monkeypatch.setattr(tba_cache, "_cache_dir", lambda: str(tmp_path))
    tba_cache._upload_archive("2027", tba_cache.pack_archive("2027", str(tmp_path)))
    reads = []
    real = tba_cache._download_archive

    def fails_once(name):
        reads.append(name)
        if len([n for n in reads if n == name]) == 1:
            raise state_objects.StaleRead("replaced at every try")
        return real(name)

    monkeypatch.setattr(tba_cache, "_download_archive", fails_once)
    tba_cache.hydrate(2027)
    assert "2027" in tba_cache._blocked
    tba_cache.hydrate(2027)
    assert reads.count("2027") == 2
    assert "2027" not in tba_cache._blocked
    tba_cache.hydrate(2027)
    assert reads.count("2027") == 2, "an archive read is read once a process"


# ------------------------------------------- the pipeline's callers (a)-(d)


def test_a_the_tick_after_a_full_cycle_loads_the_snapshot_just_written(bucket, monkeypatch, failures_seen):
    """The Tue 12-15 incident: the old snapshot (refused by the new code) was
    still cached when the tick read it, four minutes after the full cycle
    wrote the new one, and the tick started a second full rebuild."""
    import src.data.router as dr
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.google import storage
    from src.google.publish import Manifest

    older_then_newer(bucket, old_fingerprint(*season(1.0)))
    calls = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: calls.append(url))
    probed = []
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: probed.append([x.etag for x in t]) or False)
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda b=None: Manifest())
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    resp = TestClient(app).get("/v3/site/update_curr_year")
    assert resp.status_code == 200
    assert resp.json()["status"] == "skipped"
    assert calls == []
    assert probed == [["e2.0"]]
    assert not [s for s in failures_seen if s[2] == "snapshot-refused"]


def test_b_a_partial_cycle_resumes_from_the_newest_snapshot(bucket, monkeypatch):
    import src.data.main as data_main

    older_then_newer(bucket, snap.serialize(*season(1.0)))
    resumed = []
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "process_year", lambda *a, **k: resumed.append(marker_of(a[5])) or (a[4], a[5]))
    with failures.run("cycle-current", long=True):
        data_main.update_curr_year(partial=True, tba_partial=True)
    assert resumed == [2.0]


def test_c_refresh_teams_never_writes_an_older_snapshot_over_a_newer(bucket, monkeypatch):
    import src.data.main as data_main

    older_then_newer(bucket, snap.serialize(*season(1.0)))
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=True: [Team(team=254, name="New Name", active=True)])
    monkeypatch.setattr(data_main, "get_team_years_db", lambda: [])
    monkeypatch.setattr(data_main, "publish_team_artifacts", lambda *a: None)
    with failures.run("job-team-refresh", long=True):
        assert data_main.refresh_teams()["teams_updated"] == 1
    bucket.stale_unpinned = False
    objs, teams = snap.deserialize(bucket.blob(snap.snapshot_key(constants.CURR_YEAR)).download_as_bytes())
    assert marker_of(objs) == 2.0
    assert teams[0].name == "New Name"


def test_d_the_all_time_build_reads_the_newest_season_summary(bucket, monkeypatch):
    from src.site import records_publish

    monkeypatch.setattr(records_publish, "_read", {})
    key = "state/records/2025"
    bucket.put(key, zlib.compress(orjson.dumps({"v": "older"})))
    records_publish._put_summary(2025, zlib.compress(orjson.dumps({"v": "newer"})))
    bucket.stale_unpinned = True
    assert records_publish._summaries() == {2025: {"v": "newer"}}
    assert bucket.metadata[key]["cache_control"] == "no-store"
