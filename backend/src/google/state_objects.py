"""The pipeline's own objects in Google's storage that it writes and reads
back: how they are read and written so a read never gets an older copy.

The bucket is publicly readable, and Google's storage may serve a cached copy
of a publicly readable object that allows caching: "downloads might continue
to receive earlier versions of an object, even after uploading a newer
version" (its documentation, "Consistency"). With no ``Cache-Control`` set,
such an object is served ``public, max-age=3600``. On Tue 12-15 a tick read
``state/snapshot.2027`` four minutes after a full cycle wrote it and got the
earlier generation, most likely from that cache.

So these objects are:

- **read by generation**: a metadata call (strongly consistent, never
  cached) names the live generation, and the download names that generation
  (a different address from the unpinned one). Two store calls, each counted
  by the store figures (``figures.count_gcs`` on the client's session), as
  ``storage.update_manifest``'s read is. A download whose answer names
  another generation, a generation gone between the two calls (a newer write
  replaced it), or a live generation older than one this process wrote, is
  ``StaleRead``: the caller records ``read-failed`` naming the object and
  stops, never using older bytes.
- **written ``Cache-Control: no-store``** (``NO_STORE``), so no cache holds
  them at all. A test checks every write under ``READ_BACK`` through the test
  fake (``tests/conftest.py``).

``READ_BACK`` lists their names: the snapshots and every other ``state/``
object, the TBA cache archives, ``trailing/status.json`` and
``manifest.json``.

The same guarantees for objects of the private R2 bucket, by ETag in place of
generation (``read_r2``, ``write_r2``), are in the section below: the watcher's
store (``src/watcher/store.py``) and, in a process whose
``settings.records_store()`` is ``r2``, the row store's last-sent records
(``src/row_store/record.py``) use them. They live here, not in the watcher's
package, because the records are the tick's code too, and no module of the tick
imports the watcher.
"""

import hashlib
from typing import Any, Callable, Dict, NamedTuple, Optional, Set, Tuple

from google.api_core.exceptions import NotFound

NO_STORE = "no-store"

# Prefixes (and whole names) of the objects this module covers.
READ_BACK = ("state/", "tba-cache/", "trailing/", "manifest.json")


def reads_back(name: str) -> bool:
    return name.startswith(READ_BACK)


class StaleRead(Exception):
    """A read of a read-back object would have returned an older copy."""


# The newest generation of each object this process wrote.
_written: Dict[str, int] = {}


def wrote(name: str, generation: Optional[int]) -> None:
    """Note a generation of ``name`` this process wrote (the generation the
    write's answer named)."""
    if generation is None:
        return
    generation = int(generation)
    if generation > _written.get(name, 0):
        _written[name] = generation


def forget(name: str) -> None:
    """Drop the generation noted for ``name``, an object this process
    deleted (the snapshot's temporary object)."""
    _written.pop(name, None)


def check_generation(name: str, generation: int) -> None:
    """``StaleRead`` when ``generation`` is older than one this process
    wrote of ``name``."""
    floor = _written.get(name)
    if floor is not None and int(generation) < floor:
        raise StaleRead(f"{name}: live generation {generation} is older than {floor}, written by this process")


def live_generation(bucket: Any, name: str) -> Optional[int]:
    """The live generation of ``name`` from a metadata call; None when the
    object does not exist."""
    live = bucket.get_blob(name)
    if live is None:
        return None
    check_generation(name, live.generation)
    return int(live.generation)


class Replaced(StaleRead):
    """The generation asked for was replaced between the metadata call and
    the download: another writer wrote the object (a reprocess job and the
    service's tick, say). Not an older copy; ``read`` reads again."""


# How many times ``read`` takes the live generation when a concurrent writer
# keeps replacing it.
READ_TRIES = 3


