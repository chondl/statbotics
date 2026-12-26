"""The starting data and the empty state (the match-day rehearsal's design, "The starting data
and the empty state"), run as `python -m matchday.setup` under the account
`statbotics-matchday-setup`: steps 1 (empty) and 2 (past seasons).

This module deletes by design, so it deletes only in the three rehearsal buckets. `empty`
and `copy` refuse, before deleting or writing anything, any bucket whose name is not the one
`matchday.env` gives for its place (`NAMES`); production's buckets and the inputs bucket are
never among them, so no mistake of a caller empties them. A second wall stands behind each:
for the Google bucket the account the job runs under, which can write and delete only in the
rehearsal's Google bucket; for the two R2 buckets `site_store.R2Mirror`, which in a process
given `CURRENT_SEASON` opens no R2 bucket but the rehearsal's two (the R2 key is the
account's and reaches every bucket, so it is no wall).

`NAMES` holds `matchday.env`'s three names, read from `matchday/matchday.env`, which the
image holds with the rest of `backend/`.

The job's settings: `PROD=True`, `CURRENT_SEASON` (the copy's seasons end before it),
`R2_ACCOUNT_ID` and the rehearsal's R2 key (`R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, from
the secrets `matchday-r2-*`).

A bucket's name is read where its client keeps it: google-cloud-storage's `Bucket.name` for
the rehearsal bucket, `site_store.R2Mirror.bucket` for the two R2 buckets (the suite's fakes
are given the same attributes).
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from matchday.names import env_values
from src import constants
from src.google import state_objects
from src.google.publish import MANIFEST_OBJECT, Manifest
from src.db_duckdb.schema import PARQUET_PREFIX
from src.site.records_publish import ALL_TIME_STARTED, SUMMARY_PREFIX

_ENV = env_values()
# matchday.env's MATCHDAY_GCS_BUCKET, MATCHDAY_R2_BUCKET, MATCHDAY_R2_PRIVATE_BUCKET.
NAMES: Dict[str, str] = {
    "rehearsal": _ENV["MATCHDAY_GCS_BUCKET"],
    "site": _ENV["MATCHDAY_R2_BUCKET"],
    "private": _ENV["MATCHDAY_R2_PRIVATE_BUCKET"],
}

# The pipeline's first season (`reset_all_years` starts there): a cycle of the current
# season reads every season from it for the All time records.
FIRST_SEASON = 2002
# The watcher's copy of past seasons in the private bucket (the watcher's design details,
# "Interfaces between the units", the store's keys).
PAST_COPY = "watcher/parquet/past/"
WATCHER_TABLES = "watcher/parquet/"
# The past seasons' recordings in the rehearsal bucket (`matchday.record_past`): the stand-in
# reads them at every run, and nothing remakes them, so every emptying keeps them.
RECORDINGS = _ENV["MATCHDAY_RECORDINGS_PREFIX"] + "/"
PIPELINES = ("google", "watcher", "watcher-cloudflare")
# Deletes in flight at once in the rehearsal's Google bucket (`empty`), as the blob
# collection's `storage.GC_DELETE_WORKERS`.
DELETE_WORKERS = 32
# Keys a delete names in the rehearsal's R2 buckets, and deletes in flight at once (`empty`).
R2_DELETE_BATCH = 100
R2_DELETE_WORKERS = 16


class Refused(Exception):
    """A bucket that is not the rehearsal's for its place: nothing was deleted or written."""


class Missing(Exception):
    """Production's table index names an object production's bucket does not hold."""


@dataclass(frozen=True)
class Buckets:
    """The three rehearsal buckets, each a bucket object (google-cloud-storage's `Bucket`
    surface for `rehearsal`, the R2 client's for `site` and `private`; the suite's fakes in
    tests) with its name. Every name must be one of `matchday.env`'s
    `MATCHDAY_GCS_BUCKET`, `MATCHDAY_R2_BUCKET`, `MATCHDAY_R2_PRIVATE_BUCKET`."""

    rehearsal: Any
    site: Any
    private: Any


def _check(place: str, name: Optional[str]) -> None:
    # The prefix rule deploy.sh applies too: a wrong name in matchday.env itself cannot make
    # the job that deletes reach a bucket that is not the rehearsal's.
    if not NAMES[place].startswith("statbotics-matchday"):
        raise Refused(f"matchday.env names {NAMES[place]!r} for the {place} bucket, not a statbotics-matchday name")
    if NAMES[place] == _ENV["MATCHDAY_INPUTS_BUCKET"]:
        raise Refused(f"matchday.env names the inputs bucket {NAMES[place]!r} for the {place} bucket")
    if name != NAMES[place]:
        raise Refused(
            f"matchday setup refuses the {place} bucket {name!r}: matchday.env names {NAMES[place]!r}"
            " for that place, and the setup deletes and writes in no other bucket"
        )


