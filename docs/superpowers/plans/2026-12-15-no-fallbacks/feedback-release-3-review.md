# Adversarial review of feedback release 3

Reviewed: branch `release/feedback-3` at `0321c974`, against `origin/cph-staging`
(`1bd565738341`, the release production runs). Written Wed 12-16 00:36 PT. Nothing in the
tree was edited; nothing was changed in production or in Sentry.

## Verdict

**Ship.** No blocking defect was found. Five fix-soon findings and a list of minor ones
follow. Two of the fix-soon findings need no code: one is a Sentry state (finding 3), one
is a placeholder in the open-items page (finding 5), which should be filled before the
owner reads that page.

What was run: the backend suite (1,243 passed, 17 s), the deploy tooling suite (269 + 5 + 3
passed, 13 s), the frontend unit tests (509 passed, 2 s). The page suite was not rerun: its
request-count assertions were read instead. Production and Sentry were read with GETs only.

## Blocking

None.

## Fix-soon

### 1. Some client errors still answer 500, and now open a Sentry issue

- **Where:** `backend/src/api/query.py:44` (`offset_query` has `ge=0` and no upper bound;
  the seven plural routes use it) and `backend/src/site/match.py:42` (`limit: int = 100`,
  no bounds). The values reach SQL in `backend/src/db_duckdb/main.py:180-183` and `:621`.
- **Scenario:** `/v3/events?offset=9223372036854775808` answers 500
  (`ConversionException`); `/v3/site/upcoming_matches?limit=-1` answers 500
  (`BinderException`). Before this release these were 500s that sent nothing; now each
  opens an issue with the fingerprint of route pattern, exception type and function
  (`_execute_read`). The owner's item 5 says a client error creates nothing at Sentry.
- **Merge risk:** a real server fault of the same exception type in `_execute_read` on the
  same route shares that fingerprint, so archiving the client-caused issue would hide it.
- **Verified:** a TestClient probe over the test fixture. None of these requests appear
  in the unit's week of logs, so this is not what made the 4%.

### 2. The R2 retry is correct for what R2 sent, but its cause is unproven and it is invisible to `store-retrying`

- **Where:** `backend/src/google/site_store.py:219-239`; `backend/src/failures/figures.py:210-214`.
- **The doubt, settled:** the fix covers what R2 sent. The Sentry event of
  STATBOTICS-SERVER-7 carries no HTTP status, only the code `ServiceUnavailable` and the
  message with no "(reached max retries: N)". A local probe with the production client
  settings (`max_attempts` 5, mode `standard`) showed: the same body at status 503 is
  retried by botocore (6 requests, 27 s) and its message ends "(reached max retries: 5)";
  at status 429 it is one request and the message is word for word the one in Sentry. So
  the answer was a 429, which botocore does not retry, and which the fix retries. A 503
  with that message is already retried by botocore.
- **Bounded, no double write:** 3 writes in all, 1.5 s apart, then the error is raised as
  before; a 403 or a 5xx is not retried again; a 409 or 412 still raises `RecordConflict`.
  The writes are whole-object puts, so a repeat is safe.
- **The finding:** the retry's only trace is the stdout line `R2 WRITE REFUSED for <key>`.
  The run lines count botocore's own retries only (`RetryAttempts`), and a refused call
  counts as zero retries, so the leading-indicator note `store-retrying` never rises from
  these. And why one key was written twice inside a second is not established (the unit
  says so). By the project's review lens a retry over an unknown cause must stay visible:
  count these retries in `r2_retries`, and find the second writer.

### 3. A real failure of the weekly location workflow would land in an issue archived for good

