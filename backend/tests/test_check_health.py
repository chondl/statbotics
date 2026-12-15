"""``scripts/check_health.py``: every health check over the live seasons'
snapshots, read-only (``make health-check-live`` runs it against production
before the seeing ship). Here against ``fake_gcs.py`` holding snapshots made
with ``snapshot.serialize``."""

import importlib.util
from pathlib import Path

import pytest

import src.google.storage as storage
from src.data.utils import create_objs
from src.db.models import Event, Team, TeamYear
from src.google import snapshot
from src.types.enums import EventStatus, EventType
from tests.fake_gcs import FakeBucket

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("check_health", BACKEND / "scripts" / "check_health.py")
check_health = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_health)


def event(key: str, year: int, **kw) -> Event:
    fields = dict(
        key=key, year=year, name=key, country="USA", state="CA", district=None,
        start_date=f"{year}-03-05", end_date=f"{year}-03-07", type=EventType.REGIONAL,
        week=1, status=EventStatus.COMPLETED, timezone="America/Los_Angeles",
    )
    fields.update(kw)
    return Event(**fields)


def season(year: int, *events: Event) -> bytes:
    objs = create_objs(year)
    objs[1][f"254_{year}"] = TeamYear(year=year, team=254, district="fim")
    objs[2].update({e.key: e for e in events})
    return snapshot.serialize(objs, [Team(team=254)])


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def test_every_failing_check_is_printed_and_the_exit_is_1(bucket, capsys):
    bucket.put(snapshot.snapshot_key(2027), season(2027, event("2027casf", 2027, timezone="Bad/Zone")))
    bucket.put(
        snapshot.snapshot_key(2026),
        season(2026, event("2026casj", 2026, start_date="2026-02-30")),
    )
    before = dict(bucket.objects)
    assert check_health.main(["--years", "2027,2026"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert "HEALTH FAIL invariant invalid_time_zone year=2027 count=1 examples=2027casf" in out
    assert "HEALTH FAIL invariant event_without_valid_dates year=2026 count=1 examples=2026casj" in out
    assert out[-1] == "health: 2 failing"
    assert bucket.objects == before  # read-only


def test_all_holding_prints_health_ok(bucket, capsys):
    bucket.put(snapshot.snapshot_key(2027), season(2027, event("2027casf", 2027)))
    assert check_health.main(["--years", "2027"]) == 0
    assert capsys.readouterr().out.splitlines() == ["health: ok"]


def test_an_absent_snapshot_is_a_failing_line(bucket, capsys):
    assert check_health.main(["--years", "2027"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out == [f"HEALTH FAIL snapshot year=2027 absent: {snapshot.snapshot_key(2027)}", "health: 1 failing"]


def test_the_default_seasons_are_the_live_ones(monkeypatch, trailing_open):
    from src import constants

    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    assert check_health.live_seasons() == [2027, 2026]
