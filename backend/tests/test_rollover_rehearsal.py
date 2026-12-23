"""The declared list of prepared files (contract 3.2) against real publishes,
rehearsed across the rollover at three dates (item 16 guards, item 17 C2).

The pipeline runs against the fake bucket and the in-memory R2 mirror with
TBA replaced by a fixture source per season; the season and the clock are
test settings. At each date the test runs what production runs there (a
current-year cycle, past-year reprocesses, a trailing cycle, window close,
the daily icon job), then resolves every path the declared list names for that date's seasons,
in both layouts:

- Google's layout, which the frontend deployed before the round reads:
  ``manifest.json`` (full ``blobs``), ``v2/…``, ``hist/…``;
- the R2 layout, which the static frontend reads: ``manifest.bin``, team
  parts, every key plus ``.bin``; for the resolve kinds ``live`` and
  ``live_while_unsettled`` also the live copy at ``live/{path}.bin`` (always,
  or exactly while the event is unsettled at the rehearsal's clock); and for
  each sheet index, the icon sheet image it names, in both stores.

This is the only test that runs the publishes end to end; it shows what no
lower test can: that what the pipeline writes is exactly what the pages'
list says they read, at each point of the season's turn.
"""

import base64
import gzip
import io
import json
import zlib
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from PIL import Image

import src.constants as constants
import src.data.main as data_main
import src.google.parquet as parquet
import src.google.snapshot as snapshot
import src.google.storage as storage
from src import failures
from src.data import avatars, trailing
from src.db.models import Event, Match, Team, TeamEvent, TeamYear, Year
from src.google import site_store, team_parts
from src.google.publish import MANIFEST_OBJECT, Manifest
from src.google.year_path import effective_hist_epoch, year_from_path
from src.site import home
from src.site.freshness import event_window
from src.types.enums import CompLevel, EventStatus, EventType, MatchStatus, MatchWinner
from tests.fake_gcs import FakeBucket

DECLARED = json.loads(
    (Path(__file__).parent / "data" / "prepared_files.json").read_text()
)
# Resolve kinds with a live copy beside the versioned object (page-load
# contract 3.5).
LIVE_KINDS = ("live", "live_while_unsettled")

TEAMS = [
    Team(team=254, name="The Cheesy Poofs", rookie_year=1999),
    Team(team=1678, name="Citrus Circuits", rookie_year=2004),
    Team(team=6238, name="Popcorn Penguins", rookie_year=2017),
]
# A listed team with no season in the rehearsal (inactive since before it): it is in
# teams/all and has a team page, so it must have its team/{n}.
INACTIVE = Team(team=6631, name="Rocket Robotics", rookie_year=2017, active=False)


def season_source(y: int):
    """One small season: a week 1 regional and an October offseason event,
    three teams, a qualification match at each."""
    events = {
        f"{y}casj": Event(
            key=f"{y}casj", year=y, name="Silicon Valley", time=100, country="USA",
            state="CA", start_date=f"{y}-03-20", end_date=f"{y}-03-22",
            type=EventType.REGIONAL, week=1, status=EventStatus.COMPLETED,
        ),
        f"{y}cc": Event(
            key=f"{y}cc", year=y, name="Chezy Champs", time=200, country="USA",
            state="CA", start_date=f"{y}-10-01", end_date=f"{y}-10-03",
            type=EventType.OFFSEASON, week=9, status=EventStatus.COMPLETED,
        ),
    }
    team_years = {
        f"{t.team}_{y}": TeamYear(team=t.team, year=y, name=t.name, count=1) for t in TEAMS
    }
    team_events = {
        f"{t.team}_{ev}": TeamEvent(
            team=t.team, year=y, event=ev, team_name=t.name, event_name=ev, time=0,
            type=events[ev].type, week=events[ev].week, status=EventStatus.COMPLETED,
            first_event=True, count=1,
        )
        for t in TEAMS
        for ev in events
    }
    matches = {
        f"{ev}_qm1": Match(
            key=f"{ev}_qm1", year=y, event=ev, week=events[ev].week, elim=False,
            comp_level=CompLevel.QUAL, set_number=1, match_number=1,
            status=MatchStatus.COMPLETED, winner=MatchWinner.RED,
            red_1=254, red_2=1678, blue_1=6238, blue_2=118, red_dq="",
            red_surrogate="", blue_dq="", blue_surrogate="", red_score=100,
            blue_score=90, red_no_foul=95, blue_no_foul=85, time=events[ev].time + 10,
            # The EPA replay predicts every match (stubbed here, so given).
            epa_win_prob=0.6, epa_winner=MatchWinner.RED,
        )
        for ev in events
    }
    return (Year(year=y), team_years, events, team_events, matches, {})


def _avatar_b64() -> str:
    out = io.BytesIO()
    Image.new("RGBA", (40, 40), "red").save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode("ascii")


AVATAR = _avatar_b64()


