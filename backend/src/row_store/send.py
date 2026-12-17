"""Sending a publish's changed rows and checking the row store (interfaces, section 6.3).

``publish_rows`` is the step the pipeline calls. In phases 1 and 2 it runs after the
snapshot, at five places in ``src/data/main.py``, so every prepared file, the pipeline
tables and the snapshot are written before it and nothing the row store does can make a
run happen again or change what the run published:

1. the season's rows (``build_rows`` through ``with_boards``), then ``send_season``
   with ``previous`` read from the last-sent record and the budget
   ``ROW_STORE_SEND_BUDGET_S``;
2. the last-sent record takes every acknowledged row, whatever the outcome, so the
   next publish of the season sends the accumulated difference and nothing twice;
3. a send stopped by the budget with rows left records the note ``row-store-behind``;
4. only after a complete send, ``check_season``: a difference records
   ``row-store-differs``.

The budget ``ROW_STORE_SEND_BUDGET_S`` counts from when the rows are built: reading the
last-sent record, every call (the check's included) and the pauses. The record's writes
follow the calls, bounded by the storage client's time-outs. Building the rows is not
bounded by it; its cost for a whole season is measured and stated in the plan.

The step's outer edge, ``publish_rows``, takes every ``PublishStepFailed`` (a refusal,
no answer within the retries or the budget, an answer of another shape, a last-sent
record that cannot be read or written) and records it as one ``row-store-failed`` naming
the table, without raising: in phases 1 and 2 the row store's failure costs the run
nothing (the design's phase 1; the plan's decision 6; on the allowed-fallbacks list as
``kept``). It is the one place: nothing inside the step catches these.
"""

import hashlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from src import constants, failures, settings
from src.data.utils import objs_type
from src.db.models import Team
from src.row_store import client as rc
from src.row_store import record
from src.row_store.client import PublishStepFailed, RowStoreClient, RowStoreRefused
from src.row_store.schema import version as schema_version
from src.row_store.rows import SEASONAL, Row, Tables, build_rows, teams_rows, with_boards

# The order a publish sends its tables in (interfaces, section 5).
TABLE_ORDER: Tuple[str, ...] = SEASONAL + ("teams",)
# The row store the pipeline's publishes go to.
STORE = "main"


@dataclass
class SendResult:
    # per table {"upserts", "deletes", "rows_written", "batches"}
    tables: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # per table, k -> h sent (None: deleted)
    acknowledged: Dict[str, Dict[str, Optional[str]]] = field(default_factory=dict)
    # every changed row sent and the publish committed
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


def _ordered(tables: Tables) -> List[str]:
    unknown = set(tables) - set(TABLE_ORDER)
    if unknown:
        raise ValueError(f"no such row store table: {sorted(unknown)}")
    return [t for t in TABLE_ORDER if t in tables]


def send_season(
    year: int,
    tables: Tables,
    *,
    previous: Callable[[str, Optional[int]], Dict[str, str]],
    client: RowStoreClient,
    source: str,
    budget_s: Optional[float],
) -> SendResult:
    """One publish of the rows whose hash differs from ``previous(table, year)`` (or is
    absent there), and deletes of the keys ``previous`` holds that are gone; batches of
    at most ``ROW_STORE_BATCH_ROWS``, table by table, a pause of ``ROW_STORE_PAUSE_S``
    after each; then the commit. When less of the budget is left than a batch, the
    commit and the check's calls (one a table) would take at the slowest call so far, it
    sends no more batches, commits what was sent and returns ``complete=False``, so a
    complete send leaves the check its time. A refusal raises ``RowStoreRefused`` with
    ``result`` (the acknowledged rows) and ``table`` attached."""
    batch_rows = int(settings.tunable("ROW_STORE_BATCH_ROWS"))
    pause_s = float(settings.tunable("ROW_STORE_PAUSE_S"))
    order = _ordered(tables)
    calls_after = 1 + len(order)
    result = SendResult()
    client.start_budget(budget_s)
    table = order[0] if order else None
    try:
        result.publish = n = client.begin(source, publish_meta())
        for table in order:
            before = previous(table, season_of(table, year))
            rows = tables[table]
            upserts: List[Row] = [rows[k] for k in sorted(rows) if before.get(k) != rows[k].h]
            deletes = sorted(k for k in before if k not in rows)
            stats = result.tables[table] = {"upserts": 0, "deletes": 0, "rows_written": 0, "batches": 0}
            acked = result.acknowledged[table] = {}
            items: List[Tuple[str, Optional[Row]]] = [(r.k, r) for r in upserts] + [(k, None) for k in deletes]
            for start in range(0, len(items), batch_rows):
                if client.nearly_spent(calls_after):
                    result.stopped_at = table
                    break
                chunk = items[start : start + batch_rows]
                batch_up = [r for _, r in chunk if r is not None]
                batch_del = [k for k, r in chunk if r is None]
                answer = client.rows(n, table, batch_up, batch_del)
                for r in batch_up:
                    acked[r.k] = r.h
                for k in batch_del:
                    acked[k] = None
                stats["upserts"] += len(batch_up)
                stats["deletes"] += len(batch_del)
                stats["rows_written"] += answer["rows_written"]
                stats["batches"] += 1
                client.pause(pause_s)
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


