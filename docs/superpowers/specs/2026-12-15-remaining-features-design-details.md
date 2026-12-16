# Remaining features: details for the build

Companion to [the design](2026-12-15-remaining-features-design.md). The owner does not
need this file to approve. It states requirements and their verification; the technique is
the implementer's unless a line says otherwise. Terms are the design's: followed team,
followed event, reader's place, prepared file, board, board group, record files, event
group, static-files rule, no-fallbacks work, fallback rule, degradation.

Figures marked **seen** were read from the code or the live mirror on Tue 2026-12-15;
figures marked **believed** were not.

## Starting point and coordination

- The build branches from `cph-staging` as it stands when each unit starts, and rebases
  before each merge. The no-fallbacks session's answer of Tue 12-15 10:35 PT governs which
  files may be edited when.
- **Files to leave alone until that session says its release 2 and release 3 have
  merged:** `frontend/src/api/core/{store,pageReads,teamYear}.ts`,
  `frontend/src/api/{earlyReads.ts,matches.tsx,teams.tsx,storage.tsx,errorReports.ts}`,
  the page shell files its content-drawn signal touches (seen in its branch:
  `frontend/src/pages/_app.tsx`, `pages/event/[event_id].tsx`, `pages/match/[match_id].tsx`,
  `pagesContent/matches/{noteworthy,tabs,upcoming}.tsx`, `pagesContent/shared/tabs.tsx`,
  `pagesContent/home/main.tsx`), `frontend/tests/*` it changes, the rig's
  `check_prepared.py`, `sentry_setup.py`, `Makefile` and `DEPLOY.md`,
  `backend/src/failures/*`, `backend/main.py`, the three `CLAUDE.md` files and
  `backend/tests/data/allowed_fallbacks.json` with the guards' pinned size.
