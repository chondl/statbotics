# Ship 1 and the data rebuild: record

What was run and seen for Ship 1 of the
[page-load performance plan](../2026-12-11-page-load-performance-plan.md) (section
"Change-over"), on production. Times are Pacific, and every clock time in this record is on
Fri 2026-12-11. Raw logs stayed in the session's scratch
folder and are not committed.

Starting point: primary checkout on `cph-staging` at f719ccb (PR 88 merged), equal to
`origin/cph-staging`, no uncommitted changes under `backend/` or `frontend/`. The build
archive `gs://statbotics-staging-site/site-builds/` was absent (`gcloud storage ls`: no
objects), as the first ship needs. Before the ship the site's HTML was sent
`public, max-age=0, must-revalidate`, `/info` read `R2_MIRROR` `r2`, `TRAILING_YEAR` 2026
with its window open, `LIVE_COPIES_ERROR` null; `statbotics-api-00057-kgt` served 100%.

## 1. Pre-deploy checklist (DEPLOY.md §2)

| Item | Evidence |
|---|---|
| On the deploy branch | `cph-staging` at f719ccb, pushed, clean (Fri 12-11 17:02) |
| All suites green | `make test-backend` 595 passed in 7 s; `make test-frontend` node tests, `tsc` and lint pass in 8 s ("No ESLint warnings or errors"); `make test-deploy` 34 tests OK in 0 s. `make test-pages` is not part of Ship 1: its tests describe the new frontend |
| Frontend exports | the export inside `make ship` ended `postexport: 4 shells written under …/frontend/out/_shell` |
| Reviewed | [ship1-review.md](ship1-review.md): the must-fix (bracketed file names in the build archive) and defects 2, 3, 5, 6 fixed before the merge (commits 26fa273, b96936d); defect 4 left as is by ruling |
| Shipped | see section 2 |
| Route still on the static site | `make site-route-show`: `statbotics.popcornpenguins.com/* -> statbotics-site` |
| `make ship-check` | passed, see section 2 |
| Code-live smoke | `make verify-event EVENT=2026cancmp`: Completed, 60 teams, 136 matches; `/v3/year/2027` and `/v3/team/254` answer 200 |
| Data rebuilt | see section 3; `make check-prepared` in section 4 |
| Production verification | sections 2 to 4 |
| `make smoke`, `make verify-web` | smoke 9/9 passed; verify-web: site, API and legacy API 200, legacy site 301 to the primary with path and query |
| Schedulers resumed | see section 3 |

## 2. Ship

`make ship`, Fri 12-11 17:03:09 to 17:06:30, exit 0:

- Cloud Build `0809d3f4-6bd4-440f-8c8f-82f40d223197`: SUCCESS in 1 min 50 s.
- `statbotics-api` revision `statbotics-api-00058-4hn` serving 100% of traffic.
- `site_static: build bY4b6DYjqId28TwE0Rax9 staged, 113 own files (113 newly archived), 0
  carried from 0 earlier build(s)`; `wrangler deploy` uploaded 20 new files (133 already
  uploaded), `statbotics-site` version `def51dca-cd68-4e9d-997f-e07e0f99285c`;
  `site_static: build bY4b6DYjqId28TwE0Rax9 shipped; 1 build(s) retained, 0 file(s) dropped`.

`make ship-check` against the site's address: `SHIP CHECK PASSED`, all 31 pages ok (home,
lists, compare, the API page, and the event, match and team pages of 2027, 2026, 2025,
2019 and 2010). Worker counts over the run: `statbotics-proxy` 51, `statbotics-blob-proxy`
27 in 8 minutes (other visitors included; the page loads made no request to the mirror's
server). The first ship has no previous shipped build, so the carried-file request had
nothing to ask for.

By hand on the live site (GET and HEAD):

- `/teams`: 200, `cache-control: public, max-age=14400`.
- `/_next/static/chunks/polyfills-c67a75d1b6f99dc8.js`: 200,
  `cache-control: public, max-age=31536000, immutable`.
- API `/v3/year/2027` 200, `/v3/team/254` 200; `/info` `R2_MIRROR` `r2`,
  `LIVE_COPIES_ERROR` null.
- The new revision's first gate tick (Fri 12-11 17:10): `LIVE COPIES copied=1 deleted=0`
  (the top-100 file; the season parts did not exist yet). No full trailing rebuild followed
  the deploy (the snapshot was accepted), so the rebuild could start at once.

