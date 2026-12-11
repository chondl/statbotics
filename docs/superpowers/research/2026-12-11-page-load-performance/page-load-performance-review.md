# Review of the page load performance report

Reviewed: [page-load-performance.md](page-load-performance.md), read once top to bottom as
the site's owner, who was not present for the work and must decide from the page alone.
Only this document was read; the files it links to were not opened, so no figure was
checked against its source. Line numbers are those of the document as reviewed.

Figures recomputed from the document's own tables and found to agree: the 126 cold runs,
9 of 14 and 6 of 14 under 250 ms, "only one at the 90th percentile", 390 to 520 ms before
the first data request, the 252 and 294 run counts, every observed cell of the 2.2 table
against section 3, the "largest phase" column, and the slow-phone ranges of the verdict
against the main-thread table.

## Lens 1: the set agrees with itself

- page-load-performance.md:57 — "the browser spends about 300 ms in one task rendering every tab" — the same cause on the same page is "about 400 ms" at line 67, "about 360 to 450 ms" at line 221, 405 ms at line 460 and 286 ms at line 513, and at 400 ms it stands third in a list headed "largest first" behind a cause of "about 300 ms" (line 65) — give one headline figure for the cause (main-thread time after the data arrived, 362 to 451 ms) in the verdict, say once in section 5.3 that the long task (286 ms) is part of it, and order the list by the figures it shows.
- page-load-performance.md:75 — "about 160 to 200 ms for the semi-warm load and for repeat loads of every focus page kind" — the 2.2 table gives the past-season teams page "about 200 plus the visible table's render", which lines 177 and 224 say is not measured, and line 147 repeats "reachable for every focus page kind"; lines 208 and 257 likewise give the observed range as "202 to 363 ms" on "the focus page kinds" while the past-season teams page is 550 ms — say "every focus page kind except teams for a past season, whose figure is not known" in all four places.
- page-load-performance.md:76 — "110 to 250 ms in-site" — the 2.2 table's in-site design column runs from about 70 (match) to 250 — write "70 to 250 ms".
- page-load-performance.md:5 — "one day after the rebuild that made the site a static export" — line 670 dates the rebuild "Mon 2026-12-07 to Fri 2026-12-11", which ends on the day of measurement, and line 689 puts a baseline "from before it" on Thu 12-10 at 22:46 PT — state the one date and time the static site went live and use it in all three places.
- page-load-performance.md:193 — "files stage of the current-season team page is 474 to 545 ms" — section 4 defines this as the "data files" phase (line 451), and a request stage (line 31) is a different thing, since this phase spans four request stages; "script stage" (lines 122, 223, 585, 631) and "index stage" (lines 234, 270) have the same fault — call the timed intervals "phase" everywhere and keep "request stage" for the sets of requests.
- page-load-performance.md:636 — "as the design chose" — "the design" is the recommended design of section 2 at lines 74, 85, 157 and 318, and the rebuild's design here, at line 638 and at line 671 — name the second "the rebuild's design" everywhere.
- page-load-performance.md:78 — "On a slow phone the main thread alone is busy for 0.5 to 2.7 s" — the figures are the `phone` network profile, which line 343 says is "a slow CPU and a slow download on a fast link", so "slow phone" (lines 78, 80, 161, 182 and every "*Slow phone:*" in 2.3) reads as a real device that was not measured — define "slow phone" once as the `phone` profile's 4x CPU slowdown, or write `phone` throughout.
- page-load-performance.md:637 — "*Gap*, decided in the design" — line 575 defines *architecture* as what was decided and *gap* as how the site was built within it, so a gap that was decided is both kinds; line 644 does the same for *Cloudflare* — give each cause one kind, or add a kind for "decided in the rebuild's design, and changeable".
- page-load-performance.md:621 — "66 to 68 ms on an open connection" — the same index request is "about 85 ms on an open connection" at line 271 and "about 65 to 85 ms" at lines 72 and 244 — state which measurement each is (the index alone, or the edge wait in the browser) or use one figure.
- page-load-performance.md:493 — "the two home files have fixed addresses and skip the index" — the next sentence times "the index, a hit, beside them", and these figures come from a `broadband` run (line 478) under a table of `direct` medians whose index column for home is 183 ms — say why home still requests the index (presumably the header's lists) and label the run's network profile.
- page-load-performance.md:105 — "billed as a storage read" — the same thing is "an R2 read operation" at line 105, "bucket reads" at lines 108, 199 and 277, and "storage read" again at line 707 — use "bucket read" everywhere.
- page-load-performance.md:200 — "team 254's 2026 file is 104 KB" — the event file is also "104 KiB" (lines 545, 565), and sizes are otherwise in KiB — confirm the team figure is not the event file's, and use one unit.

## Lens 2: nothing is assumed beyond the declared prerequisites

- page-load-performance.md:48 — "On `direct`, every one of the 126 cold runs" — the verdict rests on `direct`, whose meaning line 29 defers to section 3 (line 336) — put one sentence in Terms: `direct` is the measuring machine's own connection, a 32 ms round trip to Cloudflare; `broadband` and `phone` add the browser's emulation.
- page-load-performance.md:77 — "cannot reach 250 ms from this machine with any design" — the machine and its distance from Cloudflare are first described at line 336, and the claim cannot be weighed without them — the Terms sentence above fixes it.
- page-load-performance.md:166 — "real throttling per G), snapshot section 5" — "G" and "snapshot" are labels from the work, explained only at lines 333 and 342 — define both at first use, or name the files by what they hold ("the latency results").
- page-load-performance.md:398 — "a frame of the mirror's server" — "the mirror" and "the mirror's server" (also line 695) are never defined — one sentence at line 695, where the term carries the conclusion.
- page-load-performance.md:601 — "The long frames are attributed to React's own script" — "long frame" (also line 660) is not defined and differs from the defined "long task" — define it or use "long task".
- page-load-performance.md:200 — "against one shared season list today" — "season list" (also lines 202, 589) is never tied to the file the diagram names `team_years/2027` — say at first use that the season list is that file, every team's season in one.
- page-load-performance.md:381 — "focus scenarios, final records" — "final records" is unexplained, as is "its first validation gate failed and was redesigned" at line 438 — say what the gate tested and why the kept figures can be trusted, or move both to a details file.

## Lens 3: the facts that matter, in prose

- page-load-performance.md:434 — "a cold load rises by 460 to 741 ms over the proxy's control" — the table above shows `direct-now`, not the control, so neither this range nor "73 to 139 ms" (line 436) can be found from the page (the table gives 485 to 1,065 and 69 to 168) — add the control's column or drop `direct-now`.
- page-load-performance.md:74 — "What the recommended design reaches" — the 160 to 200 ms figures hold only if the owner picks option (b) of 2.4.1, and the page gives no figure for the design under option (a), nor says whether the zone settings of 2.4.4 are counted — state the design's semi-warm figure under each option and that 2.4.4 is, or is not, included.
- page-load-performance.md:155 — "not reachable from this machine with any design" — the fact offered is the blog at 388 ms, which measures this build, not a floor; the page does not say what fills the time between the first byte at about 200 ms and 388 ms — add that fact, or say "with no design assessed here".
- page-load-performance.md:91 — "what bounds a cold load is round trips and Cloudflare's edge wait, which a Worker would not remove" — no fact is given, and the reader will ask about a Worker that puts the data in the HTML — add one sentence: the static form of that is 2.4.5, measured at 388 to 444 ms against 430 to 590 ms.
- page-load-performance.md:126 — "observed / design" — the design column is the recommendation's headline and its sums are not shown; line 118 lists the inputs only — add a details file with one line of arithmetic per cell and link it here.
- page-load-performance.md:190 — "One file per team for the current season." — each of the five changes is one paragraph of 9 to 14 lines in which the gain, the risk, the cost to serve and the phone effect sit among parentheses and source pointers — put change, what it removes, gain per load mode and risk in a table, keep two or three sentences each, and move the rest to the details file.
- page-load-performance.md:587 — "`team/{n}` is read before the season to check it exists (`api/team.tsx:89-99`)" — file names and line numbers pile up through 5.2, 5.3, 5.6, 5.7 and 5.12 for a reader who is deciding, not fixing — move them to the details file under the same headings.
- page-load-performance.md:437 — "Limits, as G states them" — eight limits in one sentence, and the spread paragraph at lines 376 to 383 likewise — keep the limits that change a conclusion (HTTP/3 off through the proxy, no 150 ms case) and move the others.
- page-load-performance.md:389 — the table of other page kinds — only the blog, `docs-api` and the not-found rows support a conclusion in this document — keep those and move the others, with the compare row at line 410.
- page-load-performance.md:680 — "because the token could deploy it and not manage Pages" — why the hosting was chosen and what the calibration "describes" support no conclusion here, nor does "Where the measurements disagree" at line 663 — move both.
- page-load-performance.md:196 — "about 3,788 more files" — the page elsewhere counts 3,666 teams (line 58, season 2026) and does not say what 3,788 counts; "about 1 + 1 + 224 pages" at line 321 is also unexplained — say what each number counts.

## Lens 4: each thing explained once

The set is one document, so no document map is needed. It links to no
`page-load-performance-details.md`; the Lens 3 fixes need one. Within the document:

- page-load-performance.md:595 — "Every tab is rendered with the first rows and the inactive ones only hidden" — the same mechanism is explained at lines 513 to 515 and 553 to 556 with a second set of figures; the team chain is explained at lines 534 to 536 and again at 587 to 593, and the late connection at lines 473 to 476 and 614 to 617 — section 5 owns the causes; section 4 keeps each diagram, its stage count and one sentence with a link.
- page-load-performance.md:640 — "revalidated by Cloudflare when no one asked in the last minute (151 ms against 62 ms for a hit, 17 of 24 requests spaced 70 s)" — the same mechanism and figures are at lines 108 to 112 and 271 to 273, and the miss figures at line 301 — keep it in 5.10 and leave a one-sentence gist with a link in 2.1, 2.4.2 and 2.4.4.
- page-load-performance.md:60 — "What costs the most time, largest first" — the six causes are stated here, again as "Removes ..." with their figures in each item of 2.3, and a third time in section 5 — in 2.3 give only the gain and the cause's number.
