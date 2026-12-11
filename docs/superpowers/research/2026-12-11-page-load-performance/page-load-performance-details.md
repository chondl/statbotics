# Page load performance: details

Support for [page-load-performance.md](page-load-performance.md), sectioned like it. The
main report can be read without this file; this file holds the arithmetic behind the
decided design's load times, code references, the tables the main report shortens, and
method detail. Terms are the main report's. Short names for sources: "snapshot section
N" is the harness summary [D-snapshot-of-A-figures.md](orchestration/results/D-snapshot-of-A-figures.md)
(identical to A, [A-measurements.md](orchestration/results/A-measurements.md)); B is
[B-code-paths.md](orchestration/results/B-code-paths.md); C is
[C-delivery.md](orchestration/results/C-delivery.md); G is
[G-latency.md](orchestration/results/G-latency.md); H is
[H-teams-past-season.md](orchestration/results/H-teams-past-season.md); the ledger is
[progress.md](orchestration/progress.md).

## 2. The decided design

### 2.1 Sources of the decisions

Each change is a ledger entry of Fri 12-11: changes 1 and 2 at 11:20 PT; change 3 at
11:30; change 4 at 14:40; change 5 at 14:50, 15:00 and 15:05, corrected for team pages
in the entry after 14:45; change 6 and change 7 in the entry marked 14:29; change 8 at
14:45 and 14:36; change 9 and the accepted complexity in the coordinator's message of
about 15:15 PT. Today `getTeamYear` awaits `team/{n}` and checks `hasTeamYear` before the
season read (`frontend/src/api/team.tsx:89-99`); `team/{n}` also supplies the team's own
data, the seasons of the year menu and the last active season
(`frontend/src/pagesContent/team/main.tsx:62-70`); `team_to_events` is 19,611 B for all
teams, so about 2 KiB more per part (derived, by 11). 2026 has a per-team season file
(`v2/team/254/2026.{hash}.bin`) and 2027 none; why is not known. The store's order today: `ttlForYear` awaits `isLiveYear`, which returns
at once for 2027 and otherwise reads the index to compare with `trailing_year`
(`frontend/src/api/storage.tsx:46-49`, `frontend/src/api/core/reader.ts:120-124`);
`readPreparedOnce` looks in the store only after (`storage.tsx:79-83`). `CURR_YEAR` is
2027 (`frontend/src/constants.tsx:27`). A team's record holds its ranks
(`backend/src/db/models/team_year.py:74-94,143-176`). The 36 KB of change 8 is about
400 KB divided by 11. For change 6: every build renames its script files (no
`generateBuildId` in `next.config.js`); whether a deploy today removes the previous
build's files was not tested (believed yes); the 15 merges on 7 days are the 90 days to
Fri 12-11. Icons today (B, "Teams" and the cache table, `icons.ts:12-20`; C): loaded after
content drawn, sent `max-age=86400` with ETag and Last-Modified, kept in memory for the
visit, decompressed and parsed in script on every visit; the "not modified" answer after a
day was read from headers and code, not exercised in a browser. "About 270 icons each on
average" is the owner's figure (ledger 14:40 PT). The definition of an unsettled event
(48 hours, for the season-wide views too, decided by the owner Fri 12-11), the use of a
copy inside its minute (change 5) and the conditional read of fixed-address files (change
7) are the rulings told to the owner. Change 10, a top-100 first file for each past
season, was decided by the owner at about 16:10 PT. 1.7 MB is the 5 icon files
of the first ten 2027 rows; 4.3 MB is 4,335,082 B for the 11 files of 2026, pulled by the
hidden bubble chart on `teams-2026` and event pages (`harness/b-event-icons.txt`).

### 2.2 The arithmetic behind the load times

All figures are derived from medians measured in the browser on `direct` at the Los
Angeles location, morning build. Inputs:

| input | value, ms | source |
|---|---|---|
| D, document to first byte on a new connection | about 200 (163 to 239 per focus scenario) | snapshot section 2, cold TTFB medians |
| D', document to first byte on an open connection | 72 | G 1.7 (`repeat` document) |
| S, script phase, smallest set today | 154 to 192 (home, match) | section 5 |
| X, execute and hydrate | about 40 (33 to 51) | section 5 |
| C, data address connection setup | 110 to 120 | G 1.3 (110, pooled); snapshot section 8 (120, cold `direct`) |
| W, a data request's wait on an open connection | 83 | G 1.2 |
| T, a data file's transfer, first byte to end | 10 to 30 | snapshot section 4 (a few ms for files of a few KiB, about 50 ms for 93 KiB on `broadband`); the range of the report's first derivation |
| I, the index alone on an open connection | 66 to 68 | snapshot section 9 |
| P, inflate and parse plus render, one view | home 7 + 21 = 28; match 9..14 + 29..35 = 38..49; teams-2027 1 + 68 = 69; team 16 to 22 | section 5 |
| M, the store-drawn reference | 158 to 179 (all runs), 153 to 177 (Los Angeles only); taken as 160 to 200 | current-season team page, `repeat` load, section 4 |
| N, the in-site route change | 69 − 33 = about 35 to 40 | event → match 65 to 69 less the match render 29 to 35 |

