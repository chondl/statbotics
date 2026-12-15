# Page-load performance build: ledger

The build of the ten decided changes in
[the page-load performance report](../../research/2026-12-11-page-load-performance/page-load-performance.md),
section 2.1. Times are Pacific.

## Plan of the build

1. Plan written by a sub-agent (Opus), reviewed once (Fable), findings folded in.
2. Units built in parallel worktrees (Opus), merged by the coordinator.
3. One review of the whole diff, sweep, full test suite, `make ship`, data rebuilds.
4. The shipped site measured with the research harness against the report's section 4.

Owner's instruction (Fri 12-11 15:38 PT): full implementation, ship, verify with
Playwright, no check-ins during implementation.

## Log

- Fri 12-11 15:40 PT: plan writer dispatched (Opus).
- Fri 12-11 15:59 PT: plan writer returned: plan and interfaces written (six units U1 to U6, two ships, decisions D1 to D28). Plan review dispatched (Fable), because the plan decides things the report did not.
- Fri 12-11 16:08 PT: plan review returned ([plan-review.md](plan-review.md)): 12 defects.
  Plan writer resumed to fold them in, with these rulings (the owner is not consulted
  during the build, by the owner's instruction):
  - Ruling R1: no fixed-address copy of `team/{n}`; it stays versioned behind the index,
    read beside the season part, never in front. A refresh copies only changed files.
  - Ruling R2: a fixed-address copy of an event exists only while it is unsettled; a page
    that does not know asks for the copy and the index at once.
  - Ruling R3: the home page's existing 60-second live refresh stays as built; to tell the
    owner after the build.
  - Ruling R4: the top-100 file is the first view only for the default view of the Teams
    page; no main-thread inflate of the full season until an action needs it.
  - Ruling R5: `team/{n}` on a past-season team page is settled.
  - Rulings R6, R7: shared files move into step 0; the review's other fixes are taken.
- Fri 12-11 16:16 PT: plan writer returned the revised plan (all 12 defects and rulings
  folded in). Known cost of ruling R1, to tell the owner: the current-season team page's
  cold load is derived as about 600 to 650 ms instead of 510 to 570. Integration branch
  `build/page-load` created in `.worktrees/page-load`; step 0 (shared files, plan
  commit) dispatched (Opus).
- Fri 12-11 16:19 PT: step 0 returned: commit 4e19c6c on `build/page-load`; frontend 205
  of 205 pass; backend 548 pass, 2 fail as the plan predicts (rollover rehearsal, until
  U1). Units U1, U5, U2, U6 dispatched (Opus), each in `.worktrees/plp-uN` on
  `build/plp-uN`, all under [unit-brief.md](unit-brief.md). U3 and U4 start from U2's
  skeleton commit; a background loop waits for it.
- Fri 12-11 16:21 PT: U2 skeleton commit 67cff6d seen; U3 and U4 dispatched (Opus) from it in `.worktrees/plp-u3` and `.worktrees/plp-u4`. Six units running.
- Fri 12-11 16:32 PT: U4 returned DONE (icons from sheets; 208 frontend tests; not yet
  seen in a browser). U5 returned DONE_WITH_CONCERNS (deploy commands ran only against
  fakes; carried builds add files to every upload, count against Cloudflare's per-version
  limit not measured); merged into `build/page-load`. U1 returned DONE_WITH_CONCERNS
  (586 backend tests pass); resumed to close a race between a reprocess job and the
  service on the live-copy record, because the rebuild runs in exactly that window.
- Fri 12-11 16:37 PT: U3 returned DONE_WITH_CONCERNS (220 frontend tests). U2 returned
  DONE (252). U1's race fix returned (conditional write of the copy record, commit
  01269c0, 591 backend tests; R2's 412 on a conditional put is believed from
  documentation, not yet seen on the account). U6 returned DONE_WITH_CONCERNS (29 page
  tests, 22 expected to fail until the join).
  U1 merged into `build/page-load` (d993674): backend 591 pass, frontend and deploy
  suites pass there. The default uv cache in the container is damaged; suites run with
  `UV_CACHE_DIR` set to a scratch folder.
  `build/page-load-2` created from it with U2, U3, U4, U6 merged, no conflicts.
  Ruling: Upcoming Matches, Noteworthy and the current season's events list are fresh
  while any event is unsettled (U2 had read them as settled).
  Ruling: the page suite's allow-list of four outside addresses is accepted.
  Dispatched: review of the Ship 1 diff (Fable, ship1-review.md) and the join (Opus).
