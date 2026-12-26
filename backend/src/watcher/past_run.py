"""A past-season run: one past season recomputed from TBA in a container of its own (the
watcher-in-production design, "Past-season runs write only their own keys"; its details,
"Past-season runs"; the plan, interface 6).

  python -m src.watcher.past_run --year Y [--close] [--rows-only]

The grant starts it as instance ``past-{Y}-{serial}`` (``WATCHER_INSTANCE``), one at a
time, with a watcher's container settings. It holds no write right and writes only keys no
other writer touches, so nothing a reader of production uses changes until the watcher
installs its result:

1. TBA asked serially (one request in flight, as the daily sweep asks) for every path the
   season's ingest reads: TBA's team list, the season's events and districts, each event's
   paths and each district's team list. A path TBA does not answer stops the run: a season
   computed from fewer answers would be a smaller season.
2. The season computed with the tick's own steps (`season.compute_season`), its EPA seed the
   four seasons before it from the past seasons' copy (`past.Past.seed`).
3. Its files rendered as the tick renders a past season (`storage.render_site_blobs`) and
   compared, byte for byte, with the files under the season's year epoch ``e`` (the index
   header's ``hist_epochs`` and ``hist_epoch``, and ``HIST_EPOCH``), as
   `year_epoch.publish_past_year` decides: every one the same is ``unchanged``; none there
   (a season never published under its epoch, as the trailing season at its window close)
   is ``gap_filled``, every file written under ``e``, a name no index resolves for the
   season while its entries stand; any other difference writes every file under ``e + 1``
   (``advanced``), a name no index gives until the watcher installs the result. R2 only.
4. Its record files and Events order files, fixed-name files of a past season, at their
   addresses; with ``--close`` the Events order files go under the run's own prefix
   instead, for the watcher to write settled after the index write that retires the season
   (as window close does). Then, under ``watcher/past_runs/{Y}-{serial}/`` in the private
   bucket: the season's tables, its stored answers (each path's ETag and body digest), its
   record summary and ``part.json`` (the epoch, the outcome, the teams with a team event).
   The season's health checks run over its objects, recorded in the run.
5. ``POST /past-done {"year", "serial", "epoch", "close", "rows": true}`` to the grant.

``--rows-only`` skips steps 1 to 4 and reports ``rows: "whole"`` with the season's epoch
unchanged: the watcher sends every row of the season from its stored tables (the fill).

Lines: ``PAST <year> <serial> unchanged|gap_filled|advanced epoch=<e>`` and ``PAST <year> <serial> done
rows=true|whole``. The run is recorded in the source ``past-season-run``; an exception
leaves the process non-zero having sent no result, which the grant records as
``past-run-ended``.

Icons: step 4 also writes the season's icon files and sheets from a full fetch of its
avatars (``nightly.icons``, its state under ``watcher/avatars/`` in the private bucket), as
the reprocess job does; they are fixed-name files no index names. Over the rehearsal's
stand-in (``nightly.recorded_match_day``) they are left out, as the nightly pass leaves them
out there: no recording holds team media.
"""

import argparse
import json
import re
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

import src.constants as constants
import src.tba.main as tba_main
from src import clock, failures
from src.constants import HIST_EPOCH
from src.data import trailing
from src.data.locations import FIRST_PLACES_YEAR
from src.google import parquet, site_store, storage
from src.google.publish import historical_key
from src.site import events_order_publish, records_files, records_publish
from src.watcher import asking, season
from src.watcher.answers import Answers, get
from src.watcher.asking import Ask
from src.watcher.config import STARTER_URL
from src.watcher.past import Past

SOURCE = "past-season-run"
TIMEOUT_S = 30.0
INSTANCE = re.compile(r"past-(\d{4})-([1-9]\d*)")
UNCHANGED = "unchanged"
GAP_FILLED = "gap_filled"
ADVANCED = "advanced"


class NotThisRun(Exception):
    """The instance name is not a past-season run of this season."""


class ResultRefused(Exception):
    """The grant answered the result with something other than 200."""


class Unanswered(Exception):
    """TBA did not answer a path the season's ingest reads."""


def prefix(year: int, serial: int) -> str:
    """The run's own keys in the private bucket."""
    return f"watcher/past_runs/{year}-{serial}/"


def instance_serial(instance: str, year: int) -> int:
    """The serial of the grant's past-season start, from the instance name it gave."""
    m = INSTANCE.fullmatch(instance)
    if m is None or int(m.group(1)) != year:
        raise NotThisRun(f"instance {instance} is not a past-season run of {year}")
    return int(m.group(2))


