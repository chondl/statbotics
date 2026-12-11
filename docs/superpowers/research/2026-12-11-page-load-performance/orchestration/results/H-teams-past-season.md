# H: the past-season Teams page, visible tab only

Strand H of the page load performance assessment. Terms are those of
[common.md](../briefs/common.md) and of the report,
[page-load-performance.md](../../page-load-performance.md). It fills the report's row "teams,
past season" (`teams-2026`, `/teams?year=2026`), left "not derived" because the render work
after the data arrives had not been split between the visible table and the hidden tabs.
Every figure in the generated blocks comes from
[report.js](../../harness/teams-variant/report.js) over the records in
`harness/teams-variant/data/`; the prose quotes those blocks. Measured Fri 12-11 13:58 to
14:45 PT.

## Short answer

- **The hidden tabs are about 70% of the render phase.** On `direct`, the control build
  (V0) takes 365 to 550 ms (medians by load mode) from the last data file's arrival to
  content drawn; rendering only the visible tab (V1) takes 110 to 173 ms. The hidden tabs
  are 255 to 377 ms of it (67 to 70%). Applied to the report's 451 ms cold and 362 ms
  repeat: about 310 and 250 ms hidden tabs, about 140 and 110 ms the visible tab with
  inflate, parse and the store write.
- **The visible table's own work over 3,666 teams is about 90 to 155 ms on `direct`**
  (V2, medians by load mode), of which inflate and parse about 45 ms on loads that read
  the file. Building the CSV on click (V2) saves 60 to 96 ms with the CPU slowed 4x; on
  `direct` the difference (−25 to +34 ms) is within the spread of the runs.
- **A small first file (V3) takes the render phase to 23 to 43 ms on `direct`** and
  88 to 153 ms with the CPU slowed 4x: the first view is drawn from 100 rows.
- **The current season does not suffer:** every variant is as fast or faster than V0 on
  `teams-2027` in every cell (medians).
- **Derived for the report's table** (section 7): under 2.4.7 (a), change 1 without a
  small first file, cold about 710 to 740 ms, semi-warm and repeat about 230 to 275 ms on
  an open connection and 360 to 400 ms on a new one, in-site about 320 ms. Under 2.4.7 (b),
  a top-100 file for the season: cold about 530 to 585 ms, semi-warm and repeat about 160
  to 210 and 290 to 335 ms, in-site about 135 to 155 ms. Only (b) brings the past season
  in line with the current season's row (cold about 560 to 610, semi-warm about 160 to
  200 ms).

## 1. The vantage point

The measuring machine is a laptop on Wi-Fi to a home cable connection in the San
Francisco Bay Area (stated by the owner Fri 12-11). So `direct` is a real home connection, not a datacenter
link. The nearest Cloudflare location is San Jose (SJC); the data address's requests were
answered from Los Angeles (LAX) in about half the runs (block in section 2). Wi-Fi and a
laptop CPU shared with other work add spread to both network and main-thread figures, so
each cell gives the fastest and slowest run beside the median. The machine was not visibly
busy: load average 1.30 at the start, 1.31 after the load runs and 1.54 at the end
(`/proc/loadavg`, campaign log), against 8 CPUs (cgroup quota 800000 / period 100000);
the cgroup's throttling counter (`nr_throttled`) did not move during the campaign.

## 2. Method

**Builds.** Four static exports of the code as live (repository commit `89a744c`, whose
`frontend/` export is the live build `HxpzlX0t5lE-ebQZ-3icE` of Fri 12-11 12:06 PT), each
built in a scratch copy with `yarn export` and the ship's settings (`BUCKET_URL`,
`BACKEND_URL`, `PROD=True`). Nothing in the repository's `frontend/` was edited, built or
installed. The changes are kept as diffs against `frontend/src`:

- **V0, control:** unchanged. Its scripts for `/teams` are byte for byte the same sizes as
  the live build's (22 files, 461.2 KiB gzip); only webpack's content hashes differ,
  because the build's folder differs
  ([scripts-of-page.txt](../../harness/teams-variant/scripts-of-page.txt)).
