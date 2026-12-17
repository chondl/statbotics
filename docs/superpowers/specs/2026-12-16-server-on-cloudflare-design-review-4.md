# Review 4 of the server-on-Cloudflare design

Reviewed: [the design](2026-12-16-server-on-cloudflare-design.md), read once from top to
bottom as its reader: the owner, who made the main decisions, approves the design and its
six phases from the page alone, and was not present at the measurements. Line numbers are
the design's. The five linked files exist and the three in-page anchors resolve; no linked
file was read for content.

Severity: **High** would mislead the approval or the rollout; **Medium** stops the reader
or leaves a gap; **Low** is a small disagreement. Each finding names the lens or the
check it belongs to: L1 to L4 are the four lenses; C1 is the numbers, C2 the rollout, C3
the design as it is to be, C4 one name per thing.

Counts: 3 High, 10 Medium, 24 Low.

## High

- **H1 (C1, L1)** — 2026-12-16-server-on-cloudflare-design.md:44 — "As a yearly average
  the design is under $50 across its whole range" — the sentence is the budget verdict,
  and it holds only for the figures the month table keeps; the page itself prices three
  things the table leaves out, and the first alone breaks it. (a) Two row stores taking
  turns, which the build may choose in phase 1 by the rule at line 303 without asking,
  adds "up to about $64 a competition season" (line 306): $572 + $64 = $636 a year, $53 a
  month, and the first competition month becomes $50 to $224. (b) Superseded files
  awaiting removal, "up to $2.22 a month" (lines 333 and 524), which line 334 says the
  month figures leave out. (c) The hours of events elsewhere, "each at the hourly figure"
  (line 527), which no month figure includes. The high end is the relevant end: line 553
  expects the writes "in the upper half of each range" — state the yearly range with the
  left-out items added, in the Summary's cost row, the budget paragraph and line 571
  (with two row stores: $19 to $53); say that the high end can pass $50; and either make
  the choice of two row stores the owner's, with an item under "What you need to do", or
  say that approving the design approves the rule and its cost.

