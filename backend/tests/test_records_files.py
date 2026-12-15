"""Writing the record files (R4.5, R4.6, R4.7), against the in-memory
stores: fixed addresses outside every season's epoch, the seasons'
summaries and ``records/all/teams``, and the fill of past seasons from the
stored tables."""

import os
import zlib
from pathlib import Path

import orjson
import pytest

import src.constants as constants
import src.data.main as data_main
import src.google.storage as storage
from records_data import event, match, objs, teams_rows
from src import failures
from src.db.models.event import EventORM
from src.db.models.match import MatchORM
from src.db.models.team import TeamORM
from src.db.models.team_event import TeamEventORM
from src.db.models.team_year import TeamYearORM
from src.db.models.year import YearORM
from src.db_duckdb import main as duck
from src.google.parquet import serialize_table
from src.google.publish import Manifest
from src.site import records_files as rf
from src.site import records_publish as rp
from tests.fake_gcs import FakeBucket

CURR = 2004
PAST = 2003
SEASON_FILES = ("holders", "matches", "teams", "regions")


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    monkeypatch.setattr(rf, "default_start", lambda objs: -1.0)
    rp._read.clear()


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def season(year, score=100, n=12):
    e = event(f"{year}casj", year)
    ms = [
        match(f"s{year}-{i}", e.key, year, [1, 2], [3, 4], score, 10, i)
        for i in range(n)
    ]
    return objs(year, [e], ms)


def read(store, key):
    return orjson.loads(zlib.decompress(store[key]))


def test_a_past_season_s_record_files_move_no_epoch_and_touch_no_other_file(bucket, mirror):
    """R4.6: only the record files (Google's storage and R2, at their fixed
    addresses) and the season's summary are written; the index, its year
    epochs and every hist file stay as they were."""
    manifest = Manifest(hist_epoch=2, hist_epochs={str(PAST): 4})
    bucket.objects["manifest.json"] = manifest.to_json().encode()
    bucket.objects[f"hist/4/events/{PAST}"] = b"old"
    before = dict(bucket.objects)
    rp.publish_records(season(PAST), teams_rows([1, 2, 3, 4]), live=False)
    written = {k for k in bucket.objects if bucket.objects[k] != before.get(k)}
    assert written == {f"records/{PAST}/{f}" for f in SEASON_FILES} | {f"state/records/{PAST}"}
    assert set(mirror.objects) == {f"records/{PAST}/{f}.bin" for f in SEASON_FILES}
    assert all(bucket.objects[k] == v for k, v in before.items())
    holders = read(bucket.objects, f"records/{PAST}/holders")
    assert holders["year"] == PAST and "unsettled" not in holders
    assert bucket.get_blob(f"records/{PAST}/teams").cache_control == "public, max-age=60"


def test_an_unchanged_season_writes_nothing_again(bucket, mirror):
    o = season(PAST)
    rp.publish_records(o, None, live=False)
    uploads, mirrored = len(bucket.uploads), dict(mirror.objects)
    rp.publish_records(o, None, live=False)
    assert len(bucket.uploads) == uploads and mirror.objects == mirrored


def test_a_live_season_s_files_carry_their_windows(bucket):
    rp.publish_records(season(CURR), None, live=True)
    for name in SEASON_FILES:
        assert read(bucket.objects, f"records/{CURR}/{name}")["unsettled"], name


def _start_all_teams(bucket, monkeypatch):
    monkeypatch.setattr(rp, "_read_teams", lambda: teams_rows([1, 2, 3, 4]))
    for year in (2002, PAST, CURR):
        rp.publish_records(season(year), None, live=year == CURR, all_time=False)
    rp.publish_all_time(None)


def test_records_all_teams_is_left_alone_until_the_fill_starts_it(bucket, monkeypatch):
    rp.publish_records(season(PAST), None, live=False)
    assert rf.ALL_TEAMS not in bucket.objects
    _start_all_teams(bucket, monkeypatch)
    all_teams = read(bucket.objects, rf.ALL_TEAMS)
    assert {r["team"]: r["matches"] for r in all_teams["teams"]}[1] == 36
    # The current season is live: its season events' windows.
    assert all_teams["unsettled"] and all_teams["played"] is True


def test_a_recomputed_past_season_rewrites_its_files_and_all_time(bucket, monkeypatch):
    """R4.7, at the publish: a past season whose results changed rewrites
    its record files and records/all/teams."""
    _start_all_teams(bucket, monkeypatch)
    before = read(bucket.objects, rf.ALL_TEAMS)
    rp.publish_records(season(PAST, n=20), None, live=False)
    after = read(bucket.objects, rf.ALL_TEAMS)
    assert {r["team"]: r["matches"] for r in after["teams"]}[1] == 44
    assert before != after
    assert read(bucket.objects, f"records/{PAST}/teams")["teams"][0]["matches"] == 20


def test_a_season_with_no_summary_is_a_render_failure_and_the_last_copy_stays(
    bucket, monkeypatch, failures_seen
):
    _start_all_teams(bucket, monkeypatch)
    last = bucket.objects[rf.ALL_TEAMS]
    del bucket.objects[f"state/records/2002"]
    with failures.run("job-reprocess"):
        rp.publish_records(season(PAST, n=20), None, live=False)
    assert bucket.objects[rf.ALL_TEAMS] == last
    assert ("job-reprocess", "fail", "render-failed", rf.ALL_TEAMS) in failures_seen
    with failures.run("job-reprocess"):
        rp.publish_records(season(2002), None, live=False)
    assert ("job-reprocess", "clear", "render-failed", rf.ALL_TEAMS) in failures_seen
    assert bucket.objects[rf.ALL_TEAMS] != last


