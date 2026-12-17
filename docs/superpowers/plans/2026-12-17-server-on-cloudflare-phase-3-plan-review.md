# The mirror's server on Cloudflare: review of the phase 3 plan

Adversarial review of phase 3 of [the plan](2026-12-17-server-on-cloudflare-plan.md) as
written at commit `ce4b37d6` (Thu 2026-12-17), before any phase 3 code exists. Read
against [the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md) section 16,
[the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md),
[the progress file](2026-12-17-server-on-cloudflare-progress.md), the root
[CLAUDE.md](../../../CLAUDE.md), [DEPLOY.md](../rig/deploy/DEPLOY.md) and the code
(`api-worker/`, `docs/superpowers/rig/deploy/`, `backend/src/`,
`frontend/src/api/serverExceptions.ts`). Every finding below was checked against those
files or against read-only GETs of the primary API address and the test address made
Thu 2026-12-17 07:38 to 07:45 PT. Nothing was changed anywhere; the plan is not edited.

Terms are the plan's (interfaces 16.1): the API addresses, the primary API address, the
legacy API address, the server's own address, the test address, the routing switch, the
preparatory ship, the cutover ship, the bake, a forwarded request, a passed-through path.

**Counts:** 1 High, 8 Medium, 11 Low.

## What was checked and holds

Stated so that silence is not read as a pass.

- **Callers of the paths that become 404.** The pipeline's own calls are the five
  `requests.get` calls through `constants.backend_url()` (`src/data/router.py` 195 to 210,
  `src/data/main.py` 736); all move with `BACKEND_URL`. Cloud Scheduler already calls the
  server's own address (`deploy.sh step_scheduler`). The five `make` targets that call the
  pipeline's paths at `$(API_URL)` (`Makefile` 361 to 377) are D3's to move. No GitHub
  workflow names an API address. Inside `make ship`, `ship-check` reads `/info`,
  `failure-check` reads `/v3/data/failures`, `check-prepared` reads the data address only,
  and `make smoke`, `make info`, `make verify-web`, `make verify-trailing` and
  `make sentry-open` read `/`, `/info`, public routes or the failure check: each has a
  destination after the cutover. One rig caller is left (finding 13).
- **Old tabs of retained builds.** The server has answered only the two page exceptions
  under `/v3/site` since commit `031008f4` (Tue 2026-12-15 08:54 PT), so a tab of any
  retained build that asks another `/v3/site` path already receives the server's 404 and
  receives the same bytes after the cutover. The two page exceptions keep their address,
  and their CORS headers for a request with an `Origin` are kept (decision 28).
- **Passing through is not a second address.** `/info` and the failure check have one
  source, the server; a server that does not answer is a 500 and a Sentry error, with no
  other source tried. The Google dependency this keeps is recorded for phase 4 (decision
  23, interfaces 16.5, the phase 4 outline's first item).
- **`wrangler deploy` does not disturb the route `api-routes` writes.** `wrangler.toml`
  holds only a custom domain, and wrangler writes zone routes only when its configuration
  holds a route (`triggersDeploy`: `if (routesOnly.length > 0)`), so the API Worker's
  upload at every ship leaves the primary zone's route as `api-routes` set it.
- **The route table matches the server as built.** `ROUTES` in `api-worker/src/routes.ts`
  names the 12 public routes and the two page exceptions with the parameters of
  `backend/src/api/*.py` and `backend/src/site/match.py`; none is missing (but see
  finding 15 for what holds it there).
- **Going back loses no state.** The row store keeps receiving every publish whichever
  way the routing switch points; the cache is keyed by the publish number, so entries made
  before a way back are not answered after going forward again; `COPY_REQUESTS=1` stays in
  `ship.env`, so the copying resumes.
- **The header baseline of the production run is the proxied answer.** The synthetic
  test's HTTP part asks the primary API address, not the server's own address. Read
  Thu 2026-12-17 07:38 PT: the primary API address answers `/v3/team/254` with no `age`,
  `last-modified`, `accept-ranges` or `access-control-allow-origin` when no `Origin` is
  sent, and with `access-control-allow-origin: *` and `access-control-allow-credentials:
  true` when one is; the test address adds the four headers decision 28 removes. The
  plan's reading is confirmed.

## Findings

### 1. High: the legacy API address's new path is first exercised by real clients at the cutover ship

**Place.** "The routing after the cutover" (the legacy API address); interfaces 16.4 and
16.12; "Before the cutover ship"; the synthetic test's "Terms" (sides A and B).

**Evidence.**

- Interfaces 16.12 says a Worker's request to a host of another account's zone running
  that zone's Worker is "seen for a custom domain … believed for a route", and names as
  its observation "the cutover ship's `api-worker-check` reading `/v3/` at the legacy API
  address". The belief is load-bearing and its first observation is production itself.
- The primary API address's DNS record is a placeholder (`cf_ensure_record`: `AAAA 100::`,
  proxied). If the route's Worker does not run for the forwarded request, the request has
  no origin to reach and every legacy client receives an error.