- **H2 (C2, C3, L1)** — 2026-12-16-server-on-cloudflare-design.md:770 — "Whether the
  zone's plan keeps an edge copy until a purge and how fast a purge takes effect. The
  documentation says both hold; phase 5 times them." — the page says in three other
  places that phase 1 does this (line 39 "phase 1 tests that"; line 54 "Phase 1's test of
  the edge waits for them"; line 627 "an edge copy is shown to last until it is purged
  and a purge is timed"), and phase 5's risk (line 704) still says "no measurement here
  has shown" what phase 1 will have measured by then. The reader cannot tell whether this
  feasibility risk is retired in phase 1, while nothing depends on it, or carried to
  phase 5; and line 585 names only two risks as put first — settle on phase 1; change
  line 771 to "phase 1 times them on a test file"; rewrite phase 5's risk as what remains
  after phase 1 (the purge at a real publish, the protections); and name the edge
  behaviour as the third risk settled early at line 585, or say why it is not one.

- **H3 (C2)** — 2026-12-16-server-on-cloudflare-design.md:582 — "has a way back that is
  one deploy until phase 6" — phase 5 deletes superseded files ("superseded files are
  removed once", line 694), which no deploy restores, and phase 5's way back (line 703)
  names only the schedule and the 60-second lifetime. The rule it runs by has a hole on
  the page: it deletes "every file that neither the index in force names nor the index as
  it stood 7 days before" (line 327), so a file first written and then superseded inside
  the last 7 days is named by neither index and is deleted, although the stated margin is
  7 days superseded (line 324). The May date is chosen so that this cannot happen; "in
  December" (line 325) and "once at the move" have no such condition, and offseason
  events run to Sat 12-19. The page also does not say where "the index as it stood 7 days
  before" comes from when "no list is kept between" (line 326) — say in phase 5 that the
  removal cannot be undone, what is checked before it deletes (for example a count and a
  sample of what it would delete, recorded first), and the condition under which it runs
  (no publish in the 7 days before, or a rule that keeps every file named by any index of
  the last 7 days); state how the earlier index is kept; correct line 582.

## Medium

- **M1 (C1, L3)** — 2026-12-16-server-on-cloudflare-design.md:40 — "$5 to $15 with no
  events; $50 to $160 and $44 to $101 in the two competition months" — the Summary's cost
  row sets "$25.60 in an offseason month" beside three designed figures, none of which is
  the designed offseason month; that figure, $17 to $38 for 7 months of the year (line
  567), appears only in the month table, so the one like-for-like comparison (it may cost
  more than as of Wed 12-16 in most months) is missing where the owner looks first — add
  "$17 to $38 in a month with offseason events" to the Summary row.

- **M2 (C1, L3)** — 2026-12-16-server-on-cloudflare-design.md:466 — the lateness table —
  the designed columns have no row for waking the pipeline container, although it is
  "awake only when there is work" (line 20) and line 119 gives 37.6 s at the median for a
  new instance to load the pipeline tables. That applies to "An event is live but no
  match is being played ... within about 8 min" (line 243, where "the container wakes
  only when something changed", line 509) and to the first score of a day. The designed
  partial run (30 s, 51 s) and full run (261 s) are the server's times at Google; the
  page gives no run time in the pipeline container, and "What is not known" does not list
  either point (phase 4's first part records run times, line 674) — add the row, or say
  the container is kept awake through match play and what waking costs elsewhere; add
  "run times and start time of the pipeline container" to "What is not known" with phase
  4 as the place it is measured.

- **M3 (C2)** — 2026-12-16-server-on-cloudflare-design.md:683 — "and the same lateness as
  before" — phase 4 switches "on a day on which no event is live" (line 676), no match is
  played before the competition season (line 589), and the test copy of TBA's data
  appears only in phase 5 (line 698), so nothing shipped by phase 4 lets this lateness be
  observed — move the test copy of TBA's data to phase 4, or replace the check with what
  can be seen then (the tick fires on time, and a run starts and publishes within the run
  times recorded in the first part).

- **M4 (L1, L3)** — 2026-12-16-server-on-cloudflare-design.md:244 — "No event is live |
  every 2 hours" — the table's three rows read as exclusive states, yet line 249 says
  "The two-hour asking covers every event of the season, settled ones too". On the 243
  days on which an event is live (line 755), which include the whole competition season,
  the page does not say whether the season-wide asking still happens, so the Summary's
  "A change of an event's teams ... within 2 hours" (line 38) and the correction to a
  settled event are unsupported exactly when team lists change most — say that the
  two-hour asking about every event of the season runs at all times, beside the faster
  asking about live events, and show it so in the table.

- **M5 (C2)** — 2026-12-16-server-on-cloudflare-design.md:590 — "a competition day of
  2026 is run through the pipeline from its stored TBA data, match by match, publishing
  to the row store" — the page does not say which row store: the one that "receives every
  real publish" (line 289) is compared with the pipeline tables after each publish (line
  618) and with the server's answers in phase 2, and a replayed 2026 day written into it
  would make both differ. It also does not say which day: a week 1 publish is about
  20,000 rows against about 4,000 (lines 540 to 541), and the rule at line 303 that
  chooses two row stores is decided by this timing. The "real publishes" of the phase
  fall where no match is played, so the replay carries the whole decision — say the
  replay writes to a second row store at the test address (or how the real one is
  restored), and that it includes a week 1 day.

- **M6 (L3, C1)** — 2026-12-16-server-on-cloudflare-design.md:218 — "the cap on requests
  in flight is exact" — a count kept at each Cloudflare location cannot be exact, and the
  only hint of how it is kept is the cost table's "Durable Object time, for the row store
  and clients' queues" (line 518). If each request passes an object for its client, the
  page does not say where that object runs or what the extra hop adds, and no latency
  figure includes it (the burst was "measured with no cap", line 396); "$0 to $8 a month"
  rests on the number of such objects, which is not stated either — add to "Heavy
  clients" one sentence on what holds a client's queue and where, and its expected cost
  in milliseconds per request, marked computed or not measured.

- **M7 (C3)** — 2026-12-16-server-on-cloudflare-design.md:390 — "not measured as built;
  3.1 s for a Python container on Cloudflare" — a rejected option's figure stands in the
  column headed "As of Wed 12-16", where the reader takes it for the present system. More
  of that option and others remain in the body: lines 168 to 170 (the Python container's
  15.7 s), 181 to 182 (Python in a Worker), 215 to 216 (Cloudflare's rate-limit rules),
  318 to 321 (a paragraph on why an R2 lifecycle rule cannot do it), 408 to 409 ("a
  request sent only to keep the row store busy would hide it") and 413 to 414 (DuckDB in
  a Worker). Lines 311 to 316 tell how the nightly job worked and failed, which belongs
  under "What is wrong as of Wed 12-16" — remove the Python container's figure from the
  table; keep at most one short clause of reason per decision; move the nightly job's
  history to the section that owns the present faults.

- **M8 (C2, L3)** — 2026-12-16-server-on-cloudflare-design.md:70 — "everything shipped
  before kickoff in January 2027, most of it in the week of Mon 12-14" — the page states
  the target and, elsewhere, the waits that bind it (3 days of real traffic in phase 2,
  line 646; a switch only on a day on which no event is live, line 676, with events to
  Sat 12-19 and live for 84 hours after; seven days before phase 6, line 709; the
  owner's reading of the limits' log; the token permissions), but never says whether the
  rollout as designed meets the target or which phases fall after it — add one sentence
  under the target saying what the stated waits allow and what they push past the week of
  Mon 12-14.

- **M9 (C2)** — 2026-12-16-server-on-cloudflare-design.md:66 — "Nothing else." — the list
  is not shown complete. Phase 5 "reviews those settings" (line 493), and the deploy
  token only "reads the zone's analytics and security settings" (line 53): if the review
  ends in a change, the change needs a permission or the owner, and no item says so. The
  page records what the token refuses for the cache, but not whether it can create what
  phases 1 and 4 ship (a Durable Object, a container, a second R2 bucket, a scheduled
  Worker), nor who gives the image workflow its Cloudflare credential. Phase 5's check
  "A change made in a test copy of TBA's data reaches the edge" (line 698) also does not
  say how a test change is kept from readers' pages in production — add the missing item
  or state that the token was read and covers each; say what the test change touches.

- **M10 (C1)** — 2026-12-16-server-on-cloudflare-design.md:538 — "a publish every five
  minutes of match play, about six matches each" — the low end's publish counts do not
  follow from six: 17,400 matches of weeks 2 to 8 in 2,500 publishes is 7.0 a publish and
  2,600 of week 1 in 360 is 7.2 (six would give 2,900 and 433 publishes). The rows per
  publish do not follow from their parts either: "about 4,000 rows" (line 540) and "about
  2,500 files" (line 544) for a publish of six matches are stated beside 1,310 rows and
  960 files a match with no word on how much of six matches' changes overlap. The low end
  of every cost range rests on these two figures — say "about seven matches", and say
  that the 4,000 rows and 2,500 files were measured for such a publish, or how they were
  computed.

## Low

- **(C1)** line 265: "about 5 s" for 40,000 rows "makes about 0.4 s for the 4,000 rows";
  it makes 0.5 s.
- **(C1)** lines 270, 273, 532, 758: a match changes "about 960" prepared files, of which
  "about 930" have new addresses, leaving 30 with a fixed address (the Backlog's "about
  30"); line 270 purges "about 16 addresses". Say whether 16 or 30 files have a fixed
  address, or that 16 are of live events.
- **(C1)** line 333: 130 GB at "$2.22 a month" is $0.017 a GB; the page gives no storage
  price, and R2's list price of $0.015 gives $1.95. State the price used.
- **(C1)** line 558: the first competition month's "about 63 million" is 52 plus half of
  weeks 2 to 8 (11.4); "half of the rest" with the offseason million is 63.9, and the
  second month's "about 12 million" includes that million. Say which. The charge of $13
  holds either way.
- **(C1)** lines 506 and 503: "7 months with about 11 offseason match days" (77, against
  80) and "3 months with no event", while offseason events run Fri 05-15 to Sat 12-19,
  which touches eight calendar months and leaves two. Say how the months were counted;
  eight and two give $240 to $595, $20 to $50.
- **(C1)** lines 568 to 569: the competition months carry no "container on other days
  ($0 to $2)", although about six days of each are not match days.
- **(C1)** line 755: "$442" for 243 days awake and idle; 243 × 24 × $0.076 is $443. The
  same row's "$171 to $400" is 128 match days plus charged writes and leaves out the
  container on other days, which the month table includes ($169 to $416 from the month
  table's parts).
- **(C1)** lines 35 and 39: "about 50 to 75 ms more" when the edge does not hold the
  file; the table at lines 450 to 451 gives 54 to 60 ms at the median and 62 to 64 ms at
  the 90th percentile.
- **(C1)** lines 121 and 126: 32,206 requests in about 17 hours of latency lines, against
  "31,000 on its busiest day" of the 30 days before. Both can be true; one clause on why
  the later window is busier would stop the reader wondering.
- **(C1)** lines 526 and 253: fourteen awake hours end at "19:00 Pacific", while matches
  count as being played "to 20:00 at the event".
- **(C1)** lines 472 and 768: the designed "publish's writes and purge" row adds 5 s and
  10 s, while as of Wed 12-16 the file writes are "within the run"; say whether the
  designed 5 s holds the file writes or only the row writes and the purge.
- **(C2)** lines 616 and 634 to 635: phase 1 says a client sees "Nothing" and "Its
  failure costs nothing a client sees", yet its sending step lengthens each run, "during
  which the server stalls" (line 615). Say by how many seconds.
- **(C2)** lines 610 to 615: phase 1's "What ships" does not list the check after each
  publish, the API latency lines written by the API Worker, or the fix of the `/v3/year`
  routes that line 812 places before the answers are recorded; its checks rely on all
  three. It also does not say the row store is created with the eastern hint, which
  cannot change later (line 175).
- **(C2)** line 632: "The cause of the slow first requests after an idle period is found"
  is a check with no outcome stated for the case that it is not found.
- **(C2)** line 582 against line 684: phase 4's way back is resumed jobs and "the state
  copied back", limited to seven days, not "one deploy"; phase 3's way back (the server
  "still current") ends when phase 4 switches, which the page does not say.
- **(C2)** lines 642 and 655: the limits ship in phase 2 and the cache in phase 3; say
  whether the cache answers during phase 2's comparison. No phase says when the Worker in
  front of the primary API address goes (line 735 counts only the legacy address's
  Worker among those that remain).
- **(C2)** lines 323 and 787 to 803: nothing says what starts the twice-yearly removal;
  the documentation and guard changes under "Differences from the code as built" are in
  no phase. No phase measures latency for clients on the west coast and abroad (line
  777), which phase 2's side-by-side latency lines could.
- **(C3, L1)** lines 374 to 376 against 778 to 779: the pipeline's record gives "the
  lateness from the field to the mirror" in the body and measures "from the field to TBA"
  in "What is not known".
- **(C3)** lines 233 to 234 against 774: the body states 8 GiB as "the size a full run
  needs"; "What is not known" says a full run in 8 GiB on Cloudflare is not yet shown.
  Line 234 does not say where it ran out of memory at 2 and 4 GiB.
- **(C4)** "as built" and "as of Wed 12-16" both name the present system (lines 384, 390,
  573 against the table headings), and "as built" also marks what stays unchanged (lines
  274, 350, 678). Use "as of Wed 12-16" for the present system only.
- **(C4)** "the plan" is the Workers Paid plan at lines 299, 305 and 517 and the zone's
  Free plan at lines 705 and 770; "this plan" at line 754 could be either.
- **(C4)** "measures" (line 197) and "the limits" (lines 216, 219, 642) for the cap and
  the budget, with caching a measure but not a limit; "the removal" (line 327) and "the
  clean-up" (line 689); "at the move" (line 325) for what ships in phase 5, while phase
  4 is titled "the pipeline moves"; "the watcher's calendar" (lines 689, 793) against
  "on a schedule" (line 236); "reprocessing" (line 542) for a full run.
- **(L2)** used and never defined on the page: "the tick" (line 133), "the index" (line
  274), "run lines" (line 87, inside Terms), "lookup" (line 34), "the private R2 bucket"
  (line 193, before "a private R2 bucket" at line 278). The Summary uses "prepared
  files" and "the static-files rule" before Terms. The Summary's "Three parts" (line 12)
  leaves out the watcher.
- **(L3)** lines 807 to 810 and 814 to 815: the 2027 teams table and the fallback guard's
  counts support no conclusion of this design; move them to the repository's backlog.

## The lenses

- Lens 1: 2 High (H1, H2), 1 Medium (M4), and the Low items marked L1. Checked: every
  figure and claim that appears more than once (latency, lateness, cost, sizes, counts,
  dates and weekdays), and status statements between the Summary, the phases and "What is
  not known".
- Lens 2: Low items only. Checked: every term at first use against Terms and the page
  above it.
- Lens 3: 4 Medium (M1, M2, M6, M8) and one Low item. Checked: each conclusion for a fact
  on the page and each figure for what it measures.
- Lens 4: pass. The set is one main document with no document map; within it the
  repeated figures (the burst of 33, the lateness totals, the cost ranges) are headline
  figures beside their owning tables.

## The arithmetic, redone

What follows from its parts as stated, so that it need not be checked again:

- The lateness table: 180 to 210 s (about 3.5 min); 471 s and 732 s (8 and 12 min);
  65 s (about 1 min); 232 s and 493 s (4 and 8 min); behind 503 s, 974 s and 735 s (16
  and 12 min); live with no match played, 472 s (about 8 min). Phase 5's "2.5 minutes
  sooner" is 3.5 less 1.
- The write table: every product and both totals (18.2 and 75.8 million rows; 7.7 and
  27.1 million files; $35 and $122 at $4.50).
- The rows charged: 63.4 − 50 = 13.4 million, $13; the second month under 50 million;
  two row stores at the high end 126.8 − 50 = 76.8, $77, which is $64 more.
- The month table: $5 to $13; 11 and 24 match days at $1.06 and $2.07; files $20 to $84
  and $14 to $38; every row's sum; $228 and $572; $19, $48 and $33.
- The container: $1.06, $2.07 and $3.55 from the hourly figures. Google's four parts sum
  to $20.60, and $25.60 with the plan.
- The clients: 7.7 and 5.8 requests a minute from the two counts over 30 days; 89.7% of
  650,293; 600 is twelve times 50; 4 × 75 ms is 0.3 s; 20,000 pages every 15 s is 1,333
  a second.
- The Backlog's $135 (122 + 13) and $863; 48 + 80 + 237 = 365.
