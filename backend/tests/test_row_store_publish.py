"""The publish step in the pipeline (interfaces, section 6.3; the plan's decision 6):
it runs after every prepared file and the snapshot, at five places, and a row store
that refuses or does not answer costs the run nothing but its failure on record.

Through ``process_year`` (and ``publish_curr_year``, ``refresh_teams``) with every
step before the publish stood in for, the row store's fake behind the real client,
and the fake Google bucket for the last-sent record."""

import json
from pathlib import Path

import pytest
import requests
from requests.adapters import BaseAdapter

import src.constants as constants
import src.data.main as data_main
import src.google.storage as storage
from src import failures
from src.db_duckdb import main as duck
from src.google.snapshot import Loaded
from src.row_store import boards
from src.row_store import client as rc
from src.row_store import rows as rs
from src.row_store.schema import schema
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore

# The pipeline's real row store step, not conftest's recorder.
pytestmark = pytest.mark.row_store_step

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"
FIXTURE = Path(__file__).parent / "data" / "api_fixture"
PAST = 2019


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Store(BaseAdapter):
    """The row store's fake behind a transport: each call costs ``cost`` seconds of the
    clock; ``refuse_at`` (call index -> status) answers instead; ``hang`` makes every
    call go unanswered for its whole time-out."""

    def __init__(self, fake, clock, cost=0.0, refuse_at=None, hang=False, answer_at=None, refuse_path=None):
        self.inner = fake.adapter()
        self.clock = clock
        self.cost = cost
        self.refuse_at = dict(refuse_at or {})
        self.hang = hang
        # call index -> a 200 answer's JSON body in place of the fake's
        self.answer_at = dict(answer_at or {})
        # (path start, status): every call whose path starts so is answered that status
        self.refuse_path = refuse_path
        self.calls = []

    def send(self, request, **kwargs):  # type: ignore[override]
        i = len(self.calls)
        self.calls.append((request.method, request.path_url, json.loads(request.body) if request.body else None))
        if self.hang:
            self.clock.t += kwargs["timeout"]
            raise requests.exceptions.ConnectTimeout("no answer")
        if self.cost > kwargs["timeout"]:
            # Not answered within the call's time-out, as the transport would see it.
            self.clock.t += kwargs["timeout"]
            raise requests.exceptions.ReadTimeout("no answer in time")
        self.clock.t += self.cost
        status = self.refuse_at.get(i)
        if self.refuse_path is not None and request.path_url.split("/_row-store/main", 1)[1].startswith(self.refuse_path[0]):
            status = self.refuse_path[1]
        if status is not None or i in self.answer_at:
            response = requests.Response()
            response.status_code = status or 200
            response._content = b'{"detail":"refused"}' if status else json.dumps(self.answer_at[i]).encode()
            response.request = request
            return response
        return self.inner.send(request, **kwargs)

    def close(self):
        return None


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setattr(rc, "_sleep", c.sleep)
    return c


@pytest.fixture
def fake():
    return FakeRowStore(TOKEN)