- The legacy proxy is uploaded at `upload-proxies` (`Makefile` 331), before `roll`;
  `api-worker-check` runs in the ship's second part, after `upload-files`, `files-check`
  and `upload-pages` (`Makefile` 341), and not at all when a first-part step fails
  (`Makefile` 336). A fault is therefore seen minutes after legacy clients first meet it,
  and repaired by a second whole ship.
- No condition of "Before the cutover ship" and no part of the synthetic test asks the
  legacy API address through the forward: side A is the server, side B the test address.
  After the cutover the only checks of the legacy API address are the release header on
  `/v3/` and the presence of summary lines; its headers, `content-length`, encodings and
  bulk pages are compared with nothing.
- Not verified here, and part of the same unobserved step: whether a client header such
  as `cf-connecting-ip`, passed on by the legacy proxy with "the client's headers", is
  accepted on a request from one Cloudflare zone to another.

**Smallest fix.** Exercise the forward before any client depends on it, in the
preparatory ship: the legacy proxy forwards a request that carries the copy token in a
header (and only such a request) to the primary API address while the routing switch is
still `statbotics-proxy`; one rig read through the legacy API address then shows the
primary zone's route running for a forwarded request (the answer is the server's through
the primary proxy, not an error from the placeholder record), and the same read with the
test address as target shows the API Worker's handling of a forwarded request. Record
both in interfaces 16.12 as seen. Add to "Observing the cutover", at 1 hour, a comparison
of the synthetic test's HTTP part between the primary and the legacy API address (both
the API Worker's), headers included. If the token-gated forward is judged too much
mechanism, the lesser fix is to state the exposure in the plan (legacy clients fail for
the length of two ships if the belief is wrong) and to run the legacy read as its own
first-part step directly after `api-routes`.

### 2. Medium: a legacy proxy without its copy token answers 500 to every legacy client, and the ship learns of it last

**Place.** "The legacy proxy without its copy token after the cutover"; interfaces 16.4;
D3's second step.

