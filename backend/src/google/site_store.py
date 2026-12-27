"""The site bucket in Cloudflare R2, which holds every prepared file a page reads
(amendment A2), and the private bucket.

Google's storage stays the pipeline's store. The ``v2/…`` site blobs,
``hist/…`` and ``home/…`` are written to R2 at the point they are written to
Google's storage, under the same key plus ``.bin``
(``v2/event/2026casj.3f9a0c1b2d4e.bin``); Parquet objects are not. Icon
sheets are written to both (``put_image``). Icon files, live copies and team
part files exist only in R2 (``icons.py``, ``team_parts.py``). The R2 index is ``manifest.bin`` (schema
2, ``team_parts`` split), written after Google's ``manifest.json``.

Two modes, and none without R2 (F5.6):

- ``r2``: ``R2_ACCOUNT_ID``, ``R2_ACCESS_KEY_ID``, ``R2_SECRET_ACCESS_KEY`` and
  ``R2_BUCKET`` are all set; the S3 API at
  ``https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com``. In production they
  are required: a missing one raises ``MissingSetting`` naming it.
- ``fake``: any of them unset in local mode (tests, local runs): writes go
  to the in-memory ``FAKE`` mirror, which tests read.

A failed write raises ``MirrorWriteError``. The callers write objects before
either index, so a failure ends the cycle before ``manifest.json`` or
``manifest.bin`` names an object R2 does not hold. No conditional write is
needed: the pipeline lock makes one writer.

What the fake models, seen and believed (calibration run of Thu
2026-12-10, docs/superpowers/specs/2026-12-07-community-round-1/evidence/
cloudflare-calibration.md):

- seen: Cloudflare caches a stored object only when its name has an
  extension, hence ``.bin``; an overwritten object with ``max-age=60`` was
  served old at the edge for 51 s and new at 62 s; ``If-None-Match`` answers
  304 until the object changes;
- believed (Cloudflare's documentation, not seen here): a new key is
  readable right after its put; an overwrite replaces the object in one step;
  ``DeleteObjects`` accepts keys that do not exist; ``ListObjectsV2`` reports
  ``LastModified`` as the time of the last put; ``CopyObject`` with
  ``MetadataDirective=REPLACE`` sets the given ``Cache-Control``; a
  ``PutObject`` with ``If-Match`` (or ``If-None-Match: *``) is refused with
  412 when the object's ETag differs (or the object exists), which the copy
  record relies on.
"""

import hashlib
import re
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import src.constants as constants
from src import clock, settings
from src.google.team_parts import build_r2_index, index_entry_count, zjson

R2_VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
SUFFIX = ".bin"
INDEX_KEY = "manifest.bin"
CONTENT_TYPE = "application/octet-stream"
IMAGE_TYPE = "image/webp"
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
INDEX_CACHE = "public, max-age=60"
DELETE_BATCH = 1000
# R2 takes at most one write a second to one key and refuses another sooner with 429
# ("Reduce your concurrent request rate for the same object"), which botocore does not
# retry. A botocore retry of a write R2 was still finishing meets it (Tue 12-15 12:59 PT,
# write-failed event/2026ncpem). Such a refusal is tried again after SAME_KEY_WAIT_S, up
# to SAME_KEY_TRIES writes in all, then raised.
SAME_KEY_WAIT_S = 1.5
SAME_KEY_TRIES = 3
# A conditional put (If-Match / If-None-Match) is one try at the client: a library retry of a
# put R2 applied but answered 5xx, or never answered, would send the same condition again and
# meet this writer's own new version as a 412 (the review of pull request 214, H1). On such an
# unknown outcome the writer reads the key's ETag (`conditional_put`) and acts on what it finds,
# up to CONDITIONAL_TRIES puts, CONDITIONAL_WAIT_S apart (R2's one write a second to a key).
CONDITIONAL_TRIES = 5
CONDITIONAL_WAIT_S = 1.5
# The connections an R2 client keeps open: one per put the process makes at a time, so
# no put opens (and pays the handshake of) a connection the pool then discards. The
# pipeline puts COPY_WORKERS at a time; the watcher's upload process sets it to its own
# WATCHER_UPLOAD_WORKERS before its client is made (src/watcher/uploads.py).
POOL_CONNECTIONS = 32

# Entries in the last manifest.bin written by this process (its ``blobs``),
# for the manifest_too_large health check; None before the first write.
last_index_entries: Optional[int] = None


class MirrorWriteError(Exception):
    """A write to (or delete from) the R2 mirror failed."""


class RecordConflict(Exception):
    """A conditional put lost: the object changed since it was read."""


class OutcomeUnknown(Exception):
    """A conditional put was sent and its answer does not say whether it was applied (a 429 or
    5xx answer, a dropped connection, a read time-out)."""


def body_etag(data: bytes) -> str:
    """The ETag R2 gives an object put whole: its MD5, quoted (`state_objects.etag_of`)."""
    return '"' + hashlib.md5(data).hexdigest() + '"'


