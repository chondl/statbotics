"""The watcher's rows and prepared files equal the tick's whole-season publish of the same
answers after every cycle (the plan's Verification; the details, "How it is proven",
"Contained tests").

Every test here runs many cycles in one process, as the watcher does, so state carried
from one computation of the season to the next (a module's cache, an object changed in
place, a default dictionary) shows as a difference. What these tests show that no faster
test can: the tick's real reader, rating code and renderers agree with the watcher's
ingest of its held answers, its writers' coalescing and its render-by-digest, cycle after
cycle.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

from src import failures
from src.db.models import Year
from src.models.epa.init import get_constants
from src.watcher import nightly
from src.watcher.answers import body_sha
from tests.season_file_fixture import SETTING_VALUES, slice_run  # noqa: F401 (a fixture)
from tests.watcher_harness import SEASON, Slice, differences, with_corrections


def assert_equal(sl: Slice, w, season: int = SEASON) -> None:
    w.drain()
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    # Every family of the tick's publish is in the comparison: a file the watcher never
    # writes would be a difference, not something unseen.
    families = {
        "teams/all", "events/all", f"events/{season}", "team_to_events", f"team_years/{season}",
        f"noteworthy_matches/{season}", "home/listing", "home/live", f"records/{season}/holders",
        f"team_to_events/{season}", f"event_places/{season}", "event/2026arli", f"events/{SEASON}",
        f"records/{SEASON}/holders", "upcoming_matches.limit=20.metric=predicted_time",
        f"season_figures/{season}", f"season_figures/{SEASON}", f"live/season_figures/{season}",
        f"team_figures/{season}.part=0", f"team_figures/{SEASON}.part=0",
    }
    assert families <= set(theirs_files)
    assert any(p.startswith("live/") for p in theirs_files) and any(p.startswith("team/") for p in theirs_files)
    assert {k.split("/")[0] for k in theirs_rows} == {"year", "events", "team_years", "team_events", "matches", "teams"}
    assert [(k, mine_rows.get(k), theirs_rows.get(k)) for k in differences(mine_rows, theirs_rows)] == []
    assert differences(mine_files, theirs_files) == []


@pytest.mark.parametrize("value", SETTING_VALUES)
def test_slice_every_cycle_equals_tick_publish(slice_run, value):
    """Through the day's busiest stretch with the stand-in's corrections on (half the
    scores first shown one point off, put right three minutes later), every cycle, under
    each value of ``SEASON_WIDE_FIELDS``: both writers call the same renderers and read the
    same setting (the shared run of ``tests/season_file_fixture.py``)."""
    run = slice_run(value)
    scores = 0
    for c in run.cycles:
        scores += c.scores_seen
        families = {
            "teams/all", "events/all", f"events/{SEASON}", "team_to_events", f"team_years/{SEASON}",
            f"noteworthy_matches/{SEASON}", "home/listing", "home/live", f"records/{SEASON}/holders",
            f"team_to_events/{SEASON}", f"event_places/{SEASON}", "event/2026arli",
            "upcoming_matches.limit=20.metric=predicted_time", f"season_figures/{SEASON}",
            f"live/season_figures/{SEASON}", f"team_figures/{SEASON}.part=0",
        }
        assert families <= set(c.tick_files)
        assert any(p.startswith("team/") for p in c.tick_files)
        assert {k.split("/")[0] for k in c.tick_rows} == {"year", "events", "team_years", "team_events", "matches", "teams"}
        assert [(k, c.watcher_rows.get(k), c.tick_rows.get(k)) for k in differences(c.watcher_rows, c.tick_rows)] == []
        assert differences(c.watcher_files, c.tick_files) == []
        # The setting took: the event files carry the old fields under `embedded` only.
        event = json.loads(c.watcher_bodies["event/2026arli"])
        assert ("year" in event) is (value == "embedded")
    assert scores >= 3


def test_across_a_night(monkeypatch, tmp_path, row_store, failures_seen):
    """The evening's last cycles, the freeze and the nightly pass on the same answers
    (which finds nothing to repair), then the next morning's cycles from the same process."""
    sl = Slice(monkeypatch, tmp_path, row_store, dist=with_corrections())
    _, end = sl.day_window()
    sl.at(end - timedelta(minutes=10))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        for _ in range(2):
            w.cycle()
            assert_equal(sl, w)
            sl.move(300)
        w.drain()
        w.freeze()
    sl.at(datetime(2026, 3, 22, 10, 0, tzinfo=timezone.utc))  # 03:00 PT
    with failures.run("watcher-nightly", long=True):
        result, _, _, _ = nightly.check(w.store, [SEASON], SEASON)
    assert result.differs == []
    sl.at(datetime(2026, 3, 22, 14, 0, tzinfo=timezone.utc))
    with sl.running(w):
        for _ in range(2):
            w.cycle()
            assert_equal(sl, w)
            sl.move(600)
    assert [f for f in failures_seen if f[2] == "watcher-differs"] == []


