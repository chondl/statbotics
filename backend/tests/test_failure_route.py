"""The failure check route, ``GET /v3/data/failures`` (interfaces 4), through
the real app: its answer's shape, and that it answers while a pipeline holds
the lock (F4.9), which only the mounted app with its threadpool shows."""

import json
import threading
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import main
from src import failures
from src.data.pipeline_lock import try_hold
from src.google import site_store

T0 = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
ITEM_KEYS = {"source", "reason", "kind", "subject", "at"}


@pytest.fixture
def client(monkeypatch, private):
    monkeypatch.setattr(failures, "now", lambda: T0)
    private.put(
        "failures/_started.json",
        json.dumps({"schema": 1, "started": "2026-12-16T02:00:00Z"}).encode(),
        site_store.PRIVATE_CACHE,
        "application/json",
    )
    return TestClient(main.app)


def test_the_failure_check_answers_200_or_503_with_interfaces_4_s_shape(client, monkeypatch):
    for name, src in failures.SOURCES.items():
        if src.late.get("rule") == "no-finish":
            with failures.run(name):
                pass
    answer = client.get("/v3/data/failures")
    assert answer.status_code == 200
    body = answer.json()
    assert body == {
        "ok": True,
        "checked": "2026-12-16T03:00:00Z",
        "since": None,
        "release": "0" * 40,
        "paused_until": None,
        "failing": [],
        "standing": [],
    }

    with failures.run("job-team-refresh", long=True) as run:
        run.fail("write-failed", "team/254")
    answer = client.get("/v3/data/failures", params={"since": "2026-12-16T02:58:00Z"})
    assert answer.status_code == 503
    body = answer.json()
    assert body["ok"] is False and body["since"] == "2026-12-16T02:58:00Z"
    [item] = body["failing"]
    assert set(item) == ITEM_KEYS
    assert item == {
        "source": "job-team-refresh",
        "reason": "failed",
        "kind": "write-failed",
        "subject": "team/254",
        "at": "2026-12-16T03:00:00Z",
    }
    # The failure was first recorded before `since`: standing, so 200.
    later = (T0 + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    answer = client.get("/v3/data/failures", params={"since": later})
    assert answer.status_code == 200
    assert [i["source"] for i in answer.json()["standing"]] == ["job-team-refresh"]
    assert client.get("/v3/data/failures", params={"since": "yesterday"}).status_code == 400


def test_the_failure_check_answers_while_a_cycle_is_held(client):
    held, release = threading.Event(), threading.Event()

    def cycle():
        with try_hold() as got:
            assert got
            held.set()
            release.wait(5)

    t = threading.Thread(target=cycle)
    t.start()
    try:
        assert held.wait(5)
        assert client.get("/v3/data/failures").status_code in (200, 503)
    finally:
        release.set()
        t.join(5)
