"""A publish builds only the rows that changed (the plan, "Differences from the approved
design", item 4; interfaces, section 6.3).

The publish step reads the last-sent record, which keeps beside each row's hash the
digest of the inputs it was built from (``rows.input_digests``), and builds only the
rows whose inputs differ from the record's; the board columns likewise, only for the
matches whose inputs changed. The proof is equality: through a run of partial runs over
the recorded 2026 events (``tests/fake_tba.py``, rated as a cycle rates them), each
publish sends exactly what a whole-season build diffed against the last-sent record
sends, batch for batch and byte for byte, including when a send was refused and when the
code that builds the rows changed.

These are tests across real components (the ingest, the rating, the rows, the boards,
the client and the record) because what they show is that the record's digests and the
rating agree over a season: a score moves ranks and percentiles across the season, and
a fake season could not show that each moved row is rebuilt."""

import copy
import json

import pytest
import requests
from requests.adapters import BaseAdapter

import src.google.storage as storage
from src import failures
from src.row_store import boards
from src.row_store import client as rc
from src.row_store import replay
from src.row_store import rows as rs
from src.row_store import send as sd
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore
from tests.test_row_store_replay import SEASON, season  # noqa: F401  (the fixture)

TOKEN = "s3cret-row-store-token"
CHANGED = "http://changed.test"
WHOLE = "http://whole.test"
# The recorded event whose matches the partial runs score, qualifications and playoffs.
EVENT = "2026cancmp"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Recording(BaseAdapter):
    """One row store's fake behind a transport; records every call, and answers the
    ``refuse_rows``-th rows call (counted from 0 over the adapter's life) 400."""

    def __init__(self, fake):
        self.inner = fake.adapter()
        self.calls = []
        self.refuse_rows = None
        self.rows_seen = 0

    def send(self, request, **kwargs):  # type: ignore[override]
        path = request.path_url
        self.calls.append((request.method, path, request.body))
        if path.endswith("/rows"):
            i = self.rows_seen
            self.rows_seen += 1
            if i == self.refuse_rows:
                response = requests.Response()
                response.status_code = 400
                response._content = b'{"detail":"refused"}'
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
def stores(monkeypatch, clock):
    """Two row stores: the publish step's (``CHANGED``) and the whole-season build's
    (``WHOLE``), each its own fake behind its own recording transport."""
    monkeypatch.setenv("ROW_STORE_SEND", "1")
    monkeypatch.setenv("ROW_STORE_URL", CHANGED)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "40")
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "15")
    fakes = {CHANGED: FakeRowStore(TOKEN), WHOLE: FakeRowStore(TOKEN)}
    adapters = {url: Recording(fake) for url, fake in fakes.items()}

    def session():
        s = requests.Session()
        for url, adapter in adapters.items():
            s.mount(url, adapter)
        return s

    monkeypatch.setattr(rc, "new_session", session)
    holder = type("Stores", (), {"fakes": fakes, "adapters": adapters})()
    return holder


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


@pytest.fixture
def built(monkeypatch):
    """Every row the publish step builds, per table, and every match the boards'
    columns are computed for."""
    seen = {"rows": {}, "boards": []}
    inside = []
    real_build, real_columns = rs.build_some, boards.board_columns

    def build_some(year, table, objects, objs, order):
        inside.append(True)
        try:
            out = real_build(year, table, objects, objs, order)
        finally:
            inside.pop()
        seen["rows"].setdefault(table, []).extend(out)
        return out

    def board_columns(year, events, matches, order):
        if inside:  # the publish step's, not the whole-season build's
            seen["boards"].extend(m.key for m in matches)
        return real_columns(year, events, matches, order)

    monkeypatch.setattr(rs, "build_some", build_some)
    monkeypatch.setattr(boards, "board_columns", board_columns)
    return seen


class Whole:
    """The reference: the whole season built (``build_rows`` through ``with_boards``)
    and diffed against its own last-sent record, kept in memory as the step keeps it."""

    def __init__(self):
        self.record = {}

    def publish(self, objs):
        tables = rs.with_boards(SEASON, objs, rs.build_rows(SEASON, objs, None))
        client = rc.RowStoreClient(WHOLE, TOKEN)
        try:
            result = sd.send_season(
                SEASON, tables, previous=lambda t, y: self.record.get(t, {}), client=client, source="test", budget_s=15
            )
        except rc.RowStoreRefused as e:
            result = e.result  # type: ignore[attr-defined]
        for table, acked in result.acknowledged.items():
            held = self.record.setdefault(table, {})
            for k, h in acked.items():
                if h is None:
                    held.pop(k, None)
                else:
                    held[k] = h
        return tables


