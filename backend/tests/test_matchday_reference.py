"""The reference a watcher run is judged against (`matchday.reference`): the tick's own
whole-season publish of the final answers, its prepared files kept apart from the watcher's
and no row sent, then the watcher's files compared with it and the row store held to its
tables by the fill's check (the run's comparison).

What the publish test shows that no faster test can: the job's real publish, the exclusions it
shares with the equivalence tests, and the fill's check agree with a real watcher's publish,
under the rehearsal's value of SEASON_WIDE_FIELDS, so a real run's rule 4 can pass, and a file
or row the watcher got wrong fails it. The other tests are the comparison's rules on small
inputs and the season figures check on the session's recorded slice runs.
"""

import json
import zlib
from datetime import timedelta

from matchday import reference
from src import settings
from src.data import main as data_main
from src.google import site_store
from src.row_store import fill
from tests.season_file_fixture import slice_embedded, slice_left_out  # noqa: F401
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
    # The rehearsal's value: the watcher and the reference both write the live season's files
    # without the old fields.
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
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
    lines, equal = reference.reference_lines(SEASON, mine, fake, manifest, sent)
    files = sum(1 for p in theirs if not p.startswith(reference.INDEX_NAMES))
    assert equal and lines[0] == f"prepared-files {SEASON} files={files} differ=0 equal=yes"
    assert lines[1].startswith(f"season-figures {SEASON} files=") and lines[1].endswith(" differ=0 equal=yes")
    assert len(lines) == 2
    # The publish left the old fields out of its event files, and its season figures file
    # was among those checked.
    event = next(p for p in sorted(manifest.blobs) if p.startswith(f"event/{SEASON}"))
    body = json.loads(zlib.decompress(fake.get(site_store.r2_key(manifest.blobs[event]))))
    assert "year" not in body and f"season_figures/{SEASON}" in manifest.blobs
    # The row store, as the watcher wrote it, equals the reference's tables (the run's
    # comparison, the fill's check, reads the tables the publish wrote).
    assert fill.fill(SEASON, "main", True)
    out = capsys.readouterr().out
    assert f"row-store-fill {SEASON} matches " in out and "equal=no" not in out
    # One file of the watcher's changed: the lines name it.
    path = next(p for p in sorted(mine) if p.startswith("event/"))
    spoiled = dict(mine, **{path: "0" * 64})
    held = reference.season_events(fake.get(site_store.r2_key(manifest.blobs[f"events/{SEASON}"])))
    lines = reference.file_lines(SEASON, spoiled, theirs, held)
    assert lines == [f"prepared-files {SEASON} files={files} differ=1 equal=no", f"prepared-files-differs {path}"]


# --- the comparison's rules ---------------------------------------------------------------------


HELD = {"2026mnbt", "2026mnmi"}
THEIRS = {"event/2026mnbt": "a1", "manifest.bin/blobs/event/2026mnbt": "k1", "manifest.bin": "h", "team/254": "t"}


def test_a_file_only_the_watcher_has_whose_event_left_the_season_is_named_not_counted():
    """The recorded case (2026mnbt2 dropped by the viability filter the day after its end): the
    watcher keeps its `event/{key}` file and its name in the index; the reference, from an
    empty store, has neither. Both are named under their own heading; the files are equal."""
    mine = dict(THEIRS, **{"event/2026mnbt2": "a2", "manifest.bin/blobs/event/2026mnbt2": "k2"})
    d = reference.differences(mine, THEIRS, HELD)
    assert d.equal and d.differ == []
    assert d.left_the_season == ["event/2026mnbt2", "manifest.bin/blobs/event/2026mnbt2"]
    assert reference.file_lines(2026, mine, THEIRS, HELD) == [
        "prepared-files 2026 files=3 differ=0 equal=yes",
        "prepared-files-left-the-season event/2026mnbt2",
        "prepared-files-left-the-season manifest.bin/blobs/event/2026mnbt2",
    ]


