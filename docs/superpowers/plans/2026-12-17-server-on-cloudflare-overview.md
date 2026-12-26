# The mirror's server on Cloudflare: overview and where it stands

State as of Wed 2026-12-23 07:15 PT, after the fifteenth ship, the match-day
rehearsal's first real run and the build of the watcher. This page is the whole of
the work in one place: what it is for, what is live, what the evidence says, what is left,
and what waits on the owner. The other documents of the work are detail behind it, listed
in the last section.

## In short

The mirror's server runs at Google: one service that both computes the data (the
**pipeline**) and answers the public API. The work moves it to Cloudflare in six phases,
so that the API is fast and isolated from the pipeline, the cost stays under the budget,
and Google can be removed.

- **Phases 1 and 2 are live.** A new program at Cloudflare, the **API Worker**, holds a
  copy of every row the API can answer, is sent the rows that change, and is compared
  against the server on every real request. No wrong answer is known since the sixth
  ship's fixes.
- **Phase 3's code is live but switched off.** One setting, the **routing switch**,
  decides whether the server or the API Worker answers clients. It still names the
  server, so every real client is still answered by the server and nothing a client or a
  visitor can see has changed. Changing it is the **cutover**.
- **Live since the owner's decisions of Mon 2026-12-21:** the limits on heavy clients act;
  new logging of slow requests, bursts and The Blue Alliance's time-outs; a new stop rule
  for the step that sends rows, with a send limit that follows the routing switch; and the
  rehearsal with its own Worker. The live release is the fifteenth ship
  (`e6689f2d`, Tue 2026-12-22 22:45 to 22:57 PT).
- **The built pipeline is too slow for match days.** The rehearsal's first real run (Tue
  2026-12-22 11:58 to 21:51 PT) passed API latency and row equality, but scores reached
  the API a median 5 min 45 s and at worst 27 min 45 s behind The Blue Alliance (**TBA**).
- **The owner's direction of Tue 2026-12-22 night:** design match days from six
  constraints rather than from the built pipeline (under "What it is for"). The answer is
  **the watcher**, a process in a Cloudflare container that asks TBA every 30 s and
  writes only what changed, started and stopped by a small **starter**. It is built,
  and its output equals the built pipeline's in contained tests and at every point
  reached so far of a whole recorded Saturday run locally. Its design meets five minutes in weeks 2 to 8 on paper, from
  measured parts.
- **Not done:** the watcher is not shipped, and no real rehearsal of it has run. The goal
  is not met until the watcher passes the rehearsal in a Cloudflare container. A last
  review of the code production runs is under way before the ship; the real rehearsal
  follows the ship.
- **Waiting on the owner:** confirming the watcher's choices, the cutover after the
  rehearsal (which now also answers the go-ahead for phases 4 to 6), confirmation of the
  choices made while away, and the legacy token's replacement before the cutover ship.

## Terms

- **A publish** is one run of the pipeline that writes new data: after a scored match,
  after a change in teams, and once a day in **the daily sweep** at about 21:30 PT.
  Outside the competition season most days hold only the daily sweep.
- **A tick** is the built pipeline's five-minute schedule: each tick asks TBA what
  changed, and if anything did, runs a **cycle** (recompute, write the prepared files,
  then the sending step).
- **Prepared files** are the static files the site's pages read.
- **The row store** is the database inside Cloudflare that the API Worker answers from.
- **The watcher** is the process designed to replace the tick: it holds TBA's answers,
  computes the whole season every 30 s with the existing rating code and writes only what
  changed. **The starter** is the small program at Cloudflare that runs it.
- **The sending step** is the part of each publish that sends the changed rows to the row
  store. **The send limit** is the time each send may take (DEPLOY.md calls it the send
  budget), and its **stop rule** decides when to stop so its last calls still fit; **owed
  rows** are rows a send did not fit, sent later by a **payment**, a send of owed rows
  only. A tick holds at most two sends, its publish's and a payment.
- **The primary API address** and **the legacy API address** are the two public
  addresses of the API, one on the mirror's current domain and one kept on its former
  domain for clients that never moved. Each domain is in its own Cloudflare account:
  **the primary account** and **the legacy account**.
