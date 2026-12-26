# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working in the `frontend/` directory.

## Commands (run from `frontend/`)

```bash
yarn install       # Install dependencies
yarn dev           # Dev server at localhost:3000
yarn build         # Production build
yarn export        # Static export into out/, with the _shell copies (what ships)
yarn lint          # ESLint
yarn prettier      # Format with Prettier
node --test tests/*.mjs  # Unit tests (node:test; modules they import must be import-free, erasable TS)
```

Note: `yarn dev` sets `NODE_OPTIONS=--max_old_space_size=3072` to avoid OOM on large builds.

## Tech Stack

Next.js 13 (Pages Router), TypeScript, Tailwind CSS, DaisyUI, Nivo/Highcharts (charts), TanStack Table (v8).

## Structure

- **`src/pages/`** — Page routes. Key pages:
  - `teams/` — Team rankings table with filters
  - `team/[team]/` — Individual team page (EPA history, event results)
  - `events/` — Events list
  - `event/[event]/` — Individual event page (team standings, match results, simulation)
  - `matches/` — Match list
  - `match/[match]/` — Individual match page (breakdown, predictions)
  - `compare/` — Side-by-side team comparison
  - `blog/` and `docs/` — Markdown-rendered content pages

- **`src/components/`** — Shared components:
  - `Figures/` — Chart components (Line, Bar, Bubble, Scatter, YearLine, EventLine, TeamLine) built on Nivo/Highcharts
  - `Table/` — TanStack Table wrapper with sorting/filtering, `BreakdownTable`, `InsightsTable`
  - `MatchTable.tsx` — Match listing component
  - `filter.tsx`, `filterBar.tsx`, `filterConstants.tsx`, `multiSelect.tsx` — Filter UI

- **`src/api/`** — Data fetching (see "Data Flow"):
  - `storage.tsx` — `readFreshOrSettled` (the one read function), `peekStored`, `prefetchFile`, `readFixed`, `iconSheetUrl`, `readImageBlob`, `earlyHead`; it wires the store, the hints and the reader.
  - `core/` — the import-free reader, path resolution and addresses, the fresh-or-settled rule (`freshness.ts`) and read function (`store.ts`), the current-season team page (`teamYear.ts`), `Fetched<T>`, team parts, fetcher paths.
  - `earlyReads.ts` — the head script's early reads (`src/pages/_document.tsx` puts it in every page's HTML).
  - `intentReads.ts` — intent reads: the document's listeners for links the visitor is about to follow (see "Intent reads").
  - `teams.tsx`, `events.tsx`, `matches.tsx`, `team.tsx`, `event.tsx`, `match.tsx`, `header.tsx` — Entity-specific fetchers.
  - `serverExceptions.ts` — the only two reads that reach the server (see the tenet).
  - `errorReports.ts` — the page collector, the only code that sends error reports (see "Error reports").

- **`src/layouts/`** — `siteLayout.tsx` (main nav/footer wrapper), `blogLayout.tsx`.

