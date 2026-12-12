# Ship 1 review: backend (U1) and hosting and deploy tooling (U5)

Reviewed: `git diff cph-staging...build/page-load` in the worktree `.worktrees/page-load`
(42 files), on Fri 2026-12-11 (Pacific). Suites run in that worktree: `make test-backend`
591 passed in 8 s, `make test-deploy` 30 passed in under 1 s. `make test-frontend` was not
run. Production was read with GET only.

One defect must be fixed before Ship 1. Five can follow. Paths below are relative to the
worktree.

## 1. Must fix before Ship 1: `site_static.py` cannot archive files whose names hold square brackets

**Where.** `docs/superpowers/rig/deploy/site_static.py:208-226` (`GcsArchive.upload`,
`download`, `remove`), reached from `stage` (line 111) and `shipped` (line 133), which
`ship-site` in the deploy Makefile runs.

**What is wrong.** Each file is passed to `gcloud storage cp` or `rm` by name.
`gcloud storage` reads `[...]` in any path, local or `gs://`, as a wildcard character
class. The export always holds such names:

```
_next/static/chunks/pages/team/[team]-9455c2837932eabc.js
_next/static/chunks/pages/team/[team]/[year]-755285a81ca89f31.js
_next/static/chunks/pages/event/[event_id]-12601f72f4a8a295.js
_next/static/chunks/pages/match/[match_id]-8b8902c42fbefd85.js
```

(listed from the export in `/repos/popcornpenguins/statbotics/frontend/out`).

**Verified.** With the installed Google Cloud SDK 584.0.0, a file created as
`.../src/team/[team]-9455.js` and copied by that name:

```
ERROR: (gcloud.storage.cp) The following URLs matched no objects or files:
/tmp/.../gc/src/team/[team]-9455.js      exit=1
```

