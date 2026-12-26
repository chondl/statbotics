# Season-wide figures in one file per season

Written Wed 2026-12-23 (Pacific). How the prepared files are restructured so that one score
rewrites 45 files instead of 2,200, with every page showing the values it shows today and no
page slower. Every figure, code seam, test and request path is in
[the details](2026-12-23-season-file-design-details.md), sectioned like this document. Figures
are marked **measured** (with the pipeline's own code over the recorded 2026 season, the
teams post-processed as the watcher's cycle makes them), **seen** (in code or a document) or
**estimated** (computed from measured figures).

Nothing is needed from the owner to build and prove this design. Three choices were the
owner's ([Choices for the owner](#choices-for-the-owner)); the build proceeds on the option
recommended for Choices 1 and 2, and on the owner's decision of Thu 2026-12-24 for Choice 3
(a page joins only matching files).

## Terms

- **Prepared files** are the data files pages read at the mirror's data address; **a
  publish** is one cycle that writes them. **The tick** is the five-minute pipeline running
  production; **the watcher** is the 30 s process meant to replace it at **the cutover**
  ([its design](2026-12-23-match-day-watcher-design.md)), with its **nightly pass**
  (recompute and compare). **The rehearsal** re-runs a recorded match day on its own buckets;
  **the recorded slice** is four of its events, kept in the repository for tests.
- A **live season** is the current season, and the previous one (**trailing**) until Dec 28
  00:00 PT. **The index** (`manifest.bin`) names each versioned file's address; a **live
  copy** (`live/{path}.bin`) is a live season's file at an address that does not change; a
  **year epoch** numbers a past season's immutable files (`hist/{epoch}/…`). A page keeps a
  fresh file for its **fresh period** (60 s; 30 s from the cutover). The **status line** is
  "Could not load this page's data". **The ship's check** is `check_prepared.py`.
- **Season-wide figures** are values computed across a season that a score at any event can
  change: each team's ranks and percentiles, the normalised EPA of team years, team events
  and teams, and the season object `year` (its percentiles and prediction accuracy).
- **The old fields** are the copies of season-wide figures that make one score rewrite files
  about other events and teams: in every event file `event/{key}`, `year` and each team's
  normalised EPA (`team_events[].epa.norm`); in every team file `team/{n}`, the team's
  normalised EPA (`team.norm_epa`: current, recent, mean, max) and the current season's row
  of ranks, percentiles, `norm_epa` and `unitless_epa`. No page reads `team.norm_epa`.
- **The forced set** is the files a score's own data changes: its event's, its teams' and
  their upcoming events' files, the season lists and parts, home, Upcoming, records.
- **The season figures file**, `season_figures/{year}`, one per season, holds `year` exactly
  as event files carry it today and **the normalised-EPA table**: the 101 pairs of EPA and
  normalised EPA from which the pipeline computes every team event's normalised EPA; 2.2 KB
  compressed (measured). A live season's file also holds **the event digests**: each event
  file of the season by the **digest** the same publish's index names it by (the first 12
  hex digits of the SHA-256 of its compressed bytes, the end of its versioned key). An event
  file and a season figures file **match** when the season figures file names the event
  file's digest.
- **A team figures part**, `team_figures/{year}.part={start}`, one per live season and each
  of the 11 team-number ranges of the season parts, holds its teams' current-season rows
  exactly as `team/{n}` carries them today; 11 to 21 KB (measured). It is distinct from the
  **season part** `team_years/{year}.part={start}` and from the index's team part file.
- **Edge hit, edge miss**: Cloudflare's edge location answers from its own copy, or reads R2
  first (measured: hits 34 to 48 ms, misses 138 to 724 ms, median about 200). **Cold load**,
  **warm load** and **click inside a visit** are the load modes of the
  [page load assessment](../research/2026-12-11-page-load-performance/after-the-build.md).
  **The open case** is a cold page of an unsettled event whose season figures file misses at
  the edge while its event file hits.

## The design

**Writers.** Both families are versioned files named by the index, built by the same
renderers in the tick and the watcher, with no `unsettled` windows. The season figures file
goes where its event files go: through the index with a live copy while its season is live,
under the year epoch once it is past. At window close (Dec 28 00:00 PT) it moves under the
epoch with them, in the index write that retires the season, so no page reads one without
the other. Past seasons' files are written once by a fill under each season's current epoch,
a name no page has read, so no epoch moves. The team figures parts exist for live seasons
only. Once pages have moved, the old fields leave live seasons' files; past ones keep them.
A live season's season figures file is built after the publish's event files and names each
by the digest that publish's index names it by: the bytes built now, else the version
published (the tick: the index it read; the watcher: the version last handed over). So
through one index a season figures file and every event file match. The watcher's index
names a season's new season figures file and its new event files together or none of them:
they go in one batch, and a failed upload of any holds back the others to the next cycle.
A past season's file names no digests: its event files carry the old fields and are never
joined, and its bytes stay the fill's.

