"""The location script (scripts/make_location_tables.py) over its recorded
FIRST and TBA answers (src/data/locations/evidence/{year}/, fetched
2026-12-11 07:50 UTC, Thu 12-10 23:50 PT; for 2012 to 2025, Wed 12-16): halves and
coordinates, checked against both 2026
California championship rosters; stable output; a loud failure, writing
nothing, on a reshaped answer."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
TABLES = BACKEND / "src" / "data" / "locations"
TBA = BACKEND / "tests" / "data" / "tba"

_spec = importlib.util.spec_from_file_location(
    "make_location_tables", BACKEND / "scripts" / "make_location_tables.py"
)
assert _spec is not None and _spec.loader is not None
mlt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mlt)


# Synthesised: TBA's California district list, one team FIRST has an address
# for. Fetch tests pass it so nothing reaches TBA.
TBA_TEAMS = [
    {"key": "frc254", "team_number": 254, "city": "San Jose",
     "state_prov": "California", "country": "USA"}
]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Tests reach neither FIRST nor TBA: every fetch goes through _get_json."""

    def refuse(url, headers):
        raise AssertionError(f"test reached the network: {url}")

    monkeypatch.setattr(mlt, "_get_json", refuse)


@pytest.fixture(scope="module")
def zcta():
    return mlt.load_zcta()


@pytest.fixture(scope="module")
def evidence_2026():
    return mlt.read_evidence(TABLES, 2026)


@pytest.fixture(scope="module")
def table_2026(evidence_2026, zcta):
    return mlt.table_from_evidence(2026, evidence_2026, zcta)


COMMITTED = sorted(int(p.stem) for p in TABLES.glob("*.json"))


def test_every_season_from_2012_has_a_committed_table():
    """Event coordinates from 2012 (the first season FIRST's event search
    places), for every season with matches: 2021 had none."""
    assert COMMITTED[0] == mlt.FIRST_PLACES_YEAR == 2012
    assert COMMITTED == [y for y in range(2012, COMMITTED[-1] + 1) if y != 2021]


@pytest.mark.parametrize("year", COMMITTED)
def test_committed_table_is_the_evidence_remade_byte_for_byte(year, zcta):
    table = mlt.table_from_evidence(year, mlt.read_evidence(TABLES, year), zcta)
    assert mlt.dump_table(table) == (TABLES / f"{year}.json").read_text("utf-8")


def test_both_2026_championship_rosters_sit_on_their_own_side(table_2026):
    north = json.loads((TBA / "event__2026cancmp__teams__keys.json").read_text())
    south = json.loads((TBA / "event__2026cascmp__teams__keys.json").read_text())
    assert len(north) + len(south) == 122
    teams = table_2026["teams"]
    assert [k for k in north if teams.get(k[3:]) != "norcal"] == []
    assert [k for k in south if teams.get(k[3:]) != "socal"] == []


def test_teams_tba_could_not_place_are_placed_from_first(table_2026):
    # 11024 North Hollywood and 9772 Winnetka had no postal code at TBA; 2035
    # Carmel's code (93923 at FIRST) is a PO-box area.
    teams = table_2026["teams"]
    assert (teams["11024"], teams["9772"], teams["2035"]) == ("socal", "socal", "norcal")
    assert len(teams) == 341


def test_2026_california_district_events_split_nine_and_nine(table_2026):
    halves = {k: e["ca_half"] for k, e in table_2026["events"].items() if e["ca_half"]}
    assert sorted(halves.values()).count("norcal") == 9
    assert sorted(halves.values()).count("socal") == 9
    assert halves["2026cancmp"] == "norcal"
    assert halves["2026cascmp"] == "socal"
    assert halves["2026caven"] == "socal"  # "Ventura" needs no alias
    assert all(k.startswith("2026ca") for k in halves)


def test_offseason_events_in_california_have_no_half(table_2026, evidence_2026):
    tba = {e["key"]: e for e in evidence_2026["tba-events.json"]["answer"]}
    offseason_ca = [
        k
        for k, e in tba.items()
        if e["event_type"] == 99 and e["state_prov"] == "CA"
    ]
    assert offseason_ca
    assert all(table_2026["events"][k]["ca_half"] is None for k in offseason_ca)


def test_official_event_coordinates_come_from_first(table_2026):
    assert table_2026["events"]["2026cancmp"] == {
        "lat": 37.6895,
        "lng": -122.4394,
        "ca_half": "norcal",
    }


