"""The watcher: the rebuild, the cycle and the calls the grant makes (the design, "The
design"; the details, "Writing", "Starting, deploys and restarts", "Failures").

**The rebuild** (`rebuild`): read the records (the row store's last-sent records, the
private manifest), the past seasons' team years, ask TBA afresh for every path the tiers
name, compute each live season whole. Nothing is written before it ends; ``ready`` then
answers 200.

**A cycle** (`cycle`): take what the writers finished (recording what they wrote and
judging lateness); keep the write right; ask TBA by the tiers, then the rankings and
alliances that follow; compute each live season whose answers changed, whole
(`season.compute_season`); then, holding the right, hand the writers their work in
`handover.order`: the score's own rows, the playing rows and the start-only rows, each
built and handed over as its own batch before the file render starts, then each season's
own files and its season-wide files. The cycle does not wait for a write, except before the
records are read again (a right newly given, a resync, a past season's rows), when it waits,
at most `Settings.read_again_wait_s`, for every write handed over (`_quiet_records`): a write
landing while its record is read leaves an older ETag held and the next write refused as
another writer's. The wait is on the line (`read_again_s`) and in its lateness (`behind_s`).
It ends with its line, the events gone blind, and a checkpoint of the run's record.

**The calls** (`server.py`): ``ready``, ``stop`` (start no new cycle, finish the writes,
give up the right), ``freeze`` (the answers held and the digests computed for them, for
the nightly pass), ``resync`` (read the records again and write every difference),
``changed`` (paths the starter saw change, asked until the watcher's answers carry the
same digests) and ``past`` (a past-season run's result).

**Live copies every cycle** (the watcher-in-production details): holding the right, a
cycle first brings the live copies in line with the clock (`Files.sync_live`), so an event
entering its window gets its copy without a score, and purges the copies it changed.

**A past-season result** (`past_run.py`; the details, "Past-season runs"), handed over by
the grant after the nightly check, is installed at the next cycle holding the right: the
run's tables, stored answers and record summary to their keys, its season merged into the
past copy and its epoch into the index header (``watcher/index_header.json``, which only the
watcher writes), the copy read again; the season's entries leave the index at its next
write, which is made even when no file changed, with any Events order files window close
writes after it; every live season is computed again and the current one rendered whole;
the season's rows are sent from its tables behind the cycle's own rows. A ``rows: "whole"``
result (``--rows-only``) sends every row of the season against the row store's own keys.
"""

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import zstandard

import src.constants as constants
from src import clock, failures
from src.data.utils import objs_type
from src.db.models import Team
from src.google import storage
from src.google.year_path import year_from_path
from src.site.season_figures import season_figures_path
from src.watcher import asking, files as files_mod, handover, journal
from src.watcher.answers import Answers
from src.watcher.asking import Ask
from src.watcher.config import Settings
from src.watcher.grant import Keeper
from src.watcher.lines import CycleLines, process_memory_mb
from src.watcher.past import live_years
from src.watcher.writers import OWN, SEASON, Batch, Outcome, Writer

# The cycle's steps timed on its line (`lines.FIELDS`).
STEPS = ("ask_s", "compute_s", "plan_s", "build_s", "render_s", "handover_s")
# Which of them each step of `handover.order` counts toward.
STEP_OF = {handover.PLAN: "plan_s", handover.BUILD: "build_s", handover.RENDER: "render_s",
           handover.HAND_ROWS: "handover_s", handover.HAND_FILES: "handover_s"}


def frozen_key(year: int) -> str:
    return f"watcher/{year}/frozen.json.zst"


def year_of(path: str) -> Optional[int]:
    parts = path.split("/")
    if parts[0] == "events" and len(parts) == 2 and parts[1].isdigit():
        return int(parts[1])
    if parts[0] == "event" and len(parts) >= 2 and parts[1][:4].isdigit():
        return int(parts[1][:4])
    return None


def _scored(match: Dict[str, Any]) -> bool:
    a = match.get("alliances") or {}
    return any(((a.get(c) or {}).get("score") or -1) >= 0 for c in ("red", "blue"))


def _score(match: Dict[str, Any]) -> Tuple[Any, Any]:
    a = match.get("alliances") or {}
    return ((a.get("red") or {}).get("score"), (a.get("blue") or {}).get("score"))


def new_scores(before: Any, after: Any, asked_before_ms: Optional[int]) -> Dict[str, int]:
    """Matches scored, or scored differently, in ``after`` and not in ``before``, each with
    the moment it appeared at TBA: its ``post_result_time``, else (a lower bound) the last
    ask that did not show it."""
    old = {m.get("key"): _score(m) for m in before} if isinstance(before, list) else {}
    out: Dict[str, int] = {}
    for m in after if isinstance(after, list) else []:
        if not isinstance(m, dict) or not _scored(m) or old.get(m.get("key")) == _score(m):
            continue
        posted = m.get("post_result_time")
        if isinstance(posted, (int, float)) and posted > 0:
            out[m["key"]] = int(posted * 1000)
        elif asked_before_ms is not None:
            out[m["key"]] = asked_before_ms
    return out


@dataclass
class Pending:
    """A score being written: when it appeared, its event, and when its rows were
    committed and its files purged."""

    event: str
    year: int
    appeared_ms: int
    rows_ms: Optional[int] = None
    files_ms: Optional[int] = None
    reported: Set[str] = field(default_factory=set)


@dataclass
class Installing:
    """A past-season result taken from ``past_waiting``: installed in the private bucket (a
    recomputed season) or not needing it (``rows: "whole"``), and what its install still owes:
    the season's rows (``rows``: the keys handed over and not yet written; None, to hand over
    at the next cycle), its index write and fixed-name files (``index_due``: to hand over;
    ``files``: handed over and not yet written; the season's entries leave the index in that
    write, `Files.dropping`). ``finished`` once it owes nothing; ``reported`` once the grant
    was told (``GET /past``), after which the grant lets the result go. Until then the grant
    keeps the result and hands it to every new watcher, whose install of it writes only what
    differs."""

    result: Dict[str, Any]
    fixed: Dict[str, bytes] = field(default_factory=dict)
    index_due: bool = False
    rows: Optional[Set[Any]] = None
    files: Set[str] = field(default_factory=set)
    finished: bool = False
    reported: bool = False

    @property
    def key(self) -> Tuple[int, int]:
        return (self.result["year"], self.result["serial"])