- **V1, visible tab only** ([V1.diff](../../harness/teams-variant/V1.diff)): the shared tab
  component gains an option to mount only the tab that is showing, which only the Teams
  page sets; the Bubble Chart and Figures tabs load through `next/dynamic`, so their chart
  code (Highcharts, Nivo) loads when the tab first mounts. The page's scripts fall from 22
  files and 461.2 KiB gzip to 18 files and 242.1 KiB. The Insights table is unchanged.
- **V2, V1 plus the CSV on click** ([V2.diff](../../harness/teams-variant/V2.diff)): the
  Insights table builds its CSV when the download icon is clicked (react-csv's `buildURI`),
  instead of `CSVLink` building it on mount and on every update with a further render.
  This is the only part of the table's whole-season work that the first view does not
  need. The rest stays because the first page of 10 rows needs it: the page sorts the whole
  season and maps every row to a display row
  (`frontend/src/pagesContent/teams/insightsTable.tsx:74-108`); the table builds a sorted
  row model over every row for the `#` column
  (`frontend/src/components/Table/InsightsTable.tsx`, `sortedTable` and `posMap`), searches
  every row (`searchRows`), and the inner table builds its own sorted and paged row models
  (`frontend/src/components/Table/Table.tsx:45-60`). Making those work over the visible
  page only would mean a presorted file or sorting only on demand: not a small change, not
  attempted.
- **V3, V2 plus a 2026 top-100 file** ([V3.diff](../../harness/teams-variant/V3.diff)):
  the page treats 2026 like the current season, reading a top-100 file first and the whole
  season after. The file was made from the live `team_years/2026` by
  [make-top100.js](../../harness/teams-variant/make-top100.js) the way the pipeline makes
  the current season's (`backend/src/google/storage.py:336-341`: the 100 team-years of
  highest EPA, the same object around them): 100 rows, 17,882 B compressed, the same
  top-level keys as the live 2027 top-100 file; its rows lack only `competing`, which only
  current-season rows carry ([make-top100.txt](../../harness/teams-variant/make-top100.txt)).
  It is read, after the index as a live season's files are, **from the local server**,
  with the store in the browser as other files are. In production it would be a file at
  the data address, with its own request: the derivation in section 6 adds that request's
  time; the local figures leave it out.

**Serving.** Each build was served by [serve.js](../../harness/teams-variant/serve.js) on
`0.0.0.0` (V0 to V3 on ports 6240 to 6243), with the four 200 rewrites of
`public/_redirects`, the live cache headers (HTML `max-age=0, must-revalidate` without a
validator, `/_next/static/` immutable) and no compression. The pages read the live data
address, which answers any origin (`access-control-allow-origin: *`, checked before the
runs); every local run drew its content, with no console error. A local server removes the
site address's network time, so the variants are compared with V0, not with the live
figures, and only their render part is carried into the derivation.

**Runs.** [run.js](../../harness/teams-variant/run.js) is strand A's runner, parameterised
by base address: the same injected `../initscript.js`, unchanged, and the same predicate
for content drawn on the teams page kind (`../scenarios.js`). It also records the first
team link that appears, to confirm which season's rows made content drawn. Scenarios
`teams-2026` and `teams-2027`; load modes cold, repeat and repeat-expired; profiles
`direct` and `cpu4` (CPU slowed 4x by `Emulation.setCPUThrottlingRate`, no network
emulation: the emulated latency is a per-request floor, not a round trip, and is not
trusted, see [G-latency.md](G-latency.md)). The live site was measured the same way, as a
fifth variant `live`. 9 load runs per cell, without tracing, interleaved (run 1 of every
variant, scenario and profile, then run 2, …), one browser at a time; then 5 runs per cell
with a light Chromium trace (categories `toplevel` and `blink.user_timing` only) for
main-thread busy time. The traced runs' content drawn is no slower than the load runs'
(columns side by side below), so the light trace did not visibly slow them. The order and log are
[campaign.sh](../../harness/teams-variant/campaign.sh) and `campaign.log`.

