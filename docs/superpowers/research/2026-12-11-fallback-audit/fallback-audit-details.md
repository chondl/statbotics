# Fallback audit: hits ruled out

Companion to [the fallback audit](fallback-audit.md), which defines the terms used here. Each
line is a hit of the word search, or a place read while following a main flow, that was read
and judged not to be a fallback that masks a defect, a designed degradation or a change-over
shim. Line numbers are those of `cph-staging` at `70bca17`.

## Method

- Added lines only: `git diff -U0 a2cea55 cph-staging` split into the frontend, the backend, the
  tests and the rig, each added line with its file and line number, then searched for the words
  in the brief (fallback, legacy, workaround, temporary, for now, best effort, graceful,
  tolerate, silent, shim, compat, alias, retry, `except`, `catch`, `?? []`, `|| []`, `?? {}`,
  `.get(`, `fail_gracefully`, skip, xfail, todo).
- Read end to end without searching: the page data layer (`frontend/src/api/**`), the
  current-season publish (`storage.py` `write_objs_storage`), the cycle entry points in
  `src/data/main.py`, the gate in `src/data/router.py`, `site_store.py`'s mirror writes and
  live-copy sync, the ship check, check-prepared and the `ship` and check targets of the
  Makefile.
- Each candidate was compared with upstream's file at `a2cea55` where upstream had one.

## Frontend

- `frontend/src/api/core/reader.ts:64-72` `getJson` returns null on any error: every caller turns
  null into `missing`, which pages show as the status line. Visible.
- `frontend/src/api/core/reader.ts:151` `resolve` catches to null: used only by the background
  check, which then reads the file again.
- `frontend/src/api/core/reader.ts:159-180` a failed prefetch is ignored: a prefetch only warms
  the browser's cache; the real read follows.
- `frontend/src/api/core/store.ts:120-149` store and hint read or write failures are ignored: the
  store is a cache; the network read still happens.
- `frontend/src/api/core/store.ts:185-187` a thrown network read becomes `missing`: shown as the
  status line.
- `frontend/src/api/core/paths.ts:96-103` `unlistedIsNotFound`: an address absent from
  `teams/all` or `events/all` is "not found"; a listed one stays `missing` (status line). Not a
  fallback; it is what makes M32 visible.
- `frontend/src/api/core/paths.ts:112` `team_years ?? []`: an absent list means the team has no
  such season, answered as "not found".
- `frontend/src/api/core/teamYear.ts:67,74` `event_keys ?? []`: a team with no events this
  season has an empty list in the season part.
- `frontend/src/api/earlyReads.ts:109-114` the head script's `try/catch`: an early read that
  fails is simply not taken; the reader asks again.
- `frontend/src/api/storage.tsx:64-70,129-150` localStorage and image probes return null or
  false: hints are optional; an image that fails draws the placeholder (D3).
- `frontend/src/pages/404.tsx`, `frontend/src/pagesContent/shared/notFoundTarget.ts`: a one-word
  address shaped like a team, event or match key goes to that page; anything else stays on
  "Page not found". A feature, not a cover for a missing page.
- `frontend/src/pagesContent/team/main.tsx:62-71,82-90` the "not found" year sends the visitor
  to the team's last active season, and the previous season's data is shown while the new one
  loads: both are upstream behaviour at `a2cea55`, ported.
- `frontend/src/pagesContent/event/[event_id]/simEpa.ts:19-21` `stats.start || total_points || 0`
  and `worker.ts:122,278,531`: upstream's rule at `a2cea55` (worker lines 121-122), moved.
- `frontend/src/components/matchRow.ts:67` `red_win_prob ?? 0.5` and
  `frontend/src/pagesContent/event/[event_id]/alliances.tsx:175-177` `?? 0`: display defaults for a
  match without a prediction or an alliance seat not yet filled; not checked whether prepared
  files ever lack a prediction for a played match.
- `frontend/src/dates/beingPlayed.ts:29-36` returns null without a usable time zone, and the
  caller uses the documented UTC window (contract 5.3). Designed; the malformed-zone case is M27.
- `frontend/src/help/route.ts:7-13` `fallback` is the year shown by help on pages without one.
- `frontend/src/home/homeLogic.ts:267,285,319,368-370` defaults for an event with no live data
  yet (before its schedule is posted). Expected states.
- `frontend/src/pagesContent/home/*.tsx` `?? ""` and `?? null`: display of absent names and
  records.
- `frontend/src/pagesContent/shared/tabsLogic.ts:7-11`, `tabs.tsx:161` tab aliases
  (`elim-matches`): old links to a renamed tab keep working. No data involved.
- `frontend/src/pages/teams/index.tsx:38-39` prefetch catch: warming only.
- `frontend/src/home/follow.ts:54,64`, `frontend/src/home/useFollow.ts:23`,
  `frontend/src/components/TeamIcon.tsx:128` localStorage catches: settings only.
- `frontend/src/utils.tsx:84` TBA photo helper catch: a team photo from TBA, third party.
- `frontend/wrangler.toml:5` `compatibility_date` is a Cloudflare setting, not a shim.

## Backend

