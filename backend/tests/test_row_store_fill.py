"""The fill (interfaces, section 6.5): it brings a row store to the pipeline tables,
season by season, from what the row store says it holds, with no budget."""

from pathlib import Path

import pytest
import requests

import src.google.storage as storage
from src import failures
from src.db_duckdb import main as duck
from src.google.parquet import build_parquet_uploads
from src.row_store import boards, fill
from src.row_store import client as rc
from src.row_store import record
from src.row_store import rows as rs
from src.row_store import send as sd
from src.row_store.schema import schema
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"
FIXTURE = Path(__file__).parent / "data" / "api_fixture"


@pytest.fixture
def tables_dir(tmp_path, monkeypatch):
    """Seasons 2019 and 2026 of the API fixture written as the pipeline writes them,
    2026 the newest with the teams."""
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    seasons = {2019: (rs.objs_from_tables(2019), []), 2026: (rs.objs_from_tables(2026), rs.teams_from_tables())}
    for year, (objs, teams) in seasons.items():
        for logical, data in build_parquet_uploads(year, objs, teams).items():
            path = tmp_path / logical
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)
    extra = [c for c, _ in schema()["extra"]["matches"]]
    monkeypatch.setattr(
        boards, "season_board_columns",
        lambda year, objs: {k: {c: (1.0 if c.startswith("nb_") else None) for c in extra} for k in objs[4]},
    )
    return tmp_path


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setenv("ROW_STORE_URL", URL)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0.05")
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "0.001")  # the fill takes none
    slept = []
    monkeypatch.setattr(rc, "_sleep", slept.append)
    fake = FakeRowStore(TOKEN)
    calls = []
    inner = fake.adapter()

    class Counting(type(inner)):
        def send(self, request, **kwargs):  # type: ignore[override]
            calls.append((request.method, request.path_url))
            return inner.send(request, **kwargs)

    def session():
        s = requests.Session()
        s.mount(URL, Counting())
        return s

    monkeypatch.setattr(rc, "new_session", session)
    fake.calls_seen = calls
    fake.slept = slept
    return fake


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    return bucket


def _seed(store, year, tables):
    """The row store as an earlier, broken fill left it: a stale row, an extra row and
    a missing row in each table."""
    client = rc.RowStoreClient(URL, TOKEN)
    n = client.begin("job-row-store-fill", sd.publish_meta())
    for table, rows in tables.items():
        keys = sorted(rows)
        if len(keys) < 3:  # every row stale
            client.rows(n, table, [rs.Row(k=r.k, ord=r.ord, cols=r.cols, h="0" * 16, body=r.body) for r in rows.values()], [])
            continue
        upserts = [rows[k] for k in keys[1:]]  # the first is missing
        stale = rows[keys[1]]
        upserts[0] = rs.Row(k=stale.k, ord=stale.ord, cols=stale.cols, h="0" * 16, body=stale.body)
        extra = rows[keys[-1]]
        upserts.append(rs.Row(k="zz-extra", ord=extra.ord, cols=extra.cols, h=extra.h, body=extra.body))
        client.rows(n, table, upserts, [])
    client.commit(n)


def test_the_fill_brings_a_row_store_holding_stale_extra_and_missing_rows_to_the_tables_writes_each_record_and_prints_one_equal_line_per_table(
    tables_dir, store, gcs, capsys, failures_seen
):
    objs = rs.objs_from_tables(2019)
    tables_2019 = rs.with_boards(2019, objs, rs.build_rows(2019, objs, None))
    _seed(store, 2019, tables_2019)
    capsys.readouterr()

    assert fill.main([]) == 0

    out = [line for line in capsys.readouterr().out.splitlines() if line.startswith("row-store-fill ")]
    want = [f"2019 {t}" for t in sd.TABLE_ORDER[:5]] + [f"2026 {t}" for t in sd.TABLE_ORDER]
    assert [" ".join(line.split()[1:3]) for line in out] == want
    assert all(line.endswith(" equal=yes") for line in out), out
    matches_2019 = next(line for line in out if line.startswith("row-store-fill 2019 matches "))
    assert f"upserts=2 deletes=1 count={len(tables_2019['matches'])} " in matches_2019
    # Every record is the row store's rows.
    held = store.stores["main"].rows
    assert record.read_record("main", "matches", 2019) == {k: r["h"] for k, r in held["matches"].items() if r["cols"]["year"] == 2019}
    assert record.read_record("main", "teams", None) == {k: r["h"] for k, r in held["teams"].items()}
    assert [s for s in failures_seen if s[1] in ("fail", "note")] == []
    # The run is the fill's own source; no budget held the sends.
    assert ("job-row-store-fill", "start", None, None) in failures_seen
    assert store.slept and all(s == 0.05 for s in store.slept)


def test_check_only_sends_nothing(tables_dir, store, gcs, capsys, failures_seen):
    objs = rs.objs_from_tables(2019)
    _seed(store, 2019, rs.with_boards(2019, objs, rs.build_rows(2019, objs, None)))
    store.calls_seen.clear()
    capsys.readouterr()
    assert fill.main(["--year", "2019", "--check-only"]) == 1
    assert [m for m, path in store.calls_seen if m == "POST"] == []
    out = [line for line in capsys.readouterr().out.splitlines() if line.startswith("row-store-fill ")]
    assert len(out) == 5 and all(line.endswith(" equal=no") for line in out)
    assert "upserts=2 deletes=1 " in out[-1]
    assert ("job-row-store-fill", "fail", "row-store-differs", "row_store/matches/2019") in failures_seen
    assert [k for k in gcs.objects if k.startswith("state/row_store")] == []


def test_the_fill_keeps_each_row_s_input_digest_so_a_publish_of_the_same_season_builds_nothing(
    tables_dir, store, gcs, monkeypatch, failures_seen
):
    assert fill.main(["--year", "2019"]) == 0
    monkeypatch.setenv("ROW_STORE_SEND_BUDGET_S", "15")
    # The fixture's board columns stand in for W2's; the check's sample builds real ones.
    monkeypatch.setenv("ROW_STORE_CHECK_SAMPLE", "0")
    built = []
    real = rs.build_some
    monkeypatch.setattr(rs, "build_some", lambda *a: built.append(a[1]) or real(*a))
    store.calls_seen.clear()
    with failures.run("job-reprocess", long=True, season=2019) as run:
        sd.publish_rows(2019, rs.objs_from_tables(2019), None)
    assert built == []
    assert [p for _, p in store.calls_seen if p.endswith("/rows")] == []
    assert not run.failed and run.figures["row_store_checked"] == 5


def test_the_fill_lets_go_of_each_season_that_is_not_live_once_filled(tables_dir, store, gcs):
    """As a publish of a season that is not live does (`send.publish_rows`): the process holds
    the live seasons and the teams alone, not every season the fill went through."""
    from src.google import state_objects

    assert fill.main(["--year", "2019"]) == 0
    assert [k for k in rs._DIGESTED if k[0] == 2019] == []
    assert [k for k in state_objects._held if "/2019/" in k] == []


def test_the_fill_runs_with_no_budget(tables_dir, store, gcs, monkeypatch):
    budgets = []
    real = sd.send_season

    def spy(*a, **k):
        budgets.append(k["budget_s"])
        return real(*a, **k)

    monkeypatch.setattr(sd, "send_season", spy)
    assert fill.main(["--year", "2026", "--store", "replay"]) == 0
    assert budgets == [None]
    assert set(store.stores["replay"].rows) == set(sd.TABLE_ORDER) and store.stores["main"].rows == {}
    assert record.read_record("replay", "events", 2026) and record.read_record("main", "events", 2026) == {}
