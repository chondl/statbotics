# Statbotics staging mirror — operational targets.
#
# Codifies the deterministic steps to build, deploy, and rebuild data on the
# staging mirror (PRIMARY domain statbotics.popcornpenguins.com; the legacy
# statbotics.iterativerefinement.com 301s there, while its api- hostname
# stays up for legacy clients) so they don't have to be remembered
# or re-derived. Wraps deploy.sh for build/deploy and adds targeted
# data-rebuild + operational targets.
#
# Architecture + first-time setup:  see DEPLOY.md
# Full-history rebuild + reseed:     see ../../deliverables/historical-backfill.md
# What "offseason" means in the app: see DEPLOY.md (§4)
#
# Prereqs: gcloud auth (chondl@gmail.com), ADC present. Secrets come ONLY from
# environment variables ($TBA_AUTH_KEY etc. — see deploy.sh header), injected
# from the operator's Keychain-backed environment; there are no secret files.
# All vars below can be overridden on the command line, e.g. `make deploy REGION=us-east1`.
#
# ============================================================================
#  THERE IS EXACTLY ONE WAY TO DEPLOY:  make ship
# ============================================================================
#  Do not hand-roll `gcloud builds submit` / `gcloud run deploy`. Do not build
#  or deploy one half "because only the backend changed". Do not reach for
#  build-api/deploy-api/ship-site directly — they are GUARDED and refuse to
#  run without ALLOW_PARTIAL=1 (see require-ship below).
#
#  Why this is a hard rule and not a preference: partial and hand-rolled
#  deploys are how production silently drifts from branch history. An
#  image-only `gcloud run deploy` typed by hand also drops env/secrets that
#  `make deploy` preserves. Reasoning "the frontend didn't change, so I'll
#  skip it" is exactly the judgment call this rule exists to remove — it is
#  cheap to rebuild an unchanged image and expensive to be wrong.
#
#  Deliberate config-only changes to a live service (e.g. the 2026-08-29
#  BACKEND_URL repoint) use `gcloud run services update --update-env-vars`,
#  never `gcloud run deploy`.
#
#  If you genuinely need a partial deploy, you must opt in explicitly and say
#  why:  make deploy-api ALLOW_PARTIAL=1
# ============================================================================
#
# Common flows:
#   make ship                      # THE deploy path: build both halves, roll, upload, then the three checks
#   make failure-check             # is every scheduled source running and not failing?
#   make reprocess-curr-year       # re-ingest current year (picks up new offseason events)
#   make reprocess-year YEAR=2025  # re-ingest one past year (process+parquet+site blobs under its year epoch)
#   make verify-trailing YEAR=2026 EVENT=2026mmr  # trailing state + one event's file vs API (read-only)
#   make verify-event EVENT=2026iri
#   make smoke

# DANGER — never dry-run with `make -n` here: with .ONESHELL, any recipe that
# mentions $(MAKE) is EXECUTED in full even under -n. (This bit us on
# 2026-07-21: an intended dry run cleared+reprocessed 2025.) No recipe uses
# $(MAKE) anymore — resume-cron is inlined in reprocess-year, which ALSO fixes
# a second bug: $(MAKE) submakes do not inherit -f, so the chained resume
# silently failed and left all four schedulers paused. Keep it that way.
SHELL := /bin/bash
.ONESHELL:

# ------------------------------- CONFIG (mirrors deploy.sh) -------------------
PROJECT_ID   ?= statbotics-staging
REGION       ?= us-central1
AR_REPO      ?= statbotics
API_SERVICE  ?= statbotics-api
BUCKET_NAME  ?= statbotics-staging-site
# PRIMARY domains (zone popcornpenguins.com); the LEGACY_* hostnames on
# iterativerefinement.com stay up for legacy clients (the API proxy, and the
# site's hostname 301s to the primary).
API_DOMAIN   ?= api-statbotics.popcornpenguins.com
FRONTEND_DOMAIN ?= statbotics.popcornpenguins.com
LEGACY_API_DOMAIN      ?= api-statbotics.iterativerefinement.com
LEGACY_FRONTEND_DOMAIN ?= statbotics.iterativerefinement.com
API_MEMORY   ?= 8Gi
API_CPU      ?= 2
# The R2 buckets: the site's prepared files (R2_BUCKET) and the private bucket
# (R2_PRIVATE_BUCKET, from ship.env). The server and its jobs reach them with
# the R2 key in Secret Manager; the rig with the Cloudflare token.
R2_ACCOUNT_ID ?= $(POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)
R2_BUCKET    ?= statbotics-site
R2_KEY_ID_SECRET ?= r2-access-key-id
ROW_STORE_TOKEN_SECRET ?= row-store-token
R2_SECRET_SECRET ?= r2-secret-access-key
RIG_DIR      := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
DEPLOY_SH    := $(RIG_DIR)/deploy.sh
BILLING_ACCT ?= 01DAA6_73BA7B_54EFE1
BILLING_TABLE ?= $(PROJECT_ID).billing_export.gcp_billing_export_v1_$(BILLING_ACCT)

# The rig settings file (no secrets): the Sentry addresses, the private bucket,
# the build archives. A command-line value overrides it.
include $(RIG_DIR)/ship.env

# Cloudflare's interface (tests point it at a local fake).
CF_API       ?= https://api.cloudflare.com/client/v4
# R2's S3 interface, through which the rig makes its conditional writes (the switch record, the
# request list, the judging starts), signed with the S3 key r2_api.py derives from the
# Cloudflare token in memory; the v4 interface ignores conditions (tests point it at a local fake).
R2_S3        ?= https://$(R2_ACCOUNT_ID).r2.cloudflarestorage.com
# The production starter's workers.dev address, where every starter deploy asks its arm
# (watcher_deploy.py arm_starter; tests point it at a local fake).
WORKERS_DEV  ?= https://{starter}.{subdomain}.workers.dev

# Build/deploy from the repository root checkout, which since 2026-07-20 IS the
# `cph-staging` branch (the deployed fork line) — the former dedicated worktree
# at .worktrees/cph-staging was retired when cph-staging became the primary
# checkout. MAIN_DIR is 4 up from here. The check-deploy-src guard (below)
# refuses to build if the checkout is on another branch or has uncommitted
# backend/frontend changes. DEPLOY_DIR may be overridden to another checkout,
# but the guard still requires it to be a clean cph-staging checkout.
MAIN_DIR     ?= $(abspath $(RIG_DIR)/../../../..)
DEPLOY_DIR   ?= $(MAIN_DIR)
BACKEND_DIR  ?= $(DEPLOY_DIR)/backend
# The match-day rehearsal's names (the rehearsal Worker's ship steps and matchday.mk read them),
# in the backend so the image holds the same file.
include $(MAIN_DIR)/backend/matchday/matchday.env
FRONTEND_DIR ?= $(DEPLOY_DIR)/frontend
SMOKE        ?= $(MAIN_DIR)/docs/superpowers/rig/smoke/smoke.py

IMAGE_API    := $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(AR_REPO)/$(API_SERVICE):latest
GC           := gcloud --project $(PROJECT_ID)
API_URL      := https://$(API_DOMAIN)

# The release: the commit DEPLOY_DIR is at, read once (F12.1).
RELEASE      := $(shell git -C $(DEPLOY_DIR) rev-parse HEAD)
RELEASE12    := $(shell printf '%.12s' '$(RELEASE)')

# The sources table (backend/src/failures/sources.json) names the five
# scheduled jobs; `schedule`, `pause-cron`, `resume-cron`, `reprocess-year` and
# `run-job` take the names from it.
SOURCES_JSON := $(MAIN_DIR)/backend/src/failures/sources.json
SCHED_JOBS   := $(shell python3 -c 'import json,sys; print(" ".join(s["job"] for s in json.load(open(sys.argv[1]))["sources"] if s["job"]))' $(SOURCES_JSON))

# The rig's scripts.
SENTRY_REPORT = python3 $(RIG_DIR)/sentry_report.py
FAILURE_CHECK = python3 $(RIG_DIR)/failure_check.py
PRIVATE_ARGS  = --bucket $(R2_PRIVATE_BUCKET) --api $(CF_API) --s3 $(R2_S3)

.DEFAULT_GOAL := help

# --------------------------------- BUILD -------------------------------------
# Deploys must build exactly what the cph-staging branch records: refuse to
# build from another branch or with uncommitted backend/frontend changes, so
# production can never silently drift from the branch history (every change
# ships via a PR to cph-staging first).
.PHONY: check-deploy-src
check-deploy-src:
	@branch=$$(git -C $(DEPLOY_DIR) branch --show-current); \
	if [ "$$branch" != "cph-staging" ]; then \
	  echo "ERROR: DEPLOY_DIR ($(DEPLOY_DIR)) is on branch '$$branch', not cph-staging."; \
	  echo "Deploys build only from a clean cph-staging checkout (production == branch history, always)."; \
	  exit 1; \
	fi; \
	dirty=$$(git -C $(DEPLOY_DIR) status --porcelain -- backend frontend api-worker docs/superpowers/rig/deploy/proxy); \
	if [ -n "$$dirty" ]; then \
	  echo "ERROR: uncommitted backend/, frontend/, api-worker/ or docs/superpowers/rig/deploy/proxy/ changes in $(DEPLOY_DIR) — land them via a PR to cph-staging before shipping:"; \
	  echo "$$dirty"; \
	  exit 1; \
	fi

# The partial-flow guard. `make ship` runs its steps itself (below); the
# component targets that do one of them refuse to run without a conscious
# ALLOW_PARTIAL=1 on the command line.
#
# This deliberately blocks the "only the backend changed, so I'll just roll the
# api" shortcut. Rebuilding an unchanged image is nearly free; shipping half a
# revision pair, or hand-rolling the gcloud call and dropping env/secrets, is
# not.
.PHONY: require-ship
require-ship:
	@test -n "$(ALLOW_PARTIAL)" || { \
	  echo "ERROR: '$(MAKECMDGOALS)' is a PARTIAL deploy step — use 'make ship'."; \
	  echo ""; \
	  echo "  make ship   builds the backend image and the site's export, rolls the"; \
	  echo "              backend and uploads the site, which is the"; \
	  echo "              only sanctioned way to deploy this mirror. Partial and"; \
	  echo "              hand-rolled deploys are how production drifts from branch"; \
	  echo "              history. See DEPLOY.md section 1."; \
	  echo ""; \
	  echo "  If you really mean a partial deploy, opt in explicitly:"; \
	  echo "      make $(MAKECMDGOALS) ALLOW_PARTIAL=1"; \
	  exit 1; \
	}

# The steps of `make ship`, each one command (interfaces 7.2).
BUILD_API_CMD = $(GC) builds submit --tag $(IMAGE_API) --timeout=1200 $(BACKEND_DIR)
SETTINGS_CHECK = python3 $(RIG_DIR)/settings_check.py --service $(API_SERVICE) --region $(REGION) \
  --project $(PROJECT_ID) --backend-dir $(BACKEND_DIR)
# The export step first installs the site's packages from the lockfile: yarn
# compares node_modules/.yarn-integrity with yarn.lock and installs only when
# they differ (an up-to-date checkout costs a tenth of a second and no
# request), so a checkout pulled after a package was added ships without a
# hand-run `yarn install`. Its cache folder is its own, not yarn's shared
# default (DEPLOY.md §1).
SHIP_YARN_CACHE ?= $(HOME)/.cache/statbotics-ship-yarn
EXPORT_CMD = cd $(FRONTEND_DIR) && yarn install --frozen-lockfile --non-interactive \
  --cache-folder $(SHIP_YARN_CACHE) && BACKEND_URL=https://$(API_DOMAIN)/v3/site \
  BUCKET_URL=https://$(DATA_DOMAIN) PROD=True RELEASE_COMMIT=$(RELEASE) \
  SENTRY_DSN=$(SENTRY_DSN_PAGES) SENTRY_REPORT_SHARE=$(SENTRY_REPORT_SHARE) \
  NODE_OPTIONS=--max_old_space_size=3072 yarn export
# The row store's send budget follows the routing switch (DEPLOY.md §3, "The row store"):
# ship.env's ROW_STORE_SEND_BUDGET_S_PROXY while the server answers API clients, its
# ROW_STORE_SEND_BUDGET_S_API_WORKER once the API Worker does; empty for any other value of
# the switch, which the ship refuses. The roll and every job are given it.
# Where the server and its jobs keep the row store's last-sent records and ledger: Google's
# storage, as the tick always has (`ROW_STORE_RECORDS`, required with no default; the
# watcher's are in R2). The roll and every job are given it.
ROW_STORE_RECORDS = google
# Where a watcher runs, the server's setting WATCHER_RUNS, derived from the writer switch
# DATA_WRITER in ship.env here and nowhere else (the watcher-in-production plan, interface 1):
# none while the tick writes, starter once the watcher does, which turns on the server's refusal
# of every writing entry point. Empty for any other value, which the ship refuses. The roll and
# every job are given it.
WATCHER_RUNS = $(if $(filter tick,$(DATA_WRITER)),none,$(if $(filter watcher,$(DATA_WRITER)),starter))
ROW_STORE_SEND_BUDGET_S = $(if $(filter statbotics-proxy,$(API_ADDRESSES_SERVED_BY)),$(ROW_STORE_SEND_BUDGET_S_PROXY),$(if $(filter statbotics-api-worker,$(API_ADDRESSES_SERVED_BY)),$(ROW_STORE_SEND_BUDGET_S_API_WORKER)))
# The roll sets exactly the names `python3 -m src.settings --list roll` prints
# (SET_BY_ROLL, then ROLL_TUNABLES: the API latency lines' settings, the run
# lines' progress ceiling and the row store's batch and pause, from ship.env, and
# WATCHER_RUNS, derived from DATA_WRITER) and keeps every other setting the service holds.
ROLL_ENV = RELEASE_COMMIT=$(RELEASE),SENTRY_DSN=$(SENTRY_DSN_SERVER),R2_PRIVATE_BUCKET=$(R2_PRIVATE_BUCKET),ROW_STORE_URL=$(ROW_STORE_URL),BACKEND_URL=$$server_url,ROW_STORE_SEND_BUDGET_S=$(ROW_STORE_SEND_BUDGET_S),ROW_STORE_RECORDS=$(ROW_STORE_RECORDS),API_SLOW_S=$(API_SLOW_S),API_SUMMARY_S=$(API_SUMMARY_S),API_STALL_S=$(API_STALL_S),API_LINES_PER_DAY=$(API_LINES_PER_DAY),API_STALLS_PER_DAY=$(API_STALLS_PER_DAY),RUN_PROGRESS_LINES_PER_DAY=$(RUN_PROGRESS_LINES_PER_DAY),ROW_STORE_BATCH_ROWS=$(ROW_STORE_BATCH_ROWS),ROW_STORE_PAUSE_S=$(ROW_STORE_PAUSE_S),WATCHER_RUNS=$(WATCHER_RUNS)
# The secrets the roll attaches (`--list roll-secrets`; a test compares them):
# the row store's token, from Google's secret store.
ROLL_SECRETS = ROW_STORE_TOKEN=$(ROW_STORE_TOKEN_SECRET):latest
# The server's own run.app address (interfaces 16.9), read from the service where a command
# needs it; empty is a failure naming the service. The roll sets BACKEND_URL to it, so the
# pipeline's own calls reach the server whichever Worker answers the API addresses.
SERVER_URL_READ = $(GC) run services describe $(API_SERVICE) --region $(REGION) --format="value(status.url)"
SERVER_URL_REQUIRE = { test -n "$$server_url" || { echo "ERROR: no run.app address read for $(API_SERVICE)" >&2; exit 1; }; }
# The roll's WATCHER_RUNS is read from the switch record after writer-switch-prepare
# (`writer_switch.py --roll-runs`): DATA_WRITER's value, except that on the way back (tick
# declared, the record still a watcher) the refusal stays on until writer-switch's own roll, after
# the starter is removed.
ROLL_ENV_READ = $(subst WATCHER_RUNS=$(WATCHER_RUNS),WATCHER_RUNS=$$runs,$(ROLL_ENV))
ROLL_CMD = server_url=$$($(SERVER_URL_READ)) && $(SERVER_URL_REQUIRE) \
  && runs=$$($(WRITER_SWITCH_PY) $(PRIVATE_ARGS) --data-writer $(DATA_WRITER) --roll-runs) \
  && { test -n "$$runs" || { echo "ERROR: no WATCHER_RUNS read from the switch record" >&2; exit 1; }; } \
  && echo "roll: WATCHER_RUNS=$$runs (the switch record)" \
  && $(GC) run services update $(API_SERVICE) --region $(REGION) --image $(IMAGE_API) \
  --update-env-vars "$(ROLL_ENV_READ)" --update-secrets "$(ROLL_SECRETS)"
