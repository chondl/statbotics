"""The watcher's rows (the details, "Writing", "Rows").

Rows are built only where the input digest changed and handed to the rows writer only
where the built row's hash changed, by the row store's own rule
(`send.plan_publish` against what the watcher last handed over, kept in memory), and sent
with `send.send_plan` in publishes the writer makes one at a time, one for each priority
group the cycle hands over (`handover`: the score's own rows, the playing rows, the
start-only rows), so the API's publish number advances for the own rows while the rest are
still being built. The digests are taken once a cycle (`Rows.plan`) and the rows built a
group at a time (`Rows.build`). The watcher's batches and pauses are its own settings
(``WATCHER_ROW_BATCH_ROWS``, ``WATCHER_ROW_PAUSE_S``). At each batch boundary of a
season-wide publish, when a score's own rows wait (``own_waiting``, the rows writer's), the
publish commits what it sent and stops; the own rows' publish goes next, and the rows not
sent wait again behind it (``Outcome.rest``, `writers.Writer`), so a score is never queued
behind a long send.

Two views of each table are kept: ``planned``, what the watcher last handed to the writer
(the next cycle's plan is made against it), and ``written``, the row store's last-sent
record as the watcher last wrote it (read at the start and again at a handover, through
`record`, the store unit 3 chooses for the process). A publish that fails puts its rows
back to their ``written`` state in ``planned``, so the next cycle builds and sends them
again.

A publish carries the holder's number when the watcher holds the right from the grant
(the row store refuses an older holder, 409, which is ``watcher-lease-lost``: the right is
gone and the watcher stops).
"""

import threading
import time
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from src import clock, failures
from src.data.utils import objs_type
from src.db.models import Team
from src.row_store import record
from src.row_store import send
from src.row_store.client import PublishStepFailed, RowStoreClient, RowStoreRefused
from src.row_store.rows import SEASONAL, Row
from src.watcher.writers import OWN, Batch, Outcome

# A row's key in the writer: (season, table, row key).
RowKey = Tuple[int, str, str]
# A row handed over: the row (None: deleted) and its "d:v:g" input tag.
Item = Tuple[Optional[Row], Optional[str]]


@dataclass
class RowPlan:
    """A season's rows to hand over, found and not yet built (`Rows.plan`): ``keys``, every
    row to build or delete, which the watcher splits into its priority groups
    (`handover.groups`) and builds a group at a time (`Rows.build`)."""

    year: int
    tables: send.Plan
    deletes: Dict[str, List[str]]
    keys: Set[RowKey]

    def digests(self) -> Dict[str, Dict[str, str]]:
        """Each table's input tag of every object the season holds (``send.season_inputs``):
        the render reads from them which objects moved (`files.Changes`), so the season is
        digested once a cycle."""
        return {table: tp.inputs for table, tp in self.tables.items()}


def names(year: int, teams: Optional[List[Team]]) -> List[str]:
    """The tables a season's publish holds: the seasonal ones, and the teams table with
    the newest season's."""
    return list(SEASONAL) + ([] if teams is None else ["teams"])


class HolderOlder(RowStoreRefused):
    """The row store refused the publish's opening because a newer holder has published
    (409 ``holder n is older than m``): this watcher's write right is gone."""


# The row store's refusal of an older holder (api-worker/src/row_store/holder.ts): a 409
# whose answer carries this code, read by the code, never by the wording;
# tests/data/row_store_holder_contract.json holds both sides to it.
HOLDER_OLDER = "holder-older"


class HolderClient(RowStoreClient):
    """The row store's client whose publish opening carries the holder's number."""

    def __init__(self, url: str, token: str, holder: Callable[[], Optional[int]]) -> None:
        super().__init__(url, token, send.STORE)
        self._holder = holder

    def begin(self, source: str, meta: Dict[str, Any]) -> int:
        n = self._holder()
        try:
            return super().begin(source, meta if n is None else {**meta, "holder": n})
        except RowStoreRefused as e:
            if n is not None and e.status == 409 and e.code == HOLDER_OLDER:
                raise HolderOlder(str(e)) from e
            raise