def test_a_division_takes_its_championship_place(table_2026):
    events = table_2026["events"]
    for division in ("2026arc", "2026cur", "2026dal", "2026joh"):
        assert events[division] == events["2026cmptx"]
    assert events["2026micmp1"] == events["2026micmp"]


def test_offseason_event_placed_by_its_tba_city(table_2026):
    # 2026aroz, Mountain Home AR: not in FIRST's event search.
    place = table_2026["events"]["2026aroz"]
    assert place["lat"] is not None and 36.0 < place["lat"] < 36.6
    assert -92.7 < place["lng"] < -92.1


@pytest.mark.parametrize("year", [2026, 2027])
def test_first_unknown_location_is_no_place(year, zcta):
    """FIRST's event search answers lat 0, lon 0 for events it has not placed
    (2027isde1 Tel Aviv, 2027bcvi Langley, 2027cttc Taipei, ... in the
    evidence of 12-11). That is "unknown", never a point in the Gulf of
    Guinea: the table holds no such coordinates, and those events are placed
    by their city or left null."""
    table = mlt.table_from_evidence(year, mlt.read_evidence(TABLES, year), zcta)
    zero = [k for k, e in table["events"].items() if (e["lat"], e["lng"]) == (0.0, 0.0)]
    assert zero == []
    assert mlt.first_point({"location": [{"lat": 0.0, "lon": 0.0}]}) is None


def test_fetch_asks_for_the_city_of_an_event_first_cannot_place(evidence_2026):
    asked = []

    def search(index, query, size, fields):
        asked.append(query)
        if query == evidence_2026["teams-search.json"]["query"]:
            return evidence_2026["teams-search.json"]["answer"]
        if query == evidence_2026["events-search.json"]["query"]:
            return evidence_2026["events-search.json"]["answer"]
        return {"hits": {"total": {"value": 0}, "hits": []}}

    mlt.fetch_evidence(
        2026,
        search=search,
        tba=lambda y: evidence_2026["tba-events.json"]["answer"],
        tba_teams=lambda y: TBA_TEAMS,
    )
    # 2026isde1 (Natanya at TBA) is in FIRST's event search, at 0, 0.
    assert any("Natanya" in q for q in asked[2:])


def test_place_half_uses_coordinates_when_a_zcta_spans_the_line():
    zcta = {
        "93000": ((35.0, -119.0), ["06029", "06019"]),  # Kern + Fresno: spans
        "93001": ((36.7, -119.8), ["06019"]),  # Fresno: north
        "93002": ((35.3, -119.0), ["06029"]),  # Kern: south
    }
    assert mlt.place_half(zcta, "93001", None) == "norcal"
    assert mlt.place_half(zcta, "93002-1234", None) == "socal"
    assert mlt.place_half(zcta, "93000", (35.31, -119.01)) == "socal"
    assert mlt.place_half(zcta, "93000", (36.69, -119.79)) == "norcal"
    assert mlt.place_half(zcta, "99999", None) is None


def test_dump_is_sorted_and_four_decimal(table_2026):
    text = mlt.dump_table(table_2026)
    assert json.loads(text) == table_2026
    keys = list(json.loads(text)["events"])
    assert keys == sorted(keys)
    for e in table_2026["events"].values():
        if e["lat"] is not None:
            assert round(e["lat"], 4) == e["lat"]


# ---- reshaped answers (synthesised, not observed): the script fails loudly


def _reshaped(evidence, mutate):
    out = copy.deepcopy(evidence)
    mutate(out)
    return out


def _total_as_int(ev):
    hits = ev["teams-search.json"]["answer"]["hits"]
    hits["total"] = hits["total"]["value"]


def _renamed_postal(ev):
    for h in ev["teams-search.json"]["answer"]["hits"]["hits"]:
        h["_source"]["postal_code"] = h["_source"].pop("team_postalcode")


def _truncated(ev):
    ev["events-search.json"]["answer"]["hits"]["hits"].pop()


def _location_as_string(ev):
    h = ev["events-search.json"]["answer"]["hits"]["hits"][0]
    h["_source"]["location"] = "37.6,-122.4"


def _no_teams(ev):
    ev["teams-search.json"]["answer"]["hits"] = {"total": {"value": 0}, "hits": []}


def _tba_missing_field(ev):
    del ev["tba-events.json"]["answer"][0]["parent_event_key"]


