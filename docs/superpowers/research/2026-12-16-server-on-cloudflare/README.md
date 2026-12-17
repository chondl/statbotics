# Research behind the server-on-Cloudflare design

The measurements and research behind
[the design of the mirror's server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md),
made Wed 2026-12-16 (Pacific). Each file states what was measured, how, and when.

**Vantage point and its limits.** Every client-side figure was measured from one aarch64 Linux
machine on a home cable connection in California, with Cloudflare answering from Los Angeles,
San Jose and now and then Seattle or Portland. Latency for clients elsewhere, load in a
competition season and real write volumes were not measured; the test resources
(`spike-statbotics-…`) ran for a few hours with no other traffic and were removed after the
work.

## Files

| File | The question it answers | Main findings |
|---|---|---|
| [project-history.md](project-history.md) | What do the project's records say about the server as of Wed 12-16? | The API's tail is structural (one thread, pipeline in the same process); a new instance's first request takes a median 37.6 s; a full run needs 8 GiB |
| [server-as-built.md](server-as-built.md) | How does the server work, read from the code? | 12 public routes over 12 query shapes, all on one event-loop thread; the reload of the pipeline tables and the cold load run inside requests; everything but the storage client runs unchanged in a Linux container |
| [latency-lines-as-built.md](latency-lines-as-built.md) | What did the server's own latency lines record, Tue 12-15 to Wed 12-16? | 32,206 public API requests, 99th percentile 19.1 s; 33 bulk pages at Wed 12-16 06:51 PT, the last after 39.2 s; stalls of 15 to 33 s in a network read with no run open |
| [google-bill-as-built.md](google-bill-as-built.md) | What does Google bill for the mirror? | $20.60 gross in the 30 days to Wed 12-16, $16.71 of it Cloud Run |
| [platform-facts.md](platform-facts.md) | What do Cloudflare, MotherDuck and TBA offer, at what price and limits? | No Worker holds the dataset (128 MB); containers cost $0.0000025 per GiB-second of memory while awake; TBA webhooks exist, whether score webhooks are enabled is not confirmed |
| [edge-controls-facts.md](edge-controls-facts.md) | How can the API Worker identify clients, limit them and cache answers? | Zone rate-limit rules count by IP only on lower plans; the Rate Limiting binding is approximate per location; a cap on requests in flight needs a Durable Object per client |
| [api-from-sqlite-store.md](api-from-sqlite-store.md) | Can a SQLite row store answer the API fast enough? | Ordinary requests p99 83 to 230 ms, bulk pages 556 ms, worst sort 1.6 s; 33 bulk pages at once finish in 1.9 to 3.1 s; in the answer comparison 17 of 20 real requests were byte-identical |
| [changed-rows-per-publish.md](changed-rows-per-publish.md) | How many rows and files change per publish, and what do clients see while it is written? | About 1,140 rows and 960 files per scored match; writes $18 to $76 and $35 to $122 a competition season; paced in-place writes keep reads normal in 4 of 5 runs, staging stalls them up to 9.9 s |
| [containers-first-attempt.md](containers-first-attempt.md) | Can a container or DuckDB in a Worker serve the API? | DuckDB in a Worker runs out of memory on a bulk page and has a warm lookup p99 of 3.4 s; a container needs an amd64 image and the Containers Edit permission |
| [containers.md](containers.md) | How does a Cloudflare Container start, serve, deploy, sleep and bill? | Ready in 4.8 s median, 8.5 s max; no type answers 33 bulk pages within 5 s; a warm-then-switch hand-off deploys with no errors (public beta policy) |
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
| Last answer after 1.9 to 3.1 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 e |
| Another client waits at most about 0.3 s | Derived: 4 bulk pages × at most about 75 ms ([api-from-sqlite-store.md](api-from-sqlite-store.md), Q3) |
| Stalls of 16 to 20 s at a deploy; up to 503 s during a full run | [project-history.md](project-history.md), section 1 |
| In one test run of five, a lookup slowed to 1.4 s and a bulk page to 4.0 s | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q2 (run 2 of the paused set) |
| About 3.5 min typical, 8 min worst, 12 min behind a full run | [live-pages-as-built.md](live-pages-as-built.md), Short answer 3 and section 3 |
| About 1.25 min typical, 3 min worst, 7.5 min behind a full run | Derived: the design's lateness table |
| 70 to 86 ms when held; about 50 to 75 ms more when not | [live-pages-as-built.md](live-pages-as-built.md), Short answer 4 and section 4 |
| $25.60: $20.60 at Google and the $5 plan | [google-bill-as-built.md](google-bill-as-built.md); [platform-facts.md](platform-facts.md), section 6 |
| $5 to $15; $63 to $211 and $50 to $113; $21 to $53; $37 at the middle | Derived; see "Cost through the year" below |
| $50 a month budget; $3 over at the very top | The budget is a statement of Wed 12-16 not recorded in this folder; $53 − $50 = $3 |

### Terms

| Figure | Source |
|---|---|
| Partial run 10 to 51 s | [live-pages-as-built.md](live-pages-as-built.md), Short answer 3 and section 3 |
| Full run 87 s median, 503 s longest (30 days to Tue 12-15) | [project-history.md](project-history.md), section 4 (Cloud Run request log) |
| Full run 261 s for the slowest in the run lines | [live-pages-as-built.md](live-pages-as-built.md), section 3, and [project-history.md](project-history.md), section 4 (run lines: full 261 s, trailing 280 s) |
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
| 650,293 requests in the 30 days to Tue 12-15 | [the API latency report](../2026-12-15-api-latency/api-latency.md), "The answer" |
| 31,000 on the busiest day | [the request counts](../2026-12-15-api-latency/analysis-output.txt), per day (Fri 11-20, 30,633) |
| Two user agents make 90% (331,606 and 251,865) | [the request counts](../2026-12-15-api-latency/analysis-output.txt), clients (89.7% of 650,293) |
| Bulk pages all at once every 35 s; same event every 15 s | [the API latency report](../2026-12-15-api-latency/api-latency.md), the table of options; [project-history.md](project-history.md), section 1 |

### The design

| Figure | Source |
|---|---|
| 5.8 MB bulk page of matches | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 and Q5 item 4 |
| About 75 ms inside the row store | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3: Worker→row store median 74 ms over matches bulk pages (72 to 82 ms per full page, 36 ms for the shorter last page); in the burst, 33 pages in 1.2 to 2.1 s |
| 33 at once needed 15.7 s in a Python container; 39 s as built | [containers.md](containers.md), section 2 (`standard-2`); [latency-lines-as-built.md](latency-lines-as-built.md) |
| Python in a Worker starts in about a second | [platform-facts.md](platform-facts.md), section 2 (1,027 ms mean) |
| 12 routes, 12 query shapes | [server-as-built.md](server-as-built.md), sections 2 and 3 |
| The cache's publish number; queue wait up to 30 s; caps and budgets | Design choices |
| 8 GiB; out of memory at 2 and 4 GiB | [project-history.md](project-history.md), sections 3 and 4; [server-as-built.md](server-as-built.md), section 4 |
| Watcher: every minute (between the schedule's first and last match times, or 08:00 to 20:00 without a schedule), every 15 minutes, a few times a day | Design choices; TBA's conditional requests: [platform-facts.md](platform-facts.md), section 9 |
| 1.25 min, 3 min worst, 7.5 min behind a full run; within about 16 min | Derived: the lateness table; 15 min + a partial run + the page's 15 s |
| 40,000 rows in about 5 s; about 0.4 s for 4,000 rows | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q2 (4.5 to 5.5 s with 50 ms pauses; 0.4 s estimated) |
| About 16 purged addresses; the other 930 or so files under new addresses | [live-pages-as-built.md](live-pages-as-built.md), sections 1 and 6 (which files have fixed addresses); [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c (about 960 files a match) |
| 800 purged addresses a second; no price stated | [live-page-delivery-options.md](live-page-delivery-options.md), section 2 |
| Five scheduled jobs, three secrets | [project-history.md](project-history.md), section 3 |
| 17 of 20 byte-identical; one test fault; two tie orders | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q4 |

### Expected latency: the API

| Figure | Source |
|---|---|
| Los Angeles and San Jose; 50 samples a row | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 |
| 83 to 230 ms; 556 ms; 1.6 s; 1.9 to 3.1 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 rows a to d and e |
| 3.8 to 30.7 s by route family; up to 39 s in the burst | [latency-lines-as-built.md](latency-lines-as-built.md) |
| About 0.75 s alone | [project-history.md](project-history.md), section 1 |
| 3.1 s for a Python container on Cloudflare | [containers.md](containers.md), section 2 (`standard-2` sortall, client time p99 3,120 ms) |
| About 75 ms a bulk page; 1.2 to 2.1 s for the 33 | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 and Q3 e (inside Cloudflare 1,176 to 2,111 ms) |
| At most 4 bulk pages, at most about 0.3 s | Derived |
| Two of 23 first requests slow: 6.8 s after 3.5 idle minutes, 8.2 s after 4.7 idle hours; the other 21 under 1 s | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q5 item 2 (8 first requests); [changed-rows-per-publish.md](changed-rows-per-publish.md), Q3 (15 first requests) |
| 40,000 rows paced: 4 of 5 normal, at most 509 ms and 1.7 s; fifth 1.4 s and 4.0 s; unpaced median 442 ms | [changed-rows-per-publish.md](changed-rows-per-publish.md), Short answer and Q2 |
| DuckDB in a Worker: out of memory on a bulk page; warm lookup p99 3.4 s | [containers-first-attempt.md](containers-first-attempt.md), Part 2 |
| Engine table: 18, 139, 49, 97, 1,365 ms; under 1, under 1, 5, 765, 12,919 ms; 137 and 239 to 1,130 ms | [engine-comparison.md](engine-comparison.md) |
| 407 MB; 1.5 GB; 1.75 GB of 10 GB | [containers-first-attempt.md](containers-first-attempt.md), introduction; [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 |
| A season adds about 0.1 GB | Derived from [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 (2026's answers about 0.12 GB of JSON; 1.75 GB over 25 seasons is 0.07 GB) |

### Expected latency: pages

| Figure | Source |
|---|---|
| 250 ms target | [the page load report](../2026-12-11-page-load-performance/page-load-performance.md) |
| 23 to 201 KB as sent | [live-pages-as-built.md](live-pages-as-built.md), Short answer 1 and section 1 |
| Wed 12-16 17:59 to 18:13 PT, 239 requests; the four files | [live-pages-as-built.md](live-pages-as-built.md), section 4 |
| Held 70 to 86 ms median, 99 to 117 ms 90th | [live-pages-as-built.md](live-pages-as-built.md), section 4, "Beyond TLS" of the four HIT rows |
| Expired 124 to 146 ms median, 163 to 179 ms 90th | [live-pages-as-built.md](live-pages-as-built.md), section 4, "Beyond TLS" of the REVALIDATED rows |
| 60-second edge copy | [live-pages-as-built.md](live-pages-as-built.md), sections 1 and 3 |
| After a purge one fetch per location, others wait about 50 to 75 ms; R2 about one request per location per publish | [live-page-delivery-options.md](live-page-delivery-options.md), sections 2 and 3; [live-pages-as-built.md](live-pages-as-built.md), Short answer 4 |
| Lateness as built: 150 s / 300 s; 261 s behind a full run; 30 s / 51 s; 0 to 30 s / 60 s; 60 s page reuse; totals | [live-pages-as-built.md](live-pages-as-built.md), section 3 |
| Lateness designed: 30 s / 60 s; 51 s behind a partial run; 261 s behind a full run; 5 s / 10 s; 8 s / 15 s; totals | Design choices and derived; 51 s and 261 s from [live-pages-as-built.md](live-pages-as-built.md), section 3 |
| A partial run recomputes the season in 10 to 51 s | [live-pages-as-built.md](live-pages-as-built.md), Short answer 3 |
| No Cloudflare guidance for venue traffic | [live-page-delivery-options.md](live-page-delivery-options.md), section 3 |

### Cost through the year

| Figure | Source |
|---|---|
| 48 match days, 212 events, 38 at most; 80 match days, 129 events, 16 at most, median 2; 237 days | [event-calendar-2026.md](event-calendar-2026.md) |
| 2 months of about 24 match days, 7 of about 11, 3 with none | Derived from [event-calendar-2026.md](event-calendar-2026.md) |
| Live 84 hours after the last match day | [live-pages-as-built.md](live-pages-as-built.md), section 1 |
| Workers Paid $5, 10 million requests | [platform-facts.md](platform-facts.md), section 6 |
| About 0.65 million API requests a month | [the API latency report](../2026-12-15-api-latency/api-latency.md) (650,293 in 30 days) |
| Row store stored: nothing, 1.75 GB inside 5 GB | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 and Q3 |
| Durable Object time $0 to $8 | [edge-controls-facts.md](edge-controls-facts.md), section 4 (one object all month inside the plan; two $3.10 over) |
| Container $1.06 to $2.07 for 14 hours; $0.076 and $0.148 an hour; $3.55 for 24 hours busy | Derived from [platform-facts.md](platform-facts.md), section 1 prices, for 8 GiB and the 16 GB disk of `standard-3` |
| Container on other days up to $2 a month | Estimate, labelled as one |
| Row store writes $18 to $76; prepared file writes $35 to $122; $1 and $4.50 per million | [changed-rows-per-publish.md](changed-rows-per-publish.md), Short answer and Q1 1c; [platform-facts.md](platform-facts.md), section 6 |
| Offseason writes under $1 a year | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c (about 40 rows a match, 6,177 matches); [live-pages-as-built.md](live-pages-as-built.md), section 6 |
| No price stated for a purge | [live-page-delivery-options.md](live-page-delivery-options.md), section 2 |
| 1,140 rows at the median, 1,310 on average, 820 of 3,835 team rows; about 960 files | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b and 1c |
| Week 1: about 20,000 rows (every team, every team's events, every event, the matches played) | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b (estimated) |
| Week 1: about 4,000 files a publish | Derived from the season totals of [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c: (7.7 − 6.25) million ÷ 360 and (27 − 16.7) million ÷ 2,600 |
| Write parts: 2,500 and 360 publishes; 17,400 and 2,600; about 4,000 rows and about 2,500 files a six-match publish; 1 million for offseason and reprocessing | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c |
| Write totals: 18 and 76 million rows; 7.7 and 27 million files | Derived; the same totals are in [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1c |
| 50 million written rows included | [api-from-sqlite-store.md](api-from-sqlite-store.md), Q2; [changed-rows-per-publish.md](changed-rows-per-publish.md), Short answer |
| Month parts and totals; the year $247 to $635; average $21 to $53; $37 at the middle | Derived from the rows above |
| $25.60: Cloud Run $16.71, storage $2.78, registry and build $1.02, scheduler $0.09, and $5 | [google-bill-as-built.md](google-bill-as-built.md); [platform-facts.md](platform-facts.md), section 6 |
| Ranks and the normalised rating worked out when read: about 30 to 100 rows | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1d |

### Maintenance over time

| Figure | Source |
|---|---|
| 3,093 lines: 768 routes, 790 DuckDB reads, 1,535 row models | Counted from the repository: `backend/src/api` less `backend.py`, `backend/src/db_duckdb`, `backend/src/db/models` |
| 12 query shapes | [server-as-built.md](server-as-built.md), section 3 |

### Choices 1 to 7

| Figure | Source |
|---|---|
| Up to 38 events | [event-calendar-2026.md](event-calendar-2026.md) |
| Writes $53 to $198 a competition season | Derived: $18 + $35 and $76 + $122 |
| 128 match days; 243 days on which an event is live | [event-calendar-2026.md](event-calendar-2026.md) |
| Container $1.06 to $2.07 a day, $136 to $265 a year; $1.82 to $3.55 a day, $442 to $863 a year | Derived: the hourly figures × 14 h × 128 days, and × 24 h × 243 days |
| Writes and container together $189 to $463 | Derived: $53 + $136 and $198 + $265 |
| 48 million requests, about $14.40 | Derived: 20,000 pages × 2,400 requests; $0.30 per million from [platform-facts.md](platform-facts.md), section 6 |
| Hand-off: 0 errors in about 480 requests, 1.4 s longest wait, public beta | [containers.md](containers.md), section 3b |
| 5 to 9 s for a start | [containers.md](containers.md), section 1 (ready 4.8 s median, 8.5 s max) |
| Home page asks again every 60 s; reuse within a minute | [live-pages-as-built.md](live-pages-as-built.md), section 2 |
| Lateness under choice 2: about 4 min; 1.25 and 3 min; 1.1 and 2.8 min | Derived from the lateness table |
| 1,300 requests a second from one venue | Derived: 20,000 pages ÷ 15 s |
| Announcing: cents; about 20 s to reconnect | [live-page-delivery-options.md](live-page-delivery-options.md), section 4 |
| Choice 3's four columns | Design choices |
| 1,140 and 20,000 rows; 200 old and 800 new; 6 and 9.7 rows written; $110 to $450; 4.0 s; 9.9 s; 0.4 s and 5 s | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1b, 1c and Q2 |
| 407 MB; 1.5 GB; 25 seasons | [containers-first-attempt.md](containers-first-attempt.md), introduction (150 files, six for each of 2002 to 2026); [api-from-sqlite-store.md](api-from-sqlite-store.md), Q1 |
| 7.7 and 5.8 requests a minute | Derived from [the request counts](../2026-12-15-api-latency/analysis-output.txt): 331,606 and 251,865 over 30 days |
| 24 to 33 bulk pages every 35 s, about 50 a minute | [project-history.md](project-history.md), section 1; [edge-controls-facts.md](edge-controls-facts.md), section 2 (41 to 57 per 60 s) |
| Answered 4 at a time, last after about 3 s | Derived from [api-from-sqlite-store.md](api-from-sqlite-store.md), Q3 e |
| 600 and 6,000 a minute; 4 and 16 in flight; twelve times the heaviest pattern | Design choices; 600 ÷ 50 = 12 |
| Zone rules count by IP only and block for 10 seconds | [edge-controls-facts.md](edge-controls-facts.md), section 3 |
| Per-minute count approximate per location | [edge-controls-facts.md](edge-controls-facts.md), section 2 |
| amd64 images; assembled without Docker for the measurements | [containers-first-attempt.md](containers-first-attempt.md), Part 1 Q1; [containers.md](containers.md), section 1 |

### The move and found along the way

| Figure | Source |
|---|---|
| Up to four hours of interruption; seven days | Design choices |
| 2027 teams table: 352 teams, 28 versions, 12 pairs a minute apart | [changed-rows-per-publish.md](changed-rows-per-publish.md), Q1 1a |
| `/v3/year` 5xx to 28.5% of 165 requests | [latency-lines-as-built.md](latency-lines-as-built.md), `year` row |
