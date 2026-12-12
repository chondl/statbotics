# No-fallbacks design: outside-systems and failure-modes review

Review of [the design](2026-12-11-no-fallbacks-design.md) and
[its details](2026-12-11-no-fallbacks-design-details.md). Read-only. All times Pacific. Live reads
of Cloud Scheduler and Google's storage were made on Fri 2026-12-11 between 23:14 and 23:25.
Every defect below has been checked against the code, a record or vendor documentation. Most
serious first.

## Defects

### 1. The failure check stays green when a cycle never runs (R4.1, R4.3, R4.5)

**Where.** Terms ("a cycle's failure never reaches the scheduler"), R4.3, R4.5, and the details
file's Cloud Run row.

**Evidence.** The gate starts a cycle with `requests.get(f"{BACKEND_URL}/v3/data/update_curr_year")`.
That call is a background task with no timeout, and its answer is ignored
(`backend/src/data/router.py:129-130`, `:368`). `BACKEND_URL` is `https://$API_DOMAIN`
(`deploy.sh:258`), so the call goes through Cloudflare and the Worker `statbotics-proxy`, where
the edge gives up after about 100 s with a 524 (`DEPLOY.md` §5). A full cycle takes 4 to 6
minutes, so a chained `reset_curr_year` always outlasts that edge limit. The gate records its
tick as a success when it answers `backgrounded`. If the self-call never reaches a worker (a
proxy error, or the instance stalled for ten minutes as on every night of
[the start-up check](../plans/2026-12-11-page-load-performance/api-startup-check.md)), no cycle
runs, so no cycle failure is ever recorded. The tick's success is recorded anyway, and the
failure check answers 200 while nothing is refreshed. This is the case of a check reporting
"healthy" only because nothing was written.

**Smallest fix.** The record should hold one end-to-end fact. The gate records "change seen at T"
in the record. A current-season cycle's success clears it. The failure check fails when a change
seen has no cycle success within a stated bound (for example two ticks plus the longest partial
cycle). Do not record the self-call's HTTP answer as success or failure: through Cloudflare, a
long cycle that succeeds answers 524.

### 2. Re-shipping the previous build breaks pages for returning visitors and misses them for 4 hours (choice A option 2, R3.1)

**Where.** R3.1 ("exactly as shipped, with no rebuild"), choice A option 2, and the outside-systems
row "An upload of an older export is served like any upload".

**Evidence.**
- The site's HTML goes to browsers as `public, max-age=14400`, and the ship check fails if the
  value is anything else (`DEPLOY.md` §10; [ship 2 record](../plans/2026-12-11-page-load-performance/ship2-record.md)
  §2). A visitor who loaded the bad build keeps its HTML for up to 4 hours without asking again.
- That HTML names the bad build's `_next/static/` files. Carried build files exist for exactly
  this case (`DEPLOY.md` "Carried build files").
- A re-ship "exactly as shipped" uploads the previous build with the files it carried then,
  which never include the bad build's files. Those requests then fail and the pages break.