def _rows_calls(adapter, start):
    """The publish's batches: each rows call's path and body, byte for byte."""
    return [(path, body) for method, path, body in adapter.calls[start:] if path.endswith("/rows")]


def _upserted(calls):
    """table -> the keys the batches upsert."""
    out = {}
    for _, body in calls:
        b = json.loads(body)
        out.setdefault(b["table"], set()).update(u["k"] for u in b["upserts"])
    return out


def _built(built):
    return {t: set(keys) for t, keys in built["rows"].items()}


def _played(season, masked):  # noqa: F811
    return replay.season_at(copy.deepcopy(season), masked, {})


def _publish_both(stores, whole, objs, refuse_rows=None):
    """One publish by each path from the same season; the two lists of batches."""
    starts = {url: len(a.calls) for url, a in stores.adapters.items()}
    for adapter in stores.adapters.values():
        adapter.refuse_rows = None if refuse_rows is None else adapter.rows_seen + refuse_rows
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, objs, None)
    tables = whole.publish(objs)
    return (
        _rows_calls(stores.adapters[CHANGED], starts[CHANGED]),
        _rows_calls(stores.adapters[WHOLE], starts[WHOLE]),
        tables,
        run,
    )


def test_after_each_partial_run_the_publish_sends_exactly_what_a_whole_season_build_diffed_against_the_record_sends(
    season, stores, gcs, built, monkeypatch, failures_seen  # noqa: F811
):
    whole = Whole()
    # The California championship's matches, unplayed, then scored in the order they
    # were played.
    event = sorted(k for k, m in season[4].items() if m.event == EVENT)
    event.sort(key=lambda k: (season[4][k].time, k))
    masked = set(event)

    # The first publish: an empty record, so every row is built and sent.
    changed, reference, tables, run = _publish_both(stores, whole, _played(season, masked))
    total = sum(len(rows) for rows in tables.values())
    assert changed == reference and len(changed) > 0
    assert sum(len(v) for v in built["rows"].values()) == total

    def run_with(scored, refuse_rows=None):
        masked.difference_update(scored)
        built["rows"].clear()
        built["boards"].clear()
        return _publish_both(stores, whole, _played(season, masked), refuse_rows)

    # One match scored: ranks and percentiles move across the season, beyond the teams
    # that played, and the later matches' predictions with them. Each row that moved is
    # built and sent, and no other row is built; the board columns only for the matches
    # built.
    changed, reference, tables, run = run_with(event[:1])
    assert changed == reference and len(changed) > 0
    assert _built(built) == _upserted(changed)
    m = season[4][event[0]]
    played = {f"{t}_{SEASON}" for t in (m.red_1, m.red_2, m.red_3, m.blue_1, m.blue_2, m.blue_3) if t}
    assert played < _upserted(changed)["team_years"]
    assert 1 < len(_upserted(changed)["matches"]) < len(tables["matches"])
    assert set(built["boards"]) == set(built["rows"]["matches"])
    assert not run.failed

    # A run that changed nothing builds no row and sends nothing.
    changed, reference, tables, run = run_with([])
    assert changed == reference == []
    assert built["rows"] == {} and built["boards"] == []

    # Fifteen matches scored in one run.
    changed, reference, tables, run = run_with(event[1:16])
    assert changed == reference and len(changed) > 0
    assert _built(built) == _upserted(changed)
    assert not run.failed

    # Ten more, the send refused at its fourth batch: both paths record what was
    # acknowledged, and the next publish sends what is still owed with what changed since.
    changed, reference, tables, run = run_with(event[16:26], refuse_rows=3)
    assert changed == reference and len(changed) == 4
    assert run.failed and [s[2] for s in failures_seen if s[1] == "fail"] == ["row-store-failed"]
    failures_seen.clear()
    changed, reference, tables, run = run_with(event[26:27])
    assert changed == reference and len(changed) > 4
    assert not run.failed

    # The code that builds the rows changed: every row is built again, and only the
    # rows whose hash moved are sent.
    monkeypatch.setattr(rs, "inputs_version", lambda: "another release")
    changed, reference, tables, run = run_with(event[27:])
    assert changed == reference and len(changed) > 0
    assert sum(len(v) for v in built["rows"].values()) == total
    changed, reference, tables, run = run_with([])
    assert changed == reference == [] and built["rows"] == {}

    # Both row stores hold the same rows, and the publish step's check agreed throughout.
    held = {url: fake.stores["main"].rows for url, fake in stores.fakes.items()}
    assert held[CHANGED] == held[WHOLE]
    assert not any(s[2] == "row-store-differs" for s in failures_seen)


