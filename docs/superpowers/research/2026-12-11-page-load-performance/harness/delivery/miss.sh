#!/usr/bin/env bash
# Cost of an edge cache miss at the data address: for each rarely requested old-season
# event file, ask twice on one HTTP/2 connection (the first is expected to MISS, the
# second to HIT), spaced by GAP seconds between files.
# Usage: miss.sh GAP_SECONDS KEY... > OUT.tsv   (KEY like hist/4/event/2012njf)
set -u
GAP=$1
shift
UA="delivery-probe/1"
D=https://data-statbotics.popcornpenguins.com
W='%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_pretransfer}|%{time_starttransfer}|%{time_total}|%{size_download}|%{http_code}|%{http_version}|%{num_connects}|%header{cf-cache-status}|%header{cf-ray}|%header{age}\n'
printf 'utc\tkey\tseq\tdns\tconnect\ttls\tpretransfer\tttfb\ttotal\tbytes\tstatus\thttp\tnum_connects\tcf_cache_status\tcf_ray\tage\n'
for k in "$@"; do
  n=0
  curl -sS --http2 -A "$UA" -H "Origin: https://statbotics.popcornpenguins.com" -w "$W" \
    -o /dev/null "$D/$k.bin" -o /dev/null "$D/$k.bin" | while IFS= read -r line; do
    n=$((n + 1))
    printf '%s\t%s\t%s\t%s\n' "$(date -u +%H:%M:%S)" "$k" "$n" "$(printf '%s' "$line" | tr '|' '\t')"
  done
  sleep "$GAP"
done