ARCHIVE_ARGS = --archive $(SITE_ARCHIVE) --write-also "$(SITE_ARCHIVE_ALSO)"
ARCHIVE_CHECK_CMD = $(SITE_STATIC) check $(ARCHIVE_ARGS)
# The two-step upload (DEPLOY.md §10): step one's version serves the live build's pages
# with every retained build's files and the new build's; files-check asks the new build's
# files at the site until they are served; only then does step two upload the new pages.
STEP_ONE_DIR = $(FRONTEND_DIR)/out-step-one
# The one compatibility date every Worker the rig uploads runs at: the release's
# api-worker/wrangler.toml's, the date the API Worker's and the proxies' tests run at
# (compatibility_date.py; deploy.sh names it in each proxy's upload). The ship refuses to
# start without it.
WORKER_COMPATIBILITY_DATE = $(shell python3 $(RIG_DIR)/compatibility_date.py $(DEPLOY_DIR)/api-worker/wrangler.toml)
SITE_DEPLOY = cd $(FRONTEND_DIR) && CLOUDFLARE_API_TOKEN="$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" \
  CLOUDFLARE_ACCOUNT_ID="$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID" \
  $(WRANGLER) deploy --name $(SITE_WORKER) --domain $(PREVIEW_DOMAIN) --compatibility-date $(WORKER_COMPATIBILITY_DATE) --assets
UPLOAD_FILES_CMD = $(SITE_STATIC) stage $(ARCHIVE_ARGS) $(FRONTEND_DIR)/out \
  && $(SITE_STATIC) step-one --archive $(SITE_ARCHIVE) --site https://$(SITE_DOMAIN) $(FRONTEND_DIR)/out $(STEP_ONE_DIR) \
  && $(SITE_DEPLOY) $(STEP_ONE_DIR)
FILES_CHECK_CMD = python3 -u $(RIG_DIR)/ship_check.py --site https://$(SITE_DOMAIN) --api-host $(API_DOMAIN) \
  --new-files $(FRONTEND_DIR)/out
UPLOAD_PAGES_CMD = $(SITE_DEPLOY) $(FRONTEND_DIR)/out \
  && $(SITE_STATIC) shipped $(ARCHIVE_ARGS) --commit $(RELEASE) $(FRONTEND_DIR)/out \
  && rm -rf $(STEP_ONE_DIR)
# Unbuffered (-u), so the ship log shows each line as it happens, the bounded waits included.
SHIP_CHECK_CMD = python3 -u $(RIG_DIR)/ship_check.py --site https://$(SITE_DOMAIN) \
  --api-host $(API_DOMAIN) --data-url https://$(DATA_DOMAIN) --archive $(SITE_ARCHIVE) --workers
CHECK_PREPARED_CMD = python3 -u $(RIG_DIR)/check_prepared.py --data-url https://$(DATA_DOMAIN) --curr $(CURR_YEAR)
# The files a release's pages read first that an earlier release's writers and fill write,
# checked by the release's own declared list before anything changes (DEPLOY.md §1, "The
# season-file ships"): until the fill's marker their past seasons are not required, so ship
# 1 passes; ship 2's list drops `until_marker`, so ship 2 stops here while any is missing.
PAGES_READ_FIRST = season_figures/{year} team_figures/{year}.part={start}
PAGES_PRECONDITION_CMD = $(CHECK_PREPARED_CMD) $(foreach p,$(PAGES_READ_FIRST),--only $(p))
SENTRY_RUN = $(SENTRY_REPORT) run --dsn "$(SENTRY_DSN_SERVER)" --release $(RELEASE)
SHIP_LOG_DIR ?= $(RIG_DIR)/ship-logs

# The API Worker (api-worker/, DEPLOY.md §6): its packages installed from its lockfile,
# then `wrangler deploy` with the wrangler its lockfile pins, the release, the server
# project's reporting address and the test address as --var. Every wrangler call
# on the primary account sets the unprefixed names from the primary account's on its
# own command: in this repository the unprefixed names are the legacy account's.
API_WORKER_DIR = $(DEPLOY_DIR)/api-worker
API_WORKER_WRANGLER = yarn --cwd $(API_WORKER_DIR) -s wrangler
PRIMARY_CF = CLOUDFLARE_API_TOKEN="$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" \
  CLOUDFLARE_ACCOUNT_ID="$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
API_WORKER_DEPS_CMD = yarn --cwd $(API_WORKER_DIR) install --frozen-lockfile --non-interactive \
  --cache-folder $(SHIP_YARN_CACHE)
# Phase 2 adds the limits' switch (LIMITS_ACT of ship.env) and the server's own run.app
# address (SERVER_ORIGIN, read from the service here), which the API Worker asks again when
# a copy's answer differs from the server's. The match-day watcher adds the row store's holder
# check, ROW_STORE_HOLDER: the switch record's holder (`writer_switch.py --holder`), `none` (the
# tick sends no holder) until the writer switch's step `holder`, `required` while a watcher may
# send rows, and `none` again only after the way back has removed the starter.
DEPLOY_API_WORKER_CMD = origin=$$($(GC) run services describe $(API_SERVICE) --region $(REGION) \
  --format="value(status.url)") && { test -n "$$origin" || { echo "ERROR: no run.app address read for $(API_SERVICE)" >&2; \
  exit 1; }; } && holder=$$($(WRITER_SWITCH_PY) $(PRIVATE_ARGS) --holder) \
  && { test -n "$$holder" || { echo "ERROR: no holder read from the switch record" >&2; exit 1; }; } \
  && echo "deploy-api-worker: ROW_STORE_HOLDER=$$holder (the switch record)" \
  && $(PRIMARY_CF) $(API_WORKER_WRANGLER) deploy --compatibility-date $(WORKER_COMPATIBILITY_DATE) \
  --var RELEASE_COMMIT:$(RELEASE) \
  --var SENTRY_DSN:$(SENTRY_DSN_SERVER) --var LIMITS_ACT:$(LIMITS_ACT) --var SERVER_ORIGIN:$$origin \
  --var TEST_ADDRESS:$(TEST_ADDRESS) --var WORKER_NAME:$(API_WORKER) --var ROW_STORE_HOLDER:$$holder
# The match-day rehearsal's Worker (MATCHDAY_WORKER at MATCHDAY_ADDRESS, ship.env), from the
# same source at the same commit, with the configuration matchday_worker.py writes from
# api-worker/wrangler.toml (its own Durable Object namespaces, so its own row store; its own
# Sentry project; no copy token). Its SERVER_ORIGIN is the rehearsal pipeline's run.app
# address in Cloud Run's form from the service's name, the project's number and the region,
# which needs no service deployed yet. MATCHDAY_CHECK_CMD runs before anything is built.
MATCHDAY_WORKER_CONFIG = $(API_WORKER_DIR)/.wrangler/matchday/wrangler.json
MATCHDAY_CHECK_CMD = python3 $(RIG_DIR)/matchday_worker.py check --address "$(MATCHDAY_ADDRESS)" \
  --worker "$(MATCHDAY_WORKER)" --sentry-dsn "$(SENTRY_DSN_MATCHDAY)" --production-worker "$(API_WORKER)" \
  --production-dsn "$(SENTRY_DSN_SERVER)" --production-dsn "$(SENTRY_DSN_PAGES)" \
  --wrangler-toml $(API_WORKER_DIR)/wrangler.toml
DEPLOY_MATCHDAY_WORKER_CMD = num=$$($(GC) projects describe $(PROJECT_ID) --format="value(projectNumber)") \
  && { test -n "$$num" || { echo "ERROR: no project number read for $(PROJECT_ID)" >&2; exit 1; }; } \
  && python3 $(RIG_DIR)/matchday_worker.py config --wrangler-toml $(API_WORKER_DIR)/wrangler.toml \
  --out $(MATCHDAY_WORKER_CONFIG) --name $(MATCHDAY_WORKER) --address $(MATCHDAY_ADDRESS) --release $(RELEASE) \
  --limits-act $(LIMITS_ACT) --server-origin https://$(MATCHDAY_PIPELINE_SERVICE)-$$num.$(REGION).run.app \
  --sentry-dsn $(SENTRY_DSN_MATCHDAY) \
  && $(PRIMARY_CF) $(API_WORKER_WRANGLER) deploy --config $(MATCHDAY_WORKER_CONFIG) \
  --compatibility-date $(WORKER_COMPATIBILITY_DATE)
# Before anything of production changes: each account's token may write the proxies' log
# destination (Workers Observability write), the one permission upload-proxies needs that a
# script upload does not prove. Written with the values it holds, so no Worker changes.
PROXY_PERMISSIONS_CMD = bash -c 'python3 -u $(RIG_DIR)/proxy_logs.py --prove && python3 -u $(RIG_DIR)/proxy_logs.py --prove --account legacy'
# Both accounts' proxy Workers (phase 2, DEPLOY.md §6), by the deploy checkout's deploy.sh so
# their scripts are the release's: the legacy account's with the unprefixed names (the legacy
# account's in this repository), then the primary's and its log export; COPY_REQUESTS from
# ship.env is written into both scripts.
UPLOAD_PROXIES_CMD = env COPY_REQUESTS=$(COPY_REQUESTS) API_ADDRESSES_SERVED_BY=$(API_ADDRESSES_SERVED_BY) \
  PROJECT_ID=$(PROJECT_ID) REGION=$(REGION) API_SERVICE=$(API_SERVICE) API_DOMAIN=$(API_DOMAIN) CF_API=$(CF_API) \
  $(DEPLOY_DIR)/docs/superpowers/rig/deploy/deploy.sh upload-proxies
# Phase 3 (interfaces 16.2). proxy-secrets, before anything is built or uploaded: both proxies
# and the API Worker hold the copy token; it writes nothing. api-routes, after the roll: the
# primary API address's route names the routing switch API_ADDRESSES_SERVED_BY.
# legacy-forward-check, directly after upload-proxies and before the roll: the legacy API
# address's forward, checked as soon as its subject is live, so a failure changes neither the
# server nor the pages.
PROXY_SECRETS_CMD = python3 -u $(RIG_DIR)/proxy_secrets.py --api-worker $(API_WORKER) --proxy $(PROXY_WORKER) \
  --api $(CF_API)
API_ROUTES_CMD = env API_ADDRESSES_SERVED_BY=$(API_ADDRESSES_SERVED_BY) API_DOMAIN=$(API_DOMAIN) CF_API=$(CF_API) \
  $(DEPLOY_DIR)/docs/superpowers/rig/deploy/deploy.sh api-routes
LEGACY_FORWARD_CHECK_CMD = python3 -u $(RIG_DIR)/legacy_forward_check.py --served-by $(API_ADDRESSES_SERVED_BY) \
  --legacy https://$(LEGACY_API_DOMAIN) --primary https://$(API_DOMAIN) --test https://$(TEST_ADDRESS) \
  --project $(PROJECT_ID) --secret $(COPY_TOKEN_SECRET) --release $(RELEASE)
# The test address answers /v3/ with the release's header, and the primary API address's
# route names API_ADDRESSES_SERVED_BY; each API address's /v3/ carries the release's header
# when the API Worker answers it and none when the server does.
API_WORKER_CHECK_CMD = python3 -u $(RIG_DIR)/api_worker_check.py --address https://$(TEST_ADDRESS) \
  --commit $(RELEASE) --served-by $(API_ADDRESSES_SERVED_BY) --api-host $(API_DOMAIN) \
  --legacy-host $(LEGACY_API_DOMAIN) --api $(CF_API)

