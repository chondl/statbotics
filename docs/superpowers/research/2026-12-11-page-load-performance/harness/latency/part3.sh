#!/bin/sh
# Strand G, part 3: page loads at real added round trips, through delayproxy.py.
# Start ONLY after strand A's campaign has ended (no other browser or proxy running).
#   sh harness/latency/part3.sh [profile ...] > harness/latency/part3.log 2>&1
# Profiles default to: proxy-0 real-50 real-100 (real-150-phone on request).
# Per profile: start the proxy; smoke check of 3 scenarios x 3 runs, cold and repeat
# (run numbers from 90) and validate.js against the proxy control (proxy-0 against
# strand A's direct); stop if the added round trip is not what was asked; then the runs
# and validate.js again; then stop the proxy.
H="$(cd "$(dirname "$0")" && pwd)"
SCEN="home,teams-2027,team-254,event-2026casnf,match-2026casnf_qm1"
SMOKE="home,teams-2027,team-254"
RUNS=7
PORT=18950

if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$PORT/" ; then
  echo "something already answers on port $PORT; stop it first"; exit 1
fi
if pgrep -f "harness/run.js" > /dev/null; then
  echo "a harness run.js is still running (strand A?); not starting"; exit 1
fi

run_profile() {
  name="$1"; add="$2"; down="$3"; up="$4"
  date -u +"profile $name start %Y-%m-%dT%H:%M:%SZ"
  python3 -I "$H/delayproxy.py" --port "$PORT" --add-rtt-ms "$add" --down-mbit "$down" \
    --up-mbit "$up" --status "$H/proxy-status.json" --log "$H/proxy-$name.jsonl" &
  PID=$!
  sleep 1
  START_RUN=90 node "$H/run-real.js" "$name" loads "$SMOKE" 3 cold,repeat || { kill "$PID"; exit 1; }
  node "$H/validate.js" "$name" || { echo "validation OFF for $name; stopping"; kill "$PID"; exit 1; }
  node "$H/run-real.js" "$name" loads "$SCEN" "$RUNS" cold,repeat
  node "$H/validate.js" "$name"
  kill "$PID"
  wait "$PID" 2>/dev/null
  date -u +"profile $name end %Y-%m-%dT%H:%M:%SZ"
}

# Values must match REAL in run-real.js: name, added round trip ms, down, up Mbit/s.
PROFILES="${*:-proxy-0 real-50 real-100}"
for p in $PROFILES; do
  case "$p" in
    proxy-0) run_profile proxy-0 0 0 0 ;;
    real-50) run_profile real-50 18 50 10 ;;
    real-100) run_profile real-100 68 50 10 ;;
    real-150-phone) run_profile real-150-phone 118 9 2 ;;
    *) echo "unknown profile $p"; exit 1 ;;
  esac
done
