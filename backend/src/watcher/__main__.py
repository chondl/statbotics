"""The watcher's entry points.

  python -m src.watcher            the cycle loop (a container, or the plain process)
  python -m src.watcher --nightly  the nightly pass

The loop: the calls' server on port 8080, the right's renewal and the upload process
(`uploads.py`), then, inside the day's run of the source
``watcher`` (a run a day: start, progress, finish), the rebuild and the cycles, a cycle
starting ``WATCHER_CYCLE_S`` after the one before began, or when it ends if later. It
ends on ``POST /stop``, when the write right is lost, or (a watcher started on a day
without play) once the paths it was started for are seen and written; it then finishes
its writes and exits.
"""

import argparse
import sys
import threading
import time
from typing import Any, List, Optional

import src.constants as constants
from src import clock, failures, settings
from src.failures import sentry
from src.watcher import asking, nightly, season  # noqa: F401
from src.watcher.answers import Answers
from src.watcher.config import GRANT_NONE, PORT, Settings
from src.watcher.files import Files
from src.watcher.grant import Alone, Grant
from src.watcher.past import Past
from src.watcher.rows import HolderClient, Rows
from src.watcher.server import Calls, serve
from src.watcher.uploads import Uploads
from src.watcher.watcher import Watcher


def build(s: Settings, store: Any, instance: str) -> Watcher:
    grant = Alone() if s.grant == GRANT_NONE else Grant(instance, lease_s=s.lease_s)
    data_url = None if s.grant == GRANT_NONE else settings.required("WATCHER_DATA_URL")
    client = HolderClient(
        settings.required("ROW_STORE_URL"),
        settings.required("ROW_STORE_TOKEN"),
        grant.holder,
    )
    return Watcher(
        s,
        answers=Answers(),
        grant=grant,
        rows=Rows(client, s.row_batch_rows, s.row_pause_s),
        files=Files(store, grant, data_url, Uploads(s.upload_workers, separate=True)),
        store=store,
        past=lambda: Past.read(store),
        compute=season.compute_season,
        load_teams=season.load_teams,
        team_pages=season.team_pages,
    )


def watch_day(w: Watcher) -> bool:
    now_ms = clock.now_ms()
    return any(asking.is_watch_day(w._events(y), now_ms) for y in w.years())


# The process's exit status when it stopped because a conditional write met a version it did
# not write (`Watcher.lost`, the failure `watcher-lease-lost`): not 0, so the starter judges the
# end unclean and its next watcher reads the records again (`grant.ts` `let_go` sets
# `pending.resync`, which `keepWatcher` starts a watcher for, play or none). A clean 0 left
# production with no writer on a day without play (the review of pull request 214, H2).
LOST_EXIT = 3


def exit_status(w: Watcher) -> int:
    """0 for a watcher that stopped by itself or was asked to; LOST_EXIT for one that lost."""
    return LOST_EXIT if w.lost() else 0


def loop(w: Watcher, calls: Calls, s: Settings, wait: Any, monotonic: Any = time.monotonic) -> None:
    """The rebuild, then cycles until the watcher stops; each UTC day its own run."""
    first = True
    w.start()
    while not w.stopping:
        day = clock.wall_now().date()
        with failures.run("watcher", long=True) as run:
            w.run = run
            if first:
                w.rebuild()
                first = False
            while not w.stopping and clock.wall_now().date() == day:
                began = monotonic()
                w.cycle()
                calls.run_waiting()
                if w.lost() or (s.grant != GRANT_NONE and w.done(watch_day(w))):
                    w.stop()
                wait(max(0.0, s.cycle_s - (monotonic() - began)))
            # The day's writes finish inside the day's run, which records what they did.
            w.drain()
            if w.stopping:
                calls.run_waiting()
                # Frozen after the last writes, before the right is given up: what the nightly
                # pass compares on a night with no watcher running.
                w.finish()
                w.keeper.stop()
                w.grant.release()
    w.keeper.stop()
    w.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.watcher")
    parser.add_argument("--nightly", action="store_true", help="run the nightly pass")
    parser.add_argument("--instance", default=None, help="this instance's id, as the grant named it")
    args = parser.parse_args(argv)
    sentry.init()
    settings.refuse_outside_the_rehearsal()
    from src.watcher import store  # unit 3's store over the private bucket in R2

    if args.nightly:
        nightly.run_pass(store, constants.CURR_YEAR, clock.now())
        return 0
    s = Settings.from_environment()
    instance = args.instance or settings.required("WATCHER_INSTANCE")
    w = build(s, store, instance)
    calls = Calls()
    serve(w, calls, PORT)
    stop = threading.Event()
    loop(w, calls, s, stop.wait)
    return exit_status(w)


if __name__ == "__main__":
    sys.exit(main())
