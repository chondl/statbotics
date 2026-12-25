# The mirror's server on Cloudflare

Written Wed 2026-12-16 (Pacific), with the owner's decisions of that day folded in. This is
the design at the level needed to approve it: what is built, what it is expected to do,
what it costs, and the six phases it ships in. Every figure is either measured for this
design or taken from an earlier report; the measurements, their method and their raw
results are in [the research folder](../research/2026-12-16-server-on-cloudflare/README.md).
A longer document for the build is written after approval.

## Summary

The mirror's server leaves Google Cloud and stops being a server. Three parts on Cloudflare
replace it:

- **The public API is answered by a small TypeScript Worker** that reads a SQLite store
  holding every row with its finished answer. No server process stands between a client
  and its answer, so the four causes of the stalls seen as of Wed 12-16 are gone: one
  thread answering one request at a time, the pipeline sharing the process, the pipeline
  tables reloaded inside a request, and a new instance loading them on its first request.
- **The pipeline runs in a container that is awake only when there is work.** It keeps its
  Python code and its tables. On the 237 days of a year with no match it runs for minutes
  a day.
- **Pages keep reading static files**, as the static-files rule says. The prepared files
  of a live event are replaced at Cloudflare's edge the moment the pipeline publishes,
  where as of Wed 12-16 they wait out a 60-second lifetime.