def fake_media(path: str, etag: Optional[str]):
    """TBA's media answers: an avatar for every fixture team at each event."""
    if not path.startswith("event/"):
        return [], None
    return [
        {"type": "avatar", "team_keys": [f"frc{t.team}"], "details": {"base64Image": AVATAR}}
        for t in TEAMS
    ], "etag"


def season_rows(year: int):
    """What the icon job reads from a season's published Parquet."""
    src = season_source(year)
    return list(src[2]), {te.team for te in src[3].values()}, {ty.team for ty in src[1].values()}


class NoTbaCache:
    def hydrate(self, year=None):
        pass

    def persist(self):
        pass

    def set_force_refresh(self, on):
        pass


class Clock:
    now = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)


@pytest.fixture
def rig(monkeypatch):
    bucket = FakeBucket()
    for module in (storage, parquet, snapshot):
        monkeypatch.setattr(module, "_bucket", lambda: bucket)

    def fake_tba(year_num, teams, objs, partial, cache):
        src = season_source(year_num)
        for i in range(1, 5):
            objs[i].clear()
            objs[i].update(deepcopy(src[i]))
        return [], objs

    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    monkeypatch.setattr(data_main, "tba_cache", NoTbaCache())
    monkeypatch.setattr(data_main, "process_year_tba", fake_tba)
    monkeypatch.setattr(data_main, "process_year_avg", lambda year_obj, m: year_obj)
    monkeypatch.setattr(data_main, "process_year_wins", lambda objs: objs)
    monkeypatch.setattr(data_main, "process_year_epa", lambda objs, aty: objs)
    monkeypatch.setattr(data_main, "post_process", lambda teams, aty: teams)
    # The prior seasons' team years an EPA seed reads (every season of the
    # fixture has them).
    monkeypatch.setattr(
        data_main,
        "get_team_years_db",
        lambda year=None, **kw: list(season_source(year)[1].values()) if year else [],
    )
    # The inactive team played in a season before the rehearsal's.
    monkeypatch.setattr(data_main, "get_team_event_teams_db", lambda: [INACTIVE.team])
    monkeypatch.setattr(
        data_main, "load_teams_tba", lambda cache=True: deepcopy(TEAMS + [INACTIVE])
    )
    monkeypatch.setattr(data_main, "_schedule_reset_curr_year", lambda: None)
    monkeypatch.setattr(storage, "get_team_years_db", lambda **kw: [])
    monkeypatch.setattr(
        storage,
        "get_events_db",
        lambda **kw: [e for y in (2024, 2025, 2026, 2027) for e in season_source(y)[2].values()],
    )
    monkeypatch.setattr(home, "prev_season", lambda y: {"last_champions": None, "last_top": []})
    monkeypatch.setattr(home, "_now", lambda now: now or Clock.now)
    monkeypatch.setattr(
        trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(Clock.now)
    )
    monkeypatch.setattr(site_store, "_now_ms", lambda: int(Clock.now.timestamp() * 1000))
    monkeypatch.setattr(avatars, "_default_fetch", fake_media)
    monkeypatch.setattr(avatars, "_season_rows", season_rows)
    return bucket


def at(monkeypatch, when: datetime, curr_year: int) -> None:
    Clock.now = when
    monkeypatch.setattr(constants, "CURR_YEAR", curr_year)


def run_current_cycle() -> None:
    """A full current-season cycle in its run, as `GET /v3/data/reset_curr_year`."""
    with failures.run("cycle-current", long=True):
        assert data_main.update_curr_year(partial=False, tba_partial=False) is None


def run_past_reprocess(year: int) -> None:
    """The sweep's and `make reprocess-year`'s driver: the year's hist
    pages, its icon files, then the chained current-year re-render."""
    data_main.reprocess_year(year)


def run_records_fill(monkeypatch: Any, first: int) -> None:
    """The end of rollout step 2 of the record files as production ran it (`make
    fill-records`, `records_publish.fill_seasons`): the All time pair's marker, which
    every later publish follows, and the pair built from the seasons' summaries. The
    seasons' own files and summaries are already written by the rehearsal's publishes
    (each publish of a season writes them), so the fill's per-season reads of the stored
    tables are not repeated. Production holds every season from 2002; the rehearsal's
    seasons start at ``first``. A later publish that rebuilds the pair without a cycle's
    own Team rows (a trailing cycle, window close) reads them from the stored tables,
    which this rehearsal's fake store does not serve to DuckDB: it gets the rehearsal's
    teams, the rows `teams/all` is built from (as tests/test_records_files.py does)."""
    from src.site import records_publish

    monkeypatch.setattr(
        records_publish,
        "seasons",
        lambda: [y for y in range(first, constants.CURR_YEAR + 1) if y != 2021],
    )
    monkeypatch.setattr(records_publish, "_read_teams", lambda: list(TEAMS))
    with failures.run("job-reprocess", long=True):
        records_publish._start_all_time()
        records_publish.publish_all_time(list(TEAMS))