def conditional_put(
    key: str,
    data: bytes,
    if_match: Optional[str],
    try_once: Callable[[], str],
    etag_now: Callable[[str], Optional[str]],
) -> str:
    """A conditional put decided from what the store holds, the same for R2 and its fake.

    ``try_once`` sends the put once and answers its new ETag, raises ``RecordConflict`` when the
    condition did not hold, or ``OutcomeUnknown``. On an unknown outcome the key's ETag is read:
    the ETag of the bytes sent means the put was applied, and it is this writer's (no other
    writer holds these bytes and this condition); the version written over (``if_match``, or
    absent for a put only where absent) means it was not, and it is sent again; any other is
    another writer's, a conflict. Only these proven states proceed."""
    sent = body_etag(data)
    for attempt in range(CONDITIONAL_TRIES):
        try:
            return try_once()
        except RecordConflict:
            # A try after an unknown outcome refused: the earlier put may have landed late (a
            # slow R2, the second review of pull request 214, M-1). The bytes sent are this
            # writer's; any other version stays another writer's.
            if attempt > 0 and etag_now(key) == sent:
                return sent
            raise
        except OutcomeUnknown as unknown:
            now = etag_now(key)
            # Seen, whatever follows (the second review of pull request 214, L-3).
            outcome = "applied" if now == sent else ("not applied" if now == if_match else "another version")
            print(f"R2 CONDITIONAL PUT {key}: no answer ({unknown}); the store holds {outcome}")
            if now == sent:
                return sent
            if now != if_match:
                raise RecordConflict(
                    f"{key}: another writer's version {now} found after an unknown outcome ({unknown})"
                ) from None
            if attempt + 1 == CONDITIONAL_TRIES:
                raise MirrorWriteError(
                    f"R2 put {key}: not applied after {CONDITIONAL_TRIES} tries ({unknown})"
                ) from None
        time.sleep(CONDITIONAL_WAIT_S)
    raise AssertionError("unreachable: the last try returns or raises")


class LiveCopiesAfterIndexFailed(MirrorWriteError):
    """`publish_index` with ``held``: the index was written (``index_etag``), the live copies
    after it were not."""

    def __init__(self, message: str, index_etag: Optional[str]) -> None:
        super().__init__(message)
        self.index_etag = index_etag


class ForeignBucket(Exception):
    """A request through an R2Mirror's client named a bucket other than the mirror's own."""


def _held_to(bucket: str) -> Callable[..., None]:
    """A botocore `before-parameter-build` handler refusing any request whose `Bucket`, or
    whose `CopySource`'s bucket, is not `bucket`."""

    def refuse_others(params: Dict[str, Any], **kwargs: Any) -> None:
        named = []
        if "Bucket" in params:
            named.append(params["Bucket"])
        if "CopySource" in params:
            source = params["CopySource"]
            named.append(source["Bucket"] if isinstance(source, dict) else str(source).lstrip("/").split("/", 1)[0])
        foreign = [b for b in named if b != bucket]
        if foreign:
            raise ForeignBucket(f"R2 request refused: the client of {bucket!r} names {foreign[0]!r}")

    return refuse_others


def r2_key(key: str) -> str:
    return key + SUFFIX


class FakeMirror:
    """In-memory R2 stand-in: the same calls the S3 mirror answers.

    ``before_put`` hooks ``(key) -> None`` run before each put; one may raise
    to simulate a failed write."""

    def __init__(self) -> None:
        self.objects: Dict[str, bytes] = {}
        self.metadata: Dict[str, Dict[str, str]] = {}
        self.created: Dict[str, datetime] = {}
        self.puts: List[str] = []
        self.copies: List[Tuple[str, str]] = []
        self.gets: List[str] = []
        self.deletes: List[str] = []
        self.before_put: List[Any] = []
        # Keys whose next conditional put is applied and its answer lost (believed of R2).
        self.answer_lost: Set[str] = set()
        self.written_parts: Set[str] = set()
        self.named_parts: Set[str] = set()
        self._lock = threading.Lock()

    def put(
        self,
        key: str,
        data: bytes,
        cache_control: str,
        content_type: str = CONTENT_TYPE,
        if_match: Optional[str] = None,
        if_none_match: bool = False,
    ) -> str:
        if if_match is None and not if_none_match:
            return self._put_once(key, data, cache_control, content_type, None, False)
        return conditional_put(
            key, data, if_match, lambda: self._put_once(key, data, cache_control, content_type, if_match, if_none_match),
            self.etag,
        )

    def _put_once(
        self, key: str, data: bytes, cache_control: str, content_type: str, if_match: Optional[str], if_none_match: bool
    ) -> str:
        for hook in list(self.before_put):
            hook(key)
        with self._lock:
            if if_match is not None and self.etag(key) != if_match:
                raise RecordConflict(f"{key}: ETag is not {if_match}")
            if if_none_match and key in self.objects:
                raise RecordConflict(f"{key}: already exists")
            self.objects[key] = bytes(data)
            self.metadata[key] = {
                "cache_control": cache_control,
                "content_type": content_type,
            }
            self.created[key] = datetime.now(timezone.utc)
            self.puts.append(key)
            # BELIEVED, not seen at R2: a put applied whose answer is lost (a 5xx after the
            # write, a dropped connection). Tests name the key in `answer_lost`.
            if key in self.answer_lost:
                self.answer_lost.discard(key)
                raise OutcomeUnknown(f"{key}: applied, its answer lost")
            return self.etag(key) or ""

    def copy(self, src: str, dst: str, cache_control: str) -> None:
        """A server-side copy with replaced metadata (S3 CopyObject,
        MetadataDirective=REPLACE). ``before_put`` hooks see ``dst``."""
        for hook in list(self.before_put):
            hook(dst)
        with self._lock:
            if src not in self.objects:
                raise KeyError(f"no such object: {src}")
            self.objects[dst] = self.objects[src]
            self.metadata[dst] = {"cache_control": cache_control, "content_type": CONTENT_TYPE}
            self.created[dst] = datetime.now(timezone.utc)
            self.puts.append(dst)
            self.copies.append((src, dst))

    def get(self, key: str) -> Optional[bytes]:
        self.gets.append(key)
        return self.objects.get(key)

    def etag(self, key: str) -> Optional[str]:
        data = self.objects.get(key)
        return None if data is None else '"' + hashlib.md5(data).hexdigest() + '"'

    def get_tagged(self, key: str) -> Optional[Tuple[bytes, str]]:
        """The object and its ETag, or None when absent."""
        self.gets.append(key)
        with self._lock:
            data = self.objects.get(key)
            return None if data is None else (data, self.etag(key) or "")

    def delete(self, keys: List[str]) -> None:
        with self._lock:
            for key in keys:
                self.objects.pop(key, None)
                self.metadata.pop(key, None)
                self.created.pop(key, None)
                self.deletes.append(key)

    def list(self, prefix: str) -> List[Tuple[str, Optional[datetime]]]:
        # Every key under the prefix, sorted, in one answer. SEEN of R2Mirror.list on
        # Thu 2026-12-24: 19,747 keys under v2/team/ in statbotics-site, every page joined,
        # distinct and sorted.
        return [(k, self.created.get(k)) for k in sorted(self.objects) if k.startswith(prefix)]


