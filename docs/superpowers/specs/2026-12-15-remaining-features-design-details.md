# Remaining features: details for the build

Companion to [the design](2026-12-15-remaining-features-design.md). The owner does not
need this file to approve. It states requirements and their verification; the technique is
the implementer's unless a line says otherwise. Terms are the design's: followed team,
followed event, reader's place, prepared file, board, board group, event group.

Figures marked **seen** were read from the code or the live mirror on Tue 2026-12-15;
figures marked **believed** were not.

## Starting point and coordination

- The build branches from `cph-staging` after the no-fallbacks work's third deploy
  (the "one address" ship) has merged. Its interfaces file gives one owner per file per
  ship and assigns `frontend/**`, `backend/src/site/{home,noteworthy,match}.py`,
  `backend/src/google/**`, `backend/tests/data/prepared_files.json` and the three
  `CLAUDE.md` files to its units (seen, section 11 of
  `docs/superpowers/plans/2026-12-15-no-fallbacks-interfaces.md` in that work's
  worktree).
- Line numbers and file names in this file are as of commit `14257a2`. No-fallbacks will
  have moved them; the build's first step re-reads each named file.
- Every new catch, default, retry, skip or second address is either absent or one of the
  three degradations the design lists, entered on the allowed-fallbacks list
  (`backend/tests/data/allowed_fallbacks.json` and its frontend counterpart).
- The static-files rule's guards hold: `frontend/tests/guards.test.mjs` keeps the list of
  server exceptions at two, and every new prepared file is declared in
  `backend/tests/data/prepared_files.json` with the pages that read it.

## Stated principles this work touches

| Principle | Conforms or amends |
|---|---|
| Pages read only static files (root `CLAUDE.md`) | Conforms. Under Choice 1's Move the first exception is renamed from "the filtered Noteworthy tab" to "a filtered match board on the Records page"; the wording changes in root `CLAUDE.md`, `frontend/src/api/serverExceptions.ts` and the guard in the same change. The count stays two |
| The fallback rule (added by no-fallbacks) | Conforms. Three degradations, each decided by the owner in the design |
| The release rule: a release can live with what the next release wrote | Conforms. The Noteworthy file gains keys and loses fields; R4.3 says how |
| Tests are fast, each behaviour once at the lowest level | Conforms. Ordering, board rules and layout choices are pure functions tested without a browser |

No mechanism in this design defends against anyone: nothing here is a security control.

## Outside systems

| System | What the design assumes | Ground | Fake |
|---|---|---|---|
| The Blue Alliance, team media, read by the browser | `/team/frc{n}/media/{year}` answers a list; the item marked `preferred` of type `imgur` carries `direct_url` | Seen: the photo of team 4414 for 2026 is drawn on the live page | None in the frontend tests; the photo's layout is tested with the address given as data. Unchanged |
| The Blue Alliance, match records, read by the pipeline | `dq_team_keys` per alliance is filled for a disqualification | Seen for three 2026 matches; believed for every event. If wrong: a match with a disqualified alliance scoring nothing appears on Biggest upsets | `backend/tests/fake_tba.py`; the build adds a disqualified match to its data if none is there |
| Cloudflare, `/cdn-cgi/trace` on the site's own address | Answers `colo=XXX`, the data center's airport code | Seen: the home page uses it (`frontend/src/home/trace.ts`) | The existing home tests' trace text |

Nothing new is recorded in real use: the photo request and the trace request are the
browser's own, and neither passes through the mirror.

## 1. Robot photo

Code as built (seen): `frontend/src/pagesContent/team/overview.tsx` holds the photo's
address in state, null until `getMediaUrl` (`frontend/src/utils.tsx`) answers. The text
column is `w-full` until then and `lg:w-auto lg:flex-grow` after; the box
(`h-[250px] w-[300px] mx-auto lg:ml-8 mb-4`) is drawn only when the address is set.

- **R1.1** At 1024 px or wider the layout of the Overview tab's top block is the same
  before the photo arrives, after it arrives, and for a team with no photo: the box
  occupies 300 by 250 px with its left margin from the first draw.
- **R1.2** Below 1024 px no photo box is in the top block. The photo is drawn after the
  last event's matches on the Overview tab, in a box of fixed size, only once its address
  is known.
- **R1.3** The photo is scaled to fit its box and never cropped, as built.
- **R1.4** Verification: a test of the layout choice as a pure function of (width class,
  photo address); and one browser check on the built site that the position of the rank
  boxes and of the first match row is the same before and after the photo request
  completes, at 1280 px and at 390 px, with the photo request held back by the test.
- **R1.5** The catch in `getMediaUrl` that turns a failed request into "no photo" is the
  design's second degradation and goes on the allowed-fallbacks list.