class Rows:
    def __init__(self, client: RowStoreClient, batch_rows: int, pause_s: float, source: str = "watcher") -> None:
        self.client = client
        self.source = source
        self.batch_rows = batch_rows
        self.pause_s = pause_s
        # Whether a score's own rows wait behind the write in flight (the rows writer's
        # `Writer.own_waiting`, set by the watcher): a season-wide publish gives way to them.
        self.own_waiting: Callable[[], bool] = lambda: False
        # Called when a write meets another holder's (the watcher tells the upload process).
        self.on_lost: Callable[[], None] = lambda: None
        self._lock = threading.Lock()
        self.planned: Dict[Tuple[int, str], record.Held] = {}
        self.written: Dict[Tuple[int, str], record.Held] = {}
        # Rows upserted and rows written as the row store metered them, all publishes.
        self.upserted = 0
        self.rows_written = 0
        # Seconds the rows writer spent in publishes (each season's, its batches, pauses and
        # commit), all publishes: the cycle line's ``rows_send_s``, so the send's rows a second
        # is ``rows_upserted`` over it.
        self.send_s = 0.0
        self._monotonic: Callable[[], float] = time.monotonic
        self.lost = False
        # Whether a write may start (the watcher's right, `Watcher.may_write`); asked before
        # each season's publish.
        self.may_write: Callable[[], bool] = lambda: True

    def load(self, year: int, tables: List[str]) -> None:
        """The season's last-sent records, read at the start and again at a handover (what
        the process held of them forgotten first, so they are read from the bucket). Only
        this season's records are forgotten: the copies held of another season's are the
        ETags its next record write is made over, and forgetting them would make that write
        one for an absent record, refused as another writer's (``watcher-lease-lost``)."""
        from src.google import state_objects

        with self._lock:
            for table in tables:
                state_objects.release_r2(record.record_key(send.STORE, table, send.season_of(table, year)))
                held = record.read_held(send.STORE, table, send.season_of(table, year))
                self.written[(year, table)] = held
                self.planned[(year, table)] = deepcopy(held)

    def plan(self, year: int, objs: objs_type, teams: Optional[List[Team]]) -> "RowPlan":
        """The season's rows whose inputs changed since they were last handed over (to be
        built) and the rows the season no longer holds (to be deleted): the digests, by
        `send.plan_publish` against ``planned``."""
        tables = names(year, teams)
        with self._lock:
            held = {t: self.planned[(year, t)] for t in tables}
            plan = send.plan_publish(year, objs, teams, tables, held)
            deletes = {table: sorted(set(held[table].rows) - tp.keys) for table, tp in plan.items()}
        keys = {(year, table, k) for table, tp in plan.items() for k in tp.candidates + tp.rebuild}
        keys |= {(year, table, k) for table, ks in deletes.items() for k in ks}
        return RowPlan(year=year, tables=plan, deletes=deletes, keys=keys)

    def build(self, plan: "RowPlan", keys: Set[RowKey]) -> Dict[RowKey, Item]:
        """These keys of the plan: each row built, kept where its hash differs from what was
        last handed over, and each deleted row (None). Rows are built outside the lock, so
        the rows writer settles a publish meanwhile; ``planned`` takes them under it."""
        year = plan.year
        out: Dict[RowKey, Item] = {}
        for table, tp in plan.tables.items():
            want = [k for k in tp.candidates + tp.rebuild if (year, table, k) in keys]
            gone = [k for k in plan.deletes[table] if (year, table, k) in keys]
            built = tp.build(want) if want else {}
            with self._lock:
                h = self.planned[(year, table)]
                for k in want:
                    row = built[k]
                    if h.rows.get(k) != row.h:
                        out[(year, table, k)] = (row, tp.inputs[k])
                    h.rows[k] = row.h
                    h.inputs[k] = tp.inputs[k]
                for k in gone:
                    out[(year, table, k)] = (None, None)
                    h.rows.pop(k, None)
                    h.inputs.pop(k, None)
        return out

    def changed(self, year: int, objs: objs_type, teams: Optional[List[Team]]) -> Dict[RowKey, Item]:
        """Every row of the season whose inputs changed since it was last handed over and
        whose hash differs, and every row the season no longer holds (None)."""
        plan = self.plan(year, objs, teams)
        return self.build(plan, plan.keys)

    def past_season(self, year: int, store: Any, whole: bool) -> Dict[RowKey, Item]:
        """A past season's rows from its tables in the private bucket
        (``watcher/parquet/{year}/{table}.parquet``, installed from a past-season run), built
        where their inputs differ from the season's last-sent record and kept where the hash
        differs, with the deletes of keys the season no longer holds: what a recompute of the
        season sends. ``whole`` (a ``--rows-only`` run, the fill): against the row store's own
        keys instead, every row built, so the row store ends holding the tables' rows
        whatever the record said. A table the bucket lacks is raised: the season's tables
        are installed whole or not at all."""
        import tempfile
        from pathlib import Path

        from src.db_duckdb.schema import PARQUET_PREFIX
        from src.row_store import rows as rs

        tables = names(year, None)
        with tempfile.TemporaryDirectory(prefix="watcher-past-rows-") as base:
            folder = Path(base) / PARQUET_PREFIX / str(year)
            folder.mkdir(parents=True)
            for table in ["year", *rs.OBJS_INDEX]:
                key = f"watcher/parquet/{year}/{table}.parquet"
                got = store.read(key)
                if got is None:
                    raise FileNotFoundError(f"{key} is absent: the season's tables were not installed")
                (folder / f"{table}.parquet").write_bytes(got.body)
            objs = rs.objs_from_tables(year, base)
        self.load(year, tables)
        if whole:
            with self._lock:
                for table in tables:
                    keys = self.client.keys(table, send.season_of(table, year))
                    self.written[(year, table)] = record.Held(rows=dict(keys), inputs={})
                    self.planned[(year, table)] = record.Held(rows=dict(keys), inputs={})
        plan = self.plan(year, objs, None)
        return self.build(plan, plan.keys)

    def hashes(self, year: int) -> Dict[str, str]:
        """``table/key`` -> hash of every row the watcher computed for the season (the
        freeze)."""
        with self._lock:
            return {
                f"{table}/{k}": h
                for (y, table), held in self.planned.items()
                if y == year
                for k, h in held.rows.items()
            }

    def write(self, batch: Batch) -> Outcome:
        """One publish per season of the batch's rows (the writer's thread)."""
        by_year: Dict[int, Dict[str, Dict[str, Item]]] = {}
        for (year, table, k), item in batch.items.items():
            by_year.setdefault(year, {}).setdefault(table, {})[k] = item
        written: Set[RowKey] = set()
        failed: Set[RowKey] = set()
        rest: Set[RowKey] = set()
        give_way = None if batch.step == OWN else self.own_waiting
        for year in sorted(by_year):
            if rest:
                # An earlier season's publish gave way: this season's rows wait with it.
                rest |= {(year, t, k) for t, items in by_year[year].items() for k in items}
                continue
            if self.may_write():
                started = self._monotonic()
                ok, bad, left = self._publish(year, by_year[year], give_way)
                with self._lock:
                    self.send_s += self._monotonic() - started
            else:
                # No right to write: nothing is sent, and the rows go back to what the row
                # store holds, so the next holder's cycles send them.
                with self._lock:
                    before = {t: deepcopy(self.written[(year, t)]) for t in by_year[year]}
                ok, bad, left = self._settle(year, by_year[year], before, send.SendResult())
            written |= ok
            failed |= bad
            rest |= left
        return Outcome(
            batch=batch, written=written, failed=failed, done_ms=clock.now_ms(), rest={k: batch.items[k] for k in rest}
        )

    def _lose(self) -> None:
        self.lost = True
        self.on_lost()

    def _publish(
        self, year: int, tables: Dict[str, Dict[str, Item]], give_way: Optional[Callable[[], bool]]
    ) -> Tuple[Set[RowKey], Set[RowKey], Set[RowKey]]:
        with self._lock:
            before = {t: deepcopy(self.written[(year, t)]) for t in tables}
        plan: send.Plan = {}
        for table, items in tables.items():
            upserts = {k: row for k, (row, _) in items.items() if row is not None}
            deletes = {k for k, (row, _) in items.items() if row is None}
            plan[table] = send.TablePlan(
                keys=(set(before[table].rows) | set(upserts)) - deletes,
                candidates=sorted(upserts),
                build=lambda keys, upserts=upserts: {k: upserts[k] for k in keys},
                inputs={k: tag for k, (row, tag) in items.items() if row is not None and tag is not None},
            )
        try:
            result = send.send_plan(
                year,
                plan,
                previous=lambda table, season: before[table].rows,
                client=self.client,
                source=self.source,
                budget_s=None,
                batch_rows=self.batch_rows,
                pause_s=self.pause_s,
                give_way=give_way,
            )
        except HolderOlder as e:
            # A newer holder has published: this watcher's right is gone, as at a
            # conflicting record write. It writes nothing more and stops (the details, "The
            # write right"; kept, allowed_fallbacks.json).
            print(f"WATCHER ROWS {year}: {e}")
            failures.current().fail("watcher-lease-lost", "row_store/holder")
            self._lose()
            return self._settle(year, tables, before, getattr(e, "result", None) or send.SendResult())
        except PublishStepFailed as e:
            # Tried again as built (client.TRIES), then recorded with its table; the rows
            # it did not send go back to their written state and the next cycle sends
            # them (the design, "Failures stay visible"; kept, allowed_fallbacks.json).
            table = e.table if getattr(e, "table", None) else sorted(tables)[0]
            print(f"WATCHER ROWS {year}: publish not made: {e}")
            failures.current().fail("row-store-failed", send.subject(table, year))
            partial: send.SendResult = getattr(e, "result", None) or send.SendResult()
            return self._settle(year, tables, before, partial)
        return self._settle(year, tables, before, result)

    def _settle(
        self,
        year: int,
        tables: Dict[str, Dict[str, Item]],
        before: Dict[str, record.Held],
        result: send.SendResult,
    ) -> Tuple[Set[RowKey], Set[RowKey], Set[RowKey]]:
        """The record takes what the row store acknowledged; what it did not goes back,
        except after a publish that gave way to a score's own rows: what it did not send is
        left to wait again (the third set), neither written nor failed."""
        committed = result.publish is not None and (result.complete or result.gave_way)
        if committed:
            try:
                send.record_sent(send.STORE, year, result, before, None)
            except record.LeaseLost as e:
                # Another watcher wrote a record since this one read it: the right is
                # gone. Never read again and applied again; the watcher stops writing
                # (the details, "The write right"; kept, allowed_fallbacks.json).
                print(f"WATCHER ROWS {year}: {e}")
                failures.current().fail("watcher-lease-lost", "row_store/main")
                self._lose()
        written: Set[RowKey] = set()
        failed: Set[RowKey] = set()
        rest: Set[RowKey] = set()
        with self._lock:
            for table, items in tables.items():
                acked = result.acknowledged.get(table, {}) if committed else {}
                settled = result.settled.get(table, {}) if committed else {}
                w = self.written[(year, table)]
                p = self.planned[(year, table)]
                for k, (row, tag) in items.items():
                    expected = None if row is None else row.h
                    sent_or_same = k in acked or (row is not None and before[table].rows.get(k) == row.h)
                    if sent_or_same and (k not in acked or acked[k] == expected):
                        if row is None:
                            w.rows.pop(k, None)
                            w.inputs.pop(k, None)
                        else:
                            w.rows[k] = row.h
                            if k in settled:
                                w.inputs[k] = settled[k]
                        written.add((year, table, k))
                        continue
                    if result.gave_way and k not in acked:
                        rest.add((year, table, k))
                        continue
                    failed.add((year, table, k))
                    if p.rows.get(k) == expected:
                        # Not handed over again since: back to what the row store holds.
                        if k in w.rows:
                            p.rows[k] = w.rows[k]
                            if k in w.inputs:
                                p.inputs[k] = w.inputs[k]
                            else:
                                p.inputs.pop(k, None)
                        else:
                            p.rows.pop(k, None)
                            p.inputs.pop(k, None)
            for t in result.tables.values():
                self.upserted += t["upserts"]
                self.rows_written += t["rows_written"]
        return written, failed, rest
