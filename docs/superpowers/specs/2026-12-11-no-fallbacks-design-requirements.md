# No fallbacks: requirements

The full requirements behind [the no-fallbacks design](2026-12-11-no-fallbacks-design.md), which
is the short document for the owner. The build works from this file and from
[the details file](2026-12-11-no-fallbacks-design-details.md).

Written Fri 2026-12-11 (Pacific) from [the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md),
and revised Mon 2026-12-14 after the owner's review. A fallback is code that quietly does
something else when what it expected is absent, so the symptom disappears. The audit found 61
in the mirror's changes, in ten recurring patterns, and sorted them into three kinds: 32 that
mask a defect (they hide a real problem; items M1 to M32), 14 designed degradations
(deliberate, and visible when they happen; D1 to D14) and 15 change-over shims (kept for old
clients or old data during a transition; C1 to C15). This design does seven things:

- it fixes the cause of every masking fallback it can;
- it removes every shim whose transition is over;
- it retires the old frontend service in Google Cloud and the blob addresses, two addresses
  that serve Google's storage to outside readers;
- it records the git commit of every release, so that a rollback is an ordinary revert and ship;
- it sends every error, from the server, the ships, the pages and the GitHub workflows, to
  one outside service, Sentry, where a person is told and an agent can read the detail;
- it makes work that never ran visible;
- it adds guards so that coding agents, who make almost every change here, stop adding new
  fallbacks.

Nothing here is built. The work starts from `cph-staging` at `97927ba`; the branch has since
moved to `5ff8a66` (Mon 12-14), which changed only documents, the location tables and the
weekly location workflow. Requirements are
numbered: F1 to F13 fix and remove, G1 to G5 stop new fallbacks. The [Terms](#terms) section
defines every other name used below.

This file states each requirement and the terms. [The details file](2026-12-11-no-fallbacks-design-details.md)
holds the rest: the requirements this page cites by range, the tables of sources, kinds,
snapshot states and state a redeploy meets, what goes and stays with the way back, the
61-item table, the new entities and identifiers, the fallback guards' counts, the interfaces,
the fakes, the test for every requirement, the units and their files, the differences from
the code as built, and how the reviews were answered.

## What this work fixes, and what it does not

Of the 61 items, this work fixes or removes 43. One more (listed teams without a team file
[M32]) was fixed before this work, by the third ship on Fri 12-11 of the page-load work (the
earlier project that made pages read static files and measured how fast they draw) (commit
`cdef91a`, "Every team in teams/all gets its team/{n}"); F4.8 adds the check that every listed
team has its file. The 14 designed degradations stay, because each handles a
condition that occurs in normal operation; one gains a visible sign (F10.1) and one a test
(F10.2).

**Not fixed by this work and why**

| Item | Why its cause is not fixed here |
|---|---|
| Invalid time zone, the page uses the UTC date [M27] | The zone comes from The Blue Alliance, and nothing in the data says what the right zone is. A bad zone now fails a health check (a data check run after each cycle), and a person adds the right zone to the event correction table, a checked-in table of corrections to The Blue Alliance's event data (F6.4); until then the page's UTC date stands |
| The old API name and the old site redirect [C12] | Kept because they are used. In the seven days to Mon 12-14 14:03 PT, `api-statbotics.iterativerefinement.com` took 57,455 requests, almost all from one Python program and 290 from another team's server, and the redirect at `statbotics.iterativerefinement.com` sent about 33 browsers a day to the site. The two blob addresses, the third part of C12, are retired (F3.7) |
| The `/apikey` redirect [C13] | Permanent by design: an old link |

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
  (`make check-prepared`) checks that the files pages read are at the data address. **The
  tenet** is the owner's rule, in the root `CLAUDE.md`, that a page reads only static files
  served by Cloudflare, never asks the mirror's server, and makes no request that a
  Cloudflare Worker handles; its two named exceptions are the filtered Noteworthy tab and the
  filtered Upcoming Matches tab.
- Prepared files named below: a **season part** is one of the 11 files a season's team list
  is split into, and the **top-100 file** holds its first hundred teams; a **team part** is
  one of the files the index's list of teams is split into; an **icon sheet** is one image
  holding many teams' icons, and the **icon files** (`icons/{year}/{start}`) hold each team's
  icon as text, from which the pipeline builds the sheets; the two **home files** hold what
  the home page shows.
- Items: **M1 to M32** mask a defect, **D1 to D14** are designed degradations, **C1 to C15**
  are shims; this page names an item in words with its number in brackets. Decisions of [the
  page-load plan](../plans/2026-12-11-page-load-performance-plan.md) are written "plan D18":
  a page's first read of an event it knows nothing of asks for the live copy and the index
  together. Plan D22: a live copy that answers anything but 200 is read through the index.
- Patterns: **P1** a publish step catches its own failure and prints; **P2** a failure is
  recorded only in an `/info` flag (an error field of the server's `/info`) of one process;
  **P3** a scheduled call answers 200, or fails only in the log; **P4** a page turns "missing"
  into an empty list or a default; **P5** a second address is read when the first misses;
  **P6** an environment default names another production or turns a feature off; **P7** a
  broad catch around The Blue Alliance's answers drops data; **P8** a check skips what it
  cannot judge; **P9** shims with no end condition; **P10** documents promise a fallback the
  code no longer has.

Where files are kept:

- **The stores** are the two file stores the mirror uses: Google's storage (the bucket
  `statbotics-staging-site`) and Cloudflare R2. The pipeline's own files (`manifest.json`, the
  snapshots, the tables, the TBA cache archives) stay in Google's storage while the pipeline
  runs in Google Cloud. Everything this work adds goes to R2, and so does anything it has
  reason to move. Only the server and its jobs, as the project's service account, and the
  operator read Google's bucket. It stays publicly readable until the old blob addresses,
  which still answer from it, are retired (decommissioning step 8), and that step makes it
  private, with public access prevention enforced (owner, Wed 2026-12-16).
- **The site bucket** is the R2 bucket `statbotics-site`, publicly readable at the data
  address. **The private bucket** is a new R2 bucket, `statbotics-private`, with no public
  address; it holds the failure record, the evidence objects (kept copies of TBA answers the
  code could not read) and the build archive.
- **The blob addresses** are `blobs-statbotics.popcornpenguins.com` and
  `blobs-statbotics.iterativerefinement.com`, two Cloudflare Workers that serve Google's
  storage to anyone. **The unversioned copies** [C6] are the current season's prepared files
  at their plain names in Google's storage (`teams/all`, `event/{key}`, …), which the pipeline
  writes beside the versioned ones.

Sentry:

- **Sentry** is the outside service that receives errors, on its free plan. A **Sentry
  error** is one event counted against that plan's 5,000 errors a month; a **Sentry log line**
  counts against its separate 5 GB of logs. **The uptime monitor** is Sentry's one monitor
  that calls an address on a schedule and tells a person when it fails. **The cron monitor**
  is Sentry's one monitor that expects a job to report in on a schedule and tells a person
  when it does not. **The page collector**
  is Sentry's program for browsers, running on the site's pages.

Releases:

- A **ship** is one run of `make ship`, the only way to deploy. It first builds both halves
  (the server's image in Cloud Build, the site's static export, the upload tool fetched), and
  only then rolls the server (the Cloud Run service `statbotics-api`) and uploads the site to
  Cloudflare; a release is **live** when that upload ends. The **checks** (the ship check,
  check-prepared and the failure check) then run as the same command's second part. A
  **release** is what one ship put in production, named by the git commit it was built from.
  The **test gate** is `make test`, the contained suite, run before a pull request is merged.
- The **build archive** is where each ship keeps its site build's script files; its
  `builds.json` lists the retained builds. A **retained build** is an earlier site build whose
  script files are still uploaded with each ship, until 7 days after the next shipped build
  (the **carry period**, `KEEP_S` in `docs/superpowers/rig/deploy/site_static.py`), so pages
  a browser loaded from it keep working; F12.6 holds the prepared files to the same period. The **rig** is the deploy tooling in
  `docs/superpowers/rig/`.