@pytest.fixture
def transport(monkeypatch, fake, clock):
    """Settings on, the fake mounted; returns a holder whose ``adapter`` a test may
    replace."""
    monkeypatch.setenv("ROW_STORE_URL", URL)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.setenv("ROW_STORE_RETRY_S", "1")
    monkeypatch.setenv("ROW_STORE_TIMEOUT_S", "10")
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "15")
    holder = type("Holder", (), {})()
    holder.adapter = Store(fake, clock)

    def session():
        s = requests.Session()
        s.mount(URL, holder.adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    return holder


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


@pytest.fixture
def season(monkeypatch):
    """Seasons read from the API fixture, every match on the boards' columns (W2's
    real columns are W2's tests')."""
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    extra = [c for c, _ in schema()["extra"]["matches"]]
    monkeypatch.setattr(
        boards, "season_board_columns",
        lambda year, objs: {k: {c: (0.0 if c.startswith("nb_") else None) for c in extra} for k in objs[4]},
    )

    def objs(year, matches=None):
        o = rs.objs_from_tables(year)
        if matches is not None:
            keep = sorted(o[4])[:matches]
            o[4].clear()
            o[4].update({k: m for k, m in rs.objs_from_tables(year)[4].items() if k in keep})
        return o

    return objs


@pytest.fixture
def pipeline(monkeypatch):
    """process_year with every step before the publish stood in for; ``order`` records
    every write in turn."""
    order = []
    given = {}

    def fake_tba(year_num, teams, objs_in, partial, cache):
        src = given[year_num]
        return [], src

    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "process_year_tba", fake_tba)
    monkeypatch.setattr(data_main, "apply_locations", lambda objs, year: None)
    monkeypatch.setattr(data_main, "process_year_avg", lambda year_obj, m: year_obj)
    monkeypatch.setattr(data_main, "process_year_wins", lambda o: o)
    monkeypatch.setattr(data_main, "process_year_epa", lambda o, aty: o)
    monkeypatch.setattr(data_main, "run_invariants", lambda o, y: order.append("invariants"))
    monkeypatch.setattr(data_main.tba_cache, "hydrate", lambda y: None)
    monkeypatch.setattr(data_main.tba_cache, "persist", lambda: order.append("persist"))
    for name in (
        "write_parquet", "render_site_blobs", "publish_past_year", "publish_records", "publish_events_order",
        "trailing_publish", "write_snapshot", "publish_home",
    ):
        monkeypatch.setattr(data_main, name, lambda *a, _n=name, **k: order.append(_n) or {})

    def build_parquet(*a, **k):
        order.append("build_parquet")
        return BUILT

    monkeypatch.setattr(data_main, "build_parquet", build_parquet)

    def write_objs(*a, **k):
        order.append("write_objs_storage")

    monkeypatch.setattr(data_main, "write_objs_storage", write_objs)
    holder = type("Pipeline", (), {"order": order, "given": given})()
    return holder


# The tables a run built for its Parquet files, which the row store's step is handed.
BUILT = type("Built", (), {"uploads": {}, "tables": {"marker": "the run's tables"}})()


def _spy(monkeypatch, order):
    sent = []

    def publish_rows(year, objs, teams, *, only=None, tables=None):
        order.append("rows")
        # Every publish of a season's tables hands the step the tables it built.
        assert tables is BUILT.tables
        sent.append((year, teams, only))

    monkeypatch.setattr(data_main, "publish_rows", publish_rows)
    return sent


# --- the five places ------------------------------------------------------------


def test_each_of_the_five_publish_places_sends_its_season_s_rows_after_every_prepared_file_and_the_snapshot(
    pipeline, monkeypatch, trailing_open
):
    sent = _spy(monkeypatch, pipeline.order)
    curr, trailing_year = constants.CURR_YEAR, constants.CURR_YEAR - 1
    teams = [object()]
    for year in (curr, trailing_year, PAST):
        pipeline.given[year] = (type("Y", (), {"year": year})(), {}, {}, {}, {}, {})

    # 1. The partial current-season cycle.
    with failures.run("cycle-current", long=True):
        data_main.process_year(curr, True, True, False, teams, pipeline.given[curr], {})
    assert pipeline.order[: pipeline.order.index("rows") + 1] == [
        "build_parquet", "write_objs_storage", "publish_home", "publish_records",
        "publish_events_order", "write_snapshot", "rows",
    ]
    assert sent[-1] == (curr, teams, None)

    # 2. The trailing publish: its season, no teams.
    pipeline.order.clear()
    data_main.process_year(trailing_year, False, False, True, teams, pipeline.given[trailing_year], {})
    assert pipeline.order[:6] == [
        "build_parquet", "trailing_publish", "publish_records", "publish_events_order", "write_snapshot", "rows",
    ]
    assert sent[-1] == (trailing_year, None, None)

    # 3. A past season's recompute: after its record and Events order files, no teams.
    monkeypatch.setattr(data_main.trailing, "trailing_window_open", lambda now=None: False)
    pipeline.order.clear()
    data_main.process_year(PAST, False, False, True, teams, pipeline.given[PAST], {})
    assert pipeline.order[:7] == [
        "build_parquet", "write_parquet", "render_site_blobs", "publish_past_year", "publish_records",
        "publish_events_order", "rows",
    ]
    assert sent[-1] == (PAST, None, None)

    # 4. publish_curr_year: after its snapshot, with the published (pruned) teams.
    pipeline.order.clear()
    monkeypatch.setattr(data_main, "read_tables", lambda path, read: [])
    monkeypatch.setattr(data_main, "prune_teams", lambda teams, event_teams: teams)
    objs = (type("Y", (), {"year": curr})(), {}, {}, {}, {}, {})
    with failures.run("cycle-current", long=True):
        data_main.publish_curr_year(objs, teams, {})
    assert pipeline.order == [
        "build_parquet", "write_objs_storage", "publish_home", "publish_records",
        "publish_events_order", "write_snapshot", "rows",
    ]
    assert sent[-1] == (curr, teams, None)
    assert len(sent) == 4


