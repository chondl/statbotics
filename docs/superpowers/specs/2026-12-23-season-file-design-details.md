# Season-wide figures in one file per season: details

The backing for [the design](2026-12-23-season-file-design.md), sectioned like it: the file
shapes, the code seams with their paths, the tests, and how each figure was obtained. Terms
are the design's. Paths are relative to the repository's root.

Figures carry one of three marks: **measured** (with the pipeline's own compute and renderers
over the recorded 2026 season, on `cph-staging` at `341cbe3a`, Wed 2026-12-23 10:58 to 11:35
PT: the recorded Saturday Sat 2026-03-21 and one week-1 score Sat 2026-03-07, each season
rendered 1 s before and 1 s after the chosen scores and diffed field by field, nothing
uploaded), **seen** (in code or a document) and **estimated** (computed from measured figures,
the computation given).

## Terms

The design's terms hold. One more, used only here: **the forced set**, the files a score's
own data changes: its event file, the files of its teams' upcoming events, `events/{year}`,
the season list `team_years/{year}`, its top-100 file, the season parts, `home/live`, the
four Upcoming files and the record files. A live season is decided by
`backend/src/data/trailing.py`.

## The design

### What causes the rewriting today (measured)

One qualification score (2026mibkn_qm32, Sat 2026-03-21 13:29 PT) changes 2,200 prepared
files. Besides the forced set, 1,831 other teams' `team/{n}` change through ranks and
percentiles (total 1,757, country 1,353, state and district 233, `norm_epa` 139), and all
342 other event files change through `year` (its `percentiles` and `metrics` move with every
scored match), 258 of them also through `team_events[].epa.norm`. Pages read `year.year`,
`year.score_sd` (the simulation worker) and `year.percentiles` (cell colours on the event,
match, Teams and Events pages); no page reads `year.metrics` (seen: `git log -G` over
`frontend/` since Nov 1). Cutting `year` to what pages read does not help: the percentiles
move with every score too.

`unitless_epa` changes only with a team's own EPA, except in week 1, when the season's score
average moves every team's. It leaves `team/{n}` with the rest of the current row so that a
week-1 score does not rewrite every team file.

### The season figures file

```json
{"year": { "...": "Year.to_dict(), exactly as _read_event embeds it" },
 "norm_epa": {"epa": [101 numbers], "norm": [101 numbers]}}
```

- `year` is `Year.to_dict()` (`backend/src/db/models/year.py`), so the event page's `year` is
  the object it reads today, byte for byte: 813 B compressed (measured).
- `norm_epa` is the 101-point table of `get_epa_to_norm_epa_func`
  (`backend/src/models/epa/unitless.py`): `quantiles` and `quantile_norm_epas`, 1.3 KB
  compressed (measured). It is `null` when the season has no season team, as `agg.py` then
  sets every normalised EPA to `None`. `unitless.py` gains `norm_epa_table(year_epas)`,
  returning the two lists, and `get_epa_to_norm_epa_func` builds its interpolation from that
  table, so `agg.py` computes every stored value from the very table the file carries.
