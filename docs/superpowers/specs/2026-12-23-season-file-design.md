# Season-wide figures in one file per season

Written Wed 2026-12-23 (Pacific). How the prepared files are restructured so that one score
rewrites about 40 files instead of about 2,200, with every page showing the values it shows
today and no page slower. Every figure, code seam and test is in
[the details](2026-12-23-season-file-design-details.md), sectioned like this document. Figures
are marked **measured** (with the pipeline's own code over the recorded 2026 season),
**seen** (in code or a document) or **estimated** (computed from measured figures).

Nothing is needed from the owner to build and prove this design. Two choices are the owner's
([Choices for the owner](#choices-for-the-owner)); the build proceeds on the option
recommended for each.

## Terms

- **Prepared files** are the data files pages read at the mirror's data address. **A
  publish** is one cycle of the pipeline that writes them. **The tick** is the five-minute
  pipeline that runs production; **the watcher** is the 30 s process meant to replace it
  ([its design](2026-12-23-match-day-watcher-design.md)); **the cutover** moves production
  from one to the other. **The rehearsal** is the re-run of a recorded match day on its own
  buckets. A **live season** is the current season, and the previous one until Dec 28
  00:00 PT.
- **The index** (`manifest.bin`) names the address of each versioned prepared file; a
  **fixed-name file** is written at an address of its own, outside the index (the record
  files are); a **year epoch** is the number under which a past season's immutable files
  are kept, and moving it rewrites all of that season's files. The **status line** is a
  page's "Could not load this page's data".
- **Season-wide figures** are values computed across a season that a score at any event can
  change: each team's ranks and percentiles, the normalised EPA of team years and team
  events, and the season object `year` (its percentiles and prediction accuracy).
- **The old fields** are the copies of season-wide figures that cause the rewriting: `year`
  and each team's normalised EPA (`team_events[].epa.norm`) in every event file
  `event/{key}`, and the current season's row of ranks, percentiles, `norm_epa` and
  `unitless_epa` in every team file `team/{n}`.
- **The season figures file**, `season_figures/{year}`, one per season, holds the season
  object `year` exactly as event files carry it today and **the normalised-EPA table**: the
  101 pairs of EPA and normalised EPA from which the pipeline computes every team event's
  normalised EPA, about 2.1 KB compressed (estimated from its measured parts).
- **A team figures part**, `team_figures/{year}.part={start}`, one per live season and
  each of the 11 team-number ranges the season parts use, holds each of its teams'
  current-season rows exactly as `team/{n}` carries them today, about 8 KB (estimated). It
  is distinct from the **season part** `team_years/{year}.part={start}` (full rows, 57 to
  96 KB) and from the index's team part file `manifest/teams/{start}`.
- **Edge hit, edge miss**: Cloudflare's edge location answers from its own copy, or reads
  R2 first (estimated tens to about 150 ms more). **Cold load**, **warm load** (repeat,
  semi-warm, reload) and **click inside a visit** are the load modes of the
  [page load assessment](../research/2026-12-11-page-load-performance/after-the-build.md).
  **The open case** is a cold event page whose season figures file misses at the edge while
  its event file hits.

## The design

**Writers.** Every publish of a season writes its season figures file, and for the current
and the trailing season its 11 team figures parts, built by one function both the tick and
the watcher call. They are fixed-name files like the record files: written at their own
address, outside the index and the year epochs, skipped when unchanged, purged by the
watcher when written. They carry no `unsettled` windows: no page judges them by their own.
Past seasons' season figures files (2002 to 2025) are written once from the stored tables by
a fill, which moves no year epoch. Once pages have moved, the old fields leave the files of
live seasons; past seasons' files keep them as written, so no year epoch moves for this.

**Pages.** No component changes; two readers join files:

- **Event and match pages** read the season figures file beside the event file, started at
  the same moment by the head script (the page's first requests, sent while its scripts
  load), an intent read (sent when a visitor rests on a link) or the page's own read, never
  after another answer. The reader puts its `year` in the event's data and computes each team
  event's normalised EPA from its EPA and the table, exactly as the pipeline does. The page
  draws once, when both have arrived ([Choice 1](#choice-1-what-an-event-page-draws-before-the-season-figures-file-arrives)).
- **The team page's Summary view** (every season of the team in one table) **and the
  Compare chart** (the Compare page's multi-season chart) read the team's team figures part
  beside `team/{n}`, started with the index, and take the current season's row from it.
- **A companion** (the season figures file or a team figures part) **takes the freshness of
  the file it completes:** the season figures file is read under the event file's windows,
  the team figures part under `team/{n}`'s freshness on those views. So a warm load that draws a stored event file with no request draws the stored
  season figures file the same way, as it draws the embedded copy today.
- Every other page reads what it reads today: the current-season team page (its season part
  carries `year` and every rank), past and trailing team pages, Teams, Events, Home,
  Matches, Records.

A missing season figures file or team figures part is a defect: the page shows its status line
naming the file, and the ship's checks fail. There is no fallback to the old fields.

## What a visitor sees

Each page kind that reads an affected file, against today, with the reason it is no slower.

| Page | Added read | Cold load | Warm load | Click inside a visit |
|---|---|---|---|---|
| Event, match (unsettled event) | season figures file, beside the event file | equal when both hit or the event file misses; the open case waits for one R2 read of 2 KB | the companion is requested exactly when the event file is | held for the event file's fresh period; then requested beside it |
| Event, match (settled or past event) | the same, beside the index | the index and the event file are two steps in a row; the season figures file runs beside them | as above | as above |
| Team, Summary view; Compare chart | team figures part, beside the index | `team/{n}` is three steps in a row (index, team part file, file); the part runs beside them | settled like `team/{n}` there: drawn from the store at once | as cold, or from the store |
| Team (current, past, trailing season), Teams, Events, Home, Matches, Records | none | unchanged | unchanged | unchanged |

- **Bytes**: an event page reads about 1 KB more (2.1 KB added, about 0.8 KB of `year` gone
  from the event file once the old fields leave); a Summary view or Compare chart about
  8 KB more per team part.
- **Under the watcher, misses caused by a publish are no more frequent than today's, by
  construction**: today every publish changes and purges every live event's file, so the
  first visitor after a publish misses on it; with this design the same publish purges the
  season figures file instead, which any page of the season refreshes at the edge. The open
  case remains where edge copies expire on their own 60 s clocks: under the tick, and
  between publishes. How often that happens can only be measured live.
- **Values**: exactly today's for files of one publish. A page may join an event file and a
  season figures file of two consecutive publishes; a team event's normalised EPA can then
  be one point from either publish's (measured: one score moves 625 of 11,951).

## Requirements and how each is proven

| Requirement | Proven by |
|---|---|
| No page slower: cold, warm, click, for each page kind above | the page suite (the frontend's tests in a real browser over a fake site and a fake data address) asserts each page's requests: the companion started in the same task as the file it completes or the index, nothing after an answer, and on warm loads requested exactly when that file is; the page-load harness over the page suite's fake site and data address, before the pages ship (below); the live harness after |
| Every value exactly today's | a backend test over every cycle of the recorded slice (four events of the recorded Saturday, in the repository): values from the new files equal the old fields of the same publish; the browser's computation held to the pipeline's over shared vectors from the recorded 2026 season; while both are written, the rehearsal's contained run over the whole recorded Saturday and week 1 compares them at every publish; the fill compares every past season, the ship's check samples them |
| Pages read only static files; no Worker; no fallback | fixed-name files in R2; the fallback guards and the review lens; a page test that a missing season figures file is the status line naming it; the declared list and the ship's check |
| Prepared files change only by adding | [the steps](#steps-to-production-and-to-the-rehearsal) |
| The watcher's proof of equality with the tick holds at every step | both writers call the same renderers and read the same setting; the slice test compares every file the index names and every fixed-name file, byte for byte, under each value of the setting |
| The public API is unaffected | rows are built from the season's objects, never from prepared files; the row store and its comparison with the server are unchanged |

**The page-load measurement before the pages ship.** The harness's runner, with the
`broadband` and `phone` profiles it already emulates (40 and 150 ms added, the phone's
processor four times slower), runs the build before and after the page change over the same
fixtures, for every page kind and load mode above. It runs the open case too, with the fake
data address holding the season figures file's answer for an R2 read's time while the event
file answers at once. The bar: no cell slower than the earlier build beyond run-to-run spread;
the open case is reported with its delay, which by construction cannot exceed the held time.
**After shipping**, the live harness (edge as found, against a baseline the same day, an
unsettled event included) must confirm the same cells, and its edge cache statuses must show
how often the season figures file misses while the event file hits.

## Steps to production and to the rehearsal

```mermaid
flowchart TB
  S1["Ship 1: writers add the new files<br/>fill writes 2002 to 2025"] --> R["Rehearsal runs with<br/>the old fields left out"]
  S1 --> S2["Ship 2: pages read the new files"]
  S2 --> W["7 days from ship 2's shipped line"]
  W --> S3["Ship 3: writers drop the old fields"]
```

1. **Ship 1, writers.** The tick, the trailing publish, the watcher and its nightly pass write
   the season figures file and the team figures parts; the old fields are still written. The
   declared list, the path grammar, the ship's check, the starter's purge list and the
   rehearsal's comparisons gain the new files. Straight after, the ship's procedure runs the
   fill for 2002 to 2025.
2. **The rehearsal reaches the saving at once.** A setting, `SEASON_WIDE_FIELDS`, is
   `embedded` by default (production as before) and `left_out` in the rehearsal, where the
   writers leave the old fields out and stop re-rendering event and team files for
   season-wide changes. The rehearsal has its own buckets and no pages, so
   nothing reads the old fields there. Guard: the settings check refuses `left_out` in any
   process that is not a rehearsal process (one given `CLOCK_PLAN`, `CURRENT_SEASON` or
   `TBA_URL`), and a rehearsal process cannot open production's buckets.
3. **Ship 2, pages**, once the ship's check finds every season's season figures file and
   the page-load measurement passes. No page reads an old field from then on.
4. **Wait 7 days** from ship 2's `shipped` line, with no ship of pages that read the old
   fields.
5. **Ship 3, writers drop the old fields** from live seasons' files, and the setting with
   them: production then writes as the rehearsal does under `left_out`.

## Figures

Before: the measured renders of the recorded season. After: the same renders with the old
fields out, plus the 11 team figures parts.

| Per publish | Today: files, writes, bytes (measured) | With this design |
|---|---|---|
| One score | 2,200 files, 2,264 writes, 12.9 MB | 39 files, 53 writes, about 2.5 MB |
| Busy 30 s cycle, 3 scores | 1,797, 1,861, 12.6 MB | 73, 89, about 2.6 MB |
| Busy five minutes, 22 scores | 3,704, 3,768, 13.4 MB | 205, 240, about 4.9 MB |
| One week-1 score | 1,908, 1,961, 6.2 MB | 382, 424, about 5 to 6 MB |
| A year (estimated) | 27.8 million writes, about 150 GB | about 1.2 million writes, about 36 GB |

- **Upload of a busy 30 s cycle** (estimated from the measured put times, 0.14 to 0.54 s at
  the median): 89 objects are one round of the watcher's 128 at a time, 0.14 to 0.54 s,
  against 2 to 8 s for today's 1,861 at 128 (3,674 were measured at 19 to 65 s, 32 at a time).
- **The watcher's lateness chain**, weeks 2 to 8, slow host and slow puts (estimated):
  rendering the changed files 12.1 s becomes about 2 s and their upload 15.5 s about 0.5 s,
  so a page loaded shows a score in about 118 s instead of 143, a page within a visit in about
  178 s instead of 203; the API's 164 s is unchanged (rows). Week 1: a loaded page in about
  154 s instead of 160 (its event files all change).
- **Yearly cost**: prepared file writes fall from $110 to about $0, the busiest month (about
  0.9 million writes) inside R2's free million; the design's year falls by that $110.
  Separately, the design's row-write cost is believed overstated about fourfold, being
  confirmed apart from this design.

## What is not known

- **How often the open case happens live**, and so whether cold event pages are slower on
  average under the tick; the live measurement after ship 2 settles it, and Choice 1 says
  what follows if it is.
- **Whether every past season's stored normalised EPA follows today's rule**: 2026's do
  (11,951 of 11,951 measured). The fill checks each season against its stored values and
  writes nothing for one that differs; such a season is reprocessed first, which moves its
  year epoch once and makes its pages show the values today's rule gives.
- The render and upload times at production's speed; the rehearsal measures them.

## New entities & identifiers

| Entity | Identifier | Durability | Documented in |
|---|---|---|---|
| Season figures file | `season_figures/{year}`, year 2002 to the current season; R2 key with `.bin` | one per season, never removed; rewritten at each publish of its season | the path grammar and its shared vectors, the declared list |
| Team figures part | `team_figures/{year}.part={start}`, start from the season parts' 11 starts | one per live season and range; written while the season is live, kept after | the same |
| Setting `SEASON_WIDE_FIELDS` | `embedded` or `left_out` | from ship 1 to ship 3, then removed | `backend/src/settings.py` and its check |

Both addresses follow the existing grammar of a season's files (`{prefix}/{year}`,
`.part={start}`); nothing is derived from a name, so nothing has a rename story.

## Choices for the owner

### Choice 1: what an event page draws before the season figures file arrives

In the open case the event file arrives first. Today the season-wide values travel inside the
event file, so the question does not arise; the event page draws once, when its data is in
hand, as every page does.

| | (a) Draw once, with both files | (b) Draw with the event file, then fill in |
|---|---|---|
| What a visitor sees | today's page, at the moment both have arrived | the page without cell colours and with the normalised EPA column empty, both filled when the second file arrives |
| Time to content | equal to today except in the open case, then up to one R2 read later (estimated up to about 150 ms) | never later than today |
| Cost | none | each table drawn twice; every component that colours by percentiles handles their absence |

**Recommendation (a)**: it shows only today's values, its worst case is one R2 read as
today's is, and under the watcher its misses after a publish are no more frequent than
today's by construction. If the live measurement after ship 2 shows cold event pages slower
beyond spread, the build changes to (b) in a following ship. **Not known**: the open case's
frequency. **The build proceeds on (a).**

### Choice 2: the normalised-EPA computation in two languages

The page computes a team event's normalised EPA with the pipeline's interpolation, about ten
lines, copied into TypeScript: a second copy of a rule, which needs the owner's assent. As
built only the pipeline computes it, and the values it writes into event files change in 258
of the 342 other event files with every score (measured).

| | (a) Copy, guarded | (b) The season figures file lists every value | (c) Values stay in event files |
|---|---|---|---|
| What it is | a test holds the copy to the pipeline's own function over shared vectors, as the year-epoch rule's two copies are held | 11,951 values, 41.5 KB (measured), changing every score | no copy |
| Effect | as designed | every event page reads 40 KB more | about 300 files a score, not 39 |

**Recommendation (a)**: the only option that keeps both the file count and the event page's
bytes. **Not known**: only the past seasons' check above. **The build proceeds on (a).**

## Differences from the code as built

Event files of live seasons lose `year` and `team_events[].epa.norm`, and `team/{n}` its
current season's ranks, percentiles, `norm_epa` and `unitless_epa` (ship 3); two fixed-name
families, a fill, a temporary setting and narrower rendering are added; the event and match
readers and the Summary and Compare readers join files; the watcher design's "later
improvement" for files is this design, and its cost table loses its $110 of file writes.
[The code-level list](2026-12-23-season-file-design-details.md#differences-from-the-code-as-built).
