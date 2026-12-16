"""Manifest integrity (trailing-year refresh spec §8-§9): new manifest fields
round-trip, every write is a pinned-generation conditional write retried on
412, reads fail closed, and per-year hist epochs follow the max rule."""

import gzip
import json
import zlib

import pytest
from google.api_core.exceptions import ServiceUnavailable

import src.google.parquet as parquet
import src.google.storage as storage
from src import failures
from src.constants import HIST_EPOCH
from src.google.publish import MANIFEST_OBJECT, Manifest, effective_hist_epoch
from tests.fake_gcs import FakeBucket
from tests.test_hist_blobs import make_objs


def seed(bucket: FakeBucket, manifest: Manifest) -> int:
    return bucket.put(
        MANIFEST_OBJECT,
        gzip.compress(manifest.to_json().encode("utf-8")),
        cache_control=storage.MANIFEST_CACHE,
        content_encoding="gzip",
    )


def stored(bucket: FakeBucket) -> Manifest:
    return Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    monkeypatch.setattr(parquet, "_bucket", lambda: b)
    return b


# ------------------------------------------------------------- the model


def test_manifest_round_trips_new_and_unknown_fields():
    m = Manifest(
        cycle="c",
        hist_epoch=2,
        blobs={"teams/all": "v2/teams/all.abc"},
        trailing_year=2026,
        hist_epochs={"2026": 3},
        extra={"future_field": {"x": 1}},
    )
    raw = m.to_json()
    data = json.loads(raw)
    assert data["trailing_year"] == 2026
    assert data["hist_epochs"] == {"2026": 3}
    assert data["future_field"] == {"x": 1}
    back = Manifest.from_json(raw)
    assert back == m
    # Defaults: absent fields parse to None / {} / {}.
    old = Manifest.from_json('{"schema": 1, "cycle": "", "hist_epoch": 2, "blobs": {}}')
    assert old.trailing_year is None and old.hist_epochs == {} and old.extra == {}
    assert old.chain_pending is False


def test_manifest_round_trips_chain_pending():
    m = Manifest(chain_pending=True)
    data = json.loads(m.to_json())
    assert data["chain_pending"] is True and "chain_pending" not in m.extra
    back = Manifest.from_json(m.to_json())
    assert back.chain_pending is True and back.extra == {}
    assert json.loads(Manifest().to_json())["chain_pending"] is False


def test_trailing_windows_cross_the_roll_both_ways():
    """Leftover 5.2's index hint during a roll. A manifest the previous
    release wrote has no key: it reads as no trailing event named, which is
    what that release published (its pages read no previous-season event),
    until the new trailing publish writes the key (it writes whenever the
    windows differ from the manifest's). The previous release reads a manifest
    with the key as an unknown field, carried through ``extra`` untouched."""
    m = Manifest(trailing_windows={"2026isios": [1, 2]})
    assert json.loads(m.to_json())["trailing_windows"] == {"2026isios": [1, 2]}
    assert Manifest.from_json(m.to_json()) == m
    old = Manifest.from_json('{"schema": 1, "cycle": "", "hist_epoch": 2, "blobs": {}}')
    assert old.trailing_windows == {}
    # As the previous release parses it: the key is not among its fields.
    import src.google.publish as publish

    known = publish._KNOWN_FIELDS - {"trailing_windows"}
    data = json.loads(m.to_json())
    previous = {k: v for k, v in data.items() if k not in known}
    assert previous == {"trailing_windows": {"2026isios": [1, 2]}}


def test_effective_epoch_max_rule():
    m = Manifest(hist_epoch=2, hist_epochs={"2026": 3, "2024": 1})
    assert effective_hist_epoch(m, 2026) == 3
    assert effective_hist_epoch(m, 2025) == 2  # absent: global epoch
    assert effective_hist_epoch(m, 2024) == 2  # global bump supersedes
    assert effective_hist_epoch(m, None) == 2  # no-year path


# ------------------------------------------------------- update_manifest


def test_update_manifest_preserves_trailing_state(bucket):
    seed(
        bucket,
        Manifest(
            hist_epoch=HIST_EPOCH,
            blobs={"a": "v2/a.1"},
            trailing_year=2026,
            hist_epochs={"2025": HIST_EPOCH + 1},
            extra={"future_field": 7},
        ),
    )
    out = storage.update_manifest(lambda m: m.blobs.update({"b": "v2/b.2"}))
    got = stored(bucket)
    assert got == out
    assert got.blobs == {"a": "v2/a.1", "b": "v2/b.2"}
    assert got.trailing_year == 2026
    assert got.hist_epochs == {"2025": HIST_EPOCH + 1}
    assert got.extra == {"future_field": 7}
    assert got.cycle  # stamped
    meta = bucket.metadata[MANIFEST_OBJECT]
    assert meta["content_encoding"] == "gzip"
    assert meta["cache_control"] == storage.MANIFEST_CACHE


