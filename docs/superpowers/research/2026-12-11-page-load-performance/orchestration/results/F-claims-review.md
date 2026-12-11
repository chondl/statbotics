# F: review of the report's claims

Review of [page-load-performance.md](../../page-load-performance.md) against the records
in `harness/data/`, [A-measurements.md](A-measurements.md), [B-code-paths.md](B-code-paths.md),
[C-delivery.md](C-delivery.md), [G-latency.md](G-latency.md),
[R-design-decisions-brief.md](R-design-decisions-brief.md) and the source. Checks of the
records were made with two read-only scripts kept outside the project
(`/tmp/scratch/f1.js` and `f2.js`, each run as
`node <script> harness/data`).

## Verdict

The measured verdict (no cold load near 250 ms, the causes, the latency work) holds. The
report understates how much of the campaign was answered from other edge locations, and
three recommendation claims are stronger than the evidence: the semi-warm floor of 160 to
200 ms, "a cold load cannot reach 250 ms with any design", and "within all three
requirements" for changes 1 and 2.

## Defects, most serious first

### 1. Wrong: the edge-location account (section 3 "Spread", 5.11, section 3 "What the network profiles are")

- **Claim.** "For twelve minutes some responses came from Boston and Portland instead of
  Los Angeles" (5.11); the window is Fri 12-11 08:31 to 08:43 PT; `direct` is "about 32 ms
  round trip to Cloudflare's Los Angeles location".
- **Evidence.** The records show responses from another location in 823 of 1,628 records,
  from Fri 12-11 08:31 to 09:41 PT, and Dallas (DFW) is the largest of them (A section 8:
  DFW 16,289, BOS 10,347, PDX 8,017, SJC 574 responses against LAX 53,960). Records with
  any site or data response not from LAX, by group:
  - focus loads on `direct`: 23 of 126 per load mode (08:31 to 08:34 PT), as the report says;
  - focus loads on `broadband`: 63 of 126 per load mode (08:34 to 08:43 PT);
  - focus loads on `phone`: 48 of 98 per load mode (BOS, DFW, SJC; 08:58 to 09:12 PT);
  - other page kinds on `direct`: 52 of 55 cold records (DFW, 09:12 to 09:20 PT); not one
    of the five cold runs of `blog`, `blog-epa`, `docs-api`, `compare`, `matches`,
    `docs-rest` or `notfound-page` was answered wholly from LAX;
  - in-site moves on `direct`: 30 of 35 (DFW, 09:28 to 09:30 PT);
  - traces on `direct`: 32 of 42 per load mode (DFW and BOS, 09:34 to 09:41 PT).
- **What follows.**
  - The table "Other page kinds and in-site moves" is headed "Medians on `direct`" and is
    in fact mostly Dallas (first byte median 94 to 103 ms against 74 to 83 ms at LAX, A
    section 8). That includes blog 388 ms and `/docs/api` 444 ms, which carry the cold
    claim (defect 3) and the evidence of 2.4.5, and the in-site figures of the 2.2 table.
  - The `cold broadband` column mixes edge location with the 50 Mbit/s limit: half its
    runs are off LAX against 18% on `direct`. LAX-only medians (3 to 6 runs per cell):
    `team-254` 1,095 ms on `broadband` against 1,097 ms on `direct` (all runs: 1,366
    against 1,160); `teams-2027` 814 against 805 (all runs: 1,022 against 840). So the
    sentence "`broadband` is `direct` limited to 50 Mbit/s" does not explain the column's
    differences from `direct`; for some cells the difference is the edge location.
  - The `phone` column has about half its runs partly off LAX; nothing in the report says so.
- **Correct statement.** From 08:31 PT to the end of the campaign's `direct` traces
  (09:41 PT) about half of all records were answered partly from Boston, Portland, Dallas
  or San Jose. Only the focus loads on `direct` (103 of 126 cold runs wholly LAX) measure
  the Los Angeles edge. The other-page-kinds and in-site tables are Dallas measurements,
  and the `broadband` and `phone` columns each have about half their runs off LAX.

### 2. Overstated: the semi-warm floor of 160 to 200 ms (Verdict, 2.2 table and "Where 250 ms is reachable", 2.3 item 2, 2.4.1)

- **Claim.** The design reaches "about 160 to 200 ms for the semi-warm load"; reachable
  for every focus page kind.
