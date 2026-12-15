# Statbotics staging mirror — deploy & operate

The one doc for building, deploying, and rebuilding data on the staging mirror.
**The deterministic steps live in the [Makefile](Makefile)** beside this file —
prefer `make <target>` over ad-hoc `gcloud`. Full-history rebuilds are in
[historical-backfill.md](../../deliverables/historical-backfill.md).

PRIMARY domain: <https://statbotics.popcornpenguins.com>, the **static site**:
a static export of the Next.js frontend, hosted by Cloudflare as the
assets-only Worker `statbotics-site` (no script, so a request for a file runs
and bills no Worker; §10). Its preview address
`preview-statbotics.popcornpenguins.com` always serves the latest upload.
API <https://api-statbotics.popcornpenguins.com> (Worker `statbotics-proxy`
over the mirror's server). Prepared files: R2 bucket `statbotics-site` at
`data-statbotics.popcornpenguins.com` (what pages read); the old prepared-file
address `blobs-statbotics.popcornpenguins.com` (Worker `statbotics-blob-proxy`
over Google's storage) keeps working for old open tabs and other readers.
Cloudflare account "Popcorn Penguins". LEGACY domain (Cloudflare account #1,
zone iterativerefinement.com, cut over 2026-08-29):
`statbotics.iterativerefinement.com` 301s to the primary site
(path+query preserved; its `statbotics-web` Cloud Run service is deleted),
while `api-statbotics.iterativerefinement.com` and
`blobs-statbotics.iterativerefinement.com` STAY UP as proxies to the shared
backend/bucket — external API clients may not follow redirects, so the
legacy API hostname is a permanent alias, not a redirect.
GCP project `statbotics-staging` · Cloud Run service `statbotics-api` (the
mirror's server: the API and the rebuild) · Cloud Run service
`statbotics-web-pp` (the site's server: unused, keeps its last image as the
way back, §10) · GCS bucket `statbotics-staging-site` ·
Cloud Scheduler `statbotics-update` (every five minutes; the gate probes TBA on a
tick only while an event is within its dates, hourly otherwise) + `statbotics-gc` (daily 04:30 UTC) +
`statbotics-tba-sweep` (daily 05:30 UTC — one historical year's TBA revalidation) +
`statbotics-refresh-teams` (daily 06:30 UTC — team fields from TBA) +
`statbotics-update-icons` (daily 07:30 UTC — the live seasons' icon files; by hand
`make update-icons`).

**There is NO database.** DB retirement completed 2026-07-27 (Phase 4): the
Cloud SQL instance, the `db-password` secret, the `cloudsql.client` IAM grant,
and the `statbotics-seed` DB-mode job are deleted. Serving is
DuckDB-over-Parquet (`API_BACKEND=duckdb`) and the pipeline writes **GCS only**
— unconditionally, with no mode flag; there are no modes to switch between. Cloudflare
Workers front the mirror's server and the old prepared-file address; the
static site and the prepared files at the data address run no Worker. Cost
effect and the verification that preceded deletion: [BILLING.md](../BILLING.md).

---

## 1. Standard workflow (autonomous)

Build the feature, deploy it, and verify it in production **without pausing for
permission** — that is the expected loop for this mirror. The agent owns
correctness: adequately test in production before calling it done.

### There is exactly one way to deploy

```
make ship        # build both halves, roll the mirror's server, upload the static site, then run the three checks
```

`make ship` reads the release once: the commit the deploy checkout is at
(`git rev-parse HEAD`). It refuses to start without the two reporting
addresses in [ship.env](ship.env) (`SENTRY_DSN_SERVER`, `SENTRY_DSN_PAGES`,
written by `make sentry-setup`) and the two `POPCORNPENGUINS_CLOUDFLARE_*`
variables (§9). Its first part stops at the first step that fails:

1. `settings-check`: reads the live `statbotics-api` service's setting names
   (read-only) and refuses the roll, naming each one, when the service lacks a
   setting it must hold (`python3 -m src.settings --list service` in the
   backend gives the list).
2. `build-api`: builds the backend image (`statbotics-api:latest`) with Cloud Build.
3. `export-site`: builds the static export from the deploy checkout
   (`yarn export` with `BUCKET_URL=https://data-statbotics.popcornpenguins.com`,
   the release as `RELEASE_COMMIT`, the pages' reporting address as
   `SENTRY_DSN` and `SENTRY_REPORT_SHARE`, into `frontend/out`).
4. `upload-tool`: `wrangler --version`, which fetches the upload tool.
5. `roll`: `gcloud run services update statbotics-api --image …
   --update-env-vars` with exactly `RELEASE_COMMIT`, `SENTRY_DSN` and
   `R2_PRIVATE_BUCKET` (`python3 -m src.settings --list roll`); every other
   setting the service holds is kept.
6. `upload`: `site_static.py stage`, `wrangler deploy` to the Worker
   `statbotics-site`, then `site_static.py shipped`, which writes the commit and
   the time it went live into the build's `builds.json` entry (§10). Every
   address whose route points at `statbotics-site` (the preview address always;
   the site's address after the cutover, §10) serves the new files at once.

Both halves are built before anything in production changes: a failed build or
export changes nothing, and a missing setting stops the ship before the roll. A
failed upload leaves the new server with the old site until a ship succeeds.
The ship then prints `ship: live in N s`, and `ship: finding: over 5 minutes to
live` when it took longer (a finding, never a failure), and writes
`failures/_started.json` in the private bucket if it is absent.

Its second part runs the three checks straight after live, each even when an
earlier one failed:

- `ship-check`: `ship_check.py` against the site's address, with
  `--commit <release>`, so `/info` and a page must name the commit just shipped;
- `check-prepared`: `check_prepared.py` at the data address;
- `failure-check`: `failure_check.py --since <the ship's start>`; a failure first
  recorded before the start, or a source already late before it, is printed
  as standing and does not fail the ship. A failure first recorded during the
  ship fails it, even one that only repeats a known fault: a trailing cycle
  that runs between the roll and the failure check records the season's
  failing health checks anew, so `ship: failed (failure-check)` naming
  `health-check-failed` of a season whose checks are known to fail is a true
  line, not a failed release.

The last line is `ship: ok`, or `ship: failed (<the failed steps or checks>)`
with a non-zero exit. A failed check leaves the release live and the ship
failing: fix forward, or go back one release (ship the previous release's code
again, through a pull request and `make ship`).

**The ship log.** The whole output goes to a new file
`docs/superpowers/rig/deploy/ship-logs/<UTC YYYYMMDDTHHMMSSZ>-<commit 12>.log` in
the checkout that ran the ship (ignored by git). Its last line is the ship's
result; read the time to live from it.

**Ships report to Sentry.** Each step and check runs inside
`sentry_report.py run`: when one fails, Sentry's server project gets one error
titled `ship step failed: <name>`, with the release and the last 50 lines, the
values of `TBA_AUTH_KEY`, `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and
`SENTRY_AUTH_TOKEN` replaced by `[removed]`. A report Sentry refuses, or that
fails or times out, prints `sentry: not sent: …` and changes no exit code:
Sentry being down never stops a ship.

It does not build or roll the site's server (`statbotics-web-pp`).

**That is the only sanctioned deploy command.** Not `gcloud builds submit`, not
`gcloud run deploy`, not `wrangler deploy`, not `make deploy-api` because "only
the backend changed", not `make ship-site` because "only the frontend changed".
The component targets `build-api`, `deploy-api` and `ship-site` are
**guarded** and refuse to run without `ALLOW_PARTIAL=1`. `build-web` is
retired and refuses always (the frontend no longer builds as a `next start`
server); `deploy-web` is not part of `make ship` and would only roll the site's
server to its last image. `export-site` builds the export only (it refuses a
checkout that is not a clean `cph-staging`) and uploads nothing.

```
$ make deploy-api
ERROR: 'deploy-api' is a PARTIAL deploy step — use 'make ship'.
```

Deliberate partial deploys must opt in and be justified:
`make deploy-api ALLOW_PARTIAL=1`.

**Why this is a rule rather than a preference.** Three failure modes, all of
which have real precedent in this project's history:

1. **Hand-rolled `gcloud run deploy` drops config.** `make ship`'s roll is a
   `gcloud run services update` that sets only the release's three settings and
   **preserves** the service's other env vars, secrets, and CPU/memory. A
   typed-out `gcloud run deploy` re-specifies the container and silently loses
   them.
2. **Partial deploys drift production from branch history.** The invariant this
   whole file defends is *production == branch history, always* (see
   `check-deploy-src`). A mirror's server from one commit and a static site
   from another breaks it.
3. **"It didn't change, so I'll skip it" is a judgment call that can be wrong.**
   Rebuilding an unchanged image costs a few cents and ~2 minutes. Being wrong
   about what changed costs a stale production service and a confusing debug
   session. The rule removes the judgment call.

If you find yourself reasoning toward a shortcut — because the change is small,
because a build seems redundant, because you already know which service is
affected — that is precisely the situation this rule exists for. Run `make ship`.

Prereqs: `gcloud` auth (chondl@gmail.com), ADC present, `node` and `yarn`, and
`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and
`POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` in the environment (§9) for the
upload, the build archive and the private bucket; the ship check inside
`make ship` also needs `playwright-cli`.

The ship's export step installs the site's packages itself: it runs
`yarn install --frozen-lockfile` in `frontend/` before `yarn export`, which
installs only when `frontend/node_modules` does not match `frontend/yarn.lock`
and stops the ship (before the roll) when the lockfile is out of date. That
install uses its own cache folder, the Makefile variable `SHIP_YARN_CACHE`
(default `~/.cache/statbotics-ship-yarn`), not yarn's shared cache, which can
be corrupt on a machine shared with other work. Set it on the command line
(`make ship SHIP_YARN_CACHE=/some/folder`) to put the cache elsewhere.

## 2. MANDATORY pre-deploy checklist

Before every deploy, create this as a todo list and work through it — do not
skip items, record the evidence:

A **routine ship** is `make ship` while the site's address already points at
the static site (`make site-route-show` prints
`statbotics.popcornpenguins.com/* -> statbotics-site`): the upload changes the
live site at once, so the check runs after the ship, against the site's
address. Running `make ship-check SITE_DOMAIN=preview-statbotics.popcornpenguins.com`
before `make site-route` belongs only to a cutover (§10), not to a routine ship.

- [ ] **On the deploy branch.** Working from `cph-staging`, change merged in and pushed.
- [ ] **All suites green.** `make test` runs the four suites of this checkout and
      prints each one's time and the total: `make test-backend` (pytest, through
      `uv run` with Python 3.11 and `httpx==0.24.1`, since starlette 0.27 needs
      httpx <0.28; set `UV_CACHE_DIR` to a fresh directory if the shared uv cache is
      corrupt), `make test-frontend` (`node --test tests/*.mjs`, `yarn tsc --noEmit`,
      `yarn lint`), `make test-deploy` (the tests of the tools in this folder) and
      `make test-pages` (the contained browser suite: it builds a test export and
      binds ports 6247 and 6248). It exits non-zero if any suite failed.
- [ ] **Frontend exports.** `cd frontend && yarn export` ends with
      `postexport: 4 shells written under …/out/_shell` (a page that does not
      export fails here, before the ship).
- [ ] **Reviewed.** Task/whole-branch review clean, or findings triaged and fixed,
      with the [review lens](../../../../CLAUDE.md#fallbacks) applied: every new
      or changed catch, default, retry, skip or second address names what is
      absent or failing, why, and where the failure stays visible (the status
      line, a failing check, the failure record or Sentry).
- [ ] **Sentry use read.** `make sentry-usage` prints each Sentry project's
      accepted errors this month, of the free plan's 5,000. If the pages
      project runs high, lower `SENTRY_REPORT_SHARE` in [ship.env](ship.env)
      (the share of browsers that report) in the same pull request.
- [ ] **Shipped.** `make ship` from the deploy checkout ends with `ship: ok`.
      Record the ship log's name, its `ship: live in N s` line and its last
      line. On `ship: failed (…)`, the failing lines are in the log above it
      and in Sentry (`make sentry-recent MIN=30`).
- [ ] **The checks inside the ship.** The ship log shows the ship check's
      `commit:` line naming the release, `check-prepared: ok (N files)` and
      `failure-check: ok`; any `standing:` lines of the failure check are read
      and explained (a failure from before this ship, not caused by it).
- [ ] **Route still on the static site.** `make site-route-show` prints
      `statbotics.popcornpenguins.com/* -> statbotics-site`. If it names
      `statbotics-proxy`, the site's address is on the way back (§10) and the
      ship changed only the preview address.
- [ ] **Code-live smoke.** Hit the new endpoint/behavior on the deployed service
      (`make verify-event EVENT=<key>`, or curl the new route) — confirm it
      *responds*, not just that the revision rolled.
- [ ] **Data rebuilt if needed** (§3) and the affected data appears. After a
      rebuild, `make check-prepared` and `make failure-check` exit 0 (§3).
- [ ] **Production verification.** Exercise the feature end-to-end against the
      mirror (API + a real browser load where relevant). Capture outputs. Check
      unrelated pages for regressions.
- [ ] **`make smoke`** passes and **`make verify-web`** shows 200s for the
      primary site/API and legacy API, and the legacy site 301 pointing
      at the primary.
- [ ] **Schedulers resumed** if paused (`make resume-cron`, which also deletes
      the pause window).

### Between ships: the failure check and Sentry's monitors

The mirror's failure check (`GET /v3/data/failures`) answers 200, or 503 with
each scheduled source that is late, failed, not finished or unreadable.
`make failure-check` asks it (three tries of up to 30 s) and prints one line
per failing or standing source.

Sentry's **uptime monitor** asks it between ships: it calls
`https://<statbotics-api's run.app address>/v3/data/failures` every 5 minutes,
waits up to 30 s, alerts after 2 failed calls in a row and recovers after 1,
and mails the owner on both. A down or stalled server fails the call too. A
ship's roll does not mail: the new revision answers within a minute, so at most
one call fails. `make sentry-setup` creates it, once the failure check answers
200 or 503, and keeps these values. The **cron monitor** `location-tables`
watches the weekly location workflow (Mondays 14:17 UTC, check-in margin and
maximum runtime 30 minutes each), the one scheduled work outside the server.

Sentry's free plan accepts 5,000 errors a month and drops the rest until the
month ends; the mirror's own limits keep within it (a standing failure costs one
error, a route error at most 10 a day, a browser one report per error a day and
5 per page load). A failure stays in its source's record for 7 days after it
last occurred, beyond the time the failure check counts it, and a repeat within
that time is a Sentry log line; so is a source the failure check finds failing
again within 7 days of last finding it. A fault that keeps recurring at least
once a week costs one Sentry error in all, however often it is met; one that
recurs less often costs one each time, at most one a week. The checklist above reads the month's use at every ship.

## 3. Data rebuild flows

Deploying code does **not** re-ingest data. Choose the smallest rebuild:

| Situation | Command | Why |
|---|---|---|
| New/changed **current-year** events (e.g. offseason events on TBA) | `make reprocess-curr-year` | Full current-year recompute, fresh TBA fetch (no etag gating). ~4–6 min. |
| One **past** year changed (e.g. re-ingest 2025 with offseason support) | `make reprocess-year YEAR=2025` | Cloud Run job running `reprocess_year()`: `process_year(partial=False)` + Parquet + `publish_past_year` + chained current-year re-render. Any changed page moves the year to a new **year epoch**, so the pages update with no `HIST_EPOCH` bump. Targeted; avoids a full rebuild. |
| The **trailing year** (`CURR_YEAR − 1`) while the trailing window is open (until Dec 28 00:00 PT) | Nothing — the gate runs trailing cycles and window close | The five-minute tick refreshes it like the current year ([DATA-REFRESH.md §3](../DATA-REFRESH.md#c-the-trailing-year--trailing-cycles)). `make reprocess-year` of it runs a full trailing cycle instead of the past-year path. `make verify-trailing YEAR= EVENT=` checks one event's page against the API. |
| Full history from scratch | [historical-backfill.md](../../deliverables/historical-backfill.md) | Db-less `reset_all_years`: one pass emits every year's Parquet + site blobs under its year epoch + the current-year publish. No DB build/reseed. |

The hourly cron **does** pick up genuinely new TBA events on its own (the
`{year}/events` etag changes). The one gap is a *post-deploy backfill*: events
already on TBA **before** you shipped new ingest code have unchanged etags, so the
cron's pre-check sees nothing new — run `make reprocess-curr-year` once to force a
fresh full ingest. How and when refresh happens is documented in full in
[DATA-REFRESH.md](../DATA-REFRESH.md).

Pause the scheduled jobs around a manual rebuild (`reprocess-year` does this
itself). Concurrent manifest writers no longer erase each other's entries
(every write carries the manifest precondition), but pausing keeps a scheduled
cycle from skipping as busy or doubling the work:

```
make pause-cron && make reprocess-curr-year && make resume-cron
```

**Pause windows.** `make pause-cron` pauses the five Cloud Scheduler jobs and
writes a pause window, `failures/pause.json` in the private bucket, ending six
hours later (`make pause-cron HOURS=2` for another length); `make resume-cron`
resumes the five and deletes the window. Either fails when one of its calls
fails. `make reprocess-year` writes a one-hour window and pauses the jobs, and
on every exit, failure included, resumes them and deletes the window. While a
window holds, the failure check counts no scheduled source late, so the uptime
monitor stays quiet; an expired window is ignored, and the tick's own lateness
then shows jobs still paused.

**Running one job now.** `make run-job SOURCE=<source>` runs that source's
Cloud Scheduler job once (`job-blob-collection`, `job-tba-sweep`,
`job-team-refresh`, `job-icon-update`, or `tick`); a source without a job is
refused. Read its finish with
`python3 docs/superpowers/rig/deploy/failure_check.py --url https://api-statbotics.popcornpenguins.com --ran-since <ISO time> --sources <source>`.

**What a past season's rebuild writes.** `make reprocess-year YEAR=Y` for a past
season writes, besides its pages under the new year epoch, the season's top-100
file (`hist/{e}/team_years/Y.limit=100.metric=epa`, the first view of its Teams
page) and the season's icon sheets and sheet indexes at their fixed addresses
(`icon_sheets/Y/…`). `make update-icons` writes the live seasons' sheets.

**What a reprocess job holds.** `make reprocess-year` gives the job the
settings `python3 -m src.settings --list job` names: `PROD`, `GCS_BUCKET`,
`R2_ACCOUNT_ID`, `R2_BUCKET`, `R2_PRIVATE_BUCKET` and `SENTRY_DSN` as plain
settings, and `TBA_AUTH_KEY` and the R2 key pair from Secret Manager; and, like
`make sentry-test`, `RELEASE_COMMIT` (the checkout's commit), which every Sentry
report from the job carries. It asks the server nothing, so it starts while the
server is busy with a rebuild.

**After a rebuild, `make check-prepared`.** It makes read-only requests at the data
address and exits 0 only when every file this build's pages read is there: the
current season's 11 season parts' live copies and its top-100 live copy, the live
copy of each unsettled event of a live year, a 404 at the live address of one
settled event (it prints the `cf-cache-status` of a repeated 404), the top-100
file of every past and trailing season, and each sheet index and sheet of every
season with icon files. It prints one line per miss.

Before a deploy that changes how the manifest is written, take
`make manifest-backup` (copies `manifest.json` to
`backups/manifest.<UTC timestamp>.json` and prints the source generation).
After one that touches the pipeline, `MIN=30 make pipeline-errors` lists
backend Tracebacks and gunicorn `WORKER TIMEOUT`s.

## 4. Offseason & freshness (feature reference)

How offseason events are ingested, why their EPA is frozen, and how the
five-minute tick keeps pages fresh are documented in
**[DATA-REFRESH.md](../DATA-REFRESH.md)** — the authoritative reference for how and
when the mirror recomputes EPA. Deploy-relevant summary:

- Offseason events (TBA type 99, year ≥ 2025) ingest as `EventType.OFFSEASON`,
  `week = 9`, with quality filters; their matches **never update EPA**.
  `EVENT_TYPE_OVERRIDES` (e.g. `2026isrtp` → DISTRICT) is honored and DOES.
- Freshness comes from the five-minute scheduler tick, which probes TBA while
  an event of a live year is within its dates and hourly otherwise, through
  `/v3/site/update_curr_year`. The static site sends no ping; the ping route
  stays only for the site's server (§10). Nothing to configure per deploy.
- **Events list** buckets by date window, not status: any non-completed event
  with `start_date <= today` is *Ongoing* (even before its schedule posts —
  normal on offseason load-in days), future events are *Upcoming*, finished
  events are *Completed*. Prevents started-but-unscheduled events from vanishing.

## 5. Post-deploy gotchas

- **Edge 524 on long ETL triggers.** Cloudflare times out at ~100 s; Cloud Run
  keeps running (timeout 3600 s). A 524 from `reprocess-curr-year` is expected —
  poll `make pipeline-logs | grep "Write Snapshot"` for completion (the GCS
  publish ends with it; db-less there is no `Write DB` line at all).
  `make logs` shows only request lines, never pipeline stdout, so grepping it
  for timers never matches.
- **DuckDB sync TTL ~30 s.** A freshly published event can 404/500 for up to
  ~30 s after a write while the read layer re-syncs Parquet from the manifest.
- **Cold TBA cache.** A fresh container (new revision or job) has an empty TBA
  pickle cache: first full-year fetch ~2 min; full history ~99 min. Re-runs in
  the same container are fast.
- **8Gi / 2 vCPU floor.** The serving container runs the full EPA replay +
  snapshot + Parquet serialization; it OOMs below 8Gi (needs ≥2 vCPU). Measured:
  2Gi OOM @2055MiB, 4Gi OOM @4166MiB. Don't shrink it.
- **Jobs vs services for heavy work.** Cloud Run *services* cap at 3600 s;
  *jobs* allow far longer. Full-history / single-year rebuilds run as jobs
  (`reprocess-year`, backfills), never as an HTTP call to the service.

---

## 6. Architecture (cloud-agnostic)

A static site + the mirror's server + two blob stores + a periodic trigger.
A page reads only static files: the static site and the prepared files in the
edge store. The only page requests that reach the mirror's server are the
filtered Noteworthy and filtered Upcoming Matches tabs.

```mermaid
flowchart TB
  browser["Browser"]
  apiclient["API clients"]
  site["Static site<br/>Next.js static export"]
  edge[("Edge blob store<br/>prepared files .bin")]
  server["Mirror's server<br/>FastAPI, DuckDB over Parquet"]
  store[("Blob store<br/>the whole datastore")]
  sched["Scheduler<br/>five-minute tick"]
  browser -->|"pages and assets"| site
  browser -->|"prepared files"| edge
  browser -->|"two filtered tabs only"| server
  apiclient -->|"/v3"| server
  sched -->|"update_curr_year"| server
  server -->|"writes everything"| store
  server -->|"mirrors prepared files"| edge
```

There is no relational DB: the blob store is the whole datastore
(2026-07-27 on). The edge blob store holds a copy of what pages read and is
written by the mirror's server at the same time.

Component **contracts** — swap any implementation that satisfies these:

1. **Backend container.** FastAPI via `gunicorn -k uvicorn.workers.UvicornWorker
   main:app` on `$PORT`. Serves `/v3` (REST), `/v3/site` (frontend-shaped +
   writes blobs), `/v3/data/*` (ETL triggers). Needs TBA egress, **≥2 GiB RAM**
   (8Gi in practice). Env: every name in `backend/src/settings.py`
   `REQUIRED_SERVICE` — `PROD=True`, `GCS_BUCKET`, `TBA_AUTH_KEY`, the four
   `R2_*` settings of the site bucket, `R2_PRIVATE_BUCKET`, `SENTRY_DSN`,
   `RELEASE_COMMIT` and `BACKEND_URL` (the service's own public URL — the data
   router calls back through it). The start command
   (`python3 -m src.settings --check server`) exits before gunicorn when one is
   missing.
2. **Relational DB — NONE.** Deleted 2026-07-27. The blob store below is the
   entire datastore; there is no second source of truth to keep in sync.
3. **Blob store.** Public-read, S3-compatible. Backend writes with
   `google-cloud-storage`: a short-TTL `manifest.json` written **last** each
   cycle, immutable `v2/{logical}.{hash}` blobs, legacy unversioned paths, and
   immutable `hist/{epoch}/{logical}` site blobs for past years. Readers
   resolve logical paths through the manifest: a `blobs` entry wins, else
   `hist/{year epoch}/{logical}`, where the year epoch is
   `max(hist_epochs[year] ?? 0, hist_epoch)`. The manifest also carries
   `trailing_year` (the trailing year while its window is open, else `null`).
   Every manifest write is conditional on the generation read
   (`if_generation_match`), so the store must support compare-and-swap
   writes. Needs CORS for the site's origin.
4. **Edge blob store.** Public-read, S3-compatible, served with no compute in
   front of it. The backend writes every site-read object there as its key +
   `.bin`, plus the index `manifest.bin` (written last, `max-age=60`) and team
   part files (`backend/src/google/site_store.py`). The `.bin` names are what
   make the CDN cache them (it caches by file extension). Needs CORS for any
   origin (GET and HEAD, ETag exposed), and conditional GETs (`If-None-Match`
   → 304), because the site reads the index with `cache: "no-cache"`.
5. **Static site.** Next.js 13 `output: "export"`: `yarn export`
   (`NODE_ENV=production next build`, then `scripts/postexport.mjs`) writes
   `frontend/out`. `BACKEND_URL` + `BUCKET_URL` are **inlined at build time**
   (Next `env` block). Needs `NODE_OPTIONS=--max_old_space_size=3072` at build.
   The host must serve files with no code running per request and honour
   `public/_redirects` (status-200 rewrites of each dynamic page kind to its
   copy under `/_shell/`, and `/apikey` → `/docs/api` 301) and
   `public/_headers` (`/_next/static/*` immutable).
6. **Scheduler.** Every five minutes `GET /v3/site/update_curr_year` (the gate
   probes while an event of a live year is within its dates, hourly otherwise;
   cheap TBA etag pre-check, then a backgrounded partial update).
7. **CDN / DNS / TLS.** `statbotics.<domain>` → static site,
   `data-statbotics.<domain>` → edge blob store, `api-statbotics.<domain>` →
   backend, terminating TLS.

Data contract: a blob payload is **byte-identical** to the corresponding site-API
response for the same data, and EPA values are consistent across event page, team
page, list, and API after each cycle.

## 7. GCP and Cloudflare realization (what `deploy.sh` and the Makefile do)

| Contract | GCP service | Notes |
|----------|-------------|-------|
| Backend container | **Cloud Run** `statbotics-api` | `--allow-unauthenticated`, min 0 / max 2, cpu 2 / mem 8Gi, timeout 3600. No Cloud SQL binding — removed 2026-07-27. |
| Relational DB | **none** | Deleted 2026-07-27. Final `pg_dump` archived at `gs://statbotics-staging-db-final-export/` (private). |
| Blob store | **GCS** bucket `statbotics-staging-site` | uniform access, `allUsers:objectViewer`, CORS for the site's origin. **World-readable — never put dumps or private data here.** |
| Seed / stand-up | **Cloud Run job** `statbotics-seed` (created on demand by `deploy.sh seed`) | db-less: `reset_all_years` + `refresh_teams` + a trailing partial cycle. See also [historical-backfill.md](../../deliverables/historical-backfill.md). |
| Static site | **Cloudflare** assets-only Worker `statbotics-site` (`frontend/wrangler.toml`: no `main`, assets from `./out`, `html_handling = "auto-trailing-slash"`, `not_found_handling = "404-page"`) | Built and uploaded by `make ship` (`ship-site`: `export-site` with `BACKEND_URL=https://api-statbotics.popcornpenguins.com/v3/site`, `BUCKET_URL=https://data-statbotics.popcornpenguins.com`, `PROD=True`, `RELEASE_COMMIT` (the release), `SENTRY_DSN` (`SENTRY_DSN_PAGES` of [ship.env](ship.env)) and `SENTRY_REPORT_SHARE`, without any of which the export refuses to build; then `wrangler deploy --name statbotics-site --domain preview-statbotics.popcornpenguins.com`). The site's address reaches it through the Worker route `statbotics.popcornpenguins.com/*` (§10). |
| (the way back) | **Cloud Run** `statbotics-web-pp`, the site's server | Unused while the route points at `statbotics-site`; keeps its last image (a `next start` server reading the old prepared-file address) as the way back, `make site-route-back`. `make ship` no longer builds or rolls it. (`statbotics-web`, the old iterativerefinement frontend, was deleted 2026-08-29.) |
| Edge blob store | **Cloudflare R2** bucket `statbotics-site`, custom domain `data-statbotics.popcornpenguins.com` (no Worker route) | Every site-read object is also written there as key + `.bin`, plus the index `manifest.bin` (backend `src/google/site_store.py`). The server and its jobs require `R2_ACCOUNT_ID`, `R2_BUCKET` and the key pair below (`src/settings.py`); there is no mode without them. See [DATA-REFRESH.md §8](../DATA-REFRESH.md#8-the-r2-mirror-and-the-home-page-files). |
| Private bucket | **Cloudflare R2** bucket `statbotics-private`, no public address, no custom domain | The failure record (`failures/{source}.json`, `failures/_started.json`, `failures/pause.json`, `failures/_alerted.json`), TBA's answers kept as evidence (`evidence/tba/…`) and, from the seeing ship, the build archive (`site-builds/`, §10). Created by `make private-bucket` (prints `exists` or `created`). The server reaches it with its R2 key and the setting `R2_PRIVATE_BUCKET`, which the roll sets; `make private-bucket-check` puts, reads and deletes `failures/_probe.json` with that key. The rig reaches it with the Cloudflare token (`r2_api.py`). |
| Scheduler | **Cloud Scheduler** `statbotics-update`, `statbotics-gc`, `statbotics-tba-sweep`, `statbotics-refresh-teams`, `statbotics-update-icons` | The sources table (`backend/src/failures/sources.json`) defines all five. `statbotics-update`: `*/5 * * * *` → `/v3/site/update_curr_year`. Daily (UTC): `statbotics-gc` 04:30 → `/v3/data/gc_blobs`, `statbotics-tba-sweep` 05:30 → `/v3/data/revalidate_tba`, `statbotics-refresh-teams` 06:30 → `/v3/data/refresh_teams`, `statbotics-update-icons` 07:30 → `/v3/data/update_icons`. Each calls the server's `run.app` address (never a Cloudflare address, which cuts a long run off at the edge), GET, deadline 1800 s, no retries. `make schedule` creates each absent job and updates each present one to match the table; `make pause-cron` / `resume-cron` cover all five and the pause window (§3); `make run-job SOURCE=…` runs one now. |
| CDN/DNS/TLS | **Cloudflare**, in **two accounts** — PRIMARY zone `popcornpenguins.com` (`deploy.sh dns-pp`, plus `make site-route` for the site's address) and legacy zone `iterativerefinement.com` (`deploy.sh dns-legacy`) | PRIMARY routes: `statbotics.popcornpenguins.com/*` → `statbotics-site` (or `statbotics-proxy` on the way back); `api-statbotics.popcornpenguins.com/*` → `statbotics-proxy`, which rewrites Host to the `*.run.app` origin; `blobs-statbotics.popcornpenguins.com/*` → `statbotics-blob-proxy` over Google's storage, kept for old open tabs and other readers. `preview-statbotics…` is the custom domain of `statbotics-site`; `data-statbotics…` is the custom domain of the R2 bucket. Edge TLS throughout. Legacy worker 301s the site's legacy hostname to the primary (path+query preserved; `REDIRECT_STATUS=302` env overrides for a staged cutover) and still proxies the legacy api hostname; the legacy blob worker still proxies the bucket. run.app hosts are stable across revisions, so redeploys need no DNS change. |
| Secrets | **Secret Manager** `tba-auth-key`, `r2-access-key-id`, `r2-secret-access-key` | compute SA granted `secretAccessor`. The R2 pair comes from `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY` in the operator's environment (`./deploy.sh secrets`). `db-password` was deleted with Cloud SQL on 2026-07-27. |
| Images | **Artifact Registry** repo `statbotics` | built by Cloud Build |

**The server's settings** (`backend/src/settings.py`). The service must hold
every name of `REQUIRED_SERVICE` (`python3 -m src.settings --check server` in
the image's start command refuses otherwise); a reprocess job those of
`REQUIRED_JOB` (the same without `BACKEND_URL` and `RELEASE_COMMIT`). The roll
sets `RELEASE_COMMIT`, `SENTRY_DSN` and `R2_PRIVATE_BUCKET` (`--list roll`);
the others the service keeps from before (`--list service`, read by the ship's
`settings-check`). Tunables have defaults that hold in production, and nothing
sets them: `DUCKDB_SYNC_TTL` (30 s), `TBA_CACHE_DIR` (`/tmp/tba-cache`),
`REFRESH_TBA` (empty; `1` bypasses the TBA cache manifest, as `make
reprocess-year REFRESH_TBA=1` does), `SENTRY_ERRORS_PER_DAY` (10, the route-error
cap) and `PUBLISH_READ_RETRY_S` (`5,10,20`).

First-time stand-up order (`deploy.sh all`): `apis → bucket → secrets → images →
backend → seed → frontend → scheduler → dns-pp → dns-legacy`. The `sql` step no longer
exists. `deploy.sh` has not caught up with the static site: its `images` step
still builds the site's server image and its `frontend` step still deploys
the site's server (the frontend no longer builds as a `next start` server),
and no step creates the R2 bucket, its custom domain and CORS policy, or the
static site. On the live account those were made by hand
([Cloudflare calibration](../../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md));
a new stand-up makes them the same way, then runs `make private-bucket`,
`make private-bucket-check`, `make sentry-setup` (and commits `ship.env`),
`make schedule`, `make ship`, and the cutover (§10).
The long pole is now `seed`: a db-less `reset_all_years` over 2002–present,
bounded by TBA fetch time from a cold bucket (task timeout 2 h; ~5–8 min against
a warm TBA cache).

**Why a Worker instead of a CNAME on the API address:** a proxied CNAME to a
`run.app` host forwards the custom Host, which Cloud Run 404s (it routes by the
`*.run.app` host). The Worker sets the URL host to the run.app origin so the
subrequest carries the right Host. The static site and the data address need
no such rewrite, so no Worker script runs on them.

**Migration completed 2026-08-29:** `statbotics.iterativerefinement.com` now
301s to `statbotics.popcornpenguins.com` (acct-#1 `statbotics-proxy` Worker;
staged as a 302 first, then flipped to 301 after verification), the
`statbotics-web` Cloud Run service and its Artifact Registry package are
deleted, and the backend's `BACKEND_URL` env was repointed to
`api-statbotics.popcornpenguins.com` (config-only
`gcloud run services update --update-env-vars`). What deliberately remains on
the legacy zone: `api-statbotics.iterativerefinement.com` and
`blobs-statbotics.iterativerefinement.com` keep proxying the shared
backend/bucket, because external API clients may not follow redirects. If the
legacy zone is ever retired outright, those clients break — announce first.

## 8. Porting notes — AWS equivalents

| GCP | AWS | Porting surface |
|-----|-----|-----------------|
| Cloud Run (service) | **App Runner** / **ECS Fargate** | Same container; set `PORT`, env, VPC connector to RDS. |
| Cloud Run job (seed) | **ECS RunTask** / CodeBuild | Same image + command override. |
| ~~Cloud SQL Postgres~~ | — | No longer applicable: there is no database to port. |
| GCS + public read | **S3** + **CloudFront** | Main surface: backend writes via `google-cloud-storage` (`src/google/storage.py`). Either run a GCS→S3 shim (client honors `STORAGE_EMULATOR_HOST`, as the local rig does against fake-gcs-server) or swap the ~5 call sites to `boto3`. Manifest/versioning logic in `publish.py` is pure/portable. |
| Cloud Scheduler | **EventBridge Scheduler** | cron `0 * * * *` → HTTP target. |
| Secret Manager | **Secrets Manager** / SSM | Inject as container env. |
| Artifact Registry | **ECR** | `docker push`. |
| Cloud Build | **CodeBuild** / local docker build | Backend image only; the static site builds with `yarn export`, no container. |
| Cloudflare Worker (API) | **CloudFront + ACM** (or keep Cloudflare) | Distribution with the App Runner/ALB origin + ACM cert. |
| Cloudflare assets-only Worker (static site) | **S3 + CloudFront** (or keep Cloudflare) | Upload `frontend/out`; translate `public/_redirects` (status-200 rewrites to `/_shell/…`, the `/apikey` 301) and `public/_headers` into CloudFront Functions or behaviours. |
| Cloudflare R2 (edge blob store) | **S3 + CloudFront** | `site_store.py` already speaks S3 (boto3 against R2's endpoint); point it at S3. CloudFront must cache the `.bin` objects and pass `If-None-Match`. |

## 9. Secrets (environment variables only, never committed, never printed)

Every secret is read **only from its environment variable**. The canonical
store is the operator's macOS Keychain; the values are injected into the shell
environment at start (on the Mac and in agent containers alike). Home-directory
secret files are fully retired — there is no file fallback anywhere in the
tooling. A missing secret fails fast naming the **variable** and pointing at
the operator's environment.

| Env var | Used by |
|---|---|
| `TBA_AUTH_KEY` | `deploy.sh secrets` (writes it to Secret Manager); rig scripts via `rig_bootstrap.py` |
| `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` | `make ship` (the upload to `statbotics-site`, the build archive in the private bucket, `failures/_started.json`); `make ship-check` (the Worker rule); `make private-bucket`, `archive-copy`, `archive-compare`; `make pause-cron`, `resume-cron`, `reprocess-year` (the pause window); `make site-route`, `site-route-back`, `site-route-show`; `deploy.sh dns-pp` (PRIMARY zone popcornpenguins.com) |
| `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` | the same targets; also the R2 account id (`R2_ACCOUNT_ID`) given to reprocess jobs, `make sentry-test`'s job and `make private-bucket-check` |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | `deploy.sh secrets` (writes them to Secret Manager as `r2-access-key-id` and `r2-secret-access-key`, which the mirror's server and the reprocess jobs read; `make private-bucket-check` reads them from there) |
| `SENTRY_AUTH_TOKEN` | `make sentry-setup`, `sentry-usage`, `sentry-recent`: reading and setting up Sentry through its interface. Never printed or written. `make ship` and the workflows do not need it: the two reporting addresses are plain settings in [ship.env](ship.env) |
| `CLOUDFLARE_API_TOKEN` | `deploy.sh dns-legacy` (legacy zone iterativerefinement.com) |
| `CLOUDFLARE_ACCOUNT_ID` | `deploy.sh dns-legacy` |

Routine `make ship` needs `gcloud` auth, the two
`POPCORNPENGUINS_CLOUDFLARE_*` variables and the two reporting addresses in
`ship.env`. `CLOUDFLARE_*` are needed only when (re)running `dns-legacy`,
`TBA_AUTH_KEY` and the `R2_*` pair only when (re)writing the Secret Manager
entries, and `SENTRY_AUTH_TOKEN` only to read or set up Sentry.

All account-specific values are variables at the top of `deploy.sh` and the
Makefile; override via env to target a different project/domain.

### The R2 write key, and replacing it with one limited to the bucket

The R2 key the mirror's server writes with today is derived from the mirror's
Cloudflare API token (`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`): its access key
id is the token's id, and its secret is the SHA-256 of the token's value. It
works only against R2, but it reaches **every R2 bucket in the account**, and
it is only as private as the token itself. Replace it with a key limited to
the server's two buckets, `statbotics-site` and `statbotics-private`:

1. In Cloudflare's dashboard (account "Popcorn Penguins"), R2 → Manage API
   tokens → Create API token: permission **Object Read & Write**, applied to
   **specific buckets only**, buckets `statbotics-site` and
   `statbotics-private`. Cloudflare shows the token's Access Key ID and Secret
   Access Key once.
2. Put the two values in the environment as `R2_ACCESS_KEY_ID` and
   `R2_SECRET_ACCESS_KEY` (in the operator's Keychain; the shell picks them up
   when it is next entered from the Mac).
3. `./deploy.sh secrets` (needs `TBA_AUTH_KEY` in the environment as well): adds
   the new values as the latest versions of `r2-access-key-id` and
   `r2-secret-access-key`.
4. `make private-bucket-check`: the new key puts, reads and deletes a probe
   object in the private bucket.
5. `make ship`: its roll makes a new `statbotics-api` revision, which reads the
   `:latest` versions. Confirm the ship ends `ship: ok` and the next cycle
   finishes with no R2 error (`make failure-check`, `MIN=30 make pipeline-errors`).

Reprocess jobs are created fresh from `:latest` on each `make reprocess-year`,
so they pick up the new key with no further step.

## 10. Static site

**How it is hosted.** The site is the static export of `frontend/`
(`yarn export` into `frontend/out`), uploaded by `make ship` to the
assets-only Worker `statbotics-site` ([wrangler.toml](../../../../frontend/wrangler.toml)).
The Worker has no script (no `main`): Cloudflare serves the files itself, and
a request for a file runs and bills no Worker, cached or not. Each dynamic
page kind (event, match, team, team season) is one HTML file; the export
copies the four to bracket-free names under `/_shell/`, and
[`public/_redirects`](../../../../frontend/public/_redirects) rewrites
`/event/:event_id` and the like to them with status 200 (a rewrite to a name
with square brackets answers 307 at Cloudflare). `/apikey` answers 301 to
`/docs/api`; an unknown address answers 404 with the site's 404 page.
How pages are written for the export:
[frontend/CLAUDE.md](../../../../frontend/CLAUDE.md), "Static export and hosting".

**How long browsers keep the files.**
[`public/_headers`](../../../../frontend/public/_headers) sends every page's HTML
`Cache-Control: public, max-age=14400`: a browser keeps a page's HTML for 4 hours
and runs that build's scripts, against the data of the moment, for that long.
`/_next/static/*` (the build's script and style files, named by their content) is
sent `public, max-age=31536000, immutable`; its rule's line `! Cache-Control`
removes the 4-hour value set by `/*` so the two are not joined. Cloudflare
documents that line for Workers static assets; `make ship-check` reads both
values from the live site after each ship and fails if either is not exact.

**Carried build files.** A build's HTML names its own script files, so HTML a
browser kept, and a tab left open, need the files of the build that wrote them
after the next ship. Each `make ship` therefore uploads earlier builds' files
beside its own (`site_static.py`, run by `make ship`'s `upload` step):

1. after the export, `site_static.py stage` lists the new build's own files
   under `out/_next/static/` (into `out/.own-static.json`, which
   `out/.assetsignore` keeps off the site), archives those the archive lacks
   under `site-builds/files/` (each under its path percent-encoded, `[team]` as
   `%5Bteam%5D`, since `gcloud storage` reads square brackets as wildcards;
   `builds.json` keeps the real paths), records the build in
   `site-builds/builds.json` as staged, and copies into `out/` every retained
   build's files that `out/` lacks; a build's own files are never overwritten;
2. `wrangler deploy` uploads `out/`;
3. only after a successful upload, `site_static.py shipped` marks the build
   shipped, writing the release's `commit` and the time it went live
   (`live_at`) into its entry, and deletes from the archive the builds no
   longer retained and the files no retained build lists.

**Where the archive is.** `SITE_ARCHIVE` in [ship.env](ship.env) is read and
written, `SITE_ARCHIVE_ALSO` written too (empty for none). An archive is
`gs://statbotics-staging-site/site-builds` (Google's storage, through
`gcloud storage`) or `r2://statbotics-private/site-builds` (the private bucket,
through Cloudflare's interface with the ship's token, several files at a time).
It moves to the private bucket over three ships, so that going back one release
always finds an archive holding the release it leaves:

| Ship | `SITE_ARCHIVE` | `SITE_ARCHIVE_ALSO` |
|---|---|---|
| the seeing ship | Google's | the private bucket's |
| the failing ship | the private bucket's | Google's |
| the one-address ship and after | the private bucket's | empty |

Before the seeing ship, `make archive-copy` copies Google's archive into the
private bucket once (every file it lacks, then `builds.json`; safe to run
again), and `make archive-compare` lists both archives' builds
(`site_static.py list`: `id commit live_at`, oldest first) and exits 1 when
they differ.

A shipped build is retained until 7 days after the next shipped build; the
latest shipped build is always retained. A build staged but never marked shipped
is retained until 7 days after the first build after it shipped: it may have
gone live with only its `shipped` step failing. After a `shipped` failure,
`make ship` again is safe. `make ship-check` requests one file of the previous
shipped build that the new build does not also have, and fails unless it
answers 200.

**Addresses.**

| Address | Served by | Role |
|---|---|---|
| `statbotics.popcornpenguins.com` | Worker route `statbotics.popcornpenguins.com/*` → `statbotics-site` | the site's address |
| `preview-statbotics.popcornpenguins.com` | custom domain of `statbotics-site` | always the latest upload, whatever the route says |
| `data-statbotics.popcornpenguins.com` | custom domain of the R2 bucket `statbotics-site` | the prepared files pages read (`{key}.bin`, index `manifest.bin`) |
| `blobs-statbotics.popcornpenguins.com` | Worker `statbotics-blob-proxy` over Google's storage | the old prepared-file address, for old open tabs and other readers |
| `api-statbotics.popcornpenguins.com` | Worker `statbotics-proxy` over the mirror's server | the API, and the two filtered tabs |

The site's address is a Worker route rather than a custom domain so that the
cutover and the way back are each one change of the route's Worker.
`make site-route-show` prints where it points.

**Cutover** (the first time, or again after the way back):

1. `make ship`. The new site is live at the preview address only.
2. `make ship-check SITE_DOMAIN=preview-statbotics.popcornpenguins.com`
   passes.
3. `make site-route`: the route `statbotics.popcornpenguins.com/*` points at
   `statbotics-site` (`site_route.py` creates the proxied placeholder record
   and the route if either is missing, else changes the route's Worker). It
   prints the Worker it replaced.
4. `make site-route-show`, then `make ship-check` against the site's address.

After the cutover every `make ship` updates the site's address directly; that
is the routine ship of §2.

**The way back.** `make site-route-back` points the route at
`statbotics-proxy`, which forwards the site's address to the site's server
(`statbotics-web-pp`) with its last image. That image reads the old
prepared-file address and pings the mirror's server from live event pages;
both still work, because Google's storage keeps every object and
`manifest.json` keeps its full schema-1 `blobs` map. The way back takes
effect at once and needs no build. To return, fix forward, `make ship`, and
repeat the cutover from step 2.

**What to check.** `make ship-check` (`ship_check.py`) opens one page of each
kind, for the live seasons and three past ones, in a real browser
(`playwright-cli`) and fails when a page made a request to the mirror's
server, shows the status line "Could not load this page's data", or is nearly
empty. Before the browser it also fails when a page's HTML is not sent exactly
`public, max-age=14400`, when a `/_next/static/` file is not sent exactly
`public, max-age=31536000, immutable`, or when a file of the previous shipped
build answers other than 200 (it reads `builds.json` from the archive, so it
needs `gcloud` auth). It then prints the invocation counts of `statbotics-proxy` and
`statbotics-blob-proxy` over the run; they include other visitors (API
clients, old tabs), so judge them against the page loads: a clean static
site adds none. It reports and does not roll back; on a failure decide
between a fix-forward ship and `make site-route-back`.

**Never add:**

- **A script on the site's Worker** (a `main` in `frontend/wrangler.toml`,
  or a Worker in front of `statbotics-site`). The Worker would then run, and
  bill, on every request for every file, cached or not
  ([BILLING.md](../BILLING.md), "Cloudflare Workers: the second meter").
- **A Worker route on the data address** (`data-statbotics.popcornpenguins.com/*`).
  Same effect on every prepared-file read; and an R2 custom domain cannot be
  created on a hostname that already has a Worker route.

**Caching facts seen on the real account**
([Cloudflare calibration](../../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md),
Thu 2026-12-10, 23:20 to 23:45 PT): Cloudflare caches R2 objects only by file
extension, and the mirror's token cannot add a cache rule (zone rulesets
answer 403), hence the `.bin` names. The zone's Browser Cache TTL rewrites
`manifest.bin`'s `max-age=60` to 14400 for browsers, so the site reads the
index and `home/live` with `cache: "no-cache"` (a conditional request, 304
when unchanged).