- **The page's computation**, from the event file's `team_events[].epa.total_points` (the
  pipeline's `te.epa`, printed unrounded, seen in `team_event.py` `to_dict`): `i` =
  `bisect_left(epa, x)`; `i == 0` gives `norm[0]`, `i == 101` gives `norm[100]`, else
  `y0 + (y1 - y0) * (x - x0) / (x1 - x0)`; then `Math.trunc(v + 0.5)`, the pipeline's `r()`
  (`int(x + 0.5)`). The same IEEE-754 operations in the same order give the same double;
  `orjson` writes the shortest form that reads back to the same double. Measured: rebuilt
  from `team_years/2026` and applied this way, it reproduces 11,951 of 11,951 team-event
  values (and 3,758 of 3,758 team-year values, which the design copies rather than computes).
- Built by `src/site/season_figures.py` (`season_figures_file(objs)`), published by
  `publish_season_figures(year, objs)` in `src/data/main.py` beside `publish_records`, at every
  current-season cycle, trailing cycle and recompute of a past season; `put_fixed`, so a
  publish that changes nothing writes nothing. The watcher's `files.render_fixed` calls the
  same builder; `files.fixed_paths`, `_FIXED` and `fixed_cache` gain both families, with the
  fixed-name files' edge lifetime of 60 s.
- **Order of writing**: with the fixed-name files, after the index write. In the watcher the
  season figures file and the team figures parts go in the batch of the score's own files, so
  a score's event file and the figures it is drawn with are written together.

### The team figures parts

```json
{"year": 2027, "start": 4000, "teams": {"4414": { "...": "the row _read_team builds" }}}
```

- Each row is the current-season row of `_read_team` (`backend/src/site/team.py`): `year`,
  `team`, `norm_epa`, `unitless_epa`, the ranks and percentiles (total, country, district,
  state, California half), `ca_half`. One row builder, `team_year_row(ty)`, serves both
  `_read_team` and the parts. Teams are sorted by number; ranges from `TEAM_PART_STARTS` by
  `team_part_start`, as the season parts.
- Size: the 3,758 rows of 2026 with percentiles are 90.7 KB compressed as one table
  (measured), about 8 KB a part (estimated; the parts' rows range as the season parts' 57 to
  96 KB do).
- Written for each live season at each of its publishes, so a page of the previous build
  still finds its season's part through the carry period after a season's turn; kept, never
  removed. Percentiles are copied, not computed: they need no second copy of a rule.

### The old fields leaving (ship 3)

- `_read_event` leaves out `year` and each team event's `epa.norm` for a live season;
  `team/{n}` keeps of the current season's row only `year`, `team` and `ca_half` (the year menu
  and `hasTeamYear` read them). The renders of past seasons (`render_site_blobs` through
  `year_epoch.publish_past_year`, window close, reprocesses) keep the old fields, so a past
  season's files never differ from their copy under the year epoch for this reason and no year
  epoch moves.
- **At a season's turn** the new current season's backend release (season prep's first
  release) renders every `team/{n}` in its first full cycle, so the previous season's row is
  whole again; the pages' release follows, as season prep already orders it.
  `test_rollover_rehearsal.py` checks both at its three dates; `check_prepared.py` fails a
  ship where a sampled `team/{n}` lacks the figures of a season other than the current one.

### The render gate

The watcher renders a file when an object it is built from changed (`files.render_current`);
the tick's `write_objs` uses the same rule. Today an event file is rendered whenever `year`
changed, and a team file whenever its `TeamYear` changed in any field, ranks included, so
every event and about 1,840 team files are rendered every cycle and the digest skip then
uploads only differences. With the old fields left out, an event file's inputs are the event,
its matches and its team events without `norm_epa`; a team file's, its team row and its
`TeamYear` without the season-wide fields. `_team_render_set` (`storage.py`) and the event
condition in both writers compare those. It applies under `left_out` and from ship 3; under
`embedded` the gate is as built, because the files still carry the fields.

### The pages

