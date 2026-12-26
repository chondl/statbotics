"""The return job (``python -m src.watcher.return_to_tick``; the watcher-in-production plan,
interface 5; the design details, "The way back, as steps", step 2): what the watcher wrote
that the tick reads, copied into Google's storage once the starter is removed, so the tick's
full cycle after the way back starts from the watcher's state.

Google's storage is the suite's fake bucket, the private bucket ``site_store.PRIVATE_FAKE``.
"""

import io
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src import writer_state
from src.db.models import Team, TeamYear, Year
from src.google import parquet, site_store, storage
from src.google.publish import content_hash
from src.watcher import adopt, return_to_tick, seed_copy
from tests import writer_fakes
from tests.fake_gcs import FakeBucket

DATA = Path(__file__).parent / "data"
CONTRACT = json.loads((DATA / "watcher_production_contract.json").read_text())["jobs"]["return"]
PAST = 2025


def run_return(capsys):
    """The job's main as its process runs it: its exit code and its own lines (the run's
    lines left out)."""
    try:
        return_to_tick.main()
        code = 0
    except SystemExit as e:
        code = e.code
    return code, [x for x in capsys.readouterr().out.splitlines() if x.startswith("RETURN ")]


def changed_table(raw: bytes) -> bytes:
    """A past season's team years as a past-season run recomputed them: one value moved."""
    table = pq.read_table(io.BytesIO(raw))
    norm = table.column("norm_epa").to_pylist()
    norm[0] = (norm[0] or 0) + 1.0
    table = table.set_column(table.schema.get_field_index("norm_epa"), "norm_epa", pa.array(norm, pa.float64()))
    return parquet.table_bytes(table)


@pytest.fixture
def stores(monkeypatch, tmp_path):
    """Google's side as the tick left it at the switch (one past season's tables, the row
    store's records), and the private bucket as a watcher left it: newer records, and the
    past season recomputed by a past-season run whose result the watcher installed (its
    tables and its epoch in the index header). The tables are read as the server reads them,
    from a table directory made afresh from what Google's index names at each read."""
    from src.db_duckdb import main as duck

    gcs = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: gcs)
    monkeypatch.setattr(parquet, "_bucket", lambda: gcs)
    reads = [0]

    def tables_dir() -> str:
        reads[0] += 1
        base = tmp_path / f"tables{reads[0]}"
        manifest = storage.read_manifest()
        for logical, key in ({} if manifest is None else manifest.blobs).items():
            if logical.startswith("parquet/"):
                path = base / logical
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gcs.blob(key).download_as_bytes())
        base.mkdir(parents=True, exist_ok=True)
        return str(base)

    monkeypatch.setattr(duck, "_sync", tables_dir)
    teams = [Team(team=254, name="Cheesy Poofs"), Team(team=1678, name="Citrus Circuits")]
    team_years = {f"{t.team}_{PAST}": TeamYear(team=t.team, year=PAST, name=t.name, count=1, norm_epa=1500.0)
                  for t in teams}
    # The season before, which the season's records read as its EPA seed.
    parquet.write_parquet(PAST - 1, (Year(year=PAST - 1), {
        f"{t.team}_{PAST - 1}": TeamYear(team=t.team, year=PAST - 1, name=t.name, count=1, norm_epa=1490.0)
        for t in teams}, {}, {}, {}, {}), teams)
    parquet.write_parquet(PAST, (Year(year=PAST), team_years, {}, {}, {}, {}), teams)
    gcs.put("state/row_store/main/2027/matches.json", b'{"schema":1,"publish":3,"rows":{}}')
    gcs.put("state/row_store/main/teams.json", b'{"schema":1,"publish":9,"rows":{"254":"cd"}}')
    manifest = storage.read_manifest()
    private = site_store.PRIVATE_FAKE
    for key, body in (("state/row_store/main/2027/matches.json", b'{"schema":1,"publish":40,"rows":{"k":"h"}}'),
                      ("state/row_store/main/teams.json", b'{"schema":1,"publish":9,"rows":{"254":"cd"}}'),
                      ("state/row_store/main/owed.json", b'{"schema":1,"owed":{}}')):
        private.put(key, body, "no-store", "application/json")
    for table in ("team_years", "events", "team_events", "matches", "teams", "year"):
        raw = gcs.objects[manifest.blobs[parquet.parquet_logical(PAST, table)]]
        private.put(adopt.table_key(PAST, table), changed_table(raw) if table == "team_years" else raw,
                    "no-store", "application/octet-stream")
    epoch = manifest.hist_epoch + 1
    header = {"hist_epoch": manifest.hist_epoch, "hist_epochs": {str(PAST): epoch}}
    private.put(seed_copy.INDEX_HEADER_KEY, json.dumps(header).encode(), "no-store", "application/json")
    # The watcher's own index (its manifest object), which says which seasons are past.
    private.put(adopt.MANIFEST_KEY, manifest.to_json().encode(), "no-store", "application/json")
    # The adoption's run record: it finished before the starter's deploy.
    adoption = {"schema": 1, "source": adopt.SOURCE, "last_started": "2026-12-26T09:55:00Z",
                "last_finished": "2026-12-26T10:00:00Z", "failures": [], "notes": []}
    private.put(f"failures/{adopt.SOURCE}.json", json.dumps(adoption).encode(), "no-store", "application/json")
    return gcs, epoch


