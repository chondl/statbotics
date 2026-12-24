"""Writes within the design's volume figures (the details, "What one score forces",
"Cost through the year", per publish): on the slice, each cycle's rows sent, files
written, Class A writes and TBA asks, against the figures for the scores it saw.

The figures are the whole season's (2,513 rows and 2,200 files for one score, 5,772 and
3,674 for 23, linear between, held beyond); the slice holds four events of it, so it must
come in under them. What this shows that no faster test can: the real row store protocol,
renderers and index together write no more than the design priced.

And a cycle's reads: the past seasons are read at the rebuild only (the details,
"Prepared files")."""

import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Set

from matchday.reference import INDEX_NAMES
from src.google import site_store
from tests.season_file_fixture import slice_embedded, slice_left_out  # noqa: F401 (fixtures)
from tests.watcher_harness import Slice

ROWS_ONE, ROWS_23 = 2_513, 5_772
FILES_ONE, FILES_23 = 2_200, 3_674
INDEX_AND_LIVE = 67  # Class A writes for the index and live copies, per publish


def figure(one: int, many: int, scores: int) -> float:
    k = min(max(scores, 1), 23)
    return one + (many - one) * (k - 1) / 22


def test_slice_writes_within_figures(monkeypatch, tmp_path, row_store):
    from src.watcher import answers as answers_mod

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    w = sl.watcher()
    cycles = []
    own = [0]
    get = answers_mod.get

    def counted(path, etag):
        own[0] += 1
        return get(path, etag)

    monkeypatch.setattr(answers_mod, "get", counted)
    with sl.running(w):
        w.rebuild()
        w.cycle()  # the first writes every difference from an empty start: not a publish
        w.drain()
        for _ in range(6):
            sl.move(300)
            asked, own_asked = len(sl.stand_in.asks), own[0]
            rows, written, files, class_a = w.rows.upserted, w.rows.rows_written, w.files.files_written, w.files.class_a
            figures = w.cycle()
            w.drain()
            cycles.append({
                "scores": figures["scores_seen"],
                "rows": w.rows.upserted - rows,
                "rows_written": w.rows.rows_written - written,
                "files": w.files.files_written - files,
                "class_a": w.files.class_a - class_a,
                "asks": len(sl.stand_in.asks) - asked,
                # Asks the season's ingest made itself (paths the watcher does not hold).
                "ingest_asks": len(sl.stand_in.asks) - asked - (own[0] - own_asked),
            })
    assert sum(c["scores"] for c in cycles) >= 2
    for c in cycles:
        if c["scores"] == 0:
            assert c["rows"] == 0, c  # nothing scored: no row sent (files follow the clock)
        assert c["rows"] <= figure(ROWS_ONE, ROWS_23, c["scores"]), c
        assert c["files"] <= figure(FILES_ONE, FILES_23, c["scores"]), c
        assert c["class_a"] <= c["files"] + 2 * INDEX_AND_LIVE, c
        # Two events play: the list, their matches and team lists, then rankings and
        # alliances of those that changed.
        assert c["asks"] <= 20, c
        # The rebuild asked every path the ingest reads (the offseason probes' among them),
        # so the ingest asks TBA nothing in a cycle.
        assert c["ingest_asks"] == 0, c


# The files every score may change, whatever it scored (the season-file design's forced set
# beside the event and team files): the season's lists, season parts and team figures parts,
# its season figures file and events list, team_to_events, the Noteworthy, Upcoming, home,
# record and Events order files, events/all, teams/all; and each one's live copy, and the
# index.
SEASON_WIDE = re.compile(
    r"^(live/)?(team_years/\d{4}|team_figures/\d{4}\.part=\d+$|season_figures/\d{4}$|events/(\d{4}|all)$"
    r"|team_to_events(/\d{4})?$|event_places/\d{4}$|noteworthy_matches/\d{4}$|upcoming_matches\.|home/|records/"
    r"|teams/all$)"
)
# The design's counts on the whole recorded season, files and writes: one score 45 and 64,
# 22 scores 337 and 384, linear between (the details, "Counts"). The slice holds four events
# of the season, so it must come in under them.
FILES_FORCED_ONE, FILES_FORCED_22 = 45, 337


def forced_set(prev: Any, objs: Any) -> Set[str]:
    """The event and team files a cycle's own changes make: each match whose result changed
    (a score, or a correction), its teams' files and the files of every event those teams
    play (each match there, and each team event, carries their ratings)."""
    before = prev[4]
    played = [
        m for k, m in objs[4].items()
        if k not in before or (m.status, m.red_score, m.blue_score) != (before[k].status, before[k].red_score, before[k].blue_score)
    ]
    teams = {t for m in played for t in m.get_red() + m.get_blue()}
    events = {m.event for m in played} | {te.event for te in objs[3].values() if te.team in teams}
    return {f"event/{e}" for e in events} | {f"team/{t}" for t in teams}


