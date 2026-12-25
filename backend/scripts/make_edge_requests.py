"""Write the edge-case set of the answer comparison (server-on-Cloudflare interfaces, 9.1).

    python backend/scripts/make_edge_requests.py [--out backend/tests/data/api_fixture/requests_edge.txt]

Request lines (path and query, one a line) written to exercise every filter of each list
route alone and in pairs, every column of each table as `metric` in both directions and
with `ascending` absent, `limit` and `offset` at and past their bounds, each parameter
empty, of the wrong type and repeated, unknown parameters, percent-encoding, a `metric`
naming a column of another table, and a key of each table that does not exist. The
columns come from `backend/src/row_store/schema.json`; the filter values name rows of the
API fixture (`backend/tests/data/api_fixture/`), so most lines answer rows.

A line asks for few rows (a small `limit`, a small season) so that the recorded answers
stay small; the real-request set holds the bulk pages. The output is the same at every
run: `tests/test_api_answers_recorded.py` checks the file is this script's output.
"""

import argparse
import json
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Tuple

BACKEND = Path(__file__).resolve().parents[1]
SCHEMA = BACKEND / "src" / "row_store" / "schema.json"
OUT = BACKEND / "tests" / "data" / "api_fixture" / "requests_edge.txt"

# Each list route: its schema table and its filters, each with a value that names rows of
# the fixture. The order is the route's own parameter order.
LIST_ROUTES: Dict[str, Tuple[str, List[Tuple[str, str]]]] = {
    "/v3/teams": (
        "teams",
        [("country", "USA"), ("state", "CA"), ("district", "norcal"), ("active", "true")],
    ),
    "/v3/team_years": (
        "team_years",
        [("team", "254"), ("year", "2026"), ("country", "Canada"), ("state", "CA"),
         ("district", "socal")],
    ),
    "/v3/events": (
        "events",
        [("year", "2026"), ("country", "USA"), ("state", "CA"), ("district", "ca"),
         ("type", "district"), ("week", "4")],
    ),
    "/v3/team_events": (
        "team_events",
        [("team", "254"), ("year", "2026"), ("event", "2026cancmp"), ("country", "USA"),
         ("state", "CA"), ("district", "norcal"), ("type", "district_cmp"), ("week", "6")],
    ),
    "/v3/matches": (
        "matches",
        [("team", "254"), ("year", "2026"), ("event", "2026casgv"), ("week", "4"),
         ("elim", "true"), ("district", "socal")],
    ),
    "/v3/years": ("year", []),
}

# A filter value of another kind for each filter: a district of the plain kind, a half,
# a type, so each filter is seen to select and to leave out.
OTHER_VALUES: Dict[str, List[str]] = {
    "district": ["ca", "norcal", "socal", "ont", "ne", "fim"],
    "type": ["regional", "district", "district_cmp", "offseason", "einstein", "bogus"],
    "elim": ["false", "0", "1", "yes", "no", "on", "off", "True", "FALSE"],
    "active": ["false", "1", "no"],
    "week": ["0", "1", "8", "9"],
    "year": ["2002", "2019", "2027", "2003", "2001", "2028"],
}

# Small seasons of the fixture, for the lines that page through a whole table.
SMALL = {
    "teams": "country=Canada",
    "team_years": "year=2002",
    "events": "year=2002",
    "team_events": "year=2002",
    "matches": "year=2002",
    "year": "",
}

# The few rows a metric line asks for: enough for a run of tied values to reach the
# page's end.
METRIC_LIMIT = 5
# A match's answer is about 6 KB, so the matches' metric lines ask for fewer.
METRIC_LIMIT_OF = {"matches": 3}
FILTER_LIMIT = 10

# A season filter for the metric lines of a seasonal table; teams and years take none.
METRIC_SCOPE = {
    "teams": "district=ca",
    "team_years": "year=2026",
    "events": "year=2026",
    "team_events": "year=2026",
    "matches": "year=2026",
    "year": "",
}

# Each single-row route with a key the fixture holds and one it does not.
SINGLE_ROUTES = [
    ("/v3/team/254", "/v3/team/99998"),
    ("/v3/team_year/254/2026", "/v3/team_year/254/2003"),
    ("/v3/event/2026cancmp", "/v3/event/2026zzzz"),
    ("/v3/team_event/254/2026cancmp", "/v3/team_event/254/2026zzzz"),
    ("/v3/match/2026cancmp_f1m1", "/v3/match/2026cancmp_qm999"),
    ("/v3/year/2026", "/v3/year/2003"),
]

ROOTS = ["/v3/", "/v3/year/", "/v3/team/", "/v3/team_year/", "/v3/event/",
         "/v3/team_event/", "/v3/match/"]

