# The watcher in production, and Google retired: details

The working behind [the design](2026-12-24-watcher-in-production-design.md), sectioned like
it. Marks: **measured** (with the repository's code or on the real service), **seen** (in an
answer, a log or production's behaviour), **derived** (read from the code at `a50831e6`,
file and function named), **believed** (inferred or documented; the first suspect when
evidence disagrees). Abbreviations: **WD** [the watcher's design](2026-12-23-match-day-watcher-design.md),
**WDD** [its details](2026-12-23-match-day-watcher-design-details.md), **SD**
[the server design](2026-12-16-server-on-cloudflare-design.md), **DEP**
[DEPLOY.md](../rig/deploy/DEPLOY.md), **DR** [DATA-REFRESH.md](../rig/DATA-REFRESH.md),
**ARCH** [the architecture page](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md).

## The design

### One writer: what writes production's data, and what refuses a second writer

What a writer touches that another could also touch, and the guard on each:

| Shared object | Written by | Guard against a second writer |
|---|---|---|
| Rows in the row store `main` | the holder | `ROW_STORE_HOLDER=required`: a send without a holder number is 400, one below the highest seen 409 (`api-worker/src/row_store/holder.ts` `checkHolder`; derived) |
| `manifest.bin` and the live copies | the holder | the watcher writes it over the ETag it last read or wrote (`site_store.publish_index(held=…)`); the tick writes it unconditionally (`held is None`; derived). So a tick write after the switch would replace the watcher's index and the watcher's next write would fail as `watcher-lease-lost` |
| The watcher's manifest object, the row store's last-sent records and ledger in R2 | the holder | written over the ETag last read (`files._keep_manifest`, `record`; derived) |
| Fixed-name files of live seasons (home, records, Events order) | the holder | written only after a conditional index write proved the right (`files.write`; derived) |
| `hist/{e}/…` of a past season, `watcher/parquet/{year}/…`, the past copy, past seasons' fixed-name files | one past-season run of that season at a time (the grant starts one at a time) | names never read until an index header names the epoch; disjoint from the watcher's keys |
| `icons/`, `icon_sheets/` | the nightly pass | one nightly pass a date (the grant's `nightly.date`; derived from `grant.ts`); disjoint from every other writer |

**The refusal.** Under `DATA_WRITER=watcher` the server's setting `WATCHER_RUNS` is `starter`
(derived from `DATA_WRITER` by the Makefile, the one home of the fact). A function
`settings.refuse_when_watcher_writes(entry)` raises `WatcherWrites` at the top of every
writing entry point, before any lock or store call: the gate `GET /v3/site/update_curr_year`,
`/v3/data/reset_curr_year`, `/v3/data/update_curr_year` (and `_debug`),
`/v3/data/refresh_teams`, `/v3/data/revalidate_tba`, `/v3/data/gc_blobs`,
`/v3/data/update_icons`, `/v3/data/pay_owed`, `reprocess_year`'s job entry, and the mains of
`src.row_store.fill`, `src.site.season_figures_fill` and the records and Events order fills.
A route answers 409 `{"detail": "the watcher writes production's data", "code":
"watcher-writes"}`; a job exits 2 with the same words. `src.row_store.replay` (store `replay`
only) and `src.watcher.seed_copy` (private bucket, at the adoption) are not refused. A test
enumerates the server's routes and the job mains that reach a store write and fails on one
not calling the refusal (`test_watcher_writes_refusal.py`).

The refusal is the first layer; pausing the scheduler jobs is the second; the row store's
holder the third, for rows only. Prepared files have no store-side guard against an
unconditional writer, which is why the refusal is in code at every entry point rather than
in the scheduler's state alone.

### The writer switch, step by step (`make ship` step `writer-switch`)

Every ship runs `writer-switch` after `roll`; what it does depends on `DATA_WRITER` and on
the state it reads (the live revision's `WATCHER_RUNS`, the starter's presence). It brings
production to the declared state and does nothing when it is there.

From `tick` to `watcher` (ship 2):

1. `roll` (the existing step) has rolled the server with `WATCHER_RUNS=starter`: the refusal
   is on, and the failure check judges the watcher's sources, not the tick's.
2. Write each newly judged source's start into `failures/_started.json` (`sources`, below).
3. Pause the five Cloud Scheduler jobs, by name, with no pause window.
4. **Drain**: wait until no run of the tick, the two cycles or a daily job is open (each
   record's `last_started` not after its `last_finished`, read from the private bucket) and
   no Cloud Run job execution of the reprocess, fill or season-figures jobs is running,
   reading every 15 s, bounded by 1,800 s (the tick's `deadline_s`). Past the bound the step
   fails, with each open run named; nothing further is done; the server still refuses and
   the site keeps serving the last data. The next ship starts again at step 1.
5. **The adoption** (Cloud Run job, the release's image, `python -m src.watcher.adopt`; it
   holds Google's identity and the R2 key, as the reprocess job does):
   - Google's `manifest.json` (read by generation) to `watcher/manifest.json` in the
     private bucket, unconditionally (the tick wrote last; the drain proved it);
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
6. Set the production API Worker's `ROW_STORE_HOLDER` to `required` through Cloudflare's
   script settings, every other binding inherited, and read it back (as `deploy.sh
   matchday-holder` does for the rehearsal).
7. `starter-deploy`: the production starter `statbotics-watcher` (wrangler.toml written with
   the production names, the image digest pushed by `watcher-image`, the sizes from
   `ship.env`), its secrets set (below), and the grant's state seeded with a pending
   resynchronisation so that it starts a watcher at once on a day without play.
8. Wait until the calendar names a ready watcher of this release and the source `watcher`'s
   record has finished one cycle, bounded by 900 s (108.5 s measured from start to ready on
   a slow host, plus TBA's asks for every path, plus margin). Print the first cycle's
   `files_written`, `rows_written` and the watcher's row code version beside the adoption's.

From `watcher` to `watcher` (every later ship): `roll` keeps the refusal; `deploy-api-worker`
deploys `required` (the live server already refuses, read from the live revision);
`starter-deploy` deploys the new release; `handover-check` waits until the calendar's
`watcher.release` is this release and ready with `handing_over_from` null, or the calendar
names no watcher, bounded by 600 s. A ship before which a watcher runs hands over at once; on
a day without play the next watcher started runs the new release.

From `watcher` to `tick`: the way back, below.

`deploy-api-worker` runs before `roll` in `make ship`. Its holder value is therefore
`required` only when `DATA_WRITER=watcher` and the live revision already refuses; at ship 2
it deploys `none` and step 6 makes it `required` after the drain. Ship 1 and every ship under
`tick` deploy `none`, as today.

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
  `watcher/avatars/`; a past season's icons are written by its past-season run.
- **The TBA sweep.** It visits one past season a day, serially (one request in flight, the
  owner's rule of 2026-07-21), and reprocesses the season when a path answered 200
  (`sweep.py`; derived). The nightly pass does the same visit after its check, its cursor in
  `watcher/sweep.json`, each path's ETag and body digest in `watcher/past/{year}/answers.json`
  (seeded by the adoption from the TBA cache's archives, renewed by each past-season run).
  A 304 changes nothing; a 200 whose body digest differs queues a past-season run for the
  season; a fault is a note naming the season, as the sweep records it. A season with no
  stored answers (none expected after the adoption) is queued for a past-season run. Row
  debts the sweep paid are the watcher's own: it sends until nothing is pending.
- **Past seasons' reprocesses, the fills, window close**: past-season runs, below.
- **Health checks.** `run_invariants` runs inside every tick cycle (`src/data/main.py`
  l.282); the watcher calls none (grep of `src/watcher/`; derived). The nightly pass runs
  them over each live season it computes whole, and each past-season run over its season,
  recording `health-check-failed` and `health-check-noted` in its own source. Daily, not
  every 30 s: the checks find faults in TBA's data, whose repair is a person's, and every
  second of a cycle counts against the 5-minute bound. `make health-check-live`, which reads
  Google's snapshots, is retired at G1.
- **The dropped event.** `year_epoch.publish_past_year`, called by window close, removes
  every non-Parquet `manifest.blobs` entry of the season in its manifest write
  (`_shadowing_keys`; derived), and window close renders only the events the season holds,
  so `event/2026mnbt2`, which TBA dropped, is named nowhere after Mon 2026-12-28. Pages then
  show its status line for an old link, which is what the owner decided on Thu 2026-12-24.
  `check-prepared` in the next ship confirms the index names it nowhere.
- **The blob collection.** It lists Google's `v2/` and R2's team parts (`storage.gc_versioned_blobs`;
  derived); after the switch nothing writes Google's `v2/`, so it stops with the other jobs.
  Superseded R2 files are left for the removal ([SD, "Superseded files are removed"](2026-12-16-server-on-cloudflare-design.md#superseded-files-are-removed)):
  twice a year, in May a week after the championship and in December, and once on the first
  night after ship 2 on which no watcher runs. It lists the site bucket once and deletes each
  versioned file written more than 7 days before that neither the index in force nor the
  index as it stood 7 days before names (the nightly pass keeps a dated copy of the manifest
  object each night, `watcher/index/{date}.json`). It runs in the nightly pass while that
  pass holds the write right, which the grant gives it only when no watcher runs, so no
  writer can name a file again while it deletes. A removal that finds no such night within
  30 days of its date is the note `removal-waiting`. Superseded files cost at most about
  $2.22 a month before a removal (SD).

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
4. Write the season's tables to `watcher/parquet/{Y}/`, its record and Events order files
   (fixed-name, past seasons only), its icons, `watcher/past/{Y}/answers.json`, and renew
   the past copy and `watcher/index_header.json` with `hist_epochs[Y] = e + 1`.
5. Hand the result to the grant: `POST /past-done {"year": Y, "epoch": e or e+1, "close":
   bool, "rows": true}`.

The grant hands the result to the watcher (`POST /past` to the container) with the
resynchronisation it sends once the nightly pass's check has finished, or at once on a day
without play, starting a watcher if none runs. Never before the check ends: the check
computes from the past copy it read at its start, and a copy renewed under it would read as
`watcher-differs`.
The watcher then, at its next cycle and holding the right: reads the past copy again, so its
index header carries the new epoch at its next index write, which it makes even when no file
changed; with `close`, removes the season's `manifest.blobs` entries; renders the current
season whole (team files embed every season), writing only files that changed; and sends
the season's rows from `watcher/parquet/{Y}/`, built and diffed against the season's
last-sent record, behind any score's own rows. On a watch day this would add a whole render
to one cycle, which is why it waits for the night. `--rows-only` skips steps 1 to 4 and
hands `{"year": Y, "rows": "whole"}`: the watcher sends every row of the season (the fill).

**Window close from 2027's on.** At Dec 28 00:00 PT the watcher stops computing the trailing
season (`watcher.years`, `trailing.is_live_year`; derived) and its `trailing_year` and
`trailing_windows` empty in the next index (`watcher._header`; derived). Its `manifest.blobs`
entries stay, so pages keep reading its files. The grant queues `past_run --year Y --close`
at that moment; its result removes the entries in the same index write that names the new
epoch, and the watcher then writes the season's Events order files settled, after that index
write, as window close does today (backend CLAUDE.md, "The Events order files").

### The request list

`watcher/requests.json` in the private bucket: `{"schema": 1, "requests": [{"id", "kind":
"past-season" | "resync", "year", "close", "rows_only", "by", "at"}]}`, written by make
targets with the R2 key the rig holds, conditional on the ETag read. The grant reads it at
each alarm (one Class B read every 30 s, about 1.05 million a year, inside R2's free 10
million a month), moves each request into its own storage and writes the list back without
them, conditional on the ETag it read. The make targets: `make reprocess-year YEAR=Y`
(past-season), `make reprocess-curr-year` and `make update-curr-year` (resync), `make
row-store-fill YEAR=Y` (resync for a live season, past-season with `rows_only` for a past
one). Under `DATA_WRITER=tick` they run as today. No new credential and no new route: the
private bucket is already the starter's and the rig's.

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

- **Which sources are judged.** `sources.json`'s `where` (as built for the watcher's three)
  is added to the tick, the two cycles and the four daily jobs: `["none", "plain"]`, so they
  are judged under `tick` and in the rehearsal's plain process as today, and not under
  `starter`. A new source `past-season-run` (`late` never, failures visible until the season
  runs again, `where: ["starter"]`). Removal and icons record under `watcher-nightly`.
- **Lateness from when a source began to be judged.** The failure check counts a source
  with no finish from `failures/_started.json`'s global `started` (`failures.verdict`,
  `base`; derived), set once long ago. Under `starter`, `watcher-nightly` (rule `no-finish`,
  26 h) would be late at once and the uptime monitor would mail. `_started.json` gains
  `sources: {name: iso}`; a source's lateness counts from its own entry, and a judged source
  with no entry is not late. Step 2 of the switch writes the entries; the ship's
  `failure-init` adds any missing. The same rule makes the source `watcher` late on a watch
  day when no cycle has ever finished (as built, `watch-day` needs a finish).
- **What stays visible**: `watcher` late after 145 s on watch days, `starter` after 150 s
  without a calendar, `watcher-nightly` after 26 h, `watcher-blind`, `watcher-behind`,
  `watcher-lease-lost`, `watcher-differs`, `purge-failed`, `past-season-run`'s failures,
  `removal-waiting`; all through the failure check, the uptime monitor and Sentry.
- **After ship 3**, the API Worker answers `/v3/data/failures` and `/info` itself, from the
  private bucket (an R2 binding, read and the alert record's conditional write), with the
  verdict rules ported from `src/failures` and held to vectors the Python wrote before its
  route is removed (`backend/tests/data/failure_check_vectors.json`: records, start file,
  calendar and a time, to the verdict). The Python verdict code is removed in the same ship,
  so the rules live in one place. A source newly failing is one Sentry error, remembered in
  `failures/_alerted.json`, as now. `/info` shows the release of the API Worker, the
  starter and the running watcher, every judged source's record, the calendar, the holder
  and the queued past-season runs. The uptime monitor's address is unchanged.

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

From the drain's end to the first watcher cycle nothing writes production: the adoption
(its largest part the past seasons' tables, not timed) and the watcher's start (54 to 108 s
measured, plus its asks). A change at TBA in that gap reaches the site at the first cycle;
ship 2 runs on a day without play, when that gap meets no score.

What the first cycle writes is expected near zero (equivalence: the watcher's files and rows
equal the tick's for the same answers; measured at 16 points and 5 week-1 cycles, ARCH §1),
except the clock's files (home, Upcoming) and whatever TBA changed since the last tick. The
row code version can differ between the server's image (Cloud Build) and the watcher's
(`watcher_image.py`, packages by `uv`) if their Python or package versions differ; the rows
are then sent once more (about 40,000 for 2027, under a minute at 800 rows a second and
about 3 minutes at 226; believed), not a failure.

### Secrets and settings of the production starter

| Secret or setting | Home until G2 | Home from G2 |
|---|---|---|
| `TBA_AUTH_KEY` (starter, passed to its containers) | Google's secret store, set into the Worker by each ship | the Worker secret; each ship checks it is present; rotated by `make tba-key` from the environment of the one rotating |
| `PURGE_TOKEN` | the deploy token from the environment, set by each ship | the same |
| The R2 key | derived from the deploy token (`r2_api.py --derived-key`), set by each ship | the same |
| The row store's token | Google's secret store (as the roll's), set by each ship | the Worker secret; `make row-store-token` writes it to both Workers |
| Sentry | the server's project (`SENTRY_DSN_SERVER`) | the same |
| Names | `ship.env`: `WATCHER_STARTER=statbotics-watcher`, `R2_PRIVATE_BUCKET=statbotics-private`, data address `data-statbotics.popcornpenguins.com`, `WATCHER_SIZE` and `NIGHTLY_SIZE` `2x6144x8000` | the same |

No new credential. The production deploy (`watcher_deploy.py`) accepts only the production
names from `ship.env`; the rehearsal's (`matchday_watcher.py`, `deploy.sh`) keeps refusing
every name but the rehearsal's, so neither can deploy the other.

## The way back, as steps

`DATA_WRITER=tick`, then `make ship`, whose `writer-switch` runs, from `watcher` to `tick`:

1. Remove the production starter and its container application. The running watcher's
   container ends; its write right ends with it or within 60 s (`WATCHER_LEASE_S`); it starts
   no write with less than half the lease left. Wait until the container list names no
   instance, bounded by 300 s.
2. **The return job** (Cloud Run job, `python -m src.watcher.return_to_tick`):
   - every object under `state/row_store/main/` from the private bucket to Google's storage
     (the watcher's records are newer than Google's);
   - for each past season a past-season run changed since the switch, its tables into
     Google's storage and `manifest.json`'s Parquet entries, and its epoch into
     `manifest.json`'s `hist_epochs` (the higher of the two), through `update_manifest`;
   - every `manifest.json` entry whose R2 object is absent (the removal deleted it) copied
     from Google's object, which nothing deletes after the switch;
   - one line per object.
3. Set the production API Worker's holder to `none`, read back.
4. The roll already set `WATCHER_RUNS=none` (refusal off, the tick's sources judged, their
   starts written).
5. Resume the five scheduler jobs.
6. Run `reprocess-curr-year`'s full cycle and wait for it; its index replaces the watcher's,
   naming the tick's versions, all present in R2 (step 2), and prepared files change only by
   adding.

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

What does not wait for the rehearsal: ships 1, 2 and 3.

## The ships

- **Ship 1** may be several ships, one per merge, all under `DATA_WRITER=tick`. Under `tick`
  the new ship steps run their `tick` branch: `watcher-image` builds and pushes the image (the
  image build is proven every ship); `starter-deploy` checks that no production starter
  exists; `handover-check` checks the same.
- **Before ship 2**, each checked by the step's own reads where the ship can read it: window
  close has run (`make info`: `TRAILING_YEAR` null); the routing switch has been in force 24 h
  with `make cutover-report` meeting its bounds; `make matchday-watcher` has started this
  release's image at `2x6144x8000` on the rehearsal's resources and seen it ready (the size has
  never been started); the failure check answers 200; the calendar of 2027 shows no event
  window that day.
- **Ship 3** carries the API Worker's failure check and `/info`. As a ship after the switch,
  it is the first production handover of the write right, before kickoff (Sat 2027-01-09),
  when the game breakdown's ship and team lists arrive.
- **G1**: `make ship` loses `build-api`, `roll`, the scheduler and Cloud Run steps and the
  rehearsal's Google parts; the billing commands read Cloudflare's figures; the Cloud Run
  service, the scheduler jobs (paused), the bucket and the secrets stay untouched.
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
| The container, 2 vCPU 6 GiB | 251 | 255 | 276 |
| Starts on days without play | 2 | 5 | 8 |
| The nightly pass | 8 | 9 | 10 |
| File writes | 0 | 0 | 1 |
| Row writes | 0 | 0 | 4 |
| Reads after purges | 0 | 3 | 19 |
| The row store's running time | 0 | 48 | 96 |
| Superseded files until removal | 0 | 1 | 3 |
| Added here: past-season runs (only when a past season changes, about $0.03 each), the nightly past recheck (about 5 minutes a night), dated frozen answers (believed 20 MB a night) | 0 | 2 | 4 |
| **The year** | **321** | **383** | **481** |

The request list's reads, the API Worker's failure check (one request every 5 minutes from
the monitor) and the grant's past-season queue are inside the plan. Whether an unlisted size
is billed by the GiB and the processor is not known (ARCH 7.6); if two processors are billed
as the listed 8 GiB size, the year is $73 more. The first month's bill shows it.

## Outside systems: what stands for each, seen and believed

| System | Fake in the tests | Seen | Believed, and what follows if wrong |
|---|---|---|---|
| R2 | `site_store.FakeMirror` with ETag preconditions | conditional puts on an ETag (production's live copy record, `sync_live_copies`, every tick) | — |
| Cloudflare containers | the starter's suite's machine fakes | starts of 1×6, 2×8, 1×2/4/8, 2×4 GiB; a deploy leaves running instances (Wed 2026-12-16) | 2×6 GiB starts (checked before ship 2); host restarts at an irregular rate (Cloudflare's documents; none in 85 min) |
| Durable Objects | Cloudflare's local runtime | alarm re-armed and calendar written each alarm (rehearsal) | — |
| Cloudflare purge with the deploy token | the purge fake | the zone lists `#cache_purge:edit` for the token (Wed 2026-12-23) | a refused purge is `purge-failed`, visible |
| The row store's holder | the API Worker's row store in the local runtime | the rehearsal Worker's `required` (built and tested) | — |
| TBA | the stand-in, `tests/fake_tba.py` | `post_result_time` on every 2026 match; team list ETags unchanged while a list filled | no limit at about 19 times the tick's requests (TBA states none); asks failing 145 s are `watcher-blind` |
| Cloud Scheduler, Cloud Run jobs | the deploy suite's fakes | pause and resume by name (`make pause-cron`) | a request in flight on the old revision finishes after a roll (Google's documents); the drain judges by the records, not by this |
| Sentry | `sentry_sent`, `run_lines` | the monitor calls the primary API address's failure check | — |

Recorded in real use to keep the fakes true: the grant's lines, the watcher's journals and
each night's frozen TBA answers (dated), the adoption's and the return job's lines.

## New entities & identifiers

| Entity | Identifier | Durability | Documented | Lifecycle |
|---|---|---|---|---|
| The writer switch | `DATA_WRITER` in `ship.env`, `tick` or `watcher` | until G2, then removed with the tick | this design; DEP | `make ship` refuses any other value |
| The refusal | answer code `watcher-writes` | until G2 | this design | removed with the server |
| A past-season run | instance name `past-{year}-{serial}`, beside `watcher-{release 12}-{n}` and `nightly-{date}` | per run | WDD "Interfaces" (extended) | ends with its container |
| The request list | `watcher/requests.json`, entries by `id` (a UUID the make target makes) | entries live until the grant takes them | this design | taken entries leave the list |
| The past-season result | grant route `POST /past-done`, container route `POST /past` | as the routes | the grant contract file | — |
| The watcher's manifest object | `watcher/manifest.json` (was `watcher/{year}/manifest.json`) | durable | this design | the adoption writes it |
| Adopted and new keys | `watcher/parquet/{year}/{table}.parquet` (as WDD), `watcher/avatars/…`, `watcher/sweep.json`, `watcher/past/{year}/answers.json`, `watcher/index/{date}.json`, `watcher/{year}/frozen/{date}.json.zst` | durable | this design | the removal of dated copies is not planned; kept, as everything is kept at first |
| A source | `past-season-run`; per-source starts in `failures/_started.json` | durable | `sources.json` | — |
| A note | `removal-waiting` | — | `failures` kinds | — |

## Contradictions between documents, and the corrections

The documents corrected at the plan's unit 8, each to say what follows:

- SD "The pipeline container and the watcher": the watcher is WD's; the three daily jobs go
  as this design's table says. SD "What leaves Google": everything, by this design's ships.
  SD "What you need to do" item 3: no purge-only token, the deploy token purges. SD "Deploys":
  the image is built by `watcher_image.py` inside `make ship`. SD phases 4 to 6: replaced by
  this design's ships.
- WD "How each constraint is met", constraint 5, and WDD "Constraint 5": after the writer
  switch nothing at Google writes.
- WD "Terms": "the cutover" becomes "the writer switch"; DEP §3's heading "The cutover"
  becomes "The routing switch"; CLAUDE.md names the two.
- WD "Cost through the year" and the server overview's watcher cost
  ([the overview](../plans/2026-12-17-server-on-cloudflare-overview.md)): ARCH §4's figures at
  6 GiB, as tabled here. Their lateness tables: ARCH §5's.
- WD "Terms" and backend CLAUDE.md "The match-day watcher": 61 writes a score, measured
  (`make season-file-volume`).
- WDD "Running beside production until the cutover" and the docstring of
  `src/watcher/seed_copy.py`: the past copy is made by the adoption and renewed by every
  past-season run. `src/watcher/store.py`'s docstring: `watcher/{year}/published.json` is
  named but nothing writes or reads it (grep); the manifest object is the record of what
  was published.

## Adversarial review (folded in)

Two reviews of the first draft. One read the code the design leans on (the watcher's
`files.py`, `watcher.py`, `seed_copy.py`, `past.py`, `nightly.py`; the failure check's
verdict; `site_store.publish_index`; `storage.update_manifest`; `year_epoch`; the sweep; the
grant; the Makefile's `ship`). The other looked at the external systems and their failure
modes. Every load-bearing assumption is marked in the sections above.

### Findings and what the design now says

1. **A source late at birth** (code): `base` is the global start, so a source judged for the
   first time with no finish is late at once. Fixed by per-source starts.
2. **Live copies only at an index write** (code): fixed by a sync every cycle.
3. **The way back naming removed files** (code and failure modes): fixed by the return job's
   copy from Google.
4. **Google's past reprocess writes `manifest.bin`** (code: `update_manifest` calls
   `publish_index` unconditionally): no past work at Google after the switch; past-season
   runs name nothing.
5. **The manifest object's key follows `CURR_YEAR`** (code): one key.
6. **An empty manifest at first start** (code): the adoption.
7. **A past-season result applied on a match day would add a whole render to a cycle**
   (failure modes): applied at night or on a day without play.
8. **The removal racing a writer** (failure modes: R2 has no delete conditional on a
   generation as Google has; believed from R2's documents): the removal runs only while the
   nightly pass holds the write right and no watcher runs.
9. **The first start of 2×6 GiB in production** (failure modes): a container start on the
   rehearsal's resources before ship 2.
10. **A stuck drain** (failure modes): bounded at 1,800 s; the step fails before the
    adoption and before the holder changes, leaving the site serving and the next ship to
    finish.
11. **A first watcher that never becomes ready at ship 2** (failure modes): the step fails
    after 900 s; data stays as last written, the `watcher` and `starter` sources say so,
    and the way back is one ship away. Ship 2 runs on a day without play, when a delay costs
    least.
12. **Different row code versions between the two images** (code): one whole send, printed.
13. **A past-season result handed in during the nightly check** (code: `nightly.check`
    computes from the past copy read at its start): handed only after the check, with its
    resynchronisation.
14. **The recheck of past seasons starting with no ETags** would have recomputed every past
    season in the first month with today's code (failure modes): the adoption carries the
    sweep's ETags and digests over from the TBA cache's archives.
15. **`make smoke`'s update call** is refused under `watcher` (code: DEP §3, "Where the
    pipeline's own calls go"): the smoke suite leaves the update call out under `watcher`
    (unit 2).

### Per-lens disposition

1. **Identity**: new identifiers listed in "New entities & identifiers"; none ephemeral used
   as a key (the past-season instance name is operational, the season is the key).
2. **Single source of knowledge**: `DATA_WRITER` is the one home from which `WATCHER_RUNS` and
   the holder are derived (replacing the fixed `none`); hist epochs keep one home, the index
   header in the past copy, which the watcher stamps into every index; the failure check's
   rules move to the API Worker and the Python copy is removed in the same ship, held to
   vectors the Python wrote. Pass otherwise.
3. **State and caching**: the write right, the index ETag and the records stay the
   strongly consistent guards; the request list is conditional on its ETag; nothing gates on
   an eventually consistent read. No manual coherency step: the ship converges every time.
4. **Config and secrets**: names and sizes in `ship.env`; secrets in Worker secrets and
   Google's store until G2, never in files; a missing secret fails the ship's check. Pass.
5. **Layering**: past-season runs and the adoption live in `src/watcher/`; the refusal in
   `settings`; the failure check in the API Worker, which already answers that path. Pass.
6. **Succession**: the tick, the daily jobs, the blob collection, the Python failure check,
   `health-check-live`, the rehearsal's Google parts and the Google code each have their end
   (ship 2, ship 3, G1, G2) and the narrative sweep is the corrections list.
7. **Vocabulary**: "the routing switch" and "the writer switch" replace "the cutover"'s
   senses; "past-season run" is new and distinct from "reprocess" (the Google job).
8. **Security invariants**: security-neutral. No new credential; secrets are set from the
   environment or the secret store, never printed or committed; the R2 key's reach over
   production's buckets is as before (the owner's decision of Tue 2026-12-22).
9. **Proportionality**: the refusal is a check at entry points against a real failure (a
   stray Google write stops the watcher); the drain and the waits are bounded; no operator
   step is added (the make targets keep their names). Rejected as not worth it: a store-side
   guard on prepared files against Google writers (the refusal and the paused jobs cover a
   period that ends at G1), and a standby watcher (Choice 3 stands).
