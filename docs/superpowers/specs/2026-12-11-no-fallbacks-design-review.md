# Review: the no-fallbacks design, read as its reader

Reviewed Sat 2026-12-12 (Pacific). The set: the main document,
[the no-fallbacks design](2026-12-11-no-fallbacks-design.md) (814 lines), and its details file,
[the details file](2026-12-11-no-fallbacks-design-details.md) (249 lines). The reader: the
owner, reading the main document once in a browser to approve the design and make three
choices, and afterwards coding agents implementing from it; neither was present when it was
written. Only the two documents were read; no claim was checked against the code.

In the findings, `design.md` stands for `2026-12-11-no-fallbacks-design.md` and `details.md`
for `2026-12-11-no-fallbacks-design-details.md`.

Status: **DONE_WITH_CONCERNS**. The design is thorough and the three choice sections are
close to decidable from the page. Six findings stop approval or would mislead an implementer;
they are listed first.

## Findings that stop approval

1. The audit's twelve terms, its item numbers and its patterns are used throughout and never
   defined on the page (Lens 2, first finding).
2. The approval step cannot test what it says it tests: the revision is created with
   `--no-traffic`, so it takes no traffic whether the belief is right or wrong (Lens 1,
   finding 14).
3. The document asks for more than three decisions, and the introduction names only three
   ("Not decidable from the page", item 1).
4. The record's "one writer per source" claim is contradicted by three sources that several
   runs write (Lens 1, finding 8).
5. Requirements R3.1 to R3.3 do not exist, R3.4 and R8.4 lean on things that exist only
   under choice A option 2, and three pieces of work have no unit (Lens 1, findings 3, 4, 22).
6. The public page points at a TBA key in the source and does not say the key is replaced
   ("Personal and sensitive detail", item 1).

## Lens 1: the set agrees with itself

