# No fallbacks, revision 3: outside-systems and failure-modes review

Review of [the design](2026-12-11-no-fallbacks-design.md) and
[the details file](2026-12-11-no-fallbacks-design-details.md) at `de78672` on `spec/no-fallbacks`,
read against the rig (`Makefile`, `deploy.sh`, `DEPLOY.md`, `DATA-REFRESH.md`), the three
ship records, the [API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md),
and read-only reads of production made on Sat 12-12 between 08:40 and 09:00 PT (`gcloud` list,
describe and logging reads; Cloudflare GETs; GitHub GETs). Nothing was changed anywhere.

The defects are ordered most serious first. Each gives where it is in the spec, the evidence,
and the smallest fix.

## Defects

### 1. A rollback depends on the production server answering, and it is needed most when the server does not answer

**Where.** F12.7 ("`make ship`, before it builds, compares it with the declared list at the commit
production reports (`/info`)"); F12.2 (the ship reads `/info` after the upload); F12.5 (rollback
is a plain `make ship`).

**Evidence.** `backend/CLAUDE.md`, "Gotchas … Fri 2026-12-11": "`/info` does not answer while the
server runs a rebuild (one process)". The [API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md)
records a ten-minute stall on Fri 12-11 20:30 to 20:41 PT in which no request was answered.
F4.9 aims to keep the server answering while a pipeline runs. But a release bad enough to
roll back can break exactly that. Then `/info` hangs, the pre-build check cannot read
production's commit, and `make ship` (and so the rollback) cannot start.

**Fix.** For "production's commit", F12.7's pre-build check reads the newest release record
(F12.1), which lives in Google's storage and needs no running server. `/info` stays
the after-upload check (F12.2). That check runs once the new revision serves, so it is
expected to answer.

### 2. The compatibility rule covers prepared files only; a rollback also meets every other store the newer release wrote

