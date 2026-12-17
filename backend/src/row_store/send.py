"""Sending a publish's changed rows and checking the row store (interfaces, section 6.3).

``publish_rows`` is the step the pipeline calls. In phases 1 and 2 it runs after the
snapshot, at five places in ``src/data/main.py``, so every prepared file, the pipeline
tables and the snapshot are written before it and nothing the row store does can make a
run happen again or change what the run published:

1. the last-sent record of each table, with the input digests kept beside its hashes
   (``record.read_held``), then each object's input digest (``rows.input_digests``);
   the rows to build are those whose digest differs from the record's (the plan,
   "Differences from the approved design", item 4): a row whose inputs are the
   record's has the record's hash, so a whole-season build would not send it;
2. ``send_plan`` builds those rows (``rows.build_some``, the board columns of their
   matches alone) a batch at a time, in key order, and sends those whose hash differs
   from the record's, with deletes of the keys gone, so it sends exactly what a
   whole-season build diffed against the record sends;
3. the last-sent record takes every acknowledged row, and the digest of every row
   built whose hash the record now holds, whatever the outcome, so the next publish of
   the season builds and sends what is owed and nothing twice;
4. a send stopped by the budget with rows left (to build or to send) records the note
   ``row-store-behind``;
5. only after a complete send, ``check_season``: a difference records
   ``row-store-differs``.

The budget ``ROW_STORE_SEND_BUDGET_S`` counts from the step's start: reading the
last-sent record, the digests, building the rows, every call (the check's included) and
the pauses. The record's writes follow the calls, bounded by the storage client's
time-outs.

The step's outer edge, ``publish_rows``, takes every ``PublishStepFailed`` (a refusal,
no answer within the retries or the budget, an answer of another shape, a last-sent
record that cannot be read or written) and records it as one ``row-store-failed`` naming
the table, without raising: in phases 1 and 2 the row store's failure costs the run
nothing (the design's phase 1; the plan's decision 6; on the allowed-fallbacks list as
``kept``). It is the one place: nothing inside the step catches these.
"""

import hashlib
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from src import constants, failures, settings
from src.data.utils import objs_type
from src.db.models import Team
from src.row_store import boards
from src.row_store import client as rc
from src.row_store import record
from src.row_store import rows as rs
from src.row_store.client import PublishStepFailed, RowStoreClient, RowStoreRefused
from src.row_store.schema import version as schema_version
from src.row_store.rows import SEASONAL, Row, Tables

# The order a publish sends its tables in (interfaces, section 5).
TABLE_ORDER: Tuple[str, ...] = SEASONAL + ("teams",)
# The row store the pipeline's publishes go to.
STORE = "main"


@dataclass
class TablePlan:
    """One table of a publish: every key the table holds after it (``keys``), the keys
    whose rows are built, in key order (``candidates``), how they are built
    (``build``), and each key's input digest (``inputs``; empty when none is kept)."""

    keys: Set[str]
    candidates: List[str]
    build: Callable[[List[str]], Dict[str, Row]]
    inputs: Dict[str, str]


# table name -> its plan
Plan = Dict[str, TablePlan]


@dataclass
class SendResult:
    # per table {"upserts", "deletes", "rows_written", "batches"}
    tables: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # per table, k -> h sent (None: deleted)
    acknowledged: Dict[str, Dict[str, Optional[str]]] = field(default_factory=dict)
    # per table, k -> h of every row built
    built: Dict[str, Dict[str, str]] = field(default_factory=dict)
    # per table, k -> the input digest of each row built whose hash the record holds
    # after this publish (sent and acknowledged, or the record's already)
    settled: Dict[str, Dict[str, str]] = field(default_factory=dict)
    # every changed row built and sent, and the publish committed
    complete: bool = False
    # the publish's number, once the row store opened it
    publish: Optional[int] = None
    # the table whose rows the budget stopped, when it stopped them
    stopped_at: Optional[str] = None


def season_of(table: str, year: int) -> Optional[int]:
    """The season a table's record and check are kept by: none for ``teams``."""
    return None if table == "teams" else year


def subject(table: str, year: int) -> str:
    """A table's subject in the failure record (interfaces, section 1)."""
    return "row_store/teams" if table == "teams" else f"row_store/{table}/{year}"