def test_score_writes_forced_set(slice_left_out, slice_embedded):
    """With the old fields left out, each cycle of the recorded slice rewrites only the files
    its own scores' data touches (the forced set) and the season-wide files every score
    changes, and no more than the design's count for its scores; with them embedded (as
    built) a score rewrites event and team files about unrelated events and teams. Read from
    the shared run (``tests/season_file_fixture.py``): what each cycle published against the
    cycle before."""
    scored = 0
    for run in (slice_left_out, slice_embedded):
        extra_all = set()
        for before, after in zip(run.cycles, run.cycles[1:]):
            # The index (its header, and each name it gives, `INDEX_NAMES` + the path) is not
            # one of the files: a changed file changes its name there too.
            changed = {p for p, d in after.watcher_files.items()
                       if before.watcher_files.get(p) != d and not p.startswith(INDEX_NAMES)}
            changed.discard(site_store.INDEX_KEY)
            prev, _ = before.season()
            objs, _ = after.season()
            forced = forced_set(prev, objs)
            own = {p for p in changed if not SEASON_WIDE.match(p)}
            extra = {p for p in own if p not in forced and p.removeprefix("live/") not in forced}
            extra_all |= extra
            if run.value == "left_out":
                scored += after.scores_seen
                assert extra == set(), (after.at, sorted(extra)[:20])
                # Counted as the design counts: each file written once, its live copy apart.
                files = len({p for p in changed if not p.startswith("live/")})
                k = min(max(after.scores_seen, 1), 22)
                assert files <= FILES_FORCED_ONE + (FILES_FORCED_22 - FILES_FORCED_ONE) * (k - 1) / 21, (after.at, files)
        if run.value == "embedded":
            assert any(p.startswith("event/") for p in extra_all) and any(p.startswith("team/") for p in extra_all)
    assert scored >= 2


# Files a cycle builds whatever changed, because they follow the clock: the four Upcoming
# files and the home listing (the home's live file carries the clock and is written every
# cycle). Beyond them a cycle may build a few files whose inputs moved and whose bytes did
# not (a match field no board shows moves the Noteworthy file's inputs): BUILT_SPARE.
BUILT_BY_CLOCK = 5
BUILT_SPARE = 3


def built_within_written(cycles: Any) -> None:
    for c in cycles:
        assert c.files_built <= c.files_written + BUILT_BY_CLOCK + BUILT_SPARE, (c.at, c.files_built, c.files_written)


def test_render_builds_only_what_it_writes(slice_left_out):
    """With the old fields left out (the rehearsal's layout, and production's after ship 3),
    each cycle of the recorded slice builds the files it writes and next to nothing more: a
    file is built only when the inputs it is built from changed, decided from the row
    store's input digests before it is built (``files.Changes``), never by building it and
    comparing bytes. Read from the shared run (``tests/season_file_fixture.py``)."""
    built_within_written(slice_left_out.cycles)
    assert sum(c.scores_seen for c in slice_left_out.cycles) >= 2


def test_week1_render_builds_only_what_it_writes(monkeypatch, tmp_path, row_store):
    """The slice's week-1 event (2026txbel on Sat 2026-03-07) under ``left_out``: each score
    moves the season's averages, so every team year and team event moves, and the event files
    of every team whose ratings moved are written; the team files and the rest are not, and
    are not built. What this shows that no faster test can: the real row plan's digests and
    the real renderers agree on what a week-1 score moves."""
    from src import settings

    monkeypatch.setattr(settings, "SEASON_WIDE_FIELDS", "left_out")
    sl = Slice(monkeypatch, tmp_path, row_store)
    sl.at(datetime(2026, 3, 7, 17, 0, tzinfo=timezone.utc))
    w = sl.watcher()
    built = [0]
    handed = w.files.changed

    def counted(out: Any) -> Any:
        built[0] += len(out.files)
        return handed(out)

    w.files.changed = counted
    cycles = []
    with sl.running(w):
        w.rebuild()
        w.cycle()  # the first writes every difference from an empty start
        w.drain()
        for _ in range(3):
            sl.move(1200)
            built[0], written = 0, w.files.files_written
            figures = w.cycle()
            w.drain()
            cycles.append(SimpleNamespace(at=sl.now, scores_seen=figures["scores_seen"], files_built=built[0],
                                          files_written=w.files.files_written - written))
    assert sum(c.scores_seen for c in cycles) >= 2
    built_within_written(cycles)


def test_render_does_not_read_past_seasons(monkeypatch, tmp_path, row_store):
    """The past seasons are read once, at the rebuild, from the private bucket's copy: no
    cycle reads the copy again, and nothing reads the pipeline's tables of every season's
    team years (the tick's render does, `storage.write_objs`). What this shows that no
    faster test can: the real cycle, team files rendered included, reaches neither."""
    import src.data.backend as data_backend
    import src.db_duckdb.main as duck
    from src.google import storage
    from src.watcher import past as past_mod, store

    sl = Slice(monkeypatch, tmp_path, row_store)
    start, _ = sl.day_window()
    sl.at(start + timedelta(hours=3))
    copy_reads, table_reads = [0], [0]
    read = store.read

    def counted_read(key):
        copy_reads[0] += key == past_mod.KEY
        return read(key)

    def table_read(*args, **kwargs):
        table_reads[0] += 1
        raise AssertionError("every season's team years read")

    monkeypatch.setattr(store, "read", counted_read)
    for module, name in ((storage, "get_team_years_db"), (data_backend, "get_team_years"), (duck, "get_team_years")):
        monkeypatch.setattr(module, name, table_read)
    w = sl.watcher()
    rendered = []
    changed = w.files.changed

    def seen(out):
        rendered.extend(out.files)
        return changed(out)

    w.files.changed = seen
    with sl.running(w):
        w.rebuild()
        assert copy_reads[0] == 1
        for _ in range(3):
            w.cycle()
            w.drain()
            sl.move(600)
    assert any(p.startswith("team/") for p in rendered)
    assert copy_reads[0] == 1 and table_reads[0] == 0