# The writer switch (the watcher-in-production plan, unit 2; DEPLOY.md §1, "The writer switch").
# DATA_WRITER of ship.env is the declared state, the switch record watcher/writer_state.json in
# the private bucket the actual one; writer_switch.py brings production from one to the other in
# two steps around the roll. Under tick with a settled tick record every new step only checks.
# - watcher-image, after build-api: the release's watcher image built and pushed to
#   WATCHER_STARTER's repository, its reference kept beside the ship log for starter-deploy,
#   then `src.settings --check watcher` over the production container's settings.
# - deploy-api-worker's ROW_STORE_HOLDER is the record's holder (`writer_switch.py --holder`).
# - writer-switch-prepare, directly before the roll; writer-switch, directly after it.
# - starter-deploy: the production starter at this release under a settled watcher; under a
#   settled tick, a check that none exists. handover-check: the grant's calendar names this
#   release's watcher ready (or none), behind an open handover too; under a tick, the same check.
# The put-back's roll (WATCHER_RUNS=none) is the roll's own settings with the tick's value.
WRITER_SWITCH_PY = python3 -u $(RIG_DIR)/writer_switch.py
WATCHER_DEPLOY_PY = python3 -u $(RIG_DIR)/watcher_deploy.py
HANDOVER_CHECK_PY = python3 -u $(RIG_DIR)/handover_check.py
WATCHER_IMAGE_REF = $(SHIP_LOG_DIR)/watcher-images/$(RELEASE12).ref
WATCHER_IMAGE_BUILD = python3 $(RIG_DIR)/watcher_image.py --commit $(RELEASE) --repository $(WATCHER_STARTER)
# The tools watcher-image needs (watcher_image.py: crane appends and pushes the layers, uv installs
# the packages for the image's platform, npx runs wrangler for the registry's push credentials),
# checked at the ship's start so a machine without one stops before anything is built.
SHIP_TOOLS = crane uv npx
ROLL_ENV_TICK = $(subst WATCHER_RUNS=$(WATCHER_RUNS),WATCHER_RUNS=none,$(ROLL_ENV))
WATCHER_DEPLOY_ARGS = --starter $(WATCHER_STARTER) --private-bucket $(R2_PRIVATE_BUCKET) --site-bucket $(R2_BUCKET) \
  --data-address $(DATA_DOMAIN) --watcher-size $(WATCHER_SIZE) --nightly-size $(NIGHTLY_SIZE) \
  --sentry-dsn $(SENTRY_DSN_SERVER) --row-store-url $(ROW_STORE_URL) \
  --send-budget $(ROW_STORE_SEND_BUDGET_S_API_WORKER) --image-file $(WATCHER_IMAGE_REF) \
  --wrangler "$(API_WORKER_WRANGLER)" --tba-secret tba-auth-key --row-store-secret $(ROW_STORE_TOKEN_SECRET) \
  --workers-dev '$(WORKERS_DEV)'
WATCHER_IMAGE_CMD = ref=$$($(WATCHER_IMAGE_BUILD)) && test -n "$$ref" && echo "watcher-image: $$ref" \
  && mkdir -p $(dir $(WATCHER_IMAGE_REF)) && echo "$$ref" > $(WATCHER_IMAGE_REF) \
  && $(WATCHER_DEPLOY_PY) check-settings --release $(RELEASE) --backend-dir $(BACKEND_DIR) --api $(CF_API) \
  $(WATCHER_DEPLOY_ARGS)
WRITER_SWITCH_ARGS = $(PRIVATE_ARGS) --release $(RELEASE) --data-writer $(DATA_WRITER) --curr-year $(CURR_YEAR) \
  --project $(PROJECT_ID) --region $(REGION) --service $(API_SERVICE) --image $(IMAGE_API) --jobs "$(SCHED_JOBS)" \
  --google-bucket $(BUCKET_NAME) --backend-dir $(BACKEND_DIR) --roll-env '$(ROLL_ENV_TICK)' \
  --roll-secrets "$(ROLL_SECRETS)" --job-env "$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)" --job-secrets "$(JOB_SECRETS)" \
  --job-memory $(API_MEMORY) --api-worker $(API_WORKER) $(WATCHER_DEPLOY_ARGS)
# A ship whose failure-init or roll fails after writer-switch-prepare (writer-switch then never
# runs) puts the tick back at once, in the same ship: writer-switch-prepare under tick puts back
# a record left `switching` and does nothing to a settled one.
WRITER_SWITCH_ARGS_TICK = $(subst --data-writer $(DATA_WRITER),--data-writer tick,$(WRITER_SWITCH_ARGS))
STARTER_DEPLOY_CMD = $(WATCHER_DEPLOY_PY) deploy --bucket $(R2_PRIVATE_BUCKET) --api $(CF_API) --s3 $(R2_S3) --release $(RELEASE) \
  --project $(PROJECT_ID) --backend-dir $(BACKEND_DIR) $(WATCHER_DEPLOY_ARGS)
HANDOVER_CHECK_CMD = $(HANDOVER_CHECK_PY) --bucket $(R2_PRIVATE_BUCKET) --api $(CF_API) --s3 $(R2_S3) --release $(RELEASE) \
  --starter $(WATCHER_STARTER)
# The make targets that ask the pipeline for work: under a settled watcher, a request on the
# request list (the contract's `makers`); under a settled tick `tick`, and the target runs as
# before; while a switch is in progress, refused.
WRITER_REQUEST = $(WRITER_SWITCH_PY) $(PRIVATE_ARGS) --curr-year $(CURR_YEAR) --request
WRITER_READ = $(WRITER_SWITCH_PY) $(PRIVATE_ARGS) --writer

.PHONY: build-api
build-api: require-ship check-deploy-src ## (partial, ALLOW_PARTIAL=1 only — use `make ship`) Build the backend image
	$(BUILD_API_CMD)

# --------------------------------- DEPLOY ------------------------------------
# Image-only updates: preserve the service's existing env/secrets/resources.
# NEVER hand-roll `gcloud run deploy` instead of these — a typed-out deploy
# re-specifies the container and silently drops env vars and secrets that this
# image-only `services update` preserves.
.PHONY: deploy-api
deploy-api: require-ship ## (partial, ALLOW_PARTIAL=1 only — use `make ship`) Roll the backend service to the latest image, with the release's settings
	$(ROLL_CMD)

# THE deploy path (interfaces 7.2, DEPLOY.md §1). One recipe; its whole output
# goes to a new ship log, ship-logs/<UTC time>-<commit 12>.log. Each step runs
# inside `sentry_report.py run`, which sends a failed step's last lines to
# Sentry, titled `Deploy failed at <step> (release <commit 12>)` with the ship
# log's name, and keeps its exit code (a report Sentry refuses is printed only).
#
# First part, which stops at the first failed step: settings-check (the live
# service holds every setting it must; read-only), proxy-permissions, proxy-secrets
# (both proxies and the API Worker hold the copy token; read-only), archive-check (each build
# archive's builds.json reads; an archive without its list stops the ship
# before anything is built or written), pages-precondition (check_prepared.py
# --only over PAGES_READ_FIRST by this release's declared list; read-only), build-api,
# watcher-image (the production watcher's image pushed, its container's settings checked),
# export-site, upload-tool (fetches wrangler), api-worker-deps and deploy-api-worker (the API
# Worker, its holder the switch record's), upload-proxies (both accounts' proxy Workers with
# COPY_REQUESTS and the routing switch, then the primary's log export), legacy-forward-check
# (the legacy API address's forward), writer-switch-prepare, roll, writer-switch (the writer
# switch's two steps around the roll), starter-deploy and handover-check (the production
# starter and the hand-over of the write right), api-routes (the primary API address's route
# names API_ADDRESSES_SERVED_BY), then the two-step upload: upload-files
# (step one: the live build's pages with every build's files), files-check (the
# new build's files asked at the site until served, bounded) and upload-pages
# (step two: the new pages, then `shipped`). Both halves are built before
# anything in production changes. Then `ship: live in N s`, a finding over 5
# minutes, and `failure_check.py --init` (_started.json, only if absent).
# Second part, each run even when an earlier one failed: api-worker-check (the
# test address serves the commit; the primary API address's route names the routing switch),
# ship-check (with the commit), check-prepared, failure-check (with the ship's
# start as `since`), then deploy-matchday-worker (the match-day rehearsal's Worker, last,
# so production is whole and verified before it is tried, and a fault of its own is reported
# as this step's failure; its names are checked before anything is built).
# The last line is `ship: ok` or `ship: failed (<names>)`; the exit status is
# non-zero exactly when it is `failed`.
#
# One logical line (backslashes): macOS's make 3.81 ignores .ONESHELL.
.PHONY: ship
ship: check-deploy-src ## ⭐ THE ONLY WAY TO DEPLOY: build both halves, roll the backend, upload the site, then run the three checks
	@set -o pipefail; \
	test -n "$(RELEASE)" || { echo "ERROR: no commit read from $(DEPLOY_DIR)"; exit 1; }; \
	test -n "$(SENTRY_DSN_SERVER)" || { echo "ERROR: SENTRY_DSN_SERVER is empty in ship.env (make sentry-setup writes it)"; exit 1; }; \
	test -n "$(SENTRY_DSN_PAGES)" || { echo "ERROR: SENTRY_DSN_PAGES is empty in ship.env (make sentry-setup writes it)"; exit 1; }; \
	test -n "$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN is not set"; exit 1; }; \
	test -n "$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID is not set"; exit 1; }; \
	test -n "$$CLOUDFLARE_API_TOKEN" || { echo "ERROR: CLOUDFLARE_API_TOKEN is not set (the legacy account's, for its proxy's upload)"; exit 1; }; \
	test -n "$$CLOUDFLARE_ACCOUNT_ID" || { echo "ERROR: CLOUDFLARE_ACCOUNT_ID is not set (the legacy account's, for its proxy's upload)"; exit 1; }; \
	test -n "$$SENTRY_AUTH_TOKEN" || { echo "ERROR: SENTRY_AUTH_TOKEN is not set (legacy-forward-check reads the API Worker's lines in Sentry)"; exit 1; }; \
	test -n "$(WORKER_COMPATIBILITY_DATE)" || { echo "ERROR: no compatibility_date read from $(DEPLOY_DIR)/api-worker/wrangler.toml"; exit 1; }; \
	case "$(COPY_REQUESTS)" in 0|1) ;; *) echo "ERROR: COPY_REQUESTS must be 0 or 1 in ship.env, not '$(COPY_REQUESTS)'"; exit 1;; esac; \
	case "$(LIMITS_ACT)" in 0|1) ;; *) echo "ERROR: LIMITS_ACT must be 0 or 1 in ship.env, not '$(LIMITS_ACT)'"; exit 1;; esac; \
	case "$(API_ADDRESSES_SERVED_BY)" in statbotics-proxy|statbotics-api-worker) ;; *) echo "ERROR: API_ADDRESSES_SERVED_BY must be statbotics-proxy or statbotics-api-worker in ship.env, not '$(API_ADDRESSES_SERVED_BY)'"; exit 1;; esac; \
	case "$(DATA_WRITER)" in tick|watcher) ;; *) echo "ERROR: DATA_WRITER must be tick or watcher in ship.env, not '$(DATA_WRITER)'"; exit 1;; esac; \
	missing=; for t in $(SHIP_TOOLS); do command -v "$$t" >/dev/null 2>&1 || missing="$$missing $$t"; done; \
	test -z "$$missing" || { echo "ERROR: make ship needs$$missing on the path (watcher-image builds and pushes the watcher's image with them; DEPLOY.md §1)"; exit 1; }; \
	$(MATCHDAY_CHECK_CMD) || exit 1; \
	python3 -c 'import re, sys; v = sys.argv[1]; sys.exit(0 if re.fullmatch(r"[0-9]+(\.[0-9]+)?", v) and float(v) > 0 else 1)' "$(ROW_STORE_SEND_BUDGET_S)" || { echo "ERROR: the send budget for the routing switch $(API_ADDRESSES_SERVED_BY) must be a number of seconds above 0 in ship.env, not '$(ROW_STORE_SEND_BUDGET_S)'"; exit 1; }; \
	set -- $$(python3 -c 'import time; t = int(time.time()); g = time.gmtime(t); print(t, time.strftime("%Y-%m-%dT%H:%M:%SZ", g), time.strftime("%Y%m%dT%H%M%SZ", g))'); \
	start=$$1; start_iso=$$2; mkdir -p $(SHIP_LOG_DIR) || exit 1; \
	log=$(SHIP_LOG_DIR)/$$3-$(RELEASE12).log; \
	{ \
	  echo "ship: release $(RELEASE), started $$start_iso, log $$log"; \
	  failed=""; \
	  step() { n=$$1; shift; echo "== $$n"; $(SENTRY_RUN) --step $$n --log "$$log" -- "$$@" || failed="$$failed $$n"; }; \
	  first() { [ -z "$$failed" ] && step "$$@"; }; \
	  first settings-check $(SETTINGS_CHECK); \
	  first proxy-permissions $(PROXY_PERMISSIONS_CMD); \
	  first proxy-secrets $(PROXY_SECRETS_CMD); \
	  first archive-check $(ARCHIVE_CHECK_CMD); \
	  first pages-precondition $(PAGES_PRECONDITION_CMD); \
	  first build-api $(BUILD_API_CMD); \
	  first watcher-image bash -c '$(WATCHER_IMAGE_CMD)'; \
	  first export-site bash -c '$(EXPORT_CMD)'; \
	  first upload-tool $(WRANGLER) --version; \
	  first api-worker-deps $(API_WORKER_DEPS_CMD); \
	  first deploy-api-worker bash -c '$(DEPLOY_API_WORKER_CMD)'; \
	  first upload-proxies $(UPLOAD_PROXIES_CMD); \
	  first legacy-forward-check $(LEGACY_FORWARD_CHECK_CMD); \
	  first writer-switch-prepare $(WRITER_SWITCH_PY) --prepare $(WRITER_SWITCH_ARGS); \
	  first failure-init $(FAILURE_CHECK) --init $(PRIVATE_ARGS); \
	  first roll bash -c '$(ROLL_CMD)'; \
	  case "$$failed" in " failure-init"|" roll") step put-back $(WRITER_SWITCH_PY) --prepare $(WRITER_SWITCH_ARGS_TICK);; esac; \
	  first writer-switch $(WRITER_SWITCH_PY) --switch $(WRITER_SWITCH_ARGS); \
	  first starter-deploy $(STARTER_DEPLOY_CMD); \
	  first handover-check $(HANDOVER_CHECK_CMD); \
	  first api-routes $(API_ROUTES_CMD); \
	  first upload-files bash -c '$(UPLOAD_FILES_CMD)'; \
	  first files-check $(FILES_CHECK_CMD); \
	  first upload-pages bash -c '$(UPLOAD_PAGES_CMD)'; \
	  if [ -n "$$failed" ]; then echo "ship: failed ($${failed# })"; exit 1; fi; \
	  live=$$(( $$(date -u +%s) - start )); \
	  echo "ship: live in $$live s"; \
	  [ $$live -le 300 ] || echo "ship: finding: over 5 minutes to live"; \
	  step api-worker-check $(API_WORKER_CHECK_CMD); \
	  step ship-check $(SHIP_CHECK_CMD) --commit $(RELEASE); \
	  step check-prepared $(CHECK_PREPARED_CMD); \
	  step failure-check $(FAILURE_CHECK) --url $(API_URL) --since $$start_iso; \
	  step deploy-matchday-worker bash -c '$(DEPLOY_MATCHDAY_WORKER_CMD)'; \
	  if [ -n "$$failed" ]; then echo "ship: failed ($${failed# })"; exit 1; fi; \
	  echo "ship: ok"; \
	} 2>&1 | tee $$log

