"""Every row of whole seasons built with the row store's encoder (orjson) and with the
encodings before it (`tests/reference_encoders.py`), compared byte for byte: columns, body
and hash (``make row-encoding-check DAY=2026-03-21``; the season-file plan, Unit 8). Outside
the suite: it needs `make matchday-fetch`'s folder (the recording and production's tables).

- ``--part past``: every season production's tables hold (the folder's ``production/``),
  each table and the board columns, read as the server reads them.
- ``--part live``: 2026 computed by the pipeline's own steps over the recording
  (`watcher_measure.steps.Pipeline`) at three moments: the recorded Saturday's start, just
  after the week-1 score 2026miche_qm25 (Sat 2026-03-07, every row moved) and the recorded
  Saturday's end; the teams table with it.

One line a table: ``rows-equal <season> <table> <n> of <n>`` (with the moment for 2026), and
for a row that differs ``rows-differ <season> <table> <key> <part>`` and exit status 1; then
``rows-built``, each encoder's processor time a row in this process (each goes first in
every other slice).
Rows are built a slice at a time, so a season's rows are never all held at once.
"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SLICE = 2000


def _compare(label: str, table: str, build: Any, objects: List[Any]) -> bool:
    from tests import reference_encoders as ref

    same = 0
    differs = 0
    mine_s = theirs_s = 0.0
    for i, start in enumerate(range(0, len(objects), SLICE)):
        part = objects[start : start + SLICE]
        # Each encoder goes first in every other slice, so neither has the warm caches.
        for is_mine in ((True, False) if i % 2 == 0 else (False, True)):
            t = time.process_time()
            if is_mine:
                mine = build(table, part)
                mine_s += time.process_time() - t
            else:
                with ref.reference():
                    theirs = build(table, part)
                theirs_s += time.process_time() - t
        for k, row in mine.items():
            other = theirs[k]
            for name in ("ord", "cols", "body", "h"):
                if getattr(row, name) != getattr(other, name):
                    differs += 1
                    print(f"rows-differ {label} {table} {k} {name}", flush=True)
                    break
            else:
                same += 1
    print(f"rows-equal {label} {table} {same} of {len(objects)}", flush=True)
    if objects:
        n = len(objects)
        print(f"rows-built {label} {table} cpu_ms_per_row orjson={1000 * mine_s / n:.3f} before={1000 * theirs_s / n:.3f}")
    return differs == 0 and same == len(objects)


def _season(label: str, year: int, objs: Any, teams: Optional[List[Any]]) -> bool:
    from src.row_store import boards
    from src.row_store import rows as rs

    order = boards.season_order(year, objs) if objs[4] else {}

    def build(table: str, part: List[Any]) -> Dict[str, Any]:
        return rs.build_some(year, table, part, objs, order if table == "matches" else None)

    ok = True
    for table in rs.SEASONAL:
        ok &= _compare(label, table, build, rs._season_objects(objs, table))
    if teams is not None:
        ok &= _compare(label, "teams", build, list(teams))
    return ok


def past(production: Path) -> bool:
    """Every season of production's tables, through a folder laid out as the server's
    table directory (links to the fetched files, named as the table index names them)."""
    import json

    from src.row_store import rows as rs

    manifest = json.loads((production / "manifest.json").read_text())
    ok = True
    with tempfile.TemporaryDirectory(prefix="row-encoding-check-") as base:
        for logical, key in manifest["blobs"].items():
            if logical.startswith("parquet/") and (production / key).is_file():
                path = Path(base) / logical
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(production / key)
        for year in sorted(int(p.name) for p in (Path(base) / "parquet").iterdir() if p.name.isdigit()):
            objs = rs.objs_from_tables(year, base)
            teams = rs.models_from_tables(year, "teams", base)
            ok &= _season(str(year), year, objs, teams)
            del objs, teams
    return ok


def live() -> bool:
    """2026 at the three moments, computed as `watcher_measure` computes it."""
    from datetime import date

    from watcher_measure import settings as ms
    from watcher_measure import steps

    fig = steps.Figures("row-encoding-check")
    p = steps.Pipeline(fig)
    p.load()
    p.seed()
    week1 = steps.day_moments(ms.WEEK1_DAY, match_key=ms.WEEK1_MATCH)
    saturday = steps.day_moments(ms.DAY)
    _, end = steps.timeline.day_window(steps.REC, date.fromisoformat(ms.DAY))
    ok = True
    for label, at, day_start in [
        ("2026/saturday-start", saturday["day_start"], saturday["day_start"]),
        ("2026/after-week1-score", week1["tba_b"], week1["day_start"]),
        ("2026/saturday-end", end, saturday["day_start"]),
    ]:
        teams, objs = p.compute(at, label.replace("/", "_"), at, day_start, fresh_tba=True)
        ok &= _season(label, ms.SEASON, objs, teams)
        del teams, objs
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, help="matchday-fetch's folder of the day")
    ap.add_argument("--part", required=True, choices=("past", "live"))
    args = ap.parse_args()
    data = Path(args.data)
    if not (data / "recording").is_dir() or not (data / "production" / "manifest.json").is_file():
        sys.exit(f"ERROR: {data} is not matchday-fetch's folder (recording/ and production/manifest.json)")
    os.environ.update({
        "MEASURE_DATA": str(data), "MEASURE_INSTANCE": "row-encoding-check", "MEASURE_R2": "none",
        "MEASURE_ROWS": "fake", "MEASURE_ASK": "none", "MEASURE_VCPU": "1",
    })
    from watcher_measure import settings as ms

    ms.apply()
    ok = past(data / "production") if args.part == "past" else live()
    if not ok:
        sys.exit("row-encoding-check: rows differ (lines above)")


if __name__ == "__main__":
    main()
