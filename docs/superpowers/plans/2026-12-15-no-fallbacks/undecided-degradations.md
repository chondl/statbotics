# Undecided degradations

Sites found during the no-fallbacks build that keep on in a reduced way when something is
missing or failing, and that neither the audit nor the design decided. Each was in the code
before this build. The failing ship leaves every one of them working exactly as it does in
production today; none is a designed degradation until the owner decides. The nine sites in
`frontend/src/api` are on the allowed-fallbacks list
(`backend/tests/data/allowed_fallbacks.json`) as `unfixed`, with a one-line `condition` and
an `awaiting` that names the item's section of this document
(`docs/superpowers/plans/2026-12-15-no-fallbacks/undecided-degradations.md#1-a-prefetch-that-fails-on-the-network`
and so on), which the Python guard checks against its headings; the other six are not shapes the fallback guards flag,
so they are on no list and are recorded only here.

For each item there are two options:

- **Keep**: the site becomes a designed degradation. Its entry turns `kept`, which needs a
  test that reaches the failure and a section of the design document that decides it.
- **Fix**: the failure stops the work (the cycle, the script, the read) and stays visible:
  the failure record and Sentry on the server, a non-zero exit in a script, or the page's
  status line and an error report on a page.

The cost of each option is given for the site. Where the facts favour one option, the item
says so; otherwise both are open.

The items in short:

| Item | Where | What a person loses when it fails, today |
|---|---|---|
| [1](#1-a-prefetch-that-fails-on-the-network) | page, prefetch of a file | nothing; the later read asks again |
| [2](#2-the-index-unreadable-during-a-background-check) | page, background check of a stored copy | nothing; one extra file read |
| [3](#3-old-store-entries-that-cannot-be-deleted) | page, deleting old `v6_` entries | nothing on the page |
| [4](#4-the-browsers-store-cannot-be-read) | page, reading the browser's store | the instant draw, and the stored copy when the data address also fails |
| [5](#5-the-browsers-store-refuses-a-write) | page, writing the browser's store (two sites) | the stored copy on the next visit |
| [6](#6-localstorage-full-or-blocked-when-a-hint-is-written) | page, writing a hint | a slower next load |
| [7](#7-a-prefetch-that-fails-before-it-reaches-the-network) | page, prefetch through the store | nothing; the later read asks again |
| [8](#8-localstorage-blocked-by-the-browser) | page, reaching localStorage at all | slower loads |
| [9](#9-the-previous-seasons-icon-files-absent) | server, team icons | a team's icon |
| [10](#10-a-readable-tba-answer-outside-any-run) | server, TBA reads in a script | nothing |
| [11](#11-an-evidence-set-without-the-tba-team-list) | location tables builder | nothing today |
| [12](#12-an-r2-build-archive-without-buildsjson) | ship, build archive | earlier builds' site files |
| [13](#13-the-trailing-seasons-files-read-as-settled) | page, freshness of the trailing season | up-to-date trailing-season lists and team pages |
| [14](#14-a-failing-health-check-outside-any-run) | server, health checks | nothing in production |

## The nine page sites on the allowed-fallbacks list

All nine are in the page's data layer, around the browser's own storage (IndexedDB for
stored copies, localStorage for hints) and the prefetch of files. A prepared file that
cannot be read never reaches any of them as "carry on with nothing": the read itself still
ends in data, the not-updated line or the status line. What each one hides is a failure of
the visitor's browser, or of a speed-only extra request.

Fixing any of them by raising would turn a browser quirk (private browsing, a full disk, a
blocked store) into a broken page: the error escapes the read and the page shows the status
line or nothing at all, for data that could be read. Reporting them to Sentry without
raising is a third shape, between the two options; it would spend the pages' report
allowance (5 per page load, one per distinct error per browser per day) on conditions the
mirror cannot fix.

### 1. A prefetch that fails on the network

- **Site:** `frontend/src/api/core/reader.ts`, `makeReader.prefetch`, `} catch (e) {`.
- **Today:** the page asks for a file's bytes ahead of need (so the browser's cache holds
  them); when that request fails, nothing happens.
- **When it fails, a visitor sees:** nothing; the later read of the same file asks again
  and ends in data or the status line.
- **Keep:** a test that a failed prefetch leaves the later read unchanged.
- **Fix:** the prefetch's failure would surface as an error from a request the page did
  not need yet; the later read already reports a real failure through its status line.

### 2. The index unreadable during a background check

- **Site:** `frontend/src/api/core/reader.ts`, `makeReader.resolve`,
  `return resolveUrl(path).catch(() => null);`.
- **Today:** after a settled stored copy is drawn, a background check asks the index
  whether the copy's address is still current. When the index cannot be read, the answer
  is "unknown" and the check reads the file itself.
- **When it fails, a visitor sees:** nothing different; the page already shows the copy,
  and the check costs one more file read.
- **Keep:** a test that an unreadable index during the check leads to the file read.
- **Fix:** the check would stop; the stored copy and its hint would not be refreshed for
  the next visit.

### 3. Old store entries that cannot be deleted

- **Site:** `frontend/src/api/core/store.ts`, `makeStore.cleanOldOnce`, `} catch (e) {`.
- **Today:** at the first idle moment of a visit the page deletes every stored copy of the
  previous store version (`v6_` keys); when the browser's store refuses, they stay until a
  later visit.
- **When it fails, a visitor sees:** nothing; the old entries are never read. This code
  goes at the one-address ship (F8.2 removes the `v6_` handling).
- **Keep or fix:** either costs little, and the site is removed one ship later.

### 4. The browser's store cannot be read

- **Site:** `frontend/src/api/core/store.ts`, `makeStore.getRecord`, `} catch (e) {`.
- **Today:** when IndexedDB throws on a read (blocked, corrupt, private browsing in some
  browsers), the page reads the network as if nothing were stored.
- **When it fails, a visitor sees:** the page drawn after its network read instead of at
  once; and when the data address also cannot be read, the status line ("Could not load
  this page's data") instead of the stored copy with the not-updated line, because the
  copy could not be read.
- **Keep:** a test that a store which throws on read leaves the network read and its
  result as they would be with an empty store.
- **Fix:** a store that cannot be read would fail every read of the page, although the
  data address answers.

### 5. The browser's store refuses a write

- **Sites (two):** `frontend/src/api/core/store.ts`, `makeStore.keep`: `} catch (e) {`
  (the store throws at once) and
  `Promise.resolve(write).catch((e) => log("Error setting", e));` (the store refuses
  later; a console line).
- **Today:** the data just read reaches the page; only its copy for later visits is lost.
- **When it fails, a visitor sees:** nothing on this visit. On the next visit that file
  has no stored copy: no instant draw, and no copy to show with the not-updated line if
  the data address fails then.
- **Keep:** a test that a refused write leaves the page's result unchanged.
- **Fix:** a full disk or a blocked store would fail reads whose data has already arrived.

### 6. localStorage full or blocked when a hint is written

- **Site:** `frontend/src/api/core/store.ts`, `makeStore.writeHint`, `} catch (e) {`.
- **Today:** the hint (until when the stored copy needs no request) is not written.
- **When it fails, a visitor sees:** on the next load the head script does not start that
  file's early read, so the page is drawn somewhat later. The read itself never trusts
  the hint alone.
- **Keep:** a test that a throwing localStorage leaves the read's result unchanged.
- **Fix:** a full localStorage would fail reads whose data has already arrived.

### 7. A prefetch that fails before it reaches the network

- **Site:** `frontend/src/api/core/store.ts`, `makeStore.prefetchFile`,
  `return deps.reader.prefetch(path).catch(() => undefined);`.
- **Today:** any failure of a prefetch (the index or the file cannot be read) is dropped.
- **When it fails, a visitor sees:** nothing; as item 1, the later read asks again.
- **Keep or fix:** as item 1.

### 8. localStorage blocked by the browser

- **Site:** `frontend/src/api/storage.tsx`, `localStorageOrNull`, `} catch (e) {`.
- **Today:** some browsers throw on the mere access of `window.localStorage` when the
  visitor blocks site data; the page then reads and writes no hints.
- **When it fails, a visitor sees:** no early reads, so pages are drawn later; nothing is
  missing.
- **Keep:** a test with an access that throws.
- **Fix:** the page would fail for every visitor who blocks site data, though its data can
  be read.

## Six sites the guards do not flag

### 9. The previous season's icon files absent

- **Site:** `backend/src/data/avatars.py`, `update_icons`, `earlier = earlier or {}`.
- **Today:** a team without an avatar this season takes its latest earlier season's icon,
  read from the previous season's icon files in R2. When the previous season has no icon
  files at all, the code goes on with none: those teams get no icon. A season holding only
  some of its files is already an error (`read-failed`, and the icon update fails).
- **When it fails, a visitor sees:** a team that had an icon last season shows none.
- **Facts:** for 2022 the previous season (2021) is expected to have no icon files, so for
  2022 alone the empty value is correct. For every later season the previous season's files
  are written by the same daily job, so their absence means they were lost or never written.
- **Keep:** a test, and the design records that a missing previous season is not an error.
- **Fix:** an absent previous season fails the icon update (`read-failed`, naming the first
  missing file) for every season after 2022, and 2022 is handled by name. Cost: a season
  whose previous icons are lost stops getting icon updates until they are rewritten
  (`make run-job SOURCE=job-icon-update` for that season, or a reprocess).

### 10. A readable TBA answer outside any run

- **Site:** `backend/src/tba/main.py`, `open_run` (with `clear_unreadable`).
- **Today:** a readable answer for an event clears that event's `tba-unreadable` failure in
  the run in progress. Outside any run (a script such as the location tables builder or the
  offseason isolation check) there is nothing to clear, so nothing is done. The seeing
  ship's review replaced the earlier catch of `RuntimeError` by asking `failures.in_run()`;
  the behaviour is the same.
- **When it fails, a visitor sees:** nothing; every production entry point runs inside a
  run.
- **Keep:** the design records that scripts outside a run record nothing.
- **Fix:** a TBA read outside a run raises; every script that reads TBA must run inside a
  run of its own, and each would need a source in `src/failures/sources.json`.

### 11. An evidence set without the TBA team list

- **Site:** `backend/scripts/make_location_tables.py`, `read_evidence` and `build_table`
  (`TBA_TEAMS_FILE`).
- **Today:** a remake from recorded evidence (`--from-evidence`, and the tests that check
  the committed tables) reads `tba-teams.json` only when it exists. A set recorded before
  the builder read TBA's California team list is remade placing FIRST's teams only, as the
  builder that recorded it did.
- **When it fails, a visitor sees:** nothing today: both evidence sets in the repository
  (2026 and 2027) hold `tba-teams.json`, and every fetch writes it.
- **Keep:** older evidence sets stay remakeable as they were made.
- **Fix:** a set without the file fails the remake, naming it; an old set is then remade
  with `--live`. No set in the repository is affected.

### 12. An R2 build archive without `builds.json`

- **Site:** `docs/superpowers/rig/deploy/site_static.py`, the R2 archive's `read_builds`
  (`return [] if data is None else json.loads(data)`). The Google archive reads an absent
  `builds.json` the same way.
- **Today:** an archive with no `builds.json` reads as an archive with no builds. That is
  right for the first build ever. From the failing ship on, `SITE_ARCHIVE` is
  `r2://statbotics-private/site-builds`, which `make archive-copy` filled before the seeing
  ship.
- **When it fails, a visitor sees:** if the R2 archive lost its `builds.json`, the next
  `make ship` would stage the new build alone, carrying no earlier build's files into the
  site, and `shipped` would then drop the earlier builds' files from the archive. A visitor
  with a page of an earlier build open, whose code asks for a file of that build, would get
  a failed load on the next navigation. The ship check reads the previous build from the
  same file and would see none.
- **Keep:** the design records that an empty archive is a first build.
- **Fix:** an archive holding files but no `builds.json` is an error that stops the ship
  before the roll; a true first build is named by a flag. Cost: one more flag for a case
  that happens once.

### 13. The trailing season's files read as settled

- **Sites:** `frontend/src/api/teams.tsx` (`year === CURR_YEAR ? OWN_WINDOWS : SETTLED`),
  `frontend/src/api/core/pageReads.ts` (the trailing season's team page reads
  `team/{n}/{year}` as settled), and the same rule in `frontend/src/api/core/store.ts` for
  Noteworthy.
- **Today:** the fresh-or-settled rule reads windows only for the current season's
  season-wide files. While the trailing window is open (until Dec 28 00:00
  America/Los_Angeles), the trailing season's team list, top-100 file and team pages are
  read as settled, although their offseason events still change. The trailing season's
  event files are read by their own dates and are fresh.
- **When it fails, a visitor sees:** a trailing-season team list or team page drawn at once
  from the browser's stored copy, as old as that visitor's last visit; the background
  check refreshes the stored copy for the next load, never the page shown. A first visit,
  or a visitor without a stored copy, sees current data.
- **Facts:** the backend already writes windows into the live seasons' season-wide files
  (F6.3, `test_rollover_rehearsal.py` "the live seasons' season-wide files carry their
  windows"), so the data for a fix exists. The window closes Mon 12-28 this year and the
  condition returns each November to December.
- **Keep:** the design records that the trailing season's season-wide files are settled.
- **Fix:** the pages read windows for every live season, as the backend writes them, and a
  live season's file without them is missing data like the current season's. Cost: the
  rule's tests and the early-read table gain the trailing season.

### 14. A failing health check outside any run

- **Site:** `backend/src/data/invariants.py`, `run_invariants`
  (`if failing and failures.in_run():`).
- **Today:** a failing health check prints `HEALTH FAIL …` and, inside a run, records
  `health-check-failed` with the season. Outside any run it only prints. Every production
  entry point runs inside a run (the cycles, the jobs, the sweep, `reset_all_years` through
  `_held_run`, the reprocess job), and `scripts/check_health.py`
  (`make health-check-live`) exits 1 when a check fails. What remains outside a run is a
  direct call of a cycle function, from a test or an ad hoc script.
- **When it fails, a visitor sees:** nothing; no production path reaches the print-only
  branch.
- **Keep:** the design records that a direct call outside a run is its own record.
- **Fix:** `run_invariants` raises outside a run; tests that drive cycle functions directly
  must open a run. Cost: test changes only.
