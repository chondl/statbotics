"""The Cloudflare R2 mirror of the site's prepared files (amendment A2).

Google's storage stays the pipeline's store and keeps every object it holds
today. Every object a page reads (``v2/…`` site blobs, ``hist/…``,
``home/…``, ``icons/…``) is also written to R2 at the point it is written to
Google's storage, under the same key plus ``.bin``
(``v2/event/2026casj.3f9a0c1b2d4e.bin``). Parquet objects are not mirrored.
The R2 index is ``manifest.bin`` (schema 2, ``team_parts`` split, see
``team_parts.py``), written after Google's ``manifest.json``; team part files
exist only in R2.

Three modes:

- ``r2``: ``R2_ACCOUNT_ID``, ``R2_ACCESS_KEY_ID``, ``R2_SECRET_ACCESS_KEY`` and
  ``R2_BUCKET`` are all set; the S3 API at
  ``https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com``.
- ``fake``: any of them unset and ``PROD`` false (tests, local runs): writes
  go to the in-memory ``FAKE`` mirror, which tests read.
- ``off``: any of them unset in production: every call is a no-op, so a
  service deployed without the R2 secrets runs exactly as before.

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
  ``LastModified`` as the time of the last put.
"""

import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from src.constants import PROD
from src.google.team_parts import build_r2_index, index_entry_count

R2_VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
SUFFIX = ".bin"
INDEX_KEY = "manifest.bin"
CONTENT_TYPE = "application/octet-stream"
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
INDEX_CACHE = "public, max-age=60"
DELETE_BATCH = 1000

# Entries in the last manifest.bin written by this process (its ``blobs``),
# for the manifest_too_large health check; None before the first write.
last_index_entries: Optional[int] = None


class MirrorWriteError(Exception):
    """A write to (or delete from) the R2 mirror failed."""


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
        self.deletes: List[str] = []
        self.before_put: List[Any] = []
        self.written_parts: Set[str] = set()
        self._lock = threading.Lock()

    def put(self, key: str, data: bytes, cache_control: str) -> None:
        for hook in list(self.before_put):
            hook(key)
        with self._lock:
            self.objects[key] = bytes(data)
            self.metadata[key] = {
                "cache_control": cache_control,
                "content_type": CONTENT_TYPE,
            }
            self.created[key] = datetime.now(timezone.utc)
            self.puts.append(key)

    def get(self, key: str) -> Optional[bytes]:
        return self.objects.get(key)

    def delete(self, keys: List[str]) -> None:
        with self._lock:
            for key in keys:
                self.objects.pop(key, None)
                self.metadata.pop(key, None)
                self.created.pop(key, None)
                self.deletes.append(key)

    def list(self, prefix: str) -> List[Tuple[str, Optional[datetime]]]:
        return [(k, self.created.get(k)) for k in sorted(self.objects) if k.startswith(prefix)]


class R2Mirror:
    """The S3 API of one R2 bucket."""

    def __init__(self, account_id: str, key_id: str, secret: str, bucket: str) -> None:
        import boto3  # only the r2 mode needs it
        from botocore.config import Config

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=key_id,
            aws_secret_access_key=secret,
            region_name="auto",
            config=Config(
                retries={"max_attempts": 5, "mode": "standard"},
                max_pool_connections=32,
            ),
        )
        self.written_parts: Set[str] = set()

    def put(self, key: str, data: bytes, cache_control: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=CONTENT_TYPE,
            CacheControl=cache_control,
        )

    def get(self, key: str) -> Optional[bytes]:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except self.client.exceptions.NoSuchKey:
            return None

    def delete(self, keys: List[str]) -> None:
        for i in range(0, len(keys), DELETE_BATCH):
            batch = keys[i : i + DELETE_BATCH]
            answer = self.client.delete_objects(
                Bucket=self.bucket,
                Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True},
            )
            errors = answer.get("Errors") or []
            if errors:
                raise MirrorWriteError(f"R2 delete failed for {len(errors)} keys: {errors[:3]}")

    def list(self, prefix: str) -> List[Tuple[str, Optional[datetime]]]:
        out: List[Tuple[str, Optional[datetime]]] = []
        paginator = self.client.get_paginator("list_objects_v2")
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
    if all(os.getenv(v) for v in R2_VARS):
        return "r2"
    return "off" if PROD else "fake"


