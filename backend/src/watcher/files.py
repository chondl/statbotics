"""The watcher's prepared files (the details, "Writing", "Prepared files", "The purge").

**Rendering by input digest.** A file is rendered when an input it is built from moved
since the season was last rendered, by the renderers the tick's publish calls. Which
objects moved is read from the row store's input digests, taken once a cycle by the row
plan (``Changes``); each file is decided from its own inputs before it is built, never by
building it and comparing bytes: ``teams/all`` from the teams' names and whether they are
active; the current season's team lists, season parts and team figures parts, its season
figures file, ``events/{year}``, ``team_to_events``, each ``event/{key}`` (its event, its
matches, its team events as the file carries them), each ``team/{num}`` (its team row and
current team year as the file carries them), the Noteworthy file, the record and Events
order files, ``events/all`` and the All time pair (``Memo``); the four Upcoming files and
the home files follow the clock and are rendered every cycle. Under
``SEASON_WIDE_FIELDS=left_out`` an event or team file holds no season-wide figure, and a
season-wide change alone renders none. A trailing live season's files are rendered as its
trailing publish renders them (`storage.render_site_blobs(..., live=True)`), when any of
its objects moved. Given no earlier objects, every file is rendered (the rebuild, and the
comparison with the tick's whole-season publish). A file whose builder raises keeps its
last copy and is ``render-failed``, as built (`storage.Rendered`).

**Writing.** A rendered file whose content differs from the one last handed over goes to
the files writer. A batch's versioned files are uploaded through `site_store.mirror_put`
by the upload process (`uploads.py`, ``WATCHER_UPLOAD_WORKERS`` at a time; the writer waits
for its answer), then the index is written (`site_store.publish_index`: the team parts,
``manifest.bin`` over the version this watcher last wrote or read, then the live copies),
then the manifest object is kept in the private bucket (``watcher/manifest.json``, one key
whatever the season),
conditional on the ETag last written, then the fixed-name files. A conflict at the index
or the manifest object is ``watcher-lease-lost``, never re-read and re-applied. The write
right is asked before the batch, before the index and before the fixed-name files, so a
watcher without it writes no address a page reads (versioned files are named by no index
until one names them); the upload process itself starts no put after the moment the right
allows (``write_until``, told to it before each batch and at every change of the right; a
put it did not start is kept, with no failure). Then the fixed addresses written are purged through the grant. A
file whose upload failed is ``write-failed`` naming it (the mirror's own tries as built);
the index is not written for it, and the file, as handed over, is kept and handed over
again at every next cycle until it is written, which clears its ``write-failed``.
"""

import re
import threading
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import src.constants as constants
from src import clock, failures, settings
from src.constants import HIST_EPOCH
from src.data import trailing
from src.data.locations import FIRST_PLACES_YEAR
from src.site import events_order_publish, home, records_files, records_publish
from src.data.utils import nan_safe_eq, objs_type
from src.db.models import Team, TeamYear
from src.google import site_store, storage
from src.google.publish import Manifest, content_hash, plan_uploads
from src.google.store_calls import record, subject_of
from src.google.year_path import year_from_path
from src.site.event import _read_event, _read_events, _read_team_to_events
from src.site.home import _places
from src.site.noteworthy import render_noteworthy, render_upcoming, upcoming_events
from src.site.records_teams import AllTimeFold
from src.site.season_figures import event_digests, season_figures, season_figures_path, team_year_row
from src.site.team import _read_all_teams, _read_team
from src.types.enums import EventType
from src.watcher.uploads import NO_END, Uploads
from src.watcher.writers import Batch, Outcome

# The live copies and the index are fixed addresses with an edge lifetime: what a cycle
# writes of them is purged.
INDEX_KEY = site_store.INDEX_KEY


class HeaderUnset(Exception):
    """An index handed over or stamped before the watcher set the index header: a defect."""


def manifest_key() -> str:
    """The watcher's manifest object: one key whatever the season, so a season prep (a new
    ``CURR_YEAR``) finds the index the watcher last wrote, and the adoption copies
    production's index to it (the watcher-in-production plan, interface 9)."""
    return "watcher/manifest.json"


# An item of a files batch that asks for an index write even when the batch holds no file:
# after a past-season result is installed, the index carries the new epoch (and, with a
# season retired, no entry of it) though no file changed. Never a prepared file's path.
INDEX_ONLY = INDEX_KEY


class R2Read:
    """The reads `site_store.publish_index` makes of the files it names (the live years'
    event lists), from the site bucket in R2: the watcher holds no Google bucket."""

    class _Blob:
        def __init__(self, key: str) -> None:
            self.key = key

        def download_as_bytes(self) -> bytes:
            data = site_store.mirror_get(self.key)
            if data is None:
                raise FileNotFoundError(f"R2 holds no {self.key}")
            return data

    def blob(self, key: str) -> "R2Read._Blob":
        return R2Read._Blob(key)


def season_paths(year: int) -> List[str]:
    """The season lists, season parts and team figures parts (``storage.season_lists``)."""
    return storage.season_list_paths(year)


def _by(items: List[Any], attr: str) -> Dict[Any, List[Any]]:
    out: Dict[Any, List[Any]] = defaultdict(list)
    for x in items:
        out[getattr(x, attr)].append(x)
    return out


# --- what changed: the row store's input digests ----------------------------------------
#
# A season's objects are digested once a cycle by the row store's plan (`Rows.plan`,
# `rows.input_digests`): each object's digest is over every column the row store keeps of it,
# which are its model's fields (`tests/test_watcher_render_gates.py` holds the two equal), so
# an object whose digest did not move did not change. The render reads which objects moved
# from those digests and decides each file from the objects it is built from, before building
# it; only an object whose digest moved is looked at again, and only where a file reads part
# of it (``SEASON_WIDE_FIELDS=left_out``).

# A season's digests: table -> row key -> the object's ``"d:v:g"`` tag (`rows.RowPlan.digests`;
# in the tables' row order, not the objects', so the objects' order is read from the objects).
Digests = Dict[str, Dict[str, str]]

_OBJS_INDEX = {"year": 0, "team_years": 1, "events": 2, "team_events": 3, "matches": 4}
SEASON_TABLES = tuple(_OBJS_INDEX)


