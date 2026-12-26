"""The season-file design's write counts on the whole recording (its details, "Counts"): for
each of the four cases, the real watcher under `SEASON_WIDE_FIELDS=left_out`, rebuilt at the
case's first moment and cycled there once (the first cycle writes every difference from the
copy it starts from: not a publish), then cycled at the case's second moment; the files and
the writes (Class A: the files, the index, its team part files and the live copies) of that
second cycle, against the design's figures.

  python -m matchday.season_file_volume --recording DIR --production DIR [--case NAME] [--out DIR]

`make season-file-volume DAY=2026-03-21` runs every case, each in a process of its own (one
rebuild of the whole season each), and prints a line a case:

  season-file-volume qualification: 1 score, 45 files (design 45), 64 writes (design 64): pass

A case passes when its files and writes are at most the design's: the figures are the
design's measured files and its counted writes, the bound the cost through the year rests on.
The exit status is 1 when any case does not pass. A case whose window holds another number of
scores than the design's stops before it runs (the recording is not the one measured).

`make season-file-volume DAY=2026-03-21 SEASON_WIDE_FIELDS=embedded` (`--value embedded`)
measures the same cases under production's writers before season-file ship 3 (the old fields
embedded, as the tick and a watcher started before ship 3 write them), with the second
cycle's purge addresses and requests and rows written, judged by no design figure:

  season-file-volume qualification (embedded): 1 score, <n> files, <n> writes, <n> purge addresses in <n> request, <n> rows written"""

import argparse
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Case:
    name: str
    first: datetime  # the moment the watcher is rebuilt and cycled once (TBA as of then)
    second: datetime  # the measured cycle's moment
    scores: int  # the scores appearing in (first, second]
    files: int  # the design's files
    writes: int  # the design's writes


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


# The details' "Counts" table: each case's window and its files and writes after the build.
CASES = (
    Case("qualification", _utc("2026-03-21T20:29:27"), _utc("2026-03-21T20:29:29"), 1, 45, 64),
    Case("cycle-30s", _utc("2026-03-21T19:09:59"), _utc("2026-03-21T19:10:29"), 3, 91, 117),
    Case("busy-5min", _utc("2026-03-21T19:08:59"), _utc("2026-03-21T19:13:59"), 22, 337, 384),
    Case("week-1", _utc("2026-03-07T20:37:39"), _utc("2026-03-07T20:37:41"), 1, 388, 437),
)
BY_NAME = {c.name: c for c in CASES}


def verdict(case: Case, files: int, writes: int, scores: int) -> str:
    """The case's line: its counts beside the design's, and whether both are within them."""
    ok = files <= case.files and writes <= case.writes
    return (f"season-file-volume {case.name}: {scores} score{'s' if scores != 1 else ''}, {files} files"
            f" (design {case.files}), {writes} writes (design {case.writes}): {'pass' if ok else 'FAIL'}")


def figures_line(case: Case, value: str, r: Dict[str, Any]) -> str:
    """The case's line under ``embedded`` (production's writers before season-file ship 3, the
    tick's and the watcher's alike): a measurement, judged by no design figure."""
    s, q = r["scores"], r["purge_requests"]
    return (f"season-file-volume {case.name} ({value}): {s} score{'s' if s != 1 else ''}, {r['files']} files,"
            f" {r['writes']} writes, {r['purge_addresses']} purge addresses in {q} request{'s' if q != 1 else ''},"
            f" {r['rows']} rows written")


def scores_between(rec: Any, case: Case) -> int:
    """The scores the recording shows appearing in (first, second], corrections included."""
    from matchday.contained_watcher import quiet
    from matchday.stand_in import timeline

    seen = timeline.appearances(rec, case.second.date(), quiet())
    return sum(1 for a in seen if case.first < a.at <= case.second)


def _purges(figures: Any) -> Tuple[int, int]:
    """The purge addresses and requests every cycle so far asked (`contained_real.Figures`)."""
    cycles = list(figures.cycles.values())
    return sum(c["purge_addresses"] for c in cycles), sum(c["purge_requests"] for c in cycles)


