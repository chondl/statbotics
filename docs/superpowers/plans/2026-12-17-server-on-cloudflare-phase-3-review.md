# The mirror's server on Cloudflare: review of phase 3 as built

Reviewed Thu 2026-12-17 11:17 PT, on the branch `soc/phase3-plan`, the whole of
`git diff origin/cph-staging...HEAD`, against
[the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the plan](2026-12-17-server-on-cloudflare-plan.md) (phase 3),
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md) (section 16 and "Settled at
the phase 3 join"), [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md)
and [the plan review](2026-12-17-server-on-cloudflare-phase-3-plan-review.md).

Two ships follow from the branch. **The preparatory ship** is the branch as it stands, the
routing switch at `statbotics-proxy`; its guarantee is that nothing a client receives
changes. **The cutover ship** sets the routing switch to `statbotics-api-worker`; its
guarantee is that every client of both API addresses receives what it receives as built, but
for the order of tied rows and the plan's stated header differences.

Each finding below was verified by reading the code, by a small throwaway test, or by a
read-only request to a public address; how is said in its evidence. No whole suite was run
(a production ship was running on the same machine). What could not be verified from
inside the container is listed apart, after the findings, and is not counted.

## Counts and verdict

| Severity | Count | Meaning |
|---|---|---|
| High-P | 0 | must be fixed before the preparatory ship |
| High-C | 0 | must be fixed before the cutover ship |
| Medium | 7 | findings 1 to 3 concern the preparatory ship, 4 to 7 the cutover |
| Low | 7 | findings 8 to 14 |

- **The preparatory ship's guarantee holds as far as the code shows.** No path was found by
  which a client's status, headers or bytes change. The findings for it are about the
  owner being paged without cause (1), a tick that works for longer under the pipeline lock
  (2), and a ship that can end `ship: failed` part way through a step never run before (3).
- **The cutover ship's guarantee holds for every route and error the contained tests and
  the reviewed code cover**, with the differences listed in the last section. It rests on
  three exercises that only run after the preparatory ship (the forward across accounts, a
  route changing under requests, the synthetic test's HTTP part); findings 4 to 6 are about
  the instruments that decide go, no-go and going back, which as built can fail a healthy
  run or pass a degraded one.

## Findings

### 1. Medium (before the preparatory ship): a release's rebuild has one tick of margin before `row-store-owed`, and nothing holds the volume

- **Where.** `backend/src/row_store/send.py` lines 473 to 484 (`judge_owed`), 413 to 433
  (`record_owed`: an entry keeps `since` until the whole debt is paid), 522 to 535
  (`_pay_live`); `OWED_LIVE_S` at line 79.
- **Evidence (code and the plan's own measurements).** A release changes the code version,
  so the first publish of a live season after a ship plans every row of the season again.
  The plan's Differences item 4 measured a whole-season build of 2026 (40,293 rows) at
  21.8 s of CPU and a publish that builds nothing at 3.0 to 3.1 s. With a budget of 15 s a
  payment therefore builds for about 12 s, about 22,000 rows. One budget a tick is shared by
  every live entry, oldest first (the current season, the trailing season while its window
  is open, the teams table of 8,528 rows). The debt's `since` is the first stopped publish
  and does not move when part is paid. The ticks at 5, 10 and 15 minutes after it pay; the
  tick at 20 minutes records the failure. So the season is legitimately behind for 5 to 10
  minutes after the first publish that follows a ship (two to three payments by the measured
  figures), and it is a recorded failure, a Sentry error and a 503 of the failure check when
  any one of these holds: the service's CPU is about 1.3 times slower than the measuring
  machine while it also answers the API; one tick in the window finds the pipeline lock held
  (a trailing publish that changes `team_years` chains a full current-season re-render of 4
  to 6 minutes, during which every tick is skipped at
  `backend/src/data/router.py` line 463); or a season is larger than 2026's. `judge_owed`
  also runs at every publish over the whole ledger, so the chained re-render's own publish
  records the trailing season's debt as late.
- **Tests.** `backend/tests/test_row_store_owed.py` replaces `publish_rows` by a recorder
  (line 61), so no test holds that a release's rebuild of a full season ends inside
  `OWED_LIVE_S` at the budget, although the plan states both volumes.
- **The Fallbacks lens.** The failure is real when rows that changed are late; a rebuild
  whose rows hash the same sends nothing, so no client's answer lags during it.
- **Smallest fix.** The ledger already keeps `changed` (rows whose inputs changed) beside
  `rows`. Judge a live entry against `OWED_LIVE_S` only while `changed` is above zero, and
  an entry that owes only rebuilt rows against a longer bound; add the test "a release's
  rebuild of a season of 40,000 rows is paid by ticks without `row-store-owed`", with the
  client's clock moved.

### 2. Medium (before the preparatory ship): the tick's payment reads a whole season before its budget starts, and runs before the cycle the same tick scheduled

- **Where.** `backend/src/row_store/send.py` lines 487 to 495 (`_pay`):
  `publish_rows(int(entry), rs.objs_from_tables(int(entry)), None, …)`;
  `backend/src/row_store/rows.py` lines 148 to 161; `backend/src/data/router.py` lines 505,
  517 to 518 and 522 to 538.
- **Evidence (code).** `rs.objs_from_tables(year)` is evaluated as an argument, so it runs
  before `publish_rows` reads its clock (`started`), and `budget_left_s` was computed before
  it. The read builds every model object of the season from the pipeline tables (five
  tables, 40,293 objects for 2026) in the tick's thread, under the pipeline lock. It is
  neither bounded nor counted against that payment; it only shortens what later entries
  get. A tick with one live debt therefore lasts the read plus up to 15 s. The interfaces'
  join notes leave this "open for the review". The read's length was not measured here: it
  needs the production tables, which this review did not reach. It can be read after the
  preparatory ship from a paying tick's run line (`duration_s` less `row_store_send_s`).
- **Evidence (order).** In `_gate` the payment runs after the probes scheduled a cycle and
  before the tick answers; background tasks run only after the answer. So on a match day
  with a slow row store (the case that creates live debts) each tick delays the cycle that
  publishes the new scores to the pages by the read plus up to 15 s, and pays from the
  tables as they were before that cycle, which the cycle's own publish of the same season
  then pays again. The owner's ruling (Differences item 11) is that a slow row store never
  delays a publish of prepared files.
- **Also.** A payment that fails records `row-store-failed` in the tick's run, so the tick
  answers 500 and calls `_probe_due_again()` (`router.py` lines 491 to 495): while a row
  store is down and a live season owes, every five-minute tick probes TBA, not one an hour.
- **Smallest fix.** Start the budget before the read (take `started` in `_pay_live` and pass
  it down, or pass a callable that reads the tables inside `_publish`), and skip the tick's
  payment of a season for which the same tick scheduled a cycle.

### 3. Medium (before the preparatory ship): `legacy-forward-check` is first run inside the ship, after the roll, and stops it

- **Where.** `docs/superpowers/rig/deploy/Makefile` line 359 (`first legacy-forward-check`,
  between `api-routes` and `upload-files`);
  `docs/superpowers/rig/deploy/legacy_forward_check.py` lines 56 to 58, 125 to 145, 160.
- **Evidence (code).** The plan says each belief is "exercised after the preparatory ship
  and before the cutover ship". The check that exercises the forward is itself a stopping
  step of the preparatory ship: the legacy proxy that takes test-forwarded requests does not
  exist before that ship's `upload-proxies`, so the check's first run against production is
  inside it. It compares status, body and every header outside an allowed list for seven
  requests through two Workers, then waits for a `client-limits` line that is written at
  the end of a five-minute interval and is readable in Sentry about a minute later
  (`LINES_WAIT_S` 600).
- **What a failure leaves.** `ship: failed (legacy-forward-check)`: the API Worker, both
  proxies and the server are the new release's, the route is unchanged, and the new pages
  are not uploaded (the site shows the previous build, as after a failed `files-check`).
  No client's answer changes. The causes that would stop it are a difference the check has
  never been calibrated against (one candidate is under "Not verified"), a missing
  `SENTRY_AUTH_TOKEN` (checked at line 160, after the roll), or Sentry's log search being
  slow or unavailable for ten minutes.
- **Every later ship.** The step waits on a production timer inside every ship: five to
  seven minutes between the roll and the pages, where the ship's own rule calls a time to
  `ship: live` over 5 minutes a finding.
- **Smallest fix.** Check `SENTRY_AUTH_TOKEN` with the routing switch's value before
  anything is built (a `test -n` in the ship's opening lines needs no token in the ship
  tests when they set a placeholder that no step uses). Keep the request comparison in the
  first part and move the read-back of the `client-limits` line to the second part, whose
  steps run whatever came before and wait for nothing the pages need.

### 4. Medium (before the cutover ship): the synthetic test files the failure check's own clock as a Worker defect

- **Where.** `api-worker/src/synthetic/classify.ts` lines 111 to 121 (only `/info` is
  compared by status, content type and keys); `api-worker/src/synthetic/generate.ts` lines
  486 to 490 (`/v3/data/failures` asked three ways in the HTTP part, and again in the legacy
  slice).
- **Evidence (a request and a throwaway test).** The failure check's body carries the
  moment it was made: `{"ok":false,"checked":"2026-12-17T19:11:40Z",…}` at the primary API
  address. Side B is the API Worker passing the path through, so the two sides are two
  calls of the server. A throwaway script calling `classify` and `judgeAgain` with two such
  bodies one second apart printed `worker_defect` at `/checked` for the first ask, for later
  asks that agree (`unstable with no evidence`) and for later asks that differ. So whenever
  the two calls fall either side of a second, the line is a Worker defect, the run's verdict
  is `fail`, and condition 4 of "Before the cutover ship" depends on timing. The fixture run
  cannot see it: its clock is fixed.
- **Direction.** The classifier errs toward strictness here; it hides nothing. The harm is
  a gate that fails for no defect, and the habit of reading past a Worker defect.
- **Smallest fix.** Compare `/v3/data/failures` as `/info` is compared, with `checked` left
  out and every other field equal; add its vector to `classify.test.ts`.

### 5. Medium (before the cutover ship): the cutover report's 4xx baseline holds the synthetic test's refusals, and its shares have no margin

- **Where.** `docs/superpowers/rig/deploy/sentry_setup.py` lines 1154 to 1172
  (`_share_verdict`, `_verdict`), 1226 to 1236 (the server's block), 1265 to 1282.
- **Evidence (code).** The server's summary lines cannot tell the synthetic test's requests
  apart, so the server's block over the bake holds them; the report only names their hours.
  The synthetic test's `parameters` part (947 lines) and its HTTP part are made to be
  refused, so they raise the server's 4xx share per family, and the API Worker's 4xx share
  after the cutover is judged "at most" that raised figure. A real client broken by an
  incompatibility raises the API Worker's 4xx share; the comparison is the plan's
  instrument for it (the `refused` forms list covers only forms the bake never saw).
  In the other direction `_share_verdict` compares the two shares exactly: the server's 5xx
  share is zero in most families, so one 5xx among 100 requests reads `above`, which
  decision 27 makes a reason to go back without asking.
- **Smallest fix.** Leave the hours the report already names as synthetic out of the
  server's block (or state both figures), and judge a share as above only past a stated
  margin and a minimum count of failures.

### 6. Medium (before the cutover ship): the user agents that "fell to none" are counted over unequal periods

- **Where.** `sentry_setup.py` lines 1292 to 1330 (`_per_day`, `_user_agents`).
- **Evidence (code).** A user agent is listed when it made at least `MIN_REQUESTS` a day
  over the hours before, and is marked `fell to none` when it has no line after. At the
  1-hour observation the period after is one hour: a client that asks once a day, or in the
  evening only, is marked, and the plan's decision 27 lists "a user agent of the bake that
  stops asking" among the reasons to go back. The report does not print the length of the
  period after beside the mark, nor the client's usual hours.
- **Smallest fix.** Mark `fell to none` only for a user agent whose lines before `AT` fall
  in the same hours of the day as the period after, or print for each how many of the same
  hours before held a request.

### 7. Medium (before the cutover ship): the tick holds the pipeline lock at the minute the daily jobs start

- **Where.** `backend/src/data/router.py` lines 522 to 538; the schedules in
  `backend/src/failures/sources.json` (`*/5 * * * *` for the tick; `30 4`, `30 5` and the
  two later daily jobs, each at minute 30).
- **Evidence (code).** Every daily job starts at the same second as a tick. A daily job
  that finds the pipeline lock held skips for the day and answers `busy`
  (`backend/CLAUDE.md`, "Pipeline lock"). Before this branch a tick held the lock only for
  the live copies' sync; with a live debt it now holds it for the read of a season and up
  to 15 s (finding 2). A skipped daily job is `late` after 26 h. It needs a live debt at
  that minute, which is why it is not higher; after the cutover a live debt is also when the
  API lags.
- **Smallest fix.** With finding 2's fix the hold is bounded by the budget; besides it, let
  a daily job that finds the lock held by a tick wait for it, or move the daily jobs off
  the ticks' minute.

### 8. Low: `deploy.sh backend` still points the pipeline's own calls at the API address

- **Where.** `docs/superpowers/rig/deploy/deploy.sh` line 450
  (`BACKEND_URL=https://$API_DOMAIN`), in the first-time creation of the service.
- **Evidence (code).** After the cutover the API addresses answer the pipeline's paths 404,
  and the tick's background calls ignore their answers (`router.py` lines 196 to 212), so a
  service created by this step would run no cycle until the next roll. Only a first-time
  stand-up runs it.
- **Smallest fix.** Create the service without `BACKEND_URL` and let the roll set it, or
  read `status.url` after the create.

### 9. Low: for a few minutes of the preparatory ship the server's own calls lose their trigger

- **Where.** `docs/superpowers/rig/deploy/proxy/primary.js` lines 40 to 43; the ship's
  order (`upload-proxies` before `roll`).
- **Evidence (code).** The new primary proxy drops every `x-statbotics-*` header. Until the
  roll, the previous revision still sends its own calls through the API address with
  `X-Statbotics-Trigger` (`backend/src/failures/__init__.py` line 230 reads it). A cycle
  started in those minutes carries no trigger on its run lines. No client sends such a
  header for any effect the server has, so the drop is invisible to clients.
- **Smallest fix.** None needed; say it in DEPLOY.md's account of the preparatory ship.

### 10. Low: the `redirect-origin` signature does not hold the API Worker's host

- **Where.** `api-worker/src/synthetic/classify.ts` lines 80 to 89.
- **Evidence (code).** The signature accepts any `https://<host>` on the API Worker's side
  with the same path and query. A redirect naming the wrong address (the test address for a
  forwarded request, say) would be filed as the server's defect. The contained test
  `test/r1/headers.test.ts` holds the host, so this is a gap of the production run only.
- **Smallest fix.** Pass the address asked into `redirectOrigin` and compare it.

### 11. Low: the runner's count of pipeline paths sent to the server cannot be other than zero

- **Where.** `api-worker/scripts/synthetic-test.ts` lines 280 to 283
  (`this.pipelineToServer += 0`, then a throw).
- **Evidence (code).** Pass condition 6 reads the count; the throw is the real guard. The
  printed figure proves nothing.
- **Smallest fix.** Remove the count from the summary and the pass condition, or count
  before throwing.

### 12. Low: `route-flip-check`'s requests are counted as the primary API address's

- **Where.** `api-worker/src/request_class.ts` line 27;
  `docs/superpowers/rig/deploy/route_flip_check.py` line 34.
- **Evidence (code).** A request whose host is not the test address and carries no copy
  token is counted `primary`. The check's 650 requests to the route-test address, about
  half answered by the API Worker, enter the cutover report's block of copies (family
  `other`) and the limits' lines, under a user agent that is not the synthetic test's.
- **Smallest fix.** Send them with the synthetic test's user agent prefix, or count a host
  that is neither API address nor the test address apart.

### 13. Low: three copies of the copy token's comparison

- **Where.** `api-worker/src/request_class.ts` line 47, `api-worker/src/copy/index.ts`
  line 120, `api-worker/src/limits/index.ts` line 123.
- **Evidence (code).** Each compares the token in constant time over SHA-256 digests, and
  each is right; a request with the header is checked three times. Three copies of one
  secret's rule can drift.
- **Smallest fix.** One function, `carriesCopyToken`, used by all three.

### 14. Low: the documentation pages' bytes at the address are not the copies' bytes

- **Where.** `api-worker/src/docs/index.ts` lines 27 to 30; `backend/tests/test_api_docs_copy.py`.
- **Evidence (four requests).** At the primary API address `/openapi.json` is byte for byte
  the copy (24,041 bytes). `/docs`, `/redoc` and `/docs/oauth2-redirect` each carry, before
  `</body>`, Cloudflare's Web Analytics script, which the zone writes into HTML it serves:
  1,310, 1,270 and 3,379 bytes against the copies' 943, 903 and 3,012. The test holds the
  copies to the server's app, which is right; what a client receives after the cutover
  depends on whether Cloudflare writes the script into a Worker's HTML too, and the copy
  names a `content-length` that would then be wrong for a `HEAD`. The synthetic test's HTTP
  part compares these three pages with headers, so it will show the answer.
- **Smallest fix.** After the preparatory ship read the three pages at the test address
  beside the primary API address, and add the outcome to the allowed differences or to the
  server-defect list with its evidence.

## Checked and found sound

- **The route change.** `api-routes` reads the zone's routes, requires exactly one with the
  pattern, and writes one `PUT` only when the script differs: no moment with no route or
  two. `wrangler deploy` writes no zone route when the configuration lists only a custom
  domain (read in the pinned wrangler: `publishRoutes` runs only when a zone route is
  listed), so a later ship's upload of the API Worker leaves the route as `api-routes` set
  it. `route-flip-check` proves that one write swaps a route's Worker with no answer from
  neither, seen from the one location the rig asks from.
- **The window.** The legacy proxy is uploaded before the primary proxy and both before the
  roll and `api-routes`. At the cutover ship the primary proxy already holds phase 3's code
  from the preparatory ship, so a forwarded request in the window is answered by the
  server, its `x-statbotics-*` headers dropped and not copied. Going back runs the same
  order with no state in which either address has no answer.
- **The forward.** No loop (the forward's target is a fixed address whose Worker never
  forwards); the client's address and user agent are read only from a request with a valid
  copy token; the client's own `x-statbotics-*` headers are dropped by the legacy proxy; a
  redirect names the address the client asked. The token's value is proved equal in all
  three Workers before the flip by the test forward (the rig's value against the legacy
  proxy's, then the legacy proxy's against the API Worker's), and its presence by
  `proxy-secrets`; uploads keep it (`keep_bindings`).
- **Passed-through paths.** The origin is a setting, the path is one of two fixed strings
  after decoding, only `user-agent` and `accept` are sent, the body is read under the same
  time limit, nothing is cached, and no answer is a 500 with one error line.
- **Conditional and range requests.** The cache is read by a key string, never by the
  client's request, so no `Range`, `If-None-Match` or `If-Modified-Since` reaches it; the
  Worker sends no `etag`, so Cloudflare answers no 304.
- **Secrets.** No line holds a header; the legacy proxy's 500 names the secret, not its
  value; the rig reads the copy token into its process and removes it from what it prints.
  The test forward gives a token holder nothing but the answers any client gets, counted
  under the legacy address.
- **The documentation copies** are held to the server's app by a test, and
  `/openapi.json` equals production's bytes as of this review.
- **The server's own address** is open to unauthenticated requests as before
  (`--allow-unauthenticated`, service time limit 3,600 s); Cloud Scheduler already calls it.

## Not verified from inside the container

Each needs one observation after the preparatory ship; none is counted as a finding.

- **`content-length` through the forward.** A Worker's request to another Cloudflare zone is
  made with compression asked for; an answer passed back to a client that asked for none is
  decoded and may then carry no `content-length`, where the same answer asked directly
  carries one (seen directly: `content-length: 645` for an uncompressed list of two teams).
  `legacy-forward-check` compares that header, so this would be its first failure
  (finding 3) and a header difference for legacy clients.
- **A deploy of the API Worker under real requests.** Every ship uploads the API Worker,
  which restarts the row store's object; `api-worker/src/row_store.ts` and `routes.ts` have
  no second try, so a read in flight at that moment would be a 500. The design says a
  deploy has no gap. Whether Cloudflare lets a read in flight finish was not tested here;
  phase 2's copies have passed through several ships, and their 5xx lines at those minutes
  would show it.
- **The uptime monitor through Cloudflare.** A request with the monitor's user agent to the
  primary API address's failure check was answered by the server (503, the mirror's own
  state at that time: `job-team-refresh` failed Thu 2026-12-17 06:51 PT). Whether Cloudflare
  treats the monitor's own addresses differently was not seen.
- **How long a season's read from the tables takes** (finding 2).

## Cost estimate after the cutover

From the code's calls, at the plan's rate of about 32,000 public API requests a day (0.96
million a 30-day month), at the prices the plan's Differences item 6 read.

| What | Per API request, from the code | A month | Cost |
|---|---|---|---|
| Worker requests | 1 (a legacy client's request is also 1 in the legacy account) | 0.96 million | $0, inside the plan's 10 million |
| Queue object requests (`ClientQueue`) | 2 (`enter`, `leave`) and at most 1 alarm per client per five minutes | 1.9 to 2.9 million | with the row store's, below |
| Row store requests | at most 1 `inForce` per isolate per 5 s, and 1 `read` when the cache does not hold the answer; the publish protocol's calls are thousands | up to 1.9 million | all objects together 2.9 to 4.8 million, less 1 million included: **$0.29 to $0.57** |
| Object duration | the row store awake all month is about 332,000 GB-s, inside the 400,000 included; the queue objects add about 1,200 to 1,800 GB-s if each can sleep at once after its two calls, and up to about 1.2 million GB-s if each stays billed for about 10 s after a request | | **$0**, or up to about **$15** in the second case |
| Rows read | one page of up to 1,000 rows a read; a sort across every season reads its whole table | inside the 25 billion included at this rate | $0 |
| Rows written | unchanged by the cutover | | the design's table |
| The server at Google | unchanged until phase 6 | | about $20.60, as built |

**About $0.30 to $0.60 a month more than phase 2, and up to about $15 if the queue objects'
idle time is billed.** The design's table allows $0 to $8 for object time. The copying of
phase 2 already sends every request through the same queue objects, so the account's
Durable Objects usage over the bake gives the real figure before the cutover; it should be
read then.

## What a client could notice at the cutover

- Faster answers; a repeated request answered from the cache.
- Tied rows in another order, and the lists whose order the server's plan decides
  (`/v3/matches` with a district, `/v3/team_events` with `norcal` or `socal`, without a
  `metric`) in a stable order.
- Three headers: `x-statbotics-release` added, `x-cloud-trace-context` gone,
  `cf-cache-status: HIT` on a cached answer.
- A slash redirect that names `https` and the address asked, where the server's names
  `http` and its own address.
- `/v3/data/*` (the failure check apart) and `/v3/site/update_curr_year` answered 404.
- A request that carries an `x-statbotics-copy-token` header of its own answered 401 at the
  primary API address.
- Answers that can be older than the pages: up to 5 s after a publish from the cache, 60 s
  for the Upcoming list, and after a stopped or failed send until a tick pays it (a
  recorded failure after 15 minutes).
- A 500 for a request the cache does not hold while the row store cannot be reached, where
  the server would have answered.
- `/info` and the failure check: a 500 with the server's error body after 30 s when the
  server does not answer, where Cloudflare's own error page came after its limit.
- At the legacy API address: one more Worker in the path, so some added time; a 500 naming
  the missing secret if the legacy proxy loses its copy token; possibly no `content-length`
  on an answer asked without compression (not verified).
- The three HTML documentation pages possibly without Cloudflare's analytics script, and so
  with other lengths (finding 14).
- Possibly a 500 for a read in flight at the moment a later ship uploads the API Worker
  (not verified).

## Disposition

Thu 2026-12-17, on `soc/phase3-plan`, by the coordinator's rulings on findings 1 to 7. Each
fix has its test, written to fail first; test files were run one at a time (a production
ship was running on the machine), the whole suites not yet.

| # | Severity | Disposition | Test |
|---|---|---|---|
| 1 | Medium | Fixed as ruled. The ledger keeps `changed_since`, when an entry first owed rows whose inputs changed; `send.overdue` judges a live entry's changed rows by `OWED_LIVE_S` from it, and every debt by `OWED_MAX_S` from `since`. Rows owed only because the code changed keep the long bound. A ledger written before (no `changed_since`) reads its changed rows' age from `since`, the stricter reading. The volume held: a whole-season rebuild at the measured rates (21.8 s for the season, 3 s of digests a publish) is paid by the cycle's publish and one tick, with no failure. A tick once read some values from the tables in other types than the run held (an int where a float column reads back a float, an enum where a JSON column reads back text), so their digests differed and those rows came back as changed; digests are now taken over one typing (`rows._one_typing`), so both paths give the same digest | `test_row_store_changed_rows.py` "a release's rebuild of a whole live season is paid by the next tick and records no failure", "a season read from its tables digests as the run that wrote them"; `test_row_store_owed.py` "rows owed only because the code changed are judged by `OWED_MAX_S` and a real change by `OWED_LIVE_S`", "a real change owed beside a release's rebuild is judged from when it was first owed", "a ledger written before `changed_since` was kept …" |
| 2 | Medium | Fixed as ruled. The tick's budget clock starts before the first read; the read is inside it and, since it cannot be cut short once begun, measured as the tick's figure `row_store_owed_read_s`; a read that spends the budget sends nothing. A tick that scheduled a cycle pays after it, as the last background task, in a tick run of its own. What the payment reads is in interfaces 16.8. The "Also": a payment's `row-store-failed` still answers the tick 500 but no longer re-arms the hourly probe | `test_row_store_owed.py` "the tick's read of the tables is inside its budget and is a run figure", "a tick that schedules a cycle pays after the cycle, never ahead of it", "a tick whose payment fails answers 500 and leaves the hourly probe as it was" |
| 3 | Medium | Fixed as ruled. `legacy-forward-check` runs directly after `upload-proxies`, before the roll; `make ship` checks `SENTRY_AUTH_TOKEN`'s presence by name at its start (the ship tests give a placeholder and run `sentry_report.py` without it, so no test reaches Sentry). The read-back waits at most 390 s (one five-minute interval, Sentry's minute, 30 s), then 30 s for a second client's line; it was 600 and 60 | `test_ship_target.py` "the first part runs `legacy-forward-check` directly after the proxies' upload, before the roll", "a missing `SENTRY_AUTH_TOKEN` fails the ship before anything is built, naming it"; `test_legacy_forward_check.py` "its wait is one limits interval, Sentry's minute and half a minute" |
| 4 | Medium | Fixed as ruled. `/v3/data/failures` is compared whole but for the fields listed as clocks by definition (`CLOCK_FIELDS`: `checked`), with the rule and its reason in the synthetic test document; its 503 is its answer, not a side's 5xx | `classify.test.ts` "/v3/data/failures is compared whole but its `checked` …" (a real difference, another status or a field more is a Worker defect) |
| 5 | Medium | Fixed as ruled. The synthetic test's hours are left out of every block of the bake, the server's and the copies'; the block after is judged against the server's lines in the bake's same hours of the day (the row `like`); a share is `above` only past one request in `MIN_SAMPLE`, and only when the server's block holds the minimum sample; the go-back rule is in numbers in the plan's "The way back" | `test_sentry_setup.py` "cutover-report prints the three blocks …" (rewritten: like hours, synthetic hours out), "a share is above the server's only past one request in the minimum sample" |
| 6 | Medium | Fixed as ruled. Each user agent is printed with its rate a day, an hour in like hours, an hour after and the count expected after; `fell to none` only when none came after and like hours made at least 10 expected (`FELL_MIN`; a Poisson count expected at 10 is 0 about one time in 22,000) | `test_sentry_setup.py` "cutover-report prints the user agents …" (an evening client not marked) |
| 7 | Medium | Fixed at the cause: a tick in the minute a daily job starts (each `M H * * *` schedule of `sources.json`, UTC) pays nothing, so the job finds the lock free; the next tick pays | `test_row_store_owed.py` "a tick at a daily job's minute pays nothing …" at 04:30, 05:30, 06:30 and 07:30 UTC; "the daily jobs' minutes are read from their schedules" |
| 8 | Low | Fixed: `deploy.sh backend` creates the service without `BACKEND_URL`, reads its `run.app` address and sets it at once (read at a call, not at start) | `test_ship_target.py` "the service is created with `BACKEND_URL` its own `run.app` address" |
| 9 | Low | Said in DEPLOY.md's `upload-proxies` step: the minutes until the roll, at the preparatory ship only | — |
| 10 | Low | Fixed: `Observed` carries the host its side asked; `redirect-origin` requires the API Worker's location to name it | `classify.test.ts` "redirect-origin …" (another host is a Worker defect) |
| 11 | Low | Fixed: the count is gone from the runner and its summary; `askServer`'s refusal is the guard, the pass condition's item 6 says so | `runner.test.ts` (the summary prints no such count) |
| 12 | Low | Fixed: `route-flip-check` sends the synthetic test's user agent prefix, so its requests are `synthetic`, out of the latency blocks | `test_route_flip_check.py` |
| 13 | Low | Fixed: `copy/` and `limits/` call `request_class.ts`'s `carriesCopyToken`, the one comparison | the existing copy, limits and forwarded tests |
| 14 | Low | An observation after the preparatory ship, with two others the review lists, written into the plan's "Before the cutover ship" as conditions 11 to 13, each with its command; Cloudflare's Web Analytics documentation read for the beacon's scope (every page of a proxied zone by default, per hostname and path by its rules, none for `no-transform`; Worker answers not excluded, as the proxy's show) | — |
