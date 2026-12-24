"""Sending a publish's changed rows and checking the row store (interfaces, section 6.3).

``publish_rows`` is the step the pipeline calls. In phases 1 and 2 it runs after the
snapshot, at five places in ``src/data/main.py``, so every prepared file, the pipeline
tables and the snapshot are written before it and nothing the row store does can make a
run happen again or change what the run published:

1. the last-sent record of each table, with the input digests kept beside its hashes
   (``record.read_held``), then each object's input digest (``rows.input_digests``);
   the rows to build are those whose digest or code version differs from the record's
   (the plan, "Differences from the approved design", item 4): a row whose inputs and
   code are the record's has the record's hash, so a whole-season build would not send
   it;
2. ``send_plan`` builds first the rows whose digest differs, table by table in key
   order, with the deletes, then the rows built again only because the code changed
   (``rows.build_some``, the board columns of their matches alone), a batch at a time,
   and sends those whose hash differs from the record's: complete, it sends exactly
   what a whole-season build diffed against the record sends. Which rows are owed as
   changed and which only for a release is ``TablePlan``'s rule;
3. the last-sent record takes every acknowledged row, and the input digest of every row
   built whose hash it now holds, whatever the outcome (when the budget ends, the rows
   built and not yet sent go in one last batch), so the next publish of the season
   builds and sends what is owed and nothing twice;
4. what the publish planned and did not bring to the record is written to the ledger of
   what is owed (``record.read_owed``), paid by the next publish of the season, by every
   tick for the rows whose inputs changed of the live seasons and the teams table
   (``pay_owed(live_only=True)``, ``changed_only``, within the budget), and by the daily
   sweep (``pay_owed``), which pays every season it holds with no budget; a publish that
   ends owing rows, or whose budget was spent before it could open, records the note
   ``row-store-behind``, and a debt older than its bound (``OWED_LIVE_S`` for a live
   entry's changed rows, ``OWED_MAX_S`` for any debt) is the failure ``row-store-owed``;
5. only after a complete send, ``check_season``, and the check of a sample of the rows
   not built, built now (``check_sample``): a difference records ``row-store-differs``.

The budget ``ROW_STORE_SEND_BUDGET_S`` counts from the step's start: reading the
last-sent record, the digests, building the rows, every call (the check's included) and
the pauses. The record's and the ledger's writes follow the calls, bounded by the
storage client's time-outs.

The step's outer edge, ``publish_rows``, takes every ``PublishStepFailed`` (a refusal,
no answer within the retries or the budget, an answer of another shape, a last-sent
record that cannot be read or written) and records it as one ``row-store-failed`` naming
the table, without raising: the row store's failure costs the run nothing (the design's
phase 1; the plan's decision 6; in phase 3, when clients read the row store, by the
owner's ruling of Thu 2026-12-17, the plan's "Differences from the approved design",
item 11: live pages served fast outrank the API's freshness; on the allowed-fallbacks
list as ``kept``). It is the one place: nothing inside the step catches these.
"""

import gc
import hashlib
import random
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

from src import constants, failures, settings
from src.data import trailing
from src.data.utils import objs_type
from src.db.models import Team
from src.db_duckdb import main as duck
from src.google import state_objects, storage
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
# Any debt older than this is the failure row-store-owed, subject row_store/{entry}: every
# debt is paid by the daily sweep (pay_owed), so one the sweep has had a day and a run of
# slack to pay and has not is no longer a season catching up. 26 h: the sweep's 24 h, and
# 2 h for a late run. failures.run_lines.OWED_BOUNDS names it in the failure's text.
OWED_MAX_S = 26 * 3600
# A live season's debt (the current season's, the trailing season's while its window is
# open) and the teams table's, of rows whose inputs changed, owed longer than this, is the
# failure row-store-owed, subject row_store/{entry}/changed: every tick pays them
# (pay_owed(live_only=True)), so one three ticks have not paid is an API lagging the
# pages, not a season catching up (the plan's Differences item 11, interfaces 16.8). Rows
# owed only because the code that builds them changed (a release's rebuild) answer a
# client the same before and after: they keep OWED_MAX_S (ruled Thu 2026-12-17 on the
# phase 3 review's finding 1), and no tick pays them (interfaces, "Settled after the
# preparatory ship").
OWED_LIVE_S = 900
# The subject's last part of a live entry's changed rows owed past OWED_LIVE_S.
CHANGED_PART = "changed"
# What the stop rule keeps back while a publish sends: one batch and the commit, each at
# the slowest call of this budget so far (the rule before kept back the check's calls too,
# eight calls for a current-season publish; the check that does not fit is skipped).
CLOSING_CALLS = 2
# What a send keeps back for its first build, before any build of this budget is timed: the
# slowest measured rate of building rows in production, 3 ms a row (the findings on staying
# current, "The rates"; 1.3 to 3 ms), so 1.5 s for a batch of 500. A build that ends past
# the budget would leave no time to commit.
UNTIMED_BUILD_S_PER_ROW = 0.003
# The ledger's clock (epoch seconds); tests set it.
_now: Callable[[], float] = time.time
# How deep the step is inside _collector_frozen (a tick's payment holds a publish).
_frozen_depth = [0]


