# Ship 2: record

What was run and seen for Ship 2 of the
[page-load performance plan](../2026-12-11-page-load-performance-plan.md) (section
"Change-over", step 3), on production: the new frontend. Times are Pacific, and every clock
time in this record is on Fri 2026-12-11. Raw logs stayed in the session's scratch folder
and are not committed. The first ship and the data rebuild are in
[ship1-record.md](ship1-record.md).

Starting point: primary checkout on `cph-staging` at 70bca17 (PR 89 merged), equal to
`origin/cph-staging`, no uncommitted changes under `backend/` or `frontend/`. The build
archive held one shipped build, `bY4b6DYjqId28TwE0Rax9` (Ship 1).

## 1. Pre-deploy checklist (DEPLOY.md §2)

| Item | Evidence |
|---|---|
| On the deploy branch | `cph-staging` at 70bca17, pushed, clean under `backend/` and `frontend/` (Fri 12-11 19:56) |
| `make check-prepared` before the ship | Fri 12-11 19:56: `check-prepared: 0 miss(es)`; `0 unsettled event(s) in 2027, 2026`; settled event `2027isde1` answers 404 then 404, second `cf-cache-status HIT`; `275 team part(s) with icon files in 25 season(s)` |
| All suites green | `make test` (19:56 to 19:58): `test-backend` 596 passed in 5 s; `test-frontend` node tests, `tsc`, "No ESLint warnings or errors" in 5 s; `test-deploy` 34 tests OK in 0 s; `test-pages` export for the fake address 25.1 s, `pages: 32 tests, 32 pass, 0 fail, 57.6 s`, 83 s; `test: 93 s in all`, exit 0 |
| Frontend exports | the export inside `make ship` ended `postexport: 4 shells written under …/frontend/out/_shell` |
| The test export is not shipped | `ship` depends on `ship-site`, which depends on `export-site`: `yarn export` with `BUCKET_URL=https://data-statbotics.popcornpenguins.com`; Next 13.5.5's export removes `out/` before writing (`next/dist/export/index.js`, `fs.promises.rm(outDir, …)`). Before the ship `out/_next/static/chunks/pages/_app-d03808e534a3959c.js` named `127.0.0.1:6247`; after it no file under `out/` names that address, and the new `_app-1efbb187e41d43f1.js` names the data address |
| Reviewed | [ship2-review.md](ship2-review.md): the must-fix (defect 1) and defects 2 to 6 fixed before the merge of PR 89 ([progress.md](progress.md), Fri 12-11 17:33 and 17:35) |
| Shipped | section 2 |
| Route still on the static site | `make site-route-show`: `statbotics.popcornpenguins.com/* -> statbotics-site` (before and after) |
| `make ship-check` | passed, section 2 |
| Code-live smoke | `make verify-event EVENT=2026cancmp`: Completed, 60 teams, 136 matches |
| Data rebuilt | not needed: the rebuild of Ship 1 stands, and `check-prepared` reported 0 misses |
| Production verification | sections 3 to 5 |
| `make smoke`, `make verify-web` | smoke 9/9 passed; verify-web: site, API and legacy API 200, legacy site 301 to the primary with path and query (20:10) |
| Schedulers resumed | not paused; all five read ENABLED at 20:10 |

## 2. Ship

`make ship`, Fri 12-11 19:58:32 to 20:01:56, exit 0:

- Cloud Build `704c23ff-1a94-44a7-9839-bacc48b0c604`: SUCCESS in 1 min 51 s.
- `statbotics-api` revision `statbotics-api-00059-mhg` serving 100% of traffic.
- `site_static: build DEIkw-IAEQy8sVABxMlKz staged, 126 own files (63 newly archived), 50
  carried from 1 earlier build(s)`; `wrangler deploy` uploaded 81 files (135 already
  uploaded), `statbotics-site` version `52dd2c76-21f8-4294-bf34-a1ee2bbbba0e`;
  `site_static: build DEIkw-IAEQy8sVABxMlKz shipped; 2 build(s) retained, 0 file(s) dropped`.

