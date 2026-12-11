#!/bin/bash
# For each page: clear browser storage, load, wait, dump resource timing entries.
OUT=/tmp/claude-1000/s/692560288724/scratchpad/perf/out
mkdir -p "$OUT"
S=perfcap
B=https://statbotics.popcornpenguins.com
playwright-cli -s=$S open "$B/docs/rest" >/dev/null 2>&1
i=0
while read -r name path; do
  i=$((i+1))
  playwright-cli -s=$S goto "$B/docs/rest" >/dev/null 2>&1
  playwright-cli -s=$S eval "async () => { const dbs = await indexedDB.databases(); for (const d of dbs) indexedDB.deleteDatabase(d.name); localStorage.clear(); return dbs.length; }" >/dev/null 2>&1
  playwright-cli -s=$S goto "$B$path" >/dev/null 2>&1
  sleep 8
  playwright-cli -s=$S eval "() => JSON.stringify({nav: (() => { const n = performance.getEntriesByType('navigation')[0]; return {ttfb: Math.round(n.responseStart), dcl: Math.round(n.domContentLoadedEventEnd), load: Math.round(n.loadEventEnd)}; })(), res: performance.getEntriesByType('resource').filter(e => e.initiatorType === 'fetch' || e.initiatorType === 'xmlhttprequest').map(e => ({u: e.name, s: Math.round(e.startTime), d: Math.round(e.duration)}))})" > "$OUT/$name.txt" 2>&1
  echo "$name done"
done <<'EOF'
home /
teams_curr /teams
teams_2026 /teams?year=2026
teams_2025 /teams?year=2025
teams_2019 /teams?year=2019
events_curr /events
events_2026 /events?year=2026
events_2019 /events?year=2019
event_2026 /event/2026cancmp
event_2026cc /event/2026cc
event_2025 /event/2025casf
event_2019 /event/2019casj
team /team/6238
team_2026 /team/6238/2026
team_2025 /team/6238/2025
team_2019 /team/6238/2019
match_2026 /match/2026cancmp_qm10
match_2019 /match/2019casj_qm10
matches /matches
compare /compare
EOF
playwright-cli -s=$S close >/dev/null 2>&1