@contextmanager
def _collector_frozen() -> Iterator[None]:
    """The objects the process already holds kept out of the garbage collector's passes
    while the step runs (``gc.freeze``), and given back after. Reading a season's tables
    makes tens of thousands of objects, and each full pass of the collector walks every
    object the process holds: with a million held (three rated seasons) the read took 6 s
    against 2 s frozen, on production's 2026 tables (interfaces, "Settled after the
    preparatory ship"). Nothing is left uncollected: the objects made meanwhile are
    collected as usual, and the held ones again from the end."""
    _frozen_depth[0] += 1
    if _frozen_depth[0] == 1:
        gc.freeze()
    try:
        yield
    finally:
        _frozen_depth[0] -= 1
        if _frozen_depth[0] == 0:
            gc.unfreeze()


# Whether hold_frozen holds one level of _frozen_depth for the rest of the process.
_held_frozen = [False]


def hold_frozen() -> None:
    """Everything the process holds now kept out of the garbage collector's passes for the
    rest of its life: the match-day watcher's, at the end of its rebuild. The watcher holds
    about 2 GB for its whole life (the past seasons, TBA's answers, the row records); a full
    pass walks every object tracked, so one fell due in whichever step allocated and held it
    for up to 12.8 CPU s locally. Collected once first, so nothing dead is frozen; frozen,
    a cycle's passes walk only what was made since. An object frozen and later let go is
    freed by its count as usual; one in a reference cycle stays until the next call, which
    gives back what the last one froze before collecting. A publish step's own
    ``_collector_frozen`` then leaves the freeze in place."""
    if _held_frozen[0]:
        gc.unfreeze()
    gc.collect()
    gc.freeze()
    if not _held_frozen[0]:
        _held_frozen[0] = True
        _frozen_depth[0] += 1


@dataclass
class TablePlan:
    """One table of a publish: every key the table holds after it (``keys``), the keys
    owed as changed, in key order (``candidates``), the keys built again only because
    the code changed, in key order (``rebuild``), how rows are built (``build``), and each
    key's ``"d:v:g"`` (``inputs``; empty when none is kept).

    The rule (``plan_publish``): a row is owed only for a release (``rebuild``) when its
    digest, made the way the record's was (the same digest version ``g``,
    ``rows.digest_version``), equals the record's while the code version ``v`` differs.
    A row whose digest differs under the same digest version changed its inputs, whatever
    the code version. A row the record keeps under another digest version, or with none,
    cannot be told apart: it is owed as changed, so a real change is never left to the
    26 h bound (a spurious 15-minute failure is visible; a silent lag is not)."""

    keys: Set[str]
    candidates: List[str]
    build: Callable[[List[str]], Dict[str, Row]]
    inputs: Dict[str, str]
    rebuild: List[str] = field(default_factory=list)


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
    # per table, k -> the "d:v" of each row built whose hash the record holds after
    # this publish (sent and acknowledged, or the record's already)
    settled: Dict[str, Dict[str, str]] = field(default_factory=dict)
    # every changed row built and sent, and the publish committed
    complete: bool = False
    # the publish's number, once the row store opened it
    publish: Optional[int] = None
    # the table whose rows the budget stopped, when it stopped them
    stopped_at: Optional[str] = None
    # stopped at a batch boundary, and committed, because ``give_way`` asked (the watcher's
    # season-wide publish letting a score's own rows go first)
    gave_way: bool = False


def season_of(table: str, year: int) -> Optional[int]:
    """The season a table's record and check are kept by: none for ``teams``."""
    return None if table == "teams" else year


def subject(table: str, year: int) -> str:
    """A table's subject in the failure record (interfaces, section 1)."""
    return "row_store/teams" if table == "teams" else f"row_store/{table}/{year}"


