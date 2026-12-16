# Review 2 of the report on feedback round 3

Second and last round. Documents read: [the report](feedback-3-report.md),
[the details file](feedback-3-report-details.md) and
[the open-items page](open-items-for-the-owner.md). Only findings that would mislead the
reader or stop a decision are listed. Three findings.

## Lens 1: the set agrees with itself

- feedback-3-report.md:216 — "A season's starting EPA comes from the end values of the season before. The republish changed the 2008 end values by at most 0.39 and the 2019 end values by at most 0.30." — the passage reads as a bound on how far the eleven seasons' starting EPA is off, but the details file's republish table (feedback-3-report-details.md:147 and :153) shows a starting EPA change larger than the largest end change of the season before (2008: 0.89 against 2007's 0.59; 2026: 0.79 against 2025's 0.51), so the two figures do not bound it and the owner may decide on a false ceiling — say that the starting EPA change can exceed the previous season's largest end change, give the two observed cases, and state under "Not known" that 0.39 and 0.30 are not a bound (or explain why the starting change can be larger).
- feedback-3-report.md:6 — "The tenth was deliberately not done: the pipeline's bucket stays publicly readable" — in the table below, item 10 is the idle-instance check and the bucket is item 7, so "the tenth" points the reader at the wrong row; row 10 also ends "No evidence yet", which a reader may take as the item not done — write "One, item 7, was deliberately not done", and say in the same paragraph that item 10's check was run but its case never occurred.
- feedback-3-report.md:275 — "From round 3 it holds: each new server instance still stalls … and five untracked files" — the list reads as complete, but the open-items page's fault list holds further round 3 results that appear nowhere in the report or the details file: "Two API answers are left as they are" (open-items-for-the-owner.md:93, a plural query for 2021 answering 200 with an empty list, and the Upcoming route's default metric ordering nothing), which qualifies item 8's "done", and the pipeline's other R2 writes that do not retry a same-key refusal (open-items-for-the-owner.md:88), which qualifies the failed-ships table's "writes again" — add both to the list, and one clause on the two API answers in "The API errors".

Checked and consistent: the release id and its times; the 20 Sentry issues and their
grouping; the API figures (1,550, 1,605, 1,554, 51 and the route table's sum); the Sentry
volume figures (94%, 32%, 0.78%); the head-start counts against the details table; the
republish figures quoted in the third choice; the bucket's dates and request counts; the
stall figures; the bounds of the checks.

## Lens 2: nothing is assumed beyond the declared prerequisites

Lens 2: pass. Checked every term of the report against its "Names used throughout"
paragraph and its inline definitions; the labels left undefined ("the coordinator",
`store-silent`) do not stop a decision.

## Lens 3: the facts that matter, in prose

Lens 3: pass. Each of the four choices states what it is, what the live code does, the
options with what a visitor sees, a recommendation and what is not known; the one gap is the
starting EPA bound reported under Lens 1.

## Lens 4: each thing explained once

Lens 4: pass. The open-items page states the division of the documents; its "Settled" list
and the report's "Known and not fixed" are gists with links, apart from the omission reported
under Lens 1.

## House rules

Pass: times carry weekday, date and PT, with no "today" or "yesterday"; no time estimates or
priorities (durations given are measured); cross-references between Markdown files are links
and the targets and anchors checked exist; the text is impersonal.