- **Evidence.** Every `repeat` and `repeat-expired` document in the focus records (126 of
  126 each on `direct`) was fetched over HTTP/3 on a connection still open from the load
  seconds before, in the same tab and browser process. The floor is the `repeat` load of
  the current-season team page (158 to 179 ms), so it is a floor for a return within
  seconds. The report's own figure for a closed connection is 130 ms more ("which puts
  the floor at or over the line"), which gives about 290 to 330 ms; that case is in one
  sentence of 2.2 and absent from the Verdict, the 2.2 table, 2.3 item 2 and 2.4.1(b).
  The semi-warm load is defined as a visitor who returns to read refreshed data; nothing
  shows such a visitor's connection is still open, and section 7 lists it as not known.
  A second difference is not listed: G section 1.4 counts about 11,400 responses from
  Chromium's memory cache on the repeat modes, which a visitor in a new browser process
  does not have.
- **Also.** The 2.2 table's column is headed "semi-warm: observed" for what are
  `repeat-expired` figures; the paragraph under it says they are lower bounds, the header
  does not.
- **Correct statement.** About 160 to 200 ms when the visitor's connection is still open
  (a return within seconds to minutes, measured only at seconds); about 290 to 330 ms
  when it has closed (derived), over the target. Which case is typical is not known.

### 3. Overstated: "a cold load cannot reach 250 ms from this machine with any design" (Verdict, 2.2 "Cold")

- **Claim.** Not reachable with any design; "the blog, whose content is in its HTML,
  measured 388 ms cold".
- **Evidence.** All five cold `blog` runs were answered from Dallas (defect 1); their
  first byte was 239 ms median against 200 ms for `home` from LAX (minimum 144 ms). In
  those runs the blog's content was in the DOM at 253 ms median and waited for the
  render-blocking stylesheet, which ended at 357 ms, before it painted. So 388 ms is the
  cost of this build's HTML plus one more request stage for styles, from Dallas; it is
  not a floor for a page with its content in the HTML. No design with the styles in the
  HTML was measured.
- **Correct statement.** No measured page comes near 250 ms cold. A new connection's
  first byte is about 200 ms from LAX (163 to 241 ms in the browser), so a page with its
  content and styles in the HTML would land at about the line from this machine; that is
  derived and not measured. The data pages' design floor of 430 to 590 ms is unaffected.

### 4. Overstated and a trade-off silently decided: change 1 "within all three requirements" (2.3 item 1)

- **Claim.** One file per team for the current season is within the cost requirement
  (bandwidth only, no per-request metered spend); "about 3,788 more files written on
  every refresh".
- **Evidence.** The same paragraph says it brings "more bucket reads (each team's new
  version misses once per location that serves it, against one shared season list
  today)", and 2.1 says a read that reaches the bucket is believed billed. A file read by
  one team's visitors is rarely already cached at a location, so during events bucket
  reads would approach one per team page view per new version, where today one shared
  file is cached for all team pages. 2.4.2 rejects fixed addresses on exactly this ground
  ("more bucket reads, believed billed") and leaves it to the owner; change 1 accepts the
  same cost without saying so. The "3,788 files on every refresh" is not supported: the
  pipeline skips files whose digest is unchanged (`backend/CLAUDE.md`, "Digest skips";
  versioned names carry a digest, `backend/src/google/publish.py:41`), and how many team
  files change per refresh is not measured. Storage writes are a second metered quantity
  the paragraph names ("more storage writes") and does not weigh.
- **Correct statement.** Change 1 raises reads and writes at the bucket by an amount that
  is not known; whether that stays within the cost requirement depends on the R2 price
  and on whether hits are billed, both "not known" in the report. It belongs in 2.4 as
  the owner's choice, with those unknowns.

### 5. Overstated and a trade-off silently decided: change 2 "within all three requirements" (2.3 item 2, 2.4.1)

- **Claim.** Drawing from the stored copy and refreshing behind it meets the third
  requirement (no change trades network time for more main-thread work).
