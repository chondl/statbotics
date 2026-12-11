"""Summarise a ttfb.sh or miss.sh TSV: per (label, seq) the distribution of each phase
in milliseconds, cache status counts, edge locations, and the slowest samples.

Phases: dns = namelookup; tcp = connect - namelookup; tls = appconnect - connect;
wait = starttransfer - pretransfer (server wait, includes one round trip);
transfer = total - starttransfer; ttfb = starttransfer (from the start of the request).

Usage: python3 -I summarise.py IN.tsv [label_column]
"""
import csv
import statistics
import sys
from collections import Counter, defaultdict

path = sys.argv[1]
label_col = sys.argv[2] if len(sys.argv) > 2 else "label"
rows = list(csv.DictReader(open(path), delimiter="\t"))
groups = defaultdict(list)
for r in rows:
    try:
        float(r["ttfb"])
    except (KeyError, ValueError):
        continue
    groups[(r[label_col], r["seq"])].append(r)


def ms(x):
    return float(x) * 1000.0


def phases(r):
    dns, con, tls, pre, st, tot = (ms(r[k]) for k in ("dns", "connect", "tls", "pretransfer", "ttfb", "total"))
    if r.get("num_connects") == "0":
        return {"dns": 0.0, "tcp": 0.0, "tls": 0.0, "wait": st - pre, "transfer": tot - st, "ttfb": st}
    return {"dns": dns, "tcp": con - dns, "tls": tls - con, "wait": st - pre, "transfer": tot - st, "ttfb": st}


def pct(vals, p):
    v = sorted(vals)
    k = (len(v) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


print("| file | connection | n | phase | min | p10 | median | p90 | max |")
print("|---|---|---|---|---|---|---|---|---|")
for (label, seq), rs in groups.items():
    ph = [phases(r) for r in rs]
    for name in ("dns", "tcp", "tls", "wait", "transfer", "ttfb"):
        vals = [p[name] for p in ph]
        if max(vals) == 0:
            continue
        print(f"| {label} | {seq} | {len(vals)} | {name} | {min(vals):.0f} | {pct(vals, .1):.0f} | "
              f"{statistics.median(vals):.0f} | {pct(vals, .9):.0f} | {max(vals):.0f} |")
print()
print("| file | connection | cache status counts | edges | protocols |")
print("|---|---|---|---|---|")
for (label, seq), rs in groups.items():
    cs = Counter(r["cf_cache_status"] or "(none)" for r in rs)
    colo = Counter((r["cf_ray"].split("-")[-1] if r["cf_ray"] else "?") for r in rs)
    proto = Counter(r.get("http", "?") for r in rs)
    print(f"| {label} | {seq} | {dict(cs)} | {dict(colo)} | {dict(proto)} |")
print()
print("Slowest 3 samples by server wait per (file, connection):")
for (label, seq), rs in groups.items():
    srt = sorted(rs, key=lambda r: -phases(r)["wait"])[:3]
    desc = "; ".join(
        f"{r.get('utc')} wait {phases(r)['wait']:.0f} ttfb {phases(r)['ttfb']:.0f} {r['cf_cache_status']} "
        f"age={r.get('age') or '-'}" for r in srt)
    print(f"- {label} / {seq}: {desc}")
# Wait by cache status, across all files
print()
print("Server wait by cache status (all files, ms): status n median p90 max")
by = defaultdict(list)
for (label, seq), rs in groups.items():
    for r in rs:
        by[(label, r["cf_cache_status"] or "(none)")].append(phases(r)["wait"])
for (label, st), v in sorted(by.items()):
    print(f"- {label} {st}: n={len(v)} median {statistics.median(v):.0f} p90 {pct(v, .9):.0f} max {max(v):.0f}")
