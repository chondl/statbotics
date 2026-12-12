# Statbotics staging mirror — operational targets.
#
# Codifies the deterministic steps to build, deploy, and rebuild data on the
# staging mirror (PRIMARY domain statbotics.popcornpenguins.com; the legacy
# statbotics.iterativerefinement.com 301s there, while its api-/blobs-
# hostnames stay up for legacy clients) so they don't have to be remembered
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
#  or deploy one service "because only the backend changed". Do not reach for
#  build-api/build-web/deploy-api/deploy-web directly — they are GUARDED and
#  will refuse to run outside `make ship` (see require-ship below).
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
#   make ship                      # THE deploy path: build both images + deploy both services
#   make reprocess-curr-year       # re-ingest current year (picks up new offseason events)
#   make reprocess-year YEAR=2025  # re-ingest one past year (process+parquet+site blobs under its year epoch)
#   make verify-trailing YEAR=2026 EVENT=2026mmr  # trailing state + one event's page vs API (read-only)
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
# The frontend service keeps its historical `-pp` suffix (born as the
# popcornpenguins mirror; the old `statbotics-web` was deleted 2026-08-29).
WEB_SERVICE  ?= statbotics-web-pp
BUCKET_NAME  ?= statbotics-staging-site
# PRIMARY domains (zone popcornpenguins.com); the LEGACY_* hostnames on
# iterativerefinement.com stay up for legacy clients (api/blobs proxy, and
# the frontend hostname 301s to the primary).
API_DOMAIN   ?= api-statbotics.popcornpenguins.com
BLOB_DOMAIN  ?= blobs-statbotics.popcornpenguins.com
FRONTEND_DOMAIN ?= statbotics.popcornpenguins.com
LEGACY_API_DOMAIN      ?= api-statbotics.iterativerefinement.com
LEGACY_FRONTEND_DOMAIN ?= statbotics.iterativerefinement.com
API_MEMORY   ?= 8Gi
API_CPU      ?= 2
UPDATE_SCHED ?= statbotics-update
GC_SCHED     ?= statbotics-gc
TBA_SWEEP_SCHED ?= statbotics-tba-sweep
REFRESH_TEAMS_SCHED ?= statbotics-refresh-teams
ICONS_SCHED  ?= statbotics-update-icons
# The R2 mirror of the site's prepared files (mirrors deploy.sh). Jobs get the
# mirror's settings when the account id is set and both secrets exist.
R2_ACCOUNT_ID ?= $(POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)
R2_BUCKET    ?= statbotics-site
R2_KEY_ID_SECRET ?= r2-access-key-id
R2_SECRET_SECRET ?= r2-secret-access-key
DEPLOY_SH    := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))/deploy.sh
BILLING_ACCT ?= 01DAA6_73BA7B_54EFE1
BILLING_TABLE ?= $(PROJECT_ID).billing_export.gcp_billing_export_v1_$(BILLING_ACCT)
DAYS         ?= 30

# Build/deploy from the repository root checkout, which since 2026-07-20 IS the
# `cph-staging` branch (the deployed fork line) — the former dedicated worktree
# at .worktrees/cph-staging was retired when cph-staging became the primary
# checkout. MAIN_DIR is 4 up from here. The check-deploy-src guard (below)
# refuses to build if the checkout is on another branch or has uncommitted
# backend/frontend changes. DEPLOY_DIR may be overridden to another checkout,
# but the guard still requires it to be a clean cph-staging checkout.
MAIN_DIR     ?= $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/../../../..)
DEPLOY_DIR   ?= $(MAIN_DIR)
BACKEND_DIR  ?= $(DEPLOY_DIR)/backend
FRONTEND_DIR ?= $(DEPLOY_DIR)/frontend
SMOKE        ?= $(MAIN_DIR)/docs/superpowers/rig/smoke/smoke.py

IMAGE_API    := $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(AR_REPO)/$(API_SERVICE):latest
IMAGE_WEB    := $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(AR_REPO)/$(WEB_SERVICE):latest
GC           := gcloud --project $(PROJECT_ID)
API_URL      := https://$(API_DOMAIN)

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
	dirty=$$(git -C $(DEPLOY_DIR) status --porcelain -- backend frontend); \
	if [ -n "$$dirty" ]; then \
	  echo "ERROR: uncommitted backend/ or frontend/ changes in $(DEPLOY_DIR) — land them via a PR to cph-staging before shipping:"; \
	  echo "$$dirty"; \
	  exit 1; \
	fi

