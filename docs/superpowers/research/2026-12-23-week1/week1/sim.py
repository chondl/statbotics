"""Steady-state lateness of week-1 rows in the API, simulated from step times, over the
recorded scores of Sat 2026-03-07 at real pace (data/week1_appearances.json).

A score appears at TBA at t; the watcher sees it at the first cycle whose ask is at least
t + age later (age: TBA's edge copy, uniform 0 to 61 s, and a worst case of 61 s for all).
A cycle that sees a week-1 score computes the season, plans and builds every changed row (N)
and renders the files; its rows go to the rows writer as the variant says. The rows writer
sends batches one at a time (or at the rate the variant gives) and the row store's answers
show a row 30 s after the publish holding it commits (the API Worker's cache).

Lateness, per score: own rows (the score's own 75 rows), and season-wide rows (the moment
every one of the N rows holds a value from a cycle that saw the score), plus 30 s.

Variants:
  as_built      rows built before render on the cycle's thread, both batches handed over
                after render; writer: own first (gives way at a batch boundary), a waiting
                season batch replaced by a newer one, the batch in flight finishes; one
                publish a batch handed over (its rows show at its commit).
  reordered     own rows built first and handed over at once; the rest built and handed over
                before render; writer as built.
  fifo_commit   reordered, and the writer keeps each pending row in its place in the queue
                when a newer value replaces it, and commits every batch.
Rates per variant from the arguments; see the findings for which figures are measured."""
import json
import random
import statistics
import sys

OUT = __import__("os").path.dirname(__import__("os").path.abspath(__file__))

HOSTS = {
    # ask, compute, plan, build ms/row, render (full render as built), all in seconds
    "fast": dict(ask=0.3, compute=2.5, plan=2.7, build_ms=0.31, render=18.7),
    "slow": dict(ask=0.3, compute=5.0, plan=5.4, build_ms=0.58, render=37.0),
}
CACHE = 30.0
INTERVAL = 30.0


