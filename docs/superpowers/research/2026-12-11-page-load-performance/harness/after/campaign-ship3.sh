#!/bin/sh
# The re-measurement after Ship 3 (Fri 12-11), one browser at a time: the cases the fix
# batch changed, and cold and semi-warm loads of the focus pages as a regression check.
# Records: harness/after/data/ship3/*.json (git-ignored by the research folder's data/ rule),
# kept apart from the first evening campaign's records in harness/after/data.
#   sh harness/after/campaign-ship3.sh > LOG 2>&1
A="$(dirname "$0")"
R="$A/../run.js"
export PERF_DATA_DIR="$A/data/ship3"
mkdir -p "$PERF_DATA_DIR"
S="team-254,team-6631-2024,home,teams-2027,teams-2026,event-2026casnf,event-2024casj,match-2026casnf_qm1,match-2024casj_qm1"
date -u +"start %Y-%m-%dT%H:%M:%SZ"
uptime
node "$R" insite insite-team-event direct 7
date -u +"insite done %Y-%m-%dT%H:%M:%SZ"
node "$R" loads "$S" direct 7 cold
date -u +"cold loads done %Y-%m-%dT%H:%M:%SZ"
uptime
node "$R" later "$S" direct 7 asfound
date -u +"end %Y-%m-%dT%H:%M:%SZ"
uptime