- Fri 12-11 16:52 PT: Ship 1 review returned ([ship1-review.md](ship1-review.md)): one
  must-fix (the build archive cannot hold file names with brackets, so the first ship
  would stop after the backend rolled) and five that can follow. Fix agent dispatched
  (Opus) for defects 1, 2, 3, 5, 6, with a calibration of the gcloud commands against a
  scratch prefix. Ruling: defect 4 (404 answers take the header lifetimes) is left as is
  and told to the owner.
- Fri 12-11 17:00 PT: Ship 1 fixes returned (commits 26fa273, b96936d; deploy 34, backend
  595, frontend pass). The gcloud commands were calibrated against a scratch prefix and
  behave as the fake models. Left for Ship 2: move the gate's sync off the event loop
  (a silent R2 can hold it about 100 s per tick). Ship 1 goes out: PR of `build/page-load`
  to `cph-staging`, then `make ship` and the data rebuild.
- Fri 12-11 17:01 PT: PR 88 (Ship 1) merged into `cph-staging` (f719ccb); primary checkout pulled. Ship agent dispatched (Opus): checklist, `make ship`, ship check, the data rebuild, `check-prepared`; its record goes to [ship1-record.md](ship1-record.md). This ledger continues in the primary checkout and is committed with Ship 2.
- Fri 12-11 17:03 PT: the join returned DONE on `build/page-load-2`: page suite 30 of 30,
  frontend 271, every request-count row met. Its notes: Upcoming Matches and the current
  season's Noteworthy are always fresh (their files hold no windows); `react-csv` stays
  (removal needs an install step); every probed settled event logs a 404 in the console;
  the line-chart library now loads when a line chart is drawn. `cph-staging` (Ship 1)
  merged into the branch (bf17319). Review of the Ship 2 diff dispatched (Fable,
  ship2-review.md in the branch's worktree).
- Fri 12-11 17:15 PT: Ship 2 review returned: one must-fix and five that can follow; both
  frontend suites pass. Ruling: a settled copy is drawn at once only if it was last
  checked at or after its event settled; otherwise the page waits and draws once (a copy
  stored mid-event must not be shown days later with no request). Fix agent dispatched
  (Opus) for all six, the CSV address, and the gate's sync off the event loop.
  Ship 2 waits for the rebuild and for `make check-prepared` to pass.
- Fri 12-11 17:33 PT: Ship 2 fixes returned DONE (backend 596, frontend 281, deploy 34,
  page suite 32 of 32). Known leftover: an event page reopened after its event settled
  sends one unused request for the fixed-address copy from the head script. Resumed for
  one change: detect a sheet's load failure once per sheet, not with a hidden image per
  icon. Ship 1 and the rebuild still running.
- Fri 12-11 17:35 PT: icon probe change returned (203630b; frontend 283, page suite 32 of
  32). Coordinator's sweep of the whole diff: no new production environment reads, no
  stale names in code, one machine-specific scratch path replaced in documents (this
  also touched the same path in older documents and two older evidence scripts).
- Fri 12-11 19:53 PT: Ship 1 and the rebuild returned DONE ([ship1-record.md](ship1-record.md)):
  shipped Fri 12-11 17:03 to 17:06 PT; ship check and smoke pass; 26 rebuild jobs, 2 h
  28 min (17:12 to 19:40 PT), no retries; `check-prepared` 0 misses; old frontend's pages
  worked throughout. Seen on the account: a 404 from the bucket is kept about 180 s at
  the edge; R2 answers 412 to the conditional write. One icon sheet is about 400 KB
  (2024, team part 0): to tell the owner. Next: full gate on `build/page-load-2`, PR,
  Ship 2.
- Fri 12-11 19:56 PT: full gate on `build/page-load-2`: backend 596, frontend, deploy, page suite all pass, 77 s in all. PR 89 (Ship 2) merged into `cph-staging` (70bca17); primary checkout pulled. Ship 2 agent dispatched (Opus): checklist, gate, `check-prepared`, `make ship`, ship check, and a real-browser pass over the live pages; record to ship2-record.md.
- Fri 12-11 20:15 PT: Ship 2 returned DONE_WITH_CONCERNS ([ship2-record.md](ship2-record.md)):
  shipped Fri 12-11 19:58 to 20:02 PT; ship check (with the previous-build check), smoke
  and `check-prepared` pass; every page drew its content in a real browser with no
  status line; icons pixel-identical to the old files for six teams; cold request counts
  match the plan's table. Differences seen: `/team/254` reloaded after the minute asks
  for the index twice; the Teams page's full-season prefetch asks for the index inside
  the minute (after the page has drawn). No event is unsettled, so that path was not
  seen live. Measurement of the shipped site dispatched (Opus): the research harness,
  before against after, report to `research/…/after-the-build.md`.
- Fri 12-11 20:44 PT: during the measurement the REST documentation page (a frame of the API server) drew nothing in 45 s on one run. Coordinator sampled the API: two requests of 12 to 13 s, then 50 of about 0.15 s. Looks like an instance starting; to confirm from the service logs after the measurement, and to compare start-up time with the revision before the build.
- Fri 12-11 21:08 PT: API check returned ([api-startup-check.md](api-startup-check.md)): the two slow answers came from the daily blob clean-up (`/v3/data/gc_blobs`), which blocks the server event loop for about 11 minutes each night from 20:30 PT and is then killed. It predates the build (same on Wed 12-09 and Thu 12-10). Not fixed here: outside this build; to tell the owner with the smallest fix (make the handler a plain `def`).
- Fri 12-11 22:04 PT: measurement returned (research folder, after-the-build.md): every
  case the design expected under 250 ms is under it at the median except the past-season
  match reload inside the minute (314 ms, analytics script on the main thread) and
  team → event in-site (249 ms, the probe's 404 is waited for before the versioned file
  is read, against ruling R2). Cold medians 346 to 447 ms (before 640 to 1,264);
  semi-warm 123 to 145 ms; repeat 66 to 87 ms. All runs answered from San Jose.
  Fix round dispatched (Opus) on `build/page-load-3`: the probe must add no stage, and
  the team page's early index read must be used (no second index request).
- Fri 12-11 22:15 PT: owner reported `/team/6631/2024` showing "Could not load this
  page's data"; coordinator reproduced it (also `/team/6631/2025`; four other past-season
  team pages load). Added to the fix round as its first item, with a count of affected
  teams and a page-suite case.
