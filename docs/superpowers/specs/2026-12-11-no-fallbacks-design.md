# No fallbacks: the design in short

Revised Mon 2026-12-14 (Pacific). This is the whole design at the level needed to approve it.
The build works from two longer files, which you do not need to read:
[the requirements](2026-12-11-no-fallbacks-design-requirements.md) and
[the details](2026-12-11-no-fallbacks-design-details.md).

## The problem

A **fallback** is code that quietly does something else when what it expected is missing: it
reads a second address, uses a default, or catches an error and carries on. The symptom
disappears and the cause stays. [The audit](../research/2026-12-11-fallback-audit/fallback-audit.md)
found 61 of them in the mirror (the site at statbotics.popcornpenguins.com), and 32 hide a real
defect.

They went unnoticed because the mirror has no place where errors are collected. An error
today ends in a server log line, a flag in one process's memory, an agent's terminal, or a
visitor's screen. Nobody is told. The audit found one nightly job killed on each of the three
nights from Wed 12-09 to Fri 12-11, with nothing reporting it.

## What this work does

1. **Sends every error to one place and tells you.** Errors from the server, the deploys, the
   pages and the GitHub workflows go to Sentry, an outside error service, on its free plan.
2. **Notices work that never ran.** The mirror keeps a **failure record**: when each scheduled
   job last finished, and what failed. A public address on the server, the **failure check**,
   reads it and answers "all on time" or names what is late or failing. Sentry asks the
   failure check every five minutes.
3. **Fixes the causes.** Of the 61, 43 are fixed or removed, 14 are kept on purpose, one was
   fixed earlier, and three stay: the old API address and the old site redirect, which are in
   use; one old link, permanent by design; and events with a bad time zone from the data
   provider, which a data test now reports and an agent corrects.
4. **Retires what only old code needed:** the old frontend service in Google Cloud, and the
   two **old data addresses** (`blobs-statbotics…` under both domains), through which outside
   readers could fetch data files.
5. **Makes a rollback ordinary:** every release records its commit, and going back is a
   revert and a deploy.
6. **Stops agents adding new fallbacks,** with two tests and one rule.

Nothing is built yet. No new paid service is involved: Sentry's free plan, and one new bucket
in the Cloudflare storage the mirror already uses, whose size has not been costed.

## What you need to do

