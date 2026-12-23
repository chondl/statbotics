#!/usr/bin/env bash
#
# Reproducible staging deploy for statbotics on Google Cloud.
#
# Sets up the server's side of the stack: GCS bucket + backend Cloud Run
# service + seed Cloud Run job + Cloud Scheduler + Cloudflare records and the
# API's proxy Worker. The site itself is a static export that `make ship`
# uploads to the assets-only Worker `statbotics-site` (DEPLOY.md §10). The API
# Worker `statbotics-api-worker` and its custom domain are made by `make ship`
# too (wrangler deploy from api-worker/); the row store's token is made by
# `make row-store-token` (DEPLOY.md §9), whose Google half is the step
# `row-store-secret` below.
# Idempotent-ish: safe to re-run; most `create` steps are guarded and fall back
# to `update`, and the Cloudflare steps create only what is absent.
#
# ONE SITE, ONE BACKEND, ONE LEGACY REDIRECT. The user-facing domain is
# statbotics.popcornpenguins.com (Cloudflare account "Popcorn Penguins" / zone
# popcornpenguins.com), whose Worker route points at `statbotics-site`. The
# former domain on zone iterativerefinement.com (Cloudflare account #1) is
# LEGACY:
#   - statbotics.iterativerefinement.com       -> 301 to the site
#     (path+query preserved)
#   - api-statbotics.iterativerefinement.com   -> still proxies the backend
#     (kept alive for external API clients that may not follow redirects)
# The backend Cloud Run service, GCS bucket, seed job, and schedulers are
# shared; both zones' api- hostnames proxy the same origin.
#
# Every call to Cloudflare's interface goes through cf_call, which checks the
# answer: a refused call stops the step with a non-zero exit.
#
# NO DATABASE. DB retirement Phase 4 completed 2026-07-27: the Cloud SQL
# instance, the `db-password` secret, the `cloudsql.client` IAM grant, and the
# `statbotics-seed` DB-mode job were all deleted. Serving and the update cycle
# run entirely on GCS Parquet + DuckDB. The `sql` step is gone; do not add it
# back. A final pg_dump of the retired DB lives at
# gs://statbotics-staging-db-final-export/ (private).
#
# Every account-specific value is a variable (see CONFIG). No secrets are baked
# in and none are ever echoed.
#
# SECRETS ARE ENVIRONMENT VARIABLES — ONLY. The canonical store is the
# operator's macOS Keychain; every secret arrives in the shell as an
# environment variable at start (home-directory secret files are fully
# retired). A missing secret fails fast naming the VARIABLE. Variables:
#   TBA_AUTH_KEY                          (step: secrets)
#   R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY (step: secrets — the server's R2
#                                          S3 key, stored as Secret Manager
#                                          entries r2-access-key-id and
#                                          r2-secret-access-key)
#   POPCORNPENGUINS_CLOUDFLARE_API_TOKEN  (steps: dns-pp, proxy, upload-proxies, blobs-retire — PRIMARY zone popcornpenguins.com)
#   POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (steps: dns-pp, proxy, upload-proxies, blobs-retire)
#   CLOUDFLARE_API_TOKEN                  (steps: dns-legacy, proxy-legacy, upload-proxies, blobs-retire — legacy zone iterativerefinement.com)
#   CLOUDFLARE_ACCOUNT_ID                 (steps: dns-legacy, proxy-legacy, upload-proxies, blobs-retire)
#
# Prereqs on the operator machine:
#   - gcloud authenticated (gcloud auth login) with rights to the target project
#   - a billing account linked to the project
#   - curl, python3, git
#   - the secret environment variables above (for the steps being run)
#
# Usage:
#   Edit the CONFIG block (or export the vars), then:
#     ./deploy.sh apis         # enable APIs
#     ./deploy.sh bucket       # create the GCS bucket, private when new; set CORS (an existing bucket's access is left as it is)
#     ./deploy.sh secrets      # create Secret Manager entries + IAM
#     ./deploy.sh images       # build the backend image
#     ./deploy.sh backend      # deploy backend Cloud Run service
#     ./deploy.sh seed         # create + run the schema/seed job
#     ./deploy.sh scheduler    # the five scheduled jobs from sources.json (create or update)
#     ./deploy.sh dns-pp       # PRIMARY zone popcornpenguins.com: the API's record, route and proxy Worker
#     ./deploy.sh dns-legacy   # legacy zone iterativerefinement.com: site 301 + API proxy
#                              #   (REDIRECT_STATUS=302 ./deploy.sh dns-legacy for a temporary redirect)
#     ./deploy.sh all          # everything above, in order
#   Decommissioning steps (DEPLOY.md, "The decommissioning"), run once each, never in `all`:
#     ./deploy.sh proxy        # upload the proxy Worker's script alone, its map naming only the API's address
#     ./deploy.sh blobs-retire # delete both zones' blob Workers, their routes and their DNS records,
#                              #   then make the GCS bucket private (public access prevention enforced)
#   The proxies' scripts are proxy/primary.js and proxy/legacy.js, filled here. Every step
#   that uploads one (dns-pp, dns-legacy, proxy, proxy-legacy, upload-proxies) needs
#   COPY_REQUESTS (0 or 1, ship.env's): with 1 each proxy copies API requests to the API
#   Worker at TEST_ADDRESS.
#     ./deploy.sh proxy-legacy # upload the legacy account's proxy script alone (no record or route)
#   Run by `make row-store-token` and `make copy-token` (row_store_token.py), never in `all`:
#     ./deploy.sh row-store-secret  # the row store's token made once at Google and granted to the
#                                   #   compute account; ROTATE=1 adds a new value
#     ./deploy.sh copy-secret       # the copy token made once at Google, granted to no one (only
#                                   #   the rig reads it, into the Workers); ROTATE=1 adds a new value
#   Run by `make matchday-token` (row_store_token.py --account), never in `all`:
#     ./deploy.sh matchday-token-secret # the match-day rehearsal Worker's token made once at Google
#                                   #   and granted to MATCHDAY_TOKEN_ACCOUNT only; ROTATE=1 adds a value
#   Run by `make ship` (its steps upload-proxies and api-routes), never in `all`:
#     ./deploy.sh upload-proxies    # both accounts' proxy Workers uploaded, the legacy account's
#                                   #   first, then the primary's and its log export; needs
#                                   #   COPY_REQUESTS (0 or 1) and API_ADDRESSES_SERVED_BY (ship.env's)
#     ./deploy.sh api-routes        # the primary API address's route pointed at the routing switch
#                                   #   API_ADDRESSES_SERVED_BY (statbotics-proxy or statbotics-api-worker)
#   Every step that uploads the legacy proxy (dns-legacy, proxy-legacy, upload-proxies) needs
#   API_ADDRESSES_SERVED_BY too: with statbotics-api-worker the legacy proxy forwards every
#   request to the primary API address.
#   Run once by hand before the first `make route-flip-check`, never in `all`:
#     ./deploy.sh route-test-address # the route-test address's placeholder record and its route
#                                    #   naming statbotics-proxy, each created only when absent
#   The match-day rehearsal's own resources (DEPLOY.md, "The match-day rehearsal"; names in
#   matchday.env), never in `all`. Every name they create or change starts with
#   `statbotics-matchday` or `matchday-`, and each step refuses any other:
#     ./deploy.sh matchday-buckets  # the rehearsal bucket (private) and the two rehearsal R2 buckets,
#                                   #   each created only when absent (POPCORNPENGUINS_CLOUDFLARE_*)
#     ./deploy.sh matchday-accounts # the accounts statbotics-matchday and statbotics-matchday-setup and
#                                   #   their bucket roles; the operator may mint the former's tokens
#     ./deploy.sh matchday-secrets  # the stand-in's key (random, made once), then the R2 pair derived
#                                   #   from POPCORNPENGUINS_CLOUDFLARE_API_TOKEN (r2_api.py --derived-key)
#   Run by `make matchday` (matchday_command.py), which writes MATCHDAY_SPEC:
#     ./deploy.sh matchday-services # the stand-in and the rehearsal pipeline as new revisions
#     ./deploy.sh matchday-jobs     # the conductor's, the setup and the row store fill jobs
#     ./deploy.sh matchday-scale-down # the stand-in's minimum set to zero instances
#   The rehearsal's watcher (the watcher plan's unit 7), run by `make matchday` with a watcher
#   PIPELINE and by `make matchday-watcher`; each refuses a name that is not the rehearsal's:
#     ./deploy.sh watcher-image     # backend/Dockerfile.watcher at COMMIT, pushed to Cloudflare's registry
#     ./deploy.sh watcher-deploy    # the starter and its container application, from MATCHDAY_SPEC
#     ./deploy.sh watcher-ready     # wait (READY_BOUND_S) until the grant's calendar names a ready watcher
#     ./deploy.sh matchday-data-address # data-matchday-statbotics… on the rehearsal's site bucket
#     ./deploy.sh matchday-holder   # the rehearsal Worker's ROW_STORE_HOLDER set to HOLDER
#     ./deploy.sh watcher-remove    # the starter and its container application deleted
#     ./deploy.sh matchday-watcher-stop # every running execution of the plain process's job cancelled
#   Run by `make watcher-measure` (the watcher plan's unit 1), with MEASURE_OUT and MEASURE_DATA:
#     ./deploy.sh matchday-measure  # build the measurement image, deploy the Worker and container
#                                   #   application statbotics-matchday-measure, run the measurement
#                                   #   per size, then remove both, the image and measure/ objects
#     ./deploy.sh matchday-measure-remove # remove whatever of those is left
#
set -euo pipefail
# A failed call inside $(…) stops the step too (cf_call is used that way).
shopt -s inherit_errexit

