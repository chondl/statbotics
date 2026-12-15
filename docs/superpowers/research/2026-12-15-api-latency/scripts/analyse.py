"""Analyse statbotics-api request logs. Usage: python3 analyse.py > out.txt"""
import bisect
import collections
import csv
import datetime as dt
import glob
import json
import re
import sys
from urllib.parse import urlsplit

RAW = "/tmp/claude-1000/s/048246113061/scratchpad/latency/raw"
OUTJSON = "/tmp/claude-1000/s/048246113061/scratchpad/latency/summary.json"
PT = dt.timezone(dt.timedelta(hours=-8))  # PST covers the whole period (Nov 15 - Dec 15)


def parse_ts(s):
    s = s.rstrip("Z")
    if "." in s:
        a, b = s.split(".")
        s = a + "." + b[:6]
    return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp()


def pt(t, fmt="%a %m-%d %H:%M"):
    return dt.datetime.fromtimestamp(t, PT).strftime(fmt)


FAMILIES = {
    "team": "/v3/team", "teams": "/v3/teams", "team_year": "/v3/team_year(s)",
    "team_years": "/v3/team_year(s)", "event": "/v3/event(s)", "events": "/v3/event(s)",
    "team_event": "/v3/team_event(s)", "team_events": "/v3/team_event(s)",
    "match": "/v3/match(es)", "matches": "/v3/match(es)", "team_match": "/v3/team_match(es)",
    "team_matches": "/v3/team_match(es)", "year": "/v3/year(s)", "years": "/v3/year(s)",
}
PIPE = {
    "/v3/site/update_curr_year": "tick",
    "/v3/data/update_curr_year": "cycle-current",
    "/v3/data/update_curr_year_debug": "cycle-current",
    "/v3/data/reset_curr_year": "cycle-current (full)",
    "/v3/data/update_trailing_year": "cycle-trailing",
    "/v3/data/close_trailing_year": "cycle-trailing",
    "/v3/data/gc_blobs": "job-blob-collection",
    "/v3/data/revalidate_tba": "job-tba-sweep",
    "/v3/data/refresh_teams": "job-team-refresh",
    "/v3/data/update_icons": "job-icon-update",
    "/v3/data/reset_all_years": "reset-all-years",
}


def classify(path):
    p = path.rstrip("/") or "/"
    if p in PIPE:
        return "pipeline", PIPE[p]
    if p.startswith("/v3/data/failures"):
        return "failure check", "failure check"
    if p.startswith("/v3/data"):
        return "pipeline", "other /v3/data"
    if p.startswith("/v3/site/noteworthy_matches"):
        return "filtered page", "Noteworthy"
    if p.startswith("/v3/site/upcoming_matches"):
        return "filtered page", "Upcoming Matches"
    if p.startswith("/v3/site"):
        return "other", "/v3/site page routes (retired)"
    if p in ("/info", "/v3/info"):
        return "info", "/info"
    if p.startswith("/v3/"):
        seg = p.split("/")[2]
        if seg in FAMILIES:
            return "api", FAMILIES[seg]
        return "other", "other /v3"
    if p == "/v3":
        return "other", "other /v3"
    return "other", "static/other"


def pct(xs, q):
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * q
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def stats(rows):
    lat = sorted(r[1] for r in rows)
    n = len(lat)
    if n == 0:
        return None
    e5 = sum(1 for r in rows if r[2] >= 500)
    e429 = sum(1 for r in rows if r[2] == 429)
    return dict(n=n, p50=pct(lat, .5), p90=pct(lat, .9), p99=pct(lat, .99), max=lat[-1],
                s5xx=e5 / n, s429=e429 / n)


def fmt_stats(name, s):
    if not s:
        return f"{name:34s} n=0"
    return (f"{name:34s} n={s['n']:7d} p50={s['p50']:7.3f} p90={s['p90']:7.3f} "
            f"p99={s['p99']:8.2f} max={s['max']:8.1f} 5xx={100*s['s5xx']:5.2f}% "
            f"429={100*s['s429']:5.2f}%")


