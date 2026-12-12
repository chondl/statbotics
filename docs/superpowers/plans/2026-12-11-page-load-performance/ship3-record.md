# Ship 3: record

What was run and seen for Ship 3 of the
[page-load performance plan](../2026-12-11-page-load-performance-plan.md), on production:
the fix batch reviewed in [ship3-review.md](ship3-review.md) (PR 90). Times are Pacific;
clock times without a date are on Fri 2026-12-11. Raw logs stayed in the session's scratch
folder and are not committed. The earlier ships are in [ship1-record.md](ship1-record.md)
and [ship2-record.md](ship2-record.md).

What the ship contains: the pipeline writes `team/{n}` for every team `teams/all` lists
(3,869 inactive teams had none, so pages such as `/team/6631/2024` and `/team/8087/2024`
showed "Could not load this page's data"); season parts carry each event's unsettled
window (`event_windows`); a probe of an event's fixed-address copy no longer delays the
read through the index; the team page's early index read is used; a listed team whose
record cannot be read shows the status line; the ship check opens one listed inactive
team; Google Analytics is removed.

Starting point: primary checkout on `cph-staging` at 8f67bc0 (PR 90 merged), equal to
`origin/cph-staging`, no uncommitted changes under `backend/` or `frontend/`. The build
archive held two shipped builds (Ship 1's and Ship 2's).

## 1. Pre-deploy checklist (DEPLOY.md §2)

| Item | Evidence |
|---|---|
| On the deploy branch | `cph-staging` at 8f67bc0, pushed, clean under `backend/` and `frontend/` (23:08) |
| `make check-prepared` before the ship | 23:09: `MISS team/{n}: 3869 of 8527 listed team(s) have none, e.g. 0, 2, 3, 5, 6, 7, 9, 10, 12, 18`; `8527 listed team(s), 4658 with team/{n}`; `check-prepared: 1 miss(es)`, as the batch expects before its first full cycle. Everything else as at Ship 2 (`0 unsettled event(s) in 2027, 2026`; settled `2027isde1` 404 then 404, second `HIT`; `275 team part(s) with icon files in 25 season(s)`) |
| All suites green | `make test` with a private uv cache (23:09 to 23:10:54): `test-backend` 601 passed in 6 s; `test-frontend` node tests, `tsc`, "No ESLint warnings or errors" in 5 s; `test-deploy` 39 tests OK in 0 s; `test-pages` export for the fake address 28.4 s, `pages: 39 tests, 39 pass, 0 fail, 62.7 s`, 92 s; `test: 103 s in all`, exit 0 |
| Frontend exports | the export inside `make ship` ended `postexport: 4 shells written under …/frontend/out/_shell` |
| Reviewed | [ship3-review.md](ship3-review.md): the two must-fix items done before the merge (the missing record is the status line, 1e9b07b; the reprocess and `check-prepared` are part of this ship, section 3); items 3, 4, 6 fixed; item 5 left as the plan's "To tell the owner after the build" says |
| Shipped | section 2 |
| Route still on the static site | `make site-route-show`: `statbotics.popcornpenguins.com/* -> statbotics-site` (23:09) |
| `make ship-check` | passed after the reprocess, section 4 |
| Code-live smoke | `make verify-event EVENT=2026cancmp` (23:25): Completed, 60 teams, 136 matches. The same target at 23:15, during the reprocess, got no answer from the API within its timeout (the server answers nothing while it rebuilds, DEPLOY.md §3) |
| Data rebuilt | `make reprocess-curr-year`, section 3; `make check-prepared` 0 misses |
| Production verification | sections 4 and 5 |
| `make smoke`, `make verify-web` | 23:25: smoke 9/9 passed; verify-web: site, API and legacy API 200, legacy site 301 to the primary with path and query |
| Schedulers resumed | paused for the reprocess (23:14:36) and resumed (23:19:29); all five read ENABLED |

## 2. Ship

`make ship`, 23:10:58 to 23:14:32, exit 0:

- Cloud Build `cfd7a433-a647-4cbe-a051-d1c98b0f33bc`: SUCCESS in 1 min 37 s.
- `statbotics-api` revision `statbotics-api-00060-2t5` serving 100% of traffic.
- `site_static: build 8iRVoeg3vk_ryux7Kdo0b staged, 126 own files (5 newly archived), 55
  carried from 2 earlier build(s)`; `wrangler deploy` uploaded 23 files (198 already
  uploaded), `statbotics-site` version `da131756-f8b8-43a7-9c5d-1412378b488b`;
  `site_static: build 8iRVoeg3vk_ryux7Kdo0b shipped; 3 build(s) retained, 0 file(s) dropped`.

Right after the ship `/teams` was sent `public, max-age=14400` and named build
`8iRVoeg3vk_ryux7Kdo0b`; its HTML names neither `googletagmanager` nor `google-analytics`.

## 3. The reprocess

