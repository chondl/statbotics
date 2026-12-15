# Staging — connection & ops

STATUS: LIVE — FULL MIGRATION STACK (verified 2026-07-10)

A full staging instance of statbotics on GCP project `statbotics-staging`, fronted
by Cloudflare. As of 2026-07-10 it runs the **entire migration stack live**:
state-snapshot pipeline, DuckDB-over-Parquet `/v3` serving (`API_BACKEND=duckdb`),
single-manifest blob+Parquet publishing, blob GC, and all track fixes. The DB
stays connected (written each cycle; fallback). This is the operational quick
reference; the running log, cost, teardown, and merge SHAs are in
`docs/superpowers/status/staging.md`. The reproducible build is in
`docs/superpowers/rig/deploy/` (`deploy.sh` + `DEPLOY.md`).

Deployed branch `staging` head `a4a9c8a` (was `eebb3e8`; + quality/perf fixes —
match-from-event-blob, team event-wave decouple, /teams-2021 guard, match
NaN→N/A, 2015 elim-winner derivation; see staging.md). Live revisions: api
`statbotics-api-00010-ln6` (2 vCPU / 8Gi, `API_BACKEND=duckdb`), web
`statbotics-web-00009-jv8`. The CF blob worker now edge-caches `manifest.json`
(~60s) while rewriting its client `Cache-Control` back to `max-age=60`.

## Endpoints

| Component | URL |
|-----------|-----|
| Static site (PRIMARY) | https://statbotics.popcornpenguins.com (assets-only Worker `statbotics-site`, through a Worker route; `make site-route-show`) |
| Static site, preview | https://preview-statbotics.popcornpenguins.com (always the latest upload) |
| Prepared files | https://data-statbotics.popcornpenguins.com (R2 bucket `statbotics-site`; `/manifest.bin`) |
| Backend API (PRIMARY) | https://api-statbotics.popcornpenguins.com |
| Legacy site | https://statbotics.iterativerefinement.com (301 → primary since 2026-08-29) |
| Legacy API alias | https://api-statbotics.iterativerefinement.com (kept for clients that don't follow redirects) |
| Old prepared-file address | https://blobs-statbotics.popcornpenguins.com (Worker `statbotics-blob-proxy` over the public bucket; kept for old open tabs and other readers) |
| Public bucket | https://storage.googleapis.com/statbotics-staging-site (`/manifest.json`) |
| Backend (direct run.app) | https://statbotics-api-630091002690.us-central1.run.app |
| The site's server (direct run.app; unused, the way back) | https://statbotics-web-pp-630091002690.us-central1.run.app |

Health: `curl https://api-statbotics.popcornpenguins.com/info`.

## Project / naming

- Project: `statbotics-staging` (always pass `--project=statbotics-staging`).
- Region: `us-central1`.
- Cloud SQL: **none** — deleted 2026-07-27 (DB retirement Phase 4). Final dump
  at `gs://statbotics-staging-db-final-export/` (private).
