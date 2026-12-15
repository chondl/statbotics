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
    seen_at_index = {}

    def check_order(key):
        if key == "manifest.bin":
            seen_at_index["gcs"] = gcs_manifest(bucket).blobs

    mirror.before_put.append(check_order)
    tp.trailing_publish(Y, make_source(), deepcopy(TEAMS))

    site = {n for n in bucket.objects if n.startswith("v2/") and "/parquet/" not in n}
    assert site
    for name in site:
        assert mirror.objects[name + ".bin"] == bucket.objects[name]
        assert mirror.metadata[name + ".bin"]["cache_control"] == storage.IMMUTABLE_CACHE
    assert not any("parquet" in k for k in mirror.objects)

    assert mirror.puts[-1] == "manifest.bin"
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

    result = storage.gc_versioned_blobs()

    assert result["deleted"] == 2 and result["team_parts_deleted"] == 1
    assert "v2/event/old.aaaaaaaaaaaa.bin" not in mirror.objects
    assert "v2/manifest/teams/0.oldoldoldold.bin" not in mirror.objects
    for key in referenced_parts:
        assert key + ".bin" in mirror.objects


def test_icon_files_reach_each_store_once(mirror):
    """The icon writer (contract 2.3) through the real site_store into the
    fake R2 mirror: one write to each store per changed file, key plus
    ``.bin`` in R2, the day cache in both, and nothing on a rewrite with the
    same icons. (tests/test_team_icons.py replaces mirror_put, so only this
    test shows the two units agree.)"""
    from src.google import icons
    from src.google.team_parts import TEAM_PART_STARTS

    bucket = FakeBucket()
    entries = {254: {"icon": "data:image/webp;base64,AA==", "white": False}}
    keys = [f"icons/2026/{s}" for s in TEAM_PART_STARTS]

    assert icons.write_icon_files(2026, entries, bucket) == keys
    assert bucket.uploads == keys
    assert mirror.puts == [k + ".bin" for k in keys]
    for k in keys:
        assert mirror.objects[k + ".bin"] == bucket.objects[k]
        assert mirror.metadata[k + ".bin"]["cache_control"] == "public, max-age=86400"
        assert bucket.metadata[k]["cache_control"] == "public, max-age=86400"

    assert icons.write_icon_files(2026, entries, bucket) == []
    assert len(bucket.uploads) == len(keys) and len(mirror.puts) == len(keys)