class MirrorSettingsError(Exception):
    """A job would run with the R2 mirror off while the service has it on."""


# Set on a reprocess job by `make reprocess-year`: the service's mirror mode
# as its /info R2_MIRROR reported it when the job was made.
SERVICE_MODE_VAR = "SERVICE_R2_MIRROR"


def require_service_mirror_mode() -> None:
    """Fail before any work when the service has the R2 mirror on and this
    process would run with it off: its writes would reach Google's storage
    only, and the R2 index would later name objects R2 lacks. Names the
    missing variables. No check when SERVICE_R2_MIRROR is unset (the service
    itself, tests, local runs)."""
    if os.getenv(SERVICE_MODE_VAR) != "r2" or mirror_mode() == "r2":
        return
    missing = ", ".join(v for v in R2_VARS if not os.getenv(v))
    raise MirrorSettingsError(
        f"the service has the R2 mirror on but this job lacks {missing}; "
        "refusing to run with the mirror off"
    )


def _backend() -> Any:
    global _r2
    mode = mirror_mode()
    if mode == "fake":
        return FAKE
    if mode == "off":
        return None
    with _r2_lock:
        if _r2 is None:
            _r2 = R2Mirror(*(os.environ[v] for v in R2_VARS))
        return _r2


def _put(key: str, data: bytes, cache_control: str) -> None:
    backend = _backend()
    if backend is None:
        return
    try:
        backend.put(key, data, cache_control)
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
    backend = _backend()
    if backend is None or not keys:
        return
    try:
        backend.delete([r2_key(k) for k in keys])
    except MirrorWriteError:
        raise
    except Exception as e:
        raise MirrorWriteError(f"R2 delete failed: {type(e).__name__}: {e}") from e


def mirror_get(key: str) -> Optional[bytes]:
    """The R2 copy of Google-storage ``key`` (tests and the copy script)."""
    backend = _backend()
    return None if backend is None else backend.get(r2_key(key))


def publish_index(manifest: Any) -> None:
    """Write the R2 index for a ``manifest.json`` just committed: the team
    part files it names that this process has not written yet, then
    ``manifest.bin`` last."""
    global last_index_entries
    last_index_entries = index_entry_count(manifest)
    backend = _backend()
    if backend is None:
        return
    index, parts = build_r2_index(manifest)
    for key, data in parts.items():
        if key in backend.written_parts:
            continue
        mirror_put(key, data, IMMUTABLE_CACHE)
        backend.written_parts.add(key)
    _put(INDEX_KEY, index, INDEX_CACHE)


def gc_team_parts(referenced: Set[str], cutoff: datetime, dry_run: bool) -> Dict[str, int]:
    """Delete team part files (R2 only) that ``referenced`` (Google-storage
    style keys, without ``.bin``) does not name and that are older than
    ``cutoff``. Returns counts."""
    backend = _backend()
    if backend is None:
        return {"scanned": 0, "deleted": 0}
    listed = backend.list("v2/manifest/teams/")
    keep = {r2_key(k) for k in referenced}
    stale = [
        k for k, created in listed
        if k not in keep and (created is None or created <= cutoff)
    ]
    if stale and not dry_run:
        try:
            backend.delete(stale)
        except MirrorWriteError:
            raise
        except Exception as e:
            raise MirrorWriteError(f"R2 delete failed: {type(e).__name__}: {e}") from e
        backend.written_parts.difference_update(k[: -len(SUFFIX)] for k in stale)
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
