# Review: phase 2 before it ships (the copy, the limits, sending switched on)

Reviewed Thu 2026-12-17 05:45 PT, on branch `soc/phase1b`, the diff
`origin/cph-staging...HEAD` (67 files). The work is described in
[the plan](2026-12-17-server-on-cloudflare-plan.md), "Phase 2", and
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md), sections 8.4, 8.5, 10
and "Settled at the phase 2 join"; the changed-rows publish was reviewed before in
[the changed-rows review](2026-12-17-server-on-cloudflare-changed-rows-review.md).

Two ships are judged. **This ship** sets `ROW_STORE_SEND=1`, `COPY_REQUESTS=0`,
`LIMITS_ACT=0`. **The switch ship** is the later one that changes only `COPY_REQUESTS`
to `1`.

Terms, as the code uses them: a **proxy** is one of the two Workers `statbotics-proxy`
(`proxy/primary.js`, `proxy/legacy.js`); a **copy** is the request a proxy sends to the
API Worker after a client's answer; the **copy comparison** is `api-worker/src/copy/`;
the **limits** are `api-worker/src/limits/`; a **queue object** is one `ClientQueue`
Durable Object; a **ticket** is one request's entry in a queue object.

## Result

| Severity | Count |
|---|---|
| High (fix before this ship) | 0 |
| High-2 (fix before the switch ship) | 3 |
| Medium | 9 |
| Low | 4 |

- **This ship.** No defect found that a client of production could see. With
  `COPY_REQUESTS=0` each proxy returns the very `Response` its `fetch` to the server
  returned, as the scripts now deployed do. The limits are not awaited before the answer.
  The changed-rows review's five fixes are in the code and their tests pass.
- **The switch ship.** Guarantee 1 (no client sees any change) does not hold yet:
  findings 1 to 3.

## How it was checked

- Read: both proxy scripts against the inline scripts of
  `origin/cph-staging:docs/superpowers/rig/deploy/deploy.sh`; `deploy.sh`, the
  `Makefile`'s ship, `ship.env`, `row_store_token.py`; `api-worker/src/index.ts`,
  `copy/`, `limits/`, `lines/`, `sort_values.ts`, `compare/`; `backend/src/row_store/`
  `send.py`, `client.py`, `record.py` and the sweep's change; the limits' and the copy's
  readers in `sentry_setup.py`.
- Ran `make test-api-worker test-deploy test-backend`: 170, 412 (and 5 and 3) and 1,670
  tests, all passing.
- Three throwaway scripts, kept outside the worktree and not part of the suite, ran
  `proxy/primary.js` in the local Workers runtime (workerd 1.20261210.1 through the
  API Worker's own Miniflare) over real HTTP, with a local server standing for the
  server. Their figures are quoted in findings 1 to 3. The local runtime made its own
  default request for Cloudflare's public `cf.json` when it started; nothing of the
  project was sent. No other outside call was made.
- Not verifiable from the repository, and so not findings by themselves: which
  compatibility date Cloudflare gives a script uploaded with none (finding 1); whether a
  proxy's secret survives the plain upload (the plan's own open observation); which
  Workers plan the legacy account is on (see "Not verified" at the end).

## Findings

### 1. High-2: the copying path fails under any compatibility date before 2022-11-30, the upload names no date, and the tests run it only under 2026-12-01

