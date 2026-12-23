"""Every place the backend can open an R2 bucket, found by syntax tree, so that none can be added
without the rehearsal's R2 guard in front of it (src/settings.py, `rehearsal_r2_bucket`).

The rehearsal's R2 key reaches every R2 bucket of the account, so the guard must stand at the
one place an R2 client is made: `site_store.R2Mirror.__init__`, which calls the guard before it
makes the client. This test fails on any other import of boto3 or botocore, any other address of
R2's S3 interface, and any construction of `R2Mirror` not on the list below (each of which is
driven by test_rehearsal_guards.py and by `python -m matchday.isolation`).
"""

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
# Every Python file a pipeline or rehearsal process runs: the server, its jobs, the rehearsal's code.
# (deploy/ holds no Python today; the image copies it, so it is scanned too.)
SCOPE = ("src/**/*.py", "matchday/**/*.py", "watcher_measure/**/*.py", "main.py", "scripts/**/*.py",
         "deploy/**/*.py")
CLIENT_MAKER = ("src/google/site_store.py", "R2Mirror.__init__")
# The isolation check's module imports boto3 only to replace its client maker with a recorder
# (it makes no client and holds no credential).
RECORDER = ("matchday/isolation.py", "Network.install")
# The constructions of R2Mirror: the site bucket's and the private bucket's clients, the setup
# job's two buckets (one call site each), and the watcher measurement's site bucket (a rehearsal
# process: the guard holds it to the rehearsal's two buckets).
OPENERS = {
    ("src/google/site_store.py", "_backend"),
    ("src/google/site_store.py", "private"),
    ("matchday/setup.py", "_open"),
    ("watcher_measure/steps.py", "open_site_bucket"),
}


def files():
    for pattern in SCOPE:
        yield from sorted(BACKEND.glob(pattern))


def scopes(tree):
    """(node, qualified function name) for every node, the module's as ``<module>``."""
    out = []

    def walk(node, name):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = child.name if name == "<module>" else f"{name}.{child.name}"
                out.append((child, inner))
                walk(child, inner)
            else:
                out.append((child, name))
                walk(child, name)

    walk(tree, "<module>")
    return out


def docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def sites():
    """(kind, file, function) of every boto3/botocore import, R2 address and R2Mirror call."""
    found = set()
    for path in files():
        rel = path.relative_to(BACKEND).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = docstrings(tree)
        for node, name in scopes(tree):
            if isinstance(node, ast.Import):
                if any(a.name.split(".")[0] in ("boto3", "botocore") for a in node.names):
                    found.add(("client library", rel, name))
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split(".")[0] in ("boto3", "botocore"):
                    found.add(("client library", rel, name))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                if "r2.cloudflarestorage.com" in node.value:
                    found.add(("R2 address", rel, name))
            elif isinstance(node, ast.Call):
                func = node.func
                called = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                if called == "R2Mirror":
                    found.add(("R2Mirror", rel, name))
    return found


def test_one_place_makes_an_r2_client():
    found = sites()
    assert {(f, n) for k, f, n in found if k == "client library"} == {CLIENT_MAKER, RECORDER}
    assert {(f, n) for k, f, n in found if k == "R2 address"} == {CLIENT_MAKER}


def test_every_r2mirror_is_made_at_a_listed_opener():
    assert {(f, n) for k, f, n in sites() if k == "R2Mirror"} == OPENERS


def test_no_code_outside_the_mirror_reaches_its_client():
    # The client is held to the bucket the guard passed by its own handler, which keeps that
    # bucket itself (so no later `_bucket` assignment widens it); still, nothing outside
    # R2Mirror's methods touches `_client`.
    found = []
    for path in files():
        rel = path.relative_to(BACKEND).as_posix()
        for node, name in scopes(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "_client" and not name.startswith("R2Mirror"):
                found.append((rel, name))
    assert found == []


def test_the_client_maker_asks_the_guard_before_anything_else():
    tree = ast.parse((BACKEND / CLIENT_MAKER[0]).read_text(encoding="utf-8"))
    [cls] = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "R2Mirror"]
    [init] = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"]
    first = init.body[1] if isinstance(init.body[0], ast.Expr) else init.body[0]
    assert ast.unparse(first) == "self._bucket = settings.rehearsal_r2_bucket(bucket)"
    # The bucket is a read-only property: nothing reassigns it after the guard.
    [prop] = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "bucket"]
    assert [ast.unparse(d) for d in prop.decorator_list] == ["property"]
    assert not [n for n in ast.walk(cls) if isinstance(n, ast.Attribute) and n.attr == "bucket"
                and isinstance(n.ctx, ast.Store)]


def test_the_scan_sees_each_form():
    # A sample of each form the scan must find, so a change to the scan cannot blind it.
    source = (
        "import boto3\n"
        "from botocore.config import Config\n"
        "def f():\n    return R2Mirror(a, b, c, d)\n"
        "def g():\n    return x.R2Mirror(a, b, c, d)\n"
        "URL = f'https://{a}.r2.cloudflarestorage.com'\n"
        "OTHER = 'https://acct.r2.cloudflarestorage.com'\n"
    )
    tree = ast.parse(source)
    calls = {n for node, n in scopes(tree) if isinstance(node, ast.Call)}
    assert {"f", "g"} <= calls
    constants = [node.value for node, _ in scopes(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    assert sum("r2.cloudflarestorage.com" in c for c in constants) == 2
