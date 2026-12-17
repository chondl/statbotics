"""The row store's schema (the server-on-Cloudflare interfaces, section 3).

`backend/src/row_store/schema.json` is read by both the pipeline and the API Worker; it
must be exactly what `schema.py` makes from the ORM classes.
"""

import json

from src.db_duckdb.schema import SPECS, columns
from src.row_store import schema
from src.site.records import MATCH_BOARDS

# A table's own columns in SQLite: the row id, key, order key, row hash and stored answer.
OWN = ("rid", "k", "ord", "h", "body")
# Columns that never change for a row once inserted (an update then writes one row).
NEVER_CHANGE = {"k", "ord", "year", "team", "event"}


def test_schema_json_is_schema_py_s_output():
    assert schema.SCHEMA_PATH.read_text() == schema.schema_json()


def test_the_six_tables_hold_every_orm_column_under_its_own_name():
    doc = schema.schema()
    assert list(doc["tables"]) == ["team_years", "events", "team_events", "matches", "teams", "year"]
    for name, (_, orm) in SPECS.items():
        table = doc["tables"][name]
        assert table["tablename"] == orm.__tablename__
        assert table["columns"] == [[c, kind] for c, kind, _ in columns(orm)]
        assert table["seasonal"] is (name != "teams")


def test_year_stores_its_year_and_one_json_column_and_every_other_table_its_columns():
    tables = schema.schema()["tables"]
    assert tables["year"]["stored"] == [["year", "int"], ["cols", "json"]]
    for name in ("team_years", "events", "team_events", "matches", "teams"):
        assert tables[name]["stored"] == tables[name]["columns"]


def test_the_version_changes_exactly_when_a_stored_column_changes():
    # Phase 1 review, finding 7: each publish's opening carries the version, and a row
    # store built with another refuses it.
    doc = schema.schema()
    tables, extra = doc["tables"], doc["extra"]
    v = schema.columns_version(tables, extra)
    assert v == doc["version"] and len(v) == 12
    added = json.loads(json.dumps(tables))
    added["teams"]["stored"].append(["new_column", "str"])
    retyped = json.loads(json.dumps(tables))
    retyped["teams"]["stored"][0][1] = "str"
    assert schema.columns_version(added, extra) != v
    assert schema.columns_version(retyped, extra) != v
    assert schema.columns_version(tables, {"matches": extra["matches"][:-1]}) != v
    # The names a metric may take are not stored columns of the year table: no change.
    described = json.loads(json.dumps(tables))
    described["year"]["columns"].append(["described", "float"])
    assert schema.columns_version(described, extra) == v


def test_every_table_has_at_most_100_columns():
    doc = schema.schema()
    for name, table in doc["tables"].items():
        count = len(OWN) + len(table["stored"]) + len(doc["extra"].get(name, []))
        assert count <= 100, (name, count)


def test_every_index_is_on_columns_that_never_change_after_a_row_s_insert():
    for name, table in schema.schema()["tables"].items():
        assert table["indexes"], name
        for index in table["indexes"]:
            assert set(index) <= NEVER_CHANGE, (name, index)
            stored = {c for c, _ in table["stored"]} | {"k", "ord"}
            assert set(index) <= stored, (name, index)


def test_the_matches_extra_columns_name_every_board():
    extra = schema.schema()["extra"]
    assert list(extra) == ["matches"]
    assert extra["matches"] == (
        [["order_key", "str"]] + [[f"nb_{b}", "float"] for b in MATCH_BOARDS] + [["board_rows", "json"]]
    )
    orm_names = {c for c, _ in schema.schema()["tables"]["matches"]["columns"]}
    assert not {c for c, _ in extra["matches"]} & orm_names


def test_the_file_is_json_with_a_schema_number():
    assert json.loads(schema.SCHEMA_PATH.read_text())["schema"] == 1
