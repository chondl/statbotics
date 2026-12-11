"""Estimate the size of the home page's live file from real 2026 data.

Rebuilds the live file as it would have stood at several moments on the busiest
Saturday (2026-03-21), and reports raw, gzip and brotli sizes, and how much of
the file changes from one minute to the next.
"""
import gzip
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api-statbotics.popcornpenguins.com/v3"
CACHE = Path(sys.argv[1])
CACHE.mkdir(exist_ok=True)


def get(name, path):
    f = CACHE / (name + ".json")
    if f.exists():
        return json.loads(f.read_text())
    for attempt in range(4):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "size-estimate/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            f.write_text(json.dumps(data))
            return data
        except Exception as e:  # noqa: BLE001
            print("retry", name, e, file=sys.stderr)
            time.sleep(5)
    raise SystemExit("failed " + name)


events = json.loads((CACHE.parent / "ev2026all.json").read_text())
DAY = "2026-03-21"
running = [e for e in events if e["start_date"] <= DAY <= e["end_date"]]
soon = [e for e in events if DAY < e["start_date"] <= "2026-03-25"]

data = {}
for e in running + soon:
    k = e["key"]
    data[k] = (
        get("m_" + k, f"/matches?event={k}&limit=500"),
        get("te_" + k, f"/team_events?event={k}&limit=200"),
    )


def match_time(m):
    return m.get("predicted_time") or m.get("time") or 0


def short_match(m, played):
    a = m["alliances"]
    row = [
        m["comp_level"] + str(m["set_number"]) + "m" + str(m["match_number"]),
        a["red"]["team_keys"],
        a["blue"]["team_keys"],
        round(m["pred"]["red_win_prob"] * 100) if m.get("pred") else None,
    ]
    if played:
        row += [m["result"]["red_score"], m["result"]["blue_score"]]
    else:
        row += [match_time(m)]
    return row


def build(now):
    out = {"t": now, "e": {}}
    for e in running:
        k = e["key"]
        ms, tes = data[k]
        ms = sorted(ms, key=match_time)
        played = [m for m in ms if match_time(m) and match_time(m) <= now and m.get("result") and m["result"].get("red_score") is not None]
        todo = [m for m in ms if m not in played]
        quals = [m for m in ms if not m["elim"]]
        qplayed = [m for m in played if not m["elim"]]
        # Records as of now: count wins among played quals.
        rec = {}
        for m in qplayed:
            w = m["result"]["winner"]
            for side in ("red", "blue"):
                for t in m["alliances"][side]["team_keys"]:
                    r = rec.setdefault(t, [0, 0, 0])
                    r[0 if w == side else (2 if w not in ("red", "blue") else 1)] += 1
        # Top 10: final rank order stands in for the live rank order.
        ranked = sorted(
            [t for t in tes if t["record"]["qual"].get("rank")],
            key=lambda t: t["record"]["qual"]["rank"],
        )[:10]
        top = [
            [t["team"], *rec.get(t["team"], [0, 0, 0]), round(t["epa"]["total_points"], 1) if isinstance(t["epa"]["total_points"], (int, float)) else round(t["epa"]["breakdown"]["total_points"], 1)]
            for t in ranked
        ]
        out["e"][k] = {
            "s": [len(qplayed), len(quals), len([m for m in played if m["elim"]])],
            "r": [short_match(m, True) for m in played[-3:]],
            "u": [short_match(m, False) for m in todo[:3]],
            "t": top,
        }
    for e in soon:
        k = e["key"]
        _, tes = data[k]
        best = sorted(tes, key=lambda t: -(t["epa"]["breakdown"]["total_points"] or 0))[:10]
        out["e"][k] = {"t": [[t["team"], round(t["epa"]["breakdown"]["total_points"], 1)] for t in best]}
    return json.dumps(out, separators=(",", ":")).encode()


def brotli_size(b):
    try:
        import brotli

        return len(brotli.compress(b, quality=11))
    except Exception:  # noqa: BLE001
        return None


# Sat 2026-03-21, Pacific times converted to UTC epoch.
def pt(h, mi):
    return int(datetime(2026, 3, 21, h + 7, mi, tzinfo=timezone.utc).timestamp())


print("events running", len(running), "starting within 4 days", len(soon))
prev = None
for label, now in [("07:00", pt(7, 0)), ("10:30", pt(10, 30)), ("10:31", pt(10, 31)), ("13:00", pt(13, 0)), ("13:01", pt(13, 1)), ("13:05", pt(13, 5))]:
    b = build(now)
    g = len(gzip.compress(b, 9))
    print(f"{label} PT  raw {len(b):6d}  gzip {g:6d}  brotli {brotli_size(b)}  changed since previous: {b != prev}")
    prev = b

# How often does the file change over the day, minute by minute?
changes = 0
prev = None
mins = 0
for h in range(5, 17):
    for mi in range(60):
        b = build(pt(h, mi))
        # ignore the stamp
        body = b[b.index(b'"e"'):]
        if prev is not None and body != prev:
            changes += 1
        prev = body
        mins += 1
print(f"minutes in which the file changed, 05:00 to 17:00 PT: {changes} of {mins}")

# The listing file: what changes rarely.
listing = {}
nteams = 0
for e in running + soon:
    k = e["key"]
    _, tes = data[k]
    nteams += len(tes)
    listing[k] = {
        "n": e["name"],
        "c": [e.get("country"), e.get("state"), e.get("district")],
        "d": [e["start_date"], e["end_date"]],
        "y": e["type"],
        "w": e["week"],
        "ll": [37.3382, -121.8863],  # stand-in; real values differ per event
        "v": e.get("video"),
        "t": [[t["team"], t.get("team_name") or ""] for t in sorted(tes, key=lambda t: t["team"])],
    }
lb = json.dumps(listing, separators=(",", ":"), ensure_ascii=False).encode()
print(f"listing file: {len(listing)} events, {nteams} team entries, raw {len(lb)}, gzip {len(gzip.compress(lb, 9))}, brotli {brotli_size(lb)}")
# Variant: each team's name once, in a shared table.
names = {}
for k, v in listing.items():
    for num, name in v["t"]:
        names[num] = name
    v["t"] = [num for num, _ in v["t"]]
lb2 = json.dumps({"e": listing, "teams": names}, separators=(",", ":"), ensure_ascii=False).encode()
print(f"listing file, names once ({len(names)} teams): raw {len(lb2)}, gzip {len(gzip.compress(lb2, 9))}, brotli {brotli_size(lb2)}")

b = build(pt(10, 30))
one =json.dumps(json.loads(b)["e"][running[0]["key"]], separators=(",", ":"))
print("one running event, raw bytes:", len(one))
print(one[:600])
