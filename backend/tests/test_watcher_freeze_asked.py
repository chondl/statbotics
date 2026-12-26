"""The freeze before the nightly pass, asked and then confirmed (the watcher-in-production
details, "The nightly pass on a watch day"; the contract ``tests/data/watcher_grant_contract.json``,
``grant_to_container``): ``POST /freeze {"night"}`` answers at once that the freeze is asked,
the cycle's thread freezes after its cycle in progress, and ``GET /freeze`` answers the ask's
state. No request is held open for the work, so the grant's call bound (10 s) is never what a
freeze has to fit: over the whole 2026 season a freeze waits for the cycle in progress and
then writes every live season's answers, rows and files (``make freeze-measure``).

What these show that no faster test can: the real route over the watcher's own freeze, its
store and its write right (the fakes of ``watcher_fakes``)."""

import json
from datetime import datetime, timezone
from pathlib import Path

from src.watcher import server
from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
NIGHT = "2026-03-21"
CONTRACT = json.loads((Path(__file__).parent / "data" / "watcher_grant_contract.json").read_text())
(FROZEN,) = [c["answer"] for c in CONTRACT["grant_to_container"] if (c["method"], c["path"]) == ("GET", "/freeze")]


def _ask(w, calls, night=NIGHT):
    return server.answer(w, calls, "POST", "/freeze", json.dumps({"night": night}).encode())


def _state(w, calls):
    return server.answer(w, calls, "GET", "/freeze", b"")


def _frozen_keys(w):
    return sorted(k for k in w.store.objects if k.endswith("frozen.json.zst"))


def test_a_freeze_is_asked_at_once_and_done_by_the_cycles_thread(monkeypatch):
    wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events())
    calls = server.Calls()
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        assert _state(w, calls) == (200, CONTRACT["freeze"]["none"]["answer"])
        # Answered before the cycle's thread has done anything: nothing frozen yet.
        assert _ask(w, calls) == (200, {"night": NIGHT, "state": "asked"})
        assert _frozen_keys(w) == []
        assert _state(w, calls) == (200, CONTRACT["freeze"]["asked"]["answer"])
        assert calls.run_waiting() == 1  # the cycle's thread, after its cycle
        status, body = _state(w, calls)
        assert status == 200
        assert sorted(body) == sorted(FROZEN)  # the contract's shape
        assert (body["night"], body["state"]) == (NIGHT, "frozen")
        assert body["written"] == _frozen_keys(w) and body["written"]
        assert isinstance(body["freeze_s"], float) and body["freeze_s"] >= 0
        # Asked again for the same night (the grant's next alarm): the same freeze, none more.
        assert _ask(w, calls)[1]["state"] == "frozen"
        assert calls.run_waiting() == 0


def test_a_new_night_asks_a_new_freeze(monkeypatch):
    wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events())
    calls = server.Calls()
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        _ask(w, calls)
        calls.run_waiting()
        assert _ask(w, calls, "2026-03-22") == (200, {"night": "2026-03-22", "state": "asked"})
        assert calls.run_waiting() == 1
        assert _state(w, calls)[1]["state"] == "frozen"


def test_a_watcher_without_the_right_answers_the_ask_refused(monkeypatch):
    """The right lost between the ask and the freeze: the ask's state says why, and the grant
    asks again (it asks the watcher that holds the right)."""
    wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events())
    calls = server.Calls()
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        _ask(w, calls)
        monkeypatch.setattr(w, "may_write", lambda: False)
        calls.run_waiting()
        assert _state(w, calls) == (200, CONTRACT["freeze"]["refused"]["answer"])
        assert _frozen_keys(w) == []


def test_a_past_season_result_taken_drops_the_freeze_made_before_it(monkeypatch):
    """A result taken (``POST /past``) after a freeze: the freeze was made before the install,
    so the ask goes back to `none` and the grant asks again, meeting 409 until the install is
    done (the review of pull request 207, M1)."""
    wf.Clock(monkeypatch, T0.timestamp())
    w, _ = wf.world(monkeypatch, wf.two_events())
    calls = server.Calls()
    with wf.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        _ask(w, calls)
        calls.run_waiting()
        assert _state(w, calls)[1]["state"] == "frozen"
        monkeypatch.setattr(w, "_uninstallable", lambda result: None)
        assert w.past_result({"year": 2025, "serial": 1, "epoch": 3, "close": False, "rows": True}) is None
        assert _state(w, calls) == (200, CONTRACT["freeze"]["none"]["answer"])


def test_an_ask_names_its_night():
    class Ready:
        ready = True

        def installing(self):
            return False

    for body in (b"", b"{}", b'{"night": 3}', b'{"night": "21 March"}'):
        status, _ = server.answer(Ready(), server.Calls(), "POST", "/freeze", body)
        assert status == 400, body