**Definitions.** *Render phase*: from the end of the last data file read before content
drawn (team icon files left out) to content drawn; on a repeat load, where the only request
is the index, from the index's arrival. It includes inflate and parse, the store write and
React's render. *Busy*: the main thread's top-level tasks, summed, from the navigation's
start to content drawn, and within the render phase.

<!-- gen:inventory -->
- Records: 540 load runs (no trace) and 300 traced runs, Fri 12-11 13:58 PT to Fri 12-11 14:45 PT.
- Content drawn not seen: 0 records. First team link of a different season than the address's: 0 (`teams-2026`), 0 (`teams-2027`). Records with console errors: 0.
- Tab bodies in the page after content drawn: live 4, 3; V0 4, 3; V1 1; V2 1; V3 1.
- Edge locations (`cf-ray`) answering the data address's requests before content drawn, runs by the set of locations: LAX 246, SJC 204, none 90 (of 540 load runs; 204 answered wholly from SJC). The site address's requests in the 108 live runs: LAX 45, SJC 33, LAX+SJC 30.
<!-- /gen:inventory -->

## 3. `teams-2026`: per variant and cell

Times in ms. "Long tasks in render phase" are those that overlap it, with the longest.

<!-- gen:main2026 -->
| profile | load mode | variant | runs | content drawn: median (fastest to slowest) | content drawn, median of runs with data wholly from SJC (runs) | render phase: median (fastest to slowest) | inflate and parse | long tasks in render phase: count · longest (medians) | traced runs: content drawn / busy to content drawn / busy in render phase (runs) |
|---|---|---|---|---|---|---|---|---|---|
| direct | cold | live | 9 | 1,350 (1,128 to 1,664) | 1,299 (3) | 498 (429 to 580) | 42 | 2 · 313 | 1,396 / 723 / 521 (5) |
| direct | cold | V0 | 9 | 1,053 (941 to 1,201) | 1,035 (4) | 550 (493 to 595) | 48 | 2 · 342 | 935 / 709 / 518 (5) |
| direct | cold | V1 | 9 | 685 (545 to 1,161) | 593 (5) | 173 (147 to 206) | 47 | 1 · 82 | 548 / 334 / 152 (5) |
| direct | cold | V2 | 9 | 605 (472 to 774) | 553 (5) | 139 (121 to 153) | 44 | 1 · 50 | 576 / 323 / 143 (5) |
| direct | cold | V3 | 9 | 364 (253 to 1,184) | 292 (5) | 39 (26 to 48) | 3 | 0 · 0 | 343 / 128 / 31 (5) |
| direct | repeat | live | 9 | 698 (493 to 723) | 702 (3) | 390 (347 to 559) | 2 | 2 · 274 | 517 / 443 / 366 (5) |
| direct | repeat | V0 | 9 | 480 (411 to 642) | 509 (4) | 365 (325 to 445) | 2 | 2 · 248 | 589 / 489 / 408 (5) |
| direct | repeat | V1 | 9 | 188 (182 to 231) | 188 (5) | 110 (95 to 124) | 2 | 1 · 76 | 180 / 149 / 88 (5) |
| direct | repeat | V2 | 9 | 207 (177 to 255) | 200 (5) | 91 (73 to 109) | 2 | 1 · 57 | 203 / 147 / 79 (5) |
| direct | repeat | V3 | 9 | 136 (90 to 207) | 122 (5) | 23 (18 to 111) | 2 | 0 · 0 | 179 / 162 / 102 (5) |
| direct | repeat-expired | live | 9 | 607 (515 to 787) | 565 (3) | 432 (374 to 591) | 53 | 2 · 251 | 606 / 440 / 388 (5) |
| direct | repeat-expired | V0 | 9 | 507 (452 to 670) | 487 (4) | 399 (370 to 511) | 43 | 2 · 247 | 650 / 475 / 404 (5) |
| direct | repeat-expired | V1 | 9 | 210 (191 to 287) | 210 (5) | 130 (111 to 150) | 47 | 1 · 52 | 196 / 166 / 118 (5) |
| direct | repeat-expired | V2 | 9 | 241 (162 to 275) | 227 (5) | 154 (92 to 179) | 50 | 0 · 0 | 221 / 194 / 136 (5) |
| direct | repeat-expired | V3 | 9 | 130 (103 to 262) | 114 (5) | 43 (27 to 77) | 11 | 0 · 0 | 145 / 112 / 57 (5) |
| cpu4 | cold | live | 9 | 3,363 (2,964 to 3,681) | 3,130 (4) | 2,002 (1,844 to 2,489) | 173 | 4 · 1,269 | 3,170 / 2,645 / 1,922 (5) |
| cpu4 | cold | V0 | 9 | 2,860 (2,764 to 3,099) | 2,878 (6) | 1,900 (1,788 to 2,203) | 181 | 4 · 1,227 | 2,982 / 2,806 / 2,263 (5) |
| cpu4 | cold | V1 | 9 | 1,398 (1,188 to 1,532) | 1,310 (3) | 589 (479 to 737) | 179 | 3 · 258 | 1,609 / 1,476 / 977 (5) |
| cpu4 | cold | V2 | 9 | 1,247 (1,144 to 1,679) | 1,247 (5) | 492 (334 to 654) | 192 | 3 · 163 | 1,288 / 1,143 / 487 (5) |
| cpu4 | cold | V3 | 9 | 777 (720 to 1,047) | 903 (2) | 88 (39 to 126) | 0 | 0 · 0 | 804 / 748 / 66 (5) |
| cpu4 | repeat | live | 9 | 2,018 (1,838 to 2,386) | 2,039 (4) | 1,536 (1,430 to 2,072) | 22 | 3 · 1,005 | 1,875 / 1,786 / 1,542 (5) |
| cpu4 | repeat | V0 | 9 | 1,850 (1,621 to 2,384) | 1,887 (6) | 1,474 (1,330 to 2,048) | 48 | 3 · 990 | 1,886 / 1,865 / 1,508 (5) |
| cpu4 | repeat | V1 | 9 | 696 (567 to 822) | 594 (3) | 414 (335 to 468) | 51 | 2 · 242 | 741 / 720 / 404 (5) |
| cpu4 | repeat | V2 | 9 | 594 (535 to 786) | 664 (5) | 335 (248 to 434) | 23 | 2 · 176 | 675 / 655 / 395 (5) |
| cpu4 | repeat | V3 | 9 | 373 (310 to 752) | 331 (2) | 122 (64 to 517) | 53 | 0 · 0 | 414 / 400 / 186 (5) |
| cpu4 | repeat-expired | live | 9 | 2,151 (1,823 to 2,637) | 2,190 (4) | 1,800 (1,534 to 2,287) | 200 | 3 · 1,052 | 2,134 / 2,053 / 1,765 (5) |
| cpu4 | repeat-expired | V0 | 9 | 2,015 (1,633 to 2,826) | 2,007 (6) | 1,714 (1,429 to 2,337) | 187 | 3 · 1,004 | 2,386 / 2,355 / 2,013 (5) |
| cpu4 | repeat-expired | V1 | 9 | 692 (583 to 819) | 726 (3) | 461 (360 to 529) | 165 | 2 · 175 | 923 / 899 / 597 (5) |
| cpu4 | repeat-expired | V2 | 9 | 643 (467 to 926) | 768 (5) | 400 (307 to 544) | 176 | 2 · 123 | 666 / 644 / 418 (5) |
| cpu4 | repeat-expired | V3 | 9 | 362 (331 to 515) | 435 (2) | 153 (113 to 213) | 44 | 0 · 0 | 325 / 303 / 128 (5) |
<!-- /gen:main2026 -->