- **Evidence.** The paragraph itself says "Slow phone: more ... one more render when the
  fresh data replaces it, at the page's render cost (about 60 to 270 ms on `phone`)".
  That is network time traded for main-thread work; it passes only if the requirement is
  read as "before content drawn", a reading the owner has not given
  (`orchestration/progress.md`, entry Fri 12-11 09:50 PT: "no change trades network time
  for more main-thread work"). 2.4.1 puts freshness before the owner and says nothing of
  the extra render.
- **Correct statement.** Change 2 adds one render after content drawn whenever the data
  has changed (60 to 270 ms on `phone`, derived); whether that is allowed under the third
  requirement is the owner's choice and belongs in 2.4.1.

### 6. Double-counted: the team chain's "90 to 110 ms semi-warm" (5.2, 2.3 item 1)

- **Claim.** The team page's request chain costs 90 to 110 ms on the semi-warm load
  (`repeat-expired` 267 to 271 ms against `repeat` 158 to 179 ms), and change 1 gains it.
- **Evidence.** On `repeat` the current-season team pages made no request to the data
  address before content drawn; on `repeat-expired` they made exactly one, the index
  (9 of 9 runs each), and every other file came from the HTTP cache. The index costs 66
  to 68 ms on an open connection (5.6). `teams-2027`, which has no chain, shows the same
  step (200 to 248 ms). So 66 to 68 ms of the 90 to 110 ms is the index (5.6), which
  change 2 is also said to remove; the chain's own share on this load mode is about 25 to
  45 ms of reading, inflating and storing.
- **Correct statement.** On `repeat-expired` the team chain costs about 25 to 45 ms
  beyond the index. On a real semi-warm load with changed data the chain would cost one
  request per changed level, which was not measured.

### 7. Overstated: "consistently" rests on the slowest run, which is a Boston run (Verdict, section 3 "Spread")

- **Claim.** On `repeat`, 9 of 14 under 250 ms at the median "but only one at the 90th
  percentile"; on `repeat-expired` none; cold 90th percentiles 1.4 to 2.8 s.
- **Evidence.** With 9 runs the 90th percentile by nearest rank is the slowest run (G
  4.1 says so for 7 runs; the report does not). In all 14 focus cells on `direct` the
  runs answered partly from Boston are run 9, or runs 8 and 9. Without them: on `repeat`
  3 of 14 scenarios have every run under 250 ms, on `repeat-expired` 2 of 14, and the
  slowest cold run per scenario is 754 to 1,975 ms.
- **Correct statement.** The "90th percentile" is the slowest of 9 runs, and in most
  cells that run was answered from Boston. Counting LAX runs only, 3 of 14 scenarios stay
  under 250 ms in every `repeat` run. The conclusion "none consistently" still holds for
  11 of 14.

### 8. Overstated: the whole post-data main-thread time credited to hidden tabs (Verdict cause 3, 2.3 item 3)

- **Claim.** Rendering every tab costs "about 400 ms on `teams-2026`"; change 3 removes
  "about 360 to 450 ms in every load mode" and on a slow phone "about 2.2 s of 2.7 s".
- **Evidence.** 5.3 and item 3 both say the traces do not split hidden tabs from the
  visible one, and B ("What the page computes and draws") lists whole-season work that
  belongs to the visible Insights tab (the sort on every render, three row models, the
  CSV). The figures are the total main-thread time after the data arrived.
- **Correct statement.** Up to about 360 to 450 ms (`direct`) and up to about 2.2 s
  (`phone`); the share of the visible tab is not measured.

### 9. Overstated: the edge wait classed wholly as Cloudflare; the busy-file comparison (Verdict cause 4, 5.4, section 7)

- **Claim.** "Cloudflare's edge wait on each request: about 85 ms per request in the
  browser against a 32 ms round trip", kind *Cloudflare*; section 7: "why this zone's
  hits are about 20 to 25 ms slower than a busy file on the same CDN".
- **Evidence.** Outside the browser the same wait is 68 ms (C section 1): 32 ms round
  trip and about 36 ms at Cloudflare. The further 15 ms or so appears only in the
  browser, where the requests share a connection with others (G 4.1: a multiplexed wait
  "is not a round-trip measure"); it is not shown to be Cloudflare's. The busy-file
  comparison has no kept record: it exists only as a note in
  `orchestration/progress.md` (entry Fri 12-11 08:29 PT, one connection, 5 to 6 requests
  each). 5.4 hedges it correctly; section 7 states the difference as a fact whose cause
  is unknown.
- **Correct statement.** About 36 ms per request is measured at Cloudflare beyond the
  round trip; about 15 ms more is seen only in the browser and is unexplained. Section 7
  should say "whether", not "why".

### 10. Unsupported: Early Hints "about 90 ms cold, derived" (2.4.4)

- **Claim.** Early Hints let scripts be fetched during the document's edge wait, about
  90 ms cold.
- **Evidence.** The document is a cache hit answered by the edge itself; a 103 answer
  comes from the same edge and pays the same round trip (32 ms) and front end (12 to
  24 ms, C section 1). What it could precede is the cache lookup, 13 to 25 ms. No
  derivation of 90 ms is given, and whether Cloudflare sends Early Hints for Workers
  static assets is not established anywhere in the evidence.
- **Correct statement.** Gain not known; at most the cache-lookup part of the wait
  (13 to 25 ms) by C's breakdown, and only if Cloudflare sends 103 for these files.

### 11. Wrong (small): "read the index once per page, not before each file" (2.3 item 5)

- **Evidence.** The reader already keeps the index for 60 s
  (`frontend/src/api/core/reader.ts:59-71`), and the records show one index request per
  load. The gain of item 5 is only the store check before the index.

### 12. Wrong (small): a code reference (5.3)

- `pagesContent/shared/tabs.tsx:137-141` is the scroll-fade markup. The tabs are mounted
  and hidden at lines 170 to 172. B carries the same wrong line. The claim itself is true.

### 13. Optimistic (small): cold floors of "about 500" for teams and event (2.2 table)

- The arithmetic (200 + 110 + 85 + 85, plus render) lets the data file's request start
  the moment the index arrives (about 395 ms). The head script of change 4 fetches only
  the index; the next request needs the page's scripts, ready at 394 to 440 ms with
  today's smallest script stage. With render (68 ms teams, about 40 ms event) the floors
  come to about 530 to 580 ms. The team floor (590) has the same gap, about 30 to 45 ms.

## Checked and found sound

- **Code claims.** The team page's seven stages (`api/team.tsx:89-99`, `20-86`;
  `api/core/reader.ts:86-97`); the index awaited before IndexedDB for seasons other than
  2027 (`api/storage.tsx:46-49`), confirmed in the records (one index request before
  content drawn on `repeat` for `teams-2026`, event, match and `team-254-2024`, none for
  current-season team and `teams-2027`); the awaited store write (`storage.tsx:88`); the
  expired copy read in full (`storage.tsx:53`); the 1.5 s timer
  (`pagesContent/shared/notFound.tsx:11-15`); every tab mounted and hidden.