# ------------------------------- CONFIG --------------------------------------
PROJECT_ID="${PROJECT_ID:-statbotics-staging}"
REGION="${REGION:-us-central1}"

# GCS bucket (globally unique; cannot be site_v1/site_dev_v1)
BUCKET_NAME="${BUCKET_NAME:-statbotics-staging-site}"

# Artifact Registry
AR_REPO="${AR_REPO:-statbotics}"

# Cloud Run.
API_SERVICE="${API_SERVICE:-statbotics-api}"
SEED_JOB="${SEED_JOB:-statbotics-seed}"
API_MEMORY="${API_MEMORY:-8Gi}"            # full-stack cycle in the serving container: EPA replay + cycle-start deepcopy + snapshot(24MB) + Parquet serialization + DuckDB cache. Measured peaks: 2Gi OOM @2055MiB, 4Gi OOM @4166MiB. 8Gi (needs >=2 CPU) clears it.
API_CPU="${API_CPU:-2}"                     # 8Gi memory on Cloud Run requires >=2 vCPU
SEED_MEMORY="${SEED_MEMORY:-4Gi}"
MAX_INSTANCES="${MAX_INSTANCES:-2}"

# PRIMARY domains (zone popcornpenguins.com, Cloudflare acct "Popcorn Penguins").
FRONTEND_DOMAIN="${FRONTEND_DOMAIN:-statbotics.popcornpenguins.com}"
API_DOMAIN="${API_DOMAIN:-api-statbotics.popcornpenguins.com}"
# The blob address that proxied the public GCS bucket; only `blobs-retire`
# names it, to delete it (requirements F3.7).
BLOB_DOMAIN="${BLOB_DOMAIN:-blobs-statbotics.popcornpenguins.com}"

# LEGACY domains (zone iterativerefinement.com, Cloudflare acct #1). The
# site's hostname 301s to the primary; api- still proxies the shared backend
# for legacy clients. See the header comment.
LEGACY_FRONTEND_DOMAIN="${LEGACY_FRONTEND_DOMAIN:-statbotics.iterativerefinement.com}"
LEGACY_API_DOMAIN="${LEGACY_API_DOMAIN:-api-statbotics.iterativerefinement.com}"
LEGACY_BLOB_DOMAIN="${LEGACY_BLOB_DOMAIN:-blobs-statbotics.iterativerefinement.com}"
# 301 in steady state; export REDIRECT_STATUS=302 to stage a new target
# reversibly before committing browsers to a permanent redirect.
REDIRECT_STATUS="${REDIRECT_STATUS:-301}"

# Source tree (the merged `staging` branch checkout)
REPO_DIR="${REPO_DIR:-$(cd "$(dirname "$0")/../../../.." && pwd)}"
BACKEND_DIR="${BACKEND_DIR:-$REPO_DIR/backend}"

# Cloudflare's interface and zones. Worker script names are per-account, so
# both accounts can use the same names.
CF_API="${CF_API:-https://api.cloudflare.com/client/v4}"
CF_ZONE_NAME="${CF_ZONE_NAME:-popcornpenguins.com}"
LEGACY_CF_ZONE_NAME="${LEGACY_CF_ZONE_NAME:-iterativerefinement.com}"
WORKER_NAME="${WORKER_NAME:-statbotics-proxy}"
BLOB_WORKER_NAME="${BLOB_WORKER_NAME:-statbotics-blob-proxy}"
# Sets the proxy Worker's log export (make proxy-logs-export), after each upload.
PROXY_LOGS="${PROXY_LOGS:-$REPO_DIR/docs/superpowers/rig/deploy/proxy_logs.py}"
# The two proxy Workers' scripts, filled and uploaded by put_proxy_script and
# put_legacy_proxy_script.
PROXY_DIR="$REPO_DIR/docs/superpowers/rig/deploy/proxy"
# Where both proxies send their copies (ship.env's TEST_ADDRESS).
TEST_ADDRESS="${TEST_ADDRESS:-api-test-statbotics.popcornpenguins.com}"

# The R2 bucket of the site's prepared files (backend/src/google/site_store.py).
# The account id and bucket name are plain settings; the S3 key pair comes
# from Secret Manager (step: secrets). The server requires all of them.
R2_ACCOUNT_ID="${R2_ACCOUNT_ID:-${POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID:-}}"
R2_BUCKET="${R2_BUCKET:-statbotics-site}"
R2_KEY_ID_SECRET="${R2_KEY_ID_SECRET:-r2-access-key-id}"
R2_SECRET_SECRET="${R2_SECRET_SECRET:-r2-secret-access-key}"
# The row store's token in Secret Manager (step: row-store-secret); ROTATE=1 adds a value.
ROW_STORE_TOKEN_SECRET="${ROW_STORE_TOKEN_SECRET:-row-store-token}"
# The copy token in Secret Manager (step: copy-secret), shared by the proxies and the API Worker.
COPY_TOKEN_SECRET="${COPY_TOKEN_SECRET:-copy-token}"
ROTATE="${ROTATE:-}"
# Whether the proxies copy each API request to the API Worker (step: upload-proxies, which
# refuses any value but 0 or 1); `make ship` passes ship.env's.
COPY_REQUESTS="${COPY_REQUESTS:-}"

IMAGE_API="$REGION-docker.pkg.dev/$PROJECT_ID/$AR_REPO/$API_SERVICE:latest"

gc() { gcloud --project="$PROJECT_ID" "$@"; }

# cf_call TOKEN METHOD PATH [BODY] — one call to Cloudflare's interface; prints
# the answer's `result` as JSON. BODY is JSON text, @FILE for a file's bytes, or
# form:METADATA_FILE:SCRIPT_FILE for a Worker script with its metadata. A call that fails, or an answer that is not 2xx with
# "success": true, prints Cloudflare's errors and returns 1, which stops the
# step (set -e).
cf_call() {
  local token="$1" method="$2" path="$3" body="${4:-}" out code
  out="$(mktemp)"
  local args=(-s -X "$method" -H "Authorization: Bearer $token" -o "$out" -w '%{http_code}')
  case "$body" in
    "") ;;
    form:*:*)
      # A Worker script with its metadata, as multipart: form:METADATA_FILE:SCRIPT_FILE.
      local files="${body#form:}"
      args+=(-F "metadata=@${files%%:*};type=application/json" -F "script=@${files#*:};type=application/javascript") ;;
    @*) args+=(-H "Content-Type: application/javascript" --data-binary "$body") ;;
    *) args+=(-H "Content-Type: application/json" --data "$body") ;;
  esac
  if ! code="$(curl "${args[@]}" "$CF_API$path")"; then
    rm -f "$out"
    echo "ERROR: Cloudflare $method $path: no answer" >&2
    return 1
  fi
  if ! python3 -c 'import json, sys
code, path = sys.argv[1], sys.argv[2]
try:
    answer = json.load(open(path))
except ValueError:
    answer = {}
if not (code.startswith("2") and answer.get("success") is True):
    sys.stderr.write("HTTP %s: %s\n" % (code, json.dumps(answer.get("errors"))))
    sys.exit(1)
print(json.dumps(answer.get("result")))' "$code" "$out"; then
    rm -f "$out"
    echo "ERROR: Cloudflare refused $method $path" >&2
    return 1
  fi
  rm -f "$out"
}

# cf_zone TOKEN ZONE_NAME — the zone's id; no zone of that name for the token fails.
cf_zone() {
  local found
  found="$(cf_call "$1" GET "/zones?name=$2")"
  python3 -c 'import json, sys
zones = json.loads(sys.argv[1]) or []
if not zones:
    sys.exit("ERROR: no zone %s for this token" % sys.argv[2])
print(zones[0]["id"])' "$found" "$2"
}

# cf_ids JSON KEY VALUE — the ids of the result's items whose KEY equals VALUE.
cf_ids() {
  python3 -c 'import json, sys
for item in json.loads(sys.argv[1]) or []:
    if item.get(sys.argv[2]) == sys.argv[3]:
        print(item["id"])' "$1" "$2" "$3"
}