- **What can start before then:** item 1 (`team/overview.tsx`, `utils.tsx`), item 2 (the
  Teams tables), leftovers 5.1, 5.3, 5.4 and 5.7, the Records pipeline (new modules; its
  lines in `backend/src/google/storage.py` and `backend/src/site/noteworthy.py`, which
  release 1 has finished with) and the Records pages (new files). **What follows release 2
  and 3:** item 3, R4.8 and R4.8a (the Noteworthy tab's removal and the Matches page),
  leftovers 5.2, 5.5, 5.6 and 5.8 where they touch a named file, item 6, and every edit to
  the instruction files and the allowed-fallbacks list.
- **Deploy turns.** Before merging to `cph-staging`: message that session "about to merge
  and ship <what>", wait for its "clear", and after `ship: ok` message "shipped <what>". No
  merge while the other is between its merge and `ship: ok`.
- **`team_to_events`.** Kept. No-fallbacks unit U8-C15 is on hold and is withdrawn by the
  owner's approval of this design. The build changes requirement F3.3 in
  `2026-12-11-no-fallbacks-design-requirements.md` and the C15 row of that design's
  details to say the file has a reader, in the change that makes the Events page read it,
  and declares the Events page as its reader in `prepared_files.json`.
- **What the no-fallbacks releases require of a new page or prepared file** (from that
  session, Tue 12-15; the build re-reads root and backend `CLAUDE.md` for the final
  wording):
  - A live season's season-wide file carries its `unsettled` windows, holding only the
    events that can change that file; after release 2 a page treats such a file without
    windows as missing and check-prepared fails on it. This applies to the current
    season's four record files, `records/all/teams` and `team_to_events`; a past season's
    record files are settled.
  - A per-team or per-event prepared file needs `for_each` in the declared list. None of
    this design's files is per team or per event.
  - Pipeline work runs inside the failure record's run and declares its work figures
    (`backend/src/failures/figures.py`); the filling of past seasons' record files is such
    work and, if it is a new source, needs a row in `sources.json`.
  - A status line goes through `DataStatus`, so it is reported. A new page gives the
    content-drawn signal that release 2 introduces; its final form comes from that session
    when release 2 is built.
  - Off-season events never affect statistics, the owner's rule of Tue 12-15, which R4.0
    already states for the boards.
  - The measurement of the server's answer times
    (`docs/superpowers/research/2026-12-15-api-latency/api-latency.md`, on that session's
    branch) is read before anything about the filtered match boards is built; R4.4a stands.
- Line numbers and file names in this file are as of commit `14257a2`. No-fallbacks will
  have moved them; the build's first step re-reads each named file.
- Every new catch, default, retry, skip or second address is either absent or one of the
  four degradations the design lists, entered on the allowed-fallbacks list
  (`backend/tests/data/allowed_fallbacks.json`, one list for both guards).
- The static-files rule's guards hold: `frontend/tests/guards.test.mjs` keeps the list of
  server exceptions at two, and every new prepared file is declared in
  `backend/tests/data/prepared_files.json` with the pages that read it.

## Stated principles this work touches

| Principle | Conforms or amends |
|---|---|
| Pages read only static files (root `CLAUDE.md`) | Amends, in the same change. The first exception is renamed to "a filtered match board on the Records page". The photo request is already allowed by name (the rule's sentence on outside services, added by no-fallbacks), and stays so. The sweep covers root, `frontend/` and `backend/` `CLAUDE.md`, `frontend/src/api/serverExceptions.ts` (the export `getFilteredNoteworthyMatches`), the assertion on that name in `frontend/tests/guards.test.mjs`, and the help panel `matches.noteworthy`. The count of server exceptions (those that ask the mirror's server) stays two; the photo request is not one of them |
| The fallback rule (added by no-fallbacks) | Conforms. Four degradations, each decided by the owner in the design |
| The release rule: a release can live with what the next release wrote; pages of an earlier build work for 7 days | Conforms. No existing file changes shape: the Noteworthy file is left as it is and new files are added (R4.3) |
| Tests are fast, each behaviour once at the lowest level | Conforms. Ordering, board rules and layout choices are pure functions tested without a browser |

No mechanism in this design defends against anyone: nothing here is a security control.

## Outside systems

| System | What the design assumes | Ground | Fake |
|---|---|---|---|
| The Blue Alliance, team media, read by the browser | `/team/frc{n}/media/{year}` answers a list; the item marked `preferred` of type `imgur` carries `direct_url` | Seen: the photo of team 4414 for 2026 is drawn on the live page. Not seen: how a deleted or refused imgur picture answers; R1.5 covers a picture that will not load | None in the frontend tests; the photo's layout is tested with the address given as data. Unchanged |
| The Blue Alliance, match records, read by the pipeline | `dq_team_keys` per alliance is filled for a disqualification | Seen: 367 matches of 2026 carry one (the Records implementer note). Believed: that every event fills them. If wrong: a match with a disqualified alliance scoring nothing appears on Biggest upsets | `backend/tests/fake_tba.py`; the build adds a disqualified match to its data if none is there |
| Cloudflare, `/cdn-cgi/trace` on the site's own address | Answers `colo=XXX`, the data center's airport code | Seen Tue 12-15: 220 bytes in 0.13 s, never cached; `/data/colos.json` 3,191 bytes over the wire, cached four hours | The existing home tests' trace text |

Nothing new is recorded in real use: the photo request and the trace request are the
browser's own, and neither passes through the mirror.

## 1. Robot photo

Code as built (seen): `frontend/src/pagesContent/team/overview.tsx` holds the photo's
address in state, null until `getMediaUrl` (`frontend/src/utils.tsx`) answers. The text
column is `w-full` until then and `lg:w-auto lg:flex-grow` after; the box
(`h-[250px] w-[300px] mx-auto lg:ml-8 mb-4`) is drawn only when the address is set. The
parent wraps: a team with five rank cards (704 px) plus the 332 px box exceeds the column
at a 1024 px window, so as built the box can wrap under the text there.

- **R1.1** At 1024 px or wider the layout of the Overview tab's top block is the same
  before the photo arrives, after it arrives, and for a team with no photo: the box
  occupies 300 by 250 px beside the text, never wrapped under it, for a team with five
  rank cards as well.
- **R1.2** Below 1024 px no photo box is in the top block. The photo is drawn after the
  last event's matches on the Overview tab, in a box of fixed size, only once its address
  is known and the match sections above it are drawn.
- **R1.3** The photo is scaled to fit its box and never cropped, as built.
- **R1.4** Verification: a test of the layout choice as a pure function of (width class,
  photo address, matches drawn); and one browser check on the built site that the
  position of the rank boxes, the offseason lines and the first match row is the same
  before and after the photo request completes, at 1024 px, 1280 px and 390 px, with the
  photo request and the event files held back by the test.
- **R1.5** A picture that fails to load after its address is known shows nothing: no
  broken-image mark and no alt text in the box.
- **R1.6** The catch in `getMediaUrl` that turns a failed request into "no photo" is the
  design's third degradation and goes on the allowed-fallbacks list. It also serves the
  match page's Team Photos (`getMediaUrls`,
  `frontend/src/pagesContent/match/[match_id]/imageRow.tsx`), which is not otherwise
  changed.

