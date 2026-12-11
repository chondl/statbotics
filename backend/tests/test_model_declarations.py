"""Each model field is declared once. Python lets a class body bind a name
twice without a word, and the second line only looks like it defines the
column; the field list (the Parquet column order and the snapshot
fingerprint) keeps the first position."""

import ast
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "src" / "db" / "models"


def _duplicates(path: Path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        seen = set()
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                name = stmt.target.id
                if name in seen:
                    yield f"{path.name}: {node.name}.{name}"
                seen.add(name)


def test_no_model_field_is_declared_twice():
    found = [d for p in sorted(MODELS.glob("*.py")) for d in _duplicates(p)]
    assert found == []


def test_event_ca_half_keeps_its_column_position():
    # Removing the second declaration must not move the column: the snapshot
    # fingerprint is the ordered field list.
    import src.db.models  # noqa: F401
    from src.db.models.event import EventORM
    from src.db_duckdb.main import columns

    assert [c[0] for c in columns(EventORM)].index("ca_half") == 18