def owed_entry(table: str, year: int) -> str:
    """A table's key in the ledger of what is owed: its season, or ``teams``."""
    return "teams" if table == "teams" else str(year)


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
    candidate. ``inputs``: each table's ``"d:v"``, when they are to be kept."""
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
    batch_rows: Optional[int] = None,
    pause_s: Optional[float] = None,
    give_way: Optional[Callable[[], bool]] = None,
) -> SendResult:
    """One publish of the rows whose hash differs from ``previous(table, year)`` (or is
    absent there), and deletes of the keys ``previous`` holds that are not in the
    table's ``keys``; batches of at most ``ROW_STORE_BATCH_ROWS``, a pause of
    ``ROW_STORE_PAUSE_S`` after each; then the commit. Two passes over the tables in
    the interfaces' order: first the ``candidates`` (rows whose inputs changed) with the
    deletes, then the ``rebuild`` rows (built again only because the code changed). In
    each, the rows are built a batch's worth at a time in key order, and a key that is
    in neither list must have the hash ``previous`` holds: so with no rows to build
    again the batches are those of the whole table built and diffed. When less of the
    budget is left than building the next rows (at the slowest build so far), a batch and
    the commit would take (``CLOSING_CALLS``, each at the slowest call so far), it builds
    and sends no more, commits what was sent and returns ``complete=False``. The check's
    calls are not kept back: a complete send whose check no longer fits skips it
    (``_publish``). A refusal raises ``RowStoreRefused`` with ``result`` (the
    acknowledged rows) and ``table`` attached.

    The watcher passes its own ``batch_rows`` and ``pause_s`` (the tick's are
    ``ROW_STORE_BATCH_ROWS`` and ``ROW_STORE_PAUSE_S``) and, for a season-wide publish,
    ``give_way``: asked before each batch after the first, and when it answers True the
    send stops there as the budget stops it (commits what was sent, ``complete=False``),
    with ``gave_way`` set."""
    batch_rows = int(settings.tunable("ROW_STORE_BATCH_ROWS")) if batch_rows is None else batch_rows
    pause_s = float(settings.tunable("ROW_STORE_PAUSE_S")) if pause_s is None else pause_s
    order = _ordered(plan)
    result = SendResult()
    client.start_budget(budget_s)
    slowest_build_s: List[Optional[float]] = [None]
    befores: Dict[str, Dict[str, str]] = {}
    where: List[Optional[str]] = [order[0] if order else None]
    sent_one = [False]

    def send(n: int, table: str, chunk: List[Tuple[str, Optional[Row]]]) -> bool:
        """One batch; False when the budget stopped it or it gave way."""
        if give_way is not None and sent_one[0] and give_way():
            result.gave_way = True
            return False
        if client.nearly_spent(CLOSING_CALLS):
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
        sent_one[0] = True
        client.pause(pause_s)
        return True

    def build_and_send(n: int, table: str, keys: List[str], deletes: List[str]) -> bool:
        """These rows built and the changed ones sent, then the deletes; False when the
        budget stopped it."""
        tp, before, built = plan[table], befores[table], result.built[table]
        pending: List[Tuple[str, Optional[Row]]] = []
        for start in range(0, len(keys), batch_rows):
            chunk = keys[start : start + batch_rows]
            timed = slowest_build_s[0]
            build_s = UNTIMED_BUILD_S_PER_ROW * len(chunk) if timed is None else timed
            if client.nearly_spent(CLOSING_CALLS, before_s=build_s):
                # No time to build more; the rows built and not yet sent go while one
                # batch still fits, so what this publish built is not built again.
                if pending:
                    send(n, table, pending)
                return False
            began = rc._monotonic()
            rows = tp.build(chunk)
            slowest_build_s[0] = max(timed or 0.0, rc._monotonic() - began)
            for k in chunk:
                r = rows[k]
                built[k] = r.h
                if before.get(k) != r.h:
                    pending.append((k, r))
                elif k in tp.inputs:
                    result.settled[table][k] = tp.inputs[k]
            while len(pending) >= batch_rows:
                if not send(n, table, pending[:batch_rows]):
                    return False
                pending = pending[batch_rows:]
        items = pending + [(k, None) for k in deletes]
        for start in range(0, len(items), batch_rows):
            if not send(n, table, items[start : start + batch_rows]):
                return False
        return True

    def passes(n: int) -> Optional[str]:
        """Both passes; the table the budget stopped them at, if it did."""
        for table in order:
            where[0] = table
            befores[table] = before = previous(table, season_of(table, year))
            result.tables[table] = {"upserts": 0, "deletes": 0, "rows_written": 0, "batches": 0}
            result.acknowledged[table] = {}
            result.settled[table] = {}
            result.built[table] = {}
            deletes = sorted(k for k in before if k not in plan[table].keys)
            if not build_and_send(n, table, plan[table].candidates, deletes):
                return table
        for table in order:
            where[0] = table
            if not build_and_send(n, table, plan[table].rebuild, []):
                return table
        return None

    if order and client.nearly_spent(0):
        # The budget was spent before the publish could open (reading the records and
        # digesting the season took it): the row store was not asked, so nothing failed
        # there; the publish is behind, and everything it planned is owed.
        result.stopped_at = order[0]
        return result
    try:
        result.publish = n = client.begin(source, publish_meta())
        result.stopped_at = passes(n)
        where[0] = order[-1] if result.stopped_at is None and order else result.stopped_at
        client.commit(n)
    except RowStoreRefused as e:
        e.result = result  # type: ignore[attr-defined]
        e.table = where[0]  # type: ignore[attr-defined]
        raise
    result.complete = result.stopped_at is None
    return result


