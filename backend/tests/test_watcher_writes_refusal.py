"""Every writing entry point of the server refuses while the watcher writes production's data
(the watcher-in-production plan, unit 1; the design details, "One writer";
``tests/data/watcher_writes_contract.json``).

Entry points are not taken from a hand list. The walk builds a call graph of ``backend/src``
and ``backend/main.py`` from their syntax trees, starts at every route the server's app serves
and at every Cloud Run job's entry the deploy Makefile runs (``--args`` with ``-m src.…`` or a
``-c`` driver), and finds each one from which a store write function of the contract
(``store_writers``) can be reached. Each such entry must call
``settings.refuse_when_watcher_writes`` as its first statement, before any lock or store call.
The graph over-approximates on purpose: a name that resolves to a function counts as a call
wherever it appears (a function handed to a background task or a lambda included), and a
method of a store writer's class counts wherever its name is called on any object. What it
cannot see (a call through a registry or a value computed at run time) is left to review.

The other tests drive the entries themselves: each route of the contract answers 409 with the
contract's body under ``WATCHER_RUNS=starter`` and writes nothing; under ``none`` each calls the
refusal with its own entry name and goes on; each job entry raises ``WatcherWrites`` before it
reads or writes anything."""

import ast
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pytest

from src import settings

BACKEND = Path(__file__).resolve().parent.parent
MAKEFILE = BACKEND.parent / "docs" / "superpowers" / "rig" / "deploy" / "Makefile"
# The writer switch starts the adoption and the return job as Cloud Run jobs of its own.
WRITER_SWITCH = MAKEFILE.parent / "writer_switch.py"
CONTRACT = json.loads((Path(__file__).parent / "data" / "watcher_writes_contract.json").read_text())
REFUSAL = "src.settings:refuse_when_watcher_writes"


# --- the call graph ------------------------------------------------------------------------


def _module_name(path: Path) -> str:
    rel = path.relative_to(BACKEND).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


class _Module:
    def __init__(self, name: str, path: Path) -> None:
        self.name = name
        self.is_package = path.name == "__init__.py"
        self.tree = ast.parse(path.read_text(), str(path))
        # local name -> ("module", dotted) or ("symbol", "module:name")
        self.imports: Dict[str, Tuple[str, str]] = {}
        # "Name" or "Class.method" -> the function's node
        self.functions: Dict[str, ast.AST] = {}
        self.classes: Dict[str, ast.ClassDef] = {}


