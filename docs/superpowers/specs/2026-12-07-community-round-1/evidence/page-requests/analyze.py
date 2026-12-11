"""Summarise the data requests each page made, and probe each distinct URL's cache headers."""
import glob, json, os, re, subprocess, sys

OUT = "/tmp/claude-1000/s/692560288724/scratchpad/perf/out"
ORDER = [l.split()[0] for l in open(os.path.join(os.path.dirname(OUT), "capture.sh")) if re.match(r"^[a-z_0-9]+ /", l)]


def load(name):
    txt = open(f"{OUT}/{name}.txt").read()
    m = re.search(r'"(\{.*\})"', txt, re.S)
    if not m:
        return None
    return json.loads(json.loads('"' + m.group(1) + '"'))


def kind(u):
    if "api-statbotics" in u or "/v3/" in u:
        return "SERVER"
    if "blobs-statbotics" in u or "blobs." in u:
        return "file"
    return "other"


def probe(u):
    r = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-H", "User-Agent: Mozilla/5.0 perf-check", "-H", "Accept-Encoding: gzip, br",
         "-D", "-", "-w", "T %{time_starttransfer} %{size_download}\n", u],
        capture_output=True, text=True, timeout=120)
    h = {}
    for line in r.stdout.splitlines():
        if ":" in line and not line.startswith("T "):
            k, v = line.split(":", 1)
            h[k.strip().lower()] = v.strip()
        if line.startswith("HTTP/"):
            h["status"] = line.split()[1]
        if line.startswith("T "):
            _, t, s = line.split()
            h["t"], h["size"] = float(t), int(s)
    return h


seen = {}
for name in ORDER:
    d = load(name)
    if d is None:
        print(f"## {name}: no data")
        continue
    print(f"## {name}: html first byte {d['nav']['ttfb']} ms")
    for e in d["res"]:
        u = e["u"]
        if "cloudflareinsights" in u:
            continue
        k = kind(u)
        if u not in seen:
            seen[u] = probe(u)
        h = seen[u]
        short = re.sub(r"https://[^/]+", "", u)
        short = re.sub(r"\.[0-9a-f]{8,}", ".<v>", short)[:70]
        print(f"  {k:6} {e['d']:6} ms in browser | status {h.get('status')} cf={h.get('cf-cache-status','-'):8} "
              f"{h.get('size',0)/1024:7.1f} KB reprobe {h.get('t',0):5.2f}s cc={h.get('cache-control','-')[:38]} | {short}")
hosts = sorted({re.match(r"https://[^/]+", u).group(0) for u in seen})
print("hosts:", hosts)
