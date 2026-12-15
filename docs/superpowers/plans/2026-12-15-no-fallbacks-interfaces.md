# No fallbacks: interfaces between units

Every name, address, shape and command that crosses between the units of the
[build plan](2026-12-15-no-fallbacks-plan.md). A unit builds against this page without seeing
another unit's code, and its agent never talks to another unit's agent. Where this page and
the plan disagree, this page wins. Where this page and the spec
([short design](../specs/2026-12-11-no-fallbacks-design.md),
[requirements](../specs/2026-12-11-no-fallbacks-design-requirements.md),
[details](../specs/2026-12-11-no-fallbacks-design-details.md)) differ, the plan's section
"Decisions this plan makes that the spec did not" says why.

Terms are the requirements file's ([Terms](../specs/2026-12-11-no-fallbacks-design-requirements.md#terms)).
This page adds:

- **step 0**: the coordinator's commit that writes this page's shapes into the code before any
  unit starts (section 12), preceded by **the calibration** (section 10.1).
- **ship branch**: the branch a ship's units merge into: `build/no-fallbacks` (the seeing
  ship), `build/no-fallbacks-failing` (cut from `cph-staging` after the seeing ship merged),
  `build/no-fallbacks-one-address`. One pull request per ship.
- **the rig settings file**: `docs/superpowers/rig/deploy/ship.env`, checked in.
- **the reporting addresses**: the two Sentry DSNs, `SENTRY_DSN_SERVER` (the server project:
  server, rig, workflows) and `SENTRY_DSN_PAGES` (the pages project). Each reaches its program
  under the spec's name `SENTRY_DSN`.
- **a ship log**: `docs/superpowers/rig/deploy/ship-logs/<UTC YYYYMMDDTHHMMSSZ>-<commit 12>.log`
  in the checkout that ran `make ship`, ignored by git, written by the ship itself.
- **the robot photo helper**: `readTBA`, `getMediaUrl` and `getMediaUrls` in
  `frontend/src/utils.tsx`, which fetch `https://www.thebluealliance.com/api/v3/team/frc{n}/media/{year}`
  with The Blue Alliance's public key (`TBA_API_KEY` in `frontend/src/constants.tsx`); pages
  then load the photo from the image host the answer names. Unchanged by this work.

## 1. Settings

### 1.1 The server: `backend/src/settings.py` (standard library only)

```python
class MissingSetting(Exception): ...            # str(e) names the setting
def mode() -> Literal["production", "local"]    # PROD == "True" -> production, "False" -> local;
                                                # unset or anything else raises MissingSetting("PROD")
def required(name: str) -> str                  # production: raises MissingSetting(name) when unset or "";
                                                # local: the value, or the LOCAL_DEFAULTS entry
def tunable(name: str) -> str                   # the value, or TUNABLE_DEFAULTS[name]
REQUIRED_SERVICE: tuple[str, ...]               # what the service must hold
REQUIRED_JOB: tuple[str, ...]                   # what a reprocess job must hold
SET_BY_ROLL: tuple[str, ...] = ("RELEASE_COMMIT", "SENTRY_DSN", "R2_PRIVATE_BUCKET")
TUNABLE_DEFAULTS: dict[str, str] = {
    "DUCKDB_SYNC_TTL": "30", "TBA_CACHE_DIR": "/tmp/tba-cache", "REFRESH_TBA": "",
    "PUBLISH_READ_RETRY_S": "5,10,20", "SENTRY_ERRORS_PER_DAY": "10",
    "SENTRY_ERRORS_PER_RUN": "20",
}
LOCAL_DEFAULTS: dict[str, str]                  # GCS_BUCKET="site_dev_v1", BACKEND_URL="http://localhost:8001",
                                                # R2_PRIVATE_BUCKET="statbotics-private-local", SENTRY_DSN="",
                                                # RELEASE_COMMIT="0"*40, TBA_AUTH_KEY=""
```

