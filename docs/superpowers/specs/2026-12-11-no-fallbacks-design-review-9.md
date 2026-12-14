# Review 9 of the no-fallbacks design (second adversarial reader)

Reviewed Mon 2026-12-14 (Pacific):
[the design](2026-12-11-no-fallbacks-design.md), checked against
[the requirements](2026-12-11-no-fallbacks-design-requirements.md) and
[the details](2026-12-11-no-fallbacks-design-details.md). Every figure in the design was
checked. Those not listed below agree with the two longer files (61, 32, 43, 14, 57,000,
65, 33, 106/18/2, 5,000, 8,640, 140, 25, five images, 7 days, 4 hours, six minutes, two
bad answers, five minutes, the four quoted wordings).

## 1. WRONG (11)

- **"One of nine things Sentry or Cloudflare is believed to do"** and **"Nine facts about
  Sentry and Cloudflare come from documentation and have not been tried … The first deploy
  tests each with a deliberate error from every source."** The requirements list nine
  beliefs, but the first is about Google: "Cloud Run never serves a revision that exits
  before listening". Six concern Sentry, two Cloudflare's storage ("R2 allows one write a
  second to one object", "the Cloudflare token can read and write objects in a private
  bucket fast enough"). The requirements bring back to the owner only "a belief about
  Sentry … fails its test at the seeing ship", and the details say the test errors check
  the Sentry beliefs only. A deliberate error does not test the write rate or Cloud Run.
  Fix: "One of six things Sentry is believed to do" in both places, and "The first deploy
  tests each Sentry one with a deliberate error".
- **"The design keeps well inside it"** (the 5,000 errors). The design's own risk says
  "nobody can say how fast page errors would use the 5,000", and the requirements say "Not
  known: how many visitors the site has". Fix: "The design limits what each fault can
  cost:".
- **"A fault in an API route costs at most 10 errors a day per server process."** The
  requirements: "at most 10 Sentry errors a day for each distinct error from each process".
  Ten distinct faults cost 100, and the server runs up to two instances. Fix: "at most 10
  errors a day per distinct error per server process".
- **"A page fault costs one error per browser per day."** The requirements: "One browser
  sends each distinct error at most once a day and at most 5 reports per page load". Fix:
  "one error per distinct fault per browser per day".
