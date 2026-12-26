"""2026's window close in every order of the clock, the adoption and the watcher's start (the
watcher-in-production design, "2026's window close in either order").

Which seasons are past has one source: the index. A season the index still names as trailing
(`trailing_year`) is never copied into the past seasons' copy, whatever the clock says, so a
watcher started over it computes the season as live, its `GET /ready` names it, and the grant
owes its close (`watcher-starter/src/past.ts` `closeOwedByWatcher`, held to the same
contract answers). After the close's result is installed, the past copy holds the season and
a later watcher names it no more: the season is closed once.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

import src.constants as constants
from src import clock, failures
from src.data import main as data_main
from src.google import storage
from src.google.publish import Manifest
from src.watcher import server
from src.watcher import seed_copy
from src.watcher.past import Past, live_years
from tests import writer_fakes
from tests.test_watcher_adopt import run_adopt
from tests.test_watcher_contract import GRANT, _Calls
from tests.test_watcher_past_run import CLOSED, CURR, DECEMBER, _index, _run, _season_entries
from tests.watcher_harness import SEASON, Slice

BEFORE = datetime(2026, 12, 28, 7, 59, tzinfo=timezone.utc)  # Sun 12-27 23:59 PT
AFTER = datetime(2026, 12, 28, 8, 1, tzinfo=timezone.utc)  # Mon 12-28 00:01 PT
WINDOW_CLOSE = GRANT["window_close"]


def test_past_seasons_are_the_index_s_not_the_clock_s(monkeypatch):
    """The probe of the review of pull request 206, as a test: at a moment before the close
    instant and at one after it, an index naming 2026 as trailing leaves 2026 out of the past
    seasons, and a watcher over that copy computes it; an index naming none puts it in."""
    from src.data import trailing

    # The window by its own rule on the calendar clock (the suite pins it closed).
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(trailing._now(now)))
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    for when in (BEFORE, AFTER):
        monkeypatch.setattr(clock, "_wall_s", lambda when=when: when.timestamp())
        unretired = seed_copy.past_seasons(Manifest(trailing_year=2026))
        retired = seed_copy.past_seasons(Manifest(trailing_year=None))
        assert unretired == list(range(2002, 2026)), when
        assert retired == list(range(2002, 2027)), when
        assert live_years(2027, Past({y: {} for y in unretired})) == [2026, 2027], when
        assert live_years(2027, Past({y: {} for y in retired})) == ([2026, 2027] if when < AFTER else [2027])


def _tick_in_december(monkeypatch, tmp_path, row_store) -> Slice:
    """The tick's trailing and current full cycles in December (2026 trailing, its window
    open), into Google's storage and the site bucket, as production's tick has run."""
    from src.data import trailing

    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(trailing._now(now)))
    sl = Slice(monkeypatch, tmp_path, row_store, season=CURR)
    start, _ = sl.day_window()
    sl.at(DECEMBER)
    sl.shift_by = DECEMBER - (start + timedelta(hours=3))
    for path in (f"events/{CURR}", f"districts/{CURR}"):
        sl.stand_in.posted[path] = b"[]"
    monkeypatch.setenv("ROW_STORE_RECORDS", "google")
    for _ in range(2):
        with failures.run("cycle-trailing", long=True):
            data_main._update_trailing_year_held(True)
        with failures.run("cycle-current", long=True):
            data_main._update_curr_year_held(False, False)
    monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
    return sl


def _ready(w):
    return server.answer(w, _Calls(), "GET", "/ready", b"")


@pytest.mark.row_store_step
def test_an_adoption_after_the_close_instant_over_an_unretired_index_closes_the_season_once(
    monkeypatch, tmp_path, row_store, capsys
):
    """The straddle: the scheduler paused before the tick ran its close, the adoption after
    the close instant. The adopted index still names 2026; the adoption leaves it out of the
    past copy, so the watcher computes it and `GET /ready` says so (the contract's answer the
    grant reads to owe the close). The close's result installed, the index retires 2026 and
    the next watcher names only 2027: no second close is owed."""
    sl = _tick_in_december(monkeypatch, tmp_path, row_store)
    assert storage.read_manifest().trailing_year == SEASON
    sl.shift_by += CLOSED - sl.now
    sl.at(CLOSED)  # the tick is paused: it never runs its close
    writer_fakes.seed_record("switching", "drained")
    code, _ = run_adopt(capsys)
    assert code == 0
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        assert w.years() == [SEASON, CURR]
        assert _ready(w) == (200, WINDOW_CLOSE["ready_unretired"])
        assert _index()["trailing_year"] == SEASON
        w.past_result(_run(close=True))
        w.cycle()
        w.drain()
    index = _index()
    assert index["trailing_year"] is None and _season_entries(index, SEASON) == []
    fresh = sl.watcher()
    with sl.running(fresh):
        fresh.rebuild()
        assert fresh.years() == [CURR]
        assert _ready(fresh) == (200, WINDOW_CLOSE["ready_retired"])

    # The way back after it (finding L4): the return job brings the watcher's retirement of
    # 2026 into Google's index, so the tick, resumed, has no close left to run (its gate's
    # rule, `close_needed`) and does not close the season a second time.
    from src.watcher import return_to_tick

    writer_fakes.seed_record("returning", "starter-removed")
    with failures.run(return_to_tick.SOURCE, long=True):
        return_to_tick.return_to_tick()
    google = storage.read_manifest()
    assert google.trailing_year is None and google.trailing_windows == {}
    assert not data_main.close_needed(google, SEASON)  # no trailing year, no 2026 entry but tables
    assert google.hist_epochs.get(str(SEASON)) == index["hist_epochs"].get(str(SEASON))
    assert google.chain_pending


def test_the_contract_s_window_close_answers_are_the_watcher_s_shape():
    assert WINDOW_CLOSE["current_season"] == CURR
    assert WINDOW_CLOSE["ready_unretired"] == {"ready": True, "live_years": [SEASON, CURR]}
    assert WINDOW_CLOSE["ready_retired"] == {"ready": True, "live_years": [CURR]}
    assert json.loads(json.dumps(WINDOW_CLOSE))["at"] == "2026-12-28T09:00:00Z"