def owed_by(plan: Plan, result: SendResult, held: Dict[str, Dict[str, str]]) -> Dict[str, Tuple[int, int]]:
    """Per table, (rows owed, rows owed whose inputs changed): the planned rows the
    record does not hold as built after this publish, and the deletes not sent; a
    candidate is owed as changed, a ``rebuild`` key for the release (``TablePlan``)."""
    out: Dict[str, Tuple[int, int]] = {}
    for table, tp in plan.items():
        settled = result.settled.get(table, {})
        acked = result.acknowledged.get(table, {})
        deletes = [k for k in held[table] if k not in tp.keys and k not in acked]
        changed = sum(1 for k in tp.candidates if k not in settled) + len(deletes)
        out[table] = (changed + sum(1 for k in tp.rebuild if k not in settled), changed)
    return out


def _checksum(hashes: Dict[str, str]) -> str:
    return hashlib.sha256("".join(f"{k}\t{hashes[k]}\n" for k in sorted(hashes)).encode("utf-8")).hexdigest()


def _differs(table: str, year: int) -> None:
    failures.count("row_store_differs")
    failures.current().fail("row-store-differs", subject(table, year))


def check_fits(client: RowStoreClient, tables: List[str]) -> bool:
    """The check's calls, one a table, fit in what is left, each at the slowest call of this
    budget so far: a check that does not is skipped, with the note ``row-store-behind``."""
    return not client.nearly_spent(len(tables))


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
        _differs(table, year)
    return count, equal


def check_season(year: int, expected: Dict[str, Dict[str, str]], client: RowStoreClient) -> List[str]:
    """The tables whose count or checksum differ from ``expected`` (table -> k -> h),
    each recorded ``row-store-differs``."""
    return [table for table in _ordered(expected) if not check_table(year, table, expected[table], client)[1]]


def check_sample(
    year: int, plan: Plan, held: Dict[str, Dict[str, str]], result: SendResult, client: RowStoreClient
) -> List[str]:
    """Rows the publish did not build, built now and compared with the record's hash,
    which the check found the row store holds: a row a wrong digest skipped is not as a
    whole-season build makes it. ``ROW_STORE_CHECK_SAMPLE`` rows a publish, drawn by the
    publish's number so the publishes go round the season; only while building them
    still fits in the budget (at the slowest call so far). The tables where one
    differs, each recorded ``row-store-differs``."""
    size = int(settings.tunable("ROW_STORE_CHECK_SAMPLE"))
    # Rows still owed (a tick builds no row owed only for a release) are not the record's
    # as this code builds them, so they are no sample of a wrong digest.
    pool = []
    for t, tp in plan.items():
        owed = set(tp.candidates) | set(tp.rebuild)
        pool += [(t, k) for k in tp.keys if k not in result.built[t] and k not in owed]
    pool.sort()
    if not pool or size <= 0 or client.nearly_spent(1):
        return []
    sample = random.Random(result.publish).sample(pool, min(size, len(pool)))
    differs: List[str] = []
    for table in _ordered(plan):
        keys = sorted(k for t, k in sample if t == table)
        if not keys:
            continue
        rows = plan[table].build(keys)
        failures.count("row_store_sampled", len(keys))
        wrong = [k for k in keys if rows[k].h != held[table][k]]
        if wrong:
            print(f"ROW STORE {table} {year} differs: {len(wrong)} of {len(keys)} rows not built, {wrong[0]} among them")
            _differs(table, year)
            differs.append(table)
    return differs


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


def record_sent(
    store: str,
    year: int,
    result: SendResult,
    held: Optional[Dict[str, record.Held]] = None,
    generation: Optional[int] = None,
) -> None:
    """Every acknowledged row, and the input digest of every row settled, into the
    last-sent record; ``held``: each table's record as the publish read it;
    ``generation``: the table index generation the publish's rows came from."""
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
            generation,
        )


# --- what is owed -------------------------------------------------------------------


def record_owed(store: str, year: int, owed: Dict[str, Tuple[int, int]], run: "failures.Run") -> None:
    """This publish's tables' debts into the ledger (an entry keeps the time its debt
    began until the debt is paid), then the figures, and ``row-store-owed`` for every
    debt in the ledger older than ``OWED_MAX_S``."""
    now = _now()
    ledger = record.read_owed(store)
    before = {k: dict(v) for k, v in ledger.items()}
    by_entry: Dict[str, Tuple[int, int]] = {}
    for table, (rows, changed) in owed.items():
        entry = owed_entry(table, year)
        r, c = by_entry.get(entry, (0, 0))
        by_entry[entry] = (r + rows, c + changed)
    for entry, (rows, changed) in by_entry.items():
        if rows == 0:
            ledger.pop(entry, None)
            continue
        held = ledger.get(entry)
        since = now if held is None else held["since"]
        # Rows whose inputs changed are judged from when the entry first owed some, which
        # a release's rebuild owed beside them does not move.
        if changed == 0:
            changed_since = None
        elif held is not None and held["changed_since"] is not None:
            changed_since = held["changed_since"]
        else:
            changed_since = now
        ledger[entry] = {"since": since, "rows": rows, "changed": changed, "changed_since": changed_since}
    if ledger != before:
        record.write_owed(store, ledger)
    judge_owed(ledger, run, now)


