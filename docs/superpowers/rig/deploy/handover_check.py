#!/usr/bin/env python3
"""The ship's step handover-check (the watcher-in-production design, "Every ship after the switch
hands the write right over"; its details, "From watcher to watcher"; the plan's unit 2).
Standard library only.

    handover_check.py --bucket B --release SHA [--bound-s 600] [--read-s 15]

Read by the switch record (writer_state.py):

- a settled `watcher`: the step waits until the grant's calendar (`watcher/calendar.json` in the
  private bucket, written at each alarm) names this release's watcher ready with no handover open
  (`handing_over_from` null), or names no watcher (a day without play: the next watcher started
  runs this release). A handover begins only when none is open (watcher-starter/src/grant.ts), so
  the wait has two bounds of HANDOVER_CHECK_S each: until the calendar first names this release's
  watcher (behind an open handover of an earlier ship, `waiting behind <release>`, or before the
  grant has seen the deploy), then from that moment until it is ready.
- a settled `tick`: no production starter may exist (watcher_deploy.present); nothing waits.
- a record in progress: refused (writer-switch would have failed first).

It prints `handover-check: <release 12> ready|no watcher|waiting behind <release 12>` (the
contract's `ship_log_lines`), and fails past a bound naming what the calendar last said.
The clock is `_now` and `_sleep`, which the tests move.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_api  # noqa: E402
import writer_state  # noqa: E402

CALENDAR_KEY = "watcher/calendar.json"


def _now():
    return datetime.now(timezone.utc)


def _sleep(seconds):
    time.sleep(seconds)


class Failed(Exception):
    pass


def calendar(api):
    raw = api.get(CALENDAR_KEY)
    return None if raw is None else json.loads(raw)


def wait(api, release, bound_s, read_s, say=print):
    """The settled watcher's wait (the module's text); answers the line it ended with."""
    mine = release[:12]
    started, named_at, behind, last = _now(), None, None, None
    while True:
        last = calendar(api)
        if last is not None:
            w = last.get("watcher")
            if w is None:
                line = "handover-check: no watcher"
                say(line)
                return line
            ours = w.get("release") == release
            if ours and named_at is None:
                named_at = _now()
            if ours and w.get("ready") and last.get("handing_over_from") is None:
                line = f"handover-check: {mine} ready"
                say(line)
                return line
            if not ours and last.get("handing_over_from") is not None and w.get("release") != behind:
                behind = w.get("release")
                say(f"handover-check: waiting behind {str(behind)[:12]}")
        since = started if named_at is None else named_at
        if (_now() - since).total_seconds() >= bound_s:
            what = "to name this release's watcher" if named_at is None else "to name it ready with no handover open"
            raise Failed(f"the calendar did not come {what} within {bound_s:g} s; it last said"
                         f" watcher={json.dumps((last or {}).get('watcher'))}"
                         f" handing_over_from={json.dumps((last or {}).get('handing_over_from'))}")
        _sleep(read_s)


def check(api, release, bound_s, read_s, present, say=print):
    """The step, by the switch record; `present()` says whether a production starter exists."""
    record = writer_state.read(api)[0]
    if (record["writer"], record["step"]) == ("tick", "settled"):
        if present():
            raise Failed("a production starter exists while the switch record is a settled tick")
        line = "handover-check: no watcher"
        say(line)
        return line
    if (record["writer"], record["step"]) != ("watcher", "settled"):
        raise Failed(f"the switch record is {record['writer']} {record['step']}")
    return wait(api, release, bound_s, read_s, say)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--release", required=True)
    ap.add_argument("--starter", required=True)
    ap.add_argument("--bound-s", type=float, default=writer_state.BOUNDS["HANDOVER_CHECK_S"])
    ap.add_argument("--read-s", type=float, default=writer_state.BOUNDS["WRITER_SWITCH_READ_S"])
    ap.add_argument("--api", default=r2_api.API, help=argparse.SUPPRESS)  # tests point it at a local fake
    # R2's S3 interface, where the switch record is read (r2_api.get_tagged); tests point it at
    # a local fake.
    ap.add_argument("--s3", help=argparse.SUPPRESS)
    # Production's names, or exactly the rehearsal's (watcher_deploy.name; the switch rehearsal).
    ap.add_argument("--mode", choices=("production", "rehearsal"), default="production")
    a = ap.parse_args(argv)
    import watcher_deploy as wd

    try:
        wd.name(a.mode, "private_bucket", a.bucket)
        wd.name(a.mode, "starter", a.starter)
        api = r2_api.from_environment(a.bucket, a.api, a.s3)
        check(api, a.release, a.bound_s, a.read_s, lambda: wd.present(wd.cloudflare(a.api), a.starter, a.mode),
              say=lambda line: print(line, flush=True))
    except (Failed, wd.Refused) as e:
        sys.exit(f"handover-check: failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