## 2. Teams rows

Code as built (seen): `frontend/src/components/Table/rowsPerPage.ts` exports
`DEFAULT_ROWS_PER_PAGE = 10` and `EVENT_ROWS_PER_PAGE = 50`; the Teams page's two paged
tables (Insights and Breakdown, both through `InsightsTable`) pass no size and get 10. The
size is each table's own state.

- **R2.1** Both paged tables on the Teams page start at 50 rows. Other pages' tables keep
  their sizes.
- **R2.2** The default view still reads only the top-100 file
  (`frontend/src/pagesContent/teams/teamsSource.ts`); going past row 100 asks for the full
  season, as built (seen: `morePages` and `pendingPage` work with two pages of 50).
- **R2.3** Verification: the existing first-view test extended to assert the size; the
  page-load harness run on `/teams` before and after, time to content not slower beyond
  the spread between runs.

## 3. Events order

Code as built (seen): `frontend/src/pagesContent/events/groups.ts` (`groupEvents`) sorts
the three event groups, and the Table tab re-sorts by its own columns;
`frontend/src/home/homeLogic.ts` (`planRows`, `distanceKm`) holds the home page's rule;
`frontend/src/home/useFollow.ts` holds follows; `frontend/src/api/home.ts`
(`visitorPlace`) finds the reader's place, with no time limit, and the home page waits for
it. The events file `events/{year}` has no coordinates and no team lists (`events/2027`:
224 events, 13,246 bytes compressed). `team_to_events` maps each current-season team to
its events: 3,788 teams, 19,611 bytes compressed for 2027 (seen). Coordinates come from
the location tables (`backend/src/data/locations/`, `event_place`), which exist for every
season from 2012 (2021 had no season; a table before 2026 lists events alone); 212 of
2027's 224 events had them when this was written (seen). Every other season's files are
`team_to_events/{year}` (2002 to the previous season) and `event_places/{year}` (2012 to
the previous season), written by `backend/src/site/events_order_publish.py`: about
32 KB and 3.4 KB compressed for 2026, built from its stored tables.

- **R3.1** The order within each event group is the design's table: after the follows,
  the nearest 8 events within 500 miles of the reader's place, labelled "Near you", then
  the rest in the base order (the design's term for each event group's order as built).
  The two figures are named settings, 8 (`NEAR_COUNT`) and 500 miles (`NEAR_MILES`,
  converted to kilometres once). It is one pure function of (events, followed teams,
  followed events, each team's events, reader's place, now), tested without a browser,
  covering: no follows and no place gives the base order; an event in step 1 is not
  repeated in step 2 or 3; events without coordinates; an event within 500 miles and one
  just over; exactly 500 miles counts as in range; a week's filter leaving two events in
  range labels two; a whole season with twenty in range labels the nearest 8 and leaves
  the other twelve in the base order; no event in range gives no "Near you"; filters
  applied before ordering; another season orders by its own files,
  `team_to_events/{year}` for step 1 and, from 2012, `event_places/{year}` for step 3,
  with step 2 empty; a season before 2012 has no step 3.
- **R3.2** The distance test and the "is a followed team registered at this event" test
  are shared with the home page, not copied: one definition each.