def test_refresh_teams_sends_the_teams_table_alone_after_its_snapshot(pipeline, monkeypatch, fake, transport, gcs):
    from src.db.models import Team

    sent = []
    real = data_main.publish_rows

    def spy(year, objs, teams, *, only=None):
        pipeline.order.append("rows")
        sent.append(only)
        real(year, objs, teams, only=only)

    monkeypatch.setattr(data_main, "publish_rows", spy)
    stored = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999), Team(team=604, name="Quixilver")]
    fresh = [Team(team=254, name="The Cheesy Poofs!", rookie_year=1999), Team(team=604, name="Quixilver")]
    year_obj = type("Y", (), {"year": constants.CURR_YEAR})()
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=False: fresh)
    monkeypatch.setattr(data_main, "read_snapshot", lambda y: Loaded(objs=(year_obj, {}, {}, {}, {}, {}), teams=stored))
    monkeypatch.setattr(data_main, "read_tables", lambda path, read: [])
    monkeypatch.setattr(data_main, "publish_team_artifacts", lambda *a: pipeline.order.append("team_artifacts"))
    with failures.run("job-team-refresh", long=True) as run:
        assert data_main.refresh_teams() == {"teams_updated": 2}
    assert pipeline.order == ["team_artifacts", "write_snapshot", "rows"]
    assert sent == [("teams",)]
    tables = {c[2]["table"] for c in transport.adapter.calls if c[1].endswith("/rows")}
    assert tables == {"teams"}
    assert sorted(fake.stores["main"].rows["teams"]) == ["254", "604"]
    assert not run.failed and run.figures["row_store_checked"] == 1


# --- a row store that fails ---------------------------------------------------------


def test_a_send_refused_after_two_of_five_batches_records_row_store_failed_repeats_no_run_and_the_next_publish_sends_the_rows_still_owed_and_the_check_agrees(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "65")
    pipeline.given[PAST] = season(PAST, matches=60)
    # Calls: 0 the opening, 1 and 2 the year's and the events' batches, 3 refused.
    transport.adapter = Store(fake, clock, refuse_at={3: 400})
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    files = [
        "build_parquet", "write_parquet", "render_site_blobs", "publish_past_year", "publish_records",
        "publish_events_order",
    ]
    assert pipeline.order == files + ["persist", "invariants"]
    assert ("job-reprocess", "fail", "row-store-failed", f"row_store/team_years/{PAST}") in failures_seen
    assert run.failed and run.figures["row_store_batches"] == 2
    store = fake.stores["main"]
    assert set(store.rows) == {"year", "events"} and store.in_force == 0

    # The next publish of the season sends what is still owed, and the check agrees.
    failures_seen.clear()
    pipeline.order.clear()
    transport.adapter = Store(fake, clock)
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    rows_calls = [c[2]["table"] for c in transport.adapter.calls if c[1].endswith("/rows")]
    assert rows_calls == ["team_years", "team_events", "matches"]
    assert not run.failed and run.figures["row_store_checked"] == 5 and run.figures.get("row_store_differs", 0) == 0
    assert [s for s in failures_seen if s[1] in ("fail", "note")] == []
    assert len(store.rows["matches"]) == 60 and store.in_force == 2