# ---------------------------- DB RETIREMENT (DONE) ----------------------------
# There is no database, and no mode flag either. Retirement completed
# 2026-07-27: the Cloud SQL instance, the `db-password` secret, and the
# `cloudsql.client` grant were deleted, then the DB code and finally the
# `DISABLE_DB` flag itself. Serving and persistence are DuckDB-over-Parquet +
# GCS blobs, unconditionally. If you are looking for a `flip-db` target to
# switch modes: there are no modes.

# --------------------------- DATA: CURRENT YEAR ------------------------------
# The pipeline's paths are answered at the server's own address only (phase 3, decision 24:
# 404 at the API addresses once the API Worker answers them), so these targets read it from
# the service (SERVER_URL_READ) and call it there, with the rig's own user agent, which `make
# outside-callers` marks. $(call server_get,PATH,MAX_TIME_S)
server_curl = curl -s -A 'statbotics-rig (make $@)' --max-time $(2) -w '\nHTTP %{http_code}\n' "$$server_url$(1)"
server_get = server_url=$$($(SERVER_URL_READ)) && $(SERVER_URL_REQUIRE) && $(call server_curl,$(1),$(2))

.PHONY: reprocess-curr-year update-curr-year
# Under the watcher (a settled watcher record), each target that asks the pipeline for work adds
# a request to the request list instead and touches nothing at Google ($(call asked,KIND ARGS)
# exits the recipe then; each such recipe is one logical line, since macOS's make 3.81 ignores
# .ONESHELL); under a settled tick it runs as before.
asked = r=$$($(WRITER_REQUEST) $(1) --by 'make $@') || exit 1; \
  if [ "$$r" = requested ]; then echo "$@: the watcher writes production's data; asked through the request list ($(1))"; exit 0; fi

reprocess-curr-year: ## Full current-year recompute (re-ingests fresh from TBA; picks up new offseason events). ~4-6 min; a curl time-out is fine, it continues server-side. Under the watcher: a resync request
	@$(call asked,resync); \
	echo "Triggering full current-year recompute (reset_curr_year)..."; \
	server_url=$$($(SERVER_URL_READ)) && $(SERVER_URL_REQUIRE) && { $(call server_curl,/v3/data/reset_curr_year,900) || true; }; \
	echo "If curl timed out, poll: make logs | grep 'Write Storage'"

update-curr-year: ## Cheap incremental current-year update (etag pre-check, same gate as the five-minute tick; force=1 probes even when idle). Under the watcher: a resync request
	@$(call asked,resync); \
	$(call server_get,/v3/site/update_curr_year?force=1,300)

.PHONY: tba-sweep
tba-sweep: ## Manually run the daily TBA historical revalidation sweep (one round-robin year, serial conditional GETs; reprocesses the year in-request if anything changed — can take minutes)
	@$(call server_get,/v3/data/revalidate_tba,1800)

.PHONY: refresh-teams
refresh-teams: ## Manually run the daily team-fields refresh (TBA team re-sync + targeted artifact republish). Normally the statbotics-refresh-teams scheduler runs this at 06:30 UTC.
	@$(call server_get,/v3/data/refresh_teams,1800)

.PHONY: update-icons
update-icons: ## Run the daily avatar fetch for the live seasons once, as a full fetch (no ETags). Normally the statbotics-update-icons scheduler runs it at 07:30 UTC.
	@$(call server_get,/v3/data/update_icons?full=true,1800)

# --------------------------- DATA: HISTORICAL YEAR ---------------------------
# Targeted single-year reprocess as a Cloud Run JOB (jobs allow long timeouts;
# the service HTTP path caps at 3600s). process_year(partial=False) re-ingests
# that year fresh (new offseason events), regenerates its Parquet, and
# publishes its site blobs under its year epoch (db-less). Prefer this over a
# full `reset_all_years` when only one year changed.
#
# The driver is src.data.main.reprocess_year — the SAME function the daily TBA
# sweep runs — so job and sweep can never diverge. It re-ingests the year
# (process_year partial=False), republishes its Parquet, publishes its site
# blobs through year_epoch.publish_past_year (unchanged pages write nothing;
# any changed page moves the whole year to a new year epoch hist/{e+1}/ and
# records it in the manifest's hist_epochs, so no HIST_EPOCH bump is needed),
# and ends by running
# reset_curr_year's body (update_curr_year(partial=False) + refresh_teams) IN
# the job: team/{num} site blobs embed each team's full-history team_years,
# and the team-blob change gate (storage.py _team_render_set) skips them on
# partial cycles on the assumption that historical years only change here — so
# a historical reprocess MUST chain a full current-year re-render or team
# blobs go stale. Chaining inside the driver (not a curl in the recipe) means
# it runs even if the job is executed by hand and cannot be forgotten. Unlike
# `make reprocess-curr-year` there is no HTTP edge here, so the "524 at the
# edge is fine" caveat does not apply — `jobs execute --wait` returns only
# when everything (chain included) finished.
#
# YEAR = the trailing year (CURR_YEAR-1) while the trailing window is open
# (until Dec 28 00:00 America/Los_Angeles) is a live year, not a past year:
# reprocess_year then runs one full trailing cycle (trailing publish through
# the manifest, no hist blobs), chaining the current-year re-render inline
# only when the trailing year's team_years Parquet changed. The gate
# already refreshes the trailing year hourly, so this is rarely needed.
#
# The retired backfill_parquet.py / backfill_blobs.py operator scripts are
# superseded by this driver + reset_all_years (see
# ../../deliverables/historical-backfill.md).
JOB_NAME ?= statbotics-reprocess-$(YEAR)
REPROCESS_DRIVER = import src.db.models, src.data.main as dm; dm.reprocess_year($(YEAR)); print('REPROCESS_$(YEAR)_COMPLETE (parquet + site blobs + chained curr-year re-render)')

# The settings a job must hold: exactly `python3 -m src.settings --list job`
# (a test compares them), plain values in JOB_ENV and secrets in JOB_SECRETS.
# A job of `:latest` also gets RELEASE_COMMIT=$(RELEASE), the release
# `sentry.init` stamps on its events (the reprocess job and `sentry-test`).
JOB_ENV = PROD=True|GCS_BUCKET=$(BUCKET_NAME)|R2_ACCOUNT_ID=$(R2_ACCOUNT_ID)|R2_BUCKET=$(R2_BUCKET)|R2_PRIVATE_BUCKET=$(R2_PRIVATE_BUCKET)|SENTRY_DSN=$(SENTRY_DSN_SERVER)|ROW_STORE_URL=$(ROW_STORE_URL)|ROW_STORE_SEND_BUDGET_S=$(ROW_STORE_SEND_BUDGET_S)|ROW_STORE_RECORDS=$(ROW_STORE_RECORDS)|WATCHER_RUNS=$(WATCHER_RUNS)
JOB_SECRETS = TBA_AUTH_KEY=tba-auth-key:latest,R2_ACCESS_KEY_ID=$(R2_KEY_ID_SECRET):latest,R2_SECRET_ACCESS_KEY=$(R2_SECRET_SECRET):latest,ROW_STORE_TOKEN=$(ROW_STORE_TOKEN_SECRET):latest
REQUIRE_JOB_SETTINGS = test -n "$(R2_ACCOUNT_ID)" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (R2_ACCOUNT_ID) is not set" >&2; exit 1; }; \
  test -n "$(SENTRY_DSN_SERVER)" || { echo "ERROR: SENTRY_DSN_SERVER is empty in ship.env (make sentry-setup writes it)" >&2; exit 1; }; \
  test -n "$(ROW_STORE_SEND_BUDGET_S)" || { echo "ERROR: no send budget in ship.env for the routing switch '$(API_ADDRESSES_SERVED_BY)'" >&2; exit 1; }

# Resume every job and delete the pause window; `rfail` is set when one of them failed.
RESUME_ALL = for j in $(SCHED_JOBS); do $(GC) scheduler jobs resume $$j --location $(REGION) || rfail=1; done; \
  $(FAILURE_CHECK) --unpause $(PRIVATE_ARGS) || rfail=1

# Writes a one-hour pause window and pauses the jobs; on every exit, failure
# included, the trap resumes them and deletes the window.
.PHONY: reprocess-year
reprocess-year: require-YEAR ## Reprocess ONE historical year end-to-end, then chain a full current-year re-render. Usage: make reprocess-year YEAR=2025 [REFRESH_TBA=1 to bypass the TBA cache manifest]. Under the watcher: a past-season run request
	@set -e; \
	$(call asked,past-season --year $(YEAR)); \
	$(REQUIRE_JOB_SETTINGS); \
	trap 'rc=$$?; rfail=0; $(RESUME_ALL); [ $$rfail = 0 ] || rc=1; exit $$rc' EXIT; \
	$(FAILURE_CHECK) --pause 1 --by reprocess-year $(PRIVATE_ARGS); \
	for j in $(SCHED_JOBS); do $(GC) scheduler jobs pause $$j --location $(REGION); done; \
	echo "Reprocessing $(YEAR) (process + parquet + site blobs) as a Cloud Run job..."; \
	if $(GC) run jobs describe $(JOB_NAME) --region $(REGION) >/dev/null 2>&1; then \
	  $(GC) run jobs delete $(JOB_NAME) --region $(REGION) --quiet; \
	fi; \
	$(GC) run jobs create $(JOB_NAME) \
	  --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)$(if $(REFRESH_TBA),|REFRESH_TBA=$(REFRESH_TBA))" \
	  --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "^@@@^-c@@@$(REPROCESS_DRIVER)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout 3600 --max-retries 0; \
	$(GC) run jobs execute $(JOB_NAME) --region $(REGION) --wait

# Record files of past seasons as a Cloud Run job: YEAR=<season> runs
# src.site.records_publish.fill_season(<season>) (its five record files and its
# summary state/records/<season>); YEAR=all runs fill_seasons() (every season
# but the current one, then the marker state/records_all_time_started and the
# All time pair records/all/{teams,teams_full}). Both run inside
# failures.run("job-reprocess", long=True), read the season tables from the
# stored Parquet named by manifest.json, and recompute nothing.
#
# No pause: the fill takes no pipeline lock and writes neither manifest.json,
# manifest.bin nor any year epoch; it writes only fixed-address record files
# (site_store.put_fixed, skipped when unchanged) and its own state objects.
# So the scheduled jobs keep running and the failure check sees no pause
# window. The one overlap: a daily sweep that recomputes a past season after
# the fill has read that season's tables and before it writes, whose record
# files the fill then overwrites from the older tables; the trailing season's
# next cycle rewrites its own, a past season's wait for its next recompute
# (or `make fill-records YEAR=<season>` again).
FILL_JOB_NAME = statbotics-fill-records-$(YEAR)
FILL_DRIVER = import src.db.models, src.site.records_publish as rp; $(if $(filter all,$(YEAR)),rp.fill_seasons(),rp.fill_season($(YEAR))); print('FILL_RECORDS_$(YEAR)_COMPLETE')

.PHONY: fill-records
fill-records: require-YEAR ## Write past seasons' record files from the stored tables, as a Cloud Run job. Usage: make fill-records YEAR=2019 | YEAR=all
	@set -e; \
	case "$(YEAR)" in all|[12][0-9][0-9][0-9]) ;; *) echo "ERROR: YEAR must be a season (e.g. 2019) or all, not '$(YEAR)'" >&2; exit 1;; esac; \
	$(REQUIRE_JOB_SETTINGS); \
	echo "Filling record files for $(YEAR) as a Cloud Run job..."; \
	if $(GC) run jobs describe $(FILL_JOB_NAME) --region $(REGION) >/dev/null 2>&1; then \
	  $(GC) run jobs delete $(FILL_JOB_NAME) --region $(REGION) --quiet; \
	fi; \
	$(GC) run jobs create $(FILL_JOB_NAME) \
	  --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)" \
	  --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "^@@@^-c@@@$(FILL_DRIVER)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout 3600 --max-retries 0; \
	$(GC) run jobs execute $(FILL_JOB_NAME) --region $(REGION) --wait

# The Events page's order files of past seasons as a Cloud Run job, in the
# pattern of fill-records: YEAR=<season> runs
# src.site.events_order_publish.fill_season(<season>) (team_to_events/<season>
# and, from 2012, event_places/<season>); YEAR=all runs fill_seasons() (every
# season but the current one). Both run inside failures.run("job-reprocess",
# long=True), read the season's year, events and team_events tables from the
# stored Parquet named by manifest.json, and recompute nothing.
#
# No pause: the fill takes no pipeline lock and writes neither manifest.json,
# manifest.bin nor any year epoch; it writes only fixed-address files
# (site_store.put_fixed, skipped when unchanged). So the scheduled jobs keep
# running and the failure check sees no pause window. The one overlap is the
# record fill's: a daily sweep that recomputes a past season after the fill has
# read that season's tables and before it writes, whose files the fill then
# overwrites from the older tables (or `make fill-events-order YEAR=<season>`
# again).
FILL_EVENTS_ORDER_JOB_NAME = statbotics-fill-events-order-$(YEAR)
FILL_EVENTS_ORDER_DRIVER = import src.db.models, src.site.events_order_publish as eo; $(if $(filter all,$(YEAR)),eo.fill_seasons(),eo.fill_season($(YEAR))); print('FILL_EVENTS_ORDER_$(YEAR)_COMPLETE')

.PHONY: fill-events-order
fill-events-order: require-YEAR ## Write past seasons' Events order files from the stored tables, as a Cloud Run job. Usage: make fill-events-order YEAR=2019 | YEAR=all
	@set -e; \
	case "$(YEAR)" in all|[12][0-9][0-9][0-9]) ;; *) echo "ERROR: YEAR must be a season (e.g. 2019) or all, not '$(YEAR)'" >&2; exit 1;; esac; \
	$(REQUIRE_JOB_SETTINGS); \
	echo "Filling Events order files for $(YEAR) as a Cloud Run job..."; \
	if $(GC) run jobs describe $(FILL_EVENTS_ORDER_JOB_NAME) --region $(REGION) >/dev/null 2>&1; then \
	  $(GC) run jobs delete $(FILL_EVENTS_ORDER_JOB_NAME) --region $(REGION) --quiet; \
	fi; \
	$(GC) run jobs create $(FILL_EVENTS_ORDER_JOB_NAME) \
	  --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)" \
	  --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "^@@@^-c@@@$(FILL_EVENTS_ORDER_DRIVER)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout 3600 --max-retries 0; \
	$(GC) run jobs execute $(FILL_EVENTS_ORDER_JOB_NAME) --region $(REGION) --wait

