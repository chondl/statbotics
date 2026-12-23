"""The gate (GET /v3/site/update_curr_year) probes the trailing year too
(trailing-year refresh spec §5, §7), the trailing data endpoints, and the
/info trailing fields.

The current-year half of the gate is pinned to "no new data" so each test
looks only at the trailing action. The trailing probe runs the REAL
check_year_partial against stubbed TBA readers, so the partial triggers are
the same ones the current year uses.
"""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.data.router as dr
import src.data.tba as data_tba
from src.constants import CURR_YEAR
from src.db.models import ETag
from src.google import storage
from src.google.publish import Manifest
from src.google.snapshot import Absent, Loaded, Refused, Unreadable
from src.types.enums import EventStatus

TY = CURR_YEAR - 1
TODAY = datetime.now().strftime("%Y-%m-%d")
TOMORROW = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")


def mk_event(key, status=EventStatus.ONGOING):
    return SimpleNamespace(
        key=key,
        status=status,
        start_date=TODAY,
        end_date=TOMORROW,
        time=0,
        qual_matches=0,
        current_match=0,
    )


def snapshot_for(events, etags):
    objs = (
        "year",
        {},
        {e.key: e for e in events},
        {},
        {},
        {t.path: t for t in etags},
    )
    return Loaded(objs, [])


TY_EVENT = mk_event(f"{TY}iri")
TY_ETAGS = [
    ETag(year=TY, path=f"{TY}/events", etag="ev1"),
    ETag(year=TY, path=f"{TY}iri/matches", etag="m1"),
    ETag(year=TY, path=f"{TY}iri/rankings", etag="r1"),
    ETag(year=TY, path=f"{TY}iri/alliances", etag="a1"),
]


class Rig:
    def __init__(self, monkeypatch):
        self.calls = []
        self.manifest = Manifest(trailing_year=TY)
        self.snapshots = {CURR_YEAR: snapshot_for([], []), TY: snapshot_for([TY_EVENT], TY_ETAGS)}
        self.events_etag = {TY: "ev1"}
        self.match_etag = "m1"
        self.candidates = []
        self.mp = monkeypatch

        # The cycles' self-calls in ``calls``; the payment's that follows them (a tick that
        # scheduled one pays after it, in a request of its own) in ``sent``, checked by gate().
        self.sent = []

        def get(url, **kw):
            self.sent.append(url)
            if not url.endswith("/v3/data/pay_owed"):
                self.calls.append(url)

        monkeypatch.setattr(dr.requests, "get", get)
        monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
        monkeypatch.setattr(dr, "read_snapshot", lambda year: self.snapshots.get(year, Absent()))
        monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: self.read_manifest())
        # Current year: no new data (the trailing probe is under test).
        real_check = dr.check_year_partial_tba
        monkeypatch.setattr(
            dr,
            "check_year_partial_tba",
            lambda y, e, t: False if y == CURR_YEAR else real_check(y, e, t),
        )
        monkeypatch.setattr(
            data_tba,
            "get_events_tba",
            lambda year, etag=None, cache=True, tier_probes=False: (
                [],
                self.events_etag[year],
            ),
        )
        monkeypatch.setattr(
            data_tba,
            "get_event_matches_tba",
            lambda year, key, time, etag, cache=False: ([], self.match_etag),
        )
        monkeypatch.setattr(
            data_tba,
            "get_event_rankings_tba",
            lambda key, etag, cache=False: ([], etag),
        )
        # The event has no qualification matches, so the gate also probes its
        # alliances (division-alliance events).
        monkeypatch.setattr(
            data_tba,
            "get_event_alliances_tba",
            lambda key, etag, cache=False: (True, etag),
        )
        monkeypatch.setattr(
            data_tba, "get_raw_offseason_events_tba", lambda year: self.candidates
        )
        monkeypatch.setattr(
            data_tba,
            "probe_offseason_event_tba",
            lambda key: (list(range(1, 31)), 40),
        )
        app = FastAPI()
        app.include_router(dr.site_router, prefix="/v3/site")
        self.client = TestClient(app)

    def read_manifest(self):
        if isinstance(self.manifest, Exception):
            raise self.manifest
        return self.manifest

    def gate(self):
        before, cycles = len(self.sent), len(self.calls)
        resp = self.client.get("/v3/site/update_curr_year")
        assert resp.status_code == 200
        sent = self.sent[before:]
        if len(self.calls) > cycles:
            # The payment's self-call, after every cycle this tick started.
            assert sent[-1].endswith("/v3/data/pay_owed") and sent[:-1] == self.calls[cycles:]
        else:
            assert sent == []
        return resp.json()


