"""The R2 mirror (amendment A2): modes, the S3 calls, the index order, fixed
files and team-part garbage collection."""

import json
import zlib
from datetime import datetime, timedelta, timezone

import pytest

import src.google.storage as storage
from src.google import site_store
from src.google.publish import Manifest
from tests.fake_gcs import FakeBucket


def decode(data):
    return json.loads(zlib.decompress(data))


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def set_r2_env(monkeypatch):
    for var, value in zip(site_store.R2_VARS, ("acct123", "kid", "secret", "statbotics-site")):
        monkeypatch.setenv(var, value)


def test_modes(monkeypatch):
    assert site_store.mirror_mode() == "fake"
    monkeypatch.setattr(site_store, "PROD", True)
    assert site_store.mirror_mode() == "off"
    set_r2_env(monkeypatch)
    monkeypatch.delenv("R2_BUCKET")
    assert site_store.mirror_mode() == "off"
    monkeypatch.setenv("R2_BUCKET", "statbotics-site")
    assert site_store.mirror_mode() == "r2"


def test_a_job_refuses_to_run_with_the_mirror_off_while_the_service_has_it_on(monkeypatch):
    monkeypatch.setattr(site_store, "PROD", True)
    set_r2_env(monkeypatch)
    monkeypatch.delenv("R2_ACCOUNT_ID")
    monkeypatch.delenv("R2_SECRET_ACCESS_KEY")
    site_store.require_service_mirror_mode()  # no service mode given: no check
    monkeypatch.setenv("SERVICE_R2_MIRROR", "r2")
    with pytest.raises(site_store.MirrorSettingsError) as e:
        site_store.require_service_mirror_mode()
    assert "R2_ACCOUNT_ID, R2_SECRET_ACCESS_KEY" in str(e.value)
    set_r2_env(monkeypatch)
    site_store.require_service_mirror_mode()
    monkeypatch.setenv("SERVICE_R2_MIRROR", "off")
    monkeypatch.delenv("R2_BUCKET")
    site_store.require_service_mirror_mode()


def test_the_reprocess_job_checks_the_mirror_before_any_work(monkeypatch):
    import src.data.main as dm

    ran = []
    monkeypatch.setattr(dm, "process_year", lambda *a, **k: ran.append("process_year"))
    monkeypatch.setattr(dm, "update_trailing_year", lambda *a, **k: ran.append("trailing"))
    monkeypatch.setattr(site_store, "PROD", True)
    monkeypatch.setenv("SERVICE_R2_MIRROR", "r2")
    with pytest.raises(site_store.MirrorSettingsError, match="R2_ACCOUNT_ID"):
        dm.reprocess_year(2020)
    assert ran == []


def test_off_mode_is_a_no_op(monkeypatch, mirror):
    monkeypatch.setattr(site_store, "PROD", True)
    site_store.mirror_put("v2/a.1", b"x", site_store.IMMUTABLE_CACHE)
    site_store.mirror_delete(["v2/a.1"])
    site_store.publish_index(Manifest())
    assert mirror.objects == {} and mirror.puts == []


def test_the_private_bucket_is_the_private_fake_in_tests(private, mirror):
    assert site_store.private() is private is site_store.PRIVATE_FAKE
    assert private is not mirror
    private.put("failures/tick.json", b"{}", site_store.PRIVATE_CACHE, "application/json",
                if_none_match=True)
    with pytest.raises(site_store.RecordConflict):
        private.put("failures/tick.json", b"{}", site_store.PRIVATE_CACHE, if_none_match=True)
    assert private.metadata["failures/tick.json"]["cache_control"] == "private, max-age=0"
    assert mirror.objects == {}


def test_the_private_fake_is_empty_at_every_test(private):
    assert private.objects == {}


def test_the_private_bucket_in_production_is_r2_on_its_own_bucket(monkeypatch):
    import boto3

    set_r2_env(monkeypatch)
    monkeypatch.setenv("PROD", "True")
    monkeypatch.setenv("R2_PRIVATE_BUCKET", "statbotics-private")
    monkeypatch.setattr(boto3, "client", lambda service, **kw: StubS3())
    monkeypatch.setattr(site_store, "_private_r2", None)
    client = site_store.private()
    assert isinstance(client, site_store.R2Mirror)
    assert client.bucket == "statbotics-private"


def test_put_appends_bin_and_records_headers(mirror):
    site_store.mirror_put("v2/event/2026casj.3f9a0c1b2d4e", b"abc", site_store.IMMUTABLE_CACHE)
    key = "v2/event/2026casj.3f9a0c1b2d4e.bin"
    assert mirror.objects[key] == b"abc"
    assert mirror.metadata[key] == {
        "cache_control": site_store.IMMUTABLE_CACHE,
        "content_type": "application/octet-stream",
    }
    site_store.mirror_delete(["v2/event/2026casj.3f9a0c1b2d4e"])
    assert key not in mirror.objects


def test_failed_put_raises(mirror):
    def boom(key):
        raise OSError("network down")

    mirror.before_put.append(boom)
    with pytest.raises(site_store.MirrorWriteError, match="network down"):
        site_store.mirror_put("v2/a.1", b"x", site_store.IMMUTABLE_CACHE)


class StubS3:
    def __init__(self):
        self.calls = []

        class Exc:
            class NoSuchKey(Exception):
                pass

        self.exceptions = Exc

    def put_object(self, **kw):
        self.calls.append(("put", kw))

    def delete_objects(self, **kw):
        self.calls.append(("delete", kw))
        return {}


