"""The collector's cost in a process holding what a watcher holds (the past seasons, the seed,
two computed week-1 seasons): tracked objects, the time of one full collection, and the
week-1 build of every changed row (send.plan_publish then build, as Rows.changed does)
with and without gc.freeze, alternated, CPU time, several times."""
import gc
import json
import os
import sys
import time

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
    teams_a, objs_a = p.compute(w1["tba_a"], "w1a", w1["tba_b"], w1["day_start"], fresh_tba=True)
    teams_b, objs_b = p.compute(w1["tba_b"], "w1b", w1["tba_b"], w1["day_start"])
    from src.row_store import record, send
    from src.watcher.rows import names

    year = ms.SEASON
    tables = names(year, teams_a)
    empty = {t: record.Held(rows={}, inputs={}) for t in tables}
    plan_a = send.plan_publish(year, objs_a, teams_a, tables, empty)
    held = {}
    for t, tp in plan_a.items():
        keys = tp.candidates + tp.rebuild
        built = tp.build(keys) if keys else {}
        held[t] = record.Held(rows={k: r.h for k, r in built.items()}, inputs=dict(tp.inputs))
    from src.row_store import rows as rs

    dig_a = dict(rs._DIGESTED)
    out = {"tracked": len(gc.get_objects())}
    cs = []
    for _ in range(3):
        t = time.process_time()
        gc.collect()
        cs.append(time.process_time() - t)
    out["full_collection_cpu_s"] = [round(c, 3) for c in cs]
    print(out, flush=True)

    def cycle_b():
        g0 = gc.get_stats()[2]["collections"]
        h = {t: record.Held(rows=dict(v.rows), inputs=dict(v.inputs)) for t, v in held.items()}
        t0 = time.process_time()
        plan = send.plan_publish(year, objs_b, teams_b, tables, h)
        t1 = time.process_time()
        n = 0
        for t, tp in plan.items():
            keys = tp.candidates + tp.rebuild
            if keys:
                n += len(tp.build(keys))
        t2 = time.process_time()
        return {"plan_s": round(t1 - t0, 2), "build_s": round(t2 - t1, 2), "rows": n,
                "gen2": gc.get_stats()[2]["collections"] - g0}

    runs = []
    for i in range(3):
        rs._DIGESTED.clear()
        rs._DIGESTED.update(dig_a)
        r = cycle_b()
        r["frozen"] = False
        runs.append(r)
        print(r, flush=True)
        rs._DIGESTED.clear()
        rs._DIGESTED.update(dig_a)
        gc.collect()
        gc.freeze()
        r = cycle_b()
        r["frozen"] = True
        gc.unfreeze()
        runs.append(r)
        print(r, flush=True)
    out["runs"] = runs
    out["load"] = os.getloadavg()
    with open(f"{OUT}/gc_watcher.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