@pytest.fixture
def rig(monkeypatch):
    return Rig(monkeypatch)


def test_gate_bootstraps_when_marker_absent(rig, trailing_open):
    rig.manifest = Manifest(trailing_year=None)
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": "full", "chain": False}
    assert len(rig.calls) == 1
    assert rig.calls[0].endswith("/v3/data/update_trailing_year?full=1")


def test_gate_bootstraps_when_manifest_absent(rig, trailing_open):
    rig.manifest = None
    assert rig.gate()["trailing"] == "full"


def test_gate_full_when_trailing_snapshot_refused(rig, trailing_open, failures_seen):
    rig.snapshots[TY] = Refused("snapshot schema 3 != expected 2")
    assert rig.gate()["trailing"] == "full"
    assert ("tick", "note", "snapshot-refused", str(TY)) in failures_seen
    del rig.snapshots[TY]  # absent
    assert rig.gate()["trailing"] == "full"


def test_gate_fails_the_tick_when_trailing_snapshot_unreadable(rig, trailing_open, failures_seen):
    rig.snapshots[TY] = Unreadable("ServiceUnavailable")
    resp = rig.client.get("/v3/site/update_curr_year")
    assert resp.status_code == 500
    assert resp.json()["trailing"] is None
    assert ("tick", "fail", "snapshot-unreadable", str(TY)) in failures_seen
    assert rig.calls == []


def test_gate_partial_on_events_list_etag_change(rig, trailing_open):
    rig.events_etag[TY] = "ev2"
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": "partial", "chain": False}
    assert len(rig.calls) == 1
    assert rig.calls[0].endswith("/v3/data/update_trailing_year?full=0")


def test_gate_partial_on_match_change(rig, trailing_open):
    rig.match_etag = "m2"
    assert rig.gate()["trailing"] == "partial"


def test_gate_partial_on_dropped_candidate(rig, trailing_open):
    rig.candidates = [
        {"key": f"{TY}newoff", "start_date": TODAY, "end_date": TOMORROW}
    ]
    assert rig.gate()["trailing"] == "partial"


def test_gate_notes_an_unanswered_events_list_and_probes_it_again(
    rig, trailing_open, failures_seen, monkeypatch, tmp_path
):
    """The dropped-candidate sweep reads the season's events list through the
    real reader. TBA giving no answer within the timeout is the note
    tba-unavailable (src/tba/main.py's table; requirements F2.1: the decision
    stays as it was), not a stopped tick; the next tick reads it again."""
    from src.tba import read_tba
    from tests.fake_tba import FakeTBA

    monkeypatch.setattr(data_tba, "get_raw_offseason_events_tba", read_tba.get_raw_offseason_events)
    fake = FakeTBA.install(monkeypatch, tmp_path)
    fake.timeout(f"events/{TY}")

    assert rig.gate()["trailing"] is None
    assert ("tick", "note", "tba-unavailable", str(TY)) in failures_seen
    assert not [f for f in failures_seen if f[1] == "fail"]

    fake.answer(
        f"events/{TY}",
        [{"key": f"{TY}newoff", "event_type": 99, "start_date": TODAY, "end_date": TOMORROW}],
    )
    assert rig.gate()["trailing"] == "partial"
    assert fake.paths().count(f"events/{TY}") == 2


