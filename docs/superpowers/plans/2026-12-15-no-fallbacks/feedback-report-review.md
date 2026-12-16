# Review of the feedback report

Reviewed: [the feedback report](feedback-report.md), with its companion
[the open-items page](open-items-for-the-owner.md), through the four lenses, as the owner
reading it after the day. Neither document was edited. Paths below are relative to this
folder. 27 findings: Lens 1 has 10, Lens 2 has 5, Lens 3 has 8, Lens 4 has 4.

What passed without a finding: every link and anchor in the report resolves; the releases,
pull request numbers, start times and ship endings agree between the two deploy tables; the
ten known faults in the report each match an entry of the open-items page; the report holds
no command list, no time estimate and no order of priority; clock times carry weekday and
date.

## Lens 1: the set agrees with itself

- feedback-report.md:40 — "Tonight's blob collection (Tue 12-15 20:30 PT) ... It was being watched when this was written; its result is not recorded here yet." — the status is out of date at hand-over: this run is the first test of the new grace and of the stall lines, and of whether the API froze again, and the report, the open-items page and the build record all lack its result — read the result and state it here (and in the row at line 56 and the sentence at line 112), or say when it was last looked at and what was seen.
- feedback-report.md:40, 56, 112 — "Tonight's", "tonight's" — a word that is wrong for a report read on a later day — write "the blob collection of Tue 12-15 20:30 PT" in all three places.
- feedback-report.md:80 — "at ten in-season events that time put qualification matches after playoff matches" — the number of events affected by the match order has four values: ten here, 39 as the sum of the table at lines 165-175, "about 40" at line 178, and 43 at line 302 — say what each counts in one sentence, or use one count throughout; the match-order review gives 43 with 2015: 4, 2017: 15 and 2018: 3, where the table gives 3, 13 and 2, so say whether the table's column counts a different thing.
- feedback-report.md:297 — "\"541 events of 2002 to 2013 reorder\": withdrawn; nothing in those seasons changes any team's order" — the table at lines 166-169 shows changes inside 2002 to 2013 (2006: one event and 3.08; 2007 and 2008 carried) — state the span that really has no change (the table says 2002 to 2005), or say what "order" means here that 2006 does not break.
- feedback-report.md:61 — "Live and verified: no team's EPA changed" — line 78 says "The 2025 republish failed a health check", and the open-items page (line 97) confirms a 2025 republish failed its health check on Tue 12-15, so the reader cannot tell whether the 2025 republish of 11:18 PT published its figures or which republish failed — say in the row that 2025's republish published and failed the match-order check, or name the separate republish that failed.
- feedback-report.md:34 — "Another session shipped its \"remaining features\" work" — the open-items page (lines 19 and 21) records both of that session's ships as `ship: failed`, and its line 24 says "Why each failed ship was nevertheless healthy is in the feedback report", but the report explains only feedback release 2 and the follow-up — add one sentence on each of pull requests 98 and 105, or narrow the open-items sentence to the two ships the report covers.
- feedback-report.md:242 — "### Deferred by the owner" under "## Decisions waiting for the owner" — the section's first line says these are "not open", which contradicts the heading it sits under; the open-items page gives them a section of their own — move it out to its own second-level section.
- feedback-report.md:201 — "with the four improvements (one wait per page load, not one per read)" — the "four costs" at lines 195-198 and the "four improvements" on the open-items page (lines 81-84) do not match one for one: no improvement answers "if the network then fails the visitor sees the status line, not the stored copy", and one improvement is "the bound written into the design document", which the report treats as part of confirming — name the four improvements here and say which cost stays.
- feedback-report.md:97 — "the error collector's library" — one thing under two names: the heading at line 95, the table at line 22 and line 98 onwards call it the page collector — use "page collector".
- feedback-report.md:27, 32 — "(10,350 files)" and "(10,477 files)" — the count of prepared files differs by 127 between two passes of the same check an hour apart with no reason given — add the reason (most likely pull request 105's republish) in a clause.

## Lens 2: nothing is assumed beyond the declared prerequisites

The report declares no prerequisite, so each term must be given on the page. The owner's own
vocabulary from the repository's instructions (tick, tenet, status line, failure check,
prepared files, page collector) was taken as known.

- feedback-report.md:89 — "a match leaves its event's frame" — "frame" is defined only on the open-items page (line 116) — add "(its dates widened by three days)" at first use.
- feedback-report.md:177 — "2021 is not in the source table." — "the source table" is never defined, and the reader cannot tell what the options do with 2021, though line 90 says the check passes "on every season from 2002 to 2026" — say what 2021 is here and whether a republish of every season includes it.
- feedback-report.md:22, 59 — "Pages read the trailing season's windows" — "trailing season" and "windows" are never defined — one sentence at the row of line 59: which season it is and what a window says about a file.
- feedback-report.md:21, 53, 56, 58 — "settled events", "the sweep", "the blob collection's grace", "the archive list" — labels from the work, used in the deploy table before the request table half-explains them, and "settled" and "the sweep" never explained — give each a clause at first use in the request table and shorten the deploy table's cell to the request names.
- feedback-report.md:25 — "its ship check passed; then the prepared-files check" — the prepared-files check is defined here but the ship check is not until line 258, and the table above it uses the codes `check-prepared` and `ship-check` for the two — define the ship check in the same sentence and say once which code is which.