# The partial-flow guard. `ship` sets SHIP := 1 as a TARGET-SPECIFIC variable,
# which GNU make propagates to all of that target's prerequisites — so the
# build-*/deploy-* targets can tell whether they were reached through `ship`
# or invoked directly. (Verified on GNU Make 3.81, the macOS system make.)
#
# This deliberately blocks the "only the backend changed, so I'll just roll the
# api" shortcut. Rebuilding an unchanged image is nearly free; shipping half a
# revision pair, or hand-rolling the gcloud call and dropping env/secrets, is
# not. Override only with a conscious ALLOW_PARTIAL=1 on the command line.
.PHONY: require-ship
require-ship:
	@test -n "$(SHIP)$(ALLOW_PARTIAL)" || { \
	  echo "ERROR: '$(MAKECMDGOALS)' is a PARTIAL deploy step — use 'make ship'."; \
	  echo ""; \
	  echo "  make ship   builds ALL images and rolls ALL services (backend +"; \
	  echo "              frontend), which is the"; \
	  echo "              only sanctioned way to deploy this mirror. Partial and"; \
	  echo "              hand-rolled deploys are how production drifts from branch"; \
	  echo "              history. See DEPLOY.md section 1."; \
	  echo ""; \
	  echo "  If you really mean a partial deploy, opt in explicitly:"; \
	  echo "      make $(MAKECMDGOALS) ALLOW_PARTIAL=1"; \
	  exit 1; \
	}

.PHONY: build build-api build-web
build: require-ship build-api ## (internal — use `make ship`) Build the backend image

build-api: require-ship check-deploy-src ## (internal — use `make ship`) Build the backend image
	cd $(BACKEND_DIR) && $(GC) builds submit --tag $(IMAGE_API) --timeout=1200 .

# BACKEND_URL/BUCKET_URL are inlined into the JS bundle at `next build` time,
# so the frontend image is domain-specific by construction.
# RETIRED with community round 1: the site is a static export (`ship-site`), and
# the frontend in this branch no longer builds as a `next start` server. The old
# frontend service keeps its last image as the way back (`make site-route-back`).
build-web: require-ship check-deploy-src ## (retired) Build the old frontend server image
	@echo "ERROR: build-web is retired; the site ships with 'make ship' as a static export."; exit 1
	cfg=$$(mktemp).yaml; \
	printf 'steps:\n  - name: gcr.io/cloud-builders/docker\n    args: [build, --build-arg=BACKEND_URL=https://$(API_DOMAIN)/v3/site, --build-arg=BUCKET_URL=https://$(BLOB_DOMAIN), --build-arg=PROD=True, -t, $(IMAGE_WEB), .]\nimages: [$(IMAGE_WEB)]\noptions: {machineType: E2_HIGHCPU_8}\n' > $$cfg; \
	cd $(FRONTEND_DIR) && $(GC) builds submit --config=$$cfg --timeout=1800 .; \
	rm -f $$cfg

# --------------------------------- DEPLOY ------------------------------------
# Image-only updates: preserve the service's existing env/secrets/resources.
# NEVER hand-roll `gcloud run deploy` instead of these — a typed-out deploy
# re-specifies the container and silently drops env vars and secrets that this
# image-only `services update` preserves.
.PHONY: deploy deploy-api deploy-web
deploy: require-ship deploy-api ## (internal — use `make ship`) Roll the backend service

deploy-api: require-ship ## (internal — use `make ship`) Roll the backend service to the latest image
	$(GC) run services update $(API_SERVICE) --region $(REGION) --image $(IMAGE_API)

deploy-web: require-ship ## (internal — use `make ship`) Roll the frontend service to the latest image
	$(GC) run services update $(WEB_SERVICE) --region $(REGION) --image $(IMAGE_WEB)

# THE deploy path. Everything above is a component of this and is guarded so it
# cannot be invoked piecemeal by accident.
.PHONY: ship
ship: SHIP := 1
ship: build deploy ship-site ## ⭐ THE ONLY WAY TO DEPLOY: build the backend image, roll the backend service, build and upload the static site

