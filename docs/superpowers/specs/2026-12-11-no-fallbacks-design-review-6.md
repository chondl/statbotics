# Review 6 of the no-fallbacks design: the four lenses

Reviewed Mon 2026-12-14 (Pacific), reading as the owner who decides whether to approve the
design and was not present when it was written.

Documents read:

- main: `docs/superpowers/specs/2026-12-11-no-fallbacks-design.md` ("main" below)
- details: `docs/superpowers/specs/2026-12-11-no-fallbacks-design-details.md` ("details" below)
- research, only to check the design's references to it:
  `docs/superpowers/research/2026-12-11-fallback-audit/fallback-audit.md` ("audit" below)

Findings: Lens 1, 11. Lens 2, 7. Lens 3, 6. Lens 4, pass.

## Lens 1: the set agrees with itself

Checked and found to agree: the 61 items and their split (32, 14, 15) against the audit; the
tally 43 + 1 + 14 + 3 = 61 in main and details; every M, D and C item against a requirement;
the pattern numbers P1 to P10 against the audit; "seven things", "ten ordered steps", "six
neighbours", "four conditions", "six settings"; the three irreversible decommissioning steps;
the lateness thresholds (15 min, 20 min, 26 h); the failure check's four reasons; the Sentry
allowances; 8,640 ticks a month; the 275 icon files; the request counts of the old addresses;
the ship times and the 6 min 15 s for going back; the build archive's three ships against
the state table; the three rounds against the three ships; about 140 flagged sites and a
list near 25 entries against the details' counts.