class CallGraph:
    """Functions of backend/src and backend/main.py as ``module:qualname``, and for each the
    functions it may call."""

    def __init__(self) -> None:
        paths = [p for p in (BACKEND / "src").rglob("*.py")] + [BACKEND / "main.py"]
        self.modules: Dict[str, _Module] = {}
        for p in paths:
            m = _Module(_module_name(p), p)
            self.modules[m.name] = m
        for m in self.modules.values():
            self._index(m)
        # method name -> the store writers that are methods of that name
        self.writer_methods: Dict[str, Set[str]] = defaultdict(set)
        for w in CONTRACT["store_writers"]:
            qual = w.partition(":")[2]
            if "." in qual:
                self.writer_methods[qual.rpartition(".")[2]].add(w)
        self.edges: Dict[str, Set[str]] = {}
        for m in self.modules.values():
            for qual, node in m.functions.items():
                self.edges[f"{m.name}:{qual}"] = self._calls(m, qual, node)

    # indexing

    def _index(self, m: _Module) -> None:
        for node in m.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                m.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                m.classes[node.name] = node
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        m.functions[f"{node.name}.{item.name}"] = item
        for node in ast.walk(m.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname:
                        m.imports[a.asname] = ("module", a.name)
                    else:
                        top = a.name.split(".")[0]
                        m.imports.setdefault(top, ("module", top))
            elif isinstance(node, ast.ImportFrom):
                base = self._from_base(m, node)
                if base is None:
                    continue
                for a in node.names:
                    local = a.asname or a.name
                    sub = f"{base}.{a.name}"
                    if sub in self.modules:
                        m.imports[local] = ("module", sub)
                    else:
                        m.imports[local] = ("symbol", f"{base}:{a.name}")

    def _from_base(self, m: _Module, node: ast.ImportFrom) -> Optional[str]:
        if node.level == 0:
            return node.module
        parts = m.name.split(".")
        if not m.is_package:
            parts = parts[:-1]
        parts = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
        return ".".join(parts + ([node.module] if node.module else []))

    # resolution

    def resolve_symbol(self, module: str, name: str, depth: int = 0) -> Optional[str]:
        """``module:name`` followed through re-exports to where it is defined, a known function
        (``module:qualname``) or a class (``module:Class``); None when not ours."""
        m = self.modules.get(module)
        if m is None or depth > 10:
            return None
        if name in m.functions or name in m.classes:
            return f"{module}:{name}"
        got = m.imports.get(name)
        if got is None:
            return None
        kind, target = got
        if kind == "module":
            return None
        mod, _, sym = target.partition(":")
        return self.resolve_symbol(mod, sym, depth + 1)

    def _chain(self, node: ast.AST) -> Optional[List[str]]:
        names: List[str] = []
        while isinstance(node, ast.Attribute):
            names.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            names.append(node.id)
            return names[::-1]
        return None

    def _resolve_chain(self, m: _Module, cls: Optional[str], chain: List[str]) -> Set[str]:
        head, rest = chain[0], chain[1:]
        if head == "self" and cls is not None and len(rest) == 1:
            if f"{cls}.{rest[0]}" in m.functions:
                return {f"{m.name}:{cls}.{rest[0]}"}
            return set()
        if head in m.functions or head in m.classes:
            found = f"{m.name}:{head}"
            return self._into(found, rest)
        got = m.imports.get(head)
        if got is None:
            return set()
        kind, target = got
        if kind == "symbol":
            found = self.resolve_symbol(*target.split(":"))
            return set() if found is None else self._into(found, rest)
        module = target
        while rest:
            if f"{module}.{rest[0]}" in self.modules:
                module = f"{module}.{rest[0]}"
                rest = rest[1:]
                continue
            found = self.resolve_symbol(module, rest[0])
            return set() if found is None else self._into(found, rest[1:])
        return set()

    def _into(self, found: str, rest: List[str]) -> Set[str]:
        """A function, or a class (its constructor, or the method ``rest`` names)."""
        module, _, qual = found.partition(":")
        m = self.modules[module]
        if qual in m.classes:
            if rest:
                key = f"{qual}.{rest[0]}"
                return {f"{module}:{key}"} if key in m.functions else set()
            init = f"{qual}.__init__"
            return {f"{module}:{init}"} if init in m.functions else set()
        return {found} if not rest else set()

    def _calls(self, m: _Module, qual: str, node: ast.AST) -> Set[str]:
        cls = qual.split(".")[0] if "." in qual else None
        out: Set[str] = set()
        for sub in ast.walk(node):
            if isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Load):
                chain = self._chain(sub)
                if chain is not None:
                    out |= self._resolve_chain(m, cls, chain)
                elif isinstance(sub.value, ast.Call):
                    # ``Class(...).method``: the method of the class constructed.
                    inner = self._chain(sub.value.func)
                    if inner is not None:
                        for init in self._resolve_chain(m, cls, inner):
                            if init.endswith(".__init__"):
                                out |= self._into(init[: -len(".__init__")], [sub.attr])
                if sub.attr in self.writer_methods:
                    out |= self.writer_methods[sub.attr]
            elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                out |= self._resolve_chain(m, cls, [sub.id])
        return out

    def reaches(self, start: str, targets: Set[str]) -> Optional[List[str]]:
        """A path of calls from ``start`` to one of ``targets``, or None."""
        seen = {start}
        frontier = [[start]]
        while frontier:
            nxt = []
            for path in frontier:
                if path[-1] in targets:
                    return path
                for callee in sorted(self.edges.get(path[-1], ())):
                    if callee not in seen:
                        seen.add(callee)
                        nxt.append(path + [callee])
            frontier = nxt
        return None

    def first_statement_refuses(self, entry: str) -> bool:
        module, _, qual = entry.partition(":")
        node = self.modules[module].functions[qual]
        body = list(node.body)  # type: ignore[attr-defined]
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            body = body[1:]
        if not body or not isinstance(body[0], ast.Expr) or not isinstance(body[0].value, ast.Call):
            return False
        chain = self._chain(body[0].value.func)
        return chain is not None and REFUSAL in self._resolve_chain(self.modules[module], None, chain)