**Evidence.** The plan chooses a 500 from the legacy proxy when `COPY_TOKEN` is absent,
found by "the cutover ship's `api-worker-check`", which is the ship's second part (see
finding 1). The token carries only the client's identity for the limits, which log
without acting through the cutover (the owner's fact 4 in the progress file); a request
with no token is answered by the API Worker as any request (interfaces 16.4, last
sentence). So the chosen option trades an outage of the legacy API address for the
accuracy of a log. Whether the secret survives an upload is "not yet observed"
(interfaces 10).

**Smallest fix.** Keep the plan's choice but prove the secret before production
changes: a first-part step beside `proxy-permissions` that reads the legacy proxy's
bindings and stops the ship, before any upload, when `COPY_TOKEN` is absent and the
routing switch is `statbotics-api-worker`. The choice between the 500 and forwarding
without identity stays the owner's (listed under "Owner-level trade-offs" below).

### 3. Medium: `make outside-callers DAYS=30` cannot tell an outside caller from the server's own calls

**Place.** "Before the cutover ship", line 7; decision 24; interfaces 16.9.

**Evidence.** Until the preparatory ship the server's own calls go to
`https://api-statbotics.popcornpenguins.com` (`deploy.sh` 442), through the proxy, with
the `requests` library's default user agent (`src/data/router.py` 195 to 210 set only
`X-Statbotics-Trigger`, which request logs do not hold). In the service's request logs
they arrive from Cloudflare's addresses, exactly as an outside script written with the
same library would. The plan says so itself ("a caller that names itself like the
pipeline cannot be told apart"). The proxies write no line per request
(`proxy_logs.py`: exceptions only), so no other record separates them. Over 30 days the
condition "names no caller other than the server's own calls" cannot fail for such a
caller.

**Smallest fix.** Judge line 7 over the period after the preparatory ship only. From
that ship the server's own calls and the rig's five targets go to the server's own
address directly, so any request for the pipeline's paths that arrives from Cloudflare's
addresses is an outside caller, whatever its user agent. `outside_callers.py` marks
callers by remote address as well as user agent, and the condition names its period (the
bake's hours after the preparatory ship).

### 4. Medium: with no budget, the pipeline's lateness depends on the row store's speed, and the owner's section does not say so

**Place.** "A send that fails once clients read the row store"; P3; decision 30;
interfaces 16.8; "Observing the cutover".

**Evidence.** The send runs under the pipeline lock (`update_curr_year`: `with
try_hold()`), in batches of 500 rows, each call with a time-out of 10 s and three tries
(`ROW_STORE_TIMEOUT_S`, `client.TRIES`). A row store that refuses fails the run at the
first call, in about half a minute, and the next tick repeats the cycle: bounded and
visible (`row-store-failed`). A row store that answers slowly does not fail: a week 1
publish of about 20,000 rows is 40 batches, each allowed up to 10 s, so several minutes
during which every tick is skipped as busy and the next scored match waits for its
prepared files. After the cutover the same row store answers every client, bulk bursts
included, which is the "writes against reads" question the design left to measurement.
The owner's section lists what a client of the API sees and not this cost to pages; "What
is not known" names only the first publish after a release. "Observing the cutover" has
no figure for the send's length. Going back by the routing switch does not restore the
budget, although it removes the clients' reads.

**Smallest fix.** Add to the owner's section what a reader of a page sees under option
(a) when the row store is slow (the next publish waits for the send), with the figure
above. Add a row to "Observing the cutover": `make runs`, `row_store_send_s` per publish
against the sends of the bake, and `run-slow`. State whether a slow send is a reason to
go back.

### 5. Medium: the observation after the cutover has no 4xx figure, no minimum sample, and counts the server's failures against the API Worker

**Place.** "Observing the cutover"; "The way back and what it costs" (when the
coordinator goes back without asking); interfaces 16.7.

**Evidence.**

- `make cutover-report` prints "requests, p50, p90, p99, max, 5xx share and cache hits".
  A client broken by an incompatibility is answered 400, 404 or 422, not 5xx, and after
  the cutover no comparison with the server runs (decision 26) except `make compare-live`
  once a day over fixed request sets. A request form that no client sent during the bake
  (a weekly script, when the bake is 72 hours or shorter) and that the API Worker refuses
  is seen by no figure of the table.
- The verdict is the 99th percentile per route family and size with no minimum number of
  requests. At the 1-hour reading, at about 32,000 requests a day, a family holds tens of
  requests, so one slow answer is "over" and, by decision 27, a way back without asking.
  The server's own note `api-slow` requires at least 10 requests for this reason.
- A passed-through path whose server does not answer is a 500 of the API Worker
  (interfaces 16.5), asked every 5 minutes by the uptime monitor with a 30 s time-out
  equal to `SERVER_PATH_TIMEOUT_MS`. It counts in "the API Worker's 5xx share at the API
  addresses", and going back does not cure it.

**Smallest fix.** `cutover-report` prints the 4xx share per family beside the server's
over the bake, and the table gains the row "the 4xx share per family is at most the
server's, and each new refused request form is read". The verdict line prints "too few"
below a stated number of requests, and decision 27 acts on a verdict only. The 5xx rule
leaves the passed-through paths out and reads them in their own row.

### 6. Medium: a difference that does not repeat is counted equal without evidence of a publish

**Place.** The synthetic test, "How results are classified", last paragraph; its summary
line.

**Evidence.** "A difference is asked again once of both sides before it is classified;
when the second answers agree, a publish fell between the two asks and the line is
equal." Nothing checks that a publish fell between. An intermittent difference of the
API Worker (an answer cached under a publish number that should no longer be in force,
an order that varies between reads) is erased by the same rule, and the summary line has
no count of such lines (`N`, `E`, `T`, `U`, `S`, `W` only). The runner already reads the
row store's publish number every 2 s for the `publish` part.

**Smallest fix.** A line whose first answers differed is equal only when the publish
number in force changed between the two asks; otherwise it is a Worker defect, or a
class of its own that fails the run. The summary line counts the lines asked again.

### 7. Medium: a server-defect signature can absorb other differences on the same line

**Place.** The synthetic test, "How results are classified" (classes in order, 4 before
5), "Server defects" (`redirect-origin`), pass condition 3.

**Evidence.** Classes are tried in order and a line gets one class, so a line matching a
signature is a server defect before "a header outside the allowed list" is looked at.
Read Thu 2026-12-17 07:40 PT, `GET /v3/years/?limit=1`: the primary API address answers
307 with `content-type: text/html` and a `location` naming `http://` and the server's own
address; the test address answers 307 with `content-length: 0`, no `content-type`, and
its own `location`. The `location` difference is the listed signature; the `content-type`
difference is one the document says "must be equal". Whether pass condition 3 still
catches it depends on a reading the document does not fix. The same read shows `HEAD` on
a route answered 405 with `content-length: 31` by the server and with none by the test
address, which the header rule should also catch.

**Smallest fix.** A signature excuses only the field it names (for `redirect-origin`,
the value of `location`); every other field of the line is still compared, and
`classify.test.ts` gains a vector "a line with a listed server defect and another
difference is a Worker defect".

### 8. Medium: the production run keeps the server's one thread busy for one to two hours with no stated pacing or stop rule

**Place.** The synthetic test, "Size and length"; decision 31; "How the build runs"
(what cannot be used twice at once).

**Evidence.** "Side A is asked one request at a time", about 6,350 lines back to back,
of which about 1,230 metric pages at 1 to 1.5 s each and 85 bulk pages; about 2.5 GB
read from the server. One at a time with no pause is a server occupied nearly all the
time for the run's length, so each real client waits behind a synthetic request (the
server answers one request at a time, the design's "What is wrong"). No pause between
requests, no hour of day and no rule to stop (a stall line, `api-slow`, `memory-high`, a
pipeline run in progress) is stated. Two side effects on the cutover's own evidence: the
run's requests count in the server's API latency lines, which have no user agent and are
the first block of `make cutover-report`; and the HTTP part asks the primary API
address, so with `COPY_REQUESTS=1` its roughly 270 unusual requests are copied and can
write difference lines against the daily cap of 1,000 that `make copy-differences`
reads for line 3 of "Before the cutover ship".

**Smallest fix.** State the pacing (a pause after each side A answer as long as the
answer took, which halves the server's occupation), a stop rule on the server's own
signals, and that copies whose client user agent is the synthetic test's write no
difference line; say in line 5 of "Before the cutover ship" that the server's block
includes the run's hours.

### 9. Medium: R1 and L1 share a shape that step 0 does not fix

**Place.** Decision 22; interfaces 16.3, 16.7, 16.10, 16.11; L1's first step.

**Evidence.** L1 owns `api-worker/src/lines/` and must write summary lines per `size`
and `address` (`primary`, `legacy`, `test`, `synthetic`). The facts a line is made from
are passed by `index.ts` (`lines.request({path, family, status, …})`, `RequestFacts` in
`lines/index.ts` 20 to 32), which R1 owns, and whether a request is a forwarded one or a
copy from the legacy proxy is decided in `copy/`, also R1's. Interfaces 16.3 fixes only
`AddressKind = "test" | "api"`; neither 16.7 nor step 0 fixes the new fields of
`RequestFacts` or who derives `legacy` and `synthetic`. L1's tests ("a copy is counted
under the address it was copied from") cannot pass in L1's worktree without R1's code,
and a field L1 adds as required breaks R1's `index.ts` at the join.

**Smallest fix.** Step 0 adds the fields to `RequestFacts` (`size`, `address`) with
their four values, a function of fixed signature that derives them from the request and
the copy's headers, and its call in `index.ts`; interfaces 16.7 states the signature.

### 10. Low: between `upload-proxies` and `api-routes` of the cutover ship, forwarded requests reach the primary proxy

**Place.** Interfaces 16.2 (the ship step `api-routes`, "after `roll`"); "The way back and
what it costs" ("no request finds no Worker").

**Evidence.** The legacy proxy takes the routing switch at `upload-proxies`; the primary
zone's route changes at `api-routes`, after `roll` (minutes later). In between, and for as
long as a ship that failed between the two steps is left, a forwarded request is answered
by the server through two proxies. The answer is correct. The primary proxy passes every
header of the request to the server (`fetch(url.toString(), request)`), the copy token
included, and with `COPY_REQUESTS=1` copies the request under the address of the legacy
Worker's own request, not the client's. No request finds no Worker, as the plan says; the
window itself is not stated and no test covers a forwarded request arriving at the
primary proxy.

**Smallest fix.** State the window. `primary.js` drops the `x-statbotics-*` headers
before asking the server and does not copy a request that carries the copy token, with
one case in `proxy.test.ts`.

### 11. Low: copies of `/info` are compared, and `/info` is compared in the synthetic test, although its body changes between reads

**Place.** Interfaces 16.5; the synthetic test's HTTP part (last item); the proxies'
`copied()`.

**Evidence.** The proxies copy every `GET` outside `/v3/data/` and
`/v3/site/update_curr_year`, so `/info` is copied. From the preparatory ship the test
address passes `/info` through, so each copy asks the server again and is compared with
an answer whose `FAILURES` figures (`last_run`) move with every run; a difference asks
the server a third time. The synthetic test's HTTP part asks `/info` of both sides the
same way.

**Smallest fix.** A copy of a passed-through path is answered and not compared; the
synthetic test compares `/info` by status, content type and its keys.

### 12. Low: the plan's routing table names six entity roots the server does not answer

**Place.** "The routing after the cutover", first row; interfaces 16.3, first row.

**Evidence.** Read Thu 2026-12-17 07:44 PT: `/v3/` answers `{"name":"Year V3 Router"}`
and `/v3/team/` answers 404 at the primary API address, as `routes.ts` 155 to 158 says
("the entities' own roots … are no route of the server's").

**Smallest fix.** Correct the two rows to "`/v3/`".

### 13. Low: `smoke.py --run-update` still asks a pipeline path at the API address

**Place.** D3's first step (the five targets moved); `docs/superpowers/rig/smoke/smoke.py`
235; `docs/superpowers/rig/RIG.md` 169 to 215.

**Evidence.** The flag asks `GET /v3/data/update_curr_year` at `--base-url`, which
`make smoke` sets to the primary API address. After the cutover it is a 404 and the
check fails. The file is owned by no phase 3 unit.

**Smallest fix.** Give `smoke.py` the server's own address for that one call, or remove
the flag; add the file and RIG.md to D3's ownership.

### 14. Low: what P3 leaves behind is not retired

**Place.** P3; interfaces 16.8; the root CLAUDE.md, "Checking that the mirror runs well".

**Evidence.** `row-store-behind` is recorded only when the budget stopped a publish or
left no time for the check (`send.py` 646 to 660); with no budget neither happens, yet
the note's kind, title, DEPLOY.md's text and the root CLAUDE.md's bullet ("expected for a
publish or two after a ship", held by `test_documents.py`) stay, and D3's document list
names only "the server's description and the static-files rule's sentences". Interfaces
16.8 gives `publish_rows(…) -> None` with no `budget` argument, while `send.pay_owed`
calls it with `budget=False` and stops at the first payment whose return is false
(`send.py` 473 to 481); what the sweep's run does when a payment now raises is not
stated.

**Smallest fix.** P3 removes the note or says where it can still arise; D3's list gains
the bullet; interfaces 16.8 states `pay_owed`'s behaviour when a payment fails.

### 15. Low: the synthetic test's generator is built from the API Worker's own route table

**Place.** The synthetic test, "The generator" ("Its inputs are the API Worker's route
table"); S1's first step.

**Evidence.** "Every route of `ROUTES` and every parameter of each appears" holds the
generator to the table, and nothing holds the table to the server: no test compares
`ROUTES` with the server's routes and parameters (no file under `api-worker/test/` or
`backend/tests/` reads the app's routes for it). A parameter the server takes and the
table lacks is ignored by the API Worker (unknown parameters are dropped from the cache
key) and is never generated. As built the two agree (checked above).

**Smallest fix.** One backend test that dumps the app's routes and query parameters
(the two page exceptions included) and compares them with a checked-in file the
TypeScript side also reads, or with O1's `/openapi.json` copy for the public routes.

### 16. Low: the allowed-header list carries no reasons, and "every other header is the server's" is inexact

**Place.** The synthetic test, "The allowed headers"; "Differences from the approved
design", item 10; decision 28; R1's `headers.test.ts`.

**Evidence.** Read Thu 2026-12-17 07:38 PT: a client of the primary API address receives
`x-cloud-trace-context` and `cf-cache-status: DYNAMIC`; the test address sends no
`x-cloud-trace-context` and `cf-cache-status: HIT` on an answer from the cache. Both are
on the allowed list, so both are differences a client sees after the cutover; neither is
harmful, and neither is in item 10. The contained baseline (`cors_vectors.json`, made
with the app's test client) is the app's headers, not the proxied ones: the 307's
`content-type: text/html` of finding 7 can only be seen by the production run.

**Smallest fix.** One reason per entry of the allowed list; item 10 names the header
that disappears and the one whose value changes; decision 28 says whether the API Worker
keeps or drops `cf-cache-status` from a cached answer.

### 17. Low: gaps in the Verification table and in file ownership

**Place.** "Verification", phase 3; interfaces 16.11.

**Evidence.** `test/r1/addresses.test.ts` (decisions 24 and 25: the pipeline's paths and
the publish protocol unanswered at the API addresses, the second a trust boundary) is
cited by no row. `api-worker/test/c1/`, `api-worker/test/join/` and
`api-worker/scripts/compare-live.ts` assert on, or read, the headers and paths R1 changes
(`access-control-allow-origin`, `x-row-store-*`, `/_compare/sort-values`) and are owned
by no phase 3 unit.

**Smallest fix.** A row for decisions 24 and 25; the three paths added to R1's row.

### 18. Low: two vocabularies for an address, and a user agent in the address field

**Place.** Interfaces 16.3 (`AddressKind = "test" | "api"`) and 16.7 (`address`:
`primary`, `legacy`, `test`, `synthetic`).

**Evidence.** The same concept has two value sets, and `synthetic` is not an address
but a class of user agent "whatever its address".

**Smallest fix.** One type with the three addresses, and a separate attribute for the
synthetic test's requests.

### 19. Low: a client chooses its own exclusion from the reports

**Place.** Interfaces 16.7; the synthetic test, "The Makefile target and its output".

**Evidence.** Any request "whose user agent starts `statbotics-synthetic-test/`" is left
out of every block of `make cutover-report` and of "the limits' reading". The string is
public in this repository; a client that sends it is absent from the table the owner
reads before the limits act.

**Smallest fix.** Leave it out of the latency blocks only, keep it in the limits' lines,
or accept the class only with the row store's token, which the runner already holds.

### 20. Low: decision 24's reason is stated more strongly than it holds

**Place.** Decision 24; "The pipeline's paths at the API addresses".

**Evidence.** The paths "would let anyone start a full run". The server's own address
stays open to unauthenticated requests (`deploy.sh` 446) and is named in the `location`
of every slash redirect the server sends through the proxy until the cutover (the
synthetic test's `redirect-origin`). The 404 narrows the way in and does not close it.

**Smallest fix.** Say so in the decision; no mechanism is proposed here.

### 21. Low: no sunset for what the cutover leaves unused, and two operator steps missing from the costs

**Place.** Interfaces 16.2 ("The primary proxy … uploaded as before, reached by no
route"); "Costs this plan adds".

**Evidence.** After the cutover the primary proxy, both proxies' copy code, the copy
comparison in the API Worker and `make copy-differences` have no caller except through a
way back; the plan gives no condition for their removal. The costs list names the
synthetic run and the forwarded requests but not the operator steps phase 3 adds: `make
sentry-setup` after the preparatory ship, `make synthetic-catalogue` with its pull
request, `make outside-callers`, and `make cutover-report` at 1, 24 and 72 hours.

**Smallest fix.** One sentence naming the phase that removes them (phase 6, when the
way back ends), and the four steps added to the costs.

## Owner-level trade-offs the plan decided

Each is a choice between things a client or reader would see differently. The plan
records the first six under "Choices made for the owner to confirm"; the last five are
decided in its decisions or its text only.

| Choice | As decided | What a client sees | The other option | What a client would see |
|---|---|---|---|---|
| The row store cannot be reached | cached answers served, any other request 5xx | repeated requests answered, new ones 500 | send them to the server | answers with the server's stalls; a second address |
| A send that fails or is slow | before the snapshot, no budget, a failure stops the run (from the preparatory ship) | API rows never behind the prepared files for long; pages wait for a slow send (finding 4) | after the snapshot within 15 s | API rows up to 26 h behind; pages never wait |
| `/info` and the failure check | passed through to the server | as built; a server that is down is a 500 at the API address | ported to the API Worker | answers while the server is down; two definitions of the check |
| The pipeline's paths at the API addresses | 404 | a caller of them is refused (finding 3 on finding one) | passed through | as built |
| Going back | the coordinator goes back without asking | at most one ship of the fault | the coordinator asks first | the fault while the question waits |
| The legacy proxy without its copy token | 500 to every legacy client | an outage of the legacy API address until `make copy-token` | forward without identity | nothing, while the limits only log; legacy clients share one identity once they act |
| The slash redirect | names `https` and the address asked | a client that follows it stays at the API address | the server's bytes | a redirect to `http://` and the server's own address, as built |
| Headers | `x-statbotics-release` added; `x-cloud-trace-context` gone; `cf-cache-status` may be `HIT` | three header differences | the server's set exactly | none |
| After the cutover, no comparison with the server | `make compare-live` once a day for 72 hours | a wrong answer to a request form outside the fixed sets is found by a client first | copy each answer back to the server | every request on the server's one thread again |
| The preparatory ship changes the publish for production | the send moves before the snapshot while the server still answers clients | once a release, a longer stall at a deploy (about 22 s of CPU for 2026) | change it at the cutover ship | the cutover ship changes more than the routing switch |
| The synthetic test's run against production | one to two hours of requests to the server one at a time | slower answers from the server during the run (finding 8) | paced, or at a chosen hour | less, over a longer run |

## Per-lens dispositions

**Lens 1, identity and entities.** Findings 18 and 19. Otherwise checked: phase 3 adds no
durable entity. The new names are a `ship.env` setting (`API_ADDRESSES_SERVED_BY`), two
script constants (`SERVED_BY`, `FORWARD_TO`), a line attribute's values and a user agent
string, each defined in interfaces 16. The server's own address is read from the service
wherever needed and written in no file (16.1), which this review also keeps.

**Lens 2, single source of knowledge.** Finding 15 (the route table is a mirror of the
server's routes with no guard, and the generator now leans on it). Otherwise checked: the
documentation copies and the CORS vectors are generated from the server's app and held to
their scripts by tests; `BACKEND_URL` and `SERVER_ORIGIN` are both read from the service
at each ship, not written twice. The pipeline's paths are named in the proxies, the API
Worker, the runner and `outside_callers.py`, each by the prefix `/v3/data/` and one
literal; a new pipeline route under the prefix is covered, so the repetition is accepted.

**Lens 3, state layer and caching.** Findings 4 and 10. Otherwise checked: the routing
switch's record is `ship.env`, and what Cloudflare holds (the route, the legacy script)
is written from it at every ship, idempotently; no state is held only at Cloudflare. The
row store stays a derived copy of the pipeline tables, checked after each publish. The
cache needs no manual step at the cutover or the way back. The send is serialised by the
pipeline lock.

**Lens 4, config, secrets and environment.** Finding 2. Otherwise checked: every new
setting has a named home and a refusal (`API_ADDRESSES_SERVED_BY` takes two values and
stops the ship otherwise; `TEST_ADDRESS` is a typed `Env` value passed by `--var`; an
empty `SERVER_URL` is a failure naming the service). No new secret is created; the copy
token and the row store's token are read into a process and never printed. A missing
token fails closed.

**Lens 5, layering and placement.** Finding 20. Otherwise checked: the trust boundary
moves are stated (the pipeline's paths and the publish protocol leave the API addresses,
decisions 24 and 25); the passed-through paths send the server only the client's user
agent and an `accept` header; a forwarded request's identity is accepted only with the
copy token. The external prerequisite the plan takes for granted is finding 1's.

**Lens 6, succession.** Findings 13, 14 and 21. Otherwise checked: the probes and
`ROW_STORE_SEND` are removed at step 0 with their tests and documents; the phase 1 catch
and its allowed-fallbacks entry go with P3; `/info` and the failure check have a named
phase for leaving the server.

**Lens 7, vocabulary and naming.** Findings 12 and 18. Otherwise checked: the terms of
interfaces 16.1 are used consistently through the plan's phase 3 and the synthetic test
(the API addresses, the server's own address, a forwarded request, a passed-through
path, the preparatory ship, the cutover ship, the bake).

**Lens 8, security invariants.** Findings 10 (the copy token passed to the server during
the window) and 19. Otherwise checked: no new output is made by serialising a request or
an environment; a passed-through failure answers the fixed body `{"detail":"Internal
Server Error"}`, not the upstream error; the 404s name nothing of the request; no log
line or run file is specified to hold a token (the run file keeps headers of answers,
and the runner's token goes in a request header only). The invariants touched, to be
flagged to the owner: the publish protocol's reach (narrowed to the test address) and
who may start a pipeline run through a public address (narrowed, not closed).

**Lens 9, proportionality.** Finding 2 (a mechanism that protects a log's accuracy at the
price of an outage) and finding 21 (operator steps not named as costs). Findings 3, 5, 6
and 7 each ask for a narrower rule, not a new mechanism. Finding 1's first fix adds a
token-gated forward; its lesser fix is given for the case that the gate is judged not
worth it. Real but not worth fixing in phase 3: finding 20, and a faster way back than
one whole ship (the owner's requirement is one switch and a ship). The synthetic test's
size is accepted as the owner's condition ("extensive").

## Disposition

Applied Thu 2026-12-17 in the plan, the interfaces (section 16), the synthetic test and the
progress file, with the coordinator's rulings of the same day.

| # | Severity | Disposition |
|---|---|---|
| 1 | High | Fixed by the first fix. The legacy proxy forwards test-forwarded requests (the copy token in `x-statbotics-forward-test`, the target `primary` or `test`) from the preparatory ship on, and answers every other request as before (interfaces 16.4). `make legacy-forward-check` reads the legacy API address through it (a small answer, a bulk page, a 404, a 422, `HEAD`, a preflight; headers compared; its own client counted) after the preparatory ship and as a first-part step of every ship directly after `api-routes`; the synthetic test gains the legacy slice (`http-legacy`), run again at 1 hour after the cutover. "The forward verified at the legacy API address" is cutover condition 9. Every other belief now has a pre-cutover exercise (interfaces 16.12): a route's Worker changed under requests (`make route-flip-check` on a rig-only route-test address, condition 10), the proxies' secrets (`proxy-secrets`), the passed-through paths at the test address, the server's own calls, the server's headers as clients receive them |
| 2 | Medium | Fixed: the ship step `proxy-secrets`, after `proxy-permissions` and before anything is built, stops the ship when any proxy or the API Worker holds no `COPY_TOKEN`; the 500 stays as the visible failure between ships (interfaces 16.2; the plan's choices table) |
| 3 | Medium | Fixed: from the preparatory ship the server's own calls and the rig's five targets go to the server's own address, and the calls carry `User-Agent: statbotics-pipeline/<release 12>` (P3); condition 7 reads `make outside-callers SINCE=<the preparatory ship's start>`, at least 24 hours, and names every request from Cloudflare's addresses an outside caller whatever its user agent |
| 4 | Medium | Superseded by the ruling: the send stays after the snapshot within its 15 s budget, with the ledger and `row-store-behind`, `row-store-owed`, `row-store-failed`, so a slow row store never delays the prepared files. Every tick pays the live seasons' and the teams table's debts, and such a debt older than 900 s (three ticks) is `row-store-owed`; past seasons keep the sweep and 26 h. What a client of the API sees is stated (Differences item 11, the choices table, interfaces 16.8); "Observing the cutover" gains the row store's row (`row_store_send_s`, `row_store_owed`), and a slow send is stated not to be a reason to go back. Step 0 and P3 no longer move the send |
| 5 | Medium | Fixed: `cutover-report` prints the 4xx share per family against the server's and the new `refused` lines (interfaces 16.7); every verdict needs `MIN_SAMPLE` (100) requests, else `too few`, which acts on nothing (decision 27); the passed-through paths are the family `server_path`, in their own row, outside the 5xx and 4xx verdicts |
| 6 | Medium | Fixed: a difference that does not repeat is `unstable`, asked again three times and judged only on evidence (`publish`: the publish number changed; `server_varies`: the server's answers differ among themselves); without evidence a Worker defect, never equal; the summary line counts the lines asked again and the unstable ones (the synthetic test, class 5) |
| 7 | Medium | Fixed: a signature covers the whole difference of its line and names the fields it covers; anything else on the line makes it a Worker defect (class 4, pass condition 2, a vector in `classify.test.ts`). R1 gives the slash redirect and a `HEAD` answered 405 the server's `content-type` and `content-length`, so `redirect-origin` covers `location` alone |
| 8 | Medium | Fixed: side A paced (a pause of twice each answer's time, at least 0.25 s: at most a third of the server's time, about 2.6 requests a second at its median), run only in the quietest six hours `make quiet-hours` reads from the server's summary lines, stopped when the median of the server's last 20 answers passes three times its part's baseline or three of 20 are 5xx, and resumable (`RESUME=`); copies with the synthetic test's user agent write no difference line; condition 5 says the server's block includes the run's hours |
| 9 | Medium | Fixed: step 0 fixes `Address`, `Size`, `RequestFacts`' `address`, `size` and `synthetic`, and `requestClass` with its call in `index.ts` (interfaces 16.3, 16.7, 16.10) |
| 10 | Low | Fixed: the window stated (the plan's routing section, interfaces 16.2); `primary.js` drops `x-statbotics-*` headers and copies no request with the copy token, with a case in `proxy.test.ts` |
| 11 | Low | Fixed: a copy of a passed-through path is answered and not compared (interfaces 16.5); the synthetic test compares `/info` by status, content type and keys |
| 12 | Low | Fixed: the routing table and interfaces 16.3 say the entity roots are no route and stay 404 |
| 13 | Low | Fixed: `smoke.py --run-update` asks the server's own address (`--server-url`), `make smoke` passes it; `smoke/` and RIG.md added to D3 |
| 14 | Low | Moot after finding 4's ruling: `row-store-behind` keeps arising when the budget stops a send; D3's documents gain the root CLAUDE.md bullet with the two bounds; `pay_owed(live_only=True)` stops at the first failed payment as the sweep's does (interfaces 16.8) |
| 15 | Low | Fixed: `backend/tests/data/api_routes.json` from the server's app, compared with `ROUTES` by `route_table.test.ts` (R1; decision 37) |
| 16 | Low | Fixed: the allowed headers each carry a reason; Differences item 10 names `x-cloud-trace-context` gone and `cf-cache-status` reading `HIT`; decision 28 keeps `cf-cache-status` as Cloudflare sets it |
| 17 | Low | Fixed: a Verification row for decisions 24 and 25; `test/c1/`, `test/join/` and `scripts/compare-live.ts` added to R1 |
| 18 | Low | Fixed: one `Address` type of the three addresses, and `synthetic` as its own attribute |
| 19 | Low | Fixed by the smallest fix's first option: the synthetic user agent is left out of the latency blocks only and kept in the limits' lines (decision 32) |
| 20 | Low | Fixed: decision 24 and the choice say the 404 narrows who can start a run and does not close it |
| 21 | Low | Fixed: phase 6 named as when the unused proxy, copy code, copy comparison, `make copy-differences`, the test forward and `make route-flip-check` go; the operator steps added to the costs |
| Trade-offs | — | Every row of "Owner-level trade-offs the plan decided" is in the plan's "Choices made for the owner to confirm" table, updated to the rulings, each with what a client sees |