def publish_meta() -> Dict[str, object]:
    """The values a publish's opening carries (interfaces, section 5), applied by the
    row store at the publish's commit."""
    from src.site.noteworthy import upcoming_seasons
    from src.site.records import has_breakdown

    curr = constants.CURR_YEAR
    return {
        # The row store's column version this code builds rows for (schema.json): a row
        # store built with another refuses the publish, 409 naming both.
        "schema": schema_version(),
        "curr_year": curr,
        "upcoming_seasons": upcoming_seasons(),
        "breakdown_seasons": [y for y in range(2016, curr + 1) if has_breakdown(y)],
        # The season the API Worker's probes read (interfaces, sections 7.6 and 7.7):
        # the one before the current, whose rows are complete all year.
        "probe_year": curr - 1,
    }


def _ordered(tables: Dict[str, Any]) -> List[str]:
    unknown = set(tables) - set(TABLE_ORDER)
    if unknown:
        raise ValueError(f"no such row store table: {sorted(unknown)}")
    return [t for t in TABLE_ORDER if t in tables]


def prebuilt(tables: Tables, inputs: Optional[Dict[str, Dict[str, str]]] = None) -> Plan:
    """A plan whose every row is built already (the fill, the replay): every row is a
    candidate. ``inputs``: each table's input digests, when they are to be kept."""
    return {
        t: TablePlan(
            keys=set(rows),
            candidates=sorted(rows),
            build=lambda keys, rows=rows: {k: rows[k] for k in keys},
            inputs={} if inputs is None else inputs[t],
        )
        for t, rows in tables.items()
    }


def send_season(
    year: int,
    tables: Tables,
    *,
    previous: Callable[[str, Optional[int]], Dict[str, str]],
    client: RowStoreClient,
    source: str,
    budget_s: Optional[float],
) -> SendResult:
    """``send_plan`` of rows built already."""
    return send_plan(year, prebuilt(tables), previous=previous, client=client, source=source, budget_s=budget_s)


def send_plan(
    year: int,
    plan: Plan,
    *,
    previous: Callable[[str, Optional[int]], Dict[str, str]],
    client: RowStoreClient,
    source: str,
    budget_s: Optional[float],
) -> SendResult:
    """One publish of the rows whose hash differs from ``previous(table, year)`` (or is
    absent there), and deletes of the keys ``previous`` holds that are not in the
    table's ``keys``; batches of at most ``ROW_STORE_BATCH_ROWS``, table by table, a
    pause of ``ROW_STORE_PAUSE_S`` after each; then the commit. Only the ``candidates``
    are built, a batch's worth at a time in key order, and a key that is no candidate
    must have the hash ``previous`` holds: so the batches are those of the whole table
    built and diffed. When less of the budget is left than building the next rows (at
    the slowest build so far), a batch, the commit and the check's calls (one a table)
    would take at the slowest call so far, it builds and sends no more, commits what was
    sent and returns ``complete=False``, so a complete send leaves the check its time. A
    refusal raises ``RowStoreRefused`` with ``result`` (the acknowledged rows) and
    ``table`` attached."""
    batch_rows = int(settings.tunable("ROW_STORE_BATCH_ROWS"))
    pause_s = float(settings.tunable("ROW_STORE_PAUSE_S"))
    order = _ordered(plan)
    calls_after = 1 + len(order)
    result = SendResult()
    client.start_budget(budget_s)
    table = order[0] if order else None
    slowest_build_s = 0.0

    def send(n: int, table: str, chunk: List[Tuple[str, Optional[Row]]]) -> bool:
        """One batch; False when the budget stopped it."""
        if client.nearly_spent(calls_after):
            return False
        batch_up = [r for _, r in chunk if r is not None]
        batch_del = [k for k, r in chunk if r is None]
        answer = client.rows(n, table, batch_up, batch_del)
        acked, settled, stats = result.acknowledged[table], result.settled[table], result.tables[table]
        inputs = plan[table].inputs
        for r in batch_up:
            acked[r.k] = r.h
            if r.k in inputs:
                settled[r.k] = inputs[r.k]
        for k in batch_del:
            acked[k] = None
        stats["upserts"] += len(batch_up)
        stats["deletes"] += len(batch_del)
        stats["rows_written"] += answer["rows_written"]
        stats["batches"] += 1
        client.pause(pause_s)
        return True

    try:
        result.publish = n = client.begin(source, publish_meta())
        for table in order:
            before = previous(table, season_of(table, year))
            tp = plan[table]
            result.tables[table] = {"upserts": 0, "deletes": 0, "rows_written": 0, "batches": 0}
            result.acknowledged[table] = {}
            result.settled[table] = {}
            built = result.built[table] = {}
            pending: List[Tuple[str, Optional[Row]]] = []
            for start in range(0, len(tp.candidates), batch_rows):
                if client.nearly_spent(calls_after, slowest_build_s):
                    result.stopped_at = table
                    break
                keys = tp.candidates[start : start + batch_rows]
                began = rc._monotonic()
                rows = tp.build(keys)
                slowest_build_s = max(slowest_build_s, rc._monotonic() - began)
                for k in keys:
                    r = rows[k]
                    built[k] = r.h
                    if before.get(k) != r.h:
                        pending.append((k, r))
                    elif k in tp.inputs:
                        result.settled[table][k] = tp.inputs[k]
                while len(pending) >= batch_rows:
                    if not send(n, table, pending[:batch_rows]):
                        result.stopped_at = table
                        break
                    pending = pending[batch_rows:]
                if result.stopped_at is not None:
                    break
            if result.stopped_at is None:
                items = pending + [(k, None) for k in sorted(k for k in before if k not in tp.keys)]
                for start in range(0, len(items), batch_rows):
                    if not send(n, table, items[start : start + batch_rows]):
                        result.stopped_at = table
                        break
            if result.stopped_at is not None:
                break
        table = order[-1] if result.stopped_at is None and order else result.stopped_at
        client.commit(n)
    except RowStoreRefused as e:
        e.result = result  # type: ignore[attr-defined]
        e.table = table  # type: ignore[attr-defined]
        raise
    result.complete = result.stopped_at is None
    return result