def _check_production(name: Optional[str]) -> None:
    if not name or name in NAMES.values():
        raise Refused(f"matchday setup refuses {name!r} as production's bucket: it is not a bucket to copy from")


def _check_all(buckets: Buckets) -> None:
    _check("rehearsal", buckets.rehearsal.name)
    _check("site", buckets.site.bucket)
    _check("private", buckets.private.bucket)


def _read_manifest(production: Any) -> Manifest:
    """Production's table index, read by generation. Not through `storage.read_manifest`:
    `state_objects` notes generations written by object name alone, so after this process
    wrote the rehearsal's `manifest.json` it would take production's, of another bucket,
    for an older copy."""
    live = production.get_blob(MANIFEST_OBJECT)
    if live is None:
        raise Missing(f"production's bucket {production.name!r} holds no {MANIFEST_OBJECT}")
    raw = state_objects.download_generation(production, MANIFEST_OBJECT, int(live.generation))
    return Manifest.from_json(raw)


def _season(logical: str) -> int:
    return int(logical.split("/")[1])


def _past_tables(manifest: Manifest, first_season: int, current_season: int) -> Dict[str, str]:
    """Production's table index entries of the seasons from `first_season` to the one
    before `current_season`: logical path to object name."""
    return {
        logical: key
        for logical, key in manifest.blobs.items()
        if logical.startswith(PARQUET_PREFIX + "/") and first_season <= _season(logical) < current_season
    }


def copy_list(production: Any, first_season: int, current_season: int) -> List[str]:
    """The objects of production's bucket a cycle of `current_season` reads for the seasons
    before it: their tables and table indexes, `state/records/{year}`, the marker
    `state/records_all_time_started`."""
    tables = _past_tables(_read_manifest(production), first_season, current_season)
    summaries = [
        b.name
        for b in production.list_blobs(prefix=SUMMARY_PREFIX)
        if b.name[len(SUMMARY_PREFIX):].isdigit() and first_season <= int(b.name[len(SUMMARY_PREFIX):]) < current_season
    ]
    marker = [b.name for b in production.list_blobs(prefix=ALL_TIME_STARTED) if b.name == ALL_TIME_STARTED]
    return sorted(list(tables.values()) + summaries + marker)


def watcher_kept(season: int) -> List[str]:
    """What a watcher run keeps in the private bucket: the copy of the past seasons the
    watcher reads (the watcher's design details, "The store" keys: every past season's team
    years in `watcher/parquet/past/`, the seasons' tables in `watcher/parquet/{year}/`), made
    once from production's tables, and the past inputs the same copy writes
    (`src.watcher.seed_copy.copy_past_inputs`: the teams with a team event, the record
    summaries and the All time marker, the previous season's home figures, the index
    header), as prefixes;
    every other `watcher/…` key and the row store's records (`state/row_store/…`) go, so
    each run starts from the watcher's empty state."""
    from src.watcher import seed_copy

    inputs = [seed_copy.TEAM_EVENT_TEAMS_KEY, seed_copy.RECORDS_PREFIX, seed_copy.PREV_SEASON_KEY,
              seed_copy.INDEX_HEADER_KEY]
    return [PAST_COPY] + [f"{WATCHER_TABLES}{year}/" for year in range(FIRST_SEASON, season)] + inputs


def empty(buckets: Buckets, keep: List[str], keep_private: Sequence[str] = (), google_only: bool = False) -> None:
    """Deletes every object of the rehearsal bucket not in `keep` (the copy's list) nor under
    `RECORDINGS` (the past seasons' recordings), every object of the site bucket, and every object of the private bucket but those under a
    prefix of `keep_private` (a watcher run's `watcher_kept`; none for the tick's). Refuses,
    before deleting anything, any bucket whose name is not the one `matchday.env` gives for
    its place. With `google_only` (a watcher run's end, before its reference publish:
    `matchday.reference`) the two R2 buckets, which hold what the watcher wrote, are left as
    they are."""
    _check_all(buckets)
    kept = set(keep)
    gone = [b for b in buckets.rehearsal.list_blobs() if b.name not in kept and not b.name.startswith(RECORDINGS)]
    # Google deletes one object per request, and google-cloud-storage's `delete_blobs` sends
    # them one after another: after a whole day's run (164,204 objects left in `v2/`, Wed
    # 2026-12-23) that was about 34 a second, longer than the job's time limit. So in
    # parallel, as the blob collection deletes (`storage.GC_DELETE_WORKERS`).
    with ThreadPoolExecutor(max_workers=DELETE_WORKERS) as executor:
        list(executor.map(lambda b: b.delete(), gone))
    if google_only:
        print(f"matchday-setup emptied {buckets.rehearsal.name}={len(gone)} kept={len(kept)};"
              f" {buckets.site.bucket},{buckets.private.bucket} left as they are")
        return
    held = 0
    for mirror, prefixes in ((buckets.site, ()), (buckets.private, tuple(keep_private))):
        listed = [key for key, _ in mirror.list("")]
        keys = [key for key in listed if not key.startswith(prefixes)] if prefixes else listed
        held += len(listed) - len(keys)
        # R2 answered a 1,000-key delete in over 20 s, the client's read time-out, five tries
        # running (Fri 2026-12-25: the setup failed twice), while 100-key deletes, 16 at a
        # time, emptied 62,433 keys in 24 s. So in small batches, in parallel.
        batches = [keys[i:i + R2_DELETE_BATCH] for i in range(0, len(keys), R2_DELETE_BATCH)]
        with ThreadPoolExecutor(max_workers=R2_DELETE_WORKERS) as executor:
            list(executor.map(mirror.delete, batches))
    print(f"matchday-setup emptied {buckets.rehearsal.name}={len(gone)} "
          f"{buckets.site.bucket},{buckets.private.bucket}=all kept={len(kept)}"
          + (f" private kept={held} (the watcher's copy of past seasons)" if keep_private else ""))


