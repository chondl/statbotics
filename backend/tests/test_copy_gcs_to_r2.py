"""The one-time copy from Google's storage to R2: site objects only, the
index last, resumable and safe to rerun."""

import gzip
import hashlib
import importlib.util
import json
import zlib
from pathlib import Path

import pytest

from src.google.publish import MANIFEST_OBJECT, Manifest
from tests.fake_gcs import FakeBucket

_path = Path(__file__).parent.parent / "scripts" / "copy_gcs_to_r2.py"
_spec = importlib.util.spec_from_file_location("copy_gcs_to_r2", _path)
copy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(copy)


class Dest:
    def __init__(self):
        self.objects = {}
        self.cache = {}
        self.puts = []
        self.fail = set()

    def existing(self):
        return {k: hashlib.md5(v).hexdigest() for k, v in self.objects.items()}

    def put(self, key, data, cache_control):
        if key in self.fail:
            raise OSError("boom")
        self.objects[key] = data
        self.cache[key] = cache_control
        self.puts.append(key)


@pytest.fixture
def source():
    b = FakeBucket()
    b.put("v2/event/2026casj.aaaaaaaaaaaa", b"e", cache_control=copy.IMMUTABLE_CACHE)
    b.put("v2/team/254.bbbbbbbbbbbb", b"t")
    b.put("v2/parquet/2026/matches.parquet.cccccccccccc", b"pq")
    b.put("hist/2/event/2019casj", b"h", cache_control=copy.IMMUTABLE_CACHE)
    b.put("home/live", b"live", cache_control="public, max-age=60")
    b.put("teams/all", b"legacy")
    b.put("tba-cache/x", b"private")
    m = Manifest(blobs={
        "event/2026casj": "v2/event/2026casj.aaaaaaaaaaaa",
        "team/254": "v2/team/254.bbbbbbbbbbbb",
        "parquet/2026/matches.parquet": "v2/parquet/2026/matches.parquet.cccccccccccc",
    })
    b.put(MANIFEST_OBJECT, gzip.compress(m.to_json().encode()))
    return b


def test_copies_site_objects_then_the_index(source):
    dest = Dest()
    result = copy.copy_all(source, dest, workers=4)
    assert result == {"listed": 5, "copied": 4, "failed": 0, "index": True}
    assert set(k for k in dest.objects if not k.startswith(("v2/manifest/", "manifest"))) == {
        "v2/event/2026casj.aaaaaaaaaaaa.bin",
        "v2/team/254.bbbbbbbbbbbb.bin",
        "hist/2/event/2019casj.bin",
        "home/live.bin",
    }
    assert dest.cache["home/live.bin"] == "public, max-age=60"
    assert dest.cache["v2/team/254.bbbbbbbbbbbb.bin"] == copy.IMMUTABLE_CACHE
    assert dest.puts[-1] == "manifest.bin"
    index = json.loads(zlib.decompress(dest.objects["manifest.bin"]))
    assert index["blobs"] == {"event/2026casj": "v2/event/2026casj.aaaaaaaaaaaa"}
    part = json.loads(zlib.decompress(dest.objects[index["team_parts"]["0"] + ".bin"]))
    assert part["blobs"] == {"team/254": "v2/team/254.bbbbbbbbbbbb"}


def test_rerun_copies_only_what_is_missing_or_changed(source):
    dest = Dest()
    copy.copy_all(source, dest, workers=4)
    dest.puts.clear()
    source.put("home/live", b"newer", cache_control="public, max-age=60")
    copy.copy_all(source, dest, workers=4)
    copied = [k for k in dest.puts if not k.startswith(("v2/manifest/", "manifest"))]
    assert copied == ["home/live.bin"]


def test_a_failed_copy_leaves_the_index_unwritten(source):
    dest = Dest()
    dest.fail.add("hist/2/event/2019casj.bin")
    result = copy.copy_all(source, dest, workers=4)
    assert result["failed"] == 1 and result["index"] is False
    assert "manifest.bin" not in dest.objects
    dest.fail.clear()
    assert copy.copy_all(source, dest, workers=4)["index"] is True


def test_dry_run_writes_nothing(source):
    dest = Dest()
    result = copy.copy_all(source, dest, workers=4, dry_run=True)
    assert result["copied"] == 0 and dest.objects == {}


def test_copies_icon_files_with_the_day_cache():
    """Icon files as the icon writer leaves them in Google's storage, and one
    stored without a header, reach R2 under key plus .bin with a day's cache."""
    from src.google import icons

    source = FakeBucket()
    for start, data in icons.build_parts(2026, {254: {"icon": "data:image/webp;base64,AA==", "white": False}}).items():
        source.put(icons.icon_key(2026, start), data, cache_control=icons.ICON_CACHE)
    source.put("icons/2025/0", b"older")
    dest = Dest()
    result = copy.copy_all(source, dest, workers=2)
    assert result["failed"] == 0
    icon_keys = {k for k in dest.objects if k.startswith("icons/")}
    assert "icons/2026/0.bin" in icon_keys and "icons/2025/0.bin" in icon_keys
    assert len(icon_keys) == len(icons.TEAM_PART_STARTS) + 1
    assert dest.objects["icons/2026/0.bin"] == source.objects["icons/2026/0"]
    assert {dest.cache[k] for k in icon_keys} == {icons.ICON_CACHE}


def test_missing_variable_is_named(monkeypatch):
    for var in copy.R2_VARS:
        monkeypatch.setenv(var, "x")
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY")
    with pytest.raises(SystemExit, match="R2_SECRET_ACCESS_KEY"):
        copy.r2_env()
