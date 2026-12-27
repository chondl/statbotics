"""Halves and places read from the location tables (src/data/locations.py):
`ca_half` on Team, TeamYear and Event; half rank; the two health checks.
Nothing before 2026 (choice 7). And the table builder's placing of a team
FIRST has no address for (scripts/make_location_tables.py, F11.1)."""

import copy
import importlib.util
from datetime import date
from pathlib import Path

import pytest

from src.data import locations
from src.data.epa.agg import set_ca_half_ranks
from src.data.utils import create_objs
from src.db.models import Event, Team, TeamYear
from src.types.enums import EventStatus, EventType


def _ty(team, year, district="ca", epa=0.0, **kw):
    return TeamYear(
        year=year,
        team=team,
        name=str(team),
        country="USA",
        state="CA",
        district=district,
        epa=epa,
        **kw,
    )


def _event(key, year, start="2026-03-01", end="2026-03-03", status="Upcoming"):
    return Event(
        key=key,
        year=year,
        name=key,
        time=0,
        country="USA",
        state="CA",
        district="ca" if key[4:6] == "ca" else None,
        start_date=start,
        end_date=end,
        type=EventType.DISTRICT,
        week=1,
        status=EventStatus(status),
    )


def _objs(year, team_years, events):
    objs = create_objs(year)
    for ty in team_years:
        objs[1][f"{ty.team}_{year}"] = ty
    for e in events:
        objs[2][e.key] = e
    return objs


def test_no_table_before_2012_and_no_team_before_2026():
    """2012 to 2025: event coordinates alone (a past season's Near you)."""
    assert locations.load_locations(2011) is None
    loc = locations.load_locations(2019)
    assert loc is not None and loc.teams == {}
    assert locations.event_place(loc, "2019casj") is not None
    assert all(e["ca_half"] is None for e in loc.events.values())


def test_reads_halves_and_places_from_the_2026_table():
    loc = locations.load_locations(2026)
    assert loc is not None and loc.year == 2026
    assert locations.team_half(loc, 254) == "norcal"
    assert locations.team_half(loc, 4414) == "socal"
    assert locations.team_half(loc, 118) is None
    assert locations.event_place(loc, "2026cancmp") == (37.6895, -122.4394, "norcal")
    place = locations.event_place(loc, "2026cmptx")
    assert place is not None and place[2] is None
    assert locations.event_place(loc, "2026nosuch") is None


def test_apply_sets_team_year_and_event_halves():
    objs = _objs(
        2026,
        [_ty(254, 2026), _ty(4414, 2026), _ty(118, 2026, district=None)],
        [_event("2026cancmp", 2026), _event("2026cascmp", 2026), _event("2026cmptx", 2026)],
    )
    teams = [Team(team=254, name="x"), Team(team=118, name="y")]
    locations.apply_locations(objs, 2026, teams)
    assert objs[1]["254_2026"].ca_half == "norcal"
    assert objs[1]["4414_2026"].ca_half == "socal"
    assert objs[1]["118_2026"].ca_half is None
    assert objs[2]["2026cancmp"].ca_half == "norcal"
    assert objs[2]["2026cascmp"].ca_half == "socal"
    assert objs[2]["2026cmptx"].ca_half is None
    assert teams[0].ca_half == "norcal" and teams[1].ca_half is None


def test_a_team_year_outside_the_california_district_has_no_half():
    # A California address but not in the district that season.
    objs = _objs(2026, [_ty(254, 2026, district=None)], [])
    locations.apply_locations(objs, 2026)
    assert objs[1]["254_2026"].ca_half is None


def test_before_2026_every_half_is_null():
    ty = _ty(254, 2025, district=None)
    ty.ca_half = "norcal"  # stale value from anywhere: cleared
    objs = _objs(2025, [ty], [_event("2025casj", 2025)])
    locations.apply_locations(objs, 2025)
    assert objs[1]["254_2025"].ca_half is None
    assert objs[2]["2025casj"].ca_half is None


def test_team_half_is_the_latest_table_listing_the_team():
    # 6248 is in FIRST's 2027 list but not its 2026 one.
    assert locations.latest_team_half(6248) == "norcal"
    assert locations.latest_team_half(254) == "norcal"
    assert locations.latest_team_half(118) is None