def test_any_other_file_only_the_watcher_has_still_differs():
    # An event the season still holds, a file of another family, a live copy, a team file.
    for path in ("event/2026mnmi", "team/9999", "live/event/2026mnbt2", "event/2026mnbt2/extra",
                 "manifest.bin/blobs/team/9999"):
        d = reference.differences(dict(THEIRS, **{path: "x"}), THEIRS, HELD)
        assert d.differ == [path] and d.left_the_season == [], path
    # A file the reference has and the watcher lacks, or one whose bytes differ, differs even
    # when its event is not held.
    gone = {"event/2026gone": "a"}
    assert reference.differences({}, gone, HELD).differ == ["event/2026gone"]
    assert reference.differences({"event/2026gone": "b"}, gone, HELD).differ == ["event/2026gone"]


def test_the_index_is_compared_name_by_name():
    fake = site_store.FakeMirror()
    fake.put("v2/event/2026a.abc.bin", zlib.compress(b"{}"), "x")
    index = {"schema": 2, "cycle": 7, "blobs": {"event/2026a": "v2/event/2026a.abc"}, "team_parts": {}}
    fake.put(site_store.INDEX_KEY, zlib.compress(json.dumps(index).encode()), "x")

    class Manifest:
        blobs = index["blobs"]

    got = reference.prepared(fake, Manifest)
    assert set(got) == {"event/2026a", "manifest.bin/blobs/event/2026a", "manifest.bin"}
    renamed = dict(index, cycle=8, blobs={"event/2026a": "v2/event/2026a.def"})
    fake.put(site_store.INDEX_KEY, zlib.compress(json.dumps(renamed).encode()), "x")
    again = reference.prepared(fake, Manifest)
    # The stamp `cycle` is no difference; a name is, on its own line.
    assert reference.differences(again, got, set()).differ == ["manifest.bin/blobs/event/2026a"]


# --- the season figures against the old fields ---------------------------------------------------


def _files(cycle):
    bodies = cycle.watcher_bodies
    return reference.season_figure_files(lambda n: zlib.compress(bodies[n]), bodies, SEASON)


def test_the_season_figures_give_the_old_fields_at_every_cycle_under_both_values(slice_embedded,  # noqa: F811
                                                                                 slice_left_out):  # noqa: F811
    for run in (slice_embedded, slice_left_out):
        for cycle in run.cycles:
            files = _files(cycle)
            objs, _ = cycle.season()
            assert sum(p.startswith("event/") for p in files) >= 3
            assert sum(p.startswith("team_figures/") for p in files) == 11
            assert reference.season_figure_differences(files, objs, SEASON) == [], (run.value, cycle.at)
            lines = reference.season_figure_lines(SEASON, files, objs)
            assert lines == [f"season-figures {SEASON} files={len(files)} differ=0 equal=yes"]
    # Under `left_out` the event files hold no old field: the check joined every value.
    left = _files(slice_left_out.cycles[-1])
    assert not any("year" in d for p, d in left.items() if p.startswith("event/"))


def test_a_season_figure_that_differs_is_named(slice_embedded, slice_left_out):  # noqa: F811
    cycle = slice_embedded.cycles[-1]
    objs, _ = cycle.season()
    figures = f"season_figures/{SEASON}"

    def spoiled(run_cycle, change):
        files = json.loads(json.dumps(_files(run_cycle)))
        change(files)
        return reference.season_figure_differences(files, run_cycle.season()[0], SEASON)

    # A table off by one point: every event file with a team event differs.
    def shift(files):
        files[figures]["norm_epa"]["norm"] = [v + 1 for v in files[figures]["norm_epa"]["norm"]]
    shifted = spoiled(cycle, shift)
    assert shifted and all(p.startswith("event/") for p in shifted)
    # The same under `left_out`, where no event file carries the old field to compare with.
    assert spoiled(slice_left_out.cycles[-1], shift)

    # The year of the figures file.
    def year(files):
        files[figures]["year"]["score_mean"] = -1
    assert figures in spoiled(cycle, year)

    # A part's row: the part, and under `embedded` the team file whose whole row disagrees.
    files = _files(cycle)
    part = next(p for p in sorted(files) if p.startswith("team_figures/") and files[p]["teams"])
    team = next(iter(files[part]["teams"]))

    def row(files):
        files[part]["teams"][team]["norm_epa"] = -5.0
    got = spoiled(cycle, row)
    assert part in got and (f"team/{team}" in got or f"team/{team}" not in files)
    # A missing figures file is named.
    assert reference.season_figure_differences({}, objs, SEASON) == [figures]
