# Edge controls for the public JSON API: identifying clients, rate limits, concurrency caps, caching, keys

Researched Wed 2026-12-16. Part of [the research behind the server-on-Cloudflare
design](README.md). Dates in brackets are page `dateModified`; "not confirmed" means no primary
source said it. Adds to [the platform facts](platform-facts.md) without repeating them. Computed
figures use 13,000 to 31,000 API requests a day = 0.39 M to 0.93 M a month (30 days). "DO" below
is a Cloudflare Durable Object in general, not the design's row store.

## 1. Identifying a client without keys

- **All plans** (https://developers.cloudflare.com/workers/runtime-apis/request/ [2026-12-15]): `asn`,
  `asOrganization`, `country` under "All plans have access to"; also `tlsClientCiphersSha1`,
  `tlsClientExtensionsSha1`, `tlsClientHelloLength` (raw TLS traits, not JA3/JA4).
- **`CF-Connecting-IP`**: no plan restriction stated; "Visitor IP headers are not authentication
  credentials". `True-Client-IP` is Enterprise only and otherwise identical. With Pseudo IPv4 the
  real IPv6 is in `CF-Connecting-IPv6`
  (https://developers.cloudflare.com/fundamentals/reference/http-headers/ [2026-12-08]).
- **`request.cf.botManagement`** (score, `verifiedBot`, `ja3Hash`, `ja4`, `detectionIds`) is "Only set
  when using Cloudflare Bot Management"; JA3/JA4 exist only inside it (request page above). Bot
  Management is "Bot Management for Enterprise", "Added to Enterprise plans by your account team"
  (https://developers.cloudflare.com/bots/plans/bm-subscription/ [2026-04-15]). So JA3/JA4 and bot
  score are unavailable on a Free zone with Workers Paid.
- **Cloudflare's recommended keys.** Rate Limiting binding page: recommended keys are API keys in
  `Authorization`, URL paths/routes, specific query parameters, user IDs, tenant IDs; IP addresses or
  locations are "not recommended" because many users share them
  (https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/ [2026-11-12]). WAF best
  practices: an `x-api-key` header, path, a session cookie, or JA3 when there is no session (JA3 needs
  Bot Management); IP is the default in most examples; ASN only as an include/exclude filter
  (https://developers.cloudflare.com/waf/rate-limiting-rules/best-practices/ [2026-10-23]).

## 2. Workers Rate Limiting binding

Source: https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/ [2026-11-12].
- **Status:** GA since Sep 19, 2025: "stable and recommended for all production workloads"
  (https://developers.cloudflare.com/changelog/2025-09-19-ratelimit-workers-ga/).
- **Configuration:** `namespace_id` (shared counters across bindings and Workers); type `simple` only;
  `limit` per period per location; `period` **10 or 60** s only; weighted `delta` (positive integer);
  failed calls do not count.
- **Counters:** **per Cloudflare location**, locally cached and updated in the background; "Rate
  limits are approximate" (a burst can exceed the limit). For a strict global limit: a Durable Object.
- **Key:** "can be any string" (IP + user agent, ASN or API key all work). **Price:** not stated here or on https://developers.cloudflare.com/workers/platform/pricing/
  [2026-12-08]: not confirmed. Computed: the client that sends bulk pages in bursts is up to 33 per 10 s, ~41 to 57 per 60 s.

## 3. WAF rate limiting rules by zone plan

Source: https://developers.cloudflare.com/waf/rate-limiting-rules/ [2026-08-25].

| | Free | Pro | Business |
|---|---|---|---|
| Rules | 1 | 2 | 5 |
| Counting characteristics | IP | IP | IP, IP with NAT support |
| Counting periods | 10 s | up to 1 min | up to 10 min |
| Mitigation timeout | 10 s | up to 1 h | up to 1 day |
| Custom counting expression (response code/headers) | No | No | Yes |
| Cache exclusion | No | No | Yes |

- Header, query, ASN, cookie, JA3/JA4 characteristics: Enterprise only (JA3/JA4 also Bot Management).
- **Actions** (https://developers.cloudflare.com/waf/rate-limiting-rules/parameters/ [2026-11-27]):
  block, JS challenge, managed challenge, interactive challenge, log. Block may carry a custom
  response: status default **429** (400 to 499), JSON/HTML/XML/text, body up to 30 KB; plan limits on
  the custom response not stated. **`Retry-After`: not mentioned** on any WAF rate-limit page read.
- **Throttling vs blocking:** non-Enterprise plans act on everything from the client for the
  mitigation timeout; throttling (only the excess) with Block is Enterprise only; lower plans can
  throttle only with challenges, which a non-browser client cannot pass.
- **Counting:** "Each data center maintains its own counters"; `cf.colo.id` is an implicit
  characteristic (https://developers.cloudflare.com/waf/rate-limiting-rules/request-rate/
  [2026-04-16]). Same-zone Worker subrequests can be counted again; exclude with
  `cf.worker.upstream_zone` (https://developers.cloudflare.com/waf/rate-limiting-rules/troubleshooting/
  [2026-05-05]).
- **Before the Worker?** `http_ratelimit` is a request phase after custom rules and before managed
  rules (https://developers.cloudflare.com/ruleset-engine/reference/phases-list/ [2026-11-12]); no page
  read places Workers in that sequence. That WAF rules run before a zone Worker, whether they cover
  `workers.dev`, and any per-request charge: **not confirmed**.

## 4. Limiting requests in flight per client

- **Practical way:** a Durable Object per client key (`idFromName(key)`) holding a counter of
  requests in flight, admitting up to N and holding the rest until one finishes. Cloudflare's guidance
  is "one Durable Object per logical unit that needs coordination" and calls a single global rate
  limiter object an anti-pattern
  (https://developers.cloudflare.com/durable-objects/best-practices/rules-of-durable-objects/
  [2026-11-28]). No Cloudflare example of a DO semaphore or request queue found: not confirmed as a
  documented pattern. Queues are not request/response ([platform facts](platform-facts.md) section 6).
- **DO behaviour:** requests interleave at each `await` on non-storage I/O; an object "runs in a single
  location", created near its first request (same page). Soft limit ~1,000 req/s per object; overload
  queues, then errors (no queue-length figure); overloaded errors "should not be retried"
  (https://developers.cloudflare.com/durable-objects/platform/limits/ [2026-11-13];
  https://developers.cloudflare.com/durable-objects/best-practices/error-handling/ [2026-11-18]).
- **Holding a request open** (https://developers.cloudflare.com/workers/platform/limits/ [2026-12-15]):
  duration "No limit" while the client stays connected (Worker and DO); on disconnect tasks "may be
  canceled"; `ctx.waitUntil()` adds up to 30 s; runtime updates give up to 20 min grace.
- **Six connections:** per invocation, "up to six connections simultaneously waiting for response
  headers" (fetch, KV, Cache, R2, Queues, TCP); a seventh waits; per invocation, not per client or
  Worker. Subrequests 10,000 per invocation on Paid; no requests-per-second cap on Paid.
- **Cost of a held request.** Workers bill CPU, not duration ([platform facts](platform-facts.md) section 6); waiting
  costs no CPU. A DO is billed wall-clock duration at 128 MB while active or idle-but-not-hibernatable;
  pending I/O keeps it in memory up to 15 min each; 400,000 GB-s/month included, then $12.50 per
  million GB-s; requests 1 M/month included, then $0.15 per million
  (https://developers.cloudflare.com/durable-objects/platform/pricing/ [2026-12-11]). An object with a
  waiting HTTP request **cannot hibernate**; hibernatable objects hibernate after 10 s idle,
  non-hibernatable ones are evicted after 70 to 140 s
  (https://developers.cloudflare.com/durable-objects/concepts/durable-object-lifecycle/ [2026-10-30]).
  So WebSocket-hibernation savings do not apply to held plain requests.
- **Computed:** one DO active all month = 0.125 GB × 2,592,000 s = 324,000 GB-s (inside 400,000); two
  = $3.10 over. Two DO calls per request at 0.93 M = 1.86 M DO requests, $0.13 over the included 1 M.
- **Pitfalls (from the docs above):** extra hop to the object's location; interleaving races; overload
  errors; disconnect cancels the holder, so release must not depend on it; evictions drop in-memory
  counters.

## 5. Caching a Worker's answers: Cache API vs Workers Caching

**Workers Caching** (https://developers.cloudflare.com/workers/cache/ [2026-11-28], blog Jul 6, 2026
https://blog.cloudflare.com/workers-cache/ "available today to every Worker on any plan"):
- Checked **before the Worker runs**; hits bill a request, no CPU. So a rate limiter or concurrency cap
  inside that Worker never sees cache hits.
- **Key** (https://developers.cloudflare.com/workers/cache/cache-keys/ [2026-11-18]): entrypoint, path
  and query string **not normalized** (`?a=1&b=2` ≠ `?b=2&a=1`), Worker version (unless
  `cross_version_cache = true`), `ctx.props`, some anti-poisoning headers; not host, not other headers
  unless `Vary`. `cf.cacheKey` replaces path+query, only on same-account `ctx.exports` calls, not
  settable by clients. GET/HEAD only; `Authorization` or `Set-Cookie` bypass.
- **TTL:** standard `Cache-Control` per RFC 9111; **stale-while-revalidate supported** (`UPDATING`,
  `STALE`, `REVALIDATED`); zone Cache Rules, Page Rules and tiered-cache topologies do not apply
  (https://developers.cloudflare.com/workers/cache/limitations/ [2026-12-15]).
- **Tiered:** lower tier in each data center, smaller upper tier consulted on misses; misses fill both;
  not configurable.
- **Purge** (https://developers.cloudflare.com/workers/cache/purge/ [2026-12-15]): `ctx.cache.purge()`
  by tags (`Cache-Tag`, ≤1,000 tags per response, ≤1,024 chars), path prefixes, or everything, scoped to
  the calling entrypoint; `invalidate()` marks stale and revalidates via conditional request (304).
  Propagation: Instant Purge, no figure on the page; the 2024 blog claims under 150 ms
  (https://blog.cloudflare.com/instant-purge/). Purge rate limit: zone purge system **always at Free
  tier limits**. Zone-level purges do not touch Workers Caching entries.
- **Gateway pattern** (https://developers.cloudflare.com/workers/cache/examples/ [2026-12-01]): an
  uncached outer entrypoint authenticates, then calls `ctx.exports.CachedAPI.fetch()`; purges run in
  the cached entrypoint. With caching on, `ctx.exports` calls bill as requests: two per client request
  (0.93 M → 1.86 M/month, inside the 10 M included). No example adds rate limiting.

**Cache API** (https://developers.cloudflare.com/workers/runtime-apis/cache/ [2026-12-04]): contents
"do not replicate outside of the originating data center"; `cache.put` "is not compatible with tiered
caching"; key is the Request/URL passed (strip query or headers yourself; no `ignoreSearch`);
stale-while-revalidate **not supported**; `cache.delete` is local only; `Cache-Tag` enables zone purge by
tag. Custom-key Cache API entries cannot be purged by URL, only by tag, host, prefix or everything
(https://developers.cloudflare.com/cache/how-to/purge-cache/purge-cache-key/ [2026-04-16]). Functional
on custom domains; on `workers.dev`: not confirmed.

**Zone purge** (https://developers.cloudflare.com/cache/how-to/purge-cache/ [2026-09-29]): URL, hostname,
tag, prefix, everything on **all plans** (since Apr 2025). Tag/prefix/host/everything limits per
account: Free 5/min (bucket 25), Pro 5/s (25), Business 10/s (50), Enterprise 50/s (500); 100 operations
per request. A 200 means received, not done. One purge per 5-minute publish fits Free; a purge per
match score must average under one per 12 s.

**Tiered Cache / Cache Reserve:** Smart Tiered Cache is on Free, no price listed
(https://developers.cloudflare.com/cache/how-to/tiered-cache/ [2026-11-03]); zone topologies do not
apply to Workers Caching. Cache Reserve: paid, $0.015/GB-month, $4.50/M writes, $0.36/M reads, ≥10 h TTL
(https://developers.cloudflare.com/cache/advanced-configuration/cache-reserve/ [2026-09-29]); with
Workers: not stated.

**Version in the key.** Documented: Worker version in the key by default, `cf.cacheKey`, tagging by
version and purging the tag (cache-keys page). A data publish number in the key as a documented
pattern, or a Cloudflare cost/reliability comparison with purging: **not confirmed**. Bearing on it:
purges are rate-limited and report `success` per call; a versioned key needs the current publish
number on every request and leaves old entries to expire.

## 6. KV or a Durable Object as a global response cache

- **KV:** central stores, cached where read; changes visible elsewhere in "up to 60 seconds or more",
  negative lookups too; `cacheTtl` default 60 s, minimum 30 s; value 25 MiB; 1 write/s per key
  (https://developers.cloudflare.com/kv/concepts/how-kv-works/ [2026-04-21];
  https://developers.cloudflare.com/kv/platform/limits/ [2026-10-30]). Latency: p90 under 12 ms, hottest
  keys under 1 ms (https://blog.cloudflare.com/faster-workers-kv, Sep 2024); p99 ~350 → ~250 ms in
  EMEA/Asia (https://developers.cloudflare.com/changelog/post/2025-08-22-kv-performance-improvements/).
  Computed writes: 8,640 publishes/month (every 5 min) × 100 keys = 0.86 M, inside the 1 M included;
  × 1,000 keys = 8.64 M, $38.20 over at $5/M.
- **KV Instant** (private beta, Oct 1, 2026, https://blog.cloudflare.com/workers-kv-instant/): p99 reads
  under 2 ms, but a namespace holds at most 1 MB and 10,000 keys.
- **Durable Object:** one location per object (section 4); read-latency figures not confirmed.

## 7. API keys without building a system

- **API Shield:** Enterprise add-on "unless a feature page states otherwise"; Free: 100 saved
  endpoints, 5 schemas, Block only; **no key issuance or per-key limits**
  (https://developers.cloudflare.com/api-shield/plans/ [2026-11-11]).
- **Access service tokens:** ID + secret headers, Service Auth policy, no rate limits
  (https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/ [2026-12-15]); **50 per
  account** (https://developers.cloudflare.com/cloudflare-one/account-limits/ [2026-12-09]); pricing
  not confirmed.
- **WAF per-key counting** (header characteristic) is Enterprise only (section 3).
- A Cloudflare-documented KV/D1 key-hash table: not found (the binding recommends API keys as limit
  keys); third party: Unkey (https://www.unkey.com/docs/cookbook/cloudflare-workers).

## 8. What a Worker on every request costs and adds

- Computed: 0.39 M to 0.93 M requests/month stays inside the 10 M included; 30 M included CPU-ms allow
  ~32 ms average CPU per request at 0.93 M. Pricing example: 15 M requests at 7 ms = $8.00 total.
- Typical CPU of a limit-check, cache-look, proxy Worker: no Cloudflare figure (not confirmed); waiting
  on I/O costs no CPU.
- Latency a Worker adds before an origin: **no published figure found**. Smart Placement: "single-digit
  millisecond latency" to back ends, example "20 to 30 ms per query to 1 to 3 ms"; needs
  multi-location traffic, up to 15 min analysis; Placement Hints for one known back end
  (https://developers.cloudflare.com/workers/configuration/placement/ [2026-12-14]).

## What these facts rule out and what they leave open

Ruled out:
- JA3/JA4 fingerprints and bot score as client keys: Enterprise Bot Management only.
- WAF rate limiting keyed on anything but IP, or throttling with Block (excess only), on Free, Pro or
  Business; on Free one rule, 10 s period, 10 s timeout, blocking everything from the IP meanwhile.
- A global exact limit from the Rate Limiting binding or WAF rules: both count per location and the
  binding is approximate; periods are only 10 s or 60 s.
- WebSocket-hibernation savings for a DO that holds plain HTTP requests.
- Stale-while-revalidate, tiered fill, or cross-location sharing with the Cache API.
- A Worker-side limiter seeing Workers Caching hits, unless a separate uncached gateway entrypoint
  runs first (two billed requests each).
- Access service tokens as a public key system: 50 per account, no per-token limits.
- KV Instant as a response cache: 1 MB per namespace.

Left open:
- Whether WAF rate limiting rules run before a zone Worker and whether they cover `workers.dev`.
- Price of the Rate Limiting binding; Access pricing for service tokens.
- Purge propagation time as currently documented (only the 2024 blog's under 150 ms).
- Whether a publish number in the cache key is a documented pattern, and its cost against purging.
- A documented DO semaphore or queue pattern and its failure modes; DO read latency figures.
- Typical CPU ms and added latency of a thin Worker in front of an origin.
