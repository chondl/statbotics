#!/bin/sh
# The real-latency cells after the build, as the morning's harness/latency/part3.sh ran
# them: the focus scenarios of that run, 7 runs, cold and repeat, through delayproxy.py.
# Profiles: direct-now (no proxy, this session), proxy-0 (the proxy adding nothing),
# real-100 (68 ms added to the direct round trip, about 100 ms in all).
# Records, proxy status and proxy logs: harness/after/latency/data/ (git-ignored).
# Start only after harness/after/campaign.sh has ended.
#   sh harness/after/latency.sh > LOG 2>&1
A="$(cd "$(dirname "$0")" && pwd)"
L="$A/../latency"
OUT="$A/latency/data"
export PERF_LATENCY_DIR="$OUT"
export PROXY_STATUS="$OUT/proxy-status.json"
export PERF_DIRECT_DIR="$A/data"
SCEN="home,teams-2027,team-254,event-2026casnf,match-2026casnf_qm1"
SMOKE="home,teams-2027,team-254"
RUNS=7
PORT=18950
mkdir -p "$OUT"

if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$PORT/" ; then
  echo "something already answers on port $PORT; stop it first"; exit 1
fi
if pgrep -f "harness/run.js" > /dev/null; then
  echo "a harness run.js is still running; not starting"; exit 1
fi
date -u +"start %Y-%m-%dT%H:%M:%SZ"
uptime

date -u +"profile direct-now start %Y-%m-%dT%H:%M:%SZ"
node "$L/run-real.js" direct-now loads "$SCEN" "$RUNS" cold,repeat

run_profile() {
  name="$1"; add="$2"; down="$3"; up="$4"
  date -u +"profile $name start %Y-%m-%dT%H:%M:%SZ"
  python3 -I "$L/delayproxy.py" --port "$PORT" --add-rtt-ms "$add" --down-mbit "$down" \
    --up-mbit "$up" --status "$PROXY_STATUS" --log "$OUT/proxy-$name.jsonl" &
  PID=$!
  sleep 1
  START_RUN=90 node "$L/run-real.js" "$name" loads "$SMOKE" 3 cold,repeat || { kill "$PID"; exit 1; }
  node "$L/validate.js" "$name" || { echo "validation OFF for $name; stopping"; kill "$PID"; exit 1; }
  node "$L/run-real.js" "$name" loads "$SCEN" "$RUNS" cold,repeat
  node "$L/validate.js" "$name"
  kill "$PID"
  wait "$PID" 2>/dev/null
  date -u +"profile $name end %Y-%m-%dT%H:%M:%SZ"
}
run_profile proxy-0 0 0 0
run_profile real-100 68 50 10
date -u +"end %Y-%m-%dT%H:%M:%SZ"
uptime
