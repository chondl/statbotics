"""Season-file ship 3 under the watcher (the watcher-in-production design, "Season-file ship 3
under the watcher"): the writer switch may come before season-file ship 3 (the owner's
decision of Fri 2026-12-25), so a watcher of a release that writes the old fields embedded
hands the write right to a watcher of the release that leaves them out.

What this shows that no faster test can: the new release's first cycle, over the index, the
records and the files the old watcher left, writes exactly what the tick's own publish under
``left_out`` holds (every row and every prepared file, byte for byte), builds every row again
under the new release's code version and sends none of them (their bytes are unchanged), and
rewrites only the live season's event and team files, its season figures file and the files
that follow the clock (with the index and the live copies), which is what the page's rule
"prepared files change only by adding" allows at ship 3 and nothing more.
"""

from datetime import timedelta
from typing import List

from matchday.reference import INDEX_NAMES
from src import settings
from src.watcher.grant import Alone
from tests.watcher_harness import SEASON, Slice, differences

DATA_URL = "https://data.test"


class Purging(Alone):
    """The plain process's right, with every purge the watcher asks of the grant kept."""

    purges = True

    def __init__(self) -> None:
        super().__init__()
        self.urls: List[str] = []

    def purge(self, urls: List[str]) -> int:
        self.urls += urls
        return 200


def _clock_file(path: str) -> bool:
    """The files every cycle writes whatever TBA says (the home files and the Upcoming files)."""
    return path.startswith(("home/", "upcoming_matches."))


def test_ship_3_hands_over_from_an_embedded_watcher_to_one_that_leaves_the_old_fields_out(
    monkeypatch, tmp_path, row_store, failures_seen
):
    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    # Before season-file ship 3: production's watcher writes the old fields embedded.
    assert settings.season_wide_left_out() is False
    old = sl.watcher(grant=Purging(), data_url=DATA_URL)
    with sl.running(old):
        old.rebuild()
        old.cycle()
        old.drain()
    old_rows, old_files = sl.published()
    events = sorted(p for p in old_files if p.startswith(f"event/{SEASON}") and p.count("/") == 1)
    teams = sorted(p for p in old_files if p.startswith("team/") and p.count("/") == 1)
    assert len(events) >= 4 and len(teams) > 100

    # Season-file ship 3: the new release's watcher takes the right over (a hand-over: it
    # rebuilds, reads the index and the records the old one wrote, and cycles at the same
    # moment of the same answers).
    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    # A new release builds rows with another code version (`rows.inputs_version`: a digest of
    # `src`, which ship 3 changes): its first cycle builds every row again.
    from src.row_store import rows as row_code

    old_version = row_code.inputs_version()
    monkeypatch.setattr(row_code, "inputs_version", lambda: "5eaf11e03bed")
    sl.move(1)  # its journal's parts are named by the moment, as two real processes' are
    grant = Purging()
    new = sl.watcher(grant=grant, data_url=DATA_URL)
    assert row_code.inputs_version() != old_version
    rebuilt: List[int] = []
    plan = new.rows.plan

    def counted(year, objs, teams):
        p = plan(year, objs, teams)
        rebuilt.append(sum(len(tp.rebuild) for tp in p.tables.values()))
        return p

    new.rows.plan = counted
    seen_before = len(failures_seen)
    with sl.running(new):
        new.rebuild()
        new.cycle()
        new.drain()
    rows, files = sl.published()
    # No failure and no note of the hand-over's first cycle (a lost lease, a write failed, a
    # score behind: none is met).
    assert [f for f in failures_seen[seen_before:] if f[1] in ("fail", "note")] == []

    # Equal to the tick's own publish after ship 3, every row and every prepared file.
    tick_rows, tick_files = sl.tick_publish(new.answers, new.past)
    assert differences(rows, tick_rows) == []
    assert differences(files, tick_files) == []

    # The first cycle builds every row again under the new code version and sends none: a row's
    # body is built from the season's objects, never from files, so its hash is the one the row
    # store holds (the release's rebuild, which a release that changed a row's bytes would send).
    assert rows == old_rows and new.rows.rows_written == 0 and new.rows.upserted == 0
    assert sum(rebuilt) == len(old_rows) > 500
    # It rewrites every event file and every team file of the live season (each loses its old
    # fields) and the season figures file (its event digests follow the event files), with the
    # live copies of those that have one and the index's names of the versioned ones; the
    # clock's files are unchanged at the same moment; nothing else changes and nothing goes.
    assert files.keys() == old_files.keys()
    changed = differences(files, old_files).differ
    index = INDEX_NAMES.split("/")[0]  # the index's header (`manifest.bin`) and its names
    named = [p[len(INDEX_NAMES):] for p in changed if p.startswith(INDEX_NAMES)]
    live = [p[len("live/"):] for p in changed if p.startswith("live/")]
    rewritten = [p for p in changed if not p.startswith((index, "live/"))]
    figures = f"season_figures/{SEASON}"
    assert set(rewritten) == set(events) | set(teams) | {figures}
    assert set(live) <= set(events) | {figures} and figures in live
    assert set(named) == set(events) | {figures}
    # The writes and purges it costs (the design's figures for ship 3 under the watcher): each
    # file once, and the home files whose stamp moved with the clock; Class A writes those, the
    # index once per batch indexed and each live copy; purges the index's address and each
    # live copy's.
    assert len(rewritten) == len(events) + len(teams) + 1
    clock_written = new.files.files_written - len(rewritten)
    assert 0 <= clock_written <= sum(1 for p in files if _clock_file(p))
    live_urls = sorted(u for u in grant.urls if "/live/" in u)
    assert live_urls == sorted(f"{DATA_URL}/live/{p}.bin" for p in live)
    indexes = grant.urls.count(f"{DATA_URL}/manifest.bin")
    fixed_urls = [u for u in grant.urls if u != f"{DATA_URL}/manifest.bin" and "/live/" not in u]
    assert all(_clock_file(u[len(DATA_URL) + 1:]) for u in fixed_urls) and len(fixed_urls) == clock_written
    assert indexes >= 1 and len(grant.urls) == indexes + len(live_urls) + len(fixed_urls)
    assert new.files.class_a == new.files.files_written + indexes + len(live_urls)