def test_a_build_the_budget_cannot_hold_sends_what_was_built_notes_row_store_behind_and_the_next_publishes_build_the_rest(
    season, stores, gcs, built, clock, monkeypatch, failures_seen  # noqa: F811
):
    # Building costs 0.05 s of the clock a row: the season's rows (some 400) take
    # longer than the budget of 15 s, so a publish builds and sends what fits.
    real = rs.build_some

    def slow(year, table, objects, objs, order):
        clock.t += 0.05 * len(objects)
        return real(year, table, objects, objs, order)

    monkeypatch.setattr(rs, "build_some", slow)
    objs = _played(season, set())
    whole = Whole()
    whole.publish(objs)
    expected = stores.fakes[WHOLE].stores["main"].rows
    publishes = 0
    while True:
        failures_seen.clear()
        start = clock.t
        with failures.run("cycle-trailing", long=True) as run:
            sd.publish_rows(SEASON, objs, None)
        publishes += 1
        assert clock.t - start <= 15.0
        assert not run.failed
        behind = [s for s in failures_seen if s[2] == "row-store-behind"]
        if not behind:
            break
        assert publishes < 20
    assert publishes > 1
    assert stores.fakes[CHANGED].stores["main"].rows == expected


def test_values_held_in_other_types_than_the_tables_hold_build_their_rows_again_and_send_nothing(
    season, stores, gcs, built, tmp_path, monkeypatch, failures_seen  # noqa: F811
):
    """A run holds some values in other types than its tables (an int in a float
    column, JSON columns read back): the season read from its tables, as the fill reads
    it, has other digests for those rows, which are built again, and the same rows,
    which are not sent."""
    from src.db_duckdb import main as duck
    from src.google.parquet import build_parquet_uploads

    objs = _played(season, set())
    with failures.run("cycle-trailing", long=True):
        sd.publish_rows(SEASON, objs, None)
    for logical, data in build_parquet_uploads(SEASON, objs, []).items():
        path = tmp_path / logical
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)
    built["rows"].clear()
    start = len(stores.adapters[CHANGED].calls)
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, rs.objs_from_tables(SEASON), None)
    assert built["rows"]["matches"] and built["rows"]["team_years"]
    assert _rows_calls(stores.adapters[CHANGED], start) == []
    assert not run.failed and run.figures["row_store_checked"] == 5


def test_the_teams_table_builds_only_the_teams_that_changed(stores, gcs, built, monkeypatch):
    from src.db.models import Team

    teams = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999), Team(team=604, name="Quixilver")]
    year_obj = type("Y", (), {"year": SEASON})()
    objs = (year_obj, {}, {}, {}, {}, {})
    with failures.run("job-team-refresh", long=True):
        sd.publish_rows(SEASON, objs, teams, only=("teams",))
    assert sorted(built["rows"]["teams"]) == ["254", "604"]
    built["rows"].clear()
    renamed = [Team(team=254, name="The Cheesy Poofs!", rookie_year=1999), Team(team=604, name="Quixilver")]
    with failures.run("job-team-refresh", long=True) as run:
        sd.publish_rows(SEASON, objs, renamed, only=("teams",))
    assert built["rows"] == {"teams": ["254"]}
    assert not run.failed and run.figures["row_store_checked"] == 1
    held = stores.fakes[CHANGED].stores["main"].rows["teams"]
    assert json.loads(held["254"]["body"])["name"] == "The Cheesy Poofs!"