def test_a_row_store_that_does_not_answer_holds_the_run_for_no_longer_than_the_budget_and_the_run_s_files_and_snapshot_are_as_without_it(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    curr = constants.CURR_YEAR
    teams = rs.teams_from_tables()

    def cycle():
        pipeline.order.clear()
        pipeline.given[curr] = season(2026)
        data_main.process_year(curr, True, True, False, list(teams), pipeline.given[curr], {})
        return list(pipeline.order)

    # Without the step: the pipeline's own name for it does nothing.
    with monkeypatch.context() as m:
        m.setattr(data_main, "publish_rows", lambda *a, **k: True)
        with failures.run("cycle-current", long=True):
            without = cycle()

    transport.adapter = Store(fake, clock, hang=True)
    start = clock.t
    with failures.run("cycle-current", long=True) as run:
        with_hang = cycle()
    assert with_hang == without
    assert clock.t - start <= 15.0
    assert ("cycle-current", "fail", "row-store-failed", f"row_store/year/{curr}") in failures_seen
    assert run.figures["row_store_send_s"] <= 15.0
    assert fake.stores["main"].rows == {}


def test_the_sweep_s_payment_of_what_is_owed_ends_at_a_row_store_that_does_not_answer_within_the_budget(
    monkeypatch, fake, transport, gcs, clock, failures_seen
):
    # Three seasons owed (a release's rebuild): a row store that does not answer costs the
    # sweep one attempt inside the budget, not three tries of every entry (the phase 2
    # review, finding 11). The debts stay on the ledger, where row-store-owed names them.
    from src.row_store import record
    from src.row_store import send as sd

    now = 2_000_000_000.0
    monkeypatch.setattr(sd, "_now", lambda: now)
    # Owed for an hour: not yet the failure row-store-owed.
    owed = {
        str(y): {"since": now - 3600 + y, "rows": 10, "changed": 1, "changed_since": now - 3600 + y}
        for y in (2019, 2024, 2025)
    }
    record.write_owed("main", owed)
    built = []
    monkeypatch.setattr(rs, "objs_from_tables", lambda year, base=None: built.append(year))
    transport.adapter = Store(fake, clock, hang=True)
    start = clock.t
    with failures.run("job-tba-sweep", long=True) as run:
        sd.pay_owed()
    assert clock.t - start <= 15.0
    assert built == []
    assert record.read_owed("main") == owed
    assert [s for s in failures_seen if s[1] == "fail"] == [("job-tba-sweep", "fail", "row-store-failed", "row_store/year/2019")]
    assert run.figures["row_store_owed"] == 30


def test_the_sweep_s_payment_stops_at_the_first_entry_whose_payment_failed(monkeypatch, fake, transport, gcs, clock):
    from src.row_store import record
    from src.row_store import send as sd

    record.write_owed("main", {str(y): {"since": 1_000.0 + y, "rows": 10, "changed": 1} for y in (2019, 2024, 2025)})
    paid = []

    def publish(year, objs, teams, *, only=None, budget=True, tables=None, payment=None):
        paid.append(year)
        return year != 2019  # the first entry's payment fails

    monkeypatch.setattr(sd, "publish_rows", publish)
    monkeypatch.setattr(sd.duck, "snapshot", lambda: ("the tables", 1))
    monkeypatch.setattr(rs, "objs_from_tables", lambda year, base=None: {})
    monkeypatch.setattr(rs, "arrow_from_tables", lambda year, names, base=None: {})
    with failures.run("job-tba-sweep", long=True):
        sd.pay_owed()
    assert paid == [2019]


def test_a_send_stopped_by_the_budget_records_the_note_row_store_behind(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "65")
    pipeline.given[PAST] = season(PAST, matches=60)
    # 3 s a call in a budget of 15 s: the opening, then a batch only while a batch and the
    # commit still fit (12 s and 9 s left, then 6 s).
    transport.adapter = Store(fake, clock, cost=3.0)
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    assert ("job-reprocess", "note", "row-store-behind", f"row_store/team_years/{PAST}") in failures_seen
    assert not run.failed
    calls = [c[1].rsplit("/", 1)[-1] for c in transport.adapter.calls]
    assert calls == ["publish", "rows", "rows", "commit"]  # no check after an incomplete send
    assert run.figures.get("row_store_checked", 0) == 0
    assert fake.stores["main"].in_force == 1


def test_a_complete_send_whose_check_does_not_fit_records_the_note_and_starts_no_check(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen, capsys
):
    """Every row sent and committed, but the check's calls (one a table, at this budget's
    slowest call) no longer fit: the check is skipped, visibly, as the note row-store-behind
    with nothing owed; never row-store-failed, and nothing counted as checked."""
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "100000")
    pipeline.given[PAST] = season(PAST, matches=60)
    # 1.5 s a call in 15 s: the opening, one batch a table, the commit; then five checks
    # would need 7.5 s and at most 6 s is left.
    transport.adapter = Store(fake, clock, cost=1.5)
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    calls = [c[1].split("/_row-store/main", 1)[1] for c in transport.adapter.calls]
    assert calls[0] == "/publish" and calls[-1] == "/publish/1/commit"
    assert not [c for c in calls if c.startswith("/check")]
    assert ("job-reprocess", "note", "row-store-behind", f"row_store/year/{PAST}") in failures_seen
    assert not run.failed
    assert run.figures.get("row_store_checked", 0) == 0
    assert "left no time for the check; 0 rows owed" in capsys.readouterr().out
    assert fake.stores["main"].in_force == 1