def test_r2_mode_calls_the_s3_api(monkeypatch):
    import boto3

    set_r2_env(monkeypatch)
    stub = StubS3()
    seen = {}

    def client(service, **kw):
        seen.update(kw, service=service)
        return stub

    monkeypatch.setattr(boto3, "client", client)
    monkeypatch.setattr(site_store, "_r2", None)

    site_store.mirror_put("hist/4/event/2025casj", b"z", site_store.IMMUTABLE_CACHE)
    site_store.mirror_delete([f"v2/x.{i}" for i in range(1500)])

    assert seen["service"] == "s3"
    assert seen["endpoint_url"] == "https://acct123.r2.cloudflarestorage.com"
    assert seen["aws_access_key_id"] == "kid"
    kind, put = stub.calls[0]
    assert kind == "put"
    assert put == {
        "Bucket": "statbotics-site",
        "Key": "hist/4/event/2025casj.bin",
        "Body": b"z",
        "ContentType": "application/octet-stream",
        "CacheControl": site_store.IMMUTABLE_CACHE,
    }
    deletes = [kw for kind, kw in stub.calls if kind == "delete"]
    assert [len(d["Delete"]["Objects"]) for d in deletes] == [1000, 500]
    assert deletes[0]["Delete"]["Objects"][0] == {"Key": "v2/x.0.bin"}
    monkeypatch.setattr(site_store, "_r2", None)


def test_index_parts_first_then_index_and_parts_written_once(mirror):
    m = Manifest(blobs={"teams/all": "v2/teams/all.1", "team/254": "v2/team/254.2"})
    site_store.publish_index(m)
    assert mirror.puts[-1] == "manifest.bin"
    parts = [k for k in mirror.puts if k.startswith("v2/manifest/teams/")]
    assert len(parts) == 11
    index = decode(mirror.objects["manifest.bin"])
    assert index["schema"] == 2 and index["blobs"] == {"teams/all": "v2/teams/all.1"}
    assert mirror.metadata["manifest.bin"]["cache_control"] == "public, max-age=60"
    assert site_store.last_index_entries == 1

    mirror.puts.clear()
    m.blobs["team/1678"] = "v2/team/1678.3"
    site_store.publish_index(m)
    # Only the changed part, then the index.
    assert len(mirror.puts) == 2 and mirror.puts[0].startswith("v2/manifest/teams/1000.")
    assert mirror.puts[1] == "manifest.bin"


def test_gc_team_parts_keeps_referenced_and_recent(mirror):
    old = datetime.now(timezone.utc) - timedelta(hours=100)
    for key in ("v2/manifest/teams/0.a", "v2/manifest/teams/0.b", "v2/manifest/teams/0.c"):
        site_store.mirror_put(key, b"p", site_store.IMMUTABLE_CACHE)
    mirror.created["v2/manifest/teams/0.a.bin"] = old
    mirror.created["v2/manifest/teams/0.b.bin"] = old
    cutoff = datetime.now(timezone.utc) - timedelta(hours=48)

    dry = site_store.gc_team_parts({"v2/manifest/teams/0.b"}, cutoff, dry_run=True)
    assert dry == {"scanned": 3, "deleted": 1}
    assert "v2/manifest/teams/0.a.bin" in mirror.objects

    site_store.gc_team_parts({"v2/manifest/teams/0.b"}, cutoff, dry_run=False)
    assert sorted(mirror.objects) == ["v2/manifest/teams/0.b.bin", "v2/manifest/teams/0.c.bin"]


def test_put_fixed_writes_both_stores_only_on_change(bucket, mirror):
    assert site_store.put_fixed("home/live", b"one", "public, max-age=60") is True
    assert bucket.objects["home/live"] == b"one"
    assert bucket.metadata["home/live"]["cache_control"] == "public, max-age=60"
    assert mirror.objects["home/live.bin"] == b"one"
    assert site_store.get_fixed("home/live") == b"one"

    mirror.puts.clear()
    assert site_store.put_fixed("home/live", b"one", "public, max-age=60") is False
    assert mirror.puts == []
    assert site_store.put_fixed("home/live", b"two", "public, max-age=60") is True
    assert mirror.objects["home/live.bin"] == b"two"
    assert site_store.get_fixed("home/missing") is None


def _fail_once(mirror):
    def boom(key):
        mirror.before_put.remove(boom)
        raise OSError("network down")

    mirror.before_put.append(boom)


def test_put_fixed_retry_after_a_failed_r2_write_reaches_both_stores(bucket, mirror):
    site_store.put_fixed("home/listing", b"old", "public, max-age=60")
    _fail_once(mirror)
    with pytest.raises(site_store.MirrorWriteError):
        site_store.put_fixed("home/listing", b"new", "public, max-age=60")
    assert site_store.put_fixed("home/listing", b"new", "public, max-age=60") is True
    assert bucket.objects["home/listing"] == b"new"
    assert mirror.objects["home/listing.bin"] == b"new"


def test_icon_files_retry_after_a_failed_r2_write_reaches_both_stores(bucket, mirror):
    from src.google import icons

    entries = {4414: {"icon": "data:image/webp;base64,AA==", "white": False}}
    _fail_once(mirror)
    with pytest.raises(site_store.MirrorWriteError):
        icons.write_icon_files(2020, entries, bucket=bucket)
    icons.write_icon_files(2020, entries, bucket=bucket)
    for key in (k for k in bucket.objects if k.startswith("icons/2020/")):
        assert mirror.objects[key + ".bin"] == bucket.objects[key]
    assert len(mirror.objects) == len(bucket.objects)