- **R3.3** The page computes the order once per load of a season, when the events file
  and, for a reader with a followed team, the season's list of each team's events
  (`team_to_events`, or `team_to_events/{year}` for another season) have been read or
  have failed. It uses the reader's place if known at that moment and never orders again
  when the place arrives later. On another season from 2012 the place needs that
  season's `event_places/{year}`: requested with the events file when the place is
  known then, otherwise at that moment if the place is known by then, and the order waits
  for its answer; when the place is not known at that moment the file is not requested
  and there is no "Near you". The place lookup itself is never waited for. A failed
  `event_places/{year}` read is the page's status line. Changing a filter re-applies the
  same inputs.
- **R3.4** The reader's place, once found, is kept in the browser's session storage and
  used by the Events page and the home page for the rest of the visit. It is never sent
  anywhere. The comment in `frontend/src/api/home.ts` that says it is never stored is
  corrected.
- **R3.5** A reader with no followed team requests no file the page does not request as
  built, apart from the two place requests on the first page of a visit (220 bytes and
  3,191 bytes, to the site's own address), and, on another season from 2012 with the
  place known, that season's `event_places/{year}`; the first draw does not wait for the
  place requests. A reader with no followed team and no known place requests nothing new.
- **R3.6** `team_to_events` for the current season takes the same freshness as the current
  season's events file, so a team registered during the season is found. Another season's
  `team_to_events/{year}` and `event_places/{year}` carry `unsettled` (the windows of every
  event of the season) while the season is live and are settled otherwise.
- **R3.7** The label on a card ("Following", "Near you") does not change the card's height
  at 768 px and wider, so labelled and unlabelled cards align.
- **R3.8** Verification of speed: the page-load harness
  (`docs/superpowers/research/2026-12-11-page-load-performance/harness/`) on `/events`
  for 2027, before and after, on a first visit and a repeat visit, in four states: no
  follows; one followed team; place lookup blocked; place lookup answering slowly. Compare
  runs answered from the same Cloudflare location. Time to content slower than before
  beyond the spread between runs is a defect to fix, not to report and ship.

## 4. Records

The rules of every board, its ties, minimums, filters and columns are in
[the Records design note](2026-12-07-community-round-1/notes/records.md); the figures it
was checked against are in
[its implementer note](2026-12-07-community-round-1/notes/records-implementation.md),
whose code references and file plan predate the static-files work and are replaced by
this section. Mockups: `2026-12-07-community-round-1/mockups/final/records-*.html`.

Corrections to the note:

- Board addresses are the board's full name in lower case with hyphens
  (`/records/biggest-upsets`), not the note's short forms (`/records/upsets`).
- The placeholder teams (`PLACEHOLDER_TEAMS` in `backend/src/tba/constants.py`) are left
  out of every team board and of the region boards' team counts; a match that includes
  one is left out of Biggest upsets, Biggest blowouts and Closest playoff finishes.
- The auto, teleop and endgame boards, and EPA leaders' parts, are offered only for a
  season that has a score breakdown.
- A nineteenth board, Most improved teams, is added to the team boards; the note does not
  have it. Its rule: among the season's teams with
  at least 12 season matches and a starting EPA that the EPA model made from an earlier
  season of the team's own (decided from the model's inputs, `starts_from_earlier_season`,
  not by comparing the start with the default), percentile at the start is the mid-rank
  share of teams with a lower starting EPA (`epa.stats.start`), percentile now the same
  for current EPA; each percentile, held between 0.05% and 99.95%, is turned into the
  standard normal quantile, multiplied by 1.5 when it is above zero; the score is the
  difference. The 1.5 is one named constant. Equal scores: higher EPA now
  first. No Week filter, no All time, no Offseason. Region filters narrow the rows only.
  Checked on 2026 data Tue 12-15: a field of 2,911; top four 7725 (+3.70), 10131 (+3.64),
  9025 (+3.34), 9470 (+2.99).
- Every board is computed in the pipeline. The note's plan to compute some in the browser
  from the 630 KB season file is dropped.

Requirements:

- **R4.1** Each board's rule has one definition, in the pipeline, used for the record
  files and for the server's filtered answer. As built the six existing boards have two:
  SQL in `backend/src/db_duckdb/main.py` (the current season's file and the filtered
  answer) and Python in `backend/src/site/noteworthy.py` (past and trailing seasons). The
  build leaves one.
