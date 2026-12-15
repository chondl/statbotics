"""The failure check: ``GET /v3/data/failures?since=<ISO>`` (interfaces 4).

200 when nothing is failing, else 503. Step 0 stub: the verdict is always ok
and ``main.py`` does not mount the router yet (U1 mounts it at ``/v3/data``).
"""

from dataclasses import asdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from src import failures, settings

router = APIRouter()


def _parse(since: Optional[str]) -> Optional[datetime]:
    if not since:
        return None
    return datetime.fromisoformat(since.replace("Z", "+00:00"))


@router.get("/failures")
def failure_check(since: Optional[str] = None) -> JSONResponse:
    v = failures.verdict(failures.now(), _parse(since))
    body = {
        "ok": v.ok,
        "checked": v.checked,
        "since": since,
        "release": settings.required("RELEASE_COMMIT"),
        "paused_until": v.paused_until,
        "failing": [asdict(i) for i in v.failing],
        "standing": [asdict(i) for i in v.standing],
    }
    return JSONResponse(body, status_code=200 if not v.failing else 503)
