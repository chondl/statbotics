# The mirror's server on Cloudflare

Written Wed 2026-12-16 (Pacific). This is the design at the level needed to approve it and
to make the seven choices it leaves open. Every figure is either measured for this design
or taken from an earlier report; the measurements, their method and their raw results are
in [the research folder](../research/2026-12-16-server-on-cloudflare/README.md). A longer
document for the build is written once the choices are made.

## Summary

The mirror's server leaves Google Cloud and stops being a server. Three parts on Cloudflare
replace it:

- **The public API is answered by a small TypeScript Worker** that reads a SQLite store
  holding every row with its finished answer. No server process stands between a client
  and its answer, so the four causes of the stalls seen as of Wed 12-16 are gone: one
  thread answering one request at a time, the pipeline sharing the process, the pipeline
  tables reloaded inside a request, and a new instance loading them on its first request.
- **The pipeline runs in a container that is awake only when there is work.** It keeps its
  Python code. On the 237 days of a year with no event it runs for minutes a day.
- **Pages keep reading static files**, as the static-files rule says. The prepared files
  of a live event are replaced at Cloudflare's edge the moment the pipeline publishes,
  where as of Wed 12-16 they wait out a 60-second lifetime.

What the measurements say this buys:

| | As of Wed 12-16 | Designed |
|---|---|---|
| API, lookups and one-season lists, 99th percentile | 3.8 to 30.7 s by route family, bulk pages among them | 83 to 230 ms in a test without load; target 2 s |
| API, 33 bulk pages from one client at once | last answer after 39 s, every client waiting behind them | last answer after 1.9 to 3.1 s; under the proposed cap another client waits at most about 0.3 s behind them |
| API during a deploy or a full run | stalls of 16 to 20 s at a deploy, up to 503 s during a full run | a deploy has no effect; in one test run of five a publish slowed a lookup to 1.4 s and a bulk page to 4.0 s |
| A new score, from TBA to a reader of a live event's page | about 3.5 min typical, 8 min worst, 12 min behind a full run, and only on reload | about 1.25 min typical, 3 min worst, 7.5 min behind a full run, shown on the open page |
| A prepared file of a live event, time to first byte on an open connection | 70 to 86 ms when the edge holds it, about 50 to 75 ms more when it does not | the edge holds it except for the first read after each publish |
| Cost a month | $25.60, flat: $20.60 at Google and the $5 Workers Paid plan | $5 to $15 with no events; $63 to $211 and $50 to $113 in the two competition months; $21 to $53 averaged over a year, $37 at the middle of every range |

