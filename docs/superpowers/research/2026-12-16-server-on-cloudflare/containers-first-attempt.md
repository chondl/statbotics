# Containers, first attempt: a Cloudflare Container (A) and DuckDB in a Worker (B2) for the public API

Run Wed 12-16 11:07 to 11:35 PT. Part of [the research behind the server-on-Cloudflare
design](README.md); the container measurements that followed are in
[containers](containers.md). The test data was the live Parquet set named by
`gs://statbotics-staging-site/manifest.json` at Wed 12-16 11:09 PT: 150 files (six tables for
each of the seasons 2002 to 2026), 407.4 MB in total. The match tables make up 231 MB of that;
the largest single file is 2025 matches at 33 MB, and 2026 matches is 31.9 MB (24,341 rows, 80
columns, one row group). Tools: wrangler 4.175.0. The Workers Paid plan is confirmed, because a
`cpu_ms = 300000` limit was accepted and requests used up to 25 s of CPU. The client was an
aarch64 Linux machine on a home cable connection in California.

## Short answer

- **Part 1 was not deployed in this run.** Deploying a container needs the permission
  **Account Containers Edit**, which this run did not use, and a linux/amd64 image, which the
  aarch64 Linux machine used could not build without a Docker daemon. Part 1 is answered from
  documentation plus two stand-ins measured on that machine.
- **Sleeping container: no.** Documented cold start 1 to 3 s, plus loading 407 MB from R2
  (5.4 s at 75 MB/s measured from the client machine): about 7 to 10 s after every sleep; 1 to
  3 s even with the data in the image.
- **Container kept awake: probably yes for one-season queries.** Stand-in (DuckDB over local
  files, 1 thread): 2026 lookup p99 62 ms, 2026 1,000-row page p99 292 ms. A 1,000-row page
  sorted across all seasons: p99 7.5 s at 1 thread, 2.1 s at 2 threads.
- **Deploy: not measured.** Documented as stop first (SIGTERM, up to 15 min), then start on the
  new image; no ready-before-drain hand-off. One instance means a gap of at least cold start
  plus data load.
- **DuckDB in a Worker (Ducklings): runs, not viable.** Cold first request 3.3 to 7.5 s (median
  3.7 s; 19 of 20 requests after deploys hit a new isolate); warm lookup p99 3.4 s; a full
  80-column bulk page of 2026 runs out of DuckDB memory (102 MiB cap), and the 2002 one
  takes 13 to 25 s of CPU; a 5-column page has a p99 of 2.2 s. Bundle 51.1 of 64 MiB.
- **Not measured in this run**: container cold start, R2 speed inside Cloudflare, latency
  through Worker and container, deploy gaps, sleep, billing, `standard-3`, the cron job and
  SIGTERM. All were measured afterwards: [containers](containers.md).

## Part 1, a Cloudflare Container

### Q1. Can a container be built and deployed from here?

Measured on the client machine, Wed 12-16 11:08 PT:

| Check | Result |
|---|---|
| `docker` client | 29.7.2 with buildx 0.36.1 |
| Docker daemon | none: `/var/run/docker.sock` is absent, there is no `dockerd`, `containerd`, `buildkitd`, `podman` or `buildah`, and no sudo |
| Architecture | aarch64; building for linux/amd64 would also need emulation (binfmt/QEMU), which is not present |
| Workers scripts, R2 buckets | listing, creating a bucket, a Worker and secrets all worked |
| Containers | the API answered "Authentication error" (code 10000) to `containers/applications`, and `wrangler containers images list` "Forbidden": the run did not hold the Containers permission |

From documentation:

| Fact | Source |
|---|---|
| "Your container image must be able to run on the `linux/amd64` architecture." Docker must be running locally for `wrangler deploy` to build from a Dockerfile | https://developers.cloudflare.com/containers/get-started/ (2026-12-09) |
| A pre-built registry image needs no local Docker. Accepted sources: the Cloudflare registry (`registry.cloudflare.com`); Docker Hub, ECR and Google Artifact Registry under the `default` policy, given credentials; any other registry by pulling and pushing to Cloudflare's | https://developers.cloudflare.com/containers/platform-details/image-management/ (2026-12-08) |
| A CI build works: install `cf` or `wrangler` in CI and run `cf containers build . --tag <TAG> --push`, then deploy the Worker pointing at that image | same page |
| The permission needed is **Containers Edit**, alongside Workers Scripts Edit (the permission catalogue). A forum report says wrangler also asked for a separate "cloudchamber" auth path | https://developers.cloudflare.com/fundamentals/api/reference/permissions/ ; https://www.answeroverflow.com/m/1410972523062890697 |
| After the first deploy, "wait several minutes before you expect container requests to succeed" | get-started page |