# Parameters of a wrong type, by the kind of value the parameter takes.
WRONG = {
    "int": ["abc", "1.0", "1e3", "-1", "99999999999999999999", "%201"],
    "bool": ["maybe", "2", "tru", ""],
    "str": ["%27%3B%20select%201%20--", "%25", "T%C3%BCrkiye", "C%41"],
}
INT_PARAMS = {"team", "year", "week", "limit", "offset", "minutes"}
BOOL_PARAMS = {"active", "elim", "ascending"}


def kind_of(name: str) -> str:
    return "int" if name in INT_PARAMS else "bool" if name in BOOL_PARAMS else "str"


def columns(schema: dict, table: str) -> List[str]:
    return [c for c, _ in schema["tables"][table]["columns"]]


def join(path: str, *parts: str) -> str:
    query = "&".join(p for p in parts if p)
    return f"{path}?{query}" if query else path


def list_route_lines(schema: dict) -> List[str]:
    lines: List[str] = []
    for path, (table, filters) in LIST_ROUTES.items():
        lim = f"limit={FILTER_LIMIT}"
        lines.append(join(path, SMALL[table]))
        # Every filter alone, with its other values, then every pair.
        for name, value in filters:
            lines.append(join(path, f"{name}={value}", lim))
            for other in OTHER_VALUES.get(name, []):
                lines.append(join(path, f"{name}={other}", lim))
        for (a, av), (b, bv) in combinations(filters, 2):
            lines.append(join(path, f"{a}={av}", f"{b}={bv}", lim))
        # Every column as metric, descending, ascending and with ascending absent.
        scope = METRIC_SCOPE[table]
        mlim = f"limit={METRIC_LIMIT_OF.get(table, METRIC_LIMIT)}"
        for col in columns(schema, table):
            lines.append(join(path, scope, f"metric={col}", "ascending=false", mlim))
            lines.append(join(path, scope, f"metric={col}", "ascending=true", mlim))
            lines.append(join(path, scope, f"metric={col}", mlim))
        # A metric that is no column: of another table, an extra column of the row store,
        # a column of the row store's own, a JSON path, and nothing at all.
        others = [t for t in schema["tables"] if t != table]
        foreign = next(c for c in columns(schema, others[0]) if c not in columns(schema, table))
        for bad in [foreign, "order_key", "nb_high_score", "board_rows", "ord", "body", "k",
                    "h", "rid", "cols", "epa.total_points", "nope", ""]:
            lines.append(join(path, scope, f"metric={bad}", mlim))
        # A metric with a filter, and a metric paged on past its first page.
        lines.append(join(path, scope, f"metric={columns(schema, table)[1]}", "limit=3",
                          "offset=3"))
        # limit and offset at and past their bounds.
        small = SMALL[table]
        for limit in ["0", "1", "1000", "1001"]:
            lines.append(join(path, small, f"limit={limit}"))
        for offset in ["0", "2", "5000", "1000000000", "1000000001"]:
            lines.append(join(path, small, f"offset={offset}", "limit=3"))
        lines.append(join(path, small, "limit=2", "offset=1"))
        # Each parameter empty, of the wrong type and repeated.
        names = [n for n, _ in filters] + ["metric", "ascending", "limit", "offset"]
        sample = dict(filters, metric=columns(schema, table)[1], ascending="true",
                      limit="2", offset="1")
        for name in names:
            lines.append(join(path, small, f"{name}=", "limit=3") if name != "limit"
                         else join(path, small, "limit="))
            for wrong in WRONG[kind_of(name)]:
                lines.append(join(path, small, f"{name}={wrong}", "limit=3") if name != "limit"
                             else join(path, small, f"limit={wrong}"))
            lines.append(join(path, f"{name}={sample[name]}", f"{name}={sample[name]}",
                              "limit=3") if name != "limit"
                         else join(path, small, "limit=1", "limit=3"))
        if filters:
            (first, value), (second, other) = filters[0], filters[-1]
            lines.append(join(path, f"{first}={value}", f"{first}=1", "limit=3"))
            lines.append(join(path, f"{second}={other}", f"{second}=zz", "limit=3"))
        # Unknown parameters, parameters of the site's own, and a parameter's name in
        # another case.
        lines.append(join(path, small, "foo=1", "limit=3"))
        lines.append(join(path, small, "site=true", "limit=3"))
        lines.append(join(path, small, "no_cache=true", "limit=3"))
        lines.append(join(path, small, "LIMIT=1", "limit=3"))
        lines.append(join(path, small, "limit=3", "&"))
        lines.append(join(path, small, "limit=3", "=1"))
        # Percent-encoded names and values.
        lines.append(join(path, small, "l%69mit=2"))
        lines.append(join(path, small, "limit=%32"))
        lines.append(join(path, small, "limit=2+"))
    return lines