class R2Mirror:
    """The S3 API of one R2 bucket: the one place any process opens an R2 bucket
    (``tests/test_r2_openers.py`` holds it). Its bucket is fixed when it is made.

    In a process given the match-day rehearsal's settings, a bucket that is not one of the
    rehearsal's two R2 buckets is refused here (``settings.rehearsal_r2_bucket``), before
    the client is made: the rehearsal's R2 key reaches every bucket of the account, so this
    refusal, not the key, keeps the rehearsal out of production's buckets."""

    # The clients one mirror makes, both held to its bucket: the retrying one and the one-try
    # one for conditional puts (`matchday/isolation.py` counts clients by it).
    CLIENTS = 2

    def __init__(self, account_id: str, key_id: str, secret: str, bucket: str, endpoint: Optional[str] = None) -> None:
        self._bucket = settings.rehearsal_r2_bucket(bucket)
        import boto3  # only the r2 mode needs it
        from botocore.config import Config
        from botocore.exceptions import ConnectionError as BotoConnectionError
        from botocore.exceptions import HTTPClientError

        # A put sent whose answer never came (a dropped connection, a read time-out).
        self._no_answer = (HTTPClientError, BotoConnectionError)

        # `endpoint`: a local stand-in in tests; R2's S3 interface otherwise.
        url = endpoint or f"https://{account_id}.r2.cloudflarestorage.com"

        def client(retries: Dict[str, Any]) -> Any:
            return boto3.client(
                "s3",
                endpoint_url=url,
                aws_access_key_id=key_id,
                aws_secret_access_key=secret,
                region_name="auto",
                config=Config(
                    retries=retries,
                    max_pool_connections=POOL_CONNECTIONS,
                    # A silent R2 must fail a gate tick's live-copy sync in seconds,
                    # not botocore's default minute per try.
                    connect_timeout=5,
                    read_timeout=20,
                ),
            )

        self._client = client({"max_attempts": 5, "mode": "standard"})
        # Conditional puts only: one try in all (botocore's `total_max_attempts` counts the
        # first; its `max_attempts` counts retries), so no retry sends a condition again
        # after a put was applied (`conditional_put` decides an unknown outcome from R2).
        self._once = client({"total_max_attempts": 1, "mode": "standard"})
        self.written_parts: Set[str] = set()
        # The team parts the last index this process wrote names.
        self.named_parts: Set[str] = set()
        # Every call, its time and its retries are counted in the run lines.
        from src.failures import figures

        for c in (self._client, self._once):
            figures.count_r2(c)
            # Every request made through this client is held to the bucket the guard passed:
            # a call naming another bucket, as `Bucket` or in a `CopySource`, is refused before
            # it is built, so before any network call. The mirror's own calls name only its
            # bucket. The handler holds the bucket the guard passed, not the attribute, so
            # nothing set on the mirror later can widen it.
            c.meta.events.register("before-parameter-build.s3", _held_to(self._bucket))

    @property
    def bucket(self) -> str:
        """The bucket this client was made for; it cannot be changed after the guard."""
        return self._bucket

    def put(
        self,
        key: str,
        data: bytes,
        cache_control: str,
        content_type: str = CONTENT_TYPE,
        if_match: Optional[str] = None,
        if_none_match: bool = False,
    ) -> Optional[str]:
        """A conditional put's new ETag, as R2 answered it or as the read after an unknown
        outcome proved it (the next condition; `conditional_put`); None for an unconditional
        put."""
        extra: Dict[str, str] = {}
        if if_match is not None:
            extra["IfMatch"] = if_match
        if if_none_match:
            extra["IfNoneMatch"] = "*"
        if extra:
            return conditional_put(
                key, data, if_match, lambda: self._put_conditional_once(key, data, cache_control, content_type, extra),
                self._etag_now,
            )
        for attempt in range(SAME_KEY_TRIES):
            try:
                answer = self._client.put_object(
                    Bucket=self.bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                    CacheControl=cache_control,
                    **extra,
                )
                return str(answer["ETag"]) if extra else None
            except self._client.exceptions.ClientError as e:
                status = e.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if extra and status in (409, 412):
                    raise RecordConflict(f"{key}: {e}") from e
                if status != 429 or attempt + 1 == SAME_KEY_TRIES:
                    raise
                # A refused write was not applied: writing it again is safe, a
                # conditional one included (its condition is judged again).
                # botocore's attempts and Cloudflare's request id: no second writer
                # was found for the refusal of Tue 12-15, so a recurrence is R2's to
                # explain, by the ray.
                meta = e.response.get("ResponseMetadata", {})
                print(
                    f"R2 WRITE REFUSED for {key} (429, one write a second to a key); try {attempt + 2}"
                    f" botocore_retries={meta.get('RetryAttempts')}"
                    f" cf-ray={meta.get('HTTPHeaders', {}).get('cf-ray')}"
                )
                from src.failures import figures

                figures.store_retried("r2")
                time.sleep(SAME_KEY_WAIT_S)
        raise AssertionError("unreachable: the last try returns or raises")

    def _put_conditional_once(
        self, key: str, data: bytes, cache_control: str, content_type: str, extra: Dict[str, str]
    ) -> str:
        """One conditional put: its new ETag; `RecordConflict` when the condition did not
        hold (409, 412); `OutcomeUnknown` when the answer does not say whether it was applied
        (a 429 or 5xx, a dropped connection, a time-out)."""
        try:
            answer = self._once.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=content_type, CacheControl=cache_control, **extra
            )
        except self._once.exceptions.ClientError as e:
            status = e.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if status in (409, 412):
                raise RecordConflict(f"{key}: {e}") from e
            if status == 429 or (status is not None and status >= 500):
                raise OutcomeUnknown(f"answered {status}") from e
            raise
        except self._no_answer as e:
            raise OutcomeUnknown(f"{type(e).__name__}") from e
        return str(answer["ETag"])

    def _etag_now(self, key: str) -> Optional[str]:
        """The key's ETag as R2 holds it now (HEAD); None when absent."""
        try:
            return str(self._client.head_object(Bucket=self.bucket, Key=key)["ETag"])
        except self._client.exceptions.ClientError as e:
            if e.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                return None
            raise

    def get_tagged(self, key: str) -> Optional[Tuple[bytes, str]]:
        try:
            answer = self._client.get_object(Bucket=self.bucket, Key=key)
        except self._client.exceptions.NoSuchKey:
            return None
        return answer["Body"].read(), answer["ETag"]

    def copy(self, src: str, dst: str, cache_control: str) -> None:
        self._client.copy_object(
            Bucket=self.bucket,
            Key=dst,
            CopySource={"Bucket": self.bucket, "Key": src},
            MetadataDirective="REPLACE",
            ContentType=CONTENT_TYPE,
            CacheControl=cache_control,
        )

    def get(self, key: str) -> Optional[bytes]:
        try:
            return self._client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except self._client.exceptions.NoSuchKey:
            return None

    def delete(self, keys: List[str]) -> None:
        for i in range(0, len(keys), DELETE_BATCH):
            batch = keys[i : i + DELETE_BATCH]
            answer = self._client.delete_objects(
                Bucket=self.bucket,
                Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True},
            )
            errors = answer.get("Errors") or []
            if errors:
                raise MirrorWriteError(f"R2 delete failed for {len(errors)} keys: {errors[:3]}")

    def list(self, prefix: str) -> List[Tuple[str, Optional[datetime]]]:
        out: List[Tuple[str, Optional[datetime]]] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents") or []:
                out.append((obj["Key"], obj.get("LastModified")))
        return out