- **Event and match**: `readEventFile` in `frontend/src/api/core/pageReads.ts`, the one
  function that decides an event's first reads (intent reads call it too), reads
  `event/{key}` and `season_figures/{year}` (the key's four leading digits) under the event's
  freshness, and returns `ok` only when both are; a `missing` of either is the status line
  with that file's path. `joinSeasonFigures` in a new import-free module
  `src/api/core/seasonFigures.ts` sets the data's `year` from the file and each team event's
  `epa.norm` from `normEpa`. Until ship 3 the event file still carries the old fields; the join
  replaces them, so no page of ship 2 reads them.
- **Summary view and Compare chart**: one reader in `pageReads.ts` reads `team/{n}` and
  `team_figures/{current season}.part={start}`, both settled as `team/{n}` is there
  (`teamFileFreshness`), and replaces the current season's row. A team with a current-season
  row in `team/{n}` and none in its part is `missing` (the status line). The current-season
  team page keeps reading `team/{n}` alone.
- **Addresses**: both families are fixed addresses in `addressFor` (`paths.ts`), read at their
  own address with `cache: "no-cache"`, like the record files.
- **Head script** (`earlyReads.ts`, at most 1,200 bytes): the event and match routes request
  the season figures file whenever they request the event file, and when no hint is held for
  it; the Summary route requests the team figures part with `team/{n}`'s reads.
- Neither family is a `SEASON_FILE` (the frontend's name for files judged by the windows they
  carry): they carry none.

## What a visitor sees

### Requests by page kind (seen in the readers; after: the design)

| Page, cold load | Today, in order | Added |
|---|---|---|
| Event, match, unsettled event | `live/event/{e}` (or the probe: live copy and index, then the versioned file) | `season_figures/{year}` with the first request |
| Event, match, settled event of a live season | `manifest.bin`, then `v2/event/{e}` | the same, with `manifest.bin` |
| Event, match, past season | `manifest.bin`, then `hist/{epoch}/event/{e}` | the same, with `manifest.bin` |
| Team, Summary view | `manifest.bin`, team part file, `team/{n}` | `team_figures/{current}.part={s}` with `manifest.bin` |
| Compare, multi-season chart | the same, one `team/{n}` per team | one team figures part per distinct range, with `manifest.bin` |

Warm loads: each companion takes the freshness of the file it completes, so it is drawn from
the store or requested exactly when that file is. A first visit after ship 2 holding a stored
event file and no season figures file requests the latter once.

### Edge misses, and the open case

- **Time of a miss** (estimated): the intent-read measurement of Sat 2026-12-12 saw cache
  misses answered in 138 to 724 ms (median about 200) where hits answered in 34 to 48 ms at
  San Jose: a miss costs about 150 ms more at the median.
- **Under the tick** (production until the cutover), each edge copy of a fixed address or a
  live copy lives 60 s from its own read from R2, independently. A visitor's page reading
  both files can find the event file held and the season figures file expired: the open case.
  The season figures file is read by every event and match page of its season, so it is held
  at a location more often than any one event file, but not always.
- **Under the watcher**, every publish purges each fixed address it wrote. Today every
  publish changes every live event's file (through `year`), so the first visitor after it
  misses on the event file. With this design the publish purges the season figures file and
  only the scored events' files; a visitor misses on the season figures file only if no page
  of the season read it since the publish. On a match day the watcher publishes every 30 s,
  more often than copies expire, so the purges set the misses.
- **Settled and past events, the Summary view and Compare**: the companion runs beside a
  chain of two or three requests in a row, so it delays content only if its own read outlasts
  the chain. Today a settled event's file gets a new address at every publish (through
  `year`), so it misses after each; with this design it keeps its address and hits.

### Mixed publishes

The season figures file and the event file are separate objects with separate copies at the
edge and in the browser, so a page can join two consecutive publishes' files: in the watcher
for the moments between the batch's writes, and at most one fresh period apart (60 s, 30 s
from the cutover) through a browser's or the edge's copies. Each value shown is then a
publish's, except a team event's normalised EPA, which places one publish's EPA on the other's
table: one score moves 625 of 11,951 such values (measured), by one point.

## Requirements and how each is proven

### Contained tests (in the suites)

- `backend/tests/test_season_figures.py`: the file's `year` equals `_read_event`'s; the table
  is the one `agg.py` computed with; applied as the page applies it, it reproduces every team
  event's `norm_epa` of each cycle of the recorded slice (`tests/watcher_harness.py`); each
  team figures part row equals `_read_team`'s current row.
- Shared vectors `backend/tests/data/norm_epa_vectors.json`, written by
  `backend/scripts/make_norm_epa_vectors.py` from the recorded 2026 season at two moments
  (after the week-1 score and at the recorded Saturday's end): each table and every team
  event's EPA and stored value, plus the edges (below the first point, above the last, on a
  point, equal points, values within 1e-9 of a half), about 260 KB (estimated). The backend
  test checks them against the pipeline's function, `frontend/tests/seasonFigures.test.mjs`
  against `normEpa`, as `year_from_path_vectors.json` holds the two copies of the year-epoch
  rule.
- The slice equality (`test_watcher_publish.py`, the watcher against the tick's whole-season
  publish of the same answers) compares every file the index names, resolved as pages
  resolve it, and every fixed-name file, byte for byte, under `embedded` and under
  `left_out`. That definition holds at every step: both writers call the same renderers and
  read the same setting, and each ship changes both.
- `test_watcher_volume.py`: under `left_out`, the recorded qualification score writes the
  forced set, the season figures file and the 11 team figures parts and nothing else (39 files,
  from the measurement).