- **R4.0** No offseason match, event or team-event enters any board, the record holders
  file, or `records/all/teams` except in the views a reader reaches by setting Week to
  Offseason, which hold offseason events only. One test over made-up data with both kinds
  of event shows it for one board of each board group and for All time.
- **R4.2** A board's rule is tested on small made-up data at the lowest level: ties and
  their order, the disqualification rule, placeholder teams, the 12-match and top-quarter
  limits, a streak across events and (for All time) across seasons, a season before 2016,
  a season without a breakdown.
- **R4.3** No existing prepared file changes shape. `noteworthy_matches/{year}` is written
  as built until the deploy that removes its last reader has been live for 7 days; it is then removed from the pipeline, the declared list and storage in one
  change.
- **R4.4a** The time the mirror's server takes to answer a filtered match board is
  outside this work (the owner, Tue 12-15: a matter for the server-side infrastructure,
  expected to change later). The build does not add a cache, a second address, a
  time limit or a prepared file per filter to work around it.
- **R4.4** The server's filtered answer gains the three new boards as added keys; the keys
  and fields an earlier build's Noteworthy tab reads are unchanged.
- **R4.5** Rollout is the design's three steps. Step 1's deploy writes the record files of
  the current season at its first refresh; the build runs that refresh and does not wait
  for results to change. Step 2 fills the 24 seasons from 2002 to 2026 (2021 had none),
  one season first, with the time
  reported before the rest, and never while an event is being played. Step 3's deploy is
  made only after a check has read every record file of every season from 2002 to the
  current one; the declared list gains the record files in step 3's change, so step 1's
  ship check does not ask for files not yet filled.
- **R4.6** Filling or rewriting a record file does not advance a past season's epoch or
  rewrite any other file of that season. This rests on the record files' fixed addresses
  (believed, from how `icons/{year}/{start}` is stored); the one-season trial of R4.5 is
  what shows it. If it does not hold, the build stops and reports the cost of the other
  route before taking it.
- **R4.7** A past season's record files are rewritten whenever that season is recomputed
  (the daily sweep's correction of an old result, a `reprocess-year`), and
  `records/all/teams` with them, from the seasons' team records the pipeline holds.
- **R4.8** Old addresses redirect, with no end date: `/matches#noteworthy` with any year
  and filters, and `/matches` for a past year, open `/records/highest-scores` with the
  same year and filters; the redirect replaces the history entry, so Back does not
  return to it. Tests cover each row of the design's redirect table, with and without
  filters. The site is a
  static export and the hash never reaches a server, so the page does this itself.
  `/records/{board}` is exported as `/event/{event}` is (a shell entry and a line in
  `frontend/public/_redirects`).
- **R4.8a** The Matches page: header link and page name unchanged; no tab row; its help
  button stays. The box shows when the unfiltered Upcoming list is empty, decided from
  the prepared file the page already reads (no new request); the filtered-and-empty line
  shows when a filter is set and nothing comes back. A test covers the three states:
  matches, none scheduled, none fitting the filters.
- **R4.9** Help: one help panel per board, holding that board's rule from the design note
  in the site's help wording; the help tests cover the new panels.
- **R4.10** Phone layout: no board scrolls sideways at 390 px. Match boards use the phone
  match row the site already has.
- **R4.11** Speed: the All records view reads one file; a board in its default view reads
  one file; the harness measures `/records` and one board of each board group, and the
  build reports the sizes of the record files for 2026 against the design's estimates.
- **R4.12** Verification in production after step 3: the 2026 top three of Win streaks are
  teams 3467 (54), 118 (52) and 4414 (50), and Biggest upsets is led by qualification
  match 74 of the Michigan championship's DTE Energy Foundation Division (201 to 89, a
  1.0% chance), as the implementer note found on Mon 12-07. A difference is explained (a
  later correction at The Blue Alliance) or is a defect.

## 5. Smaller leftovers

Where each was recorded, and how far it was checked on Tue 12-15. "Believed open" means no
later document or pull request mentions a fix and the code was not traced. Paths are under
`docs/superpowers/`.

