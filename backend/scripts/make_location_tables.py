"""Make a season's location table: California team and event halves (NorCal /
SoCal) and every event's coordinates.

    python backend/scripts/make_location_tables.py 2027            # fetch, write
    python backend/scripts/make_location_tables.py --live          # live seasons
    python backend/scripts/make_location_tables.py 2026 --from-evidence

Run at season preparation, and weekly by .github/workflows/location-tables.yml
for the live seasons. A season from 2012 (FIRST_PLACES_YEAR) to 2025 has no
California half: its table holds every event's coordinates and no team, and
it was made once and is not remade (a settled season's events do not change).
Development side only: the running mirror never fetches FIRST; it reads the
tables this script writes (backend/src/data/locations/{year}.json, read by
src/data/locations.py).

Sources (no FIRST key; The Blue Alliance needs TBA_AUTH_KEY in the environment):

- FIRST's team search (es02.firstinspires.org/teams/_search): every FRC team
  registered in California for the season, with its postal code and location.
- FIRST's event search (es02.firstinspires.org/events/_search): every official
  FRC event of the season, with its location and postal code. Matched to the
  mirror's events (The Blue Alliance's keys) by FIRST event code.
- The Blue Alliance's /events/{year}: the mirror's events. An event FIRST does
  not list (offseason events) is placed at the city TBA gives, looked up in
  FIRST's team search (teams registered in that city) and, failing that, in
  FIRST's event search (any program's events in that city). A championship or
  district championship division takes its parent event's place.
- The Blue Alliance's /district/{year}ca/teams: the California district's
  teams. A team FIRST has no address for is placed by the city TBA gives for
  it, by the rule that places an event's city: the half of FIRST's teams
  registered in that city. A team neither places raises Unplaced, naming it,
  and nothing is written.
- The Census Bureau's 2020 ZCTA-to-county table, California rows, checked in
  at backend/scripts/data/ca_zcta_2020.csv (see make_ca_zcta_table.py).
- Corrections, checked in at backend/scripts/data/location_corrections.json:
  a point for an event neither FIRST nor a city search places (FIRST answers
  lat 0, lon 0 for the venue and for every team and event in its city), kept
  by hand. A correction is used only while the sources give no point, unless
  it says "replaces": "source" (a source point known wrong).

A city search counts only FIRST's teams and events that agree with the event's
city, country and, where it names one, state or province (place_city), and
FIRST's point for an event farther than MAX_SOURCE_KM from its city's point is
refused and named in the output (build_table).

FIRST's California rule (2025 California District Details, Rev. Wed
2025-02-05): teams are sorted by the county in which they are located and
registered. San Luis Obispo, Kern, San Bernardino and every county south of
them are Southern; the other counties are Northern. A postal code is placed by
its ZCTA's counties; where a ZCTA spans the line, or the code is not a ZCTA
(a PO box), the nearest single-side ZCTA to the team's or event's coordinates
decides.

Every answer read is kept beside the table under evidence/{year}/, so the table
can be checked and remade (--from-evidence). FIRST's search is an undocumented
interface: an answer whose shape is not the one this script knows raises
ShapeError and nothing is written.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

BACKEND = Path(__file__).resolve().parents[1]
TABLES_DIR = BACKEND / "src" / "data" / "locations"
ZCTA_PATH = BACKEND / "scripts" / "data" / "ca_zcta_2020.csv"
CONSTANTS_PATH = BACKEND / "src" / "constants.py"
CORRECTIONS_PATH = BACKEND / "scripts" / "data" / "location_corrections.json"

FIRST_SEARCH = "https://es02.firstinspires.org/{index}/_search"
TBA_API = "https://www.thebluealliance.com/api/v3/"

SOURCE = "es02.firstinspires.org teams/_search, events/_search; Census ZCTA 2020"

# The first season California was a FIRST district. A season before it has
# no half: its table holds event coordinates alone (no team), and neither
# FIRST's California team search nor TBA's California district list is read.
FIRST_HALF_YEAR = 2026
# The first season FIRST's event search places (it lists 149 FRC events of
# 2012). Seasons from 2012 to the season before FIRST_HALF_YEAR were made once
# (Wed 2026-12-16) and are never remade: a settled season's events do not
# change. The weekly workflow remakes the live seasons' tables alone (--live).
FIRST_PLACES_YEAR = 2012

# Southern California counties (FIPS): San Luis Obispo, Kern, San Bernardino
# and every county south of their northern borders.
SOCAL_COUNTIES = {
    "06079",  # San Luis Obispo
    "06029",  # Kern
    "06071",  # San Bernardino
    "06083",  # Santa Barbara
    "06111",  # Ventura
    "06037",  # Los Angeles
    "06059",  # Orange
    "06065",  # Riverside
    "06073",  # San Diego
    "06025",  # Imperial
}

TEAM_FIELDS = [
    "team_number_yearly",
    "team_postalcode",
    "team_stateprov",
    "profile_year",
    "team_type",
    "location",
]
EVENT_FIELDS = [
    "event_code",
    "event_season",
    "event_type",
    "event_subtype",
    "event_city",
    "event_stateprov",
    "event_country",
    "event_postalcode",
    "location",
]
CITY_TEAM_FIELDS = ["team_city", "team_stateprov", "team_country", "location"]
CITY_EVENT_FIELDS = ["event_city", "event_stateprov", "event_country", "location"]
TBA_FIELDS = [
    "key",
    "event_code",
    "first_event_code",
    "event_type",
    "district",
    "city",
    "state_prov",
    "country",
    "postal_code",
    "parent_event_key",
]

TBA_TEAM_FIELDS = ["key", "team_number", "city", "state_prov", "country"]

# FIRST's point for an event this far or farther from the event's own city (as
# FIRST's teams and events registered in that city place it) is refused. See
# backend/CLAUDE.md, "Teams and location", for the measured spread it rests on.
MAX_SOURCE_KM = 100.0

SEARCH_SIZE = 5000
CITY_SEARCH_SIZE = 200


class ShapeError(Exception):
    """An answer is not shaped as this script knows. Nothing is written."""


class Unplaced(Exception):
    """A California team neither FIRST's address nor TBA's city places.
    Nothing is written."""


# ---------------------------------------------------------------- shapes


def _check_type(where: str, value: Any, types: Tuple[type, ...]) -> None:
    if not isinstance(value, types) or isinstance(value, bool):
        raise ShapeError(f"{where}: expected {types}, got {type(value).__name__}")


def _check_location(where: str, loc: Any) -> None:
    if loc is None:
        return
    _check_type(where, loc, (list,))
    for point in loc:
        _check_type(where, point, (dict,))
        for k in ("lat", "lon"):
            if k not in point:
                raise ShapeError(f"{where}: location point without {k}")
            _check_type(f"{where}.{k}", point[k], (int, float))


def search_sources(
    answer: Any, fields: List[str], where: str, complete: bool = True
) -> List[Dict[str, Any]]:
    """The _source documents of a FIRST search answer, after checking its shape:
    the hit list is complete (total equals the hits returned; city lookups,
    which need only a sample, pass complete=False) and every document carries
    every requested field (a field may be null)."""
    try:
        hits = answer["hits"]
        total = hits["total"]["value"]
        docs = hits["hits"]
    except (KeyError, TypeError) as e:
        raise ShapeError(f"{where}: no hits.total.value / hits.hits ({e})")
    _check_type(f"{where}.total", total, (int,))
    _check_type(f"{where}.hits", docs, (list,))
    if complete and total != len(docs):
        raise ShapeError(f"{where}: {total} hits, {len(docs)} returned")
    out: List[Dict[str, Any]] = []
    for i, doc in enumerate(docs):
        src = doc.get("_source") if isinstance(doc, dict) else None
        if not isinstance(src, dict):
            raise ShapeError(f"{where}[{i}]: no _source")
        missing = [f for f in fields if f not in src and f != "location"]
        if missing:
            raise ShapeError(f"{where}[{i}]: missing {missing}")
        _check_location(f"{where}[{i}].location", src.get("location"))
        out.append(src)
    return out


def check_teams(answer: Any, year: int) -> List[Dict[str, Any]]:
    docs = search_sources(answer, TEAM_FIELDS, "teams")
    if not docs:
        raise ShapeError("teams: no California FRC team listed")
    for i, d in enumerate(docs):
        _check_type(f"teams[{i}].team_number_yearly", d["team_number_yearly"], (int,))
        if d["team_postalcode"] is not None:
            _check_type(f"teams[{i}].team_postalcode", d["team_postalcode"], (str,))
        if d["profile_year"] != year or d["team_type"] != "FRC":
            raise ShapeError(f"teams[{i}]: not an FRC team of {year}")
    return docs


def check_events(answer: Any, year: int) -> List[Dict[str, Any]]:
    docs = search_sources(answer, EVENT_FIELDS, "events")
    if not docs:
        raise ShapeError("events: no FRC event listed")
    for i, d in enumerate(docs):
        _check_type(f"events[{i}].event_code", d["event_code"], (str,))
        if d["event_season"] != year or d["event_type"] != "FRC":
            raise ShapeError(f"events[{i}]: not an FRC event of {year}")
    return docs


def check_tba_events(answer: Any) -> List[Dict[str, Any]]:
    _check_type("tba", answer, (list,))
    if not answer:
        raise ShapeError("tba: no event")
    for i, e in enumerate(answer):
        _check_type(f"tba[{i}]", e, (dict,))
        missing = [f for f in TBA_FIELDS if f not in e]
        if missing:
            raise ShapeError(f"tba[{i}]: missing {missing}")
        _check_type(f"tba[{i}].key", e["key"], (str,))
        _check_type(f"tba[{i}].event_type", e["event_type"], (int,))
    return answer


def check_tba_teams(answer: Any) -> List[Dict[str, Any]]:
    _check_type("tba teams", answer, (list,))
    if not answer:
        raise ShapeError("tba teams: no team")
    for i, t in enumerate(answer):
        _check_type(f"tba teams[{i}]", t, (dict,))
        missing = [f for f in TBA_TEAM_FIELDS if f not in t]
        if missing:
            raise ShapeError(f"tba teams[{i}]: missing {missing}")
        _check_type(f"tba teams[{i}].team_number", t["team_number"], (int,))
    return answer


def trim_tba_team(t: Dict[str, Any]) -> Dict[str, Any]:
    return {k: t.get(k) for k in TBA_TEAM_FIELDS}


def trim_tba_event(e: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: e.get(k) for k in TBA_FIELDS}
    district = e.get("district")
    out["district"] = district.get("abbreviation") if isinstance(district, dict) else district
    return out


# --------------------------------------------------------------- placing


Zcta = Dict[str, Tuple[Optional[Tuple[float, float]], List[str]]]


def load_zcta(path: Path = ZCTA_PATH) -> Zcta:
    out: Zcta = {}
    with open(path, encoding="utf-8") as f:
        rows = csv.DictReader(line for line in f if not line.startswith("#"))
        for row in rows:
            point = (
                (float(row["lat"]), float(row["lng"]))
                if row["lat"] and row["lng"]
                else None
            )
            out[row["zcta"]] = (point, row["counties"].split(";"))
    return out


def county_half(fips: str) -> str:
    return "socal" if fips in SOCAL_COUNTIES else "norcal"


def _zcta_half(zcta: Zcta, code: str) -> Optional[str]:
    entry = zcta.get(code)
    if entry is None:
        return None
    halves = {county_half(c) for c in entry[1]}
    return halves.pop() if len(halves) == 1 else None


def km_between(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """Great-circle distance in kilometres."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _distance(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(lat))


