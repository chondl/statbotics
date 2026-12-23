"""The rehearsal pipeline's finish lines, read from its Sentry project (the match-day
rehearsal's design, "The report").

Each run of the rehearsal pipeline sends a finish line (`backend/src/failures`, "Run
lines"): its source, outcome, season, `duration_s`, `note_kinds` and the source's figures
(a tick's `scheduled`, a cycle's `row_store_owed` and `row_store_send_s`). Sentry stamps it
when it was sent, at the run's end, so the run started `duration_s` before its timestamp.

Lines are read from Sentry's interface as the rig reads the server's
(`docs/superpowers/rig/deploy/sentry_setup.py`, `runs`): the organisation's events with
`dataset=logs`, the project named, the run's wall period, `event:finish`, sorted by time,
paged, at the highest accuracy. Sentry's host and organisation are the rig's settings
(`SENTRY_HOST`, `SENTRY_ORG` in `ship.env`); the token is `SENTRY_AUTH_TOKEN` from the
environment, never printed.

`read` answers the lines, or `Missing` saying why they could not be read (no token, a
refusal, more lines than it reads): the report then gives no verdict on what needs them.
"""
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

SHIP_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "superpowers", "rig",
                        "deploy", "ship.env")
TIMEOUT_S = 30
PAGE = 100
# 200 pages, 20,000 lines: a run sends about 800 (the design's volume figures).
MAX_PAGES = 200
USER_AGENT = "statbotics-matchday/1 kind=report"

FIELDS = [
    "timestamp", "run", "source", "trigger", "outcome", "note_kinds", "failure_kinds",
    "tags[duration_s,number]", "tags[season,number]", "tags[scheduled,number]",
    "tags[probes,number]", "tags[idle,number]",
    "tags[row_store_owed,number]", "tags[row_store_send_s,number]",
]


@dataclass(frozen=True)
class RunLine:
    """One finish line. `at` is when it was sent (the run's end), `duration_s` how long the
    run took; a figure the line does not carry is None. `run` is the run's id, `trigger` what
    started it (`src/failures`, `TRIGGERS`: the conductor's ticks are `scheduler`, the
    server's own calls `tick`). `probes`, `idle` and `scheduled` are the tick's gate figures:
    a tick run that counted none of them made no gate decision (a payment run). Only the
    reprocess job's lines carry a `season`; a cycle's is its source's."""

    run: str
    source: str
    trigger: str
    at: datetime
    duration_s: float
    outcome: str
    season: Optional[int]
    note_kinds: str
    failure_kinds: str
    scheduled: Optional[float]
    probes: Optional[float]
    idle: Optional[float]
    row_store_owed: Optional[float]
    row_store_send_s: Optional[float]

    @property
    def start(self) -> datetime:
        return self.at - timedelta(seconds=self.duration_s)


@dataclass(frozen=True)
class Missing:
    """An input that could not be read, and why."""

    why: str


def _utc(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"run lines: a timestamp without its zone: {text!r}")
    return t.astimezone(timezone.utc)


def line_from_row(row: Dict[str, Any]) -> RunLine:
    """A finish line from one of Sentry's rows. A row without its run, source, trigger,
    timestamp or duration raises: a finish line always carries them."""
    season = row["tags[season,number]"]
    return RunLine(
        run=row["run"],
        source=row["source"],
        trigger=row["trigger"],
        at=_utc(row["timestamp"]),
        duration_s=float(row["tags[duration_s,number]"]),
        outcome=row["outcome"],
        season=None if season is None else int(season),
        note_kinds=row["note_kinds"] or "",
        failure_kinds=row["failure_kinds"] or "",
        scheduled=row["tags[scheduled,number]"],
        probes=row["tags[probes,number]"],
        idle=row["tags[idle,number]"],
        row_store_owed=row["tags[row_store_owed,number]"],
        row_store_send_s=row["tags[row_store_send_s,number]"],
    )


def read_settings(path: str = SHIP_ENV) -> Dict[str, str]:
    values: Dict[str, str] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                values[name] = value
    for name in ("SENTRY_HOST", "SENTRY_ORG"):
        if not values.get(name):
            raise SystemExit(f"run lines: no {name} in {path}")
    return values


Get = Callable[..., Any]


def read(project: str, period: Tuple[datetime, datetime], token: Optional[str], host: str, org: str,
         get: Get) -> Union[List[RunLine], Missing]:
    """Every finish line of `project` sent within `period` (wall times), oldest first.
    `get` is `requests.get`'s surface (tests pass a fake)."""
    if not token:
        return Missing("SENTRY_AUTH_TOKEN is not set")
    base = host.rstrip("/") + "/api/0/"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": USER_AGENT}
    answer = get(f"{base}organizations/{org}/projects/", headers=headers, timeout=TIMEOUT_S)
    if answer.status_code != 200:
        return Missing(f"Sentry answered {answer.status_code} to the list of projects")
    ids = {p["slug"]: str(p["id"]) for p in answer.json()}
    if project not in ids:
        return Missing(f"Sentry has no project {project}")
    rows: List[Dict[str, Any]] = []
    for page in range(MAX_PAGES):
        query = {
            "dataset": "logs", "field": FIELDS, "project": [ids[project]], "query": "event:finish",
            "sort": "timestamp", "per_page": str(PAGE), "sampling": "HIGHEST_ACCURACY",
            "start": period[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "end": period[1].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "cursor": f"0:{page * PAGE}:0",
        }
        answer = get(f"{base}organizations/{org}/events/", headers=headers, params=query, timeout=TIMEOUT_S)
        if answer.status_code != 200:
            return Missing(f"Sentry answered {answer.status_code} to page {page + 1} of the finish lines")
        data = answer.json()["data"]
        rows += data
        if len(data) < PAGE:
            return sorted((line_from_row(r) for r in rows), key=lambda x: x.at)
    return Missing(f"more than {MAX_PAGES * PAGE:,} finish lines in the run; the rest were not read")