Where: `docs/superpowers/rig/deploy/proxy/primary.js` and `legacy.js`, `hashedOnTheWay`
(`new ReadableStream({ pull, cancel })`, lines 60 and 65);
`docs/superpowers/rig/deploy/deploy.sh` lines 546 and 671 (the upload is a `PUT` of the
script's text as `application/javascript`, with no metadata and so no compatibility
date); `api-worker/test/q1/proxy.test.ts` (runs both scripts inside the API Worker's
test runtime, whose date is `wrangler.toml`'s `2026-12-01`).

Evidence. The script filled as `deploy.sh` fills it, run in the local runtime at four
dates, a `GET` answered by the server with a body:

| Compatibility date | `COPY_REQUESTS=0` | `COPY_REQUESTS=1` |
|---|---|---|
| 2021-11-03 | 200, the server's body | **500**: "To use the new ReadableStream() constructor, enable the streams_enable_constructors compatibility flag" |
| 2022-11-29 | 200 | **500**, the same error |
| 2022-11-30 | 200 | 200, one copy sent |
| 2026-12-01 | 200 | 200, one copy sent |

The exception is raised inside `handle`, before the answer is returned, so the client
gets the runtime's error page in place of the server's answer: every copied `GET` with a
body, at both API addresses. With `COPY_REQUESTS=0` the line is never reached, so this
ship is not affected.

The inline scripts deployed today use nothing that depends on the date. Nothing in the
repository sets, reads or records the date either deployed proxy runs under, and the
planned observation before the switch ship reads only the bindings.

Smallest fix: upload each proxy with metadata that names a compatibility date (the
multipart form of the same `PUT`, which also lets the upload state which bindings it
keeps, settling the plan's open observation about the secret in the same change), and
make `proxy.test.ts` run the scripts under that same date. Until then, read each
deployed script's settings and record its date beside the bindings before the switch
ship.

### 2. High-2: with copying on, an answer the server sends with `Content-Length` reaches the client without it

Where: `proxy/primary.js` line 83 and `legacy.js` line 88:
`new Response(body, answer)` with `body` a stream made in the script.

Evidence. A local server answered `GET` with 190,891 bytes of JSON and
`Content-Length: 190891`; the client read the proxy over HTTP/1.1:

| | `COPY_REQUESTS=0` | `COPY_REQUESTS=1` |
|---|---|---|
| no `Accept-Encoding` | `Content-Length: 190891` | no `Content-Length`, `Transfer-Encoding: chunked` |
| `Accept-Encoding: identity` | `Content-Length: 190891` | no `Content-Length`, `Transfer-Encoding: chunked` |
| server answers gzip, client accepts it | chunked, `Content-Encoding: gzip`, 7,834 bytes | the same |

The body's bytes are the same. The header is not: a stream the script makes has no known
length, so the runtime drops the length the server gave. The server sends
`Content-Length` on its JSON answers and does not compress them
(no compression middleware in `backend/`). A client that asks for compression gets its
answer compressed by Cloudflare's edge without a length either way; a client that does
not (a command-line tool's default, some HTTP libraries) loses the header at the switch
ship. `proxy.test.ts` compares status, body and headers of `Response` objects in one
runtime, where the header is still present on the object, so no test sees this.

Smallest fix: when the server's answer carries `Content-Length` and no
`Content-Encoding`, pass the chunks into a `FixedLengthStream` of that length and
answer with its readable side; add a case to the proxies' test that reads the proxy over
HTTP and compares the header lines with copying off and on.

### 3. High-2: an error in the hashing breaks the client's answer

Where: `proxy/primary.js` lines 75 and 76, `legacy.js` lines 80 and 81:

```js
await hashing.write(part.value);
controller.enqueue(part.value);
```

The chunk is given to the client only after the hash's write has resolved, inside the
stream's `pull`. A write that rejects rejects `pull`, which errors the client's stream.

Evidence. The script with the hash's third write made to throw, a 6 MiB answer: the
client got status 200 and then the body ended with an error after 0 bytes delivered
("terminated"); without the injected fault, 6,291,456 bytes of 6,291,456. The same
ordering makes each chunk wait for the hash before it is passed on.

No input is known that makes `DigestStream`'s write throw, so this is a guarantee the
code does not give, not a failure expected in production. The interfaces say "Nothing in
the copy can change or delay the client's answer"; no test injects a failing hash.

Smallest fix: enqueue the chunk first, and take the hash's failure where the digest's
is taken: `controller.enqueue(part.value); hashing.write(part.value).catch(stopped);`
(the writes still queue in order; a failed hash then leaves no copy and an exception of
`waitUntil`, as a client that stops reading does). Add the test "a hash that fails
leaves the client's answer whole".

### 4. Medium: the copy comparison judges without the sort values and whole lists, so the differences already explained will be written as differences

Where: `api-worker/src/copy/index.ts` line 221:
`equalUnderTies(url, serverAnswer, worker)`, with neither `sortValueOf` nor `whole`.

The live comparison's fix
([the live differences](2026-12-17-server-on-cloudflare-live-differences.md)) added
both arguments because 68 of 2,451 fixture requests differ only by an order the server
leaves to its plan or by a sort value the answers do not show. `compare-live.ts` passes
them; the copy comparison does not, although it runs inside the Worker that holds the
row store. Every copy of those classes will be counted `differ` and written as a
`copy-difference` line, against a phase whose end is "no difference left unexplained".

Smallest fix: for a metric request that still differs, read the rows' sort values from
the row store (the `SORT_VALUES` read that `sort_values.ts` already makes) and pass
`sortValueOf`; either do the same for pages of the order-undefined lists or count them
under a name of their own, so `differ` means a difference.

### 5. Medium: every copy that is not byte-equal asks the server again, with no ceiling

Where: `api-worker/src/copy/index.ts` lines 206 to 216.

A copy whose SHA-256 differs fetches the same request from `SERVER_ORIGIN`. On the
fixture about 4% of requests are not byte-equal, which is a small load. But the fetch
has no ceiling per isolate or per interval and no time limit of its own: a difference
that holds for a whole route (finding 4's classes on a bulk route, or a real defect)
sends the server every such request a second time, the 33 concurrent bulk pages
included, on a server the design records stalling for up to 39 s under one such burst.
That would be the copy delaying other clients' answers, through the server.

Smallest fix: a ceiling on the fetches in flight and per summary interval per isolate;
a copy past it is counted on the summary line under its own name (`not_compared`), so
the ceiling is visible.

### 6. Medium: a failing copy at the legacy proxy is visible nowhere

Where: `deploy.sh` lines 658 to 676 (`put_legacy_proxy_script`: no log export;
"proxy_logs.py sets the primary account's proxy's log export only"); `legacy.js` lines
101 to 121.

Every failure of a copy is an exception of the proxy's `waitUntil`. For the primary
account's proxy that reaches Sentry. For the legacy account's proxy nothing carries it:
a missing `COPY_TOKEN` (the case the plan itself leaves open), a missing
`CF-Connecting-IP` or a failed fetch produce no line anywhere, and the API Worker sees
only an absence (no `copy-summary` line for the legacy address; `make copy-differences`
prints "no copy-summary lines" only when no address has any). By the review lens the
failure does not stay visible.

Smallest fix: one of: set the legacy proxy's log export as the primary's is set; or
make the switch ship check, after `upload-proxies`, that a request through each API
address is followed by a copy counted for that address (a rig step reading the API
Worker's answer to a marked request), failing `ship: failed` naming the address.

### 7. Medium: the client id on a `client-limits` line gives back the IP address

Where: `api-worker/src/limits/index.ts` lines 86 to 90 (`clientId`) and 236 to 251
(`lineOf`).

The client id is the first 16 hex of SHA-256 of `ip + "\n" + user_agent`, with no
secret, and the line carries the user agent (whole when it is 120 bytes or fewer). For
an IPv4 client, trying every address with the line's own user agent is 2^32 hashes,
minutes on one machine, and 64 bits leave no false match. The line holds no address in
plain text, as the test checks, but it holds the address to anyone who reads the line.
The lines go to an outside service.

Smallest fix: key the hash with a secret the Worker holds (HMAC-SHA-256 with a secret of
its own, set as the copy token is), so the id still names one client across lines and
cannot be turned back.

### 8. Medium: `max_per_minute` is one isolate's count, and neither the line nor the table says so

Where: `limits/index.ts` lines 130 to 142 (`countInMinute`, per isolate) and 331;
`sentry_setup.py` lines 1152 to 1160 ("the most in a minute over 600").

The queue object keeps the largest count any one isolate reported. A client whose
requests are spread over several isolates or locations is shown a figure below its real
rate, with nothing on the line or in the table to say the figure is a lower bound.
`would_refuse_budget` is counted from the same figure. The queue object itself sees
every request of the client, so it could count the minute exactly while it only logs.

Smallest fix: count the minute in the queue object for the line (exact, across
isolates), keep the isolate's count only for acting; or rename the figure and say in the
table's heading that it is the most at one isolate.

### 9. Medium: a ticket that is never left stays for as long as its queue object lives, and a restarted queue object gives out the same ticket numbers again

Where: `limits/index.ts` lines 323 to 387 (`enter`, `leave`), 270 (`next = 1`);
`index.ts` lines 144 to 150.

- `leave` is the only thing that removes an admitted ticket. It is a second call made
  from `waitUntil`; when it is lost (the invocation ended, the call failed: the failure
  is reported once through `observed`), the ticket holds one of the client's 4 places
  until the queue object is evicted. For a busy client, the kind the limits are for, the
  object is not evicted, so `max_in_flight` and `would_wait` stay raised from then on;
  with `LIMITS_ACT=1` the client would keep one place fewer.
- Tickets are numbered from 1 by each start of the object and are not kept. A request
  that entered before a restart and leaves after it removes whichever new request was
  given the same number.

No test covers either. Smallest fix: give each ticket a random id, and drop an admitted
ticket older than a stated bound (longer than any answer takes) when the next request
enters, counting it on the line.

### 10. Medium: what the phase 2 lines can and cannot show about the cap is not stated, and they carry no waiting time

Where: `limits/index.ts` (the figures of `Figures`); `proxy/*.js` (`copy` awaits the
client's whole answer first); DEPLOY.md, "The limits".

- A copy is sent only once the client has read the server's whole answer, and it is in
  flight at the API Worker only for the Worker's own answer. So in phase 2
  `max_in_flight` and `would_wait` measure how the copies overlap, which is spread out
  by the server's answer times, not how many requests the client had open. The client
  that sends 33 bulk pages at once will show few in flight. The figures become the
  client's own only when the API Worker answers it directly (phase 3, when the design
  has the owner read the table). Neither the table nor DEPLOY.md says the phase 2
  figures understate.
- The line has how many requests would have waited and how many would have been
  refused, but no time: not the longest or the total a request would have waited. The
  queue object has both arrival and promotion times.

Smallest fix: one sentence in the table's heading and in DEPLOY.md; add
`would_wait_ms_max` (and a total) to the line, computed where a waiting ticket is
promoted or passes 30 s.

### 11. Medium: the sweep's payment of what is owed has no bound when the row store is down or slow

Where: `backend/src/row_store/send.py` lines 434 to 448 (`pay_owed`);
`backend/src/data/sweep.py` lines 94 to 98.

`pay_owed` runs inside the sweep's run, holding the pipeline lock, and pays every entry
with no budget. `publish_rows` takes each failure in and returns nothing, so the loop
goes on to the next entry against the same row store: with the row store not answering,
each entry costs three tries of `ROW_STORE_TIMEOUT_S` (10 s) and two waits, about 32 s,
and a row store that answers slowly costs up to 10 s a batch of 500 rows. After a
release every season published since is an entry. Meanwhile the tick skips as busy.
The plan decided "no budget" for the payment; it did not decide that a failed entry is
followed by the rest. Guarantee: a row store that is down must not delay a run beyond
the budget.

Smallest fix: stop the loop at the first entry whose payment failed (have
`publish_rows` say whether it failed); the debts stay on the ledger and
`row-store-owed` names them after 26 h, as designed.

### 12. Medium: DEPLOY.md's order for the copy token does not test what it says it tests

Where: `docs/superpowers/rig/deploy/DEPLOY.md`, the section "The copy token" beside the row store's token: "`make ship`
(with `COPY_REQUESTS=0`), `make copy-token`, the proxies' bindings read to see whether
the secret survives each ship's upload".

In that order no upload follows the token, so reading the bindings shows only that
`make copy-token` set it. The plan's order (phase 2, coordinator step 1) is the working
one: `make copy-token`, then a ship with `COPY_REQUESTS=0`, then read the bindings.
Following DEPLOY.md, the first upload after the token would be the switch ship itself.

Smallest fix: correct the sentence to the plan's order, and add the compatibility date
(finding 1) to what is read.

### 13. Low: a client that stops reading is reported as an exception

Where: `proxy/primary.js` lines 78 to 81 and 97.

A client closing its connection early is ordinary. The proxy turns it into a rejected
`waitUntil`, which for the primary account's proxy is an exception sent to Sentry, where
every unresolved issue is read as something wrong. Smallest fix: resolve the digest
with "no copy" for a client that stopped, and send nothing; keep the exception for a
server stream that failed.

### 14. Low: an isolate's last interval of copy counts is never written

Where: `api-worker/src/copy/index.ts` lines 135 to 150 and 202.

A `copy-summary` line is written only when a later copy reaches the same isolate after
the interval ended. At about one copy every three seconds spread over locations, many
isolates end first, and their counts (equal, failed) go with them. Differences keep
their own lines, so no difference is lost; the summary's totals are a lower bound and
the reader does not say so. Smallest fix: say it in `make copy-differences`' heading,
or keep the counts in the row store's object as the limits keep theirs.

### 15. Low: with `LIMITS_ACT=1`, an answer that raises does not leave the queue

Where: `api-worker/src/index.ts` lines 136 and 137.

`answeredAndCompared` can raise ("the copy comparison failed after the answer's body
was read"); `admission.done()` is then never called and the ticket stays (finding 9).
Phase 3 only. Smallest fix: `try { … } finally { void admission.done(); }`.

### 16. Low: a publish the budget stopped whose record write then fails leaves no ledger entry

Where: `backend/src/row_store/send.py` lines 590 to 593.

`record_sent` raising `RecordUnavailable` skips `record_owed`. The failure is recorded
(`row-store-failed`), but for a past season nothing then pays the rows the budget left,
the case the ledger was added for. The documents name only the read failure. Smallest
fix: write the ledger before the record, or in a `finally`.

## The changed-rows review's fixes

Each was read in the code and its named test passes:

| # | Fix | Found |
|---|---|---|
| 1 | Changed rows first, then rebuilt rows; the ledger; the sweep pays | Real: `plan_publish` splits `candidates` from `rebuild`, `send_plan` makes two passes, `record_owed` and `pay_owed` exist and are called on the refused path too. See findings 11 and 16 |
| 2 | The check's sample | Real: `check_sample`, 50 rows drawn by the publish's number |
| 3 | The figures and `row-store-owed` | Real: `judge_owed`, both gauges, the kind and its title |
| 4 | The digest without the memo | Real (by its test; `rows._canonical`) |
| 5 | Field by field | Real (by its test) |

## The observers' boundary

`observed` in `api-worker/src/index.ts` is one function, used at three places (the copy
comparison before the answer, its background work, the limits' background work), `kept`
on the allowed-fallbacks list with a test for each observer. A route's own failure stays
inside `orServerError` and is not counted as an observer's. With `LIMITS_ACT=0` the
queue object is called only inside `waitUntil`, so a queue object that fails or hangs
cannot delay the answer; there is no time limit on that call, and none is needed for the
answer (the runtime ends background work after the answer). Its scope is right for
phase 2. What it cannot show is finding 6: the legacy proxy's side of the copy is
outside it.

## Cost of the copies a month

From the code's calls, at 32,000 public API requests a day (0.96 million a 30-day
month), every one copied. Prices are Cloudflare's list prices as last known to the
reviewer and should be checked against the current price page.

| What | Calls a copy | A month | Cost |
|---|---|---|---|
| API Worker requests | 1 | 0.96 million | $0: inside the Workers Paid plan's 10 million with the proxy's own |
| Worker CPU (hashing in the proxy, the answer and its hash in the API Worker) | a few ms | a few million CPU-ms | $0: inside the 30 million included. SHA-256 of 6 MiB measured 2.3 ms of CPU on an aarch64 Linux machine |
| Queue object requests | 2 (`enter`, `leave`), and one alarm per client per five minutes with a request | 1.9 to 2.2 million | |
| Row store requests the copies add | at most 1 read per copy the cache does not hold, and the publish number at most every 5 s per isolate | up to about 1.9 million | |
| Durable Object requests, together | | 2.2 to 4.1 million, 1 million included | **$0.20 to $0.50** |
| Queue object duration | each request keeps its client's object in memory until it is idle (about 10 s), at 128 MB | at most about 1.2 million GB-s (every request from a client with no other request near it); far less when traffic comes from a few steady clients | **$1 to $15**: the row store's own duration already uses most of the 400,000 GB-s included |
| Queue object rows written | 1 to 3 (`interval` kept at each `enter`, the alarm, the delete) | 1 to 3 million | $0: inside 50 million |
| Server requests asked again | about 4% of copies on the fixture's mix | about 38,000 | negligible at Google; see finding 5 |

**About $1 to $16 a month, most likely $5 to $10**, nearly all of it the queue objects'
duration, which the design's cost table does not list. A burst of 33 bulk pages adds
nothing of note: 33 copies, 66 queue calls, one queue object.

## Not verified

- **The compatibility date of an upload that names none.** Finding 1 shows what happens
  under an early date; which date the deployed proxies have is a reading of Cloudflare,
  not of the repository.
- **The secret after an upload.** As the plan says; finding 1's fix settles it.
- **The legacy account's plan.** The repository records the Workers Paid plan for the
  primary account only. On the Free plan a request has 10 ms of CPU; hashing a 6 MiB
  answer measured 2.3 ms before the cost of passing its chunks through the script, and
  the Free plan's 100,000 requests a day would not be raised by the copies (a copy is a
  subrequest of the proxy). Worth reading from the account before the switch ship.

## Disposition

Thu 2026-12-17, on `soc/phase1b`. Each fix is test-first at its cause.

| # | Severity | Disposition | Test |
|---|---|---|---|
| 1 | High-2 | Fixed. One compatibility date, `api-worker/wrangler.toml`'s, read by `compatibility_date.py`: each proxy is uploaded as multipart with metadata naming it and keeping the Worker's secrets (`keep_bindings`); the API Worker's and the site's `wrangler deploy` pass `--compatibility-date`; `frontend/wrangler.toml` holds none. DEPLOY.md §1 says the next ship changes the proxies' date (from Cloudflare's oldest, 2021-11-02) and lists the flags in between that can touch a pass-through proxy: none changes a well-formed `GET` of the API | `test_proxy_scripts.py` "every proxy upload names the compatibility date …"; `test_ship_target.py` "every wrangler upload names the one compatibility date" |
| 2 | High-2 | Fixed. An answer with `Content-Length` and no `Content-Encoding` passes through a `FixedLengthStream` of that length | `test-http/proxy_headers.test.mjs`: over HTTP in the local runtime, status, every header and the bytes equal with copying on and off for a small JSON answer, a bulk page, 404 and 422 bodies, `HEAD`, a redirect and a server 5xx (run with copying's length dropped, it fails) |
| 3 | High-2 | Fixed. Each chunk is written to the client first and to the hash after, never awaited by the client; a hash that fails abandons the copy (an exception of `waitUntil`, to Sentry) and the client's answer completes whole | `proxy.test.ts` "a hash that fails leaves the client's answer whole …", "a hash that cannot be made …", "a server stream that fails part way …" |
| 4 | Medium | Fixed. A metric list that differs is judged again with the row store's sort values (`sortValuesOf`); a differing page of an order-undefined list is counted `order_undefined`, no difference line | `copy.test.ts` "rows tied on a sort value no answer shows …", "rows of different sort values …", "a page of a list whose order …" |
| 5 | Medium | Fixed. At most 4 fetches again in flight and 100 an interval per isolate; past either, `not_compared` | `copy.test.ts` "past 100 fetches again in an interval …", "past 4 fetches in flight …" |
| 6 | Medium | Fixed. The legacy proxy's log export is set after its upload with the legacy account's variables (`proxy_logs.py --account legacy`); the legacy token needs Workers Observability write (it reads the destinations; write not verified) | `test_proxy_logs.py` "the legacy account's proxy is exported …"; `test_proxy_scripts.py` "the legacy proxy's upload sets its log export …"; `test_ship_target.py` "it uploads both accounts' proxies …" |
| 7 | Medium | Fixed. The client id is HMAC-SHA-256 keyed from the Worker's `ROW_STORE_TOKEN` (interfaces 8.4) | `client_queue.test.ts` "a client is its IP and user agent, named by a hash keyed …" |
| 8 | Medium | Fixed. The line's `max_per_minute` (and, without acting, `would_refuse_budget`) is the queue object's own count, every isolate's; acting still refuses by the isolate's count | `client_queue.test.ts` "the most requests in a minute is the queue's own count, every isolate's" |
| 9 | Medium | Fixed. Tickets are random ids; a ticket not left within 10 minutes is dropped at the next call and counted `tickets_dropped` | `client_queue.test.ts` "a ticket never left is dropped …", "tickets are random …" |
| 10 | Medium | Fixed. `would_wait_ms_max` and `would_wait_ms_total` on the line and in `make limits-table`; the table's heading and DEPLOY.md say what phase 2's figures understate | `client_queue.test.ts` "a request that would have waited past 30 s …"; `test_sentry_setup.py` "limits-table orders clients …" |
| 11 | Medium | Fixed. The sweep's payment reads the row store once within the budget first (else one `row-store-failed`, nothing paid) and stops at the first payment that fails; `publish_rows` says whether it failed | `test_row_store_publish.py` "the sweep's payment of what is owed ends at a row store that does not answer within the budget", "… stops at the first entry whose payment failed" |
| 12 | Medium | Fixed. DEPLOY.md §9 gives the plan's order (token, ship, read bindings and date, then the switch) | — (document) |
| 13 | Low | Fixed. A client that stops reading leaves no copy and nothing reported; the exception is kept for a failed server stream or hash | `proxy.test.ts` "a client that stops reading before the end leaves no copy and nothing reported" |
| 14 | Low | Fixed in the reader: `make copy-differences` says the summaries' totals are a lower bound | `test_sentry_setup.py` "copy-differences groups lines …" |
| 15 | Low | Fixed: with `LIMITS_ACT=1` the request leaves its queue in a `finally` | none: no input makes the comparison raise after the answer (phase 3 only) |
| 16 | Low | Fixed. A last-sent record that cannot be written leaves every planned row owed on the ledger (`record_and_ledger`) | `test_row_store_publish.py` "a send stopped by the budget whose record cannot then be written …" |

Also done: the queue object's cost, by design (no timer, no open call, so it can hibernate
between calls in observe-only mode), estimated in
[the plan](2026-12-17-server-on-cloudflare-plan.md), "Differences from the approved design",
item 6, at about $0.30 to $0.60 a month; the local runtime's fetch of `cf.json` switched off;
the legacy account's plan could not be read with its token (DEPLOY.md §3).
