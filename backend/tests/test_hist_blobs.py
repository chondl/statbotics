"""DB retirement Phase 3 (design 2026-07-20 §2): db-less historical tooling.

- render_site_blobs renders one historical year's site blobs from in-memory
  pipeline objects, byte-identical to what the retired backfill_blobs.py
  script rendered from DB rows for the same objects: team_years/{year},
  events/{year}, event/{key}, team/{num}/{year}. Render only: uploading is
  year_epoch.publish_past_year's job (tests/test_year_epoch.py). team_years
  without a team row are skipped.
- process_year's past-year branch emits Parquet (write_parquet) and then
  publishes render_site_blobs' output through year_epoch.publish_past_year
  (per-year hist epochs), db-less.
- process_year seeds prior-year team_years through the backend read
  (DuckDB-over-Parquet db-less) when all_team_years is None.
- reprocess_year needs no DB: process_year + chained full current-year
  re-render (update_curr_year(partial=False) + refresh_teams).
"""

import hashlib
import json
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import orjson
import pytest

import src.data.main as data_main
import src.google.storage as storage
from src import failures
from src.constants import HIST_EPOCH
from src.data.utils import create_objs
from src.db.models import Event, Match, Team, TeamEvent, TeamYear, Year
from src.google.publish import historical_key
from src.site.event import _read_event, _read_events
from src.site.team import _read_team_year
from src.site.team_year import _read_team_years
from src.types.enums import CompLevel, EventStatus, MatchStatus, MatchWinner

YEAR = 2025


def make_match(key, event, red, blue, time):
    return Match(
        key=key,
        year=YEAR,
        event=event,
        comp_level=CompLevel.QUAL,
        set_number=1,
        match_number=1,
        status=MatchStatus.COMPLETED,
        winner=MatchWinner.RED,
        red_1=red[0],
        red_2=red[1],
        blue_1=blue[0],
        blue_2=blue[1],
        red_dq="",
        red_surrogate="",
        blue_dq="",
        blue_surrogate="",
        red_score=100,
        blue_score=90,
        time=time,
    )


def make_objs():
    year_obj = Year(year=YEAR)
    team_years = {
        f"254_{YEAR}": TeamYear(team=254, year=YEAR, count=10),
        f"1678_{YEAR}": TeamYear(team=1678, year=YEAR, count=8),
        f"999_{YEAR}": TeamYear(team=999, year=YEAR, count=2),  # no team row
    }
    events = {
        f"{YEAR}casj": Event(
            key=f"{YEAR}casj",
            year=YEAR,
            name="Silicon Valley",
            status=EventStatus.COMPLETED,
            week=2,
            time=100,
        ),
        f"{YEAR}cc": Event(
            key=f"{YEAR}cc",
            year=YEAR,
            name="Chezy Champs",
            status=EventStatus.COMPLETED,
            week=9,
            time=200,
        ),
    }
    team_events = {
        f"254_{YEAR}casj": TeamEvent(team=254, year=YEAR, event=f"{YEAR}casj"),
        f"1678_{YEAR}casj": TeamEvent(team=1678, year=YEAR, event=f"{YEAR}casj"),
        f"254_{YEAR}cc": TeamEvent(team=254, year=YEAR, event=f"{YEAR}cc"),
    }
    matches = {
        f"{YEAR}casj_qm1": make_match(
            f"{YEAR}casj_qm1", f"{YEAR}casj", (254, 1678), (118, 148), 110
        ),
        f"{YEAR}cc_qm1": make_match(
            f"{YEAR}cc_qm1", f"{YEAR}cc", (254, 118), (1678, 148), 210
        ),
    }
    objs = (year_obj, team_years, events, team_events, matches, {})
    teams = [
        Team(team=254, name="The Cheesy Poofs", rookie_year=1999),
        Team(team=1678, name="Citrus Circuits", rookie_year=2004),
    ]
    return objs, teams


def compress(data: Any) -> bytes:
    return zlib.compress(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS))


