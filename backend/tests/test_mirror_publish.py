"""Every site-read object reaches the R2 mirror where it is written to
Google's storage; the R2 index is written last; a failed mirror write ends
the publish before either index (amendment A2)."""

import gzip
import json
import zlib
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

import src.google.parquet as parquet
import src.google.snapshot as snapshot
import src.google.storage as storage
import src.google.trailing_publish as tp
from src import failures
from src.google import site_store, year_epoch
from src.google.publish import MANIFEST_OBJECT, Manifest
from tests.fake_gcs import FakeBucket
from tests.test_trailing_cycle import TEAMS, Y, make_source


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    for module in (storage, parquet, snapshot):
        monkeypatch.setattr(module, "_bucket", lambda: b)
    return b


def gcs_manifest(bucket):
    return Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))


def r2_index(mirror):
    return json.loads(zlib.decompress(mirror.objects["manifest.bin"]))


def test_trailing_publish_mirrors_site_objects_then_index(bucket, mirror, trailing_open):
    """No reader meets a name before its file: when ``manifest.bin`` is put, every
    file it names (each versioned file and each team part file) is already in R2;
    the live copies follow the index, each a copy of the version the new index
    names, and the copy record follows them, naming only copies already made
    with those bytes. Between the index and a copy, a page reading the live copy
    reads the previous publish's (the design's Choice 3); the index never names
    a live copy."""
    seen_at_index = {}
    seen_at_record = {}

    def check_order(key):
        if key == "manifest.bin":
            seen_at_index["gcs"] = gcs_manifest(bucket).blobs
            seen_at_index["mirror"] = set(mirror.objects)
        if key == site_store.RECORD_KEY:
            seen_at_record["index"] = "manifest.bin" in mirror.puts
            seen_at_record["mirror"] = dict(mirror.objects)

    mirror.before_put.append(check_order)
    tp.trailing_publish(Y, make_source(), deepcopy(TEAMS))

    site = {n for n in bucket.objects if n.startswith("v2/") and "/parquet/" not in n}
    assert site
    for name in site:
        assert mirror.objects[name + ".bin"] == bucket.objects[name]
        assert mirror.metadata[name + ".bin"]["cache_control"] == storage.IMMUTABLE_CACHE
    assert not any("parquet" in k for k in mirror.objects)

    m = gcs_manifest(bucket)
    # The Google index was committed before manifest.bin was written.
    assert seen_at_index["gcs"] == m.blobs
    index = r2_index(mirror)
    assert index["schema"] == 2
    assert set(index["blobs"]) == {
        k for k in m.blobs if not k.startswith("parquet/") and not k.startswith("team/")
    }
    in_parts = {}
    for key in index["team_parts"].values():
        in_parts.update(json.loads(zlib.decompress(mirror.objects[key + ".bin"]))["blobs"])
    assert in_parts == {k: v for k, v in m.blobs.items() if k.startswith("team/")}
    # Every name the index and its part files carry was in R2 before the index.
    named = set(index["blobs"].values()) | set(index["team_parts"].values()) | set(in_parts.values())
    assert {site_store.r2_key(k) for k in named} <= seen_at_index["mirror"]
    # Only the live copies and their record follow the index.
    after = mirror.puts[mirror.puts.index("manifest.bin") + 1:]
    assert all(k.startswith(site_store.LIVE_PREFIX) for k in after)
    # The trailing season's season figures file is in the live set at all times.
    assert site_store.live_key(f"season_figures/{Y}") in after
    # The record follows the index and every copy, and names each copy's bytes.
    assert seen_at_record["index"]
    assert after[-1] == site_store.RECORD_KEY
    record, _ = site_store._read_record(site_store._backend())
    assert record is not None and record.copies
    for path, version in record.copies.items():
        assert version == m.blobs[path]
        copy = seen_at_record["mirror"][site_store.live_key(path)]
        assert copy == seen_at_record["mirror"][site_store.r2_key(version)]
    # Google's manifest.json stays schema 1 with the full blobs map (A1).
    assert json.loads(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))["schema"] == 1


def test_failed_mirror_write_writes_neither_index(bucket, mirror, trailing_open):
    def boom(key):
        if key.startswith(f"v2/event/{Y}casj"):
            raise OSError("R2 unavailable")

    mirror.before_put.append(boom)
    with pytest.raises(site_store.MirrorWriteError):
        with failures.run("cycle-trailing", long=True):
            tp.trailing_publish(Y, make_source(), deepcopy(TEAMS))
    assert MANIFEST_OBJECT not in bucket.objects
    assert "manifest.bin" not in mirror.objects
    # Recorded with the file's path (F1.1).
    assert ("cycle-trailing", "fail", "write-failed", f"event/{Y}casj") in failures.OBSERVED


def test_past_year_publish_mirrors_hist_objects(bucket, mirror):
    rendered = {f"event/{Y - 3}casj": b"one", f"events/{Y - 3}": b"two"}
    year_epoch.publish_past_year(Y - 3, rendered)
    hist = [n for n in bucket.objects if n.startswith("hist/")]
    assert len(hist) == 2
    for name in hist:
        assert mirror.objects[name + ".bin"] == bucket.objects[name]
        assert mirror.metadata[name + ".bin"]["cache_control"] == storage.IMMUTABLE_CACHE


def test_gc_deletes_mirror_copies_and_unreferenced_parts(bucket, mirror, trailing_open):
    tp.trailing_publish(Y, make_source(), deepcopy(TEAMS))
    referenced_parts = set(r2_index(mirror)["team_parts"].values())

    old = datetime.now(timezone.utc) - timedelta(hours=100)
    for name in ("v2/event/old.aaaaaaaaaaaa", "v2/parquet/old.parquet.bbbbbbbbbbbb"):
        bucket.put(name, b"stale")
        bucket.created[name] = old
        if "parquet" not in name:
            site_store.mirror_put(name, b"stale", storage.IMMUTABLE_CACHE)
    site_store.mirror_put("v2/manifest/teams/0.oldoldoldold", b"p", storage.IMMUTABLE_CACHE)
    mirror.created["v2/manifest/teams/0.oldoldoldold.bin"] = old

    first = datetime.now(timezone.utc)
    assert storage.gc_versioned_blobs(now=first)["deleted"] == 0
    result = storage.gc_versioned_blobs(now=first + storage.BLOB_GRACE)

    assert result["deleted"] == 2 and result["team_parts_deleted"] == 1
    assert "v2/event/old.aaaaaaaaaaaa.bin" not in mirror.objects
    assert "v2/manifest/teams/0.oldoldoldold.bin" not in mirror.objects
    for key in referenced_parts:
        assert key + ".bin" in mirror.objects