- Owner's decision: Google Analytics (`gtag/js`, in the code since upstream) is removed
  from the mirror; Cloudflare Web Analytics stays. Added to the fix round; the page suite
  must fail on any request to the Google Analytics addresses.
- Fri 12-11 22:40 PT: owner reported a second failing page (`/team/8087/2024`) and
  objected to the fix agent's page fallback (commit 70ae8f8). Coordinator read the live
  data: `team/{n}` exists for 4,726 of 8,527 listed teams; the past-season files exist;
  the count predates the build and the old code failed the same way. Fix agent
  redirected: root cause in the pipeline, every listed team gets its record, a contained
  test and a `check-prepared` line, the page fallback removed. Owner: no rush, one
  batch.
- Owner asked for an audit of fallbacks introduced since the mirror was created. Audit
  agent dispatched (Opus, read-only): report to
  `docs/superpowers/research/2026-12-11-fallback-audit/fallback-audit.md`.
- Fri 12-11 22:45 PT: fix batch returned DONE on `build/page-load-3` (backend 599,
  frontend 292, deploy 36, page suite 38 of 38, 86 s in all).
  Cause of the failing team pages: `team/{n}` was rendered only for teams with a
  current-season record (`_team_render_set`, since upstream); pages used to get the other
  3,869 teams from the server, a fallback removed by PR 83 on Fri 12-11, so those pages
  have failed since then, before this build. Fixed in the pipeline (cdef91a), guarded by
  the rehearsal and `check-prepared`; the page fallback is replaced (b9e1287). After the
  ship, `make reprocess-curr-year` writes the 3,869 records once.
  Probe no longer delays the read through the index (adb9c5d); the team page's early
  index read is used; Google Analytics removed (b9ff67d). Left: one unused early request
  on an event page reopened after its event settled.
  Review of the batch dispatched (Fable, ship3-review.md), first question: no fallback
  in place of a cause.