**The budget this is held to** is the owner's, stated Wed 12-16: $50 a month is
acceptable, less is better, the yearly average is the figure to keep low, and spending
more in the competition months is accepted if the rest of the year is cheap. As a yearly
average the design is under $50 through nearly all of its range and $3 over at the very
top; the two competition months are over $50 at every point of the range.
[Cost through the year](#cost-through-the-year) shows what drives each figure.

## What you need to do

1. **Make the seven choices**, each in its own section with its backing:
   [where the data of live events is served from](#choice-1-where-the-data-of-live-events-is-served-from),
   [how an open page learns of a new score](#choice-2-how-an-open-page-learns-of-a-new-score),
   [how an open page shows it](#choice-3-how-an-open-page-shows-a-new-score),
   [whether a publish is seen whole](#choice-4-whether-a-publish-is-seen-whole),
   [the format of the pipeline tables](#choice-5-the-format-of-the-pipeline-tables),
   [the limits for heavy clients](#choice-6-the-limits-for-heavy-clients) and
   [where the container image is built](#choice-7-where-the-container-image-is-built).
2. **Approve the design** with those choices.
3. **Later, as they arise: say yes or no to a client that asks for an API key.**

Nothing else. No new account or paid plan is involved: the account is already on the
Workers Paid plan, which containers need. The agent that runs the build does the move, the
checks and the removal of everything at Google.

## Terms

- The **API Worker** is the Cloudflare Worker that answers the public API.
- The **row store** is the SQLite database the API Worker reads. It lives in a Durable
  Object, Cloudflare's unit of code with its own storage, which runs in one Cloudflare
  location.
- The **pipeline** is the Python code that reads The Blue Alliance (TBA), computes EPA and
  writes results. The **pipeline container** is the Cloudflare Container it runs in. The
  **pipeline tables** are the pipeline's own copy of every season's rows.
- A **run** is one execution of the pipeline. A **partial run** recomputes the current
  season after a change at TBA (10 to 51 s as of Wed 12-16). A **full run** rebuilds a
  season from TBA's data: 87 s at the median, 261 s for the slowest in the run lines and
  503 s at the longest in the 30 days to Tue 12-15. It is the one kind that needs 8 GiB.
- A **publish** is the end of a run: the writing of changed rows to the row store and of
  changed prepared files to R2.
- The **watcher** is the Worker that decides when the pipeline runs.
- A **prepared file** is a data file in R2 that pages read. An **edge copy** is
  Cloudflare's cached copy of a file at one of its locations.
- A **season** is one year's data. The **competition season** is the weeks of official
  events, March to early May. Its **week 1** is its first week of events (2,401 of 2026's
  18,164 competition matches); **weeks 2 to 8** are the rest.
- An event is **live** from 14 hours before its first day until 84 hours after its last
  (the window the pipeline already keeps), and **settled** after. A **match day** is a day
  within the dates of at least one event, when matches are played.
- A **client** is one consumer of the public API. A **reader** is a person looking at a
  page. A **bulk page** is a list request for 1,000 rows, the API's maximum.
- The **static-files rule** is the tenet in the root `CLAUDE.md`: a page reads only static
  files served by Cloudflare, and no Worker runs on a request a page makes.

## What is wrong as of Wed 12-16

One Python process on Google Cloud Run answers the API and runs the pipeline. Four causes
make it stall, and none is cured by more CPU or memory
([the API latency report](../research/2026-12-15-api-latency/api-latency.md)):

| Cause | Evidence |
|---|---|
| One thread answers one request at a time | 33 bulk pages sent together: the last waited 39 s (Wed 12-16 06:51 PT) |
| The pipeline shares the process | 90th percentile of 140 s while a run was open (30 days to Tue 12-15); full runs of 479 and 503 s stopped the API for their length (Fri 12-11) |
| The pipeline tables are reloaded inside a request | The largest group of stalls since Tue 12-15: 15 to 33 s each, with no run open |
| A new instance loads the pipeline tables on its first request | Median 37.6 s over 108 starts; 16 to 20 s at every deploy |

Over the server's own latency lines (Tue 12-15 17:50 to Wed 12-16 10:40 PT, 32,206 public
API requests): median 0.13 s, 90th percentile 0.40 s, 99th percentile 19.1 s. By route
family the 99th percentile was 3.8 s for a team's seasons, 17.8 s for a team's events,
24.9 s for matches, 29.6 s for events and 30.7 s for teams.

The API received 650,293 requests in the 30 days to Tue 12-15, 31,000 on its busiest day.
Two user agents make 90% of them (331,606 and 251,865 requests), one client sends its bulk
pages all at once every 35 seconds, and another asks about the same event every 15
seconds. The API has no way to tell clients apart or to hold one back.

## The design

```mermaid
flowchart TB
  C["API clients"] --> W["API Worker<br/>cache, limits"]
  W --> S[("Row store<br/>SQLite")]
  B["Browsers"] --> E["Cloudflare edge<br/>edge copies"]
  E --> R[("R2<br/>prepared files")]
  T["The Blue Alliance"] --> H["Watcher"]
  H -->|"starts"| P["Pipeline container<br/>Python"]
  P -->|"changed rows"| S
  P -->|"changed files, purge"| R
```

### The API Worker and the row store

- **Every API route keeps its address, its parameters and its answers**, with one
  exception: where several rows tie in a sort, the order among them is the row store's.
  Compatibility with upstream Statbotics is a requirement: no client changes its code.
  Both API addresses (`api-statbotics.popcornpenguins.com` and the legacy
  `api-statbotics.iterativerefinement.com`) reach the API Worker.
- **The row store holds each row twice over**: the columns the API filters and sorts on,
  indexed, and the row's finished JSON answer. The API Worker builds no answer; it selects
  rows and joins their stored answers. That is why bulk pages are fast: a bulk page of
  matches is 5.8 MB of JSON, which takes about 75 ms inside the row store. A Python
  process in a container on Cloudflare, tested the same way, spent so long encoding such
  pages that 33 at once needed 15.7 s; the server as built needed 39 s.
- **The row store is in one Cloudflare location**, in the western United States, and
  answers one request at a time. The API Worker and the cache run at every location and
  in as many copies as the requests need, so the row store is what a burst queues at. When the row store cannot be reached, a
  request the cache holds is still answered and any other request fails with a 5xx, which
  is a Sentry issue.
- **The API Worker is TypeScript.** Workers run it with no start-up delay; Python in a
  Worker starts in about a second, half the latency target. The handlers are thin: the 12
  routes parse their parameters and issue one of 12 query shapes.
- **An identical request is answered from Cloudflare's cache.** A cached answer is used
  until the next publish and never after it, so the cache adds no lateness. Each publish
  has a number, which advances when the publish's writes end; an answer is cached under
  the number in force when it was made.
- **The two page exceptions of the static-files rule** (the filtered Records boards and the
  filtered Upcoming list) are answered by the API Worker too, as are `/info`, the failure
  check and the API's documentation page.

### Heavy clients

A client is identified by its API key when it sends one, and otherwise by its IP address
together with its user agent. Three measures apply, in this order:

1. **Caching**, for everyone. A repeated request does not reach the row store.
2. **A cap on one client's requests in flight.** Requests beyond the cap wait in that
   client's own queue, for up to 30 seconds. No other client's request waits in it.
3. **A budget of requests per minute**, far above any pattern seen. Past it the client is
   answered 429 with the time to wait.

API keys are optional. A client sends its key in a request header and gets a higher cap
and budget. The owner decides who gets a key; an agent creates it. The figures are
[choice 6](#choice-6-the-limits-for-heavy-clients).

A venue's network often shares one public address, so an arena full of people can look
like one client. A page's requests for prepared files pass none of these measures. For the
API, the cap queues before it refuses, and a key lifts a venue's scouting app out of the
shared identity.

### The pipeline container and the watcher

- **The pipeline computes what it computes as of Wed 12-16.** It runs in a container of
  8 GiB, the size a full run needs (it ran out of memory at 2 and at 4 GiB).
- **The watcher decides when the pipeline runs**, by the calendar. On a schedule it asks
  TBA whether anything changed, with requests that return nothing when nothing did, and
  starts a run when something has. This costs nothing beyond the plan. If TBA's score
  notices prove usable, they replace the every-minute asking and shorten it. Matches count
  as being played between the first and last match times of an event's schedule for the
  day, and from 08:00 to 20:00 at the event on a match day whose schedule TBA has not yet
  posted.

| When | The watcher asks TBA | A new score reaches a reader's open page |
|---|---|---|
| Matches are being played at a live event | every minute | in about 1.25 min, 3 min at worst, 7.5 min behind a full run |
| An event is live but no match is being played | every 15 minutes | within about 16 min |
| No event is live | a few times a day, for new schedules and late corrections | within hours |

- **Offseason events get the same treatment as competition events**: the same watching,
  the same lateness, the same page and API latency.
- **A publish writes only what changed.** A run still recomputes a whole season, then
  compares each row and each prepared file with what was last published. Writes are exact:
  nothing is rounded or skipped. Rows are written in small batches with a pause between,
  so that requests are answered between them; writing 40,000 rows took about 5 s, which
  makes about 0.4 s for the 4,000 rows of a publish that holds six matches.
- **At a publish the pipeline purges the edge copies of the prepared files of live events
  that it replaced**, about 16 addresses, so a reader's next request gets the new file.
  Those are the files with a fixed address. The other 930 or so files a match changes are
  written under new addresses that the index names, as built, and need no purge.
  Cloudflare's Free zone plan, which the zone is believed to be on, allows 800 purged
  addresses a second; its documentation states no price for a purge.
- **The pipeline's state** (season snapshots, the TBA cache, the pipeline tables) moves
  from Google's storage to a private R2 bucket.
- **After each publish a check compares the row store with the pipeline tables**, by row
  count and checksum of each table it changed, and records a failure when they differ.

### Deploys

- **A deploy of the API Worker has no gap**: Cloudflare switches a Worker's code between
  requests.
- **A deploy of the pipeline container stops a run in progress**, and the watcher starts
  it again. Nothing is lost, since a run writes only at its publish.
- `make ship` remains the only way to deploy, and every deploy is identical.

### What leaves Google

Everything: the Cloud Run service, the five scheduled jobs (their work moves to the
watcher), the image build, the three secrets, the storage buckets and the billing export.
The Google project is deleted at the end of [the move](#the-move).

### Errors, latency lines and tests

- Sentry stays the one error system. The API Worker writes the API latency lines, the
  pipeline its run lines, and `make api-latency` and `make runs` read them as before.
- The API Worker's tests run on Cloudflare's local runtime inside the test container, with
  a SQLite file, and reach nothing outside.
- **Compatibility is proved by the answer comparison.** Before the move, a recorded set of
  real requests is answered by the Python server and the answers are kept. The suite sends
  the same requests to the API Worker and compares the JSON. In the measurement 17 of 20
  real requests matched byte for byte; one difference was a fault in the test, and two
  were orders of tied rows, which DuckDB leaves undefined.

## Expected latency: the API

Measured against the real tables in a row store on Cloudflare, from a home cable
connection in California, with Cloudflare answering from Los Angeles and San Jose. Time at
the client, 50 samples a row, with no other load on the row store. A 99th percentile of 50
samples is close to the slowest sample; the figures as built are from production under
its real load.

| Request | Target (99th percentile) | Measured in the test | As of Wed 12-16 |
|---|---|---|---|
| One row by key; a team's rows; a sort within one season | 2 s | 83 to 230 ms | 3.8 to 30.7 s by route family, bulk pages among them |
| Bulk page of matches (5.8 MB) | 5 s | 556 ms | about 0.75 s alone, up to 39 s in the burst of Wed 12-16 |
| Sort of every season's matches at a deep offset | 5 s | 1.6 s | not measured as built; 3.1 s for a Python container on Cloudflare |
| 33 bulk pages from one client at once, last answer | queued | 1.9 to 3.1 s | 39 s |
| An identical request repeated | 2 s | from the cache; not measured | reaches the server each time |

Limits of these figures:

- **The burst was measured with no cap and no second client.** The row store answers one
  request at a time, about 75 ms for a bulk page of matches, and took 1.2 to 2.1 s for a
  burst of 33 that held some smaller pages. With the proposed cap of 4 in flight, another client's request waits behind at most
  4 bulk pages, about 0.3 s. That is computed, not measured.
- **They are from one region.** A client in Europe or Israel adds the network distance to
  the western United States to any request the cache does not answer. That distance was
  not measured.
- **Two of 23 first requests after an idle period were slow**: 6.8 s after 3.5 idle
  minutes that followed a 40,000-row write, and 8.2 s after 4.7 idle hours. The other 21
  took under 1 s. The cause is not known. Under the design the cache can keep every
  request from the row store for hours on a day without a publish, so the build finds the
  cause before the move; a request sent only to keep the row store busy would hide it.
- **During a publish**: while 40,000 rows were written in paced batches, reads looked
  normal in 4 of 5 runs (lookups at most 509 ms, bulk pages at most 1.7 s). In the fifth a
  lookup took 1.4 s and a bulk page 4.0 s; reads outside that write were slow too, so the
  write may not be the cause. Written without pauses, lookups waited a median of 442 ms.

### SQLite against DuckDB for these requests

The row store is SQLite because DuckDB does not run usefully in a Worker: there a bulk
page ran out of memory and a warm lookup had a 99th percentile of 3.4 s. Measured on one
aarch64 Linux machine, single-threaded, each engine producing the JSON answer, medians:

| Request | DuckDB over Parquet | SQLite, sort written naively | SQLite, sort written with care |
|---|---|---|---|
| One match by key | 18 ms | under 1 ms | |
| One team's rows, all seasons | 139 ms | under 1 ms | |
| 100 teams of a season by EPA | 49 ms | 5 ms | |
| 1,000 matches of a season by time | 97 ms | 765 ms | 137 ms |
| 1,000 matches of all seasons by an unindexed column | 1,365 ms | 12,919 ms | 239 to 1,130 ms |

- **Lookups favour SQLite**: DuckDB reads through a season's file on every request, and
  SQLite goes to the rows by an index.
- **Sorts need care in SQLite.** Written naively, a sort carries each row's whole answer
  through the sorter. Sorting row ids first and fetching the 1,000 answers after brings
  it level with DuckDB. The suite holds each query shape to that form.
- **The larger size costs no compute by itself.** All seasons are 407 MB as Parquet and
  1.5 GB as a SQLite file (1.75 GB as the row store reports it, of the 10 GB a Durable
  Object may hold; a season adds about 0.1 GB). A query touches the stored answers of the
  rows it returns, not of the rows it passes.

## Expected latency: pages

The target is 250 ms from a click to the page redrawn
([the page load report](../research/2026-12-11-page-load-performance/page-load-performance.md)),
which leaves a page's data a small fraction of that. Only an answer already at the
reader's Cloudflare location, or already in the browser, fits. A page of a live event
reads one prepared file, the event's own (23 to 201 KB as sent).

Measured Wed 12-16 17:59 to 18:13 PT, 239 requests, one at a time, from a home cable
connection in California: time to first byte after the connection is open. Each range
spans the files measured (the index, a file of a live season, a home page file, a settled
event's file).

| Edge copy | Median | 90th percentile |
|---|---|---|
| Held at the location | 70 to 86 ms | 99 to 117 ms |
| Expired, checked with R2 | 124 to 146 ms | 163 to 179 ms |

- **Pages of settled events do not change.** Their prepared files have permanent addresses
  and edge copies.
- **Pages of live events get faster where traffic is thin.** As of Wed 12-16 the edge copy
  of a live event's prepared file lasts 60 seconds, so a file read less than once a minute
  at a location is checked with R2 on most reads. Under the design the edge copy lasts
  until the publish that replaces it, so nearly every read finds it held.
- **A crowd in one place is the easy case.** Thousands of readers in one arena share one
  Cloudflare location, whose edge copy stays in use. After a publish's purge, the next
  request at a location fetches the new file from R2 once, and requests arriving meanwhile
  wait for that one fetch, about 50 to 75 ms; R2 sees about one request per location per
  publish.
- **Lateness**, from a score at TBA to a reader of a live event's page:

| Link | As of Wed 12-16, typical | As of Wed 12-16, worst | Designed, typical | Designed, worst |
|---|---|---|---|---|
| Until the pipeline hears | 150 s | 300 s (the five-minute tick) | 30 s | 60 s |
| A partial run already under way | 0 | 0 | 0 | 51 s |
| A full run already under way | 0 | 261 s | 0 | 261 s |
| The partial run | 30 s | 51 s | 30 s | 51 s |
| The publish's writes and purge | within the run | within the run | 5 s, estimated | 10 s, estimated |
| The edge copy | 0 to 30 s | 60 s | 0 | 0 |
| The page | on reload only; 0 for a new visit | 60 s reuse of its own copy | 8 s | 15 s, under [choice 2](#choice-2-how-an-open-page-learns-of-a-new-score) |
| **Total** | **about 3.5 min** | **about 8 min; 12 min behind a full run** | **about 1.25 min** | **about 3 min; 7.5 min behind a full run** |

As built, a tick that finds a run under way is skipped, so the worst case as of Wed 12-16
has no partial run to wait behind. A deploy that stops a run adds one partial run, up to
51 s, to either design's worst case.

Faster than about a minute is limited by the pipeline, not by serving: a partial run
recomputes the season in 10 to 51 seconds. Updates within seconds need the computation
itself to work on the change alone, which is a separate design.

**One risk needs a test before a championship.** Cloudflare's bot and attack protections
can challenge an address that makes thousands of requests, and a venue is one address. A
challenge breaks a page's request for a prepared file. Cloudflare publishes no guidance
for venue traffic. The build reviews those settings for the address that serves prepared
files and tests a crowd from one address.

## Cost through the year

2026's calendar, counted from the mirror's own tables:

| Part of the year | Match days | Events | Busiest day |
|---|---|---|---|
| Competition season, Tue 03-03 to Sat 05-02 | 48 | 212 | 38 events |
| Offseason events, Fri 05-15 to Sat 12-19 | 80 | 129 | 16 events, median 2 |
| No event | 237 | 0 | |

As a year of months: 2 competition months of about 24 match days each, 7 months with
about 11 offseason match days each, 3 months with no event. An event stays live for 84
hours after its last match day; on those days the watcher asks TBA every 15 minutes and
the container wakes only when something changed.

List prices, Cloudflare's pages read between Mon 12-07 and Wed 12-16:

| Piece | When it costs | Figure |
|---|---|---|
| Workers Paid plan | always, and already paid | $5 a month; includes 10 million requests, where the API gets about 0.65 million a month |
| Row store, stored | always | nothing: 1.75 GB is inside the plan's 5 GB, and reads are inside the plan |
| Durable Object time, for the row store and clients' queues | always | $0 to $8 a month, estimated: one object busy all month is inside the plan, several are not |
| Pipeline container, 8 GiB, on a match day | while awake | $1.06 to $2.07 for 14 awake hours, by how busy its CPU is |
| Pipeline container on any other day | minutes a day | up to $2 a month, estimated |
| Row store writes | per publish | $18 to $76 a competition season at $1 per million rows |
| Prepared file writes | per publish | $35 to $122 a competition season at $4.50 per million files |
| Writes for offseason events | per publish | under $1 a year: an offseason match changes its own event's rows and files only |
| R2 storage, purges, Sentry | always | cents; Cloudflare states no price for a purge |

- **Fourteen awake hours** is matches from 08:00 Eastern to 19:00 Pacific. A match day
  with events elsewhere (Israel, Türkiye, Australia, east Asia) adds their hours, each at
  the hourly figure. The container
  costs $0.076 an hour awake and idle and $0.148 with one of its two CPUs busy, which is
  all a run uses: $3.55 for 24 hours busy.
- **A scored match in weeks 2 to 8 changes 1,140 rows at the median and 1,310 on
  average**, of all tables together, 820 of them rows of the season's 3,835 teams, and
  about 960 prepared files. **In week 1 it changes about 20,000 rows and about 4,000
  files**: the rows of every team, every team's events, every event and every match played
  so far, because the season's score average is still forming and moves every team's
  starting rating.
- **The write ranges, from their parts:**

| | Low end: one publish for every six scored matches | High end: every scored match its own publish |
|---|---|---|
| Rows, weeks 2 to 8 | 2,500 publishes of about 4,000 rows: 10 million | 17,400 publishes of 1,310 rows: 22.8 million |
| Rows, week 1 | 360 publishes of 20,000 rows: 7.2 million | 2,600 publishes of 20,000 rows: 52 million |
| Rows, offseason events and reprocessing | 1 million | 1 million |
| **Rows** | **18 million: $18** | **76 million: $76** |
| Files, weeks 2 to 8 | 2,500 publishes of about 2,500 files: 6.3 million | 17,400 publishes of 960 files: 16.7 million |
| Files, week 1 | 360 publishes of about 4,000 files: 1.4 million | 2,600 publishes of about 4,000 files: 10.4 million |
| **Files** | **7.7 million: $35** | **27 million: $122** |

- The publish counts are the measurement's round figures for a competition season of
  about 20,000 scored matches. 2026 had 18,164, which lowers each high end by about a
  tenth.
- The design starts a run within a minute of a score, so on a quiet day each match is its
  own publish and on a busy day a publish holds several: its writes are expected in the
  upper half of each range.
- Week 1 falls in the first competition month, which is why that month is the dearer.
- The plan includes 50 million written rows a month, which covers most of the row store's
  writes; the figures above do not subtract it.

By month, each range the sum of its parts' low ends and high ends:

| A month with | Months in a year like 2026 | Cost | Its parts |
|---|---|---|---|
| no events | 3 | $5 to $15 | the plan and Durable Object time ($5 to $13); the container on other days ($0 to $2) |
| offseason events | 7 | $17 to $38 | the same; 11 match days ($12 to $23) |
| the first competition month | 1 | $63 to $211 | $5 to $13; 24 match days ($25 to $50); writes with week 1 ($33 to $148) |
| the second competition month | 1 | $50 to $113 | $5 to $13; 24 match days ($25 to $50); writes ($20 to $50) |
| **The year** | | **$247 to $635** | |
| **Average a month** | | **$21 to $53; $37 at the middle of every range** | |

As of Wed 12-16 the mirror costs $25.60 a month: $20.60 at Google (the 30 days to Wed
12-16, before credits: Cloud Run $16.71, storage $2.78, image registry and build $1.02,
scheduler $0.09) and the $5 Workers Paid plan.

Two changes would lower the designed cost. Neither is part of this design; each is a
later, separate change:

- **The pipeline's memory.** The container is billed at 8 GiB for every awake hour because
  a full run needs it. Halving the pipeline's memory halves the container's line.
- **Ranks and the normalised rating worked out when read.** A quarter of the teams' rows
  change at every match only because each row carries its ranks, its percentiles and a
  rating normalised over the season. With those worked out when an answer is read, a match
  changes about 30 to 100 rows, not 1,140. The answers must still carry them, so this
  changes how the row store holds an answer.

## Maintenance over time

- **Languages.** Python stays for the pipeline. TypeScript, already the site's language,
  takes the API and the watcher. The Python that answers the API as of Wed 12-16 is 3,093
  lines: 768 of routes, 790 of DuckDB reads, 1,535 of row models. The routes and reads are
  replaced by a few hundred lines of TypeScript; the row models stay in the pipeline,
  where they now produce each row's stored answer.
- **One API implementation.** The 12 query shapes are written once, over SQLite. The same
  code runs against a SQLite file in tests and against the row store in production.
- **The fork moves further from upstream.** The API's code is no longer upstream's. A
  change to upstream's API is ported by hand, and the answer comparison is how a port is
  checked.
- **Less can go wrong at request time.** There is no server process, no loading of tables
  and no thread shared with the pipeline.
- **What is operated**: two new Workers (the API Worker and the watcher) and two that
  exist (the site's Worker; the legacy address's forwarding Worker, in a second Cloudflare
  account), the row store, one container that is usually asleep, R2 and the schedule.
- **One Cloudflare-specific part.** Durable Objects exist nowhere else. The row store is
  plain SQLite and its queries are plain SQL, so the API could move to any host of SQLite.
- **A second copy to keep whole.** The row store is derived from the pipeline tables, as
  the prepared files are. The check after each publish is what keeps a difference from
  going unseen.

## Choice 1: where the data of live events is served from

**What it is.** On match days data changes every few seconds across up to 38 events. Under
**edge serving**, the design above, every change is written to the row store and to R2 and
served from there. Under a **serving container**, the pipeline container holds the data
of live events in memory and answers requests for it itself, behind a Worker and
Cloudflare's cache; settled data is served as under edge serving.

**As of Wed 12-16.** The pipeline writes prepared files to R2 and its tables to Google's
storage; one server process reads the tables and answers the API. A reader sees a new
score about 3.5 minutes after TBA, on reload.

| | Edge serving | A serving container |
|---|---|---|
| API answers for live events come from | the row store | the container's memory |
| Page data for live events comes from | prepared files in R2 | the container, through a Worker |
| Writes in a competition season | $53 to $198 | a snapshot every few minutes: cents |
| Days the container is needed in a year like 2026 | 128 match days | 243 days on which an event is live |
| The container | awake 14 hours on match days: $1.06 to $2.07 a day, $136 to $265 a year | awake 24 hours on every day an event is live, since a page may be read at any hour: $1.82 to $3.55 a day, $442 to $863 a year |
| Writes and container together, a year | $189 to $463 | $442 to $863 |
| A crowd of 20,000 open pages asking every 15 s for 10 hours (48 million requests) | no charge: prepared files | about $14.40 for that day, at $0.30 per million requests through a Worker |
| Deploy | no gap | needs the new container warmed before the old one stops; measured to work (0 errors in about 480 requests, 1.4 s longest wait) on a container setting Cloudflare labels public beta |
| When the container is down or restarting | readers and clients get the last publish | pages and API answers for live events fail, or wait 5 to 9 s for a start |
| The static-files rule | kept | changed: pages of live events read the container |
| Serving code | one path | two paths: settled and live |
| Time from the run's result to a reader | the publish: about 5 s | none |

**Recommendation: edge serving.** The page target is met only from an edge copy either
way, so a serving container adds nothing to page latency. It saves the write cost,
estimated at up to $198 a competition season, and spends more than that keeping a
container awake on every day an event is live. It also brings a second serving path, a
dependence on the container at the busiest moments and a relaxed rule. Edge serving does
not prevent adding a serving container later.

**Not known.** The competition season's real write volume; whether Cloudflare bills
traffic from a container to a Worker.

## Choice 2: how an open page learns of a new score

**What it is.** As of Wed 12-16 an open event, match or team page never asks again: a
reader watching an event sees a new score only by reloading, and a reload within a minute
reuses the page's own copy. Only the home page asks again, every 60 seconds.

| | Reload only | The page asks again on a timer | The publish is announced |
|---|---|---|---|
| A reader sees a new score | on reload; up to a minute later still, by the page's reuse of its copy | within the timer's interval after the publish | within a second or two of the publish |
| Total lateness, typical and worst | when the reader reloads; about 4 min worst | about 1.25 and 3 min | about 1.1 and 2.8 min |
| How | as built | while the event is live and the tab is visible, a request that returns nothing when the file is unchanged | one connection per open page to a Durable Object, which announces each publish; the page then reads the file |
| Cost for 20,000 open pages on one day | none | none: prepared files, and R2 sees about one request per publish | cents |
| The static-files rule | kept | kept | the first load keeps it; the announcing connection is a new exception |
| Risk | readers reload by hand, many at once | 20,000 pages at one venue asking every 15 s is about 1,300 requests a second from one address, which Cloudflare's protections may challenge; tested before a championship | a restart drops every connection, and 20,000 pages take about 20 s to reconnect |

**Recommendation: the page asks again every 15 seconds**, for pages of a live event only,
and the page's one-minute reuse of its own copy does not apply to a live event. Announcing
can be added later without undoing it.

**If Cloudflare challenges a page's request**, the request fails, the page shows its
status line and the failure reaches Sentry, as for any prepared file that cannot be read.
If the test before a championship shows challenges at this rate, the interval is
lengthened or the choice comes back to you with the test's figures.

**Not known.** How many readers keep an event page open, since the mirror has no figures
from a competition season; how Cloudflare's protections treat that rate from one address.

## Choice 3: how an open page shows a new score

**What it is.** The page design holds a decided rule: no numbers change after a page
appears. If [choice 2](#choice-2-how-an-open-page-learns-of-a-new-score) is anything but
reload only, an open page of a live event holds newer data than it shows, and the rule
needs a decision for those pages. As of Wed 12-16 nothing changes on an open page.

| | In place | By a notice | Both, by what moves | The rule kept |
|---|---|---|---|---|
| What a reader sees | values change as they arrive | a line says new results are in; the reader chooses when to show them | values that fill an empty cell arrive; anything that would reorder waits behind the line | nothing until reload |
| A scheduled match gets its score | the empty cell fills in; nothing moves | after the reader's tap | the empty cell fills in; nothing moves | on reload |
| The rankings change | rows reorder under the reader's eyes | after the reader's tap | after the reader's tap | on reload |
| Cost | page code only | page code only | page code only, the most of the three | none |

**Recommendation: both, by what moves.** The rule stays as written for every page that is
not of a live event.

**Not known.** Which of the two readers at an event prefer; no reader has seen either.

## Choice 4: whether a publish is seen whole

**What it is.** A publish changes about 1,140 rows after one scored match, and about
20,000 in the competition season's first week. A client can meet those rows in two ways.

| | Rows change in place | The publish is staged, then switched |
|---|---|---|
| What a client can see | one answer may hold rows of two publishes: in the test, one bulk page held 200 old rows and 800 new | every answer holds one publish; a client paging through a list can still cross a publish unless its pages name the version |
| Rows written | 1 per changed row | about 6 per changed row over a competition season; 9.7 in the test |
| Row store writes, a competition season | $18 to $76 | $110 to $450 |
| Requests during the write | normal in 4 of 5 paced runs; a bulk page took 4.0 s in the fifth | stalled up to 9.9 s in the test |
| How long the mix can last | the publish's row writes: about 0.4 s for 4,000 rows, 5 s for 40,000 | none within an answer |

**As of Wed 12-16** a client can already cross a publish: the server picks up new tables
between two pages of one paging run.

**Recommendation: in place.** The mix lasts the seconds a publish's row writes take, the
staged form costs six times as much and stalled requests, and the ratings of two
publishes a minute apart differ in their decimals. An answer cached during those seconds
is dropped when the publish's number advances.

**Not known.** Whether any client depends on a list being of one publish.

## Choice 5: the format of the pipeline tables

**What it is.** The pipeline tables are Parquet files, read with DuckDB. The row store is
SQLite. The question is whether the pipeline tables move to SQLite too, so that the mirror
has one table format.

| | Keep Parquet and DuckDB in the pipeline | Move the pipeline tables to SQLite |
|---|---|---|
| Formats to know | two: Parquet for the pipeline, SQLite for the API | one |
| Size of all seasons | 407 MB | about 1.5 GB |
| The pipeline's reads | as built | Python's built-in SQLite; DuckDB and the Parquet library leave the image |
| What is touched | nothing | every read and write of a table in the pipeline; 25 seasons converted once |
| The publish | the pipeline compares its Parquet rows with the last publish | the same comparison, in one format |
| Speed of the pipeline's own reads and writes | as measured in production | not measured |
| What a reader or client sees | no difference | no difference |
| Cost | none | none in money |

The engines' speeds on API requests are under
[SQLite against DuckDB](#sqlite-against-duckdb-for-these-requests); they bear on the row
store, not on this choice.

**Recommendation: keep Parquet and DuckDB in the pipeline for the move, and decide the
consolidation after.** The move already changes where the pipeline runs and where it
stores; changing its table format in the same step adds a risk that buys nothing a reader
or client sees. The consolidation is a self-contained later change.

**Not known.** The pipeline's speed on SQLite.

## Choice 6: the limits for heavy clients

**As of Wed 12-16** there is no limit. Over the 30 days to Tue 12-15 the two heaviest
user agents averaged 7.7 and 5.8 requests a minute
([the request counts](../research/2026-12-15-api-latency/analysis-output.txt)); the worst
pattern is 24 to 33 bulk pages at once every 35 seconds, about 50 requests a minute.

| | Caching only | Cap and budget (proposed) | Keys required |
|---|---|---|---|
| Requests in flight per client | no limit | 4 without a key, 16 with one; the rest wait up to 30 s, then 429 | as proposed, for holders of a key |
| Requests a minute per client | no limit | 600 without a key, 6,000 with one, then 429 with the time to wait | as proposed |
| The client that sends 33 bulk pages at once | all answered at once, last after 1.9 to 3.1 s | answered 4 at a time, last after about 3 s | refused until it has a key |
| The client that asks every 15 s | no change | no change: far inside both limits | refused until it has a key |
| Another client during the burst | waits behind up to 33 bulk pages, 1.2 to 2.1 s | waits behind at most 4, about 0.3 s | as proposed |
| A venue behind one address | unaffected | its API clients share one cap of 4 unless they hold keys | every client needs a key |
| Compatibility with upstream | kept | kept: 429 only past twelve times the heaviest pattern seen | broken: upstream needs no key |
| Cost | none | the queues' Durable Object time, part of the $0 to $8 a month under [cost](#cost-through-the-year) | the same |

Cloudflare's own rate-limit rules do not fit: on the Free zone plan they count by IP
address only and block everything from the address for 10 seconds. The limits are the API
Worker's own. Its per-minute count is approximate, kept separately at each Cloudflare
location; the cap on requests in flight is exact.

**Recommendation: cap and budget, with the figures above.**

**Not known.** Whether a venue's shared address meets the cap in the competition season;
its first weekend shows it in the latency lines.

## Choice 7: where the container image is built

**What it is.** Cloudflare runs amd64 images. `make ship` runs on a machine that may be
ARM and may have no Docker service. As of Wed 12-16 `make ship` has Google's build service
build the image, which leaves with Google.

| | A GitHub workflow builds it | `make ship` assembles it without Docker |
|---|---|---|
| How | `make ship` starts the workflow and waits; the workflow builds from the Dockerfile and pushes | amd64 packages are unpacked into a layer over the base image and pushed |
| Proved | standard practice; not yet run for this image | used for the measurements |
| A ship depends on | GitHub being up | nothing outside Cloudflare |
| Fragility | none particular | breaks for any package that must be compiled |
| Cost | none: the repository is public | none |
| What a reader or client sees | nothing | nothing |

**Recommendation: the GitHub workflow.** A failed workflow fails the ship and reports to
Sentry like every workflow.

**Not known.** How long either adds to a ship.

## The move

An interruption of up to four hours is allowed. The move does not need it for the API,
which is switched from one working server to the other; the window covers the pipeline,
which is stopped at Google before its state is copied.

1. The row store is loaded and the answer comparison passes against the API Worker while
   Google still serves.
2. The pipeline is stopped at Google and its state copied to R2.
3. Both API addresses are switched to the API Worker. The legacy address's forwarding
   Worker is in a second Cloudflare account, which the deploy tooling already reaches.
4. The watcher starts and the first run on Cloudflare publishes.
5. Google's services stay stopped and intact for seven days, as the way back. Then the
   project is deleted, which also completes the decommissioning that
   [the deploy guide](../rig/deploy/DEPLOY.md) leaves open.

The move is planned for a day on which no event is live.

## What is not known

- **Load in a competition season.** Every traffic figure here is from the offseason.
- **The competition season's real write volume.** Rows changed per match are computed
  from 2026's tables with the pipeline's own rules, not produced by the pipeline. A test
  in the suite that runs the pipeline through one match and through the next, and compares
  the two results, settles it.
- **How long a publish's writes and purge take together.** The row writes were measured
  (about 5 s for 40,000 rows); the file writes and the purge were not.
- **Whether the zone's plan keeps an edge copy until a purge** and how fast a purge takes
  effect. The documentation says both hold; a short test in the build confirms them.
- **How Cloudflare's protections treat a venue's shared address.**
- **The cause of the two slow first requests after hours without a request.**
- **Latency for clients far from the western United States.**
- **Whether TBA's score notices are enabled and how fast they arrive.** The design needs
  only the every-minute asking.
- **How long a score takes from the field to TBA.** Every lateness figure here starts when
  TBA has the score. TBA records when a match's result was posted at the field; the
  pipeline records when it first saw each score, and the difference is that delay plus
  the mirror's own.
- **Durable Object time** for the row store and the clients' queues over a month.

## Differences from the code as built

What changes elsewhere when this design is approved:

- The root `CLAUDE.md`: the description of the mirror's server; the static-files rule's
  sentence that the public API "stays on the mirror's server"; the two page exceptions'
  destination; and, under choice 3, the page rule on changing numbers.
- [The deploy guide](../rig/deploy/DEPLOY.md) and its `Makefile`: every Google step, the
  billing commands, the decommissioning section; under choice 7, the image workflow.
- [The data refresh guide](../rig/DATA-REFRESH.md): the five-minute tick and the daily
  jobs become the watcher's calendar.
- `backend/`: the API routes, the DuckDB read layer, the server's start-up and its
  Dockerfile's server command; the storage clients for Google.
- `frontend/`: under choices 2 and 3, the asking again on a timer for pages of a live
  event and the notice.
- The API latency lines and run lines designs: the lines keep their content and change
  their writer.
- The allowed-fallbacks list and its two guards: their scope gains the two new Workers.

## Found along the way

- **The 2027 teams table is rewritten back and forth a minute apart.** Two writers
  disagree, for the same 352 teams, on which half of California a team belongs to (28
  stored versions, 12 pairs a minute apart). It is a defect of the pipeline as built,
  outside this design.
- **The `/v3/year` routes answered 5xx to 28.5% of their 165 requests** in the latency
  lines' first day. The cause is found and fixed before the answers for the answer
  comparison are recorded, so the fault is not carried over.
