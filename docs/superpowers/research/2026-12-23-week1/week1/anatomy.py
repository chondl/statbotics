"""Week-1 cycle anatomy on this machine, with the pipeline's own code (watcher_measure's
Pipeline over the recorded season, the watcher's own Rows class, the suite's fake row store).

Run from backend/ (uv run --directory backend ...). Writes:
  data/state.pkl      objs and teams of week 1 at A (1 s before 2026miche_qm25) and B (1 s after)
  data/rows.pkl       every row at A and B: table -> k -> (cols, body, h)
  anatomy.json        timings
"""
import cProfile
import gc
import io
import json
import os
import pickle
import pstats
import sys
import time

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())

from watcher_measure import settings as ms  # noqa: E402

ms.apply()
from watcher_measure import steps  # noqa: E402

R = {}


def put(k, v):
    R[k] = v
    print("ANATOMY", k, json.dumps(v)[:800], flush=True)


def main():
    t0 = time.perf_counter()
    fig = steps.Figures("local")
    p = steps.Pipeline(fig)
    p.load()
    p.seed()
    put("load_seed_s", round(time.perf_counter() - t0, 2))
    w1 = steps.day_moments(ms.WEEK1_DAY, match_key=ms.WEEK1_MATCH)
    put("moments", {k: str(v) for k, v in w1.items() if k != "playing"} | {"playing": len(w1["playing"])})
    teams_a, objs_a = p.compute(w1["tba_a"], "w1a", w1["tba_b"], w1["day_start"], fresh_tba=True)
    teams_b, objs_b = p.compute(w1["tba_b"], "w1b", w1["tba_b"], w1["day_start"])
    # a second B, as the watcher's next cycle computes (warm)
    teams_b2, objs_b2 = p.compute(w1["tba_b"], "w1b2", w1["tba_b"], w1["day_start"])
    del teams_b2, objs_b2
    gc.collect()
    put("figures", fig.data["figures"])

    from src.row_store import record, send
    from src.row_store.client import RowStoreClient
    from src.watcher.rows import Rows, names

    p.mount_row_store()
    client = RowStoreClient(os.environ["ROW_STORE_URL"], os.environ["ROW_STORE_TOKEN"], send.STORE)
    rows = Rows(client, 1000, 0.0)
    year = ms.SEASON
    tables = names(year, teams_a)
    for t in tables:
        rows.planned[(year, t)] = record.Held(rows={}, inputs={})
        rows.written[(year, t)] = record.Held(rows={}, inputs={})

    # A: every row built (the rebuild's first plan)
    t = time.perf_counter()
    changed_a = rows.changed(year, objs_a, teams_a)
    put("rebuild_all_rows", {"rows": len(changed_a), "s": round(time.perf_counter() - t, 2)})
    from src.watcher.writers import SEASON, Batch

    t = time.perf_counter()
    out = rows.write(Batch(SEASON, 1, dict(changed_a)))
    put("send_all_rows_fake_1000", {"written": len(out.written), "s": round(time.perf_counter() - t, 2)})

    # B: the plan (digests) and the build, timed apart, as Rows.changed does them
    held = {tb: rows.planned[(year, tb)] for tb in tables}
    t = time.perf_counter()
    plan = send.plan_publish(year, objs_b, teams_b, tables, held)
    plan_s = time.perf_counter() - t
    build = {}
    built_b = {}
    for tb, tp in plan.items():
        keys = tp.candidates + tp.rebuild
        t = time.perf_counter()
        got = tp.build(keys) if keys else {}
        build[tb] = {"candidates": len(keys), "s": round(time.perf_counter() - t, 3)}
        built_b[tb] = got
    changed_n = {tb: sum(1 for k, r in built_b[tb].items() if held[tb].rows.get(k) != r.h) for tb in tables}
    put("week1_plan_s", round(plan_s, 3))
    put("week1_build", build)
    put("week1_changed", changed_n)
    put("week1_changed_total", sum(changed_n.values()))

    # profile a build of every changed row of each table, cumulative by function
    pr = cProfile.Profile()
    pr.enable()
    for tb, tp in plan.items():
        keys = [k for k in tp.candidates if held[tb].rows.get(k) != built_b[tb][k].h]
        if keys:
            tp.build(keys)
    pr.disable()
    s = io.StringIO()
    # strip_dirs: a profile names modules, never the folders they were run from.
    pstats.Stats(pr, stream=s).strip_dirs().sort_stats("cumulative").print_stats(45)
    with open(f"{OUT}/profile_build.txt", "w") as f:
        f.write(s.getvalue())
    s = io.StringIO()
    pstats.Stats(pr, stream=s).strip_dirs().sort_stats("tottime").print_stats(40)
    with open(f"{OUT}/profile_build_tottime.txt", "w") as f:
        f.write(s.getvalue())

    # the plan profiled too
    rows2 = {tb: record.Held(rows=dict(held[tb].rows), inputs=dict(held[tb].inputs)) for tb in tables}
    pr = cProfile.Profile()
    pr.enable()
    send.plan_publish(year, objs_b, teams_b, tables, rows2)
    pr.disable()
    s = io.StringIO()
    pstats.Stats(pr, stream=s).strip_dirs().sort_stats("cumulative").print_stats(30)
    with open(f"{OUT}/profile_plan.txt", "w") as f:
        f.write(s.getvalue())

    # request sizes
    import gzip
    import zlib

    from src.row_store.client import dumps, rows_body

    sizes = {}
    for tb in tables:
        ups = [r for k, r in built_b[tb].items() if held[tb].rows.get(k) != r.h]
        if not ups:
            continue
        chunk = ups[:1000]
        body = dumps(rows_body(tb, chunk, [])).encode()
        t = time.perf_counter()
        gz = gzip.compress(body, 6)
        gz_s = time.perf_counter() - t
        sizes[tb] = {"rows": len(chunk), "bytes": len(body), "gzip6": len(gz), "gzip_s": round(gz_s, 3),
                     "per_row_bytes": len(body) // len(chunk), "zlib1": len(zlib.compress(body, 1))}
    put("batch_sizes", sizes)

    # keep the state and the rows for later experiments
    with open(f"{OUT}/data/state.pkl", "wb") as f:
        pickle.dump({"a": (teams_a, objs_a), "b": (teams_b, objs_b)}, f, protocol=5)
    rows_a = {}
    for (y, tb, k), (row, tag) in changed_a.items():
        rows_a.setdefault(tb, {})[k] = (row.cols, row.body, row.h)
    rows_b = {tb: {k: (r.cols, r.body, r.h) for k, r in built_b[tb].items()} for tb in tables}
    with open(f"{OUT}/data/rows.pkl", "wb") as f:
        pickle.dump({"a": rows_a, "b": rows_b}, f, protocol=5)

    # B's send through the fake, 1000 a batch, no pause; then 500 with 0.05 s
    changed_b = {(year, tb, k): (r, plan[tb].inputs[k]) for tb in tables for k, r in built_b[tb].items()
                 if held[tb].rows.get(k) != r.h}
    for tb in tables:
        for k, r in built_b[tb].items():
            held[tb].rows[k] = r.h
            held[tb].inputs[k] = plan[tb].inputs[k]
    t = time.perf_counter()
    out = rows.write(Batch(SEASON, 2, dict(changed_b)))
    put("send_week1_fake_1000_nopause", {"written": len(out.written), "s": round(time.perf_counter() - t, 2)})
    put("load_end", os.getloadavg())
    with open(f"{OUT}/anatomy.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


if __name__ == "__main__":
    main()