`REQUIRED_SERVICE` = `PROD`, `GCS_BUCKET`, `TBA_AUTH_KEY`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`,
`R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PRIVATE_BUCKET`, `SENTRY_DSN`, `BACKEND_URL`,
`RELEASE_COMMIT`. `REQUIRED_JOB` = the same without `BACKEND_URL` and `RELEASE_COMMIT`.
In local mode with `SENTRY_DSN` empty nothing is sent to Sentry.

Command line, run before gunicorn by the image's start command:

- `python3 -m src.settings --check server|job`: exit 0, or exit 1 printing
  `missing setting: NAME` for each missing one.
- `python3 -m src.settings --list service|job|roll`: one name per line; `service` leaves out
  `SET_BY_ROLL`, `roll` prints `SET_BY_ROLL`.

Every place tests or CI import `src` sets `PROD=False`: `backend/tests/conftest.py` begins with
`os.environ.setdefault("PROD", "False")` before any `src` import (step 0), and the location
workflow's test step has `env: PROD: "False"` (U6c).

### 1.2 The site's export (`frontend/next.config.js`)

The export (`NODE_ENV=production`) refuses to build, naming each missing one, without:
`PROD`, `BACKEND_URL`, `BUCKET_URL`, `RELEASE_COMMIT` (40 hex), `SENTRY_DSN` (the pages
project's DSN), `SENTRY_REPORT_SHARE` (a decimal from 0 to 1). All six are inlined through
`env`. `frontend/src/constants.tsx` exports them with no production default; `TBA_API_KEY`
stays as it is.

### 1.3 The rig settings file `docs/superpowers/rig/deploy/ship.env`

Plain `NAME=value` lines, no quotes, no secrets; the Makefile `include`s it, the workflows read
it with `grep '^NAME=' … | cut -d= -f2-`.

```
SENTRY_ORG=christopher-hondl
SENTRY_HOST=https://us.sentry.io
SENTRY_PROJECT_SERVER=statbotics-server
SENTRY_PROJECT_PAGES=statbotics-pages
SENTRY_DSN_SERVER=
SENTRY_DSN_PAGES=
SENTRY_REPORT_SHARE=1
SENTRY_CRON_MONITOR=location-tables
R2_PRIVATE_BUCKET=statbotics-private
SITE_ARCHIVE=gs://statbotics-staging-site/site-builds
SITE_ARCHIVE_ALSO=r2://statbotics-private/site-builds
```

Step 0 writes it with the two DSNs empty; `make sentry-setup` fills them (section 7.4) and the
coordinator commits the file. U8 changes the two archive lines in the failing ship (6.2). A
rig command that needs a DSN and finds it empty fails naming it.

## 2. The private bucket

R2 bucket `statbotics-private`, no public address, no custom domain. Keys:

| Key | Written by | Shape |
|---|---|---|
| `failures/{source}.json` | the server (`src/failures`) | 3.2 |
| `failures/_started.json` | `failure_check.py --init`, at every ship, only if absent | `{"schema": 1, "started": ISO}` |
| `failures/pause.json` | `make pause-cron`, `make reprocess-year` (written), `make resume-cron` (deleted) | `{"schema": 1, "until": ISO, "by": "pause-cron" \| "reprocess-year", "written": ISO}` |
| `failures/_alerted.json` | the server's failure check | `{"schema": 1, "alerted": {"{source}:{reason}": ISO}}` |
| `evidence/tba/{YYYY-MM-DD UTC}/{path}.{sha256 first 12}.json` | the server (U3) | F2.5: `{"status", "body", "headers": {"content-type", "etag", "date", "cache-control"}}`; `{path}` is TBA's path with its leading `/` dropped, `/` kept |
| `site-builds/builds.json`, `site-builds/files/{encoded path}` | `site_static.py` | as today's Google archive (section 6.2) |

ISO times are UTC, `YYYY-MM-DDTHH:MM:SSZ`. An evidence object's season is the year of the
first event key (`\d{4}[a-z0-9]+`) or `{year}` segment in its path, else the year of its date;
the blob collection deletes it once that season is not a live season.

**The server's client** (step 0, in `backend/src/google/site_store.py`):

```python
def private() -> FakeMirror | R2Mirror     # production: R2Mirror on settings.required("R2_PRIVATE_BUCKET")
                                           # with the R2 key the server holds; local and tests: PRIVATE_FAKE
PRIVATE_FAKE: FakeMirror                    # reset for every test by the conftest
PRIVATE_CACHE = "private, max-age=0"
```

It uses the existing `put(key, data, cache_control, content_type, if_match=, if_none_match=)`,
`get_tagged(key)`, `delete(keys)`, `list(prefix)`; a lost condition raises `RecordConflict`.

**The rig's client** (`docs/superpowers/rig/deploy/r2_api.py`, standard library, U6a): Cloudflare's
object interface with `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and
`POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`; each missing variable fails naming it.

```python
class R2Api:
    def __init__(self, bucket: str, token: str, account: str, opener=urllib.request.urlopen,
                 timeout_s: float = 30): ...
    def get(self, key: str) -> bytes | None          # None on 404, raises on anything else
    def put(self, key: str, data: bytes, content_type: str = "application/json") -> None
    def delete(self, key: str) -> None
    def list(self, prefix: str) -> list[str]
    def put_many(self, items: list[tuple[str, bytes]], workers: int = 8) -> None
    def bucket_exists(self) -> bool
    def create_bucket(self) -> None                  # no public address, no domain
```

`python3 r2_api.py --probe BUCKET` puts, reads, lists and deletes `calibration/probe.json` and
prints each answer's status and headers (no body, no token).

## 3. The failure record

### 3.1 `backend/src/failures/sources.json` (step 0 writes it)

```json
{"sources": [
  {"name": "tick", "job": "statbotics-update", "schedule": "*/5 * * * *",
   "route": "/v3/site/update_curr_year", "deadline_s": 1800,
   "late": {"rule": "no-finish", "minutes": 15}, "visible": {"minutes": 15}},
  {"name": "cycle-current", "job": null,
   "late": {"rule": "change-seen", "minutes": 20}, "visible": {"minutes": 60}},
  {"name": "cycle-trailing", "job": null,
   "late": {"rule": "change-seen", "minutes": 20}, "visible": {"minutes": 60}},
  {"name": "job-blob-collection", "job": "statbotics-gc", "schedule": "30 4 * * *",
   "route": "/v3/data/gc_blobs", "deadline_s": 1800,
   "late": {"rule": "no-finish", "minutes": 1560}, "visible": {"minutes": 1560}},
  {"name": "job-tba-sweep", "job": "statbotics-tba-sweep", "schedule": "30 5 * * *",
   "route": "/v3/data/revalidate_tba", "deadline_s": 1800,
   "late": {"rule": "no-finish", "minutes": 1560}, "visible": {"until": "season-reprocessed"}},
  {"name": "job-team-refresh", "job": "statbotics-refresh-teams", "schedule": "30 6 * * *",
   "route": "/v3/data/refresh_teams", "deadline_s": 1800,
   "late": {"rule": "no-finish", "minutes": 1560}, "visible": {"minutes": 1560}},
  {"name": "job-icon-update", "job": "statbotics-update-icons", "schedule": "30 7 * * *",
   "route": "/v3/data/update_icons", "deadline_s": 1800,
   "late": {"rule": "no-finish", "minutes": 1560}, "visible": {"minutes": 1560}},
  {"name": "job-reprocess", "job": null, "late": {"rule": "never"}, "visible": {"counted": false}}
]}
```

