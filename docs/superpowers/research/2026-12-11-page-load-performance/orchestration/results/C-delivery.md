# C, delivery: how Cloudflare delivers the site's files and the prepared files

Strand C of the page load performance assessment ([common ground](../briefs/common.md),
[brief](../briefs/C-delivery.md)). Measured without a browser, with `curl` 8.5.0 over
HTTP/2 from the agent container, which reaches Cloudflare's LAX edge (all 616 timed
responses of the timed, baseline and miss runs carried a `cf-ray` ending in `-LAX`). All measurements were taken on
Fri 12-11 between 07:59 and 08:25 PT. Scripts and raw output are in
`harness/delivery/`; every table below names the file it came from.

Phase names used throughout, all in milliseconds (ms): **dns** (name lookup), **tcp**
(TCP connect, one round trip), **tls** (TLS 1.3 handshake, one round trip plus crypto),
**server wait** (from the request sent to the first byte back: one round trip plus the
edge's own time), **transfer** (first byte to last byte), **time to first byte** (from
the start, so on a new connection dns + tcp + tls + server wait).

## Summary

- From this vantage point, about 30 ms from the edge, a small cached file costs a median
  **160 ms to first byte on a new connection** and **68 ms on a reused one** (224 samples
  each). Of the 68 ms, about 32 ms is the network round trip (median TCP connect) and
  44 ms is Cloudflare's answer to its own `/cdn-cgi/trace`, which does no cache lookup;
  the cache lookup adds about 13 to 25 ms more. The site's files (Workers static assets)
  and the prepared files (R2 behind the cache) cost the same.
- **The cost is fixed per request, not a cold edge copy.** The same cached file asked 29
  times on one warm connection keeps a median server wait of 69 ms (site HTML and a data
  file alike); it does not fall to one round trip (32 ms) once warm. Every one of those
  requests was a HIT.
- The site address reaches `statbotics-site` through the **Worker route**
  `statbotics.popcornpenguins.com/*` (read from the zone); the custom domain of
  `statbotics-site` is `preview-statbotics.popcornpenguins.com`. `statbotics-site` has
  assets and no code, and recorded no invocation while about 300 site requests were made;
  the old `statbotics-proxy` sits only on the mirror's server's address. Its first byte
  is no faster than the old site's before the rebuild (92 to 142 ms, Thu 12-10).
- **Delivery alone exceeds 250 ms for every focus page kind on a cold load**, before any
  script runs: the request chain is at least HTML on a new connection, then scripts, then
  a second new connection to the data address, then one to three data requests in a row.
  Medians from this vantage point: about 425 ms (home) to 575 ms (team). At home, with
  more round trip time, it is more (see the closing section).
- In the timed runs nearly every response was a cache HIT. A cache **MISS** at the data
  address costs a median **243 ms** server wait instead of 64 ms (26 rarely read files,
  each asked twice). The index `manifest.bin`, `home/live` and `home/listing` live only
  **60 s** at the edge: asked 70 s apart, they were REVALIDATED in 17 of 24 requests
  (the index 3 of 8, each home file 7 of 8), at a median 151 ms server wait against
  62 ms for a HIT.
- The HTML has **no `ETag` and no `Last-Modified`**, so its `max-age=0, must-revalidate`
  cannot be answered with 304: every visit downloads it again (about 4 KB, one round trip
  either way).
- The data address offers **no HTTP/3** (no `alt-svc`), 0-RTT is off on the zone, Early
  Hints are off, and no `preconnect` exists for the data address, so its connection is
  opened only when the first data `fetch` runs.
- Largest bytes: the teams page's scripts (445 KB compressed), the event page's scripts
  (482 KB), the team icon files (270 to 404 KB **each**, 11 per season, about 4.0 MB for
  2027), `team_years/2026` (638 KB) and `team_years/2027` (407 KB).