def run_icon_job() -> None:
    """The daily `GET /v3/data/update_icons` for the live seasons."""
    with failures.run("job-icon-update", long=True):
        avatars.update_live_icons()


# ------------------------------------------------------------- resolution


def instances(entry: Dict[str, Any], year: Optional[int], listed: List[int]) -> List[str]:
    """``listed``: the teams the published teams/all lists; a yearless team file exists
    for every one of them (each has a team page)."""
    path = entry["path"]
    if year is None:
        if "{team}" in path:
            return [path.format(team=t) for t in listed]
        return [path]
    events = season_source(year)[2]
    starts = DECLARED["team_part_starts"] if "{start}" in path else [None]
    out = []
    for e in events if "{event}" in path else [None]:
        for t in TEAMS if "{team}" in path else [None]:
            for s in starts:
                out.append(
                    path.replace("{year}", str(year))
                    .replace("{event}", e or "")
                    .replace("{team}", str(t.team) if t else "")
                    .replace("{start}", "" if s is None else str(s))
                )
    return out


def gcs_resolve(bucket: FakeBucket, manifest: Manifest, path: str, kind: str) -> Optional[str]:
    """The object the deployed frontend reads: manifest.blobs first, then
    the year's hist epoch (storage.tsx resolveBucketUrl)."""
    if kind == "fixed":
        return path if path in bucket.objects else None
    if path in manifest.blobs:
        assert kind != "hist", f"{path}: a past-year path must not be in blobs"
        key = manifest.blobs[path]
    elif kind == "hist":
        key = f"hist/{effective_hist_epoch(manifest, year_from_path(path))}/{path}"
    else:
        return None
    return key if key in bucket.objects else None


def r2_resolve(mirror: Any, index: Dict[str, Any], path: str, kind: str, curr: int) -> Optional[str]:
    if kind == "fixed":
        key = "manifest" if path == MANIFEST_OBJECT else path
        return key if key + ".bin" in mirror.objects else None

    def read_part(key: str) -> Dict[str, Any]:
        return json.loads(zlib.decompress(mirror.objects[key + ".bin"]))

    key = team_parts.resolve_r2(path, index, read_part, curr)
    if key is None:
        return None
    if kind == "manifest" or kind in LIVE_KINDS:
        assert path in index["blobs"], f"{path}: expected in manifest.bin blobs"
    if kind == "team_part":
        assert path not in index["blobs"], f"{path}: per-team entry left in manifest.bin"
    if kind == "hist":
        assert key.startswith("hist/"), f"{path}: past year must resolve under hist/"
    return key if key + ".bin" in mirror.objects else None


def unsettled_now(path: str) -> bool:
    """Whether the event of ``event/{key}`` is unsettled at the rehearsal's
    clock (page-load contract 2.1)."""
    key = path[len("event/") :]
    event = season_source(int(key[:4]))[2][key]
    window = event_window(event.start_date, event.end_date)
    now_ms = int(Clock.now.timestamp() * 1000)
    return window is not None and window[0] <= now_ms < window[1]


def check_live_copy(mirror: Any, path: str, kind: str, key: Optional[str]) -> Optional[str]:
    """Kind ``live``: a live copy at all times, byte-identical to the object
    the R2 index resolves. Kind ``live_while_unsettled``: the same while the
    event is unsettled, and no live copy otherwise."""
    live = mirror.objects.get(f"live/{path}.bin")
    if kind == "live" or unsettled_now(path):
        if live is None or key is None or live != mirror.objects.get(key + ".bin"):
            return "live copy missing or not the indexed version"
    elif live is not None:
        return "live copy of a settled event"
    return None


def check_sheet(bucket: FakeBucket, mirror: Any, path: str) -> Optional[str]:
    """The image a sheet index names is in R2 and in Google."""
    if path not in bucket.objects:
        return None  # the index itself is reported missing by the resolve check
    image = json.loads(zlib.decompress(bucket.objects[path]))["sheet"] + ".webp"
    if image not in bucket.objects or image not in mirror.objects:
        return f"sheet image {image} missing"
    return None