def place_half(
    zcta: Zcta, postal: Optional[str], point: Optional[Tuple[float, float]]
) -> Optional[str]:
    """NorCal or SoCal for a California address: by the postal code's county
    when its ZCTA lies on one side; else by the nearest single-side ZCTA to
    the coordinates; None when neither is known."""
    code = re.match(r"\d{5}", (postal or "").strip())
    if code is not None:
        half = _zcta_half(zcta, code.group(0))
        if half is not None:
            return half
    if point is None:
        return None
    best: Optional[Tuple[float, str]] = None
    for z, (zpoint, _) in zcta.items():
        if zpoint is None:
            continue
        half = _zcta_half(zcta, z)
        if half is None:
            continue
        d = _distance(point, zpoint)
        if best is None or d < best[0]:
            best = (d, half)
    return None if best is None else best[1]


def first_point(src: Dict[str, Any]) -> Optional[Tuple[float, float]]:
    """A FIRST document's point, or None. FIRST answers lat 0, lon 0 for
    a place it does not know (2027isde1, 2027bcvi, 2027cttc, ...): None."""
    loc = src.get("location") or []
    if not loc:
        return None
    point = (float(loc[0]["lat"]), float(loc[0]["lon"]))
    return None if point == (0.0, 0.0) else point


def _median(values: List[float]) -> float:
    s = sorted(values)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


