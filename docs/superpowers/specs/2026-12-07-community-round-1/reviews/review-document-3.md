# Document review 3: community round 1

Reviewed at commit 81b0a5f, with the four lenses of the reviewing-a-document skill, plus
three specific questions: passages left over from the old design, decisions a builder
cannot act on, and terms with two meanings or two terms for one thing.

- **design** is [the main document](../../2026-12-07-community-round-1-design.md).
- **overview** is [the implementation overview](../implementation-overview.md).

Line numbers are those of the files at that commit. Each finding is marked **blocks the
build** (a builder following the text would build the wrong thing, or cannot choose) or
**does not block** (misleads or slows the reader, but the right reading can be recovered).

Counts: 6 findings block the build, 17 do not. By lens: Lens 1, 19; Lens 2, 1; Lens 3, 2;
Lens 4, 1.

## Findings that block the build

### B1. The event page's request for a refresh is both removed and kept (Lens 1)

Item 16 removes it; six other passages still describe it as present, and the Terms entry
for "Refresh" is built on it.

- design:139 and design:1824 — "The event page's signal to the server is removed" — this
  is the decision.
- design:72 — "within about five minutes of the posting while anyone has the event's page
  open (within the hour otherwise)" — this is the old design, in which an open event page
  hurried the refresh. Under the round the refresh runs every five minutes while events
  are being played, whoever has a page open — Fix: "within about five minutes of the
  posting, plus the refresh itself".
- design:202 — "Refresh: the mirror asks The Blue Alliance (TBA) for changes once an hour,
  and at most every five minutes when a page asks for it" — the defined term states the
  behavior the round removes — Fix: "once an hour, and every five minutes while an event
  of a live season is being played".
- design:178 — "an event page's request for a refresh is answered 'busy'" — assumes the
  request exists — Fix: delete the clause, or say it applies only until the ship that
  removes the request.
- design:2066 — "Whether the event page's own request for a refresh is still wanted once
  the mirror refreshes on a schedule; it stays as it is in this round." — the direct
  opposite of design:1824 — Fix: delete the sentence.
