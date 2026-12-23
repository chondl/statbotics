"""The last-sent record (interfaces, section 6.4): the pipeline's own record of what it
last sent to a row store, one object per table and season in the pipeline's store,
``{"schema": 1, "publish": n, "rows": {k: h}, "inputs": {k: "d:v:g"}, "tables": n}``
(``g`` the digest version, ``tables`` the table index generation; ``Held``): beside each row's
hash, the digest ``d`` of the inputs it was built from (``rows.input_digests``) and the
version ``v`` of the code that built it (``rows.inputs_version``), so a publish builds
only the rows whose inputs changed, and after a release first those, then the rows
built again only because the code changed. A digest stands only beside the hash it was
kept with: a row acknowledged again drops it unless the publish settles a new one.
``inputs`` is absent from a record written without digests (the record of
``update_record`` called without what the publish read); its next publish builds
every row.

Beside the records, one ledger per row store of what is owed,
``state/row_store/{store}/owed.json``, ``{"schema": 1, "owed": {key: {"since": s,
"rows": n, "changed": c, "changed_since": t}}}``, a key per season (``"2019"``) and
``"teams"``: rows a publish planned and did not bring to the record (built and not
acknowledged, not built, or deletes not sent), ``changed`` of them because their inputs
changed (the rest built again only because the code changed), owed since ``since``
(epoch seconds), the changed ones since ``changed_since`` (``null`` while none is owed). The publish
step writes it at its end; the daily sweep pays every entry (``send.pay_owed``).

Read and written through ``state_objects`` (by generation, ``no-store``), kept parsed
between publishes (``state_objects.read_held``: a read is one metadata call while no
other process has written the object, and a write keeps what it wrote). An absent
record reads as empty, so the first publish of a season sends every row. A read or
write that fails, or a record of another shape, raises ``RecordUnavailable`` naming the
object: in the server's publish step it is one ``row-store-failed`` at the step's outer
edge (``send.publish_rows``), and in the fill an exception that fails its run. It is
never recorded as the pipeline's own ``read-failed`` or ``write-failed``: the record
belongs to the row store's step, whose failure costs the run nothing in phases 1 and 2.

Where they are kept is chosen per process by ``ROW_STORE_RECORDS``
(``settings.records_store()``): ``google`` (the tick, its jobs, the fill and the replay)
as above; ``r2`` (the watcher) in the private R2 bucket at the same keys, read and written
by ETag (``state_objects.read_r2``, ``write_r2``), every write conditional on the copy this
process read or wrote. There a write that finds another copy is ``LeaseLost``
(``watcher-lease-lost``), never read again and applied again; a read or write that fails is
recorded ``read-failed`` or ``write-failed`` with its key by the store and is
``RecordUnavailable`` here, as in Google's storage."""

import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from src import settings
from src.google import state_objects, storage
from src.row_store.client import PublishStepFailed

SCHEMA = 1


class RecordUnavailable(PublishStepFailed):
    """The last-sent record of a table could not be read or written."""

    def __init__(self, message: str, table: str) -> None:
        super().__init__(message)
        self.table = table


class LeaseLost(Exception):
    """With the records in R2 (the watcher): a record or the ledger was not the copy this
    process read or wrote when it wrote it, so another watcher has written since and this
    one has lost the write right: the failure ``watcher-lease-lost``. Not a
    ``PublishStepFailed``: the publish step's outer edge does not take it as
    ``row-store-failed``, it leaves the step."""

    def __init__(self, message: str, key: str) -> None:
        super().__init__(message)
        self.key = key


def record_key(store: str, table: str, year: Optional[int]) -> str:
    """``state/row_store/{store}/{year}/{table}.json``, or ``state/row_store/{store}/teams.json``."""
    if year is None:
        return f"state/row_store/{store}/{table}.json"
    return f"state/row_store/{store}/{year}/{table}.json"


def owed_key(store: str) -> str:
    return f"state/row_store/{store}/owed.json"


def _parse(key: str, table: str) -> Callable[[bytes], Dict[str, Any]]:
    def parse(raw: bytes) -> Dict[str, Any]:
        try:
            obj = json.loads(raw)
        except ValueError as e:
            raise RecordUnavailable(f"{key}: not JSON", table) from e
        if not isinstance(obj, dict) or obj.get("schema") != SCHEMA:
            raise RecordUnavailable(f"{key}: not of schema {SCHEMA}", table)
        return obj

    return parse


