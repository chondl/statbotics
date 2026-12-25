"""The adoption (``python -m src.watcher.adopt``; the watcher-in-production plan, interface 4;
the design details, "The writer switch, step by step", step 4, and "The first start over
production's full state"): what Google's storage holds that the watcher's first start needs,
copied into the private bucket, only when the switch record says the tick wrote the index
last.

Google's storage is the suite's fake bucket (``tests/fake_gcs.py``), the private bucket
``site_store.PRIVATE_FAKE``; the tick's tables are read through ``db_duckdb.snapshot`` from a
directory made from what this test's index names, as ``tests/watcher_harness.py`` does."""

import hashlib
import io
import json
import pickle
import tarfile
from pathlib import Path

import pytest

from src import writer_state
from src.db.models import Team, TeamYear, Year
from src.google import parquet, site_store, storage
from src.google.publish import Manifest
from src.watcher import adopt, seed_copy
from tests import writer_fakes
from tests.fake_gcs import FakeBucket

DATA = Path(__file__).parent / "data"
CONTRACT = json.loads((DATA / "watcher_production_contract.json").read_text())["jobs"]["adopt"]
PAST = 2025

# The TBA cache's archive of the past season, as `tba_cache.pack_archive` writes it: each
# path's pickled answer at `{path}/data.p` and `manifest.json`, path -> etag (and the
# archive's own reserved key, which is no path). SEEN in production on Thu 2026-12-24
# (`tba-cache/2025.tar.gz`): 1,118 `{path}/data.p` and `manifest.json`, no other member; the
# manifest's entries hold `etag` and `last_validated`, its one reserved key `__archive__`;
# every entry has its answer and every answer its entry; the answers are TBA's parsed JSON
# (lists and dicts). Every past season but 2021 has its archive.
ANSWERS = {
    f"events/{PAST}": ([{"key": f"{PAST}casj"}], 'W/"e1"'),
    f"event/{PAST}casj/matches": ([{"key": f"{PAST}casj_qm1", "score": 12}], 'W/"m1"'),
    f"event/{PAST}casj/teams/simple": ([{"team_number": 254}], None),
}


def archive(answers, without=None):
    """``without``: a path whose pickle the archive leaves out."""
    buf = io.BytesIO()
    manifest = {url: {"etag": etag, "last_validated": "2026-12-20T00:00:00Z"} for url, (_, etag) in answers.items()}
    manifest["__archive__"] = {"meta_persisted": "2026-12-20T00:00:00Z"}
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for url, (data, _) in answers.items():
            if url == without:
                continue
            body = pickle.dumps(data)
            info = tarfile.TarInfo(f"{url}/data.p")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
        raw = json.dumps(manifest).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(raw)
        tar.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


@pytest.fixture
def google(monkeypatch, tmp_path):
    """Production's Google side before the switch: an index with the past season's tables,
    the row store's last-sent records and ledger, the icon update's state, the TBA cache's
    archive of the past season and its record summary."""
    from src.db_duckdb import main as duck
    from src.google import snapshot

    gcs = FakeBucket()
    for module in (storage, parquet, snapshot):
        monkeypatch.setattr(module, "_bucket", lambda: gcs)
    dirs = []

    def tables_dir():
        base = tmp_path / f"tables{len(dirs)}"
        dirs.append(base)
        manifest = storage.read_manifest()
        for logical, key in ({} if manifest is None else manifest.blobs).items():
            if logical.startswith("parquet/"):
                path = base / logical
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gcs.objects[key])
        base.mkdir(parents=True, exist_ok=True)
        return str(base)

    monkeypatch.setattr(duck, "_sync", tables_dir)
    teams = [Team(team=254, name="Cheesy Poofs"), Team(team=1678, name="Citrus Circuits")]
    team_years = {f"{t.team}_{PAST}": TeamYear(team=t.team, year=PAST, name=t.name, count=1, norm_epa=1500.0 + t.team)
                  for t in teams}
    parquet.write_parquet(PAST, (Year(year=PAST), team_years, {}, {}, {}, {}), teams)
    gcs.put("state/row_store/main/2025/matches.json", b'{"schema":1,"publish":3,"rows":{"2025casj_qm1":"ab"}}')
    gcs.put("state/row_store/main/teams.json", b'{"schema":1,"publish":9,"rows":{"254":"cd"}}')
    gcs.put("state/row_store/main/owed.json", b'{"schema":1,"owed":{}}')
    gcs.put("state/avatars/2025", b'{"etags":{"2025casj":"W/\\"a\\""}}')
    gcs.put("state/avatars/last_full", b'{"2025":"2026-12-20"}')
    gcs.put(f"tba-cache/{PAST}.tar.gz", archive(ANSWERS))
    gcs.put(f"state/records/{PAST}", b'{"summary":1}')
    return gcs


def private_objects():
    return dict(site_store.PRIVATE_FAKE.objects)


