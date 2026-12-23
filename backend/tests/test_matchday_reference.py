"""The reference a watcher run is judged against (`matchday.reference`): the tick's own
whole-season publish of the final answers, its prepared files kept apart from the watcher's
and no row sent, then the watcher's files compared with it and the row store held to its
tables by the fill's check (the run's comparison).

What this shows that no faster test can: the job's real publish, the exclusions it shares
with the equivalence tests, and the fill's check agree with a real watcher's publish, so a
real run's rule 4 can pass, and a file or row the watcher got wrong fails it.
"""

from datetime import timedelta

from matchday import reference
from src.data import main as data_main
from src.google import site_store
from src.row_store import fill
from tests.watcher_harness import SEASON, Slice


def watcher_at_the_day_s_end(sl: Slice):
    _, end = sl.day_window()
    sl.at(end + timedelta(minutes=5))
    w = sl.watcher()
    with sl.running(w):
        w.rebuild()
        for _ in range(2):
            w.cycle()
            sl.move(30)
        w.drain()
    return w


def test_the_reference_equals_the_watcher_s_publish_and_shows_a_difference(monkeypatch, tmp_path, row_store,
                                                                         capsys):
    sl = Slice(monkeypatch, tmp_path, row_store)
    watcher_at_the_day_s_end(sl)
    site = site_store.FAKE
    rows_before = {t: dict(table) for t, table in row_store.stores["main"].rows.items()}
    monkeypatch.setattr(data_main, "publish_rows", data_main.publish_rows)
    fake, manifest, sent = reference.reference_publish()
    # The publish wrote nothing to the watcher's site bucket and sent no row.
    assert site_store.FAKE is fake and fake is not site
    assert {t: dict(table) for t, table in row_store.stores["main"].rows.items()} == rows_before
    assert sent and sent[-1][0] == SEASON
    theirs = reference.prepared(fake, manifest)
    mine = reference.watcher_published(site, SEASON)
    lines = reference.file_lines(SEASON, mine, theirs)
    assert lines == [f"prepared-files {SEASON} files={len(theirs)} differ=0 equal=yes"]
    # The row store, as the watcher wrote it, equals the reference's tables (the run's
    # comparison, the fill's check, reads the tables the publish wrote).
    assert fill.fill(SEASON, "main", True)
    out = capsys.readouterr().out
    assert f"row-store-fill {SEASON} matches " in out and "equal=no" not in out
    # One file of the watcher's changed: the lines name it.
    path = next(p for p in sorted(mine) if p.startswith("event/"))
    spoiled = dict(mine, **{path: "0" * 64})
    lines = reference.file_lines(SEASON, spoiled, theirs)
    assert lines == [f"prepared-files {SEASON} files={len(theirs)} differ=1 equal=no", f"prepared-files-differs {path}"]
