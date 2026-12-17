"""The replay of a match day into the replay row store (interfaces, section 6.6; the
plan's decision 11).

``python -m src.row_store.replay --day YYYY-MM-DD --season 2026 --max-publishes N
[--batch-rows N] [--pause-s S]`` or ``--season 2026 --list-days``

A run replays a slice of the day: publish 0 and at most ``--max-publishes`` minutes,
a bound it refuses to start without. Before it writes it prints the slice's projected
publishes, upserts and deletes (``Replay.project``).

It runs as the Cloud Run job ``statbotics-replay`` (``make replay-match-day``) inside
``failures.run("job-replay")``, sending to the row store ``replay`` only, with no
budget. It reads the season from the pipeline tables and the EPA seed as a cycle reads
it, and asks TBA nothing. A match's day is the date of its time in its event's time
zone (UTC for an event with none).

- **Publish 0** brings the replay row store to the season as at the day's start: every
  match scored on the day or after it is unplayed (``unplayed``), the season is rated
  again as a cycle rates it (averages, records, EPA), and the rows are sent against the
  replay row store's own keys. It is left out of every timing figure.
- **Each later publish** holds the matches whose time falls in one minute of the day:
  they are played again, the season is rated again, and the rows whose hash changed
  are sent against the replay's record of what it sent, kept in memory with each row's
  input digest. Every publish is planned as the pipeline's (``send.plan_publish``):
  only the rows whose inputs changed are built, which sends exactly what a
  whole-season build diffed against the record sends, at a fraction of the build.
  Publish 0, from the row store's keys alone, builds every row.
- **Rankings and alliances** are TBA's, which only the ingest writes; the replay runs
  no ingest, so they stay as the tables hold them in every publish, and its row counts
  leave out ranking moves.

It writes nothing to Google's storage or the site bucket: its one write outside the
replay row store is its source's failure record in the private bucket. It prints one
line per publish: ``replay {day} publish={i} matches={m} upserts=… deletes=…
rows_written=… send_s=…``. ``--list-days`` sends nothing and prints
``{day} {scored matches} week={w}`` for each match day of the season.
"""

import argparse
import os
import sys
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

from src import failures, settings
from src.data import wins
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import objs_type
from src.db.models import Event, Match, TeamYear
from src.db.models.match import MatchORM
from src.db_duckdb.schema import columns
from src.failures import sentry
from src.row_store import client as rc
from src.row_store import record
from src.row_store import rows as rs
from src.row_store import send as sd
from src.row_store.client import RowStoreClient
from src.types.enums import MatchStatus

SOURCE = "job-replay"
STORE = "replay"

# The columns of a match TBA gives only once it is scored, and those the EPA step
# sets: an unplayed match has none of them, as the ingest makes it.
_KEPT_SIDE = {"1", "2", "3", "dq", "surrogate", "alliance"}
UNPLAYED_COLUMNS: Tuple[str, ...] = tuple(
    name
    for name, _, _ in columns(MatchORM)
    if name in ("winner", "pre_epas", "epas")
    or name.startswith("epa_")
    or (name.split("_", 1)[0] in ("red", "blue") and name.split("_", 1)[1] not in _KEPT_SIDE)
)


# --- the season and its day ---------------------------------------------------------


def load_season(season: int) -> objs_type:
    """The season as the pipeline tables hold it."""
    return rs.objs_from_tables(season)


def epa_seed(season: int) -> Dict[int, Dict[int, TeamYear]]:
    """The prior seasons' team years the EPA step starts from, read as a cycle reads them."""
    from src.data import main as data_main

    return data_main._read_epa_seed(season)


def match_day(match: Match, events: Dict[str, Event]) -> str:
    zone = events[match.event].timezone
    when = datetime.fromtimestamp(match.time, timezone.utc)
    if zone is not None:
        when = when.astimezone(ZoneInfo(zone))
    return when.date().isoformat()


def _scored(objs: objs_type) -> List[Match]:
    return [m for m in objs[4].values() if m.status == MatchStatus.COMPLETED]


def match_days(objs: objs_type) -> List[Tuple[str, int, int]]:
    """Each day with a scored match: the day, its scored matches and its (first) week."""
    counts: Dict[str, int] = {}
    weeks: Dict[str, int] = {}
    for m in _scored(objs):
        day = match_day(m, objs[2])
        counts[day] = counts.get(day, 0) + 1
        weeks[day] = m.week if day not in weeks else min(weeks[day], m.week)
    return [(day, counts[day], weeks[day]) for day in sorted(counts)]


@dataclass
class DayPlan:
    day: str
    # every match scored on the day or after it: unplayed at the day's start
    masked: Set[str]
    # the day's scored matches, one list a minute of their time, in time order
    minutes: List[List[str]] = field(default_factory=list)