def _read_json(key: str, table: str) -> Optional[Dict[str, Any]]:
    """The object, parsed, held between publishes. Shared: callers copy what they change.

    In Google's storage (``state_objects.read_held``): once held, a read is one metadata
    call while no other process has written it. In the private R2 bucket
    (``ROW_STORE_RECORDS=r2``, the watcher): the copy this process last read or wrote is
    used with no call; every write is conditional on its ETag, so a write by another
    process since is found at this process's next write (``LeaseLost``)."""
    if settings.records_store() == "r2":
        return _read_r2(key, table)
    try:
        return state_objects.read_held(storage._bucket(), key, _parse(key, table))
    except RecordUnavailable:
        raise
    except Exception as e:
        raise RecordUnavailable(f"{key}: could not be read ({type(e).__name__})", table) from e


def _read_r2(key: str, table: str) -> Optional[Dict[str, Any]]:
    held = state_objects.held_r2(key)
    if held is not None:
        return held.value
    try:
        got = state_objects.read_r2(key)
    except state_objects.StoreFailed as e:
        raise RecordUnavailable(f"{key}: could not be read ({type(e).__name__})", table) from e
    if got is None:
        state_objects.hold_r2(key, None, None)
        return None
    value = _parse(key, table)(got.body)
    state_objects.hold_r2(key, got.etag, value)
    return value


def _read(key: str, table: str) -> Optional[Dict[str, Any]]:
    obj = _read_json(key, table)
    if obj is not None and not isinstance(obj.get("rows"), dict):
        raise RecordUnavailable(f"{key}: not a last-sent record of schema {SCHEMA}", table)
    if obj is not None and "inputs" in obj and not isinstance(obj["inputs"], dict):
        raise RecordUnavailable(f"{key}: its inputs are not of schema {SCHEMA}", table)
    return obj


def _upload(key: str, table: str, obj: Dict[str, Any]) -> None:
    body = json.dumps(obj, separators=(",", ":"))
    if settings.records_store() == "r2":
        _upload_r2(key, table, body.encode(), obj)
        return
    # Forgotten first: a write that fails may or may not have landed, so the next read
    # downloads whatever is live.
    state_objects.release(key)
    try:
        blob = state_objects.upload(storage._bucket(), key, body, "application/json")
    except Exception as e:
        raise RecordUnavailable(f"{key}: could not be written ({type(e).__name__})", table) from e
    # Held as written (written through): the next publish reads it with one metadata call.
    state_objects.hold(key, blob.generation, obj)


def _upload_r2(key: str, table: str, body: bytes, obj: Dict[str, Any]) -> None:
    """Written only over the copy this process holds (read or wrote), or where none exists
    when it holds none. A copy that is not that one is ``LeaseLost``: another watcher wrote
    the record, and this one no longer has the write right; it is never read again and
    applied again."""
    held = state_objects.held_r2(key)
    # Forgotten first: a write that fails may or may not have landed, so the next read
    # reads whatever is live.
    state_objects.release_r2(key)
    try:
        etag = state_objects.write_r2(key, body, None if held is None else held.etag, "application/json")
    except state_objects.StoreConflict as e:
        raise LeaseLost(f"{key}: written by another process since this one read it", key) from e
    except state_objects.StoreFailed as e:
        raise RecordUnavailable(f"{key}: could not be written ({type(e).__name__})", table) from e
    state_objects.hold_r2(key, etag, obj)


def _write(
    key: str,
    table: str,
    publish: int,
    rows: Dict[str, str],
    inputs: Optional[Dict[str, str]],
    tables: Optional[int] = None,
) -> None:
    obj: Dict[str, Any] = {"schema": SCHEMA, "publish": publish, "rows": rows}
    if inputs is not None:
        obj["inputs"] = inputs
    if tables is not None:
        obj["tables"] = tables
    _upload(key, table, obj)


@dataclass
class Held:
    """A table's record as a publish read it: ``rows`` k -> h, ``inputs`` k -> ``"d:v:g"``
    (an input digest, the code version it was built under and the version of how digests
    are made), and ``tables``: the generation of the table index whose tables the record's
    newest rows were built from (None in a record written before it was kept). A payment
    whose tables are older sends nothing (``send._publish``)."""

    rows: Dict[str, str]
    inputs: Dict[str, str]
    tables: Optional[int] = None


def read_record(store: str, table: str, year: Optional[int]) -> Dict[str, str]:
    """k -> h last sent; an absent record reads as empty."""
    obj = _read(record_key(store, table, year), table)
    return {} if obj is None else dict(obj["rows"])


def read_held(store: str, table: str, year: Optional[int]) -> Held:
    """The record with its input digests; an absent record holds none."""
    obj = _read(record_key(store, table, year), table)
    if obj is None:
        return Held(rows={}, inputs={})
    rows = dict(obj["rows"])
    # A digest stands only beside the hash it was kept with.
    inputs = {k: d for k, d in obj.get("inputs", {}).items() if k in rows}
    tables = obj.get("tables")
    if tables is not None and (not isinstance(tables, int) or isinstance(tables, bool)):
        raise RecordUnavailable(f"{record_key(store, table, year)}: its tables generation is not a whole number", table)
    return Held(rows=rows, inputs=inputs, tables=tables)


