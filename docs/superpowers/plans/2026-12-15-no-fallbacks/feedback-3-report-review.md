# Review of the report on feedback round 3

Reviewed as the owner, who was not present for the work: [the report](feedback-3-report.md)
(main), [the details file](feedback-3-report-details.md) and
[the open-items page](open-items-for-the-owner.md), by the four lenses and the house rules.
Paths below are relative to this folder. 37 findings: Lens 1 has 17, Lens 2 has 6, Lens 3 has
5, Lens 4 has 4, the house rules 5.

The three that matter most to the owner's decisions:

1. The head start of 100 ms where the owner asked for about 20 ms is presented in three
   incompatible ways: as done (report), as the agents' decision the owner may overrule
   (details file), and as decided by the owner (open-items page).
2. The choice about the seasons not republished rests on a conclusion its facts do not carry,
   and names 2021 both as having no season and as an unknown.
3. The figure 288 s is given as the ship check's time before the change (report) and as the
   time of the new ship check (details file).

## Lens 1: the set agrees with itself

- open-items-for-the-owner.md:19 — "The owner decided these on Wed 12-16; they are no longer open." (with line 34, "The 100 ms was chosen from measurements") — the open-items page lists the 100 ms head start among the owner's decisions, feedback-3-report-details.md:178 lists it among "Decisions the agents took" that "the owner may overrule", and feedback-3-report.md:145 says "The result files leave no other choice to the owner" — say in all three places that the owner asked for about 20 ms, the agents shipped 100 ms, and the value waits for the owner's confirmation; see also the finding under the house rules.
- feedback-3-report.md:34 — "in 134 s, down from 288 s" (and line 61, "The ship check also took 288 s, because it waited a fixed 6 s on each of 32 pages") — feedback-3-report-details.md:12 says "the new ship check was run against production at Wed 12-16 00:06 PT and passed in 288 s", so 288 s is the old check's time in one place and the new check's in the other — establish which check took 288 s and state it the same way in both; if the new check took 288 s before the release, say what brought it to 134 s.
- feedback-3-report.md:207 — "what the match order rule changes in 2021" — lines 127 and 180 say 2021 "has no season", and feedback-3-report-details.md:167 says "2021 is skipped by design", so the unknown concerns a season the same page says does not exist; the heading at line 176 and open-items-for-the-owner.md:29 also say "2020 to 2023" where line 180 lists 2020, 2022 and 2023 — say in one sentence what the mirror holds for 2021, drop or explain the unknown, and name the eleven seasons the same way everywhere.
- feedback-3-report.md:252 — "Four untracked files sit in the deploy checkout (`5`, `build_offseason_table.py` and three `chezy-champs-…-reference.md`)" — the list holds five files, not four — correct the count or the list.
- feedback-3-report.md:1 — "The owner's feedback of Tue 12-15 late evening (round 3)" — open-items-for-the-owner.md:5 dates the same round "the owner's decisions of Wed 12-16 (feedback round 3)" and at line 7 uses "the feedback round of Tue 12-15" for the previous round, so one date names two rounds and one round has two dates — name the rounds by number everywhere ("feedback round 2", "feedback round 3") and give each one date.
- feedback-3-report.md:129 — "over the week it was 0.94% of public requests" — feedback-3-report-details.md:153 gives 168,373 requests for the week, and 1,605 of 168,373 is 0.95% — correct the share, or state the count of public requests it was taken from.
- feedback-3-report.md:34 — "the prepared-files check passed with 0 retries (10,512 files)" — the same check appears with 1,423 requests in 27 s (feedback-3-report-details.md:11), "about 1,430" requests and 10,518 files (feedback-3-report.md:266 to 269) and "1,429 requests in 39 s on Wed 12-16" (open-items-for-the-owner.md:54), with nothing saying these are different runs — say which run each figure is from, or quote the release's run only.
- feedback-3-report.md:240 — "Each new server instance still stalls 17 to 18 s on its first requests after a deploy" — open-items-for-the-owner.md:89 states the same fault as "16 to 20 seconds" — give one range, or say that 17 to 18 s is this release and 16 to 20 s the four deploys of Tue 12-15.
- open-items-for-the-owner.md:112 — "from Tue 12-15 17:50 to 23:40 PT no instance sat idle" — feedback-3-report.md:43 and feedback-3-report-details.md:83 report the later reading, Tue 12-15 17:45 to Wed 12-16 02:10 PT, so the open-items page is out of date — update the window on the open-items page.
- feedback-3-report-details.md:195 — "The open-items page as shipped still called it not established." — open-items-for-the-owner.md:95 now calls the refusal "a 429", so the sentence describes a page the reader does not have — remove the sentence, or say that the open-items page was corrected.
- feedback-3-report.md:74 — "Deploy failures of the ship checks, Tue 12-15" — "ship check" is defined at line 15 as one check, yet here "the ship checks" covers SERVER-B, which feedback-3-report-details.md:114 gives as failures of the prepared-files check — write "failures of the ship check (SERVER-C) and of the prepared-files check (SERVER-B)".
- feedback-3-report.md:137 — "The review found that a few out-of-range numbers" — "the review" is the review of the Sentry issues at line 67 and the review of the release's code at lines 137, 263 and 268 (and in feedback-3-report-details.md:167 and 194) — give each its own name, for example "the Sentry review" and "the code review", and use them throughout.
- feedback-3-report.md:87 — "any issue left open has an owner named" — "owner" is the project's owner everywhere else in the set and here the person responsible for an issue — write "names who is responsible for it".
- feedback-3-report.md:90 — "the pages' two early warnings" — open-items-for-the-owner.md:61 calls the same two things "The pages' two notes" — use "notes" in both.
- open-items-for-the-owner.md:49 — "one failed trailing cycle" — feedback-3-report.md:136 calls it "one failed trailing-season update", and the limit beside it is "Cloud Run's request limit" here and "Cloud Run's one-hour limit" in the report — use the report's terms on both pages.
- feedback-3-report.md:88 — "test reports are archived" — line 73 says three of the five test reports were resolved, not archived, and line 92 says mail goes out "on an archived one that reappears" while feedback-3-report-details.md:32 shows new test events on archived issues sending nothing — state the rule once as the open-items page does at line 63 (archived for good unless a real failure shares the grouping, then resolved), and distinguish "archived for good" from the archived state that mails on return.
- open-items-for-the-owner.md:66 — "Decisions that wait for the owner" — the report calls the same things "Choices for the owner" (feedback-3-report.md:141), while "decisions" in the details file (line 174) are what the agents took — use "choices" for what waits for the owner in both headings and keep "decisions" for what has been decided.

