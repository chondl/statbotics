"""The R2 mirror (amendment A2): modes, the S3 calls, the index order, fixed
files and team-part garbage collection."""

import json
import zlib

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
    set_r2_env(monkeypatch)
    assert site_store.mirror_mode() == "r2"


def test_production_has_no_mirror_off_mode(monkeypatch, mirror):
    """F5.6: in production a missing R2 setting raises naming it, at the
    mode and at every call that writes; nothing is skipped."""
    from src.settings import MissingSetting

    monkeypatch.setenv("PROD", "True")
    set_r2_env(monkeypatch)
    monkeypatch.delenv("R2_BUCKET")
    with pytest.raises(MissingSetting, match="R2_BUCKET"):
        site_store.mirror_mode()
    for call in (
        lambda: site_store.mirror_put("v2/a.1", b"x", site_store.IMMUTABLE_CACHE),
        lambda: site_store.mirror_delete(["v2/a.1"]),
        lambda: site_store.publish_index(Manifest()),
    ):
        with pytest.raises(MissingSetting, match="R2_BUCKET"):
            call()
    assert mirror.objects == {} and mirror.puts == []
    assert not hasattr(site_store, "require_service_mirror_mode")
    assert not hasattr(site_store, "SERVICE_MODE_VAR")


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
        self.hooks = []

        class Exc:
            class NoSuchKey(Exception):
                pass

        self.exceptions = Exc
        stub = self

        class Events:
            def register(self, name, handler):
                stub.hooks.append(name)

        class Meta:
            events = Events()

        # The run lines count every call (failures.figures.count_r2).
        self.meta = Meta()

    def put_object(self, **kw):
        self.calls.append(("put", kw))

    def delete_objects(self, **kw):
        self.calls.append(("delete", kw))
        return {}


def _client_error(status, code):
    from botocore.exceptions import ClientError

    return ClientError(
        {"Error": {"Code": code, "Message": "Reduce your concurrent request rate for the same object."},
         "ResponseMetadata": {"HTTPStatusCode": status, "RetryAttempts": 0,
                              "HTTPHeaders": {"cf-ray": "8f00aa11bb22cc33-SJC"}}},
        "PutObject",
    )


class RefusingS3(StubS3):
    """R2 refusing the first `refusals` writes with `status`, then taking them."""

    def __init__(self, refusals, status=429):
        super().__init__()
        from botocore.exceptions import ClientError

        self.exceptions.ClientError = ClientError
        self.refusals, self.status = refusals, status

    def put_object(self, **kw):
        self.calls.append(("put", kw))
        if self.refusals:
            self.refusals -= 1
            raise _client_error(self.status, "ServiceUnavailable")


def _r2_mirror(monkeypatch, stub):
    import boto3

    set_r2_env(monkeypatch)
    monkeypatch.setattr(boto3, "client", lambda service, **kw: stub)
    monkeypatch.setattr(site_store, "_r2", None)
    monkeypatch.setattr(site_store, "SAME_KEY_WAIT_S", 0)
    waits = []
    monkeypatch.setattr(site_store.time, "sleep", waits.append)
    return waits


def test_a_write_r2_refuses_for_the_same_key_is_written_again_after_a_wait(monkeypatch):
    """R2 takes one write a second to a key and answers 429 sooner, which botocore does not
    retry (Tue 12-15 12:59 PT: write-failed event/2026ncpem)."""
    stub = RefusingS3(refusals=2)
    waits = _r2_mirror(monkeypatch, stub)
    site_store.mirror_put("v2/event/2026ncpem.096ca7ddd342", b"z", site_store.IMMUTABLE_CACHE)
    assert len(stub.calls) == 3
    assert waits == [0, 0]
    monkeypatch.setattr(site_store, "_r2", None)