def day_plan(objs: objs_type, day: str) -> DayPlan:
    by_minute: Dict[int, List[str]] = {}
    masked: Set[str] = set()
    for m in _scored(objs):
        d = match_day(m, objs[2])
        if d >= day:
            masked.add(m.key)
        if d == day:
            by_minute.setdefault(m.time // 60, []).append(m.key)
    if not by_minute:
        raise ValueError(f"the season holds no scored match on {day}")
    # The season's score spread is made from the week 1 matches scored at the day's
    # start, and every starting rating divides by it (``get_init_epa``). A cycle never
    # rates a season with none scored: before its first week 1 match a season runs on
    # placeholder means (``avg.process_year``), kept only for the season to come.
    start = process_year_avg(deepcopy(objs[0]), [m for m in objs[4].values() if m.key not in masked])
    if not start.score_sd:
        raise ValueError(
            f"{day} cannot be replayed: its start holds no scored week 1 match, from which the "
            "season's score average and spread are made, so the season cannot be rated as at "
            "that start; replay a later day"
        )
    return DayPlan(day=day, masked=masked, minutes=[sorted(by_minute[t]) for t in sorted(by_minute)])


def unplayed(match: Match) -> None:
    """The match as the ingest makes one not yet scored."""
    match.status = MatchStatus.UPCOMING
    for name in UNPLAYED_COLUMNS:
        setattr(match, name, None)


def season_at(base: objs_type, masked: Set[str], seed: Dict[int, Dict[int, TeamYear]]) -> objs_type:
    """The season with the ``masked`` matches unplayed, rated as a cycle rates it
    (``src.data.main.process_year``: averages, records, EPA)."""
    objs = deepcopy(base)
    for key in masked:
        unplayed(objs[4][key])
    objs = (process_year_avg(objs[0], list(objs[4].values())), *objs[1:])
    objs = wins.process_year(objs)
    return process_year_epa(objs, seed)


def tables_at(season: int, objs: objs_type) -> rs.Tables:
    """The season's rows as a publish sends them (no ``teams``: the replayed season is
    not the newest)."""
    return rs.with_boards(season, objs, rs.build_rows(season, objs, None))


# --- the publishes ------------------------------------------------------------------


class Replay:
    def __init__(
        self,
        season: int,
        day: str,
        client: RowStoreClient,
        base: objs_type,
        seed: Dict[int, Dict[int, TeamYear]],
    ) -> None:
        self.season = season
        self.day = day
        self.client = client
        self.base = base
        self.seed = seed
        self.plan = day_plan(base, day)
        self.masked = set(self.plan.masked)
        # table -> what the replay row store holds after the last publish (k -> h) and
        # the input digests of those rows, as the pipeline's last-sent record keeps them
        self.record: Dict[str, record.Held] = {}
        self.results: List[sd.SendResult] = []

    def _planned(self, masked: Set[str], held: Dict[str, record.Held]) -> sd.Plan:
        """The publish of the season rated with ``masked`` unplayed, planned as the
        pipeline plans its publish (``send.plan_publish``): only the rows whose inputs
        differ from ``held``'s are built, and those whose hash differs are sent."""
        objs = season_at(self.base, masked, self.seed)
        return sd.plan_publish(self.season, objs, None, list(rs.SEASONAL), held)

    def _held_at_start(self) -> Dict[str, record.Held]:
        """The row store's own keys, with no input digests: every row is built."""
        return {
            t: record.Held(rows=self.client.keys(t, sd.season_of(t, self.season)), inputs={}) for t in rs.SEASONAL
        }

    def project(self, minutes: int) -> Tuple[int, int]:
        """The upserts and deletes publish 0 and the day's first ``minutes`` minutes will
        send, worked out before anything is written: each publish rated, planned and its
        rows built as it will be, and each changed row counted by the rule ``send_plan``
        sends by (a hash other than the record's; a key the season no longer holds), the
        record carried from one to the next by ``record.taken``. It costs a second
        rating of every publish, and reads the row store's keys."""
        held = self._held_at_start()
        masked = set(self.masked)
        batch_rows = int(settings.tunable("ROW_STORE_BATCH_ROWS"))
        upserts = deletes = 0
        for i in range(minutes + 1):
            if i:
                masked -= set(self.plan.minutes[i - 1])
            plan = self._planned(masked, held)
            after: Dict[str, record.Held] = {}
            for table, tp in plan.items():
                before = held[table].rows
                acked: Dict[str, Optional[str]] = {k: None for k in before if k not in tp.keys}
                built: Dict[str, str] = {}
                keys = tp.candidates + tp.rebuild
                for start in range(0, len(keys), batch_rows):
                    for k, row in tp.build(keys[start : start + batch_rows]).items():
                        built[k] = tp.inputs[k]
                        if before.get(k) != row.h:
                            acked[k] = row.h
                upserts += sum(1 for h in acked.values() if h is not None)
                deletes += sum(1 for h in acked.values() if h is None)
                after[table] = record.taken(table, held[table], acked, built)
            held = after
        return upserts, deletes

    def _send(self, matches: int, held: Dict[str, record.Held]) -> str:
        i = len(self.results)
        plan = self._planned(self.masked, held)
        started = rc._monotonic()
        result = sd.send_plan(
            self.season,
            plan,
            previous=lambda table, year: held[table].rows,
            client=self.client,
            source=SOURCE,
            budget_s=None,
        )
        send_s = rc._monotonic() - started
        if result.publish is None or not result.complete:
            raise RuntimeError(f"publish {i} of the replay sent with no budget and did not complete")
        self.record = {
            t: record.taken(t, held[t], result.acknowledged[t], result.settled[t]) for t in held
        }
        self.results.append(result)
        sd.count_sent(result)
        failures.gauge("row_store_send_s", send_s)
        totals = {key: sum(t[key] for t in result.tables.values()) for key in ("upserts", "deletes", "rows_written")}
        line = (
            f"replay {self.day} publish={i} matches={matches} upserts={totals['upserts']} "
            f"deletes={totals['deletes']} rows_written={totals['rows_written']} send_s={send_s:.3f}"
        )
        print(line, flush=True)
        return line

    def publish_zero(self) -> str:
        """The replay row store brought to the season as at the day's start, from its
        own keys."""
        if self.results:
            raise RuntimeError("publish 0 is the replay's first")
        return self._send(0, self._held_at_start())

    def publish(self, i: int) -> str:
        """Publish ``i``: the matches of the day's ``i``-th minute played."""
        if i != len(self.results) or i < 1:
            raise RuntimeError(f"publish {i} out of turn: {len(self.results)} sent")
        minute = self.plan.minutes[i - 1]
        self.masked -= set(minute)
        return self._send(len(minute), self.record)

    def run(self, max_publishes: int) -> None:
        """Publish 0 and the day's first ``max_publishes`` minutes (all of them when the
        day has fewer), after the projected line: ``replay {day} projected
        publishes={p} minutes={n}/{day's minutes} upserts=… deletes=…``."""
        if max_publishes < 1:
            raise ValueError("a replay needs a bound of at least one publish after publish 0")
        minutes = min(max_publishes, len(self.plan.minutes))
        upserts, deletes = self.project(minutes)
        print(
            f"replay {self.day} projected publishes={minutes + 1} minutes={minutes}/{len(self.plan.minutes)} "
            f"upserts={upserts} deletes={deletes}",
            flush=True,
        )
        self.publish_zero()
        for i in range(1, minutes + 1):
            self.publish(i)


# --- the job ------------------------------------------------------------------------


@contextmanager
def _tunables(values: Dict[str, str]) -> Iterator[None]:
    """These settings for this run alone, as they were afterwards."""
    saved = {name: os.environ[name] for name in values if name in os.environ}
    os.environ.update(values)
    try:
        yield
    finally:
        for name in values:
            if name in saved:
                os.environ[name] = saved[name]
            else:
                del os.environ[name]


def replay_day(season: int, day: str, max_publishes: int) -> None:
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    Replay(season, day, client, load_season(season), epa_seed(season)).run(max_publishes)


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.row_store.replay")
    parser.add_argument("--season", type=int, required=True)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--day")
    which.add_argument("--list-days", action="store_true")
    parser.add_argument("--max-publishes", type=int)
    parser.add_argument("--batch-rows", type=int)
    parser.add_argument("--pause-s", type=float)
    args = parser.parse_args(argv)
    if args.day is not None:
        datetime.strptime(args.day, "%Y-%m-%d")
        # A slice of a day answers the replay's question; a whole day costs hours and
        # tens of millions of rows written, so no run is unbounded by accident.
        if args.max_publishes is None or args.max_publishes < 1:
            parser.error("--day needs --max-publishes N (N >= 1): the publishes after publish 0")
    overrides: Dict[str, str] = {}
    if args.batch_rows is not None:
        overrides["ROW_STORE_BATCH_ROWS"] = str(args.batch_rows)
    if args.pause_s is not None:
        overrides["ROW_STORE_PAUSE_S"] = str(args.pause_s)
    sentry.init()
    with failures.run(SOURCE, long=True, season=args.season):
        if args.list_days:
            for day, scored, week in match_days(load_season(args.season)):
                print(f"{day} {scored} week={week}")
        else:
            with _tunables(overrides):
                replay_day(args.season, args.day, args.max_publishes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
