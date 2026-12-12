# Page load performance: adversarial review of the build plan

Reviewed: the [build plan](../2026-12-11-page-load-performance-plan.md) and its
[interface contract](../2026-12-11-page-load-performance-interfaces.md), against the
[decided design](../../research/2026-12-11-page-load-performance/page-load-performance.md)
(Terms, sections 1 to 3), the code on `cph-staging`, the public index at the data address
(read with GET on Fri 2026-12-11 about 16:00 PT) and Cloudflare's documentation of
`_headers` for Workers static assets.

Every defect below was checked against the named file or reading. Figures marked
"derived" follow from the code and were not measured (no event is running).

## Counts used below

Read from `manifest.bin` and its 11 team part files:

| live family | files |
|---|---|
| `team/{n}` | 4,726 (the 8,560 per-team entries include 3,834 `team/{n}/{y}`) |
| `event/{key}`, 2027 | 224 |
| `event/{key}`, 2026 (trailing) | 340 |
| season parts and top-100 files | 11 + 1 (+ 1 trailing top-100 once U1.4 writes it) |
| all live families | about 5,300 |

## Defects, most serious first

### 1. Ship 1's own test gate fails: U1 changes two files the unchanged frontend tests read

- **Where:** plan "Change-over" step 1 (`make test-backend test-frontend test-deploy`
  after merging U1 and U5 only); task U1.6; interface 3.5 and 7.
- **Evidence:** `frontend/tests/fetchers.test.mjs:80` throws `unknown resolve kind` for
  any kind other than `fixed`, `manifest`, `hist`, `team_part`; U1.6 adds kind `live` to
  `backend/tests/data/prepared_files.json`. `frontend/tests/yearFromPath.test.mjs:7-8`
  reads `backend/tests/data/year_from_path_vectors.json`; U1.6 adds
  `icon_sheets/2027/4000 → 2027`, and `frontend/src/api/yearFromPath.ts` has only
  `^icons\/(\d{4})\/`, which does not match. Both frontend fixes are U2's (Ship 2). So
  the frontend suite is red at Ship 1, and the same two JSON files are needed changed by
  U1 and by U2 while they build in parallel.
- **Smallest fix:** move the two JSON edits, the `icon_sheets` pattern in
  `yearFromPath.ts` and the `live` / `older_builds` handling in `fetchers.test.mjs`
  (fake bucket serves the versioned object for kind `live`) into step 0, as
  `freshness_vectors.json` already is. U1 and U2 then both start from them.

### 2. D1: a live copy of `team/{n}` adds up to about 3,800 copies to every in-event refresh