- `frontend/tests/pages/` (the fake site and the fake data address with its held answers):
  the event, match, Summary and Compare pages request the companion in the same task as the
  first read, none after an answer; with the season figures file held, the event page draws
  nothing until it is released (Choice 1 (a)); warm loads request the companion exactly when
  they request the file it completes; a missing season figures file or team figures part is the
  status line naming it.
- `earlyReads.test.mjs` (route table and the 1,200-byte bound), `intentReads.test.mjs`,
  `fetchers.test.mjs` (every declared file from the fake bucket), `fallbacks.test.mjs` (no
  default in the joins), `test_declared_list.py`, `test_rollover_rehearsal.py`,
  `test_settings.py` ("no rehearsal setting is production as before", and `left_out` refused
  outside a rehearsal process), the year-from-path vectors.

### Comparisons on real data

- **The rehearsal's contained run** (`make matchday-local`) over the whole recorded Saturday
  and the week-1 day, under `embedded`: at every publish, the values the pages compute from
  the new files equal the old fields of the same publish. Its run under `left_out` measures
  the render and upload times.
- **The fill** (`make fill-season-figures YEAR=<season>|all`, a job like `make fill-records`)
  checks each past season before writing it: the table reproduces every stored `norm_epa` of
  the season's team events, and `year` equals the one in the season's published
  `events/{year}`. A season that fails is named and not written.
- **`check_prepared.py`** (in `make ship`): every season's season figures file and each live
  season's 11 team figures parts are present and decode; for sampled past seasons, the table
  reproduces sampled event files' values and `year` equals theirs (past files keep the old
  fields, so this check stays after ship 3).

### The page-load measurement

- **Contained, before ship 2**: `docs/superpowers/research/2026-12-11-page-load-performance/harness/run.js`
  with its `broadband` (40 ms, 50 Mb/s) and `phone` (150 ms, 9 Mb/s, processor four times
  slower) profiles, against the page suite's fake site and fake data address
  (`frontend/tests/pages/fakeSite.mjs`, `fakeData.mjs`) instead of the live site, which needs
  two additions: a target address for the runner, and a per-key wait in the fake data address.
  Each build (before and after the page change) over the same fixtures, 7 runs a cell: cold,
  repeat, semi-warm, reloads inside and after the minute; the moves team to event, event to
  match, event to event, event to team; for an unsettled event, a settled event, a past event,
  an unsettled match, the current-season team page, the Summary view, Compare, Teams, Events
  and Home. The open case: the season figures file's answer waits 150 ms while the event file
  answers at once, and the reverse as today's equivalent.
