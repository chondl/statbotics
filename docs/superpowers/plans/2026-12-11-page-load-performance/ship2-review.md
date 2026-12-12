# Ship 2 review: the frontend of the page-load performance build

Adversarial review of `origin/cph-staging...build/page-load-2` (76 files), read against the
[plan](../2026-12-11-page-load-performance-plan.md), the
[interface contract](../2026-12-11-page-load-performance-interfaces.md) and section 2.1 of
the [spec](../../research/2026-12-11-page-load-performance/page-load-performance.md).
Written Fri 12-11 17:15 PT. Only defects verified in the code are listed, most serious
first. Paths are under `frontend/src/`.

**Result: one defect to settle before Ship 2 (defect 1), five that can follow, and one
precondition that production does not yet meet.** Both suites pass: `make test-frontend`
(4 s) and `make test-pages` (30 tests, 57 s of tests, 82 s with the export).

## Precondition: production does not hold the new files yet

Read from the data address on Fri 12-11 at 17:05 PT (GET only), index cycle
Fri 12-11 11:00 PT:

- `live/team_years/2027.limit=100.metric=epa.bin`, `live/team_years/2027.part=0.bin` and
  `live/team_years/2027.part=10000.bin` answer 404, and the index names no
  `team_years/2027.part=…` file. With this build live, every current-season team page
  would show the status line.
- `hist/{epoch}/team_years/{Y}.limit=100.metric=epa.bin` answers 404 for 2025, 2024, 2019,
  2010 and 2002, and the index names no `team_years/2026.limit=100.metric=epa`. The default
  Teams view of every season but 2027 would show the status line.
- `icon_sheets/{year}/{start}.bin` answers 404 for 2027, 2026, 2024, 2010 and 2002: every
  icon would be a placeholder tile.
- `home/listing` and `home/live` hold no `unsettled` field (the page then treats them as
  fresh, the safe side).

The build has no fallback for any of these, by the tenet. The data address sends
`max-age=14400` on its 404 answers, and the past-season files and the sheet indexes are
read without `cache: "no-cache"`, so a browser that meets one of these 404s keeps it for
4 hours. Ship 2 must wait for the rebuild to finish and for `make check-prepared` to exit
0, as the plan's Change-over says.

## Defects

### 1. A settled copy last checked before its event settled is drawn as final

**Must fix before Ship 2, or the owner accepts it explicitly.**

`api/core/store.ts` lines 197 to 203 (`load`), and the same judgement in `memoValid`,
lines 222 to 228.

A stored copy is settled when now lies outside its windows, and a settled copy is drawn at
once whatever its age. The code does not look at when the copy was last checked. A copy
last checked while its event was still unsettled, or before the event began, holds data
that changed afterwards, and it is drawn with no request once the window has closed. The
background check then writes the store, and the page stays wrong until the next load.

Scenario, run against the real modules: a visitor opens `/event/2027aaa` on Saturday
during qualification matches and returns the following Thursday, after the window has
closed. The page draws Saturday's file: no playoff matches, Saturday's ratings, zero
requests before content drawn. A link to the final, `/match/2027aaa_f1m1`, answers "not
found" on that load, because `matchFromEvent` does not find the match in the stored file.
The current-season team page has the same fault per event: its test fixture already
notes that a settled event's stored copy is drawn there. The season-wide files (top-100
file, season parts, home files) behave the same between two windows.