@pytest.mark.parametrize(
    "mutate",
    [
        _total_as_int,
        _renamed_postal,
        _truncated,
        _location_as_string,
        _no_teams,
        _tba_missing_field,
    ],
)
def test_reshaped_answer_raises(evidence_2026, zcta, mutate):
    with pytest.raises(mlt.ShapeError):
        mlt.table_from_evidence(2026, _reshaped(evidence_2026, mutate), zcta)


def test_reshaped_answer_writes_nothing(tmp_path, evidence_2026):
    bad = _reshaped(evidence_2026, _renamed_postal)
    edir = tmp_path / "evidence" / "2026"
    edir.mkdir(parents=True)
    for name, doc in bad.items():
        (edir / name).write_text(json.dumps(doc), "utf-8")
    with pytest.raises(mlt.ShapeError):
        mlt.main(["2026", "--from-evidence", "--tables-dir", str(tmp_path)])
    assert not (tmp_path / "2026.json").exists()


def test_fetch_asks_first_for_the_city_of_every_event_it_lists_or_not(evidence_2026):
    """Every event's own city is looked up, so FIRST's point for an event can
    be checked against it (MAX_SOURCE_KM)."""
    asked = []

    def search(index, query, size, fields):
        asked.append((index, query))
        if query == evidence_2026["teams-search.json"]["query"]:
            return evidence_2026["teams-search.json"]["answer"]
        if query == evidence_2026["events-search.json"]["query"]:
            return evidence_2026["events-search.json"]["answer"]
        return evidence_2026["cities-search.json"]["answers"].get(
            query, {"hits": {"total": {"value": 0}, "hits": []}}
        )

    ev = mlt.fetch_evidence(
        2026,
        search=search,
        tba=lambda y: evidence_2026["tba-events.json"]["answer"],
        tba_teams=lambda y: TBA_TEAMS,
    )
    city_queries = [q for _, q in asked[2:]]
    assert "team_city:\"Mountain Home\"" in " ".join(city_queries)
    # 2026cancmp (Daly City) is in FIRST's event search, with a point.
    assert any("Daly City" in q for q in city_queries)
    assert set(ev) == {
        "teams-search.json",
        "events-search.json",
        "tba-events.json",
        "cities-search.json",
        "tba-teams.json",
    }


def test_fetch_asks_first_for_the_city_of_a_team_it_has_no_address_for(evidence_2026):
    asked = []

    def search(index, query, size, fields):
        asked.append((index, query))
        if query == evidence_2026["teams-search.json"]["query"]:
            return evidence_2026["teams-search.json"]["answer"]
        if query == evidence_2026["events-search.json"]["query"]:
            return evidence_2026["events-search.json"]["answer"]
        return {"hits": {"total": {"value": 0}, "hits": []}}

    unlisted = {"key": "frc12476", "team_number": 12476, "city": "Clovis",
                "state_prov": "California", "country": "USA"}
    ev = mlt.fetch_evidence(
        2026,
        search=search,
        tba=lambda y: evidence_2026["tba-events.json"]["answer"],
        tba_teams=lambda y: TBA_TEAMS + [unlisted],
    )
    clovis = mlt.city_queries(2026, "Clovis", "USA")
    assert ("teams", clovis["teams"]) in asked
    assert ("events", clovis["events"]) in asked  # no FIRST team there: events next
    assert ev["tba-teams.json"]["answer"][-1] == unlisted


def test_no_2027_event_lacks_coordinates():
    table = json.loads((TABLES / "2027.json").read_text("utf-8"))
    assert [k for k, e in table["events"].items() if e["lat"] is None] == []


def test_a_correction_places_an_event_the_sources_cannot(evidence_2026, zcta):
    corrections = {"2026isde1": (32.3215, 34.8532)}
    table = mlt.build_table(
        2026,
        evidence_2026["teams-search.json"]["answer"],
        evidence_2026["events-search.json"]["answer"],
        evidence_2026["tba-events.json"]["answer"],
        evidence_2026["cities-search.json"]["answers"],
        zcta,
        evidence_2026["tba-teams.json"]["answer"],
        corrections=corrections,
    )
    assert (table["events"]["2026isde1"]["lat"], table["events"]["2026isde1"]["lng"]) == (
        32.3215,
        34.8532,
    )


def test_a_correction_never_replaces_a_place_the_sources_give(table_2026, evidence_2026, zcta):
    table = mlt.build_table(
        2026,
        evidence_2026["teams-search.json"]["answer"],
        evidence_2026["events-search.json"]["answer"],
        evidence_2026["tba-events.json"]["answer"],
        evidence_2026["cities-search.json"]["answers"],
        zcta,
        evidence_2026["tba-teams.json"]["answer"],
        corrections={"2026cancmp": (1.0, 1.0)},
    )
    assert table["events"]["2026cancmp"] == table_2026["events"]["2026cancmp"]


