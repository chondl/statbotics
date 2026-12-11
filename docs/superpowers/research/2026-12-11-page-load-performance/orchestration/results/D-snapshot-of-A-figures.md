# A: browser measurements

Strand A of the page load performance assessment of statbotics.popcornpenguins.com: what
a real Chromium observes, page kind by page kind. The terms (page kind, scenario, load
mode, network profile, content drawn, shell drawn, request chain) are those of
[common.md](../briefs/common.md); this file adds one load mode, `repeat-expired`, defined
under "Method". Every figure inside a `gen:` block was written by
[report.js](../../harness/report.js) from the raw records in `harness/data/`; none was
typed by hand. The prose outside those blocks reads them.

## What the figures say

1628 records were taken between Fri 12-11 08:19 PT and 09:55 PT, and content drawn was
seen in every one. All figures below are from sections 1 to 9.

- **No page kind meets the 250 ms target in load mode `cold`, on any network profile.**
  The fastest cold medians are on pages with almost no data: blog 364–388 ms, docs-api
  373–444 ms. For the focus page kinds the cold medians are 640–1,570 ms on `direct` and
  `broadband`, and 1,196–4,507 ms on `phone`. The fastest single cold run of any team
  page took 967 ms.
- **In load mode `repeat` (back within a minute, with the data still in IndexedDB),
  most pages meet the target on `direct`.** Home, teams-2027, every team, every match,
  events, matches, compare, blog and two of the docs pages have medians of 120–248 ms.
  Four kinds miss it:
  - the event pages (275–369 ms medians on `direct` and `broadband`);
  - teams for a past season (535–570 ms);
  - docs-rest (285–294 ms);
  - not-found (about 1.6 s).

  On `broadband`, teams-2027 (265 ms) and team-254-2024 (256 ms) are just over the
  target. On `phone`, no repeat median is under 500 ms.
- **The Teams page is the slowest focus page.** `/teams` (2027) has a cold median of
  840 ms on `direct`, 1,022 ms on `broadband` and 2,121 ms on `phone`.
  `/teams?year=2026` takes 1,264, 1,570 and 4,507 ms, and 535–570 ms even in load mode
  `repeat`. For 2026 the largest phase is **render**: 405 ms on `direct` and 1,989 ms
  on `phone`, after all its data has arrived. There is one long task of 286 ms (median,
  `direct`); on `phone` the longest is 1,343 ms. The traces put 684 ms of script on the
  main thread before content drawn on `direct`, and 4,042 ms on `phone`. For 2027 the
  table is smaller, and cold time is spread over document, scripts download (the largest
  phase), index and data.
- **The team page is limited by its request chain.** The largest phase is **data
  files** on the current-season team pages: 474–545 ms on `direct` and about 1.4 s on
  `phone`. The data arrives in 5–6
  levels, one after another: `manifest.bin`; then the team part file, `teams/all` and
  `events/all`; then `team/{n}`; then `team_to_events` and the whole
  `team_years/2027` (398 KiB); then one file per event. Script and rendering after the
  last data file adds only 17–64 ms in load mode `cold` (section 5). The in-site move from teams to team still
  takes 411–415 ms, through 4 levels.
- **The event page** spends its cold time evenly across scripts download, index, data
  (3 levels) and render. Render is 147–193 ms on `direct` and 672–925 ms on `phone`,
  where render is the largest phase for 2 of the 4 events. The match page is the
  lightest focus page: on `direct` its cold time is mostly document, scripts and index,
  and on `phone` the largest phase is data files.
- **Every cold load pays the same fixed costs before any data is asked for**, in
  medians on `direct`:
  - about 200 ms to the end of the HTML, which includes opening a connection
    (108 ms median for TCP and TLS);
  - about 150–280 ms more for the 19–22 scripts and stylesheet named in the HTML
    (324–494 KiB over the wire, all edge `HIT`, each 80–140 ms to first byte);
  - about 40 ms to evaluate them (170–210 ms on `phone`);
  - then 160–230 ms for `manifest.bin`, which in 117 of 126 cold runs opened a new
    connection to the data address (120 ms median to set it up).

  These costs add up to about 600 ms before the first data file can start. That alone
  is more than twice the target.
- **Network or script?** On `direct`, cold, the traces show the main thread idle for
  more than half of the time to content drawn on every focus page except teams-2026,
  where it is idle 49% of the time (section 5). Network waiting dominates there. On
  `phone` the main thread is busy for 1.2–4.9 s per cold load, and busy time exceeds
  idle time on home, teams, the event pages and the match pages. On the team pages, idle
  time is about equal to busy time or larger. Teams-2026 is bound by script and
  rendering on every profile: its render phase is the largest on all three.
- **The edge data centre changed during the campaign.** Most responses came from LAX,
  but whole runs were served from BOS, DFW or PDX. On `direct`, the median time from
  request sent to first byte was 74–83 ms at LAX, 94–103 ms at DFW and 127–136 ms at BOS.
  Cold focus runs answered from BOS had a median content drawn of 1,734 ms, against
  965 ms from LAX. This is part of the spread (section 8).
- **Limit:** in this harness `broadband` hardly differs from `direct`, because Chromium
  applies its emulated latency as a minimum per request and not to connection setup
  (see "Method"). The `broadband` figures are therefore a lower bound for a real 40 ms
  home connection.

## 1. Summary: time to content drawn

Median / 90th percentile, in ms from navigation start (from the click for in-site moves
and actions). A **bold** cell has a median over the target of 250 ms. "not run" marks a
cell outside the matrix (the other page kinds were measured on `direct` and `broadband`
only). Run counts are in section 2.

<!-- gen:summary -->

| scenario | address | cold direct | cold broadband | cold phone | repeat direct | repeat broadband | repeat phone | repeat-expired direct | repeat-expired broadband | repeat-expired phone |
|---|---|---|---|---|---|---|---|---|---|---|
| home | `/` | **640 / 1520** | **708 / 1064** | **1196 / 3792** | 206 / 364 | 227 / 291 | **548 / 754** | 202 / 364 | 236 / 274 | **590 / 719** |
| teams-2027 | `/teams` | **840 / 1492** | **1022 / 1453** | **2121 / 2498** | 200 / 432 | **265 / 375** | **907 / 1064** | 248 / 362 | **320 / 558** | **814 / 976** |
| teams-2026 | `/teams?year=2026` | **1264 / 2024** | **1570 / 2032** | **4507 / 5142** | **535 / 685** | **570 / 792** | **2059 / 2457** | **550 / 757** | **626 / 833** | **2186 / 2702** |
| team-254 | `/team/254` | **1160 / 2182** | **1366 / 2274** | **2813 / 3026** | 179 / 237 | 217 / 319 | **511 / 553** | **271 / 521** | **318 / 446** | **785 / 925** |
| team-6238 | `/team/6238` | **1185 / 2039** | **1389 / 1826** | **2942 / 4325** | 178 / 314 | 186 / 229 | **588 / 761** | **267 / 348** | **292 / 342** | **823 / 944** |
| team-10500 | `/team/10500` | **1163 / 2836** | **1174 / 1810** | **2835 / 3665** | 158 / 320 | 199 / 279 | **532 / 782** | **267 / 435** | **282 / 424** | **855 / 1050** |
| team-254-2024 | `/team/254/2024` | **1046 / 1654** | **981 / 1545** | **2268 / 2774** | 247 / 326 | **256 / 438** | **699 / 734** | 242 / 448 | 236 / 380 | **703 / 1115** |
| event-2026casnf | `/event/2026casnf` | **955 / 1780** | **1072 / 1434** | **2689 / 3399** | **315 / 435** | **275 / 564** | **1060 / 4557** | **305 / 436** | **325 / 372** | **1068 / 1710** |
| event-2026new | `/event/2026new` | **1088 / 1688** | **1215 / 1658** | **2871 / 3296** | **353 / 505** | **324 / 432** | **1158 / 1245** | **351 / 635** | **341 / 400** | **1329 / 2384** |
| event-2024casj | `/event/2024casj` | **1079 / 2062** | **1124 / 1833** | **2673 / 6388** | **293 / 376** | **316 / 358** | **1106 / 2126** | **363 / 455** | **366 / 562** | **1146 / 2341** |
| event-2026cc | `/event/2026cc` | **1007 / 2017** | **1006 / 1677** | **2580 / 2984** | **320 / 453** | **305 / 669** | **1009 / 1375** | **331 / 413** | **282 / 397** | **1045 / 1298** |
| event-2026casnf-simulation | `/event/2026casnf#simulation` | **1218 / 1314** | **1119 / 1272** | not run | **369 / 390** | **361 / 427** | not run | **346 / 376** | **350 / 609** | not run |
| match-2026casnf_qm1 | `/match/2026casnf_qm1` | **769 / 1614** | **879 / 1162** | **2012 / 2057** | 180 / 433 | 189 / 258 | **645 / 1206** | 220 / 345 | 197 / 277 | **632 / 1135** |
| match-2026casnf_sf1m1 | `/match/2026casnf_sf1m1` | **834 / 1436** | **899 / 1346** | **1985 / 2360** | 207 / 280 | 228 / 535 | **610 / 803** | 200 / 396 | 221 / 320 | **622 / 653** |
| match-2024casj_qm1 | `/match/2024casj_qm1` | **817 / 1982** | **888 / 1141** | **2004 / 2133** | 192 / 369 | 195 / 281 | **577 / 1098** | 230 / 401 | 206 / 307 | **636 / 730** |
| events | `/events` | **1048 / 1239** | **938 / 1105** | not run | 212 / 225 | 193 / 289 | not run | **339 / 416** | **259 / 323** | not run |
| matches | `/matches` | **978 / 1058** | **892 / 952** | not run | 174 / 184 | 169 / 224 | not run | **281 / 364** | **273 / 343** | not run |
| compare | `/compare` | **1012 / 1053** | **1001 / 1081** | not run | 164 / 194 | 190 / 267 | not run | **261 / 306** | **251 / 273** | not run |
| blog | `/blog` | **388 / 480** | **364 / 471** | not run | 120 / 153 | 101 / 124 | not run | 128 / 156 | 108 / 116 | not run |
| blog-epa | `/blog/epa` | **516 / 616** | **480 / 616** | not run | 229 / 257 | 219 / 239 | not run | 191 / 218 | 197 / 220 | not run |
| docs-api | `/docs/api` | **444 / 636** | **373 / 556** | not run | 133 / 145 | 128 / 156 | not run | 116 / 140 | 108 / 160 | not run |
| docs-python | `/docs/python` | **977 / 1177** | **799 / 976** | not run | 248 / 308 | 248 / 395 | not run | **255 / 366** | **279 / 363** | not run |
| docs-rest | `/docs/rest` | **1040 / 1101** | **972 / 1239** | not run | **294 / 307** | **285 / 295** | not run | 246 / 280 | **252 / 364** | not run |
| notfound-page | `/no-such-page` | **2041 / 2602** | **2005 / 2044** | not run | **1637 / 1640** | **1630 / 1658** | not run | **1620 / 1638** | **1616 / 1751** | not run |
| notfound-team | `/team/99999` | **2115 / 2255** | **2145 / 3564** | not run | **1638 / 1673** | **1640 / 1689** | not run | **1635 / 1734** | **1613 / 1658** | not run |

In-site moves and in-page actions, timed from the click (or `history.back()`) to content drawn on the target:

| scenario | move | direct | broadband |
|---|---|---|---|
| insite-home-teams | / → click /teams | 227 / 332 | 222 / 259 |
| insite-teams-team | /teams → click /team/254/2027 | **411 / 597** | **415 / 462** |
| insite-team-event | /team/254/2026 → click /event/2026casnv | **330 / 412** | **370 / 506** |
| insite-event-match | /event/2026casnv#qual-matches → click /match/2026casnv_qm1 | 69 / 76 | 65 / 69 |
| insite-match-event-back | match page → history.back() to /event/2026casnv#qual-matches | 130 / 390 | 145 / 209 |
| compare-254 | /compare (then: choose 254) | **484 / 938** | **420 / 623** |

<!-- /gen:summary -->

## 2. Spread per cell

Content drawn in ms: minimum, median, 90th percentile (nearest rank), maximum; the count
of runs over 250 ms; and medians of time to first byte of the document (TTFB), shell
drawn (First Contentful Paint) and Largest Contentful Paint (the last LCP entry before
content drawn).

<!-- gen:spread -->

