"""Does the garbage collector's full pass over a large held heap slow the row build?
Builds the week-1 rows of B (as build_some) three times: in a small process, with a held heap
of N small objects (the watcher holds the seed, the past seasons, the season's objects), and
with that heap frozen out of the collector (gc.freeze), as send._collector_frozen does for the
tick's publish step but Rows.changed does not."""
import gc
import json
import os
import pickle
import sys
import time

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())

from src.row_store import boards, rows as rs  # noqa: E402


def build_all(objs_b, ref_b, order):
    year = objs_b[0].year
    index = {t: rs.season_index(objs_b, t) for t in ("year", "events", "team_years", "team_events", "matches")}
    best = None
    for _ in range(3):
        t = time.process_time()
        n = 0
        for table, rws in ref_b.items():
            if table == "teams" or not rws:
                continue
            got = rs.build_some(year, table, [index[table][k] for k in rws], objs_b, order if table == "matches" else None)
            n += len(got)
        s = time.process_time() - t
        best = s if best is None else min(best, s)
    return n, best


def main():
    state = pickle.load(open(f"{OUT}/data/state.pkl", "rb"))
    _, objs_b = state["b"]
    ref_b = pickle.load(open(f"{OUT}/data/rows.pkl", "rb"))["b"]
    order = boards.season_order(objs_b[0].year, objs_b)
    out = {"gc_threshold": gc.get_threshold(), "tracked_before": len(gc.get_objects())}
    n, s = build_all(objs_b, ref_b, order)
    out["small_heap"] = {"rows": n, "s": round(s, 2)}
    print(out, flush=True)
    held = [{"a": i, "b": [i, i + 1], "c": (str(i),)} for i in range(int(sys.argv[1]))]
    out["held_objects_tracked"] = len(gc.get_objects())
    n, s = build_all(objs_b, ref_b, order)
    out["large_heap"] = {"rows": n, "s": round(s, 2), "gen2_collections": gc.get_stats()[2]["collections"]}
    print(out, flush=True)
    gc.collect()
    gc.freeze()
    n, s = build_all(objs_b, ref_b, order)
    out["large_heap_frozen"] = {"rows": n, "s": round(s, 2)}
    gc.unfreeze()
    out["load"] = os.getloadavg()
    print(json.dumps(out), flush=True)
    with open(f"{OUT}/gc_check.json", "w") as f:
        json.dump(out, f, indent=1)
    del held


if __name__ == "__main__":
    main()