def test_a_correction_for_an_unknown_event_raises(evidence_2026, zcta):
    with pytest.raises(mlt.ShapeError, match="2026nosuch"):
        mlt.build_table(
            2026,
            evidence_2026["teams-search.json"]["answer"],
            evidence_2026["events-search.json"]["answer"],
            evidence_2026["tba-events.json"]["answer"],
            evidence_2026["cities-search.json"]["answers"],
            zcta,
            evidence_2026["tba-teams.json"]["answer"],
            corrections={"2026nosuch": (1.0, 1.0)},
        )


def test_corrections_file_names_each_place(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"2027": [{"key": "2027isde1", "lat": 32.0853, "lng": 34.7818,
                                       "place": "Tel Aviv-Yafo", "why": "x"}]}))
    assert mlt.load_corrections(2027, p) == {"2027isde1": (32.0853, 34.7818)}
    assert mlt.load_corrections(2026, p) == {}
    p.write_text(json.dumps({"2027": [{"key": "2027isde1", "lat": 32.0853}]}))
    with pytest.raises(mlt.ShapeError):
        mlt.load_corrections(2027, p)


def test_live_years_follow_curr_year(tmp_path):
    p = tmp_path / "constants.py"
    p.write_text("PROD = False\nCURR_YEAR = 2027\n")
    assert mlt.live_years(p) == [2026, 2027]
    p.write_text("CURR_YEAR = 2026\n")
    assert mlt.live_years(p) == [2026]


# ----------------------------------------- seasons before the first half


def _hits(docs):
    return {"hits": {"total": {"value": len(docs)}, "hits": [{"_source": d} for d in docs]}}


def _first_event(code, city, lat, lon, year=2015):
    return {"event_code": code, "event_season": year, "event_type": "FRC",
            "event_subtype": "Regional", "event_city": city, "event_stateprov": "CA",
            "event_country": "USA", "event_postalcode": "95113",
            "location": [{"lat": lat, "lon": lon}]}


def _tba_event(key, city, parent=None, event_type=0):
    return {"key": key, "event_code": key[4:], "first_event_code": key[4:],
            "event_type": event_type, "district": None, "city": city, "state_prov": "CA",
            "country": "USA", "postal_code": None, "parent_event_key": parent}


# Synthesised: a season of 2015 with a regional FIRST places, an offseason
# event in a city FIRST's teams place, and one in a city nothing places.
EVENTS_2015 = _hits([_first_event("CASJ", "San Jose", 37.3297, -121.8890)])
TBA_2015 = [
    _tba_event("2015casj", "San Jose"),
    _tba_event("2015cc", "Pleasanton", event_type=99),
    _tba_event("2015nope", "Nowhere Town", event_type=99),
]
PLEASANTON = _hits([
    {"team_city": "Pleasanton", "team_stateprov": "CA", "team_country": "USA",
     "location": [{"lat": 37.66, "lon": -121.87}]},
])


def _search_2015(asked):
    def search(index, query, size, fields):
        asked.append((index, query))
        if query == "event_season:2015 AND event_type:FRC":
            return EVENTS_2015
        if "Pleasanton" in query and index == "teams":
            return PLEASANTON
        return _hits([])

    return search


def test_a_season_before_2026_is_fetched_for_its_events_alone():
    """No California half before 2026: neither FIRST's California team
    search nor TBA's California district list is asked, and the evidence
    holds the events' answers alone."""
    asked = []

    def no_teams(year):
        raise AssertionError("asked TBA for a California district before 2026")

    ev = mlt.fetch_evidence(2015, search=_search_2015(asked), tba=lambda y: TBA_2015,
                            tba_teams=no_teams)
    assert not any("team_stateprov:CA" in q for _, q in asked)
    assert set(ev) == {"events-search.json", "tba-events.json", "cities-search.json"}
    # Every event's city is looked up, FIRST's listed events included.
    assert any("San Jose" in q for _, q in asked)
    assert any("Nowhere Town" in q for _, q in asked)