# TBA country names that FIRST's search spells differently (TBA's country is
# typed by event organizers: "Usa", "US", "YSA" and "Turkey" are in its records).
FIRST_COUNTRY = {
    "United States": "USA",
    "Usa": "USA",
    "usa": "USA",
    "US": "USA",
    "YSA": "USA",
    "Taiwan": "Chinese Taipei",
    "Turkey": "Türkiye",
    "AU": "Australia",
    "Austrialia": "Australia",
    "CN": "China",
}

# A city search must agree with the event's state or province where the event
# names one, in the countries whose subdivisions TBA and FIRST both spell
# by one scheme (codes, or names this table turns into codes). In the other
# countries (Israel, China, Chinese Taipei, ...) TBA's state field is free
# text FIRST does not share ("M" against "HaMerkaz", "OTH"), so the city must
# agree with the country alone; a same-named city in another region of those
# countries has not been seen.
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
    "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota",
    "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico",
    "GU": "Guam", "VI": "Virgin Islands",
}
CA_PROVINCES = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories",
    "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec",
    "SK": "Saskatchewan", "YT": "Yukon",
}
AU_STATES = {
    "ACT": "Australian Capital Territory", "NSW": "New South Wales", "NT": "Northern Territory",
    "QLD": "Queensland", "SA": "South Australia", "TAS": "Tasmania", "VIC": "Victoria",
    "WA": "Western Australia",
}
BR_STATES = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}
# FIRST spells Mexico's states by ISO 3166-2 codes (CHH, GUA, ...); TBA by
# other abbreviations too.
MX_STATES = {
    "AGU": "Aguascalientes", "BCN": "Baja California", "BCS": "Baja California Sur",
    "CAM": "Campeche", "CHP": "Chiapas", "CHH": "Chihuahua", "CMX": "Ciudad de México",
    "COA": "Coahuila", "COL": "Colima", "DUR": "Durango", "GUA": "Guanajuato",
    "GRO": "Guerrero", "HID": "Hidalgo", "JAL": "Jalisco", "MEX": "Estado de México",
    "MIC": "Michoacán", "MOR": "Morelos", "NAY": "Nayarit", "NLE": "Nuevo León",
    "OAX": "Oaxaca", "PUE": "Puebla", "QUE": "Querétaro", "ROO": "Quintana Roo",
    "SLP": "San Luis Potosí", "SIN": "Sinaloa", "SON": "Sonora", "TAB": "Tabasco",
    "TAM": "Tamaulipas", "TLA": "Tlaxcala", "VER": "Veracruz", "YUC": "Yucatán",
    "ZAC": "Zacatecas",
}
MX_ALIASES = {
    "CH": "CHH", "CHIH": "CHH", "GTO": "GUA", "NL": "NLE", "EDOMEX": "MEX", "EM": "MEX",
    "CDMX": "CMX", "DF": "CMX", "QRO": "QUE", "COAH": "COA", "BC": "BCN", "SLP": "SLP",
    "YUC": "YUC", "Q ROO": "ROO", "QROO": "ROO",
}
# FIRST spells Türkiye's provinces by licence plate number ("34" Istanbul).
TR_PLATES = {
    "istanbul": "34", "ist": "34", "ankara": "06", "ank": "06", "izmir": "35",
    "mersin": "33", "bursa": "16", "kocaeli": "41", "antalya": "07", "trabzon": "61",
    "trb": "61", "konya": "42", "kayseri": "38", "eskisehir": "26", "gaziantep": "27",
    "adana": "01", "sakarya": "54", "tekirdag": "59", "denizli": "20", "samsun": "55",
    "manisa": "45",
}
SUBDIVISIONS = {
    "USA": US_STATES,
    "Canada": CA_PROVINCES,
    "Australia": AU_STATES,
    "Brazil": BR_STATES,
    "Mexico": MX_STATES,
}
# A state field that names no state.
NO_STATE = {"", "XX", "OTH", "N/A", "NA", "NONE", "-"}