def check_declared(bucket: FakeBucket, mirror: Any, seasons: Dict[str, List[int]]) -> List[str]:
    """Every listed path for the given seasons, in both layouts; returns the
    misses."""
    manifest = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    index = json.loads(zlib.decompress(mirror.objects["manifest.bin"]))
    curr = constants.CURR_YEAR
    teams_all = json.loads(zlib.decompress(bucket.objects[manifest.blobs["teams/all"]]))
    listed = sorted(int(t["team"]) for t in teams_all)
    assert INACTIVE.team in listed, "the inactive team is not in teams/all"
    missing = []
    for entry in DECLARED["files"]:
        unknown = set(entry["pages"]) - set(DECLARED["page_kinds"])
        assert not unknown, f"{entry['path']}: unknown page kinds {unknown}"
        for season_kind, kind in entry["resolve"].items():
            years = [None] if season_kind == "yearless" else seasons.get(season_kind, [])
            for year in years:
                if year is not None and year < entry.get("first_season", 0):
                    continue
                for path in instances(entry, year, listed):
                    # The icon files are held in R2 only (F3.5).
                    in_google = not entry["path"].startswith("icons/")
                    if in_google and gcs_resolve(bucket, manifest, path, kind) is None:
                        missing.append(f"google {season_kind} {path}")
                    key = r2_resolve(mirror, index, path, kind, curr)
                    if key is None:
                        missing.append(f"r2 {season_kind} {path}")
                    if kind in LIVE_KINDS:
                        problem = check_live_copy(mirror, path, kind, key)
                        if problem:
                            missing.append(f"r2 {season_kind} {path}: {problem}")
                    if entry["path"].startswith("icon_sheets/"):
                        problem = check_sheet(bucket, mirror, path)
                        if problem:
                            missing.append(f"both {season_kind} {path}: {problem}")
    return missing


# ------------------------------------------------------------------ dates


def recorded_failures(seen: List[Any]) -> List[Any]:
    """What the failure record's test hook saw fail: health checks included."""
    return [entry for entry in seen if entry[1] == "fail"]


def test_declared_list_holds_across_the_rollover(rig, mirror, monkeypatch, failures_seen):
    bucket = rig

    # Date 1, in season: Sat 2026-03-21. 2025's trailing window closed on
    # Sun 2025-12-28, so 2024 and 2025 are past years.
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_past_reprocess(2024)
    run_past_reprocess(2025)
    run_current_cycle()
    run_icon_job()
    run_records_fill(monkeypatch, 2024)
    assert check_declared(bucket, mirror, {"current": [2026], "past": [2024, 2025]}) == []
    assert recorded_failures(failures_seen) == []
    # The week 1 regional is being played: its live copy exists; the
    # October offseason event has none.
    assert "live/event/2026casj.bin" in mirror.objects
    assert "live/event/2026cc.bin" not in mirror.objects

    # Date 2, after the October rollover with a trailing-year event running:
    # Sun 2026-11-01. 2027 is current; 2026 is the trailing year.
    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    # Right after the rollover, before any cycle of the new build: the new
    # trailing season's Events order files exist already (its own cycles wrote
    # them while it was the current season), with their windows.
    for path in ("team_to_events/2026", "event_places/2026"):
        assert path + ".bin" in mirror.objects, path
        assert "unsettled" in json.loads(zlib.decompress(mirror.objects[path + ".bin"])), path
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()  # the chained current-year re-render
    run_icon_job()  # both live seasons: 2027 and the trailing 2026
    assert check_declared(
        bucket, mirror, {"current": [2027], "trailing": [2026], "past": [2024, 2025]}
    ) == []
    assert recorded_failures(failures_seen) == []

    # Date 3, after window close: Tue 2027-01-05. 2026 is a past year.
    at(monkeypatch, datetime(2027, 1, 5, 18, 0, tzinfo=timezone.utc), 2027)
    assert data_main.close_trailing_year()["status"] == "closed"
    run_current_cycle()
    assert check_declared(
        bucket, mirror, {"current": [2027], "past": [2024, 2025, 2026]}
    ) == []
    assert recorded_failures(failures_seen) == []
    m = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    assert m.trailing_year is None


def season_wide_file(bucket: FakeBucket, path: str) -> Dict[str, Any]:
    """A season-wide file as the index names it, or a fixed home file."""
    manifest = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    key = path if path.startswith("home/") else manifest.blobs[path]
    return json.loads(zlib.decompress(bucket.objects[key]))


def test_the_live_seasons_season_wide_files_carry_their_windows(rig, monkeypatch):
    """F6.3: while a season is live, its season list, its top-100 file, its
    season parts (current season) and the home files carry the season
    windows as ``unsettled``, each trailing team-year file the windows of the
    team's own events and each Noteworthy file those of the events it is drawn
    from, so a page can tell fresh from settled; a past season's files carry
    none (their bytes, and the year epoch, stay put)."""
    bucket = rig
    # Sun 2026-11-01: 2027 is current, 2026 the trailing season, 2025 past.
    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_past_reprocess(2025)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()

    def windows_of(year: int, season_events_only: bool = False) -> List[List[int]]:
        events = season_source(year)[2].values()
        if season_events_only:
            events = [e for e in events if e.type != EventType.OFFSEASON]
        return [list(w) for w in sorted(event_window(e.start_date, e.end_date) for e in events)]

    live = [f"team_years/2027", "team_years/2027.limit=100.metric=epa"]
    live += [f"team_years/2027.part={s}" for s in DECLARED["team_part_starts"]]
    # Every fixture team plays both events, so its own events' windows are the season's.
    live += [f"team/{t.team}/2026" for t in TEAMS]
    for path in live:
        year = year_from_path(path)
        assert season_wide_file(bucket, path).get("unsettled") == windows_of(year), path
    # The trailing season's list and top-100 file change only by its season events.
    for path in ("team_years/2026", "team_years/2026.limit=100.metric=epa"):
        assert season_wide_file(bucket, path)["unsettled"] == windows_of(2026, True), path
    for path in ("home/listing", "home/live"):
        assert season_wide_file(bucket, path)["unsettled"] == windows_of(2027), path
    # Noteworthy is drawn from every event but offseason ones: the regional's window.
    for year in (2027, 2026):
        casj = season_source(year)[2][f"{year}casj"]
        assert season_wide_file(bucket, f"noteworthy_matches/{year}")["unsettled"] == [
            list(event_window(casj.start_date, casj.end_date))
        ]
    epoch = effective_hist_epoch(
        Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT])), 2025
    )
    for path in ("team_years/2025", "team/254/2025", "noteworthy_matches/2025"):
        past = json.loads(zlib.decompress(bucket.objects[f"hist/{epoch}/{path}"]))
        assert "unsettled" not in past, path