def test_live_trailing_season_every_cycle(monkeypatch, tmp_path, row_store):
    """The design's live seasons in December: the current season 2027 (no events yet)
    and 2026, the slice's season, trailing while its window is open (before Mon 2026-12-28
    00:00 PT). The slice's answers serve 2026; a correction to one of its events, handed
    to the watcher as the nightly pass hands a change, reaches the next cycle. Every cycle
    equals the tick's trailing full cycle followed by its current full cycle: both
    seasons' rows, every prepared file, the index (its trailing season and windows) and
    the live copies."""
    import json

    from src.data import trailing

    # The window by its own rule on the calendar clock (the suite pins it closed).
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(trailing._now(now)))
    sl = Slice(monkeypatch, tmp_path, row_store, season=SEASON + 1)
    start, _ = sl.day_window()
    recorded = start + timedelta(hours=3)
    december = datetime(2026, 12, 20, 18, 0, tzinfo=timezone.utc)
    sl.at(december)
    sl.shift_by = december - recorded
    for path in (f"events/{SEASON + 1}", f"districts/{SEASON + 1}"):
        sl.stand_in.posted[path] = b"[]"
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        assert w.years() == [SEASON, SEASON + 1]
        w.cycle()
        assert_equal(sl, w, SEASON + 1)
        path = "event/2026arli/matches"
        matches = json.loads(w.answers.held[path].raw)
        scored = next(m for m in matches if (m["alliances"]["red"]["score"] or -1) >= 0)
        scored["alliances"]["red"]["score"] += 1  # corrected at TBA since
        sl.stand_in.posted[path] = json.dumps(matches).encode()
        w.changed_paths({path: body_sha(sl.stand_in.posted[path])})
        sl.move(300)
        assert w.cycle()["changes"] >= 1
        assert_equal(sl, w, SEASON + 1)


def test_week1_scenario_every_cycle(monkeypatch, tmp_path, row_store):
    """The slice's week-1 event, 2026txbel (TBA's week 0, the pipeline's week 1, Sat
    2026-03-07: recorded, not re-dated), on its last day: each of its scores moves the
    season's averages, so every row and file changes; every cycle equals the tick's
    publish."""
    sl = Slice(monkeypatch, tmp_path, row_store)
    sl.at(datetime(2026, 3, 7, 17, 0, tzinfo=timezone.utc))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        assert w.objs[SEASON][2]["2026txbel"].week == 1
        seen = 0
        for _ in range(3):
            seen += w.cycle()["scores_seen"]
            assert_equal(sl, w)
            sl.move(1200)
    assert seen >= 2


def test_each_computation_rates_from_its_own_averages(monkeypatch):
    """The rating code caches `get_constants` by the season's ``Year``, as production's tick
    does on cph-staging. A ``Year`` compares by every field, so a new ``Year`` of the same
    season with other averages gets its own (each computation builds a new one); only the
    same object changed after it was cached gets the older ones back. The watcher's
    computation empties the cache before it rates, so its averages are its own and the
    cache holds one ``Year``, not one per cycle."""
    from src.watcher import season

    get_constants.cache_clear()
    first = Year(year=2026, score_mean=100.0, no_foul_mean=90.0, score_sd=30.0)
    assert get_constants(first) == (3, 90.0, 30.0)
    assert get_constants(Year(year=2026, score_mean=110.0, no_foul_mean=95.0, score_sd=31.0)) == (3, 95.0, 31.0)
    first.no_foul_mean = 99.0
    assert get_constants(first) == (3, 90.0, 30.0)  # the one case the cache answers from before
    now = first
    seen = []
    from contextlib import nullcontext

    monkeypatch.setattr(season, "serving", lambda answers: nullcontext())
    monkeypatch.setattr(season, "process_year_tba", lambda year, teams, objs, *a: ([], (now, {}, {}, {}, {}, {})))
    monkeypatch.setattr(season, "apply_locations", lambda objs, year: None)
    monkeypatch.setattr(season, "process_year_avg", lambda year, matches: year)
    monkeypatch.setattr(season, "process_year_wins", lambda objs: objs)
    monkeypatch.setattr(season, "process_year_epa", lambda objs, seed: seen.append(get_constants(objs[0])) or objs)
    season.compute_season(2026, season.Answers(), [], {})
    assert seen == [(3, 99.0, 30.0)] and get_constants.cache_info().currsize == 1
    get_constants.cache_clear()
