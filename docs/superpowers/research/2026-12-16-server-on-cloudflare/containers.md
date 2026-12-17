# Containers: a Cloudflare Container for the public API, measured

Run Wed 12-16 16:04 to 17:30 PT. Part of [the research behind the server-on-Cloudflare
design](README.md); it follows [containers, first attempt](containers-first-attempt.md).
Container instances ran in WNAM (`CLOUDFLARE_LOCATION` lax05, lax09, sjc11). The Worker was
reached at LAX, SJC and now and then PDX (`cf-ray` suffix). Data: the 150-object, 407.4 MB
Parquet set in the test R2 bucket `spike-statbotics-parquet` (WNAM), 241,088 match rows over
all seasons. Tools: wrangler 4.175.0, `@cloudflare/containers` 0.3.7 (read only: the Worker
uses the raw `ctx.container` API), crane 0.22.1.

The container here served the API from DuckDB, as a candidate design; it is not the design's
pipeline container, though its start, sleep, job and billing figures apply to one.

Terms: an **instance** is one container under a name the Worker picks (a Durable Object).
**Client time** is measured from an aarch64 Linux machine on a home cable connection in
California. **Worker time** is measured in the Worker, until the response headers arrive.
**Container time** is the DuckDB query plus building Python dicts, inside the container.
**Ready** means the set is on local disk and one DuckDB query has run. A **hand-off** is the
warm-then-switch deploy controlled by the test's own code (3b).

## Short answer

- **Cold start:** first answer 3.3 to 3.6 s (median) on restart, 5.6 s under a new name (max 12 s).
  **Ready** 4.8 s median, 8.5 s max, with the set read through a Worker R2 binding (204 MB/s); S3
  API 10.7 s (52 MB/s); data baked into the image 5.1 s, 14.8 s on its first pull.
- **Smallest workable type: `standard-2`** (1 vCPU, 6 GiB). Worker-time p99: lookup 124 ms, team
  268 ms, bulk page 627 ms, sort across all seasons 2.6 s. `standard-1` misses on that sort
  (p99 8.9 s); on `basic` it runs out of memory.
- **No type meets 5 s for 33 bulk pages at once:** last answer after 15.7 s (`standard-2`) and
  12.6 to 14 s (`standard-3`). One Python process encodes the 6.4 MB pages one at a time.
  Uncapped, DuckDB ran out of memory; a cap of 4 concurrent queries removed the errors.
- **A hand-off with no gap works** (twice: 0 errors in about 480 requests at 2/s; longest wait
  1.2 s and 1.4 s). Mechanism: the **`durable_object` scheduling policy** (public beta), where each
  instance starts on an image the Worker names, so v1 and v2 run side by side. Start the new name,
  wait for `/ready`, switch the pointer (a Durable Object, about 25 ms per read), SIGTERM the old.
  Overlap 23 to 28 s, about $0.0003 on `standard-1`.
- **The platform's own rollout (default policy) left a gap:** v2 answered 6 min 37 s after the
  deploy, with 15 errors and a 7.8 s gap. The new container starts only after the old one exits.
- **Running only during chosen hours works:** alarms kept an instance with no traffic awake 10 min;
  it stopped 2 s after the window. A request every 15 s kept one awake. No host restart in 85 min.
- **Other:** `standard-3` ran with no approval step; memory is billed for all awake time, CPU only
  when used. Surprises: a Worker deploy leaves `durable_object` instances running; the rollout
  waited 6.5 min before touching the live instance; a request-driven sleep timer sent SIGTERM to a
  running job; responses to the Worker count as container `txBytes`.

## 1. Cold start and time to ready (measured)

**Image, built with no Docker daemon:** `python:3.11-slim` (linux/amd64) plus one layer of amd64
wheels (`uv pip install --python-platform x86_64-manylinux_2_28 --target …`) and the server,
pushed by crane to `registry.cloudflare.com`. crane's password came from a credential helper that
runs `wrangler containers registries credentials` for each push. 93.2 MB compressed (431.3 MB with
the data baked in). **Server:** FastAPI 0.101.1, uvicorn 0.23.2, DuckDB 1.5.4, one process; sync
handlers on the thread pool, one DuckDB cursor per thread; a background thread downloads 32 at once.