# ---------------------------- DB RETIREMENT (DONE) ----------------------------
# There is no database, and no mode flag either. Retirement completed
# 2026-07-27: the Cloud SQL instance, the `db-password` secret, and the
# `cloudsql.client` grant were deleted, then the DB code and finally the
# `DISABLE_DB` flag itself. Serving and persistence are DuckDB-over-Parquet +
# GCS blobs, unconditionally. If you are looking for a `flip-db` target to
# switch modes: there are no modes.

# --------------------------- DATA: CURRENT YEAR ------------------------------
.PHONY: reprocess-curr-year update-curr-year
reprocess-curr-year: ## Full current-year recompute (re-ingests fresh from TBA; picks up new offseason events). ~4-6 min; 524 at the edge is fine, it continues server-side.
	@echo "Triggering full current-year recompute (reset_curr_year)..."
	curl -s --max-time 900 -w '\nHTTP %{http_code}\n' "$(API_URL)/v3/data/reset_curr_year" || true
	@echo "If the edge returned 524, poll: make logs | grep 'Write Storage'"

update-curr-year: ## Cheap incremental current-year update (etag pre-check, same gate as the five-minute tick; force=1 probes even when idle)
	curl -s --max-time 300 -w '\nHTTP %{http_code}\n' "$(API_URL)/v3/site/update_curr_year?force=1"

.PHONY: tba-sweep
tba-sweep: ## Manually run the daily TBA historical revalidation sweep (one round-robin year, serial conditional GETs; reprocesses the year in-request if anything changed — can take minutes)
	curl -s --max-time 1800 -w '\nHTTP %{http_code}\n' "$(API_URL)/v3/data/revalidate_tba"

.PHONY: refresh-teams
refresh-teams: ## Manually run the daily team-fields refresh (TBA team re-sync + targeted artifact republish). Normally the statbotics-refresh-teams scheduler runs this at 06:30 UTC.
	curl -s --max-time 1800 -w '\nHTTP %{http_code}\n' "$(API_URL)/v3/data/refresh_teams"

.PHONY: update-icons
update-icons: ## Run the daily avatar fetch for the live seasons once, as a full fetch (no ETags). Normally the statbotics-update-icons scheduler runs it at 07:30 UTC.
	curl -s --max-time 1800 -w '\nHTTP %{http_code}\n' "$(API_URL)/v3/data/update_icons?full=true"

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

# The job's R2 mirror matches the service's: on only when the service has it
# on. The service's mode is its /info R2_MIRROR ("r2" or "off"); override with SERVICE_R2_MIRROR=r2|off when
# /info cannot be read. job-mirror-check runs BEFORE pause-cron, so a refusal
# leaves the schedulers running. The job gets SERVICE_R2_MIRROR too and
# checks it again at start (site_store.require_service_mirror_mode), before
# any work.
SERVICE_R2_MIRROR_CMD = curl -s --max-time 15 "$(API_URL)/info" | python3 -c 'import json,sys; print(json.load(sys.stdin)["R2_MIRROR"])' 2>/dev/null

.PHONY: job-mirror-check
job-mirror-check:
	@service="$(SERVICE_R2_MIRROR)"; \
	if [ -z "$$service" ]; then service="$$($(SERVICE_R2_MIRROR_CMD))" || true; fi; \
	if [ -z "$$service" ]; then \
	  echo "ERROR: could not read R2_MIRROR from $(API_URL)/info; state it with SERVICE_R2_MIRROR=r2 or SERVICE_R2_MIRROR=off" >&2; exit 1; \
	fi; \
	if [ "$$service" != "r2" ]; then echo "R2 mirror: OFF for the job, as on the service ($$service)"; exit 0; fi; \
	if [ -z "$(R2_ACCOUNT_ID)" ]; then \
	  echo "ERROR: the service has the R2 mirror on, but POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (R2_ACCOUNT_ID) is unset in this shell, so the job would run with it off. Nothing was paused or started." >&2; exit 1; \
	fi; \
	for s in $(R2_KEY_ID_SECRET) $(R2_SECRET_SECRET); do \
	  if ! $(GC) secrets describe $$s >/dev/null 2>&1; then \
	    echo "ERROR: the service has the R2 mirror on, but the secret $$s cannot be read, so the job would run with it off. Nothing was paused or started." >&2; exit 1; \
	  fi; \
	done; \
	echo "R2 mirror: ON for the job (bucket $(R2_BUCKET)), as on the service"