- **"The other seven are inside the pipeline and the deploy tools."** Of the other seven
  (D2, D5, D6, D7, D8, D13, D14), D2 is in the pages ("an event's live address answers 404:
  read through the index"), and D5 is something a visitor meets ("refused avatar uses the
  latest earlier icon"). Fix: "The other seven are not visible as a fault: six inside the
  pipeline and the deploy tools, and a page reading a finished event through the index."
  Or move the older icon into the visitor list and say eight and six.
- **"Nothing can show such a reader; this deletion rests on the 7 days."** Neither file
  says nothing can show a direct reader of Google's bucket. The requirements say only
  "their only remaining reader would be someone asking Google's bucket directly", and the
  details record that an earlier "unsupported claim" about learning these readers was
  removed. Fix: "No check of such readers is made; this deletion rests on the 7 days."
- **"The token needs rights to read and write projects, alerts and monitors; the agent
  says at once if one is missing."** Neither file names the token's rights. The
  requirements say only "one token for it" and that `make sentry-setup` "fails naming
  anything Sentry's interface would not let it set". The owner acts on this sentence, so
  either put the rights into the requirements after checking them against Sentry, or say
  "the agent tells you which rights the token lacks, if any".
- **"A new Sentry account may also start with a trial of the paid plan, which would hide
  the free plan's limits for its first weeks."** In neither file. Add it to the
  requirements' beliefs with its source, or delete it.
- **"It comes down when they are deleted"** (the API page's notice). Neither file says the
  notice is removed. The requirements say only "The seeing ship puts a notice in the API
  page's list of changes". Add the removal to F3.7, or delete the sentence.
- **"The audit found one nightly job killed on each of the three nights from Wed 12-09 to
  Fri 12-11."** The two files hold only "M13 nightly blob collection killed every night".
  The three dates are not in them. Check the dates against the audit, or write "killed
  every night".
- **"It adds no running cost: Sentry's free plan, and a little more of the storage the
  mirror already uses."** Neither file states what the private bucket or the moved build
  archive costs, or that it is nothing. Add one line of backing to the requirements (the
  size against Cloudflare's free allowance), or write "No new paid service: Sentry's free
  plan, and a new bucket in the Cloudflare storage already used; its size has not been
  costed."

## 2. CUT (17)

- Opening, "which state each thing the code must do" and "which hold the tables, the tests
  and the split of the work": delete both clauses. The links are enough.
- "What could come back to you during the build": merge the first two bullets into one,
  "Cloudflare or Sentry allows a setting only in its dashboard (the likeliest: widening
  the server's storage key to cover the new bucket). You set it there." Six bullets become
  five.
- "The date in the second row is written in the visitor's own language and time zone by
  their browser; the example is US English.": delete the paragraph and append "(date in
  the visitor's language and time zone)" to the cell.
- "The measurements made for the earlier page-load work, which time a page from navigation
  to content drawn, must show that time unchanged.": replace with "The page-load
  measurements must show the time to content unchanged."
- "What outside users of the API see", third bullet, "The notice goes up at the first
  deploy.": delete. It is in the visitor table and in the rollout.
- "about 57,000 requests a week through the old API address alone" and, under "Kept", "took
  about 57,000 requests in the week to Mon 12-14": keep the second, and cut the first to
  "The API is the part of the mirror that outside programs use."
- "A job broken at every five-minute run for 30 days costs one error, not 8,640.": delete.
  The sentence before it says the same.
- "That is enough: a broken page breaks for everyone, and one report shows it.": shorten
  to "One report is enough to show a broken page."
- Failure table, row "The failure record cannot be written": delete the row. It is an
  internal rule with no decision in it.
- "The table was rebuilt on Mon 12-14 and still lacks them." and "(asked Mon 12-14)":
  delete both. The next paragraph already says no source places them.
- Retired table, rows for the icon files and the build archive: merge into one row, "Old
  copies of the icon files and of the build archive in Google's storage | Both move to
  Cloudflare's storage first; a lost icon file can be rebuilt | That the new copies are
  complete and in use | For 7 days".
- "New things this work creates go to a private bucket in Cloudflare's storage. The
  pipeline's own working files stay at Google for now, because the pipeline runs there.":
  delete. Nothing to approve.
- "Whoever merges a change deploys it at once, as today. A merge does not deploy by itself:
  doing that from GitHub would hand GitHub the keys to the whole Google and Cloudflare
  accounts.": delete. It changes nothing and describes an option not taken.
- "Behind the pages, four things change: … and an unusable saved state starts a full update
  by itself.": delete the sentence. It is build detail, and the visitor-facing statement
  before it is what matters.
- "The deletions come after the third." (end of the rollout): delete. "What is retired"
  opens with it.
- Section "What is not fixed": merge into "What this work does", item 3, as "43 of the 61
  are fixed or removed, 14 are kept on purpose, one was fixed earlier, and three stay: the
  old API address and redirect, which are in use; one old link, permanent; and events with
  a bad time zone from the data provider, which a data test now reports and an agent
  corrects." Delete the section.
- "The line for every agent's brief" and its quotation: delete. It restates the fallback
  rule in one sentence and decides nothing the rule does not. Change "The four below" to
  "The three below".

No other section can merge without loss.

## 3. STILL MISSING (3)

- **Whether the "one list" of undecided degradations is expected.** The design presents it
  as happening "only if something turns out other than expected", and has the owner decide
  16 degradations (the audit's 14 plus two). But it also says the allowed-fallbacks list is
  "estimated at about 25 entries", and the details expect "7 designed degradations in
  Python" and "about 15 designed degradations in the frontend" plus M27's three sites. The
  details do not say whether the extra entries are further sites of the 16 decided, or new
  degradations the owner must decide. If the second, the owner is certain to be
  interrupted with about nine decisions, and should know that before approving. Add one
  sentence saying which.
- **Which half each of the two teams is placed in.** The design asks the owner to approve
  "placing two California teams by hand" from "a city: Clovis for 12476 and Sunnyvale for
  7335", but names no half, and neither longer file does (F11.1: "both are placed by
  hand"). Clovis is in the middle of the state, so its half is the actual decision. Add
  "12476 to (half), 7335 to NorCal" to the recommended option, and say that an agent
  chooses the half for any later team.
- **A visitor-visible change at the third deploy is not in the visitor table.** The
  requirements, F7.1: "A live copy of a season part or the top-100 file that answers other
  than 200 shows the status line", where today the page quietly reads through the index
  and works. The design's only mention is "Pages stop trying a second address when the
  first misses", in the rollout. Add a row to the table: "A season's team list misses at
  its first address | The page quietly reads a second address | The status line".

## Closing line

Ready to approve from: no, narrowly. The single most important fix is to say whether the
allowed-fallbacks list's "about 25 entries" contains degradations beyond the 16 the owner
is deciding here, because that settles whether approval is the last decision or the first
of two.
