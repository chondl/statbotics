"""The failure check: ``GET /v3/data/failures?since=<ISO>`` (interfaces 4).

200 when nothing is failing, else 503, with each failing and standing item.
A plain ``def`` handler: FastAPI runs it in its threadpool, so it answers while
a pipeline holds ``PIPELINE_LOCK`` (F4.9). It sends one Sentry error for each
``{source}:{reason}`` newly failing (``failures.alert``). The answer holds
only sources, reasons, kinds, subjects and times (F4.3).
"""

from dataclasses import asdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from src import failures, settings

router = APIRouter()


def _parse(since: Optional[str]) -> Optional[datetime]:
    if not since:
        return None
    try:
        return failures.parse_iso(since)
    except ValueError as e:
        raise HTTPException(400, "since must be YYYY-MM-DDTHH:MM:SSZ") from e


@router.get("/failures")
def failure_check(since: Optional[str] = None) -> JSONResponse:
    v = failures.verdict(failures.now(), _parse(since))
    failures.alert(v)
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
