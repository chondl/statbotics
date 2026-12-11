#!/usr/bin/env bash
# Baseline: Cloudflare's own /cdn-cgi/trace answer on each host, which the edge gives
# without a cache lookup, an assets Worker or R2. N requests on one reused HTTP/2
# connection at RATE (curl --rate), plus the same number of reused-connection requests
# for a cached file on each host for comparison, interleaved in the same minute.
# Usage: baseline.sh N RATE > OUT.tsv   (RATE like 2/s)
set -u
N=$1
RATE=$2
UA="delivery-probe/1"
W='%{url_effective}|%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_pretransfer}|%{time_starttransfer}|%{time_total}|%{num_connects}|%header{cf-cache-status}|%header{cf-ray}\n'
printf 'label\tseq\turl\tdns\tconnect\ttls\tpretransfer\tttfb\ttotal\tnum_connects\tcf_cache_status\tcf_ray\n'
run() { # label url
  local label=$1 url=$2 args=() i
  for i in $(seq 1 "$N"); do args+=(-o /dev/null "$url"); done
  curl -sS --http2 --rate "$RATE" -A "$UA" -H "Accept-Encoding: gzip, deflate, br, zstd" -w "$W" "${args[@]}" |
    awk -v l="$label" 'BEGIN{FS="|"; OFS="\t"} {s = (NR==1) ? "new" : "reused"; print l, s, $1, $2, $3, $4, $5, $6, $7, $8, $9, $10}'
}
run "site /cdn-cgi/trace" "https://statbotics.popcornpenguins.com/cdn-cgi/trace"
run "site html /teams" "https://statbotics.popcornpenguins.com/teams"
run "data /cdn-cgi/trace" "https://data-statbotics.popcornpenguins.com/cdn-cgi/trace"
run "data small team/254" "https://data-statbotics.popcornpenguins.com/v2/team/254.079ad394c243.bin"