| # | Recorded in | Checked |
|---|---|---|
| 5.1 | `specs/2026-12-07-community-round-1/build-report.md` lines 108-109: coloring "needs their percentiles computed in the backend" | Seen: the derived 2026 columns get no percentiles |
| 5.2 | `specs/2026-12-07-community-round-1-design.md` lines 2420-2421, "Problems found on the way" | Seen in the code: the upcoming files are filtered to the current season. Cannot be seen live: its example ended Tue 12-08, and after the previous season closes on Mon 12-28 none can occur before November 2027 |
| 5.3 | The build report, lines 115-117 (its counts are out of date) | Seen: 12 of 2027's 224 events have null coordinates in `backend/src/data/locations/2027.json`: the six in Israel, three in Brazil, two in Guangzhou, `2027cttc`. 21 of 2026's 341 do too; 2026 is not changed, because the Events order and the home page use the current season |
| 5.4 | The build report, lines 112-113 | Seen: `_preseason` in `backend/src/site/home.py` returns nothing once the first event starts |
| 5.5 | `specs/2026-12-11-display-fixes-design.md` lines 428-431, under Risks | Believed open; not looked at in a browser |
| 5.6 | The same design, lines 434-435 | Believed open |
| 5.7 | `research/2026-12-11-page-load-performance/after-the-build.md` lines 240-242 | Seen: `frontend/src/pagesContent/team/main.tsx` shows Not Found when the team has no last season. The count of 89 was not rechecked |
| 5.8 | The display-fixes design, lines 448-449 | Believed open |

- **R5.1** For each leftover the build first reproduces it: a failing test, or a browser
  observation on the live mirror recorded in the build report. 5.2 is reproduced
  as a test of the pipeline's rule on made-up dates and matches, because the live data will
  no longer show it. A leftover is dropped as already fixed only when its cause is shown
  to be gone.
- **R5.2** Each fix is at the cause. 5.2 and 5.4 are faults in what the pipeline
  writes; the page is not taught to correct the file.
- **R5.3** 5.2: every reader sees a previous-season event being played. While the
  previous season can still be open (from the rollover until its close, the site's one
  rule for a live trailing season, `isLiveYearAt`), the current season's Events page reads
  the index (the one read within the minute, else one request) and waits for it before
  its first draw; only while one of the index's `trailing_windows` holds now does it read
  `events/{year}` of the previous season, whose events being played join the Ongoing
  group before ordering. A failed read, or an index without `trailing_windows`, is the
  status line, reported. The rest of the year the Events page reads no index for it and
  does not wait, and the Matches page requests no file it does not request as built.
  Verification: a pure test of the decision (in the period and outside it; a window open,
  closed, or the field missing) and page tests of the Events page's requests on made-up
  dates: in the period a repeat visit makes exactly one request, for the index, before
  drawing and shows the previous-season event when its window is open; outside the period
  a repeat visit draws with no request.
- **R5.4** 5.3: the corrections live in the input of `backend/scripts/make_location_tables.py`
  (a list of event key and corrected city or coordinates), so the weekly remake keeps them
  and the test that the tables equal a remake still passes.
- **R5.5** 5.5 and 5.6 are checked in a browser at 800 px, and 5.6 also with the team's
  data held back by the test, as R1.4 does for the photo.
- **R5.6** 5.7 shows the wording in the design. A team number that is not listed at all
  keeps "Team not found".

## 6. Head starts for the next page

Code as built (seen): intent reads (`frontend/src/api/core/intent.ts`,
`frontend/src/api/intentReads.ts`) cover links to team, event and match pages, with their
bounds: one per destination per minute, at most 6 requests in flight, none under save-data
or a 2g connection. What a page reads first is one function per page kind in
`frontend/src/api/core/pageReads.ts`. `prefetchFile` (`frontend/src/api/core/store.ts`)
loads a file's bytes into the browser's cache without parsing them; the Teams page uses it
for the full season. Sizes seen Tue 12-15: `events/2027` 13,237 bytes, `events/2026`
54,473; `team_years/2027.limit=100.metric=epa` 10,849, 2026's 18,720; `home/listing`
1,969 and `home/live` 392; `team_to_events` 19,632; `team_years/2027` 407,339.

