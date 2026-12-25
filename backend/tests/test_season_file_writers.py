"""The writers of the season figures file and the team figures parts, and the setting
``SEASON_WIDE_FIELDS`` (the season-file design, "Writers" and "Steps to production and to
the rehearsal"; the plan's Unit 2).

- With ``embedded`` (production's value) every file the code before the build wrote keeps
  its bytes: production's first ship only adds files.
- Both families are written by the tick's current-season publish, the trailing publish and
  a past season's reprocess (the season figures file only, under the epoch), and the season
  figures file has a live copy for each live season.
- With ``left_out`` a live season's event and team files lose exactly the old fields, and
  the render gates render no event or team file for a season-wide change alone.
- Window close moves the season figures file under the year epoch in the index write that
  moves its event files, and the team figures parts leave the index with them.
"""

import json
import re
import zlib
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import src.constants as constants
import src.data.main as data_main
from src import settings
from src.google import site_store, storage
from src.google.publish import Manifest, content_hash
from src.google.year_path import effective_hist_epoch, year_from_path
from src.site import season_figures as sf
from src.site.event import _read_event
from src.site.team import _read_team
from src.watcher import files as files_mod
from matchday.reference import INDEX_NAMES
from tests.season_file_fixture import slice_embedded  # noqa: F401 (a fixture)
from tests.test_rollover_rehearsal import TEAMS, at, rig, run_current_cycle, season_source  # noqa: F401

BASE = json.loads((Path(__file__).parent / "data" / "season_file_base_digests.json").read_text())
NEW_FAMILY = re.compile(r"^(live/)?(season_figures/\d{4}$|team_figures/\d{4}\.part=\d+$)")


def test_embedded_files_are_base_bytes(slice_embedded):
    """At every cycle of the recorded slice, the tick's publish and the watcher's write every
    file the code before the build wrote (``cph-staging`` at ``341cbe3a``,
    ``scripts/make_season_file_base_digests.py``) byte for byte as it did, and add only the
    two families and the season figures file's live copy. The index differs only by naming
    them (its other names are the files compared here)."""
    assert [c.at.isoformat() for c in slice_embedded.cycles] == BASE["cycles"]
    for i, cycle in enumerate(slice_embedded.cycles):
        base = {p: d[i] for p, d in BASE["files"].items() if d[i] is not None}
        for files in (cycle.tick_files, cycle.watcher_files):
            differ = [p for p, d in base.items() if p != site_store.INDEX_KEY and files.get(p) != d]
            assert differ == [], (i, differ[:10])
            # `prepared` lists each name the index gives apart (`INDEX_NAMES` + the logical
            # path), which the base's digests, taken before it did, hold inside the index's:
            # each must name a file compared here, a table, or one of the two families.
            names = [p[len(INDEX_NAMES):] for p in set(files) - set(base) if p.startswith(INDEX_NAMES)]
            assert names and [p for p in names if p not in base and not p.startswith("parquet/")
                              and not NEW_FAMILY.match(p)] == [], (i, sorted(names)[:10])
            added = sorted(p for p in set(files) - set(base) if not p.startswith(INDEX_NAMES))
            assert added and [p for p in added if not NEW_FAMILY.match(p)] == [], (i, added[:10])
            assert f"live/season_figures/{cycle.at.year}" in added
            assert len([p for p in added if p.startswith("team_figures/")]) == 11


# --- the renderers under each value ------------------------------------------------------


def _event_parts(year):
    objs = season_source(year)
    event = objs[2][f"{year}casj"]
    tes = [te for te in objs[3].values() if te.event == event.key]
    matches = [m for m in objs[4].values() if m.event == event.key]
    return objs, event, matches, tes


def test_event_file_leaves_out_old_fields_of_live_seasons_only(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    for year, live in ((2026, True), (2025, False)):
        objs, event, matches, tes = _event_parts(year)
        whole = _read_event(objs[0], event, matches, tes)
        assert "year" in whole and all("norm" in te["epa"] for te in whole["team_events"])
        monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
        got = _read_event(objs[0], event, matches, tes)
        monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "embedded")
        assert got == (sf.event_file_left_out(whole) if live else whole), year
        assert ("year" in got) is not live