# The season figures files of past seasons as a Cloud Run job
# (src.site.season_figures_fill, source job-season-figures-fill; the season-file
# design, "The fill"): every past season with matches (2002 on without 2021, and
# 2026 once its trailing window has closed), or YEAR. Each season is checked first
# (every stored normalised EPA reproduced from the table built from the stored
# EPAs); a season that passes gets hist/<epoch>/season_figures/<season> under its
# current year epoch where absent, a season that fails is named and not written,
# and the job then fails. A run without YEAR then writes the marker
# state/season_figures_filled to the site bucket once the index names every live season's
# season figures file and team figures parts (else it names the season and fails); from the
# marker on, check-prepared requires every season's file. CHECK_ONLY=1 checks and writes nothing.
#
# No pause: the fill takes no pipeline lock and writes neither manifest.json,
# manifest.bin nor any year epoch, and writes only names no page has read. A
# recompute meanwhile moves its season to a new epoch, whose files include its own
# season figures file; the fill's copy under the older epoch is then read by no one.
SEASON_FIGURES_FILL_JOB ?= statbotics-season-figures-fill
SEASON_FIGURES_FILL_ARGS = ^@@@^-m@@@src.site.season_figures_fill$(if $(YEAR),@@@--year@@@$(YEAR))$(if $(filter 1,$(CHECK_ONLY)),@@@--check-only)

.PHONY: fill-season-figures
fill-season-figures: ## Check and write past seasons' season figures files from the stored tables, as a Cloud Run job. Usage: make fill-season-figures [YEAR=2019] [CHECK_ONLY=1]
	@set -e; \
	case "$(YEAR)" in ''|[12][0-9][0-9][0-9]) ;; *) echo "ERROR: YEAR must be a season (e.g. 2019) or unset, not '$(YEAR)'" >&2; exit 1;; esac; \
	$(REQUIRE_JOB_SETTINGS); \
	echo "Filling season figures files$(if $(YEAR), for $(YEAR)) as a Cloud Run job..."; \
	if $(GC) run jobs describe $(SEASON_FIGURES_FILL_JOB) --region $(REGION) >/dev/null 2>&1; then \
	  $(GC) run jobs delete $(SEASON_FIGURES_FILL_JOB) --region $(REGION) --quiet; \
	fi; \
	$(GC) run jobs create $(SEASON_FIGURES_FILL_JOB) \
	  --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)" \
	  --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "$(SEASON_FIGURES_FILL_ARGS)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout 3600 --max-retries 0; \
	$(GC) run jobs execute $(SEASON_FIGURES_FILL_JOB) --region $(REGION) --wait

# ------------------------------- THE ROW STORE --------------------------------
# The row store behind the API Worker (DEPLOY.md §3, "The row store"; §6).
#
# row-store-fill: the fill as a Cloud Run job (src.row_store.fill): every season the
# pipeline's index names (or YEAR) sent to the row store STORE (default main) by
# asking it what it holds, then checked; one line per table and season ending
# `equal=yes|no`. CHECK_ONLY=1 sends nothing and prints the same lines from the check.
# The scheduled jobs are paused for its length, with a pause window, as reprocess-year
# pauses them, so no publish of the service meets the fill's; the trap resumes them
# and deletes the window on every exit, failure included.
#
# replay-match-day: the replay of one match day into the replay row store as a Cloud
# Run job (src.row_store.replay), with the batch and pause of ship.env unless
# BATCH_ROWS or PAUSE_S is given; DAY=list prints the season's match days (SEASON
# required then). A day needs PUBLISHES=N, the publishes after publish 0: a run
# replays a slice of the day, never a whole one by accident. It writes only the
# replay row store, so nothing is paused.
#
# Both jobs are made afresh from :latest with every setting a job must hold
# (JOB_ENV, JOB_SECRETS) and the release, as reprocess-year's.
ROW_STORE_FILL_JOB ?= statbotics-row-store-fill
REPLAY_JOB ?= statbotics-replay
FILL_STORE = $(or $(STORE),main)
ROW_STORE_FILL_ARGS = ^@@@^-m@@@src.row_store.fill@@@--store@@@$(FILL_STORE)$(if $(YEAR),@@@--year@@@$(YEAR))$(if $(filter 1,$(CHECK_ONLY)),@@@--check-only)
ROW_STORE_JOB_ENV = $(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)|ROW_STORE_BATCH_ROWS=$(ROW_STORE_BATCH_ROWS)|ROW_STORE_PAUSE_S=$(ROW_STORE_PAUSE_S)
REPLAY_SEASON = $(or $(SEASON),$(if $(filter list,$(DAY)),,$(firstword $(subst -, ,$(DAY)))))
REPLAY_ARGS = ^@@@^-m@@@src.row_store.replay@@@--season@@@$(REPLAY_SEASON)$(if $(filter list,$(DAY)),@@@--list-days,@@@--day@@@$(DAY)@@@--max-publishes@@@$(PUBLISHES)@@@--batch-rows@@@$(or $(BATCH_ROWS),$(ROW_STORE_BATCH_ROWS))@@@--pause-s@@@$(or $(PAUSE_S),$(ROW_STORE_PAUSE_S)))
# make_row_store_job NAME ARGS TIMEOUT_S: the job made afresh and run, waiting for its end.
make_row_store_job = if $(GC) run jobs describe $(1) --region $(REGION) >/dev/null 2>&1; then \
	  $(GC) run jobs delete $(1) --region $(REGION) --quiet; \
	fi; \
	$(GC) run jobs create $(1) --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(ROW_STORE_JOB_ENV)" --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "$(2)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout $(3) --max-retries 0; \
	$(GC) run jobs execute $(1) --region $(REGION) --wait

.PHONY: row-store-fill replay-match-day
row-store-fill: ## Bring the row store to the pipeline tables, season by season, then check it (scheduled jobs paused meanwhile). Usage: make row-store-fill [YEAR=2019] [STORE=main] [CHECK_ONLY=1]. Under the watcher (YEAR needed): a resync for a live season, a rows-only past-season run for a past one
	@set -e; \
	$(call asked,fill --store $(FILL_STORE)$(if $(YEAR), --year $(YEAR))$(if $(filter 1,$(CHECK_ONLY)), --check-only)); \
	$(REQUIRE_JOB_SETTINGS); \
	trap 'rc=$$?; rfail=0; $(RESUME_ALL); [ $$rfail = 0 ] || rc=1; exit $$rc' EXIT; \
	$(FAILURE_CHECK) --pause 1 --by row-store-fill $(PRIVATE_ARGS); \
	for j in $(SCHED_JOBS); do $(GC) scheduler jobs pause $$j --location $(REGION); done; \
	echo "Filling the row store $(FILL_STORE) as a Cloud Run job..."; \
	$(call make_row_store_job,$(ROW_STORE_FILL_JOB),$(ROW_STORE_FILL_ARGS),3600)

replay-match-day: ## Replay a slice of one match day into the replay row store, one publish a minute of match time. Usage: make replay-match-day DAY=2026-03-21 PUBLISHES=30 [BATCH_ROWS=…] [PAUSE_S=…] | DAY=list SEASON=2026
	@set -e; \
	test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>, or DAY=list SEASON=<season>" >&2; exit 1; }; \
	if [ "$(DAY)" != list ]; then case "$(PUBLISHES)" in ''|*[!0-9]*|0*) echo "ERROR: set PUBLISHES=<N>, N >= 1: the publishes after publish 0 (a slice of the day, never a whole one by accident)" >&2; exit 1;; esac; fi; \
	case "$(REPLAY_SEASON)" in [12][0-9][0-9][0-9]) ;; *) echo "ERROR: no season: give DAY=YYYY-MM-DD, or SEASON=<season> with DAY=list" >&2; exit 1;; esac; \
	$(REQUIRE_JOB_SETTINGS); \
	echo "Replaying $(DAY) of $(REPLAY_SEASON) as a Cloud Run job..."; \
	$(call make_row_store_job,$(REPLAY_JOB),$(REPLAY_ARGS),21600)

# Phase 2's readers (interfaces 8.4 and 8.5): the API Worker's `client-limits` lines, clients
# ordered by how near each came to a limit, and its `copy-difference` lines, grouped by route
# family and pointer. Each target's HOURS default is its own.
.PHONY: limits-table copy-differences
limits-table: ## The limits' lines of the last HOURS (default 24) as a table of clients, nearest to a limit first
	$(SENTRY_SETUP) limits-table --hours $(or $(HOURS),24)

copy-differences: ## The copy comparison's differences of the last HOURS (default 24), grouped by route family and pointer
	$(SENTRY_SETUP) copy-differences --hours $(or $(HOURS),24)

# The pages' note season-figures-mismatch (the season-file design's Choice 3): how often a
# page met an event file and a season figures file of two publishes, and how long it waited
# for the matching pair, by Pacific day.
.PHONY: figures-mismatch
figures-mismatch: ## How often pages read a matching season figures file again, and the wait, by Pacific day, the last DAYS (default 7)
	$(SENTRY_SETUP) figures-mismatch --days $(or $(DAYS),7)

# The API Worker's slow lines (1 s or more) of real clients, grouped by cause.
.PHONY: slow-requests
slow-requests: ## Real clients' slow requests at the API Worker of the last HOURS (default 24), grouped by cause
	$(SENTRY_SETUP) slow-requests --hours $(or $(HOURS),24)

# The row store's token (interfaces 1 and 11): made once in Google's secret store and
# granted to the compute account, copied into the API Worker's secret when the Worker
# exists; ROTATE=1 adds a new value, after which `make ship` must follow at once.
# The rig commands that need the token read it from Google's secret store into their
# own process and send it in a header; it is never on a command line or in a file.
ROW_STORE_TOKEN_PY = python3 $(RIG_DIR)/row_store_token.py
API_WORKER_SENTRY_TEST_PY = python3 $(RIG_DIR)/api_worker_sentry_test.py
EDGE_COPY_CHECK_PY = python3 $(RIG_DIR)/edge_copy_check.py
CF_ZONE_NAME ?= popcornpenguins.com
COMPARE_REQUESTS = $(or $(REQUESTS),$(MAIN_DIR)/backend/tests/data/api_fixture/requests_real.txt $(MAIN_DIR)/backend/tests/data/api_fixture/requests_edge.txt)

.PHONY: row-store-token matchday-token copy-token api-worker-sentry-test edge-copy-check compare-live burst-measure
row-store-token: ## Make the row store's token once at Google (granted to the compute account) and copy it into the API Worker when it exists. ROTATE=1 adds a new value; `make ship` must follow
	@set -e; \
	$(API_WORKER_DEPS_CMD) >/dev/null; \
	$(ROW_STORE_TOKEN_PY) --project $(PROJECT_ID) --secret $(ROW_STORE_TOKEN_SECRET) --worker $(API_WORKER) \
	  --wrangler "$(API_WORKER_WRANGLER)" --api $(CF_API) $(if $(filter 1,$(ROTATE)),--rotate)

# The copy token (phase 2, interfaces 10 and 11): made once in Google's secret store, granted
# to no one, and put into the three Workers that share it: the API Worker and the proxy
# `statbotics-proxy` of each account (the legacy one's with the unprefixed names). Each Worker
# must exist. Safe to run again: it makes no new value unless ROTATE=1.
COPY_TOKEN_SECRET ?= copy-token
PROXY_WORKER ?= statbotics-proxy
matchday-token: ## Make the match-day rehearsal Worker's row store token at Google, granted to the rehearsal's account only, and set it in the rehearsal Worker
	$(ROW_STORE_TOKEN_PY) --project $(PROJECT_ID) --secret $(MATCHDAY_ROW_STORE_TOKEN_SECRET) --worker $(MATCHDAY_WORKER) \
	  --account $(MATCHDAY_ACCOUNT) --wrangler "$(API_WORKER_WRANGLER)" --api $(CF_API)

copy-token: ## Make the copy token once at Google and put it into the API Worker and both accounts' proxies. ROTATE=1 adds a new value
	@set -e; \
	$(API_WORKER_DEPS_CMD) >/dev/null; \
	$(ROW_STORE_TOKEN_PY) --project $(PROJECT_ID) --secret $(COPY_TOKEN_SECRET) --worker $(API_WORKER) \
	  --proxy $(PROXY_WORKER) --wrangler "$(API_WORKER_WRANGLER)" --api $(CF_API) $(if $(filter 1,$(ROTATE)),--rotate)

api-worker-sentry-test: ## One test log line and one test error from the API Worker at the test address; the line read back from Sentry
	@set -e; \
	$(API_WORKER_SENTRY_TEST_PY) --address https://$(TEST_ADDRESS) --project $(PROJECT_ID) --secret $(ROW_STORE_TOKEN_SECRET); \
	$(SENTRY_SETUP) logs-arrived --mark sentry-test --expect 1

edge-copy-check: ## Show on a test file in the site bucket that an edge copy lasts until purged, and time the purge (needs the deploy token's purge permission)
	$(EDGE_COPY_CHECK_PY) --data-url https://$(DATA_DOMAIN) --bucket $(R2_BUCKET) --zone $(CF_ZONE_NAME) --api $(CF_API)

compare-live: ## Send both request sets to the server's own address and the test address and compare the answers. Usage: make compare-live [REQUESTS="<absolute paths>"] [HEADERS=1]
	@set -e; \
	url=$$($(GC) run services describe $(API_SERVICE) --region $(REGION) --format='value(status.url)'); \
	test -n "$$url" || { echo "ERROR: no run.app address read for $(API_SERVICE)" >&2; exit 1; }; \
	$(API_WORKER_DEPS_CMD) >/dev/null; \
	cd $(API_WORKER_DIR); \
	node --import tsx scripts/compare-live.ts --a $$url --b https://$(TEST_ADDRESS) \
	  --requests $(COMPARE_REQUESTS) $(if $(filter 1,$(HEADERS)),--headers)

