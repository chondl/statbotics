"""A scheduled call that did not do its work answers an error (F4.5), and
every pipeline entry point runs inside its run of the failure record
(interfaces 3.3, "Which run each entry point is").

The routes are called through FastAPI's test client with the pipeline's own
work replaced; what each run recorded is read from the failure record's test
hook (``failures_seen``), never from stored objects.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.data.main as data_main
import src.data.router as dr
import src.data.sweep as sweep
from src.constants import CURR_YEAR
from src.data import avatars
from src.data.pipeline_lock import PIPELINE_LOCK
from src.google import site_store, storage
from src.google.publish import Manifest
from src.google.snapshot import Loaded, Unreadable
from tests.fake_gcs import FakeBucket
from tests.test_tba_sweep import FakeTBA, _seed_year, gcs, held  # noqa: F401 (fixtures)
import src.tba.cache as tba_cache

YEAR = str(CURR_YEAR)


@pytest.fixture
def client(monkeypatch):
    sent = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: sent.append(url))
    app = FastAPI()
    app.include_router(dr.data_router, prefix="/v3/data")
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app, raise_server_exceptions=False)


def fails(seen, source):
    return [(kind, subject) for s, what, kind, subject in seen if s == source and what == "fail"]


def starts(seen):
    return [s for s, what, _, _ in seen if what == "start"]


# ------------------------------------------------------------------- the tick


@pytest.fixture
def quiet_gate(monkeypatch):
    """A gate whose probes all succeed and find nothing new."""
    snap = Loaded((None, {}, {}, {}, {}, {}), [])
    monkeypatch.setattr(dr, "read_snapshot", lambda year: snap)
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: False)
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())


def test_a_tick_whose_gate_probe_or_sync_failed_answers_5xx(
    client, quiet_gate, monkeypatch, failures_seen
):
    assert client.get("/v3/site/update_curr_year").status_code == 200
    assert fails(failures_seen, "tick") == []

    # The current season's probe raises: the tick stops there (recorded with
    # the season, and as the run's escaping error).
    def boom(year):
        raise RuntimeError("probe failed")

    monkeypatch.setattr(dr, "read_snapshot", boom)
    resp = client.get("/v3/site/update_curr_year")
    assert resp.status_code == 500
    assert fails(failures_seen, "tick") == [("run-failed", YEAR), ("run-failed", None)]

    # The current season's snapshot cannot be downloaded.
    failures_seen.clear()
    monkeypatch.setattr(dr, "read_snapshot", lambda year: Unreadable("ServiceUnavailable"))
    assert client.get("/v3/site/update_curr_year").status_code == 500
    assert fails(failures_seen, "tick") == [("snapshot-unreadable", YEAR)]

    # The chain probe's manifest read fails.
    failures_seen.clear()
    monkeypatch.setattr(dr, "read_snapshot", lambda year: Loaded((None, {}, {}, {}, {}, {}), []))

    def manifest_unreadable():
        raise storage.ManifestReadError("unreadable")

    monkeypatch.setattr(dr, "chain_gate_pending", manifest_unreadable)
    assert client.get("/v3/site/update_curr_year").status_code == 500
    assert fails(failures_seen, "tick") == [("read-failed", YEAR), ("run-failed", None)]

    # The live copies' sync cannot write its copy record (the time the
    # copies started to differ is not known): a failure at once. A copy that
    # fails is no failure for 15 minutes (test_live_copies.py).
    failures_seen.clear()
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)

    def sync_fails(manifest, **kw):
        raise site_store.MirrorWriteError("live copies failed: copy refused")

    monkeypatch.setattr(site_store, "sync_live_copies", sync_fails)
    assert client.get("/v3/site/update_curr_year").status_code == 500
    assert fails(failures_seen, "tick") == [("live-copy-behind", "live")]


def test_a_tick_whose_record_write_fails_answers_5xx_and_still_starts_its_cycle(
    client, quiet_gate, monkeypatch, private
):
    """Seeing-ship review, finding 7: the tick's end write raising
    RecordUnwritable left the route before its background tasks ran, so the
    cycle it had scheduled was dropped until the next probe."""
    sent = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: sent.append(url))
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: True)

    def refuse(key):
        raise ConnectionError("the private bucket is down")

    private.before_put.append(refuse)
    resp = client.get("/v3/site/update_curr_year")
    assert resp.status_code == 500 and resp.json()["status"] == "error"
    assert [u for u in sent if u.endswith("/v3/data/update_curr_year")]


# ---------------------------------------------------------------- the sweep


def test_a_failed_reprocess_answers_5xx_and_keeps_the_season_failing(
    client, gcs, monkeypatch, failures_seen  # noqa: F811
):
    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    FakeTBA(monkeypatch, {"event/2019aaa/matches": (["fresh"], 'W/"new"')})

    def boom(year):
        raise RuntimeError("reprocess failed")

    monkeypatch.setattr(data_main, "reprocess_year", boom)
    resp = client.get("/v3/data/revalidate_tba")
    assert resp.status_code == 500
    # The sweep's run carries the season, and its failure names it: the
    # failure check keeps the season failing until it reprocesses.
    assert ("job-tba-sweep", "start", None, None) in failures_seen
    assert fails(failures_seen, "job-tba-sweep") == [("run-failed", "2019")]
    # The cursor moved on all the same: one failing season does not hold the
    # sweep of the others.
    assert tba_cache.sweep_cursor() == 2020


def test_a_reprocess_that_records_a_failure_fails_the_sweep(
    client, gcs, monkeypatch, failures_seen  # noqa: F811
):
    """The reprocess joins the sweep's run: a failure it records without
    raising fails the sweep too, and the changed paths' etags stay
    unrecorded for the retry."""
    from src import failures

    _seed_year(2019)
    tba_cache.set_sweep_cursor(2019)
    FakeTBA(monkeypatch, {"event/2019aaa/matches": (["fresh"], 'W/"new"')})

    def records(year):
        with failures.run("job-reprocess", long=True, season=year) as run:
            run.fail("write-failed", f"event/{year}aaa")

    monkeypatch.setattr(data_main, "reprocess_year", records)
    resp = client.get("/v3/data/revalidate_tba")
    assert resp.status_code == 500
    assert resp.json()["errors"] == ["reprocess:2019"]
    assert tba_cache.stored_etag("event/2019aaa/matches") == 'W/"event/2019aaa/matches"'


@pytest.mark.parametrize("code, status", [(404, 500), (401, 500), (418, 500), (503, 200), (429, 200)])
def test_a_sweep_that_recorded_a_failure_answers_500_and_one_with_only_notes_200(
    client, held, failures_seen, code, status  # noqa: F811
):
    held.status("event/2019aaa/matches", code, b'{"x": 1}')
    resp = client.get("/v3/data/revalidate_tba")
    assert resp.status_code == status
    assert resp.json()["status"] == ("error" if status == 500 else "success")


def test_a_sweep_that_fails_before_its_season_is_known_is_recorded(
    client, monkeypatch, failures_seen
):
    def boom(year=None):
        raise RuntimeError("archive unreadable")

    monkeypatch.setattr(sweep.tba_cache, "hydrate", boom)
    assert client.get("/v3/data/revalidate_tba").status_code == 500
    assert fails(failures_seen, "job-tba-sweep") == [("run-failed", None)]


# ---------------------------------------------------------- the daily jobs


def test_a_failed_blob_collection_answers_5xx(client, monkeypatch, failures_seen):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)

    def unreadable(bucket=None):
        raise storage.ManifestReadError("unreadable")

    monkeypatch.setattr(storage, "read_manifest", unreadable)
    resp = client.get("/v3/data/gc_blobs")
    assert resp.status_code == 500
    assert fails(failures_seen, "job-blob-collection") == [
        ("read-failed", "manifest"),
        ("run-failed", None),
    ]


def test_a_failed_team_refresh_answers_5xx(client, monkeypatch, failures_seen):
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=True: [])
    monkeypatch.setattr(data_main, "read_snapshot", lambda year: Unreadable("ServiceUnavailable"))
    resp = client.get("/v3/data/refresh_teams")
    assert resp.status_code == 500
    assert fails(failures_seen, "job-team-refresh") == [("snapshot-unreadable", YEAR)]


def test_a_failed_icon_update_answers_5xx(client, monkeypatch, failures_seen):
    def raises(full=None):
        raise RuntimeError("icon update failed")

    monkeypatch.setattr(avatars, "update_live_icons", raises)
    assert client.get("/v3/data/update_icons").status_code == 500
    assert fails(failures_seen, "job-icon-update") == [("run-failed", None)]


def test_an_icon_job_whose_avatar_state_cannot_be_read_answers_5xx_and_is_run_failed(
    client, monkeypatch, failures_seen
):
    """Stop / carry-on A19: the icon job's own store calls (here the avatar
    state read) have no path of their own in the record: the job stops,
    run-failed, and the path is in the log only."""
    from tests.fake_gcs import FakeBucket

    bucket = FakeBucket()
    bucket.put(avatars.LAST_FULL_KEY, b"anything")

    def unreadable(blob):
        raise ConnectionError("storage did not answer")

    bucket.before_download.append(unreadable)
    monkeypatch.setattr(avatars, "_bucket", lambda: bucket)
    monkeypatch.setattr(avatars, "update_icons", lambda *a, **k: pytest.fail("ran past the read"))
    assert client.get("/v3/data/update_icons").status_code == 500
    assert fails(failures_seen, "job-icon-update") == [("run-failed", None)]


# ------------------------------------------------- every entry point's run


@pytest.fixture
def no_work(monkeypatch, quiet_gate):
    """Every pipeline's work replaced by nothing."""
    monkeypatch.setattr(data_main, "_update_curr_year_held", lambda p, t: None)
    monkeypatch.setattr(data_main, "_refresh_teams_held", lambda: {})
    monkeypatch.setattr(data_main, "_reset_all_years", lambda: None)
    monkeypatch.setattr(
        data_main, "_update_trailing_year_held", lambda full: {"status": "success"}
    )
    monkeypatch.setattr(data_main, "_close_trailing_year_held", lambda: {"status": "not_needed"})
    monkeypatch.setattr(sweep, "_sweep_year", lambda: 2019)
    monkeypatch.setattr(sweep, "_revalidate_tba_held", lambda year, run: {"status": "success"})
    monkeypatch.setattr(avatars, "update_live_icons", lambda full=None: {})
    monkeypatch.setattr(
        storage, "gc_versioned_blobs", lambda dry_run=False: {}
    )
    monkeypatch.setattr(dr, "gc_versioned_blobs", lambda dry_run=False: {})