def test_return_copies_records_tables_and_epochs(stores, capsys):
    """Every record and the ledger to Google's storage, byte for byte; the installed past
    season's changed table under its versioned key, named by `manifest.json` with its epoch;
    a table the run left as it was stays as it was; one line per object."""
    gcs, epoch = stores
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    for key in ("state/row_store/main/2027/matches.json", "state/row_store/main/teams.json"):
        assert gcs.objects[key] == site_store.PRIVATE_FAKE.objects[key]
    assert gcs.metadata["state/row_store/main/2027/matches.json"]["cache_control"] == "no-store"
    # The ledger is never copied back as it was (below, what a watcher cycle proved paid); the
    # season whose tables are returned is owed (below, at each step of an install).
    from src.row_store import record

    assert list(record.read_owed("main")) == [str(PAST)]
    manifest = storage.read_manifest()
    body = site_store.PRIVATE_FAKE.objects[adopt.table_key(PAST, "team_years")]
    logical = parquet.parquet_logical(PAST, "team_years")
    assert manifest.hash_for(logical) == content_hash(body)
    assert gcs.objects[manifest.blobs[logical]] == body
    assert manifest.hist_epochs[str(PAST)] == epoch
    # The changed team years make team pages stale until the full cycle that follows.
    assert manifest.chain_pending is True
    objects = site_store.PRIVATE_FAKE.objects
    for key, outcome in (("state/row_store/main/2027/matches.json", "written"),
                         ("state/row_store/main/teams.json", "unchanged")):
        assert f"RETURN {key} {outcome} bytes={len(objects[key])}" in lines
    assert f"RETURN {logical} written bytes={len(body)}" in lines
    events = parquet.parquet_logical(PAST, "events")
    assert f"RETURN {events} unchanged bytes={len(objects[adopt.table_key(PAST, 'events')])}" in lines
    assert any(line.startswith("RETURN manifest.json written bytes=") for line in lines)
    for line in lines:
        assert line.startswith("RETURN ") and line.split()[2] in ("written", "unchanged"), line

    # A second run finds everything returned.
    code, lines = run_return(capsys)
    assert code == 0
    assert all(line.split()[2] == "unchanged" for line in lines)


LEDGER = "state/row_store/main/owed.json"
STALE = {"2027": {"since": 1, "rows": 5, "changed": 5, "changed_since": 1},
         "teams": {"since": 1, "rows": 2, "changed": 0, "changed_since": None},
         "2019": {"since": 1, "rows": 7, "changed": 0, "changed_since": None}}


