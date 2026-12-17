"""Write the API fixture from production, read-only (server-on-Cloudflare interfaces, 9.1).

    PROD=False python backend/scripts/make_api_fixture.py --out backend/tests/data/api_fixture \
        [--bucket statbotics-staging-site] [--project statbotics-staging] [--log-limit 40000] \
        [--tables-only]

Reads, with the operator's Google credentials, the pipeline's index (`manifest.json`)
and the Parquet tables it names for the fixture's seasons, and the server's request logs;
writes nothing anywhere but `--out`:

- `parquet/{year}/{table}.parquet`: seasons 2002, 2019 and 2026 cut to a few events
  (every team event, match and team year they name, and the season's `year` row), and
  2027 cut to two events, with the team years and the teams of every team the fixture
  names; every cut keeps the rows in the order the pipeline wrote them. With
  `--tables-only` the tables alone are written and `requests_real.txt` is kept;
- `requests_real.txt`: distinct request lines (path and query) of the public routes and
  the two page exceptions from the request logs, the pipeline's own calls left out, drawn
  by route family in proportion to their counts; a line that is not a route of the API
  with only its own parameters' names, in plain characters, is left out.
"""

import argparse
import io
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Set
from urllib.parse import parse_qsl, urlsplit

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from google.cloud import storage

TABLES = ("team_years", "events", "team_events", "matches", "teams", "year")
SEASONS = (2002, 2019, 2026)
TEAMS_SEASON = 2027
NAMED_2026 = ("2026cancmp", "2026isios")
REQUESTS_WANTED = 500
FAMILY_MIN = 8
DAYS = 30

# Each public route and page exception, with the parameter names it takes.
ROUTES = [
    (r"/v3/?", set()),
    (r"/v3/(year|team|team_year|event|team_event|match)/?", set()),
    (r"/v3/year/\d+", set()),
    (r"/v3/years", {"metric", "ascending", "limit", "offset"}),
    (r"/v3/team/\d+", set()),
    (r"/v3/teams", {"country", "state", "district", "active", "metric", "ascending", "limit", "offset"}),
    (r"/v3/team_year/\d+/\d+", set()),
    (r"/v3/team_years", {"team", "year", "country", "state", "district", "metric", "ascending", "limit", "offset"}),
    (r"/v3/event/[a-z0-9]+", set()),
    (r"/v3/events", {"year", "country", "state", "district", "type", "week", "metric", "ascending", "limit", "offset"}),
    (r"/v3/team_event/\d+/[a-z0-9]+", set()),
    (r"/v3/team_events", {"team", "year", "event", "country", "state", "district", "type", "week", "metric", "ascending", "limit", "offset"}),
    (r"/v3/match/[a-z0-9_]+", set()),
    (r"/v3/matches", {"team", "year", "event", "week", "elim", "district", "metric", "ascending", "limit", "offset"}),
    (r"/v3/site/upcoming_matches", {"country", "state", "district", "elim", "minutes", "limit", "metric", "no_cache"}),
    (r"/v3/site/noteworthy_matches/\d+", {"country", "state", "district", "elim", "week", "no_cache"}),
]
PLAIN = re.compile(r"^[A-Za-z0-9_./?=&%+\-]+$")


def family(path: str) -> str:
    m = re.match(r"/v3/(site/)?([a-z_]+)", path)
    return m.group(2) if m else "root"


def route_of(line: str):
    parts = urlsplit(line)
    for pattern, names in ROUTES:
        if re.fullmatch(pattern, parts.path):
            params = [k for k, _ in parse_qsl(parts.query, keep_blank_values=True)]
            if set(params) <= names:
                return parts.path
    return None


def read_table(bucket, manifest: Dict, year: int, table: str) -> pa.Table:
    key = manifest["blobs"][f"parquet/{year}/{table}.parquet"]
    data = bucket.blob(key).download_as_bytes()
    return pq.read_table(io.BytesIO(data))


