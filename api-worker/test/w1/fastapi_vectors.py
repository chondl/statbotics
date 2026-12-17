"""Records how the server's FastAPI app reads each request form of `fastapi_forms.txt`.

For every request line it writes the status, content type and body the server answers,
and, when a route's handler was reached, the arguments FastAPI handed it (the `*_cached`
readers of `src/api/*.py` and the readers of `src/site/match.py` are stood in for, so no
table is read). `params.test.ts` holds the API Worker to these vectors.

Run from the repository root (reaches nothing outside the machine):

    uv run --directory backend --no-project --python 3.11 \
        --with-requirements requirements.txt --with httpx==0.24.1 \
        python ../api-worker/test/w1/fastapi_vectors.py

It writes `api-worker/test/w1/fastapi_vectors.json`.
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from src.api import event, match, team, team_event, team_year, year  # noqa: E402
from src.site import match as site_match  # noqa: E402

CALLS: List[Dict[str, Any]] = []

SINGLE = {
    (year, "get_year_cached"),
    (team, "get_team_cached"),
    (team_year, "get_team_year_cached"),
    (event, "get_event_cached"),
    (team_event, "get_team_event_cached"),
    (match, "get_match_cached"),
}
LISTS = {
    (year, "get_years_cached"),
    (team, "get_teams_cached"),
    (team_year, "get_team_years_cached"),
    (event, "get_events_cached"),
    (team_event, "get_team_events_cached"),
    (match, "get_matches_cached"),
}


def _recorder(name: str, answer: Any):
    async def record(**kwargs: Any) -> Any:
        CALLS.append({"reader": name, "args": kwargs})
        return answer

    return record


def _sync_recorder(name: str, answer: Any):
    def record(*args: Any, **kwargs: Any) -> Any:
        CALLS.append({"reader": name, "args": kwargs, "positional": list(args)})
        return answer

    return record


for module, name in SINGLE:
    setattr(module, name, _recorder(name, None))
for module, name in LISTS:
    setattr(module, name, _recorder(name, []))
site_match.get_upcoming_matches = _sync_recorder("get_upcoming_matches", [])
site_match.get_events = _sync_recorder("get_events", [])
site_match.get_completed_matches = _sync_recorder("get_completed_matches", [])
site_match.filtered_answer = lambda year, scope, *rest: (
    CALLS.append({"reader": "filtered_answer", "args": {"year": year, **scope.__dict__}}) or {}
)


def main_() -> None:
    client = TestClient(main.app, raise_server_exceptions=False)
    out = []
    for raw in (HERE / "fastapi_forms.txt").read_text().splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        method, _, rest = raw.partition(" ")
        target, _, header_text = rest.partition(" ")
        headers = dict(h.split(":", 1) for h in header_text.split("|") if h) if header_text else {}
        CALLS.clear()
        r = client.request(method, target, headers=headers, follow_redirects=False)
        keep = {
            k: v
            for k, v in r.headers.items()
            if k in ("content-type", "location", "allow", "access-control-allow-origin",
                     "access-control-allow-methods", "access-control-allow-headers",
                     "access-control-allow-credentials", "access-control-max-age", "vary")
        }
        out.append(
            {
                "method": method,
                "request": target,
                "headers": headers,
                "status": r.status_code,
                "response_headers": keep,
                "body": r.text,
                "calls": [c for c in CALLS if c["reader"] != "get_events"],
            }
        )
    (HERE / "fastapi_vectors.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"fastapi_vectors.json: {len(out)} requests")


if __name__ == "__main__":
    main_()
