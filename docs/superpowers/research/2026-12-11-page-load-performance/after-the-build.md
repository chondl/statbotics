# Page load performance after the build

The live site measured again after the performance build shipped (Fri 2026-12-11 20:02
PT) and after its fix batch, Ship 3 (Fri 12-11 23:14 PT), with the harness of the
[report](page-load-performance.md)'s before-figures, against them and the derived load
times; and intent reads after Ship 4 (Sat 12-12 09:44 PT), section 7.

**Read first:** the [report](page-load-performance.md) (terms, before-figures, derived
times). **This document:** the after-figures, the verdict, the differences from derived,
the team pages that could not load. **[Details](after-the-build-details.md):** how the
runs were made, edge locations, requests, waterfalls and slow runs, other page kinds.

## Terms added here

The [report's terms](page-load-performance.md#terms) hold: content drawn, load mode
(`cold`, `repeat`, `repeat-expired`, `in-site`), semi-warm load, reload, edge location,
fresh page, settled page, unsettled event, the vantage point (a Docker container inside a
virtual machine on a laptop, on Wi-Fi to a home cable connection in the San Francisco Bay
Area; the nearest edge location is San Jose). The target is 250 ms from navigation to
content drawn.

- **performance build**: the build of the report's decided design, the second of three
  ships (Fri 12-11 20:02 PT). **Ship 3**: its fix batch, the third (Fri 12-11 23:14 PT).
- **before**: the morning's median over all runs, section 4 of the report: the main
  campaign Fri 12-11 08:19 to 09:55 PT, and for the real added round trips the morning's
  second build, Fri 12-11 09:59 to 10:15 PT. **after**: the evening's median over all runs, with the
  range (fastest to slowest run).
- **first evening campaign**: the runs after the performance build, Fri 12-11 20:24 to
  21:54 PT. **Ship 3 campaign**: the runs after Ship 3, Fri 12-11 23:33 to 23:54 PT, 7 runs
  per cell, over the cases the fix batch changed and, as a check that nothing regressed,
  cold and semi-warm loads of the focus pages. A row marked **³** is from the Ship 3
  campaign, and the figure in brackets after it is the first evening campaign's median for
  the same cell; every other row is from the first evening campaign.
- **derived**: the design's figure for the case from section 2.2 of the
  [report](page-load-performance.md#22-load-times-under-the-decided-design).
- **semi-warm load** as measured: the page loaded again from a blank page at least 61 s
  (real time) after a first visit in the same browser. **Reload inside the minute**: a
  reload seconds after a load; **after the minute**: at least 61 s later, page on screen.
- **edge as found**: nothing was done to the edge location's copies before the load,
  against the edge-warm runs, in which the runner fetched the page's data files 1 s before
  (details, 6). The tables give the runs with the edge as found.
- **probe**: a page's request for an event's fixed-address copy when it does not know
  whether the event is unsettled; it answers 404 when the event is settled.
- **status line**: the line "Could not load this page's data" a page shows when a file it
  needs cannot be read.

## 1. Verdict

**Every case the design expected to reach 250 ms reaches it at the median.** The one that
missed in the first evening campaign, the past-season match page's reload inside the
minute (314 ms; 3 of 7 runs under), reaches it after Ship 3: 152 ms (5 of 7). The move from
a team page to an event was under 250 ms at the median then (249 ms, 3 of 7 runs over,
against a derived 70 to 90 ms) and is 155 ms after Ship 3 (6 of 7 under).

Cold loads miss 250 ms, as the design expected. They draw 53 to 73% sooner than before and
105 to 219 ms under the low end of derived; on the first evening campaign's figures alone,
43 to 70% sooner and 84 to 164 ms under. Not all of that is the build: the morning was
answered mostly from Los Angeles (parts from Dallas, Boston and Portland) and the evening
wholly from San Jose (data waits 34 to 48 ms against 75 to 84 ms); zone settings changed in
the afternoon; and the cold runs marked ³ came about 20 s apart, so the edge's copies were
current (home 269 ms against 346 in the first evening campaign). The build's own share was
not separated (section 5).

- **Reach 250 ms:** repeat loads (66 to 87 ms); semi-warm loads (95 to 136 ms); reloads
  inside the minute (118 to 206 ms); reloads after the minute of every re-measured page
  (162 to 238 ms) and of 3 of the 6 not re-measured; in-site moves (30 to 200 ms) but one.
- **Miss 250 ms:** every cold load (269 to 475 ms); reloads after the minute, not
  re-measured, of two event pages and team 254's past-season page (262 to 311 ms); the
  move from a current-season event to a team whose other event is not yet read (295 ms,
  first evening campaign, before Ship 3 removed its probe).
- **Slower than before:** against the morning's `repeat`, which the report used for a
  reload, the reloads after the minute of team 254 and the past-season match page (+3 and
  +1 ms) and four not re-measured (+24 to +67 ms). Every other case drew sooner at the
  median, under the conditions above. In-site, home → teams, event → match and match →
  event gained 45, 7 and 58 ms, which the edge location alone could explain (morning moves
  mostly from Dallas, data waits 45 to 70 ms longer); teams → team and team → event 224
  and 175 ms.
- **Not exercised:** no event was unsettled during either campaign, so every page behaved
  as a settled page, home and the current season's views included. The fresh-page path
  was not measured live (section 6).

## 2. Before against after

All on `direct`, every after-run answered wholly from San Jose. Medians and ranges in ms;
9 runs per cell for the first evening campaign's cold and repeat loads, 7 otherwise.
Derived uses the fresh rows for home and the current-season Teams page (2.2 has no settled
row for them); "—": no row. The last column counts runs under 250 ms where not all were.

### Cold

| scenario | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| `home` ³ | 640 | 269 (248–330) [346] | 430–460 | no, 1 of 7 under |
| `teams-2027` ³ | 840 | 294 (261–359) [368] | 470–500 | no |
| `teams-2026` ³ | 1,264 | 342 (299–416) [385] | 530–585 | no |
| `team-254` ³ | 1,160 | 381 (351–535) [436] | 600–680 | no |
| `team-6238`, `team-10500` | 1,185, 1,163 | 475, 440 (353–1,120) | 600–680 | no |
| `team-254-2024` | 1,046 | 447 (370–1,282) | — | no |
| `team-6631-2024` ³ | not measured | 331 (279–445) | — | no |
| `event-2026casnf` ³ | 955 | 381 (338–414) [391] | 530–595 | no |
| `event-2024casj` ³ | 1,079 | 353 (333–420) [415] | 530–595 | no |
| `event-2026new`, `event-2026cc` | 1,088, 1,007 | 425, 423 (352–576) | 530–595 | no |
| `match-2026casnf_qm1` ³ | 769 | 365 (324–448) [437] | 530–595 | no |
| `match-2026casnf_sf1m1` | 834 | 387 (347–522) | 530–595 | no |
| `match-2024casj_qm1` ³ | 817 | 346 (306–475) [406] | 530–595 | no |

### Repeat (the same tab, seconds later; first evening campaign)

Medians 66 to 87 ms against 158 to 535 before, every run of every focus scenario under
250 ms; derived (its nearest, the semi-warm load within 4 hours) 90 to 190 ms. Per
scenario: details, 6.

### Semi-warm load (edge as found)

Before is the morning's `repeat-expired`, the report's closest measured load mode. Derived
is "within 4 h" with the data connection open (fresh rows: open / new).

| scenario | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| `home` ³ | 202 | 130 (113–253) [145] | 120–145 / 230–265 | yes, 6 of 7 |
| `teams-2027` ³ | 248 | 124 (90–136) [128] | 160–190 / 270–310 | yes |
| `teams-2026` ³ | 550 | 102 (94–129) [130] | 90–135 | yes |
| `team-254` ³ | 271 | 95 (76–409) [123] | 90–130 | yes, 6 of 7 |
| `team-6238`, `team-10500` | 267 | 111, 106 (95–134) | 90–130 | yes |
| `team-254-2024` | 242 | 136 (116–173) | — | yes |
| `team-6631-2024` ³ | not measured | 112 (102–160) | — | yes |
| `event-2026casnf` ³ | 305 | 115 (102–155) [130] | 95–150 | yes |
| `event-2026new`, `event-2026cc` | 351, 331 | 135, 135 (119–202) | 95–150 | yes |
| `event-2024casj` ³ | 363 | 111 (102–150) [140] | 95–150 | yes |
| `match-2026casnf_qm1` ³ | 220 | 110 (103–137) [131] | 95–150 | yes |
| `match-2026casnf_sf1m1` | 200 | 125 (104–989) | 95–150 | yes, 6 of 7 |
| `match-2024casj_qm1` ³ | 230 | 120 (96–157) [140] | 95–150 | yes |

### Reloads, inside and after the minute (edge as found)

Before is the morning's `repeat`, which the report used to stand for a reload (a looser
comparison for the reload after the minute). Every reload after the minute in the Ship 3
campaign (63 of 63) and all but one in the first evening campaign (97 of 98) fetched the
document on a new connection (details, 5), so derived is given open / new. The "new"
figure is computed here, not taken from 2.2's table: the open figure plus about 130 ms,
from 2.2's sentence that a reload after the connection has closed "costs about 128 ms more".

| scenario | before | inside: after (range) | derived | after the minute: after (range) | derived, open / new | 250 ms: inside / after |
|---|---|---|---|---|---|---|
| `home` ³ | 206 | 149 (106–226) [166] | 165–205 | 162 (142–187) [209] | 195–220 / 325–350 | yes / yes |
| `teams-2027` ³ | 200 | 122 (95–2,495) [177] | 210–250 | 188 (128–280) [233] | 235–260 / 365–390 | yes, 6 of 7 / yes, 6 of 7 |
| `teams-2026` ³ | 535 | 132 (87–170) [178] | 160–210 | 199 (181–257) [231] | 160–210 / 290–340 | yes / yes, 6 of 7 |
| `team-254` ³ | 179 | 127 (99–168) [158] | 160–200 | 182 (146–201) [248] | 160–200 / 290–330 | yes / yes |
| `team-6238` | 178 | 150 (141–172) | 160–200 | 216 (184–259) | 160–200 / 290–330 | yes / yes, 6 of 7 |
| `team-10500` | 158 | 148 (113–196) | 160–200 | 225 (165–298) | 160–200 / 290–330 | yes / yes, 5 of 7 |
| `team-254-2024` | 247 | 197 (182–243) | — | 296 (228–379) | — | yes / no, 1 of 7 under |
| `team-6631-2024` ³ | not measured | 149 (123–191) | — | 203 (164–252) | — | yes / yes, 6 of 7 |
| `event-2026casnf` ³ | 315 | 167 (144–171) [201] | 170–220 | 204 (177–233) [261] | 170–220 / 290–350 | yes / yes |
| `event-2026new` | 353 | 206 (168–258) | 170–220 | 262 (240–396) | 170–220 / 290–350 | yes, 6 of 7 / no, 3 of 7 under |
| `event-2024casj` ³ | 293 | 158 (137–203) [184] | 170–220 | 238 (190–243) [251] | 170–220 / 290–350 | yes / yes |
| `event-2026cc` | 320 | 185 (166–249) | 170–220 | 311 (229–408) | 170–220 / 290–350 | yes / no, 3 of 7 under |
| `match-2026casnf_qm1` ³ | 180 | 118 (104–134) [167] | 170–220 | 170 (141–204) [204] | 170–220 / 290–350 | yes / yes |
| `match-2026casnf_sf1m1` | 207 | 155 (136–663) | 170–220 | 231 (210–260) | 170–220 / 290–350 | yes, 6 of 7 / yes, 4 of 7 |
| `match-2024casj_qm1` ³ | 192 | 152 (122–664) [314] | 170–220 | 193 (159–350) [233] | 170–220 / 290–350 | yes, 5 of 7 / yes, 6 of 7 |

### In-site moves

Each chain starts with a cold load of its first page; later steps in the same tab. Derived
from section 2.2's in-site column and its table of common paths. The morning's moves were
answered mostly from Dallas (6 of 7 runs; about 20 ms slower per request than Los Angeles),
the evening's from San Jose.

| move | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| home → teams (2027) | 227 | 182 (170–226) | 195–220 | yes |
| teams → team 254 (2027) | 411 | 187 (152–302) | 235–290 | yes, 6 of 7 |
| team 254 (2026) → event 2026casnv ³ | 330 | 155 (131–286) [249, 4 of 7 under] | 70–90 | yes, 6 of 7 |
| event 2026casnv → match qm1 | 69 | 62 (46–90) | 70–90 | yes |
| match → event (back) | 130 | 72 (52–79) | 65–75 | yes |
| event 2027casnf → team 254 (2027) | not measured | 295 (198–333) | 235–290 | no, 2 of 7 under |
| → back; → the same team; → back; → team 581 | not measured | 41; 30; 43; 78 (18–87 in all) | 65–75; 50–65; 65–75; 145–175 | yes |
| event 2026casnf → team 1323 (2026) | not measured | 188 (113–212) | 145–175 | yes |
| → back; → the same team; → back; → team 5940 | not measured | 58; 70; 45; 200 (25–221 in all) | 65–75; 50–65; 65–75; 145–175 | yes |

"→ team 581" and "→ team 5940" are taken from the event page, going back in between.

### Other page kinds and real added round trips (first evening campaign)

Other page kinds (5 runs; details, 6), against a morning answered mostly from Dallas: cold
212 to 660 ms against 388 to 1,218, repeat 32 to 156 against 120 to 369; `docs-rest` drew
in 11 of 15 loads (its frame is the mirror's server's). Through the proxy that adds 68 ms
to every round trip (details, 7), one scenario per focus page kind (`home`, `teams-2027`,
`team-254`, `event-2026casnf`, `match-2026casnf_qm1`): cold 834 to 1,101 ms (before 1,236
to 2,149), repeat 57 to 76 (before 297 to 513); before from Los Angeles, after from San
Jose, so the two sides' underlying round trips differ.

### Requests against the plan's table

The requests match the plan's table
([plan, Verification](../../plans/2026-12-11-page-load-performance-plan.md#verification)),
except rows written for an unsettled event, which could not be checked (none was). Since
Ship 3 the current-season team page reads its events with no probe (the season part
carries, from each event's dates, the span in which it counts as unsettled), and its semi-warm loads and reloads ask for the
index once, after content drawn; in the first evening campaign they asked before it, and
after the minute twice. Lists: details, 4.

## 3. Where after differs from derived

- **Cold loads, 105 to 219 ms under derived.** Document first byte at about 100 to 120 ms
  (derived input 200) and the head script's data request 10 ms later; data waits of 34 to
  48 ms at San Jose (derived input 83). Cold loads are bounded mostly by fetching and
  running the scripts. Home's Ship 3 figure had 12 of 14 data requests answered as cache
  hits, against 16 of 18 revalidated in the first evening campaign (details, 5).
- **Reloads after the minute, mostly under the new-connection figure, several within the
  open one:** no reload waited for data, and a new connection cost 2 to 47 ms of first byte
  here (details, 5), against the 128 ms the report assumed.
- **Team 254 (2026) → event 2026casnv, 155 ms against 70 to 90.** The past-season team page
  does not know the event's state, so it sends the probe and asks for the event's versioned
  file together (both 42 to 55 ms after the click); the page draws once both have answered.
  The versioned file arrived at 76 to 111 ms; in the slowest run the probe's 404 took until
  206 ms and content drawn followed it (286 ms). Then about 50 ms of rendering (48 to 80).
- **`match-2024casj_qm1`, reload inside the minute, 152 ms.** The two slow runs (270, 664
  ms) had no data request; the slower one had a 247 ms stretch of main-thread work in the
  store's read. In the first evening campaign Google Analytics' script ran 122 ms on the
  main thread in the slow runs; it is no longer loaded.
- **Event 2027casnf → team 254 (2027), 295 ms against 235 to 290 (first evening
  campaign).** Three stages, the last a versioned event file asked for after the probe's
  404. Since Ship 3 that probe is not sent (seen in a browser, not timed).
- **Event 2026casnf → team 1323 or 5940 (2026), 188 and 200 ms against 145 to 175:** two
  stages, then 82 and 96 ms from the last data request to content drawn (details, 5).
- **Slow runs** (over twice their median; details, 5): a long stretch of main-thread work
  (Google Analytics' script, the store's read) or one slow request (a 2.4 s document, a
  0.6 to 0.9 s script or data file); team 254's 409 ms semi-warm load is partly unexplained.

## 4. Team pages that could not load, and Google Analytics

**Team pages.** The past-season pages of teams with no current-season record, among them
`/team/6631/2024`, `/team/6631/2025` and `/team/8087/2024`, showed the status line; since
Ship 3 they draw, and two checks fail if such a record goes missing again. They failed
from when the change of PR 83 (merged Fri 12-11 05:19 PT; when it reached the live site is
not known to the hour) went live until the records were written, Fri 12-11 23:19 PT; the
failure was found Fri 12-11 about 22:15 PT. Cause: the mirror's server wrote a team's own
record only for the 4,658 of the 8,527 listed teams with a current-season record; pages
read the other 3,869 from the server, the path PR 83 removed. Ship 3 writes it for every
listed team, and a listed team whose record cannot be read shows the status line. The 89
listed teams with no season at all (0, 12, 18, most of them 2027 rookies) have an empty
record, and their page says "Team not found". Commands and checks: details, 8.

**Google Analytics** is removed from the site in Ship 3; no page requests
`googletagmanager.com` or `google-analytics.com`. Cloudflare Web Analytics stays.

## 5. What differs between the measurements besides the build

- **Time, settings, edge location:** morning Fri 12-11 08:19 to 10:15 PT, evening Fri
  12-11 20:24 to 23:54 PT; zone settings changed in the afternoon (report, 2.3); every
  evening response came from San Jose, none in the morning. Part of every gain is this.
- **Between the two evening campaigns** Ship 3 also removed Google Analytics from every
  page, and the Ship 3 campaign ran its cold loads closer together (63 in 2 min 19 s), so
  more of the edge's 60-second copies were current. Every re-measured cell was faster
  than in the first evening campaign, cells the fix batch did not target by 4 to 77 ms;
  how much is the analytics script and how much the conditions was not separated.
- **No event was unsettled:** no fixed-address copy of an unsettled event was read.
- **The harness** (details, 1 and 2): one more branch in the test for content drawn;
  `repeat-expired` also clears the head script's stored entries (localStorage entries
  naming the data files to ask for early); the scenario `team-6631-2024`. One-minute load
  0.13 to 0.47 before each campaign; 1.38 when the Ship 3 semi-warm and reload runs began,
  straight after its cold loads.

## 6. Not measured

- The fresh-page path live (above); semi-warm loads after 4 hours (HTML expired). After
  Ship 3: the rows not marked ³ (repeat loads, other page kinds, the other team,
  event and match pages, the other in-site moves, real added round trips); the move from a
  current-season event to team 254 without its probe.
- The `phone` and `broadband` profiles, main-thread traces, the 50 and 150 ms real round
  trips, comparing teams on the Compare page (its load was measured): the build's effect
  on a slow phone is not known.
- Icon sheet decode; the render when a hidden tab is first opened; desktop Chrome on the
  laptop; cost to serve and bucket reads after the build.

## 7. Intent reads (Ship 4)

**Ship 4** (Sat 12-12 09:44 PT, build `KjNTR9B5bPxvcMOBeNNm3`) adds **intent reads**: when
a mouse rests 80 ms on an in-site link to a team, event or match page, presses it, or a tap
is released on it, that page's first data read starts
([design](../../specs/2026-12-12-intent-reads-design.md)). Measured for the case a trace of
real use showed (Sat 12-12 07:25 PT): first visits to past-season team and event pages,
Sat 12-12 09:51 to 10:00 PT, `direct`, all from San Jose, a new browser context per move,
2012 to 2019 pages used before by no campaign; three interleaved arms of 12 moves per page
kind: click at once; rest the pointer 150 ms, then click; rest 300 ms, then click. All 72
data responses were cache misses (`MISS`). Click to content drawn, median (maximum), ms:

| page kind | trace | click at once | rest 150 ms | rest 300 ms |
|---|---|---|---|---|
| team (trace: 9 moves) | 261 (461) | 278 (597) | 153 (480) | 64 (101) |
| event (trace: 3 moves) | 244 (511) | 274 (782) | 201 (591) | 70 (326) |
| data arrived before the click | | 0 of 24 | 0 of 24 | 18 of 24 |

- **Click at once** matches the trace: the press starts the read only milliseconds before
  the click, and the miss (138 to 724 ms; median about 200) is most of the time.
- **Rest 150 ms:** the dwell takes 80 ms of it, so the read starts about 80 ms before the
  click. It bought 125 ms (team) and 73 ms (event) at the median, 117 and 191 ms at the
  maximum; no data had arrived by the click, and 4 of the 24 moves still took over 250 ms.
- **Rest 300 ms:** the read starts about 230 ms before the click. Medians 64 and 70 ms,
  the time to draw a page whose data is held; the 6 moves whose miss outlasted the rest
  waited for its end (at most 326 ms).
- **Not bought:** a click without an 80 ms rest, a tap (its release comes milliseconds
  before its click), a miss longer than the rest. How long visitors rest before clicking
  was not measured; the `phone` profile was not run.
- **Live behaviour** (Sat 12-12 09:45 PT): one request per hover-then-click; sweeps, wheel
  steps and touch scrolls start nothing; a scroll in the dwell no longer ends it. Details, 9.