def test_gate_idle_when_unchanged(rig, trailing_open):
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": None, "chain": False}
    assert rig.calls == []


def test_gate_closes_after_window(rig):
    # Window closed (conftest default), marker still set: close would act.
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": "close", "chain": False}
    assert len(rig.calls) == 1
    assert rig.calls[0].endswith("/v3/data/close_trailing_year")


def test_gate_closes_for_leftover_year_keys(rig):
    rig.manifest = Manifest(
        trailing_year=None, blobs={f"event/{TY}iri": f"v2/event/{TY}iri.abc"}
    )
    assert rig.gate()["trailing"] == "close"


def test_gate_idle_after_close_done(rig):
    rig.manifest = Manifest(
        trailing_year=None,
        blobs={f"parquet/{TY}/matches.parquet": "v2/x.parquet"},
    )
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": None, "chain": False}
    assert rig.calls == []


def test_gate_full_current_cycle_and_trailing_when_current_snapshot_absent(rig, trailing_open):
    del rig.snapshots[CURR_YEAR]
    rig.manifest = Manifest(trailing_year=None, chain_pending=True)
    body = rig.gate()
    assert body == {
        "status": "backgrounded",
        "reason": "snapshot-absent",
        "trailing": "full",
        "chain": False,
    }
    # The full current-season cycle first, then the trailing one; no second
    # reset_curr_year for chain_pending (the full cycle clears it).
    assert [c.rsplit("/v3/", 1)[1] for c in rig.calls] == [
        "data/reset_curr_year",
        "data/update_trailing_year?full=1",
    ]


def test_gate_backgrounds_both(rig, monkeypatch, trailing_open):
    monkeypatch.setattr(dr, "check_year_partial_tba", lambda y, e, t: True)
    body = rig.gate()
    assert body == {"status": "backgrounded", "trailing": "partial", "chain": False}
    assert rig.calls[0].endswith("/v3/data/update_curr_year")
    assert rig.calls[1].endswith("/v3/data/update_trailing_year?full=0")


def test_gate_records_a_manifest_read_error_and_the_tick_stops(rig, failures_seen):
    # A store read that fails stops the tick there (F1.1): recorded, raised
    # (the server answers 500), nothing scheduled; the next tick probes again.
    # The first read of the index is the live copies' sync, at the tick's
    # start: no probe runs after it.
    rig.manifest = storage.ManifestReadError("boom")
    with pytest.raises(storage.ManifestReadError):
        rig.client.get("/v3/site/update_curr_year")
    assert rig.calls == []
    fails = [(k, s) for src, w, k, s in failures_seen if w == "fail"]
    assert fails == [("read-failed", str(CURR_YEAR)), ("run-failed", None)]


def test_gate_records_a_trailing_probe_s_manifest_read_error(
    rig, monkeypatch, trailing_open, failures_seen
):
    rig.manifest = Manifest(trailing_year=TY)
    monkeypatch.setattr(dr, "_sync_live_copies", lambda: None)

    def unreadable(bucket=None):
        raise storage.ManifestReadError("boom")

    monkeypatch.setattr(storage, "read_manifest", unreadable)
    with pytest.raises(storage.ManifestReadError):
        rig.client.get("/v3/site/update_curr_year")
    assert not any(c.endswith("update_trailing_year?full=0") for c in rig.calls)
    assert ("tick", "fail", "read-failed", str(TY)) in failures_seen


# ------------------------------------------------ chain_pending, busy, errors


def test_gate_schedules_chain_when_pending(rig, trailing_open):
    rig.manifest = Manifest(trailing_year=TY, chain_pending=True)
    body = rig.gate()
    assert body == {"status": "skipped", "trailing": None, "chain": True}
    assert len(rig.calls) == 1
    assert rig.calls[0].endswith("/v3/data/reset_curr_year")


