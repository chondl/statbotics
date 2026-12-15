# Review 5 of the no-fallbacks design: the four lenses

Reviewed Mon 2026-12-14 (Pacific), as the owner reading
[the no-fallbacks design](2026-12-11-no-fallbacks-design.md) from its first line, opening
[its details file](2026-12-11-no-fallbacks-design-details.md) only where the design links to
it, and [the fallback audit](../research/2026-12-11-fallback-audit/fallback-audit.md) only to
check the design's references to it.

In the findings, "main" is `2026-12-11-no-fallbacks-design.md` and "details" is
`2026-12-11-no-fallbacks-design-details.md`, both in this folder.

The design's references to the audit hold: the counts 32, 14 and 15, the ten patterns, the
item numbers each requirement says it covers, the terms taken "with its meanings", the 13
routes of C10 (ten page routes, the root and the two filtered routes) and the section "What
was not examined" all match the audit.

## Lens 1: the set agrees with itself

Checked: the item tally (43 + 1 + 14 + 3 = 61), the decommissioning step numbers, the ship
each requirement is assigned to, the thresholds (15 min, 20 min, 26 h, 30 s, 51 s, 5 and 10
reports), the Sentry allowances, the icon file counts, the build archive's three ships, the
requirement numbers cited across the two files, and every defined term's later uses.

- details:138 — "go (operator, decommissioning step 7, one release after the switch)" — the main document deletes Google's icon files in step 10 (main:330), and step 7 is the watch of the blob Worker (main:322) — write "decommissioning step 10".
- main:617 — "the blob collection's fix and the corrected scheduled jobs are in place before the seeing ship" — the details file says "The nightly blob collection's fix (F4.9) is in the seeing ship" (details:236), and the change-over lists F11 inside the seeing ship (main:693), while the heading says "fixed before the seeing ship" (main:597) — say in all three places which parts of F11 land before the seeing ship and which in it.
- main:693 — "The seeing ship: F2, F4 (F4.6 included), F5, F6.3's writers, F9, F11, F12, F13, round 1 of the guards, G2 to G5" — the units table puts "F5.6's backend parts" and "G2's rehearsal cases" in the second merge, the failing ship (details:532) — write "F5 except F5.6's backend parts" and "G2 except its rehearsal cases" here and add those two to the failing ship's line (main:697), or move them in the units table.
- main:555 — "Covers M5 to M8 (F5.1 to F5.6 in the details file)" — the details file also has F5.7, the removal of the old `/info` flags (details:212), which the main document states under F4.4 (main:545), so one requirement has two numbers — write "F5.1 to F5.7" and cite F5.7 at main:545.
- details:488 — "the export refuses to build without its four settings" — F5.4 names six settings (details:201-203) — write "its six settings" or drop the count.
- main:279 — "check-prepared fails unless every season up to the newest with any icon file has its 11" — the same requirement says 2021 has no icon files ("for 2002 to 2027 except 2021", main:266), so the rule as written fails on 2021; details:139 repeats "every season's 11" — state the rule with its exception ("every season but 2021").
- main:218 — "Going back is live in about 6 min 15 s, the gate included" — "the gate" is defined as what the five-minute tick calls (main:133), and here it means the test gate (main:117) — write "the test gate included".
- main:499 — "a failed read of the API's table index fails the read; a season the index says has tables, with no file matching, is an error" — "the index" is defined as `manifest.bin` (main:62) and here names the API's table index, a third index beside `manifest.json`; main:295 and main:327 ("the index's list of paths") do not say which index lists the unversioned copies — give the API's one its own name at every use ("the table index"), and at main:295 and main:327 name the index meant.
- details:511 — "one test error from the server, the rig, a page and the proxy Worker" — the main document's change-over and the details file's Sentry row send three, "from the server, the rig and a page" (main:695, details:443) — make the three places name the same senders.
- details:3 — "which defines every term used here" — "the build record", where sixteen verification rows say their evidence is recorded (details:471 and after), is defined in neither file — define the build record once, in the main document's Terms or at details:450.

## Lens 2: nothing is assumed beyond the declared prerequisites

Checked: every term, abbreviation, identifier and label in the main document against the
page above its first use. The set has one main document and no other prerequisite. The
Terms section defines most of what the page uses. These are the ones it does not reach in
time, or at all.

