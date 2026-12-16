# Review 2 of the feedback report

Reviewed: [the feedback report](feedback-report.md) against its companion,
[the open-items page](open-items-for-the-owner.md), as they stood after the first review's
findings were applied. The reader: the owner of the statbotics mirror, who asked for a report
of what was done and wants no more than is needed. The placeholder at line 53 (the blob
collection of Tue 12-15 20:30 PT) is intended and is not a finding.

Checked and found sound: every link and anchor in both pages resolves; the weekdays match
their dates; the 39 events equal the sum of the republish table; 76% equals 6,250 of 8,192 MB;
the eight deploys, the five decisions, the Sentry figures and the log-allowance figures agree
between the two pages.

15 findings: Lens 1 five, Lens 2 four, Lens 3 five, Lens 4 one.

## Lens 1: the set agrees with itself

- feedback-report.md:207-218 — "(a) The nine seasons with a real change ... so each season's carried starting values come from an already corrected predecessor" and "every season stays consistent with the one before it" — option (a) leaves out 2009 to 2016 and 2020 to 2023, so 2017 starts from an uncorrected 2016 and 2009 from values that no longer match the republished 2008; the recommendation's stated merit does not hold for the option recommended, and "a real change" has no stated threshold (2026 at 0.24 is in, 2015 with three reordered events is out) — either state the threshold and say what the skipped seasons leave inconsistent (the table suggests 0.10 or less), or make (a) every season from 2006.
- feedback-report.md:195-196 — "2026 needs no republish for correctness; its largest change would be 0.24" — option (a), the recommendation, lists 2026 among the seasons "with a real change" — say once whether 2026 is in and why.
- feedback-report.md:74 — "Live; not yet seen, as no run has lasted a minute since" — line 39-41 says remaining features 2 (Tue 12-15 18:34 PT, after feedback release 2 carried the progress lines) ran a republish, and line 198 says a republish takes about eight minutes; the build record's "no run over a minute" was read at Tue 12-15 18:05 PT, before it — say whether that republish sent progress lines, or date the statement.
- feedback-report.md:330-332 — "A third run passed before the ship started; the ship then failed on the same check" — the open-items page (lines 35-38) gives the passes as Tue 12-15 17:05 and 17:53 PT and five failures between 17:48 and 18:00 PT, while the deploy table starts the ship at 17:50 PT, so the pass "before the ship started" has no time that fits — give the times of the failed run, the merge and the passing run, in one page, and make the other agree.
- feedback-report.md:230, 276, 283 and open-items-for-the-owner.md:17 — "**Today.**", "no visitor meets any of them today", "nothing today", "what happens today" — "today" in a report read later leaves the reader to guess the day — write "as shipped" or the date (Tue 12-15).

## Lens 2: nothing is assumed beyond the declared prerequisites

The owner's standing vocabulary from the repository's instructions (tick, tenet, status line,
failure check, prepared files, page collector, allowed-fallbacks list) was taken as known, as
in the first review.

- feedback-report.md:27 — "Remaining features 1 (the other session)" — "the other session" is used in the deploy table and at lines 28-29 before anything says there were two sessions (line 50), and nothing says what the other session was doing — one sentence above the table: a second session was building the remaining features on the same day, and its deploys are in the table because they share production.
- feedback-report.md:23-24 — "First (seeing)", "Second (failing)" — build labels that mean something only to whoever did the work — name each by what it shipped, as the fourth column already does, or drop the words in brackets.
- feedback-report.md:193 — "The rule author's table has no row for 2021" — "the rule author" is never introduced, and the sentence leaves 2021 unexplained inside the facts — move it under "Not known" as "what the rule changes in 2021 was not computed", with the reason if there is one.
- feedback-report.md:69, 76 — "both archives compared, 7 builds", "every stall-timed line matches a real stall" — "both archives" and "stall-timed" are not given on the page — say which two archives, and write "every line that reports a stall".

## Lens 3: the facts that matter, in prose

- feedback-report.md:262-272 — "Whether anything in them is sensitive, and since when they have been public, were not established" and "if nothing outside the pipeline reads it, which has not been checked" — the decision cannot be made from the page, and the three missing facts are ones an agent can establish without the owner — establish them (what the files contain, whether anything outside the pipeline reads them, since when they are public), then give a recommendation; as written the section hands the owner the investigation.
- feedback-report.md:250-260 — "Add the player to the tenet's exceptions ...; show the player only when the visitor asks for it ...; or leave the wording and the page disagreeing" — the section does not say what a visitor's browser sends to the three hosts (cookies, an address) or how many match pages carry a player, which is what the choice turns on — add the one fact, or say it was not measured.
- feedback-report.md:245-246 — "**Change the bound**: one setting" — no value is offered and line 237 says no measurement backs 2 s, so the option gives the owner nothing to choose between — name the measurement that would set the value, or fold the option into "confirm" as "the value can be revisited after a measurement on a slow device".
- feedback-report.md:23-30 — the "Pull request, release" column — eight twelve-character release identifiers, of which only `390d328c5146` is used again (line 46) — keep the pull request numbers, move the other seven identifiers to the build record.
- feedback-report.md:314-315 — "**A republish whose failed health check** shows in Sentry and in the job's record, not on `/info`" — the sentence is broken and does not say what is wrong — "A republish that fails a health check shows in Sentry and in the job's record, but not on `/info`", as the open-items page has it (line 71).

## Lens 4: each thing explained once

The set has no document map; each page's opening paragraph says what the other holds, and
that serves. The deploy table, the season figures, the decisions and the deferred list are in
the report only, and the match order rule and the latency lines' limits are in the open-items
page only, each with a gist and a link in the other: pass.

- feedback-report.md:241-244 and open-items-for-the-owner.md:55-59 — the four improvements to the store wait — listed in full in both pages, in a different order, once as part of an option the owner has not chosen and once as "faults found that are not fixed" (also feedback-report.md:318), so the reader cannot tell whether they are owed whatever is decided — keep the list in the report's decision and leave one line with a link on the open-items page, saying they follow only if the bound is confirmed.
