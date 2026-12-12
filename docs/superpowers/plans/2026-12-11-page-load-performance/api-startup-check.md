# API start-up check: the slow requests of Fri 12-11 20:41 PT

Read-only check of `statbotics-api`'s Cloud Run logs and settings. All times Pacific.

## What happened

The slow requests were the tail of a ten-minute stall, not a single slow start.

1. **Fri 12-11 20:30:00** the daily blob collection (`GET /v3/data/gc_blobs`) arrived at the
   one warm instance of `statbotics-api-00059-mhg`. Its handler is `async def` but calls the
   synchronous `gc_versioned_blobs` (list every `v2/` blob, delete the stale ones in Google's
   storage and in R2, then collect R2 team parts). It ran on the event loop and held it.
2. From 20:30:02 on, every request routed to that instance hung: the gate tick
   (`/v3/site/update_curr_year`, 725 s), the API reads (`/v3/matches`, `/v3/team_events`,
   `/docs`, 50 to 714 s). The last quick request was at 20:29:24. No log line from the
   gate, the live-copy sync or R2 appears between 20:30 and 20:41.
3. Cloud Run started a second instance only at **20:40:55**: an instance holding open
   requests counts as busy, and concurrency is 80, so it kept queueing on the stuck one.
4. **20:41:36** gunicorn declared `WORKER TIMEOUT` and killed the worker (SIGABRT); the
   collection answered 503 after 696 s. A fresh worker on the same instance imported the app
   in 3.6 s and drained the queue by 20:41:58. Cloud Run then stopped that instance
   (20:42:07) and started a third.
5. The two slow requests seen by the measurement: `/docs` at 20:41:52 took 13.2 s (waited
   for the queue to drain), and `/docs` at 20:42:12 took 12.3 s, waiting for the third
   instance, whose worker booted at 20:42:08 and finished importing at 20:42:24. Every
   request after that took 2 to 370 ms.

The Dockerfile sets a 1200 s gunicorn timeout, yet the kill comes after about 700 s every
night; why was not established.

## Not new: the collection has failed this way every night this week

| Night (20:30 PT) | Revision | Collection latency |
|---|---|---|
| Mon 12-07 | 00051 | 394 s |
| Tue 12-08 | 00051 | 16 s |
| Wed 12-09 | 00051 | 704 s, 503 |
| Thu 12-10 | 00051 | 685 s, 503 |
| Fri 12-11 | 00059 | 696 s, 503 |

Each night it is killed before it finishes, so stale blobs are never deleted and the next
night's listing is longer. Since Thu 12-10 23:52 (commit `76c0105`) it also deletes the R2
copies and collects R2 team parts, which adds work, but it was already failing before that.

## Start-up time by revision (worker boot to "Application startup complete")

Gunicorn's master listens before the worker imports the app, so Cloud Run's TCP start-up
probe passes in about 1 s and sends requests to an instance that cannot answer yet. The
import is the real start-up, and requests wait it out.

Before the build, Fri 12-11: 00052 34 s, 00053 33 s, 00054 118 s and 12 s, 00055 (serving
the morning) 36 s, 00056 69 s, 00057 42 s. After: 00058 13 s; 00059 26 s, then 51 s and
16 s in the stall. No sign the build slowed start-up. (Each deploy's rollout instance takes
8 to 14 minutes to report ready, probably because it gets no requests and so little CPU.)

Gate tick latency, Fri 12-11: median 3 to 5 ms on 00055 to 00057, about 0.36 s on 00058 and
00059: the live-copy sync's R2 reads on every tick, in the threadpool on 00059. The slowest
ticks outside the stall (10 to 51 s) are pipeline cycles, on every revision.

## Settings and instance starts

No minimum instances (scale to zero allowed), at most 2 instances, concurrency 80, 2 CPU,
8 GiB, start-up CPU boost on, request timeout 3600 s, one gunicorn worker. On Fri 12-11
instances started at each of the eight deploys (two per deploy), once at 04:54, and twice
in the stall. Otherwise the five-minute gate keeps one instance warm.

## What the build added on start-up or the loop

Nothing at import or start-up: the R2 client is built on first use; the copy record and
index are read only by the gate's sync and at publish. On 00059 the sync is off the loop,
but with 5 tries of a 20 s read a silent R2 can hold a thread and the pipeline lock for
about 2 minutes.

## Smallest fix

Make `gc_blobs_endpoint` a plain `def` (FastAPI runs it in the threadpool), as the comment
above the trailing endpoints already requires for long jobs. The event loop then keeps
serving and gunicorn's heartbeat keeps beating. Separately and smaller: an HTTP start-up
probe (or gunicorn `--preload`) would stop requests waiting on a new instance's import.