class Changes:
    """What moved in one season's objects (and, for the current season, the published teams)
    since its files were last rendered: ``prev_objs`` None is a whole render (every object
    counts as moved). ``digests`` and ``prev_digests`` are the season's input digests now and
    at the last render, made from ``objs`` and ``prev_objs``; a digest made from other objects
    than these is refused."""

    def __init__(
        self,
        objs: objs_type,
        digests: Optional[Digests],
        prev_objs: Optional[objs_type] = None,
        prev_digests: Optional[Digests] = None,
        teams: Optional[List[Team]] = None,
        prev_teams: Optional[List[Team]] = None,
    ) -> None:
        self.objs, self.prev = objs, prev_objs
        self.whole = prev_objs is None
        self.digests: Digests = digests or {}
        self.prev_digests: Digests = {} if prev_digests is None else prev_digests
        self.teams, self.prev_teams = teams, prev_teams
        if not self.whole:
            if digests is None or prev_digests is None:
                raise ValueError("a render against earlier objects is given both seasons' digests")
            if "teams" in digests and (teams is None or prev_teams is None):
                raise ValueError("a render of the teams' files is given the teams now and at the last render")
            self._aligned(objs, digests, teams)
            self._aligned(prev_objs, prev_digests, prev_teams)  # type: ignore[arg-type]
        self._moved: Dict[str, Set[str]] = {}

    @staticmethod
    def _aligned(objs: objs_type, digests: Digests, teams: Optional[List[Team]]) -> None:
        for table, i in _OBJS_INDEX.items():
            keys = {objs[0].pk()} if i == 0 else objs[i].keys()
            if keys != digests[table].keys():
                raise ValueError(f"the {table} digests were not made from these objects")
        if teams is not None and {t.pk() for t in teams} != digests["teams"].keys():
            raise ValueError("the teams digests were not made from these teams")

    def _keys(self, objs: Optional[objs_type], teams: Optional[List[Team]], table: str) -> List[str]:
        """The table's row keys in the objects' order (the digests keep no order)."""
        if table == "teams":
            return [t.pk() for t in teams or []]
        i = _OBJS_INDEX[table]
        if objs is None:
            return []
        return [objs[0].pk()] if i == 0 else list(objs[i])

    def rows(self, table: str) -> Set[str]:
        """The table's row keys added, removed or whose digest moved (every key when whole)."""
        if table not in self._moved:
            now, before = self.digests.get(table, {}), self.prev_digests.get(table, {})
            if self.whole:
                self._moved[table] = set(now)
            else:
                self._moved[table] = {k for k, d in now.items() if before.get(k) != d} | (before.keys() - now.keys())
        return self._moved[table]

    def table(self, table: str) -> bool:
        """Whether any row of the table moved, or the rows' order."""
        return self.whole or bool(self.rows(table)) or self.order(table)

    def membership(self, table: str) -> bool:
        """Whether a row of the table was added or removed."""
        return self.whole or self.digests[table].keys() != self.prev_digests[table].keys()

    def order(self, table: str) -> bool:
        """Whether a row was added or removed, or the rows' order changed."""
        return self.whole or self._keys(self.objs, self.teams, table) != self._keys(self.prev, self.prev_teams, table)

    def season(self) -> bool:
        """Whether any object of the season moved."""
        return any(self.table(t) for t in SEASON_TABLES)

    def objects(self, table: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """The table's objects now and at the last render, by row key."""
        if table == "teams":
            return {t.pk(): t for t in self.teams or []}, {t.pk(): t for t in self.prev_teams or []}
        i = _OBJS_INDEX[table]
        if i == 0:
            return {self.objs[0].pk(): self.objs[0]}, {self.prev[0].pk(): self.prev[0]} if self.prev else {}
        return self.objs[i], ({} if self.prev is None else self.prev[i])

    def fields(self, table: str, view: Callable[[Any], Any]) -> bool:
        """Whether a row was added or removed, or a moved row's ``view`` (the part of it a
        file reads) differs."""
        if self.membership(table):
            return True
        now, before = self.objects(table)
        return any(not nan_safe_eq(view(now[k]), view(before[k])) for k in self.rows(table))


def _event_dates(e: Any) -> Any:
    return (e.start_date, e.end_date)


def _event_listed(e: Any) -> Any:
    """What a season's event windows are made of (``_read_events``'s rows, ``season_windows``)."""
    return (e.status, e.start_date, e.end_date)


def _te_view(te: Any, left_out: bool) -> Any:
    """What ``event/{key}`` carries of a team event."""
    return storage._team_event_inputs([te]) if left_out else te.to_dict()


def _ty_view(ty: Any, left_out: bool) -> Any:
    """What ``team/{n}`` carries of its current-season team year."""
    return storage._current_row_inputs(ty) if left_out else team_year_row(ty)


def _team_view(team: Any, left_out: bool) -> Any:
    """What ``team/{n}`` carries of its team row."""
    return storage._team_file_inputs(team) if left_out else team.to_dict()


def _event_files(changes: Changes, left_out: bool) -> Set[str]:
    """The current season's event keys whose ``event/{key}`` reads a moved object: the event,
    one of its matches or one of its team events (as the file carries it), or the order of
    its matches or team events (`storage.event_inputs_changed`'s inputs)."""
    objs, prev = changes.objs, changes.prev
    if changes.whole or prev is None:
        return set(objs[2])
    keys = set(changes.rows("events"))
    for k in changes.rows("matches"):
        for side in (objs[4], prev[4]):
            if k in side:
                keys.add(side[k].event)
    for k in changes.rows("team_events"):
        now, before = objs[3].get(k), prev[3].get(k)
        event = (now or before).event
        if event in keys:
            continue
        # The file carries a team event as its ``to_dict``, under left_out without its
        # normalised EPA (`storage._team_event_inputs`).
        if now is None or before is None or not nan_safe_eq(_te_view(now, left_out), _te_view(before, left_out)):
            keys.add(event)
    for table, i in (("matches", 4), ("team_events", 3)):
        if changes.order(table):
            order_now = _keys_by_event(objs[i])
            order_before = _keys_by_event(prev[i])
            keys |= {e for e in order_now.keys() | order_before.keys() if order_now.get(e) != order_before.get(e)}
    return keys


def _keys_by_event(objects: Dict[str, Any]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = defaultdict(list)
    for k, o in objects.items():
        out[o.event].append(k)
    return out


def _team_files(changes: Changes, left_out: bool) -> Set[int]:
    """The team numbers whose ``team/{n}`` reads a moved object: its team row or its
    current-season team year, as the file carries them (under ``left_out``
    `storage._team_file_inputs` and `storage._current_row_inputs`; ``storage._team_render_set``
    is the tick's form of the same rule). Earlier seasons' rows change only with the trailing
    season, which renders the current season whole."""
    objs, prev = changes.objs, changes.prev
    if changes.whole or prev is None:
        return {ty.team for ty in objs[1].values()} | {t.team for t in changes.teams or []}
    nums: Set[int] = set()
    for k in changes.rows("team_years"):
        now, before = objs[1].get(k), prev[1].get(k)
        if now is None or before is None or not nan_safe_eq(_ty_view(now, left_out), _ty_view(before, left_out)):
            nums.add((now or before).team)
    teams_now, teams_before = changes.objects("teams")
    for k in changes.rows("teams"):
        now, before = teams_now.get(k), teams_before.get(k)
        if now is None or before is None or not nan_safe_eq(_team_view(now, left_out), _team_view(before, left_out)):
            nums.add((now or before).team)
    return nums


class TeamYearsByTeam:
    """Each team's team years of every season but the current one, oldest first, as the team
    files embed them, looked up for the teams a render builds only (a cycle builds a few):
    past seasons from the copy, a live earlier season (the trailing one) from the watcher's
    own computation."""

    def __init__(self, inputs: "Inputs") -> None:
        self.past = inputs.past_by_team
        self.live = [
            {ty.team: ty for ty in inputs.live[y][1].values()} for y in sorted(inputs.live) if y != constants.CURR_YEAR
        ]

    def get(self, num: int, default: Any = None) -> List[Any]:
        """``num``'s team years; a team with none has an empty list (``default``, the
        mapping's form, is not read)."""
        out = list(self.past.get(num, []))
        for by_team in self.live:
            if num in by_team:
                out.append(by_team[num])
        return out


def render_current(
    year: int,
    objs: objs_type,
    teams: List[Team],
    past_by_team: Any,
    changes: Changes,
    published: Dict[str, str],
    others: List[Tuple[Dict[str, Any], str]],
    out: storage.Rendered,
    planned: Optional[Dict[str, str]] = None,
) -> None:
    """The current season's files whose inputs moved (``changes``; every file when it is a
    whole render), into ``out``. ``past_by_team``: each team's earlier seasons' team years
    (``get(num, [])``). ``planned``: each file's digest as last handed over (``Files.planned``),
    which the season figures file names for an event file not built now."""
    year_obj = objs[0]
    team_years = list(objs[1].values())
    events = list(objs[2].values())
    team_events = list(objs[3].values())
    c = changes
    left_out = settings.season_wide_left_out()
    year_moved = c.table("year")

    # Each file's inputs, as its builder reads them.
    # teams/all: each team's number, name and whether it is active, in the teams' order.
    if c.order("teams") or c.fields("teams", lambda t: (t.name, t.active)):
        out.one("teams/all", lambda: _read_all_teams(teams))
    # The season lists, season parts and team figures parts: every team year whole and in
    # order, the season object, each event's key and dates, each team's event keys.
    if year_moved or c.table("team_years") or c.fields("events", _event_dates) or c.membership("team_events"):
        out.many(
            season_paths(year),
            lambda: storage.season_lists(year, year_obj, team_years, events, team_events),
        )
    # events/{year}: the season object, every event whole (sorted by time, so their order
    # too), and each event's place by its key.
    if year_moved or c.table("events"):
        out.one(f"events/{year}", lambda: _read_events(year_obj, events, place=_places(year)))
    # team_to_events: each team's event keys in the team events' order, and the windows of the
    # events listed (status, dates).
    if c.order("team_events") or c.fields("events", _event_listed):
        out.one("team_to_events", lambda: _read_team_to_events(year_obj, events, team_events))

    matches_by_event = _by(list(objs[4].values()), "event")
    tes_by_event = _by(team_events, "event")
    # Under SEASON_WIDE_FIELDS=left_out an event file holds no `year` and no normalised EPA:
    # a change of the season object alone renders none (`storage.event_inputs_changed`).
    every_event = c.whole or (year_moved and not left_out)
    moved_events = set(objs[2]) if every_event else _event_files(c, left_out)
    for event in events:
        path = f"event/{event.key}"
        if event.key in moved_events or path not in published or path in out.retry:
            out.one(
                path,
                lambda event=event: _read_event(
                    year_obj, event, matches_by_event.get(event.key, []), tes_by_event.get(event.key, [])
                ),
            )
    # season_figures/{year}: the season object and the normalised-EPA table, from the EPAs of
    # the season's teams (a team event at an event that is not an offseason one), and the
    # digest of every event file the index names after this cycle (`event_digests`: an event
    # file built now by its bytes, else the version published), so after the event files.
    events_built = any(f"event/{e.key}" in out.files for e in events)
    if (
        year_moved or c.table("team_years") or c.membership("team_events") or c.membership("events")
        or c.fields("events", lambda e: e.type) or events_built
    ):
        digests = event_digests([e.key for e in events], out.files, (planned or {}).get)
        out.one(season_figures_path(year), lambda: season_figures(objs, digests))

    curr_ty = {ty.team: ty for ty in team_years}
    teams_by_num = {t.team: t for t in teams}
    nums = _team_files(c, left_out) | {num for num in teams_by_num if f"team/{num}" not in published} | {
        int(p[len("team/") :]) for p in out.retry if p.startswith("team/") and p.count("/") == 1
    }
    for num in sorted(nums):
        team_obj = teams_by_num.get(num)
        if team_obj is None:
            continue
        years = list(past_by_team.get(num, [])) + ([curr_ty[num]] if num in curr_ty else [])
        out.one(f"team/{num}", lambda team_obj=team_obj, years=years: _read_team(team_obj, years))

    # noteworthy_matches/{year}: the season's matches and events (its season number alone of
    # the season object).
    if c.table("matches") or c.table("events"):
        out.one(f"noteworthy_matches/{year}", lambda: render_noteworthy(objs, live=True))
    now_s = clock.now().timestamp()
    out.many(
        list(storage.UPCOMING_PATHS.values()),
        lambda: {storage.UPCOMING_PATHS[m]: rows for m, rows in render_upcoming(objs, now_s, others).items()},
    )


def other_upcoming(objs: Optional[objs_type], now_s: float) -> List[Tuple[Dict[str, Any], str]]:
    """The other live season's upcoming matches for the Upcoming files, as its event files
    hold them, from the watcher's own objects of it (the tick reads its published files)."""
    if objs is None:
        return []
    year_obj = objs[0]
    events = list(objs[2].values())
    rows = _read_events(year_obj, events)["events"]
    matches_by_event = _by(list(objs[4].values()), "event")
    tes_by_event = _by(list(objs[3].values()), "event")
    by_key = {e.key: e for e in events}
    out: List[Tuple[Dict[str, Any], str]] = []
    for key in upcoming_events(rows, now_s):
        page = _read_event(year_obj, by_key[key], matches_by_event.get(key, []), tes_by_event.get(key, []))
        out += [(m, page["event"]["name"]) for m in page["matches"]]
    return out


def same_season(objs: objs_type, digests: Digests, last: Optional[Tuple[objs_type, Digests]]) -> bool:
    """Whether no object of a season moved, nor their order, since ``last`` (its objects and
    digests at the last render; None: never rendered)."""
    if last is None:
        return False
    prev_objs, prev_digests = last
    return digests == prev_digests and all(list(objs[i]) == list(prev_objs[i]) for i in range(1, 5))


def render_trailing(
    year: int, objs: objs_type, teams: List[Team], changes: Changes, out: storage.Rendered,
    planned: Optional[Dict[str, str]] = None,
) -> None:
    """A trailing live season's files, as its trailing publish renders them, when any of
    its objects moved (``planned``: as ``render_current``'s)."""
    if not changes.season():
        return
    storage.render_site_blobs(year, objs, teams, live=True, out=out, digest_of=(planned or {}).get)


# --- the fixed-name files and events/all ----------------------------------------------
#
# What the tick's publish writes beside the files its index names, from the same objects
# (src/data/main.py publish_curr_year and the trailing publish): the home files
# (src/site/home.py publish_home, current season), each live season's record files and,
# once the All time pair is started, its two files (src/site/records_publish.py), each
# live season's Events order files (src/site/events_order_publish.py), and events/all
# (every season's events, past ones from the copy). Fixed-name files are written at their
# own address (``site_store.mirror_put``), outside the index, and purged when written.

HOME_PATHS = [home.LISTING, home.LIVE]
_FIXED = re.compile(r"^(home/|records/|team_to_events/\d{4}$|event_places/\d{4}$)")


def purge_urls(data_url: str, indexed: bool, live_written: List[str], fixed_written: List[str]) -> List[str]:
    """The addresses a cycle asks the grant to purge: ``manifest.bin`` when the index was
    written, then each live copy written, then each fixed-name file written, all at the data
    address. Each is a file pages read at an address that does not change, with an edge copy
    of 60 s, so the design's lateness counts it as purged when written; the starter purges
    exactly these (``watcher-starter/src/purge.ts``), in requests of at most 100, and the
    shared contract ``tests/data/watcher_grant_contract.json`` holds both sides to them."""
    return (
        ([f"{data_url}/{INDEX_KEY}"] if indexed else [])
        + [f"{data_url}/{site_store.live_key(p)}" for p in live_written]
        + [f"{data_url}/{site_store.r2_key(p)}" for p in fixed_written]
    )


_JOINED = re.compile(r"^(?:season_figures/|event/)(\d{4})")


def held_together(paths: Set[str], failed: Set[str]) -> Set[str]:
    """The files of a batch the index leaves out: those whose upload ``failed`` and, with
    any of them, every season figures file and event file of the batch of the same season.
    The season figures file names each event file's digest (Choice 3, a page joins only
    matching files), so an index names a season's new season figures file and its new
    event files together or none of them; those left out are handed over again at the next
    cycle (``unwritten``), and pages read the versions the index named before, which agree."""
    seasons = {m.group(1) for m in map(_JOINED.match, failed) if m}
    return failed | {p for p in paths if (m := _JOINED.match(p)) and m.group(1) in seasons}


def is_fixed(path: str) -> bool:
    """A fixed-name prepared file: written at its own address, not named by the index."""
    return _FIXED.match(path) is not None


def fixed_cache(path: str) -> str:
    if path.startswith("home/"):
        return home.HOME_CACHE
    if path.startswith("records/"):
        return records_publish.RECORDS_CACHE
    return events_order_publish.EVENTS_ORDER_CACHE


@dataclass
class Inputs:
    """What a cycle renders from beside the season's own objects: the published teams (after
    post_process and the prune), the teams last rendered, the past seasons, the past team
    years by team (``past.PastTeamYear``, the columns a team file reads), every live
    season's objects and each live season's EPA seed."""

    teams: List[Team]
    prev_teams: Optional[List[Team]]
    past: Any
    past_by_team: Dict[int, List[Any]]
    live: Dict[int, objs_type]
    seeds: Dict[int, Dict[int, Dict[int, TeamYear]]]
    # The season's input digests this cycle (`rows.RowPlan.digests`) and at its last render
    # (None: a whole render needs neither).
    digests: Optional[Digests] = None
    prev_digests: Optional[Digests] = None


@dataclass
class Memo:
    """What the files whose inputs are not one season's objects were last built from, so a
    cycle builds them only when those inputs moved: ``events/all`` (every season's event keys
    and names) and the All time pair (every season's record summary and the teams' names and
    homes); with the fold of the past seasons' summaries, made once (they do not change)."""

    all_events: Optional[Tuple[Any, List[Tuple[str, str]]]] = None
    all_time: Optional[Tuple[Any, ...]] = None
    # season -> the content digest of its record summary as last built
    summaries: Dict[int, str] = field(default_factory=dict)
    # (the past seasons' copy, the seasons folded, their fold)
    past_fold: Optional[Tuple[Any, Tuple[int, ...], AllTimeFold]] = None

    def fold(self, past: Any, years: Tuple[int, ...]) -> AllTimeFold:
        """The fold of these past seasons' summaries (oldest first), made once per copy."""
        held = self.past_fold
        if held is None or held[0] is not past or held[1] != years:
            fold = AllTimeFold()
            for y in years:
                fold.add(past.summaries[y])
            self.past_fold = held = (past, years, fold)
        return held[2]


def all_events(past: Any, live: Dict[int, objs_type]) -> List[Any]:
    """Every season's events in the tables' order: past seasons as copied, then each live
    season's in its table's order (``parquet.build_parquet``: the objects' order)."""
    out = list(past.events)
    for year in sorted(live):
        out += list(live[year][2].values())
    return out


def home_files(objs: objs_type, teams: List[Team], stored: Dict[str, Any], prev_season: Dict[str, Any]) -> Dict[str, Any]:
    """The two home files as ``home.publish_home`` writes them over ``stored`` (the files as
    last written): the listing with its ``changed_at`` kept while it is unchanged, the live
    file with ``checked_at`` now and ``changed_at`` kept while its events are unchanged."""
    import orjson

    now = clock.now()
    stamp = now.isoformat()
    starts = [e.start_date for e in objs[2].values()]
    last = prev_season if not starts or now.date().isoformat() < min(starts) else None
    listing = home.build_listing(objs, teams, now.date(), None, lambda y: last)
    events = home.build_live_events(objs, list(listing["events"]))
    old_listing = stored.get(home.LISTING)
    old_body = dict(old_listing or {})
    old_body.pop("changed_at", None)
    if old_listing is None or old_body != orjson.loads(orjson.dumps(listing)):
        listing_out = {"year": listing["year"], "changed_at": stamp, **listing}
    else:
        listing_out = old_listing
    old_live = stored.get(home.LIVE)
    same = old_live is not None and old_live.get("events") == orjson.loads(orjson.dumps(events))
    live = {
        "year": listing["year"],
        "changed_at": old_live.get("changed_at") if same and old_live else stamp,
        "checked_at": stamp,
        "events": events,
        "unsettled": listing["unsettled"],
    }
    return {home.LISTING: listing_out, home.LIVE: live}


def previous_season(year: int, inputs: Inputs) -> Dict[str, Any]:
    """The season before ``year``'s champions and top teams, as ``home.prev_season`` reads
    them from the pipeline's tables: from the copy when that season is past, from the
    watcher's own computation while it is live (the trailing season, which changes)."""
    objs = inputs.live.get(year - 1)
    if objs is None:
        return inputs.past.prev_season
    team_years = list(objs[1].values())
    rated = [ty for ty in team_years if ty.norm_epa is not None]
    top = sorted(rated, key=lambda ty: -ty.norm_epa)[: home.LAST_TOP]
    out: Dict[str, Any] = {"last_champions": None, "last_top": [[ty.team, ty.name, ty.norm_epa] for ty in top]}
    einstein = [e for e in objs[2].values() if e.type == EventType.EINSTEIN]
    if einstein:
        key = einstein[0].key
        teams = home.champion_teams([m for m in objs[4].values() if m.event == key])
        if teams:
            names = {ty.team: ty.name for ty in team_years}
            out["last_champions"] = {"event": key, "teams": teams, "names": [names.get(t) for t in teams]}
    return out


def _all_time_team(t: Team) -> Tuple[Any, ...]:
    """What the All time pair reads of a team row (``records_teams.all_time``)."""
    return (t.team, t.name, t.country, t.state, t.district, t.ca_half)


def render_fixed(
    year: int, objs: objs_type, changes: Changes, inputs: Inputs, stored: Dict[str, Any],
    summaries: Dict[int, Any], memo: Memo, out: storage.Rendered,
) -> None:
    """The season's fixed-name files and, for the current season, events/all and the home
    files, into ``out``, each when its inputs moved (``changes``, ``memo``); each live season's
    record summary into ``summaries``."""
    c = changes
    if year == constants.CURR_YEAR:
        # events/all: every season's event keys and names, in the tables' order.
        every = all_events(inputs.past, inputs.live)
        listed = (inputs.past, [(e.key, e.name) for e in every[len(inputs.past.events):]])
        held_events = memo.all_events
        if c.whole or held_events is None or held_events[0] is not listed[0] or held_events[1] != listed[1]:
            out.one("events/all", lambda: storage._read_all_events(every))
            if "events/all" in out.files:
                memo.all_events = listed

        # The home files follow the clock: the live file changes at every publish (``checked_at``).
        def home_now() -> Dict[str, Any]:
            built = home_files(objs, inputs.teams, stored, previous_season(year, inputs))
            stored.update(built)
            return built

        out.many(HOME_PATHS, home_now)
    # The record files and the season's record summary: the season object, its team years,
    # events and matches, which teams each event has (no other field of a team event), and
    # its EPA seed, which does not change while it is live.
    if any(c.table(t) for t in ("year", "team_years", "events", "matches")) or c.membership("team_events"):
        names = records_files.paths(year) + [records_files.summary_key(year)]
        out.many(names, lambda: records_files.season_files(objs, True, inputs.seeds[year]))
        if records_files.summary_key(year) in out.files:
            data = out.files.pop(records_files.summary_key(year))
            summaries[year] = orjson_loads(data)
            memo.summaries[year] = content_hash(data)
    # The Events order files: the events' keys, status and dates, and each team's event keys
    # (both files sort what they read, so no order counts).
    if c.membership("team_events") or c.fields("events", _event_listed):
        out.one(events_order_publish.team_to_events_path(year), lambda: events_order_publish.team_to_events_file(objs, True))
    if year >= FIRST_PLACES_YEAR and c.fields("events", _event_dates):
        out.one(events_order_publish.event_places_path(year), lambda: events_order_publish.event_places_file(objs, True))
    if inputs.past.all_time_started and year == constants.CURR_YEAR:
        held = {**inputs.past.summaries, **summaries}
        by_num = {t.team: t for t in inputs.teams}
        years = records_publish.seasons()
        live = [y for y in held if trailing.is_live_year(y)]
        # The seasons folded once: the oldest ones up to the first live one or the first the
        # watcher computes; every other season's summary is folded on top of them.
        past_years: List[int] = []
        for y in years:
            if y in summaries or trailing.is_live_year(y) or y not in inputs.past.summaries:
                break
            past_years.append(y)
        rest = years[len(past_years):]
        # The pair's inputs: the summaries (the past ones by their copy), the teams' names
        # and homes, the live seasons.
        key = (
            inputs.past, tuple(past_years), tuple((y, memo.summaries.get(y) if y in summaries else "copy") for y in rest),
            [_all_time_team(t) for t in inputs.teams], live,
        )
        held_key = memo.all_time
        if c.whole or held_key is None or held_key[0] is not key[0] or held_key[1:] != key[1:]:

            def all_time() -> Dict[str, Any]:
                missing = [y for y in years if y not in held]
                if missing:
                    raise records_publish.SeasonsMissing(f"no team records for seasons {missing}")
                start = memo.fold(inputs.past, tuple(past_years))
                return records_files.all_time_files([held[y] for y in rest], by_num, live, start=start)

            out.many(records_files.ALL_TIME_PATHS, all_time)
            if records_files.ALL_TIME_PATHS[0] in out.files:
                memo.all_time = key


def render_whole(year: int, inputs: Inputs, summaries: Dict[int, Any]) -> storage.Rendered:
    """Every prepared file of ``year`` rendered from nothing published (the nightly pass);
    ``summaries`` gathers the live seasons' record summaries, rendered oldest first."""
    out = storage.Rendered(Manifest())
    objs = inputs.live[year]
    whole = Changes(objs, None)
    if year == constants.CURR_YEAR:
        others = [o for y, o in sorted(inputs.live.items()) if y != year]
        upcoming = other_upcoming(others[0] if others else None, clock.now().timestamp())
        render_current(year, objs, inputs.teams, TeamYearsByTeam(inputs), whole, {}, upcoming, out)
    else:
        render_trailing(year, objs, inputs.teams, whole, out)
    render_fixed(year, objs, whole, inputs, {}, summaries, Memo(), out)
    return out


def fixed_paths(year: int) -> List[str]:
    """Every fixed-name file a cycle of ``year`` may write."""
    out = records_files.paths(year) + events_order_publish.paths(year)
    if year == constants.CURR_YEAR:
        out += HOME_PATHS + list(records_files.ALL_TIME_PATHS)
    return out


def orjson_loads(data: bytes) -> Any:
    import zlib

    import orjson

    return orjson.loads(zlib.decompress(data))


class Files:
    def __init__(self, store: Any, grant: Any, data_url: Optional[str], uploads: Uploads) -> None:
        self.store = store
        self.grant = grant
        self.data_url = data_url.rstrip("/") if data_url else None
        self.uploads = uploads
        self._lock = threading.Lock()
        self.manifest = Manifest()
        self.manifest_etag: Optional[str] = None
        # The index as last written or read, the one pages read: a cycle's sync of the live
        # copies follows it (`sync_live`). It is ahead of the manifest object while an index
        # write's live copies failed (the batch is handed over again, the object not kept).
        self.indexed = Manifest()
        # Held by the files writer from its index write to the manifest object kept, and by a
        # cycle's sync for its whole run: the two never sync the live copies at once.
        self._publishing = threading.Lock()
        # logical path -> the content digest last handed over (planned) and published
        self.planned: Dict[str, str] = {}
        # fixed-name path -> the content digest at its address (the published state)
        self.fixed: Dict[str, str] = {}
        # The home files as last written (home_files keeps their stamps from them).
        self.home_stored: Dict[str, Any] = {}
        # Each live season's record summary, for the All time pair.
        self.summaries: Dict[int, Any] = {}
        # What events/all and the All time pair were last built from (``Memo``).
        self.memo = Memo()
        self.lost = False
        self.files_written = 0
        self.class_a = 0
        # The index's ETag as this watcher last read or wrote it: the index is written only
        # over that version (another watcher's index is ``watcher-lease-lost``).
        self.index_etag: Optional[str] = None
        # Files handed over and not written (a failed upload or index write, or no right to
        # write), each the newest version handed over: handed over again at every cycle
        # until written, whether or not its inputs change again.
        self.unwritten: Dict[str, bytes] = {}
        # Paths whose write failed and is recorded ``write-failed``, cleared once written.
        self.write_failed: Set[str] = set()
        # Whether a write may start (the watcher's right, `Watcher.may_write`): asked before
        # each batch, before the index and before the fixed-name files.
        self.may_write: Any = lambda: True
        # Until when the upload process may start a put (wall ms, `Watcher.write_until`):
        # told to it before each batch of puts.
        self.write_until: Callable[[], float] = lambda: NO_END
        # Called when a conditional write meets another writer's version (`lose`), so the
        # watcher tells the upload process at once (`Watcher.right_changed`).
        self.on_lost: Callable[[], None] = lambda: None
        # The slowest put since the cycle line last took it (`take_slowest_put`).
        self.slowest_put_s = 0.0
        # The index header the tick stamps (`stamp`), set by the watcher before anything it
        # hands over can write the index: the pipeline's hist_epoch and hist_epochs, the
        # trailing season and its windows. None until then, and an index is refused while it
        # is (`HeaderUnset`): a default would drop every past season's year epoch (the
        # second review of pull request 214, H-A).
        self.header: Optional[Dict[str, Any]] = None
        # Past seasons whose entries leave the index at its next write (an installed
        # past-season result: its pages resolve under its year epoch, as
        # `year_epoch.publish_past_year` removes them; with window close, the season the
        # watcher stopped computing, an event TBA dropped from it among them).
        self.drop_years: Set[int] = set()
        # The items index batches handed over (`index_batch`), which no render makes.
        self.index_items: Set[str] = set()

    def index_batch(self, fixed: Dict[str, bytes]) -> Dict[str, bytes]:
        """A batch's items that write the index though no file changed, then ``fixed`` after
        it. No render makes these items, so a write that fails is handed over again by
        `unwritten_index` at every next cycle until it is written, whether or not the cycle
        renders anything."""
        if self.header is None:
            raise HeaderUnset("an index batch handed over before the index header was set")
        with self._lock:
            self.planned[INDEX_ONLY] = content_hash(b"")
            for path, data in fixed.items():
                self.planned[path] = content_hash(data)
            self.index_items |= {INDEX_ONLY, *fixed}
        return {INDEX_ONLY: b"", **fixed}

    def unwritten_index(self) -> Dict[str, bytes]:
        """The items of an index batch whose write failed, taken to be handed over again: a
        write that fails again keeps them (`_settle`), one that succeeds is done with them."""
        with self._lock:
            taken = {p: d for p, d in self.unwritten.items() if p in self.index_items}
            for p in taken:
                del self.unwritten[p]
        return taken

    def drop_season(self, year: int) -> None:
        """The season's entries (all but its tables, which the index never names here) leave
        the index at its next write."""
        with self._lock:
            self.drop_years.add(year)

    def dropping(self) -> Set[int]:
        """The seasons whose entries leave the index at its next write, not yet written."""
        with self._lock:
            return set(self.drop_years)

    def sync_live(self, now_ms: int) -> List[str]:
        """The live copies brought in line with the index this watcher last wrote or read, at
        ``now_ms`` (the details, "Live copies every cycle"): the live set follows the clock,
        so an event entering its window gets its copy at the next cycle, written or not. The
        copy record is read first and written over the ETag read, as the tick's gate does
        (`site_store.sync_live_copies_at_gate`). The addresses to purge: each live copy made
        or deleted, at the data address (none without one, the plain process). A copy that
        fails is logged and is ``live-copy-behind`` once the copies have differed 15 minutes,
        as at the tick; the next cycle repairs it.

        It syncs to the index as published (`indexed`), read after the copy record. While the
        files writer is between its index write and keeping the manifest object
        (`_publishing` held), this cycle syncs nothing: that index write syncs the live copies
        itself, and the next cycle syncs to it. The events lists the live set reads are read
        once."""
        if self.lost or not self.may_write():
            return []
        if not self._publishing.acquire(blocking=False):
            return []
        try:
            return self._sync_live(now_ms)
        finally:
            self._publishing.release()

    def _sync_live(self, now_ms: int) -> List[str]:
        backend = site_store._backend()
        record = site_store._read_record(backend)
        with self._lock:
            manifest = self.indexed
        if not manifest.blobs:
            return []  # nothing published yet: the first index write syncs them
        held = dict(record[0].copies) if record[0] is not None else {}
        bucket = R2Read()
        desired = site_store.desired_live_copies(
            manifest.blobs, site_store._live_events(manifest, now_ms, bucket), constants.CURR_YEAR, now_ms
        )
        try:
            result = site_store.sync_live_copies(manifest, now_ms=now_ms, bucket=bucket, record=record, desired=desired)
        except site_store.MirrorWriteError as e:
            # Recorded as the tick records it (live-copy-behind after 15 minutes, at once when
            # the copy record cannot be written); the next cycle syncs again (kept,
            # allowed_fallbacks.json).
            site_store.live_copies_failed(e)
            return []
        site_store.live_copies_synced(result)
        changed = sorted({p for p, key in desired.items() if held.get(p) != key} | (set(held) - set(desired)))
        if self.data_url is None or not changed:
            return []
        return purge_urls(self.data_url, False, changed, [])

    def stamp(self, manifest: Manifest) -> None:
        """The index header as the tick's publish writes it on the same state: the global
        epoch stamped as ``storage.update_manifest`` does (``HIST_EPOCH`` at least, the
        per-season epochs it supersedes dropped), the trailing season as
        ``stamp_trailing_bootstrap`` sets it and its windows as the trailing publish does."""
        h = self.header
        if h is None:
            raise HeaderUnset("an index stamped before the index header was set")
        manifest.hist_epoch = max(manifest.hist_epoch, int(h["hist_epoch"]), HIST_EPOCH)
        manifest.hist_epochs = {
            str(y): int(e) for y, e in h["hist_epochs"].items() if int(e) > manifest.hist_epoch
        }
        manifest.trailing_year = h["trailing_year"]
        manifest.trailing_windows = {k: list(v) for k, v in h["trailing_windows"].items()}

    def load(self, years: Optional[List[int]] = None) -> None:
        """The private manifest object, the index's ETag and the fixed-name files of the
        live seasons (``years``), read at the start and again at a handover."""
        got = self.store.read(manifest_key())
        index_etag = site_store.index_etag()
        fixed: Dict[str, bytes] = {}
        for year in years or [constants.CURR_YEAR]:
            for path in fixed_paths(year):
                data = site_store.mirror_get(path)
                if data is not None:
                    fixed[path] = data
        with self._lock:
            if got is None:
                self.manifest, self.manifest_etag = Manifest(), None
            else:
                self.manifest, self.manifest_etag = Manifest.from_json(got.body), got.etag
            # The manifest object is the record of the index this writer published last.
            self.indexed = self.manifest
            self.index_etag = index_etag
            self.unwritten = {}
            self.planned = {p: self.manifest.hash_for(p) or "" for p in self.manifest.blobs}
            self.fixed = {p: content_hash(d) for p, d in fixed.items()}
            self.planned.update(self.fixed)
            self.home_stored = {p: orjson_loads(fixed[p]) for p in HOME_PATHS if p in fixed}
            # Read again: what this process built before is not what is published now.
            self.memo = Memo()

    def published(self) -> Dict[str, str]:
        with self._lock:
            return dict(self.manifest.blobs)

    def rendered(self) -> storage.Rendered:
        """A render's collection, retrying the files the index lists as not built (it reads
        no more of the manifest)."""
        with self._lock:
            return storage.Rendered(self.manifest)

    def render(self, year: int, prev_objs: Optional[objs_type], inputs: Inputs) -> Dict[str, bytes]:
        """The season's files whose inputs moved since ``prev_objs`` (every file when it is
        None; ``inputs.digests`` and ``inputs.prev_digests`` say which objects moved), its
        fixed-name files, and for the current season events/all and the home files: those
        whose content differs from the one last handed over."""
        out = self.rendered()
        objs = inputs.live[year]
        current = year == constants.CURR_YEAR
        changes = Changes(
            objs, inputs.digests, prev_objs, inputs.prev_digests,
            inputs.teams if current else None, inputs.prev_teams if current else None,
        )
        if current:
            others = [o for y, o in sorted(inputs.live.items()) if y != year]
            upcoming = other_upcoming(others[0] if others else None, clock.now().timestamp())
            render_current(
                year, objs, inputs.teams, TeamYearsByTeam(inputs), changes, self.published(), upcoming, out,
                self.digests(),
            )
        else:
            render_trailing(year, objs, inputs.teams, changes, out, self.digests())
        render_fixed(year, objs, changes, inputs, self.home_stored, self.summaries, self.memo, out)
        return self.changed(out)

    def changed(self, out: storage.Rendered) -> Dict[str, bytes]:
        """The rendered files whose content differs from the one last handed over."""
        changed: Dict[str, bytes] = {}
        out.clear_built()
        with self._lock:
            for path, data in out.files.items():
                digest = content_hash(data)
                if self.planned.get(path) != digest:
                    changed[path] = data
                    self.planned[path] = digest
            for path, data in self.unwritten.items():
                if path in self.index_items:
                    continue  # handed over again by `unwritten_index`, every cycle
                if path not in changed and self.planned.get(path) == content_hash(data):
                    changed[path] = data
        return changed

    def digests(self) -> Dict[str, str]:
        with self._lock:
            return dict(self.planned)

    def start(self) -> None:
        """Start the upload process (with the watcher)."""
        self.uploads.start()

    def close(self) -> None:
        """Stop the upload process (with the watcher, its writes drained)."""
        self.uploads.close()

    def upload_pid(self) -> Optional[int]:
        """The upload process's id (its memory is on the cycle line), None when the puts run
        in the writer's thread."""
        return self.uploads.pid()

    def allow_until(self, ms: float) -> None:
        """Until when the upload process may start a put (wall ms; 0: no right)."""
        self.uploads.allow_until(0.0 if self.lost else ms)

    def lose(self) -> None:
        """A conditional write met another writer's version: the right is gone, and the
        upload process starts no put from now on."""
        self.lost = True
        self.uploads.allow_until(0.0)
        self.on_lost()

    def take_slowest_put(self) -> float:
        """The slowest put since the last call (the cycle line's ``slowest_put_s``)."""
        with self._lock:
            slowest, self.slowest_put_s = self.slowest_put_s, 0.0
        return slowest

    def _upload(self, jobs: Dict[str, Tuple[str, bytes, str]], logical_of: Dict[str, str]) -> Tuple[Set[str], Set[str]]:
        """Upload ``jobs`` (key -> mirror_put's arguments) through the upload process: the
        logical paths whose upload failed, each recorded ``write-failed``, and those the
        process did not start for want of the right (recorded nothing)."""
        self.allow_until(self.write_until())
        answer = self.uploads.put(list(jobs.values()))
        failed: Set[str] = set()
        for key in sorted(answer["failed"]):
            # The mirror's own tries are spent: the file is recorded and left out of the
            # index (a fixed-name file keeps its last copy); pages keep its last version,
            # and every next cycle hands it over again until it is written.
            record("write-failed", logical_of[key])
            failed.add(logical_of[key])
        refused = {logical_of[key] for key in answer["refused"]}
        with self._lock:
            self.write_failed |= failed
            self.slowest_put_s = max(self.slowest_put_s, float(answer["slowest_s"]))
        return failed, refused

    def write(self, batch: Batch) -> Outcome:
        """Upload the batch's versioned files, then the index (over the version this
        watcher last wrote), the manifest object, the fixed-name files, and the purge (the
        writer's thread). The right is asked before the batch, before the index and before
        the fixed-name files: a watcher without it writes no address a page reads."""
        if self.lost or not self.may_write():
            return self._settle(batch, set(), set(batch.items), {"purged": False, "class_a": 0})
        fixed = {p: d for p, d in batch.items.items() if is_fixed(p)}
        files: Dict[str, bytes] = {p: d for p, d in batch.items.items() if not is_fixed(p) and p != INDEX_ONLY}
        with self._lock:
            dropping = set(self.drop_years)
        with self._lock:
            prev = deepcopy(self.manifest)
        plan = plan_uploads(files, prev, clock.now().isoformat())
        logical_of = {key: logical for logical, key in plan.blob_updates.items()}
        jobs = {key: (key, data, site_store.IMMUTABLE_CACHE) for key, data in plan.uploads.items()}
        bad, refused = self._upload(jobs, logical_of)
        # Not written: failed (recorded) or not started for want of the right.
        failed = held_together(set(files), bad | refused)
        for logical in failed:
            plan.blob_updates.pop(logical, None)
        written_keys = [k for k in jobs if logical_of[k] not in failed]
        uploaded = len(written_keys)
        live_written: List[str] = []
        indexed = bool(files) or INDEX_ONLY in batch.items or bool(dropping)
        if indexed:
            new = deepcopy(prev)
            plan.apply(new)
            for path in [p for p in new.blobs if year_from_path(p) in dropping and not p.startswith("parquet/")]:
                del new.blobs[path]
            self.stamp(new)
            new.cycle = clock.now().isoformat()
            now_ms = clock.now_ms()
            bucket = R2Read()
            before_live = site_store.desired_live_copies(
                prev.blobs, site_store._live_events(prev, now_ms, bucket), constants.CURR_YEAR, now_ms
            ) if prev.blobs else {}
            # From the index write to the manifest object kept, no cycle syncs the live copies
            # (`sync_live`): the index write syncs them itself.
            with self._publishing:
                if not self.may_write() or not self._index(new, bucket):
                    return self._settle(batch, set(), set(batch.items), {"purged": False, "class_a": uploaded})
                after_live = site_store.desired_live_copies(
                    new.blobs, site_store._live_events(new, now_ms, bucket), constants.CURR_YEAR, now_ms
                )
                if not self._keep_manifest(new):
                    return self._settle(batch, set(), set(batch.items), {"purged": False, "class_a": uploaded})
            with self._lock:
                self.drop_years -= dropping
            live_written = sorted(
                {p for p, key in after_live.items() if before_live.get(p) != key} | (set(before_live) - set(after_live))
            )
        # The fixed-name files after the index, whose conditional write proved the right.
        fixed_jobs = {path: (path, data, fixed_cache(path)) for path, data in fixed.items()}
        if fixed_jobs and (self.lost or not self.may_write()):
            failed |= set(fixed)
        elif fixed_jobs:
            bad, refused = self._upload(fixed_jobs, {path: path for path in fixed})
            failed |= bad | refused
        fixed_written = sorted(p for p in fixed if p not in failed)
        with self._lock:
            for p in fixed_written:
                self.fixed[p] = content_hash(fixed[p])
        uploaded += len(fixed_written)
        failures.count("files_written", uploaded)
        failures.count("bytes_written", sum(len(jobs[k][1]) for k in written_keys) + sum(len(fixed[p]) for p in fixed_written))
        written = {p for p in batch.items if p not in failed}
        extra: Dict[str, Any] = {
            "class_a": uploaded + (1 + len(live_written) if indexed else 0),
            "live": live_written,
            "purged": None,
        }
        if self.grant.purges and self.data_url is not None and (indexed or fixed_written):
            urls = purge_urls(self.data_url, indexed, live_written, fixed_written)
            extra["urls"] = urls
            extra["purged"] = self.grant.purge(urls) == 200
        return self._settle(batch, written, failed, extra)

    def _index(self, manifest: Manifest, bucket: R2Read) -> bool:
        with self._lock:
            held = self.index_etag
        try:
            etag = site_store.publish_index(manifest, bucket=bucket, held=(held,))
        except site_store.RecordConflict:
            # Another watcher wrote the index since this one last did: the right is gone.
            # Nothing more is written (the details, "The write right"; kept,
            # allowed_fallbacks.json).
            failures.current().fail("watcher-lease-lost", "watcher/index")
            self.lose()
            return False
        except site_store.MirrorWriteError as e:
            # Recorded by publish_index (write-failed with its key, or live-copy-behind);
            # the batch is not kept in the manifest object, so every next cycle hands its
            # files over again until they are written (``unwritten``; the design,
            # "Failures stay visible"; kept, allowed_fallbacks.json). An index written
            # before its live copies failed is this watcher's version from now on.
            print(f"WATCHER FILES: index not written: {e}")
            if isinstance(e, site_store.LiveCopiesAfterIndexFailed):
                with self._lock:
                    self.index_etag = e.index_etag
                    self.indexed = manifest
            return False
        with self._lock:
            self.index_etag = etag
            self.indexed = manifest
        return True

    def _keep_manifest(self, manifest: Manifest) -> bool:
        key = manifest_key()
        try:
            etag = self.store.write(key, manifest.to_json().encode("utf-8"), self.manifest_etag)
        except self.store.StoreConflict:
            # Another writer kept the manifest object since this watcher last did: its
            # right is gone. Never re-read and re-applied (the details, "The write
            # right"); the watcher stops writing (kept, allowed_fallbacks.json).
            failures.current().fail("watcher-lease-lost", "watcher/manifest")
            self.lose()
            return False
        with self._lock:
            self.manifest, self.manifest_etag = manifest, etag
        return True

    def _settle(self, batch: Batch, written: Set[str], failed: Set[str], extra: Dict[str, Any]) -> Outcome:
        """A file not written whose version is still the newest handed over is kept
        (``unwritten``) and handed over again at every next cycle until it is written; a
        file written clears its ``write-failed``."""
        with self._lock:
            for path in failed:
                data = batch.items[path]
                if self.planned.get(path) == content_hash(data):
                    self.unwritten[path] = data
            for path in written:
                kept = self.unwritten.get(path)
                if kept is not None and content_hash(kept) == content_hash(batch.items[path]):
                    del self.unwritten[path]
            cleared = sorted(written & self.write_failed)
            self.write_failed -= set(cleared)
            self.files_written += len(written)
            self.class_a += int(extra.get("class_a", 0))
        for path in cleared:
            failures.current().clear("write-failed", subject_of(path))
        return Outcome(batch=batch, written=written, failed=failed, done_ms=clock.now_ms(), extra=extra)