Read with care: V0's and the variants' cold content drawn is not a production figure (no
site network time); V3's leaves out its first file's request. The live site's own cells
are measured as live and compare with strand A's (1,264 ms cold, 535 repeat, 550
repeat-expired on Fri 12-11 08:19 to 09:55 PT, an earlier build): about 1,350, 700 and
610 ms here.

## 4. How the render phase splits

Medians of the render phase (ms), 9 runs per cell; traced busy medians over 5 runs.

<!-- gen:split -->
| profile | load mode | render phase live | V0 | V1 | V2 | hidden tabs: V0 − V1 (share of V0) | CSV and its extra render: V1 − V2 | within V2: inflate and parse / store write, synchronous part | busy in render phase, traced: V0 / V1 / V2 |
|---|---|---|---|---|---|---|---|---|---|
| direct | cold | 498 | 550 | 173 | 139 | 377 (69%) | 34 | 44 / 14 | 518 / 152 / 143 |
| direct | repeat | 390 | 365 | 110 | 91 | 255 (70%) | 19 | 2 / 0 | 408 / 88 / 79 |
| direct | repeat-expired | 432 | 399 | 130 | 154 | 269 (67%) | -25 | 50 / 14 | 404 / 118 / 136 |
| cpu4 | cold | 2,002 | 1,900 | 589 | 492 | 1,311 (69%) | 96 | 192 / 55 | 2,263 / 977 / 487 |
| cpu4 | repeat | 1,536 | 1,474 | 414 | 335 | 1,059 (72%) | 80 | 23 / 0 | 1,508 / 404 / 395 |
| cpu4 | repeat-expired | 1,800 | 1,714 | 461 | 400 | 1,253 (73%) | 61 | 176 / 45 | 2,013 / 597 / 418 |
<!-- /gen:split -->

