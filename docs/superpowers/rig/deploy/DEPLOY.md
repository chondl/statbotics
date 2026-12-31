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
API <https://api-statbotics.popcornpenguins.com> (the API Worker, from the row store, since
the cutover of Fri 2026-12-25; Worker `statbotics-proxy` over the mirror's server when the
routing switch names it; §3, "The routing switch"). Prepared files: R2 bucket `statbotics-site` at
`data-statbotics.popcornpenguins.com`, the only address pages read.
Cloudflare account "Popcorn Penguins". LEGACY domain (Cloudflare account #1,
zone iterativerefinement.com, cut over 2026-08-29):
`statbotics.iterativerefinement.com` 301s to the primary site
(path+query preserved), while `api-statbotics.iterativerefinement.com` STAYS UP
as a proxy to the shared backend — external API clients may not follow
redirects, so the legacy API hostname is a permanent alias, not a redirect.
What is left of the old frontend and of the blob addresses
(`blobs-statbotics.*`, which proxy Google's storage) is deleted by
[the decommissioning](#11-the-decommissioning); nothing in this folder builds,
deploys or routes to them.
GCP project `statbotics-staging` · Cloud Run service `statbotics-api` (the
mirror's server: the API and the rebuild) · GCS bucket `statbotics-staging-site` ·
Cloud Scheduler `statbotics-update` (every five minutes; the gate probes TBA on a
tick only while an event is within its dates, hourly otherwise) + `statbotics-gc` (daily 04:30 UTC) +
`statbotics-tba-sweep` (daily 05:30 UTC — one historical year's TBA revalidation) +
`statbotics-refresh-teams` (daily 06:30 UTC — team fields from TBA) +
`statbotics-update-icons` (daily 07:30 UTC — the live seasons' icon files; by hand
`make update-icons`). Under the writer switch's `watcher` (production since Sun 2026-12-27;
§1, "The writer switch") the five jobs are paused and the match-day watcher writes the data.

**There is NO database.** DB retirement completed 2026-07-27 (Phase 4): the
Cloud SQL instance, the `db-password` secret, the `cloudsql.client` IAM grant,
and the `statbotics-seed` DB-mode job are deleted. Serving is
DuckDB-over-Parquet (`API_BACKEND=duckdb`). The pipeline keeps its own store in
GCS and writes every prepared file a page reads to R2, unconditionally, with no
mode flag. A Cloudflare Worker fronts the mirror's server; the static site and
the prepared files at the data address run no Worker. Cost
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
written by `make sentry-setup`), the two `POPCORNPENGUINS_CLOUDFLARE_*`
variables and the legacy account's `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
(§9), with `COPY_REQUESTS` or `LIMITS_ACT` of ship.env other than `0` or `1`, and with
the routing switch `API_ADDRESSES_SERVED_BY` other than `statbotics-proxy` or
`statbotics-api-worker` (§3, "The routing switch"), and with the writer switch `DATA_WRITER` other than
`tick` or `watcher` (§1, "The writer switch"), naming it. It also refuses to start, naming each
one missing, without the three tools `watcher-image` builds and pushes the watcher's image with
on the path (the Makefile's `SHIP_TOOLS`): `crane` (it appends the image's layers and pushes
them), `uv` (it installs the image's packages for its platform) and `npx` (it runs wrangler for
the registry's push credentials). `check-deploy-src` refuses a checkout that is not on
`cph-staging` or holds uncommitted changes under `backend/`, `frontend/`,
`api-worker/` or `docs/superpowers/rig/deploy/proxy/`. Its first part stops at the
first step that fails:

1. `settings-check`: reads the live `statbotics-api` service's setting names
   (read-only) and refuses the roll, naming each one, when the service lacks a
   setting it must hold (`python3 -m src.settings --list service` in the
   backend gives the list). Then `proxy-permissions`: `proxy_logs.py --prove`, for the
   primary account and then with `--account legacy`, writes each account's log destination
   `statbotics-sentry-logs` with the values it already holds (or creates it, used by no
   Worker yet), which proves the token's Workers Observability write, the one permission
   `upload-proxies` needs that a script upload does not prove. No Worker changes; a refusal
   stops the ship before anything of production has changed. Then `proxy-secrets`:
   `proxy_secrets.py` reads the bindings of `statbotics-api-worker` and `statbotics-proxy` in
   the primary account and of `statbotics-proxy` in the legacy account (read-only) and fails,
   naming the Worker, when one holds no secret `COPY_TOKEN`; it prints `proxy-secrets:
   COPY_TOKEN in statbotics-api-worker, statbotics-proxy, legacy statbotics-proxy`. A Worker
   without it stops the ship before anything is built or uploaded (`make copy-token` puts it
   back, at once).
2. `archive-check`: `site_static.py check` reads `builds.json` from
   `SITE_ARCHIVE` and from `SITE_ARCHIVE_ALSO` (read-only), and stops the ship
   when either has none or cannot be read (§10, "An archive without its list").
   Then `pages-precondition`: `check_prepared.py --only` over the declared paths the
   Makefile's `PAGES_READ_FIRST` names (the season figures file and the team figures
   parts), by this release's declared list, at the data address (read-only): a file this
   release's pages read first that is missing stops the ship before anything is built or
   changed (§1, "The season-file ships").
3. `build-api`: builds the backend image (`statbotics-api:latest`) with Cloud Build.
   Then `watcher-image`: `watcher_image.py` builds the release's watcher image
   (`backend/Dockerfile.watcher` at the release, no Docker daemon) and pushes it to the
   production starter's repository (`WATCHER_STARTER` of [ship.env](ship.env)), keeping its
   reference in `ship-logs/watcher-images/<release 12>.ref` for `starter-deploy`; then
   `watcher_deploy.py check-settings` runs this release's `python3 -m src.settings --check
   watcher` over the production container's settings (every name `--list watcher` gives, with
   production's values; each secret present by a placeholder) and refuses a list that names
   `CURRENT_SEASON`, `TBA_URL`, `CLOCK_PLAN` or another of the starter's own settings, which
   would make the container a rehearsal process. Under `DATA_WRITER=tick` too: every ship proves
   the image builds and its settings pass (§1, "The writer switch"). Its local part (the
   release's `backend/` archived, the packages installed for `linux/amd64`, four layers of
   about 547 MB in all) took 5 s with a warm package cache and 10 s with an empty one on an
   aarch64 Linux machine (Fri 2026-12-25); the push of those layers to Cloudflare's registry
   is not yet timed (the first ship's log shows the step's whole time). A registry that
   refuses the push, or a push credential wrangler cannot make, fails this step: the ship
   stops before `export-site`, with nothing of production changed but the backend image
   `statbotics-api:latest` that `build-api` pushed, which the next roll or job of `:latest`
   would use, as after any failure after `build-api`.
4. `export-site`: builds the static export from the deploy checkout
   (`yarn export` with `BUCKET_URL=https://data-statbotics.popcornpenguins.com`,
   the release as `RELEASE_COMMIT`, the pages' reporting address as
   `SENTRY_DSN` and `SENTRY_REPORT_SHARE`, into `frontend/out`).
5. `upload-tool`: `wrangler --version`, which fetches the upload tool.
6. `api-worker-deps`: `yarn install --frozen-lockfile` in `api-worker/`, with the
   export's cache folder; it installs only when `api-worker/node_modules` does not
   match `api-worker/yarn.lock`, and stops the ship when the lockfile is out of date.
7. `deploy-api-worker`: `wrangler deploy` in `api-worker/` with the wrangler its
   lockfile pins, which uploads the API Worker `statbotics-api-worker` to its test
   address (`TEST_ADDRESS` of [ship.env](ship.env), §6) with `--var` for the release
   (`RELEASE_COMMIT`), the server project's reporting address (`SENTRY_DSN`, from
   `SENTRY_DSN_SERVER`), the limits' switch (`LIMITS_ACT` of ship.env), the server's own
   `run.app` address (`SERVER_ORIGIN`, read from the service; the step fails when none
   is read) and the test address (`TEST_ADDRESS` of ship.env). The command sets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` from
   the two `POPCORNPENGUINS_CLOUDFLARE_*` variables, because in this repository the
   unprefixed names are the legacy account's (§9). A Worker deploy has no gap:
   Cloudflare switches its code between requests. The row store's `ROW_STORE_HOLDER` is the
   switch record's holder (`writer_switch.py --holder`, printed as `deploy-api-worker:
   ROW_STORE_HOLDER=<holder> (the switch record)`): `none` under a settled tick, `required`
   while a watcher may send rows (§1, "The writer switch").
8. `upload-proxies`: `deploy.sh upload-proxies` from the deploy checkout uploads the
   proxy Worker `statbotics-proxy` of both accounts with `COPY_REQUESTS` of ship.env
   written into their scripts, and the routing switch into the legacy one (with
   `statbotics-api-worker` it forwards every request to the primary API address; §3, "The
   routing switch"): the legacy account's first (with the unprefixed
   `CLOUDFLARE_*` names, its own) and its log export, then the primary account's and its
   log export, each set again because an upload resets it (§3, "The copy and the
   limits"); the legacy token therefore needs Workers Scripts and Workers Observability
   write in its account. Each upload is multipart with metadata naming the compatibility
   date and keeping the Worker's secrets (`keep_bindings`). Every answer of Cloudflare's
   interface is checked; a refused upload stops the ship before the roll. The ship log says
   where production stands: `upload-proxies: the legacy account's proxy uploaded and its log
   export set`, then the same for the primary account's. A refusal in the legacy account
   (`stopped in the legacy account; the primary account's proxy is unchanged`) leaves the
   primary account's proxy, the server and the site as the previous release left them; only
   the API Worker at the test address is new. A refusal in the primary account (`stopped in
   the primary account; the legacy account's proxy is this release's`) leaves the legacy
   proxy new and the primary old, with the server and the site as before; with
   `COPY_REQUESTS=0` both proxies answer every client as before. The next `make ship` uploads
   both again.

   **One compatibility date.** Every Worker the rig uploads (the API Worker, the site and
   both proxies) names the compatibility date of `api-worker/wrangler.toml`
   (`compatibility_date.py`), the date the API Worker's and the proxies' tests run at;
   the ship refuses to start without it. **The first ship that names it changes the
   proxies' date**: before it they were uploaded with none, so they ran at Cloudflare's
   oldest date, 2021-11-02. Read against Cloudflare's list of compatibility flags (Thu
   2026-12-17), the flags between that date and 2026-12-01 that can change what a
   pass-through proxy does for a client are: `url_standard` (2022-10-31: the WHATWG URL
   parser, so a path with `//`, a percent-encoded character or a malformed escape reaches
   the server as the client wrote it, where the old parser collapsed, re-encoded or
   refused it), `fetch_standard_url` (2024-06-03), `upper_case_all_http_methods`
   (2024-10-14: a lower-case method such as `patch` is accepted), `brotli_content_encoding`
   (2024-04-29: `br` passes between client and server), and
   `strip_authorization_on_cross_origin_redirect` (2025-09-01, only for a redirect the
   proxy follows; it follows none, since the client's request is forwarded with its
   `manual` redirect mode). The streams flags (`streams_enable_constructors`,
   `transformstream_enable_standard_constructor`, `fixup-transform-stream-backpressure`)
   are what the copying path needs. None changes a well-formed `GET` of the API; the
   API's own paths and parameters hold no `//` or malformed escapes.
   The new primary proxy drops every `x-statbotics-*` header before asking the server, so
   in the minutes between this step and the roll the previous revision's own calls, still
   sent through the API address, reach the server without their `X-Statbotics-Trigger`,
   and a cycle started then carries no trigger on its run lines (only at the preparatory
   ship: from it on the server's own calls go to its own address).
9. `legacy-forward-check`: `legacy_forward_check.py` (§3, "The routing switch") checks the
   legacy API address's forward against the address it reaches. It runs directly after
   `upload-proxies`, the first moment its subject (both proxies and the API Worker) is live,
   so a failure stops the ship before the server is rolled or the pages change. It needs
   `SENTRY_AUTH_TOKEN` (it reads back the API Worker's `client-limits` lines; the ship checks
   the token's presence at its start) and reads the copy token from Google's secret store.
   Its read-back waits at most 390 s: a client's `client-limits` line is written at the end
   of the five-minute interval its requests fell in (300 s at most), readable in Sentry
   about a minute later, and 30 s for a late read.
10. `writer-switch-prepare`, `failure-init`, `roll`, `writer-switch`, `starter-deploy`,
   `handover-check`: the writer switch's steps around the roll, which bring production to the
   writer `DATA_WRITER` names (§1, "The writer switch"). Under `DATA_WRITER=tick` with a
   settled tick record each only checks: `writer-switch-prepare` writes the switch record
   `tick` if there is none, `writer-switch` does nothing, `starter-deploy` and
   `handover-check` check that no production starter exists. `failure-init`
   (`failure_check.py --init`) writes `failures/_started.json` in the private bucket if it is
   absent and adds the judging start of every source of the group the switch record judges
   that has none, written as the file's own `started` (so the first ship neither hides a
   source already going late nor restarts its clock). It runs before the roll, so the new
   server, which judges a source with no judging start as the failing item `no-start`, never
   meets one (a false alert otherwise). When `failure-init` or the `roll` fails, `writer-switch`
   never runs, so the ship runs the step `put-back` at once (`writer_switch.py --prepare` with
   `--data-writer tick`): a record left `switching` by this ship's `writer-switch-prepare` is
   put back to a settled tick (its own roll with `WATCHER_RUNS=none`), and a settled record is
   left as it is; the ship still ends `ship: failed (<step>)`.
   The `roll` itself:
   `gcloud run services update statbotics-api --image …
   --update-env-vars` with exactly `RELEASE_COMMIT`, `SENTRY_DSN`,
   `R2_PRIVATE_BUCKET`, the row store's `ROW_STORE_URL`, `BACKEND_URL` (the server's own
   `run.app` address, read from the service; the step fails when none is read), the
   five API latency settings and the run lines' progress ceiling from
   [ship.env](ship.env) (`API_SLOW_S`, `API_SUMMARY_S`, `API_STALL_S`,
   `API_LINES_PER_DAY`, `API_STALLS_PER_DAY`, `RUN_PROGRESS_LINES_PER_DAY`;
   `python3 -m src.settings --list roll`, §7), and `--update-secrets
   ROW_STORE_TOKEN=row-store-token:latest` (`--list roll-secrets`); every other
   setting the service holds is kept. With `BACKEND_URL` at its own address, the server's
   own calls reach it whichever Worker answers the API addresses. The roll also sets
   `WATCHER_RUNS` (`none` or `starter`, which turns on the server's refusal of every writing
   entry point, 409 `watcher-writes`), read from the switch record after
   `writer-switch-prepare` (`writer_switch.py --roll-runs`, printed as `roll:
   WATCHER_RUNS=<value> (the switch record)`): `none` only when `DATA_WRITER` is `tick` and the
   record is a settled tick, `starter` otherwise. So on the way back (tick declared, the record
   still a watcher) the refusal stays on until `writer-switch`'s own roll at the step `rolled`,
   after the starter is removed and the watcher's writes returned. Every Cloud Run job is given
   the value the Makefile derives from `DATA_WRITER` alone.
11. `api-routes`: `deploy.sh api-routes` reads the primary zone's Worker routes, finds
   `api-statbotics.popcornpenguins.com/*` (none is a failure naming it) and, when it names
   another Worker than the routing switch, writes the switch to it, one write. It prints
   `api-routes: api-statbotics.popcornpenguins.com/* names <Worker> (changed|unchanged)`. It
   comes after the roll, so `BACKEND_URL` is the server's own address before any route
   changes.
12. `upload-files`: `site_static.py stage`, then `site_static.py step-one`, which
   writes step one of the two-step upload into `frontend/out-step-one` (the live
   build's pages with every file under `_next/static/`: the new build's and
   every retained build's), then `wrangler deploy --assets frontend/out-step-one`
   to the Worker `statbotics-site` (§10, "The two-step upload").
13. `files-check`: `ship_check.py --new-files frontend/out` asks every file of the
   new build at the site (HEAD), in whole rounds 5 s apart, until every file
   answers 200 with its type and keeping in 3 rounds in a row, for at most 180 s;
   past the bound the ship fails here, before the new pages are uploaded.
14. `upload-pages`: `wrangler deploy --assets frontend/out` (the new pages), then
   `site_static.py shipped`, which writes the commit and the time it went live
   into the build's `builds.json` entry and keeps the build's pages for the next
   ship's step one (§10).

Both halves are built before anything in production changes: a failed build or
export changes nothing, and a missing setting or an archive without its list
stops the ship before the roll. A failed upload, or `files-check` failing,
leaves the new server with the previous build's pages until a ship succeeds;
every script those pages name is still served.
The ship then prints `ship: live in N s`, and `ship: finding: over 5 minutes to
live` when it took longer (a finding, never a failure).

Its second part runs the four checks straight after live, each even when an
earlier one failed:

- `api-worker-check`: `api_worker_check.py` asks the test address's `/v3/` until it
  answers 200 with `x-statbotics-release: <release>`, reads the primary
  account's Worker scripts list to see that the API address's route
  `api-statbotics.popcornpenguins.com/*` names `API_ADDRESSES_SERVED_BY`, and asks each
  API address's `/v3/`: with `statbotics-api-worker` until it carries the release's
  header, within the same bound; with `statbotics-proxy` once, and it must carry none (the
  server answers it). The legacy API address is judged by its answer, read through its own
  address. Any miss fails it;
- `ship-check`: `ship_check.py` against the site's address, with
  `--commit <release>`, so `/info` and a page must name the commit just shipped;
- `check-prepared`: `check_prepared.py` at the data address;
- `failure-check`: `failure_check.py --since <the ship's start>`; a failure first
  recorded before the start, or a source already late before it, is printed
  as standing and does not fail the ship. A repeat of a stored failure keeps
  its earliest `first` time while the entry is retained (while visible, and
  for 7 days after it was last seen, `RETAIN`), so a known fault, such as a
  season's health checks that already fail, stays standing when a trailing
  cycle runs between the roll and the failure check, and the ship ends
  `ship: ok`. Only a failure first seen after the ship's start (or one gone
  for over 7 days and back) fails the failure check; that blocks nothing, the
  release being already live.

The last line is `ship: ok`, or `ship: failed (<the failed steps or checks>)`
with a non-zero exit. A failed check leaves the release live and the ship
failing: fix forward, or go back one release (ship the previous release's code
again, through a pull request and `make ship`).

### The checks inside make ship

`ship: failed (…)` means the release has a problem, and `ship: ok` that it is
healthy: no verifying step fails on a passing slowness, and none passes a real
miss. Each waits, bounded, for what a healthy release takes time to show, then
judges; every failure line says what was expected, what was seen, and whether it
was a timeout or a miss, never a traceback. The bounds are command-line options of
the scripts (tests set them to fractions of a second); the defaults come from these
measurements:

- a new server instance answers its first requests 16 to 20 s late (the latency
  lines' stalls at every deploy of Tue 12-15; `/info` took 23.7 s at 22:02 PT
  with 15 requests in flight);
- the site's new build reaches the home page about a minute after the upload
  (Tue 12-15 19:22 PT: the previous release's page seconds after it, the new one a
  minute later);