def expected_backfill_render(objs, teams) -> Dict[str, bytes]:
    """What backfill_blobs.backfill_year rendered + where it wrote it, for
    these objects: the parity oracle for render_site_blobs."""
    year_obj = objs[0]
    team_years = list(objs[1].values())
    events = list(objs[2].values())
    team_events = list(objs[3].values())
    matches = list(objs[4].values())
    teams_by_num = {t.team: t for t in teams}

    matches_by_event: Dict[str, List] = defaultdict(list)
    team_events_by_event: Dict[str, List] = defaultdict(list)
    for m in matches:
        matches_by_event[m.event].append(m)
    for te in team_events:
        team_events_by_event[te.event].append(te)
    matches_by_team: Dict[int, List] = defaultdict(list)
    for m in matches:
        for num in set(m.get_red()) | set(m.get_blue()):
            matches_by_team[num].append(m)
    team_events_by_team: Dict[int, List] = defaultdict(list)
    for te in team_events:
        team_events_by_team[te.team].append(te)

    out: Dict[str, bytes] = {}
    out[historical_key(HIST_EPOCH, f"team_years/{YEAR}")] = compress(
        _read_team_years(YEAR, year_obj, team_years)
    )
    out[historical_key(HIST_EPOCH, f"events/{YEAR}")] = compress(
        _read_events(year_obj, events)
    )
    for event in events:
        out[historical_key(HIST_EPOCH, f"event/{event.key}")] = compress(
            _read_event(
                year_obj,
                event,
                matches_by_event.get(event.key, []),
                team_events_by_event.get(event.key, []),
            )
        )
    for ty in team_years:
        team_obj = teams_by_num.get(ty.team)
        if team_obj is None:
            continue
        out[historical_key(HIST_EPOCH, f"team/{ty.team}/{YEAR}")] = compress(
            _read_team_year(
                year_obj,
                team_obj,
                ty,
                team_events_by_team.get(ty.team, []),
                matches_by_team.get(ty.team, []),
            )
        )
    return out


# ------------------ render_site_blobs (backfill_blobs parity) -----------------

DIGESTS = Path(__file__).parent / "data" / "hist_render_digests.json"


def test_render_site_blobs_matches_backfill_blobs_rendering():
    objs, teams = make_objs()

    rendered = storage.render_site_blobs(YEAR, objs, teams)
    # Added in community round 1 (contract 3.6): the season's unfiltered
    # Noteworthy file, which backfill_blobs never rendered.
    assert f"noteworthy_matches/{YEAR}" in rendered
    rendered.pop(f"noteworthy_matches/{YEAR}")
    # Added for page load (page-load contract 3.1): the season's top-100 file.
    rendered.pop(f"team_years/{YEAR}.limit=100.metric=epa")
    # Added by the season-file design: the season figures file, checked in
    # tests/test_season_file_writers.py.
    rendered.pop(f"season_figures/{YEAR}")

    prefix = historical_key(HIST_EPOCH, "")
    expected = {
        name[len(prefix) :]: data
        for name, data in expected_backfill_render(objs, teams).items()
    }
    assert set(rendered) == set(expected)
    for path, data in expected.items():
        assert rendered[path] == data, f"payload mismatch for {path}"
    # 999 has a TeamYear but no team row: skipped, exactly as backfill_blobs.
    assert f"team/999/{YEAR}" not in rendered


def test_render_matches_previous_hist_bytes():
    """Bytes per path equal what the retired write_hist_blobs uploaded for
    this fixture (sha256 digests captured from it before it was deleted), so
    the first past-year visit after the switch finds every page unchanged and
    advances no year epoch.

    Re-captured for community round 1, whose new event and match fields
    change every past-year page on purpose, and whose Noteworthy file is new
    for every past year: the past-season reprocess advances each year's
    epoch once. The top-100 file, new for every past year with the page-load
    work, is checked in tests/test_top100_past.py; the other pages keep their
    bytes."""
    objs, teams = make_objs()
    expected = json.loads(DIGESTS.read_text())

    rendered = storage.render_site_blobs(YEAR, objs, teams)
    rendered.pop(f"noteworthy_matches/{YEAR}")
    rendered.pop(f"team_years/{YEAR}.limit=100.metric=epa")
    # New for every past year with the season-file design, checked in
    # tests/test_season_file_writers.py.
    rendered.pop(f"season_figures/{YEAR}")

    assert {p: hashlib.sha256(d).hexdigest() for p, d in rendered.items()} == expected


