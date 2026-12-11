#!/usr/bin/env bash
# For each URL in urls.tsv: one GET as a browser would ask (Accept-Encoding with br,
# gzip, zstd) and one GET with Accept-Encoding: identity. Prints a TSV row per URL:
# origin, label, status, content-type, content-encoding, transfer bytes, identity bytes,
# cache-control, etag, last-modified, cf-cache-status, age, access-control-allow-origin.
# Usage: sizes.sh URLS.tsv > OUT.tsv
set -u
UA="delivery-probe/1"
AE="gzip, deflate, br, zstd"
printf 'origin\tlabel\tstatus\tctype\tcenc\ttransfer_bytes\tidentity_bytes\tcache_control\tetag\tlast_modified\tcf_cache_status\tage\tacao\n'
while IFS=$'\t' read -r origin label url; do
  [ -z "$url" ] && continue
  a=$(curl -sS -o /dev/null -A "$UA" -H "Accept-Encoding: $AE" \
    -w '%{http_code}|%{content_type}|%header{content-encoding}|%{size_download}|%header{cache-control}|%header{etag}|%header{last-modified}|%header{cf-cache-status}|%header{age}|%header{access-control-allow-origin}' "$url")
  b=$(curl -sS -o /dev/null -A "$UA" -H "Accept-Encoding: identity" -w '%{size_download}' "$url")
  IFS='|' read -r st ct ce sz cc et lm cs ag ao <<<"$a"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$origin" "$label" "$st" "$ct" "$ce" "$sz" "$b" "$cc" "$et" "$lm" "$cs" "$ag" "$ao"
  sleep 0.3
done < "$1"