def test_team_file_rows_are_the_parts_rows_and_left_out_keeps_other_seasons(monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    team = deepcopy(TEAMS[0])
    years = [season_source(y)[1][f"{team.team}_{y}"] for y in (2024, 2025, 2026)]
    whole = _read_team(team, years)
    assert whole["team_years"] == [sf.team_year_row(ty) for ty in years]
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    got = _read_team(team, years)
    assert got == sf.team_file_left_out(whole, 2026)
    assert "norm_epa" not in got["team"] and got["team_years"][:2] == whole["team_years"][:2]
    assert got["team_years"][2] == {"year": 2026, "team": team.team, "ca_half": None}


def test_every_writer_builds_both_families(monkeypatch):
    """The current season's lists (tick and watcher) carry the 11 team figures parts; a
    live season's render (the trailing publish, the watcher's trailing season) carries the
    season figures file and the parts; a past season's render, under its year epoch, the
    season figures file alone."""
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    objs = season_source(2026)
    team_years = list(objs[1].values())
    lists = storage.season_lists(2026, objs[0], team_years, list(objs[2].values()), list(objs[3].values()))
    assert sorted(lists) == sorted(storage.season_list_paths(2026)) == sorted(files_mod.season_paths(2026))
    parts = sf.team_figures_parts(2026, team_years)
    assert {p: lists[p] for p in parts} == parts and len(parts) == 11
    for live in (True, False):
        got = storage.render_site_blobs(2025, season_source(2025), TEAMS, live=live)
        figures = json.loads(zlib.decompress(got["season_figures/2025"]))
        # A live season's names the digest of each event file rendered beside it (Choice 3);
        # a past season's none, so its bytes stay the fill's.
        digests = {p[len("event/"):]: content_hash(d) for p, d in got.items() if p.startswith("event/")}
        expected = sf.season_figures(season_source(2025), digests if live else None)
        assert figures == json.loads(json.dumps(expected))
        assert len([p for p in got if p.startswith("team_figures/2025.part=")]) == (11 if live else 0)


def test_each_live_season_s_season_figures_file_has_a_live_copy():
    blobs = {f"season_figures/{y}": f"v2/season_figures/{y}.{y}" for y in (2025, 2026, 2027)}
    # Current season 2027; 2026 trailing (its events listed as a live year's); 2025 past.
    got = site_store.desired_live_copies(blobs, {2026: []}, 2027, 0)
    assert got == {"season_figures/2027": blobs["season_figures/2027"], "season_figures/2026": blobs["season_figures/2026"]}
    assert site_store.desired_live_copies(blobs, {}, 2027, 0) == {"season_figures/2027": blobs["season_figures/2027"]}


# --- the render gates -------------------------------------------------------------------


def _changed_season_wide(objs):
    """``objs`` after a score elsewhere: the season object, every team year's ranks and
    percentiles, the teams' normalised EPA and every team event's normalised EPA move."""
    after = deepcopy(objs)
    after[0].score_mean = 123.0
    for ty in after[1].values():
        ty.total_epa_rank, ty.total_epa_percentile, ty.norm_epa = 7, 0.5, 1612.0
    for te in after[3].values():
        te.norm_epa = 1544.0
    return after


def _render(objs, prev, teams, prev_teams):
    from tests.test_watcher_render_gates import season_digests

    out = storage.Rendered(None)
    published = {f"event/{k}": "v" for k in objs[2]} | {f"team/{t.team}": "v" for t in teams}
    changes = files_mod.Changes(objs, season_digests(objs, teams), prev, season_digests(prev, prev_teams), teams, prev_teams)
    files_mod.render_current(2026, objs, teams, {}, changes, published, [], out)
    return sorted(p for p in out.files if p.startswith(("event/", "team/")))


def test_left_out_gate_renders_no_event_or_team_file_for_a_season_wide_change(monkeypatch):
    """The watcher's gate (``files.render_current``, the tick's rule of
    ``storage.event_inputs_changed`` and ``storage._team_render_set`` read from the input
    digests): under ``embedded``
    a season-wide change renders every event and team file, as built; under ``left_out``
    none, while a change of a file's own data (a team event's EPA, a team's record, a team
    year's California half) still renders it."""
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    prev = season_source(2026)
    objs = _changed_season_wide(prev)
    teams = deepcopy(TEAMS)
    moved = deepcopy(teams)
    for t in moved:
        t.norm_epa, t.norm_epa_recent = 1600.0, 1590.0
    every = sorted([f"event/{k}" for k in prev[2]] + [f"team/{t.team}" for t in teams])
    assert _render(objs, prev, moved, teams) == every
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    assert _render(objs, prev, moved, teams) == []
    objs[3]["254_2026casj"].unitless_epa = 1999.0
    moved[1].wins = 9
    objs[1]["6238_2026"].ca_half = "norcal"
    assert _render(objs, prev, moved, teams) == ["event/2026casj", "team/1678", "team/6238"]


def test_tick_gate_follows_the_setting(monkeypatch):
    """The tick's partial cycle uses the same two gates (``write_objs``)."""
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    prev = season_source(2026)
    objs = _changed_season_wide(prev)
    tes = [te for te in objs[3].values() if te.event == "2026casj"]
    prev_tes = [te for te in prev[3].values() if te.event == "2026casj"]
    args = (objs[2]["2026casj"], [], tes, prev[2]["2026casj"], [], prev_tes)
    curr_ty = {ty.team: ty for ty in objs[1].values()}
    orig_ty = {ty.team: ty for ty in prev[1].values()}
    by_num = {t.team: t for t in TEAMS}
    published = {f"team/{n}": "v" for n in by_num}
    assert storage.event_inputs_changed(*args) is True
    assert storage._team_render_set(curr_ty, orig_ty, by_num, by_num, published) == set(by_num)
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    assert storage.event_inputs_changed(*args) is False
    assert storage._team_render_set(curr_ty, orig_ty, by_num, by_num, published) == set()
    # A full rebuild (no baseline) renders every team under either value.
    assert storage._team_render_set(curr_ty, None, by_num, None, published) == set(by_num)


# --- window close -----------------------------------------------------------------------


def test_window_close_retires_both(rig, mirror, monkeypatch):
    """The trailing season 2026's season figures file is named by the index (with its live
    copy) and its 11 team figures parts too, until window close: then, in the index write
    that moves its event files under the year epoch, the season figures file moves there
    with them and the parts leave the index. No index pages read names one without the
    other."""
    bucket = rig
    at(monkeypatch, datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc), 2026)
    run_current_cycle()
    at(monkeypatch, datetime(2026, 11, 1, 18, 0, tzinfo=timezone.utc), 2027)
    run_current_cycle()
    assert data_main.update_trailing_year(full=True)["status"] == "success"
    run_current_cycle()

    def of_2026(blobs):
        return sorted(p for p in blobs if year_from_path(p) == 2026 and not p.startswith("parquet/"))

    before = Manifest.from_json(storage.read_manifest().to_json())
    named = of_2026(before.blobs)
    assert "season_figures/2026" in named and "event/2026casj" in named
    assert [p for p in named if p.startswith("team_figures/")] == sorted(storage.team_figures_paths(2026))
    assert "live/season_figures/2026.bin" in mirror.objects

    written = []
    publish_index = site_store.publish_index

    def seen(manifest, *args, **kwargs):
        written.append(of_2026(manifest.blobs))
        return publish_index(manifest, *args, **kwargs)

    monkeypatch.setattr(site_store, "publish_index", seen)
    at(monkeypatch, datetime(2027, 1, 5, 18, 0, tzinfo=timezone.utc), 2027)
    assert data_main.close_trailing_year()["status"] == "closed"
    # Each index written names the season's files all together or none of them.
    assert written and all(w in (named, []) for w in written), written
    after = storage.read_manifest()
    assert of_2026(after.blobs) == []
    epoch = effective_hist_epoch(after, 2026)
    for path in ("season_figures/2026", "event/2026casj"):
        assert f"hist/{epoch}/{path}" in bucket.objects, path
        assert f"hist/{epoch}/{path}.bin" in mirror.objects, path
    held = json.loads(zlib.decompress(bucket.objects[f"hist/{epoch}/season_figures/2026"]))
    assert held["year"]["year"] == 2026
    assert "live/season_figures/2026.bin" not in mirror.objects
