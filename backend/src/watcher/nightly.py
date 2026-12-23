"""The nightly pass (the design, "The nightly pass"; the details, "The nightly pass").

`check` takes the answers the watcher froze (``watcher/{year}/frozen.json.zst``) and the
digests of every row and file it computed for them, computes each live season whole from
the same answers with the tick's own steps, builds every row and renders every file, and
compares: each table or file that differs is ``watcher-differs`` naming it. The four
Upcoming files are left out of the comparison: they follow the clock of their render.

`new_answers` then asks TBA afresh, without condition, for every event of each live
season, and gives each path whose body differs from the frozen answer with its digest:
a change for the watcher, no failure.

`tables` writes each season's tables (Parquet, as `src/google/parquet.py` builds them)
to ``watcher/parquet/{year}/{table}.parquet``.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import zstandard

from src import failures
from src.data.utils import objs_type
from src.db.models import Team
from src.google import parquet, storage
from src.google.publish import Manifest, content_hash
from src.google.store_calls import subject_of
from src.row_store import record, send
from src.watcher import asking, files as files_mod, season
from src.watcher.answers import Answers, Held, body_sha
from src.watcher.asking import Ask
from src.watcher.past import Past
from src.watcher.rows import names
from src.watcher.watcher import frozen_key


@dataclass
class Frozen:
    year: int
    cycle: int
    answers: Dict[str, str]
    rows: Dict[str, str]
    files: Dict[str, str]


@dataclass
class Result:
    differs: List[str] = field(default_factory=list)
    changed: Dict[str, str] = field(default_factory=dict)


def read_frozen(store: Any, year: int) -> Frozen:
    got = store.read(frozen_key(year))
    if got is None:
        raise FileNotFoundError(f"{frozen_key(year)} is absent: the watcher has frozen nothing for {year}")
    body = json.loads(zstandard.ZstdDecompressor().decompress(got.body))
    return Frozen(year=body["year"], cycle=body["cycle"], answers=body["answers"], rows=body["rows"], files=body["files"])


def held_answers(frozen: List[Frozen]) -> Answers:
    answers = Answers()
    for f in frozen:
        for path, text in f.answers.items():
            raw = text.encode("utf-8")
            answers.held[path] = Held(data=json.loads(text), raw=raw, etag=None, sha=body_sha(raw), seen_ms=0)
    return answers


def whole(year: int, objs: objs_type, teams: Optional[List[Team]]) -> Dict[str, str]:
    """``table/key`` -> hash of every row of the season, built whole."""
    tables = names(year, teams)
    empty = {t: record.Held(rows={}, inputs={}) for t in tables}
    plan = send.plan_publish(year, objs, teams, tables, empty)
    out: Dict[str, str] = {}
    for table, tp in plan.items():
        for k, row in tp.build(sorted(tp.keys)).items():
            out[f"{table}/{k}"] = row.h
    return out


def check(store: Any, years: List[int], curr: int) -> Tuple[Result, Dict[int, objs_type], List[Team], Answers]:
    """The comparison on the frozen answers; the seasons as computed, for `tables`."""
    frozen = [read_frozen(store, y) for y in years]
    answers = held_answers(frozen)
    past = Past.read(store)
    teams = season.load_teams(answers)
    computed: Dict[int, objs_type] = {}
    for year in sorted(years):
        live = {y: {ty.team: ty for ty in o[1].values()} for y, o in computed.items()}
        teams, computed[year] = season.compute_season(year, answers, teams, past.seed(year, live))
    result = Result()
    for f in frozen:
        objs = computed[f.year]
        rows = whole(f.year, objs, teams if f.year == curr else None)
        tables: Set[str] = {k.split("/", 1)[0] for k in set(rows) ^ set(f.rows)}
        tables |= {k.split("/", 1)[0] for k in rows if f.rows.get(k) not in (None, rows[k])}
        for table in sorted(tables):
            subject = send.subject(table, f.year)
            result.differs.append(subject)
            failures.current().fail("watcher-differs", subject)
        out = storage.Rendered(Manifest())
        if f.year == curr:
            others = [y for y in years if y != curr]
            files_mod.render_current(
                curr, objs, teams, past.by_team(years), None, None, {}, files_mod.other_upcoming(
                    computed.get(others[0]) if others else None, 0.0
                ), out,
            )
        else:
            files_mod.render_trailing(f.year, objs, teams, None, out)
        upcoming = set(storage.UPCOMING_PATHS.values())
        mine = {p: content_hash(d) for p, d in out.files.items() if p not in upcoming}
        theirs = {p: d for p, d in f.files.items() if p not in upcoming and _of(p, f.year, curr)}
        for path in sorted(set(mine) | set(theirs)):
            if mine.get(path) != theirs.get(path):
                result.differs.append(path)
                failures.current().fail("watcher-differs", subject_of(path))
    return result, computed, teams, answers


def _of(path: str, year: int, curr: int) -> bool:
    """Whether a file is of ``year``'s render (the current season's render holds the
    season-less files)."""
    from src.watcher.watcher import _file_year

    y = _file_year(path)
    return y == year or (y is None and year == curr)


def new_answers(frozen_answers: Answers, years: List[int], now_ms: int) -> Dict[str, str]:
    """Every event of each live season asked afresh, without condition; the paths whose
    body differs from the frozen answer, with their digests."""
    fresh = Answers()
    asks: List[Ask] = []
    for year in years:
        asks.append(Ask(asking.events_path(year), False))
        events = frozen_answers.data(asking.events_path(year)) or []
        for e in events if isinstance(events, list) else []:
            key = e.get("key") if isinstance(e, dict) else None
            if key:
                asks += [
                    Ask(asking.matches_path(key), False),
                    Ask(asking.teams_path(key), False),
                    Ask(asking.rankings_path(key), False),
                    Ask(asking.alliances_path(key), False),
                ]
    fresh.ask(asks, now_ms)
    out: Dict[str, str] = {}
    for path, held in fresh.held.items():
        before = frozen_answers.held.get(path)
        if before is None or before.sha != held.sha:
            out[path] = held.sha
    return out


def tables(store: Any, computed: Dict[int, objs_type], teams: List[Team]) -> List[str]:
    """Each season's tables to the private bucket; the keys written."""
    written = []
    for year, objs in sorted(computed.items()):
        for logical, data in parquet.build_parquet(year, objs, teams).uploads.items():
            key = "watcher/" + logical
            got = store.read(key)
            store.write(key, data, None if got is None else got.etag)
            written.append(key)
    return written