**Where.** F12.6 and F12.7 ("The declared list, with the fields each file's readers use, is the
contract"). Also "What a rollback does not roll back".

**Evidence.** The declared list (`backend/tests/data/prepared_files.json`) names the files
pages read. The older release also reads things the newer one writes that are not prepared
files:

- the snapshot (the spec accepts a refusal);
- `manifest.json` (the pipeline's own index);
- the Parquet tables and their index (DuckDB's sync; F1.7 makes a read failure fail);
- the failure record `failures/{source}.json` and `failures/_started.json`;
- the TBA cache archives `tba-cache/*`;
- `live/_record.bin`;
- `site-builds/builds.json`;
- the release records themselves;
- the browser store's entries (D1).

Rolling back past a change to the failure record's shape makes the older `verdict()` read
`record-unreadable`, and the older writer's "re-apply only its own change" can drop fields the
newer one wrote. F12.7 catches none of these.

**Fix.** Either add each such store to the declared list as an internal entry with its
fields, so F12.7 checks it like any prepared file, or name in F12.6 the stores outside the
contract, each with what a rollback does to it. "The data" as a single phrase is not enough.

### 3. The ship's checks fail for failures that began before the ship, so rollbacks and unrelated ships go red

**Where.** F4.4 (the ship "records the release as checked only when all three pass, and
otherwise exits non-zero … printing … how to roll back"). "What clears a failure" (a failure
stays visible for its window: 1 h for cycles, 26 h for daily jobs, a failed sweep season until
it reprocesses). The snapshot table (`snapshot-refused` is a failure).

**Evidence.** It follows from the spec's own rules:

- After a rollback that crosses a snapshot format, `snapshot-refused` is recorded at the
  first tick, so the rollback's own failure check fails for an hour.
- One failed nightly blob collection makes every ship in the next 26 hours exit non-zero and
  print "how to roll back", for a failure no ship caused.

Agents ship several times a day: there were four `statbotics-site` deployments between
Fri 12-11 17:06 and 23:14 PT, read from Cloudflare's deployments list. A ship gate that is
red for days teaches operators to ignore it. It can also prompt a needless rollback.

**Fix.** In F4.4, the failure check fails the ship only for a failure first recorded after the
ship began, or for a source that is late. Failures carried in from before the ship are printed
as standing and do not fail it. A rollback's expected `snapshot-refused` is printed as
expected.

### 4. Retiring the way back: the steps as written are not checkable, and one of them does far more than it says

**Where.** F3.4 and the details table row "Cloud Scheduler jobs, secrets, domain mappings |
nothing to remove | … the operator confirms none exists".

**Evidence (read Sat 12-12):**

- Cloudflare, zone `popcornpenguins.com`: routes are `statbotics.popcornpenguins.com/* ->
  statbotics-site`, `api-statbotics… -> statbotics-proxy` and `blobs-statbotics… ->
  statbotics-blob-proxy`. The live `statbotics-proxy` script still maps
  `"statbotics.popcornpenguins.com": "statbotics-web-pp-risyqbtj6q-uc.a.run.app"`.
- `deploy.sh dns-pp` (`deploy_cf_target`, lines 383 to 427) does not merely "redeploy
  `statbotics-proxy`":
  - it POSTs AAAA records and Worker routes for the site's address and the API address;
  - it PUTs the `statbotics-blob-proxy` script, overwriting whatever is live;
  - it POSTs the blob route.
  Every call is `curl -s … >/dev/null` with no status check, so the step reports nothing when
  a PUT fails. The route POST for the site's address is harmless only because a route with
  that pattern already exists and Cloudflare refuses the duplicate. If it ever did not exist,
  `dns-pp` would point the whole site at a proxy that, after U8, answers 404 for that host.
- `make site-route-show` shows the route only. It does not show that the proxy's map lost the
  entry, so nothing in F3.4 checks the step it follows.
- "Confirms none exists" has no command. The commands that work, with the answers on
  Sat 12-12:
  - domain mappings: `gcloud --project statbotics-staging beta run domain-mappings list
    --region us-central1` gives "Listed 0 items". The GA command rejects `--region`.
  - scheduled jobs: `gcloud … scheduler jobs list --location us-central1
    --format='value(httpTarget.uri)'` gives no URI naming `statbotics-web-pp`.
  - secrets: `gcloud … secrets list` gives `r2-access-key-id`, `r2-secret-access-key` and
    `tba-auth-key`. A secret does not name a service, so the check is that `run services
    describe statbotics-web-pp` shows no env or secret references (true today).
  - IAM: `run services get-iam-policy statbotics-web-pp` shows `allUsers` as
    `roles/run.invoker`. This goes with the service.
  - uptime checks and serverless network endpoint groups: none.
- Who still reaches the service: `gcloud logging read` over 14 days finds the last request on
  Fri 12-11 05:29 PT. These were Googlebot and bingbot loading page paths. The service is
  public (`ingress: all`, `maxScale` 20), so its `run.app` address answers anyone until it is
  deleted.
- Artifact Registry holds 5 digests of `statbotics-web-pp`. F3.4 names no command, and an
  image deletion cannot be undone.
- Order matters for the reversible steps. Deleting the service is irreversible; the proxy
  change is reversible (Workers keeps versions).

**Fix.** Rewrite F3.4 as ordered commands, each with its expected answer:

1. `make site-route-show` prints `-> statbotics-site`.
2. Put a new `statbotics-proxy` script with only the API's entry, from a target that does
   nothing else and fails on a non-2xx answer. Do not use `dns-pp`, or make U8 strip the
   site's record and route from `dns-pp` and make it check every answer.
3. A GET of the script shows no `statbotics.popcornpenguins.com` key.
4. The logging read above, over 7 days, returns no request.
5. `gcloud run services delete statbotics-web-pp --region us-central1`.
6. `gcloud artifacts packages delete statbotics-web-pp --repository statbotics --location
   us-central1`.
7. The four list commands above, with their answers.

### 5. Retiring the way back breaks something the spec says it keeps: readers of plain names through the blob addresses

**Where.** F3.1 removes the unversioned copies [C6] because "only the old frontend reads files by
their plain names". F3.2 keeps "the blob address `blobs-statbotics.popcornpenguins.com` and
the legacy aliases [C12], kept for API clients".

**Evidence.**
- `DEPLOY.md` §1 says `blobs-statbotics.popcornpenguins.com` "keeps working for old open tabs
  and other readers".
- §7 says `blobs-statbotics.iterativerefinement.com` stays up "because external API clients
  may not follow redirects … If the legacy zone is ever retired outright, those clients
  break — announce first".
- Those addresses forward any path to Google's storage, and the plain names are the only
  addresses an outside reader can use without resolving the manifest.
- On Fri 12-11 `statbotics-blob-proxy` was invoked 27 times in 8 minutes during ship 1
  (ship 1 record, §2). Those requests did not come from the static site's pages, so other
  readers of the blob address exist.
- No reading of which paths they request exists. The mirror's Cloudflare token cannot read
  zone analytics: the GraphQL query answered `authz … zone.analytics.read`. So the claim that
  only the old frontend reads plain names was never observed, and the owner's question,
  whether anything retired is something a legacy-domain client depends on, has no answer.

**Fix.** Mark the claim as believed and give what follows if it is wrong (outside readers of
plain names get 404 from the failing ship on). Then either observe it before the failing ship,
or accept it and announce it as `DEPLOY.md` §7 already asks. To observe it, read which paths
reach Google's storage through the blob Worker, for example over 7 days of Cloud Storage
data-access logs. Another source is Cloudflare's analytics, which needs a read permission the
current token lacks. Asking for that permission is a new credential and goes to the owner.

### 6. A rollback rebuilds; the rebuild is not the release, and the image build risk is misidentified

**Where.** "A rollback, timed" ("an image build whose cached layers cannot be used (a change to
the server's Python requirements; not measured)"). F12.5 ("the suite need not run again"
because the tree is identical). The Cloud Build row of the outside-systems table.

**Evidence.**
- **No layer cache exists.** The Cloud Build log of ship 3
  (`cfd7a433-a647-4cbe-a051-d1c98b0f33bc`) shows `Pulling from library/python` for
  `python:3.11-slim` and a full `pip install -r requirements.txt` ("Collecting duckdb==1.5.4 …
  Successfully installed …"). It has no "Using cache" line. `build-api` is `gcloud builds submit --tag …`, with no `--cache-from` and no
  kaniko cache, and Cloud Build keeps no Docker layers between builds unless one is configured
  (https://cloud.google.com/build/docs/optimize-builds/speeding-up-builds). Every build is
  already cold: that is the 1 min 37 s to 1 min 51 s. A change of requirements is not the risk
  the spec names.
- **The real outside dependencies of every rebuild:** Docker Hub, for the floating base tag;
  PyPI, for every package; `npx --yes wrangler@4`, a floating major. A rollback during an
  outage of any of them cannot ship.
- **The rebuilt image is not the released image.** The base tag `python:3.11-slim` floats
  (ship 3 pulled digest `sha256:7032…`). A rollback weeks later gets another base, so "identical
  tree" does not mean an identical image.
- **The site half is worse.** `export-site` runs `yarn export` against whatever
  `frontend/node_modules` the primary checkout holds. `make ship` never runs `yarn install`
  (Makefile lines 503 to 506). A rollback across a change to `frontend/package.json` or
  `yarn.lock` builds the old source with the newer release's packages, untested.

**Fix.**
- Replace the "cached layers" sentence with the dependencies listed above, marked believed
  and not measured.
- Make `make ship` install the frontend's packages from the lockfile
  (`yarn install --frozen-lockfile`) before the export, and measure what that adds.
- Pin the base image by digest in `backend/Dockerfile`.
- The release record keeps the image digest (F12.1). State that a rollback rebuilds and does
  not reuse it, and why.

### 7. Rollback can go back only one release safely, but nothing limits it to one, and recovering forward after it is not described

**Where.** F12.5 (`make rollback RELEASE=<commit>`, any commit with a record); F12.6 ("Every release
can be rolled back to the release before it"); F12.8 ("past it, the fix goes forward").

**Evidence.**
- Releases come several a day. On Fri 12-11 there were 8 deploys (API start-up check,
  "instances started at each of the eight deploys"), so a defect is often found several
  releases after it shipped.
- F12.6 guarantees one step only. A rollback to N−3 is not covered:
  - browsers holding N's HTML for 4 hours read N−3's data;
  - F12.7's pre-build check may then refuse the very rollback, mid-incident.
- Restoring the whole tree also throws away every later release's good changes: docs, the
  rig, `sources.json`, location tables, and workflows.
- The spec does not say how work resumes afterwards. Reverting the rollback commit is a
  whole-tree change that needs the suite.
- For the one-way case, the spec says only "the fix goes forward". It gives no time, no path
  and no account of what visitors see. For a global epoch change the forward path can be a
  reprocess of every season: 2 h 28 min on Fri 12-11 (ship 1 record, §3).

**Fix.**
- In F12.5, `make rollback` refuses a target more than one release back unless every release
  between is compatible by F12.7's comparison.
- State that the usual undo of one bad change several releases back is a revert of that
  change through the normal path, with the suite: about 1.5 min of suite, then the ship.
- In F12.8, give the way forward for each one-way kind and how long the site is degraded:
  - an epoch change: about 2.5 h of reprocess, during which pages show what?
  - a marked release: a revert pull request with the suite and a ship.

### 8. The one-way list leaves out every change outside the git tree, including the retirement itself

**Where.** F12.8 (one-way: a global epoch change, or a pull request that says so).

**Evidence.** A tree rollback does not touch outside configuration, and none of these is marked
one-way:

- **Cloud Scheduler jobs.** `make schedule` is not part of `make ship`. A rollback restores
  the older `sources.json`, but the jobs keep the newer routes and deadlines, and a route
  the older code lacks answers 404 every night.
- **The service's settings.** `make ship` is image-only and keeps env. F5.6 removes
  `SERVICE_R2_MIRROR` and the "off" mode from the code. If those settings are also removed
  from the service, rolling back to a release that needs them fails.
- **Secret rotation (F5.5).**
- **Cloudflare routes and Worker scripts.**
- **The retirement (F3.4).** A rollback to the seeing ship, or any release before the
  failing ship, restores:
  - `make site-route-back`;
  - `DEPLOY.md` §10's advice "on a failure decide between a fix-forward ship and
    `make site-route-back`";
  - `deploy.sh`'s lookup of the deleted service.
  An agent who follows the restored docs points the site's address at a proxy whose origin
  is deleted, and every page breaks.

**Fix.**
- In F12.8, add: any change to outside configuration follows the same two-step rule, or the
  release that needs it is marked one-way.
- The failing ship is marked one-way once F3.4 has run. Alternatively, F3.4 runs only after
  the next release, so that no rollback target holds the way back.

### 9. The weekly location workflow cannot succeed as configured, and GitHub's notice goes elsewhere than believed

**Where.** F11.1 and change-over step 1 ("the operator confirms the weekly location workflow is
switched on"). Terms, "Weekly location workflow" ("GitHub mails the repository's owner when a
scheduled run fails (GitHub's default, believed)").

**Evidence (GitHub API GETs, Sat 12-12):**
- `actions/workflows`: "Location tables" is `active` and has 0 runs. Its first run is due
  Mon 12-14 06:17 PT (14:17 UTC).
- `actions/secrets`: `total_count` 0. The workflow reads `secrets.TBA_AUTH_KEY` (its own
  header says it needs it), so the first run calls TBA with an empty key.
- `actions/permissions/workflow`: `can_approve_pull_request_reviews: false`. The workflow
  header says "Allow GitHub Actions to create and approve pull requests" must be on.
- GitHub's documentation
  (https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows):
  - "Notifications for scheduled workflows are sent to the user who last modified the cron
    syntax in the workflow file", not the repository's owner;
  - "In a public repository, scheduled workflows are automatically disabled when no
    repository activity has occurred in 60 days". A disabled workflow has no failing run and
    sends no mail.
  - Scheduled workflows run on the default branch; that is `cph-staging`, which is correct.

**Fix.**
- The operator step becomes three settings: the secret `TBA_AUTH_KEY`, the pull-request
  permission, and the switch.
- Choose the secret's value under F5.5. It is one more holder of a TBA key, so per "fewest
  credentials" say which key it is.
- Correct the belief to GitHub's documented rule, and add the 60-day disable as a believed
  way for the workflow to stop silently.

### 10. TBA answers that are neither an outage nor "no such thing" are unclassified, and the gap invites the worst fallback

**Where.** F2.1 to F2.3: 5xx, timeout or no answer is a note; 404 or an empty list means "no
such thing"; an answer the code cannot read is a failure.

**Evidence.**
- TBA can answer 401 or 403 (a rejected key) and 429 (rate limiting).
- The key in the source is upstream's and is treated as public (F5.5). TBA revoking it, or
  the F5.5 rotation going wrong, gives 401 on every request.
- If an implementing agent files 4xx under F2.2's "no such thing", every offseason event and
  every viability probe reads "not viable" and live events drop off the site. That is M15
  again.
- If it files 4xx under "outage", the record shows only notes, which never count, while data
  freezes.

**Fix.** F2 states: 401 and 403 are a failure of their own kind (`tba-rejected`), counted and
shown by the failure check. 429 is a note that holds the decision as F2.1 does. Any other
status the code does not expect is `tba-unreadable`. Add the kind to the kinds table.

### 11. Choice C option 2 understates what GitHub would hold

**Where.** Choice C option 2 ("Google Cloud deploy rights for GitHub (workload identity
federation, so no key file), the Cloudflare token as a GitHub secret"). F12.9.

**Evidence.**
- `statbotics-api` runs as the default compute service account
  `630091002690-compute@developer.gserviceaccount.com`
  (`run services describe … spec.template.spec.serviceAccountName`). That account holds
  `roles/editor` on the project (`projects get-iam-policy`).
- To deploy a revision that runs as an account, the deployer needs
  `iam.serviceAccounts.actAs` on it
  (https://cloud.google.com/run/docs/securing/service-identity). So "deploy rights" means
  GitHub can act as a project Editor.
- `make ship` also needs Cloud Build submit, Artifact Registry write, and write access to the
  archive in `statbotics-staging-site`.
- `DEPLOY.md` §9: the R2 key the server writes with "is derived from the mirror's Cloudflare
  API token … it reaches every R2 bucket in the account". The account "Popcorn Penguins"
  also holds the `penguinslicer-*` buckets. Putting `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` at
  GitHub therefore hands over:
  - Workers edit;
  - DNS edit on `popcornpenguins.com`;
  - in effect, write access to every R2 bucket in the account.
- The repository is a public fork with no branch protection (`branches/cph-staging/protection`
  answers "Branch not protected"; `rules/branches/cph-staging` is empty). Under option 2,
  anyone with write access ships by pushing.

**Fix.** Option 2's cost lists:
- a dedicated deployer identity, plus a dedicated runtime service account to replace the
  Editor default (a change in itself);
- a new Cloudflare token limited to the `statbotics-site` Worker. That is a new credential,
  and Cloudflare cannot scope a Workers token to one script, so it covers every Worker in
  the account; say so.
- R2 kept out of the token, since §9's bucket-limited key should come first;
- branch protection on `cph-staging`.

The recommendation (option 1) stands, now with the reason stated.

### 12. Choice B option 2's "a ship's roll does not mail" rests on a reason the records contradict

**Where.** Choice B option 2 ("A ship's roll does not mail (the old revision serves until the new
one is ready)"). "Something outside the server watches the clock".

**Evidence.**
- The [API start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md):
  "Cloud Run's TCP start-up probe passes in about 1 s and sends requests to an instance that
  cannot answer yet". The import took 13 to 51 s. The new revision is "ready" before it can
  answer, so the uptime check's requests can wait out the import.
- An uptime check needs at least three checkers, and `USA` counts as three
  (https://docs.cloud.google.com/monitoring/uptime-checks). The calls figure (about 26,000)
  holds only for exactly three checkers. Choosing three regions such as USA, Europe and Asia
  Pacific gives five checkers and about 43,000 calls.
- The page states no default timeout. The spec does not set one or say which address is
  checked (`run.app` or the Cloudflare address).

**Fix.** Give the true reason a roll does not mail: the alert needs two consecutive failures 5
minutes apart, and the import is under a minute. Set the timeout above the slowest import
seen (for example 60 s), name the checkers and the address, and recompute the calls.

### 13. `make reprocess-year`'s default six-hour pause note hides a job that died with the schedulers paused

**Where.** "Pausing for a rebuild" ("a pause note ending after six hours by default …
`make reprocess-year` does both around its job").

**Evidence.** The Makefile's `reprocess-year` recipe runs under `set -e` (line 293). If
`gcloud run jobs execute … --wait` fails, the recipe stops before its resume loop
(lines 310 to 312). All five schedulers stay paused. A past season's job takes 4 to 8 minutes
(ship 1 record, §3). With a six-hour note, the failure check stays green for six hours with no
ticks, which can cover an event evening.

**Fix.** `make reprocess-year` writes a note sized to its job (for example 1 hour) and resumes
and deletes the note on every exit, failure included.

### 14. Smaller defects

- **`_started.json` absent.** The rule "a source with no record yet is not late until its
  threshold has passed since the record began" says nothing for when `failures/_started.json`
  is itself absent or unreadable, or who writes it. An implementer who writes it "if absent"
  gives a permanent grace period after any deletion. That is a fallback. State that an absent
  `_started.json` is `record-unreadable`, and that only the seeing ship writes it, once.
- **"One writer at a time" is false.** Writing the record, details: "Every source has one
  writer at a time except `cycle-current` … and `job-reprocess`". With at most two instances
  and a per-process `PIPELINE_LOCK` (`src/data/pipeline_lock.py`; `DATA-REFRESH.md`:
  "Across processes (two Cloud Run instances …)"), the tick, the sweep, the trailing cycle
  and the daily jobs can each have two writers, including during a roll when the old
  revision finishes a cycle. The conditional write still covers it. Correct the sentence,
  and say how overlapping runs of one source read: last start, last finish.
- **The full cycles after a rollback are understated.** The spec says one full cycle of four
  to six minutes, during which pages show the last published data. Per `backend/CLAUDE.md`
  ("After a deploy that changes the data model, the server rebuilds the trailing season in
  full on its next tick"), a refused snapshot also triggers a full trailing cycle (D8, 464 s
  for 2026 on Fri 12-11) until Mon 12-28. Both hold the one pipeline lock, so live-event data
  can stand still for about 12 to 14 minutes with no sign on the page.
- **Rollback live time leaves out what browsers keep.** "Live in about 4 min 30 s" is true
  only for new page loads. A visitor who loaded the bad release keeps its HTML, and so its
  scripts, for up to 4 hours (`_headers`, `max-age=14400`). For a defect in the pages, say
  so next to the timing.
- **GitHub as a hard dependency.** F12.3 requires the head of `origin/cph-staging`, so a
  GitHub outage blocks every ship and every rollback. The spec states the belief "under a
  minute" but not this consequence. F12.3 must also say it fetches before it compares;
  otherwise a stale `origin` ref passes.
- **The tree check is not stated.** `make rollback` merges with a merge commit. If the
  branch moved between the branch's creation and the merge, the merged tree is not the
  release's tree. Make the suite skip conditional on `HEAD^{tree}` equal to the tree in the
  release record.
- **No undo hazard in the calibration.** Start-up calibration step 1's `--no-traffic` pins
  the service's traffic to the current revision (gcloud's documented `--no-traffic`
  behaviour). If step 3's second command is skipped, every later `make ship` creates a
  revision with no traffic. F12.2's commit check catches it, so say that. The pass criterion
  "the tag's address answers an error" tests nothing: a revision that never becomes ready
  gets no tag route either way. Keep only the `Ready` condition.
- **Slow ships have no audience.** "Slower than target is a finding" is printed in the
  terminal of whoever ships (usually an agent) and flagged in a record nobody reads. Show the
  last slow ships in `make failure-check`'s output or `/info`, or say the operator's report
  must carry the line.
- **TBA evidence objects.**
  - They go into a publicly readable bucket, every unreadable answer each time, kept until
    the season closes (up to a year), with no deduplication. One event answering oddly every
    five minutes writes about 288 objects a day.
  - A 200 that is not JSON can be an intermediary's error page that carries the requester's
    IP address.
  - Fix: keep one object per distinct body hash per path and day, and refuse bodies that
    are not JSON or are over a size cap. The refusal is recorded, not hidden.
- **The narrative sweep is incomplete.** These also mention the way back or the old
  service, and are missing from the details file's list:
  - `docs/superpowers/rig/BILLING.md`;
  - `docs/superpowers/rig/STAGING.md`;
  - `artifact-cleanup-policy.json` (keep rule prefix `statbotics-web`);
  - the Makefile's cleanup comment ("Every `make ship` pushes a new statbotics-api +
    statbotics-web-pp image").
  The same Makefile comment records that `update-traffic` rollback is given up beyond the
  keep window. Keep that sentence consistent with F12.
- **Leaving out the instant rollbacks needs one sentence of reason.** Cloud Run keeps old
  revisions, and the five newest `statbotics-api` images are kept by the cleanup policy:
  eight digests on Sat 12-12, the newest five from Fri 12-11. So
  `gcloud run services update-traffic --to-revisions` would move the server in seconds.
  Workers can roll back to any of the 100 most recent versions
  (https://developers.cloudflare.com/workers/platform/limits/). Under direction B, leaving
  both out is right. The reasons: production would then differ from the branch head, the two
  halves would move apart, the image is gone after the keep window, and the data rule is the
  same either way. The spec should say so in one sentence, or a reader will ask.

## Per-lens dispositions

1. **Identity and entities.** Findings, minor:
   - A release is identified by its commit (durable); `{UTC time}-{short commit}` is a new
     object-name grammar. It is documented in F12.1, so that is acceptable.
   - Sources and kinds are new identifiers with one home (`sources.json`, the kinds table).
     That is good.
   - The spec has no "New entities & identifiers" section. The release record, the source
     and the evidence object path grammar are new durable entities, so the lens asks for
     one.
2. **Single source of knowledge.** Finding (defect 2): the contract between releases is the
   declared list, while other stores carry unstated contracts. `sources.json` as the one
   home for thresholds and jobs passes. The proxy map in `deploy.sh` and the live script can
   drift (defect 4).
3. **State layer and caching.** Findings:
   - The failure record is gating state in Google's storage with generation preconditions,
     which is strongly consistent per object. That passes.
   - Concurrency is misdescribed (14, "one writer").
   - The pause note blinds the check (13).
   - Browsers' 4-hour HTML and the edge's 3-minute 404 are named. The rollback timing
     ignores the HTML (14).
4. **Config, secrets and environment.** Findings:
   - TBA statuses 401, 403 and 429 are unclassified (10).
   - The GitHub secret `TBA_AUTH_KEY` is missing (9).
   - Option 2's credentials are understated (11).
   - Fail closed on settings (F5) passes; `_started.json` absent needs a fail-closed rule
     (14).
5. **Layering and placement.** Findings:
   - The ship and the rollback depend on the running server (1).
   - `dns-pp` has three jobs in one step (4).
   - The external posture is otherwise sound: the failure check is a plain route read by
     whoever asks.
6. **Succession.** Findings:
   - The decommission order and commands (4), and the plain-name readers (5).
   - Sweep files are missing (14).
   - One-way coverage of outside configuration is missing (8).
   - The state story of the retired service and its images is stated as final. That passes.
7. **Vocabulary and naming.** Pass. Terms are defined once and used consistently. One
   wording point: "late" serves both as a failure-check reason and as the source-table
   column "Late when", for the same concept, so that is consistent.
8. **Security invariants.** Findings:
   - The public evidence objects need a cap and a non-JSON refusal (14).
   - Option 2 would put project-Editor reach and an all-buckets R2 key at GitHub (11).
   - "Nothing secret or raw leaves the server" is well specified, with a test (F4.3).
   - The release record carries no personal data.
   - Pre-existing and not examined further: every `/v3/data/*` trigger route is public and
     unauthenticated, and the new failure check joins them.
9. **Proportionality.** Findings:
   - The start-up calibration confirms vendor-documented behaviour at the cost of a
     production change, while F5.3 already protects. It is cheap and stated; keep it, but
     drop the empty tag criterion (14).
   - Fixes 1, 3, 7 and 13 add no new state and no new operator step.
   - Fix 4 adds steps to a one-time operation.
   - Fix 6 adds a `yarn install` to every ship. Its time must be measured against the
     5-minute target.
   - Rejected as not worth fixing: deduplicating Cloud Monitoring calls and costs.

Outside systems, per the lens (assumptions seen or believed):

- **Cloud Build:** "cached layers" is contradicted by the build log (6).
- **GitHub:** notice and disable rules contradicted by GitHub's documentation (9). Branch
  protection is seen absent, which supports the "under a minute" belief.
- **Cloud Monitoring:** checker count by documentation (12). Pricing could not be confirmed
  from the vendor's page in this review, so it stays believed, as the spec says.
- **Cloudflare Workers:** static assets allow 20,000 files per version on Free and 100,000 on
  Paid (documented). The local export holds 168 files, so accumulation is no risk at today's
  rate. The spec does not state the limit; add it to the Cloudflare hosting row as believed.
- **Cloud Run:** readiness at TCP is seen (12). `--no-traffic` pinning is documented (14).
- **TBA:** status classes incomplete (10).
- **Recording what TBA says in real use.** The fakes table records only unreadable answers.
  The TBA cache archives under `tba-cache/` already keep every answer's body and etag per
  year. Cite them as the record of what TBA said, or say why not.
