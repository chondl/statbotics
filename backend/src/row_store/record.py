"""The last-sent record (interfaces, section 6.4): the pipeline's own record of what it
last sent to a row store, one object per table and season in the pipeline's store,
``{"schema": 1, "publish": n, "rows": {k: h}, "inputs": {"version": v, "rows": {k: d}}}``:
beside each row's hash, the digest of the inputs it was built from
(``rows.input_digests``) under the version of the code that built it
(``rows.inputs_version``), so a publish builds only the rows whose inputs changed. A
digest stands only beside the hash it was kept with: a row acknowledged again drops it
unless the publish settles a new one. ``inputs`` is absent from a record written
without digests; such a record, or one kept under another version, holds none, and its
next publish builds every row.

Read and written through ``state_objects`` (by generation, ``no-store``). An absent
record reads as empty, so the first publish of a season sends every row. A read or
write that fails, or a record of another shape, raises ``RecordUnavailable`` naming the
object: in the server's publish step it is one ``row-store-failed`` at the step's outer
edge (``send.publish_rows``), and in the fill an exception that fails its run. It is
never recorded as the pipeline's own ``read-failed`` or ``write-failed``: the record
belongs to the row store's step, whose failure costs the run nothing in phases 1 and 2."""

import json
from dataclasses import dataclass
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


def _write(key: str, table: str, publish: int, rows: Dict[str, str], inputs: Optional["Inputs"]) -> None:
    obj: Dict[str, Any] = {"schema": SCHEMA, "publish": publish, "rows": rows}
    if inputs is not None:
        obj["inputs"] = {"version": inputs.version, "rows": inputs.rows}
    body = json.dumps(obj, separators=(",", ":"))
    try:
        state_objects.upload(storage._bucket(), key, body, "application/json")
    except Exception as e:
        raise RecordUnavailable(f"{key}: could not be written ({type(e).__name__})", table) from e


@dataclass
class Inputs:
    """k -> the digest of the inputs its row in ``rows`` was built from
    (``rows.input_digests``), under ``version`` (``rows.inputs_version``)."""

    version: str
    rows: Dict[str, str]


@dataclass
class Held:
    """A table's record as a publish read it: ``rows`` k -> h, and ``inputs`` under the
    version asked for (empty when the record holds none under it)."""

    rows: Dict[str, str]
    inputs: Inputs


def _inputs_of(obj: Dict[str, Any], key: str, table: str, version: str) -> Dict[str, str]:
    if "inputs" not in obj:
        return {}
    inputs = obj["inputs"]
    if not isinstance(inputs, dict) or not isinstance(inputs.get("rows"), dict) or not isinstance(
        inputs.get("version"), str
    ):
        raise RecordUnavailable(f"{key}: its inputs are not of schema {SCHEMA}", table)
    if inputs["version"] != version:
        return {}
    rows = obj["rows"]
    # A digest stands only beside the hash it was kept with.
    return {k: d for k, d in inputs["rows"].items() if k in rows}


def read_record(store: str, table: str, year: Optional[int]) -> Dict[str, str]:
    """k -> h last sent; an absent record reads as empty."""
    obj = _read(record_key(store, table, year), table)
    return {} if obj is None else dict(obj["rows"])


def read_held(store: str, table: str, year: Optional[int], version: str) -> Held:
    """The record with its input digests under ``version``; an absent record, or one
    whose digests were kept under another version, holds none."""
    key = record_key(store, table, year)
    obj = _read(key, table)
    if obj is None:
        return Held(rows={}, inputs=Inputs(version, {}))
    return Held(rows=dict(obj["rows"]), inputs=Inputs(version, _inputs_of(obj, key, table, version)))


def update_record(
    store: str,
    table: str,
    year: Optional[int],
    publish: int,
    acknowledged: Dict[str, Optional[str]],
    held: Optional[Held] = None,
    settled: Optional[Dict[str, str]] = None,
) -> None:
    """The record with every acknowledged row taken in (None removes the key) and, with
    ``held``, the input digests of ``settled`` (k -> d: rows whose hash on the record
    is now the one built from those inputs). ``held``: the record as this publish read
    it, so it is not read a second time; without it the record is read and written
    without input digests."""
    settled = settled or {}
    if held is None:
        rows = read_record(store, table, year)
        inputs = None
    else:
        rows = dict(held.rows)
        inputs = Inputs(held.inputs.version, dict(held.inputs.rows))
    if not acknowledged and (inputs is None or all(inputs.rows.get(k) == d for k, d in settled.items())):
        return
    for k, h in acknowledged.items():
        # The row's hash changed: its digest goes with it, unless settled again below.
        if inputs is not None:
            inputs.rows.pop(k, None)
        if h is None:
            rows.pop(k, None)
        else:
            rows[k] = h
    if inputs is not None:
        for k, d in settled.items():
            if k not in rows:
                raise ValueError(f"{table}: an input digest settled for {k}, which the record does not hold")
            inputs.rows[k] = d
    _write(record_key(store, table, year), table, publish, rows, inputs)


def replace_record(
    store: str, table: str, year: Optional[int], publish: int, rows: Dict[str, str], inputs: Optional[Inputs] = None
) -> None:
    """The record made again whole (the fill, from the row store's own keys)."""
    _write(record_key(store, table, year), table, publish, dict(rows), inputs)
