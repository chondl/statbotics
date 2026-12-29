# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working in the `backend/` directory.

> **This is the `cph-staging` branch — what runs in production (the mirror).**
> Its architecture differs from the `cph-master`/upstream line: **no database** —
> DuckDB-over-Parquet serving in a single Cloud Run container, plus offseason
> support and a five-minute refresh tick (no page triggers a refresh). The tick writes
> production's data while the writer switch `DATA_WRITER` in `ship.env` is `tick`; under
> `watcher` (production's value since the writer switch of Sun 2026-12-27) the match-day
> watcher writes it and every writing route and job entry refuses ("The match-day watcher",
> below). For how and *when* EPA recomputes
> and data refreshes in production, read
> [`docs/superpowers/rig/DATA-REFRESH.md`](../docs/superpowers/rig/DATA-REFRESH.md).

## Tenet: pages read only static files

A page of the site reads only static files served by Cloudflare. No page asks
the mirror's server for data and no page has a fallback to it; no Cloudflare
Worker runs on a request a page makes. The only exceptions are the filtered
match boards of the Records page and the filtered Upcoming list of the Matches
page (the `/v3/site/noteworthy_matches` and `/v3/site/upcoming_matches` routes
with a filter), a list of two that a
frontend test keeps from growing. The public API is outside the rule. See the
repository's [CLAUDE.md](../CLAUDE.md#tenet-pages-read-only-static-files).

For the backend this means: **every file a page reads is written by the
pipeline**, for every kind of season it is listed for in
`tests/data/prepared_files.json`, and reaches R2 through `site_store`. A new
prepared file is added to that list, to the path grammar
(`src/google/year_path.py`, `tests/data/year_from_path_vectors.json`), and to
`render_site_blobs` for past and trailing years; `tests/test_rollover_rehearsal.py`
then proves it is written and resolvable at three dates of the season's turn.
Never add a `/v3/site` route for a page to read.

### Publishing to R2 (`src/google/site_store.py`)

- Google's storage is the pipeline's own store (`manifest.json`, the
  pipeline's index, `v2/…`, `hist/…`, Parquet, snapshots); no page reads it.
  Only versioned objects are written: no unversioned copy of a logical path.
- Every site-read object written to Google's storage (`v2/…` except Parquet,
  `hist/…`, `home/…`) is also written to R2 at the same point with
  `mirror_put` (key + `.bin`); deletes with `mirror_delete`. Fixed-name files
  go through `put_fixed`/`get_fixed`. A fixed-name file (`put_fixed`) is
  skipped when Google's copy already holds its bytes, so it is written to R2
  **before** Google: a failed R2 write leaves Google's copy old and the next
  attempt writes both. The icon files `icons/{year}/{start}` are read and
  written in R2 only (`src/google/icons.py`, below).
- `publish_index` writes the R2 index after `manifest.json`: team part files
  (`src/google/team_parts.py`, split by `TEAM_PART_STARTS` on `num % 65536`),
  then `manifest.bin` (schema 2), then the live copies. A part is written
  unless this process wrote it and its previous index named it too: a part
  named again after an index that left it out is written again, so the blob
  collection's grace for it starts again.
- **A cycle stops when a store fails** (requirements F1). A store call that
  still fails after its retries is recorded with the file's path
  (`read-failed`, `write-failed`; `src/google/store_calls.py`) and raised;
  before the index nothing of the cycle is published, after it what the index
  names stays and the follow-on files wait. The snapshot is the cycle's last
  write, so a stopped cycle writes none and the next tick runs it again. A
  read of the API's tables is tried again after `PUBLISH_READ_RETRY_S`
  (5, 10, 20 s) before it fails; a failed or partial EPA seed read stops the
  cycle; a season whose table index names tables with no file matching is an
  error (`src/db_duckdb/main.py`), never "no rows".
- **A file that cannot be built keeps its last copy** (F1.9, a designed
  degradation): `storage.Rendered` leaves it out of the upload, records
  `render-failed` naming it and adds it to the index's `render_failed` list;
  every other file publishes, and every later cycle builds the listed files
  again until they build, which clears the failure. The home files do the
  same (`home._built_in`).
- **Live copies** (R2 only): `live/{logical path}.bin`, `public, max-age=60`,
  byte-identical to the version the index names, for exactly the live set:
  every event of a live year while it is unsettled
  (`src/site/freshness.py`: start date 00:00 UTC − 14 h to end date
  00:00 UTC + 84 h), the current season's 11 season parts
  (`team_years/{CURR_YEAR}.part={start}`, rows with `event_keys`) and its
  top-100 file, and each live season's season figures file
  (`season_figures/{year}`, at all times while its season is live, since
  every unsettled event's page reads it beside its event's live copy;
  `desired_live_copies`). The copy record `live/_record.bin` holds the version of each
  copy; `sync_live_copies` copies only differences (S3 `CopyObject`),
  deletes copies that left the set, then writes the record with a
  conditional put on the ETag it read (a reprocess job and the service sync
  at once during a rebuild); a sync that loses marks every path it touched
  `unknown`, so the next sync by either process copies or deletes it again.
  It runs at the
  end of `publish_index` and at the start of every gate call
  (`_sync_live_copies` in `src/data/router.py`, under `try_hold`; it reads
  the copy record before the index, so a sync holding an index older than
  the record loses the conditional write). The gate runs the sync in the
  threadpool (a plain `def` route), so a slow R2 never holds the event
  loop, and the R2 client times out at 5 s to connect and 20 s to read. A
  copy or delete that fails is logged `LIVE COPIES FAILED` and keeps its old
  record entry, and the record holds `behind_since`: after a publish it stops
  the cycle (`LiveCopiesBehind`); at a tick it is repaired at the next tick,
  and once the copies have differed for 15 minutes (`LIVE_BEHIND_MS`) it is
  `live-copy-behind` in the run (see "Failures and Sentry" below). The live
  set reads the calendar clock (`site_store._now_ms`), the 15-minute bound
  the wall clock (`site_store._wall_ms`); tests set `clock._wall_s`.
- **The season figures file and the team figures parts**
  ([the season-file design](../docs/superpowers/specs/2026-12-23-season-file-design.md)):
  two families of versioned files, named by the index (by the year epoch for a past
  season), with no `unsettled` windows, built by one builder,
  `src/site/season_figures.py`, for the tick and the watcher alike.
  - **The season figures file** `season_figures/{year}`, one per season with matches:
    `{"year": Year.to_dict(), "norm_epa": {"epa": [101], "norm": [101]} | null}`, the
    season object exactly as event files embed it and **the normalised-EPA table**, the
    101 quantiles of the season teams' EPAs and the normalised EPA at each (`null` for a
    season with no season team). A live season's file also names `event_digests`, each
    event file of the season by the digest the same publish's index names it by
    (`season_figures.event_digests`: the bytes built in that publish, else the version the
    writer publishes over), so it is built after the event files; a page joins an event
    file only with the season figures file naming its digest (the design's Choice 3). A past
    season's file names none (its bytes stay the fill's). The watcher's index names a
    season's new season figures file and event files together or none of them (they share a
    batch, `watcher.own_keys`; a failed upload holds the rest back, `files.held_together`).
    The table is `agg.norm_epa_table_of` (the season
    population's EPAs, `unitless.norm_epa_table`), the one every stored `norm_epa` is
    computed from (`get_epa_to_norm_epa_func` interpolates from it). Its full doubles are the
    same on every machine: the fit's objective, the distribution function and its inversion
    use `src/models/epa/fixed_math.py` (IEEE-754 basic operations only), so the tick, the
    watcher and the nightly pass agree wherever each runs (see "Maths whose bits are the same on
    every machine" below). Written by `write_objs`
    (the current season), `render_site_blobs` (the trailing season and every past season's
    recompute, so window close and every reprocess write it under the epoch) and the
    watcher's `files.render_current`; a live copy while its season is live (above). Window
    close renders it with the trailing season and moves it under the epoch in the index
    write that retires the season, so no page reads an event file without its season's
    file. A page computes each team event's normalised EPA from the table with a copy of
    `norm_epa_from_table` and `r()` (`frontend/src/api/core/seasonFigures.ts`, `normEpa`),
    and the ship's check with a third (`check_prepared.py`, `norm_epa`); all three are held to
    the shared vectors `tests/data/norm_epa_vectors.json`, written by
    `scripts/make_norm_epa_vectors.py` over the whole recording (run by hand), so a change
    to the computation writes the vectors again.
  - **A team figures part** `team_figures/{year}.part={start}`, one per live season and
    each of the 11 starts of the season parts (`team_parts.team_part_start`):
    `{"year", "start", "teams": {"<team>": row}}`, each row exactly the team's
    current-season row of `team/{n}` (one builder, `team_year_row`, serves both); all 11
    written, `"teams": {}` for a range with none. Built in `storage.season_lists` beside the
    season parts, through the index, no live copy. No longer named once window close retires
    its season. Distinct from the season part `team_years/{year}.part={start}` and from the
    index's team part file.
  - Both families are in the declared list (`season_figures/{year}` for every season,
    pages `event` and `match`; `team_figures/{year}.part={start}` for live seasons, pages
    `team` and `compare`) and the path grammar (`year_path.py`); shapes in
    `tests/data/season_file_shapes.json`. A missing one is a defect: the page's status line
    names it, and `check_prepared.py` (in `make ship`) reads every season's season figures
    file and each live season's 11 parts whole, checks sampled past event files'
    `year` and `epa.norm` against their season's file, and checks that each live season's
    season figures file, as the index names it, names every event file of the season the
    index names by the index's digest (a file naming no `event_digests`, written before the
    writers that add them, is printed with the publish that writes them, not a miss). From
    the trailing close instant it reads the trailing season's file through the index, as
    pages do: the writers' live set drops its live copy by the clock rule while the index
    names the season until window close. Until ship 2 both entries carry
    `until_marker`: until the fill's marker is at the data address no past season's file is
    required, and a live season's once the index names any of it (its first publish by ship
    1's code writes all 12).
  - **The fill** (`python -m src.site.season_figures_fill [--year YEAR] [--check-only]`,
    source `job-season-figures-fill`, `make fill-season-figures`) writes past seasons' files
    once: each past season with matches (2002 to 2025 without 2021, and 2026 once its trailing
    window has closed), from its stored tables, without recomputing it. Per season it first
    checks that the table rebuilt from the season teams' stored EPAs reproduces every stored
    team-year and team-event `norm_epa`, and that the file's `year` equals the `year` the
    season's event files under its epoch embed (one of them read: the first season event by
    key), then writes `hist/{epoch}/season_figures/{year}`
    under the season's current year epoch only where absent (R2 first, then Google's
    storage): a name no page has read, so no epoch moves and the index is not written. A
    season that fails the check, or whose file under the epoch holds other bytes, is named
    and not written; every season is done before the job fails. Its remedy is `make
    reprocess-year YEAR=<season>`, which advances the season's epoch and writes the file with
    its other files. `--check-only` writes nothing. A run over every season (no `--year`)
    then writes the marker `state/season_figures_filled` to the site bucket (`no-store`,
    read by `check_prepared.py` at the data address) once every past season passed and the
    index names each live season's season figures file and 11 team figures parts; a live
    season not yet named is printed with the command whose publish writes it
    (`LiveSeasonsNotPublished`) and no marker is written. The ships are in DEPLOY.md §1, "The
    season-file ships".
