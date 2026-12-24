"""A stand-in for the row store's own work per batch: the same statements api-worker's
row_store.ts `rows()` runs (a read of the held row by key, then an UPDATE of every column
or of the unindexed ones), in one transaction a batch, in Python's sqlite3 on local disk.
It measures SQLite's share of a batch, not Cloudflare's (no network, no replication, no
JavaScript), and the JSON parse of the request body (Python's json, as a proxy for the
Worker's JSON.parse). Reads data/rows.pkl."""
import json
import os
import pickle
import sqlite3
import sys
import time

OUT = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(os.getcwd(), "src", "row_store", "schema.json")  # run from backend/
INDEXED = {"team_years": ["team", "year"], "events": ["year"], "team_events": ["team", "year", "event"],
           "matches": ["year", "event", "red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3", "order_key"],
           "year": ["year"], "teams": ["team"]}


def q(n):
    return '"' + n.replace('"', '""') + '"'


def main():
    sch = json.load(open(SCHEMA))
    rows = pickle.load(open(f"{OUT}/data/rows.pkl", "rb"))
    ra, rb = rows["a"], rows["b"]
    db_path = f"{OUT}/tmp/proxy.sqlite"
    if os.path.exists(db_path):
        os.remove(db_path)
    db = sqlite3.connect(db_path, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    out = {}
    for table, spec in sch["tables"].items():
        cols = [c for c, _ in spec["columns"]]
        if table == "year":
            cols = ["year", "cols"]
        extra = [c for c, _ in sch["extra"].get(table, [])] if isinstance(sch.get("extra"), dict) else []
        if table == "matches":
            sample = next(iter(ra["matches"].values()))[0]
            extra = [c for c in sample if c not in cols]
        allc = ["ord", *cols, *extra, "h", "body"]
        db.execute(f"CREATE TABLE {q(table)} (rid INTEGER PRIMARY KEY, k TEXT UNIQUE, {', '.join(q(c) for c in allc)})")
        for c in INDEXED.get(table, []):
            if c in allc:
                db.execute(f"CREATE INDEX {q(table + '_' + c)} ON {q(table)} ({q(c)})")
        if table not in ra:
            continue
        val = lambda row, c, k: row[2] if c == "h" else row[1] if c == "body" else (f"2026\t{k}" if c == "ord" else row[0].get(c))
        ins = f"INSERT INTO {q(table)} (k, {', '.join(q(c) for c in allc)}) VALUES ({', '.join('?' * (len(allc) + 1))})"
        db.execute("BEGIN")
        for k, row in ra[table].items():
            db.execute(ins, (k, *[val(row, c, k) for c in allc]))
        db.execute("COMMIT")
        unindexed = [c for c in allc if c != "ord" and c not in INDEXED.get(table, [])]
        upd = f"UPDATE {q(table)} SET {', '.join(q(c) + ' = ?' for c in unindexed)} WHERE rid = ?"
        read = f"SELECT rid, h FROM {q(table)} WHERE k = ?"
        keys = [k for k in rb.get(table, {}) if k in ra[table]]
        if not keys:
            continue
        times, parse = [], []
        for start in range(0, len(keys), 1000):
            chunk = keys[start:start + 1000]
            body = json.dumps({"table": table, "upserts": [
                {"k": k, "ord": f"2026\t{k}", "cols": rb[table][k][0], "h": rb[table][k][2], "body": rb[table][k][1]}
                for k in chunk], "deletes": []}, separators=(",", ":"))
            t = time.process_time()
            parsed = json.loads(body)
            parse.append(time.process_time() - t)
            t = time.process_time()
            db.execute("BEGIN")
            for u in parsed["upserts"]:
                rid, h = db.execute(read, (u["k"],)).fetchone()
                if h == u["h"]:
                    continue
                row = (u["cols"], u["body"], u["h"])
                db.execute(upd, (*[val(row, c, u["k"]) for c in unindexed], rid))
            db.execute("COMMIT")
            times.append(time.process_time() - t)
        out[table] = {"rows": len(keys), "batches": len(times), "sqlite_cpu_s_per_1000": round(1000 * sum(times) / len(keys), 4),
                      "json_parse_cpu_s_per_1000": round(1000 * sum(parse) / len(keys), 4),
                      "columns": len(allc)}
        print(table, out[table], flush=True)
    db.close()
    os.remove(db_path)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(db_path + suffix):
            os.remove(db_path + suffix)
    with open(f"{OUT}/sqlite_proxy.json", "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
