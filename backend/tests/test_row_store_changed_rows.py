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
import enum
import json
import pickle

import attr
import pytest
import requests
from requests.adapters import BaseAdapter

import src.google.storage as storage
from src import failures
from src.row_store import boards
from src.row_store import client as rc
from src.row_store import record
from src.row_store import replay
from src.row_store import rows as rs
from src.row_store import send as sd
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore
from tests.test_row_store_replay import SEASON, season  # noqa: F401  (the fixture)

# The pipeline's real row store step, not conftest's recorder.
pytestmark = pytest.mark.row_store_step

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
    monkeypatch.setenv("ROW_STORE_URL", CHANGED)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "40")
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "15")
    # The check's sample builds rows too; its own tests set it.
    monkeypatch.setenv("ROW_STORE_CHECK_SAMPLE", "0")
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


def _content(calls):
    """table -> what the batches upsert (k -> the upsert's JSON) and delete."""
    out = {}
    for _, body in calls:
        b = json.loads(body)
        t = out.setdefault(b["table"], {"upserts": {}, "deletes": set()})
        t["upserts"].update({u["k"]: json.dumps(u, sort_keys=True) for u in b["upserts"]})
        t["deletes"].update(b["deletes"])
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

    # The code that builds the rows changed: every row is built again, the rows whose
    # inputs changed first, and only the rows whose hash moved are sent: the same rows,
    # the batches in another order.
    monkeypatch.setattr(rs, "inputs_version", lambda: "another release")
    changed, reference, tables, run = run_with(event[27:])
    assert _content(changed) == _content(reference) and len(changed) > 0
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


def _write_tables(tmp_path, monkeypatch, objs):
    """The season's pipeline tables, as a run writes them, read from ``tmp_path``."""
    from src.db_duckdb import main as duck
    from src.google.parquet import build_parquet_uploads

    for logical, data in build_parquet_uploads(SEASON, objs, []).items():
        path = tmp_path / logical
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)


def test_after_a_release_the_rows_whose_inputs_changed_go_first_and_the_sweep_pays_what_the_budget_left(
    season, stores, gcs, built, clock, tmp_path, monkeypatch, failures_seen, capsys  # noqa: F811
):
    objs = _played(season, set())
    with failures.run("cycle-trailing", long=True):
        sd.publish_rows(SEASON, objs, None)
    assert record.read_owed("main") == {}

    # A release, and one real change: the last match by key, which the matches table
    # builds last of all. Building costs 0.05 s of the clock a row, so the publish
    # cannot build the season again inside its budget.
    monkeypatch.setattr(rs, "inputs_version", lambda: "another release")
    last = max(objs[4])
    objs[4][last].video = "dQw4w9WgXcQ"
    _write_tables(tmp_path, monkeypatch, objs)
    real = rs.build_some

    def slow(year, table, objects, objs_, order):
        clock.t += 0.05 * len(objects)
        return real(year, table, objects, objs_, order)

    monkeypatch.setattr(rs, "build_some", slow)
    start = len(stores.adapters[CHANGED].calls)
    capsys.readouterr()
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, objs, None)
    calls = _rows_calls(stores.adapters[CHANGED], start)
    assert [json.loads(b)["table"] for _, b in calls][0] == "matches"
    assert _upserted(calls[:1])["matches"] == {last}
    behind = [s for s in failures_seen if s[2] == "row-store-behind"]
    assert behind and not run.failed
    ledger = record.read_owed("main")
    assert set(ledger) == {str(SEASON)} and ledger[str(SEASON)]["rows"] > 0 and ledger[str(SEASON)]["changed"] == 0
    line = next(ln for ln in capsys.readouterr().out.splitlines() if " behind: " in ln)
    assert f"{ledger[str(SEASON)]['rows']} rows owed, 0 of them changed" in line
    assert run.figures["row_store_owed"] == ledger[str(SEASON)]["rows"]

    # The daily sweep pays it with no budget, from the season's tables.
    whole = Whole()
    whole.publish(objs)
    failures_seen.clear()
    with failures.run("job-tba-sweep", long=True) as run:
        sd.pay_owed()
    assert record.read_owed("main") == {}
    assert stores.fakes[CHANGED].stores["main"].rows == stores.fakes[WHOLE].stores["main"].rows
    assert not run.failed and run.figures["row_store_owed"] == 0


