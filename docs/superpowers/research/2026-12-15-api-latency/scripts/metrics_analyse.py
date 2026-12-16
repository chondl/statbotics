"""Per-minute Cloud Monitoring figures, and their values in given windows.
Usage: python3 metrics_analyse.py [windows.json]"""
import collections
import datetime as dt
import json
import sys

M = "/tmp/claude-1000/s/048246113061/scratchpad/latency/raw/metrics/"
PT = dt.timezone(dt.timedelta(hours=-8))


def ts(s):
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() // 60)


def series(name, key=None):
    d = json.load(open(M + name + ".json"))
    out = collections.defaultdict(dict)  # label -> minute -> value
    for s in d["series"]:
        lab = key(s) if key else "all"
        for p in s.get("points", []):
            v = p["value"]
            v = v.get("doubleValue", v.get("int64Value"))
            if v is None and "distributionValue" in p["value"]:
                continue
            m = ts(p["interval"]["endTime"])
            out[lab][m] = max(out[lab].get(m, 0), float(v))
    return out


def merged(name, key=None):
    s = series(name, key)
    out = {}
    for lab, mv in s.items():
        for m, v in mv.items():
            out[m] = max(out.get(m, 0), v)
    return out


def q(xs, p):
    xs = sorted(xs)
    return xs[int((len(xs) - 1) * p)] if xs else float("nan")


cpu = merged("cpu_p99")
cpu50 = merged("cpu_p50")
mem = merged("mem_p99")
inst = series("instances", key=lambda s: s.get("metric", {}).get("labels", {}).get("state", "?"))
alloc = merged("cpu_alloc")
conc = merged("max_conc_p99")
startup = series("startup_p99", key=lambda s: s["resource"]["labels"]["revision_name"])

print("minutes with data: cpu", len(cpu), "mem", len(mem), "alloc", len(alloc))
for lab, mv in inst.items():
    c = collections.Counter(int(round(v)) for v in mv.values())
    print("instance_count state", lab, dict(sorted(c.items())))
print("cpu p99 per minute (max over revisions): p50 %.2f p90 %.2f p99 %.2f max %.2f" % (
    q(cpu.values(), .5), q(cpu.values(), .9), q(cpu.values(), .99), max(cpu.values())))
print("mem p99 per minute: p50 %.2f p90 %.2f p99 %.2f max %.2f" % (
    q(mem.values(), .5), q(mem.values(), .9), q(mem.values(), .99), max(mem.values())))
print("cpu allocation rate (vCPU-s per s, summed): p50 %.2f p90 %.2f max %.2f" % (
    q(alloc.values(), .5), q(alloc.values(), .9), max(alloc.values())))
print("allocated vCPU-seconds whole period: %.0f over %d minutes" % (sum(alloc.values()) * 60, len(alloc)))
print("max concurrency p99 per minute: p50 %.0f p90 %.0f max %.0f" % (
    q(conc.values(), .5), q(conc.values(), .9), max(conc.values())))
print("startup latency p99 per revision-minute (ms):",
      sorted(round(v) for mv in startup.values() for v in mv.values())[-15:])
mm = sorted(mem.items(), key=lambda kv: -kv[1])[:10]
print("highest memory minutes:", [(dt.datetime.fromtimestamp(m * 60, PT).strftime("%a %m-%d %H:%M"), round(v, 2)) for m, v in mm])

if len(sys.argv) > 1:
    wins = json.load(open(sys.argv[1]))
    for w in wins:
        a, b = int(w["start"] // 60), int(w["end"] // 60) + 1
        rng = range(a, b + 1)
        c = [cpu.get(m) for m in rng if m in cpu]
        c5 = [cpu50.get(m) for m in rng if m in cpu50]
        me = [mem.get(m) for m in rng if m in mem]
        ins = [inst.get("active", {}).get(m, 0) for m in rng]
        idle = [inst.get("idle", {}).get(m, 0) for m in rng]
        cc = [conc.get(m) for m in rng if m in conc]
        al = [alloc.get(m) for m in rng if m in alloc]
        print(f"{w['label']:40s} cpu99 max={max(c) if c else -1:.2f} med={q(c,.5) if c else -1:.2f} "
              f"cpu50 med={q(c5,.5) if c5 else -1:.2f} mem99 max={max(me) if me else -1:.2f} "
              f"active inst max={max(ins):.0f} idle max={max(idle):.0f} conc max={max(cc) if cc else -1:.0f} "
              f"alloc med={q(al,.5) if al else -1:.2f}")
