# API latency lines

The mirror's server sends Sentry what is needed to answer, from Sentry alone, how fast it
answers and what slows it: a **slow-request line** for every request slower than a threshold,
a **latency summary line** per route family every five minutes, and a **loop-stall line**
whenever the thread that serves requests stops answering. The owner chose to send API latency
to Sentry on Tue 12-15, "so we have a single source of truth for the most important
information". Every figure below comes from Cloud Run's request log for Sun 11-15 10:28 to
Tue 12-15 10:39 PT (661,208 requests), analysed in
[the API latency report](../research/2026-12-15-api-latency/api-latency.md). All times are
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
  queue behind the requests before it (the 24-page burst) is inside the duration.
- A **stall** is the event loop held while the process runs: its heartbeat (below), due every
  half second, overdue by 0.1 s or more **while the watchdog thread was running on time**. The
  watchdog reads the heartbeat every 0.1 s and keeps its own heartbeat, the time of its previous
  reading. A step between two readings no longer than 0.2 s means the process ran through it,
  so the part of that step after the loop's beat was due, with no beat, is time the loop was
  held; a longer step means the watchdog did not run either, and nothing in it counts. The
  stall's length is the time the watchdog saw the loop held, never the bare gap between beats.
  This matters because of how production runs: Cloud Run gives the process CPU only while a
  request is in flight, so between requests the whole process is frozen, the loop and the
  watchdog alike, and the first request after an idle stretch finds a heartbeat minutes old.
  That gap is no stall, and that request waited nothing. While the loop is held, a request's
  bytes wait unread in the kernel, and how long each waited is not visible to the process. What
  is known is when the loop was last seen running (its last heartbeat, or the last request it
  read), when it ran again, and how long the watchdog saw it held. A request **read after a
  stall** is one the protocol first sees during a stall, or within 0.1 s after the stall ended
  (the few loop turns in which a connection accepted during the stall is set up; such a request
  is timed from its connection's set-up). It may have waited any part of the stall, from nothing
  to all of it, so its line records the upper bound: `waited_s`, the time from when the loop was
  last seen running to when the request was first seen, but no more than the time the watchdog
  saw the loop held (plus, after the stall's end, the turns since it), and a duration that
  includes it (`timed_from: stall`). The bound errs long: a request that arrived late in the
  stall, or within the 0.1 s after it, is counted as having waited the whole stall. Where no
  stamp exists (the test client) the clock starts when the middleware first sees the request
  (`timed_from: app`).
- **What stall detection can and cannot tell.** It tells a loop held by its own work (a
  synchronous read, a pipeline step on the loop, a slow request's Python code, which still lets
  the watchdog run between the interpreter's thread switches) from a process that was frozen
  (Cloud Run between requests, a `SIGSTOP`) or starved of CPU (both threads running rarely). It
  cannot see: a stall while the watchdog itself cannot run, such as a call that holds Python's
  interpreter lock without releasing it, or a freeze during a stall (that part is not counted,
  so such a stall is under-counted, never over-counted); the last moments of a stall between
  the watchdog's last reading and the loop's first beat (at most 0.1 s, so a stall's figure can
  be short by that much); and anything while no request is in flight, because under Cloud Run's
  request-only CPU the watchdog observes only while some request is being handled.
- **What the duration leaves out**: time before the request reaches the process (Cloud Run's
  front end, the network, an instance not yet listening), and a request the process never
  answers (a killed worker's queue). Cloud Run's request log remains the measure of what the
  client saw; the duration is the server's own figure, and with stalls counted as above it is
  the same figure for every cause the report found (a run holding the loop, a burst, a new
  instance loading its tables on its first request), within the stall bound's error.
- **In flight** are the requests the protocol has read and the server has not yet answered,
  counted from the read (or the connection's set-up, above), not from when the app starts on
  them, so requests queued behind each other count each other.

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
1.7 s (6 in flight)`; an answer other than 2xx adds its status (`(answered 500, 6 in flight)`); a
request read after a stall took `up to` its duration: `took up to 14.5 s, 14.0 s of it unread
behind a stall`. Tag `part: server`.

| Attribute | Meaning |
|---|---|
| `event` | `slow` |
| `route` | The route's template as FastAPI matched it (`/v3/team_year/{team}/{year}`); `unmatched` when none did |
| `family` | The route family (above) |
| `path` | The path with its query string, as received (`/v3/matches?year=2026&limit=1000&offset=12000`), at most 200 bytes of UTF-8. Query strings are kept (owner's decision of Tue 12-15); the public API takes no key in a query string |
| `method`, `status` | The method, one of `GET`, `HEAD`, `POST`, `PUT`, `DELETE`, `OPTIONS`, `PATCH`, `TRACE`, `CONNECT`, else `OTHER`; and the answer's status |
| `duration_s` | The duration, in seconds, three decimals, `waited_s` included |
| `waited_s` | For a request read after a stall, the upper bound of its unseen wait (Terms); 0 otherwise |
| `response_bytes` | The answer's body size, from what was sent |
| `front_door` | `primary` (api-statbotics.popcornpenguins.com), `legacy` (api-statbotics.iterativerefinement.com) or `direct` (the run.app address: Cloud Scheduler, Sentry's uptime monitor), read from the `CF-Worker` header that Cloudflare adds to a Worker's requests (its value is the Worker's zone: `popcornpenguins.com` or `iterativerefinement.com`); `cf_worker` keeps the header's value, at most 40 bytes. Believed, not yet seen: the first lines confirm it |
| `client` | The user agent, at most 80 bytes of UTF-8 |
| `instance` | The Cloud Run instance, its first 12 characters, read once at start from the metadata server; `revision` (`K_REVISION`) and `release` (`RELEASE_COMMIT`) |
| `instance_age_s`, `first_request` | Seconds since the server process started, and whether this was the first request it answered |
| `in_flight` | Requests in flight (Terms) when this one was read, not counting it |
| `pipeline_open` | The sources of the runs open in the process when the request arrived, comma-separated (`cycle-current,job-blob-collection`); empty when none |
| `pipeline_run` | Their run ids, the same eight hex characters as their run lines, so a slow line joins its run |
| `pipeline_open_s` | Seconds the oldest of them had been running when the request arrived |
| `loop_stall_s` | The longest time the event loop did not run within this request, from its heartbeat (below), 0 when none |
| `timed_from` | `read` when the duration starts at the protocol's read; `stall` when the request was read after a stall and the duration starts when the loop was last seen running before it (an upper bound); `app` when at the middleware (no stamp, or a pipelined request, whose bytes were read with the one before it) |

No value a caller sends can make a line longer: each is cut to its size in bytes of UTF-8 and the
method is from the list above. The largest slow-request line a caller can cause is about 1.1 KB
(a test builds it and holds it under 2 KB, `MAX_LINE_BYTES`).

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
| `count_5xx`, `count_4xx`, `count_429` | Answers by status class: `count_4xx` the client errors (429 among them), `count_5xx` the server errors (section [Client errors and server errors](#client-errors-and-server-errors)) |
| `p50_s`, `p90_s`, `p99_s` | Percentiles of the duration, from the histogram |
| `max_s` | The longest duration, exact |
| `read_after_stall`, `waited_max_s` | This line's requests read after a stall (their durations are upper bounds), and the longest `waited_s` among them |
| `stalled_s`, `stalls` | The instance's stalls that ended in the interval (each booked to the interval its end falls in, by the wall clock): the time the watchdog saw the loop held, for each stall of 0.1 s or more, summed, and how many; the same on each of the interval's lines (not to be summed across families) |
| `b_0_05`, `b_0_1`, `b_0_25`, `b_0_5`, `b_1`, `b_2`, `b_5`, `b_10`, `b_30`, `b_60`, `b_300`, `b_inf` | The histogram: requests with a duration up to 0.05 s, up to 0.1 s, … up to 300 s, and over |
| `instance`, `revision`, `release` | As on the slow-request line |
| `slow_lines_held`, `stall_pairs_held`, `sentry_drops` | Slow-request lines and stall pairs this process held back by their daily ceilings so far this UTC day, and the lines and reports it lost (`sentry.DROPS`) |

Message: `API latency: team_year, 412 requests in 5 min, median 0.15 s, 90% 0.42 s, max 1.9 s
(no run open)`; an interval with a stall says so, so a reader sees which figures hold upper
bounds: `(no run open; the loop stalled 14 s, 9 requests read after a stall: their times are
upper bounds)`.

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

## Client errors and server errors

A request is the client's error when it asks for something the mirror does not hold or asks
in a way the API does not take; it is the server's error when an exception leaves its route.
The two are kept apart so that Sentry holds only what the server must fix, while both stay
countable.

- **A client error answers 4xx with a short body naming what was wrong** (FastAPI's
  `{"detail": …}`), and sends nothing to Sentry and records nothing in the failure record. A
  season, event, match, team, team year or team event the mirror does not hold is 404 (`Year
  2021 not found`, `Match 2018iri_qm14 not found`); a `metric` that is no column of the table is
  400 (`metric comp_15_epa is not a column of team_years`, `main.refuse_invalid_metric`); a
  parameter of the wrong type or outside its values (a year past the current season, an `elim`
  other than `qual` or `elim` on the two filtered routes, an `offset` past 1,000,000,000, a
  `limit` below 1 or past 1,000, a `minutes` below -1) is FastAPI's 422, naming the parameter:
  every number a route takes in its query string is bounded in `src/api/query.py`, so no value
  reaches SQL to raise there; a path no route takes is 404.
- **A server error answers 500 and is a Sentry error**, through `main.report_route_error` and
  `sentry.route_error` (capped at `SENTRY_ERRORS_PER_DAY` a day per error type, top frame and
  route pattern per process, then a log line). Its fingerprint is `["api-request", <route pattern>, <error type>,
  <function that raised it>]`, so one cause on one route is one issue whatever the address
  asked (the function rather than its line, which moves between releases). Its title and tag
  `subject` name the route pattern (`API request failed: /v3/team_year/{team}/{year}`); its
  request keeps the address's path and query string, so the year and other parameters are in
  the event; it carries the release. A season the table index lists without the table asked
  (`TableMissing`) is a server error, never a 404: the writer failed.
- **Both are counted** in every summary line's `count_4xx` and `count_5xx`, and `make
  api-latency` prints each family's 4xx and 5xx shares, so a rise of either is seen.

## The loop-stall line

All API work runs on one thread of one process (the report explains why). When that thread
cannot run, every request waits unread; the requests read after it carry the stall as their
wait's upper bound (Terms), and the stall lines say when and where the thread was held. A
**watchdog** thread in the process checks, every 0.1 s, a timestamp that the serving thread's
event loop refreshes every half second, and keeps its own heartbeat (Terms, "stall").

- When the watchdog has seen the loop held for more than `API_STALL_S` (default `5` seconds)
  while requests are in flight, it sends one Sentry log line, level `warning`, event
  `stall-start`, with `stall` (an id the end line repeats), `stall_s` (how long it has seen the
  loop held), `in_flight`,
  `pipeline_open`, `pipeline_run`, `pipeline_open_s`, the instance attributes, and **the serving
  thread's current stack** (from `sys._current_frames()`, innermost frame first, at most
  40 frames, file and line and function only, no variables, scrubbed; `frames` counts them), each
  frame its own attribute, `stack_00` the innermost: Sentry's server-side data scrubber replaces a
  whole value containing a word such as `auth`, `secret` or `credentials` with `[Filtered]`, so a
  frame in `google/auth/…` costs that frame alone, not the stack, then
  flushes it at once. Sent while the stall lasts, it survives a worker that is killed at the end.
  Message: `Server stalled: its request thread has not run for 6 s while job-blob-collection was
  running (3 in flight)`.
- When the loop runs again, the watchdog sends `stall-end` with `stall`, `stall_s` (the time
  the watchdog saw the loop held, up to its last reading before the loop beat), the requests in flight
  then (`in_flight`) and the same instance attributes: `Server stall ended: its request thread did
  not run for 14 min (31 in flight)`.
- At most one stall pair per 60 s; further stalls in that minute are counted in the next start
  line's `stalls_folded`. At most `API_STALLS_PER_DAY` (default 100) pairs a UTC day per process;
  past it they are counted in `stall_pairs_held`, which every summary line carries.

The watchdog only reads: the heartbeat, the in-flight count, the open runs and the thread's
frames. It never calls into the event loop and never waits on anything the serving thread holds.
The heartbeat also gives each slow-request line its `loop_stall_s` (the loop keeps its latest 128
gaps of 0.1 s or more), each request read after a stall its `waited_s`, and each summary line its
`stalled_s` and `stalls`.

Why it belongs in this design: in the stall of Sat 12-13 20:30 to 20:44 the server answered no
request for 14 minutes, then gunicorn killed it; the server's own durations would show nothing,
because the waiting requests were never read before the kill. The stack names the call the thread
was in, which no log today shows.

The watchdog gets CPU only while a request is in flight, which is exactly when a stall matters,
and it observes only then: an idle stretch, in which Cloud Run freezes the whole process, is a
late step of the watchdog's own heartbeat and counts as nothing. If the stall is a thread
holding Python's interpreter lock without releasing it, the watchdog cannot run either, so that
time is indistinguishable from a frozen process and is not counted; such a stall is heard only
through Cloud Run's request log and the long durations of the requests already in flight.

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

**Why the evidence, taken from Cloud Run's request log, holds for the server's figure.** The 172
intervals came from three causes (the report): a run holding the event loop (100 of them had a
run open), a burst queued in the loop, and a new instance loading its tables on its first request.
The server's duration includes the second and the third as they are (the loop's queue and the
table load come after the read), and includes the first through the stall rule: every request
read after a stall carries the stall as its wait. It leaves out only time outside the process,
which the report did not find among the causes. Two differences remain, both in the same
direction: a request read after a stall is counted as having waited all of it (an upper bound),
and a request read within 0.1 s after a stall is counted as read after it. So in an interval with
a stall the server's 90th percentile is at or above what Cloud Run would show, and the note stands
at least as often as the 5.7 intervals a day measured, more in intervals with long stalls. That
errs towards being heard, which suits a leading indicator that sends no mail; the threshold stays
5 s with 10 requests. Before tuning it, compare a few weeks of notes with Cloud Run's count of
intervals over 5 s; meanwhile `make api-latency` prints, beside the percentiles, each family's
requests read after a stall and the period's stalled time, so a reader sees how much of a slow
figure is a stall's bound.

The note's title follows the existing rule: `API slow: 90% of requests took over 5 s in five
minutes (api)`, tag `part: server`. The sender thread records it after sending the interval's
lines (`failures.record_note`: one read and one conditional write of `failures/api.json`), so the
private bucket is never touched on the request path; the note is in `KINDS_NOTE`,
`NOTE_TITLES` and the kinds table of the no-fallbacks details.

**Server errors take no note.** Every 5xx the server answers comes from an exception in a
request, and each is already a Sentry error (one issue per route pattern and cause, past the
daily cap a log line), so a note on a sustained 5xx share would say again what Sentry says. A
rise of client errors is no fault of the server; it is visible in `make api-latency`'s 4xx
share.

## What it costs

Billed size per line, scaled from what Sentry billed for lines measured on Tue 12-15 (380 bytes
for a server test line with a few attributes, 470 bytes for a run line with 13 to 15, 1,120
bytes with 46: about 190 bytes plus 20 bytes per attribute):

| Line | Attributes | Size | Lines a day | A day | A month (30 days) | Share of 5 GB |
|---|---|---|---|---|---|---|
| Slow request, at 1 s | 24, plus the path and user agent | about 750 bytes | 649 (measured) | 0.49 MB | 15 MB | 0.29% |
| Summary, every 5 min | 36 | about 850 bytes | 970 measured, plus up to 288 for the failure check (the uptime monitor calls it every interval; it began on Tue 12-15) and up to 288 for the pipeline family (a tick every five minutes while events are within their dates, hourly otherwise): about 1,550 at most | 1.3 MB | 39 MB | 0.77% |
| Loop stall | 12, plus a stack of up to 40 frames | about 3,000 bytes | under 20 (about 6 stall episodes a day were measured) | under 0.06 MB | under 2 MB | under 0.04% |
| **All three** | | | | **about 1.8 MB** | **about 55 MB** | **about 1.1%** |

With the run lines (0.28%) the server then uses about 1.4% of the allowance. December is the
offseason: if event-season traffic is five times December's, the slow lines grow fivefold (the
summary lines grow only with families and instances), to about 2.5 MB a day, and all three
lines to about 3.8 MB a day, 2.3% of the month.

**The ceilings.** One process sends at most `API_LINES_PER_DAY` (default `5,000`) slow-request
lines in a UTC day; past it, it counts them in `slow_lines_held`, which every summary line
carries (the process's count for the day), and prints one line saying so. 5,000 is half again
the worst day measured (3,370 on Fri 11-20). No caller can make a slow line longer than about
1.1 KB (under 2 KB, tested), so the slow lines of a runaway are at most about 5.6 MB a day. Stall
pairs are bounded by the one-per-minute rule and by `API_STALLS_PER_DAY` (default 100 pairs, at
most about 3.4 KB a pair, 0.34 MB a day, against about 6 stall episodes a day measured). Summary
lines are bounded by construction: 15 families × 2 states × 288 intervals is 8,640 lines a day
per instance, about 7.3 MB at 850 bytes. Every line at its ceiling at once is about 13 MB a day
per instance, 8% of the month's 5 GB; with the run lines at theirs (4,500 lines, about 5 MB) about
18 MB a day, 11%. Two instances all day at every ceiling would double it; Cloud Run runs at most
two, and one in 99.5% of minutes.

## `make api-latency`

Prints, from Sentry, for a period (`HOURS=`, default the last 24 hours, as `make runs` takes it;
`DAYS=7` for a week), under two lines saying what the durations are: the server's, from when it
first saw each request to its answer's last byte, a stall counted in full for the requests read
after it (an upper bound), time before the process and requests never answered left out; and
that Cloud Run's request log remains the measure of what the client saw.

1. For each route family, and for all of the public API together: requests, median, 90th and
   99th percentile, maximum, 4xx share (client errors), 5xx share (server errors), 429 share
   and the requests read after a stall, from the
   summed buckets of the summary lines; then the same split by state (`open`, `none`); then the
   period's stalled time and stalls, each instance's interval counted once.
2. The twenty slowest requests from the slow-request lines: time (Pacific, with weekday and date),
   duration (`up to` with the stall's part when `waited_s` is not 0), status, path,
   `pipeline_open`, `in_flight`, `first_request`.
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
  The same holds for the `api-slow` note's record: a write of `failures/api.json` that still fails
  after its tries (`RecordUnwritable`) is printed with its traceback and counted in `sentry_drops`;
  that interval's note is lost, its summary lines are already sent, and the next slow interval
  records it again.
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

- **The exact wait of a request read after a stall.** The kernel's queue keeps no time the
  process can read; the line records the upper bound (Terms). Time before the request reaches
  the process is left out entirely; Cloud Run's request log keeps it.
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
- **A request read after a stall carries the stall as its wait** (`waited_s`, `timed_from:
  stall`), its duration includes it, and summary lines carry `stalled_s`, `stalls`,
  `read_after_stall` and `waited_max_s`; the approved text left that time to the stall lines
  alone, so a run-open interval's figures would have stood far under Cloud Run's.
- **`in_flight` counts from the protocol's read**, not from when the app starts the request.
- **A stall is the loop held while the watchdog runs** (Terms): the watchdog reads every 0.1 s,
  not every second, keeps its own heartbeat, and a stall's length, a request's `waited_s`, a
  summary's `stalled_s` and the stall lines' `stall_s` are the time it saw the loop held, so a
  process frozen between requests or starved is never a stall; the approved text counted any
  late heartbeat. A stall is booked to the summary interval it ended in.
- **Client errors and server errors are told apart** (section [Client errors and server
  errors](#client-errors-and-server-errors), Wed 12-16): the public and filtered routes no
  longer turn every exception into 500 with `{}` or `[]` and send nothing to Sentry (in the
  week to Wed 12-16 the 1,555 answers 500 of those routes were all requests for something
  absent), a route error's Sentry issue is fingerprinted by route pattern and cause, and `make
  api-latency` prints a 4xx share beside the 5xx share.
- **Caller-sent values are cut in bytes** (path 200, user agent 80, `CF-Worker` 40) and the
  method is from a fixed list; the approved text cut only the path and user agent, in
  characters.
