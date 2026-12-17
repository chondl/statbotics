# Research behind the server-on-Cloudflare design

The measurements and research behind
[the design of the mirror's server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md),
made Wed 2026-12-16 (Pacific). Each file states what was measured, how, and when.

**Vantage point and its limits.** Every client-side figure was measured from one aarch64 Linux
machine on a home cable connection in California, with Cloudflare answering from Los Angeles,
San Jose and now and then Seattle or Portland, and the test row store in Los Angeles. Latency
for clients elsewhere, load in a competition season and real write volumes were not measured;
the test resources (`spike-statbotics-…`) ran for a few hours with no other traffic and were
removed after the work.

## Files

| File | The question it answers | Main findings |
|---|---|---|
| [project-history.md](project-history.md) | What do the project's records say about the server as of Wed 12-16? | The API's tail is structural (one thread, pipeline in the same process); a new instance's first request takes a median 37.6 s; a full run needs 8 GiB |
| [server-as-built.md](server-as-built.md) | How does the server work, read from the code? | 12 public routes over 12 query shapes, all on one event-loop thread; the reload of the pipeline tables and the cold load run inside requests; everything but the storage client runs unchanged in a Linux container |
| [as-built-for-phasing.md](as-built-for-phasing.md) | What does the code as built do that a phased move must keep or change, and how is the zone set? | The tick asks TBA four kinds of conditional request and never an event's team list; the nightly listing lists Google's `v2/` and R2's team parts only; both API addresses pass through a Worker that only rewrites the host; the zone is on the Free plan with bot fight mode off |
| [latency-lines-as-built.md](latency-lines-as-built.md) | What did the server's own latency lines record, Tue 12-15 to Wed 12-16? | 32,206 public API requests, 99th percentile 19.1 s; 33 bulk pages at Wed 12-16 06:51 PT, the last after 39.2 s; stalls of 15 to 33 s in a network read with no run open |
| [google-bill-as-built.md](google-bill-as-built.md) | What does Google bill for the mirror? | $20.60 gross in the 30 days to Wed 12-16, $16.71 of it Cloud Run |
| [platform-facts.md](platform-facts.md) | What do Cloudflare, MotherDuck and TBA offer, at what price and limits? | No Worker holds the dataset (128 MB); containers cost $0.0000025 per GiB-second of memory while awake; TBA webhooks exist, whether score webhooks are enabled is not confirmed |
| [edge-controls-facts.md](edge-controls-facts.md) | How can the API Worker identify clients, limit them and cache answers? | Zone rate-limit rules count by IP only on lower plans; the Rate Limiting binding is approximate per location; a cap on requests in flight needs a Durable Object per client |
| [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md) | Where can the row store be placed, how do writes meet reads inside it, and how can superseded files be removed? | A location hint picks a region, not a city, and an object never moves; a write blocks every other request to the object; R2 lifecycle rules match only a prefix and an age; 130 GB of superseded files cost about $2.22 a month |
| [api-from-sqlite-store.md](api-from-sqlite-store.md) | Can a SQLite row store answer the API fast enough? | Ordinary requests p99 83 to 230 ms, bulk pages 556 ms, worst sort 1.6 s; 33 bulk pages at once finish in 1.9 to 3.1 s; in the answer comparison 17 of 20 real requests were byte-identical |
| [changed-rows-per-publish.md](changed-rows-per-publish.md) | How many rows and files change per publish, and what do clients see while it is written? | About 1,140 rows and 960 files per scored match; writes $18 to $76 and $35 to $122 a competition season; paced in-place writes keep reads normal in 4 of 5 runs |
| [containers-first-attempt.md](containers-first-attempt.md) | Can a container or DuckDB in a Worker serve the API? | DuckDB in a Worker runs out of memory on a bulk page and has a warm lookup p99 of 3.4 s; a container needs an amd64 image and the Containers Edit permission |
| [containers.md](containers.md) | How does a Cloudflare Container start, serve, deploy, sleep and bill? | Ready in 4.8 s median, 8.5 s max; no type answers 33 bulk pages within 5 s; a job container exits when done and bills memory while awake |
| [live-pages-as-built.md](live-pages-as-built.md) | How fresh and how fast are pages of live events as built? | A score reaches a reloading reader in about 3.5 min typical, 8 to 13 min worst; edge hits take 70 to 86 ms on an open connection, revalidations about 50 to 75 ms more |
| [live-page-delivery-options.md](live-page-delivery-options.md) | How can changing data reach pages within the 250 ms target? | Purge by URL fits the Free zone's limits; a purged file is fetched once per location while other requests wait; Cloudflare publishes no guidance for venue traffic |
| [engine-comparison.md](engine-comparison.md) | How do DuckDB over Parquet and SQLite with stored answers compare on the API's queries? | SQLite returns one row in under 1 ms against DuckDB's 18 ms; a naive SQLite sort takes 765 ms for a season's bulk page, sorting row ids first 137 ms |
| [event-calendar-2026.md](event-calendar-2026.md) | How many match days, and days on which an event is live, did 2026 have? | 128 match days (48 in the competition season, at most 38 events on one; 80 offseason) and 243 days on which an event is live; 237 days without an event |

The scripts of the engine comparison and the event calendar are in [scripts](scripts/).

## Figures the design uses and where each comes from

Section names are the design's. "Derived" means computed in the design from the figures
named; "design choice" means a value the design sets rather than measures. Other documents of
the repository are linked where a figure comes from one.

### Summary

| Figure | Source |
|---|---|
| API 99th percentile 3.8 to 30.7 s by route family | [latency-lines-as-built.md](latency-lines-as-built.md): `team_year` 3.8 s up to `team` 30.7 s |
| 83 to 230 ms in a test without load; target 2 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 rows a, b and the first row d |
| 33 bulk pages: last answer after 39 s | [latency-lines-as-built.md](latency-lines-as-built.md), slowest requests (39.2 s, Wed 12-16 06:51 PT) |
| Last answer after about 3 s; another client waits at most about 0.3 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 e (1.9 to 3.1 s); derived: 4 bulk pages × about 75 ms |
| Stalls of 16 to 20 s at a deploy; up to 503 s during a full run | [project-history.md](project-history.md), section 1 |
| In one test run of five, a lookup slowed to 1.4 s and a bulk page to 4.0 s | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q2 (run 2 of the paused set) |
| About 3.5 min typical, 8 min worst, 12 min behind a full run of 261 s | [live-pages-as-built.md](live-pages-as-built.md), section 3; 12 min derived with the 261 s full run ([project-history.md](project-history.md), section 4) |
| About 1 min typical, 4 min worst, 8 min behind a full run of 261 s | Derived: the design's lateness table |
| The edge expected to hold a live event's file until the next publish; phase 1 tests it | [live-page-delivery-options.md](live-page-delivery-options.md), sections 1 and 2 (documentation); design choice (the test) |
| A change of an event's teams not asked about; within 2 hours | [as-built-for-phasing.md](as-built-for-phasing.md), Short answer 2 and section 1 (a); design choice (asking every 2 hours) |
| 70 to 86 ms when held; about 50 to 75 ms more when not | [live-pages-as-built.md](live-pages-as-built.md), Short answer 4 and section 4 |
| $25.60 in an offseason month: $20.60 at Google and the $5 plan | [google-bill-as-built.md](google-bill-as-built.md) (30 days to Wed 12-16); [platform-facts.md](platform-facts.md), section 6 |
| $5 to $15; $50 to $161 and $44 to $101; $19 to $48; $33 at the middle | Derived; see "Cost through the year" below |
| $50 a month budget; the yearly average under it across its range | The budget is a statement of Wed 12-16 not recorded in this folder; the average's top is $48 |

### What you need to do

| Figure | Source |
|---|---|
| The deploy token reads the zone's analytics and security settings and is refused a purge and the cache rules | [as-built-for-phasing.md](as-built-for-phasing.md), "Zone settings read Wed 2026-12-16" |
| A second Cloudflare account for the legacy address | [as-built-for-phasing.md](as-built-for-phasing.md), section 4; [project-history.md](project-history.md), section 3 |

### Terms

| Figure | Source |
|---|---|
| The server: one Python process on Cloud Run that answers the API and runs the pipeline | [server-as-built.md](server-as-built.md), Summary and section 1 |
| The row store runs in one location and answers one request at a time | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), sections 1 and 3; [api-from-sqlite-store.md](api-from-sqlite-store.md), Q2 and Q3 e |
| Partial run 10 to 51 s | [live-pages-as-built.md](live-pages-as-built.md), Short answer 3 and section 3 |
| Full run 87 s median and 503 s longest (30 days to Tue 12-15); 261 s the slowest in the run lines | [project-history.md](project-history.md), section 4 |
| The one kind that needs 8 GiB | [project-history.md](project-history.md), Short answer and section 4 |
| Week 1: 2,401 of 18,164 competition matches | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b; [event-calendar-2026.md](event-calendar-2026.md) |
| Live from 14 hours before to 84 hours after | [live-pages-as-built.md](live-pages-as-built.md), section 1 (`live_while_unsettled`) |
| A bulk page is 1,000 rows, the API's maximum | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q4 (`limit` 1 to 1000) |

