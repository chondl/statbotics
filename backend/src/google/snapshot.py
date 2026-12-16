import hashlib
import json
import os
import pickle
import traceback
from dataclasses import dataclass
from typing import List, Optional, Tuple, Union
from uuid import uuid4

import attr
import zstandard
from src import failures
from src.data.utils import objs_type
from src.db.models import ETag, Event, Match, Team, TeamEvent, TeamYear, Year
from src.google import state_objects
from src.google.storage import _bucket
from src.google.store_calls import record

SNAPSHOT_SCHEMA = 2
SNAPSHOT_PREFIX = "state"

_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def snapshot_key(year: int) -> str:
    return f"{SNAPSHOT_PREFIX}/snapshot.{year}"


def _models_fingerprint() -> str:
    # Guards against unpickling a snapshot written with a different model
    # shape: pickle.loads can silently succeed on slotted attrs classes after
    # a field removal, so the payload carries an explicit field-list hash.
    fields = {
        cls.__name__: [f.name for f in attr.fields(cls)]
        for cls in (Year, TeamYear, Event, TeamEvent, Match, ETag, Team)
    }
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:16]


def serialize(objs: objs_type, teams: List[Team]) -> bytes:
    payload = {
        "schema": SNAPSHOT_SCHEMA,
        "fingerprint": _models_fingerprint(),
        "year": objs[0].year,
        "teams": sorted(teams, key=lambda t: t.team),
        "objs": objs,
    }
    return zstandard.ZstdCompressor(level=3).compress(pickle.dumps(payload, protocol=5))


def deserialize(raw: bytes) -> Tuple[objs_type, List[Team]]:
    if raw[:4] == _ZSTD_MAGIC:
        return _deserialize_pickle(raw)
    raise ValueError("unrecognized snapshot format")


def _deserialize_pickle(raw: bytes) -> Tuple[objs_type, List[Team]]:
    payload = pickle.loads(zstandard.ZstdDecompressor().decompress(raw))
    schema = payload.get("schema")
    if schema != SNAPSHOT_SCHEMA:
        raise ValueError(f"snapshot schema {schema} != expected {SNAPSHOT_SCHEMA}")
    fingerprint = payload.get("fingerprint")
    expected = _models_fingerprint()
    if fingerprint != expected:
        raise ValueError(
            f"snapshot model fingerprint {fingerprint} != expected {expected}"
        )
    return payload["objs"], payload["teams"]


def write_snapshot(year: int, objs: objs_type, teams: List[Team]) -> None:
    """The cycle's last write (F1.4). A write that fails is recorded
    (``write-failed``) and raised. Written ``no-store``
    (``state_objects``): the copy sends no metadata, so the snapshot keeps
    the temporary object's."""
    bucket = _bucket()
    key = snapshot_key(year)
    tmp_key = f"{key}.{os.getpid()}.{uuid4().hex}.tmp"
    data = serialize(objs, teams)
    try:
        state_objects.upload(bucket, tmp_key, data, "application/octet-stream")
        copied = bucket.copy_blob(bucket.blob(tmp_key), bucket, key)
        state_objects.wrote(key, copied.generation)
        bucket.blob(tmp_key).delete()
        state_objects.forget(tmp_key)
    except Exception:
        record("write-failed", key)
        raise
    failures.gauge("snapshot_bytes", len(data))


@dataclass(frozen=True)
class Absent:
    """No snapshot object for the season."""


@dataclass(frozen=True)
class Unreadable:
    """The snapshot's download failed; ``error`` is the exception's type."""

    error: str


@dataclass(frozen=True)
class Refused:
    """The snapshot was read and this code refuses it (format, schema or
    model fingerprint); ``reason`` says which."""

    reason: str


@dataclass(frozen=True)
class Loaded:
    objs: objs_type
    teams: List[Team]


SnapshotState = Union[Absent, Unreadable, Refused, Loaded]


def read_snapshot(year: int) -> SnapshotState:
    """The season's snapshot in one of its three states, or loaded (F4.6).
    Each caller acts on the state; none of them reads an absent, unreadable
    or refused snapshot as no data. Read by generation (``state_objects``):
    a read that would get an older copy than the live one is recorded
    ``read-failed`` naming the object, and unreadable."""
    key = snapshot_key(year)
    try:
        pinned = state_objects.read(_bucket(), key)
        raw: Optional[bytes] = None if pinned is None else pinned[0]
    except Exception as download_error:
        traceback.print_exc()
        print(f"SNAPSHOT {year} unreadable: the download failed ({type(download_error).__name__})")
        if isinstance(download_error, state_objects.StaleRead):
            record("read-failed", key)
        return Unreadable(type(download_error).__name__)
    if raw is None:
        print(f"SNAPSHOT {year} absent")
        return Absent()
    try:
        objs, teams = deserialize(raw)
    except Exception as e:
        print(f"SNAPSHOT {year} refused: {e}")
        return Refused(str(e))
    return Loaded(objs, teams)