- **Content drawn.** A page-kind test on every DOM change, then the end of the next
  frame, and never earlier than first contentful paint (`harness/report.js:61-63`).
  Sound for every page kind; hidden tabs mount in the same commit, so the test is not
  satisfied early.
- **The emulated latency is a per-request floor.** Records: 0 of 9,547 waits under 40 ms
  on `broadband` (442 of 9,534 on `direct`); on `phone` 97 of 7,673 under 150 ms, all
  preflights; medians 86, 86 and 156 ms.
- **The redesigned validation gate is sound, not a rationalisation.** The first attempt
  failed one row on 2 loads against a baseline from another session. The row it dropped
  from the gate is still printed, and in the kept runs it is within 7 ms of the asked
  amount (+14 for 18 asked, +61 for 68 asked), as are all ten rows (`validate.txt`). The
  gate's tolerance at 18 ms asked is loose (10 ms), but the measured rises (+16, +21,
  +18) do not need it.
- **Use of the real-latency figures and the derived understatement.** Stated as measured
  at 100 ms, within spread at 50 ms, derived at 150 ms; rises taken against the proxy's
  control; limits listed. The 99% agreement is a sum over five scenarios (per scenario
  -152 to +127 ms), which the report says.
- **No double count** between the late data connection (5.5) and the index (5.6): the
  index phase of 160 to 221 ms is the two together. Script execution is in "before the
  first data request" only, render is separate.
- **Cost statements** match BILLING.md and the calibration: no invocation seen for the
  site's files; a bucket read "believed" billed; a cache hit's billing "not seen"; no R2
  price in either document.
- **Section 6** states the decisions and the live state fairly (assets-only Worker on a
  Worker route, R2 behind the cache, no script, no stated load-time target).
- **Zone settings** are left to the owner in 2.4.4 with the token's 403 stated; no
  recommended change in 2.3 needs one.

## Re-check, Fri 12-11

The report is sound to hand to the owner: all 13 defects are fixed in the text, the new
edge-location material matches the records, and no owner's choice is decided for the owner.
Three small figures in the new arithmetic are optimistic (items N1 to N3); none changes
a conclusion, and correcting them is a matter of three numbers.

Checked against [page-load-performance.md](../../page-load-performance.md) (661 lines),
[page-load-performance-details.md](../../page-load-performance-details.md),
[D-fix-log.md](D-fix-log.md), `harness/d-locations.js` and `harness/d-locations.txt`.

### 1. The 13 defects