def _plant(gcs, adopted_at, cycled_at):
    """The switch's ledger in both buckets (the adoption copied it), the adoption's finish in
    its run record, and the watcher's last finished cycle (None: none)."""
    body = json.dumps({"schema": 1, "owed": STALE}).encode()
    site_store.PRIVATE_FAKE.put(LEDGER, body, "no-store", "application/json")
    gcs.put(LEDGER, body)
    for source, at in ((adopt.SOURCE, adopted_at), ("watcher", cycled_at)):
        if at is not None:
            rec = {"schema": 1, "source": source, "last_started": at, "last_finished": at, "failures": [], "notes": []}
            site_store.PRIVATE_FAKE.put(f"failures/{source}.json", json.dumps(rec).encode(), "no-store",
                                        "application/json")
    return body


def test_a_put_back_before_any_watcher_cycle_leaves_the_tick_its_own_ledger(stores, capsys):
    """No watcher cycle finished after the adoption (an arm that failed, a first cycle that
    never came): no watcher sent a row, so Google's ledger is left as the tick left it (the
    review of pull request 207, M2)."""
    gcs, _ = stores
    body = _plant(gcs, "2026-12-26T10:00:00Z", None)
    _install_stopped_at(gcs, "nothing")  # no table to return (that case: below)
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    assert gcs.objects[LEDGER] == body
    assert f"RETURN {LEDGER} unchanged (the tick's own: no watcher cycle finished since the adoption)" in lines


def test_after_a_watcher_cycle_the_ledger_keeps_only_what_no_watcher_pays(stores, capsys, failures_seen,
                                                                       monkeypatch):
    """A watcher cycle that finished after the adoption sent every row of each season it
    computes and of the teams whose bytes differ from the adopted records (what proves those
    entries paid; the records returned beside the ledger hold them). A past season's entry no
    watcher pays (it computes live seasons only) is kept, its debt counted from the return, so
    the daily sweep pays it and the 26 h rule still stands behind it; nothing is erased that was
    not shown sent, and nothing returns already 26 h old (the review of pull request 207, M2)."""
    from src import failures
    from src.row_store import record, send

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z")
    _install_stopped_at(gcs, "nothing")  # no table to return (that case: below)
    monkeypatch.setattr(send, "_now", lambda: 5_000_000.0)
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    assert record.read_owed("main") == {"2019": {"since": 5_000_000.0, "rows": 7, "changed": 0, "changed_since": None}}
    assert any(x.startswith(f"RETURN {LEDGER} written bytes=") for x in lines)
    with failures.run("tick") as run:
        send.judge_owed(record.read_owed("main"), run, 5_000_100.0)
    assert not [f for f in failures_seen if f[2] == "row-store-owed"]


# Where a watcher can stop in the install of a past-season result (`Watcher._install`, then
# `_hand_over_past`), as the private bucket shows it to the return job: nothing written yet;
# the season's tables written, the index header not (its epoch is the commit of the private
# writes); everything in the private bucket, no row sent; the rows sent (the records hold
# them), the index write not made; the install finished.
INSTALL_STEPS = ("nothing", "tables", "header", "rows", "finished")


def _install_stopped_at(gcs, step):
    """The `stores` fixture's private bucket as an install stopped at `step` left it."""
    manifest = storage.read_manifest()
    private = site_store.PRIVATE_FAKE
    if step == "nothing":
        raw = gcs.objects[manifest.blobs[parquet.parquet_logical(PAST, "team_years")]]
        private.put(adopt.table_key(PAST, "team_years"), raw, "no-store", "application/octet-stream")
    if step in ("nothing", "tables"):
        header = {"hist_epoch": manifest.hist_epoch, "hist_epochs": {}}
        private.put(seed_copy.INDEX_HEADER_KEY, json.dumps(header).encode(), "no-store", "application/json")
    if step in ("rows", "finished"):
        private.put(f"state/row_store/main/{PAST}/team_years.json", b'{"schema":1,"publish":41,"rows":{"x":"y"}}',
                    "no-store", "application/json")


