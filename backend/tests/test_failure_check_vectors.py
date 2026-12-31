"""The failure check's vectors (the watcher-in-production plan, interface 11):
``tests/data/failure_check_vectors.json``, which the API Worker's port
(``api-worker/src/failure_check/``) is held to (``api-worker/test/failure_check/vectors.test.ts``).

Each case is the private bucket's objects (the source records, ``failures/_started.json``,
``failures/pause.json``, the grant's calendar, the switch record), the current season, a time
and ``since``, with the failure check's answer and ``/info``'s ``FAILURES`` expected.

A case ``from: python`` has its answer made here by the Python verdict
(``failures.verdict``, ``failures.public_record``), run with every source's record read
(``WATCHER_RUNS=starter``) and then restricted to the group the switch record judges
(``writer_state.GROUPS``): the per-source rules are the Python's own. A case ``from: contract``
needs the judging by the switch record (interface 3) that the Python verdict does not yet hold;
its answer is written here by hand from interface 3 and the contract
(``tests/data/writer_state_contract.json``, ``judged``). Once the Python judges by the switch
record, every case is made by it and the restriction does nothing.

``python -m tests.test_failure_check_vectors`` (from ``backend/``) writes the file again; the test
fails when the file differs from what this module makes.
"""

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from src import constants, failures, writer_state
from src.google import site_store
from tests import writer_fakes

VECTORS = Path(__file__).with_name("data") / "failure_check_vectors.json"

START = "2026-12-20T00:00:00Z"
NOW = "2026-12-26T18:00:00Z"
CURR = 2027
TICK = list(writer_state.GROUPS["tick"])
WATCHER = list(writer_state.GROUPS["watcher"])


def _ms(iso: str) -> int:
    return int(failures.parse_iso(iso).timestamp() * 1000)


