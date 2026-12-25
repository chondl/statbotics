# The mirror's server on Cloudflare: interfaces between units

Every name, address, shape and command that crosses between the units of
[the build plan](2026-12-17-server-on-cloudflare-plan.md). A unit builds against this page
without seeing another unit's code. Where this page and the plan disagree, this page wins.
Where this page and [the design](../specs/2026-12-16-server-on-cloudflare-design.md) differ,
the plan's section "Decisions this plan adds" says why. Phases 1 and 2 are fixed here in
full, phase 3 in section 16; what phases 4 to 6 need is named in section 13 and fixed when
their turn comes.

Terms are the design's ([Terms](../specs/2026-12-16-server-on-cloudflare-design.md#terms)).
This page adds:

- **The test address**: `api-test-statbotics.popcornpenguins.com`, the only address at
  which the API Worker answers in phases 1 and 2.
- **The replay row store**: the second row store the design makes for the replayed match
  days; the Durable Object named `replay` of the same class as the row store, which is the
  object named `main`.
- **A store name**: `main` or `replay`.
- **A row**: one entry of a row store table: its key, order key, columns, row hash and
  stored answer (section 3).
- **The last-sent record**: the pipeline's own record of what it last sent to the row store,
  one object per table and season (section 6.4).
- **An input digest**: the digest of what one row is built from, kept in the last-sent
  record beside the row's hash, by which a publish builds only the rows that changed
  (section 6.3).
- **The fill**: the job that brings the row store to the pipeline tables, season by season,
  by asking the row store what it holds (section 6.5).
- **The publish probe**: the timed reads the API Worker makes against a row store at each
  batch of a publish (section 7.6).
- **The idle probe**: the timed read the API Worker makes on a fixed hourly schedule after
  known idle gaps (section 7.7).
- **The API fixture**: a small slice of the real pipeline tables, checked in, over which
  both the server and the API Worker answer in the suite (section 9).
- **The real-request set** and **the edge-case set**: the two request lists of the answer
  comparison (section 9).
- **Equal under ties**: the rule by which two answers to one request count as the same
  (section 9.4).
- **Step 0**: the coordinator's commit that writes this page's shapes into the code before
  any unit starts (section 15).

## 1. Names