| scenario | load mode | network profile | runs | not drawn | min | median | p90 | max | runs over 250 ms | TTFB median | shell drawn (FCP) median | LCP median |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | cold | direct | 9 | 0 | 557 | 640 | 1520 | 1520 | 9 of 9 | 200 | 364 | 364 |
| home | cold | broadband | 9 | 0 | 636 | 708 | 1064 | 1064 | 9 of 9 | 221 | 344 | 344 |
| home | cold | phone | 7 | 0 | 1102 | 1196 | 3792 | 3792 | 7 of 7 | 253 | 520 | 520 |
| home | repeat | direct | 9 | 0 | 167 | 206 | 364 | 364 | 4 of 9 | 82 | 112 | 112 |
| home | repeat | broadband | 9 | 0 | 208 | 227 | 291 | 291 | 3 of 9 | 69 | 112 | 112 |
| home | repeat | phone | 7 | 0 | 473 | 548 | 754 | 754 | 7 of 7 | 152 | 212 | 216 |
| home | repeat-expired | direct | 9 | 0 | 149 | 202 | 364 | 364 | 1 of 9 | 79 | 100 | 100 |
| home | repeat-expired | broadband | 9 | 0 | 159 | 236 | 274 | 274 | 1 of 9 | 69 | 92 | 92 |
| home | repeat-expired | phone | 7 | 0 | 448 | 590 | 719 | 719 | 7 of 7 | 152 | 216 | 216 |
| teams-2027 | cold | direct | 9 | 0 | 729 | 840 | 1492 | 1492 | 9 of 9 | 198 | 348 | 348 |
| teams-2027 | cold | broadband | 9 | 0 | 716 | 1022 | 1453 | 1453 | 9 of 9 | 215 | 412 | 412 |
| teams-2027 | cold | phone | 7 | 0 | 1960 | 2121 | 2498 | 2498 | 7 of 7 | 288 | 664 | 664 |
| teams-2027 | repeat | direct | 9 | 0 | 178 | 200 | 432 | 432 | 4 of 9 | 62 | 112 | 112 |
| teams-2027 | repeat | broadband | 9 | 0 | 202 | 265 | 375 | 375 | 5 of 9 | 107 | 160 | 160 |
| teams-2027 | repeat | phone | 7 | 0 | 729 | 907 | 1064 | 1064 | 7 of 7 | 151 | 236 | 236 |
| teams-2027 | repeat-expired | direct | 9 | 0 | 223 | 248 | 362 | 362 | 4 of 9 | 73 | 112 | 112 |
| teams-2027 | repeat-expired | broadband | 9 | 0 | 209 | 320 | 558 | 558 | 7 of 9 | 80 | 112 | 112 |
| teams-2027 | repeat-expired | phone | 7 | 0 | 702 | 814 | 976 | 976 | 7 of 7 | 152 | 256 | 256 |
| teams-2026 | cold | direct | 9 | 0 | 1157 | 1264 | 2024 | 2024 | 9 of 9 | 169 | 340 | 340 |
| teams-2026 | cold | broadband | 9 | 0 | 1424 | 1570 | 2032 | 2032 | 9 of 9 | 231 | 376 | 376 |
| teams-2026 | cold | phone | 7 | 0 | 4178 | 4507 | 5142 | 5142 | 7 of 7 | 291 | 588 | 588 |
| teams-2026 | repeat | direct | 9 | 0 | 514 | 535 | 685 | 685 | 9 of 9 | 75 | 112 | 112 |
| teams-2026 | repeat | broadband | 9 | 0 | 499 | 570 | 792 | 792 | 9 of 9 | 66 | 108 | 108 |
| teams-2026 | repeat | phone | 7 | 0 | 1774 | 2059 | 2457 | 2457 | 7 of 7 | 152 | 216 | 216 |
| teams-2026 | repeat-expired | direct | 9 | 0 | 477 | 550 | 757 | 757 | 9 of 9 | 74 | 112 | 112 |
| teams-2026 | repeat-expired | broadband | 9 | 0 | 548 | 626 | 833 | 833 | 9 of 9 | 67 | 100 | 100 |
| teams-2026 | repeat-expired | phone | 7 | 0 | 1987 | 2186 | 2702 | 2702 | 7 of 7 | 152 | 244 | 244 |
| team-254 | cold | direct | 9 | 0 | 967 | 1160 | 2182 | 2182 | 9 of 9 | 199 | 312 | 312 |
| team-254 | cold | broadband | 9 | 0 | 1084 | 1366 | 2274 | 2274 | 9 of 9 | 255 | 452 | 452 |
| team-254 | cold | phone | 7 | 0 | 2698 | 2813 | 3026 | 3026 | 7 of 7 | 288 | 512 | 2780 |
| team-254 | repeat | direct | 9 | 0 | 144 | 179 | 237 | 237 | 0 of 9 | 69 | 104 | 108 |
| team-254 | repeat | broadband | 9 | 0 | 169 | 217 | 319 | 319 | 2 of 9 | 75 | 128 | 128 |
| team-254 | repeat | phone | 7 | 0 | 468 | 511 | 553 | 553 | 7 of 7 | 152 | 216 | 484 |
| team-254 | repeat-expired | direct | 9 | 0 | 217 | 271 | 521 | 521 | 6 of 9 | 68 | 96 | 96 |
| team-254 | repeat-expired | broadband | 9 | 0 | 242 | 318 | 446 | 446 | 8 of 9 | 76 | 120 | 120 |
| team-254 | repeat-expired | phone | 7 | 0 | 719 | 785 | 925 | 925 | 7 of 7 | 151 | 212 | 776 |
| team-6238 | cold | direct | 9 | 0 | 989 | 1185 | 2039 | 2039 | 9 of 9 | 204 | 336 | 336 |
| team-6238 | cold | broadband | 9 | 0 | 1099 | 1389 | 1826 | 1826 | 9 of 9 | 206 | 324 | 324 |
| team-6238 | cold | phone | 7 | 0 | 2709 | 2942 | 4325 | 4325 | 7 of 7 | 299 | 536 | 2840 |
| team-6238 | repeat | direct | 9 | 0 | 139 | 178 | 314 | 314 | 1 of 9 | 62 | 104 | 104 |
| team-6238 | repeat | broadband | 9 | 0 | 148 | 186 | 229 | 229 | 0 of 9 | 72 | 112 | 112 |
| team-6238 | repeat | phone | 7 | 0 | 473 | 588 | 761 | 761 | 7 of 7 | 153 | 236 | 588 |
| team-6238 | repeat-expired | direct | 9 | 0 | 198 | 267 | 348 | 348 | 6 of 9 | 66 | 96 | 96 |
| team-6238 | repeat-expired | broadband | 9 | 0 | 238 | 292 | 342 | 342 | 5 of 9 | 69 | 100 | 100 |
| team-6238 | repeat-expired | phone | 7 | 0 | 717 | 823 | 944 | 944 | 7 of 7 | 152 | 220 | 284 |
| team-10500 | cold | direct | 9 | 0 | 977 | 1163 | 2836 | 2836 | 9 of 9 | 195 | 292 | 292 |
| team-10500 | cold | broadband | 9 | 0 | 939 | 1174 | 1810 | 1810 | 9 of 9 | 212 | 336 | 336 |
| team-10500 | cold | phone | 7 | 0 | 2748 | 2835 | 3665 | 3665 | 7 of 7 | 277 | 512 | 2832 |
| team-10500 | repeat | direct | 9 | 0 | 127 | 158 | 320 | 320 | 2 of 9 | 66 | 100 | 100 |
| team-10500 | repeat | broadband | 9 | 0 | 151 | 199 | 279 | 279 | 1 of 9 | 78 | 128 | 128 |
| team-10500 | repeat | phone | 7 | 0 | 478 | 532 | 782 | 782 | 7 of 7 | 152 | 216 | 476 |
| team-10500 | repeat-expired | direct | 9 | 0 | 227 | 267 | 435 | 435 | 7 of 9 | 58 | 92 | 92 |
| team-10500 | repeat-expired | broadband | 9 | 0 | 225 | 282 | 424 | 424 | 7 of 9 | 74 | 100 | 100 |
| team-10500 | repeat-expired | phone | 7 | 0 | 672 | 855 | 1050 | 1050 | 7 of 7 | 152 | 240 | 240 |
| team-254-2024 | cold | direct | 9 | 0 | 751 | 1046 | 1654 | 1654 | 9 of 9 | 205 | 376 | 376 |
| team-254-2024 | cold | broadband | 9 | 0 | 866 | 981 | 1545 | 1545 | 9 of 9 | 246 | 388 | 388 |
| team-254-2024 | cold | phone | 7 | 0 | 2192 | 2268 | 2774 | 2774 | 7 of 7 | 248 | 504 | 2264 |
| team-254-2024 | repeat | direct | 9 | 0 | 200 | 247 | 326 | 326 | 4 of 9 | 79 | 108 | 108 |
| team-254-2024 | repeat | broadband | 9 | 0 | 208 | 256 | 438 | 438 | 5 of 9 | 62 | 120 | 120 |
| team-254-2024 | repeat | phone | 7 | 0 | 655 | 699 | 734 | 734 | 7 of 7 | 152 | 228 | 696 |
| team-254-2024 | repeat-expired | direct | 9 | 0 | 201 | 242 | 448 | 448 | 3 of 9 | 69 | 92 | 92 |
| team-254-2024 | repeat-expired | broadband | 9 | 0 | 204 | 236 | 380 | 380 | 4 of 9 | 60 | 88 | 88 |
| team-254-2024 | repeat-expired | phone | 7 | 0 | 657 | 703 | 1115 | 1115 | 7 of 7 | 151 | 212 | 696 |
| event-2026casnf | cold | direct | 9 | 0 | 872 | 955 | 1780 | 1780 | 9 of 9 | 185 | 360 | 948 |
| event-2026casnf | cold | broadband | 9 | 0 | 919 | 1072 | 1434 | 1434 | 9 of 9 | 236 | 428 | 1056 |
| event-2026casnf | cold | phone | 7 | 0 | 2439 | 2689 | 3399 | 3399 | 7 of 7 | 321 | 672 | 2556 |
| event-2026casnf | repeat | direct | 9 | 0 | 260 | 315 | 435 | 435 | 9 of 9 | 66 | 116 | 296 |
| event-2026casnf | repeat | broadband | 9 | 0 | 248 | 275 | 564 | 564 | 8 of 9 | 64 | 104 | 248 |
| event-2026casnf | repeat | phone | 7 | 0 | 945 | 1060 | 4557 | 4557 | 7 of 7 | 152 | 220 | 912 |
| event-2026casnf | repeat-expired | direct | 9 | 0 | 259 | 305 | 436 | 436 | 9 of 9 | 80 | 104 | 292 |
| event-2026casnf | repeat-expired | broadband | 9 | 0 | 270 | 325 | 372 | 372 | 9 of 9 | 75 | 104 | 316 |
| event-2026casnf | repeat-expired | phone | 7 | 0 | 945 | 1068 | 1710 | 1710 | 7 of 7 | 151 | 224 | 940 |
| event-2026new | cold | direct | 9 | 0 | 838 | 1088 | 1688 | 1688 | 9 of 9 | 163 | 312 | 1060 |
| event-2026new | cold | broadband | 9 | 0 | 936 | 1215 | 1658 | 1658 | 9 of 9 | 200 | 352 | 1176 |
| event-2026new | cold | phone | 7 | 0 | 2661 | 2871 | 3296 | 3296 | 7 of 7 | 256 | 500 | 2684 |
| event-2026new | repeat | direct | 9 | 0 | 271 | 353 | 505 | 505 | 9 of 9 | 61 | 128 | 320 |
| event-2026new | repeat | broadband | 9 | 0 | 274 | 324 | 432 | 432 | 9 of 9 | 58 | 100 | 296 |
| event-2026new | repeat | phone | 7 | 0 | 1093 | 1158 | 1245 | 1245 | 7 of 7 | 152 | 220 | 980 |
| event-2026new | repeat-expired | direct | 9 | 0 | 287 | 351 | 635 | 635 | 9 of 9 | 58 | 100 | 328 |
| event-2026new | repeat-expired | broadband | 9 | 0 | 284 | 341 | 400 | 400 | 9 of 9 | 65 | 96 | 312 |
| event-2026new | repeat-expired | phone | 7 | 0 | 1106 | 1329 | 2384 | 2384 | 7 of 7 | 152 | 248 | 1200 |
| event-2024casj | cold | direct | 9 | 0 | 843 | 1079 | 2062 | 2062 | 9 of 9 | 187 | 360 | 1064 |
| event-2024casj | cold | broadband | 9 | 0 | 932 | 1124 | 1833 | 1833 | 9 of 9 | 251 | 436 | 1100 |
| event-2024casj | cold | phone | 7 | 0 | 2549 | 2673 | 6388 | 6388 | 7 of 7 | 287 | 536 | 2520 |
| event-2024casj | repeat | direct | 9 | 0 | 237 | 293 | 376 | 376 | 8 of 9 | 96 | 124 | 268 |
| event-2024casj | repeat | broadband | 9 | 0 | 252 | 316 | 358 | 358 | 9 of 9 | 77 | 120 | 292 |
| event-2024casj | repeat | phone | 7 | 0 | 919 | 1106 | 2126 | 2126 | 7 of 7 | 152 | 208 | 940 |
| event-2024casj | repeat-expired | direct | 9 | 0 | 256 | 363 | 455 | 455 | 9 of 9 | 83 | 116 | 344 |
| event-2024casj | repeat-expired | broadband | 9 | 0 | 307 | 366 | 562 | 562 | 9 of 9 | 88 | 116 | 352 |
| event-2024casj | repeat-expired | phone | 7 | 0 | 983 | 1146 | 2341 | 2341 | 7 of 7 | 152 | 228 | 992 |
| event-2026cc | cold | direct | 9 | 0 | 796 | 1007 | 2017 | 2017 | 9 of 9 | 205 | 352 | 984 |
| event-2026cc | cold | broadband | 9 | 0 | 847 | 1006 | 1677 | 1677 | 9 of 9 | 215 | 392 | 988 |
| event-2026cc | cold | phone | 7 | 0 | 2436 | 2580 | 2984 | 2984 | 7 of 7 | 271 | 536 | 2428 |
| event-2026cc | repeat | direct | 9 | 0 | 286 | 320 | 453 | 453 | 9 of 9 | 70 | 120 | 304 |
| event-2026cc | repeat | broadband | 9 | 0 | 265 | 305 | 669 | 669 | 9 of 9 | 63 | 108 | 280 |
| event-2026cc | repeat | phone | 7 | 0 | 946 | 1009 | 1375 | 1375 | 7 of 7 | 152 | 204 | 888 |
| event-2026cc | repeat-expired | direct | 9 | 0 | 229 | 331 | 413 | 413 | 8 of 9 | 70 | 108 | 292 |
| event-2026cc | repeat-expired | broadband | 9 | 0 | 232 | 282 | 397 | 397 | 8 of 9 | 60 | 96 | 268 |
| event-2026cc | repeat-expired | phone | 7 | 0 | 934 | 1045 | 1298 | 1298 | 7 of 7 | 152 | 224 | 924 |
| event-2026casnf-simulation | cold | direct | 5 | 0 | 1112 | 1218 | 1314 | 1314 | 5 of 5 | 229 | 424 | 1196 |
| event-2026casnf-simulation | cold | broadband | 5 | 0 | 931 | 1119 | 1272 | 1272 | 5 of 5 | 227 | 416 | 1096 |
| event-2026casnf-simulation | repeat | direct | 5 | 0 | 320 | 369 | 390 | 390 | 5 of 5 | 85 | 136 | 336 |
| event-2026casnf-simulation | repeat | broadband | 5 | 0 | 300 | 361 | 427 | 427 | 5 of 5 | 68 | 148 | 320 |
| event-2026casnf-simulation | repeat-expired | direct | 5 | 0 | 288 | 346 | 376 | 376 | 5 of 5 | 84 | 116 | 328 |
| event-2026casnf-simulation | repeat-expired | broadband | 5 | 0 | 283 | 350 | 609 | 609 | 5 of 5 | 67 | 108 | 332 |
| match-2026casnf_qm1 | cold | direct | 9 | 0 | 652 | 769 | 1614 | 1614 | 9 of 9 | 199 | 348 | 348 |
| match-2026casnf_qm1 | cold | broadband | 9 | 0 | 650 | 879 | 1162 | 1162 | 9 of 9 | 186 | 356 | 356 |
| match-2026casnf_qm1 | cold | phone | 7 | 0 | 1903 | 2012 | 2057 | 2057 | 7 of 7 | 286 | 512 | 552 |
| match-2026casnf_qm1 | repeat | direct | 9 | 0 | 153 | 180 | 433 | 433 | 2 of 9 | 66 | 96 | 96 |
| match-2026casnf_qm1 | repeat | broadband | 9 | 0 | 164 | 189 | 258 | 258 | 1 of 9 | 62 | 92 | 92 |
| match-2026casnf_qm1 | repeat | phone | 7 | 0 | 553 | 645 | 1206 | 1206 | 7 of 7 | 152 | 216 | 248 |
| match-2026casnf_qm1 | repeat-expired | direct | 9 | 0 | 145 | 220 | 345 | 345 | 3 of 9 | 71 | 96 | 96 |
| match-2026casnf_qm1 | repeat-expired | broadband | 9 | 0 | 188 | 197 | 277 | 277 | 3 of 9 | 67 | 92 | 92 |
| match-2026casnf_qm1 | repeat-expired | phone | 7 | 0 | 532 | 632 | 1135 | 1135 | 7 of 7 | 152 | 236 | 236 |
| match-2026casnf_sf1m1 | cold | direct | 9 | 0 | 694 | 834 | 1436 | 1436 | 9 of 9 | 206 | 356 | 356 |
| match-2026casnf_sf1m1 | cold | broadband | 9 | 0 | 697 | 899 | 1346 | 1346 | 9 of 9 | 188 | 312 | 312 |
| match-2026casnf_sf1m1 | cold | phone | 7 | 0 | 1869 | 1985 | 2360 | 2360 | 7 of 7 | 309 | 632 | 712 |
| match-2026casnf_sf1m1 | repeat | direct | 9 | 0 | 161 | 207 | 280 | 280 | 3 of 9 | 82 | 108 | 108 |
| match-2026casnf_sf1m1 | repeat | broadband | 9 | 0 | 162 | 228 | 535 | 535 | 3 of 9 | 72 | 116 | 116 |
| match-2026casnf_sf1m1 | repeat | phone | 7 | 0 | 530 | 610 | 803 | 803 | 7 of 7 | 152 | 236 | 248 |
| match-2026casnf_sf1m1 | repeat-expired | direct | 9 | 0 | 181 | 200 | 396 | 396 | 3 of 9 | 71 | 100 | 100 |
| match-2026casnf_sf1m1 | repeat-expired | broadband | 9 | 0 | 193 | 221 | 320 | 320 | 3 of 9 | 71 | 100 | 100 |
| match-2026casnf_sf1m1 | repeat-expired | phone | 7 | 0 | 527 | 622 | 653 | 653 | 7 of 7 | 152 | 212 | 212 |
| match-2024casj_qm1 | cold | direct | 9 | 0 | 633 | 817 | 1982 | 1982 | 9 of 9 | 239 | 372 | 372 |
| match-2024casj_qm1 | cold | broadband | 9 | 0 | 731 | 888 | 1141 | 1141 | 9 of 9 | 205 | 352 | 352 |
| match-2024casj_qm1 | cold | phone | 7 | 0 | 1889 | 2004 | 2133 | 2133 | 7 of 7 | 293 | 616 | 616 |
| match-2024casj_qm1 | repeat | direct | 9 | 0 | 158 | 192 | 369 | 369 | 4 of 9 | 79 | 104 | 104 |
| match-2024casj_qm1 | repeat | broadband | 9 | 0 | 175 | 195 | 281 | 281 | 1 of 9 | 72 | 104 | 104 |
| match-2024casj_qm1 | repeat | phone | 7 | 0 | 525 | 577 | 1098 | 1098 | 7 of 7 | 152 | 216 | 256 |
| match-2024casj_qm1 | repeat-expired | direct | 9 | 0 | 210 | 230 | 401 | 401 | 2 of 9 | 78 | 100 | 100 |
| match-2024casj_qm1 | repeat-expired | broadband | 9 | 0 | 175 | 206 | 307 | 307 | 2 of 9 | 70 | 100 | 100 |
| match-2024casj_qm1 | repeat-expired | phone | 7 | 0 | 589 | 636 | 730 | 730 | 7 of 7 | 152 | 208 | 216 |
| events | cold | direct | 5 | 0 | 941 | 1048 | 1239 | 1239 | 5 of 5 | 281 | 464 | 464 |
| events | cold | broadband | 5 | 0 | 895 | 938 | 1105 | 1105 | 5 of 5 | 244 | 464 | 464 |
| events | repeat | direct | 5 | 0 | 191 | 212 | 225 | 225 | 0 of 5 | 85 | 116 | 116 |
| events | repeat | broadband | 5 | 0 | 186 | 193 | 289 | 289 | 2 of 5 | 81 | 116 | 116 |
| events | repeat-expired | direct | 5 | 0 | 309 | 339 | 416 | 416 | 5 of 5 | 91 | 128 | 128 |
| events | repeat-expired | broadband | 5 | 0 | 241 | 259 | 323 | 323 | 3 of 5 | 68 | 96 | 96 |
| matches | cold | direct | 5 | 0 | 953 | 978 | 1058 | 1058 | 5 of 5 | 270 | 460 | 460 |
| matches | cold | broadband | 5 | 0 | 713 | 892 | 952 | 952 | 5 of 5 | 240 | 392 | 392 |
| matches | repeat | direct | 5 | 0 | 147 | 174 | 184 | 184 | 0 of 5 | 84 | 128 | 128 |
| matches | repeat | broadband | 5 | 0 | 156 | 169 | 224 | 224 | 0 of 5 | 80 | 132 | 132 |
| matches | repeat-expired | direct | 5 | 0 | 247 | 281 | 364 | 364 | 4 of 5 | 89 | 132 | 132 |
| matches | repeat-expired | broadband | 5 | 0 | 221 | 273 | 343 | 343 | 4 of 5 | 88 | 124 | 124 |
| compare | cold | direct | 5 | 0 | 763 | 1012 | 1053 | 1053 | 5 of 5 | 261 | 412 | 412 |
| compare | cold | broadband | 5 | 0 | 732 | 1001 | 1081 | 1081 | 5 of 5 | 258 | 432 | 432 |
| compare | repeat | direct | 5 | 0 | 143 | 164 | 194 | 194 | 0 of 5 | 84 | 116 | 116 |
| compare | repeat | broadband | 5 | 0 | 179 | 190 | 267 | 267 | 1 of 5 | 74 | 112 | 112 |
| compare | repeat-expired | direct | 5 | 0 | 236 | 261 | 306 | 306 | 3 of 5 | 82 | 108 | 108 |
| compare | repeat-expired | broadband | 5 | 0 | 206 | 251 | 273 | 273 | 4 of 5 | 79 | 112 | 112 |
| blog | cold | direct | 5 | 0 | 368 | 388 | 480 | 480 | 5 of 5 | 239 | 388 | – |
| blog | cold | broadband | 5 | 0 | 296 | 364 | 471 | 471 | 5 of 5 | 211 | 364 | 464 |
| blog | repeat | direct | 5 | 0 | 95 | 120 | 153 | 153 | 0 of 5 | 81 | 116 | 116 |
| blog | repeat | broadband | 5 | 0 | 83 | 101 | 124 | 124 | 0 of 5 | 68 | 100 | 94 |
| blog | repeat-expired | direct | 5 | 0 | 88 | 128 | 156 | 156 | 0 of 5 | 90 | 128 | – |
| blog | repeat-expired | broadband | 5 | 0 | 92 | 108 | 116 | 116 | 0 of 5 | 75 | 108 | 102 |
| blog-epa | cold | direct | 5 | 0 | 496 | 516 | 616 | 616 | 5 of 5 | 280 | 516 | – |
| blog-epa | cold | broadband | 5 | 0 | 360 | 480 | 616 | 616 | 5 of 5 | 223 | 480 | – |
| blog-epa | repeat | direct | 5 | 0 | 152 | 229 | 257 | 257 | 1 of 5 | 97 | 164 | – |
| blog-epa | repeat | broadband | 5 | 0 | 134 | 219 | 239 | 239 | 0 of 5 | 85 | 156 | – |
| blog-epa | repeat-expired | direct | 5 | 0 | 128 | 191 | 218 | 218 | 0 of 5 | 94 | 140 | – |
| blog-epa | repeat-expired | broadband | 5 | 0 | 159 | 197 | 220 | 220 | 0 of 5 | 92 | 140 | – |
| docs-api | cold | direct | 5 | 0 | 376 | 444 | 636 | 636 | 5 of 5 | 255 | 444 | – |
| docs-api | cold | broadband | 5 | 0 | 312 | 373 | 556 | 556 | 5 of 5 | 181 | 364 | 364 |
| docs-api | repeat | direct | 5 | 0 | 116 | 133 | 145 | 145 | 0 of 5 | 84 | 132 | 136 |
| docs-api | repeat | broadband | 5 | 0 | 92 | 128 | 156 | 156 | 0 of 5 | 84 | 124 | 122 |
| docs-api | repeat-expired | direct | 5 | 0 | 112 | 116 | 140 | 140 | 0 of 5 | 87 | 116 | – |
| docs-api | repeat-expired | broadband | 5 | 0 | 100 | 108 | 160 | 160 | 0 of 5 | 80 | 108 | 100 |
| docs-python | cold | direct | 5 | 0 | 742 | 977 | 1177 | 1177 | 5 of 5 | 184 | 324 | 324 |
| docs-python | cold | broadband | 5 | 0 | 736 | 799 | 976 | 976 | 5 of 5 | 238 | 412 | 412 |
| docs-python | repeat | direct | 5 | 0 | 220 | 248 | 308 | 308 | 2 of 5 | 87 | 136 | 136 |
| docs-python | repeat | broadband | 5 | 0 | 220 | 248 | 395 | 395 | 2 of 5 | 81 | 116 | 116 |
| docs-python | repeat-expired | direct | 5 | 0 | 199 | 255 | 366 | 366 | 3 of 5 | 78 | 116 | 116 |
| docs-python | repeat-expired | broadband | 5 | 0 | 209 | 279 | 363 | 363 | 3 of 5 | 89 | 120 | 120 |
| docs-rest | cold | direct | 5 | 0 | 878 | 1040 | 1101 | 1101 | 5 of 5 | 258 | 452 | 452 |
| docs-rest | cold | broadband | 5 | 0 | 882 | 972 | 1239 | 1239 | 5 of 5 | 237 | 376 | 376 |
| docs-rest | repeat | direct | 5 | 0 | 264 | 294 | 307 | 307 | 5 of 5 | 82 | 108 | 108 |
| docs-rest | repeat | broadband | 5 | 0 | 248 | 285 | 295 | 295 | 4 of 5 | 69 | 108 | 108 |
| docs-rest | repeat-expired | direct | 5 | 0 | 224 | 246 | 280 | 280 | 2 of 5 | 84 | 116 | 116 |
| docs-rest | repeat-expired | broadband | 5 | 0 | 236 | 252 | 364 | 364 | 3 of 5 | 62 | 88 | 88 |
| notfound-page | cold | direct | 5 | 0 | 1858 | 2041 | 2602 | 2602 | 5 of 5 | 248 | 376 | 376 |
| notfound-page | cold | broadband | 5 | 0 | 1928 | 2005 | 2044 | 2044 | 5 of 5 | 248 | 408 | 408 |
| notfound-page | repeat | direct | 5 | 0 | 1612 | 1637 | 1640 | 1640 | 5 of 5 | 82 | 112 | 112 |
| notfound-page | repeat | broadband | 5 | 0 | 1617 | 1630 | 1658 | 1658 | 5 of 5 | 80 | 116 | 116 |
| notfound-page | repeat-expired | direct | 5 | 0 | 1598 | 1620 | 1638 | 1638 | 5 of 5 | 82 | 112 | 112 |
| notfound-page | repeat-expired | broadband | 5 | 0 | 1611 | 1616 | 1751 | 1751 | 5 of 5 | 76 | 112 | 112 |
| notfound-team | cold | direct | 5 | 0 | 1875 | 2115 | 2255 | 2255 | 5 of 5 | 298 | 512 | 512 |
| notfound-team | cold | broadband | 5 | 0 | 1969 | 2145 | 3564 | 3564 | 5 of 5 | 233 | 480 | 480 |
| notfound-team | repeat | direct | 5 | 0 | 1628 | 1638 | 1673 | 1673 | 5 of 5 | 82 | 120 | 120 |
| notfound-team | repeat | broadband | 5 | 0 | 1613 | 1640 | 1689 | 1689 | 5 of 5 | 74 | 112 | 112 |
| notfound-team | repeat-expired | direct | 5 | 0 | 1631 | 1635 | 1734 | 1734 | 5 of 5 | 90 | 124 | 124 |
| notfound-team | repeat-expired | broadband | 5 | 0 | 1594 | 1613 | 1658 | 1658 | 5 of 5 | 64 | 100 | 100 |
| insite-home-teams | in-site | direct | 7 | 0 | 195 | 227 | 332 | 332 | 1 of 7 | – | – | -1973 |
| insite-home-teams | in-site | broadband | 7 | 0 | 165 | 222 | 259 | 259 | 1 of 7 | – | – | -1932 |
| insite-teams-team | in-site | direct | 7 | 0 | 325 | 411 | 597 | 597 | 7 of 7 | – | – | -2126 |
| insite-teams-team | in-site | broadband | 7 | 0 | 301 | 415 | 462 | 462 | 7 of 7 | – | – | -2192 |
| insite-team-event | in-site | direct | 7 | 0 | 280 | 330 | 412 | 412 | 7 of 7 | – | – | -846 |
| insite-team-event | in-site | broadband | 7 | 0 | 261 | 370 | 506 | 506 | 7 of 7 | – | – | -792 |
| insite-event-match | in-site | direct | 7 | 0 | 54 | 69 | 76 | 76 | 0 of 7 | – | – | -1538 |
| insite-event-match | in-site | broadband | 7 | 0 | 40 | 65 | 69 | 69 | 0 of 7 | – | – | -1541 |
| insite-match-event-back | in-site | direct | 7 | 0 | 118 | 130 | 390 | 390 | 1 of 7 | – | – | -3196 |
| insite-match-event-back | in-site | broadband | 7 | 0 | 115 | 145 | 209 | 209 | 0 of 7 | – | – | -3198 |
| compare-254 | action | direct | 5 | 0 | 477 | 484 | 938 | 938 | 5 of 5 | – | – | -3734 |
| compare-254 | action | broadband | 5 | 0 | 319 | 420 | 623 | 623 | 5 of 5 | – | – | -3818 |

