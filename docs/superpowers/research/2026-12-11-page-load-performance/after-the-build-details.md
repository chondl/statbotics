# After the build: details

Supporting figures for [after-the-build.md](after-the-build.md), sectioned like it. Terms
are those of the [report](page-load-performance.md#terms) and of
[after-the-build.md](after-the-build.md#terms-added-here). Every figure comes from
[harness/after/analysis.txt](harness/after/analysis.txt), written by
[harness/after/analyze.js](harness/after/analyze.js) from the records in `harness/after/data`
and `harness/after/latency/data` (not in git) and the morning's records in `harness/data`
and `harness/latency/data`. The same script recomputes the morning's medians, and they
equal section 4 of the report to the millisecond.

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

Campaign script: [harness/after/campaign.sh](harness/after/campaign.sh); its log and the
latency log stayed in the session's scratch folder. One browser at a time throughout. The
container also held an idle headless browser of another session and an idle development
server; neither was doing work (one-minute load 0.13 to 0.29 before each campaign, against
a limit of 8 CPUs).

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
earlier now. The chain was run again (7 runs).

## 3. Edge locations

Every response over the network in every after-the-build record came from San Jose (SJC),
the nearest location: 1,642 records, about 25,000 responses, none from elsewhere. Records with
no network response (in-site moves that needed no data) count as answered from the nearest
location. So the median over all runs and over runs answered wholly from the nearest
location are the same in every cell, and the tables give one figure.

In the morning no `direct` run was answered from San Jose: 106 of 181 cold records wholly
from Los Angeles (LAX), the rest partly from Dallas, Boston or Portland. The report's
"over runs answered wholly from Los Angeles" medians are in section 4 of the
[report](page-load-performance.md#focus-page-kinds-content-drawn-in-ms); they differ from
the all-run medians by 0 to 98 ms.

New connections (TCP connect, median, from validate.js): 26 ms in the evening against
40 ms to the site address and 43 ms to the data address in the morning at Los Angeles.
Data requests on cold loads waited a median 38 to 48 ms (sent to first byte, edge hits;
home's revalidated requests 104 ms) against 75 to 84 ms at Los Angeles in the morning (on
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
| `team-254` | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `live/event/2027caetb` (404), `live/event/2027casnf` (404), the two `v2/event/…{h}` (order varies) | none | `manifest` / `manifest`, `part=0`, team part file (disk) | `manifest` / `manifest`, team part file (disk) | `manifest` / `manifest`, `part=0`, team part file (disk) |
| `team-6238`, `team-10500` | as `team-254`, their own season part, team part file and events | none | as `team-254` | as `team-254` | as `team-254` |
| `team-254-2024` | `manifest`, `hist/{e}/team/254/2024`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}` | none | none / `manifest`, team part file (disk) | the same | the same |
| `event-2026casnf`, `-new`, `-cc`; `match-2026casnf_*` | `live/event/2026…` (404), `manifest`, `v2/event/2026….{h}` | none | none / `manifest` | none / `manifest` | none / `manifest` |
| `event-2024casj`, `match-2024casj_qm1` | `manifest`, `hist/{e}/event/2024casj` | none | none / `manifest` | none / `manifest` | none / `manifest` |

`repeat-expired` (store and hints emptied) repeats the cold list, every versioned and
`hist/` file answered from the browser's cache; only the index, the fixed-address files
and the probes reach Cloudflare.

In-site moves, requests before content drawn: home → teams the top-100 file; teams → team
the team part file and season part, then `team/254` and both probes, then both event files;
team → event `live/event/2026casnv` (404), then `v2/event/2026casnv.{h}`; event → match and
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

No reload made a data request it waited for, inside or after the minute; no long
animation frame fell before content drawn in the median runs. Every reload fetched the
document over the network (200, the whole HTML, about 5 KB compressed, an edge hit); after
a minute idle the browser opened a new connection for it, inside the minute it reused one.
Of the 43 to 126 ms between the two medians, the document's first byte accounts for 10 to
47 ms, the stretch from first byte to DOMContentLoaded (parsing, the head script, the
scripts from the browser's memory cache) for 10 to 40 ms, and the stretch from
DOMContentLoaded to content drawn for -15 to +37 ms; the last two have no request and no
long frame in them and were not traced further.

**`match-2024casj_qm1`, reload inside the minute** (median 314 ms, runs 149 to 742): no data
request before content drawn in any run; in the slow runs Google Analytics' `gtag/js` ran
122 ms on the main thread before the match rendered (run 1: long frames of 80, 58, 128 and
56 ms, the 128 ms one `gtag/js`), and the page's YouTube frame and The Blue Alliance's media
request start just before content drawn. The fast runs (149 to 181 ms) had no long frame.

**In-site, team 254 (2026) → event 2026casnv** (median 249 ms): the page probes the event's
live copy, `live/event/2026casnv` answers 404 (the edge's copy of the 404 had expired: 118 ms
in run 3), and only then is `v2/event/2026casnv.{h}` requested, though the index was already
in memory; then about 80 ms of rendering (three long frames, 193 ms summed, median).

**In-site, event 2027casnf → team 254 (2027)** (median 295 ms): stage one, the team part
file (33 ms) and the season part (`part=0`, revalidated at the edge, 126 ms in run 3);
stage two, `team/254` and the probe of 254's other event (404); stage three, that event's
versioned file, requested only after the 404. Team 581 next: one request, 78 ms.

**In-site, home → teams**: the top-100 file, revalidated at the edge in 7 of 7 runs (median
wait 112 ms).

## 6. Other page kinds and the edge-warm runs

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
content drawn was not seen. The frame is the mirror's server's, outside the site build.

Edge-warm against edge as found, median content drawn, ms: semi-warm loads 131 to 181
against 106 to 145; reloads after the minute 191 to 314 against 204 to 311. With every page
settled, neither case waited for a data request, so the edge's copy did not enter content
drawn. The edge-warm semi-warm loads were slower in 13 of 14 scenarios (-5 to +46 ms); the
cause is not known (the runner's own GETs ended 1 s before each load).

## 7. Real added round trips

Through [delayproxy.py](harness/latency/delayproxy.py), as in the morning (QUIC off, 7 runs,
cold and repeat). Validation (validate.js): the proxy control added -1 to +1 ms to TCP
connect and TLS against this evening's `direct`; the +100 ms profile added +66 / +67 ms
against the control (asked +68). The morning's third gated row, the `repeat` document's
wait, has no samples now: the repeat load takes the document from the browser's cache. The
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