One `standard-1` instance restarted 10 times per row, Wed 12-16 16:15 to 16:25 PT, client seconds:

| Data route | First answer med / p90 / p99 / max | Ready med / p90 / p99 / max | Download in container | MB/s med (min to max) |
|---|---|---|---|---|
| S3 API (boto3) | 3.56 / 3.86 / 5.92 / 5.92 | 10.70 / 11.17 / 13.18 / 13.18 | 7.62 s | 52.6 (52.0 to 54.4) |
| Worker R2 binding (container HTTP intercepted to a WorkerEntrypoint) | 3.27 / 3.42 / 5.76 / 5.76 | 4.80 / 5.13 / 8.46 / 8.46 | 1.96 s | 204 (141 to 250) |
| Data baked into the image | 5.00 / 6.46 / 14.72 / 14.72 | 5.10 / 6.53 / 14.83 / 14.83 | none | not applicable |

First starts under 11 new names (mixed types and routes): first answer 3.0 / 5.6 / 9.7 / 12.0 s
(min / med / p90 / max), of which the process had been up only 0.4 to 0.9 s; the rest is the
platform. Download MB/s by binding: `basic` 87, `standard-1` 101 to 141, `standard-2` 169 to 192,
`standard-3` 179. By S3 API: `basic` 20.6, `standard-1` 23 to 54 (limited by boto3's CPU). The
first DuckDB query took 11 to 174 ms.

The binding route needs no R2 key in the container. S3 keys derived from an API token carry
that token's R2 rights, not only one bucket's; narrower keys need a token that can create
tokens.

## 2. Steady state through the Worker (measured)

Wed 12-16 16:17 to 17:11 PT, Worker at LAX or SJC; cells are median / p90 / p99 / max ms.
**lookup**: one match by `key` across all seasons (as `get_match`); **team**: team 254's 2026
matches; **page**: a bulk page, 1,000 rows of 2026 matches `ORDER BY time` at a random offset
(about 6.4 MB of JSON); **sortall**: 1,000 rows across all seasons `ORDER BY time` at an offset
of 120,000 or more.

| Type | Query | n | Errors | Client time | Worker time | Container time |
|---|---|---|---|---|---|---|
| basic | lookup | 50 | 0 | 297 / 403 / 2298 / 2298 | 241 / 343 / 2266 / 2266 | 194 / 297 / 1609 / 1609 |
| basic | team | 50 | 0 | 688 / 965 / 1192 / 1192 | 561 / 802 / 869 / 869 | 409 / 572 / 655 / 655 |
| basic | page | 50 | 0 | 1769 / 2854 / 4473 / 4473 | 1528 / 2622 / 3822 / 3822 | 660 / 1203 / 2246 / 2246 |
| basic | sortall | 6 | 6 | DuckDB out of memory (585 MiB limit), even with spill to disk on | | |
| standard-1 | lookup | 50 | 0 | 177 / 232 / 472 / 472 | 126 / 162 / 258 / 258 | 80 / 112 / 228 / 228 |
| standard-1 | team | 50 | 0 | 402 / 651 / 3080 / 3080 | 304 / 386 / 2872 / 2872 | 191 / 244 / 2258 / 2258 |
| standard-1 | page | 50 | 0 | 1300 / 1535 / 3570 / 3570 | 1141 / 1244 / 3036 / 3036 | 444 / 538 / 2228 / 2228 |
| standard-1 | sortall | 30 | 0 | 5715 / 6488 / 9455 / 9455 | 5552 / 6284 / 8944 / 8944 | 4936 / 5607 / 8393 / 8393 |
| standard-2 | lookup | 50 | 0 | 152 / 267 / 883 / 883 | 76 / 103 / 124 / 124 | 53 / 62 / 75 / 75 |
| standard-2 | team | 50 | 0 | 249 / 353 / 850 / 850 | 161 / 209 / 268 / 268 | 112 / 124 / 153 / 153 |
| standard-2 | page | 50 | 0 | 612 / 768 / 1277 / 1277 | 394 / 468 / 627 / 627 | 187 / 242 / 356 / 356 |
| standard-2 | sortall | 30 | 0 | 1763 / 2095 / 3120 / 3120 | 1591 / 1758 / 2601 / 2601 | 1404 / 1558 / 2400 / 2400 |
| standard-3 | lookup | 20 | 0 | 180 / 209 / 405 / 405 | 125 / 140 / 179 / 179 | 49 / 58 / 89 / 89 |
| standard-3 | team | 20 | 0 | 348 / 427 / 1016 / 1016 | 225 / 273 / 292 / 292 | 115 / 143 / 193 / 193 |
| standard-3 | page | 20 | 0 | 742 / 934 / 1171 / 1171 | 501 / 547 / 693 / 693 | 189 / 220 / 385 / 385 |
| standard-3 | sortall | 10 | 0 | 1230 / 1494 / 2176 / 2176 | 1111 / 1310 / 1827 / 1827 | 812 / 1020 / 1550 / 1550 |

For a bulk page, the difference between Worker time and container time is JSON encoding in the
process: about 0.2 to 0.7 s each.

33 bulk pages sent at the same moment (connections opened first). Time to last answer is client
time, including about 210 MB moved to the client machine; max Worker time is the slowest answer's
headers.

| Type, query cap | Runs | Errors per run | Time to last answer (s) | Max Worker time (s) |
|---|---|---|---|---|
| standard-1, no cap | 2 | 30, 16 (DuckDB out of memory, 2.2 GiB limit) | 15.8, 30.4 | 15.2, 28.6 |
| standard-1, cap 4 | 3 | 0 | 41.6, 43.8, 45.1 | 39.1 to 42.1 |
| standard-2, no cap | 2 | 7, 5 (out of memory) | 15.7, 14.6 | 13.6, 12.1 |
| standard-2, cap 4 | 3 | 0 | 15.8, 15.7, 16.1 | 11.9 to 12.4 |
| standard-3, cap 4 | 3 | 0 | 13.6, 14.0, 12.6 | 9.9 to 10.2 |
| basic, cap 2 | 2 | 0, 1 | 94.3, 95.0 | 89.4, 90.6 |

Memory (`/proc/self/status`; the cgroup figure includes the page cache of the 407 MB set):

| Type | Process RSS: idle after load, single requests, peak | cgroup `memory.peak` |
|---|---|---|
| basic | 160 MB, 740 MB, 858 MB | 1,073,741,824 bytes, the cap |
| standard-1 | 145 MB, 1.13 GB, 2.5 GB (no cap) / 1.15 GB (cap 4) | 3.1 GB / 1.69 GB |
| standard-2 | 150 MB, 1.15 GB, 3.8 GB (no cap) / 1.2 GB (cap 4) | 4.5 GB / 1.74 GB |
| standard-3 | not measured, not measured, 1.38 GB (cap 4) | 1.93 GB |

Inside every type, `cpu.max` and `nproc` show 1 CPU. The vCPU share is enforced outside the
container.

## 3. Deploys

### 3a. The platform's own rollout, default policy, one live instance (measured)

Application `spike-statbotics-api-d`, `standard-1`, `max_instances` 3. Instance d-1 took the
traffic: 2 requests a second to lookup. It exits 5 s after SIGTERM, like a server that drains.
The image tag changed from v1 to v2 and the Worker was deployed.

| Event, Wed 12-16 PT | Time |
|---|---|
| `wrangler deploy` (application "Modified", rollout steps 34% and 100%) | 16:53:49 to 16:53:58 |
| Step 1 waits on a pre-provisioned slot with no instance ("healthy target instances observed = 0"); d-1 keeps serving v1 with no errors | 16:53:58 to 17:00:23 |
| One request fails with "Network connection lost" (cause not known) | 17:00:08 |
| d-1 gets SIGTERM | 17:00:23.7 |
| Old process exits; requests fail with 502 "container just exited" or "not listening", then 503 "not ready" | 17:00:28 to 17:00:35 |
| The new container on v2 answers ready, started by the next request | 17:00:35 |

15 failed requests in total; longest gap 7.8 s; v2 answered 6 min 37 s after the deploy began.
The new container started only after the old one exited, so one default-policy instance cannot be
replaced without a gap. The docs mark the default policy deprecated (scheduling-policy page).

### 3b. Hand-off with two versions side by side (measured)

Application `spike-statbotics-api-x`, `scheduling_policy = "durable_object"`, with named images v1
and v2 in `wrangler.toml` (each digest-pinned in the managed registry). The Worker passes `image`
and `instance` (type) to each `ctx.container.start()`. The pointer is a string such as
`x:blue-1`, kept in one Durable Object (`Ptr`, name "global"), and the Worker reads it on every
request. Traffic: 2 requests a second to `/a/q/lookup` for 240 s. Each run: `wrangler deploy` of
the Worker; start the new instance and poll its `/ready`; switch the pointer; wait 10 s; SIGTERM
the old instance (it exits 5 s later).

| Run (Wed 12-16 PT) | Requests | Errors | Longest wait between answers | New instance: start to ready | Two instances overlap |
|---|---|---|---|---|---|
| blue-1 (v1) to green-1 (v2), 17:05:34 | 480 | 0 | 1.19 s | 12.0 s (8.2 s to first answer) | 28 s |
| green-1 (v2) to blue-2 (v1), 17:09:55 | 479 | 0 | 1.41 s | 6.6 s (3.1 s to first answer) | 23 s |

- **Two versions at once.** blue-1 answered `version: v1` and green-1 answered `v2` from the same
  application at 17:06:14. The platform does not roll running `durable_object` instances when
  their image map changes.
- **A Worker deploy leaves them running.** Process uptime went on through deploys at 16:20, 16:53,
  17:05, 17:10 and 17:25, as the docs say (read from documentation:
  https://developers.cloudflare.com/containers/configuration/scheduling-policy/).
- **Cost of a pointer read.** Reading it from the Durable Object adds 25 ms (median), 42 ms
  (p90), 57 ms (p99) and 138 ms (max), measured in the Worker over 959 requests. Cached in the
  isolate for 60 s it costs 0 ms, but each isolate may keep the old target for up to 60 s.
- **Cost of the overlap.** 4 GiB × 28 s = 112 GiB-s, about $0.00028 at list price, plus disk.
- **Limits.** The `durable_object` policy is a public beta, cannot be added to an existing
  application, and has no `max_instances`.

### 3c. A request in flight when its instance is stopped (measured)

On `lite` instances, a request to `/slow?s=30` was in flight when the instance was stopped:

| What the instance got | Client saw |
|---|---|
| SIGTERM; process keeps serving | 200 after 30.3 s; later requests still answered |
| SIGTERM; process exits 5 s later | 502 `Network connection lost.` at 10.3 s |
| SIGKILL (`destroy()`) | 502 `Network connection lost.` at 5.3 s |

**How long the instance is given.** Under the rollout in 3a, instance d-2 ignored SIGTERM. It got
SIGTERM at 17:00:32, kept answering requests, and its job kept running. Its last heartbeat was at
17:11:17, 645 s later. That end came 37 s after an unrelated Worker deploy, at 17:10:40. So the
platform allowed at least 10.75 min; the documented figure is 15 min
(https://developers.cloudflare.com/containers/platform-details/rollouts/). The process saw signal
15; after `destroy()` the exit code was 137.

## 4. Staying awake and sleeping (measured)

| Test, Wed 12-16 PT | Result |
|---|---|
| A request every 15 s, sleep after 60 s, 24 requests, 16:36:46 to 16:42:44 | All 200. Process uptime rose from 0.35 to 352.7 s without a break: no sleep, no restart |
| Hours only: no traffic, alarms every 10 s renew the instance until a set time (`keepUntil`), sleep after 60 s | Awake 16:42:54 to 16:52:54 with no requests. Stop sent at 16:52:56, process exited at 16:53:02. Still asleep at 16:58 |
| No alarms, `setInactivityTimeout` 6 h, the Durable Object left idle | Container still running after 21.5 min (uptime 1294.6 s) until destroyed at 16:58:15 |

Which values are accepted:

| Setting | Accepted | Where it comes from |
|---|---|---|
| `ctx.container.setInactivityTimeout(ms)` (how long a container may stay disconnected from its Durable Object) | 1 to 21,600,000 ms. 0 is refused ("<= 0"), 21,600,001 is refused ("maximum … is 6 hours") | measured |
| `sleepAfter` in `@cloudflare/containers` 0.3.7 | Seconds as a number, or a string matching `^\d+[smh]$`; default "10m"; no upper limit, because it is enforced by Durable Object alarms | read from `dist/lib/helpers.js` |

No host restart was seen. Every process start in about 85 minutes was one started on purpose:
the start events in the R2 log, and the matching `boot_id` and uptime values, show it. To the
process, a platform stop is SIGTERM; SIGKILL follows if it is still running.

## 5. Sizes and billing (measured)

`standard-3` ran 17:09:38 to 17:11:12 PT with 8 GiB and 16 GB disk inside (timings in item 2).
GraphQL `containersUsageAdaptiveGroups` (allocatedMemory, allocatedDisk in byte-seconds,
cpuTimeSec, txBytes) and `containersMetricsAdaptiveGroups` (memory, uptime, per Durable Object)
give the usage. Prices: [platform facts](platform-facts.md).

| Instance | Life | Memory GiB-s, and the equivalent seconds at its size | CPU s | Reading |
|---|---|---|---|---|
| idle-1 (`lite`, mostly idle) | 1,297 s | 324 = 0.25 GiB × 1,296 s | 15.1 | Memory billed for all of the time awake, idle or not |
| w-1 (`lite`, kept awake with no traffic) | 976 s | 245 = 0.25 GiB × 980 s | 17.4 | Same |
| s2-1 (`standard-2`, benchmarks) | about 120 s | 718 = 6 GiB × 120 s | 88.2 | CPU follows use |
| All 25 test instances | | 24,117 | 2,154 | List price before the free allowance: memory $0.060, CPU $0.043, disk $0.004. All inside the included 90,000 GiB-s and 375 vCPU-min |

txBytes per benchmark instance was 590 to 820 MB, which is about the response bytes sent to the
Worker. Whether those bytes are billed as container egress ($0.025/GB after 1 TB) is not known.

## 6. A job container (measured)

| Case, Wed 12-16 PT | Result |
|---|---|
| Cron `25 1 * * *` (17:25 PT); `scheduled()` starts job-cron-0125 (`basic`, no data) and calls `/job?seconds=180`; the process exits when done | Durable Object ran at 17:25:13, 13 s after the scheduled time. Answered at 17:25:15, job done and exit code 0 at 17:28:16. A Worker deploy at 17:25:45 did not touch it |
| job-2, the same by plain request, with a Worker deploy at 17:05:34 in the middle | Ran 17:05:04 to 17:08:04 and exited 0 |
| job-1, the same but with sleep after 60 s and no requests | The sleep timer sent SIGTERM at 17:02:25, mid-job. The job ignored it, finished at 17:04:15 and exited. A job must renew activity or run under a long sleep setting |
| A default-policy job (d-2) during an image rollout | SIGTERM at 17:00:32, and the job kept running for at least 645 s after it (item 3c) |
| Billed for job-cron-0125 | `basic` memory for about 3 min of life, plus CPU used. The billing table above has the same for job-1 and job-2: 183 GiB-s and 55 s of CPU each |

## 7. Local disk (measured)

| Type | Disk seen at `/` | Write 400 MB (fsync) MB/s | Read back MB/s |
|---|---|---|---|
| basic | 4.0 GB (3.77 free) | 344, 107 | 1,903, 1,632 |
| standard-1 | 8.0 GB (7.77 free) | 98, 108 | 327, 384 |
| standard-2 | 12.0 GB | 1,010, 331 | 1,703, 1,911 |
| standard-3 | 16.0 GB (15.77 free) | 63, 133 | 1,007, 2,915 |

Reads probably came from the page cache (the cache could not be dropped first). After `destroy()`
and a restart, `/data` was absent on `standard-1` and `standard-2`: the disk starts empty.

## Test resources

The Worker `spike-statbotics-container`, the container applications `spike-statbotics-api-d`
and `spike-statbotics-api-x` with their Durable Object classes (`ApiD`, `ApiX`, `Ptr`), the
registry repository `spike-statbotics-api` and the objects written under `spike-logs/` in
`spike-statbotics-parquet` were test resources, removed after the work. All instances were
stopped at Wed 12-16 17:30 PT.