def test_a_write_r2_refuses_counts_as_a_store_retry_in_the_run(monkeypatch):
    """botocore does not retry a 429, so its own count (`RetryAttempts`) never sees these:
    each write made again is counted as an R2 retry, toward the note `store-retrying`."""
    from src.failures import figures

    stub = RefusingS3(refusals=2)
    _r2_mirror(monkeypatch, stub)
    run = figures.open_store_figures()
    try:
        site_store.mirror_put("v2/event/2026ncpem.096ca7ddd342", b"z", site_store.IMMUTABLE_CACHE)
    finally:
        figures.close_store_figures(run)
    assert run.as_attributes()["r2_retries"] == 2
    monkeypatch.setattr(site_store, "_r2", None)


def test_a_refused_write_names_its_attempts_and_cloudflares_request(monkeypatch, capsys):
    """Why R2 refused a write no other writer was found for (Tue 12-15 12:59 PT, one
    attempt, one instance, one run) is R2's to answer: the line keeps botocore's attempts
    and the `cf-ray` Cloudflare traces a request by."""
    stub = RefusingS3(refusals=1)
    _r2_mirror(monkeypatch, stub)
    site_store.mirror_put("v2/a.1", b"z", site_store.IMMUTABLE_CACHE)
    out = capsys.readouterr().out
    assert "R2 WRITE REFUSED for v2/a.1.bin" in out
    assert "botocore_retries=0 cf-ray=8f00aa11bb22cc33-SJC" in out
    monkeypatch.setattr(site_store, "_r2", None)


def test_a_write_refused_at_every_try_fails(monkeypatch):
    stub = RefusingS3(refusals=site_store.SAME_KEY_TRIES)
    _r2_mirror(monkeypatch, stub)
    with pytest.raises(site_store.MirrorWriteError, match="concurrent request rate"):
        site_store.mirror_put("v2/a.1", b"z", site_store.IMMUTABLE_CACHE)
    assert len(stub.calls) == site_store.SAME_KEY_TRIES
    monkeypatch.setattr(site_store, "_r2", None)


def test_another_refusal_is_not_written_again(monkeypatch):
    # botocore has already retried a 5xx; a 403 is no passing fault.
    for status in (403, 503):
        stub = RefusingS3(refusals=1, status=status)
        waits = _r2_mirror(monkeypatch, stub)
        with pytest.raises(site_store.MirrorWriteError):
            site_store.mirror_put("v2/a.1", b"z", site_store.IMMUTABLE_CACHE)
        assert len(stub.calls) == 1 and waits == []
    monkeypatch.setattr(site_store, "_r2", None)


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
    # Each of the mirror's clients (the retrying one, the one-try one) carries every hook.
    assert stub.hooks == ["before-call.s3", "after-call.s3", "after-call-error.s3", "before-parameter-build.s3"] * 2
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


def test_a_deleted_team_part_is_written_again_when_an_index_names_it_again(mirror):
    """The collection's rule is tested in test_blob_collection.py; here, a
    part it deletes is no longer taken as written by this process."""
    m = Manifest(blobs={"team/254": "v2/team/254.aaaaaaaaaaaa"})
    site_store.publish_index(m)
    part = next(k for k, _ in site_store.list_team_parts() if k.startswith("v2/manifest/teams/0."))
    site_store.delete_team_parts([part])
    assert part + ".bin" not in mirror.objects
    site_store.publish_index(m)
    assert part + ".bin" in mirror.objects


def test_a_team_part_named_again_after_an_index_that_did_not_name_it_is_written_again(mirror):
    """The blob collection restarts a file's grace only when it was written
    again since its entry (``unnamed_since``). A part this process wrote,
    left unnamed by its next index and then named again, is put again, so a
    collection that saw it unnamed counts its grace from now."""
    a = Manifest(blobs={"team/254": "v2/team/254.aaaaaaaaaaaa"})
    b = Manifest(blobs={"team/254": "v2/team/254.bbbbbbbbbbbb"})
    site_store.publish_index(a)
    part_a = next(k for k in mirror.puts if k.startswith("v2/manifest/teams/0."))
    site_store.publish_index(b)
    mirror.puts.clear()
    site_store.publish_index(a)
    assert part_a in mirror.puts
    # Named by two indexes in a row, it is not written again.
    mirror.puts.clear()
    site_store.publish_index(a)
    assert mirror.puts == ["manifest.bin"]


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

