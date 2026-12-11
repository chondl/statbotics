"""Cross-year reads accept seasons written before and after a column was
added (community round 1 rollout step 2)."""

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from src.db_duckdb.main import PARQUET_PREFIX, _source


def test_cross_year_read_unions_columns(tmp_path):
    old = tmp_path / PARQUET_PREFIX / "2019"
    new = tmp_path / PARQUET_PREFIX / "2027"
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    pq.write_table(pa.table({"key": ["2019casj"], "year": [2019]}), old / "events.parquet")
    pq.write_table(
        pa.table({"key": ["2027cafr"], "year": [2027], "timezone": ["America/Los_Angeles"]}),
        new / "events.parquet",
    )
    rows = duckdb.connect().execute(
        f"SELECT key, timezone FROM {_source(str(tmp_path), 'events')} ORDER BY key"
    ).fetchall()
    assert rows == [("2019casj", None), ("2027cafr", "America/Los_Angeles")]
