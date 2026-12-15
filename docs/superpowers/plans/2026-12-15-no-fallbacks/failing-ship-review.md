# Review of the failing ship before it is merged

Reviewed Tue 2026-12-15 03:00 PT: branch `build/no-fallbacks-failing` at `8d72c3e`,
the change `git diff origin/cph-staging...HEAD`. Read-only: no file of the tree was
edited and nothing was committed. Nothing outside the container was reached, so
nothing here says what production's buckets hold.

**Verdict: ship as is.** No finding blocks the ship. Findings 1 and 2 should be fixed
soon after: neither can lose or corrupt data, and neither stops updates for good.

Counts: 0 block the ship, 3 fix soon after, 4 minor.

Terms: a **tick** is one call of `GET /v3/site/update_curr_year`; a **probe** is a tick
that reads the snapshots and asks TBA (every tick while an event is within its dates,
hourly otherwise); a **cycle** is the publishing run a probe schedules; a **stop** is an
exception that leaves a tick or a cycle.

What was run: the backend suite (798 passed, 6 s), the frontend unit tests (all
passed; the page tests were not run), `tsc --noEmit` (clean), both fallback guards,
the rig's unit tests (deploy 179, smoke 5, verify 3), `import main` in local mode, and
the experiments named in the findings.

## Findings

### 1. A stop is retried at the next probe, not the next tick: up to 58 minutes later outside events (fix soon after)

`backend/src/data/router.py:439-440` stamps `_last_probe_mono` before the probes run.
When a probe then raises, the stamp stays, so `probe_due` answers false until
`IDLE_PROBE_INTERVAL_S` (3,450 s) has passed, unless an event is within its dates.
Every tick in between answers 200 `{"status": "skipped", "reason": "idle"}`.

This ship turns four conditions that carried on into stops of the tick
(`router.py:253-260`, `283-287`, `367-372`, `441-445`): a failed current-season probe,
a failed trailing probe, a failed chain read and a failed `home.stamp_checked`. In the
live code a failed current-season probe still let the trailing half and the chain run
in the same tick. Now the trailing half (2026: its probe, the bootstrap, window close
on Mon 12-28) and the chain wait for the next probe. The same stamp delays the re-run
of a stopped cycle (rows A1 to A10 of the stop/carry-on list): "the next tick sees the
same change and runs the cycle again" holds only while an event is within its dates.

The code and the documents say otherwise: `router.py:246-247` ("the next tick probes
again"), `router.py:370-371`, `tests/test_trailing_gate.py:327-328` ("the next tick
runs both"), DATA-REFRESH.md lines 60, 135 and 405. No test sees it, because
`tests/conftest.py:57` pins `_probe_due_now` to true for every test.

Evidence, an experiment with the real probe rule
(`/tmp/claude-1000/s/048246113061/scratchpad/review2/test_exp_probe.py`): tick 1 with
`home.stamp_checked` raising answers 500 and schedules nothing; tick 2, with the fault
gone and a trailing bootstrap waiting, answers
`{'status': 'skipped', 'reason': 'idle', 'trailing': None, 'chain': False}`.

It does not block the ship: every stop is still retried whole, at most 58 minutes
later, and the copies and files already published stay. In December no event is
within its dates, so every stop takes the slow path.

Smallest fix: stamp `_last_probe_mono` after `_schedule_trailing_and_chain` returns
(or set it back to `float("-inf")` in the three `except` paths), and have a cycle that
fails clear it too. The test is the experiment above, moved into
`tests/test_trailing_gate.py`.

### 2. One renderer fault can send thousands of Sentry errors in one cycle (fix soon after)

`backend/src/google/storage.py:418-420` (`Rendered.many`) records `render-failed` once
per file with the file's path as subject (`team/{n}`, `event/{key}`,
`team/{n}/{year}`). Each new subject is a Sentry error when first recorded
(`backend/src/failures/__init__.py:442-447`), and `sentry.error` has no cap (only
`route_error` has `SENTRY_ERRORS_PER_DAY`). A full current-season cycle builds every
listed team (`storage.py:561-571`) and every trailing cycle builds every 2026
team-year and event (`render_site_blobs`), so one fault in `_read_team`, `_read_event`
or `_read_team_year` is one error per file in a single cycle, then one log line per
file at every later cycle. In the first deploy the same fault stopped the cycle with
one `run-failed`.

