"""Which week-1 rows change between A and B, by table, by field, by kind of row, and how much.
Reads data/rows.pkl and data/state.pkl (anatomy.py). Run from backend/."""
import json
import os
import pickle
import statistics
import sys
from collections import Counter, defaultdict

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
os.environ.setdefault("PROD", "False")


def flat(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, f"{p}.{k}" if p else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat(v, f"{p}[]")  # lists collapsed by position-free path
    else:
        yield p, o


def flat_pos(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat_pos(v, f"{p}.{k}" if p else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat_pos(v, f"{p}[{i}]")
    else:
        yield p, o


def main():
    rows = pickle.load(open(f"{OUT}/data/rows.pkl", "rb"))
    state = pickle.load(open(f"{OUT}/data/state.pkl", "rb"))
    _, objs_b = state["b"]
    ra, rb = rows["a"], rows["b"]
    year, tys, events, tes, matches = objs_b[0], objs_b[1], objs_b[2], objs_b[3], objs_b[4]
    out = {}
    for table in sorted(rb):
        a, b = ra.get(table, {}), rb[table]
        changed = [k for k in b if k in a and a[k][2] != b[k][2]]
        new = [k for k in b if k not in a]
        gone = [k for k in a if k not in b]
        fields = Counter()
        only_cols = 0
        kinds = Counter()
        kind_fields = defaultdict(Counter)
        mags = defaultdict(list)
        rel = defaultdict(list)
        n_fields = []
        for k in changed:
            ba, bb = json.loads(a[k][1]), json.loads(b[k][1])
            fa, fb = dict(flat_pos(ba)), dict(flat_pos(bb))
            diff = sorted(p for p in set(fa) | set(fb) if fa.get(p) != fb.get(p))
            if not diff:
                only_cols += 1
            n_fields.append(len(diff))
            # kind of row
            if table == "team_years":
                ty = tys.get(k)
                kind = "played" if ty is not None and ty.count > 0 else "not_played"
            elif table == "team_events":
                te = tes.get(k)
                kind = ("played" if te.count > 0 else "not_played") + "/" + str(getattr(te.status, "value", te.status))
            elif table == "matches":
                m = matches.get(k)
                kind = str(getattr(m.status, "value", m.status))
            elif table == "events":
                e = events.get(k)
                kind = str(getattr(e.status, "value", e.status))
            else:
                kind = table
            kinds[kind] += 1
            seen_paths = set()
            for p in diff:
                gp = p
                import re
                gp = re.sub(r"\[\d+\]", "[]", p)
                if gp in seen_paths:
                    continue
                seen_paths.add(gp)
                fields[gp] += 1
                kind_fields[kind][gp] += 1
            for p in diff:
                va, vb = fa.get(p), fb.get(p)
                if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool):
                    gp = re.sub(r"\[\d+\]", "[]", p)
                    d = abs(vb - va)
                    mags[gp].append(d)
                    if va:
                        rel[gp].append(d / abs(va))
        top = fields.most_common(40)
        mag = {}
        for p, _ in top:
            if mags[p]:
                v = sorted(mags[p])
                mag[p] = {"n": len(v), "median_abs": v[len(v) // 2], "p90_abs": v[int(len(v) * 0.9)],
                          "max_abs": v[-1],
                          "median_rel": (sorted(rel[p])[len(rel[p]) // 2] if rel[p] else None)}
        out[table] = {
            "rows_b": len(b), "changed": len(changed), "new": len(new), "gone": len(gone),
            "changed_only_in_cols": only_cols,
            "fields_changed_per_row_median": statistics.median(n_fields) if n_fields else 0,
            "body_fields_per_row_median": statistics.median([len(dict(flat_pos(json.loads(b[k][1])))) for k in list(b)[:500]]) if b else 0,
            "kinds": dict(kinds),
            "top_fields": top,
            "kind_top_fields": {kd: c.most_common(12) for kd, c in kind_fields.items()},
            "magnitudes": mag,
        }
    # year row
    ya, yb = json.loads(ra["year"][str(year.year)][1]), json.loads(rb["year"][str(year.year)][1])
    fa, fb = dict(flat_pos(ya)), dict(flat_pos(yb))
    out["year_fields"] = {p: [fa.get(p), fb.get(p)] for p in sorted(set(fa) | set(fb)) if fa.get(p) != fb.get(p)}
    # counts of teams played / not
    out["team_years_played"] = sum(1 for t in tys.values() if t.count > 0)
    out["team_years_total"] = len(tys)
    out["team_events_played"] = sum(1 for t in tes.values() if t.count > 0)
    out["team_events_total"] = len(tes)
    out["matches_by_status"] = dict(Counter(str(getattr(m.status, "value", m.status)) for m in matches.values()))
    out["events_by_status"] = dict(Counter(str(getattr(e.status, "value", e.status)) for e in events.values()))
    out["week1_completed_matches"] = sum(1 for m in matches.values() if m.week == 1 and str(getattr(m.status, 'value', m.status)).lower() == "completed")
    with open(f"{OUT}/diff_rows.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    for t, v in out.items():
        print(t, json.dumps(v, default=str)[:1500])


if __name__ == "__main__":
    main()