<!-- gen:splitReport -->
Applied to the report's figures (`direct`): of 451 ms cold, hidden tabs about 309 ms and the visible tab with inflate, parse and store write about 142 ms (share 69% hidden); of 362 ms repeat, about 253 and 109 ms (share 70%).
<!-- /gen:splitReport -->

- **Hidden tabs (V0 − V1):** two thirds or more of the render phase on `direct`, and
  1,059 to 1,311 ms of 1,474 to 1,900 ms with the CPU slowed 4x. The long task of about
  250 to 340 ms in V0 goes; V1 has at most one, about 50 to 80 ms.
- **The visible table (V1, V2):** what remains is inflate and parse of the 3.7 MB season
  (about 45 ms on `direct` when the file is read; 2 ms on a repeat load, where the data
  comes from the store), the store write, and the Insights table's whole-season work
  listed in section 2.
- **The CSV (V1 − V2):** 61 to 96 ms with the CPU slowed 4x; on `direct` within spread.
- **The small first file (V3):** the first view's render phase is 23 to 43 ms on
  `direct`; the whole season is read and rendered after content drawn.

## 5. `teams-2027`: the variants do not harm the current season

<!-- gen:main2027 -->
| profile | load mode | variant | runs | content drawn: median (fastest to slowest) | content drawn, median of runs with data wholly from SJC (runs) | render phase: median (fastest to slowest) | inflate and parse | long tasks in render phase: count · longest (medians) | traced runs: content drawn / busy to content drawn / busy in render phase (runs) |
|---|---|---|---|---|---|---|---|---|---|
| direct | cold | live | 9 | 867 (709 to 1,127) | 803 (2) | 105 (72 to 137) | 11 | 1 · 55 | 885 / 274 / 83 (5) |
| direct | cold | V0 | 9 | 506 (427 to 710) | 477 (5) | 80 (39 to 122) | 0 | 1 · 53 | 413 / 230 / 56 (5) |
| direct | cold | V1 | 9 | 473 (354 to 2,983) | 386 (6) | 39 (18 to 98) | 2 | 0 · 0 | 425 / 185 / 32 (5) |
| direct | cold | V2 | 9 | 456 (368 to 548) | 460 (4) | 38 (25 to 69) | 8 | 0 · 0 | 424 / 189 / 38 (5) |
| direct | cold | V3 | 9 | 442 (410 to 622) | 436 (4) | 45 (28 to 53) | 6 | 0 · 0 | 454 / 197 / 42 (5) |
| direct | repeat | live | 9 | 214 (160 to 434) | none | – (– to –) | – | 0 · 0 | 250 / 203 / – (5) |
| direct | repeat | V0 | 9 | 194 (120 to 270) | none | – (– to –) | – | 0 · 0 | 188 / 175 / – (5) |
| direct | repeat | V1 | 9 | 176 (88 to 218) | none | – (– to –) | – | 0 · 0 | 145 / 136 / – (5) |
| direct | repeat | V2 | 9 | 82 (62 to 351) | none | – (– to –) | – | 0 · 0 | 136 / 130 / – (5) |
| direct | repeat | V3 | 9 | 87 (65 to 246) | none | – (– to –) | – | 0 · 0 | 133 / 125 / – (5) |
| direct | repeat-expired | live | 9 | 257 (210 to 320) | 234 (2) | 67 (59 to 91) | 12 | 0 · 0 | 223 / 113 / 56 (5) |
| direct | repeat-expired | V0 | 9 | 189 (138 to 244) | 200 (5) | 65 (50 to 87) | 12 | 0 · 0 | 154 / 118 / 66 (5) |
| direct | repeat-expired | V1 | 9 | 151 (115 to 229) | 147 (6) | 38 (33 to 81) | 12 | 0 · 0 | 158 / 122 / 52 (5) |
| direct | repeat-expired | V2 | 9 | 158 (118 to 250) | 134 (4) | 44 (29 to 84) | 11 | 0 · 0 | 178 / 112 / 44 (5) |
| direct | repeat-expired | V3 | 9 | 170 (128 to 244) | 186 (4) | 51 (29 to 82) | 12 | 0 · 0 | 127 / 79 / 29 (5) |
| cpu4 | cold | live | 9 | 1,574 (1,263 to 1,721) | 1,407 (4) | 380 (258 to 560) | 39 | 2 · 217 | 1,452 / 1,041 / 402 (5) |
| cpu4 | cold | V0 | 9 | 1,147 (1,088 to 1,316) | 1,113 (3) | 327 (251 to 533) | 27 | 2 · 215 | 1,126 / 953 / 438 (5) |
| cpu4 | cold | V1 | 9 | 886 (803 to 1,021) | 855 (2) | 179 (66 to 360) | 40 | 1 · 80 | 905 / 736 / 173 (5) |
| cpu4 | cold | V2 | 9 | 871 (672 to 984) | 888 (3) | 272 (111 to 346) | 143 | 3 · 100 | 911 / 731 / 178 (5) |
| cpu4 | cold | V3 | 9 | 869 (794 to 1,073) | 837 (6) | 251 (92 to 349) | 42 | 2 · 91 | 816 / 649 / 109 (5) |
| cpu4 | repeat | live | 9 | 781 (711 to 1,425) | none | – (– to –) | – | 0 · 0 | 863 / 799 / – (5) |
| cpu4 | repeat | V0 | 9 | 665 (570 to 900) | none | – (– to –) | – | 0 · 0 | 695 / 684 / – (5) |
| cpu4 | repeat | V1 | 9 | 336 (293 to 694) | none | – (– to –) | – | 0 · 0 | 430 / 417 / – (5) |
| cpu4 | repeat | V2 | 9 | 355 (258 to 442) | none | – (– to –) | – | 0 · 0 | 345 / 330 / – (5) |
| cpu4 | repeat | V3 | 9 | 350 (284 to 571) | none | – (– to –) | – | 0 · 0 | 538 / 522 / – (5) |
| cpu4 | repeat-expired | live | 9 | 663 (516 to 996) | 574 (4) | 291 (243 to 327) | 41 | 1 · 123 | 626 / 571 / 298 (5) |
| cpu4 | repeat-expired | V0 | 9 | 488 (394 to 580) | 554 (3) | 263 (202 to 289) | 43 | 1 · 123 | 532 / 510 / 274 (5) |
| cpu4 | repeat-expired | V1 | 9 | 368 (296 to 532) | 385 (2) | 137 (110 to 277) | 36 | 0 · 0 | 440 / 420 / 179 (5) |
| cpu4 | repeat-expired | V2 | 9 | 347 (285 to 488) | 353 (3) | 123 (98 to 154) | 36 | 0 · 0 | 339 / 321 / 122 (5) |
| cpu4 | repeat-expired | V3 | 9 | 423 (296 to 503) | 369 (6) | 128 (108 to 273) | 36 | 0 · 0 | 322 / 302 / 119 (5) |
<!-- /gen:main2027 -->

