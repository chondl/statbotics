# How fast the mirror's server answers, and what slows it

Measured from Cloud Run's request log of the service `statbotics-api` for **Sun 11-15 10:28 to
Tue 12-15 10:39 PT**: 30 days, everything Cloud Run keeps (its log holds 30 days), 661,208
requests. Cloud Monitoring's metrics for the service cover the same days. All times are
Pacific. How the figures were drawn, and the queries, are in
[the details](api-latency-details.md); the logging the owner asked for is specified in
[the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md).

## The answer

- **Median 0.14 s, 90th percentile 0.35 s** for the public API (650,293 requests over the 30
  days). The 99th percentile is 3.2 s. No answer was a 429; 0.31% were 5xx.
- **Background work is the largest single cause of the long tail, but not the only one.** With
  no pipeline run open on the same instance, the public API's median is 0.14 s and its 90th
  percentile 0.34 s (644,558 requests). With a run open, the median is 0.30 s and the 90th
  percentile **140 s** (5,735 requests, 0.9% of all). Of the 3,598 public API requests that took
  over 10 s, 1,294 (36%) started while a run was open, 992 (28%) reached an instance in its
  first three minutes, and 1,312 (36%) had neither: they waited behind other requests.
- **The service is not short of CPU or memory; it is built so that it answers one request at a
  time.** Its two CPUs never ran above one CPU's worth in any minute of the 30 days, and memory
  stayed at a median of 16% of 8 GiB (87% at peak, during full rebuilds). But every API request
  runs on the single thread of a single server process, so a request waits for every request
  before it, and whatever stops that thread (a pipeline step, a burst from one client, a new
  instance loading its tables) stops every request. Adding CPU, memory or instances does not
  change that. The structure does.

The measurements that prompted the question fit this: the filtered Noteworthy answers of 30 to
75 s on Mon 12-07 and Tue 12-08 fell in a day and a half in which a full rebuild of the current
season ran 32 times, chained after trailing-season cycles; while a full rebuild ran, the public
API's median was 37 s.

## Latency by class of request

Whole period, every request, from Cloud Run's log (the server's own time plus any time the
request queued at the instance). "5xx" and "429" are shares of the class's requests.

| Class | Requests | Median | 90th | 99th | Max | 5xx | 429 |
|---|---|---|---|---|---|---|---|
| **Public API, all** | 650,293 | 0.141 s | 0.354 s | 3.15 s | 3,601 s | 0.31% | 0 |
| `/v3/match(es)` | 268,197 | 0.170 s | 0.274 s | 3.80 s | 3,601 s | 0.02% | 0 |
| `/v3/team_year(s)` | 248,060 | 0.149 s | 0.760 s | 2.14 s | 772 s | 0.77% | 0 |
| `/v3/team_event(s)` | 132,767 | 0.030 s | 0.123 s | 4.48 s | 1,029 s | 0.01% | 0 |
| `/v3/event(s)` | 373 | 0.078 s | 3.81 s | 24.0 s | 256 s | 0.80% | 0 |
| `/v3/team_match(es)` | 344 | 0.003 s | 0.006 s | 0.12 s | 1.5 s | 0 | 0 |
| `/v3/team` | 261 | 0.020 s | 1.26 s | 11.3 s | 13.6 s | 0 | 0 |
| `/v3/year(s)` | 259 | 0.031 s | 0.196 s | 165 s | 216 s | 20.1% | 0 |
| `/v3/teams` | 32 | 0.023 s | 0.086 s | 0.39 s | 0.5 s | 0 | 0 |
| Filtered Noteworthy | 182 | 1.67 s | 2.34 s | 4.24 s | 30.3 s | 0 | 0 |
| Filtered Upcoming Matches | 16 | 0.104 s | 0.369 s | 25.6 s | 30.1 s | 0 | 0 |
| `/info` | 407 | 0.854 s | 2.21 s | 367 s | 488 s | 0 | 0 |
| Failure check (`/v3/data/failures`, from Tue 12-15 01:19) | 116 | 1.27 s | 1.45 s | 3.20 s | 18.6 s | 0.86% | 0 |
| `/v3/site` page routes (retired Thu 12-10) | 6,941 | 0.440 s | 0.772 s | 3.23 s | 253 s | 0.39% | 0 |
| Static and other (`/docs`, `/`, …) | 1,089 | 0.003 s | 0.033 s | 82 s | 942 s | 0 | 0 |