- **R6.1** The idle set is the design's table. It starts only after the first page's
  content is drawn and the browser reports an idle moment with no page read in flight,
  once per visit (per tab), and never under save-data or a 2g connection.
- **R6.2** A file of the idle set is not parsed or stored a second time by the head start:
  it uses the byte-only path, and the page that later needs the file reads it by the one
  read function with its own freshness, as intent reads do. A file the store holds as
  current is not requested.
- **R6.3** The list of files a head start asks for, for each header page, comes from the
  same one function per page kind that the page's own fetcher uses, extended to Home,
  Teams, Events, Matches and Records. The idle set is a named subset of those lists, kept
  in one place; no second table of paths.
- **R6.4** Header links get intent reads under the existing bounds and the existing test
  that a fetcher decides its reads nowhere else.
- **R6.5** The reader's place found by the idle set is the one kept for the visit (R3.4).
- **R6.6** A head start that fails is not a degradation: nothing is shown, and the page
  that later needs the file reads it itself and shows the status line if that read fails.
  The failure is reported as any failed read is.
- **R6.7** Verification: unit tests of which files the idle set and each header link ask
  for, in each state (follows or none, save-data, file already current); the harness on
  the second page of a visit before and after (Home to Events, Home to Teams, a team page
  to Records) and on the first page's time to content, which must not be slower beyond
  the spread between runs. The build reports the idle set's measured total.

## New entities and identifiers

The record files are a new family of prepared files under one prefix, `records/`. Like
`home/` and `icons/`, a file's address is its path: it is not resolved through the index
or a season's epoch.

| Entity | Identifier | Written by | Read by | Freshness in the browser |
|---|---|---|---|---|
| Record holders of a season: the first row of every board | `records/{year}/holders` | the pipeline | the All records view | current season: as the season's events file; other seasons: settled |
| Match boards of a season: nine boards, 30 rows each, only the fields a row shows | `records/{year}/matches` | the pipeline | match boards | the same |
| Team boards of a season, the first 30 of every ranking | `records/{year}/teams` | the pipeline | team boards with no region chosen | the same |
| Team boards of a season, every team | `records/{year}/teams_full` | the pipeline | team boards with a region chosen | the same |
| Event and region boards of a season | `records/{year}/regions` | the pipeline | event and region boards | the same |
| Team boards across seasons (All time), the first 30 of every ranking | `records/all/teams` | the pipeline, from the seasons' team records | the three All time boards with no region chosen | as the current season's |
| Team boards across seasons, every team | `records/all/teams_full` | the same | the three All time boards with a region chosen | as the current season's |
| Previous-season events not yet settled | field `trailing_windows` of the index, `{event key: [from_ms, until_ms]}`, empty once the previous season closes | the previous season's publish | the Events page | as the index |
| A board's address | `/records/{board}`; `/records` is the All records view | the site | readers, shared links | n/a |
| A board address's parameters | `year` (a number, or `all` for All time), `week`, `country`, `state`, `district`, `playoff`, `side` (`above`, `below`), `part` (`auto`, `teleop`, `endgame`, `rp_1` to `rp_3`) | the site | the Records page | n/a |
| Coordinates of an event | fields `lat`, `lng` on each event of the current season's `events/{year}`, null when not known, named as the home listing names them | the pipeline, from the location tables | the Events page | as the file |
| Each team's events of another season, offseason events included | `team_to_events/{year}`, 2002 to the previous season: `{teams: {team: [event keys]}}`, the current season's `team_to_events` shape; a fixed address | the pipeline, at every publish of its season; past seasons filled from the stored tables | the Events page of that season, for a reader who follows a team | live season: `unsettled`, the windows of every event of the season; otherwise settled |
| Coordinates of another season's events | `event_places/{year}`, 2012 to the previous season: `{places: {event key: [lat, lng]}}`, only the events the location table places; a fixed address | the same, from the location tables | the Events page of that season | the same |