def record_and_ledger(
    year: int,
    plan: Plan,
    result: SendResult,
    held: Dict[str, "record.Held"],
    hashes_held: Dict[str, Dict[str, str]],
    run: "failures.Run",
    generation: Optional[int] = None,
) -> Dict[str, Tuple[int, int]]:
    """The last-sent record, then what is still owed on the ledger; returns what is owed.
    A record that cannot be written leaves every row the publish planned owed on the
    ledger, then raises: for a past season the ledger is the only thing that brings them
    (rows acknowledged and not recorded are sent again, harmlessly)."""
    owed = owed_by(plan, result, hashes_held)
    try:
        record_sent(STORE, year, result, held, generation)
    except record.RecordUnavailable as unwritten:
        try:
            record_owed(STORE, year, owed_by(plan, SendResult(), hashes_held), run)
        except record.RecordUnavailable as also:
            # Both unwritable: the record's failure is the one named.
            raise unwritten from also
        raise
    record_owed(STORE, year, owed, run)
    return owed


def is_live_entry(entry: str) -> bool:
    """A ledger entry every tick pays: the teams table's, the current season's, and the
    trailing season's while its window is open."""
    return entry == "teams" or trailing.is_live_year(int(entry))


def overdue(entry: str, e: Dict[str, Any], now: float) -> List[Tuple[str, float, int]]:
    """``(subject, age, bound)`` of each failure ``row-store-owed`` an entry's debt is:
    the debt owed longer than ``OWED_MAX_S`` (``row_store/{entry}``), and a live entry's
    rows whose inputs changed owed longer than ``OWED_LIVE_S``
    (``row_store/{entry}/changed``). Two facts, each its own failure, so either clears
    when its own rows are paid."""
    out: List[Tuple[str, float, int]] = []
    if now - e["since"] > OWED_MAX_S:
        out.append((f"row_store/{entry}", now - e["since"], OWED_MAX_S))
    if is_live_entry(entry) and e["changed_since"] is not None and now - e["changed_since"] > OWED_LIVE_S:
        out.append((f"row_store/{entry}/{CHANGED_PART}", now - e["changed_since"], OWED_LIVE_S))
    return out


def judge_owed(ledger: Dict[str, Dict[str, Any]], run: "failures.Run", now: float) -> None:
    oldest = min((e["since"] for e in ledger.values()), default=now)
    failures.gauge("row_store_owed", sum(e["rows"] for e in ledger.values()))
    failures.gauge("row_store_owed_age_s", now - oldest)
    for entry, e in sorted(ledger.items()):
        for subject_, age, bound in overdue(entry, e, now):
            print(
                f"ROW STORE {entry} owes {e['rows']} rows ({e['changed']} changed) for {age / 3600:.2f} h "
                f"(bound {bound / 3600:g} h): {subject_}"
            )
            run.fail("row-store-owed", subject_)


@dataclass
class Payment:
    """What one ledger entry is paid from: ``publish_rows``' year, objects, teams, ``only``
    and ``tables`` (the same files in Arrow, for the digests), all read from one table
    directory, and that directory's table index generation (None when it could not be
    told: the payment then sends nothing)."""

    year: int
    objs: Any
    teams: Optional[List[Team]]
    only: Optional[Tuple[str, ...]]
    tables: Dict[str, Any]
    generation: Optional[int]


def _tables_for(entry: str) -> Payment:
    """What one ledger entry is paid from, read from the pipeline tables (Parquet, through
    ``db_duckdb``): a season's five tables (year, events, team_years, team_events, matches)
    built into its objects, or the newest season's teams table. Every read is of one table
    directory, taken at a fresh check of the table index (``duck.snapshot``): the objects
    the rows are built from and the tables they are digested from are of one generation,
    never older than an index a cycle of this process has just written."""
    base, generation = duck.snapshot()
    if entry == "teams":
        return Payment(
            rs.newest_season(base),
            None,
            rs.teams_from_tables(base),
            ("teams",),
            rs.arrow_from_tables(0, ["teams"], base),
            generation,
        )
    year = int(entry)
    return Payment(
        year, rs.objs_from_tables(year, base), None, None, rs.arrow_from_tables(year, list(SEASONAL), base), generation
    )


def _pay(entry: str, budget: bool) -> bool:
    """One ledger entry paid from its pipeline tables, the sweep's way: no budget."""
    print(f"ROW STORE paying what is owed: {entry}")
    with _collector_frozen():
        p = _tables_for(entry)
    return publish_rows(p.year, p.objs, p.teams, only=p.only, budget=budget, tables=p.tables, payment=p)


