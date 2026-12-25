import platform
import re
import traceback
from typing import Any, Callable, Dict, Optional

from dotenv import load_dotenv  # type: ignore

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pyinstrument import Profiler

load_dotenv()

# flake8: noqa E402
from src import failures, settings
from src.api.router import router as api_router
from src.constants import HIST_EPOCH, PROD
from src.db_duckdb.main import InvalidMetric
from src.data.router import (
    data_router as data_data_router,
    site_router as data_site_router,
)
from src.failures import api_lines, sentry
from src.site.router import router as site_router

"""
SETUP
"""

# Every error the server records or does not catch goes to Sentry (F13.1);
# nothing is sent when SENTRY_DSN is empty (local runs and tests).
sentry.init()

# The API reference's heading text (item 2). The API needs no key and has no
# rate limit; the API page explains how to use it.
API_DESCRIPTION = (
    "The Statbotics API, served by the Popcorn Penguins mirror of Statbotics. "
    "No key is needed and there is no rate limit. Fetch a whole event at once "
    "with /v3/team_events?event=<key>&limit=1000 and "
    "/v3/matches?event=<key>&limit=1000, and keep a copy of what you fetched. "
    "More: statbotics.popcornpenguins.com/docs/api"
)

app = FastAPI(
    title="Statbotics REST API",
    description=API_DESCRIPTION,
    version="3.0.0",
)

class RunTrigger:
    """What started a request, for the run lines of the runs it enters
    (failures.TRIGGER): the server calling itself, Cloud Scheduler, or any
    other caller. Plain ASGI, so the value reaches the threadpool that runs
    the pipeline routes (anyio copies the context into the worker)."""

    def __init__(self, app: Any) -> None:
        self.inner = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        token = failures.TRIGGER.set(failures.trigger_of(headers))
        try:
            await self.inner(scope, receive, send)
        finally:
            failures.TRIGGER.reset(token)


app.add_middleware(RunTrigger)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


if not PROD:

    @app.middleware("http")
    async def profile_request(request: Request, call_next: Callable[[Any], Any]):
        profiling = request.query_params.get("profile", False)
        if profiling:
            profiler = Profiler(interval=0.001, async_mode="enabled")
            profiler.start()
            await call_next(request)
            profiler.stop()
            return HTMLResponse(profiler.output_html())
        else:
            return await call_next(request)


# Added last, so it is the outermost of the app's middleware: every request's
# time and answer, counted for the API latency lines (src/failures/api_lines.py).
app.add_middleware(api_lines.ApiLatency)


@app.on_event("startup")
async def start_api_lines() -> None:
    """The event loop's heartbeat and the stall watchdog."""
    api_lines.start()


@app.on_event("shutdown")
async def stop_api_lines() -> None:
    """A clean shutdown sends the open interval's summary lines."""
    await api_lines.shutdown()


router = APIRouter()


@router.get("/")
async def read_root():
    return {"Hello": "World"}


def hist_epoch_next_min(hist_epochs: Optional[Dict[str, int]]) -> Optional[int]:
    """The smallest global HIST_EPOCH a future bump must use: above every
    year epoch (the year epoch is a max, so a year at or above the new
    HIST_EPOCH keeps serving its older render) and above the deployed
    HIST_EPOCH. None when the manifest is unreadable."""
    if hist_epochs is None:
        return None
    return max([HIST_EPOCH, *hist_epochs.values()]) + 1


def _read_hist_epochs() -> Dict[str, int]:
    """The manifest's year epochs; {} when there is no manifest. A manifest
    that cannot be read raises, so /info answers 500 and the error reaches
    Sentry instead of a null."""
    from src.google import storage as gcs_storage

    manifest = gcs_storage.read_manifest()
    return dict(manifest.hist_epochs) if manifest is not None else {}


_ERROR_TYPE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


