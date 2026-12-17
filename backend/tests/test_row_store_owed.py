"""What the publish step owes the row store from phase 3 (interfaces 16.8; the plan's
"Differences from the approved design", item 11): each tick pays the debts of the live
seasons and of the teams table within the send's budget, after its probe, under the
pipeline lock; a live debt older than ``send.OWED_LIVE_S`` (three ticks) is the failure
``row-store-owed``; a past season's debt is the daily sweep's and fails after
``send.OWED_MAX_S`` (26 h), as in phase 2."""

import pytest
from fastapi import BackgroundTasks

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
    holder = type("Paid", (), {"calls": [], "cost": 0.0, "ok": True})()

    def publish(year, objs, teams, *, only=None, budget=True, budget_left_s=None):
        entry = "teams" if only == ("teams",) else str(year)
        holder.calls.append((entry, budget, budget_left_s))
        clock.t += holder.cost
        return holder.ok

    monkeypatch.setattr(sd, "publish_rows", publish)
    monkeypatch.setattr(rs, "objs_from_tables", lambda year: {})
    monkeypatch.setattr(rs, "teams_from_tables", lambda: [])
    monkeypatch.setattr(rs, "newest_season", lambda: constants.CURR_YEAR)
    return holder


@pytest.fixture
def tick(monkeypatch):
    """The tick's gate with its probes and the live copies stood in for; ``tick.order``
    records the probes and the payments in turn."""
    order = []
    monkeypatch.setattr(router, "_sync_live_copies", lambda: None)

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
        ("tick", "fail", "row-store-owed", f"row_store/{curr}"),
        ("tick", "fail", "row-store-owed", "row_store/teams"),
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
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{trail}")]


def test_a_publish_judges_a_live_debt_by_owed_live_s(gcs, failures_seen):
    # Every publish judges the whole ledger by the same two bounds (here the past
    # season's publish, which owes nothing itself).
    curr = constants.CURR_YEAR
    record.write_owed("main", _ledger(**{f"y{curr}": sd.OWED_LIVE_S + 1, f"y{PAST}": sd.OWED_LIVE_S + 1}))
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        sd.record_owed("main", PAST, {"year": (0, 0)}, run)
    assert _owed_failures(failures_seen) == [("job-reprocess", "fail", "row-store-owed", f"row_store/{curr}")]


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
    assert _owed_failures(failures_seen) == [("tick", "fail", "row-store-owed", f"row_store/{curr}")]