burst-measure: ## One measured burst at the test address (at most 33 in flight; the burst findings). Usage: make burst-measure [BULK=8] [LOOKUPS=21] [CACHED=4] [CACHED_AT=5500] [SORTS=0] [LOOKUPS_AT=0]
	@node $(API_WORKER_DIR)/scripts/burst-measure.ts --base https://$(TEST_ADDRESS) \
	  --bulk $(or $(BULK),8) --lookups $(or $(LOOKUPS),21) --cached $(or $(CACHED),4) --cached-at $(or $(CACHED_AT),5500) \
	  --sorts $(or $(SORTS),0) --lookups-at $(or $(LOOKUPS_AT),0)

# ---------------------- THE CUTOVER (phase 3, interfaces 16.9) ----------------------
# The synthetic test (its script is api-worker/scripts/synthetic-test.ts; DEPLOY.md §3, "The
# cutover"): `quiet-hours` checks the stated window SYNTHETIC_WINDOW (on a resume, the window
# the run file records) against the last 7 days, and stops the target when another window is
# quieter past the noise (the synthetic test document, "Hours"); then the runner against the
# server's own address, the two API addresses and the test address, in that window. Its run file goes to synthetic-runs/ beside this Makefile (ignored by
# git). synthetic-catalogue makes the catalogue once from the server's own address.
# cutover-report and quiet-hours read the API latency lines from Sentry. outside-callers
# reads the server's request logs for the pipeline's paths. legacy-forward-check is the
# ship's step of that name run alone; route-flip-check changes the route-test address's
# Worker under requests (its record and route made once by `deploy.sh route-test-address`).
# The server's request logs, from which quiet-hours leaves out the synthetic test's and the rig's own requests.
QUIET_HOURS_LOGS = --project $(PROJECT_ID) --service $(API_SERVICE) --region $(REGION)
# The Pacific hours in which the synthetic test asks the server (the synthetic test document,
# "Hours"): a stated setting, moved by a person when `quiet-hours` says it does not hold.
SYNTHETIC_WINDOW = 11-17
# The parts that run at any hour, so no window is checked for them: those that ask no
# server, and publish, which asks the server one paced request a publish.
SYNTHETIC_ANY_HOUR_PARTS = http-legacy bursts idle publish
# A resumed run keeps the window its run file's first line records; that window is the one
# checked. The run file's path is the repository's, as the runner reads it.
SYNTHETIC_RUN_WINDOW = python3 -c 'import json, os, sys; print(json.loads(open(os.path.join(sys.argv[1], sys.argv[2])).readline())["window"])' $(API_WORKER_DIR)/..
SYNTHETIC_CATALOGUE = $(API_WORKER_DIR)/scripts/synthetic/catalogue.json
# WINDOW_OVERRIDE='<who said it and when>': the owner's word that this invocation runs outside
# the window. quiet-hours is still read and printed, but its refusal does not stop the run;
# the runner writes the note to the run file before any request and asks at any hour, this
# invocation only (no single quote in the note).
OUTSIDE_CALLERS_PY = python3 $(RIG_DIR)/outside_callers.py
ROUTE_FLIP_CHECK_PY = python3 $(RIG_DIR)/route_flip_check.py
ROUTE_TEST_DOMAIN ?= api-route-test-statbotics.popcornpenguins.com

.PHONY: synthetic-test synthetic-catalogue cutover-report quiet-hours outside-callers legacy-forward-check route-flip-check
synthetic-test: ## The synthetic test against the server and the API Worker, in SYNTHETIC_WINDOW. Usage: make synthetic-test [PART=<part>] [RESUME=<run file>] [WINDOW_OVERRIDE='<who said it and when>']
	@set -e; \
	window=$(SYNTHETIC_WINDOW); \
	$(if $(RESUME),window=$$($(SYNTHETIC_RUN_WINDOW) $(RESUME)); echo "synthetic-test: resuming in the window its run recorded: $$window";) \
	$(if $(filter $(PART),$(SYNTHETIC_ANY_HOUR_PARTS)),echo "synthetic-test: PART=$(PART) runs at any hour; no window is checked";,$(if $(WINDOW_OVERRIDE),$(SENTRY_SETUP) quiet-hours --days 7 --window $$window $(QUIET_HOURS_LOGS) || echo "synthetic-test: quiet-hours refused the window $$window; the owner overrode it: $(WINDOW_OVERRIDE)";,$(SENTRY_SETUP) quiet-hours --days 7 --window $$window $(QUIET_HOURS_LOGS);)) \
	server_url=$$($(SERVER_URL_READ)); $(SERVER_URL_REQUIRE); \
	$(API_WORKER_DEPS_CMD) >/dev/null; \
	cd $(API_WORKER_DIR); \
	node --import tsx scripts/synthetic-test.ts --server $$server_url --public https://$(API_DOMAIN) \
	  --legacy https://$(LEGACY_API_DOMAIN) --worker https://$(TEST_ADDRESS) --catalogue $(SYNTHETIC_CATALOGUE) \
	  --window $$window --project $(PROJECT_ID)$(if $(PART), --part $(PART))$(if $(RESUME), --resume $(RESUME))$(if $(WINDOW_OVERRIDE), --window-override '$(WINDOW_OVERRIDE)')

synthetic-catalogue: ## Make the synthetic test's catalogue from the server's own address (read-only; checked in by a pull request)
	@set -e; \
	server_url=$$($(SERVER_URL_READ)); $(SERVER_URL_REQUIRE); \
	$(API_WORKER_DEPS_CMD) >/dev/null; \
	cd $(API_WORKER_DIR); \
	node --import tsx scripts/synthetic-test.ts --make-catalogue --server $$server_url --catalogue $(SYNTHETIC_CATALOGUE)

cutover-report: ## The latency, 4xx and 5xx of the server over the bake beside the API Worker's, before and after AT. Usage: make cutover-report AT=<ISO> [BEFORE_HOURS=72] [AFTER_HOURS=24] [MIN_REQUESTS=100] [MIN_SAMPLE=100]
	@test -n "$(AT)" || { echo "ERROR: set AT=<the cutover ship's api-routes time, ISO>, e.g. make cutover-report AT=2026-12-21T18:00:00Z" >&2; exit 1; }
	$(SENTRY_SETUP) cutover-report --at $(AT) --before-hours $(or $(BEFORE_HOURS),72) --after-hours $(or $(AFTER_HOURS),24) \
	  --min-requests $(or $(MIN_REQUESTS),100) --min-sample $(or $(MIN_SAMPLE),100)

quiet-hours: ## The server's public requests per Pacific hour, the quietest window, and whether SYNTHETIC_WINDOW holds. Usage: make quiet-hours [DAYS=7]
	$(SENTRY_SETUP) quiet-hours --days $(or $(DAYS),7) --window $(SYNTHETIC_WINDOW) $(QUIET_HOURS_LOGS)

outside-callers: ## Who called the pipeline's paths at the server since SINCE, by network and user agent (read-only). Usage: make outside-callers SINCE=<ISO>
	@test -n "$(SINCE)" || { echo "ERROR: set SINCE=<ISO>, e.g. make outside-callers SINCE=2026-12-18T17:00:00Z" >&2; exit 1; }
	$(OUTSIDE_CALLERS_PY) --since $(SINCE) --project $(PROJECT_ID) --service $(API_SERVICE) --region $(REGION)

legacy-forward-check: ## The legacy API address's forward, checked against the address it reaches (the ship's step, alone)
	$(LEGACY_FORWARD_CHECK_CMD)

route-flip-check: ## Change the route-test address's Worker to the API Worker and back under 10 requests a second; fail on any answer not a Worker's
	$(ROUTE_FLIP_CHECK_PY) --zone $(CF_ZONE_NAME) --host $(ROUTE_TEST_DOMAIN) --api $(CF_API)

# --------------------------------- SCHEDULER ---------------------------------
# The five Cloud Scheduler jobs are the sources table's (sources.json): name,
# schedule, route, each on the server's run.app address, deadline 1800 s, no
# retries. `make schedule` creates each one absent and updates each present
# (deploy.sh step_scheduler). statbotics-update ticks every five minutes; the
# gate probes TBA on a tick only while an event of a live year is within its
# dates, and hourly otherwise.
.PHONY: schedule run-job
schedule: ## Create or update the five scheduled jobs from the sources table
	PROJECT_ID=$(PROJECT_ID) REGION=$(REGION) API_SERVICE=$(API_SERVICE) SOURCES_JSON=$(SOURCES_JSON) $(DEPLOY_SH) scheduler

SOURCE_JOB = $(shell python3 -c 'import json,sys; print(next((s["job"] or "" for s in json.load(open(sys.argv[1]))["sources"] if s["name"] == sys.argv[2]), ""))' $(SOURCES_JSON) '$(SOURCE)')

run-job: ## Run a source's scheduled job once, now. Usage: make run-job SOURCE=job-tba-sweep
	@test -n "$(SOURCE_JOB)" || { echo "ERROR: '$(SOURCE)' is not a source with a scheduled job; those are: $(SCHED_JOBS) (see sources.json)" >&2; exit 1; }
	$(GC) scheduler jobs run $(SOURCE_JOB) --location $(REGION)

# Pause the five jobs around a manual data rebuild so their manifest writes
# cannot race the rebuild's. The pause window (failures/pause.json in the
# private bucket) keeps the failure check from counting the paused sources
# late until it ends; an expired window is ignored. Its default is its own: a
# global HOURS default would leak into `make runs` and `make api-latency`.
.PHONY: pause-cron resume-cron
pause-cron: ## Pause the five scheduled jobs and write a pause window of HOURS (default 6)
	@fail=0; \
	$(FAILURE_CHECK) --pause $(or $(HOURS),6) --by pause-cron $(PRIVATE_ARGS) || fail=1; \
	for j in $(SCHED_JOBS); do $(GC) scheduler jobs pause $$j --location $(REGION) || fail=1; done; \
	exit $$fail

resume-cron: ## Resume the five scheduled jobs and delete the pause window
	@rfail=0; $(RESUME_ALL); exit $$rfail

# --------------------------------- VERIFY ------------------------------------
.PHONY: smoke verify-web verify-event logs pipeline-logs info
# The season the mirror serves, read from the backend so smoke and verify-web
# follow a season rollover without edits.
CURR_YEAR := $(shell sed -n 's/^CURR_YEAR = //p' $(MAIN_DIR)/backend/src/constants.py)

SMOKE_PY = python3 $(SMOKE)
# The suite is told who writes production's data (the switch record's writer): under any writer
# but the tick it is given no server address, so it makes no update call, which the server
# refuses then (409 watcher-writes).
smoke: ## Run the smoke suite against the mirror: the public API, and the prepared files through the index (its --run-update asks the server's own address, only while the tick writes)
	@writer=$$($(WRITER_READ)) || exit 1; \
	if [ "$$writer" = tick ]; then server_url=$$($(SERVER_URL_READ)) && $(SERVER_URL_REQUIRE) || exit 1; \
	  set -- --server-url "$$server_url"; else set --; fi; \
	$(SMOKE_PY) --base-url $(API_URL) --data-url https://$(DATA_DOMAIN) --writer $$writer "$$@" --year $${YEAR:-$(CURR_YEAR)}

verify-web: ## Primary site/API + legacy API expect 200; legacy site expects a 301 to the primary
	@for u in https://$(FRONTEND_DOMAIN)/ https://$(API_DOMAIN)/v3/year/$(CURR_YEAR) https://$(LEGACY_API_DOMAIN)/v3/year/$(CURR_YEAR); do \
	  code=$$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$$u"); \
	  echo "  $$u -> $$code (want 200)"; \
	done; \
	out=$$(curl -s -o /dev/null -w '%{http_code} -> %{redirect_url}' --max-time 30 "https://$(LEGACY_FRONTEND_DOMAIN)/teams?x=1"); \
	echo "  https://$(LEGACY_FRONTEND_DOMAIN)/teams?x=1 -> $$out"; \
	echo "    (want 301 -> https://$(FRONTEND_DOMAIN)/teams?x=1)"

verify-event: require-EVENT ## Curl an event + its matches. Usage: make verify-event EVENT=2026iri
	@echo "== $(EVENT) =="
	@curl -s --max-time 20 "$(API_URL)/v3/event/$(EVENT)" | python3 -m json.tool | grep -E '"name"|"week"|"type"|"status"|"num_teams"' || echo "  (not found / 500)"
	@echo "== matches =="
	@curl -s --max-time 20 "$(API_URL)/v3/matches?event=$(EVENT)" | python3 -c "import json,sys; m=json.load(sys.stdin); print('  count:', len(m) if isinstance(m,list) else m)"

logs: ## Tail recent backend REQUEST logs (no pipeline stdout; see pipeline-logs)
	$(GC) run services logs read $(API_SERVICE) --region $(REGION) --limit $${N:-30}

pipeline-logs: ## Pipeline stdout (e.g. '2027 Write Snapshot', WARNING lines) from the last MIN (default 20) minutes
	$(GC) logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="$(API_SERVICE)" AND logName:"stdout"' \
	  --freshness=$${MIN:-20}m --limit $${N:-200} --format='value(timestamp,textPayload)' | sort

# Trailing-year refresh (DATA-REFRESH.md §3, §5). verify-trailing is
# read-only: the index and the prepared files from the data address, the event
# and its matches from the API; it exits non-zero when a file is missing at the
# data address (there is no second address), the event file and the API
# disagree, the event is missing from events/YEAR, or an EXPECT_* differs.
.PHONY: verify-trailing pipeline-errors manifest-backup
verify-trailing: ## Trailing state + one event's file vs API. Usage: make verify-trailing YEAR=2026 EVENT=2026mmr [EXPECT_TEAMS=32 EXPECT_MATCHES=40]
	python3 $(MAIN_DIR)/docs/superpowers/rig/verify/trailing.py --data-url https://$(DATA_DOMAIN) --api-url $(API_URL) --year $${YEAR:-2026} --event $${EVENT:-2026mmr} $(if $(EXPECT_TEAMS),--expect-teams $(EXPECT_TEAMS)) $(if $(EXPECT_MATCHES),--expect-matches $(EXPECT_MATCHES))

pipeline-errors: ## Backend stderr Tracebacks and gunicorn WORKER TIMEOUTs from the last MIN (default 20) minutes
	$(GC) logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="$(API_SERVICE)" AND logName:"stderr" AND (Traceback OR "WORKER TIMEOUT")' --freshness=$${MIN:-20}m --limit $${N:-200} --format='value(timestamp,textPayload)' | sort

