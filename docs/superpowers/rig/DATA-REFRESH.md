# Data refresh & EPA computation — how and when

**Authoritative reference for one question: how does the mirror recompute EPA and
re-ingest TBA data, and what triggers it?** This describes the `cph-staging`
branch, which is **what production runs** — not `cph-master` (the minimal
upstream-fix line), which lacks the scheduler tick and the DuckDB/Parquet
serving stack (see [§7](#7-cph-master-vs-cph-staging)).

## 1. Design intent

> **Community round 1 (Thu 2026-12-10, owner choice 5).** The refresh does not
> depend on anyone viewing a page. The scheduler ticks every five minutes; a
> tick probes TBA **while an event of a live year is within its dates**, and
> **hourly otherwise**. No page triggers a refresh. Section 3(A) below says
> how.

- **While events are being played, their pages and the home page update
  within ~5 minutes** of TBA posting new schedules or results (plus the
  cycle's own length).
- **When no event is being played, the system refreshes once an hour or less.**
- **Both live years get these bounds.** A *live year* is `CURR_YEAR`, and the
  *trailing year* (`CURR_YEAR − 1`) while the *trailing window* is open: from
  the October rollover until **Dec 28 00:00 America/Los_Angeles** of the
  trailing year (Mon 2026-12-28 08:00 UTC for 2026). The previous season's
  offseason events run into December and must fill in exactly like an
  in-season event. The rule lives in
  [`backend/src/data/trailing.py`](../../../backend/src/data/trailing.py);
  the design is the
  [trailing-year refresh spec](../specs/2026-11-24-trailing-year-refresh-design.md).

Since the writer switch of Sun 2026-12-27 the match-day watcher delivers this in production
(§3); the rest of this section describes the tick, its way back.
Under the tick one trigger delivers this: the **five-minute scheduler tick**, whose cadence
rule lives in the gate (`probe_due` in `backend/src/data/router.py`). The
gate probes the current year and then the trailing year. There is no other
mechanism — no TBA webhook, no page ping, no frontend polling, no second
refresh scheduler. Beside the refresh,
Cloud Scheduler also runs daily side jobs that never recompute EPA: the TBA
sweep, `refresh_teams`, and the **avatar fetch** (`GET /v3/data/update_icons`,
scheduler job `statbotics-update-icons`, daily 07:30 UTC; by hand
`make update-icons`): it rewrites a live season's icon files, the trailing
season's before the current season's,
(`icons/{year}/{start}`) only where an avatar changed, with conditional TBA
requests and once a week a full fetch, and takes no pipeline lock, so it never
delays results. Past seasons' icon files are written at their reprocess.

## 2. How EPA is computed — one engine

Every trigger runs the same function: `process_year()` in
[`backend/src/data/main.py`](../../../backend/src/data/main.py). Its steps, in order:

1. `process_year_tba` — fetch teams, events, matches from TBA (etag-cached).
2. `process_year_avg` — year score averages.
3. `process_year_wins` — win/loss/tie records.
4. `process_year_epa` — the model: `calc.py` **sorts every current-year match by
   time and replays each one** through the EPA model; `agg.py` rolls match EPA up
   to event and year; `metrics.py` computes normalized EPA.
5. Publish, by kind of year, to the pipeline's store in GCS and, for what
   pages read, to R2 (§8). A store call that still fails after its retries
   stops the cycle there and is recorded with the file's path; the snapshot
   is always the cycle's last write, so a cycle that stops writes none and the
   next tick sees the same change and runs again (§8).
   - `CURR_YEAR`: compressed site blobs plus current-year Parquet in a single
     `manifest.json` write, then the snapshot.
   - The trailing year while the trailing window is open: the **trailing
     publish** — its site blobs and Parquet as versioned `v2/` objects in one
     manifest write, then its snapshot. No hist blob is ever written for a
     live year.
   - Any other (past) year: its Parquet, then `publish_past_year`, which
     publishes the site blobs under the year's **year epoch**
     (`hist/{e}/…`, see [Past years: year epochs](#past-years-year-epochs)).

**EPA is a full-season replay every cycle — O(season), not incremental.** The
`partial` and `tba_partial` flags change only *how much prior state is loaded*
(a snapshot resume versus a cold rebuild) and the *TBA fetch scope*, never the
EPA math. A partial cycle and a full cycle produce
the same ratings from the same data. (An incremental O(new-matches) design was
proposed in the [2026-04-11 spec](../specs/2026-04-11-duckdb-static-files-rearchitecture-design.md)
and **rejected** — see that file's superseded banner.)

**Offseason freeze.** Offseason matches (`EventType.OFFSEASON`: TBA type 99, year
≥ 2025, week 9) produce predictions but **never move EPA** — `template.py` sets
`skip_update = offseason_event or ...`. They are also excluded from W-L records
and noteworthy leaderboards. `2026isrtp` is overridden to `DISTRICT` via
`EVENT_TYPE_OVERRIDES` and *does* update EPA, as it was played during the season; The Blue
Alliance gives it no week, so its week is in `EVENT_WEEKS` (an event without one is dropped). So a recompute triggered for an
offseason event refreshes that event's schedule, scores, and predictions while
leaving every rating unchanged.

## 3. When it runs — the tick and the gate

The match-day watcher
(`backend/src/watcher/`, [its design](../specs/2026-12-23-match-day-watcher-design.md)),
which holds TBA's answers and computes the live seasons every 30 s with the same rating
code, writes production's data since the writer switch of Sun 2026-12-27
([the design](../specs/2026-12-24-watcher-in-production-design.md)): the setting
`DATA_WRITER` in `ship.env`, `tick` or `watcher`, which every `make ship` brings production
to, recorded in the switch record `watcher/writer_state.json` in the private bucket (absent,
it reads as a settled tick). `DATA_WRITER` is `watcher`: the production starter
`statbotics-watcher` runs the watcher in Cloudflare's containers while an event is in its
window, and on a day without play starts it when something changes at The Blue Alliance or a
request arrives; its nightly pass checks what was published. The tick, the gate and the
scheduler jobs described below are the way back ([DEPLOY.md](deploy/DEPLOY.md) §1, "The
writer switch"): their five scheduler jobs are paused and the server refuses every write
while the record names the watcher. The Makefile gives the server and every job
`WATCHER_RUNS` from it, `none` under `tick` and `starter` under `watcher`; under `starter`
every writing route answers `409 watcher-writes` and every writing job entry raises
`WatcherWrites`, writing nothing.

The automatic trigger calls the **gate**,
`GET /v3/site/update_curr_year`. It probes the current year, then the
trailing year, and schedules each heavy cycle as its own background
self-call:

```mermaid
flowchart TB
  cron["(A) five-minute tick<br/>statbotics-update"] --> due
  due{"probe due?<br/>event within its dates,<br/>or an hour since the last"}
  due -->|"no"| idle0["status: skipped, idle"]
  due -->|"yes"| gate
  gate["gate<br/>GET /v3/site/update_curr_year"] --> cy{"CURR_YEAR<br/>TBA changed?"}
  cy -->|"yes"| ucy["/v3/data/update_curr_year"]
  cy -->|"no"| skip["status: skipped"]
  gate --> ta{"trailing_gate_action"}
  ta -->|"full or partial"| uty["/v3/data/update_trailing_year"]
  ta -->|"close"| close["/v3/data/close_trailing_year"]
  ta -->|"null"| cp{"chain_pending?"}
  cp -->|"no"| idle["trailing: null"]
  cp -->|"yes"| reset["/v3/data/reset_curr_year"]
  uty -.->|"chain_pending"| reset
  close -.->|"chain_pending"| reset
```

**The self-calls go to the server's own address.** Each background self-call
(`/v3/data/update_curr_year`, `update_trailing_year`, `close_trailing_year`,
`reset_curr_year`) is a request to `BACKEND_URL`, which every ship's roll sets
to the service's own `run.app` address, with the user agent
`statbotics-pipeline/<release 12>`. So the calls reach the server whichever
Worker answers the API addresses: the API Worker answers them since the cutover
of Fri 2026-12-25 (the server on Cloudflare, phase 3;
[DEPLOY.md §3, "The routing switch"](deploy/DEPLOY.md#the-routing-switch)), and the pipeline's
paths are `404` there, and Cloud Scheduler and the rig's targets
call the same `run.app` address.

**The tick pays the row store's live debts.** After its probe, while it holds
the pipeline lock, each tick sends the row store the rows whose inputs changed
that the ledger of owed rows holds for the current season, the trailing season
while its window is open and the teams table, within one `ROW_STORE_SEND_BUDGET_S`
(the routing switch's send budget: 30 s while the API Worker answers API clients, as it
does since the cutover of Fri 2026-12-25, 15 s while the server does; DEPLOY.md §3, "The send budget"), its read of the tables included,
stopping at the first payment that fails.
Rows owed only because a release rebuilt them are paid by the season's next
publishes and the daily sweep, never by a tick; a tick that finds the lock held
pays nothing, and the debt's age keeps counting. A tick that scheduled a cycle pays
after the cycle, never ahead of it, inside a request of its own (`GET /v3/data/pay_owed`,
the tick's last call to the server, which answers when the payment has ended): work run
after a request's answer gets next to no processor at Cloud Run; a tick in the minute a daily job starts (04:30,
05:30, 06:30, 07:30 UTC) pays nothing, so the job finds the lock free. A live season's
or the teams table's rows whose inputs changed, owed longer than 15 minutes (three
ticks; subject `row_store/{year}/changed`), or any debt older than 26 h (a past
season's, which the daily sweep pays, or rows built again only for a release; subject
`row_store/{year}`), is the failure `row-store-owed` (§9;
[DEPLOY.md §3, "The row store"](deploy/DEPLOY.md#the-row-store)).

While the pipeline lock is held in the process (a trailing cycle, window
close, the sweep or a full current-year cycle is mid-publish), the gate
probes nothing and answers
`{"status": "skipped", "reason": "pipeline-busy", "trailing": null, "chain": false}`;
the next tick probes a settled baseline.

The current-year branch is unchanged: on a TBA change it backgrounds
`update_curr_year(partial=True, tba_partial=True)`, a full-season EPA replay
plus the GCS/Parquet publish. The response's `status` is `skipped` or
`backgrounded`. A current-season snapshot that is absent or refused (format,
schema or model fingerprint) is noted (`snapshot-absent`,
`snapshot-refused`) and the gate starts a full cycle of the season instead;
one whose download fails fails the tick, which answers 5xx and is recorded,
and the next tick tries again (§9). The
trailing branch adds a `trailing` field to every gate response — `"full"`,
`"partial"`, `"close"` or `null` — and is described under
[(C) The trailing year](#c-the-trailing-year--trailing-cycles). Every
response also carries `chain` (see
[The chained current-year re-render](#the-chained-current-year-re-render)).
A probe that raises (the current year's, the trailing year's or the chain's
manifest read) is recorded in the tick's run with the store's kind
(`read-failed`, `write-failed`, else `run-failed`) and the season, and stops
the tick: it answers 5xx with nothing scheduled, and the next tick probes
again. A tick whose own record write fails answers 500 and still starts the
cycles it scheduled.

### (A) Five-minute scheduler tick

Cloud Scheduler job `statbotics-update`, cron `*/5 * * * *` (created or
updated by `make schedule`, which runs `deploy.sh scheduler`), hits
`GET /v3/site/update_curr_year` (attempt deadline 1800s). Before probing,
the gate asks `probe_due`:

- **an event of a live year is within its dates**, by the browser's UTC
  fallback window (`start_date <= date(now + 14 h)` and
  `end_date >= date(now - 12 h)`, wide enough for every time zone), from the
  event lists of the snapshots the last probes read: probe on every tick;
- **an hour has passed** since the last probe in this process
  (`IDLE_PROBE_INTERVAL_S`, 57.5 min to absorb scheduler jitter): probe;
- a fresh process (nothing known yet): probe;
- the last tick stopped or recorded a failure, or a cycle stopped or failed
  (a current-season cycle, the chain, a trailing cycle or window close):
  probe, so the stopped work is tried again whole at the next tick. A fault
  that persists costs one probe per tick plus one re-run of the stopped
  cycle (ticks while it runs skip as busy), the load of a tick while an
  event is within its dates;
- otherwise answer `{"status": "skipped", "reason": "idle", "trailing": null,
  "chain": false}` without reading anything.

`make update-curr-year` sends `force=1`, which always probes. A probe that
finds nothing new still stamps the home page's live file (§8). (Companion
job `statbotics-gc`, daily 04:30 UTC, garbage-collects unreferenced blobs and
R2 team parts — it does not touch EPA.)

A five-minute refresh keeps the server busy about a third of the time on a
busy Saturday (spec, choice 5); what a weekend of it costs has not been
measured.

### The shared gate

`check_year_partial` ([`backend/src/data/tba.py`](../../../backend/src/data/tba.py))
does a cheap TBA check and returns a boolean — it fetches nothing into the DB
and computes no EPA. It checks the `{year}/events` list etag first, then, for each
non-completed event inside its event date window, the `/matches`, `/rankings`, and
`/alliances` etags. Finally it sweeps **dropped offseason candidates**: type-99
events on TBA that the quality filters kept out of the mirror, currently inside
their event date window, get their roster/schedule probed with **unconditional** GETs
(TBA etags are not content fingerprints — the 2026wvrox incident; see
`backend/CLAUDE.md` → offseason filters gotcha), and the gate escalates when one
would now pass the filters. If nothing changed, the gate returns `{"skipped"}`
and no recompute happens — so a tick over unchanged TBA data is nearly free. Only a real change escalates to `GET /v3/data/update_curr_year`,
the heavy `process_year` cycle.

### (C) The trailing year — trailing cycles

After the current-year probe the gate always evaluates
`trailing_gate_action()` (`router.py`), including when the current-year
probe skipped. A failure there logs `TRAILING GATE: probe failed (…)`, is
recorded in the tick's run and stops the tick (5xx), as above; an unreadable
trailing snapshot is recorded (`snapshot-unreadable`) and yields
`trailing: null`. The action:

| `trailing` | When | Background self-call |
|---|---|---|
| `"full"` | Window open and the manifest's `trailing_year` is not the trailing year (the **bootstrap**, the first full trailing cycle of a rollover), or the trailing snapshot is absent or refused (one whose download fails fails the tick) | `GET /v3/data/update_trailing_year?full=1` |
| `"partial"` | Window open, marker set, and `check_year_partial(trailing year, …)` sees new TBA data (same checks as the shared gate) | `GET /v3/data/update_trailing_year?full=0` |
| `"close"` | Window closed and `close_would_act` holds: the manifest still sets `trailing_year` or holds a non-Parquet year key of the trailing year | `GET /v3/data/close_trailing_year` |
| `null` | Otherwise (nothing new, or window closed and window close is done), or the trailing snapshot is unreadable | none |

The bootstrap is decided by the manifest's `trailing_year` marker, not by the
snapshot: the snapshot left over from when the trailing year was current
reads fine and must not be trusted.

A **trailing cycle** (`update_trailing_year` in
[`backend/src/data/main.py`](../../../backend/src/data/main.py)) runs
`process_year` for the trailing year with current-year (live-year)
semantics: an event with no matches is Upcoming, one with matches but not
finished is Ongoing, and both stay in `events/Y`. Once an event has settled
(its unsettled window, to 48 hours after its end, has ended) an Ongoing event
is Completed, whatever its playoffs: every cycle applies this rule at the end
of its ingest (`settle` in `backend/src/data/tba.py`; requirements F14), so
an off-season event whose playoffs TBA never got does not stay Ongoing. A full trailing cycle
fetches TBA fresh (`cache=False`); a partial one resumes from the trailing
snapshot: an absent or refused one is noted and the cycle escalates to full;
an unreadable one fails the run (`snapshot-unreadable`) and the next tick
tries again. The cycle then:

1. runs the **trailing publish**: site blobs and Parquet as versioned `v2/`
   objects in one manifest write; unchanged paths upload nothing. The
   manifest write re-checks the window and aborts if it closed meanwhile;
2. writes the trailing snapshot (manifest first, snapshot last);
3. on a full cycle, removes the year's year keys the trailing publish did not
   render (Parquet stays) and stamps `trailing_year` in one manifest write;
4. writes `trailing/status.json` at start and end, and prints
   `TRAILING {year} CYCLE COMPLETE full={0|1} secs={n}`;
5. if the manifest's `chain_pending` is set after the cycle, chains a full
   current-year re-render plus `refresh_teams` (team pages embed every
   season's team_years). From the endpoint this is a **separate HTTP
   request**, `GET /v3/data/reset_curr_year`, sent after the pipeline lock
   is released. From a job driver (`reprocess_year` of the live trailing
   year) it runs inline (`chain="inline"`) before the driver returns.

### The chained current-year re-render

Team pages embed every season's team_years, so a change to a past or
trailing year's `parquet/{Y}/team_years` digest needs a full current-year
re-render plus `refresh_teams`. The need is recorded in the manifest, not in
process memory, so a process that dies between the publish and the chain
loses nothing:

- the manifest write that changes the digest sets `chain_pending: true` —
  the trailing publish, or `write_parquet` (window close and every
  past-year reprocess);
- the full current-year publish (`publish_curr_year`, which
  `reset_curr_year` and the inline chain run) clears it in its own manifest
  write; a partial cycle leaves it set;
- a trailing cycle or window close chains whenever the flag is set after
  its work (the response's `chain`), and the gate schedules
  `GET /v3/data/reset_curr_year` whenever the flag is set, the pipeline lock
  is free and it scheduled no trailing action (the gate response's
  `chain: true`).

The daily TBA sweep skips the trailing year while the window is open
(`normalize_cursor`), so nothing but trailing cycles writes it.

### Window close

On the first gate tick at or after Dec 28 00:00 PT the gate answers
`trailing: "close"` and self-calls `GET /v3/data/close_trailing_year`.
**Window close** (`close_trailing_year`) retires the trailing year into an
ordinary past year. It is stateless and rerunnable: it acts only while
`close_would_act` holds, so a run that dies is completed by the next tick.

1. A final full cycle with fresh TBA data, with **past-year** semantics (the
   window is closed, so the year is no longer live): the year is computed
   the way the sweep will later compute it, so the next sweep visit does not
   advance its year epoch spuriously. An event that never posted a match
   becomes Invalid (dropped from `events/Y`); an Ongoing event without elims
   becomes Completed.
2. Its Parquet, then `publish_past_year`: the site blobs move to a new year
   epoch on any change, and the year's non-Parquet manifest entries are
   removed.
3. One manifest write that sets `trailing_year: null`.
4. Prints `TRAILING {year} CLOSE {not_needed|closed|error} secs={n}` and
   chains the current-year re-render if `chain_pending` is set (step 2's
   Parquet write sets it when the team_years digest changed).

### Past years: year epochs

A past year's site blobs are served from `hist/{e}/{path}`, where `e` is its
**year epoch**: `max(hist_epochs[year] ?? 0, hist_epoch)` from the manifest
(the frontend's `resolveHistEpoch`, the backend's `effective_hist_epoch`;
both use one year-from-path rule checked against shared test vectors). A
`manifest.blobs` entry still outranks `hist/`. Every past-year reprocess —
the daily sweep, `make reprocess-year`, window close, `reset_all_years` —
calls `publish_past_year`, which compares the rendered bytes with the
objects under `e` (per-path MD5) and prints
`YEAR EPOCH {year} {outcome} epoch={e}`:

- `unchanged` — every page already matches; nothing is written;
- `gap_filled` — the year has no objects under `e` (a cold year); all are
  written under `e`;
- `advanced` — some page is missing or differs; all are written under `e + 1`
  and then `hist_epochs[year] = e + 1` is set in one manifest write, so
  readers switch atomically and a past-year page can never stay stale.

`publish_past_year` refuses a live year. Hist objects are immutable and cached
for a year, which is why a change moves the whole year to a new epoch rather
than overwriting in place.

## 4. New events are ingested automatically

A genuinely new event appearing on TBA changes the `{year}/events` list etag.
`check_year_partial`'s first check catches that (`if new_etag != prev_etag: return
True # If any new events`), and the partial `process_year` re-fetches the events
list and upserts the new event, then pulls its matches if today falls in the
event window. An offseason event that was on TBA but **dropped by the quality
filters** (empty roster) re-enters through the gate's dropped-candidate sweep
once its roster fills and its event date window opens — its probes are refetched
unconditionally, never trusting a 304. **The hourly cron picks up new and
late-filling offseason events on its own** — no manual step required. The
same holds for the trailing year while the trailing window is open: the
gate's trailing probe runs the same `check_year_partial` on the trailing
year's events list and events, and a new trailing-year event appears in
`events/Y` with live-year statuses. After a rollover the trailing year needs
no manual step either: the gate's first tick runs the bootstrap.

The one exception is a **post-deploy backfill**: if you ship new ingest logic for
events that were *already on TBA* before the deploy, their etags are unchanged, so
the gate sees nothing new. Run `make reprocess-curr-year` **once** after such a
deploy to force a fresh full ingest. This is a deploy-time action, not steady
state — see [DEPLOY.md §3](deploy/DEPLOY.md).

## 5. Manual / operator triggers

Heavy recomputes are operator-run via the [Makefile](deploy/Makefile), never
automatic. The targets that call an endpoint of `/v3/data/` or the gate read the
server's own `run.app` address from the service and call it there, with the user
agent `statbotics-rig (make <target>)`: the API addresses do not answer those
paths while the API Worker answers them, as it does since the cutover of Fri 2026-12-25. `make info` and `make failure-check` read
the API address. `make reprocess-curr-year`, `make update-curr-year`, `make reprocess-year`
and `make row-store-fill` first read the switch record (§3): under a settled tick they run
as the table says; under a settled watcher each adds a request to the request list
`watcher/requests.json` instead (a resynchronisation, or a past-season run) and touches
nothing at Google; while a writer switch or a way back is in progress, they refuse.

| Command | Endpoint | Effect |
|---|---|---|
| `make reprocess-curr-year` | `/v3/data/reset_curr_year` | Full current-year recompute, fresh TBA fetch, **no etag gate**. Picks up events already on TBA; clears `chain_pending`. ~4–6 min. Answers `{"status": "busy"}` (nothing ran) when the pipeline lock is held, as do `/v3/data/update_curr_year` and `/v3/data/refresh_teams`. |
| `make reprocess-year YEAR=` | Cloud Run job | One past year via `reprocess_year()`: `process_year(partial=False)` + Parquet + `publish_past_year` (year epoch) + chained current-year re-render. For the trailing year while the trailing window is open it runs a full trailing cycle instead, chain inline. |
| `make update-curr-year` | `/v3/site/update_curr_year?force=1` | Same cheap gated path as the five-minute tick (manual poke), probing even when idle. The JSON response carries `trailing`. |
| `make schedule` | `deploy.sh scheduler` | Creates or updates the five scheduled jobs from `backend/src/failures/sources.json`, each on the server's `run.app` address with a deadline of 1800 s and no retries. |
| `make pause-cron [HOURS=6]`, `make resume-cron` | Cloud Scheduler | Pauses the five jobs and writes the pause window (§9); resumes them and deletes it. `make reprocess-year` writes a one-hour window and resumes the jobs on every exit. |
| curl (no make target), at the server's own `run.app` address | `/v3/data/update_trailing_year?full=1` | One trailing cycle by hand (`full=0` resumes from the snapshot). Answers `{"status": "busy"}` without waiting when the pipeline lock is held, `skipped` when the window is closed. Normally the gate does this. |
| curl (no make target), at the server's own `run.app` address | `/v3/data/close_trailing_year` | Window close by hand: `not_needed` while the window is open or once done, else `closed`. Normally the gate does this. |
| `make verify-trailing YEAR= EVENT=` | read-only GETs | Prints `trailing_year`, `hist_epochs`, the year's non-Parquet year keys; resolves `events/Y` and `event/EVENT` through the index `manifest.bin` at the data address, as the pages do, and compares with the API. There is no second address: a path the index lacks or a file that does not answer fails. Non-zero exit then, on disagreement, a missing event, or a differing `EXPECT_TEAMS` / `EXPECT_MATCHES`. |
| `make update-icons` | `/v3/data/update_icons?full=true` | The avatar fetch by hand for the live seasons (`full=true`: no ETags; omit to let the job decide, full once a week). To take down an avatar FIRST removed: run it with `full=true`; for a past season, `make reprocess-year YEAR=`. |
| `make info` | `/info` | `RELEASE_COMMIT`, `TRAILING_YEAR`, `TRAILING_WINDOW_OPEN`, `TRAILING_STATUS` (`trailing/status.json`), `HIST_EPOCHS`, `HIST_EPOCH_NEXT_MIN` (the smallest global `HIST_EPOCH` a future bump may use), `MANIFEST_CONFLICTS`, `FAILURES` (the failure record's public part, §9). An unreadable manifest makes it answer 500. Under a settled watcher, while the server still answers `/info`, `TRAILING_STATUS`, `HIST_EPOCHS` and `HIST_EPOCH_NEXT_MIN` read Google's manifest, which nothing writes then: they are wrong after the first past-season run that advances an epoch, and the watcher's index header is the record. |
| `make failure-check` | `/v3/data/failures` | The failure check (§9): `failure-check: ok`, or each failing source with its reason and a non-zero exit. |
| `make health-check-live` | none: reads the snapshots | Every health check over the live seasons' snapshots in Google's storage, read-only (`backend/scripts/check_health.py`): `health: ok` or one `HEALTH FAIL` line per failing check, and a `HEALTH NOTE` line per check that noted events (not counted). |
| full history | `reset_all_years` | Rebuild 2002→present. See [historical-backfill.md](../deliverables/historical-backfill.md). |

## 6. Caveats and interactions

- **One probe covers every event.** A probe checks all events inside their
  event date windows at once, in both live years.
- **Overlapping cycles: the pipeline lock and the manifest precondition.**
  Within one process the
  heavy pipelines serialise on `PIPELINE_LOCK`
  ([`backend/src/data/pipeline_lock.py`](../../../backend/src/data/pipeline_lock.py)),
  taken non-blocking: a trailing endpoint answers `{"status": "busy"}`, and the
  current-year cycle, the sweep and `refresh_teams` skip and print
  `PIPELINE BUSY: skipped <name>` (their endpoints answer
  `{"status": "busy"}`). The gate itself skips its probes while the lock is
  held (`reason: "pipeline-busy"`). A skipped cycle is caught up by the next
  gate tick. Across processes (two Cloud Run instances, a reprocess job)
  every `manifest.json` write goes through `update_manifest` with the
  **manifest precondition** (`if_generation_match` on the generation read),
  re-applying its own change on a 412 up to 5 times before failing into
  `/info` `MANIFEST_CONFLICTS`; and a manifest read error aborts the writer
  rather than planning from an empty manifest. So two writers can overlap,
  but neither erases the other's entries.
- **The trailing window ends on a fixed instant.** Dec 28 00:00
  America/Los_Angeles, a code rule, not a per-year constant. A trailing
  publish that commits after that instant aborts; window close then retires
  the year on the next gate tick.
- **Cadence: the tick is infrastructure, the rule is code.** The scheduler's
  five-minute tick is set in `deploy.sh` (`make schedule`); whether a tick
  probes is `probe_due` in the gate. The hourly memory (`_last_probe_mono`)
  and the remembered event dates are per process: a redeploy or a
  scale-from-zero probes on the first tick.

## 7. `cph-master` vs `cph-staging`

`cph-master` (the minimal upstream-fix line) describes an **older architecture**:
CockroachDB, three separate App Engine services. **Production runs
`cph-staging`**: no database at all — DuckDB-over-Parquet serving in one Cloud
Run container, the five-minute tick, the offseason freeze, trailing cycles with window
close, and year epochs (none of which `cph-master` has). When reasoning
about live behavior, read `cph-staging`. See [STAGING.md](STAGING.md) and [DEPLOY.md](deploy/DEPLOY.md).

## 8. The R2 mirror and the home page files

The site's pages read only static files served by Cloudflare: the static
site, and the prepared files in the Cloudflare R2 bucket `statbotics-site`,
served at `data-statbotics.popcornpenguins.com` with no Worker in front. The
pipeline's store stays Google's storage; what pages read is written to R2 at
the point it is written there (`backend/src/google/site_store.py`):

- every `v2/…` site blob (not Parquet), every `hist/…` blob, and the fixed
  `home/…` and `icon_sheets/…` files, under the same key plus `.bin` (icon
  sheet images keep their `.webp` name); the icon files `icons/{year}/{start}`
  are read and written in R2 only;
- after each `manifest.json` write, the R2 index: the team part files
  `v2/manifest/teams/{start}.{hash}.bin` (per-team entries, split by team
  number; R2 only), then `manifest.bin` (schema 2, `max-age=60`), then the
  live copies it changes (below);
- only versioned objects are written: no unversioned copy of a logical path;
- the nightly blob collection (`/v3/data/gc_blobs`) deletes a `v2/` file in
  Google's storage with its R2 copy, and an R2 team part file, only once the
  index has not named it for 8 hours 2 minutes (`BLOB_GRACE`), counted from
  the first run that saw it unnamed, which its record `state/blob_collection`
  keeps. A page resolves a file through an index at most about two minutes
  old (Cloudflare's minute, then the page's); the grace also covers a
  browser's own 4-hour copy of the index, twice over. A file written again
  (a publish named it again) starts its grace again, and a generation
  written during the run is not deleted. Without a readable record the run
  deletes nothing and fails (`read-failed`), and the next run starts every
  file's grace again; without any record (the first run) every grace starts
  then. It deletes nothing under `icons/` or `hist/`.

**A cycle stops when a store fails** (requirements F1). A store call that
still fails after its retries (the R2 client makes five tries; a read of the
API's tables is tried again after 5, 10 and 20 s, `PUBLISH_READ_RETRY_S`) is
recorded with the file's path (`read-failed`, `write-failed`) and stops the
cycle there. Before the index is written nothing of the cycle is published;
after it, what the index names stays published and the follow-on files not
yet written (the R2 index, the live copies, the home files, team pages) wait.
The snapshot is the cycle's last write, so a stopped cycle writes none and the
next tick sees the same change, runs the cycle again and writes whatever is
still missing; a team page a stopped cycle did not publish is published by a
later one. A current-season publish is always given the teams list, and a
failed or partial read for the EPA seed, or a season whose table index names
tables with no file matching, is an error, never "no rows". The current
season's Noteworthy and Upcoming files are built from the cycle's own objects.

**A file that cannot be built keeps its last copy** (F1.9, a designed
degradation). Its builder's error is recorded as `render-failed` naming the
file, the file is left out of the upload and joins the index's
`render_failed` list, and every other file publishes. Every later cycle
builds the files of that list again, changed or not; one that builds leaves
the list and its failure clears.

**Live copies** (R2 only). A file that may still change is also copied to a
fixed address, `live/{logical path}.bin` (`public, max-age=60`,
byte-identical to the version the index names), so a page reads it with one
conditional request instead of the index and then the versioned object. The
live set is exactly: every event of a live year while it is unsettled (from 14
hours before its start date until 84 hours after its end date, UTC midnights;
`backend/src/site/freshness.py`), the current season's 11 season parts
`team_years/{CURR_YEAR}.part={start}` and its top-100 file, and each live
season's season figures file `season_figures/{year}` (at all times while its
season is live: every unsettled event's page reads it beside the event's live
copy; [backend/CLAUDE.md](../../../backend/CLAUDE.md), "Publishing to R2").
`team/{n}`, the team figures parts and settled events stay behind the index. The copy record `live/_record.bin`
says which version each live copy holds; `site_store.sync_live_copies` copies
only the files whose version differs (server-side copy), deletes the live
copies of files that left the set, then writes the record, conditionally on
the record being the one it read: when a reprocess job and the service sync
at once, the one that loses marks every path it touched as unknown, so the
next sync copies or deletes it again and a stale copy is never recorded as
current. It runs after
every `manifest.bin` write and at the start of every gate tick (skipped while
a pipeline holds the lock), so an event gets its live copy when it enters its
window and loses it when it settles with no publish. With nothing to change a
sync reads the record and the live years' event lists and writes nothing. A
failed copy or delete is logged `LIVE COPIES FAILED` and keeps its old record
entry; the record notes since when the copies have differed
(`behind_since`). After a publish it stops the cycle; at a tick it is repaired
at the next tick, and once the copies have differed for 15 minutes it is the
failure `live-copy-behind` in the run (§9), at once when the record itself
cannot be read or written. An event outside the live set answers 404 at its
live address; the page then reads it through the index.

**Season windows.** The current season's `team_years/{CURR_YEAR}`, its
top-100 file, its season parts and both home files carry `unsettled`: the
merged unsettled windows of every event of the season, `[[from_ms,
until_ms], …]`. A page tells from them, with no extra request, whether its
stored copy may still change. An event without valid dates is left out and
logged `WARNING: event without dates {key}`.

**Top-100 file for every season.** Past and trailing seasons render
`team_years/{year}.limit=100.metric=epa` too (`render_site_blobs`), with no
`unsettled`.

**Icon sheets.** The daily icon job and a past season's reprocess write, for
each season and team part, an icon sheet: a lossless WebP of the icons of the
teams that have one, 32 columns of 40 px cells, at the content-hashed
address `icon_sheets/{year}/{start}.{hash}.webp` (immutable, both stores),
then its sheet index at the fixed `icon_sheets/{year}/{start}`
(`max-age=86400`) mapping each team to `[slot, white]`. The icon job also
builds the sheets of any season that has icon files and no sheets, and
deletes a sheet image no index names once the index that replaced it has been
in place 48 hours (the index's `max-age` twice: Cloudflare's copy, then a
browser's) and the image is that old too. The
data-URI icon files `icons/{year}/{start}` (R2 only) keep being written for
pages of earlier builds; a failed read or write of one is recorded with its
path and fails the run.

R2 is required in production: the service and every reprocess job hold
`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_BUCKET`,
which are required settings (`backend/src/settings.py`), and there is no mode
in which the pipeline stops writing to R2. Google's `manifest.json` is the
pipeline's own index; no page reads it.

**Home page files** (built for `CURR_YEAR` from each cycle's objects,
`backend/src/site/home.py`): `home/listing` (candidate events, those with
`start_date <= today + 5` and `end_date >= today - 1` in UTC, or the next
events when none; rewritten only when its content changes) and `home/live`
(stage, recent and upcoming matches, ranking, champion; rewritten every
cycle). A gate probe that finds nothing new rewrites only the live file's
`checked_at`, while a listed event is within its dates. A failed read or
write of a home file is recorded and stops the cycle, and the next cycle
writes the home files; home files that cannot be built keep their last copies
and are `render-failed` until they build (§9).

**Noteworthy per season.** Past and trailing years render
`noteworthy_matches/{year}` from their own in-memory objects
(`backend/src/site/noteworthy.py`), and so does the current year, with its
four Upcoming files.

**Health checks.** Every `process_year` ends with the health checks
(`backend/src/data/invariants.py`); each failing one logs
`HEALTH FAIL invariant {name} year={year} count={count} examples=…`, and the
cycle's run records `health-check-failed` with the season (§9), so the
failure check shows it and Sentry is told. The checks run after the publish,
so a failing one stops and delays nothing: it is only recorded. Among them: an unknown district,
an event without valid dates, and an event whose time zone is set and is not
a known zone (corrected by an entry in the event correction table). At a
settled off-season event, what TBA's data lacks is not a failure: a team in a
playoff match on no alliance logs
`HEALTH NOTE invariant {name} year={year} events=…` and the run records the
note `health-check-noted` naming the event, never counted (requirements F14).
A check that raises fails the cycle's run. `make health-check-live` runs every check
read-only over production's live seasons.

## 9. How failures are seen

Each piece of recurring work is a **source** (`backend/src/failures/sources.json`):
the tick, the current and trailing cycles, the four daily jobs (blob
collection, TBA sweep, team refresh, icon update) and the reprocess job.
Every pipeline entry point runs inside its source's run. A run records what
went wrong as a **failure** or a **note** (a kind and a subject: a season,
an event key or a prepared file's path, never error text) in its source's
object, `failures/{source}.json`, in the private R2 bucket
`statbotics-private`: once at its end and, for cycles and jobs, once at its
start. An exception that leaves a run is the failure `run-failed`.

The **failure check**, `GET /v3/data/failures`, judges the group of sources the switch
record (§3) names. Under `tick` (today): the tick, the two cycles, the four daily jobs, the
reprocess job, the row store fill, the replay, the season figures fill and `api`. Under
`watcher`: `watcher`, `watcher-nightly`, `starter`, `past-season-run` and `api`. While a
writer switch or a way back is in progress (`switching`, `returning`): the source
`writer-switch` alone, late once the record's `bound_at` has passed without its step
moving, so the check answers 503 while no writer runs. `failures/_started.json` holds each
source's **judging start** (`"sources": {"<name>": "<iso>"}`): the ship's step
`failure-init`, before the roll, writes the file when absent and adds each missing judging
start of the judged group as the file's own `started` (so a ship neither hides a source
already going late nor restarts its clock); `writer-switch` writes a group's judging starts
as the moment just before the record moves to that writer. A judged source with no judging
start is the failing item `no-start`. Each rule:

- `late`: the tick has not finished for 15 minutes; a daily job for 26
  hours; a cycle has not finished within 20 minutes of a change the tick
  saw. Lateness counts from the later of the source's last finish and its
  judging start.
- `failed`: a failure recorded within its source's window (15 minutes for
  the tick, 1 hour for the cycles, 26 hours for the jobs), even if a later
  run succeeded; a file that failed to render until it builds; a season the
  sweep failed until that season next reprocesses successfully; a
  `tba-gone` failure until it clears (below).
- `not-finished`: a start with no finish within the source's time (a killed
  or stalled run).
- `record-unreadable`: an object it cannot read.

It answers 200 when nothing fails, else 503 with each item. `?since=<ISO>`
(the ship passes its start time) reports what was already failing or late
before it as `standing`, which does not make it 503. While a pause window
(`failures/pause.json`, written by `make pause-cron` and `make
reprocess-year`) lasts, no source is late. Sentry's uptime monitor calls the
failure check every five minutes and mails after two failed calls.

**What TBA no longer has.** No error answer from TBA removes or blanks data
the mirror stored or published (the owner's decision, Tue 2026-12-15: a
hiccup at TBA must not break the site). Every reader, the daily sweep
included, reads TBA's answers through `backend/src/tba/main.py`: an outage
or a 429 is a note, a 401 or 403 the failure `tba-rejected`, an answer it
cannot read `tba-unreadable`, and in each case what is stored stays and the
path is asked again at its next read. A 404 for a path the mirror holds (its
stored answer exists: TBA deleted or renamed an event, say) keeps the stored
answer and everything published from it, and is the failure `tba-gone`
naming the path, in the record of the source that met it (the sweep for a
past season, the tick, a cycle or the team refresh for a live one). It is one Sentry
error, then a log line at every later read, and the failure check answers
503 (`failed`, with `tba-gone` and the path) for as long as it stands; it
does not make its season fail, so the sweep's other failures for that
season clear as usual. It clears from every source's record, whichever
source recorded it, in one of two ways:

- TBA answers the path again (data or a 304) to any source that reads it:
  the sweep's next visit of the season, a cycle's or the tick's next read.
  A path no source asks any more (the tick stops probing a completed event,
  a trailing cycle reads nothing once the trailing window has closed, until
  the sweep visits that season) waits for the sweep's visit of its season;
  for a current-season path that is after the season has left the trailing
  window, so settle it instead.
- A person settles it: add `{"path": …, "decided": "YYYY-MM-DD", "why": …}`
  to `backend/src/tba/settled_paths.json` in a pull request and ship it.
  From then on the sweep no longer asks the path, a 404 for it is no
  failure, and its stored answer stays published; the first run of any
  source after the ship clears it from every source's record. Removing the
  event from the site instead is a separate change, not made by settling.

A first 404 for something never held (an event with no alliances yet) is an
ordinary "no such thing".

**Sentry** holds the detail. A failure first recorded is one Sentry error
with its traceback, the release's commit, source, kind and subject; while it
stands, each repeat is a log line; a note is always a log line. A source
the failure check finds newly failing is one Sentry error. An error no route
catches is a Sentry error up to 10 a day per distinct error per process,
then a log line. No key, token, request header, cookie or storage host is
sent; a request's path and query string are. The proxy Worker exports only
its exceptions, which carry no request header, address or place (F13.3,
F13.8). Sentry being down never
fails a run.

**Run lines** show that the pipeline ran, and how well. Every run sends a
Sentry log line at its start and at its finish, ticks included; a run joined
to another sends none of its own, and a run skipped because the pipeline lock
was held sends one skip line and writes nothing to the record. The finish
line carries the outcome (`ok`, `failed`, `stopped`), the failures and notes
by kind, the duration against the run's limit (the scheduler's 1800 s; 20
minutes for a cycle; 3600 s for the reprocess job), the calls and retries to
Google's storage and R2, the process's peak memory, and the source's work
figures (probes and what they saw; files built, written and unchanged;
objects deleted and left; paths changed; teams and icons changed). A run that
an exception stops still sends it. A figure past a leading indicator's
threshold records a note (`run-slow`, `memory-high`, `store-retrying`,
`collection-backlog`). `/info` shows each source's `last_run`. `make runs`
prints a day's lines per source. The design, with every field and threshold:
[the run lines design](../specs/2026-12-15-pipeline-run-lines-design.md).

**API latency lines** show what the pipeline does to the API, which shares
its process. Every request slower than `API_SLOW_S` (1 s) sends a log line
naming the runs open when it arrived (`pipeline_open`, `pipeline_run`, the
run ids of their run lines); the five-minute summary lines split each route
family by whether a run was open, and the pipeline's own requests are a
family of their own; a stall of the event loop sends the request thread's
stack. `make api-latency` prints the table. The design:
[the API latency lines design](../specs/2026-12-15-api-latency-lines-design.md).
