"""The replay of a match day into the replay row store (interfaces, section 6.6; the
plan's decision 11).

``python -m src.row_store.replay --day YYYY-MM-DD --season 2026 [--batch-rows N]
[--pause-s S]`` or ``--season 2026 --list-days``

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
  are sent against the replay's record of what it sent, kept in memory.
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
from typing import Callable, Dict, Iterator, List, Optional, Set, Tuple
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
        # table -> k -> h, what the replay row store holds after the last publish
        self.record: Dict[str, Dict[str, str]] = {}
        self.results: List[sd.SendResult] = []

    def _tables(self) -> rs.Tables:
        return tables_at(self.season, season_at(self.base, self.masked, self.seed))

    def _send(self, matches: int, tables: rs.Tables, previous: Callable[[str, Optional[int]], Dict[str, str]]) -> str:
        i = len(self.results)
        started = rc._monotonic()
        result = sd.send_season(self.season, tables, previous=previous, client=self.client, source=SOURCE, budget_s=None)
        send_s = rc._monotonic() - started
        if result.publish is None or not result.complete:
            raise RuntimeError(f"publish {i} of the replay sent with no budget and did not complete")
        for table, acked in result.acknowledged.items():
            held = self.record.setdefault(table, {})
            for k, h in acked.items():
                if h is None:
                    held.pop(k, None)
                else:
                    held[k] = h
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
        tables = self._tables()
        held = {t: self.client.keys(t, sd.season_of(t, self.season)) for t in tables}
        self.record = {t: dict(h) for t, h in held.items()}
        return self._send(0, tables, lambda table, year: held[table])

    def publish(self, i: int) -> str:
        """Publish ``i``: the matches of the day's ``i``-th minute played."""
        if i != len(self.results) or i < 1:
            raise RuntimeError(f"publish {i} out of turn: {len(self.results)} sent")
        minute = self.plan.minutes[i - 1]
        self.masked -= set(minute)
        before = {t: dict(h) for t, h in self.record.items()}
        return self._send(len(minute), self._tables(), lambda table, year: before.get(table, {}))

    def run(self) -> None:
        self.publish_zero()
        for i in range(1, len(self.plan.minutes) + 1):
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


def replay_day(season: int, day: str) -> None:
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    Replay(season, day, client, load_season(season), epa_seed(season)).run()


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.row_store.replay")
    parser.add_argument("--season", type=int, required=True)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--day")
    which.add_argument("--list-days", action="store_true")
    parser.add_argument("--batch-rows", type=int)
    parser.add_argument("--pause-s", type=float)
    args = parser.parse_args(argv)
    if args.day is not None:
        datetime.strptime(args.day, "%Y-%m-%d")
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
                replay_day(args.season, args.day)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
