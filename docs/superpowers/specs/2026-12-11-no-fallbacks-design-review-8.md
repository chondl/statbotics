# Review 8: the no-fallbacks design, read as its one reader

Reviewed Mon 2026-12-14 (Pacific). The document reviewed is
[the design](2026-12-11-no-fallbacks-design.md), checked against
[the requirements](2026-12-11-no-fallbacks-design-requirements.md) and
[the details](2026-12-11-no-fallbacks-design-details.md). Nothing was edited. "The design"
below always means the short document, "requirements" and "details" the two longer files.

## 1. Too little

### Engineering manager

- **1.1 What happens after a mail arrives is not said.** The design says "Sentry mails you in
  three cases" and "an agent can read everything in Sentry", and stops. Neither longer file
  names who acts on a mail, who marks an error as dealt with in Sentry, or whether anything
  reminds the owner of a failure left standing. Requirements F13.10 only sets up "mail to the
  owner on a new issue and on either monitor". Fix: one sentence stating the standing duty
  this work creates (the owner receives the mail and starts an agent), and that a failure
  left alone mails once and then stays silent.
- **1.2 One standing failure can hide later ones (an inference from the two files, not stated
  in them).** Requirements: "after two failed calls in a row Sentry mails the owner, and again
  when the check recovers", and work that never ran is seen only through that check ("a
  killed cycle ... and a stalled instance all show as late, though no code caught
  anything"). Some failures stand for a long time: "A season whose sweep failed stays failing
  until that season next reprocesses successfully"; a `render-failed` failure stays "until
  that file builds". While the check is already failing, a job that newly turns late sends no
  mail. Fix: the design must say whether this is accepted or closed, since "Notices work that
  never ran" is one of its six promises.
- **1.3 One failure can produce three mails.** A new failure is a Sentry error (mail on a new
  issue), turns the check to 503 (mail from the uptime monitor) and mails again on recovery.
  The design's "Sentry mails you in three cases" reads as one mail per event. Fix: say so in
  the paragraph that begins "Expect mail in the first days".
- **1.4 Production changes before the first deploy are missing.** The design's rollout begins
  at "Three deploys". Requirements, change-over step 1: "the location tables are remade
  (F11.1); `make schedule`, then `make resume-cron`; the ship check and check-prepared run
  read-only and what they report is fixed (F11.4) ... the steps for Sentry and the private
  bucket; the one copy of the build archive". Details F11.2 to F11.4 context: the five
  scheduled jobs "have drifted from what the rig creates" and "all five were paused at one
  moment on Fri 12-11". Fix: one sentence that the five scheduled jobs are corrected and
  resumed, and existing check failures fixed, before the first deploy.
- **1.5 The gates between deploys are missing.** Requirements: the failing ship goes "once the
  record has seen one run of each scheduled source" (daily jobs, so at least a day); the
  one-address ship "once check-prepared has passed inside both ships before it"; one removal
  waits until "Fri 12-18 20:01 PT" (F3.3). The design says only "in this order". Fix: state
  each gate in the rollout list. No durations are needed, only what each deploy waits for.
- **1.6 Going back over the first deploy has its own cost.** Details, state table: "Going back
  over the seeing ship removes the failure check's route, so Sentry's uptime monitor fails and
  mails until the seeing ship is shipped again", and going back to code before it over a
  snapshot change "stalls the current season until `make reprocess-curr-year`". The design's
  "Going back when a release is bad" presents every rollback as ordinary. Fix: one sentence.
- **1.7 Sorting the 140 places may send more decisions back.** The design names 16 kept
  behaviours (14 plus two) but says the kept list is "estimated at about 25 entries". Details:
  "the expected split is about ... 7 designed degradations in Python, and about ... 15
  designed degradations in the frontend: estimates from that sample". The rule to be approved
  says a degradation "is the owner's decision ... stop, and ask the owner". The design does
  not say what the build does when sorting finds a deliberate behaviour that is not among the
  14. Fix: state it (the agent asks, or approval covers them); if the agent asks, add it to
  the list of things that come back.
- **1.8 Nobody is named to watch the 5,000.** The design: "Reporting starts with every browser
  and is turned down if a month shows the need." Requirements say the same in the passive:
  "is lowered if a month's use shows the need". Fix: say who notices and who lowers it.

### Tech lead

- **1.9 The failure record becomes something a run depends on.** Requirements: "A run whose
  record write fails fails, and its source turns late." Details: a writer that loses a race
  five times, "its run fails". The design says "Sentry being down never stops the mirror" and
  is silent on the record, which lives in a new bucket. A tech lead would want to accept or
  veto this. Fix: one sentence with its reason.