def pay_owed(store: str = STORE, live_only: bool = False) -> None:
    """The ledger's debts paid, each from its pipeline tables, oldest first, stopping at
    the first payment that fails; then the ledger judged (``judge_owed``).

    ``live_only=False``, the daily sweep, inside its run, holding the pipeline lock: every
    entry, with no budget. ``live_only=True``, every tick, after its probe, holding the
    pipeline lock: only the live entries (``is_live_entry``) that owe rows whose inputs
    changed, and of them only those rows (``changed_only``), all within one
    ``ROW_STORE_SEND_BUDGET_S`` counted from here, each payment given what is left. Rows
    owed only for a release are the season's next publish's and the sweep's: a tick spends
    nothing on them (interfaces, "Settled after the preparatory ship")."""
    run = failures.current()
    ledger = record.read_owed(store)
    entries = [e for e, _ in sorted(ledger.items(), key=lambda kv: (kv[1]["since"], kv[0]))]
    if live_only:
        owing = [e for e in entries if is_live_entry(e) and ledger[e]["changed"] > 0]
        _pay_live(owing)
        if not owing:
            # Nothing paid, so the ledger is the one just read: an idle tick with no debt
            # makes one metadata call (the ledger's live generation) and nothing else.
            judge_owed(ledger, run, _now())
            return
    # Bounded when the row store is down or slow: one read inside the publish budget first,
    # and the first payment that fails ends the paying for this run. What is left stays on
    # the ledger, for the next publish of its season and the next sweep, and is the failure
    # row-store-owed once it is 26 h old.
    elif entries and _answers_within_budget(entries[0], run):
        for entry in entries:
            if not _pay(entry, budget=False):
                print(f"ROW STORE paying what is owed stopped at {entry}: its payment failed")
                break
    judge_owed(record.read_owed(store), run, _now())


def _pay_live(entries: List[str]) -> None:
    """The tick's payment: the changed rows of each of these entries within what is left
    of one budget. A row store that does not answer costs one payment's budget (its
    ``row-store-failed`` recorded by ``publish_rows``); what is left stays on the ledger
    for the next tick."""
    started = rc._monotonic()
    budget_s = settings.send_budget_s()
    read_s = 0.0
    # This tick's slowest read of each kind (a season's tables, the teams table): a read
    # cannot be cut short once begun, so a later entry's read starts only while more is
    # left than one of its kind took this tick. Nothing is kept from tick to tick.
    slowest_read: Dict[str, float] = {}
    try:
        for entry in entries:
            left = budget_s - (rc._monotonic() - started)
            kind = "teams" if entry == "teams" else "season"
            if left <= slowest_read.get(kind, 0.0):
                print(
                    f"ROW STORE paying what is owed stopped before {entry}: {left:.1f} s left of the budget of "
                    f"{budget_s:g} s, less than this tick's read of a {kind} table ({slowest_read.get(kind, 0.0):.1f} s)"
                )
                return
            print(f"ROW STORE paying what is owed: {entry}")
            # The read of the entry's tables is on the budget's clock. It cannot be cut
            # short once begun; its length is the run figure row_store_owed_read_s, and a
            # read that spends what was left sends nothing (the debt keeps its age).
            read_from = rc._monotonic()
            with _collector_frozen():
                p = _tables_for(entry)
            this_read_s = rc._monotonic() - read_from
            read_s += this_read_s
            slowest_read[kind] = max(slowest_read.get(kind, 0.0), this_read_s)
            left = budget_s - (rc._monotonic() - started)
            if left <= 0:
                print(f"ROW STORE paying what is owed stopped at {entry}: its read spent the budget of {budget_s:g} s")
                return
            if not publish_rows(
                p.year,
                p.objs,
                p.teams,
                only=p.only,
                budget=True,
                budget_left_s=left,
                changed_only=True,
                tables=p.tables,
                payment=p,
            ):
                print(f"ROW STORE paying what is owed stopped at {entry}: its payment failed")
                return
    finally:
        failures.gauge("row_store_owed_read_s", read_s)


def _answers_within_budget(entry: str, run: "failures.Run") -> bool:
    """One read of the row store inside ``ROW_STORE_SEND_BUDGET_S``, before any payment: a
    row store that does not answer is one ``row-store-failed`` (subject the first entry's
    season, or the teams) and no payment this run."""
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    client.start_budget(settings.send_budget_s())
    try:
        client.check("teams", None)
    except PublishStepFailed as e:
        # The payment's outer edge, as publish_rows' (the design's phase 1: a row store
        # that fails costs the run nothing but its failure on record).
        print(f"ROW STORE not paying what is owed: {e}")
        run.fail("row-store-failed", "row_store/teams" if entry == "teams" else subject("year", int(entry)))
        return False
    return True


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
    year: int,
    objs: objs_type,
    teams: Optional[List[Team]],
    names: List[str],
    tables: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, str]], Optional[Dict[str, Any]]]:
    """Each table's objects by key, their ``"d:v:g"`` (input digest, code version and
    digest version),
    and the season's order (when the matches table is among ``names``). ``tables``: the
    run's tables as it built them for its Parquet files (``parquet.ParquetBuild``), which
    are digested as they are; without them each table is built from the objects."""
    tables = tables or {}
    order = boards.season_order(year, objs) if "matches" in names else None
    version = rs.inputs_version()
    index: Dict[str, Dict[str, Any]] = {}
    for table in names:
        if table == "teams":
            if teams is None:
                raise ValueError("a send of the teams table needs the teams")
            index[table] = {t.pk(): t for t in teams}
        else:
            index[table] = rs.season_index(objs, table)
    made = rs.digest_version()
    tags = {
        t: {
            k: f"{d}:{version}:{made}"
            for k, d in rs.input_digests(year, t, index[t], objs, order, tables.get(t)).items()
        }
        for t in names
    }
    return index, tags, order


