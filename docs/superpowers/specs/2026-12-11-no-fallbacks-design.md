# No fallbacks: fix the masked defects and stop new ones

Written Fri 2026-12-11 (Pacific) from [the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md).
The audit found, in the mirror's changes, 32 fallbacks that mask a defect, 14 designed
degradations and 15 change-over shims, in ten recurring patterns. This design fixes the cause
of every masking fallback it can, removes every shim whose transition is over, retires the old
frontend service in Google Cloud, records the git commit of every release so that a rollback
is an ordinary revert and ship, makes failures visible where nobody sees them today (including
work that never ran), and adds guards so that coding agents, who make almost every change
here, stop adding new fallbacks. Nothing here is built. The work starts from `cph-staging` at
`97927ba`.

This document holds what is needed to decide and approve. [The details file](2026-12-11-no-fallbacks-design-details.md)
holds the rest: the requirements this page cites by range, the tables of sources, kinds,
snapshot states and state a redeploy meets, what goes and stays with the way back, the
61-item table, the new entities and identifiers, the fallback guards' counts, the interfaces,
the fakes, the test for every requirement, the units and their files, the differences from
the code as built, and how the reviews were answered.

## What you are asked to decide and approve

1. [Choice A: how hard a publish failure fails](#choice-a-how-hard-a-publish-failure-fails).
   Recommended: retry, then fail, for season data; publish what it can for `events/all`. It
   can wait until the seeing ship (the first of this work's three ships) has counted how
   often these reads fail.
2. [Choice B: who hears of a failure between ships](#choice-b-who-hears-of-a-failure-between-ships).
   Recommended: an uptime check.
3. [Choice C: does a merge ship by itself](#choice-c-does-a-merge-ship-by-itself).
   Recommended: no; whoever merges ships at once, as today.
4. [Choice D: may going back skip the test gate](#choice-d-may-going-back-skip-the-test-gate).
   Recommended: yes, when the tree equals the previous release's.
5. [Choice E: readers of plain file names](#choice-e-readers-of-plain-file-names). Recommended:
   stop writing them, with a notice on the API page one ship before.
6. [The decommissioning](#decommissioning-the-way-back) of the old frontend service and of the
   icon files in Google's storage: seven ordered steps, the irreversible ones last.
7. The exact wording of [the firm rule, the review lens and the brief line](#part-2-stopping-new-ones)
   (G4, G5).
8. The other operator steps, each in its requirement: before the seeing ship, `make schedule`
   once and `make resume-cron` (F4.10), the weekly location workflow's settings (F11.1), and
   confirming the server's key for The Blue Alliance is not the one in the source (F5.5); after
   it, choice B's command if one is chosen; after the failing ship, `make cleanup-policy` (F3.1).
9. [Teams that cannot be placed in a California half](#f11-what-fails-today-is-fixed-before-the-seeing-ship),
   asked only if the remade location tables still leave one unplaced.

## What this work fixes, and what it does not

Of the 61 items, this work fixes or removes 43 (42 if choice E keeps the plain names). One
more (listed teams without a team file [M32]) was fixed before this work. The 14 designed
degradations stay, because each handles a condition that occurs in normal operation; one
gains a visible sign (F10.1) and one a test (F10.2).

**Not fixed by this work and why**

| Item | Why its cause is not fixed here |
|---|---|
| Invalid time zone, the page uses the UTC date [M27] | The zone comes from The Blue Alliance, and nothing in the data says what the right zone is. A bad zone now fails a health check (a data check run after each cycle), and a person adds the right zone to the event correction table, a checked-in table of corrections to The Blue Alliance's event data (F6.4); until then the page's UTC date stands |
| Legacy domains [C12], the `/apikey` redirect [C13] | Permanent by design: API clients that do not follow redirects, and an old link |
| Unversioned copies [C6], only if choice E keeps them | Kept for outside readers of plain names |

## Known to fail soon, outside this work

The weekly location workflow (`.github/workflows/location-tables.yml`) makes its first
scheduled run on Mon 12-14 06:17 PT. On Sat 12-12 the repository had no Actions secrets, so it
will stop at its first step ("TBA_AUTH_KEY is not set in the environment"), and Actions may not
create the pull request it opens. GitHub mails a failed scheduled run to whoever last changed
its schedule line, and stops a public repository's scheduled workflows after 60 days without
activity. The fix is two settings, with the workflow already active (F11.1).

## Terms

From the audit, used with its meanings:

- A **fallback** is code that, when something expected is absent, fails, is slow or is
  malformed, quietly does something else so the symptom disappears. It **masks a defect**
  when it hides an underlying problem. A **designed degradation** is deliberate, documented
  behaviour for a condition expected in normal operation, whose failure stays visible. A
  **change-over shim** is kept for old clients or old data during a transition.
- A **prepared file** is a file the pipeline writes for pages to read. **The index**
  (`manifest.bin` in Cloudflare R2) maps a prepared file's path to its address; the pipeline
  keeps its own index, `manifest.json`, in Google's storage. A **live copy** is a fixed-address
  copy of a prepared file that changes. The **data address** is
  `data-statbotics.popcornpenguins.com`. The **status line** is the page's "Could not load this
  page's data".
- **The way back** is the old frontend service `statbotics-web-pp` in Google Cloud. **The ship
  check** (`make ship-check`) opens one page of each type in a browser. **check-prepared**
  (`make check-prepared`) checks that the files pages read are at the data address. The
  **`/info` flags** are the server's error fields in `/info`.
- Items: **M1 to M32** mask a defect, **D1 to D14** are designed degradations, **C1 to C15**
  are shims; this page names an item in words with its number in brackets. Decisions of [the
  page-load plan](../plans/2026-12-11-page-load-performance-plan.md) are written "plan D18":
  a page's first read of an event it knows nothing of asks for the live copy and the index
  together. Plan D22: a live copy that answers anything but 200 is read through the index.
- Patterns: **P1** a publish step catches its own failure and prints; **P2** a failure is
  recorded only in an `/info` flag of one process; **P3** a scheduled call answers 200, or fails
  only in the log; **P4** a page turns "missing" into an empty list or a default; **P5** a second
  address is read when the first misses; **P6** an environment default names another production
  or turns a feature off; **P7** a broad catch around The Blue Alliance's answers drops data;
  **P8** a check skips what it cannot judge; **P9** shims with no end condition; **P10**
  documents promise a fallback the code no longer has.

Releases:

- A **ship** is one run of `make ship`, the only way to deploy. It first builds both halves
  (the server's image in Cloud Build, the site's static export, the upload tool fetched), and
  only then rolls the server (the Cloud Run service `statbotics-api`) and uploads the site to
  Cloudflare; a release is **live** when that upload ends. The **checks** (the ship check,
  check-prepared and the failure check) then run as the same command's second part. A
  **release** is what one ship put in production, named by the git commit it was built from.
  The **test gate** is `make test`, the contained suite, run before a pull request is merged.
- The **build archive** is `gs://statbotics-staging-site/site-builds/` in Google's storage,
  where each ship keeps its site build's script files; its `builds.json` lists the retained
  builds.
  A **retained build** is an earlier site build whose script files are still uploaded with
  each ship, until 7 days after the next shipped build, so pages a browser loaded from it keep
  working. The **rig** is the deploy tooling in `docs/superpowers/rig/`.
- The **declared list** (`backend/tests/data/prepared_files.json`) names every prepared file
  by its path pattern and the pages that read it. The **rehearsal**
  (`backend/tests/test_rollover_rehearsal.py`) publishes fake seasons and checks every declared
  file.

The pipeline and its runs:

- **TBA** is The Blue Alliance. A **cycle** is one run of the pipeline for one season: it reads
  TBA, computes, and publishes. The **current season** is 2027; the **trailing season** is the
  one before, refreshed until its **trailing window** closes on Dec 28. Cloud Scheduler's
  five-minute **tick** calls the **gate**, whose **gate probe** asks TBA for changes and starts a
  cycle when it sees one. `chain_pending` is a flag in the index asking for a full
  current-season cycle. The **sweep** is the daily job that revalidates one past season. The
  **viability probe** asks TBA whether an offseason event has enough teams and matches. The
  **EPA seed** is the earlier seasons' ratings a season starts from. The **pipeline lock** lets
  one heavy job run at a time in a server process; while a cycle holds it, the gate probe, a
  trailing cycle and the sweep skip.
- A **snapshot** is a cycle's saved objects, which the next partial cycle starts from.
  **Windows** are the date ranges, in a season-wide file, during which its events are
  **unsettled** (from start until 48 hours after the end). A past season's files sit under an
  **epoch**, named in the index by `hist_epoch`.
- The **event correction table** sits beside `EVENT_TYPE_OVERRIDES` in
  `backend/src/tba/constants.py`. A **California half** is NorCal or SoCal, within which the
  mirror ranks the California district's teams; a team's half comes from the season's
  **location table** (`backend/src/data/locations/{year}.json`), which a builder script makes
  from FIRST's team addresses and a Census table of postal codes, and which the weekly location
  workflow remakes.
- A **run** is one execution of recurring work: a tick, a cycle, a daily job, a reprocess job.
  A **source** names one such piece of work; the
  [sources table](2026-12-11-no-fallbacks-design-details.md#sources-and-lateness) is the only
  place sources are defined. A **health check** is one of the existing invariants run over a
  season's objects after a cycle. The **failure record** holds, per source, when its last run
  started and last finished successfully, recent failures and notes, and running counts. The
  **failure check** reads it against the clock. A **failure** counts toward the failure check;
  a **note** is shown but never counts. Each has a **kind** from a fixed list and at most one
  **subject** (a prepared file's path, an event key or a season year).
- **File groups**: **event files** (`event/{key}`); **season data**, the other files a live
  event's pages draw from (`events/{year}`, the season list with its top-100 file and 11 season
  parts, `team/{n}`, `teams/all`); **side lists** (`events/all`, Noteworthy and the four
  Upcoming files); **follow-on files**, written after the index and repaired by a later run
  (the two home files, the live copies, the icon files).
- The **allowed-fallbacks list** names every designed degradation the code keeps. The
  **fallback guards** are the two tests that fail on a fallback not on it.
- **The operator** is whoever runs a ship or a rebuild, a person or an agent. **The
  coordinator** is the agent that runs the build of this design. A **unit** is one strand of
  that build ([units](2026-12-11-no-fallbacks-design-details.md#units-of-work)). The three ships
  of this work: the **seeing ship** records failures and releases and runs the checks; the
  **failing ship** makes publish failures fail and retires the way back; the **one-address
  ship** removes the second address.

## Releases and rollback

A rollback is shipping again with different code: going back to the release before the one
just shipped. Anything more involved is fixed and shipped as a new release.

- **F12.1** A release records its commit. `make ship` reads it once and stamps it into what it
  builds: every page's footer shows it, and the server reports it in `/info` (one line of the
  ship check compares both with the commit shipped). The `builds.json` entry of the build
  gains the commit and the time it went live, written when the upload ends.
- **F12.2** **Going back one release.** The previous release's commit is the one before the
  newest in `builds.json` (for the first release after this work, the commit in production
  before it, from the git history). Revert, on a branch, the merges since then that changed
  `backend/`, `frontend/` or `docs/superpowers/rig/` (`git revert -m 1`, newest first);
  documents-only merges stay. Check that `git diff <commit> -- backend frontend
  docs/superpowers/rig` prints nothing; open the pull request, merge it, pull, `make ship`. The
  later fix starts by reverting the revert.
- **F12.3** **The rule that keeps it safe.** The previous release can always live with what the
  new release has written; a change it could not live with ships in two releases (the writer of
  the new shape first, its reader in the next), as the page-load work did. The
  [state table](2026-12-11-no-fallbacks-design-details.md#what-the-previous-release-meets) says
  what the previous release does with each kind of newer state. A release that changes the
  site's packages or the server's base image says so in its pull request.
- **F12.4** The ship prints the time from its start to live; over 5 minutes is printed as a
  finding, never a failure. The checks report on their own, after.

**Measured time.** `make ship` took 3 min 21 s, 3 min 24 s and 3 min 34 s to live on Fri 12-11
(the page-load work's ship records); the image build was 1 min 37 s to 1 min 51 s of that, from
scratch each time. Building both halves before the roll moves no time, only order. The checks
took about 4 minutes after (the ship check's 6 minutes less its 90 s wait). The test gate took
93 s and 103 s. Going back is live in about 4 min 30 s without the gate (choice D) and about 6
min 15 s with it. A visitor who loaded the bad release keeps its page for up to 4 hours. An
outage of Docker Hub or PyPI fails the image build, and of the package registry the upload
tool's fetch, both before anything in production changes; an outage of GitHub stops the pull
request, not the ship. Cloud Run's traffic shift and Cloudflare's version rollback are not used:
production would differ from the branch head and the two halves would move apart.

## Choice D: may going back skip the test gate

**What it is.** Whether the pull request that goes back one release may merge without
`make test`.

**Today.** Every merge runs the gate by the checklist of `DEPLOY.md` §2 (93 s and 103 s).

**Option 1: always run it.** Live in about 6 min 15 s. A revert done wrong is caught before
production.

**Option 2: skip it when the tree equals the previous release's.** Live in about 4 min 30 s,
under the target. That tree passed the gate when it shipped; what is risked is only that the
equality check was skipped or misread.

**Recommendation: option 2.** The code that ships is code that already passed the gate and ran
in production, and the target is met.

## Retiring the way back

The way back reads the old prepared-file address in Google's storage, pings the server from
live event pages, and cannot be rebuilt from today's branch: its `Dockerfile` does not build
with the site's static export. It is retired and decommissioned. Code and documents that exist
only for it go; what other readers need stays. The full table, piece by piece and reader by
reader, is in the [details file](2026-12-11-no-fallbacks-design-details.md#the-way-back-what-goes-and-what-stays).

- **F3.1** In the failing ship, unit U8 removes: the ping route [C9]; ten server page routes
  and the site router's root [C10]; the promise that Google's layout stays readable by the old
  frontend [C8]; the old frontend's `Dockerfile`, `start` script, make targets and
  `deploy.sh` steps, and the site's address from `deploy.sh`'s proxy map, records and routes,
  with `deploy.sh proxy` added for the one checked upload of decommissioning step 2 [C11]; the
  way back in every document, the root `CLAUDE.md` included; the cleanup policy's rule for the
  old images (live after `make cleanup-policy`); and, under choice E's recommendation, the
  unversioned copies [C6]. `make smoke` and `make verify-trailing` read through the index and
  the public API, and `verify/trailing.py`'s own fallback to the site API goes (a miss fails);
  the two comparison scripts of `rig/verify/` that read page routes are deleted.
- **F3.2** Stay: the two filtered tabs' server routes (the tenet's two exceptions); the
  renderers in `backend/src/site/`; the full `manifest.json`; `make site-route-show`; the
  proxy Worker `statbotics-proxy` for the API; the blob addresses and legacy aliases [C12].
- **F3.3** `team_to_events` [C15], read only by site builds older than build
  `DEIkw-IAEQy8sVABxMlKz`, goes at the first ship at which `builds.json` retains no older build;
  the coordinator reads `builds.json` before that removal merges.
- **F3.5** The icon files leave Google's storage. These are the data-URI icon files
  `icons/{year}/{start}` [C7]: 275 files, 37.8 MB, 11 per season for 2002 to 2027 except 2021
  (listed Sat 12-12). The daily icon job rewrites a live season's file when an avatar changes,
  and a season's reprocess rewrites its files (every past season's on Fri 12-11); a closed
  season's files change only at a reprocess. The pipeline reads them for a team's earlier icon
  and to build icon sheets; check-prepared checks them; site builds before the icon sheets read
  their Cloudflare R2 copies at the data address. Their one home becomes those R2 copies
  (`icons/{year}/{start}.bin`, the same bytes, already written first at every write): the
  pipeline reads and writes them there only, with the R2 key it already holds. Nothing deletes
  them: the blob collection touches only `v2/` and team parts, no epoch reaches `icons/`, and the
  bucket has no lifecycle rule with a delete action (its one rule, Cloudflare's default, aborts
  unfinished multipart uploads). R2 keeps one copy with no versioning; what makes that enough
  is that the files can be rebuilt: `make update-icons` for the live seasons and
  `make reprocess-year` for a past one, from the converted avatars in `state/avatars/` (2018 on)
  and TBA, and seasons before 2018 are copies of 2018's. check-prepared fails unless every
  season up to the newest with any icon file has its 11. GitHub was the other place allowed; it
  is not used, because the server holds no credential to write to GitHub, every daily rewrite
  would grow the history, and the files would then sit for good in the public history.
- **F3.6** The move: (1) every file in Google's storage has an R2 copy with the same MD5 (275 of
  275 on Sat 12-12, by HEAD); (2) the failing ship switches the readers and writers to R2, and
  check-prepared passes and the next icon job finishes; (3) the copies in Google's storage go
  with the decommissioning, one release later, so going back from the switch finds them.
  Retained site builds keep reading the R2 copies. Readers of `icons/` through the blob
  addresses lose them; choice E's notice names them.
- **F3.4** The decommissioning runs only after the release that follows the failing ship, so
  going back one release never restores code or documents that point at a deleted service.

### Decommissioning the way back

After the one-address ship is live and checked (F3.4), in this order; each step's expected
answer is seen before the next. Every `gcloud` command takes `--project statbotics-staging`.
Only steps 5 to 7 depend on order: the site's route already points at `statbotics-site`, so the
proxy's entry for the site is unreachable either way.

1. `make site-route-show` prints `statbotics.popcornpenguins.com/* -> statbotics-site`.
2. `deploy.sh proxy` (F3.1: one checked upload of the `statbotics-proxy` script, nothing else).
   Reading the script back shows a map with only `api-statbotics.popcornpenguins.com`; on Sat
   12-12 it also named the old service's `run.app` host. Reversible: Cloudflare keeps the
   earlier version.
3. `gcloud logging read 'resource.type="cloud_run_revision" AND
   resource.labels.service_name="statbotics-web-pp" AND httpRequest.requestUrl:*' --freshness 7d
   --limit 50` shows nothing, or only crawlers. On Sat 12-12 the last request was a crawler's on
   Fri 12-11 05:29 PT.
4. `gcloud beta run domain-mappings list --region us-central1` lists 0 items; no Cloud Scheduler
   job's address names the service (all five name `statbotics-api`); `gcloud run services
   describe statbotics-web-pp --region us-central1` shows no setting or secret.
5. `gcloud run services delete statbotics-web-pp --region us-central1`. Irreversible.
6. `gcloud artifacts packages delete statbotics-web-pp --repository statbotics --location
   us-central1` (five images). Irreversible.
7. `gcloud storage rm --recursive gs://statbotics-staging-site/icons/` (F3.6). Recoverable for 7
   days by the bucket's soft delete.

### Choice E: readers of plain file names

**What it is.** The unversioned copies [C6] are the current season's files at their plain names
in Google's storage (`teams/all`, `event/{key}`, …). Besides the way back, anyone can read them
through `blobs-statbotics.popcornpenguins.com` and the legacy blob alias, which stay for API
clients; they are the only addresses an outside program can use without reading the index.

**What is known.** The blob Worker was invoked 27 times in 8 minutes during one ship on Fri
12-11 and 0 in 8 minutes during two others; which of those came from browsers holding the
site's older HTML is not known, nor which paths they asked for.
`DEPLOY.md` §7 asks that legacy clients be warned before anything they use is retired.

**Option 1: keep the unversioned copies.** Every current-season publish keeps writing each
changed file twice to Google's storage. Outside programs keep working. C6 stays, listed as not
fixed.

**Option 2: stop writing them, with notice.** One ship before the failing ship, the API page's
list of changes says that plain names under the blob addresses stop updating on a named date.
Outside programs that read them see files that stop changing (the last copies stay), not
errors.

**Recommendation: option 2.** The plain names were never documented for outside use, the calls
seen are few, and the notice gives readers a date. Under either option the notice also says
that `icons/` leaves the blob addresses (F3.6); the same files stay at the data address.

**Before deciding.** `wrangler tail statbotics-blob-proxy` streams each request's address, with
no setting changed and the token already held; a few sessions, during a ship and during an
event, show which paths outside readers ask for.

## Choice A: how hard a publish failure fails

**What it is.** What happens to the rest of a cycle when a read it needs fails. Where a file can
be built from the cycle's own objects, the read is removed (F1.8: Noteworthy and Upcoming), and
an event file's failure is confined to that event and retried at every cycle until it succeeds
(F1.9), so one bad event never freezes a weekend. The choice covers the reads that need other seasons' data: the all-seasons read for
team pages and the read for pruning `teams/all` (season data), and the read for `events/all`.
Follow-on files have no choice: a failure is recorded and the next tick renders them again.
The read for the EPA seed fails the cycle in every case (F1.7).

**What the code does today.** A failed read skips its file; the cycle publishes the rest and
reports success, and for team pages it then writes its snapshot, so they stay stale until a
full cycle [M3]. During an event the tick runs every five minutes; otherwise the gate probe runs
hourly; a cycle runs only when it sees a change. A partial cycle takes 10 to 51 s, a full one
four to six minutes. The API's tables re-sync every 30 s after a write, during which a fresh
read can fail. How often reads fail otherwise is not known.

**Options**, per file group:

1. **Fail the cycle at once.** Nothing of the cycle is published and no snapshot is written, so
   the next tick tries again.
2. **Retry, then fail.** A failing read is tried again at 5, 10 and 20 s (35 s, above the 30 s
   re-sync), then the cycle fails as in option 1. Each failing read holds the pipeline lock up
   to 35 s longer.
3. **Publish what it can.** The failing file keeps its old copy; the rest publishes; the next
   cycle renders it again.

| File group | Option 1 | Option 2 | Option 3 |
|---|---|---|---|
| Season data | every page at the last good cycle, with nothing saying so, until a cycle succeeds; each failed tick adds five minutes | the same, but a failure shorter than 35 s costs nothing | event pages move while team pages or the team list do not, until the next cycle, which runs only when TBA next changes |
| `events/all` | the whole site holds | as option 1, after 35 s | the list of all events stays old until the next cycle |

**An input that fails every cycle.** Under options 1 and 2 the season's data stay at the last
good cycle until a fix ships; the failure check fails within 20 minutes and choice B decides who
hears. Under option 3 only the failing file stays old.

**Recommendation:** option 2 for season data, which must agree with each other; option 3 for
`events/all`, where one stale list harms little.

**When to decide.** From the seeing ship on, the failure record keeps a running count of
failures per source and kind that is never dropped; `/info` and `make failure-check` show it.
These reads keep today's behaviour meanwhile, but each failure is counted. Only the failing
ship needs the answer.

## Choice B: who hears of a failure between ships

**What it is.** The failure check answers whoever asks; something must ask regularly and tell a
person. Today nothing does: the nightly blob collection failed three nights running and nobody
knew [M13].

**Option 1: at ships only.** `make ship` and `make failure-check` ask, under every option. No
setup or cost. Cannot see anything between ships, including a down or stalled server.

**Option 2: add an uptime check.** Cloud Monitoring calls the failure check at the server's
`run.app` address every five minutes from the USA region (three checkers), with a 60 s timeout,
and mails after two failures in a row. It sees a failing source, a stalled server and a down
server. About 26,000 calls a month, within the free million; alerting on uptime checks is not
charged, including after Sep 1 2027 (pricing page, believed). F4.11: `make failure-alert
ADDRESS=…`, run once by the owner; the address is never committed. A ship's roll does not mail:
the new revision answers within a minute, and two failures five minutes apart are needed. A
rebuild's pause does not mail until its pause window ends. Cannot see a page broken while its
data are fine (the ship check's job).

**Option 3: add a log-based alert** on the failure check's 503 answers (F4.12,
`make failure-log-alert`). $0.35 a month per metric reference from Sep 1 2027. Cannot see a down
or stalled server, and the check is only asked at ships and by hand.

**Recommendation: option 2.** The only option that sees a dead server; it costs nothing, and
TBA outages do not mail, because they are notes.

## Choice C: does a merge ship by itself

**What it is.** Whether merging into `cph-staging` puts a change in production with no further
step.

**Today.** Whoever merges pulls the primary checkout and runs `make ship`. `make ship` refuses a
checkout on another branch or with uncommitted changes under `backend/` or `frontend/`. The
repository's only continuous integration runs on upstream's `master`; `cph-staging` has no
branch protection.

**Option 1: whoever merges ships at once, as today,** written as a rule in the root `CLAUDE.md`.
No new credential. A merge nobody ships leaves production behind the branch until someone
compares the footer with the branch. Every merge, documents included, costs a ship.

**Option 2: GitHub Actions ships on every push to `cph-staging`.** GitHub would hold: deploy
rights in Google Cloud, which include acting as the server's service account, the default
compute account with the Editor role on the whole project; and the Cloudflare token, which
edits every Worker and the `popcornpenguins.com` DNS and reaches every R2 bucket in the account,
other projects' included. Doing it safely first needs a deploy identity and a runtime account of
narrower rights, a Cloudflare token narrowed as far as Cloudflare allows (a Workers token still
covers every Worker in the account), and branch protection, since anyone who can push would
ship. The workflow would run the test gate, so a rollback takes the longer path.

**Recommendation: option 1.** It adds no credential with that reach. Option 2 can follow the
narrowing of those rights.

## How failures are seen

The thresholds, kinds, snapshot states and write rules are in the details file.

**The centre is the last successful finish.** Every source has a "late when" rule: a daily job
is late after 26 hours without finishing successfully; the tick after 15 minutes. A cycle runs
only when the gate probe sees a change, so the tick records "change seen", and a cycle source is
late when a change seen 20 minutes ago has no cycle finished since; a set `chain_pending` counts
as a change seen. A long run writes its start, and a start with no finish in time reads as not
finished. So a killed cycle, a self-call that never reached the server and a stalled instance
all show as late, though no code caught anything.

**Something outside the server watches the clock.** The failure check is the route
`GET /v3/data/failures`. It answers 200, or 503 with each failing source and its reason: `late`,
`failed`, `not-finished` or `record-unreadable`. A down or stalled server
cannot answer, so `make ship` and `make failure-check` count no answer as failing after three
tries of up to 30 s each, which outlast the slowest start-up seen (51 s). The server answers
while any pipeline runs (F4.9).

**The ship judges the release, not the day.** The ship asks the failure check with its own start
time; a failure first recorded before that, or a source already late before it, is printed as
standing and does not fail the ship. The ship check and check-prepared judge what is there now,
so after going back they can report files the bad release wrote until a cycle rewrites them;
the release is live by then, and they report it.

**Writing and reading the record.** Each source has its own object in Google's storage, written
once at a run's end and, for long runs, once at its start, conditional on the object's
generation. A run whose record write fails fails, and its source turns late. A source with no
object yet is late by its own rule, counted from the time in `failures/_started.json`, which
the seeing ship's `make ship` writes once if absent and nothing else creates. A record the
failure check cannot read, `_started.json` included, is `record-unreadable`.

**What clears a failure.** A failure stays visible for its source's window after it last
occurred, even if a later run succeeds. A season whose sweep failed stays failing until that
season next reprocesses successfully.

**Pausing for a rebuild.** `make pause-cron` pauses the five Cloud Scheduler jobs and writes a
pause window ending after six hours (`HOURS=n` to change it); `make resume-cron` resumes them and
deletes it. `make reprocess-year` writes a one-hour window and resumes the jobs and deletes it on
every exit, failure included. While a window holds, scheduled sources are not late; an expired
window is ignored, and the tick's own lateness shows jobs still paused.

**Nothing secret or raw leaves the server.** The bucket is publicly readable, and the failure
check's answer and `/info` are public. A failure or note carries only source, kind, subject and
times; a subject must match the pattern of a prepared file's path, an event key or a season
year. No exception text, host, header, query string or key goes to an object or an answer; the
full error goes to the server's own log.

**TBA's answers by kind.** 5xx, a timeout or no answer, and 429, are notes that hold the decision
they would have informed; 401 and 403 (a rejected key) are a failure of their own kind; anything
else the code cannot read is a failure.

## Part 1: fixing and removing

Each requirement states an outcome; the details file's
[Verification](2026-12-11-no-fallbacks-design-details.md#verification) gives its test, and the
[change-over](#change-over) its ship. A cycle writes prepared files and the index, then the
follow-on files, then the snapshot. A failure before the index stops the cycle as choice A says;
a follow-on file's failure is recorded and does not stop the snapshot.

### F1. Publish steps report their failures (P1)

Covers M1 to M4, M9, M18 to M23 and M29.

- **F1.1** No file a cycle owns is skipped silently: when a file cannot be rendered, the outcome
  follows its file group under choice A, and the failure is recorded with the file's path.
- **F1.2** A current-season publish is always given the teams list.
- **F1.3** A team page that should change and was not published is published by a later cycle.
- **F1.4** The snapshot is a cycle's last write; a cycle that fails writes none, so the next
  tick sees the same change again and no refresh is lost.
- **F1.5** A follow-on file whose write failed is written again at the next tick, which learns
  of it from the failure record (the cycle's `write-failed` failure naming a home file), not from
  memory: a live copy that differs from the index is repaired, and is a failure 15 minutes after
  its failure was first recorded; home files are rendered from the last snapshot.
- **F1.6** The rehearsal injects a failure at every publish step F1.1 covers.
- **F1.7** Inputs to computed numbers never degrade: a failed or partial read for the EPA seed
  fails the cycle; a failed read of the API's table index fails the read; a season the index
  says has tables, with no file matching, is an error, not "no rows".
- **F1.8** The current season's Noteworthy and four Upcoming files are rendered from the cycle's
  own objects, as past seasons' Noteworthy already is.
- **F1.9** An event file that cannot be rendered keeps its last copy and is a failure naming the
  event; every other event publishes; every later cycle renders that event again, changed or
  not, and its failure stays until it renders.

### F2. TBA's answers are read for what they say (P7)

Covers M14 to M17, from the code and the answers recorded in `backend/tests/data/tba/`.

- **F2.1** An outage (5xx, a timeout, no answer) or a 429 is a note, and the decision it would
  have informed stays as it was: an offseason event keeps its inclusion (one met for the first
  time stays out until TBA answers), the viability probe has no result, an event keeps its
  stored rankings.
- **F2.2** A 404 or an empty list is read as "no such thing".
- **F2.3** A 401 or 403 is a failure (`tba-rejected`). Any other answer the code cannot read is a
  failure naming the event: an unparseable match is not counted, an unreadable viability answer
  leaves the event unjudged, an unidentifiable ranking row is dropped from the ranks. It clears
  with the next readable answer, or 48 hours after the event's end.

F2.4 and F2.5 (details file): an unknown district fails a health check; an unreadable answer is
kept as an evidence object, one per distinct body per path per day, JSON only, with no request
headers.

### F3. The way back is retired (C6 to C11)

In [Retiring the way back](#retiring-the-way-back).

### F4. Failures are recorded where something looks (P2, P3, P8)

- **F4.1** The failure record and the failure check work as [How failures are seen](#how-failures-are-seen)
  says, and `/info` shows the record.
- **F4.2** Health check results are kept per season.
- **F4.3** The failure check's answer holds only what "Nothing secret or raw leaves the server"
  allows, shown by a test whose failing fake's error holds a Cloudflare R2 host and the TBA key.
- **F4.4** `make ship`'s second part runs the ship check, check-prepared and the failure check
  straight after live, and exits non-zero when one fails for this release, printing the failing
  lines. The old `/info` flags leave with the record that replaces them, in the seeing ship.
- **F4.5** A scheduled call that did not do its work answers an error [M11, M12].

F4.6 to F4.12 (details file): the snapshot's three states, a refused or absent snapshot
starting a full cycle by itself, in the seeing ship [M24]; checks that fail on what they
cannot judge [M25, M30, M31]; check-prepared's wider coverage; every pipeline route off the
server's event loop [M13]; `make schedule` managing all five jobs; choice B's commands.

### F5. Settings are stated, never defaulted (P6)

Covers M5 to M8 (F5.1 to F5.6 in the details file): `PROD` must be exactly `True` or `False`; in
production every required setting is read through one helper that raises naming it; the start
command checks them before the server starts (F5.2); `make ship` refuses to roll a service that
lacks one (F5.3); the export refuses to build without its settings; production has no mode with
the mirror off, nor its change-over tools. That a revision whose container exits before it
listens never serves is Cloud Run's documented behaviour, believed; F5.2's contained test shows
the exit, and if the belief were wrong F5.3 still stops the roll. **F5.5** The TBA key in the
backend's source leaves it and is treated as public:
the operator confirms that the server's secret (`tba-auth-key`) holds a different key, and only
if not, issues a new one.

### F6. Every read of a prepared file ends in data or the status line (P4)

- **F6.1** Search, Compare and the line charts show the status line when `teams/all`,
  `events/all` or a season's file cannot be read [M28].
- **F6.2** An index without `hist_epoch` is missing data [M25]; every index carries it.
- **F6.3** The current and trailing seasons' season-wide files carry their windows (written in
  the seeing ship), and in the failing ship a page treats such a file without them as missing.
  An event without valid dates fails a health check [M26].
- **F6.4** An invalid time zone fails a health check naming the event, and an entry in the event
  correction table replaces TBA's zone at the next cycle [M27].

### F7. One address per file (P5)

- **F7.1** A live copy of a season part or the top-100 file that answers other than 200 shows
  the status line [M10]. Two event reads still go through the index after a miss: a page's first
  read of an event it knows nothing of [D2, plan D18], and the live read of an event that may
  just have settled.

### F8 and F9. Shims end, and documents tell the truth (P9, P10)

In the details file: shims whose transition is over go after a read of every season confirms
it [C1 to C5, C14]; C15 goes as F3.3 says and C7 moves as F3.5 says; no document promises a
fallback the code lacks.

### F10. Two designed degradations made visible or tested

- **F10.1** A page that draws a stored copy because its read failed [D1] says so on one line, in
  the visitor's own time zone: "Could not update this page's data. Showing a copy from Fri 12-11
  19:41."
- **F10.2** A refused avatar keeping the latest earlier icon [D5] is tested.

### F11. What fails today is fixed before the seeing ship

- **F11.1** Every California district team of a live season has a half. `ca_team_without_half`
  fails in production for teams 12476 and 7335 in 2027; neither is in the 2026 or 2027 location
  table. The builder places a team from FIRST's address or, failing that, from TBA's postal code;
  a team neither places fails the builder, naming it. The coordinator remakes both tables. The
  operator gives the weekly location workflow two settings, the Actions secret `TBA_AUTH_KEY`
  (the server's key, which then has two homes) and permission for Actions to create pull
  requests, and confirms `gh api repos/chondl/statbotics/actions/workflows/location-tables.yml
  --jq .state` prints `active` (it did on Sat 12-12).

**Decision 9, asked only if a team is still unplaced** after the remake. While one exists, the
builder and the health check fail, and the seeing ship cannot pass its checks. Per team:

- **Place it by hand** (recommended): the team and its half go on a checked-in list of hand
  placements beside the builder, with the source used. Builder and health check pass.
- **Leave it unplaced**: the team goes on a checked-in list of teams with no half, which the
  builder and the health check skip; it appears in California lists but in neither half. The
  list is a designed degradation, and the team joins "Not fixed by this work".

F11.2 to F11.4 (details file): the blob collection's fix and the corrected scheduled jobs are in
place before the seeing ship, and the coordinator runs the ship check and check-prepared
read-only first, fixing what they report.

## Part 2: stopping new ones

A rule alone did not stop fallbacks, so the fallback guards are mechanical; rules follow.

- **G1. Every flagged site is classified once.** The fallback guards flag catches that never
  re-raise, empty-value defaults in the data layer, and environment reads outside the two
  settings files: about 140 sites. Each is classified once: **innocent** (rewritten, or matching
  one of a few allowed shapes), **masking** (fixed), or **designed degradation** (kept on the
  list with its condition, its visibility, its test and the design section that decided it).
  M27's three frontend sites are the one other kind of entry. The list should end near 25
  entries (an estimate from a sample). Each fallback guard pins its count in its own test file,
  so adding an entry changes a number in a test. Shapes no text rule can see, such as
  `if team_obj is None: continue`, are what G2 and G5 are for.
- **G2. Completeness per entity.** The declared list can say a file exists for every listed team
  or event; the rehearsal and check-prepared check it.
- **G3. One file for settings** on each side (F5).
- **G4. One firm rule**, in a new section "Fallbacks" of the root `CLAUDE.md`, exactly:

  > **When something expected is absent, find out why and fix the writer.** Do not make
  > the reader cope: no catch that carries on, no default for data that should be there, no
  > second address. A degradation, keeping on in a reduced way when something is missing,
  > is the owner's decision, written in the design document. When a fix seems to need one,
  > stop, and ask the owner with the facts; do not ship it meanwhile. Every degradation the
  > code keeps is on the allowed-fallbacks list
  > (`backend/tests/data/allowed_fallbacks.json`), whose size a test pins.

- **G5. A standing review lens and a brief line**, in that section; `DEPLOY.md` §2's "Reviewed"
  item points to the lens. The lens, for every build's review brief:

  > Does each change fix a cause or hide a symptom? For every new or changed catch,
  > default, retry, skip or second address, name what is absent or failing, why, and where
  > the failure stays visible: the status line, a failing check, or the failure record. A
  > change that makes a symptom disappear without fixing why it happened is a finding.

  The line, for every agent brief:

  > When something expected is missing or failing, find out why and fix it where it is
  > written; never add a fallback, default, catch or second address to make the symptom go
  > away; a degradation is the owner's decision, not yours.

## Principles, order of work, change-over

**Principles.** Conforms: the tenet "pages read only static files", made stricter (F6, F7);
"production == branch history, always", now with each release's commit recorded (F12).
Amended in the same change, in the files that state them: the tenet's paragraph "The guards:"
(the allowed-fallbacks list, the completeness check); "`make ship-check` runs after it" (the
checks run inside `make ship`, F4.4); the way back (retired, F3); plan D22, narrowed to events
(F7.1); the working style (G4, and choice C's rule).

**Order of work, by risk** (the change-over fixes the sequence): seeing work that never ran;
publish steps that swallow their failure; TBA's answers; the retirement (final); settings; the
seeing ship going red; pages that default and the second address; the flagged sites; shims.

**Change-over.** Each ship is a plain `make ship` with the checklist of `DEPLOY.md` §2.
1. Before the seeing ship: the coordinator fixes the interfaces in code; U7 (the guards) lands
   first; the location tables are remade (F11.1); `make schedule`, then `make resume-cron`;
   the ship check and check-prepared run read-only and what they report is fixed (F11.4); the
   icon move's first check (F3.6).
2. The seeing ship: F2, F4 (F4.6 included), F5, F6.3's writers, F9, F11, F12, round 1 of the
   guards, G2 to G5. Then choice B's command. Under choice E option 2, this ship also carries
   the API page's notice.
3. The failing ship, once the record has seen one run of each scheduled source and choice A is
   made: F1, F3.1 (smoke and verify included), F3.6's switch, F6, F8.1, F8.3, F10, round 2.
4. The one-address ship, once check-prepared has passed inside both ships before it: F7.1,
   F8.2, round 3. Then the decommissioning (F3.4), the icon deletion with it.
5. C15 at the first ship F3.3 allows.

A failed deploy: a failed build, of either half, changes nothing; a missing setting stops the
ship before the roll (F5.3); a failed upload leaves the new server with the old site until a ship
succeeds; a failed check leaves the release live and the ship failing, and the operator fixes
forward or goes back.

## What this rests on, security, and scope

- **Beliefs:** Cloud Run never serves a revision that exits before listening (its
  documentation); uptime alerting stays uncharged after Sep 1 2027; reads fail only briefly
  (the record will measure it). Seen: a merge takes seconds, as `cph-staging` has no required
  checks. The rest are in the details file.
- **Security:** no page gains a request and no Worker is added; the TBA key leaves the source
  (F5.5); a page's commit is public, as the repository is; choice C states what option 2 would
  put at GitHub. The `/v3/data` routes are public today, and the failure check joins them.
- **Outside this repository:** the lens and brief line (G5) belong in the owner's own
  instruction files too. **Out of scope:** Cloudflare zone settings; the gate's call through
  Cloudflare. **Not examined:** what the audit lists under "What was not examined".

The worklist of changes to today's code is the details file's
[Differences from the code as built](2026-12-11-no-fallbacks-design-details.md#differences-from-the-code-as-built).
