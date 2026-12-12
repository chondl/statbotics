# Page load performance after the build

The live site measured again after the performance build shipped (Fri 2026-12-11 20:02
PT), with the harness of the [report](page-load-performance.md)'s before-figures, against
them and the derived load times. Waterfalls, request lists and method: [details](after-the-build-details.md).

## Terms added here

The [report's terms](page-load-performance.md#terms) hold: content drawn, load mode
(`cold`, `repeat`, `repeat-expired`, `in-site`), semi-warm load, reload, edge location,
fresh page, settled page, unsettled event, the vantage point (a Docker container inside a
virtual machine on a laptop, on Wi-Fi to a home cable connection in the San Francisco Bay
Area; the nearest edge location is San Jose). The target is 250 ms from navigation to
content drawn.

- **before**: the morning's median over all runs (Fri 12-11 08:19 to 10:15 PT), section 4
  of the report. **after**: the evening's median over all runs (Fri 12-11 20:24 to 21:54
  PT), with the range (fastest to slowest run).
- **derived**: the design's figure for the case from section 2.2 of the
  [report](page-load-performance.md#22-load-times-under-the-decided-design).
- **semi-warm load** as measured: the page loaded again in the same browser at least 61 s
  after a first visit, from a blank page: the HTML in the browser's cache, scripts and
  store present, the store's copies past their minute. The minute was waited out in real
  time.
- **reload inside the minute**: the visitor's reload seconds after a load. **Reload after
  the minute**: a reload at least 61 s later, the page left on screen. Both, and the
  semi-warm load, were also run edge-warm (each page's data files fetched just before, as
  another visitor would have); the tables give the runs with the edge as found (details, 6).

## 1. Verdict

**Every case the design expected to reach 250 ms reaches it at the median, with two
exceptions: the past-season match page's reload inside the minute (314 ms) and the move
from a team page to an event (249 ms, 3 of 7 runs over, derived 70 to 90). Cold loads miss
250 ms, as the design expected, but are 43 to 70% faster than before and 84 to 164 ms
faster than derived.**

- **Reach 250 ms:** repeat loads (66 to 87 ms, every run of every focus scenario);
  semi-warm loads (106 to 145 ms, all but 3 of 98 runs); reloads inside the minute (148 to
  206 ms) except the past-season match page; reloads after the minute of 9 of 14 scenarios
  (204 to 248 ms); in-site moves (30 to 200 ms) except two.
- **Miss 250 ms:** every cold load (346 to 475 ms); reloads after the minute of the event
  pages and the past-season team page (251 to 311 ms; the design gives 290 to 350 ms for a
  settled page's reload on a new connection, which these were); the move from a
  current-season event to a team whose other event is not yet read (295 ms, derived 235 to
  290 for that case).
- **Slower than before:** against the morning's `repeat`, which the report used for a
  reload, the past-season match page's reload inside the minute (+122 ms) and nine reloads
  after the minute (+3 to +69 ms). Every other case of every page is faster.
- **Not exercised:** no event was unsettled during the runs, so every page behaved as a settled page,
  home and the current season's views included. The fresh-page path (data waited for after
  its minute, fixed-address copies of an unsettled event) was not measured live (section 4).

## 2. Before against after

All on `direct`. Every after-run was answered wholly from San Jose, the nearest edge
location, so the median over runs answered wholly from it equals the median over all runs.
Medians and ranges in ms; 9 runs per cell cold and repeat, 7 otherwise. Derived uses the
fresh rows for home and the current-season Teams page (2.2 has no settled row for them);
"—": no row (the past-season team page).

### Cold

| scenario | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| `home` | 640 | 346 (309–407) | 430–460 | no |
| `teams-2027` | 840 | 368 (334–488) | 470–500 | no |
| `teams-2026` | 1,264 | 385 (289–484) | 530–585 | no |
| `team-254` | 1,160 | 436 (399–551) | 600–680 | no |
| `team-6238` | 1,185 | 475 (405–1,120) | 600–680 | no |
| `team-10500` | 1,163 | 440 (353–885) | 600–680 | no |
| `team-254-2024` | 1,046 | 447 (370–1,282) | — | no |
| `event-2026casnf` | 955 | 391 (359–485) | 530–595 | no |
| `event-2026new` | 1,088 | 425 (352–576) | 530–595 | no |
| `event-2024casj` | 1,079 | 415 (346–496) | 530–595 | no |
| `event-2026cc` | 1,007 | 423 (370–529) | 530–595 | no |
| `match-2026casnf_qm1` | 769 | 437 (340–503) | 530–595 | no |
| `match-2026casnf_sf1m1` | 834 | 387 (347–522) | 530–595 | no |
| `match-2024casj_qm1` | 817 | 406 (346–504) | 530–595 | no |

### Repeat (the same tab, seconds later)

Section 2.2 has no column for it; derived is its nearest, the semi-warm load within 4 hours.

| scenario | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| `home` | 206 | 66 (58–107) | 120–145 | yes |
| `teams-2027` | 200 | 71 (64–96) | 160–190 | yes |
| `teams-2026` | 535 | 70 (59–80) | 90–135 | yes |
| `team-254` | 179 | 78 (71–96) | 90–130 | yes |
| `team-6238` | 178 | 74 (70–86) | 90–130 | yes |
| `team-10500` | 158 | 69 (65–77) | 90–130 | yes |
| `team-254-2024` | 247 | 87 (70–109) | — | yes |
| `event-2026casnf` | 315 | 79 (73–86) | 95–150 | yes |
| `event-2026new` | 353 | 87 (67–109) | 95–150 | yes |
| `event-2024casj` | 293 | 75 (63–99) | 95–150 | yes |
| `event-2026cc` | 320 | 78 (58–84) | 95–150 | yes |
| `match-2026casnf_qm1` | 180 | 69 (53–76) | 95–150 | yes |
| `match-2026casnf_sf1m1` | 207 | 73 (62–81) | 95–150 | yes |
| `match-2024casj_qm1` | 192 | 69 (62–100) | 95–150 | yes |

### Semi-warm load (edge as found)

Before is the morning's `repeat-expired`, the report's closest measured load mode. Derived
is "within 4 h" with the data connection open (fresh rows: open / new).

| scenario | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| `home` | 202 | 145 (139–186) | 120–145 / 230–265 | yes |
| `teams-2027` | 248 | 128 (103–156) | 160–190 / 270–310 | yes |
| `teams-2026` | 550 | 130 (105–152) | 90–135 | yes |
| `team-254` | 271 | 123 (110–149) | 90–130 | yes |
| `team-6238` | 267 | 111 (100–134) | 90–130 | yes |
| `team-10500` | 267 | 106 (95–131) | 90–130 | yes |
| `team-254-2024` | 242 | 136 (116–173) | — | yes |
| `event-2026casnf` | 305 | 130 (113–179) | 95–150 | yes |
| `event-2026new` | 351 | 135 (119–202) | 95–150 | yes |
| `event-2024casj` | 363 | 140 (116–179) | 95–150 | yes |
| `event-2026cc` | 331 | 135 (125–177) | 95–150 | yes |
| `match-2026casnf_qm1` | 220 | 131 (116–765) | 95–150 | yes, 6 of 7 runs |
| `match-2026casnf_sf1m1` | 200 | 125 (104–989) | 95–150 | yes, 6 of 7 runs |
| `match-2024casj_qm1` | 230 | 140 (91–591) | 95–150 | yes, 6 of 7 runs |

### Reloads, inside and after the minute (edge as found)

Before is the morning's `repeat`, which the report used to stand for a reload; it came
seconds after the first load, so it is a looser comparison for the reload after the
minute. Every reload after the minute opened a new connection for the document (details,
5), so its derived figure is given open / new: section 2.2 adds about 128 ms for a reload
after the connection has closed (290 to 350 ms for settled event and match pages). The
last column counts runs under 250 ms where not all 7 were.

| scenario | before | inside: after (range) | derived | after the minute: after (range) | derived, open / new | 250 ms: inside / after |
|---|---|---|---|---|---|---|
| `home` | 206 | 166 (119–217) | 165–205 | 209 (185–236) | 195–220 / 325–350 | yes / yes |
| `teams-2027` | 200 | 177 (111–238) | 210–250 | 233 (210–449) | 235–260 / 365–390 | yes / yes |
| `teams-2026` | 535 | 178 (137–282) | 160–210 | 231 (199–273) | 160–210 / 290–340 | yes / yes |
| `team-254` | 179 | 158 (124–209) | 160–200 | 248 (179–267) | 160–200 / 290–330 | yes / yes, 5 of 7 |
| `team-6238` | 178 | 150 (141–172) | 160–200 | 216 (184–259) | 160–200 / 290–330 | yes / yes |
| `team-10500` | 158 | 148 (113–196) | 160–200 | 225 (165–298) | 160–200 / 290–330 | yes / yes |
| `team-254-2024` | 247 | 197 (182–243) | — | 296 (228–379) | — | yes / no |
| `event-2026casnf` | 315 | 201 (155–290) | 170–220 | 261 (226–294) | 170–220 / 290–350 | yes / no |
| `event-2026new` | 353 | 206 (168–258) | 170–220 | 262 (240–396) | 170–220 / 290–350 | yes / no |
| `event-2024casj` | 293 | 184 (166–264) | 170–220 | 251 (227–4,335) | 170–220 / 290–350 | yes / no, 3 of 7 |
| `event-2026cc` | 320 | 185 (166–249) | 170–220 | 311 (229–408) | 170–220 / 290–350 | yes / no |
| `match-2026casnf_qm1` | 180 | 167 (153–280) | 170–220 | 204 (164–282) | 170–220 / 290–350 | yes / yes |
| `match-2026casnf_sf1m1` | 207 | 155 (136–663) | 170–220 | 231 (210–260) | 170–220 / 290–350 | yes / yes, 4 of 7 |
| `match-2024casj_qm1` | 192 | 314 (149–742) | 170–220 | 233 (204–293) | 170–220 / 290–350 | no, 3 of 7 / yes, 5 of 7 |

### In-site moves

Each chain starts with a cold load of its first page; later steps in the same tab. Derived
from section 2.2's in-site column and its table of common paths.

| move | before | after (range) | derived | 250 ms |
|---|---|---|---|---|
| home → teams (2027) | 227 | 182 (170–226) | 195–220 | yes |
| teams → team 254 (2027) | 411 | 187 (152–302) | 235–290 | yes |
| team 254 (2026) → event 2026casnv | 330 | 249 (173–287) | 70–90 | yes, 4 of 7 runs |
| event 2026casnv → match qm1 | 69 | 62 (46–90) | 70–90 | yes |
| match → event (back) | 130 | 72 (52–79) | 65–75 | yes |
| event 2027casnf → team 254 (2027) | not measured | 295 (198–333) | 235–290 | no, 2 of 7 runs |
| → back; → the same team; → back; → team 581 | not measured | 41; 30; 43; 78 (18–87 in all) | 65–75; 50–65; 65–75; 145–175 | yes |
| event 2026casnf → team 1323 (2026) | not measured | 188 (113–212) | 145–175 | yes |
| → back; → the same team; → back; → team 5940 | not measured | 58; 70; 45; 200 (25–221 in all) | 65–75; 50–65; 65–75; 145–175 | yes |

"→ a different team" is taken from the event page, going back in between. Team 254's
derived figure is section 2.2's second-round case (its other event's file not yet read).