_GRAPH: Optional[CallGraph] = None


def graph() -> CallGraph:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = CallGraph()
    return _GRAPH


# --- the entries ---------------------------------------------------------------------------


def route_entries() -> Dict[str, Tuple[str, str]]:
    """``module:qualname`` of every route's function -> (method, path)."""
    import main

    out: Dict[str, Tuple[str, str]] = {}
    for r in main.app.routes:
        endpoint = getattr(r, "endpoint", None)
        if endpoint is None or not getattr(endpoint, "__module__", "").startswith(("src", "main")):
            continue
        for method in sorted(getattr(r, "methods", None) or ("GET",)):
            out[f"{endpoint.__module__}:{endpoint.__qualname__}"] = (method, r.path)
    return out


def job_entries() -> Set[str]:
    """Every function a Cloud Run job of the deploy Makefile or of the writer switch starts at:
    ``-m src.X`` runs ``src.X:main``; a ``-c`` driver (a ``*_DRIVER`` variable) imports modules
    under names and calls their functions; ``writer_switch.py`` creates its jobs with
    ``self._job(<name>, "src.X", …)``."""
    text = MAKEFILE.read_text()
    out: Set[str] = set()
    for module in re.findall(r"-m@@@(src(?:\.[a-z_0-9]+)+)", text):
        out.add(f"{module}:main")
    for module in re.findall(r"self\._job\([^,]+, \"(src(?:\.[a-z_0-9]+)+)\"", WRITER_SWITCH.read_text()):
        out.add(f"{module}:main")
    for driver in re.findall(r"^[A-Z_]+_DRIVER = (.*)$", text, re.M):
        aliases = {alias: mod for mod, alias in re.findall(r"(src(?:\.[a-z_0-9]+)+) as ([a-z_]+)", driver)}
        for alias, func in re.findall(r"\b([a-z_]+)\.([a-z_]+)\(", driver):
            if alias in aliases:
                out.add(f"{aliases[alias]}:{func}")
    return out


def _writers() -> Set[str]:
    return set(CONTRACT["store_writers"])


def _not_refused() -> Set[str]:
    return {e["function"] for e in CONTRACT["not_refused"]}


def writing_entries() -> Dict[str, List[str]]:
    """Each entry (route or job) from which a store writer can be reached, with one path."""
    g = graph()
    entries = set(route_entries()) | job_entries()
    out = {}
    for entry in sorted(entries - _not_refused()):
        path = g.reaches(entry, _writers())
        if path is not None:
            out[entry] = path
    return out


# --- the walk ------------------------------------------------------------------------------


def test_the_walk_sees_the_routes_jobs_and_writers_it_starts_from():
    """The graph resolves every name it starts from, so an empty walk cannot pass by accident:
    every contract job is among the Makefile's jobs, and every store writer and the refusal
    are functions of the graph."""
    g = graph()
    jobs = job_entries()
    for entry in CONTRACT["entries"]["jobs"]:
        assert entry["function"] in jobs, entry
    for name in _writers() | {REFUSAL}:
        assert name in g.edges, name
    routes = {path for _, path in route_entries().values()}
    for entry in CONTRACT["entries"]["routes"]:
        assert entry["path"] in routes, entry


def test_every_store_writer_is_reached_through_the_refusal():
    """No route or job reaches a store write function unless it refuses first; and the entries
    the walk finds are exactly the contract's, so the contract cannot name an entry that does
    not write, nor miss one that does."""
    g = graph()
    found = writing_entries()
    missing = {e: " -> ".join(p) for e, p in found.items() if not g.first_statement_refuses(e)}
    assert not missing, "writing entry points that do not refuse first:\n" + "\n".join(
        f"{e}: {p}" for e, p in sorted(missing.items())
    )
    routes = route_entries()
    found_routes = sorted(routes[e][1] for e in found if e in routes)
    assert found_routes == sorted(r["path"] for r in CONTRACT["entries"]["routes"])
    found_jobs = sorted(e for e in found if e not in routes)
    assert found_jobs == sorted(j["function"] for j in CONTRACT["entries"]["jobs"])


def test_the_writers_left_unrefused_still_write():
    """The contract's ``not_refused`` are writers indeed (else they would need no entry)."""
    g = graph()
    for name in _not_refused():
        assert g.reaches(name, _writers()) is not None, name


