#!/bin/sh
# The after-the-build campaign, one browser at a time. Records: harness/after/data/*.json
# (git-ignored by the research folder's data/ rule).
#   sh harness/after/campaign.sh > LOG 2>&1
A="$(dirname "$0")"
R="$A/../run.js"
export PERF_DATA_DIR="$A/data"
mkdir -p "$PERF_DATA_DIR"
date -u +"start %Y-%m-%dT%H:%M:%SZ"
uptime
# The morning's direct cells, same run counts and load modes.
node "$R" loads focus direct 9
date -u +"focus loads done %Y-%m-%dT%H:%M:%SZ"
node "$R" loads rest direct 5
date -u +"rest loads done %Y-%m-%dT%H:%M:%SZ"
node "$R" insite all direct 7
date -u +"insite done %Y-%m-%dT%H:%M:%SZ"
# Cases the design names that the morning did not measure directly: semi-warm, reload
# inside and after the minute (real 61 s waits), with the edge as found and edge-warm.
uptime
node "$R" later focus direct 7 asfound
date -u +"later asfound done %Y-%m-%dT%H:%M:%SZ"
uptime
node "$R" later focus direct 7 edgewarm
date -u +"end %Y-%m-%dT%H:%M:%SZ"
uptime