What deploy tooling needs: Containers Edit on the deploy token, and a linux/amd64 image built
either (a) on a machine with a Docker daemon (a GitHub Actions `ubuntu-latest` runner is amd64
with Docker) by `wrangler deploy` or `cf containers build --push`, or (b) anywhere, pushed to
Docker Hub or Artifact Registry and named by its URI in `wrangler.toml`. On a machine without a
Docker daemon, a build would mean assembling the image with a tool such as `crane append`
(amd64 wheels from `pip download --platform manylinux2014_x86_64`) and pushing to
`registry.cloudflare.com`; that push also needs the Containers permission, so it was not tried
in this run (it was in [containers](containers.md)).

### Q2. Cold start, R2 download, first query, steady-state latency

Nothing inside a container was measured. The stand-ins:

| Figure | Value | Kind |
|---|---|---|
| Container cold start | "can often be in the 1-3 second range", depending on image size and entrypoint | documentation: https://developers.cloudflare.com/containers/faq/ (2026-12-03) |
| Download of the 407.4 MB set from R2 (S3 API, boto3), 1 connection | 43.7 s, 9.3 MB/s | measured from the client machine (California, not inside Cloudflare), Wed 12-16 11:20 PT |
| Same, 8 connections | 5.64 s, 72.3 MB/s | measured, same |
| Same, 32 connections | 5.42 s, 75.2 MB/s | measured, same |
| Bucket location | WNAM (R2 chose it automatically) | measured (API) |

From inside Cloudflare the download should be faster, but it is billed as container egress
([platform facts](platform-facts.md), section 1). The data is 407 MB on disk, and the
documented 1-3 s cold start does not include it.

First and steady-state DuckDB query times as a stand-in. These were measured on the client
machine with DuckDB 2.0.1 and `read_parquet` over the local files, the same pattern as
`backend/src/db_duckdb/main.py`. Each line is 30 samples, taken Wed 12-16 11:19 PT. The
machine's cgroup allows 8 CPUs; DuckDB was capped at 1 and 2 threads to stand in for 1/2 vCPU
(`standard-1`) and 2 vCPU (`standard-3`). The times are in-process, with no HTTP in front.

| Query | threads=1 median / p90 / p99 ms | threads=2 median / p90 / p99 ms |
|---|---|---|
| First query on a fresh connection (2026 lookup) | 138 | 181 |
| 2026 matches, one row by `key` | 12.6 / 25.3 / 61.7 | 16.2 / 22.4 / 25.1 |
| 2026 matches, 1,000 rows `ORDER BY time` at a random offset, to Python rows | 83.7 / 211.9 / 292.0 | 144.1 / 222.2 / 249.2 |
| All seasons, one row by `key` (`union_by_name`) | 24.5 / 42.6 / 53.4 | 27.0 / 50.2 / 67.5 |
| All seasons, 1,000 rows `ORDER BY time` at a random offset | 1,683.7 / 2,490.2 / 7,509.1 | 1,509.1 / 1,844.4 / 2,073.3 |

Not measured: latency through the Worker and the container, the `cf-ray` location, and where
the container runs. For comparison, the Worker below was always served from **LAX**
(`cf-ray` suffix) for the client machine.

### Q3. Deploy behaviour