def test_gate_schedules_chain_after_window_closed(rig):
    rig.manifest = Manifest(trailing_year=None, chain_pending=True)
    assert rig.gate()["chain"] is True
    assert rig.calls[-1].endswith("/v3/data/reset_curr_year")


def test_gate_leaves_chain_to_scheduled_trailing_request(rig, trailing_open):
    """A scheduled trailing cycle reads chain_pending after its work and
    chains itself: the gate does not send a second reset_curr_year."""
    rig.manifest = Manifest(trailing_year=TY, chain_pending=True)
    rig.events_etag[TY] = "ev2"
    body = rig.gate()
    assert body["trailing"] == "partial" and body["chain"] is False
    assert not any(c.endswith("/v3/data/reset_curr_year") for c in rig.calls)


def test_gate_skips_probes_while_pipeline_busy(rig, monkeypatch, trailing_open):
    from src.data.pipeline_lock import PIPELINE_LOCK

    def no_probe(*a, **k):
        raise AssertionError("the gate must not probe while a pipeline runs")

    monkeypatch.setattr(dr, "read_snapshot", no_probe)
    monkeypatch.setattr(dr, "trailing_gate_action", no_probe)
    monkeypatch.setattr(dr, "chain_gate_pending", no_probe)
    assert PIPELINE_LOCK.acquire(blocking=False)
    try:
        body = rig.gate()
    finally:
        PIPELINE_LOCK.release()
    assert body == {
        "status": "skipped",
        "reason": "pipeline-busy",
        "trailing": None,
        "chain": False,
    }
    assert rig.calls == []


def test_gate_stops_when_current_probe_raises(rig, monkeypatch, trailing_open, failures_seen):
    # The tick stops at the probe that raised (F1.1): recorded, raised, and
    # the trailing half is not scheduled this tick; the next tick runs both.
    rig.manifest = Manifest(trailing_year=None)

    def boom(year):
        if year == CURR_YEAR:
            raise RuntimeError("current-year probe failed")
        return rig.snapshots.get(year)

    monkeypatch.setattr(dr, "read_snapshot", boom)
    with pytest.raises(RuntimeError, match="current-year probe failed"):
        rig.client.get("/v3/site/update_curr_year")
    assert rig.calls == []
    assert ("tick", "fail", "run-failed", str(CURR_YEAR)) in failures_seen


@pytest.fixture
def clock(monkeypatch):
    """The real probe-due rule (the conftest pins it true without the
    ``cadence`` marker) with a monotonic clock the test moves, and the
    process state of a fresh server."""
    now = [1000.0]
    monkeypatch.setattr(dr, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(dr, "_event_windows", {})
    monkeypatch.setattr(dr, "_last_probe_mono", float("-inf"))
    return now


TICK_S = 300.0


@pytest.mark.cadence
def test_a_stopped_tick_is_tried_again_at_the_next_five_minute_tick(
    rig, monkeypatch, clock, trailing_open, failures_seen
):
    """Design, "How the mirror behaves when something fails": a stopped
    update tries again whole at the next five-minute run, not at the next
    hourly probe. An ordinary tick keeps the hourly cadence. The stop here is
    stop / carry-on A22: the home live file's stamp fails, the tick answers
    5xx, recorded, with nothing scheduled."""
    rig.manifest = Manifest(trailing_year=None)  # the trailing half answers "full"

    def unwritable():
        raise RuntimeError("home/live could not be written")

    monkeypatch.setattr(dr.home, "stamp_checked", unwritable)
    with pytest.raises(RuntimeError):
        rig.client.get("/v3/site/update_curr_year")
    assert rig.calls == []
    assert ("tick", "fail", "run-failed", str(CURR_YEAR)) in failures_seen

    # Five minutes later the fault is gone: the tick probes and the trailing
    # half runs.
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: False)
    clock[0] += TICK_S
    assert rig.gate()["trailing"] == "full"
    assert rig.calls[-1].endswith("/v3/data/update_trailing_year?full=1")

    # That tick succeeded: the next one is idle until the hour has passed.
    clock[0] += TICK_S
    assert rig.gate()["reason"] == "idle"