def rec(source: str, started: Optional[str] = None, finished: Optional[str] = None,
        failures_: Optional[List[Dict[str, Any]]] = None, notes: Optional[List[Dict[str, Any]]] = None,
        **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {"schema": 1, "source": source, "last_started": started, "last_finished": finished,
                           "failures": failures_ or [], "notes": notes or []}
    out.update(extra)
    return out


def entry(kind: str, subject: Optional[str], first: str, last: str, count: int = 1) -> Dict[str, Any]:
    return {"kind": kind, "subject": subject, "first": first, "last": last, "count": count}


def started(sources: List[str], at: str = START, global_at: str = START) -> Dict[str, Any]:
    return {"schema": 1, "started": global_at, "sources": {s: at for s in sources}}


def key(source: str) -> str:
    return f"failures/{source}.json"


def healthy_tick() -> Dict[str, Any]:
    """Every scheduled source of the tick finished in time."""
    return {
        key("tick"): rec("tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z"),
        key("cycle-current"): rec("cycle-current", "2026-12-26T17:00:00Z", "2026-12-26T17:04:00Z"),
        key("job-blob-collection"): rec("job-blob-collection", "2026-12-26T04:30:00Z", "2026-12-26T04:31:00Z"),
        key("job-tba-sweep"): rec("job-tba-sweep", "2026-12-26T05:30:00Z", "2026-12-26T05:33:00Z"),
        key("job-team-refresh"): rec("job-team-refresh", "2026-12-26T06:30:00Z", "2026-12-26T06:31:00Z"),
        key("job-icon-update"): rec("job-icon-update", "2026-12-26T07:30:00Z", "2026-12-26T07:32:00Z"),
    }


def calendar(written: str, windows: List[List[int]]) -> Dict[str, Any]:
    """The grant's calendar as the failure check reads it (the grant contract's `calendar`)."""
    return {"schema": 1, "watch_windows": windows, "written_ms": _ms(written), "calendar_ms": _ms(written),
            "release": "a" * 40, "cycle_s": 30, "live_seasons": [2027], "watch_day": bool(windows),
            "watcher": {"instance": "watcher-aaaaaaaaaaaa-1", "release": "a" * 40, "ready": True},
            "holder": 1774116000000}


IN_WINDOW = [[_ms("2026-12-26T00:00:00Z"), _ms("2026-12-27T00:00:00Z")]]
OUT_OF_WINDOW = [[_ms("2026-12-28T00:00:00Z"), _ms("2026-12-29T00:00:00Z")]]


def healthy_watcher(cal: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        key("watcher"): rec("watcher", "2026-12-26T00:00:05Z", "2026-12-26T17:59:40Z"),
        key("watcher-nightly"): rec("watcher-nightly", "2026-12-26T10:00:00Z", "2026-12-26T10:40:00Z"),
        failures.CALENDAR_KEY: cal if cal is not None else calendar("2026-12-26T17:59:50Z", IN_WINDOW),
    }


def item(source: str, reason: str, kind: Optional[str] = None, subject: Optional[str] = None,
         at: Optional[str] = None) -> Dict[str, Any]:
    return {"source": source, "reason": reason, "kind": kind, "subject": subject, "at": at}


def public(obj: Dict[str, Any], failures_shown: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """A record as /info's FAILURES shows it, for a case written by hand."""
    out = {k: obj[k] for k in ("last_started", "last_finished", "last_run", "last_ok_by_season", "failures",
                               "notes") if k in obj}
    if failures_shown is not None:
        out["failures"] = failures_shown
    return out


SWITCH_RECORD = writer_state.KEY


def _cases() -> List[Dict[str, Any]]:
    tick_started = {failures.STARTED_KEY: started(TICK)}
    watcher_started = {failures.STARTED_KEY: started(WATCHER)}
    settled_watcher = {SWITCH_RECORD: writer_fakes.record("watcher", "settled")}
    cases: List[Dict[str, Any]] = []

    def python(name: str, objects: Dict[str, Any], *, raw: Optional[Dict[str, str]] = None, now: str = NOW,
               since: Optional[str] = None) -> None:
        cases.append({"name": name, "from": "python", "objects": objects, "raw": raw or {}, "curr_year": CURR,
                      "now": now, "since": since})

    def contract(name: str, objects: Dict[str, Any], expect: Dict[str, Any], *, raw: Optional[Dict[str, str]] = None,
                 now: str = NOW, since: Optional[str] = None) -> None:
        cases.append({"name": name, "from": "contract", "objects": objects, "raw": raw or {}, "curr_year": CURR,
                      "now": now, "since": since, "expect": expect})

    # --- the tick's group, judged by the rules as built --------------------------------------
    python("a settled tick with every source in time is healthy",
           {SWITCH_RECORD: writer_fakes.record("tick", "settled"), **tick_started, **healthy_tick()})
    python("no switch record reads as a settled tick", {**tick_started, **healthy_tick()})
    python(
        "the tick late after 15 minutes without a finish",
        {**tick_started, **healthy_tick(), key("tick"): rec("tick", "2026-12-26T17:30:00Z", "2026-12-26T17:40:00Z")},
    )
    python(
        "a run started and not finished within its minutes is not-finished, and late",
        {**tick_started, **healthy_tick(), key("tick"): rec("tick", "2026-12-26T17:30:00Z", "2026-12-26T17:20:00Z")},
    )
    python(
        "a scheduled source with no record is late from its start",
        {failures.STARTED_KEY: started(TICK, at="2026-12-26T17:00:00Z", global_at="2026-12-26T17:00:00Z"),
         **{k: v for k, v in healthy_tick().items() if k != key("tick")}},
    )
    failing_refresh = {**tick_started, **healthy_tick(), key("job-team-refresh"): rec(
        "job-team-refresh", "2026-12-26T06:30:00Z", "2026-12-26T06:31:00Z",
        [entry("write-failed", "team/254", "2026-12-26T06:30:30Z", "2026-12-26T06:30:40Z", 2)])}
    python("a failure in its window is failing", failing_refresh)
    python("a failure first seen before since is standing, so healthy", failing_refresh, since="2026-12-26T12:00:00Z")
    python("a failure first seen after since is failing", failing_refresh, since="2026-12-26T06:00:00Z")
    python(
        "a failure past its window is not shown",
        {**tick_started, **healthy_tick(), key("tick"): rec(
            "tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z",
            [entry("read-failed", "manifest.json", "2026-12-26T17:00:00Z", "2026-12-26T17:30:00Z")])},
    )
    python(
        "a row store failure's title names its bound and its season",
        {**tick_started, **healthy_tick(), key("tick"): rec(
            "tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z",
            [entry("row-store-owed", "row_store/2027/changed", "2026-12-26T17:50:00Z", "2026-12-26T17:55:00Z"),
             entry("row-store-owed", "row_store/teams", "2026-12-26T17:50:00Z", "2026-12-26T17:55:00Z"),
             entry("health-check-failed", "2027", "2026-12-26T17:50:00Z", "2026-12-26T17:55:00Z"),
             entry("tba-gone", "2027casj", "2026-12-26T17:50:00Z", "2026-12-26T17:55:00Z"),
             entry("live-copy-behind", None, "2026-12-26T17:50:00Z", "2026-12-26T17:55:00Z")])},
    )
    python(
        "render-failed stands until cleared",
        {**tick_started, **healthy_tick(), key("cycle-current"): rec(
            "cycle-current", "2026-12-26T17:00:00Z", "2026-12-26T17:04:00Z",
            [entry("render-failed", "team/1", "2026-12-21T17:00:00Z", "2026-12-21T17:00:00Z")])},
    )
    python(
        "a swept season's failure stays until that season reprocesses",
        {**tick_started, **healthy_tick(),
         key("job-tba-sweep"): rec(
             "job-tba-sweep", "2026-12-26T05:30:00Z", "2026-12-26T05:33:00Z",
             [entry("tba-rejected", "2019", "2026-12-22T05:31:00Z", "2026-12-22T05:31:00Z"),
              entry("tba-rejected", "2018", "2026-12-22T05:31:00Z", "2026-12-22T05:31:00Z"),
              entry("read-failed", "state/blob_collection", "2026-12-26T05:31:00Z", "2026-12-26T05:31:00Z")]),
         key("job-reprocess"): rec("job-reprocess", "2026-12-23T01:00:00Z", "2026-12-23T01:30:00Z",
                                   last_ok_by_season={"2018": "2026-12-23T01:30:00Z"})},
    )
    python(
        "a source never counted shows its record and is never failing",
        {**tick_started, **healthy_tick(),
         key("api"): rec("api", None, None, [entry("write-failed", None, "2026-12-26T17:00:00Z", "2026-12-26T17:00:00Z")],
                         [entry("api-slow", None, "2026-12-26T16:00:00Z", "2026-12-26T16:05:00Z", 2)]),
         key("job-reprocess"): rec("job-reprocess", "2026-12-26T09:00:00Z", None,
                                   [entry("run-failed", "2024", "2026-12-26T09:10:00Z", "2026-12-26T09:10:00Z")])},
    )
    python(
        "a change seen and not followed by a cycle within 20 minutes is late",
        {**tick_started, **healthy_tick(),
         key("tick"): rec("tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z",
                          change_seen={"2027": "2026-12-26T17:30:00Z", "2026": "2026-12-26T17:50:00Z"}),
         key("cycle-trailing"): rec("cycle-trailing", "2026-12-26T16:00:00Z", "2026-12-26T16:10:00Z")},
    )
    python(
        "a trailing change older than 20 minutes not followed by a trailing cycle is late",
        {**tick_started, **healthy_tick(),
         key("tick"): rec("tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z",
                          change_seen={"2026": "2026-12-26T17:20:00Z"}),
         key("cycle-trailing"): rec("cycle-trailing", "2026-12-26T16:00:00Z", "2026-12-26T16:10:00Z")},
    )
    python(
        "a pause window holds lateness but not failures",
        {**tick_started, **failing_refresh, key("tick"): rec("tick", "2026-12-26T17:30:00Z", "2026-12-26T17:20:00Z"),
         failures.PAUSE_KEY: {"schema": 1, "until": "2026-12-26T19:00:00Z", "by": "pause-cron"}},
    )
    python(
        "a pause window that has ended holds nothing",
        {**tick_started, **healthy_tick(), key("tick"): rec("tick", "2026-12-26T17:30:00Z", "2026-12-26T17:40:00Z"),
         failures.PAUSE_KEY: {"schema": 1, "until": "2026-12-26T17:00:00Z", "by": "pause-cron"}},
    )
    python(
        "an unreadable record, start file and pause are each record-unreadable",
        {**healthy_tick()},
        raw={key("tick"): '{"schema": 1,', failures.STARTED_KEY: "[]", failures.PAUSE_KEY: '{"schema": 1}'},
    )
    python(
        "a record of another schema or source is unreadable",
        {**tick_started, **healthy_tick(), key("cycle-current"): rec("tick", "2026-12-26T17:00:00Z", None),
         key("job-icon-update"): {**rec("job-icon-update", "2026-12-26T07:30:00Z", "2026-12-26T07:32:00Z"),
                                  "schema": 2}},
    )
    python(
        "a record's notes and last run are shown, its change_seen is not",
        {**tick_started, **healthy_tick(),
         key("tick"): rec("tick", "2026-12-26T17:55:00Z", "2026-12-26T17:57:00Z",
                          notes=[entry("tba-unavailable", "2027", "2026-12-26T12:00:00Z", "2026-12-26T12:05:00Z", 3)],
                          change_seen={"2027": "2026-12-26T16:00:00Z"},
                          last_run={"outcome": "ok", "duration_s": 12.5, "unknown": [1, 2]})},
    )

    # --- the watcher's group: a settled watcher -----------------------------------------------
    python("a settled watcher with every source in time is healthy",
           {**settled_watcher, **watcher_started, **healthy_watcher()})
    python(
        "a settled watcher judges no source of the tick",
        {**settled_watcher, **watcher_started, **healthy_watcher(),
         key("tick"): rec("tick", "2026-12-24T17:30:00Z", "2026-12-24T17:40:00Z",
                          [entry("write-failed", "manifest.json", "2026-12-26T17:00:00Z", "2026-12-26T17:00:00Z")])},
    )
    python(
        "the watcher late on a watch day 145 s after its last cycle",
        {**settled_watcher, **watcher_started, **healthy_watcher(),
         key("watcher"): rec("watcher", "2026-12-26T00:00:05Z", "2026-12-26T17:56:00Z")},
    )
    python(
        "the watcher is not late outside a watch window",
        {**settled_watcher, **watcher_started,
         **healthy_watcher(calendar("2026-12-26T17:59:50Z", OUT_OF_WINDOW)),
         key("watcher"): rec("watcher", "2026-12-26T00:00:05Z", "2026-12-26T09:00:00Z")},
    )
    python(
        "the starter late when the calendar is older than 150 s",
        {**settled_watcher, **watcher_started, **healthy_watcher(calendar("2026-12-26T17:55:00Z", IN_WINDOW))},
    )
    python(
        "the nightly pass late after 26 hours without a finish",
        {**settled_watcher, **watcher_started, **healthy_watcher(),
         key("watcher-nightly"): rec("watcher-nightly", "2026-12-25T10:00:00Z", "2026-12-25T10:40:00Z")},
    )
    python(
        "an unreadable calendar is record-unreadable",
        {**settled_watcher, **watcher_started,
         **{k: v for k, v in healthy_watcher().items() if k != failures.CALENDAR_KEY}},
        raw={failures.CALENDAR_KEY: '{"schema": 1, "watch_windows": [[1, 2, 3]], "written_ms": 1}'},
    )
    python(
        "the starter's own failure is failing",
        {**settled_watcher, **watcher_started, **healthy_watcher(),
         key("starter"): rec("starter", None, None,
                             [entry("purge-failed", "purge", "2026-12-26T17:50:00Z", "2026-12-26T17:51:00Z", 2)])},
    )

    # --- judging by the switch record (interface 3), written from the contract ---------------
    switch_started = {failures.STARTED_KEY: started(["writer-switch"], at="2026-12-26T18:20:00Z")}
    contract(
        "a switch inside its step's bound judges writer-switch alone",
        {SWITCH_RECORD: writer_fakes.record("switching", "drained", at="2026-12-26T18:20:00Z",
                                           bound_at="2026-12-26T18:50:00Z"),
         **switch_started, **healthy_tick(), key("tick"): rec("tick", "2026-12-26T17:00:00Z", "2026-12-26T17:10:00Z")},
        {"status": 200, "verdict": {"ok": True, "failing": [], "standing": [], "paused_until": None},
         "failures": {}},
        now="2026-12-26T18:49:59Z",
    )
    contract(
        "a switch past its step's bound is writer-switch late at the bound",
        {SWITCH_RECORD: writer_fakes.record("switching", "drained", at="2026-12-26T18:20:00Z",
                                           bound_at="2026-12-26T18:50:00Z"),
         **switch_started, **healthy_tick()},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("writer-switch", "late", at="2026-12-26T18:50:00Z")]},
         "failures": {}},
        now="2026-12-26T18:50:01Z",
    )
    contract(
        "a way back past its bound is writer-switch late, its record shown",
        {SWITCH_RECORD: writer_fakes.record("returning", "returned", at="2026-12-26T18:20:00Z",
                                           bound_at="2026-12-26T18:50:00Z"),
         **switch_started,
         key("writer-switch"): rec("writer-switch", None, None,
                                   notes=[entry("tba-unavailable", None, "2026-12-26T18:21:00Z", "2026-12-26T18:21:00Z")])},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("writer-switch", "late", at="2026-12-26T18:50:00Z")]},
         "failures": {"writer-switch": public(rec("writer-switch", None, None, notes=[
             entry("tba-unavailable", None, "2026-12-26T18:21:00Z", "2026-12-26T18:21:00Z")]))}},
        now="2026-12-26T19:50:00Z",
    )
    contract(
        "a switch record that does not parse is record-unreadable and judges nothing else",
        {**tick_started, key("tick"): rec("tick", "2026-12-26T17:00:00Z", "2026-12-26T17:10:00Z")},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("writer_state", "record-unreadable")]},
         "failures": {}},
        raw={SWITCH_RECORD: json.dumps(writer_fakes.record("tick", "settled", holder="required"))},
    )
    contract(
        "a judged source with no start is no-start",
        {failures.STARTED_KEY: started([s for s in TICK if s != "job-icon-update"]), **healthy_tick()},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("job-icon-update", "no-start")]},
         "failures": {k: public(v) for k, v in
                      ((s, healthy_tick()[key(s)]) for s in
                       ("tick", "cycle-current", "job-blob-collection", "job-tba-sweep", "job-team-refresh",
                        "job-icon-update"))}},
        since="2026-12-20T00:00:00Z",
    )
    old = "2026-12-19T17:57:00Z"
    contract(
        "after a way back, week-old finishes count from the judging start",
        {SWITCH_RECORD: writer_fakes.record("tick", "settled"),
         failures.STARTED_KEY: started(TICK, at="2026-12-26T17:50:00Z"),
         key("tick"): rec("tick", "2026-12-19T17:55:00Z", old),
         key("job-icon-update"): rec("job-icon-update", "2026-12-19T07:30:00Z", "2026-12-19T07:32:00Z")},
        {"status": 200, "verdict": {"ok": True, "paused_until": None, "standing": [], "failing": []},
         "failures": {"tick": public(rec("tick", "2026-12-19T17:55:00Z", old)),
                      "job-icon-update": public(rec("job-icon-update", "2026-12-19T07:30:00Z",
                                                    "2026-12-19T07:32:00Z"))}},
    )
    contract(
        "after a way back, the tick is late 15 minutes after its judging start",
        {SWITCH_RECORD: writer_fakes.record("tick", "settled"),
         failures.STARTED_KEY: started(TICK, at="2026-12-26T17:40:00Z"),
         key("tick"): rec("tick", "2026-12-19T17:55:00Z", old),
         key("job-icon-update"): rec("job-icon-update", "2026-12-19T07:30:00Z", "2026-12-19T07:32:00Z")},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("tick", "late", at="2026-12-26T17:55:00Z")]},
         "failures": {"tick": public(rec("tick", "2026-12-19T17:55:00Z", old)),
                      "job-icon-update": public(rec("job-icon-update", "2026-12-19T07:30:00Z",
                                                    "2026-12-19T07:32:00Z"))}},
    )
    contract(
        "a watcher that never cycled on a watch day is late from its judging start",
        {**settled_watcher, failures.STARTED_KEY: started(WATCHER, at="2026-12-26T17:57:00Z"),
         failures.CALENDAR_KEY: calendar("2026-12-26T17:59:50Z", IN_WINDOW)},
        {"status": 503, "verdict": {"ok": False, "paused_until": None, "standing": [],
                                    "failing": [item("watcher", "late", at="2026-12-26T17:59:25Z")]},
         "failures": {}},
    )
    contract(
        "the starter's calendar age counts from its judging start",
        {**settled_watcher, failures.STARTED_KEY: started(WATCHER, at="2026-12-26T17:59:00Z"),
         key("watcher"): rec("watcher", "2026-12-26T17:59:10Z", "2026-12-26T17:59:40Z"),
         failures.CALENDAR_KEY: calendar("2026-12-25T18:00:00Z", OUT_OF_WINDOW)},
        {"status": 200, "verdict": {"ok": True, "paused_until": None, "standing": [], "failing": []},
         "failures": {"watcher": public(rec("watcher", "2026-12-26T17:59:10Z", "2026-12-26T17:59:40Z"))}},
    )
    return cases