FAKE = FakeMirror()
_r2: Optional[R2Mirror] = None
_r2_lock = threading.Lock()


def reset_fake() -> FakeMirror:
    """A fresh in-memory mirror (tests)."""
    global FAKE, last_index_entries
    FAKE = FakeMirror()
    last_index_entries = None
    return FAKE


def mirror_mode() -> str:
    """``r2`` with the four R2 settings; in production a missing one raises
    ``MissingSetting`` naming it (there is no mode with the mirror off,
    F5.6); ``fake`` in local runs and tests without them."""
    if all(settings.required(v) for v in R2_VARS):
        return "r2"
    return "fake"


# The private bucket (interfaces 2): the failure record and TBA evidence. No
# public address. Production: R2 on R2_PRIVATE_BUCKET with the server's R2
# key; local runs and tests: PRIVATE_FAKE, reset for every test.
PRIVATE_CACHE = "private, max-age=0"
PRIVATE_FAKE = FakeMirror()
_private_r2: Optional[R2Mirror] = None


def reset_private_fake() -> FakeMirror:
    """A fresh in-memory private bucket (tests)."""
    global PRIVATE_FAKE
    PRIVATE_FAKE = FakeMirror()
    return PRIVATE_FAKE


def private() -> Any:
    """The private bucket's client: ``FakeMirror | R2Mirror``."""
    global _private_r2
    if settings.mode() != "production":
        return PRIVATE_FAKE
    with _r2_lock:
        if _private_r2 is None:
            account, key_id, secret, _ = (settings.required(v) for v in R2_VARS)
            _private_r2 = R2Mirror(account, key_id, secret, settings.required("R2_PRIVATE_BUCKET"))
        return _private_r2