On `repeat`, the current season draws from the store with no request before content
drawn, so there is no render phase to compute. One V1 cold run took 2,983 ms; it is in
the slowest column, and the cell's median is 473 ms.

## 6. V0 against the live site

<!-- gen:sanity -->
| scenario | profile | load mode | content drawn live / V0 | document first byte live / V0 | data arrived live / V0 | render phase live / V0 | long tasks before content drawn, summed, live / V0 |
|---|---|---|---|---|---|---|---|
| teams-2026 | direct | cold | 1,350 / 1,053 | 201 / 10 | 861 / 491 | 498 / 550 | 413 / 475 |
| teams-2026 | direct | repeat | 698 / 480 | 56 / 3 | 250 / 102 | 390 / 365 | 358 / 330 |
| teams-2026 | direct | repeat-expired | 607 / 507 | 65 / 2 | 165 / 94 | 432 / 399 | 328 / 322 |
| teams-2026 | cpu4 | cold | 3,363 / 2,860 | 214 / 9 | 1,303 / 932 | 2,002 / 1,900 | 2,168 / 2,082 |
| teams-2026 | cpu4 | repeat | 2,018 / 1,850 | 98 / 3 | 410 / 330 | 1,536 / 1,474 | 1,472 / 1,399 |
| teams-2026 | cpu4 | repeat-expired | 2,151 / 2,015 | 56 / 5 | 351 / 297 | 1,800 / 1,714 | 1,653 / 1,580 |
| teams-2027 | direct | cold | 867 / 506 | 195 / 7 | 794 / 421 | 105 / 80 | 55 / 53 |
| teams-2027 | direct | repeat | 214 / 194 | 52 / 2 | – / – | – / – | 0 / 73 |
| teams-2027 | direct | repeat-expired | 257 / 189 | 54 / 3 | 183 / 114 | 67 / 65 | 0 / 0 |
| teams-2027 | cpu4 | cold | 1,574 / 1,147 | 187 / 7 | 1,143 / 793 | 380 / 327 | 516 / 498 |
| teams-2027 | cpu4 | repeat | 781 / 665 | 85 / 3 | – / – | – / – | 442 / 409 |
| teams-2027 | cpu4 | repeat-expired | 663 / 488 | 57 / 2 | 372 / 225 | 291 / 263 | 147 / 127 |
<!-- /gen:sanity -->

