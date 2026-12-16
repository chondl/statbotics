# What the mirror logs to Sentry today

> **Built since (Tue 12-15):** the stream the owner chose, a log line at the start and at the
> finish of every pipeline run, ticks included, on the branch `feat/pipeline-run-lines`; it
> reaches production at the next ship. The second feedback release (`release/feedback-2`) adds
> a progress line every minute while a run is open, so a run killed at its limit leaves its
> figures so far: about 20 to 50 more lines on a quiet day, about 200 on a heavy rebuild day.
> What each line carries, the leading indicators and the cost as built (about 590 lines and
> 0.47 MB a day, 0.28% of the 5 GB, before the progress lines) are in
> [the run lines design](../../specs/2026-12-15-pipeline-run-lines-design.md). This page
> describes the mirror before that ship. Since Tue 12-15 23:58 PT the proxy Worker exports
> only its exceptions, with no request header, address or place (requirements F13.8), so the
> Worker's line per API request described below has stopped.
>
> **Also built since (Tue 12-15), on the branch `release/feedback-3`:** the request stream, in
> the shape of a line per slow request (over `API_SLOW_S`, 1 s) and a five-minute summary per
> route family rather than a line per request, with loop-stall lines and the note `api-slow`:
> about 1.8 MB a day, 1.1% of the 5 GB, in
> [the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md).

Sentry keeps two kinds of record for the mirror: **errors**, which open issues and send
mail, and **log lines**, short timestamped messages read on Sentry's Logs page. The free
plan allows 5,000 errors and 5 GB of log lines a month; the billing month starts on the
14th. This page covers log lines. All times are Pacific.

## Why no log lines appeared

Nothing was broken. The mirror's server sends a log line only when something goes wrong
in a particular way (the table below), and since Sentry went live (Tue 12-15 02:40) nothing
has: the failure record shows no failure and no note for any source. Errors arrived
because the build sent test errors on purpose; no step sent a test log line.

The evidence:

- A log line sent from a development machine with the server's own Sentry module was
  answered 200, with no rate-limit header, and was readable on Sentry's Logs page about a
  minute later. Sentry reports an ingestion delay of about 61 seconds, and that is why an
  earlier read found nothing: it came too soon.
- Sentry's usage figures for the month count those test lines as accepted log lines and
  log bytes, so log lines need no setting and no change of plan.
- The proxy Worker's log export, turned on Tue 12-15 07:31, delivered its first lines
  within minutes: Cloudflare's greeting line, then one line per API request it handles.
  These were the first log lines Sentry accepted from Cloudflare for the mirror.
- The server's log of Cloud Run shows no `sentry: not sent` line, so no send failed.

### What was fixed

- **The rig's log lines.** The rig had no way to send a log line at all. Its new one was at
  first discarded: Sentry answered 200 and then counted the line as invalid ("no data")
  because it carried no trace id. The rig now adds one, and the line arrives. A send can
  be accepted and then dropped, so only reading the line back proves delivery.
- **Delivery test.** `make sentry-test` sends a test error and a test log line from the
  server and the rig, all four with the same mark, then reads both log lines back from
  Sentry and fails if they do not arrive within five minutes. `make sentry-recent-logs`
  prints recent log lines from every project. Both read with Sentry's most accurate
  search: once the proxy Worker's lines arrived, a normal search scanned only part of the
  lines and missed the few test lines among them.
- **Lost lines are counted.** The server's module now counts and prints, once each, every
  error or log line the Sentry library drops: a failed send, a 429 answer, a line held back
  because of a rate limit, or a full queue. Before, a log line held back because of a rate
  limit or a full batch was dropped without being counted or printed, and a failed send
  was counted twice. A line that Sentry accepts and then discards cannot be seen by the
  sender; the read-back in `make sentry-test` catches that case.
- **The Worker's export script** reported a refusal when Cloudflare had in fact applied the
  setting, because Cloudflare adds default fields of its own to its answer. It now compares
  only the fields it sets. It leaves Cloudflare's `redact_query_string` setting as it is.
