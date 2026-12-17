"""The last-sent record (interfaces, section 6.4): the pipeline's own record of what it
last sent to a row store, one object per table and season in the pipeline's store,
``{"schema": 1, "publish": n, "rows": {k: h}}``.

Read and written through ``state_objects`` (by generation, ``no-store``). An absent
record reads as empty, so the first publish of a season sends every row. A read or
write that fails, or a record of another shape, raises ``RecordUnavailable`` naming the
object: in the server's publish step it is one ``row-store-failed`` at the step's outer
edge (``send.publish_rows``), and in the fill an exception that fails its run. It is
never recorded as the pipeline's own ``read-failed`` or ``write-failed``: the record
belongs to the row store's step, whose failure costs the run nothing in phases 1 and 2."""

import json
from typing import Any, Dict, Optional

from src.google import state_objects, storage
from src.row_store.client import PublishStepFailed

SCHEMA = 1


class RecordUnavailable(PublishStepFailed):
    """The last-sent record of a table could not be read or written."""

    def __init__(self, message: str, table: str) -> None:
        super().__init__(message)
        self.table = table


def record_key(store: str, table: str, year: Optional[int]) -> str:
    """``state/row_store/{store}/{year}/{table}.json``, or ``state/row_store/{store}/teams.json``."""
    if year is None:
        return f"state/row_store/{store}/{table}.json"
    return f"state/row_store/{store}/{year}/{table}.json"


def _read(key: str, table: str) -> Optional[Dict[str, Any]]:
    try:
        pinned = state_objects.read(storage._bucket(), key)
    except Exception as e:
        raise RecordUnavailable(f"{key}: could not be read ({type(e).__name__})", table) from e
    if pinned is None:
        return None
    try:
        obj = json.loads(pinned[0])
    except ValueError as e:
        raise RecordUnavailable(f"{key}: not JSON", table) from e
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA or not isinstance(obj.get("rows"), dict):
        raise RecordUnavailable(f"{key}: not a last-sent record of schema {SCHEMA}", table)
    return obj


def _write(key: str, table: str, publish: int, rows: Dict[str, str]) -> None:
    body = json.dumps({"schema": SCHEMA, "publish": publish, "rows": rows}, separators=(",", ":"))
    try:
        state_objects.upload(storage._bucket(), key, body, "application/json")
    except Exception as e:
        raise RecordUnavailable(f"{key}: could not be written ({type(e).__name__})", table) from e


def read_record(store: str, table: str, year: Optional[int]) -> Dict[str, str]:
    """k -> h last sent; an absent record reads as empty."""
    obj = _read(record_key(store, table, year), table)
    return {} if obj is None else dict(obj["rows"])


def update_record(
    store: str,
    table: str,
    year: Optional[int],
    publish: int,
    acknowledged: Dict[str, Optional[str]],
    held: Optional[Dict[str, str]] = None,
) -> None:
    """The record with every acknowledged row taken in (None removes the key). ``held``:
    the record as this publish read it, so it is not read a second time."""
    if not acknowledged:
        return
    rows = dict(read_record(store, table, year) if held is None else held)
    for k, h in acknowledged.items():
        if h is None:
            rows.pop(k, None)
        else:
            rows[k] = h
    _write(record_key(store, table, year), table, publish, rows)


def replace_record(store: str, table: str, year: Optional[int], publish: int, rows: Dict[str, str]) -> None:
    """The record made again whole (the fill, from the row store's own keys)."""
    _write(record_key(store, table, year), table, publish, dict(rows))