def copy(production: Any, rehearsal: Any) -> List[str]:
    """Copies from production's bucket to the rehearsal bucket every object on the copy's
    list that differs, then writes `manifest.json` with those seasons' entries alone and
    `trailing_year` null. Returns the names copied.

    The seasons are `FIRST_SEASON` to the one before `constants.CURR_YEAR` (the setting
    `CURRENT_SEASON` in the rehearsal)."""
    _check("rehearsal", rehearsal.name)
    _check_production(production.name)
    manifest = _read_manifest(production)
    current_season = constants.CURR_YEAR
    names = copy_list(production, FIRST_SEASON, current_season)
    held = {b.name: b.md5_hash for b in rehearsal.list_blobs()}
    sources = {}
    for name in names:
        source = production.get_blob(name)
        if source is None:
            raise Missing(f"production's bucket {production.name!r} has no {name}, which its table index names")
        sources[name] = source
    copied = []
    for name in names:
        # An object with no MD5 (a composed one) cannot be compared, so it is copied.
        if held.get(name) is None or held[name] != sources[name].md5_hash:
            production.copy_blob(sources[name], rehearsal, name)
            copied.append(name)
    morning = Manifest(
        hist_epoch=manifest.hist_epoch,
        blobs=_past_tables(manifest, FIRST_SEASON, current_season),
        trailing_year=None,
    )
    state_objects.upload(rehearsal, MANIFEST_OBJECT, morning.to_json(), "application/json")
    print(f"matchday-setup seasons={FIRST_SEASON}-{current_season - 1} copied={len(copied)} of {len(names)}")
    return copied


def _open(production: str, rehearsal: str, site: str, private: str) -> Any:
    """Production's bucket (read) and the rehearsal's three, through the job's own
    credentials: Google's for the two Google buckets, the rehearsal's R2 key for R2, each R2
    bucket refused by `R2Mirror` unless it is the rehearsal's."""
    from google.cloud import storage as gcs

    from src import settings
    from src.google.site_store import R2Mirror

    client = gcs.Client()
    account = settings.required("R2_ACCOUNT_ID")
    key_id = settings.required("R2_ACCESS_KEY_ID")
    secret = settings.required("R2_SECRET_ACCESS_KEY")
    return client.bucket(production), Buckets(
        rehearsal=client.bucket(rehearsal),
        site=R2Mirror(account, key_id, secret, site),
        private=R2Mirror(account, key_id, secret, private),
    )


def main(argv: List[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m matchday.setup", description=__doc__.splitlines()[0])
    parser.add_argument("--production", required=True, help="production's Google bucket, read only")
    parser.add_argument("--rehearsal", required=True, help="matchday.env's MATCHDAY_GCS_BUCKET")
    parser.add_argument("--site", required=True, help="matchday.env's MATCHDAY_R2_BUCKET")
    parser.add_argument("--private", required=True, help="matchday.env's MATCHDAY_R2_PRIVATE_BUCKET")
    parser.add_argument("--pipeline", choices=PIPELINES, default="google",
                        help="a watcher run keeps the watcher's copy of past seasons in the private bucket")
    parser.add_argument("--google-only", action="store_true",
                        help="the Google bucket put back to the morning's start, the R2 buckets left as they are"
                             " (a watcher run's end, before its reference publish)")
    args = parser.parse_args(argv)
    # Every name checked before any client is made.
    _check("rehearsal", args.rehearsal)
    _check("site", args.site)
    _check("private", args.private)
    _check_production(args.production)
    production, buckets = _open(args.production, args.rehearsal, args.site, args.private)
    keep = copy_list(production, FIRST_SEASON, constants.CURR_YEAR)
    empty(buckets, keep, watcher_kept(constants.CURR_YEAR) if args.pipeline != "google" else (),
          google_only=args.google_only)
    copy(production, buckets.rehearsal)


if __name__ == "__main__":
    main(sys.argv[1:])
