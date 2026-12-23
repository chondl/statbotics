# The API at most five minutes behind The Blue Alliance: working detail

Written Tue 2026-12-22, beside [the findings page](2026-12-22-api-five-minutes-behind.md),
sectioned like it. Times are Pacific; every clock time without a date is Tue 2026-12-22.
Nothing here changed code, shipped anything or touched the running rehearsal: every
record below was read.

## Sources read

- The rehearsal's observations, copied read-only from the inputs bucket's run folder
  `runs/2026-03-21-20261222T2133Z/` (`run.json`, `ticks/`, `publishes/`, `scores/`,
  `requests/`), as they stood at 17:03 (tick files up to the 17:00 tick).
- The rehearsal pipeline's log lines in its Sentry project `statbotics-matchday`, 11:30 to
  17:15 (10,142 lines: 63 tick runs, 30 cycle runs, one fill job; the rest the rehearsal
  Worker's latency and limits lines).
- The rehearsal pipeline's own output in Google's request and text logs (service
  `statbotics-matchday`): each cycle's step lines (`2026 TBA … 0:00:48`), its `ROW STORE`
  lines, and the request log of every tick and self-call.
- `make matchday-report RUN=2026-03-21-20261222T2133Z` at about 17:00, read-only.
- The service settings of `statbotics-matchday` and `statbotics-api`
  (`gcloud run services describe`).
- The code at `cph-staging` `76234209` (the rehearsal's release): `backend/src/data/router.py`
  (the tick, `_pay_live_debts_after_cycles`), `backend/src/row_store/send.py` (`_pay_live`,
  `_tables_for`), `backend/src/db_duckdb/main.py` (`snapshot`), `api-worker/src/cache.ts`,
  `backend/src/db/models/match.py` (`to_dict`).
- The Blue Alliance's webhook documentation (`thebluealliance.com/apidocs/webhooks`) and its
  API description (`/swagger/api_v3.json`), fetched at about 17:15; two of its API answers'
  headers, asked with the mirror's key at about 17:15.
- Cloud Run's and Cloudflare Containers' price pages, read at about 17:15.

## The run being read

Started by another session; still running when read. `run.json`: release `76234209`, the
day Sat 2026-03-21 from 05:10 to 20:49 at the stand-in's clock; the plan's wall start
13:33. The clock runs at three times real pace until the rehearsal's 11:00 (wall 15:29),
at real pace from 11:00 to 15:00 (wall 15:29 to 19:29), then at three times again (to
about 21:27). The clump hour (scores held back and released every 15 minutes) is wall
16:29 to 17:29; the slow hour (the stand-in answering slowly) wall 17:29 to 18:29, not
yet reached when read. Before the plan began, the pipeline ran its starting data: a full
cycle at 12:02 (532 s, 18,114 rows owed after it), a cycle at 12:25 that failed on owed
rows, payments of 11 and 9 minutes, and a fill job 12:39 to 13:03.

## The tick of 14:35

From the pipeline's step lines and run lines:

| Wall time | What happened |
|---|---|
| 14:00:00 | Tick: one probe, one change, cycle started (6.3 s) |
| 14:00:08 to 14:00:59 | Ask TBA, 48.2 s (23 answers of 200, 101 of 304) |
| 14:00:59 to 14:01:10 | Averages and wins 0.4 s; recompute (EPA) 10.6 s |
| 14:01:10 to 14:02:59 | Write the prepared files, 109.0 s: 3,542 written; live copies 48 |
| 14:02:59 to 14:03:09 | Home files 1.2 s, record files 5.4 s, events order 0.2 s, snapshot 3.0 s |
| 14:03:09 to 14:03:40 | Sending step, 31.8 s: planning 1.86 s, 562 rows built, 62 sent, then `POST /publish/32/rows: not answered (ConnectionError); the send's budget is spent` |
| 14:03:44 | Cycle ends `failed` (`row-store-failed`, team seasons): 4,890 rows owed. Publish 32 opened, never committed |
| 14:03:44 | The tick's payment begins, in a tick run of its own: `ROW STORE paying what is owed: 2026` |
| 14:05 to 14:35 | Seven ticks answer `pipeline-busy` in 0.04 to 0.27 s; the payment's run reports 0 probes, its read still under way |
| 14:35:00.096 | `paying what is owed stopped at 2026: its read spent the budget of 30 s`; `row_store_owed_read_s` 1,875.2 |
| 14:35:51 | The payment's run ends `failed` after 1,923 s: `row-store-owed row_store/2026/changed`, 4,890 rows owed for 0.53 h (bound 0.25 h); note `run-slow` |
| 14:40:00 | Tick: probe, change, cycle started |
| 14:43:16 | Cycle ends ok after 188 s: 12,822 rows sent in 25.4 s, owed 0. Publish 33 committed at 14:43:09 |

**The rows call that failed.** The sending step's client tries a call three times with a
10 s time-out (`client.TRIES`, `ROW_STORE_TIMEOUT_S`), each bounded by what is left of the
budget. The rehearsal Worker logged no line for publish 32's rows call (it logs every
request of 1 s or more, and logged such lines for publish 27's), so whether the call
reached Cloudflare is not known; why the connection failed is not known.

**The read that took 31 minutes.** `_pay_live` reads the season's five tables
(`_tables_for`: `duck.snapshot`, then building the objects and the Arrow tables) before it
looks at the budget again; the code says a read "cannot be cut short once begun". The read
made 9 storage calls in all, so it was not waiting on downloads. It ran in
`_pay_live_debts_after_cycles`, a background task of the 14:00 tick's request, which
FastAPI runs after the request has been answered. The service runs with
`run.googleapis.com/cpu-throttling: true` (production's service carries no such setting,
which on Cloud Run means the same: CPU only while a request is open). Evidence that the
read ran starved of CPU:

- It took 1,875 s; the same read takes about 2 s on an aarch64 Linux machine and took 5 to
  9 s in production on Thu 2026-12-17.
- It ended 51 ms after the 14:35 tick's request arrived (14:35:00.045).
- The starting data's payments, while a request came every minute, took 11.3 and 8.9
  minutes; the ones while a request came every five minutes took 31.3 and 27.9 minutes.
- The cycle itself, running inside its own open self-call, read and built normally.

Production's server today answers about 0.65 million API requests a month, so a request is
open most of the time and a payment there gets CPU. From the cutover the API Worker answers
those clients and the server sees only ticks and its own self-calls, as the rehearsal's
pipeline does: the rehearsal is faithful to production after the cutover.

**The second occurrence.** The cycle that ended 16:28:58 stopped at team seasons after
15.1 s of its 30 s budget (`the budget of 30 s stopped the publish at team_years; 4782 rows
owed`; why it stopped at half the budget was not examined). Its payment read from 16:28:58
to 16:56:54 (27.9 minutes), six ticks answered `pipeline-busy` (16:30 to 16:55), the
payment's run failed `row-store-owed` at 16:58, and the cycle of 17:00 sent 12,794 rows in
26.2 s. This fell in the clump hour, so its scores were late twice over.

**The report's reading.** `make matchday-report` at about 17:00 printed for rule 1 that the
cycles each tick started have "no finish line", while Sentry holds 30 cycle finish lines
in the run's period; its owed-rows figure printed 0 cycles leaving owed rows, against two
in the run lines. Why the report misses them was not examined; the report's other figures
(rule 3's distribution) agree with the observations read directly.

## The run so far: figures

**Cycles** from the plan's start to 17:06 (28 cycles, of which the first 12 at three times
real pace):

| | Median | 90% | Longest |
|---|---|---|---|
| Whole cycle, s | 206 | 250 | 268 |
| Ask TBA (the stand-in), s | 48.4 | 51.8 | 69.7 |
| Recompute (EPA), s | 9.6 | 11.7 | 14.3 |
| Write the prepared files, s | 105.4 | 147.8 | 164.1 |
| Home, record and events order files, s | 8.3 | 12.0 | 14.3 |
| Snapshot, s | 2.7 | 3.4 | 25.2 |
| Sending step, s | 15.7 | 25.4 | 31.8 |
| Rows sent a publish | 4,574 | 7,629 | 12,822 |
| Planning before the first call, s | 1.54 | | 3.45 |

The other steps (averages, wins, live copies, persisting TBA's cache, the time between
steps) make up about 16 s of a median cycle. Real-pace cycles alone (15:30 to 17:03):
median 205 s, longest 250 s. No cycle ran over 300 s, so no tick skipped behind a cycle;
13 of the 42 ticks from 13:35 to 17:00 answered `pipeline-busy`, all behind the two long
payments. Owed rows
were 0 except 14:03:44 to 14:43:16 (4,890) and 16:28:58 to 17:03:23 (4,782). The send's
rate after the first failure: 12,822 rows in 25.4 s, planning and building included, about
2.0 ms a row. Peak memory rose from 4.8 GB to 6.4 GB of 8 GiB over the run, with the note
`memory-high` from 16:28.

**From a score at the stand-in to the API.** The rehearsal's watcher asks the rehearsal
Worker for each new score every 15 s, for 30 minutes. Of 732 scores watched, 625 were seen;
107 were not seen within the 30 minutes (71 appearing 13:56 to 14:19, behind the 14:03
failure; 36 appearing 16:20 to 16:29, behind the 16:28 one). Each seen score split into its
links (the next tick that started a cycle; that cycle's publish committed; seen through the
API):

| Scores | n | Wait for the cycle (p50 / 90% / max, s) | Cycle to commit | Commit to seen | Whole (p50 / 90% / max) |
|---|---|---|---|---|---|
| Three times real pace, 13:33 to 15:29 | 473 | 211 / 1,088 / 1,586 | 190 / 256 / 272 | 12 / 18 / 31 | 420 / 1,290 / 1,785 |
| Real pace, calm hour, 15:29 to 16:29 | 152 | 141 / 259 / 298 | 208 / 251 / 254 | 9 / 17 / 24 | 345 / 480 / 555 |

The report's rule 3 for the calm hour: 185 scores, median 5 min 45 s, 90% 8 min 00 s,
longest 9 min 15 s. The longest score behind the 14:03 failure appeared at 13:56:04 and
could not be seen before publish 33's commit at 14:43:09: at least 47 minutes.

**Answers while writing** (the report's rule 2, run in progress): ordinary requests' 99th
percentile 0.24 s over 1,166 answers during sends; 157 bulk answers, short of the 200 the
rule needs. No 429; 1,193 requests queued by the limits.

## The chain as built

**The API's cache.** `api-worker/src/cache.ts` keeps answers under the publish number in
force when they were made; a number under 5 s old is used, 5 to 30 s old is used and read
again in the background, 30 s or more is waited for. So an answer outlasts a commit by at
most 30 s; measured commit to seen 0 to 31 s, the watcher's 15 s asking included.

**TBA's own copy.** Two of TBA's API answers asked at about 17:15 (an event's matches, a
season's events) carried `cache-control: public, max-age=61, s-maxage=61` and
`cf-cache-status: MISS`: TBA serves its answers through Cloudflare's cache for up to 61 s.
Whether answers to keyed requests during events are served from that copy, so that a new
score can reach the mirror up to 61 s after TBA first serves it elsewhere, is believed, not
verified.

**How the tick asks.** The tick's probe (`check_year_partial`) checks the season's event
list's tag, then each unfinished event's matches, rankings and alliances, with
`If-None-Match`, and stops at the first change: the 14:00 tick made 12 requests (1 answer
of 200, 11 of 304). The cycle's own asking then made 124 requests in 48 s, one at a time.
In December production's cycles asked for 39 to 85 s.

**The pages beside it.** A cycle writes the prepared files before the sending step, so a
page can read a new score about 40 s before the API (the median cycle's send and what
follows the files); the page then waits on its edge copy and its own copy, up to 60 s each
([the design](../specs/2026-12-16-server-on-cloudflare-design.md), "Expected latency:
pages").

## What The Blue Alliance offers

Verified on its documentation, Tue 2026-12-22 about 17:15:

- **Webhooks.** TBA posts a notification to an address the subscriber gives; `match_score`
  "is sent every time a match score at a live event is updated", with TBA's whole match
  object in it. Each post carries `X-TBA-HMAC`, an HMAC-SHA256 of a shared secret and the
  body; TBA waits 10 s for an answer and counts no answer as a failure; "not responding or
  returning an error code may cause your webhook to be deleted", and non-responsive webhooks
  are pruned by a ping. A webhook belongs to a TBA account and receives nothing until
  verified from that account's page. All events of a season come through the "firehose"
  subscription, which must be renewed each season and also sends every notification to the
  account's phones.
- **What the page does not say:** nothing about retries, ordering, a delivery guarantee or
  how soon a notification follows the change. The absence is verified; that TBA does not
  retry is believed.
- **The read API** offers `ETag` with `If-None-Match` and a `Cache-Control` max-age; it
  documents no `If-Modified-Since`. Its rate limit is not published (believed); production
  saw 8 failed reads in 17,659, none a 429.

## Options, link by link

| Option | Link it changes | Worst case, s | What it costs or risks |
|---|---|---|---|
| A one-minute watcher while matches are played, asking only the events being played, all at once | Waiting for the asking: 300 to 60; the asking about 10 | 240 saved | TBA requests: about 40 to 110 a minute at the peak, each 304 when nothing changed; at Google a request a minute keeps the instance billed a few seconds more each minute (about $0.30 an offseason match day); at Cloudflare a scheduled Worker, no charge (the design) |
| A cycle that follows at once when a change came while one ran | Removes waiting for the next asking after a cycle | 0 to 60 | None beyond keeping the machine busy all match day |
| TBA's webhook | TBA's own copy and the asking, for notifications that arrive | 0 to 121 saved when it arrives; nothing when it is lost | An account subscription each season; an address that must answer within 10 s or be deleted; no stated delivery guarantee, so the watcher stays the bound |
| The cycle asks TBA only for what changed, many requests at once | Ask TBA: 48 to 70 down to about 10 (modelled) | about 60 | TBA's tolerance of parallel requests not known |
| Rows sent before the files, or beside them in a process of their own | Files no longer before the rows | 105 to 200 | Pages lose nothing only if the send has its own CPU and memory and a failing row store cannot hold the files |
| Matches first in the send | A score's row in the first calls, not the last | up to 30 | None found; the check and exactness unchanged |
| No send limit, no payment between cycles; the next cycle pays | Removes owed rows and the long payment | removes a tail of 30 to 47 minutes | A slow row store then delays the API, not the pages, if the rows go beside the files |
| The payment run inside an open request, its read bounded | Removes the 31-minute read | same tail | Small |
| Team seasons sent less often | The send: about half its rows | about 8 | Ratings and ranks up to 15 minutes old; its exactness proof redone ([the staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), option C) |
| A shorter hold of the publish number | The cache: 30 to 5 | 25 | A read of the publish number every 5 s per Worker instance |
| Overlapped cycles: the next cycle starts once the last one's recompute and rows are done, its files still being written | Waiting behind work under way: up to a whole cycle down to its ask, recompute and send | 150 to 200 | Two cycles' objects in memory: a 12 GiB machine; the snapshot's order and the pipeline lock redesigned |
| A larger machine (4 CPUs, 12 GiB) | Lets files and rows run at once | enables the two above | Cloudflare: $3.60 for a 14-hour match day with two CPUs busy; Google (4 CPUs, 16 GiB): about $6.85 |
| Scores sent at once by the watcher | The score's own row, apart from the cycle | the whole cycle | A scored match's answer for up to one cycle without its post-match ratings (`epas`), which `to_dict` includes; the row store's record and check must allow it |
| Week 1 (about 18,000 rows a publish) | The send: about 36 s at the run's 2.0 ms a row | +4 to +20 | As built, the 30 s limit leaves rows owed at every publish and starts the long payment |

The row store's write rate limits nothing found: 12,822 rows in 25.4 s end to end, against
a derived capacity of about 450,000 rows in five minutes
([the staying-current details](2026-12-17-server-on-cloudflare-staying-current-details.md),
"The rates").

## The designs' chains

Worst case of weeks 2 to 8, in seconds; week 1 in the last rows. "Waiting behind work under
way" is the longest a change can wait for work that started before it: as built nothing,
as no cycle passed 300 s; with back-to-back cycles, the rest of a cycle after its asking.

| Link | As built | Design A | Design B | Design C |
|---|---|---|---|---|
| TBA's own copy | 61 | 61 | 61 | 61 |
| Waiting for the asking | 300 | 60 | 60 | 60 |
| The asking | in the cycle | 10 | 10 | 10 |
| Waiting behind work under way | 0, or 300 a skipped tick | 220 (268 less 48) | 64 (10 + 14 + 4 + 36) | 0 |
| The cycle to the score's row | 268 | 268 | 31 (10 + 14 + 4 + 3) | 5 |
| The API's cache | 30 | 30 | 30 | 30 |
| **The score, weeks 2 to 8** | **659** | **649** | **256** | **166** |
| Every row the score moves | 659 | 649 | 289 (31 + 33) | as Design A or B |
| The score, week 1 | owed, tens of minutes | about 670 | about 260 | 166 |
| Every row, week 1 | owed, tens of minutes | about 670 | about 292 | as A or B |

Design B's 36 s is the send of a week-1-sized publish at the run's measured rate, kept for
weeks 2 to 8 to cover the longest send seen (31.8 s); its 10 s asking and 3 s to the
score's first batch are modelled.

## Costs

**Google, today's machine** (2 CPUs, 8 GiB, billed while a request is open, $0.000024 a
CPU-second and $0.0000025 a GiB-second: $0.245 an hour active). On the rehearsal's busy day
cycles kept it active about 70% of 14 hours (206 s in each 300 s): about $2.40 a match day.
Design A keeps it active all 14 hours: $3.43, so about $1 more a busy match day, about $50
for 48 competition match days before the free allowance (180,000 CPU-seconds and 360,000
GiB-seconds a month). Design B at Google needs 4 CPUs and 16 GiB: $0.49 an hour, $6.85 a
match day, about $210 a season more.

**Cloudflare after phase 4** (Containers on the Workers Paid plan: $0.000020 a CPU-second
of active use, $0.0000025 a GiB-second and $0.00000007 a GB-second of disk provisioned).
The design's container (2 CPUs, 8 GiB) costs $1.06 to $2.07 for 14 awake hours; Design A
keeps one CPU busy all day, the top of that range. Design B's 4 CPUs and 12 GiB with two
busy: $0.108 memory, $0.005 disk and $0.144 CPU an hour, $3.60 a match day, $1.53 to $2.54
more than the design, $73 to $122 more over 48 match days: $6 to $10 a month over a year,
taking the design's $19 to $48 a month to $25 to $58. More publishes a day under any design
with back-to-back cycles (up to about twice today's, each smaller) move row and file writes
toward the high end of the design's ranges, which already assume every scored match its
own publish. Design C adds one row write per scored match (about 20,000 a season, $0.02).

## Production writes made for this page

None. Every Google, Sentry and Cloudflare call was a read; the two requests to TBA were
reads with the mirror's key. The downloaded records were kept in a scratch folder outside
the repository and removed at the end.
