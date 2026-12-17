# Platform facts for moving the public API and the pipeline to Cloudflare

Researched Wed 2026-12-16. Part of [the research behind the server-on-Cloudflare
design](README.md). Dates in brackets are page `dateModified` unless a changelog date is
given. "Not confirmed" means no primary source was found.

## 1. Cloudflare Containers

**Status.** GA since **Apr 13, 2026**
(https://developers.cloudflare.com/changelog/post/2026-04-13-containers-sandbox-ga/); filesystem
snapshots and the `durable_object` policy in beta since Sep 30, 2026
(https://developers.cloudflare.com/changelog/product/containers/).

**Instance types** (https://developers.cloudflare.com/containers/pricing/, page date 2026-12-07;
same table at https://developers.cloudflare.com/containers/platform-details/limits/, 2026-12-03).
Custom instance types are allowed, up to 4 vCPU, 12 GiB and 20 GB disk per instance.

| Type | vCPU | Memory | Disk |
|---|---|---|---|
| lite | 1/16 | 256 MiB | 2 GB |
| basic | 1/4 | 1 GiB | 4 GB |
| standard-1 | 1/2 | 4 GiB | 8 GB |
| standard-2 | 1 | 6 GiB | 12 GB |
| standard-3 | 2 | 8 GiB | 16 GB |
| standard-4 | 4 | 12 GiB | 20 GB |

**Pricing** (https://developers.cloudflare.com/containers/pricing/, 2026-12-07). Requires Workers
Paid ($5/month). Memory and disk are billed on the **provisioned** size while the instance runs;
CPU is billed on **active use only**.

| Resource | Included per month | Overage |
|---|---|---|
| Memory | 25 GiB-hours | $0.0000025 per GiB-second |
| CPU | 375 vCPU-minutes | $0.000020 per vCPU-second |
| Disk | 200 GB-hours | $0.00000007 per GB-second |
| Egress, North America and Europe | 1 TB | $0.025/GB |
| Egress, Oceania, Korea, Taiwan | 500 GB | $0.05/GB |
| Egress, elsewhere | 500 GB | $0.04/GB |

Egress from a container to R2 is billed at these egress rates (same page). Snapshots are free
during their beta.

**Account limits** (limits page): 15,000 concurrent vCPU, 60 TiB memory, image up to the
instance disk, 50 GB image storage. Issue #265 (Oct 21, 2026): first image layer over ~504 MiB
fails to unpack (https://github.com/cloudflare/containers/issues).

**Max instances.** `max_instances` defaults to 20 per application
(https://developers.cloudflare.com/containers/platform-details/rollouts/, 2026-12-03). No
built-in autoscaling: "Not today, though Cloudflare plans to add built-in autoscaling"; stateless
routing picks an instance name at random from a fixed pool
(https://developers.cloudflare.com/containers/faq/, 2026-12-03; `getRandom(binding, n)` helper,
https://github.com/cloudflare/containers).

**Cold start.** "can often be in the 1-3 second range", depending on image size and entrypoint
work (https://developers.cloudflare.com/containers/platform-details/architecture/, 2026-12-16).
No independent measurements found; the time to load a dataset after start is on top of this.

**Sleep and always-on.**
- `sleepAfter` in the `@cloudflare/containers` class defaults to `"10m"`; each request or WebSocket
  message renews it; `renewActivityTimeout()` extends it manually (https://github.com/cloudflare/containers).
- The lower-level `setInactivityTimeout()` is capped at **6 hours** (21,600,000 ms) and is unset
  again after a restart such as a deploy (https://developers.cloudflare.com/containers/container-class/, 2026-12-08).
- "Cloudflare does not guarantee that any container instance will run for a set period"; host
  restarts stop containers and the next start may be on another server (FAQ, 2026-12-03). There
  is no documented always-on setting; staying up depends on renewing activity (requests, alarms).
- Open issues show the opposite failure: containers that never sleep and bill indefinitely after
  client-aborted requests (#241, #242, Aug 2026; #264, Oct 2026).

**Always-on monthly cost**, computed from the prices above for a 730-hour month (2,628,000 s),
after the included amounts, excluding the $5 base. CPU is shown at 0% and at 100% busy.

| Type | Memory | Disk | CPU idle | CPU 100% busy | Total range |
|---|---|---|---|---|---|
| lite | $1.42 | $0.32 | $0 | $2.84 | $1.74 to $4.58 |
| basic | $6.35 | $0.69 | $0 | $12.69 | $7.04 to $19.73 |
| standard-1 | $26.06 | $1.42 | $0 | $25.83 | $27.48 to $53.31 |
| standard-2 | $39.20 | $2.16 | $0 | $52.11 | $41.36 to $93.47 |
| standard-3 | $52.34 | $2.89 | $0 | $104.67 | $55.23 to $159.90 |
| standard-4 | $78.62 | $3.63 | $0 | $209.79 | $82.25 to $292.04 |

**Deploys.** Gradual: default steps `[10, 100]` percent when `max_instances` ≥ 2, one 100% step
otherwise. Each instance gets `SIGTERM` "to stop accepting new work and finish in-flight work", up
to **15 minutes** before `SIGKILL`, then a new instance starts on the new image. Requests to a
starting instance "may wait or fail" if the caller's timeout is shorter than startup (rollouts page,
2026-12-03). No ready-before-drain hand-off is documented; with one instance a replacement implies
a gap of at least the cold start. Issue #233 (Jul 2026): a single-instance app kept the old image
after a "completed" rollout.

**Disk.** Ephemeral; after sleep the next start has a fresh disk from the image (architecture
page, FAQ). Filesystem snapshots exist only for the `durable_object` policy (beta).

**Reading R2.** Three routes: (a) S3 API with R2 access keys from inside the container; (b) a FUSE
mount with `tigrisfs`, using S3 keys, with the warning that FUSE gives neither "local-disk
performance" nor full POSIX semantics
(https://developers.cloudflare.com/containers/examples/r2-fuse-mount/, 2026-12-03); (c) outbound
HTTP intercepted to a Worker that holds an R2 binding (`interceptOutboundHttp()` /
`setOutboundByHost()`), which the FUSE page recommends for read-only HTTP access.

**Placement.** Regional constraints `ENAM, WNAM, EEUR, WEUR` and jurisdictions `eu`, `fedramp`
(changelog Apr 5, 2026). A container may start in a different location from its Durable Object;
while running, all requests go to its location (architecture page).

**Request duration.** No fixed maximum instance runtime (FAQ); per-request limit not confirmed.

**Starting a job from cron, Queues or Workflows.** The documented pattern: a Worker `scheduled`
handler calls a Durable Object that starts the container and waits for exit; overlapping runs are
not queued and execution is not exactly-once; the task "must finish within the Cron Trigger
execution limits" (https://developers.cloudflare.com/containers/examples/cron/, 2026-12-03). Cron
handler wall-clock limit is 15 min (section 6). Durable Object alarms can also start it. A
Workflows-starts-container example: not confirmed.

**Logs.** Per-container setting, 7-day retention, Logpush export, Observability pricing from
Dec 1, 2026 (FAQ).

**Reliability complaints.** Incident Nov 3, 2026, containers failing to start, ~1h10m
(https://isdown.app/status/cloudflare/incidents/680423-cloudflare-container-issues). Open issues
(https://github.com/cloudflare/containers/issues): growing instance-acquisition delay (#257), alive
container reported crashed in slow startup (#232), starts failing after rollback (#263), orphan
instance after `destroy()` (#277), image preparation failing at ~1.23 GiB (#272).

## 2. Python Workers

- **Status:** GA Sep 21, 2026 (https://blog.cloudflare.com/python-workers-ga/); Pyodide; Python
  3.12–3.14 by compatibility flag (https://infoq.com/news/2026/09/cloudflare-python-workers-ga).
- **Packages:** pure-Python packages and PyEmscripten (WebAssembly) wheels or packages bundled in
  Pyodide (https://developers.cloudflare.com/workers/languages/python/packages/, 2026-09-18).
  FastAPI (via `workers.asgi`), Pydantic, Django, Flask named as supported (GA blog). The Pyodide
  package list (version 314.0.8) includes numpy 2.4.6, scipy 1.18.0, pandas 3.0.2, pyarrow 22.0.0,
  duckdb 1.5.1, pydantic 2.12.5, fastapi 0.136.1
  (https://pyodide.org/en/stable/usage/packages-in-pyodide.html). That these run inside a Worker
  within its 128 MB memory: **not confirmed**; Cloudflare pages do not name numpy, pyarrow or duckdb.
- **CPU:** Free 10 ms per request; Paid default 30 s, configurable to 5 min
  (https://developers.cloudflare.com/workers/platform/limits/, 2026-12-15).
- **Memory:** 128 MB per isolate, Free and Paid (same page). A Python-specific overhead figure:
  not confirmed (an InfoQ commenter guessed "tens of megabytes").
- **Snapshots:** imports run at deploy time; each new isolate restores the Wasm memory snapshot
  (https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/, 2026-07-09).
- **Cold start:** mean **1,027 ms** with snapshot vs ~10 s without, for httpx+FastAPI+Pydantic
  (changelog Dec 8, 2025,
  https://developers.cloudflare.com/changelog/post/2025-12-08-python-cold-start-improvements/).
  A third party measured ~900 ms for a minimal app in 2026 (InfoQ). No newer Cloudflare figure.

## 3. DuckDB inside a Worker or Durable Object

- Official DuckDB-Wasm instantiation docs cover browsers and bundlers only, not Workers
  (https://duckdb.org/docs/current/clients/wasm/instantiation.html).
- **Ducklings** (`@ducklings/workers`, DuckDB 2.0.0 build): runs in Workers, single-threaded,
  Asyncify so httpfs uses `fetch()`; includes parquet and httpfs; reads `r2://` with an R2 secret;
  in-memory only, no extension loading, no JSON extension; gzipped Wasm ~12.3 MiB
  (https://raw.githubusercontent.com/tobilg/ducklings/main/README.md). It fits the 64 MiB
  uncompressed script limit (section 6).
- `@dotdo/duckdb` claims a Durable Object mode, 128 MB limit, ~100 ms cold start, ~44 MB of Wasm
  (https://www.pkgstats.com/pkg:@dotdo/duckdb): self-reported, not confirmed.
- MotherDuck's Workers guide states Workers "do not support native DuckDB bindings" and uses the
  Postgres endpoint (https://motherduck.com/blog/motherduck-on-cloudflare-workers/).
- **Conclusion from evidence:** DuckDB-in-Wasm does run in workerd in 2026 (Ducklings), so the old
  blockers (no Web Worker, script size) are worked around. The firm limit is **128 MB memory per
  isolate**, including the Wasm module itself: a dataset of hundreds of MB to a few GB cannot be held
  in memory; only range reads of remote parquet per request are possible, with each request paying
  R2 round trips. No published latency figures for that pattern were found.

## 4. Other Cloudflare-native query options

| Option | Size and throughput limits | Price (Workers Paid) | Interactive p99 < 200 ms over millions of rows |
|---|---|---|---|
| D1 | 10 GB per database (fixed), single-threaded per database, 30 s query max, 100 bound params | 25 bn rows read/month incl., then $0.001/M; 50 M written incl., then $1/M; 5 GB incl., then $0.75/GB-mo | Possible with indexes; latency figures not confirmed |
| Durable Object SQLite | 10 GB per object, ~1,000 req/s soft per object, 100 columns per table, 128 MB memory | 1 M req incl., $0.15/M; rows as D1; storage $0.20/GB-mo | Same SQLite engine, colocated with code; latency figures not confirmed |
| Basin SQL (formerly R2 SQL) | Parquet/Iceberg, read-only, expensive queries rejected | $2.50/TB scanned, 10 GB/mo incl., 10 MB minimum per query | No: TPC-DS times in seconds |
| Workers KV | 25 MiB value, 1 write/s per key, min `cacheTtl` 30 s | 10 M reads incl., $0.50/M; 1 M writes incl., $5/M | Yes for precomputed responses, not for ad-hoc filters |
| Hyperdrive | Pools/caches connections to external Postgres or MySQL only | Included; unlimited queries on Paid | Only with an external database |
| Analytics Engine | 20 blobs + 20 doubles per point, 250 points per invocation, 3-month retention | Not confirmed | No: for writing event metrics, not serving tables |

Sources: https://developers.cloudflare.com/d1/platform/limits/ (2026-11-30);
https://developers.cloudflare.com/d1/platform/pricing/ (2026-10-30); D1 read replication, a replica
in each of ENAM, WNAM, WEUR, EEUR, APAC, OC via the Sessions API, no extra charge, no latency
figures: https://developers.cloudflare.com/d1/best-practices/read-replication/ (2026-12-08);
https://developers.cloudflare.com/durable-objects/platform/limits/ (2026-11-13);
https://developers.cloudflare.com/durable-objects/platform/pricing/ (2026-12-11; duration 400,000
GB-s incl., then $12.50/M GB-s); Basin GA and rename Oct 1, JOINs May 15, OFFSET Oct 21, p95 down
"up to 65%" Dec 7, TPC-DS 1 TB query Q86 53.92 s to 4.68 s with statistics Dec 15, billing since
Aug 3, 2026: https://developers.cloudflare.com/changelog/product/basin/ and
https://developers.cloudflare.com/basin-sql/reference/limitations-best-practices/ (2026-12-15);
https://developers.cloudflare.com/kv/platform/pricing/ (2026-11-24),
https://developers.cloudflare.com/kv/platform/limits/ (2026-10-30; propagation delay not stated);
https://developers.cloudflare.com/hyperdrive/platform/pricing/ (2026-06-18);
https://developers.cloudflare.com/analytics/analytics-engine/limits/.

## 5. MotherDuck

**Plans** (https://motherduck.com/product/pricing/, no page date):

| Plan | Price | Limits |
|---|---|---|
| Lite | $0 | 10 GB storage, 10 compute hours/month of Pulse, Pulse only, 3 users, 2 service accounts |
| Business | $250/org/month + usage | 5 instance types, read-scaling replicas, 99.9% SLA |
| Enterprise | custom | |

Compute: Pulse $0.60 per CU-hour, metered per query, minimum 1 CU-second; Standard $2.40/h;
Jumbo $4.80/h; Mega $12/h; Giga $24/h (Standard and above on Business). Storage $0.04/GB-month.

**Cold start and cooldown** (https://motherduck.com/docs/about-motherduck/billing/duckling-sizes/):
Pulse cold start ~100 ms, 1 s cooldown, not configurable; Standard and Jumbo ~100 ms, 1-minute
default and minimum cooldown, billed wall-clock with a 1-minute minimum; Mega/Giga "a few seconds".
Cooldown configurable 1 min to 24 h, "best effort".

**Querying from a Worker:** Postgres wire endpoint `pg.<region>-aws.motherduck.com:5432`, user
`postgres`, token as password, DuckDB SQL dialect; no `statement_timeout`, no temp tables, no
extension loading; `sslmode=require` with the Workers `pg` client; Hyperdrive listed as a pooler
(https://motherduck.com/docs/sql-reference/postgres-endpoint/, no date). The Workers guide is marked
preview (search result for https://motherduck.com/docs/integrations/serverless-compute/cloudflare-workers/).
The MotherDuck Wasm client is a browser library using SharedArrayBuffer
(https://motherduck.com/docs/sql-reference/wasm-client/); working in workerd: not confirmed.

**Latency from a Worker:** no figures published: not confirmed. Each query crosses from the Worker's
location to the one AWS/Azure region of the organisation.

**Regions:** AWS us-east-1, us-west-2, eu-central-1, eu-west-1, ap-northeast-1, ap-southeast-2;
Azure eastus, uksouth; one region per organisation (pricing page).

**R2:** R2 credentials stored as a MotherDuck secret (`TYPE R2`); queries against R2 run on
MotherDuck's servers (https://motherduck.com/docs/integrations/cloud-storage/cloudflare-r2).
`read_parquet('r2://…')` is documented for DuckDB
(https://duckdb.org/docs/current/core_extensions/httpfs/s3api); an `r2://` example on MotherDuck's
own page: not confirmed.

## 6. Workers platform basics

- **Workers Paid:** $5/month minimum; 10 M requests incl., then $0.30/M; 30 M CPU-ms incl., then
  $0.02/M CPU-ms; no duration charge (https://developers.cloudflare.com/workers/platform/pricing/,
  2026-12-08). Free: 100,000 requests/day, 10 ms CPU.
- **Limits** (https://developers.cloudflare.com/workers/platform/limits/, 2026-12-15): CPU per HTTP
  request 30 s default, 5 min max (Paid); memory 128 MB; script 64 MiB uncompressed; startup 1 s;
  subrequests 10,000; Cron Triggers 1,000 per account (Paid); cron CPU 30 s default, 5 min max for
  intervals under 1 h, 15 min for hourly or longer; cron wall clock 15 min.
- **Cron Triggers:** finest `* * * * *` (1 min), UTC
  (https://developers.cloudflare.com/workers/configuration/cron-triggers/, 2026-11-18).
- **Queues:** 1 M operations/month incl., then $0.40/M (per 64 KB); 128 KB messages; 5,000 msg/s per
  queue; batches up to 100; consumer 15 min wall, CPU up to 5 min; delay up to 24 h
  (pricing page above; https://developers.cloudflare.com/queues/platform/limits/, 2026-10-30).
- **Workflows:** 500,000 steps/month incl., then $0.80 per 100,000; storage 1 GB-mo incl., then
  $0.20/GB-mo (step and storage billing not yet started); CPU per step 30 s default, 5 min max;
  50,000 concurrent instances; `schedules` (Paid) get up to 1 h CPU per firing, 100 schedules per
  account (https://developers.cloudflare.com/workflows/reference/limits/, 2026-12-15).
- **DO alarms:** one per object, at-least-once, 6 retries from 2 s backoff
  (https://developers.cloudflare.com/durable-objects/api/alarms/).
- **R2 Standard:** $0.015/GB-month (rising to $0.0185 for new subscriptions Jan 1, 2027 and existing
  ones Mar 15, 2027); Class A $4.50/M; Class B $0.36/M; free 10 GB-month, 1 M Class A, 10 M Class B;
  egress free (https://developers.cloudflare.com/r2/pricing/, 2026-12-15).
- **R2 event notifications:** object-create and object-delete events to a Queue; 100 rules per
  bucket; delivery latency not stated: not confirmed
  (https://developers.cloudflare.com/r2/buckets/event-notifications/, 2026-12-08).
- **Workers Caching** (launched Jul 6, 2026, https://blog.cloudflare.com/workers-cache/): checks a
  tiered cache before running the Worker; honours `Cache-Control`; stale-while-revalidate supported;
  purge by tag or path prefix via `ctx.cache.purge()`; hits bill a request but no CPU; the Worker
  version is part of the cache key by default, so a deploy starts empty unless `cross_version_cache`
  (https://developers.cloudflare.com/workers/cache/limitations/, 2026-12-15). The older Cache API is
  per data centre and does not replicate (https://developers.cloudflare.com/workers/runtime-apis/cache/,
  2026-12-04).
- **Smart Placement:** beta; moves a fetch handler nearer its back end; region or host hints
  (https://developers.cloudflare.com/workers/configuration/placement/, 2026-12-14).
- **Logs:** Observability pricing from Dec 1, 2026: 50 GB ingestion incl., $0.25/GB (search summary
  of https://developers.cloudflare.com/observability/pricing/; not confirmed on the page).

## 7. Cost comparison (computed; 730-hour month)

Cloud Run instance-based billing (CPU always allocated), default prices: $0.000018/vCPU-s,
$0.000002/GiB-s; free tier 240,000 vCPU-s and 450,000 GiB-s per month
(https://cloud.google.com/run/pricing, no page date; region tier not labelled on the page).
Request-based billing with a min instance charges idle time at $0.0000025/vCPU-s and
$0.0000025/GiB-s.

| Setup | Monthly |
|---|---|
| Cloud Run 1 vCPU / 2 GiB, min 1, CPU always allocated | $57.82 gross, $52.60 after free tier |
| Cloud Run 1 vCPU / 4 GiB, same | $68.33 gross, $63.11 after free tier |
| Cloud Run 1 vCPU / 2 GiB, min 1, request-based, idle portion only | $19.71 plus active time |
| CF standard-1 (1/2 vCPU, 4 GiB) always on | $27.48 + CPU used (≤ $25.83) + $5 base |
| CF standard-2 (1 vCPU, 6 GiB) always on | $41.36 + CPU used (≤ $52.11) + $5 base |
| CF standard-1 running 1 h/day (30 h/month), sleeping otherwise | ≈ $0.87 + CPU + $5 base |

Sleeping pays a 1–3 s cold start plus data load per wake; custom types can match 1 vCPU / 4 GiB.

## 8. Language for thin handlers

- **TypeScript Worker:** no Cloudflare cold-start figure in ms; cold starts fell to 0.01% of
  enterprise requests through sharding (Sep 26, 2025,
  https://blog.cloudflare.com/eliminating-cold-starts-2-shard-and-conquer/).
- **Rust (`workers-rs`, 0.8.6, https://docs.rs/crate/worker/0.8.6):** compiled to Wasm with a JS
  shim; Durable Object bindings supported; SQL storage support not stated on the Rust page
  (https://developers.cloudflare.com/workers/languages/rust/, 2026-11-27). Comparative cold start or
  CPU figures vs TypeScript: not confirmed.
- **Python in a container:** 1–3 s cold start (section 1) plus data load; billed by provisioned
  memory while running. Python Worker cold start ~1 s (section 2).
- **Embedded engines usable from TS/Rust Workers:** Durable Object SQLite (section 4); DuckDB Wasm via
  Ducklings (section 3, 128 MB memory bound); hyparquet, a dependency-free JS parquet reader using
  HTTP range reads with `columns`, `rowStart`, `rowEnd`, Snappy by default, other codecs via
  `hyparquet-compressors`, "works in browsers and node.js"; Workers not named; no filter or order-by
  in the README (https://github.com/hyparam/hyparquet; https://unpkg.com/hyparquet@1.33.0/README.md).

## 9. The Blue Alliance

thebluealliance.com refused automated fetches (HTTP 403); figures come from the docs' source
templates in the TBA repository and the TBA blog.

- **Webhooks:** exist. Registered on the TBA account page with a URL and secret; a `verification`
  message must be confirmed before delivery; `match_score` is "sent whenever a live event's match
  score is updated"; also `upcoming_match`, `match_video`, `starting_comp_level`,
  `alliance_selection`, `awards_posted`, `schedule_updated`, `ping`; each POST carries `X-TBA-HMAC`
  (HMAC-SHA256 of the payload with the secret); 10-second timeout; webhooks failing pings may be
  pruned; a "Firehose" subscribes to every event of one season
  (https://raw.githubusercontent.com/the-blue-alliance/the-blue-alliance/main/src/backend/web/templates/apidocs_webhooks.html).
  Whether `match_score` is currently in `ENABLED_NOTIFICATIONS`, retries on failure, and delivery
  delay: not confirmed. A Firebase push feed: not found in current docs.
- **Caching:** every response has an `ETag`; send `If-None-Match` to get `304 Not Modified` with an
  empty body; `Cache-Control: max-age` gives the seconds a response stays valid; auth by
  `X-TBA-Auth-Key` header
  (https://raw.githubusercontent.com/the-blue-alliance/the-blue-alliance/main/src/backend/web/templates/apidocs_overview.html).
  A 2017 example showed `max-age=61`; the 2017 post also advised `If-Modified-Since`
  (https://blog.thebluealliance.com/2017/11/10/tech-talk-efficiently-querying-the-tba-api/).
- **Rate limits:** "There is no current rate limit on the TBA API" (2017 post); current docs state
  none: a current figure is not confirmed.

## What these facts rule out and what they leave open

Ruled out:
- Holding the full dataset (hundreds of MB to a few GB) in memory in any Worker, Python Worker or
  Durable Object: the isolate limit is 128 MB.
- The pipeline as a Worker or Python Worker: numpy/scipy/pyarrow/duckdb in 128 MB is not
  confirmed, and the work needs a few GB.
- Basin SQL (R2 SQL) for interactive API queries: query times are reported in seconds, with a 10 MB
  minimum billed per query.
- Workers Analytics Engine as a table store for the API.
- Hyperdrive, unless an external Postgres or MySQL database is kept.
- A Cloudflare Container that sleeps when idle while also meeting "no multi-second cold stalls":
  cold start alone is 1–3 s before any data load.
- An always-on guarantee for a container: the FAQ says no instance is guaranteed to run for a set
  period; host restarts happen.

Left open:
- Whether one container instance can be replaced on deploy without a gap: rollouts send SIGTERM with
  up to 15 min to drain, but no ready-before-drain hand-off is documented; two or more instances
  behind `getRandom` would mask a single replacement, at twice the memory cost.
- D1 or Durable Object SQLite query latency for filtered, sorted, paginated reads over a few million
  rows: no published figures; needs measurement. Both fit the 10 GB limit.
- MotherDuck latency from a Worker over the Postgres endpoint, and whether Lite's 10 Pulse hours
  cover the traffic.
- Workers Caching with stale-while-revalidate in front of whichever back end, and how it interacts
  with purges after each rebuild (purge speed not stated).
- Container-to-R2 read speed for the startup data load (S3 API, FUSE or a binding proxy) and R2
  event-notification delivery delay.
- Whether TBA `match_score` webhooks are enabled and how quickly they arrive.