## Lens 3: the facts that matter, in prose

- feedback-report.md:12 — "Production is healthy" — the Sentry reading behind it (Tue 12-15 18:32 PT) predates both pull request 105 and the follow-up, which are what production now runs, so the claim has no Sentry fact for the running build — read Sentry after the follow-up and give that reading, or limit the claim to what was checked after 19:22 PT.
- feedback-report.md:189 — "The follow-up was shipped with a bound because the alternative was a page that can hang; the bound is a degradation, and degradations are the owner's to decide." — the repository's firm rule is to stop and ask and not ship a degradation meanwhile; the report states the facts but does not say the rule was broken, and it is absent from "What did not go well in the work" — say so plainly there, and say whether the allowed-fallbacks list holds the site.
- feedback-report.md:180 — "**Options.** Republish the nine seasons ..." — the options carry no cost and nothing a visitor sees: the pause per republish is given only for 2025 (506 s), the memory fact (76%, line 139) is elsewhere, the effect on the Records boards is not stated, and nothing says what republishing 2008 but not 2009 does to the carried start ratings — add for each option the number of republishes, the pause, and what changes on a page; add what is not known.
- feedback-report.md:185 — "**Recommendation:** the nine seasons, oldest first, one tick between each." — a conclusion with no reason: nothing says why nine and not every season, when "one rule for the whole history" is offered as the merit of the other option — add the one fact that carries it.
- feedback-report.md:177 — "Team pages list matches by clock time, which differs from the rated order at about 40 events." — a fact that supports no option and no conclusion here — say what the owner should make of it (a visitor sees matches in an order other than the rated one) or move it to the open-items page's rule.
- feedback-report.md:219 — "### The pipeline's state files are publicly readable" — the decision cannot be made from the page: it does not say what the files hold, whether anything in them is sensitive, or since when they are public, and the finding appears nowhere in "What the work found in production" — add those three facts; "which has not been checked" is the one unknown and is stated.
- feedback-report.md:54-60 — "Live" (rows for query strings, the sweep, the nine page fallbacks, the proxy Worker's fields) — line 46 defines "verified" as seen working in production, and these rows are live only, with no word on why or what would verify them — add a clause to each, as the row at line 63 does ("not yet seen in production, as no run has lasted a minute since").
- feedback-report.md:313 — "the proxy Worker's export uses 8% to 17%, and would reach 40% to 85% if event-season traffic is five times December's" — a figure that points at the log allowance running out in the season, with no conclusion drawn and no entry among the faults or decisions, while "The log volume used was not read" (line 309) leaves the present state unknown — state what follows from it, or list it as a decision. Smaller, same kind: "32 worktrees removed (84%)" at line 280 does not say what 84% measures; "Real browsers are not exposed" at line 119 has no fact behind it.

## Lens 4: each thing explained once

The set has no document map. Each page's opening paragraph says what the other holds, which
serves for the decisions (owned by the report, linked from the open-items page: pass) but not
for the items below.

- feedback-report.md:256 — "The prepared-files check has no retry and no pacing ..." — within the report the same events are told two or three times: the failed prepared-files check at lines 25-29, 256-257 and 287-289; the ship check at lines 30-32 and 258; the R2 collision at lines 135-136 and 266; the 4% of API errors at lines 144-145 and 260; "tick late" at lines 137-138 and 157-158; the store wait at lines 122-128 and 187-205 — tell each once where it belongs and link from the other places; "Other findings" (lines 130-145) can become links into "Known faults not fixed" and the decisions.
- feedback-report.md:19 and open-items-for-the-owner.md:13 — the deploy table — two tables give the same releases, start times and ship endings, three rows here and eight there, with no owner named — keep the table of all eight in one page (the report, which the open-items page already calls the "deploy by deploy" account) and leave a sentence and a link in the other.
- feedback-report.md:246 and open-items-for-the-owner.md:57 — the three deferred server changes — the same list in full in both pages — keep it in one and link.
- open-items-for-the-owner.md:27, 107, 129 — "Season statistics after the republish", "The match order rule", "What the API latency lines measure" — three explanations of finished work live on the page titled "what is still open", and the report links to them for its own figures and rule; the report's "Where things are" (line 319) has to list them as contents of the open-items page — name an owner for each: either move them into the report (or a `feedback-report-details.md`), or rename and describe the open-items page so that a reader expects them there.