The local build behaves like the live one apart from the site address's network time:
the document's first byte (about 200 ms cold live against under 10 ms locally) and the
scripts move the data's arrival earlier by about 370 ms cold and 70 to 150 ms on the other
load modes, while the render phase agrees within −33 to +52 ms on `direct` (V0 550, 365,
399 against live 498, 390, 432) and within 6% with the CPU slowed 4x, and the long tasks
before content drawn agree within about 60 ms on `direct` and 90 ms with the CPU slowed.
So the local render figures carry over to the live site.

## 7. Derived: the past-season row of the report's table

Network inputs measured on the live site in these runs:

<!-- gen:network -->
| file, load mode (live site, `direct`) | runs | request start to end, median | wait (sent to first byte), median | transfer (first byte to end), median | slowest |
|---|---|---|---|---|---|
| `team_years/2026` (624 KiB), cold | 9 | 168 | 75 | 100 | 261 |
| `team_years/2026`, repeat-expired (from the HTTP cache) | 9 | 1 | 0 | 1 | 6 |
| 2027 top-100 file (11 KiB), cold | 9 | 88 | 83 | 4 | 184 |
| 2027 top-100 file, repeat-expired (from the HTTP cache) | 9 | 1 | 0 | 0 | 1 |
<!-- /gen:network -->

