"""Time SQLite bulk pages that sort row ids first and then fetch the stored JSON answers.
Usage: python3 engines2.py DATA_DIR  (DATA_DIR holds spike_full.sqlite)."""
import random, statistics, sqlite3, sys, time

DATA_DIR = sys.argv[1]
base = DATA_DIR
s=sqlite3.connect(f"file:{base}/spike_full.sqlite?mode=ro", uri=True)
def pct(xs,p):
    xs=sorted(xs); return xs[min(len(xs)-1,int(round((len(xs)-1)*p)))]
def run(name,fn,n=20):
    xs=[]
    for _ in range(n):
        t=time.perf_counter(); out=fn(); xs.append((time.perf_counter()-t)*1000)
    print(f"  {name:44s} median={statistics.median(xs):8.1f} p90={pct(xs,.9):8.1f} max={max(xs):8.1f} ms bytes={len(out)}")
def sj(q): return "["+",".join(r[0] for r in s.execute(q))+"]"
random.seed(1)
two="SELECT m.body FROM (SELECT rid FROM matches {w} ORDER BY time LIMIT 1000 OFFSET {o}) k JOIN matches m ON m.rid=k.rid"
run("2026 by time, sort keys then fetch rows", lambda: sj(two.format(w="WHERE year=2026", o=random.randrange(0,23000))))
run("all seasons by time, sort keys then fetch", lambda: sj(two.format(w="", o=random.randrange(0,200000))), 8)
run("all seasons by red_score (never indexed)", lambda: sj("SELECT m.body FROM (SELECT rid FROM matches ORDER BY red_score DESC LIMIT 1000 OFFSET %d) k JOIN matches m ON m.rid=k.rid" % random.randrange(0,200000)), 8)
print(s.execute("select count(*) from matches").fetchone())
