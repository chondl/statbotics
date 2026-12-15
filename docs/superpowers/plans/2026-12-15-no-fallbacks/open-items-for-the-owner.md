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

## What is not done

The third deploy (one address) and the ten deletions that follow it. The third deploy's gate
is met. One of its parts cannot go before Fri 12-18 20:01 PT, by the design's own rule, and the
deletions remove things in Cloudflare and Google that cannot be brought back.

## Decisions that wait for the owner

### 1. Three health checks fail on 2026 off-season events

A health check is a data check run after each update. Three of the existing checks fail on
production data today. Before this work their failure was printed where nobody looked. Now the
next update of the 2026 season records them, the failure check answers "failing", and Sentry
mails. That lasts until the 2026 window closes on Mon 12-28, or until the causes are settled.
A failing health check stops no update and changes nothing a visitor sees.

| Check | What is wrong | Where |
|---|---|---|
| An event past its end is not completed | Ten off-season events still show as ongoing. Seven have no playoff matches at The Blue Alliance; three have matches it never filled in | `2026kylou`, `2026rsr`, `2026wvrox` and seven others |
| A playoff team is on no alliance | Seven teams played a playoff match but The Blue Alliance lists them on no alliance | `2026aroz`, `2026isios`, `2026nydix`, `2026sunshow` |
| Ratings before playoffs do not match | Seven teams at one event, whose playoff matches are timed earlier than its last qualification matches | `2026miwyo` |

The options, per check:

- **Fix the rule that produces the wrong result.** For the first check that means deciding
  when an event with no playoff results counts as completed, for example a set number of days
  after its end date. A visitor then stops seeing those ten events as ongoing. This is the only
  option that changes what a visitor sees.
- **Correct the data by a checked-in table**, as the design does for time zones: an entry per
  event saying what The Blue Alliance has wrong. This costs an entry each time it happens.
- **Stop applying the check to off-season events.** Off-season data at The Blue Alliance is
  entered by volunteers and is often incomplete. This silences the check where it is most
  likely to be noise, and also where it would catch a real fault.
- **Leave it.** The failure check stays failing until Mon 12-28. While it is failing, a server
  that goes down sends no new mail, which the design lists as a known risk.

Recommended: fix the rule for the first check, because visitors see its result, and decide the
other two after seeing how often off-season events trip them.

### 2. Fifteen fallbacks neither the audit nor the design decided

Each is in [undecided-degradations.md](undecided-degradations.md) with what the code does
today, what a visitor sees when it fails, and the options. All fifteen behave as they did
before this work. The nine in the pages' reading code are on the allowed-fallbacks list as
awaiting this decision.

### 3. One more permission on the Cloudflare token

Exporting the proxy Worker's logs to Sentry was refused. The token
`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` needs Account, Workers Observability, Edit. Until then
errors from the proxy Worker do not reach Sentry. It serves the old API name
`api-statbotics.iterativerefinement.com`.

## Faults found that are not fixed

- **The blob clean-up has the flaw the icon-sheet fix removed.** Its 48-hour grace counts from
  when a file was made, not from when the index stopped naming it. The index there is cached
  for 60 seconds and rewritten at every update, so the exposure is a few minutes, or an open
  tab holding an old index. It needs a different fix from the sheets'.
- **A job that outlasts Cloud Scheduler's limit looks fine to the failure record.** The nightly
  blob clean-up took 65 minutes when run by hand, clearing 76,702 leftover objects (2.0 GB)
  that earlier runs never reached. Cloud Scheduler marked the attempt failed at 30 minutes; the
  run finished and recorded nothing wrong. The next run should be short.
- **A health check that itself crashes during a full current-season update stops that update
  and does not clear by itself.** Unchanged by this work.
- **In the daily sweep, a 401 or 403 from The Blue Alliance is only a note, and a 404 records
  nothing.** Unchanged by this work.
- **A page's status-line report shows in Sentry under the title `send`,** not the message. The
  report itself carries the right file path and status.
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
