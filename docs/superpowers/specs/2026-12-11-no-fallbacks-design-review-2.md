# No-fallbacks design: second reader's review

Second and last check of [the no-fallbacks design](2026-12-11-no-fallbacks-design.md) (main)
and [its details file](2026-12-11-no-fallbacks-design-details.md) (details), read once as the
owner who approves the design and makes three choices, then as a coding agent who implements
from it. Only what still blocks that reader is listed. Nothing was edited.

Checked and found in agreement: the item counts (32, 14, 15, 61; 43 and 36 fixed or removed;
ten not fixed under choice A option 1), the retry figures (5, 10, 20 s, 35 s), the uptime
check's call count (about 26,000 a month), the lateness thresholds in both files, the five
scheduled jobs, and every relative link (all resolve). No personal detail was found: the mail
address is kept out of the repository, and the names that appear are public hosts, buckets and
team numbers.

## Lens 1: the set agrees with itself

- main:330 and details:109 — "`make pause-cron` writes a pause note ... `make resume-cron` deletes it" — the rig's `pause-cron` and `resume-cron` as built pause and resume the five Cloud Scheduler jobs, and neither file says whether they still do; main:623 says only that they "handle the pause note", while main:29 and main:566 ask the operator to "resume the schedulers" without naming a command — state that the two targets pause and resume the jobs and also write and delete the pause note (or that they no longer touch the jobs, and what then keeps a tick from racing a rebuild), and name the command for "resume the schedulers".
- main:66 — "**The way back** is the old frontend service `statbotics-web-pp`" — the term is also used for any means of returning to an earlier site: main:417 "the way back's command" (which under choice A option 2 must be `make site-reship-previous`, and under option 3 does not exist), main:582 "takes the way back of choice A", main:597 "a way back for the server or for data" — keep "the way back" for the old service, give the general thing its own term, and say in F4.4 what `make ship` prints under each option of choice A.
- main:348 and main:124 — "prepared files and the index, the home files, the live copies, the snapshot last" — the two home files are side lists under choice B, yet they are written after the index; under options 1 and 2 ("Nothing of the cycle is published", main:215) a home-file failure after the index is written cannot have that outcome, and M21 (details:193, a write failure) is sent to choice B, which main:197 defines for failed reads only — say which outcome a failed home-file read and a failed home-file write have under each option, or class the home files as follow-on files.
- main:174 against details:146 and details:233 — "unit U8 removes the six pieces" — the data-URI icon files [C7] are one of the six pieces U8 removes after the re-ship calibration (F3.7), but F8.4 and the item table say C7 goes "at the first ship [`site_static.py`] lets through"; the two conditions differ — give C7 one requirement and one condition.
- main:15 against details:403 — "how the two adversarial reviews of a draft were answered" — the details file says "Three reviews" — correct the count on the main page.
- main:31 and main:593 against main:436-439 — "replace the key for The Blue Alliance (F5.5)" — F5.5 replaces the key only if the server's secret holds the same key as the source; the operator step and the Security line say it is replaced in every case — make the three places agree.
- main:218 against details:118 — "the setting `PUBLISH_READ_RETRY_S`" — F5.1 lists the tunables read through `settings.py` and this one is not among them — add it to F5.1, marked as present under choice B option 2.
- main:499-500 against details:263-264 — "the list should end near 22 entries" — 22 is the sum of the designed degradations (7 and 15); the three M27 sites are also kept "as the one exception", and neither file says whether they are entries on the allowed-fallbacks list (which would make about 25, and would contradict "the list holds only designed degradations") or are passed by the fallback guards some other way — say how the frontend fallback guard lets M27's three sites through.

## Lens 2: nothing is assumed beyond the declared prerequisites

