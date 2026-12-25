# Season-wide figures in one file per season: details

The backing for [the design](2026-12-23-season-file-design.md), sectioned like it: the file
shapes, the code seams with their paths, every page's request paths, the tests, and how each
figure was obtained. Terms are the design's. Paths are relative to the repository's root.

Figures carry one of three marks: **measured** (with the repository's own code, method
stated), **seen** (in code or a document) and **estimated** (computed from measured figures,
the computation given). The file counts were measured Wed 2026-12-23 between 12:40 and 13:40
PT, `cph-staging` at `341cbe3a`: the recorded 2026 season served by the rehearsal's stand-in,
computed by the pipeline's own steps 1 s before and 1 s after the chosen scores, the teams
post-processed as the watcher's cycle makes them (`src.data.main.post_process` over every
season's team years, past seasons from production's stored tables as copied for the
rehearsal on Mon 2026-12-21, then the prune; `watcher/season.py` `published_teams`), every
current-season prepared file rendered by `storage.write_objs`, `publish_home`,
`publish_records` and `publish_events_order`, captured and never uploaded, then each file
compared today and under the design's layout. Team files were rendered without their past
seasons' rows, which are equal on both sides.

## Terms

The design's terms hold. A live season is decided by `backend/src/data/trailing.py`.

## The design

### The old fields, and why each

| Field | Changes with an unrelated score (measured, one score) | Read by |
|---|---|---|
| `event/{key}` `year` | all 342 other event files: its `percentiles` and `metrics` | event and match pages (`year.year`, `score_sd`, `percentiles`); `metrics` by none |
| `event/{key}` `team_events[].epa.norm` | 258 of them | the event page's insights table and Bubble chart |
| `team/{n}` current row: ranks and percentiles | 1,763 total, 1,359 country, 239 state and district | the Summary view |
| `team/{n}` current row: `norm_epa` | 145 | the Summary view, the Compare chart |
| `team/{n}` `team.norm_epa` (current, recent, mean, max) | 145, set by `post_process` (`src/data/epa/main.py`) from the latest season's value | no page (seen: only the type in `frontend/src/types/api.tsx`) |
| `team/{n}` current row: `unitless_epa` | the scoring teams only, except in week 1, when the season's score average moves every team's | the Summary view, the Compare chart |

`team.record` (the career record, `src/data/wins.py` `post_process`) changes only for the
scoring teams: their own data, so it stays. `team_events[].epa.unitless` stays in event files:
outside week 1 it moved only in forced files (6, 34 and 141 files in the three weeks-2-to-8
cases), and the counts were measured with it kept.

### The season figures file

```json
{"year": { "...": "Year.to_dict(), as _read_event embeds it" },
 "norm_epa": {"epa": [101 numbers], "norm": [101 numbers]},
 "event_digests": {"2027casj": "3f9a0c1b2d4e", "...": "a live season's every event file"}}
```

- `event_digests` (Choice 3, a live season's file only): `season_figures.event_digests`, for
  every event of the season with a file, the digest the publish's index names it by
  (`publish.content_hash` of the bytes built in the same publish, else of the version the
  writer publishes over: the tick's `Manifest.hash_for` of the index it read, the watcher's
  `Files.planned`). Built after the event files in `write_objs`, `render_site_blobs`
  (`digest_of`) and `files.render_current`, whose gate also builds it whenever an event file
  is built. Past seasons' files (the fill's, a reprocess's, window close's) have none, so
  their bytes are unchanged.

- `year` is `Year.to_dict()` (`backend/src/db/models/year.py`). `norm_epa` is the table of
  `get_epa_to_norm_epa_func` (`backend/src/models/epa/unitless.py`), `null` for a season with
  no season team (as `agg.py` then stores no normalised EPA). `unitless.py` gains
  `norm_epa_table(year_epas)`, and `get_epa_to_norm_epa_func` interpolates from that table, so
  `agg.py` computes every stored value from the table the file carries. 2.2 KB compressed in
  all four cases (measured).
