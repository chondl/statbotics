"""The past-season recorder: a recording of a past season (`matchday.recording`'s form) made
from production's TBA cache archive of that season, so the stand-in can answer a past-season
run's ingest (`src.watcher.past_run`) beside the main recording.

  python -m matchday.record_past --season 2025 --production statbotics-staging-site \\
      --into gs://statbotics-matchday/recordings/2025/ --project P

(`make matchday-record-past SEASON=2025`). It reads one object of production's bucket,
`tba-cache/{season}.tar.gz`, by generation (`state_objects`' rule: the live generation from a
metadata call, then that generation), and writes the recording to the one place it accepts:
`recordings/{season}/` of the rehearsal bucket (`matchday.env`'s `MATCHDAY_GCS_BUCKET`), which
the setup account may write, the stand-in's account may read, and the setup's emptying keeps
(`setup.RECORDINGS`). Every other destination is refused before any bucket is opened, the
inputs bucket above all, which this work only reads.

What the archive holds (`src.tba.cache`): one pickle per path, `{path}/data.p`, holding TBA's
last 200 answer for it as parsed JSON (`src.tba.main.get_tba` writes it only for a 200), and a
`manifest.json` of each path's ETag and last validation. So, with nothing invented:

- every path's status is 200, and its body is the parsed answer written again as compact JSON
  (`body_of`): equal to TBA's answer as JSON, not TBA's bytes, which the archive does not keep;
- `fetched_at` is the creation time of the archive's generation read: every answer in it was
  TBA's at some moment before then (the oldest and newest last validation are printed);
- `answer_ms` is empty: the archive holds no answer time, and the stand-in draws every wait,
  a past season's too, from the main recording's measured times;
- `recorder` names this module's release and the archive's generation;
- a path a past-season run's ingest asks (`asking.every_path` and `district_team_asks`, from
  the archive's own events and districts lists) that the archive lacks is asked of TBA and
  kept with TBA's status and bytes, as the main recorder (`matchday.record`) keeps every
  answer, one line each (`complete`). The tick asks an event's team list only where its
  filters need it, so production's archive of 2025 lacked 217 events' `teams/simple` and 27
  events' four paths (Sat 2026-12-26), each of which stopped a past-season run over the
  stand-in at the first. TBA's key is the environment variable `TBA_AUTH_KEY`, sent and never
  written; with paths lacking and no key, nothing is written. A status the recording does not
  keep (`record.KEPT_STATUSES`) stops it, nothing written. TBA's team pages are not a
  season's paths (`cache.archive_for`: the global archive); the stand-in answers them from the
  main recording.

A path the mirror still holds after TBA answered it 404 (`tba-gone`) keeps its stored answer
in the archive, as production keeps it; the recording holds that answer.

The pickles are read by an unpickler that refuses every class: parsed JSON needs none, so a
pickle naming one is no answer of the cache and is refused unread.
"""
import argparse
import io
import json
import pickle
import tarfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from matchday import recording as rec_mod
from matchday.names import env_values
from matchday.recording import Manifest
from src.google import state_objects
from src.tba import cache as tba_cache
from src.watcher import asking

PICKLE = "data.p"
_ENV = env_values()


class Refused(Exception):
    """A destination or a source bucket this recorder does not use: nothing was read or written."""


class Unreadable(Exception):
    """The archive holds something that is not one of the cache's answers of the season."""


class Unrecordable(Exception):
    """TBA answered a lacking path with a status the recording does not keep: nothing written."""


@dataclass(frozen=True)
class Converted:
    """The recording made from an archive, the ingest's paths it lacks, the oldest and newest
    last validation its manifest names, the paths asked of TBA (`complete`) and their
    statuses."""

    manifest: Manifest
    bodies: Dict[str, bytes]
    lacking: List[str]
    validated: Tuple[Optional[str], Optional[str]]
    fetched: List[str] = field(default_factory=list)
    statuses: Dict[str, int] = field(default_factory=dict)


def archive_object(season: int) -> str:
    return f"{tba_cache.ARCHIVE_PREFIX}/{season}.tar.gz"