## 2. Teams rows

Code as built (seen): `frontend/src/components/Table/rowsPerPage.ts` exports
`DEFAULT_ROWS_PER_PAGE = 10` and `EVENT_ROWS_PER_PAGE = 50`; the Teams page's tables pass
no size and get 10.

- **R2.1** Every paged table on the Teams page starts at 50 rows. Other pages' tables keep
  their sizes.
- **R2.2** The default view still reads only the top-100 file
  (`frontend/src/pagesContent/teams/teamsSource.ts`); going past row 100 asks for the full
  season, as built.
- **R2.3** Verification: the existing first-view test extended to assert the size; the
  page-load harness run on `/teams` before and after, time to content not slower beyond
  the spread between runs.

## 3. Events order

Code as built (seen): `frontend/src/pagesContent/events/groups.ts` (`groupEvents`) sorts
the three event groups; `frontend/src/home/homeLogic.ts` (`planRows`, `distanceKm`) holds
the home page's rule; `frontend/src/home/useFollow.ts` holds follows;
`frontend/src/api/home.ts` (`visitorPlace`) finds the reader's place. The events file
`events/{year}` has no coordinates and no team lists (seen: `events/2026`, 341 events,
54,473 bytes compressed; `events/2027`, 224 events, 13,246 bytes). The home listing has
both, for listed events only. Coordinates come from the location tables
(`backend/src/data/locations/`, `event_place`), which exist for 2026 and 2027 only (seen).

- **R3.1** The order within each event group is the design's table. It is one pure
  function of (events, followed teams, followed events, teams at each event, reader's
  place, now), tested without a browser, covering: no follows and no place gives the order
  as built; an event in step 1 is not repeated in step 2 or 3; events without coordinates;
  fewer than 8 events with coordinates; filters applied before ordering.
- **R3.2** The distance rule and the "which events a followed team is at" rule are shared
  with the home page, not copied: one definition each.
- **R3.3** A season whose events have no coordinates (every season before 2026, as built)
  has no "Near you" cards: its order is follows, then the order as built. This is not a
  degradation; the data does not exist for those seasons.
- **R3.4** The page computes the order once per load, when the events file, the reader's
  place (found or not) and, for a reader with a followed team, the team lists are known.
  Changing a filter re-applies the same inputs; it does not look anything up again.
- **R3.5** A reader with no followed team requests no file the page does not request as
  built, apart from the two place requests.
- **R3.6** The label on a card ("Following", "Near you") is part of the card's fixed
  height at 768 px and wider, so labelled and unlabelled cards align.
- **R3.7** Verification of speed: the page-load harness
  (`docs/superpowers/research/2026-12-11-page-load-performance/harness/`) on `/events`
  for 2026 and 2027, before and after, in three states: no follows; one followed team;
  place lookup blocked. Compare runs answered from the same Cloudflare location. Time to
  content slower than before beyond the spread between runs is a defect to fix, not to
  report and ship.
- **R3.8** The build reports how many events of 2026 and of 2027 have no coordinates.

## 4. Records

The rules of every board, its ties, minimums, filters and columns are in
[the Records design note](2026-12-07-community-round-1/notes/records.md); the figures it
was checked against are in
[its implementer note](2026-12-07-community-round-1/notes/records-implementation.md),
whose code references predate the static-files work and are not current. Mockups:
`2026-12-07-community-round-1/mockups/final/records-*.html`.

- **R4.1** Each board's rule has one definition, in the pipeline, used for the prepared
  file, the All records view's first row and the server's filtered answer, so the three
  always agree. Boards the browser can compute from a file a page already reads (Best
  records for a season, EPA leaders, the four event and region boards) may be computed
  there, with the rule tested once where it lives.
- **R4.2** A board's rule is tested on small made-up data at the lowest level: ties and
  their order, the disqualification rule, the 12-match and top-quarter limits, a streak
  across events and (for All time) across seasons, a season before 2016.
- **R4.3** The Noteworthy file changes shape (three more keys, fewer fields per match).
  A page from the release before must still draw from the new file, and the new page from
  the old file until the first refresh after the deploy has written the new one: the
  fields the old Noteworthy tab reads stay, or the change is split across two releases.
- **R4.4** Past seasons: one rebuild writes the record files for 2002 to 2026. The
  declared list marks them for every kind of season, the rollover rehearsal test covers
  them, and the ship check reads them for one past season, the trailing season and the
  current season. The Records link is not deployed before the check passes.
- **R4.5** Old addresses under Choice 1's Move: `/matches#noteworthy` and `/matches` for a
  past year open `/records/highest-scores` with the same year and filters. The site is a
  static export and the hash never reaches a server, so the page does this itself.
