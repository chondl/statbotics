"""The stand-in for The Blue Alliance as an HTTP service (the match-day rehearsal's design,
"How it answers"). What it answers is `timeline.answer`'s decision at the rehearsal clock's
time; this module adds the key, the ETag and 304, the waits, the list of unrecorded paths
and the health read.

- `GET /api/v3/{path}` with `X-TBA-Auth-Key` equal to the key, else 401 with TBA's body.
- A path the recording does not hold: 422 `{"stand_in": "not recorded", "path": …}`, kept in
  `GET /_stand-in/unrecorded`.
- `ETag: W/"<first 40 hex of SHA-256 of the body>"`; `If-None-Match` equal to it is 304 with
  no body. For `event/{key}/teams/simple` the ETag is the first one served for the path.
- `Cache-Control: public, max-age=61, s-maxage=61`.
- Each answer waits its drawn time; an answer drawn unanswered is held for `HOLD_S`, past
  every client's time-out (the pipeline's is 30 s), then answered 504, which no client is
  still waiting for.
- `GET /_stand-in/health`: 200 once the recordings are open, naming each (season, paths,
  fetch time, recorder), 503 before.
- Past seasons' recordings beside the main one (a past-season run's ingest): a path of a past
  recording's season is answered from it alone, as recorded at every time
  (`timeline.past_answer`); every other path, TBA's team pages among them, from the main
  recording. A past recording made from production's TBA cache (`matchday.record_past`)
  holds TBA's last 200 answer per path as JSON, not TBA's bytes, and no answer time.

How each behaviour is known; the believed ones are the first suspects when production
disagrees (calibration: `make matchday-calibrate`).

SEEN (from the real TBA, with the date and the evidence):

- Final answers byte for byte, each with its status: the recording, its fetch date in its
  manifest (the slice's in `tests/data/matchday/2026-03-21/README.md`).
- Every match of a season event of 2026 carries `post_result_time`: the recording of Mon
  2026-12-21, whose 1,572 scored matches of Sat 2026-03-21 all carry it.
- Answer times: TBA's in December, measured by the recorder (`answer_ms`), not on a match day.
- `Cache-Control: public, max-age=61, s-maxage=61`, `cf-cache-status: HIT`, a weak `etag`:
  headers read Mon 2026-12-21.
- 304 to a matching `If-None-Match`: production's run lines count `tba_304` every day.
- `teams/simple` ETag that stays when the body changes: 2026wvrox, 2026txdri1, 2026vagle2
  (backend/CLAUDE.md, "TBA ETags are NOT content fingerprints").
- `null` alliances during qualifications, HTTP 200; the whole list at once: an offseason
  event, Tue 2026-12-08 (`tests/data/tba/recordings/2026isios/`).
- The unscored match's shape (scores `-1`, `winning_alliance` `""`): 2026isios Tue 2026-12-08
  (`matches-simple-20261208T011101.json`, its last match). That answer is the simple form
  and carries `actual_time` for the match played and not yet posted, so the stand-in serves
  `actual_time` from the moment the match was played and `post_result_time` and
  `score_breakdown` null until the appearance (that the full form shows the same: believed).
- Rebuilt final rankings equal TBA's, row for row, for all 208 season events of the recording
  with rankings (checked Mon 2026-12-21; the slice's three in `test_matchday_ranks.py`); the
  sort orders read from TBA's `sort_order_info` and checked against its rows. Rankings part
  way through an event are believed: only final ones can be compared.
- Every 2026 path the recorder asks answered 200 on Mon 2026-12-21 (1,514 paths, none 404).
- 17 offseason events after March (2026aroz, 2026sunshow and others) hold 500 scored matches
  with no `post_result_time`: TBA serves them scored and never posted, so when their scores
  first showed is not in any record. The stand-in refuses to place them (`timeline.Unposted`)
  when one of those events is asked from its start, which no rehearsal of a March day does;
  a rehearsal of such a day stops naming the match rather than inventing a time.

BELIEVED:

- A score appears at TBA at its `post_result_time`, and not before.
- The edge age of each path drawn per minute from 0 to 61 s (only the header is seen).
- A weak ETag that follows the body on matches, rankings and alliances.
- The alliance time halfway between the last qualification appearance and the first playoff
  match played (with one of them only, that one; with neither, the event's start); the whole
  list at once.
- A playoff match listed at the alliance time when in the first round (an 8-alliance double
  elimination's upper sets 1 to 4; otherwise the lowest level played), else at the appearance
  of the playoff match played just before it.
- An event's matches `[]` and its rankings and alliances `null` before its start date at
  00:00 in its time zone; every qualification match listed from then.
- `predicted_time` of a match not yet shown is its recorded `actual_time`; an unscored
  match's `videos` as recorded.
- Rankings rebuilt between the first and the last qualification appearance (rules in
  `ranks.py`); a correction's wrong red score does not move them.
- A correction changes only the red score (not `winning_alliance` nor the breakdown).
- Rosters, the event list and the team list fixed through the day: the recording holds
  today's rosters, and 2027 rookies in `teams/{page}`. In a watcher run, the posting
  scenario's events post their team list and then their qualification schedule each whole
  at once, at times drawn from the seed (`timeline.Postings`).
- The 401's body: TBA's documented error text.
- Clumps, slowness and corrections: put in on purpose; the slow hour beside production's
  share of failed TBA reads (`matchday.env`).
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, Optional, Sequence, Tuple

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from matchday.recording import Recording, season_of
from matchday.stand_in import timeline
from matchday.stand_in.timeline import Disturbances
from src import clock
from src.clock import Plan

CACHE_CONTROL = "public, max-age=61, s-maxage=61"
HOLD_S = 120.0
UNAUTHORISED = {"Error": "X-TBA-Auth-Key is invalid. Please get an access key at "
                         "http://www.thebluealliance.com/account."}


class StandIn:
    """The service's state: the recordings once open, and the paths asked and not recorded.

    `opener` opens the main recording (the rehearsed season's); `past_opener` the past seasons'
    recordings, none or more, each of an earlier season than the main one and no two of one
    season. Each path has one owner: a path of a past recording's season
    (`recording.season_of`) is that recording's, every other path the main recording's; a path
    its owner does not hold is "not recorded", never looked for in another recording."""

    def __init__(self, key: str, plan: Plan, dist: Disturbances, opener: Callable[[], Recording],
                 past_opener: Callable[[], Sequence[Recording]],
                 wall: Callable[[], datetime] = clock.wall_now,
                 sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep) -> None:
        self.key = key
        self.plan = plan
        self.dist = dist
        self.opener = opener
        self.past_opener = past_opener
        self.wall = wall
        self.sleep = sleep
        self.recording: Optional[Recording] = None
        self.past: Dict[int, Recording] = {}
        self.unrecorded: Dict[str, None] = {}
        self.first_etag: Dict[str, str] = {}

    def _open_all(self) -> Tuple[Recording, Dict[int, Recording]]:
        main = self.opener()
        past: Dict[int, Recording] = {}
        for rec in self.past_opener():
            season = rec.manifest.season
            if season >= main.manifest.season:
                raise ValueError(f"a past recording of {season} beside the main recording of {main.manifest.season}:"
                                 " a past recording is of an earlier season")
            if season in past:
                raise ValueError(f"a second past recording of {season}: one recording a season")
            past[season] = rec
        return main, past

    async def open(self) -> None:
        main, past = await asyncio.get_running_loop().run_in_executor(None, self._open_all)
        self.past = past
        self.recording = main

    def answer(self, path: str, at: datetime) -> Optional[timeline.Answer]:
        """The answer of the path's one owner (the class's rule)."""
        assert self.recording is not None
        season = season_of(path)
        if season is not None and season in self.past:
            return timeline.past_answer(self.past[season], path, at, self.dist, self.recording.manifest.answer_ms)
        return timeline.answer(self.recording, path, at, self.dist)

    async def tba(self, request: Request) -> Response:
        if request.headers.get("x-tba-auth-key") != self.key:
            return JSONResponse(UNAUTHORISED, status_code=401)
        if self.recording is None:
            return JSONResponse({"stand_in": "recording not open"}, status_code=503)
        path = request.path_params["path"]
        at = clock.rehearsal_time(self.plan, self.wall())
        got = self.answer(path, at)
        if got is None:
            self.unrecorded[path] = None
            return JSONResponse({"stand_in": "not recorded", "path": path}, status_code=422)
        await self.sleep(got.wait_ms / 1000)
        if got.no_answer:
            await self.sleep(HOLD_S)
            return JSONResponse({"stand_in": "no answer drawn", "path": path}, status_code=504)
        etag = got.etag
        if path.startswith("event/") and path.endswith("/teams/simple"):
            etag = self.first_etag.setdefault(path, etag)
        headers = {"ETag": etag, "Cache-Control": CACHE_CONTROL}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(got.body, status_code=got.status, headers=headers, media_type="application/json")

    async def unrecorded_paths(self, request: Request) -> Response:
        return JSONResponse(sorted(self.unrecorded))

    async def health(self, request: Request) -> Response:
        if self.recording is None:
            return JSONResponse({"stand_in": "recording not open"}, status_code=503)
        recordings = [self.recording] + [self.past[s] for s in sorted(self.past, reverse=True)]
        return JSONResponse({"stand_in": "open", "paths": len(self.recording.paths()),
                             "fetched_at": self.recording.manifest.fetched_at,
                             "recordings": [{"season": r.manifest.season, "paths": len(r.paths()),
                                             "fetched_at": r.manifest.fetched_at, "recorder": r.manifest.recorder}
                                            for r in recordings]})


def make_app(stand_in: StandIn) -> Starlette:
    """The ASGI application of `stand_in`; the recording opens at start-up."""

    @asynccontextmanager
    async def opened(app: Starlette) -> AsyncIterator[None]:
        await stand_in.open()
        yield

    return Starlette(
        routes=[
            Route("/api/v3/{path:path}", stand_in.tba),
            Route("/_stand-in/unrecorded", stand_in.unrecorded_paths),
            Route("/_stand-in/health", stand_in.health),
        ],
        lifespan=opened,
    )
