# No fallbacks: fix the masked defects and stop new ones

Written Fri 2026-12-11 (Pacific) from [the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md).
The audit found, in the mirror's changes, 32 fallbacks that mask a defect, 14 designed
degradations and 15 change-over shims, in ten recurring patterns. This design fixes the cause
of every masking fallback it can, removes every shim whose transition is over, retires the old
frontend service in Google Cloud and everything that exists only to feed it, makes rollback an
ordinary deploy of an earlier commit, makes failures visible where nobody sees them today
(including work that never ran), and adds guards so that coding agents, who make almost every
change here, stop adding new fallbacks. Nothing here is built. The work starts from
`cph-staging` at `84a6a06`.

This document holds what is needed to decide and approve. [The details file](2026-12-11-no-fallbacks-design-details.md)
owns the rest: the requirements this page cites by range, the sources table, the kinds of
failure, the snapshot's states, the pieces that go and stay, the 61-item table, the fallback
guards' counts and rounds, the interfaces between units, the fakes, the test for every
requirement, the units and their files, and the differences from the code as built.

## What you are asked to decide and approve

1. [Choice A: how hard a publish failure fails](#choice-a-how-hard-a-publish-failure-fails).
   Recommended: retry, then fail, for season data; publish what it can for `events/all`. It
   can wait until the seeing ship (the first of this work's three ships, which records
   failures) has counted how often these reads fail.
2. [Choice B: who hears of a failure between ships](#choice-b-who-hears-of-a-failure-between-ships).
   Recommended: option 2, an uptime check.
3. [Choice C: does a merge ship by itself](#choice-c-does-a-merge-ship-by-itself).
   Recommended: option 1, the person or agent who merges ships at once, as today.
4. [The start-up calibration](#the-start-up-calibration), a step that changes production
   configuration for a few minutes.
5. [The decommissioning](#retiring-the-way-back) of the old frontend service and what only it
   used: five operator steps in Google Cloud and Cloudflare.
6. The exact wording of [the firm rule, the review lens and the brief line](#part-2-stopping-new-ones)
   (G4, G5).
7. The other operator steps, each in its section: before the seeing ship, `make schedule` once
   and `make resume-cron` (F4.10), confirming the weekly location workflow is switched on
   (F11.1), and confirming the server's key for The Blue Alliance is not the one in the source
   (F5.5); after it, choice B's command if option 2 or 3.
8. [Teams that cannot be placed in a California half](#f11-what-fails-today-is-fixed-before-the-seeing-ship)
   (NorCal or SoCal), asked only if the remade location tables still leave one unplaced.

## What this work fixes, and what it does not

Of the 61 items, this work fixes or removes 43. One more (listed teams without a team file
[M32]) was fixed before this work. The 14 designed degradations stay, because each handles a
condition that occurs in normal operation; one gains a visible sign (F10.1) and one a test
(F10.2).

**Not fixed by this work and why**

| Item | Why its cause is not fixed here |
|---|---|
| Invalid time zone, the page uses the UTC date [M27] | The zone comes from The Blue Alliance, and nothing in the data says what the right zone is. A bad zone now fails a health check (a data check run after each cycle), and a person adds the right zone to the event correction table, a checked-in table of corrections to The Blue Alliance's event data (F6.4); until then the page's UTC date stands |
| Legacy domains [C12], the `/apikey` redirect [C13] | Permanent by design: API clients that do not follow redirects, and an old link. Not transitions, so no end |

## Terms

From the audit, used with its meanings:

- A **fallback** is code that, when something expected is absent, fails, is slow or is
  malformed, quietly does something else so the symptom disappears. It **masks a defect**
  when it hides an underlying problem. A **designed degradation** is deliberate, documented
  behaviour for a condition expected in normal operation, whose failure stays visible. A
  **change-over shim** is kept for old clients or old data during a transition.
- A **prepared file** is a file the pipeline writes for pages to read. **The index**
  (`manifest.bin` in Cloudflare R2) maps a prepared file's path to its address; the pipeline
  keeps its own copy, `manifest.json`, in Google's storage. A **live copy** is a fixed-address
  copy of a prepared file that changes. The **data address** is where pages read them,
  `data-statbotics.popcornpenguins.com`. The **status line** is the page's "Could not load
  this page's data".
- **The way back** is the old frontend service `statbotics-web-pp` in Google Cloud, which
  `make site-route-back` puts behind the site's address. **The ship check**
  (`make ship-check`) opens one page of each type in a browser. **check-prepared**
  (`make check-prepared`) checks that the files pages read are at the data address. The
  **`/info` flags** are the server's error fields in `/info`.
- Items: **M1 to M32** mask a defect, **D1 to D14** are designed degradations, **C1 to C15**
  are shims. This page names an item in words with its number in brackets; the
  [61-item table](2026-12-11-no-fallbacks-design-details.md#every-audit-item-and-what-happens-to-it)
  lists them all. Decisions of [the page-load plan](../plans/2026-12-11-page-load-performance-plan.md)
  are written "plan D18" to keep them apart. Plan D18: a page's first read of an event it
  knows nothing of asks for the live copy and the index together. Plan D22: a live copy that
  answers anything but 200 is read through the index.

The audit's ten patterns:

| | Pattern |
|---|---|
| P1 | A publish step catches its own failure and prints |
| P2 | A failure is recorded only in an `/info` flag, which one process holds in memory |
| P3 | A scheduled call answers 200, or fails only in the log |
| P4 | A page turns "missing" into an empty list or a default |
| P5 | A second address is read when the first misses |
| P6 | An environment default names another production or turns a feature off |
| P7 | A broad catch around The Blue Alliance's answers drops data silently |
| P8 | A check skips what it cannot judge, or covers only easy samples |
| P9 | Shims for old readers with no end condition |
| P10 | Documents promise a fallback the code no longer has |

Releases:

- A **ship** is one run of `make ship`, the only way to deploy: it builds the server's image,
  rolls the server (the Cloud Run service `statbotics-api`), builds the site's static export
  and uploads it to Cloudflare. A **release** is what one ship put in production, identified
  by the git commit it was built from. A **rollback** is an ordinary release of the code of an
  earlier release. A release is **live** when the new server and site answer, and **checked**
  when the three checks after the upload have passed.
- The **archive** is `gs://statbotics-staging-site/site-builds/` in Google's storage, where
  each ship keeps its site build's script files; its `builds.json` lists every site build. A
  **retained build** is an earlier site build whose script files are still uploaded with each
  ship, until 7 days after the next shipped build, so that pages a browser loaded from it keep
  working. The **rig** is the deploy tooling in `docs/superpowers/rig/deploy/`.
- The **declared list** (`backend/tests/data/prepared_files.json`) names every prepared file
  by its path pattern and who reads it; this design adds the fields its readers use, which
  makes it the contract between releases. The **rehearsal** (`test_rollover_rehearsal.py`)
  publishes fake seasons and checks every declared file.

The pipeline and its runs:

- **TBA** is The Blue Alliance, the source of match data. A **cycle** is one run of the
  pipeline for one season: it reads TBA, computes, and publishes. The **current season** is
  2027; the **trailing season** is the one before, refreshed until its **trailing window**
  closes on Dec 28. Cloud Scheduler's five-minute **tick** calls the **gate**, whose **gate
  probe** asks TBA for changes and starts a cycle when it sees one. `chain_pending` is a flag
  in the index asking for a full current-season cycle after an older season changed. The
  **sweep** is the daily job that revalidates one past season against TBA. The **viability
  probe** asks TBA whether an offseason event has enough teams and matches to be on the site.
  The **EPA seed** is the earlier seasons' ratings a season starts from. The **pipeline
  lock** lets one heavy job run at a time in the server: while a cycle holds it, the tick's
  gate probe, a trailing cycle and the sweep skip until it is free.
- A **snapshot** is a cycle's saved objects, which the next partial cycle starts from.
  **Windows** are the date ranges, in a season-wide file, during which its events are
  **unsettled** (from start until 48 hours after the end); a **settled** event's file no
  longer changes. A past season's files sit under an **epoch**, named in the index by
  `hist_epoch`; the server's constant `HIST_EPOCH` is the **global epoch**.
- The **event correction table** is a checked-in table of corrections to TBA's event data,
  beside the existing `EVENT_TYPE_OVERRIDES` in `backend/src/tba/constants.py`.
- A **California half**: since 2026 California is one FIRST district, and the mirror ranks its
  teams within two halves, NorCal and SoCal. A team's half comes from the season's **location
  table** (`backend/src/data/locations/{year}.json`), made by a builder script from FIRST's
  team addresses and a Census table of postal codes. The health check `ca_team_without_half`
  fails for a California district team with no half. The **weekly location workflow** is a
  GitHub Actions workflow (`location-tables.yml`, Mondays) that remakes the live seasons'
  tables and opens a pull request when one would change; it is switched on in the
  repository's Actions tab. It runs at GitHub, which the server cannot see, so it has no
  source; GitHub mails the repository's owner when a scheduled run fails (GitHub's default,
  believed).
- A **run** is one execution of a piece of recurring work: a tick, a cycle, a daily job, a
  reprocess job. A **source** names one such piece of work (`tick`, `cycle-current`,
  `job-blob-collection`, …); the
  [sources table](2026-12-11-no-fallbacks-design-details.md#sources-and-lateness) is the only
  place sources are defined.
- A **health check** is one of the existing invariants run over a season's objects after a
  cycle. The **failure record** holds, for each source, when its last run started and last
  finished successfully, the failures and notes of recent runs, and running counts. The
  **failure check** reads it against the clock. A **failure** counts toward the failure check;
  a **note** is shown but never counts. Each carries a **kind** from a fixed list and at most
  one **subject** (a prepared file's path, an event key or a season year).
- **File groups**: **season data** are the prepared files a live event's pages draw from
  (`event/{key}`, `events/{year}`, the season list with its top-100 file and 11 season parts,
  `team/{n}`, `teams/all`); **side lists** are `events/all`, Noteworthy and the four Upcoming
  files; **follow-on files** are written after the index and repaired by a later run (the two
  home files, the live copies, the icon files).
- The **allowed-fallbacks list** names every designed degradation the code keeps. The
  **fallback guards** are the two tests that fail on a fallback not on it.
- **The operator** is whoever runs a ship or a rebuild, a person or an agent. **The
  coordinator** is the agent that runs the build of this design. A **unit** is one strand of
  that build, run by one agent ([units](2026-12-11-no-fallbacks-design-details.md#units-of-work)).
- The three ships of this work, in order: the **seeing ship** records failures and releases
  and runs the checks; the **failing ship** makes publish failures fail and retires the way
  back; the **one-address ship** removes the second address ([change-over](#change-over)).

## Releases and rollback

There is no special rollback mechanism. Every release records the git commit it was built
from, and a rollback is an ordinary ship of an earlier release's code. That works only if a
ship is fast and if an earlier release can read today's data, so both are requirements.

**How long a ship takes.** `make ship` took 3 min 21 s, 3 min 24 s and 3 min 34 s on Fri
12-11 (the page-load work's three ship records). Building the server's image in Cloud Build
took 1 min 50 s, 1 min 51 s and 1 min 37 s of that; rolling the server, building the site's
export and uploading it took the remaining 1 min 31 s to 1 min 57 s, not split further in
the records. The contained test suite (`make test`) took 93 s and 103 s before two of them;
the ship check after them took about 5 min 30 s, of which a fixed 90 s waits for Cloudflare's
invocation counts, which F4.7 replaces with a reading of Cloudflare's configuration.

**A rollback, timed.** A rollback's code has already passed the suite once, when it was first
released, so the suite does not run again when the restored tree is identical to that
release's. What remains is a pull request created and merged by one command (under a minute,
believed) and the ship (about 3 min 30 s): live in about 4 min 30 s, under the 5-minute
target, with the checks finishing after that. The margin is about a minute and a half. What
could take a ship past 5 minutes: an image build whose cached layers cannot be used (a change
to the server's Python requirements; not measured), a start-up check that makes the roll wait
for the app to import (13 to 51 s seen; the start-up calibration's fallback would do this), a
growing export, or running the suite inside the rollback. What keeps it under: the image build
and the export share nothing and can run at the same time; the per-step times printed by each
ship show drift as it starts.

### F12. Releases

In outline here; the details file states F12.1 to F12.10 with every field and command.

- **F12.1** Every ship writes a release record when the release is live and again when it is
  checked: the commit, its tree, the server's image digest and revision, the site's build id
  and Worker version, the time of each step, the time to live and to checked, and the result
  of each check. One object per release, in Google's storage, never overwritten:
  `releases/{UTC time}-{short commit}.json` in the archive. `make releases` lists them.
- **F12.2** "What is in production" has one answer. The server's `/info` shows its commit; the
  site serves `/release.json` with its commit; and every page's footer shows the short commit
  of the build that page was loaded from, linked to the commit on GitHub. A person who
  suspects a page is stale compares its footer with `/release.json`: a browser keeps a page's
  HTML up to 4 hours. The ship's checks fail if the server or the site reports a commit other
  than the one just shipped.
- **F12.3** `make ship` ships only a commit that is on `origin/cph-staging`, from a clean
  checkout at that commit, so every release's commit exists in the repository for good.
- **F12.4** The ship prints the time of each step and the time to live and to checked, and
  records them (F12.1). A ship that takes more than 5 minutes to live is a finding, printed
  and recorded, to act on; it never fails the ship.
- **F12.5** **Rollback.** `make rollback RELEASE=<commit>` opens a branch from the head of
  `cph-staging` with one commit that restores that release's tree exactly, opens a pull
  request for it and merges it, then pulls; the operator then runs `make ship`. The branch
  moves forward only, through a pull request, as every change does. The ship records the
  release as a rollback to that commit. Because the restored tree equals a tree that passed
  the suite when it was released, the suite need not run again; any other change does.
- **F12.6** **The compatibility rule.** Every release can be rolled back to the release
  before it without touching data: each release reads what the previous release writes, and
  writes what the previous release reads. In practice a reader starts to rely on a new field or
  file only one release after a writer starts to write it, and a writer stops writing a field
  or file only one release after the last reader stops reading it; a change that cannot be
  split this way ships in two steps, as the page-load work did. The declared list, with the
  fields each file's readers use, is the contract.
- **F12.7** The compatibility rule is checked twice: by a contained test that compares the
  declared list with the declared list of the commit the branch started from, and by
  `make ship`, before it builds, against the commit production reports (F12.2); either fails
  on a field or file one side reads and the other no longer writes.
- **F12.8** Some changes cannot be undone by redeploying: a change of the global epoch (past
  seasons are written under a new epoch), and any change the release record marks one-way.
  `make rollback` refuses to cross a one-way release and says so; past it, the fix goes
  forward.

**What a rollback does not roll back.** The data. The pipeline of the release rolled back
to keeps writing in its own shapes, which the compatibility rule keeps readable by the build
being left, whose script files stay served (retained builds) for the 4 hours browsers keep its
HTML and longer. A snapshot written by the newer release may be refused by the older code; the
gate then starts a full cycle of four to six minutes (F4.6), with pages showing the last
published data meanwhile. Past seasons rewritten under a new epoch stay so; their files keep
their shapes, so only a change of the global epoch itself is one-way (F12.8).

## Retiring the way back

The way back is retired and decommissioned. It reads the old prepared-file address in
Google's storage, pings the server from live event pages, and cannot be rebuilt: its
`Dockerfile` no longer builds with the site's static export. Six pieces of code exist only to
feed it, and they go with it. The full list of pieces that go and stay, with reasons, is in
the [details file](2026-12-11-no-fallbacks-design-details.md#the-way-back-what-goes-and-what-stays).

- **F3.1** Unit U8 removes, in the failing ship: the unversioned copy of every current-season
  file in Google's storage [C6]; the promise in the backend's rules that Google's layout stays
  readable by the old frontend [C8]; the read-triggered ping route [C9]; ten server page routes
  and the site router's root [C10]; `make site-route-back`, `make site-route`, the old
  frontend's build and deploy targets, and the way back's sections of `DEPLOY.md` [C11]; the
  site address's entry in the reverse-proxy Worker `statbotics-proxy`; and the old frontend's
  `Dockerfile`.
- **F3.2** Stay, each needed by something else: the two filtered tabs' server routes
  (Noteworthy and Upcoming with a filter, the tenet's two exceptions); the renderers in
  `backend/src/site/`, with which the pipeline writes prepared files; the full `manifest.json`,
  the pipeline's own index; `make site-route-show`; `statbotics-proxy` itself (the API's
  address); the blob address `blobs-statbotics.popcornpenguins.com` and the legacy aliases
  [C12], kept for API clients.
- **F3.3** The data-URI icon files [C7] and `team_to_events` [C15] go, by U8, at the first ship
  at which no retained build reads them, which `site_static.py` checks (F8.4).
- **F3.4** The operator decommissions, after the failing ship is live and checked: deletes the
  service (`gcloud run services delete statbotics-web-pp`); deletes its images in Artifact
  Registry (repository `statbotics`, image `statbotics-web-pp`); redeploys `statbotics-proxy`
  without the site address's entry (`deploy.sh dns-pp`, which no longer looks the service up);
  confirms with `make site-route-show` that the site's address is served by `statbotics-site`;
  and confirms that no Cloud Scheduler job, secret or domain mapping names the service (none is
  created by the rig today). Each step is undone only by rebuilding, which is not possible; the
  retirement is final.

## Choice A: how hard a publish failure fails

**What it is.** What happens to the rest of a cycle when a read it needs fails. Where a file
can be built from the cycle's own objects, the read is removed instead (F1.8: Noteworthy and
the four Upcoming files), and one event's failure never blocks the others (F1.9). The choice
covers the reads that need other seasons' data: the all-seasons read for team pages and the
read for pruning `teams/all` (season data), and the read for `events/all` (a side list).
Follow-on files have no choice: they are written after the index, so a failure, whether of a
read (last season's top teams and champions, for a home file) or of a write, is recorded and
the next tick renders them again from the last snapshot. The read for the EPA seed fails the
cycle in every case (F1.7).

**What the code does today.** A failed read skips its file; the cycle publishes the rest and
reports success, and for team pages it then writes its snapshot, so they stay stale until a
full cycle [M3]. During an event the tick runs every five minutes; otherwise the gate probe
runs hourly; a cycle runs only when the gate probe sees a change. A partial cycle takes 10 to
51 s, a full one four to six minutes. The API's tables re-sync every 30 s after a write,
during which a fresh read can fail. How often reads fail otherwise is not known.

**Options**, per file group:

1. **Fail the cycle at once.** Nothing of the cycle is published and no snapshot is written,
   so the next tick tries again.
2. **Retry, then fail.** A failing read is tried again at 5, 10 and 20 s (35 s, above the
   30 s re-sync; the setting `PUBLISH_READ_RETRY_S`), then the cycle fails as in option 1.
   Each failing read can add up to 35 s, holding the pipeline lock that long, so the next
   tick's gate probe, a trailing cycle or the sweep wait that much longer.
3. **Publish what it can.** The failing file keeps its old copy; the rest publishes. Every
   such file is rendered at every cycle anyway, so the next cycle tries again.

| File group | Option 1 | Option 2 | Option 3 |
|---|---|---|---|
| Season data | every page at the last good cycle, with nothing saying so, until a cycle succeeds; each failed tick adds five minutes | the same, but a failure shorter than 35 s costs nothing | event pages move while team pages or the team list do not, until the next cycle, which runs only when TBA next changes: minutes during an event, hours or days outside one |
| `events/all` | the whole site holds, as for season data | as option 1, after 35 s | the list of all events stays old until the next cycle |

**An input that fails every cycle.** Under options 1 and 2 the season's data stay at the last
good cycle until a fix ships, for as long as nobody is reachable. The failure check fails
within 20 minutes, and choice B decides who hears; under choice B option 1, nobody hears
until the next ship. Under option 3 only the failing file stays old.

**Recommendation:** option 2 for season data, which must agree with each other and are what a
live event's visitors read; option 3 for `events/all`, where one stale list harms little and
failing the whole cycle over it would stop event data.

**When to decide.** The choice can wait for the count. From the seeing ship on, the failure
record keeps, per source and kind, a running count of failures and the time it began, which
is never dropped; `/info` and `make failure-check` show it (F4.1, unit U1). Meanwhile these
reads keep today's behaviour (the file is skipped) but each failure is counted. Only the
failing ship needs the answer.

## Choice B: who hears of a failure between ships

**What it is.** The failure check answers whoever asks; something must ask regularly and tell
a person. Today nothing does: the nightly blob collection failed three nights running and
nobody knew [M13]. In the season, events run on weekends, when a ship may be days away.

**Option 1: at ships only.** `make ship` and `make failure-check` ask (F4.4, F4.1, built by
U6 under every option, so options 2 and 3 are additions). No setup or cost. Cannot see
anything between ships, including a down or stalled server.

**Option 2: add an uptime check.** Cloud Monitoring calls the failure check every five minutes
from three regions and mails when it fails twice running (a 503, a timeout or no answer). It
sees a failing source, a stalled server and a down server. Cost: about 26,000 calls a month,
within the free million; alerting on uptime checks is not charged, including after Sep 1
2027, when other alerting starts to cost (pricing page, believed); one notification channel.
F4.11: U6 writes `make failure-alert`, which creates both, tested against fake commands; the
owner runs it once with the address, which is never committed. A ship's roll does not mail
(the old revision serves until the new one is ready); a rebuild's pause does not mail until
the pause note runs out. The mail names the check and when it began failing, not the reasons;
`make failure-check` gives those. Cannot see a page broken while its data are fine (the ship
check's job), or anything while Cloud Monitoring itself is down.

**Option 3: add a log-based alert** on the failure check's 503 lines. F4.12: U6 writes
`make failure-log-alert`, which creates the log metric, the alert policy and the channel,
tested against fake commands; the owner runs it once with the address. Cost: $0.35 a month
per metric reference from Sep 1 2027. Cannot see a stalled or down server (no log line), and
the failure check is only asked at ships and by hand, so a 503 line appears only then unless
something else calls it.

**Recommendation: option 2.** It is the only option that sees a dead server, it costs nothing,
and TBA outages do not mail, because they are notes.

**What is not known.** How often the check will fail once the record is honest.

## Choice C: does a merge ship by itself

**What it is.** Whether merging a pull request into `cph-staging` puts it in production with no
further step.

**What the repository does today.** The person or agent who merges pulls the primary checkout
and runs `make ship` there; the root `CLAUDE.md` asks agents to ship and verify their own
work. `make ship` refuses any checkout that is not a clean `cph-staging` ("production ==
branch history, always"). The repository's only continuous integration runs on upstream's
`master`, not on `cph-staging`, and the branch has no protection settings; the rule that
changes arrive by pull request is written in `CLAUDE.md`.

**Option 1: whoever merges ships at once, as today.** The firm part becomes a rule: every
merge into `cph-staging` is followed by `make ship` before anything else merges, and F12.2's
commits show at a glance when production is behind the branch. No new credential, no new
system. A merge that nobody ships leaves production behind the branch until someone notices;
`make ship` prints how many commits production was behind.

**Option 2: GitHub Actions ships on every merge.** A workflow runs the suite and `make ship`
on each push to `cph-staging`. It needs Google Cloud deploy rights for GitHub (workload
identity federation, so no key file), the Cloudflare token as a GitHub secret, and the ship
check's browser and the image build tools on GitHub's runners. Production then always equals
the branch head, and a rollback is only the pull request of F12.5. Costs: two credentials held
at GitHub, a second place where ships run (whose logs are at GitHub, not in the operator's
terminal), runner minutes (the free allowance for a public repository, believed), and a ship
that happens whenever anyone merges, including during an event.

**Recommendation: option 1.** It needs no new credential, keeps every ship in one place, and
F12.2 makes a lagging production visible; option 2 can follow once ships have been steadily
fast and green.

**What is not known.** How often a merge goes unshipped today; nothing records it until F12.1.

## The start-up calibration

F5.2 rests on a belief: Cloud Run never makes ready a revision whose container exits before it
listens, so such a revision cannot take traffic. F5.3 already stops `make ship` from rolling a
service that lacks a setting, so nothing depends on the belief for safety. It is checked once,
after the seeing ship, because it changes production configuration for a few minutes.

1. `gcloud run services update statbotics-api --region us-central1 --no-traffic --tag
   refusal-check --remove-env-vars GCS_BUCKET` creates a revision without one setting and with
   no traffic.
2. Observe `gcloud run revisions describe` for that revision, and the tag's address. **Pass:**
   the revision's `Ready` condition is never true and its reason names the failed start; the
   tag's address answers an error. **The belief is wrong** if the revision becomes ready: it
   could then take traffic, so the start command is changed to fail Cloud Run's start-up probe
   instead of exiting.
3. Undo: `gcloud run services update statbotics-api --region us-central1 --no-traffic
   --update-env-vars GCS_BUCKET=statbotics-staging-site --remove-tags refusal-check`, then
   `gcloud run services update-traffic statbotics-api --region us-central1 --to-latest`. The
   undo creates one more revision, of the same image with every setting, and moves all traffic
   to it. Then `make failure-check` and `/info`.

If the owner does not approve it, F5.2 stays believed, and F5.3 remains the safety.

## How failures are seen

The design of the failure record and the failure check. The thresholds, kinds and snapshot
states are tables in the details file, which also holds the record's write rules.

**The centre is the last successful finish.** Every source has a "late when" rule in the
sources table: a daily job is late after 26 hours without finishing successfully; the tick
after 15 minutes. A cycle runs only when the gate probe sees a change, so the tick records
"change seen", and a cycle source is late when a change seen 20 minutes ago has no cycle
finished since. A set `chain_pending` counts as a change seen. A long run writes its start,
and a start with no finish in time reads as not finished. So a killed cycle, a self-call that
never reached the server and a stalled instance all show as late, though no code caught
anything.

**Something outside the server watches the clock.** The failure check is the route
`GET /v3/data/failures`. It reads every source's record against the clock and answers 200, or
503 with each failing source and its reason: `late`, `failed`, `not-finished`,
`record-unreadable` or `paused-too-long`. A down or stalled server cannot answer, so
`make ship` and `make failure-check` count no answer as failing after three tries, each
waiting up to 30 s, which together outlast the slowest start-up seen (51 s). The other caller
is choice B's uptime check. The server answers while any pipeline runs (F4.9).

**Writing and reading the record.** Each source has its own object in Google's storage,
written by a run once at its end and, for a long run, once at its start, conditional on the
object's generation; the rules for a source two runs can write are in the details file. A run
whose record write fails fails, and its source turns late. A record the failure check cannot
read is `record-unreadable`. No state reads as healthy by being absent, except at the start:
a source with no record yet is not late until its threshold has passed since the record began.

**What clears a failure.** A failure stays visible for its source's window after it last
occurred, even if a later run succeeds, so one that comes and goes between two checks is
still seen. A season whose sweep failed stays failing until that season next reprocesses
successfully.

**Pausing for a rebuild.** `make pause-cron` pauses the five Cloud Scheduler jobs, as today,
so no tick races the rebuild, and writes a pause note ending after six hours by default (the
longest rebuild seen, on Fri 12-11, took under two and a half), or `HOURS=n`.
`make resume-cron` resumes the five jobs and deletes the note; `make reprocess-year` does both
around its job. While the note holds, scheduled sources are not late; after its end, the
failure check fails `paused-too-long`. The failure check itself is never paused.

**Nothing secret or raw leaves the server.** The bucket is publicly readable, and the
failure check's answer and `/info` are public. A failure or note carries only source, kind,
subject and times; kinds are a fixed list and a subject must match the pattern of a prepared
file's path, an event key or a season year. No exception text, host, header, query string or
key goes to an object or an answer; the full error goes to the server's own log.

**TBA outages are not site failures.** TBA answering 5xx, timing out or not answering is a
note (`tba-unavailable`), never a failure, and the run that met it still finished.

## Part 1: fixing and removing

Each requirement states an outcome; the details file's
[Verification](2026-12-11-no-fallbacks-design-details.md#verification) gives its test, and
the [change-over](#change-over) its ship. The order of a cycle's writes is: prepared files and
the index, then the follow-on files (the home files, the live copies), then the snapshot. A
failure before the index stops the cycle as choice A says; a follow-on file's failure is
recorded and does not stop the snapshot, and the next tick renders the file again.

### F1. Publish steps report their failures (P1)

Covers the teams list read best-effort [M1], `events/all`, team pages, Noteworthy and
Upcoming skipped [M2 to M4], live copies [M9], the API's table reads [M18, M19], the home
files (follow-on files) [M20, M21], the EPA seed [M22], the prune [M23] and past-season icons
[M29].

- **F1.1** No file a cycle owns is skipped silently. When a file cannot be rendered, the
  outcome follows its file group under choice A, and in every option the failure is recorded
  with the file's path as subject.
- **F1.2** A current-season publish is always given the teams list; nothing reads it at
  publish time and publishes an empty list.
- **F1.3** A team page that should change and was not published is published by a later
  cycle.
- **F1.4** The snapshot is a cycle's last write; a cycle that fails writes none, so the next
  tick's gate probe sees the same change again and no refresh is lost.
- **F1.5** A follow-on file whose write failed is written again at the next tick: a live copy
  that differs from the index is repaired, and is a failure after 15 minutes (three ticks);
  home files are rendered from the last snapshot.
- **F1.6** The rehearsal injects a failure at every publish step F1.1 covers and checks the
  outcome and the record.
- **F1.7** Inputs to computed numbers never degrade: a failed or partial read for the EPA seed
  fails the cycle; a failed read of the API's table index fails the read (recorded inside a
  run, a 500 to an API request); a season the index says has tables, with no file matching,
  is an error, not "no rows".
- **F1.8** The current season's Noteworthy and four Upcoming files are rendered from the
  cycle's own objects, as past seasons' Noteworthy already is, so the read that could fail is
  gone. They then show the cycle's own matches, not the previous cycle's.
- **F1.9** An event whose own file cannot be rendered keeps its last copy and is a failure
  naming it; every other event publishes.

### F2. TBA's answers are read for what they say (P7)

Covers the offseason quality filter [M14], the viability probe [M15], ranking rows [M16] and
unknown districts [M17], decided from the code and from the answers recorded in
`backend/tests/data/tba/`.

- **F2.1** An outage is never read as an answer. A 5xx, a timeout or no answer is a note, and
  the decision it would have informed stays as it was: an offseason event keeps its
  inclusion from the previous cycle, the viability probe has no result and probes again on
  its next round, an event keeps its stored rankings.
- **F2.2** An answer that says "no such thing" (404, or an empty list) is read as that: an
  event with no teams, or no matches after its end, is not viable.
- **F2.3** An answer the code cannot read is a failure naming the event. In the quality filter
  a match whose team keys cannot be parsed is not counted and the event is judged by the rest;
  an unreadable viability answer leaves the event unjudged; a ranking row whose team cannot be
  identified is dropped from the ranks. The failure clears with the next readable answer, or
  48 hours after the event's end, when it settles.

F2.4 and F2.5 (details file): an unknown district fails a health check naming it, and every
unreadable answer is kept as an evidence object with no request headers, until its season
closes.

### F3. The way back is retired (C6 to C11)

Stated in [Retiring the way back](#retiring-the-way-back).

### F4. Failures are recorded where something looks (P2, P3, P8)

- **F4.1** The failure record and the failure check work as
  [How failures are seen](#how-failures-are-seen) says, and `/info` shows the record.
- **F4.2** Health check results are kept per season; a trailing cycle never replaces the
  current season's.
- **F4.3** The failure check's answer holds only what "Nothing secret or raw leaves the
  server" allows, shown by a test whose failing fake's error text holds a Cloudflare R2 host
  and the TBA key.
- **F4.4** `make ship` runs the ship check, check-prepared and the failure check after the
  upload, records the release as checked only when all three pass, and otherwise exits
  non-zero, printing the failing lines and how to roll back (F12.5).
- **F4.5** A scheduled call that did not do its work answers an error: the tick when a gate
  probe or the live-copy sync failed [M11], the sweep when its reprocess failed [M12], and the
  blob collection, the team refresh and the icon update when they failed.

F4.6 to F4.12 (details file): the snapshot's three states, each with its outcome at each
caller [M24]; checks that fail on what they cannot judge, including check-prepared's
unreadable dates [M30] and epoch default [M25] and the ship check's Worker rule [M31];
check-prepared's wider coverage, read from the index; every pipeline route off the server's
event loop, so the blob collection finishes [M13]; `make schedule` managing all five
scheduled jobs; and choice B's commands.

### F5. Settings are stated, never defaulted (P6)

Covers upstream's bucket [M5] and API [M6] as defaults, the TBA key in the source [M7] and the
R2 mirror turned off [M8]. In outline (F5.1 to F5.6 in the details file): `PROD` must be
exactly `True` or `False`; in production every required setting is read through one helper
that raises naming it; the start command checks them before the server starts (F5.2);
`make ship` refuses to roll a service that lacks one (F5.3); the site's export refuses to build
without its three settings; production has no mode with the mirror off. **F5.5** The TBA key
in the backend's source leaves it, and because it stays in git history it is treated as
public: the operator confirms that the secret the server uses (`tba-auth-key`) holds a
different key, and only if it does not, issues a new one at TBA and stores it there.

### F6. Every read of a prepared file ends in data or the status line (P4)

- **F6.1** Search, Compare and the line charts show the status line when `teams/all`,
  `events/all` or a season's file cannot be read [M28].
- **F6.2** An index without `hist_epoch` is missing data: the status line [M25]. Every index
  the pipeline writes carries it.
- **F6.3** Every season-wide file carries its windows (the rehearsal checks each one the
  declared list names), and one that lacks them is missing data. An event without valid dates
  fails a health check; the page reads such an event every minute, which shows correct data
  [M26].
- **F6.4** An invalid time zone fails a health check naming the event [M27], and the event
  correction table gains time zones: an entry there replaces TBA's zone at the next cycle.

### F7. One address per file (P5)

- **F7.1** A live copy of a season part or the top-100 file that answers other than 200 shows
  the status line; the page reads no index for it [M10]. Two event reads still go through the
  index after a miss: a page's first read of an event it knows nothing of [D2, plan D18], and
  the live read of an event the page takes as unsettled, which may just have settled. Ships
  only after check-prepared has passed inside `make ship`.

### F8 and F9. Shims end, and documents tell the truth (P9, P10)

In outline (details file): every shim whose transition is over goes after a read of every
season confirms it [C1 to C5, C14]; the shims for earlier site builds [C7, C15] go at the
first ship at which no retained build reads them (F3.3, F8.4); no document promises a
fallback the code lacks.

### F10. Two designed degradations made visible or tested

- **F10.1** A page that draws a stored copy because its read failed [D1] says so on one line,
  with the copy's time in the visitor's own time zone: "Could not update this page's data.
  Showing a copy from Fri 12-11 19:41."
- **F10.2** A refused avatar keeping the latest earlier icon [D5] is tested.

### F11. What fails today is fixed before the seeing ship

- **F11.1** Every California district team of a live season has a half. The health check
  `ca_team_without_half` fails in production for teams 12476 and 7335 in 2027; neither is in
  the 2026 or 2027 location table. The table builder places a team from FIRST's address and,
  where FIRST gives none it can place, from TBA's postal code through the same Census table; a
  team neither places fails the builder, naming it. The coordinator remakes both tables with
  it, and the operator confirms the weekly location workflow is switched on.

**Decision 8, asked only if a team is still unplaced** after the remake (12476 and 7335 are
the two known today; whether FIRST or TBA lists a usable address for them is not known until
the builder runs). While such a team exists, the builder fails, `ca_team_without_half` fails,
and the seeing ship cannot pass its checks. The owner chooses, per team:

- **Place it by hand.** The coordinator adds the team and its half to a checked-in list of
  hand placements beside the builder, with the source used (for example the team's own
  website). The builder passes, the health check passes, and the team is ranked in its half.
  Recommended: a half is a fact about where a team is, and one person can look it up.
- **Leave it unplaced.** The team goes on a checked-in list of teams known to have no half;
  the builder and the health check skip listed teams; the team appears in California lists
  but in neither half's ranking. The list is a designed degradation and goes on the
  allowed-fallbacks list, and the team is added to "Not fixed by this work and why".

F11.2 to F11.4 (details file): the blob collection's fix and the corrected scheduled jobs are
in place before the seeing ship, and the coordinator runs the three checks read-only against
production first, fixing every condition they report.

## Part 2: stopping new ones

A rule alone did not stop fallbacks, so the fallback guards are mechanical; rules follow.

- **G1. Every flagged site is classified once, and the list holds only designed
  degradations and M27's sites.** The fallback guards flag catches that never re-raise,
  empty-value defaults in the data layer, and environment reads outside the two settings
  files: about 140 sites today. This work classifies each once: **innocent**, rewritten so it
  is no longer flagged or matching one of a few allowed shapes; **masking**, fixed; or
  **designed degradation**, kept as an entry with its condition, how its failure stays
  visible, its test and the design section that decided it. The one exception is M27's page
  catch, three sites in the frontend, kept as entries of their own kind that name the "Not
  fixed" row as their deciding section. An entry is a site in the code, and one degradation
  may have several; the list should end near 25 entries, 22 of them designed degradations (an
  estimate from reading all 70 Python sites and about 25 of the frontend's). Each fallback
  guard pins its count in its own test file, as the existing guard pins the two server
  exceptions, so adding an entry changes a number in a test. The work runs in three rounds
  that end with no unclassified site left (details file). Shapes no text rule can see, such as
  `if team_obj is None: continue` (the shape of M32), are what G2 and G5 are for.
- **G2. Completeness per entity.** The declared list can say a file exists for every listed
  team or event; the rehearsal fails unless it does, including awkward cases, and
  check-prepared checks the same in production.
- **G3. One file for settings** on each side (F5).
- **G4. One firm rule**, in a new section "Fallbacks" of the root `CLAUDE.md`, exactly:

  > **When something expected is absent, find out why and fix the writer.** Do not make
  > the reader cope: no catch that carries on, no default for data that should be there, no
  > second address. A degradation, keeping on in a reduced way when something is missing,
  > is the owner's decision, written in the design document. When a fix seems to need one,
  > stop, and ask the owner with the facts; do not ship it meanwhile. Every degradation the
  > code keeps is on the allowed-fallbacks list
  > (`backend/tests/data/allowed_fallbacks.json`), whose size a test pins.

- **G5. A standing review lens and a brief line**, in that same section; `DEPLOY.md` §2's
  "Reviewed" item points to the lens. The lens, for every build's review brief:

  > Does each change fix a cause or hide a symptom? For every new or changed catch,
  > default, retry, skip or second address, name what is absent or failing, why, and where
  > the failure stays visible: the status line, a failing check, or the failure record. A
  > change that makes a symptom disappear without fixing why it happened is a finding.

  The line, for every agent brief:

  > When something expected is missing or failing, find out why and fix it where it is
  > written; never add a fallback, default, catch or second address to make the symptom go
  > away; a degradation is the owner's decision, not yours.

## Principles this touches

Conforms: the tenet "pages read only static files", made stricter (F6, F7); "older builds keep
working" (page-load plan, interface 3.2), now a two-way rule between releases (F12.6, F12.7);
"production == branch history, always" (the Makefile's `check-deploy-src`), now with the
release's commit recorded (F12.1 to F12.3). Amended in the same change, in the files that
state them: the tenet's paragraph "The guards:" (adds the allowed-fallbacks list and the
completeness check); "`make ship-check` runs after it" (the three checks run inside
`make ship`, F4.4); the way back and Google's layout for the old frontend (retired, F3); plan
D22 (a live copy that answers anything but 200 is read through the index), narrowed to events
(F7.1, in `frontend/CLAUDE.md`); the working style (G4, and choice C's rule).

## Order of work, by risk

Riskiest first, with what makes each risky. This says where attention goes; the
[change-over](#change-over) fixes the sequence.

1. **Seeing work that never ran** (P2, P3, P8): everything else depends on it, and the record
   shares a store with what it records.
2. **Publish steps that swallow their own failure** (P1): failing hard can freeze an event
   weekend over one bad input.
3. **Rollback by redeploy** (F12): it holds only while every release keeps the compatibility
   rule, and the margin under 5 minutes is about a minute and a half.
4. **TBA's unreadable answers** (P7): reading an outage as "event not viable" drops a live
   event.
5. **Settings** (P6): the start-up probe passes before the app is imported.
6. **The seeing ship going red**: two conditions fail today and the checks are new.
7. **Retiring the way back** (C6 to C11): final, since it cannot be rebuilt.
8. **Pages that default** (P4) and **the second address** (P5): visible changes.
9. **Classifying about 140 flagged sites**: large but mechanical.
10. **Shims** (P9): each goes after a read of every season.

## Change-over

Each ship is a plain `make ship` with the checklist of `DEPLOY.md` §2.

1. **Before the seeing ship.** The coordinator's first step fixes the interfaces in code, and
   U7, the fallback guards' unit, lands before the others start, because every unit edits its
   list. The location tables are remade (F11.1); `make schedule` runs, then
   `make resume-cron` (F4.10); the three checks run read-only and what they report is fixed
   (F11.4).
2. **The seeing ship**: F2, F4 except F4.6, F5, F9, F11, F12, round 1 of the fallback guards,
   and G2 to G5. Failures and releases are recorded, the checks run inside the ship, settings
   are stated, the pipeline routes leave the server's event loop, scheduled calls answer
   errors, and TBA's answers are read for what they say. It is the first release with a
   record; F12.7's check against production starts with the next. Then the start-up
   calibration, and choice B's command if option 2 or 3.
3. **The failing ship**, once the record has seen one run of each scheduled source and choice
   A is made: F1, F3.1, F4.6, F6, F8.1, F8.3, F10, round 2. Then the decommissioning (F3.4).
4. **The one-address ship**, once check-prepared has passed inside both ships before it: F7.1,
   F8.2, round 3.
5. **The shims for earlier site builds** [C7, C15] go at the first ship F8.4 lets through.

**A failed deploy.** A failed image build changes nothing; a missing setting stops the ship
before the roll (F5.3); a failed upload leaves the old site with the new server, which only
adds fields; a failed check after the upload leaves the new release live, not recorded as
checked, and `make ship` failing, and the operator fixes forward or rolls back (F12.5).

## What this rests on, security, and scope

- **Beliefs a decision rests on**, each with what follows if wrong: Cloud Run never makes ready
  a revision that exits before listening (the start-up calibration checks it; F5.3 is the
  safety); alerting on uptime checks stays uncharged after Sep 1 2027 (else about $0.35 a
  month); reads of Google's storage and the API's tables fail only briefly (never measured;
  the record measures it, and choice A's figures change); a pull request created and merged by
  one command takes under a minute (if longer, a rollback passes 5 minutes). The rest, with
  the fakes that stand for each outside system, are in the details file.
- **Security:** the tenet is kept and tightened; no page gains a request and no Worker is
  added. The TBA key leaves the source and is treated as public; the server's key is confirmed
  to be another, or replaced (F5.5). A release's commit, shown on every page, is public
  already, since the repository is. The frontend's TBA key for team photos is sent from every
  browser and is public by nature; not examined further.
- **Outside this repository:** the review lens and the brief line (G5) belong in the owner's
  own instruction files as well.
- **Out of scope:** Cloudflare zone settings; the gate's call to the server going through
  Cloudflare (a lost call shows as lateness). **Not examined:** what the audit lists under
  "What was not examined".

## Differences from the code as built

The worklist of what changes in today's code, by area (publishing, seeing failures, reading,
settings, pages, releases, the retirement, the rig, documents), is in the details file's
[Differences from the code as built](2026-12-11-no-fallbacks-design-details.md#differences-from-the-code-as-built).
Its headline: today a killed cycle, a lost call from the gate or a stalled instance records
nothing, caught failures live only in one process's memory, and nothing records which commit
is in production.
