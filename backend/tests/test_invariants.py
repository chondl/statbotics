"""Health checks (item 17, contract 3.7): the registry, the log line, the
manifest size check, the checks of F2.4, F6.3 and F6.4, and recording a
failing check in the failure record (F4.2)."""

import sys
import types

import pytest

from src import failures
from src.data import invariants
from src.data import invariants_event as inv
from src.data.invariants import InvariantResult
from src.data.utils import create_objs
from src.db.models import Event, TeamYear, Year
from src.google import site_store
from src.google.publish import Manifest
from src.types.enums import EventStatus, EventType

OBJS = (Year(year=2027), {}, {}, {}, {}, {})


def event(key: str, **kw) -> Event:
    fields = dict(
        key=key, year=2027, name=key, country="USA", state="CA", district=None,
        start_date="2027-03-05", end_date="2027-03-07", type=EventType.REGIONAL,
        week=1, status=EventStatus.UPCOMING, timezone="America/Los_Angeles",
    )
    fields.update(kw)
    return Event(**fields)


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


def test_check_logs_the_failing_checks_and_records_nothing(capsys, failures_seen):
    def ok(objs, year):
        return [InvariantResult("fine", 0, [])]

    def bad(objs, year):
        return [InvariantResult("played_team_without_record", 7, [f"2027cafr:{i}" for i in range(9)])]

    out = invariants.check(OBJS, 2027, [ok, bad])
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("HEALTH FAIL")]
    assert lines == [
        "HEALTH FAIL invariant played_team_without_record year=2027 count=7 "
        "examples=2027cafr:0,2027cafr:1,2027cafr:2,2027cafr:3,2027cafr:4",
    ]
    assert out == {
        "played_team_without_record": {
            "year": 2027, "count": 7, "examples": [f"2027cafr:{i}" for i in range(5)],
        }
    }
    assert invariants.check(OBJS, 2027, [ok]) == {}
    assert failures_seen == []
    assert not hasattr(invariants, "last_results")


def test_a_check_that_cannot_judge_fails_its_run(failures_seen):
    def broken(objs, year):
        raise KeyError("x")

    with pytest.raises(KeyError):
        with failures.run("cycle-current", long=True):
            invariants.run_invariants(OBJS, 2027, [broken])
    assert ("cycle-current", "fail", "run-failed", None) in failures_seen


def test_a_failing_health_check_records_health_check_failed_with_the_season(failures_seen, capsys):
    def bad(objs, year):
        return [InvariantResult("unknown_district", 1, ["xyz"])]

    with failures.run("cycle-trailing", long=True):
        assert invariants.run_invariants(OBJS, 2026, [bad])
    assert ("cycle-trailing", "fail", "health-check-failed", "2026") in failures_seen
    # All holding records nothing.
    failures_seen.clear()
    with failures.run("cycle-current", long=True):
        assert invariants.run_invariants(OBJS, 2027, [lambda o, y: []]) == {}
    assert [s for s in failures_seen if s[1] == "fail"] == []
    # A direct call outside any run (a test driving a cycle) logs only.
    failures_seen.clear()
    assert invariants.run_invariants(OBJS, 2027, [bad])
    assert failures_seen == []
    assert "HEALTH FAIL invariant unknown_district year=2027" in capsys.readouterr().out


KNOWN_2010HI = ("1548_2010hi", "2477_2010hi", "2896_2010hi", "2932_2010hi", "3008_2010hi", "3306_2010hi")


def playoff_check(keys):
    def check(objs, year):
        keys_sorted = sorted(keys)
        return [InvariantResult("playoff_team_without_alliance", len(keys_sorted), keys_sorted[:5], (), tuple(keys_sorted))]
    return check


def test_the_list_holds_the_accepted_failures_of_past_seasons_and_no_other():
    alliance, record = "playoff_team_without_alliance", "played_team_without_record"
    assert invariants.KNOWN == {
        (record, 2002): (frozenset({"118_2002cmp", "180_2002cmp", "64_2002cmp", "66_2002cmp"}), ("2002cmp",)),
        (alliance, 2003): (frozenset({"269_2003cur", "33_2003gal"}), ("2003cur", "2003gal")),
        (record, 2004): (frozenset({"1388_2004cmp", "340_2004cmp", "435_2004cmp", "868_2004cmp"}), ("2004cmp",)),
        (alliance, 2004): (frozenset({"852_2004gal"}), ("2004gal",)),
        (alliance, 2005): (frozenset({"203_2005gal"}), ("2005gal",)),
        (alliance, 2010): (frozenset(KNOWN_2010HI), ("2010hi",)),
        (alliance, 2022): (frozenset(f"{n}_2022waspo" for n in range(9985, 9991)), ("2022waspo",)),
    }