## 3. The data rebuild

In the plan's order, from Fri 12-11 17:12:40 (`make pause-cron`) to 19:40:35 (the end of
`make update-icons`): 2 hours 28 minutes, 26 jobs (one current-year reprocess, 24
`make reprocess-year`, one `make update-icons`). Every job ran to its end; none was retried.

1. `make pause-cron` (17:12:40): all five schedulers paused.
2. `make reprocess-curr-year` (17:12 to 17:14:32): `{"status":"success"}`, HTTP 200 (no 524).
   Logs: `LIVE COPIES copied=12 deleted=0`, `2027 Write Storage`, `2027 Write Snapshot`.
   The live copies of the 11 season parts answered 200 right after.
3. `make resume-cron` (17:14:49): five schedulers resumed.
4. `make reprocess-year YEAR=Y SERVICE_R2_MIRROR=r2`, one at a time, each to its end
   (`jobs execute --wait`; each recipe pauses and resumes the schedulers itself). The trailing
   window was open (it closes Mon 12-28 00:00), so 2026 ran first as a full trailing cycle,
   then 2025 down to 2002. 2021 is not a job: the pipeline skips that year (no season), and
   `check-prepared` leaves it out too.

   | Year | Ended | Seconds | Year | Ended | Seconds |
   |---|---|---|---|---|---|
   | 2026 | 17:22:50 | 464 | 2013 | 18:43:34 | 275 |
   | 2025 | 17:31:12 | 502 | 2012 | 18:49:43 | 369 |
   | 2024 | 17:38:54 | 462 | 2011 | 18:55:44 | 361 |
   | 2023 | 17:46:39 | 465 | 2010 | 19:00:29 | 285 |
   | 2022 | 17:54:44 | 485 | 2009 | 19:05:57 | 328 |
   | 2020 | 18:01:32 | 408 | 2008 | 19:10:02 | 245 |
   | 2019 | 18:08:55 | 443 | 2007 | 19:14:49 | 287 |
   | 2018 | 18:16:20 | 445 | 2006 | 19:18:36 | 227 |
   | 2017 | 18:21:13 | 293 | 2005 | 19:23:27 | 291 |
   | 2016 | 18:28:13 | 420 | 2004 | 19:27:24 | 237 |
   | 2015 | 18:33:54 | 341 | 2003 | 19:32:20 | 296 |
   | 2014 | 18:38:59 | 305 | 2002 | 19:36:56 | 276 |

   Every job exited 0 and logged its `REPROCESS_{Y}_COMPLETE` line. 2026 logged
   `TRAILING 2026 CYCLE COMPLETE full=1`. Every past season logged `YEAR EPOCH {Y} advanced`.
   Every season logged `ICONS {Y} … sheets=11`, `failed=0` where it fetched (2018 on). No
   `LIVE COPIES FAILED` line, no `Traceback` from a job. The only health warnings were the
   standing invariants (`ca_team_without_half` 2027, `live_event_past_end_not_completed`,
   `playoff_team_without_alliance` and `epa_pre_elim_mismatch` 2026), which come from the
   data and not from this build.
5. `make update-icons` (19:37:08): the edge answered 524 after about 2 minutes (expected,
   DEPLOY.md §5); the server finished at 19:40:35: `ICONS 2026 full=True … sheets=11
   failed=0`, `ICONS 2027 full=True … sheets=11 failed=0`.

Afterwards all five schedulers read ENABLED; `/info`: `R2_MIRROR` `r2`, `LIVE_COPIES_ERROR`
null, `MANIFEST_CONFLICTS` 0, `PARTIAL_SKIPPED` false. `make pipeline-errors` over the
rebuild shows one Traceback, `Event not found` at 18:56, from a mistyped event address used
during a page check (the API answers 500 for an unknown event, as before this build).

**The live site during the rebuild.** Pages were loaded in a real browser (`playwright-cli`)
after the trailing season, after the first three past seasons, and then about every four
seasons. Each check looked at the body text, the table rows and the status line "Could not
load this page's data":

