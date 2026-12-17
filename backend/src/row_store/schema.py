"""The row store's tables, made from the ORM classes (interfaces, section 3).

``python -m src.row_store.schema --write`` writes ``schema.json`` beside this file;
a test holds the file equal to ``schema_json()``. The API Worker reads the same file.

Each table: ``tablename`` (the ORM's, named in the API's 400 for an unknown metric),
``seasonal`` (false only for ``teams``, which holds the newest season's teams),
``columns`` (every ORM column with its kind, the names a ``metric`` may take),
``stored`` (the SQL columns besides ``rid``, ``k``, ``ord``, ``h`` and ``body``:
every column, except ``year``, whose 117 columns are ``year`` and one JSON column
``cols``), ``indexes`` (each on columns that never change after a row's insert).
``extra`` holds the matches table's columns for the two page exceptions.
"""

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.db_duckdb.schema import SPECS, columns

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.json"

TABLES: Tuple[str, ...] = ("team_years", "events", "team_events", "matches", "teams", "year")

INDEXES: Dict[str, List[List[str]]] = {
    "team_years": [["team", "ord"], ["year", "ord"], ["ord"]],
    "events": [["year", "ord"], ["ord"]],
    "team_events": [["team", "ord"], ["event", "ord"], ["year", "ord"], ["ord"]],
    "matches": [["event", "ord"], ["year", "ord"], ["ord"]],
    "teams": [["ord"]],
    "year": [["ord"]],
}

# The nine match boards, in src/site/records.py's MATCH_BOARDS order (a test holds it).
BOARDS: Tuple[str, ...] = (
    "high_score",
    "combined_score",
    "losing_score",
    "high_auto_score",
    "high_teleop_score",
    "high_endgame_score",
    "upsets",
    "blowouts",
    "closest_playoff",
)

EXTRA: Dict[str, List[List[str]]] = {
    "matches": [["order_key", "str"]]
    + [[f"nb_{board}", "float"] for board in BOARDS]
    + [["board_rows", "json"]],
}


def _table(name: str) -> Dict[str, Any]:
    _, orm = SPECS[name]
    cols = [[c, kind] for c, kind, _ in columns(orm)]
    stored = [["year", "int"], ["cols", "json"]] if name == "year" else cols
    return {
        "tablename": orm.__tablename__,
        "seasonal": name != "teams",
        "columns": cols,
        "stored": stored,
        "indexes": INDEXES[name],
    }


def columns_version(tables: Dict[str, Any], extra: Dict[str, List[List[str]]]) -> str:
    """The version of the row store's columns: the first 12 hex of SHA-256 over every
    table's stored columns and the extra ones. It changes exactly when a column is added,
    removed, renamed or changes its kind; each publish's opening carries it, and a row
    store holding another refuses the publish (interfaces, section 5)."""
    stored = {name: tables[name]["stored"] + extra.get(name, []) for name in sorted(tables)}
    text = json.dumps(stored, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def schema() -> Dict[str, Any]:
    tables = {name: _table(name) for name in TABLES}
    return {"schema": 1, "version": columns_version(tables, EXTRA), "tables": tables, "extra": EXTRA}


def version() -> str:
    """The checked-in schema.json's column version (what the API Worker is built with)."""
    return str(json.loads(SCHEMA_PATH.read_text())["version"])


def schema_json() -> str:
    return json.dumps(schema(), indent=1) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] != ["--write"]:
        print("usage: python -m src.row_store.schema --write")
        sys.exit(2)
    SCHEMA_PATH.write_text(schema_json())
    print(f"wrote {SCHEMA_PATH.name}")