@pytest.mark.cadence
def test_a_tick_whose_trailing_probe_or_chain_read_failed_probes_at_the_next_tick(
    rig, monkeypatch, clock, trailing_open
):
    rig.manifest = Manifest(trailing_year=None, chain_pending=True)
    monkeypatch.setattr(dr, "_sync_live_copies", lambda: None)
    real_pending = dr.chain_gate_pending
    for broken in ("trailing_gate_action", "chain_gate_pending"):
        clock[0] += dr.IDLE_PROBE_INTERVAL_S  # an hourly probe is due

        def boom():
            raise storage.ManifestReadError("boom")

        monkeypatch.setattr(dr, broken, boom)
        with pytest.raises(storage.ManifestReadError):
            rig.client.get("/v3/site/update_curr_year")
        monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
        monkeypatch.setattr(dr, "chain_gate_pending", real_pending)
        clock[0] += TICK_S
        assert rig.gate()["chain"] is True, broken


@pytest.mark.cadence
def test_a_tick_that_records_a_failure_without_stopping_probes_at_the_next_tick(
    rig, monkeypatch, clock
):
    rig.manifest = Manifest(trailing_year=None, blobs={})
    rig.snapshots[CURR_YEAR] = Unreadable("ServiceUnavailable")
    assert rig.client.get("/v3/site/update_curr_year").status_code == 500
    rig.snapshots[CURR_YEAR] = snapshot_for([], [])
    clock[0] += TICK_S
    assert rig.gate() == {"status": "skipped", "trailing": None, "chain": False}


@pytest.mark.cadence
@pytest.mark.parametrize("cycle", ["update_curr_year", "reset_curr_year", "update_trailing_year", "close_trailing_year"])
@pytest.mark.parametrize("how", ["raises", "records", "succeeds"])
def test_a_cycle_that_stopped_or_failed_leaves_the_probe_due_and_a_good_one_does_not(
    rig, monkeypatch, clock, cycle, how
):
    """The cycle a probe scheduled stops: its snapshot is not written, and
    the next five-minute tick probes, sees the same change and runs it again.
    The current-season cycles (and the chain, which is reset_curr_year) run in
    ``cycle-current``; the trailing cycle and window close in
    ``cycle-trailing``."""
    from src import failures

    rig.manifest = Manifest(trailing_year=None, blobs={})
    assert rig.gate()["status"] == "skipped"  # an ordinary probe
    clock[0] += TICK_S
    assert rig.gate()["reason"] == "idle"

    def work(*a, **k):
        if how == "raises":
            raise ConnectionError("storage did not answer")
        if how == "records":
            failures.current().fail("run-failed", None)
        return {}

    monkeypatch.setattr(dr.data_main, "_update_curr_year_held", work)
    monkeypatch.setattr(dr.data_main, "_refresh_teams_held", lambda: {})
    monkeypatch.setattr(dr.data_main, "_update_trailing_year_held", lambda full: work() or {"status": "ok"})
    monkeypatch.setattr(dr.data_main, "_close_trailing_year_held", lambda: work() or {"status": "ok"})
    client = data_client()
    if how == "raises":
        with pytest.raises(ConnectionError):
            client.get(f"/v3/data/{cycle}")
    else:
        client.get(f"/v3/data/{cycle}")
    clock[0] += TICK_S
    body = rig.gate()
    assert (body.get("reason") == "idle") == (how == "succeeds"), body