- `backend/main.py:84-91,105-108` `/info` catches its own reads: `/info` must answer while
  storage is down; the fields read null. (Its weakness is P2 in the audit.)
- `backend/src/utils/decorators.py` `async_fail_gracefully_singular` and `_plural`: upstream; they
  log and answer 500 with `{}` or `[]`. The status code makes failures visible. The mirror added
  one use, `backend/src/site/team.py:67`, on a route pages no longer read (C10).
- `backend/src/google/storage.py:130-175` `read_manifest` and its pinned read: absent and
  unreadable are told apart, and unreadable raises `ManifestReadError`. The opposite of a
  fallback.
- `backend/src/google/storage.py:206` `PreconditionFailed` retry: a bounded retry of a conditional
  write, counted in `MANIFEST_CONFLICTS`, then raised.
- `backend/src/google/site_store.py:310-340` `_put`, `mirror_put`, `mirror_delete`: wrap any
  failure in `MirrorWriteError` and raise before any index is written.
- `backend/src/google/site_store.py:180-187` R2 client with 5 tries and short timeouts: bounded,
  then raised.
- `backend/src/google/site_store.py:478-482` `RecordConflict` on the copy record: the losing
  sync marks what it touched as unknown, so the next sync redoes it. Correct handling of a race.
- `backend/src/google/parquet.py:75` a missing Parquet manifest is created: the first write of an
  empty bucket.
- `backend/src/data/main.py:383-401` a partial cycle without a readable snapshot is skipped, not
  run from empty data: a refusal, not a fallback (its flag is in P2).
- `backend/src/data/main.py:445-465` the full cycle skips publishing when the all-seasons read
  fails (`PUBLISH_SKIPPED`): a refusal; its flag is in P2.
- `backend/src/data/epa/calc.py:47-56` records a team event's EPA when it has played no match:
  the model's rule for teams before their first match, now inside the event's sandbox.
- `backend/src/data/invariants.py:99-124` an invariant that raises is recorded as a failure
  named `{function}_error`: visible (apart from P2).
- `backend/src/db_duckdb/main.py:392-405` an empty team-event glob raises rather than answering
  "no teams": the opposite of a fallback.
- `backend/src/tba/cache.py:97-118` an unknown cache key family goes to the global archive with a
  warning; tested (`test_unknown_key_falls_back_to_global`). Only affects which archive stores a
  cached answer.
- `backend/src/tba/cache.py:124-130,203-206` unparseable stored timestamps or cursor read as
  "none": the cursor then restarts; tested in `test_tba_sweep.py` ("restart on garbage").
- `backend/src/tba/cache.py:380-395` a failed archive upload stays dirty for the next cycle; logged.
- `backend/src/tba/read_tba.py:106-111` `_in_probe_window` treats unreadable dates as outside the
  window: the event is then probed on its tier, not fresh. Cost only.
- `backend/src/tba/read_tba.py:556-583` an unparseable pick inside an alliance is skipped: the
  alliance shape itself is validated and raises `UnreadableAlliances` (D7).
- `backend/src/tba/utils.py:31` an `OSError` writing the local pickle is reported to the caller
  (the sweep counts it as an error).
- `backend/src/site/freshness.py:31` unreadable event dates give no window: the same rule as
  the frontend's; the event gets no live copy and is read through the index.
- `backend/scripts/copy_gcs_to_r2.py:130-160` the one-off copy keeps going past failed objects,
  reports them and refuses to write the index. Visible.
- `backend/scripts/make_location_tables.py:156` an answer of an unknown shape raises
  `ShapeError`; nothing is written.

## Rig and tests

- `docs/superpowers/rig/deploy/Makefile:271-278` reads `/info` `R2_MIRROR` and refuses when it
  cannot, unless stated by hand: the opposite of a fallback.
- `docs/superpowers/rig/deploy/Makefile:302,311,351-362` deleting an old job and pausing or
  resuming schedulers ignore errors: housekeeping around a job, where "already gone" is normal.
- `docs/superpowers/rig/deploy/check_prepared.py:59-60` "nothing answered" is status 0, reported
  as a miss.
- `docs/superpowers/rig/deploy/check_prepared.py:166-168` a sheet index with no teams is not
  asked for its sheet: an empty part still names an image, but checking it adds nothing.
- Tests: no `pytest.skip`, `xfail`, `it.skip` or `.todo` in `backend/tests` or `frontend/tests`.
  The `pytest.approx` uses compare floats from probability sums and TBA's rounded ranking
  scores, with stated tolerances. The allow lists in `frontend/tests/guards.test.mjs:50-97` are
  the tenet's own exceptions, each named.

## Upstream fallbacks (present at the fork point)

- `backend/src/utils/decorators.py` swallow every exception in an API or site route into a 500
  with an empty body; the log keeps the traceback.
- `backend/src/tba/read_tba.py` `get_event_rankings`'s outer `except Exception: pass` returns
  whatever was parsed (the mirror made it per row, M16).
- `frontend/src/pagesContent/event/[event_id]/worker.ts` uses `|| 0` for a team's EPA when both
  its start and its current EPA are zero or absent.
- `backend/src/tba/main.py` at `a2cea55` sent the key written in the source; the mirror kept it
  as the fallback of M7.