| # | defect | state |
|---|---|---|
| 1 | edge locations | **Fixed.** 823 of 1,628 records, 08:31 to 09:43 PT (the fix log is right: the last is a `phone` trace at 09:43 PT, not 09:41). Verdict, section 3 "Edge location", 5.11, every table's heading and the details table say where runs were answered from. |
| 2 | semi-warm floor | **Fixed.** Both floors (open connection 160 to 200 ms, new connection 290 to 330 ms) are in the verdict, 2.2 and 2.4.1; the column is headed `repeat-expired` and "a lower bound". Not taken up, small: the repeat modes also had Chromium's memory cache, which a new browser process lacks. |
| 3 | "cold cannot reach 250 ms with any design" | **Fixed.** Withdrawn; the blog's 388 ms is given as this build from Dallas with the stylesheet wait. See N1 for the replacement figure. |
| 4 | change 1 and the cost requirement | **Fixed.** Now owner's choice 2.4.2, with bucket reads, writes and the digest skips stated, and a conditional recommendation. |
| 5 | change 2 and the third requirement | **Fixed.** Now owner's choice 2.4.1; the added render (60 to 270 ms on `phone`) is named as a trade of network time for main-thread time and left to the owner. |
| 6 | team chain double-counted | **Fixed** (5.2, 2.4.2, details 2.3: about 25 to 45 ms beyond the index). |
| 7 | "90th percentile" | **Fixed.** Tables give the slowest run; the verdict counts Los Angeles runs (3 of 14, 2 of 14); details section 8 says what the term was. |
| 8 | hidden-tab gain | **Fixed** ("up to", "upper bound" in the verdict, 2.3, 5.3 and section 7). |
| 9 | edge wait classed wholly as Cloudflare | **Fixed** (5.4: 36 ms at Cloudflare, about 15 ms seen only in the browser; section 7 says "whether"). |
| 10 | Early Hints 90 ms | **Fixed** (2.4.5). |
| 11 | "index once per page" | **Fixed** (removed; details 2.3 says the reader already keeps it). |
| 12 | `tabs.tsx` line | **Fixed** (details 5.3: `170-172`). |
| 13 | cold floors | **Fixed.** Recomputed with the data file waiting for the page's scripts; the sums in details 2.2 reproduce (home 415 to 453, event and match 522 to 580, `teams-2027` 561 to 613, team with one file per team 598 to 650). |

### 2. The new material

- **`harness/d-locations.js` and its output: sound.** The rule (a record is off Los
  Angeles when any site or data response carries another `cf-ray` suffix) is the one this
  review used, and its counts equal this review's for every group. Its median is
  `report.js`'s, so its all-runs medians equal the harness summary's. The Los Angeles-only
  medians in the focus table match `d-locations.txt` in every cell sampled (all 14 cold
  cells, and `team-254-2024` repeat 209, `teams-2026` repeat-expired 528). "7 or 8 of 9
  runs from Los Angeles" on `direct`, "no `phone` cell has 5 Los Angeles runs" (the most
  is 4 of 7), "no cell has 5" for the other page kinds, and the in-site moves on
  `broadband` from event to match and back being 7 of 7 from Los Angeles are all as the
  output shows.
- **Cause 5.11 (answered from a farther edge location): sound.** First byte 20 to 55 ms
  slower follows from A section 8 (94 to 103 and 127 to 136 against 74 to 83 ms); the
  1.27 ratio is over focus runs on `direct` and `broadband`, as section 3 says; the cause
  is marked believed. The verdict's 1,734 against 965 ms is A's comparison, which A calls
  rough (scenarios mixed); the report gives it without that word.
- **The owner's choices 2.4.1, 2.4.2, 2.4.3: each is undecided and its cost is stated
  truthfully.** 2.4.1 names the added render and leaves the third requirement to the
  owner. 2.4.2 says bucket reads rise and bounds them by changed files, edge locations
  and refreshes; that bound is true, and the recommendation is conditional on the owner
  accepting it. 2.4.3 recommends keeping the index for the same cost reason. The verdict's
  design figures say they assume the choices as recommended.
- **"Within all three requirements" now covers only changes 3, 4 and 5, and holds for
  each.** None raises bucket reads (change 4 adds index requests to the edge, where the
  60-second copy bounds bucket reads at about one a minute per edge location whatever the
  request count) and none adds main-thread work beyond a head script of a few hundred
  bytes.

New small defects, all in derived figures:

- **N1. Optimistic: "about 170 to 220 ms" for a page with its first view and styles in
  the HTML** (2.2 "Cold", 2.4.6, details 2.2). The low end is the single best first byte
  of nine `home` runs (144 ms) plus a paint. By the medians the report uses everywhere
  else, first byte is about 200 ms (163 to 239 per scenario, details 2.2), which gives
  about 220 ms, with a range of about 185 to 260 ms. The "+ about 20" is supported: in
  the blog's cold runs the content was in the page 12 to 21 ms after first byte (item 3
  below). A first view larger than the first few packets would add a round trip; not
  counted. Correct statement: about 220 ms at the median from Los Angeles, at or just
  under the line, not measured.
