#!/bin/sh
# Strand H's campaign, in the order it was run. Servers (serve.js) must already answer:
# V0 on 6240, V1 on 6241, V2 on 6242, V3 on 6243. Log: campaign.log beside this file.
H=/repos/popcornpenguins/statbotics/docs/superpowers/research/2026-12-11-page-load-performance/harness/teams-variant
V="live=https://statbotics.popcornpenguins.com,V0=http://localhost:6240,V1=http://localhost:6241,V2=http://localhost:6242,V3=http://localhost:6243"
VT="live-traced=https://statbotics.popcornpenguins.com,V0-traced=http://localhost:6240,V1-traced=http://localhost:6241,V2-traced=http://localhost:6242,V3-traced=http://localhost:6243"
echo "start $(date -u +%FT%TZ) loadavg $(cat /proc/loadavg)"
# Load runs, no trace: content drawn, phases, long tasks, edge locations. 9 runs per cell.
TRACE=0 node $H/run.js "$V" teams-2026,teams-2027 direct,cpu4 9
echo "load runs done $(date -u +%FT%TZ) loadavg $(cat /proc/loadavg)"
# Traced runs (light trace): main-thread busy time. 5 runs per cell.
TRACE=1 node $H/run.js "$VT" teams-2026,teams-2027 direct,cpu4 5
echo "end $(date -u +%FT%TZ) loadavg $(cat /proc/loadavg)"