- **The test address** reaches the API Worker directly.
- **Equal under ties**: two answers hold the same rows and differ only in the order of
  rows that tie on the sort value.
- **The synthetic test** sends about 6,350 unusual requests to the server and to the API
  Worker, classifies every difference, and measures bursts.
- **The rehearsal** (the match-day rehearsal) has a **local run**, the whole day on one
  machine with stand-ins for every outside service, which proves it runs correctly and
  counts rows, and a **real run** on the real services, from which every timing comes.
- **The failure check** is the mirror's own record of what is failing now.

## What it is for

The requirements the owner set, and what the evidence says of each so far. On Tue
2026-12-22 night the owner restated them as six constraints that every match-day design
starts from: API latency with exact compatibility, pages that read static files only,
data at most five minutes behind TBA in the API and in pages, about $50 a month averaged
over a year, everything on Cloudflare, and team lists and match schedules of upcoming
events shown promptly.

| Requirement | Evidence so far |
|---|---|
| An ordinary API request answers within 2 s at the 99th percentile, a 1,000-row page within 5 s, heavy clients queued | Real requests' copies since the seventh ship (Mon 2026-12-21 02:14 PT): within in every kind with enough requests, 99th percentile 0.21 to 0.36 s. The synthetic test's paced requests in its last whole run (Sun 2026-12-20): ordinary 1.13 s, 1,000-row pages 1.25 s. A sort that reads a whole table takes about 20 s |
| A client that sends a burst does not slow other clients | With the limits acting, five bursts at the test address left another client's lookups at 0.59 s at most. A sort that reads a whole table no longer holds other clients ([the whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md)) |
| Answers identical to upstream Statbotics, so no client changes code | 73,145 real requests compared over the three days of comparison and 14,156 since the seventh ship; every difference explained, the last three by defects of the API Worker fixed in the sixth ship ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md)). The synthetic test's last whole run found no wrong answer; it has not run whole on the live release |
| API reads stay fast while rows are written | Met in the rehearsal's first real run: while a recorded busy Saturday's publishes wrote, ordinary answers 0.26 s and 1,000-row pages 0.74 s at the 99th percentile. The watcher writes far more often; the rehearsal judges it again |
| Pages read static files only | Met as built; the watcher writes the same prepared files and runs no Worker on a page's request |
| Data at most five minutes behind TBA, in the API and in pages (added Tue 2026-12-22) | Not met by the built pipeline: in the rehearsal a score's time to the API had a median of 5 min 45 s and a longest of 27 min 45 s. The watcher's design meets it in weeks 2 to 8 and in week 1 as TBA served it, not in every case (under "The watcher"); not yet shown in a real run |
| Cost at most $50 a month, ideally less | The watcher's design: $39 to $68 a month, $54 at the middle, over the figure (under "The watcher"). The rehearsal's first real run cost about $5 |
| Everything on Cloudflare | The watcher, the starter, the row store, the API Worker and the pages run on Cloudflare; Google still runs the server until the cutover |
| Team lists and match schedules of upcoming events appear promptly | The watcher asks TBA about events within 7 days every 30 s, further-off events less often, every day of the year |
| A way back at every step | Phases 1 and 2 changed nothing a client sees. The cutover is undone by setting the routing switch back and shipping; that has not been exercised. Phase 4 keeps a way back for seven days. Phase 6 has none |

## What a client and a visitor will notice

**A visitor of the site: nothing but fresher data.** Pages read prepared files as
before; after the cutover the watcher writes them within minutes of a score. Two page
features call the API (the filtered match boards of the Records page and
the filtered Upcoming list of the Matches page); after the cutover the API Worker answers
them, with the same content.

**An API client, after the cutover:** the same addresses, the same answers. Four things
differ, each on purpose:

- Rows that tie on the sort value may come in a different order. The server itself
  changes that order from minute to minute, so its pages of a tied sort already overlap
  and drop rows; the API Worker's order is stable.
- A path holding an absurdly large number answers 404; the server answers 500 (a defect
  of the server).
- A redirect for a trailing slash names the public address over `https`; the server's
  names its own internal address over `http` (a defect of the server).
- The paths only the pipeline uses answer 404 at the public addresses. Logs show no
  outside caller of them.

