"""The server's filtered answer (R4.1, R4.4): read from the tables the
pipeline writes (DuckDB over Parquet), ranked by the match boards' one
definition. It shows what a test of ``match_boards`` alone cannot: that the
rows read with the rule fields alone rank as the whole rows do, and that the
route's ``records`` equal the record file built from the pipeline's
objects."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
import src.constants as constants
from records_data import event, match, objs
from src.db.models.event import EventORM
from src.db.models.match import MatchORM
from src.db_duckdb import main as duck
from src.google.parquet import serialize_table
from src.site import records_files as rf

Y = 2026


def _write(base, table, rows, orm):
    d = os.path.join(base, duck.PARQUET_PREFIX, str(Y))
    os.makedirs(d, exist_ok=True)
    Path(d, f"{table}.parquet").write_bytes(serialize_table(rows, orm))


@pytest.fixture
def season(tmp_path, monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    monkeypatch.setattr(rf, "default_start", lambda objs: -1.0)
    e1 = event(f"{Y}casj", Y, week=1, state="CA")
    e2 = event(f"{Y}miket", Y, week=2, state="MI", district="fim")
    off = event(f"{Y}off", Y, offseason=True)
    ms = []
    for i in range(40):
        e = (e1, e2, off)[i % 3]
        ms.append(match(f"m{i}", e.key, Y, [1, 2, 3], [4, 5, 6], (i * 37) % 200, (i * 53) % 190,
                        i, red_prob=((i * 7) % 100) / 100, elim=i % 4 == 0,
                        red_auto=i, blue_auto=40 - i, red_teleop=i % 9, blue_teleop=i % 5,
                        red_endgame=i % 3, blue_endgame=i % 7,
                        red_dq="1" if i == 5 else ""))
    base = str(tmp_path)
    _write(base, "events", [e1, e2, off], EventORM)
    _write(base, "matches", ms, MatchORM)
    monkeypatch.setattr(duck, "_sync", lambda: base)
    monkeypatch.setattr(duck, "_con", None)
    return objs(Y, [e1, e2, off], ms)


def test_the_filtered_answer_keeps_the_six_keys_and_adds_the_new_boards(season):
    res = TestClient(main.app).get(f"/v3/site/noteworthy_matches/{Y}")
    assert res.status_code == 200
    body = res.json()
    assert list(body) == [
        "high_score", "combined_score", "losing_score", "high_auto_score",
        "high_teleop_score", "high_endgame_score", "upsets", "blowouts", "closest_playoff",
        "records",
    ]
    whole = {m.key: m for m in season[4].values()}
    import json

    for board in body:
        if board == "records":
            continue
        assert body[board], board
        for row in body[board]:
            assert row == json.loads(json.dumps(whole[row["key"]].to_dict())), board


def test_the_filtered_answer_s_records_equal_the_record_file(season):
    body = TestClient(main.app).get(f"/v3/site/noteworthy_matches/{Y}").json()
    import json

    file = json.loads(json.dumps(rf.season_files(season, live=False)[f"records/{Y}/matches"]))
    assert body["records"] == file["boards"]


def test_filters_narrow_the_answer(season):
    client = TestClient(main.app)
    body = client.get(f"/v3/site/noteworthy_matches/{Y}?state=MI&elim=qual").json()
    assert body["high_score"] and {r["event"] for r in body["high_score"]} == {f"{Y}miket"}
    assert not any(r["elim"] for r in body["high_score"])
    # Closest playoff finishes ignore the comp level.
    assert all(r["elim"] for r in body["closest_playoff"])
    off = client.get(f"/v3/site/noteworthy_matches/{Y}?week=9").json()
    assert {r["event"] for r in off["records"]["high_score"]} == {f"{Y}off"}
    assert all(r["week"] == 9 for r in off["records"]["high_score"])


def test_no_second_definition_of_the_match_boards_remains():
    """R4.1: the SQL boards are gone from the DuckDB layer."""
    source = Path(duck.__file__).read_text()
    for name in (
        "get_noteworthy_matches", "_noteworthy_filters", "_joined_matches",
        "red_no_foul", "least(", "red_auto",
    ):
        assert name not in source, name
