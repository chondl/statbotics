# Review 2 of the page load performance documents

Reviewed: [page-load-performance.md](page-load-performance.md) (the main document) and
[page-load-performance-details.md](page-load-performance-details.md) (the details file),
by the four lenses, as the site's owner reading the main document alone.

**The main document is not ready to hand over as it stands.** It can be decided from: the
verdict, the recommended changes and the owner's choices are all on the page, and almost
every figure that appears twice agrees. Five findings would mislead the decision or stop
the reader, and none of them needs a new measurement: the first four under Lens 1 and the
first under Lens 3. The remaining findings are smaller. Paths below are `main` for the main
document and `details` for the details file.

## Lens 1: the set agrees with itself

Checked: every verdict figure against sections 2 to 5 and the details file, the tables of
sections 2.2, 3 and 4 against each other, the request stage counts, the edge location
counts, the real round trip sums, and the names of load modes, changes and choices.

- main:182-189 — "home | 233 / 1,645 | 135 / 712" (and the rows below it) — main-thread busy time "from navigation to content drawn" is larger than content drawn itself in section 3 for most `phone` cells and some `direct` cells (home `phone` cold 1,645 busy against 1,196 drawn; `teams-2027` `phone` repeat 1,477 against 907; match `phone` repeat 1,023 to 1,741 against 577 to 645; `teams-2026` `direct` repeat 765 against 535), which cannot both hold for the same load, and the verdict's "0.5 to 2.7 s" (main:91-92) is taken from the larger set — say that the traced runs are separate, slower runs and give their content drawn, or state the busy time as a share, and make the verdict's slow phone sentence agree with section 3's 0.5 to 2.2 s.
- main:247 — "**Time** under (b): about 250 to 320 ms cold (data files phase 474 to 545 ms against 221 ms for a past season), about 25 to 45 ms on `repeat-expired`, most of the 411 ms in-site move" — these are savings, but the sentence reads as the load time under (b), which section 2.2 gives as about 600 to 650 ms cold; and the in-site move falls from 411 to about 190 to 250 ms (main:140), about half, not "most of" it — write "(b) saves about ..." and give the in-site saving as about 160 to 220 ms.
- main:236 — "(b): it is the only way the typical visitor reaches 250 ms" — the verdict (main:88-89) and section 2.2 (main:145-148) say a visitor returning after hours opens a new connection and gets about 290 to 330 ms under (b), and that after minutes the case "is not known", so by the document's own figures the typical visitor reaches 250 ms under (b) only while the connection is still open — state the recommendation with that condition.
- main:201-213 — "3. Render and load only what the first view shows", "4.", "5." — the recommended changes are numbered 3 to 5 with no change 1 or 2 anywhere in either document, and 2.4.3 and the details file refer to them by those numbers; the reader will look for two missing changes — renumber from 1 in both documents, or say what 1 and 2 were renamed to.
- main:621 — "a page needs four to seven in a row, after its scripts" — four to seven is the count of request stages including the document and the scripts (main:476, main:496: "seven request stages, five on the data address"); after the scripts it is two to five — correct the count or drop "after its scripts".
- main:167-169 — "would draw at about 170 to 220 ms from Los Angeles (first byte about 200 ms, best 144 ms, plus a paint): just reachable" — the range's top is the median case (200 plus about 20) and its bottom is the best single run; the details file gives the document's first byte as 163 to 239 ms per scenario (details:17), which makes the range about 185 to 260 ms — give the range from the medians and reword "just reachable"; the same figure is repeated at main:309.
- main:63 — "is the slowest page in every load mode" — the not-found pages are slower in every load mode (main:372-373: 2,041 and 2,115 ms cold, about 1,640 ms repeat) — write "the slowest focus scenario".
- main:325-326 — "the others from Boston" — the details file lists Boston and Portland for the same runs (details:104), and main:355 again says "(Boston)" — name both or say "almost all Boston".
- main:83-84 — "cold loads answered from Boston took a median 1,734 ms against 965 ms from Los Angeles" — sections 3 and 5.11 give the same effect as "1.27 times" (main:358-359, main:594) without relating it to this 1.8 times — add one clause saying the first compares Boston runs with Los Angeles runs and the second compares every run answered partly elsewhere with its cell's median.
- main:409 — "The proxy turns off HTTP/3, which costs 0 to about 300 ms on cold loads" — section 7 lists the same thing as not known, "what the proxy's cold cost is (believed: the loss of HTTP/3)" (main:636-637) — mark the cause as believed in section 3.
- main:316 — "gains most of the warm time" — "warm" is a second name for the semi-warm and repeat loads — use the defined terms.