ENTRY_POINTS = [
    ("/v3/site/update_curr_year", "tick"),
    ("/v3/data/pay_owed", "tick"),
    ("/v3/data/update_curr_year", "cycle-current"),
    ("/v3/data/update_curr_year_debug", "cycle-current"),
    ("/v3/data/reset_curr_year", "cycle-current"),
    ("/v3/data/reset_all_years", "cycle-current"),
    ("/v3/data/update_trailing_year", "cycle-trailing"),
    ("/v3/data/close_trailing_year", "cycle-trailing"),
    ("/v3/data/gc_blobs", "job-blob-collection"),
    ("/v3/data/revalidate_tba", "job-tba-sweep"),
    ("/v3/data/refresh_teams", "job-team-refresh"),
    ("/v3/data/update_icons", "job-icon-update"),
]

# Entry points that skip while another pipeline holds PIPELINE_LOCK.
SKIP_WHEN_BUSY = [
    "/v3/site/update_curr_year",
    "/v3/data/update_curr_year",
    "/v3/data/update_curr_year_debug",
    "/v3/data/reset_curr_year",
    # Seeing-ship review, finding 11: it took no lock, so ticks and jobs ran beside it.
    "/v3/data/reset_all_years",
    "/v3/data/update_trailing_year",
    "/v3/data/close_trailing_year",
    "/v3/data/revalidate_tba",
    "/v3/data/refresh_teams",
]


def test_every_entry_point_of_the_table_runs_in_its_source_and_a_busy_skip_writes_nothing(
    client, no_work, monkeypatch, failures_seen
):
    for path, source in ENTRY_POINTS:
        failures_seen.clear()
        resp = client.get(path)
        assert resp.status_code in (200, 202), path
        assert starts(failures_seen)[:1] == [source], path

    # The reprocess job's driver, alone and inside the sweep's run.
    monkeypatch.setattr(data_main, "_reprocess_year", lambda year: None)
    failures_seen.clear()
    data_main.reprocess_year(2019)
    assert starts(failures_seen) == ["job-reprocess"]

    assert PIPELINE_LOCK.acquire(blocking=False)
    try:
        for path in SKIP_WHEN_BUSY:
            failures_seen.clear()
            body = client.get(path).json()
            assert body["status"] in ("busy", "skipped"), path
            assert failures_seen == [], path
    finally:
        PIPELINE_LOCK.release()


def test_pipeline_routes_are_plain_def():
    """Off the event loop (F4.9): the server answers while any of them runs."""
    import inspect

    for route in dr.data_router.routes + dr.site_router.routes:
        assert not inspect.iscoroutinefunction(route.endpoint), route.path
