import platform
import re
import traceback
from typing import Any, Callable, Dict, Optional

from dotenv import load_dotenv  # type: ignore

from fastapi import APIRouter, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic.version import version_short
from pyinstrument import Profiler
from starlette.datastructures import Headers, MutableHeaders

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
from src.failures.route import router as failure_router
from src.site.router import router as site_router

"""
SETUP
"""

# Every error the server records or does not catch goes to Sentry (F13.1);
# nothing is sent when SENTRY_DSN is empty (local runs and tests).
sentry.init()

# The API reference's heading text (item 2). The API needs no key; the
# API page gives its rate limit and explains how to use it.
API_DESCRIPTION = (
    "The Statbotics API, served by the Popcorn Penguins mirror of Statbotics. "
    "No key is needed. There is a rate limit, which the API page describes. "
    "Fetch a whole event at once "
    "with /v3/team_events?event=<key>&limit=1000 and "
    "/v3/matches?event=<key>&limit=1000, and keep a copy of what you fetched. "
    "More: statbotics.popcornpenguins.com/docs/api"
)


# What the API answers stays the same bytes across releases of FastAPI and Starlette
# (tests/test_api_answers_recorded.py, test_synthetic_answers_recorded.py,
# test_api_docs_copy.py, test_cors_vectors.py). Where a newer one answers otherwise, the
# answer is made here: `Api`, `OpenCors`, `refuse_invalid_parameter`.


class Api(FastAPI):
    def openapi(self) -> Dict[str, Any]:
        """FastAPI's description, without two properties of ``ValidationError`` that
        its later releases name."""
        if not self.openapi_schema:
            properties = super().openapi()["components"]["schemas"]["ValidationError"]["properties"]
            del properties["input"], properties["ctx"]
        return super().openapi()

    def setup(self) -> None:
        """FastAPI's routes for the description and its two pages, the pages without the
        viewport line and the ReDoc address that its later releases write."""
        super().setup()

        async def docs(request: Request) -> HTMLResponse:
            page = get_swagger_ui_html(
                openapi_url="/openapi.json",
                title=f"{self.title} - Swagger UI",
                oauth2_redirect_url="/docs/oauth2-redirect",
            )
            viewport = b'    <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            return HTMLResponse(bytes(page.body).replace(viewport, b""))

        async def redoc(request: Request) -> HTMLResponse:
            return get_redoc_html(
                openapi_url="/openapi.json",
                title=f"{self.title} - ReDoc",
                redoc_js_url="https://cdn.jsdelivr.net/npm/redoc@next/bundles/redoc.standalone.js",
            )

        async def oauth2_redirect(request: Request) -> HTMLResponse:
            return get_swagger_ui_oauth2_redirect_html()

        self.add_route("/docs", docs, include_in_schema=False)
        self.add_route("/docs/oauth2-redirect", oauth2_redirect, include_in_schema=False)
        self.add_route("/redoc", redoc, include_in_schema=False)


app = Api(
    title="Statbotics REST API",
    description=API_DESCRIPTION,
    version="3.0.0",
    docs_url=None,  # `Api.setup` makes the two pages
    redoc_url=None,
    # Named, so that FastAPI renders an answer with Python's json (1e-05), as the API
    # always has, and not with pydantic's own encoder, its default since 0.130 (0.00001).
    default_response_class=JSONResponse,
)


class OpenCors(CORSMiddleware):
    """Any origin, answered ``*`` unless the request carries a cookie, which needs its
    origin named. Starlette's later releases name the origin in every answer."""

    async def send(self, message: Any, send: Any, request_headers: Headers) -> None:
        if message["type"] == "http.response.start" and "cookie" not in request_headers:
            message.setdefault("headers", [])
            MutableHeaders(scope=message).update(self.simple_headers)
            await send(message)
        else:
            await super().send(message, send, request_headers)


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
    OpenCors,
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
        "FAILURES": failures.public_record(),
        "PROD": PROD,
        "PYTHON_VERSION": platform.python_version(),
    }


@app.exception_handler(RequestValidationError)
async def refuse_invalid_parameter(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's own 422, each error with the address of pydantic's page about it, which
    FastAPI's later releases leave out."""
    page = f"https://errors.pydantic.dev/{version_short()}/v/"
    errors = [{**e, "url": page + e["type"]} for e in jsonable_encoder(exc.errors())]
    return JSONResponse({"detail": errors}, status_code=422)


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
app.include_router(failure_router, prefix="/v3/data", include_in_schema=False)
app.include_router(api_router, prefix="/v3")
app.include_router(data_data_router, prefix="/v3/data", include_in_schema=False)
app.include_router(data_site_router, prefix="/v3/site", include_in_schema=False)
app.include_router(site_router, prefix="/v3/site", include_in_schema=False)