The cost rule (an error when first recorded, log lines for repeats) holds per subject,
so it is kept in the letter and lost in the volume. It needs a renderer fault that
hits many files; one bad event or team is one error, as designed.

Smallest fix: record `render-failed` per kind of file and season (subject `team`,
`event`, or the season), keep the per-file list only in the index's `render_failed`,
and clear the failure when no file of that kind is left in the list. Test: a publish
whose team builder raises for every team sends one event to `sentry_sent`.

### 3. Three `kept` entries name a test that does not reach their handler (fix soon after)

Run under coverage:

- `backend/src/google/snapshot.py:124` (`read_snapshot`, the download handler): the
  named test, `test_snapshot_format.py::test_each_of_the_three_states_gives_its_outcome_at_each_caller`,
  replaces `read_snapshot` itself. `test_snapshot_format.py::test_read_snapshot_absent_and_unreadable`
  reaches it. Fix: name that test in the entry.
- `backend/src/google/site_store.py:626-627` (`sync_live_copies`, the delete
  handler): the named test fails a copy only, and no test fails a delete. Fix: a test
  where `backend.delete` raises, asserting the record keeps the entries and
  `LiveCopiesBehind` is raised.
- `frontend/src/api/core/reader.ts:209` (`probeOnce`'s `.catch`): the named test in
  `fetchers.test.mjs` asserts a non-null address, so the catch's value was not used.
  Fix: a probe whose index read rejects.

### 4. The `unfixed` plus `awaiting` shape is checked for its fields and its count, but points at nothing (minor)

`backend/tests/test_allowed_fallbacks.py:293-316, 330-332`. Experiments on a copy of
the list: an `unfixed` entry without `condition`, without `awaiting`, or with a blank
`condition` fails `test_the_list_is_well_formed`; one more `unfixed` entry fails
`test_counts_equal_their_pins`; a new handler with no `raise` in `backend/src` is
flagged as unlisted. So the shape cannot wave a new fallback through silently. What is
loosened: such an entry has no `decided_in`, so `reference_problems` checks nothing for
it, where the older `unfixed` shape had to name a section that exists. Fix: require an
anchor into [the undecided degradations](undecided-degradations.md) and check it
against that file's headings.

### 5. Entries of `render_failed` for a season that stops being live never leave the index (minor)

`Rendered.apply` (`storage.py:425-430`) removes only the files its own publish built,
and nothing else writes the list (`year_epoch.publish_past_year` does not). A 2026
file listed when the window closes on Mon 12-28 stays listed, is never built again,
and its `render-failed` is never cleared: it leaves the failure check only when its
visibility runs out. Nothing breaks: the current season's publish ignores paths it
does not build. Fix: window close drops the closed season's paths from the list and
clears their failures.

### 6. Window close records a failed index read only as `run-failed` (minor)

`backend/src/data/main.py:823` calls `read_manifest()` bare, where every other
publish path records `read-failed` with `manifest` first (`storage._read_prev_manifest`).
The stop itself is right and nothing is written before it. Fix: call
`storage._read_prev_manifest()` there.

### 7. Three documents disagree with the code (minor)

- `docs/superpowers/rig/RIG.md:165-193` describes the old smoke suite: `--gcs` and
  `--bucket` flags `smoke.py` no longer takes, "all flags default" (two are required
  now), a removed route (`/v3/site/team_years/{year}`). Nothing runs it.
- `docs/superpowers/rig/deploy/DEPLOY.md:100-104` says a trailing cycle between the
  roll and the failure check records the season's failing health checks anew and fails
  the ship. A repeat keeps its first time (`failures/__init__.py:_merge`), so it is
  `standing` and the ship ends ok. The three failing 2026 health checks therefore do
  not fail tonight's ship.
- The "next tick" sentences of finding 1.

## The seven stop conditions with no test

| Row | As coded | Right? | Smallest contained test |
|---|---|---|---|
| A11, `chain_pending_now` | `read-failed manifest` recorded, raised after the trailing publish, the snapshot and the "ok" status; the HTTP chain is not scheduled and `chain_pending` stays for the gate | Yes | `storage.read_manifest` raises on its last call of a trailing cycle; assert the record entry and that `_schedule_reset_curr_year` was not called |
| A11, window close | `ManifestReadError` before anything is written, recorded as `run-failed` only | The stop yes, the record no (finding 6) | `read_manifest` raises in `_close_trailing_year_held`; assert `read-failed` and no status write |
| A12, TBA fault in a full cycle | recorded, raised, nothing published; retried by the gate (snapshot absent, or `chain_pending`) at the next probe | Yes, with finding 1's delay | `fake_tba` answers 500 on the events list in `update_curr_year(partial=False)`; assert no manifest write and the note |
| A15, a health check that raises in a full current cycle | raised inside `process_year`, before `publish_curr_year`: nothing published, at every retry, until the check is fixed | Unchanged by this ship (`invariants.py` is not in the change). It is the one stop that never clears by itself; whether a faulty check should stop a full cycle is the owner's choice | a check that raises in a full cycle; assert no manifest write and `run-failed` |
| A16, the failure record unreadable inside `fail()` | the read in `Run._standing` raises out of `Rendered.many`'s handler, so the cycle stops before its publish; retried whole | Yes: a store failed. Recorded as `run-failed` only | the private fake's `get_tagged` raises during a publish with one failing builder; assert no manifest write |
| A17, some icon files missing | `read-failed` with the first missing path, `LookupError`; the icon job stops | Yes. It clears by itself when the season with the gap is the one being written (every write writes all 11 parts); when the gap is in the season before a live one it needs `make reprocess-year` for that season | 10 of 11 parts in the fake; assert the record entry and the raise |
| A19, icon job's other store calls | raised, `run-failed`, no path | Yes; the path is in the log only | `_read_json` raises in `update_live_icons`; assert `run-failed` and a 500 |
| A22, `stamp_checked` fails | recorded by `home._stored` or `home._write`, raised, the tick answers 500 with nothing scheduled | The stop yes, the retry no (finding 1) | the experiment of finding 1 |

## What was checked, by hunt area

1. **Production stops updating.** Read every changed publish path, the gate and the
   four daily jobs for each condition asked. Found no stop in ordinary operation: TBA
   outages, 404s and 304s still keep the previous decision; a failing health check
   only records; an index without `render_failed`, a copy record without
   `behind_since` and an absent `trailing/status.json` are read as empty; every season
   writes all six tables, so the new `TableMissing` rule does not fire; the preseason
   home page reads 2026 through the retried table read; the lock is released on every
   stop path (`try_hold` is a context manager); table-read retries are 35 s and R2
   calls time out at 5 s and 20 s with 5 tries. Every stop is retried whole, late
   (finding 1); A15 is the exception.
2. **Going back.** The seeing ship carries `render_failed` through `extra`, reads only
   `copies` of the copy record, and reads no unversioned copy. It reads icon files
   from Google, whose copies stop changing at this ship: after going back, "earlier
   season" icons can be days old until the daily job rewrites them, not a failure.
   Nothing in `make ship` deletes anything (`unversioned-delete` is a separate target,
   and it skips `icons/`). The ship check, check-prepared, the failure check and smoke
   call only routes that exist and read only files this ship writes.
3. **Visitor-visible regressions.** Each path has one freshness; the files read with
   their own windows (`team_years/2027`, its top-100 file and parts, both home files)
   are written with `unsettled` by this ship's own publish code, every season part row
   has `event_keys`, and every `events/{year}` has `events`. The stored-copy notice is
   set only in the failed-read branch and the home page is outside the site layout, so
   it cannot show twice or without a failure. Search, Compare and the charts type-check
   and their tests pass.
4. **Removed things still referenced.** None in code, tests, the scheduler's five
   jobs, `deploy.sh`, make targets or settings; only RIG.md (finding 7).
5. **Guards.** No pin dropped, no scope narrowed, no skip added; findings 3 and 4.
6. **Untested stop conditions.** The table above.
7. **Sentry and secrets.** No new call bypasses the failure record; store failures
   record once, after the last try; subjects hold no error text, digest or host;
   the page's notice sends no report. Finding 2.

## Not checkable from the container

- **Whether R2 holds every icon file Google holds.** This ship reads icon files from
  R2 only. If a season before a live one has some of its 11 parts in R2 and not all,
  the daily icon job fails each day until that season is reprocessed; if it has none,
  teams without a new avatar get no inherited icon, with nothing recorded
  (`avatars.py:264-265`, `earlier or {}`, unchanged). A listing of `icons/` in the R2
  bucket against Google's, 11 per season, settles it.
- **Whether a TBA media answer ever names a team other than `frc{number}`.**
  `avatars.py:95-97` now raises on one, which would fail the icon job for that season;
  no recorded answer in `tests/data/tba` has one.