def download_generation(bucket: Any, name: str, generation: int) -> bytes:
    """The bytes of one generation of ``name``. ``Replaced`` when it is gone
    (replaced since its metadata was read); ``StaleRead`` when the answer
    names another generation."""
    blob = bucket.blob(name, generation=generation)
    try:
        raw = blob.download_as_bytes()
    except NotFound as e:
        raise Replaced(f"{name}: generation {generation} was replaced during the read") from e
    if blob.generation is None or int(blob.generation) != generation:
        raise StaleRead(f"{name}: asked for generation {generation}, the answer was {blob.generation}")
    return raw


def read(bucket: Any, name: str) -> Optional[Tuple[bytes, int]]:
    """(bytes, generation) of the live generation of ``name``; None when it
    does not exist. A generation replaced during the read is read again at
    the new live generation, ``READ_TRIES`` times in all; replaced at every
    try is ``StaleRead``."""
    for _ in range(READ_TRIES):
        generation = live_generation(bucket, name)
        if generation is None:
            return None
        try:
            return download_generation(bucket, name, generation), generation
        except Replaced:
            continue
    raise StaleRead(f"{name}: replaced during each of {READ_TRIES} reads")


# Objects this process keeps parsed between reads: name -> (generation, value). A read
# still asks the live generation (one metadata call), so a write by another process (a
# second instance, a job) is never missed; only the download and the parse are saved
# while the live generation is the one held.
_held: Dict[str, Tuple[int, Any]] = {}


def read_held(bucket: Any, name: str, parse: Callable[[bytes], Any]) -> Optional[Any]:
    """``parse`` of the live generation of ``name``, or None when it does not exist: as
    ``read``, but the parsed value is kept, and given again while the live generation is
    the one it was parsed from (or written as, ``hold``). The value is shared: callers
    copy what they change."""
    for _ in range(READ_TRIES):
        generation = live_generation(bucket, name)
        if generation is None:
            _held.pop(name, None)
            return None
        held = _held.get(name)
        if held is not None and held[0] == generation:
            return held[1]
        try:
            raw = download_generation(bucket, name, generation)
        except Replaced:
            continue
        value = parse(raw)
        _held[name] = (generation, value)
        return value
    raise StaleRead(f"{name}: replaced during each of {READ_TRIES} reads")


def hold(name: str, generation: Optional[int], value: Any) -> None:
    """Keep ``value`` as the parsed ``generation`` of ``name``, which this process just
    wrote; without a generation, forget it (the next read downloads)."""
    if generation is None:
        _held.pop(name, None)
    else:
        _held[name] = (int(generation), value)


def release(name: str) -> None:
    """Forget the value held for ``name`` (a write that may or may not have landed)."""
    _held.pop(name, None)


def upload(bucket: Any, name: str, data: Any, content_type: str, **kwargs: Any) -> Any:
    """Write ``name`` ``no-store`` and note the generation written; returns
    the blob. ``kwargs`` go to ``upload_from_string``
    (``if_generation_match``)."""
    blob = bucket.blob(name)
    blob.cache_control = NO_STORE
    blob.upload_from_string(data, content_type, **kwargs)
    wrote(name, blob.generation)
    return blob


# --- The same objects in the private R2 bucket, read and written by ETag -----------------
#
# The watcher keeps its state in the private bucket (the match-day watcher's design,
# "Differences from the code as built", item 3), and the row store's last-sent records and
# ledger there when ``settings.records_store()`` is ``r2``. R2 has no generations; its
# guarantees here are made with ETags:
#
# - **No older copy is used.** Every read goes to the bucket through the S3 interface
#   (``site_store.private()``, an ``R2Mirror``; no address of the private bucket is cached
#   anywhere: it has no public address). R2 is strongly consistent, believed (Cloudflare's
#   documentation); still, a read answered with a copy this process has since replaced (an
#   ETag it wrote over) is ``read-failed`` naming the key and ``StoreFailed``, never a use of
#   the older bytes. Held values (``held_r2``) are only the copies this process itself read
#   or wrote, and every write is conditional on the ETag held, so another process's write
#   since makes the next write a ``StoreConflict``.
# - **Every write is conditional**: on the ETag given (``If-Match``), or on the key being
#   absent (``If-None-Match: *``). A precondition that fails is ``StoreConflict``, never read
#   again and applied again here.
# - **A failure is recorded with its key**: a read or write that still fails after the
#   client's own tries (botocore's, and ``R2Mirror``'s for one write a second to a key) is
#   recorded in the running entry point's run (``read-failed``, ``write-failed``, the key as
#   its subject, ``store_calls.record``) and raised as ``StoreFailed``.
#
# The ETag a write returns is the quoted MD5 of the body: R2 answers a single-part
# ``PutObject`` with that ETag (believed, Cloudflare's documentation; ``FakeMirror`` does the
# same), and ``R2Mirror.put`` does not hand the answer's ETag back.


