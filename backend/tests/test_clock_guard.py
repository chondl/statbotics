"""Every wall-clock read in `backend/src` is named (the match-day rehearsal's design, "Which
readings follow it").

A read of the wall clock is either a **calendar reading**, which goes through the calendar
clock (`src/clock.py`: `now()`, `now_ms()`, `naive()`), or a **duration**, which stays on the
wall clock and is listed here with its reason. This test walks `backend/src` by syntax tree
and finds every reference to `datetime.now`, `datetime.utcnow`, `datetime.today`,
`date.today` and `time.time`, called or not (an alias such as `_wall = time.time` is a read
too), and every reference to a function on `WALL_FUNCTIONS`, which return the wall time. Each
must be inside `src/clock.py` or on `DURATIONS`; a listed duration no longer found fails too,
so the list stays the code's.

A reading through a wall-time function is classified at its use, not at the function: the
settled check in `src/data/tba.py`, once through `failures.now`, is a calendar reading.
"""

import ast
from pathlib import Path
from typing import Dict, Iterator, Set, Tuple

BACKEND = Path(__file__).resolve().parent.parent
SRC = BACKEND / "src"

# Classes whose `now`, `utcnow`, `today` read the wall clock, and modules whose `time` does.
CLOCK_CLASSES = {"datetime": {"now", "utcnow", "today"}, "date": {"today"}}
CLOCK_MODULES = {"time": {"time"}}

# Functions that return the wall time: (defining file, function name).
WALL_FUNCTIONS: Set[Tuple[str, str]] = {
    ("src/failures/__init__.py", "now"),
    ("src/google/site_store.py", "_wall_ms"),
    ("src/clock.py", "wall_now"),
}

# (file, enclosing function or "<module>", what is read) -> why it is a duration.
_FAILURES = "src/failures/__init__.py"
_RECORD = ("the failure record's clock: when a failure was first and last seen, its "
           "visibility and RETAIN, and a source's lateness, all counted in wall time")
DURATIONS: Dict[Tuple[str, str, str], str] = {
    ("src/data/avatars.py", "update_live_icons", "datetime.now"):
        "the daily icon job's week between full fetches (a wait since the last one)",
    ("src/data/utils.py", "Timer.__init__", "datetime.now"): "a timer of how long a step took",
    ("src/data/utils.py", "Timer.print", "datetime.now"): "a timer of how long a step took",
    (_FAILURES, "now", "datetime.now"): "failures.now itself: " + _RECORD,
    (_FAILURES, "Run.__init__", "src.failures.now"): _RECORD,
    (_FAILURES, "Run._add", "src.failures.now"): _RECORD,
    (_FAILURES, "Run._standing", "src.failures.now"): _RECORD,
    (_FAILURES, "Run._write_end", "src.failures.now"): _RECORD,
    (_FAILURES, "Run.checkpoint", "src.failures.now"): _RECORD + " (the watcher's cycle, a long run's step)",
    ("src/watcher/__main__.py", "loop", "clock.wall_now"): "the watcher's run is one a UTC day of wall time",
    ("src/watcher/grant.py", "wall_ms", "clock.wall_now"):
        "how long the write right lasts (WATCHER_LEASE_S from its last renewal), as the grant counts it",
    ("src/watcher/watcher.py", "Watcher.cycle", "clock.wall_now"):
        "the cycle lines' daily ceiling, a UTC day of wall time",
    (_FAILURES, "change_seen", "src.failures.now"): _RECORD + " (a cycle is late from a change seen)",
    (_FAILURES, "public_record", "src.failures.now"): _RECORD,
    (_FAILURES, "record_note", "src.failures.now"): _RECORD,
    (_FAILURES, "verdict", "src.failures.now"): _RECORD,
    ("src/failures/route.py", "failure_check", "failures.now"): "the failure check's verdict: " + _RECORD,
    ("src/failures/sentry.py", "route_error", "failures.now"): "Sentry's daily caps, a UTC day of wall time",
    ("src/failures/sentry.py", "run_line", "failures.now"): "Sentry's daily caps, a UTC day of wall time",
    ("src/failures/api_lines.py", "<module>", "time.time"):
        "the API latency lines' wall clock `_wall`: summary intervals and daily caps",
    ("src/row_store/send.py", "<module>", "time.time"):
        "the row store's clock `_now`: the send budget and the owed-rows bounds",
    ("src/google/icons.py", "gc_sheets", "datetime.now"): "the icon sheets' 48-hour grace",
    ("src/google/site_store.py", "FakeMirror.copy", "datetime.now"):
        "the in-memory R2's object creation time, which the team parts' grace reads",
    ("src/google/site_store.py", "FakeMirror._put_once", "datetime.now"):
        "the in-memory R2's object creation time, which the team parts' grace reads",
    ("src/google/site_store.py", "_wall_ms", "clock.wall_now"):
        "the live copies' 15-minute bound (LIVE_BEHIND_MS); the live set reads the calendar",
    ("src/google/site_store.py", "live_copies_failed", "src.google.site_store._wall_ms"):
        "the live copies' 15-minute bound (LIVE_BEHIND_MS)",
    ("src/google/site_store.py", "sync_live_copies", "src.google.site_store._wall_ms"):
        "behind_since, from which the 15-minute bound counts",
    ("src/google/storage.py", "_now", "datetime.now"): "the blob collection's grace (BLOB_GRACE)",
    ("src/tba/cache.py", "_meta_persist_due", "datetime.now"): "the TBA cache's persist interval",
    ("src/tba/cache.py", "_now_iso", "datetime.now"): "the TBA cache's validation stamps, read for tier ages",
    ("src/tba/cache.py", "validated_within", "datetime.now"): "the TBA cache's tier ages",
    ("src/tba/evidence.py", "keep", "failures.now"): "the evidence's day key (when the answer was met)",
    ("src/utils/alru_cache.py", "alru_cache.decorator.in_cache", "datetime.now"): "an in-process cache's TTL",
    ("src/utils/alru_cache.py", "alru_cache.decorator.update_cache_and_return", "datetime.now"):
        "an in-process cache's TTL",
}


