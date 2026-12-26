# Season-wide figures in one file per season: plan

The build of [the design](../specs/2026-12-23-season-file-design.md); its
[details](../specs/2026-12-23-season-file-design-details.md) hold the shapes, seams, entry
paths and figures. Terms are the design's. The build takes the recommended option of each
owner's choice: draw once with both files, the normalised-EPA computation copied and
guarded, the bound on values joined from two publishes accepted. [Unit 8](#unit-8-the-watcher-in-week-1)
carries three watcher changes from the week-1 investigation of Wed 2026-12-23 on its own
branch and pull request.

Every unit's brief carries the repository's brief line and every review its review lens
([CLAUDE.md](../../../CLAUDE.md#fallbacks)). A unit edits only its own files' entries in
`allowed_fallbacks.json` and reports its counts; the coordinator sets `PINNED` at each merge.

**Terms added here.** **Own rows**: the rows of a score's own match, event and teams.
**Playing rows**: the other changed rows of teams that have played this season, with every
match, event and the year. **Start-only rows**: the changed team-year and team-event rows of
teams with no match yet this season. A **priority group** is one of these three, sent and
committed on its own. **In-place coalescing**: a newer value replaces a waiting one in the
rows writer's queue at the waiting one's place. **The week-1 simulation**: the
discrete-event model of the cycle loop and the rows writer over the 1,151 scores of the
recorded first Saturday (Sat 2026-03-07), driven by the watcher's own order and queue rules.
**The page-load measurement**: the design's contained run of the page-load harness over the
page suite's fakes.

## How the units are cut

Two units are separate when each can be finished without the other's result; each is
finished when its own tests pass against fakes. No two units of the season-file build edit
one file, and its make targets are added in [the joining step](#the-joining-step). Unit 8,
on its own branch, also edits its own lines of `backend/CLAUDE.md` and the deploy
`Makefile`; whichever of the two branches merges later rebases. Only the page suite's test
export and the page-load runs cannot run twice at once in one checkout, and the runs need an
otherwise idle processor, or the cells' spread grows.

**The shared contract**, settled and merged by Unit 1 first, changed only through it, is
[its own section](#the-shared-contract) below.

**What runs when**: Unit 1 first; then Units 2 to 6 in parallel; Unit 7 once Unit 2 has
merged; Unit 8 beside all of them from the start; Unit 9 last, after the joining step and
Unit 8's merge.

## The shared contract

Settled and merged by Unit 1 first; changed only through it. Every other unit builds against
what is named here.

- **The two files' shapes**, as JSON Schema, in `backend/tests/data/season_file_shapes.json`
  (`$defs` `season_figures_file`, `norm_epa_table`, `year`, `team_figures_part`,
  `team_figures_row`), checked by `backend/tests/test_season_figures.py` against the
  builders and by `frontend/tests/seasonShapes.test.mjs` against the types and the page
  suite's fixtures, each with the same small subset of JSON Schema (the file's
  `description` names it).
  - `season_figures/{year}`: `{"year": Year.to_dict(), "norm_epa": {"epa": [101], "norm":
    [101]} | null}`. `epa` holds the 101 quantiles of the season teams' EPAs, ascending, equal
    points possible; `norm` the normalised EPA at each. `null` for a season with no season
    team. A team event's normalised EPA is the interpolation at its `epa.total_points`, then
    `Math.trunc(v + 0.5)` (the pipeline's `r()`). No `unsettled` windows.
  - `team_figures/{year}.part={start}`: `{"year", "start", "teams": {"<team>": row}}`, every
    team year of the season whose team's part start (`team_parts.team_part_start`) is
    `start`, keyed by the team number as text, in ascending team order; a row is exactly
    the team's entry in `team/{n}`'s `team_years` (15 keys, all present, `null` where
    absent). All 11 parts exist for every live season, `"teams": {}` when the range holds no
    team. No `unsettled` windows.
- **The builders** (backend): `src/models/epa/unitless.py` `norm_epa_table(year_epas)`,
  `norm_epa_from_table(table, epa)` and the type `NormEpaTable`;
  `get_epa_to_norm_epa_func` interpolates from the table. `src/data/epa/agg.py`
  `norm_epa_table_of(objs)` (the season population's `ty.epa`, the table every stored
  `norm_epa` is computed from) and `season_population(objs)`. `src/site/season_figures.py`
  `season_figures(objs)`, `team_figures_parts(year, team_years)` (all 11 parts, by logical
  path), `team_figures_part(year, start, rows)`, `team_year_row(ty)` (which `_read_team`
  takes its rows from), `season_figures_path(year)`, `team_figures_path(year, start)`.
- **The grammar**: `^(?:events|team_years|noteworthy_matches|season_figures|team_figures)/(\d{4})(?!\d)`
  in `backend/src/google/year_path.py` and `frontend/src/api/yearFromPath.ts`; the vectors
  in `backend/tests/data/year_from_path_vectors.json` gain `season_figures/2026`,
  `season_figures/2002`, `team_figures/2027.part=4000`, `team_figures/2026.part=0`, and
  `season_figures/20260` and `team_figures/all` (no year).
- **The normalised-EPA vectors**, `backend/tests/data/norm_epa_vectors.json`, written by
  `backend/scripts/make_norm_epa_vectors.py` (run by hand over the whole recording): `{"cases":
  [{"name", "kind", "table", "values"}]}`. `kind` `season`: the table and every team event's
  `[epa, norm]` as stored, after 2026miche_qm25 and at the end of Sat 2026-03-21 (11,946 and
  11,945 values). `edges`: a table with equal points and `[epa, value, note]`, notes `below`,
  `above`, `on_point`, `equal_points`, `near_half`. `fixture` (with `event`): the tables the
  page suite's fixture seasons use and `[epa, value, "event:team"]` for each fixture team
  event. For every case and value, `value` is the table applied, then rounded; Unit 4's
  `seasonFigures.test.mjs` checks `normEpa` over every value of every case.
- **The declared list** (`backend/tests/data/prepared_files.json`): `season_figures/{year}`
  resolved `live` for current and trailing (named by the index, with a live copy at all
  times) and `hist` for past, pages `event` and `match`; `team_figures/{year}.part={start}`
  resolved `manifest` for current and trailing, pages `team` and `compare`.
- **The setting** `SEASON_WIDE_FIELDS`, `embedded` (default) or `left_out`, read by every
  writer at call time as the module attribute `src.settings.SEASON_WIDE_FIELDS` (a test sets
  it with `monkeypatch.setattr`); Unit 2 adds it and its guard. Under `left_out` exactly the
  old fields leave a live season's files, the keys absent, never `null`: from `event/{key}`
  the key `year` and each team event's `epa.norm`; from `team/{n}` the key `team.norm_epa`,
  and of the current season's row (`CURR_YEAR`) all but `year`, `team` and `ca_half`; the
  trailing season's row stays whole, and past seasons' files keep every field. One
  definition: `season_figures.event_file_left_out(data)` and
  `team_file_left_out(data, current_year)`, which `_read_event` and `_read_team` apply under
  `left_out`, and the shapes file's `left_out` section, which the page suite's fixtures apply;
  a test holds the two equal.
- **The session fixture of the recorded slice**, `backend/tests/season_file_fixture.py`
  (built by Unit 1; a unit that needs more of the run asks through Unit 1): fixtures
  `slice_embedded`, `slice_left_out` and `slice_run(value)`, each a `SliceRun` (`value`,
  `cycles`, `failures`) made once a session on first use. The run is the slice equality's:
  corrections on, from 3 h after the day window's start, a rebuild, then 4 cycles 600 s
  apart, the tick's whole-season publish of the same answers after each. A `Cycle` holds
  `at`, `scores_seen`, `watcher_rows`, `watcher_files`, `tick_rows`, `tick_files` (digests
  as `matchday.reference.prepared` gives them), `watcher_bodies` (every file the watcher's
  index names, inflated), `rows_upserted`, `files_written`, `class_a` and `season()` (a fresh
  copy of the watcher's season objects and teams). Under `left_out` the run fails, naming
  the attribute, until `src.settings.SEASON_WIDE_FIELDS` exists. Measured under heavy load:
  28 s a run.
- **The page suite's fixtures** (`frontend/tests/pages/makeFixtures.mjs`): every state under
  both values, `A` (and each other state) for `embedded` and `A.left_out` for `left_out`
  (`stateName(name, value)`, `SEASON_WIDE_VALUES`). Every season has `season_figures/{year}`
  (2027 and 2026 versioned with a live copy, 2024 under `hist/`; in `closed`, 2026 under
  `hist/` too) holding its event files' `year` and its table from the vectors' `fixture`
  cases; each live season has its 11 team figures parts (in `closed`, 2027's only), holding
  team 254's row. Every fixture team event's `epa.norm` is its vector's value under both
  values, so what a page joins equals the old fields. Under `left_out` the live seasons'
  event files and `team/{n}` lose the old fields as above. The builders' own output is
  recorded beside the other recordings: `season-figures-2026.bin`,
  `team-figures-2026-part-0.bin`.
- **The fake data address's per-key wait**: `startFakeData(states, { waitMs: {key: ms} })`
  and `data.waitMs(key, ms)` (0 removes it), the key as the log names it
  (`live/season_figures/2027.bin`); every later answer for the key waits that long;
  `reset()` clears the waits set by `waitMs`, not those given at the start.
- **The types** (`frontend/src/types/seasonFigures.ts`): `NormEpaTable`,
  `SeasonFiguresFile`, `TeamFiguresRow`, `TeamFiguresPart`, `SeasonWideFields`,
  `CurrentRowLeftOut`.

## The units, riskiest first

### Unit 4: the event and match pages

- **Risky because** it is the most intricate code, in the store every page reads through: a
  wrong window shows another visit's values or a false status line, a missed co-read leaves
  a stored season figures file older than a stored event file, and the head script is at its
  bound (1,200 of 1,200 bytes as built: the next byte fails `earlyReads.test.mjs`).
- **Builds** `joinSeasonFigures` and `normEpa` in the new import-free `seasonFigures.ts`; in
  `readEventFile` the season figures file at its live copy, through the index beside the
  versioned or epoch file, and in the probe both, the first 200 taken; `{kind: "given"}`
  windows (held event file, else the page's data, else fresh); co-reading in every network
  read and background check of an event file, intent reads and the team page's event reads
  included; `rehint`; the head script's branch with the details' three savings; one draw
  once both files are in hand; a missing file is the status line naming it.
- **Owns** `frontend/src/api/core/seasonFigures.ts` (new), `core/pageReads.ts`,
  `core/store.ts`, `core/paths.ts`, `earlyReads.ts`, `intentReads.ts`, `event.tsx`,
  `match.tsx`; tests `seasonFigures.test.mjs` (new), `earlyReads.test.mjs`,
  `intentReads.test.mjs`, `store.test.mjs`, `guards.test.mjs`, `pages/seasonFigures.test.mjs` (new).
- **Tests first**: `normEpa` over every vector; each event and match row of the details'
  entry table, its requests by stage against the earlier build's (expected stages written
  from the details before the code); the open case held 150 ms draws once, after it; the
  status line for a missing file; the head script's routes and bound; no source reads an old
  field.

### Unit 2: the writers

- **Risky because** the render gate under `left_out` decides which event and team files are
  rendered at all, and an input it misses leaves a file stale with no failure; one set of
  renderers serves the tick, the watcher and the nightly pass; window close must retire both
  files in one index write.
- **Builds** the setting and its guard (`rehearsal_problems` refuses `left_out` in a process
  given none of `CLOCK_PLAN`, `CURRENT_SEASON`, `TBA_URL`; `--check watcher` names it);
  `_read_event` and `_read_team` leaving out the old fields of live seasons under
  `left_out`, `_read_team` taking its current row from Unit 1's `team_year_row`; the season
  figures file in `write_objs`, `render_site_blobs` and the watcher's
  `files.render_current`; the team figures parts in `storage.season_lists`; the live set;
  the gate in `_team_render_set` and the watcher's render; window close; the nightly pass's
  comparison of both families.
- **Owns** `backend/src/settings.py`, `src/site/event.py`, `src/site/team.py`,
  `src/google/storage.py`, `src/google/site_store.py`, `src/data/main.py`,
  `src/watcher/files.py`, `src/watcher/nightly.py`,
  `backend/scripts/make_season_file_base_digests.py` (new); tests `season_file_fixture.py`
  (new), `test_season_file_writers.py` (new), `test_watcher_equivalence.py`,
  `test_watcher_volume.py`, `test_settings.py`, `test_rehearsal_guards.py`,
  `test_rollover_rehearsal.py`, `data/season_file_base_digests.json` (new).
- **Tests first**: the slice equality under both values; under `embedded` every file the
  base writes is byte for byte the base's (digests written once from `cph-staging` at the
  merge base `341cbe3a`); under `left_out` the recorded qualification score writes the
  forced set and nothing else; window close; `left_out` refused outside a rehearsal process.

### Unit 8: the watcher in week 1

Branch `feature/watcher-week1` from `cph-staging`, its own pull request.

- **Risky because** the encoder is production-path code: the tick's rows go through
  `backend/src/row_store/`, one differing byte changes an API answer, and the proof so far
  covers 17,624 week-1 rows of one season.
- **Builds** (1) **hand-over order**: the own rows built and handed to the rows writer at
  once, then the playing and start-only rows handed over before the file render starts,
  with `send.send_plan` committing after each priority group (one commit per priority group and live
  season, so three a cycle with one live season and up to six while the trailing season is
  live too, never one a batch: the API Worker's cache key holds the publish number); the order is one pure
  function, `watcher/handover.py` `order(...)`, used by `_hand_over` and by the simulation.
  (2) **orjson** for the answer body (`orjson.dumps(model.to_dict(), option=OPT_NON_STR_KEYS)`),
  the board rows (for `jsonable_encoder`) and the row hash's sorted columns
  (`OPT_SORT_KEYS`), each behind a check refusing a non-finite number with the `ValueError`
  today's encoder raises (orjson 3.10.18 is already required). (3) **in-place coalescing**
  in the rows writer, the earliest `appeared_ms` kept; the queue rule is one class,
  `writers.Queue`, used by `Writer` and the simulation. The files writer keeps today's rule:
  an index follows its files.
- **Owns** `backend/src/watcher/watcher.py`, `watcher/handover.py` (new), `watcher/rows.py`,
  `watcher/writers.py`, `src/row_store/answer.py`, `boards.py`, `rows.py`, `send.py`,
  `backend/watcher_measure/week1_sim.py` (new); tests `test_watcher_publish.py`,
  `test_watcher_handover.py`, `test_row_store_encoding.py`, `test_watcher_week1_sim.py`,
  `reference_encoders.py` (today's three encoders, kept as the reference),
  `data/week1_scores.json`, `data/week1_step_times.json` (all new); the investigation's
  record under `docs/superpowers/research/2026-12-23-week1/`; the target `row-encoding-check`.

Each change's test, and the figure the simulation must show (slow host: computing 5.0 s,
finding changed rows 5.4 s, building 0.58 ms a row, 0.24 ms with orjson, rendering 37 s,
sending 800 rows a second; worst case to the API, its 30 s cache included). The figures are
the model's deterministic output, not a time bound.

| Change | Contained test | Simulated worst case |
|---|---|---|
| 1 | own batch handed over before other rows are built, the rest before the render, one commit per priority group (`test_watcher_handover.py`, `watcher_fakes`, moved clock) | own rows at most 160 s, other rows at most 192 s (207 and 229 s as built) |
| 2 | columns, body and hash of every row the tick builds at every cycle of the recorded slice (its week-1 event 2026txbel included) and of every fixture row, byte for byte against the reference; a number that is not finite planted in every JSON and float column of every table gives the reference's row (`null` in the answer) or its refusal (a float column) (`test_row_store_encoding.py`) | with 1: own rows about 155 s, playing rows about 166 s, start-only rows at most 180 s |
| 3 | a replaced row keeps its place; every row written within one drain (`test_watcher_publish.py`) | at 800 rows a second as with 2; at 400, no row waits past one drain |

Whole seasons, outside the suite because they need the recording: `make row-encoding-check
DAY=2026-03-21` compares both encoders over every row of 2026 at the recorded Saturday's
start, after the week-1 score and at its end, and of every past season from the local copy
of production's stored tables, printing `rows-equal <season> <table> <n> of <n>`.

### Unit 3: the fill and the ship's check

- **Risky because** the fill writes into `hist/`, where nothing is rewritten; a season the
  table does not reproduce must be named and left unwritten.
- **Builds** `python -m src.site.season_figures_fill [--year] [--check-only]` (source
  `job-season-figures-fill`): the seasons of `records_publish.seasons()`, plus 2026 when
  run after Mon 2026-12-28 00:00 PT; per season the check, then
  `hist/{epoch}/season_figures/{year}` where absent, no index write; then, in a run over
  every season with every live season's files named by the index, the marker
  `state/season_figures_filled` in the site bucket; its deploy function; the ship's check as
  the details give it, the declared list's `until_marker` holding past seasons' files
  unrequired until the marker and a live season's until the index names it; `check_prepared.py
  --only` and the ship's step `pages-precondition` before anything changes.
- **Owns** `backend/src/site/season_figures_fill.py` (new), the fill's function in
  `docs/superpowers/rig/deploy/deploy.sh`, `check_prepared.py`; tests
  `test_season_figures_fill.py` (new), `test_check_prepared.py`.
- **Tests first**: on a two-season fake bucket a passing season is written once and a
  second run writes nothing; a failing one is named, unwritten, and the job fails; the
  ship's check fails on a missing file, a missing part and a sampled value that differs.

### Unit 5: the team figures readers

- **Risky because** one part serves every team of its range, so its freshness and the
  missing-row rule decide whether a healthy site shows the status line.
- **Builds** the current-season team page's read of its part after its content is drawn,
  under its season part's windows; the Summary view's and Compare chart's current row from
  the part, read `SETTLED`; a missing row reads the part once more (`readNow`), then the
  status line. It uses the store's calls as they are; a store change goes to Unit 4 first.
- **Owns** `frontend/src/api/core/teamYear.ts`, `team.tsx`,
  `src/pagesContent/team/summaryTabs.tsx`, `src/pagesContent/compare/multiYear.tsx`; tests
  `fetchers.test.mjs`, `pages/teamFigures.test.mjs` (new).
- **Tests first**: the team rows of the entry table (any load; the click to the Summary view
  makes no request; Compare cold and warm); a missing part or row is the status line
  naming it.

### Unit 6: the page-load measurement

- **Risky because** it proves "no page slower" before ship 2 yet sees only stages and held
  draws, not the edge.
- **Builds** one target-address setting for the harness (its addresses are written in at
  four places); scenarios for every entry path, the moves `team-summary`, `team-ev`,
  `teams-compare` and `compare` among them; a runner that builds the earlier build's test
  export once per commit into a kept folder and runs both builds, `broadband` and `phone`,
  7 runs a cell; the compatibility pass (the earlier build over the `embedded` files draws
  every page with the values it draws over today's); a report against the pass rule below.
- **Owns** `docs/superpowers/research/2026-12-11-page-load-performance/harness/run.js`,
  `scenarios.js`, `contained.mjs` (new),
  `docs/superpowers/research/2026-12-23-season-file/page-load.md` (new); test
  `frontend/tests/pages/harnessTarget.test.mjs` (new).

### Unit 1: the shared contract

- **Risky because** everything waits on it, and the table must leave every stored value as
  stored today.
- **Builds** `unitless.norm_epa_table` with `get_epa_to_norm_epa_func` interpolating from
  it and `agg.py` computing from it; `season_figures`, `team_figures_part` and
  `team_year_row` in `backend/src/site/season_figures.py` (new); both grammar copies; the
  vectors and `backend/scripts/make_norm_epa_vectors.py`; the shapes; the declared list
  entries; the TypeScript types; the page suite's recorded fixtures for both families
  (written by the builder) and its fixture seasons under both values.
- **Owns** `backend/src/models/epa/unitless.py`, `src/data/epa/agg.py`,
  `src/site/season_figures.py`, `src/google/year_path.py`,
  `frontend/src/api/yearFromPath.ts`, `frontend/src/types/`, the contract's data files,
  `frontend/tests/pages/makeFixtures.mjs`, `fakeData.mjs`, `fixtures/`; tests
  `test_season_figures.py` (new), `test_declared_list.py`, `yearFromPath.test.mjs`,
  `seasonShapes.test.mjs` (new).
- **Tests first**: the file's `year` equals `_read_event`'s; the table is `agg.py`'s;
  applied as the page applies it, it gives every team event's `norm_epa` at each slice
  cycle; each part row equals `_read_team`'s current row.

### Unit 7: the rehearsal's side

- **Risky because** it is how the rehearsal shows the saving, and a wrong reference passes a
  wrong file.
- **Builds** `SEASON_WIDE_FIELDS=left_out` in `backend/matchday/matchday.env`; the contained
  run's `--season-wide-fields`; the reference and equality: under `embedded` the values from
  the new files equal the same publish's old fields and the watcher's files the tick's;
  under `left_out` the watcher's files equal the tick's `left_out` publish and their values
  the old fields of the tick's `embedded` publish of the same answers; report lines
  `season-figures: <n> publishes equal`, render and upload seconds a cycle, writes a score
  and a cycle; rule 5 reading the season figures live copy through the edge.
- **Owns** `backend/matchday/`; tests `test_matchday_contained_watcher.py`,
  `test_matchday_report.py`.

### Unit 9: documents

- **Risky because** of little: `test_documents.py` holds the named paragraphs.
- **Builds** `backend/CLAUDE.md` ("Publishing to R2": live set, both families, the
  setting), `frontend/CLAUDE.md` ("Data Flow"), [DEPLOY.md](../rig/deploy/DEPLOY.md) (ship
  1's fill, ship 2's preconditions, ship 3's date), [DATA-REFRESH.md](../rig/DATA-REFRESH.md),
  the [watcher design](../specs/2026-12-23-match-day-watcher-design.md) and
  [its details](../specs/2026-12-23-match-day-watcher-design-details.md) (the later
  improvement, the cost table less $110, the lateness chain as measured),
  [the backlog](../backlog.md).

## The joining step

The coordinator, once Units 1 to 7 have merged into the feature branch: the make targets
`test-season-file` (the build's backend, frontend unit and two page suite files, each
one's time), `fill-season-figures [YEAR=] [CHECK_ONLY=1]`, `season-file-volume DAY=` (the
design's four cases on the recording), `page-load-contained`, and `SEASON_WIDE_FIELDS=`
through `matchday-local`; the `PINNED` counts; `pytest --durations=25` and the page suite's
times in the pull request; then [Before the real rehearsal](#before-the-real-rehearsal).

## The ships

| Ship | Contains | Must be true before | Now? |
|---|---|---|---|
| 1, writers | Units 1, 2, 3, 7: both families written, old fields still written; both declared with `until_marker`; the fill's marker; `pages-precondition` | `make test`; the fill's check without writing passes every past season on the local copy of production's stored tables; the contained day under `embedded` prints every publish equal. Its own checks pass: no past season's file is required before the marker, and a live season's once the index names it | yes |
| 2, pages | Units 4, 5; `until_marker` removed from both families' entries in the declared list | between the ships: each live season published by ship 1's code (`make reprocess-curr-year`, and `make reprocess-year YEAR=2026` before window close), `make fill-season-figures CHECK_ONLY=1`, `make fill-season-figures` (which writes the marker once every season's file is there); the page-load measurement and the compatibility pass pass. Ship 2's `pages-precondition` stops it before anything changes while any season's file is missing | yes, after ship 1 and the fill |
| 3, old fields leave | `_read_event`, `_read_team` and the gate as under `left_out`; the setting, guard and `matchday.env` line removed | 7 days from ship 2's `shipped` line with no ship of pages reading old fields; 7 days from the matching ship's `shipped` line | dated: ship 2 shipped Thu 2026-12-24 15:27 PT (release `bbcd0dc214ab`), the matching ship Fri 2026-12-25 20:13 PT (release `6e0356c3cf41`), so not before Fri 2027-01-01 20:14 PT |
| Unit 8 | the three watcher changes | `make test`; `make row-encoding-check` prints every row equal | ships when merged |

Before Mon 2026-12-28 00:00 PT window close writes 2026's season figures file; after it the
fill does. Ship 1 and Unit 8 each move `rows.inputs_version`, so each release rebuilds every
row as a release debt (about 40,000 a live season, inside the 26 h bound), as any release does.

## Verification

`make test` runs every test named here; `make test-season-file` the season-file build's
alone. No test reaches outside the container or is timed by a production interval.

| Guarantee | Test | Command |
|---|---|---|
| No value shown differs, recorded slice | `test_season_figures.py::test_joined_values_equal_old_fields_every_cycle`, `::test_part_rows_equal_team_file_rows` | `make test-season-file` |
| The browser's arithmetic is the pipeline's | `test_season_figures.py::test_vectors_match_pipeline`; `seasonFigures.test.mjs` | `make test-season-file` |
| No value shown differs, whole recorded seasons | contained line `season-figures: <n> publishes equal` under both values; the fill's check | `make matchday-local DAY=2026-03-21 PIPELINE=watcher SEASON_WIDE_FIELDS=embedded`, `=left_out`, the same for `DAY=2026-03-07`; `make fill-season-figures CHECK_ONLY=1` |
| Writes at the design's figures | `test_watcher_volume.py::test_score_writes_forced_set` (slice, `left_out`); `season-file-volume` asserts 45 files and 64 writes, 91 and 117, 337 and 384, 388 and 437 | `make test-season-file`; `make season-file-volume DAY=2026-03-21` |
| The watcher equals the tick under both values | `test_watcher_equivalence.py::test_slice_every_cycle_equals_tick_publish[embedded]`, `[left_out]` | `make test-watcher` |
| Old builds keep working at ship 1 | `test_season_file_writers.py::test_embedded_files_are_base_bytes`; the compatibility pass | `make test-season-file`; `make page-load-contained` |
| New pages read old files | page suite paths over the `embedded` and `left_out` fixture seasons draw equal values; past seasons keep old fields and gain the epoch file | `make test-pages` |
| No page reads an old field from ship 2 | `guards.test.mjs` case | `make test-frontend` |
| No page slower, every entry path | page suite requests by stage per path; the page-load measurement | `make test-pages`; `make page-load-contained` |
| A missing file or row is the status line | the missing cases of both page suite files; `test_check_prepared.py` | `make test-pages`; `make test-deploy` |
| Window close moves both files together | `test_season_file_writers.py::test_window_close_retires_both`; `test_rollover_rehearsal.py` | `make test-season-file` |
| Production cannot run with the fields left out | `test_settings.py::test_left_out_refused_outside_a_rehearsal_process`, `::test_check_server_and_job_refuse_left_out` | `make test-backend` |
| The fill writes only absent names, refuses a failing season | `test_season_figures_fill.py` | `make test-backend` |
| Week 1: order and a commit per group | `test_watcher_handover.py`; `test_watcher_week1_sim.py::test_reorder_figure` | `make test-watcher` |
| Week 1: bytes identical, the tick's included; non-finite as the reference (null in the answer, refused in the hash and boards) | `test_row_store_encoding.py`; `test_row_store_answer.py` unchanged | `make test-backend`; `make row-encoding-check DAY=2026-03-21` |
| Week 1: a replaced row keeps its place | `test_watcher_publish.py::test_newer_value_keeps_place`; `test_watcher_week1_sim.py::test_slow_store_figure` | `make test-watcher` |

**The page-load pass rule.** A cell is a path, load mode and profile. It passes when the new
build's median of 7 runs is at most the earlier build's median plus the larger of the two
builds' interquartile ranges in that cell, and the page suite shows no added stage. The open
case is reported with its held wait (Choice 1's accepted cost), not judged. A failing cell is
run again on an idle processor; if it still fails, ship 2 waits for the cause to be fixed.

**Suite cost.** Measured Wed 2026-12-23 under heavy load (an upper bound): the slice equality
52 s, the slice volume test 12 s, the encoder's fixture test 10 s. `season_file_fixture.py`
makes each slice run once a run, session-scoped, and the equality, volume, joined-values,
part-row and base-bytes tests read it. Added: the `left_out` slice run about 52 s, checks on
shared runs 8 s, the encoder comparison inside the existing run 10 s, the simulation 2 s (no
computation), frontend unit tests 2 s, new page suite paths 25 s; less 12 s the volume test
saves by sharing: about 87 s net, measured again on an idle processor at the joining step.
The suite is already about 810 s, past its target; the one new run is the `left_out`
equality, which no faster test replaces (the two writers agree under the rehearsal's setting).

## Before the real rehearsal

1. **The contained whole day with the old fields left out**, Unit 8 merged: `make
   matchday-local DAY=2026-03-21 PIPELINE=watcher SEASON_WIDE_FIELDS=left_out` prints every
   publish equal and reports render and upload seconds and writes a cycle; the same for the
   week-1 day once its folder is fetched (`make matchday-fetch DAY=2026-03-07`, one read of
   production's stored recordings).
2. **The lateness chain restated** in the watcher design's details from measured step
   times: the forced set's render from step 1, doubled for a slow host as that design does;
   uploads as rounds of 128 at the measured put medians (117 objects one round, 437 four);
   the API's chain from the simulation. To beat: a loaded page 118 s and a page within a
   visit 178 s in weeks 2 to 8, 154 s in week 1; the API 180 s in week 1. A longer link is
   fixed before any real run.
3. **A short real measurement**, minutes in the rehearsal's own resources: `make
   watcher-measure` extended to a few busy cycles and one week-1 cycle under `left_out` with
   Unit 8, objects under `measure/` removed after. It adds the render on Cloudflare's hosts,
   the put times of 117 and 437 objects and the week-1 send rate to the rehearsal's row store
   at 500 and 1,000 rows a batch (800 a second is derived by subtraction), for one image
   build and one container's minutes. The edge, the open case and API reads under load wait
   for the real rehearsal and the live harness after ship 2.

## Risks, riskiest first

1. **The store's freshness and co-reading** (Unit 4): new windows for a file carrying none; a
   slip shows values beyond Choice 3's bound or a false status line.
2. **The week-1 send rate**: the 180 s rests on 800 rows a second, derived, not measured.
3. **orjson beyond the measured rows**: extreme floats, integers past 64 bits, non-string
   keys and subclassed values encode differently; a miss changes API answers.
4. **The render gate under `left_out`**: a missed input leaves a file stale silently.
5. **The head script's last byte**: one more early read passes 1,200 bytes; a larger bound
   is the owner's choice.
6. **Window close against ship 1**: near Mon 2026-12-28 00:00 PT, which of window close and
   the fill writes 2026's file; the ship's check catches a gap.
7. **A past season failing the fill**: a reprocess then moves its epoch and rewrites its
   files (2025: 3,803 team-year files).
8. **Suite time**: about 87 s more on a suite past its target.
9. **Two copies of the arithmetic**: a Python change without new vectors.