def destination(season: int) -> str:
    """The one place a past season's recording is written: the rehearsal bucket's
    `recordings/{season}/`."""
    return f"gs://{_ENV['MATCHDAY_GCS_BUCKET']}/{_ENV['MATCHDAY_RECORDINGS_PREFIX']}/{season}/"


def check_destination(into: str, season: int) -> None:
    if into != destination(season):
        raise Refused(f"the past-season recorder writes only to {destination(season)}, not {into}"
                      f" (the inputs bucket {_ENV['MATCHDAY_INPUTS_BUCKET']} is read-only for it)")


def check_production(name: str) -> None:
    rehearsal = {_ENV[k] for k in ("MATCHDAY_GCS_BUCKET", "MATCHDAY_R2_BUCKET", "MATCHDAY_R2_PRIVATE_BUCKET",
                                   "MATCHDAY_INPUTS_BUCKET")}
    if not name or name in rehearsal:
        raise Refused(f"{name!r} is not a bucket to read the archive from: give production's bucket")


class _AnswersOnly(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        raise pickle.UnpicklingError(f"names the class {module}.{name}")


def _answer(path: str, raw: bytes) -> Any:
    unpickler = _AnswersOnly(io.BytesIO(raw))
    try:
        return unpickler.load()
    except pickle.UnpicklingError as e:
        raise Unreadable(f"{path}: not one of the cache's answers ({e})") from e


def body_of(data: Any) -> bytes:
    """An answer's body: the parsed answer as compact JSON (as `record.trim` writes a body)."""
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _members(raw: bytes) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The archive's answers by path, and its manifest."""
    answers: Dict[str, Any] = {}
    manifest: Dict[str, Any] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            handle = tar.extractfile(member)
            if handle is None:
                raise Unreadable(f"{member.name}: no contents")
            payload = handle.read()
            if member.name == tba_cache.MANIFEST_NAME:
                manifest = json.loads(payload)
                continue
            path, sep, tail = member.name.rpartition("/")
            if not sep or tail != PICKLE:
                raise Unreadable(f"{member.name} is neither a path's {PICKLE} nor the manifest")
            answers[path] = _answer(path, payload)
    return answers, manifest


def asked_paths(season: int, answers: Dict[str, Any]) -> List[str]:
    """Every path a past-season run's ingest asks for `season` (`past_run.ask_season` but TBA's
    team pages), as far as the held events and districts lists name them."""
    events, districts = asking.events_path(season), asking.districts_path(season)
    paths = [events, districts]
    if isinstance(answers.get(events), list):
        paths += [a.path for a in asking.every_path([e for e in answers[events] if isinstance(e, dict) and "key" in e])]
    paths += [a.path for a in asking.district_team_asks(answers.get(districts))]
    return paths


def convert(raw: bytes, season: int, fetched_at: str, recorder: str) -> Converted:
    answers, manifest = _members(raw)
    for path in answers:
        if tba_cache.archive_for(path) != str(season):
            raise Unreadable(f"{path} is not a path of {season}")
    bodies = {p: body_of(d) for p, d in answers.items()}
    lacking = sorted(set(asked_paths(season, answers)) - set(answers))
    stamps = sorted(e["last_validated"] for p, e in manifest.items()
                    if p in answers and isinstance(e, dict) and "last_validated" in e)
    validated = (stamps[0], stamps[-1]) if stamps else (None, None)
    made = rec_mod.manifest_of(season, fetched_at, recorder, (), {p: (200, b) for p, b in bodies.items()})
    return Converted(made, bodies, lacking, validated, statuses={p: 200 for p in bodies})


def complete(got: Converted, fetch: rec_mod.Fetch, asked_at: str) -> Converted:
    """`got` with each path it lacks asked of TBA (`fetch`, `record.tba_fetch`'s shape) and kept
    with TBA's status and bytes; the recording stays dated by the archive, and its recorder
    names how many paths came from TBA and when. A status the recording does not keep is
    `Unrecordable`."""
    from matchday.record import KEPT_STATUSES

    bodies, statuses = dict(got.bodies), dict(got.statuses)
    for path in got.lacking:
        status, body, _ = fetch(path)
        if status not in KEPT_STATUSES:
            raise Unrecordable(f"TBA answered {status} for {path}; nothing is written")
        bodies[path], statuses[path] = body, status
    recorder = got.manifest.recorder + (f"; {len(got.lacking)} paths from TBA at {asked_at}" if got.lacking else "")
    made = rec_mod.manifest_of(got.manifest.season, got.manifest.fetched_at, recorder, (),
                               {p: (statuses[p], b) for p, b in bodies.items()})
    return Converted(made, bodies, [], got.validated, sorted(got.lacking), statuses)


def read_archive(bucket: Any, season: int) -> Tuple[bytes, int, datetime]:
    """The archive's bytes, the generation read and that generation's creation time. A
    generation replaced during the read is read again (`state_objects.READ_TRIES` in all)."""
    name = archive_object(season)
    for _ in range(state_objects.READ_TRIES):
        live = bucket.get_blob(name)
        if live is None:
            raise Unreadable(f"gs://{bucket.name}/{name} does not exist")
        generation = int(live.generation)
        try:
            raw = state_objects.download_generation(bucket, name, generation)
        except state_objects.Replaced:
            continue
        return raw, generation, live.time_created
    raise state_objects.StaleRead(f"{name}: replaced during each of {state_objects.READ_TRIES} reads")


def _z(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _google_bucket(name: str, project: str) -> Any:
    from google.cloud import storage

    return storage.Client(project=project).bucket(name)


def main(argv: Optional[List[str]] = None, open_bucket: Optional[Callable[[str, str], Any]] = None,
         fetch: Optional[rec_mod.Fetch] = None, now: Optional[Callable[[], str]] = None) -> int:
    import os

    from matchday.record import _release, tba_fetch

    p = argparse.ArgumentParser(prog="python -m matchday.record_past")
    p.add_argument("--season", type=int, required=True)
    p.add_argument("--production", required=True, help="production's Google bucket, read only")
    p.add_argument("--into", required=True, help="gs://<MATCHDAY_GCS_BUCKET>/recordings/<season>/, nothing else")
    p.add_argument("--project", required=True, help="the Google project the buckets are reached in")
    a = p.parse_args(argv)
    check_destination(a.into, a.season)
    check_production(a.production)
    opener = open_bucket or _google_bucket
    production = opener(a.production, a.project)
    raw, generation, written = read_archive(production, a.season)
    recorder = f"{_release()} from gs://{a.production}/{archive_object(a.season)}#{generation}"
    got = convert(raw, a.season, _z(written), recorder)
    if got.lacking and fetch is None:
        if "TBA_AUTH_KEY" not in os.environ or not os.environ["TBA_AUTH_KEY"]:
            raise Refused(f"TBA_AUTH_KEY is not set: {len(got.lacking)} paths the ingest asks are not in the archive"
                          " and are asked of TBA; nothing is written")
        fetch = tba_fetch(os.environ["TBA_AUTH_KEY"])
    if got.lacking:
        got = complete(got, fetch, (now or (lambda: _z(datetime.now(timezone.utc))))())  # type: ignore[arg-type]
    target, _, _ = a.into[len("gs://"):].partition("/")
    rec_mod.write(a.into, got.manifest, got.bodies, bucket=opener(target, a.project))
    for path in got.fetched:
        print(f"record-past: from TBA {path} {got.statuses[path]}")
    said = ("path the ingest asks was not in the archive and was" if len(got.fetched) == 1
            else "paths the ingest asks were not in the archive and were")
    print(f"record-past: {len(got.fetched)} {said} asked of TBA")
    print(f"record-past: answers last validated from {got.validated[0]} to {got.validated[1]};"
          " TBA's team pages come from the main recording")
    size = sum(len(b) for b in got.bodies.values())
    print(f"record-past: {len(got.bodies)} paths, {size} bytes, fetched {got.manifest.fetched_at}"
          f" (the archive's generation {generation}), into {a.into}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