- No third-party request precedes content drawn as far as the HTML and bundles show:
  Google Analytics loads `afterInteractive`; the Google Fonts `@import` in the main
  stylesheet sits after other rules, which by the CSS rules makes it ignored (believed;
  strand A's network log can confirm); The Blue Alliance's API is called by the team
  overview and the match image row after their data arrives.

## 1. Time to first byte, by kind of file and origin

**Answer.** On a new connection the median time to first byte is 143 to 169 ms for every
kind of file; on a reused connection the median server wait is 59 to 80 ms. A rewritten
address (`/team/254`, served from `/_shell/team`) costs no more than a fixed one. The
assets Worker costs no more than an R2 file behind the cache. On a warm connection a
cache hit still waits about 36 ms beyond the round trip.

Source: `harness/delivery/ttfb.sh` → `ttfb.tsv`, summary `ttfb-summary.md`. 32 rounds,
Fri 12-11 08:02 to 08:08 PT, rounds 10 s apart; in each round every file was asked twice
in one `curl` call (first transfer on a new connection, second reusing it). The index was
asked with `Cache-Control: max-age=0` as a page's `fetch(…, {cache: "no-cache"})` sends
it; data requests carried an `Origin` header.

Median (p90) in ms, n = 32 per cell:

| file | origin | new: dns | new: tcp | new: tls | new: server wait | new: time to first byte | reused: server wait | transfer (reused) |
|---|---|---|---|---|---|---|---|---|
| HTML `/teams` (4.4 KB) | site, fixed | 4 (6) | 39 (52) | 47 (60) | 75 (107) | 168 (216) | 72 (136) | 0 (1) |
| HTML `/team/254` (4.0 KB) | site, rewrite | 3 (3) | 27 (49) | 36 (55) | 71 (101) | 143 (202) | 67 (93) | 0 (2) |
| HTML `/_shell/team` (4.0 KB) | site, direct | 3 (4) | 34 (53) | 45 (62) | 78 (106) | 167 (213) | 76 (92) | 0 (1) |
| script `framework-….js` (47 KB) | site | 3 (4) | 36 (50) | 45 (60) | 81 (112) | 167 (241) | 80 (112) | 8 (10) |
| index `manifest.bin` (8.9 KB) | data | 3 (4) | 34 (52) | 52 (66) | 68 (147) | 169 (243) | 62 (91) | 1 (2) |
| large `team_years/2026` (638 KB) | data | 3 (4) | 33 (44) | 52 (65) | 66 (87) | 153 (182) | 66 (91) | 32 (60) |
| small `team/254` (1.1 KB) | data | 3 (4) | 35 (53) | 50 (61) | 62 (90) | 150 (204) | 59 (81) | 0 (0) |

The large file's transfer on a new connection is 97 ms median (161 p90) against 32 ms
reused: a new TCP connection starts slow and grows its window.

**Where the time goes after TLS.** The baseline run (`baseline.sh` → `baseline.tsv`,
`baseline-summary.md`; Fri 12-11 08:08 PT, 29 reused-connection requests each, 2 per
second, interleaved by host) separates the round trip, Cloudflare's own front end, and
the cache:

| request, reused connection | n | server wait min | median | p90 | max |
|---|---|---|---|---|---|
| site `/cdn-cgi/trace` (answered by the edge itself) | 29 | 48 | 56 | 71 | 84 |
| site HTML `/teams` (assets Worker, HIT) | 29 | 53 | 69 | 119 | 143 |
| data `/cdn-cgi/trace` | 29 | 38 | 44 | 67 | 93 |
| data `team/254` (R2 behind the cache, HIT) | 29 | 54 | 69 | 86 | 130 |

With the round trip at a median 32 ms (TCP connect, 224 new connections, min 21, p90 52),
the edge's front end takes roughly 12 to 24 ms and the cache lookup 13 to 25 ms more.
The brief's first observation (70 to 160 ms after the TLS handshake) is typical: it is
one round trip plus 30 to 50 ms of edge time in the median, with a tail to 140 ms. The
site host answers `/cdn-cgi/trace` about 12 ms slower than the data host; the reason is
not known (believed: the Worker route on `statbotics.popcornpenguins.com/*` is matched
first).

**Fixed cost per request, or slow only when the edge copy is cold?** The figures support
a fixed cost per request. In the baseline run the same file was asked 29 times in a row
on one warm connection, every answer a HIT, and the server wait did not fall toward one
round trip: mean of requests 2 to 11 against requests 21 to 30 was 75 → 77 ms for the
data file `team/254`, 97 → 76 ms for the site HTML `/teams`, 64 → 61 ms for the site's
`/cdn-cgi/trace` (`baseline.tsv`). The minimum for the two files (53 and 54 ms) stays
about 20 ms above the median round trip and 30 ms above the shortest. The same holds in the timed run: across 224 reused-connection HITs the median
server wait is 68 ms, and 27 of them took over 100 ms. A cold copy (MISS) is a separate,
larger cost (section 2). Workers static assets and an R2 `.bin` HIT behind the cache, on
the same kind of connection in the same minute, give the same median (69 ms and 69 ms,
n = 29 each), so the site's files are served as fast as plain cached storage, not
slower; both carry the same edge cost on top of the round trip.

**Against the baseline from before the rebuild.** The capture of Thu 12-10 about
22:46 PT (old site: the Worker `statbotics-proxy` in front of the Cloud Run service,
data from `blobs-statbotics…`) recorded navigation `ttfb` of 92 to 142 ms on 20 pages,
one browser navigation per page, measured by `playwright-cli` from Navigation Timing
(from the start of navigation, so including the connection where one was opened)
([R-design-decisions-brief.md](R-design-decisions-brief.md), "Measured or seen"). The
new site's HTML on a new connection, measured by `curl` (dns + tcp + tls + server wait),
gives min 102, p10 111 to 121, median 143 to 168, p90 202 to 216 ms (n = 32 per
address). So the new site's first byte is no faster than the old one's, and at the
median likely 20 to 40 ms slower; the two were measured by different tools, a day apart,
with one sample per page before, so only "not faster" is firm. The rebuild's gain is
elsewhere: the data no longer waits on the mirror's server.

**Rewrite and Worker.** `/team/254` (rewrite through `_redirects`) median 67 ms against
`/_shell/team` 76 ms and `/teams` 72 ms (reused, n = 32 each): no cost from the rewrite
within the noise. The assets Worker's HIT (69 ms) and R2's HIT (69 ms) match in the
interleaved baseline. No plain cached file outside these two exists on the zone to
compare with; `/cdn-cgi/trace` stands in as the floor.

## 2. Cache behaviour

**Answer.** Everything the site serves and every immutable data file was a HIT at the
edge in the timed runs, but for one MISS in 448 requests. The edge copy of a data file lasts as long as Cloudflare keeps
it (`max-age=31536000, immutable`; ages of 8,000 to 16,000 s were seen); a MISS costs
about 180 ms more than a HIT. The index, `home/live` and `home/listing` are kept at the
edge for 60 s (the origin's `max-age=60`), so they are REVALIDATED or EXPIRED when no
one asked in the last minute, while browsers are told 14,400 s. The HTML cannot be
revalidated by a browser: it carries no validator.

Headers as served (`sizes.sh` → `sizes.tsv`, Fri 12-11 08:00 and 08:12 PT, one request
each, with `Accept-Encoding: gzip, deflate, br, zstd`):

| file | `cache-control` | validator | `cf-cache-status` seen | edge lifetime |
|---|---|---|---|---|
| HTML (all page kinds) | `public, max-age=0, must-revalidate` | none (no `ETag`, no `Last-Modified`) | HIT | held by the assets Worker's cache |
| `/_next/static/*` scripts and styles | `public, max-age=31536000, immutable` (from `_headers`) | weak `ETag` | HIT | long |
| `favicon.ico`, `tba.png` | `public, max-age=0, must-revalidate` | `ETag` | HIT | |
| index `manifest.bin` | `public, max-age=14400` to browsers | `ETag`, `Last-Modified` | HIT, REVALIDATED | 60 s (origin `max-age=60`, rewritten to 14400 for browsers by the zone's Browser Cache TTL) |
| `home/live`, `home/listing` | `public, max-age=14400` to browsers | `ETag`, `Last-Modified` | HIT, EXPIRED | 60 s |
| `v2/…` data files, `hist/…` | `public, max-age=31536000, immutable` | `ETag`, `Last-Modified` | HIT, MISS | long |
| `icons/{year}/{start}` | `public, max-age=86400` | `ETag`, `Last-Modified` | HIT | one day |

How often a request is not a HIT, timed run (`ttfb.tsv`, n = 64 per file): HTML `/teams`
0, `/team/254` 1 MISS (server wait 276 ms), `/_shell/team` 0, script 0, `team_years/2026`
0, `team/254` 0, `manifest.bin` 3 REVALIDATED (server wait median 158 ms against 65 ms for
its 61 HITs). With rounds about 12 s apart, the edge copy's 60 s ran out about six times
during the run, and the first request after each expiry (this strand's or another
reader's) paid the revalidation; the spaced run below measures the case of a visitor
arriving in a quiet minute.

**Cost of a miss** (`miss.sh` → `miss.tsv`, `miss-summary.md`; Fri 12-11 08:09 to 08:11
PT): 26 rarely read files of old seasons (20 event files, 6 season files of 2.8 to
463 KB), each asked twice on one connection, 4 s apart. Every first request was a MISS
and every second a HIT:

| request | n | server wait min | median | p90 | max |
|---|---|---|---|---|---|
| first (MISS) | 26 | 170 | 243 | 324 | 585 |
| second (HIT, same connection) | 26 | 32 | 64 | 73 | 126 |

The largest misses were the slowest (`hist/3/team_years/2007` 585 ms,
`hist/4/team_years/2016` 562 ms). A first visitor to an old season's event or team pays
this once per edge; with tiered caching off on the zone (`tiered_caching: off` in
`cloudflare-config.json`) each Cloudflare location misses on its own.

**Conditional requests.** A script asked with `If-None-Match` gets 304 (196 ms on a new
connection, one sample). The index and `home/live` asked as a repeat visit asks them
(`max-age=0` and `If-None-Match`) get 304 with no body; a 304 costs the same round trip
and edge time as a 200 for these small files, so what matters is whether the edge holds
a fresh copy.

**The index and the home files spaced more than 60 s apart** (`revalidate.sh` →
`revalidate.tsv`; Fri 12-11 08:13 to 08:21 PT; 8 rounds 70 s apart; each round asked the
index, `home/live` and `home/listing` as a repeat visit does, on a new connection and
then again on the same connection):

| file | n (new connection) | not a HIT | server wait, HIT | server wait, REVALIDATED |
|---|---|---|---|---|
| index `manifest.bin` | 8 | 3 (REVALIDATED) | 38 to 72, median 62 (n = 5) | 119, 122, 142 |
| `home/live` | 8 | 7 (REVALIDATED) | 51 (n = 1) | 122 to 301, median 152 |
| `home/listing` | 8 | 7 (REVALIDATED) | 65 (n = 1) | 130 to 181, median 153 |
| all three | 24 | 17 | median 62 (n = 7) | median 151 (n = 17) |

All 24 answers were 304. The second request in each round, a second later, was a HIT
every time (24 of 24, median 57 ms). The index was a HIT in 5 of 8 rounds even though
this strand last asked 70 s earlier: its `age` (5 to 29 s) shows other readers refresh
it at the edge, so for the index the miss rate depends on traffic; the two home files,
read by fewer visitors, were revalidated in 7 of 8 rounds. An edge revalidation adds
about 90 ms to the request (151 against 62 ms median).

**`cache-control` the browser receives, per kind of data file** (`sizes.tsv` and single
requests, Fri 12-11 08:12 to 08:25 PT). The zone's Browser Cache TTL (14,400 s) raises a
smaller `max-age` and leaves a larger one alone:

| data file | stored with | browser receives |
|---|---|---|
| index `manifest.bin` | `public, max-age=60` | `public, max-age=14400` |
| `home/live`, `home/listing` | `public, max-age=60` | `public, max-age=14400` |
| `v2/…` versioned files (lists, season files, event, team, team part files) | `public, max-age=31536000, immutable` | the same |
| `hist/…` past-season files | `public, max-age=31536000, immutable` | the same |
| `icons/{year}/{start}` | `public, max-age=86400` | the same |

The page reads the index and the home files with `cache: "no-cache"`, so the 14,400 s
does not leave a stale copy in use; it only lets the browser send a conditional request
instead of a full one.

**What `max-age=0, must-revalidate` costs a repeat visit.** With no validator the
browser cannot send a conditional request, so a repeat visit downloads the HTML again:
about 4 KB compressed, one round trip on a live connection (median 68 ms here) or a new
connection's 160 ms. A 304 would cost the same round trip, so the missing validator
costs bytes, not time, at this size.

**Is the data address cached at all?** Yes. Cloudflare caches R2 behind a custom domain
by file extension, and `.bin` is on its list ([DEPLOY.md](../../../../rig/deploy/DEPLOY.md),
"Caching facts seen on the real account"); every `v2/…` file in the timed runs was a HIT
with `age` up to 16,187 s. The zone's cache rules could not be read: the token answers
403 for the rulesets (`cloudflare-config.json`).

## 3. Compression and size

**Answer.** HTML, scripts, styles and the favicon are compressed in transit, with zstd
when the client offers it (brotli when it offers only brotli); compression shrinks them
3 to 5 times. The `*.bin` files are sent as stored, uncompressed in transit; they are
zlib inside, so compressing them again in transit would gain little (believed). PNGs are sent as stored.

| kind | compressed in transit | example: transfer / uncompressed bytes |
|---|---|---|
| HTML | zstd (br when only br is offered) | `/teams` 4,402 / 26,979 |
| styles | zstd | main 15,832 / 80,052 |
| scripts | zstd | `_app` 75,650 / 234,912; `4b358913` 103,455 / 300,862 |
| `*.bin` | none, `application/octet-stream`, zlib inside | `team_years/2026` 637,501 / 637,501 |
| PNG | none | `tba.png` 50,177 |

**Bytes per focus page kind** (`page_bytes.py` over `sizes.tsv`; the scripts are every
`<script src>` and stylesheet in the live HTML except the `nomodule` polyfills, which a
modern browser skips; the live HTML of all six page addresses is byte-identical to
`frontend/out`, checked Fri 12-11 07:59 PT). The data files are those the code reads
before content can be drawn (from `frontend/src/api/`); scripts loaded later by dynamic
import are not counted and are strand A's to see.

| page kind (scenario) | HTML | styles | scripts (count) | site total | data before content drawn | total | navbar lists, read in parallel |
|---|---|---|---|---|---|---|---|
| home | 4,184 | 15,832 | 190,124 (9) | 210,140 | 2,249 (`home/listing`, `home/live`) | 212,389 | 126,396 (index, `teams/all`, `events/all`) |
| teams (2027) | 4,402 | 15,832 | 444,788 (20) | 465,022 | 19,741 (index, top-100 file) | 484,763 | 117,465 |
| team (`/team/254`, season 2026) | 3,951 | 15,832 | 309,379 (18) | 329,162 | 124,324 (index, team part 0, `team/254`, `team/254/2026`) | 453,486 | 117,465 |
| event (`2026cmptx`) | 4,011 | 15,832 | 482,134 (21) | 501,977 | 32,154 (index, event file) | 534,131 | 117,465 |
| match (`2026cmptx_f1m1`) | 3,820 | 15,832 | 197,771 (10) | 217,423 | 32,154 (index, event file) | 249,577 | 117,465 |

All figures are bytes on the wire. The team page of the current season (2027) reads no
`team/254/2027` file; it is built from `team_years/2027` (407,487 bytes),
`team_to_events` (19,611) and the team's event files, so it needs about 430 KB of data
instead of 104 KB. After content is drawn, the teams page also reads the full
`team_years/2027` (407,487 bytes).

**Largest data files** (`sizes.tsv`): `team_years/2026` 637,501; `team_years/2019`
(past season) 571,497; `hist/4/team_years/2016` 463,311; `icons/2026/0` 413,432;
`team_years/2027` 407,487; `noteworthy_matches/2026` 166,395; `event/2019casj` (past
event) 132,575; `team/254/2026` 104,380; `hist/4/event/2016pawch` 102,768; `teams/all`
95,082. A typical event file is 20 to 30 KB.

**Team icon files.** Each `icons/{year}/{start}` file holds the icons of 1,000 team
numbers; the 11 files of 2027 are 270,169 to 404,020 bytes each, 3,984,742 in all (HEAD
requests, Fri 12-11 08:05 PT). The table component draws an icon per row
(`src/components/Table/shared.tsx`), so a table whose rows span many thousands of team
numbers (the teams page) can read most of these files. They arrive after the rows can be
drawn (placeholders first), but on a slow link they share the bandwidth with the data
the page is still reading (believed; strand A sees the order).

## 4. Protocol and connections

**Answer.** Both addresses use HTTP/2 with TLS 1.3. The site address offers HTTP/3; the
data address does not. Both resolve to the same two addresses and the site's
certificate covers the data address, so the edge would serve the data address on the
site's connection (tested: 200 HIT); but a page's data `fetch` is sent without
credentials, which Chrome keeps on a separate connection (believed), so the data address
costs a second TCP and TLS handshake. Session resumption works, 0-RTT is off, Early
Hints are off, and no request to the data address needs a CORS preflight.

| item | site address | data address | source |
|---|---|---|---|
| addresses | 104.21.15.192, 172.67.163.203 | the same two | `getent ahosts` |
| certificate names | `popcornpenguins.com`, `*.popcornpenguins.com` | `data-statbotics.popcornpenguins.com`, `38389603.sni.cloudflaressl.com` | `openssl s_client` |
| ALPN | h2 | h2 | `openssl s_client` |
| HTTP/3 | `alt-svc: h3=":443"; ma=86400` | no `alt-svc` | response headers |
| TLS | 1.3, `TLS_AES_256_GCM_SHA384`, X25519 | 1.3 | `openssl s_client` |
| session resumption | yes (`Reused`, ticket lifetime 64,800 s) | yes | `openssl -sess_in` |
| 0-RTT | off (`Max Early Data: 0`, zone `0rtt: off`) | off | `openssl`, `cloudflare-config.json` |
| Early Hints (103) | none sent; zone `early_hints: off`; no `Link` header | none | `curl -D`, zone settings |
| CORS | | `access-control-allow-origin: *`, `access-control-expose-headers: ETag` | response headers |

HTTP/3 was not measured: this `curl` build has no HTTP/3 support and no QUIC library is
installed. A browser uses HTTP/3 only after it has seen `alt-svc`, so a first visit uses
HTTP/2 either way.

**Connection coalescing.** Sent on a TLS connection opened for the site address (server
name `statbotics.popcornpenguins.com`), a request with `Host:
data-statbotics.popcornpenguins.com` returned 200 HIT for `manifest.bin`
(`openssl s_client`, Fri 12-11 08:02 PT). So coalescing is possible at the edge. The
reader calls `fetch(url)` or `fetch(url, {cache: "no-cache"})`
(`frontend/src/api/storage.tsx`, `frontend/src/api/core/reader.ts`) with the default
credentials mode, which sends no cookies across origins; Chrome pools such requests
apart from the page's own, so the data address gets its own connection (believed, from
Chrome's connection pooling; strand A's log of connection ids can confirm). That
connection costs DNS (a second name), TCP and TLS: median 3 + 34 + 52 ms here.

**Preflight.** No request to the data address needs one: the reader sets no header of
its own, and the `Cache-Control: max-age=0` a browser adds for `cache: "no-cache"` is the
browser's, not the page's. `access-control-max-age` is not sent and not needed.

**How the site address reaches `statbotics-site`.** The documents disagree (the
calibration run describes a custom domain; DEPLOY.md a Worker route). The live
configuration, read Fri 12-11 08:03 and 08:25 PT (`cloudflare-config.json`,
`cf_workers.py` → `cloudflare-workers.json`):

| what | value |
|---|---|
| Worker routes on the zone | `statbotics.popcornpenguins.com/*` → `statbotics-site`; `api-statbotics.popcornpenguins.com/*` → `statbotics-proxy`; `blobs-statbotics.popcornpenguins.com/*` → `statbotics-blob-proxy` |
| Worker custom domains naming statbotics | `preview-statbotics.popcornpenguins.com` → `statbotics-site` |
| `statbotics-site` | `has_assets: true`, `has_modules: false` (no code), modified Fri 12-11 05:22 PT |
| data address | R2 custom domain of bucket `statbotics-site`, no Worker route |
| Worker invocations, Fri 12-11 07:55 to 08:25 PT (this strand's whole run, about 300 requests to the site address) | `statbotics-proxy` 122, `statbotics-site` none listed, `statbotics-blob-proxy` none |

So the live path is the Worker route, as DEPLOY.md says. No code runs on a page's
request: the assets Worker is billed no invocation, and the 122 invocations of
`statbotics-proxy` are traffic to the mirror's server's address (this strand sent none
there; believed to be API clients and the site's two exceptions). Whether a redirect or
transform rule sits in the path cannot be read (rulesets answer 403), but the responses
show none: every site address answered 200 directly, with no redirect, the same bytes as
the export and no added header beyond Cloudflare's standard ones.

**Zone settings that touch delivery** (`cf_read.py` → `cloudflare-config.json`, read-only,
Fri 12-11 08:03 PT): HTTP/2 on, HTTP/3 on, TLS 1.3 on, brotli on, Rocket Loader off,
Email Obfuscation on, Browser Cache TTL 14,400 s, cache level aggressive, Polish off,
Mirage off, minify off, tiered caching off. The site is served by the Worker route
`statbotics.popcornpenguins.com/*` → `statbotics-site`; the data address is the R2
custom domain of bucket `statbotics-site`. Cache rules, regional tiered cache and Web
Analytics could not be read (403 for this token).

## 5. Other requests

**Answer.** Cloudflare injects nothing into the HTML: the live HTML of all six page
addresses is byte-identical to the export, with no Rocket Loader, no email obfuscation
script and no Web Analytics beacon. No request to a third party or to the mirror's
server is needed before content drawn, as far as the HTML and bundles show.

| request | from | when | could delay content drawn |
|---|---|---|---|
| Google Analytics, `www.googletagmanager.com/gtag/js` | `src/pages/_app.tsx`, `next/script` `strategy="afterInteractive"` | after the page is interactive | no (believed: competes for the network on slow links) |
| Google Fonts, `fonts.googleapis.com/css?family=Roboto` | `@import` inside the main stylesheet | never, believed: the `@import` comes after other rules in the built CSS, and a browser ignores an `@import` that is not at the top | no, if ignored; if a browser does load it, the stylesheet would wait for a third origin |
| The Blue Alliance API `/team/frc…/media/{year}`, then an imgur image | `getMediaUrl` in `src/utils.tsx`, from `pagesContent/team/overview.tsx` and the match image row | after the team-year or match data arrives | not the content itself; the `X-TBA-Auth-Key` header makes each call need a preflight (believed) |
| The mirror's server | `src/api/serverExceptions.ts` | only with a Noteworthy or Upcoming Matches filter chosen | no, not on a first load |
| `favicon.ico` | `<link rel="icon">` | in parallel | no |

## 6. Consistency

**Answer.** The edge is consistent in place (all 634 timed responses from LAX, HTTP/2)
but not in time. Server wait on a reused connection for a HIT ranges 31 to 292 ms (median
68, p90 105; 27 of 224 over 100 ms). On a new connection, 13 of 224 requests took more
than 250 ms to first byte. The slow samples are of three kinds: a cache MISS or
revalidation (one MISS at 276 ms, three index revalidations at 158 to 176 ms); a lost
TCP packet (one TCP connect of 1,027 ms, believed a retransmitted SYN); and HIT requests
whose server wait alone runs 140 to 363 ms with no visible cause. The slow server waits
do not follow the round trip: per round, median TCP connect and median reused server wait
correlate at r = 0.16 (32 rounds), so the tail is the edge's, not the path's (believed).

Spread per file, from `ttfb-summary.md` (min / median / p90 / max, ms):

| file | new: time to first byte | reused: server wait | slowest samples (Pacific, Fri 12-11) |
|---|---|---|---|
| HTML `/teams` | 106 / 168 / 216 / 1,162 | 40 / 72 / 136 / 142 | new 08:02 TCP 1,027 ms; reused 08:07:35 142 ms HIT |
| HTML `/team/254` | 102 / 143 / 202 / 427 | 39 / 67 / 93 / 129 | new 08:03:22 wait 363 ms HIT; 08:05:22 276 ms MISS |
| HTML `/_shell/team` | 104 / 167 / 213 / 631 | 41 / 76 / 92 / 201 | new 08:04:23 631 ms HIT |
| script `framework` | 87 / 167 / 241 / 408 | 42 / 80 / 112 / 140 | new 08:07:59 wait 310 ms HIT |
| index `manifest.bin` | 107 / 169 / 243 / 375 | 31 / 62 / 91 / 163 | new 08:05:11 wait 176 ms REVALIDATED |
| `team_years/2026` | 95 / 153 / 182 / 367 | 35 / 66 / 92 / 292 | 08:05:24 292 ms reused HIT |
| `team/254` | 111 / 150 / 204 / 578 | 32 / 59 / 82 / 162 | new 08:03:24 578 ms (TCP 249 ms) |

## What delivery costs against 250 ms

The least time delivery alone takes, counting only the requests that must happen one
after another before content can be drawn, with no time for script parsing, running or
painting. "Median" uses the medians above; "best" uses the minimum of each step.

The cold request chain is the same shape for every page kind:

```mermaid
flowchart TB
  A["HTML, new connection<br/>to the site address"] --> B["styles and scripts<br/>on the same connection"]
  B --> C["scripts run"]
  C --> D["new connection<br/>to the data address"]
  D --> E["index manifest.bin<br/>(not for home)"]
  E --> F["team part file<br/>(team only)"]
  F --> G["page's data file"]
  E --> G
```

Steps, median (best), ms, from sections 1 and 2: HTML on a new connection 160 (87);
scripts and styles on the live connection, server wait plus transfer of 200 to 480 KB,
about 80 + 25 = 105 (45); first data request on a new connection 160 (95); each further
data request in the chain 65 (32), plus 10 to 30 ms of transfer for a 100 KB file.

**Cold load, from this vantage point** (container, about 30 ms round trip to LAX):

| page kind | data requests in the chain | delivery alone, median | best |
|---|---|---|---|
| home | 1 (fixed paths, no index) | 160 + 105 + 160 ≈ 425 | 87 + 45 + 95 ≈ 227 |
| teams | 2 (index, top-100 file) | 425 + 65 ≈ 490 | 227 + 32 ≈ 259 |
| team, season 2026 | 3 (index, team part, team-year file of 104 KB) | 425 + 65 + 85 ≈ 575 | 227 + 32 + 45 ≈ 304 |
| event | 2 (index, event file) | ≈ 490 | ≈ 259 |
| match | 2 (index, event file) | ≈ 490 | ≈ 259 |

A cache miss on the page's data file adds about 180 ms (an old season's event or team);
an edge revalidation of the index or of the home files adds about 90 ms (the first
visitor in a quiet minute; seen in 17 of 24 requests spaced 70 s apart).

**Repeat load** (same browser, page loaded before): scripts and styles come from the
browser's cache (`immutable`). The HTML is fetched again in full (no validator). What the
data needs depends on IndexedDB (`frontend/src/api/storage.tsx`): a copy still fresh
(60 s for live seasons, an hour for others) is used before the reader runs, with no
request. Past that, the reader revalidates the index (`no-cache`, a 304 when unchanged)
and then reads the data file, which the browser's HTTP cache holds (`immutable`), so the
index's round trip is the only data request. The home page reads `home/listing` and
`home/live` with revalidation every time (two 304s in parallel).

| repeat load | delivery alone, median | best |
|---|---|---|
| within the IndexedDB lifetime, connections still open | HTML 68 | 31 |
| within the IndexedDB lifetime, new connection | HTML 160 | 87 |
| past it, connections still open | HTML 68 + index 62 ≈ 130 (+ about 90 when the edge revalidates the index) | ≈ 65 |
| past it, new connections | HTML 160 + index on a new connection 160 ≈ 320 (+ about 90) | ≈ 180 |

**A visitor at home (reasoning from round trips, not measured).** Each step above is a
number of round trips plus edge time (about 35 ms median, sections 1 and 6). A new
connection costs DNS (one round trip to the resolver unless cached), TCP (one), TLS 1.3
(one) and the request (one); a request on a live connection costs one. The cold chain
for the event page is then about 4 (HTML) + 1 (scripts) + 4 (data connection and index)
+ 1 (event file) = 10 round trips plus about 4 × 35 ms of edge time, plus transfer of
about 530 KB, which on a new connection also needs several round trips of TCP slow start.

| network profile | round trip | event page, delivery alone (believed) |
|---|---|---|
| `broadband` | 40 ms | 10 × 40 + 140 + 530 KB at 50 Mbit/s (85 ms) ≈ 625 ms, more with slow start |
| `phone` | 150 ms | 10 × 150 + 140 + 530 KB at 9 Mbit/s (470 ms) ≈ 2,100 ms |

The round-trip count, not bytes or the edge's speed, dominates: the two serial new
connections (site, then data address only after the scripts have run) and the
index-before-file step are where delivery spends most of its time. Each could be named a
remedy in one line (a `preconnect` to the data address; resolving data paths without the
index for files whose address is known), and neither removes enough on its own to reach
250 ms on a cold load from home.

## Not measured, and why

- HTTP/3: no client support in the container (`curl` built without HTTP/3, no `aioquic`).
- The zone's cache rules, regional tiered cache and Web Analytics settings: the API token
  answers 403.
- Whether the browser coalesces or splits the data address's connection, and whether the
  Google Fonts `@import` is fetched: these need a browser (strand A).
- Sizes of Google Analytics and The Blue Alliance responses: outside the three addresses
  this strand may request.
- The custom domain `preview-statbotics.popcornpenguins.com` against the Worker route on
  the site address: the preview address is outside the three addresses this strand may
  request, so the two paths to `statbotics-site` were not timed side by side.
- The diagram in the closing section was not rendered here (mermaid-cli is known to
  crash in this container); it uses only plain `flowchart TB` nodes and edges.
