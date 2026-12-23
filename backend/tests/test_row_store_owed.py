"""What the publish step owes the row store from phase 3 (interfaces 16.8; the plan's
"Differences from the approved design", item 11): each tick pays the debts of the live
seasons and of the teams table within the send's budget, after its probe, under the
pipeline lock; a live debt older than ``send.OWED_LIVE_S`` (three ticks) is the failure
``row-store-owed``; a past season's debt is the daily sweep's and fails after
``send.OWED_MAX_S`` (26 h), as in phase 2."""

import threading

import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

import src.constants as constants
import src.data.main as data_main
import src.data.router as router
import src.google.storage as storage
from src import failures
from src.data.pipeline_lock import PIPELINE_LOCK
from src.row_store import client as rc
from src.row_store import record
from src.row_store import rows as rs
from src.row_store import send as sd
from tests.fake_gcs import FakeBucket

# The pipeline's real row store step, not conftest's recorder.
pytestmark = pytest.mark.row_store_step

NOW = 2_000_000_000.0
PAST = 2019


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "15")
    return c


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(sd, "_now", lambda: NOW)
    return bucket


@pytest.fixture
def paid(monkeypatch, clock):
    """The payments made, ``(entry, budget left)``, each costing ``paid.cost`` seconds of
    the clock and answering ``paid.ok``; the seasons' objects read from no table."""
    holder = type("Paid", (), {"calls": [], "cost": 0.0, "ok": True, "changed_only": []})()

    def publish(
        year, objs, teams, *, only=None, budget=True, budget_left_s=None, changed_only=False, tables=None, payment=None
    ):
        entry = "teams" if only == ("teams",) else str(year)
        holder.calls.append((entry, budget, budget_left_s))
        holder.changed_only.append(changed_only)
        clock.t += holder.cost
        return holder.ok

    monkeypatch.setattr(sd, "publish_rows", publish)
    monkeypatch.setattr(sd.duck, "snapshot", lambda: ("the tables", 1))
    monkeypatch.setattr(rs, "objs_from_tables", lambda year, base=None: {})
    monkeypatch.setattr(rs, "arrow_from_tables", lambda year, names, base=None: {})
    monkeypatch.setattr(rs, "teams_from_tables", lambda base=None: [])
    monkeypatch.setattr(rs, "newest_season", lambda base=None: constants.CURR_YEAR)
    return holder


@pytest.fixture
def tick(monkeypatch):
    """The tick's gate with its probes and the live copies stood in for; ``tick.order``
    records the probes and the payments in turn."""
    order = []
    monkeypatch.setattr(router, "_sync_live_copies", lambda: None)
    # A minute no daily job starts at, so no tick here yields to one (the tests that need
    # one set it).
    from datetime import datetime, timezone

    monkeypatch.setattr(router, "_utc_now", lambda: datetime(2026, 12, 18, 12, 10, 0, tzinfo=timezone.utc))

    def curr_probe(background_tasks):
        order.append("probe")
        return {"status": "skipped"}

    def trailing_probe(background_tasks, curr_cycle_started=False):
        order.append("trailing-probe")
        return {"trailing": None, "chain": False}

    monkeypatch.setattr(router, "_curr_year_gate", curr_probe)
    monkeypatch.setattr(router, "_schedule_trailing_and_chain", trailing_probe)
    real = sd.pay_owed

    def pay(*a, **k):
        order.append("pay")
        return real(*a, **k)

    monkeypatch.setattr(router.sweep, "pay_owed", pay)
    return type("Tick", (), {"order": order})()


def _ledger(**ages):
    """Entries owed for these ages in seconds (key ``y2026`` for season 2026)."""
    return {
        k.lstrip("y"): {"since": NOW - age, "rows": 10, "changed": 2} for k, age in ages.items()
    }


def _owed_failures(failures_seen):
    return [s for s in failures_seen if s[1] == "fail" and s[2] == "row-store-owed"]


def test_each_tick_pays_the_debts_of_the_live_seasons_and_of_the_teams_table_within_the_budget_after_its_probe(
    gcs, paid, tick, trailing_open, clock, failures_seen
):
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    record.write_owed("main", {
        str(curr): {"since": NOW - 300, "rows": 10, "changed": 2},
        str(trail): {"since": NOW - 200, "rows": 10, "changed": 2},
        "teams": {"since": NOW - 100, "rows": 3, "changed": 3},
        str(PAST): {"since": NOW - 400, "rows": 10, "changed": 2},
    })
    paid.cost = 7.0
    result = router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert result["status"] == "skipped"
    # After both probes; the live seasons and the teams, oldest debt first, never the past
    # season's (the daily sweep's); each within what is left of one budget of 15 s.
    assert tick.order == ["probe", "trailing-probe", "pay"]
    assert paid.calls == [(str(curr), True, 15.0), (str(trail), True, 8.0), ("teams", True, 1.0)]