def measure(case: Case, recording: str, production: str, out: Path, log: Any, value: str = "left_out") -> Dict[str, Any]:
    """One case in this process: the real watcher's parts as the contained run makes them
    (`matchday.contained_watcher.real_setup`), the two cycles, the second one's counts."""
    from matchday.contained_watcher import SteppedClock, quiet, real_setup
    from matchday.recording import Recording

    from matchday.stand_in import disturb

    rec = Recording.open(recording)
    scores = scores_between(rec, case)
    if scores != case.scores:
        raise SystemExit(f"season-file-volume {case.name}: the recording shows {scores} scores in the window,"
                         f" the design measured {case.scores}: not the recording the design measured")
    # TBA's answers as of each moment, as the design measured them: no age at TBA's edge (the
    # stand-in otherwise serves each path a body up to 61 s old, drawn per minute, which would
    # move a score out of its case's window).
    disturb.edge_age_s = lambda seed, path, at: 0
    clock = SteppedClock(case.first.timestamp())
    parts = real_setup(rec, None, quiet(), Path(production), clock, out / "points", log)
    watcher = parts["watcher"]
    watcher.compare = lambda w, now: None
    watcher.start(clock.now_s())
    watcher.cycle(clock.now_s())
    watcher.w.drain()
    files, writes = watcher.w.files.files_written, watcher.w.files.class_a
    rows = watcher.w.rows.rows_written
    addresses, requests = _purges(parts["figures"])
    clock.now = case.second.timestamp()
    seen = watcher.w.cycle()["scores_seen"]
    watcher.w.drain()
    files, writes = watcher.w.files.files_written - files, watcher.w.files.class_a - writes
    rows = watcher.w.rows.rows_written - rows
    after_addresses, after_requests = _purges(parts["figures"])
    watcher.finish()
    if seen != case.scores:
        raise SystemExit(f"season-file-volume {case.name}: the watcher's cycle saw {seen} scores, the window"
                         f" holds {case.scores}: the counts would not be the case's")
    result = {"case": case.name, "value": value, "scores": seen, "files": files, "writes": writes,
              "purge_addresses": after_addresses - addresses, "purge_requests": after_requests - requests,
              "rows": rows, "design_files": case.files, "design_writes": case.writes}
    log(verdict(case, files, writes, seen) if value == "left_out" else figures_line(case, value, result))
    return result


def run_case(case: Case, recording: str, production: str, out: Path, value: str = "left_out") -> Dict[str, Any]:
    """`measure` inside the contained run's process settings, under `value`."""
    from matchday.contained_watcher import run_real

    return run_real(recording, out, lambda log: measure(case, recording, production, out, log, value), value,
                    log_name=f"{case.name}.{value}.log")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="matchday.season_file_volume", description=__doc__.split("\n\n")[0])
    ap.add_argument("--recording", required=True, help="make matchday-fetch's recording folder")
    ap.add_argument("--production", required=True, help="make matchday-fetch's folder of production's past seasons")
    ap.add_argument("--case", choices=sorted(BY_NAME), help="one case in this process; without, every case, one"
                    " process each")
    ap.add_argument("--out", help="where each case's log and result are written (default: a new folder)")
    ap.add_argument("--value", choices=("embedded", "left_out"), default="left_out",
                    help="the writers' SEASON_WIDE_FIELDS: left_out (the design's counts, judged) or embedded"
                    " (production's writers before season-file ship 3: measured, with purges and rows)")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="season-file-volume-"))
    out.mkdir(parents=True, exist_ok=True)
    if a.case is not None:
        result = run_case(BY_NAME[a.case], a.recording, a.production, out, a.value)
        (out / f"{a.case}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        return 0
    failed = False
    for case in CASES:
        # A process a case: each rebuilds the whole season, and none keeps the last one's state.
        done = subprocess.run([sys.executable, "-m", "matchday.season_file_volume", "--recording", a.recording,
                               "--production", a.production, "--case", case.name, "--out", str(out),
                               "--value", a.value])
        if done.returncode != 0:
            print(f"season-file-volume {case.name}: the run failed (exit {done.returncode}); its log"
                  f" {out / f'{case.name}.{a.value}.log'}")
            failed = True
            continue
        r = json.loads((out / f"{case.name}.json").read_text(encoding="utf-8"))
        if a.value == "embedded":
            print(figures_line(case, a.value, r))
            continue
        line = verdict(case, r["files"], r["writes"], r["scores"])
        print(line)
        failed = failed or line.endswith("FAIL")
    print(f"season-file-volume: logs in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
