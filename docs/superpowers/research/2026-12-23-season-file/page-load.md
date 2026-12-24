# The contained page-load measurement of the season-file build

The [season-file design](../../specs/2026-12-23-season-file-design.md) ships its pages (ship
2) only when no page is slower. This measurement shows it before ship 2, inside the
container: the page-load harness's runner
([run.js](../2026-12-11-page-load-performance/harness/run.js)) loads the page suite's test
export from its fake site and data address (`frontend/tests/pages`), the earlier build's
pages over the fixture files written under `embedded`, against the new build's pages over
each of the two file states, for every entry path of
[the design's table](../../specs/2026-12-23-season-file-design-details.md#every-entry-path-seen-in-the-readers-after-the-design).
It sees added stages and held draws. It cannot see the edge: after ship 2 the live harness
measures the same cells against the real data address.

## Terms

- **File states** (`FILE_STATES` in `contained.mjs`): `embedded`, the files as production
  serves them from ship 2 until ship 3 (every event and team file carries the old fields;
  past seasons' always will), where the new build draws an event file from its own fields;
  and `left_out`, the files after ship 3, where it joins each live season's event file with
  its season figures file. The earlier build always reads `embedded` files (it cannot draw
  the others). Each run times the earlier build between the new build's two states, the
  order turned round every other run.
- **Cell**: an entry path, a load mode and a network profile.
- **Load modes**: `cold` (a new browser context, the page clock at the fixtures' T0);
  `inside` (a reload with the clock 30 s on: the fresh period, the hint current); `after` (a
  reload with the page's clock 61 s on: the hint expired, and for a settled or past page its
  stored copy drawn and checked behind it). A **move** is timed from the visitor's step on a
  page loaded cold: a router move as a click on a link makes it, or a choice in the team
  page's season menu or in Compare's team menu. `warm` is Compare's chart after a reload
  61 s on, its stored copies drawn.
- **Profiles**: `broadband` (40 ms, 50 Mb/s) and `phone` (150 ms, 9 Mb/s, the processor four
  times slower), the runner's own.
- **The open case**: the season figures file answered 150 ms after the event file on the
  unsettled event's cold load, the fake data address holding its answer (`waitMs`).
- **The compatibility pass**: the earlier build loads every page over the `embedded` files
  and over today's files (the same fixture state without the season figures and team
  figures files) and must draw the same text in the page's main column.

## The cells

| Cell | Address in the fixtures | Modes | Design's row |
|---|---|---|---|
| `event-live` | `/event/2027aaa` | cold, inside, after | unsettled event, cold, hint absent, expired, current |
| `match-live` | `/match/2027aaa_qm1` | cold, inside, after | the same, match |
| `event-settled` | `/event/2027bbb` | cold, inside, after | settled event of a live season, cold (the probe) and warm |
| `event-past`, `match-past` | `/event/2024casj`, `/match/2024casj_qm1` | cold, inside, after | past season, cold and warm |
| `team-254` | `/team/254` | cold, inside, after | current-season team page, any load |
| `ev-ev`, `ev-match`, `match-ev` | from `/event/2027aaa` or `/match/2027aaa_qm1` | move | clicks between event and match pages |
| `team-ev` | `/team/254` to `/event/2027bbb` | move | team page to event |
| `teams-team` | `/teams` to `/team/254/2027`, the pointer resting 150 ms on the link, then a click (timed from the click) | move | a click from a page that loads none of the event file readers: the intent read needs the readers' chunk |
| `team-summary` | `/team/254`, season menu "Summary" | move | team page to the Summary view |
| `compare`, `compare-warm` | `/compare#all-time`, team 254 chosen | move, warm | Compare chart, cold and warm |
| `teams-compare` | `/teams` to `/compare#all-time`, team 254 chosen | move | Compare by a click |
| `stored-before` | `/event/2027bbb`, loaded cold by the earlier build, then opened 61 s on by the build measured in a new tab with the browser's cache emptied (the store and hints kept), over the `embedded` files | after | a stored event file with the old fields and no stored season figures file (a browser that visited before ship 2); each build fetches and compiles its own code, as a returning visitor does after a deploy (timed from the earlier build's cache, the earlier build paid for no code and the new build for all of it, 500 ms on `phone`) |
| `home`, `teams`, `events`, `records`, `team-254-2024` | their addresses | cold | the pages the design leaves alone, as a check |

The Matches page has no cell: the fixture seasons hold no Upcoming file, so the page never
draws its list there; the design adds nothing to it.

The cells, their predicates for content drawn and the requests each should send are in
[scenarios.js](../2026-12-11-page-load-performance/harness/scenarios.js) (`CONTAINED`,
`CONTAINED_MOVES`, `OPEN_CASE`, `STORED_BEFORE`); the runner is
[contained.mjs](../2026-12-11-page-load-performance/harness/contained.mjs).
`frontend/tests/pages/harnessTarget.test.mjs`, in the page suite, runs every cell once in the
browser and holds its requests to the design's table for the build the export is (the new
build is the one whose code reads `season_figures`), together with the runner's address
setting, the pass rule and the token matching.

