"""The client load of the match-day rehearsal (the design, "The client load").

Four kinds of request go to the rehearsal address, each kind with its own clients, so the
rehearsal Worker's limits (4 in flight and 600 a minute per client, a client being its
address and user agent) count them as real clients are counted. All the conductor's
requests leave from one address, so the user agent alone tells its clients apart:

  statbotics-matchday/1 kind=<kind> c=<client>

The planned kinds (`recorded`, `written`, `burst`) are lists of `Send`, made before the run
by pure functions of their inputs; the score watches (`watch`) decide each next poll from
the last answer.
"""
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from matchday.observations import KINDS
from matchday.traffic import template_of

AGENT = "statbotics-matchday/1"
# What Cloud Scheduler's requests carry; the pipeline reads a trigger of `scheduler` from it
# (`src.failures.trigger_of`).
SCHEDULER_AGENT = "Google-Cloud-Scheduler"

# The API Worker's list routes (`api-worker/src/routes.ts`, kind "list"): a request of one of
# them with `limit=1000` (its last value) is `bulk`, any other `ordinary`
# (`api-worker/src/request_class.ts`, `sizeOf`).
LIST_TEMPLATES = ("/v3/years", "/v3/teams", "/v3/team_years", "/v3/events", "/v3/team_events", "/v3/matches")
BULK_LIMIT = "1000"


@dataclass(frozen=True, order=True)
class Send:
    """One planned request: at the wall time `at_s` (seconds since the epoch), `method` on
    `path` (with its query) as the client `client` of the kind `kind`."""

    at_s: float
    kind: str
    client: str
    path: str
    method: str = "GET"


def iso(s: float) -> str:
    """A wall or rehearsal time in seconds as the observations write it: UTC, ending in Z,
    milliseconds kept."""
    t = datetime.fromtimestamp(s, timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def user_agent(kind: str, client: str) -> str:
    """The rehearsal's user agent for a request of `kind` sent as `client`. A tick also
    carries Cloud Scheduler's, first, so the pipeline sees what production's scheduler
    sends."""
    if kind not in KINDS:
        raise ValueError(f"load: no kind {kind!r}; the kinds are {KINDS}")
    agent = f"{AGENT} kind={kind} c={client}"
    return f"{SCHEDULER_AGENT} {agent}" if kind == "tick" else agent


def size_of(path: str) -> str:
    """`bulk` or `ordinary`, as the API Worker classes the request."""
    split = urllib.parse.urlsplit(path)
    template = template_of(split.path)
    if template not in LIST_TEMPLATES:
        return "ordinary"
    limit: Optional[str] = None
    for k, v in urllib.parse.parse_qsl(split.query, keep_blank_values=True):
        if k == "limit":
            limit = v
    return "bulk" if limit == BULK_LIMIT else "ordinary"