- Cloudflare's rollback documentation states the same skew: "Pages loaded before rollback can
  still request the newer version's assets"
  (https://developers.cloudflare.com/workers/configuration/versions-and-deployments/rollbacks/).
- The spec does not say what `site-builds/builds.json` records after a re-ship: which build the
  next ship treats as "previous" for its carried files and its check, or how the 7-day retention
  clock moves.

**Smallest fix.**
- Define the re-ship as the previous build's own files plus the carried files of every retained
  build, the bad build's included. This is the normal `site_static.py` stage-and-ship path, fed
  from the archive instead of an export. R3.1 should say "previous build's pages, with every
  retained build's script files".
- Record the re-ship in `builds.json` as a shipped build.
- In choice A, state the operator-visible limit: visitors who loaded the bad build within the last
  4 hours keep it until their browser's copy expires.
- This is also the only reason to prefer a re-upload over `wrangler rollback` (which the details
  file lists as "not relied on" without a reason). Say so.

### 3. One bad input freezes every event, with no sign to visitors and no way to unstick it (choice B, R1.4)

**Where.** Choice B options 1 and 2, the recommendation, R1.4, and Change-over "No refresh is
lost".

**Evidence.**
- Under the recommended option 2 for season data, a failure that repeats on every attempt fails
  every cycle. Examples are a render error on one event's file, or a Parquet read that keeps
  failing. R1.4 keeps the snapshot unwritten, so each tick runs the same failing cycle again.
- Season data include `events/{year}`, `team_years` and every `event/{key}`, so one event's
  failure stops the refresh of every event in the season.
- The spec admits visitors see "every page at the last good cycle, with nothing saying so". It
  does not say how the site gets unstuck. The only lever is a code change through `make ship`.
- `EVENT_BLACKLIST` is a code constant, so it also needs a ship.
- Choice C's own text says events run on weekends "when nobody may ship for days". The cost of
  option 2 is therefore the rest of an event weekend frozen, not "a tick".
- R2.2 keeps TBA's odd shapes out of this only for the three catches it lists, so other inputs
  can still fail the whole cycle.

A separate point: the retry bound of option 2 is left open ("a few times … bounded"). One
transient failure is already known: "A freshly published event can 404/500 for up to ~30 s after
a write while the read layer re-syncs Parquet from the manifest" (`DEPLOY.md` §5, "DuckDB sync
TTL"). A bound shorter than that window turns that known transient into a failed cycle.

**Smallest fix.** Under choice B, state for options 1 and 2:
- one failing input stops every event's refresh until a fix ships;
- the expected duration when nobody is reachable;
- that the failure check is the only signal, so choice B option 1 or 2 with choice C option 1
  means nobody hears.

Name the unstick path the owner accepts. Either "fix forward by ship", or an operator setting that
leaves one event out of a cycle (which is itself a degradation for the owner to decide). Give the
retry bound a floor taken from the DuckDB sync interval, and state it in R1.

### 4. What happens when the failure record cannot be written or read is unspecified, and writing it per source exceeds Google's per-object write rate (New entities, R4.1)

**Where.** "New entities and identifiers", which says the record is "written with a generation
precondition and retried on a lost race, as the manifest is", with `record_failure` and
`record_success` called per source.

**Evidence.**
- **The record shares the failure it records.** The most likely failure is Google's storage
  failing, and the record lives in Google's storage. The spec does not say what `record_failure`
  does when its own write fails. The likely implementation is a catch that logs and carries on,
  which is a new fallback.
- **No rule for an unreadable record.** The spec does not say that the failure check answers 503
  when it cannot read the record. "Cannot read" read as "no open entries" is a check that passes
  when it cannot reach the system (review point 4).
- **The write rate breaks Google's limit.** Google documents "One write per second" to the same
  object name, and "Writing to the same object name at a rate above the limit might result in
  throttling errors" (https://docs.cloud.google.com/storage/quotas). A cycle that calls
  `record_success` for each of its sources (`cycle:2027:events/all` and its siblings), each a
  read-modify-write of `health/failures.json`, writes many times a second. So do the service and
  a reprocess job writing at once. The manifest pattern this copies writes once per publish.
- **The fake cannot show it.** `fake_gcs.py` has no throttling fault (details file, fakes table).

**Smallest fix.**
- Each run (cycle, tick, job) gathers its outcomes and writes the record once at its end: one
  conditional read-modify-write, retried a bounded number of times.
- A record write that still fails makes the run fail: the route answers 5xx, the line is logged,
  and the exception is never swallowed.
- The failure check answers 503 `{"status": "failing", "record": "unreadable"}` when it cannot read
  the record.
- `fake_gcs.py` gains a throttling fault and a test for each of these cases.

### 5. Cloud Scheduler as it really is differs from what the spec calls seen (details file, Cloud Scheduler row; R4.3, R4.5; choice C)

**Where.** The details file marks "the five scheduled calls and their times (`deploy.sh`)" as seen.

**Evidence.** Read on Fri 12-11 at 23:18
(`gcloud scheduler jobs list --location us-central1`):

| Job | Attempt deadline | Target |
|---|---|---|
| `statbotics-gc` | 180 s | `run.app` |
| `statbotics-refresh-teams` | 900 s | `api-statbotics.iterativerefinement.com` (Cloudflare, 524 after about 100 s) |
| `statbotics-tba-sweep` | 1800 s | `api-statbotics.iterativerefinement.com` |
| `statbotics-update-icons` | 1800 s | an older `run.app` hostname |
| `statbotics-update` | 1800 s | `run.app` |

- No job has a retry count. `maxRetryDuration` is 0 s, so no retries happen. That is now seen,
  not believed.
- `deploy.sh` creates the jobs with `|| true` and updates only `statbotics-update`, so the real
  jobs have drifted from it.
- **Consequences.** The collection runs 394 to 704 s and the deadline is 180 s, so the scheduler
  records a failed attempt every night, even once R9.1 makes the collection succeed. A sweep that
  reprocesses for more than 100 s gets a 524 through the legacy alias. R4.5's error answers
  therefore reach no one for these jobs. An alert keyed on scheduler attempts would mail every
  night.
- **The schedulers are paused often.** All five were PAUSED at 23:18 (`userUpdateTime` 07:14:37
  UTC, Fri 12-11 23:14). Pausing is routine: every `make reprocess-year` pauses and resumes them
  itself. The spec does not say whether `make pause-cron` covers `statbotics-health`.
  - If it does, a forgotten resume silences the checker, which defeats "a paused scheduler shows
    here".
  - If it does not, every rebuild (2 h 28 min on Fri 12-11, of jobs taking 4 to 8 min each) makes
    the tick "late" and fails the check.
- **The schedules are written twice (lens 2).** The lateness thresholds of R4.3 copy the cron
  strings, which live in `deploy.sh` and are already out of step with the real jobs.

**Smallest fix.**
- Correct the details row. Add to U6: `make schedule` updates every job, so the URI goes to
  `run.app` and the deadline to 1800 s, and it creates `statbotics-health` outside
  `pause-cron`.
- Give each scheduled source its allowed lateness in one place that both the health route and
  `deploy.sh` read, or derive it from the job (the route can read nothing at Google without a
  new credential, so a shared constants file is the cheapest).
- State that a `reprocess-year` pause is tolerated by the threshold, or have the rebuild record
  a "paused by rebuild until T" entry.

### 6. Choice C leaves out the alert's signal, the checker's own silence, and the true cost

**Where.** Choice C options 2 and 3, and R4.3 ("It runs on a schedule").

**Evidence.**
- **The signal is not named.** The spec does not say what Cloud Monitoring watches: the
  scheduler's attempt log (false alarms, defect 5), the service's request log for a 503 on
  `/v3/data/health`, or an uptime check.
- **A stalled or down service is silent under a log-based alert.** A 503 log line never appears
  when the service is stalled (ten minutes a night today), cold-starting past the deadline, or
  down. The scheduled job only fails its attempt, which the alert does not watch.
- **Silence when the checker is gone.** If `statbotics-health` is paused or deleted, nothing
  notices.
- **An uptime check covers all three cases without a scheduler job.** A Cloud Monitoring uptime
  check on the route alerts on a non-2xx answer or a timeout. Uptime checks are free up to "1
  million executions per Google Cloud project", and "A check that executes in three regions
  counts as three executions". Every five minutes from three regions is about 26,000 a month.
- **The money is misstated.** The spec says "no cost at this volume (believed)". Google's pricing
  page says "Starting no sooner than September 1, 2027, Cloud Monitoring will begin charging for
  alerting": "$0.35 per month for each metric reference in an alerting policy", while "Metric
  policies using Billing, Quota, or Uptime metrics are not charged"
  (https://cloud.google.com/stackdriver/pricing). A sixth Cloud Scheduler job costs $0.10 a month
  beyond the three free per billing account. These are small, but the spec's figure is wrong
  after Sep 2027 for every signal except uptime.
- **TBA outages will page the owner.** A TBA outage fails the tick (R4.5) and so mails the owner
  on every run, which option 2's "a noisy source is itself a defect to fix" does not cover.
- **Under option 1 the scheduled job serves no purpose.** R4.3 schedules the failure check under
  every option, yet under option 1 nobody hears its result.

**Smallest fix.**
- Name the signal. Recommend an uptime check on `GET /v3/data/health` with an alert on its failure.
  It covers service down, stall and 503, needs no `statbotics-health` job, and is uncharged.
- State the post-2027 price and that TBA outages will mail.
- Under option 1, drop the scheduled job.

### 7. R2's evidence entries: open or not, and how any entry closes or goes (R2.1, R4.1, R4.4; lens 1)

**Where.** R2.1 ("counted in the failure record per cycle"), R4.1 ("An entry closes when its source
next succeeds"), and R4.4.

**Evidence.**
- **If an odd TBA answer opens an entry**, the failure check fails, and `make ship` exits non-zero
  for as long as the oddity persists. The cycle carries on by design (R2.2), and only the owner's
  later decision can remove the cause. During evidence collection every ship then "fails", and
  agents learn to ignore it.
- **If it does not open an entry**, the spec should say where it is seen.
- **Some sources never succeed again.** A `make reprocess-year` failure for one season, or a
  per-file source of a trailing season after window close, has no next success. Its entry stays
  open for ever.
- **The source grammar is not defined.** The spec gives only examples (`cycle:2027:events/all`,
  `job:gc_blobs`, `tick:live_copies`). It defines neither the grammar nor the entry's lifecycle,
  which lens 1 requires for a new identifier grammar.

**Smallest fix.**
- Define the source grammar in "New entities".
- Give each kind of entry a "counts toward the failure check: yes or no". R2 counts are "no",
  shown in `/info` and `make health` output.
- State how an entry whose source can no longer run closes: re-run the source, or the entry is
  dropped when its season leaves the live set.

### 8. Nobody checks that the previous build still reads today's data (R3.2, R8.4)

**Where.** R3.2 ("every file and field it reads is still written").

**Evidence.**
- The ship check runs against the build just shipped, never the previous one (`DEPLOY.md` §10).
- R3.1's check runs once, at calibration, and then on the day the way back is needed.
- Every `make ship` changes the backend with the frontend, so a backend change can stop writing
  a field the previous build reads. That is found only when the way back is used.
- The spec does not say how many builds back the guarantee holds. `make site-reship-previous`
  reaches one build back, but a retained build stays re-shippable for 7 days.

**Smallest fix.** State the guard: the declared list's `older_builds` entries (C15's mechanism)
name the files and fields the previous build reads, and the rehearsal checks them. State that the
guarantee is one build back. Say plainly that fields are checked only where the declared list
names them.

### 9. "A container that exits before listening takes no traffic" rests on documentation alone (outside-systems table, R5.2)

**Where.** The table row marked "Believed (documentation)".

**Evidence.**
- This belief is load-bearing. If it is wrong, a revision missing a setting serves 100% and every
  API request fails.
- The one related observation, the TCP probe passing about 1 s after start, shows the probe is
  weak. It does not show that a revision whose container exits gets no traffic.
- `make ship` rolls the image with `services update --image` (Makefile comment at line 35), which
  keeps the live settings. R5.3's comparison of `deploy.sh` with the jobs does not cover the live
  service.

**Smallest fix.** Run one calibration before the seeing ship. Deploy a revision with one setting
removed using `--no-traffic --tag`, and read its status: not ready, and traffic unchanged. This
changes production configuration (a tagged revision with no traffic), so it is an operator step
the owner approves. List it under new operator steps.

### 10. Public record text built from exception messages; evidence objects may carry request headers (New entities; Security)

**Where.** `message` in the record, and the evidence objects, which are "TBA's raw answer, kept whole".

**Evidence.**
- The bucket is publicly readable: seen, and it has uniform access
  (`gcloud storage buckets describe`, Fri 12-11 23:20).
- `message` is unspecified, so an implementer will write `str(e)`. boto3 and requests errors
  carry endpoint URLs, among them the R2 account host `{account}.r2.cloudflarestorage.com`, and
  query strings. That is error passthrough into a public object (lens 8.2).
- TBA's key goes in the `X-TBA-Auth-Key` header (`backend/src/tba/main.py:19`), not the URL, so
  URLs are safe today. "Kept whole" does not say that the request is excluded.

**Smallest fix.**
- `message` is built from named fields: the exception's type name, the path, and the status
  code. It contains no URL host or query string.
- An evidence object holds the answer's status, body and response headers, never the request's
  headers.
- A test asserts that neither the record nor an evidence object written from a failing fake
  contains the TBA key or an R2 host.

### 11. The fakes table has gaps that the defects above fall into (details file, "Outside systems: the fakes")

**Where.** The details file, "Outside systems: the fakes".

**Evidence.**
- Cloud Run and Cloud Scheduler have no fake ("none").
- Google's fake lacks throttling (defect 4).
- R2 deletes being immediate is believed with no source.
- Nothing records the self-call's answer (defect 1).

**Smallest fix.**
- Add a throttle fault to `fake_gcs.py`.
- Add a test-side stand-in for the gate's self-call that can fail or hang.
- Mark the Cloud Scheduler retry and deadline facts as seen (Fri 12-11 23:18, above), with the
  drift of defect 5.

### 12. The per-entity check in production has no method, request count or time (G2)

**Where.** G2 ("check-prepared checks presence for every listed entity in production").

**Evidence.** `teams/all` lists 8,527 teams (the audit, M32). A request per team inside every
`make ship` costs thousands of requests and minutes. A listing of `v2/team/` keys through R2's S3
interface costs about 9 Class A calls. The spec does not say which method it uses or how long it
adds to the ship.

**Smallest fix.** State the method (an index-and-listing comparison, not a request per team) and
its expected time.

### 13. Growth and retention of evidence objects (New entities)

**Where.** New entities, the evidence objects.

**Evidence.** `evidence/tba/{date}/{path}.json` gains one object per odd path per day, with no
retention stated. The bucket also has a 7-day soft delete (`retentionDurationSeconds: 604800`), so
each overwrite of `health/failures.json` is kept, and billed, for 7 days. The cost is negligible
at its size.

**Smallest fix.** One sentence: evidence is kept until the owner's R2 decision, then pruned. A
lifecycle rule would be a bucket-setting change, so it would be an operator step.

## Per-lens dispositions

1. **Identity and entities.** Findings: defect 7. The source grammar is a new id grammar given
   only by example, with no lifecycle for entries whose source disappears. The failure record,
   evidence objects, route and archive are otherwise listed under "New entities".
2. **Single source of knowledge.** Findings: defect 5. Scheduler cadence lives in `deploy.sh`, in
   the real jobs, which have already drifted, and in the lateness thresholds of R4.3. Checked:
   the allowed-fallbacks list follows the existing `serverExceptions.ts` pattern rather than
   creating a second one.
3. **State layer and caching.** Findings: defect 4 (write rate, failure semantics) and defect 2
   (`builds.json` state after a re-ship). Checked: the record is correctness-critical and sits in
   a strongly consistent store with preconditions. Choosing Google's storage over R2 is right,
   since conditional writes are seen on R2 but the record's readers are server-side.
4. **Config, secrets and environment.** Findings: defect 9 (exit-before-listen not calibrated;
   the live service is not compared). Checked: no new secret. The failure check needs no
   credential beyond the service's own. The TBA key leaves the source.
5. **Layering and placement.** Findings: defect 1. A cycle's start depends on a self-call through
   Cloudflare whose outcome nobody owns. Checked: the record package `backend/src/health/` owns
   one job. The design demands no new setting of an outside system except the scheduler and
   alert operator steps, which are named.
6. **Succession.** Pass with a note. R3.3 lists the service, target, routes and unversioned copies,
   and U8 owns the targets. Defect 2's `builds.json` handling is the one gap in the replacement.
   `statbotics-proxy`'s forwarding of the site address to `statbotics-web-pp` should be named in
   R3.3's sweep.
7. **Vocabulary and naming.** Pass. Checked: "failure record", "failure check", "health check",
   "cycle" and "tick" are defined once and used consistently, and "health check" (an invariant)
   and "failure check" (the route) are kept apart. The route path `/v3/data/health` and the job
   `statbotics-health` echo "health check" for the other concept. A rename to `/v3/data/failures`
   would remove that collision, but it is minor.
8. **Security invariants.** Findings: defect 10 (error passthrough into a public object; request
   headers in evidence). Checked: the TBA key is sent as a header, not in URLs. The record and
   evidence go to an already-public bucket, and the spec says so. No new credential is asked for.
9. **Proportionality.**
   - The whole-site archive is justified only if a re-ship carries every retained build's files
     (defect 2), since `wrangler rollback` already keeps 100 versions.
   - Under choice C option 2, the `statbotics-health` scheduler job is redundant with an
     uncharged uptime check (defect 6).
   - New operator steps the hand-off must name as costs: `make schedule` (and the scheduler
     corrections of defect 5), the alert and its channel, the exit-before-listen calibration
     (defect 9), the one re-ship calibration, and any lifecycle rule (defect 13).
