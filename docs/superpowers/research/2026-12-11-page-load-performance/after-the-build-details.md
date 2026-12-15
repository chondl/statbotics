# After the build: details

Supporting figures for [after-the-build.md](after-the-build.md). Terms are those of the
[report](page-load-performance.md#terms) and of
[after-the-build.md](after-the-build.md#terms-added-here). Every figure of the first
evening campaign comes from [harness/after/analysis.txt](harness/after/analysis.txt),
written by [harness/after/analyze.js](harness/after/analyze.js) from the records in
`harness/after/data` and `harness/after/latency/data` (not in git) and the morning's
records in `harness/data` and `harness/latency/data`. The same script recomputes the
morning's medians, and they equal section 4 of the report to the millisecond. The Ship 3
campaign's records are in `harness/after/data/ship3` (not in git); its figures come from
the same script run with `AFTER_DIR` set to that folder.

## 1. How the runs were made

| what | command | runs | when (PT, Fri 12-11) | `uptime` load before |
|---|---|---|---|---|
| focus scenarios, cold / repeat / repeat-expired | `run.js loads focus direct 9` | 9 | 20:24 to 20:36 | 0.13 |
| other page kinds | `run.js loads rest direct 5` | 5 | 20:36 to 20:46 | (same campaign) |
| in-site moves | `run.js insite all direct 7` | 7 | 20:46 to 21:01 | (same campaign) |
| semi-warm load, reload inside and after the minute, edge as found | `run.js later focus direct 7 asfound` | 7 | 21:01 to 21:22 | 0.19 |
| the same, edge-warm | `run.js later focus direct 7 edgewarm` | 7 | 21:22 to 21:44 | 0.25 |
| event → match → back, again after the predicate fix | `run.js insite insite-event-match-back direct 7` | 7 | 21:45 | 0.29 |
| real latency: `direct-now`, proxy control, +100 ms | [harness/after/latency.sh](harness/after/latency.sh) | 7 (+3 smoke) | 21:45 to 21:54 | 0.18 |
| Ship 3 campaign: team 254 (2026) → event 2026casnv | `run.js insite insite-team-event direct 7` | 7 | 23:33 | 0.47 |
| Ship 3 campaign: cold loads of nine scenarios | `run.js loads <nine> direct 7 cold` | 7 | 23:33 to 23:36 | (same campaign) |
| Ship 3 campaign: semi-warm load, reload inside and after the minute, edge as found | `run.js later <nine> direct 7 asfound` | 7 | 23:36 to 23:54 | 1.38 (the cold loads just ended) |

The nine scenarios of the Ship 3 campaign: `team-254`, `team-6631-2024` (added to
`scenarios.js` for it), `home`, `teams-2027`, `teams-2026`, `event-2026casnf`,
`event-2024casj`, `match-2026casnf_qm1`, `match-2024casj_qm1`. Campaign scripts:
[harness/after/campaign.sh](harness/after/campaign.sh) and
[harness/after/campaign-ship3.sh](harness/after/campaign-ship3.sh); their logs and the
latency log were not kept. One browser at a time throughout. The container also held
another idle headless browser and an idle development server; neither was doing work.
One-minute load before each campaign 0.13 to 0.47, against a limit of 8 CPUs; 1.38 when
the Ship 3 campaign's semi-warm and reload runs began, straight after its cold loads.

**The semi-warm and reload cases** (`run.js later`, function `runLater`): per run, one
browser, one browser context per scenario (its own cache, store and connections). A first
visit to each scenario (the record `prime`, not reported); then `about:blank`; then, at
least 61 s after that visit's content drawn (measured 61.0 to 79.8 s), the address again
(the semi-warm load); then `page.reload()` once it had settled, seconds later (the reload
inside the minute); then, the page left on screen, `page.reload()` at least 61 s later
(61.0 to 63.5 s; the reload after the minute). The minute was waited out in real time, not
advanced with Playwright's page clock: the page clock would also move `performance.now()`
and the timers that time content drawn, and it cannot age the edge location's copies. In
the edge-warm runs, 1 s before each semi-warm load and each reload after the minute, the
runner itself sent a GET to every data-address file that page had read at its first visit
(icon sheets aside), so the edge location held a current copy. These GETs went to San
Jose like the browser's requests.

**Changes to the harness** (measurement tooling only):

- `scenarios.js`, the event predicate (below), and two in-site chains added:
  `insite-ev27-path` (`/event/2027casnf` → `/team/254/2027` → back → the same team → back
  → `/team/581/2027`) and `insite-ev26-path` (`/event/2026casnf` → `/team/1323/2026` →
  back → the same team → back → `/team/5940/2026`).
- `run.js`: `PERF_DATA_DIR` sends records elsewhere; `repeat-expired` also removes the
  head script's hints (`statbotics.current.v1:*` in localStorage), which are part of the
  store since the build; the `later` command (`runLater`, `timedLoad`, `warmEdge`);
  `setup` split so that contexts can share a browser.
- `latency/run-real.js` and `latency/validate.js`: `PERF_LATENCY_DIR`, `PROXY_STATUS` and
  `PERF_DIRECT_DIR` move their records, status file and baseline; defaults unchanged.
- New: [harness/after/probe.js](harness/after/probe.js) (what the main column held at
  content drawn), `analyze.js`, `campaign.sh`, `latency.sh`.

## 2. The predicates

[harness/after/probe.js](harness/after/probe.js) loaded every scenario cold and printed the
main column at the moment the predicate first held and 5 s later. For every focus scenario
and every other page kind the moment held the page's data: Teams rows with EPA figures
(10 rows, the first view), the team page's ranks and its events, the event's Insights
rows, the match summary and the EPA change table, home's season figures and listing.
Compare drew its team select after `teams/all` arrived and before `team_years/2027`, the
same relation as in the morning (morning content drawn about 1,000 ms, after `teams/all`
at 958 ms and before `team_years` at 1,200 ms). No predicate needed a change for the
loads.

One did for an event page opened at a tab other than Insights. The morning's event
predicate (`tbody tr` and "Team Insights" or "Match Predictions") held on
`/event/2026casnv#qual-matches` only through the hidden Insights table, rendered with every
tab. Since change 1 the Insights tab is not mounted there, and the match table is built of
`div`s, so the predicate never held: the first in-site run's source page timed out and
its back step drew nothing in 7 of 7 runs. The predicate gained a second branch, "Match
Predictions" and at least one link to a match (the links exist only once the event file
has been read); the first branch is unchanged, so no page that held it before holds
earlier since the change. The chain was run again (7 runs).

## 3. Edge locations

Every response over the network in every after-the-build record came from San Jose (SJC),
the nearest location: 1,642 records, about 25,000 responses, none from elsewhere. Records with
no network response (in-site moves that needed no data) count as answered from the nearest
location. So the median over all runs and over runs answered wholly from the nearest
location are the same in every cell, and the tables give one figure. The same holds for the
Ship 3 campaign: 322 records (prime visits included), about 6,500 responses, every one from
San Jose.

In the morning no `direct` run was answered from San Jose: 106 of 181 cold records wholly
from Los Angeles (LAX), the rest partly from Dallas, Boston or Portland. The report's
"over runs answered wholly from Los Angeles" medians are in section 4 of the
[report](page-load-performance.md#focus-page-kinds-content-drawn-in-ms); they differ from
the all-run medians by 0 to 98 ms.

New connections (TCP connect, median, from validate.js): 26 ms in the evening against
40 ms to the site address and 43 ms to the data address in the morning at Los Angeles.
Data requests on cold loads waited a median 38 to 48 ms (sent to first byte, all requests
of a scenario but home's; 39 to 48 ms counting cache hits only; home's revalidated
requests 104 ms) against 75 to 84 ms at Los Angeles in the morning (on
an open connection).

## 4. Requests to the data address

Keys as in the plan's table (host and `.bin` dropped, content hash `{h}`, `hist/{e}/`);
icon sheets and their indexes left out; "(disk)" was answered by the browser's cache and
never reached Cloudflare. "Before" is requests started before content drawn; "after" is
requests started after it, until the record ended 1.5 s later. Every run of a cell had the
same list unless noted.

| scenario | cold, before | repeat | semi-warm, before / after | reload inside the minute, before / after | reload after the minute, before / after |
|---|---|---|---|---|---|
| `home` | `home/listing`, `home/live` | none | none / the two | none / none | none / the two |
| `teams-2027` | `live/team_years/2027.limit=100.metric=epa`; after: `manifest`, `v2/team_years/2027.{h}` (prefetch) | none; after: `manifest`, season (disk) | none / `manifest`, top-100, season (disk) | none / `manifest`, season (disk) | none / `manifest`, top-100, season (disk) |
| `teams-2026` | `manifest`, `v2/team_years/2026.limit=100.metric=epa.{h}`; after: the season (prefetch) | none; after: `manifest`, season (disk) | none / `manifest`, season (disk) | the same | the same |
| `team-254`, first evening campaign | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `live/event/2027caetb` (404), `live/event/2027casnf` (404), the two `v2/event/…{h}` (order varies) | none | `manifest` / `manifest`, `part=0`, team part file (disk) | `manifest` / `manifest`, team part file (disk) | `manifest` / `manifest`, `part=0`, team part file (disk) |
| `team-254`, Ship 3 campaign | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, the two `v2/event/…{h}`, `v2/team/254.{h}` (6 of 7 runs; `team/254` before the events in one): no probe | not run | none / `manifest`, `part=0`, team part file (disk) | none / `manifest`, team part file (disk) | none / `manifest`, `part=0`, team part file (disk) |
| `team-6238`, `team-10500` | as `team-254` of the first evening campaign, their own season part, team part file and events | none | as `team-254`, first evening | the same | the same |
| `team-254-2024` | `manifest`, `hist/{e}/team/254/2024`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}` | none | none / `manifest`, team part file (disk) | the same | the same |
| `team-6631-2024` (Ship 3 campaign) | `manifest`, `hist/{e}/team/6631/2024` | not run | none / `manifest` | the same | the same |
| `event-2026casnf`, `-new`, `-cc`; `match-2026casnf_*` | `live/event/2026…` (404), `manifest`, `v2/event/2026….{h}` | none | none / `manifest` | none / `manifest` | none / `manifest` |
| `event-2024casj`, `match-2024casj_qm1` | `manifest`, `hist/{e}/event/2024casj` | none | none / `manifest` | none / `manifest` | none / `manifest` |

The Ship 3 campaign's other cells (home, Teams, events and matches) had the same lists as the
first evening campaign's. Since Ship 3 a past-season team page reads its team-year file
only: `/team/254/2024` cold asked for `manifest` and `hist/3/team/254/2024` in a browser
after the ship (not re-timed).

`repeat-expired` (store and hints emptied) repeats the cold list, every versioned and
`hist/` file answered from the browser's cache; only the index, the fixed-address files
and the probes reach Cloudflare.

In-site moves, requests before content drawn: home → teams the top-100 file; teams → team
the team part file and season part, then `team/254` and both probes, then both event files;
team → event `live/event/2026casnv` (404), then `v2/event/2026casnv.{h}` (Ship 3 campaign:
the two together, section 5); event → match and
match → event none; event 2027casnf → team 254 the team part file and season part, then
`team/254` and `live/event/2027caetb` (404) in turn, then `v2/event/2027caetb.{h}`; → team
581 `v2/team/581.{h}` only; event 2026casnf → team 1323 (and → team 5940) the team part
file, then `v2/team/{n}/2026.{h}` and `v2/team/{n}.{h}`; every back step and second visit
none.

## 5. Waterfalls behind the differences

**Cold loads.** Medians, ms (document first byte | end of the last site script before
content drawn | first data request | end of the last data request before it | content
drawn): home 116 | 316 | 125 | 296 | 346; event-2026casnf 112 | 330 | 123 | 336 | 391;
team-10500 111 | 377 | 120 | 417 | 440; match-2026casnf_qm1 120 | 360 | 130 | 390 | 437.
The head script asks for data about 10 ms after the document's first byte; the data has
arrived by the time the scripts end, except on current-season team pages (four request
stages). On `home` 16 of 18 data requests were revalidated at the edge (median wait 104 ms,
against 39 to 48 ms for hits): each run came more than a minute after the last, so each
was the first reader after the 60-second copy expired.

Ship 3 campaign, the same medians: home 99 | 205 | 107 | 230 | 269 (12 of 14 data requests
cache hits, 2 revalidated: its runs came about 20 s apart, inside the copies' minute);
team-254 121 | 345 | 130 | 353 | 381 (data waits median 34 ms, 39 of 42 hits). One long
animation frame before content drawn in the median cold run of each, 51 and 76 ms; no
Google Analytics script ran.

**Reloads.** Medians over 7 runs (document first byte | DOMContentLoaded | content drawn):

| scenario | inside the minute | after the minute | document on a new connection, after |
|---|---|---|---|
| `event-2026cc` | 68 \| 127 \| 185 | 104 \| 203 \| 311 | 7 of 7 |
| `event-2026casnf` | 64 \| 121 \| 201 | 107 \| 197 \| 261 | 7 of 7 |
| `event-2026new` | 67 \| 141 \| 206 | 95 \| 179 \| 262 | 7 of 7 |
| `event-2024casj` | 68 \| 130 \| 184 | 95 \| 167 \| 251 | 6 of 7 |
| `team-254-2024` | 58 \| 124 \| 197 | 105 \| 200 \| 296 | 7 of 7 |
| `teams-2026` | 70 \| 129 \| 178 | 96 \| 169 \| 231 | 7 of 7 |
| `home` | 54 \| 100 \| 166 | 64 \| 135 \| 209 | 7 of 7 |
| `teams-2027` | 70 \| 113 \| 177 | 78 \| 179 \| 233 | 7 of 7 |
| `team-254` | 65 \| 115 \| 158 | 102 \| 187 \| 248 | 7 of 7 |
| `team-6238` | 63 \| 105 \| 150 | 92 \| 159 \| 216 | 7 of 7 |
| `team-10500` | 62 \| 100 \| 148 | 82 \| 154 \| 225 | 7 of 7 |
| `match-2026casnf_qm1` | 63 \| 117 \| 167 | 65 \| 125 \| 204 | 7 of 7 |
| `match-2026casnf_sf1m1` | 64 \| 107 \| 155 | 80 \| 151 \| 231 | 7 of 7 |
| `match-2024casj_qm1` | 78 \| 170 \| 314 | 82 \| 153 \| 233 | 7 of 7 |

First evening campaign: 97 of 98 reloads after the minute fetched the document on a new
connection. Ship 3 campaign, the same medians:

| scenario | inside the minute | after the minute | new connection, after |
|---|---|---|---|
| `home` | 55 \| 102 \| 149 | 72 \| 128 \| 162 | 7 of 7 |
| `teams-2027` | 56 \| 91 \| 122 | 64 \| 145 \| 188 | 7 of 7 |
| `teams-2026` | 63 \| 99 \| 132 | 92 \| 155 \| 199 | 7 of 7 |
| `team-254` | 54 \| 100 \| 127 | 69 \| 134 \| 182 | 7 of 7 |
| `team-6631-2024` | 49 \| 102 \| 149 | 85 \| 152 \| 203 | 7 of 7 |
| `event-2026casnf` | 66 \| 121 \| 167 | 80 \| 151 \| 204 | 7 of 7 |
| `event-2024casj` | 61 \| 117 \| 158 | 96 \| 176 \| 238 | 7 of 7 |
| `match-2026casnf_qm1` | 59 \| 87 \| 118 | 63 \| 129 \| 170 | 7 of 7 |
| `match-2024casj_qm1` | 60 \| 100 \| 152 | 88 \| 145 \| 193 | 7 of 7 |

None inside the minute used a new connection, in either campaign. The new connection's
cost in document first byte (after the minute against inside it, medians) is 4 to 36 ms
in the Ship 3 campaign and 2 to 47 ms in the first evening campaign, against the 128 ms
section 2.2 of the report assumed.

No reload made a data request it waited for, inside or after the minute; no long
animation frame fell before content drawn in the median runs. Every reload fetched the
document over the network (200, the whole HTML, about 5 KB compressed, a cache hit); after
a minute idle the browser opened a new connection for it, inside the minute it reused one.
For the first seven rows of the first evening table, of the 43 to 126 ms between the two
medians, the document's first byte accounts for 10 to
47 ms, the stretch from first byte to DOMContentLoaded (parsing, the head script, the
scripts from the browser's memory cache) for 10 to 40 ms, and the stretch from
DOMContentLoaded to content drawn for -15 to +37 ms; the last two have no request and no
long frame in them and were not traced further.

**`match-2024casj_qm1`, reload inside the minute.** First evening campaign (median 314 ms,
runs 149 to 742): no data request before content drawn in any run; in the slow runs Google
Analytics' `gtag/js` ran 122 ms on the main thread before the match rendered (run 1: long
frames of 80, 58, 128 and 56 ms, the 128 ms one `gtag/js`). Ship 3 campaign (median 152 ms,
runs 122 to 664): no data request before content drawn, no analytics script; five runs
under 181 ms with no long frame; run 2 (270 ms) had no long frame, its scripts read from
the disk cache until 243 ms; run 6 (664 ms) had a 247 ms frame in the store's read
(`IDBRequest.onsuccess`) and a 51 ms one before it.

**In-site, team 254 (2026) → event 2026casnv.** First evening campaign (median 249 ms): the
page probed the event's live copy, `live/event/2026casnv` answered 404 (118 ms in run 3, the
edge's copy of the 404 expired), and only then was `v2/event/2026casnv.{h}` requested,
though the index was already in memory; then about 60 ms (50 to 78) from the last data
request to content drawn. Ship 3 campaign (median 155 ms, runs 131 to 286): the probe and
the versioned file start together, 42 to 55 ms after the click, on the open connection
(all 14 cache hits). The versioned file
answered at 76 to 111 ms and the 404 at 74 to 110 ms, except in run 6, where the 404 took
until 206 ms and content drawn came at 286 ms: the page waits for the probe's answer before
drawing, so a late 404 still delays it. From the last answer to content drawn took a
median 49 ms (48 to 80), with no long animation frame starting after the click (the two
long frames, 151 ms summed, that `analyze.js` counts for this cell fall before the click,
on the team page).

**In-site, event 2027casnf → team 254 (2027)** (median 295 ms, first evening campaign; not
re-measured after Ship 3, whose season parts let the team page read the event without a
probe): stage one, the team part
file (33 ms) and the season part (`part=0`, revalidated at the edge, 126 ms in run 3);
stage two, `team/254` and the probe of 254's other event (404); stage three, that event's
versioned file, requested only after the 404. Team 581 next: one request, 78 ms.

**In-site, home → teams**: the top-100 file, revalidated at the edge in 7 of 7 runs (median
wait 112 ms).

**In-site, event 2026casnf → team 1323 and → team 5940** (first evening campaign, medians
188 and 200 ms): from the end of the last data request to content drawn, a median 82 ms
(48 to 94) and 96 ms (92 to 112), with one long animation frame (66 and 68 ms summed,
medians) after the click.

**Runs over twice their cell's median** (page loads and in-site moves on `direct`, content
drawn over 300 ms; `docs-rest`, whose frame belongs to the mirror's server, aside). What
each record shows before content drawn:

| run | content drawn (median) | what the record shows |
|---|---|---|
| `team-6238` cold, run 9 | 1,120 (475) | a site script file (`9152-…`) took 850 ms, a cache hit; not known why |
| `team-10500` cold, run 3 | 885 (440) | the same script file took 564 ms; not known why |
| `team-254-2024` cold, run 9 | 1,282 (447) | the team part file took 828 ms, a cache hit; not known why |
| `match-2026casnf_qm1` semi-warm, run 1 | 765 (131) | a 127 ms frame running Google Analytics' `gtag/js` |
| `match-2026casnf_sf1m1` semi-warm, run 1 | 989 (125) | a 289 ms frame running `gtag/js` |
| `match-2024casj_qm1` semi-warm, run 1 | 591 (140) | a 101 ms frame running the site's scripts; the rest not traced |
| `match-2026casnf_sf1m1` reload inside, run 1 | 663 (155) | a 119 ms frame in the store's read (`IDBRequest.onsuccess`) |
| `match-2024casj_qm1` reload inside, runs 1 and 3 | 742, 692 (314) | a 128 ms frame running `gtag/js`; a 146 ms frame in the store's read |
| `event-2024casj` reload after, run 5 | 4,335 (251) | the document's first byte at 4,118 ms (a cache hit at the edge); not known why |
| `match-2026casnf_qm1` reload inside, edge-warm, run 3 | 339 (164) | the document's first byte at 263 ms |
| Ship 3: `teams-2027` reload inside, run 4 | 2,495 (122) | the document's first byte at 2,402 ms (a cache hit at the edge); not known why |
| Ship 3: `team-254` semi-warm, run 6 | 409 (95) | an 84 ms frame running the site's scripts and DOMContentLoaded at 366 ms; the rest not traced |
| Ship 3: `match-2024casj_qm1` reload inside, run 6 | 664 (152) | a 247 ms frame in the store's read |

## 6. Repeat loads, other page kinds and the edge-warm runs

Repeat loads of the focus scenarios (the same tab, seconds later; first evening campaign,
9 runs), median content drawn (range), ms, against the morning's median; every run under
250 ms. Derived is the nearest case of section 2.2, the semi-warm load within 4 hours.

| scenario | before | after (range) | derived |
|---|---|---|---|
| `home` | 206 | 66 (58–107) | 120–145 |
| `teams-2027` | 200 | 71 (64–96) | 160–190 |
| `teams-2026` | 535 | 70 (59–80) | 90–135 |
| `team-254`, `-6238`, `-10500` | 179, 178, 158 | 78, 74, 69 (65–96) | 90–130 |
| `team-254-2024` | 247 | 87 (70–109) | — |
| `event-2026casnf`, `-new`, `-2024casj`, `-cc` | 315, 353, 293, 320 | 79, 87, 75, 78 (58–109) | 95–150 |
| `match-2026casnf_qm1`, `_sf1m1`, `match-2024casj_qm1` | 180, 207, 192 | 69, 73, 69 (53–100) | 95–150 |

Other page kinds, median content drawn, ms, 5 runs, morning (mostly Dallas) / evening (San
Jose):

| scenario | cold | repeat | repeat-expired |
|---|---|---|---|
| `blog` | 388 / 256 | 120 / 32 | 128 / 28 |
| `blog-epa` | 516 / 276 | 229 / 124 | 191 / 112 |
| `docs-api` | 444 / 212 | 133 / 32 | 116 / 32 |
| `docs-python` | 977 / 582 | 248 / 124 | 255 / 128 |
| `docs-rest` | 1,040 / 660 (3 drawn) | 294 / 156 (4 drawn) | 246 / 143 (4 drawn) |
| `events` | 1,048 / 492 | 212 / 65 | 339 / 121 |
| `matches` | 978 / 471 | 174 / 56 | 281 / 101 |
| `compare` | 1,012 / 538 | 164 / 72 | 261 / 134 |
| `event-2026casnf-simulation` | 1,218 / 468 | 369 / 103 | 346 / 101 |
| `notfound-page` | 2,041 / 1,740 | 1,637 / 1,536 | 1,620 / 1,528 |
| `notfound-team` | 2,115 / 1,780 | 1,638 / 1,549 | 1,635 / 1,538 |

`docs-rest` frames the mirror's server's API reference (`api-statbotics…/docs`); in 4 of 15
loads that document never answered within 45 s (and took 10.4 and 15.9 s in two more), so
content drawn was not seen. The frame is the mirror's server's, outside the performance build.

Edge-warm against edge as found, median content drawn, ms: semi-warm loads 131 to 181
against 106 to 145; reloads after the minute 191 to 314 against 204 to 311. With every page
settled, neither case waited for a data request, so the edge's copy did not enter content
drawn. The edge-warm semi-warm loads were slower in 13 of 14 scenarios (-5 to +46 ms); the
cause is not known (the runner's own GETs ended 1 s before each load).

## 7. Real added round trips

Through [delayproxy.py](harness/latency/delayproxy.py), as in the morning (QUIC off, 7 runs,
cold and repeat). Validation (validate.js): the proxy control added -1 to +1 ms to TCP
connect and TLS against the first evening campaign's `direct`; the +100 ms profile added +66 / +67 ms
against the control (asked +68). The morning's third gated row, the `repeat` document's
wait, has no samples since the build: the repeat load takes the document from the browser's cache. The
proxy printed asyncio warnings (`Task was destroyed but it is pending`, `cannot reuse
already awaited coroutine`) on some connection closes; every record drew its content.

Median content drawn, ms; before is the morning's run of the same cells (Fri 12-11 09:59 to
10:15 PT, all from Los Angeles; report details, "Real added round trips").

| scenario | cold: `direct-now` / control / +100 ms, before | after | repeat: `direct-now` / control / +100 ms, before | after |
|---|---|---|---|---|
| `home` | 751 / 681 / 1,236 | 261 / 299 / 834 | 211 / 240 / 379 | 64 / 54 / 57 |
| `teams-2027` | 863 / 933 / 1,530 | 366 / 358 / 856 | 245 / 241 / 314 | 71 / 69 / 65 |
| `team-254` | 1,084 / 1,409 / 2,149 | 412 / 423 / 1,101 | 196 / 218 / 297 | 78 / 81 / 71 |
| `event-2026casnf` | 1,035 / 1,250 / 1,710 | 425 / 409 / 1,011 | 413 / 417 / 513 | 80 / 80 / 76 |
| `match-2026casnf_qm1` | 808 / 876 / 1,547 | 407 / 384 / 1,040 | 220 / 244 / 383 | 76 / 67 / 68 |

Every after-run drew in over 250 ms cold at +100 ms and under 250 ms on repeat.

## 8. The team pages that could not load: records and checks

- **What was missing.** A team's own record, `team/{n}` (its name and every season it
  played), was written by the pipeline (the step of the mirror's server that writes the
  prepared files) only for teams with a current-season record: 4,658 of the 8,527 teams in
  `teams/all`. `make check-prepared` before Ship 3 (Fri 12-11 23:09 PT):
  `MISS team/{n}: 3869 of 8527 listed team(s) have none`.
- **When.** Pages read the missing records from the mirror's server until PR 83 removed
  that path (merged Fri 12-11 05:19 PT; when it reached the live site is not in the git
  log). From then until the records were written, past-season team pages of those teams
  showed the status line. Found Fri 12-11 about 22:15 PT.
- **The fix, Ship 3** (shipped Fri 12-11 23:14 PT). The pipeline writes `team/{n}` for
  every listed team; the full current-season rebuild (`make reprocess-curr-year`,
  Fri 12-11 23:14:46 to 23:19:05 PT) wrote the 3,869. A past-season team page reads only
  its team-year file (`team/{n}/{year}`, that team's figures for that season). A listed
  team whose `team/{n}` cannot be read shows the status line instead of "Team not found".
- **The guards.** `make check-prepared` reads every listed team's entry and fails on a
  missing one (after the rebuild, Fri 12-11 23:18 PT: `8527 listed team(s), 8527 with
  team/{n}`, 0 misses). The ship check (`make ship-check`, which opens one page of each
  kind in a real browser after each ship) opens one listed inactive team chosen at run
  time; it passed on team 4282 (Fri 12-11 23:25 PT).
- **Seen in a browser afterwards** (Fri 12-11 23:25 to 23:33 PT, empty browser context per
  page): `/team/6631/2024`, `/team/6631/2025`, `/team/8087/2024`, `/team/6631`,
  `/team/8087`, `/team/3319` and `/team/5448` draw their seasons with no status line.
- **Teams with no season.** 89 listed teams have a record with no season (0, 2, 3, 12, 18,
  1074 and most teams numbered about 11,700 to 12,550, 2027 rookies); `/team/12` and
  `/team/18` say "Team not found", as before Ship 3.

## 9. Intent reads: the three-arm measurement and the live checks

For section 7 of [after-the-build.md](after-the-build.md#7-intent-reads-ship-4). Ship 4:
`make ship` Sat 12-12 09:40:52 to 09:44:16 PT, build `KjNTR9B5bPxvcMOBeNNm3`; record in
[ship4-record.md](../../plans/2026-12-11-page-load-performance/ship4-record.md).

**How the runs were made.** [harness/after/intent.js](harness/after/intent.js), `node
harness/after/intent.js run 12 ship4`, Sat 12-12 09:51:09 to 09:59:14 PT, one browser, one
move at a time; one-minute load 0.30 before, 0.70 after, against a limit of 8 CPUs.
Records: `harness/after/data/intent-ship4/` (not in git), 72 files; `node
harness/after/intent.js summary ship4` prints the figures below. Per move:

- a new browser context (empty cache and store), a cold load of the source page, content
  drawn and 1.5 s more; then the real mouse, from a rest point off every link, scrolled the
  link to the middle of the view, waited 400 ms, moved onto the link in one step, waited the
  arm's rest, pressed and released. Content drawn is the harness's (`initscript.js`, the
  team and event predicates of `scenarios.js`), timed from the click event.
- A move to a team page starts on an event page and takes a team link of that season; a
  move to an event page starts on the page of a team at another event and takes one of its
  other events. Events are regional or district events of 2012 to 2019, a season per move
  in turn; no address named in any earlier campaign's records or documents, the trace
  (2023) or earlier in this run (`harness/after/data/intent-used.json`).
- A source page with no unused link was replaced by the next (19 times). Event arm c, slot
  9 found none in six tries and was made up after the run (09:59:40, `ONLY=event:c
  START_RUN=9`, `/event/2012oh`).
- Rest measured in the page (from the link's `pointerover` to the click): arm a 4 to 24
  ms, b 158 to 179 ms, c 308 to 340 ms.

**Results.** Every data response `MISS`, every one from San Jose (SJC); each destination's
file requested once; every page drew, with no status line and no console error.

| page kind, arm | median / max | data request start, ms from the click | data request, start to end, median (range) | drawn after the data, median |
|---|---|---|---|---|
| team, a | 278 / 597 | −5 to 13 | 219 (143–539) | 51 |
| team, b | 153 / 480 | −86 to −69 | 191 (155–509) | 49 |
| team, c | 64 / 101 | −252 to −220 | 177 (144–279) | 59 |
| event, a | 274 / 782 | −3 to 4 | 200 (157–724) | 78 |
| event, b | 201 / 591 | −86 to −69 | 221 (171–607) | 59 |
| event, c | 70 / 326 | −251 to −221 | 217 (138–487) | 67 |

Data arrived before the click in 0 moves of arms a and b, in 10 of 12 (team) and 8 of 12
(event) of arm c. First byte of the data, median per cell, 176 to 218 ms after the request
began: the miss is the read from the bucket, as in the trace (132 to 446 ms to first byte
on its misses). Per-run lists are in the
[record](../../plans/2026-12-11-page-load-performance/ship4-record.md#9-measurement-hover-before-the-click-on-first-visits).

**The trace beside it.** A Chrome trace of real use, Sat 12-12 07:25 PT, 2023 pages: team pages
median 261 ms, maximum 461 (9 moves); event pages 244 and 511 (3 moves); the data request
79% of the delay. The harness's click-at-once arm, 278 / 597 and 274 / 782, is the same
case at the same location.

**Live checks** (Sat 12-12 09:45 to 09:47 PT, `playwright-cli`, desktop 1400 x 1000 and
the phone emulation `--mobile`, 360 x 732 with touch): hover 200 ms then click requested
`hist/5/team/1492/2011` at the hover and nothing at the click; a sweep across 10 links in
661 ms, 6 wheel steps with the pointer at rest, and 4 real touch scrolls (touch events
every 16 ms; `pointercancel` 26 to 44 ms after `pointerdown`, 271 to 308 px scrolled)
requested nothing; a 2 px self-scroll 20 ms into a rest did not end the dwell; a link
three wheel steps brought under the resting pointer was read once the pointer moved 2 px
on it; a tap drew its team page. Chromium's synthetic scroll gesture
(`Input.synthesizeScrollGesture`) did not scroll the page in the phone emulation and so
counted as a held touch, which requests by design.
