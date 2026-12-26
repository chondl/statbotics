"""The rehearsal's row store and its records agree before the morning's first call.

The setup (`matchday.setup`) empties the rehearsal's buckets, the row store's last-sent
records and ledger among them, and copies the past seasons' tables; the row store itself kept
the previous run's rows. So the morning's first publishes sent the current season against an
absent record into a row store already holding it, and every check after a complete send
answered `row-store-differs` (four 500s in the short measurement of Fri 2026-12-25: team_events
count 11,951 against 10,641 expected, and the like). The fill, which reconciles a row store
with its own keys, runs only after the morning and only over seasons with tables; before the
morning the current season has none, so ordering it first could not empty those rows.

`matchday.row_store_empty`, run as the fill job between the setup and the morning, deletes from
the rehearsal's row store every row of each season that has no tables yet, and the teams, so
the store holds what the emptied records say: nothing of them.
"""

from pathlib import Path

import pytest
import requests

import src.constants as constants
import src.google.storage as storage
from matchday import row_store_empty
from src.db_duckdb import main as duck
from src.google.parquet import build_parquet_uploads
from src.row_store import boards
from src.row_store import client as rc
from src.row_store import rows as rs
from src.row_store import send as sd
from src.row_store.schema import schema
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"
FIXTURE = Path(__file__).parent / "data" / "api_fixture"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """After the setup: the past season 2019's tables copied, 2026's none yet; the row store
    holding the previous run's 2026 rows (with rows the new morning will not have) and teams,
    and 2019's rows; every record absent (the setup emptied the private bucket)."""
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    monkeypatch.setattr(constants, "CURR_YEAR", 2026)
    extra = [c for c, _ in schema()["extra"]["matches"]]
    monkeypatch.setattr(
        boards, "season_board_columns",
        lambda year, objs: {k: {c: (1.0 if c.startswith("nb_") else None) for c in extra} for k in objs[4]},
    )
    objs_2019 = rs.objs_from_tables(2019)
    objs_2026, teams = rs.objs_from_tables(2026), rs.teams_from_tables()
    for logical, data in build_parquet_uploads(2019, objs_2019, []).items():
        path = tmp_path / logical
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)

    monkeypatch.setenv("ROW_STORE_URL", URL)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "600")
    monkeypatch.setenv("CURRENT_SEASON", "2026")  # a rehearsal process
    monkeypatch.setattr(rc, "_sleep", lambda s: None)
    fake = FakeRowStore(TOKEN)
    monkeypatch.setattr(rc, "new_session", lambda: _mounted(fake))
    monkeypatch.setattr(storage, "_bucket", lambda: FakeBucket())

    client = rc.RowStoreClient(URL, TOKEN)
    n = client.begin("job-row-store-fill", sd.publish_meta())
    previous = {
        2019: rs.with_boards(2019, objs_2019, rs.build_rows(2019, objs_2019, None)),
        2026: rs.with_boards(2026, objs_2026, rs.build_rows(2026, objs_2026, teams)),
    }
    for year, tables in previous.items():
        for table, rows in tables.items():
            some = list(rows.values())
            old = some[-1]
            extra = rs.Row(k=f"zz-previous-run-{year}", ord=old.ord, cols=old.cols, h=old.h, body=old.body)
            client.rows(n, table, some + [extra], [])
    client.commit(n)
    return {"fake": fake, "objs_2026": objs_2026, "teams": teams, "previous_2019": previous[2019]}


def _mounted(fake):
    s = requests.Session()
    s.mount(URL, fake.adapter())
    return s


def _morning_publish(world):
    """The morning's first publish of the current season, as the tick's cycle sends it."""
    sd.publish_rows(2026, world["objs_2026"], world["teams"])


def test_without_the_step_the_morning_answers_row_store_differs(world, failures_seen):
    """The defect, as the measurement met it."""
    from src import failures

    with failures.run("cycle-current"):
        _morning_publish(world)
    assert any(f[1:3] == ("fail", "row-store-differs") for f in failures_seen)


def test_after_the_step_the_morning_finds_the_row_store_agreeing(world, failures_seen, capsys):
    from src import failures

    assert row_store_empty.main([]) == 0
    held = world["fake"].stores["main"].rows
    # The season with no tables and the teams are empty; the past season with tables is left
    # to the fill, which reconciles it after the morning.
    assert [k for k, r in held["matches"].items() if r["cols"]["year"] == 2026] == []
    assert held["teams"] == {}
    assert len([k for k, r in held["matches"].items() if r["cols"]["year"] == 2019]) == len(
        world["previous_2019"]["matches"]) + 1
    out = capsys.readouterr().out
    assert "row-store-empty 2026 matches deleted=" in out and "row-store-empty teams deleted=" in out
    with failures.run("cycle-current"):
        _morning_publish(world)
    assert [f for f in failures_seen if f[1:3] == ("fail", "row-store-differs")] == []


def test_it_refuses_outside_the_rehearsal(world, monkeypatch):
    for name in ("CURRENT_SEASON", "CLOCK_PLAN", "TBA_URL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit, match="rehearsal"):
        row_store_empty.main([])
    assert world["fake"].stores["main"].rows["teams"]


def test_it_refuses_a_current_season_with_tables(world, monkeypatch):
    """The current season's tables before the morning mean the setup did not run: nothing is
    deleted."""
    monkeypatch.setattr(row_store_empty, "_seasons_with_tables", lambda: [2019, 2026])
    with pytest.raises(SystemExit, match="2026"):
        row_store_empty.main([])
    assert world["fake"].stores["main"].rows["teams"]