- **N2. Optimistic: 2.4.1 (a) on a new connection, "450 to 510 ms"** (2.2, 2.4.1, details
  2.2). The sum adds 128 ms for the document's new connection only. A visitor with no
  open connection also has none to the data address (110 to 120 ms, 5.5), and under (a)
  the index is on the path to content drawn. With change 4's connection hint about 40 ms
  of that remains (the hint starts at the document's first byte, about 200 ms, and ends
  about 315 ms, after the cached scripts have run); without the hint all of it. Correct
  statement: about 490 to 550 ms. Under (b) the same connection only delays the fresh
  data, after content drawn ("about 160 to 180 ms later" holds for an open connection).
- **N3. Small: team cold "900 to 970 without" 2.4.2 (b)** (2.2 table, details 2.2). By
  the stated inputs, 400 to 432 plus 474 to 545 plus 22 is about 900 to 1,000.

### 3. The blog's 253 ms and 357 ms, traceable

Records `harness/data/blog__cold__direct__r01.json` to `r05.json`. Content in the page is
the record's field `cdDom` (the moment the page-kind test first held); stylesheet end is
the field `end` of the one request with `type` "Stylesheet" at the site address; first
byte is `ttfb`; the painted moment is `fcp`. Per run, in ms:

| run | at (PT, Fri 12-11) | `ttfb` | `cdDom` | stylesheet `end` | `fcp` | document from |
|---|---|---|---|---|---|---|
| r01 | 09:13:05 | 333 | 354 | 447 | 480 | DFW |
| r02 | 09:14:40 | 237 | 249 | 357 | 388 | DFW |
| r03 | 09:16:14 | 239 | 249 | 337 | 368 | DFW |
| r04 | 09:17:49 | 258 | 271 | 436 | 468 | DFW |
| r05 | 09:19:23 | 232 | 253 | 346 | 372 | DFW |

Medians of five: first byte 239, content in the page 253, stylesheet end 357, painted
388. The script that printed the table is twenty lines and reads only those fields; it
was run from this review's scratch folder
(`/tmp/scratch/f3.js`), which is not kept. To make the
figure reproducible from the project, the same five fields can be read from the five
records by hand or by a script placed in `harness/`.

### 4. Nothing true lost, and the verdict follows from the main report

- The verdict's figures are each in the main report: the 126 cold runs and the 9 of 14
  repeat medians in the focus table, the causes in sections 4 and 5, the floors in 2.2,
  the slow-phone range in the 2.2 main-thread table. Two verdict figures are not shown in
  a main-report table: "every run under 250 ms in only 3 of 14 (2 of 14)" (the focus
  table gives the slowest of all runs, not of Los Angeles runs; the count is in
  `harness/d-locations.txt`, linked from Method) and shell drawn at 292 to 376 ms (in the
  harness summary). Both are true.
- Moved to the details and intact: the `broadband` column with the reason it is not
  compared, the remaining page kinds, the code references, the real-latency limits and
  the gate's account, the disagreement between `curl` and the browser, the hosting
  reasons.