class Watcher:
    def __init__(
        self,
        s: Settings,
        *,
        answers: Answers,
        grant: Any,
        rows: Any,
        files: Any,
        store: Any,
        past: Callable[[], Any],
        compute: Callable[..., Tuple[List[Team], objs_type]],
        load_teams: Callable[[Answers], List[Team]],
        team_pages: Callable[[], List[str]],
        published_teams: Optional[Callable[..., List[Team]]] = None,
        lines: Optional[CycleLines] = None,
        monotonic: Callable[[], float] = time.monotonic,
        hold_frozen: Optional[Callable[[], None]] = None,
    ) -> None:
        from src.row_store import send
        from src.watcher import season

        self._published_teams = published_teams or season.published_teams
        # Called at the end of the rebuild: what the watcher then holds for its life is kept
        # out of the collector's passes (``send.hold_frozen``).
        self._hold_frozen = hold_frozen or send.hold_frozen
        self.season_teams: Dict[int, List[Team]] = {}
        self.seeds: Dict[int, Any] = {}
        self.s = s
        self.answers = answers
        self.grant = grant
        self.rows = rows
        self.files = files
        self.store = store
        self._past_loader = past
        self._compute = compute
        self._load_teams = load_teams
        self._team_pages = team_pages
        self.lines = lines or CycleLines(s.cycle_lines_per_day)
        self._monotonic = monotonic
        self.run: Optional[failures.Run] = None
        self.past: Any = None
        self._by_team: Optional[Tuple[Tuple[int, ...], Dict[int, List[Any]]]] = None
        self.teams: List[Team] = []
        self.objs: Dict[int, objs_type] = {}
        # What the files were last rendered from, per season: its objects and their input
        # digests (None: render every file).
        self.rendered_from: Dict[int, Optional[Tuple[objs_type, Any]]] = {}
        self.rendered_teams: Optional[List[Team]] = None
        self.ready = False
        self.stopping = False
        self.stopped = False
        self.resync_next = False
        self.cycle_n = 0
        # The rebuild's seconds (on every cycle line) and this cycle's steps' seconds.
        self.rebuild_s = 0.0
        self._steps: Dict[str, float] = {k: 0.0 for k in STEPS}
        # The writers' totals at the last cycle line (`_written_totals`): the next line gives
        # what was written since.
        self._line_totals = self._written_totals()
        self._had_right = False
        self._grant_blind = False
        # Renews the right from its own thread (started by the loop, `__main__`).
        self.keeper = Keeper(grant, s.renew_s)
        # Each writer asks before every batch whether this watcher may write (H: the right).
        rows.may_write = self.may_write
        files.may_write = self.may_write
        self.followed: Dict[str, str] = {}
        self.followed_since_ms: Optional[int] = None
        self._blind_reported: Set[str] = set()
        self.pending: Dict[str, Pending] = {}
        self._seen: Dict[int, List[Dict[str, Any]]] = {}
        self._written: Dict[int, List[Dict[str, Any]]] = {}
        self._parts = 0  # the record's parts this process has flushed (`_flush_jsonl`)
        self._frozen_etags: Dict[str, Optional[str]] = {}
        # This cycle's waits for the writers before a read again (`_quiet_records`): seconds,
        # and the lateness of the scores whose writes finished in them.
        self._read_again_s = 0.0
        self._read_again_behind = 0.0
        self.last_read_again_s = 0.0
        # The last freeze the grant asked (``POST /freeze``) and its state, which ``GET
        # /freeze`` answers: ``{"night", "state"}`` with ``state`` asked, frozen (with
        # ``written`` and ``freeze_s``) or refused (with ``detail``); none asked yet.
        self._freeze_ask: Dict[str, Any] = {"night": None, "state": "none"}
        # The last freeze's parts: seconds draining, digesting, encoding and writing, its bytes.
        self.last_freeze: Dict[str, Any] = {}
        self._lost_own = False
        self._lock = threading.Lock()
        # A newer row takes a waiting one's place (in-place coalescing); a newer file is
        # written with its newer batch, so an index follows its files.
        self.rows_writer: Writer = Writer("rows", rows.write, self._the_run, in_place=True)
        self.files_writer: Writer = Writer("files", files.write, self._the_run)
        # A season-wide publish gives way to a score's own rows waiting behind it.
        rows.own_waiting = self.rows_writer.own_waiting
        # The upload process is told until when it may start a put at every change of the
        # right, before every batch, and at once when a write meets another writer's.
        files.write_until = self.write_until
        files.on_lost = self.right_changed
        rows.on_lost = self.right_changed
        grant.listeners.append(self.right_changed)
        self.last_cycle: Dict[str, Any] = {}
        # Past-season results the grant handed over (``POST /past``), installed in order at
        # the next cycles holding the right; one leaves the list only once installed.
        self.past_waiting: List[Dict[str, Any]] = []
        # Results taken from ``past_waiting`` and installed in the private bucket whose writes
        # (the season's rows, the index write that names the epoch, the settled fixed-name
        # files) are not yet all done, or done and not yet reported to the grant (`Installing`).
        self.installs: List[Installing] = []
        # The cycle in which the grant first saw this watcher ready (``GET /ready`` answered
        # 200): a watcher started for a change or a result stops by itself only after a cycle
        # that began after it, so whatever the grant hands it at once (in the same alarm) is
        # taken first.
        self.ready_cycle: Optional[int] = None

    # --- the seasons --------------------------------------------------------------

    def _the_run(self) -> failures.Run:
        if self.run is None:
            raise RuntimeError("the watcher's cycle runs inside its run")
        return self.run

    def years(self) -> List[int]:
        """The seasons computed whole (`past.live_years`): the trailing season stays one after
        its window's end until the past copy holds it, so a watcher started between a window
        close's date and the install of its result never drops the retiring season's rows or
        files."""
        if self.past is None:
            raise RuntimeError("the seasons are known once the past copy is read (the rebuild)")
        return live_years(constants.CURR_YEAR, self.past)

    def _events(self, year: int) -> List[Dict[str, Any]]:
        data = self.answers.data(asking.events_path(year))
        return [e for e in data if isinstance(e, dict) and "key" in e] if isinstance(data, list) else []

    def _past_by_team(self) -> Dict[int, List[Any]]:
        """The past seasons' team years by team, made once per set of live seasons (the
        copy is read once, at the rebuild)."""
        years = tuple(self.years())
        if self._by_team is None or self._by_team[0] != years:
            self._by_team = (years, self.past.by_team(list(years)))
        return self._by_team[1]

    def _compute_year(self, year: int) -> None:
        """The season whole, from the team list as TBA's held pages give it (read afresh
        for each computation, so nothing done to the teams before is carried)."""
        live = {y: {ty.team: ty for ty in o[1].values()} for y, o in self.objs.items() if y != year}
        seed = self.past.seed(year, live)
        teams, objs = self._compute(year, self.answers, self._load_teams(self.answers), seed)
        self.season_teams[year] = teams
        self.objs[year] = objs
        self.seeds[year] = seed

    def _publish_teams(self) -> None:
        """The teams the current season publishes: its computation's teams through the
        tick's ``post_process`` and prune (``season.published_teams``)."""
        curr = constants.CURR_YEAR
        self.teams = self._published_teams(self.season_teams[curr], self.objs, self.past)

    # --- the rebuild --------------------------------------------------------------

    def rebuild(self) -> None:
        """Everything read and computed afresh; nothing written."""
        started = self._monotonic()
        now_ms = clock.now_ms()
        self.past = self._past_loader()
        self._by_team = None
        self._load_records()
        self.answers.ask([Ask(p, False) for p in self._team_pages()], now_ms)
        for year in self.years():
            # Every path the season's ingest reads, so a cycle's ingest asks TBA nothing
            # (season.HeldTransport passes on only what is not held).
            self.answers.ask([Ask(asking.events_path(year), False), Ask(asking.districts_path(year), False)], now_ms)
            self.answers.ask(asking.every_path(self._events(year)), now_ms)
            self.answers.ask(asking.district_team_asks(self.answers.data(asking.districts_path(year))), now_ms)
        for year in self.years():
            self._compute_year(year)
        self._publish_teams()
        self.rendered_from = {y: None for y in self.years()}
        # What the watcher holds from here for its life (the past seasons, the answers, the
        # records) is walked by no collector pass in a cycle.
        self._hold_frozen()
        self.rebuild_s = round(self._monotonic() - started, 1)
        self.ready = True

    def _load_records(self) -> None:
        for year in self.years():
            self.rows.load(year, self._tables(year))
        self.files.load(self.years())
        self.rendered_from = {y: None for y in self.years()}

    def _quiet_records(self) -> bool:
        """Wait, at most `Settings.read_again_wait_s`, for every write handed over, recording
        what they wrote; whether both writers are quiet. Every read again of a record a writer
        writes over its ETag comes after it (the one rule for that shape: the read again, a
        past season's rows): a write landing while its record is read is lost to the read, and
        the next write is refused as another writer's (seen in production Sat 2026-12-26
        17:50:47 PT, a resync's read again during the first cycle's writes;
        tests/test_watcher_resync_drains.py). The wait is counted on the cycle's line
        (`read_again_s`) and its lateness in `behind_s`."""
        began = self._monotonic()
        # One bound for the whole cycle, whichever read again asks (the right, the resync).
        bound = max(0.0, self.s.read_again_wait_s - self._read_again_s)
        rows_done, rows_quiet = self.rows_writer.drain_within(bound)
        left = max(0.0, bound - (self._monotonic() - began))
        files_done, files_quiet = self.files_writer.drain_within(left)
        self._read_again_behind = max(self._read_again_behind, self._take(rows_done, files_done))
        self._read_again_s += self._monotonic() - began
        quiet = rows_quiet and files_quiet
        if quiet and self.may_write():
            self._flush_jsonl()
        return quiet

    def _read_again(self) -> bool:
        """The records read again (a right newly given, a resynchronisation), which forgets
        the writes the files and rows held unwritten: each install not finished hands its rows
        and its index write over again. Only once the writers are quiet (`_quiet_records`);
        whether it was done (not done, the caller asks again at the next cycle)."""
        if not self._quiet_records():
            return False
        # Another holder may have frozen since this process last did (a right run out and
        # given again): the frozen files' ETags are read again with the rest (the review of
        # pull request 214, L1).
        self._frozen_etags.clear()
        self._load_records()
        with self._lock:
            for i in self.installs:
                if not i.finished:
                    i.rows = None
                    i.index_due = bool(i.files)
        return True

    def _tables(self, year: int) -> List[str]:
        from src.watcher.rows import names

        return names(year, [] if year == constants.CURR_YEAR else None)

    # --- the calls ------------------------------------------------------------------

    def stop(self) -> None:
        self.stopping = True

    def lost(self) -> bool:
        """Whether a conditional write found another writer's version: the right is gone."""
        return bool(self.files.lost or self.rows.lost or self._lost_own)

    def may_write(self) -> bool:
        """Whether a write may start now: the right held with time to spare
        (`Grant.writable`, on the wall clock) and no other writer's version met."""
        return self.grant.writable() and not self.lost()

    def write_until(self) -> float:
        """Until when a write may start (wall ms), as `may_write` judges it: 0 once another
        writer's version was met or with no right."""
        return 0.0 if self.lost() else self.grant.writable_until_ms()

    def right_changed(self) -> None:
        """Tell the upload process until when it may start a put."""
        self.files.allow_until(self.write_until())

    def start(self) -> None:
        """The threads and the process the watcher runs beside its cycles: the right's
        renewal and the upload process."""
        self.files.start()
        self.keeper.start()

    def resync(self) -> None:
        self.resync_next = True

    def past_result(self, result: Dict[str, Any]) -> Optional[str]:
        """A past-season run's result (``server.is_past_result``), to install at the next
        cycle holding the right; None when taken, else why it cannot be installed (an object
        the install reads is absent), and it is not taken: the grant keeps it and records
        ``past-refused``. A result already held (the grant hands a result again to every new
        watcher until one reports it finished) is taken once."""
        problem = self._uninstallable(result)
        if problem is not None:
            return problem
        key = (result["year"], result["serial"])
        with self._lock:
            held = [(r["year"], r["serial"]) for r in self.past_waiting] + [i.key for i in self.installs]
            if key not in held:
                self.past_waiting.append(dict(result))
                # A freeze made before this install is no freeze of what the pass would
                # compare: the ask goes back to none, and the grant asks again once the install
                # is done (the review of pull request 207, M1).
                self._freeze_ask = {"night": None, "state": "none"}
        return None

    def _uninstallable(self, result: Dict[str, Any]) -> Optional[str]:
        """Why ``result`` cannot be installed, or None: every object its install reads is
        present (for a ``rows: "whole"`` result, the season's installed tables)."""
        from src.row_store import rows as rs
        from src.watcher import past_run

        year = result["year"]
        if result["rows"] == "whole":
            prefix = f"watcher/parquet/{year}/"
            want = [f"{prefix}{table}.parquet" for table in ["year", *rs.OBJS_INDEX]]
        else:
            prefix = past_run.prefix(year, result["serial"])
            got = self.store.read(prefix + "part.json")
            if got is None:
                return f"{prefix}part.json is absent"
            part = json.loads(got.body)
            if (part["year"], part["serial"], part["epoch"], part["close"]) != (
                year, result["serial"], result["epoch"], result["close"]
            ):
                return f"{prefix}part.json does not match the result handed over"
            tables = set(part["tables"])
            if not {"team_years.parquet", "events.parquet"} <= tables:
                return f"{prefix}part.json names no team years or events table"
            want = [prefix + "tables/" + name for name in sorted(tables)]
            want += [prefix + "answers.json", prefix + "records"] + [prefix + "fixed/" + p for p in part["fixed"]]
        held = self.store.keys(prefix)
        missing = [k for k in want if k not in held]
        return None if not missing else f"absent: {', '.join(missing[:3])}"

    def installing(self) -> bool:
        """Whether a past-season result was taken and its install's writes are not all done."""
        with self._lock:
            return bool(self.past_waiting) or any(not i.finished for i in self.installs)

    def past_report(self) -> Dict[str, List[Dict[str, int]]]:
        """The answer to the grant's ``GET /past``: the results whose install is finished
        (rows sent, index written, files settled), at every call while this process lives (an
        answer the grant did not get is given again), after which the grant lets each go; and
        those still installing."""
        with self._lock:
            finished = [i for i in self.installs if i.finished]
            for i in finished:
                i.reported = True
            installing = [(r["year"], r["serial"]) for r in self.past_waiting] + [i.key for i in self.installs if not i.finished]
        return {
            "finished": [{"year": i.key[0], "serial": i.key[1]} for i in finished],
            "installing": [{"year": y, "serial": s} for y, s in installing],
        }

    def ready_seen(self) -> None:
        """The grant saw this watcher ready (``GET /ready`` answered 200)."""
        with self._lock:
            if self.ready_cycle is None:
                self.ready_cycle = self.cycle_n

    def changed_paths(self, paths: Dict[str, str]) -> None:
        with self._lock:
            self.followed.update(paths)
            if self.followed_since_ms is None:
                self.followed_since_ms = clock.now_ms()

    def freeze(self) -> Optional[List[str]]:
        """The answers held and the digests of every row and file computed for them, per
        season, to ``watcher/{year}/frozen.json.zst``; the keys written. None when this
        watcher does not hold the write right (the grant asks the one that does) or the
        write met another writer's version (``watcher-lease-lost``). Every write handed over
        is finished first, so the digests frozen are those of what is published (the cycle's
        thread: no cycle runs meanwhile). Its parts' seconds and bytes are kept in
        ``last_freeze`` and printed on one line, ``WATCHER freeze …``."""
        if not self.may_write():
            return None
        began = self._monotonic()
        parts = {"drain_s": 0.0, "digest_s": 0.0, "encode_s": 0.0, "write_s": 0.0, "bytes": 0}
        if self.rows_writer.pending_keys() or self.files_writer.pending_keys():
            self.drain()
            parts["drain_s"] = self._monotonic() - began
            if not self.may_write():
                return None
        out = []
        mark = self._monotonic()
        file_digests = self.files.digests()
        parts["digest_s"] += self._monotonic() - mark
        for year in self.years():
            mark = self._monotonic()
            body = {
                "cycle": self.cycle_n,
                "year": year,
                "at_ms": clock.now_ms(),
                "answers": {
                    p: h.raw.decode("utf-8")
                    for p, h in sorted(self.answers.held.items())
                    if year_of(p) in (year, None)
                },
                "rows": self.rows.hashes(year),
                "files": {p: d for p, d in sorted(file_digests.items()) if year_from_path(p) in (year, None)},
            }
            raw = zstandard.ZstdCompressor(level=3).compress(json.dumps(body, sort_keys=True).encode("utf-8"))
            parts["encode_s"] += self._monotonic() - mark
            parts["bytes"] += len(raw)
            mark = self._monotonic()
            key = frozen_key(year)
            if key not in self._frozen_etags:
                got = self.store.read(key)
                self._frozen_etags[key] = None if got is None else got.etag
            etag = self._write_own(key, raw, self._frozen_etags[key], "watcher/frozen")
            parts["write_s"] += self._monotonic() - mark
            if etag is None:
                return None
            self._frozen_etags[key] = etag
            out.append(key)
        self.last_freeze = {**{k: round(v, 3) for k, v in parts.items()}, "freeze_s": round(self._monotonic() - began, 3)}
        print(f"WATCHER freeze: {self.last_freeze['freeze_s']} s (drain {self.last_freeze['drain_s']}, digests"
              f" {self.last_freeze['digest_s']}, encode {self.last_freeze['encode_s']}, write"
              f" {self.last_freeze['write_s']}), {parts['bytes']} bytes, {len(out)} seasons")
        return out

    def ask_freeze(self, night: str) -> Tuple[Dict[str, Any], bool]:
        """The grant asks a freeze for ``night`` (``POST /freeze``): the ask's state, and
        whether it is a new ask, which the caller hands to the cycle's thread. An ask for the
        night already asked is the same ask, whatever its state, but one refused, which is
        asked anew."""
        with self._lock:
            same = self._freeze_ask["night"] == night and self._freeze_ask["state"] != "refused"
            if not same:
                self._freeze_ask = {"night": night, "state": "asked"}
            return dict(self._freeze_ask), not same

    def freeze_state(self) -> Dict[str, Any]:
        """The last freeze asked and its state (``GET /freeze``)."""
        with self._lock:
            return dict(self._freeze_ask)

    def freeze_for(self, night: str) -> None:
        """The freeze asked for ``night``, on the cycle's thread between two cycles; its outcome
        is the ask's state. An ask replaced meanwhile by another night's is left to that one."""
        with self._lock:
            if self._freeze_ask != {"night": night, "state": "asked"}:
                return
        if self.installing():
            outcome: Dict[str, Any] = {"state": "refused", "detail": "a past-season result waits to be installed"}
        else:
            written = self.freeze()
            if written is None:
                # Not the holder of the write right, or it was found lost: the grant asks the
                # watcher that holds it.
                outcome = {"state": "refused", "detail": "this watcher does not hold the write right"}
            else:
                outcome = {"state": "frozen", "written": written, "freeze_s": float(self.last_freeze["freeze_s"])}
        with self._lock:
            if self._freeze_ask["night"] == night:
                self._freeze_ask = {"night": night, **outcome}

    def finish(self) -> None:
        """The stop's last work before the right is given up (the loop, `__main__`, after its
        drain): holding the right with no install half done, the answers held and the digests
        of what is published frozen (`freeze` finishes any write still handed over first), so
        the nightly pass of a
        night with no watcher running compares the state this watcher last wrote (the match-day
        watcher's details: "the frozen set is the one it wrote when it last stopped"). A
        watcher that lost the right, or stops with an install half done (the grant hands that
        result to the next watcher, which freezes at its own stop), freezes nothing."""
        if self.may_write() and not self.installing():
            self.freeze()

    # --- a cycle ---------------------------------------------------------------------

    def cycle(self) -> Dict[str, Any]:
        """One cycle; its line's figures."""
        if not self.ready:
            raise RuntimeError("a cycle before the rebuild ended")
        started = self._monotonic()
        self.cycle_n += 1
        now_ms = clock.now_ms()
        # A `/stop` that arrives during this cycle takes effect after it: the cycle in
        # progress hands over what it computed (a deploy's old watcher writes up to its last
        # cycle, so the hand-over leaves no cycle without a writer).
        stopping = self.stopping
        self._read_again_s = 0.0
        self._read_again_behind = 0.0
        behind_s = self._collect(now_ms)
        holds = self._keep_right()
        if holds and not stopping:
            self._sync_live(now_ms)
        self._steps = {k: 0.0 for k in STEPS}
        step_from = self._monotonic()
        changed, scores = self._ask(now_ms)
        self._steps["ask_s"] = self._monotonic() - step_from
        touched = {y for y in (year_of(p) for p in changed) if y is not None}
        if any(not p.startswith(("event/", "events/")) for p in changed):
            touched |= set(self.years())
        if self.resync_next and holds:
            # Not done while the writers stay busy past the bound: the resync waits for the
            # next cycle.
            if self._read_again():
                self.resync_next = False
                touched |= set(self.years())
                # The index written though nothing differs: the conditional write proves the
                # right at once, over the version just read (the writer switch settles only on
                # it, `writer_switch.py` `_settle_evidence`; over equal data, as in the
                # offseason, no other write comes).
                # The header first: this can come before the process's first hand-over.
                self.files.header = self._header(now_ms)
                self.files_writer.submit(Batch(SEASON, self.cycle_n, self.files.index_batch({})))
        if holds and not stopping and self._install_past():
            # A past season's team years seed the live seasons and are embedded in every
            # team file: each live season is computed again and the current one rendered
            # whole, as the tick's chained full cycle after a reprocess does.
            touched |= set(self.years())
        step_from = self._monotonic()
        for year in sorted(touched & set(self.years())):
            self._compute_year(year)
        if touched & set(self.years()):
            self._publish_teams()
        self._steps["compute_s"] = self._monotonic() - step_from
        if not holds and not stopping:
            # The right may have come free during this cycle (a deploy's old watcher ended):
            # taken now, the records read again, the live copies brought in line, and this
            # cycle's work handed over, not the next cycle's.
            holds = self._keep_right()
            if holds:
                self._sync_live(now_ms)
        if holds and not stopping:
            self._hand_over(changed, scores, now_ms)
        self._judge(now_ms)
        if holds:
            self._flush_jsonl()
        # The writers write beside the cycles, between them too: what they wrote since the
        # line before, so every write is on exactly one line.
        written = self._written_totals()
        since = {k: written[k] - self._line_totals[k] for k in written}
        self._line_totals = written
        figures = {
            "cycle_s": round(self._monotonic() - started, 3),
            "changes": len(changed),
            "scores_seen": len(scores),
            "rows_upserted": since["rows_upserted"],
            "rows_written": since["rows_written"],
            "files_written": since["files_written"],
            "class_a": since["class_a"],
            "behind_s": max(behind_s, self._read_again_behind),
            "read_again_s": round(self._read_again_s, 3),
            "slowest_put_s": self.files.take_slowest_put(),
            "upload_queue": len(self.files_writer.pending_keys()),
            **{k: round(v, 3) for k, v in self._steps.items()},
            "rows_send_s": round(since["rows_send_s"], 3),
            "rebuild_s": self.rebuild_s,
            **self._memory(),
        }
        self.lines.send(self.cycle_n, figures, clock.wall_now())
        self._the_run().checkpoint()
        self.last_cycle = figures
        self.last_read_again_s = figures["read_again_s"]
        return figures

    def _written_totals(self) -> Dict[str, float]:
        """The writers' totals of this process, which the cycle line gives as differences."""
        return {"rows_upserted": self.rows.upserted, "rows_written": self.rows.rows_written,
                "files_written": self.files.files_written, "class_a": self.files.class_a,
                "rows_send_s": self.rows.send_s}

    def _memory(self) -> Dict[str, float]:
        """The cycle line's memory figures: the watcher's, and the upload process's while it
        runs in a process of its own (`lines.UPLOAD_FIELDS`)."""
        mine = process_memory_mb("self")
        out = {"watcher_rss_mb": mine["rss"], "watcher_peak_mb": mine["peak"]}
        pid = self.files.upload_pid()
        if pid is not None:
            theirs = process_memory_mb(str(pid))
            out.update(upload_rss_mb=theirs["rss"], upload_peak_mb=theirs["peak"])
        return out

    def _keep_right(self) -> bool:
        """Ask for the right when none is held (its renewal is the keeper's, on its own
        thread); whether this cycle may hand work over. A right lost or run out empties the
        writers' queues: nothing handed over under it is written."""
        self.keeper.check()
        given = False
        if not self.stopping and not self.lost() and not self.grant.held():
            given = self.grant.take()
        holds = self.may_write()
        self.right_changed()
        if not holds:
            self.rows_writer.drop_pending()
            self.files_writer.drop_pending()
        elif given or not self._had_right:
            # A right newly given (the start, a handover, or a right that ran out and was
            # given again): what was published is read again before the first write,
            # which writes every difference; an install's writes dropped with the right are
            # handed over again. Writers still busy past the bound: nothing is handed over on
            # records not read again; the next cycle reads them (`_had_right` stays false).
            if not self._read_again():
                holds = False
        self._had_right = holds
        return holds

    def _sync_live(self, now_ms: int) -> None:
        """The live copies brought in line with the clock before TBA is asked (the details,
        "Live copies every cycle"), and the copies made or deleted purged through the grant,
        beside the cycle's other purges. A purge the grant does not accept leaves the edge's
        copy to its 60 s lifetime, recorded by the grant (``purge-failed``)."""
        urls = self.files.sync_live(now_ms)
        if urls and self.grant.purges:
            self.grant.purge(urls)

    def _ask(self, now_ms: int) -> Tuple[List[str], Dict[str, int]]:
        before = {p: h.data for p, h in self.answers.held.items() if p.endswith("/matches")}
        asked_before = dict(self.answers.asked_ms)
        asks: List[Ask] = []
        for year in self.years():
            asks += asking.first_asks(year, self._events(year), now_ms, self.answers.asked_ms, self.s)
        with self._lock:
            followed = dict(self.followed)
        listed = {a.path for a in asks}
        asks += [Ask(p, False) for p in sorted(followed) if p not in listed]
        changed = self.answers.ask(asks, now_ms)
        changed_events = [asking.event_of(p) for p in changed if p.endswith("/matches")]
        choosing = [
            asking.event_of(p)
            for p, h in self.answers.held.items()
            if p.endswith("/matches") and asking.choosing_alliances(h.data)
        ]
        follow = asking.follow_asks([k for k in changed_events if k], [k for k in choosing if k])
        for year in self.years():
            follow += asking.standing_asks(self._events(year), now_ms, lambda k: self.answers.data(asking.matches_path(k)))
        unique: Dict[str, Ask] = {}
        for a in follow:
            unique.setdefault(a.path, a)
        changed += self.answers.ask(list(unique.values()), now_ms)
        self._follow(now_ms)
        scores: Dict[str, int] = {}
        for p in changed:
            if p.endswith("/matches"):
                key = asking.event_of(p)
                found = new_scores(before.get(p), self.answers.data(p), asked_before.get(p))
                for match, appeared in found.items():
                    scores[match] = appeared
                    self.pending[match] = Pending(event=key or "", year=year_of(p) or constants.CURR_YEAR, appeared_ms=appeared)
        for p in changed:
            y = year_of(p) or constants.CURR_YEAR
            self._seen.setdefault(y, []).append({"path": p, "seen_ms": now_ms})
        return changed, scores

    def _follow(self, now_ms: int) -> None:
        """The paths the starter named: done once the answer held carries its digest; a
        path still differing ``blind_s`` after the start is ``watcher-blind``."""
        with self._lock:
            for path, sha in list(self.followed.items()):
                held = self.answers.held.get(path)
                if held is not None and held.sha == sha:
                    del self.followed[path]
            since = self.followed_since_ms
            left = sorted(self.followed)
            if not left:
                self.followed_since_ms = None
        if since is not None and left and now_ms - since >= self.s.blind_s * 1000:
            for path in left:
                event = asking.event_of(path) or str(year_of(path) or constants.CURR_YEAR)
                if event not in self._blind_reported:
                    self._blind_reported.add(event)
                    failures.current().fail("watcher-blind", event)

    # --- handing the writers their work -------------------------------------------

    def _header(self, now_ms: int) -> Dict[str, Any]:
        """The index header the tick's publish writes on this state (`Files.stamp`)."""
        from src.google.trailing_publish import unsettled_windows

        trailing_year = constants.CURR_YEAR - 1
        live = trailing_year in self.years() and trailing_year in self.objs
        header = dict(self.past.index_header)
        header["trailing_year"] = trailing_year if live else None
        header["trailing_windows"] = unsettled_windows(list(self.objs[trailing_year][2].values()), now_ms) if live else {}
        return header

    def _hand_over(self, changed: List[str], scores: Dict[str, int], now_ms: int) -> None:
        self.files.header = self._header(now_ms)
        own_events = {k for k in (asking.event_of(p) for p in changed) if k}
        appeared = {key: p for key, p in self.pending.items() if key in scores}
        row_appeared = {(p.year, "matches", k): p.appeared_ms for k, p in appeared.items()}
        file_appeared = {f"event/{p.event}": p.appeared_ms for p in appeared.values()}
        n = self.cycle_n
        plans: Dict[int, Any] = {}
        own: Dict[int, Tuple[Set[Any], Set[str]]] = {}
        grouped: Dict[int, Dict[str, Set[Any]]] = {}
        built: Dict[str, Dict[Any, Any]] = {}
        rendered: Dict[int, Dict[str, Any]] = {}
        digests: Dict[int, Any] = {}
        trailing_changed: Optional[bool] = None
        # The order is `handover.order`'s: every row handed over before the render starts.
        for step in handover.order(self.years()):
            year = step.year
            step_from = self._monotonic()
            if step.kind == handover.PLAN:
                objs = self.objs[year]
                plans[year] = self.rows.plan(year, objs, self.teams if year == constants.CURR_YEAR else None)
                # Every object's input digest, taken once: the render reads which moved.
                digests[year] = plans[year].digests()
                own[year] = own_keys(year, objs, own_events)
                grouped[year] = handover.groups(plans[year].keys, objs, own[year][0])
            elif step.kind == handover.BUILD:
                (group,) = step.groups
                built.setdefault(group, {}).update(self.rows.build(plans[year], grouped[year][group]))
            elif step.kind == handover.HAND_ROWS:
                items: Dict[Any, Any] = {}
                for group in step.groups:
                    items.update(built.pop(group, {}))
                appeared_ms = {k: t for k, t in row_appeared.items() if k in items}
                self.rows_writer.submit(Batch(handover.batch_step(step.groups), n, items, appeared_ms))
            elif step.kind == handover.RENDER:
                if trailing_changed is None:
                    # The current season's team files embed the trailing season's team years:
                    # when the trailing season changed, the current season renders whole, as
                    # the tick's chained full current-year cycle does (only files whose content
                    # changed are handed over).
                    trailing_changed = any(
                        not files_mod.same_season(self.objs[y], digests[y], self.rendered_from.get(y))
                        for y in self.years()
                        if y != constants.CURR_YEAR
                    )
                last = self.rendered_from.get(year)
                if trailing_changed and year == constants.CURR_YEAR:
                    last = None
                inputs = files_mod.Inputs(
                    teams=self.teams if year == constants.CURR_YEAR else self.season_teams[year],
                    prev_teams=self.rendered_teams,
                    past=self.past,
                    past_by_team=self._past_by_team(),
                    live={y: self.objs[y] for y in self.years() if y in self.objs},
                    seeds=self.seeds,
                    digests=digests[year],
                    prev_digests=None if last is None else last[1],
                )
                rendered[year] = self.files.render(year, None if last is None else last[0], inputs)
                self.rendered_from[year] = (self.objs[year], digests[year])
            elif step.kind == handover.HAND_FILES:
                (which,) = step.groups
                own_files = own[year][1]
                files = {k: v for k, v in rendered[year].items() if (k in own_files) == (which == OWN)}
                self.files_writer.submit(Batch(which, n, files, {k: t for k, t in file_appeared.items() if k in files}))
            self._steps[STEP_OF[step.kind]] += self._monotonic() - step_from
        self.rendered_teams = list(self.teams)
        self._hand_over_past(n)

    def _hand_over_past(self, n: int) -> None:
        """What the installs hand the writers, behind the cycle's own batches: an index write
        (the new epoch named, the season's entries gone, even when no file changed) with the
        fixed-name files window close writes after it, then each installed season's rows. Each
        install keeps what it handed over until the writers report it written (`_take`)."""
        with self._lock:
            due = [i for i in self.installs if i.index_due]
            for i in due:
                i.index_due = False
        if due:
            fixed: Dict[str, bytes] = {}
            for i in due:
                fixed.update(i.fixed)
            items = self.files.index_batch(fixed)
            with self._lock:
                for i in due:
                    i.files = {files_mod.INDEX_ONLY, *i.fixed}
            self.files_writer.submit(Batch(SEASON, n, items))
        else:
            # An index batch whose write failed, again at every cycle until written.
            left = self.files.unwritten_index()
            if left:
                self.files_writer.submit(Batch(SEASON, n, left))
        with self._lock:
            sends = [i for i in self.installs if i.rows is None]
        # `Rows.past_season` reads the season's last-sent records again: only with the writers
        # quiet (`_quiet_records`; the review of pull request 214, M1). Not quiet in the bound,
        # the rows are handed over at the next cycle (each install's `rows` stays None).
        if sends and not self._quiet_records():
            sends = []
        for i in sends:
            year, whole = i.key[0], i.result["rows"] == "whole"
            items = self.rows.past_season(year, self.store, whole)
            with self._lock:
                i.rows = set(items)
            if items:
                self.rows_writer.submit(Batch(SEASON, n, items))
        self._settle_installs()

    def _settle_installs(self) -> None:
        """An install is finished once its rows are written, its index write (the season's
        entries dropped, its epoch named) made and its fixed-name files written."""
        with self._lock:
            for i in self.installs:
                if i.finished or i.rows is None or i.rows or i.files or i.index_due:
                    continue
                if i.result["rows"] != "whole" and i.key[0] in self.files.dropping():
                    continue
                i.finished = True
                print(f"WATCHER PAST {i.key[0]} {i.key[1]} finished")

    # --- installing a past-season result -------------------------------------------

    def _install_past(self) -> bool:
        """Install each result waiting, in order (the details, "Past-season runs"); whether a
        recomputed season was installed. An install that meets another writer's version
        stops (``watcher-lease-lost``); one that fails otherwise raises, and the result stays
        waiting."""
        recomputed = False
        while not self.lost():
            with self._lock:
                if not self.past_waiting:
                    break
                result = self.past_waiting[0]
            if result["rows"] == "whole":
                installing = Installing(result)
                print(f"WATCHER PAST {result['year']} {result['serial']} rows=whole")
            else:
                fixed = self._install(result)
                if fixed is None:
                    break
                installing = Installing(result, fixed=fixed, index_due=True)
                recomputed = True
            with self._lock:
                self.past_waiting.pop(0)
                self.installs.append(installing)
        return recomputed

    def _install(self, result: Dict[str, Any]) -> Optional[Dict[str, bytes]]:
        """One recomputed season's result: its tables, stored answers and record summary to
        their keys, its season merged into the past copy and its epoch into the index header,
        the copy read again; its entries leave the index at the next write, which is made even
        when no file changed; its rows are sent from its tables. The fixed-name files to write
        after that index write; None when a write met another writer's version."""
        from src.watcher import past as past_mod, past_run, seed_copy, sweep

        year, serial, epoch = result["year"], result["serial"], result["epoch"]
        own = past_run.prefix(year, serial)
        part = json.loads(self._required(own + "part.json"))
        if (part["year"], part["serial"], part["epoch"], part["close"]) != (year, serial, epoch, result["close"]):
            raise ValueError(f"{own}part.json does not match the result handed over: {result}")
        copies = {f"watcher/parquet/{year}/{name}": own + "tables/" + name for name in part["tables"]}
        copies[sweep.answers_key(year)] = own + "answers.json"
        copies[seed_copy.records_key(year)] = own + "records"
        bodies = {key: self._required(source) for key, source in copies.items()}
        bodies[seed_copy.PAST_KEY] = past_mod.merge_season(
            self._required(seed_copy.PAST_KEY), year, bodies[f"watcher/parquet/{year}/team_years.parquet"]
        )
        bodies[seed_copy.PAST_EVENTS_KEY] = past_mod.merge_season(
            self._required(seed_copy.PAST_EVENTS_KEY), year, bodies[f"watcher/parquet/{year}/events.parquet"]
        )
        teams = set(json.loads(self._required(seed_copy.TEAM_EVENT_TEAMS_KEY))) | set(part["team_event_teams"])
        bodies[seed_copy.TEAM_EVENT_TEAMS_KEY] = json.dumps(sorted(teams)).encode("utf-8")
        header = json.loads(self._required(seed_copy.INDEX_HEADER_KEY))
        if epoch > past_run.epoch_of(header, year):
            header["hist_epochs"] = {**header.get("hist_epochs", {}), str(year): epoch}
        bodies[seed_copy.INDEX_HEADER_KEY] = json.dumps(header, sort_keys=True).encode("utf-8")
        # The index header last: it names the epoch only once everything it stands for is in.
        for key in sorted(bodies, key=lambda k: k == seed_copy.INDEX_HEADER_KEY):
            got = self.store.read(key)
            if got is not None and got.body == bodies[key]:
                continue
            if self._write_own(key, bodies[key], None if got is None else got.etag, "watcher/past") is None:
                return None
        self.past = self._past_loader()
        self._by_team = None
        # A season retired at its window's end was kept as computed until now (its team years
        # and team events stay in the teams and their files until the copy holds them); from
        # here the copy is its one source.
        for held in (self.objs, self.season_teams, self.seeds, self.rendered_from):
            held.pop(year, None)
        self.files.drop_season(year)
        fixed = {path: self._required(own + "fixed/" + path) for path in part["fixed"]}
        self.rendered_from[constants.CURR_YEAR] = None
        print(f"WATCHER PAST {year} {serial} installed epoch={epoch} close={str(result['close']).lower()}")
        return fixed

    def _required(self, key: str) -> bytes:
        got = self.store.read(key)
        if got is None:
            raise FileNotFoundError(f"{key} is absent")
        return got.body

    # --- what the writers finished ---------------------------------------------------

    def _collect(self, now_ms: int) -> float:
        """Record what the writers finished; the largest lateness among the scores they
        finished, in seconds."""
        return self._take(self.rows_writer.collect(), self.files_writer.collect())

    def drain(self) -> float:
        """Wait for every write handed over, and record it (the stop, the freeze): in the
        record of written changes too, whose lines a cycle writes before its writes finish,
        so the last writes before a stop would otherwise never reach it."""
        worst = self._take(self.rows_writer.drain(), self.files_writer.drain())
        if self.may_write():
            self._flush_jsonl()
        return worst

    def _take(self, rows_done: List[Outcome], files_done: List[Outcome]) -> float:
        worst = 0.0
        for o in rows_done:
            for key in sorted(o.written):
                year, table, k = key
                if o.batch.step == OWN:
                    # written.jsonl holds the changes' own rows and files: what the
                    # rehearsal times a change's appearance to, bounded by the scores.
                    self._written.setdefault(year, []).append({"row": f"{table}/{k}", "committed_ms": o.done_ms})
                if table == "matches" and k in self.pending and self.pending[k].rows_ms is None:
                    p = self.pending[k]
                    p.rows_ms = o.done_ms
                    worst = max(worst, (o.done_ms - p.appeared_ms) / 1000)
                    self._behind(k, p, "rows", o.done_ms - p.appeared_ms > self.s.rows_behind_s * 1000)
        for o in files_done:
            done = o.extra.get("purged")
            if done is False:
                continue  # not purged: the edge serves the old copy; judged by the deadline
            # purged_ms: when the purge naming it was accepted, or with no starter to purge
            # (done is None), when its fixed address was written (journal).
            for path in sorted(o.written) if o.batch.step == OWN else []:
                year = year_from_path(path) or constants.CURR_YEAR
                self._written.setdefault(year, []).append({"path": path, "purged_ms": o.done_ms})
            events = {p[len("event/") :] for p in o.written if p.startswith("event/")}
            for k, p in self.pending.items():
                if p.files_ms is None and p.event in events:
                    p.files_ms = o.done_ms
                    worst = max(worst, (o.done_ms - p.appeared_ms) / 1000)
                    self._behind(k, p, "files", o.done_ms - p.appeared_ms > self.s.files_behind_s * 1000)
        for k in [k for k, p in self.pending.items() if p.rows_ms is not None and p.files_ms is not None]:
            del self.pending[k]
        self._installs_written(rows_done, files_done)
        return round(worst, 3)

    def _installs_written(self, rows_done: List[Outcome], files_done: List[Outcome]) -> None:
        """What the writers wrote of each install's rows and index batch; a row of an install
        not written hands the install's rows over again at the next cycle (built against the
        record as the row store now holds it). An index item not written is handed over again
        by the files (`Files.unwritten_index`) and stays owed until written."""
        with self._lock:
            for i in self.installs:
                if i.finished:
                    continue
                for o in rows_done:
                    if i.rows is None:
                        break
                    i.rows -= set(o.written)
                    if i.rows & set(o.failed):
                        i.rows = None
                for o in files_done:
                    i.files -= set(o.written)
        self._settle_installs()

    def _behind(self, match: str, p: Pending, what: str, late: bool) -> None:
        if late and what not in p.reported:
            p.reported.add(what)
            failures.current().fail("watcher-behind", f"match/{match}")

    def _judge(self, now_ms: int) -> None:
        """Scores past their deadlines and not yet written, and events gone blind."""
        for k, p in self.pending.items():
            if p.rows_ms is None:
                self._behind(k, p, "rows", now_ms - p.appeared_ms > self.s.rows_behind_s * 1000)
            if p.files_ms is None:
                self._behind(k, p, "files", now_ms - p.appeared_ms > self.s.files_behind_s * 1000)
        blind = self.answers.blind_events(now_ms, self.s.blind_s)
        for event in blind:
            if event not in self._blind_reported:
                self._blind_reported.add(event)
                failures.current().fail("watcher-blind", event)
        # An event answered again may go blind again later; one the starter named stays.
        self._blind_reported &= set(blind) | {asking.event_of(p) for p in self.followed}
        # The grant unanswered as long: this watcher cannot prove a right, so it writes
        # nothing and keeps asking (`grant.py`).
        unanswered = self.grant.unanswered_ms()
        if unanswered is None:
            self._grant_blind = False
        elif unanswered >= self.s.blind_s * 1000 and not self._grant_blind:
            self._grant_blind = True
            failures.current().fail("watcher-blind", "starter/lease")

    def _flush_jsonl(self) -> None:
        """This cycle's lines of ``seen`` and ``written``, each a part of its own
        (``journal``): the cost of a cycle does not grow with the day. Each flush is a part
        number of its own, so a drain's flush at the moment of a cycle's (the stop after a
        cycle) writes a new part, not the cycle's again."""
        at_ms = clock.now_ms()
        self._parts += 1
        for lines, name in ((self._seen, journal.SEEN), (self._written, journal.WRITTEN)):
            for year in sorted(lines):
                if not lines[year]:
                    continue
                body = b"".join(json.dumps(line, sort_keys=True).encode("utf-8") + b"\n" for line in lines[year])
                key = journal.part_key(year, name, at_ms, self._parts)
                if self._write_own(key, body, None, f"watcher/{name}") is None:
                    return
                lines[year] = []

    def _write_own(self, key: str, body: bytes, if_match: Optional[str], subject: str) -> Optional[str]:
        """A conditional write of one of the watcher's own objects; None when it met another
        writer's version: another watcher holds the right. That is ``watcher-lease-lost``,
        never read again and applied again, and this watcher writes nothing more (the
        details, "The write right")."""
        try:
            return self.store.write(key, body, if_match)
        except self.store.StoreConflict:
            print(f"WATCHER: {key} was written by another writer")
            failures.current().fail("watcher-lease-lost", subject)
            self._lost_own = True
            self.right_changed()
            return None

    # --- whether a watcher started for a change has done its work ------------------------

    def done(self, watch_day: bool) -> bool:
        """A watcher started on a day without play stops once the paths it was started for
        are seen and written, every past-season result it was handed is installed whole and
        reported to the grant, and a cycle found nothing new; never before a cycle that began
        after the grant saw it ready (what the grant hands it at once is taken first)."""
        with self._lock:
            unreported = bool(self.past_waiting) or any(not i.reported for i in self.installs)
            heard = self.ready_cycle is not None and self.cycle_n > self.ready_cycle
        return (
            not watch_day
            and heard
            and not unreported
            and not self.followed
            and self.last_cycle.get("changes", 1) == 0
            and not self.rows_writer.pending_keys()
            and not self.files_writer.pending_keys()
        )

    def close(self) -> None:
        self.rows_writer.close()
        self.files_writer.close()
        self.files.close()