The derivation follows the report's details, section 2.2, and replaces only the render
part with what was measured here. Fixed inputs from there: page code ready 394 to 432 ms
cold (with change 1's smaller script set), the index at about 400 ms cold with change 2's
head script, a data request's wait 83 ms, a small file's transfer 10 to 30 ms, the
semi-warm reference 160 to 200 ms (the current-season team page's repeat load, which
includes its own render of 16 to 22 ms), 128 ms more on a new connection. Semi-warm and
repeat assume choice 2.4.1 (b), drawing from the stored copy, and change 3. Derived, not
measured:

<!-- gen:derived -->
Measured render parts (medians, `direct`, local builds): V2 (visible tab only, CSV on click: change 1 as section 2.3 describes it) render phase cold 139 ms, repeat-expired 154 ms, from the stored copy on `repeat` (index arrived to content drawn) 91 ms; V3 cold 39 ms, repeat-expired 43 ms, from the stored copy 23 ms. Measured on the live site: `team_years/2026` request start to end 168 ms cold (on the connection the index had opened); on `repeat-expired` it came from the browser's HTTP cache (1 ms), so it is no network input.

| load mode | 2.4.7 (a): no small first file, change 1 (render the visible tab) | 2.4.7 (b): a top-100 file for the season |
|---|---|---|
| cold | 400..432 + 168 (the full file, live, cold) + 139 = 707 to 739 | 400..432 + 83 + 10..30 + 39 = 532 to 584 |
| semi-warm and repeat, open connection (2.4.1 (b)) | (160..200 − 16..22) + 91 = 229 to 275 | (160..200 − 16..22) + 23 = 161 to 207 |
| semi-warm and repeat, new connection | + 128 = 357 to 403 | + 128 = 289 to 335 |
| in-site (season chosen on the Teams page, index in memory) | 168 (the full file on the open connection, live) + 154 = about 322 | 83 + 10..30 + 43 = 136 to 156 |
<!-- /gen:derived -->

- **Cold, (a)**: the full file's 168 ms (on the open connection the index had used) stays
  on the path, and the visible table renders over 3,666 rows.
- **Semi-warm and repeat, (a)**: drawing the stored whole season costs about 91 ms
  (reading 3.7 MB from the store and rendering), against 23 ms for a stored top-100 file.
- **In-site** is a season chosen on the Teams page, first visit to that season, index in
  memory; it was not measured as a move.
- **With the CPU slowed 4x** (not part of the report's table): V0 to V2 brings the repeat
  load from 1,850 to 594 ms locally, and V3 to 373 ms; cold from 2,860 to 1,247 and 777 ms
  (section 3).

## 8. What this does not show

- **A hidden tab's cost when it is opened.** V1 to V3 load the chart code and render the
  Bubble Chart (3,666 points and 11 icon files for 2026) and Figures only when the tab is
  opened; that wait was not measured.
- **The variants are not production code.** V1 mounts only the showing tab and unmounts it
  when another is chosen; a production version would likely keep opened tabs. V2 builds
  the CSV with react-csv's internal `buildURI`. V3 reads its first file from the local
  server through a helper written for the test, with no network time; a production file
  would come from the data address (through the index for the trailing season, under
  `hist/` for older seasons), and its request is added in section 7, not measured.
- **Changes 2 and 3 are not in the variants**: the repeat loads still ask the index before
  the store. The derivation takes their effect from the report's figures.
- **After content drawn**, V3 still reads and renders the whole season; that later work,
  which a slow phone feels, was not measured.
- **The site address's network time** is absent from the local cold figures; the
  derivation uses the report's measured inputs for it.

## 9. What the report should carry

Row: `| teams, past season | 550 / about 230 to 275 with 2.4.7 (a), 160 to 210 with (b) | 1,264 / about 710 to 740 with (a), 530 to 585 with (b) | 535 / as semi-warm | not measured / about 320 with (a), 135 to 155 with (b) |`

Sentences: "Of the 362 to 451 ms the past-season Teams page renders after its data
arrives, about 70% is the hidden tabs (strand H, local builds: 255 to 377 ms of 365 to
550); the visible table over 3,666 teams is about 90 to 155 ms, about 45 ms of it inflate
and parse. With a top-100 first file the first view renders in 23 to 43 ms. On a new
connection the semi-warm figures become about 360 to 400 ms with (a) and 290 to 335 ms
with (b). On an open connection (b) is under 250 ms and (a) is at its edge; on a new
connection neither is."