- The **declared list** (`backend/tests/data/prepared_files.json`) names every prepared file
  by its path pattern and the pages that read it. The **rehearsal**
  (`backend/tests/test_rollover_rehearsal.py`) publishes fake seasons and checks every declared
  file.

The pipeline and its runs:

- **TBA** is The Blue Alliance. A **cycle** is one run of the pipeline for one season: it reads
  TBA, computes, and publishes. A **full cycle** computes the whole season; a **partial cycle**
  starts from the last cycle's saved objects and computes only what changed. The **current season** is 2027; the **trailing season** is the
  one before, refreshed until its **trailing window** closes on Dec 28. A **live season** is
  the current season, or the trailing season while its trailing window is open. Cloud Scheduler's
  five-minute **tick** calls the **gate**, whose **gate probe** asks TBA for changes and starts a
  cycle when it sees one. `chain_pending` is a flag in the index asking for a full
  current-season cycle. The **sweep** is the daily job that revalidates one past season. The **blob
  collection** is the nightly job that deletes prepared files the index no longer names. The
  **icon update** is the daily job that rewrites a live season's icon files when a team's
  avatar changes. A **reprocess** is the operator's rebuild of one season from TBA
  (`make reprocess-year`). The
  **viability probe** asks TBA whether an offseason event has enough teams and matches. The
  **EPA seed** is the earlier seasons' ratings a season starts from. The **pipeline lock** lets
  one heavy job run at a time in a server process; while a cycle holds it, the gate probe, a
  trailing cycle and the sweep skip.