def _match_times(value: Any, out: Dict[str, List[Any]]) -> None:
    """Every published match row's ``time``, by match key (``key`` of a match
    row, ``match`` of a team's match row)."""
    if isinstance(value, dict):
        key = value.get("match") if "match" in value else value.get("key")
        if isinstance(key, str) and "_qm" in key and "time" in value:
            out.setdefault(key, []).append(value["time"])
        for v in value.values():
            _match_times(v, out)
    elif isinstance(value, list):
        for v in value:
            _match_times(v, out)


def test_every_published_match_time_is_the_stored_time(rig, mirror, monkeypatch):
    """The season's order is computed, never stored or published: every
    match row of every file a page reads, in a past, the trailing and the
    current season, carries the match's stored ``time`` (here a time outside
    the event's dates, which the order would place)."""
    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_past_reprocess(2025)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()
    stored = {m.key: m.time for y in (2025, 2026, 2027) for m in season_source(y)[4].values()}
    seen: Dict[str, List[Any]] = {}
    for key, body in mirror.objects.items():
        if key.endswith(".bin") and not key.startswith(("icons/", "icon_sheets/")):
            _match_times(json.loads(zlib.decompress(body)), seen)
    assert set(seen) == set(stored)
    assert {k: set(ts) for k, ts in seen.items()} == {k: {t} for k, t in stored.items()}


