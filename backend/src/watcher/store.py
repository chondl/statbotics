"""The watcher's store: its objects in the private R2 bucket, read and written by ETag
(the match-day watcher's design details, "Interfaces between the units", the store).

Keys: ``watcher/manifest.json`` (one whatever the season, ``files.manifest_key``; the
record of what was published), ``watcher/{year}/frozen.json.zst``,
``state/row_store/main/{year}/{table}.json`` and ``state/row_store/main/owed.json`` (the row
store's records, written by ``src/row_store/record.py`` when the process's
``ROW_STORE_RECORDS`` is ``r2``), ``watcher/parquet/{year}/{table}.parquet``,
``watcher/parquet/past/team_years.parquet`` (``src/watcher/seed_copy.py``) and
``watcher/calendar.json`` (the grant's).

The guarantees (no older copy used, every write conditional, a failure recorded with its
key) and their code are in ``src/google/state_objects.py``, section "The same objects in the
private R2 bucket", which the row store's records share: the records are the tick's code
too, and no module of the tick imports this package. The bucket is opened only through
``site_store.private()``, an ``R2Mirror`` in production and ``site_store.PRIVATE_FAKE`` in
local runs and tests.
"""

from typing import Optional, Set

from src.google import site_store, state_objects

Stored = state_objects.Stored
StoreConflict = state_objects.StoreConflict
StoreFailed = state_objects.StoreFailed

CONTENT_TYPE = site_store.CONTENT_TYPE


def read(key: str) -> Optional[Stored]:
    """The live copy of ``key`` and its ETag; None when absent. A read that fails after the
    client's tries, or answered with a copy this process has written over, is recorded
    ``read-failed`` with the key and raised as ``StoreFailed``."""
    return state_objects.read_r2(key)


def keys(prefix: str) -> Set[str]:
    """Every key under ``prefix`` (one listing)."""
    return {k for k, _ in site_store.private().list(prefix)}


def write(key: str, body: bytes, if_match: Optional[str]) -> str:
    """Returns the new ETag. if_match None writes only when the key is absent.
    Raises StoreConflict on a precondition failure, StoreFailed after the client's tries."""
    return state_objects.write_r2(key, body, if_match, CONTENT_TYPE)