.PHONY: reprocess-year
reprocess-year: require-YEAR job-mirror-check pause-cron ## Reprocess ONE historical year end-to-end, then chain a full current-year re-render. Usage: make reprocess-year YEAR=2025 [REFRESH_TBA=1 to bypass the TBA cache manifest]
	@set -e; \
	echo "Reprocessing $(YEAR) (process + parquet + site blobs) as a Cloud Run job..."; \
	service="$(SERVICE_R2_MIRROR)"; \
	if [ -z "$$service" ]; then service="$$($(SERVICE_R2_MIRROR_CMD))" || true; fi; \
	r2env="|SERVICE_R2_MIRROR=$$service"; r2sec=""; \
	if [ "$$service" = "r2" ]; then \
	  r2env="$$r2env|R2_ACCOUNT_ID=$(R2_ACCOUNT_ID)|R2_BUCKET=$(R2_BUCKET)"; \
	  r2sec=",R2_ACCESS_KEY_ID=$(R2_KEY_ID_SECRET):latest,R2_SECRET_ACCESS_KEY=$(R2_SECRET_SECRET):latest"; \
	fi; \
	$(GC) run jobs delete $(JOB_NAME) --region $(REGION) --quiet 2>/dev/null || true; \
	$(GC) run jobs create $(JOB_NAME) \
	  --image $(IMAGE_API) --region $(REGION) \
	  --set-env-vars "^|^PROD=True|GCS_BUCKET=$(BUCKET_NAME)$(if $(REFRESH_TBA),|REFRESH_TBA=$(REFRESH_TBA))$$r2env" \
	  --set-secrets "TBA_AUTH_KEY=tba-auth-key:latest$$r2sec" \
	  --command python --args "^@@@^-c@@@$(REPROCESS_DRIVER)" \
	  --cpu 2 --memory $(API_MEMORY) --task-timeout 3600 --max-retries 0; \
	$(GC) run jobs execute $(JOB_NAME) --region $(REGION) --wait; \
	for j in $(UPDATE_SCHED) $(GC_SCHED) $(TBA_SWEEP_SCHED) $(REFRESH_TEAMS_SCHED) $(ICONS_SCHED); do \
	  $(GC) scheduler jobs resume $$j --location $(REGION) || true; \
	done

# --------------------------------- SCHEDULER ---------------------------------
# statbotics-update ticks every five minutes (owner choice 5, community round
# 1); the gate probes TBA on a tick only while an event of a live year is
# within its dates, and hourly otherwise. `make schedule` creates the jobs or
# updates the tick's schedule in place (deploy.sh step_scheduler).
.PHONY: schedule
schedule: ## Create the schedulers, or move statbotics-update to its five-minute tick
	PROJECT_ID=$(PROJECT_ID) REGION=$(REGION) API_SERVICE=$(API_SERVICE) $(DEPLOY_SH) scheduler

# ------------------------------- R2 MIRROR ------------------------------------
# One-time steps for the R2 mirror (backend/src/google/site_store.py). Order:
# 1. `./deploy.sh secrets` (needs TBA_AUTH_KEY, R2_ACCESS_KEY_ID,
#    R2_SECRET_ACCESS_KEY in the environment).
# 2. `make mirror-copy`, while the service's mirror is still off. It uses the
#    same library, key pair and put call as the service, so it proves the
#    storage client against the real R2, and it cannot fail a cycle. Go on
#    only when it reports objects copied and manifest.bin written.
# 3. `make mirror-env`. /info R2_MIRROR then reads "r2"; confirm the next
#    cycle logs `Write Storage`.
# 4. `make mirror-copy` again after the last reprocess job, to copy anything
#    written while the mirror was off.
# Never mirror-env first: with the mirror on, a standing R2 write failure
# fails every cycle and Google's index stops moving.
# (Target names hold no digits: `make help` lists only [a-zA-Z_-] names.)
.PHONY: mirror-env mirror-copy
mirror-env: ## Config-only: give the live backend the R2 mirror's settings (no image change)
	PROJECT_ID=$(PROJECT_ID) REGION=$(REGION) API_SERVICE=$(API_SERVICE) \
	  R2_ACCOUNT_ID=$(R2_ACCOUNT_ID) R2_BUCKET=$(R2_BUCKET) $(DEPLOY_SH) backend-r2