def test_render_site_blobs_touches_no_bucket(monkeypatch):
    def no_bucket():
        raise AssertionError("render_site_blobs must not touch GCS")

    monkeypatch.setattr(storage, "_bucket", no_bucket)
    objs, teams = make_objs()
    assert storage.render_site_blobs(YEAR, objs, teams)


# ---------------- process_year historical branch (db-less) --------------------


class NoTbaCache:
    def hydrate(self, year=None):
        pass

    def persist(self):
        pass

    def set_force_refresh(self, on):
        pass


def _stub_stages(monkeypatch, ingested_ty=None):
    def fake_process_year_tba(year_num, teams, objs, tba_partial, cache):
        if ingested_ty is not None:
            objs[1][f"{ingested_ty.team}_{year_num}"] = ingested_ty
        return [], objs

    monkeypatch.setattr(data_main, "tba_cache", NoTbaCache())
    monkeypatch.setattr(data_main, "process_year_tba", fake_process_year_tba)
    monkeypatch.setattr(data_main, "process_year_avg", lambda year_obj, m: year_obj)
    monkeypatch.setattr(data_main, "process_year_wins", lambda objs: objs)
    monkeypatch.setattr(data_main, "process_year_epa", lambda objs, aty: objs)


def test_dbless_historical_process_year_emits_parquet_and_hist_blobs(monkeypatch):
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    _stub_stages(monkeypatch, ingested_ty=TeamYear(team=254, year=YEAR, count=3))

    order: List[str] = []
    parquet_calls: List[Any] = []
    render_calls: List[Any] = []
    publish_calls: List[Any] = []
    rendered = {f"events/{YEAR}": b"x"}

    def fake_write_parquet(year, objs, teams, built=None):
        order.append("parquet")
        parquet_calls.append((year, objs, teams))

    def fake_render(year, objs, teams):
        order.append("render")
        render_calls.append((year, objs, teams))
        return rendered

    def fake_publish(year, blobs):
        order.append("publish")
        publish_calls.append((year, blobs))
        return "unchanged"

    monkeypatch.setattr(data_main, "write_parquet", fake_write_parquet)
    monkeypatch.setattr(data_main, "render_site_blobs", fake_render)
    monkeypatch.setattr(data_main, "publish_past_year", fake_publish)
    # The record files (tested in test_records_files.py) follow, outside the epoch.
    monkeypatch.setattr(
        data_main, "publish_records", lambda *a, **kw: order.append("records")
    )
    # And the Events order files (tested in test_events_order_files.py).
    monkeypatch.setattr(
        data_main, "publish_events_order", lambda *a, **kw: order.append("events_order")
    )
    teams = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999)]
    teams, objs = data_main.process_year(
        YEAR, False, False, True, teams, create_objs(YEAR), {}
    )

    assert order == ["parquet", "render", "publish", "records", "events_order"]
    assert parquet_calls[0][0] == YEAR and render_calls[0][0] == YEAR
    # Both emissions see the same post-EPA pipeline objects and teams.
    assert render_calls[0][1] is parquet_calls[0][1] is objs
    assert render_calls[0][2] is parquet_calls[0][2] is teams
    assert publish_calls == [(YEAR, rendered)]


def test_process_year_publishes_no_hist_blobs_for_live_trailing_year(
    monkeypatch, trailing_open
):
    """While the trailing window is open the trailing year is live: the
    past-year branch is never reached."""
    year = data_main.trailing.trailing_year()
    monkeypatch.setattr(data_main, "DISABLE_GCS", False)
    _stub_stages(monkeypatch)
    calls: List[str] = []
    monkeypatch.setattr(data_main, "write_parquet", lambda *a: calls.append("parquet"))
    monkeypatch.setattr(
        data_main, "publish_past_year", lambda *a: calls.append("publish")
    )
    # The live branch publishes through the manifest instead (tested in
    # tests/test_trailing_cycle.py).
    live: List[str] = []
    monkeypatch.setattr(
        data_main, "trailing_publish", lambda *a: live.append("trailing") or False
    )
    monkeypatch.setattr(data_main, "write_snapshot", lambda *a: live.append("snapshot"))
    monkeypatch.setattr(
        data_main, "publish_records", lambda *a, **kw: live.append("records")
    )
    monkeypatch.setattr(
        data_main, "publish_events_order", lambda *a, **kw: live.append("events_order")
    )
    assert data_main.trailing.is_live_year(year)

    teams = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999)]
    data_main.process_year(year, False, False, True, teams, create_objs(year), {})

    assert calls == []
    assert live == ["trailing", "records", "events_order", "snapshot"]


