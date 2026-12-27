# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Statbotics is an open-source data analytics platform for the FIRST Robotics Competition (FRC). It computes and serves **EPA (Expected Points Added)** ratings — a team performance metric in point units built on top of Elo — for all FRC teams, years, events, and matches from 2002 to present.

## Repository Structure

| Directory | Description | Details |
|-----------|-------------|---------|
| `backend/` | FastAPI server: fetches data from TBA, computes EPA, serves REST + site APIs | See `backend/CLAUDE.md` |
| `frontend/` | Next.js 13 frontend — the active, deployed website | See `frontend/CLAUDE.md` |

## Deploying & operating the staging mirror

This fork is deployed as a live mirror at **statbotics.popcornpenguins.com**
(the PRIMARY domain, in the Popcorn Penguins Cloudflare account). The site is
a static export of `frontend/`, hosted by Cloudflare as the assets-only Worker
`statbotics-site`; its pages read the prepared files from the R2 bucket
`statbotics-site` at data-statbotics.popcornpenguins.com. The mirror's server
is one backend Cloud Run service (`statbotics-api`), which runs the rebuild and
answers `/info` and the failure check; since the cutover of Fri 2026-12-25 the API Worker
(below) answers the public API at api-statbotics.popcornpenguins.com.
The former domain statbotics.iterativerefinement.com 301s there since
2026-08-29; api-statbotics.iterativerefinement.com stays up as a legacy alias
for API clients that may not follow redirects: its proxy forwards every request to the
primary API address. The old
frontend service and the two `blobs-statbotics` addresses serve no page; the
decommissioning (DEPLOY.md §11) deletes them.

