# API latency lines

The mirror's server sends Sentry what is needed to answer, from Sentry alone, how fast it
answers and what slows it: a **slow-request line** for every request slower than a threshold,
a **latency summary line** per route family every five minutes, and a **loop-stall line**
whenever the thread that serves requests stops answering. The owner chose to send API latency
to Sentry on Tue 12-15, "so we have a single source of truth for the most important
information". Every figure below comes from Cloud Run's request log for Sun 11-15 10:28 to
Tue 12-15 10:39 PT (661,208 requests), analysed in
[the API latency report](https://github.com/chondl/statbotics/blob/8bde989/docs/superpowers/research/2026-12-15-api-latency/api-latency.md). All times are
Pacific.

## Terms

- A **request** is any HTTP request the server answers that is not a pipeline run: the public
  API (`/v3/...`), the two filtered page routes, `/info`, the failure check, and everything
  else. Pipeline runs (the tick, the cycles, the daily jobs) already send
  [run lines](2026-12-15-pipeline-run-lines-design.md) and send none of these lines.
- A **route family** groups the public API by entity, singular and plural together:
  `team`, `teams`, `team_year`, `event`, `team_event`, `match`, `team_match`, `year` (the
  **public API** families); then `noteworthy`, `upcoming`, `info`, `failure_check`, `pipeline`
  (`/v3/data/...` but the failure check, and the tick's `/v3/site/update_curr_year`), `docs`
  (`/docs`, `/openapi.json`, `/redoc`, `/`) and `other` (no route matched, `/v3/`). Fifteen
  families, a fixed list in code (`api_lines.FAMILIES`). The pipeline's own requests, the
  failure check and `/info` are families of their own, so the scheduler's and the uptime
  monitor's calls never hide in the public API's figures. A pipeline request is counted in the
  summary and sends no slow-request line: its run lines already give its time.
- A request's **state** is `open` when a pipeline run was open in the same server process at the
  moment the request arrived, and `none` otherwise.
- The **duration** is measured by the server, from the moment its code first sees the request
  to the moment the answer's last byte is handed on. The first moment is when the HTTP protocol
  is handed the request's bytes: gunicorn runs the worker class `src.serving.Worker`, uvicorn's
  with a protocol that stamps each read, so the time a request then waits in the event loop's
  queue behind the requests before it (the 24-page burst) is inside the duration. Time a request
  spends unread in the socket's queue while the serving thread is held is outside it; the
  loop-stall line covers that time, and Cloud Run's request log keeps the full figure. Where no
  stamp exists (the test client) the clock starts when the middleware first sees the request,
  and the slow-request line says which (`timed_from`).

## The slow-request line

One Sentry log line, level `info`, for each request whose duration is at least the threshold.

### The threshold

**The setting `API_SLOW_S`, default `1.0` seconds**, read through the tunables of
`src/settings.py` once at the process's start and set on the service by every ship's roll from
the rig's `ship.env`, so it changes by a one-line change there and a ship, without a code change
(see [Settings](#settings)). It is meant to move: down to about 0.5 s once the server no longer stalls, so the lines
then show the remaining tail.

Why 1 second, from 30 days of requests (per day, all non-pipeline requests, 21,964 a day on
average):

| Slower than | Requests a day | Of which a run was open | Of which none | Share of all requests | Size a month at 750 bytes | Share of 5 GB |
|---|---|---|---|---|---|---|
| 0.25 s | 4,112 | 122 | 3,989 | 18.7% | 92 MB | 1.85% |
| 0.5 s | 1,780 | 91 | 1,689 | 8.1% | 40 MB | 0.80% |
| **1 s** | **649** | **72** | **577** | **3.0%** | **15 MB** | **0.29%** |
| 2 s | 295 | 61 | 234 | 1.3% | 6.6 MB | 0.13% |
| 5 s | 165 | 53 | 112 | 0.75% | 3.7 MB | 0.07% |
| 10 s | 123 | 45 | 78 | 0.56% | 2.8 MB | 0.06% |

- The healthy bulk sits below 1 s: with no run open, the public API's median is 0.141 s and its
  90th percentile 0.344 s; every route family's 90th percentile is under 1 s except the rare
  ones (`event` 3.8 s on 361 requests, `team` 2.5 s on 136).
- The one large family with a shoulder below 1 s is `team_year`: 1,221 of its 8,218 daily
  requests take 0.5 to 1 s with no run open. A threshold of 0.5 s would spend two thirds of its
  lines on that shoulder, which is ordinary work, not the problem.
- The problem population is above 1 s: requests delayed by a run (72 a day over 1 s against 91
  over 0.5 s, so 1 s keeps 79% of them), requests queued behind a burst from one client (a client
  sends 24 pages of `/v3/matches` at once and each answer waits for the ones before it: 17 to
  19 s), and requests reaching a new instance in its first seconds (25 to 53 s).
- The busiest day for slow requests, Fri 11-20, had 3,370 over 1 s; Mon 12-14 had 2,824.

### What the line says

Message, by the report rule: `Slow API answer: GET /v3/matches took 18.4 s while cycle-current
was running (23 in flight)`; without a run `Slow API answer: GET /v3/team_year/{team}/{year} took
1.7 s (6 in flight)`; an answer other than 2xx adds its status (`(answered 500, 6 in flight)`).
Tag `part: server`.

| Attribute | Meaning |
|---|---|
| `event` | `slow` |
| `route` | The route's template as FastAPI matched it (`/v3/team_year/{team}/{year}`); `unmatched` when none did |
| `family` | The route family (above) |
| `path` | The path with its query string, as received (`/v3/matches?year=2026&limit=1000&offset=12000`), at most 200 characters. Query strings are kept (owner's decision of Tue 12-15); the public API takes no key in a query string |
| `method`, `status` | The method and the answer's status |
| `duration_s` | The duration, in seconds, three decimals |
| `response_bytes` | The answer's body size, from what was sent |
| `front_door` | `primary` (api-statbotics.popcornpenguins.com), `legacy` (api-statbotics.iterativerefinement.com) or `direct` (the run.app address: Cloud Scheduler, Sentry's uptime monitor), read from the `CF-Worker` header that Cloudflare adds to a Worker's requests (its value is the Worker's zone: `popcornpenguins.com` or `iterativerefinement.com`); `cf_worker` keeps the header's value. Believed, not yet seen: the first lines confirm it |
| `client` | The user agent, at most 80 characters |
| `instance` | The Cloud Run instance, its first 12 characters, read once at start from the metadata server; `revision` (`K_REVISION`) and `release` (`RELEASE_COMMIT`) |
| `instance_age_s`, `first_request` | Seconds since the server process started, and whether this was the first request it answered |
| `in_flight` | Requests the process was answering when this one arrived (not counting it) |
| `pipeline_open` | The sources of the runs open in the process when the request arrived, comma-separated (`cycle-current,job-blob-collection`); empty when none |
| `pipeline_run` | Their run ids, the same eight hex characters as their run lines, so a slow line joins its run |
| `pipeline_open_s` | Seconds the oldest of them had been running when the request arrived |
| `loop_stall_s` | The longest time the event loop did not run within this request, from its heartbeat (below), 0 when none |
| `timed_from` | `read` when the duration starts at the protocol's read, `app` when at the middleware |

The process keeps a registry of open runs (source, run id, start), `src/failures/open_runs.py`,
written by `failures.run` as a run starts and ends; reading it costs a list copy. Everything else
is known inside the request without a call to anything. The line is built and sent on the
sender thread, never on the event loop.

## The latency summary line

One Sentry log line, level `info`, per instance, per route family and state that had at least one
request in the interval.

**The interval is five minutes** (`API_SUMMARY_S`, default `300`), aligned to the clock (00:00,
00:05, …). Five minutes matches the tick's period, resolves the episodes measured (a run lasts
10 s to 17 min; a stall 1 to 17 min), and keeps the count small: 970 summary lines a day were
measured as instance × family × state with a request in a five-minute interval.

| Attribute | Meaning |
|---|---|
| `event` | `summary` |
| `family`, `state` | The route family, `open` or `none` |
| `interval_start`, `interval_s` | The interval's start (UTC, ISO) and its length in seconds |
| `count` | Requests answered in the interval |
| `count_5xx`, `count_4xx`, `count_429` | Answers by status class |
| `p50_s`, `p90_s`, `p99_s` | Percentiles of the duration, from the histogram |
| `max_s` | The longest duration, exact |
| `b_0_05`, `b_0_1`, `b_0_25`, `b_0_5`, `b_1`, `b_2`, `b_5`, `b_10`, `b_30`, `b_60`, `b_300`, `b_inf` | The histogram: requests with a duration up to 0.05 s, up to 0.1 s, … up to 300 s, and over |
| `instance`, `revision`, `release` | As on the slow-request line |
| `slow_lines_held`, `stall_pairs_held`, `sentry_drops` | Slow-request lines and stall pairs this process held back by their daily ceilings so far this UTC day, and the lines and reports it lost (`sentry.DROPS`) |

Message: `API latency: team_year, 412 requests in 5 min, median 0.15 s, 90% 0.42 s, max 1.9 s
(no run open)`.

**Percentiles cost almost nothing.** Each request adds one to a bucket of a fixed histogram per
family and state, and updates the maximum. A percentile is read from the cumulative counts: the
bucket where the rank falls, interpolated linearly inside it. With the bounds above the error is
within the bucket's width; that is enough to tell 0.15 s from 0.35 s and 2 s from 140 s, which is
the question.

**Several instances sum.** Each instance sends its own lines; the buckets of every line of a
family and state over any period add up to that period's histogram, from which the median and
90th percentile of the whole period are read. That is how the owner's two figures come from
Sentry in one query: sum each `b_*` over `event:summary family:<f>` for the period (Sentry's Logs
page aggregates a numeric attribute with `sum`), then read the percentile from the totals. A
line's own `p50_s` and `p90_s` answer per instance and interval, and an average of them over
lines is not a percentile; `make api-latency` does the summing.

**When a line is sent.** A summary line leaves inside a request, because Cloud Run gives the
process CPU only while a request is in flight (the same reason run lines flush inside their run).
The first request to finish after an interval's end sends the closed interval's lines, off the
serving thread, waiting at most `RUN_FLUSH_S` (2 s) for Sentry. An instance that answers nothing
for a while sends nothing for that while; the next request closes the interval it falls in, and a
line's `interval_start` and `interval_s` say which time it covers, so an idle stretch is a gap,
not a zero. The request that closed the interval waits for its lines asynchronously, after its
answer has been handed on, so the event loop is never held. On a normal shutdown (SIGTERM, which
Cloud Run follows with 10 s of CPU) the process sends the open interval's lines, waiting at most
`RUN_FLUSH_S`. A process killed outright (out of memory, or gunicorn's worker timeout, which
killed the worker on six nights from Wed 12-09 to Mon 12-14) loses its open interval's counts (up
to five minutes of that instance's requests, seen afterwards as a short count or a gap), the
slow-request lines the SDK still held (it sends log lines in batches every few seconds; a summary
flush sends them at once) and the `stall-end` line; the `stall-start` line, flushed when it is
sent, still says what happened.

## The loop-stall line

All API work runs on one thread of one process (the report explains why). When that thread
cannot run, every request waits, and the server's own durations do not show the wait. A
**watchdog** thread in the process checks, every second, a timestamp that the serving thread's
event loop refreshes every half second.

- When the timestamp is older than `API_STALL_S` (default `5` seconds) while requests are in
  flight, the watchdog sends one Sentry log line, level `warning`, event `stall-start`, with
  `stall` (an id the end line repeats), `stall_s` (the stall's age), `in_flight`,
  `pipeline_open`, `pipeline_run`, `pipeline_open_s`, the instance attributes, and **the serving
  thread's current stack** (`stack`, from `sys._current_frames()`, innermost frame first, at most
  40 frames, file and line and function only, no variables, scrubbed; `frames` counts them), then
  flushes it at once. Sent while the stall lasts, it survives a worker that is killed at the end.
  Message: `Server stalled: its request thread has not run for 6 s while job-blob-collection was
  running (3 in flight)`.
- When the loop runs again, the watchdog sends `stall-end` with `stall`, `stall_s` (the time
  between the last heartbeat before the stall and the first after it), the requests in flight
  then (`in_flight`) and the same instance attributes: `Server stall ended: its request thread did
  not run for 14 min (31 in flight)`.
- At most one stall pair per 60 s; further stalls in that minute are counted in the next start
  line's `stalls_folded`. At most `API_STALLS_PER_DAY` (default 100) pairs a UTC day per process;
  past it they are counted in `stall_pairs_held`, which every summary line carries.

The watchdog only reads: the heartbeat, the in-flight count, the open runs and the thread's
frames. It never calls into the event loop and never waits on anything the serving thread holds.
The heartbeat also gives each slow-request line its `loop_stall_s`: the loop keeps its latest 128
gaps of 0.1 s or more.

Why it belongs in this design: in the stall of Sat 12-13 20:30 to 20:44 the server answered no
request for 14 minutes, then gunicorn killed it; the server's own durations would show nothing,
because the waiting requests were never read before the kill. The stack names the call the thread
was in, which no log today shows.

The watchdog gets CPU only while a request is in flight, which is exactly when a stall matters.
If the stall is a thread holding Python's interpreter lock without releasing it, the watchdog
runs late too, and the `stall-start` line arrives when it can, with the stall's age.

## The leading indicator `api-slow`

A **note** of kind `api-slow` joins the leading indicators of the run lines design (`run-slow`,
`memory-high`, `store-retrying`, `collection-backlog`): visible in the failure record (`/info`)
and in Sentry, never a failure, no mail, standing until it has not recurred for 7 days.

**Threshold: a five-minute interval in which the public API's 90th percentile, all families
together, is over 5 seconds, with at least 10 requests.** In 30 days, of 8,706 intervals with at
least 10 public API requests, 172 had a 90th percentile over 5 s (5.7 a day); 100 of them had a
run open. With no run open the interval's 90th percentile has a median of 0.28 s, a 90th
percentile of 0.67 s and a 99th of 3.7 s, so 5 s is above anything ordinary. The figure is
the summary's own and costs nothing more. It is recorded against the source `api`, a new entry in
`sources.json` with no schedule and no lateness, so the failure check never judges it late.

The note's title follows the existing rule: `API slow: 90% of requests took over 5 s in five
minutes (api)`, tag `part: server`. The sender thread records it after sending the interval's
lines (`failures.record_note`: one read and one conditional write of `failures/api.json`), so the
private bucket is never touched on the request path; the note is in `KINDS_NOTE`,
`NOTE_TITLES` and the kinds table of the no-fallbacks details.

## What it costs

Billed size per line, scaled from what Sentry billed for lines measured on Tue 12-15 (380 bytes
for a server test line with a few attributes, 470 bytes for a run line with 13 to 15, 1,120
bytes with 46: about 190 bytes plus 20 bytes per attribute):

| Line | Attributes | Size | Lines a day | A day | A month (30 days) | Share of 5 GB |
|---|---|---|---|---|---|---|
| Slow request, at 1 s | 23, plus the path and user agent | about 750 bytes | 649 (measured) | 0.49 MB | 15 MB | 0.29% |
| Summary, every 5 min | 32 | about 830 bytes | 970 measured, plus up to 288 for the failure check (the uptime monitor calls it every interval; it began on Tue 12-15) and up to 288 for the pipeline family (a tick every five minutes while events are within their dates, hourly otherwise): about 1,550 at most | 1.3 MB | 39 MB | 0.77% |
| Loop stall | 12, plus a stack of up to 40 frames | about 3,000 bytes | under 20 (about 6 stall episodes a day were measured) | under 0.06 MB | under 2 MB | under 0.04% |
| **All three** | | | | **about 1.8 MB** | **about 55 MB** | **about 1.1%** |

With the run lines (0.28%) the server then uses about 1.4% of the allowance. December is the
offseason: if event-season traffic is five times December's, the slow lines grow fivefold (the
summary lines grow only with families and instances), to about 2.5 MB a day, and all three
lines to about 3.8 MB a day, 2.3% of the month.

**The ceilings.** One process sends at most `API_LINES_PER_DAY` (default `5,000`) slow-request
lines in a UTC day; past it, it counts them in `slow_lines_held`, which every summary line
carries (the process's count for the day), and prints one line saying so. 5,000 is half again
the worst day measured (3,370 on Fri 11-20) and bounds a runaway at about 3.75 MB a day. Stall
pairs are bounded by the one-per-minute rule and by `API_STALLS_PER_DAY` (default 100 pairs, 0.6
MB a day at most, against about 6 stall episodes a day measured). Summary lines are bounded by
construction (families × 2 states × 288 intervals per instance). Every line at its ceiling at
once is about 5.6 MB a day, 3.4% of the month.

## `make api-latency`

Prints, from Sentry, for a period (`HOURS=`, default the last 24 hours, as `make runs` takes it;
`DAYS=7` for a week):

1. For each route family, and for all of the public API together: requests, median, 90th and
   99th percentile, maximum, 5xx share and 429 share, from the summed buckets of the summary lines;
   then the same split by state (`open`, `none`).
2. The twenty slowest requests from the slow-request lines: time (Pacific, with weekday and date),
   duration, status, path, `pipeline_open`, `in_flight`, `first_request`.
3. The stalls: start, length, `pipeline_open`, the top three frames of the stack.
4. Gaps: intervals with no summary line from any instance, so a missing interval is never
   mistaken for a quiet one.

It reads Sentry the way `make runs` does (`sentry_setup.py api-latency`) and prints a short
table, quiet when there is nothing to say. The first part is one query: `field=family`,
`field=state` and `sum(tags[b_1,number])` and the like over `event:summary`, the percentiles
read from the totals as the server reads them. That query form (numeric attributes as
`tags[name,number]`, sums grouped by the string fields, sorting by a numeric attribute, and
`cursor=0:N:0` for the interval pages the gaps read) is believed from Sentry's documentation and
its own pages, not yet tried on the real Sentry: the fake that tests it marks it so, and the
first run after the ship confirms or corrects it.

## What a line never does

- **It never changes or delays an answer** beyond the summary's flush (at most 2 s, on the one
  request that closes an interval, sent after that request's answer has been handed on, waited
  for without holding the event loop). Counting is a bucket increment under a lock held for
  microseconds; nothing on the request path reads a store, a file or the network. Lines are built
  and sent on the sender thread and the watchdog thread, through the server's log sender
  (`sentry.api_line`). Sentry down or hung changes no answer: a send that fails is counted, and
  the waits are bounded.
- **A line that cannot be counted, built or sent is printed and counted** in `sentry_drops`, as
  run lines are (F13.4); the request's answer is unchanged (`api_lines._safely`). Like the run
  lines' `_emit`, that is a designed degradation and takes its entry on the allowed-fallbacks list.
- **The instance is read once, off the request path**, from the metadata server in production
  (`local` elsewhere). An instance the metadata server does not name is `unread` on every line of
  the process and printed: a figure of the lines only, on the allowed-fallbacks list.
- **It holds no secret.** Every line is scrubbed as every report is (F13.3); no request header
  other than the user agent and `CF-Worker` is read, and no network address.

## Settings

Read once at the process's start through `src/settings.py` (tunables, each with its default),
and set on the service by every ship's roll from the rig's `ship.env`, so changing one is a
one-line change there and a ship. None is required: a revision starts with what production's
service holds today.

| Setting | Default | What it does |
|---|---|---|
| `API_SLOW_S` | `1.0` | A request this slow or slower sends a slow-request line |
| `API_SUMMARY_S` | `300` | The summary's interval, aligned to the clock |
| `API_STALL_S` | `5` | The event loop not running this long with requests in flight is a stall |
| `API_LINES_PER_DAY` | `5000` | Slow-request lines one process sends in a UTC day at most |
| `API_STALLS_PER_DAY` | `100` | Stall pairs one process sends in a UTC day at most |

## What it leaves out

- **Time before the server reads a request.** Cloud Run's request log keeps it; the loop-stall
  line says when it happened and why.
- **Requests the server never answers** (a killed worker's queue). Cloud Run logs them.
- **A line per request.** At 14,000 to 30,000 requests a day it would use 3% to 7% of the
  allowance in December and could pass a third of it in event season; the summary gives the same
  percentiles at a fixed cost.
- **Front door figures for requests under the threshold** beyond the summary's totals. The
  summary is not split by front door; a split would double its lines for a question that the slow
  lines answer where it matters.

## Differences from the approved design

The design as built differs from the version approved on Tue 12-15 in these points; the
sections above describe what was built.

- **The duration starts at the protocol's read.** gunicorn runs `src.serving.Worker`
  (uvicorn's worker with a protocol that stamps each read) in place of
  `uvicorn.workers.UvicornWorker`, so a request's wait in the event loop's queue is in its
  duration; the approved text started it when the app's code first saw the request.
- **`pipeline` is a family of its own**, counted in the summary and sending no slow-request
  line, so the scheduler's calls stay out of the public API's figures. That adds up to 288
  summary lines a day, and the failure check, which began after the measurement, up to 288
  more; the cost table counts both.
- **The slow-request line's message** follows the report rule (`Slow API answer: GET
  /v3/matches took 18.4 s while cycle-current was running (23 in flight)`) in place of
  `GET /v3/matches 200 in 18.4 s (...)`; it adds the attribute `timed_from`.
- **The stall lines have a daily ceiling**, `API_STALLS_PER_DAY` (100 pairs), and an id
  (`stall`) that pairs a start with its end; summary lines carry `stall_pairs_held` and
  `sentry_drops`.
- **`slow_lines_held`** is the process's count for the UTC day, as the run lines'
  `run_lines_held` is, not a count since the previous summary line.
- **`make api-latency` takes `HOURS=`** (as `make runs` does) or `DAYS=`, not `SINCE=`.
- **The roll sets the five settings from `ship.env`**: `python3 -m src.settings --list roll`
  now prints `SET_BY_ROLL` and `ROLL_TUNABLES`.
- **`/info` and the failure check read one more record**, `failures/api.json`, for the new
  source `api`.