- **Live, after ship 2**: the harness against the live site, edge as found, against a
  baseline taken the same day from the same place, an unsettled event included (the first
  event days of 2027, or the rehearsal's data address); its records' `cf-cache-status` for the
  season figures file and the event file of each cold event load give the open case's
  frequency.

## Steps to production and to the rehearsal

- **Ship 1** carries: the builders and publish function; the watcher's `render_fixed`,
  `fixed_paths`, `_FIXED`, `fixed_cache`; the nightly pass's comparison over the new files; the
  setting and its guard; the gate under `left_out`; the fill job and its Makefile target; the
  declared list (`season_figures/{year}` for current, trailing and past seasons, pages `event`
  and `match`; `team_figures/{year}.part={start}` for current and trailing, pages `team` and
  `compare`); the path grammar and both copies' vectors; `check_prepared.py`; the starter's
  purge list (`watcher-starter/src/purge.ts`) and the shared contract
  `backend/tests/data/watcher_grant_contract.json`; the rehearsal's rule 5 reading the season
  figures file through the edge. The ship's procedure in DEPLOY.md runs the fill for 2002 to
  2025 after the ship; from ship 2 `check_prepared.py` fails without them, so a fill not run
  stops the pages' ship.
- **The setting**: `SEASON_WIDE_FIELDS` in `backend/src/settings.py`, read through its typed
  surface; a value other than `embedded` or `left_out` is `BadSetting`. `rehearsal_problems`
  refuses `left_out` in a process given none of `CLOCK_PLAN`, `CURRENT_SEASON` and `TBA_URL`,
  so `python3 -m src.settings --check` and the import of `src.constants` refuse it in
  production. `backend/matchday/matchday.env` sets `left_out`; the watcher's `--check watcher`
  names it, so the starter passes it to the watcher's container.
- **Ship 2** carries the frontend: the joins, the addresses, the head script, intent reads.
- **The 7 days** count from the first ship 2 whose `shipped` line succeeded, with no later ship
  of pages that read the old fields (going back restarts the wait).
- **Ship 3** carries: `_read_event` and `_read_team` without the old fields for live seasons;
  the gate as under `left_out`; the setting and its guard removed, with `matchday.env`'s line.

## Figures

- **Counts after** (measured): the renders with the old fields out and the season parts, the
  season list and the top-100 file kept, plus a season figures file: one score 28 rendered
  files and 42 writes (with the index, its team part files and the live copies); a 30 s cycle
  62 and 78; 22 scores 194 and 229; a week-1 score 371 and 413. Plus 11 team figures parts each
  (counted). Live copies fall from 52 to 13 for one score (measured).
- **Bytes after**: 2.4 MB for one score and 4.8 MB for 22 (measured renders), plus 11 parts of
  about 8 KB; the 30 s cycle's 2.6 MB interpolated between them (estimated). A week-1 score's
  about 5 to 6 MB (estimated): its event files are most of today's 6.2 MB and all still change.
- **A year** (estimated, the watcher design's model: 10,955 publishes holding 15,971 scores in
  weeks 2 to 8, 1,341 in week 1, writes linear in the score count): 10,955 × 42 + 5,016 × 8.9 +
  1,341 × 413 = 1.06 million, plus 12,296 × 11 = 0.14 million for the parts: about 1.2 million,
  against 27.8 million from today's counts. Busiest month (March: week 1 and 45% of weeks 2
  to 8): about 0.8 million plus 0.07 million. Bytes: about 35 GB plus 12,296 × 88 KB, about
  36 GB, against about 150 GB.
- **Upload**: rounds of the parallel puts times the put median (the watcher measurement:
  3,674 objects took 19.2 s at 0.14 s, 27.3 s at 0.21 s and 63 to 65 s at 0.53 to 0.54 s, 32 at
  a time). 89 objects: one round of 128, 0.14 to 0.54 s. Today's 1,861: 15 rounds, 2.1 to
  8.1 s.
