# Review of "Page load performance after the build"

Reviewed: [after-the-build.md](after-the-build.md) (the main document) and
[after-the-build-details.md](after-the-build-details.md) (its details file), read once as
the site's owner, who asked for the build and was not present for the measurement. The
[report](page-load-performance.md) was opened only to check that terms and figures the main
document relies on are there. Nothing was edited.

Findings marked **[blocker]** would mislead the reader about whether, or by how much, the
build improved performance, or stop the reader. The others are smaller.

## What was checked and holds

- Every before-figure in the main document's tables of section 2 (cold, repeat, semi-warm
  load, reloads, in-site moves) equals section 4 of the report.
- Every derived figure that the report's section 2.2 states (cold, semi-warm within 4 h,
  reload expired and inside the minute, in-site, common paths) equals 2.2. The exception is
  the "new" half of "derived, open / new" for reloads (Lens 3 below).
- The verdict's ranges recompute from the tables: cold 269 to 475 ms, 53 to 73% faster,
  105 to 219 ms under the low end of derived, repeat 66 to 87, semi-warm 95 to 136, reloads
  inside the minute 118 to 206, re-measured reloads after the minute 162 to 238, 3 of 6 not
  re-measured, the misses 262 to 311, in-site 30 to 200, the "slower than before" figures
  (+3, +1, +24 to +67), and "4 to 77 ms" in section 5.
- The details file's reload medians, request counts (12 of 14, 16 of 18, 63 of 63), campaign
  times and the 4,658 + 3,869 = 8,527 teams agree with the main document.
- No "today" or "yesterday" in either file. Every time is Pacific.
- Personal detail: the vantage point is described only as allowed. No name, account, path
  outside the repository or network detail appears in either file.

## Lens 1: the set agrees with itself

- after-the-build.md:39 — "The two that missed in the first evening campaign reach it after Ship 3: the move from a team page to an event, 155 ms (249 before Ship 3" — **[blocker]** a 249 ms median is under 250 ms, so by the document's own rule ("reaches it at the median") this case did not miss in the first evening campaign, and the table row at line 157 gives no count of runs for it — say what it missed (its derived 70 to 90 ms, or most runs over 250 ms, with the count), or name only the match page's reload as the miss.
- after-the-build.md:246 — "The machine was quiet before each campaign (one-minute load 0.13 to 0.47)" — the details file's run table (after-the-build-details.md:27) gives 1.38 before the Ship 3 campaign's semi-warm and reload runs, and its paragraph at line 36 gives "0.13 to 0.29 before each campaign", so three places give three ranges — give one range in both files and say in the main document that the Ship 3 semi-warm and reload runs began at 1.38, straight after the cold loads.
- after-the-build.md:126 — "Every reload after the minute opened a new connection for the document (details, 5)" — the details file's table (after-the-build-details.md:177) gives 6 of 7 for `event-2024casj` in the first evening campaign, and has no row for `team-6238`, `team-10500`, `match-2026casnf_sf1m1` or the other three scenarios whose first evening figures the main table uses — write "every reload after the minute in the Ship 3 campaign (63 of 63) and all but one in the first evening campaign", and add the missing rows or their count to the details file.
- after-the-build.md:127 — "The last column counts runs under 250 ms where not all 7 were." — rows 136, 137, 141 and 145 have a range above 250 ms (259, 298, 258, 663) and the answer "yes" with no count, and the in-site row at line 156 (152–302) likewise, so the reader cannot tell a missing count from "all 7 under" — add the count to each such row.
- after-the-build.md:20 — "the runs after Ship 2" — "Ship 2" appears once and is one more name for what the opening calls "the performance build", line 249 calls "the build" and the details file calls "the site build"; nothing says what Ship 1 was — use one name for the build that shipped Fri 12-11 20:02 PT and say once that it was the second ship if the number matters.
- after-the-build.md:172 — "cold loads of the five focus scenarios" — the report has 14 focus scenarios and the details file's run table uses "focus scenarios" for all 14, so here the same name means the five of the proxy runs — write "five scenarios, one per focus page kind" and name them.
- after-the-build.md:183 — "request nothing before content drawn and the index once after it; the first evening campaign saw an early `manifest` request" — the index and `manifest` are one thing under two names in one sentence — write "the index" both times.
- after-the-build.md:193 — "answered as edge hits" — the report's term is "cache hit"; "edge hit" is a second name for it, used in both files — use "cache hit".
- after-the-build.md:245 — "the hint clearing in `repeat-expired`" — in the report a "hint" is the connection hint for the data address (change 2); here it is the head script's entries in localStorage, explained only in the details file (line 59) — give the second thing its own name and one sentence saying what it is.
- after-the-build.md:165 — "\"→ a different team\" is taken from the event page, going back in between." — no row of the table carries that label; the rows say "→ team 581" and "→ team 5940" — use the rows' wording.
- after-the-build.md:256 — "the Compare action" — the details file's table (line 242) has a measured `compare` scenario, so the reader cannot tell what about Compare was not measured — say "comparing teams on the Compare page (its load was measured)".
- after-the-build-details.md:108 — "waited a median 38 to 48 ms" — line 161 of the same file gives "39 to 48 ms for hits" for what reads as the same figure — make them agree or say how they differ.
- after-the-build-details.md:215 — "Rendering after the last answer took 50 to 80 ms (two long frames, 151 ms summed, median)" — two long frames summing to 151 ms do not fit in 50 to 80 ms of rendering, and the move's median is 155 ms in all — say which interval the two frames fall in.