- **R4.6** Help: one help panel per board, holding that board's rule from the design note
  in the site's help wording; the help tests cover the new panels.
- **R4.7** Phone layout: no board scrolls sideways at 390 px. Match boards use the phone
  match row the site already has.
- **R4.8** Speed: the All records view reads one file; a board in its default view reads
  one file; the harness measures `/records` and one board of each board group, and the
  build reports the sizes of the new files for 2026 against the design's estimates.
- **R4.9** Verification in production after the deploy: the 2026 top three of Win streaks
  are teams 3467 (54), 118 (52) and 4414 (50), and Biggest upsets is led by qualification
  match 74 of the Michigan championship's DTE Energy Foundation Division (201 to 89, a
  1.0% chance), as the implementer note found on Mon 12-07.

## 5. Smaller leftovers

Where each was recorded, and how far it was checked on Tue 12-15. "Believed open" means no
later document or pull request mentions a fix and the code was not traced. Paths are under
`docs/superpowers/`.

| # | Recorded in | Checked |
|---|---|---|
| 5.1 | `specs/2026-12-07-community-round-1/build-report.md` lines 108-109: coloring "needs their percentiles computed in the backend" | Believed open |
| 5.2 | `specs/2026-12-07-community-round-1-design.md` lines 2420-2421, "Problems found on the way" | Believed open |
| 5.3 | The same design, lines 2414-2418 | Believed open |
| 5.4 | The build report, lines 115-117 | Believed open. The same lines say 18 events of 2027 that FIRST lists at latitude 0, longitude 0 are "placed by city or left unplaced"; R3.8 counts what is left |
| 5.5 | The build report, lines 112-113 | Seen: `frontend/src/home/homeLogic.ts` returns nothing without the listing file's weekly counts, which the file carries only until the first event starts |
| 5.6 | `specs/2026-12-11-display-fixes-design.md` lines 428-431, under Risks | Believed open; not looked at in a browser |
| 5.7 | The same design, lines 434-435 | Believed open |
| 5.8 | `research/2026-12-11-page-load-performance/after-the-build.md` lines 240-242 | Believed open |
| 5.9 | The display-fixes design, lines 448-449 | Believed open |

- **R5.1** For each leftover the build first reproduces it (a failing test, or a browser
  observation on the live mirror recorded in the build report). One that cannot be
  reproduced is reported as already fixed and dropped.
- **R5.2** Each fix is at the cause. 5.3 and 5.5 are faults in what the pipeline writes;
  the page is not taught to correct the file.
- **R5.3** 5.2: in a week when no event of the previous season is being played, the
  Events page and the Matches page request no file they do not request as built. The
  harness run of R3.7 covers it.
- **R5.4** 5.3: a data check over a season's events names every event whose last day has
  passed and that reads "Ongoing" or "Upcoming"; it runs with the pipeline's other
  invariants and reports through the failure record.
- **R5.5** 5.6 and 5.7 are checked in a browser at 800 px, and 5.7 also with the team's
  data held back by the test, as R1.4 does for the photo.
- **R5.6** 5.8 shows the wording in the design. A team number that is not listed at all
  keeps "Team not found".

## New entities and identifiers

| Entity | Identifier | Written by | Read by | Seasons |
|---|---|---|---|---|
| Teams at each event of a season | prepared file `event_teams/{year}` | the pipeline, with the events file | the Events page, only for a reader with a followed team | every season |
| Team records of a season | prepared file `team_records/{year}` | the pipeline | team boards | every season |
| Team records across seasons (Choice 2) | prepared file `team_records/all` | the pipeline | the three All time boards | one file |
| First row of every board | prepared file `records/{year}` | the pipeline | the All records view | every season |
| A board's address | `/records/{board}`, `{board}` being the board's name in lower case with hyphens (`biggest-upsets`); `/records` is the All records view | the site | readers, shared links | n/a |
| A board address's parameters | `year` (a number, or `all` under Choice 2), `week`, `country`, `state`, `district`, `playoff`, `side` (`above`, `below`), `part` (`auto`, `teleop`, `endgame`, `rp_1` to `rp_3`) | the site | the Records page | n/a |
| Coordinates of an event | fields `lat`, `lng` on each event of `events/{year}`, null when not known | the pipeline, from the location tables | the Events page | 2026 on |

The file names follow the existing pattern (`events/{year}`, `team_years/{year}`). Each is
resolved as the events file is: through the index for the current and trailing seasons,
under the season's fixed epoch for past ones.

## Lenses

- **Security invariants:** none touched. No secret, credential, permission or user input
  reaches a server; the filtered match boards send the same five filter values the
  Noteworthy tab sends.
- **Operator steps:** none for the owner. One rebuild of past seasons, run by the build
  agent with the rig's existing commands.