def simulate(times, host, n_rows, variant, rate, batch, age_fn, own_rows=75, heavy_compute=1.0, render_scale=1.0):
    h = HOSTS[host]
    compute = h["compute"] * heavy_compute
    render = h["render"] * render_scale
    groups = max(1, -(-n_rows // batch))
    batch_s = batch / rate
    own_s = max(0.2, own_rows / rate)
    seen_at = sorted((t + age_fn(t), t) for t in times)
    # writer state
    committed = [0] * groups  # version (cycle) of each group's committed value
    events = []  # (time, kind, data)
    cycle = 0
    t = seen_at[0][0] - 5
    end = seen_at[-1][0] + 1200
    i = 0
    score_cycle = {}
    # writer: list of pending (kind, version, groups list) and in-flight
    wfree = t
    pending = []  # list of dicts {kind, version, groups(list in order)}
    own_done = {}  # version -> commit time
    season_commit_log = []  # (time, committed snapshot min over groups)
    min_version_time = {}  # version -> first time all groups >= version

    def writer_run(until):
        nonlocal wfree
        # process pending work until time `until` (handover times are pushed before calling)
        while pending and wfree < until:
            # own batches first
            pending.sort(key=lambda b: (0 if b["kind"] == "own" else 1, b["seq"]))
            b = pending[0]
            if b["kind"] == "own":
                if b["ready"] > wfree:
                    if any(p["kind"] == "season" and p["ready"] <= wfree for p in pending):
                        b = next(p for p in pending if p["kind"] == "season" and p["ready"] <= wfree)
                    else:
                        wfree = min(b["ready"], until) if b["ready"] < until else until
                        if wfree >= until:
                            return
                        continue
                if b["kind"] == "own":
                    wfree = max(wfree, b["ready"]) + own_s
                    own_done[b["version"]] = wfree
                    pending.remove(b)
                    continue
            season = [p for p in pending if p["kind"] == "season" and p["ready"] <= wfree]
            if not season:
                nxt = min(p["ready"] for p in pending)
                if nxt >= until:
                    return
                wfree = nxt
                continue
            b = season[0]
            # send one group of this batch
            g = b["groups"].pop(0)
            wfree += batch_s
            if variant == "fifo_commit":
                committed[g] = max(committed[g], b["version"])
            else:
                b.setdefault("sent", []).append(g)
            if not b["groups"]:
                pending.remove(b)
                if variant != "fifo_commit":
                    for gg in b["sent"]:
                        committed[gg] = max(committed[gg], b["version"])
            elif variant != "fifo_commit" and any(p["kind"] == "own" and p["ready"] <= wfree for p in pending):
                # gives way: commit what was sent; the rest waits again
                for gg in b["sent"]:
                    committed[gg] = max(committed[gg], b["version"])
                b["sent"] = []
            mv = min(committed)
            for v in range(1, mv + 1):
                min_version_time.setdefault(v, wfree)

    seq = 0
    while t < end:
        start = t
        cycle += 1
        ask_t = start + h["ask"]
        new = []
        while i < len(seen_at) and seen_at[i][0] <= start:
            new.append(seen_at[i][1])
            i += 1
        if new:
            for s in new:
                score_cycle[s] = cycle
            base = ask_t + compute + h["plan"] * n_rows / 17624
            if variant == "as_built":
                built = base + n_rows * h["build_ms"] / 1000
                proc_end = built + render
                own_ready = season_ready = proc_end
            else:
                own_ready = base + own_rows * h["build_ms"] / 1000
                season_ready = base + n_rows * h["build_ms"] / 1000
                proc_end = season_ready + render
            writer_run(own_ready)
            seq += 1
            pending.append({"kind": "own", "version": cycle, "ready": own_ready, "seq": seq})
            writer_run(season_ready)
            # a newer season batch takes its keys out of every waiting season batch
            if variant == "fifo_commit":
                queued = set()
                for p in pending:
                    if p["kind"] == "season":
                        p["version"] = cycle  # each queued group keeps its place, newest value
                        queued |= set(p["groups"])
                rest = [g for g in range(groups) if g not in queued]
                if rest:
                    seq += 1
                    pending.append({"kind": "season", "version": cycle, "ready": season_ready, "seq": seq,
                                    "groups": rest})
            else:
                for p in list(pending):
                    if p["kind"] == "season" and not p.get("sent"):
                        pending.remove(p)
                    elif p["kind"] == "season":
                        # in flight (partly sent): finishes as it is
                        pass
                seq += 1
                pending.append({"kind": "season", "version": cycle, "ready": season_ready, "seq": seq,
                                "groups": list(range(groups))})
            t = max(start + INTERVAL, proc_end)
        else:
            t = start + INTERVAL
        writer_run(t)
    writer_run(end + 3600)
    own_late, season_late = [], []
    for s, c in score_cycle.items():
        if c in own_done:
            own_late.append(own_done[c] + CACHE - s)
        if c in min_version_time:
            season_late.append(min_version_time[c] + CACHE - s)
    def summ(v):
        v = sorted(v)
        return {"n": len(v), "p50": round(v[len(v) // 2]), "p90": round(v[int(len(v) * 0.9)]),
                "p99": round(v[int(len(v) * 0.99)]), "max": round(v[-1])} if v else None
    return {"own": summ(own_late), "season": summ(season_late), "cycles": cycle}


def main():
    ap = json.load(open(f"{OUT}/data/week1_appearances.json"))
    times = sorted(ap["2026-03-07"]["times"])
    rnd = random.Random(7)
    ages = {t: rnd.uniform(0, 61) for t in times}
    out = {}
    cases = [("ordinary", 17624, 1.0, 1.0), ("heavy", 33850, 5.3, 1.33)]
    for case, n, hc, rs_ in cases:
        for host in ("fast", "slow"):
            for variant, rate, batch in [
                ("as_built", 800, 500),
                ("reordered", 800, 500),
                ("fifo_commit", 800, 500),
                ("fifo_commit", 3000, 1000),
                ("fifo_commit", 6000, 1000),
            ]:
                for agename, fn in (("age_uniform", lambda t: ages[t]), ("age_61", lambda t: 61.0)):
                    key = f"{case}/{host}/{variant}/{rate}rps/{agename}"
                    out[key] = simulate(times, host, n, variant, rate, batch, fn, heavy_compute=hc, render_scale=rs_)
                    print(key, json.dumps(out[key]), flush=True)
    with open(f"{OUT}/sim.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
