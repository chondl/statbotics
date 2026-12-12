# Ship 3 review: the fix batch on `build/page-load-3`

Reviewed Fri 12-11 22:51 PT: `git diff 70bca17...build/page-load-3` (commits 70ae8f8,
adb9c5d, b9ff67d, cdef91a, b9e1287). Read against [the plan](../2026-12-11-page-load-performance-plan.md),
[the interfaces](../2026-12-11-page-load-performance-interfaces.md) and the three
`CLAUDE.md` files. Nothing but this file was edited.

Suites on the branch: backend 599 pass (6 s), frontend pass (3 s), deploy 36 pass,
page suite 38 of 38 (70 s). `check_prepared.py` run read-only against production
(the build shipped before this batch): one miss, "3869 of 8527 listed team(s) have none,
e.g. 0, 2, 3, 5, 6, 7, 9, 10, 12, 18", as the batch expects before its first cycle.

## Cause or symptom, per change

| change | verdict |
|---|---|
| 1. Backend, `team/{n}` for every listed team (cdef91a) | Fixes the cause: the file is written, and two guards fail when one is absent. |
| 2. Past-season team page reads `team/{n}/{year}` only (b9e1287) | Not a fallback. `team/{n}` is never drawn from in place of the team-year file; it only classifies a failed read as "no such season" or "missing file". Every branch of `readPastTeamYear` (`frontend/src/api/core/teamYear.ts:98-108`) ends in the drawn file, `not_found` backed by a file that was read, or the status line. The draw-first change of 70ae8f8 is fully replaced. |
| 3. Probe, known settled, hints (adb9c5d) | No symptom hidden. A live copy's 200 always wins and the versioned body is never parsed, so a page cannot draw the versioned data and then the live data, nor the older of the two. A wrong "known settled" costs a stage, not correctness: the event is then read through the current index. |
| 4. Google Analytics removed (b9ff67d) | Complete: no other use in `frontend/src`; the page suite fails on any request to it. |

One place still turns a missing file into "not found" instead of the status line. It is
not in the diff, but it is where this batch's root defect was hidden from the tenet's
guards, so it is defect 1.

## Defects

### 1. A listed team whose `team/{n}` cannot be read shows "Team not found", not the status line (must fix before the ship)

`frontend/src/pagesContent/team/main.tsx:62-70`. When `getTeamYear` answers `not_found`
(for `/team/{n}` of a team with no current-season row, the season part was read and holds
no row), the page reads `team/{n}` to find the last season:

```
const teamResult = await getTeam(team);
const years = teamResult.status === "ok" ? teamResult.data.team_years : [];
```

A `missing` result becomes an empty list, nothing is recorded in `missingByKey`, and
line 85 draws `<NotFound type="Team" />`.

Failure scenario: this is what production shows now for the 3,869 teams. `/team/6631`:
season part read, no row, `team/6631` is in `teams/all` so `readTeam` answers `missing`,
and the page says "Team not found". A missing file was shown as a wrong statement about
the team, no status line, and no test or ship check saw it. After this ship the files
exist, but the same thing happens for any `team/{n}` that fails to load (network error,
a team added by `refresh_teams`' list before its file, a later pipeline defect), and the
guard the tenet relies on stays blind there.

Smallest fix: in that branch, when `teamResult.status === "missing"`, record it as the
key's failure exactly as lines 51-59 do for a missing team-year (status line, retry after
`RETRY_FAILED_MS`); keep "not found" for `not_found` (unlisted team) and for `ok` with no
seasons. One page test: a listed team with no current-season row and no `team/{n}` shows
"Could not load".

### 2. Nothing in the ship writes the 3,869 files, and nothing automatic checks them (must fix before the ship: procedure, not code)