### What is wrong as of Wed 12-16

| Figure | Source |
|---|---|
| 33 bulk pages, last waited 39 s, Wed 12-16 06:51 PT | [latency-lines-as-built.md](latency-lines-as-built.md), slowest requests |
| 90th percentile 140 s with a run open (30 days to Tue 12-15) | [project-history.md](project-history.md), section 1 |
| Full runs of 479 and 503 s, Fri 12-11 | [project-history.md](project-history.md), section 1 |
| Stalls of 15 to 33 s with no run open | [latency-lines-as-built.md](latency-lines-as-built.md), stalls in `ssl.py … read` |
| Median 37.6 s over 108 starts; 16 to 20 s at every deploy | [project-history.md](project-history.md), section 1 |
| Tue 12-15 17:50 to Wed 12-16 10:40 PT, 32,206 requests, median 0.13 s, 90th 0.40 s, 99th 19.1 s | [latency-lines-as-built.md](latency-lines-as-built.md), `public API` row |
| 99th percentile 3.8, 17.8, 24.9, 29.6 and 30.7 s | [latency-lines-as-built.md](latency-lines-as-built.md), `team_year`, `team_event`, `match`, `event`, `team` rows |
| 650,293 requests in the 30 days to Tue 12-15; 31,000 on the busiest day | [the API latency report](../2026-12-15-api-latency/api-latency.md), "The answer"; [the request counts](../2026-12-15-api-latency/analysis-output.txt), per day (Fri 11-20, 30,633) |
| Two user agents make 90% (331,606 and 251,865) | [the request counts](../2026-12-15-api-latency/analysis-output.txt), clients (89.7% of 650,293) |
| Bulk pages all at once every 35 s; same event every 15 s | [the API latency report](../2026-12-15-api-latency/api-latency.md), the table of options; [project-history.md](project-history.md), section 1 |
| The tick asks about the list of events and, for each event within its dates, its matches, rankings and alliances; every five minutes while an event is within its dates, hourly otherwise; an event's teams only for offseason events its filters dropped; a partial run keeps the stored teams | [as-built-for-phasing.md](as-built-for-phasing.md), Short answer 1 and 2, section 1 |
| A correction to a settled event arrives only inside another partial run more than 24 hours later; past seasons one a day, each about monthly | [as-built-for-phasing.md](as-built-for-phasing.md), Short answer 3 and section 1 (the daily tier) |