**Limits for heavy clients** act since the eighth ship (Mon 2026-12-21 14:41 PT): one
client may have 4 requests in flight and 600 a minute; a request past that waits in a
queue for up to 30 s, then is refused with a 429. While the server answers clients, the
limits act only on the copies, so no real client has yet waited.

## How it is put together

```mermaid
flowchart TB
    client["API clients, two page features"]
    switch{"Routing switch"}
    server["Server at Google<br/>pipeline and API"]
    worker["API Worker at Cloudflare"]
    store[("Row store")]
    files[("Prepared files")]
    pages["Site pages"]

    client --> switch
    switch -->|"now"| server
    switch -.->|"after the cutover"| worker
    worker --> store
    server -->|"changed rows after each publish"| store
    server -->|"copy of each answer, to compare"| worker
    server --> files
    pages --> files
```

- **The row store** holds every row the API can answer, 433,226 of them, each with its
  finished answer. The API Worker answers from it and from Cloudflare's cache.
- **After each publish** the sending step sends only the rows that changed, after the
  prepared files are written, so a page publish is never delayed by it.
- **The comparison** (phase 2): the API Worker answers a copy of each request itself and
  records any difference from the server's answer.
- **After the cutover** the watcher takes the server's place as the writer of rows and
  prepared files; the API Worker, the row store, the limits and the pages stay as built.

## The six phases

| Phase | What it does | State |
|---|---|---|
| 1 The row store, filled from Google | The row store exists, is filled, and is sent the rows each publish changes | Live since Thu 2026-12-17. Its three out-of-date verification steps are replaced by the owner's decision of Mon 2026-12-21 (under "What stands between now and the cutover") |
| 2 Real requests compared | Every real answer is compared with the API Worker's | Live since Thu 2026-12-17 08:49 PT; still running |
| 3 The API answered by the API Worker | The cutover | Code in the live release, with the routing switch at the server. Cutover not made |
| 4 The pipeline moves to Cloudflare | The pipeline runs in a container at Cloudflare | Not given the go-ahead. The watcher does what this phase was for; it runs only in the rehearsal until the cutover |
| 5 The schedule, the cache clearing and the clean-up | The schedule follows the event calendar, a publish clears the cached copies of files it changed, old files go | Not given the go-ahead. The starter's schedule and the watcher's clearing of changed index files cover the first two |
| 6 Google removed | The Google project is deleted; cannot be undone | Not given the go-ahead; needs the owner's yes |

## The owner's decisions of Mon 2026-12-21 and Tue 2026-12-22, and what was done

| Decision | What was done |
|---|---|
| Tue: the rehearsal uses the storage key production already uses, with guards in code, instead of a new key | Fourteenth ship: a process given a rehearsal setting refuses to start unless its buckets, row store and Sentry project are the rehearsal's own, and the one storage client refuses any bucket but its own. The isolation check passed whole |
| Tue: the API never more than five minutes behind TBA | [The five-minutes page](2026-12-22-api-five-minutes-behind.md) found that no change to the built pipeline meets it in the worst case |
| Tue night: design match days from six constraints, not from the built pipeline | The watcher designed, built and tested; not shipped (under "The watcher") |
| Mon: the limits act before the cutover, each client's state a log line in Sentry | Eighth ship. The line says whether a client was near a limit; a report lists who was queued or refused, and for how long |
| Slow requests, bursts and TBA's time-outs handled by logging | Eighth and ninth ships: a report of real clients' slow requests by cause (the **slow-requests report**); each request's wait for the row store's turn logged; a time-out's cause and duration logged |
| No second row store; real traffic to date adequate | Not built; no further comparison period, though the comparison still runs |
| The heaviest burst at the 5 s line accepted, with tracking | The synthetic test's burst rules restated for acting limits (thirteenth ship) |
| The cutover waits for the rehearsal | Designed, built and shipped in the tenth to thirteenth ships |
| The legacy API address's rate limiting rule removed | Deleted Mon 2026-12-21 12:16 PT; its definition is kept in [the progress file](2026-12-17-server-on-cloudflare-progress.md) |
| Sentry's issues closed, the 2010 failure handled once | Every issue closed with its cause. The 2010 failure is on a list of known failures, and season 2010 was processed again Mon 2026-12-21 21:46 PT; the failure check has passed since |
| The uptime monitor | It already watched the public address; nothing to change |