## Lens 2: nothing is assumed beyond the declared prerequisites

- after-the-build.md:51 — "before Ship 3 removed its probe" — **[blocker]** "probe" is never defined in the main document or the report (the report has no such word), yet the verdict, the requests paragraph, section 3 and section 6 depend on it; section 3 then says "the 404" (line 200) with nothing before it — define it once under "Terms added here" (a request for an event's fixed-address copy, which answers 404 when the event is settled) and use that word in section 3 where the text now says "asks for the event's fixed-address copy".
- after-the-build.md:33 — "The tables give the runs with the edge as found (details, 6)" — "edge as found" is used in three table headings and is explained only by contrast with "edge-warm" in the details file — add one sentence: nothing was done to the edge location's copies before the load, against the edge-warm runs where the runner refreshed them 1 s before.
- after-the-build.md:244 — "gained one predicate branch" — "predicate" (the test that decides content drawn) is defined only in the details file — say "the test for content drawn gained one branch".
- after-the-build.md:222 — "shows the status line" — "status line" is never defined; the text does not tie it to the quoted "Could not load this page's data" at line 215 — say so at line 215.
- after-the-build.md:216 — "the pipeline wrote a team's own record" — "the pipeline", "team-year file" (222), "the ship check" (221) and "the current-season rebuild" (219) are not in the report's terms — give each a few words at first use or replace it with a description.
- after-the-build.md:182 — "the season part carries each event's window" — "window" is not defined — say "each event's start and end dates", if that is what it is.
- after-the-build.md:201 — "the slower one had a 247 ms frame running the store's read" — "frame" (a long animation frame) is named only in the details file — write "a 247 ms stretch of main-thread work".

## Lens 3: the facts that matter, in prose

- after-the-build.md:41 — "Cold loads miss 250 ms, as the design expected, but are 53 to 73% faster than before and 105 to 219 ms under the low end of derived." — **[blocker]** the verdict states the gain with none of the conditions section 5 gives: the morning runs were answered from Los Angeles (and partly Boston, Dallas, Portland), the evening ones from San Jose (data waits 34 to 48 ms against 75 to 84, connect 26 against 40 ms), zone settings changed in between, and the eight cold rows marked ³ come from runs 20 s apart with the edge's copies current (home 269 against 346 ms). With the first evening campaign's figures alone the range is 43 to 70%. The reader who reads only the verdict takes all of it as the build's — add one sentence to the verdict: part of the gain is the nearer edge location and, for the rows marked ³, current edge copies, and the build's own share was not separated; give the first evening campaign's range beside it.
- after-the-build.md:153 — "| move | before | after (range) | derived | 250 ms |" — **[blocker]** the report says 6 of 7 morning in-site runs were answered from Dallas, about 20 ms slower per request than Los Angeles, and the evening's from San Jose; the table and the verdict's "Every other case is faster" (line 54) do not say so, and three gains are small enough to be the edge location alone (home → teams 227 to 182 ms, event → match 69 to 62 ms, match → event 130 to 72 ms) — state above the table that the morning moves were mostly from Dallas, and in the verdict say which in-site gains exceed what the edge location explains.
- after-the-build.md:169 — "Other page kinds (5 runs; details, 6) all drew faster than in the morning" — the morning runs were mostly from Dallas (details file, line 230), which the sentence leaves out, and `docs-rest` did not draw at all in 4 of 15 evening loads (details file, line 247), which "all drew faster" contradicts — add "morning mostly from Dallas" and "`docs-rest` drew in 11 of 15 loads; its frame is the mirror's server's".
- after-the-build.md:171 — "Through the proxy that adds 68 ms to every round trip (100 ms in all)" — "100 ms in all" assumed the morning's 32 ms round trip to Los Angeles; the evening's connect was 26 ms to San Jose, and the before runs were all from Los Angeles, so the two columns are not the same total round trip — say so, or drop "(100 ms in all)" and name the edge location of each side.
- after-the-build.md:133 — "122 (95–2,495) [177]" — a 2.5 s reload inside the minute in the Ship 3 campaign is explained nowhere in either file; nor are 989 ms (line 120), 409 ms (line 112), 663 ms (line 145) or the cold runs of 885 to 1,282 ms (lines 76 to 78). The verdict is "at the median", and the owner will ask whether one reload in seven can stall — say for each run over about twice its median what the record shows (a request, a long main-thread stretch, or not known), in the details file, with one sentence in section 3.
- after-the-build.md:195 — "Reloads after the minute, within the new-connection figure" — most medians are far below the new-connection figure (home 162 against 325 to 350, `teams-2027` 188 against 365 to 390) and several are inside or below the open-connection figure, though every one opened a new connection; the fact that explains it is missing — add it: a new connection cost 10 to 47 ms of first byte here (details, 5) against the 128 ms the report assumed.
- after-the-build.md:130 — "derived, open / new" — the "new" figures (325–350, 365–390, 290–340, 290–330, 290–350) are not in the table of 2.2, which line 26 names as the source of every derived figure; they appear to be the open figure plus about 130 ms, from 2.2's sentence "costs about 128 ms more" — say in the lead-in that "new" is computed here as open plus about 130 ms, and from which sentence.
- after-the-build.md:214 — "On Fri 12-11 from about 22:15 PT the past-season pages of some teams ... showed" — the cause given is a path "removed earlier that day, before this build", so the pages would have failed from that removal, not from 22:15; the reader cannot tell when the failure began, whether 22:15 is when it was noticed, or for how long visitors saw it — give the time the path was removed and the time the fix was live (the rebuild's end), and say that 22:15 is when it was found, if so.
- after-the-build.md:216 — "(`team/{n}`) ... `make check-prepared` now reports 8,527 of 8,527 ... the ship check opens one listed inactive team" — the paragraph piles identifiers and counts and its conclusion (which pages were broken, that they are fixed, what guards against a repeat) is not stated first — open with that sentence and move the commands and record names to the details file, which has no section for this incident.
- after-the-build.md:178 — "every cold load has its row's list or shape" through line 186 — the paragraph compares requests with a table the reader does not have on the page and never says what the comparison shows; its last sentence (settled pages "where the plan's rows (written for an unsettled event) list fixed-address files") reads as a difference from the plan but does not say whether that is as intended — begin with the conclusion (the requests match the plan, except the rows written for an unsettled event, which could not be checked) and leave the rest to details, 4.
- after-the-build.md:209 — "two stages and about 60 to 70 ms of rendering" — the details file has the two stages (line 148) but no rendering figure for this move — add the figure to details, 5, or say where it comes from.
- after-the-build.md:17 — "**before**: the morning's median over all runs (Fri 12-11 08:19 to 10:15 PT)" — the report says three builds were measured that day and the 09:59 to 10:15 proxy runs were a second build; the main document treats the morning as one — say that the proxy runs' before-figures are from the morning's second build.

## Lens 4: each thing explained once

- after-the-build.md:5 — "with the harness of the [report](page-load-performance.md)'s before-figures" — neither document of this set, nor the report's opening and terms, holds a document map saying what each main document explains and reads after; the main document names its prerequisite in prose only at line 10 — add the map to the front door, or a line under the title: "Read after: the report. Explains: the after-figures, the Ship 3 campaign, the differences from derived."

Otherwise pass: the main document quotes the report's before-figures and derived figures
in comparison tables and links to their owning sections; it restates no mechanism of the
report at length. The terms recap at lines 10 to 15 is one sentence.

## Clock times, relative days, personal detail

- after-the-build.md:220 — "rebuild that ended 23:19 PT" — a clock time with no weekday and date in its clause (the date is five lines up) — write "Fri 12-11 23:19 PT".
- after-the-build.md:233 — "evening 20:24 to 23:54 PT" — no weekday and date of its own; it leans on the morning's in the same clause — repeat "Fri 12-11".
- after-the-build-details.md:261 — "against this evening's `direct`" — "this evening" is a relative day, the same failure as "today" — write "the first evening campaign's `direct`" (the term the set defines).
- after-the-build-details.md:263 — "has no samples now" and after-the-build.md:220 "now reports" — "now" will go stale; lower weight — write "since the build" and "since Ship 3".
- after-the-build-details.md:34 — "stayed in the session's scratch folder" and line 35 "an idle headless browser of another session" — not personal detail, but "session" describes how the work was run, which the public reader has no use for — write "were not kept" and "another idle headless browser".
- The details file's run table (line 16) carries its date in the header, "when (PT, Fri 12-11)": acceptable.
