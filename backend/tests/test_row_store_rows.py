"""The rows a publish sends (interfaces, sections 3 and 6.1): built from a run's
objects or from the pipeline tables the run wrote, they are the same rows; their order
key sorts as the server's order with no metric; their hash moves with any column or the
body."""

import json
from pathlib import Path

import pytest

from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS
from src.google.parquet import build_parquet_uploads
from src.row_store import boards
from src.row_store import rows as rs
from src.row_store.schema import schema

FIXTURE = Path(__file__).parent / "data" / "api_fixture"


@pytest.fixture
def fixture_tables(monkeypatch):
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    return str(FIXTURE)


def _write_tables(base: Path, year: int, objs, teams) -> None:
    for logical, data in build_parquet_uploads(year, objs, teams).items():
        path = base / logical
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def test_rows_built_from_a_run_s_objects_equal_rows_built_from_the_parquet_the_run_wrote(
    fixture_tables, tmp_path, monkeypatch
):
    # The run's objects: the 2026 season and the 2027 teams as the pipeline holds them
    # in memory (models read from the fixture), written as a run writes its tables.
    objs = rs.objs_from_tables(2026)
    teams = rs.teams_from_tables()
    _write_tables(tmp_path, 2026, objs, teams)
    from_objs = rs.build_rows(2026, objs, teams)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)
    from_tables = rs.rows_from_tables(2026)
    assert set(from_objs) == set(rs.SEASONAL) | {"teams"}
    for table in from_objs:
        assert from_objs[table] == from_tables[table], table
    assert len(from_objs["matches"]) == 476 and len(from_objs["teams"]) == 278


def test_ints_held_as_floats_or_bools_as_ints_in_memory_make_the_rows_parquet_makes(fixture_tables):
    objs = rs.objs_from_tables(2019)
    ty = next(iter(objs[1].values()))
    match = next(iter(objs[4].values()))
    ty.epa, match.elim = 50.0, True
    before = rs.build_rows(2019, objs, None)
    # In memory a float column may hold an int and a bool column an int; Parquet
    # stores them as their column's type, so the rows are unchanged.
    ty.epa, match.elim = 50, 1
    assert rs.build_rows(2019, objs, None) == before


def test_ord_sorts_as_the_server_s_order_with_no_metric(fixture_tables, tmp_path, monkeypatch):
    tables = {year: rs.rows_from_tables(year) for year in (2002, 2019, 2026)}
    for table in rs.SEASONAL:
        model, orm = SPECS[table]
        server = [m.pk() for m in duck._query(model, orm, duck._source(str(FIXTURE), table), [], [])]
        rows = [r for year in tables for r in tables[year][table].values()]
        assert [r.k for r in sorted(rows, key=lambda r: r.ord)] == server, table
    # The teams file as the pipeline writes it (sorted by its key as text). The
    # fixture's own teams file is not in that order: its cut did not keep the rows'
    # order (a parallel filter), so it is written again here.
    teams = rs.teams_from_tables()
    _write_tables(tmp_path, 2027, rs.objs_from_tables(2026), teams)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)
    server_teams = [t.pk() for t in duck.get_teams()]
    rows = rs.teams_rows(teams)
    assert [r.k for r in sorted(rows.values(), key=lambda r: r.ord)] == server_teams


def test_teams_rows_come_only_with_the_newest_season_s_teams(fixture_tables, tmp_path, monkeypatch):
    # The fixture's newest season is 2027 (its teams file alone).
    assert rs.newest_season() == 2027
    assert "teams" not in rs.rows_from_tables(2026)
    assert "teams" not in rs.rows_from_tables(2019)
    objs = rs.objs_from_tables(2026)
    assert "teams" not in rs.build_rows(2026, objs, None)
    teams_2027 = rs.teams_from_tables()
    # Written as the newest season's tables, 2026 then carries the teams.
    old = [t for t in teams_2027 if t.team < 1000]
    _write_tables(tmp_path, 2026, objs, old)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)
    assert sorted(rs.rows_from_tables(2026)["teams"]) == sorted(str(t.team) for t in old)


def test_each_row_holds_every_stored_column_in_its_stored_form(fixture_tables):
    sch = schema()
    tables = rs.rows_from_tables(2026)
    for table, rows in tables.items():
        names = [c for c, _ in sch["tables"][table]["stored"]]
        for row in rows.values():
            assert list(row.cols) == names, table
    year = next(iter(tables["year"].values()))
    assert year.k == "2026" and year.ord == "2026\t2026"
    inner = json.loads(year.cols["cols"])
    assert inner["score_mean"] is not None and "year" not in inner
    match = next(iter(tables["matches"].values()))
    assert match.cols["elim"] in (0, 1) and type(match.cols["elim"]) is int
    assert match.ord == f"2026\t{match.k}"
    assert isinstance(match.cols["status"], str)