def test_a_tick_s_payments_end_when_the_budget_is_spent(gcs, paid, tick, trailing_open, clock):
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    record.write_owed("main", _ledger(**{f"y{curr}": 300, f"y{trail}": 200, "teams": 100}))
    paid.cost = 8.0
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert [c[0] for c in paid.calls] == [str(curr), str(trail)]


def test_a_tick_s_payments_stop_at_the_first_payment_that_fails(gcs, paid, tick, trailing_open, clock):
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    record.write_owed("main", _ledger(**{f"y{curr}": 300, f"y{trail}": 200, "teams": 100}))
    paid.ok = False
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert [c[0] for c in paid.calls] == [str(curr)]


def test_a_tick_pays_only_rows_whose_inputs_changed_and_never_reads_for_a_release_s_rebuild(
    gcs, paid, tick, trailing_open, clock, monkeypatch, failures_seen
):
    # Settled after the preparatory ship: a release's rebuild (changed 0) is the season's
    # next publish's and the daily sweep's; a tick spends nothing on it, not even the read
    # of the season's tables (5 to 9 s in production on Thu 2026-12-17).
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    record.write_owed("main", {
        str(trail): {"since": NOW - 600, "rows": 40293, "changed": 0, "changed_since": None},
        str(curr): {"since": NOW - 300, "rows": 900, "changed": 4, "changed_since": NOW - 300},
    })
    reads = []
    monkeypatch.setattr(rs, "objs_from_tables", lambda year, base=None: (reads.append(year), {})[1])
    with failures.run("tick") as run:
        sd.pay_owed(store="main", live_only=True)
    assert reads == [curr]
    assert paid.calls == [(str(curr), True, 15.0)] and paid.changed_only == [True]
    assert not run.failed

    # Only a release's rebuild owed: the tick reads nothing and pays nothing.
    record.write_owed("main", {str(trail): {"since": NOW - 600, "rows": 40293, "changed": 0, "changed_since": None}})
    reads.clear()
    paid.calls.clear()
    with failures.run("tick") as run:
        sd.pay_owed(store="main", live_only=True)
    assert (reads, paid.calls, run.figures["row_store_owed_read_s"]) == ([], [], 0.0)
    assert _owed_failures(failures_seen) == []


def test_a_live_entry_past_both_bounds_is_two_failures_each_naming_its_bound(gcs, failures_seen):
    curr = constants.CURR_YEAR
    record.write_owed("main", {
        str(curr): {"since": NOW - sd.OWED_MAX_S - 1, "rows": 50, "changed": 5, "changed_since": NOW - 1000},
    })
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, NOW)
    assert [s[3] for s in _owed_failures(failures_seen)] == [f"row_store/{curr}", f"row_store/{curr}/changed"]
    # The texts a person reads name the bound that applied to each.
    assert failures.title("tick", "row-store-owed", f"row_store/{curr}/changed").startswith(
        "Row store behind for over 15 min:"
    )
    assert failures.title("tick", "row-store-owed", f"row_store/{curr}").startswith("Row store behind for over 26 h:")
    assert failures.run_lines.phrase("row-store-owed", f"row_store/{curr}/changed") == (
        f"the row store has been owed row_store/{curr}/changed for over 15 min"
    )
    assert failures.run_lines.phrase("row-store-owed", f"row_store/{curr}") == (
        f"the row store has been owed row_store/{curr} for over 26 h"
    )


def test_the_step_keeps_the_held_objects_out_of_the_collector_while_it_runs_and_gives_them_back():
    import gc

    held = object()  # noqa: F841 (an object the process holds)
    assert gc.get_freeze_count() == 0
    with sd._collector_frozen():
        assert gc.get_freeze_count() > 0
        with sd._collector_frozen():  # a tick's payment holding a publish
            pass
        assert gc.get_freeze_count() > 0
    assert gc.get_freeze_count() == 0
    with pytest.raises(RuntimeError):
        with sd._collector_frozen():
            raise RuntimeError("a step that raised")
    assert gc.get_freeze_count() == 0