- **`src/constants.tsx`** — **Update this each season.** Contains:
  - `CURR_YEAR`, `CURR_WEEK`
  - `BACKEND_URL` and `BUCKET_URL` (the prepared files' address in R2) — build settings, see "Environment"
  - `RP_KEYS` / `RP_NAMES` — year-keyed ranking point names for the filter/display layer
  - `BREAKDOWN_YEARS` — years with full match breakdown support
  - Event name shortening maps and division-to-parent-event mappings

## Tenet: pages read only static files

**A page shows only what it reads from static files that Cloudflare serves.** No page
asks the mirror's server for data, there is no fallback to the server, and no Cloudflare
Worker runs on any request a page makes (the site itself is an assets-only Worker with no
code). A missing file is a defect: the page shows the status line "Could not load this
page's data" (`src/components/DataStatus.tsx`) and a test or the ship check must catch it.
Every new design starts from this rule; the public API is not a page and is outside it.

Exactly two exceptions call the server, both in `src/api/serverExceptions.ts`, because
each filter combination is computed on request:

- `getFilteredRecordMatches`: a match board of the Records page with a week, region or
  Comp Level chosen (the server's filtered Noteworthy route, whose answer carries the
  Records boards under `records`);
- `getFilteredUpcomingMatches`: the Upcoming list of the Matches page with a filter chosen.

Unfiltered, both read static files, and the two refuse to ask the server when no filter
is set (their paths come from `src/api/core/serverQuery.ts`, which gives none then).
`tests/guards.test.mjs` is a fast check of the source text, one rule per name: a third
export in that module fails it; so do `BACKEND_URL` outside it and the API pages,
`PUBLIC_API_URL` or the API's host name outside `constants.tsx` and the API documentation
pages, the mirror's domain outside `constants.tsx`, `BUCKET_URL` outside `constants.tsx`
and `api/storage.tsx`, any `XMLHttpRequest`, `sendBeacon`, `EventSource`, `WebSocket`,
`new Image(` or `.src =`, and the name `fetch` (called, aliased or quoted) outside a short
list of files (`api/storage.tsx`, `api/core/reader.ts`, `api/earlyReads.ts`, `api/home.ts`,
`api/serverExceptions.ts`, the TBA photo helper in `src/utils.tsx`, the simulation worker).
A new file under `src/api/` gets no exemption. What it cannot see: an address assembled
at run time and handed to an allowed reader or a JSX `src`, a property name built from
parts, requests inside a library. The check at the end of a ship sees those. `tests/fetchers.test.mjs`
reads every file in the declared list `backend/tests/data/prepared_files.json` from a fake
bucket that throws on any other origin; a page reading a new file adds it to that list.

## Error reports

Outside the static files, a page may send error reports to Sentry and fetch a team's robot
photo from The Blue Alliance (the robot photo helper in `src/utils.tsx`), the match page
may show the match's video in YouTube's embedded player
(`src/pagesContent/match/[match_id]/video.tsx`), and the event page's Simulation and SOS
tabs may read Cheesy Arena's match schedule templates from GitHub (their worker,
`src/pagesContent/event/[event_id]/worker.ts`; Cheesy Arena's licence does not clearly allow
publishing them from the store), and every page runs Cloudflare's Web Analytics beacon, which
Cloudflare writes into each page it serves (no code here names it; it loads from
`static.cloudflareinsights.com` and reports to the site's own `/cdn-cgi/rum`); it sends
nothing else to any outside
service ([the root CLAUDE.md's tenet](../CLAUDE.md#tenet-pages-read-only-static-files)). `tests/guards.test.mjs` keeps
`src/api/errorReports.ts` the only file naming Sentry's address or library, `src/utils.tsx`
the only one naming The Blue Alliance's API, the match page's video the only one naming
YouTube's player and the event page's worker the only one naming GitHub's file address.

The page collector (`src/api/errorReports.ts`) reports an error the page's code did not
catch and every status line a page shows (`DataStatus` calls `reportStatusLine` with the
file's path, the answer's status and what the read asked for: `httpStatus` and `read` on
`missing`, which the reader sets; `read` is a `ReadNote` in `src/api/core/fetched.ts`).
A status line drawn elsewhere reports the same way: pass the read's own result to
`DataStatus`, never a result built by hand (the home page's `MissingLine` takes the file,
status and read from `liveStatusLine`). An error a part of a page catches and replaces with its
status line (the home page's `Contain`) goes through `reportCaughtError`, under the same
limits. So does a part whose code is not served: every `next/dynamic` import takes
`TabLoading` (a tab) or `PartLoading` (a part inside one, the line chart) as its `loading`,
which on the import's `error` shows "Could not load this part of the page. Reload the page to
load it again." (`PartNotLoaded`, `src/pagesContent/shared/tabLoading.tsx`) and reports the
error once; a simulation worker (Simulation, SOS) listens for its `error` event and does the
same (`workerError`). A new lazily loaded part or worker does likewise
(`tests/pages/missingCode.test.mjs`).
Before content is drawn only the keeper runs: an inline script of at most 400 bytes in every
page's head (`_document.tsx`) that pushes each `error` and `unhandledrejection` event, as
`[kind, event]`, to `window.__statbotics_errors` and does nothing else; the collector reads
the events later (`uncaughtOf`).
`_app.tsx` starts the collector after the load event, once the page's content is drawn and
painted: the part of a page that shows its content renders `<ContentDrawn />`
(`src/components/ContentDrawn.tsx`), whose effect marks the content in the document, and the
start runs two animation frames later (`src/api/core/contentDrawn.ts`). The content is the
page's data (`TabsSection` once not loading, unless `contentInTabs`, where each tab marks its
own; the home page's body; the match page), its status line (`DataStatus`), a known "not
found" (the team page's once `team/{n}` was read and names no other season, or at once for
an address no read can answer: a team that is not a number, a season outside the seasons;
an Upcoming or team Overview read answering `not_found`), or a page of text (`blogLayout`,
the blog index, the docs pages, 404). A new page or a new kind of content renders
`<ContentDrawn />` where its content appears. Two checks hold it. The first net,
`tests/contentDrawn.test.mjs`, follows each page file under `src/pages` through what it
renders (a JSX tag to the file it was imported from, by a value import or a dynamic
`import()`; never an import alone, a type import or a comment) and fails unless that path
reaches a file rendering the element `<ContentDrawn />` in JSX; `DataStatus` does not
count, because it renders it only on its "could not load" branch. It is file-level and
cannot see branches, so the page suite visits every page route of the fixture (its table
`ROUTES` must name an address for every page file) with the page's clock paused and asserts
`drawn` (`requests.test.mjs`). A page whose content never draws starts the
collector `CONTENT_DRAWN_LIMIT_MS` (10 s) after the load event (the home page while its
listing waits for the visitor's place). Which of the two started it is on the root element,
`data-collector-start` (`drawn` or `bound`). The fake Sentry keeps every report of the run:
a test waiting for a report passes `S.sentry.mark()` to `received`, so a report an earlier
test caused is not taken for its own.
Only then is Sentry's library loaded, as a chunk of the site, and not at all in a browser
whose user agent names a crawler (`CRAWLER`: bot, crawler, spider, slurp): a report carries
no header, so Sentry's own crawler filter cannot drop a crawler's reports, and a crawler's
renderer reading through an index days old is no visitor (the user agent is read, never
sent). A count of the page's reads
does not tell when content is drawn: the Teams page starts its read one draw after the router
is ready, and the event page reads in two stages. Limits: a browser reports when its draw (kept in localStorage) is
below `SENTRY_REPORT_SHARE`; one report per distinct error per UTC day; at most 5 per page
load. No visitor, cookie or header is sent; the page goes by its path and query string (the
site's query strings name the data shown and carry nothing personal), never its fragment.
With `SENTRY_DSN` empty (a local build) nothing is loaded or sent. The page suite's fake
Sentry (`tests/pages/fakeSentry.mjs`, port 6245) receives the test export's reports.

In the page suite the browser's clock runs on from each time a test sets it, and a page
reads its files some time after that, seconds later on a loaded machine. A step meant to
come "after the minute" sets the clock with `pg.later(61_000)` (the page's clock now plus
the minute), never the earlier load's clock time plus 61 s, which left one second of
margin and failed under CPU load.

Every page read races the browser store against its head start, a timer of the page's time
(`storeHeadStartMs`), so on a loaded machine a main thread busy after a draw can run the
timer before the store's answer, and the read goes to the network: through the index
(`manifest`), the versioned file then from the browser's own cache, unseen by the fake. A
step asserting that a load asks nothing (the current-season team page's reload inside the
minute, whose team figures part is read four frames after content drawn) pauses the page's
clock through the load and moves it a frame at a time, waiting between moves until the
store has answered every look begun (`reloadStoreFirst` in `tests/pages/teamFigures.test.mjs`:
a readwrite transaction on the store completes only after every earlier one). Left to run,
that step failed in 2 of 12 runs of its file with ten processes busy on eight processors
(Fri 2026-12-25), and in one of three whole suite runs before that.

What a report says follows the report rule
([DEPLOY.md, "What a report says"](../docs/superpowers/rig/deploy/DEPLOY.md#what-a-report-says)),
so that Sentry's mail alone says what went wrong and where:

| Report | Title (the issue's) | Tags | Fingerprint |
|---|---|---|---|
| status line | `Page could not load its data: event/… answered 404` (`got no answer` for `network`), naming the kind of file (`fileKind`: the path's first segment and "/…", or the path when it has no "/"), since an issue keeps its latest event's title; the message's second line is the first step: open the page; run `make check-prepared` | `part` `pages`, `kind` `status-line`, `subject` (the prepared file's path), `status`, `page` (`/event/2018casj?year=2018`); what the read asked for: `address` (the key of the file that failed at the data address, without the host: `v2/event/2026laman.c8367b82fdd3.bin`, a team part file, `live/…`), `index_cycle` and `index_age` (`4 d 18 h`) of the index it resolved through, `index_from` (`network`, `fresh-address` or `browser-copy`) and `retried` (`yes` when the index was read again at a fresh address after a 404) | `["status-line", kind of file, status]`: one issue per kind of file and answer, whatever file, page or query string (a client holding an old index fails on many event files at once); the daily limit still counts each file apart ([the issue hygiene design](../docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md)) |
| error not caught, or caught by `Contain` | the error's type and message, with its own stack trace | `part` `pages`, `kind` `uncaught-error` or `caught-error`, `page`; an Error kept from an `error` event adds `event` `error` and the event's `file`, `line`, `column` where given (an Error with no stack of its own then names its script) | Sentry's own |
| a value not caught that is not an Error | by what arrived (`uncaughtOf`): `Unhandled rejection with no reason`; `Unhandled rejection whose reason is not an Error (string): "…"`; `Script error from another origin: the browser hides its message and place`; `Uncaught error event with no Error: <message> (<file>:<line>)` | `part`, `kind`, `page`, `event` (`error` or `unhandledrejection`), `value_type`; a rejection's `value` (a rendering of at most 60 characters: an address without its query string, an e-mail address replaced); an error event's `message`, `file`, `line`, `column` where the browser gives them | one per kind: `["uncaught", "rejection", <type>]`, `["uncaught", "script-error-other-origin"]`, `["uncaught", "error-event", <type>]` |
| a value not caught that throws when read (a getter, a Proxy's trap, a revoked Proxy) | `Uncaught value that could not be read (<kind>)`: the event's kind, `unknown` for a value pushed in the keeper's place | `part`, `kind`, `page`, `event`, `value_type` `unreadable` | `["uncaught", "unreadable", <kind>]` |
| a report whose making or sending threw (Sentry's library failing on it) | `Report that could not be sent: <kind>` | `part`, `kind` `unsendable`, `report_kind`, `page` | `["report", "unsendable", <kind>]` |
| a note, never an issue: a page read past a browser store that had not answered within `STORE_SILENT_MS`, sent once the read has ended | a log line at level `warn`: `Page read past a browser store that did not answer: team_years/2026.limit=100.metric=epa`; attribute `first_step`: how the read ended (the data from the network, or the status line) and the wait; the count is of browsers a day, not page loads | attributes `part`, `kind` `store-silent`, `subject` (the path), `page`, `first_step`, `waited_ms`, `outcome` (`data` or `status-line`), `read` (`page` or `intent`) | none (a log line); the daily limit keys it `["store-silent"]`, one a browser a day whatever the file |
| a note, never an issue: an event or match page met an event file and a season figures file of two publishes and read the matching pair again (the season-file design's Choice 3) | a log line at level `warn`: `Page read a matching season figures file again: event/2026laman`; attribute `first_step`: none for one line when the visitor saw the data, else find why the current index names two publishes | attributes `part`, `kind` `season-figures-mismatch`, `subject` (the event file's path), `page`, `first_step`, `waited_ms` (the mismatch seen to the pair in hand), `reread` (`season-figures` or `both`), `outcome` (`data` or `status-line`), `read` (`page` or `intent`), `mismatches` (every pair this browser met since its previous line, counted in localStorage at `statbotics.errors.v1:figures-mismatches`) | none (a log line); the daily limit keys it `["season-figures-mismatch"]`, one a browser a day whatever the file; `make figures-mismatch` sums the lines by Pacific day |
| a note, never an issue: a read recovered through a stale index (the visitor saw the data) | a log line at level `warn`: `Page read through a stale index: event/2026laman recovered`; attribute `first_step`: find what served an index older than its files | attributes `part`, `kind` `stale-index-recovered`, `subject` (the path), `page`, `first_step`, `index_cycle`, `index_age`, `index_from` of the stale index, `address` (the key that answered 404), `fresh_address`, `fresh_cycle` | none (a log line); the daily limit keys it `["stale-index-recovered"]`, one a browser a day whatever the file |

Reading or rendering a reported value never throws out of the collector: what arrived is
read once per report, inside one `try` (`uncaughtOf`), and is never walked or turned into
text by `String()`; a string is read to at most `READ_MAX` (1,000) characters, cut at a
word, before it is scrubbed. Each report is sent in its own `try` (`send`), so one report
cannot stop the rest. Both are on the allowed-fallbacks list.

A **recovered read** (the reader's `recovered` dependency, wired to `reportRecoveredRead`
in `storage.tsx`) is a read, or a prefetch, whose file the index named answered 404 and
which then worked through the index read at a fresh address: the visitor sees the data,
so without a report a fault that hands browsers an old index (Cloudflare serving the index
past its `max-age`, a blob collection grace shorter than a cache's life) would leave no
trace. It is a note, as a silent store is: a log line of the pages project at level `warn`,
never an issue, so it mails nobody and does not stand in `make sentry-open` (a stale index
the visitor did not see is a leading indicator, not something wrong now;
[the issue hygiene design](../docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md#notes-from-pages)).
It is sent at once (`flush`), under the same limits; keyed by one fingerprint for every
file, each browser in the share sends at most one a UTC day, and it takes one of the page
load's five reports. The notes are read and counted in the log lines (`make
sentry-recent-logs`).

A value that plainly comes from outside the mirror's code (another origin's script error, an
extension's rejection with no reason) is sent, not dropped: each kind is one issue, under the
same limits as every report (once a day per browser, five per page load), and the count tells
whether one grows. Every tag value is capped at 200 characters.

Sentry's library 11 attaches a synthetic stack trace to every message by default, and
Sentry then titles the issue by the stack's top function (the first status-line issue was
titled `send`): the collector sets `attachStacktrace: false`. A read the browser abandoned
because the page was being left (the browser cancels the page's fetches after `pagehide`,
and the reader sees a rejected fetch as no answer, `network`) is not reported; a page the
browser keeps and shows again (`pageshow`) reports as before.

## Data Flow

Pages fetch data via `src/api/` functions, which return a `Fetched<T>`
(`src/api/core/fetched.ts`): `ok` with the data, `missing` when the file could not be
read, `not_found` when the file was read and the thing asked for is not in it (a match
absent from its event file, a team with no entry for a season). An event or team whose
file cannot be read and which `events/all` or `teams/all` does not hold is `not_found`
too (`unlistedIsNotFound` in `src/api/core/paths.ts`): a mistyped address says "not
found", not the status line. A page keeps a failed read only for `RETRY_FAILED_MS`
(`src/api/core/failedReads.ts`) or until the visitor chooses that season again.

Every fetcher reads through one function, `readFreshOrSettled(path, freshness)` in
`storage.tsx` (logic in `src/api/core/store.ts`), under **the fresh-or-settled rule**
(`src/api/core/freshness.ts`):

- A file's **unsettled windows** say when its data can change. An event file's window is
  its own dates, from 14 h before its start date to 84 h after its end date (UTC); a
  missing or malformed date counts as fresh. Files that hold their windows in an
  `unsettled` field: the current season's season parts and the two home files, and the
  **season files** of every season (`SEASON_FILE` in `store.ts`): the season list
  `team_years/{year}` and its top-100 file (the windows of the events that can change
  them, as the backend decides; the pages read whatever windows the file carries and
  assume none), a team's season `team/{n}/{year}` (the windows
  of the team's own events), Noteworthy `noteworthy_matches/{year}` (those of the
  events its boards are drawn from, every event but offseason ones), and another season's
  Events order files `team_to_events/{year}` and `event_places/{year}` (those of every
  event of the season, offseason ones included). The backend writes
  them while the file's season is live and never into a past season's file. One rule,
  with no special case for the current season: a live season's file without windows is
  missing data (`LACKS_WINDOWS`), neither stored nor drawn, and so is a season's event
  list without its `events`, and the home listing without its `weeks`
  (`homeListingFreshness`: a copy stored by an earlier build is read again); a season
  file without them that the index names past
  (neither the current season nor its `trailing_year`) is recorded settled
  (`unsettled: []`, `recordPast`). So a trailing team page whose windows are all closed is
  drawn from its stored copy at once, and one with an open window (an offseason event)
  is read fresh. A stored copy without windows is one this rule never kept (written
  before it): it is read again. `team/{n}` takes its season part's windows on the
  current-season team page and is settled everywhere else. A season's event list
  `events/{year}` takes the merged windows of the events it holds (`seasonWindows`).
  `team_to_events` holds its windows in `unsettled` (as the events file's), read by the
  Events page only for a reader with a followed team. The Events order (design section 3,
  `pagesContent/events/order.ts`: followed teams' events "Following", followed events,
  the nearest 8 within 500 miles "Near you", then the base order) applies to every
  season; another season reads its own files at fixed addresses, season files
  (`SEASON_FILE`): `team_to_events/{year}` for a reader with a followed team, and from
  2012 (`EVENT_PLACES_FIRST_SEASON` in `core/teamEvents.ts`, tied to the declared list's
  `first_season`) `event_places/{year}` for a reader whose place is known, both started
  with the events file (`eventsOrderFiles` in `pageReads.ts`); its followed-events step is
  empty (followed events are of the current season only). The order is worked out once a
  season (`orderStep`), when those files have answered, with the follows fixed when its
  reads started (`orderReadsStart`: a follow made in another tab mid-load takes effect at
  the next load) and the place known then; a place
  that became known only after the reads started has the places file asked for then. A
  failed `team_to_events/{year}` is the kept degradation (no "Following" from teams,
  reported); a failed `event_places/{year}` is the status line. Before the trailing close instant (`trailingWantsIndex` in
  `pagesContent/events/order.ts`, on `isLiveYearAt`) the current season's Events
  page reads the index (`readIndex` in `storage.tsx`: the one read within the
  minute, else one request) and waits for it before its first draw, then reads the
  trailing season's `events/{year}` only while one of its `trailing_windows` holds
  now (`trailingStep`); those events being played join the Ongoing group. A failed
  read, or an index without `trailing_windows`, is the status line; its report
  carries the index's read (its address, cycle and how it was read; an index the
  stale-index read replaced is the one used). After the close instant the page
  reads no index for it and does not wait.
  Upcoming Matches holds no windows
  and is always fresh. Every other file (`teams/all`,
  `events/all`, a past season's event files and event list) is settled.
- A **fresh** copy (now inside a window) is used with no request for 60 s after it was read;
  after that the page waits for current data and draws once. A **settled** copy is drawn at
  once only if it was last checked at or after the end of its latest closed window (the
  moment its data settled; `currentUntil` in `freshness.ts`); otherwise the page waits for
  current data and draws once. After the page's second idle moment a settled copy drawn at
  once is checked in the background (at most once a minute per file), which writes the
  store and the hint and never redraws. A copy read through the index keeps the URL it was
  read from (`address`); when the index still gives that URL, the check reads nothing and
  writes only the hint. Keep each hint equal to what the next load will decide, or the
  head script sends a request the page drops: the current-season team page rewrites
  `team/{n}`'s hint under the season part it read (`rehint`), since on a first visit the
  part arrives after `team/{n}` was judged.

The order of one read:

1. The in-memory memo, kept while the copy is current; reads of one file share one request.
2. The store (IndexedDB, `idb-keyval`): one record `{ data, fetchedAt, checkedAt, address }` at
   `v7_${path}`. The index is never awaited before the store. The first idle moment of a
   visit deletes every `v6_` entry once. **The store and the network race** (requirements
   F15.3): when the store has not answered within the file's head start
   (`storeHeadStartMs` in `store.ts`, by the kind of file the path names:
   `STORE_HEAD_START_SEASON_LIST_MS`, 150 ms, for the season list `team_years/{year}`;
   `STORE_HEAD_START_LARGE_MS`, 100 ms, for an event file, Noteworthy and the Records page's
   `teams_full`; `STORE_HEAD_START_MS`, 20 ms, for every other file; measured with the
   production files under a 4x CPU throttle on a moderately loaded machine, a healthy store
   answered each kind within its head start, the season parts over 435 KB (up to 651 KB)
   timed only on a quiet one; unthrottled, all but one read in 36 of two small files, on a
   shared machine; figures in requirements F15.3), the network read starts too and the first usable answer wins; a stored copy is drawn only when the
   fresh-or-settled rule takes it as current, and the page draws once. While one look at the
   store is past its head start unanswered, a new look starts the network at once, so the
   head starts of a page never add up. A failed network read waits for the store until
   `STORE_SILENT_MS` (2 s), since a stored copy would answer it, then ends in the status
   line. A page read past a store silent for `STORE_SILENT_MS` is reported once it ends
   (`store-silent`, with how it ended). `peekStored` answers nothing past the head start;
   the idle set's `headStart` waits up to `STORE_SILENT_MS` and loads nothing past a
   silent store; neither reports. The store's timers are a dependency (`timer`, which
   returns its cancel), so tests move them. A read that throws ends as a failed read does: `missing`, so
   the page shows its status line, and the error goes to `reportCaughtError`
   (`readFreshOrSettled` in `store.ts`, on the allowed-fallbacks list). Without the race a store that never answered (another tab of
   the site holding a write on it, reproduced Tue 12-15) left the page with no request,
   no data and no status line.
3. The network, by the file's address (`addressFor` in `src/api/core/paths.ts`):
   - **fixed**: the live copy `live/{path}.bin` (current season's top-100 file and season
     parts, a held fresh event of a live year) or the file's own address (`home/…`,
     `icons/…`, `icon_sheets/…`, `records/…` (the Records page;
     `src/api/core/records.ts` decides each view's one source), and another season's
     `team_to_events/{year}` and `event_places/{year}`), read with
     `cache: "no-cache"`; for a live copy any answer
     but 200 goes on through the index; a file at its own fixed address has no fallback (a
     read without `no-cache` would take the browser's own copy as current);
   - an event of a live year the page holds no copy of is read as if held when data the
     page has used says what it is (`knownFresh` in `store.ts`): its own window (a
     season part's `event_windows`, which name every event of the part's rows, or its
     dates in the season's event list), else its season's windows (season part, top-100
     file, season list, home's files). On the current-season team page every event is
     thus read by one request, with no probe. Settled: index only. Unsettled (or season windows containing
     now): live copy only, so its file is never transferred twice; a 404 goes on
     through the index a stage later;
   - **probe** (an event of a live year the page holds nothing about): the live copy and
     the index are requested together (`reader.readProbe`), and the versioned file is
     requested as soon as the index is in hand, without waiting for the live copy,
     unless it has already answered 200. A 200 wins (the versioned body is left
     unread); anything else takes the versioned file;
   - **index**: the reader (`src/api/core/reader.ts`) resolves the logical path
     (`src/api/core/resolve.ts`): a past year under `hist/{epoch}/…` by the epoch rule; a
     live year through the index `manifest.bin` (`blobs`), and `team/…` through the team
     part file named in `team_parts`.

   **A stale index.** When a file the index named (the file or its team part file) answers
   404, and only 404, the reader reads the index once more at an address no cache can hold,
   `manifest.bin?fresh=<ms>` (`readAfter404` in `reader.ts`): the data address ignores the
   query string and answers the current index, Cloudflare's cache keys on it, so a new value
   is a miss there (both seen Tue 12-15), and a client that answers the plain address from
   its own old copy whatever "no-cache" says (a crawler's renderer, seen in Sentry) cannot
   hold it. When that index names another address the file is read there; when it names
   the same one, or cannot be read, the read is missing as before, and its report says
   `retried` `yes`. When the file the fresh index names is read, the read is recovered and
   the collector reports it (`Page read through a stale index: … recovered`, "Error
   reports"). One fresh read per document, shared by every read waiting on it; it replaces
   the held index, so later reads resolve through it. The reader lives as long as the
   document, so client-side navigations share that one read; for a client that answers the
   plain index address from its own old copy, a page opened in the same document after
   the index's first minute reads that old copy again and gets no second fresh read, so it
   shows the status line with `retried` `no` (a crawler loads one page per document). Every read
   through the index takes this path: a page's reads, a probe's versioned file, team files
   and their part, the past-season prefetch and intent reads. The ordinary path sends no
   added request. It fixes the cause, an index older than the files it names, and a file
   missing from the current index still ends in the status line and its report.

   A network answer reaches the page at once; the store record and the hint are written
   without being awaited. When the data address cannot be read, a stored copy of any age
   is served with its time (`storedAt`), and the page shows "Could not update this page's
   data. Showing a copy from …" where the status line would be
   (`src/api/storedCopies.ts`, `src/components/StoredCopyNotice.tsx`); otherwise the
   result is `missing`. An index without `hist_epoch` gives a past season no address:
   `missing`. Search, Compare and the line charts read `Fetched` results and show the
   status line, never an empty list.

A **live year** is the current season, or the trailing season before Dec 28 00:00
America/Los_Angeles (the backend's rule in `backend/src/data/trailing.py`). A **hint** is a
localStorage entry `statbotics.current.v1:{path}` holding, in ms, until when the store's
copy needs no request; the read function writes it and never trusts it alone.

The reader's place is kept in session storage (`statbotics.place.v1`, `src/home/place.ts`)
for the visit and never sent anywhere.

**Early reads.** `src/pages/_document.tsx` puts a connection hint to the data address and
a head script (`earlyScript` in `src/api/earlyReads.ts`, at most 1,200 bytes,
`EARLY_SCRIPT_MAX_BYTES`) in every page's HTML. With the production data address it is
1,200 of the 1,200 bytes: one more early read does not fit, and a larger bound is the
owner's choice (it is inline in every page). From the address and the hints, the script requests the page's first data
files while the page's scripts load (the table is in that module's comments) and keeps
each promise in `window.__statboticsEarly`; the reader's request for the same URL with
`cache: "no-cache"` takes it, once (`takeEarly`). Only the page's first reads may take
one: at the first idle moment with no page read in flight, every early read not taken is
dropped (`makeEarlyHandover`). Team addresses that are not plain
digits get no early read. A season other than the current one is read through the
index, so its Teams page and team page ask for the index early unless the file's hint is
current; the hint follows the file's own windows (current until the next window opens
once all have closed, a minute while one is open). The route table is written once, as compact ES5 text, and
`earlyRequests` runs the same text in tests.

**Intent reads.** When a visitor shows intent to follow an in-site link to a team, event
or match page (a mouse or pen resting on it for 80 ms or pressing it, a touch held 80 ms or
a tap's release, keyboard focus shown as focused resting 300 ms; never scrolling, a quick
Tab or a link merely in view; a scroll ends a dwell only by taking the link from under the
pointer), the destination page's first reads start
(`src/api/core/intent.ts`, listeners in `src/api/intentReads.ts` installed by `_app.tsx`).
What a page reads first for an address is one function per page kind in
`src/api/core/pageReads.ts` (`destinationOf`, `readTeamPage`, `readPageFirst`), and for the
event and match pages `readEventFile` in `src/api/core/seasonFigures.ts` (kept apart
so that only the pages reading event files load it; an intent read toward a team, event or
match page loads it first and hands it to `readPageFirst`): `getTeamYear` and `getEvent`
call them and so do intent reads, so a
change to a page's first reads goes there and nowhere else (`tests/intentReads.test.mjs`
fails on a fetcher that decides its reads elsewhere). Intent reads go through
`readFreshOrSettled` with the page's own freshness and `{ intent: true }`, so the page then
opens on the memo entry; a page read sharing a failing intent read reads again at once. A
team with no current-season row is followed to its last season (`lastSeasonOf`, shared
with the team page). They leave out what a page does after a failed first read
(`teams/all`, `events/all`, `readNow`). Bounds: one per destination per minute, at most 6
requests in flight by `maxRequests` (`core/paths.ts`), none under save-data or a 2g
connection (only where `navigator.connection` exists), none for the page shown. The
current-season team page's event files come with them (the second stage). A fault other
than a failed network read (a readers' chunk that is not served among them) is reported
once a visit, to the console and through `reportCaughtError` (`guarded` in
`core/intent.ts`). Design:
[intent reads](../docs/superpowers/specs/2026-12-12-intent-reads-design.md).

**Header links and the idle set.** Links to the header's pages (Home, Teams, Events,
Matches, Records) get intent reads too, under the same bounds: `destinationOf` gives them
header destinations, and `pageFiles` in `pageReads.ts` lists each one's first files by the
functions its fetcher reads them with (`homeFile`, `seasonTeamsFile`, `seasonEventsFile`,
`eventsOrderFiles` for the Events order's files of the destination's season, `upcomingFile`, and for Records the current
season's holders file from `recordsSource`, never the server). **The idle set**
(`src/api/core/idleSet.ts`, installed by `_app.tsx` through `src/api/idleSet.ts`) is the
named subset `idleSetPages` of those lists: the Events, Teams, Home and Records pages' first
files of the current season, `team_to_events` only for a reader who follows a team, and the
visit's lookup of the reader's place (kept in session storage, so the Events page has it).
It starts once per visit (session storage `statbotics.idleSet.v1`), after the first page's
content is drawn (`whenContentDrawn`, the page collector's signal, which runs every start
asked for, each with its own bound; the idle set starts only when told `drawn`, never at
its bound, so a page load whose content never drew starts none) and at an idle moment with no page read in flight (`whenQuiet` in
`storage.tsx`), never under save-data or 2g (`savesData`, shared with intent reads). Each
file goes through `headStart` (`store.ts`): nothing is requested for a file the page holds
as current (memo or stored copy) or whose store has not answered within `STORE_SILENT_MS`
(a silent store must not become a download of every file), otherwise `prefetchFile` loads its bytes without parsing
or storing them, at the address the page's read then asks for (`reader.prefetch` uses the
live copy or own address of a fixed-address file). A failed head start shows nothing: the
page that needs the file reads it and shows the status line if that read fails. The page
suite opens every context as a visit whose idle set already ran, except
`tests/pages/idleSet.test.mjs` (`S.open({ idleSet: true })`).

The current-season team page (`src/api/core/teamYear.ts`) reads its season part
`team_years/{year}.part={start}` and then the event files its row's `event_keys` names, with
`team/{n}` and the index read beside them; event files the held season part names are
re-read together with it. A past or trailing season's team page reads one data file,
`team/{n}/{year}` (a season file: fresh while one of its windows is open), which holds
the team too; it reads `team/{n}` (which every team in
`teams/all` has) only when that file cannot be read, to tell "no such season" (not found)
from a file that should exist (the status line) (`readPastTeamYear`), with `readNow`
(the network only: a stored copy of any age must not answer a question about now). A
`team/{n}` that cannot be read is the status line on every team page, never "Team not
found". A listed team whose `team/{n}` holds no season shows its number, name, home and
"Team N has not played a match yet." (`pagesContent/team/neverPlayed.ts`). Every season has a
top-100 file
`team_years/{year}.limit=100.metric=epa`; `prefetchFile` loads a file's bytes into the
browser's cache without parsing them. A prefetch of a season before the trailing one never
asks for the index itself: unless the reader holds a current index, it resolves with the
browser's own copy, so a reload inside the minute sends nothing.

**The season figures file and the team figures parts**
([the season-file design](../docs/superpowers/specs/2026-12-23-season-file-design.md);
the backend's side in [backend/CLAUDE.md](../backend/CLAUDE.md), "Publishing to R2").
Season-wide figures (the season object `year`, normalised EPAs, ranks and percentiles) are
read from two families of files beside the files they complete, and no component changes:

- **Event and match pages** (`readEventFile` in `core/seasonFigures.ts`, which intent
  reads call too) read the event's season figures file `season_figures/{year}` with its event file and
  join them (`joinSeasonFigures` in the import-free `src/api/core/seasonFigures.ts`): the
  file's `year` goes into the event's data, and each team event's `epa.norm` is computed
  from the file's normalised-EPA table by `normEpa`, a copy of the pipeline's
  `norm_epa_from_table` and its rounding `r()` (the same IEEE-754 operations in the same
  order, then `Math.trunc(v + 0.5)`). `tests/seasonFigures.test.mjs` holds `normEpa` to the
  pipeline over every value of the shared vectors `backend/tests/data/norm_epa_vectors.json`
  (written by `backend/scripts/make_norm_epa_vectors.py`); a change to the computation on
  either side writes the vectors again. The join is `ok` only when both reads are; a
  `missing` of either is the status line naming that file's path. The page draws once,
  with both files in hand. **An event file that carries the old fields** (`year` and every
  team event's `epa.norm`: `carriesSeasonFigures`, every file written under `embedded`,
  past seasons' always and live seasons' until ship 3, and every copy a browser stored
  before ship 2) is drawn from its own fields as soon as it is in hand: the same values, from
  the same publish, the file's own data and not a second address. A stored copy of such a
  file reads no season figures file (the companion rule's `carries`), and the one a network
  read asked for in its stage is not waited for. No page reads those fields from any other
  file (`tests/guards.test.mjs`); they leave live seasons' event files at ship 3 (DEPLOY.md
  §1, "The season-file ships"), after which every live season's event page joins.
- **A page joins only matching files** (the design's Choice 3, decided Thu 2026-12-24). A
  live season's season figures file names each event file's digest (`event_digests`: the
  first 12 hex digits of the SHA-256 of its compressed bytes, the end of its versioned key).
  The reader takes the digest of every event file without the old fields (no `year`; a file
  with them is never joined) from its bytes (`digest` on the read's result,
  the reader's `digest` dependency: Web Crypto in `storage.tsx`), wherever it read it, and
  the store keeps it in the record with the copy. `readEventFile` joins only when the season
  figures file names the event file's digest (`matching`); otherwise (two live copies a
  publish apart at the edge, a copy one publish older, a copy an earlier build stored with no
  digest) it reads the index once more at a fresh address and, in one stage after it, the
  current season figures file and, unless that index names the event file in hand by its
  digest, the event file (`store.readCurrent` over `reader.readCurrent`), keeps both and
  makes them the memo's copies, and joins them (its dependencies wired in `api/rejoin.ts`,
  which only the event pages' fetcher and the intent reads' readers import: the team page's
  scripts carry neither the join nor this). A pair that still does not match is the
  status line naming the season figures file: the page never draws values of two publishes.
  Each such read again is the note `season-figures-mismatch` ("Error reports"), counted by
  `make figures-mismatch`. Tests: `tests/seasonFigures.test.mjs` (the rule), `store.test.mjs`
  and `fetchers.test.mjs` (the digest and the read through the index read now),
  `tests/pages/seasonFigures.test.mjs` (the fixture states `figuresBehind` and
  `eventBehind`: version B with one live copy still A's).
- **Its address and freshness follow the event file's.** The season figures file is the
  event file's companion (`companion` on `eventFreshness`; `seasonFiguresFreshness`, kind
  `of`; the rule in `core/seasonFiguresReads.ts`, the store's companion reads in
  `core/companions.ts`, see "Code only some pages
  need"):
  read at its live copy when the event file is (unsettled, or `knownFresh`), through the
  index beside the event's versioned or epoch file when the event file is read through the
  index, and in the probe both ways at once, the first 200 taken. It is judged by its event's
  window (the held event file, else the page's data, else fresh), never by the season's
  windows. **Co-reading**: every network read of an event file, by any page (intent reads
  and the current-season team page's event reads included), reads its season's season
  figures file in the same stage, one shared request, so a stored season figures file is
  never older than a stored event file of its season. A stored event copy drawn with no
  request has its season figures file drawn or read on its own (unless the copy carries the
  old fields), and a settled one's copy is checked in the background on its own: the event
  file's own check does not read it. A click to another event of the season reads the
  season figures file again beside that event file (a read in flight is shared; a memo copy
  is not taken). Its hint is rewritten
  under the event it was read for (`rehint`). The head script's live-year branch of the event
  and match routes asks for its live copy wherever it asks for the event's.
- **The current-season team page** reads its team's team figures part
  `team_figures/{year}.part={start}` (`teamFiguresPartPath` in `core/teamFigures.ts`) once its
  content is drawn and painted (`readTeamFiguresWhenDrawn` in `api/teamFigures.ts`, called by
  an effect of `pagesContent/team/main.tsx` after the draw that shows the current season, the
  read at the paint after it: a click inside a visit too, where the visit's first paint is
  long past), under its season part's windows, so its content
  waits for none of it; the event files it reads bring their season figures file with them,
  not awaited. **The Summary view and the Compare chart** take the current season's row from
  the part, read `SETTLED` as `team/{n}` is there, so the click from the team page to the
  Summary view finds both in memory and asks nothing. A team with a current-season row in
  `team/{n}` and none in the part (one copy older than the other) has the part read once
  more from the network (`readNow`); still absent, the status line.
- The page suite checks each entry path's requests by stage against the earlier build's
  (`tests/pages/seasonFigures.test.mjs`, `tests/pages/teamFigures.test.mjs`), over fixture
  seasons under both values of the backend's `SEASON_WIDE_FIELDS` (`A` and `A.left_out`,
  `stateName` in `tests/pages/makeFixtures.mjs`); the contained page-load measurement
  (`make page-load-contained`, DEPLOY.md §1) times the new build over both file states
  against the earlier build, run by run, both builds' scripts served compressed as the real
  site serves them (the fake site's `compress`; uncompressed, a script's added bytes cost
  the `phone` profile several times what they cost a visitor). A source guard (`tests/guards.test.mjs`) keeps every
  read of an event file behind an entry point that calls `installSeasonFigures` first.
- A page test that types into a select finds it by place, never by its id alone: the
  header holds two search boxes (wide and narrow windows) with the id
  `react-select-team-select-input`, which the Compare chart's select and the line charts'
  share; the Compare chart's All Time tab loads lazily, and until it is drawn the header's
  box is the only visible element with the id.

**Code only some pages need stays out of the shared scripts.** The scripts every page's
HTML names (`pages/_app` with the store, intent reads and the idle set, webpack's runtime,
Next's own) are loaded and run by every page, so code there costs every page: 5 KB of
season-file readers in `_app` made the Events, Records and home pages 10 to 25 ms slower
on the `phone` profile. A reader of files only some pages read lives in modules those
pages' fetchers import, and `_app` reaches it only through a dynamic `import()` when it
needs it (intent reads toward a team, event or match page load `api/intentPageReads.ts`,
`prepareIntentReads` in `storage.tsx`). That chunk is loaded ahead on every page, once its
content is drawn and the browser is idle with no page read in flight (`intent.prepare`,
wired in `intentReads.ts`): loaded only at the intent read, a click from the Teams page to a
team page was 120 ms slower on the `phone` profile (the chunk's request before the reads).
The store keeps only hooks for such readers: an event file's companion reads
(`core/companions.ts`, with the rule in `core/seasonFiguresReads.ts`) are installed into the
store (`installCompanions`) by the fetchers that read event files (`installSeasonFigures` in
`getEvent` and `getTeamYear`), and a read of a file with a companion before that throws.
Keep each reader as narrow as its readers: the event and match pages' join and
`normEpa` (`core/seasonFigures.ts`) are not in the team page's or Compare's scripts, and
the team figures reads (`api/teamFigures.ts`) are imported only by the team page, the
Summary view and the Compare chart, not by `team.tsx`, which the Compare page's line
chart imports. Next prefetches the scripts of the pages a page links to (the header's on
every page) and loads them while the page loads, so code in another page's chunk is paid
too: with the season figures module copied into the event, team and Compare chunks, the
match page's reload inside the minute was 30 to 40 ms slower on the `phone` profile.
A module the Teams page's list fetcher (`teams.tsx`) imports must not import `team.tsx`.
`tests/pages/sharedScripts.test.mjs` holds the export's shared scripts to the bytes of a
recorded build (`tests/pages/sharedScripts.json`) within a stated allowance, and the
family names `season_figures` and `team_figures` to their count there (the path grammar
only). A change that adds shared code on purpose fails it, and records the new figures
there in the same commit.

The reader keeps the index in memory for 60 seconds. All files are JSON compressed with
zlib (pako-compatible), stored as `application/octet-stream` with no `Content-Encoding`;
the browser inflates them.

The modules under `src/api/core/`, `src/dates/` and `src/utils/safeStorage.ts` are
import-free (type-only imports aside), erasable TypeScript so `node --test` loads them
directly; their dependencies come in as arguments.

A `.ts` module that a test loads with `node --test` may import other modules only as
types (`import type`, erased) or by their full `.ts` path (`import { x } from "./y.ts"`);
Node does not resolve extensionless paths or `.tsx`. `src/package.json` declares
`"type": "module"` so Node loads these files as ES modules without the
`MODULE_TYPELESS_PACKAGE_JSON` warning; it has no effect on the Next build (there are no
`.js` files under `src/`; keep it that way, or the build would treat them as strict ES
modules).

## Static export and hosting

The site is a static export: `yarn export` (`NODE_ENV=production next build`, then
`scripts/postexport.mjs`) writes `out/`, hosted at Cloudflare as an assets-only Worker
(`wrangler.toml`). Rules for every page:

- No `getServerSideProps`, `getStaticProps`, `getStaticPaths`, API routes, middleware or
  `next/headers`. Dynamic pages read `router.query` on the client after `router.isReady`.
- `next.config.js` has no `redirects`, `rewrites` or `headers`: they live in
  `public/_redirects` and `public/_headers`.
- Each dynamic page kind is one HTML file. A rewrite whose target holds square brackets
  answers 307 at Cloudflare, so `postexport.mjs` copies `event/[event_id].html` and the
  like to `out/_shell/…` and `public/_redirects` rewrites to those copies. A new dynamic
  page needs an entry in both. `records/[board]` is one HTML file (shell
  `_shell/records-board`).
- The export fails under `NODE_ENV=development` ("invariant expected app router to be
  mounted"); the script sets production.

The mirror's site ships only through `make ship`
([DEPLOY.md](../docs/superpowers/rig/deploy/DEPLOY.md) §1 and §10), which runs the
export and uploads `out/` to the Worker `statbotics-site`; never `wrangler deploy`
by hand. There is no server for the site: no `start` script, no `Dockerfile`.

## Environment

- The export refuses to build, naming each missing or invalid one, without its six build
  settings (`next.config.js`): `PROD` (`True` or `False`), `BACKEND_URL`, `BUCKET_URL`,
  `RELEASE_COMMIT` (40 hex), `SENTRY_DSN` (the pages project's address) and
  `SENTRY_REPORT_SHARE` (0 to 1). `make ship` gives all six; `src/constants.tsx` exports
  them with no default. Outside the export (`yarn dev`, lint) `next.config.js` gives local
  values: the real data address, the server at `127.0.0.1:8000`, no error reports.
- `BUCKET_URL` is the prepared files' address. `BACKEND_URL` is the mirror's server, used
  only by the two exceptions and the API reference page.
- Every page's footer ends with `Release` and the commit's first 12 characters, and its
  HTML carries `<meta name="statbotics-release">` with the whole commit.
- The repository's address is `REPO_URL` in `src/constants.tsx`, used by the source and
  issues links.

Note: uses `127.0.0.1` instead of `localhost` in dev due to a Node.js `undici` bug.

## Season Prep

Steps 1, 2 and 4 are the pre-kickoff rollover (placeholder RP keys
`rp_1..rp_3` until the game is known); the rest wait for the game.

1. Update `CURR_YEAR` in `src/constants.tsx` (there is no `CURR_WEEK`)
2. Add the new year to `RP_KEYS` and `RP_NAMES` in `src/constants.tsx`
3. Add the new year to `BREAKDOWN_YEARS` once breakdown parsing is implemented in the backend
4. Add `{ value: "N", label: "N" }` to the **top** of `yearOptions` in `src/components/filterConstants.tsx` — this list is hardcoded and must be updated manually each season
5. Add a `configs[N]` entry to `src/components/Table/BreakdownTable.tsx` with game-specific score field names and layout structure
6. Add a year-specific case to `getRandomTiebreaker()` in `src/pagesContent/event/[event_id]/worker.ts` — set a cold-start range based on preseason match data (e.g. `BASE + Math.round(Math.random() * RANGE)`). The tiebreaker value is year-specific; check `clean_breakdown_{year}()` in `backend/src/tba/breakdown.py` to confirm what it represents.
7. Make the new season's location table (the NorCal and SoCal split and event places): `backend/scripts/make_location_tables.py YEAR`, described in [backend/CLAUDE.md](../backend/CLAUDE.md).
8. Review the help text in `src/help/panels.ts` against the new season: the RP names, the Breakdown panel's season section, the update rates, the foul allowance and the examples. The text describes how the site computes things; a change to the colors, the EPA update or the projection must change the panel that explains it.