- **Where:** Sentry state, not code. STATBOTICS-SERVER-3 ("workflow failed: Location
  tables") is archived for good; it was made by a test with the same fingerprint a real
  failed Monday run sends (`docs/superpowers/rig/deploy/sentry_report.py:180-184`).
- **Scenario:** the Monday workflow fails; its event joins SERVER-3; no mail, and
  `make sentry-open` does not list it. The cron monitor still notices (the "finished"
  check-in is skipped).
- **Remedy:** resolve SERVER-3 instead of archiving it. Verified by a live read of the
  issue states.

### 4. The warning-level page counters have no place in the issue hygiene design

- **Where:** `frontend/src/api/errorReports.ts:540-556` (`store-silent`,
  `stale-index-recovered`, one issue each, level warning);
  `docs/superpowers/rig/deploy/sentry_setup.py:890-930` (`open` handles only test reports
  and alerts of the failure check);
  `docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md` (names neither).
- **Scenario:** the first `store-silent` from the field sends mail (the mail workflow has
  no level filter) and then stands in `make sentry-open` as "something wrong now". Resolve
  it and every later one mails as a regression; leave it and the list is never empty.
  The race makes `store-silent` true and rarer, but a slow device will send it. None
  exists in production yet (live query).
- **Also in this class:** on `statbotics-pages` Sentry's own inbound filters
  `chunk-load-error` and `react-hydration-errors` are on (live read). A site chunk missing
  after a deploy would be dropped by Sentry. `sentry_setup.py` neither sets nor checks
  them; they predate this release. The design should say whether they stay.

### 5. The open-items page holds an unfilled placeholder

- **Where:** `docs/superpowers/plans/2026-12-15-no-fallbacks/open-items-for-the-owner.md:23`
  ends with the literal `REPUBLISH-RESULT`, in a line that says the nine seasons "are
  republished" while the republish is still running. Fill it from the republish's result
  before the owner reads the page.

## Minor

- **The ship check's 288 s is the page loop, and it was the same before this release.**
  `ship_check.py` opens 32 pages; each waits a fixed 6 s (`--wait`, 192 s in all) and
  spends about 3 s in `playwright-cli` calls. `origin/cph-staging` has the same loop and
  the same 6 s. The new waits did not run to their bounds: the commit was named after 1 s
  and 0 s, and the retried reads took under a second. A normal ship pays those 288 s plus
  the wait for the new release (the home page took about a minute on Tue 12-15). The 6 s
  is a wait that always runs to its bound; judging a page once its content is drawn, plus
  a short settle for late requests, would cut most of it. Not a regression.
- **The commit rule accepts slightly past its bound.** `wait_for_commit`
  (`ship_check.py:164-187`) accepts the right commit from a read that began before 180 s
  and ended up to 45 s later. A wrong commit never passes: only equality with the shipped
  commit returns, so the old instance's answer keeps the wait going and ends in
  `NotServed`.
- **`resolve_passed_step` can turn a passing step into a failed one in one rare case.**
  `sentry_report.py:213` catches `URLError`, `OSError` and `ValueError`; an
  `http.client.IncompleteRead` from Sentry is none of these, so it would end the wrapper
  in a traceback and the ship would report the step as failed.
- **The daily cap and the fingerprint use different keys.** `backend/src/failures/sentry.py:437`
  caps on type, top frame and day; the fingerprint (`backend/main.py:218`) adds the route
  pattern. After ten of one error type on one route, the same type on another route that
  day opens no issue.
- **The Sentry issue search is not paged.** `sentry_setup.py:827-830` asks for 100 issues;
  past 100 unresolved the rest are unlisted.
- **The crawler pattern matches some real phones.** `errorReports.ts:158` matches a user
  agent naming the brand CUBOT; such visitors send no reports.
- **Test reports reach the real projects**, marked environment `test`. They send no mail
  only because their issues are archived.
- **A second mail workflow exists in Sentry** (6512584, "Send a notification when pull
  requests are ready") that `sentry_setup.py` does not manage.
- **Store race, stated in the design:** when the store takes over 100 ms for a live
  event the page has not seen, the network read is a probe of up to 3 requests
  (`frontend/src/api/core/store.ts:488`); while one look is past 100 ms, new looks skip
  their head start (`store.ts:293`).
- **A flaky test, not from this release:**
  `backend/tests/test_api_lines.py::test_requests_sent_while_a_real_loop_is_blocked_carry_the_block_as_their_wait`
  failed once in four runs in one reviewer's hands (it uses a real `time.sleep(0.01)`);
  it passed in the full run here.
- **Documents:**
  - `feedback-report.md:240,337` still says a page waits 2 s (`STORE_WAIT_MS`); it is a
    dated report, but it now disagrees with the code.
  - The hygiene design (line 23) gives the deploy fingerprint as a list of two; the code
    sends one string, `ship step failed: <step>`.
  - Two names for one thing: "prepared-files check" and `check-prepared` (open-items 45,
    191); "store wait" and `STORE_SILENT_MS` (open-items 24); "archived for good" and
    Sentry's "archived forever".
  - The root `CLAUDE.md` is a code span, not a link, at open-items 31, hygiene design 103
    and the tenet line of `frontend/CLAUDE.md`.

## For the owner, not a blocker: the Simulation tab reads schedules from GitHub

`frontend/src/pagesContent/event/[event_id]/worker.ts:78` fetches
`raw.githubusercontent.com/Team254/cheesy-arena/...`. It dates from upstream commit
`7669058f` (2024-04-17); this release did not introduce it. The fetch guard has allowed it
by name since `1fd9ce34` (Fri 2026-12-11), and the page suite allows it too. The tenet's
sentence "It sends nothing else to any outside service" is therefore untrue as worded, in
the same way the YouTube player was. The open-items page (line 117) already says so. The
owner decides: name it as a third exception, or publish the schedules as prepared files.

## The doubts, settled

| Doubt | Answer |
|---|---|
| a. R2 write collision | The answer was a 429, shown by botocore's behaviour; the fix covers it, is bounded, cannot double-write. Finding 2 for its visibility and cause. |
| b. API errors | The 404s are true: season 2021 is skipped by design (`backend/src/data/main.py:379`), off-season events before 2025 are not ingested (`backend/src/tba/read_tba.py:340-342`), `team_years` for 2019 and 2020 hold data. A listed season without its table still answers 500 and reaches Sentry. Empty but valid queries stay 200. No useful answer became a 500. Upstream's data could not be compared (api.statbotics.io answered 500 to everything); its code skips the same. Finding 1. |
| c. 288 s | The page loop, unchanged from before; see Minor. No wait accepts a wrong release. |
| d. 1,429 requests | No file stopped being checked. The diff changes how reads are made, not which. "About 10,000" was the count of files judged (10,518, most by lookup in part files already read), not requests. Reads at once went from 16 to 8. |
| e. Store race | Sound under every interleaving listed; no extra request on a normal return visit; the page suite compares exact request lists, so a race that always fetched would fail it. |
| f. Sentry hygiene | Findings 3 and 4. Live settings match `sentry_setup.py`; one mail workflow; auto-resolve by age is off; inside the free plan. |
| g. Tests | Fast, fake clocks, nothing outside the container. Pins (kept 25, baseline 14) follow from the list; no guard weakened; `guards.test.mjs` only gained the YouTube rule. |
| h. Documents | Finding 5 and the minor items; the added design text states the design as it is. |
| i. Ship chain | `make ship` uploads no proxy Worker script, so it cannot reset the export; `deploy.sh` sets the export again after each proxy upload and fails the step if that fails. The roll adds `RUN_PROGRESS_LINES_PER_DAY=1500`, the value the code already defaults to. `make ship` changes no bucket's access; `make_bucket_private` runs only in `blobs-retire`. |

## Per-lens disposition

1. **Identity and entities.** Pass. New Sentry fingerprints (`api-request` with route
   pattern, exception type and function; status lines by kind of file) are built from
   durable names, not paths with ids or line numbers. Finding 1 is where one fingerprint
   can stand for two causes.
2. **Single source of knowledge.** Pass with one note: the retry statuses
   `(429, 500, 502, 503, 504)` are written twice (`http_reads.py`, `r2_api.py`).
3. **State layer and caching.** Pass. The race adds no state; a store read never writes;
   one memo entry serves two readers of a file. The R2 same-key collision is the one
   concurrency question left open (finding 2).
4. **Config, secrets and environment.** Pass. `RUN_PROGRESS_LINES_PER_DAY` is in
   `ship.env`, `ROLL_TUNABLES` and `ROLL_ENV`, read through `settings`. A missing
   `SENTRY_AUTH_TOKEN` at ship is printed and stops nothing, by the F13.4 decision, and is
   on the allowed-fallbacks list. No secret is printed or written.
5. **Layering and placement.** Pass. The shared reader is its own module; the export is
   set again where the upload happens.
6. **Succession.** Pass. `decorators.py` is deleted with its list entries;
   `STORE_WAIT_MS` is gone from code and designs (one dated report still names it).
7. **Vocabulary and naming.** Findings: the synonym pairs under Minor.
8. **Security invariants.** Pass. API error events carry path and query, no user, IP or
   headers; Worker exception lines carry no request address; page events carry no user
   agent or IP. Making the bucket private strengthens an invariant and is rightly left to
   the retirement step; until then the bucket is public, as DEPLOY.md §7 states.
9. **Proportionality.** Pass. The waits and retries are the cheapest sufficient ones.
   Added operator cost: `make sentry-open` as a step of "Checking that the mirror runs
   well", and resolving issues by hand with a comment. Finding 4 is where that cost would
   recur without end.

## Checked and found sound

- The strictness of the checks: a commit not served after the bound, a file answering 404
  (at the first try, never retried), a file answering 503 at every try, a file that never
  answers, one that does not decode, a live season's file without windows, and a failure
  recorded after the ship's start each still fail, each with a named cause and no
  traceback (read in the code, covered by the deploy tests).
- The freshness rule is untouched (`freshness.ts` unchanged; the in-time branch is the
  old line for line). `store-silent` is reported once per page read, only if the store
  was still unanswered at 2 s.
- The YouTube guard keeps `video.tsx` the only code loading the player.
- The proxy Worker's export in production: invocation lines off, read back by the unit;
  nothing in the ship chain touches it.
- Every Markdown link in the touched files resolves.
