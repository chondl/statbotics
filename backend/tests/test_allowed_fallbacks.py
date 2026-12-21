"""The Python fallback guard (requirements G1; interfaces 8).

It flags, by syntax tree, every Python site that could carry on when something
expected is absent or failing:

- an exception handler with no ``raise`` in its body (kind ``handler``);
- an environment read that cannot fail: ``os.environ.get``, ``os.getenv``,
  ``os.environ.setdefault`` (kind ``env``), outside ``backend/src/settings.py``.

in the files of ``SCOPE``. Three allowed shapes are innocent and not flagged:
a named not-found exception turned into an absent value, an HTTP error turned
into its status in a rig script, and a bounded retry that raises after its
last try. Every other flagged site is on the allowed-fallbacks list
(``tests/data/allowed_fallbacks.json``) as ``kept``, ``baseline`` or
``unfixed``; this guard owns the entries whose file ends in ``.py``, and the
frontend guard (``frontend/tests/fallbacks.test.mjs``) the rest.

What no syntax rule here can see (a plain branch such as ``if x is None:
continue``, ``.get(key, default)``, a raise on one branch only, a ``return`` in
``finally``, ``contextlib.suppress``, a catching wrapper whose callers use its
``None``, ``|| true`` in a Makefile) is left to the declared list's
``for_each`` (G2) and the review lens (G5).
"""

import ast
import json
import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LIST_PATH = REPO / "backend" / "tests" / "data" / "allowed_fallbacks.json"

# The guard's scope, as globs from the repository's root (pinned in the root
# CLAUDE.md by test_documents.py).
SCOPE = (
    "backend/src/**/*.py",
    "backend/main.py",
    "backend/matchday/**/*.py",
    "docs/superpowers/rig/deploy/*.py",
    "docs/superpowers/rig/smoke/**/*.py",
    "docs/superpowers/rig/verify/**/*.py",
    "backend/scripts/make_location_tables.py",
    "backend/scripts/check_health.py",
)
SETTINGS_FILE = "backend/src/settings.py"
RIG_PREFIX = "docs/superpowers/rig/"

# Each status's count among this guard's entries. The coordinator sets these at
# each merge from the units' reported counts; a unit never edits them.
PINNED = {"kept": 28, "baseline": 14, "unfixed": 0}

# Round 2's end state: no baseline entry left under these paths (details,
# "The fallback guards: counts, shapes and rounds").
ROUND_2_CLEAN = (
    "backend/src/google/",
    "backend/src/data/",
    "backend/src/site/",
    "backend/src/db_duckdb/",
    "backend/main.py",
    "frontend/src/api/",
)

NOT_FOUND_NAME = re.compile(
    r"^(\w*NotFound(Error)?|NoSuch\w+|FileNotFoundError|KeyError|ProcessLookupError)$")
FIELDS = {
    "kept": {"status", "file", "function", "snippet", "kind", "condition", "visible", "test", "decided_in"},
    "baseline": {"status", "file", "function", "snippet", "kind"},
    "unfixed": {"status", "file", "function", "snippet", "kind", "item", "decided_in"},
}
# An `unfixed` entry is one of M27's three sites (the shape above) or a site awaiting
# the owner's decision (none since Tue 2026-12-15, when the owner kept the nine page sites):
# behaviour unchanged, named with what fails and what is lost, and `awaiting` names its
# section in the undecided degradations.
AWAITING = "docs/superpowers/plans/2026-12-15-no-fallbacks/undecided-degradations.md"
UNFIXED_AWAITING = {"status", "file", "function", "snippet", "kind", "awaiting", "condition"}


# --- the scan ---------------------------------------------------------------


def _collapse(line: str) -> str:
    return " ".join(line.split())


def _type_names(node: ast.expr | None) -> list[str]:
    """The last name of each exception class a handler names."""
    if node is None:
        return []
    items = node.elts if isinstance(node, ast.Tuple) else [node]
    names = []
    for item in items:
        if isinstance(item, ast.Name):
            names.append(item.id)
        elif isinstance(item, ast.Attribute):
            names.append(item.attr)
        else:
            names.append("")
    return names


def _contains(nodes: list[ast.stmt], kinds: tuple[type, ...]) -> bool:
    for stmt in nodes:
        for sub in ast.walk(stmt):
            if isinstance(sub, kinds):
                return True
    return False


def _stops(body: list[ast.stmt]) -> bool:
    """A `raise`, or `sys.exit(…)` with a message or a non-zero code."""
    for stmt in body:
        for sub in ast.walk(stmt):
            if isinstance(sub, ast.Raise):
                return True
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Attribute)
                and sub.func.attr == "exit"
                and isinstance(sub.func.value, ast.Name)
                and sub.func.value.id == "sys"
                and sub.args
                and not (isinstance(sub.args[0], ast.Constant) and sub.args[0].value in (0, None))
            ):
                return True
    return False


