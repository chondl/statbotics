"""The Events page's order files of every season but the current one
(design section 3): ``team_to_events/{year}`` and ``event_places/{year}`` at
fixed addresses outside every season's epoch, written at each publish of
their season and by the fill of past seasons from the stored tables."""

import zlib

import orjson
import pytest

import src.constants as constants
import src.data.main as data_main
import src.google.storage as storage
from records_data import event, objs
from src import failures
from src.data.locations import Locations
from src.db.models import TeamEvent
from src.types.enums import EventStatus
from src.google.publish import Manifest
from src.site import events_order_publish as eo
from src.site.freshness import season_windows
from tests.fake_gcs import FakeBucket
from tests.test_records_files import _write_tables, tables  # noqa: F401 (fixture)

CURR = 2027
PAST = 2019
OLD = 2008


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    table = Locations(
        year=PAST,
        teams={},
        events={
            f"{PAST}casj": {"lat": 37.3297, "lng": -121.889, "ca_half": None},
            f"{PAST}cc": {"lat": 37.6604, "lng": -121.8758, "ca_half": None},
            f"{PAST}nope": {"lat": None, "lng": None, "ca_half": None},
        },
    )
    monkeypatch.setattr(eo, "load_locations", lambda y: table if y == PAST else None)


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def season(year):
    """A regional, an offseason event and an event the table cannot place;
    team 254 at the first two, 1678 at the regional."""
    events = [
        event(f"{year}casj", year),
        event(f"{year}cc", year, offseason=True, start_date=f"{year}-10-01", end_date=f"{year}-10-03"),
        event(f"{year}nope", year, start_date=f"{year}-04-01", end_date=f"{year}-04-03"),
    ]
    o = objs(year, events, [])
    o[3].clear()
    for team, key in ((1678, f"{year}casj"), (254, f"{year}cc"), (254, f"{year}casj")):
        o[3][f"{team}-{key}"] = TeamEvent(
            team=team, year=year, event=key, time=0, team_name=f"Team {team}", event_name=key,
            type=o[2][key].type, week=1, status=EventStatus.COMPLETED, first_event=False,
        )
    return o


def read(store, key):
    return orjson.loads(zlib.decompress(store[key]))


def test_a_past_season_s_files_move_no_epoch_and_touch_no_other_file(bucket, mirror):
    """As the record files: only the two files (Google's storage and R2, at
    their fixed addresses) are written; the index, its year epochs and every
    hist file stay as they were."""
    manifest = Manifest(hist_epoch=2, hist_epochs={str(PAST): 4})
    bucket.objects["manifest.json"] = manifest.to_json().encode()
    bucket.objects[f"hist/4/events/{PAST}"] = b"old"
    before = dict(bucket.objects)
    eo.publish_events_order(season(PAST), live=False)
    written = {k for k in bucket.objects if bucket.objects[k] != before.get(k)}
    assert written == {f"team_to_events/{PAST}", f"event_places/{PAST}"}
    assert set(mirror.objects) == {f"team_to_events/{PAST}.bin", f"event_places/{PAST}.bin"}
    assert all(bucket.objects[k] == v for k, v in before.items())
    assert bucket.get_blob(f"team_to_events/{PAST}").cache_control == "public, max-age=60"


def test_each_team_s_events_offseason_included_in_the_current_season_s_shape(bucket):
    eo.publish_events_order(season(PAST), live=False)
    assert read(bucket.objects, f"team_to_events/{PAST}") == {
        "teams": {"254": [f"{PAST}casj", f"{PAST}cc"], "1678": [f"{PAST}casj"]},
    }


def test_places_hold_the_events_the_table_places_rounded_as_the_events_file(bucket):
    """An event with no known coordinates is not in the map."""
    eo.publish_events_order(season(PAST), live=False)
    assert read(bucket.objects, f"event_places/{PAST}") == {
        "places": {f"{PAST}casj": [37.3297, -121.889], f"{PAST}cc": [37.6604, -121.8758]},
    }


def test_a_live_season_s_files_carry_the_windows_of_every_event(bucket):
    """The trailing season: rosters change at offseason events too."""
    o = season(PAST)
    eo.publish_events_order(o, live=True)
    windows = season_windows(list(o[2].values()))
    assert len(windows) == 3
    for path in (f"team_to_events/{PAST}", f"event_places/{PAST}"):
        assert read(bucket.objects, path)["unsettled"] == windows, path


def test_a_season_before_2012_has_no_places_file(bucket, mirror):
    eo.publish_events_order(season(OLD), live=False)
    assert set(mirror.objects) == {f"team_to_events/{OLD}.bin"}
    assert eo.paths(OLD) == [f"team_to_events/{OLD}"]
    assert eo.paths(2012) == ["team_to_events/2012", "event_places/2012"]


def test_a_season_from_2012_without_its_table_is_a_render_failure(bucket, failures_seen):
    """The table is code: a season that should have one and has none is a
    defect, recorded; the other file still publishes."""
    with failures.run("job-reprocess"):
        eo.publish_events_order(season(2013), live=False)
    assert ("job-reprocess", "fail", "render-failed", "event_places/2013") in failures_seen
    assert "event_places/2013" not in bucket.objects
    assert "team_to_events/2013" in bucket.objects


def test_an_unchanged_season_writes_nothing_again(bucket, mirror):
    o = season(PAST)
    eo.publish_events_order(o, live=False)
    uploads, mirrored = len(bucket.uploads), dict(mirror.objects)
    eo.publish_events_order(o, live=False)
    assert len(bucket.uploads) == uploads and mirror.objects == mirrored