`make ship-check` against the site's address (20:01 to 20:07): `SHIP CHECK PASSED`, every
page ok, no `FAIL  hosting` line. Worker counts over the run: `statbotics-proxy` 44,
`statbotics-blob-proxy` 0 in 8 minutes (other visitors included; the page loads made no
request to the mirror's server).

**The previous-build check ran.** `builds.json` now lists two shipped builds
(`bY4b6DYjqId28TwE0Rax9` shipped 01:06:27 UTC, `DEIkw-IAEQy8sVABxMlKz` 04:01:54 UTC), and
50 files of the first are not in the second, so `hosting_problems` requested the first of
them, `/_next/static/bY4b6DYjqId28TwE0Rax9/_buildManifest.js`; it prints only on a failure,
and printed nothing. By hand (GET, 20:02), each answered 200 `text/javascript`,
`public, max-age=31536000, immutable`:

- `/_next/static/bY4b6DYjqId28TwE0Rax9/_buildManifest.js`
- `/_next/static/chunks/pages/_app-79b367264875b2a9.js` (Ship 1's `_app`)
- `/_next/static/chunks/102.0c120888021c3b24.js`
- `/_next/static/chunks/pages/team/%5Bteam%5D-9455c2837932eabc.js`

After the ship: `/teams` HTML is sent `public, max-age=14400`, names build
`DEIkw-IAEQy8sVABxMlKz`, and holds the head script (`__statboticsEarly`) and
`<link rel="preconnect" href="https://data-statbotics.popcornpenguins.com" crossorigin>`.
`/info`: `R2_MIRROR` `r2`, `LIVE_COPIES_ERROR` null, `MANIFEST_CONFLICTS` 0,
`TRAILING_YEAR` 2026 with its window open. `MIN=15 make pipeline-errors`: none.

## 3. Every page in a real browser

`playwright-cli`, Chromium, a new browser context per page (empty store and cache),
1400 x 1000, Fri 12-11 20:02 to 20:04. Each page was given its load, network idle and 3 s
more.

The data state at the time: no event of 2027 or 2026 is unsettled, so no event live copy
exists; 2026 is the trailing season with its window open, so its events are of a live year
and pages that do not know an event is settled probe it.

**Every page drew its content; none showed "Could not load this page's data"; no page had an
uncaught error (`pageerror`).** The only console errors were the browser's "Failed to load
resource: 404" for probed live copies of settled events (`live/event/2027caetb.bin`,
`live/event/2027casnf.bin`, `live/event/2026cancmp.bin`, `live/event/2026cur.bin`,
`live/event/2026cc.bin`), expected by design (D18, D22). No page made a request to the
mirror's server or to the old prepared-file address. The `/team/…` and `/match/…` pages
also ask The Blue Alliance for team photos and the match page embeds its video, as before
this build.

| Page | Drawn | Icons (drawn / squares) |
|---|---|---|
| `/` | listing and live sections | 15 / 15 |
| `/teams` | 2027 Insights, 10 rows | 10 / 10 |
| `/teams?year=2026` | 2026 Insights, 10 rows (4414, 254, 1323, 7769, 1690, 2056, 27, 2481, 1114, 125) | 10 / 10 |
| `/teams?year=2026&state=CA` | 2026, filters USA / California | 10 / 10 |
| `/teams?year=2026#bubble-chart` (tab clicked) | bubble chart | 150 markers drawn as cropped sheet cells |
| `/team/254` | 2027 season, EPA breakdown (no matches yet) | 1 / 1 |
| `/team/254/2026` | record, events, figures | 1 / 1 |
| `/team/254/2024` | record, events, figures | 1 / 1 |
| `/event/2026cancmp` | 2026 California Northern State Championship, 50 teams | 50 / 50 |
| `/event/2026cur` | Curie Division, 50 teams | 50 / 50 |
| `/event/2024casj` | Silicon Valley Regional, 42 teams | 35 / 42 (below) |
| `/match/2026cancmp_qm10` | summary 339 - 196 | none on the page |
| `/match/2024casj_qm1` | summary 38 - 45 | none on the page |
| `/events` | 2027, Upcoming Events (224) | none on the page |
| `/matches` | 2027 Upcoming tab (no matches yet in 2027) | none on the page |
| `/compare` | empty comparison, as with no teams chosen | none on the page |
| `/team/99999` | "Team not found" | none |

The 7 placeholder squares on `/event/2024casj` are teams 2035, 3189, 5027, 6918, 7413, 8404
and 9504: none has a cell in its 2024 sheet index, and none is in the old data-URI icon
files either. They have no icon.

**Icons sit beside the right teams.** On `/teams?year=2026`, for the first six rows, the cell
each icon square shows (its sheet and background position) was cropped from the sheet in
the page and compared with the team's icon from the old data-URI file
`icons/2026/{start}.bin`, both drawn at 40 x 40: the mean pixel difference was 0 for all six
(4414, 254, 1323, 7769, 1690, 2056), against 83 to 141 for each cell compared with the next
team's icon. In the screenshot, by eye: 254's orange flame, 1690 Orbit's blue square with
"1690", 2056's red gear and 27 Team RUSH's "RUSH" sit in their rows, and the same icons mark
254, 1690, 2056 and 27 in the bubble chart.

**Chart code loads with its tab.** Opening the Bubble Chart tab loaded 3 more script chunks
(33 before, 36 after), then the full 2026 season (`v2/team_years/2026.5bb5c25263a6.bin`,
from the browser's cache after the prefetch) and the sheet indexes and sheets of the parts
not yet held.

### Data requests per page, cold

Requests to the data address in order, with their status; icon sheet indexes and sheets
(`icon_sheets/{year}/{start}.bin` and `….webp`) are left out, as in the plan's table, and
every key ends in `.bin`. "Prefetch" marks the Teams page's full-season prefetch, also left
out of the plan's table.

| Page | Requests | Plan row |
|---|---|---|
| `/` | `home/listing`, `home/live` | `home`: same |
| `/teams` | `live/team_years/2027.limit=100.metric=epa`; prefetch `manifest`, `v2/team_years/2027.29b40cbaaca4` | `teams`: same |
| `/teams?year=2026` | `manifest`, `v2/team_years/2026.limit=100.metric=epa.e3e6d8e1b647`; prefetch `v2/team_years/2026.5bb5c25263a6` | trailing season through the index (D26), as `teams-2024` with `v2/` for `hist/` |
| `/teams?year=2026&state=CA` | `manifest`, `v2/team_years/2026.5bb5c25263a6` | `teams-filter`: same shape |
| `/team/254` | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.3d4c890707e6`, `live/event/2027caetb` (404), `live/event/2027casnf` (404), `v2/team/254.9e46d6cea04b`, `v2/event/2027caetb.e172b967e379`, `v2/event/2027casnf.37c565f6397e` | `team-254`: same shape; both of 254's 2027 events are not unsettled, so both are probed (404) and read through the index, as `2027bbb` |
| `/team/254/2026` | `manifest`, `v2/manifest/teams/0.3d4c890707e6`, `v2/team/254/2026.494274aa06d4`, `v2/team/254.9e46d6cea04b` | as `team-254-2024`, trailing season (D26) |
| `/team/254/2024` | `manifest`, `hist/3/team/254/2024`, `v2/manifest/teams/0.3d4c890707e6`, `v2/team/254.9e46d6cea04b` | `team-254-2024`: same |
| `/event/2026cancmp` | `live/event/2026cancmp` (404), `manifest`, `v2/event/2026cancmp.5bf9f7f6069b` | as `event-2027bbb` (live year, settled event, probed) |
| `/event/2026cur` | `live/event/2026cur` (404), `manifest`, `v2/event/2026cur.f2b959db5565` | as `event-2027bbb` |
| `/event/2024casj` | `manifest`, `hist/3/event/2024casj` | `event-2024casj`: same |
| `/match/2026cancmp_qm10` | `live/event/2026cancmp` (404), `manifest`, `v2/event/2026cancmp.5bf9f7f6069b` | as `event-2027bbb` |
| `/match/2024casj_qm1` | `manifest`, `hist/3/event/2024casj` | `match-2024casj_qm1`: same |
| `/events` | `manifest`, `v2/events/2027.6f4a336e0103` | no row |
| `/matches` | `manifest`, `v2/upcoming_matches.limit=20.metric=predicted_time.c0e1fdbceef2` | no row |
| `/compare` | `manifest`, `v2/teams/all.e994d00bac0d`, `v2/team_years/2027.29b40cbaaca4` | no row |
| `/team/99999` | `live/team_years/2027.part=10000`, `manifest`, `v2/manifest/teams/10000.1645808d88f6`, `v2/teams/all.e994d00bac0d` | no row; reads part 10000 and finds the team unlisted |

### In-site navigation

One context, Fri 12-11 20:08: `/teams?year=2026` → click 254 (`/team/254/2026`) → click
its first 2026 event (`/event/2026cc`) → open Qual Matches → click `/match/2026cc_qm1` →
back three times. Every step drew its page with no status line; one document load only (the
first). Data requests after the first page: team 254 `v2/manifest/teams/0`,
`v2/team/254/2026`, `v2/team/254`; event `live/event/2026cc` (404), `v2/event/2026cc`
(the index already held); match none; back to the event and the team none; back to the
Teams page `v2/team_years/2026.5bb5c25263a6`. The only console error was the expected 404
of the probe.

## 4. Reloads inside and after the minute

Five pages, each in its own new context: a cold load, a reload 30 s after it, a reload 61 s
after it (real time), Fri 12-11 20:05 to 20:07, repeated for `/team/254` at 20:08 with each
request's initiator. Requests to the data address, icon sheets left out; "(disk)" was
answered from the browser's cache and never reached the data address. No load showed the
status line.

| Page | Inside the minute | After the minute | Plan row (inside / after) |
|---|---|---|---|
| `/` | none | `home/listing`, `home/live` | `home`: none / the same two. **Same** |
| `/teams` | prefetch `manifest`, `v2/team_years/2027` (disk) | `live/team_years/2027.limit=100.metric=epa`; prefetch `manifest`, `v2/team_years/2027` (disk) | `teams`: none / the same. **Same** before content drawn; the prefetch asks for the index on every load |
| `/team/254/2024` | none | `manifest`, `v2/manifest/teams/0` (disk) | `team-254-2024`: none / none, after: `manifest`. **Same** |
| `/event/2024casj` | none | `manifest` | `event-2024casj`: none / none, after: `manifest`. **Same** |
| `/team/254` | none | `manifest` (head script), `manifest` (page), `live/team_years/2027.part=0`, `v2/manifest/teams/0` (disk) | `team-254`: none / `live/team_years/2027.part=0`, `manifest`, `live/event/2027aaa`. **Differs**, below |

## 5. Where the live site differs from the plan

- **`/team/254`, reloaded after the minute, asks for `manifest.bin` twice.** The head
  script requested the index early (no hint for `team/254`) but not the season part (its
  hint was current); the page then requested both the season part and the index itself
  instead of taking the early read. On the cold load the early index read was taken (one
  `manifest` request). The cost is one extra conditional request of the index on that load;
  nothing a visitor sees. The plan's suite test "each early read is used, and never
  requested twice" passes against the fakes; this case (a season-part hint current while
  the page still reads the part) is not one of its scenarios. It is of the same kind as the
  leftover the build's ledger already names (an event page reopened after its event
  settled sends one unused early request). Cause not traced further.
- **No event live copy is read anywhere**, because no event of 2027 or 2026 is unsettled
  now; every event of a live year is probed (404) and read through the index, which is the
  plan's path for a settled event. The live-copy path for an unsettled event
  (`event-2027aaa`, `event-2026ccc`) is not yet seen in production.
- **The current-season Teams page's full-season prefetch requests `manifest.bin` inside the
  minute.** The plan's table leaves the prefetch out; the request comes after content
  drawn and does not change the page.
- Everything else matched the table's rows or their shape.

Nothing a visitor could see as broken was found.