manifest-backup: ## Copy manifest.json to backups/manifest.<UTC timestamp>.json and print the source generation (run before a risky deploy)
	@ts=$$(date -u +%Y%m%dT%H%M%SZ); gen=$$($(GC) storage objects describe gs://$(BUCKET_NAME)/manifest.json --format='value(generation)') && $(GC) storage cp "gs://$(BUCKET_NAME)/manifest.json#$$gen" gs://$(BUCKET_NAME)/backups/manifest.$$ts.json && echo "manifest.json generation $$gen -> gs://$(BUCKET_NAME)/backups/manifest.$$ts.json"

info: ## Show the deployed backend /info
	@curl -s --max-time 15 "$(API_URL)/info" | python3 -m json.tool

# --------------------------------- BILLING -----------------------------------
# Actual accrued spend, from the BigQuery billing export (see ../BILLING.md).
# There is no gcloud/API path to real cost — only pricing and budgets — so these
# targets query the export directly.
#
# Two credit kinds reduce the bill and are broken out separately, because they
# expire on completely different terms: type DISCOUNT is the Cloud Run free
# tier (renews monthly, permanent), type PROMOTION is the one-time free-trial
# credit (finite — when it runs out, `gross` becomes the actual invoice). Read
# the `gross` column as "what this would cost us today with no credits at all".
#
# The last day is always partial: billing rows lag the export by a few hours.
#
# The SQL is kept on ONE physical line per target. macOS ships GNU Make 3.81,
# where the `.ONESHELL:` above is silently ignored (it landed in 3.82) — each
# recipe line is its own shell, so a multi-line quoted string dies with
# "unexpected EOF while looking for matching `''". The fragments below keep it
# readable without multi-line recipes.
CREDS_ALL   = (SELECT IFNULL(SUM(c.amount),0) FROM UNNEST(credits) c)
CREDS_FREE  = (SELECT IFNULL(SUM(c.amount),0) FROM UNNEST(credits) c WHERE c.type="DISCOUNT")
CREDS_PROMO = (SELECT IFNULL(SUM(c.amount),0) FROM UNNEST(credits) c WHERE c.type="PROMOTION")
# The bill's window, DAYS (default 30): its default is its own, so it cannot leak into
# another target's DAYS (`make api-latency`).
BILL_WINDOW = WHERE DATE(usage_start_time) >= DATE_SUB(CURRENT_DATE(), INTERVAL $(or $(DAYS),30) DAY)
BQ          = bq query --use_legacy_sql=false --project_id=$(PROJECT_ID) --format=pretty

.PHONY: bill bill-services
bill: ## Per-day gross / free-tier / trial-credit / net spend. Usage: make bill [DAYS=30]
	@$(BQ) 'SELECT DATE(usage_start_time) AS day, ROUND(SUM(cost),2) AS gross, ROUND(SUM($(CREDS_FREE)),2) AS free_tier, ROUND(SUM($(CREDS_PROMO)),2) AS trial_credit, ROUND(SUM($(CREDS_ALL)),2) AS credits, ROUND(SUM(cost)+SUM($(CREDS_ALL)),2) AS net FROM `$(BILLING_TABLE)` $(BILL_WINDOW) GROUP BY day ORDER BY day'

bill-services: ## Gross spend per service over the window. Usage: make bill-services [DAYS=30]
	@$(BQ) 'SELECT service.description AS service, ROUND(SUM(cost),2) AS gross, ROUND(SUM(cost)/COUNT(DISTINCT DATE(usage_start_time)),3) AS per_day FROM `$(BILLING_TABLE)` $(BILL_WINDOW) GROUP BY service HAVING gross > 0 ORDER BY gross DESC'

# ------------------------- ARTIFACT REGISTRY CLEANUP -------------------------
# Every `make ship` pushes a new statbotics-api image and moves
# the `:latest` tag off the previous one, so the repo accumulates untagged
# versions forever. By 2026-07-30 that was 59 versions / 34.9 GB and $0.11/day
# — the only cost line that grows monotonically, and the largest recurring one
# left after Cloud SQL was decommissioned (see ../BILLING.md).
#
# The policy in artifact-cleanup-policy.json deletes untagged versions older
# than 7 days, with two Keep rules in front of it. Keep beats Delete in
# Artifact Registry regardless of rule order, so the 5 newest versions of
# statbotics-api and whatever currently carries `:latest` are never eligible.
# The rule no longer keeps versions of the old frontend's package; its images
# go with the decommissioning. It is live after `make cleanup-policy`.
#
# Why that is safe: Cloud Run pins each revision to a DIGEST, and the digest
# serving traffic is always the one `:latest` resolved to at deploy time — so
# the live image is protected twice over (newest + tagged). Reprocess jobs are
# created from `:latest` on demand and deleted after, so nothing else pins an
# old digest. What this DOES give up is `gcloud run services update-traffic`
# rollback to revisions older than the keep window; the rollback path is to
# rebuild from the cph-staging branch, which is the documented one anyway.
CLEANUP_POLICY := $(dir $(lastword $(MAKEFILE_LIST)))artifact-cleanup-policy.json
AR_CMD          = $(GC) artifacts repositories

.PHONY: cleanup-policy cleanup-policy-dry-run cleanup-policy-show
cleanup-policy: ## Apply the Artifact Registry cleanup policy (ENFORCING — deletes images)
	$(AR_CMD) set-cleanup-policies $(AR_REPO) --location $(REGION) --policy $(CLEANUP_POLICY) --no-dry-run

cleanup-policy-dry-run: ## Apply the cleanup policy in dry-run mode (logs what it would delete, deletes nothing)
	$(AR_CMD) set-cleanup-policies $(AR_REPO) --location $(REGION) --policy $(CLEANUP_POLICY) --dry-run

cleanup-policy-show: ## Show the live cleanup policy, dry-run flag, and current repo size
	@$(AR_CMD) describe $(AR_REPO) --location $(REGION) --format="yaml(cleanupPolicies,cleanupPolicyDryRun,sizeBytes)"

# ------------------------------ DECOMMISSIONING -------------------------------
# Decommissioning step 9 (DEPLOY.md, "The decommissioning"; requirements F3.8):
# the unversioned copies in Google's storage, deleted by the list of paths in
# manifest.json, never by a pattern. DRY_RUN=1 prints the counts and deletes
# nothing. Run once, by hand, after the blob addresses are retired.
.PHONY: unversioned-delete
unversioned-delete: ## Delete the unversioned copies manifest.json lists from Google's storage (decommissioning step 9) [DRY_RUN=1]
	python3 $(RIG_DIR)/unversioned_delete.py --project $(PROJECT_ID) --bucket $(BUCKET_NAME) $(if $(DRY_RUN),--dry-run)

# --------------------------------- GUARDS / HELP -----------------------------
.PHONY: require-YEAR require-EVENT help
require-YEAR:
	@test -n "$(YEAR)" || { echo "ERROR: set YEAR=<year>, e.g. make $(MAKECMDGOALS) YEAR=2025"; exit 1; }
# ------------------------------ STATIC SITE ----------------------------------
# The site is a static export hosted by Cloudflare as an assets-only Worker
# ($(SITE_WORKER): no script, so a request for a file runs and bills no Worker).
# `make ship` builds the export from DEPLOY_DIR and uploads it; every address
# whose route points at $(SITE_WORKER) serves the new files at once.
# `site-route-show` prints where the site's address points. See DEPLOY.md §10.
DATA_DOMAIN   ?= data-statbotics.popcornpenguins.com
PREVIEW_DOMAIN ?= preview-statbotics.popcornpenguins.com
SITE_DOMAIN   ?= $(FRONTEND_DOMAIN)
SITE_WORKER   ?= statbotics-site
WRANGLER      ?= npx --yes wrangler@4
SITE_ROUTE    := python3 $(MAIN_DIR)/docs/superpowers/rig/deploy/site_route.py
# Carried build files (site_static.py): each ship archives its own `_next/static/`
# files here and uploads earlier builds' files with its export, so HTML a browser
# kept (up to 4 hours) and tabs left open still load their scripts. A shipped
# build is carried until 7 days after the next shipped build. See DEPLOY.md §10.
# The ship reads and writes SITE_ARCHIVE and writes SITE_ARCHIVE_ALSO too
# (ship.env; F12.5's three ships move the archive to the private bucket).
SITE_STATIC   := python3 $(RIG_DIR)/site_static.py

.PHONY: export-site ship-site ship-check site-route-show
export-site: check-deploy-src ## Build the static export of the site into frontend/out, stamped with the release
	$(EXPORT_CMD)

ship-site: require-ship export-site ## (partial, ALLOW_PARTIAL=1 only — use `make ship`) Upload the static export with the carried build files
	@test -n "$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN is not set"; exit 1; }
	@test -n "$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID is not set"; exit 1; }
	bash -c '$(UPLOAD_FILES_CMD)' && $(FILES_CHECK_CMD) && bash -c '$(UPLOAD_PAGES_CMD)'

ship-check: ## Open one page of each kind at SITE_DOMAIN in a browser; fail on any request to the mirror's server, on HTML or build files kept the wrong time, or on any file of a retained build (the archive's list) not served with its type. Runs inside `make ship` with --commit. Usage: make ship-check [SITE_DOMAIN=$(PREVIEW_DOMAIN)]
	$(SHIP_CHECK_CMD)

# Read-only GETs at the data address after the rebuild: the live copies, a settled
# event's 404 at its live address, the top-100 file of every past and trailing
# season, and each season's sheet indexes and sheets. One line per miss; exit 1 on any.
.PHONY: check-prepared
check-prepared: ## After a rebuild: check the prepared files at the data address (read-only); runs inside `make ship`
	$(CHECK_PREPARED_CMD)

# Read-only checks run before the seeing ship: the icon files' copies in the
# site bucket (F3.6) and every health check over the live seasons' published
# snapshots (F2.4, F6.3, F6.4).
.PHONY: icons-compare health-check-live
icons-compare: ## Compare Google's icons/ MD5s with the site bucket's ETags; prints N of M match (read-only)
	python3 $(RIG_DIR)/icons_compare.py

health-check-live: ## Run every health check over the live seasons' published snapshots (read-only; ADC)
	cd $(MAIN_DIR)/backend && PROD=False GCS_BUCKET=$(BUCKET_NAME) GOOGLE_CLOUD_PROJECT=$(PROJECT_ID) uv run --no-project --python 3.11 \
	  --with-requirements requirements.txt python scripts/check_health.py

# ------------------------------ FAILURE RECORD --------------------------------
# The failure check (GET /v3/data/failures) and the private bucket that holds
# the record. failure-check prints one line per failing or standing source.
.PHONY: failure-check private-bucket private-bucket-check
failure-check: ## Ask the mirror's failure check (three tries); exit 1 when a source is failing
	$(FAILURE_CHECK) --url $(API_URL)

private-bucket: ## Create the private R2 bucket (no public address, no domain) if absent; prints exists or created
	python3 $(RIG_DIR)/r2_api.py --ensure-bucket $(R2_PRIVATE_BUCKET) --api $(CF_API)

# The server's R2 key from Secret Manager, held only in this recipe's shell and
# the probe's environment (never printed), puts, reads and deletes
# failures/_probe.json in the private bucket with the server's own client.
PRIVATE_PROBE_PY = import os; from src.google.site_store import R2Mirror, PRIVATE_CACHE; e = os.environ; \
  m = R2Mirror(e['R2_ACCOUNT_ID'], e['R2_ACCESS_KEY_ID'], e['R2_SECRET_ACCESS_KEY'], e['R2_PRIVATE_BUCKET']); \
  k = 'failures/_probe.json'; m.put(k, b'{}', PRIVATE_CACHE, 'application/json'); \
  assert m.get_tagged(k)[0] == b'{}', 'read back differs'; m.delete([k]); assert m.get(k) is None, 'not deleted'; \
  print('private-bucket-check: put, read and delete of ' + k + ' in ' + e['R2_PRIVATE_BUCKET'] + ' with the server key: ok')
PRIVATE_PROBE = uv run --directory $(BACKEND_DIR) --no-project --python 3.11 --with-requirements requirements.txt python -c "$(PRIVATE_PROBE_PY)"

private-bucket-check: ## Test that the server's R2 key can write the private bucket (put, read, delete of failures/_probe.json)
	@set -e; \
	test -n "$(R2_ACCOUNT_ID)" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (R2_ACCOUNT_ID) is not set" >&2; exit 1; }; \
	kid=$$($(GC) secrets versions access latest --secret $(R2_KEY_ID_SECRET)); \
	ksecret=$$($(GC) secrets versions access latest --secret $(R2_SECRET_SECRET)); \
	R2_ACCOUNT_ID=$(R2_ACCOUNT_ID) R2_PRIVATE_BUCKET=$(R2_PRIVATE_BUCKET) PROD=False \
	  R2_ACCESS_KEY_ID="$$kid" R2_SECRET_ACCESS_KEY="$$ksecret" $(PRIVATE_PROBE)

# The calibration of conditional writes through R2's S3 interface (the watcher-in-production plan,
# "Outside systems"): the switch record, the request list and the judging starts are written only
# over the ETag read (If-Match) or while absent (If-None-Match: *). Run with the deploy token when
# the writer changes or a discrepancy is seen; it puts, overwrites and deletes only
# calibration/conditional-probe.json in the private bucket, keeps each answer in
# testdata/r2/s3-conditional-*.json, and exits 1 unless every condition was honoured. Seen
# honoured Thu 2026-12-24. (Cloudflare's v4 object interface was seen ignoring both conditions,
# Thu 2026-12-24, testdata/r2/conditional-*.json.)
.PHONY: r2-conditional-calibration
r2-conditional-calibration: ## Whether R2's S3 interface refuses If-Match and If-None-Match: * that do not hold, on the private bucket; answers kept in testdata/r2
	python3 $(RIG_DIR)/r2_api.py --calibrate-conditional $(R2_PRIVATE_BUCKET) --out $(RIG_DIR)/testdata/r2 --api $(CF_API) --s3 $(R2_S3)

# ------------------------------ BUILD ARCHIVE ---------------------------------
# F12.5: the coordinator copies SITE_ARCHIVE to SITE_ARCHIVE_ALSO once before
# the seeing ship; archive-compare shows both hold the same builds. Every target
# that reads an archive's builds.json fails when it is absent; archive-init is
# the one step that starts a list, in a new archive (DEPLOY.md §10).
.PHONY: archive-init archive-copy archive-compare
archive-init: ## Start a new, empty build archive at SITE_ARCHIVE (an empty builds.json); refuses an archive holding a list or any build file
	$(SITE_STATIC) init --archive $(SITE_ARCHIVE)