def test_the_writer_switch_s_jobs_are_walked_and_left_unrefused():
    """The adoption and the return job run while the watcher writes (the roll has given every
    job ``WATCHER_RUNS=starter``), so the walk starts from them and the contract leaves them
    unrefused; neither calls the refusal."""
    jobs = job_entries()
    for name in ("src.watcher.adopt:main", "src.watcher.return_to_tick:main"):
        assert name in jobs, name
        assert name in _not_refused(), name
        assert not graph().first_statement_refuses(name), name


# --- the routes and jobs themselves ---------------------------------------------------------


def _client():
    from fastapi.testclient import TestClient

    import main

    return TestClient(main.app, raise_server_exceptions=False)


ROUTES = [(e["entry"], e["method"], e["path"]) for e in CONTRACT["entries"]["routes"]]


def _stored(private, mirror):
    return dict(private.objects), dict(mirror.objects), list(private.puts), list(mirror.puts)


@pytest.mark.parametrize("entry,method,path", ROUTES, ids=[r[0] for r in ROUTES])
def test_every_writing_entry_refuses_under_starter(monkeypatch, private, mirror, sentry_sent, entry, method, path):
    """Under WATCHER_RUNS=starter each route answers 409 with the contract's body, sends nothing
    to Sentry and writes nothing to either bucket."""
    monkeypatch.setenv("WATCHER_RUNS", "starter")
    before = _stored(private, mirror)
    answer = _client().request(method, path)
    assert answer.status_code == CONTRACT["route"]["status"], answer.text
    assert answer.json() == CONTRACT["route"]["body"]
    assert _stored(private, mirror) == before
    assert sentry_sent == []


class _Stop(Exception):
    pass


@pytest.mark.parametrize("entry,method,path", ROUTES, ids=[r[0] for r in ROUTES])
def test_nothing_refused_under_none(monkeypatch, entry, method, path):
    """Under WATCHER_RUNS=none (DATA_WRITER=tick) each route calls the refusal with its own
    entry name, which lets it go on: the spy stops the route just after, so no pipeline runs."""
    monkeypatch.setenv("WATCHER_RUNS", "none")
    called: List[str] = []
    real = settings.refuse_when_watcher_writes

    def spy(name: str) -> None:
        real(name)  # raises if it refused
        called.append(name)
        raise _Stop()

    monkeypatch.setattr(settings, "refuse_when_watcher_writes", spy)
    answer = _client().request(method, path)
    assert called == [entry]
    assert answer.status_code == 500


JOBS = [
    ("reprocess_year", "src.data.main", "reprocess_year", (2019,)),
    ("row_store_fill", "src.row_store.fill", "main", (["--year", "2019"],)),
    ("season_figures_fill", "src.site.season_figures_fill", "main", (["--year", "2019"],)),
    ("records_fill_season", "src.site.records_publish", "fill_season", (2019,)),
    ("records_fill_seasons", "src.site.records_publish", "fill_seasons", ()),
    ("events_order_fill_season", "src.site.events_order_publish", "fill_season", (2019,)),
    ("events_order_fill_seasons", "src.site.events_order_publish", "fill_seasons", ()),
]


def test_the_job_table_is_the_contract_s():
    assert sorted((e, f"{m}:{f}") for e, m, f, _ in JOBS) == sorted(
        (j["entry"], j["function"]) for j in CONTRACT["entries"]["jobs"]
    )


@pytest.mark.parametrize("entry,module,func,args", JOBS, ids=[j[0] for j in JOBS])
def test_job_entries_raise(monkeypatch, private, mirror, entry, module, func, args):
    """Under WATCHER_RUNS=starter each job entry raises WatcherWrites, whose text is the job's
    last line, before it reads a table or writes anything (Google's storage would refuse at once
    in a test: ``_no_real_gcs``)."""
    import importlib

    monkeypatch.setenv("WATCHER_RUNS", "starter")
    before = _stored(private, mirror)
    target = getattr(importlib.import_module(module), func)
    with pytest.raises(settings.WatcherWrites) as raised:
        target(*args)
    assert str(raised.value) == CONTRACT["job"]["line"].replace("<entry>", entry)
    assert _stored(private, mirror) == before
