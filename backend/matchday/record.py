"""The recorder (the match-day rehearsal's design, "The recording"): fetches from TBA every
path a full and a partial cycle of a season ask, each answer byte for byte with its status,
and the time each took; and trims a recording to the slice the suite reads.

  python -m matchday.record --season 2026 --into gs://statbotics-matchday-inputs/recordings/2026/ --project P
  python -m matchday.record --trim --from <recording> --into backend/tests/data/matchday/2026-03-21/ \\
      --events 2026txhou,2026txwac,2026arli

The paths: `events/{season}`, `districts/{season}`, `district/{key}/teams` of each district,
`event/{key}/matches`, `…/rankings`, `…/alliances`, `…/teams/simple` of every event of the
season, and `teams/{page}` from page 0 until an empty page, and at least every page
`src.tba.read_tba.get_teams` reads (it reads pages 0 to 49 whatever they hold). An answer
is kept only when TBA answered 200 or 404; any other answer stops the recording naming the
path, so a recording never holds an outage as if it were TBA's answer.

The key is the environment variable `TBA_AUTH_KEY`; it is sent and never written.
"""
import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from matchday import recording as rec_mod
from matchday.recording import Fetch, Manifest, Recording

TBA_PREFIX = "https://www.thebluealliance.com/api/v3/"
TIMEOUT_S = 30.0
# `src.tba.read_tba.get_teams` reads teams/0 to teams/{TEAM_PAGES - 1}; test_matchday_record
# holds the two equal.
TEAM_PAGES = 50
KEPT_STATUSES = (200, 404)
EVENT_PATHS = ("matches", "rankings", "alliances", "teams/simple")


class Unrecordable(Exception):
    """TBA answered a path with a status the recording does not keep."""


def tba_fetch(key: str, session=None) -> Fetch:
    """A fetch of TBA's read API: `(status, body, ms)` for a path."""
    import requests

    s = session or requests.Session()
    s.headers.update({"X-TBA-Auth-Key": key, "User-Agent": "statbotics-matchday-recorder/1"})

    def fetch(path: str) -> Tuple[int, bytes, int]:
        start = time.monotonic()
        response = s.get(TBA_PREFIX + path, timeout=TIMEOUT_S)
        body = response.content
        return response.status_code, body, round((time.monotonic() - start) * 1000)

    return fetch


class _Recorder:
    def __init__(self, fetch: Fetch) -> None:
        self.fetch = fetch
        self.answers: Dict[str, Tuple[int, bytes]] = {}
        self.answer_ms: List[int] = []

    def get(self, path: str) -> Tuple[int, bytes]:
        status, body, ms = self.fetch(path)
        if status not in KEPT_STATUSES:
            raise Unrecordable(f"TBA answered {status} for {path}; nothing is written")
        self.answers[path] = (status, body)
        self.answer_ms.append(int(ms))
        return status, body

    def get_json(self, path: str) -> object:
        status, body = self.get(path)
        if status != 200:
            raise Unrecordable(f"TBA answered {status} for {path}, which the recording needs to go on")
        return json.loads(body)


def record(fetch: Fetch, season: int, fetched_at: str, recorder: str,
           progress: Optional[Callable[[str], None]] = None) -> Tuple[Manifest, Dict[str, bytes]]:
    """Every path of `season`'s cycles, fetched once: the manifest and the bodies."""
    r = _Recorder(fetch)
    events = r.get_json(f"events/{season}")
    districts = r.get_json(f"districts/{season}")
    for district in districts:  # type: ignore[union-attr]
        r.get(f"district/{district['key']}/teams")
    keys = sorted(e["key"] for e in events)  # type: ignore[union-attr]
    for i, key in enumerate(keys):
        for tail in EVENT_PATHS:
            r.get(f"event/{key}/{tail}")
        if progress is not None:
            progress(f"{i + 1}/{len(keys)} events")
    page, empty_seen = 0, False
    while page < TEAM_PAGES or not empty_seen:
        status, body = r.get(f"teams/{page}")
        if status == 200 and json.loads(body) == []:
            empty_seen = True
        page += 1
    manifest = rec_mod.manifest_of(season, fetched_at, recorder, tuple(r.answer_ms), r.answers)
    return manifest, {p: b for p, (_, b) in r.answers.items()}