1. **Approve this design.** Approval covers three things you might otherwise not notice you
   are deciding: the deletions under [What is retired](#what-is-retired); the
   [wording](#wording-to-approve) of the rules, the notice and what a visitor reads; and the
   [degradations kept on purpose](#degradations-you-are-deciding-to-keep).
2. **Create a Sentry account on the free plan, make one personal token, and put it in the
   Keychain** as `SENTRY_AUTH_TOKEN`. The agent cannot write to your Keychain, so this is the
   one command you run: `make secret-set SCOPE=popcornpenguins NAME=SENTRY_AUTH_TOKEN` in
   `~/agents/control`. Then start a new agent session, because a session reads its secrets
   when it starts. The agent tells you which rights the token lacks, if any.

The agent that runs the build does everything else: it sets Sentry up with the token,
creates the storage, runs every deploy and test, and does the deletions.

**What could come back to you during the build.** Each of these happens only if something
turns out other than expected:

- Cloudflare or Sentry allows a setting only in its dashboard. The likeliest is widening the
  server's storage key to cover the new bucket. You set it there.
- One of six things Sentry is believed to do, from its documentation, does not work when
  tried (see [Risks and unknowns](#risks-and-unknowns)). You decide what replaces it.
- Sorting the mirror's existing fallbacks turns up a degradation that is not among those you
  decide below. The agent brings you all of those in one list, once.
- A test of the live site before the first deploy finds a fault that needs your decision.
- Requests to the old data addresses have risen again by the time they are due to be deleted.
  You decide whether to wait.

**What stays with you afterwards.** One choice, below:
[who looks at Sentry](#choice-who-looks-at-sentry). The design does not depend on you
reading Sentry's mail or passing it on.

## What a visitor sees

Almost nothing changes when all is well. The changes are in what a visitor sees when
something is wrong.

| Situation | Today | After |
|---|---|---|
| Search, Compare or a chart cannot load its list | An empty list, as if there were no teams | The status line, the message pages already use, in that part of the page: "Could not load this page's data" |
| A season's team list is missing at its usual address | The page quietly reads it from a second address | The status line |
| A page shows an older saved copy because its fresh read failed | The old copy, with no sign it is old | The old copy, and where the status line would be, one line: "Could not update this page's data. Showing a copy from Fri, Dec 11, 7:41 PM." (the date in the visitor's language and time zone) |
| The mirror's storage is failing | Some pages move and others silently do not | Pages hold at the last good update until storage answers |
| One event or one team page has bad data | It can stall quietly | That one page stays at its last copy; every other page keeps updating |
| Any page | — | The footer ends with the release in small text: "Release 97927ba1c2d3" |
| The API page | — | A notice, at the top of its list of changes, that the old data addresses are going away. It comes down when they are deleted |

**Page speed is protected.** The page collector, the small program that reports a page's
errors to Sentry, does nothing before a page's content is drawn except keep an error for later.
The page-load measurements must show the time to content unchanged.

**Privacy.** A report carries no cookie and nothing that identifies the visitor. Sentry sees
the visitor's network address, as any server does, and is set not to store it. This is the
first request a page makes to an outside service, so it needs an exception to the
static-files rule, your rule that pages read only static files; the exception is under
[Wording to approve](#wording-to-approve).

**What is public.** The failure check is public, like the server's other status addresses.
It shows which job failed, the kind of failure, which file, event or season, and when. Error
text goes to Sentry alone.

## What outside users of the API see

The API is the part of the mirror that outside programs use.

- **An API call can now answer an error where it used to answer from older tables.** When
  the server cannot read the list of its own tables, it says so. Answering from old tables
  hid the fault and served stale numbers as current.
- **Ten server routes that built pages for the old frontend, and one that it pinged, are
  removed.** In the three days to Mon 12-14 they took about 65 calls, from a few browsers on
  old copies of the site and from the old frontend itself. No outside program called them.
- **The old data addresses stop updating at the second deploy and are deleted after the
  third.** The notice may stand for only days before the deletion; with requests down to 18
  and then 2 a day, that is the accepted cost.

## What you will hear, and where to look

Sentry mails you in three cases:

- **A new error**, the first time it happens, with the full detail and the release it
  happened in. A failed deploy, a failed GitHub workflow and a job newly found late each count
  as an error.
- **The failure check starts failing or stops answering,** which also covers the server
  being down. Sentry mails after two bad answers in a row, then again on recovery.
- **The weekly location job did not run** on a Monday, or failed. That job rebuilds the
  table of where teams are. It runs at GitHub, where the failure record cannot see it, so
  Sentry watches it directly.

One fault can send three mails: the error, the failure check failing, and the recovery.
Expect mail in the first days, as failures that exist now and nobody sees come to the
surface.

An agent can read all three from Sentry directly, with more detail than the mail carries:
the list of errors, the failure check's history and the location job's Monday runs. Nobody
has to forward a mail. Checked Mon 12-14 with the stored token: it has the rights to read
all three and to do the setup.

### Choice: who looks at Sentry

Sentry's mail is the only thing in this design that pushes news of a failure to a person.
The owner plans to ignore that mail. So without something else, a failure is recorded in
full and then nobody looks, which is the problem this work exists to end. The mail keeps
being sent under every option; it is free and it is the record of when Sentry noticed.

| Option | Who notices, and when | What it costs |
|---|---|---|
| 1. Every agent session on the mirror reads Sentry first | The next time anyone starts work on the mirror. In a busy week that is the same day. In a quiet month a failure can stand for weeks | Nothing. One instruction in the repository's agent file |
| 2. A scheduled agent reads Sentry every day | Within a day. It fixes what it can by the usual route (a pull request, then a deploy) and leaves a short report of what it found | One short agent run a day against the Claude plan, more on a day it has something to fix. Not measured |
| 3. Both | Within a day, and sooner when a session is already at work | As option 2 |

Under options 2 and 3 a visitor can still see a broken page for up to a day before an agent
looks. Nothing here wakes an agent within minutes.

**Recommended: option 3.** Option 1 alone repeats the present situation whenever nobody is
working on the mirror, and the events season is when failures matter most.

**Not known.** Whether a scheduled agent can be given the Sentry token, the Cloudflare
token and the Google sign-in it needs to deploy a fix. If it cannot deploy, it can still
read Sentry and open a pull request, and the fix waits for a session that can deploy. What a
daily run costs has not been measured.

**The free plan's limits.** The plan allows 5,000 errors a month and sells no more; past
that, Sentry drops new errors until the month ends. The design limits what each fault can
cost:

- A scheduled job that keeps failing costs one error, when it starts; its repeats go to
  Sentry's separate log allowance.
- A fault in an API route costs at most 10 errors a day per distinct fault per server
  process.
- A page fault costs one error per distinct fault per browser per day.
- The agent reads the month's use at every deploy and turns down the share of browsers that
  report if it is running high.

**What Sentry will not see.** Many ad blockers block Sentry, so page errors arrive from some
visitors, not all. One report is enough to show a broken page.

## How the mirror behaves when something fails

An **update** is one run of the pipeline that refreshes the data; a five-minute timer starts
one whenever the data provider (The Blue Alliance) has something new. What an update does
with a failure depends on the cause.

| What fails | What the update does | Are you told? |
|---|---|---|
| The mirror's own storage (Google's or Cloudflare's), after a few retries | Stops. It tries again whole at the next five-minute run. If it had already published the main files, the home page and the live copies of event files wait for that next run | Mail |
| An input the ratings are computed from | Stops. Carrying on would publish wrong numbers that look right | Mail |
| One page's data cannot be built | Carries on. That page keeps its last copy and is tried again at every update until it works | Mail |
| The data provider is down or too busy | Carries on, keeping what it had. Nothing is dropped because of an outage | No mail; a log line in Sentry |
| The data provider sends something unreadable | Carries on without that one match or ranking row | Mail |

## Degradations you are deciding to keep

A **degradation** is keeping on in a reduced way when something is missing. The rule this
work adds says each one is your decision. Approving the design decides these 16:

- **One page's bad data does not stop the rest** (the third row above).
- **Sentry being down never stops the mirror.** A report Sentry refuses is printed and
  dropped; the deploy or the job carries on.
- **The 14 the audit found stay.** Eight are things a visitor can meet: a saved copy shown
  when the fresh read fails; grey placeholder tiles when a team's icon cannot be read; a
  team's earlier icon when its new one is refused; the status line held for 30 seconds before
  a failed read is tried again; the status line on the two filtered tabs when the server
  fails; no visitor's place on the home page when it cannot be found; default settings when
  the browser blocks storage; and pages loaded from an earlier release still working for 7
  days. The other six are not visible as a fault: five inside the pipeline and the deploy
  tools, and a page reading a finished event through a second address.

The code holds these at about 25 places, since one degradation can sit at several. Sorting
those places may also turn up a degradation that is not one of the 16; that is the list that
could come back to you.

## What is retired

Deletions happen only after the last of the three deploys described under
[How it rolls out](#how-it-rolls-out).

| What | Why it can go | Looked at before deleting | Can it be undone? |
|---|---|---|---|
| The old frontend service in Google Cloud and its five images | It is the way back to the site as it was before pages read static files. It cannot be rebuilt from today's code | Its requests for the last week; the last was a crawler on Fri 12-11 | No |
| The old data addresses | The site's pages stopped using them on Fri 12-11. Requests to the newer one fell from about 2,000 a day to 106, 18 and then 2; the older one took 1 in a week | Their requests for the last week | Only by setting them up again from the code's history |
| The plain-name copies of data files in Google's storage | Only the old data addresses and the old frontend read them. Someone could still be fetching them straight from Google's bucket, which is public | No check of such readers is made; this deletion rests on the 7 days | For 7 days |
| Old copies of the icon files and of the build archive in Google's storage | Both move to Cloudflare's storage first; a lost icon file can be rebuilt | That the new copies are complete and in use | For 7 days |

**Kept, because they are used.** The old API address
(`api-statbotics.iterativerefinement.com`) took about 57,000 requests in the week to Mon
12-14. The redirect from the old site address still brings about 33 people a day. Both stay.

## Going back when a release is bad

Going back means reverting the bad change and deploying again. The earlier release is live
again in about six minutes, tests included; the tests always run, so a wrong revert is caught
before production. A visitor who already loaded the bad release can keep its page for up to
4 hours.

What makes this safe is the release rule: a release must always be able to live with what
the next release wrote. A change that breaks that is split across two releases.

Going back over the first of this work's deploys is the one awkward case: it takes the
failure check away, so Sentry mails that it is failing until that deploy goes out again.

## How new fallbacks are stopped

A rule alone did not work. The static-files rule already forbade one kind of fallback, and
the audit still found 32 hiding a defect.

- **Two tests** flag the common shapes: code that catches an error and carries on, a default
  for missing data, a setting read with a default. About 140 places match today. Each is
  sorted once: harmless, fixed, or a degradation that is kept. The kept ones go on the
  allowed-fallbacks list, whose size a test pins. Adding a fallback then means changing a
  number in a test, in plain view of a reviewer.
- **The fallback rule** tells agents what to do instead, and says a degradation is your
  decision, not theirs.
- **A review question** is added to every build's review. It is what catches the shapes the
  two tests cannot see.

## How it rolls out

Before the first deploy the agent puts right what is wrong in production today:

- The five scheduled jobs, whose settings have drifted and which were all found paused at one
  moment on Fri 12-11, are corrected and resumed.
- Two California teams that are missing from the NorCal and SoCal rankings are placed by
  their city, as events already are. The same then happens for any later team.
- Faults that the existing tests of the live site report are fixed.

Then three deploys, each a normal deploy:

1. **Seeing.** Errors go to Sentry, the failure record starts, and releases record their
   commit. A visitor sees only the footer's release and the notice on the API page.
2. **Failing,** once the failure record has seen every scheduled job run once. Updates stop
   on a storage failure instead of skipping quietly. The old frontend's code is removed.
   Pages show the status line instead of an empty list. The old data addresses stop updating.
3. **One address,** once the tests of the live site have passed inside both earlier deploys.
   Pages stop trying a second address when the first misses.

## Risks and unknowns

- **Sentry is new here.** Six facts about it come from its documentation and have not been
  tried, among them: that one command can set everything up, that Sentry still mails about
  the failure check once the month's errors are spent, and that the page collector can load
  late. The first deploy tests each with a deliberate error from every source.
- **Visitor numbers are unknown,** so nobody can say how fast page errors would use the
  5,000.
- **While the failure check is already failing, a dead server sends no new mail.** A job that
  newly turns late still does, as a new error. Some failures stand for a long time, so this
  window is real.

## Wording to approve

**What a visitor reads** is in the table under [What a visitor sees](#what-a-visitor-sees):
the status line where lists used to be empty, the line under a saved copy, and the footer's
release.

**The notice on the API page:**

> The addresses blobs-statbotics.popcornpenguins.com and
> blobs-statbotics.iterativerefinement.com are being retired. The files there will stop
> updating, and then both addresses will be removed. Use the API on this page instead.

The three below go into the project's instruction file, where every agent reads them.

**The fallback rule:**

> **When something expected is absent, find out why and fix the writer.** Do not make
> the reader cope: no catch that carries on, no default for data that should be there, no
> second address. A degradation, keeping on in a reduced way when something is missing,
> is the owner's decision, written in the design document. When a fix seems to need one,
> stop, and ask the owner with the facts; do not ship it meanwhile. Every degradation the
> code keeps is on the allowed-fallbacks list
> (`backend/tests/data/allowed_fallbacks.json`), whose size a test pins.

**The exception to the static-files rule:**

> **A page may send error reports to Sentry. It sends nothing else to any outside
> service.** The page collector (`frontend/src/api/errorReports.ts`) is the only code that
> does; it reads no data from Sentry, and before the page's content is drawn it does nothing
> but keep an error for later. A frontend test (`frontend/tests/guards.test.mjs`) keeps it
> the only one.

**The review question, for every build's review:**

> Does each change fix a cause or hide a symptom? For every new or changed catch,
> default, retry, skip or second address, name what is absent or failing, why, and where
> the failure stays visible: the status line, a failing check, the failure record or
> Sentry. A change that makes a symptom disappear without fixing why it happened is a
> finding.