`{board}` is one of: `highest-scores`, `highest-combined-scores`, `highest-losing-scores`,
`highest-auto-scores`, `highest-teleop-scores`, `highest-endgame-scores`,
`biggest-upsets`, `biggest-blowouts`, `closest-playoff-finishes`, `best-records`,
`win-rate-against-expectation`, `win-streaks`, `most-matches-played`, `epa-leaders`,
`most-improved-teams`,
`most-unpredictable-events`, `best-team-of-each-region`, `strongest-countries`,
`districts-against-regionals`. The list is fixed; a board renamed later keeps its old
address as a redirect.

The paths carry a year, so `records/{year}/…` is added to the year-from-path rule on both
sides (`backend/src/google/year_path.py` and its test vectors, `frontend`'s
`yearFromPath`).

`team_to_events/{year}` and `event_places/{year}` carry a year too, and are added to the
same rule on both sides. Like the record files they sit outside the index and every year
epoch.

No existing identifier changes. `team_to_events` gains a reader and keeps its path.

## Lenses

- **Security invariants:** none touched. No secret, credential, permission or user input
  reaches a server; the filtered match boards send the same five filter values the
  Noteworthy tab sends. The Blue Alliance key in the site's code is as built.
- **Operator steps:** none for the owner. The build agent runs step 2 of the Records
  rollout, the filling of past seasons, once; its duration is not known until the
  one-season trial.
- **New state:** the reader's place in the browser's session storage. It is a copy that
  can be found again at any time, and nothing depends on it being right.

## Adversarial review (folded in)

Two independent reviews on Tue 12-15, one against the code and one against the live
mirror and its failure modes, found no blocker and 20 points to fix. What changed:

| Finding | Change |
|---|---|
| Six existing boards already have two definitions of their rule; computing some boards in the browser would add a third | R4.1: one definition; every board computed in the pipeline; the 630 KB season file is no longer read by any board |
| Adding files to a past season under its epoch rewrites every file of that season, 24 times over | The record files have fixed addresses outside the epochs (R4.6), with a one-season trial before the rest |
| Slimming the Noteworthy file breaks pages of an earlier build | The Noteworthy file is left alone; slim rows go in the new match boards file; the old file is deleted after its readers age out (R4.3) |
| The Records rollout had no workable order | Three steps in the design; R4.5 |
| The Events page would wait without limit for a request it does not control, and repeat visits would get slower | The page never waits for the reader's place (R3.3); the place is kept for the visit (R3.4) |
| Followers' ordering in past seasons needed files only a rebuild of every season would create | Other seasons' files sit at fixed addresses outside the epochs and are filled from the stored tables, as the record files (owner's decision, Tue 12-15) |
| A new per-season file would repeat `team_to_events` | The current season reads the existing file; another season's file has its shape |
| What a follower sees when that file cannot be read was undecided | The design's second degradation |
| All six 2027 events in Israel, and six more, have no coordinates; the report's "eleven" was out of date | Leftover 5.3 rewritten; corrections in the generator's input (R5.4) |
| The pipeline already downloads the media lists that hold photo addresses; the browser's request is an unnamed exception to the static-files rule | Raised with the owner, who decided on Tue 12-15 that the photo's address stays with the browser. The no-fallbacks work has since named the request in the rule |
| Placeholder teams would lead Most matches played when Week is set to Offseason | Left out (corrections to the note) |
| "Cannot be reproduced, so drop" would drop the previous-season-event leftover after the season closes on Mon 12-28 | R5.1 |
| The new data check duplicated an existing one that failed to catch the events | The leftover was then fixed by the no-fallbacks work's settled-events change (requirements F14) and left this design |
| The photo box wraps under the text at 1024 px for a team with five rank cards; a broken picture shows a broken-image mark; on a phone the photo could itself jump | R1.1, R1.5, R1.2 |
| New files' freshness in the browser was not stated | The table above; R3.6 |
| `team_records/all` "never changes" contradicted the risk about corrections | R4.7 |
| Wording on screen left open | The design's edge table: the 12-match line and "Loading…" |
| `records/{year}` one prefix from `team_records/{year}`; the note's board addresses differed | One prefix, `records/`, and the fixed list of board names above |

Rejected as real but not worth fixing: a reader behind a VPN gets the wrong place (true of
the home page as built); board addresses derived from names (the list is fixed); the
count of harness states in R3.8 (it follows the owner's request on speed).