- Fri 12-11 22:47 PT: fallback audit returned (research/2026-12-11-fallback-audit/fallback-audit.md, not committed): 32 fallbacks mask a defect, 14 designed degradations, 15 change-over shims, across 442 commits since the fork. Opened for the owner. It has not had a document review yet.
- Fri 12-11 22:52 PT: review of the fix batch returned (ship3-review.md on the branch):
  all four changes fix a cause; two must-fix (the yearless team page shows "Team not
  found" where the status line belongs when `team/{n}` is missing, which is why no guard
  caught the missing records; nothing in `make ship` writes the 3,869 files, so
  `reprocess-curr-year` and `check-prepared` are part of this ship) and four that can
  follow. Ruling: an unsettled event's file is not transferred twice: known unsettled
  reads the fixed-address copy only, known settled the index only, unknown both.
  Fix agent resumed for items 1, 3, 4, 6; the ship check opens one listed inactive team.
- Fri 12-11 23:00 PT: owner asked for the recommendation on fallbacks as a spec to review in the browser, then a workflow to implement after review. Spec writer dispatched (Opus) in `.worktrees/no-fallbacks` (branch `spec/no-fallbacks`): `docs/superpowers/specs/2026-12-11-no-fallbacks-design.md`, with choice sections for the way back and for how hard a publish failure fails. Adversarial review follows before the owner reads it. No plan and no code until the owner approves.
- Fri 12-11 23:00 PT: review fixes returned (1e9b07b; backend 599, frontend 293, deploy 39, page suite 39 of 39). The ship check now opens one listed inactive team chosen at run time; run read-only against production it fails on a team with no record, as it should until the records are written. Ruling: the current-season team page must know each event state exactly from its first-stage data (the season part carries it), so a settled event in an open season costs no probe and no added stage; fix agent resumed for that.
- Fri 12-11 23:08 PT: last fix returned (533ff00: season parts carry `event_windows`, about 3% larger; backend 601, frontend 294, deploy 39, page suite 39 of 39). Full gate on the branch 73 s. PR 90 merged into `cph-staging` (8f67bc0); primary checkout pulled (its now-merged local document copies are in a git stash). Ship 3 agent dispatched (Opus): ship, `reprocess-curr-year`, `check-prepared`, ship check, live pages (6631, 8087), re-measurement, update of after-the-build.md; record to ship3-record.md.
- Fri 12-11 23:15 PT: spec writer returned DONE_WITH_CONCERNS: spec written in `.worktrees/no-fallbacks` (547 lines, three choice sections: the way back; how hard a publish failure fails; who hears of a failure between ships). Two adversarial reviewers dispatched: code-grounded (Fable) and outside systems and failure modes (Opus). The owner sees the spec after their findings are folded in.
- Fri 12-11 23:24 PT: both spec reviews returned (13 defects on outside systems and failure modes; 15 code-grounded; all 61 audit items mapped). Spec writer resumed to fold them in, with rulings on: detecting a cycle that never ran, the first ship staying green, a workable and pinned list of allowed fallbacks, disjoint units, and one operator-approved calibration on Cloud Run.
- Fri 12-11 23:38 PT: owner asked why more fallbacks are not fixed by this work; spec writer told that fixing is the default and anything not fixed goes in one table with a concrete reason. Revised spec returned (814 lines): 43 of 61 items fixed or removed, 14 designed degradations stay, 3 remain (M27, C12, C13); three choices; one operator-approved step. Document review dispatched (Fable) before the owner reads it.
- Fri 12-11 23:50 PT: spec revised after the reader review (main 627 lines, details 437); both files render, links resolve. Committed on `spec/no-fallbacks` with the audit and the three reviews; draft PR 91 opened; spec opened in the owner browser. Second and last reader check dispatched (Fable). No plan and no code until the owner approves the spec.
- Fri 12-11 23:59 PT: Ship 3 returned DONE ([ship3-record.md](ship3-record.md)): shipped
  Fri 12-11 23:11 to 23:15 PT; `reprocess-curr-year` 23:15 to 23:19 PT; `check-prepared`
  0 misses with 8,527 of 8,527 listed teams holding a record; ship check (32 pages,
  including an inactive team), smoke pass; schedulers resumed. `/team/6631/2024`,
  `/team/6631/2025`, `/team/8087/2024` draw. No request to Google Analytics.
  Re-measured (7 runs per cell, Fri 12-11 23:33 to 23:54 PT, all from San Jose):
  team → event 155 ms (was 249); past-season match reload inside the minute 152 ms (was
  314); `/team/254` cold 381, semi-warm 95, reload inside 127, reload after 182 ms.
  To tell the owner: 89 listed teams with no season show "Team not found"; `/team/6631`
  draws its last season without changing the address, and its year menu lists seasons
  the team did not play; a past-season team page still probes an event of the trailing
  season. Document review of after-the-build.md dispatched (Fable).