- Bucket: `statbotics-staging-site` (public read).
- Cloud Run: `statbotics-api` (2 vCPU / 8Gi, the mirror's server),
  `statbotics-web-pp` (the site's server: unused, keeps its last image as the
  way back, [DEPLOY.md §10](deploy/DEPLOY.md#10-static-site); the old
  `statbotics-web` was deleted 2026-08-29 with the domain migration); jobs
  `statbotics-seed` (db-less stand-up, created on demand by `deploy.sh seed`),
  transient `statbotics-reprocess-{year}` jobs from `make reprocess-year`.
- Scheduler: `statbotics-update` (every five minutes), `statbotics-gc` (daily 04:30 UTC,
  v2/ GC), `statbotics-tba-sweep` (daily 05:30 UTC), `statbotics-refresh-teams`
  (daily 06:30 UTC), `statbotics-update-icons` (daily 07:30 UTC, the live seasons'
  icon files). How the tick drives EPA recompute (the read-triggered ping is
  legacy, sent only by the site's server): [DATA-REFRESH.md](DATA-REFRESH.md).
- Cloudflare: the static site `statbotics-site` (assets-only Worker) and the
  R2 bucket `statbotics-site`, both in the Popcorn Penguins account.

## Full-stack env vars (backend `statbotics-api`)

- `API_BACKEND=duckdb` — `/v3` public API serves from DuckDB-over-Parquet
  (`src/api/backend.py` imports read fns from `src.db_duckdb`). **This is the
  deployed default and now the only option** — leaving it unset would select
  relational-DB serving against a database that no longer exists.
- Snapshot + Parquet publishing are **on by default in the code** (no flag). Each
  cycle writes `state/snapshot.{year}` and folds current-year Parquet into the
  single manifest write.
- **There is no database, and no flag for not having one.** The backend
  constructs no engine or session and serves `/v3`+`/v3/site` purely from
  Parquet + the snapshot — unconditionally. The `DISABLE_DB` flag that used to
  select this was deleted on 2026-07-27 once it had exactly one legal value;
  don't reintroduce it. Health signal: the failure check (`make failure-check`,
  [DATA-REFRESH.md §9](DATA-REFRESH.md#9-how-failures-are-seen)) answers 200; a
  cycle that finds no prior seasons' `team_years` Parquet to seed EPA from
  records `read-failed` for its season (the historical Parquet backfill is
  intact: 144 objects, 24 years × 6 tables).

## Historical Parquet + hist blobs (pipeline-owned)

DuckDB serves `/v3` for a year from `parquet/{year}/*.parquet`; historical
pages read `hist/{epoch}/…` blobs. Since DB retirement Phase 3 the pipeline
emits both for every past year it processes: `process_year` runs
`write_parquet`, then `year_epoch.publish_past_year`, which publishes the
year's hist blobs under its per-year year epoch (a changed page moves the
whole year to a new epoch). The trailing year (`CURR_YEAR − 1`) is the
exception while its trailing window is open (until Dec 28 00:00
America/Los_Angeles): it is a live year and publishes versioned blobs and
Parquet through the manifest, with no hist blobs, until window close retires
it. See [DATA-REFRESH.md §3](DATA-REFRESH.md#3-when-it-runs--the-tick-the-legacy-ping-one-gate).
The one-off DB-reading scripts (`backfill_parquet.py`, `backfill_blobs.py`)
and their jobs are retired.
Rebuild one year with `make reprocess-year YEAR=…`; full history via a
db-less `reset_all_years` — see
[historical-backfill.md](../deliverables/historical-backfill.md).
- Cloudflare Workers: `statbotics-proxy` + `statbotics-blob-proxy`, in TWO
  accounts. PRIMARY zone `popcornpenguins.com`: the site's address routes to
  `statbotics-site` (no script runs), the API address to `statbotics-proxy`,
  the old prepared-file address to `statbotics-blob-proxy`;
  `preview-statbotics` and `data-statbotics` are custom domains with no
  Worker route. Legacy zone `iterativerefinement.com` 301s its site hostname
  to the primary and proxies its api-/blobs- hostnames to the same shared
  backend/bucket.

## Secrets

- Environment variables only: the deploy tooling reads each secret exclusively
  from its environment variable, injected from the operator's Keychain-backed
  environment. Home-directory secret files are fully retired. The variable
  table is in [DEPLOY.md](deploy/DEPLOY.md) §9.
- Secret Manager: `tba-auth-key`, `r2-access-key-id`, `r2-secret-access-key`.
  (`db-password` was deleted with Cloud SQL on 2026-07-27.)
- The backend gets `TBA_AUTH_KEY` (from `tba-auth-key`) and, with the R2
  mirror on, `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY`. Never echo them.
- `make ship` uploads the static site with `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`
  and `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` from the environment.

## Common operations

Deploy after a code change on branch `cph-staging`: `make ship` from
`docs/superpowers/rig/deploy/` (backend image, the mirror's server, and the
static site, always together), then `make ship-check`. Never hand-roll
`gcloud builds submit` / `gcloud run deploy` / `wrangler deploy`; the
checklist is [DEPLOY.md §2](deploy/DEPLOY.md#2-mandatory-pre-deploy-checklist).

Re-seed (schema + full current-year build + trailing partial cycle):
```bash
docs/superpowers/rig/deploy/deploy.sh seed
```

Trigger an update cycle manually:
```bash
curl https://statbotics-api-630091002690.us-central1.run.app/v3/data/update_curr_year   # ~62-76s, manifest advances
```

Logs:
```bash
gcloud --project=statbotics-staging logging read \
  'resource.type=cloud_run_revision AND resource.labels.service_name=statbotics-api' --limit=50
```

Smoke test:
```bash
python3 docs/superpowers/rig/smoke/smoke.py \
  --base-url https://statbotics-api-630091002690.us-central1.run.app \
  --data-url https://statbotics-api-630091002690.us-central1.run.app \
  --gcs https://storage.googleapis.com --bucket statbotics-staging-site --year 2026
```
Point `--base-url` at the run.app URL (Cloudflare's WAF 403s urllib's default
User-Agent). 9/9 pass; `--run-update` is 9/10 (check-5 client 60s timeout only —
the cycle takes ~62-76s but completes and the manifest advances).

## Gotchas

- **Backend needs ≥8Gi for a full-stack cycle** (2 vCPU — Cloud Run requires ≥2
  vCPU at 8Gi). The stack runs the ETL cycle *inside* the serving container
  (scheduler → `/v3/site/update_curr_year` backgrounds it), and EPA replay +
  cycle-start deepcopy + 24 MB snapshot serialize + Parquet serialize + the DuckDB
  Parquet cache OOM at 2Gi (peak 2055 MiB) **and** 4Gi (peak 4166 MiB). 8Gi clears
  it (cycle ~139 s). (Pre-stack the plain cycle fit in 2Gi; the snapshot+Parquet
  additions are what pushed it over.) `deploy.sh` `API_MEMORY`/`API_CPU` = 8Gi/2.
- **Manifest 60 s Cache-Control races tight read-modify-write loops.** The manifest
  carries `Cache-Control: public, max-age=60`. Anything that does many rapid
  read-manifest → add-ref → write-manifest cycles (e.g. a naive per-year Parquet
  backfill) reads stale copies and clobbers its own additions. Do a **single
  terminal manifest write** (the pipeline already writes it once per cycle, and
  its per-year historical cadence is minutes, so it never hits this).
- **Cloudflare Host rewrite is required** — a plain proxied CNAME to run.app 404s
  (Cloud Run routes by Host). The `statbotics-proxy` Worker rewrites Host to the
  run.app origin. run.app hostnames are stable across revisions.
- **Fresh-seed teams/all**: create_all needs `import src.db.models` first; the
  first full build renders `teams/all` empty (Team rows inserted in
  post_process), so the seed appends a partial cycle. Handled by the seed job.