| Thing | Name |
|---|---|
| The API Worker | Cloudflare Worker `statbotics-api-worker`, primary account |
| Its address in phases 1 and 2 | the test address, a custom domain of the Worker (`custom_domain = true`) |
| The row store's class | Durable Object class `RowStore` (SQLite-backed), binding `ROW_STORE` |
| The row store | object named `main` |
| The replay row store | object named `replay` |
| Location of both | created with `locationHint: "enam"` on every `get` (an object never moves once created; the hint matters only at its first request) |
| The per-client queue's class (phase 2) | Durable Object class `ClientQueue`, binding `CLIENT_QUEUE`, one object per client, named by the client id (section 8.4) |
| The private bucket (failure check) | not bound in phase 3: the failure check is a passed-through path (section 16.5); named again when phase 4 moves it |
| Secret shared by the pipeline and the API Worker | `ROW_STORE_TOKEN`: a Worker secret; at Google, Secret Manager secret `row-store-token`, readable by the compute service account (granted when the secret is made), set on the service and the jobs as the environment variable `ROW_STORE_TOKEN`. It is in no operator's environment: a rig command that needs it reads Google's latest version into its own process (section 11) |
| Secret shared by the two proxy Workers and the API Worker (phase 2) | `COPY_TOKEN`: a Worker secret on `statbotics-api-worker` and on `statbotics-proxy` in each account |
| The Worker's plain settings (`[vars]`, set by `make ship` with `--var`) | `RELEASE_COMMIT` (40 hex), `SENTRY_DSN` (the server project's, `SENTRY_DSN_SERVER` of `ship.env`), `PUBLISH_PROBE` (`1` or `0`), `IDLE_PROBE` (`1` or `0`), `LIMITS_ACT` (`0` or `1`, phase 2), `SERVER_ORIGIN` (the server's own `run.app` address, phase 2) |
| The pipeline's settings (`backend/src/settings.py`, written at step 0) | `ROW_STORE_URL` (`https://api-test-statbotics.popcornpenguins.com`), `ROW_STORE_SEND` (`1` or `0`), `ROW_STORE_TOKEN`: required in production, in `REQUIRED_SERVICE` and `REQUIRED_JOB`. `ROW_STORE_URL` and `ROW_STORE_SEND` are in `SET_BY_ROLL` (the roll's `--update-env-vars`); `ROW_STORE_TOKEN` is in a new list `SET_BY_ROLL_SECRETS` (the roll's `--update-secrets`, `ROW_STORE_TOKEN=row-store-token:latest`). `--list service` leaves out both lists; `--list roll-secrets` prints the second. `switch("ROW_STORE_SEND")` answers `True` for `"1"`, `False` for `"0"`, and raises `BadSetting` naming it for any other value, so `--check server` refuses a mistyped value. `ROW_STORE_SEND` exists in phases 1 and 2 only: phase 3's first ship removes it and the step always sends. Tunables: `ROW_STORE_BATCH_ROWS` default `"500"`, `ROW_STORE_PAUSE_S` default `"0.05"`, `ROW_STORE_RETRY_S` default `"1"`, `ROW_STORE_TIMEOUT_S` default `"10"`, `ROW_STORE_SEND_BUDGET_S` default `"15"` (section 6.3). `LOCAL_DEFAULTS`: `ROW_STORE_URL="http://localhost:8787"`, `ROW_STORE_SEND="0"`, `ROW_STORE_TOKEN=""` |
| `ship.env` lines added | `ROW_STORE_URL=https://api-test-statbotics.popcornpenguins.com`, `ROW_STORE_SEND=0` (first ship; `1` from the second, section 11), `ROW_STORE_BATCH_ROWS=500`, `ROW_STORE_PAUSE_S=0.05`, `TEST_ADDRESS=api-test-statbotics.popcornpenguins.com`, `API_WORKER=statbotics-api-worker`, `PUBLISH_PROBE=1`, `IDLE_PROBE=1`, `API_ADDRESSES_SERVED_BY=statbotics-proxy`; phase 2 adds `COPY_REQUESTS=1`, `LIMITS_ACT=0` |
| Failure kinds added (`KINDS_FAILURE`) | `row-store-failed` (a send or commit the row store refused or did not answer, after its retries), `row-store-differs` (the check after a publish found a table's count or checksum different, or a row not built different when built for the check's sample), `row-store-owed` (a debt on the ledger of what is owed older than 26 h; subject `row_store/{year}` or `row_store/teams`) |
| Note kind added (`KINDS_NOTE`) | `row-store-behind` (a publish stopped at `ROW_STORE_SEND_BUDGET_S` with rows still to build or send, owed on the ledger, its log line giving the count; or a complete send that left no time for its check) |
| Their subjects | `row_store/{table}/{year}`, and `row_store/teams` for the teams table (both match `SUBJECT_PATTERNS`' third pattern as it stands) |
| Sources added (`sources.json`) | `job-row-store-fill` and `job-replay`, each `{"job": null, "late": {"rule": "never"}, "visible": {"counted": false}}` |
| Run figures added (`FIGURES`) | counts `row_store_built` (rows built), `row_store_sampled` (rows the check's sample built), gauges `row_store_owed` and `row_store_owed_age_s` (the ledger of what is owed: its rows, and its oldest debt's age), `row_store_upserts`, `row_store_deletes`, `row_store_rows_written`, `row_store_batches`, `row_store_retries` (calls answered only on a later try), `row_store_checked`, `row_store_differs`; gauge `row_store_send_s`; all in `SOURCE_FIGURES` of `cycle-current`, `cycle-trailing`, `job-team-refresh`, `job-reprocess`, `job-row-store-fill`, `job-replay` |

## 2. Directory layout

```
api-worker/                       the API Worker (TypeScript), its own yarn package
  package.json yarn.lock tsconfig.json vitest.config.ts wrangler.toml
  src/index.ts                    entry: fetch and scheduled handlers, routing        (W1)
  src/routes.ts                   the route table and parameter specs                 (W1)
  src/params.ts                   FastAPI-compatible parsing and 4xx bodies           (W1)
  src/queries.ts                  the 12 query shapes                                 (W1)
  src/row_store.ts                class RowStore                                      (W1)
  src/publish.ts                  the publish protocol's Worker side, the publish probe (W1)
  src/cache.ts                    the cache and the publish number                    (W1)
  src/schema.ts                   reads schema.json, emits DDL                        (step 0, then W1)
  src/types.ts                    the shapes the modules share                         (step 0, then the coordinator)
  src/site/                       the two page exceptions' answers                    (W2)
  src/lines/                      log lines to Sentry                                 (W3)
  src/compare/                    equal under ties                                    (C1)
  src/limits/                     ClientQueue and the limits (phase 2)                (Q3)
  src/copy/                       the copy comparison (phase 2)                       (Q2)
  scripts/compare-live.ts         the live answer comparison                          (C1)
  test/                           vitest suites, one folder per owner (test/w1, test/w2, …)
  test/calibration.json           values seen on the real runtime                     (coordinator)
backend/src/row_store/            the publish step (Python)
  schema.py, schema.json          the row store's tables                              (step 0)
  answer.py rows.py client.py send.py record.py fill.py   (skeleton at step 0, then P1)
  boards.py                       the page exceptions' columns                        (W2)
  replay.py                       the replay of match days                            (P2)
backend/tests/data/api_fixture/   the API fixture (section 9)
backend/tests/data/row_store_protocol.json   the protocol's contract vectors          (step 0)
backend/tests/fake_row_store.py   the row store's fake for the Python suite           (step 0)
docs/superpowers/rig/deploy/proxy/primary.js, legacy.js   the proxy Workers (phase 2) (Q1)
```

The fallback guards' scope gains `api-worker/src/**` (section 12.3).

## 3. The row store's schema

`backend/src/row_store/schema.json`, written by `schema.py` from the ORM classes
(`src/db_duckdb/schema.py`'s `columns`) and checked in; both sides read it.

```json
{"schema": 1,
 "tables": {
   "team_years": {"tablename": "team_years", "seasonal": true,
                  "columns": [["team", "int"], ["year", "int"], ["epa", "float"], …],
                  "indexes": [["team", "ord"], ["year", "ord"], ["ord"]]},
   …},
 "extra": {"matches": [["order_key", "str"], ["nb_high_score", "float"], …, ["board_rows", "json"]]}}
```

- **Six tables**, named as the pipeline tables: `team_years`, `events`, `team_events`,
  `matches`, `teams`, `year`. `tablename` is the ORM's `__tablename__`, used in the 400
  body for an unknown metric.
- **Every table** has, besides its columns: `rid INTEGER PRIMARY KEY`, `k TEXT NOT NULL
  UNIQUE` (the model's `pk()`), `ord TEXT NOT NULL` (the order key, below), `h TEXT NOT
  NULL` (the row hash, below), `body TEXT NOT NULL` (the stored answer, section 4).
- **Columns**: every ORM column of the table, under its own name, as `INTEGER` (`int`,
  `bool` as 0 or 1, never `true`), `REAL` (`float`) or `TEXT` (`str`, `enum` as its value,
  `json` as `json.dumps` text). Exception: `year` has 117 columns; its table holds `year`
  and one `TEXT` column `cols`, a JSON object of every other column by name.
- **`teams` holds the newest season's teams only** (as built the API reads only the newest
  season's teams file); it has no `year` column. `seasonal` is false for it.
- **Order key** `ord`: for a seasonal table `f"{year:04d}\t{pk}"`, for `teams` `pk`. Its
  ascending order is the server's order with no `metric` (seasons ascending, then the
  model's `pk()` as text, as the Parquet files are sorted).
- **Row hash** `h`: the first 16 hex characters of SHA-256 over the UTF-8 of
  `ord + "\x1f" + C + "\x1f" + body`, where `C` is the row's columns (extra columns
  included) as JSON with sorted keys, compact separators, `ensure_ascii=False`. Python
  computes it; the row store stores it as given and never recomputes it.
- **Indexes** (each on columns that never change for a row once inserted, so an update
  writes one row):

  | Table | Indexes besides `rid` and `UNIQUE(k)` |
  |---|---|
  | `team_years` | `(team, ord)`, `(year, ord)`, `(ord)` |
  | `events` | `(year, ord)`, `(ord)` |
  | `team_events` | `(team, ord)`, `(event, ord)`, `(year, ord)`, `(ord)` |
  | `matches` | `(event, ord)`, `(year, ord)`, `(ord)` |
  | `teams` | `(ord)` |
  | `year` | `(ord)` |

- **The matches table's extra columns** (W2, section 7.5): `order_key TEXT` (a key whose
  ascending order is `match_order.placement`'s order over the season's completed matches),
  nine `REAL` columns `nb_high_score`, `nb_combined_score`, `nb_losing_score`,
  `nb_high_auto_score`, `nb_high_teleop_score`, `nb_high_endgame_score`, `nb_upsets`,
  `nb_blowouts`, `nb_closest_playoff` (each a sort value: ascending order, then
  `order_key`, is the board's order; `NULL` where the match is not on that board), and
  `board_rows TEXT` (a JSON object: board name to the match's MatchRow on that board, for
  the boards the season's record files offer). A `metric` cannot name an extra column.
  The matches table then has 96 columns (80 of its own, 5 of every table, 11 extra),
  inside the 100 a table may have.
- **The table `meta`** (`name TEXT PRIMARY KEY, value TEXT` JSON): `in_force` (the publish
  number in force, an integer, 0 before the first commit), `writing` (the open publish's
  number or `null`), `curr_year`, `upcoming_seasons` (list), `breakdown_seasons` (list),
  `probe_year`, `committed_at` (ISO UTC), and `pending` (the open publish's values of the
  last four, applied at its commit).

## 4. The stored answer

`body` is exactly the bytes the server's route answers for that row alone: the model built
from the row as the Parquet file holds it (`from_row(model, columns, to_row(obj))`), its
`to_dict()`, serialised as FastAPI's `JSONResponse` of the server's version serialises a
route's answer (compact separators, `ensure_ascii=False`). One function makes it:
`backend/src/row_store/answer.py`:

```python
def answer_json(model: Model) -> str   # the route's bytes for this one row, as text
```

A list answer is `"[" + ",".join(bodies) + "]"`; a one-row answer is the body. The API
Worker builds no answer from columns.

## 5. The publish protocol

Between the pipeline (`client.py`) and the API Worker, which hands each call to the named
row store. Base: `{ROW_STORE_URL}/_row-store/{store}`.

- **Authentication**: every call carries `Authorization: Bearer <ROW_STORE_TOKEN>`. A
  missing or wrong token (compared in constant time) is `401 {"detail":"Not
  authenticated"}`, nothing read or written. An unknown store name is `404
  {"detail":"Not Found"}`. Nothing of the header is logged.
- **Bodies** are JSON, `content-type: application/json`; a body that does not parse, or
  names a table, column or field this page does not, is `400 {"detail": "<what is
  wrong>"}`, nothing written.

| Call | Body | Answer |
|---|---|---|
| `POST /publish` | `{"schema": "<schema.json's version>", "source": "<source name>", "curr_year": 2027, "upcoming_seasons": [2027, 2026], "breakdown_seasons": [2016, …], "probe_year": 2026}` | `200 {"publish": n, "in_force": m}`: `n` = the largest number ever opened + 1; `writing` = `n`; the four values go to `pending`. A publish left open by a failed one is replaced. |
| `POST /publish/{n}/rows` | `{"table": "matches", "upserts": [{"k": "…", "ord": "…", "cols": {…}, "h": "…", "body": "…"}], "deletes": ["k", …]}`, at most `ROW_STORE_BATCH_ROWS` upserts and deletes together | `200 {"upserted": u, "deleted": d, "rows_written": w}` (`w` from the cursor's `rowsWritten`); the batch is one `transactionSync`. `409 {"detail":"publish n is not open"}` when `writing` is not `n`, nothing written. |
| `POST /publish/{n}/commit` | `{}` | `200 {"publish": n}`: `in_force` = max(`in_force`, `n`), `pending` applied, `writing` = `null`, `committed_at` set. A second commit of `n` answers the same and changes nothing. `409` when `n` was never opened. |
| `GET /check?table=T&year=Y` (no `year` for `teams`) | | `200 {"table": T, "year": Y, "count": c, "checksum": "<64 hex>"}`: `checksum` = SHA-256 hex of the concatenation of `k + "\t" + h + "\n"` over the table-season's rows in ascending `k` (byte order) |
| `GET /keys?table=T&year=Y` | | `200 {"keys": [["k", "h"], …]}` in ascending `k` |
| `GET /meta` | | `200` the seven values of section 3's `meta` before `pending` (`in_force`, `writing`, `curr_year`, `upcoming_seasons`, `breakdown_seasons`, `probe_year`, `committed_at`) as one JSON object |

- **The column version**: `schema.json`'s `version`, the first 12 hex of SHA-256 over every
  table's stored and extra columns (`schema.columns_version`). A `POST /publish` whose
  `schema` is not the row store's is `409 {"detail":"schema <given> is not the row store's
  <its own>"}`, nothing opened. At its start and at each opening the row store adds to its
  tables every stored column they lack (empty until the next publish or fill writes it); a
  column the schema does not hold, or one of another type, cannot be applied that way, and
  every opening is then `409` naming it.
- **Idempotence**: an upsert sets the row whole (`INSERT … ON CONFLICT(k) DO UPDATE`); a
  delete of an absent key is no error. A batch sent twice leaves the same rows.
- **Pacing**: the pipeline sends one batch at a time and waits `ROW_STORE_PAUSE_S` after
  each answer before the next; batches of one publish go table by table in the order
  `year`, `events`, `team_years`, `team_events`, `matches`, `teams`.
- **Retries**: a call answered 5xx, or not answered within `ROW_STORE_TIMEOUT_S`, is tried
  again after each wait of `ROW_STORE_RETRY_S` and raises after the last (the bounded
  retry the Python guard does not flag); each call answered only on a later try counts
  `row_store_retries`. 401, 400, 404 and 409 are never retried.
- **The budget**: one publish step, from its start, takes at most
  `ROW_STORE_SEND_BUDGET_S` inside the server: the last-sent record's reads, the
  input digests, building the rows, the calls, waits and pauses, and the check. The
  setting is required, with no default in production, and every roll sets it from the
  routing switch: 15 s at `statbotics-proxy`, 30 s at `statbotics-api-worker`. A tick's two
  sends (its cycle's publish and its payment) and the one read of the tables and digests a
  payment cannot cut short hold the pipeline for at most about 42 s and 72 s (DEPLOY.md §3,
  "The send budget"). Each
  call's time-out is the smaller of `ROW_STORE_TIMEOUT_S` and what is left of the budget,
  no call starts once it is spent, and no rows are built unless building them (at the
  slowest build so far), their batch and the commit still fit, each at the slowest call of
  this budget so far; the check's calls are not kept back while sending, and a check that
  does not fit after a complete send is skipped with the note `row-store-behind`. A tick's
  payment begins a later entry's read only while more is left than this tick's slowest read
  of the same kind. Nothing is kept from one budget to the next. Why
  15 s while the server answers API clients: the largest publish the design foresees (week 1, about 20,000 rows) is about 5 s
  of paced writes, so a healthy send stays well inside it, and a dead or slow row store
  holds the server's process for no longer than a third of a slow partial run (51 s) once
  per publish. Building is inside it because a publish builds only the rows that changed
  (section 6.3): on the 2026 season a publish after one scored match took 4.3 s of CPU
  (2,522 rows built, the season's digests 1.4 s of it) and one after a run that changed
  nothing about 3 s (the plan, "Differences from the approved design", item 4).
  A publish with more to build than fits (a new release builds every row again; a large
  partial run) builds the rows whose inputs changed first, sends what fits, records
  `row-store-behind` and writes what is left to the ledger of what is owed (section 6.4),
  which the next publish of the season and the daily sweep pay; the sweep pays with no
  budget. The fill and the replay are jobs outside the server and run with no budget.
- **The publish number advances only at commit**; the API Worker reads `in_force` for its
  cache key (section 7.3).
- **Contract vectors**: `backend/tests/data/row_store_protocol.json`, a list of
  `{"name", "steps": [{"call": "POST /publish/1/rows", "body": {…}, "status": 200,
  "answer": {…}}]}` (the `rows_written` figures left out of the comparison). The TypeScript
  suite replays them against `RowStore` in the local runtime; the Python suite replays them
  against `fake_row_store.py`. Both must pass the same vectors.

## 6. The pipeline's side (Python, `backend/src/row_store/`)

### 6.1 Rows

```python
@dataclass(frozen=True)
class Row:
    k: str; ord: str; cols: Dict[str, Any]; h: str; body: str

Tables = Dict[str, Dict[str, Row]]          # table name -> k -> Row

def build_rows(year: int, objs: objs_type, teams: Optional[List[Team]]) -> Tables
    # the season's five seasonal tables from the run's objects, base columns only;
    # "teams" only when teams is given (the newest season's)
def rows_from_tables(year: int) -> Tables   # the same, from the pipeline tables (Parquet)
def with_boards(year: int, objs: objs_type, tables: Tables) -> Tables
    # the matches rows given W2's extra columns (boards.season_board_columns), hashes remade
def row_hash(ord: str, cols: Dict[str, Any], body: str) -> str
def input_digests(year: int, table: str, index: Dict[str, Model], objs: objs_type,
                  order: Optional[Dict[str, Any]]) -> Dict[str, str]
    # row key -> the digest of what the row is built from: the object's field values
    # (pickled), and for a match boards.board_inputs (its event's name and week and its
    # place in the season's order, boards.season_order)
def inputs_version() -> str   # the code, Python and packages that make a row's bytes, and CURR_YEAR
def build_some(year: int, table: str, objects: List[Model], objs: objs_type,
               order: Optional[Dict[str, Any]]) -> Dict[str, Row]
    # these objects' rows as build_rows and with_boards build them for the whole season
```

`with_boards` calls W2's `boards.season_board_columns(year, objs) -> Dict[str, Dict[str,
Any]]` (match key to its extra columns); every caller of `build_rows` or `rows_from_tables`
that sends rows passes them through it. `build_some` calls `boards.board_columns(year,
events, matches, order)`, the same columns for the matches given alone. P1's tests stand
in for `season_board_columns` at that seam; W2's tests hold the real one.
`build_rows` over a run's objects and `rows_from_tables` over the Parquet the same run wrote
give equal rows.

### 6.2 The client

```python
class RowStoreRefused(Exception): ...        # 4xx or retries spent; str names the call, never the token
class RowStoreClient:
    def __init__(self, url: str, token: str, store: str = "main"): ...
    def begin(self, source: str, meta: Dict[str, Any]) -> int
    def rows(self, n: int, table: str, upserts: List[Row], deletes: List[str]) -> Dict[str, int]
    def commit(self, n: int) -> None
    def check(self, table: str, year: Optional[int]) -> Tuple[int, str]
    def keys(self, table: str, year: Optional[int]) -> Dict[str, str]
```

### 6.3 Sending and checking

```python
@dataclass
class SendResult:
    tables: Dict[str, Dict[str, int]]   # per table {"upserts", "deletes", "rows_written", "batches"}
    acknowledged: Dict[str, Dict[str, Optional[str]]]  # per table, k -> h sent (None: deleted)
    built: Dict[str, Dict[str, str]]    # per table, k -> h of every row built
    settled: Dict[str, Dict[str, str]]  # per table, k -> "d:v" of each row built whose h the record now holds
    complete: bool                      # every planned row built and sent, and the publish committed

@dataclass
class TablePlan:
    keys: Set[str]                      # every key the table holds after the publish
    candidates: List[str]               # the keys whose inputs changed, in key order
    build: Callable[[List[str]], Dict[str, Row]]
    inputs: Dict[str, str]              # k -> "d:v", input digest and code version (empty: none kept)
    rebuild: List[str]                  # the keys built again only because the code changed, in key order

def send_plan(year: int, plan: Dict[str, TablePlan], *, previous: Callable[[str, Optional[int]], Dict[str, str]],
              client: RowStoreClient, source: str, budget_s: Optional[float]) -> SendResult
    # one publish, two passes over the tables in order: the candidates with the
    # deletes, then the rebuild rows; each built a batch's worth at a time in key order;
    # upserts = rows built whose h differs from previous(table, year) or is absent there
    # (a key in neither list has previous's h); deletes = previous keys not in keys;
    # batches paced; then commit. With no rows to build again the batches are those of
    # the whole table built and diffed. When the budget is spent it builds and sends no
    # more, commits what was sent and returns complete=False. A refusal raises
    # RowStoreRefused after the acknowledged batches are in the result's `acknowledged`
    # (attached to the exception).
def send_season(year: int, tables: Tables, *, previous, client, source, budget_s) -> SendResult
    # send_plan of rows built already, every row a candidate (the fill, the replay)
def check_season(year: int, expected: Dict[str, Dict[str, str]], client: RowStoreClient) -> List[str]
    # the tables whose count or checksum differ from expected (table -> k -> h), each
    # recorded row-store-differs
def check_sample(year, plan, held, result, client) -> List[str]
    # ROW_STORE_CHECK_SAMPLE rows the publish did not build, drawn by its number, built
    # and compared with the record; a table where one differs is row-store-differs
def pay_owed(store: str = "main") -> None
    # every debt of the ledger paid with no budget, from the pipeline tables (the sweep)
def publish_rows(year: int, objs: objs_type, teams: Optional[List[Team]], *, only=None, budget=True) -> None
    # the step the pipeline calls; nothing when switch("ROW_STORE_SEND") is False
```

**In phases 1 and 2 `publish_rows` runs after the snapshot**, at five places in
`backend/src/data/main.py`: the partial current-season cycle, `publish_curr_year`, the
trailing publish, a past season's recompute (after its record and Events order files, where
no snapshot is written), and `refresh_teams` (the teams table alone, after its snapshot
write). Every prepared file, the pipeline tables and the snapshot are written before it,
so nothing the row store does can make a run happen again or change what the run
published. Inside it:

1. The last-sent record of each table with its input digests (section 6.4), then the
   input digest of every object of the season (`input_digests`); the candidates are the
   keys whose digest differs from the record's (or is absent there), the rebuild rows
   those whose digest is the record's under another code version: a row whose inputs and
   code are the record's has the record's hash, so a whole-season build diffed against
   the record would not send it. Then `send_plan` with `previous` the record's hashes and
   `budget_s` what is left of `ROW_STORE_SEND_BUDGET_S` from the step's start (none when
   the sweep pays what is owed).
2. The last-sent record is updated with every acknowledged row, and the `"d:v"` of every
   row built whose hash it now holds, whatever the outcome; what the plan did not bring
   to the record goes to the ledger of what is owed (section 6.4), paid by the next
   publish of the season and by the daily sweep (`pay_owed`). A debt older than 26 h (the
   sweep's day and 2 h of slack) is the failure `row-store-owed`.
3. The step's one outer edge (`publish_rows`) takes every `PublishStepFailed`: a refusal,
   no answer within the retries or the budget, an answer of another shape (any call, the
   check's included), or a last-sent record that cannot be read or written
   (`record.RecordUnavailable`, never the pipeline's own `read-failed`/`write-failed`).
   Each is one `row-store-failed` with the table's subject, and nothing is raised: the run
   ends with that failure on record (the failure record, `/info`, Sentry) and its snapshot
   already written. A send stopped by the budget with rows left, or a complete send that
   left no time for the check, records the note `row-store-behind`. The budget counts from
   the step's start: the record's reads, the digests, building the rows, the calls, the
   pauses and the check. This edge is
   on the allowed-fallbacks list as `kept`, deciding section the design's phase 1.
4. Only after a complete send, `check_season`, then `check_sample`: a difference records
   `row-store-differs`; it is repaired by the fill once its cause is found. The table
   check shows the row store holds the record plus what was built; the sample shows a row
   the publish did not build is still what a whole-season build makes; the fill's check
   compares every row.

In phase 3, when clients read the row store, the send stays after the snapshot; how its
debts are paid and bounded then is section 16.8.

### 6.4 The last-sent record

One object per table and season in the pipeline's store (Google's storage until phase 4):
`state/row_store/{store}/{year}/{table}.json` (`state/row_store/{store}/teams.json` for
`teams`), `{"schema": 1, "publish": n, "rows": {k: h}, "inputs": {k: "d:v"}}`, read and
written through `state_objects` (by generation, `no-store`). `inputs` holds each row's
input digest `d` and the code version `v` (`inputs_version`, 12 hex) it was built under;
a digest stands only beside the hash it was kept with (a row acknowledged again drops it
unless the publish settles a new one). An absent record reads as empty, so the first
publish of a season builds and sends every row; a record without `inputs` holds no
digest, so its next publishes build every row again. The replay keeps its record in
memory and writes none.

Beside the records, the ledger of what is owed, `state/row_store/{store}/owed.json`,
`{"schema": 1, "owed": {key: {"since": s, "rows": n, "changed": c}}}`, a key per season
(`"2019"`) and `"teams"`: the rows a publish planned and did not bring to the record (not
built, built and not acknowledged, deletes not sent), `c` of them because their inputs
changed, owed since `s` (epoch seconds). Every publish writes its tables' entries at its
end (an entry keeps its `since` until paid); the daily sweep pays every entry with no
budget, from the season's pipeline tables; the fill removes its seasons' entries.

### 6.5 The fill

`python -m src.row_store.fill [--year YEAR] [--store main] [--check-only]`, run as a Cloud
Run job inside `failures.run("job-row-store-fill")`, with the scheduled jobs paused for its
length as `make reprocess-year` pauses them (so no publish of the service meets the fill's
publish): for each season the pipeline's index names (or `YEAR`), `rows_from_tables`
through `with_boards`, then `send_season` with `previous` = the row store's own `keys` and
no budget, then the last-sent record with each row's input digest (made from the tables;
a digest is over the values in one typing, `rows._one_typing`, so it equals the digest
the run's own objects give, settled after the phase 3 review), then `check_season`. It prints one line per table and
season: `row-store-fill {year} {table} upserts=… deletes=… count=… equal=yes|no`.
`--check-only` sends nothing and prints the same lines from `check`.

### 6.6 The replay

`python -m src.row_store.replay --day YYYY-MM-DD --season 2026 [--batch-rows N]
[--pause-s S]`, a Cloud Run job inside `failures.run("job-replay")`, sending to the store
`replay` only (the plan's unit P2), with no budget. Its first publish, numbered 0 in its
lines and left out of every timing figure, brings the replay row store to the season as at
the day's start (every match of the day and after unplayed), with `previous` = the replay
row store's own `keys`; each later publish holds the matches whose time falls in one
minute of the day, with `previous` = the replay's in-memory record. It writes nothing to
Google's storage or the site bucket; its one write outside the replay row store is its
source's failure record in the private bucket, as every run's. It prints one line per
publish: `replay {day} publish={i} matches={m} upserts=… deletes=… rows_written=…
send_s=…`. `--list-days` sends nothing and prints `{day} {scored matches} week={w}` for
each match day of the season.

## 7. The API Worker

### 7.1 Routes

| Path | Answer | Phase |
|---|---|---|
| `/v3/` and the six entity roots `/v3/year/`, `/v3/team/`, `/v3/team_year/`, `/v3/event/`, `/v3/team_event/`, `/v3/match/` | the server's answers: `/v3/` is `{"name":"Year V3 Router"}`, each entity root the server's `404` | 1 |
| `/v3/year/{year}`, `/v3/years`, `/v3/team/{team}`, `/v3/teams`, `/v3/team_year/{team}/{year}`, `/v3/team_years`, `/v3/event/{event}`, `/v3/events`, `/v3/team_event/{team}/{event}`, `/v3/team_events`, `/v3/match/{match}`, `/v3/matches` | from `main`, as the server's `src/api/*.py` | 1 |
| `/v3/site/upcoming_matches`, `/v3/site/noteworthy_matches/{year}` | from `main`, W2's answers | 1 |
| `/_row-store/{store}/…` | section 5 | 1 |
| `POST /_row-store/main/sentry-test` (with the token) | writes one `sentry-test` log line and one test error through `lines.sentryTest()`, answers `200 {"sent": true}` | 1 |
| `GET /_compare/sort-values?path=<list route>&metric=<column>&key=<row key>…` | the live comparison's read (`src/sort_values.ts`): `200 {"values": {key: value}}`, each key's value of the metric as the row store sorts the list by it, a key the table does not hold left out; at most 100 keys, one primary-key read of `main`, never cached; 404 for a path that is no list route, 400 for no metric, a metric that is no column, no key or more than 100, 405 for another method | 1 |
| `/`, `/info`, `/docs`, `/redoc`, `/docs/oauth2-redirect`, `/openapi.json`, `/v3/data/failures` | section 16.3 | 3 |
| `/v3/data/*`, `/v3/site/update_curr_year`, anything else | `404 {"detail":"Not Found"}` | 1 |

- **Parameters**: each route takes exactly the server's parameters, with FastAPI's parsing
  (booleans `true/1/yes/on/false/0/no/off`, case as FastAPI takes them; a repeated
  parameter as FastAPI reads it; unknown parameters ignored) and bounds (`src/api/query.py`:
  `year` 2002 to `curr_year` from `meta`, `team` 0 to 99,999, `limit` 1 to 1,000, `offset`
  0 to 1,000,000,000, `week` 0 to 8, the site routes' bounds). A value refused is the
  server's `422` body byte for byte; an absent row the server's `404` body; an unknown
  `metric` the server's `400` body (`metric X is not a column of <tablename>`).
- **Methods and headers**: `GET` as the server; `OPTIONS` and `HEAD` as the server's
  CORS middleware and FastAPI answer them. Every answer carries `content-type` as the
  server's, `access-control-allow-origin: *`, and `x-statbotics-release: <RELEASE_COMMIT>`.
  That header and the three `x-row-store-*` headers of section 7.2 are added on purpose;
  the server's other headers are compared once by `make compare-live --headers`
  (section 9.3), not in the suite.
- **A request that fails** because the row store cannot be reached or raised is a 5xx
  (`{"detail":"Internal Server Error"}`, status 500) and one Sentry error through
  `lines.error()` (section 8), as the server's route errors are.
- **Query shapes** (`queries.ts`): one per reader of `src/db_duckdb/main.py` the routes
  use, over the schema of section 3. Without `metric`: `ORDER BY ord`. With `metric`:
  `metric IS NOT NULL`, `ORDER BY metric ASC|DESC` as the server (descending when
  `ascending` is absent), then `ord`. `/v3/matches` filters **any** `district` through
  `events` (the matches table has no district column, as `get_matches` does it:
  `event IN (SELECT k FROM events WHERE district = ? [AND ca_half = ?])`, the halves as
  `district = 'ca' AND ca_half = ?`); `/v3/team_events` filters the halves through
  `events` and any other district by its own column. Rows are chosen by `rid` first and their bodies read after
  (`SELECT body FROM t JOIN (SELECT rid, row_number() OVER () AS pos FROM … LIMIT ?
  OFFSET ?) USING (rid) ORDER BY pos`), so a sort never carries bodies. `year`'s `metric`
  is `json_extract(cols, '$."<metric>"')`, except `year` itself.

### 7.2 The row store's methods (Durable Object RPC, inside the Worker)

```ts
class RowStore extends DurableObject {
  publishBegin(body: BeginBody): Promise<{ publish: number; in_force: number }>;
  publishRows(n: number, body: RowsBody): Promise<{ upserted: number; deleted: number; rows_written: number }>;
  publishCommit(n: number): Promise<{ publish: number }>;
  check(table: string, year: number | null): Promise<{ count: number; checksum: string }>;
  keys(table: string, year: number | null): Promise<[string, string][]>;
  meta(): Promise<Meta>;
  inForce(): Promise<number>;
  read(req: ReadRequest): Promise<ReadAnswer>;
}
type ReadAnswer = { status: number; body: string; timing: StoreTiming };
type StoreTiming = {
  rows_read: number; instance_age_ms: number; idle_ms: number | null; first: boolean;
  steps: number; passes: number; walk: string | null; turn: boolean;
  run_reads_before: number; run_rows_before: number;
};
```

`run_reads_before` and `run_rows_before` (Mon 2026-12-21): the reads that ended ahead of
this one and the rows they read. A run is the reads the object handles without its clock
moving: they count the reads its run ended before it arrived (exact, the clock does not
move within a run), and every read that ended between its arrival and its end, which for a
list page that first yields, a stepped read and a read waiting for the turn is the work it
waited behind. So a read's wait behind others is told apart from its own work
(`rows_read`); `burst/yield.test.ts` holds it for pages sent together. Both go on the request's slow line beside `rows_read`
(`w1/store_timing.test.ts`, `burst/lines.test.ts`); `make limits-table` reads them per burst
(the waves).

`StoreTiming`: `rows_read`, the rows SQLite read for the query (the object's clock does not
move during a query, so its time cannot be measured inside the object: "Settled after the
preparatory ship", "Bursts"); `instance_age_ms` since its constructor ran; `idle_ms` since
the request before this one, `null` when this is the object's first since it started
(`first: true`), both as the object's clock reads them when the read starts. The Worker
sets them on the answer as `x-row-store-rows-read`, `x-row-store-age-ms`,
`x-row-store-idle-ms` and passes them to
the lines. Every stub of a row store is got through one function, `rowStore(env, name)`
in `row_store.ts`, which passes `{ locationHint: "enam" }`; a test holds it.

### 7.3 The cache and the publish number

- Each isolate keeps `in_force` and the time it read it; it calls `inForce()` again when
  that time is 5 seconds old or more (a clock the tests move).
- An answer to a public route is looked up in `caches.default` under
  `https://cache.statbotics.invalid/{in_force}{path}?{query as the route reads it}`: the
  last value of each parameter the route takes, in the route's order (FastAPI ignores
  every other parameter); a miss is answered from the row store and put there with
  `cache-control: public, max-age=86400`, in the background. The Upcoming list depends on
  the time: its key also holds the minute (`/{in_force}/m{minute}{path}`) and its
  `max-age` is 60, so it is kept no longer than a minute. Only answers with status 200, 404, 400 and 422 are kept. Paths under
  `/_row-store/` are never cached.

### 7.4 Bindings and configuration (`api-worker/wrangler.toml`)

`name = "statbotics-api-worker"`, `main = "src/index.ts"`, a pinned `compatibility_date`,
`routes = [{ pattern = "api-test-statbotics.popcornpenguins.com", custom_domain = true }]`,
`[[durable_objects.bindings]]` `ROW_STORE`/`RowStore` and (phase 2) `CLIENT_QUEUE`/
`ClientQueue`, `[[migrations]] tag = "v1" new_sqlite_classes = ["RowStore"]` (phase 2:
`tag = "v2" new_sqlite_classes = ["ClientQueue"]`), `[triggers] crons = ["0 * * * *"]`,
`[observability] enabled = true`, invocation logs off. The `[vars]` and secrets of
section 1.

### 7.5 The page exceptions (W2, `api-worker/src/site/index.ts`)

```ts
type Sql = SqlStorage;                        // the row store's own
export function answerUpcoming(sql: Sql, p: UpcomingParams, meta: Meta, nowMs: number): { status: number; body: string };
export function answerNoteworthy(sql: Sql, year: number, p: NoteworthyParams, meta: Meta): { status: number; body: string };
type UpcomingParams = { country?: string; state?: string; district?: string; elim?: "qual" | "elim";
                        minutes: number; limit: number; metric: "predicted_time" | "max_epa" | "sum_epa" | "diff_epa" | "time" };
type NoteworthyParams = { country?: string; state?: string; district?: string; elim?: "qual" | "elim"; week?: number };
```

W1 parses and bounds the parameters (section 7.1) and calls these inside `read`.
`answerUpcoming` reads the seasons of `meta.upcoming_seasons` with `now` = `nowMs`
minus five minutes, as `get_upcoming_matches`. `answerNoteworthy` chooses the matches in
scope by their event (`event_in_scope`'s rule) and `elim`, and orders each board by its
`nb_` column then `order_key`, 30 a board; `records` from `board_rows`, the part boards
offered only for seasons in `meta.breakdown_seasons`. Python side:

```python
# backend/src/row_store/boards.py
def season_board_columns(year: int, objs: objs_type) -> Dict[str, Dict[str, Any]]
    # match key -> {"order_key": …, "nb_…": …, "board_rows": json text}, for every match
    # of the season (NULLs for a match not completed)
```

### 7.6 The publish probe (`PUBLISH_PROBE=1`)

At each `POST /publish/{n}/rows`, the Worker starts, together with the batch, two reads
against the same row store, through `read` and never the cache: one row by key (the
batch's first upserted key when the table is `team_years`, else `team_years`' row
`254_{probe_year}`) and one bulk page (`/v3/matches?year={probe_year}&limit=1000`). It
times each from the Worker's call to the end of its answer, and the batch likewise, and
writes one `publish-probe` line (section 8.2) when all three end. The probe's reads never
fail the batch's answer; a probe read that fails sets `probe_failed` on that line (its kind,
`lookup` or `page`), so a probe that always fails is seen as lines with `probe_failed`, not
as a publish with no lines.

### 7.7 The idle probe (`IDLE_PROBE=1`)

The scheduled handler runs every hour; at 00, 01, 03, 07 and 15 UTC it reads
`/v3/team_year/254/{probe_year}` from `main` through `read`, timed, and writes one
`idle-probe` line. The gaps between probes are then 1, 2, 4, 8 and 9 hours whenever no
other request reached the row store meanwhile; the line's `idle_ms` says what the gap was.

## 8. Log lines

All go to Sentry's server project as log lines through `@sentry/cloudflare` (W3,
`api-worker/src/lines/index.ts`), attribute `part: "api-worker"`. A line that cannot be
built or sent is counted in `lines_dropped` on the next summary line and fails no answer.

```ts
export function request(e: RequestFacts): void;           // every answered request
export function publishProbe(e: PublishProbeFacts): void;
export function idleProbe(e: IdleProbeFacts): void;
export function error(err: unknown, facts: { path: string; family: string }): void;  // one Sentry error per route family and cause a day, path's query kept, headers never
export function sentryTest(): void;                        // one `sentry-test` log line and one test error
export function flush(ctx: ExecutionContext): void;        // sends what is due, in waitUntil
```

W3 owns all six; W1 calls `error` for every 5xx and `sentryTest` from its route.

### 8.1 API latency lines (the server's shapes, with these differences)

- `event: "summary"`, one per family and isolate per `API_SUMMARY_S` (300 s) interval with
  requests, with the server's attributes `family`, `count`, `count_5xx`, `count_4xx`,
  `count_429`, `p50_s`, `p90_s`, `p99_s`, `max_s` and the bucket counts of
  `api_lines.BUCKETS`; `state` is `"none"`; instead of the instance's attributes,
  `isolate` (a random id per isolate), `colo` (`request.cf.colo`), `cache_hits`,
  `store_ms_p99`, `lines_dropped` and (phase 2) `observe_failed`. Families as
  `api_lines.family`.
- `event: "slow"` for a request of 1 s or more: `family`, `path` (cut to the server's
  `PATH_BYTES`), `status`, `duration_s`, `store_ms`, `cached`, `colo`, the store timing,
  and (phase 2) `queue_ms` when the limits' queue held the request, with the queue object's
  account of it when the object gave one (limits `QueueFacts`): `queue_wait_ms` (the wait for
  a turn), `queue_object_ms` (inside the object), `queue_reach_ms` (`queue_ms` less
  `queue_object_ms`: the journey to the object and back, its write's confirmation included),
  `queue_age_ms`, `queue_first` (the instance's first `enter`), `queue_ready_ms` (its start's
  storage read) and `queue_sync_ms` (its latest write's confirmation, once measured).
- `event: "store-retry"` for each read of the row store tried again after a failure
  Cloudflare marks retryable (`store_read.ts`): `path`, `attempt`, `tries`, `elapsed_ms`,
  `error`; the retries also count as `store_retries` on the client's `client-limits` line.
- `make api-latency` merges the server's and the Worker's lines and prints them side by
  side by `part` (`server`, `api-worker`). Its stalls and gaps are read from the server's
  lines only (`part: server`): a gap is an interval with no summary line from the server,
  which the Worker's lines must not fill.

### 8.2 `publish-probe`

`event: "publish-probe"`, `store`, `publish`, `table`, `batch_rows`, `write_ms`,
`lookup_ms`, `page_ms`, `lookup_store_ms`, `page_store_ms`, `probe_failed` (absent, or
`lookup`, `page` or `both`), `colo`.

### 8.3 `idle-probe`

`event: "idle-probe"`, `hour_utc`, `read_ms`, `query_ms`, `instance_age_ms`, `idle_ms`,
`first`, `colo`.

### 8.4 The limits log (phase 2, `ClientQueue`)

A **client id** is the first 16 hex of HMAC-SHA-256 of `ip + "\n" + user_agent`, keyed by
HMAC-SHA-256 of the label `statbotics client id v1` under the Worker's `ROW_STORE_TOKEN`
(a secret the Worker holds already; the key is never logged), so a line's id cannot be
turned back into an address by trying addresses. One line per
client per five-minute interval in which it made a request, written by its `ClientQueue`
at the interval's end (an alarm): `event: "client-limits"`, `client`, `user_agent` (cut to
120 bytes), `country` and `as_org` (`request.cf`), `interval_start`, `requests`,
`max_in_flight`, `max_per_minute` (the queue object's own count, every isolate's),
`would_wait`, `would_wait_ms_max` and `would_wait_ms_total` (how long they waited, or
would have), `would_refuse_queue` (waited past 30 s), `would_refuse_budget` (past 600 a
minute), `tickets_dropped` (a ticket not left within 10 minutes), `acting` (`LIMITS_ACT`),
(a request counts in `requests` in the interval it entered in; its wait, with its time and
any refusal, in the interval in which the wait ended, and an answer in the interval it was
made in, so a burst near an interval's end has the next interval's line, with the client's
user agent, `acting` and place, even when that interval holds no request of its own),
`limits_state` (Mon 2026-12-21; the first that holds: `refused`, a 429; `queued`, a request
waited; `close`, `max_in_flight` 4 or `max_per_minute` 480 or more; `clear`), and with the
latency figures `answered_ordinary`, `answered_bulk`, `lat_bulk_max_s` and the bulk pages'
buckets `lat_bulk_*` (an interval kept over the deploy that brought them counts its earlier
requests in `answered` and in neither size). No line holds an IP address. Tickets are random ids. `make limits-table [HOURS=72]` prints clients by how near each came to a
limit: the largest of `max_in_flight / 4` and `max_per_minute / 600` first.

### 8.5 Copy lines (phase 2)

`event: "copy-summary"` per isolate per interval: `address` (which API address the copy
came from), `copies`, `equal`, `equal_under_ties`, `differ`, `server_changed` (the
server's answer fetched again differed from the first), `copy_failed`, `order_undefined`
(a differing page of a list whose order the server leaves to its plan, not judged),
`not_compared` (past the ceiling on asking the server again: 4 in flight, 100 an interval,
per isolate). A metric list is judged with the row store's sort values. `event:
"copy-difference"` for each difference, at most `COPY_LINES_PER_DAY` (1,000) a UTC day
per isolate: `address`, `path` (cut), `server_status`, `worker_status`, `pointer` (the
first differing JSON pointer), `family` (the route family), `server_value`, `worker_value` (each cut to 200 bytes),
`in_force`. `make copy-differences [HOURS=24]` prints them grouped by route family and
pointer.

## 9. The answer comparison

### 9.1 The API fixture (`backend/tests/data/api_fixture/`)

- `parquet/{year}/{table}.parquet`: seasons 2002, 2019, 2026 and 2027;
  2027 cut to two events (2027casac and 2027cayos as made at the join, no match played),
  the team years and teams of every team the fixture names, and its year row; each cut
  keeps the rows in the order the pipeline wrote them;
  2026 cut to eight events (a California district event of each half, a district
  championship, a regional, an off-season event, 2026isios, 2026cancmp and one event of
  week 1) with every team event, match and team year they name; 2002 and 2019 cut to two
  events each. As made at step 0: 2002cmp and 2002nj; 2019casj and 2019oncmp; 2026arli,
  2026caclv, 2026cancmp, 2026casgv, 2026catstd, 2026isios, 2026mefal and 2026oncmp
  (476 matches, 219 team events, 200 team years); at the join, 2027's 78 team events,
  266 team years and 305 teams. The rows are 22 MB as text (the team years'
  `team_matches` column alone 8 MB), so both large files are kept gzipped as base64 text
  in lines of 76 characters (`answers.jsonl.gz.base64`, `rows.jsonl.gz.base64`, about
  3 MB each): the Worker's test runtime does not take a 21 MB module. `answers.jsonl`
  keeps each distinct body once (`same_as`).
- `requests_real.txt`: distinct request lines (path and query) of the public routes and
  the two page exceptions, drawn from the server's request logs by route family in
  proportion, at least 8 of a family where the logs hold that many, the pipeline's own
  calls left out. As made at step 0: 466 lines from 60,000 log entries read 2,000 a day
  over Tue 2026-11-17 22:11 PT to Wed 2026-12-16 23:59 PT.
- `requests_edge.txt`: the edge-case set, generated from `schema.json` by
  `backend/scripts/make_edge_requests.py`: every filter alone and in pairs, every column as
  `metric` in both directions (and with `ascending` absent), `limit` 0, 1, 1000, 1001,
  `offset` 0, past the rows, 1,000,000,000 and 1,000,000,001, each parameter empty, of the
  wrong type and repeated, unknown parameters, and a key of each table that does not
  exist.
- `answers.jsonl`: one line per request of both sets, `{"request": "…", "status": 200,
  "content_type": "application/json", "body": "…"}`, made by the server's app over the
  fixture with the clock fixed at Sat 2026-03-07 18:00 UTC.
- `rows.jsonl`: the fixture's rows as `POST /publish/{n}/rows` bodies, one per line, made
  by `backend/scripts/make_fixture_rows.py` (P1: `with_boards(rows_from_tables(…))` over
  the fixture), plus a first line holding the `POST /publish` body. It needs P1's and W2's
  code, so the coordinator makes it at the join, with W2's
  `backend/scripts/make_board_vectors.py` for `row_store_board_vectors.json`, and adds
  `backend/tests/test_api_fixture_rows.py` ("both files are their scripts' output").

### 9.2 The suite's comparison

`api-worker/test/c1/answers.test.ts` loads `rows.jsonl` into a `RowStore` in the local
runtime once, sends every request of `answers.jsonl` to the Worker's `fetch`, and passes
when each answer is equal under ties to the recorded one.

### 9.3 The live comparison

`node --import tsx api-worker/scripts/compare-live.ts --a https://<server's own address>
--b https://api-test-statbotics.popcornpenguins.com --requests <file>…`: each request to
both, one at a time; a difference is asked again once of both (a publish between the two
asks is not a difference when the second asks agree); prints one line per difference and
`compare-live: N requests, E equal, T equal under ties, D differ`, exit 1 when `D > 0`.
It judges a tie by the sort values it reads from `--b`'s `GET /_compare/sort-values`
(section 7.1), and for a page of a list whose order is undefined (rule (b) below) it reads
both whole lists, page by page, and passes them as `whole`. With `--headers` it also prints, for the first request of each route family, every
response header that differs between the two, other than those section 7.1 adds on
purpose.

### 9.4 Equal under ties (`api-worker/src/compare/index.ts`)

```ts
export function equalUnderTies(req: URL, a: Answer, b: Answer, sortValueOf?: (key: string) => unknown,
                               whole?: { a: unknown[]; b: unknown[] }): Verdict;
type Answer = { status: number; contentType: string; body: string };
type Verdict = { kind: "equal" | "ties" | "differ"; pointer?: string; a?: string; b?: string };
```

Equal when status, content type and bytes are equal. Equal under ties when status and
content type are equal, both bodies are JSON lists, and either (a) the request has a
`metric`, the sequence of the metric's values is the same in both, and each run of equal
values holds rows that are equal as JSON objects once the run is taken as a multiset
(rows of a run that reaches the end of the page may differ from the other side's when
their metric value is the run's value, read through `sortValueOf`); or (b) the request has
no `metric` and is `/v3/matches` with any `district`, or `/v3/team_events` with `district`
`norcal` or `socal` (the server's order there depends on DuckDB's plan for its subquery),
and the lists are equal as multisets; or (c) as (b) but a page (`limit` or `offset` given)
whose rows differ, with `whole` given and both pages of one length: every row of both pages
and of `whole.a` is a row of `whole.b` (the side whose order is defined, the API Worker's)
and the whole lists have one length (the server's pages of such a list can overlap and drop
rows, so of `whole.a` only its length and its rows' membership are judged). Anything else
differs, with the first differing JSON pointer.

## 10. Phase 2: the copy

- **The proxies** (`docs/superpowers/rig/deploy/proxy/primary.js`, `legacy.js`; `deploy.sh`
  fills in `MAP`, the legacy redirect and `COPY_REQUESTS` as constants of the script text,
  as it fills `MAP` as built): for a `GET` whose path is not under
  `/v3/data/` and is not `/v3/site/update_curr_year`, and when `COPY_REQUESTS` is `1`, the
  proxy returns the server's answer as with copying off (status, every header,
  `Content-Length` through a fixed-length stream when the server sent it with no
  `Content-Encoding`, the same bytes), passing each chunk to the client first and to the
  hash after (it reads the server no faster than the client reads, so it never holds an
  answer whole, and a hash that fails abandons the copy, never the answer), and, in
  `event.waitUntil` once the client has read the whole answer, sends `GET https://api-test-statbotics.popcornpenguins.com`
  + the same path and query with headers `x-statbotics-copy-token: <COPY_TOKEN>`,
  `x-statbotics-client-ip` (`CF-Connecting-IP`), `x-statbotics-client-ua` (the request's
  `user-agent`), `x-statbotics-address` (the host asked), `x-statbotics-server-status`,
  `x-statbotics-server-sha256` (64 lowercase hex characters), `x-statbotics-server-ms` (a
  whole number of milliseconds, from the proxy's call to the server's headers). Nothing in
  the copy can change, delay, truncate or fail the client's answer; a client that stops
  reading first leaves no copy and nothing reported; a copy that fails is an exception of
  the proxy's `waitUntil`, which each account's log export sends to Sentry. The copy is
  built afresh: no `x-statbotics-*` header the client sent is passed into it. Each proxy is
  uploaded as multipart with metadata `{"body_part": "script", "compatibility_date": <the
  one date>, "keep_bindings": ["secret_text"]}`.
- **The API Worker** treats a request with a valid `x-statbotics-copy-token` (compared in
  constant time) as a copy: answers it as any request (cache included), takes the client
  from the `x-statbotics-client-*` headers into the limits (section 8.4), compares its
  answer's SHA-256 with the server's, and on a difference fetches the same request from
  `SERVER_ORIGIN` and judges it with `equalUnderTies`. A request carrying an invalid copy
  token is `401`. A request with no copy token is identified by its own address and user
  agent, whatever `x-statbotics-client-*` headers it carries.
- **Not yet observed:** whether a proxy's secret survives the upload with `keep_bindings`
  that `upload-proxies` does at every ship (the code records that an upload resets the
  observability setting, which each upload sets again). Phase 2's first coordinator step
  observes it before any ship copies: `make copy-token`, then a ship, then read each
  script's bindings and compatibility date, recorded as seen. If the secret does not
  survive, `upload-proxies` sets it at each upload from Google's secret store, read into
  the process as section 11 says.

## 11. Make targets and command lines

| Target | Runs | Unit |
|---|---|---|
| `make test-api-worker` | `cd api-worker && yarn install --frozen-lockfile --non-interactive && yarn -s vitest run`, timed like the other suites; joins `make test` | D1 |
| `make row-store-token [ROTATE=1]` | `python3 deploy/row_store_token.py`. Safe to run any number of times: when Secret Manager has no `row-store-token`, it creates it with a random 32-byte value (through standard input) and grants the compute service account `roles/secretmanager.secretAccessor` on it; in every run it then ensures that grant and, when the Worker exists, copies Google's latest version into the Worker secret `ROW_STORE_TOKEN` (read into the process and passed through standard input). It never makes a new value unless `ROTATE=1`, which adds a new version and must be followed by `make ship` in the same step (the service reads `:latest` only at its roll). Prints `row-store-token: <created|exists>, granted, worker <set|absent>` only | D1 |
| `make row-store-fill [YEAR=…] [STORE=main] [CHECK_ONLY=1]` | pauses the scheduled jobs as `make reprocess-year` does, runs the Cloud Run job `statbotics-row-store-fill` (the service's image, 2 CPU, 8 GiB) with section 6.5's command, and resumes them, also on failure | D1 |
| `make replay-match-day DAY=… [BATCH_ROWS=…] [PAUSE_S=…]` | the Cloud Run job `statbotics-replay` running section 6.6's command; `DAY=list` runs it with `--list-days` | D1 |
| `make compare-live [REQUESTS=…] [HEADERS=1]` | section 9.3 with both request files, against the server's own address and the test address | D1 |
| `make row-store-timing [HOURS=24] [STORE=main]` | `sentry_setup.py row-store-timing`: the `publish-probe` lines' percentiles of `lookup_ms` and `page_ms`, the longest publish's summed `write_ms`, lines with `probe_failed`, and the verdict line. **The verdict reads the lookup's 99th percentile**, by the design's rule ("over 1 second, half the target": the 2 s target is the lookups'); the bulk page's figures are printed beside it against its own 5 s target | `Makefile` line D1, reader W3 |
| `make idle-probes [DAYS=3]` | `sentry_setup.py idle-probes`: the `idle-probe` lines, one per line | `Makefile` line D1, reader W3 |
| `make edge-copy-check` | `python3 deploy/edge_copy_check.py --data-url https://data-statbotics.popcornpenguins.com`: the test file `test/edge-copy-check.bin` in the site bucket, written, read until the edge holds it, rewritten, read again, purged, the time to the new bytes printed, then deleted (the plan's unit D1) | D1 |
| `make api-worker-sentry-test` | `POST /_row-store/main/sentry-test` (section 7.1), the token read from Google's secret store into the process and sent in the header, then the `sentry-test` line read back | D1 |
| `make copy-token` (phase 2) | as `row-store-token`, for `COPY_TOKEN`, into the three Workers | Q4 |
| `make limits-table`, `make copy-differences` (phase 2) | section 8 | `Makefile` lines Q4, readers Q3, Q2 |

**The token in rig commands.** No rig command takes `ROW_STORE_TOKEN` or `COPY_TOKEN` from
the operator's environment, a command line or a file: each reads Google's latest version
with `gcloud secrets versions access latest --secret=…` into its own process (standard
output captured, never echoed) and sends it in a header. The calibration run of section 12
does the same.

**Credentials for `wrangler`.** Every `wrangler` call on the primary account sets
`CLOUDFLARE_API_TOKEN="$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"` and
`CLOUDFLARE_ACCOUNT_ID="$POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"` on its own command, as
`SITE_DEPLOY` does, because in this repository the unprefixed names are the legacy
account's. Only the legacy proxy's upload (phase 2) uses the unprefixed names.

**`make ship`** gains, in its first part after `upload-tool`: `api-worker-deps` (`yarn
install --frozen-lockfile` in `api-worker/`), `deploy-api-worker` (`wrangler deploy` in
`api-worker/`, credentials as above, with `--var RELEASE_COMMIT:<commit> --var
SENTRY_DSN:<server DSN> --var PUBLISH_PROBE:… --var IDLE_PROBE:…`), before `roll`; the
roll adds `ROW_STORE_URL` and `ROW_STORE_SEND` to `--update-env-vars` (the names of
`--list roll`) and `--update-secrets ROW_STORE_TOKEN=row-store-token:latest` (the names of
`--list roll-secrets`); the second part gains `api-worker-check` (`python3 -u
deploy/api_worker_check.py --address https://<TEST_ADDRESS> --commit <commit> --served-by
<API_ADDRESSES_SERVED_BY>`). `check-deploy-src` refuses uncommitted changes under
`api-worker` as under `backend` and `frontend` (phase 2 adds
`docs/superpowers/rig/deploy/proxy`). Phase 2 adds `upload-proxies` after
`deploy-api-worker` (both accounts' proxies, then the log export again).

## 12. Fakes and calibration

| Outside system | Fake in the suite | Calibration run (once, during the build) |
|---|---|---|
| Cloudflare's Worker and Durable Object runtime | workerd through `@cloudflare/vitest-plugin` (Miniflare; the package `@cloudflare/vitest-pool-workers` was renamed to it), run locally, storage in a temporary folder, every outbound `fetch` answered by the suite's configuration with a 500 naming the refusal, so nothing leaves the machine (`test/step0/outbound.test.ts`) | the coordinator, after the first ship: the contract vectors sent to the replay row store, publish numbers compared relative to the first answer, their `rows_written` figures recorded; after the fill, a boolean column read back through a public route's filter (`/v3/matches?event=…&elim=true`, compared with the server's by `make compare-live`); written to `api-worker/test/calibration.json` (`seen` with date, `believed` until then) |
| The row store, seen from the pipeline | `backend/tests/fake_row_store.py`, the protocol in memory, with `SEEN` and `BELIEVED` lists | the contract vectors (section 5) on both sides; then the first real publish's check |
| R2 (failure record, phase 3) | Miniflare's R2 binding | phase 3 |
| Cloudflare's cache and purge (edge check) | an opener stand-in in `test_edge_copy_check.py` | the edge check itself, in production |
| Sentry (Worker lines) | a recording transport injected into `lines` | `make api-worker-sentry-test` |
| Cloudflare's interface (routes read by `api_worker_check.py`, token steps) | the rig's opener and fake `wrangler`/`gcloud`, as `test_ship_target.py` uses | the first ship's output |
| TBA | `tests/fake_tba.py` (exists); the replay reads stored archives only and asks TBA nothing | none |
| Google's storage | `tests/fake_gcs.py` (exists) | none |

### 12.3 The fallback guards for the new code

Written at step 0, so every unit's Worker code is under a guard from its first line. The
TypeScript guard (`frontend/tests/fallbacks.test.mjs`) gains `api-worker/src/**` for
kind `handler`, for kind `default` (`?? []`, `|| []`, `?? {}`, `|| {}`, ternaries to them)
and a kind `env` rule for the Worker: `env.X ?? …`, `env.X || …` and a ternary on `env.X`.
The Python guard's scope already holds `backend/src/**`. Each unit lists its flagged sites
in the allowed-fallbacks list and reports its counts; the coordinator sets `PINNED`.

## 13. Named now, fixed later

- Phase 3: fixed in section 16. `/info` and the failure check are passed-through paths
  there; the publish body gains no `/info` field.
- Phase 4: Worker `statbotics-watcher`, container `statbotics-pipeline`, the image
  workflow `.github/workflows/pipeline-image.yml`, R2 prefixes for the pipeline's state in
  `statbotics-private` (`pipeline/…`), the scratch place (`scratch/…`).
- Phase 5: the purge token's environment variable `PURGE_TOKEN`, the first-seen record.

## 14. File ownership (phase 1)

| Unit | Owns |
|---|---|
| step 0, then the coordinator | `backend/src/row_store/__init__.py`, `schema.py`, `schema.json`; `backend/tests/test_row_store_schema.py`; `backend/tests/data/row_store_protocol.json`; `backend/tests/fake_row_store.py`, `backend/tests/test_row_store_protocol.py`; `backend/src/settings.py` and `backend/tests/test_settings.py` (the row store's settings); `backend/tests/data/api_fixture/parquet/`, `requests_real.txt`, `backend/scripts/make_api_fixture.py`; `frontend/tests/fallbacks.test.mjs`, `backend/tests/test_documents.py` and the root CLAUDE.md's "Fallbacks" (the guard's new scope); `api-worker/test/step0/`, `api-worker/test/env.d.ts`, `api-worker/src/types.ts`, `api-worker/test/calibration.json`; at the join, `backend/tests/test_api_fixture_rows.py`, `rows.jsonl`, `row_store_board_vectors.json` made by their scripts. Step 0 also writes the first versions of every other file of section 2 (the skeleton) and the roll's lines of the `Makefile` and `ship.env` with `test_ship_target.py`'s matching cases, which then belong to the units below |
| W1 | `api-worker/src/` except `site/`, `lines/`, `compare/`, `limits/`, `copy/`; `api-worker/test/w1/` |
| W2 | `api-worker/src/site/`, `api-worker/test/w2/`, `backend/src/row_store/boards.py`, `backend/scripts/make_board_vectors.py`, `backend/tests/test_row_store_boards.py` |
| W3 | `api-worker/src/lines/`, `api-worker/test/w3/`, `docs/superpowers/rig/deploy/sentry_setup.py`, `test_sentry_setup.py` |
| P1 | `backend/src/row_store/` except `__init__.py`, `schema.py`, `schema.json`, `boards.py`, `replay.py`; `backend/scripts/make_fixture_rows.py`; `backend/src/data/main.py`; `backend/src/failures/__init__.py`, `figures.py`, `sources.json`; `backend/tests/test_row_store_*.py` except the schema, protocol, boards and replay tests; `backend/CLAUDE.md` |
| P2 (starts when P1 and W2 have merged) | `backend/src/row_store/replay.py`, `backend/tests/test_row_store_replay.py` |
| C1 | `api-worker/src/compare/`, `api-worker/scripts/compare-live.ts`, `api-worker/test/c1/`, `backend/scripts/make_edge_requests.py`, `backend/tests/data/api_fixture/requests_edge.txt`, `answers.jsonl`, `backend/tests/test_api_answers_recorded.py`, the fix of the `/v3/year` 5xx (`backend/src/api/year.py`, `backend/src/db_duckdb/main.py`) |
| D1 | `api-worker/wrangler.toml`, `package.json`, `yarn.lock`, `tsconfig.json`, `vitest.config.ts` (after step 0); `docs/superpowers/rig/deploy/Makefile`, `ship.env`, `deploy.sh`, `DEPLOY.md`, `row_store_token.py`, `api_worker_check.py`, `edge_copy_check.py` and their tests; `test_ship_target.py` (its one owner after step 0); `test_rig_documents.py`; the root CLAUDE.md outside "Fallbacks" |
| everyone | their own files' entries of `backend/tests/data/allowed_fallbacks.json` |

With the settings, the roll's lines and the guard written at step 0, each unit's suites
pass in its own worktree: D1's deploy suite does not wait on P1, and W1, W2, W3 and C1
classify their sites under a guard that flags them.

A unit that needs a package not pinned at step 0 says so in its report; the coordinator adds
it.

## 15. Step 0

The coordinator, on the build branch, test first where there is behaviour. Step 0 deploys
nothing and changes nothing at Cloudflare or Google; its one outside call reads the
production tables and request logs.

1. `schema.py` and `schema.json` (section 3) and `test_row_store_schema.py` ("schema.json
   is schema.py's output"; "every table has at most 100 columns"; "every index is on
   columns that never change after a row's insert").
2. The contract vectors (section 5): open, rows, commit, a second commit, a batch sent
   twice, a delete of an absent key, a `409`, a `401`, a `400`, `check` and `keys` after
   each, a boolean column, a `year` row with `cols`; publish numbers relative to the first
   answer.
3. `fake_row_store.py` with its `SEEN` (none yet) and `BELIEVED` lists, and
   `test_row_store_protocol.py` ("the fake gives every contract vector's status and
   answer").
4. The Python skeleton: `backend/src/row_store/` with every signature of sections 4, 6 and
   7.5, each body raising `NotImplementedError("not built")`.
5. The settings: `backend/src/settings.py` gains the names, `SET_BY_ROLL_SECRETS`,
   `switch` and `BadSetting` of section 1, with `test_settings.py` cases ("the row store's
   settings are required for the service and the jobs"; "`--list service` leaves out
   `SET_BY_ROLL` and `SET_BY_ROLL_SECRETS`"; "`--list roll-secrets` prints
   `ROW_STORE_TOKEN`"; "`ROW_STORE_SEND` other than 0 or 1 is refused naming it"); the
   `Makefile`'s roll and job settings and `ship.env`'s lines with `test_ship_target.py`'s
   matching cases ("the roll's `--update-secrets` names equal `--list roll-secrets`"), so
   the deploy suite passes with them.
6. The guard: `fallbacks.test.mjs` gains `api-worker/src/**` and the Worker `env` rule
   (section 12.3), with one sample test per new rule; `test_documents.py` and the root
   CLAUDE.md's "Fallbacks" name the new globs.
7. The API fixture: reads the production pipeline tables and the server's request logs
   (read-only) and writes the Parquet and `requests_real.txt` (section 9.1) with
   `make_api_fixture.py`, checking that no request line holds anything but a route and its
   parameters.
8. `api-worker/`: `package.json` with exact versions of `wrangler`,
   `@cloudflare/vitest-plugin`, `vitest`, `vite`, `typescript`, `@cloudflare/workers-types`,
   `@sentry/cloudflare` and `tsx`; `src/types.ts` (the shapes the modules share, changed
   only by the coordinator); `yarn.lock`; `tsconfig.json`; `vitest.config.ts`
   (outbound `fetch` refused); `wrangler.toml` (section 7.4); `src/schema.ts` (DDL from
   `schema.json`); the other files of section 2 with their exported signatures, each body
   throwing `new Error("not built")`; `test/step0/` ("a `fetch` to an outside address
   fails"; "the DDL makes the six tables and `meta` from `schema.json`");
   `test/calibration.json` with every value `believed`.
9. Commits; every unit starts from that commit.

## Settled at the phase 1 join

Where a unit's report found this page unworkable or silent, Thu 2026-12-17. The code and
the sections above now agree with each line.

- **`/v3/` and the entity roots** (7.1): built to the server, which answers `/v3/` with
  `{"name":"Year V3 Router"}` and each of the six entity roots with its `404`.
- **`GET /meta`** (5): the seven values of section 3 before `pending`; `opened` and
  `pending` are kept in the table and not returned (the contract vectors check seven).
- **The row store's methods** (7.2): `publishBegin`, `publishRows`, `publishCommit`,
  `check` and `keys` return a refusal (`{refused, detail}`) instead of throwing, and the
  Worker turns it into the protocol's 4xx; so a refusal is not an exception in the
  Worker's log. The pipeline sees the 4xx as `RowStoreRefused` and records
  `row-store-failed` (`test_row_store_publish.py` "a send refused after two of five
  batches records `row-store-failed` …").
- **`ReadRequest`** (7.2): `params` is `{path, query}` for a route; the publish probe and
  the idle probe read through two named probe routes (`PROBE_LOOKUP`, `PROBE_PAGE` in
  `queries.ts`), so neither reads `meta` first. The very first publish probe after a
  row store is made reports `probe_failed: both` (no `probe_year` committed yet).
- **The cache** (7.3): an answer of status 400 or 422 is stored as a 200 carrying its
  own status in the header `x-statbotics-cached-status`, since a cache following HTTP's
  rules stores neither, and is answered with its own status.
- **The row store not reached for the publish number** (7.3): the number held is used
  past its 5 seconds only while the row store cannot be reached, each failed read being
  a Sentry error through `lines.error`; a request the cache holds is answered and any
  other is a 500. This is the design's own rule
  ([the design](../specs/2026-12-16-server-on-cloudflare-design.md#the-api-worker-and-the-row-store):
  "When the row store cannot be reached, a request the cache holds is still answered and
  any other request fails with a 5xx, which is a Sentry issue"), tested in
  `cache.test.ts`. The site carries the failure on one branch only (it throws when no
  number is held), so neither guard flags it and it has no entry on the allowed-fallbacks
  list; `cache.ts` cites the design at the site.
- **The Worker's settings in `lines`** (8): `lines` reads `SENTRY_DSN`, `RELEASE_COMMIT`
  and `ROW_STORE_TOKEN` (to filter it out of events) through `import { env } from
  "cloudflare:workers"`. With `SENTRY_DSN` empty it sends nothing, which only the suite
  uses: `make ship` refuses to start when `SENTRY_DSN_SERVER` is empty, before the API
  Worker is deployed (`test_ship_target.py` "an empty server DSN stops the ship before
  the API Worker is deployed"), and the deploy always passes it as `--var SENTRY_DSN`.
- **`lines.flush(ctx)`** (8): the fetch handler calls it after every request's line, the
  error path included, and the scheduled handler after its idle-probe line.
- **The page exceptions** (7.5): their success path runs through `read` →
  `queries.ts` `site` → `answerUpcoming` / `answerNoteworthy`; the suite's answer
  comparison asks every recorded request of both families through the Worker's `fetch`.
  Among upcoming matches of equal sort value the server's order is DuckDB's: the Worker
  orders them by season, then `ord`, and they compare equal under ties.
- **Equal under ties** (9.4): a run of tied rows cut at the start of an offset page, as at
  its end, may hold other rows of the run's value.
- **The API fixture** (9.1): 2027 holds two events and their tables, so the server
  answers no request of the sets with a 500 (it answered 193 with `TableMissing` when
  2027 held its teams alone); `make_api_fixture.py --tables-only` remakes the Parquet
  and keeps `requests_real.txt`; the answers were recorded again over it. The rows and
  the answers are kept as `rows.jsonl.gz.base64` and `answers.jsonl.gz.base64`; the
  logical files are the decompressed text. `make_fixture_rows.py` and
  `make_board_vectors.py` decide the trailing window by the code's rule at their own
  clocks, so they make the same bytes on any day; `test_api_fixture_rows.py` holds both
  files to their scripts.
- **The board vectors** (7.5): made by `rows.build_rows` through `rows.with_boards`, each
  body `answer.answer_json`, so the vectors' rows are the publish step's rows.
- **The publish step's additions** (6.2, 6.3), additive to the shapes: `SendResult.publish`
  and `.stopped_at`, the client's budget methods, `publish_rows(..., only=)` (the teams
  table alone for `refresh_teams`), `RowStoreRefused.result` and `.table`;
  `probe_year` is the current season minus one; `TRIES` is 3. A row holding a NaN or
  infinite float raises `ValueError` and fails the run (none in the fixture or the
  tables seen).
- **Failure kinds and sources** (1): the run lines' phrases for `row-store-failed` and
  `row-store-differs`; the two sources in `test_failures.py`; the three kinds in the
  kinds table of
  [the no-fallbacks details](../specs/2026-12-11-no-fallbacks-design-details.md#kinds);
  each job source's run limit is its own Cloud Run task timeout (`run_lines.JOB_LIMIT_S`):
  `job-row-store-fill` 3,600 s as the reprocess job, `job-replay` 21,600 s.
- **The roll** (1, 11): `ROW_STORE_BATCH_ROWS` and `ROW_STORE_PAUSE_S` are in
  `ROLL_TUNABLES`, so every roll sets them from `ship.env` (the plan's decision 19).
- **The token's step** (11): the secret's creation, rotation and grant are the step
  `deploy.sh row-store-secret`, which `row_store_token.py` runs (a rig `.py` may not name
  `iam-policy`).
- **The rig's command lines** (11): `api_worker_check.py` takes `--api-host` besides the
  three named; `make replay-match-day DAY=list` takes `SEASON`; `make row-store-fill`
  opens its pause window as `row-store-fill`; `sentry_setup.py row-store-timing --hours
  --store` and `idle-probes --days`; `compare-live.ts --a --b --requests <file>…
  [--headers]`.
- **The suite's time bound** (12): `vitest.config.ts` sets `testTimeout` to 120 s, a bound
  for a hung test only, so no test passes or fails by its time on a loaded machine.

## Settled at the phase 2 join

Where a unit's report found this page unworkable or silent, or left wiring to the join,
Thu 2026-12-17. The code and the sections above now agree with each line.

- **The copy's headers** (10): `x-statbotics-server-sha256` is 64 lowercase hex characters,
  written so by both proxies and read only so by the API Worker (another form fails the
  copy's comparison, naming the header); `x-statbotics-server-ms` is a whole number of
  milliseconds from the proxy's call to the server's headers. The API Worker reads it on no
  line yet.
- **The proxy's hash** (10): the proxy does not read a clone of the answer. It passes the
  server's answer to the client chunk by chunk, each chunk to the client first and to the
  hash after, and reads the server no faster than the client reads (`passedThrough` in both
  scripts), so a proxy holds no answer whole, whatever its size, its client's speed or the
  number of bulk pages at once (`proxy.test.ts`: "33 bulk pages copied at once …", "a
  copied answer reaches the client chunk by chunk …"), and an answer with `Content-Length`
  keeps it through a `FixedLengthStream` (`test-http/proxy_headers.test.mjs`, over HTTP,
  every kind of answer equal with copying on and off). The copy is sent once the client
  has read the whole answer; a client that stops reading first leaves no copy and nothing
  reported; a hash that fails leaves the client's answer whole and is an exception of
  `waitUntil`. With `COPY_REQUESTS` 0 the proxy returns the server's answer object itself.
  (Settled again after [the phase 2 review](2026-12-17-server-on-cloudflare-phase-2-review.md),
  findings 2, 3 and 13.)
- **`Env`** (1, 7.4): gains `CLIENT_QUEUE`, `LIMITS_ACT`, `SERVER_ORIGIN` and the secret
  `COPY_TOKEN` (absent until `make copy-token`: a copy is then refused 401). `copy/`'s
  `CopyEnv` and `limits/`'s `LimitsEnv` are parts of it. `index.ts` exports `ClientQueue`.
- **The request path** (7.1, 8.4, 10): a path under `/_row-store/` passes neither observer.
  Every other request passes the limits, then the copy comparison
  (`copy.answerWithCopy`), then its route. With `LIMITS_ACT` 0 the request is admitted to its
  client's queue beside its answer, never before it, and leaves once the answer is made, so
  no answer waits on the queue; with 1 it waits its turn or is answered 429. A route's own
  failure is the server's 500 and `lines.error`, inside the comparison's `answer`.
- **The observers' boundary** (8; the design's
  [phase 2](../specs/2026-12-16-server-on-cloudflare-design.md#phase-2-real-requests-compared):
  "a fault in it must not reach the client's answer"): one function, `observed` in
  `index.ts`, `kept` on the allowed-fallbacks list. A failure inside the limits or the copy
  comparison (before the answer, or in its `waitUntil`) leaves the answer as it would be
  without them and calls `lines.observeFailed(err, {path, what})`, `what` being `copy` or
  `limits`: one Sentry error per observer and cause a UTC day per isolate (fingerprint
  `["api-worker-observer", what, type, function]`, title "The copy comparison failed, the
  answer unchanged" or "The limits failed, the answer unchanged") and `observe_failed`, the
  isolate's count, on every later `summary` line. The comparison's own `copy_failed` count
  stays as section 8.5 says. Tested in `test/join/observers.test.ts`.
- **The lines module** (8): gains `copyLine(message, attributes)` (Q2's sink, with
  `flush`), `clientLimits(message, attributes)` (written by a `ClientQueue` through
  `limits/sink.ts`, then flushed in the object's own `waitUntil`) and `observeFailed`;
  `flush` takes anything with `waitUntil`. `RequestFacts` gains `queueMs`, what the queue
  held the request (null when it did not wait on it), written as `queue_ms` on the `slow`
  line. Every line has the copy token filtered out, as the row store's token.
- **`copy-difference`** (8.5): carries `family` too, by which `make copy-differences`
  groups.
- **The readers' command lines** (11): `sentry_setup.py limits-table --hours N` and
  `copy-differences --hours N`, each `HOURS` defaulting to 24 in the `Makefile`.
- **The sort values** (7.1, 9.3, 9.4): the read `GET /_compare/sort-values`, the `whole`
  argument and rule (c), from the live differences
  ([the live differences document](2026-12-17-server-on-cloudflare-live-differences.md)).
  The read is public at the test address: one statement of at most 100 primary-key lookups
  in `main`, the metric checked against the table's columns and the keys bound as
  parameters, never cached, and it passes the limits as any request. It gives a row's sort
  column, which a list's order already reveals and some answers do not show (a year's
  `foul_mean` before 2016, a match's `red_foul`), all of it the public data the API is built
  from; it names nothing of a request, a setting or a secret.
- **The legacy proxy's upload** (11): `deploy.sh upload-proxies` uploads the legacy
  account's script (`put_legacy_proxy_script`, from `proxy/legacy.js`) with
  `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, then the primary's with the
  `POPCORNPENGUINS_CLOUDFLARE_*` pair and its log export; `deploy.sh proxy-legacy` uploads the
  legacy script alone. Every step that uploads a proxy requires `COPY_REQUESTS` to be `0` or
  `1`.
- **ship.env for the first ship of phase 2** (the plan's phase 2, coordinator step 1):
  `ROW_STORE_SEND=1` (phase 1's sending goes live with it), `COPY_REQUESTS=0`, `LIMITS_ACT=0`.
  The copying is switched on by a later ship that changes only `COPY_REQUESTS`, after phase
  1 is verified in production and the copy token is seen to survive the proxies' upload.

Settled after [the phase 2 review](2026-12-17-server-on-cloudflare-phase-2-review.md), the
same day (its "Disposition" names each finding's fix):

- **One compatibility date** (7.4, 10, 11): `api-worker/wrangler.toml`'s
  `compatibility_date`, read by `compatibility_date.py`, is the date every Worker the rig
  uploads names: the API Worker's and the site's `wrangler deploy --compatibility-date`, and
  each proxy's multipart upload (metadata above, with `keep_bindings`). The proxies' tests
  run at it. `frontend/wrangler.toml` holds no date of its own.
- **The client id** (8.4): keyed, as above; `clientId(ip, user_agent, secret)` takes the
  Worker's `ROW_STORE_TOKEN`, and `LimitsEnv` gains it. A missing one fails the limits
  (an observer's failure, section "Settled at the phase 2 join").
- **The queue object** (8.4): with `LIMITS_ACT` 0 it sets no timer and holds no call open;
  what would have waited past 30 s is found at its next call (an `enter`, a `leave` or its
  alarm). Its minute is counted in the object; tickets are random; a ticket older than
  10 minutes is dropped and counted.
- **The copy comparison** (8.5): sort values from the row store (`sortValuesOf` in
  `sort_values.ts`, 100 keys a read), `order_undefined`, and the ceiling (`not_compared`).
- **The legacy proxy's log export** (10, 11): `proxy_logs.py --account legacy`, after the
  legacy upload, with the legacy account's variables.
- **The sweep's payment** (6.4): one budgeted read first; the first failed payment ends it.
  The ledger holds every planned row when the last-sent record cannot be written.
- **Tests make no outside call**: Miniflare fetched Cloudflare's `cf.json` when the local
  runtime started, since `NODE_ENV` is `development` in an agent container and Miniflare
  fetches unless it is `test`. `vitest.config.ts` sets Miniflare's switch
  `CLOUDFLARE_CF_FETCH_ENABLED=false` for its process (the plugin does not take the `cf`
  option), and `test-http/` builds its runtime with `cf: false`; with the cached file
  removed, neither suite fetches it again.

## 16. Phase 3

Fixed Thu 2026-12-17 for [the plan](2026-12-17-server-on-cloudflare-plan.md)'s phase 3.
Where this section and an earlier one differ, this section holds from phase 3's step 0 on.

### 16.1 Terms

- **The API addresses**: `api-statbotics.popcornpenguins.com` (**the primary API
  address**, primary account) and `api-statbotics.iterativerefinement.com` (**the legacy API
  address**, the second account).
- **The server's own address**: the Cloud Run service's `run.app` address, read from the
  service (`status.url`) wherever it is needed; never written into a file.
- **The routing switch**: `API_ADDRESSES_SERVED_BY` in `ship.env`.
- **The preparatory ship** and **the cutover ship**: the first ship of phase 3's code with
  the routing switch at `statbotics-proxy`, and the ship whose only change sets it to
  `statbotics-api-worker`.
- **A forwarded request**: a request the legacy proxy sends on to the primary API address
  while the routing switch is `statbotics-api-worker` (16.4).
- **A test-forwarded request**: a request to the legacy API address carrying the
  forward-test headers (16.4), which the legacy proxy forwards whatever the routing switch.
- **The route-test address**: `api-route-test-statbotics.popcornpenguins.com`, a rig-only
  address of the primary zone with a placeholder record and its own Worker route, on which
  `make route-flip-check` changes the route's Worker under requests.
- **A passed-through path**: `/info` or `/v3/data/failures`, which the API Worker answers
  with the server's answer from the server's own address (16.5).

### 16.2 The routing switch

`API_ADDRESSES_SERVED_BY` takes exactly `statbotics-proxy` or `statbotics-api-worker`; `make
ship` refuses any other value before anything is built, naming it.

| | `statbotics-proxy` (phases 1 and 2; the way back) | `statbotics-api-worker` (from the cutover ship) |
|---|---|---|
| The primary zone's route `api-statbotics.popcornpenguins.com/*` | names `statbotics-proxy` | names `statbotics-api-worker` |
| The legacy proxy (`proxy/legacy.js`, `SERVED_BY` filled by `deploy.sh`) | proxies to the server's own address and copies when `COPY_REQUESTS` is `1` (section 10) | forwards every request to the primary API address (16.4) and copies nothing |
| The primary proxy | serves the primary API address | uploaded as before, reached by no route |
| `api-worker-check` | the primary route names the proxy; the primary API address's `/v3/` carries no `x-statbotics-release` | the primary route names the API Worker; `/v3/` at both API addresses carries `x-statbotics-release: <commit>` within the bound |

**The ship step `api-routes`** (`deploy.sh api-routes`), in the first part after `roll` and
before `upload-files`: with the primary account's variables, reads the primary zone's
Worker routes (`GET /zones/{zone}/workers/routes`), finds the one whose pattern is
`api-statbotics.popcornpenguins.com/*` (none is a failure naming it), and when it names
another script writes `{"pattern": …, "script": <the switch>}` to it (`PUT
/zones/{zone}/workers/routes/{id}`). It prints `api-routes: api-statbotics.popcornpenguins.com/* names
<script> (changed|unchanged)`. Every answer of Cloudflare's interface is checked as the
other `deploy.sh` steps check theirs. The roll comes first so that `BACKEND_URL` is the
server's own address before any route changes.

**The ship step `proxy-secrets`** (`python3 -u deploy/proxy_secrets.py`), in the first part
after `proxy-permissions`, before anything is built or uploaded: reads the bindings of
`statbotics-api-worker` and of `statbotics-proxy` in the primary account (the primary
account's variables) and of `statbotics-proxy` in the legacy account (the unprefixed
variables), and fails, naming the Worker, when one holds no secret `COPY_TOKEN`. It writes
nothing and prints `proxy-secrets: COPY_TOKEN in statbotics-api-worker, statbotics-proxy,
legacy statbotics-proxy`.

**The ship step `legacy-forward-check`** (`python3 -u deploy/legacy_forward_check.py`),
in the first part directly after `upload-proxies` and before the roll (settled after the
phase 3 review): 16.4's check, so a ship whose forward fails stops before the server or the
pages change. `make legacy-forward-check` runs it alone.

**The window.** The legacy proxy takes the routing switch at `upload-proxies`, the primary
route at `api-routes`; in between (minutes; longer if a ship fails between the two) a
forwarded request is answered by the server through the primary proxy, which drops every
`x-statbotics-*` header before asking the server and copies no request carrying the copy
token.

### 16.3 The API Worker by address

`types.ts`: `type Address = "primary" | "legacy" | "test"` and `type Size = "ordinary" |
"bulk"`. `Env` gains `TEST_ADDRESS` (a `[vars]` value set by `make ship` with `--var`) and
loses `PUBLISH_PROBE` and `IDLE_PROBE`. `api-worker/src/request_class.ts` (step 0, then R1):

```ts
export function carriesCopyToken(request: Request, env: Pick<Env, "COPY_TOKEN">): Promise<boolean>;
export function requestClass(request: Request, env: Env, trusted: boolean): { address: Address; size: Size; synthetic: boolean };
export const LEGACY_API_HOST: string;          // "api-statbotics.iterativerefinement.com"
export const SYNTHETIC_AGENT_PREFIX: string;   // "statbotics-synthetic-test/"
```

`trusted` is `carriesCopyToken`'s answer (the copy token compared in constant time); only a
trusted request's `x-statbotics-*` headers are read (built at step 0, Thu 2026-12-17, with
`api-worker/test/step0/request_class.test.ts`). `address` is `test` when the request's host
is `env.TEST_ADDRESS` and it is not trusted, `legacy` for a trusted request with no `x-statbotics-server-status` (a forwarded request or
a test-forwarded one) or a copy whose `x-statbotics-address` is the legacy API address, else
`primary` (a copy from the primary proxy included); `size` is `bulk` for a list request with `limit=1000`; `synthetic` is true
when the client's user agent (the request's own, or a copy's or forwarded request's
`x-statbotics-client-ua`) starts `statbotics-synthetic-test/`. The table below names an
API address where `address` is `primary` or `legacy`.

| Path | At an API address | At the test address |
|---|---|---|
| Public `/v3` routes, `/v3/`, the entity roots, the two page exceptions | section 7.1 | the same |
| `/` | `200 {"Hello":"World"}` (the server's bytes) | the same |
| `/docs`, `/redoc`, `/docs/oauth2-redirect`, `/openapi.json` | the copies (16.6) | the same |
| `/info`, `/v3/data/failures` | passed through (16.5) | the same |
| `/_row-store/…`, `/_compare/sort-values` | `404 {"detail":"Not Found"}`, nothing read | sections 5 and 7.1 |
| `/v3/data/*` otherwise, `/v3/site/update_curr_year`, any other path | `404 {"detail":"Not Found"}` | the same |

**Headers** (replacing section 7.1's header rule): an answer carries the headers a client
receives today from the server for the same request at the API addresses, and
`x-statbotics-release: <RELEASE_COMMIT>`. The server's app in-process is the source for the
headers its own middleware and routing give; for those Google's front end or Cloudflare adds
or removes on the way to the client the source is a recorded real answer
(`api-worker/test/r1/public_answers.json`, recorded Sun 2026-12-20 through both API
addresses with its provenance, held by `api-worker/test/r1/public_answers.test.ts`). So the CORS
headers are those of `CORSMiddleware(allow_origins=["*"], allow_credentials=True,
allow_methods=["*"], allow_headers=["*"])` for the request's `Origin` and method, none when it
has no `Origin` (`backend/tests/data/cors_vectors.json`, made by
`backend/scripts/make_cors_vectors.py` with the app's test client); an answer from the cache
carries no `age`, `last-modified` or `accept-ranges`; `Range`, `If-None-Match` and
`If-Modified-Since` are ignored (200, the whole body). The three `x-row-store-*` headers
are added at the test address only. A slash redirect (307) names the address the client
asked, with `https`: the API Worker's own host, or for a forwarded request the
`x-statbotics-address` it carries. As a client receives the server's, it carries
`content-type: text/html` and no `content-length`, with an empty body of no stated length
(chunked over HTTP/1.1) and to a `HEAD` no body; Google's front end gives it these (the app
in-process gives no content type and a length of 0). A `HEAD` answered 404 or 405 carries the
server's `content-type` and `content-length`. `cf-cache-status` is left as Cloudflare sets it.

**Routing as a client sees it.** A run of leading slashes is one before routing (`//v3/years`
and `///v3/years` are `/v3/years`, `//` is `/`, `//info` is passed through as `/info`);
slashes elsewhere stay (`/v3//years` and `/v3/year//2024` are 404), and so does a slash
written `%2F`. A path ending in slashes that is no route is a 307 to the path with every last
slash removed when that is one (Starlette's `rstrip("/")`: `/v3/years//` and `///v3/years//`
are a 307 to `/v3/years`, `/v3//` is 404); any other path that is no route, a 307 to it with
one slash added when that is one.

**The browser cache header.** While the server answers, Cloudflare's cache takes from it by
default a path whose last segment ends in one of Cloudflare's default cached extensions (any
case; `ico`, `js`, `png`, `css`, `jpg` among them, `txt` and `json` not) and `/robots.txt`,
answered to a `GET` or `HEAD` with 200, 206, 301, 302, 303, 404 or 410, and such an answer,
having no cache header of its own, reaches the client with the zone's Browser Cache TTL as
`cache-control: max-age=14400` (both API zones' `browser_cache_ttl`, read Sun 2026-12-20).
No other answer carries it (the JSON routes, a 422 at an `.ico` path, a `POST`), and
Cloudflare adds it to no answer a Worker makes itself (none at the test address carries
it). So the API Worker adds `cache-control: max-age=14400` to exactly those answers
(`routes.ts`, `browserCached`); a change of either zone's Browser Cache TTL is a change of
`BROWSER_CACHE_TTL_S`. `/robots.txt` is answered at every address by Cloudflare's managed
robots.txt (200 and its own bytes over the origin's or the Worker's 404, the Worker's
headers kept).
The route table is held to the server's: `backend/tests/data/api_routes.json` (every route
of the server's app with its path and query parameters, made by
`backend/scripts/make_api_routes.py`) is compared with `ROUTES` by
`api-worker/test/r1/route_table.test.ts`. (As built the server's redirect at the API addresses
names `http://` and the server's own address; the synthetic test lists it as a server
defect.)

### 16.4 Forwarded requests

**The legacy proxy's side.** `proxy/legacy.js` gains `const SERVED_BY = "__SERVED_BY__"` and
`const FORWARD_TO = "https://__API_DOMAIN__"`, filled by `deploy.sh` from the routing switch
and `API_DOMAIN`. With `SERVED_BY` `statbotics-api-worker`, a request to the legacy API
address (any method) is sent to `FORWARD_TO` + its path and query with its method, body
and headers, `host` and every `x-statbotics-*` header the client sent left out, and these
added: `x-statbotics-copy-token` (`COPY_TOKEN`), `x-statbotics-client-ip`
(`CF-Connecting-IP`), `x-statbotics-client-ua` (the request's `user-agent`, empty when it
has none), `x-statbotics-address` (the legacy API address). `redirect: "manual"`; the
answer is returned as it comes. With no `COPY_TOKEN` it answers `500 {"detail":"the legacy
proxy holds no COPY_TOKEN"}` and forwards nothing. The legacy site's redirect is the same
under both values.

**The test forward**, under either value of the routing switch: a request carrying
`x-statbotics-forward-test: <COPY_TOKEN>` (compared in constant time) and
`x-statbotics-forward-target: primary` or `test` is forwarded as above to the primary API
address or to the test address, both headers left out of what is sent. One with a wrong
token, or no target, is answered as any request. Before the cutover this is the only path
by which the forward runs.

**The check** (`legacy_forward_check.py`, the copy token read from Google's secret store
into its process, user agent `statbotics-legacy-forward-check/1`): with the routing switch
at `statbotics-proxy`, one test-forwarded `GET /v3/` aimed at `primary` (its answer must be
the primary API address's own, so the primary zone's route ran for a request from the
legacy account), then aimed at `test` a small answer (`/v3/team/254`), a bulk page
(`/v3/matches?year=2026&limit=1000`), a 404, a 422, a `HEAD` and a preflight with an
`Origin`, each compared with the test address asked directly (status, body, and headers but
the synthetic test's allowed list); with `statbotics-api-worker`, the same set as plain
requests to the legacy API address, compared with the primary API address. It then reads
back, from the `client-limits` lines, that the API Worker counted its own user agent and
not the proxy's. It prints one line per request and `legacy-forward-check: ok` or fails.

**The primary proxy** drops every `x-statbotics-*` header of a request before asking the
server, and copies no request that carries `x-statbotics-copy-token`.

**The API Worker's side.** A request with a valid `x-statbotics-copy-token` and no
`x-statbotics-server-*` header is a forwarded request: its client is taken from
`x-statbotics-client-ip` and `x-statbotics-client-ua` into the limits (section 8.4), its
lines count it under the address `legacy`, and it is answered as any request, never
compared. With the `x-statbotics-server-*` headers it is a copy (section 10). An invalid
token is `401`, as for a copy. A request with no token is identified by its own address.

### 16.5 Passed-through paths

`api-worker/src/server_paths.ts`:

```ts
export const SERVER_PATHS: ReadonlySet<string>;  // "/info", "/v3/data/failures"
export function passThrough(request: Request, env: Env): Promise<Response>;
```

A `GET` is sent to `env.SERVER_ORIGIN` + the path and the query as received, with only
`user-agent` (the client's) and `accept: application/json`, and a time-out of
`SERVER_PATH_TIMEOUT_MS` (30,000, a constant the tests replace). The answer is the server's
status, `content-type` and bytes, never cached, passing the limits as any request. Another
method is the server's `405`. No answer within the time-out, or an answer that is no HTTP,
is `500 {"detail":"Internal Server Error"}` and one `lines.error`. A copy (section 10) of a
passed-through path is answered and not compared: its body moves with every run. A copy
whose `x-statbotics-client-ua` starts `statbotics-synthetic-test/` is answered and compared
but writes no `copy-difference` line (the synthetic test classifies its own lines). In
phase 4 both paths leave the server; this section is then replaced.

### 16.6 The documentation copies

`api-worker/src/docs/copies.ts`, written by `backend/scripts/make_api_docs.py` from the
server's app (its test client) and checked in: for each of `/openapi.json`, `/docs`,
`/redoc`, `/docs/oauth2-redirect`, the bytes and the content type the app answers.
`api-worker/src/docs/index.ts`:

```ts
export function docsAnswer(pathname: string, method: string): Response | null;  // null: not a docs path
```

A `GET` answers the copy with status 200; another method the server's `405`. The pages load
Swagger UI and ReDoc from the address FastAPI's pages name, as the server's do.
`backend/tests/test_api_docs_copy.py` holds the copies to the script's output.

### 16.7 Lines and the cutover report

- **`RequestFacts`** (`lines/index.ts`, fixed at step 0) gains `address: Address`,
  `size: Size` and `synthetic: boolean`, set by `index.ts` from `requestClass` (16.3); L1
  builds against them and R1 fills them.
- **Summary lines** (section 8.1) are per family, `size`, `address` and `synthetic`.
  `slow` lines carry the three too. A passed-through path is the family `server_path`.
- **`refused` lines**: a request answered 400, 404 or 422 writes one `refused` line per
  route family, status and sorted set of query keys a UTC day per isolate, at most 500 a
  day: `family`, `status`, `keys`, `path` (cut to `PATH_BYTES`), `address`.
- **`make cutover-report AT=<ISO> [BEFORE_HOURS=72] [AFTER_HOURS=24] [MIN_REQUESTS=100]
  [MIN_SAMPLE=100]`** runs `sentry_setup.py cutover-report --at … --before-hours …
  --after-hours … --min-requests … --min-sample …`. It prints three blocks per family and
  size: the server's lines over the hours before `AT`, the API Worker's lines from copies
  over the same hours, and the API Worker's lines from the API addresses after `AT`, each
  with requests, p50, p90, p99, max, 4xx share, 5xx share and cache hits, and a verdict
  line: `too few` below `MIN_SAMPLE` requests, else `within 2 s` / `within 5 s` or `over` by
  its 99th percentile, and the 4xx and 5xx shares against the server's; the family
  `server_path` in its own row, outside those verdicts; the hours of synthetic runs inside
  the server's block named; then each user agent of the `client-limits` lines with at least
  `MIN_REQUESTS` a day before `AT`, its requests a day after, and `fell to none` where it
  did; then the `refused` lines after `AT` whose family, status and keys no `refused` line
  of the bake holds. Lines with `synthetic` are left out of the latency blocks only.
- **`make quiet-hours [DAYS=7]`** runs `sentry_setup.py quiet-hours --days …
  --window $(SYNTHETIC_WINDOW)`: the server's public requests per Pacific hour from its
  summary lines, the quietest window as long as `SYNTHETIC_WINDOW` (`quiet-hours: the
  quietest 6 hours: HH:00 to HH:00 PT`), the window's public requests an hour beside the
  most the run asks, then whether `SYNTHETIC_WINDOW` holds (`quiet-hours:
  the window … holds` or `is the quietest; it holds`, exit 0; `does not hold` or `cannot be
  judged`, exit 1), by the rule of the synthetic test document's "Hours".

### 16.8 The publish step from phase 3

- The send stays as phases 1 and 2 have it (section 6.3): after the snapshot, within
  `ROW_STORE_SEND_BUDGET_S`, its one outer catch recording `row-store-failed` and raising
  nothing, what is not sent owed on the ledger (section 6.4), `row-store-behind` when the
  budget stops it. Its `kept` entry on the allowed-fallbacks list stays, its deciding
  section now the plan's Differences item 11.
- **The tick pays live debts**: `send.pay_owed(store="main", live_only=True)` pays the
  ledger's entries of the current season, of the trailing season while its window is open,
  and of `teams`, oldest first, within one `ROW_STORE_SEND_BUDGET_S` whose clock starts
  before the first read, stopping at the first payment that fails (as the sweep's payment
  does). **What it reads**, per entry, from the pipeline tables (Parquet through
  `db_duckdb`): a season's five tables (year, events, team_years, team_events, matches),
  built into its objects (`rows.objs_from_tables`), or the newest season's teams table. The
  read is on the budget's clock and cannot be cut short once begun; its length is the run
  figure `row_store_owed_read_s` on the tick's line, and a read that spends what was left
  sends nothing (the debt keeps its age). **When**: an idle tick and a tick that scheduled
  nothing pay in their own run, after the probes; a tick that scheduled a cycle (or a
  chain) pays after it, in a tick run of its own, never ahead of the cycle that publishes
  to the pages: its last background task sends the server's own call
  `GET /v3/data/pay_owed` (trigger `tick`, the pipeline's user agent), which pays inside
  that request and answers when the payment has ended. Every payment so runs inside an open
  request, with the processor Cloud Run gives a service only then; a payment run in the
  background task itself, after the tick's answer, read for 31 minutes in the match-day
  rehearsal (Tue 2026-12-22) while it held the pipeline lock. A tick in the minute a daily job starts (each
  `M H * * *` schedule of `sources.json`, UTC) pays nothing, so the job finds the lock free;
  a tick that does not hold the lock pays nothing. A payment's own failure
  (`row-store-failed`) answers the tick 500 but leaves the hourly probe as it was.
- **Two bounds** (constants of `send.py`): `OWED_MAX_S` (93,600: 26 h) for every debt,
  and `OWED_LIVE_S` (900: three ticks) for a live entry's rows whose inputs changed,
  counted from the ledger's `changed_since` (when the entry first owed such rows). Rows owed
  only because the code that builds them changed (a release's rebuild) answer a client the
  same before and after, so they keep the long bound (ruled after the phase 3 review). A
  debt past its bound is `row-store-owed`, at every publish, tick and sweep while it stands.
- **What a client of the API sees when the row store is behind**: answers from the rows last
  sent; after a stopped or failed send they can lag the prepared files, by at most about
  15 minutes for a live season before the lag is a recorded failure (a row store that keeps
  refusing is `row-store-failed` at every publish).
- The server's own calls through `BACKEND_URL` send `User-Agent:
  statbotics-pipeline/<RELEASE_COMMIT's first 12>`.
- `ROW_STORE_SEND` no longer exists.

### 16.9 Make targets, the ship and ship.env

| Target or step | Runs | Owner |
|---|---|---|
| ship step `api-routes` | 16.2 | D3 |
| ship step `proxy-secrets` | 16.2 | D3 |
| ship step and `make legacy-forward-check` | 16.2, 16.4 | D3 |
| `make route-flip-check` | `python3 deploy/route_flip_check.py`: with the route-test address's route naming `statbotics-proxy`, 10 requests a second to it while the route is written to `statbotics-api-worker` and back; fails on any answer that is not a Worker's (a Cloudflare 5xx or 52x, or none); the route left naming the proxy | D3 |
| `make quiet-hours` | 16.7 | `Makefile` line D3, reader L1 |
| `make smoke` | adds `--server-url` with the server's own address (`SERVER_URL_READ`), which `smoke.py --run-update` asks `/v3/data/update_curr_year` at | D3 |
| `SERVER_URL_READ`, `SERVER_URL_REQUIRE` (`Makefile` macros) | the service's `status.url` read into the shell variable `server_url` by the command that needs it (as `DEPLOY_API_WORKER_CMD` reads `origin`); empty is a failure naming the service. Read at the command, never at the Makefile's parse, so no `make` run but the one that needs it calls `gcloud` | step 0 |
| the roll | runs as `bash -c` in the ship; adds `BACKEND_URL=$server_url` (`SET_BY_ROLL`); drops `ROW_STORE_SEND` | step 0 |
| `deploy-api-worker` | adds `--var TEST_ADDRESS:$(TEST_ADDRESS)`; drops `PUBLISH_PROBE` and `IDLE_PROBE` | step 0 |
| `reprocess-curr-year`, `update-curr-year`, `tba-sweep`, `refresh-teams`, `update-icons` | the same paths at the server's own address (`SERVER_URL_READ`) | D3 |
| `sentry-setup` | `--failure-check-url https://$(API_DOMAIN)/v3/data/failures` | D3 |
| `api-worker-check` | `--address https://$(TEST_ADDRESS) --commit … --served-by $(API_ADDRESSES_SERVED_BY) --api-host $(API_DOMAIN) --legacy-host $(LEGACY_API_DOMAIN)` | D3 |
| `make synthetic-test [PART=…] [RESUME=<run file>]` | `make quiet-hours`' check of `SYNTHETIC_WINDOW`, then `node --import tsx api-worker/scripts/synthetic-test.ts --server <the server's own address, SERVER_URL_READ> --public https://$(API_DOMAIN) --legacy https://$(LEGACY_API_DOMAIN) --worker https://$(TEST_ADDRESS) --catalogue api-worker/scripts/synthetic/catalogue.json --window $(SYNTHETIC_WINDOW) [--part …] [--resume …]` | `Makefile` line D3, script S1 |
| `make synthetic-catalogue` | the same script with `--make-catalogue`, reading the server's own address, read-only | `Makefile` line D3, script S1 |
| `make cutover-report` | 16.7 | `Makefile` line D3, reader L1 |
| `make outside-callers SINCE=<ISO>` | `python3 deploy/outside_callers.py --since …`: `gcloud logging read` of the service's request logs, read-only, for `/v3/data/` and `/v3/site/update_curr_year` since `SINCE`; one line per remote network (Cloudflare's addresses, Google's, other) and user agent with its count, the pipeline's, Cloud Scheduler's and the rig's user agents marked; every request from Cloudflare's addresses named an outside caller | D3 |
| removed | `row-store-timing`, `idle-probes` | step 0 |

`ship.env`: `API_ADDRESSES_SERVED_BY=statbotics-proxy` until the cutover ship;
`ROW_STORE_SEND`, `PUBLISH_PROBE` and `IDLE_PROBE` removed; `COPY_REQUESTS=1` kept, so the
switch set back restores the copying.

### 16.10 Step 0

1. The probes removed (the plan's phase 3, step 0, first item), their tests and DEPLOY.md's
   mentions with them.
2. `ROW_STORE_SEND` removed from `settings.py`, `test_settings.py`, the roll, `ship.env` and
   `send.py`'s one call, and from every test that sets it.
3. `BACKEND_URL` in `SET_BY_ROLL`; `SERVER_URL`; the roll's line; `test_settings.py` and
   `test_ship_target.py` cases.
4. `TEST_ADDRESS` as a Worker var; `types.ts`' `Address` and `Size`; `RequestFacts`'
   three fields; `request_class.ts` with its body and its test, and its call in `index.ts`
   (16.3, 16.7).
5. The skeletons with the signatures of 16.4 to 16.6 and of
   [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md#the-generator)
   (`api-worker/src/synthetic/index.ts`), `api-worker/scripts/synthetic-test.ts`,
   `make_api_docs.py`, `make_api_routes.py`, `record_synthetic_answers.py`,
   `outside_callers.py`, `proxy_secrets.py`, `legacy_forward_check.py`,
   `route_flip_check.py`, each body raising or throwing `not built`.
6. One commit; `make test` passes but the page suite, which runs at the join.

### 16.11 File ownership (phase 3)

| Unit | Owns |
|---|---|
| step 0, then the coordinator | `backend/src/settings.py`, `backend/tests/test_settings.py`; `backend/tests/conftest.py`'s `row_store` and `row_store_steps` fixtures and `backend/pytest.ini`'s marker; `api-worker/src/types.ts`, `api-worker/vitest.config.ts`'s bindings, `api-worker/test/step0/`; the probe removals wherever they are; the skeletons' first versions, `request_class.ts` and `RequestFacts`' three fields included (then the units below) |
| R1 | `api-worker/src/index.ts`, `routes.ts`, `request_class.ts` (after step 0), `server_paths.ts`, `cache.ts`, `publish.ts`, `sort_values.ts`, `params.ts`, `queries.ts`, `row_store.ts`, `copy/`, `limits/`; `api-worker/scripts/compare-live.ts`; `api-worker/test/r1/`, and in phase 3 `test/w1/`, `test/q2/`, `test/q3/`, `test/c1/`, `test/join/`; `backend/scripts/make_cors_vectors.py`, `backend/tests/data/cors_vectors.json`, `backend/tests/test_cors_vectors.py`, `backend/scripts/make_api_routes.py`, `backend/tests/data/api_routes.json`, `backend/tests/test_api_routes_file.py` |
| L1 | `api-worker/src/lines/`, `api-worker/test/w3/`, `api-worker/test/l1/`; `docs/superpowers/rig/deploy/sentry_setup.py`, `test_sentry_setup.py` |
| O1 | `api-worker/src/docs/`, `api-worker/test/o1/`; `backend/scripts/make_api_docs.py`, `backend/tests/test_api_docs_copy.py` |
| P3 | `backend/src/row_store/` except `__init__.py`, `schema.py`, `schema.json`, `boards.py`, `replay.py`; `backend/src/data/main.py`, `backend/src/data/sweep.py`, `backend/src/data/router.py`; `backend/tests/test_row_store_*.py` except the schema, protocol, boards and replay tests; `backend/tests/test_pipeline_user_agent.py`; `backend/CLAUDE.md` |
| D3 | `docs/superpowers/rig/deploy/Makefile` (after step 0), `ship.env`, `deploy.sh`, `proxy/`, `api_worker_check.py`, `outside_callers.py`, `proxy_secrets.py`, `legacy_forward_check.py`, `route_flip_check.py`, their tests; `docs/superpowers/rig/smoke/`, `docs/superpowers/rig/RIG.md`; `test_ship_target.py`, `test_proxy_scripts.py`, `test_rig_documents.py`, `DEPLOY.md`; `api-worker/wrangler.toml`, `api-worker/test/q1/`, `api-worker/test-http/`; `docs/superpowers/rig/DATA-REFRESH.md`; the root CLAUDE.md; the root `.gitignore`'s line for `docs/superpowers/rig/deploy/synthetic-runs/` |
| S1 | `api-worker/src/synthetic/`, `api-worker/scripts/synthetic-test.ts`, `api-worker/scripts/synthetic/`, `api-worker/test/s1/`; `backend/scripts/record_synthetic_answers.py`, `backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64`, `backend/tests/test_synthetic_answers_recorded.py` |
| everyone | their own files' entries of `backend/tests/data/allowed_fallbacks.json` |

### 16.12 Calibration (phase 3)

No belief is first exercised by real clients at the cutover: each is exercised after the
preparatory ship and before the cutover ship, and the cutover ship sees it again.

| What is believed | Exercised before the cutover | Seen again at the cutover |
|---|---|---|
| A Worker's request to a host of another account's zone runs that zone's Worker, for a route as for a custom domain, with the client's headers passed | `make legacy-forward-check` after the preparatory ship: a test-forwarded request aimed at `primary` answered by the primary zone's route, the set aimed at `test` answered by the API Worker as a forwarded request; the synthetic test's legacy slice | the cutover ship's `legacy-forward-check` step (plain requests) directly after `upload-proxies`, and `api-worker-check` after `api-routes` |
| The API Worker counts a forwarded request's client, not the proxy | `make legacy-forward-check`'s read of its own `client-limits` line | `make limits-table` after the cutover |
| A route takes a new Worker by one write, with no request finding no Worker | `make route-flip-check` on the route-test address | the cutover ship's `api-routes` line, and no 5xx at the primary API address in the minute around it (`make cutover-report`) |
| A proxy's `COPY_TOKEN` survives each upload | `proxy-secrets` in the preparatory ship (and phase 2's observation) | `proxy-secrets` in the cutover ship, before anything changes |
| The server's own address answers the passed-through paths to the API Worker | the test address's `/info` and `/v3/data/failures` read after the preparatory ship | the uptime monitor at the primary API address |
| The service's request logs show path, user agent and remote address for the pipeline's paths | the first `make outside-callers`, its lines kept in the progress file | — (a rig read only) |
| The server's CORS, redirect and error headers as clients receive them | the synthetic test's HTTP part against the primary API address | the synthetic test's `http-legacy` part at 1 hour |

### Settled at phase 3's step 0

Built Thu 2026-12-17 on `soc/phase3-plan`. The code and the sections above agree with each
line.

- **`requestClass`** (16.3) takes `trusted`, the answer of `carriesCopyToken(request, env)`,
  which `index.ts` computes for every request; `LEGACY_API_HOST` and
  `SYNTHETIC_AGENT_PREFIX` are constants of `request_class.ts`. `index.ts` spreads the three
  values into every `lines.request` call; `RequestFacts` requires them.
- **The publish probe and the idle probe are gone**: `publish.ts` sends a batch straight to
  the row store (`handlePublish(request, env)`, no `ctx`); `index.ts` has no `scheduled`
  handler; `wrangler.toml` holds `[triggers] crons = []`, which removes the hourly trigger the
  earlier releases set (an absent `[triggers]` would leave it); the `probeRead` entry of the
  allowed-fallbacks list is removed and the TypeScript guard's `PINNED` is `kept: 41`.
  `probe_year` stays in the publish protocol and `meta`, read by nothing, so the contract
  vectors are unchanged.
- **`ROW_STORE_SEND` is gone** with `settings.switch` and `BadSetting`, which only it used;
  `--check` reports missing settings only.
- **The roll** runs as `bash -c` in the ship and reads the server's own address into
  `server_url` (`SERVER_URL_READ`, `SERVER_URL_REQUIRE`); `ROLL_ENV` names
  `BACKEND_URL=$server_url`.
- **The backend suite and the row store**: `tests/conftest.py` mounts a fresh
  `FakeRowStore` at the local row store address for every test (`row_store`), and records
  the pipeline's two calls into the row store, `src.data.main.publish_rows` and
  `src.data.sweep.pay_owed`, without running them (`row_store_steps`), for every test not
  marked `row_store_step`; `test_row_store_publish.py`, `test_row_store_changed_rows.py` and
  `test_row_store_replay.py` carry the marker. Before step 0 the switch's local default `0`
  kept the step out of the other tests; the step's last-sent record lives in the pipeline's
  store, which most tests do not fake, and building every season's rows in every pipeline
  test would slow the suite.

### Settled at the phase 3 join

Joined Thu 2026-12-17 on `soc/phase3-plan`: `origin/cph-staging` (`5ab62b93`, production's
copying on, the tick's TBA time-out fix), then `soc/d3` (`1567ea08`), `soc/l1` (`57b3e8f6`),
`soc/p3` (`34a29987`), `soc/r1` (`59a4f50d`), `soc/o1` (`21390583`) and `soc/s1`
(`0e8dbebe`). The code and the sections above agree with each line; where a line corrects a
section, the line holds.

- **`ship.env` at the join**: `API_ADDRESSES_SERVED_BY=statbotics-proxy`, `COPY_REQUESTS=1`,
  `LIMITS_ACT=0`, as production has them; `ROW_STORE_SEND`, `PUBLISH_PROBE` and
  `IDLE_PROBE` gone (step 0). Shipping the branch as it stands is the preparatory ship.
- **16.3, the documentation pages and the slash redirects**: `routes.ts` answers a preflight
  first, then `/`, then `docsAnswer` for the four paths, then the passed-through paths;
  `/docs/`, `/redoc/`, `/openapi.json/` and `/docs/oauth2-redirect/` are the server's 307 to
  the page, since `served()` knows the documentation paths; `index.ts` adds the CORS headers
  and `x-statbotics-release` to every answer, the copies' included (each `docsAnswer` is a
  new object). Held by `test/join/docs.test.ts`.
- **16.3, the 307's `content-type` and length** (corrected Sun 2026-12-20): the app
  in-process gives none and `content-length: 0` (`cors_vectors.json`), but a client receives
  the server's redirect with `content-type: text/html` and no length, Google's front end
  changing it (the synthetic test's run of Sun 2026-12-20, lines `http/134` to `http/160`;
  `public_answers.json`). The Worker sends `text/html` and an empty body as a stream (no
  stated length), to a `HEAD` no body and no length.
- **16.3, a body's length**: the runtime sends the `content-length` of a body it holds with
  a `GET`'s answer, and with a `HEAD`'s only a length the Worker names itself (seen in
  workerd over HTTP at the join: a 22-byte body answers a `GET` with `content-length: 22` and
  a `HEAD` with none; a `HEAD` answer with no body and an explicit length keeps it). So every
  JSON answer to a `HEAD` names its length (`routes.ts` `jsonFor`: the 405 and, new at the
  join, the 404, `headers.test.ts` "a `HEAD` answered 404 carries the server's
  `content-length` and no body"), and the fixture run adds a `GET` answer's measured length
  as the runtime would (`fixture_run.test.ts` `asSent`). The production run's HTTP part sees
  it at Cloudflare.
- **16.3, a path integer past 2^53**: Python's int has no bound, so `/v3/year/2^63` is the
  server's 404 naming the integer exactly; `params.ts` keeps an integer outside the safe
  range as a `bigint` (only an unbounded path parameter can be one), and the noteworthy
  route reads its season with `Number()` as before (`params.test.ts` "a path integer past
  2^53 is read exactly").
- **16.5, the time-out**: `SERVER_PATH_TIMEOUT_MS` stays a constant; the tests replace the
  one in force through `server_paths.timing`.
- **16.6, `HEAD`**: the server answers `HEAD` on the four documentation paths 200 with the
  `GET`'s headers and no body (Starlette adds `HEAD` to a `GET` route); only another method
  is its 405. Its `allow` lists `GET` and `HEAD` in either order from one process to the
  next, so the copy holds them sorted and the test compares them as a set.
- **16.7, `refused` lines**: each carries `synthetic`, and the synthetic test's forms are
  counted apart with their own `REFUSED_PER_DAY`, so a synthetic run cannot use up the
  clients' 500 a day (`lines.test.ts` "a `refused` line carries `synthetic` …");
  `cutover-report` leaves synthetic `refused` lines out of both the bake's forms and the
  forms after the cutover (`test_sentry_setup.py`). The server's summary lines carry no
  size: its block holds every size and prints as size `all`, once per family. API Worker
  lines written before the preparatory ship carry no address, so those hours cannot count
  as copies; the report leaves them out and prints how many requests that was.
- **16.8**: the constants are `send.OWED_LIVE_S` (900) and `send.OWED_MAX_S` (93,600); the
  plan's Verification row now names them. The tick pays live debts after its probes and on
  an idle tick too, which has no probe (else a live debt waits up to an hour and fails the
  900 s bound); it calls `sweep.pay_owed`, the name the backend suite's recorder replaces;
  `publish_rows` takes `budget_left_s` so each payment gets what is left of the one budget.
  Open for the review: reading a season's tables before a payment counts against the
  tick's budget but has no time limit of its own.
- **16.9, `make synthetic-test`** passes `--project $(PROJECT_ID)`: the runner reads the
  row store's and the copy token from Google's secret store of that project into its own
  process (`RunnerIo.secret`; `RunnerIo` also gained `appendFile` and `writeFile`). The
  target runs the runner from `api-worker/` (tsx resolves only there); the runner resolves
  its paths (`--resume`, the run files under `docs/superpowers/rig/deploy/synthetic-runs/`)
  from the repository's root.
- **16.9, the ship's `SENTRY_AUTH_TOKEN`**: `legacy-forward-check` needs it and checks it at
  its own step, after `roll` and `api-routes`; a check at the ship's start would need the
  ship tests to hold a token, with which `sentry_report.py` would ask the real Sentry. Left
  as built: a ship without it fails at `legacy-forward-check` before the pages are
  uploaded. The step also waits up to 10 minutes for its `client-limits` line, inside every
  ship.
- **The synthetic test's sizes**: over the sample catalogue, as generated (the document's
  table now gives them): `lookups` 184, `parameters` 947, `pairs` 180, `metrics` 1,215,
  `walks` 2,127 pages, `seasons` 162, `entities` 46, `http` 268, `http-legacy` 264; the
  fixture profile 1,922 lines. A replayed match cannot be found through the API, so the
  catalogue maker leaves it out.
- **The classifier**: in the HTTP part two bodies equal under ties may differ in
  `content-length`, which each side must then state as its own body's length
  (`classify.test.ts`). `equalUnderTies` matches a tied run from the server's side only, so
  a row the server gave twice is not seen; that hides a server defect, never a Worker one.
- **The fixture run passes** with R1 and O1 joined: 1,922 lines, no Worker defect.
- **The generator** builds its optional headers and query parts by `push`, not a ternary
  to `[]`, which the TypeScript fallback guard flags; the lines are byte-identical.
- **The suites under load**: `test_api_lines.py`'s real-loop test now reads the watchdog
  itself, once with the loop blocked and once after the block's sleep, with
  `WATCH_SLACK_S` past any wait, so the hold it sees is at least the sleep and none is
  seen outside the block. Its pass no longer depends on how promptly the watchdog thread is
  scheduled, which a loaded machine delays past `WATCH_S + WATCH_SLACK_S` (0.11 s in the
  test), so the hold went uncounted. The API Worker suite's "Timeout starting cloudflare-pool
  runner" is vitest's own bound on a runner's start, a fixed 90 s (`WORKER_START_TIMEOUT` in
  vitest 5.1.2, no setting changes it), outlasted when one runtime per CPU less one starts
  at once on a busy machine; `vitest.config.ts` sets `maxWorkers` to half the CPUs.

### Settled after the phase 3 review

Thu 2026-12-17; each line with its test in
[the review's "Disposition"](2026-12-17-server-on-cloudflare-phase-3-review.md#disposition).
16.2's `legacy-forward-check` step and 16.8's tick payment and two bounds are rewritten
above. Besides them:

- **The ledger** (6.4) gains `changed_since` per entry: when it first owed rows whose
  inputs changed, `null` while it owes none.
- **The run figure** `row_store_owed_read_s` (the tick's line): the tick's read of the
  pipeline tables for its payment.
- **`make ship`** checks `SENTRY_AUTH_TOKEN`'s presence by name at its start.
- **The synthetic test**: `Observed` gains `host`, the address its side asked, which
  `redirect-origin` requires the API Worker's location to name; `/v3/data/failures` is
  compared whole but `checked` (`CLOCK_FIELDS`); the runner's count of pipeline paths sent
  to the server is gone (its refusal is the guard); `route-flip-check`'s user agent is
  `statbotics-synthetic-test/route-flip-check/1`.
- **The cutover report** (16.7): the bake's blocks leave out the synthetic test's hours; the
  block after is judged against the row `like` (the server's lines in the bake's same hours
  of the day); `above` only past one request in `MIN_SAMPLE` with both blocks at the
  minimum sample; user agents printed per like hour and after, `fell to none` only with at
  least `FELL_MIN` (10) expected.
- **The copy token** is compared in one place, `request_class.ts`'s `carriesCopyToken`.

### Settled after the preparatory ship

Sun 2026-12-20, from two sets of evidence gathered after the release of Thu 2026-12-17
13:10 PT: the publish step's run lines and log lines in production (below, "The publish
step"), and the API Worker's latency under client bursts at the test address (below,
"Bursts"). Where a line differs from 6.3, 6.4, 7.2, 7.3, 8, 8.4, 11 or 16.8, the line
holds.

#### The publish step

The release of Thu 2026-12-17 13:10 PT changed how digests are typed
(`rows._one_typing`), so every row of 2026 was built again: the run lines of the ticks of
Thu 16:15 to 21:25 PT and the server's log lines are the evidence. Tests in
`test_row_store_changed_rows.py`, `test_row_store_owed.py` and `test_sentry_setup.py`. The
plan's "Differences from the approved design", item 14, lists what this changes in the
design.

- **What a tick pays**: only the rows whose inputs changed (`send.changed_only`, with the
  deletes), of the live entries whose ledger `changed` is above 0; an entry that owes only a
  release's rebuild is neither read nor paid. A release's rebuild is paid by the season's
  next publishes, each keeping what its budget built, and by the daily sweep, with no
  budget. Why: it answers a client the same before and after, so it holds the 26 h bound,
  which the daily sweep meets; and a whole season's rebuild is 21.8 s of building beside
  the tick's fixed costs, so a tick cannot pay it and each one that tries spends its 15 s
  of the serving process's CPU under the pipeline lock. On Thu 62 ticks paid 842 of the
  40,293 rows; the sweep paid the rest in about 67 s. At the measured rates (21.8 s, the
  digests 3 s, the budget 15 s) the season's publishes pay a release's rebuild in 2.
- **Which rows count as changed** (the rule, ruled after the after-prep review): each
  record entry is `"d:v:g"`, the digest `d`, the code version `v` (`rows.inputs_version`,
  every file of `src`) and the digest version `g` (`rows.digest_version`: the code that
  makes a digest, the key columns and stored types, the stored columns of every table,
  Python and pyarrow). A row is owed **only for a release** when its digest, made the way
  the record's was (the same `g`), equals the record's and only `v` differs. A row whose
  digest differs under the same `g` changed its inputs, whatever `v`. A row the record keeps
  under another `g`, or with none (a record written before `g` was kept), cannot be told
  apart, so it is **owed as changed**: the ticks pay it and past 15 minutes it is
  `row-store-owed` with subject `row_store/{year}/changed`. A spurious 15-minute failure is
  visible; a real change left to the 26 h bound would not be. Most releases leave `g`
  alone, so a real change after a release stays known as one. On Thu every digest differed
  (the typing was part of how digests are made): under this rule those rows are owed as
  changed. Tests: `test_row_store_changed_rows.py` "after a release a real change whose
  send failed is owed as changed and a tick pays it", "a release that changes how digests
  are made is owed as changed", "the digest version covers every function of rows a digest
  is made by".
- **A payment reads one generation, no older than the record's** (the after-prep review,
  findings 1, 2 and 5): a payment (a tick's, the sweep's) reads everything from one table
  directory taken at a fresh check of the table index (`db_duckdb.snapshot`, which ignores
  the API's 30 s `SYNC_TTL` and names the index's generation), so its objects and its
  digests are of one generation. The last-sent record keeps `tables`, the table index
  generation of its newest rows: a cycle's is the live index generation at its publish step
  (its own index write is behind it), a payment's the one its tables were read at, the
  fill's the one it read. A payment whose generation is older than the record's, or could
  not be told, sends nothing, leaves the ledger as it was (the debt keeps its age and its
  bounds) and notes `row-store-behind`. So the row store never takes older rows than the
  record with nothing owed, whichever of a cycle, a tick, the sweep or the fill sent last,
  across two instances. A record written before `tables` was kept holds none, and a
  payment then goes ahead as before. Tests: `test_row_store_changed_rows.py` "a payment
  from tables older than the last-sent record sends nothing and keeps the debt", "a
  payment reads its objects and its tables from one directory"; `test_duckdb_sync.py` "a
  snapshot checks the index whatever the API's TTL …".
- **What the step holds** (finding 4): after a publish or payment of a season that is not
  live, its digests (`rows.forget_season`) and records (`record.release_season`) are let
  go. Held between publishes in the ordinary case: the live seasons and the teams table,
  about 225 MB for 2026 (209 MB of Arrow columns, 12 MB of digests and keys, 3 MB of
  records) with the current season's beside it; its bound is the live seasons plus one
  past season while its own publish runs. Test: "what the step holds of a season no longer
  live is let go".
- **Two failures, each naming its bound**: a live entry's changed rows past `OWED_LIVE_S`
  are `row-store-owed` with subject `row_store/{entry}/changed`, any debt past
  `OWED_MAX_S` is `row-store-owed` with subject `row_store/{entry}`; both may stand at once
  and each clears when its own rows are paid. The title and the run line name the bound
  by the subject (`run_lines.owed_bound`): "Row store behind for over 15 min", "… 26 h". On
  Thu the text said "over 26 h" while the bound applied was 0.25 h: the text was written
  before the live bound existed.
- **A budget spent before the publish opens** is the note `row-store-behind`, everything
  planned owed, and no call is made. On Thu the cycle's publish and every tick refused
  their own opening ("POST /publish: the send's budget is spent"), recorded as
  `row-store-failed` naming `row_store/year/2026`, though the row store was never asked.
- **A stopped publish keeps what it built**: when the budget ends, the rows built and not
  yet sent go in one last batch.
- **The run figure `row_store_plan_s`**: the step's time from its start to its first call,
  the records' reads and the season's digests.
- **`make runs`** reads every finish line of its period, a page of 100 at a time, up to
  `RUN_PAGES` (30) pages a source; past that it prints the count with `+` and a line
  saying the older lines were not read. Reading only the newest 100 lines hid Thu's 62
  failed ticks. Under its table it prints, per source with runs whose publish step
  planned (their finish lines carry `row_store_plan_s`), one line of the step's figures:
  `row_store_plan_s` median and largest, the largest `row_store_send_s` and
  `row_store_digested`, the runs that noted `row-store-behind`, and those that recorded
  `row-store-owed` by bound. The cutover condition on the publish step's production
  figures is read from it. Test: `test_sentry_setup.py` "runs prints the publish step's
  figures …".

- **A publish costs what changed** (`rows.table_digests`, `state_objects.read_held`):
  - a cycle hands the step the tables it built for its Parquet files
    (`parquet.build_parquet`, `publish_rows(..., tables=)`), and a tick or the sweep reads
    the season's Parquet files straight into Arrow (`rows.arrow_from_tables`); a row's
    digest is over its stored columns in their stored types, with the season and its board
    inputs, so every path digests a row alike;
  - the process keeps each table's last values and digests and digests again only the
    rows whose values or board inputs differ, compared column by column in Arrow, floats
    by their bits (the run figure `row_store_digested`); a new process digests every row
    once;
  - the last-sent records and the ledger are kept parsed and written through: a read is
    one metadata call (its live generation), with a download only after another process
    wrote it. A second Cloud Run instance (`maxScale` 2) or a job may write them, so the
    metadata call stays;
  - an idle tick with no debt makes that one call for the ledger and nothing else;
  - the step runs with the objects the process already held frozen out of the garbage
    collector (`send._collector_frozen`).
  `test_row_store_changed_rows.py` "a publish's work is proportional to its change and an
  idle tick reads nothing" counts the work, never the time; the equality proof runs as a
  cycle publishes and across a restart.

#### Where the step's time went

On Thu the step spent, for 2026 (40,293 rows), about 15 s before its first call at the
cycle and 8 to 17 s at the ticks, after the ticks' read of the tables (5 to 9 s). The plan
had measured the season's digests at 1.3 to 2.7 s. Measured again on production's 2026
tables, records and ledger, read-only, on an aarch64 Linux machine (CPU seconds):

| Stage | Before | After |
|---|---|---|
| Last-sent records (3.4 MB, five objects) | 10 calls, parse 0.02 s, every publish | 5 metadata calls once held |
| Digests, every row (a new process) | 2.75 to 2.88 s, every publish | 1.72 s, once a process |
| Digests, after one scored match | 2.75 to 2.88 s | 0.51 s |
| Digests, nothing changed | 2.75 to 2.88 s | 0.54 s with the records |
| Idle tick, no debt | the ledger read twice, 4 calls | 1 metadata call |
| Tick's read of the tables, a million objects held | 5.9 s | 2.0 s (collector frozen) |
| Building rows | 0.57 ms a match row, 2,522 rows 1.45 s | unchanged |

What made production slower than the plan's figure:

- **Every publish digested every row.** The plan's 1.3 to 2.7 s was the whole season's
  digests on a process holding one season; the step paid it at every publish, with ten
  storage calls for the records.
- **The garbage collector.** Each full pass walks every object the process holds. With a
  million objects held (three rated seasons) the tables' read took 5.9 s against 2.0 s
  with them frozen out. In production the instance holding 3.7 GB after hours of running
  took 8 s to read and 16 s to plan on Thu; a fresh one holding 1.5 GB took 5 s and 9 s.
- **The machine.** The same Python work took 3 to 5 times as long in production (2 vCPUs
  shared with API requests under one interpreter lock) as here: the tick's read 5 to 9 s
  against 1.6 to 2.0 s.
- **Not the record's size**: 3.4 MB for 2026, parsed in 0.02 s, 3 MB held.

**What the step holds between publishes**: for 2026, 209 MB of Arrow columns (the large
JSON columns of `matches` and `team_years` most of it), 12 MB of digests and keys, 3 MB of
records; the current season's tables beside it. The server has 8 GiB; its runs peaked at
1.5 to 3.7 GB, and a full current-season cycle at 5.7 GB.

**The budget and the 15 minutes, after this change.** A cycle's publish now costs, beside
its calls, the rows it builds and about 0.5 s of digests (here; 1.5 to 2.5 s at
production's rate), so a publish after a scored match fits the 15 s budget with its
2,500-odd rows (1.45 s here, 4 to 7 s at production's rate). In the ordinary case the
API's rows trail the prepared files by the step's own run, seconds after the snapshot.
Rows a publish's budget left (a large change, or a row store that failed) are owed; each
tick pays them, its read of the tables 2 s here (6 to 10 s at production's rate), and
past 15 minutes unpaid they are `row-store-owed` with subject `row_store/{year}/changed`.
The production times here are estimates from the measured ratio; `row_store_plan_s`,
`row_store_digested` and `row_store_send_s` give the real ones from the next ship.

#### Bursts

From [the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md); each with
its test under `api-worker/test/burst/`. The plan's "Differences from the approved
design", item 13, lists what this changes in the design.

- **The publish number** (7.3, `cache.ts`). A number under 5 s old (`IN_FORCE_TTL_MS`) is
  used as it is; one 5 to 30 s old (`IN_FORCE_MAX_AGE_MS`) is used and read again in the
  background (`waitUntil`); one 30 s old or more, or none, is waited for. An isolate has at
  most one in-force read in flight, which every request needing it shares. A cached answer
  outlasts a publish's commit by at most 30 s. When the row store cannot be reached the
  number held is used, as before (each failed read a Sentry error through `lines.error`).
  Tests: `isolation.test.ts`.
- **Identical requests in flight** (same cache key) in one isolate share one read of the
  row store; each gets its own answer from the one body. A read that fails fails each of
  them (a 500 apiece, as before). Test: `isolation.test.ts`.
- **A list page of more than `LOOKUP_ROWS` (100) rows** (its `limit`, 1,000 when none is
  given) lets every call already queued behind it in the row store go first (one
  `setTimeout(0)` before the read); the read itself still runs whole. Test:
  `yield.test.ts`.
- **The side index** (`schema.ts` `SIDE_FILTERS`, `side_index.ts`): the row store's own
  table `side_index (tbl, col, val, yr, rid)` of a filter's value → the rows holding it,
  for `matches?team` (any of the six team columns) and the `country`, `state`, `district`
  and (team events) `type` filters of `team_years`, `team_events` and `teams`. A list page
  with such a filter and no `team` or `event` filter an index of the schema serves reads its
  rows through it. The row store keeps the entries on each upsert and delete, writing only
  the entries that change, and fills those of rows it held before in steps of at most
  `FILL_STEP_ROWS` (2,000) rows, one an alarm, from its first start; a table is served once
  its fill is done (meta `side_index`: `{done, after}`). The pipeline sends nothing for it;
  schema.json is unchanged. Tests: `filters.test.ts`.
- **An upsert of a row the table holds** reads it first; when no column an index of the
  schema holds changes, it updates only the other columns, so it writes one row and no index
  entry. A new row is an INSERT; a delete reads the row's side index entries first. Test:
  `filters.test.ts`.
- **`StoreTiming.rows_read`** replaces `query_ms` (7.2), and the header
  `x-row-store-rows-read` replaces `x-row-store-query-ms`.
- **`Answered.inForceMs`** and **`RequestFacts.inForceMs`, `RequestFacts.client`** (8): the
  `slow` line gains `client` (the limits' keyed id; absent when the limits could not name
  the client, which they report themselves), `in_force_ms` (the wait for the publish
  number, 0 when the number held served) and `store_wait_ms` (`in_force_ms` plus
  `store_ms`), and `rows_read` in place of `query_ms`. `store_ms` of a request that shared
  an identical one's read is its wait for that read. Tests: `lines.test.ts`,
  `wiring.test.ts`.
- **`Admission.done(latency)` and `ClientQueue.leave(ticket, latency)`** (8.4): the
  request leaves its queue with `{durationMs, storeWaitMs}`. The `client-limits` line gains
  `answered`, `lat_b_0_05` … `lat_b_inf` (the latency lines' buckets), `lat_p50_s`,
  `lat_p99_s`, `lat_max_s`, `lat_slow` (answers of 1 s or more), `store_wait_ms_max` and
  `store_wait_ms_total`. The queue object keeps them in its interval in storage and writes
  the line by its alarm, so no isolate's end loses them. An interval kept by the release
  before carries on with none counted for the answers before the deploy. Test:
  `lines.test.ts`.
- **What the summary lines can lose.** An isolate writes an interval's summary lines at its
  first request after the interval ends; one that ends before then loses that interval's
  figures, at most five minutes of its own requests. `make limits-table` counts the loss:
  the public requests the `client-limits` lines count against those the summary lines
  count (families `row_store` and `compare` left out). It also prints other clients'
  latency in the intervals in which a client had more than 4 in flight, against every
  other interval.
- **`make burst-measure`** (11): one measured burst at the test address, at most 33 in
  flight (`api-worker/scripts/burst-measure.ts`; test `measure.test.ts`).
- **A shared read outlives its first requester** (the after-prep review, "Not verified"):
  the request that starts a shared read of the row store, or the isolate's in-force read,
  holds it in its own `waitUntil` until it settles, so the requests sharing it are answered
  when the first request's client goes away first (the runtime ends a request's pending
  work at a disconnect unless `waitUntil` holds it, for up to 30 s). Tests:
  `after_prep.test.ts` "the request that makes a shared read keeps it alive …", "a shared
  in-force read is kept alive …".
- **The side index's fill reports** (finding 6): a fill step that raises is a Sentry error
  through `lines.error` (path `row store: side index fill`, family `row_store`) before it is
  raised again; the row store's meta answer carries `side_index` (`{done, after}`), so a
  check can require `done` to name the four tables. Tests: `after_prep.test.ts`.
- **Tested since the review** (finding 7, `after_prep.test.ts`): a shared read that fails
  fails each sharer and is not kept; a publish number 30 s old whose reading fails is used
  as held, with one Sentry error; rows upserted and deleted before the fill reaches their
  table and after it have exactly the entries a fill of them alone makes.
- **The limits' second write** (finding 8): each answered request writes its client's
  interval again, with its latency, beside the write at its entry. It is not a plain
  duplicate (the leave carries the latency figures the line reports, kept so that no
  restart of the object loses them), so it stays; its cost, 0.65 to 3 million more rows
  written a month ($0.65 to $3.10 past the included rows), is in the plan's "Differences
  from the approved design", item 13.

#### Open: week 1, when every publish changes every row

What it is: week 1's scored matches set the season's score averages, from which every
team's starting rating is made, so each publish during week 1 changes every row of the
season (the replay's finding, about 40,000 rows for 2026). Building them is 21.8 s here
(65 to 110 s at production's rate); a publish builds what fits its 15 s budget, notes
`row-store-behind`, and the rest is owed as changed. The ticks pay within their budget, so
during week 1 the changed rows stay owed past 15 minutes and `row-store-owed` fires for
the current season until the changes slow. A client of the API meanwhile gets rows up to
one publish old for the rows not yet rebuilt.

- **A: keep the 15 s budget** and take the failure during week 1. Nothing to build; the
  owner hears of it every week 1.
- **B: a larger budget while the season's averages move** (week 1 only). Costs the
  serving process's CPU beside API requests, under the pipeline lock, for that week.
- **C: build the season's rows outside the serving process**: phase 4 (the pipeline in its
  own container), or a job as the replay is, when a publish owes most of the season. Costs
  a job and its trigger, or phase 4 done before week 1.
- **D: change what week 1 changes**: the backlog's two week 1 items ("Week 1: move the
  season's score average on a timer", "Week 1: store ratings relative to the season's
  average"), each with what a client sees there.

Recommendation: A for 2027's week 1 unless C or D is in place by then, with the run
figures read after it to size B or C. Not known: production's real per-row rate after this
change (the figures above are estimates until the next ship). The progress file keeps this
as an open item, to be resolved before week 1 of the 2027 season.

### Settled after the synthetic test's first run

Sun 2026-12-20, from the run of 07:26 to 10:56 UTC (Sat 12-19 23:26 to Sun 12-20 02:56 PT)
and read-only requests to both API addresses and the test address afterwards (kept in
`api-worker/test/r1/public_answers.json`). 16.3 is rewritten above for each; besides:

- **The source of truth for headers** is what a client receives at the API addresses: the
  app in-process (`cors_vectors.json`) for its own middleware's headers, a recorded answer
  for every header Google's front end or Cloudflare adds or removes. `headers.test.ts`
  leaves a 307's `content-type` and `content-length` to `public_answers.test.ts`.
- **A run of leading slashes** is collapsed by `routes.ts`'s `publicPathname` before routing,
  the request itself rebuilt so the cache key and a passed-through path's ask use the
  collapsed path; the copy comparison's `uncompared` and a copy's family read the collapsed
  path too, so a copy of `//v3/data/update_curr_year` is never asked of the server again
  (before, its difference made the comparison ask the server's own address for it).
- **The synthetic test** leaves out the server's `age` when its `cf-cache-status` is `HIT`
  and the API Worker's side has none (`classify.ts`, `cacheAge`): the seconds Cloudflare's
  cache has held the server's answer at a cache-eligible path, which no answer the API
  Worker makes carries. Its legacy slice is paced as side A is, so the runner's client stays
  within the API Worker's own limits (the synthetic test document, "Pacing"); the legacy
  zone's rate limiting rule was deleted Mon 2026-12-21 12:16 PT.

### Settled for list reads in steps

Mon 2026-12-21: option (e1) of
[the whole-table sorts findings](2026-12-17-server-on-cloudflare-whole-table-sorts.md),
built in the API Worker alone (`stepped.ts`); no schema change, no index, no migration.

- **Every list read is read along a walk**, chosen from its filters: an `event` or `team`
  filter of a table indexed by it, a side index filter the side index serves, a district
  reached through events (each of the district's events in turn), a `year` filter, a sort
  by a column an index leads with, the server's order (`ord`'s index) with no `metric` or
  with a `metric` a filter fixes, and otherwise the table by rid. Each step is one query of
  at most `STEPS.rows` (2,000) visited rows by keyset; the step evaluates the request's
  whole filter on the rows it visits, and the rows that pass are merged by SQLite's order of
  values (`compareValues`, ties by `ord`, then `rid`). The first step runs at once; a read that needs
  more is a **stepped read**, and before each later step it awaits a `setTimeout(0)`, so
  the calls queued behind it run. The page's bodies are read one by rid. The answer is the
  single query's bytes. Reads that are not lists (one row, the site routes, the sort values
  read) take the single query, the `LOOKUP_ROWS` yield included for list pages.
- **No read visits more than one step's rows between two turns of the queue**: at most
  2,000 visited rows (an index entry and the row each), plus, in its last step, its page's
  bodies (at most 1,000), and for a district reached through events, the events table
  once (about 3,500 rows) in its first step. `e1/stepped.test.ts` enumerates every list
  route's filter subsets, with and without a metric and with the side index served or
  not, and holds each to that bound.
- **The turn: one at a time for reads that walk a whole table or keep a deep window**
  (`takesTurn`): a stepped read whose walk is the table by rid, the server's order with no
  filter that an index serves, or a sort by an index-led column (`rid`, `ord`,
  `sorted:<column>`), or whose `offset + limit` is past `STEPS.otherWindow` (2,000 rows).
  Every other stepped read (one event, team, season, side index value or district's
  events, a window of at most 2,000 rows) steps beside the turn's holder, as a lookup does;
  `e1/stepped.test.ts` holds a season's list with a filter, a season sorted by a metric and
  a season's 1,000-row page answered between a whole-table sort's steps, and asserts over
  every list route's shapes that exactly the whole-table walks take the turn.
- **The gate** (`row_store.ts`, `release`): waiters are kept in arrival order. A write
  waits while any stepped read is under way, and goes only from the head of the queue; a
  read waiting for the turn goes once the turn is free and no released write is still to
  run; any other stepped read waits only for writes ahead of it (it may pass a read waiting
  for the turn). The one releasing a waiter counts it as under way in the same synchronous
  run, so no two take the turn: with one sort under way, two more waiting, a write, and a
  third, they end in that order with the turn held by at most one (`turns.most`). A read
  that waited reads again from its first step (its first step is read twice).
- **What a read keeps is bounded whatever its offset**: at most `offset + limit` rows,
  each its rid, `ord` and sort value, and at most `STEPS.keptBytes` (16 MiB) of them for
  the turn's holder, `STEPS.otherKeptBytes` (4 MiB) for any other stepped read
  (`entryBytes`). One step's visited rows (at most 2,000, about 9 MB for the largest JSON
  column) exist only while that step runs, one step at a time. A deeper page is found in
  passes, each a walk keeping the next window of the order; a list in the server's order
  keeps its page alone. Cloudflare gives an isolate 128 MB (Workers "Limits": "Each
  isolate can consume up to 128 MB of memory"), and an isolate may host more than one
  Durable Object (Durable Objects, "In-memory state"): the turn's holder and a step hold
  about 25 MB, so about 25 other stepped reads (each at most 4 MiB between its steps) fit
  beside them in a row store. Nothing caps how many other stepped reads are under way at
  once beyond the requests in flight. An offset past the end answers `[]`, as the server
  does. Nothing caps a page's depth either: each pass of a deep page is a whole walk
  (below, and the plan's "Choices made for the owner to confirm").
- **Writes against a stepped read**: every write call (`publishBegin`, `publishRows`,
  `publishCommit`, the side index fill's alarm) waits while a stepped read is under way.
  So no write lands between two steps, and a stepped answer is the table at one moment
  between write calls, as the single query's is. **A waiting write waits for the stepped
  reads under way plus every read call that arrives while they run** (each runs between
  their steps, ahead of the write; a new stepped read waits behind the write). Against a
  cold whole-table sort of the matches (about 20 s) the pipeline's client times out at 10 s (`ROW_STORE_TIMEOUT_S`), sends the batch again,
  and ends its 15 s budget (`ROW_STORE_SEND_BUDGET_S`) with the rows owed
  (`row-store-behind`, paid by later ticks); each copy still runs when the read ends.
- **A batch sent again writes nothing**: an upsert whose `h` is the held row's skips its
  write (the row read first already holds `h`, so the check reads no more rows), and a
  delete of a row gone finds none. A batch applied twice leaves the tables exact and writes
  its rows once (`e1/stepped.test.ts`; the same identical upsert, 0 rows written, in
  `burst/filters.test.ts`).
- **`StoreTiming.steps`, `passes`, `walk`, `turn`** (7.2): a list read's steps, passes,
  walk and whether it took the turn; 0, 0, null and false for any other read. The `slow`
  line carries the four beside `rows_read` and the waits for a list read; each summary
  line carries, for its family's list reads, `list_reads`, `rows_read_max`, `steps_max`,
  `passes_max` and `turn_reads` (`burst/lines.test.ts`, `w3/lines.test.ts`).
- **Passes at depth** (measured by the second review on 16,000 matches with the kept bytes
  at 200,000): `matches?metric=red_score&limit=1&offset=15000` took 9 passes, 81 steps and
  144,010 rows read against the single query's 32,001; `metric=key&offset=15990` 11
  passes and 176,012 rows. At 16 MiB both took one pass. A kept row with a numeric sort
  value counts about 125 bytes, so one pass keeps about 134,000 rows: the 241,088 matches
  at offset 240,000 take 2 passes; with a JSON sort value of a few hundred characters an
  estimated 8 passes, about 1.9 million rows read and 970 steps (estimated from
  `entryBytes`). Each pass holds the turn.
- **Rows read**: a whole-table sort reads each row once and its page's bodies (the single
  query reads each row twice, once for its sort): for the 241,088 matches about 241,200
  against 482,276, in 121 steps. A walk that can end early (the server's order, or an
  indexed sort) asks first for the page's rows, then as many again as it has read: at most
  about twice the single query's rows. A walk through a district's events reads all of
  their rows where the single query may walk the server's order and stop at the page (on
  the suite's made table, `team_events?district=norcal&limit=5&offset=3` read 525 rows
  against 167).
- **Open**: integers past 2^53 come out of the object's SQL interface as JavaScript
  numbers, so two such values closer than their spacing compare equal in the merge though
  SQLite orders them; no column the pipeline writes holds one (every value goes through
  JSON), and the years' JSON holds none.
- **Measured locally, believed at Cloudflare**: the local runtime runs a call queued during
  a stepped read between two of its steps (`e1/stepped.test.ts`). Cloudflare documents
  that an await of anything but storage opens the object's input gate ("Rules of Durable
  Objects"); a timer is not named. Whether answers then leave between steps, rather than
  when the run ends as the burst findings observed, is measured after a ship with
  `make burst-measure SORTS=1 BULK=0 CACHED=0 LOOKUPS=8 LOOKUPS_AT=3000`, and with
  `SORTS=3` for the turn's queue (DEPLOY.md §3, "A measured burst"). Tests:
  `e1/stepped.test.ts`, `burst/measure.test.ts`, `burst/lines.test.ts`,
  `w3/lines.test.ts`, `burst/filters.test.ts`.
