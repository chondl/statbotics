# Delivering live event JSON within a 250 ms redraw: Cloudflare facts

Researched Wed 2026-12-16 (Pacific). Part of [the research behind the server-on-Cloudflare
design](README.md). Dates in brackets are the page's `dateModified` (or the post's publication
date). "Not confirmed" means no primary page said it. Adds to
[the platform facts](platform-facts.md) and [the edge controls facts](edge-controls-facts.md)
without repeating them; those files are cited where relied on. "DO" below is a Cloudflare
Durable Object in general, not the design's row store.

**Workload used in the computed figures.** 50 events × one update every 5 minutes × 10 hours =
**6,000 updates a day**; each update rewrites 2 files (matches, rankings) unless stated. Crowd: 20,000
open pages at one event, 120 scored matches in its 10-hour day. Prices: R2 Class A $4.50/M, Class B
$0.36/M; Workers requests $0.30/M after 10 M/month; DO requests $0.15/M after 1 M/month
([platform facts](platform-facts.md) section 6).

## 1. R2 files behind a custom domain on a Free zone

| Fact | Source |
|---|---|
| JSON is **not cached by default**: "HTML and JSON are not cached unless you create a Cache Rule" | https://developers.cloudflare.com/cache/interaction-cloudflare-products/r2/ [2026-05-07] |
| Caching by file extension, not MIME type; "The Cloudflare CDN does not cache HTML or JSON by default" | https://developers.cloudflare.com/cache/concepts/default-cache-behavior/ [2026-09-14] |
| Origin `Cache-Control: public, max-age>0` makes a response cacheable; `no-store`, `no-cache`, `max-age=0`, `Set-Cookie` do not; no header: 200 cached **120 min**, 404 cached 3 min | same page |
| Cache Rules: Free **10**, Pro 25, Business 50, Enterprise 300 | https://developers.cloudflare.com/cache/how-to/cache-rules/ [2026-08-14] |
| Minimum **Edge Cache TTL** (the override setting): Free **2 hours**, Pro 1 hour, Business/Enterprise 1 s. Minimum Browser Cache TTL 1 s on all plans | https://developers.cloudflare.com/cache/how-to/edge-browser-cache-ttl/ [2026-08-14] |
| Cloudflare "respects the origin web server's cache headers … unless an Edge Cache TTL cache rule overrides" them; Origin Cache Control is on and cannot be turned off below Enterprise | default-cache-behavior page; https://developers.cloudflare.com/cache/how-to/cache-rules/settings/ [2026-12-04] |
| R2 objects carry `cacheControl` HTTP metadata and an `httpEtag`; R2 supports all conditional headers except `If-Range` | https://developers.cloudflare.com/r2/api/workers/workers-api-reference/ [2026-12-08] |