<!-- /gen:spread -->

## 3. Focus scenarios: phases of the time to content drawn

The phases are cut at measured moments of each cold run and add up to that run's
content drawn:

- **document**: navigation start to the end of the HTML response.
- **scripts download**: to the end of the last script named in the HTML.
- **evaluate and hydrate**: to the start of the first request to the data address (the
  page's code has run and asked for data).
- **index**: to the end of `manifest.bin` (on pages that read it first; otherwise the end
  of the first data file).
- **data files**: to the end of the last data file that finished before the content
  drawn predicate held. This covers every further level of the request chain, and the
  main-thread work between levels; the median number of levels is in the column "data
  levels".
- **inflate and parse**: to the end of the last `JSON.parse` of a data file before the
  predicate held.
- **render**: to content drawn (React rendering, style, layout and paint of the data).

A phase whose moment comes earlier than the one before it counts as zero. Each cell is
the median of that phase over the runs, so a row's phases need not add up exactly to
the median content drawn beside them.

<!-- gen:phases -->

**home** (`/`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 200 | 176 | 33 | 183 | 61 | 7 | 21 | 640 | 2.0 | document |
| broadband | 9 | 225 | 153 | 32 | 176 | 80 | 0 | 21 | 708 | 2.0 | document |
| phone | 7 | 259 | 371 | 122 | 332 | 0 | 0 | 81 | 1196 | 1.0 | scripts download |

**teams-2027** (`/teams`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 199 | 220 | 46 | 160 | 106 | 1 | 68 | 840 | 3.0 | scripts download |
| broadband | 9 | 217 | 224 | 44 | 185 | 111 | 4 | 70 | 1022 | 3.0 | scripts download |
| phone | 7 | 296 | 684 | 190 | 316 | 284 | 0 | 267 | 2121 | 3.0 | scripts download |

**teams-2026** (`/teams?year=2026`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 169 | 193 | 51 | 162 | 201 | 39 | 405 | 1264 | 3.0 | render |
| broadband | 9 | 233 | 248 | 46 | 201 | 271 | 42 | 463 | 1570 | 3.0 | render |
| phone | 7 | 299 | 706 | 212 | 293 | 859 | 138 | 1989 | 4507 | 3.0 | render |

**team-254** (`/team/254`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 199 | 191 | 48 | 199 | 499 | 1 | 22 | 1160 | 5.0 | data files |
| broadband | 9 | 257 | 227 | 43 | 203 | 514 | 1 | 19 | 1366 | 5.0 | data files |
| phone | 7 | 294 | 558 | 174 | 290 | 1406 | 2 | 62 | 2813 | 5.0 | data files |

**team-6238** (`/team/6238`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 206 | 196 | 42 | 220 | 545 | 1 | 20 | 1185 | 5.0 | data files |
| broadband | 9 | 208 | 253 | 46 | 229 | 530 | 1 | 23 | 1389 | 5.0 | data files |
| phone | 7 | 306 | 559 | 175 | 330 | 1420 | 4 | 84 | 2942 | 5.0 | data files |

**team-10500** (`/team/10500`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 196 | 280 | 42 | 194 | 474 | 1 | 16 | 1163 | 6.0 | data files |
| broadband | 9 | 214 | 198 | 42 | 213 | 489 | 1 | 18 | 1174 | 6.0 | data files |
| phone | 7 | 283 | 559 | 199 | 315 | 1443 | 2 | 64 | 2835 | 5.0 | data files |

**team-254-2024** (`/team/254/2024`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 205 | 235 | 41 | 174 | 221 | 4 | 61 | 1046 | 4.0 | scripts download |
| broadband | 9 | 249 | 265 | 46 | 185 | 257 | 7 | 65 | 981 | 4.0 | scripts download |
| phone | 7 | 254 | 552 | 179 | 306 | 696 | 14 | 253 | 2268 | 4.0 | data files |

**event-2026casnf** (`/event/2026casnf`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 185 | 193 | 46 | 200 | 187 | 7 | 147 | 955 | 3.0 | index |
| broadband | 9 | 240 | 243 | 47 | 181 | 163 | 9 | 166 | 1072 | 3.0 | scripts download |
| phone | 7 | 328 | 728 | 192 | 291 | 366 | 36 | 672 | 2689 | 3.0 | scripts download |

**event-2026new** (`/event/2026new`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 167 | 181 | 44 | 215 | 189 | 13 | 193 | 1088 | 3.0 | index |
| broadband | 9 | 202 | 214 | 43 | 190 | 187 | 14 | 228 | 1215 | 3.0 | render |
| phone | 7 | 264 | 713 | 173 | 323 | 452 | 43 | 925 | 2871 | 3.0 | render |

**event-2024casj** (`/event/2024casj`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 188 | 241 | 40 | 220 | 198 | 14 | 173 | 1079 | 3.0 | scripts download |
| broadband | 9 | 253 | 273 | 41 | 207 | 144 | 9 | 170 | 1124 | 3.0 | scripts download |
| phone | 7 | 294 | 729 | 186 | 307 | 373 | 31 | 753 | 2673 | 3.0 | render |

**event-2026cc** (`/event/2026cc`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 205 | 238 | 43 | 221 | 142 | 9 | 166 | 1007 | 3.0 | scripts download |
| broadband | 9 | 217 | 261 | 44 | 182 | 141 | 7 | 160 | 1006 | 3.0 | scripts download |
| phone | 7 | 277 | 712 | 176 | 311 | 373 | 28 | 677 | 2580 | 3.0 | scripts download |

**match-2026casnf_qm1** (`/match/2026casnf_qm1`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 203 | 154 | 43 | 193 | 173 | 14 | 33 | 769 | 2.0 | document |
| broadband | 9 | 187 | 220 | 38 | 210 | 159 | 10 | 33 | 879 | 2.0 | scripts download |
| phone | 7 | 296 | 389 | 168 | 363 | 465 | 78 | 219 | 2012 | 2.0 | data files |

**match-2026casnf_sf1m1** (`/match/2026casnf_sf1m1`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 209 | 182 | 42 | 188 | 148 | 10 | 35 | 834 | 2.0 | document |
| broadband | 9 | 191 | 217 | 37 | 204 | 183 | 9 | 32 | 899 | 2.0 | scripts download |
| phone | 7 | 321 | 387 | 188 | 353 | 445 | 63 | 184 | 1985 | 2.0 | data files |

**match-2024casj_qm1** (`/match/2024casj_qm1`), load mode cold, median of each phase over the runs (ms):

| network profile | runs | document | scripts download | evaluate and hydrate | index | data files | inflate and parse | render | content drawn (median) | data levels (median) | largest phase |
|---|---|---|---|---|---|---|---|---|---|---|---|
| direct | 9 | 241 | 192 | 39 | 187 | 177 | 9 | 29 | 817 | 2.0 | document |
| broadband | 9 | 208 | 180 | 39 | 212 | 171 | 9 | 35 | 888 | 2.0 | index |
| phone | 7 | 299 | 387 | 154 | 341 | 481 | 31 | 272 | 2004 | 2.0 | data files |

<!-- /gen:phases -->

## 4. Focus scenarios: the request chain as measured

For each focus scenario, and for each in-site move, the run with the median content
drawn on `broadband`. "data level" and "waited for" are inferred from timing: a data
request is one level below the data request that finished last before it started, and
"+N ms" is the gap between the two. A short gap means the request waited on that one; a
long gap means it waited on main-thread work after it. "inflate + parse" is the
approximate inflate time (from the body's arrival to the start of its `JSON.parse`) and
the exact `JSON.parse` time. Cache: where Chromium took the response from; the
`cf-cache-status` header as Chromium received it.

<!-- gen:chains -->

**home**: the median cold run on broadband (run 6, content drawn at 708 ms; predicate held at 698 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/` |  | 4.8 | 20.9 | 0 | 222 | 225 |  | navigation | network, HIT |
| 2 | 10 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 204.4 | 652.7 | 228 | 293–359 | 369 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 362 | 500 | 504 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 362 | 500 | 558 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 362 | 470 | 484 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 397 | 450 | 451 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `data:/home/listing.bin` | 1 | 2.2 | 1.9 | 400 | 674 | 675 | 0.3 + 0.2 | scripts evaluated (+31 ms after last script arrived) | network, REVALIDATED |
| 8 | `data:/home/live.bin` | 1 | 0.7 | 0.3 | 400 | 675 | 675 | 0.1 + 0.0 | scripts evaluated (+31 ms after last script arrived) | network, REVALIDATED |
| 9 | `site:/cdn-cgi/trace` |  | 0.7 | 0.3 | 400 | 449 | 449 |  | script index-6a0981d7d8791518.js | network |
| 10 | `site:/data/colos.json` |  | 3.6 | 7.7 | 400 | 518 | 520 |  | script index-6a0981d7d8791518.js | network, HIT |
| 11 | `site:/favicon.ico` |  | 5.4 | 14.7 | 403 | 465 | 466 |  | other | network, HIT |
| 12 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 411 | 589 | 597 | 3.1 + 0.1 | scripts evaluated (+42 ms after last script arrived) | network, HIT |
| 13 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 591 | 591 | 591 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 601 | 690 | 741 | 6.4 + 0.8 | data:/manifest.bin (+4 ms) | network, HIT |
| 15 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 601 | 724 | 742 | 1.7 + 0.8 | data:/manifest.bin (+4 ms) | network, HIT |
| 16 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 602 | 603 | 605 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/555-47caa51f19a88a66.js` |  | 0.0 | 278.0 | 602 | 604 | 687 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 602 | 604 | 606 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 603 | 605 | 606 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 603 | 606 | 607 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 603 | 606 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `site:/chunks/324-7e6efe8645b0d382.js` |  | 0.0 | 50.2 | 603 | 606 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 23 | `site:/chunks/775-3b6794a83aaf2f0f.js` |  | 0.0 | 8.0 | 604 | 607 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 24 | `site:/chunks/796-09b1705b17ac57e8.js` |  | 0.0 | 10.0 | 604 | 607 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 25 | `site:/chunks/171-0fb598668379d115.js` |  | 0.0 | 7.1 | 604 | 607 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 26 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 604 | 607 | 608 |  | script main-39e959aec15e6831.js | disk, HIT |
| 27 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 604 | 608 | 609 |  | script main-39e959aec15e6831.js | disk, HIT |
| 28 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 604 | 608 | 609 |  | script main-39e959aec15e6831.js | disk, HIT |

Other hosts contacted before content drawn in this run: 2 requests to static.cloudflareinsights.com, www.googletagmanager.com.

**teams-2027**: the median cold run on broadband (run 8, content drawn at 1022 ms; predicate held at 997 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/teams` |  | 5.0 | 26.7 | 1 | 204 | 206 |  | navigation | network, HIT |
| 2 | 21 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 456.6 | 1409.2 | 213 | 284–437 | 530 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 457 | 589 | 589 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 457 | 547 | 559 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 457 | 567 | 577 |  | document (HTML) | network, HIT |
| 6 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 581 | 762 | 766 | 4.9 + 0.2 | scripts evaluated (+52 ms after last script arrived) | network, HIT |
| 7 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 646 | 646 | 646 |  | script main-39e959aec15e6831.js | disk, HIT |
| 8 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 656 | 656 | 656 |  | script main-39e959aec15e6831.js | disk, HIT |
| 9 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 656 | 656 | 656 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 663 | 663 | 663 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 682 | 683 | 683 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 720 | 721 | 721 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 739 | 739 | 739 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 773 | 932 | 977 | 6.1 + 1.5 | data:/manifest.bin (+7 ms) | network, HIT |
| 15 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 773 | 969 | 978 | 1.1 + 0.9 | data:/manifest.bin (+7 ms) | network, HIT |
| 16 | `data:/v2/team_years/2027.limit=100.metric=epa.d8821573a6e1.bin` | 2 | 10.9 | 10.6 | 774 | 842 | 934 | 1.5 + 0.3 | data:/manifest.bin (+8 ms) | network, HIT |
| 17 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 856 | 969 | 969 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 18 | `site:/favicon.ico` |  | 5.4 | 14.7 | 857 | 943 | 945 |  | other | network, HIT |
| 19 | `data:/icons/2027/4000.bin` | 3 | 376.4 | 375.7 | 986 | 1110 | 1241 | 5.7 + 0.1 | data:/v2/events/all.bin (+8 ms) | network, HIT |
| 20 | `data:/icons/2027/2000.bin` | 3 | 364.3 | 363.6 | 986 | 1149 | 1388 | 14.9 + 1.2 | data:/v2/events/all.bin (+8 ms) | network, HIT |
| 21 | `data:/icons/2027/1000.bin` | 3 | 308.1 | 307.5 | 986 | 1052 | 1267 | 4.9 + 0.2 | data:/v2/events/all.bin (+8 ms) | network, HIT |
| 22 | `data:/icons/2027/0.bin` | 3 | 381.8 | 381.0 | 986 | 1051 | 1427 | 6.6 + 0.5 | data:/v2/events/all.bin (+8 ms) | network, HIT |
| 23 | `data:/icons/2027/7000.bin` | 3 | 264.6 | 263.8 | 987 | 1109 | 1405 | 4.9 + 0.5 | data:/v2/events/all.bin (+8 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**teams-2026**: the median cold run on broadband (run 9, content drawn at 1570 ms; predicate held at 1384 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/teams?year=2026` |  | 5.0 | 26.7 | 0 | 138 | 138 |  | navigation | network, HIT |
| 2 | 21 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 456.9 | 1409.2 | 142 | 206–299 | 375 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 317 | 416 | 416 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 317 | 452 | 488 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 317 | 421 | 437 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 418 | 508 | 509 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 427 | 501 | 504 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 443 | 687 | 692 | 2.2 + 0.2 | scripts evaluated (+68 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 542 | 543 | 543 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 561 | 561 | 561 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 561 | 562 | 563 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 561 | 562 | 563 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 579 | 579 | 579 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 591 | 592 | 593 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 591 | 592 | 593 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 708 | 847 | 889 | 3.6 + 0.6 | data:/manifest.bin (+17 ms) | network, HIT |
| 17 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 708 | 784 | 792 | 3.0 + 0.4 | data:/manifest.bin (+17 ms) | network, HIT |
| 18 | `data:/v2/team_years/2027.limit=100.metric=epa.d8821573a6e1.bin` | 2 | 10.9 | 10.6 | 709 | 789 | 796 | 0.7 + 0.5 | data:/manifest.bin (+17 ms) | network, HIT |
| 19 | `data:/v2/team_years/2026.e53799ecca89.bin` | 2 | 623.6 | 622.6 | 709 | 794 | 989 | 32.1 + 11.2 | data:/manifest.bin (+17 ms) | network, HIT |
| 20 | `data:/icons/2026/4000.bin` | 3 | 397.0 | 396.2 | 1310 | 1372 | 1779 | 5.5 + 0.1 | data:/v2/team_years/2026.bin (+320 ms) | network, HIT |
| 21 | `data:/icons/2026/0.bin` | 3 | 404.5 | 403.7 | 1310 | 1434 | 2013 | 5.2 + 0.2 | data:/v2/team_years/2026.bin (+321 ms) | network, HIT |
| 22 | `data:/icons/2026/1000.bin` | 3 | 321.6 | 320.8 | 1310 | 1410 | 1865 | 5.2 + 0.1 | data:/v2/team_years/2026.bin (+321 ms) | network, HIT |
| 23 | `data:/icons/2026/7000.bin` | 3 | 289.7 | 289.0 | 1310 | 1381 | 1694 | 8.8 + 0.2 | data:/v2/team_years/2026.bin (+321 ms) | network, HIT |
| 24 | `data:/icons/2026/2000.bin` | 3 | 381.1 | 380.4 | 1311 | 1383 | 1955 | 5.1 + 0.1 | data:/v2/team_years/2026.bin (+321 ms) | network, HIT |
| 25 | `data:/icons/2026/3000.bin` | 3 | 376.2 | 375.3 | 1312 | 1381 | 2024 | 5.0 + 0.1 | data:/v2/team_years/2026.bin (+323 ms) | network, HIT |
| 26 | `data:/icons/2026/5000.bin` | 3 | 403.5 | 402.7 | 1312 | 1394 | 2047 | 5.5 + 0.1 | data:/v2/team_years/2026.bin (+323 ms) | network, HIT |
| 27 | `data:/icons/2026/6000.bin` | 3 | 368.5 | 367.8 | 1313 | 1381 | 2033 | 5.0 + 0.0 | data:/v2/team_years/2026.bin (+323 ms) | network, HIT |
| 28 | `data:/icons/2026/8000.bin` | 3 | 378.4 | 377.6 | 1313 | 1435 | 2043 | 5.1 + 0.1 | data:/v2/team_years/2026.bin (+323 ms) | network, HIT |
| 29 | `data:/icons/2026/9000.bin` | 3 | 461.0 | 460.1 | 1313 | 1403 | 2075 | 6.2 + 0.0 | data:/v2/team_years/2026.bin (+324 ms) | network, HIT |
| 30 | `data:/icons/2026/10000.bin` | 3 | 460.8 | 459.9 | 1313 | 1384 | 2076 | 6.1 + 0.1 | data:/v2/team_years/2026.bin (+324 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**team-254**: the median cold run on broadband (run 8, content drawn at 1366 ms; predicate held at 1351 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/team/254` |  | 4.6 | 20.6 | 2 | 220 | 221 |  | navigation | network, HIT |
| 2 | 19 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 324.1 | 1019.8 | 227 | 349–474 | 540 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 495 | 701 | 708 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 495 | 556 | 704 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 495 | 568 | 707 |  | document (HTML) | network, HIT |
| 6 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 585 | 829 | 830 | 2.3 + 0.2 | scripts evaluated (+45 ms after last script arrived) | network, HIT |
| 7 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 720 | 720 | 720 |  | script main-39e959aec15e6831.js | disk, HIT |
| 8 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 720 | 721 | 721 |  | script main-39e959aec15e6831.js | disk, HIT |
| 9 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 720 | 721 | 721 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 720 | 721 | 722 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 720 | 721 | 722 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 720 | 721 | 722 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 721 | 722 | 722 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 721 | 722 | 722 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 722 | 723 | 723 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 819 | 820 | 822 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 819 | 820 | 822 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 819 | 820 | 821 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 819 | 821 | 821 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 836 | 909 | 950 | 3.9 + 0.7 | data:/manifest.bin (+6 ms) | network, HIT |
| 21 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 836 | 894 | 909 | 4.0 + 0.6 | data:/manifest.bin (+6 ms) | network, HIT |
| 22 | `data:/v2/manifest/teams/0.ec906d5236a1.bin` | 2 | 10.0 | 9.7 | 836 | 964 | 967 | 0.2 + 0.2 | data:/manifest.bin (+6 ms) | network, HIT |
| 23 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 967 | 1013 | 1013 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 24 | `site:/favicon.ico` |  | 5.4 | 14.7 | 973 | 1059 | 1060 |  | other | network, HIT |
| 25 | `data:/v2/team/254.079ad394c243.bin` | 3 | 1.4 | 1.1 | 975 | 1057 | 1058 | 0.2 + 0.1 | data:/v2/manifest/teams/0.bin (+9 ms) | network, HIT |
| 26 | `data:/v2/team_to_events.eaca16e5200a.bin` | 4 | 19.5 | 19.2 | 1060 | 1112 | 1118 | 0.9 + 0.5 | data:/v2/team/254.bin (+2 ms) | network, HIT |
| 27 | `data:/v2/team_years/2027.14ce39060731.bin` | 4 | 398.9 | 397.9 | 1060 | 1138 | 1234 | 29.4 + 10.8 | data:/v2/team/254.bin (+2 ms) | network, HIT |
| 28 | `data:/v2/event/2027caetb.e172b967e379.bin` | 5 | 3.6 | 3.2 | 1294 | 1343 | 1344 | 0.2 + 0.2 | data:/v2/team_years/2027.bin (+60 ms) | network, HIT |
| 29 | `data:/v2/event/2027casnf.0d7f53916d87.bin` | 5 | 3.7 | 3.3 | 1294 | 1344 | 1344 | 0.2 + 0.1 | data:/v2/team_years/2027.bin (+60 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**team-6238**: the median cold run on broadband (run 7, content drawn at 1389 ms; predicate held at 1367 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/team/6238` |  | 4.6 | 20.6 | 2 | 153 | 153 |  | navigation | network, HIT |
| 2 | 19 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 323.8 | 1019.8 | 156 | 211–620 | 620 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 233 | 347 | 354 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 233 | 353 | 379 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 233 | 315 | 322 |  | document (HTML) | network, HIT |
| 6 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 436 | 620 | 625 | 2.8 + 0.6 | scripts evaluated (+-184 ms after last script arrived) | network, HIT |
| 7 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 507 | 507 | 508 |  | script main-39e959aec15e6831.js | disk, HIT |
| 8 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 522 | 522 | 528 |  | script main-39e959aec15e6831.js | disk, HIT |
| 9 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 522 | 524 | 526 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 522 | 525 | 527 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 523 | 525 | 527 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 538 | 538 | 539 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 538 | 539 | 546 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 570 | 570 | 571 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 570 | 571 | 571 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 630 | 705 | 734 | 6.1 + 2.2 | data:/manifest.bin (+5 ms) | network, HIT |
| 17 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 630 | 734 | 742 | 3.9 + 0.3 | data:/manifest.bin (+5 ms) | network, HIT |
| 18 | `data:/v2/manifest/teams/6000.f2f67f417bc7.bin` | 2 | 9.6 | 9.3 | 631 | 939 | 942 | 0.6 + 0.3 | data:/manifest.bin (+6 ms) | network, HIT |
| 19 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 646 | 647 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 646 | 647 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 646 | 647 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 646 | 647 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 23 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 700 | 755 | 755 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 24 | `site:/favicon.ico` |  | 5.4 | 14.7 | 701 | 760 | 762 |  | other | network, HIT |
| 25 | `data:/v2/team/6238.87dc7351be30.bin` | 3 | 1.0 | 0.7 | 943 | 1047 | 1048 | 0.3 + 0.1 | data:/v2/manifest/teams/6000.bin (+2 ms) | network, HIT |
| 26 | `data:/v2/team_to_events.eaca16e5200a.bin` | 4 | 19.7 | 19.2 | 1053 | 1159 | 1168 | 1.8 + 1.7 | data:/v2/team/6238.bin (+5 ms) | network, HIT |
| 27 | `data:/v2/team_years/2027.14ce39060731.bin` | 4 | 398.7 | 397.9 | 1053 | 1101 | 1198 | 49.8 + 13.8 | data:/v2/team/6238.bin (+6 ms) | network, HIT |
| 28 | `data:/v2/event/2027capin.b993831ebfde.bin` | 5 | 3.4 | 3.0 | 1289 | 1355 | 1355 | 0.2 + 0.2 | data:/v2/team_years/2027.bin (+91 ms) | network, HIT |
| 29 | `data:/v2/event/2027casac.5fbe97e198c4.bin` | 5 | 3.7 | 3.4 | 1289 | 1360 | 1360 | 0.1 + 0.2 | data:/v2/team_years/2027.bin (+91 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**team-10500**: the median cold run on broadband (run 9, content drawn at 1174 ms; predicate held at 1172 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/team/10500` |  | 4.6 | 20.6 | 3 | 221 | 222 |  | navigation | network, HIT |
| 2 | 19 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 323.8 | 1019.8 | 226 | 300–375 | 387 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 384 | 473 | 475 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 384 | 478 | 502 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 384 | 465 | 468 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 427 | 471 | 471 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 433 | 535 | 539 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 436 | 647 | 649 | 2.9 + 0.2 | scripts evaluated (+49 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 508 | 529 | 529 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 10 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 508 | 508 | 508 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 540 | 540 | 540 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 557 | 558 | 558 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 557 | 558 | 559 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 557 | 558 | 559 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 557 | 559 | 559 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 558 | 559 | 559 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 573 | 573 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 573 | 574 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 573 | 574 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 573 | 574 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 602 | 603 | 603 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 653 | 749 | 816 | 3.8 + 0.8 | data:/manifest.bin (+4 ms) | network, HIT |
| 23 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 653 | 742 | 746 | 2.8 + 0.3 | data:/manifest.bin (+4 ms) | network, HIT |
| 24 | `data:/v2/manifest/teams/10000.3e269e22a25b.bin` | 2 | 19.1 | 18.8 | 653 | 733 | 739 | 1.2 + 0.5 | data:/manifest.bin (+4 ms) | network, HIT |
| 25 | `data:/v2/team/10500.795265bfbd00.bin` | 3 | 0.8 | 0.4 | 741 | 841 | 841 | 0.1 + 0.0 | data:/v2/manifest/teams/10000.bin (+2 ms) | network, HIT |
| 26 | `data:/v2/team_to_events.eaca16e5200a.bin` | 4 | 19.5 | 19.2 | 842 | 902 | 905 | 0.7 + 0.5 | data:/v2/team/10500.bin (+1 ms) | network, HIT |
| 27 | `data:/v2/team_years/2027.14ce39060731.bin` | 4 | 398.9 | 397.9 | 842 | 934 | 1026 | 24.0 + 16.4 | data:/v2/team/10500.bin (+2 ms) | network, HIT |
| 28 | `data:/v2/event/2027caetb.e172b967e379.bin` | 5 | 3.6 | 3.2 | 1090 | 1152 | 1152 | 0.2 + 0.2 | data:/v2/team_years/2027.bin (+64 ms) | network, HIT |
| 29 | `data:/icons/2027/10000.bin` | 6 | 394.0 | 393.2 | 1159 | 1224 | 1298 | 6.6 + 0.1 | data:/v2/event/2027caetb.bin (+7 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 5 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com, www.thebluealliance.com.

**team-254-2024**: the median cold run on broadband (run 8, content drawn at 981 ms; predicate held at 952 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/team/254/2024` |  | 4.6 | 20.6 | 0 | 262 | 263 |  | navigation | network, HIT |
| 2 | 19 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 324.1 | 1019.9 | 269 | 378–450 | 527 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 403 | 502 | 504 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 403 | 471 | 480 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 403 | 486 | 500 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 564 | 619 | 619 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 570 | 620 | 621 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 573 | 711 | 713 | 3.1 + 0.2 | scripts evaluated (+46 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 636 | 636 | 637 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 650 | 667 | 667 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 11 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 651 | 651 | 651 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 651 | 651 | 651 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 664 | 664 | 664 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 701 | 701 | 701 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 701 | 701 | 702 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 701 | 702 | 702 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 701 | 702 | 703 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 702 | 702 | 704 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 702 | 703 | 704 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 702 | 703 | 703 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 702 | 703 | 703 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 718 | 775 | 810 | 5.9 + 0.9 | data:/manifest.bin (+6 ms) | network, HIT |
| 23 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 719 | 806 | 812 | 1.3 + 0.4 | data:/manifest.bin (+6 ms) | network, HIT |
| 24 | `data:/v2/manifest/teams/0.ec906d5236a1.bin` | 2 | 10.1 | 9.7 | 719 | 765 | 765 | 0.4 + 0.1 | data:/manifest.bin (+6 ms) | network, HIT |
| 25 | `data:/v2/team/254.079ad394c243.bin` | 3 | 1.4 | 1.1 | 766 | 822 | 822 | 0.2 + 0.1 | data:/v2/manifest/teams/0.bin (+1 ms) | network, HIT |
| 26 | `data:/hist/2/team/254/2024.bin` | 4 | 45.6 | 45.2 | 830 | 885 | 896 | 2.3 + 0.6 | data:/v2/team/254.bin (+8 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**event-2026casnf**: the median cold run on broadband (run 7, content drawn at 1072 ms; predicate held at 1036 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/event/2026casnf` |  | 4.7 | 20.9 | 1 | 237 | 237 |  | navigation | network, HIT |
| 2 | 22 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 493.6 | 1530.0 | 242 | 333–409 | 536 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 361 | 468 | 472 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 361 | 501 | 527 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 361 | 459 | 479 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 573 | 621 | 622 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 578 | 726 | 727 | 2.8 + 0.2 | scripts evaluated (+42 ms after last script arrived) | network, HIT |
| 8 | `site:/favicon.ico` |  | 5.4 | 14.7 | 579 | 688 | 689 |  | other | network, HIT |
| 9 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 653 | 653 | 654 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 670 | 671 | 671 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 671 | 671 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 671 | 687 | 688 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 13 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 671 | 671 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 671 | 672 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 671 | 672 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 704 | 704 | 704 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 704 | 704 | 704 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 731 | 774 | 807 | 7.0 + 1.8 | data:/manifest.bin (+4 ms) | network, HIT |
| 19 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 731 | 803 | 809 | 1.6 + 0.2 | data:/manifest.bin (+4 ms) | network, HIT |
| 20 | `data:/v2/event/2026casnf.11f5522313b9.bin` | 2 | 104.0 | 103.6 | 732 | 808 | 834 | 6.0 + 1.4 | data:/manifest.bin (+4 ms) | network, HIT |
| 21 | `data:/icons/2026/1000.bin` | 3 | 321.5 | 320.8 | 1019 | 1067 | 1255 | 7.2 + 0.1 | data:/v2/event/2026casnf.bin (+185 ms) | network, HIT |
| 22 | `data:/icons/2026/5000.bin` | 3 | 403.5 | 402.7 | 1019 | 1127 | 1601 | 6.1 + 0.2 | data:/v2/event/2026casnf.bin (+185 ms) | network, HIT |
| 23 | `data:/icons/2026/0.bin` | 3 | 404.7 | 403.7 | 1019 | 1130 | 1636 | 5.3 + 0.1 | data:/v2/event/2026casnf.bin (+185 ms) | network, HIT |
| 24 | `data:/icons/2026/7000.bin` | 3 | 289.8 | 289.0 | 1019 | 1098 | 1597 | 4.0 + 0.1 | data:/v2/event/2026casnf.bin (+185 ms) | network, HIT |
| 25 | `data:/icons/2026/8000.bin` | 3 | 378.4 | 377.6 | 1019 | 1130 | 1733 | 5.2 + 0.3 | data:/v2/event/2026casnf.bin (+185 ms) | network, HIT |
| 26 | `data:/icons/2026/3000.bin` | 3 | 376.1 | 375.3 | 1019 | 1098 | 1680 | 5.1 + 0.1 | data:/v2/event/2026casnf.bin (+186 ms) | network, HIT |
| 27 | `data:/icons/2026/2000.bin` | 3 | 381.1 | 380.4 | 1020 | 1130 | 1742 | 5.8 + 0.4 | data:/v2/event/2026casnf.bin (+186 ms) | network, HIT |
| 28 | `data:/icons/2026/4000.bin` | 3 | 397.0 | 396.2 | 1021 | 1132 | 1769 | 5.3 + 0.1 | data:/v2/event/2026casnf.bin (+187 ms) | network, HIT |
| 29 | `data:/icons/2026/6000.bin` | 3 | 368.5 | 367.8 | 1021 | 1126 | 1757 | 5.1 + 0.3 | data:/v2/event/2026casnf.bin (+187 ms) | network, HIT |
| 30 | `data:/icons/2026/9000.bin` | 3 | 460.9 | 460.1 | 1021 | 1130 | 1797 | 5.9 + 0.1 | data:/v2/event/2026casnf.bin (+187 ms) | network, HIT |
| 31 | `data:/icons/2026/10000.bin` | 3 | 460.7 | 459.9 | 1021 | 1126 | 1798 | 5.9 + 0.0 | data:/v2/event/2026casnf.bin (+187 ms) | network, HIT |
| 32 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 1032 | – | – |  | script 2026casnf | network, HIT |
| 33 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 1033 | – | – |  | script 2026casnf | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**event-2026new**: the median cold run on broadband (run 4, content drawn at 1215 ms; predicate held at 1163 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/event/2026new` |  | 4.7 | 20.9 | 2 | 207 | 209 |  | navigation | network, HIT |
| 2 | 22 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 493.8 | 1530.0 | 212 | 315–463 | 481 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 375 | 479 | 482 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 375 | 441 | 462 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 375 | 462 | 479 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 533 | 587 | 588 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 540 | 662 | 663 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 541 | 760 | 761 | 2.1 + 0.1 | scripts evaluated (+60 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 624 | 624 | 624 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 633 | 634 | 634 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 633 | 634 | 634 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 634 | 634 | 634 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 634 | 634 | 634 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 634 | 634 | 635 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 648 | 648 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 648 | 648 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 667 | 668 | 668 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 763 | 859 | 926 | 4.4 + 0.9 | data:/manifest.bin (+3 ms) | disk, HIT |
| 19 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 764 | 852 | 861 | 2.1 + 0.2 | data:/manifest.bin (+3 ms) | disk, HIT |
| 20 | `data:/v2/event/2026new.6fc7fb0f14b5.bin` | 2 | 196.9 | 196.3 | 764 | 910 | 986 | 10.5 + 5.1 | data:/manifest.bin (+4 ms) | network, HIT |
| 21 | `data:/icons/2026/2000.bin` | 3 | 381.1 | 380.4 | 1138 | 1251 | 1442 | 5.9 + 0.1 | data:/v2/event/2026new.bin (+152 ms) | network, HIT |
| 22 | `data:/icons/2026/9000.bin` | 3 | 461.0 | 460.1 | 1138 | 1218 | 1495 | 6.2 + 0.1 | data:/v2/event/2026new.bin (+152 ms) | network, HIT |
| 23 | `data:/icons/2026/5000.bin` | 3 | 403.5 | 402.7 | 1138 | 1233 | 1791 | 5.5 + 0.2 | data:/v2/event/2026new.bin (+153 ms) | network, HIT |
| 24 | `data:/icons/2026/0.bin` | 3 | 404.5 | 403.7 | 1139 | 1283 | 1860 | 5.7 + 0.3 | data:/v2/event/2026new.bin (+153 ms) | network, HIT |
| 25 | `data:/icons/2026/1000.bin` | 3 | 321.7 | 320.8 | 1139 | 1233 | 1812 | 4.7 + 0.2 | data:/v2/event/2026new.bin (+153 ms) | network, HIT |
| 26 | `data:/icons/2026/6000.bin` | 3 | 368.5 | 367.8 | 1139 | 1251 | 1875 | 5.3 + 2.2 | data:/v2/event/2026new.bin (+153 ms) | network, HIT |
| 27 | `data:/icons/2026/4000.bin` | 3 | 396.9 | 396.2 | 1139 | 1314 | 1912 | 5.4 + 0.1 | data:/v2/event/2026new.bin (+153 ms) | network, HIT |
| 28 | `data:/icons/2026/3000.bin` | 3 | 376.1 | 375.3 | 1140 | 1251 | 1905 | 5.0 + 0.1 | data:/v2/event/2026new.bin (+154 ms) | network, HIT |
| 29 | `data:/icons/2026/7000.bin` | 3 | 289.8 | 289.0 | 1140 | 1283 | 1844 | 4.1 + 0.4 | data:/v2/event/2026new.bin (+155 ms) | network, HIT |
| 30 | `data:/icons/2026/8000.bin` | 3 | 378.4 | 377.6 | 1140 | 1251 | 1916 | 5.1 + 0.3 | data:/v2/event/2026new.bin (+155 ms) | network, HIT |
| 31 | `data:/icons/2026/10000.bin` | 3 | 460.7 | 459.9 | 1141 | 1239 | 1930 | 6.1 + 0.3 | data:/v2/event/2026new.bin (+155 ms) | network, HIT |
| 32 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 1156 | – | – |  | script 2026new | network, HIT |
| 33 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 1159 | – | – |  | script 2026new | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**event-2024casj**: the median cold run on broadband (run 8, content drawn at 1124 ms; predicate held at 1092 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/event/2024casj` |  | 4.7 | 20.9 | 0 | 254 | 254 |  | navigation | network, HIT |
| 2 | 22 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 493.9 | 1530.0 | 261 | 353–429 | 527 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 439 | 537 | 539 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 439 | 537 | 559 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 439 | 573 | 586 |  | document (HTML) | network, HIT |
| 6 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 566 | 806 | 810 | 2.0 + 0.2 | scripts evaluated (+39 ms after last script arrived) | network, REVALIDATED |
| 7 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 647 | 648 | 648 |  | script main-39e959aec15e6831.js | disk, HIT |
| 8 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 661 | 661 | 661 |  | script main-39e959aec15e6831.js | disk, HIT |
| 9 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 661 | 661 | 661 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 661 | 662 | 662 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 678 | 678 | 678 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 678 | 678 | 678 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 678 | 678 | 679 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 678 | 678 | 679 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 729 | 729 | 730 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 821 | 882 | 882 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 17 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 824 | 924 | 966 | 4.8 + 0.7 | data:/manifest.bin (+14 ms) | network, HIT |
| 18 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 825 | 878 | 886 | 2.4 + 0.2 | data:/manifest.bin (+14 ms) | network, HIT |
| 19 | `site:/favicon.ico` |  | 5.4 | 14.7 | 825 | 899 | 899 |  | other | network, HIT |
| 20 | `data:/hist/2/event/2024casj.bin` | 2 | 107.1 | 106.6 | 826 | 894 | 972 | 4.5 + 1.8 | data:/manifest.bin (+15 ms) | network, HIT |
| 21 | `data:/icons/2024/0.bin` | 3 | 340.7 | 340.0 | 1073 | 1203 | 1452 | 4.5 + 0.2 | data:/hist/2/event/2024casj.bin (+101 ms) | network, HIT |
| 22 | `data:/icons/2024/1000.bin` | 3 | 255.8 | 255.1 | 1073 | 1220 | 1395 | 3.5 + 0.1 | data:/hist/2/event/2024casj.bin (+101 ms) | network, HIT |
| 23 | `data:/icons/2024/3000.bin` | 3 | 313.9 | 313.1 | 1073 | 1167 | 1383 | 5.2 + 0.2 | data:/hist/2/event/2024casj.bin (+101 ms) | network, HIT |
| 24 | `data:/icons/2024/2000.bin` | 3 | 322.9 | 322.1 | 1073 | 1152 | 1535 | 4.5 + 0.2 | data:/hist/2/event/2024casj.bin (+101 ms) | network, HIT |
| 25 | `data:/icons/2024/4000.bin` | 3 | 323.6 | 322.9 | 1074 | 1203 | 1646 | 4.6 + 0.3 | data:/hist/2/event/2024casj.bin (+102 ms) | network, HIT |
| 26 | `data:/icons/2024/5000.bin` | 3 | 329.8 | 329.1 | 1074 | 1195 | 1658 | 4.5 + 0.4 | data:/hist/2/event/2024casj.bin (+102 ms) | network, HIT |
| 27 | `data:/icons/2024/6000.bin` | 3 | 291.7 | 291.0 | 1074 | 1212 | 1644 | 3.9 + 0.3 | data:/hist/2/event/2024casj.bin (+103 ms) | network, HIT |
| 28 | `data:/icons/2024/7000.bin` | 3 | 266.2 | 265.5 | 1074 | 1178 | 1639 | 4.1 + 0.1 | data:/hist/2/event/2024casj.bin (+103 ms) | network, HIT |
| 29 | `data:/icons/2024/8000.bin` | 3 | 290.8 | 290.1 | 1075 | 1165 | 1658 | 4.1 + 0.3 | data:/hist/2/event/2024casj.bin (+103 ms) | network, HIT |
| 30 | `data:/icons/2024/9000.bin` | 3 | 343.9 | 343.2 | 1075 | 1178 | 1668 | 4.9 + 0.3 | data:/hist/2/event/2024casj.bin (+103 ms) | network, HIT |
| 31 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 1088 | – | – |  | script 2024casj | network, HIT |
| 32 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 1089 | – | – |  | script 2024casj | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**event-2026cc**: the median cold run on broadband (run 7, content drawn at 1006 ms; predicate held at 963 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/event/2026cc` |  | 4.7 | 20.9 | 2 | 209 | 211 |  | navigation | network, HIT |
| 2 | 22 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 493.6 | 1530.0 | 219 | 308–407 | 502 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.5 | 14.7 | 416 | 505 | 506 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 417 | 690 | 710 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 417 | 537 | 548 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 540 | 615 | 615 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 542 | 696 | 700 | 3.1 + 0.2 | scripts evaluated (+41 ms after last script arrived) | network, HIT |
| 8 | `site:/favicon.ico` |  | 5.4 | 14.7 | 543 | 669 | 670 |  | other | network, HIT |
| 9 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 621 | 622 | 622 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 634 | 634 | 635 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 635 | 635 | 635 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 635 | 635 | 635 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 664 | 664 | 664 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 705 | 819 | 845 | 4.2 + 1.1 | data:/manifest.bin (+4 ms) | network, HIT |
| 15 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 705 | 762 | 765 | 3.6 + 1.6 | data:/manifest.bin (+5 ms) | network, HIT |
| 16 | `data:/v2/event/2026cc.e256650faa41.bin` | 2 | 111.4 | 111.0 | 706 | 773 | 805 | 7.7 + 2.6 | data:/manifest.bin (+6 ms) | network, HIT |
| 17 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 718 | 719 | 719 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 718 | 719 | 720 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 719 | 719 | 720 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 719 | 720 | 720 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `data:/icons/2026/4000.bin` | 3 | 396.9 | 396.2 | 938 | 1002 | 1177 | 6.4 + 0.1 | data:/v2/teams/all.bin (+93 ms) | network, HIT |
| 22 | `data:/icons/2026/2000.bin` | 3 | 381.3 | 380.4 | 938 | 1002 | 1323 | 5.3 + 0.1 | data:/v2/teams/all.bin (+93 ms) | network, HIT |
| 23 | `data:/icons/2026/9000.bin` | 3 | 461.0 | 460.1 | 938 | 1017 | 1548 | 6.3 + 0.4 | data:/v2/teams/all.bin (+93 ms) | network, HIT |
| 24 | `data:/icons/2026/0.bin` | 3 | 404.5 | 403.7 | 938 | 1002 | 1555 | 5.5 + 0.1 | data:/v2/teams/all.bin (+93 ms) | network, HIT |
| 25 | `data:/icons/2026/5000.bin` | 3 | 403.5 | 402.7 | 938 | 1025 | 1572 | 5.2 + 0.1 | data:/v2/teams/all.bin (+93 ms) | network, HIT |
| 26 | `data:/icons/2026/6000.bin` | 3 | 368.5 | 367.8 | 939 | 981 | 1529 | 4.9 + 0.2 | data:/v2/teams/all.bin (+94 ms) | network, HIT |
| 27 | `data:/icons/2026/1000.bin` | 3 | 321.5 | 320.8 | 940 | 1026 | 1543 | 4.4 + 0.3 | data:/v2/teams/all.bin (+95 ms) | network, HIT |
| 28 | `data:/icons/2026/3000.bin` | 3 | 376.1 | 375.3 | 940 | 983 | 1563 | 4.9 + 0.0 | data:/v2/teams/all.bin (+95 ms) | network, HIT |
| 29 | `data:/icons/2026/8000.bin` | 3 | 378.3 | 377.6 | 940 | 1010 | 1579 | 5.1 + 0.1 | data:/v2/teams/all.bin (+95 ms) | network, HIT |
| 30 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 952 | – | – |  | script 2026cc | network, HIT |
| 31 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 956 | – | – |  | script 2026cc | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**match-2026casnf_qm1**: the median cold run on broadband (run 3, content drawn at 879 ms; predicate held at 866 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/match/2026casnf_qm1` |  | 4.5 | 19.9 | 1 | 226 | 226 |  | navigation | network, HIT |
| 2 | 11 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 212.3 | 689.2 | 230 | 300–378 | 388 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.5 | 14.7 | 357 | 461 | 462 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 357 | 474 | 507 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 357 | 499 | 529 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 419 | 473 | 473 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 425 | 496 | 499 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 426 | 671 | 673 | 2.1 + 0.1 | scripts evaluated (+39 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 544 | 545 | 545 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 563 | 563 | 563 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 574 | 647 | 647 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 12 | `site:/chunks/775-3b6794a83aaf2f0f.js` |  | 0.0 | 8.0 | 574 | 574 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 13 | `site:/chunks/796-09b1705b17ac57e8.js` |  | 0.0 | 10.0 | 574 | 575 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/171-0fb598668379d115.js` |  | 0.0 | 7.1 | 574 | 647 | 647 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 15 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 574 | 575 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 574 | 575 | 575 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 575 | 575 | 576 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 590 | 590 | 590 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 651 | 651 | 652 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/555-47caa51f19a88a66.js` |  | 0.0 | 278.0 | 651 | 651 | 652 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 651 | 651 | 652 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 651 | 652 | 652 |  | script main-39e959aec15e6831.js | disk, HIT |
| 23 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 656 | 657 | 658 |  | script main-39e959aec15e6831.js | disk, HIT |
| 24 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 656 | 657 | 658 |  | script main-39e959aec15e6831.js | disk, HIT |
| 25 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 656 | 657 | 658 |  | script main-39e959aec15e6831.js | disk, HIT |
| 26 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 656 | 657 | 658 |  | script main-39e959aec15e6831.js | disk, HIT |
| 27 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 676 | 789 | 827 | 6.7 + 0.9 | data:/manifest.bin (+3 ms) | network, HIT |
| 28 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 676 | 789 | 827 | 1.5 + 0.3 | data:/manifest.bin (+3 ms) | network, HIT |
| 29 | `data:/v2/event/2026casnf.11f5522313b9.bin` | 2 | 104.0 | 103.6 | 677 | 744 | 832 | 5.6 + 2.2 | data:/manifest.bin (+3 ms) | network, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**match-2026casnf_sf1m1**: the median cold run on broadband (run 8, content drawn at 899 ms; predicate held at 883 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/match/2026casnf_sf1m1` |  | 4.5 | 19.9 | 1 | 211 | 212 |  | navigation | network, HIT |
| 2 | 11 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 212.1 | 689.2 | 216 | 302–427 | 429 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 377 | 472 | 473 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 377 | 604 | 645 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 377 | 494 | 506 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 450 | 508 | 508 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 456 | 568 | 571 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 458 | 669 | 672 | 2.9 + 0.0 | scripts evaluated (+30 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 579 | 580 | 580 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 588 | 589 | 589 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 589 | 589 | 589 |  | script main-39e959aec15e6831.js | disk, HIT |
| 12 | `site:/chunks/555-47caa51f19a88a66.js` |  | 0.0 | 278.0 | 589 | 647 | 709 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 13 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 589 | 589 | 589 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 589 | 589 | 590 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 655 | 655 | 655 |  | script main-39e959aec15e6831.js | disk, HIT |
| 16 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 671 | 672 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/775-3b6794a83aaf2f0f.js` |  | 0.0 | 8.0 | 671 | 672 | 672 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/796-09b1705b17ac57e8.js` |  | 0.0 | 10.0 | 671 | 672 | 673 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 671 | 672 | 673 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 671 | 672 | 673 |  | script main-39e959aec15e6831.js | disk, HIT |
| 21 | `site:/chunks/171-0fb598668379d115.js` |  | 0.0 | 7.1 | 671 | 673 | 673 |  | script main-39e959aec15e6831.js | disk, HIT |
| 22 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 672 | 673 | 673 |  | script main-39e959aec15e6831.js | disk, HIT |
| 23 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 675 | 814 | 848 | 5.5 + 0.9 | data:/manifest.bin (+4 ms) | network, HIT |
| 24 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 676 | 831 | 849 | 1.3 + 0.2 | data:/manifest.bin (+4 ms) | network, HIT |
| 25 | `data:/v2/event/2026casnf.11f5522313b9.bin` | 2 | 104.0 | 103.6 | 679 | 768 | 856 | 4.7 + 2.0 | data:/manifest.bin (+7 ms) | network, HIT |
| 26 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 726 | 726 | 728 |  | script main-39e959aec15e6831.js | disk, HIT |
| 27 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 726 | 727 | 728 |  | script main-39e959aec15e6831.js | disk, HIT |
| 28 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 726 | 727 | 727 |  | script main-39e959aec15e6831.js | disk, HIT |
| 29 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 726 | 727 | 727 |  | script main-39e959aec15e6831.js | disk, MISS |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**match-2024casj_qm1**: the median cold run on broadband (run 8, content drawn at 888 ms; predicate held at 873 ms). Requests to the site and the data address that started before the predicate held; times in ms from navigation start.

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/match/2024casj_qm1` |  | 4.5 | 19.9 | 1 | 186 | 188 |  | navigation | network, HIT |
| 2 | 11 scripts and stylesheet named in the HTML (`_next/static/…`) |  | 212.1 | 689.2 | 190 | 246–523 | 523 |  | document (HTML) | network, HIT |
| 3 | `site:/circ_favicon.ico` |  | 5.4 | 14.7 | 269 | 470 | 470 |  | document (HTML) | network, HIT |
| 4 | `site:/tba.png` |  | 49.5 | 49.0 | 270 | 357 | 397 |  | document (HTML) | network, HIT |
| 5 | `site:/wcp.png` |  | 22.4 | 21.9 | 270 | 367 | 401 |  | document (HTML) | network, HIT |
| 6 | `site:/cdn-cgi/rum?` |  | 0.5 | 0.0 | 552 | 621 | 621 |  | script vce701823e78c4301a35b7e07294d8 | network |
| 7 | `site:/favicon.ico` |  | 5.4 | 14.7 | 558 | 635 | 636 |  | other | network, HIT |
| 8 | `data:/manifest.bin` | 1 | 9.2 | 8.7 | 561 | 719 | 726 | 2.1 + 0.2 | scripts evaluated (+38 ms after last script arrived) | network, HIT |
| 9 | `site:/chunks/pages/index-6a0981d7d8791518.js` |  | 0.0 | 51.0 | 670 | 671 | 671 |  | script main-39e959aec15e6831.js | disk, HIT |
| 10 | `site:/chunks/d7eeaac4-8c496bcc654b544e.js` |  | 0.0 | 1.3 | 688 | 689 | 689 |  | script main-39e959aec15e6831.js | disk, HIT |
| 11 | `site:/chunks/555-47caa51f19a88a66.js` |  | 0.0 | 278.0 | 688 | 713 | 820 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 12 | `site:/chunks/824-60d05ab23a720267.js` |  | 0.0 | 10.0 | 689 | 766 | 775 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 13 | `site:/chunks/pages/compare-a936213136bb0765.js` |  | 0.0 | 12.0 | 689 | 689 | 689 |  | script main-39e959aec15e6831.js | disk, HIT |
| 14 | `site:/chunks/pages/blog-1146474ca1e8a89c.js` |  | 0.0 | 2.1 | 715 | 716 | 716 |  | script main-39e959aec15e6831.js | disk, HIT |
| 15 | `site:/chunks/1a48c3c1-2cf6ffc3964fd9cf.js` |  | 0.0 | 0.6 | 723 | 754 | 754 |  | script main-39e959aec15e6831.js | prefetch, HIT |
| 16 | `site:/chunks/775-3b6794a83aaf2f0f.js` |  | 0.0 | 8.0 | 723 | 724 | 724 |  | script main-39e959aec15e6831.js | disk, HIT |
| 17 | `site:/chunks/796-09b1705b17ac57e8.js` |  | 0.0 | 10.0 | 723 | 724 | 724 |  | script main-39e959aec15e6831.js | disk, HIT |
| 18 | `site:/chunks/171-0fb598668379d115.js` |  | 0.0 | 7.1 | 724 | 724 | 724 |  | script main-39e959aec15e6831.js | disk, HIT |
| 19 | `site:/chunks/pages/events-3481f92132854512.js` |  | 0.0 | 28.8 | 724 | 724 | 725 |  | script main-39e959aec15e6831.js | disk, HIT |
| 20 | `data:/v2/teams/all.e994d00bac0d.bin` | 2 | 93.3 | 92.9 | 729 | 775 | 815 | 7.2 + 0.6 | data:/manifest.bin (+3 ms) | network, HIT |
| 21 | `data:/v2/events/all.cc916f9949ee.bin` | 2 | 22.2 | 21.9 | 729 | 805 | 820 | 1.0 + 0.3 | data:/manifest.bin (+3 ms) | network, HIT |
| 22 | `data:/hist/2/event/2024casj.bin` | 2 | 107.1 | 106.6 | 729 | 806 | 838 | 7.0 + 1.6 | data:/manifest.bin (+3 ms) | network, HIT |
| 23 | `site:/chunks/92-0c6ad559d9e0c146.js` |  | 0.0 | 20.0 | 732 | 733 | 733 |  | script main-39e959aec15e6831.js | disk, HIT |
| 24 | `site:/chunks/pages/matches-9994731ab273fb70.js` |  | 0.0 | 19.3 | 732 | 733 | 733 |  | script main-39e959aec15e6831.js | disk, HIT |
| 25 | `site:/chunks/pages/docs/api-d562e817ecd7351c.js` |  | 0.0 | 7.8 | 801 | 801 | 802 |  | script main-39e959aec15e6831.js | disk, HIT |
| 26 | `site:/chunks/4b358913-2010cdaefbf1edd3.js` |  | 0.0 | 293.8 | 835 | 836 | 837 |  | script main-39e959aec15e6831.js | disk, HIT |
| 27 | `site:/chunks/666-86eb6a0809d161c6.js` |  | 0.0 | 114.6 | 835 | 837 | 837 |  | script main-39e959aec15e6831.js | disk, HIT |
| 28 | `site:/chunks/366-22c71ce57ab03eb5.js` |  | 0.0 | 24.3 | 835 | 837 | 837 |  | script main-39e959aec15e6831.js | disk, HIT |
| 29 | `site:/chunks/pages/teams-4e3bbb9e39185a66.js` |  | 0.0 | 9.5 | 836 | 837 | 837 |  | script main-39e959aec15e6831.js | disk, HIT |

Other hosts contacted before content drawn in this run: 3 requests to static.cloudflareinsights.com, www.googletagmanager.com, www.google-analytics.com.

**insite-home-teams**: the median in-site run on broadband (run 7, content drawn at 222 ms; predicate held at 185 ms). Requests to the site and the data address that started before the predicate held; times in ms from the click (`/ → click /teams`).

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/favicon.ico` |  | 0.5 | 14.7 | 41 | 133 | 133 |  | other | network, HIT |
| 2 | `data:/v2/team_years/2027.limit=100.metric=epa.d8821573a6e1.bin` | 1 | 11.0 | 10.6 | 48 | 112 | 113 | 1.0 + 0.5 | the page's code after the move | network, HIT |

Other hosts contacted before content drawn in this run: none.

**insite-teams-team**: the median in-site run on broadband (run 7, content drawn at 415 ms; predicate held at 393 ms). Requests to the site and the data address that started before the predicate held; times in ms from the click (`/teams → click /team/254/2027`).

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/favicon.ico` |  | 0.5 | 14.7 | 31 | 119 | 120 |  | other | network, HIT |
| 2 | `data:/v2/manifest/teams/0.ec906d5236a1.bin` | 1 | 10.1 | 9.7 | 34 | 111 | 121 | 4.8 + 4.6 | the page's code after the move | network, HIT |
| 3 | `data:/v2/team/254.079ad394c243.bin` | 2 | 1.4 | 1.1 | 134 | 214 | 215 | 0.1 + 0.2 | data:/v2/manifest/teams/0.bin (+13 ms) | network, HIT |
| 4 | `data:/v2/team_to_events.eaca16e5200a.bin` | 3 | 19.5 | 19.2 | 224 | 303 | 307 | 1.0 + 0.8 | data:/v2/team/254.bin (+10 ms) | network, HIT |
| 5 | `data:/v2/event/2027caetb.e172b967e379.bin` | 4 | 3.5 | 3.2 | 313 | 385 | 385 | 0.3 + 0.4 | data:/v2/team_to_events.bin (+6 ms) | network, HIT |
| 6 | `data:/v2/event/2027casnf.0d7f53916d87.bin` | 4 | 3.8 | 3.3 | 313 | 381 | 382 | 0.3 + 0.3 | data:/v2/team_to_events.bin (+7 ms) | network, HIT |
| 7 | `site:/first-mark.svg` |  | 2.5 | 4.8 | 393 | 469 | 471 |  | other | network, HIT |

Other hosts contacted before content drawn in this run: none.

**insite-team-event**: the median in-site run on broadband (run 3, content drawn at 370 ms; predicate held at 329 ms). Requests to the site and the data address that started before the predicate held; times in ms from the click (`/team/254/2026 → click /event/2026casnv`).

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/favicon.ico` |  | 0.5 | 14.7 | 34 | 96 | 97 |  | other | network, HIT |
| 2 | `data:/v2/event/2026casnv.e99c9d9563f5.bin` | 1 | 103.4 | 102.9 | 70 | 165 | 184 | 5.0 + 2.2 | the page's code after the move | network, HIT |
| 3 | `data:/icons/2026/9000.bin` | 2 | 460.9 | 460.1 | 306 | 421 | 844 | 6.2 + 0.1 | data:/v2/event/2026casnv.bin (+122 ms) | network, HIT |
| 4 | `data:/icons/2026/3000.bin` | 2 | 376.1 | 375.3 | 306 | 400 | 634 | 5.2 + 0.0 | data:/v2/event/2026casnv.bin (+122 ms) | network, HIT |
| 5 | `data:/icons/2026/5000.bin` | 2 | 403.5 | 402.7 | 306 | 402 | 921 | 5.5 + 0.3 | data:/v2/event/2026casnv.bin (+123 ms) | network, HIT |
| 6 | `data:/icons/2026/2000.bin` | 2 | 381.1 | 380.4 | 307 | 429 | 953 | 5.2 + 0.3 | data:/v2/event/2026casnv.bin (+123 ms) | network, HIT |
| 7 | `data:/icons/2026/6000.bin` | 2 | 368.5 | 367.8 | 307 | 383 | 849 | 5.3 + 0.3 | data:/v2/event/2026casnv.bin (+123 ms) | network, HIT |
| 8 | `data:/icons/2026/1000.bin` | 2 | 321.5 | 320.8 | 307 | 401 | 966 | 4.6 + 0.2 | data:/v2/event/2026casnv.bin (+123 ms) | network, HIT |
| 9 | `data:/icons/2026/4000.bin` | 2 | 396.9 | 396.2 | 307 | 402 | 1007 | 5.1 + 0.1 | data:/v2/event/2026casnv.bin (+124 ms) | network, HIT |
| 10 | `data:/icons/2026/7000.bin` | 2 | 289.6 | 289.0 | 308 | 407 | 956 | 4.1 + 0.2 | data:/v2/event/2026casnv.bin (+124 ms) | network, HIT |
| 11 | `data:/icons/2026/8000.bin` | 2 | 378.5 | 377.6 | 308 | 406 | 1004 | 4.9 + 0.0 | data:/v2/event/2026casnv.bin (+124 ms) | network, HIT |
| 12 | `data:/icons/2026/10000.bin` | 2 | 460.7 | 459.9 | 308 | 406 | 1022 | 5.9 + 0.1 | data:/v2/event/2026casnv.bin (+124 ms) | network, HIT |
| 13 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 323 | – | – |  | script 2026casnv | network, HIT |
| 14 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 325 | – | – |  | script 2026casnv | network, HIT |

Other hosts contacted before content drawn in this run: 2 requests to `blob:`/`data:` addresses.

**insite-event-match**: the median in-site run on broadband (run 1, content drawn at 65 ms; predicate held at 52 ms). Requests to the site and the data address that started before the predicate held; times in ms from the click (`/event/2026casnv#qual-matches → click /match/2026casnv_qm1`).

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/favicon.ico` |  | 0.5 | 14.7 | 22 | 101 | 102 |  | other | network, HIT |

Other hosts contacted before content drawn in this run: none.

**insite-match-event-back**: the median in-site run on broadband (run 1, content drawn at 145 ms; predicate held at 100 ms). Requests to the site and the data address that started before the predicate held; times in ms from the click (`match page → history.back() to /event/2026casnv#qual-matches`).

| # | request | data level | wire KiB | decoded KiB | start ms | first byte ms | end ms | inflate + parse ms | waited for (inferred) | cache, cf-cache-status |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `site:/favicon.ico` |  | 0.5 | 14.7 | 13 | 79 | 79 |  | other | network, HIT |
| 2 | `site:/chunks/647.a62299f89582572f.js` |  | – | 0.0 | 92 | – | – |  | script 2026casnv#qual-matches | network |
| 3 | `site:/chunks/268.6b873ef896d5b37e.js` |  | – | 0.0 | 97 | – | – |  | script 2026casnv#qual-matches | network |

Other hosts contacted before content drawn in this run: none.

<!-- /gen:chains -->

## 5. How much is network, how much is script and rendering

The time at which the last data file read before content drawn arrived, against content
drawn. The difference is main-thread work that came after all the data was in the
browser: inflating, parsing, storing in IndexedDB, React rendering, style, layout and
paint. With JavaScript's work removed, content could be drawn at about the "data
arrived" moment, so the gap is an upper bound on what script and rendering add after the
network is done. (Script that runs before the data requests start is in the phases of
section 3, "evaluate and hydrate".)

<!-- gen:network_vs_script -->

| scenario | load mode | network profile | runs | last data file arrived (median ms) | content drawn (median ms) | content drawn minus data arrived (median ms) | data files read before content drawn (median count) |
|---|---|---|---|---|---|---|---|
| home | cold | direct | 9 | 599 | 640 | 35 | 3 |
| home | cold | broadband | 9 | 675 | 708 | 22 | 4 |
| home | cold | phone | 7 | 1140 | 1196 | 82 | 3 |
| home | repeat | direct | 9 | 194 | 206 | 24 | 2 |
| home | repeat | broadband | 9 | 193 | 227 | 36 | 2 |
| home | repeat | phone | 7 | 440 | 548 | 86 | 2 |
| home | repeat-expired | direct | 9 | 185 | 202 | 19 | 2 |
| home | repeat-expired | broadband | 9 | 164 | 236 | 71 | 5 |
| home | repeat-expired | phone | 7 | 408 | 590 | 82 | 2 |
| teams-2027 | cold | direct | 9 | 769 | 840 | 70 | 4 |
| teams-2027 | cold | broadband | 9 | 963 | 1022 | 80 | 4 |
| teams-2027 | cold | phone | 7 | 1778 | 2121 | 282 | 4 |
| teams-2027 | repeat | direct | 9 | – | 200 | – | 0 |
| teams-2027 | repeat | broadband | 9 | – | 265 | – | 0 |
| teams-2027 | repeat | phone | 7 | – | 907 | – | 0 |
| teams-2027 | repeat-expired | direct | 9 | 199 | 248 | 58 | 4 |
| teams-2027 | repeat-expired | broadband | 9 | 268 | 320 | 58 | 4 |
| teams-2027 | repeat-expired | phone | 7 | 510 | 814 | 303 | 4 |
| teams-2026 | cold | direct | 9 | 826 | 1264 | 451 | 5 |
| teams-2026 | cold | broadband | 9 | 989 | 1570 | 503 | 5 |
| teams-2026 | cold | phone | 7 | 2385 | 4507 | 2127 | 5 |
| teams-2026 | repeat | direct | 9 | 178 | 535 | 362 | 1 |
| teams-2026 | repeat | broadband | 9 | 180 | 570 | 402 | 1 |
| teams-2026 | repeat | phone | 7 | 525 | 2059 | 1553 | 1 |
| teams-2026 | repeat-expired | direct | 9 | 173 | 550 | 377 | 5 |
| teams-2026 | repeat-expired | broadband | 9 | 183 | 626 | 430 | 5 |
| teams-2026 | repeat-expired | phone | 7 | 513 | 2186 | 1668 | 5 |
| team-254 | cold | direct | 9 | 1137 | 1160 | 23 | 9 |
| team-254 | cold | broadband | 9 | 1344 | 1366 | 19 | 9 |
| team-254 | cold | phone | 7 | 2753 | 2813 | 65 | 9 |
| team-254 | repeat | direct | 9 | – | 179 | – | 0 |
| team-254 | repeat | broadband | 9 | – | 217 | – | 0 |
| team-254 | repeat | phone | 7 | – | 511 | – | 0 |
| team-254 | repeat-expired | direct | 9 | 252 | 271 | 13 | 9 |
| team-254 | repeat-expired | broadband | 9 | 296 | 318 | 11 | 9 |
| team-254 | repeat-expired | phone | 7 | 748 | 785 | 38 | 9 |
| team-6238 | cold | direct | 9 | 1164 | 1185 | 20 | 9 |
| team-6238 | cold | broadband | 9 | 1360 | 1389 | 24 | 9 |
| team-6238 | cold | phone | 7 | 2848 | 2942 | 88 | 9 |
| team-6238 | repeat | direct | 9 | – | 178 | – | 0 |
| team-6238 | repeat | broadband | 9 | – | 186 | – | 0 |
| team-6238 | repeat | phone | 7 | – | 588 | – | 0 |
| team-6238 | repeat-expired | direct | 9 | 259 | 267 | 8 | 9 |
| team-6238 | repeat-expired | broadband | 9 | 285 | 292 | 9 | 9 |
| team-6238 | repeat-expired | phone | 7 | 783 | 823 | 32 | 9 |
| team-10500 | cold | direct | 9 | 1146 | 1163 | 17 | 8 |
| team-10500 | cold | broadband | 9 | 1152 | 1174 | 19 | 8 |
| team-10500 | cold | phone | 7 | 2763 | 2835 | 67 | 8 |
| team-10500 | repeat | direct | 9 | – | 158 | – | 0 |
| team-10500 | repeat | broadband | 9 | – | 199 | – | 0 |
| team-10500 | repeat | phone | 7 | – | 532 | – | 0 |
| team-10500 | repeat-expired | direct | 9 | 260 | 267 | 7 | 8 |
| team-10500 | repeat-expired | broadband | 9 | 275 | 282 | 7 | 8 |
| team-10500 | repeat-expired | phone | 7 | 820 | 855 | 35 | 8 |
| team-254-2024 | cold | direct | 9 | 998 | 1046 | 64 | 6 |
| team-254-2024 | cold | broadband | 9 | 913 | 981 | 73 | 6 |
| team-254-2024 | cold | phone | 7 | 2000 | 2268 | 269 | 6 |
| team-254-2024 | repeat | direct | 9 | 181 | 247 | 37 | 1 |
| team-254-2024 | repeat | broadband | 9 | 210 | 256 | 42 | 1 |
| team-254-2024 | repeat | phone | 7 | 533 | 699 | 157 | 1 |
| team-254-2024 | repeat-expired | direct | 9 | 207 | 242 | 35 | 6 |
| team-254-2024 | repeat-expired | broadband | 9 | 201 | 236 | 38 | 6 |
| team-254-2024 | repeat-expired | phone | 7 | 542 | 703 | 178 | 6 |
| event-2026casnf | cold | direct | 9 | 818 | 955 | 152 | 4 |
| event-2026casnf | cold | broadband | 9 | 862 | 1072 | 177 | 4 |
| event-2026casnf | cold | phone | 7 | 1939 | 2689 | 750 | 4 |
| event-2026casnf | repeat | direct | 9 | 207 | 315 | 113 | 1 |
| event-2026casnf | repeat | broadband | 9 | 167 | 275 | 109 | 1 |
| event-2026casnf | repeat | phone | 7 | 528 | 1060 | 503 | 1 |
| event-2026casnf | repeat-expired | direct | 9 | 182 | 305 | 123 | 4 |
| event-2026casnf | repeat-expired | broadband | 9 | 196 | 325 | 121 | 4 |
| event-2026casnf | repeat-expired | phone | 7 | 468 | 1068 | 573 | 4 |
| event-2026new | cold | direct | 9 | 856 | 1088 | 205 | 4 |
| event-2026new | cold | broadband | 9 | 986 | 1215 | 241 | 4 |
| event-2026new | cold | phone | 7 | 1959 | 2871 | 963 | 4 |
| event-2026new | repeat | direct | 9 | 214 | 353 | 133 | 1 |
| event-2026new | repeat | broadband | 9 | 185 | 324 | 138 | 1 |
| event-2026new | repeat | phone | 7 | 523 | 1158 | 631 | 1 |
| event-2026new | repeat-expired | direct | 9 | 184 | 351 | 180 | 4 |
| event-2026new | repeat-expired | broadband | 9 | 176 | 341 | 166 | 4 |
| event-2026new | repeat-expired | phone | 7 | 562 | 1329 | 737 | 4 |
| event-2024casj | cold | direct | 9 | 881 | 1079 | 188 | 4 |
| event-2024casj | cold | broadband | 9 | 958 | 1124 | 184 | 4 |
| event-2024casj | cold | phone | 7 | 1901 | 2673 | 787 | 4 |
| event-2024casj | repeat | direct | 9 | 188 | 293 | 110 | 1 |
| event-2024casj | repeat | broadband | 9 | 199 | 316 | 109 | 1 |
| event-2024casj | repeat | phone | 7 | 512 | 1106 | 584 | 1 |
| event-2024casj | repeat-expired | direct | 9 | 223 | 363 | 137 | 4 |
| event-2024casj | repeat-expired | broadband | 9 | 227 | 366 | 145 | 4 |
| event-2024casj | repeat-expired | phone | 7 | 475 | 1146 | 661 | 4 |
| event-2026cc | cold | direct | 9 | 834 | 1007 | 173 | 4 |
| event-2026cc | cold | broadband | 9 | 845 | 1006 | 166 | 4 |
| event-2026cc | cold | phone | 7 | 1882 | 2580 | 708 | 4 |
| event-2026cc | repeat | direct | 9 | 216 | 320 | 104 | 1 |
| event-2026cc | repeat | broadband | 9 | 174 | 305 | 108 | 1 |
| event-2026cc | repeat | phone | 7 | 529 | 1009 | 475 | 1 |
| event-2026cc | repeat-expired | direct | 9 | 193 | 331 | 126 | 4 |
| event-2026cc | repeat-expired | broadband | 9 | 157 | 282 | 125 | 4 |
| event-2026cc | repeat-expired | phone | 7 | 469 | 1045 | 557 | 4 |
| match-2026casnf_qm1 | cold | direct | 9 | 735 | 769 | 45 | 4 |
| match-2026casnf_qm1 | cold | broadband | 9 | 832 | 879 | 41 | 4 |
| match-2026casnf_qm1 | cold | phone | 7 | 1697 | 2012 | 315 | 4 |
| match-2026casnf_qm1 | repeat | direct | 9 | 161 | 180 | 19 | 1 |
| match-2026casnf_qm1 | repeat | broadband | 9 | 173 | 189 | 20 | 1 |
| match-2026casnf_qm1 | repeat | phone | 7 | 500 | 645 | 121 | 1 |
| match-2026casnf_qm1 | repeat-expired | direct | 9 | 181 | 220 | 39 | 4 |
| match-2026casnf_qm1 | repeat-expired | broadband | 9 | 152 | 197 | 43 | 4 |
| match-2026casnf_qm1 | repeat-expired | phone | 7 | 465 | 632 | 167 | 4 |
| match-2026casnf_sf1m1 | cold | direct | 9 | 761 | 834 | 44 | 4 |
| match-2026casnf_sf1m1 | cold | broadband | 9 | 856 | 899 | 42 | 4 |
| match-2026casnf_sf1m1 | cold | phone | 7 | 1697 | 1985 | 331 | 4 |
| match-2026casnf_sf1m1 | repeat | direct | 9 | 188 | 207 | 24 | 1 |
| match-2026casnf_sf1m1 | repeat | broadband | 9 | 208 | 228 | 24 | 1 |
| match-2026casnf_sf1m1 | repeat | phone | 7 | 477 | 610 | 134 | 1 |
| match-2026casnf_sf1m1 | repeat-expired | direct | 9 | 159 | 200 | 38 | 4 |
| match-2026casnf_sf1m1 | repeat-expired | broadband | 9 | 182 | 221 | 41 | 4 |
| match-2026casnf_sf1m1 | repeat-expired | phone | 7 | 443 | 622 | 160 | 4 |
| match-2024casj_qm1 | cold | direct | 9 | 779 | 817 | 43 | 4 |
| match-2024casj_qm1 | cold | broadband | 9 | 839 | 888 | 46 | 4 |
| match-2024casj_qm1 | cold | phone | 7 | 1651 | 2004 | 300 | 4 |
| match-2024casj_qm1 | repeat | direct | 9 | 167 | 192 | 25 | 1 |
| match-2024casj_qm1 | repeat | broadband | 9 | 176 | 195 | 20 | 1 |
| match-2024casj_qm1 | repeat | phone | 7 | 467 | 577 | 111 | 1 |
| match-2024casj_qm1 | repeat-expired | direct | 9 | 179 | 230 | 50 | 4 |
| match-2024casj_qm1 | repeat-expired | broadband | 9 | 165 | 206 | 40 | 4 |
| match-2024casj_qm1 | repeat-expired | phone | 7 | 448 | 636 | 188 | 4 |

<!-- /gen:network_vs_script -->

Main-thread time by kind of work between navigation start and content drawn, from
Chromium traces (separate runs with tracing on, which slows the page a little). Self time
of each trace event; "other" is task overhead not attributed to a kind.

<!-- gen:trace -->

| scenario | load mode | network profile | runs | navigation to content drawn | main thread busy | script | compile | garbage collection | style and layout | paint | HTML parse | other | main thread idle |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| home | cold | direct | 3 | 835 | 233 | 153 | 1 | 4 | 17 | 6 | 2 | 47 | 573 |
| home | repeat | direct | 3 | 241 | 135 | 59 | 15 | 12 | 6 | 3 | 2 | 34 | 95 |
| home | cold | phone | 3 | 2419 | 1645 | 1013 | 5 | 11 | 142 | 72 | 16 | 383 | 539 |
| home | repeat | phone | 3 | 872 | 712 | 298 | 71 | 17 | 102 | 24 | 20 | 187 | 157 |
| teams-2027 | cold | direct | 3 | 918 | 289 | 197 | 0 | 7 | 27 | 5 | 3 | 49 | 629 |
| teams-2027 | repeat | direct | 3 | 255 | 171 | 103 | 20 | 0 | 14 | 3 | 2 | 24 | 72 |
| teams-2027 | cold | phone | 3 | 2523 | 1520 | 1067 | 3 | 22 | 166 | 41 | 15 | 205 | 1002 |
| teams-2027 | repeat | phone | 3 | 1632 | 1477 | 915 | 100 | 86 | 120 | 40 | 11 | 376 | 155 |
| teams-2026 | cold | direct | 3 | 1754 | 891 | 684 | 1 | 79 | 49 | 10 | 3 | 66 | 863 |
| teams-2026 | repeat | direct | 3 | 814 | 765 | 541 | 26 | 105 | 83 | 5 | 6 | 37 | 168 |
| teams-2026 | cold | phone | 3 | 6371 | 4882 | 4042 | 3 | 201 | 314 | 55 | 14 | 274 | 1452 |
| teams-2026 | repeat | phone | 3 | 2878 | 2716 | 1926 | 197 | 135 | 193 | 23 | 16 | 237 | 162 |
| team-254 | cold | direct | 3 | 2059 | 909 | 668 | 1 | 16 | 39 | 9 | 3 | 173 | 1150 |
| team-254 | repeat | direct | 3 | 253 | 135 | 70 | 18 | 14 | 4 | 2 | 5 | 25 | 149 |
| team-254 | cold | phone | 3 | 3436 | 1723 | 1142 | 5 | 23 | 225 | 32 | 10 | 290 | 1636 |
| team-254 | repeat | phone | 3 | 670 | 525 | 290 | 64 | 20 | 24 | 18 | 10 | 120 | 145 |
| team-6238 | cold | direct | 3 | 1441 | 400 | 279 | 1 | 6 | 21 | 5 | 9 | 80 | 879 |
| team-6238 | repeat | direct | 3 | 324 | 197 | 107 | 31 | 9 | 5 | 3 | 7 | 33 | 127 |
| team-6238 | cold | phone | 3 | 2955 | 1258 | 889 | 4 | 18 | 81 | 27 | 14 | 269 | 1687 |
| team-6238 | repeat | phone | 3 | 726 | 581 | 255 | 117 | 19 | 25 | 17 | 12 | 153 | 153 |
| team-10500 | cold | direct | 3 | 1996 | 358 | 251 | 1 | 8 | 25 | 7 | 4 | 81 | 1078 |
| team-10500 | repeat | direct | 3 | 280 | 190 | 97 | 26 | 12 | 4 | 2 | 7 | 40 | 90 |
| team-10500 | cold | phone | 3 | 2896 | 1221 | 868 | 3 | 16 | 82 | 23 | 16 | 218 | 1675 |
| team-10500 | repeat | phone | 3 | 653 | 494 | 261 | 66 | 17 | 21 | 13 | 11 | 108 | 154 |
| team-254-2024 | cold | direct | 3 | 1331 | 443 | 262 | 1 | 11 | 52 | 15 | 3 | 84 | 816 |
| team-254-2024 | repeat | direct | 3 | 301 | 193 | 86 | 21 | 18 | 14 | 8 | 3 | 44 | 107 |
| team-254-2024 | cold | phone | 3 | 2475 | 1192 | 725 | 3 | 16 | 211 | 53 | 11 | 199 | 1283 |
| team-254-2024 | repeat | phone | 3 | 891 | 741 | 339 | 106 | 38 | 73 | 42 | 10 | 150 | 151 |
| event-2026casnf | cold | direct | 3 | 1270 | 520 | 391 | 1 | 14 | 34 | 7 | 3 | 69 | 738 |
| event-2026casnf | repeat | direct | 3 | 407 | 270 | 183 | 22 | 14 | 16 | 3 | 3 | 30 | 80 |
| event-2026casnf | cold | phone | 3 | 3365 | 2613 | 1841 | 3 | 45 | 235 | 41 | 10 | 328 | 864 |
| event-2026casnf | repeat | phone | 3 | 1430 | 1279 | 892 | 102 | 29 | 112 | 18 | 10 | 122 | 149 |
| event-2026new | cold | direct | 3 | 1305 | 450 | 340 | 0 | 26 | 32 | 5 | 3 | 49 | 698 |
| event-2026new | repeat | direct | 3 | 484 | 404 | 259 | 41 | 27 | 23 | 4 | 3 | 46 | 85 |
| event-2026new | cold | phone | 3 | 3251 | 2127 | 1655 | 3 | 42 | 170 | 39 | 12 | 218 | 1124 |
| event-2026new | repeat | phone | 3 | 1547 | 1394 | 969 | 98 | 30 | 135 | 26 | 9 | 133 | 180 |
| event-2024casj | cold | direct | 3 | 1217 | 409 | 295 | 1 | 11 | 37 | 5 | 3 | 53 | 825 |
| event-2024casj | repeat | direct | 3 | 394 | 289 | 203 | 27 | 11 | 14 | 3 | 3 | 27 | 105 |
| event-2024casj | cold | phone | 3 | 5206 | 4362 | 3316 | 5 | 56 | 298 | 58 | 24 | 599 | 845 |
| event-2024casj | repeat | phone | 3 | 2059 | 1896 | 1319 | 146 | 40 | 206 | 25 | 11 | 150 | 163 |
| event-2026cc | cold | direct | 3 | 1201 | 411 | 304 | 1 | 13 | 34 | 5 | 5 | 49 | 753 |
| event-2026cc | repeat | direct | 3 | 444 | 318 | 222 | 31 | 7 | 18 | 4 | 3 | 33 | 132 |
| event-2026cc | cold | phone | 3 | 3150 | 2090 | 1669 | 5 | 50 | 158 | 30 | 9 | 186 | 1044 |
| event-2026cc | repeat | phone | 3 | 2350 | 2113 | 1378 | 222 | 35 | 178 | 34 | 37 | 222 | 164 |
| match-2026casnf_qm1 | cold | direct | 3 | 972 | 294 | 194 | 1 | 6 | 27 | 5 | 3 | 58 | 670 |
| match-2026casnf_qm1 | repeat | direct | 3 | 259 | 168 | 97 | 22 | 4 | 6 | 3 | 2 | 34 | 91 |
| match-2026casnf_qm1 | cold | phone | 3 | 2328 | 1331 | 872 | 3 | 13 | 136 | 28 | 11 | 282 | 946 |
| match-2026casnf_qm1 | repeat | phone | 3 | 1187 | 1023 | 497 | 136 | 35 | 76 | 21 | 28 | 230 | 164 |
| match-2026casnf_sf1m1 | cold | direct | 3 | 938 | 289 | 190 | 1 | 7 | 30 | 7 | 5 | 57 | 609 |
| match-2026casnf_sf1m1 | repeat | direct | 3 | 244 | 171 | 92 | 20 | 6 | 9 | 4 | 5 | 34 | 83 |
| match-2026casnf_sf1m1 | cold | phone | 3 | 2364 | 1473 | 1056 | 4 | 33 | 95 | 25 | 9 | 252 | 891 |
| match-2026casnf_sf1m1 | repeat | phone | 3 | 1851 | 1690 | 903 | 177 | 42 | 115 | 55 | 23 | 376 | 161 |
| match-2024casj_qm1 | cold | direct | 3 | 769 | 258 | 175 | 1 | 4 | 22 | 5 | 2 | 51 | 503 |
| match-2024casj_qm1 | repeat | direct | 3 | 277 | 212 | 122 | 25 | 9 | 10 | 5 | 3 | 35 | 90 |
| match-2024casj_qm1 | cold | phone | 3 | 2308 | 1238 | 827 | 3 | 18 | 149 | 39 | 6 | 197 | 1047 |
| match-2024casj_qm1 | repeat | phone | 3 | 1875 | 1741 | 812 | 256 | 59 | 88 | 55 | 21 | 320 | 140 |

<!-- /gen:trace -->

## 6. Long tasks before content drawn

From the Long Tasks API (tasks of 50 ms or more on the main thread), cold runs.

<!-- gen:longtasks -->

| scenario | network profile | runs | long tasks before content drawn (median count) | their total (median ms) | longest (median ms) | longest (max ms) |
|---|---|---|---|---|---|---|
| home | direct | 9 | 0.0 | 0 | 0 | 0 |
| home | broadband | 9 | 0.0 | 0 | 0 | 0 |
| home | phone | 7 | 1.0 | 52 | 52 | 114 |
| teams-2027 | direct | 9 | 1.0 | 50 | 50 | 100 |
| teams-2027 | broadband | 9 | 1.0 | 54 | 54 | 68 |
| teams-2027 | phone | 7 | 4.0 | 434 | 217 | 259 |
| teams-2026 | direct | 9 | 1.0 | 295 | 286 | 327 |
| teams-2026 | broadband | 9 | 1.0 | 342 | 328 | 456 |
| teams-2026 | phone | 7 | 5.0 | 1824 | 1343 | 1858 |
| team-254 | direct | 9 | 0.0 | 0 | 0 | 0 |
| team-254 | broadband | 9 | 0.0 | 0 | 0 | 120 |
| team-254 | phone | 7 | 3.0 | 275 | 112 | 130 |
| team-6238 | direct | 9 | 0.0 | 0 | 0 | 0 |
| team-6238 | broadband | 9 | 0.0 | 0 | 0 | 63 |
| team-6238 | phone | 7 | 4.0 | 314 | 112 | 150 |
| team-10500 | direct | 9 | 0.0 | 0 | 0 | 70 |
| team-10500 | broadband | 9 | 0.0 | 0 | 0 | 59 |
| team-10500 | phone | 7 | 3.0 | 281 | 120 | 135 |
| team-254-2024 | direct | 9 | 0.0 | 0 | 0 | 0 |
| team-254-2024 | broadband | 9 | 0.0 | 0 | 0 | 0 |
| team-254-2024 | phone | 7 | 3.0 | 256 | 106 | 126 |
| event-2026casnf | direct | 9 | 1.0 | 105 | 105 | 126 |
| event-2026casnf | broadband | 9 | 1.0 | 119 | 119 | 138 |
| event-2026casnf | phone | 7 | 4.0 | 723 | 476 | 554 |
| event-2026new | direct | 9 | 1.0 | 139 | 139 | 172 |
| event-2026new | broadband | 9 | 1.0 | 161 | 161 | 211 |
| event-2026new | phone | 7 | 4.0 | 864 | 643 | 761 |
| event-2024casj | direct | 9 | 1.0 | 119 | 119 | 182 |
| event-2024casj | broadband | 9 | 1.0 | 117 | 117 | 174 |
| event-2024casj | phone | 7 | 4.0 | 774 | 515 | 2103 |
| event-2026cc | direct | 9 | 1.0 | 123 | 123 | 228 |
| event-2026cc | broadband | 9 | 1.0 | 118 | 118 | 170 |
| event-2026cc | phone | 7 | 4.0 | 688 | 474 | 580 |
| match-2026casnf_qm1 | direct | 9 | 0.0 | 0 | 0 | 0 |
| match-2026casnf_qm1 | broadband | 9 | 0.0 | 0 | 0 | 0 |
| match-2026casnf_qm1 | phone | 7 | 2.0 | 152 | 95 | 113 |
| match-2026casnf_sf1m1 | direct | 9 | 0.0 | 0 | 0 | 0 |
| match-2026casnf_sf1m1 | broadband | 9 | 0.0 | 0 | 0 | 0 |
| match-2026casnf_sf1m1 | phone | 7 | 3.0 | 195 | 94 | 129 |
| match-2024casj_qm1 | direct | 9 | 0.0 | 0 | 0 | 0 |
| match-2024casj_qm1 | broadband | 9 | 0.0 | 0 | 0 | 0 |
| match-2024casj_qm1 | phone | 7 | 2.0 | 183 | 101 | 111 |

Scripts named by the Long Animation Frames API in frames over 50 ms before content drawn, summed over all cold runs of the focus scenarios (attribution is to the script file that the frame's work entered through):

| network profile | script | entry kind | total ms over all runs |
|---|---|---|---|
| phone | `framework-467b11a89995b152.js` | event-listener | 33916 |
| phone | `js?id=G-JD14NTTG5M` | classic-script | 9393 |
| broadband | `framework-467b11a89995b152.js` | event-listener | 8717 |
| direct | `framework-467b11a89995b152.js` | event-listener | 7805 |
| phone | `js?id=G-JD14NTTG5M` | user-callback | 5906 |
| phone | `(inline or unknown)` | resolve-promise | 3868 |
| phone | `%5Bevent_id%5D-8e655abf07813ff9.js` | classic-script | 2202 |
| phone | `_app-4bc5c0b9abb0bcb8.js` | classic-script | 1118 |
| phone | `teams-4e3bbb9e39185a66.js` | classic-script | 1070 |
| phone | `%5Bteam%5D-0d21df4170824819.js` | classic-script | 1019 |
| broadband | `(inline or unknown)` | resolve-promise | 519 |
| phone | `%5Byear%5D-9aea23529e9e7a70.js` | classic-script | 328 |
| phone | `vce701823e78c4301a35b7e07294d87301792088814092` | module-script | 305 |
| direct | `(inline or unknown)` | resolve-promise | 248 |
| phone | `%5Bmatch_id%5D-76590446c367c9be.js` | classic-script | 246 |

<!-- /gen:longtasks -->

## 7. Inflate and parse of the `*.bin` files

Load mode cold. The `*.bin` files are zlib-compressed JSON stored without
`Content-Encoding`, so the page inflates them with pako and then calls `JSON.parse`.
Inflate time is approximate (see section 4); parse time is exact.

<!-- gen:bins -->

| file | network profile | reads | inflated size KiB | inflate median ms | inflate p90 ms | JSON.parse median ms | JSON.parse p90 ms |
|---|---|---|---|---|---|---|---|
| `/v2/team_years/2026.{hash}.bin` | direct | 9 | 622.6 | 25.7 | 41.1 | 10.1 | 14.1 |
| `/v2/team_years/2026.{hash}.bin` | phone | 7 | 622.6 | 88.1 | 113.2 | 42.9 | 67.9 |
| `/icons/2026/9000.bin` | direct | 41 | 460.1 | 6.4 | 7.5 | 0.2 | 0.6 |
| `/icons/2026/10000.bin` | direct | 32 | 459.9 | 6.3 | 9.1 | 0.1 | 1.5 |
| `/icons/2026/0.bin` | direct | 50 | 403.7 | 5.7 | 7.5 | 0.1 | 0.4 |
| `/icons/2026/0.bin` | phone | 4 | 403.7 | 22.8 | 23.3 | 0.6 | 0.7 |
| `/icons/2026/5000.bin` | direct | 41 | 402.7 | 5.7 | 7.6 | 0.1 | 1.0 |
| `/icons/2026/5000.bin` | phone | 3 | 402.7 | 23.4 | 24.3 | 0.4 | 0.5 |
| `/v2/team_years/2027.{hash}.bin` | direct | 41 | 397.9 | 24.6 | 37.4 | 9.9 | 13.4 |
| `/v2/team_years/2027.{hash}.bin` | phone | 28 | 397.9 | 68.4 | 91.3 | 36.4 | 43.2 |
| `/icons/2026/4000.bin` | direct | 50 | 396.2 | 5.7 | 8.7 | 0.1 | 1.0 |
| `/icons/2026/4000.bin` | phone | 8 | 396.2 | 23.3 | 28.0 | 1.4 | 3.1 |
| `/icons/2027/10000.bin` | direct | 9 | 393.2 | 5.4 | 8.1 | 0.2 | 0.5 |
| `/icons/2027/10000.bin` | phone | 7 | 393.2 | 23.4 | 26.3 | 1.0 | 2.3 |
| `/icons/2027/0.bin` | direct | 27 | 381.0 | 5.8 | 9.9 | 0.2 | 0.7 |
| `/icons/2027/0.bin` | phone | 15 | 381.0 | 21.9 | 24.9 | 1.3 | 3.5 |
| `/icons/2026/2000.bin` | direct | 41 | 380.4 | 5.5 | 6.9 | 0.1 | 0.3 |
| `/icons/2026/2000.bin` | phone | 11 | 380.4 | 23.5 | 30.4 | 1.0 | 3.5 |
| `/icons/2026/8000.bin` | direct | 41 | 377.6 | 5.2 | 6.1 | 0.2 | 0.6 |
| `/icons/2026/8000.bin` | phone | 4 | 377.6 | 21.9 | 29.9 | 0.3 | 3.5 |
| `/icons/2027/4000.bin` | direct | 18 | 375.7 | 5.3 | 11.6 | 0.3 | 0.4 |
| `/icons/2027/4000.bin` | phone | 9 | 375.7 | 23.9 | 32.2 | 1.0 | 1.7 |
| `/icons/2026/3000.bin` | direct | 41 | 375.3 | 5.1 | 6.5 | 0.1 | 0.3 |
| `/icons/2026/3000.bin` | phone | 4 | 375.3 | 21.8 | 22.8 | 0.6 | 3.1 |
| `/icons/2026/6000.bin` | direct | 41 | 367.8 | 5.2 | 6.3 | 0.2 | 1.2 |
| `/icons/2026/6000.bin` | phone | 10 | 367.8 | 21.6 | 25.6 | 1.1 | 1.7 |
| `/icons/2027/2000.bin` | direct | 18 | 363.6 | 5.5 | 11.5 | 0.2 | 2.4 |
| `/icons/2027/2000.bin` | phone | 10 | 363.6 | 21.0 | 23.2 | 1.1 | 1.9 |
| `/icons/2024/9000.bin` | direct | 9 | 343.2 | 4.7 | 7.1 | 0.2 | 0.4 |
| `/icons/2024/9000.bin` | phone | 7 | 343.2 | 20.5 | 28.3 | 0.9 | 3.5 |
| `/icons/2024/0.bin` | direct | 18 | 340.0 | 5.6 | 8.5 | 0.1 | 0.4 |
| `/icons/2024/0.bin` | phone | 14 | 340.0 | 19.5 | 22.4 | 0.9 | 2.3 |
| `/icons/2027/6000.bin` | direct | 9 | 339.8 | 6.0 | 9.1 | 0.2 | 0.8 |
| `/icons/2027/6000.bin` | phone | 7 | 339.8 | 19.5 | 43.4 | 0.8 | 3.1 |
| `/icons/2024/5000.bin` | direct | 9 | 329.1 | 4.7 | 5.6 | 0.2 | 0.3 |
| `/icons/2024/5000.bin` | phone | 7 | 329.1 | 19.6 | 21.9 | 1.0 | 1.6 |
| `/icons/2024/4000.bin` | direct | 9 | 322.9 | 4.7 | 7.1 | 0.2 | 0.4 |
| `/icons/2024/4000.bin` | phone | 7 | 322.9 | 18.1 | 22.1 | 0.8 | 11.5 |
| `/icons/2024/2000.bin` | direct | 9 | 322.1 | 4.6 | 6.8 | 0.2 | 0.7 |
| `/icons/2024/2000.bin` | phone | 7 | 322.1 | 18.4 | 19.8 | 0.9 | 2.0 |
| `/icons/2026/1000.bin` | direct | 50 | 320.8 | 4.8 | 5.7 | 0.1 | 0.4 |
| `/icons/2026/1000.bin` | phone | 28 | 320.8 | 19.3 | 25.1 | 0.8 | 1.2 |
| `/icons/2024/3000.bin` | direct | 9 | 313.1 | 4.3 | 4.9 | 0.1 | 0.2 |
| `/icons/2024/3000.bin` | phone | 7 | 313.1 | 19.4 | 32.4 | 1.7 | 3.2 |
| `/icons/2027/1000.bin` | direct | 18 | 307.5 | 4.4 | 5.9 | 0.1 | 0.7 |
| `/icons/2027/1000.bin` | phone | 14 | 307.5 | 19.4 | 24.7 | 1.1 | 2.1 |
| `/icons/2024/6000.bin` | direct | 9 | 291.0 | 4.0 | 4.9 | 0.1 | 0.4 |
| `/icons/2024/6000.bin` | phone | 7 | 291.0 | 18.4 | 24.1 | 1.3 | 13.3 |
| `/icons/2024/8000.bin` | direct | 9 | 290.1 | 4.0 | 4.3 | 0.2 | 1.3 |
| `/icons/2024/8000.bin` | phone | 7 | 290.1 | 18.5 | 23.3 | 0.7 | 1.7 |
| `/icons/2026/7000.bin` | direct | 41 | 289.0 | 4.0 | 6.1 | 0.1 | 0.4 |
| `/icons/2026/7000.bin` | phone | 27 | 289.0 | 19.1 | 24.6 | 1.0 | 1.6 |
| `/icons/2024/7000.bin` | direct | 9 | 265.5 | 3.7 | 4.4 | 0.2 | 0.2 |
| `/icons/2024/7000.bin` | phone | 7 | 265.5 | 15.5 | 16.8 | 1.2 | 2.5 |
| `/icons/2027/7000.bin` | direct | 18 | 263.8 | 3.8 | 6.6 | 0.1 | 0.5 |
| `/icons/2027/7000.bin` | phone | 14 | 263.8 | 16.9 | 20.4 | 0.6 | 1.5 |
| `/icons/2024/1000.bin` | direct | 9 | 255.1 | 3.7 | 4.4 | 0.1 | 0.2 |
| `/icons/2024/1000.bin` | phone | 7 | 255.1 | 19.9 | 23.3 | 0.6 | 2.3 |
| `/v2/event/2026new.{hash}.bin` | direct | 9 | 196.3 | 9.5 | 21.0 | 3.0 | 5.2 |
| `/v2/event/2026new.{hash}.bin` | phone | 7 | 196.3 | 26.1 | 29.6 | 12.1 | 16.3 |
| `/v2/event/2026cc.{hash}.bin` | direct | 9 | 111.0 | 5.0 | 20.9 | 2.0 | 2.9 |
| `/v2/event/2026cc.{hash}.bin` | phone | 7 | 111.0 | 16.1 | 19.7 | 6.3 | 8.1 |
| `/hist/2/event/2024casj.bin` | direct | 18 | 106.6 | 6.3 | 10.4 | 2.0 | 3.3 |
| `/hist/2/event/2024casj.bin` | phone | 14 | 106.6 | 17.3 | 25.8 | 7.0 | 9.1 |
| `/v2/event/2026casnf.{hash}.bin` | direct | 32 | 103.6 | 5.1 | 8.2 | 2.0 | 2.9 |
| `/v2/event/2026casnf.{hash}.bin` | phone | 21 | 103.6 | 17.6 | 22.2 | 7.9 | 9.8 |
| `/v2/teams/all.{hash}.bin` | direct | 180 | 92.9 | 5.7 | 10.6 | 0.8 | 1.6 |
| `/v2/teams/all.{hash}.bin` | phone | 98 | 92.9 | 15.6 | 23.2 | 3.1 | 4.2 |
| `/hist/2/team/254/2024.bin` | direct | 9 | 45.2 | 2.7 | 5.9 | 0.9 | 2.1 |
| `/hist/2/team/254/2024.bin` | phone | 7 | 45.2 | 8.0 | 11.3 | 4.2 | 5.4 |
| `/v2/events/all.{hash}.bin` | direct | 180 | 21.9 | 1.8 | 3.3 | 0.3 | 0.7 |
| `/v2/events/all.{hash}.bin` | phone | 98 | 21.9 | 7.1 | 11.2 | 1.9 | 3.3 |
| `/v2/team_to_events.{hash}.bin` | direct | 27 | 19.2 | 0.9 | 1.9 | 0.7 | 1.6 |
| `/v2/team_to_events.{hash}.bin` | phone | 21 | 19.2 | 2.8 | 3.3 | 2.2 | 3.5 |
| `/v2/manifest/teams/10000.{hash}.bin` | direct | 14 | 18.8 | 0.5 | 1.1 | 0.7 | 1.4 |
| `/v2/manifest/teams/10000.{hash}.bin` | phone | 7 | 18.8 | 2.4 | 2.9 | 1.9 | 3.5 |
| `/v2/events/2027.{hash}.bin` | direct | 5 | 12.9 | 2.2 | 3.9 | 0.6 | 0.9 |
| `/v2/team_years/2027.limit=100.metric=epa.{hash}.bin` | direct | 18 | 10.6 | 0.8 | 2.4 | 0.3 | 0.8 |
| `/v2/team_years/2027.limit=100.metric=epa.{hash}.bin` | phone | 14 | 10.6 | 3.9 | 5.9 | 1.2 | 1.7 |
| `/v2/manifest/teams/0.{hash}.bin` | direct | 18 | 9.7 | 0.3 | 0.5 | 0.2 | 0.3 |
| `/v2/manifest/teams/0.{hash}.bin` | phone | 14 | 9.7 | 1.2 | 2.5 | 0.9 | 2.3 |
| `/v2/manifest/teams/6000.{hash}.bin` | direct | 9 | 9.3 | 0.3 | 0.6 | 0.2 | 0.9 |
| `/v2/manifest/teams/6000.{hash}.bin` | phone | 7 | 9.3 | 1.4 | 2.2 | 0.6 | 1.2 |
| `/manifest.bin` | direct | 181 | 8.7 | 2.4 | 3.8 | 0.1 | 0.3 |
| `/manifest.bin` | phone | 98 | 8.7 | 8.8 | 13.4 | 0.8 | 1.3 |
| `/v2/event/2027casac.{hash}.bin` | direct | 9 | 3.4 | 0.2 | 0.3 | 0.2 | 0.3 |
| `/v2/event/2027casac.{hash}.bin` | phone | 7 | 3.4 | 0.8 | 1.8 | 0.2 | 2.5 |
| `/v2/event/2027casnf.{hash}.bin` | direct | 9 | 3.3 | 0.2 | 0.5 | 0.1 | 0.4 |
| `/v2/event/2027casnf.{hash}.bin` | phone | 7 | 3.3 | 0.9 | 1.1 | 0.1 | 1.1 |
| `/v2/event/2027caetb.{hash}.bin` | direct | 18 | 3.2 | 0.2 | 0.6 | 0.1 | 0.3 |
| `/v2/event/2027caetb.{hash}.bin` | phone | 14 | 3.2 | 0.7 | 1.0 | 0.8 | 1.2 |
| `/v2/event/2027capin.{hash}.bin` | direct | 9 | 3.0 | 0.2 | 0.3 | 0.1 | 0.7 |
| `/v2/event/2027capin.{hash}.bin` | phone | 7 | 3.0 | 1.1 | 2.5 | 0.4 | 1.4 |
| `/home/listing.bin` | direct | 9 | 1.9 | 0.2 | 1.7 | 0.1 | 0.2 |
| `/home/listing.bin` | phone | 7 | 1.9 | 1.9 | 3.0 | 0.1 | 1.6 |
| `/v2/team/254.{hash}.bin` | direct | 18 | 1.1 | 0.1 | 0.2 | 0.0 | 0.2 |
| `/v2/team/254.{hash}.bin` | phone | 14 | 1.1 | 0.9 | 1.1 | 0.0 | 0.1 |
| `/v2/team/6238.{hash}.bin` | direct | 9 | 0.7 | 0.1 | 0.3 | 0.1 | 0.1 |
| `/v2/team/6238.{hash}.bin` | phone | 7 | 0.7 | 0.2 | 1.0 | 0.0 | 0.5 |
| `/v2/team/10500.{hash}.bin` | direct | 9 | 0.4 | 0.1 | 0.2 | 0.0 | 0.2 |
| `/v2/team/10500.{hash}.bin` | phone | 7 | 0.4 | 0.2 | 0.6 | 0.0 | 0.6 |
| `/home/live.bin` | direct | 9 | 0.3 | 0.2 | 1.0 | 0.0 | 0.1 |
| `/home/live.bin` | phone | 7 | 0.3 | 4.6 | 5.0 | 0.0 | 0.1 |
| `/v2/noteworthy_matches/2027.{hash}.bin` | direct | 3 | 0.1 | 0.3 | 87.1 | 0.0 | 1.0 |
| `/v2/upcoming_matches.limit=20.metric=predicted_time.{hash}.bin` | direct | 4 | 0.0 | 10.8 | 88.8 | 0.1 | 0.7 |

<!-- /gen:bins -->

## 8. Connection setup per origin

The first request to each origin in a cold run (DNS, then TCP and TLS together, and
TLS alone).

<!-- gen:connections -->

| origin | network profile | cold runs | DNS median ms | TCP+TLS connect median ms | of which TLS median ms | connect p90 ms |
|---|---|---|---|---|---|---|
| statbotics.popcornpenguins.com | direct | 181 | 0 | 108 | 60 | 194 |
| data-statbotics.popcornpenguins.com | direct | 181 | 2 | 120 | 67 | 202 |
| static.cloudflareinsights.com | direct | 181 | 3 | 66 | 33 | 100 |
| www.googletagmanager.com | direct | 181 | 2 | 73 | 44 | 97 |
| www.thebluealliance.com | direct | 63 | 2 | 95 | 55 | 206 |
| statbotics.popcornpenguins.com | broadband | 181 | 0 | 106 | 59 | 178 |
| data-statbotics.popcornpenguins.com | broadband | 181 | 2 | 109 | 60 | 177 |
| static.cloudflareinsights.com | broadband | 181 | 3 | 68 | 36 | 112 |
| www.googletagmanager.com | broadband | 181 | 2 | 75 | 44 | 94 |
| www.thebluealliance.com | broadband | 63 | 2 | 93 | 57 | 195 |
| statbotics.popcornpenguins.com | phone | 98 | 0 | 127 | 68 | 216 |
| data-statbotics.popcornpenguins.com | phone | 98 | 2 | 127 | 71 | 227 |
| static.cloudflareinsights.com | phone | 98 | 1 | 68 | 36 | 121 |
| www.googletagmanager.com | phone | 98 | 2 | 69 | 44 | 85 |
| www.thebluealliance.com | phone | 49 | 2 | 104 | 60 | 215 |

Cloudflare data centre (`cf-ray` suffix) of the responses from the site address and the data address, all runs: DFW 16289, LAX 53960, PDX 8017, BOS 10347, SJC 574.

Time from request sent to first byte by data centre, network profile `direct`, responses that came over the network (all load modes):

| data centre | address | responses | request sent to first byte, median ms | p90 ms |
|---|---|---|---|---|
| BOS | data address | 273 | 127 | 254 |
| BOS | site address | 1075 | 136 | 226 |
| DFW | data address | 344 | 94 | 154 |
| DFW | site address | 2157 | 103 | 172 |
| LAX | data address | 1395 | 74 | 121 |
| LAX | site address | 6269 | 83 | 135 |
| PDX | site address | 12 | 142 | 204 |

Content drawn by the pair of data centres that answered the document and `manifest.bin`, focus scenarios, load mode cold, network profile `direct` (scenarios mixed, so only a rough comparison):

| data centre of the document / of manifest.bin | cold runs | content drawn median ms |
|---|---|---|
| LAX / LAX | 103 | 965 |
| BOS / BOS | 18 | 1734 |
| LAX / BOS | 4 | 1579 |
| PDX / BOS | 1 | 1374 |

<!-- /gen:connections -->

## 9. Observations met on the way

Stated as observed; the causes are strands B and C's to explain.

- **The mirror's server** (api-statbotics.popcornpenguins.com) was contacted only by
  docs-rest, whose page is a frame of the server's API reference. No other scenario sent
  a request there.
- **Every page reads `manifest.bin`, `v2/teams/all` and `v2/events/all`.** That is
  about 125 KiB from the data address on every page kind, the blog, docs and not-found
  pages included (the search box in the navigation bar is believed to be the reader).
  On the team, event and match pages these three files are in the same level of the
  request chain as the page's own data.
- **`/teams?year=2026` also reads the 2027 top-100 file**
  (`team_years/2027.limit=100…`). It is read in the same level as the 2026 file.
- **The team page for the current season reads the whole `team_years/2027`** (398 KiB,
  18 ms to inflate and 8 ms to parse on `direct`) before content drawn, for team 254,
  team 6238 and team 10500 alike.
- **The `icons/` files total 1.7–4.2 MiB per page load on home, teams and event**
  (one file of 340–394 KiB on the team pages)
  (section 9, "Bytes over the wire"). Up to 11 files of 260–460 KiB are fetched at once,
  mostly after content drawn, so they do not delay it on `direct`. On `phone`
  (9 Mbit/s) they share the link with the page's other reads. In one cold home run on
  `phone`, `v2/teams/all` took 1,184 ms while the icons downloaded (record
  `home__cold__phone__r03.json`).
- **The not-found page waits a fixed 1,500 ms** before it shows its text (the `setTimeout`
  in `src/pagesContent/shared/notFound.tsx`). Its content drawn is therefore 1.6 s or
  more in every load mode, for an unknown address and for an unknown team.
- **The event page starts two Web Workers on load**, even without the Simulation tab.
  Their last result is painted about 700 ms after content drawn (section 9, "Web
  Workers"). With the Simulation tab chosen by address, content drawn (the table rows)
  is 1,119–1,218 ms cold, and the frame after the last worker result is 1,799–1,882 ms.
  In the exploration runs before the campaign, the event page also fetched a schedule CSV
  from raw.githubusercontent.com (Team254/cheesy-arena), three times per load. Those
  requests are not in the harness records: a worker's requests are outside the page's
  CDP session.
- **The match page loads a YouTube embed** (about 1 MiB of script across
  youtube.com and Google ad hosts, seen in exploration) and asks
  www.thebluealliance.com for one team's media at a time. In the exploration runs these
  requests were about 400 ms apart, followed by images of 0.3–1.7 MiB each from
  i.imgur.com. All of this comes after content drawn. The team page also asks
  www.thebluealliance.com for media.
- **Next.js prefetches the scripts of every page linked in view** during the load. These
  are about 15 requests, mostly answered from the cache that the prefetch fills, and they
  start before content drawn on the team, event and teams pages (section 4, rows marked
  `prefetch` or `disk`).
- **The HTML has no `preconnect` or `preload` for the data address.** Its only `preload`
  is the stylesheet (checked with `curl` on Fri 12-11).
- **`manifest.bin` on a reused connection** takes 63–68 ms on `direct` and `broadband`
  and 154–156 ms on `phone` (a 304 revalidation). Cold, it takes 193 ms on `direct`,
  including the new connection.
- **`home/listing.bin`, `home/live.bin` and `manifest.bin` were sometimes answered
  `cf-cache-status: REVALIDATED`.** This happened in 84 of 1,238 responses for these
  three files, against 19 of 4,152 for the other data files.
- **The blog post `/blog/epa` throws React error #418** (a hydration mismatch) in all 30
  of its runs.
- **LCP equals shell drawn on most pages** (section 2): the largest element painted is
  part of the shell, not the data. LCP is therefore no stand-in for content drawn on this
  site, except on the event page, where LCP comes close to content drawn.

<!-- gen:observations -->

Hosts contacted, with the scenarios that contacted them (any time in the run, not only before content drawn):

| host | scenarios |
|---|---|
| statbotics.popcornpenguins.com | 30 scenarios |
| data-statbotics.popcornpenguins.com | 29 scenarios |
| www.google-analytics.com | 27 scenarios |
| static.cloudflareinsights.com | 25 scenarios |
| www.googletagmanager.com | 25 scenarios |
| (no host: `blob:` and `data:` addresses) | 13 scenarios |
| www.thebluealliance.com | 10 scenarios |
| www.youtube.com | insite-event-match, match-2024casj_qm1, match-2026casnf_qm1, match-2026casnf_sf1m1 |
| i.imgur.com | insite-event-match, match-2024casj_qm1, match-2026casnf_qm1, match-2026casnf_sf1m1 |
| statbotics.readthedocs.io | docs-python |
| api-statbotics.popcornpenguins.com | docs-rest |
| cdn.jsdelivr.net | docs-rest |

Failed requests and answers of 400 or more:

| request | status | error | scenarios |
|---|---|---|---|
| `site:/no-such-page` | 404 |  | notfound-page |

The same address fetched over the network more than once in one run before content drawn (site and data address only):

none

`cf-cache-status` of responses that came over the network, all runs:

| files | cf-cache-status | responses |
|---|---|---|
| data, manifest.bin and home/live.bin | HIT | 1154 |
| data, manifest.bin and home/live.bin | REVALIDATED | 84 |
| data, other files | HIT | 4133 |
| data, other files | REVALIDATED | 19 |
| site, documents | HIT | 1375 |
| site, documents | MISS | 2 |
| site, other files | (none) | 1451 |
| site, other files | HIT | 21490 |
| site, other files | MISS | 25 |

Bytes over the wire per scenario, load mode cold, network profile direct (medians; the run continues 1.5 s after content drawn, so "whole run" is what a visitor's browser fetched in that time, including the next pages' prefetched scripts):

| scenario | data address, before content drawn KiB | data address, whole run KiB | of which icons/ KiB | all hosts, whole run KiB |
|---|---|---|---|---|
| home | 12.1 | 3235.7 | 3108.1 | 4075.4 |
| teams-2027 | 135.7 | 2229.7 | 1695.3 | 3061.6 |
| teams-2026 | 759.3 | 5001.4 | 4242.1 | 5797.5 |
| team-254 | 561.8 | 943.6 | 381.8 | 1780.0 |
| team-6238 | 560.8 | 901.4 | 340.6 | 1737.5 |
| team-10500 | 566.6 | 960.6 | 394.0 | 1795.2 |
| team-254-2024 | 181.8 | 522.7 | 340.9 | 1370.9 |
| event-2026casnf | 228.8 | 4471.0 | 4242.2 | 5304.9 |
| event-2026new | 321.6 | 4563.8 | 4242.2 | 5397.4 |
| event-2024casj | 231.9 | 3311.1 | 3079.2 | 4144.9 |
| event-2026cc | 236.2 | 3727.9 | 3491.7 | 4559.2 |
| event-2026casnf-simulation | 228.8 | 4471.0 | 4242.2 | 5304.7 |
| match-2026casnf_qm1 | 228.8 | 228.8 | 0.0 | 1084.4 |
| match-2026casnf_sf1m1 | 228.8 | 228.8 | 0.0 | 1081.4 |
| match-2024casj_qm1 | 231.9 | 231.9 | 0.0 | 1082.4 |
| events | 138.1 | 138.1 | 0.0 | 957.4 |
| matches | 125.5 | 125.5 | 0.0 | 906.6 |
| compare | 124.8 | 523.5 | 0.0 | 1303.9 |
| blog | 0.0 | 124.8 | 0.0 | 1114.0 |
| blog-epa | 0.0 | 124.8 | 0.0 | 1081.4 |
| docs-api | 0.0 | 124.8 | 0.0 | 836.8 |
| docs-python | 124.8 | 124.8 | 0.0 | 907.3 |
| docs-rest | 9.2 | 124.8 | 0.0 | 1294.1 |
| notfound-page | 124.8 | 124.8 | 0.0 | 907.1 |
| notfound-team | 143.9 | 143.9 | 0.0 | 939.9 |

Web Workers on the event page (load mode cold; times from navigation start; the last worker result is timed to the end of the next frame):

| scenario | network profile | runs | content drawn median ms | first worker created median ms | frame after last worker result median ms | p90 ms | worker results (median count) | workers created |
|---|---|---|---|---|---|---|---|---|
| event-2026casnf-simulation | direct | 5 | 1218 | 1179 | 1882 | 1953 | 2.0 | 2 |
| event-2026casnf | direct | 9 | 955 | 918 | 1678 | 2530 | 2.0 | 2 |
| event-2026casnf-simulation | broadband | 5 | 1119 | 1075 | 1799 | 1912 | 2.0 | 2 |
| event-2026casnf | broadband | 9 | 1072 | 1031 | 1790 | 2130 | 2.0 | 2 |
| event-2026casnf | phone | 7 | 2689 | 2506 | 3529 | 4293 | 2.0 | 2 |

Synchronous cost of IndexedDB `put` calls (the structured clone of the parsed data) before content drawn, load mode cold:

| scenario | network profile | total median ms | largest single put median ms |
|---|---|---|---|
| home | direct | 0.0 | 0.0 |
| home | phone | 0.0 | 0.0 |
| teams-2027 | direct | 1.8 | 1.0 |
| teams-2027 | phone | 3.1 | 2.1 |
| teams-2026 | direct | 12.8 | 9.3 |
| teams-2026 | phone | 46.7 | 39.1 |
| team-254 | direct | 18.1 | 12.5 |
| team-254 | phone | 45.7 | 34.0 |
| team-6238 | direct | 13.2 | 9.4 |
| team-6238 | phone | 47.2 | 34.4 |
| team-10500 | direct | 15.9 | 9.2 |
| team-10500 | phone | 48.3 | 36.3 |
| team-254-2024 | direct | 3.2 | 1.8 |
| team-254-2024 | phone | 14.1 | 9.2 |
| event-2026casnf | direct | 4.6 | 2.5 |
| event-2026casnf | phone | 15.8 | 7.8 |
| event-2026new | direct | 6.7 | 3.4 |
| event-2026new | phone | 22.8 | 14.3 |
| event-2024casj | direct | 6.0 | 2.9 |
| event-2024casj | phone | 22.2 | 11.4 |
| event-2026cc | direct | 5.1 | 2.4 |
| event-2026cc | phone | 16.4 | 6.8 |
| match-2026casnf_qm1 | direct | 4.2 | 2.3 |
| match-2026casnf_qm1 | phone | 16.1 | 9.1 |
| match-2026casnf_sf1m1 | direct | 4.4 | 2.2 |
| match-2026casnf_sf1m1 | phone | 21.2 | 10.5 |
| match-2024casj_qm1 | direct | 4.8 | 2.7 |
| match-2024casj_qm1 | phone | 20.3 | 10.0 |

`manifest.bin` (fetched with `cache: "no-cache"`), all focus scenarios, from request start to its end:

| load mode | network profile | requests | duration median ms | duration p90 ms | on a new connection | duration on a reused connection median ms | answers |
|---|---|---|---|---|---|---|---|
| cold | direct | 126 | 193 | 346 | 117 of 126 | 171 | 200 with body |
| cold | broadband | 126 | 198 | 308 | 117 of 126 | 170 | 200 with body |
| cold | phone | 98 | 315 | 418 | 91 of 98 | 281 | 200 with body |
| repeat | direct | 81 | 68 | 111 | 0 of 81 | 68 | 304 (revalidated copy) |
| repeat | broadband | 81 | 63 | 96 | 0 of 81 | 63 | 304 (revalidated copy) |
| repeat | phone | 63 | 156 | 160 | 0 of 63 | 156 | 304 (revalidated copy) |
| repeat-expired | direct | 126 | 66 | 112 | 0 of 126 | 66 | 304 (revalidated copy) |
| repeat-expired | broadband | 126 | 64 | 136 | 0 of 126 | 64 | 304 (revalidated copy) |
| repeat-expired | phone | 98 | 154 | 167 | 0 of 98 | 154 | 304 (revalidated copy) |

Console errors seen:

| message | scenarios |
|---|---|
| `pageerror: Minified React error #N; visit https://reactjs.org/docs/error-decoder.html?invariant=N for the full message o` | blog-epa |
| `Permissions policy violation: compute-pressure is not allowed in this document.` | match-2024casj_qm1, match-2026casnf_qm1, match-2026casnf_sf1m1 |
| `Failed to load resource: the server responded with a status of N ()` | notfound-page |

<!-- /gen:observations -->

## 10. Method

### Where and with what

- **When:** Fri 12-11, 08:19 to 09:55 PT, one browser at a time, scenarios
  interleaved run by run (run 1 of every scenario, then run 2, and so on).
- **Machine:** the agent container, aarch64. Its cgroup limit is 8 CPUs
  (`/sys/fs/cgroup/cpu.max` = `800000 100000`) and 12 GiB of memory.
- **Edge:** the site address and the data address were answered from the Cloudflare
  data centres LAX, DFW, BOS, PDX and SJC (`cf-ray` suffixes; counts in section 8). From
  `curl` before the campaign, the container's round trip to LAX was about 28 ms (TCP
  connect) and its TLS setup about 31 ms. The `direct` profile is therefore a
  datacentre-grade connection close to the edge, and it says little about a home.
- **Browser:** Chrome for Testing 159.0.8154.6, the build that the Playwright install of
  `playwright-cli` provides, in headless mode. It was driven by playwright-core
  1.62.0-alpha (the copy inside `playwright-cli`) and Node 24.19.0, over the Chrome
  DevTools Protocol. The viewport was 1366×900 on every profile; `phone` changes only
  the network and the CPU, not the screen. The page's own analytics and beacons were
  not blocked.
- **The deployed build** has id `8W_i51Wm-UBGJi5uy4APr`, the same as
  `frontend/out` (built Fri 12-11 05:22 PT).

### Load modes and profiles as run

- **cold:** a new browser process for every run, with a fresh profile, no HTTP cache, no
  IndexedDB and no open connections.
- **repeat:** in the same tab, after the cold load had settled (1.5 s after content
  drawn, 3 s on `phone`), a navigation to `about:blank` and then to the same address.
  The page's copies in IndexedDB were then seconds old, inside their time-to-live of
  60 s (current season) or 1 h (other seasons), so the data came from IndexedDB.
- **repeat-expired** (a load mode added here): like `repeat`, but the site's IndexedDB
  is cleared first (CDP `Storage.clearDataForOrigin`) and the HTTP cache is kept. This
  stands for a visitor who comes back after the IndexedDB copy has expired while the
  browser still holds the versioned files (`max-age=31536000, immutable`).
- **in-site:** the source page is loaded cold and allowed to settle. Then the link is
  clicked from inside the page (`element.click()`), or `history.back()` is called, and
  the timer starts at that call.
- **compare-254** (an in-page action): the team chooser on `/compare` has "254" typed
  into it, and the timer starts when Enter chooses it. Content drawn is the chart line
  with the team's label.
- **Network profiles** are set with CDP `Network.emulateNetworkConditions` (latency and
  throughput), and the `phone` CPU slowdown with `Emulation.setCPUThrottlingRate` (rate
  4).

### Content drawn: definition per page kind

A predicate is checked in a `MutationObserver` installed before any page script runs
(`addInitScript`), on every DOM change. "Main column" means the layout's second child,
the part below the navigation bar. When the predicate first holds, the harness waits
for the next frame: `requestAnimationFrame`, then a `MessageChannel` task, which runs
after that frame's style, layout and paint on the main thread. That moment is content
drawn. It is reported as never earlier than First Contentful Paint, because paint
timing's presentation time can trail the main thread's frame by a few milliseconds.

| page kind | content drawn when |
|---|---|
| home | the main column has the season figures (`section b`) and the text "rookie teams" (the off-season view) |
| teams | a table row with a link to a team (`tbody tr a[href^="/team/"]`) |
| team | the main column has the text "Worldwide" (the team's world rank, from its data) |
| event | a table row, and the text "Team Insights" or "Match Predictions" (the table titles of the tab shown) |
| event, Simulation tab | as event, with the hash `#simulation` and the text "entire event is simulated"; the worker's results are timed apart |
| match | a table row and the text "Win Probability" |
| events | a link to an event in the main column |
| matches | a link to a match, or the text "No upcoming matches" (what the 2027 Upcoming tab shows off-season) |
| compare | an SVG with the axis label "Total EPA" (the empty chart: there is no data to show until a team is chosen) |
| blog | a link to a post in the main column (index); the text "Elo rating system" (post) |
| docs | the text "Base address" (`/docs/api`); the frame's `load` event (`/docs/python`, `/docs/rest`) |
| not-found | the text "Page not found" or "Team not found" |

The home page could be seen only in its off-season state (Fri 2026-12-11, before the
2027 season). An in-season home page cannot be observed live.

### Scenarios

Each address is in the summary table. Team 254 stands for a strong, long-lived team,
team 6238 is the owner's team, and team 10500 (first season 2026) is a team with little
history. 2026casnf is a finished 2026 district event with 38 teams, 2026new a
championship division, 2024casj a past-year event read from `hist/`, and 2026cc an
offseason event. The tabs of the teams, team and event pages load no further data files
when chosen (checked in exploration runs by watching requests on each tab click), so they
were not measured as scenarios of their own. The exception is the event page's
Simulation tab, which runs a worker.

### Run counts

The focus page kinds had 9 runs per cell on `direct` and `broadband` and 7 on `phone`.
The other page kinds had 5 runs per cell on `direct` and `broadband`, in-site moves 7,
and compare-254 5. The traces were 3 runs per focus scenario on `direct` and `phone`,
in load modes cold and repeat. The totals are under "Records" at the end of this file.

### Known limits of the measurement

- **Emulated latency is a minimum, not an addition.** Chromium holds each response
  until at least the emulated latency has passed since the request was sent, and it does
  not apply the latency to DNS, TCP or TLS. Requests over this connection already take
  70–140 ms to first byte, so `broadband` (40 ms) changes almost nothing. On `phone`,
  150 ms works as a floor per request, while connection setup stays at datacentre speed.
  A real 40 ms or 150 ms connection would add those round trips to every connection
  setup and to the TLS handshake as well. This is believed to make real `broadband` and
  `phone` slower than measured here.
- **The CPU slowdown is relative to this container's aarch64 core**, which is not
  calibrated against any real phone.
- **Emulation reaches only the page itself.** Network emulation and CPU throttling apply
  to the page's own renderer. Cross-origin frames (YouTube, readthedocs.io, the mirror's
  API reference) and the event page's workers are believed not to be throttled, and their
  requests are not in the records.
- **Inflate time is approximate**: it runs from the moment the `arrayBuffer()` promise
  resolved to the start of the `JSON.parse` that consumed it, and microtasks of other
  work can fall in between. The `JSON.parse` time is exact.
- **"waited for" in the request chains is inferred from timing**, not read from the
  code. Strand B explains it from the code.
- **The trace runs are slower** than the timing runs (tracing on), so their window
  ("navigation to content drawn") is longer than the medians of section 1. Use them for
  proportions, not for times.
- **Volume:** the campaign made 1628 page loads, moves and actions against the live
  site over 96 minutes, one browser at a time, with no more than 9 runs per cell.

### Records

<!-- gen:runs -->

1628 records (one per navigation, move or action) from Fri 12-11 08:19 PT to Fri 12-11 09:55 PT: cold 460, repeat-expired 460, repeat 460, action 10, trace-cold 84, trace-repeat 84, in-site 70. Records where content drawn was not seen: 0.

<!-- /gen:runs -->
