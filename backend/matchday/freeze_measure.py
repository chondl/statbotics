"""The freeze's time over the whole 2026 season, contained (the watcher-in-production details,
"The nightly pass on a watch day"): the real watcher rebuilt from `make matchday-fetch`'s
recording and production's past seasons at a moment when every 2026 event of the recording is
in (production's size for a live season: 1,514 recorded paths, less the 17 offseason events
whose scored matches carry no post time, which the stand-in cannot place: `posted_only`),
cycled twice, then the freeze asked as the grant asks it (``POST /freeze``), done by the
cycle's thread (`Calls.run_waiting`) and read back (``GET /freeze``).

  python -m matchday.freeze_measure --recording DIR --production DIR [--at ISO] [--out DIR]

`make freeze-measure DAY=2026-03-21` prints one line:

  freeze-measure: ask answered in <ms> ms; freeze <s> s (drain <s>, digests <s>, encode <s>,
  write <s>), <bytes> bytes; a cycle <s> s; held open the call would have waited up to <s> s,
  against the grant's 10 s

"Held open" is the cycle in progress, the pause after it (`WATCHER_CYCLE_S` less the cycle)
and the freeze: what a request waiting for the freeze would have waited at worst, the reason
the freeze is asked and then confirmed. Exit 1 when the ask is not answered within the grant's
call bound or the freeze is not read back done."""

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from matchday.recording import PathEntry, sha256

# The moment measured: the recorded 2026-12-07 at 02:40 PST, the observations' (every 2026
# event of the recording in, 2026isios scoring).
AT = datetime(2026, 12, 7, 10, 40, tzinfo=timezone.utc)
# The grant's bound on one call (watcher-starter/src/instance.ts CALL_MS).
CALL_S = 10.0
NIGHT = "2026-12-07"


def line(r: Dict[str, Any]) -> str:
    p = r["parts"]
    return (f"freeze-measure: ask answered in {r['ask_ms']} ms; freeze {r['freeze_s']} s (drain {p['drain_s']},"
            f" digests {p['digest_s']}, encode {p['encode_s']}, write {p['write_s']}), {p['bytes']} bytes;"
            f" a cycle {r['cycle_s']} s; held open the call would have waited up to {r['held_s']} s,"
            f" against the grant's {CALL_S:.0f} s")


def posted_only(rec: Any) -> Tuple[Any, List[str]]:
    """The recording without the events whose scored matches carry no post time (17 offseason
    events after March 2026, about 500 matches: the stand-in refuses to place them,
    `timeline.Unposted`, at any moment after the first of them starts, 2026isrtp on Sat
    2026-04-03), left out of the season's event list with their paths; and their keys. The rest
    of the whole season is measured as recorded."""
    from matchday.recording import Manifest, Recording

    season = rec.manifest.season
    listed = rec.json(f"events/{season}")
    unposted = []
    for e in listed:
        path = f"event/{e['key']}/matches"
        if path not in rec.manifest.paths or rec.manifest.paths[path].status != 200:
            continue
        if any(m["alliances"]["red"]["score"] >= 0 and not m.get("post_result_time") for m in rec.json(path)):
            unposted.append(e["key"])
    gone = {f"event/{k}/" for k in unposted}
    bodies = {p: rec.answer(p)[1] for p in rec.paths() if not any(p.startswith(g) for g in gone)}
    bodies[f"events/{season}"] = json.dumps([e for e in listed if e["key"] not in unposted]).encode("utf-8")
    m = rec.manifest
    paths = {p: (PathEntry(m.paths[p].status, sha256(b)) if p == f"events/{season}" else m.paths[p])
             for p, b in bodies.items()}
    return Recording(Manifest(m.season, m.fetched_at, m.recorder, m.answer_ms, paths), bodies), unposted


def measure(recording: str, production: str, at: datetime, out: Path, log: Any) -> Dict[str, Any]:
    """In this process: the real watcher's parts as the contained run makes them, two cycles,
    the freeze asked, done and read back."""
    from matchday.contained_watcher import SteppedClock, quiet, real_setup
    from matchday.recording import Recording
    from matchday.stand_in import disturb
    from src.watcher import server

    rec, unposted = posted_only(Recording.open(recording))
    log(f"freeze-measure: the season without {len(unposted)} events whose scores carry no post time:"
        f" {', '.join(unposted)}")
    disturb.edge_age_s = lambda seed, path, at: 0
    clock = SteppedClock(at.timestamp())
    parts = real_setup(rec, None, quiet(), Path(production), clock, out / "points", log)
    watcher = parts["watcher"]
    watcher.compare = lambda w, now: None
    watcher.start(clock.now_s())
    watcher.cycle(clock.now_s())
    watcher.w.drain()
    clock.now += 30
    began = time.monotonic()
    watcher.w.cycle()
    cycle_s = time.monotonic() - began
    calls = server.Calls()
    began = time.monotonic()
    status, asked = server.answer(watcher.w, calls, "POST", "/freeze", json.dumps({"night": NIGHT}).encode())
    ask_ms = (time.monotonic() - began) * 1000
    calls.run_waiting()
    _, state = server.answer(watcher.w, calls, "GET", "/freeze", b"")
    w = watcher.w
    freeze = dict(w.last_freeze)
    result = {
        "at": at.isoformat(), "ask_status": status, "asked": asked, "state": state, "left_out": unposted,
        "ask_ms": round(ask_ms, 1), "cycle_s": round(cycle_s, 1), "freeze_s": freeze["freeze_s"],
        "parts": {k: freeze[k] for k in ("drain_s", "digest_s", "encode_s", "write_s", "bytes")},
        # The cycle in progress, the pause after it to the next cycle's start, then the freeze.
        "held_s": round(max(cycle_s, float(w.s.cycle_s)) + float(freeze["freeze_s"]), 1),
        "answers": len(w.answers.held), "rows": sum(len(w.rows.hashes(y)) for y in w.years()),
    }
    watcher.finish()
    log(line(result))
    return result


def main(argv: Optional[List[str]] = None) -> int:
    from matchday.contained_watcher import run_real

    ap = argparse.ArgumentParser(prog="matchday.freeze_measure", description=__doc__.split("\n\n")[0])
    ap.add_argument("--recording", required=True, help="make matchday-fetch's recording folder")
    ap.add_argument("--production", required=True, help="make matchday-fetch's folder of production's past seasons")
    ap.add_argument("--at", default=AT.isoformat(), help="the rehearsal clock's moment (default: the observations')")
    ap.add_argument("--out", help="where the log and result are written (default: a new folder)")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="freeze-measure-"))
    out.mkdir(parents=True, exist_ok=True)
    at = datetime.fromisoformat(a.at)
    result = run_real(a.recording, out, lambda log: measure(a.recording, a.production, at, out, log), "embedded",
                      log_name="freeze.log")
    (out / "freeze.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(line(result))
    print(f"freeze-measure: {result['answers']} answers held, {result['rows']} rows; log in {out / 'freeze.log'}")
    ok = result["ask_ms"] / 1000 < CALL_S and result["state"].get("state") == "frozen"
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