- A **snapshot** is a cycle's saved objects, which the next partial cycle starts from.
  **Windows** are the date ranges, in a season-wide file, during which its events are
  **unsettled** (from start until 48 hours after the end); after its window an event is
  **settled** ([F14](#f14-settled-events)). A past season's files sit under an
  **epoch**, named in the index by `hist_epoch`.
- A cycle writes prepared files and the index, then the **follow-on files** (the two home
  files, the live copies, the icon files), then the snapshot.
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
  started and last finished successfully, and its recent failures and notes. The **failure
  check** reads it against the clock. A **failure** counts toward the failure check; a
  **note** is shown but never counts. Each has a **kind** from a fixed list and at most one
  **subject** (a prepared file's path, an event key or a season year).
- The **allowed-fallbacks list** names every designed degradation the code keeps. The
  **fallback guards** are the two tests that fail on a fallback not on it.
- **The operator** is whoever runs a ship or a reprocess, a person or an agent. **The
  coordinator** is the agent that runs the build of this design, and the **build record** is
  its written account of that build, where each step done by hand is noted with its result. A
  **unit** is one strand of that build, named U1 to U8
  ([units](2026-12-11-no-fallbacks-design-details.md#units-of-work)). The three ships
  of this work: the **seeing ship** records failures and releases, starts reporting to Sentry
  and runs the checks; the **failing ship** makes publish failures fail and retires the way
  back; the **one-address ship** removes the second address.

## Releases and rollback

A rollback is shipping again with different code: going back to the release before the one
just shipped. Anything more involved is fixed and shipped as a new release.

- **F12.1** A release records its commit. `make ship` reads it once and stamps it into what it
  builds: every page's footer ends with "Release " and its first 12 characters, in small text,
  and the server reports it in `/info` (one line of the
  ship check compares both with the commit shipped). The `builds.json` entry of the build
  gains the commit and the time it went live, written when the upload ends.
- **F12.2** **Going back one release.** The previous release's commit is the one before the
  newest in `builds.json` (for the first release after this work, the commit in production
  before it, from the git history). Revert, on a branch, the merges since then that changed
  `backend/`, `frontend/` or `docs/superpowers/rig/` (`git revert -m 1`, newest first);
  documents-only merges stay. Check that `git diff <commit> -- backend frontend
  docs/superpowers/rig` prints nothing; open the pull request, run the test gate, merge it,
  pull, `make ship`. The test gate always runs, so a revert done wrong is caught before
  production. The later fix starts by reverting the revert.
- **F12.3** **The rule that keeps it safe.** The previous release can always live with what the
  new release has written; a change it could not live with ships in two releases (the writer of
  the new shape first, its reader in the next), as the page-load work did. The
  [state table](2026-12-11-no-fallbacks-design-details.md#what-the-previous-release-meets) says
  what the previous release does with each kind of newer state. A release that changes the
  site's packages or the server's base image says so in its pull request.
- **F12.4** The ship prints the time from its start to live; over 5 minutes is printed as a
  finding, never a failure. The checks report on their own, after.
- **F12.5** **The build archive lives in the private bucket**, at `site-builds/`. The archive
  exists because each upload to Cloudflare replaces the site's whole file set, while a browser
  keeps a build's HTML for up to 4 hours and asks for that build's script files by name; the
  ship gets the retained builds' files from the archive and uploads them again. The files are
  build output and are not in git: taking them from GitHub would mean building every retained
  build again at every ship, and the rebuilt files keep their names only while every package
  resolves as it did. The move takes three ships, so that going back one release always finds
  an archive that holds the release it leaves:

  | Ship | Writes each build to | Reads retained builds from |
  |---|---|---|
  | Before the seeing ship | the coordinator copies Google's archive to the private bucket once | — |
  | The seeing ship | both archives | Google's |
  | The failing ship | both archives | the private bucket's |
  | The one-address ship and after | the private bucket's | the private bucket's |

  The ship reads and writes the archive with the Cloudflare token it already holds, several
  files at a time, and F12.4's printed time shows what the move costs.

  Each archive holds `builds.json`, its list of builds, from its start. An archive without it,
  or whose list cannot be read, is an error in every read of the list, Google's archive as
  the private bucket's: the ship stops before the roll, with nothing built or written, and
  the error names the archive and what to check. Only a new archive starts with no list, by
  one deliberate step that writes an empty one (decided Tue 12-15).
- **F12.6** **Prepared files change only by adding, for at least the carry period** (owner,
  Wed 2026-12-16). A tab of any retained build runs that build's code for as long as the
  build is retained, and reads the prepared files as they are written now; a new page reads
  files written before its pipeline changed (past seasons' settled files, files not yet
  rewritten, the browser's stored copies). So every prepared file stays readable in both
  directions:
  - **Allowed at any time:** adding a field, or adding a file. Code that does not know a
    field ignores it (every page reads a file with `JSON.parse` and no check of its keys).
  - **Not allowed while a retained build reads it:** removing or renaming a field, changing
    a field's type or meaning, changing a file's address or structure (a list made a map,
    a field moved into another), or removing a file.
  - **A removal** goes in three steps: ship the code that stops reading the part; wait until
    no retained build reads it, that is 7 days (the carry period) after the first build
    whose code does not read it was marked shipped in `builds.json` (its ship log's
    `site_static: build … shipped` line), with no ship of code that still reads it since (a
    going back, F12.2, starts the wait again); then ship the writer without it. A rename is
    an addition, a move of every reader, and a removal.
  - **A page that needs a new field** ships after the writer and after every file it reads
    carries the field, past seasons' files included (F12.3; the two releases in
    [DEPLOY.md §1](../rig/deploy/DEPLOY.md#the-checks-inside-make-ship)). A page does not
    cope with a file that lacks it: that is a fallback.
  - The pipeline's own reads of its published files (the Upcoming files read the other live
    season's `events/{year}` and `event/{key}`) follow the same rule.

  A tab open longer than the carry period is not covered: its build's files are gone too
  ([DEPLOY.md §10, "The carry period"](../rig/deploy/DEPLOY.md#10-static-site)). No test
  checks the rule: the declared list names files, not their fields.

**Measured time.** `make ship` took 3 min 21 s, 3 min 24 s and 3 min 34 s to live on Fri 12-11
(the page-load work's ship records); the image build was 1 min 37 s to 1 min 51 s of that, from
scratch each time. Building both halves before the roll moves no time, only order. The ship
check took about 4 min 30 s after (its 6 minutes less its 90 s wait); check-prepared and the
failure check have not been timed inside a ship. The test gate took
93 s and 103 s. Going back is live in about 6 min 15 s: the test gate (up to 103 s), the ship
(up to 3 min 34 s) and about a minute, estimated, for the revert, the pull request, the merge
and the pull. A visitor who loaded
the bad release keeps its page for up to 4 hours. An outage of Docker Hub or PyPI fails the
image build, and of the package registry the upload tool's fetch, both before anything in
production changes; an outage of GitHub stops the pull request, not the ship. Cloud Run's
traffic shift and Cloudflare's version rollback are not used: production would differ from the
branch head and the two halves would move apart.

**Whoever merges ships at once.** A merge into `cph-staging` does not ship by itself: whoever
merges pulls the primary checkout and runs `make ship`, as today, and the root `CLAUDE.md`
gains that as a rule. The one exception is the weekly location workflow, which merges its own
pull request and does not ship; the next ship carries its change. Shipping from GitHub
Actions is not built, because GitHub would then
hold deploy rights over the whole Google Cloud project and a Cloudflare token that reaches
every Worker, the DNS and every R2 bucket in the account.

## Retiring the way back and the blob addresses

The way back reads the old prepared-file address in Google's storage, pings the server from
live event pages, and cannot be rebuilt from today's branch: its `Dockerfile` does not build
with the site's static export. It is retired and decommissioned. Code and documents that exist
only for it go. The full table, piece by piece and reader by reader, is in the
[details file](2026-12-11-no-fallbacks-design-details.md#the-way-back-what-goes-and-what-stays).

- **F3.1** In the failing ship, the retirement unit (U8) removes everything that exists only
  for the way back [C8 to C11]: its routes on the server, its build and deploy steps, and
  every mention of it in the documents. The writing of the unversioned copies [C6] stops in
  the same ship. `make smoke` and `make verify-trailing`, which read the removed routes and
  the unversioned copies today, read through the index and the public API instead. In the
  three days to Mon 12-14 the server's page routes took about 65 calls that were not Cloud
  Scheduler's, from a few browsers and from the old frontend itself (Cloud Run's request
  log); no outside program called them.
- **F3.2** **What looks like part of the way back and is not.** Six neighbours of the removed
  code have another user today, so they stay:

  | What | What it is | Who uses it today |
  |---|---|---|
  | The server routes of the two filtered tabs | The routes behind the filtered Noteworthy tab and the filtered Upcoming Matches tab | Those two live pages, the tenet's two named exceptions. They sit in the same folder as the ten page routes F3.1 removes |
  | The file builders in `backend/src/site/` | The code that turns the pipeline's data into prepared files | The pipeline, at every cycle. The removed page routes called them too |
  | The full `manifest.json` | The pipeline's own index of what it has published | The pipeline. Only the promise to keep its layout for the old frontend ends [C8] |
  | The proxy Worker `statbotics-proxy` | The Worker in front of `api-statbotics.popcornpenguins.com` | Every caller of the API. Only its entry for the site's address goes |
  | The old API name and the old site redirect [C12] | `api-statbotics.iterativerefinement.com` and the 301 at `statbotics.iterativerefinement.com` | Outside programs and old links, in the numbers given under "Not fixed by this work and why" |
  | `make site-route-show` | A read-only command that prints which Worker the site's address points at | Decommissioning step 1. It is removed after the decommissioning; its siblings that switch the route go in the failing ship |

- **F3.3** **`team_to_events` is kept** [C15]. The Events page reads it for a reader who
  follows a team, to put the events of followed teams first
  ([remaining features, section 3](2026-12-15-remaining-features-design.md#3-events-order)).
  It is declared with that reader in `prepared_files.json` and, as a live season's
  season-wide file, carries its `unsettled` windows.
- **F3.5** The icon files leave Google's storage. These are the files `icons/{year}/{start}`
  [C7] that hold each team's icon as text, which the pipeline reads for a team's earlier icon
  and to build icon sheets: 275 files, 11 for each season from 2002 to 2027 except 2021, which
  has none. Their one home becomes the site bucket, for three reasons. The site bucket already
  holds a copy of each, with the same bytes, written first at every write. Nothing there
  deletes them. And a lost file can be rebuilt by the icon update or a season's reprocess, so one
  copy without versioning is enough. check-prepared fails unless every season but 2021 has
  its 11. The paths, the readers and what was checked are in the
  [details file](2026-12-11-no-fallbacks-design-details.md#f3-the-icon-files).
- **F3.6** The icon move: (1) every file in Google's storage has a copy in the site bucket with
  the same MD5 (275 of 275 on Sat 12-12, by HEAD); (2) the failing ship switches the readers
  and writers to R2, and check-prepared passes and the next icon update finishes; (3) the copies
  in Google's storage go with the decommissioning, one release later, so going back from the
  switch finds them. Retained site builds keep reading the copies in the site bucket.
- **F3.7** **The blob addresses are retired.** After this work they would serve only files that
  no longer change, and almost nobody asks them now. The old one took one request in the
  seven days to Mon 12-14. The Worker behind the newer one took 1,800 to 2,600 requests a day
  while the site's pages still read through it; after the page-load work's ships of Thu 12-10
  and Fri 12-11 that fell to 106, 18 and 2 on the three days to Mon 12-14 14:35 PT
  (Cloudflare's count of the Worker's requests). A program that polled it would leave a
  steady floor, and there is none: what remains is old open tabs running out. No
  notice is posted. The failing ship
  stops writing the unversioned copies. The decommissioning deletes the two Workers, their
  routes and their DNS records.
- **F3.8** **The unversioned copies are deleted**, at the decommissioning. With the blob
  addresses gone their only remaining reader would be someone asking Google's bucket directly,
  who would otherwise find stale files that look current. The pipeline only writes them, and
  no page reads them. The deletion goes by the list of paths in the pipeline's index
  (`manifest.json`), never by a pattern over the bucket, because they sit at the top of the same bucket as the pipeline's own files.
- **F3.4** The decommissioning runs only after the release that follows the failing ship, so
  going back one release never restores code or documents that point at something deleted.

### Decommissioning

After the one-address ship is live and checked (F3.4), in this order; each step's expected
answer is seen before the next. Every `gcloud` command takes `--project statbotics-staging`.
Steps 5, 6 and 8 cannot be undone, and each comes after the step that shows nothing uses what
it deletes.

1. `make site-route-show` prints `statbotics.popcornpenguins.com/* -> statbotics-site`.
2. `deploy.sh proxy` (F3.1: one checked upload of the `statbotics-proxy` script, then the log
   export the upload resets set again (F13.8), nothing else).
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
7. Cloudflare's count of the blob Worker's requests for the last seven days is at or near
   zero, as it was heading on Mon 12-14 (F3.7). If
   the count has risen, `wrangler tail statbotics-blob-proxy` shows who asks, and the owner
   decides whether to wait.
8. `deploy.sh blobs-retire` (added by U8: checked calls) deletes the two blob
   Workers, their routes and the DNS records `blobs-statbotics` in both zones. Both names then
   stop resolving. They can be made again only from the git history. It then makes Google's
   bucket private (public access prevention enforced, every `allUsers` or
   `allAuthenticatedUsers` binding removed); a refused Cloudflare call stops it before that.
   Reversible: the binding can be added back once prevention is turned off.
9. `make unversioned-delete` (added by U8) prints how many paths the pipeline's index
   (`manifest.json`) lists, then deletes exactly those objects from Google's storage (F3.8). Recoverable for 7 days by the bucket's
   soft delete.
10. `gcloud storage rm --recursive gs://statbotics-staging-site/icons/` (F3.6) and
    `gs://statbotics-staging-site/site-builds/` (F12.5). Recoverable for 7 days by the
    bucket's soft delete.

## How failures are seen

Two things work together. The mirror's own **failure check** knows whether each piece of
recurring work ran and whether it failed. **Sentry** holds the detail of every error and tells
a person. The thresholds, kinds, snapshot states and write rules are in the details file.

**The centre is the last successful finish.** Every source has a "late when" rule: a daily job
is late after 26 hours without finishing successfully; the tick after 15 minutes. A cycle runs
only when the gate probe sees a change, so the tick records "change seen", and a cycle source is
late when a change seen 20 minutes ago has no cycle finished since; a set `chain_pending` counts
as a change seen. A long run writes its start, and a start with no finish in time reads as not
finished. So a killed cycle, a call the server makes to itself to start a cycle that never arrived, and
a stalled instance all show as late, though no code caught anything.

**The failure check answers whoever asks.** It is the route `GET /v3/data/failures`. It answers
200, or 503 with each failing source and its reason: `late`, `failed`, `not-finished` or
`record-unreadable`. The server answers while any pipeline runs (F4.9).

**Sentry's uptime monitor asks between ships** (F13.5). It calls the failure check every five
minutes. A failing or late source answers 503, and a down or stalled server does not answer;
after two failed calls in a row Sentry mails the owner, and again when the check recovers. So
one monitor covers every scheduled source, with no monitor per job. It cannot see a page
broken while its data are fine; the ship check and the page collector see that.

**The ship asks the failure check itself, not Sentry.** `make ship` and `make failure-check`
count no answer as failing after three tries of up to 30 s each, which outlast the slowest
start-up seen (51 s). The ship asks with its own start time; a failure first recorded before
that, or a source already late before it, is printed as standing and does not fail the ship.
The ship check and check-prepared judge what is there now, so after going back they can report
files the bad release wrote until a cycle rewrites them; the release is live by then, and they
report it. A ship therefore works while Sentry is down.

**Writing and reading the record.** Each source has its own object in the private bucket,
written once at a run's end and, for long runs, once at its start, conditional on the object
being unchanged since it was read. A run whose record write fails fails, and its source turns
late. A source with no object yet is late by its own rule, counted from the time in
`failures/_started.json`, which the seeing ship's `make ship` writes once if absent and nothing
else creates. A record the failure check cannot read, `_started.json` included, is
`record-unreadable`.

**What clears a failure.** A failure stays visible after it last occurred for the time its
source's row in the sources table gives, even if a later run succeeds. A season whose sweep failed stays failing until that
season next reprocesses successfully. A failure naming a path TBA no longer has stands until TBA
answers that path again or a person settles it ([F2](#f2-tbas-answers-are-read-for-what-they-say-p7)).

**Pausing for a reprocess.** `make pause-cron` pauses the five Cloud Scheduler jobs and writes a
pause window ending after six hours (`HOURS=n` to change it); `make resume-cron` resumes them and
deletes it. `make reprocess-year` writes a one-hour window and resumes the jobs and deletes it on
every exit, failure included. While a window holds, scheduled sources are not late, so the
uptime monitor stays quiet; an expired window is ignored, and the tick's own lateness shows
jobs still paused.

**What is public and what is not.** The failure check's answer and `/info` are public. They
carry only source, kind, subject and times, and each source's last run's outcome (`ok`,
`failed`, `stopped`) and duration; a subject must match the pattern of a prepared
file's path, an event key or a season year. The full error and its traceback go to Sentry,
which only the owner's account can read, and to the server's own log. No key, token, request
header, cookie or visitor network address goes to either; a request's path and query string
do (F13.3).

**TBA's answers.** Whether an answer from TBA is a note or a failure depends on what it says;
[F2](#f2-tbas-answers-are-read-for-what-they-say-p7) gives the rule.

### F13. Errors go to Sentry

Today an error lands in a Cloud Run log line, a flag in one process's memory, an operator's
terminal or a visitor's screen, and nobody is told. That is how fallbacks go unnoticed. From
the seeing ship on, every error goes to one place.

Sentry's free plan allows 5,000 Sentry errors, 5 GB of Sentry log lines, one uptime monitor,
one cron monitor and one user a month, and sells no extra volume (its pricing page, read Mon
12-14). When the 5,000 are spent, Sentry drops further errors until the month ends. The
requirements below are shaped by that.

- **F13.1** **The server and the pipeline.** Every failure a run records, and every error a
  route does not catch, goes to Sentry with its full error and traceback, the release's commit,
  and its source, kind and subject where it has them.
- **F13.2** **A standing failure costs one Sentry error.** The failure record already knows
  whether a failure is new or standing. A failure is a Sentry error when it is first recorded;
  while it stands, each repeat is a Sentry log line. A note is always a Sentry log line. So a
  job broken at every tick for a month costs one Sentry error, not 8,640. An error outside any
  run (a public API route that fails on every call) has no record to consult, so the server
  sends at most 10 Sentry errors a day for each distinct error from each process, and the
  rest as Sentry log lines. A source the failure check finds newly late or not finished is
  also one Sentry error, sent by the server when it first finds it; otherwise a job that
  turned late while the failure check was already failing for another reason would send no
  mail. A server that is down while the check is already failing still sends none.
- **F13.3** **No secret reaches Sentry.** No key, token, request header, cookie or visitor
  network address is sent. A request's path and its query string are sent, because they help
  find a problem particular to one kind of data, and the mirror's addresses carry no
  personal data and no secret: the public API takes no key or token in a query string, and
  the TBA key travels only in a header of the server's own requests to TBA. A secret value
  is removed wherever it appears, a query string included, and so is an R2 storage address's
  host and query string (which could only be a request signature) and a Google storage
  address's query string (a resumable upload's `upload_id` or a signature, each standing for
  authorisation to that object). The proxy Worker's exception lines, which Cloudflare's own
  export sends (F13.8), carry the exception's message and the Worker's name, version and
  data centre, and no request header, address or place. A test's failing fake
  raises an error that holds a Cloudflare R2 host and the TBA key, and neither reaches
  Sentry, the failure check's answer or `/info`.
- **F13.4** **Ships.** A step or check of `make ship` that fails goes to Sentry with the
  release's commit and the failing lines. A report Sentry does not accept is printed and never
  fails the ship or a run: Sentry being down must not stop the mirror. That is a designed
  degradation, on the allowed-fallbacks list.
- **F13.5** **The uptime monitor** calls the failure check at the server's own `run.app`
  address every five minutes, waits up to 30 s, and alerts after two failures in a row. A
  ship's roll does not mail: the new revision answers within a minute, so at most one call
  fails. The coordinator creates the monitor after the seeing ship (F13.10).
- **F13.6** **Pages.** The page collector reports two things: an error the page's code did not
  catch, and every status line a page shows, with the prepared file's path and the answer's
  status. The second is how a missing file is heard of from a real visitor. Four conditions:
  - Before the page's content is drawn, the only part of the page collector that runs is a
    few lines in the page that keep an error for later. The rest loads after the content is
    drawn and then sends what was kept. The page-load work's harness, which measures the time
    from navigation to content drawn, shows that time unchanged.
  - The collector's script is one of the site's own static files. Only the report itself goes
    to Sentry.
  - A report carries no cookie and nothing that identifies the visitor.
  - One browser sends each distinct error at most once a day and at most 5 reports per page
    load, and a build setting gives the share of browsers that report at all (it starts at
    all of them), so one page bug cannot spend the month's allowance. `DEPLOY.md` §2's
    checklist gains reading the month's Sentry use at every ship; the operator lowers the
    share when it runs high.

  A report is a request from a page to a third party, as is a team's robot photo, which the
  team and match pages fetch from The Blue Alliance (`/team/frc{n}/media/{year}`, with The
  Blue Alliance's public key written in `frontend/src/constants.tsx`) and then load from the
  image host the answer names. So is the match page's video, which it shows in YouTube's
  embedded player (`https://www.youtube.com/embed/{id}`), and the player loads its own scripts
  and the video from YouTube and Google (owner, Wed 2026-12-16: the player stays, with no
  change for a visitor). So are the match schedule templates the event page's Simulation and
  SOS tabs read, when they simulate a schedule, from Cheesy Arena on GitHub
  (`https://raw.githubusercontent.com/Team254/cheesy-arena/main/schedules/{teams}_{matches}.csv`,
  in the tabs' worker). They are not in the store of prepared files because Cheesy Arena's
  licence allows redistribution only to contribute to Cheesy Arena, so publishing them from
  the mirror's public bucket is not clearly allowed (owner, Wed 2026-12-16: keep reading
  GitHub, with no change for a visitor). So is Cloudflare's Web Analytics beacon, which
  Cloudflare writes into every page it serves to a browser, by a setting of the site's zone
  (the export holds no such tag): a module script
  (`<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/…"
  data-cf-beacon='{"version":…,"token":…,"spa":2}'>`, before `</body>`), which loads from
  `static.cloudflareinsights.com` and posts its report of the page's load to the site's own
  address `/cdn-cgi/rum`, answered by Cloudflare (seen in a browser's load of the live home
  page, Wed 2026-12-16; owner, the same day: it stays). So the tenet "pages read only static
  files" gains this exception, exactly:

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

  Ad blockers commonly block Sentry's address, and the usual way round them is a Worker of
  one's own, which the tenet forbids. So reports arrive from some visitors, not all. That is
  enough to find a defect: a broken page breaks for everyone, and one report shows it.
- **F13.7** **Reading.** An agent in the development environment reads Sentry through Sentry's
  own interface with one token, `SENTRY_AUTH_TOKEN`, from its environment. The two addresses
  reports are sent to are plain settings, checked in with the rig's other settings; the pages'
  one is public by nature.
- **F13.8** **The API's proxy Worker.** An exception in `statbotics-proxy` reaches Sentry
  through Cloudflare's own export of Worker logs, turned on by `make proxy-logs-export`
  (`proxy_logs.py`), which changes nothing else of the Worker. Only exceptions are exported:
  the Worker's invocation logs, one line per request, are off, as the API's own lines send
  no line per request (F13.12), and both sampling rates are 1 so that no exception is
  dropped. Its lines carry what F13.3 lists for them. An upload of the Worker's script
  resets the export, so `deploy.sh` sets it again after each upload.
- **F13.9** **GitHub workflows.** The repository has two: the weekly location workflow, which
  remakes the location tables every Monday and merges its own change, and upstream's lint
  check, which runs only for upstream's `master` and so never for the mirror's branch.
  - Every workflow ends with a step that runs when an earlier step failed and sends a Sentry
    error with the workflow's name, the failed step and a link to the run. A test fails on a
    workflow file without that step, so a workflow added later is covered too.
  - The weekly location workflow also reports in to Sentry's cron monitor when it starts and
    when it finishes. Sentry alerts when a Monday passes without a run, which a failure step
    can never report. That happens: GitHub stops a repository's scheduled workflows after 60
    days without activity, and a fork's schedule can be switched off.
  - The workflows read the address for reports from the rig's checked-in settings, so GitHub
    gains no secret for this.
- **F13.10** **The coordinator sets Sentry up, by one repeatable command.** Once the owner has
  made the Sentry account and put its token in the Keychain, `make sentry-setup` creates, or
  corrects when they exist: the two projects (one for the server, the rig and the workflows,
  one for the pages), each set not to store visitors' network addresses; the uptime monitor
  with F13.5's values; the cron monitor with the location workflow's schedule; and mail to
  the owner on a new issue and on either monitor; Sentry's spike protection switched on for
  both projects; and Sentry's filters for web crawlers, browser extensions and old browsers
  switched on for the pages project, and its missing-chunk filter (`chunk-load-error`) and
  hydration filter (`react-hydration-errors`) switched off there (owner, Wed 2026-12-16; why, in
  [the issue hygiene design](2026-12-16-sentry-issue-hygiene-design.md)). The command prints
  what it found and what
  it changed, and fails naming anything Sentry's interface would not let it set, which the
  coordinator then reports to the owner. That Sentry's interface can create an uptime
  monitor is seen in Sentry's own tooling, not in its published reference.
  Sentry's spike protection is a backstop only: on this plan it starts discarding at roughly
  500 errors an hour for a project, so ten such hours would spend the month. Sentry's limit
  per reporting key is sold only on its Business plan. The limits that protect the 5,000 are
  the mirror's own, in F13.2 and F13.6 (Sentry's documentation, read Mon 12-14).
- **F13.11** **Every run sends run lines** (owner, Tue 12-15). Each run of the failure record
  sends a Sentry log line at its start and one at its finish, ticks included, and a run
  skipped because the pipeline lock was held sends one line; so a healthy day leaves evidence
  in Sentry that the pipeline ran. The finish line carries the run's outcome, its time against
  its limit, what it did and the leading indicators that warn of trouble before it is a
  failure; a run that an exception stops still sends it. An indicator that crosses its
  threshold is a note of its own kind, whose log line, unlike other notes', is sent once while
  the note stands. The lines cost about 0.3% of the
  5 GB a month and are capped per day. The design is
  [the run lines design](2026-12-15-pipeline-run-lines-design.md).
- **F13.12** **API latency goes to Sentry** (owner, Tue 12-15: "so we have a single source of
  truth for the most important information"). The server sends a log line for every request
  slower than a threshold that is a setting (`API_SLOW_S`, 1 s, to be lowered once server
  changes ship), a five-minute summary line per route family and run state whose histogram gives
  the median and 90th percentile of any period from Sentry, and a line with the request thread's
  stack when the event loop stalls; an interval whose public API 90th percentile is over 5 s is
  the note `api-slow`, sent once while it stands. Measuring and sending never changes, delays or
  fails an answer; the lines cost about 1.1% of the 5 GB a month and are capped per day. The
  design is [the API latency lines design](2026-12-15-api-latency-lines-design.md).

The mirror keeps its own lateness rules and its small failure record. Sentry's paid plan
would replace them with a cron monitor per job; the free plan has one, so the mirror's failure
check does that work and the one uptime monitor watches it. The one cron monitor goes to the
weekly location workflow, the only scheduled work that runs outside the server, where the
failure check cannot see it.

## Part 1: fixing and removing

Each requirement states an outcome; the details file's
[Verification](2026-12-11-no-fallbacks-design-details.md#verification) gives its test, and the
[change-over](#change-over) its ship.

### F1. A cycle stops when a store fails, and carries on past one bad file (P1)

Covers M1 to M4, M9, M18 to M23 and M29. What a cycle does with a failure depends on its cause:

| What fails | What the cycle does | What a visitor sees |
|---|---|---|
| A call to one of the stores, after its retries | Stops where it is, and writes no snapshot | Every page holds at the last good cycle until the store answers; each failed tick adds five minutes |
| An input to computed numbers (F1.7) | Stops, the same way | The same |
| One file cannot be built from data that was read | Carries on; that file keeps its last copy | That one page is stale; the rest move |
| TBA is down, limited or unreadable (F2) | Carries on, holding each decision as it was | Data from TBA waits; nothing is dropped |

If the stores do not answer, the mirror cannot work, and a half-published cycle would make
pages disagree; so the cycle stops and tries again whole. One bad event or one bad team page
is a different thing: stopping for it would freeze a weekend for every other event.

- **F1.1** No file a cycle owns is skipped silently. A call to a store that still fails after
  its retries stops the cycle and is recorded with the file's path. Nothing more is written:
  before the index, nothing of the cycle is published; after it, what the index names stays
  published and the follow-on files not yet written wait for the next cycle.
- **F1.2** A current-season publish is always given the teams list.
- **F1.3** A team page that should change and was not published is published by a later cycle.
- **F1.4** The snapshot is a cycle's last write; a cycle that stops writes none, so the next
  tick sees the same change again, runs the cycle again and writes whatever is still missing,
  follow-on files included.
- **F1.5** A live copy that differs from the index is repaired at the next tick, and is a
  failure once it has differed for 15 minutes.
- **F1.6** The rehearsal injects a failure at every publish step F1.1 covers.
- **F1.7** Inputs to computed numbers never degrade: a failed or partial read for the EPA seed
  stops the cycle; a failed read of the table index (the API's own list of its table files) fails the read; a
  season the table index says has tables, with no file matching, is an error, not "no rows". Carrying on without them
  would publish wrong numbers that look right.
- **F1.8** The current season's Noteworthy and four Upcoming files are built from the cycle's
  own objects, as past seasons' Noteworthy already is, so they need no read that can fail.
- **F1.9** A file that cannot be built from data that was read keeps its last copy and is a
  failure naming the file; every other file publishes; every later cycle builds that file
  again, changed or not, and its failure stays until it builds. Carrying on here is a
  designed degradation, decided by the owner and on the allowed-fallbacks list.
- **F1.10** **Calls to the stores are retried a bounded number of times, then fail.** The R2
  client already makes five tries. Google's storage client retries by its library's defaults,
  which this work leaves as they are (not measured). A read of the API's tables is tried again at 5, 10 and
  20 s, because the tables re-sync for up to 30 s after a write and a fresh read can fail
  meanwhile. TBA needs no retry inside a run: the five-minute tick is the retry, and F2.1
  holds each decision meanwhile.

### F2. TBA's answers are read for what they say (P7)

Covers M14 to M17, from the code and the answers recorded in `backend/tests/data/tba/`.

- **F2.1** An outage (5xx, a timeout, no answer) or a 429 is a note, and the decision it would
  have informed stays as it was: an offseason event keeps its inclusion (one met for the first
  time stays out until TBA answers), the viability probe has no result, an event keeps its
  stored rankings.
- **F2.2** A 404 or an empty list is read as "no such thing", for a path the mirror has never
  held. No error answer from TBA removes or blanks data that was stored or published (owner,
  Tue 12-15: "if TBA has a hiccup it would break our site"). A 404 for a path the mirror holds
  means TBA no longer has what it had: the stored answer and everything published from it stay,
  and a failure naming the path (`tba-gone`) stands until TBA answers that path again or a
  person settles it in the list of settled paths. Every reader, the daily sweep included, reads
  TBA's answers by this rule and F2.1 and F2.3.
- **F2.3** A 401 or 403 is a failure (`tba-rejected`). Any other answer the code cannot read is a
  failure naming the event: an unparseable match is not counted, an unreadable viability answer
  leaves the event unjudged, an unidentifiable ranking row is dropped from the ranks. It clears
  with the next readable answer, or 48 hours after the event's end.

F2.4 and F2.5 (details file): an unknown district fails a health check; an unreadable answer is
kept as an evidence object in the private bucket, one per distinct body per path per day, JSON
only, with no request headers.

### F3. The way back and the blob addresses are retired (C6 to C12)

In [Retiring the way back and the blob addresses](#retiring-the-way-back-and-the-blob-addresses).

### F4. Failures are recorded where something looks (P2, P3, P8)

- **F4.1** The failure record and the failure check work as [How failures are seen](#how-failures-are-seen)
  says, and `/info` shows the record's public part.
- **F4.2** Health check results are kept per season.
- **F4.3** The failure check's answer and `/info` hold only what "What is public and what is
  not" allows (tested with F13.3).
- **F4.4** `make ship`'s second part runs the ship check, check-prepared and the failure check
  straight after live, and exits non-zero when one fails for this release, printing the failing
  lines. The old `/info` flags leave with the record that replaces them, in the seeing ship
  (F5.7).
- **F4.5** A scheduled call that did not do its work answers an error [M11, M12].

F4.6 to F4.10 (details file): the snapshot's three states, a refused or absent snapshot
starting a full cycle by itself, in the seeing ship [M24]; checks that fail on what they
cannot judge [M25, M30, M31]; check-prepared's wider coverage; every pipeline route off the
server's event loop [M13]; `make schedule` managing all five jobs.

### F5. Settings are stated, never defaulted (P6)

Covers M5 to M8 (F5.1 to F5.7 in the details file): `PROD` must be exactly `True` or `False`; in
production every required setting is read through one helper that raises naming it; the start
command checks them before the server starts (F5.2); `make ship` refuses to roll a service that
lacks one (F5.3); the export refuses to build without its settings; production has no mode in
which the pipeline stops copying prepared files to R2 (the R2 mirror, which a missing setting
turns off today), nor the tools built for turning it on. That a revision whose container exits before it
listens never serves is Cloud Run's documented behaviour, believed; F5.2's contained test shows
the exit, and if the belief were wrong F5.3 still stops the roll. **F5.5** The TBA key in the
backend's source leaves it and is treated as public:
it is not the key the server uses (compared by digest on Mon 12-14, neither printed), so no
new key is needed. The same public key stays in `frontend/src/constants.tsx`, where the robot
photo helper uses it (F13.6).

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
it [C1 to C3, C5, C14]; the deletion of a returning visitor's old `v6_` entries in the
browser's store [C4] goes at the one-address ship, after which such entries stay in that
browser unread; C15 stays as F3.3 says and C7 moves as F3.5 says; no document promises a
fallback the code lacks.

### F10. Two designed degradations made visible or tested

- **F10.1** A page that draws a stored copy because its read failed [D1] says so on one line, where
  the status line would be: "Could not update this page's data. Showing a copy from Fri, Dec 11,
  7:41 PM." The browser writes the date and time in the visitor's own language and time zone;
  the example is US English.
- **F10.2** A refused avatar keeping the latest earlier icon [D5] is tested.

### F11. What fails today is fixed first

- **F11.1** Every California district team of a live season has a half. The health check
  `ca_team_without_half` fails in production for teams 12476 and 7335 in 2027; neither is in
  the 2026 or 2027 location table, because FIRST has no address for them. The builder places
  a team from FIRST's address or, when FIRST has none, from the city TBA gives for the team,
  by the rule it already uses to place an event's city: the half of FIRST's teams registered
  in that city. No postal code is needed. TBA gives Clovis for 12476 and Sunnyvale for 7335
  (asked Mon 12-14). A team neither source places fails the builder, naming it. The
  coordinator remakes both tables. The weekly location workflow has the two settings it
  needs: on Mon 12-14 the Actions secret `TBA_AUTH_KEY` was set (the server's key, which then
  has two homes), Actions may create pull requests, and a run started by hand succeeded. The
  workflow now tests and merges its own change: its pull request 96 merged at 14:30 PT.

F11.2 to F11.4 (details file): the five scheduled jobs have drifted from what the rig creates
(the blob collection's deadline is 180 s where it needs 1800 s, two jobs call the old API name
and one an older address, and `deploy.sh` creates four of the five), and all five were paused
at one moment on Fri 12-11. `make schedule` corrects them and `make resume-cron` resumes
them, both before the seeing
ship, and the coordinator runs the ship check and check-prepared read-only before it, fixing
what they report; the blob collection's fix ships in the seeing ship.

- **F11.5** Each server process downloads the API's tables into a temporary folder named
  by its process id and removes it when it exits. The next process to make its folder
  removes every such folder whose process id no process holds. A process id held by a
  process this one may not signal (another user's, on a shared machine) is held all the
  same: its folder stays.

### F14. Settled events

A designed degradation, decided by the owner on Tue 2026-12-15. Off-season events are
entered at TBA by their own volunteers: playoffs may never be entered, a robot that played in
another's place may be on no alliance, a match may have no time. The mirror records the best
data it can, and once an event is settled goes with that data, and shows it without an error.

- **F14.1** A settled event that played is Completed, whatever its playoff results; an event
  that played no match keeps its status. Before it settles nothing changes. The rule is
  applied at the end of every cycle's ingest (`settle` in `backend/src/data/tba.py`), so every
  reader of the status agrees, and a partial cycle that passes an event over completes it too.
  A visitor sees the event as Completed: no "Ongoing" line in the event lists, no Win Event,
  and the tabs its matches call for.
- **F14.2** The mirror computes what the same data allows. A robot that played a playoff match
  in another's place, which the alliance list does not name, is on the alliance of the side it
  played on. A match TBA gives no time is placed after the event's latest timed match of an
  earlier round, so the EPA replay rates the playoffs after the qualifications.
- **F14.3** What cannot be known is a note, not a failure: a team in a playoff match on no
  alliance at a settled off-season event (a placeholder robot, or an alliance missing from
  TBA's list) is the note `health-check-noted` naming the event, in the failure record and
  Sentry's logs, never counted. At an in-season event, and before an off-season event settles,
  it fails the health check as before.
- **F14.4** An event still Ongoing once it has settled fails `live_event_past_end_not_completed`
  (the mirror's own mistake). An in-season event still Ongoing a day after its end fails it as
  before; an off-season one is judged once it settles.

### F15. The browser's own storage and the prefetch

A designed degradation, decided by the owner on Tue 2026-12-15. A page keeps copies of the
files it read in the browser's store (IndexedDB) and hints in localStorage, and asks for some
files ahead of need (a prefetch). All of it only makes pages faster: the read of a prepared
file still ends in data, the not-updated line or the status line (F6). When the visitor's
browser refuses its storage (private browsing, a full disk, site data blocked) or a prefetch
fails, the page carries on without the speed-up. Raising would turn a browser's refusal into a
broken page for data that can be read; reporting each to Sentry would spend the pages' report
allowance on conditions the mirror cannot fix. So none is reported but a silent store (F15.3),
and each is kept and tested where it happens:

- **F15.1** A prefetch that fails, on the network (`makeReader.prefetch`) or before it
  (`makeStore.prefetchFile`), is dropped: the later read of the file asks again and ends in
  data or the status line.
- **F15.2** An index that cannot be used during the background check of a settled stored copy
  answers "unknown" (`makeReader.resolve`): the check reads the file itself.
- **F15.3** A store that cannot be read (`makeStore.getRecord`) is read as empty: the page reads
  the network. The visitor loses the instant draw, and, when the data address also fails, the
  stored copy (the status line instead of the not-updated line). A store that is slow or never
  answers (another tab of the site holding a write on it, a store slow to open) is raced by the
  network, by the owner's decision of Tue 2026-12-15:
  - A page read asks the store first. When the store has not answered within the file's head
    start, the network read starts too, and the first usable answer wins. A store that
    answers inside the head start causes no network request. The head start is set by the
    kind of file the path names (`storeHeadStartMs`), so it is known before the store
    answers: 150 ms for the season list `team_years/{year}` (3.2 to 3.8 MB of JSON;
    `STORE_HEAD_START_SEASON_LIST_MS`), 100 ms for an event file (0.7 MB typical, 1.3 MB at
    most), Noteworthy (1 MB) and the Records page's `teams_full` (2.2 to 3 MB;
    `STORE_HEAD_START_LARGE_MS`), and 20 ms for every other file (at most 651 KB, the
    largest season part; `STORE_HEAD_START_MS`). Each is set to cover a healthy store's
    read of its kind, measured in Chromium with the production files (cold and warm, on a
    shared machine, Wed 2026-12-16). Under a 4x CPU throttle with the machine moderately
    loaded: the other files timed (at most 435 KB) within 17 ms, the large kinds within
    74 ms, the season list within 114 ms. The season parts over 435 KB were timed later with
    the machine quiet: the 651 KB part within 17.4 ms under 4x, where a 690 KB event file
    that passed 20 ms on 4 of 36 reads under load stayed within 18.1 ms, so under load the
    largest parts may pass 20 ms. Unthrottled, every read stayed within its head start but
    one in 36 of each of two small files (`teams/all`, which reached 24.9 ms, and
    `events/2026`). On a busy machine reads outlasted their head start under 4x too (the
    season list up to 348 ms). So a normal return visit sends no request a stored copy
    answers, and a store that never answers costs a page one head start.
  - The race changes when the network read starts, never which copy is current: a stored copy
    is drawn only when the fresh-or-settled rule takes it as current, whenever it arrives. A
    network answer the page uses is kept in the store as always; one that arrives after a
    current stored copy was drawn is kept too, and is never drawn. A page draws once.
  - The head starts of a page never add up: while one look at the store is past its head
    start unanswered, every new look starts the network read at once (on the current-season
    team page the peek of the season part pays the head start, and the reads after it do not).
  - A network read that fails while the store has not answered waits for the store until
    `STORE_SILENT_MS` (2 s), since a stored copy would answer it; then it ends in the status
    line, which reports it (F13.6).
  - A store that has not answered within `STORE_SILENT_MS` is a silent store. Each page read
    past one is reported to Sentry as a note, a log line at level warn and no issue
    (`store-silent`, at most one a day from each browser; [the issue hygiene
    design](2026-12-16-sentry-issue-hygiene-design.md#notes-from-pages)), once the read has ended, saying how it ended:
    the data from the network, or the status line. So a stuck store stays visible though the
    visitor does not wait for it. The peek of the current-season team page and the idle set
    are not page reads and report nothing.
  - The idle set waits for the store up to `STORE_SILENT_MS` and loads nothing for a file
    whose store has not answered by then: a slow store must not become a download of every
    idle-set file. The page that needs the file reads it.
- **F15.4** A store that refuses a write, at once or later (`makeStore.keep`; the later refusal
  is a console line), keeps no copy: the read's result is unchanged, and the next visit has no
  stored copy of that file.
- **F15.5** A localStorage that is full or blocked keeps no hint (`makeStore.writeHint`), and one
  whose mere access the browser refuses gives none at all (`localStorageOrNull`): the head
  script starts fewer early reads, so pages are drawn later, with nothing missing.
- **F15.6** Old `v6_` entries that cannot be deleted (`makeStore.cleanOldOnce`) stay until a
  later visit; they are never read.

Where each stays visible: the page itself is unchanged except for speed; a failure of the data
address behind any of them still shows the status line and reports it (F13.6). The tests are
in `frontend/tests/store.test.mjs`, `frontend/tests/fetchers.test.mjs` and
`frontend/tests/safeStorage.test.mjs`, one per site.

### F16. Off-season events never affect statistics

Decided by the owner on Tue 2026-12-15. Off-season events often play with changed rules, so
they never count in a statistic, and they may be shown.

- **F16.1** Ranks, EPA, normalised EPA, the season's prediction accuracy and its percentiles
  count season events (every event but an off-season one) and season teams (a team with a team
  event at a season event) only. An off-season event's own accuracy stays on the event; a team
  seen only off-season gets a normalised EPA on the season's scale and no rank.
- **F16.2** Off-season events may be shown: a team can have a row in the Teams list because it
  attended one, and a team's next event can be one.
- **F16.3** So an off-season event changes no byte of the trailing season's list or top-100
  file, which carry the windows of the season events alone; the current season's files carry
  every event's windows, since their rows and next events include off-season ones (F6.3).

Tests: `backend/tests/test_offseason_season_files.py`, `test_offseason_epa_containment.py` and
`test_offseason_sandbox_epa.py`; the rule is written in `backend/CLAUDE.md`.

## Part 2: stopping new ones

A rule alone did not stop fallbacks: the tenet already forbade a page's fallback to the
server, and the audit still found 32 fallbacks that mask a defect. So the fallback guards are
mechanical; rules follow.

- **G1. Every flagged site is classified once.** The fallback guards flag catches that never
  re-raise, empty-value defaults in the data layer, and environment reads outside the two
  settings files: about 140 sites. Each is classified once: **innocent** (rewritten, or matching
  one of a few allowed shapes), **masking** (fixed), or **designed degradation** (kept on the
  list with its condition, its visibility, its test and the design section that decided it).
  M27's three frontend sites are the one other kind of entry. The list should end near 25
  entries (an estimate from a sample). Each fallback guard pins its count in its own test file,
  so adding an entry changes a number in a test. Sites not yet classified sit on the list as
  a baseline, which empties in three rounds, one with each ship: after round 1 every site is
  listed, after round 2 no baseline entry is left in the publish path or the pages' data
  layer, after round 3 none anywhere. Shapes no text rule can see, such as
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
  > the failure stays visible: the status line, a failing check, the failure record or
  > Sentry. A change that makes a symptom disappear without fixing why it happened is a
  > finding.

  The line, for every agent brief:

  > When something expected is missing or failing, find out why and fix it where it is
  > written; never add a fallback, default, catch or second address to make the symptom go
  > away; a degradation is the owner's decision, not yours.

## Principles, order of work, change-over

**Principles.** Conforms: "production == branch history, always", now with each release's
commit recorded (F12). Made stricter: the tenet "pages read only static files" (F6, F7).
Amended in the same change, in the files that state them: the tenet gains its exception for
error reports and the robot photo (F13.6); the tenet's paragraph "The guards:" (the allowed-fallbacks list, the
completeness check); "`make ship-check` runs after it" (the checks run inside `make ship`,
F4.4); the way back (retired, F3); plan D22, narrowed to events (F7.1); the working style (G4,
and the rule that whoever merges ships at once).

**Order of work, by risk** (the change-over fixes the sequence):

1. Reporting to Sentry, the page collector first: an outside system the mirror has not used,
   resting on several facts that are documented and not yet seen, and a script on every page
   that must not slow it.
2. Seeing work that never ran: the failure record's writes from two instances at once.
3. Publish steps that stop or carry on by cause: the path every cycle takes.
4. TBA's answers: many shapes, few of them recorded.
5. The retirements: three steps of the decommissioning cannot be undone.
6. Settings, then the ship failing when a check fails (F4.4), then pages that default and the
   second address,
   the flagged sites and the shims: each is confined and tested inside the container.

### Change-over

Each ship is a plain `make ship` with the checklist of `DEPLOY.md` §2.

1. Before the seeing ship: the coordinator writes the
   [interfaces between units](2026-12-11-no-fallbacks-design-details.md#interfaces-between-units)
   into the code, as signatures without bodies; the unit for G1 to G5 (U7) lands first; the location tables are remade (F11.1); `make schedule`, then `make resume-cron`;
   the ship check and check-prepared run read-only and what they report is fixed (F11.4); the
   icon move's first check (F3.6); the steps for Sentry and the private bucket; the
   one copy of the build archive (F12.5).
2. The seeing ship turns on the seeing: failures are recorded, sent to Sentry and checked
   at the end of the ship, the workflows report to Sentry, and nothing yet behaves
   differently for a visitor. It carries F2, F4 (F4.6 included), F5 except F5.6's backend parts, F6.3's writers,
   F9, F11.2, F12, F13, round 1 of G1's classification, G2 except its rehearsal cases, and G3 to G5. Then the coordinator creates the uptime monitor (F13.10) and
   sends one test error from the server, the rig, a page and the proxy Worker and reads each
   back from Sentry.
3. The failing ship, once the record has seen one run of each scheduled source (a run the
   coordinator starts by hand counts), makes a
   cycle stop on a failed store and removes the way back's code: F1, F3.1 (smoke
   and verify included), F3.6's switch, F5.6's backend parts, F6, F8.1, F8.3, F10, G2's
   rehearsal cases, round 2.
4. The one-address ship, once check-prepared has passed inside both ships before it, makes
   pages stop reading a second address: F7.1,
   F8.2, round 3. Then the decommissioning (F3.4).

A failed deploy: a failed build, of either half, changes nothing; a missing setting stops the
ship before the roll (F5.3); a failed upload leaves the new server with the old site until a ship
succeeds; a failed check leaves the release live and the ship failing, and the operator fixes
forward or goes back.

### Steps done by hand, and who does each

The coordinator does every step but the owner's one. Each is in its requirement; this is the
list in order.

- **The owner, once, before the seeing ship:** create a Sentry organisation on the free plan
  and one token for it, and put the token in the Keychain as `SENTRY_AUTH_TOKEN`. The
  container cannot write to the Keychain, so this is the one command the owner runs:
  `make secret-set SCOPE=popcornpenguins NAME=SENTRY_AUTH_TOKEN` in `~/agents/control`.
- **The coordinator, before the seeing ship:**
  - runs `make sentry-setup` (F13.10) and checks the two addresses for reports into the rig's
    settings;
  - runs `make private-bucket`, and tests that the server's R2 key can write to the private
    bucket;
  - runs `make schedule` once and `make resume-cron` (F4.10);
- **The coordinator, after the seeing ship:** runs `make sentry-setup` again, which now creates
  the uptime monitor, since the failure check exists (F13.5), and turns on the export of the
  proxy Worker's logs to Sentry (F13.8).
- **The coordinator, after the failing ship:** runs `make cleanup-policy`, which applies the
  image cleanup policy without its rule for the old frontend's images.
- **The coordinator, after the one-address ship:** the decommissioning.

Five things come back to the owner only if something turns out other than expected:

- Cloudflare or Sentry allows a setting only in its dashboard, the likeliest being the
  server's R2 key not covering the private bucket: the owner sets it there;
- a belief about Sentry listed under "What this rests on" fails its test at the seeing ship:
  the owner decides what replaces it;
- classifying the flagged sites (G1) finds a designed degradation that neither the audit nor
  this design decided: the coordinator brings the owner all of those in one list, once;
- the ship check or check-prepared, run before the seeing ship (F11.4), reports a fault whose
  fix needs the owner's decision;
- the blob Worker's requests have risen by decommissioning step 7: the owner decides whether
  to wait.

## What this rests on, security, and scope

- **Beliefs, from documentation and not yet seen here:** Cloud Run never serves a revision
  that exits before listening; Sentry's uptime monitor has its own allowance, so it still
  alerts when the month's Sentry errors are spent; Sentry's uptime monitor offers a five-minute
  interval, a 30 s wait (one page of its documentation says 10 s) and an alert after two
  failures; Sentry's program for browsers can load after the page and keep earlier errors;
  Cloudflare exports Worker logs to Sentry; Sentry's interface lets one command create the
  projects, their settings and both monitors; a job reports in to the cron monitor with the
  address for reports alone; R2 allows one write a second to one object; the
  Cloudflare token can read and write objects in a private bucket fast enough for the build
  archive. Not known: how many visitors the site has, so the page collector's share starts at
  all browsers and is lowered if a month's use shows the need. Seen: a merge takes seconds,
  as `cph-staging` has no required checks. The rest are in the details file.
- **Security:** no Worker is added. A page gains one kind of request, an error report to
  Sentry, which carries no cookie and no identifier; Sentry sees the visitor's network address
  as any server does, and each project is set not to store it (F13.10). No key reaches Sentry (F13.3).
  The key in the backend's source leaves it (F5.5); the frontend's is The Blue Alliance's
  public key for the robot photo and stays; a page's commit is public, as the repository is. The
  `/v3/data` routes are public today, and the failure check joins them. The failure record and
  the evidence objects are created in the private bucket, and the build archive moves there
  out of Google's bucket.
- **Out of scope:** moving the pipeline's own files from Google's storage to R2; Cloudflare
  zone settings; the address the server uses to call itself, which passes through Cloudflare. **Not examined:** what the audit lists
  under "What was not examined".

The worklist of changes to today's code is the details file's
[Differences from the code as built](2026-12-11-no-fallbacks-design-details.md#differences-from-the-code-as-built).