def own_keys(year: int, objs: objs_type, own_events: Set[str]) -> Tuple[Set[Any], Set[str]]:
    """The rows and files a cycle's own changes change directly (the design's "a score's
    own changes"): the events' rows, matches and team events, their teams' team years;
    the events' files, their teams' files, the season's lists, parts and team figures parts,
    its season figures file, and the Upcoming files.

    The season figures file is an own file of every live season: a score moves its season
    object `year`, and the score's own event page draws from it beside the event file (its
    `year` and each team event's normalised EPA under ``left_out``), so it is written in the
    same batch, and so the same index write, as the event file. Left in the season-wide
    batch, it would wait behind every other event and team file a score rewrites under
    ``embedded`` (about 2,000), and the score's event page would join its new event file with
    an older season figures file for that long.

    Every event file of the season the cycle changed goes in that batch too: the season
    figures file names the digest of each (Choice 3, a page joins only matching files), so
    an index naming it must name them at those digests. Under ``left_out`` they are the
    forced set's few (the score's event and its teams' other events)."""
    teams = {te.team for te in objs[3].values() if te.event in own_events}
    rows: Set[Any] = set()
    rows |= {(year, "events", e) for e in own_events if e in objs[2]}
    rows |= {(year, "matches", m.key) for m in objs[4].values() if m.event in own_events}
    rows |= {(year, "team_events", te.pk()) for te in objs[3].values() if te.event in own_events}
    rows |= {(year, "team_years", ty.pk()) for ty in objs[1].values() if ty.team in teams}
    paths: Set[str] = {f"event/{e}" for e in set(own_events) | set(objs[2])}
    paths |= {f"team/{n}" for n in teams}
    paths.add(season_figures_path(year))
    if year == constants.CURR_YEAR:
        paths |= {f"events/{year}", "team_to_events", f"noteworthy_matches/{year}"}
        paths |= set(files_mod.season_paths(year)) | set(storage.UPCOMING_PATHS.values())
        paths |= set(files_mod.HOME_PATHS)
    else:
        paths |= {f"team/{n}/{year}" for n in teams}
    return rows, paths
