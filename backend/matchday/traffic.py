"""The export of the recorded traffic (the match-day rehearsal's design, "The recorded
traffic"): the server's public API requests from its request log, each with its time and an
anonymous client id. Standard library only; it reads the log and writes the export through
`gcloud`, so it runs with the credentials of whoever runs it.

  python -m matchday.traffic export --project P --service S --region R \\
      --bucket statbotics-matchday-inputs --first 2026-11-21 --last 2026-12-20

What a line holds (one JSON object a line, gzip, in the order of `time`):

  {"time": "2026-12-20T00:09:54.088280Z", "method": "GET", "path": "/v3/team_years",
   "query": "year=2026&limit=1000&offset=0", "status": 200, "latency_s": 0.412,
   "client": "3f9c0a1b2d4e"}

- Only public API requests: a path of one of `PUBLIC_TEMPLATES` (the API's routes and the
  two page exceptions), each path value made only of letters, digits, `_` and `-`. The
  pipeline's paths, the failure check, `/info`, the documentation pages and every path no
  route names are left out and counted, as are the server's own calls, the rig's and the
  synthetic test's (by their user agents).
- The query keeps only the parameters the route names (`api_routes.json`), in their order;
  any other parameter is dropped and counted.
- No address, user agent or referrer is kept. `client` is the first 12 hex of HMAC-SHA-256
  over the address and the user agent, with a key made in memory for one export and never
  written, so no id can be turned back and two exports' ids do not match.
"""
import argparse
import gzip
import hashlib
import hmac
import json
import re
import secrets
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Tuple

# The public routes and the query parameters each names, as `backend/tests/data/api_routes.json`
# lists them (test_matchday_traffic.py holds the two equal): the API's routes (`in_schema`) and
# the two page exceptions (`/v3/site/upcoming_matches`, `/v3/site/noteworthy_matches/{year}`).
PUBLIC_TEMPLATES: Dict[str, Tuple[str, ...]] = {
    "/v3/": (),
    "/v3/year/{year}": (),
    "/v3/years": ("metric", "ascending", "limit", "offset"),
    "/v3/team/{team}": (),
    "/v3/teams": ("country", "state", "district", "active", "metric", "ascending", "limit", "offset"),
    "/v3/team_year/{team}/{year}": (),
    "/v3/team_years": ("team", "year", "country", "state", "district", "metric", "ascending", "limit",
                       "offset"),
    "/v3/event/{event}": (),
    "/v3/events": ("year", "country", "state", "district", "type", "week", "metric", "ascending", "limit",
                   "offset"),
    "/v3/team_event/{team}/{event}": (),
    "/v3/team_events": ("team", "year", "event", "country", "state", "district", "type", "week", "metric",
                        "ascending", "limit", "offset"),
    "/v3/match/{match}": (),
    "/v3/matches": ("team", "year", "event", "week", "elim", "district", "metric", "ascending", "limit",
                    "offset"),
    "/v3/site/upcoming_matches": ("country", "state", "district", "elim", "minutes", "limit", "metric",
                                  "no_cache"),
    "/v3/site/noteworthy_matches/{year}": ("country", "state", "district", "elim", "week", "no_cache"),
}

# The user agents of calls that are not clients': the server's own (`src/data/main.py`), the rig's
# commands and the synthetic test's (as `quiet-hours` leaves them out).
OWN_USER_AGENTS = ("statbotics-pipeline/", "statbotics-rig", "statbotics-synthetic-test/")
# The log query's narrowing; `public()` decides.
LEFT_OUT_IN_QUERY = ("/v3/data/", "/v3/site/update_curr_year")
LOG_FIELDS = ("timestamp", "httpRequest.requestMethod", "httpRequest.requestUrl", "httpRequest.status",
              "httpRequest.latency", "httpRequest.remoteIp", "httpRequest.userAgent")
CLIENT_HEX = 12
_VALUE = "[0-9A-Za-z_-]+"


def _compile(template: str) -> "re.Pattern[str]":
    return re.compile("^" + re.sub(r"\\\{[a-z_]+\\\}", _VALUE, re.escape(template)) + "/?$")


_ROUTES = [(_compile(t), t) for t in PUBLIC_TEMPLATES]


def template_of(path: str) -> Optional[str]:
    """The public route template `path` asks (a run of slashes read as one, one last slash
    allowed, as the server routes them), or None."""
    p = re.sub("/+", "/", path)
    for regex, template in _ROUTES:
        if regex.match(p):
            return template
    return None


@dataclass
class Counts:
    kept: int = 0
    not_public: int = 0
    own_calls: int = 0
    params_dropped: int = 0
    first: Optional[str] = None
    last: Optional[str] = None
    by_day: Dict[str, int] = field(default_factory=dict)


def client_id(key: bytes, address: str, user_agent: str) -> str:
    """The anonymous client id: HMAC-SHA-256 over the address and the user agent."""
    mac = hmac.new(key, f"{address}\n{user_agent}".encode("utf-8"), hashlib.sha256)
    return mac.hexdigest()[:CLIENT_HEX]