def test_the_failure_s_words_for_the_two_bounds_are_send_s_bounds():
    assert failures.run_lines.OWED_BOUNDS == {
        sd.CHANGED_PART: f"{sd.OWED_LIVE_S // 60} min",
        "debt": f"{sd.OWED_MAX_S // 3600} h",
    }


def test_a_tick_with_no_probe_due_pays_the_live_debts_too(gcs, paid, tick, clock, monkeypatch):
    # Between hourly probes no cycle publishes, so only the tick brings a live debt in
    # within OWED_LIVE_S.
    monkeypatch.setattr(router, "_probe_due_now", lambda: False)
    record.write_owed("main", _ledger(**{f"y{constants.CURR_YEAR}": 300}))
    result = router.update_curr_year_site_endpoint(BackgroundTasks())
    assert result["reason"] == "idle"
    assert tick.order == ["pay"]
    assert [c[0] for c in paid.calls] == [str(constants.CURR_YEAR)]


def test_a_tick_with_nothing_owed_pays_nothing(gcs, paid, tick, clock):
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert paid.calls == []


def test_a_debt_of_a_live_season_or_of_the_teams_table_older_than_owed_live_s_records_row_store_owed(
    gcs, paid, tick, clock, failures_seen
):
    assert sd.OWED_LIVE_S == 900
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    # The trailing window is closed: the trailing season is a past one, the sweep's.
    record.write_owed("main", _ledger(**{
        f"y{curr}": sd.OWED_LIVE_S + 1, "teams": sd.OWED_LIVE_S + 1, f"y{trail}": sd.OWED_LIVE_S + 1,
    }))
    paid.ok = False
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert _owed_failures(failures_seen) == [
        ("tick", "fail", "row-store-owed", f"row_store/{curr}/changed"),
        ("tick", "fail", "row-store-owed", "row_store/teams/changed"),
    ]


def test_a_live_debt_at_owed_live_s_is_not_yet_a_failure(gcs, paid, tick, clock, failures_seen):
    record.write_owed("main", _ledger(**{f"y{constants.CURR_YEAR}": sd.OWED_LIVE_S, "teams": 60}))
    paid.ok = False
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert _owed_failures(failures_seen) == []


def test_the_trailing_season_s_debt_is_live_while_its_window_is_open(
    gcs, paid, tick, trailing_open, clock, failures_seen
):
    trail = constants.CURR_YEAR - 1
    record.write_owed("main", _ledger(**{f"y{trail}": sd.OWED_LIVE_S + 1}))
    paid.ok = False
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{trail}/changed")]


def test_a_publish_judges_a_live_debt_by_owed_live_s(gcs, failures_seen):
    # Every publish judges the whole ledger by the same two bounds (here the past
    # season's publish, which owes nothing itself).
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": sd.OWED_LIVE_S + 1, f"y{PAST}": sd.OWED_LIVE_S + 1}))
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        sd.record_owed("main", PAST, {"year": (0, 0)}, run)
    assert _owed_failures(failures_seen) == [
        ("job-reprocess", "fail", "row-store-owed", f"row_store/{curr}/changed")
    ]


def test_a_debt_of_a_past_season_is_paid_by_the_daily_sweep_and_is_row_store_owed_after_owed_max_s(
    gcs, paid, tick, clock, failures_seen, monkeypatch
):
    assert sd.OWED_MAX_S == 26 * 3600
    record.write_owed("main", _ledger(**{f"y{PAST}": sd.OWED_MAX_S + 1, "y2018": sd.OWED_MAX_S}))
    paid.ok = False
    # The tick pays no past season and judges it by the 26 h bound.
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert paid.calls == []
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{PAST}")]

    # The daily sweep pays every entry with no budget, oldest first.
    failures_seen.clear()
    paid.ok = True
    monkeypatch.setattr(sd, "_answers_within_budget", lambda entry, run: True)
    with failures.run("job-tba-sweep", long=True):
        sd.pay_owed()
    assert paid.calls == [(str(PAST), False, None), ("2018", False, None)]