1. `make pause-cron` (23:14:36 to 23:14:41): all five schedulers paused.
2. `make reprocess-curr-year` (23:14:45): the edge answered 524 at 23:16:51 (expected,
   DEPLOY.md §5). The server's request log gives `GET 200 /v3/data/reset_curr_year` started
   23:14:46, latency 258.8 s: it ended 23:19:05, **4 min 19 s** in all. Pipeline log, in
   order: `2027 TBA` 1 min 19 s; the standing health warning `ca_team_without_half year=2027
   count=2`; `2027 Prune Teams`; `LIVE COPIES copied=11 deleted=0` (the 11 season parts;
   the top-100 copy was unchanged); `2027 Write Storage` 1 min 50 s; `2027 Write Snapshot`;
   `2027 Write Home Files`; then the team refresh (`Fetch TBA Teams`, `Fetch Teams +
   TeamYears`). The logs give no count of objects written; the 3,869 new team records are
   seen at the data address instead (`check-prepared` below). No `Traceback`, no
   `LIVE COPIES FAILED`; `MIN=30 make pipeline-errors` printed nothing.
3. `make resume-cron` (23:19:29): five schedulers resumed, all ENABLED.

`/info` afterwards: `R2_MIRROR` `r2`, `LIVE_COPIES_ERROR` null, `MANIFEST_CONFLICTS` 0,
`PARTIAL_SKIPPED` false, `TRAILING_YEAR` 2026.

`make check-prepared` (23:18:41): `8527 listed team(s), 8527 with team/{n}`;
`check-prepared: 0 miss(es)`; `0 unsettled event(s) in 2027, 2026`; settled event
`2027isde1` answers 404 then 404, second `HIT`; `275 team part(s) with icon files in 25
season(s)`.

The season part `live/team_years/2027.part=0.bin` now has the keys `event_windows`,
`start`, `team_years`, `unsettled`, `year`; `event_windows` holds 155 events, each
`[from, until)` in UTC milliseconds.

