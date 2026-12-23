"""Writes ``tests/data/season_file_base_digests.json``: the digest of every prepared file the
tick's whole-season publish writes at each cycle of the recorded slice's run, made by the
code before the season-file build (``cph-staging`` at its merge base, ``341cbe3a``).

``tests/test_season_file_writers.py::test_embedded_files_are_base_bytes`` holds the build to
it: with ``SEASON_WIDE_FIELDS=embedded`` every file the base wrote has the base's bytes, so
production's first ship of the build only adds files (the repository's rule "Prepared files
change only by adding").

Run by hand, once, from ``backend/`` (it needs the repository's git and the backend's
packages, as the suite does)::

    uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest \\
        --with httpx==0.24.1 python scripts/make_season_file_base_digests.py

It checks the base out in a temporary worktree, adds this checkout's
``tests/season_file_fixture.py`` (the run the test reads, so both sides run the same slice)
and a one-test file that writes the digests, runs that test with the base's own conftest
and code, and removes the worktree.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
BASE = "341cbe3a"
OUT = BACKEND / "tests" / "data" / "season_file_base_digests.json"

# The one test run in the base's checkout: the slice under `embedded` (what the base does,
# having no setting), each cycle's tick publish as `matchday.reference.prepared` digests it.
WRITER = '''
import json
import os

from tests.season_file_fixture import slice_embedded  # noqa: F401 (a fixture)


def test_write_base_digests(slice_embedded):
    files = {}
    for i, cycle in enumerate(slice_embedded.cycles):
        for path, digest in cycle.tick_files.items():
            files.setdefault(path, [None] * len(slice_embedded.cycles))[i] = digest
    body = {
        "cycles": [c.at.isoformat() for c in slice_embedded.cycles],
        "files": dict(sorted(files.items())),
    }
    with open(os.environ["SEASON_FILE_BASE_OUT"], "w", encoding="utf-8") as f:
        json.dump(body, f, indent=0, sort_keys=False)
        f.write("\\n")
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default=BASE, help="the commit whose files are the reference")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    commit = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "--short=8", args.base], check=True, capture_output=True, text=True
    ).stdout.strip()
    work = Path(tempfile.mkdtemp(prefix="season-file-base-"))
    tree = work / "tree"
    raw = work / "digests.json"
    subprocess.run(["git", "-C", str(REPO), "worktree", "add", "--detach", str(tree), commit], check=True)
    try:
        tests = tree / "backend" / "tests"
        shutil.copy(BACKEND / "tests" / "season_file_fixture.py", tests / "season_file_fixture.py")
        (tests / "test_zz_season_file_base_digests.py").write_text(WRITER, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_zz_season_file_base_digests.py"],
            cwd=tree / "backend",
            env={**os.environ, "SEASON_FILE_BASE_OUT": str(raw)},
        )
        if done.returncode != 0:
            print(f"the base's run failed ({done.returncode}); nothing written", file=sys.stderr)
            return 1
        body = json.loads(raw.read_text(encoding="utf-8"))
        out = {"base": commit, **body}
        Path(args.out).write_text(json.dumps(out, indent=0) + "\n", encoding="utf-8")
        print(f"{args.out}: {len(body['files'])} files over {len(body['cycles'])} cycles, from {commit}")
        return 0
    finally:
        subprocess.run(["git", "-C", str(REPO), "worktree", "remove", "--force", str(tree)], check=True)
        shutil.rmtree(work)


if __name__ == "__main__":
    sys.exit(main())
