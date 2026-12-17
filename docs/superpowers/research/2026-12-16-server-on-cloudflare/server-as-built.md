# How the mirror's server works as built

Read from the code of `cph-staging` at `62301469`, Wed 2026-12-16. Part of
[the research behind the server-on-Cloudflare design](README.md). Paths are from the
repository root; `B/` is `backend/`, `RIG/` is `docs/superpowers/rig/`. The latency report
cited throughout is [the API latency report](../2026-12-15-api-latency/api-latency.md).

## Summary: what blocks API requests, and why

1. Every public API route (`/v3/team…`, `/v3/event…`, `/v3/match…`, `/v3/year…`, 12 routes) and both
   page-exception routes (`/v3/site/upcoming_matches`, `/v3/site/noteworthy_matches/{year}`) are
   `async def` but call synchronous DuckDB reads directly (B/src/api/team_year.py:29-33,74-78;
   B/src/site/match.py:36-47,60-83). So each read runs on the one event-loop thread of the one
   gunicorn/uvicorn worker (B/Dockerfile:26-28, `-w 1`): requests are answered one at a time.
   A burst (one client's 24 × `/v3/matches?limit=1000` bulk pages, ~0.75 s each) queues every
   client behind it.
2. The pipeline runs in the same process, on threadpool threads (all `/v3/data/*` routes and
   the tick are plain `def`, B/src/data/router.py:28-35). It does not hold the loop, but it is
   CPU-heavy Python (EPA replay, deepcopy, pickle, Parquet/JSON rendering) and holds the GIL;
   the loop thread starves. Measured: during full runs (69-215 s, up to 503 s) the public
   API's median was 37 s; CPU sat at one CPU's worth of two (api-latency.md:18-26,138,143-147).
   The blob collection and the TBA sweep also froze the API for 11-17 min and 135-573 s with CPU
   idle; the call it waited in is not identified (ibid. 131-135,145-148).
3. The table cache sync runs on the request path, on the loop: every 30 s (`DUCKDB_SYNC_TTL`)
   a request does a blocking Google storage metadata call on `manifest.json`, and when the
   index changed it downloads every changed Parquet file before answering
   (B/src/db_duckdb/main.py:71-125). It holds `_sync_lock` (main.py:28,79), a
   `threading.Lock` shared with the pipeline thread, whose own table reads go through the same
   `_sync()` (B/src/data/main.py:98-101,474): a loop thread that waits on that lock stops all requests.
4. Cold start: nothing is loaded at startup (B/main.py:104-107 starts only the latency
   heartbeat/watchdog). The first request of a new instance downloads every Parquet table from
   Google storage on the loop (main.py:107-115). Recorded: 16-20 s late first answers at every
   deploy of Tue 12-15 ([DEPLOY.md](../../rig/deploy/DEPLOY.md):139-141); 37.6 s median over 30
   days of scaling starts (api-latency.md:150-153). Cloud Run's startup check passes before the
   load, so requests are routed in and wait.
5. One DuckDB connection for the process (main.py:21,31-35), a cursor per query; no
   thread, memory or temp settings. Concurrency 80 lets 80 requests into a single-threaded
   server. The response cache is 8 entries per function, 2 min TTL (B/src/utils/alru_cache.py:21).
6. The pipeline needs 8 GiB (it ran out of memory at 2 and 4 GiB), and that need sizes the
   shared service (RIG/deploy/deploy.sh:91). The API alone uses a fraction of one CPU
   (api-latency.md:20-22,180-185).

## 1. Process model

- Image: `python:3.11-slim`, `pip install -r requirements.txt` (B/Dockerfile:4,15). Start:
  `python3 -m src.settings --check server && exec gunicorn -w 1 -t 1200 -k src.serving.Worker
  --bind :$PORT main:app` (B/Dockerfile:26-28). The worker class is uvicorn's with a stamping
  h11 protocol (B/src/serving.py:81-115; httptools not installed, serving.py:82-83).
- One process, one asyncio loop, plus FastAPI/anyio's threadpool (default size, not set).
- App: `FastAPI(...)` (B/main.py:46). Middleware: `RunTrigger` (main.py:52-73, reads
  `X-Statbotics-Trigger` and Cloud Scheduler's user agent, B/src/failures/__init__.py:201-208),
  CORS `*` (main.py:75-81), a pyinstrument profiler when not PROD (main.py:84-96), and
  outermost `api_lines.ApiLatency` (main.py:101).
- Routers (main.py:223-228): root `/`, `/info` (main.py:158-177, plain `def`); failure
  check `/v3/data/failures` (B/src/failures/route.py:31-32, `def`); public API `/v3`
  (B/src/api/router.py:10-16); `data_router` at `/v3/data` and `site_router` at `/v3/site`
  (B/src/data/router.py:25-26); site match router at `/v3/site` (B/src/site/router.py:7-8).
- Startup hook: `api_lines.start()` = loop heartbeat every 0.5 s plus a watchdog thread
  (main.py:104-107; B/src/failures/api_lines.py:100-101,965-968,830). Shutdown hook flushes
  summary lines (main.py:110-113). `sentry.init()` at import (main.py:34).
- Background threads: the API-lines sender thread (api_lines.py:401), the stall watchdog
  (api_lines.py:830), one progress-line thread per open run (B/src/failures/__init__.py:1043,1111),
  32-worker upload pools during a publish (B/src/google/storage.py:55,88).
- Locks: `PIPELINE_LOCK` (`threading.Lock`, non-blocking `try_hold`, re-entrant per thread;
  B/src/data/pipeline_lock.py:24-47); `_sync_lock` of the table cache (db_duckdb/main.py:28).
  The pipeline lock is per process, so two instances can each run a pipeline (api-latency.md:209).
- Pipeline triggers, all HTTP GET:
  - Tick: Cloud Scheduler `statbotics-update`, `*/5 * * * *` → `GET /v3/site/update_curr_year`
    (B/src/failures/sources.json:2-4), a plain `def` (data/router.py:455-494). The gate syncs
    R2 live copies (router.py:433-449,498), decides `probe_due` (router.py:381-412), reads the
    current snapshot and probes TBA ETags (router.py:518-546), then the trailing action and the chain
    (router.py:241-350). Heavy work is never run in the tick: it adds a Starlette background
    task (router.py:283-287) that makes an HTTP self-call to `BACKEND_URL`
    (`/v3/data/update_curr_year`, `update_trailing_year`, `close_trailing_year`,
    `reset_curr_year`; router.py:194-210). `BACKEND_URL` is `https://api-statbotics.popcornpenguins.com`,
    the Cloudflare-proxied public address (RIG/deploy/deploy.sh:354).
  - Runs: `/v3/data/update_curr_year`, `reset_curr_year`, `reset_all_years`,
    `update_trailing_year`, `close_trailing_year`, `refresh_teams` (router.py:89-186), each a
    plain `def` that runs `_held_run` under `try_hold` and `failures.run` (router.py:56-74).
  - Daily jobs (UTC): `gc_blobs` 04:30, `revalidate_tba` 05:30, `refresh_teams` 06:30,
    `update_icons` 07:30 (sources.json:9-20). `update_icons` and `gc_blobs` take no pipeline
    lock (router.py:141-158).
  - Reprocess of one past year: a Cloud Run job running `src.data.main.reprocess_year`
    (RIG/deploy/Makefile:355-356,384-390), its own process.
- So pipeline work runs on threadpool threads in the serving process (or in a Cloud Run job
  for reprocess); never a subprocess. The 2026-07 note saying the ingest ran on the loop
  ([the Cloud Run latency note](../../rig/cloud-run-latency-scaling.md):18-20) is outdated:
  the routes are `def` now (router.py:28-35).

## 2. The API read path

- Typical `/v3/team_year/{team}/{year}`: `async def read_team_year` (B/src/api/team_year.py:74)
  → `await get_team_year_cached` (`alru_cache`, ttl 2 min, max 8 entries; team_year.py:29-33;
  alru_cache.py:21) → sync `get_team_year` (B/src/db_duckdb/main.py:288-296) → `_sync()`
  (main.py:71-125) → `_query` builds `SELECT * FROM read_parquet('<local dir>/parquet/<year>/team_years.parquet') WHERE …`
  and runs it on `_connection().cursor()` (main.py:191-225) → `from_row` builds attrs models
  (B/src/db_duckdb/schema.py) → `to_dict()` in the route. All sync, all on the loop thread.
- Data source: Parquet files listed in Google storage's `manifest.json` (keys starting `parquet/`),
  downloaded with `google-cloud-storage` to a temp directory (`tempfile.gettempdir()`, on
  Cloud Run an in-memory disk) under `duckdb_parquet_<pid>_…` (main.py:44-56,100-115). Unchanged
  files are hard-linked between generations; the previous generation's folder is kept one sync
  (main.py:111-124). The folder is "hundreds of MB" (main.py:45-46). Parquet is not in R2
  (B/src/google/storage.py:113-120).
- In memory: DuckDB's own caching of the local files; the per-function 8-entry answer cache;
  the manifest generation (main.py:21-27). Nothing is loaded at startup; everything loads
  lazily on the first request (main.py:87-88, `_cache_root` made on the first sync).
- Freshness: re-checks the manifest generation every 30 s (`DUCKDB_SYNC_TTL`,
  B/src/settings.py:44; main.py:19,76-82), so new data is served up to ~30 s after a publish
  ([the Cloud Run latency note](../../rig/cloud-run-latency-scaling.md):113-121). A failed
  manifest read fails the request (main.py:90-94).
- Route families and sources (route paths from B/src/api/*.py; families from api_lines.py:153-172):

  | Family | Routes | Handler | Source |
  |---|---|---|---|
  | year | `/v3/year/{year}`, `/v3/years` | async (api/year.py:49,64) | `parquet/{y}/year.parquet`, or all years by glob |
  | team | `/v3/team/{team}`, `/v3/teams` | async (api/team.py:71,86) | newest year's `teams.parquet` (main.py:168-174) |
  | team_year | `/v3/team_year/{t}/{y}`, `/v3/team_years` | async | `team_years.parquet` |
  | event | `/v3/event/{e}`, `/v3/events` | async (api/event.py:78,91) | `events.parquet` |
  | team_event | `/v3/team_event/{t}/{e}`, `/v3/team_events` | async (api/team_event.py:83,98) | `team_events.parquet` (+ events subquery for CA halves) |
  | match | `/v3/match/{m}`, `/v3/matches` | async (api/match.py:77,90) | `matches.parquet` (+ events subquery) |
  | upcoming | `/v3/site/upcoming_matches` | async, no cache (site/match.py:36) | matches ⋈ events of the live seasons (main.py:597-674) |
  | noteworthy | `/v3/site/noteworthy_matches/{year}` | async, no cache (site/match.py:60-83) | all events of the year, all completed matches (selected columns), then ranking in Python, then whole rows by key (main.py:571-594) |
  | info | `/info` | `def` (main.py:158) | Google `manifest.json`, `trailing/status.json` |
  | failure_check | `/v3/data/failures` | `def` | R2 private bucket `failures/*.json` |

  `team_match` appears in the families list but no such route exists on this branch.
- What blocks other requests:
  - The sync DuckDB call, `fetchall()` and `from_row`/`to_dict` Python work, on the loop thread.
  - `_sync()` on the loop: network metadata call every 30 s, downloads on change and at
    cold start, and `_sync_lock` shared with the pipeline thread (main.py:79; the pipeline's
    reads through `src/data/backend.py` → `db_duckdb`, e.g. data/main.py:98-101,328,474).
  - `storage.Client()` is built on every `_bucket()` call (storage.py:100-104), including each
    file download in `_sync` (main.py:93,115).
  - The noteworthy route reads a whole season's completed matches and ranks in Python on the loop.
  - The pipeline's GIL use from threadpool threads (above), including the tick's snapshot
    download and unpickle each probe (data/router.py:525; B/src/google/snapshot.py:57-58).

## 3. DuckDB use

- In-memory database, `duckdb.connect()` with no arguments, one global connection
  (B/src/db_duckdb/main.py:21,31-35); `duckdb==1.5.4` (B/requirements.txt). No `SET threads`,
  `memory_limit` or `temp_directory` anywhere in `B/src` (grep): DuckDB defaults.
- No tables or views are created. Every query reads files directly with `read_parquet(...)`:
  one season's file, or a glob over all seasons with `union_by_name=true` (main.py:144-165).
  Six tables per season: `team_years`, `events`, `team_events`, `matches`, `teams`, `year`
  (B/src/db_duckdb/schema.py SPECS); columns are introspected from the SQLAlchemy ORM classes
  (schema.py), and SQLAlchemy is kept only for that ([backend/CLAUDE.md](../../../../backend/CLAUDE.md)
  "Entity models and storage").
- Cursor per query from the shared connection (main.py:219,444,581,664). A missing glob
  answers no rows; a season with tables but missing this one raises `TableMissing` (main.py:135-188).
- SQL features used: parameter binding `?`; `read_parquet` with globs and `union_by_name`;
  `WHERE col = ?` conjunctions; `IN (?, …)`; `IN (SELECT key FROM read_parquet(...) WHERE …)`
  (main.py:522-534); `ORDER BY "<metric>" ASC|DESC` with `IS NOT NULL`, `LIMIT`/`OFFSET`
  (main.py:204-217); an implicit join `FROM matches m, events e WHERE m.event = e.key`,
  `greatest()`, `abs()`, and `UNION ALL BY NAME` across seasons (main.py:640-663);
  `SELECT DISTINCT` (main.py:443). `UNION ALL BY NAME` and `union_by_name` are DuckDB
  dialect; DuckDB-WASM has both, but would need the files fetched over HTTP rather than a local dir.
  Another engine would need replacements for those two and for the glob reads.
- Query shapes: 16 functions in total (B/src/db_duckdb/__init__.py:1-18). The public API uses 12
  (one-row and list readers for 6 entities, B/src/api/backend.py:1-14), each a single-table
  filtered scan with optional sort and paging. Filters: team, year, event, country, state,
  district (with norcal/socal), type, week, elim, `active`, plus `metric` sort over any column
  (main.py:239-498). The site uses 3 more (`get_upcoming_matches`, `get_completed_matches`,
  `get_matches_by_key`) and the pipeline 1 (`get_team_event_teams`). The one-row lookups and
  per-year lists could be prepared files. A `metric` sort over any column, combined with free
  filters and `limit`/`offset` over all years, could not be prepared file by file; it needs a
  query engine or a small store with an index per filter.

## 4. The pipeline

- One engine, `process_year()` (B/src/data/main.py:113-268): `tba_cache.hydrate` (132),
  deepcopy of the objects (133,148), EPA seed from the prior four seasons' `team_years` read
  through DuckDB (90-110,150), `process_year_tba` (152), `apply_locations` (156),
  `process_year_avg` (162), `process_year_wins` (167), `process_year_epa` (170, a full-season
  match replay every run, [DATA-REFRESH.md](../../rig/DATA-REFRESH.md):71-77). Then publish
  by kind of year:
  - current year, partial: Parquet uploads, site files, home files, record files, events-order
    files, snapshot last (main.py:180-209); full: deferred to `publish_curr_year` after
    `post_process` (main.py:300-358,465-481);
  - trailing year: `trailing_publish`, records, events order, snapshot (main.py:227-241);
  - past year: `write_parquet`, `publish_past_year` (hist epoch), records (main.py:243-257).
  Then `tba_cache.persist()` and the health checks (main.py:261-266).
- State between runs, all in the Google bucket `GCS_BUCKET` (`statbotics-staging-site`) unless noted:
  - snapshot `state/snapshot.{year}`, pickle protocol 5 + zstd level 3 (B/src/google/snapshot.py:19-26,40-48),
    ~24 MB (RIG/deploy/deploy.sh:91);
  - `manifest.json`, the pipeline's index (versioned keys, hist epochs, `chain_pending`,
    `trailing_year`), written with `if_generation_match` (storage.py:181,216);
  - Parquet per entity per year under versioned keys (B/src/google/parquet.py);
  - TBA cache: one tar.gz per year plus a global archive under `tba-cache/`, with an ETag
    manifest and the sweep cursor (B/src/tba/cache.py:1-16,29-41,329,378); local copy under
    `TBA_CACHE_DIR=/tmp/tba-cache` (settings.py:45);
  - `state/…` objects (blob collection record, records summaries, avatars ETags), `trailing/status.json`
    ([backend/CLAUDE.md](../../../../backend/CLAUDE.md) "The pipeline's reads of its own objects
    are by generation");
  - R2 private bucket (`R2_PRIVATE_BUCKET`): failure records `failures/*.json` and TBA evidence
    ([backend/CLAUDE.md](../../../../backend/CLAUDE.md) "Failures and Sentry";
    [DEPLOY.md](../../rig/deploy/DEPLOY.md):712).
  - Process memory: the gate's event windows and last probe time (data/router.py:363-368), so
    a fresh process always probes.
- Store clients: `google-cloud-storage` through `storage._bucket()` (storage.py:14,100-104),
  used in 13 modules (grep of `from google`/`_bucket()`): storage, parquet, snapshot,
  state_objects, trailing_publish, year_epoch, site_store, icons, records_publish, avatars,
  tba/cache, db_duckdb, models/backtest. R2 through boto3 S3 (`R2Mirror`,
  B/src/google/site_store.py:174-194; 5 retries, 5 s connect, 20 s read).
- Publishing to R2: every prepared file written to Google (`v2/…` except Parquet, `hist/…`,
  `home/…`) is mirrored with `mirror_put` (site_store.py:366) as key + `.bin`; fixed-name files
  via `put_fixed` (site_store.py:825), R2 first; then `publish_index` writes team parts,
  `manifest.bin` and live copies (site_store.py:390,609). Icon files live only in R2.
  Google-side writes go through a 32-worker pool (storage.py:55).
- Libraries the computation needs: numpy (models/epa/math.py, main.py, data/epa/metrics.py,
  db/models/year.py, match.py), scipy (`expon`, `exponnorm`, B/src/models/epa/unitless.py:6),
  pyarrow (google/parquet.py), Pillow (data/avatars.py, google/icons.py), zstandard
  (snapshot.py), orjson (7 modules), duckdb, sqlalchemy (models), requests (TBA), boto3,
  google-cloud-storage, sentry-sdk. pandas is not used.
- Memory and duration on record: 2 GiB out of memory at 2055 MiB, 4 GiB out of memory at
  4166 MiB, 8 GiB clears (deploy.sh:91; [STAGING.md](../../rig/STAGING.md):151-152); memory
  peaks 76-87% of 8 GiB in full runs, median 16% (api-latency.md:20-22,149). Full runs of the
  current season 69-215 s, 479-503 s during a release (api-latency.md:138-139); partial run "~1-2 min"
  ([the Cloud Run latency note](../../rig/cloud-run-latency-scaling.md):19);
  `reprocess-curr-year` ~4-6 min (Makefile:300); seed ~5-8 min on a warm TBA cache, 2 h task
  limit (deploy.sh:369-371); hand-run blob collection of 76,702 deletions took 65 min (api-latency.md:131).
  gunicorn's worker timeout 1200 s killed the worker on six nights (api-latency.md:131).

## 5. Dependencies on Google

- Code: `google.cloud.storage` and `google.api_core.exceptions` (storage.py:13-14); the
  client gets credentials from the environment (Cloud Run's service account; deploy.sh:309-319
  grants `roles/storage.objectAdmin` to the default compute service account). The metadata server
  `metadata.google.internal` gives the instance id for latency lines (api_lines.py:119,343-356).
  `K_REVISION` is set by Cloud Run (settings.py:63-65). Cloud Scheduler's user agent is read
  for the run trigger (failures/__init__.py:206). The Sentry flush inside a request exists
  because Cloud Run gives no CPU after the answer (B/src/failures/sentry.py:183-185,245).
  Cloud Run's freeze between requests shapes the stall rule (api_lines.py:808;
  [the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md):40-45).
  Grep finds 15 mentions of Cloud Run/`run.app` in `B/src` comments and code.
- Settings (B/src/settings.py:25-41): required for the service `PROD, GCS_BUCKET, TBA_AUTH_KEY,
  R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, R2_PRIVATE_BUCKET,
  SENTRY_DSN, BACKEND_URL, RELEASE_COMMIT`; jobs the same less the last two. Tunables
  settings.py:43-66 (`DUCKDB_SYNC_TTL` 30, `TBA_CACHE_DIR`, latency settings). `GCS_BUCKET`
  is read at import (storage.py:51).
- Secrets: Secret Manager `tba-auth-key`, `r2-access-key-id`, `r2-secret-access-key`,
  injected with `--set-secrets` (deploy.sh:294-320,354-359).
- Service (deploy.sh:89-94,351-362): Cloud Run `statbotics-api`, us-central1,
  `--allow-unauthenticated`, `--cpu=2 --memory=8Gi`, `--min-instances=0 --max-instances=2`,
  `--timeout=3600`. Concurrency 80, CPU allocated only during requests, startup CPU boost on
  (read with `gcloud run services describe` Tue 12-15, api-latency.md:174-178; not set by
  deploy.sh). Rolled by `make ship` with `gcloud run services update --image … --update-env-vars`
  (Makefile:190-193).
- Jobs: seed `statbotics-seed` 2 CPU, 4 GiB, 2 h (deploy.sh:364-390); `reprocess-year`
  job 2 CPU, 8 GiB, 3600 s (Makefile:384-390); `fill-records`, `fill-events-order`, `sentry-test`
  (1 CPU, 2 GiB, 300 s) jobs (Makefile:418-463,767-772).
- Scheduler (deploy.sh:393-420, from sources.json): five HTTP jobs on the `run.app` URL, GET,
  deadline 1800 s, no retries: `statbotics-update` `*/5 * * * *`; `statbotics-gc` `30 4 * * *`;
  `statbotics-tba-sweep` `30 5 * * *`; `statbotics-refresh-teams` `30 6 * * *`;
  `statbotics-update-icons` `30 7 * * *`.
- Build: Cloud Build to Artifact Registry `statbotics` (deploy.sh:322-323,126). Bucket and
  CORS (deploy.sh:257-275). APIs enabled (deploy.sh:243-248). The Cloudflare proxy Worker
  `statbotics-proxy` rewrites Host to the `run.app` origin ([DEPLOY.md](../../rig/deploy/DEPLOY.md):717,738-742).

## 6. Sizes

- `du -sh B/src`: 20 MB, of which 19 MB is `src/data/locations/evidence`; 1.2 MB without
  `locations` and `__pycache__`. `B/tests` 5.9 MB.
- Python in `B/src`: 23,439 lines in 107 files. Largest: failures/__init__.py 1,426;
  google/storage.py 1,096; failures/api_lines.py 1,027; data/main.py 953; tba/breakdown.py 938;
  google/site_store.py 852; tba/read_tba.py 746; data/playoffs.py 689; db_duckdb/main.py 674.
- Requirements with native code (B/requirements.txt): duckdb 1.5.4, numpy 1.26.4, scipy 1.13.1,
  pyarrow 20.0.0, pillow 11.3.0, orjson, zstandard, pydantic-core, google-crc32c, greenlet,
  msgpack (unused), protobuf. The image also installs dev tools (black, flake8, isort,
  pyright, vulture, pyinstrument). `.dockerignore` leaves out tests and caches, so the 19 MB of
  location evidence ships in the image.
- Data: the declared prepared files are 29 file kinds over 12 page kinds, 3 season kinds and
  11 team parts (B/tests/data/prepared_files.json). The blob collection listed 143,368
  objects under `v2/` on Tue 12-08 (api-latency.md:131). Snapshot ~24 MB. Local table copy
  "hundreds of MB" (db_duckdb/main.py:45-46). A total size of the Parquet tables or DuckDB's
  memory use: not found in the code (measured later at 407.4 MB for the live set:
  [containers, first attempt](containers-first-attempt.md)).

## 7. Latency and run instrumentation

- API latency lines (B/src/failures/api_lines.py;
  [the API latency lines design](../../specs/2026-12-15-api-latency-lines-design.md)):
  middleware `ApiLatency` (api_lines.py:986), timed from the protocol's read (serving.py:93-109);
  slow-request lines at ≥ `API_SLOW_S` 1 s; summaries per family and run state every 300 s;
  `stall-start`/`stall-end` with the loop thread's stack when the loop is held ≥ 5 s with
  requests in flight (settings.py:58-62); note `api-slow` (source `api`). Sent as Sentry log
  lines through `sentry.api_line` ([backend/CLAUDE.md](../../../../backend/CLAUDE.md) "API
  latency lines").
- Run lines (B/src/failures/run_lines.py, failures/__init__.py:1027-1111): a Sentry log line at
  each run's start, finish, and every 60 s while open, with figures (`duration_s`, `rss_peak_mb`
  from `getrusage`, `mem_limit_mb` from `/sys/fs/cgroup/memory.max`, store call counts;
  run_lines.py:10,93,96).
- Failure record: `failures/{source}.json` in the R2 private bucket; `GET /v3/data/failures`;
  `/info` shows `FAILURES` and each source's `last_run`.
- Nothing is written to R2 or Google storage for latency; Sentry is the only store of lines.
- Commands, from `RIG/deploy` (Makefile:746-759): `make api-latency [HOURS=|DAYS=]`
  (`sentry_setup.py api-latency`, sentry_setup.py:747); `make runs [HOURS=]` (sentry_setup.py:560);
  `make sentry-recent-logs MIN=1440` (sentry_setup.py:505); `make sentry-open`; `make failure-check`;
  `make info`. They read Sentry's API at `SENTRY_HOST/api/0/` (sentry_setup.py:56,104).

## 8. Tests

- Run: `make test-backend` = `uv run --no-project --python 3.11 --with-requirements
  requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/ -q` in `backend/`
  (Makefile:782,792-793). 90 test files, ~1,016 `def test` functions. Recorded: 1,243 passed in
  17 s ([the release 3 review](../../plans/2026-12-15-no-fallbacks/feedback-release-3-review.md):14).
- Fakes: `tests/fake_gcs.py` (in-memory google-cloud-storage Bucket/Blob, generations,
  preconditions), used by 26 test files; `conftest.py` refuses a real `storage.Client`
  (conftest.py:83-93) and gives each test fresh in-memory R2 buckets (`site_store.FAKE`,
  `PRIVATE_FAKE`; conftest.py:96-102); `tests/fake_tba.py` replays TBA.
- Would change with a new host: `test_startup.py` (runs the Dockerfile `CMD` with gunicorn and
  `src.serving.Worker`, SIGTERM; test_startup.py:92-366); `test_settings.py` (required lists);
  `test_api_lines.py` (metadata instance id, freeze rule); the 26 `fake_gcs` users and
  `test_state_reads.py`, `test_manifest_integrity.py`, `test_tba_cache.py`, `test_snapshot_format.py`
  if the pipeline's store moves off Google; `test_trailing_cycle.py`, `test_refresh_cadence.py`,
  `test_trailing_gate.py` (self-calls and the gate); `test_documents.py` (pins CLAUDE.md text
  naming commands); rig tests `RIG/deploy/test_ship_target.py`, `test_bucket_step.py`,
  `test_retirement.py`, `test_workflows.py` for deploy tooling.

## 9. Observations for porting

- Runs unchanged in a Linux container: everything. The code is a normal FastAPI/gunicorn app
  with native wheels for Linux; the only host-specific pieces are the Google storage client and
  credentials, the metadata-server instance id, `K_REVISION`, the scheduler user agent, and
  the Cloud Run CPU-freeze assumptions in the latency and flush code. Store access is behind
  `storage._bucket()`, but callers use the Blob API (generations, `if_generation_match`,
  `reload`, `copy_blob`) in 13 modules, so a move to R2 is a port of that surface, not a URL
  change; `site_store.py` already speaks S3 ([DEPLOY.md](../../rig/deploy/DEPLOY.md):791,794).
- Cannot run in a Cloudflare Worker: the pipeline (numpy, scipy, pyarrow, Pillow, zstandard,
  pickle snapshots, threads and pools, a local TBA cache directory, 8 GiB, minutes of CPU) and
  the in-process DuckDB read path (native duckdb, local files, hundreds of MB). Python Workers
  (Pyodide) would not take this dependency set at this memory and CPU time. Both fit a
  Cloudflare Container or any Linux container.
- Natural seams:
  - API serving vs pipeline: they share only the store. The API reads Parquet named by
    `manifest.json` (db_duckdb/main.py:84-125); the pipeline writes them. The pipeline also
    reads its own published Parquet through DuckDB (EPA seed, prior team years, team-event
    set: data/main.py:98-101,328,474), so a separated pipeline keeps a DuckDB reader of its own.
  - The tick already hands heavy work to HTTP self-calls via `BACKEND_URL` (data/router.py:194-210);
    pointing `BACKEND_URL` at a separate pipeline service splits them. The gate itself reads
    snapshots and probes TBA, so it belongs with the pipeline.
  - `PIPELINE_LOCK` is per process; a pipeline running in more than one instance would need
    a lock held in the store. The manifest's conditional write already guards the index
    (storage.py:216).
  - Public API surface is 12 readers over 6 tables plus 2 site queries (section 3). One-row
    and per-season lists could become prepared files in R2; free `metric` sorts and paging
    across years need a query engine.
- Easy wins inside the design as built (from the code, also in api-latency.md:200-212): make the
  routes plain `def` or move reads to threads; load tables before taking requests and sync off
  the request path; reuse one storage client.