def test_update_manifest_creates_when_absent(bucket):
    storage.update_manifest(lambda m: m.blobs.update({"a": "v2/a.1"}))
    got = stored(bucket)
    assert got.blobs == {"a": "v2/a.1"}
    assert got.hist_epoch == HIST_EPOCH


def test_update_manifest_retries_on_412(bucket):
    seed(bucket, Manifest(hist_epoch=HIST_EPOCH, blobs={"a": "v2/a.1"}))
    fired = []

    def concurrent_writer(blob):
        if blob.name == MANIFEST_OBJECT and not fired:
            fired.append(1)
            m = stored(bucket)
            m.blobs["theirs"] = "v2/theirs.9"
            seed(bucket, m)

    bucket.before_upload.append(concurrent_writer)
    calls = []

    def mutate(m):
        calls.append(1)
        m.blobs["ours"] = "v2/ours.1"

    storage.update_manifest(mutate)
    got = stored(bucket)
    assert got.blobs["theirs"] == "v2/theirs.9"
    assert got.blobs["ours"] == "v2/ours.1"
    assert got.blobs["a"] == "v2/a.1"
    assert len(calls) == 2  # re-applied to the fresh manifest


def test_update_manifest_reads_pinned_generation(bucket):
    gen_a = seed(bucket, Manifest(hist_epoch=HIST_EPOCH, blobs={"a": "v2/a.1"}))
    fired = []

    def change_between_get_and_download(blob):
        if blob.name == MANIFEST_OBJECT and not fired:
            fired.append(1)
            m = stored(bucket)
            m.blobs["theirs"] = "v2/theirs.9"
            seed(bucket, m)

    bucket.before_download.append(change_between_get_and_download)
    seen = []

    def mutate(m):
        seen.append(dict(m.blobs))
        m.blobs["ours"] = "v2/ours.1"

    storage.update_manifest(mutate)
    # First attempt read the generation get_blob returned, not the newer one.
    assert bucket.downloads[0] == (MANIFEST_OBJECT, gen_a)
    assert seen[0] == {"a": "v2/a.1"}
    # Its write hit 412; the retry saw the concurrent write and won.
    assert seen[1] == {"a": "v2/a.1", "theirs": "v2/theirs.9"}
    got = stored(bucket)
    assert got.blobs == {"a": "v2/a.1", "theirs": "v2/theirs.9", "ours": "v2/ours.1"}


def test_update_manifest_exhaustion_raises_and_counts(bucket, monkeypatch):
    seed(bucket, Manifest(hist_epoch=HIST_EPOCH))
    monkeypatch.setattr(storage, "manifest_conflicts", 0)

    def always_conflict(blob):
        if blob.name == MANIFEST_OBJECT:
            m = stored(bucket)
            seed(bucket, m)

    bucket.before_upload.append(always_conflict)
    calls = []
    with pytest.raises(storage.ManifestConflictError):
        with failures.run("cycle-current", long=True):
            storage.update_manifest(lambda m: calls.append(1))
    assert len(calls) == 1 + storage.MANIFEST_RETRIES
    assert storage.manifest_conflicts == 1
    assert ("cycle-current", "fail", "write-failed", "manifest") in failures.OBSERVED


def test_read_error_aborts_write(bucket):
    seed(bucket, Manifest(hist_epoch=HIST_EPOCH, blobs={"a": "v2/a.1"}))

    def boom(blob):
        raise ServiceUnavailable("transient")

    bucket.before_download.append(boom)
    with pytest.raises(storage.ManifestReadError):
        storage.read_manifest()
    calls = []
    with pytest.raises(storage.ManifestReadError):
        with failures.run("cycle-current", long=True):
            storage.update_manifest(lambda m: calls.append(1))
    assert calls == []
    assert MANIFEST_OBJECT not in bucket.uploads
    assert ("cycle-current", "fail", "read-failed", "manifest") in failures.OBSERVED


def test_read_manifest_not_found_is_none(bucket):
    assert storage.read_manifest() is None


def test_read_manifest_corrupt_raises(bucket):
    bucket.put(MANIFEST_OBJECT, b"not json")
    with pytest.raises(storage.ManifestReadError):
        storage.read_manifest()