- the new build's own files are not yet served everywhere when its home page is:
  Wed 12-16 08:33 PT, seconds after the home page named the release, 7 of the
  15 scripts new in that build answered 404 at the site and 8 answered 200; at
  08:37 PT all answered 200. Cloudflare documents the cause: a new version of a
  Worker takes time to reach every location, and meanwhile a request may be
  served by the previous version, whose list of files lacks the new build's
  ("Version skew" in Cloudflare's Workers documentation);
- a full `check-prepared` makes about 1,430 reads (Wed 12-16 00:10 PT: 1,429
  requests in 39 s, 37 a second with 8 at once, the slowest 3.0 s, none retried);
  seven runs in 15 minutes on Tue 12-15 17:48 to 18:00 PT, about 10,000 requests in
  all, met reads of 4 to 30 s that one at a time took 0.2 to 0.8 s.

| Step | What could fail on a healthy release | What it does | Bound, and why |
|---|---|---|---|
| `settings-check` | nothing of a passing kind: one read of the service's settings by `gcloud` | refuses the roll naming each missing setting | none |
| `proxy-secrets` | one slow or refused read of a Worker's bindings | each read tried again on a timeout or 429/5xx, 4 tries, 2, 5 and 10 s apart; a Worker without the secret, or a refusal, fails at once | 17 s of waits a read |
| `api-routes` | nothing of a passing kind: two reads and at most one write of Cloudflare's interface | every answer is checked; a refused call stops the ship before the pages are uploaded | none |
| `legacy-forward-check` | the API Worker's previous version still answering at the location asked, seconds after its upload (Cloudflare's "Version skew": at the preparatory ship of Thu 2026-12-17 the test address asked directly answered with the previous release's headers while the forwarded request met the new one); a publish between the forwarded and the direct ask of a request; the API Worker's `client-limits` line not yet readable in Sentry (written at the end of its five-minute interval, readable about a minute later) | it compares only answers of the release it is given (`--release`): a pair with an answer naming another release in `x-statbotics-release` is asked again every 5 s, for at most 180 s from the check's start, then fails naming that release; a request that differs is asked of both once more and differs only when the second asks do too; each read tried again on a timeout or 429/5xx (3 tries, 2 and 5 s apart); Sentry read every 15 s for up to 390 s until its line arrives, then 30 s more for any other client's line (written by the same interval's end) | 390 s: one five-minute interval (the line is written at its end, on the clock's five minutes), Sentry's minute of lag and 30 s for a late read; not yet measured, so the preparatory ship's lines are its evidence |
| `archive-check` | one failed read of `builds.json` in R2 | `r2_api.py` tries a call that gets no answer, a 429 or a 5xx again, 3 requests in all, 2 and 5 s apart; an absent list or a refusal still stops the ship | 7 s of waits |
| `failure-init` | one failed R2 call | the same retry of `r2_api.py` | 7 s of waits |
| `api-worker-check` | the new Worker version not yet at the location asked (Cloudflare's "Version skew"), or the test address's certificate not yet issued at the Worker's first deploy | asks the test address's `/v3/` every 5 s until it names the release, each read tried again on a timeout or 429/5xx (4 tries, 2, 5 and 10 s apart), for at most 180 s (`--release-wait`, `--poll`); reads the Worker scripts list once, with the same retries; a route naming another Worker, or none, fails at once | 180 s, the commit rule's bound; not yet measured for the API Worker, so the first ships' lines (`serves release … after N s`) are its evidence |
| `ship-check`: the commit rule | the new instance answering `/info` late (Tue 12-15 22:02 PT); the home page still the previous build (19:22 PT) | reads `/info` every 5 s, each read waiting 45 s for its answer, until it names the commit, for at most 180 s; then the home page the same way; prints how long each took | 180 s each: three times the minute the page took, and many times the 16 to 20 s stall; a read under way at the bound ends at its own 45 s |
| `files-check` | the new build's files not yet served where asked while step one's version reaches Cloudflare's locations | asks every file of the new build (HEAD, 8 at once) in whole rounds 5 s apart until every file answers 200 in 3 rounds in a row (`--steady-rounds`; any other answer starts the count again), for at most 180 s; prints the rounds, how long, and how many files answered 404 in an earlier round; past the bound fails, and the new pages are not uploaded | 180 s, the commit rule's bound (`--release-wait`, `--poll`): the roll-out took under 4 minutes on Wed 12-16; 3 rounds, because both versions answered at once on Wed 12-16 and one 200 proves only one request (below, "What `files-check` proves"); no fixed margin, since Cloudflare gives no figure beyond "up to a few seconds" |
| `ship-check`: the carried files | a file new in the build just shipped answering 404 where the previous version still serves (Wed 12-16 08:33 PT) | asks every file of every retained build once (HEAD); a 404 for a file only the build marked with the shipped commit names is asked again every 5 s until it answers, for at most 180 s, and the line `carried: N files new in build B answered 404 at first …; asked again R times over S s` says how many and how long; any other 404, and one still answering 404 at the bound, fails; the one script the hosting rule reads is asked again the same way when it is new in the build (`hosting: … answered 404 at first …`) | 180 s, the commit rule's bound (`--release-wait`, `--poll`): the same roll-out, which took under 4 minutes on Wed 12-16 |
| `ship-check`: every other read | one slow or refused read (the Worker scripts list, the cache headers, the previous build's file, the inactive team's files) | 3 tries, 2 and 5 s apart, on a timeout or 429/5xx; a 404 is an answer at once | 7 s of waits a read |
| `ship-check`: the pages | a page slower than the wait | judges each page once its content is drawn (`data-collector-start`) and it has made no new request for 1 s (`--quiet`), a wait that runs in the page for at most 6 s (`--wait`); a page not drawn by then is waited for until it is, at most 20 s from its opening (`--page-wait`) | 6 s, the fixed wait each page had before (32 pages at 6 s each were 192 s of a 288 s check, Wed 12-16); 20 s, twice the page's own 10 s bound |
| `check-prepared` | one 30 s read timing out (Tue 12-15 17:50 PT), after repeated runs had slowed Cloudflare's answers | at most 100 reads a second, 8 at once; a read that times out or answers 429/5xx is tried again, 4 tries in all, 2, 5 and 10 s apart; a 404 is a miss at its first try; a read with no answer at its last try stops the check naming the file and that it timed out | 17 s of waits and four 30 s tries a read; 8 at once (16 before) set the pace measured, 37 a second, and the 100-a-second cap holds a faster answer from becoming a burst |
| `failure-check` | the new instance answering late | 3 tries of up to 30 s, 10 s apart; an answer that is not the failure check's report is failing, named | 110 s |

What stays a failure: the commit not served after its bound, a page making a
request to the mirror's server or showing the status line, a prepared file
absent (404), answering a fault at every try or never answering, a live season's
file without its windows, and a failure recorded after the ship's start.

**A release whose pages require something new of a prepared file.** The ship
uploads the pages before any publish of the new code has run, so pages that read a
file by a rule its writer meets only from this release on (a field the writer adds,
windows on a file that had none) find the old file, and `check-prepared` fails on
it: pages then show the status line until the next publish of that season, and the
failure is real. Its miss line names the command whose publish writes the file again
(`make reprocess-curr-year`, or `make reprocess-year YEAR=<trailing season>`). Such
a change ships in two releases: first the writer (then its republish or fill), then
the pages that require it (Tue 12-15 18:44 PT, release 6a003686b990: pages that read
`team_to_events` by its windows shipped before a publish had written them).

**The ship log.** The whole output goes to a new file
`docs/superpowers/rig/deploy/ship-logs/<UTC YYYYMMDDTHHMMSSZ>-<commit 12>.log` in
the checkout that ran the ship (ignored by git). Its last line is the ship's
result; read the time to live from it.

**Ships report to Sentry.** Each step and check runs inside
`sentry_report.py run`: when one fails, Sentry's server project gets one error
titled `Deploy failed at <step> (release <commit 12>)`, with the release, the
ship log's file name and the last 50 lines, the
values of `TBA_AUTH_KEY`, `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and
`SENTRY_AUTH_TOKEN` replaced by `[removed]` (see
[What a report says](#what-a-report-says)). A report Sentry refuses, or that
fails or times out, prints `sentry: not sent: …` and changes no exit code:
Sentry being down never stops a ship.

**That is the only sanctioned deploy command.** Not `gcloud builds submit`, not
`gcloud run deploy`, not `wrangler deploy`, not `make deploy-api` because "only
the backend changed", not `make ship-site` because "only the frontend changed".
The component targets `build-api`, `deploy-api` and `ship-site` are
**guarded** and refuse to run without `ALLOW_PARTIAL=1`. `export-site` builds
the export only (it refuses a checkout that is not a clean `cph-staging`) and
uploads nothing.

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
upload, the API Worker's deploy and check, the primary proxy's upload, the build
archive and the private bucket, and the legacy account's `CLOUDFLARE_API_TOKEN` and
`CLOUDFLARE_ACCOUNT_ID` for the legacy proxy's upload and `proxy-secrets`, and
`SENTRY_AUTH_TOKEN` for `legacy-forward-check`; the ship check inside
`make ship` also needs `playwright-cli`. The ship checks the presence of every one of these
variables by name at its start, before anything is built.

The ship's export step installs the site's packages itself: it runs
`yarn install --frozen-lockfile` in `frontend/` before `yarn export`, which
installs only when `frontend/node_modules` does not match `frontend/yarn.lock`
and stops the ship (before the roll) when the lockfile is out of date. That
install uses its own cache folder, the Makefile variable `SHIP_YARN_CACHE`
(default `~/.cache/statbotics-ship-yarn`), not yarn's shared cache, which can
be corrupt on a machine shared with other work. Set it on the command line
(`make ship SHIP_YARN_CACHE=/some/folder`) to put the cache elsewhere. The
`api-worker-deps` step installs the API Worker's packages the same way, with the
same cache folder.

### The season-file ships

The season figures file `season_figures/{year}` and the team figures parts
`team_figures/{year}.part={start}` ([the season-file design](../../specs/2026-12-23-season-file-design.md);
[backend/CLAUDE.md](../../../../backend/CLAUDE.md), "Publishing to R2") reach production in
three ships, by the rule that prepared files change only by adding (the root
[CLAUDE.md](../../../../CLAUDE.md#prepared-files-change-only-by-adding)). Each is an ordinary
`make ship`; what differs is what must be true before it and what follows it. A fourth, the
matching ship (the design's Choice 3), goes out between ship 2 and ship 3.

| Ship | Contains | Must be true before |
|---|---|---|
| 1, writers | both families written by the tick, the watcher and its nightly pass; the old fields still written; the declared list (both families with `until_marker`), path grammar, live set and the ship's check with them; the fill and its marker; `pages-precondition` | `make test`; the contained day under `embedded` prints every publish equal |
| 2, pages | the event, match, Summary view and Compare reads of the new files; the head script's season figures read; `until_marker` removed from both families in the declared list | `make page-load-contained` passing; the files being there is the ship's own `pages-precondition` |
| matching (Choice 3) | the writers' event digests in live seasons' season figures files (an added field); the pages join only matching files, read a pair of two publishes again through the index read at a fresh address, and send the note `season-figures-mismatch`; the ship's check of the digests (below) | `make test`; `make page-load-contained` passing; before ship 3, since the first event file a page must check is written by ship 3's writer, which adds the digests (ship 3 at least 7 days after this ship's `shipped` line leaves no tab of ship 2's build joining without the check) |
| 3, the old fields leave | `_read_event`, `_read_team` and the render gate as under `SEASON_WIDE_FIELDS=left_out`; the setting, its guard and `matchday.env`'s line removed | 7 days from ship 2's `shipped` line with no ship of pages reading the old fields since; 7 days from the matching ship's `shipped` line; `make check-prepared` names each live season's season figures file as naming the index's digest of each of its event files, none waiting for `event_digests` |

**How the ship's check reads the two families.** Both entries of the declared list carry
`"until_marker": "state/season_figures_filled"`, the marker the fill writes in the site bucket
once every season's season figures file is there. Until the marker answers at the data
address, `check-prepared` requires no past season's season figures file (the fill writes
them, and the fill runs on ship 1's image, so they cannot exist at ship 1), and requires a
live season's season figures file and 11 team figures parts once the index names any of
them. From the marker on, it requires every season's file, and a missing one is a real
miss. Ship 2 removes `until_marker` from both entries: its pages read the files, so they
are required whatever the marker says.

**How the ship's check reads the digests** (from the matching ship). For each live season
whose season figures file it read, `check-prepared` reads the season figures file the index
names (its versioned key, so the pair is one publish's even when a publish lands between two
reads) and requires its `event_digests` to name every event file of the season the index
names, by the digest the index names it by (the end of the versioned key): a page joins an
event file only with the season figures file naming its digest. A miss names the file and up
to five events with both digests (`event 2026casj: the file names 'aaa…', the index 'bbb…'`).
A file naming no `event_digests` was written before the matching ship's writers: it is printed
as `season_figures/<year>: names no event_digests yet …` with the command whose publish writes
them (`make reprocess-curr-year`, or `make reprocess-year YEAR=<trailing season>`), not a miss,
since this release's pages join only event files without the old fields, which only those
writers write. Every publish of a live season after the matching ship writes the digests (an
event file rewritten moves its digest, so the season figures file is rewritten with it). From
the trailing close instant the check reads the trailing season's season figures file through
the index, as pages do (`isLiveYearAt`): the writers' live set drops its live copy by the same
clock rule, while the index names the season until window close retires it.
`pages-precondition` (`--only`) does not read the digests.

**Ship 1.** Before it: `make test`, and the contained whole day under `embedded`, `make
matchday-local DAY=2026-03-21 PIPELINE=watcher SEASON_WIDE_FIELDS=embedded`, printing
`season-figures: <n> publishes equal` (the values computed from the new files equal the
same publish's old fields at every publish). What its checks verify:

- `pages-precondition`, before anything changes: no marker, so nothing past is required;
  the index of the release before names no season figures file, so no live one is either.
  It passes with only the index read.
- `check-prepared`, minutes after the roll: every file it checked before, as before. A live
  season's season figures file and team figures parts exist from that season's first
  publish by ship 1's code: the current season's next cycle (`write_objs` writes both at
  every cycle) and the trailing season's next trailing cycle. Nothing at the ship starts
  one: the tick starts a cycle only when its probe sees a change at The Blue Alliance (the
  first tick after the roll probes, the process being new), so in a quiet week the check
  usually runs before either. A season the index does not yet name is printed as waiting,
  not a miss; a season the index names must have all 12 files, since one publish writes
  them all, and a missing one fails the ship. A healthy ship 1 ends `ship: ok`.

**Between ship 1 and ship 2**, in order (each a make target in this folder):

1. **Each live season published by ship 1's code.** `make reprocess-curr-year`, and, while
   the trailing window is open (until Mon 12-28 00:00 PT), `make reprocess-year
   YEAR=<trailing season>`; or wait for each season's next cycle. Then `make check-prepared`
   no longer prints a live season as waiting.
2. **The fill's dry run**, a precondition of the fill: `make fill-season-figures
   CHECK_ONLY=1` checks every past season and writes nothing; its log names each season
   whose stored `norm_epa` values the season's table does not reproduce or whose `year` row
   differs from the `year` its event files under the epoch embed, and each live
   season whose files the index does not name yet (with the command of step 1 that
   publishes it), and the job fails on either. Measured on
   production's stored tables as copied Mon 2026-12-21: 154,357 of 154,357 values
   reproduced, none failing. A season that fails is not filled: `make reprocess-year
   YEAR=<season>` advances its year epoch and writes its season figures file with every
   other file of the season (for 2025, 3,803 team-year files besides its event files and
   lists), and its pages then show the values as today's rule computes them.
3. **The fill**: `make fill-season-figures` (one season: `YEAR=<season>`). A one-off Cloud
   Run job (`statbotics-season-figures-fill`, the release's image, the job settings,
   `RELEASE_COMMIT`, one-hour limit; source `job-season-figures-fill`) writes
   `hist/{epoch}/season_figures/{year}` for each past season with matches (2002 to 2025
   without 2021, and 2026 when run after Mon 2026-12-28 00:00 PT; before then window close
   writes 2026's) under the season's current year epoch, only where absent, R2 first: a
   name no page has read, so no epoch moves and no index is written. A file already there
   passes when it shows what today's would (the same `year` and EPA quantiles, and a table
   that gives every stored `norm_epa`): since the table has been computed the same on every
   machine (Sat 2026-12-26), a stored file differs from a recomputation in the table's last
   bits until its season is recomputed (`make reprocess-year`), and that is no failure. It pauses no scheduled
   job (no pipeline lock, no index write). A run over every season (no `YEAR`) then looks in
   the index for each live season's season figures file and team figures parts and, all
   named, writes the marker `state/season_figures_filled` to the site bucket (log line
   `season-figures-fill: marker written state/season_figures_filled`). The make command
   returns when the job has ended and fails when it failed, naming each season not written
   and each live season not yet published; either way no marker is written.
4. `make check-prepared`: from the marker on it requires every season's season figures
   file and each live season's 11 team figures parts, and passes.

**Ship 2.** Before it: the contained page-load measurement passing:
`make page-load-contained EARLIER=<ship 1's commit> NEW=<ship 2's commit>` (or `NEW_OUT=<a
test export's folder>`) builds each commit's test export once into
`.git/page-load-exports/<commit>/out`, runs both builds over the page suite's fakes on the
`broadband` and `phone` profiles, 7 runs a cell, and prints each cell's verdict, the open
case (not judged) and the compatibility pass (the earlier build over the `embedded` files
draws every page as it does today). A cell passes when the new build's median is at most
the earlier build's median plus the larger of the two builds' interquartile ranges in that
cell, and the page suite shows no added stage. It needs an otherwise idle processor; a
failing cell is run again on one, and if it still fails, ship 2 waits for its cause to be
fixed. Method and traps: [the page-load measurement](../../research/2026-12-23-season-file/page-load.md).
What its checks verify: `pages-precondition`, before anything is built or changed, reads
every season's season figures file and each live season's 11 team figures parts by ship
2's declared list, which no longer carries `until_marker`: a missing one (the fill not run,
or a file gone since) ends `ship: failed (pages-precondition)` with production untouched.
Then `check-prepared` after the upload checks them again with everything else.
Record ship 2's `site_static: build … shipped` line: ship 3's date counts from it.
Ship 1 and ship 2 are two releases of different content: ship 1 carries no page code that
reads either family, and ship 2 is ship 1 plus the page readers and the removal of
`until_marker` from both entries, nothing else. A build cannot carry the readers with the
mark still on: `frontend/tests/guards.test.mjs` ("no page reads a family the declared list
still marks until_marker") fails it in the frontend suite (`make test-frontend`).

**Ship 3** ships 7 days after ship 2's `shipped` line, provided no ship since has carried
pages that read the old fields (a ship going back to such pages restarts the 7 days), and 7
days after the matching ship's `shipped` line (a tab open on ship 2's build joins without the
check until then). Ship 2 (release `bbcd0dc214ab`) shipped Thu 2026-12-24 15:27 PT
(`site_static: build z_IEKvCJY4H73pYx1Xxia shipped`; `live_at` 2026-12-24T23:27:46Z). The
matching ship (release `6e0356c3cf41`) shipped Fri 2026-12-25 20:13 PT (`site_static: build
HNw1Cx5lEt_v9L0t-Cbce shipped`, `ship: live in 454 s` from its start at 2026-12-26T04:06:17Z),
so ship 3's earliest time is Fri 2027-01-01 20:14 PT. Ship 3 and the writer switch (W2 of
[the watcher-in-production design](../../specs/2026-12-24-watcher-in-production-design.md#the-ships-in-time))
come in either order (the owner's decision of Fri 2026-12-25). Which fields a release writes is
decided by the release alone: no production process is given `SEASON_WIDE_FIELDS`, so a release
before ship 3 writes the old fields embedded in the tick and in a production watcher alike,
byte-equal, and the release of ship 3 leaves them out in both.

- **Ship 3 under the tick** is an ordinary ship; the tick leaves the old fields out of each file
  as it renders it again, the team files at its next full cycle.
- **Ship 3 under the watcher** is the ordinary hand-over (below, "Every later ship under the
  watcher"): the new release's watcher renders every file at its first cycle and writes those
  whose bytes differ, every event file and team file of the live season and the season figures
  file, whose `event_digests` follow them in the same index write, with their live copies and the
  index. As at every ship of a new release, it builds every row again under the new code
  version (about 40,000 for 2027) and sends those whose bytes differ: none, since ship 3
  changes no row. On production's index of Sun 2026-12-20 that is about 8,820 files and
  as many Class A writes (224 event files of 2027, 8,597 team files), with purges of the index,
  the season figures file's live copy and the home files. No score is pending in January, so no
  `watcher-behind` and no lateness; `handover-check` sees the new watcher ready before that
  cycle. Contained: `backend/tests/test_watcher_ship_3.py`.

Before ship 3 under the watcher a score would cost the embedded set (one qualification score of
the recorded season: 2,212 files, 2,267 writes, 60 purge addresses in 2 requests, 2,658 rows;
left out 45 files, 60 writes, 20 purge addresses, the same rows; `make season-file-volume
DAY=2026-03-21 SEASON_WIDE_FIELDS=embedded`, measured Fri 2026-12-25); the first 2027 event is on
Sat 2027-02-20, after ship 3's earliest time.

**The rehearsal runs the old fields left out from ship 1 on.** `backend/matchday/matchday.env`
sets `MATCHDAY_SEASON_WIDE_FIELDS=left_out`, which the rig gives the rehearsal pipeline, its
fill job (the reference publish) and its watcher as `SEASON_WIDE_FIELDS`, so the rehearsal
writes as production will after ship 3 (§12, "The rehearsal's watcher"). Production never
holds it: the settings guard refuses `left_out` in any process that is not a rehearsal
process, and no roll, job or production watcher's container is given it (the production
starter's settings leave it out, `watcher_deploy.container_settings`).

### The writer switch

[The watcher-in-production design](../../specs/2026-12-24-watcher-in-production-design.md)
moves the writing of production's data from the tick to the match-day watcher. `DATA_WRITER`
is `watcher` since the writer switch of Sun 2026-12-27: the production starter
`statbotics-watcher` runs production's watcher, the server refuses every write and its five
scheduler jobs are paused. Two records say where production stands:

- **`DATA_WRITER`** in [ship.env](ship.env), `tick` or `watcher`: the declared state. Every
  ship brings production to it; a ship refuses any other value before anything is built. The
  Makefile derives `WATCHER_RUNS` from it (`none` or `starter`) for every Cloud Run job, and
  the roll reads it from the switch record as well (§1, step 10: `starter` while the record
  names a watcher); under `starter` the server refuses every writing entry point (409
  `watcher-writes`).
- **The switch record** `watcher/writer_state.json` in the private bucket: the actual state
  (`writer` `tick`, `switching`, `watcher` or `returning`; the last step completed; who wrote
  the index last; the holder the API Worker was given; whether the production starter is
  deployed; `bound_at`, when the next step's bound passes). Only `writer_switch.py` writes it,
  one version per step, each over the ETag it read. Absent, it reads as a settled tick. The
  API Worker's holder, the adoption's permission, the failure check's judged sources and what
  the next ship does are all read from it, never from the starter's presence or the live
  revision.

**The steps inside `make ship`.** `writer-switch-prepare` runs directly before the roll,
`writer-switch` directly after it, and `starter-deploy` and `handover-check` follow. A ship
whose record already names the declared state, with nothing in progress, changes nothing in
them (under a watcher, `starter-deploy` deploys the new release, which is the hand-over).

From `tick` to `watcher` (W2: `DATA_WRITER=watcher` merged and shipped):

1. `writer-switch-prepare` checks that the record is a settled tick whose index the tick wrote
   last. False: `writer-switch: refused: <reason>`, the ship ends `ship: failed
   (writer-switch-prepare)` and nothing has changed. True: it prints `writer-switch: starting
   trailing_year=<year|none> season_wide_fields=<embedded|left_out>` (the trailing season
   Google's `manifest.json` still names, and whether this release's `python3 -m src.settings
   --list watcher` names `SEASON_WIDE_FIELDS`: `embedded` before season-file ship 3) and the
   record becomes `switching` at `prepared`. The switch waits neither for 2026's window close
   nor for season-file ship 3 (below, "2026's window close and the writer switch"; §1, "The
   season-file ships").
2. `roll` rolls the server with `WATCHER_RUNS=starter`. `writer-switch` then records
   `refusing`, pauses the five scheduler jobs by name (`paused`; no pause window), and waits
   until no run is open by its record and no Cloud Run execution of production runs
   (`drained`; the adoption's and the match-day rehearsal's jobs, `MATCHDAY_*_JOB` of
   `backend/matchday/matchday.env`, are not counted; an execution's job is read from its label
   `run.googleapis.com/job`, seen Fri 2026-12-25, `testdata/gcloud/cloud-run-executions.json`; a
   run left open by a failed or killed run closes at its start plus its source's `open_s`, so
   the drain always ends; one line `writer-switch: drain open=<sources|none> executions=<n>` a
   read, every 15 s, bounded by 3,615 s).
3. The adoption job `statbotics-adopt` (`python -m src.watcher.adopt`, the release's image,
   the reprocess job's settings, the source `writer-switch-jobs`, which has no `open_s`, so a
   failed adoption's open run never holds the next ship's drain) copies production's state into
   the private bucket (`adopted`); the production API Worker's `ROW_STORE_HOLDER` becomes
   `required` through Cloudflare's script settings, read back (`holder`, which also records the
   index as the watcher's: from here a watcher may write); a `resync` request is added to the
   request list and the production starter `statbotics-watcher` is deployed with the release's
   image and its secrets, its workers.dev address on, then armed: `POST /arm` there with the
   bearer token derived from the starter's name and the deploy token (`starter-arm: the grant's
   alarm set at once`), so the grant's first alarm does not wait for the Worker's cron (seen 8.0
   and 9.5 minutes after a deploy); asked 5 s apart for at most 120 s of wall time, each try's
   time-out at most 5 s, and a starter that does not answer in that time, or answers 401,
   fails the step (`starter`). At a later ship under a settled watcher an unanswered arm fails
   `starter-deploy` only when the grant's calendar is older than 150 s; over a cycling grant
   it prints `starter-arm: not answered (…); the grant cycles …` and the ship goes on.
4. The step waits until the grant's calendar names a ready watcher of this release and the
   source `watcher` has finished a cycle (bounded by 900 s from the starter's deploy: about
   190 s of it used at the observations' figures, derived), prints `writer-switch: first
   cycle files_written=<n> rows_written=<n> row_code=<v>/<g> adopted=<v>/<g>` (the cycle's
   figures and the watcher's own row code from its cycle line at Sentry; the adopted records'
   row code, the tick's, from the teams table's last-sent record in the private bucket after
   the adoption; when the two differ the first cycle builds every row again and sends those
   whose bytes differ, none when the two codes make the same bytes), records
   `first-cycle`, writes the judging starts of the watcher's group (`failure_check.py
   --judged-since watcher`), and settles the record at `watcher`.

**What to expect at the switch** (the design's "W2's gates after the observations"):

- *Before it*: Google's row store ledger owes nothing; `writer-switch-prepare` refuses the
  switch otherwise (`writer-switch: refused: Google's row store ledger owes <n> rows (…)`), the
  record unchanged. The daily sweep pays every entry, so a switch the day after a ship that
  changed `backend/src` finds it paid.
- *No writer for about 9 to 9.5 minutes* (derived) from the drain's end to the first cycle's
  writes: the adoption 350 to 367 s (seen), the holder about 5 s (derived), the request and the
  starter's deploy 18 to 23 s (seen), the arm and first alarm a few seconds (believed), the
  container's start and rebuild 131 s (seen), the first cycle's hand-over about 38 s (seen). A
  change at TBA in that time reaches the site at the first cycle.
- *The first cycle's rows*: `rows_written` near 0 on a day without play (derived). Rows are sent
  only where their bytes differ from the adopted records'; the row code (`row_code=` beside
  `adopted=`) decides only which rows are built again. Equal codes are expected (one commit,
  pinned packages, the digest version `9b9da2a5` seen in both images); were they to differ,
  every row (about 48,000 for 2026 and the teams, a few hundred for 2027) would be built again,
  about 1 to 2 minutes more in the first cycle (21.8 s for 40,293 rows on an aarch64 Linux
  machine, 3 to 5 times that in production's processes; derived), still sent only where the
  bytes differ. Were every
  row sent, about 53 s at 908 rows a second (the rehearsal's first watcher, seen, which started
  from records its setup had emptied). No alert follows either way: nothing judged under the
  watcher counts a row debt, and the API answers the same bytes throughout.
- *What can mail the owner*: Sentry's uptime monitor (two failed failure-check calls in a row,
  5 minutes apart, then the recovery) and a Sentry error (a newly failing source, a run's
  uncaught exception, a route error). During the switch the check judges `writer-switch` alone,
  late only past the record's `bound_at`, so a switch whose steps keep their bounds mails
  nothing; the adoption's job sends `run-failed` if it raises. Once the record is `watcher`, a
  newly failing source of the watcher's group mails: `starter` (`purge-failed`,
  `requests-refused`, `request-refused`, `past-refused`), `watcher` (`watcher-differs` after
  the first night's pass, `watcher-lease-lost`), `watcher-nightly` (late 26 h after its last
  pass), `past-season-run` (`past-run-ended`, as for 2026's window close when the switch comes
  first). A put-back or the way back mails only if a step outlives its bound or the return job
  or the full cycle raises; the tick resumes with the watcher's records and a ledger holding
  only what no watcher cycle proved paid, counted from the return (the return job), so no
  `row-store-owed` follows from the switch, while a failure
  that stood in a tick source's record before the switch stands again.

**2026's window close and the writer switch, in either order.** A switch after the tick's
window close (Mon 2026-12-28 00:00 PT and the first tick after it) starts from an index with
`trailing_year` null: the grant queues nothing, and `event/2026mnbt2`'s object goes with the
blob collection's next nightly run if one comes before the switch. A switch before it starts from
an index naming 2026: the watcher computes 2026 as a live season, and at 00:00 PT the grant
queues a past-season run with `close` for 2026, whose result is handed over at once and
installed (the index write that names 2026's new epoch and drops its entries, its Events order
files settled after it), equal to the tick's window close; no nightly pass starts until then,
and `event/2026mnbt2`'s object stays, unnamed, until G1. A switch whose adoption and starter
come after 00:00 PT while the tick, paused, never closed 2026 gets the close too, once: the
adoption takes the past seasons from the index it adopts, which still names 2026 as trailing,
so 2026 stays out of the past copy whatever the clock; the first ready watcher's `GET /ready`
names it, and the grant owes and queues the close (the design, "2026's window close in either
order"; `backend/tests/test_watcher_window_close.py`). The grant's line `{"request": "window
close", "year": 2026, …}` (and `"window close owed"` in the last case) says when. A way back
after the watcher's close retires 2026 in Google's index too (the return job), so the tick does
not close it again.

**The put-back.** A step that fails, or a bound that passes, puts the tick back inside the
same step: `writer-switch: put back from <writer> <step>: <reason>`, then the steps of the
way back that apply (below), each recorded, and the ship ends `ship: failed (writer-switch)` with the
tick writing production. A step whose operation completed past its bound is recorded first, so
the put-back undoes what it did (a holder made `required`, a starter deployed). From the step
`holder` on the record says the watcher wrote the index last, so a put-back from there (a
record that names no starter among them) removes the starter first (`starter-removed`), runs
the return job and the full cycle: the starter's deploy, the step after `holder`, may have
begun and run a watcher that wrote production before it failed part way, in this ship or in
one whose process died, and the record names only completed steps; a return job with nothing
to return copies nothing. A ship whose `failure-init` or `roll` fails after
`writer-switch-prepare` began the switch puts the tick back in the same ship (the step
`put-back`, §1, step 10). The next
ship starts again from the beginning with no step by hand. A ship whose process died
mid-switch leaves the record `switching`; the failure check answers 503 once `bound_at`
passes (source `writer-switch`), and the next ship's `writer-switch-prepare` puts the tick
back first, then pursues the declared state. A put-back step that itself fails leaves the
record `returning` at the last step completed; the next ship finishes it first.

**The way back** (`DATA_WRITER=tick` merged and shipped, while Google exists). The ship's
`deploy-api-worker` deploys `required` (the record is `watcher`), its roll keeps the refusal on
(`WATCHER_RUNS=starter`, read from the record), and `writer-switch` records `begun`, then:
stands the starter down, then removes it (`starter-removed`, bounded by 600 s). Deleting a
starter does not stop its containers (a watcher went on cycling 15 minutes after, the short
measurement), so the deletion is never the evidence. When the starter's grant cycles (its script
exists and its calendar is under 150 s old), a `stand-down` request on the request list makes it
give the right to no one, ask its watcher to stop (it finishes its writes and exits; one not
ended 180 s after its stop is destroyed) and stop any nightly pass or past-season run; once none
runs and no right is held its calendar says `stood_down: true`, and only after a calendar
written after the request says so does the ship delete the starter and its container
application and wait until neither is listed. When no grant can answer (no script, a container
application alone, or a script whose grant writes no calendar, as one deployed without its
secrets), nothing waits for one: the starter is deleted at once. When the stand-down is not
confirmed within 300 s, the starter is deleted all the same. In both of the last two cases the
return waits the watcher's lease (60 s) after the starter is gone: its renewals can no longer be
answered, so it holds no right by then. An unconfirmed stand-down fails the ship at the end,
`ship: failed (writer-switch)`, with the tick writing and the record a settled tick. A way back
an earlier ship left past its bound is taken up again with a bound of its own (`writer-switch:
resumed returning …`), so the next ship finishes it. Then it runs the return job
`statbotics-return` (`python -m src.watcher.return_to_tick`, source `writer-switch-jobs`;
`returned`: the records, the past seasons' record summaries, tables and epochs into Google's
storage, the row store's ledger left as the tick left it when no watcher cycle finished since
the adoption, else without the entries that cycle proved paid (the live seasons' and the
teams'; a past season's kept, its debt counted from the return), and Google's `manifest.json` only, the index pages read left as the watcher wrote it);
sets the holder `none` (`holder-none`); rolls the server with `WATCHER_RUNS=none` (`rolled`:
the refusal goes off only now, after the starter is gone, so no writing route writes while a
watcher may); runs `reprocess-curr-year`'s full cycle at the server's own address and waits
for it (`full-cycle`), the jobs still paused, so no tick publishes from Google's state of the
switch first; resumes the five jobs (`resumed`); writes the tick's judging starts and settles
at `tick`. Until the starter is gone every row send of the running
watcher is accepted.

**Every later ship under the watcher** hands the write right over: `starter-deploy` deploys
the new release; `handover-check` waits until the calendar names this release's watcher ready
with no handover open, or names no watcher (`handover-check: <release 12> ready|no
watcher|waiting behind <release 12>`). Its bound, 600 s, counts from when the calendar first
names this release's watcher; behind a handover a ship minutes before left open it first waits
for that one, bounded by a second 600 s.

**The make targets under the watcher.** `make reprocess-year YEAR=Y` (a past season), `make
reprocess-curr-year`, `make update-curr-year` and `make row-store-fill YEAR=Y` read the switch
record first: under a settled tick they run as before; under a settled watcher each adds a
request to the request list `watcher/requests.json` (a past-season run, a resync, or for a past
season's fill a rows-only past-season run) and touches nothing at Google; while a switch is in
progress they refuse. `make smoke` is told the record's writer and, under any writer but the
tick, is given no server address and makes no update call, which the server would refuse.

**Conditional writes, and their calibration.** The switch record, the request list and the
judging starts (`failures/_started.json`) are written only over the ETag read (`If-Match`) or
while absent (`If-None-Match: *`). The rig makes these writes through R2's S3 interface
(`R2_S3`, `https://<account>.r2.cloudflarestorage.com`), signed with the S3 key `r2_api.py`
derives from the Cloudflare token in memory (key id: the token's id from token verify; secret:
the SHA-256 of the token's value; the pair production's server already holds), never printed.
The ETag such a write is made over is read there too (`r2_api.get_tagged`, a signed GET):
Cloudflare's v4 GET answers a JSON object of 51 bytes or more with a weak ETag, `W/"<MD5>"`,
which the S3 interface refuses as `If-Match`: read through the v4 GET, every conditional write
over an existing switch record, request list or judging starts file is refused (seen on the
rehearsal's request list and on probes Sat 2026-12-26,
`testdata/r2/object-get-weak-etag.json`; a JSON object of 29 bytes and every
`application/octet-stream` object kept the strong ETag).
Cloudflare's v4 object interface, which the rig uses for every other read and write, ignores
both conditions (seen Thu 2026-12-24, `testdata/r2/conditional-*.json`); the S3 interface
refuses a write whose condition does not hold with 412 and writes nothing (seen Thu
2026-12-24, `testdata/r2/s3-conditional-*.json`). A conditional write that gets no answer, a
429 or a 5xx is tried again, 3 requests in all, 2 and 5 s apart; a condition that does not hold
is never tried again (the caller reads again). A request signed with a key id that is not the
account's answers 401 `Unauthorized` (seen Fri 2026-12-25, `testdata/r2/s3-get-other-key-id.json`).
`make r2-conditional-calibration` checks it
again when the writer changes or a discrepancy is seen: it puts, overwrites and deletes only
`calibration/conditional-probe.json` in the private bucket, keeps each answer, prints
`conditional-writes: honoured …` or `… NOT honoured: <case>`, and exits 1 unless honoured.

## 2. MANDATORY pre-deploy checklist

Before every deploy, create this as a todo list and work through it — do not
skip items, record the evidence:

The site's address points at the static site (`make site-route-show` prints
`statbotics.popcornpenguins.com/* -> statbotics-site`), so the upload changes
the live site at once and the ship check runs after the ship, against the
site's address.

- [ ] **On the deploy branch.** Working from `cph-staging`, change merged in and pushed.
- [ ] **All suites green.** `make test` runs the six suites of this checkout and
      prints each one's time and the total: `make test-backend` (pytest, through
      `uv run` with Python 3.11 and `httpx==0.24.1`, since starlette 0.27 needs
      httpx <0.28; set `UV_CACHE_DIR` to a fresh directory if the shared uv cache is
      corrupt), `make test-frontend` (`node --test tests/*.mjs`, `yarn tsc --noEmit`,
      `yarn lint`), `make test-deploy` (the tests of the tools in this folder),
      `make test-api-worker` (the API Worker's suite in Cloudflare's local runtime),
      `make test-watcher-starter` (the match-day watcher's starter, the same way; `make
      test-watcher` runs it with the watcher's backend tests alone) and
      `make test-pages` (the contained browser suite: it builds a test export and
      binds ports 6247 and 6248). It exits non-zero if any suite failed.
- [ ] **Frontend exports.** `cd frontend && yarn export` ends with
      `postexport: 5 shells written under …/out/_shell` (a page that does not
      export fails here, before the ship).
- [ ] **Reviewed.** Task/whole-branch review clean, or findings triaged and fixed,
      with the [review lens](../../../../CLAUDE.md#fallbacks) applied: every new
      or changed catch, default, retry, skip or second address names what is
      absent or failing, why, and where the failure stays visible (the status
      line, a failing check, the failure record or Sentry).
- [ ] **Sentry use read.** `make sentry-usage` prints the mirror's two Sentry
      projects' accepted errors this month and their sum, then any other
      project's and the whole organisation's, which is what the free plan's
      5,000 counts (the limit is shared). If the pages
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
- [ ] **Route on the static site.** `make site-route-show` prints
      `statbotics.popcornpenguins.com/* -> statbotics-site`.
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
`https://api-statbotics.popcornpenguins.com/v3/data/failures` (the API Worker passes it
through to the server since the cutover of Fri 2026-12-25) every 5 minutes,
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

### What a report says

Sentry's mail for a new issue shows the issue's title (the subject line), the
error's type and message, the project, the environment and the tags; the free
plan cannot change that mail. So every sender makes its report readable from
the mail alone, by one rule, **the report rule**:

- **The title** says in plain words what happened, to what, and the cause where
  known: `<what happened>: <the subject and the cause> (<where>)`, under 100
  characters. It names things as the failure record and the requirements do
  (sources such as `cycle-current`, files by their path, seasons, events,
  steps). Sentry titles an issue with no error by its message's first line,
  and an issue with an error `<error type>: <error value>`; such a report puts
  the title at the head of the error's value, so the mail reads, for example,
  `OSError: Update stopped: could not write manifest.json (cycle-current) — …`.
  No report carries a synthetic stack trace (Sentry would title it by the
  stack's top function); a real error keeps its own.
- **The first step**, where one is truly known, is the message's second line:
  `First step: …`.
- **The tags**, where they exist: `part` (`pages`, `server`, `pipeline`,
  `deploy`, `workflow`), `source`, `kind`, `subject` (the thing that failed),
  and per part the ones in the table. `release` is Sentry's own (the whole
  commit; Sentry shows its first 12 characters).
- **The grouping** never follows the title's words: a report with an error is
  grouped by Sentry by its stack trace and error type; a report with none
  carries a fingerprint naming the fault. A title can be reworded without
  opening new issues.

| Sender | Report | Title | Tags besides `part` | First step |
|---|---|---|---|---|
| Page collector | status line, one issue per kind of file and answer (fingerprint `["status-line", "event/…", "404"]`) | `Page could not load its data: event/… answered 404` (or `got no answer`; the kind of file: the path's first segment and "/…") | `kind` `status-line`, `subject` (the prepared file's path), `status` (HTTP status or `network`), `page` (the page's path and query string, no fragment); what the read asked for: `address` (the failed file's key at the data address, no host), `index_cycle` and `index_age` of the index it resolved through, `index_from` (`network`, `fresh-address` or `browser-copy`), `retried` (`yes` when the index was read again at a fresh address after a 404) | open the page; run `make check-prepared` |
| Page collector | error the page did not catch, or caught in place of a part | the error's type and message | `kind` `uncaught-error` or `caught-error`, `page`; for an Error kept from an `error` event, `event` `error` and the event's `file`, `line`, `column` where the browser gives them | — |
| Page collector | a value not caught that is not an Error | `Unhandled rejection with no reason`, `Unhandled rejection whose reason is not an Error (string): "…"`, `Script error from another origin: the browser hides its message and place`, `Uncaught error event with no Error: <message> (<file>:<line>)` | `kind`, `page`, `event` (`error` or `unhandledrejection`), `value_type`, and `value` or `message`, `file`, `line`, `column` where known | — |
| Page collector | a value not caught that throws when read (a getter, a Proxy's trap, a revoked Proxy) | `Uncaught value that could not be read (unhandledrejection)` (the event's kind, `unknown` when not known) | `kind`, `page`, `event`, `value_type` `unreadable` | — |
| Page collector | a report whose making or sending threw | `Report that could not be sent: uncaught-error` (the report's kind) | `kind` `unsendable`, `report_kind`, `page` | — |
| Page collector | a note, not an issue: a read that worked only through the index read again at a fresh address (a log line at level `warn`: the visitor saw the data; the first step in the attribute `first_step`) | `Page read through a stale index: event/2026laman recovered` | `kind` `stale-index-recovered`, `subject` (the prepared file's path), `page`, `index_cycle`, `index_age` and `index_from` of the stale index, `address` (the key that answered 404: the file or its team part file), `fresh_address`, `fresh_cycle` | find what served an index older than its files (`index_age`, `index_from`) |
| Page collector | a note, not an issue: a page read past a browser store that had not answered within `STORE_SILENT_MS` (2 s; the network read started after the file's head start, 20 ms to 150 ms by its kind), sent once the read has ended (a log line at level `warn`; the first step in the attribute `first_step`) | `Page read past a browser store that did not answer: team_years/2026.limit=100.metric=epa` | `kind` `store-silent`, `subject` (the prepared file's path), `page`, `waited_ms`, `outcome` (`data`: the visitor saw the data, from the network; `status-line`: the network read failed too), `read` (`page` or `intent`) | the count is of browsers a day, not page loads: a growing count is more browsers whose store stops answering; an `outcome` `status-line` has its own status-line report |
| Page collector | a note, not an issue: an event or match page met an event file and a season figures file of two publishes and read the matching pair again through the index read at a fresh address (the season-file design's Choice 3; a log line at level `warn`, sent once the pair is in hand) | `Page read a matching season figures file again: event/2026laman` | `kind` `season-figures-mismatch`, `subject` (the event file's path), `page`, `waited_ms`, `reread` (`season-figures` or `both`), `outcome` (`data`; `status-line` when even the current index named two publishes), `read` (`page` or `intent`), `mismatches` (every pair the browser met since its previous line) | none for one line: `make figures-mismatch [DAYS=7]` gives the browsers, the pairs and the wait by Pacific day; an `outcome` `status-line` is a writer defect: find why the index names a season figures file without the event file's digest |
| Server | error no route caught | `<type>: API request failed: /v3/team/254 — <text>` | `subject` (the request's path) | — |
| Pipeline | failure first recorded | `<type>: Update stopped: could not write manifest.json (cycle-current) — <text>`; with no error, e.g. `Health check failed: season 2026 (cycle-trailing)` | `source`, `kind`, `subject` | `make health-check-live` for `health-check-failed` |
| Pipeline | files that could not be built, one fault | `<type>: File not rebuilt: could not build 3000 files, team/1 among them (cycle-current) — <text>` | `source`, `kind` | — |
| Pipeline | errors past the run's limit | `Errors held back: 4 more from cycle-current not sent (SENTRY_ERRORS_PER_RUN); see the log lines` | `source` | — |
| Pipeline | the failure check finds a source newly failing | `Job late: job-icon-update has not finished for 26 h`, `Cycle late: …`, `Run not finished: …`, `Failure check failing: …`, `Failure record unreadable: failures/tick.json` | `source`, `reason`, and `kind`, `subject` of a failure | run `make failure-check` |
| Server | `make sentry-test` | `Test report from the server (release d7201830387f)` | `kind` `test` | — |
| Deploy | a failed step of `make ship` | `Deploy failed at check-prepared (release d7201830387f)` | `kind` `step-failed`, `subject` (the step), `ship_log` (the ship log's file name) | read the ship log; for `ship-check`, `check-prepared` and `failure-check`, run that target |
| Deploy | `make sentry-test` | `Test report from the deploy rig (release d7201830387f)` | `kind` `test` | — |
| Workflow | a failed GitHub workflow run | `Workflow failed: Location tables` | `kind` `workflow-failed`, `subject` (the workflow's name), `run` (the run's address), `job` | open the run |

The fingerprints are those of the first reports, where there were any:
`["status-line", <file>, <status>]` for a status line (whatever its address
or index), one per kind for a value that is not an Error
(`["uncaught", "rejection", <type>]`, `["uncaught", "script-error-other-origin"]`,
`["uncaught", "error-event", <type>]`, `["uncaught", "unreadable", <kind>]`),
`["report", "unsendable", <kind>]` (the two page notes are log lines, so they have no
fingerprint), `["ship step failed: <step>"]`, `["workflow failed: <name>"]`,
`["rig test error"]` and `["server test error"]`; a pipeline report with no
error has `["pipeline", <source>, <kind>, <subject>]`, the alert
`["failure-check", <source>, <reason>]`, and the held-back count
`["pipeline", <source>, "held-back"]`. The proxy Worker's exceptions reach
Sentry through Cloudflare's own export of its logs (F13.8), whose titles no
code of the mirror forms.

Log lines follow the same tags (`part`, `source`, `kind`, `subject`). A standing
failure's or a note's log line reads `<source>: <kind> <subject>`; a
leading indicator's note has its line titled by the report rule, e.g.
`Run slow: it used 15% of its time limit or more (tick)`; the API latency lines (tag `part`
`server`, attribute `event` `slow`, `summary`, `stall-start` or `stall-end`) read `Slow API
answer: …`, `API latency: …`, `Server stalled: …` and `Server stall ended: …`; the two test log lines
read `Test log line from the server (release …)` and `Test log line from the
deploy rig (release …)`, each followed by `make sentry-test`'s mark.

**The Sentry targets.** `make sentry-test` sends one test error and one test log line from
the server (a one-off job) and from the rig, each ending in the mark `SENTRY_TEST_MARK`
(default `st-<UTC time>`), then reads both log lines back by it and fails when either has
not arrived; a line is readable about a minute after it was accepted, and then archives the
test reports for good (environment `test`). The organisation holds other projects than the
mirror's (penguinslicer since Wed 12-16): every Sentry target but `sentry-usage` reads and
changes only the mirror's two projects (`SENTRY_PROJECT_SERVER`, `SENTRY_PROJECT_PAGES` in
[ship.env](ship.env)). `make sentry-open` lists every unresolved issue
of both projects (count, first and last seen, release, title), after archiving test reports
and resolving alerts of the failure check whose source it no longer names; each issue it
lists is something wrong now, fixed or resolved with a reason
([the issue hygiene design](../../specs/2026-12-16-sentry-issue-hygiene-design.md)). An
issue whose cause was outside the mirror and is over (The Blue Alliance not answering a
read within its time-out, say) is resolved by a person in Sentry's own interface with a
comment saying whose the fault was and how that was shown; the rig has no command that
resolves or comments on an issue. A
step of `make ship` that passes resolves its own `Deploy failed at <step>` issue. `make
sentry-recent MIN=…` lists the issues seen lately, `make sentry-recent-logs MIN=…` the log
lines, and `make proxy-logs-export` turns on, or corrects, the export of the proxy Worker's exceptions
to the server project, changing nothing else of the Worker (it needs the Cloudflare token
with Workers Observability and Workers Scripts write). Only exceptions are exported: the
Worker's invocation logs (a line per request) are off and its sampling rates are 1, so an
API request that does not throw sends nothing. An upload of the Worker's script resets the
export, so `deploy.sh` (`dns-pp`, `proxy`) runs `proxy_logs.py` after each upload.

**Run lines.** Every pipeline run sends Sentry a log line at its start and at its finish,
ticks included, and a run skipped because the pipeline lock was held sends one; the finish
line carries the outcome, the time against the run's limit and what the run did
([the run lines design](../../specs/2026-12-15-pipeline-run-lines-design.md)). About 590
lines and 0.5 MB a day, 0.3% of the free plan's 5 GB of log lines a month; one process sends
at most 3,000 start, finish and skip lines and `RUN_PROGRESS_LINES_PER_DAY` (1,500) progress
lines a day, so progress lines never take a finish line's place. `make runs` prints the last day's (`HOURS=` for another span) as a table
per source, counting every finish line of the span (up to 3,000 a source; past that the
count shows `+` and a line under the table says the older lines were not read), then, for
each source with runs whose row store publish step planned, one line of that step's
figures: the runs, `row_store_plan_s` (median and largest), the largest `row_store_send_s`
and `row_store_digested`, how many noted `row-store-behind`, and how many recorded
`row-store-owed` by its bound (15 min, 26 h); `make sentry-recent-logs` shows them line by line. A run that crosses a leading
indicator's threshold (slow against its limit, memory near the container's limit, store
retries, a blob collection backlog) records a note of that kind, a log line sent once while it
stands.

**API latency lines.** The server sends Sentry a log line for every request slower than
`API_SLOW_S` (`Slow API answer: GET /v3/matches took 18.4 s while cycle-current was running (23 in
flight)`), a summary line per route family and run state every `API_SUMMARY_S` with a histogram
whose buckets sum across lines and instances, and a `stall-start` line with the request thread's
stack when the event loop has not run for `API_STALL_S` with requests in flight, then
`stall-end` ([the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md)).
About 1.8 MB a day, 1.1% of the 5 GB a month; at every ceiling at once about 13 MB a day per
instance. **What the durations are**: the server's own, from when its HTTP protocol first saw
the request to the answer's last byte, so the wait in the event loop's queue is in them. While
the loop is held a request waits unread, and the process cannot see how long; a request read
right after a stall counts the whole stall as its wait (`waited_s`, `timed_from: stall`), an
upper bound, and the summary line of that interval says the loop stalled and how many requests
were read after it. Left out: time before the request reached the process (Cloud Run's front
end, the network) and requests never answered. **Cloud Run's request log remains the measure of
what the client saw.** An interval whose public API 90th percentile is
over 5 s (with at least 10 requests) records the note `api-slow` against the source `api`
(`API slow: 90% of requests took over 5 s in five minutes (api)`), a log line sent once while it
stands, never mail. `make api-latency` prints, from Sentry, per route family and for the public
API together the requests, median, 90th and 99th percentile, maximum, 5xx and 429 shares and the
requests read after a stall, split by whether a pipeline run was open, then the period's stalled
time, the slowest requests, the stalls with the top of their stacks, and the intervals no
instance reported (`HOURS=`, default 24; `DAYS=7` for a week). Its query form is believed until
its first run against the real Sentry.

## 3. Data rebuild flows

Deploying code does **not** re-ingest data. Choose the smallest rebuild:

| Situation | Command | Why |
|---|---|---|
| New/changed **current-year** events (e.g. offseason events on TBA) | `make reprocess-curr-year` | Full current-year recompute, fresh TBA fetch (no etag gating). ~4–6 min. |
| One **past** year changed (e.g. re-ingest 2025 with offseason support) | `make reprocess-year YEAR=2025` | Cloud Run job running `reprocess_year()`: `process_year(partial=False)` + Parquet + `publish_past_year` + chained current-year re-render. Any changed page moves the year to a new **year epoch**, so the pages update with no `HIST_EPOCH` bump. Targeted; avoids a full rebuild. |
| The **trailing year** (`CURR_YEAR − 1`) while the trailing window is open (until Dec 28 00:00 PT) | Nothing — the gate runs trailing cycles and window close | The five-minute tick refreshes it like the current year ([DATA-REFRESH.md §3](../DATA-REFRESH.md#c-the-trailing-year--trailing-cycles)). `make reprocess-year` of it runs a full trailing cycle instead of the past-year path. `make verify-trailing YEAR= EVENT=` checks one event's file at the data address against the API. |
| Past seasons' **record files** absent (once, after the deploy that first writes them) | `make fill-records YEAR=2019`, then `make fill-records YEAR=all` | Cloud Run job writing the record files from the stored Parquet, recomputing nothing ("Filling the record files" below). |
| Past seasons' **Events order files** absent (once, after the deploy that first writes them) | `make fill-events-order YEAR=2019`, then `make fill-events-order YEAR=all` | Cloud Run job writing `team_to_events/<season>` and `event_places/<season>` from the stored Parquet, recomputing nothing ("Filling the Events order files" below). |
| Past seasons' **season figures files** absent (once, after the deploy that first writes them) | `make fill-season-figures CHECK_ONLY=1`, then `make fill-season-figures` | Cloud Run job checking each past season's stored values against its table, then writing `hist/{epoch}/season_figures/<season>` where absent, recomputing nothing, and, every live season's files named by the index, the marker `state/season_figures_filled` from which the ship's check requires every season's file (§1, "The season-file ships"). |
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

**Filling the record files.** `make fill-records YEAR=<season>` runs a one-off Cloud Run
job (`statbotics-fill-records-<season>`, the same image, settings, `RELEASE_COMMIT` and
one-hour limit as a reprocess job) that writes one past season's five record files
(`records/<season>/{holders,matches,teams,teams_full,regions}`) and its summary
(`state/records/<season>`) from the tables already stored as Parquet, recomputing nothing.
`make fill-records YEAR=all` does the same for every season but the current one, then
writes the marker `state/records_all_time_started` and the All time pair
(`records/all/{teams,teams_full}`), which every later publish keeps. Run it once after the
deploy that first writes record files: wait until the current season has published once
since that deploy (its own cycles write its record files and the summary the All time pair
needs), run one season, then `YEAR=all`. Do not run it while events are being played:
the trailing season's cycles then write its record files from newer data than the stored
tables the fill reads. It pauses no scheduled job: it takes no pipeline lock and writes
neither index nor any year epoch, only fixed-address files and its own state objects. It
runs in its own container, so the API is not slowed while it runs. The make command
returns when the job has ended and fails when the job failed; the job's log ends with
`FILL_RECORDS_<YEAR>_COMPLETE`, after, for `YEAR=all`, a line `RECORDS <season> filled`
per season and `RECORDS all/teams filled`. It runs as the source `job-reprocess`: `make runs`
shows its finish line, and a file it could not build is recorded `render-failed` with its
path and keeps its last copy (`make sentry-recent`).

**Filling the Events order files.** `make fill-events-order YEAR=<season>` runs a one-off
Cloud Run job (`statbotics-fill-events-order-<season>`, the same image, settings,
`RELEASE_COMMIT` and one-hour limit as the record fill) that writes one past season's
Events order files, `team_to_events/<season>` and, from 2012, `event_places/<season>`,
from the season's year, events and team events tables already stored as Parquet,
recomputing nothing. `make fill-events-order YEAR=all` does the same for every season but
the current one. Run it once after the deploy that first writes these files and before
the deploy whose declared list requires them (`make check-prepared`, inside `make ship`,
fails on a past season without them): one season, then `YEAR=all`. Do not run it while
the trailing season's events are being played, for the same reason as the record fill. It
pauses no scheduled job: it takes no pipeline lock and writes neither index nor any year
epoch, only fixed-address files. The make command returns when the job has ended and fails
when the job failed; the job's log has a line `EVENTS ORDER <season> filled` per season and
ends with `FILL_EVENTS_ORDER_<YEAR>_COMPLETE`. It runs as the source `job-reprocess`, and a
file it could not build (a season from 2012 without its location table) is recorded
`render-failed` with its path.

### The row store

The API Worker of
[the server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md) answers
from the row store (§6) at the test address `api-test-statbotics.popcornpenguins.com`, and
at both API addresses while the routing switch names it, as it does since the cutover of
Fri 2026-12-25 ("The routing switch", below).

**The publish step.** After each publish's snapshot (the partial current-season cycle,
`publish_curr_year`, the trailing publish, a past season's recompute and the teams
refresh), the pipeline sends the season's rows whose hash changed since its last-sent
record to the row store, in batches of `ROW_STORE_BATCH_ROWS` (500) rows with a pause of
`ROW_STORE_PAUSE_S` (0.05 s) between them, commits, and checks the row store against the
pipeline tables. The step always sends (its switch was removed at phase 3's step 0).
The send holds the server's process for at most `ROW_STORE_SEND_BUDGET_S` a send (the
**send budget**) and never makes a run happen again: a refusal, or a row store that does not
answer, records the failure `row-store-failed`. What a publish planned and did not
bring to the row store (a publish the budget stopped, a refused send) is written to the
ledger of what is owed (`state/row_store/main/owed.json`), paid by the next publish of
the season and by the daily sweep, which pays every season the ledger holds with no
budget, once the row store has answered one read within the budget; the first payment that
fails ends the paying for that run, so a row store that is down costs the sweep one read's
budget, not every entry's tries. A publish the budget stopped records the note `row-store-behind`, its log line
`ROW STORE {year} behind: … {n} rows owed, {c} of them changed` (the run line's
`row_store_owed` and `row_store_owed_age_s` give the ledger's rows and the time since the
entry that has owed longest last owed nothing; it keeps growing while rows stay owed, however
recently each was owed, so it is not the age of the oldest row owed). A publish whose budget was spent before it opened (the records' reads and
the season's digests, the run figure `row_store_plan_s`) records the same note, not
`row-store-failed`: the row store was not asked. Every five-minute tick also pays the rows
whose inputs changed that the live seasons (the current season, and the trailing season
while its window is open) and the teams table owe, within the same budget (its read of the
tables included, the tick's figure `row_store_owed_read_s`), under the pipeline lock it
holds; rows owed only for a release are paid by the season's next publishes and the sweep,
never by a tick. A tick that finds the lock held pays nothing, a tick that scheduled a
cycle pays after it, and a tick in a daily job's minute pays nothing. Every payment runs
inside an open request: an idle tick's and a tick's that scheduled nothing inside the tick's
own, and a tick's that scheduled a cycle inside a request of its own,
`GET /v3/data/pay_owed`, the server's own call that the tick sends as its last background
task once its cycles' calls have answered, and that answers when the payment has ended.
Cloud Run gives the service a processor only while a request is open (the processor is
throttled between requests, the service's default): work run after an answer, as a route's
background task, starves. The match-day rehearsal showed it on Tue 2026-12-22, when the
payment still ran inside the tick's background task: its read of the tables, 2 to 9 s
with a processor, took 31 minutes (14:03 to 14:35 PT) and again 28 minutes (16:29 to 16:57
PT), the service's processor use at most 1% throughout, while it held the pipeline lock and
seven and six ticks skipped. A route's background task therefore only sends one of the
server's own calls, whose work runs inside that call's request
(`backend/tests/test_row_store_owed.py`, "a route's background tasks are only the server's
own calls"). A debt has two
bounds, each its own failure `row-store-owed` at every publish, tick and sweep while it
stands: 15 minutes (three ticks) for a live season's or the teams table's rows whose
inputs changed (subject `row_store/{year}/changed`), and 26 h, which the sweep has had its
day to pay, for any debt (subject `row_store/{year}`; a past season's, or rows built again
only because a release changed the code, which answer a client the same). The title names
the bound.
A client of the API meanwhile gets the rows last sent. A release builds every row again,
the rows whose inputs changed first, so the note is expected for a publish or two after a
ship, and a `row-store-owed` is not. A check that finds a table different, or a row the publish did
not build different when built for the check's sample, records `row-store-differs`,
repaired by the fill once its cause is found; the fill's own check compares every row. ship.env's batch and pause are given to the fill job and are the
replay's first settings; the service runs with the defaults of `backend/src/settings.py`,
the same values.

**The send budget.** Each send has its own budget: a publish, and a tick's payment of owed
rows (all its payments together). It follows the routing switch: every roll, and every
job the rig makes, gets `ROW_STORE_SEND_BUDGET_S` from ship.env's
`ROW_STORE_SEND_BUDGET_S_PROXY` (15 s) while `API_ADDRESSES_SERVED_BY` is
`statbotics-proxy`, and from `ROW_STORE_SEND_BUDGET_S_API_WORKER` (30 s) while it is
`statbotics-api-worker`, so the cutover ship carries the longer budget and turning the
switch back carries the shorter. The server reads only the setting, never the switch, so
the match-day rehearsal's pipeline, which answers no API client and is not built yet, is to
be given `ROW_STORE_SEND_BUDGET_S` at the API Worker's figure by its own settings, with no
special case in the code. The setting has no
default in production: a server without it, or with a value that is not a number of seconds
above 0, does not start (`malformed setting: ROW_STORE_SEND_BUDGET_S` or `missing setting:
…` from the image's settings check), and a ship whose switch names no budget stops before
anything changes. Why it bounds what it bounds: the send runs after the snapshot, so a slow
row store never delays the publish's own prepared files, only the next cycle, which waits
for the pipeline lock. How long that can be, from the code: a publish ends within its
budget (every call, the commit's included, is cut to what is left). A tick's payment ends
within its budget too, except that a season's read of the tables, once begun, and the
digests that follow it cannot be cut short: they can end past the budget by their own
length, measured at 3 to 9 s for the read and 1.5 to 3 s for the digests (about 12 s at
most). Those lengths hold because the payment runs inside an open request, with the
processor (above, "The row store"); after an answer the same read took 31 minutes. The reads and writes of the last-sent records and the ledger are bounded by the
storage client's own time-outs, not by the budget. A tick of the match season runs two
sends, its cycle's publish and its payment, so the next cycle waits on a slow row store for
at most two budgets and one read and its digests: about 42 s (15 + 15 + 12) while the
server answers API clients (whose 2 vCPUs the send shares), about 72 s (30 + 30 + 12) once
the API Worker does. While the trailing season's window is open (to Dec 28) its publish
adds one budget more: about 57 s and 102 s.

**The stop rule.** A publish builds and sends no more once what is left of its budget is
less than building the next rows (at the slowest build so far) and two calls, a batch and
the commit, each at the slowest call of this budget so far (`send.CLOSING_CALLS`). Nothing
is kept from one budget to the next, so a slow spell is forgotten at the next send. Before
the first build of a send is timed it is kept back at the slowest measured rate, 3 ms a row
(`send.UNTIMED_BUILD_S_PER_ROW`, 1.5 s for a batch of 500), so a build never ends past the
budget and leaves the commit refused. The
check's calls are not kept back while sending: after a complete send the check starts only
while its calls, one a table, fit at this budget's slowest call (`send.check_fits`), and
otherwise it is skipped with the note `row-store-behind` ("left no time for the check";
nothing counted as checked, nothing owed). A publish always opens while any of its budget
is left.

How often the check runs: on the modelled busy day below, 63 of the 99 complete sends skip
it at 15 s (up to 8 in a row), and 2 of 169 at 30 s. So at 15 s through a busy match day
the check that the row store equals the tables runs on about a third of the complete sends,
and the note `row-store-behind` stands much of the day. What still checks: any later
complete send with time left (quiet ticks, and nearly every send at 30 s); the daily sweep's
payments, which have no budget, so their check always runs for every entry they pay; and
the fill, whose check compares every row. A day with nothing owed at the sweep gets no
sweep check of the live season; a difference is then found by the next send whose check
fits, the sample (`check_sample`) included.

A tick's payment begins a later
entry's read only while more is left than this tick's slowest read of the same kind (a
season's tables, or the teams table); the first read of a tick always starts. On a
synthetic day shaped on Sat 2026-03-21 (its median, 90th percentile and peak tick sizes,
in a shuffled order) at the central measured rates
(`backend/tests/test_row_store_send_budget.py`), 15 s a send owes up to 2,743 rows and
sends a score up to seven ticks late; 30 s owes none. The slowest measured rates are not
in that test.

**Filling the row store.** `make row-store-fill` runs the Cloud Run job
`statbotics-row-store-fill` (the service's image, 2 CPU, 8 GiB, one hour, the settings of
a reprocess job, `RELEASE_COMMIT` and the batch and pause): for every season the
pipeline's index names, it asks the row store what it holds, sends the difference with no
budget, rewrites the last-sent record and checks, printing one line per table and season,
`row-store-fill {year} {table} upserts=… deletes=… count=… equal=yes|no`. `YEAR=<season>`
fills one season, `STORE=replay` the replay row store, and `CHECK_ONLY=1` sends nothing and
prints the same lines from the check. Like `make reprocess-year` it pauses the five
scheduled jobs and writes a one-hour pause window (marked `by: pause-cron`) for its
length, so no publish of the service meets the fill's, and on every exit, failure
included, resumes them and deletes the window. It runs as the source
`job-row-store-fill`.

**Replaying a slice of a match day.** `make replay-match-day DAY=<YYYY-MM-DD>
PUBLISHES=<N>` runs the Cloud Run job `statbotics-replay` (the same image, settings and
size, at most six hours), which replays the start of that day of its season into the
replay row store: a publish 0 that brings the replay row store to the day's start, then
one publish per minute of match time for the day's first `N` minutes. `PUBLISHES` is
required, so no run replays a whole day by accident. Before it writes, the job prints
`replay {day} projected publishes=… minutes={n}/{day's minutes} upserts=… deletes=…`,
what the slice will send (worked out by rating and building each publish once more, so
the job's computing doubles); then one line a publish. `BATCH_ROWS=` and `PAUSE_S=`
replace ship.env's batch and pause. `make replay-match-day DAY=list SEASON=<season>`
prints the season's match days with their scored matches and week. It writes nothing but
the replay row store and its source's failure record, so it pauses nothing. It runs as
the source `job-replay`. The first day of week 1 is refused, naming why: its start holds
no scored week 1 match, from which the season's score average and spread are made, so the
season cannot be rated as at that start.

- **Why slices.** The replay's question is how reads behave while publishes write, which
  a slice of a day answers. A whole day is long and dear: 2026-03-07, the busiest day of
  week 1 (1,167 matches in 551 minutes), changes the whole season's 40,000 rows at every
  publish (about 170,000 rows written), so it would take about 18 hours and write about
  94 million rows, about $94 at $1 a million. 2026-03-21, the busiest day of weeks 2 to 8
  (1,572 matches in 571 minutes), changes 2,300 to 4,500 rows a publish and would still
  take about six hours, rating the season again at every publish being most of it.
- **The replay overstates production's volume.** At the day's start the replay holds every
  later match of the season, unplayed, and each one's prediction moves with its teams'
  ratings. Production then held only the schedules TBA had posted, and the tables do not
  say when a schedule was first posted, so the replay cannot leave out exactly the matches
  production did not hold. Measured on the 2026 tables: of the 39,916 rows the first
  publish of 2026-03-07 changes, 23,747 are such unplayed matches; on 2026-03-21, 335 of
  4,472 and 497 of 2,289.
- **What was measured** (Thu 2026-12-17, the cancelled run of 2026-03-07: 34 publishes
  after publish 0, about 37,000 to 40,000 rows each, 65 to 92 s each): 2,854 probe lines;
  the lookup's 50th percentile 256 ms, 90th 471 ms, 99th 838 ms, longest 3,575 ms; the
  bulk page's 99th 1,030 ms; 80 probes failed (7 of the page, 73 of both), nearly all at
  07:00 and 07:01 PT, during publish 0 before a probe year was committed. The verdict
  read from the lookup's 99th percentile is "paced batches hold" (at or under 1,000 ms),
  The 99th percentile is close to the line, under a volume above production's own in
  week 1. The slice of 2026-03-21, the same day: 61 publishes, 138 matches, 162,046 upserts
  (about 1,174 a match, against the design's 1,140), 680,755 rows written, 9.3 s a publish
  on average (22.5 s the longest); 538 probe lines, none failed; the lookup's 50th
  percentile 222 ms, 90th 532 ms, 99th 739 ms, longest 1,074 ms; the bulk page's 50th
  362 ms, 90th 668 ms, 99th 935 ms, longest 1,501 ms; the verdict "paced batches hold".
  With both of the design's match days done, two row stores taking turns are not built.
- **The replay's timing ended with these two slices.** Phase 3's step 0 removed the
  publish probe and the idle probe, the only readers of the replay row store, and their
  reader. The replay job still runs and writes its one line a publish (its
  upserts, rows written and send time), but no read of the replay row store is timed any
  more: a new question about reads during publishes needs its own probe, designed then.

**Comparing the answers.** `make compare-live` sends both request sets
(`backend/tests/data/api_fixture/requests_real.txt` and `requests_edge.txt`; `REQUESTS=`
with absolute paths for others) to the server's own `run.app` address and to the test
address, one request at a time, and ends `compare-live: N requests, E equal, T equal under
ties, D differ`, failing when `D` is not 0. It judges rows of equal sort value by the
values the test address's `GET /_compare/sort-values` gives (read only, at most 100 rows a
request; the server's answers do not show every sort value), and for a page of a list
whose order the server leaves to its plan (`/v3/matches` with a district, `/v3/team_events`
with `norcal` or `socal`, no `metric`) it reads both whole lists page by page and judges the
page by them. `HEADERS=1` also prints the response headers that differ for the first
request of each route family.

**The server's list order.** Every list read of the server is ordered, so the server and
the API Worker give the same rows in the same order for every filter and page, with one
season or several: with no `metric` by the row store's `ord` (the season, then the row's
key as text), with one by the metric and its ties by `ord`, and the filtered Upcoming
answer by its metric, the season's place in `upcoming_seasons`, then the key
(`backend/src/db_duckdb/schema.py`, `ORDER_KEYS`; `backend/tests/test_list_order.py`, on
several threads). Before that, a list read through a join (`/v3/team_events` with `norcal`
or `socal`, `/v3/matches` with a district) and the ties of a sort came in an order that
changed with DuckDB's threads: on the API fixture the NorCal team events came 2027 first in
77 of 200 runs on four threads; in production on Fri 2026-12-25 the server gave 2027 first
on every read and New England's matches with 2014 and 2015 interleaved. The
comparisons above still allow ties and judge the two join lists by whole lists; with the
server ordered neither allowance is met.

**The edge check.** `make edge-copy-check` writes `test/edge-copy-check.bin` in the site
bucket with `cache-control: public, s-maxage=86400, max-age=60`, reads it at the data
address until the edge answers from its copy, rewrites it and reads the old bytes again,
purges the file's address and prints the time to the new bytes, then deletes the file,
also after a failure. It needs the deploy token's permission to purge the zone's cache
(the design's "What you need to do", item 2); a refused purge fails naming it.

**The API Worker's reports.** `make api-worker-sentry-test` asks the API Worker at the test
address for one `sentry-test` log line and one test error (the row store's token read
from Google's secret store and sent in a header), then reads the line back from Sentry.

### The copy and the limits

Phase 2 of [the server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md)
holds the API Worker to the server's answers on real requests, with nothing a client sees
changed.

**The copy.** Both accounts' proxy Workers (`statbotics-proxy`, in front of
`api-statbotics.popcornpenguins.com` and `api-statbotics.iterativerefinement.com`) answer
every request from the server exactly as before. When `COPY_REQUESTS` is `1`, each `GET`
outside `/v3/data/` and other than `/v3/site/update_curr_year` (the pipeline's own calls) is
then copied in the background to the test address, with the copy token, the client's
address and user agent, the address asked, and the server's status, SHA-256 and time. The
proxy passes the answer to the client chunk by chunk, each chunk written to the client first
and hashed after, and reads the server no faster than the client reads, so it never holds an
answer whole; an answer with `Content-Length` keeps it (a fixed-length stream), so a client
gets the same status, headers and bytes with copying on as off (`test-http/`, over HTTP).
The copy is sent once the client has read the whole answer; a client that stops reading
first leaves no copy and nothing reported, and a hash that fails leaves the client's answer
whole and abandons the copy with an exception. With `COPY_REQUESTS=0` a proxy returns the
server's answer object itself, as before the copy existed. The copy cannot delay or change the client's answer; a copy that fails is an exception of the
proxy, which each account's log export sends to Sentry.

**The legacy account's plan.** The legacy account is on the Workers Paid plan (Thu
2026-12-17), as the primary account is, so its proxy has the Paid plan's CPU time and
subrequests a request and no daily request limit: hashing a 6 MiB bulk page, measured at
2.3 ms of CPU on an aarch64 Linux machine, and a copied request's two subrequests (the
server and the copy) are far inside them. The legacy token cannot read the account's
subscriptions (`GET /accounts/{account}/subscriptions` answered 403 on Thu 2026-12-17); a
token with Billing Read on that account reads the plan.

The API Worker answers the copy
as any request and compares its answer with the server's: a different SHA-256 is fetched
again from the server's own address (`SERVER_ORIGIN`) and judged as the live comparison
judges (a metric list by the row store's sort values): equal under ties, or written as one
`copy-difference` log line. A differing page of a list whose order the server leaves to its
plan is counted `order_undefined` and not judged (only `make compare-live` reads the whole
lists). The server is asked again at most 4 at a time and 100 times an interval per
isolate; a copy past either is counted `not_compared`. Each isolate writes a `copy-summary`
line per interval, when a later copy reaches it, so the totals are a lower bound.
`make copy-differences [HOURS=24]` prints the differences grouped by route family and the
first differing JSON pointer. Every ship uploads both proxies (§1, `upload-proxies`) with
`COPY_REQUESTS` of [ship.env](ship.env) written into their scripts, so `COPY_REQUESTS=0`
and one ship switch the copying off.

**The copy token.** `COPY_TOKEN` is the secret the two proxies and the API Worker share; a
request carrying a wrong one is refused 401, and one carrying none is an ordinary request
identified by its own address. It is in no operator's environment. `make copy-token` makes it
once in Google's secret store as `copy-token` (the step `deploy.sh copy-secret`; no account
of Google's is granted it), reads Google's latest version into its own process and gives it
to `wrangler secret put COPY_TOKEN` through standard input for the API Worker and the primary
account's proxy (with the primary account's variables) and for the legacy account's proxy
(with the legacy account's own); each of the three must exist, or nothing is put. It prints
`copy-token: <created|exists|rotated>, set in statbotics-api-worker, statbotics-proxy, legacy
statbotics-proxy`, is safe to run any number of times, and makes a new value only with
`ROTATE=1`; a Worker's secret takes effect at once, so no ship need follow. Every proxy
upload asks Cloudflare to keep the Worker's secrets (`keep_bindings`), and the secret
survives it: after the ship of Thu 2026-12-17 06:28 PT both proxies held `COPY_TOKEN`
(§9, "The copy token").

**The limits.** The API Worker identifies a client by its address and user agent (a copy's
from the copy's headers, any other request's from its own), named by a client id keyed from
the Worker's row store token, so a line cannot be turned back into an address, and gives
each client with requests in flight a `ClientQueue` object: at most 4 requests in flight, a
queue of up to 30 s, and 600 requests a minute at one location. They act (`LIMITS_ACT=1` in
ship.env, passed as `--var` by every ship; the owner's word, Mon 2026-12-21): every public
request first waits for its client's queue object; a fifth request in flight waits its turn
and is answered 429 after 30 s; past 600 in a minute at one location it is answered 429
with `Retry-After`. A fault in the limits (the queue object throws or cannot be reached,
a request waiting in an object an upload restarts among them) is a 500 and a Sentry issue,
never an answer without the limits. A request leaves its queue after its answer is made;
a leave that fails (its ticket then holds a slot until dropped after 10 minutes,
`tickets_dropped`) is one Sentry error per cause a day ("The limits failed, the answer
unchanged") and `observe_failed`, under 1 as under 0. Each client writes one `client-limits` line per five
minutes, with its requests, its most in flight, its most in a minute (the queue's own
count, every location's), how many waited and for how long, how many were refused, its
`limits_state` (the first that holds: `refused`, a 429; `queued`, a request waited;
`close`, 4 in flight or 480 or more in a minute; `clear`), its latency (with the bulk pages'
apart, `lat_bulk_*`, and its answered requests by size) and no address. These are Sentry
log lines, never issues. With `LIMITS_ACT=0` they only log: a request enters its client's
queue beside its answer, so no answer waits on the queue, and a failure inside the limits
is one Sentry error per cause a day ("The limits failed, the answer unchanged"). While the
routing switch names `statbotics-proxy` the limits see the proxies' copies, each sent after
its client has the server's whole answer, so `max_in_flight` and the waits understate a
client's own requests in flight; the figures are the client's own once the API Worker
answers it directly. A failure inside the copy comparison leaves the answer as it would be
without it ("The copy comparison failed, the answer unchanged", and `observe_failed` on the
API Worker's summary lines). `make limits-table [HOURS=24]` prints the clients by how near
each came to a limit; then the limits' impact by Pacific day (clients and requests in each
state, the waits, the 429s, the tickets dropped) and each client queued or refused; then
the latency of other clients in the five-minute intervals in which a client had more than
4 in flight, against every other interval, and per burst the bursting client's own 99th
percentile per size against 2 s and 5 s and the waves (its slow lines behind other reads of
the row store's run, `run_reads_before`, and the rows read ahead of them,
`run_rows_before`); then the public requests the summary lines counted against those the
`client-limits` lines counted, the difference being what ended isolates lost, so the
summary lines are a lower bound. The rig's and the synthetic test's clients are left out
of every part but the bursting clients. `make slow-requests [HOURS=24]` groups every slow
line (1 s or more) of a real client, the synthetic test's, the test address's and the rig's
left out, by cause: queued by the limits (`queue_wait_ms`, the wait for a turn, 500 or
more), reaching the client's queue object (`queue_ms` less `queue_wait_ms` 500 or more: the
call's journey to the object and back, the object's start and its write's confirmation, which
the slow line's `queue_object_ms`, `queue_reach_ms`, `queue_age_ms`, `queue_first`,
`queue_ready_ms` and `queue_sync_ms` tell apart), queue time not told apart (`queue_ms` 500
or more on a line written before `queue_wait_ms`), waited for the publish
number (`in_force_ms` 500 or more), a sort of a whole table (`walk` `rid`, `ord` or
`sorted:*`), a deep offset (`passes` over 1), a first answer after a quiet spell (`first`),
other; with each cause's count, those over their line (2 s, 5 s for a bulk page) and the
worst, then per Pacific day. `make cutover-report` judges the API Worker's latency after
the cutover per size from the `client-limits` lines, the complete record; its blocks per
family from the summary lines are labelled a lower bound.

**A measured burst.** `make burst-measure [BULK=8] [LOOKUPS=21] [CACHED=4] [CACHED_AT=5500]
[SORTS=0] [LOOKUPS_AT=0]` sends one burst to the test address, at most 33 requests in
flight: pages of 1,000 matches and small lookups from one client, chosen at random so the
cache holds none, and requests whose answers the cache holds from another client, sent
`CACHED_AT` ms into the burst. `SORTS` adds whole-table sorts of the matches (a random leaf
column, direction and offset, limit 100), which the row store reads in steps, and
`LOOKUPS_AT` sends the lookups that many ms into the burst, while the sorts are read. It
prints each answer's time with the row store's headers (rows read among them), each kind's
median, 90% and max, with sorts how many lookups were sent while a sort ran and how many of
those were answered before the last sort ended (or that every lookup was sent after it, so
nothing was measured), and the burst's start and end; `make limits-table HOURS=1` afterwards shows both clients'
lines ([the burst findings](../../plans/2026-12-17-server-on-cloudflare-burst-findings.md);
[the whole-table sorts findings](../../plans/2026-12-17-server-on-cloudflare-whole-table-sorts.md)).
Whether the steps of a whole-table sort let other calls run at Cloudflare:
`make burst-measure SORTS=1 BULK=0 CACHED=0 LOOKUPS=8 LOOKUPS_AT=3000`. The steps work if
the lookups sent while the sort ran are answered before it, each in well under a second;
they do not if each ends with the sort. A warm sort (1 to 1.5 s) ends before the lookups
are sent: the script then says nothing was measured; run it again after the row store has
been idle, or with a smaller `LOOKUPS_AT`. With `SORTS=3` the sorts take the row store's
turn one at a time, and the lookups are still answered between their steps.
**With the limits acting** (`LIMITS_ACT=1`, also at the test address) a burst client has
at most 4 requests in flight at the row store: the rest wait in its queue, and one that
waits 30 s is answered 429. So a measured burst, and the synthetic test's bursts (its pages
within 5 s, cutover conditions 4 and 16), time the queue as well as the row store; read
each page's `queue_ms` on its slow line, and the client's waits and 429s in
`make limits-table`, before judging them against results from before the limits acted.

### The routing switch

Phase 3 of [the server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md)
answers the public API at both API addresses from the API Worker; the server keeps the
pipeline. The plan's "Before the cutover ship" lists what must hold first
([the plan](../../plans/2026-12-17-server-on-cloudflare-plan.md#before-the-cutover-ship)).

**The routing switch.** `API_ADDRESSES_SERVED_BY` in [ship.env](ship.env) is exactly
`statbotics-proxy` or `statbotics-api-worker`; `make ship` refuses any other value before
anything is built. Each ship's `api-routes` step points the primary zone's route
`api-statbotics.popcornpenguins.com/*` at it, and `upload-proxies` writes it into the legacy
proxy:

| | `statbotics-proxy` | `statbotics-api-worker` |
|---|---|---|
| The primary API address | the proxy, which asks the server | the API Worker, from the row store |
| The legacy API address | the legacy proxy, which asks the server and copies when `COPY_REQUESTS` is `1` | the legacy proxy forwards every request to the primary API address |
| `api-worker-check` | each API address's `/v3/` carries no `x-statbotics-release` | each API address's `/v3/` carries the release's header |
| The send budget (§3, "The row store") | `ROW_STORE_SEND_BUDGET_S_PROXY`, 15 s a send; a tick holds the lock about 42 s at most | `ROW_STORE_SEND_BUDGET_S_API_WORKER`, 30 s a send; a tick holds the lock about 72 s at most |

The switch is `statbotics-api-worker` since the cutover ship of Fri 2026-12-25. The proxies
are uploaded at every ship whatever the switch, so setting it back and one ship is the whole
way to the server answering again. The cutover ship is a ship whose one
change is the switch set to `statbotics-api-worker`; the roll's send budget follows it. The legacy proxy takes the switch at
`upload-proxies` and the primary route at `api-routes`, minutes later; meanwhile a forwarded
request reaches the primary proxy and is answered by the server. The primary proxy drops
every `x-statbotics-*` header before asking the server and copies no request that carries
the copy token.

**Forwarded and test-forwarded requests.** The legacy API address is in the second
Cloudflare account, whose route cannot name a Worker of the primary account, so with the
switch at the API Worker the legacy proxy sends each request (any method) on to the primary
API address: the same method, path, query, body and headers, `host` and the client's own
`x-statbotics-*` headers left out, with the copy token, the client's address and user agent
and the legacy address added, so the limits count the client, not the proxy. Its answer is
returned as it comes, redirects included; nothing is copied. A legacy proxy without its
`COPY_TOKEN` answers `500 {"detail":"the legacy proxy holds no COPY_TOKEN"}` (`proxy-secrets`
stops a ship before that can be shipped; `make copy-token` repairs it at once). Under
either value, a request carrying `x-statbotics-forward-test: <copy token>` and
`x-statbotics-forward-target: primary` or `test` is forwarded the same way to the primary API
address or to the test address: the test forward, by which the forward runs before the
cutover. A wrong token or no target is answered as any request.

**What the API Worker answers at the API addresses.** The public routes, the two page
exceptions, `/` and the documentation pages (`/docs`, `/redoc`, `/docs/oauth2-redirect`,
`/openapi.json`, static copies of the server's) as at the test address. `/info` and the
failure check (`/v3/data/failures`, its `since` included) are passed-through paths: the API
Worker asks the server's own address and answers the server's status, type and bytes,
never cached; a server that does not answer within 30 s is a 500 and one Sentry error. The
pipeline's paths (`/v3/data/*` but the failure check, and `/v3/site/update_curr_year`) and
the row store's own paths (`/_row-store/…`, `/_compare/sort-values`) are `404` there. The
uptime monitor calls the primary API address's failure check (`make sentry-setup`).

**Where the pipeline's own calls go.** Every roll sets `BACKEND_URL` to the server's own
`run.app` address, so the server's calls to itself (the background cycles and the chained
re-render) reach it whichever Worker answers the API addresses, with the user agent
`statbotics-pipeline/<release 12>`. Cloud Scheduler calls the same address. The rig's
`make reprocess-curr-year`, `make update-curr-year`, `make tba-sweep`, `make refresh-teams`
and `make update-icons` read it from the service and call it there, with the user agent
`statbotics-rig (make <target>)`, and `make smoke` gives it to the smoke suite's update
call. `make info` and `make failure-check` read the API address.

**The checks of phase 3.**

- `make legacy-forward-check` (also the ship's step): with the switch at the proxy, one
  test-forwarded `GET /v3/` aimed at the primary API address, then aimed at the test address
  a small answer, a bulk page, a 404, a 422, a `HEAD` and a preflight with an `Origin`, each
  compared with the address it names asked directly (status, body and headers but the
  synthetic test's allowed list); with the switch at the API Worker, the same set as plain
  requests to the legacy API address, compared with the primary API address. It then reads
  back the API Worker's `client-limits` lines of its user agent
  (`statbotics-legacy-forward-check/1`): one client means a forwarded request was counted as
  the check's own, two that it was counted as the proxy's. It ends `legacy-forward-check: ok`
  or `failed`.
- `make route-flip-check`: with the route-test address
  `api-route-test-statbotics.popcornpenguins.com` routed to the proxy (made once by
  `deploy.sh route-test-address`, its placeholder record and route), sends 10 requests a
  second to it for 5 s, writes its route to the API Worker, sends for 30 s, writes it back
  and sends 30 s more; any answer that is neither Worker's (a Cloudflare 5xx or 52x, or
  none) fails it, as does a change never seen. The route is left naming the proxy.
- `make outside-callers SINCE=<ISO>`: the server's request logs for the pipeline's paths
  since `SINCE` (read-only), the failure check left out, one line per network (Cloudflare's
  addresses, Google's, other) and user agent with its count, the pipeline's, Cloud
  Scheduler's and the rig's user agents marked. A request from Cloudflare's addresses came
  through a proxy and is named an outside caller whatever its user agent; any fails it.
- `make synthetic-test [PART=<part>] [RESUME=<run file>]`: checks the window, the stated
  setting `SYNTHETIC_WINDOW` in the Makefile (Pacific hours, `11-17`), with `make
  quiet-hours`, and starts nothing when it does not hold; then runs the synthetic test
  against the server's own address, both API addresses and the test address in that window
  ([the synthetic test](../../plans/2026-12-17-server-on-cloudflare-synthetic-test.md),
  "Hours"); its run file goes to `synthetic-runs/` beside the Makefile (ignored by git), its
  first line the window the run started in, which a resume keeps to: with `RESUME=` that
  recorded window is the one checked and given to the runner. `PART=` a part that runs
  at any hour (`http-legacy`, `bursts`, `idle`, which ask no server, and `publish`, which
  asks it two paced requests a publish: one 6 s after the commit and one once the cache's bound
  has passed) checks no window. After a publish's commit the API Worker may give the previous
  publish's answer until the cache's bound (`IN_FORCE_MAX_AGE_MS` in
  `api-worker/src/cache_bound.ts`, 30 s) has passed, and only the new publish's after it; an
  answer older than the previous publish, or the previous one's past the bound, is a Worker
  defect (the synthetic test, "The pass condition", item 6). A run with the `publish` part
  first checks the catalogue against production (each of that part's requests once at the
  server's own address and the test address, as its line states and equal) and refuses to
  start on a stale one, naming the lines; `make synthetic-catalogue` makes it again. `WINDOW_OVERRIDE='<who said it and
  when>'` runs one invocation outside the window on the owner's word: `quiet-hours` is still
  read and printed but its refusal does not stop the run, and the runner writes a line
  `{"window_overridden", "note", "time"}` to the run file before any request and asks at any
  hour; the stop rule still holds, and the next invocation without it keeps to the window.
  `make synthetic-catalogue` makes its catalogue once from the server's own address.
- `make cutover-report AT=<ISO> [BEFORE_HOURS=72] [AFTER_HOURS=24] [MIN_REQUESTS=100]
  [MIN_SAMPLE=100]`: the server's latency, 4xx and 5xx over the hours before `AT` beside the
  API Worker's on copies and, after `AT`, at the API addresses, with the verdicts against
  2 s (ordinary) and 5 s (bulk pages), and the user agents that stopped asking.
  `make quiet-hours [DAYS=7]` prints the server's public requests per Pacific hour over the
  last `DAYS` days (the synthetic test's and the rig's own requests left out by their user
  agents in the server's request logs), the quietest window as long as `SYNTHETIC_WINDOW`,
  the window's requests an hour beside the most the run asks, and whether `SYNTHETIC_WINDOW`
  holds: it holds unless the two windows' mean daily difference is over the noise of the
  mean (their standard deviation over the square root of the days), or the latest whole
  day's difference is past the earlier days' mean by more than 2 of their standard
  deviations; when it does not hold, or cannot be judged (fewer than 2 whole days), it exits
  1 and a person moves `SYNTHETIC_WINDOW`.

### After a rebuild

**After a rebuild, `make check-prepared`.** It makes read-only requests at the data
address and exits 0 only when every file this build's pages read is there: the
current season's 11 season parts' live copies and its top-100 live copy, the live
copy of each unsettled event of a live year, a 404 at the live address of one
settled event (it prints the `cf-cache-status` of a repeated 404), the top-100
file of every past and trailing season, and each sheet index and sheet of every
season with icon files. A sheet index is read twice, the copy Cloudflare serves and
R2's own past the cache, and the sheet each copy names is asked for past the cache, so
a cached index or image does not hide a sheet R2 no longer holds. Every file a page
judges by its own windows must carry them (`unsettled`): the home files and, for each
live season, the season list, the top-100 file, the season parts, the Noteworthy file
and the sampled team-year files; a page reads such a file without them as missing. It
prints one line per miss, then a line counting its reads, requests, retries and slowest
read; its pacing and retries are in §1, "The checks inside make ship". Run it at most
once in 15 minutes: repeated runs in a short time slowed Cloudflare's answers on Tue 12-15.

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
  `/v3/site/update_curr_year`. No page triggers a refresh. Nothing to configure
  per deploy.
- **Events list** buckets by date window, not status: any non-completed event
  with `start_date <= today` is *Ongoing* (even before its schedule posts —
  normal on offseason load-in days), future events are *Upcoming*, finished
  events are *Completed*. Prevents started-but-unscheduled events from vanishing.

## 5. Post-deploy gotchas

- **Long ETL triggers outlast the request.** The rig calls them at the server's own
  address (§3, "The routing switch"), where Cloud Run keeps running for up to 3600 s; curl's
  own time-out (900 s for `reprocess-curr-year`) ends the wait, not the run —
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
filtered match boards of the Records page and the filtered Upcoming list of the
Matches page.

```mermaid
flowchart TB
  browser["Browser"]
  apiclient["API clients"]
  site["Static site<br/>Next.js static export"]
  edge[("Edge blob store<br/>prepared files .bin")]
  server["Mirror's server<br/>FastAPI, DuckDB over Parquet"]
  store[("Blob store<br/>the whole datastore")]
  sched["Scheduler<br/>five-minute tick"]
  worker["API Worker<br/>test address only"]
  rowstore[("Row store<br/>SQLite Durable Object")]
  browser -->|"pages and assets"| site
  browser -->|"prepared files"| edge
  browser -->|"two filtered tabs only"| server
  apiclient -->|"/v3"| server
  sched -->|"update_curr_year"| server
  server -->|"writes everything"| store
  server -->|"mirrors prepared files"| edge
  server -->|"changed rows after each publish"| worker
  worker --> rowstore
```

The API Worker and the row store are
[the server on Cloudflare](../../specs/2026-12-16-server-on-cloudflare-design.md): the
API Worker answers the public API and the two filtered tabs from the row store at the test
address and, since the cutover of Fri 2026-12-25 (phase 3), at both API addresses, passing
`/info` and the failure check through to the server (§3, "The routing switch"). With the routing
switch at `statbotics-proxy` the proxies in front of both API addresses answer from the
server instead and copy each API request to it in the background when `COPY_REQUESTS` is
`1`, and the API Worker compares its answer with the server's (§3, "The copy and the
limits").

There is no relational DB: the blob store is the pipeline's whole datastore
(2026-07-27 on). The edge blob store holds every file a page reads, written by
the mirror's server; a cycle whose write to either store fails stops there
and the next cycle writes again
([DATA-REFRESH.md §8](../DATA-REFRESH.md#8-the-r2-mirror-and-the-home-page-files)).

Component **contracts** — swap any implementation that satisfies these:

1. **Backend container.** FastAPI via `gunicorn -k uvicorn.workers.UvicornWorker
   main:app` on `$PORT`. Serves `/v3` (REST), `/v3/site` (the gate and the two
   filtered tabs), `/v3/data/*` (ETL triggers). Needs TBA egress, **≥2 GiB RAM**
   (8Gi in practice). Env: every name in `backend/src/settings.py`
   `REQUIRED_SERVICE` — `PROD=True`, `GCS_BUCKET`, `TBA_AUTH_KEY`, the four
   `R2_*` settings of the site bucket, `R2_PRIVATE_BUCKET`, `SENTRY_DSN`,
   `RELEASE_COMMIT` and `BACKEND_URL` (the service's own public URL — the data
   router calls back through it). The start command
   (`python3 -m src.settings --check server`) exits before gunicorn when one is
   missing.
2. **Relational DB — NONE.** Deleted 2026-07-27. The blob store below is the
   entire datastore; there is no second source of truth to keep in sync.
3. **Blob store.** The pipeline's own store, S3-compatible. Backend writes with
   `google-cloud-storage`: immutable `v2/{logical}.{hash}` blobs and Parquet,
   immutable `hist/{epoch}/{logical}` site blobs for past years, the snapshots,
   then `manifest.json` (the pipeline's index; `render_failed` lists the files a
   cycle could not build). No unversioned copy of a logical path is written.
   Paths resolve through the manifest: a `blobs` entry wins, else
   `hist/{year epoch}/{logical}`, where the year epoch is
   `max(hist_epochs[year] ?? 0, hist_epoch)`. The manifest also carries
   `trailing_year` (the trailing year while its window is open, else `null`).
   Every manifest write is conditional on the generation read
   (`if_generation_match`), so the store must support compare-and-swap
   writes. No page reads it.
4. **Edge blob store.** Public-read, S3-compatible, served with no compute in
   front of it. The backend writes every site-read object there as its key +
   `.bin` (the icon files `icons/{year}/{start}` only there), plus the index
   `manifest.bin` (written last, `max-age=60`) and team part files
   (`backend/src/google/site_store.py`). The `.bin` names are what
   make the CDN cache them (it caches by file extension). Needs CORS for any
   origin (GET and HEAD, ETag exposed), and conditional GETs (`If-None-Match`
   → 304), because the site reads the index with `cache: "no-cache"`.
5. **Static site.** Next.js 15 `output: "export"`: `yarn export`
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
   backend, `api-test-statbotics.<domain>` → the API Worker, terminating TLS.
8. **API Worker and row store.** A Worker that answers every public `/v3` route and
   the two filtered tabs with the server's status and bytes, from a row store: one
   SQLite database per store name (`main`, and `replay` for the replayed match days),
   each row holding its columns and its stored answer. The pipeline writes it through
   the publish protocol under `/_row-store/{store}/` (a bearer token, numbered publishes
   committed whole, idempotent batches, `check` and `keys`). Needs a cache in front of
   the row store keyed by the publish number in force, and an error report per failing
   request.

Data contract: EPA values are consistent across event page, team page, list,
and API after each cycle.

## 7. GCP and Cloudflare realization (what `deploy.sh` and the Makefile do)

| Contract | GCP service | Notes |
|----------|-------------|-------|
| Backend container | **Cloud Run** `statbotics-api` | `--allow-unauthenticated`, min 0 / max 2, cpu 2 / mem 8Gi, timeout 3600. No Cloud SQL binding — removed 2026-07-27. |
| Relational DB | **none** | Deleted 2026-07-27. Final `pg_dump` archived at `gs://statbotics-staging-db-final-export/` (private). |
| Blob store | **GCS** bucket `statbotics-staging-site` | The pipeline's store, uniform access. **Publicly readable (`allUsers:objectViewer`) until decommissioning step 8 (§11, not before Fri 12-18 20:01 PT), because the old blob addresses still answer from it; never put dumps or private data here.** That step (`deploy.sh blobs-retire`) then makes it private: public access prevention enforced, no `allUsers` or `allAuthenticatedUsers` binding. `deploy.sh bucket` creates a new bucket private and leaves an existing bucket's access as it is; `make ship` changes no bucket's access. The server and its jobs read and write it as the project's default compute service account (`roles/storage.objectAdmin`, `deploy.sh secrets`); the rig reads it through the operator's `gcloud`. No page or client reads it: pages read R2. |
| Seed / stand-up | **Cloud Run job** `statbotics-seed` (created on demand by `deploy.sh seed`) | db-less: `reset_all_years` + `refresh_teams` + a trailing partial cycle. See also [historical-backfill.md](../../deliverables/historical-backfill.md). |
| Static site | **Cloudflare** assets-only Worker `statbotics-site` (`frontend/wrangler.toml`: no `main`, assets from `./out`, `html_handling = "auto-trailing-slash"`, `not_found_handling = "404-page"`) | Built and uploaded by `make ship` (`ship-site`: `export-site` with `BACKEND_URL=https://api-statbotics.popcornpenguins.com/v3/site`, `BUCKET_URL=https://data-statbotics.popcornpenguins.com`, `PROD=True`, `RELEASE_COMMIT` (the release), `SENTRY_DSN` (`SENTRY_DSN_PAGES` of [ship.env](ship.env)) and `SENTRY_REPORT_SHARE`, without any of which the export refuses to build; then `wrangler deploy --name statbotics-site --domain preview-statbotics.popcornpenguins.com`). The site's address reaches it through the Worker route `statbotics.popcornpenguins.com/*` (§10). |
| Edge blob store | **Cloudflare R2** bucket `statbotics-site`, custom domain `data-statbotics.popcornpenguins.com` (no Worker route) | Every site-read object is written there as key + `.bin`, plus the index `manifest.bin` (backend `src/google/site_store.py`); the icon files live only there. The server and its jobs require `R2_ACCOUNT_ID`, `R2_BUCKET` and the key pair below (`src/settings.py`); there is no mode without them. See [DATA-REFRESH.md §8](../DATA-REFRESH.md#8-the-r2-mirror-and-the-home-page-files). |
| Private bucket | **Cloudflare R2** bucket `statbotics-private`, no public address, no custom domain | The failure record (`failures/{source}.json`, `failures/_started.json`, `failures/pause.json`, `failures/_alerted.json`), TBA's answers kept as evidence (`evidence/tba/…`) and, from the seeing ship, the build archive (`site-builds/`, §10). Created by `make private-bucket` (prints `exists` or `created`). The server reaches it with its R2 key and the setting `R2_PRIVATE_BUCKET`, which the roll sets; `make private-bucket-check` puts, reads and deletes `failures/_probe.json` with that key. The rig reaches it with the Cloudflare token (`r2_api.py`). |
| Scheduler | **Cloud Scheduler** `statbotics-update`, `statbotics-gc`, `statbotics-tba-sweep`, `statbotics-refresh-teams`, `statbotics-update-icons` | The sources table (`backend/src/failures/sources.json`) defines all five. `statbotics-update`: `*/5 * * * *` → `/v3/site/update_curr_year`. Daily (UTC): `statbotics-gc` 04:30 → `/v3/data/gc_blobs`, `statbotics-tba-sweep` 05:30 → `/v3/data/revalidate_tba`, `statbotics-refresh-teams` 06:30 → `/v3/data/refresh_teams`, `statbotics-update-icons` 07:30 → `/v3/data/update_icons`. Each calls the server's `run.app` address (never a Cloudflare address, which cuts a long run off at the edge), GET, deadline 1800 s, no retries. `make schedule` creates each absent job and updates each present one to match the table; `make pause-cron` / `resume-cron` cover all five and the pause window (§3); `make run-job SOURCE=…` runs one now. |
| CDN/DNS/TLS | **Cloudflare**, in **two accounts** — PRIMARY zone `popcornpenguins.com` (`deploy.sh dns-pp`) and legacy zone `iterativerefinement.com` (`deploy.sh dns-legacy`) | PRIMARY routes: `statbotics.popcornpenguins.com/*` → `statbotics-site`; `api-statbotics.popcornpenguins.com/*` → the Worker the routing switch `API_ADDRESSES_SERVED_BY` names (`deploy.sh api-routes`, §3, "The routing switch"): `statbotics-proxy`, which rewrites Host to the `*.run.app` origin and whose map names only the API's address, or `statbotics-api-worker`; `api-route-test-statbotics.popcornpenguins.com/*` → `statbotics-proxy`, the rig's route-test address (`deploy.sh route-test-address`). `preview-statbotics…` is the custom domain of `statbotics-site`; `data-statbotics…` is the custom domain of the R2 bucket. Edge TLS throughout. Legacy worker 301s the site's legacy hostname to the primary (path+query preserved; `REDIRECT_STATUS=302` env overrides for a staged cutover) and proxies the legacy api hostname to the server, or with the routing switch at `statbotics-api-worker` forwards it to the primary API address. Each `deploy.sh` step checks every answer of Cloudflare's interface and creates records and routes only when absent. Every `make ship` uploads both accounts' `statbotics-proxy` scripts (`deploy.sh upload-proxies`, §1), which copy API requests to the API Worker when `COPY_REQUESTS` is `1` (§3, "The copy and the limits"); their secret `COPY_TOKEN` is set by `make copy-token`. The blob addresses (`blobs-statbotics.*`, Workers `statbotics-blob-proxy` over Google's storage) stay until the decommissioning deletes them (§11); no step creates them. run.app hosts are stable across revisions, so redeploys need no DNS change. |
| API Worker | **Cloudflare** Worker `statbotics-api-worker` (`api-worker/wrangler.toml`), custom domain `api-test-statbotics.popcornpenguins.com`, Durable Object class `RowStore` (SQLite) with the objects `main` and `replay`, created with the location hint `enam`; class `ClientQueue` (SQLite, migration `v2`), one object per client with requests in flight | Uploaded by `make ship` (`deploy-api-worker`, §1) with `RELEASE_COMMIT`, `SENTRY_DSN`, `LIMITS_ACT`, `SERVER_ORIGIN` and `TEST_ADDRESS` as `--var`; `wrangler.toml` holds no `[vars]`, so a deploy has only what the ship passes. Its secrets: `ROW_STORE_TOKEN`, set by `make row-store-token`, and `COPY_TOKEN`, set by `make copy-token`. No schedule (`crons = []`). Its log lines and errors go to Sentry's server project. Checked by `api-worker-check` inside every ship. |
| Secrets | **Secret Manager** `tba-auth-key`, `r2-access-key-id`, `r2-secret-access-key`, `row-store-token`, `copy-token` | compute SA granted `secretAccessor` on each but `copy-token`, which only the rig reads, into the Workers (`make copy-token`, §9). The R2 pair comes from `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY` in the operator's environment (`./deploy.sh secrets`). `row-store-token` is made, granted and copied into the API Worker by `make row-store-token` (§9). `db-password` was deleted with Cloud SQL on 2026-07-27. |
| Images | **Artifact Registry** repo `statbotics` | built by Cloud Build |

**The server's settings** (`backend/src/settings.py`). The service must hold
every name of `REQUIRED_SERVICE` (`python3 -m src.settings --check server` in
the image's start command refuses otherwise); a reprocess job those of
`REQUIRED_JOB` (the same without `BACKEND_URL` and `RELEASE_COMMIT`). The roll
sets `RELEASE_COMMIT`, `SENTRY_DSN`, `R2_PRIVATE_BUCKET`, the row store's
`ROW_STORE_URL` (from [ship.env](ship.env)), `BACKEND_URL` (the server's own `run.app`
address, read from the service, so the pipeline's own calls never pass an API address), and the
six tunables below from ship.env (`--list roll`); it attaches the row store's token
`ROW_STORE_TOKEN` from the secret `row-store-token:latest` (`--list roll-secrets`);
the others the service keeps from before (`--list service`, read by the ship's
`settings-check`, which leaves out what the roll sets, so the first ship that needs a
new one passes). These tunables are not required: a
revision starts without them, and changing one is a one-line change to
`ship.env` and a ship.

| Setting | Default | What it does | Evidence for the default |
|---|---|---|---|
| `API_SLOW_S` | `1.0` | A request this slow or slower sends a slow-request line | 30 days of Cloud Run's request log: 649 requests a day over 1 s (3.0%, 0.29% of the 5 GB); below 1 s lies the ordinary work (the public API's 90th percentile with no run open is 0.34 s, and `team_year`'s shoulder of 1,221 requests a day at 0.5 to 1 s); above it, the requests delayed by runs, bursts and new instances. To be lowered to about 0.5 s once the server no longer stalls |
| `API_SUMMARY_S` | `300` | The summary's interval, aligned to the clock | The tick's period; it resolves runs of 10 s to 17 min and stalls of 1 to 17 min; 970 summary lines a day measured |
| `API_STALL_S` | `5` | The event loop not running this long with requests in flight is a stall: a `stall-start` line with the request thread's stack | Above any single ordinary read (the public API's 99th percentile is 3.2 s); the nightly freezes lasted 11 to 17 minutes |
| `API_LINES_PER_DAY` | `5000` | Slow-request lines one process sends in a UTC day at most; past it they are counted (`slow_lines_held`) | Half again the worst day measured (3,370 on Fri 11-20); no caller can make a line longer than about 1.1 KB, so a runaway is at most about 5.6 MB a day |
| `API_STALLS_PER_DAY` | `100` | Stall pairs one process sends in a UTC day at most, besides one pair a minute; past it they are counted (`stall_pairs_held`) | About 6 stall episodes a day were measured; 100 pairs is at most about 0.34 MB a day |
| `RUN_PROGRESS_LINES_PER_DAY` | `1500` | Progress lines of the run lines one process sends in a UTC day at most, apart from the 3,000 start, finish and skip lines | One run open all day sends 1,440 (one a minute, `RUN_PROGRESS_S`) |

Other tunables have defaults that hold in production, and nothing
sets them: `DUCKDB_SYNC_TTL` (30 s), `TBA_CACHE_DIR` (`/tmp/tba-cache`),
`REFRESH_TBA` (empty; `1` bypasses the TBA cache manifest, as `make
reprocess-year REFRESH_TBA=1` does), `SENTRY_ERRORS_PER_DAY` (10, the route-error
cap), `SENTRY_ERRORS_PER_RUN` (20, the most Sentry errors one run of the failure
record sends; past it, log lines and one error saying how many were held),
`RUN_PROGRESS_S` (60, the seconds between the progress lines of an open run; the run
lines design), `PUBLISH_READ_RETRY_S` (`5,10,20`), and the publish step's
`ROW_STORE_BATCH_ROWS` (500 rows a batch), `ROW_STORE_PAUSE_S` (0.05 s between
batches), `ROW_STORE_RETRY_S` (1 s between tries of a call answered 5xx or not at all),
`ROW_STORE_TIMEOUT_S` (10 s a call); `ROW_STORE_SEND_BUDGET_S` has no default: the roll
sets it from the routing switch (§3, "The row store", "The send budget"). `K_REVISION` (empty) is
set by Cloud Run itself in every instance (the revision's name, carried by the API
latency lines as `revision`); nothing of ours sets it.

First-time stand-up order (`deploy.sh all`): `apis → bucket → secrets → images →
backend → seed → scheduler → dns-pp → dns-legacy`. The `sql` step no longer
exists. No step creates the R2 bucket, its custom domain and CORS policy, the
static site or its route. On the live account those were made by hand
([Cloudflare calibration](../../specs/2026-12-07-community-round-1/evidence/cloudflare-calibration.md));
a new stand-up makes them the same way, then runs `make private-bucket`,
`make private-bucket-check`, `make sentry-setup` (and commits `ship.env`),
`make schedule` and `make ship`.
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
the legacy zone: `api-statbotics.iterativerefinement.com` keeps proxying the
shared backend, because external API clients may not follow redirects. If the
legacy zone is ever retired outright, those clients break — announce first.

## 8. Porting notes — AWS equivalents

| GCP | AWS | Porting surface |
|-----|-----|-----------------|
| Cloud Run (service) | **App Runner** / **ECS Fargate** | Same container; set `PORT`, env, VPC connector to RDS. |
| Cloud Run job (seed) | **ECS RunTask** / CodeBuild | Same image + command override. |
| ~~Cloud SQL Postgres~~ | — | No longer applicable: there is no database to port. |
| GCS (private) | **S3** (private) | Main surface: backend writes via `google-cloud-storage` (`src/google/storage.py`). Either run a GCS→S3 shim (client honors `STORAGE_EMULATOR_HOST`, as the local rig does against fake-gcs-server) or swap the ~5 call sites to `boto3`. Manifest/versioning logic in `publish.py` is pure/portable. |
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
| `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` | `make ship` (the upload to `statbotics-site`, the API Worker's deploy, given to wrangler as `CLOUDFLARE_API_TOKEN` on its own command, and its check, the build archive in the private bucket, `failures/_started.json`); `make ship-check` (the Worker rule); `make row-store-token` and `make copy-token` (the Worker scripts list and `wrangler secret put`); `make edge-copy-check` (the test file and the purge, which needs the permission Zone, Cache Purge); `make private-bucket`, `archive-init`, `archive-copy`, `archive-compare`; `make pause-cron`, `resume-cron`, `reprocess-year` (the pause window); `make site-route-show`; `deploy.sh dns-pp`, `proxy`, `upload-proxies` and `blobs-retire` (PRIMARY zone popcornpenguins.com) |
| `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` | the same targets; also the R2 account id (`R2_ACCOUNT_ID`) given to reprocess jobs, `make sentry-test`'s job and `make private-bucket-check` |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | `deploy.sh secrets` (writes them to Secret Manager as `r2-access-key-id` and `r2-secret-access-key`, which the mirror's server and the reprocess jobs read; `make private-bucket-check` reads them from there) |
| `SENTRY_AUTH_TOKEN` | `make sentry-setup`, `sentry-usage`, `sentry-recent`, `sentry-open`, `sentry-test`: reading and setting up Sentry through its interface. Never printed or written. `make ship` reports without it (the two reporting addresses are plain settings in [ship.env](ship.env)) and uses it, where present, only to resolve a passed step's issue; the workflows do not need it |
| `CLOUDFLARE_API_TOKEN` | `make ship` (the legacy account's proxy and its log export, `deploy.sh upload-proxies`: Workers Scripts and Workers Observability write); `make copy-token` (the legacy account's Worker scripts list and its proxy's `wrangler secret put`); `deploy.sh dns-legacy` and `blobs-retire` (legacy zone iterativerefinement.com) |
| `CLOUDFLARE_ACCOUNT_ID` | the same |

Routine `make ship` needs `gcloud` auth, the two
`POPCORNPENGUINS_CLOUDFLARE_*` variables, the legacy account's two `CLOUDFLARE_*`
variables (for its proxy's upload; the ship refuses to start without them) and the two
reporting addresses in `ship.env`.
`TBA_AUTH_KEY` and the `R2_*` pair only when (re)writing the Secret Manager
entries, and `SENTRY_AUTH_TOKEN` only to read or set up Sentry.

All account-specific values are variables at the top of `deploy.sh` and the
Makefile; override via env to target a different project/domain.

### The row store's token

`ROW_STORE_TOKEN` is the bearer token the pipeline and the API Worker share for the
publish protocol. It is in no operator's environment. `make row-store-token` makes it:

- its Google half is the step `deploy.sh row-store-secret`, beside the other secret
  steps: when Secret Manager has no `row-store-token`, it creates the secret with a
  random 32-byte value piped into `gcloud`'s standard input; every run ensures the
  compute service account's `roles/secretmanager.secretAccessor` on it;
- when the API Worker exists, it reads Google's latest version into its own process and
  gives it to `wrangler secret put ROW_STORE_TOKEN` through standard input;
- it prints only `row-store-token: <created|exists>, granted, worker <set|absent>`, and
  is safe to run any number of times. It never makes a new value unless `ROTATE=1`,
  which adds a new version and must be followed by `make ship` in the same step: the
  service reads `:latest` only at its roll, and until then the API Worker refuses its
  sends (`row-store-failed`).

Order at the first stand-up: `make row-store-token` (the secret and the grant; `worker
absent`), `make ship` (which creates the API Worker and attaches the token to the
service), `make row-store-token` again (`worker set`). The rig commands that need the
token (`make api-worker-sentry-test`) read Google's latest version into their own process
and send it in a header; it is never on a command line, in a file or in output.

### The copy token

`COPY_TOKEN` is the secret the two proxy Workers and the API Worker share for the copy of
phase 2 (§3, "The copy and the limits"). It is in no operator's environment. `make
copy-token` makes it the same way as the row store's token, through the step `deploy.sh
copy-secret` (the secret `copy-token`, granted to no one), and puts Google's latest version
into the three Workers through standard input. Order at phase 2's start: `make
copy-token`, then a `make ship` with `COPY_REQUESTS=0` (its proxy uploads come after the
token), then each proxy's bindings and compatibility date read to see that the secret
survived the upload (the upload asks Cloudflare to keep the Worker's secrets,
`keep_bindings`) and that the date is the one the ship named; only then a pull request
setting `COPY_REQUESTS=1` and `make ship`.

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
beside its own (`site_static.py`, run by `make ship`'s `upload-files` and
`upload-pages` steps):

1. after the export, `site_static.py stage` lists the new build's own files
   under `out/_next/static/` (into `out/.own-static.json`, which
   `out/.assetsignore` keeps off the site), archives those the archive lacks
   under `site-builds/files/` (each under its path percent-encoded, `[team]` as
   `%5Bteam%5D`, since `gcloud storage` reads square brackets as wildcards;
   `builds.json` keeps the real paths), records the build in
   `site-builds/builds.json` as staged, and copies into `out/` every retained
   build's files that `out/` lacks; a build's own files are never overwritten;
2. the two-step upload (below) puts `out/` in place;
3. only after a successful upload, `site_static.py shipped` marks the build
   shipped, writing the release's `commit` and the time it went live
   (`live_at`) into its entry, keeps the build's pages (every file of `out/`
   outside `_next/static/` but `.own-static.json`) under
   `site-builds/pages/<build id>/` and lists them in its entry (`pages`), and
   deletes from the archive the builds no longer retained, the files no retained
   build lists and the previous build's pages. The new pages are written before
   the list names them and the old ones deleted after, so the list never names a
   page the archive lacks. The pages of a build are 45 files, 5.0 MB (the export
   of Wed 12-16: 26 HTML pages, 19 images and other files, the largest a 3.4 MB
   image); only the last shipped build's are kept.

**The two-step upload.** A new version of the site's Worker takes time to reach
every one of Cloudflare's locations ("up to a few seconds", Cloudflare's
[Version skew](https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/)
page; at least 12 s at one location on Wed 12-16), and meanwhile a request may
be served by the previous version, which lacks the new build's files. Uploaded in
one step, a page could come from the new version and its scripts from the
previous one: they answer 404 and the page is broken (Wed 12-16 08:33 PT, 7 of
the 15 scripts new in the build answered 404 at the site seconds after the
upload). A 404 under `/_next/static/` is also sent with the year's immutable
`Cache-Control` (below), so a browser keeps it, and the tab stays broken until
the visitor forces a reload. So the upload is two versions:

1. **Step one** (`upload-files`): `site_static.py step-one` writes
   `frontend/out-step-one`: the live build's pages (the last build marked
   shipped, from the archive's `pages/`) with every file under
   `out/_next/static/`, that is the new build's files and every retained build's.
   `wrangler deploy --assets frontend/out-step-one` uploads it.
2. **`files-check`**: every file of the new build is asked at the site with HEAD,
   in whole rounds 5 s apart, until every file answers 200 with its type and
   keeping in 3 rounds in a row (`--steady-rounds`, `STEADY_ROUNDS` in
   `ship_check.py`; any other answer starts the count again), for at most 180 s;
   past the bound the ship stops with `ship: failed (files-check)` and the new
   pages are never uploaded.
3. **Step two** (`upload-pages`): `wrangler deploy --assets frontend/out`
   uploads the new pages, then `shipped` runs and `frontend/out-step-one` is
   deleted.

Whichever version answers, the HTML it serves names only files that every
version then in service has. During step one's roll-out the versions in service
are the previous one (its pages name the live build's files, which step one
has) and step one's (the same pages). During step two's they are step one's
(the live build's pages, whose files the new version still carries) and the new
one (its pages name the new build's files, which step one already has). The
version before step one never serves the new pages.

What `files-check` proves, and what it cannot. During a roll-out both versions
answer requests at one location at once (Wed 12-16 08:33 PT: 7 of the 15 new
scripts answered 404 and 8 answered 200 in one pass), so one 200 for a file
proves only that one request reached step one's version. A round in which every
new file answers 200 is unlikely while the version before step one still answers
a noticeable share of requests: with the build's roughly 16 files new in a ship
(the others are carried, and every version has them), three such rounds in a row
pass about 1 time in 12 if that version answers 5% of requests, and 6 times in
10 at 1%. So a pass shows that, where this machine's requests reach (with the
mirror's machine, one location), the version before step one answers few
requests at most, and that none of the last three rounds met it. It cannot prove
that every location has step one's version; Cloudflare says a fixed wait or one
location proves nothing. If a location still served the version before step one
when step two reached it, a visitor there could meet the old fault for the time
of the roll-out. No fixed margin is added: Cloudflare's documentation gives no
figure to base one on, only "up to a few seconds". The ship check's carried
files keep the one-200 rule: nothing is uploaded after it, so it judges only
whether each file is served.

**Pages read from the site.** When the last build marked shipped has no `pages`
in its entry (the first ship after the archive began keeping pages), `step-one`
says so in the ship log and reads the pages from the site instead: each HTML
page of the new export at its address (`index.html` at `/`, `team/[team].html`
at `/team/%5Bteam%5D`), with retries. Nothing is written before every page is
read, and any stop below ends the ship at `upload-files` with nothing uploaded.

- A 200 must carry `statbotics-release`, naming the same commit on every page
  read; pages of two commits mean the site is between two versions, and stop it.
- A 404 is a page new in this build, left out (the version in service lacks it
  too), only when the live build's `_buildManifest.js` (carried in the export,
  `sortedPages`) does not name its route. A 404 for a page the manifest names, or
  for a shell copy (`_shell/…`), means the site or `SITE_DOMAIN` is failing, and
  stops it; so does a manifest without `sortedPages`. So an all-404 answer can
  never pass: `/` is in every manifest.
- Any other answer stops it.
- Cloudflare writes its Web Analytics beacon (a `<script>` from
  `static.cloudflareinsights.com`) into each page it serves, just before
  `</body>`; it is taken out, so the page is uploaded as exported.
- Files that are not HTML name no script and are taken from the new export
  (so a change to `_redirects` in the same ship would meet the old pages during
  step one's roll-out; none is in the first ship's change).

On Wed 12-16 the 26 pages read this way (26 reads in 5 s) were byte for byte the
live build's export, and its manifest named all 20 pages that are not shell
copies. From that ship on, every shipped build's pages are in the archive.

**Every step one is checked against what it serves.** After writing it,
`step-one` reads every `/_next/static/` name in its pages and stops the ship
(deleting the folder, uploading nothing) if one is not in the folder: a page of
step one never names a script step one lacks, whichever way its pages came.

**A ship that failed after step two's upload.** If `upload-pages` uploaded the
new pages and `shipped` then failed (or the ship was stopped there), the site
serves the new build while the archive's last shipped build is the one before,
and the new build is a staged entry. The next `make ship` recovers by itself,
and nothing needs to be run by hand first:

- when the archive holds the last shipped build's pages, step one serves those;
  every script they name is carried (the build is retained), and the build the
  site serves is a staged build, retained too, so its files stay in every
  version;
- when it holds none (the first ship's case), the pages are read from the site:
  every page names the served build's commit, not the archive's, and step one
  takes them and says `the site serves commit …, not …, the archive's last
  shipped build: a ship put it live and then failed at shipped`; the check
  against what step one serves still applies.

Either way the next ship's `shipped` marks its own build and keeps its pages.

**What a 404 under `/_next/static/` tells a browser.** `_headers` applies by
the request's path, whatever the answer, so a missing script answers 404 with
`public, max-age=31536000, immutable` (read at the site, Wed 12-16 08:38 PT).
That cannot be changed without a Worker script, which the tenet forbids: tried
with the same `wrangler` (4.174.0) serving the same configuration locally,
`not_found_handling = "none"` still sends the rule's `Cache-Control` with its
empty 404, and `_redirects` refuses a 404 status (only 200 and redirects). So
the two-step upload is the whole protection against a kept 404.

**How much longer a ship is.** Estimated, not measured: the preview address is
a custom domain of the same Worker, so no trial upload could be made there
without changing the live site. The second `wrangler deploy` takes about 7 s
(Wed 12-16: 5.2 s to upload, 1.9 s for the triggers); `step-one` reads 45 pages
(5.0 MB) from the archive, or on the first ship 26 pages from the site (5 s);
`shipped` writes those pages to each archive; `files-check` asks about 134
files a round (about 2 s) until three whole rounds in a row answer, so at least
about 15 s, and longer while the roll-out lasts (at least 12 s judging by Wed
12-16), at most 180 s. In all about 35 to 60 s on a ship of about 250 s to
live, longer when the roll-out is slow, as the `files:` line shows.

**Going back to an earlier release** is a ship of its code (§1): its export is
a new build, uploaded in the same two steps.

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

[ship.env](ship.env) holds the failing ship's row: the ship reads and writes the
private bucket's archive and writes Google's too. `make archive-copy` copies
`SITE_ARCHIVE` into `SITE_ARCHIVE_ALSO` (every file it lacks, then
`builds.json`; safe to run again), and `make archive-compare` lists both
archives' builds (`site_static.py list`: `id commit live_at`, oldest first) and
exits 1 when they differ.

**An archive without its list.** An archive that has recorded a build always
holds `builds.json`, so its absence means the file was deleted, the setting
names the wrong bucket or prefix, or the credential lost access. Every command
that reads an archive's list fails then, naming the archive: `make ship`'s
`archive-check` (and `stage` and `shipped` after it), `make ship-check`,
`archive-copy`'s source and `archive-compare`. A read that fails for another
reason fails too, and says which: the bucket does not exist, Cloudflare refused
the token (HTTP 401 or 403), a fault at Cloudflare (HTTP 5xx), Cloudflare could
not be reached, or the file is not a JSON list. A stored empty list is valid.

A ship refused this way stopped at `archive-check`, before anything was built,
rolled, uploaded or recorded: its log ends `ship: failed (archive-check)` and
production is as the previous ship left it. To recover:

- A wrong setting: correct `SITE_ARCHIVE` or `SITE_ARCHIVE_ALSO` in
  [ship.env](ship.env), then `make ship`.
- A refused token: check `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` (§9) can read
  the private bucket, then `make ship`.
- A list deleted from one archive while the other still holds its list: copy
  the other into it, naming the direction on the command line (a command-line
  value overrides ship.env), for example
  `make archive-copy SITE_ARCHIVE=gs://statbotics-staging-site/site-builds SITE_ARCHIVE_ALSO=r2://statbotics-private/site-builds`;
  then `make archive-compare` and `make ship`.

Only a new archive is started without a list: `make archive-init` writes an
empty `builds.json` at `SITE_ARCHIVE` and refuses an archive that already holds
a list or any build file. The destination of `archive-copy` needs no
`archive-init`: its first copy writes the list.

**The carry period.** A shipped build is retained until 7 days after the next
shipped build (`KEEP_S` in [site_static.py](site_static.py), the one setting of
the carry period); the latest shipped build is always retained. A build staged but
never marked shipped is retained until 7 days after the first build after it
shipped: it may have gone live with only its `shipped` step failing. After a
`shipped` failure, `make ship` again is safe. So a tab opened on any build keeps
every file it can ask for for 7 days after that build stopped being the newest
(less the 4 hours a browser may keep the build's HTML), whatever the number of
ships in between: every page chunk, lazily loaded tab and chart, simulation
worker, style sheet and font of a build lives under `_next/static/` and is
carried. A build's files are deleted only from the archive and only once no
retained build lists them, so no file a retained build names is ever dropped.
`make ship-check` asks every file of every retained build (HEAD, about 370 files
in 6 s on Wed 12-16) and fails naming each file not served 200 with its kind's
`Content-Type` and the year's immutable `Cache-Control`. Inside `make ship`
(with `--commit`) a 404 for a file only the build just shipped names is asked
again, bounded, while the new version reaches Cloudflare's locations (§1, "The
checks inside make ship").
`test_site_static.py` (`OldTabs`) plays forty ships over three weeks and fails
when an upload lacks a file of a build live within the carry period.

**Prepared files change only by adding, for the same carry period**
([requirements F12.6](../../specs/2026-12-11-no-fallbacks-design-requirements.md#releases-and-rollback)).
A tab of a retained build runs its build's code against the prepared files as the
pipeline writes them now, so carrying the build's script files is only half of
keeping it working. Adding a field or a file is safe at any time. Removing or
renaming a field, changing a field's type or meaning, changing a file's address or
structure, or removing a file waits until no retained build reads it: ship the
code that stops reading it, wait 7 days from the first ship of such code whose
`shipped` step succeeded (the `site_static: build … shipped` line; `shipped_at`
in `builds.json`), with no ship of code that still reads it in between, then
ship the writer without it. The other direction holds too: a page that needs a
new field ships only once every file it reads carries it, past seasons' files
included (the two releases in §1, "The checks inside make ship").

**What a tab older than the carry period meets.** Its build's files are gone, and what
it does depends on the request (seen Wed 12-16 against a test export with the
build's files removed): a move to a page whose code it has not loaded makes
Next's router load the new address as a new document, so the tab reloads into
the newest build (the links in view were prefetched and move as before); a
lazily loaded tab or chart shows "Could not load this part of the page. Reload
the page to load it again." and reports the error (a `caught-error`; how Sentry
groups a `ChunkLoadError` across chunks and builds is not yet seen); a
simulation worker that does not start shows the same line and reports
`Simulation worker failed: …` (or `SOS worker failed: …`); a font falls back to
the browser's own.

**Cloudflare's limits.** A Worker version holds at most 20,000 files on the
free plan (100,000 paid), each at most 25 MiB; there is no limit on their total
size. A build is 179 files (9.5 MB, the largest a 3.4 MB image), 134 of them
under `_next/static/` (4.5 MB); 17 retained builds (Fri 12-11 to Wed 12-16) list
370 distinct files, about 16 new files a ship. Even if every ship changed all
134, more than 140 builds fit in one version.

**Addresses.**

| Address | Served by | Role |
|---|---|---|
| `statbotics.popcornpenguins.com` | Worker route `statbotics.popcornpenguins.com/*` → `statbotics-site` | the site's address |
| `preview-statbotics.popcornpenguins.com` | custom domain of `statbotics-site` | always the latest upload, whatever the route says |
| `data-statbotics.popcornpenguins.com` | custom domain of the R2 bucket `statbotics-site` | the prepared files pages read (`{key}.bin`, index `manifest.bin`) |
| `api-statbotics.popcornpenguins.com` | Worker `statbotics-proxy` over the mirror's server | the API, and the two filtered tabs |

`make site-route-show` prints where the site's address points. Every
`make ship` updates the site's address directly. A ship that fails its checks
is answered by a fix-forward ship.

**What to check.** `make ship-check` (`ship_check.py`) opens one page of each
kind, for the live seasons and three past ones, in a real browser
(`playwright-cli`) and fails when a page made a request to the mirror's
server, shows the status line "Could not load this page's data", or is nearly
empty. Before the browser it also fails when a page's HTML is not sent exactly
`public, max-age=14400`, when a `/_next/static/` file is not sent exactly
`public, max-age=31536000, immutable`, or when any file of a retained build is
not served with its type and that keeping (it reads `builds.json` from
`SITE_ARCHIVE`; "The carry period" above). With
`--workers`, as inside `make ship`, it also fails when Cloudflare's
configuration lets a Worker run on a request a page makes (a route on the
site's or the data address's host naming another Worker, or a script on the
site's Worker). With `--commit` it waits, at most 180 s each, for the server's
`/info` and then the home page's `statbotics-release` meta to name the commit, and
fails when one does not, and asks again, within the same bound, a file new in
the shipped build that answered 404 at first (§1, "The checks inside make ship"). It reports and does not
roll back; a failure is answered by a fix-forward ship.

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

## 11. The decommissioning

What is left of the old frontend (the Cloud Run service `statbotics-web-pp` and
its images) and of the blob addresses (`blobs-statbotics.popcornpenguins.com`
and `blobs-statbotics.iterativerefinement.com`, Workers `statbotics-blob-proxy`
over Google's storage) is deleted once, by hand, only after the one-address ship
is live and its ship log ends `ship: ok`, so going back one release never
restores code that points at something deleted. The steps, in order, each
expected answer seen before the next, are in
[the build plan](../../plans/2026-12-15-no-fallbacks-plan.md#the-decommissioning-coordinator).
The tools this folder gives them:

- `make site-route-show` (step 1) prints where the site's address points.
- `./deploy.sh proxy` (step 2) uploads the proxy Worker's script once, its map
  naming only `api-statbotics.popcornpenguins.com`, sets again the log export the
  upload resets (`proxy_logs.py`), and changes nothing else.
- `./deploy.sh blobs-retire` (step 8) deletes, in each zone, the blob address's
  Worker routes, its DNS records and the account's `statbotics-blob-proxy`, then
  makes the pipeline's bucket `statbotics-staging-site` private: public access
  prevention enforced and every `allUsers` or `allAuthenticatedUsers` binding
  removed (owner, Wed 12-16: the bucket stays publicly readable until the blob
  addresses, its last readers without credentials, are gone). A refused
  Cloudflare call stops the step before the bucket changes.
- `make unversioned-delete` (step 9) deletes the unversioned copies from
  Google's storage by the list of paths in `manifest.json`, never by a pattern
  (`DRY_RUN=1` counts and deletes nothing).
- `make cleanup-policy` applies the cleanup policy, which keeps only
  `statbotics-api`'s newest versions.

Every call to Cloudflare's interface checks its answer, and a refused one stops
the step with a non-zero exit. `test_retirement.py` runs each tool against fake
commands; none of them is part of any other target.

## 12. The match-day rehearsal

The match-day rehearsal runs production's own image, under settings only, through a
recorded match day against a stand-in for The Blue Alliance, with its own buckets, its
own row store and its own address, and prints a verdict for each pass rule
([the design](../../specs/2026-12-21-match-day-rehearsal-design.md),
[the plan](../../plans/2026-12-21-match-day-rehearsal-plan.md)). Its names are in
`backend/matchday/matchday.env`, which the image holds too (the setup job checks its
buckets against it); its address and its Worker's script name in `ship.env`
(`MATCHDAY_ADDRESS`, `MATCHDAY_WORKER`).

### The one deployment outside make ship

`make matchday DAY=2026-03-21` deploys Cloud Run services and jobs without `make ship`:
the stand-in `statbotics-matchday-tba`, the rehearsal pipeline `statbotics-matchday`,
and the jobs `statbotics-matchday-run` (the conductor), `statbotics-matchday-setup` and
`statbotics-matchday-fill` (`deploy.sh matchday-services`, `matchday-jobs`). It is the
only deployment outside `make ship`, and it changes nothing production serves:

- It builds nothing. Every part runs the image digest of the live revision of
  `statbotics-api`, the image `make ship` built and rolled.
- It creates and changes only the rehearsal's own services and jobs. Each `deploy.sh`
  step of the rehearsal (`matchday-buckets`, `-accounts`, `-secrets`, `-services`, `-jobs`,
  `-scale-down`) refuses any name that does not start with `statbotics-matchday` or
  `matchday-`, and the services step refuses a specification naming any service but the
  stand-in and the rehearsal pipeline. `make matchday-token` (`row_store_token.py`, before it
  runs the step `matchday-token-secret`) allows only the rehearsal token's own names:
  `matchday.env`'s `MATCHDAY_ROW_STORE_TOKEN_SECRET` and `MATCHDAY_ACCOUNT`, and the Worker
  `statbotics-api-worker-matchday`; `make row-store-token` refuses those.
- The parts run as the account `statbotics-matchday`, which may write only the rehearsal
  bucket and `runs/` of the inputs bucket and read only the secrets named `matchday-*`.
  Their R2 key is the account's (the owner's decision of Tue 2026-12-22: no new key): the
  key derived from `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, the same production's pipeline
  holds, held under the rehearsal's own names. It reaches every R2 bucket, production's
  included, so isolation from production's R2 buckets rests on the pipeline's isolation
  guards, not on the credential: a process given a rehearsal setting (`CLOCK_PLAN`,
  `CURRENT_SEASON`, `TBA_URL`) does not start with any bucket, row store address or Sentry
  project but the rehearsal's own (`settings.rehearsal_problems`, at `--check` and at the
  import of `src.constants`), and `site_store.R2Mirror`, the one place an R2 bucket is
  opened, refuses every bucket but `statbotics-matchday-site` and
  `statbotics-matchday-private` (`settings.rehearsal_r2_bucket`). Their tests are
  `backend/tests/test_rehearsal_guards.py`, `test_r2_openers.py` (no opener added
  unguarded) and `test_matchday_isolation.py`. Two reaches remain that the isolation check
  does not ask, neither of which lets the rehearsal change production (the design, "How
  isolation is proven"): production's Google bucket is readable by anyone until the old blob
  addresses are retired (§11, `blobs-retire`), so the rehearsal's accounts can read it too;
  and production's compute account, an editor of the project, may write the rehearsal's
  Google bucket, as project editors own every bucket of the project, a reach from production
  into the rehearsal that nothing of production reads back.
- The rehearsal pipeline takes production's service flags from the live revision,
  processor allocation included (`matchday_command.revision_flags`): production's service
  carries no `run.googleapis.com/cpu-throttling` annotation, which on Cloud Run means
  throttled between requests, so the rehearsal's is set `--cpu-throttling`. As it answers no
  API client, a request is open on it only during a tick or one of the server's own calls,
  as on production's server after the routing switch: work run after an answer starves there as it
  would in production (§3, "The row store").
- Before anything is deployed, `make matchday-isolation` asks, with the rehearsal's
  credentials, for every forbidden write without making one, and the run stops unless
  each is refused (below).

Production's pipeline, its API Worker, its buckets, its row store and its scheduler are
untouched. The rehearsal Worker itself is deployed by `make ship`, beside the API Worker.

### Making its resources (once)

Each step creates only what is absent and can be run again:

1. `./deploy.sh matchday-buckets`: the Google bucket `statbotics-matchday` (private:
   uniform access, public access prevented) and the R2 buckets
   `statbotics-matchday-site` and `statbotics-matchday-private`.
2. `./deploy.sh matchday-accounts`: the accounts `statbotics-matchday` (the running
   parts) and `statbotics-matchday-setup` (the starting data: it may read production's
   bucket and write the rehearsal bucket, nothing else) and their bucket roles; the
   operator may mint tokens for `statbotics-matchday`, which the isolation check asks
   Google as. Reading production's bucket is the one role on a production resource.
3. `make sentry-setup`: the Sentry project `statbotics-matchday`, its DSN written into
   `ship.env` as `SENTRY_DSN_MATCHDAY` and committed. This comes first of all, before the
   first ship that carries the rehearsal Worker: `make ship` refuses an empty
   `SENTRY_DSN_MATCHDAY` before anything is built.
4. `make matchday-token`: the rehearsal Worker's row store token.
5. `./deploy.sh matchday-secrets` (needs `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`): the
   stand-in's key `matchday-tba-key` (a random value, made once), then the R2 key pair
   `matchday-r2-access-key-id` and `matchday-r2-secret-access-key`, derived from the token
   (`r2_api.py --derived-key`: the token's id, from Cloudflare's token verify, and the
   SHA-256 of its value) and piped into the secret store, a new version at each run, so a
   rotated token reaches the rehearsal when the step is run again. No value is printed or
   passed as an argument.

Every step runs with credentials the rig already holds; none needs the owner.

### The isolation check

`make matchday-isolation` prints a line per check and its result: `ok` only when every check
ran and passed; `failed (…)` naming each that did not pass; `incomplete (not run: …)` when
a check could not run, which fails the command too. A check that cannot run prints `NOT RUN`
with its reason; a connection that fails or times out stops the check with its error. Run straight after `matchday-accounts`, its Google line may say `NOT RUN`
(`iam.serviceAccounts.getAccessToken` denied) until the operator's new token role takes
effect at Google, a few minutes later.

- Google: as `statbotics-matchday`, `testIamPermissions` for creating objects in
  `statbotics-staging-site` grants nothing.
- R2: the guards of the release live in production refuse production's names. The check
  takes `backend/` of the live revision's `RELEASE_COMMIT` from git (`git archive`) and runs
  its `python -m matchday.isolation` with production's GCS and R2 buckets, row store address
  and server Sentry project (ship.env). In a process with no credential and every way out
  replaced by a recorder, the settings guard refuses each name and every R2 opener
  (`site_store`'s site and private buckets, the setup job's two) refuses `statbotics-site`
  and `statbotics-private` before any network call, while the rehearsal's own buckets open.
  Nothing is written anywhere. Before the verdict the check prints that R2 isolation rests
  on these guards, not on the credential, which reaches every R2 bucket. A release without
  the guards stops `make matchday` at its checks.
- The row store: the rehearsal Worker's token at the test address answers 401.
- The custom domain `MATCHDAY_ADDRESS` names `statbotics-api-worker-matchday`, and the
  row store's meta read there answers 200.
- The rehearsal Worker's variables: its own address and name, production's
  `LIMITS_ACT`, the rehearsal's Sentry DSN, and no copy token.

During a run, `make matchday` also reads back every deployed part's settings and stops on
any difference from the run's configuration: the buckets, the plan, the season, TBA's
address, the row store's address, each DSN's Sentry project, the account and every secret.

### A run

`make matchday DAY=2026-03-21` runs, in order, and stops at the first step that fails:
the checks (the recording, the traffic file, the secrets, the release live in production
and the rehearsal Worker at that release), the isolation check, the plan from the
recording, the deployment, the read-back, the starting data, the day, the row store
comparison and the report. The comparison writes its lines to the run's
`comparison.txt`; a table not equal goes on to the report, which fails rule 4 naming it.
Once deployed, the stand-in is scaled to zero whatever the outcome. `make matchday-report RUN=<run>` prints a finished run's verdicts again.
Every rehearsal target that reaches Google (each but `matchday-local`, `season-file-volume`, `freeze-measure` and `matchday-past-request`, which reaches R2 alone), and each backend module
`make matchday` runs on the rig's machine (the plan, the report), is given the rig's
`PROJECT_ID` as `--project` and stops naming `PROJECT_ID` when it is empty; none leaves Google's
client to find a project in the machine's environment (`test_matchday_rig.py`,
`GoogleProjectTest`, enumerates them).

### The rehearsal's watcher

`make matchday DAY=2026-03-21 PIPELINE=watcher` and `PIPELINE=watcher-cloudflare` run the
same steps with the match-day watcher in place of the tick
([the watcher's design](../../specs/2026-12-23-match-day-watcher-design.md),
[its plan](../../plans/2026-12-23-match-day-watcher-plan.md)). The release live in production
must hold the watcher (`matchday_command.WATCHER_HOLDS`), so a watcher run follows the ship of
that code. While the writer switch `DATA_WRITER` is `tick` (§1, "The writer switch") the
watcher runs only in the rehearsal; production's tick, jobs and API Worker run as before: the
roll and every job get `WATCHER_RUNS=none`, so the server refuses no write and the failure
check judges the tick's group of sources, the one the switch record names; every roll and job
sets `ROW_STORE_RECORDS=google`; and `make ship` deploys production's API Worker with the
switch record's holder, `none`, so the tick's publishes, which send no holder number, are
taken as before. Since the writer switch of Sun 2026-12-27 `DATA_WRITER` is `watcher`:
production runs its own watcher through its starter `statbotics-watcher`, beside the
rehearsal's starter `statbotics-watcher-matchday` (§1, "The writer switch"). What a watcher
run adds:

- **Its names** (`backend/matchday/matchday.env`): the plain process's Cloud Run job
  `statbotics-matchday-watcher`; the starter `statbotics-watcher-matchday`, also the name of its
  container application and of its image's repository in Cloudflare's registry; the data
  address `data-matchday-statbotics.popcornpenguins.com` on the site bucket
  `statbotics-matchday-site`; the starter's rehearsal token `matchday-starter-token`, made once
  by `./deploy.sh matchday-secrets` and readable by the account `statbotics-matchday` only; the
  instance sizes `MATCHDAY_WATCHER_SIZE` and `MATCHDAY_NIGHTLY_SIZE` (`VCPUxMEMORY_MIBxDISK_MB`),
  the one place each size is written (the plain process's job takes the same processors and
  memory). Each watcher step of `deploy.sh` (`watcher-image`, `watcher-deploy`, `watcher-ready`,
  `matchday-data-address`, `matchday-holder`) refuses any other name before it calls anything,
  and the Python that acts (`watcher_image.py`, `matchday_watcher.py`) refuses again.
- **The row store's holder** (`ROW_STORE_HOLDER` of the rehearsal Worker): `make ship` deploys
  it `none`. A run's starting data sets it `none` before the fill (which sends no holder) and
  then to its pipeline's value: `none` for the tick and for the plain process (which holds the
  write right alone and sends no number, so `required` would refuse its every publish),
  `required` for the containers (which send the grant's number). The change goes through Cloudflare's script settings, every other binding
  inherited and the result read back; no code is uploaded. Do not `make ship` during a
  `watcher-cloudflare` run: the ship deploys the rehearsal Worker with `none` again, and every
  publish of the run's watcher is then refused.
- **The row store's records**: the watcher keeps them in the private bucket
  (`ROW_STORE_RECORDS=r2`); the tick, its jobs and the rehearsal pipeline in Google's storage
  (`google`, which every roll and job sets). A run's setup deletes the watcher's records
  (`setup.watcher_kept`), so the run's first watcher cycle sends every row of the season
  (47,780 for the whole 2026 recording: 52.6 s at 908 rows a second, Sat 2026-12-26); production's
  first cycle starts from the records the adoption copies instead.
- **The watcher's settings** (`backend/src/settings.py`): what a watcher process must hold,
  `REQUIRED_WATCHER` (no Google setting; `ROW_STORE_RECORDS=r2`), checked by `python3 -m
  src.settings --check watcher`, and its tunables `WATCHER_TUNABLES`, each with its default
  and reason beside it: the cycle and the asking tiers (`WATCHER_CYCLE_S`, `WATCHER_NEAR_DAYS`,
  `WATCHER_MID_DAYS`, `WATCHER_MID_S`, `WATCHER_FAR_S`, `WATCHER_ENDED_S`), the write right
  (`WATCHER_LEASE_S`, `WATCHER_RENEW_S`), an event's blindness (`WATCHER_BLIND_S`), the cycle
  lines' ceiling (`WATCHER_CYCLE_LINES_PER_DAY`), the uploads' parallelism
  (`WATCHER_UPLOAD_WORKERS`) and the row batches (`WATCHER_ROW_BATCH_ROWS`,
  `WATCHER_ROW_PAUSE_S`). `WATCHER_PASSED`, both lists and `SEASON_WIDE_FIELDS`, is what the
  grant passes at each start: `--list watcher` prints it, and the rig reads the same tuple
  (`matchday_watcher.watcher_settings`) and refuses a watcher's settings lacking any of it. The rehearsal server's `WATCHER_RUNS` is set by its pipeline (`none`, `plain`,
  `starter`; `matchday_command.WATCHER_RUNS`) from the step `start` to `watcher stop`, and is
  `none` before and after, while the tick writes the starting data and the reference: under
  `starter` every writing route and job entry refuses (409 `watcher-writes`), which stopped
  the morning's ticks of a `watcher-cloudflare` run on Fri 2026-12-25; `watcher stop` deploys
  the jobs again with `none` before the reference. Production's is derived from `DATA_WRITER`.
- **`PIPELINE=watcher`**: the job runs from the live image (`python -m src.watcher --instance
  statbotics-matchday-watcher`, `WATCHER_GRANT=none`) from the step `start`; the conductor cancels and runs it through the
  stretch without play and once for the restart. With no starter nothing is purged, and the
  prepared files are read at the bucket. Rule 6 (postings with the watcher stopped) is judged
  only with evidence that the watcher was stopped: the stretch's `stop` and `start` controls
  each answered 200. In `watcher-cloudflare` they are the starter's `POST /rehearsal/stop` and
  `/rehearsal/start`, sent 5 s after the stretch's edges by the conductor's clock; a 409 naming
  the starter's calendar time is asked again once that calendar has passed the edge, four
  tries in all, then the conductor stops (`matchday.control`).
- **`PIPELINE=watcher-cloudflare`**: at `deploy`, the watcher's image is built from
  `backend/Dockerfile.watcher` at the release live in production, with no Docker daemon
  (`watcher_image.py`: the commit's `backend/` from git, the packages for linux/amd64 by `uv`,
  layers appended by `crane`, pushed with registry credentials wrangler makes for each push),
  and the data address is attached to the site bucket. At `start` the starter is deployed with
  the run's plan (`matchday_watcher.py deploy`: watcher-starter/wrangler.toml with the image's
  digest in its `[[containers]]` entry, every setting as a variable, the sizes as
  `WATCHER_INSTANCE_TYPE` and `NIGHTLY_INSTANCE_TYPE`, `WATCHER_SETTING_NAMES` naming every
  container setting but the three the grant sets at each start (`WATCHER_GRANT`,
  `WATCHER_INSTANCE`, `WATCHER_DATA_URL`), its workers.dev address on for the conductor) and
  its secrets set from what the rehearsal holds: the stand-in's key
  (`TBA_AUTH_KEY`), the deploy token (`PURGE_TOKEN`), the rehearsal token, the R2 key and the
  row store's token, each piped from Google's secret store or the environment. The running
  instance, if any, is then stopped through `POST /rehearsal/restart`, so the grant starts one
  with the run's settings (a deploy does not replace a running instance). Once its secrets are
  set the deploy arms the grant (`POST /arm` at the workers.dev address, as production's deploy
  does, §1, "The writer switch"), so the first alarm does not wait for the cron.
- **Past seasons in the stand-in.** The stand-in serves past seasons' recordings beside the
  run's, for the watcher's past-season runs. `matchday.env`'s `MATCHDAY_PAST_SEASONS` names them
  (`2025`, or `none`); the rig passes each as `STAND_IN_PAST_RECORDINGS`, a required setting of
  the stand-in, checks at `checks` that each recording exists and reads it back with the other
  settings. A path of a past recording's season (`events/2025`, `districts/2025`, `event/2025…`,
  `district/2025…`) is answered from that recording alone, its final answer at every rehearsal
  time; every other path, TBA's team pages among them, from the run's recording; a path its
  recording lacks is answered 422 "not recorded" and listed, never looked for in the other. The
  health read names each recording. `make matchday-record-past SEASON=2025` makes a past season's
  recording from production's TBA cache archive `tba-cache/2025.tar.gz` (read by generation,
  never written) into the rehearsal bucket's `recordings/2025/`, the one destination it accepts,
  which the stand-in's account reads and the setup's emptying keeps; the inputs bucket
  `statbotics-matchday-inputs` is never written. Each answer is TBA's last 200 as the cache holds
  it, as JSON rather than TBA's bytes, dated by the archive's generation, with no answer time
  (the stand-in draws waits from the run's recording). Every path a past-season run's ingest asks
  that the archive lacks is asked of TBA (`TBA_AUTH_KEY` in the environment; without it nothing is
  written) and kept with TBA's status and bytes, one line each (`record-past: from TBA <path>
  <status>`): the tick asks an event's team list only where its filters need it, so production's
  archive of 2025 lacked 296 such paths (217 events' `teams/simple`, 27 events' four paths; Sat
  2026-12-26), and each stopped a past-season run over the stand-in. A past-season run over the
  stand-in leaves out its icons, as the nightly pass does there (no recording holds team media).
- **Three containers at once.** `make matchday-past-request YEAR=2025` adds a past-season request
  to the rehearsal's request list. Added a few minutes before 03:00 Pacific of the plan's watch
  day, the grant starts the run beside the watcher at once and the nightly pass beside both at
  03:00, once the watcher's freeze is read back done: a watcher, a nightly pass and a past-season
  run at once, with the run going on to its end and its peak memory at 6 GiB (its run line's
  `rss_peak_mb`, the grant's `past_done` line). Nothing in the grant serialises the three starts
  (`watcher-starter/test/past.test.ts`, "three containers at once").
- **The freeze's time** at production's size: `make freeze-measure DAY=2026-03-21` runs the real
  watcher over the whole 2026 recording (less the 17 events the stand-in cannot place) on this
  machine and prints the freeze's seconds, parts and bytes and how long a call held open for it
  would wait (Sat 2026-12-26: ask answered in 0.1 ms, freeze 0.92 s, 7.76 MB, a cycle 11.1 s,
  a held call up to 30.9 s against the grant's 10 s). It reaches nothing outside the machine.
- **Rule 4's reference.** After the day, `watcher stop` stops the watcher, so what it published
  is what is judged. `reference` puts the rehearsal's Google bucket back to the morning's start
  (`matchday.setup --google-only`: past seasons' tables alone, the R2 buckets untouched), then
  runs `python -m matchday.reference` as the fill job: the tick's own full cycle, twice, on the
  stand-in's final answers (the calendar clock stays at the plan's end, where the watcher's last
  cycles computed), its tables into the rehearsal's Google bucket, its prepared files into
  memory, no row sent. It compares the watcher's prepared files in the site bucket, through the
  watcher's index, with that publish's, with the contained equivalence test's exclusions (the
  tables, the home files' two stamps; one definition, `matchday.reference.prepared`), into
  `runs/{run}/prepared_files.txt`. The comparison then holds the row store to the reference's
  tables, and the report's rule 4 needs both equal. It adds about 15 minutes to a run (believed:
  two full cycles and two job starts, not yet timed) and well under a dollar (two full cycles of the fill job, about 10,000 reads of the site bucket and as
  many writes to the rehearsal's Google bucket).
- After the comparison, `watcher lines` copies the watcher's `seen.jsonl` and `written.jsonl`
  into the run (`python -m matchday.watcher_lines`, as the fill job).
- **The old fields left out** (`SEASON_WIDE_FIELDS=left_out`, from `matchday.env`'s
  `MATCHDAY_SEASON_WIDE_FIELDS`; §1, "The season-file ships"): the watcher, the rehearsal
  pipeline and the fill job's reference publish all write as production will after ship 3,
  so rule 4 compares files written alike, and a score writes its forced set alone (45 files
  and 60 writes for one qualification score of the recorded season, measured Fri 2026-12-25
  by `make season-file-volume` under the design's 45 and 64; 388 and 437 for a week-1 score).
- **On this machine, before a real run**: `make matchday-local DAY=2026-03-21 PIPELINE=watcher
  SEASON_WIDE_FIELDS=left_out` (and `=embedded`) runs the real watcher over the whole day,
  compares it with the tick's publish written under the same value and prints
  `season-figures: <n> publishes equal` and a `season-file:` line (render and upload seconds,
  files and rows a cycle and a score; `SEASON_WIDE_FIELDS` is refused without
  `PIPELINE=watcher`). `make season-file-volume DAY=2026-03-21` runs the real watcher under
  `left_out` at the design's four cases (one qualification score, a busy 30 s cycle, a busy
  five minutes, one week-1 score), a process each, and prints each case's files and writes
  against the design's (45 and 64, 91 and 117, 337 and 384, 388 and 437), failing when one is
  above. Both read `make matchday-fetch`'s folder and reach nothing outside the machine.
- **Nothing keeps running.** From the step `start` on, the command's end stops what it started,
  whether the run ends, fails or is interrupted (SIGINT, SIGTERM): the plain process's running
  executions cancelled (`deploy.sh matchday-watcher-stop`), or the starter and its container
  application deleted once it has stood down (`deploy.sh watcher-remove`; the image stays in the
  registry), after the
  stand-in is scaled to zero and even when that fails. Every run's starting data also begins
  by stopping whatever watcher an earlier run may have left, whatever its own pipeline.

`make matchday-watcher DAY=2026-03-21 COMMIT=<full commit>` deploys the containers' watcher
alone, with no run: the plan held at the window's start, the image at `COMMIT`, the data
address, the starter; it ends when the grant's `watcher/calendar.json` names a ready watcher
(the grant has had `GET /ready` answer 200), or after 15 minutes with the calendar's last
state; either way it then removes the starter and its container application. It needs `crane`, `uv`, `npx` and gcloud on the path, and `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and
`POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`.

`make matchday-calibrate DAY=2026-03-21` (needs `TBA_AUTH_KEY`) fetches 50 recorded paths
from The Blue Alliance again and compares each, byte for byte, with what the stand-in
serves after the day. It is done when the stand-in is extended or evidence disagrees
with it; nothing runs it on a schedule.

### The short measurement

`make matchday DAY=<day> PIPELINE=watcher-cloudflare SHORT=<plan> WATCHER_COMMIT=<full commit>`
runs the containers' watcher, its image built at `WATCHER_COMMIT`, through a short plan
(`matchday.plan.short_segments`): the day's window at rate 6 but for 48 real-pace minutes. The
conductor stops the watcher through their first 12 and restarts it at their 42nd, so the
watcher runs about 30 minutes of the chosen stretch at real pace and starts three times (the
starter's deploy, after the stopped stretch, the restart). `SHORT=busy` places the running
stretch on the day's densest 30 minutes of appearances; `SHORT=<UTC time>`
(`2026-03-07T14:03:00Z`) starts it there. The plan spans the whole window because the
conductor places every appearance of the day on the wall clock.

- **The volume hold first.** `checks` refuses a short plan until `python -m
  matchday.contained_watcher --day <day> --short <plan> --production … --season-wide-fields
  left_out` held the same plan for the watcher's code at `WATCHER_COMMIT`: it writes
  `held-short-<plan>-<tree>.json` beside `make matchday-fetch`'s folder, named by the git tree
  of `backend/src`, with each cycle's rows, files, purge addresses and requests and the
  stand-in's asks (median, 90th percentile, largest). A cycle past the purge bound fails the
  hold: 100 addresses, one purge request (Cloudflare takes at most 100 addresses a request
  below Enterprise, 800 a second on the free plan; the starter sends a longer list as several
  requests).
- **The day.** The conductor's execution runs asynchronously and is cancelled 3 minutes after
  the real pace, also when the command stops earlier. The reference and the comparison are not
  made (they compare at the plan's end), so rule 4 has no verdict; the watcher's lines are
  copied and the report runs.
- **What the first runs met** (Fri 2026-12-25). An instance went on running and billing 10.5
  and 15 minutes after `watcher-remove` deleted its application, so "nothing keeps running" is
  confirmed from Cloudflare's container analytics a quarter of an hour after a run, not from the
  removal's answer. `watcher-remove` now stands the starter down first, as production's way
  back does (§1, "The writer switch"): a `stand-down` request on the rehearsal's request list,
  then the deletion only once the grant's calendar, written after it, says `stood_down`; a
  starter whose grant cycles and does not stand down within 300 s is not removed and the step
  fails; one whose grant cannot answer (no script, no recent calendar) is deleted at once. The same runs met four
  `row-store-differs` 500s in the morning: the setup empties the row store's records but not
  the row store, which held the previous run's rows. The starting data now runs
  `matchday.row_store_empty` (as the fill job) right after the setup: every row of the seasons
  without tables and the teams deleted, each table checked empty, so the morning's first calls
  meet a row store that agrees with its records; the fill, which reconciles only seasons with
  tables, could not do it before the morning, when the current season has none. A plan that covers 03:00 Pacific of the
  rehearsal calendar starts the nightly pass. Its icons asked `/event/{key}/team_media`, which
  the recording lacks, and the conductor stopped ("asked a path it has not recorded"); week 1's
  first Saturday covers it, the recorded busy Saturday does not. The pass now leaves out its
  icons and its past season's recheck when TBA is the stand-in (`TBA_URL` not TBA's own),
  since no match day's recording holds team media or past seasons' paths. Every other path it
  asks is one `make matchday-record` records, and one the recording lacks still stops the
  conductor (`backend/tests/test_watcher_nightly_recorded.py`). Recording team media instead
  would need the recorder to fetch it and a new recording written to
  `statbotics-matchday-inputs` by an account that may write there, and would still leave the
  recheck asking past seasons.
- **The report's cycle lines.** For a `watcher-cloudflare` run the report adds the watcher's
  cycle lines from Sentry (`matchday.cycle_lines`), per start (a start is told by its cycle
  numbers and its rebuild's seconds): each step's seconds (asking, computing, finding changed
  rows, building them, rendering, handing over), rows and files, the rows writer's rows a
  second, and the peaks of the watcher's and the upload process's memory.

### The watcher's measurement in Cloudflare containers

`make watcher-measure` (needs `crane` on the path, `gcloud`,
`POPCORNPENGUINS_CLOUDFLARE_*` and `make matchday-fetch DAY=2026-03-21`'s folder) runs
`deploy.sh matchday-measure`: it builds the measurement image (`backend/watcher_measure/`)
with no Docker daemon, deploys the Worker and container application
`statbotics-matchday-measure` (`durable_object` scheduling policy, the size chosen at each
start), sets the Worker's secrets from the rehearsal's own (its R2 key, its row store token,
its stand-in's key), runs the measurement once per shape and writes each run's figures to
`docs/superpowers/research/2026-12-23-match-day-watcher/runs/`. Each run sends rows to the
rehearsal's row store, asks the rehearsal's stand-in and writes objects under `measure/` of
`statbotics-matchday-site`; so it is not run while `make matchday` runs. It then removes the
Worker, the container application, the image and every object under `measure/`, also when a
step fails; `make watcher-measure-remove` removes whatever is left. Both steps refuse any name
that is not the rehearsal's. The figures are read in
[the measurements](../../research/2026-12-23-match-day-watcher/measurements.md).

### The switch rehearsal

`make matchday-switch-rehearsal DAY=2026-03-21 [COMMIT=<commit>] [HANDOVER_COMMIT=<commit>]`
runs the writer switch (§1, "The writer switch") on the rehearsal's resources, with the
switch's own code: `writer_switch.Switch` and `CloudOps`, the adoption and return jobs,
`watcher_deploy.py`'s deploy, `handover_check.py` and `failure_check.py --judged-since`
(`switch_rehearsal.py`). Each is run with `--mode rehearsal`, in which exactly the names of
`backend/matchday/matchday.env` (and the rehearsal Worker's and Sentry DSN of
[ship.env](ship.env)) are allowed: the private bucket `statbotics-matchday-private`, the site
bucket `statbotics-matchday-site`, the Google bucket `statbotics-matchday`, the pipeline
`statbotics-matchday`, its account and its `matchday-*` secrets, the jobs
`statbotics-matchday-adopt` and `statbotics-matchday-return`, the starter
`statbotics-watcher-matchday`, the Worker `statbotics-api-worker-matchday` and the row store
address `MATCHDAY_ROW_STORE_URL`; there is no scheduler job. Any production name in that mode,
and any rehearsal name in the production mode (the roll's and the jobs' settings and secrets
included), is refused before anything is called. A rehearsal starter and its containers are
given the rehearsal's season, clock plan and stand-in, so each is a rehearsal process under the
backend's guards (`settings.rehearsal_problems`, the R2 guard). The first cycle's figures are
read in the rehearsal's Sentry project `statbotics-matchday`.

`WITHOUT_PLAY_AT=<UTC time>` runs a day without play, production's case for the switch: the
rehearsal clock is held at that moment (outside every watch window, such as
`2026-04-24T12:00:00Z`, between the season's last district events and its championship) for
the whole run, so the tick publishes and the watcher computes the
same moment. The moment must come after the season's first matches: the rehearsal's season
(2026) has no placeholder means, so a moment before any match fails the tick's full cycle
(`get_init_epa` divides by a score deviation of 0; seen with `2026-01-20T12:00:00Z`, Sun
2026-12-27). The watcher started for the switch's resync then stops by itself a cycle after its
index write; the run waits for that stop (the record stays a settled watcher), hands over with
no watcher running, and goes back. The checks that need a score (writes in flight at a read
again, a third cycle's index write, the hand-over's index write) print `not exercised`.

`make matchday-switch-rehearsal-end DAY=… TAGS=<tag,tag> [COMMIT=… HANDOVER_COMMIT=…]` runs
the end alone, for a run that stopped before its own (the network lost, the process killed):
the tick put back through the switch's way back with the rehearsal pipeline's clock, the
stand-in scaled to zero, the two jobs deleted, the named image tags deleted; nothing deployed.

`COMMIT` is the watcher's release (by default the last commit that changed `backend/`) and
`HANDOVER_COMMIT` the release deployed over it (by default `HEAD`); both hold the same
`backend/`, so the second is the first's code under another release, as a ship under the
watcher hands over. The plan is held at the day's window start while the tick publishes; the
parts are then deployed again with its clock moving from the switch's start, because
production's clock never stands still: a watcher writes the files that follow the clock every
cycle, while under a held clock it writes nothing over equal data, so no index write could show
and the switch could not settle. The day's first score comes 30 minutes of the rehearsal's clock
after the window's start (10 at its fast rate), after the first cycle, which computes the tick's
data. In order:

1. The checks, the isolation check, the plan, the stand-in, the pipeline, its jobs, both watcher
   images and the read-back, as `make matchday` does them.
2. The tick's publish: any watcher left stopped, the holder `none`, the setup as for the tick
   (nothing of a watcher kept: the adoption makes the watcher's state, as in production), the
   row store emptied, the conductor's morning and the fill. Nothing later deletes a record. Then
   the stand-in, the pipeline and its jobs deployed again with the clock moving.
3. The switch: `writer-switch-prepare` under `watcher`, the pipeline rolled with what the
   ship's roll would take (`WATCHER_RUNS=starter`), then `writer-switch`: the drain of the
   rehearsal's own executions, the adoption job, the holder `required`, the resync request,
   the starter deployed and armed, the first cycle, the watcher's judging starts, `settled`.
4. The watcher through three cycles. Over equal data the switch's own resync meets no write in
   flight, so once a cycle's line names 20 files waiting (the day's first scores), a resync is
   asked as `make reprocess-curr-year` asks it under a settled watcher (`writer_switch.request`),
   at most three times, and the next cycle lines are read for the read again's wait
   (`read_again_s`). Then `starter-deploy` at `HANDOVER_COMMIT` and `handover-check`, then the
   second watcher through two cycles.
5. The way back as a ship under `tick` takes it: the stand-down, the starter removed, the
   return job, the holder `none`, the roll with `WATCHER_RUNS=none`, the full cycle,
   `settled`; then one tick at the pipeline and its failure check.

What it asserts, one line each (`check: <name>: ok|FAILED|not exercised`), and the command
fails on any `FAILED`: every step of the record inside the bound the step before set; the gap
without a writer, from the record at `drained` to the first cycle's line, printed beside the
design's 545 to 570 s; no `watcher-lease-lost` in `failures/watcher.json` at the switch's end,
after cycle 3 and before the way back; `manifest.bin` in the site bucket written between the
drain and the way back; no row sent by the first cycle (`rows_upserted` and `rows_written` of
its line); the switch settled before the first cycle that saw a change at TBA, as an offseason
switch over equal data must; a read again that waited for writes in flight (`read_again_s`
above 0); a settled tick whose next tick, waited for up to the tick's deadline, leaves the
failure check at 200. It also asserts what the review of pull request 214 asks of an adoption
followed by first cycles: cycles 1 to 3 without a lease lost and an index write at or after
cycle 3; at `settled`, the grant's holder that watcher, its record free of a lease lost and an index write
made; the hand-over's watcher writing the index; the drain's wait before the resync's read
again (`read_again_s` on the cycle line). The review's cases a run on real R2 cannot make (a
window close with rows in flight, a freeze after a right regained, an index put applied whose
answer is lost, a successor after a lease lost) print `not exercised`, each held by a contained
test.

Whatever the outcome (an interruption included), its end cancels any running execution of the
jobs it ran, puts the tick back when the record is not a settled tick (the way back, as a ship
under `tick`), scales the stand-in to zero, prints each Cloud Run job's seconds and deletes the
adoption and return jobs and every watcher image tag the run pushed.
The rehearsal's buckets keep what the run wrote, as after every rehearsal run; the next run's
setup empties them.