def test_post_process_gives_each_team_its_half_as_refresh_teams_does():
    """The teams a full cycle and the watcher publish (`post_process`) carry each team's half,
    the value `refresh_teams` sets (`latest_team_half`). Seen Sat 2026-12-26: without it the
    full cycle published every California team with `ca_half` null until the chained team
    refresh a minute later set it again, and the watcher, which runs no team refresh, sent the
    352 California teams' rows with `ca_half` null at its first cycle (the row store's teams
    records: 352 input digests differing, every one a team the 2026 table halves)."""
    from src.data.main import post_process

    teams = [Team(team=254, name="x"), Team(team=4414, name="y"), Team(team=118, name="z", ca_half="norcal")]
    years = {2026: {254: _ty(254, 2026), 4414: _ty(4414, 2026), 118: _ty(118, 2026, district=None)}}
    out = {t.team: t for t in post_process(teams, years)}
    assert out[254].ca_half == locations.latest_team_half(254) == "norcal"
    assert out[4414].ca_half == locations.latest_team_half(4414) == "socal"
    assert out[118].ca_half is None


def test_serialized_fields():
    ty = _ty(254, 2026, ca_half="norcal")
    ty.ca_half_epa_rank, ty.ca_half_epa_percentile, ty.ca_half_team_count = 1, 0.99, 141
    d = ty.to_dict()
    assert d["ca_half"] == "norcal"
    assert d["epa"]["ranks"]["ca_half"] == {
        "rank": 1,
        "percentile": 0.99,
        "team_count": 141,
    }
    d = _ty(118, 2026, district=None).to_dict()
    assert d["ca_half"] is None and "ca_half" not in d["epa"]["ranks"]
    team = Team(team=254, name="x", city="San Jose", postal_code="95120", ca_half="norcal")
    td = team.to_dict()
    assert (td["city"], td["postal_code"], td["ca_half"]) == ("San Jose", "95120", "norcal")
    assert _event("2026cancmp", 2026).to_dict()["ca_half"] is None


def test_half_rank_orders_by_epa_within_each_half():
    tys = [
        _ty(1, 2026, epa=10.0, ca_half="norcal"),
        _ty(2, 2026, epa=30.0, ca_half="norcal"),
        _ty(3, 2026, epa=20.0, ca_half="socal"),
        _ty(4, 2026, epa=50.0, ca_half=None, district=None),
        _ty(66539, 2026, epa=99.0, ca_half="norcal"),  # 1003B: not a season team
    ]
    set_ca_half_ranks(tys)
    got = {ty.team: (ty.ca_half_epa_rank, ty.ca_half_team_count) for ty in tys}
    assert got == {
        1: (2, 2),
        2: (1, 2),
        3: (1, 1),
        4: (None, None),
        66539: (None, None),
    }
    assert tys[1].ca_half_epa_percentile == 0.5
    assert tys[0].ca_half_epa_percentile == 0.0


def test_invariants_report_unplaced_california_team_and_listed_event():
    objs = _objs(
        2026,
        [_ty(254, 2026, ca_half="norcal"), _ty(6248, 2026, ca_half=None)],
        [
            _event("2026cancmp", 2026, "2026-04-09", "2026-04-11"),
            _event("2026zzzz", 2026, "2026-04-09", "2026-04-11"),
            _event("2026zzzold", 2026, "2026-01-09", "2026-01-11", "Completed"),
        ],
    )
    results = {
        r.name: r
        for r in locations.location_invariants(objs, 2026, today=date(2026, 4, 8))
    }
    assert results["ca_team_without_half"].count == 1
    assert results["ca_team_without_half"].examples == ["6248"]
    assert results["listed_event_without_coordinates"].examples == ["2026zzzz"]


def test_invariants_pass_quietly_and_skip_years_before_2026():
    objs = _objs(2026, [_ty(254, 2026, ca_half="norcal")], [])
    assert locations.location_invariants(objs, 2026, today=date(2026, 4, 8)) == []
    objs = _objs(2025, [_ty(254, 2025, ca_half=None)], [_event("2025zzzz", 2025)])
    assert locations.location_invariants(objs, 2025) == []


def test_the_pipeline_sets_halves_once_per_year_before_epa(monkeypatch):
    """process_year applies the table right after the TBA step, so the EPA
    step (agg.py's half rank) sees every half."""
    import src.data.main as data_main

    class NoTbaCache:
        def hydrate(self, year=None):
            pass

        def persist(self):
            pass

    def fake_tba(year, teams, objs, partial, cache):
        objs[1]["254_2026"] = _ty(254, 2026)
        objs[2]["2026cancmp"] = _event("2026cancmp", 2026)
        return [], objs

    calls, seen_by_epa = [], []
    real_apply = data_main.apply_locations

    def spy_apply(objs, year):
        calls.append(year)
        real_apply(objs, year)

    def spy_epa(objs, all_team_years):
        seen_by_epa.append((objs[1]["254_2026"].ca_half, objs[2]["2026cancmp"].ca_half))
        return objs

    monkeypatch.setattr(data_main, "DISABLE_GCS", True)
    monkeypatch.setattr(data_main, "tba_cache", NoTbaCache())
    monkeypatch.setattr(data_main, "process_year_tba", fake_tba)
    monkeypatch.setattr(data_main, "process_year_avg", lambda year_obj, m: year_obj)
    monkeypatch.setattr(data_main, "process_year_wins", lambda objs: objs)
    monkeypatch.setattr(data_main, "process_year_epa", spy_epa)
    monkeypatch.setattr(data_main, "apply_locations", spy_apply)

    data_main.process_year(2026, False, False, True, [], create_objs(2026), {})

    assert calls == [2026]
    assert seen_by_epa == [("norcal", "norcal")]