## The rehearsal

[The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) defines it:
production's own pipeline, fed Sat 2026-03-21 (1,572 scored matches) by a stand-in for
TBA, writing to its own buckets and row store, answered by its own Worker at its
own address, while match-day requests are sent through Cloudflare. The day's four busiest
hours run at the real pace (the **real-pace hours**), the rest at three times it. Its
local runs count the same rows a publish as the staying-current page's model (a median of
4,908 and a peak of 8,475, against 4,200 typical and 7,700 peak).

**The first real run**, Tue 2026-12-22 11:58 to 21:51 PT, judged on the real-pace hours
([the progress file](2026-12-17-server-on-cloudflare-progress.md), "The match-day
rehearsal's first real run, Tue 2026-12-22"):

| Pass rule | Result | What was measured |
|---|---|---|
| 1 Every publish ends before the next is due | fail | Cycles: median 207 s, longest 379 s, against 300 s between ticks; 11 of 48 ticks skipped as busy |
| 2 Answers inside the targets while publishes write | pass | 99th percentile: ordinary 0.26 s, 1,000-row pages 0.74 s; no 429, no 5xx |
| 3 A new score in the API within six minutes (**the third pass rule**) | fail | 332 of 720 scores late; median 5 min 45 s, longest 27 min 45 s |
| 4 The row store equals the pipeline's tables at the end | pass | 121 of 121 tables equal |

In plain words: clients were never slowed by the writing, and the data ended exact. What
limits freshness is the pipeline's own cycle, which often takes most of the five minutes
between ticks and sometimes more. A defect did the most damage: the payment of owed rows
ran after the tick had answered, when the service at Google gets no processor, so three
times it held the pipeline for about half an hour and then sent nothing. The fix of that
defect is in the fifteenth ship. The run cost about $5.

The next real run is of the watcher, in a Cloudflare container, after the watcher ships.
Its pass rules count every change, team lists and schedules included, from the moment it
appears at TBA, and hold it to five minutes in the API and in pages.

## The watcher

[The watcher's design](https://github.com/chondl/statbotics/blob/feature/watcher-join/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md)
replaces the tick for match days. The tick cannot meet five minutes because each cycle
recomputes, writes the prepared files and only then sends rows, once every five minutes
at best.

- **Asking.** One process in a Cloudflare container asks TBA every 30 s about events
  playing or starting within 7 days, and about further-off and recently ended events less
  often, every day of the year.
- **Computing.** Each cycle computes the whole season with the existing rating code,
  unchanged, so its results equal the built pipeline's by construction.
- **Writing.** It writes only the rows and prepared files that changed, the score's own
  first, and clears the changed index files from Cloudflare's cache.
- **The starter** runs the container on watch days (days with an event playing or
  starting soon), decides which watcher may write, asks
  TBA itself on days without play and starts the watcher when something is posted, and
  starts a nightly whole-season pass that checks what is published.

The API Worker, the row store, the limits and the static pages stay as built. The cutover
stays the owner's call, after the rehearsal; production's routing is unchanged until then.

**Measured in real Cloudflare containers** (Wed 2026-12-23 00:30 to 02:55 PT): computing
and rendering end 28 to 54 s after a cycle starts; uploading a busy cycle's 3,674 changed
files took 19 to 65 s; sending a busy stretch's rows 16.5 to 25.3 s; a watcher restarted
mid-cycle was ready in about 100 s. As first built the watcher needed 8 GiB. Two pieces
were then built for what this showed: past seasons held once in a compact form (55 MB
against 2,346 MB; the watcher's peak fell locally from 5.9 GB to about 2.1 GB with
identical rendered bytes), and uploads in a process of their own, 128 at once. Their
effect in a container is not yet measured; the real rehearsal measures it.

**How late a change can be**, worst case on a slow host, against 300 s. The figures rest
on measured parts; the rehearsal must confirm them.

| Case | API | Page freshly loaded | Page inside an open visit |
|---|---|---|---|
| Weeks 2 to 8 | 164 s | 143 s | 203 s |
| Weeks 2 to 8, as first built (before the two pieces) | 226 s | 279 s | 339 s, over |
| Week 1 as TBA served it | 294 s (the score itself 140 s; season-wide rows follow) | 160 s | 220 s |
| Week 1 if TBA already holds later weeks' schedules | about 495 s, over | about 232 s | about 292 s |

**Cost:** $469 to $818 a year, $39 to $68 a month, $54 at the middle, over the $50
figure. Two later improvements (season-wide figures in prepared files of their own, ranks
computed by the API Worker) bring it to $26 to $55 a month. The compact past seasons allow
a smaller container than these figures assume; the figure with it is not yet restated.

**Proof of correctness so far.** Contained tests compare every prepared file, the index
and every table's rows written by the watcher with the built pipeline's publish on the
same answers, over many cycles in one process, a live previous season included. The whole
recorded Saturday (Sat 2026-03-21, 1,572 matches), run locally through the real watcher,
compared equal at all 11 hourly points reached so far: the morning, the busiest hours, a
stretch with the watcher stopped and a deliberate restart; the evening hours and the day's
end are still running. Two independent adversarial reviews of the whole change found 8
high findings between them, among them purges refused whole, the right to write expiring
before its renewal, a watcher without that right able to overwrite the index, a failed
upload never retried, and production's failure check failing at the first ship. All were
fixed with tests, and production's behaviour before the cutover was reviewed as unchanged.
The whole test suite passes on the joined change (2,121 backend, 401 API Worker, 48
starter and 100 pages tests, and the deploy tooling).

**What is not done.** The watcher is not shipped and has had no real rehearsal. A last
review of the code production runs is under way before the ship; after the ship comes the
real rehearsal in a Cloudflare container. The goal is met only when the watcher passes it.

## What stands between now and the cutover

[The plan](2026-12-17-server-on-cloudflare-plan.md) names seventeen conditions. Twelve
are met, among them the three days of real traffic read whole, the share of failed answers
(none), and changing the routing while requests are in flight (650 requests, none
dropped). Two are replaced by the owner's decisions of Mon 2026-12-21:

- **A scored-match publish seen in production** is replaced by the rehearsal passing,
  now with the watcher; the built pipeline's first real run did not pass (above).
- **Phase 1's remaining verification** is replaced: a slow first answer after a quiet
  spell by the slow-requests report; old answers held in Cloudflare's cache by the
  rehearsal's third pass rule; every publish checked by its fourth, with one more check of
  every table as the last act before the cutover.

Three are not met (4, 5 and 16), and one thing closes all three: **the synthetic test run
whole, in its window of 11:00 to 17:00 PT, on the restated rules, and passing.** It has
not yet run whole on the live release. Two of the three are
the synthetic test passing, before and after the last fixes; the third is the timing
verdict, of which only the synthetic test's latency and burst parts are left.

Before the cutover ship, too: the legacy account's token replaced. After it, the cutover
is observed at 1, 24 and 72 hours. The state of each condition with its evidence is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md), "Before the cutover
ship: the conditions on Mon 2026-12-21 night".

## Waiting on the owner

| Item | What it is | Where the backing is |
|---|---|---|
| The watcher's choices | The table "The watcher's choices" below: each with the option the build proceeds on | [The watcher's design](https://github.com/chondl/statbotics/blob/feature/watcher-join/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md), "Choices for the owner" |
| Choices made while away | The next table | The sections linked there |
| The legacy account's API token | Due to be replaced, and still not replaced; the cutover ship uses it. Make a new token with the old one's permissions, store it under the same name, let the next ship's permission step prove it, then revoke the old one | [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md), "Reminders" |
| The cutover | Moving to the watcher and changing the routing switch, once the watcher has passed the rehearsal and the conditions above hold. The watcher moves the pipeline to Cloudflare, which is what phases 4 to 6 were for, so their go-ahead (not given) is now part of this decision; phase 6, deleting the Google project, cannot be undone and still needs its own yes | This page, "What stands between now and the cutover" and "The watcher" |

**Choices made while the owner was away**, each for the owner to confirm or change:

| Chosen | Why, and what it costs | The other option |
|---|---|---|
| The send limit (ninth ship): 15 s a send while the server answers clients; 30 s a send once the API Worker does, so a tick's two sends hold the next cycle about 72 s at most. With it, the new stop rule, which keeps back only what the last calls need (the staying-current page's options A and B) | The staying-current page recommends one 60 s limit for a tick's sends. The two sends can run on different server instances, so one limit could not be shared; 30 s each keeps the tick's total near 60 s. In the model this sends every score at once at central speeds, but at the slowest speeds scores can be up to 14 ticks late (2,831 rows owed at the peak) | 60 s for the publish's send: every score at once at every modelled speed, the next cycle held up to about 102 s. The send limit governs the built pipeline only, until the cutover |
| Known failures recorded once by a person, matched to the exact data, raised again if the data changes | The owner's decision to handle such a failure once; nothing is accepted automatically | Accepting unchanged failures by rule |
| Season 2010 processed again out of turn | The daily sweep would reach it only about Sun 2027-01-10 | Wait for the sweep |
| Week 1's remedy looked at after the cutover | The rehearsal page's reminder; the watcher already sends the score's own rows first | Choose it now |
| Sorts that read a whole table left as built, followed by the slow-requests report (this page's reading of the owner's logging decision) | No real client has sent one | A costed option in [the whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) |
| Seven smaller choices of measurement: the synthetic test's burst rules, its judging of the slowest lookup and its fixed window; "near a limit" and "slow"; the rehearsal's own Worker script and what its comparison of runs leaves out | Each with its reason and alternative in its page | [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md); [the rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md), "The smaller open items"; [the rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md) |

