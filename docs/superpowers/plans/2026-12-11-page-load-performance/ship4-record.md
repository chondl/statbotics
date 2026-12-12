# Ship 4: record

What was run and seen for Ship 4 of the
[page-load performance plan](../2026-12-11-page-load-performance-plan.md): intent reads
([design](../../specs/2026-12-12-intent-reads-design.md),
[review](../../specs/2026-12-12-intent-reads-review.md), PR 93). Times are Pacific, on
Sat 2026-12-12. Raw logs stayed in the session's scratch folder and are not committed. The
previous ship is in [ship3-record.md](ship3-record.md).

**Status: shipped at 97927ba** (second attempt, sections 5 to 10), build
`KjNTR9B5bPxvcMOBeNNm3`, Sat 12-12 09:40:52 to 09:44:16 PT. The first attempt, at db6ad55
(sections 1 to 4), stopped on a failed gate: two page tests of intent reads failed
intermittently. Nothing was deployed then.

Starting point: primary checkout on `cph-staging` at db6ad55 (PR 93 merged), equal to
`origin/cph-staging`, no uncommitted changes under `backend/` or `frontend/`.

## 1. Pre-deploy checklist (DEPLOY.md §2), as far as it went

| Item | Evidence |
|---|---|
| On the deploy branch | `cph-staging` at db6ad55, equal to `origin/cph-staging`, clean under `backend/` and `frontend/` (08:56) |
| Route still on the static site | `make site-route-show`: `statbotics.popcornpenguins.com/* -> statbotics-site` (09:00) |
| `make check-prepared` before the ship | 09:00: `0 unsettled event(s) in 2027, 2026`; settled `2027isde1` 404 then 404, second `HIT`; `275 team part(s) with icon files in 25 season(s)`; `8527 listed team(s), 8527 with team/{n}`; `check-prepared: 0 miss(es)` |
| All suites green | **No.** Section 2 |
| Shipped and everything after it | not done |

## 2. The gate

One-minute load 0.49 before the first run; nothing else heavy ran.

1. `make test` with a private uv cache, 08:56:40 to 08:58:58: `test-backend` 601 passed in
   6 s; `test-frontend` node tests, `tsc`, "No ESLint warnings or errors" in 5 s;
   `test-deploy` 39 tests OK; `test-pages` export 25.1 s, then
   `pages: 53 tests, 51 pass, 2 fail, 100.2 s`; `test: 137 s in all, FAILED`:
   - `a click while its intent read is in flight does not inherit that read's failure`:
     `no request matching (p) => p === key within 5000 ms` (the hover started no intent read);
   - `a failed intent read still leaves a working page`: `0 !== 503` (the last request for
     the file had no answer).
2. `make test-pages` again, to 09:01: `pages: 53 tests, 52 pass, 1 fail, 90.4 s`:
   `a failed intent read still leaves a working page`, assertion "the intent read was
   made": no request at the hover (expected `hist/3/team/6918/2024`).
3. `tests/pages/intent.test.mjs` alone, three times on the same test export (09:01 to
   09:03): 14 of 14, 14 of 14, then 12 of 14 with the same two failures as in run 1.

So the hover in those two tests starts no intent read in some runs: 4 failing tests in 5
runs of the two. The two tests share a shape that the passing hover rows do not: the hover
is made under `pageClock` with the link scrolled into view first (`pointAt`), and the
second test's `0 !== 503` follows the first test's failure, which leaves its `hold(key)`
unreleased. Believed, not shown: `pointAt` waits two animation frames for the scroll's
event, but with the page clock installed those frames are the fake clock's, not the
browser's, so the native `scroll` event can arrive after the pointer's `pointerover` and
end the dwell (a scroll is never intent). Whether the product can show the same order on a
real page (a scroll event landing just after a pointer moves onto a link) was not
examined.

## 3. Not done, waiting on a green gate