def test_a_send_stopped_by_the_budget_whose_record_cannot_then_be_written_still_leaves_what_it_owes_on_the_ledger(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    # The phase 2 review, finding 16: for a past season the ledger is the only thing that
    # brings the rows the budget left, so it is written before the last-sent record.
    from src.row_store import record

    real = record.state_objects.upload

    def records_unwritable(bucket, name, data, content_type, **kwargs):
        if not name.endswith("owed.json"):
            raise RuntimeError("the store refused the write")
        return real(bucket, name, data, content_type, **kwargs)

    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "65")
    pipeline.given[PAST] = season(PAST, matches=60)
    transport.adapter = Store(fake, clock, cost=1.5)
    monkeypatch.setattr(record.state_objects, "upload", records_unwritable)
    with failures.run("job-reprocess", long=True, season=PAST):
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    assert ("job-reprocess", "fail", "row-store-failed", f"row_store/year/{PAST}") in failures_seen
    owed = record.read_owed("main")
    assert set(owed) == {str(PAST)} and owed[str(PAST)]["rows"] > 0


def test_a_past_season_s_recompute_sends_its_season_and_no_teams(
    pipeline, monkeypatch, fake, transport, gcs, season, clock
):
    pipeline.given[PAST] = season(PAST, matches=10)
    with failures.run("job-reprocess", long=True, season=PAST):
        data_main.process_year(PAST, False, False, True, [object()], pipeline.given[PAST], {})
    tables = [c[2]["table"] for c in transport.adapter.calls if c[1].endswith("/rows")]
    assert tables == ["year", "events", "team_years", "team_events", "matches"]
    opening = transport.adapter.calls[0][2]
    assert opening["source"] == "job-reprocess" and opening["curr_year"] == constants.CURR_YEAR
    assert sorted(gcs.objects) == sorted(
        f"state/row_store/main/{PAST}/{t}.json" for t in ("year", "events", "team_years", "team_events", "matches")
    )


# --- the publish step's outer edge (phase 1 review, findings 1, 2, 4 and 5) ------------
#
# In phases 1 and 2 a row store that is down, slow, refusing or answering in another
# shape, or a last-sent record that cannot be read or written, costs the run nothing: the
# run's later steps run, nothing is raised, and the step records one row-store-failed.

AFTER = ["persist", "invariants"]


def _reprocess(pipeline, season, matches=60):
    pipeline.order.clear()
    pipeline.given[PAST] = season(PAST, matches=matches)
    with failures.run("job-reprocess", long=True, season=PAST) as run:
        data_main.process_year(PAST, False, False, True, [], pipeline.given[PAST], {})
    return run


