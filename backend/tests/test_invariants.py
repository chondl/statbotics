"""Health checks (item 17, contract 3.7): the registry, the log line, the
manifest size check, and invariants supplied by other units' modules."""

import sys
import types

import pytest

from src.data import invariants
from src.data.invariants import InvariantResult
from src.db.models import Year
from src.google import site_store
from src.google.publish import Manifest

OBJS = (Year(year=2027), {}, {}, {}, {}, {})


def test_manifest_too_large():
    site_store.last_index_entries = None
    assert invariants.manifest_too_large(OBJS, 2027) == []
    site_store.publish_index(Manifest(blobs={f"event/2027e{i}": "v2/x" for i in range(1000)}))
    assert invariants.manifest_too_large(OBJS, 2027)[0].count == 0
    # Per-team entries live in parts and do not count.
    big = {f"event/2027e{i}": "v2/x" for i in range(1001)}
    big.update({f"team/{i}": "v2/t" for i in range(5000)})
    site_store.publish_index(Manifest(blobs=big))
    [result] = invariants.manifest_too_large(OBJS, 2027)
    assert result == InvariantResult("manifest_too_large", 1001, ["entries=1001", "limit=1000"])


def test_run_logs_failures_and_records_them(capsys):
    def ok(objs, year):
        return [InvariantResult("fine", 0, [])]

    def bad(objs, year):
        return [InvariantResult("played_team_without_record", 7, [f"2027cafr:{i}" for i in range(9)])]

    def broken(objs, year):
        raise KeyError("x")

    out = invariants.run_invariants(OBJS, 2027, [ok, bad, broken])
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("HEALTH FAIL")]
    assert lines == [
        "HEALTH FAIL invariant played_team_without_record year=2027 count=7 "
        "examples=2027cafr:0,2027cafr:1,2027cafr:2,2027cafr:3,2027cafr:4",
        "HEALTH FAIL invariant broken_error year=2027 count=1 examples=KeyError",
    ]
    assert out["played_team_without_record"] == {
        "year": 2027, "count": 7, "examples": [f"2027cafr:{i}" for i in range(5)],
    }
    assert invariants.last_results == out

    assert invariants.run_invariants(OBJS, 2027, [ok]) == {}
    assert invariants.last_results == {}


@pytest.fixture
def other_units(monkeypatch):
    def event_check(objs, year):
        return [InvariantResult("live_event_past_end_not_completed", 1, ["2027cafr"])]

    def location_invariants(objs, year):
        return [InvariantResult("listed_event_without_coordinates", 2, ["2027a", "2027b"])]

    ev = types.ModuleType("src.data.invariants_event")
    ev.INVARIANTS = [event_check]
    loc = types.ModuleType("src.data.locations")
    loc.location_invariants = location_invariants
    monkeypatch.setitem(sys.modules, "src.data.invariants_event", ev)
    monkeypatch.setitem(sys.modules, "src.data.locations", loc)


def test_other_units_invariants_are_found(other_units, capsys):
    site_store.last_index_entries = None
    out = invariants.run_invariants(OBJS, 2027)
    assert set(out) == {"live_event_past_end_not_completed", "listed_event_without_coordinates"}


def test_the_real_modules_supply_every_contract_check():
    """The registry finds the event-data and location modules' checks as
    merged (contract 3.7), and they share this module's result type."""
    from src.data import invariants_event, locations

    names = [fn.__name__ for fn in invariants.all_invariants()]
    assert names == [
        "manifest_too_large",
        "live_event_past_end_not_completed",
        "played_team_without_record",
        "playoff_team_without_alliance",
        "epa_pre_elim_mismatch",
        "location_invariants",
    ]
    assert invariants_event.InvariantResult is InvariantResult
    assert locations.InvariantResult is InvariantResult