def test_a_file_nothing_writes_is_caught(rig, mirror, monkeypatch):
    """The check fails when a listed file is missing: here a past year whose
    Noteworthy file was never written."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_past_reprocess(2025)
    run_current_cycle()
    run_icon_job()
    run_records_fill(monkeypatch, 2025)
    for name in [n for n in bucket.objects if n.endswith("noteworthy_matches/2025")]:
        del bucket.objects[name]
        del mirror.objects[name + ".bin"]
    missing = check_declared(bucket, mirror, {"current": [2026], "past": [2025]})
    assert missing == [
        "google past noteworthy_matches/2025",
        "r2 past noteworthy_matches/2025",
    ]


def test_a_missing_live_copy_or_sheet_image_is_caught(rig, mirror, monkeypatch):
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_current_cycle()
    run_icon_job()
    run_records_fill(monkeypatch, 2026)
    del mirror.objects["live/event/2026casj.bin"]
    del mirror.objects["live/team_years/2026.part=0.bin"]
    sheet_index = json.loads(zlib.decompress(bucket.objects["icon_sheets/2026/0"]))
    del bucket.objects[sheet_index["sheet"] + ".webp"]
    missing = check_declared(bucket, mirror, {"current": [2026]})
    assert missing == [
        "both current icon_sheets/2026/0: sheet image "
        f"{sheet_index['sheet']}.webp missing",
        "r2 current team_years/2026.part=0: live copy missing or not the indexed version",
        "r2 current event/2026casj: live copy missing or not the indexed version",
    ]


# ------------------------------------------- a cycle that stops (F1, G2)
#
# What the stores do when a call fails is shown here, end to end, because
# only a real publish shows where a cycle stops and that the next one picks
# up every file the stopped one left, follow-on files included.

SNAPSHOT_2026 = "state/snapshot.2026"
SCORE: Dict[str, Any] = {"red": 100, "frozen": False}


def changing_scores(monkeypatch) -> None:
    """Each cycle sees a new red score at 2026casj's match, so its event
    file, the Noteworthy file, the home live file and the event's live copy
    all change: every publish step has something to write."""
    fake_tba = data_main.process_year_tba
    SCORE["frozen"] = False

    def tba(year_num, teams, objs, partial, cache):
        out = fake_tba(year_num, teams, objs, partial, cache)
        if not SCORE["frozen"]:
            SCORE["red"] += 1
        objs[4][f"{year_num}casj_qm1"].red_score = SCORE["red"]
        return out

    monkeypatch.setattr(data_main, "process_year_tba", tba)


def failed(seen: List[Any]) -> List[Any]:
    return [(kind, subject) for _, what, kind, subject in seen if what == "fail"]


def raises(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("store unavailable")


def on(name_test, error=RuntimeError):
    """A store hook that fails the call whose object name passes
    ``name_test``."""

    def hook(target: Any) -> None:
        name = target if isinstance(target, str) else target.name
        if name_test(name):
            raise error("store unavailable")

    return hook


# (step, how it fails, the kind and subject recorded, whether the index was
# already written when it failed)
PUBLISH_STEPS = [
    ("table read for events/all", ("monkeypatch", storage, "get_events_db"),
     ("read-failed", "events/all"), False),
    ("table read for the prune", ("monkeypatch", data_main, "get_team_event_teams_db"),
     ("read-failed", "teams/all"), False),
    ("manifest.json read", ("download", lambda n: n == MANIFEST_OBJECT),
     ("read-failed", "manifest"), False),
    ("Google upload of a file", ("upload", lambda n: n.startswith("v2/event/2026casj.")),
     ("write-failed", "event/2026casj"), False),
    ("R2 put of a file", ("put", lambda n: n.startswith("v2/event/2026casj.")),
     ("write-failed", "event/2026casj"), False),
    ("manifest.json write", ("upload", lambda n: n == MANIFEST_OBJECT),
     ("write-failed", "manifest"), False),
    ("manifest.bin put", ("put", lambda n: n == "manifest.bin"),
     ("write-failed", "manifest"), True),
    ("live copy", ("put", lambda n: n == "live/event/2026casj.bin"), None, True),
    ("home file", ("put", lambda n: n == "home/live.bin"),
     ("write-failed", "home/live"), True),
    ("snapshot", ("upload", lambda n: n.startswith(SNAPSHOT_2026 + ".")),
     ("write-failed", "state/snapshot.2026"), True),
]


def install(how, bucket, mirror, m) -> None:
    kind = how[0]
    if kind == "monkeypatch":
        m.setattr(how[1], how[2], raises)
    elif kind == "download":
        bucket.before_download.append(on(how[1]))
    elif kind == "upload":
        bucket.before_upload.append(on(how[1]))
    else:
        mirror.before_put.append(on(how[1]))


def test_a_store_failure_at_each_publish_step_stops_the_cycle_there_writes_no_snapshot_and_is_recorded(
    rig, mirror, monkeypatch, failures_seen
):
    """F1.1, F1.6: a store call that fails after its retries stops the
    cycle where it is, recorded with the file's path; before the index
    nothing of the cycle is published, after it what the index names stays;
    no step writes the snapshot."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    changing_scores(monkeypatch)
    run_past_reprocess(2025)
    run_current_cycle()
    snapshot_before = bucket.objects[SNAPSHOT_2026]

    for step, how, recorded, after_index in PUBLISH_STEPS:
        index_before = bucket.objects[MANIFEST_OBJECT]
        failures_seen.clear()
        with monkeypatch.context() as m:
            install(how, bucket, mirror, m)
            with pytest.raises(Exception):
                run_current_cycle()
        bucket.before_download.clear()
        bucket.before_upload.clear()
        mirror.before_put.clear()
        assert bucket.objects[SNAPSHOT_2026] == snapshot_before, step
        assert (bucket.objects[MANIFEST_OBJECT] != index_before) == after_index, step
        seen = failed(failures_seen)
        if recorded is not None:
            assert recorded in seen, (step, seen)
        assert ("run-failed", None) in seen, step

    # A live copy that cannot be made stops the cycle, and is no failure of
    # its own until it has differed for 15 minutes (test_live_copies.py).
    assert ("live-copy-behind", "live") not in failed(failures_seen)