def test_rows_owed_only_because_the_code_changed_are_judged_by_owed_max_s_and_a_real_change_by_owed_live_s(
    gcs, failures_seen
):
    # The review of phase 3, finding 1 (ruled Thu 2026-12-17): a row whose inputs did not
    # change answers a client the same before and after its rebuild, so a release's
    # rebuild owed is not an API lagging the pages; a row whose inputs changed is.
    curr = constants.CURR_YEAR
    record.write_owed("main", {
        str(curr): {"since": NOW - sd.OWED_LIVE_S - 600, "rows": 40000, "changed": 0, "changed_since": None},
        "teams": {"since": NOW - sd.OWED_LIVE_S - 600, "rows": 8000, "changed": 0, "changed_since": None},
    })
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, NOW)
    assert _owed_failures(failures_seen) == []

    # The same rebuild owed for 26 h is a failure all the same: the sweep pays it daily.
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, NOW + sd.OWED_MAX_S)
    assert [s[3] for s in _owed_failures(failures_seen)] == [f"row_store/{curr}", "row_store/teams"]


def test_a_real_change_owed_beside_a_release_s_rebuild_is_judged_from_when_it_was_first_owed(
    gcs, failures_seen, monkeypatch
):
    curr = constants.CURR_YEAR
    with failures.run("tick") as run:
        # A release's rebuild owed since NOW, then, ten minutes on, a real change too.
        sd.record_owed("main", curr, {"matches": (40000, 0)}, run)
    later = NOW + 600
    monkeypatch.setattr(sd, "_now", lambda: later)
    with failures.run("tick") as run:
        sd.record_owed("main", curr, {"matches": (30000, 5)}, run)
    entry = record.read_owed("main")[str(curr)]
    assert (entry["since"], entry["changed"], entry["changed_since"]) == (NOW, 5, later)
    # Fifteen minutes after the change was first owed, not after the rebuild began.
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, later + sd.OWED_LIVE_S)
    assert _owed_failures(failures_seen) == []
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, later + sd.OWED_LIVE_S + 1)
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{curr}/changed")]


def test_a_ledger_written_before_changed_since_was_kept_judges_its_changed_rows_from_since(gcs, failures_seen):
    # The ledger of the release before the phase 3 join holds no changed_since: its
    # changed rows can be no older than the debt itself, so since is their bound.
    curr = constants.CURR_YEAR
    record.write_owed("main", {str(curr): {"since": NOW - sd.OWED_LIVE_S - 1, "rows": 10, "changed": 2}})
    assert record.read_owed("main")[str(curr)]["changed_since"] == NOW - sd.OWED_LIVE_S - 1
    with failures.run("tick") as run:
        sd.judge_owed(record.read_owed("main"), run, NOW)
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{curr}/changed")]


def test_the_tick_s_read_of_the_tables_is_inside_its_budget_and_is_a_run_figure(gcs, paid, tick, clock, monkeypatch):
    # The review of phase 3, finding 2: the season's read from the tables counts against
    # the one budget, and its length is the run figure row_store_owed_read_s.
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": 300}))

    def read(year, base=None):
        clock.t += 10.0
        return {}

    monkeypatch.setattr(rs, "objs_from_tables", read)
    with failures.run("tick") as run:
        sd.pay_owed(store="main", live_only=True)
    assert paid.calls == [(str(curr), True, 5.0)]
    assert run.figures["row_store_owed_read_s"] == 10.0

    # A read that spends the whole budget sends nothing; the debt stays, its age counting.
    paid.calls.clear()
    monkeypatch.setattr(rs, "objs_from_tables", lambda year, base=None: (setattr(clock, "t", clock.t + 16.0), {})[1])
    with failures.run("tick") as run:
        sd.pay_owed(store="main", live_only=True)
    assert paid.calls == []
    assert run.figures["row_store_owed_read_s"] == 16.0
    assert str(curr) in record.read_owed("main")


def test_a_tick_starts_a_later_season_s_read_only_while_more_is_left_than_its_slowest_read(
    gcs, paid, tick, trailing_open, clock, monkeypatch, capsys
):
    """A read cannot be cut short once begun: after a season's read of 8 s and a payment of
    1 s, 6 s of 15 are left, less than that read, so the second season's read is not begun
    and the tick ends inside its budget. The first read of a tick always starts."""
    curr, trail = constants.CURR_YEAR, constants.CURR_YEAR - 1
    record.write_owed("main", _ledger(**{f"y{curr}": 300, f"y{trail}": 200}))
    reads = []

    def read(year, base=None):
        reads.append(year)
        clock.t += 8.0
        return {}

    monkeypatch.setattr(rs, "objs_from_tables", read)
    paid.cost = 1.0
    with failures.run("tick"):
        sd.pay_owed(store="main", live_only=True)
    assert reads == [curr] and [c[0] for c in paid.calls] == [str(curr)]
    assert "stopped before" in capsys.readouterr().out
    assert clock.t - 1000.0 == 9.0