### The design

| Figure | Source |
|---|---|
| 5.8 MB bulk page of matches; about 75 ms inside the row store | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 (Worker→row store median 74 ms over matches bulk pages) and Q5 item 4 |
| 33 at once needed 15.7 s in a Python container; 39 s as built | [containers.md](containers.md), section 2 (`standard-2`); [latency-lines-as-built.md](latency-lines-as-built.md) |
| Eastern North America; Atlanta, Miami, Dulles, Newark or Chicago; never moves; no copies elsewhere | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), sections 1 and 2 |
| Python in a Worker starts in about a second | [platform-facts.md](platform-facts.md), section 2 (1,027 ms mean) |
| 12 routes, 12 query shapes | [server-as-built.md](server-as-built.md), sections 2 and 3 |
| The cache's publish number, read at most every 5 seconds | Design choice |
| The failure check reads the failure record in the private R2 bucket | [server-as-built.md](server-as-built.md), sections 2 and 7 |
| Cap of 4, wait up to 30 s, budget of 600 a minute; the limits log | Design choices |
| 24 to 33 bulk pages, about 50 a minute; 7.7 and 5.8 requests a minute | [project-history.md](project-history.md), section 1; [edge-controls-facts.md](edge-controls-facts.md), section 2 (41 to 57 per 60 s); derived from [the request counts](../2026-12-15-api-latency/analysis-output.txt) (331,606 and 251,865 over 30 days) |
| Answered 4 at a time, last after about 3 s; at most 4 bulk pages, about 0.3 s | Derived from [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 and Q3 e |
| Twelve times the heaviest pattern | Derived: 600 ÷ 50 |
| Zone rules count by IP only, block for 10 s; per-minute count approximate per location | [edge-controls-facts.md](edge-controls-facts.md), sections 2 and 3 |
| 8 GiB; out of memory at 2 and 4 GiB | [project-history.md](project-history.md), sections 3 and 4 |
| Watcher: every minute, every 5 minutes, every 2 hours; what counts as a change; when matches count as played | Design choices; what the tick asks as built: [as-built-for-phasing.md](as-built-for-phasing.md), section 1 |
| In about 1 min, 4 min at worst, 8 min behind a full run of 261 s; within about 8 min; within about 2 hours | Derived from the lateness table and the cadence |
| The three daily jobs that remain; the nightly listing ends | [as-built-for-phasing.md](as-built-for-phasing.md), section 6 |
| A record of what was last sent to the row store | [as-built-for-phasing.md](as-built-for-phasing.md), Short answer 5 and section 3 |
| 40,000 rows in about 5 s; about 0.4 s for 4,000 rows; 200 old and 800 new rows | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q2 (4.5 to 5.5 s with 50 ms pauses; 0.4 s estimated) |
| A token in the pipeline container that may only purge the zone's cache | Design choice; the purge permission: [as-built-for-phasing.md](as-built-for-phasing.md), "Zone settings read Wed 2026-12-16" |
| About 16 purged addresses; the other 930 or so under new addresses | [as-built-for-phasing.md](as-built-for-phasing.md), section 2, address patterns; [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c |
| The Free zone plan; 800 purged addresses a second; no price stated | [as-built-for-phasing.md](as-built-for-phasing.md), "Zone settings read Wed 2026-12-16"; [live-page-delivery-options.md](live-page-delivery-options.md), section 2 |
| A write makes every other request wait (documented); 4 runs of 5; 1.4 s and 4.0 s | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 3; [changed-rows-per-publish.md](changed-rows-per-publish.md), Q2 |
| Two row stores: writes $36 to $152 against $18 to $76; 3.5 GB inside 5 GB; a pointer | Derived: twice $18 to $76; [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 4 |
| The rule for two row stores: largest batch under 10 s, 99th percentile of test reads over 1 s | Design choice (1 s is half the 2 s target) |
| Two row stores add about $64 a competition season after the included rows | Derived: the high-end rows doubled, 2 × 63.9 = 127.8 million in the first competition month, 77.8 million charged, less the 13.9 million charged for one row store |
| About 930 superseded files after one scored match | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c (about 905 team files of about 960) |
| The nightly listing: Google's store and part of R2's; deletes 8 hours after the index stops naming a file; 13 minutes at the 90th percentile, an hour at the longest; failed on six nights from Wed 12-09 at 143,368 objects; never removes R2 files whose Google copy is gone, nor older past-season epochs | [as-built-for-phasing.md](as-built-for-phasing.md), section 2 (808 s and 3,600 s) |
| R2 lifecycle rules match a prefix and an age only | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 5 |
| Removal in May a week after the championship and in December, against the index in force and the index of 7 days before; 8 hours as built | Design choices; the 8 hours: [as-built-for-phasing.md](as-built-for-phasing.md), section 2 (`BLOB_GRACE`) |
| A listing of 27 million files about $0.12; deletes free | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 6 (1,000 keys a call, Class A $4.50 per million, DeleteObject free) |
| About 130 GB, $2.22 a month, left out of the month figures | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 7 |
| amd64 images; the image built by a GitHub workflow | [containers-first-attempt.md](containers-first-attempt.md), Part 1 Q1; design choice |
| Five scheduled jobs, three secrets | [project-history.md](project-history.md), section 3; [as-built-for-phasing.md](as-built-for-phasing.md), section 6 |
| The uptime monitor calls the server's address at Google | [as-built-for-phasing.md](as-built-for-phasing.md), section 5 |
| 17 of 20 byte-identical; one test fault; two tie orders | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q4 |

### Expected latency: the API

| Figure | Source |
|---|---|
| Los Angeles and San Jose; the test row store in Los Angeles; 50 samples a row | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 |
| 83 to 230 ms; 556 ms; 1.6 s; 1.9 to 3.1 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 rows a to d and e |
| 3.8 to 30.7 s by route family; up to 39 s in the burst | [latency-lines-as-built.md](latency-lines-as-built.md) |
| About 0.75 s alone | [project-history.md](project-history.md), section 1 |
| 3.1 s for a Python container on Cloudflare | [containers.md](containers.md), section 2 (`standard-2` sortall, client time p99 3,120 ms) |
| About 75 ms a bulk page; 1.2 to 2.1 s for a burst of 33 with smaller pages | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 and Q3 e |
| About 100 ms from the west coast, about 35 ms from the east | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 1 (SJC to `enam` 101 ms, EWR to `enam` 34 ms) |
| Two of 23 first requests slow: 6.8 s and 8.2 s; the other 21 under 1 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q5 item 2; [changed-rows-per-publish.md](changed-rows-per-publish.md), Q3 |
| DuckDB in a Worker: out of memory on a bulk page; warm lookup p99 3.4 s | [containers-first-attempt.md](containers-first-attempt.md), Part 2 |
| Engine table: 18, 139, 49, 97, 1,365 ms; under 1, under 1, 5, 765, 12,919 ms; 137 and 239 to 1,130 ms | [engine-comparison.md](engine-comparison.md) |
| 407 MB; 1.5 GB; 1.75 GB of 10 GB; a season about 0.1 GB | [containers-first-attempt.md](containers-first-attempt.md), introduction; [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 |

### Expected latency: pages

| Figure | Source |
|---|---|
| 250 ms target | [the page load report](../2026-12-11-page-load-performance/page-load-performance.md) |
| 23 to 201 KB as sent | [live-pages-as-built.md](live-pages-as-built.md), Short answer 1 and section 1 |
| Wed 12-16 17:59 to 18:13 PT, 239 requests; the four files | [live-pages-as-built.md](live-pages-as-built.md), section 4 |
| Held 70 to 86 ms median, 99 to 117 ms 90th; expired 124 to 146 ms and 163 to 179 ms | [live-pages-as-built.md](live-pages-as-built.md), section 4, "Beyond TLS" of the HIT and REVALIDATED rows |
| 60-second edge copy | [live-pages-as-built.md](live-pages-as-built.md), sections 1 and 3 |
| After a purge one fetch per location, others wait about 50 to 75 ms; R2 about one request per location per publish | [live-page-delivery-options.md](live-page-delivery-options.md), sections 2 and 3; [live-pages-as-built.md](live-pages-as-built.md), Short answer 4 |
| Lateness as built: 150 s / 300 s; 261 s behind a full run; 30 s / 51 s; 0 to 30 s / 60 s; 60 s page reuse | [live-pages-as-built.md](live-pages-as-built.md), section 3; 261 s: [project-history.md](project-history.md), section 4 |
| Lateness designed: 30 s / 60 s; 51 s and 261 s behind a run under way; 5 s / 10 s; 60 s page reuse | Design choices and derived from the same sources |
| Behind the longest full run, 503 s: about 16 and 12 min | Derived: 300 + 503 + 51 + 60 + 60 s as built and 60 + 51 + 503 + 51 + 10 + 60 s designed; 503 s: [project-history.md](project-history.md), section 4 |
| A tick that finds a run under way is skipped | [live-pages-as-built.md](live-pages-as-built.md), section 3 |
| A partial run recomputes the season in 10 to 51 s | [live-pages-as-built.md](live-pages-as-built.md), Short answer 3 |
| Bot fight mode off, security level medium, managed rules on; no Cloudflare guidance for venue traffic | [as-built-for-phasing.md](as-built-for-phasing.md), "Zone settings read Wed 2026-12-16"; [live-page-delivery-options.md](live-page-delivery-options.md), section 3 |

### Cost through the year

| Figure | Source |
|---|---|
| 48 match days, 212 events, 38 at most; 80 match days, 129 events, 16 at most, median 2; 237 days | [event-calendar-2026.md](event-calendar-2026.md) |
| 2 months of about 24 match days, 7 of about 11, 3 with none | Derived from [event-calendar-2026.md](event-calendar-2026.md) |
| Live 84 hours after the last match day | [live-pages-as-built.md](live-pages-as-built.md), section 1 |
| Workers Paid $5, 10 million requests; about 0.65 million API requests a month | [platform-facts.md](platform-facts.md), section 6; [the API latency report](../2026-12-15-api-latency/api-latency.md) |
| Row store stored: nothing, 1.75 GB inside 5 GB | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 and Q3 |
| Durable Object time $0 to $8 | [edge-controls-facts.md](edge-controls-facts.md), section 4; [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 4 (two objects busy all month: $3.10) |
| Container $1.06 to $2.07 for 14 hours; $0.076 and $0.148 an hour; $3.55 for 24 hours busy | Derived from [platform-facts.md](platform-facts.md), section 1 prices, for 8 GiB and the 16 GB disk of `standard-3` |
| Container on other days up to $2 a month | Estimate, labelled as one |
| Row store writes $18 to $76 at list price; prepared file writes $35 to $122; $1 and $4.50 per million | [changed-rows-per-publish.md](changed-rows-per-publish.md), Short answer and Q1 1c; [platform-facts.md](platform-facts.md), section 6 |
| Row store writes $0 to $14 charged after the plan's 50 million rows a month; first competition month about 64 million rows, second about 12 million | Derived: week 1 plus half of weeks 2 to 8 and of the offseason million; 50 million included: [api-from-sqlite-store.md](api-from-sqlite-store.md), Q2 |
| Files a competition month: $20 to $84 with week 1, $14 to $38 without | Derived: week 1's files plus half of weeks 2 to 8, at $4.50 per million |
| Offseason writes under $1 a year; about ten files an offseason match | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c; [live-pages-as-built.md](live-pages-as-built.md), section 6 |
| Up to $2.22 a month for superseded files | [placement-and-cleanup-facts.md](placement-and-cleanup-facts.md), section 7 |
| 1,140 rows at the median, 1,310 on average, 820 of 3,835 team rows; about 960 files, about 930 of them team files | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b and 1c |
| Week 1: about 20,000 rows and about 4,000 files a publish | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b (estimated); files derived from its season totals |
| Write parts: 2,500 and 360 publishes; 17,400 and 2,600; about 4,000 rows and 2,500 files a six-match publish; 1 million rows for offseason and reprocessing; totals 18 and 76 million rows, 7.7 and 27 million files | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c |
| A season of about 20,000 scored matches; 2026 had 18,164 | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c; [event-calendar-2026.md](event-calendar-2026.md) |
| Month parts and totals ($5 to $15, $17 to $38, $50 to $161, $44 to $101); the year $228 to $573; average $19 to $48; $33 at the middle | Derived from the rows above |
| $25.60 in an offseason month: Cloud Run $16.71, storage $2.78, registry and build $1.02, scheduler $0.09, and $5 | [google-bill-as-built.md](google-bill-as-built.md); [platform-facts.md](platform-facts.md), section 6 |
| A competition month as built also pays $14 to $84 of prepared file writes | Derived: the month file figures above; the files are written as built ([as-built-for-phasing.md](as-built-for-phasing.md), section 3) |

### How it is built and rolled out

| Figure | Source |
|---|---|
| No match between Sat 12-19 and the competition season | [event-calendar-2026.md](event-calendar-2026.md) (the last offseason event ends Sat 12-19) |
| The pipeline's own calls go through the public API address | [as-built-for-phasing.md](as-built-for-phasing.md), Short answer 6 and section 4 |
| Phase 1: the row store filled from the pipeline tables; a replayed competition day; an edge copy shown to last until purged, once the token may purge | Design choices; the token's refusal: [as-built-for-phasing.md](as-built-for-phasing.md), "Zone settings read Wed 2026-12-16"; TBA's stored data: [as-built-for-phasing.md](as-built-for-phasing.md), section 1 (the TBA cache) |
| Phase 1: the sending step lengthens a run and the server stalls meanwhile | [server-as-built.md](server-as-built.md), Summary item 2 |
| Phase 2: copy requests in the background; exclude the pipeline's own calls | [as-built-for-phasing.md](as-built-for-phasing.md), section 4 |
| Phase 2: 3 days of real traffic | Design choice |
| Phase 4: up to four hours of interruption; seven days to go back | Design choices |
| Phase 5: new scores about 2.5 minutes sooner; team changes within 2 hours | Derived: about 3.5 min as built against about 1 min designed; the two-hour asking |

### Maintenance over time

| Figure | Source |
|---|---|
| 3,093 lines: 768 routes, 790 DuckDB reads, 1,535 row models | Counted from the repository: `backend/src/api` less `backend.py`, `backend/src/db_duckdb`, `backend/src/db/models` |
| 12 query shapes | [server-as-built.md](server-as-built.md), section 3 |

### Backlog

| Figure | Source |
|---|---|
| 20,000 open pages every 15 s, about 1,300 requests a second | Derived: 20,000 ÷ 15 |
| Announcing: cents a day; about 20 s to reconnect | [live-page-delivery-options.md](live-page-delivery-options.md), section 4 |
| 407 MB to about 1.5 GB; 25 seasons | [containers-first-attempt.md](containers-first-attempt.md), introduction; [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 |
| No product that issues keys with limits on this plan | [edge-controls-facts.md](edge-controls-facts.md), section 7 |
| Serving container: up to $136 of charged writes; 243 days; $442 to $863 against $171 to $401 | [event-calendar-2026.md](event-calendar-2026.md); derived: $122 of files + $13 of charged rows; $1.82 to $3.55 × 243; and $35 to $135 of charged writes + $1.06 to $2.07 × 128 |
| A team's file without the current season's ranks: about 30 files a match, not 960; about 930 are files of teams whose rank moved | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c (about 905 `team/{n}` files); [live-pages-as-built.md](live-pages-as-built.md), section 6 |
| 10 to 51 s partial run | [live-pages-as-built.md](live-pages-as-built.md), section 3 |
| Ranks and the normalised rating worked out when read: about 30 to 100 rows | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1d |

### Found along the way

| Figure | Source |
|---|---|
| 2027 teams table: 352 teams, 28 versions, 12 pairs a minute apart | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1a |
| `/v3/year` 5xx to 28.5% of 165 requests | [latency-lines-as-built.md](latency-lines-as-built.md), `year` row |
| The fallback guard's pinned counts: 14 unclassified sites | [as-built-for-phasing.md](as-built-for-phasing.md), section 7 (`baseline` 14) |