def test_a_season_before_2026_has_coordinates_and_no_team(zcta, tmp_path):
    none = tmp_path / "corrections.json"
    none.write_text("{}")
    ev = mlt.fetch_evidence(2015, search=_search_2015([]), tba=lambda y: TBA_2015)
    mlt.write_all(tmp_path, 2015, mlt.table_from_evidence(2015, ev, zcta, none), ev)
    table = mlt.table_from_evidence(2015, mlt.read_evidence(tmp_path, 2015), zcta, none)
    assert table["teams"] == {}
    assert table["events"] == {
        "2015casj": {"lat": 37.3297, "lng": -121.889, "ca_half": None},
        "2015cc": {"lat": 37.66, "lng": -121.87, "ca_half": None},
        "2015nope": {"lat": None, "lng": None, "ca_half": None},
    }


def test_no_table_before_2012(tmp_path):
    with pytest.raises(SystemExit):
        mlt.main(["2011", "--from-evidence", "--tables-dir", str(tmp_path)])


# Generous boxes (lat, lng) around the countries with the most events: an
# event placed outside its country's box is placed wrongly.
COUNTRY_BOXES = {
    "USA": ((18.0, 72.0), (-170.0, -64.0)),
    "United States": ((18.0, 72.0), (-170.0, -64.0)),
    "Canada": ((41.0, 84.0), (-141.0, -52.0)),
    "Israel": ((29.0, 34.0), (34.0, 36.0)),
    "Australia": ((-44.0, -10.0), (112.0, 154.0)),
    "Brazil": ((-34.0, 6.0), (-74.0, -34.0)),
    "China": ((18.0, 54.0), (73.0, 135.0)),
    "Türkiye": ((35.0, 43.0), (25.0, 45.0)),
    "Turkey": ((35.0, 43.0), (25.0, 45.0)),
    "Mexico": ((14.0, 33.0), (-118.0, -86.0)),
}


@pytest.mark.parametrize("year", COMMITTED)
def test_every_committed_point_is_a_real_place_in_its_country(year):
    """Every coordinate is a valid latitude and longitude, never 0, 0 (FIRST's
    answer for a place it does not know), and an event in one of the
    countries with the most events lies inside that country's box."""
    table = json.loads((TABLES / f"{year}.json").read_text("utf-8"))
    country = {e["key"]: e["country"] for e in mlt.read_evidence(TABLES, year)["tba-events.json"]["answer"]}
    wrong = []
    for key, e in table["events"].items():
        if e["lat"] is None:
            assert e["lng"] is None, key
            continue
        lat, lng = e["lat"], e["lng"]
        assert -90 <= lat <= 90 and -180 <= lng <= 180, key
        assert (lat, lng) != (0, 0), key
        box = COUNTRY_BOXES.get(country[key])
        if box and not (box[0][0] <= lat <= box[0][1] and box[1][0] <= lng <= box[1][1]):
            wrong.append((key, country[key], lat, lng))
    assert wrong == []


REGION_BOXES = json.loads((BACKEND / "tests" / "data" / "region_boxes.json").read_text("utf-8"))
# About 55 km: an event on a state line, and the outlines' rounding.
BOX_MARGIN = 0.5
# Events whose state or province at TBA is wrong, so its box is not theirs.
WRONG_STATE_AT_TBA = {
    "2019tuank": "TBA gives province 34 (Istanbul) for the Ankara event",
}


@pytest.mark.parametrize("year", COMMITTED)
def test_every_committed_point_lies_in_its_own_state_or_province(year):
    """An event placed in another state (2014cacc at California, Maryland;
    2024ohcol at Columbus, Georgia) or, for Türkiye's four provinces with
    events and Israel, outside them, fails: each point lies inside the box of
    the state or province TBA names for the event (a division's, its
    parent's), with a margin. A subdivision without a box is not checked."""
    table = json.loads((TABLES / f"{year}.json").read_text("utf-8"))
    tba = {e["key"]: e for e in mlt.read_evidence(TABLES, year)["tba-events.json"]["answer"]}
    wrong = []
    for key, e in table["events"].items():
        if e["lat"] is None or key in WRONG_STATE_AT_TBA:
            continue
        t = tba.get(tba[key].get("parent_event_key") or "") or tba[key]
        country = mlt.first_country(t.get("country"))
        code = mlt.subdivision(t.get("country"), t.get("state_prov"))
        box = REGION_BOXES.get(f"{country}:{code}") or REGION_BOXES.get(country or "")
        if box is None:
            continue
        south, north, west, east = box
        if not (south - BOX_MARGIN <= e["lat"] <= north + BOX_MARGIN
                and west - BOX_MARGIN <= e["lng"] <= east + BOX_MARGIN):
            wrong.append((key, t.get("city"), country, code, e["lat"], e["lng"]))
    assert wrong == []


# ------------------------------------------------- a city search's agreement