def pick_2026(events: pa.Table, matches: pa.Table) -> List[str]:
    con = duckdb.connect()
    con.register("e", events)
    con.register("m", matches)
    counted = "(SELECT e.*, (SELECT count(*) FROM m WHERE m.event = e.key) AS n FROM e) AS c"

    def first(where: str) -> str:
        row = con.execute(
            f"SELECT key FROM {counted} WHERE n > 0 AND key NOT IN ({', '.join(repr(k) for k in NAMED_2026)}) "
            f"AND {where} ORDER BY n, key LIMIT 1"
        ).fetchone()
        if row is None:
            raise SystemExit(f"no 2026 event where {where}")
        return row[0]

    picked = list(NAMED_2026)
    for where in (
        "district = 'ca' AND ca_half = 'norcal' AND type = 'district'",
        "district = 'ca' AND ca_half = 'socal' AND type = 'district'",
        "type = 'district_cmp'",
        "type = 'regional' AND week = 3",
        "type = 'offseason'",
        "week = 1 AND type = 'district'",
    ):
        key = first(where + (" AND key NOT IN (" + ", ".join(repr(k) for k in picked) + ")"))
        picked.append(key)
    return picked


def pick_two(events: pa.Table, matches: pa.Table, prefer: str) -> List[str]:
    con = duckdb.connect()
    con.register("e", events)
    con.register("m", matches)
    rows = con.execute(
        "SELECT e.key, (SELECT count(*) FROM m WHERE m.event = e.key) AS n FROM e WHERE n > 0 "
        "ORDER BY (e.key = ?) DESC, n, e.key LIMIT 2",
        [prefer],
    ).fetchall()
    return [r[0] for r in rows]


def pick_2027(events: pa.Table, team_events: pa.Table, teams: Set[int]) -> List[str]:
    """Two events of the season before its matches: those naming most of the fixture's
    teams, then by key."""
    con = duckdb.connect()
    con.register("e", events)
    con.register("te", team_events)
    con.register("k", pa.table({"v": pa.array(sorted(teams), type=pa.int64())}))
    rows = con.execute(
        "SELECT e.key, (SELECT count(*) FROM te WHERE te.event = e.key AND te.team IN (SELECT v FROM k)) AS n "
        "FROM e ORDER BY n DESC, e.key LIMIT 2"
    ).fetchall()
    return [r[0] for r in rows]


def cut(table: pa.Table, column: str, keep: Set) -> pa.Table:
    # One thread and the rows' own numbers: the rows stay in the order the pipeline wrote
    # them (a filter run on several threads does not keep it).
    con = duckdb.connect(config={"threads": 1})
    con.register("t", table.append_column("__row", pa.array(range(table.num_rows), type=pa.int64())))
    con.register("k", pa.table({"v": pa.array(sorted(keep))}))
    return con.execute(
        f'SELECT * EXCLUDE (__row) FROM t WHERE "{column}" IN (SELECT v FROM k) ORDER BY __row'
    ).to_arrow_table()


def write(out: Path, year: int, name: str, table: pa.Table) -> None:
    path = out / "parquet" / str(year) / f"{name}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path)
    print(f"{path.relative_to(out)}: {table.num_rows} rows")