def run_adopt(capsys):
    """The job's main as its process runs it: its exit code and its lines."""
    try:
        adopt.main()
        code = 0
    except SystemExit as e:
        code = e.code
    return code, capsys.readouterr().out.splitlines()


def test_adopt_copies_every_key(google, capsys):
    """Each object the details' step 4 lists, at its key, byte for byte where it is a copy;
    one line per object; the row code's version; exit 0. A second run writes nothing."""
    writer_fakes.seed_record("switching", "drained")
    code, lines = run_adopt(capsys)
    assert code == 0
    got = private_objects()
    manifest = storage.read_manifest()
    assert Manifest.from_json(got[adopt.MANIFEST_KEY]).to_json() == manifest.to_json()
    for name in ("state/row_store/main/2025/matches.json", "state/row_store/main/teams.json",
                 "state/row_store/main/owed.json"):
        assert got[name] == google.objects[name]
    assert got["watcher/avatars/2025"] == google.objects["state/avatars/2025"]
    assert got["watcher/avatars/last_full"] == google.objects["state/avatars/last_full"]
    for table in ("team_years", "events", "team_events", "matches", "teams", "year"):
        logical = parquet.parquet_logical(PAST, table)
        assert got[adopt.table_key(PAST, table)] == google.objects[manifest.blobs[logical]]
    # The past copy and the index header (seed_copy's), the past inputs among them.
    for key in (seed_copy.PAST_KEY, seed_copy.INDEX_HEADER_KEY, seed_copy.records_key(PAST),
                seed_copy.PAST_EVENTS_KEY, seed_copy.TEAM_EVENT_TEAMS_KEY, seed_copy.PREV_SEASON_KEY):
        assert key in got, key
    from src.watcher import sweep

    assert sweep.answers_key(PAST) in got
    # One line per object written, each in the contract's form.
    adopted = [line for line in lines if line.startswith("ADOPT ") and not line.startswith("ADOPT row-code")]
    keys = {line.split()[1] for line in adopted}
    assert keys == set(got) - {writer_state.KEY, "failures/writer-switch-jobs.json"}
    for line in adopted:
        assert line.split()[2] == "written" and line.split()[3] == f"bytes={len(got[line.split()[1]])}"
    from src.row_store import rows

    assert f"ADOPT row-code inputs={rows.inputs_version()} digests={rows.digest_version()}" in lines

    # Idempotent: the run of W2 after the timing run under `tick` writes only what changed.
    puts = len(site_store.PRIVATE_FAKE.puts)
    code, lines = run_adopt(capsys)
    assert code == 0
    assert all(line.split()[2] == "unchanged" for line in lines if line.startswith("ADOPT ") and "row-code" not in line)
    assert [k for k in site_store.PRIVATE_FAKE.puts[puts:] if k != "failures/writer-switch-jobs.json"] == []


def test_adopt_carries_sweep_etags(google, capsys):
    """Each path of a past season's TBA cache archive with its ETag and the digest of its
    answer, as the sweep holds them, so the nightly pass's recheck asks exactly as the sweep
    did; the archive's reserved key is no path."""
    from src.watcher import store, sweep

    writer_fakes.seed_record("tick", "settled")
    code, _ = run_adopt(capsys)
    assert code == 0
    # Read back by the nightly recheck's own reader (unit 5's `sweep.read_answers`).
    assert sweep.read_answers(store, PAST) == {url: (etag, sweep.answer_digest(data))
                                               for url, (data, etag) in ANSWERS.items()}
    canonical = json.dumps(ANSWERS[f"events/{PAST}"][0], sort_keys=True, separators=(",", ":")).encode()
    assert sweep.answer_digest(ANSWERS[f"events/{PAST}"][0]) == hashlib.sha256(canonical).hexdigest()
    # A season with no archive has no stored answers: nothing is made up for it.
    assert sweep.read_answers(store, 2024) is None


def test_adopt_stops_on_an_archive_path_without_its_answer(google, capsys):
    """A path the archive's manifest holds with no answer beside it is no stored answer to
    digest: the job fails rather than store an ETag the recheck would trust."""
    google.put(f"tba-cache/{PAST}.tar.gz", archive(ANSWERS, without=f"events/{PAST}"))
    writer_fakes.seed_record("switching", "drained")
    with pytest.raises(adopt.NothingToAdopt, match=f"events/{PAST}/data.p"):
        adopt.main()


REFUSED = [
    ("switching", "prepared", {}),
    ("switching", "paused", {}),
    ("switching", "adopted", {}),
    ("switching", "drained", {"index_last_written_by": "watcher"}),
    ("switching", "first-cycle", {}),
    ("watcher", "settled", {}),
    ("returning", "begun", {}),
    ("returning", "full-cycle", {}),
]


@pytest.mark.parametrize("writer,step,fields", REFUSED)
def test_adopt_refuses_unless_tick_wrote_last(google, capsys, writer, step, fields):
    """Any record but the contract's two: exit 3, the refusal's line, nothing written (not
    even the run's record)."""
    planted, _ = writer_fakes.seed_record(writer, step, **fields)
    before = private_objects()
    code, lines = run_adopt(capsys)
    assert code == CONTRACT["refused_exit"]
    assert lines == [f"ADOPT refused: the switch record is {writer} {step}, index last written by "
                     f"{planted['index_last_written_by']}"]
    assert private_objects() == before