def _module_name(rel: str) -> str:
    """`src/failures/__init__.py` -> `src.failures`; `src/google/site_store.py` ->
    `src.google.site_store`."""
    parts = rel[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


class _Finder(ast.NodeVisitor):
    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.scope = ["<module>"]
        self.found: Set[Tuple[str, str, str]] = set()
        # Local names bound to a clock class, a clock module or a wall-time function's module.
        self.classes: Dict[str, str] = {}
        self.modules: Dict[str, str] = {}
        self.functions: Dict[str, str] = {}  # bare name -> "module.func"
        self.func_modules: Dict[str, Set[str]] = {}  # local module alias -> its wall functions
        for file, func in WALL_FUNCTIONS:
            if file == rel:
                self.functions[func] = f"{_module_name(file)}.{func}"

    def _record(self, what: str) -> None:
        self.found.add((self.rel, ".".join(self.scope[1:]) or "<module>", what))

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            local = a.asname or a.name.split(".")[0]
            if a.name in CLOCK_MODULES:
                self.modules[local] = a.name
            if a.name == "datetime":
                self.modules[local] = "datetime"
            for file, func in WALL_FUNCTIONS:
                if a.name == _module_name(file) and a.asname:
                    self.func_modules.setdefault(a.asname, set()).add(func)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for a in node.names:
            local = a.asname or a.name
            if mod == "datetime" and a.name in CLOCK_CLASSES:
                self.classes[local] = a.name
            if mod in CLOCK_MODULES and a.name in CLOCK_MODULES[mod]:
                self.functions[local] = f"{mod}.{a.name}"
            for file, func in WALL_FUNCTIONS:
                full = _module_name(file)
                if f"{mod}.{a.name}" == full:
                    self.func_modules.setdefault(local, set()).add(func)
                if mod == full and a.name == func:
                    self.functions[local] = f"{full}.{func}"

    def _scoped(self, node, name: str) -> None:
        self.scope.append(name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scoped(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scoped(node, node.name)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        base = node.value
        if isinstance(base, ast.Name):
            cls = self.classes.get(base.id)
            if cls and node.attr in CLOCK_CLASSES[cls]:
                self._record(f"{cls}.{node.attr}")
            mod = self.modules.get(base.id)
            if mod in CLOCK_MODULES and node.attr in CLOCK_MODULES[mod]:
                self._record(f"{mod}.{node.attr}")
            if node.attr in self.func_modules.get(base.id, set()):
                self._record(f"{base.id}.{node.attr}")
        elif (
            isinstance(base, ast.Attribute)
            and isinstance(base.value, ast.Name)
            and self.modules.get(base.value.id) == "datetime"
            and base.attr in CLOCK_CLASSES
            and node.attr in CLOCK_CLASSES[base.attr]
        ):
            self._record(f"{base.attr}.{node.attr}")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load) and node.id in self.functions:
            self._record(self.functions[node.id])


def wall_reads() -> Iterator[Tuple[str, str, str]]:
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(BACKEND).as_posix()
        if rel == "src/clock.py":
            continue
        finder = _Finder(rel)
        finder.visit(ast.parse(path.read_text(encoding="utf-8"), filename=rel))
        yield from sorted(finder.found)


def test_every_wall_clock_read_is_named():
    found = set(wall_reads())
    unnamed = sorted(found - set(DURATIONS))
    stale = sorted(set(DURATIONS) - found)
    assert unnamed == [], (
        "wall-clock reads in backend/src neither through src/clock.py nor on DURATIONS "
        "(a calendar reading goes through clock.now(), now_ms() or naive(); a duration is "
        "listed with its reason):\n" + "\n".join(f"  {s}" for s in unnamed)
    )
    assert stale == [], "DURATIONS entries no longer found:\n" + "\n".join(f"  {s}" for s in stale)


def test_the_guard_sees_each_form_of_read():
    def reads(source: str, rel: str = "src/x.py"):
        finder = _Finder(rel)
        finder.visit(ast.parse(source))
        return sorted(what for _, _, what in finder.found)

    assert reads("from datetime import datetime\ndef f():\n    return datetime.now()\n") == ["datetime.now"]
    assert reads("import datetime\nx = datetime.datetime.utcnow()\n") == ["datetime.utcnow"]
    assert reads("from datetime import date as d\nx = d.today()\n") == ["date.today"]
    assert reads("import time\n_wall = time.time\n") == ["time.time"]
    assert reads("from time import time\nx = time()\n") == ["time.time"]
    assert reads("from src import failures\nx = failures.now()\n") == ["failures.now"]
    assert reads("def now():\n    pass\nx = now()\n", "src/failures/__init__.py") == ["src.failures.now"]
    assert reads("from src import clock\nx = clock.wall_now()\ny = clock.now()\n") == ["clock.wall_now"]
    # Neither a parse nor a monotonic clock is a wall read.
    assert reads("import time\nfrom datetime import datetime\nx = time.monotonic()\n"
                 "y = datetime.fromisoformat('2026-01-01')\n") == []


def test_src_never_imports_matchday():
    """The rehearsal's code lives in backend/matchday and production never runs it."""
    importers = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            if any(n == "matchday" or n.startswith(("matchday.", "backend.matchday")) for n in names):
                importers.append(path.relative_to(BACKEND).as_posix())
    assert importers == []