def public_trailing_status(status: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """``trailing/status.json`` as /info shows it: its ``error`` cut to the
    error's type name. The cycle writes only the type, but a status written
    by an earlier release holds the error's text, which can name a storage
    host (F4.3)."""
    if status is None or not isinstance(status.get("error"), str):
        return status
    match = _ERROR_TYPE.match(status["error"])
    return dict(status, error=match.group(0) if match else "[removed]")


@router.get("/info")
def get_info():
    """The server's own facts, at its own address. The failure record (each judged source's
    record), the switch record and the grant's calendar are the API Worker's `/info` at the API
    addresses (api-worker/src/failure_check/), as is the failure check."""
    from src.data import trailing
    from src.google import storage as gcs_storage
    from src.google import trailing_publish

    hist_epochs = _read_hist_epochs()

    return {
        "RELEASE_COMMIT": settings.required("RELEASE_COMMIT"),
        "TRAILING_YEAR": trailing.trailing_year(),
        "TRAILING_WINDOW_OPEN": trailing.trailing_window_open(),
        "TRAILING_STATUS": public_trailing_status(trailing_publish.read_trailing_status()),
        "HIST_EPOCHS": hist_epochs,
        "HIST_EPOCH_NEXT_MIN": hist_epoch_next_min(hist_epochs),
        "MANIFEST_CONFLICTS": gcs_storage.manifest_conflicts,
        "PROD": PROD,
        "PYTHON_VERSION": platform.python_version(),
    }


@app.exception_handler(InvalidMetric)
async def refuse_invalid_metric(request: Request, exc: InvalidMetric) -> JSONResponse:
    """A sort by a metric that is no column of the table is the caller's
    error: 400 naming it, and nothing at Sentry. Client errors stay countable
    in the API latency lines' ``count_4xx``."""
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(settings.WatcherWrites)
async def refuse_watcher_writes(request: Request, exc: settings.WatcherWrites) -> JSONResponse:
    """A writing entry point refused because the watcher writes production's data
    (``settings.refuse_when_watcher_writes``; ``tests/data/watcher_writes_contract.json``):
    409 with the contract's body, and nothing at Sentry. Under ``DATA_WRITER=tick`` nothing
    raises it."""
    return JSONResponse({"detail": "the watcher writes production's data", "code": "watcher-writes"}, status_code=409)


def route_pattern(request: Request) -> str:
    """The pattern of the route that took the request (``/v3/team_year/{team}/{year}``),
    or its path when no route matched."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


@app.exception_handler(Exception)
async def report_route_error(request: Request, exc: Exception) -> JSONResponse:
    """An exception in a request is the server's error: it goes to Sentry
    (capped per distinct error a day, F13.2) and the caller gets a 500. A
    request for something absent or asked wrongly never reaches here: routes
    answer it 4xx (``HTTPException``, FastAPI's 422, ``refuse_invalid_metric``).
    The traceback stays in the server's log: Starlette logs the exception
    after this answer."""
    # One issue per route pattern and cause (the error's type and the function that raised
    # it, not its line, which moves between releases), whatever the address; the event's
    # request keeps the address's path and query string (F13.3).
    pattern = route_pattern(request)
    # A middleware of Starlette's `@app.middleware` kind (the local profiler) hands the
    # route's exception on inside a group of one: the cause is the one inside.
    while isinstance(exc, BaseExceptionGroup) and len(exc.exceptions) == 1:
        exc = exc.exceptions[0]  # type: ignore[assignment]
    frames = traceback.extract_tb(exc.__traceback__)
    sentry.route_error(
        exc,
        title=f"API request failed: {pattern}",
        part="server",
        subject=pattern,
        request_url=str(request.url),
        fingerprint=["api-request", pattern, type(exc).__name__, frames[-1].name if frames else ""],
    )
    return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


app.include_router(router, include_in_schema=False)
app.include_router(api_router, prefix="/v3")
app.include_router(data_data_router, prefix="/v3/data", include_in_schema=False)
app.include_router(data_site_router, prefix="/v3/site", include_in_schema=False)
app.include_router(site_router, prefix="/v3/site", include_in_schema=False)