### Other page kinds and real added round trips

Other page kinds (5 runs; details, 6) all drew faster than in the morning: cold 212 to
660 ms against 388 to 1,218 (not-found pages 1,740 and 1,780 against 2,041 and 2,115, their
1.5 s timer unchanged), repeat 32 to 156 ms against 120 to 369. `docs-rest` did not draw in
4 of 15 loads because its frame, the mirror's server's API reference, never answered.

Through the proxy that adds 68 ms to every round trip (100 ms in all), 7 runs per cell, as
the morning ran it (details, 7): cold loads of the five focus scenarios take 834 to 1,101 ms
(before 1,236 to 2,149), the added round trips costing 498 to 678 ms against the proxy
adding nothing (before 460 to 741); repeat loads take 57 to 76 ms (before 297 to 513), the
added round trips costing nothing, since no request comes before content drawn.

### Requests against the plan's table

Requests reaching the data address before content drawn, against the plan's table
([plan, Verification](../../plans/2026-12-11-page-load-performance-plan.md#verification);
details, 4): every cold load has its row's list or shape and every reload inside the minute
none, except the current-season team pages' early `manifest` request (the head script's) on
every semi-warm load and reload, plus a second one after the minute, as Ship 2's record
found; nothing waits for them. After the minute home, Teams and the current-season team
page request nothing before content drawn where the plan's rows (written for an unsettled
event) list their fixed-address files: with no event unsettled they are settled pages.