- **Where:** D1, D2, interface 3.1 and 3.3.
- **Evidence:** `team/{n}` holds the current season's `epa_rank`, percentiles,
  `norm_epa` and `unitless_epa` (`backend/src/site/team.py:39-57`), which are season-wide
  figures recomputed each cycle (`backend/src/data/epa/agg.py:134-150`). The owner
  rejected one file per team for exactly this reason (ledger, Fri 12-11 14:45 PT: "most
  of about 3,800 files would change every refresh"). `_team_render_set`
  (`storage.py:264-306`) re-renders every team whose season record changed, so the
  versioned `team/{n}` files are already rewritten on such a refresh; D2 then copies each
  changed one. Worst case per refresh (derived): the events being played (tens), 11
  season parts, 1 top-100 file, and up to about 3,800 `team/{n}` copies. Only changed
  versions are copied, so D2 is correct as a rule; the number is large because of what
  `team/{n}` contains. Change 9 says "bucket reads and writes unchanged"; this is not.
- **Smallest correct set** for requirement 2: the unsettled events, the 11 season parts
  and the top-100 file (tens of copies per refresh).
- **Smallest fix:** this is a trade-off for the owner and belongs in the plan as an open
  choice with its figures: (a) accept up to about 3,800 extra copies per in-event
  refresh; (b) give the team page what it needs from `team/{n}` (team row, list of
  seasons) from a file that does not hold the current season's ranks, so its live copy
  changes only when the team row or a past season does; (c) keep `team/{n}` behind the
  index and accept the slower cold load the spec quotes (600 to 650 ms).

### 3. D2: every new process copies all of about 5,300 live families, changed or not

- **Where:** D2, interface 3.3 ("a new process copies every live family once"), test "a
  new process copies every live family".
- **Evidence:** `live_copies` is process memory. New processes: each
  `make reprocess-year` job (`Makefile:302-309`, a fresh Cloud Run job), so the rebuild's
  24 or 25 jobs make about 130,000 copies of unchanged files; every ship; every new
  service instance (`deploy.sh:271` sets `--min-instances=0`). This is the case the
  owner objected to: files rewritten that did not change.
- **Smallest fix:** keep the record outside the process: one small object (logical path →
  versioned key last copied), written after a successful sync and read once by a new
  process, which then copies only the differences. The one-time backfill happens when
  the object is absent. The same record lets the sync delete copies whose path left the
  index (defect 8).

### 4. `team/{n}` is "fresh" whenever no season part is stored, so past-season team pages ask before drawing on every load

- **Where:** interface 2.3 table (`team/{n}`: "none held → fresh"), 4.5 row
  `/team/{n}/{Y}`, D6, D26.
- **Evidence:** a visitor who opens `/team/254/2024` holds no 2027 season part, so
  `team/254` is fresh: its hint expires after 60 s, and each later load sends
  `live/team/254.bin` and waits for it. The spec makes past-season team pages settled
  (ledger 14:45 PT; 2.2 "a settled page makes no request before content drawn within 4
  hours"). The page uses `team/{n}` there only for the team row and the list of seasons
  (`frontend/src/api/team.tsx:89-98`).
- **Smallest fix:** the caller states the freshness: on a page of any season but the
  current one (and on Compare), `team/{n}` is read as settled
  (`{ kind: "given", windows: [] }`). Add `team-254-2024` to the request-count table:
  cold `live/team/254`, `manifest`, `hist/{e}/team/254/2024`; warm none.

### 5. D13: the Teams first view is wrong when the address carries a filter, and the whole season is still inflated on the main thread

- **Where:** D13, task U3.3 (`teamsRows(top, full, action)`).
- **Evidence:** the Teams page takes `country`, `state` and `district` from the address
  (`frontend/src/pages/teams/index.tsx:44-59`). Under D13 the full season is swapped in
  only at an "action"; a filter present at load is not one, so `/teams?state=CA` shows
  only the Californian teams among the top 100 as if they were the list. The other tabs
  (Bubble Chart, Figures) need the whole season and are not in the action list either.
  Separately, "fetches the full season after content drawn without rendering it" still
  inflates and parses 400 to 624 KiB on the main thread (`storage.tsx:17-20,30`, pako in
  the page's thread) on every Teams visit, which the decision's own reason ("no
  whole-season work on a phone before the visitor asks for it") and requirement 3 rule
  out.
- **Smallest fix:** `teamsRows` takes the load's filters and the open tab: a non-default
  filter in the address waits for the full season and draws once; opening another tab
  counts as needing it. Fetch the full season at the first action that needs it (or
  fetch after content drawn but inflate only then). Add the test "a filter in the
  address draws from the full season".

### 6. D1 moves settled events of live years to fixed addresses: a cost the spec did not account for, decided in the plan

- **Where:** D1 ("every event of a live year ... settled or not").
- **Evidence:** spec change 7: "settled data stays on versioned addresses behind the
  index"; 2.4: a versioned file is read from the bucket once per edge location per
  version, a fixed-address file about once a minute per edge location while read. Under
  D1 the background check of a settled event page revalidates that event's own live
  copy, so bucket reads grow with the number of distinct settled events being read,
  where the spec's design re-checks one shared index. The 340 concluded 2026 events and,
  out of season, all 224 events of 2027 are in this class. Conditional requests still
  work (R2's ETag is the content's MD5, unchanged by a copy of the same bytes; believed).
  The gain is real (one request cold instead of two).
- **Smallest fix:** put it before the owner as an open choice with both costs, or keep
  the spec's rule: a live copy only while the event is unsettled, which also shrinks
  the backfill of defect 3 to tens of files. The page can tell without data: an event
  it holds no copy of is read at the fixed address, falling back to the index (D22
  already exists).

### 7. D18 makes an exception to an owner's ruling inside the plan

- **Where:** D18, Global constraints ("apart from the home page's existing 60-second live
  refresh").
- **Evidence:** the ruling is "no numbers change after a page appears", without
  exception (spec change 5). The home page re-reads every 60 s
  (`frontend/src/pagesContent/home/main.tsx:36,61`) and redraws.
- **Smallest fix:** an open-choice section for the owner (keep the refresh as a
  deliberate live view, or stop it), not a line in the decisions table.

### 8. A failed or interrupted copy leaves a stale live copy with nothing to notice it

- **Where:** interface 3.3 ("retried by the next manifest write"), D22.
- **Evidence:** the index is written before the copies. If a copy fails, or the process
  dies between the two, the live copy stays one version behind until the next manifest
  write, which out of season can be hours away, and a page reading it gets 200 and old
  data: D22 falls back only on a non-200. Copies are also never deleted: after the
  trailing close the 340 `live/event/2026…` copies stay, and an event removed from the
  index keeps answering 200 at its live address.
- **Smallest fix:** with the stored record of defect 3, the sync runs at the start of
  each pipeline tick as well as after a manifest write (it costs one read when nothing
  differs), and deletes copies whose path is no longer a live family.

### 9. Verification gaps

- No request-count row for a past-season team page (defect 4 would have shown there) or
  for a trailing-season page while the trailing window is open; the trailing rule is
  tested only as a pure function.
- Guarantee 2 says the head script is a few hundred bytes; no test bounds
  `earlyScript(...)`'s length.
- The trailing close instant is now a second copy of the backend's rule
  (`backend/src/data/trailing.py`) in `freshness.ts`. The shared vectors hold
  `trailing_close`, but U1.1 lists no backend test that checks `trailing.py` against
  them, so the two can drift.
- `ship_check.py` is extended to check the HTML's `max-age=14400` but not that a
  `/_next/static/` file carries exactly `public, max-age=31536000, immutable`, the one
  observation that shows the detach rule working at Cloudflare.
- The existing assertion at `frontend/tests/hosting.test.mjs:65` expects the
  `Cache-Control` line directly under `/_next/static/*` and fails on the new file; U5.1
  should say it is replaced.
- The three cases are listed as cold, `t0 + 61 s`, then `t0 + 30 s` in one context: the
  clock runs backwards. Say the order (cold, `+30 s`, `+61 s`).

Present and adequate: "no redraw on a fresh page" (`pages/redraw.test.mjs`), a
request-count guard for every other focus scenario and all three cases, no test bound to
a production timer, nothing outside the container.

### 10. Carried build files: the first run and a failed `record` are not specified

- **Where:** interface 6, task U5.2, U5.3 (`ship_check.py`).
- **Evidence:** at Ship 1 the archive and `builds.json` do not exist; `carry` is told to
  fail "with a message naming what is missing", and the ship check to fail when "a file
  of the previous recorded build" is not 200. If `record` fails after a successful
  upload, the live build is unrecorded and the next ship drops its files while browsers
  hold its HTML for 4 hours.
- **Smallest fix:** state that an absent `builds.json` is an empty list; upload the
  build's own files to the archive before the upload to Cloudflare and mark the build
  shipped after it, so a failure between the two only carries a build that never went
  live.

### 11. File ownership gaps

- `frontend/tests/cloudflareHeaders.mjs` (new, U5) is not in interface 7, and U6 commits
  a stub at the same path: an add/add conflict at the rebase, by design. Put the file
  with its final signature in step 0 or in U5's first commit that U6 branches from.
- The files of defect 1 (`prepared_files.json`, `year_from_path_vectors.json`,
  `yearFromPath.ts`, `fetchers.test.mjs`) are needed by U1 and U2 both.
- Otherwise the contract is tight enough: `navbar.tsx` is under `pagesContent/` (U3),
  `CSVLink` is only in `components/Table/InsightsTable.tsx` (U3), and the only importers
  of `api/icons.ts` are `TeamIcon.tsx` and `Bubble.tsx` (U4).

### 12. Smaller points

- D6's "about 8,500 files" is the count of all per-team entries; `team/{n}` files are
  4,726.
- The live-family pattern `^team_years/\d{4}\.limit=100\.metric=epa$` also matches the
  trailing season's top-100 file, which D26 reads through the index: a copy nothing
  reads. Restrict it to the current season or say why not.
- Change-over step 2: "a new year epoch holding its top-100 file and its icon sheets";
  the sheets are at fixed addresses, not under the epoch.
- Nothing removes the `v6_` store entries (two per file, some of 600 KiB) or superseded
  icon sheets. State when each goes.
- `export type Window` in `freshness.ts` hides the browser's own `Window` type in every
  module that imports it; `nextFreshFrom` is the contract's "next unsettled from" under
  another name. Use `UnsettledWindow` and `nextUnsettledFrom`.

## Point 6 of the brief: the `_headers` rule (D19) is valid

Cloudflare's page "Headers" for Workers static assets documents `! Name` as removing a
header set by an earlier rule or by default, says rules apply in file order and that a
header set twice is joined with a comma, and shows the very form of interface 6
(`! Cache-Control` followed by a new `Cache-Control` in the same block) as how one path
takes a different value. Rules in `_headers` replace the default
`public, max-age=0, must-revalidate`. The plan may mark the detach rule "documented, not
yet seen" instead of "believed"; the ship check addition in defect 9 makes it seen.

## Decisions D1 to D28

Defects: D1 (2, 6), D2 (3, 8), D6 (4 and the figure), D13 (5), D18 (7), D25 (12).
D19: valid (above). D4 and the shared vectors: the arithmetic was recomputed and is
right. D3, D5, D7 to D12, D14 to D17, D20 to D24, D26 to D28: checked against the spec,
the three requirements and the rulings; no contradiction found and no mechanism beyond
what the spec needs.

## Change-over

Apart from defect 1, no moment was found at which a page reads a missing file: older
builds read only files that keep being written, a past season's move to a new epoch is
one index write (`year_epoch.py:113-123`), a missing top-100 file does make
`publish_past_year` advance the season (`year_epoch.py:105-106`), and the past-season
order does not matter for safety. Every existing target the plan names is in the
Makefile (`pause-cron`, `resume-cron`, `reprocess-curr-year`, `reprocess-year`,
`update-icons`, `ship`, `ship-check`, `site-route-back`); `check-prepared` and the
`test*` targets are U5's to add. `reprocess-year` pauses and resumes the schedulers
itself and reads `/info`, which does not answer during a rebuild: the plan should name
`SERVICE_R2_MIRROR=r2` for the 24 runs.

## Per-lens dispositions

1. **Identity and entities: finding.** New id grammars (`live/{path}.bin`,
   `team_years/{y}.part={start}`, `icon_sheets/{year}/{start}` and the hashed sheet
   name, the hint key `statbotics.current.v1:`, `v7_`, `site-builds/`) are documented in
   the contract, but there is no "New entities and identifiers" section pointing the
   owner at them. All are derived from durable ids (event key, team number, season); no
   ephemeral id becomes a key.
2. **Single source of knowledge: findings.** The trailing close instant gains a second
   copy without a backend-side guard (defect 9). The unsettled-window rule is mirrored
   in Python and TypeScript with shared vectors on both sides (guarded). The live-family
   rule lives in the backend pattern, `addressFor` and the early-read table; the declared
   list, the rehearsal and "each early read is used" guard them.
3. **State and caching: findings.** `live_copies` in process memory (defect 3); stale
   copy after a failed sync and no deletion (defect 8). The store, the hints and the
   memo are caches that tolerate disagreement, and the plan says why (D7).
4. **Config, secrets, environment: pass.** No new secret or environment variable. The
   archive address should come from the Makefile's bucket variable, not a second
   literal in `site_static.py`.
5. **Layering and placement: pass.** The copies sit in `site_store`, the rule in
   `freshness`, page reads stay behind the reader; no new vendor, nothing crosses the
   tenet's line. The `_headers` behaviour relied on is documented by Cloudflare.
6. **Succession: findings.** `v6_` store entries, superseded icon sheets and orphaned
   live copies have no removal (defects 8, 12). The sunset of `team_to_events` and the
   data-URI icon files is stated with its condition.
7. **Vocabulary: findings.** `Window` and `nextFreshFrom` (defect 12). Three kinds of
   "part" (team part file, season part, icon sheet per part) are each defined once.
8. **Security invariants: pass, security-neutral.** The head script is built from build
   constants only; nothing serialises an object or passes an error through; no secret
   reaches a file; the carried files were already public.
9. **Proportionality: findings.** Live copies for settled events (defect 6) and the
   whole-family backfill (defect 3) are more mechanism than the spec asks for. Costs to
   name to the owner: the `check-prepared` step in the rebuild, the build archive in
   Google's storage, 24 or 25 reprocess jobs, two ships.