def _is_none(node: ast.expr | None) -> bool:
    return node is None or (isinstance(node, ast.Constant) and node.value is None)


def _not_found_to_absent(handler: ast.ExceptHandler) -> bool:
    """`except NotFound: return None` (or `x = None`): the caller sees absence."""
    names = _type_names(handler.type)
    if not names or not all(NOT_FOUND_NAME.match(n) for n in names):
        return False
    if len(handler.body) != 1:
        return False
    stmt = handler.body[0]
    if isinstance(stmt, ast.Return):
        return _is_none(stmt.value)
    if isinstance(stmt, ast.Assign):
        return len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) and _is_none(stmt.value)
    return False


def _http_error_to_status(handler: ast.ExceptHandler, rel: str) -> bool:
    """In a rig script, `except HTTPError as e: return e.code` (or assign it)."""
    if not rel.startswith(RIG_PREFIX) or handler.name is None:
        return False
    if _type_names(handler.type) != ["HTTPError"] or len(handler.body) != 1:
        return False
    stmt = handler.body[0]
    if not isinstance(stmt, (ast.Return, ast.Assign)):
        return False
    return any(
        isinstance(sub, ast.Attribute)
        and sub.attr in ("code", "status")
        and isinstance(sub.value, ast.Name)
        and sub.value.id == handler.name
        for sub in ast.walk(stmt)
    )


def _bounded_retry(handler: ast.ExceptHandler, parents: dict) -> bool:
    """A handler that only waits inside `for … in range(…)`, with a `raise` in
    the loop's `else` or as the statement right after the loop."""
    if _contains(handler.body, (ast.Return, ast.Break)):
        return False
    node = parents.get(handler)
    while node is not None and not isinstance(node, (ast.For, ast.FunctionDef, ast.AsyncFunctionDef)):
        if isinstance(node, (ast.While, ast.ClassDef, ast.Lambda)):
            return False
        node = parents.get(node)
    if not isinstance(node, ast.For):
        return False
    loop = node
    it = loop.iter
    if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"):
        return False
    if loop.orelse and isinstance(loop.orelse[-1], ast.Raise):
        return True
    block_owner = parents.get(loop)
    for field in ("body", "orelse", "finalbody"):
        block = getattr(block_owner, field, None)
        if isinstance(block, list) and loop in block:
            i = block.index(loop)
            return i + 1 < len(block) and isinstance(block[i + 1], ast.Raise)
    return False


def _env_read(call: ast.Call) -> bool:
    func = call.func
    if not isinstance(func, ast.Attribute):
        return False
    if func.attr == "getenv":
        return isinstance(func.value, ast.Name) and func.value.id == "os"
    if func.attr in ("get", "setdefault"):
        target = func.value
        return (isinstance(target, ast.Attribute) and target.attr == "environ") or (
            isinstance(target, ast.Name) and target.id == "environ"
        )
    return False


def scan_source(rel: str, text: str) -> list[dict]:
    """Every flagged site of one file, as list entries without a status."""
    tree = ast.parse(text)
    lines = text.splitlines()
    parents: dict = {}
    names: dict = {tree: "<module>"}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    for node in ast.walk(tree):
        if node is tree:
            continue
        outer = names.get(parents[node], "<module>")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node] = node.name if outer == "<module>" else f"{outer}.{node.name}"
        else:
            names[node] = outer
    sites = []
    for node in ast.walk(tree):
        kind = None
        if isinstance(node, ast.ExceptHandler):
            if _stops(node.body):
                continue
            if _not_found_to_absent(node) or _http_error_to_status(node, rel) or _bounded_retry(node, parents):
                continue
            kind = "handler"
        elif isinstance(node, ast.Call) and _env_read(node) and rel != SETTINGS_FILE:
            kind = "env"
        if kind:
            sites.append(
                {
                    "file": rel,
                    "function": names[node],
                    "snippet": _collapse(lines[node.lineno - 1]),
                    "kind": kind,
                }
            )
    return sites


def scope_files() -> list[str]:
    found = set()
    for pattern in SCOPE:
        for path in REPO.glob(pattern):
            if path.is_file() and "__pycache__" not in path.parts and not path.name.startswith("test_"):
                found.add(path.relative_to(REPO).as_posix())
    return sorted(found)


def scan_repo() -> list[dict]:
    sites = []
    for rel in scope_files():
        sites.extend(scan_source(rel, (REPO / rel).read_text()))
    return sites


# --- the list ---------------------------------------------------------------


def load_list() -> dict:
    return json.loads(LIST_PATH.read_text())


def own(entries: list[dict]) -> list[dict]:
    return [e for e in entries if e["file"].endswith(".py")]