## Lens 2: nothing is assumed beyond the declared prerequisites

Checked: every term of the Terms section against its first use, and every label, tag and
abbreviation in sections 1 to 8 against the page above it.

- main:71-84 — "(architecture)", "(gap)", "(Cloudflare)" — the kinds tag every item of the verdict, and section 2 says the design "removes gaps of section 5" (main:98), but the kinds are defined only at main:533-536 — add a kinds entry to Terms.
- main:141 — "305 to 363 / about 160 to 200 | 955 to 1,088 / about 530 to 580" — the event page's design figures hold only "if its visible tab renders as match does (not measured)", an assumption stated only in the details file (details:33-34), while section 5.3 says the visible tab's share was not separated — carry the assumption into the sentence under the table.
- main:411-412 — "`phone`'s understatement of a real 150 ms link, about 680 to 840 ms cold, stays derived" — nothing on the page says that `phone` understates a real link, why, or what the figure is a difference between — give one sentence of explanation or move the remark to the details file.
- main:288 — "The token answers 403 for the zone's rules" — the token is introduced only in section 8 (main:657-658) — write "the read-only Cloudflare token used for this assessment".
- main:562 — "kept only in the ledger" — "the ledger" is a label of the work, never defined on the page; likewise "the first validation gate failed and was redesigned" (main:410-411) — drop both from the main document (the details file already has them) and keep "a small check, 5 to 6 requests".
- main:125 — "The floors, observed and derived" — "floor" is used in two headings and never defined — define it in one sentence or title the section by what the table holds.

## Lens 3: the facts that matter, in prose

Checked: each conclusion of sections 1 and 2 for the fact behind it, each owner's choice
for its options, cost and unknowns, and each passage of identifiers and figures for a
sentence saying what they show.

- main:36-38 — "It is the typical visitor's load" — no fact supports that the semi-warm load is typical (no visit data, and the site was measured off-season), yet the recommendation of 2.4.1 and the "semi-warm" column of the 2.2 table rest on it — give the fact, or mark it as believed here and in section 7.
- main:226-227 — "(c) as (b) only when the stored copy is younger than a set age" — option (c) has no time, no cost and no reason it is not recommended, so the choice cannot be made among three options from the page — give (c) one sentence of each, or remove it.
- main:582-584 — "**5.9 Past-season teams reads the full season first.** ... *Gap.*" — the verdict singles out the past-season Teams page as the slowest, 5.9 names a gap behind it, and no change and no owner's choice addresses that gap; its design figures are "not derived" — say in section 2 what is recommended for it (a small first file, or nothing and why), and what change 3 alone is expected to leave.
- main:473 — "11 icon files, 4.3 MB" (also main:511, and "2027 top-100 file, unused" at main:469) — the largest transfer on the page appears only inside two diagrams, with no sentence saying whether it delays content drawn or what it means for the "bandwidth only" requirement — add one sentence in section 5.12 or under change 3.
- main:109-118 — "Seen: 200 requests and six page loads "never appeared in the invocation counts" ... (calibration, "Not seen"). Neither document records an R2 price." — quotations, counts and four document references pile up for two conclusions (site files cost nothing per request; whether a cache hit on a data file is billed is not known) — keep those two sentences and move the quotations and references to the details file.
- main:405-406 — "99% of the derived rise summed over the five" — the derived rise is not given, so the figure cannot be read — give the derived sum or drop the clause.
- main:639 — "the home page in season (two more requests)" — the two requests appear nowhere else in either document — say which requests, or drop the item.

## Lens 4: each thing explained once

The set has one main document and no front door with a document map; with a single main
document there is no ownership to assign, so that is noted, not counted. Checked instead
for an explanation the reader meets more than once on the main page.

- main:244-246 — "a team page reads the index, the part file, `team/{n}`, then the whole season list ... seven request stages" — the team page's request chain is explained in full three times (here, main:496-497 with its diagram, and main:544-548) — keep it in section 5.2 and leave one sentence with a link in the other two places.
- main:228-229 — "(b) about 160 to 200 ms with an open connection (290 to 330 new) ... (a) about 320 to 380 ms (450 to 510 new)" — the same four design figures are stated in the verdict (main:88-89), in section 2.2 (main:144-149) and here — keep the full set in section 2.2 and quote only the headline figure elsewhere.
