# Review 7 of the no-fallbacks design (the main document)

Reviewed Mon 2026-12-14 (Pacific) with the four lenses, as the owner who reads only
[the main document](2026-12-11-no-fallbacks-design.md). The main document's figures and
claims were checked against
[the requirements file](2026-12-11-no-fallbacks-design-requirements.md) and
[the details file](2026-12-11-no-fallbacks-design-details.md). No other review was read.

In the findings, "main" is `2026-12-11-no-fallbacks-design.md`, "requirements" is
`2026-12-11-no-fallbacks-design-requirements.md` and "details" is
`2026-12-11-no-fallbacks-design-details.md`.

## Lens 1: the set agrees with itself

Checked: 61, 32, 43, 14 and 3 items; 5,000 errors, 8,640, 5 reports, once a day; five
minutes and two bad answers; about 140 and about 25; 57,455, about 33, about 2,000 to 2,
1 request; five images; 7 days; 6 min 15 s; 4 hours; the three deploys and their order; the
four quoted wordings (all four match the requirements file word for word); the two page
messages; the API notice.

- main:48 — "Three things would come back to you, each only if a check goes the wrong way" — the requirements file's list of three (requirements:806-812) has a different third item (a setting Sentry or Cloudflare allows only in its dashboard), requirements:349-351 adds a fourth (the owner decides whether to wait if the blob Worker's requests have risen), and main:197 itself adds "Anything that fails comes back to you", so the owner is promised three interruptions and the set holds at least five — list every case that returns to the owner in this one place, with the right count, and make the requirements file's list the same.
- main:92 — "Sentry will surface failures that exist now and nobody sees, such as the two unplaced California teams." — requirements:664-666 says that while a team is unplaced "the seeing ship cannot pass its checks" and the tables are remade before that deploy, so the two teams are settled before Sentry receives anything and cannot be an example of first-day mail — use an example that survives to the first deploy, or drop the example.
- main:122 — "In every case you are told, and the detail is in Sentry." — for the table's fourth row (the data provider is down) the requirements file records a note, which is always a Sentry log line and never counts toward the failure check (requirements:569, 181-182, 438), so no mail is sent for an outage — say that an outage is logged in Sentry without mail, and that the other three rows mail.
- main:201 — "Three deletions cannot be undone." — the table at main:129-134 shows one row answered "No" and one answered "Only by setting them up again from the code's history"; the three are the requirements file's steps 5, 6 and 8 (service, images, blob addresses; requirements:330), which the main table folds into two rows — say "two rows of the table" or name the three, so the count matches what the reader just read.
- main:197 — "that its page reporter can load late" — the same thing is "the page collector" at main:72 and main:219 — use "page collector".
- main:83 — "Sentry mails you in four cases" — requirements:504-505 sets mail "on a new issue and on either monitor", so the fourth case (main:90, "A deploy or a GitHub workflow failed") mails only when the failure is a new issue; a deploy that fails the same way a second time sends no mail — either state the fourth case as part of the first, or change the requirement so every failed deploy mails.
- main:18 — "One nightly job was killed three nights running" — details:315 says "nightly blob collection killed every night" and neither details file gives "three nights" — use the figure the audit gives and make both places agree.
- main:104 — "the paid plan at $26 a month is not needed" — the price appears in neither details file (requirements:428-430 and details:477 list the free plan's allowances only), so it cannot be checked — add the price and its source to the requirements file's F13 paragraph, or drop it here.
- main:187 — "Three of the 61 stay as they are" — with main:27 ("43 of the 61 items are fixed or removed") and main:189 ("Fourteen more") the reader adds 43 + 3 + 14 = 60; the sixty-first is the item fixed before this work (requirements:41-45, details:373-375) — add "one was fixed before this work".
- main:177 — "Nothing behaves differently for a visitor yet." — the footer's release code and the API page's notice (main:69-70) both arrive with this first deploy (requirements:765-766) — say "nothing changes in how pages load their data; the footer and the API notice appear".
- main:120 — "is down or sends something unreadable | Carries on, keeping what it had." — for an unreadable answer the requirements file does drop things: "an unparseable match is not counted … an unidentifiable ranking row is dropped from the ranks" and it is a failure (requirements:574-577) — split the row's sentence: an outage keeps what it had; an unreadable answer leaves that one item out and is reported as a failure.

## Lens 2: nothing is assumed beyond the declared prerequisites

The main document has no prerequisite. Checked every term at first use: fallback, the
mirror, Sentry, status line, page collector, degradation and allowed-fallbacks list (both
defined inside the quoted rule) pass.

- main:52 — "The data provider's key written in the source code" — "the data provider" is used here and at main:120 is first given as "The data provider (The Blue Alliance)" — put the name in brackets at main:52.
- main:54 — "Two California teams still cannot be placed in NorCal or SoCal after the location data is remade." — "placed", "location data", "remade" and, at main:89, "The weekly location job" are never explained: the page does not say that the mirror ranks California teams within two halves from a table a weekly job rebuilds, or that a check for it fails in production today — add one sentence at main:54 saying what the table is, that two teams are missing from it today, and that this fails a check.
- main:127 — "only after the last of the three deploys" — the three deploys are introduced at main:174 — add "(see [How it rolls out](#how-it-rolls-out))" or move the rollout section above "What is retired".
- main:228 — "the status line, a failing check, the failure record or Sentry" — "the failure record" is a term of the requirements file; the main document calls it only "a record of when each scheduled job last finished" (main:25) and never names it, yet the owner is asked to approve wording that uses it — name it at main:25 ("the failure record").
- main:73 — "the page-load measurements must show the time to content unchanged" — which measurements is not said (requirements:459-460: the earlier page-load work's harness, which times navigation to content drawn) — add that clause.
- main:104 — "The plan has one monitor of each kind" — the kinds are not named; the reader cannot tell that the second kind is what watches the weekly location job at main:89, or why that job needs it — say "one monitor that calls an address and one that waits for a job to report in; the second watches the weekly location job, which runs at GitHub where the mirror's record cannot see it".
- main:50 — "turns out not to cover a new bucket" — the new bucket is first described at main:141 ("a private bucket") — say "the new private bucket in Cloudflare's storage" here.

## Lens 3: the facts that matter, in prose

What this reader does not need: nothing of weight. The page holds one command
(main:43), which is the owner's own step, and the file paths at main:215, 220 and 222 sit
inside wording the owner is asked to approve. No list of steps or commands was found.

What is misleading, unsupported or missing:

- main:38 — "That includes the deletions under What is retired and the wording under Wording to approve." — the page asks for approval of three more wordings it does not list here: the API notice (main:76, "needs words. Proposed:"), and the two visitor messages at main:65-66 — add them to this sentence, or move the API notice's words into "Wording to approve".
- main:54 — "You choose between placing them by hand (recommended, so they rank like every other team) and listing them in neither half." — the requirements file says the tables were already remade on Mon 12-14 and "both stay unplaced until the builder gains TBA's postal code" (requirements:661-662), and that the first deploy cannot pass its checks while a team is unplaced (requirements:664-666); so this choice is likely, it blocks the first deploy, and it is given as one bullet — give it its own short section: what a California half is, the two teams, what each option shows a visitor, the recommendation, what is not known (whether the provider's postal code will place them), and whether the owner may answer now with the approval.
- main:72 — "Page speed is protected." — the section says what the page collector costs in speed and nothing about what a report tells Sentry of a visitor, which the owner needs before approving an exception to their own rule on pages; the facts exist (requirements:463, 828-830: no cookie, no identifier, Sentry sees the network address and is set not to store it), as does the fact that the new failure check and `/info` are public and carry only source, kind, subject and times (requirements:413-415) — add two sentences under "What a visitor sees" or a short "Privacy and what is public" paragraph.
- main:168 — "says that keeping on in a reduced way is your decision, not theirs" — the design itself adds degradations the owner is thereby deciding, and the page shows only one of them (main:119, one page's data); missing is that a report Sentry refuses is printed and never stops a deploy or a job (requirements:447-449, "a designed degradation, on the allowed-fallbacks list") — add one sentence listing the degradations this design keeps by the owner's approval.
- main:160 — "The mirror already had a rule against one kind of fallback, and the audit still found 32." — the 32 are every fallback that hides a defect, of all kinds (requirements:685-687), not 32 breaches of that rule, so the fact does not carry "a rule alone did not work" as written — say "and the audit still found 32 fallbacks hiding a defect, most of kinds the rule did not name".
- main:147 — "It takes about 6 min 15 s, tests included" — the figure is time until the earlier release is live, built from two measured parts and one estimated minute, and the checks then run for about 4 min 30 s more (requirements:242-246) — say "live again in about 6 min 15 s (measured deploys plus an estimated minute for the revert); the checks finish a few minutes later".
- main:165 — "a short list, about 25 entries" — the figure is "an estimate from a sample" (requirements:694-695) and reads as a count — say "estimated at about 25".
- main:102 — "costs one error, not 8,640" — the figure has no statement of what it measures — add "(one per five-minute run for 30 days)".

## Lens 4: each thing explained once

- main:3 — "This is the whole design at the level needed to approve it." — the set has no document map saying what each file explains and what to read first; with one main document nothing is explained in two main documents, so the only effect is that the requirements file and the details file do not say which of them owns a table both carry (the list of what returns to the owner, the Sentry allowances) — add to main:4-6 one clause each for what the requirements file and the details file own.

Checked inside the main document: the first-days noise (main:92, main:200), the kept old
addresses (main:136-139, main:188) and the irreversible deletions (main:126-134,
main:201) are each restated in one sentence, within the lens's allowance.