def epoch_of(header: Dict[str, Any], year: int) -> int:
    """The season's year epoch by the index header (`year_path.effective_hist_epoch`'s rule),
    never below the code's ``HIST_EPOCH``."""
    return max(int(header.get("hist_epochs", {}).get(str(year), 0)), int(header.get("hist_epoch", 1)), HIST_EPOCH)


def report(year: int, serial: int, epoch: int, close: bool, rows: Any, post: Optional[Callable[..., Any]] = None) -> None:
    """The result to the grant, ``POST /past-done``; anything but 200 is raised."""
    body = {"year": year, "serial": serial, "epoch": epoch, "close": close, "rows": rows}
    status, answer = (post or _post)("/past-done", body)
    if status != 200:
        raise ResultRefused(f"POST /past-done answered {status}: {answer}")


def _post(path: str, body: Dict[str, Any]) -> Tuple[int, Any]:
    response = requests.post(STARTER_URL + path, json=body, timeout=TIMEOUT_S)
    return response.status_code, (response.json() if response.content else {})


class SerialAnswers(Answers):
    """TBA asked one path at a time; a path not answered raises."""

    def ask(self, asks: List[Ask], now_ms: int) -> List[str]:
        changed: List[str] = []
        for a in asks:
            got = tba_main.answered(lambda a=a: get(a.path, self._etag(a)))
            if isinstance(got, tba_main.Unanswered):
                raise Unanswered(f"TBA did not answer {a.path}")
            self.asked_ms[a.path] = now_ms
            if self.take(a.path, got, now_ms):
                changed.append(a.path)
        return changed


def ask_season(year: int, now_ms: int) -> Answers:
    """Every path the season's ingest reads, as the watcher's rebuild asks them."""
    answers = SerialAnswers()
    answers.ask([Ask(p, False) for p in season.team_pages()], now_ms)
    answers.ask([Ask(asking.events_path(year), False), Ask(asking.districts_path(year), False)], now_ms)
    events = answers.data(asking.events_path(year))
    answers.ask(asking.every_path([e for e in events or [] if isinstance(e, dict) and "key" in e]), now_ms)
    answers.ask(asking.district_team_asks(answers.data(asking.districts_path(year))), now_ms)
    return answers


def stored_answers(year: int, answers: Answers) -> bytes:
    """Each of the season's own paths with its ETag and answer digest, as the nightly pass's
    recheck reads them (`sweep.answers_body`, `sweep.answer_digest`), for its conditional
    asks. A path of the season is one the TBA cache keeps in the season's archive
    (`cache.archive_for`), as the adoption seeds the stored answers: TBA's team list, which the
    run asks too and which changes all year, is no path of the season, or every season once
    run would be queued again at each visit of the recheck."""
    from src.tba.cache import archive_for
    from src.watcher import sweep

    paths = {
        p: (h.etag, sweep.answer_digest(h.data)) for p, h in answers.held.items() if archive_for(p) == str(year)
    }
    return sweep.answers_body(year, paths)


def _write(store: Any, key: str, body: bytes) -> None:
    """One of the run's own keys, over the copy a crashed earlier run of the same serial left."""
    got = store.read(key)
    if got is not None and got.body == body:
        return
    store.write(key, body, None if got is None else got.etag)


def _fixed(path: str, data: bytes, cache: str) -> None:
    """A past season's fixed-name file at its address, unless it already holds these bytes."""
    if site_store.mirror_get(path) != data:
        site_store.mirror_put(path, data, cache)


