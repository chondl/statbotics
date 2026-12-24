"""The nightly pass (the design, "The nightly pass"; the details, "The nightly pass").

`check` takes the answers the watcher froze (``watcher/{year}/frozen.json.zst``) and the
digests of every row and file it computed for them, computes each live season whole from
the same answers with the tick's own steps, builds every row and renders every file, and
compares: each table or file that differs is ``watcher-differs`` naming it, the season
figures file and the team figures parts among them (rendered by the same renderers under
the same ``SEASON_WIDE_FIELDS``). The four Upcoming files are left out of the comparison:
they follow the clock of their render.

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
from src.google.publish import content_hash
from src.google.store_calls import subject_of
from src.google.year_path import year_from_path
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


def published_files(years: List[int]) -> Dict[str, str]:
    """What is published, path -> content digest, as pages read it: each file the index in
    the site bucket names (``manifest.bin`` and its team parts; a versioned key carries its
    content's digest) and each fixed-name file of ``years`` as the bucket holds it."""
    import json
    import zlib

    from src.google import site_store
    from src.google.publish import Manifest

    raw = site_store.read_index()
    if raw is None:
        raise FileNotFoundError(f"the site bucket holds no {site_store.INDEX_KEY}: nothing is published")
    index = json.loads(zlib.decompress(raw))
    blobs: Dict[str, str] = dict(index["blobs"])
    for key in index["team_parts"].values():
        part = site_store.mirror_get(key)
        if part is None:
            raise FileNotFoundError(f"the index names {key}, which the site bucket does not hold")
        blobs.update(json.loads(zlib.decompress(part))["blobs"])
    named = Manifest(blobs=blobs)
    out = {p: named.hash_for(p) or "" for p in blobs}
    for year in years:
        for path in files_mod.fixed_paths(year):
            data = site_store.mirror_get(path)
            if data is not None:
                out[path] = content_hash(data)
    return out


def published_rows(year: int, expected: Dict[str, Dict[str, str]], client: Any) -> Set[str]:
    """The tables of ``year`` whose published rows are not ``expected`` (table -> k -> h):
    the row store's count and checksum (``send.check_season``, which records
    ``row-store-differs``), or the last-sent record the watcher wrote."""
    differ = set(send.check_season(year, expected, client))
    for table, rows in expected.items():
        if record.read_held(send.STORE, table, send.season_of(table, year)).rows != rows:
            differ.add(table)
    return differ


def _client() -> Any:
    from src import settings
    from src.row_store.client import RowStoreClient

    return RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), send.STORE)


def check(
    store: Any, years: List[int], curr: int, client: Any = None
) -> Tuple[Result, Dict[int, objs_type], List[Team], Answers]:
    """The comparison on the frozen answers, with what the watcher computed (its frozen
    digests) and with what is published (the files in the site bucket, the row store and
    its last-sent records); the seasons as computed, for `tables`. A file the index still
    names that the season no longer renders (an event TBA dropped) is not compared: the
    tick's publish keeps such an entry too."""
    client = client or _client()
    published = published_files(years)
    frozen = [read_frozen(store, y) for y in years]
    answers = held_answers(frozen)
    past = Past.read(store)
    computed: Dict[int, objs_type] = {}
    season_teams: Dict[int, List[Team]] = {}
    seeds: Dict[int, Any] = {}
    for year in sorted(years):
        live = {y: {ty.team: ty for ty in o[1].values()} for y, o in computed.items()}
        seeds[year] = past.seed(year, live)
        season_teams[year], computed[year] = season.compute_season(year, answers, season.load_teams(answers), seeds[year])
    teams = season.published_teams(season_teams[curr], computed, past)
    result = Result()
    # Files that follow the clock of their render: the Upcoming files and the home files'
    # stamps. They are not compared.
    timed = set(storage.UPCOMING_PATHS.values()) | set(files_mod.HOME_PATHS)
    summaries: Dict[int, Any] = {}
    for f in sorted(frozen, key=lambda f: f.year):
        objs = computed[f.year]
        rows = whole(f.year, objs, teams if f.year == curr else None)
        tables: Set[str] = {k.split("/", 1)[0] for k in set(rows) ^ set(f.rows)}
        tables |= {k.split("/", 1)[0] for k in rows if f.rows.get(k) not in (None, rows[k])}
        expected: Dict[str, Dict[str, str]] = {t: {} for t in names(f.year, teams if f.year == curr else None)}
        for k, h in rows.items():
            table, key = k.split("/", 1)
            expected[table][key] = h
        tables |= published_rows(f.year, expected, client)
        for table in sorted(tables):
            subject = send.subject(table, f.year)
            result.differs.append(subject)
            failures.current().fail("watcher-differs", subject)
        inputs = files_mod.Inputs(
            teams=teams if f.year == curr else season_teams[f.year], prev_teams=None, past=past,
            past_by_team=past.by_team(years), live=computed, seeds=seeds,
        )
        out = files_mod.render_whole(f.year, inputs, summaries)
        mine = {p: content_hash(d) for p, d in out.files.items() if p not in timed}
        theirs = {p: d for p, d in f.files.items() if p not in timed and _of(p, f.year, curr)}
        for path in sorted(mine):
            if mine[path] != theirs.get(path) or mine[path] != published.get(path):
                result.differs.append(path)
                failures.current().fail("watcher-differs", subject_of(path))
    return result, computed, teams, answers


def _of(path: str, year: int, curr: int) -> bool:
    """Whether a file is of ``year``'s render (the current season's render holds the
    season-less files). The season of a path is the path grammar's (``year_from_path``),
    which knows every season's family: the trailing season's season figures file and team
    figures parts are compared in its own render."""
    y = year_from_path(path)
    return y == year or (y is None and year == curr)


def new_answers(frozen_answers: Answers, years: List[int], now_ms: int) -> Dict[str, str]:
    """Every event of each live season asked afresh, without condition; the paths whose
    body differs from the frozen answer, with their digests."""
    fresh = Answers()
    # TBA's team list and each season's districts and their team lists, which the cycle
    # does not ask (they change a few times a season): a change reaches the watcher here.
    asks: List[Ask] = [Ask(p, False) for p in season.team_pages()]
    for year in years:
        asks += [Ask(asking.events_path(year), False), Ask(asking.districts_path(year), False)]
        events = frozen_answers.data(asking.events_path(year)) or []
        asks += asking.every_path([e for e in events if isinstance(e, dict) and e.get("key")])
        asks += asking.district_team_asks(frozen_answers.data(asking.districts_path(year)))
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