# ------------------------------------------------- the table builder (F11.1)

_spec = importlib.util.spec_from_file_location(
    "make_location_tables",
    Path(__file__).resolve().parents[1] / "scripts" / "make_location_tables.py",
)
assert _spec is not None and _spec.loader is not None
mlt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mlt)

YEAR = 2027


@pytest.fixture(scope="module")
def zcta():
    return mlt.load_zcta()


def _search(docs):
    hits = [{"_source": d} for d in docs]
    return {"hits": {"total": {"value": len(hits)}, "hits": hits}}


def _builder_inputs():
    """Synthesised answers in the shapes the builder checks: FIRST lists 254
    with its address; TBA's California district lists 254 and 12476 (whom
    FIRST does not list) and an event in Clovis FIRST does not list."""
    first_teams = _search(
        [
            {
                "team_number_yearly": 254,
                "team_postalcode": "95120",
                "team_stateprov": "CA",
                "profile_year": YEAR,
                "team_type": "FRC",
                "location": [{"lat": 37.21, "lon": -121.85}],
            }
        ]
    )
    first_events = _search(
        [
            {
                "event_code": "CASJ",
                "event_season": YEAR,
                "event_type": "FRC",
                "event_subtype": "District",
                "event_city": "San Jose",
                "event_stateprov": "CA",
                "event_country": "USA",
                "event_postalcode": "95112",
                "location": [{"lat": 37.33, "lon": -121.89}],
            }
        ]
    )
    tba_event = {f: None for f in mlt.TBA_FIELDS}
    tba_events = [
        dict(tba_event, key="2027casj", event_code="casj", event_type=1, district="ca",
             city="San Jose", state_prov="CA", country="USA"),
        dict(tba_event, key="2027caclo", event_code="caclo", event_type=99, district="ca",
             city="Clovis", state_prov="CA", country="USA"),
    ]
    tba_teams = [
        {"key": "frc254", "team_number": 254, "city": "San Jose",
         "state_prov": "California", "country": "USA"},
        {"key": "frc12476", "team_number": 12476, "city": "Clovis",
         "state_prov": "California", "country": "USA"},
    ]
    clovis = mlt.city_queries(YEAR, "Clovis", "USA")["teams"]
    city_answers = {
        clovis: _search(
            [
                {"team_city": "Clovis", "team_stateprov": "CA", "team_country": "USA",
                 "location": [{"lat": 36.82, "lon": -119.70}]},
                {"team_city": "Clovis", "team_stateprov": "NM", "team_country": "USA",
                 "location": [{"lat": 34.40, "lon": -103.20}]},
                {"team_city": "Clovis", "team_stateprov": "CA", "team_country": "USA",
                 "location": [{"lat": 36.81, "lon": -119.71}]},
            ]
        )
    }
    return first_teams, first_events, tba_events, city_answers, tba_teams


def test_a_team_first_has_no_address_for_is_placed_by_tba_s_city_as_an_event_s_city_is(zcta):
    first_teams, first_events, tba_events, cities, tba_teams = _builder_inputs()
    table = mlt.build_table(YEAR, first_teams, first_events, tba_events, cities, zcta, tba_teams)
    assert table["teams"]["254"] == "norcal"  # FIRST's address
    assert table["teams"]["12476"] == "norcal"  # TBA's city: Clovis, Fresno County
    assert table["teams"]["12476"] == table["events"]["2027caclo"]["ca_half"]


def test_a_team_neither_places_fails_the_builder_naming_it(zcta):
    first_teams, first_events, tba_events, cities, tba_teams = _builder_inputs()
    lost = copy.deepcopy(tba_teams)
    lost[1]["city"] = "Nowhere"
    lost.append({"key": "frc7335", "team_number": 7335, "city": None,
                 "state_prov": "California", "country": "USA"})
    with pytest.raises(mlt.Unplaced) as caught:
        mlt.build_table(YEAR, first_teams, first_events, tba_events, cities, zcta, lost)
    assert "12476" in str(caught.value) and "7335" in str(caught.value)
    assert "254" not in str(caught.value).split(":")[-1].split(",")
