# The watcher in production, and Google retired: details

The working behind [the design](2026-12-24-watcher-in-production-design.md), sectioned like
it. Marks: **measured** (with the repository's code or on the real service), **seen** (in an
answer, a log or production's behaviour), **derived** (read from the code at `a50831e6`,
file and function named), **believed** (inferred or documented; the first suspect when
evidence disagrees). Abbreviations: **WD** [the watcher's design](2026-12-23-match-day-watcher-design.md),
**WDD** [its details](2026-12-23-match-day-watcher-design-details.md), **SD**
[the server design](2026-12-16-server-on-cloudflare-design.md), **SFD**
[the season-file design](2026-12-23-season-file-design.md), **DEP**
[DEPLOY.md](../rig/deploy/DEPLOY.md), **DR** [DATA-REFRESH.md](../rig/DATA-REFRESH.md),
**ARCH** [the architecture page](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md).
This design's ships are W1, W2 (the writer switch), W3, G1 and G2; the season-file ships are
always named in full.

## The design

### One writer: what writes production's data, and what refuses a second writer

What a writer touches that another could also touch, and the guard on each:

| Shared object | Written by | Guard against a second writer |
|---|---|---|
| Rows in the row store `main` | the holder | `ROW_STORE_HOLDER=required`: a send without a holder number is 400, one below the highest seen 409 (`api-worker/src/row_store/holder.ts` `checkHolder`; derived) |
| `manifest.bin` and the live copies | the holder | the watcher writes it over the ETag it last read or wrote (`site_store.publish_index(held=…)`); the tick writes it unconditionally (`held is None`; derived). So a tick write after the switch would replace the watcher's index and the watcher's next write would fail as `watcher-lease-lost` |
| The watcher's manifest object, the row store's last-sent records and ledger in R2 | the holder | written over the ETag last read (`files._keep_manifest`, `record`; derived) |
| Fixed-name files of live seasons (home, records, Events order) | the holder | written only after a conditional index write proved the right (`files.write`; derived) |
| The past copy, `watcher/index_header.json`, `watcher/parquet/{year}/…` | the holder, installing a past-season run's result | the install runs inside a cycle holding the right, after the nightly check (below) |
| `hist/{e+1}/…` of a past season, `watcher/past_runs/{year}-{serial}/…`, a past season's fixed-name files | one past-season run of that season at a time (the grant starts one at a time) | names never read until the watcher installs the result; disjoint from every other writer's keys |
| `icons/`, `icon_sheets/` | the nightly pass | one nightly pass a date (the grant's `nightly.date`; derived from `grant.ts`); disjoint from every other writer |
| The switch record `watcher/writer_state.json` | the ship's steps `writer-switch-prepare` and `writer-switch` (`writer_switch.py`) | written over the ETag it read; one ship at a time (the ship's own lock) |

**The refusal.** Under `DATA_WRITER=watcher` the server's setting `WATCHER_RUNS` is `starter`
(derived from `DATA_WRITER` by the Makefile, the one home of the fact). A function
`settings.refuse_when_watcher_writes(entry)` raises `WatcherWrites` at the top of every
writing entry point, before any lock or store call: the gate `GET /v3/site/update_curr_year`,
`/v3/data/reset_all_years`, `/v3/data/reset_curr_year`, `/v3/data/update_curr_year` (and
`_debug`), `/v3/data/update_trailing_year`, `/v3/data/close_trailing_year`,
`/v3/data/refresh_teams`, `/v3/data/revalidate_tba`, `/v3/data/gc_blobs`,
`/v3/data/update_icons`, `/v3/data/pay_owed`, `reprocess_year`'s job entry, and the mains of
`src.row_store.fill`, `src.site.season_figures_fill` and the records and Events order fills
(the routes at `src/data/router.py` l.90, l.101, l.111, l.116, l.127, l.137, l.146, l.153,
l.180, l.185, l.466, l.544; derived).
A route answers 409 `{"detail": "the watcher writes production's data", "code":
"watcher-writes"}`; a job raises `WatcherWrites` (the reprocess job and the fills run as
`python -c` drivers and functions also called inside the server), and its last line is the
same words. `src.row_store.replay` (store `replay`
only) and `src.watcher.seed_copy` (private bucket, at the adoption) are not refused. The
test (`test_watcher_writes_refusal.py`) finds entry points by walking calls from every route
and every job main to the store write functions (`site_store` puts and deletes, `storage`
uploads, `update_manifest`, the row store client's sends) and fails on one that reaches a
write without calling the refusal; a hand list would already have missed three routes.

The refusal is the first layer; pausing the scheduler jobs is the second; the row store's
holder the third, for rows only. Prepared files have no store-side guard against an
unconditional writer, which is why the refusal is in code at every entry point rather than
in the scheduler's state alone.

### The switch record

`watcher/writer_state.json` in the private bucket, written only by `writer_switch.py` (the
ship's steps `writer-switch-prepare` and `writer-switch`), conditional on the ETag it read,
one version per step:

```
{"schema": 1, "writer": "tick" | "switching" | "watcher" | "returning",
 "step": "<the last step completed>", "index_last_written_by": "tick" | "watcher",
 "holder": "none" | "required", "starter": "absent" | "deployed",
 "release": "<commit>", "at": "<iso>", "bound_at": "<iso> | null"}
```

The contract is `backend/tests/data/writer_state_contract.json`.

- `writer` is `tick` or `watcher` when production is settled, `switching` during a writer
  switch and `returning` during a way back or a put-back. The steps of `switching`:
  `prepared`, `refusing`, `paused`, `drained`, `adopted`, `holder`, `starter`,
  `first-cycle`; of `returning`: `begun` (written before the first step of a way back or a
  put-back, so the failure check judges `writer-switch` from its start), `starter-removed`,
  `returned`, `holder-none`, `rolled`, `full-cycle`, `resumed` (the full cycle before the
  scheduler jobs resume: a tick before it would publish the index from Google's state at the
  switch, older than the watcher's).
- `holder` and `starter` are recorded, not inferred from the step: the step `holder` sets
  `holder` `required` and `holder-none` sets it `none`; the step `starter` sets `starter`
  `deployed` and `starter-removed` sets it `absent`. A put-back takes only the steps that
  apply to the record as it stands, so one begun before the step `holder` never deploys
  `required` beside a tick that sends without a holder number.
- `index_last_written_by` becomes `watcher` at the step `holder`, the last step before the
  starter's deploy begins (a deploy begun in a process that died may have started a
  watcher), and `tick` only when the tick's full cycle after a return has written the index.
  The way back's step `starter-removed` applies when `starter` is `deployed` or the index
  was last written by a watcher, so a put-back from the step `holder` on removes a starter
  the record does not name; `returned` and `full-cycle` apply when the index was last
  written by a watcher; `holder-none` when `holder` is `required`.
- `bound_at` is the record's `at` plus the bound of the next step that applies; every step
  has a bound setting of `writer_switch.py` (`WRITER_SWITCH_DRAIN_S`,
  `WRITER_SWITCH_FIRST_CYCLE_S`, `WRITER_SWITCH_ROLL_S` and the others in the contract's
  `bounds`), believed until a real run times it. The failure check judges the source
  `writer-switch` late after `bound_at` (below).
- Absent, the record is read as a settled `tick` with the index last written by the tick,
  the holder `none` and no starter: the state of production before the first ship that
  writes it.

What reads it: `deploy-api-worker` (the holder), the adoption (its permission), the failure
check (the judged group), `writer-switch` itself at the start of every ship (what to do).
Nothing reads the starter's presence or the live revision to learn the state.

### The writer switch, step by step (`make ship` steps `writer-switch-prepare` and `writer-switch`)

Two ship steps carry it. `writer-switch-prepare` runs directly before `roll`: it finishes a
record left in progress, checks the precondition (step 0) and moves the record to
`switching`, step `prepared`, so that the roll that turns the refusal on is already inside
a recorded switch. `writer-switch` runs directly after `roll`, with no step between, and
before the page upload; a failure there skips the upload, which is right, since a ship that
changed the writer has nothing to show in the pages. A ship that fails in `roll` itself
leaves the old revision serving and the tick writing, with the record at `prepared`: the
failure check answers 503 once its bound passes, and the next ship puts back (here, only
the record) and starts again. Both steps read the switch record and `DATA_WRITER` and bring
production to the declared state; when the record already names that state and nothing is
in progress they do nothing.

At the start, a record left in progress by a ship whose process died is finished first: a
record at `switching` is put back (below), one at `returning` is taken to the end of the way
back; then the declared state is pursued from a settled record.

From `tick` to `watcher` (W2):

0. **The precondition, read from the switch record**, before anything changes: the record is
   `tick` with the index last written by the tick; false, `writer-switch-prepare` fails having
   changed nothing, naming it. The step then prints what the switch starts from,
   `writer-switch: starting trailing_year=<year|none> season_wide_fields=<embedded|left_out>`:
   the trailing season Google's `manifest.json` (the index the adoption copies) still names
   (2026 before its window close, whose close the grant then queues, the design's "2026's
   window close in either order"), and whether this release's `python -m src.settings --list
   watcher` names `SEASON_WIDE_FIELDS` (`embedded`: before season-file ship 3, the old fields
   written as the tick writes them; `left_out`: after it). Neither stops the switch (the
   owner's decision of Fri 2026-12-25). The record becomes `switching`, step `prepared`.
1. `roll` (the existing step) has rolled the server with `WATCHER_RUNS=starter`: the refusal
   is on. `writer-switch` records step `refusing`.
2. Pause the five Cloud Scheduler jobs, by name, with no pause window.
3. **Drain**: wait until no run of the tick, the two cycles or a daily job is open and no
   production Cloud Run job execution is running other than the adoption's (the reprocess,
   the fills of records, Events order, the row store and season figures, the replay; by the
   execution list; the match-day rehearsal's jobs, `matchday.env`'s `MATCHDAY_*_JOB`, are not
   counted). A record's run is open while its `last_started` is after its `last_finished` and
   the time is before `last_started` plus its source's `open_s` in `sources.json`
   (`backend/tests/data/run_open_vectors.json`): a run that failed or was killed leaves
   `last_finished` older for good (`_apply_end` sets it only on a normal end; derived), so
   the record alone would never close it. `open_s` is 3,600 s, the service's request limit
   (`deploy.sh`, `--timeout=3600`), inside which every run of the tick, a cycle or a daily
   job lives, and the latest such a run can still write; `deadline_s` (1,800 s) is only Cloud
   Scheduler's wait for the answer, and the cycles have none. Read every
   `WRITER_SWITCH_READ_S` (15 s), bounded by `WRITER_SWITCH_DRAIN_S` (3,615 s, the longest
   `open_s` plus one read).
4. **The adoption** (Cloud Run job, the release's image, `python -m src.watcher.adopt`; it
   holds Google's identity and the R2 key, as the reprocess job does). It reads the switch
   record first and exits 3 having written nothing unless the record is `switching` at step
   `drained` with the index last written by the tick. Then:
   - Google's `manifest.json` (read by generation) to `watcher/manifest.json` in the
     private bucket;
   - every object under `state/row_store/main/` (the last-sent records of every season and
     the teams, and the ledger `owed.json`) to the same keys in the private bucket;
   - `seed_copy.copy_past_seasons` and `copy_past_inputs` (the past seasons' copy and the
     index header, `watcher/index_header.json`);
   - every past season's Parquet tables to `watcher/parquet/{year}/{table}.parquet`, from one
     table directory taken at a fresh check of the table index (`db_duckdb.snapshot`);
   - `state/avatars/` to `watcher/avatars/`, for the nightly pass's icons;
   - for each past season, each path's ETag and body digest from the TBA cache's archive
     (`src.tba.cache`, read as the sweep reads it) to `watcher/past/{year}/answers.json`, so
     that the nightly pass's recheck continues the sweep's conditional asks exactly;
   - one line per object, `ADOPT <key> written|unchanged bytes=<n>`, and the row code's
     version of this image (`rows.inputs_version`, `rows.digest_version`).
   The adoption is idempotent: a run under `tick` before W2 (the fourth observation) writes
   every key, and W2's run writes only what changed since.
5. Set the production API Worker's `ROW_STORE_HOLDER` to `required` through Cloudflare's
   script settings, every other binding inherited, and read it back (as `deploy.sh
   matchday-holder` does for the rehearsal). The record's step `holder` sets `holder`
   `required` and `index_last_written_by` `watcher`.
6. Write a `resync` request to the request list, then `starter-deploy`: the production
   starter `statbotics-watcher` (wrangler.toml written with the production names, the image
   digest pushed by `watcher-image`, the sizes from `ship.env`, its workers.dev address on),
   its secrets set (below), then **armed**: `POST /arm` at its workers.dev address, with the
   bearer token derived from the starter's name and the deploy token (the hex SHA-256 of
   `statbotics-starter-arm:`, the starter's name, a colon and the token, which the starter
   holds as `PURGE_TOKEN`: no new credential, the token never sent, and the rehearsal's and
   production's starters never take each other's), sets the grant's alarm at once (the
   contract's `resources.starter.arm`). Without it the first alarm waited for the Worker's
   cron, seen 8.0 and 9.5 minutes after a deploy (Fri 12-25 23:32 and Sat 12-26 01:54 PT), and
   Cloudflare documents up to 15 minutes for a cron change; the cron stays the backstop that
   keeps the alarm going. The arm is asked again 5 s apart for at most 120 s of wall time, each
   try's time-out the smaller of 5 s and what is left (a new workers.dev address may answer
   nothing for a moment: believed, not measured; the next observation run times it). At the
   switch no answer within those 120 s, or a 401, fails the step, so the put-back runs rather
   than a first cycle left to the cron; at a later ship under a settled watcher an unanswered
   arm fails the step only when the grant's calendar is older than 150 s (no grant cycling),
   since over a cycling grant the arm changes nothing. The step `starter` sets `starter` `deployed`.
   The grant takes the request at its first alarm and starts a watcher at once on a day
   without play.
7. Wait until the calendar names a ready watcher of this release and the source `watcher`'s
   record has finished one cycle, bounded by `WRITER_SWITCH_FIRST_CYCLE_S` (900 s from the
   starter's deploy). What it holds, at the observations' figures: the deploy and its secrets
   18 to 23 s (seen), the arm and the grant's first alarm a few seconds (believed), the
   container's start and rebuild until ready 131 s (seen, alarm to ready, twice), the first
   cycle until its rows and files are handed over about 38 s (seen): about 190 s used and
   about 710 s to spare (derived). Print the first cycle's `files_written`, `rows_written`
   and the watcher's row code version beside the adoption's. Write the judging starts of the
   watcher's group, then the record `watcher`.

**The put-back.** A failure at any step from 1 on, or a bound that passes, puts the tick
back inside the same step, from the step the record names: the record becomes `returning`
at `begun`, then the way back's steps (below) that apply to the record as it stands: the
starter removed and its instances gone (if `starter` is `deployed` or the index was last
written by a watcher, that is from step 5 on); the return job (if the index was last
written by a watcher); the holder `none` (if `holder` is `required`);
the server rolled again with `WATCHER_RUNS=none` (the roll's own command with the tick's
settings, inside the ship); a full current-season cycle (if the return job ran); the five
jobs resumed; the judging starts of the tick's group, then the record `tick`. The ship
ends `ship: failed (writer-switch)`, naming the step that failed and printing each step of
the put-back. A put-back step that itself fails leaves the record at `returning` with that
step, the failure check judging `writer-switch` late at its bound, and the next ship
finishing the way back first.

From `watcher` to `watcher` (every later ship): `roll` keeps the refusal; `deploy-api-worker`
deploys `required`; `starter-deploy` deploys the new release; `handover-check` waits until
the calendar's `watcher.release` is this release and ready with `handing_over_from` null, or
the calendar names no watcher. Its bound, 600 s, counts from when the calendar first names
this release's handover: a handover begins only when none is open (`grant.ts` l.287;
derived), so behind a ship minutes before, the step first waits for the open one, bounded by
a second 600 s. A ship before which a watcher runs hands over at once; on a day without play
the next watcher started runs the new release.

From `watcher` to `tick`: the way back, below.

**The holder.** `deploy-api-worker` runs before `roll` in `make ship`. It reads the switch
record and deploys the record's `holder` (`writer_switch.py --holder`): `required` from the
step `holder` until the step `holder-none`, `none` otherwise. So at W2 it deploys `none` and step 5 makes it `required` after the drain; on the
way back it deploys `required` and the way back's step 3 alone sets `none`, after the
starter's removal. Every ship under a settled `tick` deploys `none`, as today.

### Where each job goes (the design's table), with the reasons

- **Team refresh.** The watcher asks TBA's team pages at its rebuild (`watcher.rebuild`,
  `season.team_pages`) and the nightly pass asks them every night without condition
  (`nightly.new_answers` l.202), handing changes to the watcher; the watcher publishes the
  teams every cycle as `post_process` and the prune make them (`season.published_teams`;
  derived). Two writers of the teams table would otherwise exist. A contained test holds
  the watcher's teams file and teams rows to `refresh_teams`'s over the same answers
  (believed equal from the equivalence tests, which compare with the tick's full cycle;
  the test makes it shown).
- **Icons.** The icon update writes R2 only (`icons/`, `icon_sheets/`) and keeps its state
  in Google's storage (`state/avatars/`); it takes no lock and writes no index (derived from
  `src/google/icons.py`). It moves into the nightly pass for the live seasons, its state in
  `watcher/avatars/`; a past season's icons are written by its past-season run. The icon
  update's own deletion of old sheet images (`gc_sheets`) moves with it. A past-season run
  and a nightly pass may each record a full fetch in `watcher/avatars/last_full` at once
  (each its own season): the record is read just before its write and written over the ETag
  read, read again on a lost write (`nightly._record_full_fetch`, five tries), so neither
  fails after its work.
- **The TBA sweep.** It visits one past season a day, serially (one request in flight, the
  owner's rule of 2026-07-21), and reprocesses the season when a path answered 200
  (`sweep.py`; derived). The nightly pass does the same visit after its check, its cursor in
  `watcher/sweep.json`, each path's ETag and body digest in `watcher/past/{year}/answers.json`
  (seeded by the adoption from the TBA cache's archives, renewed by each installed
  past-season result). The stored paths are the season's own, those the TBA cache keeps in
  the season's archive (`cache.archive_for`): a past-season run asks TBA's team list too, but
  stores only its season's paths, since the team list changes all year and would queue every
  season once run at each of its visits. A 304 changes nothing; a 200 whose body digest
  differs queues a past-season run for the season; a fault is a note naming the season, as
  the sweep records it. A season with no stored answers (none expected after the adoption) is
  queued for a past-season run. The cursor moves on after every visit, so a season that
  cannot be visited does not hold the others, but not past a changed season whose request
  could not be written (the request list refused whole, or changed under every try): the
  pass fails and the next night visits the season again. Row debts the sweep paid are the
  watcher's own: it sends until nothing is pending.
- **The nightly pass on a night with no watcher running** (every night from the writer
  switch to the first watch day, and every night between watch days): the grant starts the
  pass without a freeze, and the pass compares the frozen set the last watcher wrote at its
  stop. A watcher's loop freezes at its stop, after its last writes and before it gives up
  the right (`Watcher.finish`), unless it lost the right or stops with an install half done
  (whose result the grant hands to the next watcher, which freezes at its own stop); so the
  frozen set is always the state the last writer published, as the match-day watcher's
  details say ("the frozen set is the one it wrote when it last stopped"). A watcher whose
  container ended uncleanly (a host restart, a crash) froze nothing: the grant then queues a
  resynchronisation, so the next watcher, started at once on a day without play, reads the
  records again, writes the difference and freezes at its stop. The pass computes the
  seasons the watcher computes (`past.live_years`, from the past copy), so the two never
  differ by a season.
- **The nightly pass on a night with a watcher running** (a watch day that spans 03:00
  Pacific, as events abroad do): the grant asks the running watcher's freeze for the night and
  reads it back (`POST /freeze {"night"}` answered at once, `GET /freeze` at this alarm and the
  next ones), and starts the pass once the watcher names the night `frozen`. No request is held
  open for the freeze: the watcher's cycle thread takes it only after its cycle in progress and
  the pause after it. Over the whole 2026 season (the recording's 1,514 paths less the 17
  events the stand-in cannot place; 1,446 answers held, 47,780 rows) a cycle took 11.1 s and
  the freeze 0.92 s, 7.76 MB, so a call held open for it would wait up to 30.9 s against the
  grant's 10 s call bound (measured on an aarch64 Linux machine, Sat 2026-12-26, `make
  freeze-measure`). That bound is why the observations' grant gave the call up at every try
  (`freeze-refused` 12 times by Sat 00:13 PT) though the freeze itself completed each time; the
  pass on such a night now starts at the first alarm after the freeze, about one cycle after
  03:00 (derived). A freeze refused (the right lost, an install's writes not done), an ask the
  watcher does not hold (it restarted), or one not done 300 s after it was asked
  (`FREEZE_CONFIRM_MS`) is the note `freeze-refused` of the source `starter`; the grant asks
  again or waits. A freeze is never used across past-season work that came after its ask: the
  watcher drops its ask when it takes a result (`POST /past`), and the grant drops its own and
  starts no pass during a handover, while a window close is pending or while a handed result is
  not reported installed, then asks anew (`watcher-starter/test/past.test.ts`, "a freeze is
  never used across past-season work that came after its ask"). Nothing serialises a pass's start with a running watcher's or a past-season
  run's: the grant holds a pass back only during a handover or while a window close is queued,
  running or not yet installed, and runs one past-season run at a time
  (`watcher-starter/test/past.test.ts`, "three containers at once").
- **Past seasons' reprocesses, the fills, window close**: past-season runs, below.
- **The season figures fill** (SFD). It wrote every past season's file and its marker
  `state/season_figures_filled` before season-file ship 2, whose `pages-precondition` reads
  every season's season figures file and passed on Thu 2026-12-24 (seen: release `bbcd0dc2`
  shipped). 2026's file is written under 2026's new epoch by its window close, the tick's
  (`render_site_blobs`, called for the retired season; derived) or a past-season run's with
  `close`, which renders as `render_site_blobs` does, as later seasons' are. So the fill has no
  work left: it stays refused under `watcher` and leaves with Google's code at G2.
- **Health checks.** `run_invariants` runs inside every tick cycle (`src/data/main.py`
  l.282); the watcher calls none (grep of `src/watcher/`; derived). The nightly pass runs
  them over each live season it computes whole, and each past-season run over its season,
  recording `health-check-failed` and `health-check-noted` in its own source. Daily, not
  every 30 s: the checks find faults in TBA's data, whose repair is a person's, and every
  second of a cycle counts against the 5-minute bound. `make health-check-live`, which reads
  Google's snapshots, is retired at G1.
- **The dropped event.** `year_epoch.publish_past_year`, called by the tick's window close,
  removes every non-Parquet `manifest.blobs` entry of the season in its manifest write
  (`_shadowing_keys`; derived), and window close renders only the events the season holds;
  a past-season run's close result does the same in the watcher's install (the index write
  that drops the season's entries; `test_close_equals_tick_window_close` compares the two
  indexes). So `event/2026mnbt2`, which TBA dropped, is named nowhere after 2026's window
  close, whichever writer runs it. The blob collection's grace counts from its first nightly
  run that sees a file unnamed (`unnamed_since`; derived), so the object goes at the run
  after, by Wed 2026-12-30, while the collection still runs; after the writer switch it is
  kept, unnamed, until G1's removal. The owner decided on Thu 2026-12-24 that such a file is
  dropped; pages show its status line for an old link.
- **The blob collection.** It lists Google's `v2/` and R2's team parts
  (`storage.gc_versioned_blobs`; derived); after the switch nothing writes Google's `v2/`,
  so it stops with the other jobs. From W2 to G1 nothing deletes superseded files in R2: the
  watcher's superseded versions and team parts are kept. They cost at most about $2.22 a
  month (SD, "Superseded files are removed"): $0 to $6 over W2 to G1. Keeping them means the
  way back never meets a file Google's index names and R2 lacks, so the return job restores
  nothing. The nightly pass keeps a dated copy of the manifest object each night from W2
  (`watcher/index/{date}.json`), so the removal at G1 finds indexes older than 7 days.
- **The removal, at G1** (built in G1's unit, to these rules from the review): it touches
  only enumerated families (the `v2/` versions, the team parts, `hist/{e}` below the epoch of
  the season that both the index in force and the dated index of at least 7 days before
  name), never `icons/`, `icon_sheets/`, `live/`, fixed-name files or markers, and until G2
  never a file Google's `manifest.json` names, so the way back after G1 restores nothing; it runs only
  once a dated index copy at least 7 days old exists; it runs in the nightly pass holding the
  write right, which the grant gives it only when no watcher runs, and the grant starts no
  past-season run meanwhile; a planted file of every other family survives in its test.

### Past-season runs

`python -m src.watcher.past_run --year Y [--close] [--rows-only]`, in a container the grant
starts (instance `past-{Y}-{serial}`, size `NIGHTLY_INSTANCE_TYPE`), one at a time, queued in
the grant's storage, any day. It holds no write right and writes only keys no other writer
touches:

1. Ask TBA, serially, for every path the season's ingest reads (about 800 to 1,500 for a
   recent season; believed from the rebuild's asks).
2. Compute the season with the tick's steps (`season.compute_season`), the seed from the
   four seasons before (`watcher/parquet/{y}/team_years.parquet`).
3. Render the season's files as `render_site_blobs` does for a past year; compare each with
   the file under the season's epoch `e` (read through the index header); none differs:
   `unchanged`. Any differs or is missing: write every file under `e + 1`
   (`hist/{e+1}/…`, R2 only), as `year_epoch.publish_past_year` decides.
4. Write its season's record and Events order files (fixed-name, past seasons only) and its
   icons, and, under its own prefix `watcher/past_runs/{Y}-{serial}/` in the private bucket,
   the season's tables, its stored answers and the past copy's part for the season with
   `hist_epochs[Y] = e + 1`. Nothing a reader of production uses changes.
5. Hand the result to the grant: `POST /past-done {"year": Y, "serial": n, "epoch": e or
   e+1, "close": bool, "rows": true}`.

The grant hands the result to the watcher (`POST /past` to the container) with the
resynchronisation it sends once the nightly pass's check has finished, or at once on a day
without play when no check runs, starting a watcher if none runs. The watcher first checks
that every object the install reads is present (the run's `part.json` matching the result,
its tables, answers, record summary and fixed-name files; for `rows: "whole"`, the season's
installed tables) and refuses the result 409 otherwise: the grant keeps it, the failure
`past-refused`, offered again each cycle.

**A result is kept until it is installed whole.** The grant keeps each result in its own
storage, noting the watcher it was handed to, until that watcher reports the install
finished: the grant asks `GET /past` at each cycle while a result handed to the running
watcher is unreported, and lets go of each the answer names `finished`. Finished means
everything the install owes is written: the private bucket's keys (below), the season's
rows acknowledged by the row store, the index write that names the new epoch and drops the
season's entries, and the settled Events order files after it. When the watcher a result was
handed to ends first (it stopped for the day, a deploy replaced it, its host restarted, an
install raised), the grant hands the result to the next watcher, starting one on a day
without play; the install writes only what differs, so a second install of a result is the
first's remainder. Inside a watcher, an install's rows not acknowledged are built and
handed over again at the next cycle, against the record as the row store then holds it, and
its index write is handed over again until written, including after a right lost and given
again or a resynchronisation (both of which read the records again). A watcher started for a
change or a result stops by itself only once each result it was handed is installed and
reported, and never before a cycle that began after the grant saw it ready, so what the
grant hands it in the alarm that found it ready is taken first. While a result of a season
is kept, the grant starts no run of that season: a second run reads the season's epoch at
its start, and run before the first's install it would write its files under the epoch the
install then names, the names pages read as immutable.

The watcher then, at its next cycle and holding the right: **installs** the result (copies
the run's tables to `watcher/parquet/{Y}/`, its answers to `watcher/past/{Y}/answers.json`,
and merges its part into the past copy and `watcher/index_header.json`), reads the past copy
again, so its index header carries the new epoch at its next index write, which it makes
even when no file changed; with `close`, removes the season's `manifest.blobs` entries;
renders the current season whole (team files embed every season), writing only files that
changed; and sends the season's rows from `watcher/parquet/{Y}/`, built and diffed against
the season's last-sent record, behind any score's own rows. On a watch day this would add a
whole render to one cycle, which is why it waits for the night.
So the nightly check (`nightly.check` reads `Past.read(store)` at its start, l.145; derived)
always reads the copy the running watcher rendered from: a run's result changes the copy
only when the watcher installs it, after the check, and the check of the next night reads
the installed copy beside a watcher that rendered from it. `--rows-only` skips steps 1 to 4
and hands a result body of the same five fields as any run's, its season's epoch unchanged:
the watcher sends every row of the season (the fill).

**A run that ends without a result** (its container ended, killed or out of memory, with no
`/past-done`) is recorded by the grant as the failure `past-run-ended` in the source
`past-season-run`, subject the season, when it sees the instance gone. A run still going an
hour after its container started (`PAST_RUN_LIMIT_MS`, the reprocess job's hour its run
lines are judged against) is stopped by the grant and counts as such an end. The request
stays queued and runs once more at the next start the grant would give it; a second such end
leaves the failure standing and the request dropped, until a new request asks again. A
window close dropped so leaves its season unretired, the failure standing and the season
owed a close (`close_owed`): the season's next run (`make reprocess-year`) is a window close,
so its Events order files are written settled after the index write that retires it. The
partial files it wrote are under names nothing reads (`hist/{e+1}` before an install, its
own prefix), and the next run overwrites them, as `publish_past_year` does after a crashed
advance.

**Window close by a past-season run** (every trailing season's from 2027's on, and 2026's
when the writer switch comes before the tick has closed it). At Dec 28 00:00 PT the trailing
window closes, and the grant queues `past_run --year Y --close` (`past.ts` `closeDue`). A grant
whose first cycle comes after that moment records the close as done, then corrects that from
its first ready watcher: `GET /ready` answers `{"ready": true, "live_years": [...]}`
(`Watcher.years`, `past.live_years`, from the past copy), and a watcher that still computes
the trailing season holds it unretired, so the grant owes the close and queues it at once
(`closeOwedByWatcher`; nothing changes while a close is queued, running, kept or owed). A
ready answer without `live_years` is not taken as ready, and stands as the note
`ready-refused` of the source `starter` until a ready answer is. What the watcher holds rests
on one source, the index: the adoption copies as past every season before the current one
but the trailing season the adopted index names (`seed_copy.past_seasons`), whatever the
clock; the clock-based rule it replaces copied a season past its close instant whose close
had not run, so the watcher held it as past and nothing owed its close (the review of pull
request 206, H1). So a switch whose adoption and starter come after 00:00 PT while the tick,
paused, never ran the close still gets it, once (`test_watcher_window_close.py`, seen in the
contained run; `watcher-starter/test/past.test.ts`, "the trailing season's window close", over
the same contract answers `window_close`). The watcher keeps computing the trailing season
as a live season until the past copy holds it (`past.live_years`): so a watcher started
between the close's date and the install of its result (on a day without play, which Dec 28
is; at a deploy; after a restart) holds what a watcher already running holds, never dropping the
season's rows or its teams from the teams table and files, and the nightly pass, which reads
the seasons by the same rule, computes them too. The index keeps the season's
`manifest.blobs` entries and its `trailing_year` until the install: the close's result
removes the entries, empties `trailing_year` and `trailing_windows` and names the new epoch
in one index write, and the watcher then writes the season's Events order files settled,
after that index write, as window close does today (backend CLAUDE.md, "The Events order
files").

### The request list

`watcher/requests.json` in the private bucket: `{"schema": 1, "requests": [{"id", "kind":
"past-season" | "resync", "year", "close", "rows_only", "by", "at"}]}`, written by make
targets and by `writer-switch`, conditional on the ETag read, through R2's S3 interface with
the S3 key the rig derives in memory from the Cloudflare token it holds (Cloudflare's v4 object
interface ignores conditions; "Outside systems" below).
The grant reads it at each alarm (one Class B read every 30 s, about 1.05 million a year,
inside R2's free 10 million a month), moves each request into its own storage and writes the
list back without them, conditional on the ETag it read. A past-season request that asks what
one already queued and not yet running asks (the same season, close and rows-only: the
recheck and a make target the same night) is taken and dropped, with a line; one of a season
whose run is running is queued, since TBA may have changed since that run asked. The make targets: `make
reprocess-year YEAR=Y` (past-season), `make reprocess-curr-year` and `make update-curr-year`
(resync), `make row-store-fill YEAR=Y` (resync for a live season, past-season with
`rows_only` for a past one). Under a settled `tick` they run as today. No new credential and
no new route: the private bucket is already the starter's and the rig's.

### Live copies every cycle

The tick syncs the live copies at the start of every gate call (`router._sync_live_copies`,
`site_store.sync_live_copies_at_gate`); the watcher only inside an index write
(`files.write`: `desired_live_copies` before and after; derived). The live set follows the
clock (an event joins it at its start date's 00:00 UTC less 14 h). On a day with no index
write, an event entering its window would have no live copy and its page would show its
status line. The watcher now calls the sync at the start of every cycle it holds the right,
before asking TBA, with the same copy record and its conditional write; the copies it
purges are added to the cycle's purge.

### Failures, the judging of sources, and no false alert

- **Which sources are judged.** In the rehearsal's processes, by `sources.json`'s `where` as
  built. In production, by the switch record (`writer_state.GROUPS`, held to the contract's
  `judged`): under `tick` the tick, the two cycles, the four daily jobs, the reprocess job,
  the row store fill, the replay, the season figures fill and `api`; under `watcher` the
  sources `watcher`, `watcher-nightly`, `starter`, `past-season-run` and `api`; under
  `switching` and `returning` the source `writer-switch` alone. A new source
  `writer-switch`: late when the record's `bound_at` has passed; a record that moves past
  its step clears it. A new source `past-season-run` (`late` never; its failures visible
  until the season runs again).
- **Lateness from the later of the last finish and the judging start.** The failure check
  counts a source with no finish from `failures/_started.json`'s global `started`, and one
  with a finish from that finish (`failures.verdict`, `no-finish`, l.1529-1532; derived). A
  source judged again after weeks (the tick after a way back) would be late at the first
  check, and a daily job until its next run. `_started.json` gains `sources: {name: iso}`;
  every rule's lateness counts from the later of the source's last finish (or, for
  `calendar-age`, the calendar's time) and its entry. `writer-switch` writes the entries of
  the group it starts judging just before the record moves to `tick` or `watcher`, so the
  moved group is judged from that moment. A judged source with no entry is a failing item
  `no-start` (the record's moves write entries first, and the ship's `failure-init`, before
  the roll, writes `_started.json` when absent and adds any entry missing for the group the
  record judges, each written as the file's own `started`, so that the first ship neither
  hides a source already going late nor restarts its clock; none is expected). The source `watcher` is late on a
  watch day when no cycle has ever finished, counted from its entry (as built, `watch-day`
  needs a finish).
- **What stays visible**: `watcher` late after 145 s on watch days, `starter` after 150 s
  without a calendar, `watcher-nightly` after 26 h, `writer-switch` past its bound,
  `watcher-blind`, `watcher-behind`, `watcher-lease-lost`, `watcher-differs`,
  `purge-failed`, `past-season-run`'s failures; all through the failure check, the uptime
  monitor and Sentry.
- **After W3**, the API Worker answers `/v3/data/failures` and `/info` itself, from the
  private bucket (an R2 binding, read and the alert record's conditional write), with the
  verdict rules ported from `src/failures` and held to vectors the Python wrote before its
  route is removed (`backend/tests/data/failure_check_vectors.json`: records, start file,
  switch record, calendar and a time, to the verdict). The Python verdict code is removed in
  the same ship, so the rules live in one place. A source newly failing is one Sentry error,
  remembered in `failures/_alerted.json`, as now. `/info` shows the release of the API
  Worker, the starter and the running watcher, every judged source's record, the switch
  record, the calendar, the holder and the queued past-season runs. The uptime monitor's
  address is unchanged.
- **`/info` between W2 and W3** is the server's: its `HIST_EPOCHS`, `HIST_EPOCH_NEXT_MIN`
  and `TRAILING_STATUS` read Google's manifest (`backend/main.py` l.134-141, l.164-172;
  derived), which nothing writes after the switch, so they are wrong after the first
  past-season run that advances an epoch. DEPLOY.md says so; the watcher's index header is
  the record meanwhile.

### The first start over production's full state

The rehearsal always started from an empty private bucket and an empty site bucket
(`matchday/setup.py`; seen). Production's first start differs in three ways, each handled:

- **The index.** With no manifest object the watcher starts from an empty `Manifest`
  (`files.load`; derived), and its first index write would name only the first batch's
  files until the second batch's write. The adoption gives it production's manifest, so
  every index it writes names everything.
- **The records.** With empty records the watcher would send every row again and could not
  delete rows of keys TBA dropped. The adoption copies them.
- **The key.** The manifest object's key follows `CURR_YEAR` (`files.manifest_key`;
  derived), so at season prep (Nov 2027) a new season would start from no manifest. It
  becomes the one key `watcher/manifest.json`.

From the drain's end to the first watcher cycle nothing writes production: the gap without a
writer, its parts in the design's section "W2's gap without a writer". A change at TBA in that
gap reaches the site at the first cycle; W2 runs on a day without play, when that gap meets no
score.

What the first cycle writes is expected near zero (equivalence: the watcher's files and rows
equal the tick's for the same answers; measured at 16 points and 5 week-1 cycles, ARCH §1),
except the clock's files (home, Upcoming) and whatever TBA changed since the last tick.

**The first cycle's rows.** A row is sent only where its hash differs from the adopted
record's (`Rows.build`, `send.send_plan`; derived), and a row's hash is of its bytes alone
(`rows.row_hash`): the row code version decides only which rows are built again, never which
are sent. The version (`rows.inputs_version`) is a digest of every module of `src`, the
schema, Python, seven pinned packages and `CURR_YEAR`; the digest version (`digest_version`,
Python and pyarrow among its inputs) read `9b9da2a5` in both the adoption's image and the
watcher's (seen), and the two images hold the same `src` (the commit's, by `git archive` and
by Cloud Build's upload of a clean checkout) and the same pinned packages, so the two
production images are expected to build rows under one version (derived; the first cycle's
line `writer-switch: first cycle … row_code=… adopted=…` shows it). The observations' two
codes, `999d5e39764b` (the adoption, production's settings, `CURR_YEAR` 2027) and
`0def34d00504` (the rehearsal's watcher, `CURRENT_SEASON=2026`), differ by the season they
were computed for, not by the image. The rehearsal's first watcher sent 47,780 rows in 52.6 s
(908 a second, seen) because the rehearsal's setup deletes the row store's records in its
private bucket (`setup.watcher_kept`), so the watcher started from none; 47,780 is every row of
the whole 2026 recording (`make freeze-measure`, measured). Production's first cycle starts
from the adopted records: it sends the rows whose inputs moved since the tick's last publish,
none on a day without play (derived). Were the two versions to differ, every row would be built
again (47,780 for 2026 and its teams, a few hundred for 2027; 21.8 s of building for 40,293
rows on an aarch64 Linux machine, 3 to 5 times that in production's container, measured) and
still sent only where its bytes differ; were every row sent, about 53 s at 908 rows a second
(derived). Neither can raise an alert: the row store's owed rule is the tick's, judged only
under `tick`, and the watcher's group judges no row debt; the API answers from the rows sent,
byte-equal before and after. Every later ship of a new release, season-file ship 3 among
them, builds every row again the same way (`test_watcher_ship_3.py`: a new code version,
every row built, none sent).

**What it writes per score.** The release decides, in one place: every writer of the tick
and the watcher reads `settings.season_wide_left_out()` at call time (`storage`,
`site/event.py`, `site/team.py`, `watcher/files.py`; derived), whose value is the release's
default, `embedded`, in every production process: the roll, the jobs and the production
watcher's container are given no `SEASON_WIDE_FIELDS` (`watcher_deploy.container_settings`
leaves it out though `--list watcher` names it; `test_ship_target.py`,
`ProductionWatcherDeploy`). Season-file ship 3 removes the setting and makes every writer
write as under `left_out` (DEP §1, "The season-file ships"); the rehearsal is given
`left_out` (`matchday.env`) and keeps writing as after ship 3; the starter refuses `left_out`
outside a rehearsal (`watcher-starter/src/settings.ts`). Before ship 3 the production
watcher writes the embedded set, byte-equal to the tick's: the equivalence tests run under
the release's default, `embedded`, everywhere but where they name a value
(`test_watcher_equivalence.py`'s slice test and `test_watcher_render_gates.py` run both values;
`test_watcher_past_run.py`, `test_watcher_live_copies.py`, `test_watcher_adopt.py`,
`test_watcher_restart.py`, `test_watcher_nightly.py`, `test_watcher_deploy_gap.py` run
`embedded`; `test_watcher_volume.py`'s forced set runs `left_out`).

| One qualification score of the recorded season (Sat 2026-03-21 20:29:29 UTC) | Embedded (before season-file ship 3) | Left out (after it) |
|---|---|---|
| Files written | 2,212 | 45 |
| Class A writes (files, index, team part files, live copies) | 2,267 | 60 |
| Purge addresses, requests | 60 in 2 | 20 in 2 |
| Rows written | 2,658 | 2,658 |

Measured Fri 2026-12-25 on an aarch64 Linux machine, `make season-file-volume DAY=2026-03-21`
with and without `SEASON_WIDE_FIELDS=embedded` (the real watcher over the whole recording,
the second cycle of the case; 2.5 GB resident, 49 s a case). At R2's $4.50 a million Class A
writes the embedded set costs about $0.01 a score more; the season-file design's estimate of
its lateness on a loaded page is about 143 s against 118 s (weeks 2 to 8, slow host), inside
the 5 minutes. No score is played before ship 3 (the design, "What the production watcher
writes per score").

### Secrets and settings of the production starter

| Secret or setting | Home until G2 | Home from G2 |
|---|---|---|
| `TBA_AUTH_KEY` (starter, passed to its containers) | Google's secret store, set into the Worker by each ship | the Worker secret; each ship checks it is present; rotated by `make tba-key` from the environment of the one rotating |
| `PURGE_TOKEN` | the deploy token from the environment, set by each ship | the same |
| The R2 key | derived from the deploy token (`r2_api.py --derived-key`), set by each ship | the same |
| The row store's token | Google's secret store (as the roll's), set by each ship | the Worker secret; `make row-store-token` writes it to both Workers |
| Sentry | the server's project (`SENTRY_DSN_SERVER`) | the same |
| Names | `ship.env`: `WATCHER_STARTER=statbotics-watcher`, `R2_PRIVATE_BUCKET=statbotics-private`, data address `data-statbotics.popcornpenguins.com`, `WATCHER_SIZE` and `NIGHTLY_SIZE` `2x6144x8000` | the same |
| The starter's own `CURRENT_SEASON` and `TBA_URL` (`watcher-starter/src/settings.ts` requires both) | the deploy gives `CURR_YEAR` read from `backend/src/constants.py` and TBA's own address; neither is passed to a container | the same |

The image is built by `watcher_image.py` inside `make ship` (the step `watcher-image`) and
pushed to `WATCHER_STARTER`'s container repository as well as the rehearsal's.

No new credential. The production deploy (`watcher_deploy.py`) accepts only the production
names from `ship.env`; the rehearsal's (`matchday_watcher.py`, `deploy.sh`) keeps refusing
every name but the rehearsal's, so neither can deploy the other. Every ship, W1's included,
runs `python -m src.settings --check watcher` over the production container's settings (the
names `WATCHER_SETTING_NAMES` lists, with their production values) before anything changes:
a list naming `CURRENT_SEASON`, `TBA_URL` or `CLOCK_PLAN` would make the container a
rehearsal process whose R2 guard refuses production's buckets (`backend/src/settings.py`
l.326, l.347; derived), and is caught at W1, not after the tick has stopped.

## The way back, as steps

`DATA_WRITER=tick`, then `make ship`, whose `writer-switch` runs, from `watcher` to `tick`
(the same steps serve the put-back, from the step the record names). The record first
becomes `returning` at `begun`; each step is recorded (`returning`, with the step) before the
next starts, and a step that does not apply to the record as it stands (see "The switch
record") is passed over. `deploy-api-worker`, earlier in the
same ship, has deployed `required` (the record is `watcher`).

1. **The stand-down, then the removal of the production starter.** Deleting a starter does
   not stop its containers: a watcher went on cycling 10.5 and 15 minutes after its container
   application was deleted (seen, the short measurement). So nothing here waits on the
   deletion. The bound is 600 s (`WRITER_SWITCH_STARTER_GONE_S`) for the whole step. What
   happens depends on what can answer:
   - **A grant that cycles** (its script exists and its calendar is under 150 s old, the
     failure check's `calendar-age`). The ship adds a `stand-down` request to the request list
     (`writer-switch`; only it and the rehearsal's `watcher-remove` may ask one). At its next
     alarm the grant takes it and, from then on, gives the write right to no instance and
     starts nothing (no watcher, nightly pass, past-season run or successor). It asks each
     watcher to stop (`POST /stop`): the watcher hands over the cycle in progress, finishes its
     writes, freezes and exits, renewing its right until then. A watcher not ended 180 s after
     its stop was asked, or that refuses the stop that long, is destroyed, as a host restart
     ends one. A nightly pass or a past-season run is stopped at once; each writes only its own
     keys, and a past-season request stopped so is dropped with the starter, logged. When no
     instance runs and no right is held, the grant's calendar says `stood_down: true`. The ship
     waits up to 300 s for a calendar written after its request that says so, then deletes the
     starter's script and container application and waits until neither is listed.
   - **No grant that can answer**: no script (nothing, or a container application left
     alone), or a script whose grant writes no calendar (one deployed without its secrets,
     whose settings cannot be read for a cycle or for a renewal). Nothing waits for a
     stand-down that cannot come: the starter is deleted at once.
   - **A stand-down not confirmed within 300 s** (a grant that cycles but whose calendar never
     says so). The starter is deleted all the same ([Choice: a stand-down that is not
     confirmed](2026-12-24-watcher-in-production-design.md#choice-a-stand-down-that-is-not-confirmed)).
   - In the last two cases the return waits the watcher's lease (60 s) after the starter is
     gone. A watcher it left can renew nothing, so its right has ended by then, and it started
     no write in the lease's second half. Seen: the lingering watcher wrote no row and no file.
     A starter deleted by hand within the last 60 s before a ship is covered by the same wait.
   - An unconfirmed stand-down fails the step once the way back has ended: `ship: failed
     (writer-switch)`, the tick writing and the record a settled tick, so the next ship is an
     ordinary one.
   Until here every row send of the watcher was accepted. A way back an earlier ship left past
   its bound (the step failed: the starter not gone in time, an operation refused) is taken up
   by the next ship with a bound of its own, counted from then (`writer_state.resume`), so no
   hand is needed. Tests: `test_writer_switch.WayBack` (a watcher that would outlive its
   removal by 15 minutes never runs beside the return; a grant that never confirms; a starter
   deployed part way; a container application left alone; a way back left past its bound),
   `watcher-starter/test/stand_down.test.ts`.
2. **The return job** (Cloud Run job, `python -m src.watcher.return_to_tick`):
   - every object under `state/row_store/main/` from the private bucket to Google's storage
     (the watcher's records are newer than Google's);
   - each past season's record summary (`watcher/records/{year}`, renewed by every result the
     watcher installed) to `state/records/{year}`, from which the tick's publishes rebuild the
     All time pair, so the corrections made under the watcher stay in it (and a second W2's
     adoption copies them back);
   - for each past season whose result the watcher installed since the switch, its tables
     into Google's storage and `manifest.json`'s Parquet entries, and its epoch into
     `manifest.json`'s `hist_epochs` (the higher of the two), through `update_manifest` with
     `index=False`: Google's index only. The index pages read (`manifest.bin`, its team
     parts, the live copies) stays the watcher's, newer than Google's of the switch, until
     the full cycle (step 5) publishes the tick's own. In the same write, a trailing season
     the watcher retired (its window close installed: the watcher's index names no trailing
     year where Google's does) is retired in Google's index as the tick's window close retires
     it (no trailing year or windows, no entry of the season but its tables), so the tick,
     resumed, finds no close to run and closes no season twice (`test_watcher_window_close.py`).
     The past seasons are the watcher's index's (`seed_copy.past_seasons`), as at the adoption;
   - one line per object.
   Every file Google's index names is still in R2, since nothing deletes superseded files
   before G1.
3. Set the production API Worker's holder to `none`, read back.
4. Roll the server with `WATCHER_RUNS=none` (refusal off); on the way back by the ship's own
   `roll`, which has already run with the declared `tick`; on a put-back by the roll's
   command inside the step.
5. Run `reprocess-curr-year`'s full cycle (at the server, the jobs still paused) and wait for
   it; its index replaces the watcher's, naming the tick's versions, all present in R2, and
   prepared files change only by adding. No tick runs before it: a tick's cycle from Google's
   snapshot of the switch would publish the index from Google's state at the switch, and
   pages would read every live season as then.
6. Resume the five scheduler jobs. Write the judging starts of the tick's group, then the
   record `tick` with the index last written by the tick.

## The point of no return

Each condition and why:

- **The rehearsal passed.** It is the acceptance test of the watcher at match-day load (WD,
  "How it is proven"), and it runs on Google parts (the stand-in, the conductor, the setup
  and fill jobs; DEP §12), so it must run before them anyway.
- **Weeks 1 and 2 of 2027 on the watcher.** The rehearsal replays recorded traffic; only real
  match days show real clients' API latency while the watcher writes every 30 s (ARCH §2,
  "not shown") and real hosts' restarts. Keeping the way back through them costs Google's
  idle bill for a few weeks.
- **7 idle days after G1**, as SD phase 4 asks.
- **The secrets' homes at Cloudflare**, checked by the ship.
- **The owner's yes.**

What does not wait for the rehearsal: W1, W2 and W3.

## The ships

- **W1** may be several ships, one per merge, all under `DATA_WRITER=tick`. Under `tick`
  the new ship steps run their `tick` branch: `watcher-image` builds and pushes the image
  and checks the production container's settings (the image build is proven every ship);
  `writer-switch` writes the switch record `tick` if absent; `starter-deploy` checks that no
  production starter exists; `handover-check` checks the same.
- **Before W2**, each read from its own records: the routing switch in force 24 h, through
  a daily sweep, with `make cutover-report` meeting its bounds; the four observations (the
  design, "The observations made before W2"); the failure check answers 200; the calendar of
  2027 shows no event window that day. Neither 2026's window close nor season-file ship 3 is
  waited for (the owner's decision of Fri 2026-12-25); step 0 prints which of them came first.
- **Season-file ship 3 after W2** is a hand-over to a watcher of the release that leaves the
  old fields out (the design, "Season-file ship 3 under the watcher"). Its first cycle, on the
  recorded slice, under a new code version, builds all 624 rows again and sends none, and
  rewrites exactly the live season's 5 event files, its 128
  team files and its season figures file, with 3 live copies, the index and the home file
  whose stamp moved; every row and file then equals the tick's own publish under `left_out`,
  with no failure and no note recorded (`test_watcher_ship_3.py`). On production's index of
  Sun 2026-12-20 (13,173 names; 224 event files of 2027, 8,597 team files) that is about
  8,820 files and Class A writes after 2026's window close (derived), each purged only where
  it has a fixed address: the index's, the season figures file's live copy and the home
  files'. No live copy of a 2027 event exists in January (the first window opens Fri
  2027-02-19 02:00 PT, 14 h before 2027mnbt's start date at 00:00 UTC).
- **W3** carries the API Worker's failure check and `/info`. It has no date; any ship after
  W2 is a production handover of the write right, so whichever comes first (W3 or the game
  breakdown's ship after kickoff, Sat 2027-01-09) is the first.
- **G1**: `make ship` loses `build-api`, `roll`, the scheduler and Cloud Run steps and the
  rehearsal's Google parts; the billing commands read Cloudflare's figures; the Cloud Run
  service, the scheduler jobs (paused), the bucket and the secrets stay untouched. The
  removal and the nightly pass's write right for it ship here. After G1 the way back is to
  revert G1 and ship; it still restores nothing, because until G2 the removal also keeps
  every file Google's `manifest.json` (unchanged since W2) names.
- **G2**: the project deleted (`deploy.sh` decommissioning, DEP §11 finished), Google's code
  (`src/google/storage.py`'s Google side, the server's pipeline routes, the Cloud Run jobs'
  targets) and documents removed, on the owner's yes.

## Cost through the year

ARCH §4 at 6 GiB (its middle and high columns; its low column is at 4 GiB, replaced here).
The container: memory 4,066 h × 6 GiB × $0.009 = $219.6; disk $8.1; processor $17.5,
$21.4 or $41.8 by host speed; asking while idle $6.1: $251, $255, $276 (estimated from ARCH's
figures).

| Part | Low | Middle | High |
|---|---|---|---|
| Workers Paid plan | 60 | 60 | 60 |
| The container, 2 processors 6 GiB | 251 | 255 | 276 |
| Starts on days without play | 2 | 5 | 8 |
| The nightly pass | 8 | 9 | 10 |
| File writes | 0 | 0 | 1 |
| Row writes | 0 | 0 | 4 |
| Reads after purges | 0 | 3 | 19 |
| The row store's running time | 0 | 48 | 96 |
| Superseded files: kept from W2 to G1 (at most about $2.22 a month), then removed twice a year | 0 | 3 | 6 |
| Added here: past-season runs (only when a past season changes, about $0.03 each), the nightly past recheck (about 5 minutes a night), dated frozen answers (believed 20 MB a night) | 0 | 2 | 4 |
| **The year** | **321** | **385** | **484** |

The request list's reads, the API Worker's failure check (one request every 5 minutes from
the monitor) and the grant's past-season queue are inside the plan. Whether an unlisted size
is billed by the GiB and the processor is not known (ARCH 7.6); if two processors are billed
as the listed 8 GiB size, the year is $73 more. The first month's bill shows it.

## Outside systems: what stands for each, seen and believed

| System | Fake in the tests | Seen | Believed, and what follows if wrong |
|---|---|---|---|
| R2 | `site_store.FakeMirror` with ETag preconditions | conditional puts on an ETag (production's live copy record, `sync_live_copies`, every tick) | — |
| R2 through the rig (`r2_api.py`): the v4 object interface for reads and plain writes, R2's S3 interface for conditional writes | `test_fakes.CloudflareModel` | the v4 interface ignores `If-Match` and `If-None-Match` (a stale `If-Match` and `If-None-Match: *` over an existing object answered 200 and wrote; Thu 2026-12-24, `testdata/r2/conditional-*.json`); the S3 interface, signed with the key derived from the deploy token, refuses with 412 and writes nothing for `If-None-Match: *` over an existing object, a stale `If-Match` and `If-Match` on an absent object, and writes over the ETag its own GET answered (Thu 2026-12-24, `testdata/r2/s3-conditional-*.json`, `make r2-conditional-calibration`); the v4 GET answers a JSON object of 51 bytes or more with a weak ETag, `W/"<MD5>"`, which the S3 interface refuses as `If-Match` (412), one of 29 bytes and every `application/octet-stream` object with the strong one, so every ETag a conditional write is made over is read at the S3 interface (`get_tagged`, Sat 2026-12-26, `testdata/r2/object-get-weak-etag.json`) | — (a request signed with a key id that is not the account's answers 401 `Unauthorized`: seen Fri 2026-12-25, `testdata/r2/s3-get-other-key-id.json`; it fails visibly as `R2Error`) |
| The Workers R2 binding's `onlyIf` (the grant's write-back of the request list) | Cloudflare's local runtime | a `put` whose `etagMatches` does not hold returned `null` and stored nothing; the request written between the grant's read and its write-back survived and was taken once, at the next alarm (Sat 2026-12-26 00:44 PT, the observations' fourth) | — |
| Cloudflare containers | the starter's suite's machine fakes | starts of 1×6, 2×8, 1×2/4/8, 2×4 GiB; a deploy leaves running instances (Wed 2026-12-16); 2×6 GiB starts and reaches a ready watcher, five starts over two rehearsal runs, and a 2×6 GiB watcher and a 1×6 GiB nightly pass ran at once with no refusal from the account (Fri 2026-12-25, the short measurement); two 2×6 GiB watchers through a handover, twice, 12.0 GiB allocated; the nightly pass over the whole 2026 season (without icons and recheck) in 205.5 s of its 1,800 s, peak 2,232 MB; a watcher with a past-season run and a nightly pass with a past-season run, in pairs (Sat 2026-12-26, the observations) | a watcher, a nightly pass and a past-season run at once are allowed by the account (nothing in the grant serialises their starts; the three were never seen together, since the pass could not start beside a full-size watcher until the freeze was asked and confirmed); a past-season run of the largest season (2025) fits 6 GiB and its run limit (only its first 26 s seen: the stand-in held no 2025 recording). Both become seen by the next observation run: the stand-in serves a past season's recording (`make matchday-record-past SEASON=2025`) and `make matchday-past-request YEAR=2025` asks the run a few minutes before 03:00 Pacific of a watch day. The rehearsal's nightly pass over a recorded match day leaves out the icons and the past season's recheck (no match day's recording holds their paths), so a rehearsal run shows the pass's run time without them; the run time with both, over production-sized seasons, is seen only by a pass at TBA's own address (believed until then) |
| Durable Objects and the starter's Worker | Cloudflare's local runtime | alarm re-armed and calendar written each alarm (rehearsal); a new deploy's cron first fired 8.0 and 9.5 minutes after the deploy (Fri 12-25 23:32 and Sat 12-26 01:54 PT), so every deploy now arms the grant itself (`POST /arm`); a deleted starter's cron went on invoking the deleted Worker for about 4.4 minutes with no effect (Sat 12-26 02:20 PT) | a newly turned-on workers.dev address answers the deploy's arm within its 120 s (the rehearsal's conductor has reached its starter's there in every run; the time from the deploy is not measured). If wrong, the starter's deploy fails and W2 puts the tick back, visibly; seen at the first rehearsal run with this code |
| Cloudflare's Workers interface (`starter-deploy` and `handover-check` ask whether the production starter exists) | `test_fakes.CloudflareModel`, answering from the record | a settings GET of a script that does not exist answers 404 with the one error code 10007; the container applications list answers 200 with `result: []` when there is none (Fri 2026-12-25, read-only, `testdata/cloudflare/`); deleting a container application stops its running instance, but not at once: after the rehearsal's watcher-remove deleted the Worker and the application at about 10:04 UTC on Fri 2026-12-25, the instance went on cycling (its cycle lines) and billing (the account's container analytics, a 6 GiB instance a minute) until 10:15:10 UTC, about 10.5 minutes; after the second run's deletion at about 13:02 UTC, until 13:16:59 UTC, about 15 minutes. The lingering instance's cycle lines show 0 rows and 0 files written: its renewals went unanswered and its right ran out | the way back and the put-back no longer wait on the deletion: the grant retires first and its calendar is the evidence (the way back, step 1). How long a deletion can lag is not known from two cases; that the starter's `KEEP_MS` of 10 minutes (how long a container runs once its Durable Object is quiet) bounds it is believed |
| Cloud Run executions (the drain) | the deploy suite's fake gcloud | an execution's job is its label `run.googleapis.com/job`, its name the job's, a dash and five characters (Fri 2026-12-25, `testdata/gcloud/cloud-run-executions.json`) | — |
| Cloudflare purge with the deploy token | the purge fake | the zone lists `#cache_purge:edit` for the token (Wed 2026-12-23) | a refused purge is `purge-failed`, visible |
| The row store's holder | the API Worker's row store in the local runtime | the rehearsal Worker's `required` (built and tested) | — |
| TBA | the stand-in, `tests/fake_tba.py` | `post_result_time` on every 2026 match; team list ETags unchanged while a list filled | no limit at about 19 times the tick's requests (TBA states none); asks failing 145 s are `watcher-blind`. The calibration run before week 0 makes it seen |
| Cloud Scheduler, Cloud Run jobs | the deploy suite's fakes | pause and resume by name (`make pause-cron`) | a request in flight on the old revision finishes after a roll, within its request limit (Google's documents); the drain judges by the records, closed by that limit |
| Sentry | `sentry_sent`, `run_lines` | the monitor calls the primary API address's failure check | — |

Recorded in real use to keep the fakes true: the grant's lines, the watcher's journals and
each night's frozen TBA answers (dated), the adoption's and the return job's lines, every
version of the switch record.

## New entities & identifiers

| Entity | Identifier | Durability | Documented | Lifecycle |
|---|---|---|---|---|
| The writer switch | `DATA_WRITER` in `ship.env`, `tick` or `watcher` | until G2, then removed with the tick | this design; DEP | `make ship` refuses any other value |
| The switch record | `watcher/writer_state.json` in the private bucket | durable | this design; DEP | written by `writer-switch` at W1 and every step after; removed with the tick at G2 |
| The refusal | answer code `watcher-writes` | until G2 | this design | removed with the server |
| A past-season run | instance name `past-{year}-{serial}`, beside `watcher-{release 12}-{n}` and `nightly-{date}` | per run | WDD "Interfaces" (extended) | ends with its container |
| A past-season run's result | `watcher/past_runs/{year}-{serial}/…` | durable | this design | kept, as everything is kept at first |
| The request list | `watcher/requests.json`, entries by `id` (a UUID the make target or `writer-switch` makes) | entries live until the grant takes them | this design | taken entries leave the list |
| The past-season result | grant route `POST /past-done`, container routes `POST /past` and `GET /past` (the installs' report) | kept by the grant until reported installed | the grant contract file | — |
| The watcher's manifest object | `watcher/manifest.json` (was `watcher/{year}/manifest.json`) | durable | this design | the adoption writes it |
| Adopted and new keys | `watcher/parquet/{year}/{table}.parquet` (as WDD), `watcher/avatars/…`, `watcher/sweep.json`, `watcher/past/{year}/answers.json`, `watcher/index/{date}.json`, `watcher/{year}/frozen/{date}.json.zst` | durable | this design | the removal of dated copies is not planned; kept, as everything is kept at first |
| Sources | `writer-switch`, `past-season-run`; per-source starts in `failures/_started.json` | durable | `sources.json` | — |
| Kinds | failure `past-run-ended`; verdict item `no-start` | — | `failures` kinds | — |

## Contradictions between documents, and the corrections

The documents corrected at the plan's unit 8, each to say what follows:

- SD "The pipeline container and the watcher": the watcher is WD's; the three daily jobs go
  as this design's table says. SD "What leaves Google": everything, by this design's ships.
  SD "What you need to do" item 3: no purge-only token, the deploy token purges. SD "Deploys":
  the image is built by `watcher_image.py` inside `make ship`. SD phases 4 to 6: replaced by
  this design's ships. SD "Superseded files are removed": from G1.
- WD "How each constraint is met", constraint 5, and WDD "Constraint 5": after the writer
  switch nothing at Google writes.
- WD "Terms": "the cutover" becomes "the writer switch"; DEP §3's heading "The cutover"
  becomes "The routing switch"; CLAUDE.md names the two.
- WD "Cost through the year" and the server overview's watcher cost
  ([the overview](../plans/2026-12-17-server-on-cloudflare-overview.md)): ARCH §4's figures at
  6 GiB, as tabled here. Their lateness tables: ARCH §5's.
- WD "Terms" and backend CLAUDE.md "The match-day watcher": 60 writes a score, measured Fri
  2026-12-25 (`make season-file-volume`).
- WDD "Running beside production until the cutover" and the docstring of
  `src/watcher/seed_copy.py`: the past copy is made by the adoption and installed by the
  watcher from each past-season run's result. `src/watcher/store.py`'s docstring:
  `watcher/{year}/published.json` is named but nothing writes or reads it (grep); the
  manifest object is the record of what was published.
- DEP §1, "The season-file ships": season-file ship 3 and W2 come in either order; under the
  watcher season-file ship 3 is a hand-over.

## Adversarial review (folded in)

Three reviews. Two of the first draft: one read the code the design leans on (the watcher's
`files.py`, `watcher.py`, `seed_copy.py`, `past.py`, `nightly.py`; the failure check's
verdict; `site_store.publish_index`; `storage.update_manifest`; `year_epoch`; the sweep; the
grant; the Makefile's `ship`), the other looked at the external systems and their failure
modes. The third, independent, reviewed the second draft against the code, read-only
(verdict "build after changes"). Every load-bearing assumption is marked in the sections
above.

### Findings of the first two reviews and what the design now says

1. **A source late at birth** (code): `base` is the global start. Fixed by per-source
   starts, since extended to the later of the last finish and the judging start (M2 below).
2. **Live copies only at an index write** (code): fixed by a sync every cycle.
3. **Google's past reprocess writes `manifest.bin`** (code: `update_manifest` calls
   `publish_index` unconditionally): no past work at Google after the switch; past-season
   runs name nothing.
4. **The manifest object's key follows `CURR_YEAR`** (code): one key.
5. **An empty manifest at first start** (code): the adoption.
6. **A past-season result applied on a match day would add a whole render to a cycle**
   (failure modes): applied at night or on a day without play.
7. **The first start of 2×6 GiB in production** (failure modes): the first observation
   before W2.
8. **Different row code versions between the two images** (code): one whole send, printed.
9. **The recheck of past seasons starting with no ETags** would have recomputed every past
   season in the first month with today's code (failure modes): the adoption carries the
   sweep's ETags and digests over from the TBA cache's archives.
10. **`make smoke`'s update call** is refused under `watcher` (code: DEP §3, "Where the
    pipeline's own calls go"): the smoke suite leaves the update call out under `watcher`
    (unit 2).

Three findings of the first reviews were replaced by the third's: "the way back naming
removed files" and "the removal racing a writer" leave with the removal's move to G1 (M6);
"a stuck drain stops before the holder" and "a first watcher never ready, one ship away" are
replaced by the put-back (H1).

### Findings of the independent review, verified, and what the design now says

- **H1. The drain cannot pass after a failed or killed long run; a failed switch leaves no
  writer and a failure check answering 200.** Verified: `_apply_end` sets `last_finished`
  only when `normal` (`failures/__init__.py` l.1117-1118), an exception ends with
  `_write_end(normal=False)` (l.1217), a long run writes `last_started` at entry (l.1206-1207);
  the verdict judges `calendar-age` only with a calendar (l.1542-1545) and `watch-day` only
  with a finish (l.1546). Now: a run is open only until its start plus its source's
  `open_s`; every failure from step 1 on puts the tick back in the same step; the
  record's `switching` and `returning` values are judged through the source `writer-switch`;
  `test_every_failed_step_puts_the_tick_back` asserts the end state after each failing step
  and that the next ship converges with no hand step.
- **M1. The first check before W2 can never be true.** Verified: `trailing.trailing_year()`
  returns `CURR_YEAR - 1` (`src/data/trailing.py` l.45-46), and `/info` shows it
  (`backend/main.py` l.168). Now step 0 reads Google's `manifest.json`'s own `trailing_year`,
  never `CURR_YEAR - 1`; since the owner's decision of Fri 2026-12-25 it prints it rather than
  refusing on it (the design's "Differences from the code as built").
- **M2. The way back raises false alerts.** Verified: `no-finish` counts from the last finish
  when there is one (l.1529-1532). Now every rule counts from the later of the last finish
  (or the calendar's time) and the judging start, which each move of the record sets for the
  group it starts judging.
- **M3. On the way back the holder becomes `none` while the watcher writes.** Verified:
  `deploy-api-worker` (Makefile l.402) runs before `roll` (l.405), and under `none`
  `checkHolder` refuses a body carrying `holder` with 400 (`holder.ts` l.28-31). Now the
  holder follows the switch record, `required` until the way back's step 3, after the
  starter's removal.
- **M4. The adoption overwrites the index on an inferred state.** Verified from the design's
  own text (it inferred "the tick wrote last" from the drain and the starter's presence). Now
  the switch record holds `index_last_written_by`, and the adoption exits 3 unless it says
  `tick` at step `drained`.
- **M5. A past-season run renews the shared past copy before its hand-over.** Verified:
  `nightly.check` reads `Past.read(store)` at its start (`nightly.py` l.145) and compares its
  render with the published files (l.177-183). Now a run writes under its own prefix and the
  watcher installs the result after the check.
- **M6. The removal's definition.** Verified: the site bucket holds families no index names
  by key (`hist/{e}`, `icon_sheets/`, `icons/`, fixed-name files, `live/`, the marker), and
  dated index copies begin only at W2. Taken in the reviewer's simpler form: no removal
  before G1; the return job's restore branch goes. The removal's rules are recorded under
  "Where each job goes" as G1's input.
- **M7. The season-file ships are not in the design.** Verified for the volume: production
  under `embedded` writes 2,212 files a score against the rehearsal's 45, and the
  starter refuses `left_out` on a production starter (`settings.ts` l.185-193). Now the
  season-file ships are placed in the timeline; the owner decided on Fri 2026-12-25 that W2
  may come before season-file ship 3, the watcher then writing the embedded set as the tick
  does (the design's "Differences from the code as built"). **Rejected in part**: the evidence that the
  season figures fill and its marker are still to come is out of date. Season-file ship 2
  went live Thu 2026-12-24 15:27 PT (release `bbcd0dc2`) after its `pages-precondition`,
  which reads every season's season figures file, so the fill ran and no past-season run
  will find a file missing.
- **L1** (verified, `router.py` l.90, l.180, l.185): the three routes are on the refusal's
  list, the drain counts every Cloud Run job execution but the adoption's, and the test walks
  calls. **L2** (verified, `main.py` l.134-141): DEPLOY.md says `/info`'s epochs are Google's
  until W3. **L3**: a judged source without a start is `no-start`. **L4** (verified,
  `grant.ts` l.287): the handover's bound counts from when this release's handover begins.
  **L5** (verified, `settings.ts` l.219-221): a `resync` request on the request list.
  **L6**: `past-run-ended`, one more try. **L7** (verified, `settings.py` l.326, l.347):
  `--check watcher` over the production container's settings every ship. **L8**: the
  calibration run before week 0. **L9**: the adoption timed under `tick` before W2.
- **Unit 7** (pages' 30 s copies): not needed for the switch, which meets the 5-minute
  requirement at 60 s; moved to [the backlog](../backlog.md).
- **Rejected otherwise**: nothing. The note that W3 need not precede kickoff is taken.

### Findings of the second review of the build (the part that runs from W2), verified, and what the design now says

The review read the past-season runs, the install, the return job, the nightly additions,
the recheck and the starter's past-season queue against the code (verdict "not ready for
W2": three High, four Medium, six Low). Each was reproduced by a contained test that failed
before its fix (a watcher started fresh, a night with no watcher), named here.

- **H1. A past-season result handed to the watcher could be lost with nothing recorded.**
  The grant let go of a result at the watcher's 200, while the watcher held it and what its
  install owed (rows, the index write, the settled files) in memory; a watcher that stopped
  by itself (`done` did not look at the result), ended, or lost its right dropped it. Now the
  grant keeps the result until the watcher it was handed to reports the install finished
  (`GET /past`), hands it to every next watcher meanwhile, and the watcher stops by itself
  only once every result is installed and reported, and not before a cycle that began after
  the grant saw it ready; inside a watcher an install's unwritten rows and index write are
  handed over again, a right regained or a resynchronisation included; a result whose objects
  are absent is refused (`past-refused`). Tests: `test_watcher_past_run.py::test_a_result_handed_to_a_fresh_watcher_is_installed_whole_and_reported`,
  `::test_a_result_whose_rows_failed_is_not_finished_until_they_are_sent`,
  `::test_a_runs_season_paths_stored_and_a_result_that_cannot_be_installed_refused`; `past.test.ts` "keeps a handed
  result until a watcher reports it finished…".
- **H2. On a night with no watcher, the nightly pass failed before any of its jobs** (no
  frozen set: only `/freeze` wrote one). Now a watcher freezes at its stop, after its last
  writes (`Watcher.finish`); a watcher that ended uncleanly makes the grant queue a
  resynchronisation, whose watcher freezes at its stop; the pass reads its seasons from the
  past copy, as the watcher does. Test: `test_watcher_nightly.py::test_a_night_with_no_watcher_finds_the_last_watcher_equal`
  (the watcher stopped through its loop); `past.test.ts` "a watcher that ended uncleanly is
  followed by a resynchronisation".
- **H3. A watcher started between a window close's date and its install dropped the retiring
  season** (its rows, its teams, from what is published). Now the trailing season stays a
  live season of the watcher and of the pass until the past copy holds it
  (`past.live_years`), and the index keeps `trailing_year` until the install. Test:
  `test_watcher_past_run.py::test_a_watcher_started_after_the_close_keeps_the_retiring_season`.
- **M1. The return job replaced the pages' index with Google's of W2.** Now it writes
  Google's `manifest.json` only (`update_manifest(..., index=False)`), and the way back runs
  the full cycle before the scheduler jobs resume, so no tick publishes from Google's state of
  the switch first. Tests: `test_watcher_return.py::test_return_leaves_the_pages_index_and_returns_the_record_summaries`,
  `test_writer_switch.py::test_no_tick_runs_before_the_full_cycle_has_published` and the
  way back's order tests.
- **M2. The return job left Google's record summaries old.** Now it returns each past
  season's summary to `state/records/{year}` (the same test as M1).
- **M3. A season once run was queued again at every visit of the recheck**, its stored
  answers holding TBA's team list. Now a run stores only its season's own paths. Test:
  `test_watcher_past_run.py::test_a_runs_season_paths_stored_and_a_result_that_cannot_be_installed_refused`.
- **M4. Two runs of one season could write different bytes under one epoch pages read.** Now
  the grant starts no run of a season while a result of it is kept. Test: `past.test.ts`
  "starts no run of a season while a result of that season is kept…".
- **L1** `last_full` written by a run and a pass at once: read again on a lost write
  (`test_watcher_nightly.py::test_a_past_season_run_and_a_pass_at_once_keep_each_others_full_fetch`).
  **L2** the recheck's cursor no longer moves past a season whose request could not be
  written (`::test_a_season_whose_request_could_not_be_written_is_visited_again`). **L3**
  `/freeze` drains the writers before it computes the digests, and answers 409 while an
  install's writes are not all done. **L4** a run past an hour is stopped and counts as ended
  without a result (`past.test.ts` "a run that passes its time limit…"). **L5** a dropped
  window close makes the season's next run a window close ("a window close dropped after
  its tries…"). **L6** a request equal to one queued and not running is dropped ("takes and
  drops a request equal…").
- **Found while fixing, in the same lens (state held per process): the records of one
  season forgotten at every season's load.** `Rows.load` forgot every record held, so with
  two live seasons (Nov 6 to Dec 28 each year, and now after a close until its install), and
  at every past season's rows, the next record write of another season was made as for an
  absent record and refused as another writer's (`watcher-lease-lost`). Now a load forgets
  only its season's records. Test: `test_watcher_past_run.py::test_records_read_again_with_two_live_seasons_are_written_over_their_own_versions`.
- **The files the review did not reach** (`instance.ts`, `lease.ts`, `record.ts`, the rig's
  `requests_list.py`), read with the same attack: no defect verified. The instance records an
  end once and reports it to the grant; the right is freed with its holder's end; the record's
  failure kinds are the backend's; the rig's additions are conditional and checked whole.

### Per-lens disposition

1. **Identity**: new identifiers listed in "New entities & identifiers", the switch record
   among them; none ephemeral used as a key (the past-season instance name is operational,
   the season and serial are the key of a result).
2. **Single source of knowledge**: `DATA_WRITER` is the one home of the declared state, from
   which `WATCHER_RUNS` is derived; the switch record is the one home of the actual state,
   from which the holder, the judged group and the adoption's permission are read; hist
   epochs keep one home, the index header in the past copy, which only the watcher installs
   into; the failure check's rules move to the API Worker and the Python copy is removed in
   the same ship, held to vectors the Python wrote.
3. **State and caching**: the write right, the index ETag, the records and the switch record
   are the strongly consistent guards; the request list is conditional on its ETag; nothing
   gates on an eventually consistent read; no run is gated on a record a failed run leaves
   open. No manual coherency step: the ship converges every time, from the record.
4. **Config and secrets**: names and sizes in `ship.env`; secrets in Worker secrets and
   Google's store until G2, never in files; a missing secret fails the ship's check; the
   production container's settings are checked every ship. Pass.
5. **Layering**: past-season runs and the adoption live in `src/watcher/`; the refusal in
   `settings`; the switch in the rig's `writer_switch.py`; the failure check in the API
   Worker, which already answers that path. External posture: TBA's rate and the container
   limits are believed until the calibration run and the observations.
6. **Succession**: the tick, the daily jobs, the blob collection, the Python failure check,
   `health-check-live`, the rehearsal's Google parts and the Google code each have their end
   (W2, W3, G1, G2); the season-file ships are placed beside W2, season-file ship 3 before
   or after it.
7. **Vocabulary**: "the routing switch" and "the writer switch" replace "the cutover"'s
   senses; this design's ships are W1 to W3, the season-file ships named in full;
   "past-season run" is distinct from "reprocess" (the Google job); "the put-back" and "the
   way back" share steps and differ in their trigger.
8. **Security invariants**: security-neutral. No new credential; secrets are set from the
   environment or the secret store, never printed or committed; the R2 key's reach over
   production's buckets is as before (the owner's decision of Tue 2026-12-22).
9. **Proportionality**: the refusal, the drain, the switch record and the adoption earn their
   cost against a lost index or two writers; the waits are bounded and their bounds are
   settings; no operator step is added (the make targets keep their names). Not worth their
   cost before G1, and dropped: the removal and the return job's restore branch. Rejected as
   not worth it: a store-side guard on prepared files against Google writers (the refusal
   and the paused jobs cover a period that ends at G1), and a standby watcher (Choice 3
   stands).
