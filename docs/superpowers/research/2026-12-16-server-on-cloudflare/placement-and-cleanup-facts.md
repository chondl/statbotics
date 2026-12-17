# Placement of the row store and removal of superseded files: facts

Researched Wed 2026-12-16, late evening (Pacific), from primary Cloudflare pages; dates are
each page's `dateModified` unless marked otherwise. Part of
[the research behind the server-on-Cloudflare design](README.md). Facts already in
[the platform facts](platform-facts.md), [the edge controls facts](edge-controls-facts.md)
and [the live page delivery options](live-page-delivery-options.md) are not repeated.
"Not confirmed" means no primary page states it. "DO" below is a Cloudflare Durable Object in
general; the design's row store is one.

## 1. Where a Durable Object runs

Source unless noted: https://developers.cloudflare.com/durable-objects/reference/data-location/ (2026-06-26).

- **At creation:** the object is created "in a data center close to where the initial `get()`
  request is made" (not necessarily the same data centre). A `locationHint` on the first `get()`
  overrides this; only the first `get()` for an object honours the hint. "Hints are a best effort
  and not a guarantee."
- **`locationHint` values as of Wed 12-16 (11):** `wnam` Western North America; `enam` Eastern
  North America; `sam` South America (objects spawn in Eastern North America instead); `weur`
  Western Europe; `eeur` Eastern Europe; `apac` Asia-Pacific; `apac-ne` Northeast Asia-Pacific;
  `apac-se` Southeast Asia-Pacific; `oc` Oceania; `afr` Africa (spawns in a nearby supported
  location); `me` Middle East (spawns in a nearby supported location). `apac-ne`/`apac-se` were
  added Fri 2026-06-19 (https://developers.cloudflare.com/changelog/post/2026-06-19-apac-ne-apac-se-location-hints/).
- **Central United States hint:** none exists. No hint names a data centre or city; requesting a
  specific data centre is not documented (not confirmed as possible).
- **Jurisdictions:** `eu`, `us`, `fedramp` (FedRAMP-Moderate data centres). They restrict where the
  object runs and stores data; Workers anywhere can still reach it; the object id is logged outside
  the jurisdiction. Moving an object between jurisdictions: not documented.
- **Moving:** objects "do not currently change locations after they are created"; dynamic relocation
  is "planned for the future". Since Mon 2026-11-09 a reactivated object starts on the machine that
  last ran it where possible (https://developers.cloudflare.com/changelog/post/2026-11-09-durable-objects-reactivation-placement/);
  no relocation. A deliberate move is therefore only by creating a new object (new name or id, with
  a hint) and copying the data into it; no move API is documented.
- **Workers placement (not Durable Objects):** a Worker can be pinned with `placement.region =
  "{aws|gcp|azure}:{region}"`; Cloudflare "maps your specified cloud region to the data center with
  the lowest latency to that region" (https://developers.cloudflare.com/workers/configuration/placement/, 2026-12-16).
  The page says nothing about where an object first `get()` from a placed Worker is created; that a
  placed Worker in, say, a US-central cloud region creates an object near it: not confirmed.

**Which data centres the North American hints use in practice** (community tracker
https://where.durableobjects.live/, data updated Wed 12-16 23:45 PT, refreshed every 5 min;
methodology not published; third-party, not Cloudflare):

| Hint | Data centres and observed spawn likelihood |
|---|---|
| `wnam` (https://where.durableobjects.live/region/wnam) | DFW Dallas 34.5%, SJC San Jose 26.3%, LAX Los Angeles 14.7%, DEN Denver 12.3%, SEA Seattle 12.2% |
| `enam` (https://where.durableobjects.live/region/enam) | ATL Atlanta 21.3%, MIA Miami 21.0%, IAD Dulles 20.4%, EWR Newark 20.0%, ORD Chicago 17.2% |

- So `wnam` lands in a central-US city (Dallas or Denver) about 47% of the time and `enam` in Chicago
  about 17%; neither hint can force it.
- Default placement from a central city: an object created from a request entering at DFW spawned in
  DFW with 100% likelihood; DFW serves first requests from MCI Kansas City, MTY Monterrey, MEM Memphis
  and eight others (https://where.durableobjects.live/colo/DFW). So an object whose first `get()`
  comes through DFW without a hint is, on this evidence, created in Dallas. Cloudflare documents no
  way to make a first request enter at a chosen data centre.
- **Latency figures** (same tracker, unstated method, likely including object round trips, not
  pure network): from EWR, `enam` 34 ms, `wnam` 109 ms; from SJC, `wnam` 68 ms, `enam` 101 ms;
  from DFW, `wnam` 43 ms, `enam` 79 ms (https://where.durableobjects.live/colo/EWR, /colo/SJC, /colo/DFW).
- **Cloudflare-published latency between its US locations (coast to coast, coast to centre):** not
  found; not confirmed.

## 2. Read replicas for a SQLite-backed Durable Object

- **Durable Objects:** no read-replica feature exists in the Durable Objects docs or changelog
  (https://developers.cloudflare.com/durable-objects/changelog/; 2026 entries are only storage billing
  Wed 2026-01-07 and the `exports` field Tue 2026-06-30). The SQLite-in-DO post (published
  2024-09-26, modified 2026-07-15) promises replication only for D1
  (https://blog.cloudflare.com/sqlite-in-durable-objects/). Not available.
- **D1 read replication** (https://developers.cloudflare.com/d1/best-practices/read-replication/, 2026-12-08):
  - Status: public beta since Thu 2025-04-10; the D1 changelog shows no GA entry through
    Wed 2026-11-25 (https://developers.cloudflare.com/changelog/product/d1/). The docs page itself
    carries no beta/GA label.
  - Enable per database (dashboard Settings, `--read-replication-mode auto`, or REST
    `{"read_replication":{"mode":"auto"}}`) **and** query through the Sessions API
    (`withSession()`); without it every query goes to the primary. Sessions API only through the
    Worker binding.
  - Consistency: sequential consistency within a session via bookmarks: monotonic reads, monotonic
    writes, writes follow reads, read-your-writes. Start unconstrained, `"first-primary"`, or from a
    stored bookmark.
  - Replicas in ENAM, WNAM, WEUR, EEUR, APAC, OC, one in every region ("subject to change");
    writes are forwarded to the primary; turning it off takes up to 24 h to stop replicas.
  - Price: no extra charge; billed only on rows read/written as without replicas. No latency figures.
  - D1 size limit 10 GB (fits 1.75 GB); since Thu 2026-10-30 query results over 50 MB fail
    (from Wed 2026-11-04); `us` jurisdiction for D1 since Fri 2026-10-02 (D1 changelog).
  - What it changes: reads from Europe and east Asia would be served by a WEUR/APAC replica rather
    than crossing to North America; North American readers on the far coast read from the replica in
    their region.

## 3. Writes and reads inside one SQLite-backed Durable Object

- **Input gate:** "While a storage operation is executing, no events shall be delivered to the object
  except for storage completion events"; deferred events wait until the object is not running
  JavaScript and has no pending storage operation (https://blog.cloudflare.com/durable-objects-easy-fast-correct-choose-three/, 2021-08-03).
  "While a synchronous call is running, no other code in the program can run" (SQLite-in-DO post).
  So a long synchronous `sql.exec()` loop or `transactionSync()` blocks every concurrent request to
  that object for its whole duration.
- **Output gate:** outgoing messages (responses, `fetch`) are held "until pending storage writes
  complete"; a write is confirmed when at least 3 of 5 followers acknowledge
  (https://developers.cloudflare.com/durable-objects/best-practices/rules-of-durable-objects/, 2026-11-28;
  SQLite-in-DO post). A read response produced while a write is unconfirmed waits for that write.
- **`transactionSync(cb)`:** runs a synchronous callback in a transaction, rolls back if it throws;
  only synchronous storage calls inside. Writes with no intervening `await` are committed atomically
  as an implicit transaction; `await` disables automatic write coalescing
  (https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/, 2026-12-08).
- **Limits relevant to large writes** (https://developers.cloudflare.com/durable-objects/platform/limits/, 2026-11-13):
  SQL statement 100 KB; string/BLOB/row 8 MB; 10 GB per object; CPU 30 s per request by default,
  configurable to 5 min (`limits.cpu_ms`), reset by each incoming request; memory 128 MB (large
  unawaited batches can exceed it, SQLite API page). Maximum transaction size or duration: none
  stated (not confirmed).
- **Throughput:** soft 1,000 req/s per object; "complex operations (transformation, storage writes)
  run at about 200-500 req/sec"; a 5 ms blocking section caps an object near 200 req/s (rules page).
  Rows-per-second figure for bulk inserts: not published (not confirmed).
- **Bulk-write advice:** the docs say only that writes without `await` coalesce, that each index row
  update is an extra row written, and to keep `blockConcurrencyWhile()` short; no documented guidance
  on chunk size or on keeping read latency low during bulk writes (not confirmed). The implication of
  the gates (each synchronous chunk delays queued reads by its run time) is documented only in the
  general form above.

## 4. Two row stores taking turns

- **Cloudflare guidance or write-up:** none found for Durable Objects or D1 (not confirmed). D1 itself
  keeps a control-plane row mapping each database to its Durable Object id
  (https://blog.cloudflare.com/d1-control-plane/), the nearest published analogue of a pointer.
- **Pointer options:**
  - *Worker environment variable via deploy:* a changed setting creates a new Worker version;
    "Deployment changes take time to reach every location"; different locations can run different
    versions during propagation; no figure given
    (https://developers.cloudflare.com/workers/configuration/versions-and-deployments/, 2026-11-28).
    No read cost per request.
  - *KV:* write visible at once where written, elsewhere "up to 60 seconds or more"; default
    `cacheTtl` 60 s (https://developers.cloudflare.com/kv/concepts/how-kv-works/, 2026-04-21).
    One KV read per request unless cached in isolate memory; KV price in
    [the platform facts](platform-facts.md).
  - *A third Durable Object:* strongly consistent, but one extra round trip to its location per
    lookup (cross-continent from Europe/Asia) unless the Worker caches the answer; adds a DO request.
  - In all three, some Workers read the old row store for a while after a switch.
- **Storage billing:** SQLite storage 5 GB-month included on Paid, then $0.20/GB-month; empty
  database about 12 KB; billing since Wed 2026-01-07
  (https://developers.cloudflare.com/durable-objects/platform/pricing/, 2026-12-11). Two 1.75 GB
  copies = 3.5 GB: inside the included 5 GB if nothing else is stored; each further GB $0.20/month.
- **Duration billing:** wall-clock while running or idle-but-unable-to-hibernate, at 128 MB per object
  regardless of use; an object with no requests bills no duration; hibernation-eligible idle time not
  billed; 400,000 GB-s/month included, then $12.50 per million GB-s (same page). One object busy all
  month: 0.125 GB × 2,592,000 s = 324,000 GB-s (inside the allowance); two busy all month:
  648,000 GB-s, 248,000 over = $3.10/month. The idle copy, receiving only the pipeline's writes,
  bills only while it runs those writes.
- **Rows written:** both copies receive every changed row (and index rows); 50 M/month included, then
  $1/M (same page).

## 5. R2 lifecycle rules

- **Conditions:** prefix only (`conditions.prefix`, empty = whole bucket); no suffix, tag, size or
  metadata filter documented (https://developers.cloudflare.com/api/resources/r2/subresources/buckets/subresources/lifecycle/methods/update/;
  https://developers.cloudflare.com/r2/buckets/object-lifecycles/, 2026-12-08).
- **Actions:** delete after age (`type: "Age"`, `maxAge` in seconds in the REST API; days in the
  S3 API and dashboard) or on a date; transition to Infrequent Access; abort multipart uploads
  (default rule: 7 days). Minimum age: not stated (examples use 1 day; the REST unit is seconds).
- **Rules per bucket:** 1,000. A REST update replaces all rules, the default multipart rule included.
- **When deletions run:** "typically ... within 24 hours" of the expiry; a new rule on an existing
  bucket may take longer.
- **Billing:** deleted objects stop being billed; DeleteObject is free; only
  `LifecycleStorageTierTransition` is listed as Class A; lifecycle expiry is not listed as an
  operation (https://developers.cloudflare.com/r2/pricing/, 2026-12-15).
- **Versioning / noncurrent rules:** `PutBucketVersioning` unimplemented; object tagging
  (`PutObjectTagging`, `x-amz-tagging`) unimplemented (https://developers.cloudflare.com/r2/api/s3/api/, 2026-11-10).
- **Resetting an object's age without rewriting it:** no documented way. Tags do not exist; the
  binding has no copy method (https://developers.cloudflare.com/r2/api/workers/workers-api-reference/, 2026-12-08);
  S3 `CopyObject` with `x-amz-metadata-directive` is implemented, whether a self-copy resets the
  `uploaded` time that age counts from: not confirmed. A copy is Class A ($4.50/M).
- **Last-accessed time or access-based expiry:** none; `R2Object` has only `uploaded` (and HTTP
  `cacheExpiry`) (workers API reference).

## 6. Deleting only superseded files

Common prices (r2/pricing above; Queues https://developers.cloudflare.com/queues/platform/pricing/,
2026-10-30): Class A $4.50/M; Class B $0.36/M; DeleteObject free; binding `list()` max 1,000 keys,
binding `delete()` up to 1,000 keys per call; Queues $0.40/M operations after 1 M/month, an operation
per 64 KB written, read or deleted, a typical message 3 operations; delay up to 24 h per send or
retry (https://developers.cloudflare.com/queues/configuration/batching-retries/, 2026-04-21);
retention up to 14 days. Volume: 1,000 superseded files per publish, 20,000 publishes,
20 M files per competition season. Free allowances ignored except where they decide the answer.

| Pattern | Operations for the season | Cost at list prices |
|---|---|---|
| Sweep job: list the bucket, compare with current indexes, delete the rest | 1 full listing of 20 M keys = 20,000 Class A; a daily sweep for 60 days at up to 20 M keys ≤ 1.2 M Class A; index reads Class B; deletes free | ≤ $0.09 per sweep, ≤ $5.40 for 60 daily sweeps, plus index reads |
| Queue, one message per superseded key, delayed 7 days (24 h max per hop, so 7 hops) | 1 write + 7 reads (one per 24 h hop, re-delayed by retry) + 1 delete = 9 ops × 20 M = 180 M ops | $71.60; with a single 24 h delay (3 ops) 60 M ops = $23.60 |
| Queue, one message per publish listing its 1,000 keys (about 60 KB, one 64 KB chunk; 128 KB message limit in [the platform facts](platform-facts.md)) | 20,000 × 9 ops = 180,000 | $0 (inside 1 M/month) |
| Durable Object alarm: superseded keys stored as rows, deleted by an alarm after 7 days | 20 M inserts + 20 M deletes = 40 M rows written, about 20 M/month, plus 1 row per `setAlarm`, 1 request per alarm | $0 if the month's total rows written (with the row store's) stays under 50 M; else $1/M |
| Move superseded files under a prefix that a lifecycle rule expires | S3 `CopyObject` 20 M Class A (no rename; binding has no copy; get + put would add 20 M Class B); originals deleted free; lifecycle expiry free | $90.00 (copy) or $97.20 (get + put) |
| Per-publish list of superseded keys, deleted by a later job | 20,000 list puts (Class A) + 20,000 gets (Class B); deletes free | about $0.10 |

Rename: none in R2 (S3 API and binding). Server-side copy: S3 `CopyObject` and `UploadPartCopy`,
both Class A.

## 7. R2 storage if nothing is deleted

- Season volume: 20 M × 2 KB = 40 GB; 300,000 × 300 KB = 90 GB; total 130 GB (decimal units).
- Price: Standard $0.0185/GB-month for subscriptions started from Fri 2027-01-01; existing
  pay-as-you-go subscriptions keep $0.015 until Mon 2027-03-15; first 10 GB-month free; billed on
  the average of daily peak storage, rounded up to the next GB-month (r2/pricing, 2026-12-15).
- Monthly bill after one season: (130 − 10) × $0.0185 = $2.22 (at $0.015: $1.80). It grows by the
  same amount each season kept: after five seasons, 650 GB, $11.84/month.
- Minimum billable object size or per-object overhead: none stated on the pricing or limits pages
  (https://developers.cloudflare.com/r2/platform/limits/, 2026-12-15); whether metadata counts toward
  stored bytes: not confirmed. Metadata limit 8,192 bytes per object; key 1,024 bytes.

## What these facts rule out and what they leave open

Ruled out:
- A location hint or API call that names a data centre, a city or "central US"; moving an existing
  Durable Object (by Cloudflare or by request); read replicas of a Durable Object.
- R2 lifecycle rules by tag, suffix, size, metadata, last access or noncurrent version; R2
  versioning, tagging and rename.
- A pointer switch that every Worker sees at the same instant: deploy and KV both propagate over
  time, and a third object adds a round trip per uncached lookup.

Left open:
- Where `wnam` lands for a given object: Dallas or Denver about 47% of the time, by a third-party
  tracker with unstated method; creating the object from a first request entering at DFW (Dallas)
  without a hint points to Dallas on that tracker's evidence; Cloudflare documents neither.
- Whether a Worker pinned with `placement.region` creates its objects near that region.
- Published coast-to-coast and coast-to-centre latency inside Cloudflare's network.
- When D1 read replication leaves beta; its latency figures.
- Durable Object bulk-write throughput, the largest transaction or longest synchronous write that
  is safe, and a documented chunk size for keeping reads fast during a write.
- Whether an S3 self-copy resets an object's lifecycle age; R2 per-object storage overhead and
  whether metadata counts.