class Stored(NamedTuple):
    """An object of the private bucket and its ETag."""

    body: bytes
    etag: str


class StoreConflict(Exception):
    """A conditional write lost: the object is not the copy the write was conditional on."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


class StoreFailed(Exception):
    """A read or write of the private bucket that failed after the client's tries, or a read
    answered with an older copy; recorded with its key before it is raised."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


# Per key, the ETags this process wrote over (a read answered with one is an older copy).
_replaced_r2: Dict[str, Set[str]] = {}


def etag_of(body: bytes) -> str:
    """The ETag R2 gives an object written in one ``PutObject``: its MD5, quoted."""
    return '"' + hashlib.md5(body).hexdigest() + '"'


def _private() -> Any:
    from src.google import site_store  # site_store's module reads settings at call time

    return site_store.private()


def _failed(kind: str, key: str, message: str) -> StoreFailed:
    from src.google import store_calls

    store_calls.record(kind, key)
    return StoreFailed(message, key)


def read_r2(key: str) -> Optional[Stored]:
    """The live copy of ``key`` in the private bucket and its ETag; None when absent."""
    try:
        got = _private().get_tagged(key)
    except Exception as e:
        raise _failed("read-failed", key, f"{key}: could not be read ({type(e).__name__})") from e
    if got is None:
        return None
    body, etag = got
    if etag in _replaced_r2.get(key, set()):
        raise _failed("read-failed", key, f"{key}: the answer is the copy {etag} this process wrote over")
    return Stored(body=body, etag=etag)


def write_r2(key: str, body: bytes, if_match: Optional[str], content_type: str) -> str:
    """Write ``key`` ``no-store``, conditional on ``if_match`` (None: only when the key is
    absent); returns the new ETag. ``StoreConflict`` when the condition fails,
    ``StoreFailed`` (recorded) when the write fails."""
    from src.google import site_store

    try:
        _private().put(
            key, body, NO_STORE, content_type, if_match=if_match, if_none_match=if_match is None
        )
    except site_store.RecordConflict as e:
        raise StoreConflict(
            f"{key}: not written, the object is not {'absent' if if_match is None else if_match}", key
        ) from e
    except Exception as e:
        raise _failed("write-failed", key, f"{key}: could not be written ({type(e).__name__})") from e
    etag = etag_of(body)
    if key in _replaced_r2:
        _replaced_r2[key].discard(etag)
    if if_match is not None and if_match != etag:
        # Only a key written over holds an entry (a key written once, a journal part, none).
        _replaced_r2.setdefault(key, set()).add(if_match)
    return etag


class Held(NamedTuple):
    """A parsed copy this process read or wrote, with its ETag (None: known absent)."""

    etag: Optional[str]
    value: Any


# key -> the copy this process last read or wrote.
_held_r2: Dict[str, Held] = {}


def held_r2(key: str) -> Optional[Held]:
    return _held_r2.get(key)


def hold_r2(key: str, etag: Optional[str], value: Any) -> None:
    _held_r2[key] = Held(etag, value)


def release_r2(key: str) -> None:
    _held_r2.pop(key, None)


def release_r2_under(prefix: str) -> None:
    """Forget every copy held under ``prefix``: the next read of each goes to the bucket."""
    for key in [k for k in _held_r2 if k.startswith(prefix)]:
        del _held_r2[key]


def reset_for_tests() -> None:
    _written.clear()
    _held.clear()
    _replaced_r2.clear()
    _held_r2.clear()