## The pass rule

From [the plan](../../plans/2026-12-23-season-file-plan.md#verification): a cell passes when
the new build's median of 7 runs is at most the earlier build's median plus the larger of the
two builds' interquartile ranges in that cell, and the page suite shows no added stage. A run
whose content was not drawn fails its cell. The open case is reported with its held wait, not
judged. A failing cell is run again on an idle processor (`--cells <id>`); if it still fails,
ship 2 waits for the cause to be fixed.

Run by run as well: the two builds' loads of one run number are a pair, and the table gives
for each cell the pairs in which the new build was slower and their median difference. A cell
slower in at least 6 of 7 pairs by a median above 5 ms is a **consistent cost** (`COST`,
`consistentCost`), whatever the pass rule says: a spread as large as the cost widens the
rule's bound past it. Both file states are judged; a consistent cost in either holds ship 2.

## Running it

From the repository root, once the readers are merged into the joined branch:

```
node docs/superpowers/research/2026-12-11-page-load-performance/harness/contained.mjs --new HEAD
```

`make page-load-contained NEW=<commit>` (or `NEW_OUT=<dir>`, and `EARLIER=<commit>`) in
`docs/superpowers/rig/deploy` runs the same command.

- `--earlier <commit>` defaults to the merge base of `origin/cph-staging` and `HEAD`, the
  build without the readers. `--new <commit>` names the new build; `--new-out <dir>` takes an
  export already built for the fake data address instead (`frontend/out` after
  `yarn test:pages`). Without either, only the earlier build runs (the compatibility pass,
  the earlier build over the `left_out` files once, and its cells).
- Each commit's test export is built once (`yarn export` with the page suite's six settings)
  into `.git/page-load-exports/<sha>/out` in the repository's common git folder and kept; the
  frontend's `node_modules` is hard-linked into the build's source, which is removed after.
  An export takes a few minutes and up to about 3 GB; the runner waits while the container's
  memory in use is above 11 GB. `--export-cpus 0,1` keeps the export on two processors.
- The fakes' ports (6245, 6247, 6248) are the page suite's: the measurement and
  `yarn test:pages` cannot run at once.
- Records, one JSON file a run and mode, go to `harness/data/contained/<time>/` (not kept in
  the repository).
- `--runs`, `--profiles`, `--cells` and `--states` (`embedded`, `left_out`) narrow a run.

## Traps

- **Timings need an idle processor.** The runner prints the load average and the
  container's processor quota above its table; figures taken under load say nothing about
  the builds, only that the harness runs. The page-load assessment's runs were also
  disturbed by a second browser; keep one runner at a time.