Not measured (no container). From documentation
(https://developers.cloudflare.com/containers/platform-details/rollouts/, 2026-12-03):

| Fact | Statement |
|---|---|
| Rollout steps | default `[10, 100]` percent when `max_instances` ≥ 2, otherwise one 100% step; set with `rollout_step_percentage` |
| Per instance | SIGTERM, then "up to 15 minutes to exit", then SIGKILL, *then* a new instance starts on the new image. Each instance "follows this sequence on its own schedule" |
| Requests meanwhile | new Worker code can reach instances still on the old image. A request to a starting instance may "wait until the container is ready, or fail if a client or Worker timeout is shorter than startup" |
| `--containers-rollout=immediate` | one 100% step. Deploy success "means the rollout started, not that replacements finished" |
| `rollout_active_grace_period` | instances connected to their Durable Object for less than N seconds are left alone until that time passes |
| Multiple instances | no load balancing or autoscaling. `getRandom(binding, n)` picks one of n named instances (https://github.com/cloudflare/containers) |

**Ready-before-drain:** not offered by the platform. An application-level pattern that might
work is untested. Requests go to a Durable Object named by the Worker, so the Worker could name
instances per data or code generation (for example `api-<version>`). It would start and poll
the new name's `/ready` (`startAndWaitForPorts`, then an HTTP check), switch the name only
after that, and let the old name sleep. This still meets the platform rollout, which restarts
every instance on the new image, so it can hide a data reload but not an image change. Whether
it removes the gap needed a deploy test this run could not make (made in
[containers](containers.md), section 3).

### Q4. Sleep, keeping awake, cost, instance types

Not measured. From documentation:

| Fact | Source |
|---|---|
| `sleepAfter`: a number of seconds or a string such as `"30s"`, `"5m"`, `"1h"`. The default is `"10m"`. Each fetch or WebSocket message renews it; `renewActivityTimeout()` renews it manually | https://raw.githubusercontent.com/cloudflare/containers/main/README.md |
| The lower-level `setInactivityTimeout()` must be greater than 0 and at most 6 h, and is unset after the Durable Object restarts (for example after a deploy) | https://developers.cloudflare.com/containers/container-class/ (2026-12-08) |
| Keeping awake: `schedule(when, cb)` sets alarms, and the default alarm handler "renews container activity". `onActivityExpired()` stops the container with SIGTERM by default; if it does not stop it, the timer renews | containers README |

A keep-awake schedule during event hours would work like this:

- A cron trigger at the start of the hours sends a request that starts the container.
- `schedule()` callbacks every few minutes call `renewActivityTimeout()` until the end hour.
- After the end hour, `sleepAfter` lets it stop.

The 30-minute test was not run, billing usage was not read, and whether `standard-3` is
refused was not tested in this run. The limits page lists `standard-3` (2 vCPU, 8 GiB) and
`standard-4` (4 vCPU, 12 GiB) with no request or approval step, and gives account limits of
4 vCPU, 12 GiB and 20 GB per instance
(https://developers.cloudflare.com/containers/platform-details/limits/, 2026-12-03). The
always-on and part-time cost tables are in [platform facts](platform-facts.md) section 1 and
section 7.

### Q5. Starting a job, and a deploy during a job

Not measured. From documentation:

- **Cron start:** a `scheduled` handler calls a Durable Object, which starts the container and
  waits for it to exit. Runs that overlap are not queued. The cron handler's wall clock is
  limited to 15 min
  (https://developers.cloudflare.com/containers/examples/cron/, 2026-12-03). A job longer than
  that should be started by the handler and left running: a container has no fixed maximum
  runtime, and it stays awake through `sleepAfter` and renewals (FAQ).
- **A deploy during a job:** the job's process gets SIGTERM and has up to 15 min before SIGKILL
  (rollouts page). A run longer than 15 min is cut off by a deploy unless it can resume.
  `rollout_active_grace_period` only protects instances younger than N seconds.
- `destroy()` stops the container at once, with no grace period (container-class page).

## Part 2, DuckDB inside a Worker (Ducklings)

### Package

| Item | Value | Kind |
|---|---|---|
| Package | `@ducklings/workers` 2.0.0, published Sun 10-25 03:06 PT | measured (npm) |
| DuckDB version | v2.0.0 (Makefile pin) | README: https://raw.githubusercontent.com/tobilg/ducklings/main/README.md |
| Licence | MIT | npm and GitHub |
| Maintenance | github.com/tobilg/ducklings: created Tue 01-06, last push Sun 10-25 04:22 PT, 3 contributors, 273 stars, 4 open issues (#15 asks for a 25 MB build without Asyncify, #13 for a working 2.0 starter example, #16 a type export bug). Releases about every 1 to 2 months up to 2.0.0; none for 7 weeks since | measured (`gh api`) |
| Limits | single-threaded; in-memory only; no extension loading; no JSON extension | README |
| Wasm | 51,988,513 bytes | measured |
| Bundle | 51,133 KiB uncompressed, 12,623 KiB gzip. Limit 64 MiB uncompressed; Worker startup time 119 to 141 ms at deploy | measured (`wrangler deploy`) |

### Test Worker

`spike-statbotics-ducklings`:

- **Engine:** one DuckDB instance per isolate, created on the first request.
- **Access to R2:** `CREATE SECRET (TYPE R2 …)` with R2 S3 credentials, stored as Worker
  secrets.
- **Queries:** `read_parquet('r2://spike-statbotics-parquet/parquet/<year>/matches.parquet')`.
- **Timing:** inside a Worker, `Date.now()` advances only on I/O, so the Worker's own timings
  leave out CPU work. The client wall time from the client machine and the CPU time from Workers
  analytics (GraphQL `workersInvocationsAdaptive`) are the figures to use.
- **Location:** all requests were served at **LAX**; the bucket is in WNAM.

### Measurements (Wed 12-16, 11:17 to 11:30 PT; client times from the client machine)

| Case | n | Median ms | p90 ms | p99 ms | Max ms | Notes |
|---|---|---|---|---|---|---|
| Cold first request after a deploy, 2026 lookup | 19 | 3,744 | 5,726 | — | 7,461 | min 3,282. 19 of 20 requests (two after each of 10 deploys) hit a new isolate |
| Warm 2026 one-row lookup by `key` | 50 | 351 | 1,943 | 3,425 | 3,579 | 1 of 50 cold. Isolate reused up to 24 times |
| Warm 2026 1,000-row page, 5 columns, random offset | 50 | 1,084 | 1,388 | 2,189 | 2,619 | about 98 KB of JSON |
| Warm 2026 bulk page, all 80 columns | 1 | — | — | — | — | **failed**: "Out of Memory Error: could not allocate block of size 256.0 KiB (102.3 MiB/102.3 MiB used)" |
| 2002 bulk page, all 80 columns (a 236 KB file) | 3 | 20,513 | — | — | 31,936 | 15.9 s, 20.5 s, 30.6 s; CPU 13 s and 25 s by analytics |
| All seasons, `count(*) GROUP BY year` | 1 | 9,365 | | | | succeeded |
| All seasons, one row by `key` | 1 | 3,397 | | | | succeeded |
| 2026 matches loaded into an in-memory table | 1 | 2,622 | | | | succeeded (the bulk page of it did not) |

CPU time from Workers analytics:

| Window | Requests | CPU p50 | CPU p90 | CPU p99 | Wall p99 | Subrequests per request |
|---|---|---|---|---|---|---|
| Warm loop (lookup and 5-column page), 11:21 to 11:23 PT | 98 | 414 ms | 885 ms | 1,583 ms | 9,215 ms | 2.2 |
| All-season and full-row cases, 11:23 to 11:24 PT | 4 | 293 ms | 24,849 ms | 24,849 ms | 30,288 ms | 7.5 |

Memory:

The isolate never reported exceeding 128 MB; every failure came from DuckDB's own cap of
about 102 MiB. A whole season's matches file fits when loaded into a table, and queries over
every season that read few columns (`count`, a lookup by `key`) work. Turning many columns into
JS objects is what fails or crawls, likely Ducklings' per-value reads through the Asyncify Wasm
boundary: 5 columns took about 0.4 s of CPU, 80 columns 13 to 25 s.

### Conclusion on B2

- **It cannot meet a 2 s p99.** Cold isolates take 3.3 to 7.5 s, and a lightly used Worker
  spreads requests over many isolates, so most requests after a quiet spell or a deploy are
  cold. A one-row lookup has a warm p99 of 3.4 s (each request range-reads the column chunk
  from R2; the files have a single row group). Full-width bulk pages run out of memory or take
  tens of seconds of CPU.
- **Fragile even with fixes:** the 102 MiB DuckDB cap inside 128 MB; CPU-bound result
  conversion billed per CPU-ms; a 51 MiB bundle near the 64 MiB limit; one maintainer's build,
  7 weeks since its last release; Parquet layout (row groups, sort order) becoming a latency
  contract; R2 round trips on every request.
- **Not tried:** smaller row groups; the proposed build without Asyncify. Arrow output was
  tried once and was slower (`queryArrow`, 32 s for the 2002 page).

## Test resources

The R2 bucket `spike-statbotics-parquet` (WNAM, Standard; 150 objects, 407.4 MB) and the
Worker `spike-statbotics-ducklings` were test resources, removed after the work.
