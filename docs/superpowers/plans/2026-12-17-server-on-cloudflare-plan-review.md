# The mirror's server on Cloudflare: adversarial review of the build plan

Reviewed Thu 2026-12-17 (Pacific), before any code is written:
[the plan](2026-12-17-server-on-cloudflare-plan.md),
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md) and
[the progress file](2026-12-17-server-on-cloudflare-progress.md), against
[the design](../specs/2026-12-16-server-on-cloudflare-design.md), the root
[CLAUDE.md](../../../CLAUDE.md), [backend/CLAUDE.md](../../../backend/CLAUDE.md),
[the deploy guide](../rig/deploy/DEPLOY.md) and the code the plan names.

Every finding below was checked against the documents and the code; the evidence column
of each says where. "Plan" and "interfaces" name the two documents above; section numbers
are theirs. Terms are the design's and the interfaces'.

Counts: 3 High, 13 Medium, 8 Low.

## Findings

### High

**1. The first ship of phase 1 stops at `settings-check`.**

- Place: plan, coordinator step 3; interfaces 1 (the pipeline's settings) and 11
  (`make ship`).
- Evidence: `make ship` runs `settings-check` first, and it stops the ship when the live
  service lacks a name of `python3 -m src.settings --list service`
  (`docs/superpowers/rig/deploy/settings_check.py`). That list is `REQUIRED_SERVICE` less
  `SET_BY_ROLL` (`backend/src/settings.py`, `main`). The interfaces put `ROW_STORE_TOKEN`
  in `REQUIRED_SERVICE` and only `ROW_STORE_URL` and `ROW_STORE_SEND` in `SET_BY_ROLL`;
  the token reaches the service through the roll's `--update-secrets`. Before the first
  roll the live service holds no `ROW_STORE_TOKEN`, so the first step of the first ship
  prints `missing setting on the service: ROW_STORE_TOKEN` and nothing ships. Step 3's
  `make row-store-token` writes the secret at Google only; it does not attach it to the
  service.
- Smallest fix: name the settings the roll attaches as secrets in `src/settings.py` (a
  list beside `SET_BY_ROLL`) and leave them out of `--list service`, with
  `test_ship_target.py` comparing the roll's `--update-secrets` names with that list.

**2. Decision 6 makes a fault at the test address stall the server at every tick, which
the design says phase 1 cannot do; the choice is the owner's.**

- Place: plan, "Decisions this plan adds" 6, and "What the design leaves open" 9;
  interfaces 6.3.
- Evidence: the design's phase 1 says "Its failure costs nothing a client sees" and "the
  server is otherwise untouched". The plan sends to the row store before the snapshot, so
  a refused send leaves no snapshot and, as `backend/src/data/main.py` states at the
  partial publish ("writes no snapshot: the next tick sees the same change, runs the
  cycle again"), every tick runs the partial run again. The pipeline shares the server's
  process (the design's "What is wrong", second cause), so each tick stalls the API for a
  partial run (10 to 51 s) plus the send's retries: three tries of
  `ROW_STORE_TIMEOUT_S` 30 s with waits of 1 and 3 s, up to 94 s. Nothing in the plan
  bounds how long this lasts: it continues until a person ships `ROW_STORE_SEND=0`. It
  also records `row-store-failed`, a failure kind, so the failure check answers 503 for
  a component no client reads.
- Why the rerun is not needed: a publish sends the rows whose hash differs from the
  last-sent record (interfaces 6.3 and 6.4), not from the snapshot. A send that failed is
  made good by the next publish of that season whether or not the snapshot was written.
  The rerun buys only freshness of the row store, which no client reads in phases 1
  and 2.
- Smallest fix: in phases 1 and 2 send after the snapshot, as the check already runs, so
  that a refused send is a recorded failure and no rerun; move the send before the
  snapshot in phase 3, when clients read the row store. If the plan keeps the send before
  the snapshot, that is a degradation of production the design did not decide: it goes
  to the owner as an open choice in the design, with the stall figures above, before
  phase 1 ships with `ROW_STORE_SEND=1`.

**3. Step 0 does not make the phase 1 units independent: the Python side has no
skeleton, and three units need another unit's files to pass their own tests.**

- Place: plan, "How the build runs" and step 0; interfaces 14 and 15.
- Evidence:
  - Interfaces 15 item 4 stubs every file under `api-worker/`; for Python step 0 writes
    only `schema.py`, `schema.json` and their test. `rows.py`, `client.py`, `send.py`
    (P1), `boards.py` (W2) and `backend/tests/fake_row_store.py` (P1) do not exist in any
    other unit's worktree.
  - P1's `build_rows` calls W2's `boards.season_board_columns` (interfaces 6.1). In P1's
    worktree that module is absent, so P1's tests "rows built from a run's objects equal
    rows built from the Parquet the run wrote" and "`rows.jsonl` is `build_rows` over the
    API fixture" cannot pass, and `rows.jsonl` written there lacks the matches table's
    extra columns.
  - P2 "consumes interfaces 6.1 to 6.3 (against the fake until P1 merges)". The only fake
    is the row store's, and it is P1's file. P2's main test asserts row counts per table
    from two runs, which needs P1's real `build_rows` and `send_season`.
  - D1 changes the roll's `--update-env-vars` and the jobs' settings while P1 changes
    `backend/src/settings.py`; `test_ship_target.py` compares the two
    (`settings_list("roll")`, `settings_list("job")`). In D1's worktree alone the deploy
    suite cannot pass, though the plan asks each unit to finish with its suites passing.
  - The TypeScript guard's scope gains `api-worker/src/**` only when D1 merges
    (`frontend/tests/fallbacks.test.mjs` scopes are `frontend/…` only), yet W1, W2, W3
    and C1 must each "classify every flagged site in the unit's files" and report counts
    with no guard that flags them.
  - The coordinator's join (step 1) does not list making `rows.jsonl` and
    `row_store_board_vectors.json` again after W2 and P1 have merged, though the plan
    says the vectors file "is made again at the join".
- Smallest fix: step 0 also writes (a) the Python signatures of interfaces 6.1 to 6.3
  and 7.5 with bodies raising `NotImplementedError`, (b) `fake_row_store.py`, which
  follows from the contract vectors step 0 already writes, (c) the new setting names in
  `src/settings.py`, and (d) the guard's new scope. P2 starts when P1 and W2 have
  merged. Coordinator step 1 names the two files made again at the join and by which
  command.

### Medium

**4. Nothing grants the service's account access to the new secret.**

- Place: interfaces 11, `make row-store-token`; plan, D1's `test_row_store_token.py`.
- Evidence: access to a secret is granted one secret at a time
  (`docs/superpowers/rig/deploy/deploy.sh`, `step_secrets`: an `add-iam-policy-binding`
  per secret for the compute account). `row_store_token.py` as described creates
  `row-store-token` and adds versions, and no test or step grants the binding, so the
  roll's `--update-secrets ROW_STORE_TOKEN=row-store-token:latest` is refused.
- Smallest fix: `row_store_token.py` grants the binding when it creates the secret, with
  a test line for it.

**5. `deploy-api-worker` does not say which account's credentials `wrangler` gets.**

- Place: interfaces 11; plan, D1's `test_ship_target.py`; plan, "Global constraints"
  (secrets).
- Evidence: `wrangler` reads `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. In this
  repository those names are the legacy account's (`deploy.sh` header; the plan's own
  list), and the primary account's are `POPCORNPENGUINS_CLOUDFLARE_*`. The existing site
  upload maps them explicitly (`Makefile`, `SITE_DEPLOY`). The interfaces' command for
  the API Worker shows no mapping, and D1's test checks only the `--var` values. With
  the legacy token in the environment, as the design says it is, an unmapped
  `wrangler deploy` uploads the API Worker to the legacy account.
- Smallest fix: the command of interfaces 11 sets both variables from the primary
  account's, and `test_ship_target.py` asserts it for `deploy-api-worker` and for the
  token commands.

**6. `make ship` would upload an `api-worker/` that is not on the branch.**

- Place: plan, D1; interfaces 11.
- Evidence: `check-deploy-src` refuses uncommitted changes only under `backend` and
  `frontend` (`Makefile`, `git status --porcelain -- backend frontend`). `api-worker/`
  and, in phase 2, `docs/superpowers/rig/deploy/proxy/` are deployed and not checked, so
  "production is the branch history" no longer holds for them.
- Smallest fix: D1 adds `api-worker` (Q4 adds the proxy folder) to that check, with a
  test.

**7. Between the first ship and `make row-store-token SYNC=1` the API Worker is public
with no token set, and no test says it refuses then.**

- Place: plan, coordinator steps 3 and 4; W1's `publish.test.ts`.
- Evidence: step 3 ships the Worker; step 4 gives it `ROW_STORE_TOKEN`. In between,
  `env.ROW_STORE_TOKEN` is undefined at a public address. The listed refusals are "no
  token, wrong token" on the request's side; none is "the Worker holds no token". A
  comparison written against an undefined value can accept `Bearer undefined` or an
  empty header.
- Smallest fix: one more case in `publish.test.ts`: "with `ROW_STORE_TOKEN` unset or
  empty every call is 401 and nothing is written".

**8. The token's use after it is made is not specified: a second `make row-store-token`
stops every publish until the next ship, and two rig commands need the token on the
coordinator's machine.**

- Place: plan, decision 8, "Global constraints" (secrets), coordinator step 4;
  interfaces 11 and 12.
- Evidence:
  - The service takes `row-store-token:latest` when an instance starts. Running
    `make row-store-token` again changes the Worker's secret at once and the service's
    only at the next roll; until then every send is 401, which is not retried, so with
    the plan as written every tick fails (finding 2). No step says a ship follows.
  - `make api-worker-sentry-test` calls `/_row-store/main/meta` "with the token", and the
    calibration run sends the contract vectors to the replay row store. Both run where
    the coordinator runs. The plan lists `ROW_STORE_TOKEN` among secrets that "come from
    environment variables", yet the token is never in that environment by decision 8. How
    these commands obtain it, and that it appears in no argument or output, is tested
    only for `row_store_token.py`.
- Smallest fix: state that `make row-store-token` is followed by `make ship` in the same
  step (or have it refuse while the service holds an older version); state that the two
  rig commands read the secret from Google's secret store into the process and send it
  in a header, never on a command line, and extend the "appears in no output, argument
  or file" test to them; take `ROW_STORE_TOKEN` and `COPY_TOKEN` out of the list of the
  coordinator's environment variables.

**9. Nothing serialises the fill against a publish, and the row store is never checked
whole after sending is switched on.**

- Place: interfaces 5 (`POST /publish`), 6.5 and 11; plan, coordinator steps 5, 6
  and 13.
- Evidence:
  - "A publish left open by a failed one is replaced": a fill's `POST /publish` while the
    service's publish is open makes the service's next batch a 409, recorded
    `row-store-failed`, and the reverse. `make reprocess-year` pauses the scheduled jobs
    for exactly this reason (`Makefile`); `make row-store-fill` as specified does not,
    and it is the named repair once `ROW_STORE_SEND=1`.
  - The fill of step 5 runs with sending off; sending is switched on by a later pull
    request and ship (step 6). A past season's recompute or a team refresh in between
    changes tables the row store does not get, and the check after a publish compares
    only the tables that publish changed. The difference stays unseen until that season
    is next published, which for a past season is about a month.
- Smallest fix: `make row-store-fill` pauses the scheduled jobs as `make reprocess-year`
  does; coordinator step 6 ends with `make row-store-fill CHECK_ONLY=1`, every line
  `equal=yes`, and step 13 requires the same before phase 1 is marked verified.

**10. Two new carry-on sites do not say where their failure stays visible.**

- Place: interfaces 5 (retries), 7.6 (the publish probe), 1 (run figures); plan,
  "Global constraints" (the Fallbacks rule).
- Evidence: the review lens asks, for every new retry or catch, where the failure stays
  visible. A send that succeeds on its second or third try leaves no trace: the figures
  of interfaces 1 hold no retry count, where the existing stores have `r2_retries` and
  the note `store-retrying`. "The probe's reads never fail the batch's answer" names no
  attribute or count for a failed probe read, so a probe that always fails looks like a
  publish with no probe lines.
- Smallest fix: a count `row_store_retries` in the run figures; a `probe_failed`
  attribute on the `publish-probe` line, with a test line for each.

**11. `/v3/matches` filters any `district` through the events table, not only the two
California halves; the interfaces cover only the halves.**

- Place: interfaces 7.1 (query shapes) and 9.4 (b); plan, decision 14.
- Evidence: `get_matches` calls `_event_district(year, district)` for every `district`
  (`backend/src/db_duckdb/main.py`); the matches model has no `district` column. Only
  `get_team_events` limits the subquery to the halves. The research says the subquery
  reorders rows for "district filters on team events and matches". As written, the
  Worker's shape for `/v3/matches?district=fim` is undefined, and the rule "equal under
  ties" (b) will report such a list without `metric` as a difference.
- Smallest fix: interfaces 7.1 states that `/v3/matches` filters any `district` through
  `events`; 9.4 (b) reads "`/v3/matches` with any `district`, or `/v3/team_events` with
  `norcal` or `socal`".

**12. The replay cannot run as written, and its grouping is stated two ways.**

- Place: plan, decision 11, "Costs this plan adds", P2's tests, coordinator step 8;
  interfaces 6.6 and 11.
- Evidence:
  - Decision 11 and P2's test group a day's matches "by the minute of their time"; the
    costs paragraph says "about 12 publishes an hour of match play", which is one every
    five minutes. On the busiest day (38 events) the two differ several times over in
    job hours.
  - Nothing brings the replay row store to the state at the day's start, before the
    first run or between the eight runs of step 8. `make row-store-fill` has no `STORE`
    argument in interfaces 11 though the command has `--store`. A first publish against
    an empty or end-of-season store is not a match day's publish.
  - The replay must write "nothing to Google's storage or R2", yet it runs inside
    `failures.run("job-replay")`, which writes the source's failure record to the private
    R2 bucket at the run's end ([backend/CLAUDE.md](../../../backend/CLAUDE.md),
    "Failures and Sentry"), and the last-sent record of interfaces 6.4 is an object in
    Google's storage.
  - The design says the two days are replayed "match by match" and that phase 1
    "replace[s] the computed write figures with measured ones". Grouping, and holding
    rankings and alliances fixed, changes what is measured. The plan records the reason;
    the design does not record the difference.
- Smallest fix: one grouping, stated once; a named step and command that sets the replay
  row store to the day's start; the replay's last-sent record kept in memory and the
  test's sentence reworded to except the failure record; the difference from "match by
  match" entered in the design's differences section so the owner sees it.

**13. Three things the Worker must do have no owning unit or no interface.**

- Place: interfaces 8, 11 and 14; plan, W3 and the Verification table.
- Evidence:
  - The targets `row-store-timing` and `idle-probes` are W3's in interfaces 11, but the
    `Makefile` and `DEPLOY.md` are D1's in interfaces 14, and `test_rig_documents.py`
    requires every named target to exist.
  - `make api-worker-sentry-test` relies on a `sentry-test` line written when
    `/_row-store/main/meta` is read; the functions of interfaces 8 (`request`,
    `publishProbe`, `idleProbe`, `flush`) hold none for it, and it is unclear whether
    every read of `meta` writes a line.
  - The design says a request that fails because the row store cannot be reached is "a
    5xx, which is a Sentry issue". Interfaces 8 defines log lines only; no unit owns
    sending an error from the Worker and no test in the Verification table shows it.
- Smallest fix: interfaces 14 gives D1 the two targets' `Makefile` lines (W3 owns the
  reader they call); interfaces 8 gains the test line's function and an error function
  with its owner (W3) and a test in `lines.test.ts`.

**14. The rule that decides between paced batches and two row stores does not say which
reads decide.**

- Place: plan, coordinator step 9; W3's `row-store-timing` test; interfaces 11.
- Evidence: the design's rule is "the 99th percentile of test reads during publishes is
  over 1 second, half the target". Two seconds is the target of lookups; a bulk page's
  target is 5 s and it measured 556 ms with no load. The probe times a lookup and a bulk
  page, and the verdict line is described only as "the 99th percentile". If the bulk
  page's percentile decides, the outcome that costs up to $64 a competition season is
  chosen on a figure the design holds to a different target.
- Smallest fix: state in interfaces 11 which figure the verdict reads (the lookup's, by
  the design's "half the target") and print both.

**15. No test says a client's identity headers are ignored without a valid copy token.**

- Place: interfaces 10; plan, Q1 and Q3 tests.
- Evidence: the design of interfaces 10 is sound: the proxy builds the copy afresh and
  sets `x-statbotics-client-ip` from `CF-Connecting-IP`, which a client cannot set, and
  the API Worker reads those headers only with a valid `x-statbotics-copy-token`. The
  tests assert only the positive case ("a copy's client is read from its headers"). The
  limits are built in phase 2 and enforced in phase 3; a Worker that read the headers
  from any request would let a client choose its own identity and escape both limits.
- Smallest fix: Q3: "a request without a valid copy token is identified by its own
  address, whatever `x-statbotics-client-*` headers it carries"; Q1: "an
  `x-statbotics-*` header sent by the client is not passed into the copy". The copy
  token is compared in constant time, as the row store token is.

**16. Whether a proxy upload keeps the Worker's secret rests on no observation.**

- Place: plan, Q4 (`upload-proxies` in every ship, `make copy-token` once);
  interfaces 10 and 11.
- Evidence: the proxies are uploaded by a plain `PUT` of the script
  (`deploy.sh`, `put_proxy_script`), and the code records that such an upload "resets
  the Worker's observability setting to none (seen Wed 12-16)". The plan puts
  `COPY_TOKEN` on the proxies once and then uploads them at every ship. Nothing observed
  shows the secret survives that upload; if it does not, every copy after the second
  ship is 401. How `COPY_REQUESTS` reaches the two scripts is also unstated.
- Smallest fix: a calibration step in phase 2 (upload, then read the script's bindings)
  before the first ship that copies, recorded as seen; or `upload-proxies` sets the
  secret at each upload from the value held by the API Worker's side of the rig.

### Low

**17. "Tests reach nothing outside" is asserted, not enforced, for the Worker suite.**
Place: plan, Verification, row "The API Worker's tests run on Cloudflare's local
runtime". Evidence: the cell names no test, and the local runtime lets a Worker's
`fetch` reach the network unless the suite's configuration refuses it. Fix: step 0's
`vitest.config.ts` refuses every outbound request, and one test in `test/w1/` shows a
`fetch` to an outside address fails.

**18. The calibration run names a read that cannot show what it is for.** Place: plan,
coordinator step 4; interfaces 12. Evidence: "the boolean storage read through
`/_row-store/main/keys`": `keys` answers key and hash pairs only (interfaces 5), and at
step 4 `main` is empty (the fill is step 5). The contract vectors also hold absolute
publish numbers, which a store that has been used does not repeat. Fix: read the boolean
through a public route's filter on the replay row store after its vectors; compare
publish numbers relative to the first answer.

**19. Review focus 1 claims more than the mechanism gives.** Place: plan, "Review focus"
1. Evidence: the last-sent record is written after the commit (interfaces 6.3), so after
a send refused part way the next run sends every changed row again, not "exactly what
the row store lacks". The rows are idempotent, so the result is right; the sentence and
the test's title ("sends the rest") are not. Fix: reword both to "sends the publish's
rows again and the check agrees".

**20. `ROW_STORE_SEND` has no end and no check of its value.** Place: plan, phase 1 "the
way back", phase 3 outline; interfaces 6.3. Evidence: the switch is the design's way
back for phase 1 and is not a fallback under the repository's rule: it is a required
setting, set by the roll, with nothing absent. From phase 3 the row store answers
clients, and a ship with `0` would make the public API stale with nothing recorded; the
phase 3 outline does not retire the switch. `publish_rows` does "nothing when
`ROW_STORE_SEND` is `"0"`", so any other value, a mistyped one included, sends. Fix:
`settings.py` refuses a value other than `0` or `1`; the phase 3 outline removes the
switch or has `api-worker-check` fail when it is `0` while the API addresses are served
by the API Worker.

**21. The Worker's summary lines share a name with the server's, and two existing
readers do not filter.** Place: interfaces 8.1; plan, W3. Evidence: `_stalled` and
`_gaps` in `sentry_setup.py` query `event:summary` with no `part`. A gap is an interval
with no summary line from the server; the Worker's lines would fill it. W3's test names
only the side-by-side table. Fix: a test line "stalls and gaps are read from the
server's lines only".

**22. Two things a client can observe are in no test.** Place: plan, Verification;
interfaces 1 and 7.2. Evidence: the row store's place (`locationHint: "enam"`, the
design's "eastern North America") has no test; the answer comparison compares status,
content type and body, so response headers are not held to the server's, and the Worker
adds `x-statbotics-release` and three `x-row-store-*` headers to every public answer.
Fix: one test that every `get` passes the hint; a sentence in the interfaces that the
added headers are intended, with the server's other headers compared once by
`make compare-live`.

**23. Decision 14 widens the one exception the owner approved.** Place: plan, decision
14. Evidence: the design allows one difference, the order of rows that tie in a sort.
Decision 14 adds lists with no sort at all. The research supports the fact (row order
"except where a subquery reorders it"). Fix: enter it in the design's differences
section so the owner sees it; no change to the build.

**24. The plan adds identifiers and the design has no section for them.** Place:
interfaces 3, 5 and 8.4. Evidence: new are the publish number, the row key and order
key, the row hash, the store names `main` and `replay`, and the client id (16 hex of a
hash of address and user agent). They are documented in the interfaces; the standing
lens asks for a "New entities & identifiers" section in the design and a pointer for the
owner. Fix: add that section to the design, citing interfaces 3, 5 and 8.4.

## The four points of the charge

1. **Verification.** The section exists and maps the phase 1 and phase 2 guarantees to
   named tests with commands. Gaps: findings 13 (the 5xx as a Sentry issue), 17 and 22.
   No test's length is set by a production timer: the pause, retry waits, time-out, the
   5-second read, the queue wait, the budget minute and the line interval are settings
   or clocks.
2. **Independence.** Not as written: finding 3, and finding 13 for the `Makefile`.
   No source file other than the allowed-fallbacks list is owned by two units.
3. **Decisions.** Decision 6: finding 2 (the owner's). `ROW_STORE_SEND=0`: not a
   fallback; finding 20. The secret: generation by a rig command is consistent with the
   rules (never printed, never on disk, passed by standard input); findings 1, 4, 7
   and 8 are about what follows. Client address in headers: not spoofable as designed;
   finding 15. Production unchanged by phase 1: except finding 2, and the `/v3/year`
   fix the design asks for. Decisions 11 and 14 differ from the approved design and are
   owner-visible: findings 12 and 23. Decisions 1 to 5, 7, 9, 10, 12, 13 and 15 to 20
   are consistent with the design and the rules.
4. **Cannot be built or shipped as written.** Findings 1, 4, 5, 6, 12 and 16.

## Per-lens dispositions

- **Lens 1, identity and entities.** Finding 24. No ephemeral id becomes a durable key:
  the publish number is used only as a cache key and a protocol handle; rows are keyed
  by the models' own `pk()`.
- **Lens 2, single source of knowledge.** Pass, checked: the schema is one file read by
  both sides (`schema.json`); the protocol is one set of contract vectors run on both
  sides; the board rules keep their one definition in Python (decision 12); the stored
  answer is made by one function. The FastAPI parameter rules exist twice (Python and
  `params.ts`), which the design accepts and the edge-case set guards.
- **Lens 3, state and caching.** Findings 9 and 12 (concurrency, the replay store's
  state). The row store and the last-sent record are stated as derived from the pipeline
  tables and rebuildable by the fill; the cache is keyed by the publish number, with no
  manual step.
- **Lens 4, config, secrets and environment.** Findings 1, 4, 5, 7, 8 and 20. New
  settings are named with their home and typed read; missing ones fail closed.
- **Lens 5, layering and placement.** Finding 13. The publish protocol sits behind a
  token and the public routes outside it, as stated; no new provider layer.
- **Lens 6, succession.** Finding 20 (the switch outlives its use). The probes have a
  stated end ("switch off by a setting once phase 1's questions are answered"); the
  plan does not say when their code is removed, which the phase 3 detail should.
- **Lens 7, vocabulary.** Pass with one note: `event: "summary"` and `"slow"` name both
  the server's and the Worker's lines, told apart only by `part` (finding 21). The
  interfaces define each new term once and the plan uses them consistently.
- **Lens 8, security invariants.** Findings 7, 8 and 15. Checked: no route or line
  prints the environment or a header; refusal bodies name nothing of the request; the
  limits' lines carry no address. The invariants touched (secrets only in named
  variables, never printed) are named in the plan's "Global constraints".
- **Lens 9, proportionality.** No mechanism in the plan defends against a principal.
  Costs the hand-off should name: the legacy account's token becomes required by every
  ship from phase 2; `make row-store-token` and `make copy-token` are new operator
  steps; the replay's job hours (finding 12 leaves their size unclear). The fixes above
  were kept to the smallest that removes the defect; finding 2's preferred fix removes a
  mechanism and adds none.

## Disposition

Applied Thu 2026-12-17 to the plan, the interfaces and the progress file.

| Finding | Disposition |
|---|---|
| 1 First ship stops at `settings-check` | Fixed: `SET_BY_ROLL_SECRETS` beside `SET_BY_ROLL`, left out of `--list service`; the roll's `--update-secrets` names tested against `--list roll-secrets` (interfaces 1, 11; plan step 0, decision 8) |
| 2 Decision 6 stalls the server | Fixed by the coordinator's ruling: in phases 1 and 2 the send runs after the snapshot, within a 15 s budget (reason in interfaces 5), a failure recorded and never repeated; `ROW_STORE_SEND` ends at phase 3 and refuses values other than 0 or 1 (interfaces 1, 6.3; decision 6) |
| 3 Units not independent | Fixed: step 0 writes the Python skeleton, the fake row store, the settings with the roll's lines and the guard's scope; `with_boards` is the one seam P1's tests stand in for; P2 starts after P1 and W2; the join remakes `rows.jsonl` and the board vectors by named scripts; `test_ship_target.py` has one owner (interfaces 6.1, 9.1, 14, 15; plan "How the build runs", coordinator step 1) |
| 4 No access grant | Fixed: `make row-store-token` grants the compute account, tested (interfaces 11; D1) |
| 5 `wrangler` credentials | Fixed: every primary-account `wrangler` call maps the prefixed variables, tested (interfaces 11; D1) |
| 6 `api-worker/` not checked by `check-deploy-src` | Fixed: D1 adds `api-worker`, Q4 the proxy folder, each tested |
| 7 Worker with no token | Fixed: `publish.test.ts` "with `ROW_STORE_TOKEN` unset or empty every call is 401" (Review focus 4) |
| 8 Token after it is made | Fixed: `make row-store-token` is safe to run twice and makes a new value only with `ROTATE=1`, followed by a ship; rig commands read it from Google's secret store into the process; the token left out of the operator's variables (interfaces 11; global constraints) |
| 9 Fill against publishes; no whole check | Fixed: `make row-store-fill` pauses the scheduled jobs; steps 6 and 13 end with `CHECK_ONLY=1`, all equal |
| 10 Retries and failed probes invisible | Fixed: `row_store_retries` figure; `probe_failed` on the `publish-probe` line, each tested |
| 11 `/v3/matches` with any district | Fixed in interfaces 7.1 and 9.4 (b); W1 and C1 tests |
| 12 Replay cannot run as written | Fixed: one grouping (one minute of match time), costs restated; publish 0 sets the replay row store to the day's start; record in memory; the failure record excepted; the difference listed in the plan's "Differences from the approved design" |
| 13 Worker functions with no owner | Fixed: `Makefile` lines D1, readers W3; `lines.error` and `lines.sentryTest` with a route and tests (interfaces 7.1, 8, 11) |
| 14 Which reads decide the rule | Fixed: the lookup's 99th percentile decides, the bulk page printed beside it (interfaces 11; decision 21) |
| 15 Spoofed client headers | Fixed: Q3 and Q1 negative tests; constant-time copy token comparison (interfaces 10) |
| 16 Proxy secret after upload | Kept as an observation, by the coordinator's ruling: phase 2's first step observes it before any ship copies, with the change named if it does not survive (interfaces 10; phase 2 step 1) |
| 17 Outbound fetch not refused | Fixed: step 0's `vitest.config.ts` refuses it and `test/step0/` shows it |
| 18 Calibration read | Fixed: the boolean read through a public route's filter after the fill; publish numbers relative (interfaces 12) |
| 19 Review focus 1 overclaims | Fixed: reworded to the accumulated difference sent by the next publish |
| 20 `ROW_STORE_SEND` without end or check | Fixed with finding 2 |
| 21 Summary readers do not filter | Fixed: W3 test "stalls and gaps are read from the server's lines only" (interfaces 8.1) |
| 22 Location hint and headers untested | Fixed: `rowStore` passes the hint, tested; the added headers stated, the others compared by `make compare-live HEADERS=1` |
| 23 Decision 14 widens the exception | Fixed: listed in the plan's "Differences from the approved design"; the design records no such section of its own, so the plan's suffices |
| 24 New identifiers | Fixed in the plan's "Differences from the approved design", item 3, pointing to interfaces 3, 5 and 8.4; the design itself is left unchanged, as for 23 |