def _team(city, state, country, lat, lon):
    return {"team_city": city, "team_stateprov": state, "team_country": country,
            "location": [{"lat": lat, "lon": lon}]}


def _answers(year, city, country, teams):
    return {mlt.city_queries(year, city, country)["teams"]: _hits(teams)}


ROSEVILLE = [_team("Roseville", "CA", "USA", 38.75, -121.29),
             _team("Roseville", "MI", "USA", 42.50, -82.94)]


def test_a_city_search_takes_no_city_of_another_state():
    """2022mnros (Roseville, MN) was placed between Roseville CA and MI."""
    answers = _answers(2022, "Roseville", "USA", ROSEVILLE)
    assert mlt.place_city(answers, "Roseville", "MN", "USA", 2022) is None
    assert mlt.place_city(answers, "Roseville", "MI", "USA", 2022) == (42.50, -82.94)
    # A state spelled out agrees with its abbreviation.
    assert mlt.place_city(answers, "Roseville", "Michigan", "USA", 2022) == (42.50, -82.94)


def test_a_city_search_agrees_with_the_event_s_country_and_province():
    """2017onsc: Hamilton, "ON", which TBA files under the USA: Hamilton, Ohio
    is not it."""
    answers = _answers(2017, "Hamilton", "USA", [_team("Hamilton", "OH", "USA", 39.41, -84.5)])
    assert mlt.place_city(answers, "Hamilton", "ON", "USA", 2017) is None


def test_a_state_or_country_name_is_not_a_city():
    """2014cacc: "California", CA was placed at California, Maryland."""
    answers = _answers(2014, "California", "USA", [_team("California", "MD", "USA", 38.3, -76.52)])
    assert mlt.place_city(answers, "California", "CA", "USA", 2014) is None
    # California, Maryland is a town: an event there is placed by it.
    assert mlt.place_city(answers, "California", "MD", "USA", 2014) == (38.3, -76.52)
    assert mlt.is_region_name("Florida", "FL", "USA")
    assert mlt.is_region_name("Canada", "ON", "Canada")
    # New York City is a city, not only its state's name.
    assert not mlt.is_region_name("New York", "NY", "USA")


def test_turkey_is_searched_as_firsts_turkiye():
    assert 'team_country:"Türkiye"' in mlt.city_queries(2019, "Istanbul", "Turkey")["teams"]


def _table(first_point, corrections=None, replaces=None, notes=None):
    """A 2015 regional in San Jose whose FIRST point is ``first_point``;
    FIRST's teams registered in San Jose place the city."""
    events = _hits([_first_event("CASJ", "San Jose", *first_point)])
    tba = [_tba_event("2015casj", "San Jose")]
    city = _answers(2015, "San Jose", "USA", [_team("San Jose", "CA", "USA", 37.34, -121.89)])
    return mlt.build_table(2015, None, events, tba, city, {}, None, corrections or {},
                           replaces=replaces or set(), notes=notes)


def test_a_source_point_far_from_the_event_s_city_is_refused_and_named():
    """FIRST placed Torreón's events in Chiapas, about 1,500 km off."""
    notes = []
    table = _table((15.709, -92.708), notes=notes)
    assert (table["events"]["2015casj"]["lat"], table["events"]["2015casj"]["lng"]) == (37.34, -121.89)
    assert len(notes) == 1 and "2015casj" in notes[0] and "refused" in notes[0]


def test_a_source_point_near_the_event_s_city_is_kept():
    notes = []
    table = _table((37.3297, -121.889), notes=notes)
    assert table["events"]["2015casj"]["lat"] == 37.3297 and notes == []


def test_a_correction_that_says_so_replaces_a_source_point():
    table = _table((37.3297, -121.889), {"2015casj": (37.0, -121.0)}, {"2015casj"})
    assert (table["events"]["2015casj"]["lat"], table["events"]["2015casj"]["lng"]) == (37.0, -121.0)


def test_a_correction_replaces_a_source_point_only_by_the_word_source(tmp_path):
    p = tmp_path / "c.json"
    entry = {"key": "2015casj", "lat": 37.0, "lng": -121.0, "place": "x", "why": "y"}
    p.write_text(json.dumps({"2015": [dict(entry, replaces="source")]}))
    assert mlt.load_replacing(2015, p) == {"2015casj"}
    p.write_text(json.dumps({"2015": [dict(entry, replaces="yes")]}))
    with pytest.raises(mlt.ShapeError):
        mlt.load_replacing(2015, p)
