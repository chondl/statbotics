"""The last-sent record (interfaces, section 6.4): the pipeline's own record of what it
last sent to a row store, one object per table and season in the pipeline's store,
``{"schema": 1, "publish": n, "rows": {k: h}}``.

Read and written through ``state_objects`` (by generation, ``no-store``). An absent
record reads as empty, so the first publish of a season sends every row. A read or
write that fails is recorded with the object's name (``read-failed``,
``write-failed``) and raised."""

import json
from typing import Any, Dict, Optional

from src.google import state_objects, storage
from src.google.store_calls import record

SCHEMA = 1


def record_key(store: str, table: str, year: Optional[int]) -> str:
    """``state/row_store/{store}/{year}/{table}.json``, or ``state/row_store/{store}/teams.json``."""
    if year is None:
        return f"state/row_store/{store}/{table}.json"
    return f"state/row_store/{store}/{year}/{table}.json"


def _read(key: str) -> Optional[Dict[str, Any]]:
    try:
        pinned = state_objects.read(storage._bucket(), key)
    except Exception:
        record("read-failed", key)
        raise
    if pinned is None:
        return None
    obj = json.loads(pinned[0])
    if obj.get("schema") != SCHEMA or not isinstance(obj.get("rows"), dict):
        record("read-failed", key)
        raise ValueError(f"{key}: not a last-sent record of schema {SCHEMA}")
    return obj


def _write(key: str, publish: int, rows: Dict[str, str]) -> None:
    body = json.dumps({"schema": SCHEMA, "publish": publish, "rows": rows}, separators=(",", ":"))
    try:
        state_objects.upload(storage._bucket(), key, body, "application/json")
    except Exception:
        record("write-failed", key)
        raise


def read_record(store: str, table: str, year: Optional[int]) -> Dict[str, str]:
    """k -> h last sent; an absent record reads as empty."""
    obj = _read(record_key(store, table, year))
    return {} if obj is None else dict(obj["rows"])


def update_record(
    store: str, table: str, year: Optional[int], publish: int, acknowledged: Dict[str, Optional[str]]
) -> None:
    """The record with every acknowledged row taken in (None removes the key)."""
    if not acknowledged:
        return
    key = record_key(store, table, year)
    rows = read_record(store, table, year)
    for k, h in acknowledged.items():
        if h is None:
            rows.pop(k, None)
        else:
            rows[k] = h
    _write(key, publish, rows)


def replace_record(store: str, table: str, year: Optional[int], publish: int, rows: Dict[str, str]) -> None:
    """The record made again whole (the fill, from the row store's own keys)."""
    _write(record_key(store, table, year), publish, dict(rows))