def test_curr_year_endpoints_report_busy(monkeypatch):
    """A busy skip is never reported as success (lock held elsewhere)."""
    from src.data.pipeline_lock import PIPELINE_LOCK

    ran = []
    monkeypatch.setattr(dr.data_main, "_update_curr_year_held", lambda p, t: ran.append("curr"))
    monkeypatch.setattr(dr.data_main, "_refresh_teams_held", lambda: ran.append("teams") or {})
    client = data_client()
    assert PIPELINE_LOCK.acquire(blocking=False)
    try:
        for path in (
            "/v3/data/reset_curr_year",
            "/v3/data/update_curr_year",
            "/v3/data/update_curr_year_debug",
            "/v3/data/refresh_teams",
        ):
            assert client.get(path).json() == {"status": "busy"}, path
    finally:
        PIPELINE_LOCK.release()
    assert ran == []

    assert client.get("/v3/data/update_curr_year").json() == {"status": "success"}
    assert client.get("/v3/data/reset_curr_year").json() == {"status": "success"}
    assert ran == ["curr", "curr", "teams"]


def test_update_curr_year_returns_busy_sentinel(monkeypatch):
    from src.data.pipeline_lock import PIPELINE_LOCK

    monkeypatch.setattr(dr.data_main, "_update_curr_year_held", lambda p, t: None)
    assert dr.data_main.update_curr_year(partial=True, tba_partial=True) is None
    assert PIPELINE_LOCK.acquire(blocking=False)
    try:
        assert dr.data_main.update_curr_year(partial=True, tba_partial=True) == "busy"
    finally:
        PIPELINE_LOCK.release()


# ---------------------------------------------------------------- endpoints


def data_client():
    app = FastAPI()
    app.include_router(dr.data_router, prefix="/v3/data")
    return TestClient(app)


def test_update_trailing_year_endpoint(monkeypatch):
    seen = []
    monkeypatch.setattr(
        dr.data_main,
        "update_trailing_year",
        lambda full, chain="http": seen.append(full) or {"status": "success"},
    )
    client = data_client()
    assert client.get("/v3/data/update_trailing_year?full=1").json() == {
        "status": "success"
    }
    client.get("/v3/data/update_trailing_year?full=0")
    client.get("/v3/data/update_trailing_year")
    assert seen == [True, False, False]


def test_close_trailing_year_endpoint(monkeypatch):
    monkeypatch.setattr(
        dr.data_main, "close_trailing_year", lambda chain="http": {"status": "busy"}
    )
    assert data_client().get("/v3/data/close_trailing_year").json() == {
        "status": "busy"
    }


def test_trailing_endpoints_are_plain_def():
    import inspect

    assert not inspect.iscoroutinefunction(dr.update_trailing_year_endpoint)
    assert not inspect.iscoroutinefunction(dr.close_trailing_year_endpoint)


# --------------------------------------------------------------------- /info


def test_info_reports_trailing_fields(monkeypatch):
    import main
    from src.google import trailing_publish

    status = {"year": TY, "state": "ok"}
    monkeypatch.setattr(trailing_publish, "read_trailing_status", lambda: status)
    monkeypatch.setattr(
        storage,
        "read_manifest",
        lambda bucket=None: Manifest(hist_epochs={str(TY - 1): 3}),
    )
    monkeypatch.setattr(storage, "manifest_conflicts", 2)
    info = main.get_info()
    assert info["TRAILING_YEAR"] == TY
    assert info["TRAILING_WINDOW_OPEN"] is False
    assert info["TRAILING_STATUS"] == status
    assert info["HIST_EPOCHS"] == {str(TY - 1): 3}
    assert info["HIST_EPOCH_NEXT_MIN"] == max(main.HIST_EPOCH, 3) + 1
    assert "HIST_EPOCH_SHADOWED" not in info
    assert info["MANIFEST_CONFLICTS"] == 2


