"""The adoption: what Google's storage holds that the watcher's first start needs, copied
into the private bucket at the writer switch (the watcher-in-production plan, interface 4;
the design details, "The writer switch, step by step", step 4, and "The first start over
production's full state"; the contract ``tests/data/watcher_production_contract.json``,
``jobs.adopt``).

``python -m src.watcher.adopt``, the Cloud Run job ``statbotics-adopt`` (the release's image,
the reprocess job's settings: Google's identity and the R2 key), source ``writer-switch-jobs``.

**Its permission.** It reads the switch record first (``writer_state.read``) and runs only
from ``switching`` at step ``drained`` with the index last written by the tick (W2's run,
after the drain), or from a settled ``tick`` (the timing run before W2, which writes only keys
nothing in production reads before W2). Any other record: the line ``ADOPT refused: …`` and
exit 3, having written nothing, not even its run's record. A record that does not parse is no
permission: ``writer_state.BadRecord`` ends the job.

**What it copies**, each object read from Google's storage by generation
(``state_objects``), written to the private bucket only where its bytes differ, conditional on
the copy read just before (``seed_copy._put``):

- Google's index ``manifest.json`` to the watcher's manifest object ``watcher/manifest.json``
  (as the watcher keeps it, ``Manifest.to_json``), so every index the watcher writes names
  everything production's does;
- every object under ``state/row_store/main/`` (the last-sent records of every season and the
  teams, and the ledger ``owed.json``) to the same keys, so the watcher sends only rows that
  differ and can delete rows of keys TBA dropped;
- the past seasons' copy and the index header (``seed_copy.copy_past_seasons`` and
  ``copy_past_inputs``), and every other table of every past season to
  ``watcher/parquet/{year}/{table}.parquet``, all from one table directory taken at a fresh
  check of the table index (``db_duckdb.snapshot``). The past seasons are the adopted
  index's (``seed_copy.past_seasons``: every season before the current one but its
  ``trailing_year``), never the clock's, so an adoption after the trailing close instant over
  an index whose close has not run leaves that season to the watcher, which computes it
  until its close's result is installed;
- the icon update's state ``state/avatars/…`` to ``watcher/avatars/…``, for the nightly
  pass's icons;
- for each past season, each path the TBA cache's archive holds with its ETag and the digest
  of its stored answer to ``watcher/past/{year}/answers.json``, in the nightly recheck's own
  shape and digest (``src/watcher/sweep.py``: ``answers_key``, ``answers_body``,
  ``answer_digest``), so the recheck asks exactly as the sweep did. A season with no archive
  gets none: the nightly pass queues a past-season run for a season with no stored answers.

One line per object, ``ADOPT <key> written|unchanged bytes=<n>``, then the row code's version
of this image, ``ADOPT row-code inputs=<v> digests=<g>``, which ``writer-switch`` prints beside
the first cycle's. Every failure raises: exit 0 only when every key is written or unchanged.
Idempotent: a second run writes only what changed since the first.

Not refused under ``WATCHER_RUNS=starter`` (W2 runs it with that setting): it writes only the
private bucket, whose keys here nothing reads before the watcher starts.
"""

import io
import json
import os
import pickle
import sys
import tarfile
from typing import Any, Dict, Optional, Tuple

from src import failures, writer_state
from src.google import site_store, state_objects, storage
from src.watcher import seed_copy
from src.watcher.files import manifest_key

# The watcher's manifest object (interface 9), one key whatever the season.
MANIFEST_KEY = manifest_key()
ROW_STORE_PREFIX = "state/row_store/main/"
AVATARS_PREFIX = "watcher/avatars/"
# The adoption's and the return job's own source: no `open_s`, so a failed run's record never
# holds the next ship's drain open (the drain judges only sources with one).
SOURCE = "writer-switch-jobs"
REFUSED_EXIT = 3

# The records the adoption runs from (the contract's ``allowed_when``).
ALLOWED: Tuple[Dict[str, str], ...] = (
    {"writer": "switching", "step": "drained", "index_last_written_by": "tick"},
    {"writer": "tick", "step": "settled", "index_last_written_by": "tick"},
)


class NothingToAdopt(Exception):
    """Google's storage lacks what production always holds (its index, the row store's
    records): never adopted as empty."""


def table_key(year: int, table: str) -> str:
    return f"watcher/parquet/{year}/{table}.parquet"


def permitted(record: Dict[str, Any]) -> bool:
    return any(all(record[k] == v for k, v in allowed.items()) for allowed in ALLOWED)


def refusal(record: Dict[str, Any]) -> str:
    return (f"ADOPT refused: the switch record is {record['writer']} {record['step']}, "
            f"index last written by {record['index_last_written_by']}")


def write(key: str, body: bytes) -> bool:
    """Write ``key`` unless the private bucket holds ``body`` already, with its line; True when
    written."""
    written = seed_copy._put(key, body)
    print(f"ADOPT {key} {'written' if written else 'unchanged'} bytes={len(body)}")
    return written


