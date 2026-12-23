"""The season of a file the watcher wrote is the path grammar's (`year_path.year_from_path`,
the one copy of the rule): a trailing season's season figures file and team figures parts
are recorded under their own season in `written.jsonl` and in the frozen digests, never
under the current season's."""

import src.constants as constants
from src.watcher.writers import OWN, Batch, Outcome
from tests import watcher_fakes as wf


def test_a_trailing_season_s_new_files_are_recorded_under_their_season(monkeypatch):
    w, _ = wf.world(monkeypatch, wf.two_events())
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    written = {"season_figures/2026", "team_figures/2026.part=0", "event/2026aaa", "season_figures/2027",
               "team/254"}
    done = Outcome(batch=Batch(step=OWN, cycle=1, items={}), written=written, failed=set(), done_ms=5,
                   extra={"purged": None})
    w._take([], [done])
    by_year = {year: sorted(line["path"] for line in lines) for year, lines in w._written.items()}
    assert by_year == {
        2026: ["event/2026aaa", "season_figures/2026", "team_figures/2026.part=0"],
        2027: ["season_figures/2027", "team/254"],
    }