- **Lateness chain** (the watcher design's links, slow host, slow puts): rendering the forced
  set about 2 s (1.1 s measured locally earlier, doubled as the design doubles for a slow
  host), its upload 0.54 s, the index, live copies and purge 7 s as believed there. Page
  loaded 61 + 30 + 3.2 + 14.5 + 2 + 0.5 + 7 = 118 s; within a visit 178 s. Week 1: 424 objects,
  4 rounds, 2.2 s instead of 8 s; render unchanged (believed): 61 + 42 + 0.3 + 5 + 37 + 2.2 +
  7 = 154 s.
- **Other effects**: the purge list falls from about 56 addresses a cycle to about 30, so the
  watcher design's bound on R2 reads after purges about halves; the processor time of renders
  and uploads falls (not estimated).

## What is not known

- The open case's frequency on the live site, under the tick and under the watcher.
- Whether each of the 24 past seasons' stored normalised EPA was computed under today's rule
  (season teams only, since Tue 2026-12-15); the fill finds out. A season computed earlier is
  reprocessed (`make reprocess-year YEAR=<season>`) before the fill writes it, which advances
  its year epoch once and makes its pages show the values today's rule gives.
- The render and upload times at production's speed; R2's put time varied 0.14 to 0.54 s at
  the median between runs, cause unknown.

## New entities & identifiers

- **Grammar**: `year_path.py`'s pattern `^(?:events|team_years|noteworthy_matches)/(\d{4})(?!\d)`
  gains `season_figures` and `team_figures`, mirrored in `frontend/src/api/yearFromPath.ts`;
  `year_from_path_vectors.json` gains `season_figures/2026`, `season_figures/2002`,
  `team_figures/2027.part=4000`. R2 keys add `.bin` as every prepared file's (`site_store.r2_key`).
- **Lifecycle**: written by every publish of the season, skipped when unchanged; a past
  season's file changes only when the season is recomputed; nothing deletes either family.
  Neither is named by the index, so the blob collection never sees them.
- **The setting** lives from ship 1 to ship 3 and has no other use.

## Choices for the owner

- **Choice 1**: the time of an edge miss is in "Edge misses, and the open case". Under (b),
  each event table and the Bubble chart draw first without percentiles, which today happens
  only for a season with none (`colorLevels.ts` returns no level then); the normalised EPA
  column draws empty. A failed season figures file under (b) still ends in the status line.
- **Choice 2**: the copy is `get_norm_epa`'s interpolation and `r()`, about ten lines. Under
  (b) the event page reads a 41.5 KB list (measured for 2026) that changes every score; under
  (c) the event files keep `epa.norm` and 258 of them keep changing with every score
  (measured), so one score writes about 300 files.

## Differences from the code as built

- **Backend**: `src/models/epa/unitless.py` (the table function), `src/data/epa/agg.py` (uses
  it), `src/site/season_figures.py` (new), `src/site/event.py` and `src/site/team.py` (the old
  fields by season; `team_year_row`), `src/google/storage.py` (`write_objs`,
  `_team_render_set`), `src/data/main.py` (`publish_season_figures`), `src/watcher/files.py`
  and `src/watcher/nightly.py`, `src/settings.py`, `src/google/year_path.py`,
  `backend/scripts/make_norm_epa_vectors.py` (new), `backend/matchday/matchday.env`.
- **Tests and data**: `tests/data/prepared_files.json`, `tests/data/year_from_path_vectors.json`,
  `tests/data/norm_epa_vectors.json` (new), `tests/data/watcher_grant_contract.json`, and the
  tests named above.
- **Rig**: `docs/superpowers/rig/deploy/check_prepared.py`, the Makefile's
  `fill-season-figures`, DEPLOY.md (ship 1's fill), the rehearsal's rule 5.
- **Starter**: `watcher-starter/src/purge.ts` and its contract test.
- **Frontend**: `src/api/core/seasonFigures.ts` (new), `src/api/core/pageReads.ts`,
  `src/api/core/paths.ts`, `src/api/earlyReads.ts`, `src/api/event.tsx`, `src/api/match.tsx`,
  `src/api/team.tsx`, `src/pagesContent/team/summaryTabs.tsx`,
  `src/pagesContent/compare/multiYear.tsx`, `src/types/`, `src/api/yearFromPath.ts`.
- **Documents to sweep**: [backend/CLAUDE.md](../../../backend/CLAUDE.md) ("Publishing to R2":
  the fixed-name families, the windows paragraph), [frontend/CLAUDE.md](../../../frontend/CLAUDE.md)
  ("Data Flow": fixed addresses, early reads, the joins), the
  [watcher design](2026-12-23-match-day-watcher-design.md) ("The later improvement", "Cost
  through the year") and [its details](2026-12-23-match-day-watcher-design-details.md), and
  [the backlog](../backlog.md), whose item for this change leaves it.

## Against the review lenses

- **Identity**: two path families and one setting, in "New entities & identifiers"; no
  ephemeral identifier becomes an address.
- **Single source**: one Python builder for both writers; the table comes from the function
  `agg.py` uses; one row builder for `team/{n}` and the parts. One true copy, the
  interpolation in TypeScript, is Choice 2, guarded by shared vectors.
- **State and caching**: both families are derived from the season's objects and rebuilt by
  any publish; pages tolerate a publish's lag, bounded in "Mixed publishes". The one manual
  step, the fill, is guarded by the ship's check.
- **Config**: one setting, typed, failing closed, refused outside a rehearsal process,
  removed at ship 3. No secret.
- **Placement**: builders in `src/site/` beside the record files', joins in the readers;
  no new layer.
- **Succession**: the old fields leave live seasons' files at ship 3, the setting with them;
  the narrative sweep is listed above.
- **Naming**: "season figures file" and "team figures part" are new; neither is a
  `SEASON_FILE`, a season part or a team part file, and the terms say so.
- **Security**: neutral; public data in the public bucket, no new outbound channel; the tenet
  is kept.
- **Proportionality**: the added costs are 12 files a publish, a one-time fill, a setting
  that lives three ships, and one guarded copy of ten lines.