**Listed teams with no season at all.** Read from the data address after the reprocess
(every listed team's `team/{n}`): 89 of the 8,527 listed teams have a record with an empty
`team_years`, among them 0, 2, 3, 12, 18, 1074 and most of the 11,700 to 12,550 range (2027
rookies). The public API gives them no rookie year and no last active year (for example
`/v3/team/18`). `check-prepared` counts them as having a record (the file is there), and
their page draws "Team not found" with no status line (`/team/12` and `/team/18`, section
5): the known case of the plan's "To tell the owner after the build" and review item 5.

## 4. Ship check

`make ship-check` against the site's address, 23:19:34 to 23:25:07, after the reprocess:
`SHIP CHECK PASSED`, 32 pages ok, among them `inactive team 4282  /team/4282` (the listed
inactive team it chose at run time). Worker counts over the run: `statbotics-proxy` 34,
`statbotics-blob-proxy` 0 in 8 minutes (other visitors included; the page loads made no
request to the mirror's server).

## 5. Live pages in a real browser

`playwright-cli`, Chromium, a new browser context per address (empty cache and storage, so
the new HTML was read), 1400 x 1000, 23:25 to 23:33. Each address was given network idle
and 3 s more. Requests to the data address listed in order, icon sheets left out, every key
ending in `.bin`.

**No address showed "Could not load this page's data", none had an uncaught error, and
none made a request to `googletagmanager.com`, `google-analytics.com` or the mirror's
server.** The only console error was the browser's "Failed to load resource: 404" for the
probe of a settled event (`live/event/2026casnf`, `live/event/2026casnv`), expected by
design.

| Address | Drawn | Data requests |
|---|---|---|
| `/team/6631/2024` | Rocket Robotics, record 8-15-1 in 2024, EPA breakdown | `manifest`, `hist/3/team/6631/2024` |
| `/team/6631/2025` | record 6-18-0 in 2025 | `manifest`, `hist/5/team/6631/2025` |
| `/team/8087/2024` | Cougar Pride Robotics, record 14-12-0 in 2024 | `manifest`, `hist/3/team/8087/2024` |
| `/team/6631` | its last active season, 2025 (the address stays `/team/6631`); year menu: Summary, 2027 to 2022, 2020 to 2017 | `manifest`, `live/team_years/2027.part=6000`, `v2/manifest/teams/6000.{h}`, `v2/team/6631.{h}`, `hist/5/team/6631/2025` |
| `/team/8087` | its last active season, 2025, record 6-16-0 | as `/team/6631`, part 8000 |
| `/team/3319` (inactive) | last active season 2019, record 8-12-0 | as above, part 3000, `hist/3/team/3319/2019` |
| `/team/5448` (inactive) | last active season 2022, record 9-15-0 | as above, part 5000, `hist/3/team/5448/2022` |
| `/team/4282` (inactive) | drawn in the ship check | |
| `/team/18`, `/team/12` (listed, no season) | "Team not found" | `manifest`, part 0 part file, `live/team_years/2027.part=0`, `v2/team/{n}.{h}` |
| `/team/99999` (not listed) | "Team not found" | `manifest`, `live/team_years/2027.part=10000`, `v2/manifest/teams/10000.{h}`, `v2/teams/all.{h}` |
| `/team/254` | 2027 season, EPA breakdown, 4 Worldwide | `live/team_years/2027.part=0`, `manifest`, `v2/manifest/teams/0.{h}`, `v2/team/254.{h}`, `v2/event/2027caetb.{h}`, `v2/event/2027casnf.{h}`: no probe, no 404 |
| `/team/254/2024` | record 45-5-1 in 2024 | `manifest`, `hist/3/team/254/2024` |
| `/event/2024casj` | Silicon Valley Regional, 42 rows | `manifest`, `hist/3/event/2024casj` |
| `/event/2026casnf` | 38 rows | `manifest`, `live/event/2026casnf` (404), `v2/event/2026casnf.{h}` |
| `/match/2024casj_qm1` | summary 38 - 45 | `manifest`, `hist/3/event/2024casj` |
| `/teams` | 2027, 10 rows | `live/team_years/2027.limit=100.metric=epa`; prefetch `manifest`, `v2/team_years/2027.{h}` |
| `/` | listing and live sections, 15 rows | `home/listing`, `home/live` |

The year menu of `/team/6631` lists every season from the current one down to the team's
first, 2021 aside (no season was played), including seasons the team did not play (2027,
2026, 2020); the page draws the last season it played.

**`/team/254`, cold and reload after 61 s** (one context, 23:30:53): cold, the six requests
above, `manifest` once; reloaded 61 s later, `manifest`, `live/team_years/2027.part=0`,
`v2/manifest/teams/0.{h}` (the immutable team part file): **one index request, not two**.
The plan's row `team-254-settled` (no 2027 event is unsettled) gives the same cold list and,
after the minute, `live/team_years/2027.part=0` and `manifest`. Same.

**In-site move from `/team/254` to its event `/event/2027casnf`**, in the same tab: no data
request at all (the team page had already read the event's file), no probe, 40 rows drawn,
no status line.

**In-site move from `/team/254/2026` to `/event/2026casnv`** (23:32), where the event's file
is not yet held: the probe `live/event/2026casnv` and `v2/event/2026casnv.{h}` both started
94 ms after the click; the versioned file answered at 197 ms, the probe's 404 at 361 ms.
The read through the index no longer waits for the probe. The probe is still sent: the
past-season team page reads no season part, so the event's state is unknown, and the
review's ruling reads both copies for an unknown event.

## 6. Re-measurement

The research harness, `direct`, 7 runs per cell, 23:33:16 to 23:54:11
(`harness/after/campaign-ship3.sh`; records under the run label `ship3` in
`harness/after/data/ship3/`, 322 files, git-ignored by the research folder's `data/` rule:
`git status` does not list them). `uptime` before: one-minute load 0.47; nothing else ran
meanwhile (the `playwright-cli` browser of the live-page check stayed open but idle, and
was closed afterwards; an idle development server of another session stayed). Every response of every record came from Cloudflare's San Jose
location (SJC). One scenario was added to `harness/scenarios.js`: `team-6631-2024`.

Medians in ms, against the first evening campaign (Fri 12-11 20:24 to 21:54):

| case | Ship 3 campaign (range) | first evening |
|---|---|---|
| team 254 (2026) → event 2026casnv, in-site | 155 (131–286), 6 of 7 under 250 | 249 |
| `match-2024casj_qm1`, reload inside the minute | 152 (122–664), 5 of 7 under 250 | 314 |
| `team-254` cold / semi-warm / reload inside / reload after | 381 / 95 / 127 / 182 | 436 / 123 / 158 / 248 |
| `team-6631-2024` cold / semi-warm | 331 / 112 (reloads 149 / 203) | not measured |
| `home` cold / semi-warm | 269 / 130 | 346 / 145 |
| `teams-2027` cold / semi-warm | 294 / 124 | 368 / 128 |
| `teams-2026` cold / semi-warm | 342 / 102 | 385 / 130 |
| `event-2026casnf` cold / semi-warm | 381 / 115 | 391 / 130 |
| `event-2024casj` cold / semi-warm | 353 / 111 | 415 / 140 |
| `match-2026casnf_qm1` cold / semi-warm | 365 / 110 | 437 / 131 |
| `match-2024casj_qm1` cold / semi-warm | 346 / 120 | 406 / 140 |

Nothing regressed: every re-measured cell is faster than in the first evening campaign.
Part of that is conditions (the cold runs came about 20 s apart, so more edge copies were
current) and part, believed, the removal of Google Analytics; the two were not separated.
`/team/254` semi-warm loads and reloads now request nothing before content drawn and the
index once after it. In the team → event move the probe and the versioned file start
together; the page still waits for the probe's answer, so a slow 404 (206 ms in one run)
delays the draw. The slow match reload (664 ms) had a 247 ms frame in the store's read and
no analytics script.

[after-the-build.md](../../research/2026-12-11-page-load-performance/after-the-build.md) and
its [details](../../research/2026-12-11-page-load-performance/after-the-build-details.md)
were updated in place.

## 7. Anything a visitor could see as broken

Nothing found. The listed teams with no season at all (89) show "Team not found" though
search lists them: the known case, unchanged by this ship.
