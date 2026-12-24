"""For the product option (g): how far a not-yet-played team's starting EPA moves over 5, 10 and
20 minutes of the recorded first Saturday (from 1 s after 2026miche_qm25), and how many
scores fall in each span."""
import json
import os
import sys
from datetime import timedelta

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
from watcher_measure import settings as ms  # noqa: E402

ms.apply()
from watcher_measure import steps  # noqa: E402


def main():
    fig = steps.Figures("local")
    p = steps.Pipeline(fig)
    p.load()
    p.seed()
    w1 = steps.day_moments(ms.WEEK1_DAY, match_key=ms.WEEK1_MATCH)
    from datetime import date

    from matchday.stand_in import timeline

    ap = timeline.appearances(steps.REC, date.fromisoformat(ms.WEEK1_DAY), steps.DIST)
    b = w1["tba_b"]
    _, objs0 = p.compute(b, "d0", b, w1["day_start"], fresh_tba=True)
    base = {k: ty.epa_start for k, ty in objs0[1].items() if ty.count == 0}
    out = {}
    for minutes in (5, 10, 20, 40):
        at = b + timedelta(minutes=minutes)
        _, objs = p.compute(at, f"d{minutes}", at, w1["day_start"])
        played_now = {k for k, ty in objs[1].items() if ty.count > 0}
        diffs = sorted(abs(objs[1][k].epa_start - v) for k, v in base.items() if k in objs[1] and k not in played_now)
        scores = sum(1 for a in ap if b < a.at <= at and not a.correction)
        out[minutes] = {"scores": scores, "teams": len(diffs), "median_abs": diffs[len(diffs) // 2],
                        "p90_abs": diffs[int(len(diffs) * 0.9)], "max_abs": diffs[-1],
                        "unchanged": sum(1 for d in diffs if d == 0),
                        "score_mean": [objs0[0].score_mean, objs[0].score_mean]}
        print(minutes, out[minutes], flush=True)
    with open(f"{OUT}/drift.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