- main:570 — "production has no mode with the mirror off, nor its change-over tools" — "the mirror" is the whole site everywhere else on the page ("the mirror's own failure check", "Sentry being down must not stop the mirror"), and here it is the copying of prepared files to R2, so the sentence reads as "production cannot be switched off" — name the second thing "the R2 mirror", as details:240 does, and define it in one sentence at this use.
- main:386 — "A failure stays visible for its source's window after it last occurred" — "window" already names three other things on the page (the trailing window at main:150, the unsettled Windows at main:161, the pause window at main:391), and this fourth one, the sources table's column "A failure stays visible for", is not defined in main — say "for the time its source's row gives" with the link to the sources table, or give the column a name of its own and define it in Terms.
- main:50 — "F4.8 adds the check that every listed team has its file" — F4.8 (details:206) lists `teams/all`, `events/all`, a settled event's file, `team/{n}/{year}`, Noteworthy, Upcoming and the home files, and does not name `team/{n}`, the file M32 is about and the one the audit says check-prepared lacks — add `team/{n}` to F4.8's list, or cite the requirement that does check it (G2).
- main:598 — "shims whose transition is over go after a read of every season confirms it [C1 to C5, C14]" — C4 is not confirmed by any read: F8.2 (details:256) removes it at the one-address ship, and the audit's C4 row says its transition is "ongoing for returning visitors", so no stated fact says why it may go — take C4 out of the bracket and give its own reason in one sentence (what a returning visitor with `v6_` entries meets after the removal).
- main:767 — "The failure record and the evidence objects move out of a publicly readable bucket into the private bucket" — both are new with this work (main:110-112, details' "New entities"), so nothing of them is in a public bucket today, and only the build archive moves — say that the failure record and the evidence objects are created in the private bucket and that the build archive moves there out of Google's publicly readable bucket.
- main:765 — "the project is set not to store it" — no requirement and no line of "The operator's steps" (main:735-749) sets this, and the same is true of F13.8's export of Worker logs to Sentry (main:468), which names nobody who turns it on — add each to the operator's steps with who does it, or to the requirement that owns it.
- main:443 — "Nothing of the page collector loads or runs before the page's content is drawn" — the next sentence, "An error that happens earlier is kept and sent once the collector has loaded", needs something that runs early to keep the error, and the exception's exact wording at main:458 repeats "loads after the page's content is drawn" — say what does run before content (for example a few lines in the page that only store the error) and word the condition and the exception to allow exactly that.
- main:289 — "a lost file can be rebuilt by the icon job or a season's reprocess" — the same daily job is "the icon job" here and in F3.6, "the daily icon update" in the sources table (details:24) and "the daily icon job" at details:169, and Terms defines the sweep and the blob collection but not this one — pick one name, define it in Terms beside the sweep, and use it in both files.
- main:390 — "Pausing for a rebuild" — "rebuild" (also main:183, "whoever runs a ship or a rebuild") and "reprocess" (main:172 "a reprocess job", main:289, main:388 "until that season next reprocesses successfully") name the same operator-run work, and neither is defined in Terms — choose one word, define it once in Terms with its command (`make reprocess-year`), and use it throughout.
- details:19 — "two ticks, the longest full cycle of 6 min, and margin" — details:106 gives a full trailing cycle of 464 s (7 min 44 s), and `cycle-trailing` takes the same 20-minute rule, so the longest full cycle is not 6 minutes — state the figure per season (current 4 to 6 min, trailing 464 s) and show that the 20 minutes still holds for the trailing one.
- main:23 — "G1 to G5 are the guards" — "guards" names the five requirements here, while "the fallback guards" (main:181) are two tests, and "round 1 of the guards" (main:715) and "the guards unit" (main:710) lean on one or the other without saying which — keep "the fallback guards" for the two tests only and call G1 to G5 by another name ("the prevention requirements", say), then write "round 1 of the classification".

## Lens 2: nothing is assumed beyond the declared prerequisites

The set has one main document and no other prerequisite, so every term must be given on the
page. Checked: the introduction declares that Terms defines the names used below, and Terms
does define the store, release, pipeline, Sentry and build terms before the body uses them;
inline definitions at first use were accepted (health check, event correction table,
evidence objects, table index, `/info` flag).

- main:461 — "the usual way round them is a Worker of one's own, which the tenet forbids" — the definition of the tenet at main:80-83 gives only "a page reads only static files … and never asks the mirror's server" and its two exceptions, and leaves out the clause that no Cloudflare Worker runs on a request a page makes — add that clause to the definition in Terms.
- main:49 — "the page-load work's third ship on Fri 12-11" — "the page-load work" is used here, and again at main:211, main:237 and main:444 ("the page-load work's harness"), with no sentence saying what it was; the only pointer is the plan link at main:89 — define it in one sentence at this first use (the earlier project that moved pages to static files, shipped Fri 12-11) and say in a clause what its harness measures.
- main:701 — "Settings, then the seeing ship going red, then pages that default" — "the seeing ship going red" is defined nowhere, and a reader cannot tell which requirement it stands for — name the requirement (F4.4, the ship failing when a check fails, if that is the meaning).
- main:748 — "After the failing ship: `make cleanup-policy` (F3.1)" — F3.1 in main (main:263-267) does not mention a cleanup policy; what the command does is only in details:130 and details:193, yet this list is one of the four things the owner approves — add a clause here saying what it does (it applies the image cleanup policy without the old frontend's rule).
- main:165 — "the follow-on files (the two home files, the live copies, the icon files)" — "the icon files" is used here and defined only at main:284 (F3.5), while Terms defines "icon sheet" and not this — move the one-sentence definition of the icon files into Terms beside "icon sheet".
- main:160 — "which the next partial cycle starts from" — "partial cycle" and "full cycle" (main:154, main:561, F4.6) carry the snapshot requirement and the lateness rule, and neither is defined — add one sentence to the definition of a cycle saying what each is.
- main:772 — "Cloudflare zone settings; the gate's call through Cloudflare" — "the gate's call through Cloudflare" is named nowhere else on the page, so the reader cannot tell what is being left out of scope — say in a clause what the call is and why it might have been in scope, or drop the item.

## Lens 3: the facts that matter, in prose

Checked: each figure in "Measured time", F3.5, F3.7, F13 and the not-fixed table for a
statement of what it measures; each decommissioning step for the fact that makes it safe;
each requirement stated by range for a sentence saying what the range does. The
decommissioning's commands were accepted as the thing the owner is asked to approve.

- main:298 — "After this work they would serve only files that no longer change, and the old one took one request in the seven days to Mon 12-14" — the page gives traffic for the old blob address only; that the traffic of `blobs-statbotics.popcornpenguins.com` is not known (details:478: the token for that zone cannot read its analytics) is in the details file alone, and decommissioning step 7 shows only "no request from a page of the site", not that no outside reader uses it — say in F3.7 that the newer address's use is not known and that the notice and its date stand in for the measurement, so the owner approves the irreversible step 8 knowing it.
- main:743 — "`make schedule` once and `make resume-cron` (F4.10)" — the page never says what is wrong with the scheduled jobs today or whether they are paused; the facts are in details:476 and details:583-585 (the blob collection's deadline is 180 s, three jobs call older addresses, `deploy.sh` creates four of the five, all five were paused at one moment on Fri 12-11) — add one sentence under F11 or F4 giving those facts and the jobs' state now.
- main:238 — "The checks took about 4 min 30 s after (the ship check's 6 minutes less its 90 s wait)" — "the checks" is defined at main:132 as the ship check, check-prepared and the failure check, but the figure is the ship check alone; no time is given for the other two — say "the ship check took", and give check-prepared's time or say it is not measured.
- main:714 — "The seeing ship: F2, F4 (F4.6 included), F5 except F5.6's backend parts, F6.3's writers, F9, F11.2, F12, F13, round 1 of the guards, G2 except its rehearsal cases, G3 to G5" — steps 2 to 4 of the change-over are lists of requirement numbers, some (F5.6's backend parts, F8.1 to F8.3, F11.2) stated only in the details file, with no sentence saying what each ship changes for a visitor or an operator — move the number lists to the details file and leave one sentence per ship with what it turns on and what must be true before the next.
- main:519 — "Calls to the stores are retried a bounded number of times, then fail" — the facts that follow cover R2 (five tries) and the API's tables (5, 10 and 20 s), and nothing is said of Google's storage, which holds `manifest.json` and the snapshots and is one of "the stores" — add the one fact (what the Google client retries today, or that this work sets it).
- main:280 — "Only site builds older than build `DEIkw-IAEQy8sVABxMlKz` read that file" — the identifier carries no date, so the reader cannot tell how much later than the rest `team_to_events` goes — give the date that build shipped, or the date the last older build leaves `builds.json`.

## Lens 4: each thing explained once

Lens 4: pass. The set has one main document, so no mechanism, table or list can be owned
twice. There is no separate front door with a document map; the main document serves as the
front door, and its second paragraph (main:26-31) lists what the details file holds, which
matched the details file's sections one for one. Each table checked (sources, kinds,
snapshot states, the state table, what goes and stays, the 61 items, units, verification)
appears once, in the details file, and is linked from main by a gist. The repetition
between main "Pausing for a rebuild" (main:390-395) and details "F4.1's rig part"
(details:214-218) is main to details, which this lens does not cover.