def test_dbless_prior_year_seeding_reads_backend(monkeypatch):
    """all_team_years=None seeds EPA from prior-year team_years via the
    backend read — DuckDB-over-Parquet (mocked here)."""
    monkeypatch.setattr(data_main, "DISABLE_GCS", True)
    _stub_stages(monkeypatch)

    requested_years: List[int] = []
    prior = TeamYear(team=254, year=YEAR - 1, count=12, norm_epa=1700.0)

    def fake_get_team_years(year=None, **kw):
        requested_years.append(year)
        return [prior] if year == YEAR - 1 else []

    monkeypatch.setattr(data_main, "get_team_years_db", fake_get_team_years)

    seeded: List[Any] = []

    def spy_epa(objs, all_team_years):
        seeded.append(all_team_years)
        return objs

    monkeypatch.setattr(data_main, "process_year_epa", spy_epa)

    teams = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999)]
    with failures.run("cycle-current", long=True) as run:
        data_main.process_year(YEAR, False, False, True, teams, create_objs(YEAR), None)

    assert requested_years == list(range(YEAR - 4, YEAR))
    assert seeded and seeded[0][YEAR - 1][254] is prior
    assert not run.failed


def test_a_seed_with_no_prior_year_data_is_a_failed_read(monkeypatch, failures_seen):
    """No prior-year team_years for an EPA seed: every team would regress to
    the rookie mean, so the cycle stops, its run recording the failed read
    (F1.7)."""
    monkeypatch.setattr(data_main, "DISABLE_GCS", True)
    _stub_stages(monkeypatch)
    monkeypatch.setattr(data_main, "get_team_years_db", lambda year=None, **kw: [])
    teams = [Team(team=254, name="The Cheesy Poofs", rookie_year=1999)]
    with pytest.raises(data_main.SeedMissing):
        with failures.run("cycle-current", long=True):
            data_main.process_year(YEAR, False, False, True, teams, create_objs(YEAR), None)
    assert ("cycle-current", "fail", "read-failed", str(YEAR)) in failures_seen


# ------------------------- reprocess_year (db-less) ---------------------------


def test_reprocess_year_dbless_chains_curr_year_re_render(monkeypatch):
    calls: List[Any] = []

    monkeypatch.setattr(
        data_main, "load_teams_tba", lambda cache=True: [Team(team=254, name="x")]
    )

    def fake_process_year(year_num, partial, tba_partial, cache, teams, objs, aty):
        calls.append(("process_year", year_num, partial, tba_partial, cache, aty))
        return teams, objs

    monkeypatch.setattr(data_main, "process_year", fake_process_year)
    monkeypatch.setattr(
        data_main,
        "update_curr_year",
        lambda partial, tba_partial: calls.append(
            ("update_curr_year", partial, tba_partial)
        ),
    )
    monkeypatch.setattr(
        data_main, "refresh_teams", lambda: calls.append(("refresh_teams",))
    )
    monkeypatch.setattr(
        data_main, "write_past_icons", lambda year, objs: calls.append(("icons", year))
    )

    data_main.reprocess_year(YEAR)

    assert calls == [
        ("process_year", YEAR, False, False, True, None),
        ("icons", YEAR),
        ("update_curr_year", False, False),
        ("refresh_teams",),
    ]


def test_reprocess_year_has_no_backfill_blobs_dependency():
    """The DB-reading backfill scripts are retired: reprocess_year must not
    reference them."""
    import inspect

    src = inspect.getsource(data_main.reprocess_year)
    assert "backfill_blobs" not in src
