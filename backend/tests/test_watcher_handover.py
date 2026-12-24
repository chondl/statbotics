"""The order a cycle hands its work over in (`src/watcher/handover.py`): no row waits behind
the file render. The score's own rows are built and handed over first, then the playing
rows, then the start-only rows, each its own batch and so its own publish and commit, all
before the render begins; then the files, own first. In the small world of
`tests/watcher_fakes.py`, the clock moved by the test.
"""

from datetime import datetime, timezone

from src.google import storage
from src.watcher import handover, watcher as watcher_mod
from tests import watcher_fakes as wf

T0 = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc).timestamp()  # both events playing
LATE = 13  # a team listed at 2026bbb with no match yet


def _answers():
    answers = wf.two_events(week_a=1)
    answers["event/2026bbb/teams/simple"].append({"key": f"frc{LATE}"})
    return answers


def _score(answers, event, n, teams, score):
    answers[f"event/{event}/matches"][n - 1] = wf.match(event, n, teams, score)


def test_order_is_own_playing_start_only_then_render():
    steps = handover.order([2026])
    assert [(s.kind, s.groups) for s in steps] == [
        (handover.PLAN, ()),
        (handover.BUILD, ("own",)), (handover.HAND_ROWS, ("own",)),
        (handover.BUILD, ("playing",)), (handover.HAND_ROWS, ("playing",)),
        (handover.BUILD, ("start-only",)), (handover.HAND_ROWS, ("start-only",)),
        (handover.RENDER, ()), (handover.HAND_FILES, ("own",)), (handover.HAND_FILES, ("season",)),
    ]
    # Two live seasons: both planned, each group of both in one batch, then each rendered.
    two = handover.order([2025, 2026])
    assert [(s.kind, s.year) for s in two[:4]] == [
        (handover.PLAN, 2025), (handover.PLAN, 2026), (handover.BUILD, 2025), (handover.BUILD, 2026)
    ]
    assert [s.year for s in two if s.kind == handover.RENDER] == [2025, 2026]


def test_season_figures_file_and_team_figures_parts_are_own_files(monkeypatch):
    """A score's own files hold its season's season figures file (every live season: a
    score moves `year`, which the score's event page draws from it) and, for the current
    season, the team figures parts with the season lists and parts; so they are handed over
    in the own batch, with the event file, whatever `SEASON_WIDE_FIELDS` says."""
    wf.Clock(monkeypatch, T0)
    w, _ = wf.world(monkeypatch, _answers())
    with wf.running(w):
        w.rebuild()
        objs = w.objs[2026]
    _, current = watcher_mod.own_keys(2026, objs, {"2026aaa"})
    assert {"event/2026aaa", "season_figures/2026"} <= current
    assert set(storage.team_figures_paths(2026)) <= current
    _, trailing = watcher_mod.own_keys(2025, objs, {"2026aaa"})
    assert "season_figures/2025" in trailing


def test_rows_handed_over_by_group_and_committed_before_the_render(monkeypatch):
    clock = wf.Clock(monkeypatch, T0)
    answers = _answers()
    w, tba = wf.world(monkeypatch, answers)
    log = []
    build, render = w.rows.build, w.files.render

    def logged_build(plan, keys):
        log.append(("build", set(keys)))
        return build(plan, keys)

    def logged_render(year, prev, inputs):
        # Every row handed over can be written and committed before the render starts.
        w.rows_writer.drain()
        log.append(("render", dict(w.rows.written)))
        return render(year, prev, inputs)

    for writer in (w.rows_writer, w.files_writer):
        def submit(batch, writer=writer, original=writer.submit):
            log.append((writer.name, batch.step, set(batch.items)))
            original(batch)

        writer.submit = submit
    with wf.running(w):
        w.rebuild()
        w.cycle()
        _score(tba.answers, "2026bbb", 1, wf.B_TEAMS, 30)  # the B teams have played
        clock.move(30)
        w.cycle()
        w.drain()
        w.rows.build, w.files.render = logged_build, logged_render
        del log[:]
        batches_before = len(w.rows.batches)
        _score(tba.answers, "2026aaa", 1, wf.A_TEAMS, 40)
        clock.move(30)
        w.cycle()
        w.drain()
    own = {(2026, "matches", "2026aaa_qm1")} | {(2026, "team_years", f"{t}_2026") for t in wf.A_TEAMS}
    playing = {(2026, "team_years", f"{t}_2026") for t in wf.B_TEAMS}
    start_only = {(2026, "team_years", f"{LATE}_2026")}
    kinds = [entry[0] if entry[0] in ("build", "render") else entry[:2] for entry in log]
    assert kinds == [
        "build", ("rows", "own"), "build", ("rows", "season"), "build", ("rows", "season"),
        "render", ("files", "own"), ("files", "season"),
    ]
    assert own <= log[1][2] and log[3][2] == playing and log[5][2] == start_only
    assert own <= log[0][1] and playing <= log[2][1] and start_only <= log[4][1]
    assert not (log[0][1] & (playing | start_only))  # the rest is built after the own batch is handed over
    written_at_render = log[6][1]
    total = wf.season_total(w.objs[2026])
    assert all(written_at_render[k] == total for k in playing | start_only)
    assert written_at_render[(2026, "matches", "2026aaa_qm1")] == (40, 40)
    # One write, so one publish and one commit, per priority group.
    assert [b.step for b in w.rows.batches[batches_before:]] == ["own", "season", "season"]