def _fold(text: str) -> str:
    """Lower case, Turkish dotted and dotless i as plain i, accents kept."""
    return text.strip().replace("İ", "i").replace("ı", "i").lower()


def _code_of(state: str, names: Dict[str, str]) -> str:
    folded = _fold(state)
    for code, name in names.items():
        if folded in (code.lower(), _fold(name)):
            return code
    return state.strip().upper()


def subdivision(country: Optional[str], state: Optional[str]) -> Optional[str]:
    """The state or province a city search must agree with, as one code: None
    when the event names none or its country spells subdivisions by no scheme
    shared with FIRST (see above). A state this script does not know stays
    its own text, so it agrees with nothing it does not spell the same."""
    country = first_country(country)
    if state is None or state.strip().upper() in NO_STATE:
        return None
    if country == "Türkiye":
        folded = _fold(state)
        return TR_PLATES.get(folded, folded)
    if country not in SUBDIVISIONS:
        return None
    code = _code_of(state, SUBDIVISIONS[country])
    if country == "Mexico":
        # TBA's "MEX" is the country, not the State of Mexico: Monterrey
        # (Nuevo León) and Mexico City carry it, Toluca too.
        return None if code == "MEX" else MX_ALIASES.get(code, code)
    return code


# US cities that share their state's name.
CITY_STATES = {("new york", "NY")}


def is_region_name(city: Optional[str], state: Optional[str], country: Optional[str]) -> bool:
    """TBA's city is only its US state's name or its country's name
    ("California", CA; "Florida", FL): no city to search for."""
    folded = _fold(clean_city(city))
    code = subdivision(country, state)
    if (folded, code) in CITY_STATES:
        return False
    names = {_fold(n) for n in (country or "", first_country(country) or "")}
    # Only US states: elsewhere a city often shares its province's name
    # (Istanbul, Chihuahua, São Paulo, Québec).
    if first_country(country) == "USA" and code in US_STATES:
        names |= {_fold(code), _fold(US_STATES[code])}
    return folded in names - {""}