- main:33 — "Whether any team that cannot be placed in a California half after F11.1 should stay unplaced" — this decision cannot be made from the page: "California half" (and "location table", "Census table" at main:479-480) is never defined, no team is known to be in that state, and nothing says what "stay unplaced" would mean for the health check `ca_team_without_half`, which would keep failing and keep the seeing ship red (F11.1 also makes the builder fail on such a team) — define a half in Terms, and either remove item 7 until a team is named, or state what happens to the builder, the health check and the build under each answer.
- main:32 and main:173 — "under choice A option 2, the re-ship calibration" — the owner is asked to approve an operator step whose only description is "(the first re-ship, run right after a ship and checked)": no steps, no pass condition, no statement of how production returns to the new build afterwards, and no statement of which ship it follows, given that no build is marked checked before the seeing ship, so the first "previous build" exists only after two checked ships — write it out as the start-up calibration is written (steps, pass, what follows if it fails, the return), in choice A.
- main:159-165 — "Each ship archives its whole site ... kept by the archive's rule for script files" — "the archive" is used throughout choice A option 2, F3.6, F4.4 and F8.4 and is never defined (what it is, where it is kept, that `builds.json` is its list of builds, details:316) — add it to Terms.
- main:482 and main:30 — "the operator confirms the weekly workflow that remakes them is switched on" — the weekly location workflow is not defined (what runs it and where it is switched on), and it is recurring work with no source in the sources table, so its failure is seen by nothing, which is the defect this design exists to remove — say what it is and where to confirm it, and either give it a source or say why it has none.
- main:22 and main:29 — "until the seeing ship has measured how often reads fail" — "the seeing ship" (and "the re-ship calibration", "California half") is used in the list of decisions before Terms defines it — add a gloss of a few words at first use, or move the list below Terms.
- main:47 — "a person corrects it with an event override" — "event override" is not defined anywhere in the set, and the row is the whole case for leaving M27 unfixed — say in one sentence what an event override is and where it is made.
- main:539 and main:536 — "plan D22, narrowed to events" and "page-load plan, interface 3.2" — the owner is asked to approve an amendment to a decision the page neither states nor links; main:74 explains the notation but gives no link to the page-load plan — state D22 in one sentence and link the plan.
- main:219 and main:388 — "holding the pipeline lock that long"; "the viability probe" — neither term is defined, and the first is the stated cost of choice B option 2 (the reader cannot tell what waits behind the lock) — define both in Terms, and say what a held lock delays.

## Lens 3: the facts that matter, in prose

- main:237-239 and main:590 — "The choice can wait until the seeing ship has recorded how often these reads fail" — nothing says how the owner reads that figure: a failure stays in the failure record for its source's window (1 h for a cycle, details:19), so the record cannot give a count over days — say where the count comes from (a query of the server's log, or a counter the record keeps), and which unit builds it.
- main:263-266 — "**Option 3: add a log-based alert**" — choice C option 3 has no unit of work, no command and no test (U6 is given only "choice C option 2: `make failure-alert`", details:396); and under option 2, `make failure-alert` has no requirement number and no row in Verification — give the uptime check a requirement and a test (the rig's fake commands suffice), and either give option 3 its work or say it is offered without a design.
- details:146 and details:241 — "`team_to_events` [C15] go at the first ship it lets through" — no unit removes it: F8.4 belongs to U6, which owns no pipeline file, U8 (which owns `icons.py` for C7) runs only for the six pieces, and U2's scope lists only "F8.1 and F8.3's deletions" — name the unit that deletes C7 and C15 under F8.4, and when.
- details:354 — "F3.7, F3.8 ... 'the site router serves only the two filtered routes'; the fallback guards" — of the six pieces only the routes [C10] have a test; the second write of each file [C6], the icon files [C7], the layout rule [C8] and the ping route [C9] have none, and removing the Cloud Run service `statbotics-web-pp` [C11] is a production action that appears in no operator step of main:29-32 — add a rehearsal check that no unversioned copy or data-URI icon file is written, and list the service's removal among the operator steps (or say the service stays).
- details:359 — "F4.5 | ... 'a tick whose gate probe or sync failed answers 5xx' ... 'a failed reprocess answers 5xx'" — F4.5 also requires the blob collection, the team refresh and the icon update to answer an error when they failed, and no test names them; likewise F6.3's "the page reads such an event every minute" (main:449) has no test — add them to Verification.
- main:560-577 — "**The failing ship.** ... the publish path's failure handling and the page changes other than F7.1" — the change-over assigns no ship to F2 (TBA's answers, unit U3), which the order of work ranks third in risk, nor to F10 — name the ship each belongs to.
- details:392 against details:398 — "the three `CLAUDE.md`" (U7) and "`frontend/**` except ..." (U5) — `frontend/CLAUDE.md` has two owners, against "each file below has one owner" (details:387), and G5's edit to `DEPLOY.md` §2 falls in a file U6 owns — except `frontend/CLAUDE.md` from U5, and say which unit makes the `DEPLOY.md` edit.

## Lens 4: each thing explained once

Lens 4: pass. The set has one main document; its second paragraph serves as the document map
and says what the details file owns. Checked: the sources table, the kinds, the snapshot's
states, the 61-item table and the fallback guards' rounds each appear once, in the details
file, with a gist and a link on the main page; F3 is stated once, in choice A, and its section
points there. "How the reviews of a draft were answered" (details:401-437), with its proposals
not taken, is history kept in one separate section of the details file, outside the main
page's flow.

## History outside the choice sections

None found on the main page that blocks. The statements of present state (two teams failing
`ca_team_without_half`, the drifted scheduled jobs) are either in a choice section, in
"Differences from the code as built", or are the fact a requirement rests on.