def _checksum(rows: Dict[str, Row]) -> str:
    return hashlib.sha256("".join(f"{k}\t{rows[k].h}\n" for k in sorted(rows)).encode("utf-8")).hexdigest()


def check_table(year: int, table: str, rows: Dict[str, Row], client: RowStoreClient) -> Tuple[int, bool]:
    """The row store's count of one table-season and whether it holds exactly these
    rows (count and checksum); a difference is recorded ``row-store-differs``."""
    try:
        count, checksum = client.check(table, season_of(table, year))
    except RowStoreRefused as e:
        e.table = table
        raise
    failures.count("row_store_checked")
    equal = (count, checksum) == (len(rows), _checksum(rows))
    if not equal:
        print(f"ROW STORE {table} {year} differs: count={count} expected={len(rows)}")
        failures.count("row_store_differs")
        failures.current().fail("row-store-differs", subject(table, year))
    return count, equal


def check_season(year: int, tables: Tables, client: RowStoreClient) -> List[str]:
    """The tables whose count or checksum differ, each recorded ``row-store-differs``."""
    return [table for table in _ordered(tables) if not check_table(year, table, tables[table], client)[1]]


def count_sent(result: SendResult) -> None:
    """The run's figures of one send."""
    totals = {key: sum(t[key] for t in result.tables.values()) for key in ("upserts", "deletes", "rows_written", "batches")}
    failures.count("row_store_upserts", totals["upserts"])
    failures.count("row_store_deletes", totals["deletes"])
    failures.count("row_store_rows_written", totals["rows_written"])
    failures.count("row_store_batches", totals["batches"])


def record_sent(
    store: str, year: int, result: SendResult, held: Optional[Dict[str, Dict[str, str]]] = None
) -> None:
    """Every acknowledged row into the last-sent record; ``held``: each table's record as
    the publish read it."""
    if result.publish is None:
        return
    for table, acked in result.acknowledged.items():
        record.update_record(
            store, table, season_of(table, year), result.publish, acked, None if held is None else held[table]
        )


def _tables(year: int, objs: objs_type, teams: Optional[List[Team]], only: Optional[Tuple[str, ...]]) -> Tables:
    if only == ("teams",):
        if teams is None:
            raise ValueError("a send of the teams table needs the teams")
        return {"teams": teams_rows(teams)}
    if only is not None:
        raise ValueError(f"a send of {only} alone is not one the pipeline makes")
    return with_boards(year, objs, build_rows(year, objs, teams))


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
    """The step inside its outer edge. The budget counts from when the rows are built:
    the record's reads, every call (the check's included) and the pauses are inside it;
    the record's writes come after the calls and are bounded by the storage client's own
    time-outs. Building the rows is outside it: a whole season (2026, 48,821 rows) takes
    28 to 30 s of CPU and 1.1 GB of memory (the plan, "Differences from the approved
    design")."""
    budget_s = float(settings.tunable("ROW_STORE_SEND_BUDGET_S"))
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    tables = _tables(year, objs, teams, only)
    started = rc._monotonic()
    held = {table: record.read_record(STORE, table, season_of(table, year)) for table in _ordered(tables)}
    try:
        result = send_season(
            year,
            tables,
            previous=lambda table, season: held[table],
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
    order = _ordered(tables)
    if order and client.nearly_spent(len(order) - 1):
        # Every row is sent and committed, but the check's calls no longer fit in the
        # budget: the next complete publish of the season checks.
        print(f"ROW STORE {year} behind: the budget of {budget_s:g} s left no time for the check")
        run.note("row-store-behind", subject(order[0], year))
        return
    check_season(year, tables, client)
