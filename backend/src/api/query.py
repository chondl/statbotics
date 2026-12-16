from fastapi import Query

from src.constants import CURR_YEAR

active_query = Query(None, description="Whether the team has played in the last year.")

ascending_query = Query(
    None,
    description="Whether to sort the returned values in ascending order. Default is ascending",
)

country_query = Query(
    None, description="Capitalized country name, e.g. `USA` or `Canada`."
)

district_query = Query(
    None,
    description="One of [`ca`, `fch`, `fim`, `fin`, `fit`, `fma`, `fnc`, `fsc`, `isr`, `ne`, `ont`, `pch`, `pnw`, `win`], or `norcal` / `socal` for a half of the California district (2026 on).",
)

elim_query = Query(None, description="Whether the match is an elimination match.")

event_query = Query(None, description="Event key, e.g. `2019ncwak`.")

event_type_query = Query(
    None,
    description="One of [`regional`, `district`, `district_cmp`, `champs_div`, `einstein`, or `offseason`].",
)

limit_query = Query(
    None,
    ge=1,
    le=1000,
    description="Maximum number of events to return. Default is 1000.",
)

match_query = Query(None, description="Match key, e.g. `2019ncwak_f1m1`.")

metric_query = Query(
    None,
    description="How to sort the returned values. Any column in the table is valid.",
)

# Every number a route takes in its query string is bounded here, so a value no
# table can hold or SQL cannot take (past a 64-bit integer, below zero) is the
# caller's error, answered 422 naming the parameter, and never reaches the
# database to raise there and open a Sentry issue. A route's numeric query
# parameter takes one of these; `tests/test_api_errors.py` sweeps every route.

# Far past the rows of any table, far below what SQL's OFFSET can take.
OFFSET_MAX = 1_000_000_000

offset_query = Query(
    None, ge=0, le=OFFSET_MAX, description="Offset from the first result to return."
)

# The filtered Upcoming answer (`/v3/site/upcoming_matches`).
upcoming_limit_query = Query(100, ge=1, le=1000, description="Maximum number of matches.")

# The filtered Noteworthy answer (`/v3/site/noteworthy_matches/{year}`): its week filter
# takes 9 for offseason events (`src/site/records.py`, OFFSEASON_WEEK).
noteworthy_week_query = Query(None, ge=0, le=9, description="Week of the season; 9 is offseason.")

upcoming_minutes_query = Query(
    -1,
    ge=-1,
    le=60 * 24 * 366,
    description="Matches predicted within this many minutes; -1 for the coming week.",
)
state_query = Query(None, description="Capitalized two-letter state code, e.g. `NC`.")

team_query = Query(
    None, ge=0, lt=100000, description="Team number (no prefix), e.g. 5511."
)

week_query = Query(
    None, ge=0, le=8, description="Week of the competition season. 8 is CMP"
)

year_query = Query(None, ge=2002, le=CURR_YEAR, description="Four-digit year")
