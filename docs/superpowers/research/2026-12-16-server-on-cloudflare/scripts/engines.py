"""Time DuckDB over the season Parquet files against a SQLite file of stored JSON answers.
Usage: python3 engines.py DATA_DIR  (DATA_DIR holds parquet/<year>/*.parquet and spike_full.sqlite)."""
import random, statistics, sqlite3, sys, time, json
import duckdb

DATA_DIR = sys.argv[1]
base = DATA_DIR
m26=f"read_parquet('{base}/parquet/2026/matches.parquet')"
mall=f"read_parquet('{base}/parquet/*/matches.parquet', union_by_name=true)"
ty=f"read_parquet('{base}/parquet/*/team_years.parquet', union_by_name=true)"
def pct(xs,p):
    xs=sorted(xs); return xs[min(len(xs)-1,int(round((len(xs)-1)*p)))]
def run(name,fn,n=30):
    xs=[]; size=0
    for _ in range(n):
        t=time.perf_counter(); out=fn(); xs.append((time.perf_counter()-t)*1000); size=len(out)
    print(f"  {name:34s} median={statistics.median(xs):8.1f} p90={pct(xs,.9):8.1f} max={max(xs):8.1f} ms  bytes={size}")
d=duckdb.connect(); d.execute("SET threads=1")
def dj(q): return json.dumps(d.sql(q).fetch_arrow_table().to_pylist(), default=str)
s=sqlite3.connect(f"file:{base}/spike_full.sqlite?mode=ro", uri=True)
print([r[0] for r in s.execute("select name from sqlite_master where type='index' and tbl_name in ('matches','team_years')")])
def sj(q,a=()): return "["+",".join(r[0] for r in s.execute(q,a))+"]"
random.seed(1)
print("DuckDB over Parquet, 1 thread, rows to JSON text")
run("one match by key, 2026", lambda: dj(f"SELECT * FROM {m26} WHERE key='2026flwp_qm32'"))
run("one team's team_years, all seasons", lambda: dj(f"SELECT * FROM {ty} WHERE team=254"))
run("1,000 matches of 2026 by time", lambda: dj(f"SELECT * FROM {m26} ORDER BY time LIMIT 1000 OFFSET {random.randrange(0,23000)}"))
run("1,000 matches, all seasons by time", lambda: dj(f"SELECT * FROM {mall} ORDER BY time LIMIT 1000 OFFSET {random.randrange(0,200000)}"), 10)
run("100 team_years of 2026 by epa", lambda: dj(f"SELECT * FROM {ty} WHERE year=2026 AND epa IS NOT NULL ORDER BY epa DESC LIMIT 100"))
print("SQLite file, stored JSON answers")
run("one match by key, 2026", lambda: sj("SELECT body FROM matches WHERE key=?",("2026flwp_qm32",)))
run("one team's team_years, all seasons", lambda: sj("SELECT body FROM team_years WHERE team=254"))
run("1,000 matches of 2026 by time", lambda: sj(f"SELECT body FROM matches WHERE year=2026 ORDER BY time LIMIT 1000 OFFSET {random.randrange(0,23000)}"))
run("1,000 matches, all seasons by time", lambda: sj(f"SELECT body FROM matches ORDER BY time LIMIT 1000 OFFSET {random.randrange(0,200000)}"), 10)
run("100 team_years of 2026 by epa", lambda: sj("SELECT body FROM team_years WHERE year=2026 AND epa IS NOT NULL ORDER BY epa DESC LIMIT 100"))
