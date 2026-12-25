"""The refusal's interface (the watcher-in-production plan, interface 2; the design details,
"One writer"): the function every writing entry point of the server calls, what a route
answers and what a job process ends with, and the contract file that names the entry points
and the store write functions the walk of unit 1 starts from
(``tests/data/watcher_writes_contract.json``).

Unit 1 calls the refusal from each entry point and walks calls from them; these tests hold
the shapes it builds on, and that every name the contract file gives exists, so the file
cannot drift from the code it names."""

import asyncio
import importlib
import json
from pathlib import Path

import pytest
from starlette.requests import Request

from src import settings

DATA = Path(__file__).parent / "data"
CONTRACT = json.loads((DATA / "watcher_writes_contract.json").read_text())


def test_the_refusal_raises_only_where_the_watcher_writes(monkeypatch):
    """Under WATCHER_RUNS=starter (DATA_WRITER=watcher) the refusal raises naming the entry,
    in the words of the contract; under none (today) and plain (the rehearsal's plain process,
    whose server is the rehearsal's own) it does nothing."""
    for runs in ("none", "plain"):
        monkeypatch.setenv("WATCHER_RUNS", runs)
        settings.refuse_when_watcher_writes("update_curr_year")
    monkeypatch.setenv("WATCHER_RUNS", "starter")
    with pytest.raises(settings.WatcherWrites) as raised:
        settings.refuse_when_watcher_writes("update_curr_year")
    assert raised.value.entry == "update_curr_year"
    assert str(raised.value) == CONTRACT["job"]["line"].replace("<entry>", "update_curr_year")


def test_unset_watcher_runs_is_today_and_refuses_nothing(monkeypatch):
    monkeypatch.delenv("WATCHER_RUNS", raising=False)
    settings.refuse_when_watcher_writes("reprocess_year")


def test_a_malformed_watcher_runs_is_a_bad_setting_not_a_pass(monkeypatch):
    """A value that is no place a watcher runs is refused where it is read, never taken as
    'not the watcher'."""
    monkeypatch.setenv("WATCHER_RUNS", "watcher")
    with pytest.raises(settings.BadSetting):
        settings.refuse_when_watcher_writes("gc_blobs")


def test_a_route_that_meets_the_refusal_answers_409_with_the_contract_s_body():
    """The server's handler for WatcherWrites: 409 and exactly the contract's body, and
    nothing at Sentry (the generic handler is the one that reports)."""
    import main

    handler = main.app.exception_handlers[settings.WatcherWrites]
    request = Request({"type": "http", "method": "GET", "path": "/v3/data/gc_blobs", "headers": [],
                       "query_string": b""})
    answer = asyncio.run(handler(request, settings.WatcherWrites("gc_blobs")))
    assert answer.status_code == CONTRACT["route"]["status"] == 409
    assert json.loads(answer.body) == CONTRACT["route"]["body"]


def test_the_contract_s_routes_exist_on_the_server_answering_get():
    import main

    served = {(m, r.path) for r in main.app.routes for m in getattr(r, "methods", ())}
    for entry in CONTRACT["entries"]["routes"]:
        assert (entry["method"], entry["path"]) in served, entry
    names = [e["entry"] for e in CONTRACT["entries"]["routes"] + CONTRACT["entries"]["jobs"]]
    assert len(names) == len(set(names)), "each entry has one name"


def _resolve(dotted: str):
    module, _, name = dotted.partition(":")
    obj = importlib.import_module(module)
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def test_the_contract_s_jobs_and_store_writers_name_real_functions():
    for entry in CONTRACT["entries"]["jobs"]:
        assert callable(_resolve(entry["function"])), entry
    for dotted in CONTRACT["store_writers"]:
        assert callable(_resolve(dotted)), dotted
    for dotted in CONTRACT["not_refused"]:
        assert callable(_resolve(dotted["function"])), dotted


def test_the_contract_s_entries_are_the_design_s_list():
    """The design details' list (``/v3/site/update_curr_year`` and eleven data routes, the
    reprocess job and the mains of the fills), so a route left off here is a change of the
    design first."""
    paths = sorted(e["path"] for e in CONTRACT["entries"]["routes"])
    assert paths == sorted(
        ["/v3/site/update_curr_year"]
        + [f"/v3/data/{r}" for r in ("reset_all_years", "reset_curr_year", "update_curr_year",
                                      "update_curr_year_debug", "update_trailing_year", "close_trailing_year",
                                      "refresh_teams", "revalidate_tba", "gc_blobs", "update_icons", "pay_owed")]
    )