def single_route_lines() -> List[str]:
    lines = list(ROOTS)
    for held, absent in SINGLE_ROUTES:
        lines += [held, absent, held + "?foo=1", held + "/", held + "%20"]
    lines += [
        "/v3/team/abc", "/v3/team/-1", "/v3/team/100000", "/v3/team/0254",
        "/v3/team_year/254/abc", "/v3/team_year/254/1999", "/v3/team_year/254/2027",
        "/v3/year/1999", "/v3/year/2021", "/v3/year/2027", "/v3/year/abc", "/v3/year/2026.0",
        "/v3/event/2026CANCMP", "/v3/event/%32026cancmp",
        "/v3/match/2026cancmp_F1M1", "/v3/match/2026cancmp_f1m1?no_cache=true",
        "/v3/team_event/0254/2026cancmp", "/v3/team_event/254/2026CANCMP",
        "/v3/nope", "/v3/teams/", "/v3/team/254/",
    ]
    return lines


def site_lines() -> List[str]:
    up = "/v3/site/upcoming_matches"
    nw = "/v3/site/noteworthy_matches"
    lines = [up]
    for metric in ["predicted_time", "max_epa", "sum_epa", "diff_epa", "time", "bogus", ""]:
        lines.append(f"{up}?metric={metric}")
    for name, values in [
        ("country", ["USA", "T%C3%BCrkiye", ""]), ("state", ["CA", ""]),
        ("district", ["ca", "norcal", "socal", ""]), ("elim", ["qual", "elim", "x", ""]),
        ("minutes", ["-2", "-1", "0", "60", "527040", "527041", "abc"]),
        ("limit", ["0", "1", "1000", "1001", "abc", ""]),
    ]:
        for value in values:
            lines.append(f"{up}?{name}={value}")
    lines += [f"{up}?limit=20&metric=predicted_time&country=USA", f"{up}?elim=qual&elim=elim",
              f"{up}?foo=1", f"{up}?no_cache=true"]
    # The Noteworthy answer of 2026 is about 1 to 1.7 MB whatever its filter, so the
    # filters are asked of 2002 (two events, about 0.2 MB) and 2019, and of 2026 only where
    # the answer is an error. The halves of California are left to W2's board vectors.
    for year in ["2002", "2027", "2021", "2001", "abc"]:
        lines.append(f"{nw}/{year}")
    for name, values in [
        ("country", ["USA", "Israel", "T%C3%BCrkiye", ""]), ("state", ["FL", "NJ", ""]),
        ("district", ["ca", "ont", ""]), ("elim", ["qual", "elim", "x", ""]),
        ("week", ["0", "3", "8", "9", "10", "-1", "abc", ""]),
    ]:
        for value in values:
            lines.append(f"{nw}/2002?{name}={value}")
    lines += [f"{nw}/2002?state=NJ&elim=elim", f"{nw}/2002?week=3&week=8", f"{nw}/2002?foo=1",
              f"{nw}/2019?district=ont", f"{nw}/2019?district=ont&elim=qual",
              f"{nw}/2026?week=10",
              f"{nw}/2026?elim=x"]
    return lines


def season_order_lines() -> List[str]:
    """Lists whose rows span seasons in the fixture (NorCal 2026 and 2027, Ontario's
    district 2019 and 2026, every season), whole, by pages that cross from one season to
    the next, and sorted by a metric with ties across seasons: the season order and the
    order of ties are compared, not only a list's first rows (tests/test_list_order.py)."""
    lines = []
    for path, filt, metric in [
        ("/v3/team_events", "district=norcal", "week"),
        ("/v3/team_events", "district=socal", "week"),
        ("/v3/team_events", "district=ca", "week"),
        ("/v3/team_events", "district=ont", "week"),
        ("/v3/matches", "district=ont", "week"),
        ("/v3/matches", "district=norcal", "week"),
        ("/v3/team_years", "district=norcal", "rookie_year"),
        ("/v3/events", "district=norcal", "week"),
        ("/v3/events", "", "week"),
        ("/v3/years", "", "score_mean"),
        ("/v3/teams", "district=ca", "rookie_year"),
    ]:
        lines.append(join(path, filt))
        for offset in (40, 80, 120):
            lines.append(join(path, filt, "limit=40", f"offset={offset}"))
        lines.append(join(path, filt, f"metric={metric}"))
        lines.append(join(path, filt, f"metric={metric}", "ascending=true", "limit=40", "offset=40"))
    return lines


def edge_requests() -> List[str]:
    schema = json.loads(SCHEMA.read_text())
    seen = set()
    out = []
    for line in list_route_lines(schema) + single_route_lines() + site_lines() + season_order_lines():
        if line not in seen:
            seen.add(line)
            out.append(line)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    lines = edge_requests()
    args.out.write_text("".join(line + "\n" for line in lines))
    print(f"make_edge_requests: {len(lines)} lines to {args.out}")


if __name__ == "__main__":
    main()