- **1.10 The public API changes from stale answers to errors.** Requirements F1.7: "a failed
  read of the table index ... fails the read; a season the table index says has tables, with
  no file matching, is an error, not 'no rows'." Details: "M18 DuckDB keeps old tables when
  its index cannot be read | Fixed: the read fails". The design's failure table speaks only
  of updates stopping. The API is the part with outside callers (57,455 requests in a week).
  Fix: add a row or sentence: an API call can now answer an error where it answered from
  older tables.
- **1.11 Server routes are removed without a check of who calls them.** Details: "Ten page
  routes and the site router's root [C10] | go (U8) | read by the old frontend and by `make
  smoke` ..." and "The ping route [C9] | goes". The design's "What is retired" lists only the
  service, the two data addresses and stored copies, and promises a check before each
  deletion. No traffic figure for these routes is in either longer file, although the same
  server takes outside traffic. Fix: list them under "What is retired" with the evidence that
  no outside program calls them, or add that check.
- **1.12 The icon files end as one copy with no versioning.** Requirements F3.5: "a lost file
  can be rebuilt by the icon update or a season's reprocess, so one copy without versioning is
  enough." The design's row says only "Both move to Cloudflare's storage first" and "For 7
  days". Fix: add the trade-off in a clause.
- **1.13 The first deploy changes behaviour, not only visibility.** See 3.7.

### UI designer

- **1.14 The footer's words and place are given nowhere.** The design: "The footer shows the
  release, as a short code". Details give only "the footer shows 12 characters". No label,
  no position, no link. Fix: give the exact footer text as it will appear.
- **1.15 Where the two messages and the notice appear, and for how long, is not said.** The
  design gives the words of the stale-copy line and the API notice but not their position on
  the page, their styling relative to the status line, or when the API notice is removed.
  Requirements say only "one line" (F10.1) and "in the API page's list of changes" (F3.7).
  Fix: one clause each.
- **1.16 The stale-copy line's date format is a design choice left unflagged.** "Showing a
  copy from Fri 12-11 19:41." is a 24-hour clock with month-day order and no year, shown to
  the public. Requirements F10.1 fix these exact words. Fix: say it is deliberate, or let the
  owner choose.
- **1.17 "This page's data" inside a search box or chart.** The design reuses "Could not load
  this page's data" for Search, Compare and charts (requirements F6.1), which are parts of a
  page. The design does not show where the line sits in each. Fix: say where, or confirm the
  wording reads correctly there.

### Product manager

- **1.18 Outside readers of the old data addresses get stale files and an unstated notice
  period.** Requirements F3.7: "the blob addresses stop updating with the failing ship and are
  removed after the one-address ship". F3.8 fears "stale files that look current". The gates
  (1.5) allow removal within days of the notice going up. The design gives the notice's words
  but not how long it stands before removal, nor that the files go stale at the second deploy.
  Fix: state both in "What is retired".
- **1.19 The 14 kept behaviours are approved unseen.** The design: "The 14 deliberate
  behaviours the audit found stay, for example showing a saved copy when a visitor is
  offline." Details list them in 14 short rows; about half are visible to a visitor (D1, D3
  "placeholder tiles", D4, D9, D10 "no visitor place on the home page", D11, D12). Fix: name
  the visitor-facing ones in one line each; the rest in one sentence.
- **1.20 Future unplaced California teams.** Requirements F11.1: "a team neither places fails
  the builder, naming it", and the builder runs in the weekly workflow. The design settles
  teams 12476 and 7335 only. Fix: say whether approval covers placing any later team by hand,
  and who does it.

## 2. Too much

- **2.1** "about 6 min 15 s: measured times for the tests and the deploy, plus an estimated
  minute for the revert". Shorten to "about six minutes, mostly measured".
- **2.2** "and at most 5 reports per page load". Cut; it supports no decision.
- **2.3** "One monitor covers every scheduled job on the server, because it asks the mirror's
  own record. So the paid plan, which sells a monitor per job, is not needed." This repeats
  the second mail case above it. Shorten to one clause there.
- **2.4** "Sentry has one monitor that calls an address" and "Sentry has one monitor that waits
  for a job to report in, and it watches this one". Mechanism; shorten to "the free plan has
  one of each kind of monitor" once.
- **2.5** "What is not fixed" repeats "43 of the 61" (already in "What this work does"), the
  kept API address and redirect (already under "Kept, because they are used") and the 14
  behaviours (already under "What you are deciding to keep"). Cut the section to the two
  items found nowhere else: the bad time zone and the permanent old link.
- **2.6** Under "Risks and unknowns", "The first deploy will be noisy" repeats "Expect mail in
  the first days", and the last bullet repeats the "Can it be undone?" column. Cut both.
- **2.7** "57,455 requests in the week to Mon 12-14, almost all from one outside program and
  some from another team's server". Shorten to "about 57,000 requests a week".
- **2.8** "**Storage moves toward Cloudflare.**" sits under "What is retired" and retires
  nothing. Shorten to one sentence and move it beside the private bucket's first mention.

The one `make` command, the token's name and the file paths inside the quoted wording are
needed: the first is the owner's only step, the others are the exact words being approved.

## 3. Wrong or misleading

- **3.1** Design: "This is the one request a page makes that is not for a static file".
  Requirements: the tenet's "two named exceptions are the filtered Noteworthy tab and the
  filtered Upcoming Matches tab", which call the mirror's server. It is the third exception,
  and the first to a third party. Fix the sentence.
- **3.2** Design: "A failure that keeps happening costs one error, when it starts."
  Requirements F13.2: "An error outside any run (a public API route that fails on every call)
  has no record to consult, so the server sends at most 10 Sentry errors a day for each
  distinct error from each process". With two instances that is up to 600 a month for one
  API bug, and page errors cost one per browser per day. Fix: limit the claim to scheduled
  work and give the other two rates.
- **3.3** Design: "Every page holds at the last good update until storage answers" and
  "Nothing half-finished is published." Requirements F1.1: "before the index, nothing of the
  cycle is published; after it, what the index names stays published and the follow-on files
  not yet written wait for the next cycle." Follow-on files are the home files, the live
  copies and the icon files, so a stop after the index leaves the home page behind the rest.
  Fix: say so.
- **3.4** Design: "Two tests flag every place where code catches an error and carries on,
  defaults missing data, or reads a setting with a default." Details list ten "Shapes no text
  rule can see" (among them "a plain branch (`if team_obj is None: continue`), `.get(key,
  default)`") and put 46 frontend defaults and most of `backend/scripts` out of scope. Fix:
  "flag the common shapes; the review question covers the rest".
- **3.5** Design: "The 14 deliberate behaviours ... Each is visible when it happens." Details
  give no visible sign for D6 ("A cache is an optimisation"), D10 ("A nicety of one page") or
  D11 ("Private browsing; only follows and settings"). Fix: drop the sentence or limit it.
- **3.6** Design: "Each deletion is done only after a check shows nothing still uses it" and,
  of the plain-name copies, "Only those two addresses and the old frontend read them".
  Requirements F3.8: "their only remaining reader would be someone asking Google's bucket
  directly", a publicly readable bucket, and decommissioning step 9 has no reader check. The
  details record that an earlier claim about these readers was "unsupported" and removed.
  Fix: say this deletion has no check and rests on the 7-day recovery.
- **3.7** Design: "**Seeing.** Errors go to Sentry, the failure record starts, and releases
  record their commit." Requirements, change-over step 2: the seeing ship "carries F2, F4
  (F4.6 included), F5 except F5.6's backend parts ... F11.2, F12, F13". That includes how the
  data provider's answers are handled, scheduled calls answering errors, a refused snapshot
  starting a full cycle, and a server that refuses to start or roll without a setting. Fix:
  say the first deploy also changes these, with no change for a visitor.
- **3.8** Design: "Requests to the newer one fell from about 2,000 a day to 2 a day by Mon
  12-14". Requirements: "106, 18 and 2 on the three days to Mon 12-14 14:35 PT". The 2 is a
  part-day count. Fix: "to 18, then 2 by mid-afternoon".
- **3.9** Design: the public check "shows only which job failed, what kind of failure, and
  when". Requirements: "They carry only source, kind, subject and times", the subject being a
  file path, event key or season. Fix: add "and which file, event or season".
- **3.10** Design: "the audit still found 32 hiding a defect, most of kinds that rule did not
  name." Requirements say only "the tenet already forbade a page's fallback to the server,
  and the audit still found 32". "Most" is not supported by either file. Fix: cut the clause
  or cite the audit.
- **3.11** Design: "Sentry mails you in three cases". See 1.3 and 1.6: one failure can mail
  three times, and going back over the first deploy mails until it is deployed again.

## 4. The owner's to-do list

- **4.1 The two stated items are truly the owner's.** Only the owner can approve, open the
  Sentry account and write to the Keychain. The single `make` command is honest and
  explained; it cannot be removed while the Keychain is the secret store.
- **4.2 Hidden: the token does not reach the agent until a new shell is entered.** The
  design's "That is all" omits that the agent's environment takes secrets only at shell
  start, so the owner starts or re-enters the build session after the command. Fix: add the
  clause to item 2.
- **4.3 Hidden: which token, with what rights.** "make one token" (requirements: "one token
  for it") does not say which kind of Sentry token or what it must be allowed to do, yet it
  must create projects, monitors and mail rules. A wrong choice returns as the third
  conditional item. Fix: name the kind and the rights in item 2.
- **4.4 Hidden: the owner's own instruction files.** Requirements: "the lens and brief line
  (G5) belong in the owner's own instruction files too." The design says the four texts "go
  into the project's instruction file" and never mentions this. Fix: say who does it, or
  drop it from the requirements.
- **4.5 Hidden: the follow-through of a new data-provider key.** "You issue a new key" is not
  the end: requirements F11.1 say the GitHub Actions secret holds "the server's key, which
  then has two homes", and the new key must reach the agent through the Keychain, a second
  command. Fix: state the whole of that conditional step.
- **4.6 Hidden: a sixth thing that can come back.** Details F11.4: "only one whose fix needs
  the owner is added to the requirements file's 'Not fixed by this work and why'." A condition
  found by the checks before the first deploy can need the owner. With 1.7 that makes seven.
- **4.7 Hidden: standing duties.** "a person corrects it in a table" (the bad time zone) and
  acting on mail (1.1) are continuing work with no named person. Fix: name them as the
  owner's, done through an agent, outside the two-item list but on the page.
- **4.8 Two conditionals could be settled before approval.** Comparing the data-provider key
  in the source with the server's is read-only (requirements F5.5: "without printing
  either") and needs nothing from the owner; so is trying the table builder with the postal
  code for the two California teams. Each done now removes a conditional from the page.
- **4.9 Two conditionals are open-ended.** "Sentry or Cloudflare allows some setting only in
  its dashboard" and "Something Sentry is believed to do turns out not to work" cover about
  nine separate beliefs (requirements, "Beliefs, from documentation and not yet seen here").
  They are honestly conditional but not small; the design should say the count.

## 5. Unclear

- **5.1 "rule" names five things:** "The rule is by cause", "your rule that pages read only
  static files", "The rule this work adds", "One rule makes this safe" (releases) and "One
  rule tells agents". Fix: name each once and keep the name.
- **5.2 "check" names four things:** the address Sentry calls ("The check that Sentry calls"),
  a data check ("a data check fails in production"), the checks after a deploy ("The checks
  finish a few minutes later") and the check before a deletion. Fix: distinct names.
- **5.3 One thing, several names:** "two old addresses for reading data files", "the two old
  data addresses", "`blobs-statbotics…` under both domains"; and "the failure record", "the
  mirror's own record", "it" behind "an address". Fix: one name each.
- **5.4 "update", "five-minute run" and "scheduled job"** are used for the pipeline's work
  without saying how they relate ("Stops the update ... tries again at the next five-minute
  run"; "A job broken at every five-minute run"). Fix: define "update" once.
- **5.5 "the deploy archive"** appears once, undefined, in "What is retired". The longer files
  call it the build archive and explain it. Fix: six words of definition.
- **5.6 "A page may send error reports to Sentry, and nothing else."** Read alone in the
  instruction file, "and nothing else" can be taken to cancel the two existing exceptions.
  Fix: "and to no other outside service".
- **5.7 "deliberate behaviours", "behaviours kept on purpose", "degradation" and "keeping on
  in a reduced way"** are one concept under four names, and the quoted rule adds "the
  allowed-fallbacks list" where the body says "a short list". Fix: one term, defined at its
  first use, the same as in the rule's wording.

## Verdict

- **Would this reader have what they need to approve?** Nearly, not yet: the shape and length
  are right, but the to-do list understates what returns to the owner, and several losses to
  outside users and several overstated promises are only in the longer files.
- **The three most important fixes:** make the owner's list complete and honest (4.2 to 4.7,
  1.1, 1.7); state what outside users and the API lose (1.10, 1.11, 1.18, 3.3); correct the
  overstated claims about cost, coverage and visibility (3.2, 3.4, 3.5, 3.6, 3.7) and settle
  whether a standing failure hides later ones (1.2).
- **Could not check:** the audit itself (the "three nights" figure and the 61 and 32); the
  code; whether any outside program calls the server routes to be removed; Sentry's real
  behaviour, including which token kind can do the setup and whether a new account's trial
  period hides free-plan limits at first.