`render-failed` keeps its own rule (visible until that file builds); `tba-unavailable` and
`tba-limited` notes are dropped 7 days after they last occurred. A run "not finished" is a
start with no finish within the source's `late.minutes` (cycles: 20). A `job-tba-sweep`
failure whose subject is a season stays visible until a `job-tba-sweep` or `job-reprocess`
object's `last_ok_by_season[season]` is later than the failure's `last`.

### 3.2 `failures/{source}.json`

```json
{"schema": 1, "source": "tick",
 "last_started": "2026-12-16T03:05:00Z", "last_finished": "2026-12-16T03:05:41Z",
 "last_ok_by_season": {"2025": "2026-12-16T05:41:00Z"},
 "change_seen": {"2027": "2026-12-16T03:05:12Z"},
 "failures": [{"kind": "write-failed", "subject": "event/2027casf",
               "first": "…Z", "last": "…Z", "count": 3}],
 "notes": [{"kind": "tba-limited", "subject": "2027casf", "first": "…Z", "last": "…Z", "count": 1}]}
```

`change_seen` is present only in `tick.json`; `last_ok_by_season` only for runs given a
`season`. An entry is keyed by `(kind, subject)`; `subject` is `null` or matches one of
`SUBJECT_PATTERNS` (3.3). A reader ignores unknown keys, sources and kinds; a missing required
key or another `schema` is `record-unreadable`.

### 3.3 `backend/src/failures/__init__.py`

```python
KINDS_FAILURE = ("read-failed", "write-failed", "render-failed", "snapshot-unreadable",
                 "live-copy-behind", "health-check-failed", "tba-rejected", "tba-unreadable",
                 "run-failed")
KINDS_NOTE = ("snapshot-absent", "snapshot-refused", "tba-unavailable", "tba-limited",
              "evidence-refused")
REASONS = ("late", "failed", "not-finished", "record-unreadable")
SUBJECT_PATTERNS = (r"\d{4}", r"\d{4}[a-z0-9]+", r"[a-z_]+(/[A-Za-z0-9_.=\-]+)*")
SOURCES: dict[str, Source]                     # loaded from sources.json at import
RETRY_WAIT_S: float = 1.0                      # tests set 0
def now() -> datetime                          # the clock; tests replace it

@dataclass(frozen=True)
class Source: name: str; job: str | None; schedule: str | None; route: str | None
              deadline_s: int | None; late: dict; visible: dict

def run(source: str, *, long: bool = False, season: int | None = None) -> ContextManager[Run]
class Run:
    def fail(self, kind: str, subject: str | None = None) -> None   # kind in KINDS_FAILURE
    def note(self, kind: str, subject: str | None = None) -> None   # kind in KINDS_NOTE
    def clear(self, kind: str, subject: str | None = None) -> None  # a readable answer clears
                                                                     # tba-unreadable for its event
    failed: bool                                                     # a failure recorded in this run
def current() -> Run                           # the Run of this thread; raises outside a run
def change_seen(season: int) -> None           # inside the tick's run; written with its end write
def verdict(now: datetime, since: datetime | None = None) -> Verdict   # never raises
def public_record() -> dict                    # /info FAILURES; never raises
class RecordUnwritable(Exception): ...

@dataclass(frozen=True)
class Item: source: str; reason: str; kind: str | None; subject: str | None; at: str | None
@dataclass(frozen=True)
class Verdict: ok: bool; failing: tuple[Item, ...]; standing: tuple[Item, ...]
               paused_until: str | None; checked: str
```

**What a run writes.**

- `long=True` writes `last_started` at entry.
- On **every** exit the failures and notes gathered so far are written, in one conditional
  write. `last_finished`, and `last_ok_by_season[season]` when a season was given and no
  failure was recorded, are written only on a **normal** exit.
- An exception that escapes the run is recorded as `run-failed` with the run's season (or
  `null`) as subject, sent to Sentry as one error (5.1, capped like a route error), and
  re-raised. If the record write then fails, the run's own exception stays the one raised.
- A normal exit whose record write fails raises `RecordUnwritable`.
- A `run` entered while this thread is already in a run **joins** it: its `fail`, `note` and
  `clear` go to the outer run, it writes nothing of its own, its `season` is ignored.

**Which run each entry point is.** The handler enters the run; a call that skips because
`PIPELINE_LOCK` is held tries the lock before entering, so a busy skip writes nothing.

| Entry point | Source | `long` | `season` |
|---|---|---|---|
| `GET /v3/site/update_curr_year` (the gate) and the ping route | `tick` | no | — |
| the gate's background cycle, `GET /v3/data/update_curr_year`, `/update_curr_year_debug`, `/reset_curr_year` (the chain thread's call included), `/reset_all_years` | `cycle-current` | yes | — |
| `update_trailing_year` (route and background), `close_trailing_year` | `cycle-trailing` | yes | — |
| `/v3/data/gc_blobs` | `job-blob-collection` | yes | — |
| `/v3/data/revalidate_tba` | `job-tba-sweep` | yes | the season it revalidates, once known |
| `/v3/data/refresh_teams` | `job-team-refresh` | yes | — |
| `/v3/data/update_icons` | `job-icon-update` | yes | — |
| `data_main.reprocess_year(year)` (the job's driver; joins the sweep's run when called from it) | `job-reprocess` | yes | `year` |

`reprocess_year` calls `failures.sentry.init()` before entering its run; the Makefile's
`REPROCESS_DRIVER` line is unchanged. A route answers 5xx when its run's `failed` is true or
an exception escaped; notes never make it 5xx. The kind each of F4.5's five cases records:
the store, TBA or live-copy kind of what failed, else `run-failed`.

**Writes.** A write is conditional on the ETag read (`if_none_match=True` when absent). On
`RecordConflict` the writer re-reads and re-applies only its own change, up to 5 tries
`RETRY_WAIT_S` apart; then `RecordUnwritable`. No object is written twice in one second by
one process.

