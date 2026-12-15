"""The blob collection's grace counts from when the index stopped naming a
file, not from when the file was written.

Tue 12-15: the collection deleted, by their creation time, files the index had
named for days; a file replaced minutes before a run could go while
Cloudflare's copy of the index, or a page holding it, still named it. The
collection now keeps, in its record ``state/blob_collection``, the first run
that saw each file unnamed, and deletes a file only once that run is
BLOB_GRACE old."""

import gzip
import re
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import orjson
import pytest
from google.api_core.exceptions import ServiceUnavailable

import src.google.storage as storage
from src import failures
from src.constants import HIST_EPOCH
from src.google import site_store
from src.google.publish import MANIFEST_OBJECT, Manifest
from src.google.team_parts import build_r2_index
from tests.fake_gcs import FakeBucket

REPO = Path(__file__).resolve().parents[2]
WRITTEN = datetime(2027, 3, 1, tzinfo=timezone.utc)
GRACE = storage.BLOB_GRACE
OLD = "v2/event/2027casj.aaaaaaaaaaaa"
NEW = "v2/event/2027casj.bbbbbbbbbbbb"


@pytest.fixture
def bucket(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


def name(bucket, blobs):
    """The index (manifest.json) names exactly ``blobs``."""
    manifest = Manifest(hist_epoch=HIST_EPOCH, blobs=dict(blobs))
    bucket.put(
        MANIFEST_OBJECT,
        gzip.compress(manifest.to_json().encode("utf-8")),
        cache_control=storage.MANIFEST_CACHE,
        content_encoding="gzip",
    )
    return manifest


def write(bucket, key, at, data=b"x"):
    """A versioned file in Google's storage and R2, written at ``at``."""
    bucket.put(key, data)
    bucket.created[key] = at
    site_store.mirror_put(key, data, storage.IMMUTABLE_CACHE)


def collect(now, **kw):
    with failures.run("job-blob-collection", long=True):
        return storage.gc_versioned_blobs(now=now, **kw)


def present(bucket, mirror, key):
    return key in bucket.objects and key + ".bin" in mirror.objects


def test_a_file_named_for_a_week_and_replaced_just_before_a_run_stays_for_the_grace(bucket, mirror):
    write(bucket, OLD, WRITTEN)
    name(bucket, {"event/2027casj": OLD})
    replaced = WRITTEN + timedelta(days=7)
    write(bucket, NEW, replaced)
    name(bucket, {"event/2027casj": NEW})

    first_run = replaced + timedelta(minutes=5)
    assert collect(first_run)["deleted"] == 0
    assert collect(first_run + GRACE - timedelta(seconds=1))["deleted"] == 0
    assert present(bucket, mirror, OLD)

    assert collect(first_run + GRACE)["deleted"] == 1
    assert OLD not in bucket.objects and OLD + ".bin" not in mirror.objects
    assert present(bucket, mirror, NEW)


def test_a_file_the_index_names_is_never_deleted(bucket, mirror):
    write(bucket, OLD, WRITTEN)
    name(bucket, {"event/2027casj": OLD})
    for days in (0, 3, 30, 1000):
        assert collect(WRITTEN + timedelta(days=days))["deleted"] == 0
    assert present(bucket, mirror, OLD)


def test_a_file_written_and_never_named_is_collected_after_the_grace(bucket, mirror):
    """A publish that wrote its files and failed before the index."""
    name(bucket, {})
    write(bucket, OLD, WRITTEN)
    assert collect(WRITTEN + timedelta(minutes=1))["deleted"] == 0
    assert collect(WRITTEN + timedelta(minutes=1) + GRACE)["deleted"] == 1
    assert OLD not in bucket.objects


def test_a_file_named_again_between_two_runs_starts_its_grace_again(bucket, mirror):
    """Seen unnamed, then named again (its bytes came back, so it was written
    again), then unnamed again just before the next run: its grace counts
    from that run, not from the first one."""
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    first = WRITTEN + timedelta(hours=1)
    assert collect(first)["deleted"] == 0

    write(bucket, OLD, first + GRACE)  # named again: a publish writes it again
    name(bucket, {"event/2027casj": OLD})
    name(bucket, {})  # and replaced before the next run
    second = first + GRACE + timedelta(minutes=5)
    assert collect(second)["deleted"] == 0
    assert collect(second + GRACE - timedelta(seconds=1))["deleted"] == 0
    assert collect(second + GRACE)["deleted"] == 1


def test_a_file_written_again_during_the_run_is_not_deleted(bucket, mirror):
    """A publish names an old file again while the collection runs: it writes
    the file again (a new generation) before its index, and the collection
    deletes only the generation it listed."""
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    assert collect(WRITTEN + timedelta(hours=1))["deleted"] == 0

    def publish_meanwhile(blob):
        if blob.name == storage.COLLECTION_RECORD:
            bucket.put(OLD, b"x")

    bucket.before_upload.append(publish_meanwhile)
    result = collect(WRITTEN + timedelta(hours=1) + GRACE)
    assert result["deleted"] == 0
    assert present(bucket, mirror, OLD)


def test_r2_team_parts_follow_the_same_rule(bucket, mirror):
    manifest = name(bucket, {"team/254": "v2/team/254.cccccccccccc"})
    _, parts = build_r2_index(manifest)
    for key in parts:
        site_store.mirror_put(key, b"p", storage.IMMUTABLE_CACHE)
        mirror.created[key + ".bin"] = WRITTEN
    old_part = "v2/manifest/teams/0.oldoldoldold"
    site_store.mirror_put(old_part, b"p", storage.IMMUTABLE_CACHE)
    mirror.created[old_part + ".bin"] = WRITTEN

    first = WRITTEN + timedelta(days=7)
    assert collect(first)["team_parts_deleted"] == 0
    assert collect(first + GRACE - timedelta(seconds=1))["team_parts_deleted"] == 0
    assert collect(first + GRACE)["team_parts_deleted"] == 1
    assert old_part + ".bin" not in mirror.objects
    assert all(key + ".bin" in mirror.objects for key in parts)


def test_without_a_record_a_run_deletes_nothing_and_starts_the_clock(bucket, mirror, failures_seen):
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    now = WRITTEN + timedelta(days=30)
    assert storage.COLLECTION_RECORD not in bucket.objects
    assert collect(now)["deleted"] == 0
    assert present(bucket, mirror, OLD)
    assert storage.COLLECTION_RECORD in bucket.objects
    assert collect(now + GRACE)["deleted"] == 1


def test_an_unreadable_record_deletes_nothing_is_a_failure_and_starts_the_clock_again(
    bucket, mirror, failures_seen
):
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    now = WRITTEN + timedelta(days=30)
    assert collect(now)["deleted"] == 0
    bucket.put(storage.COLLECTION_RECORD, b"not a record")

    with pytest.raises(Exception):
        collect(now + 2 * GRACE)
    assert present(bucket, mirror, OLD)
    assert ("job-blob-collection", "fail", "read-failed", storage.COLLECTION_RECORD) in failures_seen

    # The clock started again at the next run, never "delete everything".
    later = now + 3 * GRACE
    assert collect(later)["deleted"] == 0
    assert collect(later + GRACE)["deleted"] == 1


def test_a_record_that_cannot_be_read_deletes_nothing_and_is_a_failure(bucket, mirror, failures_seen):
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    now = WRITTEN + timedelta(days=30)
    assert collect(now)["deleted"] == 0

    def unavailable(blob):
        if blob.name == storage.COLLECTION_RECORD:
            raise ServiceUnavailable("transient")

    bucket.before_download.append(unavailable)
    with pytest.raises(ServiceUnavailable):
        collect(now + GRACE)
    assert present(bucket, mirror, OLD)
    assert ("job-blob-collection", "fail", "read-failed", storage.COLLECTION_RECORD) in failures_seen

    bucket.before_download.clear()
    assert collect(now + GRACE)["deleted"] == 1


def test_two_collections_at_once_delete_once_and_keep_the_record_whole(bucket, mirror, failures_seen):
    """The second run's record write loses to the first's (a conditional
    write): it deletes nothing, and the record is the first run's."""
    write(bucket, OLD, WRITTEN)
    write(bucket, NEW, WRITTEN)
    name(bucket, {})
    now = WRITTEN + timedelta(days=1)
    assert collect(now)["deleted"] == 0
    later = now + GRACE

    def first_run_writes_first(blob):
        if blob.name == storage.COLLECTION_RECORD:
            bucket.before_upload.clear()
            with failures.run("job-blob-collection", long=True):
                assert storage.gc_versioned_blobs(now=later)["deleted"] == 2

    bucket.before_upload.append(first_run_writes_first)
    with pytest.raises(Exception):
        collect(later)
    assert ("job-blob-collection", "fail", "write-failed", storage.COLLECTION_RECORD) in failures_seen
    assert OLD not in bucket.objects and NEW not in bucket.objects
    body = orjson.loads(zlib.decompress(bucket.objects[storage.COLLECTION_RECORD]))
    assert body["unnamed"] == {}


def test_a_dry_run_writes_no_record_and_deletes_nothing(bucket, mirror):
    write(bucket, OLD, WRITTEN)
    name(bucket, {})
    now = WRITTEN + timedelta(days=1)
    assert collect(now)["deleted"] == 0
    result = collect(now + GRACE, dry_run=True)
    assert result["deleted"] == 1 and result["dry_run"]
    assert present(bucket, mirror, OLD)
    assert collect(now + GRACE)["deleted"] == 1


def test_the_grace_covers_every_copy_of_the_index(bucket, mirror):
    """The grace outlasts Cloudflare's copy of manifest.bin (the max-age it is
    written with), a browser's own copy (the zone's Browser Cache TTL, which
    the pages' fake data address serves for the index) and the page reader's
    copy in memory, twice over; read from where each is set, so they cannot
    drift apart."""
    name(bucket, {})
    storage.update_manifest(lambda m: None, bucket)
    edge = int(mirror.metadata["manifest.bin"]["cache_control"].split("max-age=")[1])
    fake_data = (REPO / "frontend/tests/pages/fakeData.mjs").read_text()
    browser = int(re.search(r'index: "public, max-age=(\d+)"', fake_data).group(1))
    reader = (REPO / "frontend/src/api/core/reader.ts").read_text()
    reader_s = int(re.search(r"INDEX_TTL_MS = (\d+) \* 1000;", reader).group(1))
    assert GRACE >= timedelta(seconds=2 * (edge + max(browser, reader_s)))