- **Query strings** (owner's decision, Tue 12-15) are now sent to Sentry with a request's
  path, by the server and by the page collector. Keys, tokens, request headers, cookies
  and visitors' network addresses are not. The fact that makes this safe: the public API
  takes no key or token in a query string, and the TBA key travels only in a header of the
  server's own requests to TBA. A secret's value is still removed wherever it appears.

### What still needs someone

- **The Worker's export** carries, on each line, the visitor's user agent, three request
  headers (`accept`, `accept-encoding`, `accept-language`), the city, region, country and
  time zone Cloudflare places the visitor in, and the Cloudflare data centre; no network
  address. The owner allowed these fields on Tue 12-15, and F13.3 now lists them.
- **Shipping.** The changes ship in the release of Tue 12-15 (branch
  `release/feedback-1`), after which `make sentry-test` proves log delivery from the server
  itself.

## What the mirror sends as a log line today, and when

| Sender | Where in the code | Sent when |
|---|---|---|
| Server | the failure record, a failure's report | a failure that is already recorded (in this run or still stored) happens again; the first occurrence is an error, each repeat is a log line |
| Server | the failure record, a failure's report | a file cannot be built (`render-failed`): one log line per file; the run also sends one error per fault at its end |
| Server | the failure record, the per-run cap | a run has already sent 20 errors; each further error becomes a log line |
| Server | the failure record, a note | a note is recorded: the state snapshot absent or refused, TBA not answering or limiting the mirror, or an unreadable TBA answer too large or not JSON to keep |
| Server | the failure record, an exception that leaves a run | the run's failure is already standing, or the run is past its 20 errors |
| Server | the route-error cap | an error that no code caught has already been sent 10 times that day (same error type and line) |
| Server | the test entry | `make sentry-test` runs |
| Rig | the rig's sender | `make sentry-test` runs |
| Pages | (none) | the page collector sends errors only, never log lines |
| Proxy Worker | Cloudflare's log export | every request the Worker `statbotics-proxy` handles, at `api-statbotics.popcornpenguins.com`: one line with the method and the full address |

**So a healthy day produces no log line from the mirror's own code.** The only lines are
the proxy Worker's, one per API request through it. Today's design sends no line when the
pipeline runs normally and none for a visitor's request to the server.

Evidence that the pipeline runs lives elsewhere:

- **The failure record**, shown at `/info` and judged by the failure check: each source's
  last-started and last-finished times. Sentry's uptime monitor calls the failure check
  every five minutes and sends mail when it fails twice in a row.
- **Cloud Run's request log**: every request to the server, including each tick, cycle
  trigger and daily job, with its status. The server's printed output (each cycle's
  steps and timings) is in Cloud Run's log too.
- **Cloudflare's analytics**: page views and requests for the site, which runs no code
  that could log.

## Facts for a design of what to log

Measured from Cloud Run, Cloudflare and Sentry on Tue 12-15. December is the offseason;
event-season traffic is not known and could be several times higher.

**Pipeline activity per day**

| What | Per day | Source |
|---|---|---|
| Ticks (the gate) | 287 on Mon 12-14: every five minutes while an event is within its dates, hourly otherwise (24) | Cloud Run request log |
| Cycles that finish with a snapshot write | 1 to 4 on quiet days (Sun 12-13: 1, Mon 12-14: 2); 24 on Fri 12-11 and 47 on Tue 12-08, days with a ship or a rebuild | the server's printed output |
| Daily jobs | 4 (icons, team refresh, TBA sweep, blob collection) | Cloud Run request log |
| Deploys | 17 new revisions from Mon 11-16 to Tue 12-15 (about one every two days; up to 6 in one day) | Cloud Run revisions |

**API requests to the server per day** (Cloud Run's request count, all statuses, UTC days)

| Day | Requests |
|---|---|
| Tue 12-08 | 14,188 |
| Wed 12-09 | 13,947 |
| Thu 12-10 | 13,906 |
| Fri 12-11 | 13,431 |
| Sat 12-12 | 16,167 |
| Sun 12-13 | 24,945 |
| Mon 12-14 | 29,827 |

Between 06:40 and 07:40 on Tue 12-15 there were 3,950 requests, 98% of them from four API
clients. The pipeline's own requests (ticks, jobs, the uptime monitor) are about 600 a
day of these. In a ten-minute window, 391 of the server's 626 requests (62%) went through
the proxy Worker.

**Size of one log line**, as Sentry bills it: about 380 bytes for a server line (three
test lines came to 1,133 bytes), and about 1,520 bytes for a proxy Worker line (326 lines
came to 495,543 bytes), because of the many attributes Cloudflare attaches.

**What each candidate stream would use of the 5 GB a month** (30 days, 5 GB taken as
5,000 MB)

| Stream | Lines a day | Size a month | Share of 5 GB |
|---|---|---|---|
| Pipeline run start and finish, every source, ticks included (**built**: see the note at the top) | about 600 | about 7 MB; 14 MB as built | about 0.13%; 0.28% as built |
| Progress lines, one a minute while a run is open (**built** in the second feedback release) | 20 to 50; about 200 on a heavy rebuild day | under 2 MB | under 0.04% |
| Pipeline run start and finish, ticks left out | 10 to 100 | under 1.5 MB | under 0.03% |
| One line per API request, from the server | 14,000 to 30,000 | 160 to 340 MB | 3% to 7% |
| API latency lines: a line per request over 1 s, a five-minute summary per route family and run state, loop stalls (**built** in its place: see the note at the top) | about 2,200 | about 55 MB | about 1.1% |
| The proxy Worker's export as it runs today | 8,700 to 18,500 | 400 to 840 MB | 8% to 17% |
| One line per page view | not possible | | |

A line per page view is not possible under the tenet: a page sends nothing to an outside
service but error reports, and no Worker runs on a request a page makes, so nothing exists
that could send one. Page views are counted in Cloudflare's analytics.

The figures for API requests scale with traffic: if event-season traffic is five times
December's, the proxy Worker's export would reach 40% to 85% of the allowance. Sentry's
behaviour once the allowance is used up was not checked.