- **The emulated latency is a floor, not an addition**
  ([page-load assessment, details](../2026-12-11-page-load-performance/page-load-performance-details.md#cold-broadband-and-why-the-main-report-does-not-compare-it-with-direct)):
  Chromium holds each request's first byte to at least the profile's latency and adds
  nothing to connection setup. The open case's 150 ms hold therefore overlaps the profile's
  40 or 150 ms rather than adding to it.
- **Scripts are served compressed, as the real site serves them.** The real site answers
  scripts, pages, stylesheets and JSON with zstd to a browser that offers it (Chromium does,
  on `127.0.0.1` too), br or gzip to one that offers only those, and fonts and images as
  they are (seen Thu 2026-12-24). The fake site does the same for the measurement
  ([siteOptions.mjs](../2026-12-11-page-load-performance/harness/siteOptions.mjs), the
  option `compress` of `frontend/tests/pages/fakeSite.mjs`), at the levels whose sizes
  matched the real site's bytes, from bodies compressed before the first request. Served
  uncompressed, as before Thu 2026-12-24 14:00 PT, a script's added bytes cost the `phone`
  profile several times what they cost a visitor: a cold load on `phone` took about 1,450 ms
  for the match page uncompressed and about 870 ms compressed.
- **The paired-run rule flags identical builds.** The earlier build timed against itself
  (Thu 2026-12-24, 16:31 to 16:41 PT, 7 runs, 38 cells, compressed) had two cells flagged as
  a consistent cost (`event-past` cold phone +26 ms, `ev-match` move phone +15 ms) and two
  failing the pass rule. A cell flagged in one run and not in the next is that noise; a real
  cost shows in both runs and in a longer run of the cell.
- **No edge location.** The fakes answer at once from memory; the live harness's traps of
  edge location and edge copies (the same assessment) do not arise here, and neither does an
  edge miss except the one the open case models.
- **The page clock.** Fixture windows are dated around the fixtures' T0 (Sat 2026-12-12), so
  every page runs with its `Date` shifted to T0 (and 30 or 61 s on for the reloads), the
  offset kept in the tab's session storage across reloads. Playwright's clock, which the page
  suite installs, cannot be used here: it also answers `performance.now()` from its own
  count, which runs on across the tab's documents, so a reload's content drawn read from it
  came out several seconds late. Timers and `performance.now()` stay real.
- **The store's head start.** On a loaded or throttled processor the browser store often
  misses its head start (20 to 150 ms), and a reload then sends the cold load's requests
  too (the store and the network race). Such requests are allowed in the reload modes'
  request check; they also make those cells slower and wider on a busy machine.

## Results

**Ship 2's build, both file states** (Thu 2026-12-24, all cells, 7 runs, earlier build
`a50831e6`, load average 0.2 to 1.4 on 8 processors). The ship 2 review's build `55c0fdf0`
(05:56 to 06:27 PT): consistent costs only in `teams-team`
(phone +121 and +126 ms, broadband +54 and +31 ms: the intent read waited for its readers'
chunk), `events` cold phone (embedded, +15) and `match-past` after phone (embedded, +11). With
the readers' chunk loaded ahead (`facc002c`, 06:51 to 07:24 PT, the flagged cells run again
alone 07:32 to 07:47 PT): `teams-team` +1 ms phone, -3 broadband; the match page on `phone`
stays consistently slower in both states (`match-past` cold +30 and +36 ms, `match-ev` move
+31 and +17, `match-live` inside +34 and +15), with single cells elsewhere flagged in one run
and not the next. Profiled under the phone profile's throttle (`match-past` cold, 10 runs a
series): content drawn +24 to +28 ms; the pages' `_app` script finishes downloading 17 ms
later (4.9 KB more script on the page, 1.4 KB in `_app`, 3.6 KB in the match page's chunk, in
the fake site's uncompressed bytes; 2.2 KB gzipped) and the page's own work before its read
takes about 10 ms more; the season figures file (2 KB) arrives inside the event file's
transfer and is not on the path.

**Ship 2's build served compressed** (`aa652b01` against `a50831e6`, Thu 2026-12-24, load
average 0.8 to 1.2 on 8 processors). Two runs of 7 (15:57 to 16:12 and 16:12 to 16:27 PT)
of the match cells and the cells nearest their bounds: the match page's loads that were
consistently slower uncompressed are not (`match-past` cold phone +1 and -1 ms embedded, -1
and -5 left_out; `match-live` inside phone -9 and +29 embedded, -15 and +15 left_out).
Cells flagged in both runs: `event-live` cold phone embedded (+12, +23), `team-254-2024`
cold phone embedded (+20, +19) and `match-ev` move phone left_out (+45, +26); others in one
run only, as in the earlier build timed against itself. Those cells and the match page's,
21 runs on `phone` (16:41 to 16:58 PT): no cell slower in 18 of 21 runs, all pass the rule;
the median differences +3 to +13 ms embedded and 0 to +22 ms left_out, the new build slower
in 10 to 16 of 21. Profiled (10 runs a series) the costs have no single place: the second
request of the event file's stage (the season figures file, which the event file shares
the profile's bandwidth with) ends the event file's transfer 1 to 4 ms later, and the match
page's added script is 1.4 KB compressed (0.5 KB in `_app`); the match-to-event move's CPU
time before content drawn is the same in both builds.

**Before the readers.** The earlier build (`341cbe3a`)
alone, one run on `broadband`, Wed 12-23 15:20 PT, under a load average of 34 in a
container of 8 processors, the runner held to two of them. The timings of that run are
not evidence and are not given here; it showed the following.

- **Compatibility pass**: the earlier build drew all 11 load cells with the same text over
  the `embedded` files as over today's.
- **The earlier build over the `left_out` files**: `event-live`, `match-live` and
  `event-settled` were never drawn (the event files lack `year` and `epa.norm`); the
  past-season pages, the team page and the pages the design leaves alone were drawn. This is
  why the earlier build is measured over the `embedded` files only.
- **Requests**: every cell's requests were as the design's table gives them, except one
  `match-past` cold run that was not drawn within 45 s and sent only the index; run alone
  three times afterwards it drew each time with the designed requests. Under the pass rule
  such a run fails its cell, which is then run again on an idle processor.