def _checksum(hashes: Dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{k}\t{hashes[k]}\n" for k in sorted(hashes)).encode("utf-8")).hexdigest()


def check_table(year: int, table: str, hashes: Dict[str, str], client: RowStoreClient) -> Tuple[int, bool]:
    """The row store's count of one table-season and whether it holds exactly these
    rows (k -> h; count and checksum); a difference is recorded ``row-store-differs``."""
    try:
        count, checksum = client.check(table, season_of(table, year))
    except RowStoreRefused as e:
        e.table = table
        raise
    failures.count("row_store_checked")
    equal = (count, checksum) == (len(hashes), _checksum(hashes))
    if not equal:
        print(f"ROW STORE {table} {year} differs: count={count} expected={len(hashes)}")
        failures.count("row_store_differs")
        failures.current().fail("row-store-differs", subject(table, year))
    return count, equal


def check_season(year: int, expected: Dict[str, Dict[str, str]], client: RowStoreClient) -> List[str]:
    """The tables whose count or checksum differ from ``expected`` (table -> k -> h),
    each recorded ``row-store-differs``."""
    return [table for table in _ordered(expected) if not check_table(year, table, expected[table], client)[1]]


def hashes(tables: Tables) -> Dict[str, Dict[str, str]]:
    """table -> k -> h of rows built."""
    return {t: {k: r.h for k, r in rows.items()} for t, rows in tables.items()}


def count_sent(result: SendResult) -> None:
    """The run's figures of one send."""
    totals = {key: sum(t[key] for t in result.tables.values()) for key in ("upserts", "deletes", "rows_written", "batches")}
    failures.count("row_store_upserts", totals["upserts"])
    failures.count("row_store_deletes", totals["deletes"])
    failures.count("row_store_rows_written", totals["rows_written"])
    failures.count("row_store_batches", totals["batches"])
    failures.count("row_store_built", sum(len(b) for b in result.built.values()))


def record_sent(store: str, year: int, result: SendResult, held: Optional[Dict[str, record.Held]] = None) -> None:
    """Every acknowledged row, and the input digest of every row settled, into the
    last-sent record; ``held``: each table's record as the publish read it."""
    if result.publish is None:
        return
    for table, acked in result.acknowledged.items():
        record.update_record(
            store,
            table,
            season_of(table, year),
            result.publish,
            acked,
            None if held is None else held[table],
            result.settled[table],
        )


# --- the plan of a publish ----------------------------------------------------------


def _table_names(teams: Optional[List[Team]], only: Optional[Tuple[str, ...]]) -> List[str]:
    if only == ("teams",):
        if teams is None:
            raise ValueError("a send of the teams table needs the teams")
        return ["teams"]
    if only is not None:
        raise ValueError(f"a send of {only} alone is not one the pipeline makes")
    return list(SEASONAL) + ([] if teams is None else ["teams"])


def season_inputs(
    year: int, objs: objs_type, teams: Optional[List[Team]], names: List[str]
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, str]], Optional[Dict[str, Any]]]:
    """Each table's objects by key, their input digests, and the season's order (when
    the matches table is among ``names``)."""
    order = boards.season_order(year, objs) if "matches" in names else None
    index: Dict[str, Dict[str, Any]] = {}
    for table in names:
        if table == "teams":
            if teams is None:
                raise ValueError("a send of the teams table needs the teams")
            index[table] = {t.pk(): t for t in teams}
        else:
            index[table] = rs.season_index(objs, table)
    digests = {t: rs.input_digests(year, t, index[t], objs, order) for t in names}
    return index, digests, order