## 3. Where after differs from derived

- **Cold loads, 84 to 164 ms under derived.** Document first byte at about 115 ms (derived
  input 200) and the head script's data request 10 ms later; data waits of 38 to 48 ms at
  San Jose (derived input 83). The last data request ended within about 30 ms of the last
  script (316 to 377 ms), 40 ms after it on current-season team pages (four request
  stages): cold loads are now bounded mostly by fetching and running the scripts.
- **Reloads after the minute, within the new-connection figure, 11 to 91 ms over the
  open-connection one.** No reload waited for data. After a minute idle the document, which
  every reload fetches whole (an edge hit, about 5 KB), came on a new connection: first byte
  95 to 107 ms against 58 to 70 inside the minute. The rest of the gap (10 to 40 ms to
  DOMContentLoaded, -15 to +37 ms after it) holds no request and no long frame; not traced.
- **`match-2024casj_qm1`, reload inside the minute, 314 ms against 170 to 220.** In the slow
  runs Google Analytics' `gtag/js` ran 122 ms on the main thread before the match rendered
  (report 6.12); the fast runs (149 to 181 ms) had no long frame.
- **Team 254 (2026) → event 2026casnv, 249 ms against 70 to 90.** The team page does not know
  the event is settled, so it probes its live copy; `live/event/2026casnv` answered 404
  (118 ms, the edge's copy of the 404 expired) and only then was the versioned file asked
  for, though the index was in memory: the probe added a request stage, where decision D18
  meant it to add only a request. Then about 80 ms of rendering.
- **Event 2027casnf → team 254 (2027), 295 ms against 235 to 290.** Three stages: team part
  file and season part (revalidated at the edge, 126 ms); `team/254` and the probe of 254's
  other event (404); that event's versioned file after the 404, the same order as above.
- **Event 2026casnf → team 1323 or 5940 (2026), 188 and 200 ms against 145 to 175.** Two
  stages (team part file, then the two team files) and about 60 to 70 ms of rendering.

## 4. What differs between the two measurements besides the build

- **Time of day.** Morning Fri 12-11 08:19 to 10:15 PT; evening 20:24 to 21:54 PT.
- **Zone settings changed in the afternoon** (report, 2.3): Smart Tiered Cache at about
  14:55 PT, 0-RTT the same afternoon, Always Use HTTPS at about 15:02 PT. Their separate
  effect was not measured. The evening's reloads after a minute idle opened their document
  connection with no connect time recorded, consistent with a resumed connection (believed).
- **Edge locations.** Every evening response came from San Jose; in the morning none did
  (Los Angeles, with parts of runs from Dallas, Boston and Portland). New connections took
  26 ms to connect against 40 to 43 ms. Part of the cold gain is this, not the build; the
  report found San Jose about 25 ms faster per data request in the afternoon.
- **No event was unsettled.** No page waited for data after its minute, no fixed-address
  copy of an unsettled event was read, and every event of the trailing season 2026 was
  probed (404) and read through the index. Section 2.2's fresh rows remain derived only.
- **Edge copies.** Each cold `home` run and each in-site move to the Teams page was the
  first reader after the edge's 60-second copy expired (revalidated, about 104 to 112 ms
  waits against 38 to 48 for a hit), the slower case of section 2.2.
- **The harness** gained one predicate branch for an event page opened at a tab other than
  Insights (details, 2) and the hint clearing in `repeat-expired`. The machine was quiet
  before each campaign (one-minute load 0.13 to 0.29).

## 5. Not measured

- The fresh-page path live (above), including the first reader after an edge copy expires
  on a fresh page; semi-warm loads after 4 hours (HTML expired).
- The `phone` and `broadband` profiles, main-thread traces, the 50 and 150 ms real round
  trips, the Compare action: the build's effect on a slow phone is not known.
- Icon sheet decode; the render when a hidden tab is first opened; desktop Chrome on the
  laptop; cost to serve and bucket reads after the build.