def key(entry: dict) -> tuple:
    return (entry["file"], entry["function"], entry["snippet"], entry["kind"])


def unlisted(sites: list[dict], entries: list[dict]) -> list[tuple]:
    return sorted((Counter(map(key, sites)) - Counter(map(key, entries))).elements())


def stale(sites: list[dict], entries: list[dict]) -> list[tuple]:
    return sorted((Counter(map(key, entries)) - Counter(map(key, sites))).elements())


def heading_slugs(markdown: str) -> set[str]:
    slugs = set()
    for line in markdown.splitlines():
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if m:
            text = m.group(1).strip().lower()
            text = re.sub(r"[^\w\- ]", "", text)
            slugs.add(text.replace(" ", "-"))
    return slugs


def reference_problems(entry: dict) -> list[str]:
    """What is wrong with an entry's `test` and `decided_in`, if anything."""
    problems = []
    if "test" in entry:
        path, _, name = entry["test"].partition("::")
        test_file = REPO / path
        if not name or not test_file.is_file():
            problems.append(f"no test file {path!r}")
        else:
            text = test_file.read_text()
            if path.endswith(".py"):
                found = re.search(rf"^\s*(async\s+)?def {re.escape(name)}\(", text, re.M)
            else:
                found = any(f"{q}{name}{q}" in text for q in "\"'`")
            if not found:
                problems.append(f"no test {name!r} in {path}")
    for field in ("decided_in", "awaiting"):
        if field in entry:
            problems += section_problems(entry[field])
    return problems


def section_problems(reference: str) -> list[str]:
    """What is wrong with a `path#anchor` reference to a document's section."""
    path, _, anchor = reference.partition("#")
    doc = REPO / path
    if not anchor or not doc.is_file():
        return [f"no document {path!r}"]
    if anchor not in heading_slugs(doc.read_text()):
        return [f"no section #{anchor} in {path}"]
    return []


# --- the tests --------------------------------------------------------------

LIST = load_list()
SITES = scan_repo()


def test_the_list_is_well_formed():
    entries = LIST["entries"]
    assert LIST["round"] in (1, 2, 3)
    for e in entries:
        assert e["status"] in FIELDS, e
        if e["status"] == "unfixed" and "awaiting" in e:
            assert set(e) == UNFIXED_AWAITING, e
            assert e["awaiting"].partition("#")[0] == AWAITING and e["condition"].strip(), e
            assert section_problems(e["awaiting"]) == [], e
        else:
            assert set(e) == FIELDS[e["status"]], e
        assert e["kind"] in ("handler", "default", "env"), e
    order = [(e["file"], e["function"], e["snippet"]) for e in entries]
    assert order == sorted(order), "entries are sorted by file, function, snippet"
    # One entry per line, so two units never edit the same line.
    lines = LIST_PATH.read_text().splitlines()
    assert sum(1 for line in lines if '"status"' in line) == len(entries)


def test_no_unlisted_fallback():
    assert unlisted(SITES, own(LIST["entries"])) == []


def test_no_stale_entry():
    assert stale(SITES, own(LIST["entries"])) == []


def test_each_kept_entry_s_test_and_deciding_section_exist():
    problems = []
    for e in own(LIST["entries"]):
        if e["status"] in ("kept", "unfixed"):
            problems += [f"{key(e)}: {p}" for p in reference_problems(e)]
    assert problems == []


def test_counts_equal_their_pins():
    counts = Counter(e["status"] for e in own(LIST["entries"]))
    assert {s: counts.get(s, 0) for s in PINNED} == PINNED


def test_the_round_s_end_state_holds():
    baseline = [e for e in LIST["entries"] if e["status"] == "baseline"]
    if LIST["round"] >= 2:
        assert [key(e) for e in baseline if e["file"].startswith(ROUND_2_CLEAN)] == []
    if LIST["round"] >= 3:
        assert [key(e) for e in baseline] == []


def test_every_scope_glob_names_a_file():
    # A glob that matches nothing (a moved folder) would let its sites go unseen.
    assert [p for p in SCOPE if not any(f.is_file() for f in REPO.glob(p))] == []


# --- sample tests: the guard fails on a real unlisted fallback, and passes
# --- each allowed shape -------------------------------------------------------


def _flags(rel: str, source: str) -> list[dict]:
    return unlisted(scan_source(rel, source), own(LIST["entries"]))


