"""The read-triggered ping route is gone (C9, F3.1): only the old frontend
called it. The gate it called, /v3/site/update_curr_year, stays; its
snapshot branch is tested here."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.data.router as dr
from src.constants import CURR_YEAR
from src.google import storage
from src.google.publish import Manifest
from src.google.snapshot import Loaded, Unreadable


def make_client(monkeypatch):
    calls = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: calls.append(url))
    # The trailing half of the gate is covered by test_trailing_gate.py.
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app), calls


def test_the_ping_route_answers_404_the_gate_s_tests_still_pass(monkeypatch, failures_seen):
    client, calls = make_client(monkeypatch)
    for key in (f"{CURR_YEAR}iri", f"{CURR_YEAR - 1}iri", "2019ncwak"):
        assert client.get(f"/v3/site/ping/event/{key}").status_code == 404
    assert calls == []
    assert failures_seen == []
    assert not any(getattr(r, "path", "").startswith("/ping/") for r in dr.site_router.routes)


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
    # The cycle, then the tick's payment after it, each a request of its own.
    assert [c.rsplit("/v3/", 1)[1] for c in calls] == ["data/update_curr_year", "data/pay_owed"]
    # The gate runs in the tick's run.
    assert failures_seen[0] == ("tick", "start", None, None)