@pytest.mark.parametrize("cycled", [False, True], ids=["no-cycle-since-adoption", "cycled"])
@pytest.mark.parametrize("step", INSTALL_STEPS)
def test_a_return_at_any_step_of_an_install_leaves_the_season_s_rows_sent_or_owed(stores, capsys, monkeypatch,
                                                                                  failures_seen, step, cycled):
    """The way back taken while a past-season result is part installed: the watcher keeps no
    ledger, so rows an install had not sent were owed nowhere. Whatever step the install
    reached, the tick resumes either with the tables its row store's rows were built from (no
    table returned) or with the returned tables and the season owed in its ledger, which the
    daily sweep pays from those tables (`send.pay_owed`) and the 26 h bound judges, counted
    from the return. The return cannot tell rows sent from rows not sent, so a season whose
    tables it returns is owed either way; the sweep's payment of rows the row store already
    holds sends nothing."""
    from src import failures
    from src.row_store import record, send

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z" if cycled else None)
    _install_stopped_at(gcs, step)
    before = storage.read_manifest().blobs[parquet.parquet_logical(PAST, "team_years")]
    monkeypatch.setattr(send, "_now", lambda: 5_000_000.0)
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    returned = storage.read_manifest().blobs[parquet.parquet_logical(PAST, "team_years")] != before
    owed = record.read_owed("main")
    assert returned is (step != "nothing")
    if returned:
        assert owed[str(PAST)]["since"] == 5_000_000.0 and owed[str(PAST)]["rows"] > 0
    else:
        assert str(PAST) not in owed
    # The tick's own entries are kept as the ledger rule for its branch keeps them.
    assert ("2027" in owed) is (not cycled)
    # The season's debt counts from the return: not judged at once as owed since the switch.
    with failures.run("job-tba-sweep") as run:
        send.judge_owed({k: e for k, e in owed.items() if k == str(PAST)}, run, 5_000_100.0)
    assert not [f for f in failures_seen if f[2] == "row-store-owed"]


def _fixed_files(year):
    from src.site import events_order_publish, records_files

    return {p: site_store.FAKE.get(site_store.r2_key(p)) for p in records_files.paths(year) + events_order_publish.paths(year)}


@pytest.mark.parametrize("step", INSTALL_STEPS)
def test_a_return_at_any_step_of_an_install_makes_the_season_s_fixed_name_files_current(stores, capsys, step):
    """The fixed-name files an install writes after its index write (the season's record files
    and Events order files) were left as they were by a way back taken before it, read by pages
    and rewritten by nothing until the season's next recompute. Whatever step the install
    reached, after the return each is what the season's returned tables make (the tick's own
    builders, as the fills write them), and a return with no table to return writes none."""
    from src.site import events_order_publish, records_publish

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z")
    _install_stopped_at(gcs, step)
    before = _fixed_files(PAST)
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    after = _fixed_files(PAST)
    if step == "nothing":
        assert after == before
        return
    assert all(v is not None for v in after.values()), after
    # What the tick's builders make of the returned tables is what is there: built again, each
    # file's bytes are the ones held (a write would change none).
    from src import failures

    with failures.run("job-reprocess", long=True):
        records_publish.publish_records(records_publish.read_season(PAST), [], False,
                                        records_publish.read_earlier_seasons(PAST), all_time=False)
        events_order_publish.publish_events_order(events_order_publish.read_season(PAST), False)
    assert _fixed_files(PAST) == after
    assert f"RETURN fixed/{PAST} written (its record files and Events order files, from its tables)" in lines


def test_a_return_that_fails_before_the_fixed_name_files_writes_them_when_run_again(stores, capsys, monkeypatch):
    """The seasons owed their fixed-name files are kept in `state/return_fixed_owed.json` from
    before the index write that names the tables until the files are written: a return that
    fails between them, run again, finds the tables returned and writes the files all the
    same; the record is gone after."""
    from src.site import records_publish

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z")
    writer_fakes.seed_record("returning", "starter-removed")
    real = records_publish.publish_records

    def fails(*a, **k):
        raise RuntimeError("R2 refused the write")

    monkeypatch.setattr(records_publish, "publish_records", fails)
    with pytest.raises(RuntimeError):
        return_to_tick.main()
    assert return_to_tick.FIXED_OWED_KEY in gcs.objects
    monkeypatch.setattr(records_publish, "publish_records", real)
    code, lines = run_return(capsys)
    assert code == 0
    assert all(v is not None for v in _fixed_files(PAST).values())
    assert return_to_tick.FIXED_OWED_KEY not in gcs.objects