def load():
    rows = []
    for f in sorted(glob.glob(RAW + "/requests/*.csv")):
        with open(f, newline="") as fh:
            for rec in csv.reader(fh):
                # The visitor's address is never pulled (pull.py): nothing here needs it.
                if len(rec) < 9:
                    continue
                ts, lat, status, method, url, ua, inst, rev, size = rec[:9]
                try:
                    t = parse_ts(ts)
                    l = float(lat.rstrip("s")) if lat else 0.0
                    st = int(status) if status else 0
                except ValueError:
                    continue
                u = urlsplit(url)
                rows.append([t, l, st, u.path, u.query, ua, inst[:12], rev,
                             int(size) if size.isdigit() else 0, method])
    rows.sort(key=lambda r: r[0])
    # dedupe (overlapping pulls)
    out, seen = [], set()
    for r in rows:
        k = (r[0], r[3], r[4], r[6], r[1])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def main():
    global OUTJSON
    rows = load()
    if len(sys.argv) > 1:
        cut = parse_ts(sys.argv[1])
        rows = [r for r in rows if r[0] >= cut]
        OUTJSON = OUTJSON.replace(".json", "-since.json")
    t0, t1 = rows[0][0], rows[-1][0]
    print(f"rows {len(rows)} from {pt(t0)} to {pt(t1)} PT")
    for r in rows:
        r.extend(classify(r[3]))  # r[10]=cls r[11]=fam
    summary = {}

    # instances
    first_seen = {}
    for r in rows:
        first_seen.setdefault(r[6], r[0])
    print(f"distinct instances {len(first_seen)}")
    per_inst_first = {}
    for r in rows:
        if r[6] not in per_inst_first:
            per_inst_first[r[6]] = r
    cold = [r for r in per_inst_first.values()]
    cold_lat = sorted(r[1] for r in cold)
    print(f"first request of each instance: n={len(cold)} p50={pct(cold_lat,.5):.2f} "
          f"p90={pct(cold_lat,.9):.2f} max={cold_lat[-1]:.1f}")
    # instances alive per minute (span first..last request)
    span = {}
    for r in rows:
        a = span.setdefault(r[6], [r[0], r[0] + r[1]])
        a[1] = max(a[1], r[0] + r[1])
    mins = collections.Counter()
    for a, b in span.values():
        for m in range(int(a // 60), int(b // 60) + 1):
            mins[m] += 1
    dist = collections.Counter(mins.values())
    print("minutes by number of instances with a request in flight or seen:", dict(sorted(dist.items())))

    # pipeline intervals per instance
    pipe = collections.defaultdict(list)
    for r in rows:
        if r[10] == "pipeline":
            pipe[r[6]].append((r[0], r[0] + r[1], r[11], r[1], r[4]))
    for k in pipe:
        pipe[k].sort()
    starts = {k: [iv[0] for iv in v] for k, v in pipe.items()}
    allpipe = sorted(iv for v in pipe.values() for iv in v)
    allstarts = [iv[0] for iv in allpipe]

    def open_sources(r, same_instance=True, min_dur=0.0):
        t = r[0]
        if same_instance:
            ivs, ss = pipe.get(r[6], []), starts.get(r[6], [])
        else:
            ivs, ss = allpipe, allstarts
        j = bisect.bisect_right(ss, t)
        i = bisect.bisect_left(ss, t - 3700)
        out = []
        for iv in ivs[i:j]:
            if iv[0] <= t < iv[1] and iv[3] >= min_dur and iv[0] != t:
                out.append(iv)
        return out

    # classes
    print("\n== Latency by class (whole period) ==")
    by = collections.defaultdict(list)
    for r in rows:
        by[(r[10], r[11])].append(r)
    cls_rows = collections.defaultdict(list)
    for r in rows:
        cls_rows[r[10]].append(r)
    summary["classes"] = {}
    for c in ["api", "filtered page", "info", "failure check", "other", "pipeline"]:
        s = stats(cls_rows[c])
        summary["classes"][c] = s
        print(fmt_stats("CLASS " + c, s))
        for (cc, fam), rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
            if cc == c:
                s2 = stats(rs)
                summary["classes"][c + "|" + fam] = s2
                print(fmt_stats("   " + fam, s2))

    # pipeline per source extra: durations
    print("\n== Pipeline requests by source: status counts ==")
    for (cc, fam), rs in sorted(by.items()):
        if cc != "pipeline":
            continue
        sc = collections.Counter(r[2] for r in rs)
        print(f"   {fam:24s} {dict(sc)}")

    # state: heavy run open (same instance), pipeline min duration
    api = [r for r in rows if r[10] in ("api", "filtered page", "info", "failure check", "other")]
    for r in api:
        srcs = open_sources(r)
        r.append(srcs)  # r[12]
        heavy = [iv for iv in srcs if iv[2] != "tick" or iv[3] > 30]
        r.append(bool(srcs))  # r[13] any pipeline request open
        r.append(heavy)  # r[14]
    print("\n== State split (same instance): any pipeline request open at the request's start ==")
    summary["state"] = {}
    for label, sel in [("public API", lambda r: r[10] == "api"),
                       ("filtered page", lambda r: r[10] == "filtered page"),
                       ("info", lambda r: r[10] == "info"),
                       ("failure check", lambda r: r[10] == "failure check")]:
        a = [r for r in api if sel(r) and r[13]]
        b = [r for r in api if sel(r) and not r[13]]
        summary["state"][label] = {"open": stats(a), "none": stats(b)}
        print(fmt_stats(label + " | open", stats(a)))
        print(fmt_stats(label + " | none", stats(b)))
    print("\n  public API by family, open / none")
    fams = sorted({r[11] for r in api if r[10] == "api"})
    for fam in fams:
        a = [r for r in api if r[11] == fam and r[13]]
        b = [r for r in api if r[11] == fam and not r[13]]
        summary["state"]["fam|" + fam] = {"open": stats(a), "none": stats(b)}
        print(fmt_stats("  " + fam + " | open", stats(a)))
        print(fmt_stats("  " + fam + " | none", stats(b)))
    print("\n  public API by which source was open (a request can count under several)")
    srcrows = collections.defaultdict(list)
    for r in api:
        if r[10] != "api" and r[10] != "filtered page":
            continue
        names = {iv[2] if not (iv[2] == "tick" and iv[3] > 30) else "tick (>30 s)" for iv in r[12]}
        if not names:
            srcrows["none"].append(r)
        for nme in names:
            srcrows[nme].append(r)
    summary["by_source"] = {}
    for k, v in sorted(srcrows.items(), key=lambda kv: -len(kv[1])):
        summary["by_source"][k] = stats(v)
        print(fmt_stats("  " + k, stats(v)))
    # only-ticks short
    a = [r for r in api if r[10] == "api" and r[13] and not r[14]]
    print(fmt_stats("  only short ticks open", stats(a)))
    a = [r for r in api if r[10] == "api" and r[14]]
    print(fmt_stats("  a non-tick run (or tick>30s) open", stats(a)))
    summary["state"]["heavy"] = stats(a)
    summary["state"]["only_short_ticks"] = stats([r for r in api if r[10] == "api" and r[13] and not r[14]])

    # any-instance state (cross-instance)
    a = [r for r in api if r[10] == "api" and not r[13] and open_sources(r, same_instance=False, min_dur=5)]
    print(fmt_stats("  public API, run open on ANOTHER instance only", stats(a)))

    # per day public API
    print("\n== Per day (PT), public API ==")
    perday = collections.defaultdict(list)
    for r in api:
        if r[10] == "api":
            perday[pt(r[0], "%a %m-%d")].append(r)
    summary["per_day"] = {}
    for d in sorted(perday, key=lambda d: d[4:]):
        rs = perday[d]
        s = stats(rs)
        so = stats([r for r in rs if r[13]])
        summary["per_day"][d] = s
        print(fmt_stats(d, s), "| open:", (f"n={so['n']} p50={so['p50']:.2f} p90={so['p90']:.2f}" if so else "-"))

    # worst minutes
    print("\n== Worst minutes: public API + filtered pages, p90 by start minute, n>=5 ==")
    bym = collections.defaultdict(list)
    for r in api:
        if r[10] in ("api", "filtered page"):
            bym[int(r[0] // 60)].append(r)
    scored = []
    for m, rs in bym.items():
        if len(rs) >= 5:
            lat = sorted(x[1] for x in rs)
            scored.append((pct(lat, .9), m, rs))
    scored.sort(reverse=True)
    worst = []
    for p90, m, rs in scored[:40]:
        srcs = collections.Counter()
        for r in rs:
            for iv in r[12]:
                srcs[f"{iv[2]}@{pt(iv[0], '%H:%M:%S')}({iv[3]:.0f}s)"] += 1
        insts = {r[6] for r in rs}
        worst.append(dict(minute=pt(m * 60), p90=p90, n=len(rs), instances=len(insts), open=list(srcs)[:4]))
        print(f"  {pt(m*60)} p90={p90:7.1f} n={len(rs):3d} inst={len(insts)} open={list(srcs)[:4]}")
    summary["worst"] = worst

    # episodes: contiguous slow periods (>=10 s requests), group by 10-minute gaps
    print("\n== Episodes: runs of public-API requests >= 10 s (gap < 10 min) ==")
    slow = [r for r in api if r[10] in ("api", "filtered page") and r[1] >= 10]
    api_t = [r[0] for r in api]
    eps = []
    for r in slow:
        if eps and r[0] - eps[-1]["end"] < 600:
            e = eps[-1]
            e["end"] = max(e["end"], r[0])
            e["rows"].append(r)
        else:
            eps.append({"start": r[0], "end": r[0], "rows": [r]})
    summary["episodes"] = []
    for e in eps:
        rs = e["rows"]
        srcs = collections.Counter()
        for r in rs:
            for iv in r[12]:
                srcs[f"{iv[2]}@{pt(iv[0], '%H:%M')}({iv[3]:.0f}s)"] += 1
        lat = sorted(r[1] for r in rs)
        lo = bisect.bisect_left(api_t, e["start"] - 1)
        hi = bisect.bisect_right(api_t, e["end"] + 1)
        tot = [r for r in api[lo:hi] if r[10] in ("api", "filtered page")]
        newi = [(pt(t, "%H:%M:%S"), i[:6]) for i, t in first_seen.items()
                if e["start"] - 300 <= t <= e["end"] + 60]
        revs = sorted({r[7] for r in rs})
        st = collections.Counter(r[2] for r in rs)
        rec = dict(start=pt(e["start"]), end=pt(e["end"], "%H:%M"), slow=len(rs), all=len(tot),
                   max=lat[-1], p50slow=pct(lat, .5), insts=len({r[6] for r in rs}),
                   open=[k for k, _ in srcs.most_common(4)], new_instances=newi, revisions=revs,
                   statuses=dict(st), start_t=e["start"], end_t=e["end"] + max(r[1] for r in rs))
        summary["episodes"].append(rec)
        print(f"  {rec['start']}-{rec['end']} slow={rec['slow']}/{rec['all']} max={rec['max']:.0f} "
              f"medslow={rec['p50slow']:.0f} inst={rec['insts']} open={rec['open']} "
              f"new={rec['new_instances']} st={rec['statuses']}")

    # thresholds per day
    days = (t1 - t0) / 86400
    print(f"\n== Threshold counts per day (period {days:.2f} days), all non-pipeline requests ==")
    ths = [0.25, 0.5, 1, 2, 3, 5, 10, 30]
    summary["thresholds"] = {"days": days}
    groups = collections.defaultdict(list)
    for r in api:
        groups["ALL non-pipeline"].append(r)
        groups[r[10] if r[10] != "api" else r[11]].append(r)
        groups["ALL | open" if r[13] else "ALL | none"].append(r)
        fam = r[10] if r[10] != "api" else r[11]
        groups[fam + (" | open" if r[13] else " | none")].append(r)
        if r[10] == "api":
            groups["public API"].append(r)
            groups["public API | open" if r[13] else "public API | none"].append(r)
    for g in sorted(groups, key=lambda g: -len(groups[g])):
        rs = groups[g]
        c = [sum(1 for r in rs if r[1] > th) / days for th in ths]
        summary["thresholds"][g] = dict(zip(map(str, ths), c), total=len(rs) / days)
        print(f"  {g:28s} total/day={len(rs)/days:8.0f} " + " ".join(f">{th}s:{x:7.1f}" for th, x in zip(ths, c)))
    # threshold per day excluding the frozen episodes (latency >= 60)
    # concurrency: in-flight at start
    print("\n== In flight at start (same instance), for slow (>2 s) vs fast public API ==")
    ev = collections.defaultdict(list)
    for r in rows:
        ev[r[6]].append(r)
    infl = {}
    for k, rs in ev.items():
        ends = []
        for r in rs:  # sorted by start
            while ends and ends[0] <= r[0]:
                import heapq
                heapq.heappop(ends)
            infl[id(r)] = len(ends)
            import heapq
            heapq.heappush(ends, r[0] + r[1])
    for lab, sel in [("fast <=2 s", lambda r: r[1] <= 2), ("slow >2 s", lambda r: r[1] > 2)]:
        xs = sorted(infl[id(r)] for r in api if r[10] == "api" and sel(r))
        print(f"  {lab}: n={len(xs)} median in flight={pct(xs,.5):.0f} p90={pct(xs,.9):.0f} max={xs[-1] if xs else 0}")
    xs = sorted(infl.values())
    print(f"  all requests: p50={pct(xs,.5):.0f} p90={pct(xs,.9):.0f} p99={pct(xs,.99):.0f} max={xs[-1]}")

    # user agents (top) and their share
    print("\n== Clients (user agent) of public API ==")
    ua = collections.Counter((r[5] or "-")[:50] for r in api if r[10] == "api")
    for k, v in ua.most_common(10):
        print(f"  {v:7d} {k}")

    # requests per day all
    print("\n== Requests per PT day, all ==")
    pdall = collections.Counter(pt(r[0], "%a %m-%d") for r in rows)
    for d in sorted(pdall, key=lambda d: d[4:]):
        print(f"  {d} {pdall[d]}")

    # pipeline long runs list
    print("\n== Pipeline requests >= 60 s ==")
    for r in rows:
        if r[10] == "pipeline" and r[1] >= 60:
            print(f"  {pt(r[0], '%a %m-%d %H:%M:%S')} {r[11]:22s} {r[1]:8.1f}s st={r[2]} inst={r[6][:6]} ua={(r[5] or '')[:22]}")

    # cold-start requests: first per instance, in aggregate (no visitor's request is listed)
    print("\n== First request on each instance, >= 5 s ==")
    slow_cold = sorted(r[1] for r in cold if r[1] >= 5)
    if slow_cold:
        print(f"  n={len(slow_cold)} p50={pct(slow_cold, 0.5):.1f}s p90={pct(slow_cold, 0.9):.1f}s "
              f"min={slow_cold[0]:.1f}s max={slow_cold[-1]:.1f}s")
        fams = collections.Counter(r[11] for r in cold if r[1] >= 5)
        for k, v in fams.most_common():
            print(f"  {v:5d} {k}")

    # 5-minute intervals: groups (family x state) per instance, and public API p90 per interval
    print("\n== 5-minute intervals ==")
    groups5 = collections.defaultdict(list)
    for r in api:
        fam = r[10] if r[10] != "api" else r[11]
        groups5[(int(r[0] // 300), r[6], fam, r[13])].append(r[1])
    lines_per_day = len(groups5) / days
    print(f"  summary lines (instance x family x state with >=1 request per 5 min): {len(groups5)} "
          f"= {lines_per_day:.0f}/day")
    pub = collections.defaultdict(list)
    pubopen = collections.defaultdict(bool)
    for r in api:
        if r[10] == "api":
            k = (int(r[0] // 300), r[6])
            pub[k].append(r[1])
            pubopen[k] |= r[13]
    p90s = [(pct(sorted(v), .9), len(v), pubopen[k], k) for k, v in pub.items() if len(v) >= 10]
    print(f"  intervals with >=10 public API requests: {len(p90s)}")
    for th in [0.5, 1, 2, 5, 10, 30]:
        a = [x for x in p90s if x[0] > th]
        print(f"   p90 > {th:5}s: {len(a):5d} intervals ({len(a)/days:5.1f}/day), of them with a run open: "
              f"{sum(1 for x in a if x[2])}")
    xs = sorted(x[0] for x in p90s if not x[2])
    print(f"  p90 per interval, no run open: p50={pct(xs,.5):.2f} p90={pct(xs,.9):.2f} p99={pct(xs,.99):.2f} max={xs[-1]:.1f}")
    xs = sorted(x[0] for x in p90s if x[2])
    if xs:
        print(f"  p90 per interval, run open: p50={pct(xs,.5):.2f} p90={pct(xs,.9):.2f} max={xs[-1]:.1f} n={len(xs)}")
    # path+query length for line size
    ql = sorted(len(r[3]) + len(r[4]) + 1 for r in api if r[1] > 1)
    print(f"  path+query length of requests > 1 s: p50={pct(ql,.5):.0f} p90={pct(ql,.9):.0f} max={ql[-1] if ql else 0}")

    with open(OUTJSON, "w") as fh:
        json.dump(summary, fh, indent=1, default=str)
    wins = [dict(label=f"{e['start']} slow={e['slow']} {','.join(o.split('@')[0] for o in e['open'][:2])}",
                 start=e["start_t"], end=e["end_t"]) for e in summary["episodes"] if e["slow"] >= 4]
    with open(OUTJSON.replace(".json", "-windows.json"), "w") as fh:
        json.dump(wins, fh)


if __name__ == "__main__":
    main()