def _backend() -> Any:
    """The site bucket's client: ``FAKE`` in local runs and tests, else R2.
    Raises ``MissingSetting`` in production without the R2 settings."""
    global _r2
    if mirror_mode() == "fake":
        return FAKE
    with _r2_lock:
        if _r2 is None:
            _r2 = R2Mirror(*(settings.required(v) for v in R2_VARS))
        return _r2


def _put(key: str, data: bytes, cache_control: str, content_type: str = CONTENT_TYPE) -> None:
    backend = _backend()
    try:
        backend.put(key, data, cache_control, content_type)
    except MirrorWriteError:
        raise
    except Exception as e:
        raise MirrorWriteError(f"R2 put {key} failed: {type(e).__name__}: {e}") from e


def mirror_put(key: str, data: bytes, cache_control: str) -> None:
    """Write the object Google's storage holds at ``key`` to R2 at
    ``key + ".bin"``. Raises MirrorWriteError on failure."""
    _put(r2_key(key), data, cache_control)


def mirror_delete(keys: List[str]) -> None:
    """Delete the R2 copies of Google-storage ``keys``."""
    if not keys:
        return
    backend = _backend()
    try:
        backend.delete([r2_key(k) for k in keys])
    except MirrorWriteError:
        raise
    except Exception as e:
        raise MirrorWriteError(f"R2 delete failed: {type(e).__name__}: {e}") from e


def mirror_get(key: str) -> Optional[bytes]:
    """The R2 copy of Google-storage ``key`` (tests)."""
    return _backend().get(r2_key(key))


def read_index() -> Optional[bytes]:
    """The index (``manifest.bin``) as R2 holds it now; None when absent."""
    return _backend().get(INDEX_KEY)


def index_etag() -> Optional[str]:
    """The ETag of the index (``manifest.bin``) as R2 holds it now; None when absent."""
    got = _backend().get_tagged(INDEX_KEY)
    return None if got is None else got[1]


def publish_index(manifest: Any, bucket: Any = None, held: Optional[Tuple[Optional[str]]] = None) -> Optional[str]:
    """Write the R2 index for a ``manifest.json`` just committed: the team
    part files it names that this process has not written yet, then
    ``manifest.bin``, then the live copies it changes. ``bucket`` is
    Google's bucket the manifest was written to (default: the pipeline's).

    A write that fails is recorded (``write-failed`` with its key) and
    raised: the cycle stops there (F1.1). ``manifest.json`` already names
    the cycle's files; the R2 index, the live copies and the cycle's other
    follow-on files wait for the next cycle, which runs again because no
    snapshot was written. A live-copy sync that fails stops the cycle too,
    and is recorded as ``live-copy-behind`` once the copies have differed
    for 15 minutes (``live_copies_failed``).

    ``held``: for a writer that holds the index alone (the match-day watcher), a one-item
    tuple of the index's ETag as that writer last wrote or read it (None: absent). The
    index is then written only over that version (``IfMatch``, or ``IfNoneMatch`` when
    absent): another writer's index raises ``RecordConflict``, and nothing after it (the
    live copies) is written. Returns the new index's ETag. Without it (the tick), the
    index is written as it always was."""
    from src.google.store_calls import record

    global last_index_entries
    last_index_entries = index_entry_count(manifest)
    backend = _backend()
    index, parts = build_r2_index(manifest)
    for key, data in parts.items():
        # A part this process wrote is skipped only while every index since
        # named it. One the last index left unnamed may have been seen
        # unnamed by the blob collection; written again, its grace starts
        # again (``storage.unnamed_since``).
        if key in backend.written_parts and key in backend.named_parts:
            continue
        try:
            mirror_put(key, data, IMMUTABLE_CACHE)
        except MirrorWriteError:
            record("write-failed", key)
            raise
        backend.written_parts.add(key)
    etag: Optional[str] = None
    try:
        if held is None:
            _put(INDEX_KEY, index, INDEX_CACHE)
        else:
            etag = _put_over(INDEX_KEY, index, INDEX_CACHE, held[0])
    except MirrorWriteError:
        record("write-failed", INDEX_KEY)
        raise
    backend.named_parts = set(parts)
    try:
        result = sync_live_copies(manifest, bucket=bucket)
    except MirrorWriteError as e:
        live_copies_failed(e)
        if held is not None:
            raise LiveCopiesAfterIndexFailed(str(e), etag) from e
        raise
    live_copies_synced(result)
    return etag


def _put_over(key: str, data: bytes, cache_control: str, etag: Optional[str]) -> str:
    """Write ``key`` only over the version ``etag`` (None: only where absent); its new
    ETag. Another version raises ``RecordConflict``; any other failure ``MirrorWriteError``."""
    backend = _backend()
    try:
        return str(backend.put(key, data, cache_control, CONTENT_TYPE, if_match=etag, if_none_match=etag is None))
    except (MirrorWriteError, RecordConflict):
        raise
    except Exception as e:
        raise MirrorWriteError(f"R2 put {key} failed: {type(e).__name__}: {e}") from e


# ------------------------------------------------------------- live copies
#
# A live copy is a copy of a prepared file at the fixed address
# ``live/{logical path}.bin``, so a page can read a file that may still
# change with one conditional request instead of the index and then the
# versioned object. The live set is exactly: every event of a live year while
# it is unsettled (src/site/freshness.py), the current season's 11 season
# parts and its top-100 file, and each live year's season figures file. Live copies and the copy record exist only in
# R2. The copy record says which version each live copy holds, so a sync
# copies only what changed, in this process or any earlier one.