This follows the letter of the contract's section 2.3 and of the spec's change 5 ("draws
from the store at once, whatever the copy's age"), so it is the owner's call. The wording
reads as written for copies taken after the data settled; nothing in the plan shows this
case was considered.

Smallest fix: in `load` and `memoValid`, treat a settled copy as usable at once only when
its `checkedAt` is at or after the end of the latest window that closed before now.
Otherwise handle it as an expired fresh copy: wait for the network and draw once. Files
with no windows are untouched, each file pays one waiting load after its window closes,
and no page redraws.

### 2. The background check of a settled copy repeats the file's whole script cost

**Can follow.**

`api/core/store.ts` lines 186 to 189 (`checkLater`); `api/storage.tsx` lines 61 to 67
(`afterIdle`).

Every load of a settled page whose copy is older than a minute reads the file again,
inflates it, parses it, and then runs `JSON.stringify` on the stored copy and on the new
one to compare them. The comparison only decides `fetchedAt`, which no code reads
(`peekStored` returns it, its two callers use `.data`). For the full season file
(`team_years/2026`: 637 KB compressed, 3.8 MB of JSON) that is 23 ms to inflate, 11 ms to
parse and 24 ms for the comparison on a desktop-class machine in node, several times that
on a phone, in one task. Where `requestIdleCallback` does not exist (`afterIdle` then
uses `setTimeout(0)`), the task runs directly after the draw.

It happens on the Teams page after any action or on a non-default address, and on every
settled event, match and team page at the size of their files. The default Teams view is
not affected.

Smallest fix: delete the comparison and write `fetchedAt: at`. Further: keep the resolved
address in the record and skip the read when the index resolves the path to the same
address.

### 3. An early read that the page does not take stays usable for the whole visit

**Can follow.**

`api/earlyReads.ts` lines 57 to 68 (`takeEarly`); `api/storage.tsx` lines 32 to 34
(`send`).

`takeEarly` hands over an entry of `window.__statboticsEarly` whatever its age. The head
script decides from hints and the page from the store, so an entry is left behind when
the two disagree: localStorage cleared or not writable while the store holds a current
copy, or an address the head script reads and the page does not (`/match/2027aaa`,
`/event/2027CASF`, `/team/0254`). The next request of that address with
`cache: "no-cache"` in the same visit, for example the index on an in-site move ten
minutes later, receives the answer from the HTML's load. A fresh page then resolves
through an old index, draws old data and records it as checked now.

Smallest fix: `send` ignores, and deletes, the early reads once the page's first idle
moment has passed, or the head script stores its `Date.now()` beside them and `send`
drops them after a few seconds.

### 4. A home file whose read fails is read again from the browser's own cache

**Can follow.**

`api/core/store.ts` lines 168 to 169 (`network`).

For every fixed address, a live read that does not answer 200 goes on to `reader.read`.
For `home/listing` and `home/live` that is the same address read without
`cache: "no-cache"` (after a wait for the index). The data address sends
`max-age=14400`, so the browser answers from its own copy, and the store records it as
checked now. Verified with a 503 on the first read: the result is `ok` and `checkedAt` is
now. A fresh home page then counts an old copy as current for a minute and does not ask
again; the intended path (serve the stored copy, ask again on the next read) is skipped.

Smallest fix: in `network`, go on to `reader.read` only when the path is not a fixed path
(`isFixedPath`).

### 5. Bubble chart icons need `OffscreenCanvas`, and decoded sheets are never released

**Can follow.**

`api/icons.ts` line 45 (`crop`); `components/teamIconLookup.ts`, `bitmapOf` in
`makeIconImages`.

- `new OffscreenCanvas` throws where the browser has none (Safari before 16.4). The error
  is caught and the team gets no icon, so on those phones both bubble charts draw no
  icons at all, where the data-URI icons worked. Smallest fix: fall back to a
  `document.createElement("canvas")` and `toBlob`.
- Each sheet's decoded bitmap is kept in `sheets` for the visit and never closed: up to 11
  per season, about 1.7 MB each by the plan's figure, and more with every season opened
  on the Bubble Chart tab. The crops are object addresses that are never revoked either,
  but they are made once per team. Smallest fix: close a sheet's bitmap and drop its entry
  when no crop of it is pending; the browser's cache holds the image for a later crop.

### 6. An icon whose sheet image fails to load leaves an invisible square

**Can follow.**

`components/TeamIcon.tsx`, `TeamIcon`.

Once the sheet index names a cell for a team whose icon is not white, the tile colour is
none and the inner border is removed. If the sheet image then fails to load (offline, or
a sheet deleted while a day-old index still names it past the 48 hours), the square is
transparent: neither icon nor placeholder. The data-URI icons could not fail this way.
Smallest fix: keep the placeholder tile as the background colour under every icon that is
not white.

## Not verified here

- `components/Table/InsightsTable.tsx` line 35 revokes the CSV's object address 0 ms
  after the click. Chromium downloads the file (the page suite's browser); Safari is known
  to need the address for longer, and no Safari was available. A delay of some seconds
  costs nothing.
- Icon sheet sizes and cell placement against real sheets: no sheet exists at the data
  address yet. The index arithmetic (`iconCell`, `cellStyle`, `cropRect`) matches the
  contract's section 5.

## Looked at and found sound

- **The read function.** A fresh copy past its minute is never drawn while the data
  address answers. Live copies, the index and the home files are read with
  `cache: "no-cache"`. A kept 404 of a probe goes on through the index (the page suite's
  "a 404 kept from before an event started" shows it in a real browser). A failed request
  ends in the stored copy or the status line, never a hang of the code's own making. The
  store unavailable or full costs requests only. Two tabs share nothing but the store.
  Stored `v6_` entries are never read by this build.
- **The head script.** Every value it puts in an address is a number or matches
  `[a-z0-9]+`, the whole script runs inside `try`, the export's script is under the
  1,200-byte cap in all six HTML files, and the site sends no content security policy
  that would block an inline script.
- **The team page chain.** A team with no row is `not_found` and the page moves to the
  last active season as before. A team that does not exist shows "not found". The
  trailing season and past seasons read `team/{n}/{year}` as before. The page built from
  the season part is the same code as before.
- **First view.** The season dictionary lives in `SiteLayout`, which each page mounts
  anew, so the Teams page reads again on every visit. Tabs named by the hash, back and
  forward, a filtered address, sort, search, paging past 100 and the CSV all end in the
  full season.
- **The home page's 60-second refresh** is kept: the first read goes through the read
  function, every later one asks the data address.
- **Tests.** No test waits on a production timer; the page suite's real waits are 300 ms
  and 50 ms beside real processes. Chromium resolves no host name but 127.0.0.1. The
  `fetch` guard gained one entry, `api/earlyReads.ts`, which names `fetch` only inside the
  head script's text. The request-count table equals the plan's.