def fixture_tables(bucket, manifest: Dict, out: Path) -> None:
    all_teams: Set[int] = set()
    for year in SEASONS:
        tables = {t: read_table(bucket, manifest, year, t) for t in ("events", "matches", "team_events", "team_years", "year")}
        if year == 2026:
            keys = pick_2026(tables["events"], tables["matches"])
        else:
            keys = pick_two(tables["events"], tables["matches"], prefer=f"{year}casj")
        events = cut(tables["events"], "key", set(keys))
        team_events = cut(tables["team_events"], "event", set(keys))
        matches = cut(tables["matches"], "event", set(keys))
        teams = set(team_events.column("team").to_pylist())
        all_teams |= teams
        write(out, year, "events", events)
        write(out, year, "team_events", team_events)
        write(out, year, "matches", matches)
        write(out, year, "team_years", cut(tables["team_years"], "team", teams))
        write(out, year, "year", tables["year"])
        print(f"{year} events: {', '.join(sorted(keys))}")
    # The newest season, which the server reads for /v3/teams and for every request that
    # names it (a season it lists without its tables answers 500): two of its events, the
    # team years of every team the fixture names, and its year row.
    tables = {t: read_table(bucket, manifest, TEAMS_SEASON, t) for t in ("events", "matches", "team_events", "team_years", "year")}
    keys = pick_2027(tables["events"], tables["team_events"], all_teams)
    team_events = cut(tables["team_events"], "event", set(keys))
    all_teams |= set(team_events.column("team").to_pylist())
    write(out, TEAMS_SEASON, "events", cut(tables["events"], "key", set(keys)))
    write(out, TEAMS_SEASON, "team_events", team_events)
    write(out, TEAMS_SEASON, "matches", cut(tables["matches"], "event", set(keys)))
    write(out, TEAMS_SEASON, "team_years", cut(tables["team_years"], "team", all_teams))
    write(out, TEAMS_SEASON, "year", tables["year"])
    print(f"{TEAMS_SEASON} events: {', '.join(sorted(keys))}")
    teams = read_table(bucket, manifest, TEAMS_SEASON, "teams")
    write(out, TEAMS_SEASON, "teams", cut(teams, "team", all_teams))


def request_lines(project: str, limit: int) -> List[str]:
    """The request lines of the 30 days to Wed 2026-12-16 (Pacific), read a day at a time
    so that every day is in the sample (a single read returns the newest entries only)."""
    end = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)  # Thu 12-17 00:00 PT
    per_day = max(1, limit // DAYS)
    entries = []
    for day in range(DAYS):
        hi = end - timedelta(days=day)
        lo = hi - timedelta(days=1)
        query = (
            'resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-api" '
            f'AND httpRequest.requestUrl:"/v3/" AND timestamp>="{lo.isoformat()}" '
            f'AND timestamp<"{hi.isoformat()}"'
        )
        done = subprocess.run(
            ["gcloud", "logging", "read", query, "--project", project, "--freshness=32d",
             f"--limit={per_day}", "--format=json(httpRequest.requestUrl,timestamp)"],
            check=True, capture_output=True, text=True,
        )
        entries.extend(json.loads(done.stdout))
    stamps = sorted(e["timestamp"] for e in entries)
    if stamps:
        print(f"request logs read: {len(entries)} entries, {stamps[0]} to {stamps[-1]} (UTC)")
    lines = []
    for e in entries:
        url = urlsplit(e["httpRequest"]["requestUrl"])
        line = url.path + (f"?{url.query}" if url.query else "")
        if line.startswith("/v3/data/") or line.startswith("/v3/site/update_curr_year"):
            continue
        if not PLAIN.match(line) or route_of(line) is None:
            continue
        lines.append(line)
    return lines


def sample(lines: List[str]) -> List[str]:
    counts = Counter(family(urlsplit(l).path) for l in lines)
    distinct: Dict[str, List[str]] = defaultdict(list)
    for line in sorted(set(lines)):
        distinct[family(urlsplit(line).path)].append(line)
    total = sum(counts.values())
    out: List[str] = []
    for fam, n in sorted(counts.items()):
        # At least a few of every family the logs hold, however rare.
        want = max(FAMILY_MIN, round(REQUESTS_WANTED * n / total))
        pool = distinct[fam]
        step = max(1, len(pool) // want)
        out.extend(pool[::step][:want])
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--bucket", default="statbotics-staging-site")
    ap.add_argument("--project", default="statbotics-staging")
    ap.add_argument("--log-limit", type=int, default=40000)
    ap.add_argument("--tables-only", action="store_true",
                    help="write the Parquet tables only and keep requests_real.txt as it is")
    args = ap.parse_args()
    bucket = storage.Client(project=args.project).bucket(args.bucket)
    manifest = json.loads(bucket.blob("manifest.json").download_as_bytes())
    fixture_tables(bucket, manifest, args.out)
    if args.tables_only:
        return 0
    chosen = sample(request_lines(args.project, args.log_limit))
    (args.out / "requests_real.txt").write_text("\n".join(chosen) + "\n")
    print(f"requests_real.txt: {len(chosen)} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