def _plant(case: Dict[str, Any]) -> None:
    store = site_store.reset_private_fake()
    for k, v in case["objects"].items():
        store.put(k, json.dumps(v, sort_keys=True).encode(), site_store.PRIVATE_CACHE, "application/json")
    for k, text in case["raw"].items():
        store.put(k, text.encode(), site_store.PRIVATE_CACHE, "application/json")


def _python_expect(case: Dict[str, Any]) -> Dict[str, Any]:
    """The Python verdict and public record for one case, restricted to the judged group."""
    _plant(case)
    record, _ = writer_state.read(site_store.PRIVATE_FAKE)
    group = writer_state.GROUPS[writer_state.judged_group(record)]
    keep_calendar = any(failures.SOURCES[s].late.get("rule") in ("watch-day", "calendar-age")
                        for s in group if s in failures.SOURCES)
    shared = {"_started", "pause"} | ({"calendar"} if keep_calendar else set())
    saved = (os.environ.get("WATCHER_RUNS"), failures.now, constants.CURR_YEAR)
    os.environ["WATCHER_RUNS"] = "starter"
    now = failures.parse_iso(case["now"])
    failures.now = lambda: now  # type: ignore[assignment]
    constants.CURR_YEAR = case["curr_year"]
    try:
        v = failures.verdict(now, None if case["since"] is None else failures.parse_iso(case["since"]))
        shown = failures.public_record()
    finally:
        if saved[0] is None:
            del os.environ["WATCHER_RUNS"]
        else:
            os.environ["WATCHER_RUNS"] = saved[0]
        failures.now = saved[1]  # type: ignore[assignment]
        constants.CURR_YEAR = saved[2]
    failing = [asdict(i) for i in v.failing if i.source in group or i.source in shared]
    standing = [asdict(i) for i in v.standing if i.source in group or i.source in shared]
    return {
        "status": 503 if failing else 200,
        "verdict": {"ok": not failing, "failing": failing, "standing": standing, "paused_until": v.paused_until},
        "failures": {k: shown[k] for k in shown if k in group},
    }


