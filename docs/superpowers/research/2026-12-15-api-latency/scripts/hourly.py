"""Aggregate hourly.txt (UTC hour, n, >0.5, >1, >2) to Pacific days; print max day and hour."""
import collections
import datetime as dt

PT = dt.timezone(dt.timedelta(hours=-8))
days = collections.defaultdict(lambda: [0, 0, 0, 0])
hours = []
for line in open("/tmp/claude-1000/s/048246113061/scratchpad/latency/hourly.txt"):
    h, n, a, k, b = line.split()
    t = dt.datetime.fromisoformat(h + ":00:00+00:00").astimezone(PT)
    d = days[t.strftime("%a %m-%d")]
    for i, v in enumerate((n, a, k, b)):
        d[i] += int(v)
    hours.append((int(k), t.strftime("%a %m-%d %H:00"), int(n)))
full = {k: v for k, v in days.items() if k not in ("Sun 11-15", "Tue 12-15")}
for k, v in sorted(days.items(), key=lambda kv: kv[0][4:]):
    print(k, "n=%d >0.5=%d >1=%d >2=%d" % tuple(v))
print("max day >1 s:", max(full.items(), key=lambda kv: kv[1][2]))
print("max day >0.5 s:", max(full.items(), key=lambda kv: kv[1][1]))
print("top hours >1 s:", sorted(hours, reverse=True)[:5])
