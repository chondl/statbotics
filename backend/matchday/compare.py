"""The run's row store comparison (the match-day rehearsal's design, "The report"): the fill's
check (`src.row_store.fill`, `--check-only`) over every season, its lines kept where the report
reads them, `runs/{run}/comparison.txt` in the inputs bucket.

  python -m matchday.compare --run RUN --inputs BUCKET

Run by the command's last step as the fill job (the rehearsal pipeline's settings, the account
that may write `runs/`). It exits 1 when a table is not equal, as the fill does; the report
judges rule 4 from the file. A check that raises writes no file, so the report says the
comparison did not run.
"""
import argparse
import contextlib
import io
import sys
from typing import Any, List, Optional

from matchday import observations as obs

COMPARISON = "comparison.txt"
LINE = "row-store-fill "


def compare(bucket: Any, run: str, check: Any) -> bool:
    """Runs `check()` (the fill's check; true when every table is equal), prints what it
    printed, and writes its `row-store-fill` lines to the run's comparison file."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        equal = check()
    text = out.getvalue()
    sys.stdout.write(text)
    lines = [line for line in text.splitlines() if line.startswith(LINE)]
    bucket.blob(f"{obs.run_prefix(run)}{COMPARISON}").upload_from_string(
        "".join(line + "\n" for line in lines), content_type="text/plain")
    print(f"matchday-compare: {len(lines)} tables, equal={'yes' if equal else 'no'}", flush=True)
    return equal


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.compare", description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--inputs", required=True, help="the inputs bucket's name")
    a = ap.parse_args(argv)
    from google.cloud import storage

    from src import failures
    from src.failures import sentry
    from src.row_store import fill

    sentry.init()
    bucket = storage.Client().bucket(a.inputs)
    with failures.run(fill.SOURCE, long=True):
        equal = compare(bucket, a.run, lambda: fill.fill(None, "main", True))
    return 0 if equal else 1


if __name__ == "__main__":
    sys.exit(main())