- Sat 12-12 00:03 PT: spec final pass returned (0e357cb on `spec/no-fallbacks`, pushed; main 694 lines, details 485); both reviews rounds done. Reopened for the owner. Open in it: GitHub mailing on a failed scheduled workflow is believed, not checked.
- Sat 12-12 00:10 PT: document review of after-the-build.md returned (blockers: improvement claims without their conditions; a 249 ms median called a miss; "probe" undefined); writer applied all findings (main 274 lines, details 371). Records and reports committed by PR.
- Sat 12-12 07:28 PT: owner recorded a Chrome trace of in-site moves between 2023 team and
  event pages (kept in `traces-inbox/`, not committed). Analysis: team pages median 261 ms,
  maximum 461 ms (9 moves); event pages median 244 ms, maximum 511 ms (3 moves); the one
  data request is 79% of the delay, every one a cache miss at the edge read from the
  bucket (132 to 446 ms to first byte; hits 24 to 79 ms); a return visit 78 ms. The
  double download of icon sheets in the trace came from DevTools' "Disable cache" box,
  which the owner confirmed was ticked.
- Sat 12-12 07:55 PT: owner's decision: add intent reads (start a destination's data
  request on hover dwell, pointer or touch down, or focus). Built as a bounded change on
  `build/intent-prefetch` (Opus), with a short design document, one review of the whole,
  the gate and a ship. Owner's note, not acted on: an instance behind Cloudflare's cache in
  place of the bucket may come later, for live events, to avoid constant writes to R2.
- Sat 12-12 08:00 PT: coordinator checked read-only: the R2 bucket is in western North
  America; 14 uncached past-season team files each missed at San Jose with 193 to 298 ms to
  first byte on a new connection (a file that does not exist: 129 ms). The miss cost is
  the bucket read itself and cannot be tuned by moving the bucket.
- Sat 12-12 08:12 PT: intent reads returned DONE on `build/intent-prefetch` (design
  ba6d6eb, code 27ebae8, page suite 0e3c9a6; backend 601, frontend 308, deploy 39, page
  suite 46 of 46). Dwell 80 ms; one intent read per destination per 60 s; at most 2 in
  flight; none under save-data or a slow connection. Review of the whole dispatched
  (Fable).
- Sat 12-12 08:21 PT: review of intent reads returned: no hidden failure, the reshaping of first reads sound; one must-fix (scrolling starts intent reads: 9 requests in 10 touch-scroll gestures, 6 in 8 wheel steps, measured with the fakes) and six that can follow. Rulings: scrolling and tabbing start nothing; the in-flight bound counts requests; a click during a failed intent read makes its own request. Builder resumed for all seven.
- Sat 12-12 08:41 PT: intent reads fixes returned (6beba91; 53 of 53 page tests), but the
  coordinator's gate after merging `cph-staging` failed in the page suite; builder resumed
  to find the cause (a flaky row is a defect to fix at its cause).
- Owner's directions on the fallbacks spec (nothing approved yet): (1) retire and
  decommission the way back at Google Cloud entirely; (2) no special rollback mechanism:
  record each release's git commit, keep a deploy fast (under 5 minutes), and roll back
  by redeploying an earlier commit. Facts read by the coordinator: `make ship` took 3 min
  21 s, 3 min 24 s and 3 min 34 s on Fri 12-11; no release records its git commit today;
  the deploy refuses to build from anything but a clean `cph-staging`. Spec writer resumed
  for a complete revision; a fresh adversarial review follows.