def run(year: int, serial: int, close: bool, store: Any, icons_fetch: Any = None) -> Dict[str, Any]:
    """Steps 1 to 4; the result to report (``rows: true``). ``icons_fetch``: the avatars'
    reader (`nightly.icons`), TBA's by default."""
    if year >= constants.CURR_YEAR or trailing.is_live_year(year):
        raise NotThisRun(f"{year} is a live season")
    past = Past.read(store)
    e = epoch_of(past.index_header, year)
    answers = ask_season(year, clock.now_ms())
    seed = past.seed(year, {})
    teams, objs = season.compute_season(year, answers, season.load_teams(answers), seed)

    rendered = storage.render_site_blobs(year, objs, teams)
    held = {p: site_store.mirror_get(historical_key(e, p)) for p in rendered}
    if rendered and all(held[p] is None for p in rendered):
        outcome, epoch = GAP_FILLED, e
    elif any(held[p] != d for p, d in rendered.items()):
        outcome, epoch = ADVANCED, e + 1
    else:
        outcome, epoch = UNCHANGED, e
    failures.count("files_built", len(rendered))
    if outcome != UNCHANGED:
        for path, data in rendered.items():
            site_store.mirror_put(historical_key(epoch, path), data, site_store.IMMUTABLE_CACHE)
        failures.count("files_written", len(rendered))
        failures.count("bytes_written", sum(len(d) for d in rendered.values()))
    print(f"PAST {year} {serial} {outcome} epoch={epoch}")

    own = prefix(year, serial)
    built = records_files.season_files(objs, False, seed)
    summary = storage.compress(built.pop(records_files.summary_key(year)))
    for path, data in built.items():
        _fixed(path, storage.compress(data), records_publish.RECORDS_CACHE)
    order = {events_order_publish.team_to_events_path(year): events_order_publish.team_to_events_file(objs, False)}
    if year >= FIRST_PLACES_YEAR:
        order[events_order_publish.event_places_path(year)] = events_order_publish.event_places_file(objs, False)
    for path, data in order.items():
        if close:
            # Written settled by the watcher after the index write that retires the season.
            _write(store, own + "fixed/" + path, storage.compress(data))
        else:
            _fixed(path, storage.compress(data), events_order_publish.EVENTS_ORDER_CACHE)

    tables = []
    for logical, data in parquet.build_parquet(year, objs, teams).uploads.items():
        name = logical.rsplit("/", 1)[-1]
        _write(store, own + "tables/" + name, data)
        tables.append(name)
    _write(store, own + "answers.json", stored_answers(year, answers))
    _write(store, own + "records", summary)
    part = {
        "schema": 1, "year": year, "serial": serial, "epoch": epoch, "outcome": outcome, "close": close,
        "tables": sorted(tables), "fixed": sorted(order) if close else [],
        "team_event_teams": sorted({te.team for te in objs[3].values()}),
    }
    _write(store, own + "part.json", json.dumps(part, sort_keys=True).encode("utf-8"))

    # The season's icon files and sheets from a full fetch of its avatars, as the reprocess
    # job writes them (`avatars.write_past_icons`), the state in the private bucket as the
    # nightly pass keeps it; fixed-name files no index names, so they need no install.
    from src.watcher import nightly

    if nightly.recorded_match_day():
        # The rehearsal's stand-in: no recording holds team media (a past season's is made from
        # the TBA cache archive, which keeps the ingest's paths alone), so the icons are left
        # out, as the nightly pass leaves them out there; production's TBA always runs them.
        print(f"PAST RUN {year} left_out=icons (TBA is a recording)")
    else:
        nightly.icons(store, {year: objs}, clock.now().date().isoformat(), fetch=icons_fetch, full=True)

    from src.data.invariants import run_invariants

    run_invariants(objs, year)
    return {"year": year, "serial": serial, "epoch": epoch, "close": close, "rows": True}


def rows_only(year: int, serial: int, store: Any) -> Dict[str, Any]:
    """The result of a ``--rows-only`` run: the season's epoch unchanged, every row sent."""
    if year >= constants.CURR_YEAR or trailing.is_live_year(year):
        raise NotThisRun(f"{year} is a live season")
    return {"year": year, "serial": serial, "epoch": epoch_of(Past.read(store).index_header, year), "close": False, "rows": "whole"}


def main(argv: Optional[List[str]] = None) -> int:
    from src import settings
    from src.failures import sentry
    from src.watcher import store

    parser = argparse.ArgumentParser(prog="python -m src.watcher.past_run")
    parser.add_argument("--year", type=int, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--close", action="store_true", help="retire the trailing season at its window's end")
    group.add_argument("--rows-only", action="store_true", help="send every row of the season, nothing recomputed")
    args = parser.parse_args(argv)
    sentry.init()
    settings.refuse_outside_the_rehearsal()
    serial = instance_serial(settings.required("WATCHER_INSTANCE"), args.year)
    with failures.run(SOURCE, long=True, season=args.year):
        result = rows_only(args.year, serial, store) if args.rows_only else run(args.year, serial, args.close, store)
        report(**result)
    print(f"PAST {args.year} {serial} done rows={'whole' if result['rows'] == 'whole' else 'true'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