- overview:178 — "The event page's existing ping is unchanged." — this sits inside the
  block that says "these win", and contradicts overview:553 ("Removed: the event page's
  `/ping/event/{id}` call") — Fix: delete the sentence.
- overview:40 — "The event page's freshness ping keeps its own wider window ... a separate
  rule named the freshness window" — a rule for a call that is removed — Fix: delete the
  sentence.
- overview:223 — "the freshness ping on load and with each one-minute re-read while any
  event is running ... the home page does, by design" — contradicts overview:161 ("No
  call to the server from the home page. No ping.") — Fix: delete lines 223 to 226.
- overview:657 — "holds the pipeline lock so a read-triggered ping answers busy" — same
  leftover — Fix: delete the clause.

### B2. There is no single order for the rollout, and the three partial orders disagree (Lens 1)

- design:178 — "Past-season reprocess of every season from 2002 to 2025 ... Once after the
  round ships" — against design:136 and design:1820, "2017 to 2024 are reprocessed in one
  ship and the fallback is removed in the next", and overview:589. The reprocess cannot be
  both after the round ships and before the ship that removes the fallback.
- overview:645 to 672 ("Rollout") — "1. `make ship`. 2. `make reprocess-curr-year` ... 3.
  `make reprocess-year YEAR=…` for every year from 2002 to 2025" — the section names
  neither the second ship that removes the fallback, nor the copy to Cloudflare's storage,
  nor the cutover of overview:546 to 550. A builder cannot tell whether the reprocess runs
  write to Google's storage and are then copied, or write to Cloudflare's storage, nor
  where the cutover falls relative to the two ships.
- design:1765 — "2017 to 2024 are reprocessed so that their prepared files are where the
  site looks ... Each past season gets its Noteworthy file" — the Noteworthy file of every
  past season is written by that season's reprocess (overview:504, overview:666), so
  removing the fallback after only 2017 to 2024 leaves the Noteworthy tab of 2002 to 2016
  and of 2025 showing "Could not load this page's data". The document does not say what
  2002 to 2016 and 2025 have today, nor that the fallback waits for all 24 runs.
- Fix: one numbered sequence in overview "Rollout", covering the ships, the 24 reprocess
  runs, the copy, the cutover and the fallback removal, with the condition for removing
  the fallback stated as "every season from 2002 to 2025 has every file on the declared
  list". Design:178, design:136 and overview:589 then each say one sentence and link to it.

### B3. The overview's item 4 holds two designs for the home page's data (Lens 1)

The block at overview:139 to 188 says it wins, but the text below it is not removed, and
the winning block itself carries two leftovers.

- overview:192 to 213 — "Home page file ... Built for `CURR_YEAR` ... `changed_at` ... into
  a small `no-store` object at a fixed key" — one file plus a separate stamp object,
  against overview:161 to 176 (listing file and live file, "The last-check stamp is in
  the live file, not a file of its own") and design:795 to 801 — Fix: delete lines 190 to
  213 and 219 to 226, keeping the "Backend" and "Result not in yet" bullets.
- overview:627 — "Home page file | Current year only; fixed key | ... | Each cycle that
  changed something" — one file, and rewritten only on change, where the live file is
  rewritten at each refresh check (design:180) — Fix: two rows, listing file and live
  file, each with its own rewrite rule.
- overview:180 — "Store coordinates per event from a city table built into the backend
  (for example GeoNames)" — inside the winning block, against overview:309 to 322 and
  design:769 (a checked-in table made by a script from FIRST's event search). Item 7's
  block says it wins over "the home page section", so two blocks each claim to win — Fix:
  replace with "coordinates come from the location tables (item 7)".
- overview:185 — "candidates: a response-header transform rule using the visitor-location
  fields, or a small Worker returning `request.cf`" — a Worker on a page's request is
  forbidden by item 16 (overview:560, design:149) — Fix: delete the Worker candidate.
- overview:220 and overview:694 — "Follow and the filters in `localStorage`", "home
  filters" — the home page has no filters (design:719, overview:144) — Fix: "Follow and
  the open or closed rows".

### B4. Whether the Noteworthy boards are renamed in this round is undecided on the page (Lens 1)

- design:2452 — "'Highest Clean Scores' → 'Highest scores'; 'Highest Combined Clean
  Scores' → 'Highest combined scores'; the losing, auto, teleop and endgame boards lose
  their capitals." — these are item 10's board names, listed under "Differences from the
  site as built" as changes of this round, while design:52 says nothing of item 10 is
  built and "the Noteworthy tab stays where it is". A builder cannot tell whether the six
  Noteworthy tables keep today's titles — Fix: delete the line (if they wait with item 10)
  or move the renaming into item 12 as a decision of this round.
- design:1499 — "The same names appear everywhere on the website a playoff match does: ...
  the Records match boards ('2026cancmp Playoff Match 4')" — the list omits the Noteworthy
  tab, which stays and lists playoff matches — Fix: replace "the Records match boards"
  with "the Noteworthy tab".

### B5. Item 7's source of data is described two ways, and the outside-systems section still describes the old one (Lens 1)

- overview:798 — "Stand-in: none. FIRST is linked, never fetched" — against overview:313,
  where the script fetches FIRST's search service, records its answers and must "fail
  loudly". The section "Assumptions about outside systems" has no entry for that service,
  so the builder has no statement of what is observed, what is believed and what stands in
  for it in the script's tests — Fix: add an entry "FIRST's team and event search" with
  the observations of overview:313 to 322, and correct line 798.
- overview:811 to 817 — "Census tables ... the derived California table is committed code
  data" — and overview:338 to 347 ("a static California table of ZCTAs ... aliases North
  Hollywood, Winnetka, Carmel and Ventura"), and overview:853 ("121 of 122 roster teams by
  rule plus the alias") — the earlier design, in which the backend placed teams at run
  time. Lines 338 to 347 are overridden by the block above them; the outside-systems entry
  and the tests row are not named by that block — Fix: delete overview:339 to 342 up to
  "a half on team", rewrite the Census entry as "used by the script only", and restate the
  tests row over the script's recorded answers.

### B6. The overview's tests table, prepared-files table and rollout still build sprites, record files and team colors (Lens 1)

The "these win" blocks at overview:231 and overview:449, and the deferral note at
overview:375, name some sections they override but not these, so a builder reading the
tables alone builds the old design.

- overview:851 — "sprite cells over recorded media answers; sprites registered in the
  manifest survive garbage collection ... Frontend: sprite cell position" — icons are JSON
  icon files with no sprites (overview:235) — Fix: restate the row for icon files.
- overview:860 — "14 | Backend: colour validation and keep-previous rule. Frontend: colour
  pair to fill, ring and swap" — item 14 is dropped — Fix: delete the row.
- overview:801 to 809 — "FRC Colors ... Stand-in: a fake serving the recorded answer ...
  Record: the `?all` answer" — tells the builder to record and fake a system the round
  never reads — Fix: delete the section, and "FRC Colors" from overview:842.
- overview:453 to 459 — "Backend: daily fetch of `?all` ... Frontend: fill, ring, dark
  edge, near-white swap; credit line" — under a heading that says nothing is built — Fix:
  delete the five bullets.
- overview:292 and overview:301 — "item 14 shares the index", "item 14 for the unticked
  state" — dependencies on a dropped item — Fix: delete both clauses.
- overview:628 to 632 — the rows for sprites, `avatars/{year}/{team}.webp`,
  `records/{year}`, `records_holders/{year}` and `records/all` — Fix: one row for the icon
  files (fixed names, a day's cache, kept from garbage collection how: overview:252 leaves
  this open and it needs an answer here), and delete the record rows.
- overview:505 — "(and the new record and icon files)"; overview:666 — "writes the icon
  sprites, record files"; overview:672 — "5. After step 3: recompute `records/all`." —
  Fix: delete "record", write "icon files", delete step 5.
- overview:274 to 291 — the Storage, Past seasons and Frontend bullets on sprites — these
  are overridden by the block at overview:231, but stay on the page — Fix: delete them.

## Findings that do not block

### N1. "What this round adds to run" says a skipped reprocess leaves seasons slow (Lens 1)

- design:178 — "Past seasons keep today's match names ... and 2017 to 2024 stay slow." —
  assumes the fallback. With the fallback removed those seasons' pages show "Could not
  load this page's data" — Fix: "and the fallback cannot be removed (item 16)".

### N2. Records is still presented as built in passages outside item 10 (Lens 1)

Design:55 and overview:375 cover these with one blanket sentence, so the reading can be
recovered, but each passage reads as a statement about this round.

- design:537 — "this picture predates the finished pages: ... the header lacks Records" —
  says the finished header has a Records link; the finished mockups do draw one
  (`mockups/final/home.html`, `events.html`, `teams-bubble.html` and others), and
  design:7 says the pictures show "every item of the round drawn in together" — Fix: at
  design:7 add "the pictures still draw a Records link in the header, which is not in
  this round", and delete "and the header lacks Records".
- design:558 — "what each record board ranks and its rules" — help text the round does not
  need — Fix: delete the clause.
- design:893 — "and the Records team boards"; design:1520 — "or a record value on a
  Records board"; design:1527 — "Records boards"; design:1645 — "the Records boards (their
  first column is the board's place)" — Fix: delete each mention.
- design:249 — "Board: one record leaderboard on the Records page ..." — a term of a
  deferred item in the round's Terms — Fix: move it into item 10.
- overview:7 — "board" in the list of terms; overview:39 — the "Record boards" owner row;
  overview:132 — "the All records view panel and one panel per board"; overview:609 —
  "Records match boards (item 10 ...)"; overview:614 — "new pages (home, Records)";
  overview:617 — "EPA leaders"; overview:681 and overview:682 — the `/records` pages and
  their query string; overview:786 to 788 — "the 2026 records inputs needed for board
  checks ..."; overview:856 — the tests row for item 10; overview:873 — "Whether the
  Records boards' predictions match" — Fix: delete each, or move all of them under the
  item 10 heading where the deferral note stands.

### N3. Two alerts remain in three places (Lens 1)

- overview:881 — "Whether two alert policies stay in the free tier." — against
  overview:601 ("one log-based Cloud Monitoring policy") and design:2349 ("The second
  alert of the earlier design ... is dropped") — Fix: "whether the one alert policy".
- overview:830 — "the policies are code ... after creating them" — Fix: singular.
- design:1899 — "whether the alert rules stay in the free tier"; design:143 — "the email
  alerts"; design:1895 and the heading at design:2340 — "Email alerts" — plural where
  design:120 and design:195 say one alert, at most one email a day — Fix: "the email
  alert" throughout. Design:1899 also never says whose free tier (Lens 2) — Fix: "Google
  Cloud Monitoring's free tier".

### N4. Decided choices are still written as open (Lens 1)

- design:83 and design:1503 — "under the recommended choice 13"; design:1603 — "Under
  choice 13's recommended option"; design:182 — "Every five minutes under the recommended
  option"; design:1531 — "Choice 12 asks whether a mark joins the color." — choices 5, 12
  and 13 are decided (design:159 to 165). Design:1531 leaves item 12's own text without
  the mark that was decided — Fix: state each as decided; at design:1531 write "A check
  mark joins green and a cross joins red (choice 12)".
- overview:20 — "assumes the choices under 'Still to decide' resolve as recommended" and
  then overview:106 ("Depends on: owner choice 2"), overview:134 ("owner choices 3 and 4
  (fixing the Breakdown colours and key line removes two sentences)"), overview:177
  ("recommended every five minutes"), overview:350, overview:371, overview:422, overview:433
  ("the win prediction mark if owner choice 12 adds it"), overview:471 ("If owner choice 16
  includes ranks") — all decided. Choice 3 was decided against its recommendation and
  choice 4 as four fixes, not two, so "as recommended" misleads for both — Fix: state the
  decided outcome in each, and drop "Depends on" for decided choices.
- overview:9 — "Revised Tue 2026-12-08 after the three reviews" — the file carries
  decisions of Thu 12-10 — Fix: update the date line.

### N5. The site index figures do not add up (Lens 1)

- design:1786 — "Of its 9,252 entries, 8,494 are one per team ... What remains is 727
  entries" — 9,252 less 8,494 is 758. Overview:565 has the same three figures (4,691 plus
  3,803 is 8,494; "Without them: 727"), and its breakdown of the remainder (340, 224, 150)
  sums to 714 — Fix: measure again and state which entries besides the per-team ones left,
  or correct the figure.

### N6. Two terms defined in Terms describe today, not the round (Lens 1)

- design:211 — "Site index: the list of every prepared file, 128 KB compressed, which
  every open page re-reads each minute" — after item 16 it is about 11 KB, does not list
  per-team files or past seasons' files (design:1786 to 1790), and the home page's two
  files are outside it (overview:161) — Fix: define it as it is to be, and leave the
  128 KB figure in item 16's "Today" column.
- design:217 — "Fallback: what a page does when its prepared file is missing: it asks the
  server instead" — present tense for a behavior the round removes — Fix: "what a page
  does today ...; item 16 removes it".
- overview:201 — "so the one-minute re-read does not also fetch the 128 KB manifest" —
  same stale figure (removed with B3's fix).

### N7. "The server" names two different things, under five names (Lens 1)

- design:49 — "The site's server is retired; the Google server stays for the rebuilds and
  the public API" — against design:1772, "The site's server at Google is retired": both
  servers are at Google, so "the Google server" does not tell them apart. The document
  also writes "the server" (design:210, design:217, design:2030), "the mirror's server"
  (design:795, design:1728, design:1811), "the site server" (design:1778) and "the site's
  server" (design:1751). The fallback goes to one of them and page HTML comes from the
  other; neither is in Terms — Fix: define two terms in Terms, for example "site server"
  (serves each page's HTML today, retired by item 16) and "data server" (runs the refresh
  and answers the API, stays), and use only those.

### N8. Four names for the work that the refresh does (Lens 1)

- design:50, design:1739, design:1779, design:1839 — "the rebuilds", "the rebuild at
  Google writes them", "a change at the heart of the rebuild"; design:1347, design:1384 —
  "a recompute", "continuous recompute"; design:56 — "the update of EPA and statistics";
  design:1841 — "a cycle"; design:1810, design:1879 — "the pipeline"; design:180,
  design:2035 — "refresh check", "a check". Terms defines only "Refresh". A reader cannot
  tell whether "the rebuild" is the refresh, the past-season reprocess or both — Fix:
  define "rebuild" once if it means both (refresh and past-season reprocess), and write
  "refresh" wherever only the refresh is meant; drop "recompute", "cycle" and "pipeline"
  from the main document.

### N9. "Health check" and "data check" are one thing (Lens 1)

- design:252 — "Health check: one of item 17's automatic checks" — against design:1894,
  "Data checks at every refresh", design:868 and design:2366, "item 17's data checks",
  design:187, "item 17's checks", and overview:598, "Invariants". The rollover rehearsal
  is also an automatic check of item 17 but is a test, not a health check, so the
  definition is too wide as well — Fix: one name, "health check", defined as "a check of
  the data that runs at every refresh"; replace "data check" throughout; in the overview
  say once that a health check is implemented as an invariant.

### N10. "Board" and "match board" mean two things (Lens 1)

- design:47 — "The two filtered match boards stay as they are" — here the Noteworthy tab
  and Upcoming Matches with a filter (design:1794 to 1798). Design:249 defines "board" as
  "one record leaderboard on the Records page", and design:1308, design:1345 and
  design:1349 use "match board" for a Records board. Design:2055 and design:2384 use the
  phrase again without saying which — Fix: with "board" moved into item 10 (N2), call the
  two exceptions "the filtered Noteworthy tab and the filtered Upcoming Matches tab"
  everywhere.

### N11. The overview's vocabulary is not the main document's, and its opening says it is (Lens 2)

- overview:4 — "it ... defines every term used here (being played, running event, ...)" —
  the main document has no "running event"; its term is "listed event", which is wider
  (being played, or starting within four days). The overview then uses "running" at
  lines 40, 197, 199 and 223 — Fix: replace "running event" with "event being played" or
  "listed event" as meant in each place.
- The overview uses, undefined, a second name for each of these terms of the main
  document: "manifest" for site index; "bucket", "blob" and "object" for prepared file and
  Cloudflare's storage; "cycle" for refresh; "trailing year" for the previous season while
  it is live; "invariant" for health check; "ping", "freshness ping" and "read-triggered
  ping" for the event page's request for a refresh; "declared list" for the one list of
  files; "year" for season. The engineer is told the main document is the only
  prerequisite — Fix: one table near the top of the overview, "name in the spec / name in
  the code", and one name for the ping.
- "Fallback" is defined as asking the server, and is also used for other things:
  overview:35 ("fall back to today's rendering"), overview:43 ("Icon fallback year"),
  overview:264 ("fall back to `/team/{key}/media/{year}`"), design:865 ("the starting rule
  falls back to follows only") — Fix: reword these four.

### N12. The overview's item 8 and item 1 each put a sentence on the page that the main document removed (Lens 1)

- overview:356 — "match page section; offseason sentence" — against design:1147, "Nothing
  on the page says so; the help panel explains" — Fix: delete "offseason sentence".
- overview:88 — "before the first pick, the message naming the last qualification match" —
  the message at design:279 names no match ("Alliance selection is next. Qualification
  matches are over.") — Fix: quote the message, or link to it.

### N13. How many events a week holds differs in three places (Lens 1)

- design:816 — "A week has 20 to 40 events" — against design:719, "a week has at most
  about 50 events", and the page's own example of 44 listed events (design:695) — Fix:
  one figure with its measure, for example "the list held at most N events on any day of
  2026".
- design:100 — "None; four smaller points below" — the list below has six points on
  item 4 (1, 2, 3, 4, 8 and 14) — Fix: "six".

### N14. The status line has two names and item 1 exceeds the stated limit (Lens 1)

- design:31 — "A state that would otherwise be blank keeps one short status line" —
  item 1 calls it a "status message" and makes it two lines (design:270, design:278), and
  design:368 says it is "the only prose the item puts on a page" although the Playoff
  Matches tab has its own line (design:270) and the Alliances tab has "Alliance selection
  under way" (design:297) — Fix: one name, "status line"; say at design:31 that item 1's
  is two lines; correct design:368 to "three status lines".

### N15. Item 10's full design and three closed choices stay in the main document (Lens 3)

- design:1235 to 1392 — the whole of item 10, about 160 lines, and design:2146 to 2185
  (choices 9 and 10) — facts that support no decision in this document, since the item is
  "not in this round, and not reviewed". Most of N2 and N10 exist because this text is
  still in the flow — Fix: move it to [records.md](../notes/records.md) and leave three
  sentences and a link under the heading.
- design:2293 to 2315 — choice 15, for a dropped item — Fix: the same, into
  [icons.md](../notes/icons.md).

### N16. Two passages pile up figures or rest on a recalled one (Lens 3)

- design:178 — the "How often" cell of the past-season reprocess row — one table cell
  carries four pauses, three timings, two dates and a link; the conclusion (about 24 runs,
  each pausing the refresh for an unmeasured time; avoid event days) is not stated in a
  sentence — Fix: one sentence in the cell and the timings in the overview's "Rollout",
  which already has them.
- design:1849 — "(as I recall it: 10 GB kept, a million writes and ten million reads a
  month)" — a figure from memory behind the cost conclusion of item 16 — Fix: read
  Cloudflare's published allowance and cite it with its date, or delete the figures and
  keep "believed, not measured".

### N17. No document map, and two things explained in both documents (Lens 4)

- design:2493 ("Supporting documents") — the table says what each document holds but not
  what each owns or what to read first; the set has no map in the lenses' sense — Fix:
  add one line per document: what it explains and what to read before it.
- design:798 to 801 and overview:161 to 171 — the listing file and live file, with their
  contents and all their measured sizes, are given in full in both — Fix: keep the table
  in the main document; the overview keeps the field lists (the builder detail) and links
  to the table for sizes.
- design:1782 to 1790 and overview:564 to 571 — the split of the site index, with the same
  figures, in both — Fix: the overview keeps the design of the part files and links to the
  main document for the figures.

## The lenses

- **Lens 1: the set agrees with itself** — 19 findings: B1 to B6, N1 to N10, N12 to N14.
  Checked: every item's statements across the summary table, the review status table, the
  operating-cost table, Terms, the item, its choice, "Differences from the site as built"
  and the overview's item, tables, rollout, outside-systems and tests sections; the
  figures that recur (events per day, team counts, file sizes, index entries, reprocess
  runs and timings).
- **Lens 2: nothing assumed beyond the declared prerequisites** — 1 finding (N11); the
  undefined free tier is a part of N3. The main document's Terms section
  covers the main document's own vocabulary apart from the server names (N7) and the
  refresh names (N8), which are reported under Lens 1.
- **Lens 3: the facts that matter, in prose** — 2 findings: N15, N16.
- **Lens 4: each thing explained once** — 1 finding in three parts: N17.

## The three specific questions

1. **Passages that still assume the old design.** A fallback: N1, N6. A site server: none
   beyond the naming in N7. A Records page: B4, N2, B6. The event page ping: B1. HTML cache
   rules: none found; the one cache rule (overview:531) is for the prepared files and
   belongs to the new design. Two email alerts: N3. Team colors: B6. Also found: the
   single home page file and its separate stamp, a city table in the backend and a Worker
   for the visitor's place (B3); sprites (B6); the run-time Census placement (B5).
2. **Decisions a builder cannot act on.** B1 (keep or remove the event page's request),
   B2 (the order of ships, reprocess runs, copy and cutover, and what the fallback removal
   waits for), B4 (whether Noteworthy boards are renamed). Open in the overview only: how
   the icon files are kept from garbage collection (overview:252, in B6).
3. **Terms.** One name for two things: "the server" (N7), "board" and "match board" (N10),
   "fallback" (N11). Two names for one thing: rebuild, recompute, update, cycle and
   pipeline (N8); health check, data check and invariant (N9); status line and status
   message (N14); running event and listed event, and the overview's code names (N11);
   alert and alerts (N3).