def test_info_shows_only_the_type_of_a_trailing_cycle_s_error(monkeypatch):
    """Seeing-ship review, finding 4 (F4.3): a status written by an earlier
    release holds the error's text, which can name the R2 storage host."""
    import main
    from src.google import trailing_publish

    status = {
        "year": TY,
        "state": "error",
        "error": "ConnectionError: https://0123abcd.r2.cloudflarestorage.com/statbotics-private/x?k=v",
    }
    monkeypatch.setattr(trailing_publish, "read_trailing_status", lambda: status)
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())
    info = main.get_info()
    assert info["TRAILING_STATUS"] == {"year": TY, "state": "error", "error": "ConnectionError"}
    assert "r2.cloudflarestorage.com" not in json.dumps(info, default=str)


def test_an_unreadable_manifest_makes_info_fail(monkeypatch):
    """/info answers 500 (and the error reaches Sentry) rather than nulls."""
    import main

    def boom(*a, **kw):
        raise storage.ManifestReadError("boom")

    monkeypatch.setattr(storage, "read_manifest", boom)
    with pytest.raises(storage.ManifestReadError):
        main.get_info()


def test_hist_epoch_next_min_rule(monkeypatch):
    """The smallest global HIST_EPOCH a future bump must use: above every
    year epoch and the deployed HIST_EPOCH; None when the manifest is
    unreadable."""
    import main

    monkeypatch.setattr(main, "HIST_EPOCH", 2)
    assert main.hist_epoch_next_min(None) is None
    assert main.hist_epoch_next_min({}) == 3
    assert main.hist_epoch_next_min({"2025": 3, "2024": 5}) == 6
    # A stale entry at or below the global epoch never lowers the answer.
    assert main.hist_epoch_next_min({"2025": 1}) == 3


def test_read_trailing_status(monkeypatch):
    from src.google import trailing_publish
    from tests.fake_gcs import FakeBucket

    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    assert trailing_publish.read_trailing_status() is None
    trailing_publish.write_trailing_status({"year": TY, "state": "ok"})
    assert trailing_publish.read_trailing_status() == {"year": TY, "state": "ok"}
    # A status that does not parse is an error (/info answers 500 for it).
    b.put(trailing_publish.TRAILING_STATUS_OBJECT, b"not json")
    with pytest.raises(ValueError):
        trailing_publish.read_trailing_status()


@pytest.mark.parametrize("which", ["running", "ok"])
def test_a_failed_trailing_status_write_is_recorded_and_stops_the_trailing_cycle(
    which, monkeypatch, failures_seen, trailing_open
):
    """``trailing/status.json`` is written through the pipeline's store like
    any other file (F1.1): a write that fails is recorded ``write-failed``
    and raised, so the trailing cycle fails. The first write fails before
    anything is published; the last one after the publish, which stays."""
    import src.data.main as data_main
    from src.google import store_calls, trailing_publish
    from tests.fake_gcs import FakeBucket

    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)

    def refuse(blob):
        if blob.name != trailing_publish.TRAILING_STATUS_OBJECT:
            return
        current = json.loads(b.objects[blob.name]) if blob.name in b.objects else None
        if which == "running" or (current or {}).get("state") == "running":
            raise ConnectionError("storage did not answer")

    b.before_upload.append(refuse)
    ran = []
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "load_teams_tba", lambda cache=True: [])
    monkeypatch.setattr(data_main, "process_year", lambda *a, **k: ran.append(a[0]))
    monkeypatch.setattr(data_main, "stamp_trailing_bootstrap", lambda year: None)
    monkeypatch.setattr(data_main, "chain_pending_now", lambda: False)
    with pytest.raises(ConnectionError):
        data_main.update_trailing_year(full=True)
    subject = store_calls.subject_of(trailing_publish.TRAILING_STATUS_OBJECT)
    assert ("cycle-trailing", "fail", "write-failed", subject) in failures_seen
    assert any(s == "cycle-trailing" and e == "fail" and k == "run-failed" for s, e, k, _ in failures_seen)
    assert ran == ([] if which == "running" else [TY])
