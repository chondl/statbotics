"""A calibration run of the stand-in (the match-day rehearsal's design, "How it is kept true"):
`python -m matchday.calibrate --day DAY --recordings gs://…/recordings/ --project P`, behind `make
matchday-calibrate`. Done when the stand-in is extended or evidence disagrees with it; it is not
a test and nothing runs it on a schedule.

It fetches a sample of 50 recorded paths from TBA again (the key `TBA_AUTH_KEY`), compares each,
byte for byte with its status, with what the stand-in serves after the day, and records TBA's
answer time of each. It prints one line per path, `same` or `differs (…)`, then the answer
times, and exits 1 when any path differs: a difference is evidence to work from (the stand-in's
believed list, or a recording older than TBA's data), never something to retry until it passes.

The sample is drawn from the recording's sorted paths with `--seed` (the day's digits by
default), so two runs of one day compare the same paths.
"""
import argparse
import os
import random
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, List, Optional, Tuple

TBA_API = "https://www.thebluealliance.com/api/v3/"
SAMPLE = 50
TIMEOUT_S = 30
USER_AGENT = "statbotics-matchday-calibrate/1"

# (status, body, answer ms) of one read from TBA.
Fetch = Callable[[str], Tuple[int, bytes, int]]
# (status, body) the stand-in serves for a path after the day; None when not recorded.
Serve = Callable[[str], Optional[Tuple[int, bytes]]]


@dataclass(frozen=True)
class Compared:
    path: str
    tba_status: int
    tba_bytes: int
    stand_in_status: int
    stand_in_bytes: int
    same: bool
    answer_ms: int


def sample_paths(paths: List[str], n: int, seed: int) -> List[str]:
    """`n` of the paths (all when fewer), drawn by `seed`, in sorted order."""
    ordered = sorted(paths)
    return sorted(random.Random(seed).sample(ordered, min(n, len(ordered))))


def compare(paths: List[str], fetch: Fetch, serve: Serve) -> List[Compared]:
    out = []
    for path in paths:
        status, body, ms = fetch(path)
        served = serve(path)
        if served is None:
            raise SystemExit(f"calibrate: the stand-in does not hold {path}, a path of its own recording")
        s_status, s_body = served
        out.append(Compared(path, status, len(body), s_status, len(s_body),
                            status == s_status and body == s_body, ms))
    return out


def percentile(values: List[int], p: float) -> int:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(round(p * len(ordered) + 0.5)) - 1))]


def lines(results: List[Compared]) -> List[str]:
    out = []
    for r in results:
        if r.same:
            out.append(f"calibrate: {r.path} same ({r.tba_status}, {r.tba_bytes} bytes, {r.answer_ms} ms)")
        else:
            out.append(f"calibrate: {r.path} differs (TBA {r.tba_status} {r.tba_bytes} bytes, stand-in"
                       f" {r.stand_in_status} {r.stand_in_bytes} bytes)")
    ms = [r.answer_ms for r in results]
    differ = sum(1 for r in results if not r.same)
    out.append(f"calibrate: {len(results)} paths, {len(results) - differ} same, {differ} differ;"
               f" TBA answer ms p50={percentile(ms, 0.5)} p95={percentile(ms, 0.95)} max={max(ms)}")
    return out


def tba_fetch(session, key: str, base: str = TBA_API, clock=time.monotonic) -> Fetch:
    def fetch(path: str) -> Tuple[int, bytes, int]:
        start = clock()
        resp = session.get(base + path, headers={"X-TBA-Auth-Key": key, "User-Agent": USER_AGENT},
                           timeout=TIMEOUT_S)
        return resp.status_code, resp.content, int(round((clock() - start) * 1000))
    return fetch


def stand_in_serve(rec, day: date) -> Serve:
    """What the stand-in's timeline serves a day after the day's window ends."""
    from matchday.plan import make_plan
    from matchday.stand_in.timeline import answer, day_window

    _, dist = make_plan(rec, day, datetime.now(timezone.utc))
    at = day_window(rec, day)[1] + timedelta(days=1)

    def serve(path: str) -> Optional[Tuple[int, bytes]]:
        a = answer(rec, path, at, dist)
        return None if a is None else (a.status, a.body)
    return serve


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.calibrate", description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", required=True, type=date.fromisoformat)
    ap.add_argument("--recordings", required=True, help="the recordings' location, ending in /")
    ap.add_argument("--project", required=True, help="the Google project the recording is read in (the rig's PROJECT_ID)")
    ap.add_argument("--sample", type=int, default=SAMPLE)
    ap.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    if "TBA_AUTH_KEY" not in os.environ or not os.environ["TBA_AUTH_KEY"]:
        sys.exit("calibrate: the environment variable TBA_AUTH_KEY is not set")
    import requests

    from matchday.recording import Recording

    rec = Recording.open(f"{args.recordings.rstrip('/')}/{args.day.year}/", project=args.project)
    seed = args.seed if args.seed is not None else int(args.day.strftime("%Y%m%d"))
    paths = sample_paths(rec.paths(), args.sample, seed)
    with requests.Session() as session:
        results = compare(paths, tba_fetch(session, os.environ["TBA_AUTH_KEY"]), stand_in_serve(rec, args.day))
    for line in lines(results):
        print(line)
    return 0 if all(r.same for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
