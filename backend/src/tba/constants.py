from typing import Dict, List, Set

from src.types.enums import EventType

# GEOGRAPHY

USA_MAPPING: Dict[str, str] = {
    "Alabama": "AL",
    "Alaska": "AK",
    "American Samoa": "AS",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "District of Columbia": "DC",
    "Florida": "FL",
    "Georgia": "GA",
    "Guam": "GU",
    "Hawaii": "HI",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Northern Mariana Islands": "MP",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Puerto Rico": "PR",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virgin Islands": "VI",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
}

CANADA_MAPPING: Dict[str, str] = {
    "Newfoundland": "NL",
    "Prince Edward Island": "PE",
    "Nova Scotia": "NS",
    "New Brunswick": "NB",
    "Québec": "QC",
    "Ontario": "ON",
    "Manitoba": "MB",
    "Saskatchewan": "SK",
    "Alberta": "AB",
    "British Columbia": "BC",
    "Yukon": "YT",
    "Northwest Territories": "NT",
    "Nunavut": "NU",
}

DISTRICT_MAPPING: Dict[str, str] = {
    "mar": "fma",
    "nc": "fnc",
    "tx": "fit",
    "in": "fin",
    "chs": "fch",
}

VALID_DISTRICTS: Set[str] = {
    "ca",
    "fch",
    "fim",
    "fin",
    "fit",
    "fma",
    "fnc",
    "fsc",
    "isr",
    "ne",
    "ont",
    "pch",
    "pnw",
    "win",
}


# TEAMS

PLACEHOLDER_TEAMS = list(range(9970, 10000))


# BLACKLISTS

# 2005va, 2007ga no matches, 2004va quals + elims mismatch
# Rest are incomplete/invalid offseason events
EVENT_BLACKLIST: List[str] = [
    "2004va",
    "2005va",
    "2007ga",
    "2022zhha",  # no matches
    "2024nywz",  # malformed
    "2025mnsp",  # no elim matches
    "2025miwrc",  # B teams in matches
]

MATCH_BLACKLIST: List[str] = []

DISTRICT_OVERRIDES: Dict[str, str] = {}

# Override TBA's event type classification for specific events
EVENT_TYPE_OVERRIDES: Dict[str, EventType] = {
    "2026isrtp": EventType.DISTRICT,
    # Official Israeli district events that ran AFTER Worlds 2026 finished
    # (war-delayed). Treated as offseason: event EPA only, no effect on
    # season standings or next season's start EPA. The pre-Worlds Israeli
    # events (2026isde3, 2026isde4, 2026isrtp) keep their season-affecting
    # types.
    "2026isde1": EventType.OFFSEASON,
    "2026isde2": EventType.OFFSEASON,
    "2026iscmp": EventType.OFFSEASON,
}

# TBA's week (one less than the site's) for an event that counts for the season and to which
# TBA gives none, as it gives none to any event it files as offseason. An event without a week
# is dropped, so an override to a season type needs its week here.
EVENT_WEEKS: Dict[str, int] = {
    "2026isrtp": 4,  # Fri 2026-04-03, in the week of TBA's week 4 events (2026-04-02 on)
}

# The event correction table: corrections to TBA's event data, by event key.
# "timezone" replaces TBA's time zone (an IANA name) at the next cycle, for an
# event whose zone fails the health check (requirements F6.4).
EVENT_CORRECTIONS: Dict[str, Dict[str, str]] = {}
