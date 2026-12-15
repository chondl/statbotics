"""The nightly blob collection (`GET /v3/data/gc_blobs`): it runs off the
server's event loop and finishes (F4.9, F11.2), and it deletes the TBA
evidence of closed seasons from the private bucket (F2.5)."""

import threading
import zlib
from datetime import datetime, timedelta, timezone

import orjson
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.constants as constants
import src.data.router as dr
from src.google import site_store, storage
from src.google.publish import Manifest
from tests.fake_gcs import FakeBucket

# A real wait bounds only a broken test; a passing one never waits it out.
HANG_S = 10


@pytest.fixture
def bucket(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    monkeypatch.setattr(storage, "read_manifest", lambda b=None: Manifest())
    return bucket


def unnamed_past_the_grace(bucket, key):
    """``key`` was first seen unnamed by a run longer than the grace ago (and
    written before it), so the next run deletes it."""
    first = datetime.now(timezone.utc) - storage.BLOB_GRACE - timedelta(minutes=1)
    bucket.created[key] = first - timedelta(days=1)
    body = {"schema": storage.COLLECTION_RECORD_SCHEMA, "unnamed": {key: int(first.timestamp())}}
    bucket.put(storage.COLLECTION_RECORD, zlib.compress(orjson.dumps(body)))


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(dr.data_router, prefix="/v3/data")
    return TestClient(app)


def test_the_collection_finishes_and_the_server_answers_meanwhile(
    bucket, client, monkeypatch, failures_seen
):
    """Held inside its scan, the collection keeps one worker thread; the
    server still answers another request, and the collection then finishes
    with its result."""
    bucket.put("v2/event/2027aaa.old", b"x")
    unnamed_past_the_grace(bucket, "v2/event/2027aaa.old")
    inside, release = threading.Event(), threading.Event()
    real_list = bucket.list_blobs

    def held_list(prefix=""):
        inside.set()
        assert release.wait(HANG_S), "the test never released the collection"
        return real_list(prefix)

    monkeypatch.setattr(bucket, "list_blobs", held_list)
    answers = {}
    worker = threading.Thread(
        target=lambda: answers.update(gc=client.get("/v3/data/gc_blobs"))
    )
    worker.start()
    try:
        assert inside.wait(HANG_S), "the collection never started"
        assert client.get("/v3/data/").json() == {"name": "Data Router"}
    finally:
        release.set()
        worker.join(HANG_S)
    resp = answers["gc"]
    assert resp.status_code == 200
    assert resp.json()["deleted"] == 1
    assert "v2/event/2027aaa.old" not in bucket.objects
    assert [s for s, what, _, _ in failures_seen if what == "fail"] == []


def evidence(day: str, path: str) -> str:
    return f"evidence/tba/{day}/{path}.0123456789ab.json"


def test_the_blob_collection_deletes_evidence_of_a_closed_season(
    bucket, client, private, monkeypatch, trailing_open
):
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    kept = [
        evidence("2026-12-14", "event/2027casf/matches"),
        evidence("2026-12-14", "event/2026isios/alliances"),  # the trailing season
        evidence("2026-12-14", "status"),  # no season in the path: its date's
        evidence("2027-03-02", "team/frc254/events/2027/simple"),
    ]
    deleted = [
        evidence("2026-12-14", "event/2025casf/matches"),
        evidence("2026-12-14", "team/frc254/media/2024"),
        evidence("2025-11-02", "status"),
    ]
    for key in kept + deleted:
        private.put(key, b"{}", site_store.PRIVATE_CACHE)
    resp = client.get("/v3/data/gc_blobs")
    assert resp.status_code == 200
    assert resp.json()["evidence_deleted"] == len(deleted)
    remaining = sorted(k for k, _ in private.list("evidence/"))
    assert remaining == sorted(kept)


def test_the_blob_collection_deletes_nothing_under_icons(bucket, client, mirror):
    """F3.5: the icon files' one home is R2 (and, until the decommissioning,
    Google's old copies): the collection deletes only unreferenced ``v2/``
    objects, their R2 copies and old team part files."""
    icons = ["icons/2026/0", "icons/2018/1000", "icon_sheets/2026/0"]
    for key in icons:
        bucket.put(key, b"icon")
        mirror.objects[key + ".bin"] = b"icon"
    mirror.objects["icon_sheets/2026/0.0123456789ab.webp"] = b"sheet"
    bucket.put("v2/event/2027aaa.old", b"x")
    site_store.mirror_put("v2/event/2027aaa.old", b"x", site_store.IMMUTABLE_CACHE)
    unnamed_past_the_grace(bucket, "v2/event/2027aaa.old")
    resp = client.get("/v3/data/gc_blobs")
    assert resp.status_code == 200 and resp.json()["deleted"] == 1
    assert all(key in bucket.objects for key in icons)
    assert all(key + ".bin" in mirror.objects for key in icons)
    assert "icon_sheets/2026/0.0123456789ab.webp" in mirror.objects
    assert not any(k.startswith("icons/") or k.startswith("icon_sheets/") for k in mirror.deletes)
    assert "v2/event/2027aaa.old.bin" not in mirror.objects


def test_the_season_of_an_evidence_object():
    assert site_store.evidence_season(evidence("2026-12-14", "event/2025casf")) == 2025
    assert site_store.evidence_season(evidence("2026-12-14", "events/2024")) == 2024
    assert site_store.evidence_season(evidence("2026-12-14", "team/frc254")) == 2026
    assert site_store.evidence_season("evidence/tba/garbage/team/frc254.json") is None