- Sat 12-12 08:51 PT: complete revision of the fallbacks spec returned (de78672 on `spec/no-fallbacks`; main 765 lines, details 537): the way back is decommissioned as part of the design; rollback is `make rollback RELEASE=<commit>` (a restoring commit through a pull request) then `make ship`, about 4 min 30 s by its figures; every release records its commit. Two fresh adversarial reviewers dispatched (Fable code-grounded, Opus outside systems), neither shown the earlier reviews.
- Sat 12-12 08:56 PT: the page-suite failure was a race in a test helper (page clock paused at a time already past), fixed without loosening a test (7060f6d); the gate passed three runs in a row. PR 93 (intent reads) merged into `cph-staging` (db6ad55); primary checkout pulled. Ship 4 agent dispatched (Opus): ship, checks, live behaviour checks, and a three-arm measurement of first visits (no hover, 150 ms, 300 ms); record to ship4-record.md.
- Sat 12-12 09:03 PT: both fresh reviews of the revised spec returned (15 code-grounded, 13 and more on outside systems); the spec is not ready for the owner. Ruling: simplify. Rollback is a plain revert through a pull request, the ordinary gate and the ordinary ship, with no special command; mechanisms the reviews show to be fragile are deleted, not patched. Writer resumed. Outside this work and urgent: the weekly location workflow is expected to fail on its first scheduled run, Mon 12-14 06:17 PT.
- Sat 12-12 09:04 PT: Ship 4 returned BLOCKED: nothing deployed. The gate failed in the page suite at db6ad55 (two intent tests, intermittent: a hover that sometimes starts no read). The live site still serves the third ship. Builder resumed on `build/intent-tests` to prove the cause, answer whether a real visitor can meet the same order of events, fix it without retries or longer waits, and show stability under load (15 runs of the intent tests, 3 full gates).
- Sat 12-12 09:15 PT: owner: rollback must be incredibly simple, one release back only; anything else is fix and ship again. Spec revised to that and to both fresh reviews (38c04cd), then trimmed after the coordinator read the rollback section (406db91; main 677 lines, details about 580): a release records its commit in the build and in one release-list entry; going back is a revert through a pull request and `make ship`; one rule (the previous release can live with what the new one wrote). Reopened for the owner; nothing approved. The simplified version has not had a fresh adversarial review.
- Sat 12-12 09:30 PT: owner: move the old-style icon files out of Google storage, to GitHub or to Cloudflare kept for good. Spec updated (1004e02; main 698 lines): 275 files, 37.8 MB, already copied byte for byte in R2; R2 chosen (the pipeline already holds its key; the server has no way to write to GitHub; daily rewrites would grow git history). Owner asked for an adversarial review after the simplification: two fresh reviewers dispatched on 1004e02 (Fable code-grounded, Opus outside systems), told to report missing safety and also needless mechanism.
- Sat 12-12 09:38 PT: intent-tests fix returned (d2ad38b on `build/intent-tests`): the intermittent failure was a real product defect, a scroll event landing in the 80 ms after the pointer rests on a link ended the dwell; fixed in the product (a scroll ends a dwell only when the link under the pointer changed) and in the test helpers (wait for the scroll event itself). Intent tests 15 of 15, gate 3 of 3, part under CPU load; page suite 55 of 55. PR 94 merged (97927ba). Ship agent resumed from step 1.
- Sat 12-12 09:44 PT: both fresh reviews of the simplified spec returned (11 code-grounded, 13 on outside systems). Rulings: the timed part of a ship ends at live and builds both halves before rolling either, the checks follow; the release record is one commit field in the existing list of shipped builds; the icon deletion from Google storage waits one release; a refused snapshot starts a full cycle in the first release; the start-up calibration on production, a branch-comparing test and two guards are deleted. Writer resumed; the spec re-bases on 97927ba.
- Sat 12-12 09:53 PT: reviews of the simplified spec folded in (7daafa5 on `spec/no-fallbacks`; main 697 lines, details 594; re-based on 97927ba). Coordinator read the rollback section (36 lines) and render-checked both files; reopened for the owner. Nothing approved. No further review round is planned unless the owner asks.
- Sat 12-12 10:02 PT: Ship 4 returned DONE ([ship4-record.md](ship4-record.md)): intent reads live; `make ship` Sat 12-12 09:40:52 to 09:44:16 PT (3 min 24 s); build id KjNTR9B5bPxvcMOBeNNm3; gate, `check-prepared`, ship check and smoke pass; live behaviour as designed. Measured (72 first-visit moves, all cache misses, San Jose), click to displayed, median (max) ms: team pages 278 (597) clicking at once, 153 (480) after a 150 ms rest, 64 (101) after 300 ms; event pages 274 (782), 201 (591), 70 (326). Records and the report section committed by PR.