- **The setting `SEASON_WIDE_FIELDS`** (`src/settings.py`, from ship 1 of the season-file
  design to ship 3): `embedded` (the default, production) or `left_out`, read by every
  writer at call time as the module attribute `settings.SEASON_WIDE_FIELDS` (tests set it
  with `monkeypatch.setattr`; `season_wide_left_out()`). Under `left_out` exactly **the old
  fields** leave a live season's files, the keys absent, never `null`: from `event/{key}`
  the key `year` and each team event's `epa.norm`; from `team/{n}` `team.norm_epa`, and of
  the current season's row all but `year`, `team` and `ca_half` (one definition,
  `season_figures.event_file_left_out` and `team_file_left_out`, which `_read_event` and
  `_read_team` apply). The trailing season's row stays whole, and past seasons' files keep
  every field. The render gate then compares only what the files carry
  (`_team_render_set`, the watcher's `render_current`), so a score re-renders its own event
  and team files, not every one. **Its guard**: `rehearsal_problems` refuses `left_out` in a
  process given none of `CLOCK_PLAN`, `CURRENT_SEASON` and `TBA_URL`, so `--check server|job|watcher`
  and the import of `src.constants` refuse it in production; another value is `BadSetting`.
  The rehearsal sets it (`backend/matchday/matchday.env`, `MATCHDAY_SEASON_WIDE_FIELDS=left_out`),
  for its pipeline, its fill job and its watcher alike; `--list watcher` names it, so the
  rehearsal's starter passes it on. No production process is given it, the production
  watcher's container included (`watcher_deploy.container_settings` leaves it out), so a
  release decides alone what it writes: a production watcher started before ship 3 (the
  writer switch may come first, the owner's decision of Fri 2026-12-25) writes the old fields
  embedded, byte-equal to the tick. Ship 3 removes the setting, its guard and that line, and
  the writers then write as under `left_out`; under the watcher it is a hand-over whose first
  cycle rewrites the live season's event and team files (`tests/test_watcher_ship_3.py`).
- **Every team in `teams/all` has its `team/{n}`**, inactive teams included
  (`_team_render_set` in `src/google/storage.py`): any cycle renders a listed team
  with no published `team/{n}`, and a full current-year cycle renders every listed
  team (the digest skip uploads only changes). The rehearsal checks it against the
  published `teams/all`, and `check_prepared.py` on the live data.
- **Windows in the files** (F6.3): every file a page judges by its own windows
  carries them as `unsettled` while its season is live, and no past season's
  file does (its bytes and year epoch stay put). A file's windows are those of
  the events that can change it, and nothing else. The current season's
  `team_years/{year}`, top-100 file, season parts and both home files hold the
  season windows (`season_windows`, every event): its rows list every team
  year, a team seen only offseason included, and name each team's next event,
  offseason ones included (`competing`). The trailing season's `team_years/{year}`
  and top-100 file hold the windows of its season events alone (every event but
  offseason ones): they list only teams with a season match and name no next
  event, and the season's figures never count offseason events (below), so they
  are settled once the last season event has (`tests/test_offseason_season_files.py`);
  each trailing `team/{n}/{year}` holds the windows of the
  team's own events (offseason EPA is sandboxed per event, so a team that plays
  no more events is settled while others still play); each live season's
  `noteworthy_matches/{year}` holds the windows of the events its boards are drawn
  from, every event but offseason ones; the current season's `team_to_events`
  (`{teams, unsettled}`) holds the season windows of the events `events/{year}`
  holds. Pages judge every season's files by
  the windows the file carries and read a live season's file without them as
  missing (the status line); `check_prepared.py`, in `make ship`, fails on
  one. A file published by
  code older than its windows gets them at the next publish of its season: `make
  reprocess-year YEAR=<trailing year>` (a full trailing cycle) or `make
  reprocess-curr-year`. The frontend checks the window rule against
  `tests/data/freshness_vectors.json`. Each season part also carries
  `event_windows`, the window (`event_window`) of every event its rows name, so the
  current-season team page reads each event by one request with no probe.
- **The blob collection** (`storage.gc_versioned_blobs`, `/v3/data/gc_blobs`,
  nightly, source `job-blob-collection`) deletes a `v2/` file (with its R2
  copy) or an R2 team part file only once `BLOB_GRACE` (8 h 2 min) has passed
  since the index stopped naming it. Its record `state/blob_collection`
  (Google's storage, `{"schema": 1, "unnamed": {key: epoch s}}`) holds the
  first run that saw each file unnamed; the rule is `unnamed_since`. Never
  count a grace from a file's creation: a file named for days and replaced
  minutes before a run would go while Cloudflare's copy of the index, or a
  page holding it, still names it (Tue 12-15). `BLOB_GRACE` is derived from
  the index's `max-age` at Cloudflare (60 s) and a browser's copy (the zone's
  4-hour Browser Cache TTL), twice over; a test checks it against them and
  the page reader's `INDEX_TTL_MS`. A file written again since its entry (a
  publish named it again) starts again; deletes name the generation listed,
  so one written during the run stays. The record is written (conditional on
  its generation) before anything is deleted: a second collection at once
  loses, `write-failed`, and deletes nothing. An unreadable record is
  `read-failed`, deletes nothing and is replaced by an empty one, so every
  grace starts again; an absent one (the first run) starts every grace. One
  run: one index read, one record read and write, a listing of `v2/` (a
  call per 1,000) and of the R2 parts, one Google call per deleted file (32
  at a time) and one R2 call per 1,000.
- **The pipeline's reads of its own objects are by generation** (`src/google/state_objects.py`): the snapshots, `manifest.json`, everything under `state/`, the TBA cache archives (`tba-cache/`) and `trailing/status.json`. Google's storage may serve a cached older copy of a publicly readable object for up to its `max-age` (default `public, max-age=3600`); the bucket is publicly readable until the old blob addresses are retired and private from then (decommissioning step 8, `deploy.sh blobs-retire`), and reads stay by generation either way so that no copy older than the live one is ever used. So each read takes the live generation from a metadata call and downloads that generation (two store calls), and each write is `Cache-Control: no-store` (`state_objects.upload`; the snapshot's copy keeps its temporary object's header). A generation replaced between the two calls (another writer) is read again at the new live generation, three tries in all (`READ_TRIES`). Replaced at every try, an answer naming another generation, or a generation older than one this process wrote is `StaleRead`, recorded `read-failed`, never a use of the older bytes; a TBA cache archive that could not be read is read again at the next run (`cache.hydrate`), and nothing of it is persisted meanwhile. A check in `tests/conftest.py` fails any test that writes such an object without `no-store`; a new object of this kind goes under one of `state_objects.READ_BACK`. `state_objects.read_held` keeps an object parsed between reads (the row store's last-sent records and ledger): a read still takes the live generation, so another process's write is never missed, and downloads only when the generation differs from the one held; a write keeps what it wrote (`hold`). The suite's fake bucket gives a seeded object a new generation each time it is seeded, as every real write does.
- R2 is required in production: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`,
  `R2_SECRET_ACCESS_KEY` and `R2_BUCKET` are required settings
  (`src/settings.py`), and there is no mode in which the pipeline stops
  writing to R2. Tests and local runs use in-memory buckets
  (`site_store.FAKE` for the site bucket, `site_store.PRIVATE_FAKE` for the
  private bucket). Tests never reach Google or Cloudflare:
  `tests/conftest.py` refuses a real Google client and resets both fakes for
  every test.
- The current season is read as `constants.CURR_YEAR` at call time on the
  publishing path, so tests can set it.
- **The record files** (`src/site/records_publish.py`): `records/{year}/{holders,
  matches,teams,teams_full,regions}` and `records/all/{teams,teams_full}` are
  fixed-name files (`put_fixed`, skipped when unchanged), outside the index and
  the year epochs, written at every publish of their season: each current-season
  and trailing cycle and each recompute of a past season (`publish_records` in
  `src/data/main.py`). Each board's rule has one definition in
  `src/site/records*.py` (the match boards in `records.py`), used for the
  record files, for `noteworthy_matches/{year}` (`src/site/noteworthy.py`) and
  for the server's filtered answer (`src/site/match.py`, key `records`). Each
  season's summary for All time is kept in Google's storage at
  `state/records/{year}`. The All time pair is rebuilt by every publish once
  `fill_seasons` has written the marker `state/records_all_time_started`;
  without the marker a publish leaves the pair alone and records nothing, so
  deleting the marker silently stops the pair's updates. Past seasons' files and
  summaries are written from the stored Parquet by `make fill-records`
  (`fill_season`, `fill_seasons`). The record files are in the declared list
  (`tests/data/prepared_files.json`, page kind `records`), for every season and All
  time; `noteworthy_matches/{year}` stays written for pages of the previous build
  (page kind `older_builds`) until its removal.
  Most improved teams ranks only teams whose starting EPA the model made from an
  earlier season of the team's own (`starts_from_earlier_season` in
  `src/models/epa/init.py`, the model's own choice of earlier seasons). Region
  boards leave out, and print (`RECORDS {year} region: …`), a team with no
  country or, in the USA and Canada, no state. The server's filtered Upcoming
  answer reads the seasons of `noteworthy.upcoming_seasons()`, the same as the
  Upcoming files' writer.
- **The Events order files of every season but the current one**
  (`src/site/events_order_publish.py`): `team_to_events/{year}` (2002 to the
  previous season; each team's events, offseason ones included, in the current
  season's `team_to_events` shape `{teams}`) and `event_places/{year}` (2012 to the
  previous season; `{places: {event key: [lat, lng]}}` from the location table
  through `site.event.coordinates`, an event the table does not place left out).
  Fixed-name files like the record files (`put_fixed`, skipped when unchanged),
  outside the index and the year epochs, written at every publish of their
  season: each trailing cycle and each recompute of a past season
  (`publish_events_order` in `src/data/main.py`, beside `publish_records`). While
  the season is live each carries `unsettled`, the windows of every event of the
  season (rosters change at offseason events too); otherwise none. Teams and
  event keys are sorted, so a publish and the fill make the same bytes. A season
  from 2012 without its location table is `render-failed` for its places file.
  The current season keeps its own: `team_to_events` through the index and
  `lat`/`lng` on its events file. Past seasons' files are written from the
  stored Parquet (year, events, team events) by `make fill-events-order`
  (`fill_season`, `fill_seasons`).
  The current season's cycles write its two files as well, though no page
  reads them, so the new trailing season's files exist with their windows at
  the rollover (the rehearsal checks them before any cycle of the new build).
  Window close writes them settled only after the index write that retires the
  season (`process_year(..., events_order=False)`, then `publish_events_order`
  in `_close_trailing_year_held`): a page holding the older index reads a
  trailing season's file without windows as missing, while one holding the
  new index reads a file whose windows have all ended as settled. A malformed
  table of 2012 to 2025 fails only `event_places/{year}` (`render-failed`):
  `apply_locations` reads no table before 2026.
- **The four Upcoming files** (`upcoming_matches.limit=20.metric={predicted_time,
  max_epa,sum_epa,diff_epa}`) hold both live seasons' upcoming matches while the
  trailing season is live, ranked together, whichever season's publish wrote
  them last (`tests/test_previous_season_upcoming.py`). Each writer builds them
  from its own season's objects and the other live season's published files
  (`storage.upcoming_files`, `other_season_upcoming`): the current season's
  `write_objs` reads the trailing season's, only while the trailing window is
  open; the trailing publish reads the current season's. The other season's
  files read are its `events/{year}` and the `event/{key}` of each of its events
  whose matches can be in the files (`noteworthy.upcoming_events`: not completed,
  starting no later than the day after the files' span); a week with none reads
  only the events list. A failed read is recorded `read-failed` with its path
  and stops that publish, whose files keep their last copy; a season with no
  `events/{year}` published adds nothing. The trailing publish also sets the
  index's `trailing_windows`, the window of each trailing-season event whose
  window has not ended. Window close (`close_trailing_year`) rewrites the four
  files with the current season's matches alone, read from its published files,
  and empties `trailing_windows`, in the same index write that retires the
  season.

## Commands (run from `backend/`)

```bash
poetry install                          # Install dependencies
uvicorn main:app --reload --port 8000  # Dev API/site server
uvicorn main:app --reload --port 8001  # Data server (emulated separately in dev)
black src/                              # Format
isort src/                              # Sort imports
flake8 src/                             # Lint
pyright                                 # Type check (config at repo root pyrightconfig.json)
```

## Router Structure

Three FastAPI routers are mounted at `/v3` in `main.py`:

| Router | Mount | Purpose |
|--------|-------|---------|
| `src/api/` | `/v3` | **Public REST API** — consumed by external users and the Python package. One file per entity: `team`, `year`, `team_year`, `event`, `team_event`, `match`, `team_match`. |
| `src/data/` | `/v3/data` | **ETL triggers** — internal endpoints that run the data pipeline. `update_curr_year` does a partial (incremental) refresh; `reset_curr_year` does a full refresh; `reset_all_years` rebuilds from 2002. |
| `src/site/` | `/v3/site` | **The gate and the two filtered routes** — `GET /v3/site/update_curr_year` (the five-minute tick's gate, in `src/data/router.py`) and the filtered Noteworthy route (read by the Records page's filtered match boards) and Upcoming Matches route, the tenet's two exceptions. The modules also hold the builders (`_read_*`) that turn the pipeline's data into the prepared files pages read. |

In dev, the data router calls back to `http://localhost:8001` (a second uvicorn process). **Production (staging) serves all three routers from one Cloud Run container** — see [DATA-REFRESH.md](../docs/superpowers/rig/DATA-REFRESH.md) and [DEPLOY.md](../docs/superpowers/rig/deploy/DEPLOY.md). The leftover App Engine service/dispatch YAML in `deploy/` belongs to the upstream split-service layout and is unused here.

## Data Pipeline (`src/data/`)

For each year, `process_year()` in `src/data/main.py` runs these steps in order:

1. **`process_year_tba()`** (`src/data/tba.py`) — Fetches teams, events, and matches from The Blue Alliance API (with etag-based caching and a local `cache/` directory), returning the raw pipeline objects.
2. **`process_year_avg()`** (`src/data/avg.py`) — Computes average scores for the year object.
3. **`process_year_wins()`** (`src/data/wins.py`) — Computes win/loss/tie records.
4. **`process_year_epa()`** (`src/data/epa/`) — Runs the EPA model:
   - `calc.py` — Calls `src/models/epa/` to compute per-team EPA ratings match by match.
   - `agg.py` — Aggregates match-level EPA up to event and year level.
   - `metrics.py` — Computes normalized EPA and derived statistics.

Results are then published via `src/google/`: Parquet tables per year (`parquet.py`) and the pickled state snapshot the next cycle resumes from (`snapshot.py`) to GCS, and the zlib-compressed prepared files the pages read (`storage.py`, `publish.py`) to GCS and R2 ("Publishing to R2" above). The snapshot is always the last write. How the prepared files go out depends on the kind of year (`process_year`'s branches):
- **`CURR_YEAR`** — versioned `v2/` blobs plus Parquet through the manifest, then the snapshot.
- **The trailing year (`CURR_YEAR − 1`) while the trailing window is open** (until Dec 28 00:00 America/Los_Angeles of the trailing year; rule in `src/data/trailing.py`) — a *live year* too: current-year event statuses (Upcoming/Ongoing), and the **trailing publish** (`src/google/trailing_publish.py`): site blobs and Parquet as versioned `v2/` blobs in one manifest write, then the snapshot. Never hist blobs.
- **Any other (past) year** — Parquet, then `year_epoch.publish_past_year`, which writes the site blobs under the year's **year epoch** (`hist/{e}/…`, see the gotcha below).

Use `trailing.is_live_year(year)`, not `year == CURR_YEAR`, for behaviour an ongoing event needs; the comment block at the top of `src/data/trailing.py` classifies every `CURR_YEAR` use.

**Entry points** in `src/data/main.py`:
- `update_curr_year(partial=True)` — incremental update, resuming from the state snapshot (`read_snapshot` answers `Absent`, `Unreadable`, `Refused` or `Loaded`). It runs only from a loaded snapshot, never from empty objects that would publish near-empty files over good ones: an unreadable snapshot fails the run (`snapshot-unreadable`, and the next cycle tries again); an absent or refused one is a note (`snapshot-absent`, `snapshot-refused`), and the gate starts a full cycle that writes a new one. A trailing cycle does the same, escalating to a full trailing cycle itself.
- `update_curr_year(partial=False)` / `reset_all_years()` — full recompute from scratch.
- `update_trailing_year(full)` — one trailing cycle; `close_trailing_year()` — window close, which retires the trailing year into a past year after the window closes. The gate (`GET /v3/site/update_curr_year`, `src/data/router.py` `trailing_gate_action`) schedules both; see [DATA-REFRESH.md](../docs/superpowers/rig/DATA-REFRESH.md) §3.
- `reprocess_year(year)` — one past year (the sweep and `make reprocess-year`); for a live trailing year it runs a full trailing cycle instead.

**Pipeline lock** (`src/data/pipeline_lock.py`). The heavy pipelines take `PIPELINE_LOCK` through `try_hold()`, never blocking: the trailing endpoints answer `{"status": "busy"}`, and the current-year cycle, the sweep and `refresh_teams` skip and print `PIPELINE BUSY: skipped <name>` (`update_curr_year()` returns the sentinel `data_main.BUSY`, and the `reset_curr_year`, `update_curr_year`, `update_curr_year_debug` and `refresh_teams` endpoints answer `{"status": "busy"}`, never `success`). The gate probes nothing while the lock is held and answers `{"status": "skipped", "reason": "pipeline-busy", "trailing": null, "chain": false}`: a probe mid-publish would read an unsettled baseline. `try_hold` is re-entrant per thread, so a sweep's reprocess can chain the current-year cycle and `refresh_teams` in the same thread. **Invariant: a held region never `await`s** — every `async def` handler runs on the one event-loop thread, so a coroutine awaiting under the lock would let another coroutine pass `try_hold` as the "owner". Hold it only around synchronous pipeline code; the trailing endpoints are plain `def` (FastAPI threadpool) for that reason.

**Chained current-year re-render.** When a trailing cycle or window close changes the trailing year's `parquet/{Y}/team_years` digest, team pages (which embed every season) need a full current-year re-render plus `refresh_teams`. From the endpoints it is a separate HTTP request, `GET /v3/data/reset_curr_year`, sent from a daemon thread after the lock is released (inside the lock it would skip as busy). From `reprocess_year` / a Cloud Run job it runs inline (`chain="inline"`), because the job's process exits when the driver returns. The need for the chain lives in the manifest, so a crash between the publish and the chain loses nothing: the manifest write that changes a past or trailing year's `team_years` digest (the trailing publish, `write_parquet`) sets `chain_pending: true`; the full current-year publish (`publish_curr_year`) clears it in its own manifest write; a trailing cycle or window close chains whenever the flag is set after its work, and the gate schedules `GET /v3/data/reset_curr_year` whenever the flag is set, the lock is free and it scheduled no trailing action.

**The server's own calls** (the tick's five background calls in `src/data/router.py`, the
payment's `GET /v3/data/pay_owed` among them, and the chain's in `src/data/main.py`) go to
`BACKEND_URL`, which every roll sets to the
server's own `run.app` address, and carry `data_main.pipeline_headers(trigger)`:
`X-Statbotics-Trigger` and `User-Agent: statbotics-pipeline/<RELEASE_COMMIT's first 12>`.
So a request for a pipeline path with another user agent, or reaching the server through
Cloudflare, is an outside caller (the rig reads them from the service's request logs).
`tests/test_pipeline_user_agent.py` holds every call through `BACKEND_URL` to it.

**Manifest writes.** Every `manifest.json` write goes through `storage.update_manifest(mutate)`: a read pinned to one generation, the idempotent `mutate`, a write with `if_generation_match` (the manifest precondition); on a 412 it re-reads and re-applies, up to 5 retries, then raises and counts `MANIFEST_CONFLICTS` in `/info`. `read_manifest` returns `None` only when the object does not exist; any other failure raises `ManifestReadError` and the writer aborts (planning from an empty manifest would erase `hist_epochs`). Digest skips — `plan_uploads` and `_fold_parquet` deciding a path is unchanged — compare against the manifest read at plan time, not the one `update_manifest` re-reads at commit. That is safe because the planners run under `PIPELINE_LOCK`, so no other pipeline in the process changes those entries between plan and commit; the commit applies only the plan's delta, so another process's entries survive.

## EPA Model (`src/models/epa/`)

The `EPA` class (in `main.py`) extends the `Model` base class (`src/models/template.py`). The base class handles the match processing loop; subclasses implement:
- `start_season()` — initialize per-team ratings from prior years
- `predict_match()` — produce score predictions for both alliances
- `attribute_match()` — compute per-team error attribution after a match
- `update_team()` — update the team's rating

Each team's rating is an `EPARating` (`src/models/epa/math.py`): a per-dimension
mean vector updated by an exponentially-weighted moving average (`add_obs`). It
carries **no variance** — there is no per-team `sd`.

> **Gotcha — this replaced a `SkewNormal` distribution in upstream #412
> (`169330e`, 2026-06-11), and that removed public API fields.** Along with the
> distribution went the `epa_sd`/`epa_skew`/`epa_n` columns on `TeamEvent` and
> `TeamYear`, and with them `epa.total_points.{mean,sd}` (now a bare float) and
> `epa.conf` on `/v3/team_events` and `/v3/team_years`. Clients written against
> the pre-June-2026 API break on this. `Event.epa_sd` is unrelated and still
> exists — it is the stdev *across* a field's teams (`src/data/epa/agg.py`), not
> a team's own uncertainty. Restoring `sd` would mean re-adding model state, not
> just a serializer change.

### Maths whose bits are the same on every machine (`src/models/epa/fixed_math.py`)

What the tick and the watcher publish is a pure function of their inputs, byte for byte, on
every machine that runs them (Google's hosts, each kind of Cloudflare container host, an
aarch64 development machine). The host's maths library, numpy's processor-dependent loops (on
x86 with AVX-512 numpy has its own `exp` and `log`) and each platform's compiled scipy and
CPython (the C copy of `NormalDist.inv_cdf` fuses multiply-adds on aarch64) differ in the last
bit, and the normalised-EPA table's inversion turns one bit into several (seen Sat 2026-12-26:
a nightly pass's false `watcher-differs`). So every exponential, logarithm, power and normal
distribution function on the way to a published value is `fixed_math`'s: the rating code's
sigmoids (`models/epa/math.py`), the win probability's `10 ** x` (`pow10`), Most improved's
normal inverse (`site/records_teams.py`) and the table's fit objective, distribution function
and inversion (`unitless.py`; the Nelder-Mead search is scipy's step for step in our own code
over Python floats, `nelder_mead`, ties kept in order; scipy keeps only the fit's arithmetic
start and the exponential tail's closed form). Means, standard deviations and percentiles are
already exact (`statistics` sums exactly; numpy's pairwise sum and `sqrt` are fixed IEEE
operations). Promised: the same bits on every host of ours. Not promised: the library's (and
upstream's) fit: on a season whose fit is barely determined the search can land elsewhere and
a shown `norm_epa` differ from upstream's in its last digit (none of production's 25 seasons
so far; the design's "Choice: the fit, the same on every host or the library's").
`tests/test_fixed_math.py` fails on any power, matrix product, transcendental or interpolating
call of `math`, `cmath`, numpy, scipy or `statistics` in `backend/src` (by any alias), and pins
the bits of each function and of eleven planted tables; `make host-check` compares them on this
machine, an x86 Google host and Cloudflare container starts.

**EPA dimensions** (for 2016+): `[total, auto, teleop, endgame, rp_1, rp_2, rp_3, tiebreaker, comp_0..comp_9]` — indices 0-17 (max). Pre-2016 only uses `total`.

**Key constants** (`src/models/epa/constants.py`):
- `NORM_MEAN = 1500`, `NORM_SD = 250` — normalized EPA scale
- `ELIM_WEIGHT = 1/3` — elimination matches count less toward rating updates
- `MEAN_REVERSION = 0.4` — cross-season regression to mean

## Game Breakdown (`src/tba/breakdown.py`)

This is the largest file to update each season. It contains:
- `all_keys` — year-keyed dict mapping a year to its list of EPA component names
- `clean_breakdown_{year}()` — parses the raw TBA score breakdown for that year into the standard component format

When adding a new season, add a new entry to `all_keys` and a new `clean_breakdown_{year}` function.

## Entity models and storage (`src/db/`, `src/db_duckdb/`, `src/google/`)

> **There is no relational database.** DB retirement completed 2026-07-27: the
> Cloud SQL instance is deleted and the read/write/transaction code is gone.
> **`src/db/models/` stays load-bearing db-less** — the Parquet writer, the
> state snapshot, and the DuckDB schemas all introspect the attrs/ORM classes
> for column names and types, so their `sqlalchemy` imports are legitimate and
> SQLAlchemy is deliberately retained as a dependency. Only the Postgres driver
> and the CockroachDB dialect were removed.

Six entities are defined in `src/db/models/`: `Team`, `Year`, `TeamYear`,
`Event`, `TeamEvent`, `Match`. (`TeamMatch` was dropped from the pipeline in the
maintainer's June rework.) `src/db/main.py` keeps only the declarative `Base`
those classes hang off.

Where the data actually lives:

| Concern | Where |
|---------|-------|
| Persistence | Parquet, one file per entity per year, in GCS (`src/google/parquet.py`) |
| Query / serving | DuckDB over those Parquet files (`src/db_duckdb/`, schemas introspected from the models) |
| Pipeline resume state | A pickled + zstd-compressed snapshot in GCS (`src/google/snapshot.py`) |
| Frontend reads | Pre-rendered zlib blobs plus a manifest in GCS (`src/google/storage.py`, `publish.py`) |

### Past-year pages: hist blobs are immutable, so a change moves the year epoch

Past-year pages are served from `hist/{e}/…` objects, which are written with
`Cache-Control: public, max-age=31536000, immutable` and must never be
overwritten once readers resolve them. `e` is the year's **year epoch**,
`max(hist_epochs[year] ?? 0, hist_epoch)`: `hist_epochs` is a per-year map in
the manifest, `hist_epoch` the global epoch stamped from `HIST_EPOCH`
(`src/constants.py`). The rule has one backend copy,
`src/google/year_path.py` (`year_from_path`, `effective_hist_epoch`), mirrored
by `frontend/src/api/yearFromPath.ts`; both test suites check the shared
vectors in `tests/data/year_from_path_vectors.json`.

Every past-year reprocess — the daily sweep, `make reprocess-year`, window
close, `reset_all_years` — publishes through
`year_epoch.publish_past_year(year, rendered)`, which compares each rendered
page with the object under `e` (MD5) and prints
`YEAR EPOCH {year} {outcome} epoch={e}`:
- `unchanged` — nothing written;
- `gap_filled` — no object under `e` (a cold year): all written under `e`;
- `advanced` — some page missing or different: all written under `e + 1`
  (overwriting leftovers of a crashed advance; nobody resolves `e + 1` yet),
  then `hist_epochs[year] = e + 1` in one manifest write.

In every outcome the same manifest write removes the year's non-Parquet
`manifest.blobs` entries, which would otherwise outrank its hist blobs. It
refuses a live year (`ValueError("live year")`): no hist blob is ever written
for one. So recomputing a past year now reaches its pages; no `HIST_EPOCH`
bump is needed for a data change.

The history behind this: `write_hist_blobs` used to skip existing objects, so
after 2025 was reprocessed with per-event sandbox EPA, `/v3/site/team/254/2025`
returned 5 team_events and 81 matches while `hist/1/team/254/2025` still held
3 and 49. The failure is silent by construction: `resolveBucketUrl` in
`frontend/src/api/storage.tsx` resolves `manifest.blobs` first, then
`hist/`, and `fetchAndStore` reaches the site API only when the blob fetch
**fails**, so a stale-but-valid blob wins over correct data with no error.
After the 2027 rollover `2026mmr` hit two more traps: the last current-year
cycle of 2026 left frozen `event/*`, `events/2026` and `team_years/2026`
manifest entries that outranked every hist blob, and `get_event_status`
treated a past-year event with no matches as Invalid. Trailing cycles, window
close and year epochs fix all three; the design is
[the trailing-year refresh spec](../docs/superpowers/specs/2026-11-24-trailing-year-refresh-design.md).

> **`HIST_EPOCH` is now only the lever for a renderer change across all
> years.** A global bump must exceed `max(hist_epochs)`: the year epoch is a
> `max`, so a year already advanced to an epoch at or above the new
> `HIST_EPOCH` keeps serving its older render. `/info` reports
> `HIST_EPOCH_NEXT_MIN`, `max(HIST_EPOCH, max(hist_epochs)) + 1`: bump to at
> least that value (an unreadable manifest makes `/info` answer 500). The next
> manifest write drops `hist_epochs` entries at or below the global epoch.

A global bump invalidates every year: a past season's page finds no file under
the new epoch and shows the status line until that season is reprocessed
(`make reprocess-year YEAR=<year>`). Pages have no other address to read. The
daily TBA sweep does **not** refill the new epoch: `revalidate_tba` reprocesses
a year only when a TBA path returned 200 (`sweep.py`), so an unchanged year
stays without its files until something reprocesses it. Site-blob renderers keep their
input order (no sorting), so a re-render of unchanged data is byte-identical
and does not advance a year epoch.

## TBA API (`src/tba/`)

- `main.py` — `get_tba()` wraps TBA HTTP calls with etag support and a local pickle cache (`cache/` dir). Every answer is read for what it says (`read_answer`): data, a 304, "no such thing" (a 404), or a fault raised — `TBAUnavailable` (5xx, a timeout, no answer: note `tba-unavailable`), `TBALimited` (429: note `tba-limited`), `TBARejected` (401, 403: failure `tba-rejected`), `TBAUnreadable` (anything else: failure `tba-unreadable`). A read with no answer carries its `cause` (`slow-answer`: a read time-out, TBA took the request and did not answer within `TIMEOUT_S`; `connection`: no connection made or it broke; else the exception's class) and `elapsed_s`, on the fault's text and on its note's log line (`TBAFault.log_attrs`); log only, no mail. A read that is not answered leaves its decision as it was (the previous inclusion, the stored rankings or alliances); `record` writes the fault to the run in progress and `answered` does both. A readable answer clears its event's `tba-unreadable`.
- **No error answer from TBA removes stored or published data** (owner, Tue 2026-12-15). A 404 for a path the mirror holds (its pickle exists) is not "no such thing": `get_tba` serves the stored answer as unchanged and `gone` records the failure `tba-gone` naming the path, which stands (one Sentry error, then log lines) until TBA answers the path again to any source (`answered_again`) or a person adds it to `src/tba/settled_paths.json` (path, date decided, why) and ships; a settled path's 404 is no failure and the sweep no longer asks it. Either way it clears from every source's record, whichever recorded it (`Run.clear_everywhere`: after its end write the run removes it from each other record that holds it), so a failure recorded by a source that stopped reading the path (the tick after its event completed, a trailing cycle after the window closed) still clears; settled paths clear at the entry of every run (`failures.OPEN_HOOKS`), from other records once per process. A first 404 for a path never held stays "no such thing". `tba-gone` does not make its run's season fail (`failures.NOT_THE_SEASON`). Steps for the owner: [DATA-REFRESH.md](../docs/superpowers/rig/DATA-REFRESH.md) §9.
- **The daily sweep** (`src/data/sweep.py`) reads every answer through these types: an outage or a 429 is a note naming the season, a 401 or 403 is `tba-rejected` naming the season and ends the visit, an unreadable answer is recorded by `record` (evidence kept), a 404 for a held path is `tba-gone`; in each case the path's pickle and etag stay, so the next visit of the season asks again. A run that recorded a failure answers 500; notes alone answer 200 (`unanswered` and `gone` list the paths).
- `evidence.py` — an unreadable answer is kept in the private bucket as `evidence/tba/{day}/{path}.{sha256 first 12}.json` (status, body, four headers, never the request's); a body that is not JSON or is over 1 MB is not kept (note `evidence-refused`). The blob collection deletes evidence of a closed season.
- `read_tba.py` — higher-level functions that call `get_tba()` and return typed objects.
- `breakdown.py` — game-specific score breakdown parsing (see above).
- The TBA key is the setting `TBA_AUTH_KEY`, read through `src/settings.py`.

### Packed team ids (B/C/D… teams)

Second robots (`frc604B`, `frc498E`) are common at offseason events but have no
team number of their own, and every team key in the schema is an `Integer`.
They are packed by `parse_team()` in `clean_data.py`: **team number in the low
16 bits, suffix letter in the bits above** (`604B` → `(1 << 16) | 604` =
66140). Suffixes run B–Z. `format_team()` is the inverse and is what
`src/data/tba.py` uses to name the synthesized `Team` row; the frontend mirrors
it as `formatTeamNumber` in `frontend/src/utils.tsx`.

Gotchas:
- **Any team id > 65535 is a packed id, not a real team.** Never show one raw —
  run it through `format_team`/`formatTeamNumber`.
- B-teams have no TBA team entry, so they always hit the "synthesize a `Team`
  row" branch in `process_year_tba`.
- Before this existed, a single B-team in an event's matches **dropped the whole
  event** (and `EVENT_BLACKLIST` still holds pre-existing entries like
  `2025miwrc  # B teams in matches`).

### Offseason EPA is per-event sandboxed — and `qual_count` lies about it

Offseason matches no longer skip rating updates. `Model.process_match` wraps
each one in `_sandbox(event)`, which swaps `self.epas`/`self.counts` for
event-scoped copy-on-first-touch forks (`SandboxRatings`/`SandboxCounts` in
`src/models/epa/main.py`). Ratings evolve within the event and touch nothing
else; `post_record_team` gets `ty=None` so `TeamYear` is never stamped.
Containment lives in `src/data/epa/agg.py` — see the
[design spec](../docs/superpowers/specs/2026-07-30-per-event-offseason-epa-design.md).

> **History — until community round 1, `team_event.qual_count == 0` for EVERY
> offseason team event**, because `src/data/wins.py` excluded offseason
> matches from records. It now counts them for the team event's own record
> (never the season record), so `qual_count` is real at offseason events.
> Anything gated on "no matches played yet" used to fire for offseason events
> that *did* play. This bit
> the sandbox once: `calc.py`'s trailing `post_record_team` fallback ran
> outside the sandbox and overwrote every offseason `TeamEvent.epa` with the
> team's frozen season rating, while `epa_mean`/`epa_max` still showed the
> fork evolving. That fallback now runs inside `model._sandbox(...)`. If you
> add another `qual_count`-gated branch, decide explicitly what it should do
> for offseason events.

**The rule: off-season events never affect statistics; they may be shown**
(owner, Tue 2026-12-15). Ranks, EPA, normalised EPA, the season's prediction
accuracy and its percentiles count season events and season teams only. An
off-season event may appear: a team can have a row in the Teams list because
it attended one, and a team's next event can be one. Tests that hold it:
`tests/test_offseason_season_files.py` ("the season's figures count only
season matches and season teams"; "an offseason event leaves the trailing
season files byte identical"; "the current season's list changes only by the
offseason teams' rows"), `tests/test_offseason_epa_containment.py` and
`tests/test_offseason_sandbox_epa.py` (an offseason match moves no season
rating), and, against production, `scripts/verify_offseason_isolation.py`.

**The season's figures count season events and season teams only** (owner,
Tue 2026-12-15): its prediction accuracy (`Year.count`, `epa_acc`, … in
`src/data/epa/metrics.py`, `year.metrics` in the files, `/v3/year`), its EPA
percentiles (`epa_99p`, …, `year.percentiles`), every team year's ranks
(`epa.ranks.*`) and `norm_epa`'s scale (`src/data/epa/agg.py`). A season event
is any event but an offseason one, a season team one with a team event at a
season event (`season_event_keys`, `season_teams` in `src/data/utils.py`; a
roster makes one before any match). An offseason event's own accuracy stays
on the event. A team seen only offseason gets `norm_epa` on the season's scale
but no rank. A season with no season team yet has no season figure (`None`).
`norm_epa` seeds the next seasons' start EPAs (`src/models/epa/init.py`).

**`Year.derived_percentiles`** holds the 99th, 90th, 75th and 25th percentiles
(`p99`, `p90`, `p75`, `p25`) of each derived breakdown column of the season
(`derived_breakdown` in `src/breakdown.py`, such as 2025's `total_coral_points`) over the season
teams, computed in `src/data/epa/agg.py` with the other season figures; `None`
for a season with no derived column. `Year.to_dict()` merges it into
`year.percentiles`. A new field is a model change: the snapshot fingerprint of
the models' field names (`src/google/snapshot.py`) differs, so stored snapshots
are refused and both live seasons rebuild in full at the first run after the
deploy that adds it. A past season's stored `year` table without the column
reads as `None`; the season gets the field when it is next reprocessed.

Verify isolation with
`PYTHONPATH=. PROD=False GCS_BUCKET=statbotics-staging-site poetry run python
scripts/verify_offseason_isolation.py 2025 2026` (every TeamYear rating field
must be bit-identical; it only reads, so it runs in local mode against the
production bucket), and prediction quality with
`python -m src.models.backtest 2025 2026`.

### Offseason quality filters re-run every cycle

The offseason filters live inside `get_events()`, but the data they judge
(rosters, schedules) sits at *other* URLs with their own etags — the
`{year}/events` etag only moves on event metadata. So `process_year_tba` fetches
the event list with `revalidate=True`: on the explicit-etag path a 304 makes
`get_events` return an **empty list**, and an event dropped for "<6 teams"
before its roster went up could never re-enter. The per-event probes are tiered
(`OFFSEASON_REVALIDATION_HOURS`) to keep that cheap.

> **Gotcha — TBA ETags are NOT content fingerprints.** 2026wvrox's roster went
> 0 → 30 teams on event morning with **no change to the `teams/simple` etag**:
> a conditional GET against the stored etag 304'd forever while the pickled
> roster stayed empty, so the `<6 teams` filter dropped the live event on every
> cycle with no path back (2026txdri1 and 2026vagle2 hit the same trap the
> same day). Two consequences, both in code now:
> 1. Quality-filter probes **never send If-None-Match** (`_probe_mode` in
>    `read_tba.py`): they serve a tier-fresh pickle or refetch unconditionally
>    (`get_tba(..., fresh=True)`). Events inside start−1d..end+1d probe fresh
>    every cycle.
> 2. `check_year_partial` ends with a **dropped-candidate sweep**: type-99
>    events inside their event date window and absent from `event_objs` are probed fresh, and the gate
>    escalates when one would now pass the filters — nothing else can trigger
>    a recompute for an event the mirror never ingested (its match etags are
>    unchecked, the events-list etag doesn't move, and no page exists to ping).

## Season Prep

Season prep happens in two steps: a **pre-kickoff rollover**, which can
ship as soon as TBA posts the new season's events, and the **game breakdown**,
which needs the announced game. (There is no `CURR_WEEK` constant any more.)

**Pre-kickoff rollover** (done for 2027 on 2026-11-06):
- `src/constants.py`: `CURR_YEAR`.
- `src/breakdown.py`: a placeholder `key_to_name[YEAR]` with only the
  standard keys (auto/teleop/endgame, `rp_1..rp_3`, tiebreaker). **Required:**
  an unlisted year gets the pre-2016 single-key layout, and every
  `year >= 2016` path crashes looking up `rp_1`.
- `src/data/avg.py`: placeholder means, gated on "no week-1 matches".
  **Required:** with no matches `score_sd` is 0 and `get_init_epa` divides
  by it. Point EPAs are on an arbitrary scale until real data exists; the
  team order (prior seasons' `norm_epa`) is what is meaningful.
- Deploy. The old year's state snapshot does not carry over: the first gate
  tick finds no snapshot of the new season, notes `snapshot-absent` and
  starts a full cycle by itself, which writes it (`make reprocess-curr-year`
  does the same at once).
- Nothing to do for the old year. It becomes the **trailing year** and stays
  a live year until **Dec 28 00:00 America/Los_Angeles** of that year (the
  trailing window, a code rule in `src/data/trailing.py`): the gate's first
  tick after the deploy runs the bootstrap (a full trailing cycle; `make
  update-curr-year` answers `"trailing": "full"`), and from then on its
  offseason events refresh like current-year events. On the first gate tick
  after Dec 28 00:00 PT, window close retires it: a final fresh cycle,
  its site blobs under a new year epoch, its non-Parquet manifest entries
  removed, `trailing_year: null`. A rollover shipped after Dec 28 skips the
  trailing window: the first gate tick runs window close straight away,
  because the old year's current-year manifest entries are still there. Do
  **not** run `make reprocess-year
  YEAR=<old year>` as part of the rollover. Check with `make info`
  (`TRAILING_YEAR`, `TRAILING_WINDOW_OPEN`, `TRAILING_STATUS`) and
  `make verify-trailing YEAR=<old year> EVENT=<event key>`.
- Districts: compare TBA's `/districts/{YEAR}` with `VALID_DISTRICTS`; an
  unknown one is flattened to no district on its events, logged as
  `WARNING: unknown district`, and fails the health check `unknown_district`
  naming it.

**After the game is announced:**
- `src/breakdown.py`: real `key_to_name[YEAR]` and `derived_breakdown`.
- `src/tba/breakdown.py`: `clean_breakdown_{year}()` and its dispatch line.
- `src/data/avg.py`: replace the placeholder means (game-manual estimates,
  then week 0 — see `src/data/CLAUDE.md`).

Note for 2027 prep: the war-delayed 2026 Israeli events that ran after Worlds
(`2026isde1`, `2026isde2`, `2026iscmp`) are forced to OFFSEASON via
`EVENT_TYPE_OVERRIDES` (`src/tba/constants.py`) — a deliberate owner decision.
Offseason typing already keeps them out of season standings and out of the
2027 start-EPA seed; do not "fix" them back to district types.

## Seeding EPA Means from Preseason Events

See `src/data/CLAUDE.md` for the query and instructions.

## Teams and location: NorCal / SoCal, coordinates, team icons

**Location tables are code.** `scripts/make_location_tables.py YEAR` (or
`--live`) writes `src/data/locations/{year}.json`: each California FRC team's
half (`norcal` / `socal`), each California district event's half, and every
event's coordinates. Sources: FIRST's team and event search
(`es02.firstinspires.org/{teams,events}/_search`, no key, undocumented),
TBA's `/events/{year}` and `/district/{year}ca/teams` (`TBA_AUTH_KEY`), and
the Census 2020 ZCTA table checked in at `scripts/data/ca_zcta_2020.csv`
(remade by `scripts/make_ca_zcta_table.py`). An event FIRST does not list is
placed by the city TBA gives; a California district team FIRST has no
address for is placed by its TBA city the same way (the half of FIRST's
teams registered in that city), and a team neither places fails the builder
(`Unplaced`, naming it) with nothing written. The answers it read go to
`src/data/locations/evidence/{year}/`; `--from-evidence` remakes a table
without fetching, and the tests check the committed tables equal that remake
byte for byte. An answer of an unknown shape raises `ShapeError` and nothing
is written. The weekly workflow `.github/workflows/location-tables.yml`
(Mondays 06:17 PT) remakes the live seasons' tables and, when one would
change, runs the location tests and merges the change into `cph-staging`
itself, through a pull request titled "Location tables changed at FIRST" that
nobody reviews. It does not ship: the new table reaches the site at the next
`make ship`. Only a failed run needs a person. The running mirror
only reads the tables (`src/data/locations.py`); there is no table, so no
half, before 2026.
The seasons 2012 to 2025 (2021 had none) have tables too, for the Events order
files' `event_places/{year}`: event coordinates alone, no team and no half
(the script asks neither FIRST's California team search nor TBA's California
district list for a season before 2026, and its evidence holds the events'
answers alone). They were made once, on Wed 2026-12-16, and are not remade:
`--live` and the weekly workflow cover the current season and the one before
it; the remake test still checks every committed table. There is no table
before 2012 (`FIRST_PLACES_YEAR`): FIRST's event search places events from
2012. Many offseason events of 2013 and 2014 have only a state name for their
city at TBA and stay without coordinates.

- `ca_half` is set on `TeamYear` (California district team-years only) and
  `Event` right after the TBA step, so `agg.py` ranks the halves
  (`ca_half_epa_rank`, `…_percentile`, `…_team_count`; `epa.ranks.ca_half` in
  `to_dict`, absent when there is no half). `Team.ca_half`, `city` and
  `postal_code` are set by `refresh_teams` (the half from the newest table
  listing the team).
- `district=norcal|socal` means `district == "ca" AND ca_half == value` in
  `/v3/teams`, `/v3/team_years`, `/v3/events`; team events and matches join
  through the event (`/v3/matches` takes `district` too); the site's Matches
  filter (`_event_filters`) likewise. Every season's tables carry `ca_half`
  (`scripts/check_shims.py` checks every season's tables in production for
  it); a table without it makes the read fail, an error, never "no rows".
- Health checks: `ca_team_without_half`, `listed_event_without_coordinates`
  (`location_invariants`). FIRST does not list every offseason event; one
  placed by TBA's city alone can stay without coordinates (11 of 362 in 2026,
  misspelt cities among them).
- **Location corrections**: an event neither FIRST nor a city search places
  (FIRST answers lat 0, lon 0 for its venue and for every team and event in its
  city) is placed by hand in `scripts/data/location_corrections.json`, by season,
  one entry per event with `key`, `lat`, `lng`, `place` (the venue, or the city
  when the venue's point is not known) and `why`. A correction is used only
  while the sources give no point for the event; an entry missing a field, an
  event corrected twice, or a correction naming an event TBA does not list
  fails the builder (`ShapeError`) with nothing written.
  An entry with `"replaces": "source"` (any other value fails the builder)
  replaces a point the sources do give, for a source point known wrong that
  the distance rule below cannot catch; its `why` says what the source got
  wrong.
- **How a city search agrees** (`place_city`): a FIRST team or event counts
  only when it has the event's city name, its country (TBA's spellings
  "United States", "Usa", "US", "YSA", "Turkey", "AU", "CN" turned into
  FIRST's) and, where the event names a state or province in a country whose
  subdivisions both sides spell by one scheme (USA, Canada, Australia, Brazil,
  Mexico, Türkiye: `subdivision`, abbreviations and spelled-out names alike),
  the same one. With none, the city search gives no point: never another
  state's city of the same name (Roseville MN was once placed between
  Roseville CA and MI). A US event whose "city" is only its state's name
  ("California", CA), or any event whose "city" is its country's name, has no
  city to search (`is_region_name`; New York, NY is a city).
- **FIRST's own point is checked** against the event's own city, as the city
  search places it: farther than `MAX_SOURCE_KM` and it is refused, printed
  by the script (`<year> <key>: FIRST's point … refused, <n> km from <city>`)
  and the city's point is used. So the script asks the city of every event,
  FIRST's listed ones included. `MAX_SOURCE_KM` is 100: over the 2,151
  events of 2012 to 2027 with both points (Wed 2026-12-16), half lie within
  2 km of their city's point, 99% within 76 km, and the largest distance of a
  point that is right is 76 km (Kingsford MI); the smallest distance of a
  point checked wrong is 105 km (Monterrey 2020). Every refusal of that sweep
  was checked against the venue TBA records (2015pncmp Cheney, 2020incol
  Columbus IN, 2023incmp Anderson, 2023midtr Detroit, 2025camb Hollister,
  2026txfar and 2027txfar Farmersville). FIRST's own geocoding is wrong in
  whole places, its teams' points with it, so the rule cannot see those:
  Torreón (in Chiapas), Monterrey (about 115 km off) and Türkiye (Istanbul's
  districts 150 to 470 km east, Gaziemir and Ankara's districts off) are
  corrections with `"replaces": "source"`. The corrections file holds 171
  entries (132 for 2012 to 2025, 19 for 2026, 20 for 2027), 66 of them
  replacing a source point.
- **The state and province test** (`tests/test_location_tables.py`, boxes in
  `tests/data/region_boxes.json`): every committed point lies inside the box
  of the US state, Canadian province, Mexican state, Turkish province (34, 06,
  35, 33) or country (Türkiye, Israel) TBA names for the event, with a
  half-degree margin; an event whose state at TBA is wrong is listed in the
  test with the reason.
- The current season's `events/{year}` carries each event's `lat` and `lng`
  from the location table (`site.event.coordinates`, null when not known), the
  same values the home listing carries; past and trailing seasons' events files
  carry none. The home listing (`home/listing`) carries `weeks`
  (`home.season_weeks`: each week's first and last start dates, event count,
  types and countries) all season.

**Team icons** (`src/data/avatars.py`, `src/google/icons.py`). Avatars come
from TBA's `/event/{key}/team_media` (one request per event) and
`/team/frc{n}/media/{year}` for teams at no event, through
`read_tba.get_media` (no pickle cache). Each is checked (PNG or JPEG — 2 of
59 at 2026cascmp are JPEG — 40 x 40, at most 64 KB) and saved again as
lossless WebP, exact pixels, no metadata; `white` flags under 8% ink on
white. Icon files `icons/{year}/{start}` (one per `TEAM_PART_STARTS` entry,
`public, max-age=86400`) live in R2 only, at the key plus `.bin`: read there
for a team's earlier icon and to build icon sheets, and written there
(`site_store.mirror_put`) only when their bytes change. A read or write that
fails is recorded with the file's path (`read-failed`, `write-failed`) and
fails the run, a past season's reprocess included. A team without an avatar
takes its latest earlier season's icon; seasons before 2018 take 2018's;
packed B-team ids take their team's. A refused avatar (wrong size, too large,
not PNG or JPEG, not decodable) keeps the team's latest earlier icon and is
logged `ICONS {year} refused avatar of team {n}` (a designed degradation). ETags and converted avatars
per answer: `state/avatars/{year}`; last full fetch per season:
`state/avatars/last_full`.

The pages draw icons from **icon sheets** (`icons.build_sheet`,
`write_sheets`), written with the icon files by the same calls: per season
and team part one lossless WebP of the distinct icons of the teams that have
one (32 columns of 40 px cells, a second robot shares its team's cell), named
`icon_sheets/{year}/{start}.{first 12 hex of SHA-256}.webp`, immutable, in R2
and Google (`site_store.put_image`, skipped when Google has it), then the sheet
index `icon_sheets/{year}/{start}` (`max-age=86400`):
`{"year", "start", "size", "cols", "sheet", "teams": {team: [slot, white]}}`.
An empty part still gets a one-row transparent sheet, so every index names
an image. The daily job also builds sheets for any season with icon files
that lacks any part's sheet index (`sheets_for_seasons_without`, no TBA) and
deletes an image no index names once the index that replaced it, and the image,
are 48 hours old (`gc_sheets`; `SHEET_GRACE` is twice the index's `max-age`:
Cloudflare's copy, then a browser's). The grace counts from the index's
creation time in Google's storage, which each write renews; counted from the
image's own creation, it deleted a three-day-old image on the run that
replaced its index while Cloudflare still served the old index (Tue 12-15). The data-URI icon files stay
written for pages of earlier builds. The blob collection deletes nothing under
`icons/`; a lost icon file is rebuilt by `make update-icons` (live seasons) or
`make reprocess-year` (a past one).

**Season prep:** make the new season's location table
(`python backend/scripts/make_location_tables.py YEAR`, `TBA_AUTH_KEY` set)
once TBA and FIRST list its events, and check FIRST's California district
rule (the county line) and both championship rosters against it.

## Failures and Sentry (`src/failures/`)

How the mirror sees work that failed or never ran; the rules are in
[the requirements](../docs/superpowers/specs/2026-12-11-no-fallbacks-design-requirements.md#how-failures-are-seen)
and [DATA-REFRESH.md](../docs/superpowers/rig/DATA-REFRESH.md) §9.

- **Every pipeline entry point runs inside `failures.run(source)`** (sources in
  `src/failures/sources.json`: the tick, the two cycles, the four daily jobs,
  the reprocess job, the fills, the replay, `api`; besides them the watcher's
  sources and `writer-switch`, judged from the switch record alone). In the run, code records what went wrong with
  `failures.current().fail(kind, subject)` or `.note(kind, subject)`; an
  exception that leaves the run is `run-failed`, sent to Sentry and
  re-raised. A run entered inside another on the same thread joins it.
  Kinds are fixed lists (`KINDS_FAILURE`, `KINDS_NOTE`); a subject is a
  season, an event key or a prepared file's path (`SUBJECT_PATTERNS`), never
  error text, so nothing public can hold a key or a host.
- **The record**: one object per source, `failures/{source}.json`, in the
  private bucket (`site_store.private()`, R2 bucket `R2_PRIVATE_BUCKET`, no
  public address), written at a run's end and, for long runs, at its start,
  conditional on the ETag read (a lost write re-reads and re-applies its own
  change, 5 tries, then `RecordUnwritable`, which fails the run). A record
  write that fails fails the run.
- **The failure check**, `GET /v3/data/failures?since=…`
  (`src/failures/route.py`): 200, or 503 with each failing source and its
  reason (`late`, `failed`, `not-finished`, `record-unreadable`); with
  `since`, what was already failing or late before it is `standing` and does
  not make it 503. In production it judges the group of sources the switch
  record `watcher/writer_state.json` names (`writer_state.GROUPS`, held to
  `tests/data/writer_state_contract.json`'s `judged`; absent, the record reads
  as a settled tick): under `tick` the tick, the cycles, the daily jobs, the
  reprocess, fill and replay jobs and `api`; under `watcher` the sources
  `watcher`, `watcher-nightly`, `starter`, `past-season-run` and `api`; under
  `switching` and `returning` `writer-switch` alone, late past the record's
  `bound_at`. `failures/_started.json` holds `"sources": {"<name>": "<iso>"}`,
  each source's judging start, and every lateness counts from the later of the
  source's own time and its judging start; a judged source with none is the
  failing item `no-start`. The ship's step `failure-init` (`failure_check.py
  --init`, before the roll) writes the file when absent and adds the judged
  group's missing judging starts as the file's own `started`; `writer_switch.py`
  writes a group's judging starts as now (`--judged-since`) just before the
  record moves to that writer. `failures/pause.json` holds lateness while a pause
  window lasts. A source newly failing is one Sentry error, remembered in
  `failures/_alerted.json`. `/info` shows `RELEASE_COMMIT` and `FAILURES`
  (each source's record without `change_seen`).
- **Sentry** (`src/failures/sentry.py`, `sentry-sdk`): `init()` runs at
  `main.py`'s import (and in `reprocess_year`); with `SENTRY_DSN` empty it
  starts nothing. A failure first recorded is a Sentry error; while it
  stands, a log line; a note is always a log line. A stored failure, and an
  entry of `_alerted.json`, is kept for `RETAIN` (7 days) after it was last
  seen, beyond its visibility, so a fault met only at the hourly probe or
  once a cycle is still one Sentry error; the failure check and `/info`
  judge by visibility alone. `render-failed` and `tba-gone` stand until
  cleared, whatever the source's window. `render-failed` stays recorded per file, but the
  new ones of one run are one Sentry error per fault (error type and the line
  it was raised at), sent at the run's end with their count and five sample
  paths; each file is a log line. One run sends at most
  `SENTRY_ERRORS_PER_RUN` (20) Sentry errors; past it, log lines, and at the
  run's end one error saying how many were held back. An error no route catches goes through
  `route_error`, at most `SENTRY_ERRORS_PER_DAY` errors a day per error type,
  top frame and subject (a route error's subject is its route pattern, as in its
  fingerprint) per process (the text is left out, so a varying text cannot
  make every call new). A route error's event carries its request's path and
  query string (`main.report_route_error` passes the address to `route_error`)
  and the fingerprint `["api-request", <route pattern>, <error type>, <function
  that raised it>]`, one issue per route and cause. A request for something the
  mirror does not hold, or asked wrongly, is the client's error and never a
  route error: routes answer it 404 (`HTTPException`), a `metric` that is no
  column 400 (`main.refuse_invalid_metric`), a bad parameter 422 (every number a
  route takes in its query string is bounded in `src/api/query.py`, so no value
  reaches SQL to raise there; `tests/test_api_errors.py` sweeps every route's
  parameters with out-of-range numbers and SQL's characters); no route
  catches its own exceptions (design: the API latency lines, "Client errors and
  server errors");
  every event loses the rest of its request, its
  user, the values of `TBA_AUTH_KEY` and the R2 keys wherever they appear,
  any R2 storage address's host and query string, and any Google storage
  address's query string (`STORAGE_QUERY`: a resumable upload's `upload_id`
  stands for authorisation to the object); frame variables are never
  collected. An error or log line the SDK loses (a failed send, a 429, a rate
  limit it holds back for, a full queue) is printed `sentry: not sent: …`,
  counted in `DROPS` and never fails a run. Besides the run lines (below),
  log lines are for standing failures, notes and errors past a cap; a line
  is readable in Sentry about a minute after it was accepted. `make
  sentry-test` sends and reads back a log line; `make sentry-recent-logs`
  prints recent ones.
- **What a report says** follows the report rule
  ([DEPLOY.md, "What a report says"](../docs/superpowers/rig/deploy/DEPLOY.md#what-a-report-says)):
  a title in plain words (`failures.TITLES`, `failures.title`,
  `failures.check_title`), the first step as the message's second line where
  one is known (`FIRST_STEPS`), and tags `part` (`pipeline` for every run and
  the failure check's alerts, `server` for a route error and the test entry),
  `source`, `kind`, `subject`. With an error, Sentry titles the issue
  `<type>: <value>` and groups it by the stack trace, so `sentry.error` puts
  the title at the head of the error's value and sends no fingerprint; with
  none, it must be given a fingerprint naming the fault (it raises without
  one), never the title's words.

  | Report | Title | Fingerprint |
  |---|---|---|
  | failure first recorded | `<type>: Update stopped: could not write manifest.json (cycle-current) — <text>`; with no error `Health check failed: season 2026 (cycle-trailing)` | Sentry's (stack trace); with no error `["pipeline", source, kind, subject]` |
  | `render-failed`, one fault | `<type>: File not rebuilt: could not build 3000 files, team/1 among them (cycle-current) — <text>` | Sentry's |
  | escaping exception (`run-failed`) | `<type>: Update stopped: an error no code caught, season 2024 (job-reprocess) — <text>` | Sentry's |
  | held back | `Errors held back: 4 more from cycle-current not sent (SENTRY_ERRORS_PER_RUN); see the log lines` | `["pipeline", source, "held-back"]` |
  | failure check alert | `Job late: job-icon-update has not finished for 26 h` (and `Cycle late`, `Run not finished`, `Failure check failing`, `Failure record unreadable`); tag `reason` | `["failure-check", source, reason]` |
  | route error | `<type>: API request failed: /v3/team/{team} — <text>`; `subject` the route pattern | `["api-request", pattern, type, function]` |
  | `--test` | `Test report from the server (release <commit 12>)` | `["server test error"]` |

  A new failure kind needs its entry in `TITLES` (a test fails without one).
  Log lines of failures and notes keep their text `source: kind subject`;
  the log line of a leading indicator's note (below) is titled by the same rule
  (`failures.NOTE_TITLES`, `failures.note_title`), e.g. `Run slow: it
  used 15% of its time limit or more (tick)`, and the run lines keep their
  own message form (`tick finished in 14 s: …`). The tags are the same
  everywhere: `part`, `source`, `kind`, `subject`.
- **Run lines** ([the run lines design](../docs/superpowers/specs/2026-12-15-pipeline-run-lines-design.md)):
  `failures.run` sends a Sentry log line (level info, structured
  attributes) at every run's start and finish, and a progress line (`event`
  `progress`, the finish line's attributes as the run stands) every
  `RUN_PROGRESS_S` (60 s) while it is open, from one daemon thread per run
  (`failures._Progress`) that copies the run's figures under the run's lock,
  takes no pipeline lock, stops when the run closes (also on an exception),
  is flushed at once, and is dropped while another progress line is still
  being sent (so a hung Sentry holds one thread); tests drive the interval
  through `failures._progress_wait`. Every line goes through
  `sentry.run_line` (`RUN_LINE_SENDER`, scrubbed, at most
  `RUN_LINES_PER_DAY` = 3,000 start, finish and skip lines and the setting
  `RUN_PROGRESS_LINES_PER_DAY` = 1,500 (a tunable the roll sets from `ship.env`) progress lines a day per process, so
  progress never silences a finish line; a progress line is built under
  `Run._lines_lock`, which `_close` takes, bounded by `LINES_WAIT_S`, to set
  the outcome, so none follows the finish line) and `flush_run_lines`
  (at most `RUN_FLUSH_S` = 2 s, inside the request: Cloud Run gives the
  SDK's batching thread no CPU after the answer). A joined run sends none;
  a busy skip sends one through `failures.skipped(source)`. The message and
  attributes are built in `src/failures/run_lines.py`; a line that cannot be
  built is printed and counted, never failing the run (`_emit`, on the
  allowed-fallbacks list). The trigger comes from `main.RunTrigger`
  (`X-Statbotics-Trigger` on the server's own calls, Cloud Scheduler's user
  agent). Leading indicators (`run_lines.trends`) record the notes
  `run-slow`, `memory-high`, `store-retrying`, `collection-backlog`, whose
  log line is sent once while the note stands (`Run._trend`). `/info` shows
  each source's `last_run`. `make runs` prints a day's finish lines per
  source, then the row store publish step's figures (`row_store_plan_s`,
  `row_store_send_s`, `row_store_digested`, `row-store-behind`, `row-store-owed` by bound)
  per source whose runs planned a publish.
- **API latency lines** ([the API latency lines design](../docs/superpowers/specs/2026-12-15-api-latency-lines-design.md),
  `src/failures/api_lines.py`): the middleware `api_lines.ApiLatency` (the
  outermost of `main.py`'s) times every request from when the HTTP protocol read
  its bytes (`src/serving.py`: gunicorn runs `-k src.serving.Worker`, whose
  protocol puts a `serving.Read` in the context variable `RECEIVED` and counts
  the request in flight from then, through `serving.HOOK`, which `api_lines`
  installs) to its answer's last byte. A **stall** is the loop's heartbeat
  overdue by 0.1 s or more while the watchdog thread ran on time: the watchdog
  reads every `WATCH_S` (0.1 s) and keeps its own heartbeat, and a step of
  its own longer than `WATCH_S + WATCH_SLACK_S` (the process frozen between
  requests, as Cloud Run freezes it, or starved) adds nothing
  (`Watchdog.observe`, published as `Latency.observed`). So the first request
  after an idle stretch or a cold start carries no wait. A request first seen
  during a stall, or within `AFTER_STALL_S` after one, was read after a
  stall: it carries the time since the loop was last seen running, at most
  the time the watchdog saw it held, as `waited_s`, an upper bound, inside its
  duration (`timed_from: stall`); summary lines carry `stalled_s`, `stalls`
  (each stall booked to the interval it ended in), `read_after_stall`. A
  call that holds the interpreter lock stops the watchdog too and is not
  seen as a stall. Tests move the clocks in watchdog steps (`hold` in
  `tests/test_api_lines.py`). It
  counts each request into a fixed histogram per route family and state
  (a run open in the process when it arrived, from `src/failures/open_runs.py`,
  which `failures.run` writes). A request of `API_SLOW_S` (1 s) or more sends a
  slow-request line (the pipeline's own requests excepted), at most
  `API_LINES_PER_DAY` (5,000) a UTC day; every `API_SUMMARY_S` (300 s) the first
  request to finish in a new interval hands the closed interval's summary lines
  to the sender thread and waits for them at most `RUN_FLUSH_S`, after its
  answer, without holding the loop; a clean shutdown sends the open interval.
  The event loop beats every 0.5 s (`main.py`'s startup event); a watchdog thread
  sends `stall-start` with the loop thread's stack when it has seen the loop held
  for `API_STALL_S` (5 s) with requests in flight, and `stall-end` when it beats
  again (one pair a minute, `API_STALLS_PER_DAY` = 100 a day). An interval whose
  public API 90th percentile is over 5 s with at least 10 requests records the
  note `api-slow` against the source `api` (`failures.record_note`, outside any
  run; no schedule, never counted). Nothing on the request path reads a store,
  a file or the network; lines go through `sentry.api_line` (`part: server`,
  scrubbed, `API_LINE_SENDER`), and a line that cannot be built or sent is
  printed and counted (`api_lines._safely`, on the allowed-fallbacks list). The
  settings are tunables the roll sets from `ship.env`. `make api-latency` prints
  the table from Sentry. Tests read the lines from the `api_lines` fixture and
  set the clocks `api_lines._mono` and `_wall`; `tests/test_startup.py` runs the
  Dockerfile's `CMD` with the real gunicorn and `src.serving.Worker` on the real
  app (lines at a fake Sentry, SIGTERM, a client gone, a worker class that
  cannot load). Caller-sent values on a slow line are cut in UTF-8 bytes
  (`PATH_BYTES`, `CLIENT_BYTES`, `CF_WORKER_BYTES`) and the method is from
  `METHODS`, so a line stays under `MAX_LINE_BYTES` (tested).
- **What the run lines and the API latency lines share**: the SDK's log sender
  (separate test hooks, `RUN_LINE_SENDER` and `API_LINE_SENDER`), the drop count
  `sentry.DROPS` (under a lock: four threads count into it) and the flush
  `flush_run_lines`. The SDK's flush holds its worker's lock for all of its wait,
  so `flush_run_lines` lets one flush run at a time and counts the wait for it
  toward the caller's `RUN_FLUSH_S`: against a hung Sentry no caller waits more
  than 2 s, and each sender keeps a fixed number of threads (one progress line in
  flight per process, one sender and one watchdog thread). The ceilings are
  separate: `RUN_LINES_PER_DAY` (3,000) counts start, finish and skip lines only,
  `RUN_PROGRESS_LINES_PER_DAY` (1,500) progress lines only; `API_LINES_PER_DAY`
  (5,000) slow-request lines only; `API_STALLS_PER_DAY` (100) stall pairs only;
  summary lines have no ceiling of their own, being at most one per route family
  and state per `API_SUMMARY_S`.
- **Adding a work figure to a source**: declare it in `FIGURES`
  (`src/failures/figures.py`, a count or a gauge, with a line of help); add
  it to the source's `SOURCE_FIGURES` when the source's finish line should
  always carry it (0 when not counted); call `failures.count("name", n)` or
  `failures.gauge("name", value)` with the literal name in the thread that
  entered the run, never in a pool's worker (the run is per thread; outside
  a run the call does nothing). A gauge of one season is set with
  `season=` (`process_year`'s `full`, `events`, `matches`): a run of
  another season ignores it, so the reprocess job's line carries its own
  season's events and matches, not those of the current-season re-render it
  chains inside its run. `tests/test_run_lines.py` fails on an
  undeclared or non-literal name and on a declared name no code counts. The
  store figures (`gcs_*`, `r2_*`) are counted by hooks on the two clients
  (`figures.count_gcs` in `storage._bucket`, `figures.count_r2` in
  `R2Mirror`), for every run open meanwhile. The names:

  | Source | Figures |
  |---|---|
  | every source | `duration_s`, `limit_s`, `limit_share`, `outcome`, `failures`, `notes`, `failure_kinds`, `note_kinds`, `errors_sent`, `gcs_calls`, `gcs_faults`, `gcs_slowest_s`, `r2_calls`, `r2_retries`, `r2_slowest_s`, `rss_peak_mb`, `mem_limit_mb`, `mem_share`, `instance_age_s`, `cold`, `sentry_drops`, `run_lines_held`; `unread`, the process figures that could not be read (`run_lines.process_figures`: left out, named here and in the message, never failing the run) |
  | `tick` | `probes`, `probes_changed`, `scheduled`, `idle`, `live_copied`, `live_deleted` |
  | cycles | `full`, `events`, `matches`, `files_built`, `files_unchanged`, `files_written`, `bytes_written`, `index_entries`, `snapshot_bytes`, `health_checks`, `health_checks_failed`, `live_copied`, `live_deleted` |
  | `job-blob-collection` | `objects_listed`, `objects_referenced`, `objects_in_grace`, `objects_stale`, `objects_deleted`, `backlog_left`, `bytes_freed`, `team_parts_deleted`, `evidence_deleted` |
  | `job-tba-sweep` | `paths_checked`, `paths_changed`, `paths_unanswered`, `paths_gone` |
  | `job-team-refresh` | `teams_read`, `teams_changed`, `files_written`, `bytes_written` |
  | `job-icon-update` | `avatars_read`, `avatar_paths_failed`, `icon_files_written`, `icon_sheets_written`, `icon_sheets_deleted` |
  | `job-reprocess` | `events`, `matches`, `files_built`, `files_written`, `bytes_written`, `health_checks`, `health_checks_failed` |
  | TBA's answers, every source that asks | `tba_200`, `tba_304`, `tba_404`, `tba_429`, `tba_fault` |
- **Tests** assert on `failures_seen` (every start, fail, note and clear),
  `sentry_sent` (every event), `run_lines` (every run line) and `api_lines` (every
  API latency line), fixtures in `tests/conftest.py`,
  which also makes the record's waits 0. Only `test_failures.py` and its
  neighbours read the stored objects.

## The row store (`src/row_store/`)

The API Worker on Cloudflare answers the public API from the row store, a SQLite
database in a Durable Object holding each row's filter columns and its finished answer
([the design](../docs/superpowers/specs/2026-12-16-server-on-cloudflare-design.md); the
shapes in [the interfaces](../docs/superpowers/plans/2026-12-17-server-on-cloudflare-interfaces.md),
sections 3 to 6). In phases 1 and 2 no client reads it; the server answers every request.
From the routing switch (phase 3) the API Worker answers the public API at both API addresses from
it, while the server keeps the pipeline and this step.

- **What the step does.** `send.publish_rows(year, objs, teams)` builds only the rows
  that changed and sends those whose hash differs from the last-sent record
  (`state/row_store/main/{year}/{table}.json`, `state/row_store/main/teams.json`, by
  generation, `no-store`), with deletes of the keys gone, in batches of
  `ROW_STORE_BATCH_ROWS` with a pause of `ROW_STORE_PAUSE_S` after each, table by table
  (`year`, `events`, `team_years`, `team_events`, `matches`, `teams`), then commits. A
  row's `body` is `answer.answer_json`, the route's own bytes, which
  `tests/test_row_store_answer.py` holds to the server's app. Every JSON a row holds (body,
  board rows, the hash's columns) is written by `answer.dumps` (orjson), byte for byte what
  `json.dumps` wrote; a number that is not finite is refused in the hash's columns and board
  rows (`json`'s `allow_nan=False`) and written `null` in the answer, as the route writes it
  (`tests/test_row_store_encoding.py` against `tests/reference_encoders.py`, every JSON and
  float column of every table planted; past seasons and 2026 in March by `make
  row-encoding-check`).
- **Only the rows that changed are built.** The record keeps beside each row's hash
  `"d:v:g"`: the digest `d` of what the row was built from (`rows.input_digests`: the
  object's field values, pickled with no memo so the bytes depend on the values alone;
  for a match also its event's name and week and its place in the season's order,
  `boards.board_inputs`) and the version `v` of the code that built it
  (`rows.inputs_version`: a digest of `src`, the schema, Python and the packages that
  make a row's bytes, and `CURR_YEAR`). Each publish digests every object of the season
  and builds (`rows.build_some`, the board columns through `boards.board_columns` for
  those matches alone) first the rows whose digest differs from the record's, with the
  deletes, then the rows whose digest is the record's under another version (a release
  builds every row again): a row whose inputs and code are the record's has the record's
  hash. The record keeps `"d:v:g"`, `g` the digest version (`rows.digest_version`: the
  code that makes digests, the stored columns and types, Python and pyarrow). A row is owed
  only for a release when its digest, made the same way (same `g`), is the record's and
  only `v` differs; a digest that differs under the same `g` is a real change whatever
  `v`; a row the record keeps under another `g` or none cannot be told apart and is owed
  as changed (`send.TablePlan`; the cautious side: a spurious 15-minute failure is
  visible, a real change left to the 26 h bound is not). So it sends exactly what a whole-season build (`rows.build_rows` through
  `rows.with_boards`, which the fill and the replay still use) diffed against the record
  sends; `tests/test_row_store_changed_rows.py` proves it batch for batch over partial
  runs of the recorded events and through a refused send, the same rows after a change
  of code, and field by field that every field a row reads moves its digest. Ranks and
  percentiles that move across the season move their rows' digests. The record takes
  every acknowledged row, and the digest of every row built whose hash it now holds,
  whatever the outcome. A digest is taken over the row's stored columns as its Parquet
  table holds them (`parquet.arrow_table`: each column in its stored type, a JSON column as
  its text), with the season and, for a match, its board inputs: a row is built from those
  columns alone, so a run's objects, the tables it wrote and the tables read back (the
  fill, the tick's payment, the sweep's) digest alike (`test_row_store_changed_rows.py` "a
  season read from its tables digests as the run that wrote them"). A cycle hands the step
  the tables it built for its Parquet files (`parquet.build_parquet`, `publish_rows(...,
  tables=)`), so the objects are not encoded twice. **A publish costs what changed**: the
  process keeps each table's last values and digests (`rows._DIGESTED`) and digests again
  only the rows whose values or board inputs differ, compared column by column in Arrow
  (floats by their bits), the count being the run figure `row_store_digested`; the
  last-sent records and the ledger are kept parsed between publishes
  (`state_objects.read_held`), so a publish reads each with one metadata call (its live
  generation: a second instance or a job may have written it) and downloads only what
  another process wrote. A new process starts empty and digests every row once.
  `test_row_store_changed_rows.py` "a publish's work is proportional to its change"
  counts the work. What a season that is not live leaves is let go after its publish or
  payment (`rows.forget_season`, `record.release_season`): the process holds the live
  seasons and the teams between publishes (about 225 MB for 2026), one past season more
  while its own publish runs.
- **A payment reads one generation, no older than the record's.** A payment (a tick's,
  the sweep's; `send._tables_for`) reads its objects and its Arrow tables from one table
  directory taken at a fresh check of the table index (`db_duckdb.snapshot`, past the API's
  30 s `SYNC_TTL`, naming the index generation). Each last-sent record keeps `tables`, the
  index generation of its newest rows (a cycle's: the live index generation at its step; a
  payment's or the fill's: the one it read). A payment whose generation is older, or
  unknown, sends nothing, leaves the ledger as it was and notes `row-store-behind`; so no
  path (cycle, tick, sweep, fill, either instance) leaves the row store holding older rows
  with nothing owed. A record from before `tables` holds none, and a payment then goes
  ahead.
- **What is owed.** What a publish planned and did not bring to the record (rows not
  built, built and not acknowledged, deletes not sent) is kept per season and for the
  teams in the ledger `state/row_store/main/owed.json` (`record.read_owed`: since when,
  rows, rows whose inputs changed). The next publish of the season pays it. **Every
  tick** (`src/data/router.py` `_pay_live_debts`, after its probes, an idle tick's too)
  pays the rows whose inputs changed (`send.changed_only`) of the live seasons (the
  current season, the trailing season while its window is open: `send.is_live_entry`)
  and of the teams table, through `send.pay_owed(store="main", live_only=True)`, under
  the pipeline lock, all within one `ROW_STORE_SEND_BUDGET_S` (each payment given what is
  left), oldest debt first, stopping at the first payment that fails; an entry that owes
  only rows rebuilt for a release is not read or paid by a tick (a whole season's rebuild
  is 21.8 s of building beside the tick's fixed costs, and it answers a client the same
  before and after): the season's next publishes and the daily sweep pay it. A tick that
  finds the lock held (a cycle or the sweep is publishing) pays nothing, and the debts
  keep their age. The daily sweep
  (`send.pay_owed()`, at the end of `revalidate_tba`'s run) pays every entry with no
  budget, each season from its pipeline tables, once the row store has answered one read
  within `ROW_STORE_SEND_BUDGET_S` (else one `row-store-failed` and nothing paid), stopping
  at the first payment that fails, so a past season, which publishes only at
  its reprocess, ends caught up without anyone acting; the fill clears its seasons'
  entries. A publish the budget stopped notes `row-store-behind`, its log line giving the
  rows owed, and so does a publish whose budget was spent before it opened (the records'
  reads and the season's digests took it; the row store was not asked, so it is no
  `row-store-failed`); when the budget ends, the rows built and not yet sent go in one last
  batch, so a stopped publish keeps everything it built. The run figures `row_store_owed`
  and `row_store_owed_age_s` give the ledger's rows and the time since the entry that has
  owed longest last owed nothing (not the age of the oldest row owed: it grows while rows
  stay owed, however recently each was owed), and
  `row_store_plan_s` the step's fixed cost before its first call (the records' reads and
  the digests). **Two bounds** (`send.overdue`), each its own failure `row-store-owed`:
  rows whose inputs changed, of a live season or of the teams table, owed longer than
  `send.OWED_LIVE_S` (900 s, three ticks, counted from the entry's `changed_since`), subject
  `row_store/{year}/changed` or `row_store/teams/changed`; and any debt older than
  `send.OWED_MAX_S` (26 h: the sweep's day and 2 h of slack), subject `row_store/{year}` or
  `row_store/teams`; at every publish, tick and sweep while it stands. Its title and run
  line name the bound by the subject (`failures.run_lines.owed_bound`: "15 min", "26 h").
  Rows owed only because the code that builds them changed (a release's rebuild, about
  40,000 rows a live season) answer a client the same before and after, so they keep the
  long bound; the season's publishes pay what each publish's budget leaves, two publishes
  for a season at the measured rates, and the sweep the rest
  (`test_row_store_changed_rows.py`). The tick's read of a season's tables is inside its
  budget, its length the figure `row_store_owed_read_s`; a tick that scheduled a cycle pays
  after it, in a tick run of its own, inside a request of its own (`pay_owed_endpoint`,
  `GET /v3/data/pay_owed`, the tick's last background call); a tick in a daily job's minute
  pays nothing.
- **No work after an answer.** Cloud Run gives the service a processor only while a request
  is open (it is throttled between requests), and Starlette runs a route's background tasks
  after its answer. So a background task only sends one of the server's own calls, whose
  work runs inside that call's request (`_start` in `src/data/router.py`;
  `test_row_store_owed.py` "a route's background tasks are only the server's own calls").
  The payment once ran in the tick's background task itself: in the match-day rehearsal of
  Tue 2026-12-22 its read of the tables, 2 to 9 s with a processor, took 31 minutes while it
  held the pipeline lock and seven ticks skipped.
- **What a client of the API sees when the row store is behind** (from phase 3; the
  plan's "Differences from the approved design", item 11, the owner's ruling of Thu
  2026-12-17: live pages served fast outrank the API's freshness). The send stays after
  the snapshot within its budget, so a slow or failing row store never delays a publish
  of prepared files. The API answers from the rows last sent: after a stopped or failed
  send they can lag the prepared files, by at most about 15 minutes for a live season
  before the lag is the recorded failure `row-store-owed`; a row store that keeps
  refusing is `row-store-failed` at every publish and every tick that owes. Writes stay
  exact: nothing is rounded or skipped, only delayed.
  A step that fails before its plan (a last-sent record that cannot be read) writes no
  ledger entry: it is the failure `row-store-failed`, and for a past season the fill
  (`make row-store-fill YEAR=…`) is what repairs it.
- **The check.** After a complete send the check compares each table's count and
  checksum with the row store's: it shows that the row store holds the record plus what
  was built. Then `send.check_sample` builds `ROW_STORE_CHECK_SAMPLE` (50) rows the
  publish did not build, drawn by the publish's number so publishes go round the season,
  and compares them with the record: a row a wrong digest skipped is `row-store-differs`.
  The fill's check compares every row built from the tables.
- **Where it runs.** After the snapshot, at five places in `src/data/main.py`: the partial
  current-season cycle, `publish_curr_year`, the trailing publish, a past season's
  recompute (after its record and Events order files) and `refresh_teams` (the teams table
  alone). Only the current season's publishes send the teams: the API reads the newest
  season's teams file only. The step always sends: its switch `ROW_STORE_SEND` was removed
  at phase 3's step 0.
- **How it fails.** A call answered 5xx or not answered within `ROW_STORE_TIMEOUT_S` is
  tried again after `ROW_STORE_RETRY_S`, three tries in all (`client.TRIES`); a 4xx is not
  tried again. Every answer is read through `client._int`/`_str`: a 200 of another shape is
  a refusal. The step has one outer edge, `send.publish_rows`, which takes every
  `client.PublishStepFailed` (a refusal, no answer within the retries or the budget, an
  answer of another shape, at any call the check's included, or a last-sent record that
  cannot be read or written, `record.RecordUnavailable`) and records one
  `row-store-failed` naming the table (`row_store/{table}/{year}`, `row_store/teams`)
  without raising: the run's files and snapshot are already written, its later steps run
  and no run is repeated (the design's phase 1, and from phase 3 the plan's Differences
  item 11; the one catch, `kept` on the allowed-fallbacks list). Nothing inside the step catches these. The daily sweep records
  a season's etags when its reprocess recorded only these kinds or `health-check-failed`
  (`sweep.AFTER_THE_PUBLISH`). A check that differs records `row-store-differs`; the fill
  repairs it once its cause is found. Nothing raised holds the token.
- **The budget.** `ROW_STORE_SEND_BUDGET_S` (`settings.send_budget_s`: a required setting
  with no default in production, set by every roll from the routing switch, 15 s while the
  server answers API clients and 30 s once the API Worker does; DEPLOY.md §3, "The send
  budget") counts from the step's start: the
  record's reads, the digests, building the rows, every call, the waits and pauses, and
  the check. Each call's time-out is the smaller of `ROW_STORE_TIMEOUT_S` and what is left,
  no call starts once it is spent, and no rows are built and no batch is sent unless
  building them (at the slowest build so far; the first build of a send at 3 ms a row,
  `send.UNTIMED_BUILD_S_PER_ROW`), the batch and the commit
  (`send.CLOSING_CALLS`) still fit, each at the slowest call of this budget so far; nothing
  is kept from one budget to the next. The check's calls are not kept back while sending:
  after a complete send the check runs only while its calls fit (`send.check_fits`). A
  tick's payment begins a later entry's read only while more is left than this tick's
  slowest read of the same kind (a season's, the teams'). A send stopped by the budget commits
  what it sent and records the note `row-store-behind`, as does a complete send that left
  no time for the check; what is left is owed (above). Measured on production's 2026
  tables (40,293 rows) on an aarch64 Linux machine, after the change that made a publish
  cost what changed (interfaces, "Settled after the preparatory ship", with the table
  before and after): the digests 0.5 s after one scored match or none (every row 1.7 s,
  once a process), the records five metadata calls, building 0.57 ms a match row (2,522
  rows 1.45 s), a whole-season build 21.8 s; production ran the same Python work 3 to 5
  times slower (2 vCPUs shared with API requests). The step runs with the objects the
  process already holds frozen out of the garbage collector (`send._collector_frozen`):
  with a million objects held, a full pass walked them all and the tables' read took 6 s
  against 2 s. The step holds about 225 MB between publishes for 2026 (209 MB of Arrow
  columns, the digests, the records).
- **The column version.** Each publish's opening carries `schema.json`'s `version`
  (`schema.columns_version`, over every stored column); a row store built with another
  answers 409. Regenerate `schema.json` (`python -m src.row_store.schema --write`) after a
  model's columns change; the row store adds the new columns itself, and the next fill
  writes them.
- **The fill** (`python -m src.row_store.fill [--year YEAR] [--store main] [--check-only]`,
  source `job-row-store-fill`) brings a row store to the pipeline tables from its own keys,
  with no budget, makes each last-sent record again (with each row's input digest) and prints
  `row-store-fill {year} {table} upserts=… deletes=… count=… equal=yes|no`.
- **The replay** (`python -m src.row_store.replay --day YYYY-MM-DD --season 2026
  --max-publishes N [--batch-rows N] [--pause-s S]`, or `--season 2026 --list-days`;
  a slice of the day, publish 0 and at most `N` minutes, its projected upserts and
  deletes printed before it writes (`Replay.project`); the first day of week 1 refused,
  as its start has no week 1 score to rate from; source `job-replay`,
  the Cloud Run job of `make replay-match-day`, run limit 21,600 s) sends to the row store
  `replay` only, with no budget, to time publishes against reads. Publish 0 brings it to
  the season as at the day's start (every match of the day and after unplayed, the season
  rated again) against its own keys; each later publish plays the matches of one minute of
  the day and rates the season again as a cycle does, sending against an in-memory
  record kept with each row's input digest (`record.taken`, the last-sent record's rule).
  Every publish is planned as the pipeline's (`send.plan_publish`), so a later publish
  builds only the rows whose inputs moved; publish 0, from the row store's keys alone,
  builds every row. It asks TBA nothing, so rankings and alliances stay as the tables hold
  them, and writes nothing to Google's storage or the site bucket. One line per publish:
  `replay {day} publish={i} matches={m} upserts=… deletes=… rows_written=… send_s=…`
  (`send_s` includes building the rows the publish builds, as the pipeline's budget does).
  **A day of week 1 changes every row of the season at every publish** (about 40,000 for
  2026, about 170,000 `rows_written`): week 1's scored matches make the season's score
  average (`avg.process_year`), from which every team's starting rating is made, and the
  replay also holds every later match of the season as unplayed, each with predictions
  that move with every rating. After week 1 a minute changes its own matches, the
  unplayed matches of its teams, the year and its event, and team rows
  (`test_row_store_replay.py`).
- **Run figures**: `row_store_built` (rows built), `row_store_sampled` (rows the check's
  sample built), the gauges `row_store_owed` and `row_store_owed_age_s`, `row_store_upserts`, `row_store_deletes`, `row_store_rows_written`,
  `row_store_batches`, `row_store_retries`, `row_store_checked`, `row_store_differs` and the
  gauge `row_store_send_s`, on the cycles, the team refresh, the reprocess job, the fill and
  the replay; the gauge `row_store_plan_s` on every run whose publish step planned (a tick
  that paid among them).
- **Tests** reach the row store through `tests/fake_row_store.py` (`FakeRowStore.adapter()`
  mounted by replacing `client.new_session`; `tests/conftest.py`'s autouse fixture
  `row_store` mounts a fresh one for every test, since the step always sends, and a test
  that mounts its own replaces it) and move the client's clock
  (`client._monotonic`, `client._sleep`).

## The match-day watcher (`src/watcher/`)

The process that replaces the tick in the rehearsal now and in production at the writer
switch ([the design](../docs/superpowers/specs/2026-12-23-match-day-watcher-design.md);
production's move in
[the watcher-in-production design](../docs/superpowers/specs/2026-12-24-watcher-in-production-design.md)):
`python -m src.watcher` (the cycle loop) and `python -m src.watcher --nightly`. No module of
the tick imports it (`tests/test_watcher_isolation.py`).

- **The writer switch** is `DATA_WRITER` in `ship.env`, `tick` or `watcher` (production's
  value since Sun 2026-12-27); every
  `make ship` brings production to it. The switch record `watcher/writer_state.json` in the
  private bucket (`src/writer_state.py`, read only; written only by the ship's steps
  `writer-switch-prepare` and `writer-switch`) is the actual state: `tick`, `watcher`,
  `switching` or `returning`, the step, the holder and the starter; absent, it reads as a
  settled tick. The Makefile derives `WATCHER_RUNS` from `DATA_WRITER` (`none` under `tick`,
  `starter` under `watcher`) for every job, and the roll reads it from the switch record
  (`starter` while the record names a watcher, so on the way back the refusal stays on until
  the starter is gone); under `starter`
  `settings.refuse_when_watcher_writes`, called first by every writing entry point, makes a
  route answer `409 watcher-writes` and a job raise `WatcherWrites`, writing nothing. Under
  `tick` the watcher runs only in the rehearsal: the production failure check judges the
  tick's group of sources, every roll and job sets `ROW_STORE_RECORDS=google`, and each ship
  builds and pushes the production watcher image (`watcher-image`) and checks that no
  production starter exists (`starter-deploy`).

- **It computes the whole season every cycle with the tick's own steps**
  (`season.compute_season`): the tick's reader runs over the watcher's held answers, served
  through `src.tba.main.session` (`season.serving`, the reader's force flag on), then
  `apply_locations`, `avg`, `wins`, `epa`. No rating code is changed or patched.
- **A long-running process meets state a short run never does.** `models/epa/init.py`
  `get_constants` is `lru_cache`d on the `Year` (as upstream's and the tick's). A `Year`
  hashes by its season and compares by every field (the attrs class's `__eq__`, ahead of
  `Model.__eq__`), and every computation builds a new one, so each gets its own averages;
  only the same object changed after it was cached would get older ones back, which no
  computation does. The cache keeps every `Year` it is given, so the watcher empties it
  before each computation (`season.compute_season`). The equivalence tests run many cycles
  in one process so any carried state shows as a difference with the tick's publish.
- **Tests**: `tests/watcher_fakes.py` (the cycle's rules in milliseconds, every part a
  fake) and `tests/watcher_harness.py` (the recorded slice through the stand-in, the real
  reader, rating code, renderers, row store protocol and store, compared with the tick's
  whole-season publish).
- **Failures**: kinds `watcher-behind`, `watcher-differs`, `watcher-blind`,
  `watcher-lease-lost`, `purge-failed`; sources `watcher` (a run a UTC day; each cycle
  writes the record through `Run.checkpoint`, and the rule `watch-day` judges it late after
  145 s without a cycle inside a watch window of `watcher/calendar.json`), `watcher-nightly`
  and `starter`. A writer thread records into the day's run through `failures.joined`.
- `src/google/storage.py` reads `GCS_BUCKET` when it opens the bucket, not at import: the
  watcher imports its renderers and holds no Google setting.
- **The same prepared set as the tick's full cycle**: the index's files, `events/all`, the
  home files, the record files, the Events order files, the season figures file and the
  team figures parts, the live copies; and the teams as
  `post_process` and the prune make them, every cycle (`season.published_teams`). Both read
  the same `SEASON_WIDE_FIELDS`, so they agree under either value
  (`test_watcher_equivalence.py`, both values); the rehearsal runs `left_out`, where a score
  writes its forced set (its event's, its teams' and their events' files, the season lists
  and parts, the season figures file, home, Upcoming, records) and nothing else
  (`test_watcher_volume.py::test_score_writes_forced_set`): 45 files and 60 writes for one
  qualification score of the recorded season (measured Fri 2026-12-25, `make
  season-file-volume`; the design's ceiling is 64), against 2,212 files and 2,267 writes with
  the old fields embedded (`make season-file-volume SEASON_WIDE_FIELDS=embedded`, the same
  day). The nightly pass compares both families as it compares every other file. Past
  seasons' inputs come from the past seasons' copy (`seed_copy`), made in production by the
  adoption at the writer switch and installed by the watcher from each past-season run's
  result; in the rehearsal by `python -m src.watcher.seed_copy`. The
  slice tests compare all of it, and every table, with the tick's own `_update_curr_year_held`.
- **The live seasons come from the past copy** (`past.live_years`): the current season, and
  the trailing season while its window is open and after it until the past copy holds it
  (its window close's result installed). `Watcher.years` and the nightly pass
  (`nightly.run_pass`) both take it, so a watcher started after the close's date keeps the
  retiring season and the pass computes what the watcher computes. `GET /ready` names them
  (`{"ready": true, "live_years": [...]}`, `server.answer`): a grant whose first cycle came
  after a trailing season's close instant queues that close when its first ready watcher still
  computes the season (`watcher-starter/src/past.ts` `closeOwedByWatcher`), so 2026's window
  close is done once whether the writer switch comes before Mon 2026-12-28 00:00 PT, across
  it, or after the tick's close. **Which seasons are past has one source, the index**:
  `seed_copy.past_seasons(index)` is every season before the current one but the index's
  `trailing_year` (the adoption passes the index it adopts, the return job the watcher's own
  `watcher/manifest.json`), never `trailing.is_live_year`; `Past.read` takes the summaries of
  the seasons its copy holds (`tests/test_watcher_window_close.py`).
- **A past-season result is kept until installed whole** (the rules in
  [the watcher-in-production details](../docs/superpowers/specs/2026-12-24-watcher-in-production-design-details.md),
  "Past-season runs"): `POST /past` refuses 409 a result an object of whose install is
  absent (`Watcher._uninstallable`; the grant records `past-refused`); a taken result
  becomes an `Installing` that owes its rows, its index write and its fixed-name files, and
  is reported by `GET /past` (`Watcher.past_report`) once it owes nothing. The grant keeps
  the result and hands it to every next watcher until a report names it finished, and
  starts no run of that season meanwhile. An install's unwritten rows and index write are
  handed over again after a right regained or a resynchronisation (`Watcher._read_again`).
  `Watcher.done` stops a watcher by itself only once each result is installed and reported,
  and only after a cycle that began after the grant saw it ready (`ready_seen`, at `GET
  /ready`). A run stores only its own season's paths in `watcher/past/{year}/answers.json`,
  and the grant stops a run still going after an hour (`PAST_RUN_LIMIT_MS`).
- **A watcher freezes at its stop** (`Watcher.finish`, called by the loop in `__main__`
  after its last drain, before the right is given up), so the nightly pass on a night with
  no watcher compares what the last watcher published; it freezes nothing when it lost the
  right or an install is half done. A watcher that ended uncleanly makes the grant queue a
  resynchronisation, and that next watcher freezes at its own stop. **The freeze before a
  night's pass is asked, then read back**: `POST /freeze {"night"}` answers at once
  (`Watcher.ask_freeze`), the cycle's thread freezes after its cycle in progress
  (`Watcher.freeze_for`), and `GET /freeze` answers the ask's state, which the grant reads at
  its next alarms (`frozenFor` in `watcher-starter/src/grant.ts`). Never hold a request open for
  work the cycle's thread does: it takes calls only after a cycle and its pause, up to 30.9 s
  over the whole 2026 season against the grant's 10 s call bound (`make freeze-measure`; the
  freeze itself 0.92 s, 7.76 MB). The freeze drains the writers before it computes the digests,
  prints `WATCHER freeze: …` with its parts, and is refused while an install's writes are not
  done (`POST /freeze` answers 409).
- **`Rows.load` forgets only its own season's held records** (`state_objects.release_r2` on
  each of the season's record keys): the copies held of another season's are the ETags its
  next record write is made over, and forgetting every season's would make that write one
  for an absent record, refused as another writer's (`watcher-lease-lost`).
  `test_watcher_past_run.py::test_records_read_again_with_two_live_seasons_are_written_over_their_own_versions`.
- **The past seasons' team years are held compactly** (`past.PastTeamYear`): only the
  columns the team files, the EPA seed and `post_process` read, read straight from the
  copy at the rebuild and the nightly pass. Every past season as `TeamYear` objects held
  2,346 MB (52,351 team years, production's 2002 to 2025); as `PastTeamYear`, 55 MB. Do
  not hand the watcher's state any reader that makes every season into objects
  (`read_tables("team", …)`, `get_team_years`); `test_watcher_volume.py` "render does not
  read past seasons" fails on one, and `test_watcher_publish.py` "held past seasons render
  identical bytes" holds the two forms' files equal.
- **The rebuild asks every path the ingest reads** (each event's four paths, the districts),
  so a cycle's ingest asks TBA nothing; the nightly pass re-asks them with TBA's team list
  and hands changes over.
- **Uploads run in a process of their own** (`src/watcher/uploads.py`, `python -m
  src.watcher.uploads`, started and stopped with the watcher): the files writer hands it each
  batch's puts and waits for the answer, so the write order and coalescing stay the writer's;
  it makes `WATCHER_UPLOAD_WORKERS` puts at a time (its R2 client keeps as many connections,
  `site_store.POOL_CONNECTIONS`) and starts none after the moment the right allows, which the
  watcher tells it at every change of the right. Its end is `UploadsDied` at the next
  collect: the run fails and the watcher exits. Tests of the cycle use `Uploads(...,
  separate=False)` (the same `run_batch` in the writer's thread, the fake bucket in memory);
  `test_watcher_publish.py::test_uploads_in_own_process` runs the real process over a
  folder bucket (`--folder`).
- **A score's own batches go first**: a writer puts an own batch ahead of waiting
  season-wide ones, and a season-wide row publish gives way at its next batch boundary
  (`send.send_plan(give_way=…)`, committed; the rest waits again behind the own rows). The
  watcher's row batches are `WATCHER_ROW_BATCH_ROWS` (at most the row store's 1,000) and
  `WATCHER_ROW_PAUSE_S`.
- **No row waits behind the render** (`src/watcher/handover.py`, `order`): the changed rows
  are found once (`Rows.plan`), then built and handed over one priority group at a time
  (`Rows.build`): the score's own rows, the playing rows (teams that have played, every
  match, event and the year), the start-only rows (teams with no match yet, most of week
  1's rows); each group its own publish and commit, all before the files are rendered, then
  each season's own files (`watcher.own_keys`: the season figures file among them, since the
  score's event page draws from it beside the event file) and its other files. The
  rows writer coalesces in place (`writers.Queue`): a newer value takes a waiting one's
  place. `watcher_measure/week1_sim.py` simulates the recorded first Saturday with the same
  order and queue (`tests/test_watcher_week1_sim.py` holds its figures).
- **A file is built only when an input it is built from moved** (`files.Changes`): which
  objects moved is read from the row plan's input digests (`RowPlan.digests`, taken once a
  cycle), and each file kind is decided from its own inputs before it is built, never by
  building it and comparing bytes; only a moved object is looked at again, where a file
  reads part of it (`SEASON_WIDE_FIELDS=left_out`). The digests are in the tables' row
  order, not the objects', so the objects' order is read from the objects. Do not gate a file
  with `nan_safe_eq` over a whole table: as soon as one object differs or any field is `NaN`,
  it walks every object of the table through `_canonical` (a median 34 CPU s a cycle on the recorded
  Saturday's busy stretch before this, against 3.6 s after, the same bytes written).
  `tests/test_watcher_render_gates.py` plants a change in each input of each kind and holds
  the gated render to the whole render's differences; `test_watcher_volume.py` holds the
  files built to the files written plus the five that follow the clock and three spare.
  A full collection lands in whichever step allocates when it falls due; measure a render
  with the collector's share apart.
  The All time pair continues a fold of the past seasons made once a process
  (`records_teams.AllTimeFold`).
- **What the watcher holds for its life is frozen out of the garbage collector at the end of
  its rebuild** (`send.hold_frozen`: one collection, then `gc.freeze`): the past seasons,
  TBA's answers, the records, about 2 GB. A full collection walks every object it tracks, so
  unfrozen one fell due in whichever step allocated and held it for 10.9 CPU s (week 1) and
  5.9 CPU s (the busy Saturday) locally; frozen, a cycle's collections walk only what was
  made since (about 190,000 objects against 900,000), and the longest pause over the same
  cycles was 0.34 and 0.84 CPU s (Wed 2026-12-23). An object frozen and later let go is freed
  by its count; one in a reference cycle stays frozen, so only what lives as long as the
  process belongs in the freeze, never a cycle's objects. The row store step's own freeze
  (`send._collector_frozen`) leaves this one in place. `tests/test_watcher_collector.py`
  holds the mechanism; the fakes and the harness pass `hold_frozen=` a function that does
  nothing, since a freeze lasts the suite's process.
- **A `/stop` takes effect after the cycle in progress**, which still hands over what it
  computed, and a cycle that began without the right takes it before its hand-over if it came
  free meanwhile (`Watcher.cycle`): a deploy's hand-over leaves no cycle without a writer
  (`tests/test_watcher_deploy_gap.py`).
- **The nightly pass over a recorded match day** (`TBA_URL` not TBA's own,
  `nightly.recorded_match_day`) leaves out the icons and the past season's recheck, whose paths
  no match day's recording holds; every other path it asks still fails when the recording lacks
  it (`tests/test_watcher_nightly_recorded.py`). A past-season run there leaves out its icons
  the same way (`past_run.run`); its season's paths come from the stand-in's past recordings
  (`STAND_IN_PAST_RECORDINGS`, made by `make matchday-record-past SEASON=2025` from production's
  TBA cache archive).
- `seen` and `written` are written a part per cycle (`src/watcher/journal.py`);
  `matchday/watcher_lines.py` joins the parts.

## The calendar clock and the rehearsal's settings (`src/clock.py`)

The pipeline reads the wall clock for two purposes
([the match-day rehearsal's design](../docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md),
"Which readings follow it"). A **calendar reading** asks what moment of the season it is
(events in play, started, ended or settled, upcoming matches, the trailing window, a
location table's date, stamps written into files, the daily jobs' minutes) and goes
through `clock.now()` (UTC, aware), `clock.now_ms()` or `clock.naive()` (UTC without its
zone, for the sites that read `datetime.now()`). A **duration** asks how long something
took or has waited (budgets, bounds, time-outs, graces, the failure record's clock
`failures.now`, Sentry's caps, the TBA cache's tier ages) and stays on the wall clock.
`tests/test_clock_guard.py` finds every wall-clock read in `backend/src` by syntax tree,
and every call of a wall-time function (`failures.now`, `site_store._wall_ms`,
`clock.wall_now`): each must go through `src/clock.py` or be on its list of durations with
the reason. A new reading of the time is classified there; a reading through a wall-time
function is classified at its use (the settled check in `src/data/tba.py` is a calendar
reading). Tests move time by setting `clock._wall_s` (the wall clock in seconds), never by
replacing a module's `datetime`.

Three settings serve the match-day rehearsal, each unset in production, where each is
the value it replaces (`tests/test_settings.py` "no rehearsal setting is production as
before"):

- `CLOCK_PLAN` (tunable, empty by default): the plan mapping the wall clock to the
  rehearsal clock (`clock.parse_plan`); empty, the calendar clock is the wall clock.
- `CURRENT_SEASON`: `constants.CURR_YEAR` is `settings.current_season(<code's season>)`,
  four digits from 2002 to the code's season. Season prep still edits the line
  `CURR_YEAR = <season>` in `src/constants.py`, which the rig and the location script
  read as text; the line below it applies the setting.
- `TBA_URL` (tunable, TBA's address by default): `tba/main.read_prefix`, which every TBA
  read starts with; an http or https address ending `/api/v3/`.

A value that is set and malformed raises `BadSetting` naming the setting where it is read
(the import of `src.constants` or `src.tba.main`, the first calendar reading), and
`python3 -m src.settings --check server|job` refuses it before the server starts, one
line naming each. Nothing in `backend/src` imports the rehearsal's own code
(`backend/matchday`).

**The rehearsal's isolation guards.** The rehearsal's R2 key is the account's (the owner's
decision of Tue 2026-12-22: no new key) and reaches every R2 bucket, production's included,
so isolation from production's R2 buckets rests on two guards in `src/settings.py`, not on
the credential. A process given any of the three settings above is a rehearsal process. The
settings guard (`rehearsal_problems`, applied by `--check` and by
`refuse_outside_the_rehearsal()` at the import of `src.constants`): in production mode each
of `GCS_BUCKET`, `R2_BUCKET`, `R2_PRIVATE_BUCKET`, `ROW_STORE_URL` and `SENTRY_DSN` (by its
project) that is set must be the rehearsal's own, as `backend/matchday/matchday.env` names
it (read as data). The R2 guard (`rehearsal_r2_bucket`): `site_store.R2Mirror`, the one place
any process makes an R2 client, refuses every bucket but the rehearsal's two before the
client is made, and its `bucket` cannot be changed after. Its client (`_client`, private)
carries a botocore `before-parameter-build.s3` handler holding the bucket the guard passed:
any request naming another `Bucket`, or another bucket in a `CopySource`, raises
`site_store.ForeignBucket` before it is built, in production and in the rehearsal alike. A
new way to open R2 must go
through `R2Mirror`: `tests/test_r2_openers.py` fails on any other boto3 or botocore import,
any other R2 address and any `R2Mirror(...)` not on its list. With no rehearsal setting
neither guard reads anything (`tests/test_rehearsal_guards.py`, "production is unchanged").

## GCS / Deployment

- Production is a single Cloud Run container serving all three routers. Deploys go through `make ship` — see [DEPLOY.md](../docs/superpowers/rig/deploy/DEPLOY.md); never hand-roll `gcloud`.
- The pipeline's store is the Google bucket named by the setting `GCS_BUCKET` (`statbotics-staging-site` in production, `site_dev_v1` locally). Pages never read it: they read the prepared files in R2 (see the tenet above).
- Settings are read through `src/settings.py`: `PROD` is exactly `True` (production, where a missing required setting raises naming it) or `False` (local, with local defaults).

## Event data: playoffs, alliances, Win Event (community round 1)

- **One owner for playoff rules: `src/data/playoffs.py`.** It runs every cycle at
  the end of the EPA replay (`src/data/epa/calc.py`, which hands it the model as a
  predictor) and sets each match's `display_name`, `playoff_round`, `bracket` and
  alliance chips (`red_alliance`/`blue_alliance`), each team event's
  `elim_alliance`/`is_captain`, and the event's `win_event` and
  `round_1_predictions`. `_read_event` adds the event file's `alliances`,
  `playoff_groups` and `round_1_predictions` from it. The public API's
  `match_name` and `status_str` keep today's values (owner choice 13); the site
  reads `display_name` and `display_status_str`.
- **The alliance list is stored on the event** (`Event.alliances`, TBA's order,
  number = list position) and carried across cycles that do not re-read it.
  `read_tba.get_event_alliances` answers `True` for "keep what you have" (a 304, a
  404 or an answer that cannot be read), else the list or `None`; when TBA does
  not answer readably it raises, and the caller keeps the stored list. TBA's partial list during
  selection has only `picks`; 2026isios kept no `name` even after the event.
- **Partial cycles read an active event's rankings and alliances before the
  matches shortcut**, and apply them even when matches are unchanged. Skipping on
  matches alone left alliances unread until the playoff schedule arrived and ranks
  one cycle behind TBA. The gate also probes alliances at events with no
  qualification matches (division-alliance events stay Upcoming until their first
  playoff match).
- **`TeamEvent.epa_pre_elim` is the last played qualification match's post EPA**
  (it was that match's pre EPA, one match early).
- **Tests replay TBA**: `tests/fake_tba.py` serves recorded answers from
  `tests/data/tba/` by path (README there gives the fetch dates); the conftest
  fails any test that reaches TBA. To record more, fetch with the
  `TBA_AUTH_KEY` environment variable in the `X-TBA-Auth-Key` header and note
  the date in that README.
- **Event-data health checks** (`src/data/invariants_event.py`, registered by
  `src/data/invariants.py`):
  `live_event_past_end_not_completed`, `played_team_without_record`,
  `playoff_team_without_alliance`, `epa_pre_elim_mismatch`, and the checks
  of what TBA names: `unknown_district`, `event_without_valid_dates` (a start
  or end that is not a calendar date, or an end before the start) and
  `invalid_time_zone` (a zone that is set and is not an IANA zone; an event
  with no zone uses the UTC date by design). A failing check logs
  `HEALTH FAIL invariant …` and records `health-check-failed` with the season
  in its cycle's run; a check that raises fails the run. A check may also
  note events (`InvariantResult.noted`): `HEALTH NOTE invariant …` and the
  note `health-check-noted` per event, never counted. A past season's failure a
  person accepted is listed in `src/data/known_health_failures.json` (owner, Mon
  2026-12-21; the list holds every failure of the seasons 2002 to 2025, checked whole on
  Mon 2026-12-28, each with its reason: alliances TBA's list lacks, and the third robots of
  2002's and 2004's championship finals, which have no record because seasons through 2004
  count two robots an alliance): when a season
  that is not live fails a check with exactly the listed keys, it logs `HEALTH
  KNOWN invariant …` and notes `health-check-noted` per listed event in place of
  the failure; any other key set fails as before. `make
  health-check-live` (`scripts/check_health.py`) runs every check read-only
  over the live seasons' snapshots in production.
- **Settled events** (owner decision Tue 2026-12-15, requirements F14). Once an
  event is settled (`freshness.is_settled`: its unsettled window has ended), an
  Ongoing event is Completed, whatever its playoffs; an event that played no
  match keeps its status. `settle_events` in `src/data/tba.py` applies it at
  the end of every `process_year` ingest, to the event and its team events, so
  a partial cycle that passes an event over completes it too. Off-season
  events need it: TBA may never get their playoffs (2026catstd and six others
  had none; 2026kylou, 2026rsr and 2026wvrox have matches never filled in).
  The checks follow it: `live_event_past_end_not_completed` fails for any
  event still Ongoing once settled, and for an in-season one a day after its
  end; `playoff_team_without_alliance` notes, not fails, a settled off-season
  event whose playoff team no alliance can be found for.
- **A robot TBA's alliance list does not name** that played a playoff match in
  another's place (no `backup` at 2026isios and 2026sunshow) is on the alliance
  of the side it played on (`apply_to_team_events`); a placeholder robot
  (9970-9999) is on none.
- **The season's order** (owner, Tue 2026-12-15; `src/data/match_order.py`,
  tests in `tests/test_match_order.py`) is computed where it is needed and
  never stored. `Match.time` stays TBA's scheduled time (or the reader's
  stand-in where TBA has none) and is what the API and the files publish.
  Within an event the schedule decides what it knows: qualification matches
  by number, rounds in turn, a set's matches by number, and in the
  8-alliance double elimination bracket the sets in set order; TBA's times
  decide the rest (a round's sets in other formats: best of three, 2026azrl's
  two-match series, 2026miwyo's 4-alliance bracket that played sf4 before
  sf3). The matches whose times form the longest run that agrees with that
  order, inside the event's frame (its dates widened by three days, inside its
  season), keep them; every other match is placed just after the kept match
  before it, so one wrong time moves only itself and no match leaves its
  frame. TBA's `time` goes wrong in blocks (2025alhu's qm59-81, 2024micmp2's
  playoffs a day early, 2019isde3's qualifications 12 hours late, 2006nh's
  playoffs in 1900, which production rated before every 2006 match); the
  match number does not. `actual_time` is not used; a replayed match is rated
  in its slot. The ingest (`read_tba.get_event_matches`) is production's:
  nothing writes a placed time into `Match.time` or publishes one
  (`tests/test_match_time_unchanged.py`). By the owner's rule a question of
  sequence uses the order and a question of clock time uses `Match.time`.
  Sequence readers use the order (`season_order`, `in_event_order`,
  `placement`; `in_event_order` takes the event as a required argument, so
  its frame and bracket rule are the season order's, and a test checks it
  against the season's order after a full and a partial cycle): the EPA replay, `agg.py` (pre-playoff EPA, a team year's
  `team_matches`), `playoffs.py` (latest robots fielded, a substitute's
  alliance), the checks, and the Records boards (`records_teams.
  season_team_records`: a team's runs of wins and a run's `start`, so a
  mistyped time neither breaks nor makes a streak; `records.match_boards`:
  "ties go to the earlier match", the order computed over the season's
  completed matches so the files and the server's filtered answer agree).
  Clock readers use `Match.time`: the public API and its sort (`/v3/matches`,
  `/v3/team_matches`), the page builders and the frontend's sorts (a team's
  match list, `site/team.py`; an event's match list), upcoming matches and
  "being played" (the Upcoming files, the filtered Upcoming answer),
  `defer_missing_breakdown`. The health check `match_order` fails for a
  match outside its frame, an event out of its schedule, or a team's
  matches at an event rated after its matches at an event that comes after
  it (`_comes_before`: one ends before the other starts, or in-season
  divisions before their one-day finals); it notes each event whose times
  were not all kept (`health-check-noted`, subject the event), with a
  `MATCH ORDER <event> times_not_kept=<n>` log line.

## Gotchas met while shipping community round 1 (Fri 2026-12-11)

- **Agent containers set `NODE_ENV=development`.** A bare `next build` there fails every
  page with "invariant expected app router to be mounted". `yarn export` sets production
  itself; use it.
- **A slow test run in an agent container is usually CPU throttling**, not the tests:
  compare CPU time, and read `nr_throttled` in `/sys/fs/cgroup/cpu.stat`.
- **After a deploy that changes the data model, the server rebuilds the trailing season in
  full on its next tick** (the old snapshot is refused). Wait for it before starting
  reprocess jobs.
- **Never `pkill -f <pattern>` from a shell command that contains the pattern**: it kills
  the shell running it.