- main:5 — "32 fallbacks that mask a defect, 14 designed degradations and 15 change-over shims" — the opening, "What you are asked to approve" and "What this work fixes" (main:4-51) use "fallback", "masks a defect", "designed degradation", "shim", "blob addresses", "ship", "location table", the bracketed item numbers ("[M32]", main:41) and requirement numbers ("G4, G5", "F13.6", "F10.1") before the Terms section defines them at main:53-168, and no sentence ever says that F and G numbers are requirements — give each a clause at first use in the opening (one sentence can carry the three kinds of item), and add to Terms one sentence on the F and G numbers.
- main:32 — "the tenet's exception for error reports" — "the tenet" is used here and at main:254 with nothing said about it; its name appears first at main:442 and what it requires is never stated on the page — add to Terms one sentence: the tenet is the owner's rule that a page reads only static files served by Cloudflare, with the two filtered tabs as its named exceptions.
- main:94 — "it holds the failure record, the evidence objects and the build archive" — "evidence object" is used here and explained only at main:528-530 — add a clause here ("the evidence objects, the kept copies of TBA answers the code could not read").
- main:239 — "In the failing ship, unit U8 removes" — the unit labels U8 (also main:324, 327) and U7 (main:688) are defined only in the details file's units table — name the unit at first use ("the retirement unit, U8"; "the guards unit, U7").
- main:274 — "the blob collection touches only `v2/` and team parts" — "the blob collection" is never defined in the main document (the details file's sources table calls it the nightly job, details:21), and it recurs at main:617 — add to Terms: the blob collection is the nightly job that deletes prepared files the index no longer names.
- main:579 — "A live copy of a season part or the top-100 file" — the names of particular prepared files ("season part", "the top-100 file", "team parts" at main:274, "icon sheets" at main:270, "the two home files" at main:144) are never defined — add one sentence to Terms listing these prepared files and what each is.
- main:267 — "The daily icon job rewrites a live season's file" — "live season" (also main:599) is never defined, and Terms defines only the current season and the trailing season — add to Terms: a live season is the current season, or the trailing season while its trailing window is open.
- main:345 — "a self-call that never reached the server" — never defined — say what calls what ("the server's call to itself that starts the chained full cycle").
- main:599 — "`ca_team_without_half` fails in production" — an identifier with nothing saying what kind of thing it is — write "the health check `ca_team_without_half`".
- main:688 — "the coordinator fixes the interfaces in code" — "the interfaces" are defined only in the details file ("Interfaces between units"), and on a page about fixing defects "fixes" reads as "repairs" — write "the coordinator writes the interfaces between units into the code, as signatures without bodies" with a link to that section.
- main:694 — "round 1 of the guards" — the rounds (also "round 2", main:698, and "round 3", main:700) are defined only in the details file (details:394-398) — add one sentence under G1: the list empties in three rounds, one with each ship, and what each round ends with.

## Lens 3: the facts that matter, in prose

Checked: each requirement's stated reason, every figure in the main document for a statement
of what it measures, and each passage of paths and identifiers for a sentence saying what it
shows.

- main:239 — "unit U8 removes: the ping route [C9]; ten server page routes and the site router's root [C10]; ..." — F3.1 (main:239-248) is one paragraph of some twenty file names, targets and scripts, the same content as the details table "The way back: what goes and what stays", with no sentence saying what the reader is to conclude — keep one sentence (everything that exists only for the way back goes in the failing ship, the unversioned copies' writing included, and `make smoke` and `make verify-trailing` read through the index) and the link.
- main:265 — "These are the data-URI icon files `icons/{year}/{start}` [C7]: 275 files, 37.8 MB, ..." — F3.5 (main:265-280) mixes the three facts that carry the decision (the R2 copies already exist with the same bytes, nothing deletes them, they can be rebuilt) with paths, sizes, the lifecycle rule and the readers — keep those three facts in three sentences and move the rest to the details file.
- main:40 — "One more (listed teams without a team file [M32]) was fixed before this work." — the audit reports M32 as seen in production, 3,869 of 8,527 teams, so this overturns what the reader of the audit believes, with no fact behind it — add the change that fixed it and the date it was seen fixed.
- main:218 — "Going back is live in about 6 min 15 s, the gate included" — the parts given (a ship of at most 3 min 34 s and a test gate of at most 103 s) sum to about 5 min 17 s, so the reader cannot tell what the figure includes; likewise "about 4 minutes" for the checks is given as "6 minutes less its 90 s wait" (main:217), which is 4 min 30 s — state what each figure is the sum of.
- main:604 — "a run started by hand at 13:37 PT succeeded and opened pull request 96" — the page does not say what pull request 96 changes, whether it is merged, or whether teams 12476 and 7335 are placed by it, which decides whether the open choice below will be asked at all — add one sentence with the pull request's effect on those two teams.
- main:611 — "**Place it by hand** (recommended)" — the recommendation has no reason — add the fact that carries it (for example, that the team then appears in its half's rankings, against appearing in neither).
- main:623 — "A rule alone did not stop fallbacks" — the conclusion that opens Part 2 names no rule and no fact — add the one fact: the tenet already forbade a fallback to the server, and the audit still found 32 masking fallbacks.

## Lens 4: each thing explained once

Checked: the set has one main document, so no mechanism can be owned twice across main
documents; within the main document, each mechanism was checked for a second full
explanation.

- main:20 — "This document holds what is needed to approve the design." — the set has no document map; with one main document and one details file this paragraph serves as one, and nothing follows from its absence — no change needed unless a second main document is added.
- main:391 — "**TBA's answers by kind.** 5xx, a timeout or no answer, and 429, are notes that hold the decision they would have informed; 401 and 403 (a rejected key) are a failure of their own kind; anything else the code cannot read is a failure." — the same rule is stated again in full as F2.1 to F2.3 (main:518-526), so the reader meets it twice — keep it in F2 and leave one sentence here with a link to F2.