archive-copy: ## Copy every build file and builds.json from SITE_ARCHIVE to SITE_ARCHIVE_ALSO (safe to rerun)
	@test -n "$(SITE_ARCHIVE_ALSO)" || { echo "ERROR: SITE_ARCHIVE_ALSO is empty in ship.env; there is no second archive" >&2; exit 1; }
	$(SITE_STATIC) copy --from $(SITE_ARCHIVE) --to $(SITE_ARCHIVE_ALSO)

archive-compare: ## List the builds of both archives and compare; exit 1 on a difference
	@set -e; \
	test -n "$(SITE_ARCHIVE_ALSO)" || { echo "ERROR: SITE_ARCHIVE_ALSO is empty in ship.env; there is no second archive" >&2; exit 1; }; \
	a=$$($(SITE_STATIC) list --archive $(SITE_ARCHIVE)); \
	b=$$($(SITE_STATIC) list --archive $(SITE_ARCHIVE_ALSO)); \
	if [ "$$a" = "$$b" ]; then echo "archive-compare: both archives hold the same $$(printf '%s\n' "$$a" | grep -c .) build(s)"; \
	else echo "archive-compare: the archives differ ($(SITE_ARCHIVE) first):"; diff <(printf '%s\n' "$$a") <(printf '%s\n' "$$b") || true; exit 1; fi

# ---------------------------------- SENTRY ------------------------------------
# One test error and one test log line from the server (a one-off Cloud Run
# job from :latest that runs `python -m src.failures.sentry --test`, deleted
# after) and from the rig, all four ending in one mark; the target then reads
# the two log lines back from Sentry by that mark (a line is readable about a
# minute after Sentry accepts it). Read the errors back with
# `make sentry-recent MIN=30`, log lines with `make sentry-recent-logs MIN=30`.
SENTRY_TEST_JOB ?= statbotics-sentry-test
ifndef SENTRY_TEST_MARK
SENTRY_TEST_MARK := st-$(shell date -u +%Y%m%d%H%M%S)
endif
SENTRY_SETUP = python3 $(RIG_DIR)/sentry_setup.py
.PHONY: sentry-setup sentry-usage sentry-recent sentry-open sentry-recent-logs runs api-latency proxy-logs-export sentry-test
# The uptime monitor calls the primary API address's failure check (phase 3): the server
# answers it there until the cutover, the API Worker passes it through to the server after.
sentry-setup: ## Create or correct the Sentry projects, monitors, alerts and filters; writes the three DSNs (server, pages, the match-day rehearsal's) into ship.env (needs SENTRY_AUTH_TOKEN)
	$(SENTRY_SETUP) setup --failure-check-url https://$(API_DOMAIN)/v3/data/failures

sentry-usage: ## The month's accepted Sentry errors: the mirror's two projects and their sum, then the whole organisation's, which the free plan's 5,000 counts
	$(SENTRY_SETUP) usage

sentry-recent: ## The mirror's Sentry issues seen in the last MIN minutes (default 60): title, project, release, last seen
	$(SENTRY_SETUP) recent --minutes $(or $(MIN),60)

sentry-open: ## Is anything wrong now? Every unresolved issue of the mirror's two Sentry projects: count, first and last seen, release, title (archives test reports, resolves alerts the failure check no longer names)
	$(SENTRY_SETUP) open --failure-check-url $(API_URL)/v3/data/failures

sentry-recent-logs: ## The mirror's Sentry log lines of the last MIN minutes (default 60): time, project, level, source, message
	$(SENTRY_SETUP) recent-logs --minutes $(or $(MIN),60)

runs: ## The server's run lines of the last HOURS (default 24) per source: runs, ok, failed, stopped, slowest, last; then busy skips
	$(SENTRY_SETUP) runs --hours $(or $(HOURS),24)

api-latency: ## The API's latency of the last HOURS (default 24; DAYS=7 for a week; HOURS wins when both are given) from Sentry: per family median, 90%, 99%, by run state; slowest requests; stalls; gaps
	$(SENTRY_SETUP) api-latency $(if $(HOURS),--hours $(HOURS),$(if $(DAYS),--days $(DAYS),--hours 24))

proxy-logs-export: ## Export the API proxy Worker's exceptions, and no line per request, to Sentry's server project, changing nothing else of the Worker
	python3 $(RIG_DIR)/proxy_logs.py

sentry-test: ## Send one test error and one test log line from the server (a one-off job) and from the rig; read the log lines back
	@set -e; \
	$(REQUIRE_JOB_SETTINGS); \
	trap 'rc=$$?; $(GC) run jobs delete $(SENTRY_TEST_JOB) --region $(REGION) --quiet || rc=1; exit $$rc' EXIT; \
	$(GC) run jobs create $(SENTRY_TEST_JOB) --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^$(JOB_ENV)|RELEASE_COMMIT=$(RELEASE)" --set-secrets "$(JOB_SECRETS)" \
	  --command python --args "^@@@^-m@@@src.failures.sentry@@@--test@@@--mark@@@$(SENTRY_TEST_MARK)" \
	  --cpu 1 --memory 2Gi --task-timeout 300 --max-retries 0; \
	$(GC) run jobs execute $(SENTRY_TEST_JOB) --region $(REGION) --wait; \
	$(SENTRY_REPORT) test --dsn "$(SENTRY_DSN_SERVER)" --release $(RELEASE) --mark $(SENTRY_TEST_MARK); \
	$(SENTRY_SETUP) logs-arrived --mark $(SENTRY_TEST_MARK) --expect 2; \
	$(SENTRY_SETUP) archive-tests

# ---------------------------------- TESTS ------------------------------------
# Every suite of the checkout this Makefile is in, each printing its total time.
# `make test` runs all six (the page suite builds a test export, so it is the
# slowest) and fails if any failed. Set UV_CACHE_DIR in the environment for a
# private uv cache, YARN_CACHE_FOLDER for yarn's. The API Worker's suite installs
# its packages from the lockfile first (a no-op when they match) and runs in
# Cloudflare's local runtime, reaching nothing outside the machine.
TEST_BACKEND  = cd $(MAIN_DIR)/backend && uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/ -q
TEST_FRONTEND = cd $(MAIN_DIR)/frontend && node --test --test-reporter=dot tests/*.mjs && yarn -s tsc --noEmit && NODE_ENV=development NEXT_TELEMETRY_DISABLED=1 yarn -s lint
TEST_DEPLOY   = python3 -m unittest discover -s $(MAIN_DIR)/docs/superpowers/rig/deploy -p "test_*.py" \
  && python3 -m unittest discover -s $(MAIN_DIR)/docs/superpowers/rig/smoke -p "test_*.py" \
  && python3 -m unittest discover -s $(MAIN_DIR)/docs/superpowers/rig/verify -p "test_*.py"
TEST_PAGES    = cd $(MAIN_DIR)/frontend && yarn -s test:pages
# The API Worker's suite, then the proxies read over HTTP in the local runtime (test-http/).
TEST_API_WORKER = cd $(MAIN_DIR)/api-worker && yarn -s install --frozen-lockfile --non-interactive && yarn -s vitest run \
  && node --test --test-reporter=dot test-http/*.test.mjs
# $(call timed,name,command): run the command in a subshell, print its time, keep its status.
timed = _s=$$(date +%s); ( $(2) ); _rc=$$?; echo "$(1): $$(( $$(date +%s) - _s )) s$$( [ $$_rc = 0 ] || echo ' (FAILED)' )"; [ $$_rc = 0 ]

.PHONY: test test-backend test-frontend test-deploy test-pages test-api-worker
test-backend: ## Backend suite (pytest)
	@$(call timed,test-backend,$(TEST_BACKEND))

test-frontend: ## Frontend unit suite, type check and lint
	@$(call timed,test-frontend,$(TEST_FRONTEND))

test-deploy: ## Deploy tooling suite (the rig's scripts and these make targets, against fakes)
	@$(call timed,test-deploy,$(TEST_DEPLOY))

test-pages: ## Contained browser suite of the site's pages (builds a test export)
	@$(call timed,test-pages,$(TEST_PAGES))

test-api-worker: ## The API Worker's suite (vitest in Cloudflare's local runtime)
	@$(call timed,test-api-worker,$(TEST_API_WORKER))

# The match-day watcher's starter (watcher-starter/): its type check and its vitest suite in
# Cloudflare's local runtime. It installs no packages of its own: the API Worker's, the same
# tools at the same versions, are installed there and linked.
TEST_WATCHER_STARTER = cd $(MAIN_DIR)/api-worker && yarn -s install --frozen-lockfile --non-interactive \
  && ln -sfn ../api-worker/node_modules $(MAIN_DIR)/watcher-starter/node_modules \
  && cd $(MAIN_DIR)/watcher-starter && ../api-worker/node_modules/.bin/tsc --noEmit \
  && ../api-worker/node_modules/.bin/vitest run
# The watcher's own backend tests (every backend/tests/test_watcher_*.py, which the backend
# suite also runs), for a quick run of the watcher alone.
TEST_WATCHER_BACKEND = cd $(MAIN_DIR)/backend && uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/test_watcher_*.py -q
.PHONY: test-watcher-starter test-watcher
test-watcher-starter: ## The match-day watcher's starter suite (vitest in Cloudflare's local runtime)
	@$(call timed,test-watcher-starter,$(TEST_WATCHER_STARTER))

test-watcher: ## The match-day watcher's backend tests and its starter's suite, each one's time
	@fail=0; \
	$(call timed,test-watcher-backend,$(TEST_WATCHER_BACKEND)) || fail=1; \
	$(call timed,test-watcher-starter,$(TEST_WATCHER_STARTER)) || fail=1; \
	exit $$fail

# The long run of backend/tests/test_watcher_long_run.py: a watcher through LONG_RUN_CYCLES
# cycles of the recorded slice, compared byte for byte with the tick's whole-season publish every
# 10 cycles (the suite runs 40). Contained: every outside system a fake.
LONG_RUN_CYCLES ?= 400
.PHONY: watcher-long-run
watcher-long-run: ## A watcher through LONG_RUN_CYCLES (400) cycles of the recorded slice, every file and row compared with the tick's publish every 10 cycles, with the season-wide fields embedded and left out. Usage: make watcher-long-run [LONG_RUN_CYCLES=400]
	@$(call timed,watcher-long-run,cd $(MAIN_DIR)/backend && WATCHER_LONG_RUN_CYCLES=$(LONG_RUN_CYCLES) uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest -q tests/test_watcher_long_run.py)

# The season-file build's own tests (its plan's Verification), each part's time: its backend
# test files, its frontend unit tests, and its two page suite files over a test export.
TEST_SEASON_FILE_BACKEND = cd $(MAIN_DIR)/backend && uv run --no-project --python 3.11 --with-requirements requirements.txt \
  --with pytest --with httpx==0.24.1 python -m pytest -q tests/test_season_figures.py tests/test_season_file_writers.py \
  tests/test_season_figures_fill.py tests/test_watcher_volume.py tests/test_rollover_rehearsal.py
TEST_SEASON_FILE_FRONTEND = cd $(MAIN_DIR)/frontend && node --test --test-reporter=dot tests/seasonFigures.test.mjs \
  tests/seasonShapes.test.mjs tests/yearFromPath.test.mjs
TEST_SEASON_FILE_PAGES = cd $(MAIN_DIR)/frontend && node tests/pages/run.mjs tests/pages/seasonFigures.test.mjs \
  tests/pages/teamFigures.test.mjs
.PHONY: test-season-file page-load-contained
test-season-file: ## The season-file build's backend, frontend unit and page suite tests, each one's time
	@fail=0; \
	$(call timed,test-season-file-backend,$(TEST_SEASON_FILE_BACKEND)) || fail=1; \
	$(call timed,test-season-file-frontend,$(TEST_SEASON_FILE_FRONTEND)) || fail=1; \
	$(call timed,test-season-file-pages,$(TEST_SEASON_FILE_PAGES)) || fail=1; \
	exit $$fail

PAGE_LOAD_CONTAINED = node $(MAIN_DIR)/docs/superpowers/research/2026-12-11-page-load-performance/harness/contained.mjs
page-load-contained: ## The season-file build's contained page-load measurement and compatibility pass. Usage: make page-load-contained [NEW=<commit> | NEW_OUT=<dir>] [EARLIER=<commit>]
	$(PAGE_LOAD_CONTAINED) $(if $(EARLIER),--earlier $(EARLIER)) $(if $(NEW),--new $(NEW)) $(if $(NEW_OUT),--new-out $(NEW_OUT))

test: ## All six suites; prints each one's time and the total
	@t0=$$(date +%s); fail=0; \
	$(call timed,test-backend,$(TEST_BACKEND)) || fail=1; \
	$(call timed,test-frontend,$(TEST_FRONTEND)) || fail=1; \
	$(call timed,test-deploy,$(TEST_DEPLOY)) || fail=1; \
	$(call timed,test-api-worker,$(TEST_API_WORKER)) || fail=1; \
	$(call timed,test-watcher-starter,$(TEST_WATCHER_STARTER)) || fail=1; \
	$(call timed,test-pages,$(TEST_PAGES)) || fail=1; \
	echo "test: $$(( $$(date +%s) - t0 )) s in all$$( [ $$fail = 0 ] || echo ', FAILED' )"; exit $$fail

# Outside the suite: it needs matchday-fetch's folder (MATCHDAY_LOCAL, matchday.mk).
.PHONY: row-encoding-check
row-encoding-check: ## Every row of production's past seasons and of 2026 at three recorded moments built with the row store's encoder and the encodings before it, compared byte for byte (backend/watcher_measure/row_encoding_check.py). Usage: make row-encoding-check DAY=2026-03-21
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@test -d "$(MATCHDAY_LOCAL)/$(DAY)/recording" || { echo "ERROR: no recording at $(MATCHDAY_LOCAL)/$(DAY); run make matchday-fetch DAY=$(DAY)" >&2; exit 1; }
	$(MATCHDAY_PY) watcher_measure.row_encoding_check --data $(MATCHDAY_LOCAL)/$(DAY) --part past
	$(MATCHDAY_PY) watcher_measure.row_encoding_check --data $(MATCHDAY_LOCAL)/$(DAY) --part live

site-route-show: ## Show which Worker serves the site's address (read-only; decommissioning step 1)
	$(SITE_ROUTE) show $(FRONTEND_DOMAIN)

require-EVENT:
	@test -n "$(EVENT)" || { echo "ERROR: set EVENT=<key>, e.g. make $(MAKECMDGOALS) EVENT=2026iri"; exit 1; }

help: ## List targets
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# The match-day rehearsal's targets (matchday.mk).
include $(RIG_DIR)/matchday.mk