def test_a_known_failure_of_a_past_season_is_recorded_as_known_not_raised(failures_seen, capsys):
    with failures.run("job-tba-sweep", long=True):
        assert invariants.run_invariants(OBJS, 2010, [playoff_check(KNOWN_2010HI)]) == {}
    assert ("job-tba-sweep", "note", "health-check-noted", "2010hi") in failures_seen
    assert [s for s in failures_seen if s[1] == "fail"] == []
    out = capsys.readouterr().out
    assert "HEALTH KNOWN invariant playoff_team_without_alliance year=2010 events=2010hi" in out
    assert "HEALTH FAIL" not in out


@pytest.mark.parametrize(
    "keys",
    [
        KNOWN_2010HI + ("254_2010hi",),  # a key added
        KNOWN_2010HI[:-1],  # a key gone
        KNOWN_2010HI[:-1] + ("9999_2010hi",),  # a key different
    ],
)
def test_a_known_failure_whose_data_differs_from_the_list_is_raised_again(failures_seen, capsys, keys):
    with failures.run("job-tba-sweep", long=True):
        assert invariants.run_invariants(OBJS, 2010, [playoff_check(keys)])
    assert ("job-tba-sweep", "fail", "health-check-failed", "2010") in failures_seen
    # The line says which keys are new and which listed ones are gone.
    [line] = [x for x in capsys.readouterr().out.splitlines() if x.startswith("HEALTH FAIL")]
    new = sorted(set(keys) - set(KNOWN_2010HI))
    gone = sorted(set(KNOWN_2010HI) - set(keys))
    assert line.endswith(f" not_listed={','.join(new)} listed_gone={','.join(gone)}")


def test_a_case_not_on_the_list_fails_as_before(failures_seen, monkeypatch):
    # Another season, another check with the same keys, and a live season.
    other_check = lambda o, y: [InvariantResult("played_team_without_record", 6, list(KNOWN_2010HI[:5]), (), KNOWN_2010HI)]
    for year, check in ((2011, playoff_check(KNOWN_2010HI)), (2010, other_check)):
        assert invariants.check(OBJS, year, [check])
    monkeypatch.setattr("src.data.trailing.is_live_year", lambda year, now=None: True)
    assert invariants.check(OBJS, 2010, [playoff_check(KNOWN_2010HI)])


def test_an_unknown_district_an_event_without_valid_dates_and_an_invalid_time_zone_each_fail():
    objs = create_objs(2027)
    good = event("2027casf", district="ca")
    objs[2].update({
        good.key: good,
        "2027xx1": event("2027xx1", district="zzz"),
        "2027bad": event("2027bad", start_date="2027-03-xx"),
        "2027rev": event("2027rev", start_date="2027-03-08", end_date="2027-03-07"),
        "2027none": event("2027none", end_date=None),
        "2027tz": event("2027tz", timezone="Mars/Olympus_Mons"),
        "2027utc": event("2027utc", timezone=None),  # no zone: the UTC date, as designed
    })
    objs[1].update({
        "254": TeamYear(year=2027, team=254, district="ca"),
        "9999": TeamYear(year=2027, team=9999, district="yyy"),
        "1": TeamYear(year=2027, team=1, district=None),
    })
    assert inv.unknown_district(objs, 2027) == [
        InvariantResult("unknown_district", 2, ["yyy", "zzz"], (), ("yyy", "zzz"))
    ]
    bad_dates = ["2027bad", "2027none", "2027rev"]
    assert inv.event_without_valid_dates(objs, 2027) == [
        InvariantResult("event_without_valid_dates", 3, bad_dates, (), tuple(bad_dates))
    ]
    assert inv.invalid_time_zone(objs, 2027) == [
        InvariantResult("invalid_time_zone", 1, ["2027tz"], (), ("2027tz",))
    ]

    clean = create_objs(2027)
    clean[2].update({good.key: good, "2027utc": event("2027utc", timezone=None)})
    clean[1].update({"254": TeamYear(year=2027, team=254, district="fim")})
    for check in (inv.unknown_district, inv.event_without_valid_dates, inv.invalid_time_zone):
        assert [r.count for r in check(clean, 2027)] == [0]


@pytest.fixture
def other_units(monkeypatch):
    def event_check(objs, year):
        return [InvariantResult("live_event_past_end_not_completed", 1, ["2027cafr"])]

    def location_invariants(objs, year):
        return [InvariantResult("listed_event_without_coordinates", 2, ["2027a", "2027b"])]

    ev = types.ModuleType("src.data.invariants_event")
    ev.INVARIANTS = [event_check]
    ev.SHAPE_INVARIANTS = []
    loc = types.ModuleType("src.data.locations")
    loc.location_invariants = location_invariants
    monkeypatch.setitem(sys.modules, "src.data.invariants_event", ev)
    monkeypatch.setitem(sys.modules, "src.data.locations", loc)


def test_other_units_invariants_are_found(other_units, capsys):
    site_store.last_index_entries = None
    out = invariants.check(OBJS, 2027)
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
        "match_order",
        "unknown_district",
        "event_without_valid_dates",
        "invalid_time_zone",
        "location_invariants",
    ]
    assert invariants_event.InvariantResult is InvariantResult
    assert locations.InvariantResult is InvariantResult
