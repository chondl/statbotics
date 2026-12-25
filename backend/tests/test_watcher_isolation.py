"""Production unchanged and the rating code untouched (the design, "Running beside
production until the writer switch"; the plan's Verification): no module of the tick imports
the watcher, and no watcher module patches, wraps or subclasses the rating code; it calls
the tick's own steps."""

import ast
from pathlib import Path
from typing import List

BACKEND = Path(__file__).resolve().parents[1]
WATCHER = BACKEND / "src" / "watcher"
# The rating code: the steps the watcher calls and everything they rate with.
RATING = ("src.models", "src.data.epa", "src.data.avg", "src.data.wins", "src.data.tba", "src.data.playoffs", "src.data.match_order")


def _modules(root: Path) -> List[Path]:
    return sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def _imports(tree: ast.AST) -> List[str]:
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names += [f"{node.module}.{a.name}" for a in node.names]
    return names


def test_tick_imports_no_watcher():
    tick = [BACKEND / "main.py"] + [p for p in _modules(BACKEND / "src") if WATCHER not in p.parents]
    found = []
    for path in tick:
        for name in _imports(ast.parse(path.read_text(encoding="utf-8"))):
            if name == "src.watcher" or name.startswith("src.watcher."):
                found.append(f"{path.relative_to(BACKEND)}: {name}")
    assert found == []


def test_rating_code_untouched():
    """Every name a watcher module takes from the rating code is called, never assigned to,
    set on, or subclassed; and the watcher's one computation calls the tick's steps in the
    tick's order."""
    problems = []
    for path in _modules(WATCHER):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rating_names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith(RATING):
                rating_names |= {a.asname or a.name for a in node.names}
            if isinstance(node, ast.Import):
                rating_names |= {(a.asname or a.name).split(".")[0] for a in node.names if a.name.startswith(RATING)}
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    if isinstance(base, ast.Name) and base.id in rating_names:
                        problems.append(f"{path.name}: {node.name} subclasses {base.id}")
            targets = []
            if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in rating_names:
                    problems.append(f"{path.name}:{t.lineno} sets {t.value.id}.{t.attr}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr":
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Name) and first.id in rating_names:
                    problems.append(f"{path.name}:{node.lineno} setattr on {first.id}")
    assert problems == []
    source = (WATCHER / "season.py").read_text(encoding="utf-8")
    body = source.split("def compute_season", 1)[1]
    steps = ["process_year_tba(", "apply_locations(", "process_year_avg(", "process_year_wins(", "process_year_epa("]
    at = [body.index(s) for s in steps]
    assert at == sorted(at)
