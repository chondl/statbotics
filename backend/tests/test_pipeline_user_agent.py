"""The server's own calls through ``BACKEND_URL`` carry the pipeline's user agent,
``statbotics-pipeline/<RELEASE_COMMIT's first 12>`` (interfaces 16.8), so that a request
for a pipeline path that carries any other is an outside caller (the plan's decision 24,
``make outside-callers``)."""

import re
from pathlib import Path

import pytest

import src.data.main as data_main
import src.data.router as router

COMMIT = "0123456789abcdef0123456789abcdef01234567"
SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.fixture
def calls(monkeypatch):
    monkeypatch.setenv("RELEASE_COMMIT", COMMIT)
    monkeypatch.setenv("BACKEND_URL", "https://server.test")
    seen = []

    def get(url, **kwargs):
        seen.append((url, kwargs.get("headers") or {}))

    monkeypatch.setattr(router.requests, "get", get)
    monkeypatch.setattr(data_main.requests, "get", get)

    class Inline:
        def __init__(self, target, name=None, daemon=None):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(data_main.threading, "Thread", Inline)
    return seen


def test_every_call_through_backend_url_carries_the_pipeline_s_user_agent(calls):
    router.update_curr_year_background()
    router.update_trailing_year_background(True)
    router.close_trailing_year_background()
    router.reset_curr_year_background()
    router.pay_owed_background()
    data_main._schedule_reset_curr_year()
    assert [u.split("/v3/data/")[1] for u, _ in calls] == [
        "update_curr_year", "update_trailing_year?full=1", "close_trailing_year", "reset_curr_year",
        "pay_owed", "reset_curr_year",
    ]
    assert all(u.startswith("https://server.test/") for u, _ in calls)
    assert {h["User-Agent"] for _, h in calls} == {"statbotics-pipeline/0123456789ab"}
    # The trigger stays as it was: the tick's calls and the chain's.
    assert [h["X-Statbotics-Trigger"] for _, h in calls] == ["tick"] * 5 + ["chain"]


def test_the_six_calls_above_are_every_call_through_backend_url():
    # A new call through BACKEND_URL joins the test above.
    sites = {}
    for p in SRC.rglob("*.py"):
        n = len(re.findall(r"\bbackend_url\(\)", p.read_text()))
        if n and p.name != "constants.py":
            sites[str(p.relative_to(SRC))] = n
    assert sites == {"data/router.py": 5, "data/main.py": 1}
