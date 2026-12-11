#!/usr/bin/env bash
# Repeat-visit requests for the files with a short edge lifetime (the index, home/live,
# home/listing: max-age=60 at the edge), asked as a browser on a repeat visit asks
# (Cache-Control: max-age=0 and If-None-Match with the ETag it holds), rounds spaced by
# GAP seconds so the edge copy has expired between rounds. The first ETag is read once
# at the start; a later change shows as a 200.
# Usage: revalidate.sh ROUNDS GAP_SECONDS > OUT.tsv
set -u
ROUNDS=$1
GAP=$2
UA="delivery-probe/1"
D=https://data-statbotics.popcornpenguins.com
W='%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_pretransfer}|%{time_starttransfer}|%{time_total}|%{size_download}|%{http_code}|%{num_connects}|%header{cf-cache-status}|%header{age}|%header{etag}\n'
declare -A ETAG
for k in manifest home/live home/listing; do
  ETAG[$k]=$(curl -sS -o /dev/null -A "$UA" -w '%header{etag}' "$D/$k.bin")
done
printf 'round\tutc\tkey\tseq\tdns\tconnect\ttls\tpretransfer\tttfb\ttotal\tbytes\tstatus\tnum_connects\tcf_cache_status\tage\tetag\n'
for r in $(seq 1 "$ROUNDS"); do
  sleep "$GAP"
  for k in manifest home/live home/listing; do
    curl -sS --http2 -A "$UA" -H "Origin: https://statbotics.popcornpenguins.com" \
      -H "Cache-Control: max-age=0" -H "If-None-Match: ${ETAG[$k]}" -w "$W" \
      -o /dev/null "$D/$k.bin" -o /dev/null "$D/$k.bin" |
      awk -v r="$r" -v k="$k" -v t="$(date -u +%H:%M:%S)" 'BEGIN{FS="|"; OFS="\t"} {s = (NR==1) ? "new" : "reused"; $1=$1; print r, t, k, s, $0}'
  done
done