def _dumps(data: object) -> bytes:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def trim(rec: Recording, events: Iterable[str]) -> Tuple[Manifest, Dict[str, bytes]]:
    """The slice of `rec` for `events`: their answers whole, `events/{season}` holding only
    them, `districts/{season}` holding only their districts and those districts' team lists
    whole, and each `teams/{page}` holding only the teams those name (every page kept, so
    the pipeline reads the pages it reads)."""
    season = rec.manifest.season
    chosen = sorted(set(events))
    all_events = {e["key"]: e for e in rec.json(f"events/{season}")}
    missing = [k for k in chosen if k not in all_events]
    if missing:
        raise ValueError(f"the recording holds no event {', '.join(missing)}")
    out: Dict[str, Tuple[int, bytes]] = {}
    out[f"events/{season}"] = (200, _dumps([all_events[k] for k in chosen]))
    district_keys = sorted({all_events[k]["district"]["key"] for k in chosen if all_events[k]["district"]})
    out[f"districts/{season}"] = (200, _dumps([d for d in rec.json(f"districts/{season}")
                                               if d["key"] in district_keys]))
    teams: Set[str] = set()
    for key in district_keys:
        path = f"district/{key}/teams"
        out[path] = rec.answer(path)  # type: ignore[assignment]
        teams.update(t["key"] for t in rec.json(path))
    for key in chosen:
        for tail in EVENT_PATHS:
            path = f"event/{key}/{tail}"
            answer = rec.answer(path)
            if answer is None:
                raise ValueError(f"the recording holds no {path}")
            out[path] = answer
        if out[f"event/{key}/teams/simple"][0] == 200:
            teams.update(t["key"] for t in rec.json(f"event/{key}/teams/simple"))
    for path in rec.paths():
        if path.startswith("teams/"):
            status, body = rec.answer(path)  # type: ignore[misc]
            if status == 200:
                body = _dumps([t for t in json.loads(body) if t["key"] in teams])
            out[path] = (status, body)
    m = rec.manifest
    manifest = rec_mod.manifest_of(season, m.fetched_at, m.recorder, m.answer_ms, out)
    return manifest, {p: b for p, (_, b) in out.items()}


def _release() -> str:
    """The recorder's release: the setting `RELEASE_COMMIT` in the image, else the checkout's
    commit, first 12 hex."""
    if "RELEASE_COMMIT" in os.environ:
        return os.environ["RELEASE_COMMIT"][:12]
    here = Path(__file__).parent
    return subprocess.run(["git", "-C", str(here), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()[:12]


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="python -m matchday.record")
    p.add_argument("--season", type=int)
    p.add_argument("--into", required=True, help="a gs://bucket/prefix/ address or a local folder")
    p.add_argument("--trim", action="store_true")
    p.add_argument("--from", dest="source", help="with --trim: the recording to trim")
    p.add_argument("--events", help="with --trim: the events kept, comma-separated")
    p.add_argument("--project", help="the Google project a gs:// location is reached in (the rig's PROJECT_ID);"
                                     " needed when --into or --from is gs://")
    a = p.parse_args(argv)
    if not a.project and any(x and x.startswith("gs://") for x in (a.into, a.source)):
        p.error("--project is needed for a gs:// location")
    if a.trim:
        if not a.source or not a.events:
            p.error("--trim needs --from and --events")
        manifest, bodies = trim(Recording.open(a.source, project=a.project), a.events.split(","))
    else:
        if a.season is None:
            p.error("--season is needed")
        if "TBA_AUTH_KEY" not in os.environ:
            p.error("the environment variable TBA_AUTH_KEY is not set")
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest, bodies = record(tba_fetch(os.environ["TBA_AUTH_KEY"]), a.season, fetched_at, _release(),
                                  progress=lambda line: print(f"record: {line}", flush=True))
    rec_mod.write(a.into, manifest, bodies, project=a.project)
    size = sum(len(b) for b in bodies.values())
    print(f"record: {len(bodies)} paths, {size} bytes, fetched {manifest.fetched_at}, into {a.into}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
