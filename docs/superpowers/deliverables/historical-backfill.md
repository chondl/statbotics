# Historical rebuild — db-less full-history build (2002→present)

Audience: a maintainer (re)building the full FRC history for this deployment.
Since DB retirement Phase 3, **GCS is the store and the pipeline is the only
writer**: a single db-less `reset_all_years` produces every artifact the site
serves — per-year Parquet (what DuckDB serves `/v3` from), per-year `hist/`
site blobs (what historical pages render from), and the current-year
snapshot/blobs/Parquet. There is no database to build or reseed, and the old
DB-reading operator scripts (`backfill_parquet.py`, `backfill_blobs.py`) are
retired — their output now comes from `process_year` itself.

---

## What this produces and why it matters

A deployment that has only the current season is wrong in two ways:

1. **Every team is seeded as a rookie.** Season-start EPA (`epa_start`) is
   regressed from the prior seasons. With no history, every team starts at the
   same rookie constant, so current-season EPAs are systematically off for
   strong and weak teams alike. Db-less, `process_year` seeds each year's EPA
   from the prior 4 years' `team_years` Parquet via DuckDB; if those are
   missing, the cycle records `read-failed` for its season, which the
   failure check (`make failure-check`) reports.
2. **Historical site pages are empty.** `/teams?year=2015`, historical event
   pages, and a team's multi-year history read `hist/{epoch}/…` blobs from the
   bucket that would not exist.

`reset_all_years` (`src/data/main.py`) fixes both in one ordered pass:
2002→CURR_YEAR sequentially (skipping 2021 — no season), so each season's EPA
seeds come from the real prior seasons; each historical year publishes its
Parquet **and** its `hist/` blobs; the current year is processed last and
published after `post_process` (career records, `norm_epa`, `active`,
district all reach GCS).

## Prerequisites

- **TBA API key** (`TBA_AUTH_KEY`). The persistent TBA cache (GCS archives
  under the bucket) makes warm rebuilds cheap and near-zero TBA traffic; a
  genuinely cold cache is thousands of requests (~99 min observed). Pass
  `refresh_tba=true` / `REFRESH_TBA=1` only to force-bypass the cache after
  known upstream corrections.
- **The bucket + write creds.** `GCS_BUCKET` set; ADC with object write. On a
  workstation, mind the quota-project gotcha: if writes 403 with a billing
  error, `export GOOGLE_CLOUD_QUOTA_PROJECT=<bucket project>`.
- **A manifest must already exist.** Historical Parquet publishing
  (`write_parquet`) refuses to invent a fresh `manifest.json` (clobber
  guard). On a **truly fresh bucket**, run one current-year cycle first —
  `curl …/v3/data/reset_curr_year` — which creates the manifest, then run the
  full-history build (it re-publishes the current year, now correctly
  seeded, at the end).
- **No database.** Nothing here touches one: the DB was decommissioned on
  2026-07-27 and the read/write code is gone. GCS is the only store, so the
  bucket prerequisites above are the whole story.

## The build

Pause the schedulers so their manifest writes cannot race the rebuild's, then
trigger `reset_all_years` and resume:

```bash
cd docs/superpowers/rig/deploy
make pause-cron
curl -s --max-time 7200 "https://api-statbotics.iterativerefinement.com/v3/data/reset_all_years"
make resume-cron
```

- The endpoint runs synchronously in-request. Cloud Run **services** cap at
  3600 s: fine on a warm TBA cache (minutes); on a cold cache (~99 min) run
  it as a Cloud Run **job** instead — clone the `reprocess-year` job pattern
  in the [Makefile](../rig/deploy/Makefile) with
  `--args "-c" "import src.db.models, src.data.main as dm; dm.reset_all_years()"`
  and a longer `--task-timeout`. A Cloudflare edge 524 does not stop the
  server-side run; poll `make logs | grep 'Write Storage'`.
- Per year it prints `{year} Write Parquet`, then
  `YEAR EPOCH {year} {unchanged|gap_filled|advanced} epoch={e}` and
  `{year} Write Hist Blobs`; the run ends with the current-year
  `Write Snapshot` / `Write Storage`. While the trailing window is open the
  trailing year (`CURR_YEAR − 1`) is a live year and prints
  `{year} Trailing Publish` instead (no hist blobs).
- **Manifest cadence:** each past year does at most two manifest writes (its
  Parquet, then its year epoch or entry cleanup when either changed). Every
  write carries the manifest precondition and retries on a lost race, so a
  concurrent writer is not erased; still, do not wrap rapid manual manifest
  writers in a tight loop — the manifest carries `Cache-Control: max-age=60`.

### `hist/` blob semantics (immutable; a change moves the year epoch)

Hist blobs are immutable once readers resolve them. A past year resolves
under its **year epoch**, `max(hist_epochs[year] ?? 0, hist_epoch)` from the
manifest, where `hist_epoch` is stamped from `HIST_EPOCH`
(`src/constants.py`). Each year goes through `year_epoch.publish_past_year`,
which compares the rendered pages with the objects under that epoch:
`unchanged` writes nothing; `gap_filled` (no objects yet, e.g. an empty
bucket) writes them under the epoch; `advanced` (any page missing or
different) writes the whole year under `e + 1` and only then records
`hist_epochs[year] = e + 1`. So a rebuild over a populated bucket replaces
exactly the years whose data changed, with no `HIST_EPOCH` bump. Bump
`HIST_EPOCH` only for a renderer change across all years, and to at least
`/info` `HIST_EPOCH_NEXT_MIN` (above `max(hist_epochs)`); the pipeline then
gap-fills every year under `hist/{new_epoch}/…`. Uploads are thread-pooled; a
full-history export is ~150k objects.

### Single-year rebuild

For one changed historical year, prefer the targeted job — same pipeline,
same artifacts, plus the mandatory chained full current-year re-render (team
blobs embed full history):

```bash
make reprocess-year YEAR=2025
```

## Verification checklist

- [ ] Logs show `{year} Write Parquet` + `{year} Write Hist Blobs` for every
      year 2002…CURR_YEAR−1 except 2021, then the current-year publish.
- [ ] `manifest.json` has `parquet/{year}/*.parquet` refs for all years
      (6 tables/year) and a current `hist_epoch`.
- [ ] `make failure-check` prints `failure-check: ok`.
- [ ] A strong team's current-year `epa_start` is not the rookie constant
      (254/1678 seed well above a first-year team).
- [ ] Frontend historical pages render from the bucket: `/teams?year=2015`, a
      2015 event page, team 254's multi-year history with sane `norm_epa`.
- [ ] Summary blobs are **filtered subsets** — don't count
      `team_years/{year}`/`events/{year}` payloads against raw rows
      (`_read_team_years` drops `count==0`, `_read_events` drops INVALID).
- [ ] Smoke suite:

```bash
python3 docs/superpowers/rig/smoke/smoke.py --base-url <api> --data-url <api> \
  --gcs https://storage.googleapis.com --bucket <bucket> --year <CURR_YEAR>
```