def test_a_failed_record_write_is_recorded_and_stops(bucket, monkeypatch, failures_seen):
    def broken(*a, **kw):
        raise OSError("R2 down")

    monkeypatch.setattr(rp.site_store, "mirror_put", broken)
    with pytest.raises(OSError):
        with failures.run("job-reprocess"):
            rp.publish_records(season(PAST), None, live=False)
    assert ("job-reprocess", "fail", "write-failed", f"records/{PAST}/holders") in failures_seen


# ------------------------------------------------- the pipeline's branches


@pytest.fixture
def pipeline(monkeypatch, bucket):
    """process_year with every step before the publish stood in for."""
    made = {}

    def fake_tba(year_num, teams, objs_in, partial, cache):
        src = made[year_num]
        for i in range(1, 5):
            objs_in[i].clear()
            objs_in[i].update(src[i])
        return [], (src[0],) + tuple(objs_in[1:])

    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "process_year_tba", fake_tba)
    monkeypatch.setattr(data_main, "apply_locations", lambda objs, year: None)
    monkeypatch.setattr(data_main, "process_year_avg", lambda year_obj, m: year_obj)
    monkeypatch.setattr(data_main, "process_year_wins", lambda o: o)
    monkeypatch.setattr(data_main, "process_year_epa", lambda o, aty: o)
    monkeypatch.setattr(data_main, "run_invariants", lambda o, y: None)
    monkeypatch.setattr(data_main.tba_cache, "hydrate", lambda y: None)
    monkeypatch.setattr(data_main.tba_cache, "persist", lambda: None)
    monkeypatch.setattr(data_main, "write_parquet", lambda *a: None)
    monkeypatch.setattr(data_main, "publish_past_year", lambda year, rendered: "unchanged")
    monkeypatch.setattr(data_main, "render_site_blobs", lambda *a, **kw: {})
    monkeypatch.setattr(rp, "_read_teams", lambda: teams_rows([1, 2, 3, 4]))
    return made


def test_a_past_season_s_recompute_writes_its_record_files(pipeline, bucket):
    """R4.7: the past-season branch of process_year (the daily sweep's and
    reprocess_year's recompute) writes the season's record files."""
    pipeline[PAST] = season(PAST)
    data_main.process_year(PAST, False, False, True, [], objs(PAST, [], []), {})
    assert {f"records/{PAST}/{f}" for f in SEASON_FILES} <= set(bucket.objects)
    assert "unsettled" not in read(bucket.objects, f"records/{PAST}/teams")


def test_a_trailing_cycle_writes_its_record_files_with_windows(pipeline, bucket, monkeypatch):
    monkeypatch.setattr(data_main.trailing, "is_live_year", lambda y, now=None: True)
    monkeypatch.setattr(data_main, "trailing_publish", lambda *a: False)
    monkeypatch.setattr(data_main, "write_snapshot", lambda *a: None)
    pipeline[PAST] = season(PAST)
    data_main.process_year(PAST, False, False, True, [], objs(PAST, [], []), {})
    assert read(bucket.objects, f"records/{PAST}/teams")["unsettled"]


# ------------------------------------------------------- filling the past


def _write_tables(base, o):
    year = o[0].year
    d = os.path.join(base, duck.PARQUET_PREFIX, str(year))
    os.makedirs(d, exist_ok=True)
    for name, rows, orm in (
        ("year", [o[0]], YearORM),
        ("team_years", list(o[1].values()), TeamYearORM),
        ("events", list(o[2].values()), EventORM),
        ("team_events", list(o[3].values()), TeamEventORM),
        ("matches", list(o[4].values()), MatchORM),
        ("teams", teams_rows([1, 2, 3, 4]), TeamORM),
    ):
        Path(d, f"{name}.parquet").write_bytes(serialize_table(rows, orm))


@pytest.fixture
def tables(tmp_path, monkeypatch):
    base = str(tmp_path)
    monkeypatch.setattr(duck, "_sync", lambda: base)
    monkeypatch.setattr(duck, "_con", None)
    return base


def test_filling_one_season_builds_its_files_from_the_stored_tables(
    bucket, tables, failures_seen, monkeypatch
):
    """R4.5 step 2: no recompute, the same files a publish of the season's
    objects writes."""
    o = season(PAST)
    _write_tables(tables, o)
    rp.fill_season(PAST)
    filled = {f: bucket.objects[f"records/{PAST}/{f}"] for f in SEASON_FILES}
    assert rf.ALL_TEAMS not in bucket.objects
    fresh = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: fresh)
    rp.publish_records(o, None, live=False, all_time=False)
    assert {f: fresh.objects[f"records/{PAST}/{f}"] for f in SEASON_FILES} == filled
    assert ("job-reprocess", "start", None, None) in failures_seen


def test_filling_every_season_writes_all_time_last(bucket, tables, monkeypatch):
    for year in (2002, PAST):
        _write_tables(tables, season(year))
    rp.publish_records(season(CURR), None, live=True, all_time=False)
    rp.fill_seasons()
    for year in (2002, PAST):
        assert f"records/{year}/teams" in bucket.objects
    all_teams = read(bucket.objects, rf.ALL_TEAMS)
    assert {r["team"]: r["matches"] for r in all_teams["teams"]}[1] == 36