`make ship`, `make ship-check`, the smoke, the live behaviour checks in a real browser and
the three-arm measurement. The measurement script is written and ready, uncommitted:
`docs/superpowers/research/2026-12-11-page-load-performance/harness/after/intent.js`
(records to `harness/after/data/intent-<label>/`, which `git check-ignore` confirms is
ignored by the research folder's `data/` rule). It has not been run against the site.

## 4. Anything a visitor could see as broken (first attempt)

Nothing changed on the live site.

## 5. Second attempt: starting point and checklist

The cause of the failures was a product defect the tests exposed: a scroll event in the
80 ms after the pointer came to rest on a link ended the dwell. PR 94 (d2ad38b, merged as
97927ba) makes a scroll end a dwell only when it takes the link from under the pointer,
and makes the test helpers wait for the scroll event itself.

| Item | Evidence |
|---|---|
| On the deploy branch | `cph-staging` at 97927ba, equal to `origin/cph-staging`, clean under `backend/` and `frontend/` (09:38) |
| All suites green | `make test` with a private uv cache, 09:38:21 to 09:40:38: `test-backend` 601 passed in 6 s; `test-frontend` node tests, `tsc`, "No ESLint warnings or errors" in 3 s; `test-deploy` 39 tests OK in 1 s; `test-pages` export 30.3 s, `pages: 55 tests, 55 pass, 0 fail, 92.9 s`, 123 s; `test: 133 s in all`, exit 0. One-minute load 2.34 when it began (another session's work, ended during the run) |
| Frontend exports | the export inside `make ship` ended `postexport: 4 shells written under …/frontend/out/_shell` |
| Reviewed | [intent reads review](../../specs/2026-12-12-intent-reads-review.md): the must-fix (scrolling) and the six that could follow were done (6beba91); the defect behind the first attempt fixed in PR 94 |
| Shipped | section 6 |
| Route still on the static site | `make site-route-show` at 09:00: `statbotics.popcornpenguins.com/* -> statbotics-site`; the ship check at 09:44 to 09:50 ran against the site's address and saw the new build |
| `make ship-check` | section 7 |
| Code-live smoke | `make verify-event EVENT=2026cancmp` (09:44): Completed, 60 teams, 136 matches |
| Data rebuilt | not needed (no change to what the pipeline writes); `make check-prepared` (09:44): 0 misses, `8527 listed team(s), 8527 with team/{n}`, `0 unsettled event(s) in 2027, 2026`, settled `2027isde1` 404 then 404, second `HIT`, `275 team part(s) with icon files in 25 season(s)` |
| Production verification | sections 8 and 9 |
| `make smoke`, `make verify-web` | 09:44: smoke `OK: 9/9 checks passed`; verify-web: site, API and legacy API 200, legacy site 301 to the primary with path and query |
| Schedulers | not paused |

## 6. Ship

`make ship`, **09:40:52 to 09:44:16, 3 min 24 s**, exit 0. What its time was made of, as
far as the output shows: Cloud Build `a7c9c081-e64e-4509-b3b2-dc94cb2319d5` SUCCESS in
1 min 45 s; the static export "Done in 19.82s"; the upload 1.08 s for 31 files (203
already uploaded), the Worker 3.34 s and its triggers 1.10 s. The rest, about 1 min 14 s,
is the roll of `statbotics-api` and the build-archive steps, which print no times.

- `statbotics-api` revision `statbotics-api-00061-c2h` serving 100% of traffic.
- `site_static: build KjNTR9B5bPxvcMOBeNNm3 staged, 126 own files (13 newly archived), 68
  carried from 3 earlier build(s)`; `statbotics-site` version
  `b5d9eb8f-20df-466c-b63d-f27ff5ba605e`; `site_static: build KjNTR9B5bPxvcMOBeNNm3
  shipped; 4 build(s) retained, 0 file(s) dropped`.
- Live afterwards: the HTML of `/` names `"buildId":"KjNTR9B5bPxvcMOBeNNm3"`; `/teams` is
  sent `public, max-age=14400`.

## 7. Ship check

`make ship-check` against the site's address, 09:44:28 to 09:50:07: `SHIP CHECK PASSED`,
32 pages ok (among them `inactive team 4282`). Worker counts over the run:
`statbotics-proxy` 50, `statbotics-blob-proxy` 0 in 8 minutes (other visitors included).

## 8. Intent reads in a real browser on the live site

`playwright-cli`, Chromium, a new in-memory browser context for each script, 09:45 to
09:47, while the ship check ran in its own session. Requests to the data address were
logged by the page's request events. Source pages were 2011 events (outside the
measurement's seasons). Scripts and their output are in the session's scratch folder.

| Check | Seen |
|---|---|
| Desktop, 1400 x 1000, `/event/2011az`: rest the pointer 200 ms on `/team/1492/2011`, then click | `hist/5/team/1492/2011` requested during the rest; no team file requested after the click; the team page drew; no status line |
| Sweep the pointer across 10 team links in 661 ms (40 steps), then rest off every link | no request |
| Pointer resting on the team column, 6 wheel steps of 120 px, 350 ms apart | no request (the link first rested on had been read during the rest, before the wheel) |
| The fixed defect, form 1 (`/event/2011dc`): pointer comes to rest on `/team/768/2011`, the page scrolls itself 2 px 20 ms later, the same link stays under the pointer | `hist/5/team/768/2011` requested: the dwell did not end |
| The fixed defect, form 2 (`/event/2011ga`): 3 wheel steps of one row bring `/team/3149/2011` under the resting pointer, then the pointer moves 2 px on it | nothing during the wheel steps; `hist/5/team/3149/2011` requested after the 2 px move |
| Pointer moved onto `/team/1986/2011` on `/event/2011co` 252 ms after the address opened, while the page was still settling | requested |
| Phone (`--mobile`: 360 x 732, touch, coarse pointer), `/event/2011dmn`: 4 touch scroll gestures by touch events every 16 ms, each starting on a team link | the list scrolled 271 to 308 px each time; `pointercancel` 26 to 44 ms after `pointerdown`; no request; the address stayed |
| Phone, `/event/2011nh`: tap `/team/131/2011` | the team page drew ("record of 17-11-0 in 2011"); its file requested once; no status line |
| Console | no error and no warning in any script; no status line on any page visited |

A gesture made with Chromium's `Input.synthesizeScrollGesture` in the same phone context
did not scroll the page (scrolled 0 px, `pointerup` with no `pointercancel`): to the page
it was a touch held on a link and released, so each such gesture requested the link's
file, as the design means for a held touch. It is a property of the synthetic gesture in
this context, not of a scroll; the four real touch scrolls above sent no request.

## 9. Measurement: hover before the click on first visits

`harness/after/intent.js` (new), `direct`, 09:51:09 to 09:59:47 (one move made up at
09:59:40, below). One-minute load 0.30 before, 0.70 after; nothing else ran meanwhile.
Every data response came from San Jose (SJC). Records: `harness/after/data/intent-ship4/`,
72 files, ignored by git (`git check-ignore` names the research folder's `data/` rule).

Each move: a new browser context, a cold load of the source page (an event page for a move
to a team page, a team page of a team at that event for a move to an event page), the real
mouse moved onto a link in the main column and pressed. Destinations: past-season team
pages and regional or district event pages of 2012 to 2019, cycling through the seasons,
none named in an earlier campaign, the trace (2023) or earlier in this run. Arms, rotated
in order each slot, 12 slots: **a** click at once (pointer on the link 4 to 24 ms before
the click), **b** rest 150 ms (158 to 179 ms measured), **c** rest 300 ms (308 to 340 ms).
In event arm c, slot 9's attempts all found no unused event link on the source team pages;
it was made up as one extra move (`ONLY=event:c START_RUN=9`, destination `/event/2012oh`).

Every one of the 72 data responses was `cf-cache-status: MISS`. Each destination's file was
requested once (none again at the click); every page drew; no status line, no console
error. Results, click to content drawn, ms:

| page kind, arm | median | max | data arrived before the click | runs |
|---|---|---|---|---|
| team, a | 278 | 597 | 0 of 12 | 458, 199, 182, 291, 191, 280, 446, 241, 221, 597, 276, 282 |
| team, b | 153 | 480 | 0 of 12 | 223, 147, 93, 158, 160, 480, 186, 102, 158, 145, 148, 141 |
| team, c | 64 | 101 | 10 of 12 | 46, 87, 47, 77, 101, 60, 64, 72, 53, 70, 64, 58 |
| event, a | 274 | 782 | 0 of 12 | 226, 248, 590, 247, 782, 217, 281, 499, 259, 313, 267, 311 |
| event, b | 201 | 591 | 0 of 12 | 175, 231, 197, 174, 204, 211, 142, 162, 591, 347, 182, 263 |
| event, c | 70 | 326 | 8 of 12 | 209, 72, 67, 57, 63, 72, 326, 61, 65, 83, 94, 67 |

The data request (start to end) took a median 177 to 221 ms per cell (138 to 724 ms in
all); first byte a median 176 to 218 ms: the miss is the bucket read. In arm a the request starts
at the press, from 5 ms before to 13 ms after the click event.
In arm b it starts 69 to 86 ms before the click, in arm c 220 to 252 ms before. Content
drawn follows the data by a median 49 to 78 ms.

## 10. Anything a visitor could see as broken

Nothing found.
