# No fallbacks: fix the masked defects and stop new ones

Written Fri 2026-12-11 (Pacific) from [the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md).
The audit found, in the mirror's changes, 32 fallbacks that mask a defect, 14 designed
degradations and 15 change-over shims, in ten recurring patterns. This design fixes the cause
of every masking fallback it can, removes every shim whose transition is over, makes failures
visible where nobody sees them today (including work that never ran), and adds guards so that
coding agents, who make almost every change here, stop adding new fallbacks. Nothing here is
built. The work starts from `cph-staging` at `8f67bc0`.

This document holds what is needed to decide and approve. [The details file](2026-12-11-no-fallbacks-design-details.md)
owns the rest: the requirements this page cites by range, the sources table, the kinds of
failure, the snapshot's states, the 61-item table, the fallback guards' counts and rounds, the
interfaces between units, the fakes, the test for every requirement, the units and their
files, and how the two adversarial reviews of a draft were answered.

## What you are asked to decide and approve

1. [Choice A: the way back](#choice-a-the-way-back). Recommended: option 2.
2. [Choice B: how hard a publish failure fails](#choice-b-how-hard-a-publish-failure-fails).
   Recommended: retry, then fail, for season data; publish what it can for side lists. It can
   wait until the seeing ship has measured how often reads fail.
3. [Choice C: who hears of a failure between ships](#choice-c-who-hears-of-a-failure-between-ships).
   Recommended: option 2, an uptime check.
4. [The start-up calibration](#the-start-up-calibration), the one step that changes
   production configuration.
5. The exact wording of [the firm rule, the review lens and the brief line](#part-2-stopping-new-ones)
   (G4, G5).
6. The operator steps: run `make schedule` once and resume the schedulers before the seeing
   ship (F4.10); confirm the weekly location workflow is switched on (F11.1); replace the
   key for The Blue Alliance (F5.5); under choice C option 2, run `make failure-alert` with
   the address the mail goes to; under choice A option 2, the re-ship calibration.
7. Whether any team that cannot be placed in a California half after F11.1 should stay
   unplaced; it would be added to the table below, with the answers that failed to place it.

## What this work fixes, and what it does not

Of the 61 items, this work fixes or removes 43 under choice A option 2 (the recommendation)
or option 3, and 36 under option 1. One more (listed teams without a team file [M32]) was
fixed before this work. The 14 designed degradations stay, because each handles a condition
that occurs in normal operation; one gains a visible sign (F10.1) and one a test (F10.2).

**Not fixed by this work and why**

| Item | Why its cause is not fixed here |
|---|---|
| Invalid time zone, the page uses the UTC date [M27] | The zone comes from The Blue Alliance, and nothing in the data says what the right zone is. A bad zone now fails a health check, so a person corrects it with an event override |
| Legacy domains [C12], the `/apikey` redirect [C13] | Permanent by design: API clients that do not follow redirects, and an old link. Not transitions, so no end |
| The way back and its pipeline code [C6 to C11], and `team_to_events` [C15] | Only under choice A option 1, which keeps them |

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
- **The way back** is the old frontend service `statbotics-web-pp`, which
  `make site-route-back` puts behind the site's address. **The ship check**
  (`make ship-check`) opens one page of each type in a browser. **check-prepared**
  (`make check-prepared`) checks that the files pages read are at the data address. The
  **`/info` flags** are the server's error fields in `/info`.
- Items: **M1 to M32** mask a defect, **D1 to D14** are designed degradations, **C1 to C15**
  are shims. This page names an item in words with its number in brackets; the
  [61-item table](2026-12-11-no-fallbacks-design-details.md#every-audit-item-and-what-happens-to-it)
  lists them all. The page-load plan's decisions are written "plan D18" to keep them apart.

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

The pipeline and its runs:

- **TBA** is The Blue Alliance, the source of match data. A **cycle** is one run of the
  pipeline for one season: it reads TBA, computes, and publishes. The **current season** is
  2027; the **trailing season** is the one before, refreshed until its **trailing window**
  closes on Dec 28. Cloud Scheduler's five-minute **tick** calls the **gate**, whose **gate
  probe** asks TBA for changes and starts a cycle when it sees one. `chain_pending` is a flag
  in the index asking for a full current-season cycle after an older season changed. The
  **sweep** is the daily job that revalidates one past season against TBA. The **EPA seed**
  is the earlier seasons' ratings a season starts from.
- A **snapshot** is a cycle's saved objects, which the next partial cycle starts from.
  **Windows** are the date ranges, in a season-wide file, during which its events are
  **unsettled** (from start until 48 hours after the end); a **settled** event's file no
  longer changes. A past season's files sit under an **epoch**, named in the index by
  `hist_epoch`. The **rehearsal** (`test_rollover_rehearsal.py`) publishes fake seasons and
  checks every declared file. The **declared list** (`prepared_files.json`) names every
  prepared file by its path pattern, and who reads it; its `older_builds` entries name what earlier site builds
  read.
- A **retained build** is an earlier site build whose script files are still uploaded with
  each ship, until 7 days after the next shipped build. The **rig** is the deploy tooling in
  `docs/superpowers/rig/deploy/`.
- A **run** is one execution of a piece of recurring work: a tick, a cycle, a daily job, a
  reprocess job. A **source** names one such piece of work (`tick`, `cycle-current`, `job-blob-collection`, …); the
  [sources table](2026-12-11-no-fallbacks-design-details.md#sources-and-lateness) is the only
  place sources are defined.
- A **health check** is one of the existing invariants run over a season's objects after a
  cycle. The **failure record** holds, for each source, when its last run started and last
  finished successfully, and the failures and notes of recent runs. The **failure check**
  reads it against the clock. A **failure** counts toward the failure check; a **note** is
  shown but never counts. Each carries a **kind** from a fixed list and at most one
  **subject** (a prepared file's path, an event key or a season year).
- **File groups**: **season data** are the prepared files a live event's pages draw from
  (`event/{key}`, `events/{year}`, the season list with its top-100 file and 11 season parts,
  `team/{n}`, `teams/all`); **side lists** are `events/all`, Noteworthy, the four Upcoming
  files and the two home files; **follow-on files** are written after the index and repaired
  by a later run (live copies, icon files).
- The **allowed-fallbacks list** names every designed degradation the code keeps. The
  **fallback guards** are the two tests that fail on a fallback not on it.
- **The operator** is whoever runs a ship or a rebuild, a person or an agent. **The
  coordinator** is the agent that runs the build of this design. A **unit** is one strand of
  that build, run by one agent ([units](2026-12-11-no-fallbacks-design-details.md#units-of-work)).
- The three ships, in order: the **seeing ship** records failures and runs the checks; the
  **failing ship** makes publish failures fail; the **one-address ship** removes the second
  address ([change-over](#change-over)).

## Choice A: the way back

**What it is.** The old frontend service `statbotics-web-pp`, kept with its last image.
`make site-route-back` points the site's address at it. It reads the old prepared-file
address in Google's storage and pings the server from live event pages.

**What the code does today.** Six pieces keep it working: every current-season publish
writes each changed file twice to Google's storage, versioned and unversioned [C6]; the live
seasons' data-URI icon files [C7]; the rule keeping Google's layout and the full
`manifest.json` map for it [C8]; the ping route [C9]; ten server page routes and the site
router's root [C10]; and the service with its target [C11]. No check tests it, and its
`Dockerfile` no longer builds.

**Option 1: keep it, made tested and rebuildable.** Built by unit U6: F3.2 `make
way-back-image` builds its image from a pinned commit; F3.3 a step of `make ship` opens one
page of each type at its own `run.app` address; the declared list keeps the files it reads.
The six pieces and `team_to_events` stay with no end, and every pipeline change must keep
the old layout working. The operator gets a way back that also covers a data-layer change in
the new site. Cost: an image build once, seconds of checking per ship, a Cloud Run service at
zero instances; the lasting cost is two frontends' data.

**Option 2: re-ship the previous build, and retire the six pieces.** Built by U6:

- F3.4 Each ship archives its whole site (the last export measured 12 MB), kept by the
  archive's rule for script files: until 7 days after the next shipped build, and always
  the newest checked build. The **previous build** is the newest build whose three checks
  passed (F4.4) and which is not the build now live; a build whose checks failed never counts.
- F3.5 `make site-reship-previous` uploads the previous build's pages together with the
  script files of every retained build, the build being left included, through the ship's
  own stage-and-upload path, fed from the archive. It is recorded as a shipped build. A
  visitor who loaded the build being left keeps its page up to 4 hours and keeps running it,
  because its script files stay served. Cloudflare's own rollback restores only one
  version's files, which would break those pages.
- F3.6 The ship check, at every ship, serves the previous build locally from the archive and
  opens one page of each type against the live data address. This cannot be a contained
  test, because the previous build lives in the archive outside the container; F3.1 is the
  contained part.
- F3.7 After the re-ship calibration (the first re-ship, run right after a ship and checked),
  unit U8 removes the six pieces, keeping the two filtered server routes and every renderer.

A re-ship takes an upload with no build; how long is not measured. It does not undo a backend
or data change; those are fixed forward.

**Option 3: retire it, with no replacement.** F3.8 U8 removes the six pieces after the
seeing ship. A bad site build stays live until a fix-forward `make ship` finishes, which
builds the image, rolls the server and builds the site (not measured end to end; the
server's new revision has taken 8 to 14 minutes to report ready).

Under every option, F3.1: the declared list names every file and field a retained build
reads, and the rehearsal checks each is still written (units U7 and U2).

**Recommendation: option 2.** A way back nobody can rebuild or test is a promise nobody can
keep, and the archive already holds each build's script files.

**What is not known.** Whether `statbotics-web-pp` still answers (U6 settles it with one
read-only request before the seeing ship). Whether any outside reader uses the unversioned
copies through the old blob address: the alias stays [C12], but under options 2 and 3 it no
longer finds current-season files by their plain names.

## Choice B: how hard a publish failure fails

**What it is.** What happens to the rest of a cycle when a read it needs fails. Where a file
can be built from the cycle's own objects, the read is removed instead (F1.8: Noteworthy and
the four Upcoming files), and one event's failure never blocks the others (F1.9). The choice
covers the reads that need other seasons' data: the all-seasons read for team pages and the
read for pruning `teams/all` (season data), and `events/all` and last season's top teams and
champions on the home page (side lists). Follow-on files have no choice: they are written
after the index, so a failure leaves them for the next run to repair. The read for the EPA
seed fails the cycle in every case (F1.7).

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
   Each failing read can add up to 35 s, holding the pipeline lock that long.
3. **Publish what it can.** The failing file keeps its old copy; the rest publishes. Every
   such file is rendered at every cycle anyway, so the next cycle tries again.

| File group | Option 1 | Option 2 | Option 3 |
|---|---|---|---|
| Season data | every page at the last good cycle, with nothing saying so, until a cycle succeeds; each failed tick adds five minutes | the same, but a failure shorter than 35 s costs nothing | event pages move while team pages or the team list do not, until the next cycle, which runs only when TBA next changes: minutes during an event, hours or days outside one |
| Side lists | the whole site holds, as for season data | as option 1, after 35 s | that list stays old until the next cycle |

**An input that fails every cycle.** Under options 1 and 2 the season's data stay at the last
good cycle until a fix ships, for as long as nobody is reachable. The failure check fails
within 20 minutes, and choice C decides who hears; under choice C option 1, nobody hears
until the next ship. Under option 3 only the failing file stays old.

**Recommendation:** option 2 for season data, which must agree with each other and are what a
live event's visitors read; option 3 for side lists, where one stale list harms little and
failing the whole cycle over it would stop event data.

**When to decide.** The choice can wait until the seeing ship has recorded how often these
reads fail. Meanwhile they keep today's behaviour (the file is skipped) but every failure is
recorded; only the failing ship needs the answer.

## Choice C: who hears of a failure between ships

**What it is.** The failure check answers whoever asks; something must ask regularly and tell
a person. Today nothing does: the nightly blob collection failed three nights running and
nobody knew [M13]. In the season, events run on weekends, when a ship may be days away.

**Option 1: at ships only.** `make ship` and `make failure-check` ask; they do so under every
option, so options 2 and 3 are additions. No setup or cost. Cannot see anything between ships,
including a down or stalled server.

**Option 2: add an uptime check.** Cloud Monitoring calls the failure check every five minutes
from three regions and mails when it fails twice running (a 503, a timeout or no answer). It
sees a failing source, a stalled server and a down server. Cost: about 26,000 calls a month,
within the free million; alerting on uptime checks is not charged, including after Sep 1
2027, when other alerting starts to cost (pricing page, believed); one notification channel.
U6 writes `make failure-alert`, which creates both; the owner runs it once with the address,
which is never committed. A ship's roll does not mail (the old revision serves until the new
one is ready); a rebuild's pause does not mail until the pause note runs out. The mail names
the check and when it began failing, not the reasons; `make failure-check` gives those.
Cannot see a page broken while its data are fine (the ship check's job), or anything while
Cloud Monitoring itself is down.

**Option 3: add a log-based alert** on the failure check's 503 lines or on Cloud Scheduler's
failed attempts. Cost: $0.35 a month per metric reference from Sep 1 2027. Cannot see a
stalled or down server (no log line), and the scheduler's attempts fail for reasons unrelated
to the work.

**Recommendation: option 2.** It is the only option that sees a dead server, it costs nothing,
and TBA outages do not mail, because they are notes.

**What is not known.** How often the check will fail once the record is honest.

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
is choice C's uptime check. The server answers while any pipeline runs (F4.9).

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

**Pausing for a rebuild.** `make pause-cron` writes a pause note ending after six hours by
default (the longest rebuild seen, on Fri 12-11, took under two and a half), or `HOURS=n`;
`make resume-cron` deletes it. While it holds, scheduled sources are not late; after its end,
the failure check fails `paused-too-long`. The failure check itself is never paused.

**Nothing secret or raw leaves the server.** The bucket is publicly readable, and the
failure check's answer and `/info` are public. A failure or note carries only source, kind,
subject and times; kinds are a fixed list and a subject must match the pattern of a prepared
file's path, an event key or a season year. No exception text, host, header, query string or
key goes to an object or an answer; the full error goes to the server's own log.

**TBA outages are not site failures.** TBA answering 5xx, timing out or not answering is a
note (`tba-unavailable`), never a failure, and the run that met it still finished.

## Part 1: fixing and removing

Each requirement states an outcome; the details file's
[Verification](2026-12-11-no-fallbacks-design-details.md#verification) gives its test. The
order of a cycle's writes is: prepared files and the index, the home files, the live copies,
the snapshot last.

### F1. Publish steps report their failures (P1)

Covers the teams list read best-effort [M1], `events/all`, team pages, Noteworthy and
Upcoming skipped [M2 to M4], live copies [M9], the API's table reads [M18, M19], the home
files [M20, M21], the EPA seed [M22], the prune [M23] and past-season icons [M29].

- **F1.1** No file a cycle owns is skipped silently. When a file cannot be rendered, the
  outcome follows its file group under choice B, and in every option the failure is recorded
  with the file's path as subject.
- **F1.2** A current-season publish is always given the teams list; nothing reads it at
  publish time and publishes an empty list.
- **F1.3** A team page that should change and was not published is published by a later
  cycle.
- **F1.4** The snapshot is a cycle's last write; a cycle that fails writes none, so the next
  tick's gate probe sees the same change again and no refresh is lost.
- **F1.5** A live copy that differs from the index is repaired at each tick, and is a failure
  after 15 minutes (three ticks).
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

### F3. The way back (C6 to C11)

Numbered in [choice A](#choice-a-the-way-back), per option.

### F4. Failures are recorded where something looks (P2, P3, P8)

- **F4.1** The failure record and the failure check work as
  [How failures are seen](#how-failures-are-seen) says, and `/info` shows the record.
- **F4.2** Health check results are kept per season; a trailing cycle never replaces the
  current season's.
- **F4.3** The failure check's answer holds only what "Nothing secret or raw leaves the
  server" allows, shown by a test whose failing fake's error text holds a Cloudflare R2 host
  and the TBA key.
- **F4.4** `make ship` runs the ship check, check-prepared and the failure check after the
  upload, marks the build checked in the archive only when all three pass, and otherwise exits
  non-zero, printing the failing lines and the way back's command.
- **F4.5** A scheduled call that did not do its work answers an error: the tick when a gate
  probe or the live-copy sync failed [M11], the sweep when its reprocess failed [M12], and the
  blob collection, the team refresh and the icon update when they failed.

F4.6 to F4.10 (details file): the snapshot's three states, each with its outcome at each
caller [M24]; checks that fail on what they cannot judge, including check-prepared's
unreadable dates [M30] and epoch default [M25] and the ship check's Worker rule [M31];
check-prepared's wider coverage, read from the index; every pipeline route off the server's
event loop, so the blob collection finishes [M13]; and `make schedule` managing all five
scheduled jobs.

### F5. Settings are stated, never defaulted (P6)

Covers upstream's bucket [M5] and API [M6] as defaults, the TBA key in the source [M7] and the
R2 mirror turned off [M8]. In outline (F5.1 to F5.6 in the details file): `PROD` must be
exactly `True` or `False`; in production every required setting is read through one helper
that raises naming it; the start command checks them before the server starts (F5.2);
`make ship` refuses to roll a service that lacks one (F5.3); the site's export refuses to build
without its three settings; production has no mode with the mirror off. **F5.5** The TBA key
in the backend's source leaves it, and because it stays in git history it is treated as
public: the operator confirms that the secret the server uses (`tba-auth-key`) holds a
different key, and if not, issues a new one at TBA and stores it there.

### F6. Every read of a prepared file ends in data or the status line (P4)

- **F6.1** Search, Compare and the line charts show the status line when `teams/all`,
  `events/all` or a season's file cannot be read [M28].
- **F6.2** An index without `hist_epoch` is missing data: the status line [M25]. Every index
  the pipeline writes carries it.
- **F6.3** Every season-wide file carries its windows (the rehearsal checks each one the
  declared list names), and one that lacks them is missing data. An event without valid dates fails a health
  check; the page reads such an event every minute, which shows correct data [M26].
- **F6.4** An invalid time zone fails a health check [M27].

### F7. One address per file (P5)

- **F7.1** A live copy of a season part or the top-100 file that answers other than 200 shows
  the status line; the page reads no index for it [M10]. Two event reads still go through the
  index after a miss: a page's first read of an event it knows nothing of [D2, plan D18], and
  the live read of an event the page takes as unsettled, which may just have settled. Ships
  only after check-prepared has passed inside `make ship`.

### F8 and F9. Shims end, and documents tell the truth (P9, P10)

In outline (details file): every shim whose transition is over goes after a read of every
season confirms it [C1 to C5, C14]; the shims for earlier builds [C7, C15] go when
`site_static.py` stops refusing their removal, which it does while a retained build (or, under
choice A option 2, the previous build) still reads them; under option 1 both stay. No
document promises a fallback the code lacks.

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
  it, and the operator confirms the weekly workflow that remakes them is switched on.

F11.2 to F11.4 (details file): the blob collection's fix and the corrected scheduled jobs are
in place before the seeing ship, and the coordinator runs the three checks read-only against
production first, fixing every condition they report.

## Part 2: stopping new ones

A rule alone did not stop fallbacks, so the fallback guards are mechanical; rules follow.

- **G1. Every flagged site is classified once, and the list holds only designed
  degradations.** The fallback guards flag catches that never re-raise, empty-value defaults in
  the data layer, and environment reads outside the two settings files: about 140 sites today.
  This work classifies each once: **innocent**, rewritten so it is no longer flagged or
  matching one of a few allowed shapes; **masking**, fixed; or **designed degradation**, kept
  as an entry with its condition, how its failure stays visible, its test and the design
  section that decided it. The one exception is M27's page catch (see the table above). An
  entry is a site in the code, and one degradation may have several; the list should end near
  22 entries (an estimate from reading all 70 Python sites and about 25 of the frontend's). Each
  fallback guard pins its count in its own test file, as the existing guard pins the two server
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
working" (page-load plan, interface 3.2), now checked (F3.1, F8.4). Amended in the same change,
in the files that state them: the tenet's paragraph "The guards:" (adds the allowed-fallbacks
list and the completeness check); "`make ship-check` runs after it" (the three checks run
inside `make ship`, F4.4); the way back and Google's layout (as choice A decides); plan D22,
narrowed to events (F7.1, in `frontend/CLAUDE.md`); the working style (G4).

## Order of work, by risk

Riskiest first, with what makes each risky. This says where attention goes; the
[change-over](#change-over) fixes the sequence.

1. **Seeing work that never ran** (P2, P3, P8): everything else depends on it, and the record
   shares a store with what it records.
2. **Publish steps that swallow their own failure** (P1): failing hard can freeze an event
   weekend over one bad input.
3. **TBA's unreadable answers** (P7): reading an outage as "event not viable" drops a live
   event.
4. **The way back** (C6 to C11): a careless re-ship breaks pages loaded from the build left.
5. **Settings** (P6): the start-up probe passes before the app is imported.
6. **The seeing ship going red**: two conditions fail today and the checks are new.
7. **Pages that default** (P4) and **the second address** (P5): visible changes.
8. **Classifying about 140 flagged sites**: large but mechanical.
9. **Shims** (P9): each goes after a read of every season.

## Change-over

Each ship is a plain `make ship` with the checklist of `DEPLOY.md` §2.

1. **Before the seeing ship.** The coordinator's first step fixes the interfaces in code, and
   U7, the fallback guards' unit, lands before the others start, because every unit edits its
   list. The location tables are remade (F11.1); `make schedule` runs and the schedulers are
   resumed (F4.10); the three checks run read-only and what they report is fixed (F11.4).
2. **The seeing ship.** Failures are recorded, the checks run inside the ship, settings are
   stated, the pipeline routes leave the server's event loop, scheduled calls answer errors.
   Then the start-up calibration, and choice C's uptime check.
3. **The failing ship.** Once the record has seen one run of each scheduled source and choice
   B is made: the publish path's failure handling and the page changes other than F7.1; the
   fallback guards' second round.
4. **The one-address ship.** F7.1 and F8.2, once check-prepared has passed inside both ships
   before it; the fallback guards' last round.
5. **Retirement** under choice A options 2 and 3: under option 2 the re-ship calibration
   first, then U8.

**A failed deploy.** A failed image build changes nothing; a missing setting stops the ship
before the roll (F5.3); a failed upload leaves the old site with the new server, which only
adds fields; a failed check after the upload leaves the new site live, not marked checked, and
`make ship` failing, and the operator fixes forward or takes the way back of choice A.

## What this rests on, security, and scope

- **Beliefs a choice rests on**, each with what follows if wrong: Cloud Run never makes ready
  a revision that exits before listening (the start-up calibration checks it; F5.3 is the
  safety); alerting on uptime checks stays uncharged after Sep 1 2027 (else about $0.35 a
  month); reads of Google's storage and the API's tables fail only briefly (never measured;
  the record measures it, and choice B's figures change). The rest, with the fakes that stand
  for each outside system, are in the details file.
- **Security:** the tenet is kept and tightened; no page gains a request and no Worker is
  added. The TBA key leaves the source and is replaced (F5.5). The frontend's TBA key for team
  photos is sent from every browser and is public by nature; not examined further.
- **Outside this repository:** the review lens and the brief line (G5) belong in the owner's
  own instruction files as well.
- **Out of scope:** a way back for the server or for data; Cloudflare zone settings; the gate's
  call to the server going through Cloudflare (a lost call shows as lateness). **Not
  examined:** what the audit lists under "What was not examined".

## Differences from the code as built

The worklist of what changes elsewhere:

- Publishing: `_best_effort` and the skip branches in `storage.py`; the snapshot written before
  the home files; `publish_home_best_effort`; `write_past_icons`' silent return; the seed
  read's partial keep; the prune's skip; Noteworthy and Upcoming read from the tables.
- Seeing: a killed cycle, a lost call from the gate or a stalled instance records nothing
  today, and caught failures live in module flags of one process (`SEED_INCOMPLETE`,
  `PUBLISH_SKIPPED`, `PARTIAL_SKIPPED`, `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR`, `R2_MIRROR`,
  `invariants.last_results`), which give way to the record. Pipeline routes declared
  `async def` become plain functions; scheduled calls answer errors. The scheduled jobs have
  drifted (the blob collection's deadline is 180 s, two jobs go through the legacy Cloudflare
  alias, one to an older address, and `deploy.sh` creates four of the five).
- Reading: `read_snapshot` returns three states; DuckDB's sync stops answering from old
  tables; the TBA reader tells outages, "no such thing" and unreadable answers apart.
- Settings: `PROD`'s default, the production defaults, the key in the source, the R2 "off"
  mode's parts and the frontend's setting defaults go.
- Pages: `store.ts` stops reading season parts and the top-100 file through the index; four
  data functions return `missing`, not `[]`; the epoch default leaves the frontend and
  `check_prepared.py`.
- Rig: `make ship` runs three checks and marks a build checked; the Worker counts become a
  configuration rule; `make pause-cron` and `make resume-cron` handle the pause note;
  `site_static.py` records each build's checks and reads; the location table builder gains a
  second source.
- Documents: those of F9.1, and the root `CLAUDE.md` sentence "`make ship-check` runs after
  it".