- One carried-over statement in the details still mixes edge locations: details 2.3,
  change 3, "on `broadband` 153 against 214 to 273 (up to about ... 120 ms)". With Los
  Angeles runs only the script phases are 144 for home against 194 to 248 for event
  (this review's `f2.js`), up to about 105 ms; the details' own next section says why
  `broadband` is not compared with `direct`.
- Dropped and not missed for any conclusion: the count of new connections over 250 ms to
  first byte (13 of 224), and "the gap is not explained" for the `curl` against browser
  first byte.

## Check of the revision, Fri 12-11

Not yet sound to hand over: the decisions are stated as the ledger records them and the
sums are right, but the semi-warm figures are given without their two conditions (R1,
R2), and one statement about builds is wrong (R3).
Those three must change; R4 to R9 are small.

Checked: [page-load-performance.md](../../page-load-performance.md) (600 lines),
[page-load-performance-details.md](../../page-load-performance-details.md) (493 lines),
[D2-revision.md](../briefs/D2-revision.md), [D2-revision-log.md](D2-revision-log.md), the
ledger [progress.md](../progress.md) from the entry "Fri 12-11 10:55 PT",
[H-teams-past-season.md](H-teams-past-season.md) with `harness/teams-variant/`, and
`harness/d2-edge-waits.js` with its output.

### Defects, most serious first

**R1. Overstated, and a true statement lost: the semi-warm figures hold only within
4 hours of the last visit** (Verdict lines 87 to 92; 2.2 table and "Which cases reach
250 ms", lines 216 to 219).

- **Claim.** "A semi-warm load of a settled page draws from the store with no request in
  about 90 to 150 ms"; "Reach it: every semi-warm load of a settled page"; the table's
  semi-warm columns have no other case.
- **Evidence.** Every semi-warm sum starts from K, "page code ready with HTML and scripts
  cached and no document request" (details 2.2), which is change 6: the browser keeps
  the HTML 4 hours. A visitor back after more than 4 hours (the next morning of an
  event, the next weekend) asks for the document, and on a new connection: first byte
  about 200 ms (input D). By the report's own inputs: settled page 200 + 70..110 +
  render 21..35 = about 290 to 345 ms; fresh page, the data request leaving at the
  document's first byte, 200 + 110..120 + 83 + 10..30 = 403 to 433 ms plus render, about
  430 to 500 ms, the cold fresh figure. The previous version said this ("about 290 to
  330 ms on a new one, which a visitor returning after hours gets"); the revision
  dropped it. 0-RTT, on since the afternoon, may take about 32 ms off; not measured.
- **Correct statement.** The semi-warm figures are for a return within 4 hours. After
  that, a settled page draws in about 290 to 345 ms and a fresh page in about 430 to
  500 ms (derived); neither reaches 250 ms. The same gap is in the lists: "reloads of
  settled pages" reach 250 ms only on an open connection (160 to 220 ms); with the 128 ms
  the text gives for a closed one they are about 290 to 350 ms.

**R2. Optimistic: every fresh-page figure assumes Cloudflare's copy of the fixed-address
file is current** (2.2 table, fresh rows; details 2.2).

- **Claim.** A fresh page's semi-warm load is 120 to 190 ms on an open data connection;
  the data request costs W + T = 93 to 113 ms.
- **Evidence.** W is the wait for a cache hit. A fixed-address file lives 60 s at the
  edge (change 7, 2.4), and the first request after that is revalidated: 151 ms against
  62 ms for a hit, in 17 of 24 requests spaced 70 s, and in 7 of 8 for each home file
  (C section 2; the report's 6.10 says "about 90 ms when it happens"). No fresh-page sum
  has that term. With it a fresh page's semi-warm load on an open connection is about
  210 to 280 ms.
- **Correct statement.** 120 to 190 ms when another reader at the same edge location
  asked within the last minute, about 90 ms more otherwise. Under the owner's assumption
  of clustered use (2.4) the first case is the usual one during an event; that link
  should be stated at the table.

**R3. Wrong: "every table in this section is the morning's build"** (lines 6 to 7 and
353 to 357).

- **Evidence.** The records name their build in the address of `_buildManifest.js`.
  Three builds were measured, not two: `8W_i51Wm-UBGJi5uy4APr` in all 1,548 page loads
  of the main campaign (08:19 to 09:55 PT); `hP-jlOIncJvI1yYeCuw05` in all 318 records
  of the real-latency runs (09:59 to 10:15 PT); `HxpzlX0t5lE-ebQZ-3icE` in strand H's
  108 live records (13:58 to 14:27 PT). So a deploy went out between 09:55 and 09:59 PT,
  and the section "Real added round trips" is a different build from the tables above
  it. Its own comparisons (control, 50 ms, 100 ms, `direct-now`) are all one build and
  stand. Counted with this review's `f4.js` (scratch folder, not kept); the field is
  the `url` of each record's requests.
- **Also unsupported:** the paragraph sets the afternoon's 1,350, 700 and 610 ms beside
  the morning's 1,264, 535 and 550 ms under the heading "The live build changed". A
  build's name changes with every deploy, whether or not the Teams page's code did, and
  no comparison of the builds' code is in the evidence. In strand H the render phase of
  the afternoon build (498, 390, 432 ms) is close to the morning's main-thread time
  after the data (451, 362, 377 ms), and its repeat cell is wide (493 to 723 ms, 517 ms
  in the traced runs). The difference is as likely run spread and time of day.
- **Correct statement.** Three builds: the main campaign's, the real-latency runs', the
  afternoon's. The afternoon's Teams figures differ from the morning's by 57 to 163 ms;
  whether the build or the afternoon's conditions caused it is not known.

**R4. A cost left out of the open choice** (3.1, "What it costs", lines 299 to 302).

- **Claim.** Under (b), "one more file per past season ..., written once since past
  seasons do not change".
- **Evidence.** A past season's files are published under its year epoch, and when a
  page is "missing or different" the whole season is written again under the next epoch
  (`backend/CLAUDE.md`, "Past-year pages": outcome `advanced`). A new file is a missing
  page for every past season, so by today's rule adding it rewrites every past season's
  files once at new addresses, which every edge location and browser then reads afresh.
- **Correct statement.** One more file per past season, and, by the publishing rule as
  it stands, one rewrite of each past season under a new epoch when the file is
  introduced, unless the rule is changed for it. The choice is otherwise stated
  truthfully and left undecided.

**R5. Small, optimistic: the index-then-data figure in the details, "187 to 250 ms"**
(details line 143). The sum 66..68 + 93..113 + 28..69 lets the data file's request leave
when the index arrives, but that request needs the page's code, ready at 70 to 110 ms:
70..110 + 93..113 + 28..69 is about 190 to 290 ms. Not the decided path; the
coordinator's "210 to 250" is no better founded.

**R6. Small, wrong figure in the details: new-connection setup "LAX 159 (A), 101 to 105
(H); SJC 64 (H)"** (details line 247). `d2-edge-waits.js` adds `connect` and `tls`, but
in these records `connect` already contains the TLS handshake (`harness/run.js`: connect
is connectEnd minus connectStart; G 1.1: "TCP connect is `connect` minus `tls`"). The
figures count TLS twice, and disagree with the 110 to 120 ms the report uses. The waits
from the same script are right. The main report does not use the setup figures.

**R7. Small: the verdict's "in-site moves about 70 to 220 ms"** (line 91) leaves out the
move to a current-season team page, 330 to 410 ms in the table; the exception sentence
names that page only for semi-warm and cold loads.

**R8. Small: the fresh team page's high end, 430 ms** (details lines 86 to 88) has no
term for the main-thread work and awaited store writes between its request stages
(46 to 48 ms of writes before content drawn today, most of it the whole season list that
change 8 shrinks). A few tens of ms at most.

**R9. Weakened: the real-latency runs' failed first validation gate** is now only in the
details. The main report gives the figures with no word that the check was redesigned.

### The writer's figures against the four given in conversation

| figure | writer's | sound? |
|---|---|---|
| fresh page, semi-warm, open data connection | 120 to 190 ms | Yes, on a cache hit and within 4 hours (R1, R2). The sums reproduce. |
| index then data, open connection | 187 to 250 ms | Upper end low by about 40 ms (R5). |
| in-site to a fresh page, one request | 155 to 220 ms | Yes. The "70 to 160" given in conversation left out the route change and the render. |
| settled event or match before the HTML was kept | 170 to 220 ms | Yes (99..145 + 72). |
| current-season team page | 200 to 430 ms semi-warm, 900 to 1,000 ms cold | Yes. Change 8 shrinks a download and removes no request stage; the low end is today's `repeat-expired` less the document, the cold figure is today's chain behind an index sent early. |

### Checked and found sound

- **The decisions.** Each of the eight changes, the item not done and the zone settings
  match the ledger's final entry on the point. In particular: current-season team pages
  fresh while any event is in progress (the correction after the 14:45 entry); 48 hours;
  the 11 parts at fixed addresses while events are on (14:36); fixed addresses for fresh
  first views with the bucket reads accepted; HTML 4 hours with the previous build's
  files served; icons as images in today's 11 files with removal the fallback; Smart
  Tiered Cache off during every measurement and on at about 14:55 PT; 0-RTT on since the
  afternoon; Browser Cache TTL 4 hours; the beacon kept; the first view in the HTML not
  done. Nothing is decided for the owner beyond the ledger: "Always Use HTTPS", how
  fixed-address files are read under the 4-hour setting, and the past-season file are
  left open. The no-redraw detail is the coordinator's default; the owner's own decision
  of 14:50, "no numbers change after a page appears", covers it.
- **The sums** in details 2.2 reproduce from their inputs, and the inputs are measured
  where said. The store read is inside K (K comes from a load that reads the team
  page's files from the store); render is counted in every row; the data address's new
  connection has its own column; a changed and an unchanged conditional answer are both
  given the transfer time, which errs high.
- **Strand H's method** is sound for what the report takes. The control build's render
  phase agrees with the live site's (550, 365, 399 against 498, 390, 432 ms), so the
  split by build is valid: hidden tabs 67 to 70% on `direct`. The past-season rows
  follow from H's measured render parts and the report's network inputs, and the
  revision's subtraction of the document's 72 ms for a kept HTML page is right.
- **The vantage point.** No statement resting on "a datacenter" remains in either file.
  San Jose against Los Angeles: 53 to 54 against 77 to 81 ms on the data address and
  72 against 85 ms on the site address, in the same afternoon runs, as
  `harness/d2-edge-waits.txt` shows; no `direct` morning run was answered from San Jose
  (the 574 morning responses from there are all on `phone`), and 204 of H's 540 load
  runs were wholly from San Jose.
- **Dependence on the details file.** The main report can be followed alone, with one
  exception: `broadband` appears in section 4 and is defined only in the details.