def test_the_next_cycle_writes_what_the_stopped_one_did_not_follow_on_files_included(
    rig, mirror, monkeypatch, failures_seen
):
    """F1.1, F1.4: a cycle stopped after its index (here at manifest.bin)
    leaves the R2 index, the live copies, the home files and the snapshot
    behind; the next cycle writes every one of them."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    changing_scores(monkeypatch)
    run_past_reprocess(2025)
    run_current_cycle()
    run_icon_job()
    run_records_fill(monkeypatch, 2025)
    snapshot_before = bucket.objects[SNAPSHOT_2026]
    live_before = bucket.objects["home/live"]

    mirror.before_put.append(on(lambda n: n == "manifest.bin"))
    with pytest.raises(Exception):
        run_current_cycle()
    mirror.before_put.clear()
    google = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    index = json.loads(zlib.decompress(mirror.objects["manifest.bin"]))
    assert index["blobs"]["event/2026casj"] != google.blobs["event/2026casj"]
    assert bucket.objects["home/live"] == live_before

    failures_seen.clear()
    run_current_cycle()
    assert failed(failures_seen) == []
    assert bucket.objects[SNAPSHOT_2026] != snapshot_before
    assert bucket.objects["home/live"] != live_before
    assert check_declared(bucket, mirror, {"current": [2026], "past": [2025]}) == []


def test_a_failed_cycle_writes_no_snapshot_and_the_next_tick_sees_the_change_again(
    rig, mirror, monkeypatch, failures_seen
):
    """F1.4: the snapshot holds the TBA state the published files were
    built from; a cycle that stops writes none, so the next tick's probe
    against it sees the same change and backgrounds the cycle again."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import src.data.router as dr
    from src.db.models import ETag

    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    tba_etag = {"now": "v1"}
    fake_tba = data_main.process_year_tba

    def tba(year_num, teams, objs, partial, cache):
        out = fake_tba(year_num, teams, objs, partial, cache)
        objs[5][f"{year_num}/events"] = ETag(year=year_num, path=f"{year_num}/events", etag=tba_etag["now"])
        return out

    monkeypatch.setattr(data_main, "process_year_tba", tba)
    monkeypatch.setattr(
        dr,
        "check_year_partial_tba",
        lambda year, events, etags: {e.path: e.etag for e in etags}.get(f"{year}/events")
        != tba_etag["now"],
    )
    monkeypatch.setattr(dr, "trailing_gate_action", lambda: None)
    monkeypatch.setattr(dr, "chain_gate_pending", lambda: False)
    sent: List[str] = []
    monkeypatch.setattr(dr.requests, "get", lambda url, **kw: sent.append(url))
    app = FastAPI()
    app.include_router(dr.site_router, prefix="/v3/site")
    client = TestClient(app)

    run_current_cycle()
    assert client.get("/v3/site/update_curr_year").json()["status"] == "skipped"

    # TBA changes; the tick sees it and the cycle it starts stops at a store.
    tba_etag["now"] = "v2"
    assert client.get("/v3/site/update_curr_year").json()["status"] == "backgrounded"
    bucket.before_upload.append(on(lambda n: n.startswith(SNAPSHOT_2026 + ".")))
    with pytest.raises(Exception):
        with failures.run("cycle-current", long=True):
            data_main.update_curr_year(partial=True, tba_partial=True)
    bucket.before_upload.clear()

    # No snapshot was written: the next tick sees the change again.
    sent.clear()
    failures_seen.clear()
    assert client.get("/v3/site/update_curr_year").json()["status"] == "backgrounded"
    assert [s.rsplit("/v3/", 1)[1] for s in sent[-2:]] == ["data/update_curr_year", "data/pay_owed"]
    with failures.run("cycle-current", long=True):
        data_main.update_curr_year(partial=True, tba_partial=True)
    assert client.get("/v3/site/update_curr_year").json()["status"] == "skipped"


def test_the_snapshot_is_the_last_write(rig, mirror, monkeypatch):
    """F1.4: in a cycle every file, the index, the live copies and the home
    files are written before the snapshot."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    changing_scores(monkeypatch)
    run_current_cycle()
    writes: List[str] = []
    bucket.before_upload.append(lambda blob: writes.append(blob.name))
    mirror.before_put.append(writes.append)
    run_current_cycle()
    assert writes[-1].startswith(SNAPSHOT_2026 + ".")
    assert not any(w.startswith("state/") for w in writes[:-1])
    for name in ("manifest.json", "manifest.bin", "live/event/2026casj.bin", "home/live.bin", "home/live"):
        assert name in writes, name


def test_a_file_that_cannot_be_built_keeps_its_old_copy_and_every_other_file_publishes(
    rig, mirror, monkeypatch, failures_seen
):
    """F1.9: one file whose builder raises keeps its last copy, is a failure
    naming it, and is in the index's list for the next cycles; every other
    file publishes and the cycle ends with its snapshot."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    changing_scores(monkeypatch)
    run_current_cycle()
    before = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    snapshot_before = bucket.objects[SNAPSHOT_2026]

    real = storage._read_event

    def broken(year_obj, event, matches, team_events):
        if event.key == "2026casj":
            raise KeyError("start_date")
        return real(year_obj, event, matches, team_events)

    monkeypatch.setattr(storage, "_read_event", broken)
    failures_seen.clear()
    run_current_cycle()
    after = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    assert after.blobs["event/2026casj"] == before.blobs["event/2026casj"]
    assert after.blobs["noteworthy_matches/2026"] != before.blobs["noteworthy_matches/2026"]
    assert after.render_failed == ["event/2026casj"]
    assert failed(failures_seen) == [("render-failed", "event/2026casj")]
    assert bucket.objects[SNAPSHOT_2026] != snapshot_before


