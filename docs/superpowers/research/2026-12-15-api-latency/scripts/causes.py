"""Classify public-API requests over a threshold by cause: run open on the instance,
the instance's first minutes (cold start), or neither (queued behind other requests)."""
import bisect
import collections
import sys

sys.path.insert(0, "/tmp/claude-1000/s/048246113061/scratchpad/latency")
import analyse as A  # noqa: E402

rows = A.load()
for r in rows:
    r.extend(A.classify(r[3]))
first = {}
for r in rows:
    first.setdefault(r[6], r[0])
pipe = collections.defaultdict(list)
for r in rows:
    if r[10] == "pipeline":
        pipe[r[6]].append((r[0], r[0] + r[1]))
for v in pipe.values():
    v.sort()
starts = {k: [a for a, _ in v] for k, v in pipe.items()}


def run_open(r):
    ivs, ss = pipe.get(r[6], []), starts.get(r[6], [])
    j = bisect.bisect_right(ss, r[0])
    i = bisect.bisect_left(ss, r[0] - 3700)
    return any(a < r[0] < b for a, b in ivs[i:j])


for th in (1, 10):
    c = collections.Counter()
    for r in rows:
        if r[10] != "api" or r[1] <= th:
            continue
        if run_open(r):
            c["run open"] += 1
        elif r[0] - first[r[6]] < 180:
            c["instance's first 3 minutes"] += 1
        else:
            c["neither (queued)"] += 1
    print(f"> {th} s:", dict(c), "total", sum(c.values()))