**Pages.** No component changes; the readers join files:

- **Event and match pages** read the season figures file the way they read the event file:
  at its live copy when the event is read at its live copy, through the index beside the
  event's versioned or epoch file otherwise, and both ways at once, the first answer taken,
  when the page does not yet know the event's state. The head script (the page's first
  requests, sent while its scripts load) starts it with the event file. The reader puts its
  `year` in the event's data and computes each team event's normalised EPA from the table
  exactly as the pipeline does, and the page draws once both are in hand
  ([Choice 1](#choice-1-what-an-event-page-draws-before-the-season-figures-file-arrives)).
- **An event file that carries the old fields is drawn from its own fields** as soon as it
  is in hand: every file written while they are embedded (past seasons' always, live
  seasons' until ship 3) and every copy a browser stored before ship 2 holds every value the
  page shows, from the same publish. It is the file's own data, not a second address. A
  stored copy of such a file needs no season figures file, so a browser that visited before
  ship 2 draws its stored event pages with no request, as before; only an event file
  without the old fields needs the season figures file.
- **Its freshness follows the event's**: it is judged by the event's window (from the held
  event file or data the page holds; fresh when neither is known), and every network read of
  an event file, by any page, reads it in the same stage. So a warm load that draws an event
  file without the old fields from the store draws the season figures file too; a settled
  one's copy is checked in the background on its own.
- **The Summary view** (the team page's table of every season, reached only by a click from
  the team page) **and the Compare chart** (the Compare page's multi-season chart) take the
  current season's row from the team's team figures part. The current-season team page reads
  that part after its content is drawn, so the click finds both it and `team/{n}` in memory,
  as today; both are judged as `team/{n}` is there. A team with a current-season row and none
  in the part has the part read once more from the network, then the status line.

- **A page joins only matching files** (Choice 3, decided). The reader takes the digest of
  every event file without the old fields from its bytes, wherever it read them (live copy,
  index, probe), and the store keeps it with the copy; a file with the old fields is never
  joined and costs no digest. When the event file in hand and the season figures file do
  not match (two live copies a publish apart at the edge, a copy held one publish longer, a
  copy stored by an earlier build with no digest), the page reads the index once more at an
  address no cache holds (`manifest.bin?fresh=…`) and, in one stage after it, the current
  publish's season figures file and, when that index names another digest than the copy in
  hand, its event file: one more read through the index. Through one index the two match;
  the page draws them and keeps them, so the visit's next read draws the matching pair from
  memory. It never draws values of two publishes: should even the current index name a pair
  that does not match (a writer defect), the status line names the season figures file.
- **The wait is counted**: each such read again is the note `season-figures-mismatch`, a log
  line of the pages' Sentry project, never an issue, at most one a browser a day (as
  `store-silent` and `stale-index-recovered`), with `waited_ms` (from the mismatch seen to
  the pair in hand) and `mismatches` (every pair the browser met since its previous line);
  `make figures-mismatch` prints them by Pacific day.

A missing season figures file (for an event file without the old fields) or team figures
part is a defect: the status line names it and the ship's check fails. There is no fallback
to the old fields.

## What a visitor sees

Every entry path, its requests and its measurement are in
[the details](2026-12-23-season-file-design-details.md#what-a-visitor-sees).

| Page | Added | Why it is no slower |
|---|---|---|
| Event, match: unsettled event, cold | live copy of the season figures file, at the event file's moment | equal when both hit or the event file misses; the open case is Choice 1 |
| Event, match: settled event of a live season, cold | the season figures file at its live copy at once and through the index beside the event file, the first taken | its versioned copy changes exactly when today's event file did (`year` moves with every score) and every event of the season shares it |
| Event, match: past season, cold | the season figures file under the epoch, beside the event file | both immutable, after the same index read |
| Event, match: event file with the old fields, any load | the season figures file as above, not waited for | drawn when the event file is in hand |
| Event, match: warm load of a stored event file with the old fields and no stored season figures file (visited before ship 2) | none | drawn from the stored event file's own fields, as today |
| Event, match: warm load or click | requested exactly when the event file is; a click to another event of the season reads it again beside that event file | the shared stage above |
| Settled event, warm, event file without the old fields | its versioned copy, in a background check after content drawn | after content |
| Summary view (a click from the team page) | none at the click | the part was read after the team page was drawn |
| Compare chart, cold | the team figures parts through the index | two steps beside `team/{n}`'s three (index, team part file, file) |
| Current-season team page | its part and season figures file, not awaited | its content waits for neither |
| Teams, Events, Home, Matches, Records, past and trailing team pages | none | unchanged |

- **Bytes**: an event page about 1.4 KB more (2.2 KB added, `year` gone from the event file);
  the current-season team page 13 to 23 KB more after it is drawn.
- **The open case** remains only for unsettled events whose event file lacks the old fields
  (from ship 3), whose two live copies expire at the edge on their own 60 s clocks. Under the watcher a publish purges the season figures file
  where today it purges every live event's file: misses after a publish are no more frequent.
- **Values**: exactly today's: a page joins only files of one publish
  ([Choice 3](#choice-3-values-joined-from-two-publishes)). When the two it holds are a
  publish apart (for up to about two minutes after a publish under the tick, one under the
  watcher), the page waits for one more read through the index before it draws; when they
  match, nothing is added.
- **Bytes**: the event digests add about 4.3 KB to a live season's season figures file
  (estimated: 343 made-up event keys with 12-hex-digit digests, compressed as the writer
  compresses), which an event page whose event file lacks the old fields reads.

## Requirements and how each is proven

| Requirement | Proven by |
|---|---|
| No page slower, every page kind, entry path and load mode | the page suite (the frontend's tests in a real browser over a fake site and data address) asserts each path's requests against today's, named per path in the details; the page-load harness's runner over the same fakes, before ship 2; the live harness after it |
| A page never joins files of two publishes, and a mismatch costs one more read through the index, counted | the season figures file names the index's digest of every event file at every cycle of the recorded slice, tick and watcher, both values (backend); a failed event upload holds its season figures file out of the watcher's index; the join's rule over every case of a pair (unit); a page test with the fake data address serving two publishes, each live copy in turn a publish behind: the requests, the values drawn, the note |
| Every value exactly today's | a backend test over every cycle of the recorded slice; the browser's computation held to the pipeline's over shared vectors from the recorded season; the rehearsal's contained run over the whole recorded Saturday and week 1 comparing new files with old fields at every publish; the fill's check over every past season (run without writing: 154,357 of 154,357 values equal, measured) |
| Static files only; no Worker; no fallback | versioned files in R2; the fallback guards; a page test that a missing file is the status line naming it; the declared list and the ship's check |
| Prepared files change only by adding | [the steps](#steps-to-production-and-to-the-rehearsal) |
| The watcher's proof of equality with the tick holds at every step | both call the same renderers and read the same setting; the slice test compares every file the index names and every fixed-name file, byte for byte, under each value of the setting |
| The public API is unaffected | rows are built from the season's objects, never from prepared files |

**The page-load measurement**: before ship 2, the harness's runner with its `broadband` and
`phone` profiles over the page suite's fakes, earlier build against new, every path of the
details' table; no cell slower beyond run-to-run spread. It cannot see the edge; after ship 2
the live harness confirms the cells and its cache statuses give the open case's frequency.

## Steps to production and to the rehearsal

```mermaid
flowchart TB
  S1["Ship 1: writers add the new files<br/>fill writes past seasons"] --> R["Rehearsal runs with<br/>the old fields left out"]
  S1 --> S2["Ship 2: pages read the new files"]
  S2 --> W["7 days from ship 2's shipped line"]
  W --> S3["Ship 3: writers drop the old fields"]
```

1. **Ship 1, writers**: the tick, the watcher and its nightly pass write both families for
   each live season, the old fields still written; the declared list, path grammar, live set
   and ship's check gain them. The ship's procedure then runs the fill for every past season
   with matches (2002 on, without 2021; 2026 too if after Mon 2026-12-28 00:00 PT).
2. **The rehearsal reaches the saving at once.** The setting `SEASON_WIDE_FIELDS` is
   `embedded` by default (production as before) and `left_out` in the rehearsal, whose
   writers then leave the old fields out and stop re-rendering event and team files for
   season-wide changes. The rehearsal has its own buckets and no pages. Guard: the settings
   check refuses `left_out` in any process not given `CLOCK_PLAN`, `CURRENT_SEASON` or
   `TBA_URL`, and such a rehearsal process cannot open production's buckets.
3. **Ship 2, pages**, once the page-load measurement passes; its own `make ship` changes
   nothing until it finds every season's season figures file and each live season's team
   figures parts (the fill's marker says they are all written; until then ship 1's check
   does not require them). No page reads an old field from then on.
4. **Wait 7 days** from ship 2's `shipped` line, with no ship of pages reading the old fields.
   **The matching ship** (Choice 3) goes out in this wait, before ship 3: in one `make ship`
   the writers add the event digests to live seasons' season figures files (an added field)
   and the pages join only matching files. A page needs a digest only for an event file
   without the old fields, and the first such file in production is written at ship 3 by a
   writer that already adds the digests, so no page meets a file lacking them. Its effect
   for visitors starts at ship 3. A tab still open on ship 2's build after ship 3 joins
   without the check until the carry period of the matching ship's successor ends; ship 3 at
   least 7 days after the matching ship's `shipped` line leaves none. The matching ship
   (release `6e0356c3cf41`) shipped Fri 2026-12-25 20:13 PT, so ship 3 goes out no earlier
   than Fri 2027-01-01 20:14 PT (later than the 7 days from ship 2, Thu 2026-12-31 15:27 PT).
5. **Ship 3, writers drop the old fields** of live seasons, and the setting with them:
   production then writes as the rehearsal does under `left_out`.

## Figures

| Per publish | Today: files measured, writes derived, bytes | With this design (measured) |
|---|---|---|
| One score | 2,200 files, 2,264 writes, 12.9 MB | 45 files, 64 writes, 2.7 MB |
| Busy 30 s cycle, 3 scores | 1,797, 1,861, 12.6 MB | 91, 117, 3.0 MB |
| Busy five minutes, 22 scores | 3,705, 3,769, 13.4 MB | 337, 384, 5.1 MB |
| One week-1 score | 1,908, 1,961, 6.3 MB | 388, 437, 5.9 MB |
| A year (estimated) | 27.8 million writes, about 150 GB | about 1.4 million writes, about 38 GB |

- **What is left** is the forced set (for one score 7 event files, its 6 teams' files for
  their career record, 22 parts); in week 1 every event file truly changes.
- **Upload** (estimated from measured put times): a busy 30 s cycle's 117 objects are one
  round of the watcher's 128 at a time, 0.14 to 0.54 s, against 2 to 8 s for today's 1,861.
- **The watcher's lateness chain**, weeks 2 to 8, slow host (estimated): render about 2 s
  instead of 12.1 and upload 0.5 s instead of 15.5, so a loaded page shows a score in about
  118 s instead of 143, a page within a visit 178 s instead of 203; the API's 164 s is
  unchanged. Week 1: about 154 s instead of 160.
- **Yearly cost**: prepared file writes fall from $110 to about $0 to $1: March, the busiest
  month, holds about 0.95 million, at R2's free million. The design's year falls by about
  $110. Separately, the design's row-write cost is believed overstated about fourfold, being
  confirmed apart from this design.

## What is not known

- **How often the open case happens live**, on unsettled events under the tick; the live
  measurement after ship 2 gives it, and Choice 1 says what follows.
- **How often a visitor meets a pair of two publishes**, and how long the read again takes
  live; the note `season-figures-mismatch` counts them from ship 3 (`make figures-mismatch`).
- The render and upload times at production's speed; the rehearsal measures them.

## New entities & identifiers

| Entity | Identifier | Durability | Documented in |
|---|---|---|---|
| Season figures file | `season_figures/{year}`, every season with matches; R2 keys `v2/…`, `live/…`, `hist/{epoch}/…` like an event file's | one per season, never removed; versions collected like every versioned file | the path grammar and its shared vectors, the declared list |
| Team figures part | `team_figures/{year}.part={start}`, the season parts' 11 starts | while its season is live; no longer named after window close | the same |
| Setting `SEASON_WIDE_FIELDS` | `embedded` or `left_out` | from ship 1 to ship 3, then removed | `backend/src/settings.py` and its check |
| The event digests | `event_digests` in a live season's season figures file: event key to the event file's digest | every version of the file while its season is live; a past season's file has none | `backend/tests/data/season_file_shapes.json`, `src/site/season_figures.py` |
| The note `season-figures-mismatch` | a log line of the pages' Sentry project; the browser's count `statbotics.errors.v1:figures-mismatches` in localStorage | one a browser a UTC day; the count until the next line | `frontend/src/api/errorReports.ts`, DEPLOY.md, `make figures-mismatch` |
| The fill's marker | `state/season_figures_filled` in the site bucket (`no-store`) | written once by the fill; read by the ship's check at the data address; a 404 the edge cached only delays the stricter check | `season_figures_fill.py`, the declared list's `until_marker` |

The two families follow the existing grammar of a season's files; no name is derived, so none
is renamed.

## Choices for the owner

Choices 1 and 2 are built on the recommendation; Choice 3 was decided by the owner on Thu
2026-12-24.

### Choice 1: what an event page draws before the season figures file arrives

Only in the open case does the event file arrive first. Today the season-wide values travel
inside the event file, so the page draws once, when its data is in hand.

| | (a) Draw once, with both files | (b) Draw with the event file, then fill in |
|---|---|---|
| What a visitor sees | today's page, when both have arrived | no cell colours and an empty normalised EPA column until the second file arrives |
| Time to content | today's, except in the open case: one R2 read later (about 150 ms at the median, up to about 700 ms) | never later than today |
| Cost | none | each table drawn twice; every colouring component handles absent percentiles |

**Recommendation (a)**: only today's values are shown, the open case is limited to unsettled
events, and under the watcher its misses after a publish are no more frequent than today's.
If the live measurement shows cold event pages slower beyond spread, the build changes to (b)
in a following ship. **Not known**: the open case's frequency. **The build proceeds on (a).**

### Choice 2: the normalised-EPA computation in two languages

The page computes a team event's normalised EPA with the pipeline's interpolation, about ten
lines copied into TypeScript: a second copy of a rule. As built only the pipeline computes it.

| | (a) Copy, guarded | (b) The file lists every value | (c) Values stay in event files |
|---|---|---|---|
| What it is | a test holds the copy to the pipeline's function over shared vectors, as the year-epoch rule's two copies are held | 11,951 values, 41.5 KB (measured), changing every score | no copy |
| Effect | as designed | every event page reads 40 KB more | 258 more event files a score (measured) |

**Recommendation (a)**: the only option keeping both the file count and the page's bytes.
**Not known**: nothing further. **The build proceeds on (a).**

### Choice 3: values joined from two publishes

**Decided Thu 2026-12-24: a page joins only matching files, and the note
`season-figures-mismatch` measures how often this makes a visitor wait** ("Pages" above).
Without the check, a page could join an event file and a season figures file a publish
apart while a copy one publish old is still held: measured, joining consecutive publishes,
one score moves 611 of 11,951 team-event normalised EPA values by one point, a week-1 score
1,450 by up to two, for up to about two minutes under the tick, one under the watcher.

The files say which publish they belong to by content, not by a publish number: the season
figures file names each event file's digest, the name the index already gives it. Both
writers compute the same digests from the same bytes, so the watcher and the tick still
write equal files; an event file not rewritten keeps its digest, so no file is written for
the check, and no field is added to event files. The pairs a publish caught mid-write could
make are none through one index: the tick writes its index after every file, and the watcher
indexes a season's season figures file and event files together. **Cost**: about 4.3 KB more
in a live season's season figures file (estimated), a digest of each event file's bytes in
the browser, and one more read through the index (an index and up to two files, in two
stages) when a pair does not match. **Not known**: how often that is, which the note counts.

## Adversarial review (folded in)

Each finding of the review of Wed 2026-12-23 is folded into the body; the list with what
changed is in [the details](2026-12-23-season-file-design-details.md#adversarial-review-folded-in).
H1: counts measured again with the teams post-processed; `team.norm_epa` joined the old
fields. H2: the Summary view's part is read after the team page draws. H3: the season figures
file is versioned, under the epoch for past seasons. H4: the head script fits: 1,200 of 1,200
bytes as built (1,199 as first measured), and the next byte fails its test. M1 to M4 and L1 to L6: freshness, missing rows, mixed values (Choice 3), the fill's
range and check, terms, marks.

## Differences from the code as built

Live seasons' files lose the old fields (ship 3); two versioned families, a fill, a temporary
setting and narrower rendering are added; the event, match, Summary and Compare reads join
files and the head script asks
for one more; the watcher design's "later improvement" for files is this design, and its cost
table loses $110. Choice 3 as decided adds the event digests to live seasons' season figures
files, builds them after the event files in both writers, keeps a season's season figures
file and event files in one index write in the watcher, takes and keeps each event file's
digest in the pages' reader and store, and adds the read through the index read now, the
note and `make figures-mismatch`. [The code-level list](2026-12-23-season-file-design-details.md#differences-from-the-code-as-built).