`backend/src/data/router.py:347-369`, `docs/superpowers/rig/deploy/Makefile:520-529`.
The missing `team/{n}` files are written by the first current-year cycle after the
deploy. The gate starts a partial cycle only when its TBA probe sees new data
(`_curr_year_gate`), and with no event within its dates the probe itself runs hourly.
Production had 0 unsettled events at review time. So after `make ship` the files may not
appear for hours or days, and `/team/{n}` of an inactive team keeps failing (as "Team not
found", defect 1) until they do. `make ship-check` does not run `check_prepared.py`
(`check-prepared` is its own target), and `ship_check.py` opens only team 254, so the
ship reports success in that state.

Smallest fix: the ship record for this batch runs `make reprocess-curr-year` after
`make ship` (a full cycle: renders all 8,527, uploads the 3,869 new ones, rewrites the
11 team part files) and then `make check-prepared`, which must report
"8527 listed team(s), 8527 with team/{n}". To follow: have `ship-check` run the
`teams/all` section of `check_prepared.py`, so the tenet's "the ship check fails" holds
for this file.

### 3. An unsettled event is now downloaded twice on most opens (can follow; a trade-off for the owner)

`frontend/src/api/core/reader.ts:176-184`. The versioned request is skipped only when the
live copy has already answered 200 at the moment the index is in hand. When the reader
holds the index (any move inside the site within 60 s of an index read, and every event
of the current-season team page, whose probes start after the index arrived), `index.then`
runs before the live copy can answer, so the versioned file is always requested and its
whole body transferred and thrown away. The plan's request table records this for
`team-254` (`v2/event/2027aaa.{h}` beside `live/event/2027aaa`).

Failure scenario: during a competition week, a visitor moves from the Events page to an
ongoing event, or opens a team page with three events in their windows: each event file
is transferred twice on the same connection, competing with the copy that is drawn. The
case the change speeds up (a settled event the page cannot date) saves one stage; the
case it slows is the busiest page of the season. No wrong data: a correctness review
finds nothing here.

Smallest fix, if the owner prefers bytes over the stage: start the versioned request at
the index only when the live copy has answered non-200, or has not answered within a
short bound taken as a setting; or abort the versioned request (`AbortController`) when
the live copy answers 200.

### 4. A stale stored `team/{n}` can turn a missing team-year file into "not found" (can follow)

`frontend/src/api/team.tsx:46-50`, `frontend/src/api/core/teamYear.ts:105-107`. The
classifying read is `getTeam(team, year)` with `SETTLED`, so a stored copy of any age is
used without a request. A copy stored before the team's first event of the trailing
season lacks that year.

Failure scenario: `team/9999` stored in November; the team plays its first 2026
offseason event in December; `/team/9999/2026` is opened while its team-year file fails
to load. The stored copy has no 2026, so the page answers `not_found` and redirects to
an older season instead of showing the status line. It needs the file failure and the
stale copy together, and the code before this batch gave `not_found` from the stale copy
alone, so this is an improvement that leaves a corner.

Smallest fix: in `readPastTeamYear`, read `team/{n}` for this purpose with a freshness
that forces a current read (`LIVE_LIST`-style `windows: null`), since it runs only on
the failure path.

### 5. Listed teams with no season at all get a `team/{n}` and still show "Team not found" (can follow)

`backend/src/data/teams.py:51-55`, `backend/src/google/storage.py:472-478`. `prune_teams`
keeps a team with no team events when its `rookie_year` is null, so `teams/all` lists
teams such as 0, 12 and 1074 (the public API gives 89 listed teams with no
`last_active_year`, most of them 2027 rookies; `/v3/team/0` has no rookie year and no
record). They now get a `team/{n}` with an empty `team_years`. Their page reads it, finds
no last season and draws "Team not found" although the team is in the search list.
Correct by the letter (the file was read), and no worse than before; the choice is to
drop such teams from `teams/all` or to draw an empty team page.

### 6. `received()` in the page suite's fake leaves its failure timer running (can follow)

`frontend/tests/pages/fakeData.mjs:134-145`. The 5 s timer is never cleared when the
request arrives. It does not set any test's length and cannot fail a passing test (it
checks `waiters.includes(w)`), but it keeps the process alive up to 5 s if it is ever
the last thing in a file. Fix: `clearTimeout` in `resolve`.

## What was checked and found sound

- **Per-cycle cost once every file exists.** `_team_render_set` adds one set
  comprehension over the listed teams against the manifest already in memory
  (`storage.py:291`): no object read or write. With `unpublished` empty and nothing
  changed, `render_nums` is empty and the all-years read is skipped as before.
- **Full cycle.** 8,527 renders instead of 4,726 from the all-years rows the cycle
  already reads; `plan_uploads` uploads only digests that differ, so a later full cycle
  writes none of the inactive teams' files. Memory grows by the compressed blobs held
  in `rendered` (a few KB each).
- **First cycle after the ship.** About 3,869 versioned uploads to Google, the same to
  R2, and the unversioned Google copies, on 32 workers; the earlier ship's first full
  cycle wrote 4,726 the same way. Uploads come before `manifest.json`, the team parts
  and `manifest.bin`, and a failed R2 write raises before any index: a failure half-way
  leaves no index naming a file that does not exist. It is not resumable by file (the
  next cycle uploads all of them again), which is safe and costs only time.
- **An inactive team's record** is built by the same `_read_team` from the same
  all-years rows as an active team's; the test reads back its years.
- **Probe.** `await live` precedes any use of the versioned response
  (`reader.ts:185-186`), so a late 200 still wins and the page draws once. A 200 whose
  body cannot be read goes on through the index. Both branches of `versioned` are
  caught; no unhandled rejection.
- **Known settled.** Learned only from copies the page draws; windows are UTC
  milliseconds, so there is no time-zone edge; a season's windows are keyed by the
  event key's year, and windows of one season say nothing of another (tested). An
  event added after the held windows were written is read through the index, which
  returns the current file, and its own dates then govern.
- **Early reads and hints.** Each early read is still taken once, by URL, by the
  reader's `no-cache` request; `readProbe` takes the live copy and the index the head
  script sent. The hint written by the unchanged-address check and by `rehint` is a
  time, judged like the record's; a hint that is too generous only costs an early read,
  since the read function never trusts it alone. The page suite asserts no early read
  is dropped untaken in every case.
- **The flaky row.** The row of adb9c5d that let `team/254` fall either side of content
  drawn is gone with b9e1287: the page no longer sends that request, so no race in
  product code is hidden. The rows are exact lists again.
- **Tests.** No real timer sets a test's length, no outside request, no guard
  weakened; the rehearsal now resolves `team/{n}` for every team the published
  `teams/all` lists, which is stricter than before.
