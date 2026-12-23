"""The nightly pass (the design, "The nightly pass"; the details, "The nightly pass"): on
the answers the watcher froze, a result the watcher computed or published wrongly is
``watcher-differs`` and the watcher's resynchronisation repairs it; answers that changed
at TBA since are handed over as a change, with no failure."""

from datetime import timedelta

from src import failures
from src.watcher import grant as grant_mod
from src.watcher import nightly
from tests.watcher_harness import SEASON, Slice, differences


def test_same_inputs_difference_recorded_and_repaired(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    compute = w._compute

    def wrong(year, answers, teams, seed):
        teams, objs = compute(year, answers, teams, seed)
        match = objs[4]["2026arli_qm1"]
        match.red_score = (match.red_score or 0) + 7  # a result computed wrongly
        return teams, objs

    with sl.running(w):
        w._compute = wrong
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    with failures.run("watcher-nightly", long=True):
        result, _, _, _ = nightly.check(w.store, [SEASON], SEASON)
    assert f"row_store/matches/{SEASON}" in result.differs and "event/2026arli" in result.differs
    differs = {f[3] for f in failures_seen if f[:3] == ("watcher-nightly", "fail", "watcher-differs")}
    assert {f"row_store/matches/{SEASON}", "event/2026arli"} <= differs
    # The grant asks the watcher to resynchronise: it reads the records again and writes
    # every difference between its newest state and what was published.
    w._compute = compute
    with sl.running(w):
        w.resync()
        w.cycle()
        w.drain()
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    assert differences(mine_rows, theirs_rows) == [] and differences(mine_files, theirs_files) == []


def test_new_answers_handed_over_without_failure(monkeypatch, tmp_path, row_store, failures_seen):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    sl.move(1800)  # TBA has scored more matches since the freeze
    with failures.run("watcher-nightly", long=True):
        result, computed, teams, answers = nightly.check(w.store, [SEASON], SEASON)
        result.changed = nightly.new_answers(answers, [SEASON], int(sl.now.timestamp() * 1000))
        written = nightly.tables(w.store, computed, teams)
    assert result.differs == []
    assert "event/2026arli/matches" in result.changed
    assert all(p.startswith(("event/", "events/")) for p in result.changed)
    assert not [f for f in failures_seen if f[1] == "fail"]
    assert f"watcher/parquet/{SEASON}/matches.parquet" in written
    sent = []
    grant_mod.report_nightly(result.differs, result.changed, post=lambda path, body: (sent.append((path, body)), (200, {}))[1])
    assert sent == [("/nightly", {"differs": [], "changed": result.changed})]
