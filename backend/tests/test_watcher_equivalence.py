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

from datetime import datetime, timedelta, timezone

from src import failures
from src.db.models import Year
from src.models.epa.init import get_constants
from src.watcher import nightly
from tests.watcher_harness import SEASON, Slice, differences, with_corrections


def assert_equal(sl: Slice, w) -> None:
    w.drain()
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    # Every family of the tick's publish is in the comparison: a file the watcher never
    # writes would be a difference, not something unseen.
    families = {
        "teams/all", "events/all", f"events/{SEASON}", "team_to_events", f"team_years/{SEASON}",
        f"noteworthy_matches/{SEASON}", "home/listing", "home/live", f"records/{SEASON}/holders",
        f"team_to_events/{SEASON}", f"event_places/{SEASON}", "event/2026arli",
        "upcoming_matches.limit=20.metric=predicted_time",
    }
    assert families <= set(theirs_files)
    assert any(p.startswith("live/") for p in theirs_files) and any(p.startswith("team/") for p in theirs_files)
    assert {k.split("/")[0] for k in theirs_rows} == {"year", "events", "team_years", "team_events", "matches", "teams"}
    assert [(k, mine_rows.get(k), theirs_rows.get(k)) for k in differences(mine_rows, theirs_rows)] == []
    assert differences(mine_files, theirs_files) == []


def test_slice_every_cycle_equals_tick_publish(monkeypatch, tmp_path, row_store):
    """Through the day's busiest stretch with the stand-in's corrections on (half the
    scores first shown one point off, put right three minutes later), every cycle."""
    sl = Slice(monkeypatch, tmp_path, row_store, dist=with_corrections())
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    scores = 0
    with sl.running(w):
        w.rebuild()
        for _ in range(4):
            figures = w.cycle()
            scores += figures["scores_seen"]
            assert_equal(sl, w)
            sl.move(600)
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