# cf_ensure_record TOKEN ZONE NAME — a proxied placeholder AAAA record for NAME
# (a full host name), created only when the zone has none of that name.
cf_ensure_record() {
  local token="$1" zone="$2" name="$3" found
  found="$(cf_call "$token" GET "/zones/$zone/dns_records?name=$name")"
  if [ -z "$(cf_ids "$found" name "$name")" ]; then
    cf_call "$token" POST "/zones/$zone/dns_records" \
      "{\"type\":\"AAAA\",\"name\":\"$name\",\"content\":\"100::\",\"proxied\":true}" >/dev/null
  fi
}

# cf_ensure_route TOKEN ZONE HOST SCRIPT — the Worker route HOST/* to SCRIPT,
# created only when the zone has no route of that pattern.
cf_ensure_route() {
  local token="$1" zone="$2" host="$3" script="$4" found
  found="$(cf_call "$token" GET "/zones/$zone/workers/routes")"
  if [ -z "$(cf_ids "$found" pattern "$host/*")" ]; then
    cf_call "$token" POST "/zones/$zone/workers/routes" \
      "{\"pattern\":\"$host/*\",\"script\":\"$script\"}" >/dev/null
  fi
}

# api_host — the API service's run.app host name.
api_host() {
  local url
  url="$(gc run services describe "$API_SERVICE" --region="$REGION" --format='value(status.url)')"
  if [ -z "$url" ]; then
    echo "ERROR: no run.app address read for $API_SERVICE" >&2
    return 1
  fi
  printf '%s' "${url#https://}"
}

# require_env VAR — print the secret from the environment variable VAR, or
# fail fast naming the VARIABLE. Secrets come exclusively from the operator's
# environment (Keychain-backed); there is no file fallback.
require_env() {
  local var="$1" val
  val="${!var:-}"
  if [ -z "$val" ]; then
    echo "ERROR: \$$var is not set. It is provided by the operator's environment — declare it there, then re-run." >&2
    return 1
  fi
  printf '%s' "$val"
}

# ------------------------------- STEPS ---------------------------------------

step_apis() {
  gc services enable \
    run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com secretmanager.googleapis.com \
    cloudscheduler.googleapis.com storage.googleapis.com compute.googleapis.com
}

# The pipeline's bucket. No page or client reads it (pages read R2); the server
# and its jobs read it as the service account they run as (step: secrets), the
# rig as the operator. A bucket this step creates is private from the start
# (public access prevention enforced). An existing bucket's access is left as it
# is: production's stays publicly readable while the old blob addresses still
# answer from it, and `blobs-retire` makes it private once they are gone
# (make_bucket_private, decommissioning step 8).
step_bucket() {
  gc storage buckets create "gs://$BUCKET_NAME" \
    --location="$REGION" --uniform-bucket-level-access --public-access-prevention 2>/dev/null || true
  # The legacy origin stays in CORS: tabs opened before the 301 cutover keep
  # fetching blobs with the old Origin until their next full page load.
  local cors; cors="$(mktemp)"
  cat > "$cors" <<EOF
[{"origin":["https://$FRONTEND_DOMAIN","https://$LEGACY_FRONTEND_DOMAIN","http://localhost:3000"],
  "responseHeader":["Content-Type","Cache-Control"],
  "method":["GET","HEAD","OPTIONS"],"maxAgeSeconds":3600}]
EOF
  gc storage buckets update "gs://$BUCKET_NAME" --cors-file="$cors"
  rm -f "$cors"
}

# make_bucket_private — enforce public access prevention on the pipeline's
# bucket, so no allUsers or allAuthenticatedUsers binding can take effect, and
# remove every such binding (the one left from when pages read the bucket
# directly). Run by `blobs-retire` after the blob addresses, the bucket's last
# readers without credentials, are deleted.
make_bucket_private() {
  gc storage buckets update "gs://$BUCKET_NAME" --public-access-prevention
  local member policy
  policy="$(gc storage buckets get-iam-policy "gs://$BUCKET_NAME" --format=json)"
  for member in allUsers allAuthenticatedUsers; do
    while read -r role; do
      [ -n "$role" ] || continue
      gc storage buckets remove-iam-policy-binding "gs://$BUCKET_NAME" --member="$member" --role="$role"
    done <<< "$(python3 -c 'import json, sys
for b in json.load(sys.stdin)["bindings"]:
    if sys.argv[1] in b["members"]:
        print(b["role"])' "$member" <<< "$policy")"
  done
  echo "blobs-retire: bucket $BUCKET_NAME private (public access prevention enforced)"
}

# put_secret NAME VALUE — create the Secret Manager entry, or add a version.
put_secret() {
  local name="$1" value="$2"
  printf '%s' "$value" | gc secrets create "$name" --data-file=- --replication-policy=automatic 2>/dev/null \
    || printf '%s' "$value" | gc secrets versions add "$name" --data-file=-
}

step_secrets() {
  local tba r2_id r2_secret
  tba="$(require_env TBA_AUTH_KEY)"
  r2_id="$(require_env R2_ACCESS_KEY_ID)"
  r2_secret="$(require_env R2_SECRET_ACCESS_KEY)"
  put_secret tba-auth-key "$tba"
  put_secret "$R2_KEY_ID_SECRET" "$r2_id"
  put_secret "$R2_SECRET_SECRET" "$r2_secret"
  gc artifacts repositories create "$AR_REPO" --repository-format=docker \
    --location="$REGION" 2>/dev/null || true

  local num sa s
  num="$(gc projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  sa="${num}-compute@developer.gserviceaccount.com"
  for s in tba-auth-key "$R2_KEY_ID_SECRET" "$R2_SECRET_SECRET"; do
    gc secrets add-iam-policy-binding "$s" \
      --member="serviceAccount:$sa" --role=roles/secretmanager.secretAccessor
  done
  gc storage buckets add-iam-policy-binding "gs://$BUCKET_NAME" \
    --member="serviceAccount:$sa" --role=roles/storage.objectAdmin
}

# The row store's token at Google (interfaces 1 and 11), run by `make row-store-token`
# through row_store_token.py: when Secret Manager has no $ROW_STORE_TOKEN_SECRET, it is
# created with a random 32-byte value (URL-safe base64) piped straight into gcloud's
# standard input; with ROTATE=1 a secret that exists gains a new version the same way.
# Every run ensures the compute service account may read it. The value is never in a
# variable, an argument, a file or the output. Prints `row-store-secret: <created|exists|
# rotated>, granted`.
new_row_store_token() {
  python3 -c 'import secrets, sys; sys.stdout.write(secrets.token_urlsafe(32))'
}

# ensure_token_secret NAME — the secret NAME made with a new random value when Secret Manager
# has none, or given a new version when ROTATE=1; prints `created`, `rotated` or `exists`.
ensure_token_secret() {
  local name="$1" listed
  listed="$(gc secrets list --filter="name:$name" --format='value(name)')"
  if ! python3 -c 'import sys
names = [l.strip().split("/")[-1] for l in sys.argv[2].splitlines()]
sys.exit(0 if sys.argv[1] in names else 1)' "$name" "$listed"; then
    new_row_store_token | gc secrets create "$name" --replication-policy=automatic --data-file=- >/dev/null
    echo created
  elif [ "$ROTATE" = 1 ]; then
    new_row_store_token | gc secrets versions add "$name" --data-file=- >/dev/null
    echo rotated
  else
    echo exists
  fi
}

step_row_store_secret() {
  local name="$ROW_STORE_TOKEN_SECRET" state num
  state="$(ensure_token_secret "$name")"
  num="$(gc projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  if [ -z "$num" ]; then
    echo "ERROR: no project number read for $PROJECT_ID" >&2
    return 1
  fi
  gc secrets add-iam-policy-binding "$name" \
    --member="serviceAccount:${num}-compute@developer.gserviceaccount.com" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  echo "row-store-secret: $state, granted"
}

# The copy token at Google (interfaces 1, 10 and 11), run by `make copy-token` through
# row_store_token.py: made or rotated as the row store's token is, its value never in a
# variable, an argument, a file or the output. No account of Google's is granted it: only
# the rig reads it, into the API Worker and the two proxies. Prints `copy-secret:
# <created|exists|rotated>`.
step_copy_secret() {
  local state
  state="$(ensure_token_secret "$COPY_TOKEN_SECRET")"
  echo "copy-secret: $state"
}

# The match-day rehearsal Worker's row store token at Google, run by `make matchday-token`
# through row_store_token.py --account: made or rotated as the row store's token is, its value
# never in a variable, an argument, a file or the output; granted to the one account
# MATCHDAY_TOKEN_ACCOUNT (never the compute account production runs as), and the secret's
# policy read back must name no other member. Needs MATCHDAY_TOKEN_SECRET and
# MATCHDAY_TOKEN_ACCOUNT. Prints `matchday-token-secret: <created|exists|rotated>, granted to
# <account> only`.
step_matchday_token_secret() {
  local name="${MATCHDAY_TOKEN_SECRET:?MATCHDAY_TOKEN_SECRET is not set}"
  local account="${MATCHDAY_TOKEN_ACCOUNT:?MATCHDAY_TOKEN_ACCOUNT is not set}"
  local member="serviceAccount:${account}@${PROJECT_ID}.iam.gserviceaccount.com" state policy
  state="$(ensure_token_secret "$name")"
  gc secrets add-iam-policy-binding "$name" --member="$member" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  policy="$(gc secrets get-iam-policy "$name" --format=json)"
  python3 -c 'import json, sys
member, policy = sys.argv[1], json.loads(sys.argv[2])
others = sorted({m for b in policy["bindings"] for m in b["members"] if m != member})
if others:
    sys.exit("ERROR: the secret is also granted to " + ", ".join(others) + "; it must be granted to " + member + " only")' \
    "$member" "$policy"
  echo "matchday-token-secret: $state, granted to $account only"
}

step_images() {
  ( cd "$BACKEND_DIR" && gc builds submit --tag "$IMAGE_API" --timeout=1200 . )
}

# Serve /v3 from DuckDB-over-Parquet (API_BACKEND=duckdb). There is no
# database and no flag to disable one — that is simply how the backend works
# (DB retirement completed 2026-07-27).
#
# BACKEND_URL is a required setting (src/settings.py). The pipeline's
# self-calls (update_curr_year_background and the chained re-render) reach the
# data router through it, which on this single-container mirror is the SAME
# service.
API_BACKEND="${API_BACKEND:-duckdb}"

# The R2 settings every server process holds (the service and its jobs): the
# account and bucket as plain settings, the key pair from Secret Manager.
R2_ENV_VARS="R2_ACCOUNT_ID=$R2_ACCOUNT_ID|R2_BUCKET=$R2_BUCKET"
R2_SECRET_VARS="R2_ACCESS_KEY_ID=$R2_KEY_ID_SECRET:latest,R2_SECRET_ACCESS_KEY=$R2_SECRET_SECRET:latest"

require_r2_account() {
  if [ -z "$R2_ACCOUNT_ID" ]; then
    echo "ERROR: \$R2_ACCOUNT_ID (or \$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID) is not set." >&2
    return 1
  fi
}

# First-time creation of the service. `make ship` then rolls it with
# `services update`, which keeps these settings and sets the release's own
# (RELEASE_COMMIT, SENTRY_DSN, R2_PRIVATE_BUCKET).
#
# BACKEND_URL is the service's own run.app address, known only once the service exists:
# it is read after the create and set at once (every roll sets it again), so the
# pipeline's own calls never go to an API address, which answers them 404 once the API
# Worker serves it (the plan's decision 24). The setting is read at a call, not at start.
step_backend() {
  require_r2_account
  local env="PROD=True|GCS_BUCKET=$BUCKET_NAME|API_BACKEND=$API_BACKEND|$R2_ENV_VARS"
  local secrets="TBA_AUTH_KEY=tba-auth-key:latest,$R2_SECRET_VARS"
  gc run deploy "$API_SERVICE" \
    --image="$IMAGE_API" --region="$REGION" --platform=managed \
    --allow-unauthenticated \
    --set-env-vars="^|^$env" \
    --set-secrets="$secrets" \
    --min-instances=0 --max-instances="$MAX_INSTANCES" \
    --cpu="$API_CPU" --memory="$API_MEMORY" --timeout=3600
  local url
  url="$(gc run services describe "$API_SERVICE" --region="$REGION" --format='value(status.url)')"
  if [ -z "$url" ]; then
    echo "ERROR: no run.app address read for $API_SERVICE after its creation" >&2
    return 1
  fi
  gc run services update "$API_SERVICE" --region="$REGION" --update-env-vars="BACKEND_URL=$url"
}

step_seed() {
  # Db-less stand-up (DB retirement Phase 4, 2026-07-27). The old DB-mode seed
  # (create_all + a DB-backed cycle) is gone along with the instance.
  #
  # reset_all_years re-ingests 2002..present from TBA and publishes every year's
  # Parquet + hist/ blobs, then the current-year cycle + refresh_teams render the
  # teams/ and team/{num} blobs. That IS the whole datastore now — there is
  # nothing else to seed. The TBA persistent cache makes this ~5-8 min on a warm
  # bucket; from a cold bucket it is bounded by TBA fetch time, hence the 2 h
  # task timeout.
  local seed='import src.db.models; from src.data.main import reset_all_years, refresh_teams, update_curr_year; reset_all_years(); refresh_teams(); update_curr_year(partial=True, tba_partial=True); print("SEED_COMPLETE")'
  require_r2_account
  local env="PROD=True|GCS_BUCKET=$BUCKET_NAME|$R2_ENV_VARS" secrets="TBA_AUTH_KEY=tba-auth-key:latest,$R2_SECRET_VARS"
  gc run jobs delete "$SEED_JOB" --region="$REGION" --quiet 2>/dev/null || true
  gc run jobs create "$SEED_JOB" \
    --image="$IMAGE_API" --region="$REGION" \
    --set-env-vars="^|^$env" \
    --set-secrets="$secrets" \
    --command=python --args="^@@@^-c@@@$seed" \
    --cpu=2 --memory="$SEED_MEMORY" --task-timeout=7200 --max-retries=0
  gc run jobs execute "$SEED_JOB" --region="$REGION" --wait
}

# The five scheduled jobs, from the sources table (backend/src/failures/sources.json,
# the only place sources and schedules are defined): each source with a `job` gets a
# Cloud Scheduler job of that name calling its `route` on the server's run.app address
# (never a Cloudflare address, so a long run is not cut off at the edge), GET, on its
# `schedule` in UTC, with its `deadline_s` (1800 s, Cloud Scheduler's maximum) and no
# retries. A job that exists is updated to match; an absent one is created.
step_scheduler() {
  local api_url sources rows name job schedule route deadline
  api_url="$(gc run services describe "$API_SERVICE" --region="$REGION" --format='value(status.url)')"
  if [ -z "$api_url" ]; then
    echo "ERROR: no run.app address read for $API_SERVICE" >&2
    return 1
  fi
  sources="${SOURCES_JSON:-$REPO_DIR/backend/src/failures/sources.json}"
  rows="$(python3 -c 'import json, sys
for s in json.load(open(sys.argv[1]))["sources"]:
    if s["job"]:
        print("|".join([s["name"], s["job"], s["schedule"], s["route"], str(s["deadline_s"])]))' "$sources")"
  while IFS='|' read -r name job schedule route deadline; do
    local flags=(--location="$REGION" --schedule="$schedule" --time-zone=Etc/UTC
      --uri="$api_url$route" --http-method=GET --attempt-deadline="${deadline}s"
      --max-retry-attempts=0 --description="statbotics source $name: GET $route")
    if gc scheduler jobs describe "$job" --location="$REGION" >/dev/null 2>&1; then
      gc scheduler jobs update http "$job" "${flags[@]}"
      echo "scheduler: $job updated ($schedule, $route)"
    else
      gc scheduler jobs create http "$job" "${flags[@]}"
      echo "scheduler: $job created ($schedule, $route)"
    fi
  done <<< "$rows"
}

# The copy switch of both proxies (the server on Cloudflare, phase 2): `1` copies each
# API request to the API Worker at the test address, `0` copies nothing. Required, with
# no default, by every step that uploads a proxy: `make ship` passes ship.env's value.
require_copy_requests() {
  case "${COPY_REQUESTS:-}" in
    0|1) printf '%s' "$COPY_REQUESTS" ;;
    *) echo "ERROR: \$COPY_REQUESTS must be 0 or 1 (ship.env's COPY_REQUESTS), not '${COPY_REQUESTS:-}'." >&2
       return 1 ;;
  esac
}

# The routing switch (the server on Cloudflare, phase 3; ship.env's API_ADDRESSES_SERVED_BY):
# the Worker that answers the API addresses, exactly `statbotics-proxy` or
# `statbotics-api-worker`. Required, with no default, by every step that uploads the legacy
# proxy (whose forward it switches) and by `api-routes`.
require_served_by() {
  case "${API_ADDRESSES_SERVED_BY:-}" in
    statbotics-proxy|statbotics-api-worker) printf '%s' "$API_ADDRESSES_SERVED_BY" ;;
    *) echo "ERROR: \$API_ADDRESSES_SERVED_BY must be statbotics-proxy or statbotics-api-worker (ship.env's)," \
         "not '${API_ADDRESSES_SERVED_BY:-}'." >&2
       return 1 ;;
  esac
}

# proxy_script FILE NAME=VALUE… — the proxy script FILE (proxy/primary.js or
# proxy/legacy.js) with each placeholder `__NAME__` replaced by its VALUE; fails when
# one is left unfilled.
proxy_script() {
  local file="$1" text pair key value left
  shift
  text="$(cat "$file")"
  for pair in "$@"; do
    key="${pair%%=*}"; value="${pair#*=}"
    text="${text//"__${key}__"/"$value"}"
  done
  left="$(grep -oE '__[A-Z_]+__' <<< "$text" | sort -u | tr '\n' ' ' || true)"
  if [ -n "$left" ]; then
    echo "ERROR: $file: placeholders left unfilled: $left" >&2
    return 1
  fi
  printf '%s\n' "$text"
}

# put_proxy_script TOKEN ACCOUNT API_DOMAIN API_HOST — upload the PRIMARY
# zone's reverse-proxy Worker (proxy/primary.js), whose map names only the API's
# address: it rewrites Host to the run.app origin (Cloud Run routes by host) and,
# with COPY_REQUESTS 1, copies each API request to the API Worker. The site's
# address is served by the assets-only Worker `statbotics-site`, never by it.
put_proxy_script() {
  local token="$1" account="$2" api_domain="$3" api_host="$4" copy script
  copy="$(require_copy_requests)"
  script="$(proxy_script "$PROXY_DIR/primary.js" "API_DOMAIN=$api_domain" "API_HOST=$api_host" \
    "COPY_REQUESTS=$copy" "TEST_ADDRESS=$TEST_ADDRESS")"
  put_worker_script "$token" "$account" "$script" || return 1
  # An upload resets the Worker's observability setting to none (seen Wed
  # 12-16), which would stop its exceptions reaching Sentry: set it again.
  python3 "$PROXY_LOGS" || return 1
}

# put_worker_script TOKEN ACCOUNT SCRIPT — upload the account's `statbotics-proxy` with
# SCRIPT's text, as multipart with its metadata: the compatibility date every Worker the rig
# uploads runs at (compatibility_date.py: api-worker/wrangler.toml's, the date the proxies'
# tests run at), and the Worker's secrets kept from its previous version (its COPY_TOKEN).
put_worker_script() {
  local token="$1" account="$2" script="$3" date worker meta
  date="$(python3 "$REPO_DIR/docs/superpowers/rig/deploy/compatibility_date.py" "$REPO_DIR/api-worker/wrangler.toml")"
  worker="$(mktemp).js"
  meta="$(mktemp).json"
  printf '%s\n' "$script" > "$worker"
  printf '{"body_part":"script","compatibility_date":"%s","keep_bindings":["secret_text"]}\n' "$date" > "$meta"
  if ! cf_call "$token" PUT "/accounts/$account/workers/scripts/$WORKER_NAME" "form:$meta:$worker" >/dev/null; then
    rm -f "$worker" "$meta"
    return 1
  fi
  rm -f "$worker" "$meta"
}

# The PRIMARY zone's edge config for the API: its proxied placeholder AAAA
# record (so the Worker route intercepts), the proxy Worker and its route, each
# created only when absent. The site's record and route belong to the static
# site (DEPLOY.md §10) and are left as they are.
step_dns_pp() {
  local token account zone host
  token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  account="$(require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)"
  zone="$(cf_zone "$token" "$CF_ZONE_NAME")"
  host="$(api_host)"
  cf_ensure_record "$token" "$zone" "$API_DOMAIN"
  put_proxy_script "$token" "$account" "$API_DOMAIN" "$host"
  cf_ensure_route "$token" "$zone" "$API_DOMAIN" "$WORKER_NAME"
}

# Decommissioning step 2: one checked upload of the proxy Worker's script,
# its map naming only the API's address, then its log export set again (the
# upload resets it), and nothing else.
step_proxy() {
  local token account host
  token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  account="$(require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)"
  host="$(api_host)"
  put_proxy_script "$token" "$account" "$API_DOMAIN" "$host"
}

# Phase 2 of the server on Cloudflare (interfaces 10 and 11): `make ship` uploads both
# accounts' proxy Workers at every ship, after the API Worker, so the proxies' code and
# their COPY_REQUESTS switch are the release's. The legacy account's goes first, then the
# primary's and its log export (put_proxy_script), which the upload resets. Every variable
# is read before the first upload, so a missing one uploads nothing; a refused upload stops
# the step there.
step_upload_proxies() {
  local pp_token pp_account legacy_token legacy_account host
  require_copy_requests >/dev/null
  require_served_by >/dev/null
  pp_token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  pp_account="$(require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)"
  legacy_token="$(require_env CLOUDFLARE_API_TOKEN)"
  legacy_account="$(require_env CLOUDFLARE_ACCOUNT_ID)"
  host="$(api_host)"
  # The legacy account's first: a refusal there leaves the primary account's production as
  # the previous ship left it. Each outcome is a line of the ship log. Each account's upload
  # runs as its own step (a process of its own, so `set -e` holds inside it).
  if ! bash "${BASH_SOURCE[0]}" proxy-legacy; then
    echo "upload-proxies: stopped in the legacy account; the primary account's proxy is unchanged" \
      "(the previous release's); the legacy account's proxy may hold the new script without its log export"
    return 1
  fi
  echo "upload-proxies: the legacy account's proxy uploaded and its log export set"
  if ! bash "${BASH_SOURCE[0]}" proxy; then
    echo "upload-proxies: stopped in the primary account; the legacy account's proxy is this release's," \
      "the primary account's may hold the new script without its log export"
    return 1
  fi
  echo "upload-proxies: the primary account's proxy uploaded and its log export set"
}

# The ship's step `api-routes` (the server on Cloudflare, phase 3; interfaces 16.2), after the
# roll: the primary zone's Worker route `$API_DOMAIN/*` names the routing switch
# API_ADDRESSES_SERVED_BY. It reads the zone's routes, finds that one (none is a failure
# naming it) and writes `{"pattern", "script"}` to it only when it names another Worker; one
# write, so no request finds no Worker. Prints `api-routes: <pattern> names <script>
# (changed|unchanged)`. The proxy script is uploaded at every ship, so the switch set back
# restores it by one ship.
step_api_routes() {
  local served token zone found pattern route id current
  served="$(require_served_by)"
  token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  zone="$(cf_zone "$token" "$CF_ZONE_NAME")"
  found="$(cf_call "$token" GET "/zones/$zone/workers/routes")"
  pattern="$API_DOMAIN/*"
  route="$(python3 -c 'import json, sys
hits = [r for r in json.loads(sys.argv[1]) or [] if r.get("pattern") == sys.argv[2]]
if not hits:
    sys.exit("ERROR: no Worker route %s in the zone" % sys.argv[2])
if len(hits) > 1:
    sys.exit("ERROR: %d Worker routes %s in the zone, expected one" % (len(hits), sys.argv[2]))
print(hits[0]["id"], hits[0].get("script") or "-")' "$found" "$pattern")"
  read -r id current <<< "$route"
  if [ "$current" = "$served" ]; then
    echo "api-routes: $pattern names $served (unchanged)"
    return 0
  fi
  cf_call "$token" PUT "/zones/$zone/workers/routes/$id" "{\"pattern\":\"$pattern\",\"script\":\"$served\"}" >/dev/null
  echo "api-routes: $pattern names $served (changed)"
}

# The route-test address (interfaces 16.1), made once by hand before `make route-flip-check`:
# its proxied placeholder record and its Worker route naming the proxy, each created only when
# absent, as `dns-pp` makes the API address's.
ROUTE_TEST_DOMAIN="${ROUTE_TEST_DOMAIN:-api-route-test-statbotics.popcornpenguins.com}"
step_route_test_address() {
  local token zone
  token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  zone="$(cf_zone "$token" "$CF_ZONE_NAME")"
  cf_ensure_record "$token" "$zone" "$ROUTE_TEST_DOMAIN"
  cf_ensure_route "$token" "$zone" "$ROUTE_TEST_DOMAIN" "$WORKER_NAME"
  echo "route-test-address: $ROUTE_TEST_DOMAIN/* routed to $WORKER_NAME"
}

# retire_blob_address TOKEN ACCOUNT ZONE_NAME BLOB_DOMAIN — delete the blob
# address's Worker routes, its DNS records and the Worker
# `statbotics-blob-proxy` of the account, in that order. Each answer is checked;
# a refused call stops the step and nothing after it runs.
retire_blob_address() {
  local token="$1" account="$2" zone_name="$3" blob_domain="$4" zone found id
  zone="$(cf_zone "$token" "$zone_name")"
  found="$(cf_call "$token" GET "/zones/$zone/workers/routes")"
  for id in $(cf_ids "$found" pattern "$blob_domain/*"); do
    cf_call "$token" DELETE "/zones/$zone/workers/routes/$id" >/dev/null
    echo "blobs-retire: route $blob_domain/* deleted"
  done
  found="$(cf_call "$token" GET "/zones/$zone/dns_records?name=$blob_domain")"
  for id in $(cf_ids "$found" name "$blob_domain"); do
    cf_call "$token" DELETE "/zones/$zone/dns_records/$id" >/dev/null
    echo "blobs-retire: record $blob_domain deleted"
  done
  cf_call "$token" DELETE "/accounts/$account/workers/scripts/$BLOB_WORKER_NAME" >/dev/null
  echo "blobs-retire: Worker $BLOB_WORKER_NAME deleted in $zone_name's account"
}

# Decommissioning step 8 (requirements F3.7): both zones' blob addresses go,
# then the pipeline's bucket, which they were the last to read without
# credentials, becomes private. A refused call stops the step before the bucket.
step_blobs_retire() {
  local token account
  token="$(require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN)"
  account="$(require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID)"
  retire_blob_address "$token" "$account" "$CF_ZONE_NAME" "$BLOB_DOMAIN"
  token="$(require_env CLOUDFLARE_API_TOKEN)"
  account="$(require_env CLOUDFLARE_ACCOUNT_ID)"
  retire_blob_address "$token" "$account" "$LEGACY_CF_ZONE_NAME" "$LEGACY_BLOB_DOMAIN"
  make_bucket_private
}

# Legacy zone (iterativerefinement.com) edge config, cut over 2026-08-29:
#   - $LEGACY_FRONTEND_DOMAIN  -> redirect ($REDIRECT_STATUS, default 301) to
#     https://$FRONTEND_DOMAIN preserving path + query
#   - $LEGACY_API_DOMAIN       -> proxies the backend (legacy API clients)
# Create-only for DNS records/routes; the only overwrite is the PUT of the
# statbotics-proxy Worker script in acct #1. Nothing else in the zone is touched.
step_dns_legacy() {
  local token account zone api_host name
  require_copy_requests >/dev/null
  require_served_by >/dev/null
  token="$(require_env CLOUDFLARE_API_TOKEN)"
  account="$(require_env CLOUDFLARE_ACCOUNT_ID)"
  zone="$(cf_zone "$token" "$LEGACY_CF_ZONE_NAME")"
  api_host="$(api_host)"

  for name in "$LEGACY_FRONTEND_DOMAIN" "$LEGACY_API_DOMAIN"; do
    cf_ensure_record "$token" "$zone" "$name"
  done

  put_legacy_proxy_script "$token" "$account" "$api_host"
  for name in "$LEGACY_FRONTEND_DOMAIN" "$LEGACY_API_DOMAIN"; do
    cf_ensure_route "$token" "$zone" "$name" "$WORKER_NAME"
  done
}

# put_legacy_proxy_script TOKEN ACCOUNT API_HOST — upload the legacy account's
# `statbotics-proxy` (proxy/legacy.js): the site's legacy address redirected, and the
# legacy API address, by the routing switch API_ADDRESSES_SERVED_BY, either proxied to the
# run.app origin and, with COPY_REQUESTS 1, copied to the API Worker (`statbotics-proxy`), or
# forwarded to the primary API address API_DOMAIN (`statbotics-api-worker`); then its log
# export (proxy_logs.py --account legacy).
put_legacy_proxy_script() {
  local token="$1" account="$2" api_host="$3" copy served script
  copy="$(require_copy_requests)"
  served="$(require_served_by)"
  script="$(proxy_script "$PROXY_DIR/legacy.js" "LEGACY_FRONTEND_DOMAIN=$LEGACY_FRONTEND_DOMAIN" \
    "FRONTEND_DOMAIN=$FRONTEND_DOMAIN" "REDIRECT_STATUS=$REDIRECT_STATUS" \
    "LEGACY_API_DOMAIN=$LEGACY_API_DOMAIN" "API_HOST=$api_host" \
    "COPY_REQUESTS=$copy" "TEST_ADDRESS=$TEST_ADDRESS" \
    "SERVED_BY=$served" "API_DOMAIN=$API_DOMAIN")"
  put_worker_script "$token" "$account" "$script" || return 1
  # Its log export set again with the legacy account's own variables, so a failing copy
  # there reaches Sentry too.
  python3 "$PROXY_LOGS" --account legacy || return 1
}

# One checked upload of the legacy account's proxy script alone (no record or route
# touched).
step_proxy_legacy() {
  local token account
  require_copy_requests >/dev/null
  require_served_by >/dev/null
  token="$(require_env CLOUDFLARE_API_TOKEN)"
  account="$(require_env CLOUDFLARE_ACCOUNT_ID)"
  put_legacy_proxy_script "$token" "$account" "$(api_host)"
}

# ------------------------------ THE MATCH-DAY REHEARSAL ------------------------------
# docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md. Its names are matchday.env's;
# none is production's (test_matchday_rig.py holds it). Nothing here changes a production
# resource but one read-only role: the setup account may read production's bucket.
MATCHDAY_ENV_FILE="${MATCHDAY_ENV_FILE:-$REPO_DIR/backend/matchday/matchday.env}"
R2_API="${R2_API:-$REPO_DIR/docs/superpowers/rig/deploy/r2_api.py}"

# matchday_name NAME — NAME, refused unless it is the rehearsal's own (statbotics-matchday… or
# matchday-…), so no slip in a setting can make these steps touch a production resource.
matchday_name() {
  case "$1" in
    statbotics-matchday|statbotics-matchday-*|matchday-*) printf '%s' "$1" ;;
    *) echo "ERROR: '$1' is not a name of the match-day rehearsal; refused" >&2; return 1 ;;
  esac
}

# load_matchday — matchday.env's names, every resource name checked before any step acts.
load_matchday() {
  local name
  # shellcheck disable=SC1090
  . "$MATCHDAY_ENV_FILE"
  for name in "$MATCHDAY_GCS_BUCKET" "$MATCHDAY_R2_BUCKET" "$MATCHDAY_R2_PRIVATE_BUCKET" "$MATCHDAY_INPUTS_BUCKET" \
      "$MATCHDAY_STAND_IN_SERVICE" "$MATCHDAY_PIPELINE_SERVICE" "$MATCHDAY_CONDUCTOR_JOB" "$MATCHDAY_SETUP_JOB" \
      "$MATCHDAY_FILL_JOB" "$MATCHDAY_ACCOUNT" "$MATCHDAY_SETUP_ACCOUNT" "$MATCHDAY_TBA_KEY_SECRET" \
      "$MATCHDAY_ROW_STORE_TOKEN_SECRET" "$MATCHDAY_R2_KEY_ID_SECRET" "$MATCHDAY_R2_SECRET_SECRET"; do
    matchday_name "$name" >/dev/null
  done
  for name in "$MATCHDAY_WATCHER_JOB" "$MATCHDAY_STARTER_TOKEN_SECRET" "$MATCHDAY_STARTER" "$MATCHDAY_DATA_ADDRESS"; do
    watcher_name "$name" >/dev/null
  done
}

# watcher_name NAME — NAME, refused unless it is the rehearsal's own: a matchday_name, or
# exactly the starter or the data address the watcher's design names for the rehearsal
# (matchday_watcher.py's WATCHER_NAMES applies the same rule).
watcher_name() {
  case "$1" in
    statbotics-watcher-matchday|data-matchday-statbotics.popcornpenguins.com) printf '%s' "$1" ;;
    *) matchday_name "$1" ;;
  esac
}

matchday_email() {
  printf '%s@%s.iam.gserviceaccount.com' "$1" "$PROJECT_ID"
}

step_matchday_buckets() {
  load_matchday
  local b
  b="$(matchday_name "$MATCHDAY_GCS_BUCKET")"
  if gc storage buckets describe "gs://$b" --format='value(name)' >/dev/null 2>&1; then
    echo "matchday-buckets: gs://$b exists"
  else
    gc storage buckets create "gs://$b" --location="$REGION" --uniform-bucket-level-access --public-access-prevention
    echo "matchday-buckets: gs://$b created (private)"
  fi
  for b in "$MATCHDAY_R2_BUCKET" "$MATCHDAY_R2_PRIVATE_BUCKET"; do
    python3 "$R2_API" --ensure-bucket "$(matchday_name "$b")"
  done
  echo "matchday-buckets: done; the rehearsal's R2 buckets are $MATCHDAY_R2_BUCKET and $MATCHDAY_R2_PRIVATE_BUCKET"
}

# ensure_matchday_account NAME — the service account NAME, created only when absent.
ensure_matchday_account() {
  local name email
  name="$(matchday_name "$1")"
  email="$(matchday_email "$name")"
  if gc iam service-accounts describe "$email" --format='value(email)' >/dev/null 2>&1; then
    echo "matchday-accounts: $name exists"
  else
    gc iam service-accounts create "$name" --display-name="$name (match-day rehearsal)" >/dev/null
    echo "matchday-accounts: $name created"
  fi
}

# bucket_role BUCKET EMAIL ROLE [CONDITION] — one bucket role for a rehearsal account.
bucket_role() {
  local bucket="$1" email="$2" role="$3" condition="${4:-None}"
  gc storage buckets add-iam-policy-binding "gs://$bucket" --member="serviceAccount:$email" --role="$role" \
    --condition="$condition" >/dev/null
  echo "matchday-accounts: $email $role on gs://$bucket${4:+ (objects under runs/)}"
}

# The running parts' account reads and writes the rehearsal bucket, reads the inputs bucket and
# writes only its runs/; the setup account reads production's bucket and writes the rehearsal
# bucket. Their secrets are granted by matchday-secrets (and the row store token by `make
# matchday-token`). The operator may mint tokens for the running parts' account, so the
# isolation check asks Google as that account.
step_matchday_accounts() {
  load_matchday
  local run setup inputs rehearsal operator member
  ensure_matchday_account "$MATCHDAY_ACCOUNT"
  ensure_matchday_account "$MATCHDAY_SETUP_ACCOUNT"
  run="$(matchday_email "$MATCHDAY_ACCOUNT")"
  setup="$(matchday_email "$MATCHDAY_SETUP_ACCOUNT")"
  rehearsal="$(matchday_name "$MATCHDAY_GCS_BUCKET")"
  inputs="$(matchday_name "$MATCHDAY_INPUTS_BUCKET")"
  bucket_role "$rehearsal" "$run" roles/storage.objectAdmin
  bucket_role "$inputs" "$run" roles/storage.objectViewer
  bucket_role "$inputs" "$run" roles/storage.objectUser \
    "expression=resource.name.startsWith('projects/_/buckets/$inputs/objects/$MATCHDAY_RUNS_PREFIX/'),title=matchday-runs"
  bucket_role "$BUCKET_NAME" "$setup" roles/storage.objectViewer
  bucket_role "$rehearsal" "$setup" roles/storage.objectAdmin
  operator="$(gc config get-value account 2>/dev/null)"
  if [ -z "$operator" ]; then
    echo "ERROR: no gcloud account is active; the operator could not be granted the token role" >&2
    return 1
  fi
  case "$operator" in
    *.gserviceaccount.com) member="serviceAccount:$operator" ;;
    *) member="user:$operator" ;;
  esac
  gc iam service-accounts add-iam-policy-binding "$run" --member="$member" \
    --role=roles/iam.serviceAccountTokenCreator >/dev/null
  echo "matchday-accounts: the operator may mint $MATCHDAY_ACCOUNT's tokens (the isolation check)"
}

# grant_matchday_secret SECRET EMAIL…
grant_matchday_secret() {
  local secret email
  secret="$(matchday_name "$1")"
  shift
  for email in "$@"; do
    gc secrets add-iam-policy-binding "$secret" --member="serviceAccount:$email" \
      --role=roles/secretmanager.secretAccessor >/dev/null
  done
}

# The stand-in's key: a random value made once (the stand-in checks it, the pipeline sends
# it), granted to the running parts' account. Then the R2 pair, derived from the rig's
# Cloudflare token (r2_api.py --derived-key: the token's id and the SHA-256 of its value; the
# owner's decision of Tue 2026-12-22, no new key): both halves read into the step before
# either is stored, each piped into Google's secret store under the rehearsal's own name (a
# new version at each run, so a rotated token reaches the rehearsal at its next run), and
# granted to both accounts. The pair is the account's R2 key, the same production's pipeline
# holds, and reaches every R2 bucket: what keeps the rehearsal out of production's buckets is
# the pipeline's guards (backend/src/settings.py), which the isolation check asks.
step_matchday_secrets() {
  load_matchday
  local run setup state key_id key_secret
  run="$(matchday_email "$MATCHDAY_ACCOUNT")"
  setup="$(matchday_email "$MATCHDAY_SETUP_ACCOUNT")"
  state="$(ensure_token_secret "$(matchday_name "$MATCHDAY_TBA_KEY_SECRET")")"
  # The setup job imports pipeline modules that require TBA_AUTH_KEY at import; it reads no TBA.
  grant_matchday_secret "$MATCHDAY_TBA_KEY_SECRET" "$run" "$setup"
  echo "matchday-secrets: $MATCHDAY_TBA_KEY_SECRET $state, granted to $MATCHDAY_ACCOUNT and $MATCHDAY_SETUP_ACCOUNT"
  # The starter's rehearsal token (the watcher's design, "The starter and the rehearsal"): a
  # random value made once, read by the conductor's job (the deliberate restart) and set into
  # the starter by watcher-deploy.
  state="$(ensure_token_secret "$(watcher_name "$MATCHDAY_STARTER_TOKEN_SECRET")")"
  grant_matchday_secret "$MATCHDAY_STARTER_TOKEN_SECRET" "$run"
  echo "matchday-secrets: $MATCHDAY_STARTER_TOKEN_SECRET $state, granted to $MATCHDAY_ACCOUNT"
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  key_id="$(python3 "$R2_API" --derived-key id)"
  key_secret="$(python3 "$R2_API" --derived-key secret)"
  if [ -z "$key_id" ] || [ -z "$key_secret" ]; then
    echo "ERROR: r2_api.py --derived-key gave an empty half of the R2 key; nothing stored" >&2
    return 1
  fi
  put_secret "$(matchday_name "$MATCHDAY_R2_KEY_ID_SECRET")" "$key_id" >/dev/null
  put_secret "$(matchday_name "$MATCHDAY_R2_SECRET_SECRET")" "$key_secret" >/dev/null
  grant_matchday_secret "$MATCHDAY_R2_KEY_ID_SECRET" "$run" "$setup"
  grant_matchday_secret "$MATCHDAY_R2_SECRET_SECRET" "$run" "$setup"
  echo "matchday-secrets: $MATCHDAY_R2_KEY_ID_SECRET and $MATCHDAY_R2_SECRET_SECRET stored (the R2 key derived" \
    "from POPCORNPENGUINS_CLOUDFLARE_API_TOKEN), granted to $MATCHDAY_ACCOUNT and $MATCHDAY_SETUP_ACCOUNT"
}

# matchday_part KIND NAME ENV_FILE — from $MATCHDAY_SPEC (written by matchday_command.py), the
# part NAME of KIND (services or jobs): its settings written to ENV_FILE as JSON (which
# gcloud's --env-vars-file reads as YAML), then printed: its secrets as NAME=SECRET:VERSION,…
# on the first line and one flag a line after. A part the spec does not hold fails.
matchday_part() {
  python3 -c 'import json, sys
spec = json.load(open(sys.argv[1]))
hits = [p for p in spec[sys.argv[2]] if p["name"] == sys.argv[3]]
if len(hits) != 1:
    sys.exit("ERROR: the spec holds %d %s named %s, expected one" % (len(hits), sys.argv[2], sys.argv[3]))
part = hits[0]
json.dump(part["env"], open(sys.argv[4], "w"))
print(",".join("%s=%s" % kv for kv in sorted(part["secrets"].items())))
for flag in part["flags"]:
    print(flag)' "$MATCHDAY_SPEC" "$1" "$2" "$3"
}

matchday_spec_names() {
  python3 -c 'import json, sys
print(" ".join(sorted(p["name"] for p in json.load(open(sys.argv[1]))[sys.argv[2]])))' "$MATCHDAY_SPEC" "$1"
}

matchday_spec_image() {
  python3 -c 'import json, sys
image = json.load(open(sys.argv[1]))["image"]
if "@sha256:" not in image:
    sys.exit("ERROR: the spec names no image digest: " + image)
print(image)' "$MATCHDAY_SPEC"
}

require_matchday_spec() {
  if [ -z "${MATCHDAY_SPEC:-}" ] || [ ! -f "$MATCHDAY_SPEC" ]; then
    echo "ERROR: \$MATCHDAY_SPEC names no file; make matchday writes it" >&2
    return 1
  fi
}

# matchday_deploy KIND NAME IMAGE — `gcloud run deploy` (a service) or `gcloud run jobs deploy`
# (a job) of the part NAME from IMAGE, with every setting and secret replaced by the spec's.
matchday_deploy() {
  local kind="$1" name="$2" image="$3" env out secrets flags
  env="$(mktemp)"
  out="$(matchday_part "$kind" "$(matchday_name "$name")" "$env")"
  secrets="$(head -n 1 <<< "$out")"
  mapfile -t flags < <(tail -n +2 <<< "$out")
  local secret_flag=(--clear-secrets)
  [ -z "$secrets" ] || secret_flag=(--set-secrets="$secrets")
  if [ "$kind" = services ]; then
    gc run deploy "$name" --image="$image" --region="$REGION" --platform=managed --env-vars-file="$env" \
      "${secret_flag[@]}" "${flags[@]}"
  else
    gc run jobs deploy "$name" --image="$image" --region="$REGION" --env-vars-file="$env" \
      "${secret_flag[@]}" "${flags[@]}"
  fi
  rm -f "$env"
  echo "matchday: $kind $name deployed from ${image##*@}"
}

# Each service the spec holds, in its order, a new revision of production's live image digest
# with every setting it starts with (matchday_command.py deploys the stand-in first, reads its
# address, then the pipeline). Every service named must be the stand-in or the pipeline.
step_matchday_services() {
  load_matchday
  require_matchday_spec
  local image name
  image="$(matchday_spec_image)"
  for name in $(python3 -c 'import json, sys
print(" ".join(p["name"] for p in json.load(open(sys.argv[1]))["services"]))' "$MATCHDAY_SPEC"); do
    if [ "$name" != "$MATCHDAY_STAND_IN_SERVICE" ] && [ "$name" != "$MATCHDAY_PIPELINE_SERVICE" ]; then
      echo "ERROR: the spec names the service '$name', not $MATCHDAY_STAND_IN_SERVICE or $MATCHDAY_PIPELINE_SERVICE" >&2
      return 1
    fi
  done
  for name in $(python3 -c 'import json, sys
print(" ".join(p["name"] for p in json.load(open(sys.argv[1]))["services"]))' "$MATCHDAY_SPEC"); do
    matchday_deploy services "$name" "$image"
  done
}

step_matchday_jobs() {
  load_matchday
  require_matchday_spec
  local image names want with_watcher name
  image="$(matchday_spec_image)"
  names="$(matchday_spec_names jobs)"
  want="$(printf '%s\n' "$MATCHDAY_CONDUCTOR_JOB" "$MATCHDAY_SETUP_JOB" "$MATCHDAY_FILL_JOB" | sort | tr '\n' ' ')"
  # A run of the watcher as a plain process (PIPELINE=watcher) adds the watcher's job.
  with_watcher="$(printf '%s\n' "$MATCHDAY_CONDUCTOR_JOB" "$MATCHDAY_SETUP_JOB" "$MATCHDAY_FILL_JOB" \
    "$MATCHDAY_WATCHER_JOB" | sort | tr '\n' ' ')"
  if [ "$names " != "$want" ] && [ "$names " != "$with_watcher" ]; then
    echo "ERROR: the spec's jobs are '$names', expected '${want% }' (or with $MATCHDAY_WATCHER_JOB)" >&2
    return 1
  fi
  for name in $names; do
    matchday_deploy jobs "$name" "$image"
  done
}

step_matchday_scale_down() {
  load_matchday
  gc run services update "$(matchday_name "$MATCHDAY_STAND_IN_SERVICE")" --region="$REGION" --min-instances=0
  echo "matchday-scale-down: $MATCHDAY_STAND_IN_SERVICE may scale to zero"
}

# ------------------------------- THE REHEARSAL'S WATCHER --------------------------------
# The watcher plan's unit 7 (docs/superpowers/plans/2026-12-23-match-day-watcher-plan.md):
# its image, the starter with its container application, the data address and the rehearsal
# Worker's holder setting. Each name is checked here (watcher_name) and again in the Python
# that acts (watcher_image.py, matchday_watcher.py), which refuses any name not the rehearsal's.
WATCHER_PY="${WATCHER_PY:-$REPO_DIR/docs/superpowers/rig/deploy/matchday_watcher.py}"
WATCHER_IMAGE_PY="${WATCHER_IMAGE_PY:-$REPO_DIR/docs/superpowers/rig/deploy/watcher_image.py}"

# watcher_image — backend/Dockerfile.watcher at COMMIT, built with no daemon and pushed to
# Cloudflare's registry as the starter's repository; prints the reference with its digest last.
watcher_image() {
  load_matchday
  if [ -z "${COMMIT:-}" ]; then
    echo "ERROR: COMMIT (the full commit the watcher's image is built from) is not set" >&2
    return 1
  fi
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_IMAGE_PY" --commit "$COMMIT" --repository "$(watcher_name "$MATCHDAY_STARTER")"
}

# watcher_deploy — the starter and its container application from $MATCHDAY_SPEC
# ({"image", "vars"}, written by matchday_command.py), then its secrets.
watcher_deploy() {
  load_matchday
  require_matchday_spec
  watcher_name "$MATCHDAY_STARTER" >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_PY" deploy --spec "$MATCHDAY_SPEC" --project "$PROJECT_ID"
}

# matchday_data_address — the rehearsal's data address on its site bucket, attached when absent.
matchday_data_address() {
  load_matchday
  watcher_name "$MATCHDAY_DATA_ADDRESS" >/dev/null
  matchday_name "$MATCHDAY_R2_BUCKET" >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_PY" data-address
}

# matchday_holder — the rehearsal Worker's ROW_STORE_HOLDER set to $HOLDER (required or none).
matchday_holder() {
  load_matchday
  case "${HOLDER:-}" in
    required|none) ;;
    *) echo "ERROR: HOLDER must be required or none, not '${HOLDER:-}'" >&2; return 1 ;;
  esac
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_PY" holder --value "$HOLDER"
}

# watcher_ready — the grant's calendar names a ready watcher within READY_BOUND_S seconds.
watcher_ready() {
  load_matchday
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_PY" ready --bound-s "${READY_BOUND_S:-900}"
}

# watcher_remove — the starter and its container application deleted, so no watcher runs
# between rehearsals (its image stays in the registry).
watcher_remove() {
  load_matchday
  watcher_name "$MATCHDAY_STARTER" >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$WATCHER_PY" remove
}

# matchday_watcher_stop — every running execution of the plain process's job cancelled; nothing
# when the job does not exist or none runs.
matchday_watcher_stop() {
  load_matchday
  local job listed name
  job="$(watcher_name "$MATCHDAY_WATCHER_JOB")"
  if ! gc run jobs describe "$job" --region="$REGION" --format='value(name)' >/dev/null 2>&1; then
    echo "matchday-watcher-stop: the job $job does not exist; nothing runs"
    return 0
  fi
  listed="$(gc run jobs executions list --job="$job" --region="$REGION" --format=json)"
  for name in $(python3 -c 'import json, sys
for e in json.loads(sys.argv[1] or "[]"):
    if not (e.get("status") or {}).get("completionTime"):
        print(e["metadata"]["name"])' "$listed"); do
    gc run jobs executions cancel "$name" --region="$REGION" --quiet >/dev/null
    echo "matchday-watcher-stop: execution $name of $job cancelled"
  done
  echo "matchday-watcher-stop: no execution of $job runs"
}

# The watcher's size and speed in a Cloudflare container (the watcher plan's unit 1;
# watcher_measure.py does the work). Its Worker, container application and image repository are
# statbotics-matchday-measure, its objects are under measure/ of the rehearsal's site bucket, and
# its secrets are the rehearsal's own (matchday.env); each name is checked here and again in the
# script, which refuses any name that is not the rehearsal's.
MEASURE_NAME=statbotics-matchday-measure
step_matchday_measure() {
  load_matchday
  matchday_name "$MEASURE_NAME" >/dev/null
  matchday_name "$MATCHDAY_R2_BUCKET" >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  if [ -z "${MEASURE_OUT:-}" ] || [ -z "${MEASURE_DATA:-}" ]; then
    echo "ERROR: MEASURE_OUT (the figures' folder) and MEASURE_DATA (matchday-fetch's folder of the day) must be set" >&2
    return 1
  fi
  local sizes=()
  [ -z "${MEASURE_SIZES:-}" ] || sizes=(--sizes "$MEASURE_SIZES")
  [ -z "${MEASURE_RESTART_ONLY:-}" ] || sizes+=(--restart-only "$MEASURE_RESTART_ONLY")
  [ -z "${MEASURE_ROWS:-}" ] || sizes+=(--rows "$MEASURE_ROWS")
  PROJECT_ID="$PROJECT_ID" python3 "$REPO_DIR/docs/superpowers/rig/deploy/watcher_measure.py" measure \
    --out "$MEASURE_OUT" --data "$MEASURE_DATA" "${sizes[@]}"
}

step_matchday_measure_remove() {
  load_matchday
  matchday_name "$MEASURE_NAME" >/dev/null
  matchday_name "$MATCHDAY_R2_BUCKET" >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_API_TOKEN >/dev/null
  require_env POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID >/dev/null
  python3 "$REPO_DIR/docs/superpowers/rig/deploy/watcher_measure.py" remove
}

case "${1:-all}" in
  apis) step_apis ;;
  bucket) step_bucket ;;
  secrets) step_secrets ;;
  images) step_images ;;
  backend) step_backend ;;
  seed) step_seed ;;
  scheduler) step_scheduler ;;
  dns-pp) step_dns_pp ;;
  dns-legacy) step_dns_legacy ;;
  proxy) step_proxy ;;
  proxy-legacy) step_proxy_legacy ;;
  blobs-retire) step_blobs_retire ;;
  row-store-secret) step_row_store_secret ;;
  copy-secret) step_copy_secret ;;
  matchday-token-secret) step_matchday_token_secret ;;
  upload-proxies) step_upload_proxies ;;
  api-routes) step_api_routes ;;
  route-test-address) step_route_test_address ;;
  matchday-buckets) step_matchday_buckets ;;
  matchday-accounts) step_matchday_accounts ;;
  matchday-secrets) step_matchday_secrets ;;
  matchday-services) step_matchday_services ;;
  matchday-jobs) step_matchday_jobs ;;
  matchday-scale-down) step_matchday_scale_down ;;
  watcher-image) watcher_image ;;
  watcher-deploy) watcher_deploy ;;
  watcher-ready) watcher_ready ;;
  watcher-remove) watcher_remove ;;
  matchday-watcher-stop) matchday_watcher_stop ;;
  matchday-data-address) matchday_data_address ;;
  matchday-holder) matchday_holder ;;
  matchday-measure) step_matchday_measure ;;
  matchday-measure-remove) step_matchday_measure_remove ;;
  all)
    step_apis; step_bucket; step_secrets; step_images
    step_backend; step_seed; step_scheduler; step_dns_pp; step_dns_legacy ;;
  *) echo "unknown step: $1" >&2; exit 1 ;;
esac
echo "OK: ${1:-all}"
