#!/usr/bin/env bash
# Time-to-first-byte rounds. Each round asks for every target twice in one curl
# invocation over HTTP/2: the first transfer opens a new connection (DNS, TCP, TLS),
# the second reuses it. Rounds are spaced by GAP seconds.
# Data requests carry an Origin header as a page's fetch would; the index and
# home/live carry Cache-Control: max-age=0, which a browser sends for fetch(...,
# {cache: "no-cache"}) when it holds no copy.
# Usage: ttfb.sh ROUNDS GAP_SECONDS > OUT.tsv
set -u
ROUNDS=$1
GAP=$2
UA="delivery-probe/1"
AE="gzip, deflate, br, zstd"
S=https://statbotics.popcornpenguins.com
D=https://data-statbotics.popcornpenguins.com
ORIGIN="Origin: https://statbotics.popcornpenguins.com"
W='%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_pretransfer}|%{time_starttransfer}|%{time_total}|%{size_download}|%{http_code}|%{http_version}|%{num_connects}|%{remote_ip}|%header{cf-cache-status}|%header{cf-ray}|%header{age}\n'

printf 'round\tutc\tlabel\tseq\tdns\tconnect\ttls\tpretransfer\tttfb\ttotal\tbytes\tstatus\thttp\tnum_connects\tip\tcf_cache_status\tcf_ray\tage\n'

probe() { # label url [extra header...]
  local label=$1 url=$2
  shift 2
  local hdrs=()
  local h
  for h in "$@"; do hdrs+=(-H "$h"); done
  local seq=0
  local line
  curl -sS --http2 -A "$UA" -H "Accept-Encoding: $AE" "${hdrs[@]}" -w "$W" \
    -o /dev/null "$url" -o /dev/null "$url" | while IFS= read -r line; do
    seq=$((seq + 1))
    if [ "$seq" -eq 1 ]; then s=new; else s=reused; fi
    printf '%s\t%s\t%s\t%s\t%s\n' "$r" "$(date -u +%H:%M:%S)" "$label" "$s" "$(printf '%s' "$line" | tr '|' '\t')"
  done
}

for r in $(seq 1 "$ROUNDS"); do
  probe "html /teams" "$S/teams"
  probe "html /team/254 (rewrite)" "$S/team/254"
  probe "html /_shell/team (direct)" "$S/_shell/team"
  probe "js framework" "$S/_next/static/chunks/framework-467b11a89995b152.js"
  probe "data index manifest.bin" "$D/manifest.bin" "$ORIGIN" "Cache-Control: max-age=0"
  probe "data large team_years/2026" "$D/v2/team_years/2026.e53799ecca89.bin" "$ORIGIN"
  probe "data small team/254" "$D/v2/team/254.079ad394c243.bin" "$ORIGIN"
  sleep "$GAP"
done
