# Page load performance: build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the ten page-load changes the owner decided on Fri 2026-12-11, so that the
focus pages draw from the store or from one early request, within the owner's three
requirements.

**Architecture:** The backend adds live copies (fixed-address copies of the unsettled
events, the current season's 11 season parts and its top-100 file, kept by a copy record),
season windows, past-season top-100 files and icon sheets. The frontend reads through one
fresh-or-settled read function, starts its first data requests from a script in the HTML's
head, renders only the visible tab, and draws icons from sheets with CSS. Hosting keeps the
HTML 4 hours and carries earlier builds' script files forward.

**Tech Stack:** Python 3.11 backend (pipeline, Google's storage, Cloudflare R2 via boto3,
Pillow); Next.js 13 static export, TypeScript, React 18, `idb-keyval`, `pako`; Cloudflare
assets-only Worker; `node:test`, pytest, `unittest`, Playwright (Chromium) for the new page
suite.

**Spec:** [page-load-performance.md](../research/2026-12-11-page-load-performance/page-load-performance.md)
(section 2.1 is the spec; sections 2.2 to 2.4 and 3 its context), with its
[details](../research/2026-12-11-page-load-performance/page-load-performance-details.md).
Every name, address and shape that crosses between units is fixed in the
[interface contract](2026-12-11-page-load-performance-interfaces.md), whose terms (its
section 1) this plan uses.

## Global constraints

- **Pages read only static files served by Cloudflare; no Worker runs on a page's
  request** (the tenet, [CLAUDE.md](../../../CLAUDE.md)). No page asks the mirror's server
  for data; a missing file is a defect that shows the status line. The two filtered-tab
  exceptions stay the only ones.
- **Cost to serve a request is, to a first approximation, bandwidth only.**
- **Script and rendering work on a slow phone is kept small**: nothing expensive on the main
  thread before content drawn, and no whole-season work before the visitor asks for it.
- **Out of scope** (owner's decision): the first view written into the HTML at publish time,
  any render-time rework or React replacement, finer icon slicing, per-view icon sheets,
  any change to Cloudflare zone settings.
- **Lifetimes:** a fresh page's data is current for 60 s in the store and in memory; live
  copies and the index carry `max-age=60` at the edge; the HTML `max-age=14400`.
- **Unsettled:** from an event's start until 48 hours after it concludes (interface 2.1).
- **No numbers change after a page appears.** The home page's existing 60-second refresh of
  live matches stays as built: it is product behaviour, not a stored copy redrawn (see "To
  tell the owner after the build").
- **Older builds keep working:** every file and field they read keeps being written
  (interface 3.2); fields are only added.
- **`make ship` is the only deploy**; units never ship, rebuild data, run `gcloud`,
  `wrangler` or anything that reaches production or Cloudflare.
- **Tests are fast and contained:** no test waits on a production timer; time is a clock the
  test sets; nothing reaches outside the container; a passing run prints little more than
  its count and time.
- Documents and comments: plain words, one name per thing (interface section 1), no
  personal details (the repository is public).

## Review focus

The five inputs no unit's main tests exercise that are most likely to bite a visitor, each
pinned by a test in the owning unit's tasks:

1. **An event that has just become unsettled whose live copy is not there yet, or hidden
   by a cached 404**: the probe continues through the index and draws, no status line.
   U2, `store.test.mjs` "a probe that gets 404 continues through the index with no added
   stage".
2. **localStorage unavailable, full or cleared while the store holds copies, or a hint
   present with no stored copy**: the page still draws correct data; at worst one extra
   request. U2, `store.test.mjs` "a hint without a stored copy reads the network" and
   "no localStorage".
3. **An event file with a missing or malformed date**: treated as fresh (a request), never
   as settled. U2 `freshness.test.mjs` "malformed dates are fresh"; U1 `test_freshness.py`
   "an event without valid dates is left out of the season windows, with a warning".
4. **A team with no row in its season part, or a number in the last range (10500)**: "no
   entry for this season", and the page moves to the team's last active season as today;
   team 10500 reads part 10000. U2, `store.test.mjs` "team page: an absent row is
   not_found" and "team 10500 reads season part 10000".
5. **An early read that fails (offline, or the request rejected)**: the page does not hang
   and serves its stored copy of any age, as today. U2, `store.test.mjs` "a rejected early
   read serves the stored copy".

## Decisions the spec did not make

Each is final for the build. Rows marked **ruled** were ruled by the coordinator under the
owner's stated requirements, with the figures given.

| # | Decision | Reason |
|---|---|---|
| D1 | **Ruled.** The live set is exactly: the unsettled events of the live years, the current season's 11 season parts and its top-100 file (besides the files already at fixed addresses). `team/{n}` stays versioned behind the index. Settled events of a live year stay versioned behind the index. | Requirement 2. Worst case per refresh: one copy per changed live-set file (at most the unsettled events, tens in a busy week, plus 12), one delete per event that settled, one record write; against up to about 3,800 more if `team/{n}` were copied, since it holds the season's ranks. Cost: the current-season team page's cold load is about 600 to 650 ms instead of 510 to 570 (details, 2.2). |
| D2 | A copy record (`live/_record.bin`) holds what each live copy contains; the sync copies only differences, deletes copies that left the live set, and runs after each `manifest.bin` write and at the start of every gate call (interface 3.3). | A new process, a ship or a reprocess job copies nothing already current; a failed copy is repeated within one five-minute tick; no copy outlives its event's settling. |
| D3 | Live copies and the copy record exist only in R2. | Older builds never read them (as with team part files). |
| D4 | Unsettled window = start date 00:00 UTC − 14 h to end date 00:00 UTC + 84 h. | The gate's own widening for every time zone, plus the owner's 48 h. |
| D5 | Season-wide freshness comes from `unsettled` windows inside the season-wide files, a pure function of event dates. | No extra request; a file's bytes change only when the season's events change. |
| D6 | **Ruled.** The caller states `team/{n}`'s freshness: on the current-season team page, the season part's windows (none known: fresh); on every other page (past and trailing season team pages, Compare), settled. Team files gain no field. | A past-season team page makes no request before content drawn within 4 hours (2.2). A field in team files would rewrite every one of the 4,726 team files whenever an event is added. |
| D7 | The head script decides from localStorage hints, not from IndexedDB. | Synchronous and tiny; both ways the two can disagree cost at most one request. |
| D8 | On pages read through the index, the head script requests `manifest.bin` early. | Section 2.2's cold figures for settled pages assume it. |
| D9 | A settled copy's background check runs at most once per 60 s per file, after the page's second idle moment, and writes the store and hint only. It uses the record the load read; a copy read through the index whose address the index still gives is neither read nor written; otherwise the file is read once, with no comparison of the two copies. | Bounds cost; the page never redraws. On the main thread an unchanged file costs nothing beyond the index the page already holds; a changed one costs one inflate, one parse and one store write. |
| D10 | The store write is no longer awaited before the data reaches the page. | Removes 2 to 18 ms (6.12); a failed write only costs a later request. |
| D11 | After the minute, the team page re-checks the event files it holds together with its season part, then reads any event the new row adds. | One round (145 to 175 ms) instead of two in the common case; section 2.2 left it open. |
| D12 | Season part rows carry `event_keys`, and each part an `event_windows` map of those events' windows (about 1.2 KB compressed per part, 3%, on Sat 12-12's data); `team_to_events` is written only for older builds. | Change 9; the windows let the current-season team page read every event by one request with no probe. |
| D13 | **Ruled.** The top-100 file is the first view only for the default Teams view; any other address waits for the full season and draws once. On the default view the full season's bytes may be fetched after content drawn (`prefetchFile`), but nothing inflates or parses them until an action needs them: sort, search, filter, paging past the 100 rows, opening the Breakdown, Bubble Chart or Figures tab, or the CSV. | No numbers change after the page appears; requirement 3: 400 to 624 KiB is not inflated on a phone's main thread unless asked for. A non-default address costs what a past season costs today (about 700 ms cold with change 1, H section 7). |
| D14 | A tab, once opened, stays mounted (hidden) when another is chosen. | Returning is instant and keeps the tab's state. |
| D15 | Icon sheets pack only teams with an icon, 32 columns of 40 px cells, lossless WebP, at a content-hashed fixed address named by a fixed sheet index; the icon job deletes sheets no index names once they are 48 hours old. | Decode memory: about 1.7 MB per sheet against about 6.4 MB for a cell per team number; the sheet is cached for a year; a browser's day-old index still finds its sheet. |
| D16 | The bubble charts crop sheet cells into blob addresses with `createImageBitmap`. | Their markers need one image per point; no icon is decompressed in script. |
| D17 | A missing sheet index draws placeholder tiles; the daily icon job builds sheets for any season that has icon files and no sheets. | The designed empty state; self-healing, no fallback code. |
| D18 | **Ruled.** An event of a live year whose settledness the page does not know from data it holds is probed: live copy and index requested together; a 200 draws, a 404 continues through the index already in flight. An event the page knows is settled is read through the index only. An event the page's data says is unsettled (its dates in the season's event list, or season windows containing now) is read at its live copy only, so its file is never transferred twice; a 404 there goes on through the index, a stage later (owner's bandwidth requirement, Fri 12-11). | Change 7 for unsettled events; settled events as the report keeps them. A probe adds a request, not a stage. The 404 is cached 3 minutes per edge location (interface 3.3), so a settled event costs at most one bucket read per 3 minutes per edge location. |
| D19 | HTML lifetime set in `_headers` by `/*`, with `! Cache-Control` detaching it for `/_next/static/*`. | Least change; documented by Cloudflare, made seen by the ship check. |
| D20 | Carried build files live in `gs://$(BUCKET_NAME)/site-builds/`; a shipped build is carried until 7 days after the next shipped build. A build is staged (its files archived) before the upload to Cloudflare and marked shipped after it. | The ship already has `gcloud`; script files are public anyway; covers the 4-hour HTML and long-open tabs; a staged build is carried as long as a shipped one, so a build that went live while its `shipped` step failed is still carried. |
| D21 | Two ships: backend and hosting first (Ship 1), then the rebuild, then the frontend (Ship 2). | The new frontend never meets a missing new file. |
| D22 | A live copy that answers anything but 200 is read through the index (the one fallback). A file at its own fixed address (`home/…`, `icons/…`, `icon_sheets/…`) has no fallback: a failed `no-cache` read serves the stored copy or shows the status line. | Covers the gap between an event becoming unsettled and its copy, and a cached 404. Reading a fixed address again without `no-cache` would take the browser's own copy, of up to 4 hours, as current. |
| D23 | The page suite uses fixed ports 6247 (data address) and 6248 (site address), and Playwright from `frontend/node_modules` if present, else from the `playwright-cli` install. | `BUCKET_URL` is inlined at build time; nothing to install. |
| D24 | The Teams and Events pages read data only once the address's query is known. | Today `?year=2026` reads the 2027 file first. |
| D25 | Store keys move to `v7_`, one record `{data, fetchedAt, checkedAt, address}`; this build deletes every `v6_` entry once, at the first idle moment of a visit. | One read instead of two; up to 600 KiB per old entry is not left behind. |
| D26 | The trailing season's Teams page and team pages are settled pages (through the index). | Section 2.1 lists the fresh pages; these are not among them. |
| D27 | Team addresses that are not plain digits (second robots) get no early read. | Rare; the page code reads normally. |
| D28 | Make targets `test`, `test-backend`, `test-frontend`, `test-deploy`, `test-pages`, `check-prepared` go in the deploy Makefile. | The repository's only Makefile; the pre-deploy checklist already lives beside it. |
| D29 | The head script is at most 1,200 bytes (`EARLY_SCRIPT_MAX_BYTES`). | Change 2's "a few hundred bytes" with room for the route table; a test bounds it. |
| D30 | **Ruled.** A settled copy is drawn at once only if it was last checked at or after the end of the last unsettled window that covers its data (the moment its event settled); otherwise the page waits for current data and draws once (interface 2.3). | The owner's rule "no stale numbers": a copy taken while its event was unsettled, or before it began, holds numbers that changed before the event settled. Each such copy costs one waiting load after its event settles; files with no windows are untouched, and no page redraws. |
| D31 | Early reads the page has not taken by the end of its first reads are dropped (interface 4.5). | An early read answers what the data address held when the HTML loaded; a later `no-cache` request must not receive it. |

## To tell the owner after the build

- The home page's 60-second refresh of live matches stays as built; it changes numbers on
  a page already shown, by design, and is the one exception to "no numbers change after a
  page appears".
- The rulings D1, D6, D13 and D18 and their figures.
- Costs taken on: the build archive in Google's storage, the `check-prepared` step, 25 or
  26 reprocess jobs in the rebuild, two ships.
- Left as is: Cloudflare applies the `_headers` lifetimes to 404 answers too (seen in
  production), so a missing address is kept by browsers 4 hours, and a missing file under
  `/_next/static/` a year; carried build files make the second rare.
- Left as is: a team `teams/all` lists with no season at all (89 on Sat 12-12, most of
  them 2027 rookies, a few with no rookie year such as team 0) has a `team/{n}` with no
  seasons, and its page says "Team not found" although search lists it.

## Units

Six units, cut by independence. Each is built by one agent in its own git worktree on
branch `build/plp-<unit>`; the coordinator merges. Every unit builds against the interface
contract alone.

| Unit | Scope (changes of 2.1) | Starts | Merges into |
|---|---|---|---|
| U1 Backend | Live copies and the copy record (7), season parts with event keys (8, 9), season windows (5), past-season top-100 files (10), icon sheets (4) | After step 0 | Ship 1 |
| U5 Hosting and deploy tooling | 4-hour HTML and carried build files (6), `check-prepared`, test make targets, ship check additions | After step 0 | Ship 1 |
| U2 Data layer | Fresh-or-settled read function and hints (3, 5), live reads and probes (7), head script and connection hint (2), team page chain (9), top-100 for every season (10) | After step 0; commits its skeleton first | Ship 2 |
| U3 First view | Render and load only the first view (1); Teams and Events pages wait for the query; Teams default view and full season (D13) | From U2's skeleton commit | Ship 2 |
| U4 Icons | Icons drawn from sheets (4) | From U2's skeleton commit | Ship 2 |
| U6 Page suite | Contained browser suite: request counts, no redraw, first view | After step 0 | Ship 2 |

**Step 0 (coordinator, before any unit):** commit the two plan documents and the exact
content of interface section 8 (shared vectors, the declared list, the year-from-path
pattern on both sides with its two vectors, the header model, the fetcher test's handling
of the new resolve kinds, the declared-list test's resolve kinds). Afterwards each of those files has one owner (interface 7).

**Dependencies.** U1, U5, U2 and U6 start together, in parallel. U3 and U4 branch from U2's
skeleton commit: `storage.tsx`, `freshness.ts`, `earlyReads.ts`, `paths.ts` and `reader.ts`
with every interface signature of section 4, bodies throwing `new Error("not built")`,
types complete, `yarn tsc --noEmit` clean. U6 passes only once U2, U3 and U4 are merged
with it.

**File ownership** is interface section 7, disjoint by unit; a unit that must touch another
unit's file makes the smallest edit and lists it in its report.

**What cannot be used twice at once:**

- ports 6247 and 6248 (only U6, and `make test-pages` at the join);
- the `frontend/out` directory and the export build (`yarn export`, CPU-heavy): only U6 and
  the coordinator build it, one at a time;
- the real Cloudflare account, Google's storage and the live site: the coordinator alone,
  at the ships, the rebuild, `make check-prepared` and the measurement;
- Chromium may run in several worktrees at once.

### Rules for every unit

1. Read the spec's section 2.1, the whole interface contract, and the repository rules:
   [CLAUDE.md](../../../CLAUDE.md), [frontend/CLAUDE.md](../../../frontend/CLAUDE.md),
   [backend/CLAUDE.md](../../../backend/CLAUDE.md). Do not change a shape or name of the
   contract; if one is unworkable, choose the nearest workable one and put it first in the
   report under "Contract deviations".
2. Test first. Each task's tests are named below with what they assert.
3. Commands, from the worktree root, with your own uv cache directory:
   - backend: `UV_CACHE_DIR=/tmp/uv-<unit> uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/ -q` with `backend` as the working directory; `flake8 src/` there;
   - frontend: link `frontend/node_modules` to `/repos/popcornpenguins/statbotics/frontend/node_modules` (do not install); `node --test tests/*.mjs`, `yarn tsc --noEmit`, `yarn lint` in `frontend/`;
   - deploy scripts: `python3 -m unittest discover -s docs/superpowers/rig/deploy -p "test_*.py"`.
4. Never run `make ship`, `make reprocess-*`, `gcloud`, `wrangler`, or anything that reaches
   production or Cloudflare. Never merge another unit's branch.
5. Shell: no `rm` on paths built from variables; no `cd … && …` chains; no file writes
   through heredocs or interpreters (use the Edit and Write tools); absolute paths; no
   `eval`; no `pkill -f`.
6. Commit small, push the branch. Finish with the whole suite of your side and lint
   passing, quoting the last lines of their output. Report: branch, last commit, done, not
   done and why, contract deviations, files touched outside your ownership, anything the
   coordinator must do at deploy.

## Change-over

Old script keeps running in two places: tabs left open, and browsers holding HTML. Today's
HTML is sent `max-age=0`, so before Ship 1 only open tabs run old script; from Ship 1 on,
a browser keeps a build's HTML up to 4 hours and runs that build's script against the data
of the moment, while the pipeline writes data on its five-minute tick.

**What keeps being written, and for how long.** Every file and field an older build reads
keeps being written as today: the versioned and `hist/` files, team part files,
`team_to_events`, the full season lists, `icons/{year}/{start}`, the home files (fields
only added). This plan removes none of them; removing `team_to_events` and the data-URI icon
files is a later change, no earlier than 7 days and 4 hours after Ship 2 (the carry
window plus the HTML lifetime). The store moves to `v7_` keys; old script keeps reading its
own `v6_` entries until this build, on its first visit, deletes them.

**Order.**

1. **Ship 1.** Merge U1 and U5; `make test-backend test-frontend test-deploy` (the frontend
   suite passes: its step-0 changes already handle the new declared list); the pre-deploy
   checklist of [DEPLOY.md](../rig/deploy/DEPLOY.md) §2; `make ship`; `make ship-check`.
   The site's code is unchanged (its build is new, its HTML now kept 4 hours, its files
   staged and marked shipped). The new backend's first gate call writes the copy record
   and the live copies of the files it can already name.
2. **The rebuild**, with the schedulers handled as DEPLOY.md §3 says, and
   `SERVICE_R2_MIRROR=r2` on every `make reprocess-year` (`/info` does not answer while the
   server rebuilds):
   - `make pause-cron`, `make reprocess-curr-year`, `make resume-cron`: season parts,
     windows in the current season's files and the home files; their live copies and those
     of the unsettled events;
   - if the rebuild runs while the trailing window is open (before Mon 12-28 00:00 PT):
     `make reprocess-year YEAR=2026 SERVICE_R2_MIRROR=r2`, which runs a full trailing cycle
     (the trailing top-100 file). If it runs after the window has closed, 2026 is a past
     season and belongs to the next line instead;
   - `make reprocess-year YEAR=Y SERVICE_R2_MIRROR=r2` for each past season, 2025 (or 2026)
     down to 2002: each moves the season to a new year epoch holding its top-100 file, and
     writes the season's icon sheets at their fixed addresses;
   - `make update-icons`: the live seasons' icon sheets;
   - `make check-prepared` exits 0.
3. **Ship 2.** Merge U2, U3, U4 and U6; `make test` (all suites, the page suite included);
   the pre-deploy checklist; `make ship`; `make ship-check`. The ship carries Ship 1's
   build files, so HTML kept from Ship 1 still loads its scripts.

**No page is broken at any moment.**

| moment | older build's pages | this build's pages |
|---|---|---|
| between Ship 1 and the end of the rebuild | every file they read is written as before; a past season moving epoch is switched by one index write | not deployed |
| after Ship 2 | HTML from Ship 1 (up to 4 hours) loads carried script files and reads files that only gained fields | every new file exists; an unsettled event whose copy lags is read through the index (D22) |
| a ship after Ship 2 | carried for 7 days after the next shipped build | as above |

If Ship 2 misbehaves, the fix is a fix-forward `make ship`; the way back of DEPLOY.md §10
(`make site-route-back`) remains.

## Verification

Every guarantee of section 2.1, the test that shows it, and the command. Commands:
**B** `make test-backend`; **F** `make test-frontend` (`node --test tests/*.mjs`,
`yarn tsc --noEmit`, `yarn lint`); **D** `make test-deploy`; **P** `make test-pages`
(builds a test export, runs `node --test tests/pages/*.test.mjs`); all of them `make test`.

| Guarantee (2.1) | Test | Cmd |
|---|---|---|
| 1. Hidden tabs render only when opened, and their chart code loads then | `firstView.test.mjs` "only the shown and already opened tabs mount"; `pages/firstLoad.test.mjs` "no chart code before a chart tab is opened, and it loads on opening" | F, P |
| 1. The Teams table builds its CSV on click | `firstView.test.mjs` "no table imports CSVLink; the CSV rows are built only by the download handler" | F |
| 1. The simulation workers start with their tab | `pages/firstLoad.test.mjs` "an event page starts no worker before the Simulation or SOS tab is opened" | P |
| 1. The header's lists load when search is used | `pages/firstLoad.test.mjs` "teams/all and events/all are read only once search is used" | P |
| 1, 10, D13. The default Teams view draws from the top 100; any other address draws once from the full season; the full season is not parsed until an action needs it | `firstView.test.mjs` "the default view draws the top 100 until an action needs the season"; "a filter, sort, search or tab in the address draws from the full season"; "opening Breakdown, Bubble Chart or Figures needs the season"; `pages/firstLoad.test.mjs` "the full season is not parsed on the default view until an action" (no `JSON.parse` of the season's bytes, observed by an init script, before a sort click) | F, P |
| 2. Connection hint and head script request the first data while scripts load | `earlyReads.test.mjs` (every row of interface 4.5, each hint state); "the script is at most 1,200 bytes"; `pages/requests.test.mjs` "the HTML holds the connection hint and the head script"; "each early read is used, and never requested twice" | F, P |
| 3. The store is read before the index; a settled reload asks for nothing before content drawn | `store.test.mjs` "a settled copy is returned with no reader call"; "the index is never awaited before the store"; `pages/requests.test.mjs` warm and inside-the-minute rows | F, P |
| 4. Icons are images the browser decodes, never decompressed in script | `test_icon_sheets.py`; `teamIcons.test.mjs` "a team's cell and its CSS"; `bubbleIcons.test.mjs` "cropped cells per team"; `pages/firstLoad.test.mjs` "no data-URI icon file is read; sheets are" | B, F, P |
| 5. Fresh-or-settled rule: fresh copy inside its minute used with no request; expired fresh copy waits and draws once; settled copy checked after its event settled drawn at once, checked in the background, no redraw; settled copy checked before its event settled waits and draws once (D30) | `test_freshness.py` and `freshness.test.mjs` (the shared vectors); `store.test.mjs` (U2.3); `pages/requests.test.mjs`; `pages/redraw.test.mjs` | B, F, P |
| 5. Past-season team pages are settled, `team/{n}` included | `store.test.mjs` "team/{n} is settled on a past-season team page"; `pages/requests.test.mjs` row `team-254-2024` | F, P |
| 5. No numbers change after a page appears | `pages/redraw.test.mjs` "a fresh page whose file changed draws the new version once and never the stored one"; "a settled page whose file changed keeps the stored version on screen and shows the new one on the next load"; "the Teams table does not change after content drawn" | P |
| 6. The browser keeps the HTML 4 hours | `hosting.test.mjs` "HTML is kept 4 hours and /_next/static/* a year" (through `cloudflareHeaders.mjs`); `pages/requests.test.mjs` "a semi-warm load within 4 hours sends no document request"; after each ship, `make ship-check` reads a page's and a `/_next/static/` file's `Cache-Control` | F, P |
| 6. A deploy keeps earlier builds' script files served | `test_site_static.py` (U5.2); after each ship, `make ship-check` reads a file of the previous shipped build | D |
| 7. Fixed addresses with a validator for unsettled events and the current season's first views; one conditional request | `test_live_copies.py` (U1.2); rehearsal kinds `live` and `live_while_unsettled`; `fetchers.test.mjs` "readLive asks with cache no-cache at live/{path}.bin"; `pages/requests.test.mjs` (the fake data address answers 304 to `If-None-Match`) | B, F, P |
| 7, D18. Settled events of live years stay behind the index; an unknown event is probed with no added stage | `store.test.mjs` "an event the page knows is settled is read through the index only"; "a probe that gets 404 continues through the index with no added stage"; `pages/requests.test.mjs` rows `event-2027bbb`, `team-254` | F, P |
| 8. 11 season parts, rows carrying event keys | `test_season_parts.py` (U1.3); rehearsal | B |
| 9. The current-season team page in two data request stages, `team/{n}` beside them | `store.test.mjs` "team page: season part, then the event files; index and team file beside them, never in front"; `pages/requests.test.mjs` cold row `team-254` | F, P |
| 10. A top-100 file for every past season | `test_top100_past.py`; rehearsal; `fetchers.test.mjs` "the top-100 file is read for every season"; `pages/requests.test.mjs` `teams-2024` rows | B, F, P |
| Live years: the trailing season's events are live until the trailing close instant, by one rule on both sides | `test_freshness.py` "trailing.py agrees with the shared trailing_close vectors"; `freshness.test.mjs` the same vectors; `pages/requests.test.mjs` rows `event-2026ccc` and `event-2026ccc-closed` | B, F, P |
| Tenet: only static files, no other origin, no Worker | `guards.test.mjs` (with `api/earlyReads.ts` added to the files allowed to name `fetch`); `fetchers.test.mjs` fake bucket that throws on any other origin; `pages/requests.test.mjs` "no request leaves the two fake addresses"; `make ship-check` after each ship | F, P |
| Declared list = what the pipeline writes, at three dates of the season's turn | `test_rollover_rehearsal.py` with kinds `live`, `live_while_unsettled`, the sheet check and `older_builds` | B |

**Fakes extended or added.** The R2 fake `site_store.FakeMirror` gains `copy` and image puts
(seen: overwrite and `If-None-Match` behaviour from the calibration run; believed:
`CopyObject` with replaced metadata). The Google fake `tests/fake_gcs.FakeBucket` holds the
sheets. The frontend's fake bucket in `fetchers.test.mjs` holds live copies (step 0). New in
U6: `tests/pages/fakeData.mjs`, a fake of the data address (Cloudflare edge over R2): ETags,
304 to `If-None-Match`, `max-age=14400` to browsers on the index and live copies (seen: the
zone's Browser Cache TTL rewrite), 404 for a live copy outside the live set, immutable
versioned files, CORS for any origin, a log of every request it receives; and
`tests/pages/fakeSite.mjs`, a fake of the site address: `_redirects` rewrites and the 404
page (seen), `_headers` through `cloudflareHeaders.mjs` (documented), ETags. Both mark
each behaviour seen, documented or believed.

**The request-count guard** (`pages/requests.test.mjs`). Fixture seasons: 2027 current,
with event `2027aaa` unsettled at the test clock `t0` and `2027bbb` settled; 2026 trailing,
with `2026ccc` unsettled at `t0` (`t0` is before the trailing close instant); 2024 past.
Team 254 is entered in both 2027 events. The fake data address holds live copies for
`2027aaa`, `2026ccc`, the season parts and the top-100 file, and answers 404 for
`live/event/2027bbb.bin`. Each scenario runs three cases in one browser context, in this
order, the clock set by Playwright's `page.clock`: **cold** (new context, `t0`), **inside
the minute** (reloaded at `t0 + 30 s`), **warm after the minute** (reloaded at
`t0 + 61 s`). It asserts the exact list of requests the fake data address receives before
content drawn, for settled pages the background check after it (icon sheets, sheet
indexes and the Teams page's full-season prefetch excluded), and in every case that no
early read was dropped untaken. Separate tests hold a probe's 404 at the fake until the
versioned request has arrived (cold and in-site), and check that a page holding closed
season windows probes no event. Requests the browser answers
from its own cache never reach the fake and are not listed.

| scenario | cold, before content drawn | inside the minute | warm after the minute |
|---|---|---|---|
| `home` | `home/listing`, `home/live` | none | the same two |
| `teams` (default view, 2027) | `live/team_years/2027.limit=100.metric=epa` | none | the same |
| `teams-filter` (`/teams?state=CA`) | `manifest`, `v2/team_years/2027.{h}` | none | `manifest` |
| `teams-2024` | `manifest`, `hist/{e}/team_years/2024.limit=100.metric=epa` | none | none; after: `manifest` |
| `team-254` | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `live/event/2027aaa`, `v2/event/2027bbb.{h}` (the season part's `event_windows` decide each event: one request each, no probe, no 404) | none | `live/team_years/2027.part=0`, `manifest`, `live/event/2027aaa` |
| `team-254-settled` (state at a clock where no 2027 event is unsettled) | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `v2/event/2027aaa.{h}`, `v2/event/2027bbb.{h}` (the season part's windows say both are settled: no probe) | none | none; after: `live/team_years/2027.part=0`, `manifest` |
| `team-254-2024` | `manifest`, `hist/{e}/team/254/2024` (the team-year file holds the team; `team/254` is read only when it cannot be read) | none | none; after: `manifest` |
| `event-2027aaa`, `match-2027aaa_qm1` | `live/event/2027aaa`, `manifest` | none | `live/event/2027aaa` |
| `event-2027bbb` | `live/event/2027bbb` (404), `manifest`, `v2/event/2027bbb.{h}` | none | none; after: `manifest` |
| `event-2026ccc` (trailing, window open) | `live/event/2026ccc`, `manifest` | none | `live/event/2026ccc` |
| `event-2026ccc-closed` (clock after the trailing close instant, fixture index with 2026 past) | `manifest`, `hist/{e}/event/2026ccc` | none | none; after: `manifest` |
| `event-2024casj`, `match-2024casj_qm1` | `manifest`, `hist/{e}/event/2024casj` | none | none; after: `manifest` |

(Every key ends in `.bin`.)

### Measuring the shipped site (not a test)

After Ship 2, with the harness in the research folder
([README](../research/2026-12-11-page-load-performance/harness/README.md)), run by the
coordinator, one browser at a time:

1. Move `harness/data` aside (raw records are not committed).
2. Adjust the harness, which is measurement tooling: `repeat-expired` also clears the
   `statbotics.current.v1:` localStorage entries; a new load mode `repeat-later` sets the
   page clock 61 s ahead before the repeat load (the expired-fresh case); check each page
   kind's content-drawn predicate in `scenarios.js` against the new pages.
3. `node harness/run.js loads focus direct 9 cold,repeat,repeat-later,repeat-expired`;
   `node harness/run.js loads focus phone 7`; `node harness/run.js insite all direct 7`;
   `node harness/run.js trace focus phone 3`.
4. Copy `orchestration/results/A-measurements.md` to
   `orchestration/results/I-after-ship.md`, run `node harness/report.js
   orchestration/results/I-after-ship.md`, and write beside it a comparison with the
   report's section 4 (the before-figures) and section 2.2 (the derived figures), noting
   the edge location of each run as section 4 does.

## Differences from the code as built

The list of what changes elsewhere; the body above states the design as it is to be.

- HTML is sent `max-age=0, must-revalidate`; it becomes `max-age=14400`
  (`frontend/public/_headers`).
- A ship replaces every script file; it will upload earlier builds' files too
  (`ship-site` in the deploy Makefile).
- No page has a connection hint or a head script; `_document.tsx` does not exist.
- `readPrepared(path, ttl)` with `ttlForYear` awaiting the index before the store
  (`storage.tsx:46-49,76-96`) becomes `readFreshOrSettled`; the store write is awaited
  (`storage.tsx:88`) and will not be; store keys are `v6_` and two entries per file.
- The current-season team page reads the index, a team part, `team/{n}`, the whole season
  list, `team_to_events` and event files in seven stages (`api/team.tsx:20-99`); it will read
  its season part then event files, with the index, team part and `team/{n}` beside them.
- Past seasons have no top-100 file (`paths.ts:14-18`); every season will.
- Every tab mounts at once (`shared/tabs.tsx:167-175`); chart code is in the first load (no
  `next/dynamic`); `CSVLink` builds the CSV on every render (`InsightsTable.tsx:168`); the
  header reads `teams/all` and `events/all` on every page (`navbar.tsx:70-76`).
- The Teams and Events pages read the current season before the query is known
  (`teams/index.tsx:63-100`, `events/index.tsx:52-74`); the Teams table re-renders with the
  whole season after its first view, whatever the address.
- Icons are data URIs inside zlib JSON files decompressed in script (`api/icons.ts`,
  `src/google/icons.py`); they will be drawn from sheets. The data-URI files stay written.
- Unsettled event pages, match pages and the current season's default Teams view read
  through the index; they will read live copies.
- The home page refreshes its live matches every 60 s (`home/main.tsx:36,61`); unchanged.
- `prepared_files.json` has no `live` or `live_while_unsettled` resolve kind, no season
  parts, no sheet indexes, and declares `team_to_events` as read by the team page.
- Documents to bring in line, each by its owning unit: [frontend/CLAUDE.md](../../../frontend/CLAUDE.md)
  "Data Flow" (U2); [backend/CLAUDE.md](../../../backend/CLAUDE.md) "Publishing to R2" and
  "Team icons" (U1); [DATA-REFRESH.md](../rig/DATA-REFRESH.md) §8 (U1);
  [DEPLOY.md](../rig/deploy/DEPLOY.md) §2, §3 and §10 (U5).

---

## U1 Backend

Files: interface 7, row U1. New: `src/site/freshness.py`, `tests/test_freshness.py`,
`test_live_copies.py`, `test_season_parts.py`, `test_top100_past.py`, `test_icon_sheets.py`.
Changed: `src/google/site_store.py`, `storage.py`, `icons.py`; `src/site/home.py`;
`src/data/avatars.py`; the gate in `src/data/router.py`; `tests/test_rollover_rehearsal.py`,
`fake_gcs.py`; `backend/CLAUDE.md`; `DATA-REFRESH.md`.

Produces: interface 3. Consumes: step 0 (section 8).

### Task U1.1: season windows

- [ ] Write `tests/test_freshness.py`: "event windows match the shared vectors"; "season
      windows merge touching and overlapping windows (shared vectors)"; "an event without
      valid dates is left out of the season windows, with a warning" (`start_date=""`: the
      other events' windows only, and the `WARNING: event without dates` line printed);
      "trailing.py agrees with the shared trailing_close vectors" (`_window_open_at` is
      true 1 ms before each `close_ms` and false at it). Run: fails (no module).
- [ ] Implement `event_window` and `season_windows` in `src/site/freshness.py`, stdlib only
      (interface 2.1, 2.2, 3.4). Run: passes. Commit.

### Task U1.2: live copies and the copy record

- [ ] Write `tests/test_live_copies.py` against the R2 fake, with the clock a test setting:
      "desired set: unsettled live-year events, 11 season parts, the current top-100 only"
      (a settled 2027 event, a trailing top-100 file, `team/254` and `team_years/2027` are
      not in it); "copies are byte-identical, max-age=60, written after manifest.bin";
      "only changed versions are copied" (a second publish changing one event copies that
      path alone); "a new process with a current record copies nothing"; "an absent record
      copies the whole desired set once"; "an event that became settled is deleted and
      leaves the record"; "the gate call syncs: an event entering its window at the next
      tick gets its copy with no publish"; "a failed copy raises, keeps the record entry,
      and the next run repeats it"; "the sync is skipped while PIPELINE_LOCK is held";
      "nothing changed: three reads, no write". Run: fails.
- [ ] Implement in `site_store.py` the names of interface 3.3, `FakeMirror.copy`,
      `R2Mirror.copy` (S3 `copy_object`, `MetadataDirective="REPLACE"`), the call at the
      end of `publish_index`, and the call at the start of the gate under
      `PIPELINE_LOCK.try_hold()`. Run: passes. Commit.

### Task U1.3: season parts and windows in the current season's files

- [ ] Write `tests/test_season_parts.py`: "11 parts by TEAM_PART_STARTS, packed ids in their
      base part" (254 in part 0, 10500 in 10000, `(1 << 16) | 604` in 0); "event_keys
      sorted, from the season's team events"; "a team with no season entry has no row";
      "every part, the top-100 file and team_years/{year} carry the season windows";
      "bytes unchanged for unchanged data". Run: fails.
- [ ] Implement in `storage.write_objs`: render `team_years/{year}.part={start}` for each
      start (interface 3.1), and add `unsettled` (from `season_windows`) to
      `team_years/{year}` and its top-100 file. Run: passes. Commit.
- [ ] Add `unsettled` to `home/listing` and `home/live` in `src/site/home.py`, kept by the
      probe-only rewrite of `home/live`; test in the existing home tests: "both home files
      carry the season windows; the probe-only rewrite keeps them". Commit.

### Task U1.4: top-100 file for every past and trailing season

- [ ] Write `tests/test_top100_past.py`: "render_site_blobs adds the top-100 file" (100 rows
      of highest `epa` among the rows `_read_team_years` keeps, ties in input order, no
      `unsettled`); "a past season advances once and then stays unchanged"
      (`publish_past_year` outcome `advanced`, then `unchanged`); "the trailing publish
      writes it versioned in the index". Run: fails.
- [ ] Implement in `storage.render_site_blobs`. Run: passes. Commit.

### Task U1.5: icon sheets

- [ ] Write `tests/test_icon_sheets.py`: "cells pack only teams with an icon, 32 columns of
      40 px"; "identical icons share a cell" (a second robot and its team); "white is 1 for
      white icons"; "the sheet name is the hash of its bytes"; "bytes stable for an
      unchanged set"; "the sheet is written before its index, and an existing sheet is not
      written again" (`put_image` returns False); "the icon job builds sheets for a season
      with icon files and no sheets" (from `read_icon_files`, no TBA); "a sheet no index
      names is deleted once 48 hours old, not before". Run: fails.
- [ ] Implement `build_sheet(year, start, entries) -> tuple[bytes, dict]` and the writes in
      `icons.py` (Pillow, lossless WebP), `site_store.put_image`, the calls from the icon
      job in `avatars.py` and from the past-season reprocess. Keep writing
      `icons/{year}/{start}`. Run: passes. Commit.

### Task U1.6: rehearsal and documents

- [ ] Extend `test_rollover_rehearsal.py` to the step-0 declared list: kind `live` (R2
      `live/{path}.bin` equals the object the R2 index resolves; Google's `blobs` names the
      path); kind `live_while_unsettled` (the same while the event is unsettled at the
      rehearsal's clock, and no live copy otherwise: at date 1 `2026casj` has one and
      `2026cc` none); for each sheet index, `{sheet}.webp` exists in R2 and Google; page
      kind `older_builds` accepted. Keep "a file nothing writes is caught". Run the whole
      backend suite and `flake8 src/`: pass.
- [ ] Update `backend/CLAUDE.md` ("Publishing to R2": live copies and the copy record;
      "Team icons": sheets) and `DATA-REFRESH.md` §8. Commit and push.

## U5 Hosting and deploy tooling

Files: interface 7, row U5. New: `docs/superpowers/rig/deploy/site_static.py`,
`test_site_static.py`, `check_prepared.py`. Changed: `frontend/public/_headers`,
`frontend/tests/hosting.test.mjs`, the deploy `Makefile`, `ship_check.py`, `DEPLOY.md`.

Produces: interface 6; the make targets of the Verification section. Owns
`frontend/tests/cloudflareHeaders.mjs` after step 0.

### Task U5.1: HTML kept 4 hours

- [ ] In `hosting.test.mjs`, replace "hashed build files are cached for a year" (its regex
      expects the `Cache-Control` line directly under `/_next/static/*`) with "HTML is kept
      4 hours and /_next/static/* a year": through `headersFor`, `/teams`, `/team/254` and
      `/` give exactly `public, max-age=14400`; `/_next/static/chunks/x.js` gives exactly
      `public, max-age=31536000, immutable`. Run: fails.
- [ ] Change `_headers` (interface 6). Run `node --test tests/*.mjs`: passes. Commit.

### Task U5.2: carried build files

- [ ] Write `test_site_static.py` (stdlib `unittest`, a dictionary standing in for the
      archive): "an absent builds.json is an empty list"; "the latest shipped build is
      always carried"; "a shipped build is carried until 7 days after the next shipped
      build" (6 d 23 h yes, 7 d no); "a staged build is carried only while newest and is
      dropped at the next shipped"; "own files are never overwritten"; "files no retained
      build lists are dropped"; "stage archives the build's own files before it is marked
      shipped". Run: fails.
- [ ] Implement `site_static.py` (interface 6): the pure functions plus `stage` and
      `shipped` over `gcloud storage ls/cp/rm`, the archive from `--archive`.
- [ ] In the Makefile, `ship-site` runs `site_static.py stage --archive
      gs://$(BUCKET_NAME)/site-builds` after `export-site` and before `wrangler deploy`,
      and `shipped` after a successful `wrangler deploy`. Commit.

### Task U5.3: checks and make targets

- [ ] `check_prepared.py` and `make check-prepared`: read-only GETs at the data address;
      reads `manifest.bin`; for the current season the 11 season parts' live copies and the
      top-100 live copy; for each unsettled event of a live year (from the season lists) its
      live copy, and for one settled event that its live address answers 404, twice,
      printing `cf-cache-status` of the second answer; for every past and trailing season
      the top-100 file; for every season with icon files, each sheet index and its sheet.
      Prints one line per miss and exits 1 on any.
- [ ] `ship_check.py`: also fails when a page's HTML is not sent exactly
      `public, max-age=14400`, when a `/_next/static/` file is not sent exactly
      `public, max-age=31536000, immutable`, or when a file of the previous shipped build
      answers other than 200 (none to check when the archive holds one shipped build).
- [ ] Make targets: `test-backend`, `test-frontend` (suite, `tsc`, lint), `test-deploy`,
      `test-pages` (`yarn test:pages` in `frontend/`), `test` (all four), each printing
      its total time.
- [ ] `DEPLOY.md`: §2 checklist uses `make test` and adds `make check-prepared` after a
      rebuild; §3 notes that a past season's rebuild writes its top-100 file and sheets and
      that `make reprocess-year` takes `SERVICE_R2_MIRROR=r2` during a rebuild; §10 states
      the 4-hour HTML and carried build files. Commit and push.

## U2 Data layer

Files: interface 7, row U2.

Produces: interface 4. Consumes: interface 2 and 3 (file shapes); step 0.

### Task U2.0: skeleton

- [ ] Commit every signature of interface 4 (new files and new exports) with bodies throwing
      `new Error("not built")`, types complete, existing behaviour untouched;
      `yarn tsc --noEmit` clean. Push and tell the coordinator the commit id (U3 and U4
      branch from it).

### Task U2.1: the rule

- [ ] Write `freshness.test.mjs`: the shared vectors (event windows, season windows, next
      unsettled from, trailing close, live year at); "malformed dates are fresh";
      "currentUntil: fresh → fetchedAt + 60 000, settled → next unsettled from or
      SETTLED_UNTIL". Run: fails.
- [ ] Implement `src/api/core/freshness.ts`. Run: passes. Commit.

### Task U2.2: addresses, live reads, prefetch

- [ ] Extend `fetchers.test.mjs`: "readLive asks with cache no-cache at live/{path}.bin";
      "the top-100 file is read for every season"; "addressFor: fixed for the current
      season's first-view files and held fresh events; probe for live-year events not held;
      index for team files, held settled events and past seasons"; "prefetch fetches the
      resolved bytes and parses nothing"; season part and sheet index paths are declared.
      Run: fails.
- [ ] Implement `liveKey`, `addressFor`, `paths.seasonPart`, `paths.iconSheetIndex`,
      `yearTeamYears` for every season, `reader.readLive`, `reader.prefetch`. Run: passes.
      Commit.

### Task U2.3: the fresh-or-settled read function

- [ ] Write `store.test.mjs` against fakes (an in-memory store, a fake localStorage, a fake
      reader recording calls in order, a clock):
      "a fresh copy inside its minute is returned with no reader call";
      "an expired fresh copy is not returned: the result is the network answer";
      "a settled copy is returned with no reader call, then one background check writes the
      store and hint, not the memo";
      "a second load inside 60 s makes no background check";
      "the index is never awaited before the store";
      "an event the page knows is settled is read through the index only";
      "a probe that gets 404 continues through the index with no added stage" (readLive and
      manifest started in the same tick);
      "a hint without a stored copy reads the network"; "no localStorage";
      "a rejected early read serves the stored copy";
      "a failed read with no copy is missing";
      "the store write is not awaited" (a store whose `set` never resolves still lets the
      result arrive);
      "v6 entries are deleted once, at the first idle moment";
      "team page: season part, then the event files; index and team file beside them, never
      in front" (the event reads start when the season part arrives, whatever the team
      file's progress);
      "team page: held event files are re-checked with the season part after the minute";
      "team/{n} is settled on a past-season team page";
      "team page: an absent row is not_found"; "team 10500 reads season part 10000".
      Run: fails.
- [ ] Implement `readFreshOrSettled`, `peekStored`, `prefetchFile`, hints, the `v7` record,
      the `v6` clean-up, the background check (interface 4.4), and move every fetcher in
      `src/api/` onto it: `event.tsx`, `match.tsx`, `teams.tsx`, `team.tsx` (D1, D6, D11;
      the builder from the whole season list and `team_to_events` goes), `home.ts`,
      `events.tsx`, `matches.tsx`, `header.tsx`. `iconSheetUrl` and `readImageBlob` as
      specified. Run: passes. Commit.

### Task U2.4: early reads

- [ ] Write `earlyReads.test.mjs`: one test per row of interface 4.5, with each hint state
      (absent, expired, current); "the trailing season's events are probed before the
      trailing close instant and read through the index after"; "a non-digit team address
      has no early read"; "the script never throws" (a fetch that throws); "the script is at
      most 1,200 bytes" (`earlyScript(...)` for the production bucket); and in
      `store.test.mjs` "each early read is taken once by the reader's fetch". Run: fails.
- [ ] Implement `earlyReads.ts`, `earlyHead()` in `storage.tsx`, the reader's fetch
      handover, and `src/pages/_document.tsx`. Add `api/earlyReads.ts` to the files the
      `fetch` rule of `guards.test.mjs` allows, with a comment saying it reads only the data
      address. Run the whole frontend suite, `tsc`, lint: pass.
- [ ] Update `frontend/CLAUDE.md` "Data Flow" (the read function, live copies and probes,
      hints, early reads, freshness). Commit and push.

## U3 First view

Files: interface 7, row U3. Consumes: U2's skeleton (`getYearTeamYears(year, 100)` for
every season, `prefetchFile`).

### Task U3.1: tabs mount when opened

- [ ] Write `firstView.test.mjs` "only the shown and already opened tabs mount": a pure
      `mountedTabs(count, current, opened: Set<number>) -> boolean[]` in
      `pagesContent/shared/tabsLogic.ts`. Run: fails.
- [ ] Implement it and use it in `shared/tabs.tsx` for every page (opened tabs stay mounted
      hidden, D14). Load through `next/dynamic` every component used only by a tab that is
      not the first one: on Teams the Bubble Chart and Figures tabs; on Event the Bubble
      Chart, Figures, Simulation and SOS tabs; on Team the Figures tab (and the Summary
      line chart if it is not in the first view). Run: passes. Commit.

### Task U3.2: CSV on click, header lists on search

- [ ] Write `firstView.test.mjs` "no table imports CSVLink; the CSV rows are built only by
      the download handler" (source-text check over `src/components/Table/**`, and a pure
      `csvFor(rows, columns, rankOf?)` tested for its output). Run: fails.
- [ ] Implement the download handler (react-csv's `buildURI`, as in strand H's V2) in every
      table that had `CSVLink`; in `navbar.tsx`, read `teams/all` and `events/all` on the
      first focus of or typing in search. Run: passes. Commit.

### Task U3.3: Teams and Events pages

- [ ] Write `firstView.test.mjs` over a pure `teamsSource(view, action) -> "top" | "full"`
      in `pagesContent/teams/teamsSource.ts`: "the default view draws the top 100 until an
      action needs the season"; "a filter, sort, search or tab in the address draws from
      the full season"; "opening Breakdown, Bubble Chart or Figures needs the season";
      "sort, search, filter, paging past 100 rows and CSV need the season". Run: fails.
- [ ] Implement: both pages read only once `router.isReady` (D24); the Teams page follows
      `teamsSource` (D13): on the default view it reads the top-100 file, calls
      `prefetchFile` for the full season after content drawn, and reads the full season
      (inflate and parse) only when an action needs it; on any other address it reads the
      full season and draws once. Run the whole frontend suite, `tsc`, lint: pass. Commit
      and push.

## U4 Icons

Files: interface 7, row U4. Consumes: `iconSheetUrl`, `readImageBlob`, `readFixed`,
`paths.iconSheetIndex` (U2 skeleton).

- [ ] Write `teamIcons.test.mjs` "a team's cell and its CSS": `iconCell` for slot 0, slot
      33 (col 1, row 1), a packed id, a missing team (null), a null index; `cellStyle` at
      16, 20 and 40 px (size and position strings exact). Write `bubbleIcons.test.mjs`
      "cropped cells per team": `cropRect` for the standouts. Run: fails.
- [ ] Implement `iconCell`, `cellStyle`, `cropRect` in `teamIconLookup.ts`;
      `peekSheetIndex`, `loadSheetIndex`, `iconImageUrls` in `api/icons.ts` (the sheet index
      read with `readFixed`, kept for the visit, a failed read retried after
      `RETRY_FAILED_MS` as today); `TeamIcon.tsx` draws the cell with CSS (placeholder and
      dark tile as today); `Bubble.tsx` uses `iconImageUrls` for markers and the tooltip.
      Run the whole frontend suite, `tsc`, lint: pass. Commit and push.

## U6 Page suite

Files: interface 7, row U6. Consumes: interfaces 3 to 6; `headersFor` from
`frontend/tests/cloudflareHeaders.mjs` (step 0; imported, never edited).

### Task U6.1: fixtures and fakes

- [ ] `tests/pages/fixtures/`: recorded real prepared files (a small 2026 event and its
      season list, a 2024 event, a few team files, home files), committed with their fetch
      date in a README; `makeFixtures.mjs` turns them into the fixture seasons of the
      Verification section (keys, dates relative to `t0`, live copies only for the live
      set, season parts with `event_keys`, `unsettled`, top-100 files, a 2-cell icon sheet
      made with `sharp`, sheet indexes, a second index for the `event-2026ccc-closed`
      scenario) and two versions of each file differing in one marker value.
- [ ] `fakeData.mjs` and `fakeSite.mjs` as the Verification section describes, binding
      `127.0.0.1:6247` and `:6248`, started once per run; `browser.mjs` launches one
      Chromium per run (D23).
- [ ] The `test:pages` script: `yarn export` with `BUCKET_URL=http://127.0.0.1:6247`, then
      `node --test tests/pages/*.test.mjs`, printing the total time and the slowest tests.

### Task U6.2: the tests

- [ ] `requests.test.mjs`: the request-count table, cases in the order cold, inside the
      minute, warm after the minute; "the HTML holds the connection hint and the head
      script"; "each early read is used, and never requested twice"; "a semi-warm load
      within 4 hours sends no document request" (navigation to the address, not a reload);
      "no request leaves the two fake addresses".
- [ ] `redraw.test.mjs`: a MutationObserver records the main column's text from navigation
      to idle; "a fresh page whose file changed draws the new version once and never the
      stored one" (home, teams, team-254, event-2027aaa); "a settled page whose file
      changed keeps the stored version on screen and shows the new one on the next load"
      (event-2027bbb, event-2024casj, teams-2024, team-254-2024); "the Teams table does not
      change after content drawn".
- [ ] `firstLoad.test.mjs`: "no chart code before a chart tab is opened, and it loads on
      opening" (no loaded script contains the Highcharts or Nivo signature string until the
      tab is clicked); "an event page starts no worker before the Simulation or SOS tab is
      opened"; "teams/all and events/all are read only once search is used"; "no data-URI
      icon file is read; sheets are"; "the full season is not parsed on the default view
      until an action" (an init script wraps `JSON.parse` and records inputs longer than
      the top-100 file's; none before a sort click, one after).
- [ ] Run `yarn test:pages` on the merged U2, U3, U4 branches at the join (coordinator);
      before that the tests are expected to fail, and each must fail for the reason its
      name states. Commit and push.

## The join

1. Merge U1 and U5 into `build/page-load-performance`; `make test-backend test-frontend
   test-deploy`; one review of the whole; then Ship 1 and the rebuild (Change-over).
2. Merge U2, U3, U4, U6; `make test`; one review of the whole; then Ship 2.
3. The measurement of the shipped site.
4. Tell the owner what "To tell the owner after the build" lists; promote what was learned
   into the repository's instruction files.