It ships in [six phases](#how-it-is-built-and-rolled-out), each verified in production
before the next, and the first two change nothing a client or reader sees.

What the measurements say it buys:

| | As of Wed 12-16 | Designed |
|---|---|---|
| API, lookups and one-season lists, 99th percentile | 3.8 to 30.7 s by route family, bulk pages among them | 83 to 230 ms in a test without load; target 2 s |
| API, 33 bulk pages from one client at once | last answer after 39 s, every client waiting behind them | last answer after about 3 s; once the limits are enforced, another client waits at most about 0.3 s behind them |
| API during a deploy or a full run | stalls of 16 to 20 s at a deploy, up to 503 s during a full run | a deploy has no effect; in one test run of five a publish slowed a lookup to 1.4 s and a bulk page to 4.0 s |
| A new score, from TBA to a reader who reloads a live event's page | about 3.5 min typical, 8 min worst, 12 min behind a full run of 261 s | about 1 min typical, 4 min worst, 8 min behind a full run of 261 s |
| A change of an event's teams | not asked about; arrives only with a schedule or a full run | within 2 hours |
| A prepared file of a live event, time to first byte on an open connection | 70 to 86 ms when the edge holds it, about 50 to 75 ms more when it does not | the edge is expected to hold it except for the first read after each publish; phase 1 tests that |
| Cost a month | $25.60 in an offseason month: $20.60 at Google and the $5 Workers Paid plan. A competition month as built also pays for the prepared file writes | $5 to $15 with no events; $17 to $38 in an offseason month; $50 to $161 and $44 to $101 in the two competition months; $19 to $48 averaged over a year, $33 at the middle of every range |

**The budget this is held to** is the owner's, stated Wed 12-16: $50 a month is
acceptable, less is better, the yearly average is the figure to keep low, and spending
more in the competition months is accepted if the rest of the year is cheap. As a yearly
average the design is under $50 across its whole range, $48 at the top; the two
competition months are over $50 through most of theirs. Three costs are outside that
range and could add about $8 a month to its top: two row stores taking turns, if phase 1
calls for them (up to $64 a competition season); superseded files awaiting removal (up to
$2.22 a month); and the container's awake hours for events outside North America.
[Cost through the year](#cost-through-the-year) shows what drives each figure.

## What you need to do

1. **Approve the design**, or change it.
2. **Add two permissions to the deploy token**: purging the zone's cache, and editing its
   cache rules. Read on Wed 12-16, the token already reads the zone's analytics and
   security settings and refuses both of these. Phase 1's test of the edge waits for them,
   and phase 5 needs them.
3. **Create one token that can only purge the zone's cache**, for the pipeline container,
   before phase 5.
4. **Read the limits' log** when phase 3 has run on real traffic, and say when the limits
   are to be enforced.
5. **Keep the second Cloudflare account's token available to the build from phase 2 on.**
   The legacy API address's Worker lives in that account and changes in phases 2 and 3.
   As of Wed 12-16 the token is in the build's environment; when it is replaced, the new
   one is needed.
6. **Say yes before phase 6 deletes the Google project**, which cannot be undone.

Nothing else, with one condition: if phase 5's review of Cloudflare's protections calls
for a changed setting, that change needs a permission the token lacks and is asked for
then. No new account or paid plan is involved: the account is already on the Workers Paid
plan, which containers need, and the measurements created every kind of thing the design
uses (Workers, a Durable Object, a container, a bucket) with the deploy token. The agent that runs the build ships each phase,
runs its checks and reports them, asking only before phase 6.

**The owner's target**, stated Wed 12-16: everything shipped before kickoff in January
2027, most of it in the week of Mon 12-14. The waits the design itself states are 3 days
of compared traffic in phase 2 and seven days between phase 4's switch and phase 6;
phase 4's switch needs a day on which no event is live.

## Terms

- The **server** is the one Python process on Google Cloud Run that, as of Wed 12-16,
  answers the API and runs the pipeline. It is what this design replaces.
- The **API Worker** is the Cloudflare Worker that answers the public API.
- The **row store** is the SQLite database the API Worker reads. It lives in a Durable
  Object, Cloudflare's unit of code with its own storage, which runs in one Cloudflare
  location and answers one request at a time.
- The **pipeline** is the Python code that reads The Blue Alliance (TBA), computes EPA and
  writes results. The **pipeline container** is the Cloudflare Container it runs in. The
  **pipeline tables** are the pipeline's own copy of every season's rows, Parquet files
  read with DuckDB.
- A **run** is one execution of the pipeline. A **partial run** recomputes the current
  season after a change at TBA (10 to 51 s as of Wed 12-16). A **full run** rebuilds a
  season from TBA's data: 87 s at the median, 261 s for the slowest in the run lines and
  503 s at the longest in the 30 days to Tue 12-15. It is the one kind that needs 8 GiB.
- A **publish** is the end of a run: the writing of changed rows to the row store and of
  changed prepared files to R2.
- The **watcher** is the Worker that decides when the pipeline runs.
- A **prepared file** is a data file in R2 that pages read. A **superseded file** is a
  prepared file that a newer publish has replaced under a new address. An **edge copy** is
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
- The **backlog** is the list of things this design leaves for later, under
  [Backlog](#backlog).

## What is wrong as of Wed 12-16

The server answers the API and runs the pipeline in one process. Four causes make it
stall, and none is cured by more CPU or memory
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

Two more faults are in what the pipeline watches:

- **A change of an event's teams is not asked about.** The tick asks TBA about the
  season's list of events and, for each event within its dates, about its matches,
  rankings and alliances: every five minutes while an event is within its dates, hourly
  otherwise. It asks about an event's teams only for offseason events its own filters had
  dropped, and a partial run keeps the stored teams while the event's matches are
  unchanged. A team added to an event, or moved between events, appears only when the
  event's schedule is posted or a full run happens.
- **A correction to a settled event is not asked about** in the current season. It
  arrives only if some other partial run happens more than 24 hours later, so its lateness
  has no bound. Past seasons are rechecked one a day, so each about once a month.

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
  exception: where several rows tie in a sort, they may come in any order.
  Compatibility with upstream Statbotics is a requirement: no client changes its code.
  Both API addresses (`api-statbotics.popcornpenguins.com` and the legacy
  `api-statbotics.iterativerefinement.com`) reach the API Worker.
- **The row store holds each row twice over**: the columns the API filters and sorts on,
  indexed, and the row's finished JSON answer. The API Worker builds no answer; it selects
  rows and joins their stored answers. That is why bulk pages are fast: a bulk page of
  matches is 5.8 MB of JSON, which takes about 75 ms inside the row store. A Python
  process in a container on Cloudflare, tested the same way, spent so long encoding such
  pages that 33 at once needed 15.7 s; the server needed 39 s.
- **The row store is in eastern North America**, the nearer side to the clients in Europe
  and Israel, at the price of about 100 ms more for a client on the west coast when the
  cache does not answer. Cloudflare takes a hint of a region and picks the location within
  it: for the eastern hint, by one outside tracker, Atlanta, Miami, Dulles, Newark or
  Chicago. An object never moves once created, and Cloudflare has no copies of such a
  store in other locations.
- **The API Worker and the cache run at every Cloudflare location** and in as many copies
  as the requests need, so the row store is what a burst queues at. When the row store
  cannot be reached, a request the cache holds is still answered and any other request
  fails with a 5xx, which is a Sentry issue.
- **The API Worker is TypeScript.** Workers run it with no start-up delay; Python in a
  Worker starts in about a second, half the latency target. The handlers are thin: the 12
  routes parse their parameters and issue one of 12 query shapes.
- **An identical request is answered from Cloudflare's cache.** Each publish has a number,
  which advances when the publish's writes end, and an answer is cached under the number
  in force when it was made. The API Worker at each location reads the number again in the
  background once it is 5 seconds old, uses it while that read is under way, and waits for a
  new one only once it is 30 seconds old, so a cached answer can outlast a publish by up to
  30 seconds and no longer. A cached answer never waits behind other clients' reads in the
  row store, and the 30 seconds count inside the five-minute bound on data behind The Blue
  Alliance.
- **The two page exceptions of the static-files rule** (the filtered Records boards and the
  filtered Upcoming list) are answered by the API Worker too, as are `/info`, the failure
  check and the API's documentation page, which is a static page with the content of the
  server's interactive one. The failure check reads the failure record where it is kept as
  built, in the private R2 bucket.

### Heavy clients

A client is identified by its IP address together with its user agent. Three measures
apply, in this order:

1. **Caching**, for everyone. A repeated request does not reach the row store.
2. **A cap of 4 on one client's requests in flight.** Requests beyond the cap wait in that
   client's own queue, for up to 30 seconds, and are then answered 429. No other client's
   request waits in that queue.
3. **A budget of 600 requests a minute.** Past it the client is answered 429 with the time
   to wait.

| | As of Wed 12-16 | Designed |
|---|---|---|
| The client that sends 24 to 33 bulk pages at once, about 50 requests a minute | all taken at once; the last answered after 39 s | answered 4 at a time, the last after about 3 s |
| The two heaviest user agents, 7.7 and 5.8 requests a minute on average | no limit | no change: far inside both limits |
| Another client during the burst | waits behind all of it, up to 39 s | waits behind at most 4 bulk pages, about 0.3 s |

- The budget is twelve times the heaviest pattern seen, so a 429 answers only what no
  client does as of Wed 12-16.
- Cloudflare's own rate-limit rules do not fit: on the Free zone plan they count by IP
  address only and block everything from the address for 10 seconds. The limits are the
  API Worker's own. Its per-minute count is approximate, kept separately at each
  Cloudflare location. The cap on requests in flight is exact: each client that has
  requests in flight has one small Durable Object that holds its queue, and each of its
  requests passes through it. What that adds to a request was not measured.
- **The limits log before they act.** For each client and each five minutes the API
  Worker writes a line: its requests, its most requests in flight, its most requests in a
  minute, and how many would have waited or been refused. A rig command reads the lines
  as a table of clients by how near each came to a limit. The limits are enforced only
  after the owner has read that table on real traffic, and the same lines are how the
  figures are kept right afterwards.
- **A venue's network often shares one public address**, so the API clients in one arena
  share one cap of 4 when their user agents match. Their requests queue; they are not
  refused short of the budget. A page's requests for prepared files pass none of these
  measures. API keys, which would lift a venue's scouting app out of the shared identity,
  are in the backlog.

### The pipeline container and the watcher

- **The pipeline computes what it computes as of Wed 12-16**, in a container of 8 GiB, the
  size a full run needs (it ran out of memory at 2 and at 4 GiB). Its tables stay Parquet
  files read with DuckDB.
- **The watcher decides when the pipeline runs.** On a schedule it asks TBA whether
  anything changed, with requests that return nothing when nothing did, and starts a run
  when something has. This costs nothing beyond the plan.

| When | The watcher asks TBA | A change reaches a reader who reloads |
|---|---|---|
| Matches are being played at a live event | every minute | in about 1 min, 4 min at worst, 8 min behind a full run of 261 s |
| An event is live but no match is being played | every 5 minutes | within about 8 min |
| No event is live | every 2 hours | within about 2 hours |

- **The three askings overlap.** The two-hour asking always runs and covers every event
  of the season; the faster ones cover the events that are live.
- **What counts as a change** is any of: a match scored or corrected; an event's match
  schedule posted or changed, which is the teams of each match; playoff alliances chosen
  or changed; rankings; an event's list of teams, so that a team added to an event or
  moved between events is seen; and an event's dates or details. The two-hour asking
  covers every event of the season, settled ones too, so that a late correction upstream
  is seen. The partial run reads an event's teams when the watcher reports them changed.
- **Matches count as being played** between the first and last match times of an event's
  schedule for the day, and from 08:00 to 20:00 at the event on a match day whose schedule
  TBA has not yet posted.
- **Offseason events get the same treatment as competition events**: the same watching,
  the same lateness, the same page and API latency.
- **The three daily jobs that remain** (the recheck of a past season, the refresh of team
  details, the icons) are started by the watcher at their times as of Wed 12-16. The
  fourth, the nightly listing for superseded files, ends: see below.
- **A publish writes only what changed.** A run still recomputes a whole season, then
  compares each row and each prepared file with what was last published. Writes are exact:
  nothing is rounded or skipped. The pipeline keeps its own record of what it last sent to
  the row store, so that a run repeated after a failure sends what the failed one did not.
- **Rows change in place**, in small batches with a pause between, so that requests are
  answered between them. Writing 40,000 rows took about 5 s, which makes about 0.5 s for
  the 4,000 rows of a publish that holds six matches. For those moments one answer may
  hold rows of two publishes: in the test one bulk page held 200 old rows and 800 new. As
  built a client can already cross a publish between two pages of a list.
- **At a publish the pipeline purges the edge copies of the prepared files of live events
  that it replaced**, about 16 addresses, so a reader's next request gets the new file.
  The pipeline container holds a token that can purge the zone's cache and do nothing
  else.
  Those are the files with a fixed address. The other 930 or so files a match changes are
  written under new addresses that the index names, as built, and need no purge.
  Cloudflare's Free zone plan, which the zone is on, allows 800 purged
  addresses a second; its documentation states no price for a purge.
- **The pipeline's state** (season snapshots, the TBA cache, the pipeline tables) moves
  from Google's storage to a private R2 bucket.
- **After each publish a check compares the row store with the pipeline tables**, by row
  count and checksum of each table it changed, and records a failure when they differ.

### Writes against reads in the row store

While a write runs inside the row store, every other request to it waits; Cloudflare
documents this. The test of paced batches showed reads unaffected in 4 runs of 5. In the
fifth a lookup took 1.4 s and a bulk page 4.0 s, and reads outside that write were slow
too, so the write may not have been the cause.

Phase 1 settles it: for its whole length the row store receives every real publish while
no client reads it, and test reads are timed against those publishes. Two answers are
prepared, by what the timing shows:

| | Smaller batches, longer pauses | Two row stores taking turns |
|---|---|---|
| How | the same single row store; batch size and pause set from the timing | each publish is written to the row store that is not being read; the API Worker then reads that one, and the other is brought up to date |
| A request during a write | waits at most one batch | never meets a write |
| One answer holding rows of two publishes | possible for the length of the row writes | never |
| Row writes | once | twice: $36 to $152 a competition season against $18 to $76 |
| Stored | 1.75 GB | 3.5 GB, still inside the plan's 5 GB |
| What it adds | nothing | a pointer the API Worker reads at each request, and a rule for requests that arrive while it changes |

The design is the single row store with paced batches. Two row stores taking turns is
built in phase 1 by this rule, applied by the build and recorded with its figures: with
the largest batch that keeps a publish's row writes under 10 seconds, the 99th percentile
of test reads during publishes is over 1 second, half the target. After the plan's
included rows it would add up to about $64 a competition season to the cost below.

### Superseded files are removed

A prepared file whose content changes is written under a new address, so every publish
leaves superseded files behind: about 930 after one scored match. As built a nightly job
lists Google's store and part of R2's to find them, and deletes a file 8 hours after the
index stops naming it. It took 13 minutes at the 90th percentile and an hour at the
longest, and failed on six nights from Wed 12-09 once it had 143,368 objects to list. It
also never removes some kinds: an R2 file whose copy at Google is already gone, and older
versions of past seasons' files.

An R2 lifecycle rule cannot do this. R2's rules match an address prefix and an age and
nothing else. The files of live events and of settled events share their prefixes, a
team's file holds every season, and a settled event's file is written once and read for
years, so a rule by age would delete files in use.

- **Superseded files are removed twice a year**: in May, a week after the championship
  ends, when the competition season's files are all at least 7 days superseded, and in
  December. They are also removed once at the move. No nightly job runs and no list is
  kept between.
- **The removal lists the store once and deletes every file that was written more than 7
  days before, and that neither the index in force names nor the index as it stood 7 days
  before.** The pipeline keeps a dated copy of the index each day for this. The 7 days are
  the owner's margin; as built the margin is 8 hours. What the removal deletes is gone for
  good.
- **It runs in the pipeline container**, where it holds up no request.
- A listing of 27 million files costs about $0.12 and the deletes nothing.
- Kept until removed, a competition season's superseded files are about 130 GB: about
  $2.22 a month at the season's end. The month figures under
  [Cost through the year](#cost-through-the-year) leave this out.

### Deploys

- **A deploy of the API Worker has no gap**: Cloudflare switches a Worker's code between
  requests.
- **A deploy of the pipeline container stops a run in progress**, and the watcher starts
  it again. Nothing is lost, since a run writes only at its publish.
- **The container's image is built by a GitHub workflow.** Cloudflare runs amd64 images
  and `make ship` may run on a machine that cannot build one. `make ship` starts the
  workflow and waits for it; a failed workflow fails the ship and reports to Sentry like
  every workflow.
- `make ship` remains the only way to deploy, and every deploy is identical.

### Pages

- **A page of a live event shows a new score when the reader reloads**, as built. The page
  design's rule that no numbers change after a page appears stays as written. Showing a
  new score on an open page is in the backlog.
- **The static-files rule is unchanged.** No Worker runs on a request a page makes.

### What leaves Google

Everything: the Cloud Run service, the five scheduled jobs (their work moves to the
watcher), the image build, the three secrets, the storage buckets and the billing export.
The Google project is deleted in the last phase.

### Errors, latency lines and tests

- Sentry stays the one error system. The API Worker writes the API latency lines, the
  pipeline its run lines, and `make api-latency` and `make runs` read them as before. The
  uptime monitor, which as of Wed 12-16 calls the server's own address, calls the
  API Worker's failure check.
- The API Worker's tests run on Cloudflare's local runtime inside the test container, with
  a SQLite file, and reach nothing outside.
- **Compatibility is proved by the answer comparison.** A recorded set of real requests is
  answered by the server and the answers are kept. The suite sends the same
  requests to the API Worker and compares the JSON. In the measurement 17 of 20 real
  requests matched byte for byte; one difference was a fault in the test, and two were
  orders of tied rows, which DuckDB leaves undefined.
- The pipeline records when it first saw each score. TBA records when the result was
  posted at the field, so the difference is the lateness from the field to the mirror,
  which no figure in this design covers.

## Expected latency: the API

Measured against the real tables in a row store on Cloudflare, from a home cable
connection in California, with Cloudflare answering from Los Angeles and San Jose and the
row store in Los Angeles. Time at the client, 50 samples a row, with no other load on the
row store. A 99th percentile of 50 samples is close to the slowest sample; the figures as
built are from production under its real load.

| Request | Target (99th percentile) | Measured in the test | As of Wed 12-16 |
|---|---|---|---|
| One row by key; a team's rows; a sort within one season | 2 s | 83 to 230 ms | 3.8 to 30.7 s by route family, bulk pages among them |
| Bulk page of matches (5.8 MB) | 5 s | 556 ms | about 0.75 s alone, up to 39 s in the burst of Wed 12-16 |
| Sort of every season's matches at a deep offset | 5 s | 1.6 s | not measured |
| 33 bulk pages from one client at once, last answer | queued | 1.9 to 3.1 s at the client, with no cap | 39 s |
| An identical request repeated | 2 s | from the cache; not measured | reaches the server each time |

Limits of these figures:

- **The burst was measured with no cap and no second client.** The row store answers one
  request at a time, about 75 ms for a bulk page of matches. Inside Cloudflare the burst
  of 33, which held some smaller pages, took 1.2 to 2.1 s; the rest of the 1.9 to 3.1 s
  at the client is the download. With the cap of 4 in flight, another client's
  request waits behind at most 4 bulk pages, about 0.3 s. That is computed, not measured.
- **They are from one region, next to the test's row store.** With the row store in the
  east, a client on the west coast adds the network distance to it, about 100 ms by one
  outside tracker's figures, to any request the cache does not answer, and a client in the
  east about 35 ms. The distance from Europe or Israel was not measured.
- **Two of 23 first requests after an idle period were slow**: 6.8 s after 3.5 idle
  minutes that followed a 40,000-row write, and 8.2 s after 4.7 idle hours. The other 21
  took under 1 s. The cause is not known. Under the design the cache can keep every
  request from the row store for hours on a day without a publish, so the build finds the
  cause in phase 1; a request sent only to keep the row store busy would hide it.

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
- **Lateness**, from a score at TBA to a reader who reloads a live event's page:

| Link | As of Wed 12-16, typical | As of Wed 12-16, worst | Designed, typical | Designed, worst |
|---|---|---|---|---|
| Until the pipeline hears | 150 s | 300 s (the five-minute tick) | 30 s | 60 s |
| A partial run already under way | 0 | 0 | 0 | 51 s |
| A full run already under way | 0 | 261 s | 0 | 261 s |
| The partial run | 30 s | 51 s | 30 s | 51 s |
| The publish's writes and purge | within the run | within the run | 5 s, estimated | 10 s, estimated |
| The edge copy | 0 to 30 s | 60 s | 0 | 0 |
| The page's reuse of its own copy on a reload | 0 for a new visit | 60 s | 0 for a new visit | 60 s |
| **Total** | **about 3.5 min** | **about 8 min; 12 min behind a full run** | **about 1 min** | **about 4 min; 8 min behind a full run** |

The designed run times are the server's, since the pipeline has not yet run in a
container; phase 4's first part measures them. On a match day the container is awake. On
any other day a run first wakes it, 3 to 6 s as measured, and loads its state, which is
not measured.

The full run in the table is the slowest in the run lines, 261 s. Behind the longest seen
in the 30 days to Tue 12-15, 503 s, the two worst cases are about 16 and 12 minutes.

As built, a tick that finds a run under way is skipped, so the worst case as of Wed 12-16
has no partial run to wait behind. A deploy that stops a run adds one partial run, up to
51 s, to either worst case.

Faster than about a minute is limited by the pipeline, not by serving: a partial run
recomputes the season in 10 to 51 seconds. Updates within seconds need the computation
itself to work on the change alone, which is in the backlog.

**One risk needs a test before a championship.** Cloudflare's bot and attack protections
can challenge an address that makes thousands of requests, and a venue is one address. A
challenge breaks a page's request for a prepared file: the page shows its status line and
the failure reaches Sentry. Cloudflare publishes no guidance for venue traffic. Read on
Wed 12-16, the zone's bot fight mode is off, its security level is medium and
Cloudflare's managed rules against attacks are on. Phase 5 reviews those settings for the
address that serves prepared files and tests a crowd from one address.

## Cost through the year

2026's calendar, counted from the mirror's own tables:

| Part of the year | Match days | Events | Busiest day |
|---|---|---|---|
| Competition season, Tue 03-03 to Sat 05-02 | 48 | 212 | 38 events |
| Offseason events, Fri 05-15 to Sat 12-19 | 80 | 129 | 16 events, median 2 |
| No match | 237 | 0 | |

As a year of months: 2 competition months of about 24 match days each, 7 months with
about 11 offseason match days each, 3 months with no event. An event stays live for 84
hours after its last match day; on those days the watcher asks TBA every 5 minutes and
the container wakes only when something changed.

List prices, Cloudflare's pages read between Mon 12-07 and Wed 12-16:

| Piece | When it costs | Figure |
|---|---|---|
| Workers Paid plan | always, and already paid | $5 a month; includes 10 million requests, where the API gets about 0.65 million a month |
| The watcher's asking | always | nothing: a scheduled Worker and requests to TBA |
| Row store, stored | always | nothing: 1.75 GB is inside the plan's 5 GB, and reads are inside the plan |
| Durable Object time, for the row store and clients' queues | always | $0 to $8 a month, estimated: one object busy all month is inside the plan, several are not |
| Pipeline container, 8 GiB, on a match day | while awake | $1.06 to $2.07 for 14 awake hours, by how busy its CPU is |
| Pipeline container on any other day | minutes a day | up to $2 a month, estimated |
| Row store writes | per publish | $18 to $76 a competition season at $1 per million rows; $0 to $14 after the 50 million rows a month the plan includes |
| Prepared file writes | per publish | $35 to $122 a competition season at $4.50 per million files |
| Writes for offseason events | per publish | under $1 a year: an offseason match changes its own event's rows and files only |
| R2 storage, purges, Sentry | always | cents, and up to $2.22 a month for superseded files awaiting removal; Cloudflare states no price for a purge |

- **Fourteen awake hours** is matches from 08:00 Eastern to 19:00 Pacific. A match day
  with events elsewhere (Israel, Türkiye, Australia, east Asia) adds their hours, each at
  the hourly figure. The container costs $0.076 an hour awake and idle and $0.148 with one
  of its two CPUs busy, which is all a run uses: $3.55 for 24 hours busy.
- **A scored match in weeks 2 to 8 changes 1,140 rows at the median and 1,310 on
  average**, of all tables together, 820 of them rows of the season's 3,835 teams, and
  about 960 prepared files, of which about 930 are the files of the teams whose ranks
  moved. **In week 1 it changes about 20,000 rows and about 4,000 files**: the rows of
  every team, every team's events, every event and every match played so far, because the
  season's score average is still forming and moves every team's starting rating.
- **The write ranges, from their parts:**

| | Low end: a publish every five minutes of match play, six to seven matches each, with the measurement's rows and files for such a publish | High end: every scored match its own publish |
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
  tenth. The counts are of matches played, not of minutes: no match is played at night,
  and an offseason match changes about ten files.
- The design starts a run within a minute of a score, so on a quiet day each match is its
  own publish and on a busy day a publish holds several: its writes are expected in the
  upper half of each range.
- The prepared files are written to R2 as built; their cost is not new with this design.
- Week 1 falls in the first competition month, which is why that month is the dearer.
- **The plan includes 50 million written rows a month.** At the low end no month reaches
  it. At the high end the first competition month writes about 64 million (week 1's 52
  million and half of the rest), so 14 million are charged: $14. The second writes about
  12 million and is charged nothing. The month figures below use the charged amounts.

By month, each range the sum of its parts' low ends and high ends:

| A month with | Months in a year like 2026 | Cost | Its parts |
|---|---|---|---|
| no events | 3 | $5 to $15 | the plan and Durable Object time ($5 to $13); the container on other days ($0 to $2) |
| offseason events | 7 | $17 to $38 | the same; 11 match days ($12 to $23) |
| the first competition month | 1 | $50 to $161 | $5 to $13; 24 match days ($25 to $50); files with week 1 ($20 to $84) and charged rows ($0 to $14) |
| the second competition month | 1 | $44 to $101 | $5 to $13; 24 match days ($25 to $50); files ($14 to $38) |
| **The year** | | **$228 to $573** | |
| **Average a month** | | **$19 to $48; $33 at the middle of every range** | |

As of Wed 12-16 the mirror costs $25.60 a month: $20.60 at Google (the 30 days to Wed
12-16, an offseason month, before credits: Cloud Run $16.71, storage $2.78, image registry
and build $1.02, scheduler $0.09) and the $5 Workers Paid plan. A competition month as
built also pays the prepared file writes, $14 to $84 by the figures above; what the design
adds to such a month is the container and the charged rows.

## How it is built and rolled out

Six phases. Each ships to production by `make ship`, is verified there by the checks named
for it, and has a way back that is one deploy until phase 6, with one exception: phase
5's removal of superseded files cannot be undone. The build may span several
sessions, so its progress is kept in one file in the repository: each phase, what
shipped, the evidence of each check, and what is next. The order puts the two
largest risks to the design first: that the API Worker's answers match the server's
exactly, and that the row store behaves under real publishes. Both are settled in phases 1
and 2 while every client is still answered by the server.

**No match is played between Sat 12-19 and the competition season**, so no phase before
kickoff can be checked against a real match day. Phase 1 therefore replays two: a week 1
day and a later competition day of 2026 are run through the pipeline from its stored TBA
data, match by match, publishing to a second row store made for the test, so that the
real one stays equal to the pipeline tables. What only a real match day shows (the lateness from
the field, a crowd) is read at the first event of 2027, whichever phase is then in force,
and no phase waits for it.

**The pipeline's own calls** are the requests by which the server starts each run on
itself. As of Wed 12-16 they go through the public API address.

```mermaid
flowchart TB
  P1["1 Row store filled<br/>from Google"] --> P2["2 Real requests<br/>compared"]
  P2 --> P3["3 API answered by<br/>the API Worker"]
  P3 --> P4["4 Pipeline moves<br/>to Cloudflare"]
  P4 --> P5["5 Watcher calendar,<br/>purge, clean-up"]
  P5 --> P6["6 Google removed"]
```

### Phase 1: the row store, filled from Google

- **What ships.** The row store and the API Worker, at a test address only. The row store
  is first filled with every season from the pipeline tables. The pipeline, still inside
  the server, gains the step that sends each publish's changed rows to the row store. That
  step is the code the pipeline keeps when it moves, so nothing here is thrown away. It
  runs at the end of a run and lengthens it by the seconds the sending takes, during
  which the server stalls as it does for any step of a run.
- **What a client or reader sees.** Nothing.
- **How it is verified.**
  - The check after each publish finds the row store equal to the pipeline tables, over
    every real publish of the phase.
  - The answer comparison passes in the suite, and so does the edge-case set: requests
    written to exercise every filter alone and combined, every sortable column in both
    directions, limits and offsets at and past their bounds, values that are invalid or
    absent, and rows that do not exist. Both sets are also sent to the test address and
    to the server and compared.
  - Test reads are timed against the real publishes and against the two replayed
    competition days. This decides between paced batches and two row stores taking turns.
  - On a test file, an edge copy is shown to last until it is purged and a purge is
    timed, once the deploy token may purge.
  - The rows each real publish changes are counted, and a test in the suite runs the
    pipeline through one match and through the next and compares the results. These
    replace the computed write figures with measured ones.
  - The cause of the slow first requests after an idle period is found.
- **The way back.** The sending step is switched off; the server is otherwise untouched.
- **What makes it risky.** It carries the design's two feasibility risks. Its failure
  costs nothing a client sees.

### Phase 2: real requests compared

- **What ships.** The Workers in front of the two API addresses send a copy of each API
  request to the API Worker in the background and compare its answer with the server's.
  The client gets the server's answer and is not delayed. The pipeline's own calls are
  not copied. The limits run without acting: they log
  what they would have queued or refused.
- **What a client or reader sees.** Nothing.
- **How it is verified.** Every difference between the two answers is a log line in
  Sentry. The phase ends after 3 days of real traffic with no difference left unexplained
  and with the edge-case set passing against both. It does not wait for a live event. The
  latency lines of both sides are read side by side.
- **The way back.** The copying is switched off.
- **What makes it risky.** Little: it adds a background request to each API request, and a
  fault in it must not reach the client's answer.

### Phase 3: the API answered by the API Worker

- **What ships.** Both API addresses are answered by the API Worker: the cache, the
  limits still logging without acting, the two page exceptions, `/info`, the failure
  check, the documentation page. The pipeline's own calls go to the server's own address,
  by a setting, since the pipeline still runs there. The uptime monitor calls the API Worker.
- **What a client or reader sees.** Faster answers; the order of tied rows may differ.
- **How it is verified.** The latency lines against the targets, the 5xx share, the same
  user agents asking as before, and every check inside `make ship`. The limits' table is
  given to the owner, and the limits are enforced by a later ship when the owner says.
  That ship is verified by the limits' log (requests waiting, and no 429 for any client
  seen before) and its way back is the limits logging without acting again.
- **The way back.** The two addresses are answered by the server again, which is still
  running and still current.
- **What makes it risky.** It is the first change clients meet. Phase 2 has by then run
  every real request against it.

### Phase 4: the pipeline moves to Cloudflare

- **What ships, first.** The pipeline container runs beside the one at Google, on the same
  inputs, writing to a scratch place that nothing reads. Its results are compared with
  Google's, table by table, and its memory and run times are recorded. This part touches
  nothing live and can start while phases 1 to 3 run.
- **What ships, then.** On a day on which no event is live, the scheduled jobs at Google
  are paused, the pipeline's state is copied to R2, and the watcher starts the pipeline
  container on the schedule as built: the five-minute tick and the daily jobs at their
  times. The image is built by the GitHub workflow.
- **What a client or reader sees.** Nothing; an interruption of the pipeline of up to four
  hours is allowed for the copy.
- **How it is verified.** The scratch results equal Google's. After the switch: the run
  lines, the check after each publish, the failure check, and the first changes at TBA
  after the switch reaching the prepared files and the row store.
- **The way back.** For seven days the server stays intact and its scheduled jobs can be
  resumed, with the state copied back.
- **What makes it risky.** A full run needs 8 GiB and the state changes its store. The
  first part measures both before anything depends on them.

### Phase 5: the watcher's calendar, the purge and the clean-up

- **What ships.** The behaviour that is new: the pipeline records when it first saw each
  score; the watcher asks every minute, every 5 minutes or every 2 hours by the calendar; a change of an event's teams, and a correction
  to a settled event, start a run; the edge copies of live events' files last until
  purged at a publish; the nightly listing ends and superseded files are removed once,
  as they then are twice a year.
- **What a client or reader sees.** New scores about 2.5 minutes sooner; team changes
  within 2 hours.
- **How it is verified.** A change made in a test copy of TBA's data, published to phase
  4's scratch place and not to readers' pages, reaches the edge within the designed
  lateness. The lateness from the field is read from the pipeline's
  own record at the first event of 2027. The removal's
  count of deleted files is recorded. The protections are reviewed and a crowd from one
  address is tested.
- **The way back.** The schedule as built and the 60-second edge lifetime, by one deploy.
- **What makes it risky.** The removal deletes for good. How Cloudflare's protections
  treat a venue is stated by no document and shown by no measurement here; the purge and
  the edge copy's life have by then been tested in phase 1.

### Phase 6: Google removed

- **What ships.** After the seven days of phase 4 and the owner's yes: the Google project
  is deleted, and the code that served it goes with it (the Python API routes, the DuckDB
  reads for the API, the storage clients for Google, the Google steps of the deploy guide
  and its `Makefile`). The billing commands read Cloudflare's figures.
- **What a client or reader sees.** Nothing.
- **How it is verified.** The suites, a ship, and every regular check, with nothing left
  that names Google.
- **The way back.** None: the deletion cannot be undone.
- **What makes it risky.** It ends the way back of phase 4. It needs the owner's yes.

## Maintenance over time

- **Languages.** Python stays for the pipeline. TypeScript, already the site's language,
  takes the API and the watcher. The Python that answers the API as of Wed 12-16 is 3,093
  lines: 768 of routes, 790 of DuckDB reads, 1,535 of row models. The routes and reads are
  replaced by a few hundred lines of TypeScript; the row models stay in the pipeline,
  where they now produce each row's stored answer.
- **One API implementation.** The 12 query shapes are written once, over SQLite. The same
  code runs against a SQLite file in tests and against the row store in production.
- **Two table formats.** Parquet for the pipeline, SQLite for the API. Moving the pipeline
  tables to SQLite is in the backlog.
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

## Backlog

Left for later by the owner's decisions of Wed 12-16, each with what it would bring.

| Item | What it would bring | What is known |
|---|---|---|
| An open page asks again on a timer | a new score on the open page within the timer's interval, with no Worker on a page's request | at every 15 s, 20,000 open pages at one venue make about 1,300 requests a second from one address, which Cloudflare's protections may challenge |
| A publish is announced to open pages | a new score within a second or two of the publish | one connection per open page to a Durable Object; cents a day; a restart drops every connection and 20,000 pages take about 20 s to reconnect; the announcing connection is a new exception to the static-files rule |
| How an open page shows a new score | needed by either item above: the page design's rule that no numbers change after a page appears must be decided for pages of live events | fill in place where an empty cell gets its value; a notice for anything that would reorder what the reader is looking at |
| The pipeline tables in SQLite | one table format | all seasons grow from 407 MB to about 1.5 GB; every read and write of a table in the pipeline is touched and 25 seasons converted once; the pipeline's speed on SQLite is not measured |
| API keys | a higher cap and budget for a client that holds one; a venue's scouting app out of the shared identity | Cloudflare has no product that issues keys with limits on this plan; issuing and managing them is the mirror's own work |
| A serving container for live events | no writes of live data to the row store or R2 | it saves up to $136 of charged writes a competition season and must stay awake on the 243 days on which an event is live: $442 to $863 a year, against $171 to $401 for writes and container together as designed |
| The computation works on the change alone | a new score within seconds | the partial run's 10 to 51 s is half of the designed lateness |
| TBA's score notices | the watcher hears within seconds, not within a minute | whether they are enabled, and how fast they arrive, is not known |
| A team's file without the current season's ranks | a scored match changes about 30 prepared files, not 960: the prepared file writes fall from $35 to $122 a competition season to a few dollars, and almost nothing is left to remove | about 930 of the 960 are files of teams whose rank moved; the team page already reads those ranks from the season's own file; what else reads them from the team's file is not checked |
| Ranks and the normalised rating worked out when read | a match changes about 30 to 100 rows, not 1,140 | the answers must still carry them, so this changes how the row store holds an answer |
| The pipeline's memory | the container's cost falls with it | it is billed at 8 GiB for every awake hour because a full run needs it |

## What is not known

- **Load in a competition season.** Every traffic figure here is from the offseason.
- **The competition season's real write volume.** Rows changed per match are computed
  from 2026's tables with the pipeline's own rules, not produced by the pipeline. Phase 1
  measures it.
- **How long a publish's writes and purge take together.** The row writes were measured
  (about 5 s for 40,000 rows); the file writes and the purge were not.
- **Whether the zone's plan keeps an edge copy until a purge** and how fast a purge takes
  effect. The documentation says both hold; phase 1 tests them on a test file.
- **The pipeline's run times in the container**, and how long it takes to load its state
  after waking. Phase 4's first part measures them.
- **What a client's queue adds to a request.**
- **How Cloudflare's protections treat a venue's shared address.**
- **Whether writes hold up reads in the row store** under real publishes. Phase 1 times it.
- **Whether a full run completes in 8 GiB on Cloudflare**, as it does at Google. Phase 4's
  first part shows it.
- **The cause of the two slow first requests after an idle period.**
- **Latency for clients on the west coast and abroad** with the row store in the east.
- **How long a score takes from the field to TBA.** Every lateness figure here starts when
  TBA has the score. The pipeline's record of when it first saw each score measures it.
- **Durable Object time** for the row store and the clients' queues over a month.
- **How long the image workflow adds to a ship.**

## Differences from the code as built

What changes elsewhere when this design is approved:

- The root `CLAUDE.md`: its description of the server; the static-files rule's sentence
  that the public API "stays on the mirror's server"; the two page exceptions'
  destination.
- [The deploy guide](../rig/deploy/DEPLOY.md) and its `Makefile`: every Google step, the
  billing commands, the decommissioning section, the image workflow.
- [The data refresh guide](../rig/DATA-REFRESH.md): the five-minute tick and the daily
  jobs become the watcher's calendar; what counts as a change gains an event's teams and
  corrections to settled events.
- `backend/`: the API routes, the DuckDB reads for the API, the server's start-up and its
  Dockerfile's server command; the storage clients for Google; the partial run's reading
  of an event's teams; the nightly listing job, which ends.
- The Workers in front of the two API addresses, which as of Wed 12-16 only pass a request
  on, and the pipeline's own calls, which as of Wed 12-16 go through them.
- The uptime monitor's address.
- The API latency lines and run lines designs: the lines keep their content and change
  their writer.
- The allowed-fallbacks list and its two guards: their scope gains the two new Workers.
- The cache's bound: as approved on Thu 2026-12-17 this document gave 5 seconds (the
  number read at most every 5 seconds). At 5 seconds a burst of identical requests after a
  publish waited behind other clients' reads in the row store for the new number (fault B
  of [the burst findings](../plans/2026-12-17-server-on-cloudflare-burst-findings.md)),
  which breaks the 2 s line for ordinary requests; the code holds 30 seconds since Sun
  2026-12-20 (`IN_FORCE_MAX_AGE_MS`, `api-worker/src/cache_bound.ts`), and the match-day
  architecture the owner answered on Thu 2026-12-24 counts those 30 seconds inside the
  five-minute bound.

## Found along the way

- **The 2027 teams table is rewritten back and forth a minute apart.** Two writers
  disagree, for the same 352 teams, on which half of California a team belongs to (28
  stored versions, 12 pairs a minute apart). It is a defect of the pipeline as built,
  outside this design.
- **The `/v3/year` routes answered 5xx to 28.5% of their 165 requests** in the latency
  lines' first day. The cause is found and fixed before the answers for the answer
  comparison are recorded, so the fault is not carried over.
- **The fallback guard's pinned counts name 14 unclassified sites**, where the root
  `CLAUDE.md` says none is left.