So a Free zone can cache JSON with a Cache Rule that marks it eligible and keeps the origin's
`Cache-Control`; a short origin `max-age` (seconds) is honoured per the precedence text. **Not
confirmed:** an explicit page stating that a `max-age` below 2 hours is honoured on Free, and that a
custom domain returns the object's `cacheControl` metadata as `Cache-Control`. A third-party Free-zone
election site added a per-minute query-string key, saying the 2-hour floor blocked a shorter override
(https://github.com/joshuaofisrael/midterm-map/pull/69, not a Cloudflare source).

**Directives** (https://developers.cloudflare.com/cache/concepts/cache-control/ [2026-06-30];
https://developers.cloudflare.com/cache/concepts/revalidation/ [2026-11-21]):
- `stale-while-revalidate`: supported, no plan restriction stated; **fully asynchronous since
  Feb 26, 2026**; "All requests during revalidation are served stale with an UPDATING status until the
  origin responds" (https://developers.cloudflare.com/changelog/product/cache/). Stale is served only
  if the origin sends the directive.
- **`s-maxage` disables `stale-while-revalidate`** (implies `proxy-revalidate`); `must-revalidate` and
  `no-cache` also disable stale serving (status `EXPIRED`). The documented workaround, `max-age` +
  `stale-while-revalidate` at the origin with a separate Edge Cache TTL in a Cache Rule, runs into the
  Free 2-hour floor, so on Free the same `max-age` governs edge and browser.
- `stale-if-error`: served on 500/502/503/504 only; ignored with `s-maxage`, `must-revalidate`,
  `no-cache`, `proxy-revalidate`, or Always Online.
- **Revalidation:** after expiry Cloudflare sends `If-None-Match` (cached ETag) and
  `If-Modified-Since`; a 304 resets the TTL. A 200 repeating the cached ETag can block replacement,
  "especially relevant with Tiered Cache". Whether R2 answers a custom-domain revalidation with 304
  and whether that is billed as a Class B GetObject: **not confirmed**. R2's pricing page lists
  GetObject as Class B and says failed-for-other-reasons requests are billed by class
  (https://developers.cloudflare.com/r2/pricing/ [2026-12-15]).

**Per data centre, tiers.** The zone cache is per data centre; Smart Tiered Cache (Free, no price
stated) picks one upper tier per origin, for R2 "the upper-tier data center with the lowest latency to
your R2 bucket", so lower tiers fill from it rather than from R2
(https://developers.cloudflare.com/cache/how-to/tiered-cache/ [2026-11-03]; R2 page above). Lower
tiers revalidate against the upper tier (revalidation page). Cache Reserve needs ≥10 h TTL
([edge controls facts](edge-controls-facts.md) section 5) and since Sep 28, 2026 every purge
forces a Cache Reserve miss (changelog): no use for minute-scale files.

**R2 consistency** (https://developers.cloudflare.com/r2/reference/consistency/ [2026-11-10]):
read-after-write "Strongly consistent: readers will immediately see the latest object globally"; last
writer wins; through a caching domain "the consistency model is necessarily relaxed": the old object
is served until TTL, eviction or purge; cached 404s persist to their TTL. With nothing cached, an
overwrite is visible on the next custom-domain read (no delay figure published beyond "immediately").
R2 data lives in one region with an internal tiered read cache
(https://developers.cloudflare.com/r2/how-r2-works/ [2026-12-08]).

## 2. Getting a change to readers

Purge limits (https://developers.cloudflare.com/cache/how-to/purge-cache/ [2026-09-29]): every
method on every plan since Apr 3, 2025. **Single-URL purge: Free 800 URLs/s**, Pro/Business 1,500,
Enterprise 3,000; 100 URLs per request (500 Enterprise). Tag/prefix/host: Free 5 requests/min, bucket
25 ([edge controls facts](edge-controls-facts.md) section 5). Propagation: "reflected
immediately" (Instant Purge); a 200 means received; the only figure is the 2024 blog's under 150 ms
(https://blog.cloudflare.com/instant-purge/, cited in [the edge controls facts](edge-controls-facts.md)). A purge price: none stated
on the pages read. **Invalidate** (Sep 28, 2026, changelog) marks content stale so the next request
revalidates by ETag instead of refetching.

| Approach | What a reader sees | Calls and R2 operations per day (computed) | List cost per day |
|---|---|---|---|
| Long TTL + purge by URL after each write | New data on the next request after purge (+ propagation); first request per data centre after purge is a miss (collapsed, section 3) | 6,000 purge calls (12,000 URLs) = 0.14 URLs/s against 800/s; 12,000 Class A writes; ~12,000 Class B refills via one upper tier | Class A $0.05, Class B $0.004; inside free 1 M A / 10 M B per month at up to ~40 such days |
| Short TTL `T`, no purge | Data up to `T` old after the write; with `stale-while-revalidate` one more stale answer per data centre | 12,000 Class A; Class B ≈ hot files × 36,000/`T` per R2-facing tier: 100 files, `T` = 10 s → 360,000 with Smart Tiered Cache; × data centres with readers without it | `T` = 10 s: $0.05 + $0.13; `T` = 2 s: $0.05 + $0.65 |
| New key per version + small index file with short TTL | Index staleness `T` plus a second round trip (index, then data); each new data key is a miss in each data centre on first read | 18,000 Class A (data + index); index Class B 50 × 36,000/`T` (`T` = 10 s → 180,000); immutable data files ~6,000 × upper tier | $0.08 + $0.07 |
| Cache tags or prefixes | As purge by URL | 6,000 tags/day = 10/min average, above 5 req/min unless batched (≥2 tags per call; 100 operations per call) | As purge by URL |

## 3. The crowd in one place

- **Request collapsing** (default-cache-behavior page, "Request collapsing" section, read via
  https://developers.cloudflare.com/cache/llms-full.txt): "When multiple requests arrive simultaneously
  at a single Cloudflare data center for the same asset that is not in cache", Cloudflare "uses a cache
  lock", "only sends one request at a time to the origin for a given asset from a single location";
  the rest wait and the response is streamed to them
  (https://blog.cloudflare.com/introducing-concurrent-streaming-acceleration/). On expiry with
  `stale-while-revalidate`, all requests get stale `UPDATING` until the one revalidation returns
  (section 1). So R2 sees about one request per data centre per expiry or purge, and with Smart Tiered
  Cache about one per upper tier. Without `stale-while-revalidate`, waiting readers pay the R2 round
  trip. Whether one city's crowd lands on one data centre: not confirmed.
- **WAF rate limiting** on Free: one rule, IP only, 10 s period, opt-in
  ([edge controls facts](edge-controls-facts.md) section 3). None applies unless created.
- **HTTP DDoS managed ruleset** (always on): actions Block, Managed Challenge, Interactive Challenge;
  sensitivity High (default), Medium, Low, Essentially Off; non-Enterprise customers "can only create
  one override … and they cannot customize the rule expression"; which levels Free may pick: not
  confirmed; Log is Enterprise-only
  (https://developers.cloudflare.com/ddos-protection/managed-rulesets/http/ and
  .../override-parameters/ [both 2026-04-15]). Signatures are per fingerprint, and source IP is left
  out when it is a weak signal; the stated false-positive fix is lowering sensitivity
  (https://developers.cloudflare.com/ddos-protection/about/how-ddos-protection-works/ [2026-04-15]).
  An "Origin Protect" rule fires on high origin error rates, default 1,000 errors/s, all plans.
- **Bot Fight Mode**: opt-in product; "may challenge API or mobile app traffic"; "You cannot bypass or
  skip Bot Fight Mode using WAF custom rules or Page Rules"
  (https://developers.cloudflare.com/bots/get-started/bot-fight-mode/ [2026-08-03]).
- **Under Attack mode**: off by default, interstitial for every visitor, manual only
  (https://developers.cloudflare.com/fundamentals/reference/under-attack-mode/ [2026-04-20]).
- **Challenges on fetch**: a challenge page "fails when the browser expects a non-HTML response, such
  as an AJAX or XHR (fetch) request"; fix offered is Turnstile pre-clearance
  (https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/
  [2026-10-20]); the response carries `cf-mitigated: challenge` for detection
  (https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response).
- **Guidance for stadium or venue NAT traffic**: none found in Cloudflare documentation. Whether DDoS
  rules or the zone's security level act on cache hits from one IP at thousands of requests per
  second: not confirmed.
- **Protocols**: HTTP/3 on all plans, client side only
  (https://developers.cloudflare.com/speed/optimization/protocol/http3/ [2026-12-06]); 0-RTT on all
  plans, **off by default**, GET/HEAD/OPTIONS only
  (https://developers.cloudflare.com/speed/optimization/protocol/0-rtt-connection-resumption/
  [2026-10-16]). Data on the page's own hostname reuses the page's connection; an R2 custom domain on
  a different hostname needs its own handshake (HTTP connection semantics; Cloudflare connection
  coalescing across hostnames: not confirmed).

## 4. Pushing instead of polling

**Durable Objects with WebSocket hibernation**
(https://developers.cloudflare.com/durable-objects/platform/pricing/ [2026-12-11];
https://developers.cloudflare.com/durable-objects/best-practices/websockets/ and
https://developers.cloudflare.com/durable-objects/api/websockets/ [both 2026-11-18];
https://developers.cloudflare.com/durable-objects/platform/limits/ [2026-11-13]):
- Opening a socket is one request; incoming messages bill at 20:1; **outgoing messages are free**;
  protocol pings free and do not wake the object; hibernated objects bill no duration.
- Connections per object: canonical pages say "thousands of clients per instance"; **32,768** appears
  only in a mirror copy (developers.cloudflare.com:2053/durable-objects/api/websockets): not confirmed.
  Soft limit 1,000 requests/s per object; received message up to 32 MiB; attachment 16,384 bytes;
  guidance to batch 10-100 messages per frame.
- **Deploys:** hibernated sockets stay connected when the object adopts new code; a forced update
  (`immediate`, or `max_delay` reached before hibernation) and any restart **disconnect all sockets**.
- Pricing Example 4: 100 objects × 100 hibernating sockets, one message/min each: $20.65/month.

**Server-sent events.** A plain Worker streaming a response bills no duration (Workers bill CPU,
[platform facts](platform-facts.md) section 6) and holds no limit while the client is connected,
but cannot receive a broadcast without polling something. A DO holding an open HTTP response cannot
hibernate and bills duration; non-hibernating connections drop on update
([edge controls facts](edge-controls-facts.md) section 4).

**Pub/Sub / Realtime.** https://developers.cloudflare.com/pub-sub/ now shows the developer home page;
the last product FAQ said private beta, pricing undecided: GA not confirmed. Cloudflare Realtime is
WebRTC (SFU/TURN $0.05/GB after 1,000 GB; RealtimeKit beta)
(https://developers.cloudflare.com/realtime/sfu/platform/pricing/): not a broadcast-to-browsers product.

**Plain polling with conditional requests.** A cached static file answers polls at the edge; a 304 to
the browser carries no body. No per-request price for zone cache hits appears on any page read here;
through a Worker each poll, 200 or 304, is a billed request ($0.30/M).

**20,000 pages, one event, 120 scored matches, 10 hours (computed):**

| Approach | Requests | Cost for the day | What could go wrong |
|---|---|---|---|
| Static file, poll every 10 s | 72 M edge requests; R2 ≈ 1 per TTL per R2-facing tier | No Worker charge; R2 Class B cents | Up to 10 s + TTL late; security products acting on one IP (section 3) |
| Same polling through a Worker / Workers Caching | 72 M billed requests | **≈ $21.60** (less 10 M/month included) | Cost grows with crowd × poll rate |
| DO hibernation push of "file changed" + static fetch | 20,000 connects (× reconnects); 2.4 M static fetches | DO requests ≈ $0.003-$0.02; duration negligible | 20,000 fetches of one key at once: a miss collapses per data centre (section 3); restart or forced deploy drops all sockets, reconnect at 1,000 req/s soft limit ≈ 20 s; phones drop sockets on sleep |
| DO push carrying the data | Same connects; outgoing free | Same | Payload × 20,000 per match from one object's location; CPU per broadcast: no figure |
| SSE from a DO | 20,000 requests; object active 10 h = 4,500 GB-s | Inside 400,000 GB-s/month for ~88 such days | Cannot hibernate; dropped on every update |

The static-files rule holds for the first load in every push row: the page and its data still come from static files;
only the update channel (a WebSocket to a DO) runs code, and only for open pages.

## 5. A Worker on the data path

- **Workers Caching** (https://blog.cloudflare.com/workers-cache/ Jul 6, 2026;
  https://developers.cloudflare.com/workers/cache/limitations/ [2026-12-15]): hits do not run the
  Worker or bill CPU but **bill a request**; no separate cache charge. Concurrent misses are
  **collapsed per cache key per data centre** (the Worker runs once); the Cache API does not collapse.
  `stale-while-revalidate` gives `UPDATING` with "No user waits". `stale-if-error`: not covered.
  `ctx.cache.purge()` always at Free-tier purge limits (5/min, bucket 25; [edge controls facts](edge-controls-facts.md) section 5); Worker version
  in the key, so a deploy starts cold unless `cross_version_cache`
  ([platform facts](platform-facts.md) section 6).
- **Latency added**: no figure for a Workers Caching hit or for a Worker before an origin (blog and
  [edge controls facts](edge-controls-facts.md) section 8). A miss adds the hop to the DO's
  single location (DO latency, section 6).
- **Purge by tag at these rates**: 6,000 updates/day = 10/min, double the 5/min limit; fits only with
  batching (100 operations per call). With `max-age` of a few seconds + `stale-while-revalidate`
  instead, every reader gets a cached answer and one request per data centre refreshes from the DO.
- **Compared with static R2 files**: same collapsing and `stale-while-revalidate` behaviour; the Worker
  path bills every hit (≈ $21.60 per crowd day above, against no per-hit charge for static); on origin
  failure static R2 keeps serving cached copies and, without `s-maxage`, `stale-if-error`; a DO or
  container that restarts loses in-memory data, and a Worker deploy empties Workers Caching by default.

## 6. Latency figures and browser techniques

| Figure | Value | Source |
|---|---|---|
| Cloudflare connection time (TCP handshake), trimean, Challenge Pages data | **50 ms** (Fastly 51 ms) | https://blog.cloudflare.com/network-performance-birthday-week-2026/ (Oct 2, 2026) |
| RTT examples after tuning | Wroclaw 19 → 12 ms; Malang 39 → 37 ms | https://blog.cloudflare.com/network-performance-agents-week (Apr 17, 2026) |
| Cached static TTFB on Cloudflare | **No 2025-2026 published figure found** | — |
| R2 uncached, 1 MB file, full response p95 | NA 1,262 ms; EMEA 1,303 ms; Tokyo 4,057 ms (connect p95 32 ms) | https://blog.cloudflare.com/r2-is-faster-than-s3 (May 19, 2023) |
| R2 GET p99 (competitor's test) | 263.3 ms | https://filebase.com/cloudflare-r2-alternative (vendor claim) |
| Durable Object request | No Cloudflare figure; Queues median ~200 → ~60 ms after moving to DOs; third party ~56 ms warm WebSocket round trip | https://blog.cloudflare.com/how-we-built-cloudflare-queues ; https://lumenize.com/blog/what-i-got-wrong-about-do-throughput |
| CDN-cached live scores (Fastly, Sofascore) | 20 ms Brazil, 80 ms Australia average | https://fastly.com/customers/sofascore |

Browser side:
- **Speculation rules** (https://developer.chrome.com/docs/web-platform/prerender-pages, updated
  Nov 13, 2026): `conservative` on pointer/touch down; `moderate` on desktop after 200 ms hover, on
  mobile 500 ms after scrolling stops near the last tap (Aug 2025); `eager` on mobile 50 ms after a link
  enters the viewport (Jan 2026). Mobile limits: 6 prefetches / 2 prerenders FIFO. Blocked under
  Save-Data, low battery saver, low memory, background tabs, or extensions. Support: Chrome/Edge 121;
  Firefox Technology Preview; the table lists Safari 27.3 (not confirmed elsewhere). They act on
  navigations; a data fetch on `touchstart` is the page's own code.
- **`fetch` priority** `high`/`low`/`auto` (https://developer.mozilla.org/en-US/docs/Web/API/RequestInit,
  Jun 26, 2026); browser support: not shown, not confirmed.
- **Browser `stale-while-revalidate`**: Chrome 75, Firefox 68 (https://web.dev/articles/stale-while-revalidate,
  2019); Safari: not confirmed. A page-held copy (memory or IndexedDB) drawn first, then refreshed,
  works in every browser but is the page's code, no platform figure.

## 7. Published examples

| Site | Pattern | Source |
|---|---|---|
| Sofascore (Fastly) | Dynamic JSON cached at the edge, purged by URL on change: "hundreds of thousands of URLs every minute"; earlier CDN forced a 3 s TTL; hit rate 97%, 99% at peaks; 20× spikes when a goal push notification lands | https://fastly.com/customers/sofascore |
| Washington Post, 2020 election | Pusher WebSockets carrying the data; > 1 M messages/s peak, 37 M connections over six days | https://pusher.com/blog/realtime-results-election-washington-post/ (Jan 19, 2021) |
| NPR, 2020 election | Small JSON files built from AP data, "aggressively caching and lazy-loading"; 2018 version on S3 | https://blog.apps.npr.org/2020/12/30/elections-platform-rewrite.html |
| Smaller results sites (third party) | Short CDN TTLs: 15 s (Israel), 55 s (NZ, Netlify), 60 s edge / 30 s browser | https://github.com/EladHeller/israel-elections/pull/442 ; https://github.com/jwood74/nz-election-results ; https://openamerica.io/elections/api/ |

NYT, BBC, Guardian, ESPN: no current engineering write-up found (the VG Live and BBC Medium posts
returned 403).

## What these facts rule out and what they leave open

Ruled out:
- Uncached R2 reads for the click-to-redraw path: the only Cloudflare R2 figures are seconds at p95
  (1 MB), and no current small-object figure exists.
- JSON caching without a Cache Rule: it is not cached by default.
- An Edge Cache TTL override under 2 hours on Free; any short edge lifetime must come from the origin's
  `max-age` (or a key change), which then also applies to browsers.
- Combining `s-maxage` with `stale-while-revalidate` or `stale-if-error`.
- Cache Reserve for minute-scale files (≥10 h TTL; purges force misses).
- Tag or prefix purge (including `ctx.cache.purge()`) once per update unbatched: 10/min against 5/min.
- A Worker or Workers Caching on every poll at crowd scale within tens of dollars a month: ≈ $21.60 for
  one 20,000-page day polling every 10 s.
- Bot Fight Mode on a data hostname read by `fetch`: it may challenge and cannot be skipped; a
  challenge breaks `fetch`.
- Pub/Sub and Realtime as the push channel: not GA / not for browser broadcast.

Left open:
- Whether a Free zone honours a seconds-scale origin `max-age` on R2 JSON, and whether R2 custom
  domains return `cacheControl` metadata and 304s (both a short measurement).
- Whether 304 revalidations to R2 bill as Class B.
- How the HTTP DDoS ruleset and security level treat thousands of requests per second from one venue
  IP, and which sensitivity levels Free may select; no Cloudflare guidance for venue traffic.
- Real cache-hit TTFB from a phone on a venue's network; Cloudflare publishes connection time, not TTFB.
- Connections per hibernating DO (32,768 unconfirmed) and broadcast CPU time to 20,000 sockets.
- Purge propagation beyond the 2024 under-150 ms blog figure.