mirror-copy: ## One-time copy of every v2/, hist/, home/, icons/ object from GCS to R2, then manifest.bin. Resumable; safe to rerun. Needs ADC and the four R2_* variables
	cd $(BACKEND_DIR) && GCS_BUCKET=$(BUCKET_NAME) R2_ACCOUNT_ID=$(R2_ACCOUNT_ID) R2_BUCKET=$(R2_BUCKET) \
	  PYTHONPATH=. poetry run python scripts/copy_gcs_to_r2.py

# Pause the update tick + daily GC around a manual data rebuild so their
# manifest writes cannot race the rebuild's.
.PHONY: pause-cron resume-cron
pause-cron: ## Pause the five-minute update tick + daily GC + daily TBA sweep + daily refresh-teams + daily avatar fetch schedulers
	-$(GC) scheduler jobs pause $(UPDATE_SCHED) --location $(REGION)
	-$(GC) scheduler jobs pause $(GC_SCHED) --location $(REGION)
	-$(GC) scheduler jobs pause $(TBA_SWEEP_SCHED) --location $(REGION)
	-$(GC) scheduler jobs pause $(REFRESH_TEAMS_SCHED) --location $(REGION)
	-$(GC) scheduler jobs pause $(ICONS_SCHED) --location $(REGION)

resume-cron: ## Resume the schedulers
	-$(GC) scheduler jobs resume $(UPDATE_SCHED) --location $(REGION)
	-$(GC) scheduler jobs resume $(GC_SCHED) --location $(REGION)
	-$(GC) scheduler jobs resume $(TBA_SWEEP_SCHED) --location $(REGION)
	-$(GC) scheduler jobs resume $(REFRESH_TEAMS_SCHED) --location $(REGION)
	-$(GC) scheduler jobs resume $(ICONS_SCHED) --location $(REGION)

# --------------------------------- VERIFY ------------------------------------
.PHONY: smoke verify-web verify-event logs pipeline-logs info
# The season the mirror serves, read from the backend so smoke and verify-web
# follow a season rollover without edits.
CURR_YEAR := $(shell sed -n 's/^CURR_YEAR = //p' $(MAIN_DIR)/backend/src/constants.py)

smoke: ## Run the smoke suite against the mirror
	python3 $(SMOKE) --base-url $(API_URL) --data-url $(API_URL) \
	  --gcs https://storage.googleapis.com --bucket $(BUCKET_NAME) --year $${YEAR:-$(CURR_YEAR)}

verify-web: ## Primary frontend/API + legacy API expect 200; legacy frontend expects a 301 to the primary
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
# read-only: the manifest and site blobs from the blob domain, the event and
# its matches from the API; it exits non-zero when the event page and the API
# disagree, the event is missing from events/YEAR, or an EXPECT_* differs.
.PHONY: verify-trailing pipeline-errors manifest-backup
verify-trailing: ## Trailing state + one event's page vs API. Usage: make verify-trailing YEAR=2026 EVENT=2026mmr [EXPECT_TEAMS=32 EXPECT_MATCHES=40]
	python3 $(MAIN_DIR)/docs/superpowers/rig/verify/trailing.py --bucket-url https://$(BLOB_DOMAIN) --api-url $(API_URL) --year $${YEAR:-2026} --event $${EVENT:-2026mmr} $(if $(EXPECT_TEAMS),--expect-teams $(EXPECT_TEAMS)) $(if $(EXPECT_MATCHES),--expect-matches $(EXPECT_MATCHES))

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
BILL_WINDOW = WHERE DATE(usage_start_time) >= DATE_SUB(CURRENT_DATE(), INTERVAL $(DAYS) DAY)
BQ          = bq query --use_legacy_sql=false --project_id=$(PROJECT_ID) --format=pretty

.PHONY: bill bill-services
bill: ## Per-day gross / free-tier / trial-credit / net spend. Usage: make bill [DAYS=30]
	@$(BQ) 'SELECT DATE(usage_start_time) AS day, ROUND(SUM(cost),2) AS gross, ROUND(SUM($(CREDS_FREE)),2) AS free_tier, ROUND(SUM($(CREDS_PROMO)),2) AS trial_credit, ROUND(SUM($(CREDS_ALL)),2) AS credits, ROUND(SUM(cost)+SUM($(CREDS_ALL)),2) AS net FROM `$(BILLING_TABLE)` $(BILL_WINDOW) GROUP BY day ORDER BY day'