M is a load that asks for the document (D'), runs the cached scripts, reads the store and
renders the team page (16 to 22). So **K, page code ready with HTML and scripts cached and
no document request**, is M − D' − team render = 160..200 − 72 − 16..22 = 66 to 112,
taken as about 70 to 110. The event page's P is taken as the match page's (not measured).

**Fresh page, semi-warm load, open data connection** (changes 2, 6, 7: the head script in
the kept HTML sends the conditional request at once): the data arrives at W + T = 93 to
113 ms, the code is ready at 70 to 110, so content drawn is about max + P:

- home: 93..113 + 28 = 121 to 141, given as 120 to 145;
- event, match: 93..113 + 38..49 = 131 to 162, given as 130 to 170;
- teams, current season: 93..113 + 69 = 162 to 182, given as 160 to 190.

**Fresh page, semi-warm load, new data connection:** add C to the request, 203 to 233 ms
to the data: home 231 to 261 (given 230 to 265), event and match 241 to 282 (240 to 290),
teams 272 to 302 (270 to 310). 0-RTT, turned on since, is believed to take about one
round trip (32 ms) off a resumed connection; not counted.

**Fresh page, reload, open connection** (the document is asked for again): the head
script starts at D' = 72; data at 72 + 93..113 = 165 to 185; code ready 72 + 70..110 =
142 to 182; content drawn max + P: home 193 to 213 (given 195 to 220), event and match 203
to 234 (205 to 240), teams 234 to 254 (235 to 260). After the connection has closed, the
document costs D instead of D': + 128.

**Fresh team page, current season, with changes 8 and 9.** Two data request stages: the
team's season part (fixed address, conditional) with `team/{n}` alongside, then the event
files in parallel (events in progress at fixed addresses; settled events from the store,
or through the index, which the head script can ask for at the start and which arrives at
I = 66 to 68, before the first stage ends). Taken as change 9 states it: `team/{n}` is
requested in the first stage. Each stage costs W + T = 93 to 113; team render 16 to 22.

- Semi-warm within 4 h, open connection: 2 × (93..113) + 16..22 = 202 to 248, given as
  200 to 250 (code ready at 70 to 110 is earlier). A team with no event entered needs
  only the first stage: 93..113 + 16..22 = 109 to 135.
- New data connection: + C 110..120 = 312 to 368, given as 310 to 370.
- After 4 h: D + C + 2 × (W + T) + render = 200 + 110..120 + 186..226 + 16..22 = 512 to
  568, given as 510 to 570.
- Reload, open connection: D' + 2 × (W + T) + render = 72 + 186..226 + 16..22 = 274 to
  320 (code ready 142 to 182 is earlier), given as 275 to 320.
- In-site from teams: N + 2 × (W + T) + render = 35..40 + 186..226 + 16..22 = 237 to 288,
  given as 235 to 290.
- Cold: the first stage sent by the head script at the document's first byte, D + C + W +
  T = 403 to 433; the event files need the page's code (394 to 432) to read the part, so
  they start at 403 to 433 and arrive W + T later, 496 to 546; plus render: 512 to 568,
  given as 510 to 570.
- Left out: the main-thread work and awaited store writes between the stages (2 to 18 ms
  per awaited write on `direct`, 6.12), and the edge re-check (R below), up to about
  90 ms for each stage whose copy has expired.
- If `team/{n}` could not be requested without the index and the team part file, its own
  chain would be index, part file, `team/{n}`: on a semi-warm load the part file is in
  the HTTP cache, so `team/{n}` arrives at 66..68 + 1 + 93..113 = 160 to 182, before the
  event files, and changes nothing; cold, it arrives at about 400 + 2 × (93..113) = 586
  to 626, about 90 ms after the event files, so the cold figure would be about 600 to
  650.

**Settled team page, current season (off-season), with changes 8 and 9:** semi-warm from
the store as below (90 to 130); in-site on a first visit, the part and events on
versioned addresses behind the index, which is in memory: as the fresh in-site, 235 to
290; cold: the index at about 400, the part when the page's code is ready, 400..432 + W +
T = 493 to 545, then the event files, + 93..113 = 586 to 658, plus render 16..22 = 602 to
680, given as 600 to 680.

**Settled page, semi-warm load** (changes 3, 5, 6: no request before content drawn, any
connection): K + P without inflate, since the store holds parsed data:

- home off-season: 70..110 + 21 = about 90 to 135 (not in the main table: home is fresh
  while events are on);
- event, match: 70..110 + 29..35 = 99 to 145, given as 95 to 150;
- team, current season, off-season: M − D' = 160..200 − 72 = about 90 to 130.

Reload: + D' 72: event and match about 170 to 220; team 160 to 200 (M itself). In-site
with the copy in the store: N + store read (not measured) + render: event and match about
35..40 + 29..35 = 64 to 75 plus the store read, given as about 70 to 90; with the file
already in memory, measured 65 to 69. The background check of a settled page's file
version comes after content drawn and is not counted.

**Fresh page, in-site:** N + W + T + P: home 35..40 + 93..113 + 28 = 156 to 181 (given 155
to 180); event and match 35..40 + 93..113 + 38..49 = 166 to 202 (165 to 200); teams 35..40
+ 93..113 + 69 = 197 to 222 (195 to 220). Event to match stays about 70 when the event file
read for the event page is still current in memory. These are the case where the copy
has expired or is absent (change 5).

**Fresh page inside its data's minute** (change 5: a copy inside its 60 s lifetime counts
as current, no data request). Reload: D' + K + render from the store (no inflate): home
72 + 70..110 + 21 = 163 to 203 (given 165 to 205); teams, current season 72 + 70..110 + 68
= 210 to 250; event and match 72 + 70..110 + 29..35 = 171 to 217 (170 to 220); team M
itself, 160 to 200. In-site: N + render, plus a store read where the copy is not in memory
(not measured): home 35..40 + 21 = 56 to 61 (given 55 to 80); teams 35..40 + 68 = 103 to
108 (105 to 125); team 35..40 + 16..22 = 51 to 62 (50 to 65); event and match 35..40 +
29..35 = 64 to 75 (65 to 75; 65 to 69 measured, event to match).