The mirror's server is moving to Cloudflare
([the design](docs/superpowers/specs/2026-12-16-server-on-cloudflare-design.md)). The API
Worker `statbotics-api-worker` (`api-worker/`) answers the public API and the two page
exceptions at the test address api-test-statbotics.popcornpenguins.com and, since the
cutover of Fri 2026-12-25 (phase 3, the switch below set to `statbotics-api-worker`), at
both API addresses, from the row store: a SQLite Durable
Object (`main`, and `replay` for replayed match days) that the pipeline fills after each
publish with the rows that changed. In phase 3 the
routing switch `API_ADDRESSES_SERVED_BY` in `ship.env` says which Worker answers both API
addresses: `statbotics-proxy` (the server answers every request, as before) or
`statbotics-api-worker` (the API Worker answers the public API and the two page exceptions
from the row store, passes `/info` and the failure check through to the server, and
answers the pipeline's paths 404; the legacy proxy forwards to the primary API address).
The switch also picks the row store's send budget, `ROW_STORE_SEND_BUDGET_S`, which every
roll sets: 15 s a send at `statbotics-proxy`, 30 s at `statbotics-api-worker` (a tick's two
sends and one read of the tables hold the pipeline about 42 s and 72 s at most; DEPLOY.md §3,
"The send budget").
The server's own calls, Cloud Scheduler and the rig call the server's own `run.app`
address. `make ship` deploys the API Worker with everything else, points the primary API
address's route at the switch (`api-routes`) and checks both API addresses against it
(`legacy-forward-check`, `api-worker-check`); the row store's token is made by `make row-store-token`;
how to fill, replay, time and compare the row store is in DEPLOY.md §3, "The row store",
and the switch and its checks in DEPLOY.md §3, "The routing switch".
The match-day watcher (`backend/src/watcher/`, its starter `watcher-starter/`;
[the design](docs/superpowers/specs/2026-12-23-match-day-watcher-design.md)) is the process
that replaces the five-minute tick: it holds TBA's answers and computes the season every
30 s. Two switches, two names: **the routing switch** (`API_ADDRESSES_SERVED_BY`, which Worker
answers the API addresses) and **the writer switch** (`DATA_WRITER` in `ship.env`, `tick` or
`watcher`: which process writes production's data;
[the watcher-in-production design](docs/superpowers/specs/2026-12-24-watcher-in-production-design.md),
DEPLOY.md §1, "The writer switch"). Every `make ship` brings production to `DATA_WRITER`; the
switch record `watcher/writer_state.json` in the private bucket holds the actual state (absent,
a settled tick), and the ship's steps `writer-switch-prepare` and `writer-switch`, around the
roll, are the only writers of it. The Makefile derives the server's `WATCHER_RUNS` from
`DATA_WRITER` (`none` under `tick`, `starter` under `watcher`); under `starter` every writing
route and job entry refuses (`409 watcher-writes`). `DATA_WRITER` is `watcher` since the
writer switch of Sun 2026-12-27: the production starter `statbotics-watcher` runs production's
watcher in Cloudflare's containers, the server refuses every write and its five scheduler jobs
are paused, and the failure check judges the watcher's sources, the group the switch record
names. The match-day rehearsal runs a watcher of its own (DEPLOY.md §12, "The rehearsal's
watcher").
**You are on `cph-staging` — the fork branch that runs production** (the mirror),
and **all work happens on this branch by default. This is the primary checkout at
the repository root.** The only exception is preparing a minimal PR back to the
upstream maintainer, which happens on `cph-master` — checked out in the
`.worktrees/cph-master` worktree, never here. For how and when the mirror
recomputes EPA and re-ingests TBA data (the watcher, which runs while an event is in its
window and, on a day without play, when something changes at The Blue Alliance or a request
arrives; no page triggers a refresh),
see [`docs/superpowers/rig/DATA-REFRESH.md`](docs/superpowers/rig/DATA-REFRESH.md).

> **STOP — before ANY deploy or data rebuild, you MUST read
> [`docs/superpowers/rig/deploy/DEPLOY.md`](docs/superpowers/rig/deploy/DEPLOY.md)
> and use the [`Makefile`](docs/superpowers/rig/deploy/Makefile) beside it.** Do
> not hand-roll `gcloud`/Cloud Build commands — the Makefile targets (`make ship`,
> `make reprocess-curr-year`, `make reprocess-year YEAR=…`, `make smoke`, …) are
> the source of truth. Re-deriving these from scratch has burned time before;
> the docs exist so you don't.

> **`make ship` is the ONLY way to deploy. Every deploy is identical.** Never
> `gcloud builds submit` / `gcloud run deploy` / `wrangler deploy` by hand, and
> never ship one part because "only the backend changed" or "only the frontend
> changed" — `make ship` always builds the backend image, rolls the backend
> service, and builds and uploads the static site. It needs `gcloud` auth and
> `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` / `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`
> in the environment, and the checks run inside `make ship`. The component targets
> (`build-api`, `deploy-api`, …) are guarded and will refuse to run outside
> `make ship`; a deliberate partial deploy requires an explicit
> `ALLOW_PARTIAL=1` and a reason. Do not reason your way to a shortcut because
> a rebuild looks redundant — that judgment call is exactly what this rule
> removes. Rationale in DEPLOY.md §1.

- **Whoever merges ships at once.** A pull request merged into `cph-staging` is
  shipped by the one who merged it, with `make ship`, straight after the merge,
  so production never sits behind the branch with a change nobody watched go
  live. The weekly location workflow below is the one merge that waits for the
  next ship.
- **Typical workflow is autonomous:** build the feature, deploy it, and verify it
  in production **without asking the user for permission**. Shipping to the mirror
  is expected, not an escalation.
- **Merge your own PRs.** Do not wait for the user to review or merge. Open the
  PR, verify it, merge it (`gh pr merge <n> --repo chondl/statbotics --merge
  --delete-branch`), then pull the primary checkout so it does not drift.
- **A weekly job commits to `cph-staging` by itself.** Every Monday at 06:17 PT
  the GitHub workflow `.github/workflows/location-tables.yml` remakes the
  location tables and, when one changed, merges a pull request titled
  "Location tables changed at FIRST" (branch `bot/location-tables`, files under
  `backend/src/data/locations/`) without review. It does not ship. So commits
  on `cph-staging` that no session made, and a difference between
  `cph-staging` and what is deployed, are expected: the next `make ship`
  carries them out. Details in [backend/CLAUDE.md](backend/CLAUDE.md), "Teams
  and location".
- **You own correctness in production.** After deploying, adequately test the
  feature against the live mirror (API + a real browser load where relevant) —
  deploying the revision is not "done"; observing the feature work is.
- **Work a pre-deploy checklist every time.** Create the checklist from
  DEPLOY.md §2 as todos and complete each item, recording evidence, before
  calling a deploy finished.
- **`ship: failed (<step>)` is a real problem with the release; treat it so.**
  The verifying steps (`archive-check`, `files-check`, `ship-check`, `check-prepared`,
  `failure-check`) wait, bounded, for what a healthy release takes time to show
  (a new server instance's slow first answers, the new build reaching the home
  page) and retry a slow or refused read, so a passing slowness does not fail
  them; a missing file, a commit not served or a newly recorded failure does.
  Read the step's lines in the ship log and fix the cause; do not run the check
  again until it passes. The site is uploaded in two steps (DEPLOY.md §10, "The
  two-step upload"): `ship: failed (files-check)` means the new build's files were
  not served within the bound, so the new pages were not uploaded and the site
  still shows the previous build (the new server is already rolled). A ship that
  failed in `upload-pages` after its upload (at `shipped`) needs no repair by hand:
  the next `make ship` recovers by itself (DEPLOY.md §10, "A ship that failed
  after step two's upload"). The bounds and their evidence are in DEPLOY.md §1, "The
  checks inside make ship".

### Checking that the mirror runs well

When asked whether the system is running smoothly, read these, all from
`docs/superpowers/rig/deploy`:

- the failure check (`make failure-check`) and `/info` (`make info`);
- Sentry's unresolved issues (`make sentry-open`). Each is something wrong
  now: fix it, or resolve it in Sentry with a comment saying why (in the
  release that fixed it, where one did), so the list is empty when the mirror
  is healthy; name an owner for any left open
  ([the issue hygiene design](docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md));
- the run lines (`make runs`, `make sentry-recent-logs MIN=1440`);
- the API latency lines (`make api-latency`): each route family's latency, its
  4xx share (client errors, which send nothing to Sentry) and its 5xx share
  (server errors, each of which is a Sentry issue per route pattern and
  cause), and the slow-request and loop-stall lines; the API Worker's summary lines
  there are a lower bound (an isolate that ends loses its open interval), so its
  latency is judged from the complete `client-limits` lines (`make cutover-report`);
- the API Worker's limits (`make limits-table`): by Pacific day, the clients and
  requests at each `limits_state` (refused, queued, close, clear), the waits, the
  429s and the tickets dropped, then each client queued or refused, the rig's and the
  synthetic test's clients left out; and the real clients' slow requests by cause
  (`make slow-requests`: queued by the limits, reaching the client's queue object, queue
  time not told apart on older lines, the publish number, a whole-table sort, a deep offset,
  a first answer after a quiet spell, other);
- the leading-indicator notes `run-slow`, `memory-high`, `store-retrying` and
  `collection-backlog` (in `/info`'s failure record and in the run lines) and
  `api-slow` (in `/info`'s failure record, source `api`);
- the row store's note `row-store-behind` (rows a publish's budget left owed, or a
  complete send that left no time for the check, its log line saying which; expected for a
  publish or two after a ship, and at the 15 s budget through much of a busy match day,
  when most complete sends skip the check: DEPLOY.md §3, "The stop rule") and the run lines'
  `row_store_owed` and `row_store_owed_age_s` (the time since the entry that has owed
  longest last owed nothing, not the age of the oldest row owed): a live season's (or the teams table's)
  rows whose inputs changed, which every tick pays, are the failure `row-store-owed`
  after 15 minutes (subject `row_store/{year}/changed`); any other debt (a past season's,
  or rows rebuilt only for a release), which the season's publishes and the daily sweep
  pay, after 26 h (subject `row_store/{year}`); the tick's line gives
  `row_store_owed_read_s`, its read of the tables, and a publish's `row_store_plan_s` its
  fixed cost before its first call;
- the pages' notes `store-silent` (a page read past a visitor's browser store that
  did not answer), `stale-index-recovered` (a page read through an index older
  than its files, recovered) and `season-figures-mismatch` (an event or match page met an
  event file and a season figures file of two publishes and read the matching pair again;
  `make figures-mismatch` gives how often and the wait, by day), log lines of the pages
  project, never issues (in `make sentry-recent-logs`; each is at most one a browser a day,
  so a count that grows from day to day is the thing to chase);
- the data note `health-check-noted` (an event a health check names, such as
  one some of whose TBA match times the season's order did not keep: the check
  `match_order`, whose log line `MATCH ORDER <event> times_not_kept=<n>` gives
  the count) and any `health-check-failed`, whose `HEALTH FAIL` line names the
  check (`match_order` among them). A past season's failure on the checked-in list
  of known failures (`backend/src/data/known_health_failures.json`, matched key for
  key) is a `HEALTH KNOWN` line and `health-check-noted` instead; a key that
  differs fails again;
- a `tba-unavailable` note's log line, whose `cause` says whether The Blue Alliance
  took the request and answered too slowly (`slow-answer`) or no connection was made
  (`connection`), with `elapsed_s`.

For each note that stands, find its cause and fix it, or propose the change
needed before it becomes a failure. By the owner's decision the notes send no
mail, so this check is how they are heard. A test
(`backend/tests/test_documents.py`) keeps this paragraph naming the five
leading-indicator notes, the pages' three notes, the data note, the check
`match_order` and the commands.

## Tenet: pages read only static files

Set by the owner on Thu 2026-12-10 (community round 1, item 16); every design
starts from it.

- **A page of the site reads only static files served by Cloudflare**: the
  site itself and the prepared files in the R2 bucket (written by the
  pipeline through `backend/src/google/site_store.py`).
- **No page asks the mirror's server for data, and no page has a fallback
  to it.** A missing file is a defect: the page shows its status line and a
  test or the ship check fails.
- **No Cloudflare Worker runs on a request a page makes.**
- **The only exceptions are the filtered match boards of the Records page and
  the filtered Upcoming list of the Matches page**, which call the primary API
  address: the mirror's server, or the API Worker when the routing switch names
  it. They are a
  list of two in `frontend/src/api/serverExceptions.ts`, and a frontend test
  (`frontend/tests/guards.test.mjs`) keeps the list from growing.
- The public API is not a page and is outside the rule; it is answered by the
  mirror's server, which also runs the rebuild, or by the API Worker when the
  routing switch names it.

Outside the mirror, a page reaches only Sentry, The Blue Alliance (with the image host it
names), on the match page YouTube's player, on the event page Cheesy Arena's match
schedule templates on GitHub, and on every page Cloudflare's Web Analytics beacon (these
three added by the owner on Wed 2026-12-16, with no change for a visitor):

> **A page may send error reports to Sentry, may fetch a team's robot photo from The
> Blue Alliance and the image host it names, the match page may show the match's video
> in YouTube's embedded player, the event page's Simulation and SOS tabs may read match
> schedule templates from Cheesy Arena on GitHub, and every page runs Cloudflare's Web
> Analytics beacon. It sends nothing else to any outside service.** The page collector (`frontend/src/api/errorReports.ts`) is the only code that
> sends error reports; it reads no data from Sentry, and before the page's content is drawn
> it does nothing but keep an error for later. The robot photo helper
> (`frontend/src/utils.tsx`) is the only code that reads from The Blue Alliance. The match
> page's video (`frontend/src/pagesContent/match/[match_id]/video.tsx`) is the only code
> that loads YouTube's player, which loads its own scripts and the video from YouTube and
> Google. The event page's worker (`frontend/src/pagesContent/event/[event_id]/worker.ts`)
> is the only code that reads the schedule templates, from
> `raw.githubusercontent.com/Team254/cheesy-arena`; they are not in the store of prepared
> files because Cheesy Arena's licence does not clearly allow redistributing them. A
> frontend test (`frontend/tests/guards.test.mjs`) keeps each the only one. Cloudflare
> writes the Web Analytics beacon into every page it serves to a browser (a setting of the
> site's zone at Cloudflare; the export holds no such tag and no code of the site names it):
> a module script from `static.cloudflareinsights.com`, which reports the page's load to
> the site's own address `/cdn-cgi/rum`, answered by Cloudflare.

The guards: the declared list of prepared files
(`backend/tests/data/prepared_files.json`, checked against real publishes by
`backend/tests/test_rollover_rehearsal.py` and by the frontend's fetcher
tests), with its completeness per entity (an entry's `for_each` says the file
exists for every listed team or event, checked by
`backend/tests/test_declared_list.py`); the frontend import and `fetch(`
guards; the allowed-fallbacks list and its two fallback guards (section
[Fallbacks](#fallbacks)); and the checks inside `make ship`.

### Prepared files change only by adding

Owner's rule, Wed 2026-12-16
([requirements F12.6](docs/superpowers/specs/2026-12-11-no-fallbacks-design-requirements.md#releases-and-rollback)).
A tab open on an older build keeps running that build's code for the carry period (7 days
after its build's successor shipped, DEPLOY.md §10) while it reads files the newest
pipeline writes; a new page reads files written before the pipeline changed (past
seasons' settled files, files not yet rewritten, a browser's stored copies). Both
directions must hold for every prepared file:

- **Allowed:** adding a field; adding a file. Old code ignores what it does not know.
- **Not allowed while any retained build reads it:** removing or renaming a field;
  changing a field's type or meaning; changing a file's address or structure; removing a
  file.
- **Removing something:** (1) ship the code that stops reading it; (2) wait 7 days from the
  first ship of that code whose `shipped` step succeeded (the ship log's `site_static:
  build … shipped` line), with no ship of code that still reads it since (going back
  restarts the wait); (3) ship the writer without it. A rename is an addition, then every
  reader moved, then a removal.
- **A page that needs a new field** ships after the writer and after every file it reads
  carries the field, past seasons' included (DEPLOY.md §1, the two releases). The page
  never copes with a file lacking it: that would be a fallback.
- The pipeline's reads of its own published files (the Upcoming files read the other
  season's `events/{year}` and `event/{key}`) follow the same rule.
- Season-wide figures (the season object `year`, normalised EPAs, ranks and percentiles)
  move this way into files of their own, the season figures file `season_figures/{year}`
  and the team figures parts `team_figures/{year}.part={start}`
  ([the season-file design](docs/superpowers/specs/2026-12-23-season-file-design.md)): ship
  1 writes them beside the old fields and the fill writes past seasons', ship 2 moves the
  pages, and ship 3 drops the old fields from live seasons' files 7 days later (DEPLOY.md §1,
  "The season-file ships"). The rehearsal already writes as after ship 3
  (`SEASON_WIDE_FIELDS=left_out`, refused outside a rehearsal process); production's writers,
  the tick and a production watcher alike, are given no value and write what their release
  writes (the writer switch may come before ship 3).

## Fallbacks

The one firm rule for every change:

> **When something expected is absent, find out why and fix the writer.** Do not make
> the reader cope: no catch that carries on, no default for data that should be there, no
> second address. A degradation, keeping on in a reduced way when something is missing,
> is the owner's decision, written in the design document. When a fix seems to need one,
> stop, and ask the owner with the facts; do not ship it meanwhile. Every degradation the
> code keeps is on the allowed-fallbacks list
> (`backend/tests/data/allowed_fallbacks.json`), whose size a test pins.

**The review lens**, in every build's review brief:

> Does each change fix a cause or hide a symptom? For every new or changed catch,
> default, retry, skip or second address, name what is absent or failing, why, and where
> the failure stays visible: the status line, a failing check, the failure record or
> Sentry. A change that makes a symptom disappear without fixing why it happened is a
> finding.

**The brief line**, in every agent brief:

> When something expected is missing or failing, find out why and fix it where it is
> written; never add a fallback, default, catch or second address to make the symptom go
> away; a degradation is the owner's decision, not yours.

**The fallback guards.** Two tests flag every site that could carry on when something is
absent or failing, and fail on any flagged site the allowed-fallbacks list does not hold:

- `backend/tests/test_allowed_fallbacks.py`, by Python's syntax tree: an exception handler
  with no `raise` (or `sys.exit` with a message), and an environment read that cannot fail
  (`os.environ.get`, `os.getenv`, `os.environ.setdefault`) outside `backend/src/settings.py`.
  Its scope: `backend/src/**/*.py`, `backend/main.py`, `backend/matchday/**/*.py`,
  `docs/superpowers/rig/deploy/*.py`, `docs/superpowers/rig/smoke/**/*.py`,
  `docs/superpowers/rig/verify/**/*.py`, `backend/scripts/make_location_tables.py` and
  `backend/scripts/check_health.py` (test files left out).
- `frontend/tests/fallbacks.test.mjs`, by TypeScript's syntax tree: a `catch` block with no
  `throw` and a `.catch(` handler that does not throw inline, in `frontend/src/**`; `?? []`,
  `|| []`, `?? {}`, `|| {}` and a ternary to `[]` or `{}`, in `frontend/src/api/**`; and
  `process.env` read with a default, in `frontend/src/**`, `frontend/scripts/**` and
  `frontend/*.js`, outside `frontend/next.config.js`; and all three kinds in the API
  Worker's source, `api-worker/src/**`, where a setting read with a default is `env.X` or
  `this.env.X` with `??`, `||` or as a ternary's condition.

Three shapes are innocent and not flagged, each with a sample test in the Python guard: a
named not-found exception turned into an absent value (`except NotFound: return None`), an
HTTP error turned into its status in a rig script (`except HTTPError as e: return e.code`),
and a bounded retry that raises after its last try (`for … in range(n)` with a `raise`
after the loop). What no syntax rule sees (a plain `if x is None: continue`,
`.get(key, default)`, a raise on one branch only, `contextlib.suppress`,
`.then(ok, () => [])`, `|| true` in a Makefile, anything assembled at run time) is the
review lens's to find.

Each entry of the list is one line: `kept` (a designed degradation, with its condition,
where it stays visible, its test and the design section that decided it), `baseline` (not
yet classified; none is left after the one-address ship) or `unfixed` (M27's three
frontend sites). A flagged site awaiting the owner's decision is `unfixed` too, named with
its `condition` (what fails and what the visitor loses) and with `awaiting`, the link to its
section of
[the undecided degradations](docs/superpowers/plans/2026-12-15-no-fallbacks/undecided-degradations.md),
which the guard checks; its behaviour stays as it is until the owner decides. None is
awaiting since the owner kept the nine page sites on Tue 2026-12-15; the sites left
undecided are ones the guards do not flag.
A change that adds, removes or moves a flagged site updates its entries
(a moved line changes its `snippet`, a renamed function its `function`) and the guard's
`PINNED` counts. In a build of several units each unit edits only the entries of files it
owns and reports its counts, and the coordinator sets `PINNED` and the list's `"round"` at
each merge.

## Working Style

- **Ask before implementing.** When diagnosing a bug or unexpected behavior, ask clarifying questions before proposing or making a fix. Don't assume the most obvious explanation is correct — there may be intentional design reasons or missing context. Investigate first, present findings, then ask what the right fix is.
- **Suggest CLAUDE.md updates proactively.** When exploring the codebase to fix a task, if important architectural patterns, non-obvious behaviors, or gotchas are discovered, suggest adding them to the relevant CLAUDE.md file so they're available in future sessions.

## Backlog

Changes and ideas that are recorded but not yet designed or built are in
[the backlog](docs/superpowers/backlog.md). Add new ones there, and list it when the owner
asks what is waiting.

## Season Prep Checklist

When preparing for a new FRC season, update backend first, then frontend. Full file-by-file details are in each subdirectory's CLAUDE.md:

- **Backend** — see `backend/CLAUDE.md` → Season Prep
- **Frontend** — see `frontend/CLAUDE.md` → Season Prep