def clean_city(city: Optional[str]) -> str:
    """TBA's city as typed by event organizers: trimmed of spaces and stray
    punctuation ("Elk Grove,", " Brooklyn")."""
    return (city or "").strip().strip(",.;").strip()


def first_country(country: Optional[str]) -> Optional[str]:
    return FIRST_COUNTRY.get(country or "", country) or None


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def city_queries(year: int, city: str, country: Optional[str]) -> Dict[str, str]:
    """The two FIRST search queries that place a city, by index."""
    city = clean_city(city)
    country = first_country(country)
    country_part = f" AND team_country:{_quote(country)}" if country else ""
    event_country = f" AND event_country:{_quote(country)}" if country else ""
    return {
        "teams": f"profile_year:{year} AND team_city:{_quote(city)}{country_part}",
        "events": f"event_season:{year} AND event_city:{_quote(city)}{event_country}",
    }


def place_city(
    answers: Dict[str, Any],
    city: str,
    state: Optional[str],
    country: Optional[str],
    year: int,
) -> Optional[Tuple[float, float]]:
    """Median location of the FIRST teams (then events) registered in a city.
    A document counts only when it agrees with the event: the same city name,
    the same country (the query asks it) and, where the event names a state
    or province in a country with a shared scheme (``subdivision``), the same
    one. None when no document agrees, and for a "city" that is only a
    state's or country's name (``is_region_name``): never another state's
    city of the same name."""
    if not clean_city(city) or is_region_name(city, state, country):
        return None
    want = subdivision(country, state)
    queries = city_queries(year, city, country)
    city = clean_city(city)
    for index, fields, prefix in (
        ("teams", CITY_TEAM_FIELDS, "team"),
        ("events", CITY_EVENT_FIELDS, "event"),
    ):
        answer = answers.get(queries[index])
        if answer is None:
            continue
        docs = search_sources(
            answer, fields, f"city {queries[index]}", complete=False
        )
        docs = [
            d
            for d in docs
            if first_point(d) is not None
            and str(d.get(f"{prefix}_city") or "").lower() == city.lower()
        ]
        if want is not None:
            docs = [
                d
                for d in docs
                if subdivision(d.get(f"{prefix}_country"), d.get(f"{prefix}_stateprov")) == want
            ]
        if docs:
            points = [first_point(d) for d in docs]
            return (
                _median([p[0] for p in points if p is not None]),
                _median([p[1] for p in points if p is not None]),
            )
    return None


def _team_state(t: Dict[str, Any]) -> Optional[str]:
    """TBA spells a state out ("California"); FIRST's search abbreviates it."""
    state = t.get("state_prov")
    return "CA" if state in ("California", "CA") else state


def place_team_city(
    answers: Dict[str, Any], t: Dict[str, Any], year: int, zcta: Zcta
) -> Optional[str]:
    """The half of the FIRST teams (then events) registered in the city TBA
    gives for a team, as an event's city is placed; None when unknown."""
    if not clean_city(t.get("city")):
        return None
    point = place_city(answers, t["city"], _team_state(t), t.get("country"), year)
    return place_half(zcta, None, point)


def first_addressed(teams_answer: Any, year: int) -> Dict[int, bool]:
    """FIRST's California teams, each with whether FIRST gives an address
    (a postal code or a point)."""
    return {
        d["team_number_yearly"]: bool(d["team_postalcode"]) or first_point(d) is not None
        for d in check_teams(teams_answer, year)
    }