LIVE_PREFIX = "live/"
LIVE_CACHE = "public, max-age=60"
RECORD_KEY = "live/_record.bin"
RECORD_CACHE = "private, max-age=0"
COPY_WORKERS = 32
RECORD_RETRIES = 5
# A record entry for a live copy whose version is not known (another sync
# wrote the record meanwhile): never equal to a versioned key.
UNKNOWN_VERSION = "unknown"


def live_key(path: str) -> str:
    return LIVE_PREFIX + path + SUFFIX


def _now_ms() -> int:
    """The live set's clock: the calendar clock in ms (which events are unsettled)."""
    return clock.now_ms()


def _wall_ms() -> int:
    """The 15-minute bound's clock: the wall clock in ms. ``behind_since`` and
    ``LIVE_BEHIND_MS`` count how long the copies have differed, in wall time, whatever
    the calendar clock reads."""
    return int(clock.wall_now().timestamp() * 1000)


def _season_live_paths(curr_year: int) -> List[str]:
    from src.google.team_parts import TEAM_PART_STARTS

    paths = [f"team_years/{curr_year}.limit=100.metric=epa"]
    paths += [f"team_years/{curr_year}.part={start}" for start in TEAM_PART_STARTS]
    return paths


def desired_live_copies(
    blobs: Dict[str, str],
    events_by_year: Dict[int, List[Dict[str, Any]]],
    curr_year: int,
    now_ms: int,
) -> Dict[str, str]:
    """The live set at ``now_ms``: logical path -> the versioned key its live
    copy must hold. ``events_by_year`` holds the live years' events only; each
    live year's season figures file ``season_figures/{year}`` has a live copy at
    all times, as an unsettled event's page reads it beside its event's."""
    from src.site.freshness import event_window

    out: Dict[str, str] = {}
    for path in _season_live_paths(curr_year):
        if path in blobs:
            out[path] = blobs[path]
    for year in sorted({curr_year} | set(events_by_year)):
        path = f"season_figures/{year}"
        if path in blobs:
            out[path] = blobs[path]
    for events in events_by_year.values():
        for event in events:
            path = f"event/{event.get('key')}"
            window = event_window(event.get("start_date"), event.get("end_date"))
            if window is None or path not in blobs:
                continue
            if window[0] <= now_ms < window[1]:
                out[path] = blobs[path]
    return out


class LiveCopies:
    """The copy record's content: the version each live copy holds, and
    since when (ms) a sync has failed to bring the copies in line with the
    index, None while they are in line. The previous release reads only
    ``copies``."""

    def __init__(self, copies: Dict[str, str], behind_since: Optional[int]) -> None:
        self.copies = copies
        self.behind_since = behind_since


def _read_record(backend: Any) -> Tuple[Optional[LiveCopies], Optional[str]]:
    """(the copy record, its ETag); (None, None) when absent."""
    tagged = backend.get_tagged(RECORD_KEY)
    if tagged is None:
        return None, None
    import orjson

    raw, etag = tagged
    body = orjson.loads(zlib.decompress(raw))
    since = body.get("behind_since")
    return LiveCopies(dict(body["copies"]), None if since is None else int(since)), etag


def _record_body(record: LiveCopies) -> bytes:
    body: Dict[str, Any] = {"copies": dict(sorted(record.copies.items()))}
    if record.behind_since is not None:
        body["behind_since"] = record.behind_since
    return zjson(body)


def _write_record(
    backend: Any, record: LiveCopies, etag: Optional[str], touched: List[str]
) -> None:
    """Write the record only if it is still the one this sync read (a
    conditional put on its ETag, or on its absence). Two processes sync at
    once during a rebuild (a reprocess job and the service's gate); the
    copies they make land in either order, so a record written blindly could
    name a version the live copy no longer holds. When the put loses, this
    sync re-reads the record and marks every path it copied or deleted
    UNKNOWN_VERSION, which never equals a versioned key: the next sync by
    either process copies that path again, or deletes it if it left the
    live set; the earlier of the two ``behind_since`` stays. Raises
    MirrorWriteError when the put fails, or loses RECORD_RETRIES + 1 times."""
    body = record
    for _ in range(1 + RECORD_RETRIES):
        try:
            backend.put(
                RECORD_KEY,
                _record_body(body),
                RECORD_CACHE,
                CONTENT_TYPE,
                if_match=etag,
                if_none_match=etag is None,
            )
            return
        except RecordConflict:
            current, etag = _read_record(backend)
            copies = dict(current.copies) if current else {}
            copies.update({p: UNKNOWN_VERSION for p in touched})
            since = [s for s in (record.behind_since, current and current.behind_since) if s]
            body = LiveCopies(copies, min(since) if since else None)
        except MirrorWriteError:
            raise
        except Exception as e:
            raise MirrorWriteError(f"copy record write: {type(e).__name__}: {e}") from e
    else:
        raise MirrorWriteError(f"copy record: lost the conditional write {1 + RECORD_RETRIES} times")