def test_a_return_that_fails_after_the_ledger_owes_the_season_when_run_again(stores, capsys, monkeypatch):
    """The ledger is written before the index write that names the returned tables: a return
    that fails between them owes the season already, and the next run, which finds the tables
    still to return, owes it again; one that failed before the ledger returned nothing."""
    from src.row_store import record

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z")
    writer_fakes.seed_record("returning", "starter-removed")
    real = storage.update_manifest

    def fails(*a, **k):
        raise RuntimeError("Google's storage refused the write")

    monkeypatch.setattr(storage, "update_manifest", fails)
    with pytest.raises(RuntimeError):
        return_to_tick.main()
    assert str(PAST) in record.read_owed("main")
    monkeypatch.setattr(storage, "update_manifest", real)
    code, _ = run_return(capsys)
    assert code == 0
    assert str(PAST) in record.read_owed("main")


def test_a_return_run_again_keeps_each_debt_s_age_and_rows(stores, capsys, monkeypatch):
    """A return run a second time (a way back resumed by the next ship) keeps the debts the first
    run wrote as written: the 26 h bound is not started again and no count falls back to the
    adopted one."""
    from src.row_store import record, send

    gcs, _ = stores
    _plant(gcs, "2026-12-26T10:00:00Z", "2026-12-26T10:05:00Z")
    writer_fakes.seed_record("returning", "starter-removed")
    monkeypatch.setattr(send, "_now", lambda: 5_000_000.0)
    assert run_return(capsys)[0] == 0
    first = record.read_owed("main")
    assert {"2019", str(PAST)} <= set(first)
    monkeypatch.setattr(send, "_now", lambda: 5_090_000.0)
    assert run_return(capsys)[0] == 0
    assert record.read_owed("main") == first


def test_return_leaves_the_pages_index_and_returns_the_record_summaries(stores, capsys):
    """The return job writes Google's ``manifest.json`` and nothing pages read: the index in the
    site bucket (``manifest.bin``, its team parts, the live copies) stays the watcher's, newer
    than Google's of the switch, until the tick's full cycle publishes its own. Each past
    season's record summary the watcher holds (installed with a past-season result) reaches
    Google's ``state/records/{year}``, from which the tick rebuilds the All time pair."""
    import zlib

    gcs, _ = stores
    summary = zlib.compress(b'{"season": 2025, "corrected": true}')
    site_store.PRIVATE_FAKE.put(seed_copy.records_key(PAST), summary, "no-store", "application/octet-stream")
    site_store.FAKE.objects["manifest.bin"] = b"the watcher's index"
    site_before = dict(site_store.FAKE.objects)
    writer_fakes.seed_record("returning", "starter-removed")
    code, lines = run_return(capsys)
    assert code == 0
    # Only the returned season's fixed-name files are written (below); the index and every
    # versioned file stay the watcher's.
    fixed = {site_store.r2_key(p) for p in _fixed_files(PAST)}
    assert {k: v for k, v in site_store.FAKE.objects.items() if k not in fixed} == site_before
    assert gcs.objects[f"state/records/{PAST}"] == summary
    assert f"RETURN state/records/{PAST} written bytes={len(summary)}" in lines
    code, lines = run_return(capsys)
    assert f"RETURN state/records/{PAST} unchanged bytes={len(summary)}" in lines


def test_return_keeps_the_higher_epoch(stores, capsys):
    """An epoch Google's index already holds higher than the header's stays."""
    gcs, epoch = stores
    storage.update_manifest(lambda m: m.hist_epochs.update({str(PAST): epoch + 5}))
    writer_fakes.seed_record("returning", "starter-removed")
    code, _ = run_return(capsys)
    assert code == 0
    assert storage.read_manifest().hist_epochs[str(PAST)] == epoch + 5


REFUSED = [
    ("tick", "settled"),
    ("watcher", "settled"),
    ("switching", "drained"),
    ("switching", "first-cycle"),
    ("returning", "begun"),
    ("returning", "returned"),
    ("returning", "holder-none"),
    ("returning", "full-cycle"),
]