| When | Pages | Result |
|---|---|---|
| 17:23 (after 2026) | `/teams?year=2026`, `/team/254/2026`, `/event/2026cancmp` | data drawn, no status line |
| 17:31 (after 2025) | `/teams?year=2025`, `/team/254/2025`, `/event/2025casf` | the same |
| 17:39 (after 2024) | `/teams?year=2024`, `/team/254/2024`, `/event/2024casj`, `/match/2024casj_qm1`, `/team/254`, `/` | the same |
| 18:02 (after 2020) | `/teams?year=2022` (1678, 1323, 1690, 254 at the top), `/team/254/2022`, `/event/2022casf`, `/team/254` | the same |
| 18:21 (after 2017) | `/teams?year=2018`, `/team/254/2018`, `/event/2018casj`, `/events?year=2017` | the same |
| 18:39 (after 2014) | `/teams?year=2015`, `/team/254/2014`, `/event/2014casj` | the same |
| 18:56 (after 2011) | `/teams?year=2012`, `/team/254/2011`, `/event/2011sj` | the same |
| 19:10 (after 2008) | `/teams?year=2009`, `/team/254/2010`, `/event/2010sdc`, `/team/254` | the same |

After the rebuild (19:52), `make ship-check` passed again (31 pages ok; `statbotics-blob-proxy`
0 invocations in 8 minutes) and `make smoke` passed 9/9.

## 4. `make check-prepared` and calibration

`make check-prepared` (Fri 12-11 19:41): `check-prepared: 0 miss(es)`;
`0 unsettled event(s) in 2027, 2026`; `settled event 2027isde1: live address answers 404 then
404, second answer cf-cache-status HIT`; `275 team part(s) with icon files in 25 season(s)`.

**Calibration, the 404 at the edge** (seen, Fri 12-11 19:41 to 19:46). GETs every 10 s of
`live/event/2026casf.bin`, a settled event no one had asked for: MISS, then HIT with `age`
10 to 176 s, then EXPIRED at about 186 s, then HIT again from `age` 10. Cloudflare keeps a
404 from R2 for 3 minutes at the edge location, as documented (interface 3.3). The 404 is
sent to browsers with `cache-control: max-age=14400` (the zone's Browser Cache TTL, the
same rewrite seen on `manifest.bin`). The live top-100 copy is likewise sent
`public, max-age=14400` to browsers, although R2 holds `max-age=60`. Pages that read live
copies with `cache: "no-cache"` revalidate whatever the browser was told.

**Calibration, the conditional write of the copy record** (seen, Fri 12-11 19:47). With the
mirror's R2 key from Secret Manager (never printed), a GET of `live/_record.bin` (ETag
`9ffe6dd0…`, 247 bytes), then two PUTs of the same bytes: `If-None-Match: *` answered
**412 PreconditionFailed**, `If-Match` on a wrong ETag answered **412 PreconditionFailed**.
A HEAD afterwards showed the same ETag and LastModified (03:17:59 UTC, 19:17:59 PT): nothing
was written. R2 honours both conditions the copy record relies on; the docstring of
`site_store.py` can move this from "believed" to "seen".

**The new files at the interface addresses** (GET, Fri 12-11 19:48), at
`data-statbotics.popcornpenguins.com`:

- `live/team_years/2027.part={start}.bin` for all 11 starts: 200, 31 to 71 KB each; part 0
  has keys `year, start, team_years, unsettled`, 322 rows, rows carry `event_keys`.
- `live/team_years/2027.limit=100.metric=epa.bin`: 200 with an ETag, 100 rows, carries
  `unsettled`.
- Past seasons' top-100 files through `manifest.bin`:
  `hist/3/team_years/2024.limit=100.metric=epa.bin` and
  `hist/4/team_years/2002.limit=100.metric=epa.bin`: 200, 100 rows, immutable. The trailing
  season's `v2/team_years/2026.limit=100.metric=epa.{hash}.bin`: 200, 100 rows.
- Sheet index `icon_sheets/2024/0.bin`: 200, `public, max-age=86400`, 266 teams, 32 columns,
  names `icon_sheets/2024/0.f291db737e30`; its image `….webp`: 200, `image/webp`,
  408,656 bytes, `public, max-age=31536000, immutable`.
- `live/_record.bin`: 200, `private, max-age=0`, 12 copies (the top-100 file and the 11
  season parts; no event is unsettled).

## 5. For the second ship

- The carried-file check of `make ship-check` had no previous shipped build to ask for at
  this first ship; Ship 2 is the first ship where it requests a file of this build
  (`bY4b6DYjqId28TwE0Rax9`).
- No event is unsettled now, so no event live copy exists, and the copy and delete of an
  event's live copy have not yet been seen in production.
- A sheet image is about 400 KB (2024, part 0, 266 icons): a page that draws icons from
  several team parts downloads that much per part, once a year per browser.