def _live_events(manifest: Any, now_ms: int, bucket: Any) -> Dict[int, List[Dict[str, Any]]]:
    """The live years' event lists, from Google's ``events/{year}`` files
    the manifest names. The trailing season counts while its window is open."""
    import orjson

    from src.data import trailing

    curr = constants.CURR_YEAR
    years = [curr]
    now = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
    if trailing.trailing_window_open(now):
        years.append(curr - 1)
    out: Dict[int, List[Dict[str, Any]]] = {}
    for year in years:
        key = manifest.blobs.get(f"events/{year}")
        if key is None:
            continue
        if bucket is None:
            from src.google import storage  # storage imports this module

            bucket = storage._bucket()
        body = orjson.loads(zlib.decompress(bucket.blob(key).download_as_bytes()))
        out[year] = list(body.get("events") or [])
    return out


# A live copy that differs from the index is repaired at the next tick, and is
# a failure once it has differed this long (F1.5).
LIVE_BEHIND_MS = 15 * 60 * 1000


class LiveCopiesBehind(MirrorWriteError):
    """Some live copies could not be copied or deleted; the copy record was
    written for the rest and says since when the copies have differed."""

    def __init__(self, message: str, since_ms: int) -> None:
        super().__init__(message)
        self.since_ms = since_ms


def sync_live_copies(
    manifest: Any,
    now_ms: Optional[int] = None,
    bucket: Any = None,
    record: Optional[Tuple[Optional[LiveCopies], Optional[str]]] = None,
    desired: Optional[Dict[str, str]] = None,
) -> Dict[str, int]:
    """Bring the live copies in line with ``manifest`` at ``now_ms``: copy
    each live-set file whose version differs from the copy record, delete the
    live copies of files that left the live set, then write the record.
    ``record`` is the copy record and its ETag when the caller read it before
    the index (see sync_live_copies_at_gate); otherwise it is read here.
    ``desired`` is the live set the caller already computed from ``manifest`` at
    ``now_ms`` (``desired_live_copies``), so the events lists are not read twice.

    A failed copy or delete raises LiveCopiesBehind after the record is
    written for everything that succeeded, with ``behind_since`` (kept from
    an earlier failed sync, else now), so the failed path keeps its old
    record entry and the next sync repeats it. A sync that succeeds drops
    ``behind_since``. A failed read, or a record write that fails, raises
    at once."""
    backend = _backend()
    now_ms = _now_ms() if now_ms is None else now_ms
    stored, etag = record if record is not None else _read_record(backend)
    copies = dict(stored.copies) if stored else {}
    was_behind = stored.behind_since if stored else None
    if desired is None:
        desired = desired_live_copies(
            manifest.blobs, _live_events(manifest, now_ms, bucket), constants.CURR_YEAR, now_ms
        )

    to_copy = sorted(p for p, key in desired.items() if copies.get(p) != key)
    to_delete = sorted(p for p in copies if p not in desired)
    failed: List[str] = []

    def copy_one(path: str) -> Optional[str]:
        try:
            backend.copy(r2_key(desired[path]), live_key(path), LIVE_CACHE)
            return None
        except Exception as e:
            return f"{live_key(path)}: {type(e).__name__}: {e}"

    copied = 0
    if to_copy:
        with ThreadPoolExecutor(max_workers=COPY_WORKERS) as executor:
            for path, error in zip(to_copy, executor.map(copy_one, to_copy)):
                if error is None:
                    copies[path] = desired[path]
                    copied += 1
                else:
                    failed.append(error)

    deleted = 0
    if to_delete:
        try:
            backend.delete([live_key(p) for p in to_delete])
            for path in to_delete:
                copies.pop(path)
            deleted = len(to_delete)
        except Exception as e:
            failed.append(f"delete of {len(to_delete)} live copies: {type(e).__name__}: {e}")

    behind_since = (was_behind or _wall_ms()) if failed else None
    if copies != (stored.copies if stored else {}) or behind_since != was_behind:
        touched = [p for p in to_copy if copies.get(p) == desired[p]] + [
            p for p in to_delete if p not in copies
        ]
        _write_record(backend, LiveCopies(copies, behind_since), etag, touched)
    if failed:
        assert behind_since is not None
        raise LiveCopiesBehind(f"live copies failed: {'; '.join(failed[:3])}", behind_since)
    return {"copied": copied, "deleted": deleted}


def live_copies_synced(result: Dict[str, int]) -> None:
    from src import failures  # failures reads the private bucket through this module

    failures.count("live_copied", result["copied"])
    failures.count("live_deleted", result["deleted"])
    if result["copied"] or result["deleted"]:
        print(f"LIVE COPIES copied={result['copied']} deleted={result['deleted']}")


def live_copies_failed(e: BaseException) -> None:
    """A sync that failed, in the running entry point's run of the failure
    record: logged at once; recorded as ``live-copy-behind`` (subject
    ``live``) once the copies have differed for LIVE_BEHIND_MS, or at once
    when the sync could not even read or write its copy record (the time
    they started to differ is not known then)."""
    from src import failures  # failures reads the private bucket through this module

    print(f"LIVE COPIES FAILED: {type(e).__name__}: {e}")
    if isinstance(e, LiveCopiesBehind) and _wall_ms() - e.since_ms < LIVE_BEHIND_MS:
        print(f"LIVE COPIES behind since {e.since_ms}; repaired at the next tick")
        return
    failures.current().fail("live-copy-behind", "live")