def _read(bucket: Any, name: str) -> bytes:
    """An object of Google's storage by generation; one listed a moment ago and gone now is
    another writer at work during the adoption, which the drain rules out."""
    got = state_objects.read(bucket, name)
    if got is None:
        raise NothingToAdopt(f"{name}: listed in Google's storage, then not there")
    return got[0]


def copy_row_store(bucket: Any) -> None:
    names = sorted(b.name for b in bucket.list_blobs(prefix=ROW_STORE_PREFIX))
    if not names:
        raise NothingToAdopt(f"Google's storage holds nothing under {ROW_STORE_PREFIX}")
    for name in names:
        write(name, _read(bucket, name))


def copy_tables(base: str, index: Any) -> None:
    """Every table of every past season (by ``index``, the adopted index) but its team
    years, which the past copy writes (``seed_copy.seed_key``)."""
    from src.db_duckdb.schema import PARQUET_PREFIX

    for year in seed_copy.past_seasons(index):
        season = os.path.join(base, PARQUET_PREFIX, str(year))
        if not os.path.isdir(season):
            continue  # a season the index holds no table of has no rows (as seed_copy's)
        for name in sorted(os.listdir(season)):
            table, ext = os.path.splitext(name)
            if ext != ".parquet" or table == "team_years":
                continue
            with open(os.path.join(season, name), "rb") as f:
                write(table_key(year, table), f.read())


def copy_avatars(bucket: Any) -> None:
    from src.data.avatars import STATE_PREFIX

    for name in sorted(b.name for b in bucket.list_blobs(prefix=STATE_PREFIX)):
        write(AVATARS_PREFIX + name[len(STATE_PREFIX):], _read(bucket, name))


def season_answers(raw: bytes) -> Dict[str, Tuple[Optional[str], str]]:
    """Path -> (ETag, ``sweep.answer_digest`` of its pickled answer) for every path the
    season's TBA cache archive's manifest holds (its reserved keys are no paths). A path the
    manifest holds with no answer in the archive is ``NothingToAdopt``: the cache records an
    ETag only beside the answer it wrote (``tba.main.get_tba``)."""
    from src.tba import cache as tba_cache
    from src.watcher import sweep

    paths: Dict[str, Tuple[Optional[str], str]] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        members = {m.name: m for m in tar.getmembers() if m.isfile()}
        manifest = json.loads(_member(tar, members, tba_cache.MANIFEST_NAME))
        for url in sorted(manifest):
            if url in (tba_cache.ARCHIVE_META_KEY, tba_cache.SWEEP_CURSOR_KEY):
                continue
            data = pickle.loads(_member(tar, members, f"{url}/data.p"))
            paths[url] = (manifest[url].get("etag"), sweep.answer_digest(data))
    return paths


def _member(tar: tarfile.TarFile, members: Dict[str, tarfile.TarInfo], name: str) -> bytes:
    if name not in members:
        raise NothingToAdopt(f"the TBA cache archive holds no {name}")
    handle = tar.extractfile(members[name])
    if handle is None:
        raise NothingToAdopt(f"the TBA cache archive's {name} cannot be read")
    return handle.read()


def copy_answers(bucket: Any, index: Any) -> None:
    """Each past season's stored answers, in the nightly recheck's own shape
    (``sweep.answers_key``, ``sweep.answers_body``)."""
    from src.tba import cache as tba_cache
    from src.watcher import sweep

    for year in seed_copy.past_seasons(index):
        name = f"{tba_cache.ARCHIVE_PREFIX}/{year}.tar.gz"
        got = state_objects.read(bucket, name)
        if got is None:
            continue  # no stored answers: the nightly pass queues the season
        write(sweep.answers_key(year), sweep.answers_body(year, season_answers(got[0])))


def adopt() -> None:
    """Every copy. Google's index is read first (none is ``NothingToAdopt`` before anything
    is written) and its copy written last."""
    from src.db_duckdb import main as db_duckdb
    from src.row_store import rows

    manifest = storage.read_manifest()
    if manifest is None:
        raise NothingToAdopt("Google's storage holds no manifest.json")
    bucket = storage._bucket()
    copy_row_store(bucket)
    base, _ = db_duckdb.snapshot()
    # Which seasons are past is the adopted index's (its trailing_year), never the clock's: a
    # season it still names as trailing stays out of the past copy, and the watcher computes
    # it until its window close's result is installed.
    seed_copy.copy_past_seasons(manifest, base, write)
    seed_copy.copy_past_inputs(manifest, base, write)
    copy_tables(base, manifest)
    copy_avatars(bucket)
    copy_answers(bucket, manifest)
    write(MANIFEST_KEY, manifest.to_json().encode("utf-8"))
    print(f"ADOPT row-code inputs={rows.inputs_version()} digests={rows.digest_version()}")


def main() -> None:
    record, _ = writer_state.read(site_store.private())
    if not permitted(record):
        print(refusal(record))
        sys.exit(REFUSED_EXIT)
    from src.failures import sentry

    sentry.init()
    with failures.run(SOURCE, long=True):
        adopt()


if __name__ == "__main__":
    main()
