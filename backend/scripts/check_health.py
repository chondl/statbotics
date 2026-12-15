"""Every health check over the live seasons' snapshots, read-only.

    python scripts/check_health.py [--years 2027,2026]

Downloads ``state/{year}`` (``snapshot.snapshot_key``) from the pipeline's
Google bucket (the setting ``GCS_BUCKET``, with the caller's Google
credentials) for each season, the live seasons by default, and runs every
health check the cycles run (``src/data/invariants.py``). Writes nothing.
Prints one ``HEALTH FAIL`` line per failing check, then ``health: ok`` or
``health: N failing``; exits 1 when one fails. ``make health-check-live``
runs it against production so that what the checks name can be corrected
before they start recording failures.
"""

import argparse
import sys
from pathlib import Path
from typing import List, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import constants  # noqa: E402
from src.data import invariants, trailing  # noqa: E402
from src.google import snapshot  # noqa: E402
from src.google import storage  # noqa: E402


def live_seasons() -> List[int]:
    years = [constants.CURR_YEAR]
    if trailing.trailing_window_open():
        years.append(trailing.trailing_year())
    return years


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Every health check over the live seasons' snapshots, read-only.")
    parser.add_argument("--years", help="comma-separated seasons (default: the live ones)")
    args = parser.parse_args(argv)
    years = [int(y) for y in args.years.split(",")] if args.years else live_seasons()

    bucket = storage._bucket()
    failing = 0
    for year in years:
        key = snapshot.snapshot_key(year)
        blob = bucket.get_blob(key)
        if blob is None:
            print(f"HEALTH FAIL snapshot year={year} absent: {key}")
            failing += 1
            continue
        objs, _teams = snapshot.deserialize(blob.download_as_bytes())
        failing += len(invariants.check(objs, year))
    print("health: ok" if failing == 0 else f"health: {failing} failing")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