**The owner's common paths within a visit** (in-site, open connection, edge copies
current; the season part and `team/{n}` requested together, one round = W + T = 93 to 113):

- event → one of its teams: N + W + T + team render = 35..40 + 93..113 + 16..22 = 144 to
  175, given 145 to 175 (the event file in memory; the team's other events' files, if not
  held, are a second round: + 93..113 = 237 to 288, given 235 to 290);
- that team → back to the same event: N + event render (taken as match's) = 35..40 +
  29..35 = 64 to 75;
- back to the same team inside the minute: N + team render = 51 to 62, given 50 to 65;
- event → a different team: `team/{n}` is that team's own file, so one round even when
  its season part is in memory (change 9 still reads `team/{n}`): 144 to 175. A season part
  holds every team of its thousand-number range; 11 parts cover the season;
- after the minute: one round of conditional requests: team page 144 to 175 if it
  re-checks its held event files at once with its season part, 237 to 288 if it waits for
  the season part first; event page N + W + T + P = 166 to 202. Range given 145 to 200.

Against the coordinator's estimates given to the owner: "about 150 to 210 ms for a step
needing one round" against 145 to 200 here; "roughly 70 to 150 ms for a step needing none"
against 50 to 75 here (route change and render only; the store read, where needed, is not
measured). The coordinator's "none" for a different team whose season part is in memory
does not hold under change 9 as stated, since `team/{n}` is still read.

**Cold** (no HTML, no store copy, new connections): page code ready D + S + X = 200 +
154..192 + 40 = 394 to 432.

- Fresh page, fixed address sent by the head script at the document's first byte: D + C
  + W + T = 200 + 110..120 + 83 + 10..30 = 403 to 433. Content drawn at max + P: home 431
  to 461 (given 430 to 460), event and match 441 to 482 (440 to 480), teams 472 to 502
  (470 to 500).
- Settled page, versioned address behind the index: the index arrives at D + C + W = about
  400; the data file needs the page's scripts, so it starts at 400 to 432 and arrives
  W + T later, 493 to 545; plus P: event and match 531 to 594, given as 530 to 595.

**Past-season Teams page** (H section 7, settled). H's semi-warm figures assume a document
request on an open connection (they start from M); under change 6 the document is not
asked for, so the semi-warm load is H's figure less D' 72, and the reload is H's figure.
The decided design is change 10 (right column); the left column is what the page would
have been with change 1 and without change 10:

| case | without change 10 (change 1 alone) | with change 10 (a top-100 file per past season) |
|---|---|---|
| semi-warm load (H's open figure − 72) | 229..275 − 72 = 157 to 203, given 155 to 205 | 161..207 − 72 = 89 to 135, given 90 to 135 |
| reload, open connection (H) | 229 to 275 | 161 to 207 |
| reload, new connection (H, + 128) | 357 to 403 | 289 to 335 |
| in-site, a season chosen (H) | about 322 | 136 to 156 |
| cold (H) | 707 to 739 | 532 to 584 |

H's render parts were measured on local builds (V2 without change 10, V3 with it); its
network parts are the inputs above and the live `team_years/2026` request, 168 ms cold.
With the CPU slowed 4x and no site network time (H section 3): repeat 594 ms without
change 10 and 373 ms with it; cold 1,247 and 777 ms.

**After 4 hours** (the browser no longer keeps the HTML; the document on a new connection,
D = 200, and the data connection new too):

- settled page: D + K + render from the store: event and match 200 + 70..110 + 29..35 =
  299 to 345, given as 300 to 345; team 200 + (M − D') 88..128 = 288 to 328, given as 290
  to 330; past-season Teams with change 10 = H's new-connection figure, 289 to 335.
  Range over the settled rows: about 290 to 345.
- fresh page: the head script sends the request at the document's first byte, D + C + W +
  T = 403 to 433; code ready D + K = 270 to 310; content drawn max + P: home 431 to 461,
  event and match 441 to 482, teams 472 to 502 (the cold figures): about 430 to 500.
- fresh team page: 510 to 570, above.

0-RTT may take about 32 ms off each new connection; not measured, not counted.

**R, the edge re-check of a fixed-address file.** W is the wait for a cache hit. A
fixed-address file lives 60 s at the edge; the first request after it expires is
revalidated: 151 ms against 62 ms for a hit (C section 2; 17 of 24 requests spaced 70 s),
R = about 89, taken as 90. Fresh rows for the first reader after expiry: semi-warm within
4 h, open 120..190 + 90 = 210 to 280, new 230..310 + 90 = 320 to 400; reload 195..260 + 90
= 285 to 350; in-site 155..220 + 90 = 245 to 310; cold and after 4 h 430..500 + 90 = 520
to 590. Under the owner's assumption of usage clustered by edge location (ledger
14:40 PT), another reader has usually asked within the last minute during an event, so the
hit is the usual case; not measured.

**Reload on a closed connection:** + (D − D') = + 128: settled event and match 170..220 +
128 = 298 to 348, team 160..200 + 128 = 288 to 328: about 290 to 350.

**Where these differ from the figures given to the owner in conversation.** Fresh page,
fixed address, open connection: 120 to 190 here against "about 145 to 185". Index then
data, open connection (no longer the decided path for fresh first views): the data file's
request needs the page's code, ready at 70 to 110, so K + W + T + P = 70..110 + 93..113 +
28..69 = 191 to 292, about 190 to 290, against "about 210 to 250". In-site to a fresh page with one
request: 155 to 220 here, against "about 70 to 160": that range left out the route change
(35 to 40 ms) and the render; about 70 holds only with the data in memory. A new data
connection adds C, 110 to 120, as given. Settled page before the HTML was kept: 160 to
200 for the team page as given, 170 to 220 for event and match once their render is
counted. The fresh page's wait "about 320 to 380 with an open connection, 490 to 550
new" of the ledger's 14:50 entry assumed the HTML asked for and the data read after the
scripts; under changes 2, 6 and 7 it is replaced by the rows above. The team page with
change 9: "roughly 200 to 250 ms for a returning visitor with the connection open" agrees
(202 to 248); "about 200 to 250 ms less on a cold load" does not: 510 to 570 against the
900 to 1,000 of the chain without change 9 is about 390 to 430 ms less, and against
today's measured 1,160 to 1,185 about 600 ms less.

**A page with its first view and styles in the HTML** (not done, by the owner's
decision), from Los Angeles: D plus the HTML's own transfer and a paint (about 20; in the
blog's cold runs the content was in the page 12 to 21 ms after the first byte): about 220
at the median D of 200, 185 to 260 across the scenarios' D. Not measured. The blog's cold
runs (all five from Dallas) had first byte 239, content in the page 253 and the
render-blocking stylesheet ending at 357 before the paint at 388 ms (medians;
[harness/d-blog-cold.txt](harness/d-blog-cold.txt), script
[d-blog-cold.js](harness/d-blog-cold.js)).

**Lifetimes as they stack:** store 60 s for a live season today (`storage.tsx:45-49`),
kept by change 5 as the lifetime of a fresh page's data; the index and home's files 60 s
at the edge (C section 2); the reader also keeps the index 60 s in memory
(`reader.ts:59-71`). Up to about 60 + 60 s older than the bucket is derived from the two
lifetimes; not observed. A settled page draws from the store whatever the copy's age
(change 5), so the store's expiry does not gate it.

**Other derivations.** The tab code fetch on first open (change 1): one script request on
the open site connection, a wait of about 84 to 85 ms from Los Angeles
([d2-edge-waits.txt](harness/d2-edge-waits.txt)) plus a short transfer; the render on
opening is not known. The head script of change 2, "a few hundred bytes": a connection
hint and one or two `fetch` calls with their addresses, believed (not written). The HTML's
cache header today, `max-age=0, must-revalidate` without a validator: H section 2 (served
as live) and the snapshot's document requests.

**`phone` main thread.** Traced runs against the load runs, median content drawn per
cell: `direct` cold 0.94 to 1.78 times, `phone` repeat 1.23 to 3.25 (snapshot sections 2
and 5). The reference on `phone` is the current-season team page's repeat load, 511 to
588 ms. H's local builds with the CPU slowed 4x: `teams-2026` repeat 1,850 (V0), 594
(V2), 373 (V3); cold 2,860, 1,247, 777 (H section 3).

### 2.3 Zone settings: sources

From the owner's dashboard as relayed by the coordinator, Fri 12-11 about 14:55 to
15:00 PT. Checked from the container at about 15:00 PT: `manifest.bin` and `home/live.bin`
answered `cache-control: public, max-age=14400` with `cf-cache-status` REVALIDATED and
EXPIRED; the data address sent no `alt-svc` (also at about 14:50 PT); plain
`http://statbotics.popcornpenguins.com/teams` answered 200 over HTTP/1.1 with no
redirect. The owner turned on Always Use HTTPS at about 15:02 PT; checked from the
container after, the same address answered 301 to https. The index and home's files are fetched with `cache: "no-cache"`
(`reader.ts:51`), so the browser asks again on every read despite `max-age=14400`.
`curl` saw the live HTML without the Web Analytics beacon; the browser saw it requested
by the HTML parser in every page load (1,548 of 1,548 records that loaded a document,
10,478 bytes, `static.cloudflareinsights.com/beacon.min.js`): Cloudflare likely adds it
only for browsers.

### 2.4 Cost to serve: sources

The site's files: 200 requests and six page loads "never appeared in the invocation
counts" ([calibration](../../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md));
about 300 requests during this assessment recorded no invocation (C section 4). The data
address: R2 behind the cache, no Worker ([BILLING.md](../../rig/BILLING.md), "Cloudflare
Workers"); whether a cache hit is billed as a storage read is "not seen": "Cloudflare's
pricing page does not say" (calibration, "Not seen"). Neither document records an R2
price. The owner's acceptance of the added bucket reads: ledger entry marked 14:29 PT;
usage clustered by edge location: ledger 14:40 PT.

### Change 10: sources

The past-season figures are H's (sections 3, 4 and 7), measured Fri 12-11 13:58 to
14:45 PT on local builds of commit `89a744c` against the live data address. The top-100
file for 2026 is 17,882 B, made by
[make-top100.js](harness/teams-variant/make-top100.js). The publishing rule for past
seasons ([backend/CLAUDE.md](../../../../backend/CLAUDE.md), "Past-year pages: hist blobs
are immutable, so a change moves the year epoch"): `publish_past_year` compares each
rendered page with the object under the year's epoch `e`; when "some page [is] missing or
different", all pages are written under `e + 1` and the manifest moves the year to it
(outcome `advanced`). A new top-100 file is a missing page for every past season, so its
introduction rewrites each past season once under a new epoch; the number of files per
season was not counted. The raw records: 128 MB in
`harness/data` and 25 MB in `harness/latency` (ledger, "Not committed").

## 4. Observed performance

### Edge location of the runs

From [harness/d-locations.txt](harness/d-locations.txt) (script
[d-locations.js](harness/d-locations.js)). A record is off Los Angeles when any response
from the site or data address carried another location in `cf-ray`.

| runs | records off LAX | locations | time (PT, Fri 12-11) |
|---|---|---|---|
| focus, `direct`, per load mode | 23 of 126 | BOS, PDX | 08:19 to 08:34 |
| focus, `broadband`, per load mode | 63 of 126 | BOS, PDX | 08:34 to 08:48 |
| focus, `phone`, per load mode | 48 of 98 | BOS, DFW, SJC | 08:48 to 09:12 |
| other page kinds, `direct`, per load mode | 50 to 52 of 55 | DFW | 09:12 to 09:20 |
| other page kinds, `broadband`, per load mode | 48 to 50 of 55 | DFW, PDX | 09:20 to 09:28 |
| in-site, `direct` / `broadband` | 30 / 17 of 35 | DFW, BOS | 09:28 to 09:33 |
| compare action, each profile | 2 of 5 | DFW, BOS | 09:33 to 09:34 |
| traces, `direct`, per load mode | 32 of 42 | DFW, BOS | 09:34 to 09:41 |
| traces, `phone`, per load mode | 2 of 42 | DFW | 09:41 to 09:55 |
| real-latency runs (G part 3) | 0 | LAX only | 09:59 to 10:15 |
| strand H, data address, load runs | 204 of 540 wholly SJC; LAX 246; none 90 | LAX, SJC | 13:58 to 14:45 |

The only morning responses from San Jose were on `phone` (191, 188 and 195 responses per
load mode), whose emulated latency hides the location's own wait. Cold focus runs on
`direct` whose document and index came from LAX: 965 ms median (103 runs); from BOS:
1,734 ms (18 runs).

Request sent to first byte by location, requests answered over the network, from
[harness/d2-edge-waits.txt](harness/d2-edge-waits.txt) (script
[d2-edge-waits.js](harness/d2-edge-waits.js); strand A's `direct` records, and strand
H's `direct` and CPU-slowed records, neither emulating the network):

| records | host | connection | LAX | SJC | DFW | BOS |
|---|---|---|---|---|---|---|
| A, morning (667) | data | open | 75 (1,561) | none | 93 (446) | 127 (250) |
| A, morning | site | open | 84 (7,122) | none | 104 (2,726) | 135 (1,202) |
| H, live build only (108) | data | open | 81 (307) | 53 (179) | none | none |
| H, live build only | site | open | 85 (990) | 72 (774) | none | none |
| H, all builds (840; local builds read the live data address) | data | open | 77 (1,375) | 54 (1,897) | none | none |

Medians in ms, request counts in brackets. New-connection setup on the data address
(`connect`, which already contains the TLS handshake; an earlier version of the script
added TLS twice): LAX 99 (A), 101 to 105 (H); SJC 64 (H). The report's input C, 110 to
120 ms, comes from G 1.3 and snapshot section 8; the two measures were not reconciled. From San Jose a request waits about
25 ms less on the data address (13 ms on the site address) than from Los Angeles in the same afternoon runs. The H runs with the CPU slowed
4x may add main-thread delay to the measured waits; not separated.

### The main thread

Chromium traces, 3 runs per cell, taken separately with tracing on, which made them
slower (content drawn 0.9 to 1.8 times the load runs' on `direct` cold, 1.2 to 3.3 times
on `phone` repeat). Each traced run's content drawn beside its main-thread busy time
(medians, ms; snapshot sections 5 and 6):

| page kind | cold `direct`: drawn / busy | cold `phone` | repeat `direct` | repeat `phone` |
|---|---|---|---|---|
| home | 835 / 233 | 2,419 / 1,645 | 241 / 135 | 872 / 712 |
| teams, current season | 918 / 289 | 2,523 / 1,520 | 255 / 171 | 1,632 / 1,477 |
| teams, past season | 1,754 / 891 | 6,371 / 4,882 | 814 / 765 | 2,878 / 2,716 |
| team, current season | 1,441 to 2,059 / 358 to 909 | 2,896 to 3,436 / 1,221 to 1,723 | 253 to 324 / 135 to 197 | 653 to 726 / 494 to 581 |
| event | 1,201 to 1,305 / 409 to 520 | 3,150 to 5,206 / 2,090 to 4,362 | 394 to 484 / 270 to 404 | 1,430 to 2,350 / 1,279 to 2,113 |
| match | 769 to 972 / 258 to 294 | 2,308 to 2,364 / 1,238 to 1,473 | 244 to 277 / 168 to 212 | 1,187 to 1,875 / 1,023 to 1,741 |

Busy share of the traced run's own content drawn: `direct` cold 18 to 51%, `direct`
repeat 53 to 94%, `phone` cold 42 to 84%, `phone` repeat 76 to 94%. Script with its
compilation is as little as half of the busy time on the home page's repeat load; style
and layout 17 to 52 ms on `direct`, 81 to 314 ms on `phone` cold.

### Cold `broadband`, and why the main report does not compare it with `direct`

Cold medians on `broadband` (all runs): home 708, teams-2027 1,022, teams-2026 1,570,
team-254 1,366, team-6238 1,389, team-10500 1,174, team-254-2024 981, event 1,006 to
1,215, match 879 to 899. Half the runs were off LAX against 18% on `direct`; with LAX
runs only (3 to 6 per cell) team-254 is 1,127 against 1,128 on `direct` and teams-2027
918 against 823. The differences mix the 50 Mbit/s limit with the edge location.
`broadband` is `direct` limited to 50 Mbit/s down and 10 Mbit/s up, with each request
held to at least 40 ms (G part 1: the emulated latency is a floor on each request's first
byte, never applied to connection setup).

### Other page kinds (medians of 5 runs, `direct`, mostly Dallas)

| scenario | cold | repeat | repeat-expired |
|---|---|---|---|
| `blog` (text in the HTML) | 388 | 120 | 128 |
| `docs-api` (text in the HTML) | 444 | 133 | 116 |
| `notfound-page` (`/no-such-page`) | 2,041 | 1,637 | 1,620 |
| `notfound-team` (`/team/99999`) | 2,115 | 1,638 | 1,635 |
| `events` | 1,048 | 212 | 339 |
| `matches` | 978 | 174 | 281 |
| `compare` | 1,012 | 164 | 261 |
| `blog-epa` | 516 | 229 | 191 |
| `docs-python` (a frame of readthedocs.io) | 977 | 248 | 255 |
| `docs-rest` (a frame of the mirror's server) | 1,040 | 294 | 246 |
| `event-2026casnf-simulation` (tab by address) | 1,218 | 369 | 346 |

No cell has 5 runs from Los Angeles. `/blog/epa` throws a React hydration error in all
30 of its runs (A, observations).

### In-site moves, all locations

| move | `direct` (median / slowest of 7) | `broadband` | runs from LAX, `direct` / `broadband` |
|---|---|---|---|
| home → teams | 227 / 332 | 222 / 259 | 1 / 1 |
| teams → team 254, 2027 | 411 / 597 | 415 / 462 | 1 / 2 |
| team 254, 2026 → event 2026casnv | 330 / 412 | 370 / 506 | 1 / 1 |
| event 2026casnv → match qm1 | 69 / 76 | 65 / 69 | 1 / 7 |
| match → event (back) | 130 / 390 | 145 / 209 | 1 / 7 |
| compare: choose team 254 (5 runs) | 484 / 938 | 420 / 623 | 3 / 3 |

### Real added round trips

On the second build of the day (see "Three builds" below). Median content drawn in ms, 7
runs per cell, Fri 12-11 09:59 to 10:15 PT, all answered
from Los Angeles, through a proxy that holds every byte for half the added round trip each
way, checked to add 18 and 68 ms to `direct`'s 32 ms (round trips of 50 and 100 ms). The
control is the same proxy adding nothing; `direct-now` is the same loads without it (G
part 3).

| scenario | cold: direct-now / control / 50 ms / 100 ms | repeat: direct-now / control / 50 ms / 100 ms |
|---|---|---|
| `home` | 751 / 681 / 863 / 1,236 | 211 / 240 / 243 / 379 |
| `teams-2027` | 863 / 933 / 1,058 / 1,530 | 245 / 241 / 276 / 314 |
| `team-254` | 1,084 / 1,409 / 1,429 / 2,149 | 196 / 218 / 234 / 297 |
| `event-2026casnf` | 1,035 / 1,250 / 1,333 / 1,710 | 413 / 417 / 391 / 513 |
| `match-2026casnf_qm1` | 808 / 876 / 968 / 1,547 | 220 / 244 / 271 / 383 |

Against the control, 100 ms raises a cold load by 460 to 741 ms, 3,023 ms summed over the
five against 3,060 ms derived from the round trips each load makes. The proxy turns off
HTTP/3, believed to cost 0 to about 300 ms on cold loads, hence the control. The `phone`
profile holds each request to 150 ms but does not slow connection setup, so a real 150 ms
link would add about 680 to 840 ms more to a cold load than `phone` shows (G part 1).

Limits (G section 4.6): no packet loss or jitter; no slow start at the longer round trip
(the proxy's own connection runs at 32 ms); no DNS round trip; seven runs per cell in one
16-minute session (a cold median moves about ±100 ms between sessions); two other browsers
were open on the machine throughout. The first validation gate compared
2 loads against the main campaign's `direct` from 1.5 hours earlier and failed on a script
wait that, on a connection with about 20 parallel streams, includes queuing and is not a
round-trip measure; the gate became the same-session control, all handshakes pooled and the
`repeat` document's wait, with 9 loads, and the 50 ms profile was run again from the start
(G 4.1). The kept runs add +16 / +68 ms to TCP connect, +21 / +71 to TLS and +18 / +73 to
the `repeat` document's wait against 18 / 68 asked (G 4.2).

### Three builds

The records name their build in the address of `_buildManifest.js` (counted by the
claims check, [F-claims-review.md](orchestration/results/F-claims-review.md), R3):
`8W_i51Wm-UBGJi5uy4APr` in all 1,548 page loads of the main campaign (08:19 to 09:55 PT:
the focus table, the phases, traces, other page kinds, in-site moves);
`hP-jlOIncJvI1yYeCuw05` in all 318 records of the real-latency runs (09:59 to 10:15 PT,
so a deploy went out between 09:55 and 09:59 PT; their control, 50 ms, 100 ms and
`direct-now` cells are one build and compare with each other, not with the focus table);
`HxpzlX0t5lE-ebQZ-3icE` in strand H's 108 live records (13:58 to 14:27 PT).

H's live `teams-2026` cells (`direct`, medians of 9): cold 1,350, repeat 698,
`repeat-expired` 607 ms, against 1,264, 535 and 550 ms in the main campaign: 57 to 163 ms
slower. A build's name changes with every deploy whether or not the Teams page's code
did, and the builds' code was not compared. H's render phase (498, 390, 432 ms) is close
to the main campaign's main-thread time after the data (451, 362, 377 ms), and H's repeat
cell is wide (493 to 723 ms). Whether the build or the afternoon's conditions caused the
difference is not known.

## 5. Where the time goes

All 14 focus scenarios, phases of each cold run, medians over 9 runs on `direct` (7 or 8
from Los Angeles), ms (snapshot section 3):

| scenario | document | scripts | execute and hydrate | index | data files | inflate and parse | render | content drawn | largest phase |
|---|---|---|---|---|---|---|---|---|---|
| `home` | 200 | 176 | 33 | 183 | 61 | 7 | 21 | 640 | document |
| `teams-2027` | 199 | 220 | 46 | 160 | 106 | 1 | 68 | 840 | scripts |
| `teams-2026` | 169 | 193 | 51 | 162 | 201 | 39 | 405 | 1,264 | render |
| `team-254` | 199 | 191 | 48 | 199 | 499 | 1 | 22 | 1,160 | data files |
| `team-6238` | 206 | 196 | 42 | 220 | 545 | 1 | 20 | 1,185 | data files |
| `team-10500` | 196 | 280 | 42 | 194 | 474 | 1 | 16 | 1,163 | data files |
| `team-254-2024` | 205 | 235 | 41 | 174 | 221 | 4 | 61 | 1,046 | scripts |
| `event-2026casnf` | 185 | 193 | 46 | 200 | 187 | 7 | 147 | 955 | index |
| `event-2026new` | 167 | 181 | 44 | 215 | 189 | 13 | 193 | 1,088 | index |
| `event-2024casj` | 188 | 241 | 40 | 220 | 198 | 14 | 173 | 1,079 | scripts |
| `event-2026cc` | 205 | 238 | 43 | 221 | 142 | 9 | 166 | 1,007 | scripts |
| `match-2026casnf_qm1` | 203 | 154 | 43 | 193 | 173 | 14 | 33 | 769 | document |
| `match-2026casnf_sf1m1` | 209 | 182 | 42 | 188 | 148 | 10 | 35 | 834 | document |
| `match-2024casj_qm1` | 241 | 192 | 39 | 187 | 177 | 9 | 29 | 817 | document |

### home

```mermaid
flowchart TB
  D["document"] --> S["scripts and styles, 204 KiB"]
  S --> H["execute and hydrate"]
  H --> L["home/listing"]
  H --> V["home/live"]
  L --> R["render"]
  V --> R
  R --> CD["content drawn"]
```

Home requests the index although its own files skip it: the header's search reads
`teams/all` and `events/all` through the index on every page. In the median cold home run
(`broadband`) the two home files took 274 ms from request to first byte, answered
REVALIDATED, against 178 ms for the index beside them, a hit.

### event

```mermaid
flowchart TB
  D["document"] --> S["scripts and styles, 494 KiB"]
  S --> H["execute and hydrate"]
  H --> I["the index"]
  I --> E["event file, 104 KiB"]
  E --> P["inflate, parse, store"]
  P --> R["render all 9 tabs"]
  R --> CD["content drawn"]
  R --> WK["2 simulation workers"]
  R --> IC["11 icon files, 4.3 MB"]
```

`event-2026casnf`: four request stages, the largest script set, every tab rendered (6.3).

### match

```mermaid
flowchart TB
  D["document"] --> S["scripts and styles, 212 KiB"]
  S --> H["execute and hydrate"]
  H --> I["the index"]
  I --> E["whole event file, 104 KiB"]
  E --> R["render"]
  R --> CD["content drawn"]
```

The request chain of the median run of each scenario, request by request, is in the
snapshot, section 4 (`broadband` runs).

## 6. Causes: code references and supporting detail

- **6.1** Reads start in `useEffect`; scripts are `defer` (B, "The shape every data page
  shares").
- **6.2** `team/{n}` is read before the season to check it exists
  (`frontend/src/api/team.tsx:89-99`); `team/{n}` needs the part file, which needs the
  index (`frontend/src/api/core/reader.ts:87-97`); the current season is built from the
  whole season list, `team_to_events` and each event file (`api/team.tsx:20-86`). On
  `repeat-expired` the team chain costs about 25 to 45 ms beyond the index (267 to 271
  against 158 to 179, less the index's 66 to 68).
- **6.3** Every tab mounted and hidden: `frontend/src/pagesContent/shared/tabs.tsx:170-172`.
  Whole-season work on teams: B, "What the page computes and draws". Main-thread time
  after the last data file arrived, `direct`: `teams-2026` 451 cold, 362 repeat, 377
  `repeat-expired`; event 152 to 205 cold, 104 to 180 on the repeat modes; match 19 to 50.
  The split on `teams-2026` (H section 4, local builds): hidden tabs 255 to 377 ms of a
  render phase of 365 to 550 ms (67 to 70%); the visible table 90 to 155 ms, of which
  inflate and parse about 45 ms; with a top-100 first file 23 to 43 ms. The browser's long
  animation frames over 50 ms before content drawn are attributed to React's own script
  (`framework`), snapshot section 6.
- **6.4** Edge wait: `curl` 68 ms median on an open connection, of which about 32 ms
  round trip and 36 ms at Cloudflare (C sections 1 and 6, 224 samples); the browser's
  83 ms (G 1.2) includes queuing behind other streams on a shared connection. The check
  of a busy file on the same CDN (cdnjs jquery 34 to 44 ms, this site's `/teams` 59 to
  66 ms, google.com 17 to 19 ms, 5 to 6 requests each on one warm connection,
  Fri 12-11 08:29 PT) is recorded only in the ledger; it also bounds the virtual
  machine's network translation, which is inside every figure.
- **6.5** No `preconnect` in any page; the browser did not reuse the site's connection
  for the data address (117 of 126 cold index requests opened one; setup 120 ms median on
  cold `direct`, snapshot section 8; 110 ms pooled, G 1.3).
- **6.6** `frontend/src/api/core/reader.ts:88`, fetched `cache: "no-cache"`.
- **6.7** `ttlForYear` awaits the index before IndexedDB for any year but 2027
  (`frontend/src/api/storage.tsx:46-49`). On `repeat`, `teams-2026`, event, match and
  `team-254-2024` made exactly one data request (the index) before content drawn; the
  current-season team pages and `teams-2027` made none.
- **6.8** No `next/dynamic` or `import()` in `src/`; chart code is 52% of the compressed
  script bytes on teams, 53% on event, 30% on team (B, "Scripts"). Script phase on
  `direct`: home 176 against event 181 to 241 and teams 193 to 220 (up to about 65 ms). In
  H's V1 build the `/teams` scripts fell from 22 files and 461.2 KiB to 18 files and
  242.1 KiB.
- **6.10** Revalidation and miss figures: C section 2, with Smart Tiered Cache off. In the
  browser runs, 84 of 1,238 responses for the index and the two home files were
  REVALIDATED, against 19 of 4,152 for the other data files (A, observations).
- **6.11** Location figures: section 4 above.
- **6.12** The header's lists `teams/all` and `events/all` (93.3 + 22.2 KiB on the wire)
  are read in `frontend/src/pagesContent/navbar.tsx:70-76`; the awaited IndexedDB write is
  `frontend/src/api/storage.tsx:88`; the 1.5 s timer is
  `frontend/src/pagesContent/shared/notFound.tsx:11-15` (1.6 s on repeat loads, 2.0 to
  2.1 s cold). The beacon is in all 1,548 records that loaded a document (the other 80 of
  1,628 are in-site moves and compare actions).

**Where the measurements disagree.** A new connection's first byte was 143 to 168 ms by
`curl` and 163 to 239 ms (cold `direct` medians) in the browser.

## 7. Against the rebuild's decisions

The rebuild's rule and its reason: [design](../../specs/2026-12-07-community-round-1-design.md),
item 16. The data files: cache hits in 4,133 of 4,152 browser responses, the index and
home files aside. The site's files are Workers static assets through a Worker route
([DEPLOY.md](../../rig/deploy/DEPLOY.md)), chosen because the calibration run found the
existing token could deploy them and could not manage Pages, while the calibration file
describes a custom domain; hits were as fast as R2's (69 and 69 ms, 29 requests each, C).
[No document](orchestration/results/R-design-decisions-brief.md) of the rebuild states a
load-time target. The baseline from before the static site went live (Thu 12-10 about
22:46 PT) recorded first byte 92 to 142 ms and the `load` event, which fires before a
client-rendered page has its data, at 121 to 394 ms
([captures](../../specs/2026-12-07-community-round-1/evidence/page-requests/captures/home.txt)).
The "30 to 75 second waits seen today" of the mirror's server are the rebuild design's own
words (design line 89, quoted in the
[R brief](orchestration/results/R-design-decisions-brief.md)).

## 8. Not known

### Drawing once the data is present

Out of scope by the owner's decision (Fri 12-11 about 15:50 PT): no profiling was done.
Suspects seen in the evidence, observations only: the store write awaited before the page
draws (`frontend/src/api/storage.tsx:88`); whole-season sorting and row models for a small
visible page (strand H section 2); the event page's unpaged schedule table (B); copying
parsed data for the store, 26.6 ms for the 3,788-row season list in Node (B, `getYearTeamYears`).

### The vantage point

The browser runs headless in a Docker container inside a Linux virtual machine on a
laptop, on Wi-Fi to a home cable connection in the San Francisco Bay Area (the owner,
ledger 11:05 and 11:08 PT); the nearest Cloudflare location is San Jose. The virtual
machine translates every request's network address on the way to Wi-Fi; its added delay
was not measured (the warm-connection check of 6.4 bounds it as small). Painting is
believed done in software with no GPU. The virtual machine shares the laptop's CPU with
the laptop's own system; during strand H the load average
was 1.30 to 1.54 against 8 CPUs, with no cgroup throttling (H section 1).

## 9. Method

- Content drawn: a page-kind test of the page's main column on every DOM change, to the
  end of the next frame, never before First Contentful Paint (`harness/report.js`).
- The delivery measurements' files record about 740 requests (`harness/delivery/*.tsv`);
  the ledger's "about 850" includes requests not kept in files.
- With 9 runs per cell, the 90th percentile by nearest rank is the slowest run; the main
  report calls it that.
- `harness/d2-edge-waits.js` was added for this revision; it reads the records only.
