import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.data.router as dr
from src.constants import CURR_YEAR
from src.google import storage
from src.google.publish import Manifest
from src.google.snapshot import Loaded, Unreadable


def make_client(monkeypatch, last_probe=float("-inf"), inflight=False):
    calls = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: calls.append(url))
    monkeypatch.setattr(dr, "_ping_last_probe", last_probe)
    monkeypatch.setattr(dr, "_ping_inflight", inflight)
    # The trailing half of the gate is covered by test_trailing_gate.py.
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app), calls


def test_cold_ping_schedules_probe(monkeypatch):
    client, calls = make_client(monkeypatch)
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR}iri")
    assert resp.status_code == 202
    # TestClient runs background tasks before returning
    assert len(calls) == 1
    assert calls[0].endswith("/v3/site/update_curr_year")


def test_ping_within_cooldown_is_noop(monkeypatch):
    client, calls = make_client(monkeypatch, last_probe=time.monotonic())
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR}iri")
    assert resp.status_code == 204
    assert calls == []


def test_ping_while_inflight_is_noop(monkeypatch):
    client, calls = make_client(monkeypatch, inflight=True)
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR}iri")
    assert resp.status_code == 204
    assert calls == []


def test_second_ping_hits_cooldown(monkeypatch):
    client, calls = make_client(monkeypatch)
    assert client.get(f"/v3/site/ping/event/{CURR_YEAR}iri").status_code == 202
    assert client.get(f"/v3/site/ping/event/{CURR_YEAR}iri").status_code == 204
    assert len(calls) == 1


def test_non_current_year_key_rejected(monkeypatch):
    client, calls = make_client(monkeypatch)
    resp = client.get("/v3/site/ping/event/2019ncwak")
    assert resp.status_code == 204
    assert calls == []


def test_malformed_key_rejected(monkeypatch):
    client, calls = make_client(monkeypatch)
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR}IRI!")
    assert resp.status_code == 204
    assert calls == []


# ---------------- /v3/site/update_curr_year snapshot probe branch -------------


def test_site_update_unreadable_snapshot_fails_the_tick_without_probing(
    monkeypatch, failures_seen
):
    # Probing TBA with an empty etag baseline would always report new data:
    # the tick fails, recorded, probes nothing and starts no cycle; the next
    # tick tries again.
    monkeypatch.setattr(dr, "read_snapshot", lambda year: Unreadable("ServiceUnavailable"))
    monkeypatch.setattr(
        dr,
        "check_year_partial_tba",
        lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("must not probe TBA with an empty etag baseline")
        ),
    )
    client, calls = make_client(monkeypatch)
    resp = client.get("/v3/site/update_curr_year")
    assert resp.status_code == 500
    assert resp.json() == {
        "status": "error",
        "reason": "snapshot-unreadable",
        "trailing": None,
        "chain": False,
    }
    assert ("tick", "fail", "snapshot-unreadable", str(CURR_YEAR)) in failures_seen
    assert calls == []


def test_site_update_dbless_snapshot_hit_probes_and_backgrounds(monkeypatch, failures_seen):
    snap_objs = ("year", {}, {}, {}, {}, {})
    monkeypatch.setattr(dr, "read_snapshot", lambda year: Loaded(snap_objs, []))
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: True)
    client, calls = make_client(monkeypatch)
    resp = client.get("/v3/site/update_curr_year")
    assert resp.json() == {"status": "backgrounded", "trailing": None, "chain": False}
    assert len(calls) == 1
    assert calls[0].endswith("/v3/data/update_curr_year")
    # The gate runs in the tick's run.
    assert failures_seen[0] == ("tick", "start", None, None)


def test_ping_accepts_trailing_key_while_open(monkeypatch, trailing_open):
    client, calls = make_client(monkeypatch)
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR - 1}iri")
    assert resp.status_code == 202
    assert len(calls) == 1


def test_ping_rejects_trailing_key_after_close(monkeypatch):
    client, calls = make_client(monkeypatch)
    resp = client.get(f"/v3/site/ping/event/{CURR_YEAR - 1}iri")
    assert resp.status_code == 204
    assert calls == []