def update_record(
    store: str,
    table: str,
    year: Optional[int],
    publish: int,
    acknowledged: Dict[str, Optional[str]],
    held: Optional[Held] = None,
    settled: Optional[Dict[str, str]] = None,
    tables: Optional[int] = None,
) -> None:
    """The record with every acknowledged row taken in (None removes the key) and, with
    ``held``, the input digests of ``settled`` (k -> ``"d:v:g"``: rows whose hash on the
    record is now the one built from those inputs). ``held``: the record as this publish
    read it, so it is not read a second time; without it the record is read and written
    without input digests. ``tables``: the generation of the table index the publish's
    rows came from; the record keeps the newest it has seen."""
    settled = settled or {}
    if held is None:
        if not acknowledged:
            return
        rows = read_record(store, table, year)
        _write(record_key(store, table, year), table, publish, taken(table, Held(rows, {}), acknowledged, {}).rows, None)
        return
    generation = max((g for g in (held.tables, tables) if g is not None), default=None)
    if not acknowledged and all(held.inputs.get(k) == d for k, d in settled.items()) and generation == held.tables:
        return
    after = taken(table, held, acknowledged, settled)
    _write(record_key(store, table, year), table, publish, after.rows, after.inputs, generation)


def taken(table: str, held: Held, acknowledged: Dict[str, Optional[str]], settled: Dict[str, str]) -> Held:
    """The record ``held`` with every acknowledged row taken in (None removes the key)
    and the input digests of ``settled``; ``held`` is left as it was. The last-sent
    record's rule, which the replay also keeps its in-memory record by."""
    rows, inputs = dict(held.rows), dict(held.inputs)
    for k, h in acknowledged.items():
        # The row's hash changed: its digest goes with it, unless settled again below.
        inputs.pop(k, None)
        if h is None:
            rows.pop(k, None)
        else:
            rows[k] = h
    for k, d in settled.items():
        if k not in rows:
            raise ValueError(f"{table}: an input digest settled for {k}, which the record does not hold")
        inputs[k] = d
    return Held(rows=rows, inputs=inputs, tables=held.tables)


def replace_record(
    store: str,
    table: str,
    year: Optional[int],
    publish: int,
    rows: Dict[str, str],
    inputs: Optional[Dict[str, str]] = None,
    tables: Optional[int] = None,
) -> None:
    """The record made again whole (the fill, from the row store's own keys), with the
    generation of the table index its rows came from."""
    _write(record_key(store, table, year), table, publish, dict(rows), inputs, tables)


def release_season(store: str, year: int) -> None:
    """Forget the season's records held in memory (a season no longer live: its next
    read downloads)."""
    from src.row_store.rows import SEASONAL

    for table in SEASONAL:
        state_objects.release(record_key(store, table, year))
        state_objects.release_r2(record_key(store, table, year))


def release_all(store: str) -> None:
    """With the records in R2: forget every record and the ledger of ``store`` held in
    memory, so the next read of each goes to the bucket (a watcher given the write right
    reads the records again before its first write)."""
    state_objects.release_r2_under(f"state/row_store/{store}/")


# --- what is owed -------------------------------------------------------------------


def read_owed(store: str) -> Dict[str, Dict[str, Any]]:
    """key -> {"since", "rows", "changed", "changed_since"}; an absent ledger owes nothing.

    ``changed_since``: when rows whose inputs changed were first owed in the entry's
    current debt (``None`` while it owes none). A ledger written by the release before
    the phase 3 join holds no ``changed_since``; its changed rows can be no older than the
    debt itself, so ``since`` stands for it (the stricter of the two readings)."""
    key = owed_key(store)
    obj = _read_json(key, "owed")
    if obj is None:
        return {}
    owed = obj.get("owed")
    if not isinstance(owed, dict) or not all(
        isinstance(e, dict) and {"since", "rows", "changed"} <= set(e) for e in owed.values()
    ):
        raise RecordUnavailable(f"{key}: not a ledger of schema {SCHEMA}", "owed")
    # A copy: the parsed ledger is held between reads and must not change with the caller's.
    out = {k: dict(e) for k, e in owed.items()}
    for e in out.values():
        if "changed_since" not in e:
            e["changed_since"] = e["since"] if e["changed"] > 0 else None
    return out


def write_owed(store: str, owed: Dict[str, Dict[str, Any]]) -> None:
    _upload(owed_key(store), "owed", {"schema": SCHEMA, "owed": {k: dict(e) for k, e in owed.items()}})
