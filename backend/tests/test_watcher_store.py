"""The watcher's store on the private R2 bucket (src/watcher/store.py, over
src/google/state_objects.py's R2 section), the row store's records kept there when
ROW_STORE_RECORDS is r2 (src/row_store/record.py), and the copy of the past seasons' team
years (src/watcher/seed_copy.py). Against site_store.PRIVATE_FAKE, whose conditional puts
answer as R2's If-Match and If-None-Match: * do."""

import io
import json
import os

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import src.constants as constants
from src import failures, settings
from src.google import site_store, storage
from src.google.publish import Manifest
from src.row_store import record
from src.watcher import seed_copy, store
from tests.fake_gcs import FakeBucket

KEY = "watcher/2027/published.json"


def _fails(seen, kind):
    return [s[3] for s in seen if s[1] == "fail" and s[2] == kind]


def _answer_for(monkeypatch, key, answer):
    """The private bucket answers reads of ``key`` with ``answer()``; every other key (the
    failure record's among them) as before."""
    bucket = site_store.PRIVATE_FAKE
    real = bucket.get_tagged
    monkeypatch.setattr(bucket, "get_tagged", lambda k: answer() if k == key else real(k))


def _no_answer():
    raise ConnectionError("no answer")


# --- the store's guarantees ----------------------------------------------------------


def test_never_older_copy(monkeypatch, failures_seen):
    first = store.write(KEY, b"one", None)
    second = store.write(KEY, b"two", first)
    assert store.read(KEY) == store.Stored(b"two", second)
    # The bucket answers with the copy this process wrote over: an older copy, never used.
    _answer_for(monkeypatch, KEY, lambda: (b"one", first))
    with failures.run("job-reprocess"):
        with pytest.raises(store.StoreFailed):
            store.read(KEY)
    assert _fails(failures_seen, "read-failed") == [KEY]


def test_a_copy_written_again_is_not_older(failures_seen):
    # The same bytes written back (a ledger that owed nothing, then something, then nothing
    # again) are the newest copy, not an older one.
    a = store.write(KEY, b"empty", None)
    b = store.write(KEY, b"owed", a)
    assert store.write(KEY, b"empty", b) == a
    assert store.read(KEY) == store.Stored(b"empty", a)


def test_keys_written_once_hold_nothing(failures_seen):
    """A key written once (a journal part each cycle) leaves nothing held: only a key
    written over holds the ETags it replaced."""
    from src.google import state_objects

    for n in range(3):
        store.write(f"watcher/2027/journal/seen/{n}.jsonl", b"line", None)
    assert state_objects._replaced_r2 == {}


def test_conflict_fails(failures_seen):
    first = store.write(KEY, b"one", None)
    # Absent only: the key exists.
    with pytest.raises(store.StoreConflict):
        store.write(KEY, b"two", None)
    second = store.write(KEY, b"two", first)
    # Conditional on a copy that is no longer live.
    with pytest.raises(store.StoreConflict):
        store.write(KEY, b"three", first)
    assert store.read(KEY) == store.Stored(b"two", second)
    # A conflict is not a store failure: the caller names it.
    assert _fails(failures_seen, "write-failed") == []


def test_failure_recorded_with_key(monkeypatch, failures_seen):
    def refuse(key):
        if key == KEY:
            _no_answer()

    site_store.PRIVATE_FAKE.before_put.append(refuse)
    with failures.run("job-reprocess"):
        with pytest.raises(store.StoreFailed) as written:
            store.write(KEY, b"one", None)
    assert written.value.key == KEY
    _answer_for(monkeypatch, KEY, _no_answer)
    with failures.run("job-reprocess"):
        with pytest.raises(store.StoreFailed):
            store.read(KEY)
    assert _fails(failures_seen, "write-failed") == [KEY]
    assert _fails(failures_seen, "read-failed") == [KEY]


def test_the_etag_returned_is_the_buckets(failures_seen):
    etag = store.write(KEY, b"{}", None)
    assert etag == site_store.PRIVATE_FAKE.etag(KEY)
    assert site_store.PRIVATE_FAKE.metadata[KEY]["cache_control"] == "no-store"


# --- the row store's records, chosen per process -------------------------------------


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


@pytest.fixture
def in_r2(monkeypatch):
    monkeypatch.setenv("ROW_STORE_RECORDS", "r2")


def test_records_follow_the_setting(gcs, in_r2):
    record.update_record("main", "events", 2027, 1, {"2027casj": "h1"}, held=record.Held({}, {}))
    record.write_owed("main", {"2027": {"since": 1, "rows": 2, "changed": 2, "changed_since": 1}})
    key = record.record_key("main", "events", 2027)
    assert json.loads(site_store.PRIVATE_FAKE.objects[key])["rows"] == {"2027casj": "h1"}
    assert "state/row_store/main/owed.json" in site_store.PRIVATE_FAKE.objects
    assert gcs.objects == {}
    # Read back from R2, by a process that holds nothing.
    record.release_all("main")
    assert record.read_record("main", "events", 2027) == {"2027casj": "h1"}
    assert record.read_owed("main")["2027"]["rows"] == 2


def test_records_stay_in_google_without_the_setting(gcs):
    record.update_record("main", "events", 2027, 1, {"2027casj": "h1"}, held=record.Held({}, {}))
    assert record.record_key("main", "events", 2027) in gcs.objects
    assert site_store.PRIVATE_FAKE.objects == {}