## Lens 2: nothing is assumed beyond the declared prerequisites

- feedback-3-report.md:55 — "Remaining features 1, 12:46 PT" — the deploy names ("Remaining features 1", "Feedback release 2", "The follow-up") are defined only in the previous round's report, which line 13 mentions but does not tell the reader to read first — add a clause per row saying what the deploy carried, or declare the previous report a prerequisite in the opening.
- feedback-3-report.md:128 — "The \"about 4%\" was an evening window of Tue 12-15" — the figure is quoted as known but appears nowhere earlier on the page — say where it came from ("the 5xx share of about 4% that the owner saw").
- feedback-3-report.md:43 — "Check how the API latency lines handle an idle instance" — the API latency lines and the idle case are never defined in the report, though the open-items page owns a section on them — add one sentence and a link to [What the API latency lines measure](open-items-for-the-owner.md#what-the-api-latency-lines-measure).
- feedback-3-report.md:145 — "The result files leave no other choice to the owner." — "the result files" means something only to whoever ran the work — say what they are (the agents' written results for each item) or drop the sentence.
- feedback-3-report.md:40 — "(decommissioning step 8)" — the decommissioning is not introduced in the report, and "health check" (lines 37 and 77), "the page suite" (line 158) and "the weekly location workflow" (line 73) are likewise used without a definition — define each in one clause at first use or in the paragraph of names at line 15.
- open-items-for-the-owner.md:37 — "Requirements F15.3 has the rule and the figures." — "Requirements", "F15.3" and "F13.8" (line 44) are labels with no definition and no link — link the requirements document of the no-fallbacks design at first use.

## Lens 3: the facts that matter, in prose

- feedback-3-report.md:187 — "The stale part stays inside these seasons: 2017 and 2024, the next republished seasons, show starting EPA changes of 0.00 and 0.04." — 2017 and 2024 start from 2016 and 2023, which were not republished, so a small change there follows from the choice of seasons and does not show that the staleness stays contained; the recommendation at line 203 leans on it — give the fact that carries the conclusion, or state it as not shown and list it under "Not known".
- feedback-3-report.md:198 — "this round's took 107 to 579 s each" — the 107 s is the 2006 job that stopped part-way (feedback-3-report-details.md:136), and "Duration" in the details table is shorter than the run window beside it in every row with nothing saying what it measures — quote the range of the jobs that finished (151 to 579 s) and say what "Duration" covers.
- feedback-3-report.md:163 — "The page still depends on GitHub being up." — the option does not say what a visitor of the Simulation tab sees when GitHub does not answer, which is the difference between the two options — add that sentence.
- feedback-3-report.md:225 — "A real chunk fault after a deploy stays invisible in Sentry." — the option does not say whether such a fault would show anywhere else (the ship check, a status line), which decides how much the filters hide — add the one fact.
- feedback-3-report.md:266 — "The agents' brief said the prepared-files check makes about 10,000 requests a run; it makes about 1,430." — this slip supports no conclusion in the report, and feedback-3-report-details.md:196 points back to it, so the two files refer to each other — keep it whole in the details file under "Where the sources disagree" and remove it from the report.

## Lens 4: each thing explained once

- feedback-3-report.md:10 — "This page is the report." — the set has no document map saying what each main document explains and what to read first; the report and the open-items page each describe the other without naming an owner for shared content — add a short map at the head of the open-items page (or the report): the report owns what was done in round 3 and its three choices, the open-items page owns what stays open and the two rules.
- open-items-for-the-owner.md:17 — "## Settled in feedback round 3" — forty-eight lines restate what the report owns (the republish figures, the store race, the proxy Worker's figures, the API error counts, the bounds of the ship check, the Sentry process) on a page whose title says it lists what is open — keep one to three sentences per item and link to the report's sections.
- feedback-3-report.md:238 — "## Known and not fixed" — the open-items page has its own list "Faults found that are not fixed" (line 79) covering the stall, the R2 refusal and the idle instance again, while three of the report's items (the path to Sentry shown by tests only, the ship check's 134 s, the untracked files) are missing from it; its bullet at line 101, "The API's client errors are seen in production", is not a fault — keep the list on the open-items page, add the three missing items, move the status bullet out, and leave a gist and a link in the report.
- feedback-3-report.md:83 — "**The process now**" — the Sentry process is explained here in eleven lines, again in open-items-for-the-owner.md:56 to 64, and in the issue hygiene design both link to — keep a gist of two or three sentences in each and let the design own it.

## House rules

- feedback-3-report.md:38 — "100 ms, not 20 ms, because at 20 ms nearly every large stored file on a slowed device would be downloaded a second time" — a departure from what the owner asked is a trade-off, and it sits in a table cell and in the details file instead of in a section the owner can decide from — give it a section under "Choices for the owner": what the head start is, what the code does at 100 ms with the measured figures, the options (20, 50, 100 ms) and what a visitor sees under each, the recommendation, and what is not known (a phone's storage). "A slowed device" here is "a throttled device" at open-items-for-the-owner.md:36; use one.
- feedback-3-report.md:35 — "Nothing open at 02:06 PT" — clock times stand without weekday and date throughout: the report's lines 5, 35 and the "Deploy" column of the table at lines 55 to 59; the details file's lines 9, 29 to 32, 63, 81, 91, 95 and 168 to 170 — write each as "Wed 12-16 02:06 PT".
- feedback-3-report-details.md:33 — "discarded by a client on Wed 12-16 UTC" — the page says "All times are Pacific", yet this figure and the requests "by UTC day" at line 68 are counted by UTC days, and the dates at line 68 ("12-09 1,130") and "Dec 11-12" (line 40, and feedback-3-report.md:36) carry no weekday — give the Pacific span of each UTC day once, and add weekdays.
- open-items-for-the-owner.md:55 — "DEPLOY.md §1, \"The checks inside make ship\", has the bounds and their evidence." — a reference to another Markdown file as plain text, again at line 202 — make both real links to `../../rig/deploy/DEPLOY.md`.
- feedback-3-report.md:200 — "changed EPA, predictions and ranks of up to 0.10 at the end of each season" — what a visitor sees is blurred: 0.10 is a bound on EPA, not on ranks or predictions, and neither option says where a visitor sees a season's starting EPA — say "EPA changed by up to 0.10, with the ranks and predictions that follow from it", and name the page that shows starting EPA.

Checked and found in order: no "today" or "yesterday"; no time estimates or priorities (the
job durations are measurements); impersonal throughout; every link target and anchor in the
three files exists; the twenty Sentry issues add up in both tables; the 1,605 server errors
add up in the details table and split into 1,554 and 51; the republish figures agree between
the report, the details file and the open-items page.
