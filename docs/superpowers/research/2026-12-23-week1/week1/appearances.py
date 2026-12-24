"""Every week-1 score's appearance at TBA (its post_result_time), from the recording, for the
days of week 1, and when each week-1 event's first match was scheduled relative to its
start date. Writes data/week1_appearances.json."""
import json
import os
import sys
from datetime import date, datetime, timezone

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())

from matchday.recording import Recording  # noqa: E402
from matchday.stand_in import timeline  # noqa: E402
from watcher_measure.steps import DIST  # noqa: E402


def main():
    rec = Recording.open(sys.argv[1])
    events = json.loads(rec.answer("events/2026")[1])
    week = {e["key"]: e.get("week") for e in events}
    out = {}
    for d in ("2026-03-05", "2026-03-06", "2026-03-07", "2026-03-08"):
        ap = timeline.appearances(rec, date.fromisoformat(d), DIST)
        w1 = [a for a in ap if week.get(a.event) == 0]  # TBA's week is 0-based
        out[d] = {"all": len(ap), "week1": len(w1),
                  "times": [a.at.timestamp() for a in ap if not a.correction],
                  "events": sorted({a.event for a in ap})}
        print(d, len(ap), len(w1), len(out[d]["events"]))
    with open(f"{OUT}/data/week1_appearances.json", "w") as f:
        json.dump(out, f)


if __name__ == "__main__":
    main()