def test_adopt_runs_from_exactly_the_contract_s_records():
    for allowed in CONTRACT["allowed_when"]:
        assert adopt.permitted(writer_fakes.record(allowed["writer"], allowed["step"]))
    assert adopt.permitted(dict(writer_state.ABSENT))
    assert CONTRACT["command"] == "python -m src.watcher.adopt"
    assert adopt.MANIFEST_KEY in json.loads((DATA / "watcher_production_contract.json").read_text())["keys"]


def test_adopt_stops_on_a_record_that_does_not_parse(google, capsys):
    """A switch record that is not a record is no permission: the job fails, writing nothing."""
    site_store.PRIVATE_FAKE.put(writer_state.KEY, b'{"writer": "tick"}', "no-store", "application/json")
    before = private_objects()
    with pytest.raises(writer_state.BadRecord):
        adopt.main()
    assert private_objects() == before


def tick_full_cycle(monkeypatch):
    """The tick's own full current-season cycle, publishing for real: Google's index and
    tables, the site bucket, the row store and its last-sent records in Google's storage, as
    production's tick does. Run twice, as production's tick has run before: `events/all`
    reads the season's own table, which a first cycle has not yet written
    (``Slice.tick_publish``)."""
    from src import failures
    from src.data import main as data_main

    monkeypatch.setenv("ROW_STORE_RECORDS", "google")
    for _ in range(2):
        with failures.run("cycle-current", long=True):
            data_main._update_curr_year_held(False, False)


def clock_files(path: str) -> bool:
    """The files that follow the clock, which a cycle writes whatever TBA says: the home
    files and the Upcoming files (with their names in the index)."""
    from matchday.reference import INDEX_NAMES

    name = path[len(INDEX_NAMES):] if path.startswith(INDEX_NAMES) else path
    return name.startswith(("home/", "upcoming_matches.")) or path == site_store.INDEX_KEY


@pytest.mark.row_store_step
def test_first_cycle_after_adoption_writes_only_clock_files(monkeypatch, tmp_path, row_store, capsys):
    """What only the real parts together show: the tick publishes the slice (its index, its
    tables, its rows and their records), the adoption copies Google's side, and the watcher's
    first start over it, at the same moment of the same answers, sends no row and changes
    no prepared file but those that follow the clock. So the first production cycle writes
    only real differences (the design, "The first start over production's full state")."""
    from matchday.reference import differences, prepared
    from tests.watcher_harness import Slice

    sl = Slice(monkeypatch, tmp_path, row_store)
    tick_full_cycle(monkeypatch)
    before = prepared(site_store.FAKE, storage.read_manifest())
    writer_fakes.seed_record("switching", "drained")
    code, _ = run_adopt(capsys)
    assert code == 0
    monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
    # The slice is whole on both sides: scored matches computed and sent, files published.
    matches = row_store.stores["main"].rows["matches"]
    assert len(matches) > 100 and len(w.objs[sl.season][4]) == len(matches)
    assert sum(p.startswith("team/") for p in before) > 100
    assert w.rows.rows_written == 0 and w.rows.upserted == 0
    after = prepared(site_store.FAKE, store_manifest())
    assert [p for p in differences(after, before) if not clock_files(p)] == []
    assert after.keys() == before.keys()


def store_manifest() -> Manifest:
    from src.watcher import store

    got = store.read(adopt.MANIFEST_KEY)
    assert got is not None
    return Manifest.from_json(got.body)


def test_adopt_stops_without_google_s_index(monkeypatch, capsys):
    """No `manifest.json` at Google is not an empty index to adopt: the job fails."""
    gcs = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: gcs)
    writer_fakes.seed_record("switching", "drained")
    with pytest.raises(adopt.NothingToAdopt):
        adopt.main()
    assert adopt.MANIFEST_KEY not in site_store.PRIVATE_FAKE.objects


def test_the_adoption_and_the_return_job_run_under_a_source_the_drain_does_not_hold():
    """A failed adoption leaves its source's run open (``last_started`` after
    ``last_finished``); the next ship's drain must not wait that out for an hour with the
    server refusing and no writer. So the adoption and the return job run under their own
    source, ``writer-switch-jobs``, which has no ``open_s`` (the drain judges only sources with
    one), and never under ``job-reprocess``, which the drain holds open for 3,600 s."""
    from src import failures
    from src.watcher import return_to_tick

    assert adopt.SOURCE == return_to_tick.SOURCE == "writer-switch-jobs"
    table = {s["name"]: s for s in json.loads((Path(failures.__file__).parent / "sources.json").read_text())["sources"]}
    assert "open_s" not in table["writer-switch-jobs"]
    assert table["writer-switch-jobs"]["late"] == {"rule": "never"}