def test_one_slow_read_leaves_every_later_tick_free_to_pay(gcs, paid, tick, clock, monkeypatch):
    """The review of PR 140, High 2: a read's price kept from tick to tick sealed itself. A
    process's first read of 9 s; then 30 ticks with fast reads each read and pay."""
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": 300}))
    cost = {"read": 9.0}

    def read(year, base=None):
        clock.t += cost["read"]
        return {}

    monkeypatch.setattr(rs, "objs_from_tables", read)
    paid.cost = 4.5
    with failures.run("tick"):
        sd.pay_owed(store="main", live_only=True)
    cost["read"] = 2.0
    for _ in range(30):
        clock.t += 300
        with failures.run("tick"):
            sd.pay_owed(store="main", live_only=True)
    assert len(paid.calls) == 31


class OpenRequests:
    """The app behind a count of the requests open: a request is open from its arrival
    until its answer's last byte is handed on, as Cloud Run counts it. Work Starlette runs
    after the answer (a route's background tasks) runs with the request closed, where a
    processor throttled between requests gives it next to no time (the match-day
    rehearsal's payment of Tue 2026-12-22: a read of 2 to 9 s took 31 minutes)."""

    def __init__(self, app):
        self.app = app
        self.open = 0
        self._lock = threading.Lock()

    def _close(self):
        with self._lock:
            self.open -= 1

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with self._lock:
            self.open += 1
        answered = []

        async def counted(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False) and not answered:
                answered.append(True)
                self._close()

        try:
            await self.app(scope, receive, counted)
        finally:
            if not answered:
                self._close()


@pytest.fixture
def served(monkeypatch):
    """The tick's and the pipeline's routes behind ``OpenRequests``, with the server's own
    calls (``requests.get`` to ``BACKEND_URL``) made to the same app, each a request of its
    own, as Cloud Run serves them."""
    monkeypatch.setenv("BACKEND_URL", "https://server.test")
    monkeypatch.setenv("RELEASE_COMMIT", "0123456789abcdef0123456789abcdef01234567")
    app = FastAPI()
    app.include_router(router.data_router, prefix="/v3/data")
    app.include_router(router.site_router, prefix="/v3/site")
    counted = OpenRequests(app)
    calls = []

    def get(url, headers=None, **kwargs):
        path = url.removeprefix("https://server.test")
        calls.append(path)
        return TestClient(counted, raise_server_exceptions=True).get(path, headers=headers)

    monkeypatch.setattr(router.requests, "get", get)
    return type("Served", (), {"app": counted, "calls": calls, "client": TestClient(counted)})()


def test_a_tick_that_schedules_a_cycle_pays_after_the_cycle_inside_a_request_of_its_own(
    gcs, paid, tick, clock, monkeypatch, served, failures_seen
):
    # The review of phase 3, finding 2: the cycle publishing new scores to the pages goes
    # first; the payment follows it, in a run of the tick's own, and reads the tables the
    # cycle left. Both run inside an open request (the cycle's self-call, then the
    # payment's), never after the tick has answered: the 14:35 tick of the match-day
    # rehearsal, Tue 2026-12-22, whose payment ran after its answer and held the pipeline
    # lock for 31 minutes.
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": 300}))

    def scheduling_probe(background_tasks):
        tick.order.append("probe")
        router._start(background_tasks, router.update_curr_year_background)
        return {"status": "backgrounded"}

    def cycle(partial, tba_partial):
        tick.order.append(("cycle", served.app.open))

    real_pay = router.sweep.pay_owed

    def pay(*a, **k):
        tick.order.append(("pay-open", served.app.open))
        return real_pay(*a, **k)

    monkeypatch.setattr(router, "_curr_year_gate", scheduling_probe)
    monkeypatch.setattr(router, "update_curr_year", cycle)
    monkeypatch.setattr(router.sweep, "pay_owed", pay)
    answer = served.client.get("/v3/site/update_curr_year?force=true")
    assert answer.status_code == 200 and answer.json()["status"] == "backgrounded"
    # Each piece of work saw a request open: the tick's had answered, so its own.
    assert tick.order == ["probe", "trailing-probe", ("cycle", 1), ("pay-open", 1), "pay"]
    assert served.calls == ["/v3/data/update_curr_year", "/v3/data/pay_owed"]
    assert [c[0] for c in paid.calls] == [str(curr)]
    assert served.app.open == 0
    # The payment is a tick run of its own, as before; the cycle's is the cycle's.
    assert [s for s, what, _, _ in failures_seen if what == "start"] == ["tick", "cycle-current", "tick"]