def test_records_in_r2_written_over_by_another_are_lease_lost(gcs, in_r2, failures_seen):
    key = record.record_key("main", "events", 2027)
    held = record.read_held("main", "events", 2027)
    record.update_record("main", "events", 2027, 1, {"2027casj": "h1"}, held=held)
    # Another watcher writes the record.
    theirs = json.dumps({"schema": 1, "publish": 9, "rows": {"2027casj": "h9"}}).encode()
    store.write(key, theirs, site_store.PRIVATE_FAKE.etag(key))
    held = record.read_held("main", "events", 2027)
    with failures.run("job-reprocess"):
        with pytest.raises(record.LeaseLost) as lost:
            record.update_record("main", "events", 2027, 2, {"2027casj": "h2"}, held=held)
    assert lost.value.key == key
    # Not applied again over theirs, and not a row store failure.
    assert site_store.PRIVATE_FAKE.objects[key] == theirs
    assert not isinstance(lost.value, record.RecordUnavailable)
    assert _fails(failures_seen, "write-failed") == []


def test_records_in_r2_absent_then_written_elsewhere_are_lease_lost(gcs, in_r2):
    # Read absent, then another process creates it: this process's write is refused.
    assert record.read_owed("main") == {}
    store.write(record.owed_key("main"), b'{"schema":1,"owed":{}}', None)
    with pytest.raises(record.LeaseLost):
        record.write_owed("main", {})


def test_records_in_r2_failing_read_is_unavailable(gcs, in_r2, monkeypatch, failures_seen):
    _answer_for(monkeypatch, record.record_key("main", "events", 2027), _no_answer)
    with failures.run("job-reprocess"):
        with pytest.raises(record.RecordUnavailable):
            record.read_record("main", "events", 2027)
    assert _fails(failures_seen, "read-failed") == [record.record_key("main", "events", 2027)]


# --- the copy of the past seasons' team years -----------------------------------------


def _season(base, year, teams, extra=None):
    cols = {"year": [year] * len(teams), "team": teams}
    if extra:
        cols.update(extra)
    os.makedirs(os.path.join(base, "parquet", str(year)), exist_ok=True)
    pq.write_table(pa.table(cols), os.path.join(base, "parquet", str(year), "team_years.parquet"))


@pytest.fixture
def tables(tmp_path, monkeypatch):
    from src.db_duckdb import main as db_duckdb

    monkeypatch.setattr(constants, "CURR_YEAR", 2006)
    base = str(tmp_path)
    monkeypatch.setattr(db_duckdb, "snapshot", lambda: (base, 1))
    _season(base, 2002, [1, 2])
    _season(base, 2003, [1, 3], {"epa": [1.5, 2.5]})
    _season(base, 2004, [4])
    _season(base, 2005, [5])  # the trailing season the index names: the watcher computes it
    return base


# The index the copy is made from: it names 2005 as the trailing season.
INDEX = Manifest(trailing_year=2005)


def test_seed_copy_writes_each_past_season_and_all_of_them(tables, failures_seen):
    assert seed_copy.copy_past_seasons(INDEX) == {"written": 4, "unchanged": 0}
    bucket = site_store.PRIVATE_FAKE
    for year in (2002, 2003, 2004):
        with open(os.path.join(tables, "parquet", str(year), "team_years.parquet"), "rb") as f:
            assert bucket.objects[seed_copy.seed_key(year)] == f.read()
    assert seed_copy.seed_key(2005) not in bucket.objects
    past = pq.read_table(io.BytesIO(bucket.objects[seed_copy.PAST_KEY])).to_pylist()
    assert [(r["year"], r["team"], r["epa"]) for r in past] == [
        (2002, 1, None), (2002, 2, None), (2003, 1, 1.5), (2003, 3, 2.5), (2004, 4, None)
    ]


def test_seed_copy_again_keeps_each_etag_and_rewrites_a_changed_season(tables, failures_seen):
    seed_copy.copy_past_seasons(INDEX)
    bucket = site_store.PRIVATE_FAKE
    before = {k: bucket.etag(k) for k in bucket.objects}
    puts = len(bucket.puts)
    assert seed_copy.copy_past_seasons(INDEX) == {"written": 0, "unchanged": 4}
    assert len(bucket.puts) == puts
    _season(tables, 2004, [4, 6])
    assert seed_copy.copy_past_seasons(INDEX) == {"written": 2, "unchanged": 2}
    after = {k: bucket.etag(k) for k in bucket.objects}
    changed = {k for k in after if after[k] != before[k]}
    assert changed == {seed_copy.seed_key(2004), seed_copy.PAST_KEY}


def test_seed_copy_stops_on_a_season_without_team_years(tables, failures_seen):
    os.remove(os.path.join(tables, "parquet", "2003", "team_years.parquet"))
    with failures.run("job-reprocess"):
        with pytest.raises(seed_copy.SeedTableMissing):
            seed_copy.copy_past_seasons(INDEX)
    assert _fails(failures_seen, "read-failed") == ["parquet/2003/team_years.parquet"]
    assert seed_copy.PAST_KEY not in site_store.PRIVATE_FAKE.objects


def test_seed_copy_conflict_is_recorded(tables, monkeypatch, failures_seen):
    # Another copy lands between this copy's read and its write.
    real_read = store.read

    def read_then_another_writes(key):
        live = real_read(key)
        site_store.PRIVATE_FAKE.objects[key] = b"another copy"
        return live

    monkeypatch.setattr(store, "read", read_then_another_writes)
    with failures.run("job-reprocess"):
        with pytest.raises(store.StoreConflict):
            seed_copy.copy_past_seasons(INDEX)
    assert _fails(failures_seen, "write-failed") == [seed_copy.seed_key(2002)]


def test_records_store_setting_is_read_where_used(monkeypatch):
    monkeypatch.setenv("ROW_STORE_RECORDS", "gcs")
    with pytest.raises(settings.BadSetting, match="ROW_STORE_RECORDS"):
        record.read_record("main", "events", 2027)