**The watcher's choices**, each written up with its figures in [the watcher's
design](https://github.com/chondl/statbotics/blob/feature/watcher-join/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md),
"Choices for the owner":

| The build proceeds on | What it costs | The other option |
|---|---|---|
| Season-wide figures (ranks, percentiles) written every cycle | $39 to $68 a month, $54 at the middle | Every 120 s: cheaper, but a page inside a visit up to 325 s, over five minutes |
| On days without play the starter asks TBA and starts the watcher when something is posted | A posted team list or schedule reaches a page inside a visit in about 281 s, a thin margin | The watcher running every day: $185 to $270 more a year |
| No standby watcher | A host restart delays changes about 140 s | A standby on watch days: $178 to $251 more a year |
| Asking tiers: further-off events less often | A team list 8 to 60 days out appears in about 9 minutes; a correction at a settled event waits for the nightly pass | Every unsettled event every 30 s: about 25 requests a second to TBA when nothing plays |
| The heavy week-1 case accepted as designed | If TBA already holds later weeks' schedules, ratings reach the API in about 495 s on a slow host | Rows built in a second process: about 7 s sooner, a second kind of process to prove |
| The whole season computed every cycle, not from a saved point | The saved point would save about 7.5 s of the chain but needs a change in the rating code production runs; kept as a draft for later | The saved point now |
| Requests to TBA about 19 times the built pipeline's, most answered "unchanged" | TBA documents no limit; asks failing for 145 s are a recorded failure | Fewer asks, later changes |

Older choices of the build are in [the plan](2026-12-17-server-on-cloudflare-plan.md),
"Choices made for the owner to confirm".

## Risks and what is not known

- **Nothing that meets five minutes has run for real.** The built pipeline's cycle took a
  median of 207 s and up to 379 s of the 300 s between ticks. The watcher's figures rest on
  measured parts, but the two pieces built after the container measurements are measured
  only locally; the real rehearsal in a Cloudflare container measures them. Hosts of one
  shape differed about twofold in speed, so the figures take the slow host.
- **The watcher's design misses five minutes in named cases:** week 1 if TBA already holds
  later weeks' schedules, further-off events and corrections at settled events, and a host
  restart. Each is one of the watcher's choices above.
- **The cost is over $50 at the middle** until the later improvements are built or a
  smaller container is shown to be enough, and it stays an estimate until the watcher runs
  in production and Google is gone.
- **Writing every 30 s could slow the API.** The rehearsal judges API latency while the
  watcher writes; reads stayed fast in the built pipeline's run, at far fewer writes.
- **What real clients ask on a match day.** No match-day traffic has been recorded; the
  rehearsal's requests are a reasoned guess until the first real event of 2027.
- **Week 1 of the 2027 season does not fit.** In week 1, the first competition week,
  every publish changes about 18,000 rows, because every team's rating moves with the
  season's average, and sending them takes about 50 to 70 s. The watcher writes the score's
  own rows first, so the score reaches the API in about 140 s and the season-wide rows
  follow; with later weeks' schedules held, the ratings are over five minutes. Other
  remedies (moving the season's average on a 15-minute timer, or storing ratings apart from
  it) are in [the backlog](../backlog.md) and looked at after the cutover.
- **The local run's memory peaks at about 9.8 GB on a 12 GiB machine**, part of its growth
  not yet explained; its run before the first real run took twice as long as the one
  before, cause not found.
- **The rehearsal's Sentry project has taken 79 errors this month**, counted against the
  organisation's shared monthly limit of 5,000.
- **The heaviest burst is at the 5 s line** for the client that sends it, accepted by the
  owner; a sort that reads a whole table takes about 20 s for its client.
- **The row store answers a burst in waves**, which Cloudflare does not document; each
  request's wait for its turn is now logged, so a change for the worse would show.
- **The API Worker's summary lines of latency lose about a third** when Cloudflare ends an
  instance, so they are read as a lower bound; the latency verdict is read from the
  complete per-request lines.
- **Two defects outside this work's design:** the whole test suite takes about 810 s on a quiet machine with the watcher joined, past the
  project's target of a few minutes, mostly in the pages and API Worker suites, and is to
  be fixed; a new server instance's first answers after a ship take up to 28 s.

## How the build went

Fifteen ships, the last Tue 2026-12-22 22:45 to 22:57 PT (`e6689f2d`), the live release;
every one but the second and third ended `ship: ok`. Each is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md). The watcher is built on
its own branch and is not yet shipped.

