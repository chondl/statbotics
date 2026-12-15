"""The refresh cadence (owner choice 5): the scheduler ticks every five
minutes; a tick probes TBA while an event of a live year is within its
dates, else hourly. No page triggers a refresh."""

from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import src.constants as constants
import src.data.router as dr
from src.db.models import Event, Year
from src.google import storage
from src.google.publish import Manifest
from src.google.snapshot import Loaded
from src.types.enums import EventStatus, EventType

NOW = datetime(2027, 3, 20, 18, 0, tzinfo=timezone.utc)


def test_events_in_play_uses_the_wide_utc_window():
    # A Sunday event in Asia is already within its dates at 10:00 UTC Saturday
    # (now + 14 h is Sunday); an event that ended Friday is out by Saturday
    # 12:00 UTC (now - 12 h is Saturday).
    assert dr.events_in_play([("2027-03-21", "2027-03-21")], datetime(2027, 3, 20, 10, tzinfo=timezone.utc))
    assert not dr.events_in_play([("2027-03-22", "2027-03-23")], datetime(2027, 3, 20, 10, tzinfo=timezone.utc))
    assert dr.events_in_play([("2027-03-18", "2027-03-19")], datetime(2027, 3, 20, 11, tzinfo=timezone.utc))
    assert not dr.events_in_play([("2027-03-18", "2027-03-19")], datetime(2027, 3, 20, 13, tzinfo=timezone.utc))


def test_probe_due():
    in_play = [("2027-03-19", "2027-03-21")]
    idle = [("2027-04-01", "2027-04-03")]
    # A fresh process knows nothing: probe.
    assert dr.probe_due(None, float("-inf"), NOW, 100.0)
    # Events within their dates: every five-minute tick probes.
    assert dr.probe_due(in_play, 100.0, NOW, 400.0)
    # Nothing in play: only once the hourly interval has passed.
    assert not dr.probe_due(idle, 100.0, NOW, 400.0)
    assert not dr.probe_due(idle, 100.0, NOW, 100.0 + dr.IDLE_PROBE_INTERVAL_S - 1)
    assert dr.probe_due(idle, 100.0, NOW, 100.0 + dr.IDLE_PROBE_INTERVAL_S)


def snapshot_with(start, end):
    year = constants.CURR_YEAR
    ev = Event(
        key=f"{year}casj", year=year, name="x", time=0, start_date=start, end_date=end,
        type=EventType.REGIONAL, week=1, status=EventStatus.UPCOMING,
    )
    return Loaded((Year(year=year), {}, {ev.key: ev}, {}, {}, {}), [])


@pytest.fixture
def gate(monkeypatch):
    probes = []
    stamps = []
    monkeypatch.setattr(dr, "_event_windows", {})
    monkeypatch.setattr(dr, "_last_probe_mono", float("-inf"))
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: None)
    monkeypatch.setattr(dr.home, "stamp_checked", lambda: stamps.append(1))
    monkeypatch.setattr(storage, "read_manifest", lambda bucket=None: Manifest())

    def check(year, events, etags):
        probes.append(year)
        return False

    monkeypatch.setattr(dr, "check_year_partial_tba", check)
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    return TestClient(app), probes, stamps


@pytest.mark.cadence
def test_idle_ticks_skip_between_hourly_probes(gate, monkeypatch):
    client, probes, stamps = gate
    monkeypatch.setattr(dr, "read_snapshot", lambda y: snapshot_with("2099-01-01", "2099-01-02"))
    assert client.get("/v3/site/update_curr_year").json()["status"] == "skipped"
    assert probes == [constants.CURR_YEAR] and stamps == [1]
    # The next five-minute tick: nothing in play, under an hour: no probe.
    body = client.get("/v3/site/update_curr_year").json()
    assert body == {"status": "skipped", "reason": "idle", "trailing": None, "chain": False}
    assert len(probes) == 1
    # A manual poke always probes.
    client.get("/v3/site/update_curr_year?force=1")
    assert len(probes) == 2


@pytest.mark.cadence
def test_every_tick_probes_while_an_event_is_within_its_dates(gate, monkeypatch):
    client, probes, _ = gate
    today = datetime.now(timezone.utc).date().isoformat()
    monkeypatch.setattr(dr, "read_snapshot", lambda y: snapshot_with(today, today))
    for _ in range(3):
        client.get("/v3/site/update_curr_year")
    assert len(probes) == 3
