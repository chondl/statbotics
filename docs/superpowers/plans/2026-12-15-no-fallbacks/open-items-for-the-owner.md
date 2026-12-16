# No fallbacks: what is still open, and two rules to keep at hand

This page lists what is still open after the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md) and the owner's
feedback rounds since: the morning feedback round of Tue 12-15, feedback round 3 (the
owner's feedback of Tue 12-15 at about 23:45 PT) and feedback round 4 (the owner's answers to
round 3's report, Wed 12-16). It also keeps two rules that a reader of the
open items needs: the match order rule and what the API latency lines measure. All times are
Pacific.

How the documents divide the work:

- [The feedback report](feedback-report.md) is the record of the morning feedback round,
  deploy by deploy.
- [The report on feedback round 3](feedback-3-report.md) owns what was done in round 3, with
  its evidence. The four choices it left for the owner were decided on Wed 12-16 (below).
  Read it before this page for anything about round 3.
- This page owns what stays open (the choices waiting, the faults not fixed) and the two rules.
- The steps taken, with their commands and result lines, are in the
  [build record](build-record.md).

Before the release of feedback round 4, production ran release `f7f6a16b6ab5` (live
Wed 12-16 01:50 PT), the release of feedback round 3. Round 4 shipped release `c8dedf7a489c`
(Wed 12-16 08:29 to 08:39 PT) and then release `62301469501c`, the two-step upload (Wed 12-16
09:12 to 09:21 PT, `ship: ok`).

## Settled in feedback round 3

The owner asked for these on Tue 12-15 at about 23:45 PT, or decided them then; they are no
longer open. Each is set out in the report on round 3.

- **The match order rule** is settled as shipped in feedback release 2 (the rule is
  [below](#the-match-order-rule)).
- **The nine seasons 2006, 2007, 2008, 2017, 2018, 2019, 2024, 2025 and 2026 are
  republished** under the match order rule; every season's largest change equals the
  predicted figure ([the republish](feedback-3-report.md#the-republish)).
- **The store race replaces the store wait** (`STORE_WAIT_MS`, 2 s). Its head start is set by
  the kind of file since feedback round 4 (below). The rule and the figures are in
  [the requirements, F15](../../specs/2026-12-11-no-fallbacks-design-requirements.md#f15-the-browsers-own-storage-and-the-prefetch).
- **The match page's YouTube player is an exception of the tenet**, with no change for a
  visitor; the [root CLAUDE.md](../../../../CLAUDE.md#tenet-pages-read-only-static-files)
  states it and a frontend guard keeps the player to the match page's video.
- **The proxy Worker exports only its exceptions** to Sentry, since Tue 12-15 23:58 PT
  ([the requirements, F13](../../specs/2026-12-11-no-fallbacks-design-requirements.md#f13-errors-go-to-sentry)).
- **API client errors are the client's**: 404, 400 or 422 with a reason, and no Sentry issue
  ([the API errors](feedback-3-report.md#the-api-errors)).
- **The checks inside `make ship` no longer fail a healthy release**
  ([the failed ships](feedback-3-report.md#the-failed-ships-of-tue-12-15); bounds and evidence
  in [DEPLOY.md, "The checks inside make ship"](../../rig/deploy/DEPLOY.md#the-checks-inside-make-ship)).
- **Sentry's issue list means something wrong now**
  ([the issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md), which
  owns the process).

## Decided in feedback round 4

The owner decided round 3's four choices on Wed 12-16; they are no longer open.

- **Seasons 2009 to 2016, 2020, 2022 and 2023 are not republished.** Each stays as
  published until the daily sweep next republishes it, which happens when The Blue Alliance
  changes something in that season
  ([the choice as it was set out](feedback-3-report.md#whether-to-republish-2009-to-2016-2020-2022-and-2023)).
- **The schedule templates stay on GitHub, and the tenet names the read.** The event page's
  Simulation and SOS tabs read Cheesy Arena's match schedule templates from
  `raw.githubusercontent.com/Team254/cheesy-arena`, in the visitor's browser, with no change
  for a visitor. They are not moved into the store of prepared files because Cheesy Arena's
  licence allows redistribution only to contribute to Cheesy Arena, so publishing them from
  the mirror's public bucket is not clearly allowed. The
  [root CLAUDE.md](../../../../CLAUDE.md#tenet-pages-read-only-static-files) names the read
  among the tenet's exceptions, and a frontend guard keeps it to the tabs' worker
  (`frontend/src/pagesContent/event/[event_id]/worker.ts`).
- **Sentry's missing-chunk filter (`chunk-load-error`) and hydration filter are off** in the
  pages project, since Wed 12-16 07:12 PT, and `make sentry-setup` keeps them off and
  reports either one found on. The hydration filter had dropped 13 events, real faults of
  three blog pages, which are now fixed; the missing-chunk filter had dropped none. Old
  builds' files stay served: every ship uploads every retained build's `_next/static/`
  files beside its own, and a build is retained until 7 days after its successor shipped
  (the carry period). The ship check asks every file of every retained build. A lazily
  loaded part or worker whose code is not served shows "Could not load this part of the
  page. Reload the page to load it again." and is reported
  ([DEPLOY.md §10, "The carry period"](../../rig/deploy/DEPLOY.md#10-static-site)).
- **The store race's head start goes by the kind of file**: 20 ms for most files (at most
  651 KB of JSON, the largest season part), 100 ms for an event file, Noteworthy and the
  Records page's `teams_full` files, and 150 ms for the season list `team_years/{year}` (3.2
  to 3.8 MB of JSON). Measured on the production files in a desktop browser with its
  processor throttled 4x, on a moderately loaded machine, no read outlasted its kind's head
  start: the 20 ms files timed there were at most 435 KB and answered within 17 ms. The
  season parts over 435 KB (up to 651 KB) were timed only on a quiet machine, within
  17.4 ms, where an event file of similar size that passed 20 ms under load also stayed
  under it; under load the largest parts may pass 20 ms. On a busy machine reads outlasted
  their head start at 4x too. At 6x every kind outlasts it on a share of reads (a quarter
  to a third of the reads of the 300 to 450 KB files pass 20 ms), and each such read also
  downloads the file. Storing the large files compressed was measured and not built: it made
  the visitor wait 2 to 3 times as long for the parsed data, to save about 0.5 MB of disk per
  season list.

The owner decided three more on Wed 12-16 at about 09:35 PT, after the release:

- **Cloudflare's Web Analytics beacon stays, and the tenet names it.** Cloudflare writes it
  into every page it serves to a browser, by a setting of the site's zone; the export holds no
  such tag. A browser's load of the live home page (Wed 12-16 10:40 PT) shows a module script
  from `static.cloudflareinsights.com` that posts its report to the site's own address
  `/cdn-cgi/rum` (answered 204). The
  [root CLAUDE.md](../../../../CLAUDE.md#tenet-pages-read-only-static-files) names it among
  the tenet's exceptions.
- **Prepared files change only by adding, for at least the carry period.** This settles the
  choice "nothing protects an old tab from a prepared file whose shape changes". Adding a
  field or a file is allowed at any time; removing or renaming a field, changing a field's
  type or meaning, changing a file's address or structure, or removing a file waits until no
  retained build reads it (ship the code that stops reading it, wait 7 days from the first
  such ship marked shipped, then ship the writer without it). A page that needs a new field
  ships after every file it reads carries it. The rule is
  [requirements F12.6](../../specs/2026-12-11-no-fallbacks-design-requirements.md#releases-and-rollback),
  with an instruction for every session in the root CLAUDE.md. No test checks it.
- **`make sentry-open` lists only the mirror's issues**, from its two Sentry projects
  `statbotics-server` and `statbotics-pages`; it had listed the whole organisation's,
  another project's four among them on Wed 12-16 09:21 PT.

## Done in feedback round 4

- **The ship uploads the site in two steps.** Cloudflare puts a new version of the site in
  place location by location ("version skew"): for a few seconds a page from the new version
  can ask the previous version for a script it lacks, which answers 404. A 404 under
  `/_next/static/` carries the year's immutable keeping (the header rule goes by path), so a
  browser keeps that broken page until a hard reload or the next ship; nothing short of a
  Worker script, which the tenet forbids, changes that header. So the ship first uploads the
  live build's pages with every file of the new build and of the retained builds, asks every
  new file until it answers 200 in three whole rounds in a row (`files-check`, bounded at
  180 s), and only then uploads the new pages. Its first real run, in release
  `62301469501c` (Wed 12-16 09:12 to 09:21 PT): two new files answered 404 at first, the ship
  waited 33 s (three clean rounds after an earlier one with the 404s), went live in 322 s and
  ended `ship: ok`. It proves the new files answered where the mirror's machine asks, before
  any page named them; it cannot prove every Cloudflare location had them
  ([DEPLOY.md §10, "The two-step upload"](../../rig/deploy/DEPLOY.md#10-static-site)).

## Choices that wait for the owner

- [Four degradations still undecided](undecided-degradations.md); each behaves as before this
  work.
- [A tab older than the carry period raises issues at Sentry](#a-tab-older-than-the-carry-period).

Three server changes are not open but deferred by the owner to a later session:
[Deferred by the owner](feedback-report.md#deferred-by-the-owner). One of them, loading the
tables before an instance takes requests, is what removes the stall of each deploy's new
instance (below).

## Faults found that are not fixed

- **The pipeline's bucket stays publicly readable until the old blob addresses are retired.**
  By the owner's decision of Wed 12-16 00:10 PT, `statbotics-staging-site` (every object,
  `state/` included) stays readable by anyone until decommissioning step 8 retires the two
  `blobs-statbotics` addresses, which still answer from it (2 to 106 requests a day over the
  UTC days Sat 12-12 to Tue 12-15). That step, `deploy.sh blobs-retire`, then makes the bucket
  private: public access prevention enforced and the `allUsers` binding removed. The
  decommissioning comes no earlier than Fri 12-18 20:01 PT. No code of the mirror reads the
  bucket without credentials; `make ship` does not change its access.
- **Each deploy's new server instance stalls on its first requests**: 16 to 20 seconds after
  the four deploys of Tue 12-15, and 17 to 18 seconds on the two instances after release
  `f7f6a16b6ab5` (Wed 12-16 01:50 and 01:54 PT), when outside clients waited up to 28 seconds.
  The serving thread sits in a network read with no pipeline run open, and requests queue
  behind it. The ship check now waits it out instead of failing; visitors' API requests in
  those seconds still wait. Loading the tables before an instance takes requests (deferred)
  removes it.
- **Why R2 refused a lone write is unknown.** On Tue 12-15 12:59 PT a full update of 2026
  stopped with `write-failed event/2026ncpem` ("Reduce your concurrent request rate for the
  same object"), a 429, with no other write of that key found. `R2Mirror.put` now writes again
  after 1.5 s on that 429, three writes in all, counts each retry in `r2_retries`, and logs
  Cloudflare's request id; SERVER-7 is resolved in release `f7f6a16b6ab5`. The pipeline's
  other R2 writes (`copy_object` for the live copies, `delete_objects`) do not retry a
  same-key refusal.
- **The path from a real server error to Sentry is shown by tests only**: no real server
  error has occurred since release `f7f6a16b6ab5` went live.
- **Two API answers are left as they are**: a plural query for a season with no tables
  (`/v3/team_years?year=2021`) answers 200 with an empty list, and the Upcoming route's
  default metric `predicted_time` orders nothing.
- **A simulation worker whose read from GitHub fails waits for ever, unreported.** The event
  page's worker (`frontend/src/pagesContent/event/[event_id]/worker.ts`) runs its
  simulation and strength-of-schedule work without catching a failure, so a failed read of
  Cheesy Arena's schedule templates is an unhandled rejection inside the worker. It fires no
  `error` event on the worker, so the Simulation or SOS tab neither shows its status line
  nor reports; only a worker script that does not load, or throws at once, is reported. As
  before this release.
- **A request for a missing build file is answered 404 with a year's immutable keeping.**
  `HEAD /_next/static/chunks/<absent>.js` at the site answers 404 with
  `cache-control: public, max-age=31536000, immutable` (seen Wed 12-16 08:25 PT), so a
  browser may keep the 404 for a year. It comes from the site's header rule and cannot be
  changed without a Worker script; the two-step upload (above) keeps a page from naming a
  file before it answers.
- **Whether a missing-chunk report groups as one issue per cause at Sentry has not been
  seen.** Frame names carry the build's hashes, so one cause may split across chunks and
  builds.
- **The store race is measured in a desktop browser with its processor throttled.** A real
  phone's storage may be slower; the store-silent count in Sentry is the field measure.
- **The API latency lines on an idle instance are not yet seen in production.** Cloud Run
  gives an idle instance no processor; the lines do not count that as a stall, but from Tue
  12-15 17:45 PT to Wed 12-16 02:10 PT no instance went without a request for a whole
  five-minute interval. A quiet night would show it: a request after a minute or more of no
  traffic with `waited_s` 0 and no stall line. Summary lines carrying the watchdog's frozen
  time per interval (`frozen_s`, beside `stalled_s`) would show it whenever it happens; not
  built.
- **The ship check takes about 134 s**, about 70 s of it the browser tool starting a process
  three times a page.
- **The proxy Worker's exception lines carry no request address.** Logging the method and
  address before rethrowing would add them; it is a change to the production Worker, not
  made. The legacy zone's Worker, in the other account, exports nothing.
- **The Records boards order tied matches among completed matches only**, which can differ from
  the season's order during an event (minor; left by its review).
- **A job that outlasts Cloud Scheduler's limit still records nothing wrong in the failure
  record.** The run lines show it: a start line with no finish line.
- **A republish whose health check fails** is one Sentry issue and the job's own record, which
  `/info` does not show (2025's on Tue 12-15).
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.**
- **Deploys can be slow to go live:** feedback release 1 took 1,240 s on a busy machine; other
  deploys of Tue 12-15 took 227 to 450 s. Release `62301469501c`, the first with the
  two-step upload, took 322 s, and the ship printed its own finding "over 5 minutes to live".
- **Five untracked files sit in the deploy checkout** (`5`, `build_offseason_table.py`,
  `chezy-champs-2023-reference.md`, `chezy-champs-2024-reference.md`,
  `chezy-champs-2025-reference.md`). The work of round 3 did not create them and left them
  alone.

## A tab older than the carry period

**What it is.** A tab left open longer than the carry period finds its build's files gone
(the carry period: a build is retained until 7 days after its successor shipped).

**What the code does as built.** A move to a page whose code the tab has not loaded reloads
the tab into the newest build (Next's own behaviour, not reported). A lazily loaded part or
worker shows "Could not load this part of the page. Reload the page to load it again." and
sends a `caught-error` report to Sentry; how Sentry groups a `ChunkLoadError` across chunks
and builds is not yet seen. Under the
[issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md) an issue is
something wrong now, which a tab more than 7 days old is not, so such an issue is noise.

**Options.**

- **(a) Resolve such an issue with a comment** when it comes. Nothing changes in the code; a
  person or agent spends a step on each.
- **(b) The build's time as a seventh build setting.** A missing part in a build older than
  the carry period then sends a log line instead of an issue, and still shows the status
  line. A visitor sees the same as with the code as built.
- **(c) Reload the page automatically** on a missing part. A visitor's old tab reloads into
  the newest build and loses its in-page state. It is a degradation.

**Recommendation.** (b).

**Not known.** Whether Sentry's grouping splits one cause across builds, because frame names
carry the build's hashes; how often a tab stays open more than 7 days.

## The match order rule

Since feedback release 2 (owner, Tue 12-15; settled in feedback round 3) the season's order is computed
where it is needed and never stored: a match's `time` stays The Blue Alliance's scheduled time,
or the stand-in production gives a match with none, and that is what the API and the files
publish. Within an event the schedule decides what it knows: qualification matches by match
number, rounds in turn, a set's matches by match number, and in the 8-alliance double
elimination bracket the sets in set order. The Blue Alliance's times decide the rest. The
matches whose times form the longest run that agrees with that order, inside the event's frame
(its dates widened by three days, inside its season's year), keep their place; every other
match is placed just after the kept match before it, so one wrong time moves only itself and no
match leaves its event's frame.

A question of sequence uses the season's order (the EPA replay, the health checks, a team's
runs of wins on the Records boards); a question of clock time uses `time` (the API, the pages'
match lists, upcoming matches). The health check `match_order` fails for a match outside its
frame, an event out of its schedule's order, or a team's matches at an event rated after its
matches at an event that comes after it (a division before Einstein); each event some of whose
times the order did not keep is the note `health-check-noted`, with the log line
`MATCH ORDER <event> times_not_kept=<n>`. It passes on every season from 2002 to 2026 as
stored. Under the rule some team's match order changes at 39 events; a team's page lists its
matches by clock time, so at those events a visitor sees an order other than the rated one.

## What the API latency lines measure

The lines are meant to give the median and 90th percentile from Sentry alone and to name the
slow requests. What they can say:

- **The server's own time for each request,** from when its HTTP protocol first saw the
  request's bytes to the answer's last byte. The wait behind other requests in the event loop
  (a burst of 24 pages) and a new instance's table load on its first request are inside it.
- **A stall's wait, as an upper bound.** While the event loop is held, requests wait unread in
  the kernel and the process cannot see for how long. A request read right after a stall
  carries the whole stall as its wait, inside its duration, and its line says `took up to …`.
  The interval's summary line states how long the loop stalled and how many requests were read
  after it, so a reader sees which figures hold upper bounds.
- **The requests in flight,** counted from the protocol's read, so a request queued behind
  others names them.
- **Where the serving thread waits during a stall**: the stall line carries its stack, one
  frame per attribute so that Sentry's scrubber cannot blank it whole.
- **Each route family's 4xx and 5xx shares**: client errors, which send nothing to Sentry, and
  server errors, each of which is also a Sentry issue.

What they cannot say:

- **Time before a request reaches the process**: Cloud Run's front end, the network, an
  instance not yet listening. Cloud Run's request log remains the measure of what the client
  saw, and of the 5xx answers Cloud Run makes itself (502 at the request limit, 503 when no
  instance answers).
- **Requests never answered**, such as the queue of a worker killed by gunicorn's timeout; the
  stall start line, flushed when it is sent, still says the thread was held and where.
- **The exact wait of each request read after a stall**: only its bound.

The `api-slow` note stands when a five-minute 90th percentile is over 5 s with at least 10
requests. Comparing a few weeks of notes with Cloud Run's count of slow intervals would show
whether to move it.

## Things to know

- **A restored icon sheet must be removed by hand.** `icon_sheets/2027/7000.860ca6b648c9.webp`
  was put back in R2 with its exact bytes at Tue 12-15 04:19 PT. It exists in R2 only, so no
  clean-up will remove it. It can be deleted any time after Wed 12-16 14:07 PT.
- **The Sentry organisation's name is in checked-in settings and test data,** as the setting
  that says where reports go. It is derived from the account holder's name.
- **Sentry's billing month starts on the 14th,** so the 5,000 errors reset mid-month.
- **A release whose pages need something new of a prepared file ships in two releases**: the
  writer first, then its republish, then the pages. The ship uploads the pages before the
  `check-prepared` step, with no publish between them
  ([DEPLOY.md §1](../../rig/deploy/DEPLOY.md#the-checks-inside-make-ship)).