@pytest.mark.parametrize("writer,step", REFUSED)
def test_return_refuses_but_at_starter_removed(stores, capsys, writer, step):
    """Only after the starter is removed may Google's side be written: exit 3, the refusal's
    line, nothing written anywhere."""
    gcs, _ = stores
    writer_fakes.seed_record(writer, step)
    google = dict(gcs.objects)
    private = dict(site_store.PRIVATE_FAKE.objects)
    code, lines = run_return(capsys)
    assert code == CONTRACT["refused_exit"]
    assert lines == [f"RETURN refused: the switch record is {writer} {step}"]
    assert dict(gcs.objects) == google and dict(site_store.PRIVATE_FAKE.objects) == private


def test_return_runs_from_exactly_the_contract_s_record():
    for allowed in CONTRACT["allowed_when"]:
        assert return_to_tick.permitted(writer_fakes.record(allowed["writer"], allowed["step"]))
    assert not return_to_tick.permitted(dict(writer_state.ABSENT))
    assert CONTRACT["command"] == "python -m src.watcher.return_to_tick"


def test_return_stops_without_the_watcher_s_records(monkeypatch, capsys):
    """A private bucket with no row store record is not a watcher's state to return: the job
    fails, writing nothing to Google."""
    gcs = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: gcs)
    writer_fakes.seed_record("returning", "starter-removed")
    with pytest.raises(return_to_tick.NothingToReturn):
        return_to_tick.main()
    assert gcs.uploads == []


# --- the real parts together ------------------------------------------------------------


def tick_full_cycle(monkeypatch):
    from src import failures
    from src.data import main as data_main

    monkeypatch.setenv("ROW_STORE_RECORDS", "google")
    with failures.run("cycle-current", long=True):
        data_main._update_curr_year_held(False, False)


@pytest.fixture
def way_back(monkeypatch, tmp_path, row_store, capsys):
    """The slice published by the tick, adopted, then written by a watcher through new
    scores; the starter removed and the return job run. Returns the slice, the watcher and
    a count of the rows the row store takes from here."""
    from tests.test_watcher_adopt import tick_full_cycle as tick_twice
    from tests.watcher_harness import Slice

    sl = Slice(monkeypatch, tmp_path, row_store)
    tick_twice(monkeypatch)
    writer_fakes.seed_record("switching", "drained")
    adopt.main()
    monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        seen = 0
        for _ in range(3):
            sl.move(900)
            seen += w.cycle()["scores_seen"]
        w.drain()
    assert seen >= 1 and w.rows.rows_written > 0
    writer_fakes.seed_record("returning", "starter-removed")
    capsys.readouterr()
    code, _ = run_return(capsys)
    assert code == 0
    taken = []
    rows = row_store._rows

    def counted(store, n, body):
        answer = rows(store, n, body)
        taken.append(answer["rows_written"])
        return answer

    monkeypatch.setattr(row_store, "_rows", counted)
    return sl, w, taken


@pytest.mark.row_store_step
def test_tick_full_cycle_after_return_resolves_every_file(way_back, monkeypatch):
    """What only the real parts together show: after the way back, the tick's full cycle
    writes an index every file of which the site bucket holds, and its prepared files are
    the watcher's but for those that follow the clock."""
    from matchday.reference import differences, prepared
    from src.watcher import store
    from src.google.publish import Manifest
    from tests.test_watcher_adopt import clock_files

    sl, w, _ = way_back
    got = store.read(adopt.MANIFEST_KEY)
    watchers = prepared(site_store.FAKE, Manifest.from_json(got.body))
    tick_full_cycle(monkeypatch)
    tick = prepared(site_store.FAKE, storage.read_manifest())  # LookupError on a file not held
    assert [p for p in differences(tick, watchers) if not clock_files(p)] == []


@pytest.mark.row_store_step
def test_records_after_return_are_the_watchers(way_back, monkeypatch):
    """The row store's last-sent records in Google's storage are the watcher's, which hold
    what the row store holds: the tick's full cycle after the way back sends no row."""
    sl, w, taken = way_back
    private = site_store.PRIVATE_FAKE
    for key, _ in private.list(adopt.ROW_STORE_PREFIX):
        assert sl.gcs.objects[key] == private.objects[key], key
    tick_full_cycle(monkeypatch)
    assert sum(taken) == 0