## Where the detail is

| Document | What it explains | Read after |
|---|---|---|
| [The design](../specs/2026-12-16-server-on-cloudflare-design.md) | The approved design, its cost figures and the six phases | This page |
| [The plan](2026-12-17-server-on-cloudflare-plan.md) | How each phase is built, the seventeen conditions with the command that reads each, the build's choices, the differences from the design | The design |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | Every ship and measurement with its evidence, the rehearsal's runs, the state of each condition, and how work resumes | The plan |
| [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) | The rehearsal: the risk, why the replay is not enough, the pass rules, the owner's decision that the cutover waits, the replacements for phase 1's steps, the smaller items the owner decided | This page |
| [The staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), with [its details](2026-12-17-server-on-cloudflare-staying-current-details.md) | Whether the row store keeps up on a busy Saturday, the model's figures and the send limit | This page |
| [The five-minutes page](2026-12-22-api-five-minutes-behind.md), with [its details](2026-12-22-api-five-minutes-behind-details.md) | Why the built pipeline cannot stay within five minutes of TBA: the rehearsal's first stall, the chain of delays as built, and changes to it that were costed | The staying-current page |
| [The watcher's design](https://github.com/chondl/statbotics/blob/feature/watcher-join/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md) (on the watcher's branch until it ships) | The six constraints, the watcher and the starter, how late a change can be, the cost through the year, the risks, the proof and the choices for the owner | This page |
| [The rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md) and [its plan](2026-12-21-match-day-rehearsal-plan.md) | How the rehearsal is built: the stand-in, isolation from production, the local run, the cost of a run, the two choices open for the owner | The rehearsal page |
| [Operating it](../rig/deploy/DEPLOY.md) | Section 3: the row store, the send limit and the cutover; section 12: running the rehearsal | The plan |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | Bursts, their cause, the fixes and the measurements | This page |
| [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) | Sorts that read a whole table: the cause, the options and their costs | The burst findings |
| [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) | What the synthetic test asks, its window, its burst rules and what passing means | This page |
| [The live differences](2026-12-17-server-on-cloudflare-live-differences.md) | Each kind of difference between the server and the API Worker | This page |
| [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md) | The fixed agreements between the parts | The plan |
| [The backlog](../backlog.md) | The two week 1 ideas that are not phase 4 | This page |
| Seven review documents: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the preparatory ship](2026-12-17-server-on-cloudflare-after-prep-review.md) | Each review's findings and what was done about each; later reviews are in their pull requests | The plan |