def test_a_release_s_rebuild_of_a_whole_live_season_is_paid_by_the_next_tick_and_records_no_failure(
    season, stores, gcs, built, clock, tmp_path, monkeypatch, failures_seen, trailing_open  # noqa: F811
):
    # The phase 3 review's finding 1, ruled Thu 2026-12-17. The volume, at the measured
    # rates (the plan's Differences item 4, 2026 on an aarch64 Linux machine): a whole
    # season's build 21.8 s of CPU, here spread over this season's rows so that building
    # all of them costs 21.8 s of the clock, and the digests of the whole season 3 s at
    # every publish. A budget of 15 s then builds about 55% of the season a publish: the
    # cycle's publish after the release pays about half, and the next tick the rest. The
    # tick reads the season from its tables, which digest as the run's objects do
    # (`rows._one_typing`), so no row is built again as changed and none is `changed_since`.
    import src.constants as constants

    assert SEASON == constants.CURR_YEAR - 1  # the trailing season, live while its window is open
    now = {"t": 2_000_000_000.0}
    monkeypatch.setattr(sd, "_now", lambda: now["t"])
    objs = _played(season, set())
    with failures.run("cycle-trailing", long=True):
        sd.publish_rows(SEASON, objs, None)
    rows = sum(len(keys) for keys in built["rows"].values())
    assert record.read_owed("main") == {}

    monkeypatch.setattr(rs, "inputs_version", lambda: "another release")
    _write_tables(tmp_path, monkeypatch, objs)
    real_build, real_digests = rs.build_some, rs.input_digests

    def build_at_the_measured_rate(year, table, objects, objs_, order):
        clock.t += 21.8 * len(objects) / rows
        return real_build(year, table, objects, objs_, order)

    def digests_at_the_measured_rate(year, table, index, objs_, order):
        clock.t += 3.0 / len(rs.SEASONAL)
        return real_digests(year, table, index, objs_, order)

    monkeypatch.setattr(rs, "build_some", build_at_the_measured_rate)
    monkeypatch.setattr(rs, "input_digests", digests_at_the_measured_rate)
    failures_seen.clear()
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, objs, None)
    owed = record.read_owed("main")[str(SEASON)]
    assert 0 < owed["rows"] < rows and owed["changed"] == 0 and owed["changed_since"] is None

    ticks = 0
    while record.read_owed("main"):
        now["t"] += 300
        ticks += 1
        assert ticks <= 1, "a release's rebuild was not paid by the next tick"
        with failures.run("tick") as run:
            sd.pay_owed(store="main", live_only=True)
        assert not run.failed
        assert all(e["changed"] == 0 and e["changed_since"] is None for e in record.read_owed("main").values())
    assert not [s for s in failures_seen if s[2] in ("row-store-owed", "row-store-failed")]
    whole = Whole()
    whole.publish(objs)
    assert stores.fakes[CHANGED].stores["main"].rows == stores.fakes[WHOLE].stores["main"].rows


def test_a_season_read_from_its_tables_digests_as_the_run_that_wrote_them(
    season, tmp_path, monkeypatch  # noqa: F811
):
    # The tick pays from the tables (rows.objs_from_tables), a cycle from its own objects:
    # the same values must give the same digest whichever path read them, or a release's
    # rebuild paid by a tick marks rows changed that are not.
    objs = _played(season, set())
    _write_tables(tmp_path, monkeypatch, objs)
    read = rs.objs_from_tables(SEASON)
    order_run, order_read = boards.season_order(SEASON, objs), boards.season_order(SEASON, read)
    for table in rs.SEASONAL:
        run_index, read_index = rs.season_index(objs, table), rs.season_index(read, table)
        assert set(run_index) == set(read_index), table
        run = rs.input_digests(SEASON, table, run_index, objs, order_run if table == "matches" else None)
        got = rs.input_digests(SEASON, table, read_index, read, order_read if table == "matches" else None)
        differ = sorted(k for k in run if run[k] != got[k])
        fields = []
        for k in differ[:3]:
            a, b = run_index[k], read_index[k]
            for f in attr.fields(type(a)):
                where = _first_difference(rs._one_typing(getattr(a, f.name)), rs._one_typing(getattr(b, f.name)))
                if where is not None:
                    fields.append(f"{k}.{f.name}{where}")
        assert differ == [], f"{table}: {len(differ)} of {len(run)} digests differ: " + "; ".join(fields[:8])


def _first_difference(a, b, path=""):
    """Where two typed values first differ, with both sides' values and types; None when
    their bytes agree."""
    if rs._canonical(a) == rs._canonical(b):
        return None
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            found = _first_difference(x, y, f"{path}[{i}]")
            if found is not None:
                return found
    return f"{path}: {type(a).__name__} {a!r:.80} != {type(b).__name__} {b!r:.80}"


def test_a_debt_older_than_26_hours_is_the_failure_row_store_owed(stores, gcs, monkeypatch, failures_seen):
    from src.db.models import Team

    now = 2_000_000_000.0
    monkeypatch.setattr(sd, "_now", lambda: now)
    record.write_owed("main", {
        "2019": {"since": now - 27 * 3600, "rows": 12, "changed": 3},
        "2020": {"since": now - 25 * 3600, "rows": 5, "changed": 5},
    })
    with failures.run("job-team-refresh", long=True) as run:
        sd.publish_rows(SEASON, None, [Team(team=254, name="x")], only=("teams",))  # type: ignore[arg-type]
    fails = [s for s in failures_seen if s[1] == "fail"]
    assert fails == [("job-team-refresh", "fail", "row-store-owed", "row_store/2019")]
    assert run.figures["row_store_owed"] == 17
    assert run.figures["row_store_owed_age_s"] == 27 * 3600


