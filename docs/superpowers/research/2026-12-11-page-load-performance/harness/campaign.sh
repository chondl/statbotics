#!/bin/sh
# The full measurement campaign, one browser at a time. Output: data/*.json.
# Run from anywhere: sh harness/campaign.sh > harness/campaign.log 2>&1
H="$(dirname "$0")"
R="$H/run.js"
date -u +"start %Y-%m-%dT%H:%M:%SZ"
# Focus page kinds: cold, repeat, repeat-expired on all three network profiles.
node "$R" loads focus direct 9
node "$R" loads focus broadband 9
node "$R" loads focus phone 7
# Other page kinds: direct and broadband.
node "$R" loads rest direct 5
node "$R" loads rest broadband 5
# In-site moves and in-page actions: direct and broadband.
node "$R" insite all direct 7
node "$R" insite all broadband 7
node "$R" actions all direct 5
node "$R" actions all broadband 5
# Main-thread breakdown from Chromium traces.
node "$R" trace focus direct 3
node "$R" trace focus phone 3
date -u +"end %Y-%m-%dT%H:%M:%SZ"