ABOUT = (
    "The failure check's vectors (the watcher-in-production plan, interface 11), made by "
    "backend/tests/test_failure_check_vectors.py (python -m tests.test_failure_check_vectors from backend/). "
    "Each case: the private bucket's objects (`objects`, written as JSON; `raw`, written as text), the current "
    "season, the time `now` and `since`; `expect` is the failure check's status, its verdict (`checked` is `now`), "
    "/info's FAILURES and the Sentry title of each failing item, in order. A case `from: python` was made by the Python verdict, run with every source's record "
    "read and restricted to the group the switch record judges; `from: contract` was written from interface 3 "
    "and writer_state_contract.json's `judged`, because the Python verdict does not yet judge by the switch "
    "record. api-worker/test/failure_check/vectors.test.ts holds the API Worker to every case."
)


# The Sentry titles of the items only the judging by the switch record makes (interface 3),
# which failures.check_title does not yet know.
CONTRACT_TITLES = {
    ("writer-switch", "late"): "Writer switch late: the switch record's step has passed its bound (writer-switch)",
    ("writer_state", "record-unreadable"): "Failure record unreadable: watcher/writer_state.json",
}


def _title(i: Dict[str, Any]) -> str:
    """The Sentry title the failure check's alert gives a newly failing item."""
    if i["reason"] == "no-start":
        return f"Source not judged: {i['source']} has no judging start in {failures.STARTED_KEY}"
    known = CONTRACT_TITLES.get((i["source"], i["reason"]))
    return known if known is not None else failures.check_title(failures.Item(**i))


def make() -> Dict[str, Any]:
    out = []
    for case in _cases():
        made = dict(case)
        if case["from"] == "python":
            made["expect"] = _python_expect(case)
        made["expect"] = dict(made["expect"])
        made["expect"]["verdict"] = {**made["expect"]["verdict"], "checked": case["now"]}
        made["expect"]["titles"] = [_title(i) for i in made["expect"]["verdict"]["failing"]]
        out.append(made)
    return {"about": ABOUT, "cases": out}


def _text(vectors: Dict[str, Any]) -> str:
    return json.dumps(vectors, indent=1, sort_keys=True) + "\n"


def test_the_vectors_are_what_the_python_verdict_and_the_contract_make(private):
    assert VECTORS.read_text() == _text(make()), "run python -m tests.test_failure_check_vectors from backend/"


def test_every_case_has_a_distinct_name_and_both_kinds_are_held():
    names = [c["name"] for c in _cases()]
    assert len(names) == len(set(names))
    assert {c["from"] for c in _cases()} == {"python", "contract"}


if __name__ == "__main__":
    VECTORS.write_text(_text(make()))
    print(f"wrote {VECTORS} ({len(_cases())} cases)", file=sys.stderr)