- **The page's computation**, from `team_events[].epa.total_points` (the pipeline's `te.epa`,
  printed unrounded): `i = bisect_left(epa, x)`; `i == 0` gives `norm[0]`, `i == 101`
  `norm[100]`, else `y0 + (y1 - y0) * (x - x0) / (x1 - x0)`; then `Math.trunc(v + 0.5)`, the
  pipeline's `r()`. The same IEEE-754 operations in the same order give the same double, and
  `orjson` writes floats that read back exactly. `bisect_left` leaves `x0 < x <= x1`, so equal
  table points never divide by zero.
- **Written** by `write_objs` (current season), `render_site_blobs` (trailing and past
  seasons, so window close and every reprocess write it under the epoch) and the watcher's
  `files.render_current`, through the same builder, `src/site/season_figures.py`. It is in the
  live set (`site_store.desired_live_copies`) for each live season.

### The team figures parts

```json
{"year": 2027, "start": 4000, "teams": {"4414": { "...": "the row _read_team builds" }}}
```

- Each row is `_read_team`'s current-season row; one builder, `team_year_row(ty)`, serves both.
  Built in `storage.season_lists` beside the season parts, so they are versioned and named by
  the index with them; no live copy (no page reads them at a fixed address). Written for each
  live season, so a page of the previous build finds its season's part through the carry
  period after a season's turn. 11.0 to 21.4 KB compressed (measured).

### The old fields leaving (ship 3)

- `_read_event` leaves out `year` and each team event's `epa.norm` for a live season;
  `_read_team` leaves out `team.norm_epa` and keeps of the current season's row only `year`,
  `team` and `ca_half` (read by the year menu and `hasTeamYear`). Renders of past seasons keep
  every field, so no past season's file differs from its copy under the epoch for this reason.
