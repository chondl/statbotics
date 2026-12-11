"""Make the recorded 2026 fixtures used by tests/events-groups.test.mjs and
tests/bubble-icons.test.mjs. Prints one fixture as JSON on stdout.

Recorded Thu 2026-12-11 (Pacific) from the mirror's public bucket (the files the
site reads: events/2026, team_years/2026, zlib JSON) and from TBA's
/api/v3/events/2026 (only `timezone` is taken from it, which the mirror's files did
not carry yet).

  python3 make_fixtures.py events EVENTS_2026_ZLIB TBA_EVENTS_2026_JSON > events-2026.json
  python3 make_fixtures.py team_years TEAM_YEARS_2026_ZLIB > team-years-2026.json
"""

import json
import sys
import zlib


def load_zlib(path):
    with open(path, "rb") as f:
        return json.loads(zlib.decompress(f.read()))


def events(events_path, tba_path):
    data = load_zlib(events_path)
    with open(tba_path) as f:
        tz = {e["key"]: e.get("timezone") for e in json.load(f)}
    rows = []
    for e in sorted(data["events"], key=lambda e: e["key"]):
        rows.append(
            {
                "key": e["key"],
                "name": e["name"],
                "start_date": e["start_date"],
                "end_date": e["end_date"],
                "week": e["week"],
                "timezone": tz.get(e["key"]),
                "epa": {"mean": e["epa"]["mean"]},
            }
        )
    return {"year": 2026, "source": "events/2026 + TBA timezone", "events": rows}


def team_years(path):
    data = load_zlib(path)
    rows = []
    for t in sorted(data["team_years"], key=lambda t: t["team"]):
        b = t["epa"]["breakdown"]
        rows.append(
            [
                t["team"],
                round(b.get("auto_points", 0), 2),
                round(b.get("teleop_points", 0), 2),
                round(b.get("endgame_points", 0), 2),
                t["record"]["count"],
            ]
        )
    return {
        "year": 2026,
        "columns": ["team", "auto", "teleop", "endgame", "count"],
        "rows": rows,
    }


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "events":
        out = events(sys.argv[2], sys.argv[3])
    elif kind == "team_years":
        out = team_years(sys.argv[2])
    else:
        raise SystemExit(f"unknown kind {kind}")
    json.dump(out, sys.stdout, separators=(",", ":"), ensure_ascii=False)
    sys.stdout.write("\n")
