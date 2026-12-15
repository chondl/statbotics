# No fallbacks: what is live, and what waits for the owner

This page is the hand-over from the build of the
[no-fallbacks design](../../specs/2026-12-11-no-fallbacks-design.md). The steps taken, with
their commands and result lines, are in the [build record](build-record.md).

## What is live

Three deploys went out on Tue 12-15, each ending `ship: ok`.

| Deploy | Pull request | Release | Started (PT) | What it changed |
|---|---|---|---|---|
| First (seeing) | 99 | `ae5987b6cd3a` | 02:20 | Errors go to Sentry, the failure record and failure check start, the footer shows the release |
| Second (failing) | 100 | `cd1e48e790af` | 03:56 | An update stops on a storage failure and retries at the next five-minute run; pages show the status line; icon files in R2 only; old routes removed |
| Icon-sheet fix | 101 | `d7201830387f` | 04:28 | A replaced icon sheet is kept for as long as a cached index can name it |

At Tue 12-15 04:36 PT the failure check answered ok, the uptime monitor had no failures, and
Sentry had used 5 of the month's 5,000 errors, all of them test errors sent on purpose.

The release of Tue 12-15 (branch `release/feedback-1`, the owner's feedback of that morning)
is the next deploy; the section [Fixed in the release of Tue 12-15](#fixed-in-the-release-of-tue-12-15)
lists what it changes.

## What is not done

- **The second feedback release.** Pages reading the trailing season's own windows, and the
  ship's check failing on a live season's file without them, wait until the data written by
  the release of Tue 12-15 is republished (`make reprocess-year YEAR=2026` and
  `make reprocess-curr-year`).
- **The third deploy (one address) and the ten deletions that follow it.** Its gate is met.
  One of its parts cannot go before Fri 12-18 20:01 PT, by the design's own rule, and the
  deletions remove things in Cloudflare and Google that cannot be brought back.

## Decisions that wait for the owner

### 1. Four fallbacks neither the audit nor the design decided

Each is in [undecided-degradations.md](undecided-degradations.md) with what the code does
today, what a visitor sees when it fails, and the options: the previous season's icon files
absent, a readable TBA answer outside any run, an evidence set without the TBA team list, and
a failing health check outside any run. All four behave as they did before this work, and no
visitor meets any of them today.

### 2. The season's figures shift when 2025 and 2026 are next published

The owner decided on Tue 12-15 that a season's figures count season events and season teams
only. The change reaches further than prediction accuracy and percentiles: every team's
ranks, the scale of the normalized EPA, and through it the start ratings of the next season.

| Figure | 2026 now | 2026 after |
|---|---|---|
| Prediction accuracy | 79.14% over 24,319 matches | about 79.8% over about 18,160 matches |
| Teams ranked | 3,729 | at most 3,666 |
| 90th-percentile EPA | 126.21 | about 127.5 |

2025 moves the same way (23,768 matches at 77.8% to about 17,870 at about 78.4%); seasons
before 2025 do not change. 2025's published figures are rewritten when it is next
reprocessed, which the daily sweep does by itself when The Blue Alliance changes anything in
it. The 2027 start ratings shift slightly once 2026 is republished. Nothing is to decide unless
this reach is not what was meant; the republish after the deploy makes it visible.

### 3. Whether a leading indicator's note sends mail

The run lines record four leading indicators as notes (a run slow against its limit, memory near the
container's limit, storage calls retried, a large blob collection backlog). Today each is a
Sentry log line, sent once while the note stands, and sends no mail. The options: leave them
as log lines, read with `make runs` and `make sentry-recent-logs`; or send one Sentry error
when a note first stands, which mails and costs one of the month's 5,000 errors each time.
The build recommends one Sentry error when a note first stands.

## Fixed in the release of Tue 12-15

- **Health checks on off-season events:** a settled event is Completed whatever its playoffs, a
  playoff team on no alliance at a settled off-season event is a note, and untimed matches are
  placed after earlier rounds (requirements F14); 2026's ten events clear when 2026 is
  republished.
- **The nine page fallbacks around the browser's storage and the prefetch:** kept as designed
  degradations (requirements F15), each with a test.
- **A build archive without its list:** an error; `make archive-init` writes the first list,
  and the ship checks it first (`archive-check`).
- **The trailing season's files read as settled:** the live seasons' team-year and
  Noteworthy files now carry their windows (pages read them in the second feedback release).
- **The blob collection's grace:** counts from when the index stopped naming a file (8 h 2 min),
  recorded in `state/blob_collection`.
- **The daily sweep's answers from The Blue Alliance:** read by the shared reader; a 401 or
  403 is the failure `tba-rejected`, a 404 for a held path keeps the data and is the failure
  `tba-gone` naming it.
- **Sentry reports titled `send`:** every report is titled in plain words, with the tags
  `part`, `source`, `kind` and `subject`; page reports keep the query string.
- **Sentry log lines seemed not to arrive:** they did, a minute late; drops are now counted,
  `make sentry-test` sends and reads back a log line, and `make sentry-recent-logs` prints them.
- **A run's work was invisible:** every pipeline run sends a start and a finish line with its
  figures (`make runs`).
- **The proxy Worker's logs:** exported to Sentry since Tue 12-15 07:31 PT; the fields they
  carry (user agent, `accept` headers, city and region) are allowed, and F13.3 says so.

## Fixed in the second feedback release

The second feedback release (branch `release/feedback-2`) changes these:

- **The trailing season's files read as settled:** pages judge every season's season files
  by the windows the file carries, and the ship's check fails on a live season's file
  without them.
- **The error collector could load before the Teams table was drawn.** It started at idle
  moments after the page's first reads, and the Teams page starts its read one draw after
  the router is ready: with the machine's CPU overloaded on purpose, Sentry's library was
  asked for about 100 ms before the table appeared, in every one of five runs. The
  collector now starts two animation frames after the part of the page that shows its
  content (its data, its status line or a known "not found") is in the document, or 10 s
  after the load event on a page whose content never draws. A page test holds the Teams
  table's file and fails on the old start on a quiet machine too.

## Faults found that are not fixed

- **A job that outlasts Cloud Scheduler's limit still records nothing wrong in the failure
  record.** The nightly blob collection took 65 minutes when run by hand; Cloud Scheduler marked
  the attempt failed at 30 minutes. The run lines now show it: a start line with no finish
  line, and a finish line's time against the limit.
- **A tick took 579 to 1,045 seconds** on the evenings of Fri 12-11 to Sun 12-14, around
  20:30 PT, beside a blob collection whose requests ended 503 after 834 to 1,013 seconds. Not
  investigated.
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.** Unchanged by this work.
- **The first deploy took 450 seconds to go live,** over the ship's own five-minute mark. The
  next two took 231 and 237 seconds.

## Things to know

- **A restored icon sheet must be removed by hand.** The icon-sheet fault deleted
  `icon_sheets/2027/7000.860ca6b648c9.webp`; it was put back in R2 with its exact bytes at
  Tue 12-15 04:19 PT. It exists in R2 only, so no clean-up will remove it. It can be deleted
  any time after Wed 12-16 14:07 PT.
- **Two test runs during the build reached The Blue Alliance.** One unit's tests sent two
  read-only requests for a district's team list before its fake was in place. Nothing was
  written. The test file now refuses network access.
- **The Sentry organisation's name is in checked-in settings and test data,** as the setting
  that says where reports go. It is derived from the account holder's name.
- **Sentry's billing month starts on the 14th,** so the 5,000 errors reset mid-month.
- **The build's worktrees and branches are left in place** under `.worktrees/nf-*`, all merged.
