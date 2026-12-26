"""A watcher that has run many cycles publishes what the tick's whole-season publish of the
same answers publishes, byte for byte, every file included (the season figures file and the
team figures parts among them), under each value of ``SEASON_WIDE_FIELDS``.

What it shows that no faster test can: state carried in one process across many computations
of the season (a module's cache, an object changed in place, a fit started from an earlier
result) would make a long-running watcher's files differ from a fresh computation's; the
nightly pass found ``season_figures/2026`` differing in the last bit of 11 normalised EPAs
after a watcher of the rehearsal (Sat 2026-12-26). The slice's four-cycle run
(``tests/season_file_fixture.py``) is too short to show such state, and the tick it is
compared with fitted no table of its own (``Slice.tick_publish`` now empties the tables kept).

The suite runs ``CYCLES`` cycles a minute apart through the recorded Saturday's busiest stretch
with the stand-in's corrections on, compared every ``EVERY`` cycles and at the last; the rig
command ``make watcher-long-run [LONG_RUN_CYCLES=400]`` runs the same test over that many cycles
(400, both values, 41 comparisons each: 131 s on an aarch64 Linux machine, Sat 2026-12-26).
"""

import os
from datetime import timedelta

import pytest

from src import settings
from tests.season_file_fixture import SETTING_VALUES
from tests.watcher_harness import SEASON, Slice, differences, with_corrections

CYCLES = int(os.environ.get("WATCHER_LONG_RUN_CYCLES", "40"))
EVERY = 10
GAP_S = 60


@pytest.mark.parametrize("value", SETTING_VALUES)
def test_a_long_running_watcher_publishes_the_tick_s_bytes(monkeypatch, tmp_path, row_store, value):
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", value, raising=value != "embedded")
    sl = Slice(monkeypatch, tmp_path, row_store, dist=with_corrections())
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    compared, scores = 0, 0
    with sl.running(w):
        w.rebuild()
        for n in range(1, CYCLES + 1):
            scores += w.cycle()["scores_seen"]
            if n % EVERY == 0 or n == CYCLES:
                w.drain()
                mine_rows, mine_files = sl.published()
                theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
                parts = [p for p in theirs_files if p.startswith(f"team_figures/{SEASON}.part=")]
                assert f"season_figures/{SEASON}" in theirs_files and len(parts) == 11
                assert differences(mine_files, theirs_files) == [], n
                assert [k for k in differences(mine_rows, theirs_rows)] == [], n
                compared += 1
            sl.move(GAP_S)
    assert compared == len([n for n in range(1, CYCLES + 1) if n % EVERY == 0 or n == CYCLES])
    assert scores >= 3