def plan_publish(
    year: int,
    objs: objs_type,
    teams: Optional[List[Team]],
    names: List[str],
    held: Dict[str, record.Held],
    tables: Optional[Dict[str, Any]] = None,
) -> Plan:
    """The publish of these tables against their records: the rows owed as changed
    (first) and the rows owed only for a release (after), by ``TablePlan``'s rule."""
    index, tags, order = season_inputs(year, objs, teams, names, tables)
    plan: Plan = {}
    for table in names:
        kept = held[table].inputs
        objects = index[table]

        def build(keys: List[str], table: str = table, objects: Dict[str, Any] = objects) -> Dict[str, Row]:
            return rs.build_some(year, table, [objects[k] for k in keys], objs, order)

        candidates, rebuild = [], []
        for k in sorted(tags[table]):
            tag = tags[table][k]
            if kept.get(k) == tag:
                continue
            digest, version, made = tag.split(":")
            old = kept[k].split(":") if k in kept else []
            # Only a digest made the same way (``made``) can say the inputs did not change.
            if len(old) == 3 and old[2] == made and old[0] == digest and old[1] != version:
                rebuild.append(k)
            else:
                candidates.append(k)
        plan[table] = TablePlan(
            keys=set(objects), candidates=candidates, build=build, inputs=tags[table], rebuild=rebuild
        )
    return plan


def changed_only(plan: Plan) -> Plan:
    """The publish of a tick: only the rows owed as changed (with the deletes), none owed
    only for a release (``TablePlan``)."""
    return {
        table: TablePlan(keys=tp.keys, candidates=tp.candidates, build=tp.build, inputs=tp.inputs)
        for table, tp in plan.items()
    }


def expected_hashes(plan: Plan, held: Dict[str, record.Held], result: SendResult) -> Dict[str, Dict[str, str]]:
    """After a complete send, what each table holds: the rows built, and the record's
    hash of every row not built (its inputs and code are the record's)."""
    return {
        table: {k: result.built[table][k] if k in result.built[table] else held[table].rows[k] for k in tp.keys}
        for table, tp in plan.items()
    }


def _index_generation() -> Optional[int]:
    """The live generation of the pipeline's table index (one metadata call): at a cycle's
    publish step its own index write is behind it, so this is no older than the index its
    tables are in. None when there is no index (a store never published to)."""
    from src.google.publish import MANIFEST_OBJECT

    return state_objects.live_generation(storage._bucket(), MANIFEST_OBJECT)


def publish_rows(
    year: int,
    objs: objs_type,
    teams: Optional[List[Team]],
    *,
    only: Optional[Tuple[str, ...]] = None,
    budget: bool = True,
    budget_left_s: Optional[float] = None,
    changed_only: bool = False,
    tables: Optional[Dict[str, Any]] = None,
    payment: Optional["Payment"] = None,
) -> bool:
    """The step the pipeline calls after the snapshot; it always sends (``ROW_STORE_SEND``
    left at phase 3's step 0). ``tables``: the season's tables as the run built them for
    its Parquet files from these objects (``parquet.ParquetBuild.tables``), digested as
    they are. ``payment``: a payment's read of the tables (``_tables_for``), whose index
    generation must be no older than the last-sent record's. ``teams``: the newest season's
    teams, given only by the current season's publishes. ``only=("teams",)``: the
    teams table alone (``refresh_teams``). ``budget=False``: no budget (the sweep's
    ``pay_owed``). ``budget_left_s``: with a budget, what is left of a budget the caller
    began (the tick's ``pay_owed``), in place of a whole ``ROW_STORE_SEND_BUDGET_S``.
    ``changed_only``: build and send only the rows known to have changed inputs (the
    tick's payment, ``changed_only``); what else is owed stays owed.
    False when the step failed (its ``row-store-failed`` recorded), else True."""
    started = rc._monotonic()
    run = failures.current()
    first = "teams" if only == ("teams",) else TABLE_ORDER[0]
    if not budget:
        budget_s = None
    elif budget_left_s is not None:
        budget_s = budget_left_s
    else:
        budget_s = settings.send_budget_s()
    try:
        with _collector_frozen():
            _publish(year, objs, teams, only, run, started, budget_s, changed_only, tables, payment)
    except PublishStepFailed as e:
        # The step's outer edge, the one place its failures are taken in. A row store
        # that is down, slow, refusing or answering another shape, or a last-sent record
        # that cannot be read or written, costs the run nothing: the run's files and
        # snapshot are written, no run is stopped or repeated, and the failure is one
        # row-store-failed; what was not sent is owed, paid by the next tick (a live
        # season) or the sweep. In phases 1 and 2 by the design's "Phase 1" and the
        # plan's decision 6; from phase 3 by the owner's ruling, the plan's Differences
        # item 11.
        print(f"ROW STORE {year} not updated: {e}")
        run.fail("row-store-failed", subject(e.table or first, year))
        return False
    finally:
        failures.gauge("row_store_send_s", rc._monotonic() - started)
        if only != ("teams",) and not is_live_entry(owed_entry(TABLE_ORDER[0], year)):
            # A season that is not live publishes once in a while (its reprocess, the
            # sweep's payment): what the step holds of it goes, so the process holds the
            # live seasons and the teams alone between publishes.
            rs.forget_season(year)
            record.release_season(STORE, year)
    return True