def plan_publish(
    year: int, objs: objs_type, teams: Optional[List[Team]], names: List[str], held: Dict[str, record.Held]
) -> Plan:
    """The publish of these tables against their records: the rows to build are those
    whose input digest differs from the record's."""
    index, digests, order = season_inputs(year, objs, teams, names)
    plan: Plan = {}
    for table in names:
        kept = held[table].inputs.rows
        objects = index[table]

        def build(keys: List[str], table: str = table, objects: Dict[str, Any] = objects) -> Dict[str, Row]:
            return rs.build_some(year, table, [objects[k] for k in keys], objs, order)

        plan[table] = TablePlan(
            keys=set(objects),
            candidates=sorted(k for k, d in digests[table].items() if kept.get(k) != d),
            build=build,
            inputs=digests[table],
        )
    return plan


def expected_hashes(plan: Plan, held: Dict[str, record.Held], result: SendResult) -> Dict[str, Dict[str, str]]:
    """After a complete send, what each table holds: the rows built, and the record's
    hash of every row not built (its inputs are the record's)."""
    return {
        table: {k: result.built[table][k] if k in result.built[table] else held[table].rows[k] for k in tp.keys}
        for table, tp in plan.items()
    }


def publish_rows(
    year: int, objs: objs_type, teams: Optional[List[Team]], *, only: Optional[Tuple[str, ...]] = None
) -> None:
    """The step the pipeline calls after the snapshot (phases 1 and 2); nothing when
    ``settings.switch("ROW_STORE_SEND")`` is False. ``teams``: the newest season's
    teams, given only by the current season's publishes. ``only=("teams",)``: the
    teams table alone (``refresh_teams``)."""
    if not settings.switch("ROW_STORE_SEND"):
        return
    started = rc._monotonic()
    run = failures.current()
    first = "teams" if only == ("teams",) else TABLE_ORDER[0]
    try:
        _publish(year, objs, teams, only, run, started)
    except PublishStepFailed as e:
        # The step's outer edge, the one place its failures are taken in. In phases 1
        # and 2 a row store that is down, slow, refusing or answering another shape, or
        # a last-sent record that cannot be read or written, costs the run nothing: the
        # run's files and snapshot are written, no run is stopped or repeated, and the
        # failure is one row-store-failed (the design, "Phase 1: the row store, filled
        # from Google": its failure costs nothing a client sees; the plan's decision 6).
        print(f"ROW STORE {year} not updated: {e}")
        run.fail("row-store-failed", subject(e.table or first, year))
    finally:
        failures.gauge("row_store_send_s", rc._monotonic() - started)


def _publish(
    year: int,
    objs: objs_type,
    teams: Optional[List[Team]],
    only: Optional[Tuple[str, ...]],
    run: "failures.Run",
    started: float,
) -> None:
    """The step inside its outer edge. The budget counts from ``started``, the step's
    start: the record's reads, the digests, building the rows, every call (the check's
    included) and the pauses are inside it; the record's writes come after the calls and
    are bounded by the storage client's own time-outs."""
    budget_s = float(settings.tunable("ROW_STORE_SEND_BUDGET_S"))
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    names = _table_names(teams, only)
    version = rs.inputs_version()
    held = {table: record.read_held(STORE, table, season_of(table, year), version) for table in names}
    plan = plan_publish(year, objs, teams, names, held)
    try:
        result = send_plan(
            year,
            plan,
            previous=lambda table, season: held[table].rows,
            client=client,
            source=run.source,
            budget_s=max(0.0, budget_s - (rc._monotonic() - started)),
        )
    except RowStoreRefused as e:
        # The acknowledged rows go on the record first, so the next publish of the
        # season sends what is still owed and nothing twice.
        failed: SendResult = e.result  # type: ignore[attr-defined]
        record_sent(STORE, year, failed, held)
        count_sent(failed)
        raise
    record_sent(STORE, year, result, held)
    count_sent(result)
    if result.stopped_at is not None:
        print(f"ROW STORE {year} behind: the budget of {budget_s:g} s stopped the send at {result.stopped_at}")
        run.note("row-store-behind", subject(result.stopped_at, year))
        return
    order = _ordered(plan)
    if order and client.nearly_spent(len(order) - 1):
        # Every row is sent and committed, but the check's calls no longer fit in the
        # budget: the next complete publish of the season checks.
        print(f"ROW STORE {year} behind: the budget of {budget_s:g} s left no time for the check")
        run.note("row-store-behind", subject(order[0], year))
        return
    check_season(year, expected_hashes(plan, held, result), client)