def sync_live_copies_at_gate(read_manifest: Callable[[], Any]) -> None:
    """The gate call's sync: read the copy record first, then the index
    (``read_manifest``), then sync. An index read after the record is at
    least as new as every sync that record reflects; and if another process
    syncs a newer index in between, it rewrites the record, so this sync's
    conditional record write loses and marks what it touched unknown rather
    than recording an older version. A copy or delete that fails does not
    fail the tick: the next tick repairs it, and it is a failure once the
    copies have differed for 15 minutes (live_copies_failed, F1.5). A read
    of the index that fails goes up (the gate records it)."""
    backend = _backend()
    record = _read_record(backend)
    manifest = read_manifest()
    if manifest is None:
        return
    try:
        result = sync_live_copies(manifest, record=record)
    except MirrorWriteError as e:
        live_copies_failed(e)
        return
    live_copies_synced(result)


def put_image(key: str, data: bytes, bucket: Any = None) -> bool:
    """Write an immutable WebP image to R2, then Google's storage, at ``key``
    (its name ends in ``.webp``; no ``.bin`` is added). False (nothing
    written) when Google's storage already holds an object at ``key``: the
    name is the hash of the bytes, so it holds these bytes. ``bucket``:
    Google's bucket (default: the pipeline's)."""
    if bucket is None:
        from src.google import storage  # storage imports this module

        bucket = storage._bucket()
    if bucket.get_blob(key) is not None:
        return False
    _put(key, data, IMMUTABLE_CACHE, IMAGE_TYPE)
    blob = bucket.blob(key)
    blob.cache_control = IMMUTABLE_CACHE
    blob.upload_from_string(data, IMAGE_TYPE)
    return True


def delete_images(keys: List[str]) -> None:
    """Delete images (full keys, ``.webp`` included) from R2."""
    if not keys:
        return
    backend = _backend()
    try:
        backend.delete(list(keys))
    except MirrorWriteError:
        raise
    except Exception as e:
        raise MirrorWriteError(f"R2 delete failed: {type(e).__name__}: {e}") from e


TEAM_PART_PREFIX = "v2/manifest/teams/"


def list_team_parts() -> List[Tuple[str, Optional[datetime]]]:
    """The team part files in R2 (they live only there): (key without
    ``.bin``, the time of its last put)."""
    return [(k[: -len(SUFFIX)], created) for k, created in _backend().list(TEAM_PART_PREFIX)]


def delete_team_parts(keys: List[str]) -> None:
    """Delete team part files (keys without ``.bin``) from R2; this process
    writes them again when an index names them again."""
    mirror_delete(keys)
    _backend().written_parts.difference_update(keys)


# TBA evidence (interfaces 2, F2.5) in the private bucket:
# ``evidence/tba/{YYYY-MM-DD}/{path}.{sha256 first 12}.json``.
EVIDENCE_PREFIX = "evidence/tba/"
_EVIDENCE_SUFFIX = re.compile(r"\.[0-9a-f]{12}\.json$")
_SEASON_SEGMENT = re.compile(r"\d{4}(?:[a-z0-9]+)?")
_DATE = re.compile(r"(\d{4})-\d{2}-\d{2}")


def evidence_season(key: str) -> Optional[int]:
    """An evidence object's season: the year of the first event key or
    ``{year}`` segment of its TBA path, else the year of its date. None for
    a key of another shape (kept, and named by the blob collection)."""
    if not key.startswith(EVIDENCE_PREFIX):
        return None
    day, _, path = key[len(EVIDENCE_PREFIX) :].partition("/")
    for segment in _EVIDENCE_SUFFIX.sub("", path).split("/"):
        if _SEASON_SEGMENT.fullmatch(segment):
            return int(segment[:4])
    date = _DATE.fullmatch(day)
    return int(date.group(1)) if date else None


def gc_evidence(live_seasons: Set[int], dry_run: bool) -> Dict[str, int]:
    """Delete the TBA evidence of every season that is not live (its season
    has closed). Returns counts; a key of an unknown shape is kept and
    printed."""
    bucket = private()
    listed = [k for k, _ in bucket.list(EVIDENCE_PREFIX)]
    stale = []
    for key in listed:
        season = evidence_season(key)
        if season is None:
            print(f"GC evidence: kept {key}, its season is not known")
        elif season not in live_seasons:
            stale.append(key)
    if stale and not dry_run:
        bucket.delete(stale)
    return {"scanned": len(listed), "deleted": len(stale)}


def get_fixed(key: str) -> Optional[bytes]:
    """The bytes of a fixed-name prepared file (``home/…``, ``icons/…``) in
    Google's storage, or None when absent."""
    from src.google import storage  # storage imports this module

    blob = storage._bucket().get_blob(key)
    if blob is None:
        return None
    return blob.download_as_bytes()


def put_fixed(
    key: str,
    data: bytes,
    cache_control: str,
    content_type: str = CONTENT_TYPE,
) -> bool:
    """Write a fixed-name prepared file to R2, then Google's storage; False
    (nothing written) when Google's storage already holds these bytes.

    R2 is written first so Google's copy changes only after R2 holds the
    bytes: a failed R2 write leaves Google's copy old, and the next attempt
    finds it different and writes both. That keeps the cheap skip (one read
    of Google's storage, none of R2) and still converges."""
    import base64
    import hashlib

    from src.google import storage  # storage imports this module

    bucket = storage._bucket()
    live = bucket.get_blob(key)
    md5 = base64.b64encode(hashlib.md5(data).digest()).decode("ascii")
    if live is not None and live.md5_hash == md5:
        return False
    mirror_put(key, data, cache_control)
    blob = bucket.blob(key)
    blob.cache_control = cache_control
    blob.upload_from_string(data, content_type)
    return True