def _first_match(
    e: Dict[str, Any], first_codes: Dict[str, Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    for code in (e.get("first_event_code"), e.get("event_code")):
        if code and code.lower() in first_codes:
            return first_codes[code.lower()]
    return None


def build_table(
    year: int,
    teams_answer: Any,
    events_answer: Any,
    tba_events: Any,
    city_answers: Dict[str, Any],
    zcta: Zcta,
    tba_teams: Optional[List[Dict[str, Any]]] = None,
    corrections: Optional[Dict[str, Tuple[float, float]]] = None,
    replaces: Optional[Set[str]] = None,
    notes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """The season's table. ``teams_answer`` is FIRST's California team
    search; None for a season before FIRST_HALF_YEAR, whose table lists no
    team. ``tba_teams`` is TBA's California district team list; it is None
    for a season before FIRST_HALF_YEAR and for an evidence set recorded
    before the builder read it (see read_evidence). ``corrections`` places
    events neither FIRST nor a city search places (load_corrections); a
    correction replaces a point the sources give only when its key is in
    ``replaces`` (the entry says ``"replaces": "source"``), and one naming an
    event TBA does not list raises ShapeError.

    FIRST's point for an event farther than MAX_SOURCE_KM from the event's own
    city, as the city search places it, is refused: the city's point is used
    and a line naming the event is added to ``notes`` (main prints them)."""
    teams = [] if teams_answer is None else check_teams(teams_answer, year)
    first_events = check_events(events_answer, year)
    events = [trim_tba_event(e) for e in check_tba_events(tba_events)]
    first_codes = {d["event_code"].lower(): d for d in first_events}

    halves: Dict[int, Optional[str]] = {}
    for d in teams:
        halves[d["team_number_yearly"]] = place_half(
            zcta, d["team_postalcode"], first_point(d)
        )
    # A team FIRST has no address for is placed by the city TBA gives for it,
    # by the rule that places an event's city (F11.1).
    for t in check_tba_teams(tba_teams) if tba_teams is not None else []:
        if halves.get(t["team_number"]) is None:
            halves[t["team_number"]] = place_team_city(city_answers, t, year, zcta)
    unplaced = sorted(n for n, half in halves.items() if half is None)
    if unplaced:
        raise Unplaced(
            f"{year} California teams placed neither by FIRST's address nor by "
            f"TBA's city: {','.join(str(n) for n in unplaced)}"
        )
    team_halves: Dict[str, str] = {
        str(n): half for n, half in sorted(halves.items()) if half is not None
    }

    by_key = {e["key"]: e for e in events}
    places: Dict[str, Dict[str, Any]] = {}

    def own_place(e: Dict[str, Any]) -> Dict[str, Any]:
        doc = _first_match(e, first_codes)
        point: Optional[Tuple[float, float]] = None
        half: Optional[str] = None
        if doc is not None:
            point = first_point(doc)
            postal = doc.get("event_postalcode")
        else:
            postal = e.get("postal_code")
        city = place_city(city_answers, e.get("city"), e.get("state_prov"), e.get("country"), year)
        if point is not None and city is not None and km_between(point, city) > MAX_SOURCE_KM:
            if notes is not None:
                notes.append(
                    f"{year} {e['key']}: FIRST's point {point[0]:.4f},{point[1]:.4f} refused, "
                    f"{km_between(point, city):.0f} km from {clean_city(e.get('city'))} "
                    f"({city[0]:.4f},{city[1]:.4f}); the city's point is used"
                )
            point = city
        if point is None:
            point = city
        if e.get("district") == "ca":
            half = place_half(zcta, postal, point)
        return {"point": point, "ca_half": half}

    for e in events:
        parent = by_key.get(e.get("parent_event_key") or "")
        place = own_place(parent if parent is not None else e)
        if parent is not None and e.get("district") != "ca":
            place["ca_half"] = None
        if parent is not None and e.get("district") == "ca" and place["ca_half"] is None:
            place["ca_half"] = own_place(e)["ca_half"]
        places[e["key"]] = place

    unknown = sorted(k for k in corrections or {} if k not in places)
    if unknown:
        raise ShapeError(f"corrections name events TBA does not list: {','.join(unknown)}")
    for key, point in (corrections or {}).items():
        if places[key]["point"] is None or key in (replaces or set()):
            places[key]["point"] = point

    out_events: Dict[str, Dict[str, Any]] = {}
    for key in sorted(places):
        point = places[key]["point"]
        out_events[key] = {
            "lat": None if point is None else round(point[0], 4),
            "lng": None if point is None else round(point[1], 4),
            "ca_half": places[key]["ca_half"],
        }

    return {
        "year": year,
        "source": SOURCE,
        "teams": team_halves,
        "events": out_events,
    }


def dump_table(table: Dict[str, Any]) -> str:
    return json.dumps(table, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- fetching


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_json(url: str, headers: Dict[str, str]) -> Any:
    # Standard library only, so the weekly workflow installs nothing.
    request = urllib.request.Request(
        url, headers={"User-Agent": "statbotics-location-tables", **headers}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def first_search(index: str, query: str, size: int, fields: List[str]) -> Any:
    params = urllib.parse.urlencode(
        {"q": query, "size": size, "_source_includes": ",".join(fields)}
    )
    return _get_json(f"{FIRST_SEARCH.format(index=index)}?{params}", {})


def _tba_get(path: str) -> Any:
    if "TBA_AUTH_KEY" not in os.environ or not os.environ["TBA_AUTH_KEY"]:
        raise SystemExit("TBA_AUTH_KEY is not set in the environment")
    return _get_json(f"{TBA_API}{path}", {"X-TBA-Auth-Key": os.environ["TBA_AUTH_KEY"]})


def tba_events(year: int) -> Any:
    return _tba_get(f"events/{year}")


def tba_ca_teams(year: int) -> Any:
    """TBA's California district teams of the season."""
    return _tba_get(f"district/{year}ca/teams")


Fetch = Callable[[str, str, int, List[str]], Any]


def fetch_evidence(
    year: int,
    search: Fetch = first_search,
    tba: Callable[[int], Any] = tba_events,
    tba_teams: Callable[[int], Any] = tba_ca_teams,
) -> Dict[str, Any]:
    """Fetch every answer the table needs, as the evidence files hold them.
    A season before FIRST_HALF_YEAR has no half: its events' answers alone."""
    halves = year >= FIRST_HALF_YEAR
    teams_q = f"profile_year:{year} AND team_type:FRC AND team_stateprov:CA"
    events_q = f"event_season:{year} AND event_type:FRC"
    teams = None
    if halves:
        teams = {
            "fetched_at": _now(),
            "query": teams_q,
            "answer": search("teams", teams_q, SEARCH_SIZE, TEAM_FIELDS),
        }
    events = {
        "fetched_at": _now(),
        "query": events_q,
        "answer": search("events", events_q, SEARCH_SIZE, EVENT_FIELDS),
    }
    tba_answer = [trim_tba_event(e) for e in check_tba_events(tba(year))]
    tba_doc = {
        "fetched_at": _now(),
        "request": f"/events/{year} (fields kept: {', '.join(TBA_FIELDS)})",
        "answer": tba_answer,
    }

    check_events(events["answer"], year)
    answers: Dict[str, Any] = {}
    # Every event's own city, FIRST's listed events included: the city's point
    # places an event FIRST does not, and checks FIRST's point (MAX_SOURCE_KM).
    for e in tba_answer:
        if not clean_city(e.get("city")) or is_region_name(
            e.get("city"), e.get("state_prov"), e.get("country")
        ):
            continue
        queries = city_queries(year, e["city"], e.get("country"))
        if queries["teams"] not in answers:
            answers[queries["teams"]] = search(
                "teams", queries["teams"], CITY_SEARCH_SIZE, CITY_TEAM_FIELDS
            )
        found = place_city(answers, e["city"], e.get("state_prov"), e.get("country"), year)
        if found is None and queries["events"] not in answers:
            answers[queries["events"]] = search(
                "events", queries["events"], CITY_SEARCH_SIZE, CITY_EVENT_FIELDS
            )

    cities = {"fetched_at": _now(), "answers": answers}
    if teams is None:
        return {
            "events-search.json": events,
            "tba-events.json": tba_doc,
            "cities-search.json": cities,
        }

    team_answer = [trim_tba_team(t) for t in check_tba_teams(tba_teams(year))]
    team_doc = {
        "fetched_at": _now(),
        "request": f"/district/{year}ca/teams (fields kept: {', '.join(TBA_TEAM_FIELDS)})",
        "answer": team_answer,
    }
    addressed = first_addressed(teams["answer"], year)
    for t in team_answer:
        if addressed.get(t["team_number"]) or not clean_city(t.get("city")):
            continue
        queries = city_queries(year, t["city"], t.get("country"))
        if queries["teams"] not in answers:
            answers[queries["teams"]] = search(
                "teams", queries["teams"], CITY_SEARCH_SIZE, CITY_TEAM_FIELDS
            )
        found = place_city(answers, t["city"], _team_state(t), t.get("country"), year)
        if found is None and queries["events"] not in answers:
            answers[queries["events"]] = search(
                "events", queries["events"], CITY_SEARCH_SIZE, CITY_EVENT_FIELDS
            )

    return {
        "teams-search.json": teams,
        "events-search.json": events,
        "tba-events.json": tba_doc,
        "cities-search.json": cities,
        TBA_TEAMS_FILE: team_doc,
    }


def _correction_entries(year: int, path: Path) -> List[Tuple[str, Dict[str, Any]]]:
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    _check_type("corrections", doc, (dict,))
    return [
        (f"corrections[{year}][{i}]", entry)
        for i, entry in enumerate(doc[str(year)] if str(year) in doc else [])
    ]


def load_replacing(year: int, path: Path = CORRECTIONS_PATH) -> Set[str]:
    """The season's corrections that replace a point the sources give: an
    entry saying ``"replaces": "source"`` (its ``why`` says what the source
    got wrong). Any other value of ``replaces`` raises ShapeError."""
    out: Set[str] = set()
    for where, entry in _correction_entries(year, path):
        if "replaces" not in entry:
            continue
        if entry["replaces"] != "source":
            raise ShapeError(f"{where}: replaces must be \"source\", not {entry['replaces']!r}")
        out.add(entry["key"])
    return out


def load_corrections(year: int, path: Path = CORRECTIONS_PATH) -> Dict[str, Tuple[float, float]]:
    """The season's corrected event places, by event key. Each entry of the
    file names the event, its point and the place it stands for (the venue,
    or the city when the venue's point is not known) and why."""
    out: Dict[str, Tuple[float, float]] = {}
    for where, entry in _correction_entries(year, path):
        _check_type(where, entry, (dict,))
        missing = [f for f in ("key", "lat", "lng", "place", "why") if f not in entry]
        if missing:
            raise ShapeError(f"{where}: missing {missing}")
        _check_type(f"{where}.key", entry["key"], (str,))
        _check_type(f"{where}.lat", entry["lat"], (int, float))
        _check_type(f"{where}.lng", entry["lng"], (int, float))
        if entry["key"] in out:
            raise ShapeError(f"{where}: {entry['key']} corrected twice")
        out[entry["key"]] = (float(entry["lat"]), float(entry["lng"]))
    return out


def table_from_evidence(
    year: int,
    evidence: Dict[str, Any],
    zcta: Zcta,
    corrections_path: Path = CORRECTIONS_PATH,
    notes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    team_doc = evidence[TBA_TEAMS_FILE] if TBA_TEAMS_FILE in evidence else None
    return build_table(
        year,
        evidence["teams-search.json"]["answer"] if year >= FIRST_HALF_YEAR else None,
        evidence["events-search.json"]["answer"],
        evidence["tba-events.json"]["answer"],
        evidence["cities-search.json"]["answers"],
        zcta,
        None if team_doc is None else team_doc["answer"],
        load_corrections(year, corrections_path),
        replaces=load_replacing(year, corrections_path),
        notes=notes,
    )


def evidence_dir(tables_dir: Path, year: int) -> Path:
    return tables_dir / "evidence" / str(year)


# TBA's California district team list, read since F11.1. An evidence set
# recorded before then lacks it, and its remake places FIRST's teams only, as
# the builder that recorded it did; every fetch writes it.
TBA_TEAMS_FILE = "tba-teams.json"


def read_evidence(tables_dir: Path, year: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    names = ["events-search.json", "tba-events.json", "cities-search.json"]
    if year >= FIRST_HALF_YEAR:
        names.append("teams-search.json")
    if year >= FIRST_HALF_YEAR and (evidence_dir(tables_dir, year) / TBA_TEAMS_FILE).exists():
        names.append(TBA_TEAMS_FILE)
    for name in names:
        with open(evidence_dir(tables_dir, year) / name, encoding="utf-8") as f:
            out[name] = json.load(f)
    return out


def write_all(
    tables_dir: Path, year: int, table: Dict[str, Any], evidence: Optional[Dict[str, Any]]
) -> None:
    tables_dir.mkdir(parents=True, exist_ok=True)
    if evidence is not None:
        edir = evidence_dir(tables_dir, year)
        edir.mkdir(parents=True, exist_ok=True)
        for name, doc in evidence.items():
            with open(edir / name, "w", encoding="utf-8") as f:
                # One answer per line: compact, and still diffable by file.
                f.write(json.dumps(doc, sort_keys=True, ensure_ascii=False))
                f.write("\n")
    with open(tables_dir / f"{year}.json", "w", encoding="utf-8") as f:
        f.write(dump_table(table))


def live_years(constants_path: Path = CONSTANTS_PATH) -> List[int]:
    text = constants_path.read_text(encoding="utf-8")
    m = re.search(r"^CURR_YEAR\s*=\s*(\d{4})", text, re.M)
    if m is None:
        raise SystemExit(f"CURR_YEAR not found in {constants_path}")
    curr = int(m.group(1))
    return [y for y in (curr - 1, curr) if y >= FIRST_HALF_YEAR]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("years", nargs="*", type=int)
    parser.add_argument("--live", action="store_true", help="the live seasons")
    parser.add_argument(
        "--from-evidence",
        action="store_true",
        help="remake the table from the recorded answers, fetching nothing",
    )
    parser.add_argument("--tables-dir", type=Path, default=TABLES_DIR)
    args = parser.parse_args(argv)

    years = list(args.years) + (live_years() if args.live else [])
    if not years:
        parser.error("give a year or --live")
    zcta = load_zcta()
    # Build every table before writing any: a shape error writes nothing.
    built: List[Tuple[int, Dict[str, Any], Optional[Dict[str, Any]], List[str]]] = []
    for year in sorted(set(years)):
        if year < FIRST_PLACES_YEAR:
            parser.error(f"no location table before {FIRST_PLACES_YEAR}")
        notes: List[str] = []
        if args.from_evidence:
            evidence = read_evidence(args.tables_dir, year)
            built.append((year, table_from_evidence(year, evidence, zcta, notes=notes), None, notes))
        else:
            evidence = fetch_evidence(year)
            built.append((year, table_from_evidence(year, evidence, zcta, notes=notes), evidence, notes))
    for year, table, evidence, notes in built:
        write_all(args.tables_dir, year, table, evidence)
        placed = sum(1 for e in table["events"].values() if e["lat"] is not None)
        for note in notes:
            print(note)
        print(
            f"{year}: {len(table['teams'])} California teams, "
            f"{placed} of {len(table['events'])} events placed, "
            f"{len(notes)} of FIRST's points refused"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