- **At a season's turn** the new season's backend release (season prep's first release)
  renders every `team/{n}` in its first full cycle, so the previous season's row is whole
  again; the pages' release follows. `test_rollover_rehearsal.py` checks both at its three
  dates, and the ship's check fails on a sampled `team/{n}` lacking the figures of a season
  other than the current one.

### The render gate

Today an event file is rendered whenever `year` changed and a team file whenever its team row
or `TeamYear` changed in any field (`storage._team_render_set`, `files.render_current`), so
every event file and about 1,840 team files are rendered every cycle and the digest skip then
uploads only differences. With the old fields left out, an event file's inputs are the event,
its matches and its team events without `norm_epa`, and a team file's its team row without
the `norm_epa` fields and its `TeamYear`s without the season-wide fields. Both writers compare
those under `left_out` and from ship 3; under `embedded` the gate is as built.

### Window close

`_close_trailing_year_held` renders the trailing season through `render_site_blobs`, now
with its season figures file, publishes it with `year_epoch.publish_past_year` (`gap_filled`
for a season never under an epoch, else `advanced` or `unchanged`) and retires the season in
one index write. A page holding the earlier index resolves both files through it (the
replaced versions stay until the blob collection's 8 h grace); a page holding the new one
resolves both under the epoch. Whatever the pages' live-or-past rule does to an event file
around the close, it does to the season figures file, which resolves by the same rule.

### The pages

- **Event and match** (`readEventFile` in `frontend/src/api/core/seasonFigures.ts`,
  which intent reads call too; these readers, the store's companion reads and `normEpa` load
  only with the pages that read the new files, never in the scripts every page loads): the
  season figures file is read at its live copy when the event is
  (unsettled, or `knownFresh` says so), through the index beside the versioned or epoch file
  when the event is read through the index, and in the probe at its live copy at once and
  through the index once the index arrives, the first 200 taken (as the probe treats the
  event file). `joinSeasonFigures` in a new import-free `src/api/core/seasonFigures.ts` sets
  `year` and each `epa.norm`; the result is `ok` only when both are, and a `missing` of
  either is the status line with that file's path. **An event file that carries the old
  fields** (`carriesSeasonFigures`: `year` and every team event's `epa.norm` present, as
  every file written under `embedded` has them: past seasons' files always, live seasons'
  until ship 3, and every copy a browser stored before ship 2) **is drawn from its own
  fields** as soon as it is in hand: they are the values the join would compute, from the
  same publish. It is the file's own data, not a second address: nothing is read in its
  place. The store then reads no season figures file for a copy drawn with no request
  (`carries` on `eventFreshness`), and the page does not wait for the one a network read
  asked for in its stage. Only an event file without the old fields (`left_out`) needs the
  season figures file, and for it a missing one is the status line.
- **Freshness** (`store.ts`): the season figures file is read with `{kind: "given"}` windows:
  the held event file's window (`peekStored`, as the current-season team page peeks its
  season part), else the event's window from data the page holds (a season part's
  `event_windows`, the season's event list), else none (fresh). Never the season's windows,
  so a settled event's first view cannot take a copy stored days earlier under another event:
  with none known it is fresh and read. **Co-reading**: every network read of an event file
  (any page, intent reads, the current-season team page's event reads) reads its season's
  season figures file in the same stage, one shared request; so its stored copy is never
  older than a stored event copy of that season. A stored event copy drawn with no request
  has its season figures file drawn or read on its own, judged by the event's window, and a
  settled one's is then checked in the background on its own, as every settled copy is (the
  event file's own check does not read it). The head script
  decides by the event file's hint alone; the season figures file's hint is rewritten under
  the event it was read for (`rehint`).
- **Summary view and Compare chart**: one reader replaces the current season's row of
  `team/{n}` with the team's row in its part. The current-season team page reads the part
  through the index once its content is drawn (`whenContentDrawn`), under its season part's
  windows (`teamFreshness`); the Summary view and Compare read it `SETTLED`, as `team/{n}` is
  read there, so the click from the team page finds both in memory. A team with a
  current-season row in `team/{n}` and none in the part (one copy older than the other) has
  the part read once more from the network, `readNow`; still absent, the status line.
- **The head script** (`earlyReads.ts`): the live-year branch of the event and match route
  adds the season figures file's live copy wherever it asks for the event's. Measured with
  the production data address: 1,200 bytes of the 1,200 allowed, after three savings in the
  same text: the hint reader returns the stored number without `||null`, `C` tests `v>n`
  alone, and the route tests `v?` for a hint present (an absent or unreadable hint is
  `undefined`, `NaN` or `0`, all falsy and none greater than now). The bound is held by
  `frontend/tests/earlyReads.test.mjs`, which fails on the next byte, so a change that adds
  one fails the suite and with it the ship; nothing at export measures it. The existing
  tests pass but the two whose expected URLs gain the file (run against the changed text).
  No route is added; the Summary view and Compare use none.

## What a visitor sees

### Every entry path (seen in the readers; after: the design)

Each row is asserted in the page suite (`frontend/tests/pages/seasonFigures.test.mjs`: the
requests of the path, by stage, against the same path before the change) and timed as a cell
of the page-load measurement (scenario, load mode, profile).

| Page and entry | Today, in stages | Added | Measured as |
|---|---|---|---|
| Unsettled event or match, cold, hint absent | live event copy and index; then versioned event file only if the live copy fails | season figures live copy in the first stage | `event-live`, `match-live`, cold; open case: season figures held 150 ms |
| The same, hint expired | live event copy | season figures live copy, same stage | repeat after the fresh period |
| The same, hint current, store current | none | none | repeat inside the fresh period |
| Settled event of a live season, cold, hint absent | probe (live copy, index); then versioned event | season figures live copy in the first stage, versioned after the index, first taken | `event-settled`, cold |
| Any event or match whose event file carries the old fields (written under `embedded`), cold or after the fresh period | as above | the season figures file in the same stage as above, not waited for: drawn when the event file is | the page suite (`embedded` files) |
| Settled event, warm, event file without the old fields | stored event drawn; background check later | stored season figures drawn; after content drawn its own background check, which after a cold load whose probe took the live copy reads the versioned file (2.2 KB) | `event-settled`, after |
| Settled or past event, warm, stored event file with the old fields and no stored season figures file (a browser that visited before ship 2) | stored event drawn; background check later | none: drawn from the event file's own fields, no season figures file read | `stored-before`, after |
| Past season's event or match, cold | index; then epoch file | season figures epoch file beside it | `event-past`, cold |
| Past season, warm | stored copy drawn | stored copy drawn | semi-warm, reloads |
| Click: event to event, event to match, match to event | memo, or the event's read (live copy or index) | memo for the same event; for another event of the season the season figures file read again in the event's stage (a probe asks its live copy and versioned file), though the memo holds a copy inside its fresh period | moves `ev-ev`, `ev-match`, `match-ev` |
| Click: team page to event | the event's read, `knownFresh` from the season part | season figures in the same stage, by the same rule | move `team-ev` |
| Current-season team page, any load | season part; event files; `team/{n}` and index beside | team figures part after content drawn; season figures file with the event files, neither awaited | `team-254`, every mode |
| Click: team page to Summary view | `team/{n}` from memory: no request | team figures part from memory: no request | move `team-summary` |
| Compare chart, cold | per team: index, team part file, `team/{n}` | team figures parts after the index, one per range | `compare`, cold |
| Compare, warm or click | stored `team/{n}` drawn | stored parts drawn | semi-warm; move `teams-compare` |
| Teams, Events, Home, Matches, Records, past or trailing team page | | none | the existing cells, as a check |

The page suite opens each context with the idle set already run (as it does now) and with
the store holding what the path's earlier steps stored.

Two rows add a request that does not delay content. The settled event's warm load reads the
versioned season figures file in a background check after content is drawn, like every
settled copy's check. The click to another event reads the season figures file again in the
event file's own stage, so content waits for it only when it answers after the event file:
the open case, and only for an event file without the old fields.

### Edge misses, and the open case

- Under the tick, each live copy's edge copy lives 60 s from its own read from R2,
  independently, so a cold page of an unsettled event can find the event file held and the
  season figures file expired. The season figures live copy is read by every event and match
  page of its season, so it is held at a location more often than any one event file, but
  not always.
- Under the watcher, a publish purges each live copy it wrote. Today every publish changes
  every live event's file (through `year`); with this design it changes the season figures
  file and only the scored events' files. A visitor misses on the season figures file only
  if no page of the season read it since the publish.
- Settled and past events: the versioned season figures file of a live season changes at
  every publish that moves `year`, which today is every publish that changes a settled event
  file; a past season's is immutable. Both are read after the index, beside the event file.

### Mixed publishes (Choice 3)

Decided Thu 2026-12-24: a page joins only matching files. What a page does:

- **The digest of what it holds.** The reader (`core/reader.ts`, `digest` dependency, Web
  Crypto's SHA-256 in `storage.tsx`) takes the digest of the bytes of every event file
  without the old fields (no `year`; one with them is never joined and costs none), wherever
  read (live copy, index, probe, the head script's early read), as `digest` on the read's
  result; the store keeps it in the record (`digest` beside `address`) and gives it with a
  stored copy. A copy stored by an earlier build has none and matches nothing.
- **The check** (`matching` in `core/seasonFigures.ts`): the season figures file's
  `event_digests` names the event file's digest. Only an event file without the old fields
  is joined, so only it is checked.
- **The read again** (`rejoined`): `store.readCurrent` over `reader.readCurrent`: the index
  at `manifest.bin?fresh=<ms>` (shared while in flight, then the held index), and in one stage
  after it the season figures file and, unless that index names the event file in hand by
  its digest (`digestOfUrl` of the versioned key), the event file. Each file read is kept and
  made the memo's copy. Through one index they match; should they not, the status line names
  the season figures file (`httpStatus` 200), and nothing of the two publishes is drawn. Intent
  reads do the same (`readIntentEventFile`).
- **The note** `season-figures-mismatch` (`errorReports.ts`): a log line, level warn, at most
  one a browser a UTC day (fingerprint `["season-figures-mismatch"]`), one of the page load's
  five reports; attributes `subject`, `page`, `first_step`, `waited_ms`, `reread`
  (`season-figures` or `both`), `outcome` (`data` or `status-line`), `read` (`page` or
  `intent`), `mismatches` (the count kept at `statbotics.errors.v1:figures-mismatches`, every
  pair since the browser's previous line, reset when a line is sent). `make figures-mismatch
  [DAYS=7]` (`sentry_setup.py figures-mismatch`) prints, by Pacific day, the browsers, the
  pairs, the wait's median, 90th percentile and maximum, and the lines that ended in the
  status line.
- **The watcher's index** (`files.held_together`, `watcher.own_keys`): every event file of a
  season the cycle changed rides in the batch with its season figures file, and a failed
  upload of either holds the season's season figures file and event files of the batch out
  of that index write, to be handed over again.

Measured by joining each case's later event files with the earlier season figures file
(what a page would have drawn without the check):

| Case | Team-event normalised EPA values differing | By at most | Percentiles moved |
|---|---|---|---|
| One score | 611 of 11,951 | 1 | 10 of the season's |
| Busy 30 s, 3 scores | 293 | 1 | 10 |
| Busy five minutes, 22 scores | 1,289 | 1 | 38 |
| One week-1 score | 1,450 of 11,946 | 2 | 35 |

The percentiles listed moved by 0.01 to 0.38 points in weeks 2 to 8 and up to 0.86 in week 1
(total points' 99th percentile 114.29 to 114.91). How long (estimated from the caching
rules): under the tick an edge copy up to 60 s old and the page's fresh period of 60 s, so up
to about two minutes after a publish; under the watcher the purge and a 30 s fresh period,
about one minute. When the data address cannot be read and both come from the store, the
page's notice gives the older copy's time.

## Requirements and how each is proven

### Contained tests

- `backend/tests/test_season_figures.py`: the file's `year` equals `_read_event`'s; the table
  is the one `agg.py` used; applied as the page applies it, it reproduces every team event's
  `norm_epa` at each cycle of the recorded slice (`tests/watcher_harness.py`); each team
  figures part row equals `_read_team`'s current row.
- Shared vectors `backend/tests/data/norm_epa_vectors.json`, written by
  `backend/scripts/make_norm_epa_vectors.py` from the recorded season (after the week-1
  score and at the recorded Saturday's end): each table and every team event's EPA and value,
  plus the edges (below the first point, above the last, on a point, equal points, values
  within 1e-9 of a half), about 260 KB (estimated). Checked by the backend test against the
  pipeline's function and by `frontend/tests/seasonFigures.test.mjs` against `normEpa`.
- The slice equality (`test_watcher_publish.py`): every file the index names, resolved as
  pages resolve it, and every fixed-name file, byte for byte, the watcher against the tick's
  whole-season publish of the same answers, under `embedded` and `left_out`. It holds at every
  step because both writers call the same renderers and read the same setting, and each ship
  changes both.
- `test_watcher_volume.py`, under `left_out`, in the watcher's harness (which runs
  `post_process`): the recorded qualification score writes the forced set and nothing else.
- The page suite, per row of the table above; the missing-file and missing-row cases end in
  the status line naming the file.
- `earlyReads.test.mjs` (the route table and the 1,200-byte bound), `intentReads.test.mjs`,
  `fetchers.test.mjs`, `fallbacks.test.mjs`, `test_declared_list.py`,
  `test_rollover_rehearsal.py`, `test_settings.py` (`left_out` refused outside a rehearsal
  process), the year-from-path vectors.

### On real data

- **The rehearsal's contained run** (`make matchday-local`), whole recorded Saturday and
  week-1 day, under `embedded`: at every publish the values computed from the new files equal
  the old fields of the same publish. Under `left_out` it measures render and upload times.
- **The fill's check**, run without writing over production's stored tables as copied Mon
  2026-12-21 (`fillcheck.py`, measured): for each of 2002 to 2025 without 2021, the table
  rebuilt from the season teams' stored EPAs reproduced every stored team-year and team-event
  value: 154,357 of 154,357. The fill runs the same check before writing each season, and
  then requires the file's `year` to equal the `year` the season's event files under its
  epoch embed (one season event's file read), since a page joins the two.
- **The ship's check**: every season's season figures file and each live season's 11 team
  figures parts are present and decode; for sampled past seasons the table reproduces sampled
  event files' values and `year` equals theirs (past files keep the old fields, so this check
  stays after ship 3). Until ship 2 the declared list marks both families `until_marker`:
  until the fill's marker `state/season_figures_filled` (written once every past season is
  filled and the index names every live season's files) no past season's file is required,
  and a live season's is required once the index names it, so ship 1's own check passes.
  Ship 2's declared list drops the mark, and its step `pages-precondition` checks both
  families before anything changes.

### The page-load measurement

`docs/superpowers/research/2026-12-11-page-load-performance/harness/run.js` with its
`broadband` (40 ms, 50 Mb/s) and `phone` (150 ms, 9 Mb/s, processor four times slower)
profiles, pointed at the page suite's fake site and data address
(`frontend/tests/pages/fakeSite.mjs`, `fakeData.mjs`): two additions, a target address for the
runner (its site and data addresses are written in at four places) and a per-key wait in the
fake data address. The earlier build and the new one over the same fixtures, 7 runs a cell.
It sees added stages and held draws, not the edge. After ship 2 the live harness, edge as
found, a same-day baseline from the same place; an unsettled event from the first event days
of 2027 (the rehearsal's data address cannot serve the earlier build under `left_out`).

## Steps to production and to the rehearsal

- **Ship 1**: the builders; `write_objs`, `render_site_blobs`, `season_lists`; the watcher's
  `render_current` and nightly comparison; the live set; the setting and its guard; the gate
  under `left_out`; the fill job and its Makefile target `fill-season-figures`; the declared
  list (`season_figures/{year}`: current and trailing through the index, past under the epoch,
  pages `event` and `match`; `team_figures/{year}.part={start}`: current and trailing through
  the index, pages `team` and `compare`); the path grammar and both copies' vectors; the
  ship's check; the shared starter contract's vectors for the new live copy; the rehearsal's
  rule 5 reading the season figures live copy through the edge.
- **The fill**: every past season with matches, from the record files' season list
  (`records_publish.seasons()`: 2002 to the season before the trailing one, without 2021),
  plus 2026 if ship 1 comes after Mon 2026-12-28 00:00 PT; before that, window close writes
  2026's. It writes `hist/{epoch}/season_figures/{year}` under the season's current epoch
  where absent (a name no page has read) and records nothing in the index. A season that
  fails its check is named and not written; it is then reprocessed (`make reprocess-year`),
  which advances its epoch and rewrites its files once (2025: 3,803 team-year files, its
  event files and lists) and shows that season's values as today's rule computes them. None
  failed on the copy measured.
- **The setting**: `SEASON_WIDE_FIELDS` in `backend/src/settings.py`, typed; another value is
  `BadSetting`. `rehearsal_problems` refuses `left_out` in a process given none of
  `CLOCK_PLAN`, `CURRENT_SEASON`, `TBA_URL`, so `--check` and the import of `src.constants`
  refuse it in production. `backend/matchday/matchday.env` sets it; `--check watcher` names
  it, so the starter passes it to the watcher's container.
- **Ship 2**: the joins, the co-reading, the head script, intent reads, the team page's read
  of its part.
- **Ship 3**: `_read_event` and `_read_team` without the old fields for live seasons; the
  gate as under `left_out`; the setting, its guard and `matchday.env`'s line removed.

## Figures

### What causes the rewriting as built (measured)

One qualification score (2026mibkn_qm32, Sat 2026-03-21 13:29 PT) changes 2,200 prepared
files: besides the forced set, 1,831 other teams' `team/{n}` and all 342 other event files,
for the fields in "The old fields, and why each". The counts with the teams post-processed
equal the first measurement's (2,200; 1,797; 3,705 against 3,704; 1,908): the `team.norm_epa`
changes fall in files that change anyway today, and stay once the rows leave.

### Counts

| Case (scores) | Today: files, writes, bytes | After: files, writes, bytes | After, by kind |
|---|---|---|---|
| Qualification 2026mibkn_qm32 (1) | 2,200, 2,264, 12.9 MB | 45, 64, 2.7 MB | 7 event, 6 team, 11 + 11 parts, 10 others; index, 4 team part files, 14 live copies |
| Sat 03-21 12:10:00 to 12:10:30 PT (3) | 1,797, 1,861, 12.6 MB | 91, 117, 3.0 MB | 37 event, 18 team |
| Sat 03-21 12:09 to 12:14 PT (22) | 3,705, 3,769, 13.4 MB | 337, 384, 5.1 MB | 166 event, 132 team |
| Week 1, 2026miche_qm25 (1) | 1,908, 1,961, 6.3 MB | 388, 437, 5.9 MB | 343 event, 6 team |

Writes add to the files the index (1), the index's team part files of changed team files, and
the live copies of changed live files, the season figures file's included (counted, not
measured: derived from the changed set and the live set rule). Bytes are the changed files'
compressed sizes.

### A year (estimated)

The watcher design's calendar: 10,955 publishes holding 15,971 scores in weeks 2 to 8; 1,341
holding 2,401 in week 1; writes linear in the score count between the 1- and 22-score cases
(15.2 writes an added score). Weeks 2 to 8: 10,955 × 64 + 5,016 × 15.2 = 0.78 million. Week
1: 1,341 × 437 + 1,060 × 15.2 = 0.60 million. The year: about 1.4 million, against 27.8
million from today's counts. March (week 1 and 45% of weeks 2 to 8): about 0.95 million, at
R2's free million a month, so $0 to about $1. Bytes, the same way: about 30 GB plus 8 GB.

### Upload and the lateness chain (estimated)

Upload time is rounds of parallel puts times the put median (3,674 objects took 19.2 s at
0.14 s, 63 to 65 s at 0.53 to 0.54 s, 32 at a time). 117 objects: one round of 128, 0.14 to
0.54 s; 384: three rounds, 0.4 to 1.6 s; 437: four, 0.6 to 2.2 s; today's 1,861: 15 rounds,
2.1 to 8.1 s. The chain uses the watcher design's links (slow host, slow puts): rendering the
forced set about 2 s (1.1 s measured locally earlier, doubled for a slow host), upload 0.5 s,
index, live copies and purge 7 s as believed there: 61 + 30 + 3.2 + 14.5 + 2 + 0.5 + 7 = 118 s
loaded, 178 s within a visit. Week 1: 61 + 42 + 0.3 + 5 + 37 + 2.2 + 7 = 154 s (render
unchanged, believed: its event files are most of it). The purge list falls from about 56
addresses a cycle to about 20.

## What is not known

- The open case's frequency on the live site.
- Render and upload times at production's speed.
- Whether a past season's stored values change before the fill runs (it checks again).

## New entities & identifiers

- **Grammar**: `year_path.py`'s pattern `^(?:events|team_years|noteworthy_matches)/(\d{4})(?!\d)`
  gains `season_figures` and `team_figures`, mirrored in `frontend/src/api/yearFromPath.ts`;
  the shared vectors gain `season_figures/2026`, `season_figures/2002`,
  `team_figures/2027.part=4000`.
- **Lifecycle**: versions superseded by later publishes are collected after the blob
  collection's grace like any versioned file (one more a publish); a past season's season
  figures file changes only with a reprocess that advances its epoch; the team figures parts
  of a season are no longer named once window close retires it.

## Choices for the owner

- **Choice 1**: a miss's time is in "Edge misses, and the open case". Under (b) each event
  table and the Bubble chart draw first without percentiles, which today happens only for a
  season with none (`colorLevels.ts`), and the normalised EPA column draws empty.
- **Choice 2**: the copy is `get_norm_epa`'s interpolation and `r()`. Under (b) the event page
  reads a 41.5 KB list (measured, 2026) changing every score; under (c) 258 event files keep
  changing with every score (measured).
- **Choice 3** (decided: join only matching files): how it is built is in "Mixed
  publishes". A publish is told by the event file's digest, which the index already names
  and both writers compute alike, so the watcher's files stay equal to the tick's and no
  field is added to event files; the event digests are about 4.3 KB compressed (estimated
  over 343 made-up keys).

## Adversarial review (folded in)

| Finding | What changed |
|---|---|
| H1: `team/{n}` carries `team.norm_epa`, which `post_process` sets every cycle, and the measurement left `post_process` out | measured again with `post_process` and the prune; `team.norm_epa` joined the old fields (no page reads it); the scoring teams' files and team part files are in the forced set; counts, year and cost restated (45 files a score, about 1.4 million writes a year) |
| H2: the Summary view is reached only from the team page, where today the click makes no request | the team page reads the part after its content is drawn; the click reads nothing; the move `team-summary` is in both measurements; no head script route |
| H3: past seasons' and settled events' pages would gain a short-lived file missing at the edge | the season figures file is versioned: under the epoch for past seasons, through the index beside the event file for settled events; window close moves it with its event files |
| H4: the head script had 9 bytes left | the change fits: 1,200 of 1,200 bytes as built, measured, with three savings named; the next byte fails `earlyReads.test.mjs` |
| M1: the companion's freshness was not expressible, and shared settled copies could show another visit's values or a false status line | windows from the held event or the page's data, else fresh; co-reading in one stage; the part settled only after the team page read it; a missing row re-reads the part once |
| M2: the mixed case was not measured and relaxes the requirement | measured in four cases; its own choice (Choice 3) |
| M3: the fill's range | every past season with matches, from the record files' list, without 2021, with 2026 after Mon 2026-12-28 00:00 PT |
| M4: past seasons might fail the fill | the fill's check run on every past season: none fails; the reprocess remedy sized |
| L1: terms used undefined, one check under three names | defined; "the ship's check" throughout |
| L2: marks | today's writes marked derived; sizes marked measured |
| L3: as-built state under "The design" | moved to "Figures" |
| L4: what the contained measurement can see | stated; the live unsettled event comes from 2027's first event days |
| L5: `unitless` kept in event files | stated; the counts measured with it kept |
| L6: week 1's yearly term counted one score a publish | uses 2,401 scores |

## Differences from the code as built

- **Backend**: `src/models/epa/unitless.py`, `src/data/epa/agg.py`, `src/site/season_figures.py`
  (new), `src/site/event.py`, `src/site/team.py`, `src/google/storage.py` (`write_objs`,
  `season_lists`, `render_site_blobs`, `_team_render_set`), `src/google/site_store.py`
  (`desired_live_copies`), `src/watcher/files.py`, `src/watcher/nightly.py`, `src/settings.py`,
  `src/google/year_path.py`, `backend/scripts/make_norm_epa_vectors.py` (new), the fill,
  `backend/matchday/matchday.env`.
- **Tests and data**: `tests/data/prepared_files.json`, `tests/data/year_from_path_vectors.json`,
  `tests/data/norm_epa_vectors.json` (new), `tests/data/watcher_grant_contract.json`, and the
  tests named above.
- **Rig**: `docs/superpowers/rig/deploy/check_prepared.py`, the Makefile, DEPLOY.md (ship 1's
  fill), the rehearsal's rule 5.
- **Frontend**: `src/api/core/seasonFigures.ts`, `src/api/core/seasonFiguresReads.ts`,
  `src/api/core/companions.ts`, `src/api/core/teamFigures.ts`,
  `src/api/seasonFiguresReads.ts`, `src/api/intentPageReads.ts` and `src/api/teamFigures.ts`
  (new), `src/api/core/pageReads.ts`, `src/pagesContent/team/main.tsx`,
  `src/api/core/store.ts`, `src/api/storage.tsx`, `src/api/core/paths.ts`,
  `src/api/earlyReads.ts`, `src/api/event.tsx`, `src/api/match.tsx`, `src/api/team.tsx`,
  `src/pagesContent/team/summaryTabs.tsx`, `src/pagesContent/compare/multiYear.tsx`,
  `src/types/`, `src/api/yearFromPath.ts`.
- **Documents to sweep**: [backend/CLAUDE.md](../../../backend/CLAUDE.md) ("Publishing to R2":
  the live set, the two families), [frontend/CLAUDE.md](../../../frontend/CLAUDE.md) ("Data
  Flow": the joins, co-reading, early reads), the
  [watcher design](2026-12-23-match-day-watcher-design.md) ("The later improvement", "Cost
  through the year") and [its details](2026-12-23-match-day-watcher-design-details.md), and
  [the backlog](../backlog.md), whose item for this change has left it.

## Against the review lenses

- **Identity**: two path families and one setting, in "New entities & identifiers".
- **Single source**: one builder for both writers; the table is the one `agg.py` uses; one row
  builder; the one true copy, the interpolation, is Choice 2, guarded by shared vectors.
- **State and caching**: both families are derived from the season's objects and rebuilt by any
  publish; the companions' freshness follows the files they complete; the mixed case is
  Choice 3. The fill is guarded by the ship's check.
- **Config**: one setting, typed, failing closed, refused outside a rehearsal process,
  removed at ship 3. No secret.
- **Placement**: builders in `src/site/` and `storage.py`, joins in the readers.
- **Succession**: the old fields leave live seasons' files at ship 3, the setting with them.
- **Naming**: "season figures file" and "team figures part" collide with no existing name.
- **Security**: neutral; public data in the public bucket, no new outbound channel.
- **Proportionality**: costs named to the owner: the fill after ship 1, a reprocess of any
  season failing it, the setting for three ships, one guarded copy of ten lines.