def _row_store_failures(failures_seen):
    return [s for s in failures_seen if s[1] in ("fail", "note")]


def test_a_check_the_row_store_fails_records_row_store_failed_and_the_run_goes_on(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    transport.adapter = Store(fake, clock, refuse_path=("/check", 500))
    run = _reprocess(pipeline, season)
    assert pipeline.order[-2:] == AFTER
    assert _row_store_failures(failures_seen) == [
        ("job-reprocess", "fail", "row-store-failed", f"row_store/year/{PAST}")
    ]
    assert run.failed
    # The send was complete and committed; its rows are on the last-sent record.
    assert fake.stores["main"].in_force == 1
    assert f"state/row_store/main/{PAST}/matches.json" in gcs.objects


def test_a_slow_row_store_whose_every_call_is_answered_never_stops_the_run_and_the_step_keeps_its_budget(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "65")
    for cost in (0.5, 1.0, 2.0, 3.0):
        transport.adapter = Store(fake, clock, cost=cost)
        failures_seen.clear()
        start = clock.t
        _reprocess(pipeline, season)
        assert pipeline.order[-2:] == AFTER, cost
        assert clock.t - start <= 15.0, cost
        kinds = [s[2] for s in _row_store_failures(failures_seen)]
        assert kinds in ([], ["row-store-behind"]), (cost, kinds)


def test_a_row_store_answering_another_shape_records_row_store_failed_and_the_run_goes_on(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    transport.adapter = Store(fake, clock, answer_at={0: {"ok": True}})
    _reprocess(pipeline, season)
    assert pipeline.order[-2:] == AFTER
    assert _row_store_failures(failures_seen) == [
        ("job-reprocess", "fail", "row-store-failed", f"row_store/year/{PAST}")
    ]


def test_a_last_sent_record_that_cannot_be_read_records_row_store_failed_sends_nothing_and_the_run_goes_on(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    from src.row_store import record

    def unreadable(bucket, name, parse):
        raise RuntimeError("the store did not answer")

    monkeypatch.setattr(record.state_objects, "read_held", unreadable)
    _reprocess(pipeline, season)
    assert pipeline.order[-2:] == AFTER
    assert _row_store_failures(failures_seen) == [
        ("job-reprocess", "fail", "row-store-failed", f"row_store/year/{PAST}")
    ]
    assert transport.adapter.calls == []


def test_a_last_sent_record_that_cannot_be_written_records_row_store_failed_and_the_run_goes_on(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    from src.row_store import record

    def unwritable(bucket, name, data, content_type, **kwargs):
        raise RuntimeError("the store refused the write")

    monkeypatch.setattr(record.state_objects, "upload", unwritable)
    _reprocess(pipeline, season)
    assert pipeline.order[-2:] == AFTER
    assert _row_store_failures(failures_seen) == [
        ("job-reprocess", "fail", "row-store-failed", f"row_store/year/{PAST}")
    ]


def test_the_budget_counts_from_the_step_s_start_and_holds_the_record_s_reads_and_the_building(
    pipeline, monkeypatch, fake, transport, gcs, season, clock, failures_seen
):
    # The record's reads, the digests, building the rows, the calls and the check are
    # all inside the budget (the plan, "Differences from the approved design", item 4).
    from src.row_store import record
    from src.row_store import rows as rs

    build, read = rs.build_some, record.state_objects.read

    def slow_build(year, table, objects, objs, order):
        clock.t += 0.1 * len(objects)
        return build(year, table, objects, objs, order)

    def slow_read(bucket, name):
        clock.t += 1.0
        return read(bucket, name)

    monkeypatch.setattr(rs, "build_some", slow_build)
    monkeypatch.setattr(record.state_objects, "read", slow_read)
    transport.adapter = Store(fake, clock, cost=0.5)
    start = clock.t
    _reprocess(pipeline, season)
    assert pipeline.order[-2:] == AFTER
    assert clock.t - start <= 15.0
    # 5 s of reads and 0.1 s a row built: the season's rows do not fit in what is left.
    assert [s[2] for s in _row_store_failures(failures_seen)] == ["row-store-behind"]
    assert fake.stores["main"].in_force == 1
