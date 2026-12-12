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