def test_a_route_s_background_tasks_are_only_the_server_s_own_calls():
    """Starlette runs a route's background tasks after its answer, where the processor is
    throttled: so a background task may only send one of the server's own calls, whose
    work runs inside a request of its own (``test_pipeline_user_agent.py`` holds each to
    the pipeline's user agent). Every ``add_task`` and ``_start`` in ``src`` names one."""
    import ast
    from pathlib import Path

    src = Path(router.__file__).resolve().parents[1]
    self_calls = {
        "update_curr_year_background",
        "update_trailing_year_background",
        "close_trailing_year_background",
        "reset_curr_year_background",
        "pay_owed_background",
    }
    named = []
    for path in src.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not (isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            if name not in ("add_task", "_start"):
                continue
            index = 1 if name == "_start" else 0
            target = node.args[index]
            label = target.id if isinstance(target, ast.Name) else ast.dump(target)
            named.append((path.name, label))
    # _start's own add_task passes on what its callers named.
    assert sorted(set(named) - {("router.py", "call")}) == sorted(
        {("router.py", n) for n in self_calls}
    )


@pytest.mark.parametrize("minute", ["04:30", "05:30", "06:30", "07:30"])
def test_a_tick_at_a_daily_job_s_minute_pays_nothing_so_the_job_finds_the_lock_free(
    gcs, paid, tick, clock, monkeypatch, minute
):
    # The review of phase 3, finding 7: each daily job starts at the second of a tick and
    # skips its day when it finds the pipeline lock held; at its minute the tick yields.
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": 300}))
    hour, mins = (int(x) for x in minute.split(":"))
    from datetime import datetime, timezone

    monkeypatch.setattr(router, "_utc_now", lambda: datetime(2026, 12, 18, hour, mins, 2, tzinfo=timezone.utc))
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert paid.calls == []
    # The next tick, five minutes on, pays.
    monkeypatch.setattr(router, "_utc_now", lambda: datetime(2026, 12, 18, hour, mins + 5, 2, tzinfo=timezone.utc))
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert [c[0] for c in paid.calls] == [str(curr)]


def test_a_tick_whose_payment_fails_answers_500_and_leaves_the_hourly_probe_as_it_was(
    gcs, paid, tick, clock, monkeypatch
):
    # The phase 3 review's finding 2, "Also": a row store that is down is the row store's
    # failure, recorded; it is no reason to probe TBA at every tick.
    record.write_owed("main", _ledger(**{f"y{constants.CURR_YEAR}": 300}))
    paid.ok = False

    def failing(
        year, objs, teams, *, only=None, budget=True, budget_left_s=None, changed_only=False, tables=None, payment=None
    ):
        failures.current().fail("row-store-failed", f"row_store/year/{year}")
        return False

    monkeypatch.setattr(sd, "publish_rows", failing)
    monkeypatch.setattr(router, "_last_probe_mono", 123.0)
    result = router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert result.status_code == 500
    assert router._last_probe_mono != float("-inf")


def test_the_daily_jobs_minutes_are_read_from_their_schedules():
    assert router.daily_job_minutes() == {(4, 30), (5, 30), (6, 30), (7, 30)}


def test_a_tick_that_finds_the_pipeline_lock_held_pays_nothing_and_the_debt_s_age_keeps_counting(
    gcs, paid, tick, clock, failures_seen, monkeypatch
):
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": 300}))
    before = record.read_owed("main")
    # Another holder (a cycle on another thread) has the lock once the tick is past its
    # opening check.
    with failures.run("tick"):
        assert PIPELINE_LOCK.acquire(blocking=False)
        try:
            router._gate(BackgroundTasks(), True)
        finally:
            PIPELINE_LOCK.release()
    assert paid.calls == []
    assert record.read_owed("main") == before

    # Ten minutes on, its debt is past the bound: the age counted from when it began.
    monkeypatch.setattr(sd, "_now", lambda: NOW + 601)
    paid.ok = False
    router.update_curr_year_site_endpoint(BackgroundTasks(), force=True)
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{curr}/changed")]