def test_epochs_at_or_below_global_dropped(bucket, monkeypatch):
    seed(
        bucket,
        Manifest(
            hist_epoch=HIST_EPOCH,
            hist_epochs={"2024": HIST_EPOCH, "2025": HIST_EPOCH + 1},
        ),
    )
    storage.update_manifest(lambda m: None)
    assert stored(bucket).hist_epochs == {"2025": HIST_EPOCH + 1}

    # A global bump past every year epoch supersedes and drops them all.
    monkeypatch.setattr(storage, "HIST_EPOCH", HIST_EPOCH + 1)
    storage.update_manifest(lambda m: None)
    got = stored(bucket)
    assert got.hist_epoch == HIST_EPOCH + 1
    assert got.hist_epochs == {}


def test_global_epoch_never_regresses(bucket):
    seed(bucket, Manifest(hist_epoch=HIST_EPOCH + 5))
    storage.update_manifest(lambda m: None)
    assert stored(bucket).hist_epoch == HIST_EPOCH + 5


# ------------------------------------------------------------- the writers


def test_gc_refuses_without_manifest(bucket):
    from src import failures

    bucket.put("v2/old.abc", b"x")
    with failures.run("job-blob-collection", long=True) as run:
        assert storage.gc_versioned_blobs()["status"] == "refused"
    assert run.failed
    assert "v2/old.abc" in bucket.objects


def test_gc_refuses_on_read_error(bucket):
    from src import failures

    seed(bucket, Manifest(hist_epoch=HIST_EPOCH))
    bucket.put("v2/old.abc", b"x")

    def boom(blob):
        raise ServiceUnavailable("transient")

    bucket.before_download.append(boom)
    with pytest.raises(storage.ManifestReadError):
        with failures.run("job-blob-collection", long=True):
            storage.gc_versioned_blobs()
    assert ("job-blob-collection", "fail", "read-failed", "manifest") in failures.OBSERVED
    assert "v2/old.abc" in bucket.objects


def test_write_parquet_creates_missing_manifest(bucket):
    objs, teams = make_objs()
    parquet.write_parquet(2025, objs, teams)
    got = stored(bucket)
    logical = parquet.parquet_logical(2025, "team_years")
    assert logical in got.blobs
    assert got.blobs[logical] in bucket.objects
    assert got.hist_epoch == HIST_EPOCH


def test_write_parquet_aborts_on_read_error(bucket):
    seed(bucket, Manifest(hist_epoch=HIST_EPOCH))

    def boom(blob):
        raise ServiceUnavailable("transient")

    bucket.before_download.append(boom)
    objs, teams = make_objs()
    with pytest.raises(storage.ManifestReadError):
        with failures.run("job-reprocess", long=True, season=2025):
            parquet.write_parquet(2025, objs, teams)
    assert bucket.uploads == []
    assert ("job-reprocess", "fail", "read-failed", "manifest") in failures.OBSERVED


def test_publish_applies_updates_and_removals(bucket):
    from src.google.publish import UploadPlan

    seed(bucket, Manifest(hist_epoch=HIST_EPOCH, blobs={"a": "v2/a.1", "gone": "v2/g.1"}))
    plan = UploadPlan(
        uploads={"v2/b.2": b"bb"},
        blob_updates={"b": "v2/b.2"},
        blob_removals={"gone"},
    )
    storage._publish(plan)
    assert stored(bucket).blobs == {"a": "v2/a.1", "b": "v2/b.2"}
    assert bucket.objects["v2/b.2"] == b"bb"
    # No unversioned copy of a logical path (F3.1, C6).
    assert "b" not in bucket.objects
    # Manifest written last.
    assert bucket.uploads[-1] == MANIFEST_OBJECT


def test_every_index_carries_hist_epoch(bucket, mirror):
    """F6.2: ``manifest.json`` and ``manifest.bin`` both carry
    ``hist_epoch``; an index read without it is unreadable, never epoch 1."""
    storage.update_manifest(lambda m: m.blobs.update({"teams/all": "v2/teams/all.abc"}))
    raw = json.loads(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    assert raw["hist_epoch"] == HIST_EPOCH
    index = json.loads(zlib.decompress(mirror.objects["manifest.bin"]))
    assert index["hist_epoch"] == HIST_EPOCH

    del raw["hist_epoch"]
    bucket.put(MANIFEST_OBJECT, gzip.compress(json.dumps(raw).encode()))
    with pytest.raises(storage.ManifestReadError, match="hist_epoch"):
        storage.read_manifest()
