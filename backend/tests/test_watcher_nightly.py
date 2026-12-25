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


def test_computed_right_never_written_is_found(monkeypatch, tmp_path, row_store, failures_seen):
    """A file the watcher computed right whose writes all failed differs from what is
    published (the site bucket), though its frozen digest is the nightly pass's own; a file
    the season no longer renders (an event TBA dropped, still named, as the tick's publish
    keeps it) is no difference."""
    from src.google import site_store

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    put = site_store.mirror_put

    def refusing(key, data, cache_control):
        if key.startswith("v2/event/2026arli."):
            raise site_store.MirrorWriteError(f"R2 put {key} failed")
        put(key, data, cache_control)

    monkeypatch.setattr(site_store, "mirror_put", refusing)
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.files.planned["event/2026gone"] = "0" * 12  # handed over once, no longer rendered
        w.freeze()
    with failures.run("watcher-nightly", long=True):
        result, _, _, _ = nightly.check(w.store, [SEASON], SEASON)
    # The failed event file held back its season's season figures file and event files from
    # the index (Choice 3: they are named together or not at all), so all of them differ.
    held = sorted(
        p for p in w.files.planned
        if (p.startswith("event/2026") or p == "season_figures/2026") and p != "event/2026gone"
    )
    assert "event/2026arli" in held and len(held) > 2
    assert result.differs == held


def test_team_list_change_found_at_night_reaches_the_cycle(monkeypatch, tmp_path, row_store, failures_seen):
    """The team fields the tick's full cycle publishes: each cycle runs ``post_process``
    and the prune over every season's team years (career figures, normalised EPA), and
    TBA's team list, which no cycle asks, is asked by the nightly pass; a change there is
    handed to the watcher, whose next cycle publishes it, equal to the tick's."""
    import json

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        w.cycle()
        w.drain()
        w.freeze()
    assert any(t.norm_epa is not None for t in w.teams)  # post_process, from 2025's team years
    page = json.loads(w.answers.held["teams/0"].raw)
    page[0] = {**page[0], "nickname": "Renamed at TBA"}
    sl.stand_in.posted["teams/0"] = json.dumps(page).encode()
    with failures.run("watcher-nightly", long=True):
        frozen = nightly.held_answers([nightly.read_frozen(w.store, SEASON)])
        changed = nightly.new_answers(frozen, [SEASON], int(sl.now.timestamp() * 1000))
    assert "teams/0" in changed
    with sl.running(w):
        w.changed_paths(changed)
        w.cycle()
        w.drain()
    renamed = [t for t in w.teams if t.name == "Renamed at TBA"]
    assert renamed
    mine_rows, mine_files = sl.published()
    theirs_rows, theirs_files = sl.tick_publish(w.answers, w.past)
    assert differences(mine_rows, theirs_rows) == [] and differences(mine_files, theirs_files) == []
    assert not [f for f in failures_seen if f[1] == "fail" and f[2] != "watcher-behind"]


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
    assert sent == [("/changed", {"paths": result.changed})]