**Test hook** (step 0, kept working by U1): `failures.OBSERVED: list[tuple[str, str, str | None, str | None]]`
receives `(source, "start", None, None)` at every run's entry (joined runs included) and
`(source, "fail" | "note" | "clear", kind, subject)` on every call (an exception escaping a run
appears as `(source, "fail", "run-failed", str(season) or None)`); the conftest fixture
`failures_seen` returns it emptied per test. Units other than U1 assert on this list and never
on the stored objects.

## 4. The failure check and `/info`

`GET /v3/data/failures?since=<ISO>` is served by `backend/src/failures/route.py`
(`router = APIRouter()`, a plain `def` handler, mounted by `main.py` at `/v3/data`). It answers
200 when `failing` is empty, else 503, with:

```json
{"ok": false, "checked": "2026-12-16T03:10:00Z", "since": "2026-12-16T02:58:00Z",
 "release": "<40 hex>", "paused_until": null,
 "failing":  [{"source": "tick", "reason": "late", "kind": null, "subject": null, "at": "…Z"}],
 "standing": [{"source": "job-icon-update", "reason": "failed", "kind": "write-failed",
               "subject": "icons/2027/0", "at": "…Z"}]}
```

`since` absent means nothing is standing. `/info` gains `"RELEASE_COMMIT": "<40 hex>"` and
`"FAILURES": {source: {"last_started", "last_finished", "last_ok_by_season", "failures": [...],
"notes": [...]}}` (the record's public part, `change_seen` left out), and loses
`SEED_INCOMPLETE`, `PUBLISH_SKIPPED`, `PARTIAL_SKIPPED`, `HOME_FILES_ERROR`,
`LIVE_COPIES_ERROR`, `INVARIANTS`, `R2_MIRROR` (step 0 removes those seven lines and their
assertions, section 12). Neither answer carries error text, a host name, a key, a header or a
query string.

## 5. Reporting to Sentry

### 5.1 The server: `backend/src/failures/sentry.py` (U1; `sentry-sdk` pinned in `backend/requirements.txt`)

```python
def init() -> None                              # idempotent; called by main.py at import and by
                                                # reprocess_year; no-op when SENTRY_DSN == ""
def error(exc: BaseException | None, message: str, *, source: str | None = None,
          kind: str | None = None, subject: str | None = None,
          extra: dict | None = None) -> None
def log(message: str, *, source=None, kind=None, subject=None) -> None   # a Sentry log line
def route_error(exc: BaseException) -> None     # capped: SENTRY_ERRORS_PER_DAY per distinct
                                                # (type, message, top frame) per process per
                                                # UTC day; past the cap, a log line
SENDER: Callable[[dict], None]                  # tests replace it; conftest fixture sentry_sent
# python -m src.failures.sentry --test           sends one error titled "server test error"
```

`init` passes `release=RELEASE_COMMIT`, `send_default_pii=False`,
`include_local_variables=False`. Every event carries tags `source`, `kind`, `subject` when
given. `before_send` drops `request` except its path, drops `user`, and replaces in every
string any value of `TBA_AUTH_KEY`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and any
`*.r2.cloudflarestorage.com` host with `[removed]`. A send that fails or times out is printed
and dropped. `Run.fail` sends `error` when its `(kind, subject)` was not in the stored object
and `log` otherwise; `Run.note` always `log`. A new `render-failed` is a `log` at once, and
the run's end sends one `error` per fault (error type and the line it was raised at) with
`extra={"count", "sample"}` (five subjects). One run sends at most `SENTRY_ERRORS_PER_RUN`
errors; past it a `log`, and at the run's end one `error` saying how many were held back. The failure check sends one `error` per
`{source}:{reason}` newly in `failing`, recorded in `failures/_alerted.json` (only the writer
that wins the conditional write sends); an entry leaves when its item leaves `failing`.

### 5.2 The rig: `docs/superpowers/rig/deploy/sentry_report.py` (standard library, U6a)

```
python3 sentry_report.py error --dsn DSN --release COMMIT --title TEXT [--tag k=v ...] [--file LINES_FILE]
python3 sentry_report.py run --dsn DSN --release COMMIT --step NAME -- COMMAND ARGS...
python3 sentry_report.py checkin --dsn DSN --monitor SLUG --status in_progress|ok|error
python3 sentry_report.py test --dsn DSN --release COMMIT     # one error titled "rig test error"
```

`run` runs the command, passes its output through, and on a non-zero exit sends one error
(title `ship step failed: NAME`, the last 50 lines with the values of `TBA_AUTH_KEY`,
`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` and `SENTRY_AUTH_TOKEN` replaced by `[removed]`) and
exits with the command's code. `error` posts an envelope to `{host}/api/{project}/envelope/`;
`checkin` calls `{host}/api/{project}/cron/{slug}/{public key}/?status=…`. A refused, failed or
timed-out send prints `sentry: not sent: …` and never changes the exit code. Functions:
`parse_dsn(dsn) -> Dsn`, `envelope(event: dict, dsn) -> bytes`,
`send(url, body, opener=urllib.request.urlopen, timeout_s=10.0)`.

### 5.3 The workflows

Every file under `.github/workflows/` ends each job with exactly this step:

```yaml
      - name: Report a failed run to Sentry
        if: failure()
        run: >-
          python3 docs/superpowers/rig/deploy/sentry_report.py error
          --dsn "$(grep '^SENTRY_DSN_SERVER=' docs/superpowers/rig/deploy/ship.env | cut -d= -f2-)"
          --release "${{ github.sha }}" --title "workflow failed: ${{ github.workflow }}"
          --tag "run=${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}"
          --tag "job=${{ github.job }}"
```

A job without `actions/checkout` gets it as its first step. The location workflow checks in
`in_progress` in the first step after `actions/checkout` and `ok` in the step before the
report step; its test step has `env: PROD: "False"`. No workflow names a secret containing
`SENTRY`.

### 5.4 The pages: `frontend/src/api/errorReports.ts` (U5-S; `@sentry/browser`, exact version, added at step 0)

```ts
export const KEEPER_MAX_BYTES = 400;
export function keeperScript(): string;   // inline, in _document.tsx's head before the early-read
                                          // script: pushes uncaught errors and rejections to
                                          // window.__statbotics_errors
export function reportStatusLine(path: string, httpStatus: number | null): void;  // keeps it until started
export function startErrorReports(): void; // called by _app.tsx after the window's load event
                                          // and the next idle callback; imports @sentry/browser
                                          // dynamically and sends what was kept
```

Rules: release = `RELEASE_COMMIT`; `sendDefaultPii: false`; no `user`, no cookie, request
headers removed; a status line is `captureMessage("status line: " + path, "error")` with tags
`path`, `status` (`network` when null) and fingerprint `["status-line", path, status]`. A
browser reports when its draw, kept in localStorage `statbotics.errors.v1:draw` (a number in
[0, 1), drawn once; drawn per page load when storage is blocked), is below
`SENTRY_REPORT_SHARE`. At most one report per fingerprint per UTC day (localStorage
`statbotics.errors.v1:sent`, a map fingerprint → day) and 5 per page load.

`Fetched` (`frontend/src/api/core/fetched.ts`, step 0, types only): `missing` gains
`httpStatus?: number | null` (set by U5-S where an answer arrives); `ok` gains
`storedAt?: number` (set by U5-F when a stored copy is served after a failed read).
`DataStatus` calls `reportStatusLine` once per shown status line.

`guards.test.mjs` keeps `errorReports.ts` the only file naming Sentry's address and
`utils.tsx` (the robot photo helper) the only file naming The Blue Alliance's address.

## 6. Releases

### 6.1 The commit

`make ship` reads `RELEASE := $(shell git -C $(DEPLOY_DIR) rev-parse HEAD)` once. The server
gets it as `RELEASE_COMMIT` from the roll; the export as `RELEASE_COMMIT`. Every page's HTML
has `<meta name="statbotics-release" content="<40 hex>">`, and the footer ends with
`Release <first 12>` in a `<span class="text-xs">`.

### 6.2 `builds.json` and the archive

Each entry keeps today's fields and gains `"commit": "<40 hex>"` and `"live_at": ISO`, written
by `site_static.py shipped`. Python names other scripts import (U6a writes them; U6b's
`ship_check.py` uses `open_archive`):

```python
def open_archive(url: str) -> Archive      # gs://BUCKET/site-builds (gcloud storage, as today)
                                           # or r2://statbotics-private/site-builds (r2_api.R2Api)
class Archive:
    def read_builds(self) -> list[dict]
    def write_builds(self, builds: list[dict]) -> None
    def list_files(self) -> list[str]
    def put_files(self, out_dir: str, paths: list[str]) -> None
    def get_files(self, paths: list[str], dest: str) -> None
```

Command line: `stage`, `shipped` (today's), each with `--archive URL [--write-also URL]`;
`copy --from URL --to URL` (copies every file the destination lacks, then `builds.json` last;
safe to run again); `list --archive URL` (prints `id commit live_at` per retained build, oldest
first, the same format for both kinds, so two listings compare with `diff`).

| Ship | `SITE_ARCHIVE` (read and written) | `SITE_ARCHIVE_ALSO` |
|---|---|---|
| seeing | `gs://statbotics-staging-site/site-builds` | `r2://statbotics-private/site-builds` |
| failing | `r2://statbotics-private/site-builds` | `gs://statbotics-staging-site/site-builds` |
| one-address and after | `r2://statbotics-private/site-builds` | empty |

## 7. The rig's commands

### 7.1 Make targets

All in `docs/superpowers/rig/deploy/Makefile`; U6a writes every recipe in the seeing ship,
U8 changes the file in the failing ship (after its rebase, section 11).

| Target | Does | Script by |
|---|---|---|
| `ship` | 7.2 | U6a |
| `failure-check` | `failure_check.py --url https://$(API_DOMAIN)` | U6a |
| `run-job SOURCE=…` | `gcloud scheduler jobs run <the source's job from sources.json> --location us-central1`; refuses a source without a job | U6a |
| `private-bucket` | creates `statbotics-private` if absent, prints `exists` or `created` | U6a |
| `private-bucket-check` | reads the server's R2 key from Secret Manager into one process's environment (never printed), puts, reads and deletes `failures/_probe.json` in the private bucket | U6a |
| `archive-copy` | `site_static.py copy --from $(SITE_ARCHIVE) --to $(SITE_ARCHIVE_ALSO)` | U6a |
| `archive-compare` | `site_static.py list` of both archives and `diff`; exit 1 on a difference | U6a |
| `schedule` | `deploy.sh scheduler`: creates or updates the five jobs from `sources.json`, each on the server's `run.app` address, deadline 1800 s, no retries | U6a |
| `pause-cron [HOURS=6]`, `resume-cron` | job names from `sources.json`; write or delete `failures/pause.json` | U6a |
| `reprocess-year` | writes a 1-hour window; the job gets `--list job`'s settings; resumes and deletes the window on every exit (`trap … EXIT`) | U6a |
| `sentry-setup` | `sentry_setup.py setup --failure-check-url $$(gcloud run services describe …)/v3/data/failures` | U6c |
| `sentry-usage` | `sentry_setup.py usage`: the month's accepted errors per project, of 5,000 | U6c |
| `sentry-recent [MIN=60]` | `sentry_setup.py recent --minutes MIN`: issue title, project, release, last seen | U6c |
| `sentry-test` | one test error from the server (a one-off Cloud Run job from `:latest` with `--list job`'s settings plus `RELEASE_COMMIT` and `SENTRY_DSN`, running `python -m src.failures.sentry --test`, deleted after) and one from the rig (`sentry_report.py test`) | U6a |
| `proxy-logs-export` | `proxy_logs.py`: turns on the proxy Worker's log export to the server project and changes nothing else of the Worker | U6c |
| `icons-compare` | `icons_compare.py`: Google's `icons/` MD5s against the site bucket's ETags; prints `N of M match` | U6b |
| `health-check-live` | `uv run … python scripts/check_health.py` with ADC and `GCS_BUCKET`: every health check over the live seasons' snapshots, read-only | U1 |
| `check-prepared`, `ship-check` | today's recipes with 7.3's flags; `--archive $(SITE_ARCHIVE)` | U6b |
| `test-deploy` | seeing ship: `unittest discover` over `rig/deploy`; failing ship: also over `rig/smoke` and `rig/verify` (U8) | U6a, U8 |
| `unversioned-delete` | `unversioned_delete.py`: prints the count of paths `manifest.json` lists as unversioned copies, deletes exactly those | U8 |

Removed: `mirror-env`, `mirror-copy`, `job-mirror-check` (U6a, seeing); `site-route`,
`site-route-back`, `build-web`, `deploy-web`, `WEB_SERVICE`, `IMAGE_WEB` (U8, failing);
`site-route-show` (after the decommissioning).

### 7.2 `make ship`

One recipe under `set -o pipefail`, its whole output teed to a new ship log. Each step wrapped
in `sentry_report.py run --step NAME`, in this order: `settings-check` (`settings_check.py`: the
live service's setting names, read-only, against `python3 -m src.settings --list service`;
refuses naming each missing), `build-api`, `export-site` (with `RELEASE_COMMIT`,
`SENTRY_DSN=$(SENTRY_DSN_PAGES)`, `SENTRY_REPORT_SHARE`), `$(WRANGLER) --version`, `roll`
(`gcloud run services update $(API_SERVICE) --image … --update-env-vars` with exactly the
names `--list roll` prints: `RELEASE_COMMIT=$(RELEASE)`, `SENTRY_DSN=$(SENTRY_DSN_SERVER)`,
`R2_PRIVATE_BUCKET=$(R2_PRIVATE_BUCKET)`), `upload` (stage, `wrangler deploy`, shipped, with
`$(SITE_ARCHIVE)` and `$(SITE_ARCHIVE_ALSO)`). Then `ship: live in N s` and, over 300 s,
`ship: finding: over 5 minutes to live`. Then `failure_check.py --init` (writes only if absent)
and the second part: `ship-check --commit $(RELEASE)`, `check-prepared`,
`failure_check.py --since <ship start>`; each runs even when an earlier one failed. The last
line is `ship: ok` or `ship: failed (<names of the failed steps or checks>)`, and the exit
status is non-zero exactly when it is `failed`.

### 7.3 Script command lines

- `failure_check.py --url URL [--since ISO] [--init] [--ran-since ISO [--sources a,b,…]]`:
  three tries of up to 30 s (`--try-timeout` in tests); prints one line per failing or standing
  item; `--ran-since` exits 0 only when every named source (default: every source with a `job`)
  has `last_finished` after that time, printing each source's `last_finished`. Last line
  `failure-check: ok` or `failure-check: N failing`.
- `ship_check.py … [--commit HEX]`: with `--commit`, `/info RELEASE_COMMIT` and a page's
  `statbotics-release` meta must equal it; without, prints `commit: not asked`. The previous
  build is read through `site_static.open_archive(--archive)`. The Worker rule reads
  Cloudflare's routes and scripts; no wait.
- `check_prepared.py …`: last line `check-prepared: ok (N files)` or `check-prepared: N misses`.
- `check_health.py [--years Y,…]`: one line per failing check, `health: ok` or `health: N failing`.
- `sentry_setup.py setup|usage|recent [--failure-check-url URL] [--minutes N]`: reads
  `SENTRY_AUTH_TOKEN` (fails naming it when absent) and the rig settings file; never prints
  or writes the token.

### 7.4 What `sentry_setup.py setup` makes

Projects `statbotics-server` (platform `python`) and `statbotics-pages` (`javascript`), each
with `scrubIPAddresses: true` and spike protection on; on `statbotics-pages` the inbound
filters `web-crawlers`, `browser-extensions`, `legacy-browsers`. The cron monitor
`location-tables`: crontab `17 14 * * 1` UTC, check-in margin 30 min, max runtime 30 min, in
`statbotics-server`. The uptime monitor (a detector), only when the failure check answers 200
or 503: URL from `--failure-check-url`, interval 5 min, timeout 30 s, alert after 2 failures,
recovery after 1. Alerts (workflows): mail to the organisation's one member on a new issue in
either project and on either monitor. It writes the two DSNs into the rig settings file. It
prints `found`, `created`, `changed` per item and exits 1 naming each item Sentry refused.

## 8. The allowed-fallbacks list

`backend/tests/data/allowed_fallbacks.json`: `{"entries": [...]}`, one entry per line, sorted
by `file`, then `function`, then `snippet`. Fields:

- `kept`: `status`, `file`, `function`, `snippet`, `kind` (`handler`, `default`, `env`),
  `condition`, `visible`, `test` (`path::name`), `decided_in` (spec path with anchor).
- `baseline` (until round 3): `status`, `file`, `function`, `snippet`, `kind`.
- `unfixed` (M27's three frontend sites): `status`, `file`, `function`, `snippet`, `kind`,
  `item`, `decided_in`.

`snippet` is the flagged line with whitespace collapsed. The robot photo helper's catch is
`kept`, decided in the requirements' F13.6. The Python guard
(`backend/tests/test_allowed_fallbacks.py`) owns entries whose `file` ends in `.py`; the
frontend guard (`frontend/tests/fallbacks.test.mjs`) the rest. Each pins
`PINNED = {"kept": n, "baseline": n, "unfixed": n}` for its own entries. A unit edits only
entries whose `file` it owns and **does not edit the pins**: it reports its counts, and the
coordinator sets the pins at each merge.

## 9. The declared list's `for_each`

`backend/tests/data/prepared_files.json` entries may carry `"for_each": "listed_team"` or
`"listed_event"`: the file exists for every team in `teams/all`, or every event in
`events/all`, of each published season. `test_declared_list.py`, the rehearsal and
check-prepared read it.

## 10. Fakes and fixtures

Each fake marks, in a `SEEN` and a `BELIEVED` list at its top, which of its behaviours were
observed from the real system (with the date and the calibration file) and which are taken
from documentation. The believed ones are the first suspects when production disagrees.

| Outside system | Fake | Exists today | Written or extended by |
|---|---|---|---|
| Sentry, from the server | `failures.sentry.SENDER` replaced; fixture `sentry_sent` (list of event dicts) | no | step 0 (fixture), U1 |
| Sentry, from the rig and workflows | `opener` argument of `sentry_report.send`, a recorder, with refusal and timeout switches | no | U6a |
| Sentry's interface (setup, usage, recent) | `FakeSentry` in `test_sentry_setup.py`, built from `rig/deploy/testdata/sentry/*.json`, with a refusal switch | no | U6c |
| Sentry, from the pages | `errorReports.test.mjs` injects the transport; the page suite's `tests/pages/fakeSentry.mjs` on port 6246 records envelopes | no | U5-S |
| Cloudflare R2, server side | `site_store.FakeMirror` (`FAKE`, and `PRIVATE_FAKE`) | yes (site bucket) | step 0 (`PRIVATE_FAKE`, fixture `private`) |
| Cloudflare R2 and Workers, rig side | `opener` of `R2Api`, built from `rig/deploy/testdata/r2/*.json`; `test_ship_target.py`'s fake `gcloud`, `wrangler`, `curl` on `PATH` | no | U6a, U6b, U6c, U8 |
| Google's storage | `backend/tests/fake_gcs.py`; the rig's fake `gcloud` | yes | U2-S, U2-F |
| TBA | `backend/tests/fake_tba.py`, gains `status(path, code)` and `timeout(path)` | yes (bodies only) | U3 |
| GitHub | none needed: `test_workflows.py` reads the workflow files | — | U6c |
| Cloud Run, Cloud Scheduler | FastAPI's test client; the rig's fake `gcloud` | yes / no | U1, U4, U6a |

Fixtures in `backend/tests/conftest.py` (step 0; owner U1 afterwards): the `PROD` line of
1.1; `sentry_sent`, `failures_seen`, `private`; an autouse reset of `PRIVATE_FAKE`,
`OBSERVED`, the route-error cap; and a default `SENDER` that keeps what it is given in a list
no test reads. Nothing reaches Sentry in a test because the local `SENTRY_DSN` is empty (1.1).

### 10.1 The calibration (coordinator, before step 0, and again after `make sentry-setup`)

Read-only calls with the tokens in the environment, never printed, each answer saved with any
name, address or mail of a person replaced by a placeholder:

- Sentry, at `https://us.sentry.io/api/0/`: the organisation, its members, projects, a
  project's keys and filters, detectors, workflows, monitors, and the month's stats, to
  `docs/superpowers/rig/deploy/testdata/sentry/<call>.json`.
- Cloudflare: the R2 bucket list, an object list of `statbotics-site` under `icons/2027/`
  (two keys), one object's headers, to `docs/superpowers/rig/deploy/testdata/r2/<call>.json`.

After `make sentry-setup` and `make private-bucket` the calibration runs again for the write
answers (the setup's own answers, `python3 r2_api.py --probe statbotics-private`); the fakes
and their tests are corrected to match before the seeing ship.

## 11. File ownership

The seeing ship's units and three of the failing ship's units are built at the same time,
from the commit after U7. One owner per file across all of them, except where the table says
a failing-ship unit is rebased.

| Ship | Unit | Starts | Owns |
|---|---|---|---|
| — | step 0 | first | root `.gitignore` (adds `docs/superpowers/rig/deploy/ship-logs/`), and section 12 |
| before | U7 | after step 0, alone | `backend/tests/data/allowed_fallbacks.json` (shared afterwards per section 8), `backend/tests/test_allowed_fallbacks.py`, `frontend/tests/fallbacks.test.mjs`, `backend/tests/test_documents.py`, `backend/tests/data/prepared_files.json`, `backend/tests/test_declared_list.py`, root `CLAUDE.md`, `backend/CLAUDE.md` (F9.1; U1 takes it once U7 has landed) |
| seeing | U1 | after U7 | `backend/src/failures/**` except `sources.json`, `backend/main.py`, `backend/src/data/{invariants,invariants_event}.py`, `backend/scripts/check_health.py`, `backend/requirements.txt`, `backend/pyproject.toml`, `backend/tests/conftest.py`, `test_failures.py`, `test_failure_route.py`, `test_sentry_server.py`, `test_info_and_api_page.py`, `test_invariants.py`, `test_check_health.py`, `backend/CLAUDE.md`, `docs/superpowers/rig/DATA-REFRESH.md` |
| seeing | U4 | after U7 | `backend/src/settings.py`, `backend/src/constants.py`, `backend/Dockerfile`, `test_settings.py`, `test_startup.py` |
| seeing | U3 | after U7 | `backend/src/tba/**`, `backend/src/data/tba.py`, `backend/tests/fake_tba.py`, `backend/scripts/make_location_tables.py`, `backend/src/data/locations/**`, `test_tba_fetch.py`, `test_offseason_ingest.py`, `test_tba_evidence.py`, `test_locations.py`, `test_location_tables.py` |
| seeing | U2-S | after U7 | `backend/src/google/**` except `icons.py` and the step-0 client lines, `backend/src/site/{home,noteworthy,freshness}.py`, `backend/src/data/{main,router,sweep,teams}.py`, `backend/src/db_duckdb/main.py`, `backend/src/utils/**`, `backend/tests/fake_gcs.py`, `test_rollover_rehearsal.py`, `test_route_failures.py`, `test_refresh_cadence.py`, `test_tba_sweep.py`, `test_gc.py`, `test_team_lifecycle.py`, `test_snapshot_format.py`, `test_ping.py`, `test_home_files.py`, `test_live_copies.py`, `test_hist_blobs.py`, `test_trailing_gate.py`, `test_site_store.py` |
| seeing | U5-S | after U7 | `frontend/**` except `frontend/tests/fallbacks.test.mjs`, `frontend/Dockerfile`, the `start` script |
| seeing | U6a | after U7 | `rig/deploy/{Makefile,deploy.sh,site_static.py,failure_check.py,r2_api.py,sentry_report.py,settings_check.py,DEPLOY.md}` and their tests, `test_ship_target.py`, `test_rig_documents.py`, `rig/deploy/testdata/r2/**`, `backend/scripts/copy_gcs_to_r2.py` and `backend/tests/test_copy_gcs_to_r2.py` (deleted) |
| seeing | U6b | after U7 | `rig/deploy/{ship_check,check_prepared,icons_compare}.py` and their tests |
| seeing | U6c | after U7 | `rig/deploy/{sentry_setup,proxy_logs}.py`, `test_sentry_setup.py`, `test_proxy_logs.py`, `test_workflows.py`, `rig/deploy/testdata/sentry/**`, `.github/workflows/**` |
| failing | U2-I | after U7 | `backend/src/google/icons.py`, `backend/src/data/avatars.py`, `test_team_icons.py`, `test_icon_sheets.py` (no seeing-ship unit edits them) |
| failing | U8 | after U7 | disjoint: `backend/src/site/{event,match,team,team_year,router}.py` (route handlers only; the `_read_*` builders other tests import stay), `test_site_routes.py`, `rig/deploy/{site_route.py,artifact-cleanup-policy.json,unversioned_delete.py}`, `test_retirement.py`, `rig/smoke/**`, `rig/verify/**`, `frontend/Dockerfile`, the `start` script of `frontend/package.json` (a line no other unit edits); **after its rebase**: `rig/deploy/{Makefile,deploy.sh,ship.env (archive lines),DEPLOY.md}`, `DATA-REFRESH.md`, `STAGING.md`, `BILLING.md`, root, backend and frontend `CLAUDE.md`, `test_documents.py` |
| failing | U5-F | after U7 | `frontend/**` as U5-S: **rebased** onto the seeing ship by the coordinator |
| failing | U2-F | after U2-S merged into `build/no-fallbacks` | U2-S's files (stacked on U2-S), `backend/scripts/check_shims.py`, `test_check_shims.py`, `test_publish_failures.py`, `test_duckdb_sync.py`, `test_team_blob_gate.py`, `test_noteworthy_render.py`, `test_manifest_integrity.py`, `test_mirror_publish.py` |
| one-address | U5-O | after the failing ship | `frontend/**` |
| one-address | U7-R3 | after the failing ship | every file with a `baseline` entry left after round 2 that U5-O does not own |
| when F3.3 allows | U8-C15 | then | the `team_to_events` lines of `backend/src/google/storage.py`, its entry in `prepared_files.json`, the tests naming it |

**Expected conflicts when the coordinator rebases the failing-ship units onto the merged
seeing ship:**

- U5-F: `frontend/src/components/DataStatus.tsx` (U5-S's report call, U5-F's not-updated line);
  `frontend/src/api/core/store.ts` and `reader.ts` (U5-S passes `httpStatus`, U5-F sets
  `storedAt` and the windows rule); `frontend/tests/pages/requests.test.mjs` (both append tests).
- U8: none in the files it owns before the rebase. Its second task (the Makefile's removed
  targets, `TEST_DEPLOY`, `deploy.sh`'s removed steps and the two new ones, the archive lines
  of `ship.env`, the documents) is written after the rebase, on top of U6a's and U1's text.
- U2-I: none textually; the route's run around `avatars.update_icons(full)` is U2-S's and the
  name stays.
- U2-F: none; it is built on the seeing ship's branch.

All `rig/…` paths are under `docs/superpowers/`.

## 12. Step 0

The coordinator commits, on `build/no-fallbacks`, after the calibration (10.1) and before any
unit starts:

1. This page and the plan.
2. `backend/src/failures/{__init__,route,sentry}.py` with section 3.3's and 5.1's names, as
   working stubs: `run` keeps failures in memory, feeds `OBSERVED` and joins nested runs,
   `verdict` answers ok, `sentry.*` do nothing; `sources.json` exactly as 3.1.
3. `backend/src/settings.py` with section 1.1's names, `required` and `tunable` returning the
   environment value or the default (no production refusal yet), and the environment reads in
   `constants.py`, `google/storage.py`, `google/site_store.py`, `tba/main.py`, `tba/cache.py`,
   `db_duckdb/main.py` replaced by calls to it.
4. `site_store.private()`, `PRIVATE_FAKE`, `PRIVATE_CACHE`; the conftest lines of section 10.
5. `/info` without its seven old keys, and the assertions on them removed from
   `test_info_and_api_page.py` and `test_trailing_gate.py`.
6. `Fetched`'s two optional fields (5.4).
7. `sentry-sdk` in `backend/requirements.txt`; `@sentry/browser` with `yarn add --exact` in
   `frontend/package.json` and `yarn.lock`.
8. `docs/superpowers/rig/deploy/ship.env` (section 1.3, DSNs empty) and the root `.gitignore` line.

`make test` passes after step 0, as before it.
