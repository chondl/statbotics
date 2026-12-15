"""Evidence of TBA's unreadable answers in the private bucket (details F2.5):
`src/tba/evidence.py`, written through `src.tba.main.record`."""

import json
from datetime import datetime, timezone

import pytest

import src.tba.main as tba_main
from src import failures
from tests.fake_tba import response

PATH = "event/2026casf/matches"
ANSWER_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "ETag": 'W/"abc"',
    "Date": "Tue, 15 Dec 2026 10:00:00 GMT",
    "Cache-Control": "public, max-age=61",
    "Set-Cookie": "session=not-kept",
    "X-TBA-Auth-Key": "request-header-never-kept",
}


def _clock(monkeypatch, day):
    monkeypatch.setattr(
        failures, "now", lambda: datetime(2026, 12, day, 10, 0, tzinfo=timezone.utc)
    )


def _unreadable(raw: bytes, status: int = 418):
    """Read a real answer of a status the code cannot read, and record it."""
    with pytest.raises(tba_main.TBAUnreadable) as caught:
        tba_main.read_answer(PATH, response(status, raw, ANSWER_HEADERS))
    with failures.run("tick"):
        tba_main.record(caught.value)


def test_one_object_per_distinct_body_per_path_per_day_with_four_headers_never_the_request_s(
    monkeypatch, private, failures_seen
):
    _clock(monkeypatch, 15)
    _unreadable(b'{"error": "teapot"}')
    _unreadable(b'{"error": "teapot"}')  # the same body the same day: one object
    keys = [k for k, _ in private.list("evidence/tba/")]
    assert len(keys) == 1
    assert keys[0].startswith("evidence/tba/2026-12-15/event/2026casf/matches.")
    assert keys[0].endswith(".json") and len(keys[0].rsplit(".", 2)[1]) == 12

    stored = json.loads(private.objects[keys[0]])
    assert stored == {
        "status": 418,
        "body": {"error": "teapot"},
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "etag": 'W/"abc"',
            "date": "Tue, 15 Dec 2026 10:00:00 GMT",
            "cache-control": "public, max-age=61",
        },
    }
    assert b"request-header-never-kept" not in private.objects[keys[0]]
    assert b"session=" not in private.objects[keys[0]]

    _unreadable(b'{"error": "other"}')  # another body: a second object
    _clock(monkeypatch, 16)
    _unreadable(b'{"error": "teapot"}')  # the next day: a third
    keys = sorted(k for k, _ in private.list("evidence/tba/"))
    assert len(keys) == 3
    assert [k.split("/")[2] for k in keys] == ["2026-12-15", "2026-12-15", "2026-12-16"]
    assert ("tick", "fail", "tba-unreadable", "2026casf") in failures_seen


def test_a_body_not_json_or_over_1_mb_is_refused_with_a_note(
    monkeypatch, private, failures_seen
):
    _clock(monkeypatch, 15)
    _unreadable(b"<html>teapot</html>")
    big = json.dumps({"x": "y" * 1_000_001}).encode()
    _unreadable(big)
    # A 200 whose body is not JSON is unreadable too, and refused the same way.
    _unreadable(b"<html>maintenance</html>", status=200)
    assert private.list("evidence/tba/") == []
    notes = [e for e in failures_seen if e[1] == "note"]
    assert notes == [("tick", "note", "evidence-refused", "2026casf")] * 3
    fails = [e for e in failures_seen if e[1] == "fail"]
    assert fails == [("tick", "fail", "tba-unreadable", "2026casf")] * 3