def test_h_changes_with_any_column_or_the_body():
    cols = {"team": 254, "year": 2026, "epa": 50.5}
    h = rs.row_hash("2026\t254_2026", cols, '{"team":254}')
    assert len(h) == 16 and int(h, 16) >= 0
    assert rs.row_hash("2026\t254_2026", dict(cols), '{"team":254}') == h
    assert rs.row_hash("2026\t254_2026", {**cols, "epa": 50.6}, '{"team":254}') != h
    assert rs.row_hash("2026\t254_2026", {**cols, "extra": None}, '{"team":254}') != h
    assert rs.row_hash("2026\t254_2026", cols, '{"team":255}') != h
    assert rs.row_hash("2025\t254_2026", cols, '{"team":254}') != h
    # The interfaces' rule, spelt out.
    import hashlib

    c = json.dumps(cols, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    want = hashlib.sha256(("2026\t254_2026" + "\x1f" + c + "\x1f" + '{"team":254}').encode()).hexdigest()[:16]
    assert h == want


def test_with_boards_adds_the_extra_columns_to_matches_rows_and_remakes_their_hashes(
    fixture_tables, monkeypatch
):
    objs = rs.objs_from_tables(2026)
    tables = rs.build_rows(2026, objs, None)
    extra_names = [c for c, _ in schema()["extra"]["matches"]]

    def season_board_columns(year, given):
        assert year == 2026 and given is objs
        return {
            k: {name: (1.5 if name.startswith("nb_") else None) for name in extra_names}
            | {"order_key": f"o{k}", "board_rows": "{}"}
            for k in given[4]
        }

    monkeypatch.setattr(boards, "season_board_columns", season_board_columns)
    out = rs.with_boards(2026, objs, tables)
    for k, row in out["matches"].items():
        before = tables["matches"][k]
        assert list(row.cols) == list(before.cols) + extra_names
        assert row.cols["order_key"] == f"o{k}" and row.body == before.body
        assert row.h == rs.row_hash(row.ord, row.cols, row.body) != before.h
    for table in ("year", "events", "team_years", "team_events"):
        assert out[table] == tables[table]


def test_the_fixture_rows_are_the_publish_body_then_every_table_s_rows_in_the_protocol_s_order(
    fixture_tables, monkeypatch, tmp_path
):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_fixture_rows", Path(__file__).resolve().parents[1] / "scripts" / "make_fixture_rows.py"
    )
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)  # type: ignore[union-attr]
    extra = [c for c, _ in schema()["extra"]["matches"]]
    monkeypatch.setattr(
        boards, "season_board_columns", lambda year, objs: {k: {c: None for c in extra} for k in objs[4]}
    )
    out = tmp_path / "rows.jsonl"
    assert script.main(["--fixture", str(FIXTURE), "--out", str(out), "--batch-rows", "100"]) == 0
    # The script leaves the reads and the clock as it found them.
    assert duck._sync() == str(FIXTURE)
    assert script.trailing.trailing_window_open() is False  # pinned closed by the suite
    lines = [json.loads(line) for line in out.read_text().splitlines()]
    # The suite pins the trailing window closed, so the clock of the script's
    # `--now` reads it closed too here.
    assert lines[0] == {
        "source": "fixture", "curr_year": 2027, "upcoming_seasons": [2027],
        "breakdown_seasons": lines[0]["breakdown_seasons"], "probe_year": 2026,
    }
    assert 2019 in lines[0]["breakdown_seasons"] and 2027 not in lines[0]["breakdown_seasons"]
    tables = [line["table"] for line in lines[1:]]
    assert tables[:4] == ["year", "events", "team_years", "team_events"] and tables[-1] == "teams"
    counts = {}
    for line in lines[1:]:
        assert len(line["upserts"]) <= 100 and line["deletes"] == []
        counts[line["table"]] = counts.get(line["table"], 0) + len(line["upserts"])
    assert counts == {"year": 3, "events": 12, "team_years": 309, "team_events": 329, "matches": 694, "teams": 278}
    assert set(lines[-1]["upserts"][0]) == {"k", "ord", "cols", "h", "body"}


def test_with_boards_refuses_a_match_the_boards_left_out(fixture_tables, monkeypatch):
    objs = rs.objs_from_tables(2026)
    tables = rs.build_rows(2026, objs, None)
    monkeypatch.setattr(boards, "season_board_columns", lambda year, given: {})
    with pytest.raises(KeyError):
        rs.with_boards(2026, objs, tables)


def test_a_float_that_is_not_a_number_is_refused_rather_than_sent_as_json_no_parser_reads(
    fixture_tables,
):
    objs = rs.objs_from_tables(2019)
    ty = next(iter(objs[1].values()))
    ty.epa = float("nan")
    with pytest.raises(ValueError):
        rs.build_rows(2019, objs, None)