def test_the_input_order_does_not_change_the_bytes(bucket):
    """The fill reads the stored tables, in their order: the same season
    makes the same bytes, so a fill after a publish writes nothing."""
    o = season(PAST)
    eo.publish_events_order(o, live=False)
    first = {p: bucket.objects[p] for p in eo.paths(PAST)}
    flipped = (o[0], o[1], dict(reversed(o[2].items())), dict(reversed(o[3].items())), o[4], o[5])
    eo.publish_events_order(flipped, live=False)
    assert {p: bucket.objects[p] for p in eo.paths(PAST)} == first


def test_a_failed_write_is_recorded_and_stops(bucket, monkeypatch, failures_seen):
    def broken(*a, **kw):
        raise OSError("R2 down")

    monkeypatch.setattr(eo.site_store, "mirror_put", broken)
    with pytest.raises(OSError):
        with failures.run("job-reprocess"):
            eo.publish_events_order(season(PAST), live=False)
    assert ("job-reprocess", "fail", "write-failed", f"team_to_events/{PAST}") in failures_seen


def test_a_failed_build_clears_once_it_builds(bucket, monkeypatch, failures_seen):
    monkeypatch.setattr(eo, "load_locations", lambda y: None)
    with failures.run("job-reprocess"):
        eo.publish_events_order(season(PAST), live=False)
    assert ("job-reprocess", "fail", "render-failed", f"event_places/{PAST}") in failures_seen
    table = Locations(year=PAST, teams={}, events={})
    monkeypatch.setattr(eo, "load_locations", lambda y: table)
    with failures.run("job-reprocess"):
        eo.publish_events_order(season(PAST), live=False)
    assert ("job-reprocess", "clear", "render-failed", f"event_places/{PAST}") in failures_seen
    assert read(bucket.objects, f"event_places/{PAST}") == {"places": {}}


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
    monkeypatch.setattr(data_main, "publish_records", lambda *a, **kw: None)
    return made


def test_a_past_season_s_recompute_writes_its_files_settled(pipeline, bucket):
    pipeline[PAST] = season(PAST)
    data_main.process_year(PAST, False, False, True, [], objs(PAST, [], []), {})
    assert set(eo.paths(PAST)) <= set(bucket.objects)
    assert "unsettled" not in read(bucket.objects, f"team_to_events/{PAST}")


def test_a_trailing_cycle_writes_its_files_with_windows(pipeline, bucket, monkeypatch):
    monkeypatch.setattr(data_main.trailing, "is_live_year", lambda y, now=None: True)
    monkeypatch.setattr(data_main, "trailing_publish", lambda *a: False)
    monkeypatch.setattr(data_main, "write_snapshot", lambda *a: None)
    pipeline[PAST] = season(PAST)
    data_main.process_year(PAST, False, False, True, [], objs(PAST, [], []), {})
    for path in eo.paths(PAST):
        assert read(bucket.objects, path)["unsettled"], path


def test_a_malformed_past_table_fails_only_the_places_file_recorded(
    pipeline, bucket, monkeypatch, tmp_path, failures_seen
):
    """A table of 2012 to 2025 holds event coordinates alone, read only for
    ``event_places/{year}``. One that does not parse stops neither the
    season's recompute (the halves step reads no table before 2026) nor its
    other files: its places file keeps its last copy, recorded
    ``render-failed`` (failure record, Sentry), until the table is fixed."""
    from src.data import locations

    (tmp_path / f"{PAST}.json").write_text("{not json")
    monkeypatch.setattr(locations, "TABLES_DIR", tmp_path)
    locations.load_locations.cache_clear()
    monkeypatch.setattr(eo, "load_locations", locations.load_locations)
    monkeypatch.setattr(data_main, "apply_locations", locations.apply_locations)
    pipeline[PAST] = season(PAST)
    try:
        with failures.run("job-reprocess"):
            data_main.process_year(PAST, False, False, True, [], objs(PAST, [], []), {})
    finally:
        locations.load_locations.cache_clear()
    assert ("job-reprocess", "fail", "render-failed", f"event_places/{PAST}") in failures_seen
    assert f"event_places/{PAST}" not in bucket.objects
    assert f"team_to_events/{PAST}" in bucket.objects


# ------------------------------------------------------- filling the past


def test_filling_one_season_writes_what_a_publish_writes(bucket, tables, failures_seen, monkeypatch):  # noqa: F811
    """From the stored tables (year, events, team events), no recompute."""
    o = season(PAST)
    _write_tables(tables, o)
    eo.fill_season(PAST)
    filled = {p: bucket.objects[p] for p in eo.paths(PAST)}
    fresh = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: fresh)
    eo.publish_events_order(o, live=False)
    assert {p: fresh.objects[p] for p in eo.paths(PAST)} == filled
    assert ("job-reprocess", "start", None, None) in failures_seen


def test_filling_every_season_writes_each_past_season(bucket, tables, monkeypatch):  # noqa: F811
    monkeypatch.setattr(eo, "seasons", lambda: [OLD, PAST])
    for year in (OLD, PAST):
        _write_tables(tables, season(year))
    eo.fill_seasons()
    assert {f"team_to_events/{OLD}"} | set(eo.paths(PAST)) <= set(bucket.objects)
    assert f"event_places/{OLD}" not in bucket.objects


def test_the_seasons_filled_are_every_season_but_the_current_one():
    assert eo.seasons()[0] == 2002 and eo.seasons()[-1] == CURR - 1
    assert 2021 not in eo.seasons() and CURR not in eo.seasons()