bill-services: ## Gross spend per service over the window. Usage: make bill-services [DAYS=30]
	@$(BQ) 'SELECT service.description AS service, ROUND(SUM(cost),2) AS gross, ROUND(SUM(cost)/COUNT(DISTINCT DATE(usage_start_time)),3) AS per_day FROM `$(BILLING_TABLE)` $(BILL_WINDOW) GROUP BY service HAVING gross > 0 ORDER BY gross DESC'

# ------------------------- ARTIFACT REGISTRY CLEANUP -------------------------
# Every `make ship` pushes a new statbotics-api + statbotics-web-pp image and moves
# the `:latest` tag off the previous one, so the repo accumulates untagged
# versions forever. By 2026-07-30 that was 59 versions / 34.9 GB and $0.11/day
# — the only cost line that grows monotonically, and the largest recurring one
# left after Cloud SQL was decommissioned (see ../BILLING.md).
#
# The policy in artifact-cleanup-policy.json deletes untagged versions older
# than 7 days, with two Keep rules in front of it. Keep beats Delete in
# Artifact Registry regardless of rule order, so the 5 newest versions of each
# package and whatever currently carries `:latest` are never eligible.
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

# --------------------------------- GUARDS / HELP -----------------------------
.PHONY: require-YEAR require-EVENT help
require-YEAR:
	@test -n "$(YEAR)" || { echo "ERROR: set YEAR=<year>, e.g. make $(MAKECMDGOALS) YEAR=2025"; exit 1; }
# ------------------------------ STATIC SITE ----------------------------------
# The site is a static export hosted by Cloudflare as an assets-only Worker
# ($(SITE_WORKER): no script, so a request for a file runs and bills no Worker).
# `ship-site` builds the export from DEPLOY_DIR and uploads it; every address
# whose route points at $(SITE_WORKER) serves the new files at once.
# `site-route` points an address's Worker route at a Worker: the cutover from
# the reverse-proxy Worker to the static site, and the way back, are each one
# run of it. See DEPLOY.md, "Static site".
DATA_DOMAIN   ?= data-statbotics.popcornpenguins.com
PREVIEW_DOMAIN ?= preview-statbotics.popcornpenguins.com
SITE_DOMAIN   ?= $(FRONTEND_DOMAIN)
SITE_WORKER   ?= statbotics-site
PROXY_WORKER  ?= statbotics-proxy
WRANGLER      ?= npx --yes wrangler@4
SITE_ROUTE    := python3 $(MAIN_DIR)/docs/superpowers/rig/deploy/site_route.py
# Carried build files (site_static.py): each ship archives its own `_next/static/`
# files here and uploads earlier builds' files with its export, so HTML a browser
# kept (up to 4 hours) and tabs left open still load their scripts. A shipped
# build is carried until 7 days after the next shipped build. See DEPLOY.md §10.
SITE_STATIC   := python3 $(MAIN_DIR)/docs/superpowers/rig/deploy/site_static.py
SITE_ARCHIVE  ?= gs://$(BUCKET_NAME)/site-builds

.PHONY: export-site ship-site ship-check site-route site-route-show site-route-back
export-site: check-deploy-src ## Build the static export of the site into frontend/out
	cd $(DEPLOY_DIR)/frontend && BACKEND_URL=https://$(API_DOMAIN)/v3/site \
	  BUCKET_URL=https://$(DATA_DOMAIN) PROD=True \
	  NODE_OPTIONS=--max_old_space_size=3072 yarn export

# Order: stage (archive this build's files, add the retained builds' files to out/),
# upload, then mark the build shipped only when the upload succeeded. Every step is
# chained with || exit / && so that, under .ONESHELL, a failure stops the recipe.
ship-site: export-site ## Upload the static export to Cloudflare (Worker $(SITE_WORKER)) with the carried build files; it keeps the preview address as its own
	@test -n "$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN is not set"; exit 1; }
	@test -n "$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID" || { echo "ERROR: POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID is not set"; exit 1; }
	$(SITE_STATIC) stage --archive $(SITE_ARCHIVE) $(DEPLOY_DIR)/frontend/out || exit 1
	cd $(DEPLOY_DIR)/frontend && CLOUDFLARE_API_TOKEN="$$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN" \
	  CLOUDFLARE_ACCOUNT_ID="$$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID" \
	  $(WRANGLER) deploy --name $(SITE_WORKER) --domain $(PREVIEW_DOMAIN) \
	  && $(SITE_STATIC) shipped --archive $(SITE_ARCHIVE) $(DEPLOY_DIR)/frontend/out