def line(entry: dict, key: bytes, counts: Counts) -> Optional[dict]:
    """One log entry as a line of the export, or None (counted) when it is not a client's
    public API request."""
    req = entry["httpRequest"]
    ua = req["userAgent"] if "userAgent" in req else ""
    split = urllib.parse.urlsplit(req["requestUrl"])
    template = template_of(split.path)
    if template is None:
        counts.not_public += 1
        return None
    if ua.startswith(OWN_USER_AGENTS):
        counts.own_calls += 1
        return None
    named = PUBLIC_TEMPLATES[template]
    pairs = urllib.parse.parse_qsl(split.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k in named]
    counts.params_dropped += len(pairs) - len(kept)
    latency = req["latency"]
    if not latency.endswith("s"):
        raise ValueError(f"traffic: a latency not in seconds: {latency!r}")
    out = {
        "time": entry["timestamp"],
        "method": req["requestMethod"],
        "path": split.path,
        "query": urllib.parse.urlencode(kept),
        "status": int(req["status"]),
        "latency_s": round(float(latency[:-1]), 4),
        "client": client_id(key, req["remoteIp"], ua),
    }
    counts.kept += 1
    day = out["time"][:10]
    counts.by_day[day] = counts.by_day.get(day, 0) + 1
    counts.first = counts.first or out["time"]
    counts.last = out["time"]
    return out


def log_query(project: str, service: str, region: str, start: datetime, end: datetime) -> str:
    left_out = " AND ".join(f'NOT httpRequest.requestUrl:"{p}"' for p in LEFT_OUT_IN_QUERY)
    return " AND ".join([
        'resource.type="cloud_run_revision"', f'resource.labels.service_name="{service}"',
        f'resource.labels.location="{region}"',
        f'logName="projects/{project}/logs/run.googleapis.com%2Frequests"',
        f'timestamp>="{start.strftime("%Y-%m-%dT%H:%M:%SZ")}"',
        f'timestamp<"{end.strftime("%Y-%m-%dT%H:%M:%SZ")}"',
        'httpRequest.requestUrl:"/v3/"', left_out])


def read_day(run: Callable, project: str, service: str, region: str, day: date) -> List[dict]:
    """The request log's entries of one UTC day, oldest first."""
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    query = log_query(project, service, region, start, start + timedelta(days=1))
    p = run(["gcloud", "--project", project, "logging", "read", query, "--order=asc",
             f"--format=json({','.join(LOG_FIELDS)})"], capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"traffic: gcloud logging read failed for {day} (exit {p.returncode}): {(p.stderr or '').strip()}")
    return json.loads(p.stdout or "[]")


def export_lines(days: Iterable[List[dict]], counts: Counts) -> bytes:
    """The export's bytes (gzip of JSON lines) from each day's entries. The key lives only in
    this call."""
    key = secrets.token_bytes(32)
    out: List[Tuple[str, str]] = []
    for entries in days:
        for e in entries:
            row = line(e, key, counts)
            if row is not None:
                out.append((row["time"], json.dumps(row, separators=(",", ":"))))
    del key
    out.sort(key=lambda pair: pair[0])
    text = "".join(s + "\n" for _, s in out)
    return gzip.compress(text.encode("utf-8"), mtime=0)


def object_name(first: date, last: date) -> str:
    return f"traffic/{first.isoformat()}-{last.isoformat()}.jsonl.gz"


def main(argv: Optional[List[str]] = None, *, run: Callable = subprocess.run) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export", help="export the recorded traffic into the inputs bucket")
    for name in ("--project", "--service", "--region", "--bucket", "--first", "--last"):
        ex.add_argument(name, required=True)
    a = ap.parse_args(argv)
    first, last = date.fromisoformat(a.first), date.fromisoformat(a.last)
    if last < first:
        sys.exit(f"traffic: --last {last} is before --first {first}")
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    counts = Counts()
    body = export_lines((read_day(run, a.project, a.service, a.region, d) for d in days), counts)
    target = f"gs://{a.bucket}/{object_name(first, last)}"
    p = run(["gcloud", "--project", a.project, "storage", "cp", "--content-type=application/gzip", "-", target],
            input=body, capture_output=True)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", "replace") if isinstance(p.stderr, bytes) else (p.stderr or "")
        sys.exit(f"traffic: writing {target} failed (exit {p.returncode}): {err.strip()}")
    busiest = max(counts.by_day.items(), key=lambda kv: kv[1]) if counts.by_day else ("none", 0)
    print(f"traffic: {target} lines={counts.kept} first={counts.first} last={counts.last}"
          f" busiest={busiest[0]} ({busiest[1]}) not_public={counts.not_public} own_calls={counts.own_calls}"
          f" params_dropped={counts.params_dropped} bytes={len(body)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