- design.md:23 — "fixes or removes 43 under the recommended choice A" — choice A is the choice and option 2 is what is recommended (line 480); line 33 repeats it as "The owner's choice A", and the table under "That leaves these" then lists C6 to C11, which are inside the 43 — write "under choice A option 2 (recommended)" and say the C6 to C11 row applies only under option 1.
- details.md:150 — "Under option 1, C6 to C11 move to "not fixed", and 37 are fixed or removed" — details.md:135 and :143 say C7 and C15 are both kept under option 1, which gives 36, and design.md:316 and :326 ("C7 and C15 go at the first ship this lets through") say unconditionally that they go — state C15's fate under option 1 once, correct the tally, and make R8.4's sentence conditional.
- design.md:604 — "Under choice A option 2: the whole-site archive, the `checked_at` and `reads` fields of `builds.json`" — R8.4 (line 323) and R4.4 (line 252, "marks the build checked in the archive") need `reads` and `checked_at` under every option, and R8.4's "the build `make site-reship-previous` would put back" exists only under option 2 — list the two fields as unconditional and word R8.4 for each option.
- design.md:238 — "its section lists each option's requirements. Under every option, R3.4 holds" — choice A's section has no numbered requirements, so R3.1 to R3.3 exist nowhere, while details.md:205 and :206 test "R3 (option 2)" and "R3 (options 2, 3)"; R3.4 also has no unit under option 3 (line 691, "U6 builds nothing for the way back") — number the requirements of each option in choice A's section and give R3.4 a unit.
- design.md:106 — "the one proof changes production" — the same step is "The one step that needs the owner's approval" (569), "the approved step" (641), "the approved calibration" (657, 705) and "the calibration run" (details.md:181), and a second calibration, "the first re-ship as a calibration" (660), sits beside it — give each one name, for example "the start-up calibration" and "the re-ship calibration", and use only those.
- design.md:106 — "The first ship going red" — "the first ship" (also line 342) and "the seeing ship" (349 onward) are one ship under two names — use "the seeing ship" everywhere.
- design.md:36 — "until the coordinator's first step has run" — the coordinator's first step is step 0 (line 674), which fixes interfaces, while the tables are remade later with U3's builder (R11.1 at 348, details.md:246) — say "until the location tables are remade (R11.1)".
- design.md:142 — "A lost race (possible only when the server and a reprocess job run the same source)" — the gate writes `change_seen_at` into a cycle source's object while that cycle writes it (lines 122, 595, 616), and details.md:26, :27 and :29 give `live-copies`, `health-checks` and `tba` several concurrent writers ("met by any run"); "writers of different sources never meet" (138) then proves less than it says — state which sources have more than one writer and that the conditional write and merge carry them, or give each writer its own object.
- design.md:130 — "(`late`, `failed`, `not-finished`, `record-unreadable`, `paused-too-long`)" — `not-finished` is a reason here and a kind in details.md:46, though kinds are "a fixed list" separate from reasons (line 59) — make it one or the other.
- design.md:110 — "Classifying 130 to 180 flagged sites" — G1 (368) counts about 70 + 55 + 5 + 10 = 140, and details.md:164 counts 16 environment reads — give one figure, or say what the range covers.
- design.md:363 — "the list holds only designed degradations" — details.md:170 makes "M27's page catch" a kept entry although M27 masks a defect, and "The list should end near 22 entries" (383) is not reconciled with the 14 designed degradations of line 25 — say M27 is the one exception, and that an entry is a site in the code, of which one degradation may have several.
- design.md:132 — "the caller counts no answer as failing after three tries 10 seconds apart" — the uptime check, also a caller (134), instead fails "twice running" at five-minute intervals (551) — restrict the three-tries rule to `make ship` and `make failure-check`.
- design.md:535 — "If side lists take option 2 or 3, the home files move before the snapshot, which R1.4 already requires" — R1.4 (190) is unconditional, so the condition means nothing, and "follow-on files are written after the index" (68) does not say whether they come before the snapshot — state the order of a cycle's writes once (index, follow-on files, snapshot) and drop the conditional sentence.
- design.md:587 — "If the revision takes traffic, the belief is wrong" — step 1 (576) creates the revision with `--no-traffic`, so it takes none in either case; the only observation that tests the belief is step 2's "the new revision is not ready" — state the pass and fail conditions in terms of the revision's readiness and the tag's address.
- design.md:184 — "the outcome follows its kind under choice B" — "kind" was defined 125 lines earlier as a failure's kind from a fixed list (59); here and at 507 ("by kind of file") it means season data, side list or follow-on file, at 50 it is "a kind of work", and details.md:68 uses it a third way — keep "kind" for failures and name the other "file group" (or similar).
- design.md:49 — "when its probe sees a change" — "probe" is the gate's look at TBA here, the viability probe of an event (215), a page's read of an unknown event (311) and Cloud Run's start-up probe (105) — qualify every use ("the gate's probe", "the viability probe", "the start-up probe") and call the page's read a read.
- design.md:249 — "whose error text holds an R2 host" — "R2" is Cloudflare's storage here and at 280 and 636, and requirement R2 at 207 and in every "R2.n"; likewise "D2, plan decision D18" (312), "D22" (85) and "D8" (787) mix the audit's D items with the page-load plan's decisions, and details.md:188 uses **B**, **D** and **P** for commands beside choice B, D items and P patterns — write "Cloudflare R2" for the storage, prefix plan decisions ("plan D18") every time, and use words for the commands' column.
- design.md:383 — "The work is staged, each stage ending in a stated state" — "stage" is also the command `site_static.py stage` (324) and "the same stage-and-ship path" (461) — call G1's three steps "rounds" or number them as G1.1 to G1.3.
- design.md:360 — "So the guards come first and are mechanical" — "the guards" is the tenet's existing paragraph "The guards:" (74), "the two tests" (63) and loosely all of G1 to G5, two of which are rules — use "the fallback guards" for the two tests and nothing else.
- design.md:450 — "The operator gets a way back" — "the operator" (also 474, 657, 717) and "the owner" may be one person or two roles; the page does not say — define "the operator" once (whoever runs a ship, a person or an agent) or use "the owner".
- design.md:664 — "Each requirement's test, and the command that runs it, is in the details file" — details.md:191 to :229 has no row for R4.2 (a trailing cycle never replaces the current season's results), R6.3's windows and page part, R5.3's comparison of the reprocess job with the helper's list, or R8.2 — add the rows.
- design.md:682 — "U1 Failure record | R4.1 to R4.3" — `make pause-cron`, `make resume-cron` and `make failure-check` (160, 599, 748) belong to R4.1 but live in the Makefile, which U6 owns (details.md:248); R6.3's writer ("Every season-wide file carries its windows", 302) is in no unit's scope (686 lists only R6.2's writer) — assign each to a unit.
- design.md:89 — "Order of work, by risk" — the build order in "Units of work" and "Change-over" differs (the guards are item 8 by risk and land first as U7), and nothing says how the two orders relate — add one sentence: the risk list says where attention goes; the change-over fixes the sequence.

## Lens 2: nothing is assumed beyond the declared prerequisites

- design.md:42 — "The audit's terms keep their meanings: **fallback**, **masks a defect**, **designed degradation**, **change-over shim**, **prepared file**, **the index**, **live copy**, **status line**, **`/info` flags**, **the way back**, **the ship check** and **check-prepared**, and its item numbers and patterns" — twelve terms, 61 item numbers and ten patterns are defined only in another document the reader is not told to read first; patterns appear bare ("P2, P3, P8" at 93; P9 never appears, P10 only at 329) — give each term one sentence here and add a ten-row table of patterns with one line each.
- design.md:32 — "The zone comes from TBA" — TBA is expanded at line 47 — expand at first use.
- design.md:36 — "the coordinator's first step" — "the coordinator" is never defined (a person, the owner, or the orchestrating agent) — define it in "Terms".
- design.md:13 — "Units branch from that commit" — "unit", and "U6" and "U8" at 450, are used before "Units of work" (672) — define "unit" in "Terms" with a link.
- design.md:349 — "before the seeing ship" — "the seeing ship", "the one-address ship" (320) and "the failing ship" are defined only at 702 to 709 — define the three ships in "Terms" or move "Change-over" before Part 1.
- design.md:77 — "The three checks run inside `make ship`" — the three are named only at 251 — name them here.
- design.md:239 — "the declared list names every file and field the previous build reads (`older_builds`)" — "the declared list" is defined at 401, "the previous build" at 458 and only under option 2, `older_builds` never; "a retained build" (325) never — define each in "Terms".
- design.md:100 — "the rehearsal must inject each failure" — "the rehearsal" is never defined in the main document (the test's file name is only in details.md:193) — one sentence in "Terms".
- design.md:116 — "snapshot states" — "snapshot" is never defined, and "the full `manifest.json` map" (439) may or may not be "the index" — define "snapshot", and say whether `manifest.json` is the index.
- design.md:163 — "The watcher is never paused" — "the watcher" is not defined (the failure check, or choice C's uptime check) — name the thing.
- design.md:636 — "the copy record could keep an older version" — "the copy record" appears nowhere else — define or reword.
- design.md:37 — "place a California district team in a half" — this and the following are never defined: `chain_pending` (123), "the sweep" (156), "trailing cycle" and "the trailing window" (229, 247), "windows" (302), `hist_epoch` and "epoch" (300), "settled event" (265), "the EPA seed" (197), "the second address" (108), "the data address" (263), "the rig" (685), "the module flags" (245, apparently the `/info` flags), "baseline entry" (384) — one sentence each at first use.
- design.md:778 — "Code 1", "Systems 3" — labels that mean something only to whoever read the two reviews of a draft the reader never saw; "and the reviews" (93) likewise — see "History" below: the section moves out.
- design.md:755 — "`building-a-feature`, `designing-a-feature`, the code review brief" — names of things outside the repository that the implementing agents cannot see — say what is to be done in one sentence, or drop.

## Lens 3: the facts that matter, in prose

- design.md:13 — "and removes Google Analytics" — supports no conclusion in this document — cut.
- design.md:442 — "The old blob address it reads had 0 Worker invocations in 8 minutes of a ship check on Fri 12-11" — a figure with no statement of what it shows (that nobody reads the address? eight minutes cannot show that) — say what it is evidence of, or cut.
- design.md:291 — "`mirror_mode()`'s `"off"` and the `if backend is None` returns in `site_store.py`, `require_service_mirror_mode` and `SERVICE_R2_MIRROR`, ..." — identifiers pile up — keep "Production has no mode with the R2 mirror off, and the parts built for it go" and move the list to the details file.
- design.md:364 — "The guards flag a Python `except` whose body never raises and a TypeScript `catch` or `.catch(` handler ..." — with 393 to 398 ("What no text rule can see"), two passages of syntax shapes and counts — keep one sentence each (what is flagged; what cannot be seen and that G2 and G5 cover it) and move the shapes to the details file's "counts and stages".
- design.md:609 — "# backend/src/failures/__init__.py" — the interface block and the JSON shape (607 to 630) are for implementers, not for approval — move to the details file with a link.
- design.md:268 — "It adds seconds to a ship" — a conclusion with no measurement or estimate behind it — give the count of requests it makes, or say it is believed.
- design.md:272 — "Today the blob collection's deadline is 180 s, two jobs go through the legacy Cloudflare alias, and one goes to an older address" — the code as built, inside a requirement — move to "Differences from the code as built" (it is already in details.md:182).
- design.md:223 — "or 48 hours after the event's end" — a figure with no reason; "three tries 10 seconds apart" (132) likewise — give each its reason in a clause, as the 20 minutes and the six hours have.
- design.md:338 — ""Could not update this page's data. Showing a copy from Fri 12-11 19:41."" — a visitor-facing sentence to approve, without saying whose time zone the time is in — state it (the visitor's).

## Lens 4: each thing explained once

- The set has no document map. With one main document and one details file the need is small; the main document's third paragraph (16 to 19) serves, but it does not say which tables the details file owns versus repeats.
- design.md:166 — "Nothing secret or raw leaves the service" — the same rule is stated again in R4.3 (248), in "Security" (654) and in details.md:36 — keep the paragraph at 166 and let the others cite it.
- design.md:120 — "`cycle-current` is late when a change seen 20 minutes ago has no cycle finished since (two ticks, the longest full cycle of 6 minutes, and margin)" — restates details.md:20, which calls itself "the one place they are defined" — keep the principle (last successful finish, change seen) and one example figure; link to the table for the rest.
- design.md:437 — "Six pieces keep it working: ..." — C6 to C11 are enumerated here, again at 471 to 474, and in details.md:134 to :139 — keep the list at 437 and make 471 "U8 removes the six pieces above, keeping the two filtered routes and every renderer".
- design.md:134 — "Every pipeline route runs off the event loop" — said four times (134, 269, 351, 703); "No refresh is lost" (720) repeats R1.4 (190) — state once, cite elsewhere.
- design.md:634 — the table "Outside systems: what this rests on" — seven of its ten rows restate details.md:178 to :184 — keep in the main document only the rows a choice rests on (exit before listening; uptime alerting uncharged; reads fail briefly) and link.
- design.md:679 — the units table — restated with files in details.md:240 to :249, and lines 690 to 693 repeat what each choice section already says about units — one table, in the details file.

## Not decidable or approvable from the page alone

1. **How many decisions there are.** Line 9 says "Three choices are the owner's". The page also asks for: approval of a step that changes production (569); approval of the exact wording of a firm rule and two standing texts (408 to 429); five new operator steps (657 to 660); a notification channel (758); edits to user-level skills (755); and possibly a later decision on teams that cannot be placed (36) or on conditions R11.4 finds (355). Nothing gathers these. Add, at the top, a short list "What the owner decides and does", each item linked to its section, and put the three choice sections before Part 1 (they begin at line 431).
2. **Choice A** (431). Missing: how long a re-ship takes under option 2 and a fix-forward `make ship` under option 3, which is the whole difference a visitor sees; how many archived builds are kept and for how long (12 MB each, no retention stated); what option 1 costs at each ship and each month. "Whether `statbotics-web-pp` still answers" (485) is left unknown though one read-only request would settle it. "That part is smaller than first said" (481) refers to a draft the reader did not see.
3. **Choice B** (489). "Option 1" is not selectable (510: "not possible for the reads above") and the table starts at option 2: drop it from the options and keep it as the sentence at 492. For follow-on files two of three options are "not applicable", so there is no choice there: say so. Whether "up to 35 s longer" (515) is per cycle or per failing read is not said. The section says the choice "can be revisited with the figure" (539) but not whether it may simply be made after the seeing ship; line 686 implies it may. Say so plainly.
4. **Choice C** (541). Option 1 is not exclusive of the others (`make ship` asks under every option): say options 2 and 3 are additions. Not said: who creates the uptime check and channel (U6 or the owner), whether a ship's roll or a rebuild's pause makes it mail, and what the mail contains.
5. **The approval step** (569). The pass and fail conditions are wrong as written (Lens 1, finding 14). Not said: what happens to R5.2 if the step is not approved; that the undo itself creates a new revision and moves all traffic to it.
6. **The terms** (42). Without the audit open, the "Not fixed" table, the order of work and every requirement heading use undefined words (Lens 2, first finding).
7. **The firm rule's scope** (410). "A degradation ... is the owner's decision, written in the design document" does not say what an agent does when it meets one mid-fix (stop and ask, presumably): the owner is approving a rule whose operative step is missing.

## History told outside the choice sections and the differences section

- design.md:3 — "Written Fri 2026-12-11 (Pacific) from ... and revised the same night after two adversarial reviews" — keep the date and the link to the audit; cut the revision history.
- design.md:360 — "The tenet already said "no fallback", and an agent still wrote one" — history used as a reason; acceptable if kept to this one sentence, otherwise "A rule alone did not prevent fallbacks, so the guards are mechanical".
- design.md:233 — "Nothing in M14 to M17 waits for later evidence" — answers a position from an earlier draft — cut, or state positively.
- design.md:272 — "Today the blob collection's deadline is 180 s ..." — move to the differences section (Lens 3).
- design.md:93 — "Today a cycle that dies, a self-call that never arrives or a stalled service records nothing" — code as built, in the order of work; tolerable as the reason for the risk, but the same fact belongs in the differences section, where it is absent.
- design.md:244 — "`/info` shows the record in place of the module flags" — "in place of" is a difference; the requirement is "`/info` shows the record".
- design.md:769 to 814 — the whole section "Adversarial review (folded in)" — a table of findings against a first draft and a paragraph of proposals "Not taken as proposed" (rejected options), with history inside it ("Choice C, rewritten" at 798; "Route, target and package named after the failure check" at 790) — move the section to the details file or to the two review files; leave one sentence with the two links.
- design.md:762 — "M32 (fixed at `8f67bc0`)" — status, said three times (12, 23, 762); once is enough.

## What to move or cut so the main document reads in one sitting

The main document is 814 lines. The moves below lose no decision and no requirement and
bring it to roughly 540 lines; every moved passage leaves one sentence and a link.

| Lines | What | Where | About |
|---|---|---|---|
| 769 to 814 | "Adversarial review (folded in)" | details file, last section | 44 |
| 607 to 630 | the interface block and the JSON shape | details file, "Units of work" | 22 |
| 632 to 649 | outside-systems table, all but three rows | details file, beside the fakes | 8 |
| 672 to 693 | units table and the per-choice unit notes | details file, merged with the files table | 20 |
| 137 to 152 | "Writing the record" and "When the record cannot be written or read" | details file, "How failures are seen"; keep two sentences | 12 |
| 363 to 400 | G1's flagged shapes, counts, estimates and "What no text rule can see" | details file, "counts and stages"; keep the three classes and the pinned counts | 22 |
| 401 to 406 | G2's awkward cases | details file | 3 |
| 242 to 294 | R4.6 to R4.10 and R5 as numbered bullets | details file, new section "Requirements"; keep one outcome paragraph per group | 40 |
| 316 to 333 | R8 and R9 as numbered bullets | the same | 14 |
| 351 to 356 | R11.2 to R11.4 | the same; they repeat R4.9, R4.10 and the change-over | 5 |
| 651 to 660 | "Security, the tenet, and new operator steps": cut the two bullets that repeat 166 and R5.5; the operator steps go into the top list of what the owner does | cut and merge | 6 |
| 723 to 751 | "Differences from the code as built" | stays (it is the worklist), but as the last section | 0 |

Keep in the main document, numbered: R1 (all), R2.1 to R2.3, R4.1 to R4.5, R6, R7, R10 and
R11.1, because each changes what a visitor or the owner sees. A requirement moved to the
details file keeps its number, and the main document's group paragraph cites the range, so
the implementing agents lose nothing; the details file's first line must then say that it
holds requirements, not only tables.

Order for one sitting: summary and what the owner decides; terms; the three choices; the
approval step; how failures are seen; Part 1; Part 2; change-over; the rest.

## Personal and sensitive detail (the repository is public)

1. design.md:290 — "The TBA key written in the backend's source is removed" (also 654, 740 "`AUTH_KEY` leaves `src/tba/main.py`") — the page tells a public reader where a key is, and removing it from the source leaves it in the history; the design does not say the key is replaced. If the key is the mirror's own, add its replacement as a requirement and an operator step; if it is upstream's published key, say so.
2. design.md:755 — "The owner's user-level skills that write build and review briefs" — describes the owner's private setup; not needed by any reader of the repository — cut or move to the owner's own notes.
3. design.md:551 — "mails the owner" and 758 "a notification channel to the owner" — no address is given, which is right; keep it so when U6 writes the uptime check (the address must not land in a committed file).
4. design.md:162 — "the longest rebuild seen took 2 hours 28 minutes on Fri 12-11", with details.md:179 and :182 ("Fri 12-11 23:03 to 23:20", "paused at Fri 12-11 23:18") — clock times of one person's late-evening work; harmless as evidence dates, but the dates alone would serve.
5. design.md:528 — "the whole of an event weekend if nobody is reachable" and 545 "nobody may ship for days" — say publicly when the site is unattended; low risk, noted for the owner's judgement.
6. No name, e-mail address, home location or private host name appears. Team numbers 12476 and 7335 (345) are public teams. The bucket, service and region names (139, 576) are already public in the repository's `CLAUDE.md`.

## Counts

Lens 1: 23 findings. Lens 2: 14. Lens 3: 9. Lens 4: 7 (including the missing map). Beyond
the lenses: 7 items not decidable from the page, 8 passages of history, 12 moves or cuts,
6 notes on personal or sensitive detail.