ship-check: ## Open one page of each kind at SITE_DOMAIN in a browser; fail on any request to the mirror's server, on HTML or build files kept the wrong time, or on a missing file of the previous shipped build. Usage: make ship-check [SITE_DOMAIN=$(PREVIEW_DOMAIN)]
	python3 $(MAIN_DIR)/docs/superpowers/rig/deploy/ship_check.py --site https://$(SITE_DOMAIN) \
	  --api-host $(API_DOMAIN) --data-url https://$(DATA_DOMAIN) --archive $(SITE_ARCHIVE) --workers

# Read-only GETs at the data address after the rebuild: the live copies, a settled
# event's 404 at its live address, the top-100 file of every past and trailing
# season, and each season's sheet indexes and sheets. One line per miss; exit 1 on any.
.PHONY: check-prepared
check-prepared: ## After a rebuild: check the live copies, top-100 files and icon sheets at the data address (read-only)
	python3 $(MAIN_DIR)/docs/superpowers/rig/deploy/check_prepared.py --data-url https://$(DATA_DOMAIN) --curr $(CURR_YEAR)

# ---------------------------------- TESTS ------------------------------------
# Every suite of the checkout this Makefile is in, each printing its total time.
# `make test` runs all four (the page suite builds a test export, so it is the
# slowest) and fails if any failed. Set UV_CACHE_DIR in the environment for a
# private uv cache.
TEST_BACKEND  = cd $(MAIN_DIR)/backend && uv run --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/ -q
TEST_FRONTEND = cd $(MAIN_DIR)/frontend && node --test --test-reporter=dot tests/*.mjs && yarn -s tsc --noEmit && NEXT_TELEMETRY_DISABLED=1 yarn -s lint
TEST_DEPLOY   = python3 -m unittest discover -s $(MAIN_DIR)/docs/superpowers/rig/deploy -p "test_*.py"
TEST_PAGES    = cd $(MAIN_DIR)/frontend && yarn -s test:pages
# $(call timed,name,command): run the command in a subshell, print its time, keep its status.
timed = _s=$$(date +%s); ( $(2) ); _rc=$$?; echo "$(1): $$(( $$(date +%s) - _s )) s$$( [ $$_rc = 0 ] || echo ' (FAILED)' )"; [ $$_rc = 0 ]

.PHONY: test test-backend test-frontend test-deploy test-pages
test-backend: ## Backend suite (pytest)
	@$(call timed,test-backend,$(TEST_BACKEND))

test-frontend: ## Frontend unit suite, type check and lint
	@$(call timed,test-frontend,$(TEST_FRONTEND))

test-deploy: ## Deploy tooling suite (site_static, ship_check, check_prepared)
	@$(call timed,test-deploy,$(TEST_DEPLOY))

test-pages: ## Contained browser suite of the site's pages (builds a test export)
	@$(call timed,test-pages,$(TEST_PAGES))

test: ## All four suites; prints each one's time and the total
	@t0=$$(date +%s); fail=0; \
	$(call timed,test-backend,$(TEST_BACKEND)) || fail=1; \
	$(call timed,test-frontend,$(TEST_FRONTEND)) || fail=1; \
	$(call timed,test-deploy,$(TEST_DEPLOY)) || fail=1; \
	$(call timed,test-pages,$(TEST_PAGES)) || fail=1; \
	echo "test: $$(( $$(date +%s) - t0 )) s in all$$( [ $$fail = 0 ] || echo ', FAILED' )"; exit $$fail

site-route-show: ## Show which Worker serves the site's address
	$(SITE_ROUTE) show $(FRONTEND_DOMAIN)

site-route: ## Serve the site's address from the static site (the cutover). Undo with `make site-route-back`
	$(SITE_ROUTE) point $(FRONTEND_DOMAIN) $(SITE_WORKER)

site-route-back: ## Serve the site's address from the reverse-proxy Worker and the old frontend service again
	$(SITE_ROUTE) point $(FRONTEND_DOMAIN) $(PROXY_WORKER)

require-EVENT:
	@test -n "$(EVENT)" || { echo "ERROR: set EVENT=<key>, e.g. make $(MAKECMDGOALS) EVENT=2026iri"; exit 1; }

help: ## List targets
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'
