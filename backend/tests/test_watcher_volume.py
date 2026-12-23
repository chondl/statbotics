"""Writes within the design's volume figures (the details, "What one score forces",
"Cost through the year", per publish): on the slice, each cycle's rows sent, files
written, Class A writes and TBA asks, against the figures for the scores it saw.

The figures are the whole season's (2,513 rows and 2,200 files for one score, 5,772 and
3,674 for 23, linear between, held beyond); the slice holds four events of it, so it must
come in under them. What this shows that no faster test can: the real row store protocol,
renderers and index together write no more than the design priced.

And a cycle's reads: the past seasons are read at the rebuild only (the details,
"Prepared files")."""

from datetime import timedelta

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