def test_sample_an_unlisted_catch_that_carries_on_is_flagged():
    source = (
        "def read_teams():\n"
        "    try:\n"
        "        return store.get('teams/all')\n"
        "    except Exception:\n"
        "        return []\n"
    )
    assert _flags("backend/src/google/new.py", source) == [
        ("backend/src/google/new.py", "read_teams", "except Exception:", "handler")
    ]
    # A handler that logs and passes is flagged the same way, in a class too.
    source = "class A:\n    def f(self):\n        try:\n            g()\n        except (OSError, ValueError) as e:\n            print(e)\n"
    assert _flags("docs/superpowers/rig/deploy/x.py", source) == [
        ("docs/superpowers/rig/deploy/x.py", "A.f", "except (OSError, ValueError) as e:", "handler")
    ]
    # A handler that re-raises, or exits with a message, is not a fallback;
    # one that exits as a success is.
    assert _flags("backend/src/x.py", "try:\n    g()\nexcept Exception:\n    log()\n    raise\n") == []
    assert _flags("backend/src/x.py", "try:\n    g()\nexcept OSError:\n    sys.exit('g failed')\n") == []
    assert _flags("backend/src/x.py", "try:\n    g()\nexcept OSError:\n    sys.exit(0)\n") != []


def test_sample_an_environment_read_with_a_default_is_flagged_outside_the_settings_file():
    source = "import os\nBUCKET = os.environ.get('GCS_BUCKET', 'site_v1')\nKEY = os.getenv('TBA_AUTH_KEY')\n"
    assert _flags("backend/src/constants.py", source) == [
        ("backend/src/constants.py", "<module>", "BUCKET = os.environ.get('GCS_BUCKET', 'site_v1')", "env"),
        ("backend/src/constants.py", "<module>", "KEY = os.getenv('TBA_AUTH_KEY')", "env"),
    ]
    assert _flags(SETTINGS_FILE, source) == []


def test_sample_shape_a_named_not_found_turned_into_an_absent_value():
    allowed = "def read(k):\n    try:\n        return blob(k)\n    except NotFound:\n        return None\n"
    assert _flags("backend/src/google/new.py", allowed) == []
    allowed = "def read(k):\n    try:\n        v = d[k]\n    except KeyError:\n        v = None\n    return v\n"
    assert _flags("backend/src/google/new.py", allowed) == []
    allowed = "def live(p):\n    try:\n        os.kill(p, 0)\n    except ProcessLookupError:\n        return None\n    return p\n"
    assert _flags("backend/src/google/new.py", allowed) == []
    # Not the shape: a default value instead of absence, or a broad exception.
    for body in ("return []", "return {}", "return 0"):
        masking = f"def read(k):\n    try:\n        return blob(k)\n    except NotFound:\n        {body}\n"
        assert _flags("backend/src/google/new.py", masking) != [], body
    broad = "def read(k):\n    try:\n        return blob(k)\n    except Exception:\n        return None\n"
    assert _flags("backend/src/google/new.py", broad) != []
    mixed = "def read(k):\n    try:\n        return blob(k)\n    except (NotFound, OSError):\n        return None\n"
    assert _flags("backend/src/google/new.py", mixed) != []


def test_sample_shape_an_http_error_turned_into_its_status_in_a_rig_check_script():
    allowed = (
        "def status(url):\n"
        "    try:\n"
        "        return urlopen(url).status\n"
        "    except urllib.error.HTTPError as e:\n"
        "        return e.code\n"
    )
    assert _flags("docs/superpowers/rig/deploy/check_new.py", allowed) == []
    # The same handler in the server is not the shape.
    assert _flags("backend/src/site/new.py", allowed) != []
    # Neither is an HTTP error turned into a success, or any other error into a status.
    assert _flags("docs/superpowers/rig/deploy/check_new.py", allowed.replace("return e.code", "return 200")) != []
    assert _flags("docs/superpowers/rig/deploy/check_new.py", allowed.replace("urllib.error.HTTPError", "Exception")) != []


def test_sample_shape_a_bounded_retry_that_raises_after_its_last_try():
    allowed = (
        "def read(k):\n"
        "    for attempt in range(3):\n"
        "        try:\n"
        "            return blob(k)\n"
        "        except OSError:\n"
        "            time.sleep(RETRY_WAIT_S)\n"
        "    raise ReadFailed(k)\n"
    )
    assert _flags("backend/src/google/new.py", allowed) == []
    with_else = allowed.replace("    raise ReadFailed(k)\n", "    else:\n        raise ReadFailed(k)\n")
    assert _flags("backend/src/google/new.py", with_else) == []
    # Not the shape: a retry that gives up quietly, never stops, or breaks out.
    gives_up = allowed.replace("    raise ReadFailed(k)\n", "    return None\n")
    assert _flags("backend/src/google/new.py", gives_up) != []
    unbounded = allowed.replace("for attempt in range(3):", "while True:")
    assert _flags("backend/src/google/new.py", unbounded) != []
    breaks = allowed.replace("time.sleep(RETRY_WAIT_S)", "break")
    assert _flags("backend/src/google/new.py", breaks) != []