**Failure scenario.** The first `make ship` with an empty archive: `build` and `deploy`
roll the backend, `export-site` builds, `stage` lists the archive (empty), calls `upload`
for every own file, the `cp` for the folder `chunks/pages/team` fails, `_ok` exits 1,
`ship-site` stops before `wrangler deploy`. Result: the backend is on the new build, the
site stays on the old build, `make ship` fails, and the archive holds part of the files
with no `builds.json`. Nothing on the live site breaks, but Ship 1 cannot complete. The
same names break `download` at Ship 2 (carrying Ship 1's files) and `remove` at a later
`shipped`, where `builds.json` is already rewritten when the `rm` fails.

**Why the tests pass.** `test_site_static.py` uses `DictArchive` for `stage` and
`shipped`, and its one `GcsArchive` copy test uses `chunks/a.js` and `css/x.css` against
a fake command runner. No test holds a bracketed name and nothing runs real `gcloud`.

**Smallest fix.** Keep bracketed names off every `gcloud` command line:

- store each archive object under a bracket-free name (for example
  `urllib.parse.quote(path, safe="/")`), keeping the real paths in `builds.json`;
- upload from a temporary directory tree that holds the files under those encoded names,
  with one recursive copy (`gcloud storage cp -r` or `rsync -r`), and decode on download;
- `rm` then only ever names encoded objects.

Escaping alone is not enough: `[[]team]` does resolve a local source (verified: gcloud
got past matching and named the literal file), but the destination folder
`.../team/[team]/` is itself a bracketed URL. Add a test with a path like
`chunks/pages/team/[team]/[year]-x.js`, and run the three commands once against a
scratch prefix of the real bucket before the ship (a calibration run: the fake command
runner's behaviour on these names is believed, not seen).

## 2. Can follow: a build that went live but was not marked shipped is not carried

**Where.** `site_static.py:49-60` (`retained`), `shipped` (line 133), the `ship-site`
recipe in `docs/superpowers/rig/deploy/Makefile`.

**Scenario.** `wrangler deploy` succeeds and `site_static.py shipped` then fails (a
`gcloud` error, or defect 1's `rm`). The build S is live and recorded as staged; `make
ship` exits non-zero after everything is live. The natural response, `make ship` again,
makes a new build id N. In `stage`, S is no longer the newest entry, so `retained` drops
it and its files are not carried, although browsers that loaded pages in between hold
S's HTML for 4 hours. Those pages ask for `/_next/static/S/_buildManifest.js` and get a
404, which (see defect 4) is sent `immutable` for a year. The plan's D20 says a failure
between the two steps "leaves at most a staged build that never went live"; that holds
only when the upload is the step that failed.

**Smallest fix.** In `retained`, keep every staged build newer than the latest shipped
build, not only the newest entry; they are dropped by the rule already there once a
later build ships. Before Ship 2, at least add to DEPLOY.md §10: after a `shipped`
failure, rerun `site_static.py shipped` on the same `out`, not `make ship`.

## 3. Can follow: the R2 client has no timeouts, and the gate now calls R2 on every tick from the event loop

**Where.** `backend/src/data/router.py:291-306,323` (`_sync_live_copies` in the
`async def` gate); `backend/src/google/site_store.py:174-184` (boto3 `Config` with
`max_attempts: 5` and default 60 s connect and read timeouts).

**Scenario.** Before this change an idle tick "answers without reading anything". Now
every tick, idle or not, reads `manifest.json` (128 KB stored), one or two
`events/{year}` files and `live/_record.bin`, synchronously on the single worker's event
loop. In normal running this is well under a second. If R2 stops answering, the record
read alone can hold the event loop for up to 5 attempts of 60 s, every five minutes, and
the public API does not answer in that time. Before, an R2 outage delayed publishes only.

**Smallest fix.** Add `connect_timeout=5, read_timeout=20` to the `Config`; or run
`_sync_live_copies` through `run_in_threadpool` (the lock's held region still never
awaits).

## 4. Can follow: 404 answers take the `_headers` lifetimes

**Where.** `frontend/public/_headers`; not modelled in
`frontend/tests/cloudflareHeaders.mjs` or checked by `ship_check.py`.

**Verified in production** (current `_headers`):
`GET /_next/static/chunks/nonexistent-review.js` answers 404 with
`cache-control: public, max-age=31536000, immutable`. So `_headers` rules apply to 404
answers.

**Consequence of the new `/*` rule.** Every 404 on the site (a mistyped address, an
address a later build adds) is kept by the browser for 4 hours instead of being
revalidated. The year-long 404 under `/_next/static/*` already exists today; carried
build files make it rarer, and defect 2 is the case where it still bites. No page that
must stay fresh was found under the 4-hour rule: the export has no `/_next/data`, and
the only JSON is `/data/colos.json`.

**Smallest fix.** None needed for Ship 1. Later: add a 404 case to the header model and
to the ship check so the behaviour is recorded as seen.

## 5. Can follow: a sync that holds an older index can put an older version over a live copy for one tick

**Where.** `backend/src/google/site_store.py:509-572` (`sync_live_copies`);
`router.py:301-306`.

**Scenario.** Two processes (the service and a reprocess job whose chained current-year
re-render publishes). The gate reads the index M1, the job then publishes M2 and syncs
completely (live copy and record at v2), and the gate then reads the record. The gate
sees v2 against its v1, copies v1 over the live copy and records v1; the conditional
write succeeds because the record was read after the job wrote it. The live copy is one
version behind until the next sync with the current index, at most one five-minute tick.
The conditional write covers the cases in `test_live_copies.py`; it does not cover an
index read before the record. Nothing reads live copies until Ship 2.

**Smallest fix.** In `_sync_live_copies`, read the record before the index (pass the
record and its ETag into `sync_live_copies`), so an index older than the record always
loses the conditional write.

## 6. Can follow: a season left with some of its sheets is not repaired by the daily job

**Where.** `backend/src/google/icons.py:195-208` (`sheets_for_seasons_without` compares
seasons, not team parts); `backend/src/data/avatars.py:338-357` (`write_past_icons`
never raises).

**Scenario.** During a past season's reprocess job, `write_sheets` fails at part 5000
(an R2 error). `write_past_icons` logs `ICONS FAIL` and the job exits 0. The season has
5 of 11 sheet indexes, so the daily job counts it as having sheets and skips it, and
nothing else reprocesses a past season. `make check-prepared` does report the 6 missing
indexes, so this is caught before Ship 2 if that step is run.

**Smallest fix.** Compare `(year, start)` pairs in `sheets_for_seasons_without`.

## Checked and found sound

- **Old frontend and public API (focus 1).** Every file the old pages read keeps its
  name and layout; `unsettled`, the season parts and the top-100 files are additions.
  New `blobs` entries resolve through `year_from_path` and are removed at the trailing
  bootstrap. A past season's epoch moves only in one index write after a complete upload
  (`year_epoch.publish_past_year`); old-epoch objects are never deleted
  (`gc_versioned_blobs` lists `v2/` only). No lister or deleter touches `live/` or
  `icon_sheets/` other than their own code.
- **Live-copy sync (focus 2).** Deletes name only `live/{path}.bin` for paths in the
  copy record. An unchanged set costs reads only and no write; an empty desired set with
  no record writes nothing. A 412 is retried at most 5 times and marks touched paths
  `unknown`, which converges at the next sync. boto3 1.38.46 accepts `IfMatch` and
  `IfNoneMatch` on `PutObject`. A sync failure never fails an index write or the gate.
  If R2 ignored the conditional header, the worst case is defect 5's shape: a copy one
  version behind until its file next changes.
- **Hot path (focus 3).** A refresh adds 11 rendered files and one sync; no new path
  can raise into `update_manifest` or the gate.
- **Past seasons (focus 4).** The sheet index and top-100 shapes match interface 3.1. A
  reprocess interrupted at any point leaves the old epoch serving.
- **Tests (focus 6).** No test waits on a real timer or reaches outside the container;
  the declared-list, rehearsal, import and fetch guards are extended, not weakened.