- `/v3/year(s)`'s 5xx share is a few dozen answers; most of the API's 5xx are `/v3/team_year`
  answers of Fri 11-20 evening (1,363 that day). They are errors, not slowness, and are not
  examined here.
- The maxima of about 3,600 s are Cloud Run's request limit (`timeout 3600`), reached by a
  `/v3/matches` request held from Mon 12-14 11:10 (answered 502) and by the blob collection run
  of Tue 12-15 02:43.

**By front door.** Cloud Run's log cannot tell the two API addresses apart: both reach the
service through a Cloudflare Worker that rewrites the host to the run.app address, so every
API request arrives from a Cloudflare network address with the same host. The slow-request
line in the design reads the header Cloudflare adds to a Worker's requests to make this split.

### The pipeline's own requests

Every pipeline run is itself a request to the service (Cloud Scheduler calls the tick and the
daily jobs; the tick and the cycles call the service's own address for each cycle it starts),
so the request log gives each run's start and length.

| Source | Runs | Median | 90th | Max | Not answered 200 |
|---|---|---|---|---|---|
| Tick | 1,848 | 0.51 s | 8.5 s | 1,045 s | 2 |
| Current-season cycle, partial | 65 | 15 s | 26 s | 172 s | 0 |
| Current-season cycle, full | 42 | 87 s | 216 s | 503 s | 0 |
| Trailing-season cycle | 54 | 189 s | 238 s | 588 s | 0 |
| Blob collection | 33 | 150 s | 808 s | 3,600 s | 8 (six 503s, the worker killed; one 504, Cloud Run's limit; one 405) |
| TBA sweep | 32 | 20 s | 398 s | 573 s | 1 |
| Team refresh | 32 | 30 s | 38 s | 47 s | 1 |
| Icon update | 9 | 124 s | 199 s | 207 s | 1 |

## Correlation with background work

A request counts as **run open** when a pipeline request was in progress on the same instance
at the moment it arrived.

**Public API by run state**

| Route family | Run open: requests | median | 90th | No run: requests | median | 90th |
|---|---|---|---|---|---|---|
| All public API | 5,735 | 0.296 s | 140 s | 644,558 | 0.141 s | 0.344 s |
| `/v3/match(es)` | 2,568 | 0.367 s | 188 s | 265,629 | 0.169 s | 0.271 s |
| `/v3/team_event(s)` | 1,564 | 0.213 s | 140 s | 131,203 | 0.030 s | 0.119 s |
| `/v3/team_year(s)` | 1,443 | 0.235 s | 53.9 s | 246,617 | 0.149 s | 0.755 s |
| Filtered page routes | 12 | 2.40 s | 2.97 s | 186 | 1.63 s | 2.14 s |
| `/info` | 308 | 0.878 s | 2.63 s | 99 | 0.242 s | 1.14 s |

The other families had too few requests with a run open to say anything (under 130 each).

**Which run matters.** Public API and filtered requests by the run that was open (a request
counts under every run open at once):

| Run open on the instance | Requests | Median | 90th | 99th |
|---|---|---|---|---|
| None | 644,744 | 0.141 s | 0.345 s | 2.18 s |
| Trailing-season cycle | 2,032 | 0.243 s | 1.38 s | 4.38 s |
| Icon update | 439 | 0.174 s | 0.377 s | 0.82 s |
| Tick, 30 s or shorter | 524 | 1.42 s | 7.81 s | 11.5 s |
| Team refresh | 183 | 0.873 s | 27.5 s | 40.1 s |
| Current-season cycle, partial | 125 | 14.9 s | 74.7 s | 151 s |
| Current-season cycle, full | 522 | 36.8 s | 187 s | 447 s |
| TBA sweep | 346 | 175 s | 378 s | 538 s |
| Blob collection | 1,537 | 0.227 s | 382 s | 853 s |
| A run open on another instance only | 287 | 0.138 s | 23.5 s | 48.6 s |

The trailing cycle and the icon update barely touch the API. The full current-season cycle,
the TBA sweep and the blob collection stop it. The blob collection's median is low because on
most nights before Wed 12-09 it finished in two or three minutes and most of its requests came
after the API had recovered; from Wed 12-09 on it stopped the API every night (below).

### The worst episodes

Episodes are runs of public API requests over 10 s with gaps under ten minutes. The worst, by
the 90th percentile of a minute's requests:

| When | Worst minute's 90th | What was running | What happened |
|---|---|---|---|
| Wed 12-09 to Mon 12-14, every night 20:30 to about 20:45 | 641 to 1,031 s | The blob collection (20:30) and the tick started beside it | The server answered no request for 11 to 17 minutes. The blob collection's listing had grown to 143,368 objects (its last finished run, Tue 12-08, deleted 4 of them), and from Wed 12-09 it never finished: each night gunicorn killed the stalled worker (`WORKER TIMEOUT`, six nights, 20:41 to 20:47) and the run answered 503 after 685 to 1,013 s. CPU stayed near idle (the minute's 99th percentile 0.04 to 0.24 of the two CPUs). The ticks of 579 to 1,045 s were stuck in the same stall, not slow on their own. The run by hand on Tue 12-15 02:43, which deleted 76,702 objects in 65 minutes, did not stop the API: the failure check answered in about 1 s throughout |
| Sat 12-13 20:30 to 20:44, as an example | 802 s | Blob collection | Every request that arrived after 20:30:41 was answered at 20:44:31, ten seconds after a new worker started: the requests had waited unread at the instance while the worker was stalled |
| Most nights, 21:30 to about 21:38 | 300 to 553 s | The TBA sweep (21:30) | The API stalled for as long as the sweep reprocessed a past season, 135 to 573 s. CPU mostly idle, memory up to 77% |
| Mon 12-07 01:00 to Tue 12-08 07:05 | 52 to 162 s | 32 full current-season cycles, each chained after a trailing cycle | Each full cycle (69 to 215 s) stopped the API for its length: CPU at half of the two CPUs (one CPU's worth, saturated), memory up to 87%. These are the 30 to 75 s Noteworthy answers |
| Fri 12-11 02:24 to 03:02 | 439 to 470 s | Full current-season cycles of 479 and 503 s during a release | Same mechanism, longer cycles |
| Mon 12-14 04:48 to 14:47, Tue 12-15 03:59 to 10:33 | 15 to 54 s | Nothing | One client sends 24 pages of `/v3/matches?year=2026&limit=1000` at once, about every 35 s. The server answers them one after another; each takes about 0.75 s, so the last waits about 18 s and every other client's request waits behind them |
| Fri 11-20 16:54 to 18:26 and 14 similar | 28 to 46 s | Nothing; a second instance starting | Cloud Run started a second instance and sent it up to 80 waiting requests (the service's concurrency setting); its first answers took 25 to 53 s |

**What the slow answers coincide with.** From Cloud Monitoring, per minute:

- **CPU saturation: only during full cycles, and only of one CPU.** The highest per-minute 99th
  percentile of CPU use in 30 days was 0.58 of the two CPUs; during full cycles it sat at 0.45
  to 0.51, one CPU's worth. Python runs one thread at a time, so a busy pipeline thread starves
  the thread that serves requests while the second CPU idles. During the blob collection and
  sweep stalls CPU was near idle: the serving thread was waiting on something, not computing.
  Which call it waited in is not visible in any log; the loop-stall line of the design records
  the serving thread's stack at the moment of a stall to find it.
- **Memory pressure: no.** Peaks of 76% to 87% during full cycles and sweeps, no kill for memory
  in the 30 days, and the stalls with idle CPU had memory at 14% to 45%.
- **Cold starts: yes, as their own cause.** Cloud Run started an instance 108 times in the 30
  days (16 for a deploy, 92 by its scaling), and 84 instances served requests. The first request of each new instance
  took a median of 37.6 s (90th percentile 48 s), because the instance loads every Parquet table
  from Google's storage on its first request; Cloud Run's start-up check passes before that, so
  requests are routed to it and wait.
- **A second instance starting: yes, as a symptom.** Exactly one instance was active in 99.5% of
  minutes. A second one starts when requests pile up behind a stalled instance; it then adds its
  own 25 to 53 s start.
- **Requests queued behind a busy worker: yes, always.** Requests that took over 2 s found a
  median of 18 other requests in progress on their instance when they arrived (90th percentile
  211); requests of 2 s or less found a median of 0.

## Is the service sized right?

**What an API request does.** Each request reads the tables through DuckDB, over Parquet files
that the server copies from Google's storage to the instance's local disk (which on Cloud Run is
memory). Every 30 seconds a request checks the table index's version in Google's storage; when
the index changed it copies the changed files before answering. Then it turns the rows into
Python objects and the answer. The public API's routes are written as asynchronous handlers but
call these reads directly, so every read runs on the one event-loop thread of the one gunicorn
worker (`-w 1`). The service's concurrency of 80 lets 80 requests into the instance; they are
answered one at a time. The in-process response cache keeps 8 entries per route, too few for the
variety of team numbers and events asked.

**Configuration** (read on Tue 12-15 with `gcloud run services describe`): 2 vCPU, 8 GiB,
concurrency 80, minimum 0 and maximum 2 instances, CPU allocated only during requests
(request-based billing), start-up CPU boost on, request timeout 3,600 s, one gunicorn worker
with uvicorn (no thread setting), gunicorn worker timeout 1,200 s. The 8 GiB is set by the full
current-season cycle, which ran out of memory at 2 and at 4 GiB.

**The binding constraint is the one serving thread, shared with the pipeline.** CPU and memory
are more than the API uses: the API alone would fit in a fraction of one CPU and a few GiB. The
size of the service is set by the pipeline, and the pipeline running in the same process is what
stops the API: directly, by holding Python's interpreter lock during a full cycle, and in ways
not yet identified during the blob collection and the sweep. The data layer adds two stalls of
its own: the first request of a new instance waits for all tables to load, and a request after a
publish waits for the changed tables to copy.

**Cost today.** Over the 30 days the service was billed for 349,197 vCPU-seconds of allocated
CPU, which means about 174,600 instance-seconds of 8 GiB. At Cloud Run's list prices for
us-central1 (request-based: $0.000024 per vCPU-second, $0.0000025 per GiB-second, $0.40 per
million requests; read from the pricing page on Tue 12-15) that is about $12 a month, or about
$7 after the monthly free allowance (180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million
requests) if nothing else in the billing account uses it.

### The options

Each option is independent unless it says otherwise. Figures are list prices; costs are the
change from today.

| Option | What changes | What a user sees | Cost |
|---|---|---|---|
| **Run API reads off the event loop** (the routes as plain handlers, or each read handed to a thread) | DuckDB's reads run in parallel across threads and release the interpreter lock while they run; a burst of 24 pages no longer queues one by one | Burst waits of 15 to 20 s fall to about the time of the slowest page; stalls caused by the pipeline remain | None; a code change |
| **Load the tables before the instance takes requests** (at start-up, under the start-up check's 240 s) and **copy changed tables off the request path** | No request waits for a new instance or for a publish's copy | The 25 to 53 s first answers of new instances disappear | None; a code change. A new instance takes its 30 to 40 s before serving instead of during |
| **Run the pipeline in its own Cloud Run service** (same image; Cloud Scheduler and the server's own calls go to it), the API service then smaller with several workers | Nothing the pipeline does can stop the API: no shared interpreter lock, no shared worker to be killed | The run-open tail (90th percentile 140 s) goes; the nightly 11 to 17 minute freezes go | About the same as today: the pipeline service is billed only while runs last (an estimated quarter of today's billed time, at 2 vCPU and 8 GiB, about $3 a month); the API service at 1 vCPU and 4 GiB about $4 to $5 a month for today's traffic. Memory the API needs with several workers is not yet measured |
| Run the pipeline as Cloud Run jobs instead of a service | As above, but each run starts a job | As above | Similar. Each run pays a 30 to 40 s start, which suits the daily jobs and not a five-minute tick |
| More CPU (4 vCPU) | Nothing for the API: it never used more than one CPU | No change in the stalls | About +$8 a month |
| More gunicorn workers in today's service | Requests answered in parallel by several processes | Bursts and some stalls shorten | None in money, but not safe as the service is: each worker could run the pipeline (the pipeline lock is per process), and two full cycles at once need over 8 GiB |
| Minimum instances 1 | Keeps one instance warm | Almost nothing: one instance was already up in 99.5% of minutes; the cold starts measured were second instances started by scaling | About $65 a month if the instance were idle all month (2 vCPU and 8 GiB at the idle rate of $0.0000025 each per second); in practice less, as it is rarely idle |
| Cache API answers at Cloudflare for a minute | Repeated identical requests (the 24-page burst repeats every 35 s; another client polls the same event every 15 s) never reach the server | Fewer queued requests | A change to the two Workers; Cloudflare's cache costs nothing here |
| Nothing | | Nightly freezes of the API continue while the blob collection's backlog lasts; event season brings full cycles every few minutes, each stopping the API for 70 to 500 s | None |

**Recommendation: run the pipeline in its own service, and make the two code changes to the
API (reads off the event loop, tables loaded before serving).** The pipeline is what stops the
API for minutes, and only separating it guarantees that nothing it does (including the stalls
whose call is not yet known) reaches the API; the code changes remove the other two causes,
queueing and cold starts, at no cost. More CPU, more memory or a warm instance would cost money
and leave every one of the three causes in place.

## Logging to identify slow requests

**Today.** Cloud Run's request log holds every request's latency, status, path, user agent and
instance for 30 days: it is what this report rests on. Sentry receives no line per request; the
run lines (shipped Tue 12-15) give every pipeline run's start, finish and duration. Cloudflare's
export of the proxy Worker's log reaches Sentry with one line per request through the
popcornpenguins.com address only, and carries no latency figure that has been checked.

**Decided (Tue 12-15): API latency goes to Sentry.** The specification, with the threshold and
every figure justified from these measurements, is
[the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md). In short: a
slow-request line for each request over `API_SLOW_S` (1 s, about 650 lines a day), a summary
line per route family and run state every five minutes with a histogram from which the median
and 90th percentile of any period are read, a loop-stall line with the serving thread's stack,
and a leading-indicator note `api-slow` (a five-minute 90th percentile over 5 s). Together about
1.3 MB a day, about 0.8% of Sentry's 5 GB a month, bounded by a ceiling of 5,000 slow lines a
day per process.

## What is not known

- **Which call the serving thread waits in during the blob collection and sweep stalls.** CPU
  was idle, so it was waiting, not computing; no log shows where. The loop-stall line answers
  it the first night after it ships.
- **Event-season load.** December is the offseason; daily requests ranged from 12,691 to
  30,953. Full cycles run far more often when events are played.
- **The split by front door**, which Cloud Run's log cannot give.
- **Time a client waited at Cloudflare** before its request reached Cloud Run. Cloud Run's
  figure starts when the request arrives at the service.
- **Memory the API needs on its own**, with several workers: needed to size the API service if
  the pipeline moves out.
- The per-minute CPU and memory figures are Cloud Monitoring's 99th percentile across the
  instance's samples; a stall shorter than a minute is not resolved by them.
