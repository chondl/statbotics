"""The adoption: what Google's storage holds that the watcher's first start needs, copied
into the private bucket at the writer switch (the watcher-in-production plan, interface 4;
the design details, "The writer switch, step by step", step 4, and "The first start over
production's full state"; the contract ``tests/data/watcher_production_contract.json``,
``jobs.adopt``).

``python -m src.watcher.adopt``, the Cloud Run job ``statbotics-adopt`` (the release's image,
the reprocess job's settings: Google's identity and the R2 key), source ``job-reprocess``.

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
  check of the table index (``db_duckdb.snapshot``);
- the icon update's state ``state/avatars/…`` to ``watcher/avatars/…``, for the nightly
  pass's icons;
- for each past season, each path the TBA cache's archive holds with its ETag and the digest
  of its stored answer (``answer_digest``) to ``watcher/past/{year}/answers.json``, so the
  nightly pass's recheck asks exactly as the sweep did. A season with no archive gets none: the
  nightly pass queues a past-season run for a season with no stored answers.

One line per object, ``ADOPT <key> written|unchanged bytes=<n>``, then the row code's version
of this image, ``ADOPT row-code inputs=<v> digests=<g>``, which ``writer-switch`` prints beside
the first cycle's. Every failure raises: exit 0 only when every key is written or unchanged.
Idempotent: a second run writes only what changed since the first.

Not refused under ``WATCHER_RUNS=starter`` (W2 runs it with that setting): it writes only the
private bucket, whose keys here nothing reads before the watcher starts.
"""

import hashlib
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

MANIFEST_KEY = "watcher/manifest.json"
ROW_STORE_PREFIX = "state/row_store/main/"
AVATARS_PREFIX = "watcher/avatars/"
SOURCE = "job-reprocess"
REFUSED_EXIT = 3
ANSWERS_SCHEMA = 1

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


def answers_key(year: int) -> str:
    return f"watcher/past/{year}/answers.json"


def answer_digest(data: Any) -> str:
    """The digest of a stored answer as the TBA cache holds it (its JSON, parsed): SHA-256 of
    the answer as canonical JSON (keys sorted, no spaces, UTF-8). A reader comparing a new
    answer with the stored one digests the parsed answer the same way."""
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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


def copy_tables(base: str) -> None:
    """Every table of every past season but its team years, which the past copy writes
    (``seed_copy.seed_key``)."""
    from src.db_duckdb.schema import PARQUET_PREFIX

    for year in seed_copy.past_seasons():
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


def season_answers(raw: bytes, year: int) -> Dict[str, Any]:
    """``watcher/past/{year}/answers.json`` from the season's TBA cache archive: every path its
    manifest holds (the archive's reserved keys are no paths), with its ETag and the digest of
    its pickled answer; ``null`` for a path the archive holds no answer of."""
    from src.tba import cache as tba_cache

    entries: Dict[str, Dict[str, Optional[str]]] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        members = {m.name: m for m in tar.getmembers() if m.isfile()}
        manifest = json.loads(_member(tar, members, tba_cache.MANIFEST_NAME))
        for url in sorted(manifest):
            if url in (tba_cache.ARCHIVE_META_KEY, tba_cache.SWEEP_CURSOR_KEY):
                continue
            name = f"{url}/data.p"
            digest = answer_digest(pickle.loads(_member(tar, members, name))) if name in members else None
            entries[url] = {"etag": manifest[url].get("etag"), "digest": digest}
    return {"schema": ANSWERS_SCHEMA, "year": year, "paths": entries}


def _member(tar: tarfile.TarFile, members: Dict[str, tarfile.TarInfo], name: str) -> bytes:
    if name not in members:
        raise NothingToAdopt(f"the TBA cache archive holds no {name}")
    handle = tar.extractfile(members[name])
    if handle is None:
        raise NothingToAdopt(f"the TBA cache archive's {name} cannot be read")
    return handle.read()


def copy_answers(bucket: Any) -> None:
    from src.tba import cache as tba_cache

    for year in seed_copy.past_seasons():
        name = f"{tba_cache.ARCHIVE_PREFIX}/{year}.tar.gz"
        got = state_objects.read(bucket, name)
        if got is None:
            continue  # no stored answers: the nightly pass queues the season
        body = json.dumps(season_answers(got[0], year), sort_keys=True).encode("utf-8")
        write(answers_key(year), body)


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
    seed_copy.copy_past_seasons(base, write)
    seed_copy.copy_past_inputs(base, write)
    copy_tables(base)
    copy_avatars(bucket)
    copy_answers(bucket)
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