def test_the_check_s_sample_finds_a_row_a_wrong_digest_skipped(
    season, stores, gcs, monkeypatch, failures_seen  # noqa: F811
):
    # A digest that misses an input the row reads (a match's video).
    real = rs._fields

    def fields(cls):
        get = real(cls)
        if cls.__name__ != "Match":
            return get
        at = [a.name for a in rs.attr.fields(cls)].index("video")
        return lambda m: get(m)[:at] + get(m)[at + 1:]

    monkeypatch.setattr(rs, "_fields", fields)
    objs = _played(season, set())
    with failures.run("cycle-trailing", long=True):
        sd.publish_rows(SEASON, objs, None)
    objs[4][max(objs[4])].video = "dQw4w9WgXcQ"

    # Without the sample the check agrees with the record, and the stale row stays.
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, objs, None)
    assert not run.failed
    # The sample builds rows the publish did not, and finds it.
    monkeypatch.setenv("ROW_STORE_CHECK_SAMPLE", "100000")
    with failures.run("cycle-trailing", long=True) as run:
        sd.publish_rows(SEASON, objs, None)
    assert ("cycle-trailing", "fail", "row-store-differs", f"row_store/matches/{SEASON}") in failures_seen
    assert run.figures["row_store_sampled"] > 0


def test_the_input_digest_depends_on_the_values_alone_not_on_which_objects_share_them(season):  # noqa: F811
    objs = _played(season, set())
    names = list(rs.SEASONAL)
    assert sd.season_inputs(SEASON, pickle.loads(pickle.dumps(objs)), None, names)[1] == sd.season_inputs(
        SEASON, objs, None, names
    )[1]


def _other(value):
    """Another value of the same kind, or None when there is none to make."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, enum.Enum):
        others = [v for v in type(value) if v != value]
        return others[0] if others else None
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return None if value != value else value + 1.5
    if isinstance(value, str):
        return value + "x"
    return None


def test_every_field_a_row_reads_moves_its_input_digest(season):  # noqa: F811
    """Each field of an object of every table changed in turn, the small season built
    whole: no row's hash moves while its input digest stays. A builder that comes to
    read another object's field fails here until the digest covers it."""
    full = _played(season, set())
    played = sorted((m for m in full[4].values() if m.event == EVENT and m.status.value == "Completed"),
                    key=lambda m: m.key)[:2]
    m = played[0]
    team = m.red_1
    small = (
        full[0],
        {k: ty for k, ty in full[1].items() if ty.team == team},
        {EVENT: full[2][EVENT]},
        {k: te for k, te in full[3].items() if te.team == team and te.event == EVENT},
        {p.key: p for p in played},
        {},
    )
    names = list(rs.SEASONAL)

    def state(objs):
        return sd.hashes(rs.with_boards(SEASON, objs, rs.build_rows(SEASON, objs, None))), sd.season_inputs(
            SEASON, objs, None, names
        )[1]

    base_rows, base_inputs = state(small)
    targets = [(0, None), (1, next(iter(small[1]))), (2, EVENT), (3, next(iter(small[3]))), (4, m.key)]
    checked = 0
    for i, key in targets:
        obj = small[i] if key is None else small[i][key]
        for a in rs.attr.fields(type(obj)):
            new = _other(getattr(obj, a.name))
            if new is None:
                continue
            changed = copy.deepcopy(small)
            target = changed[i] if key is None else changed[i][key]
            setattr(target, a.name, new)
            try:
                rows, inputs = state(changed)
            except Exception:  # a value the builders refuse
                continue
            checked += 1
            for table in names:
                for k in rows[table]:
                    if rows[table][k] != base_rows[table].get(k):
                        assert inputs[table][k] != base_inputs[table].get(k), (type(obj).__name__, a.name, table, k)
    assert checked > 200


def test_values_held_in_other_types_than_the_tables_hold_build_nothing_and_send_nothing(
    season, stores, gcs, built, tmp_path, monkeypatch, failures_seen  # noqa: F811
):
    """A run holds some values in other types than its tables (an int in a float
    column, an enum a JSON column reads back as its text): the season read from its
    tables, as the fill and the tick read it, digests as the run's objects do
    (`rows._one_typing`), so a publish from the tables builds nothing and sends
    nothing."""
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
    assert {t: keys for t, keys in built["rows"].items() if keys} == {}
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