def _publish(
    year: int,
    objs: objs_type,
    teams: Optional[List[Team]],
    only: Optional[Tuple[str, ...]],
    run: "failures.Run",
    started: float,
    budget_s: Optional[float],
    only_changed: bool = False,
    tables: Optional[Dict[str, Any]] = None,
    payment: Optional["Payment"] = None,
) -> None:
    """The step inside its outer edge. The budget (``None``: none) counts from
    ``started``, the step's start: the record's reads, the digests, building the rows,
    every call (the check's included) and the pauses are inside it; the record's and
    ledger's writes come after the calls and are bounded by the storage client's own
    time-outs. With ``only_changed`` it sends ``changed_only(plan)``; what is owed is
    always judged against the whole plan.

    The record keeps the table index generation its newest rows came from: a cycle's,
    read at the step's start (its own index write is behind it), a payment's, the one its
    tables were read at. A payment whose tables are older than the record's (another
    instance's cycle, or a job's, wrote a newer index), or whose generation could not be
    told, sends nothing and leaves the ledger as it was: the debt keeps its age, and the
    note ``row-store-behind`` names the season."""
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    names = _table_names(teams, only)
    held = {table: record.read_held(STORE, table, season_of(table, year)) for table in names}
    if payment is None:
        generation = _index_generation()
    else:
        generation = payment.generation
        recorded = max((h.tables for h in held.values() if h.tables is not None), default=None)
        if generation is None or (recorded is not None and generation < recorded):
            print(
                f"ROW STORE {year} not paid: its tables (table index generation {generation}) are not known to be "
                f"as new as the last-sent record's ({recorded}); nothing sent, the debt kept"
            )
            run.note("row-store-behind", subject(names[0], year))
            return
    plan = plan_publish(year, objs, teams, names, held, tables)
    # The step's fixed cost before its first call: the records' reads and the season's
    # digests, which every publish pays whatever it builds.
    failures.gauge("row_store_plan_s", rc._monotonic() - started)
    hashes_held = {t: h.rows for t, h in held.items()}
    try:
        result = send_plan(
            year,
            changed_only(plan) if only_changed else plan,
            previous=lambda table, season: held[table].rows,
            client=client,
            source=run.source,
            budget_s=None if budget_s is None else max(0.0, budget_s - (rc._monotonic() - started)),
        )
    except RowStoreRefused as e:
        # The acknowledged rows go on the record first, and what is still owed on the
        # ledger, so a later publish sends what is owed and nothing twice.
        failed: SendResult = e.result  # type: ignore[attr-defined]
        record_and_ledger(year, plan, failed, held, hashes_held, run, generation)
        count_sent(failed)
        raise
    owed = record_and_ledger(year, plan, result, held, hashes_held, run, generation)
    count_sent(result)
    left = sum(rows for rows, _ in owed.values())
    if result.stopped_at is not None:
        changed = sum(c for _, c in owed.values())
        print(
            f"ROW STORE {year} behind: the budget of {budget_s:g} s stopped the publish at {result.stopped_at}; "
            f"{left} rows owed, {changed} of them changed"
        )
        run.note("row-store-behind", subject(result.stopped_at, year))
        return
    order = _ordered(plan)
    if order and not check_fits(client, order):
        # Every row is sent and committed, but the check's calls no longer fit in the
        # budget: the next complete publish of the season checks.
        print(f"ROW STORE {year} behind: the budget of {budget_s:g} s left no time for the check; {left} rows owed")
        run.note("row-store-behind", subject(order[0], year))
        return
    if check_season(year, expected_hashes(plan, held, result), client):
        return
    check_sample(year, plan, hashes_held, result, client)