def test_every_later_cycle_builds_it_again_until_it_builds(rig, mirror, monkeypatch, failures_seen):
    """F1.9: partial cycles build only what changed, yet a file on the
    index's list is built at every cycle, changed or not, and its failure
    stands until it builds; then it leaves the list and its failure clears."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_current_cycle()
    changing_scores(monkeypatch)
    real = storage._read_event
    calls: List[str] = []

    def broken(year_obj, event, matches, team_events):
        calls.append(event.key)
        if event.key == "2026casj":
            raise KeyError("start_date")
        return real(year_obj, event, matches, team_events)

    def partial_cycle() -> None:
        with failures.run("cycle-current", long=True):
            data_main.update_curr_year(partial=True, tba_partial=True)

    def index() -> Manifest:
        return Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))

    with monkeypatch.context() as m:
        m.setattr(storage, "_read_event", broken)
        partial_cycle()  # the score changed: built, and fails
        stale = index().blobs["event/2026casj"]
        # Nothing about 2026casj changes now, yet it is built again.
        SCORE["frozen"] = True
        calls.clear()
        failures_seen.clear()
        partial_cycle()
        assert calls == ["2026casj"]
        assert ("render-failed", "event/2026casj") in failed(failures_seen)
        assert index().render_failed == ["event/2026casj"]

    failures_seen.clear()
    partial_cycle()
    assert index().render_failed == []
    assert index().blobs["event/2026casj"] != stale
    assert ("cycle-current", "clear", "render-failed", "event/2026casj") in failures_seen
    assert failed(failures_seen) == []


def test_no_unversioned_copy_is_written(rig, mirror, monkeypatch):
    """F3.1 (C6): every file the index names lives only at its versioned or
    hist address; nothing is written at the logical path itself."""
    bucket = rig
    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_past_reprocess(2025)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()
    manifest = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    assert manifest.blobs
    assert [p for p in manifest.blobs if p in bucket.objects] == []
    assert [p for p in manifest.blobs if p + ".bin" in mirror.objects] == []


AWKWARD = [
    Team(team=66140, name="Quixilver B", rookie_year=2005),  # 604B, a packed id
    Team(team=10500, name="Last Range", rookie_year=2026),  # the last team part
]


def test_the_awkward_cases_publish_every_declared_file(rig, mirror, monkeypatch, failures_seen):
    """G2's awkward cases through real publishes: an inactive team (in every
    rehearsal), a second robot (604B), a team in the last range (10500), an
    offseason event (in every rehearsal), an event with no matches, and a
    season with no events (2021)."""
    import sys

    bucket = rig
    me = sys.modules[__name__]
    fixture_teams = list(TEAMS)
    monkeypatch.setattr(avatars, "_default_fetch", _media_for(fixture_teams))
    monkeypatch.setattr(me, "season_source", _awkward_source(season_source))
    monkeypatch.setattr(me, "TEAMS", fixture_teams + AWKWARD)

    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    # 2026's EPA seed reads 2022 to 2025; 2025's would read 2021, which has
    # no team years and is skipped by every season walk (reset_all_years,
    # the sweep), so no file is published for it.
    run_past_reprocess(2025)
    run_current_cycle()
    run_icon_job()
    run_records_fill(monkeypatch, 2025)
    assert check_declared(bucket, mirror, {"current": [2026], "past": [2025]}) == []
    assert recorded_failures(failures_seen) == []
    from src.data.sweep import normalize_cursor

    assert normalize_cursor(2021) == 2022
    assert not any("/2021" in name for name in bucket.objects)

    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()
    run_icon_job()
    assert check_declared(
        bucket, mirror, {"current": [2027], "trailing": [2026], "past": [2025]}
    ) == []
    assert recorded_failures(failures_seen) == []
    teams_all = json.loads(zlib.decompress(bucket.objects[
        Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT])).blobs["teams/all"]
    ]))
    assert {66140, 10500} <= {int(t["team"]) for t in teams_all}


def _media_for(teams: List[Team]):
    def fetch(path: str, etag: Optional[str]):
        if not path.startswith("event/"):
            return [], None
        return [
            {"type": "avatar", "team_keys": [f"frc{t.team}"], "details": {"base64Image": AVATAR}}
            for t in teams
        ], "etag"

    return fetch


def _awkward_source(original):
    def source(y: int):
        if y == 2021:
            return (Year(year=y), {}, {}, {}, {}, {})
        year, team_years, events, team_events, matches, etags = original(y)
        events = dict(events)
        events[f"{y}nm"] = Event(
            key=f"{y}nm", year=y, name="No Matches", time=300, country="USA", state="CA",
            start_date=f"{y}-04-10", end_date=f"{y}-04-11", type=EventType.REGIONAL,
            week=4, status=EventStatus.COMPLETED,
        )
        team_events = dict(team_events)
        team_events[f"254_{y}nm"] = TeamEvent(
            team=254, year=y, event=f"{y}nm", team_name="The Cheesy Poofs", event_name="nm",
            time=0, type=EventType.REGIONAL, week=4, status=EventStatus.COMPLETED,
            first_event=False, count=0,
        )
        return (year, team_years, events, team_events, matches, etags)

    return source
