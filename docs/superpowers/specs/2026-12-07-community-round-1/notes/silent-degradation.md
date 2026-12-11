# Silent degradation: how the mirror came to serve slow and stale data unnoticed

> **Superseded in part on Thu 12-10.** The owner set the rule that pages read only static
> files served by Cloudflare, with no fallback to the server. The account of how the files
> went missing stands. Of "What to change", C2, C3 and C5 remain as item 17; C1 and C6
> became guards of item 16; C4 (the fallback count) is dropped with the fallback. See the
> spec's [item 16](../../2026-12-07-community-round-1-design.md#16-pages-read-only-static-files).

Investigation of Tue 2026-12-08, 00:47 to 01:05 PT. Read-only: GET and HEAD requests
to the live site, read-only `gcloud logging read` on the backend's logs, and git
history. Nothing was changed or deployed.

## Terms

Each term below has exactly this meaning in this document.

- **Prepared file**: a compressed JSON file the pipeline writes to the bucket so that a
  page can read it in place of a site API call. The code calls these "site blobs".
  The six kinds that matter here:
  - **team list file** `team_years/{y}`;
  - **top-100 file** `team_years/{y}.limit=100.metric=epa`;
  - **event list file** `events/{y}`;
  - **Noteworthy file** `noteworthy_matches/{y}`;
  - **event file** `event/{key}`;
  - **team-season file** `team/{n}/{y}`.
- **Site API**: the backend's `/v3/site/…` routes, served by the one backend process
  (Cloud Run `statbotics-api`), from Parquet through DuckDB.
- **Fallback**: the frontend reads the site API because its prepared-file request failed,
  or because it never asked the bucket (`fetchAndStore`,
  [storage.tsx:146-170](../../../../../frontend/src/api/storage.tsx)).
- **Current year**: `CURR_YEAR`, 2027 since the rollover of Thu 2026-11-05.
- **Trailing year**: `CURR_YEAR − 1` (2026) while the trailing window is open, until
  Mon 2026-12-28 00:00 PT. Its prepared files are listed in the manifest.
- **Past year**: any earlier year. Its prepared files live under `hist/{e}/`.
- **Epoch**: the `e` in `hist/{e}/…` that a past year is read from:
  `max(hist_epochs[year] ?? 0, hist_epoch)` from the manifest. Today `hist_epoch` is 2,
  and 2009 to 2016 are at 3.
- **Pipeline cycle**: one run of `process_year` and its publish (current-year cycle,
  trailing cycle, past-year reprocess or the chained current-year re-render).

## Short answer

- **How.** Thu 07-09: the Teams page began asking the bucket for every year's top-100
  file, which no code writes for a past year. Thu 07-30: the epoch went from 1 to 2 on
  the belief that the sweep refills every year; it never refilled 2017 to 2024 and
  cannot. Tue 11-24: the trailing-year design removed the 2026 top-100 and Noteworthy
  files on purpose. The frontend never reads past Noteworthy or event list files.
- **Why unseen.** The fallback is silent and its data correct. It is slow only while
  the one backend process runs a pipeline cycle: 0.5 s idle, 30 to 75 s busy (hence
  30 s versus 1.8 s). No list says which prepared files must exist. Checks cover only
  the current year, 2027, which has no matches. Tests assert two of the gaps. Nothing
  alerts: the project has no alert policy.
- **Change.** Declare the prepared files per kind of year and check them in tests,
  at publish and after each ship; rehearse the rollover in tests; assert data
  invariants each cycle; count fallbacks in `/info`; add one email alert path.

## How the past-year files went missing

### Timeline

All times Pacific. "Last-Modified" is the bucket's header, read on Tue 12-08.

| When (PT) | What | Evidence |
|---|---|---|
| Thu 2026-07-09 21:59 | Bucket-first serving. The Teams page reads the bucket for every year, top-100 file included. The one-off backfill writes four kinds per past year: team list, event list, event and team-season files. No top-100 or Noteworthy file | `032db39` (`teams.tsx` flag `year === CURR_YEAR` to `true`); `f2f09cd` `backfill_blobs.py`; spec [2026-07-09 §3.2 B](../../2026-07-09-epa-consistency-and-bucket-first-serving-spec.md) line 143. Merged straight to staging Fri 07-10 13:35 (`97ebf32`); PR #2 closed unmerged, PR #18 still open |
| Fri 2026-07-10 11:00 | Past years written under `hist/1/` | `hist/1/team_years/2019` Last-Modified Fri 07-10 11:00 |
| Tue 2026-07-21 08:57 | The pipeline writes past-year files itself, the same four kinds | PR #37, `2bcd7af`; today `render_site_blobs`, [storage.py:533-609](../../../../../backend/src/google/storage.py) |
| Tue 2026-07-21 | The verification run sees `2026kylou` "Ongoing" eleven days after it ended and files it as a "stale status artifact" | [verification-results.md](../../../rig/verify/verification-results.md) line 63 |
| Thu 2026-07-30 11:55 | Epoch raised from 1 to 2 so that 2025 shows offseason events. The commit says "the daily TBA sweep refills them one year per run". 2025 is refilled at 12:07 | PR #63, `3a88096`; `hist/2/team_years/2025` Last-Modified Thu 07-30 12:07 |
| Mon 2026-08-03 16:16 to 16:32 | 2002 to 2016 written under `hist/2/`, one year a minute or so. 2017 to 2024 never are | Last-Modified of `hist/2/events/{2002…2008}` and `hist/2/team_years/2016`. No record of what ran |
| Thu 2026-11-05 23:22 | Rollover to 2027. The last 2026 current-year cycle had written the 2026 top-100 and Noteworthy files | PR #72, `ce353e0`; unversioned `team_years/2026.limit=100.metric=epa` Last-Modified Thu 11-05 21:35 |
| Tue 2026-11-24 12:21 | Trailing year. Its first trailing cycle removes the 2026 top-100 and Noteworthy entries: "those resolve to a hist 404 and fall back to the site API". A test asserts the removal. The same day the docs correct the sweep claim, and record the 2017 to 2024 gap in prose | PR #74 spec lines 230-233; PR #75; [test_trailing_cycle.py:269-290](../../../../../backend/tests/test_trailing_cycle.py); `28484ff`, `69be0ec`; [backend/CLAUDE.md:179-185](../../../../../backend/CLAUDE.md); [constants.py:27-39](../../../../../backend/src/constants.py) |
| Tue 11-24 21:30 to Tue 12-01 21:31 | The sweep moves 2009 to 2016 to epoch 3, one year a night, each because TBA answered 200 | Logs: `TBA sweep: 2009 changed (1 paths)` … `YEAR EPOCH 2016 advanced epoch=3` |
| Wed 12-02 21:30 to Mon 12-07 21:30 | The sweep skips 2017, 2018, 2019, 2020, 2022 and 2023 | Logs: `TBA sweep: no manifest for 2017 (cold); skipping`, and so on; [sweep.py:76-80](../../../../../backend/src/data/sweep.py) |
| Mon 12-07 23:58 | A designer's browser waits 75 s and 46 s for the 2025 top-100 fallback; curl waits 29 s for the full 2025 team list | Backend request log, 07:58:54 to 07:59:46 UTC Tue 12-08 |

### What exists today, by kind and year

Recorded HEAD requests, Tue 12-08 00:47 to 00:52 PT. "Resolved" is the path the frontend
would request; 404 means a fallback.

| Year (kind) | Epoch | Team list | Top-100 | Event list | Noteworthy | Event file | Team-season |
|---|---|---|---|---|---|---|---|
| 2002 to 2008 (past) | 2 | 200 | 404 | 200 | 404 | not probed | not probed |
| 2015 (past) | 3 | 200 | 404 | 200 | 404 | 200 (2016casj) | 200 (254) |
| 2017 to 2020, 2022 to 2024 (past) | 2 | 404 | 404 | 404 | 404 | 404 (2019casj) | 404 (254/2019, 254/2024) |
| 2025 (past) | 2 | 200 | 404 | 200 | 404 | 200 (2025cc) | 200 (254) |
| 2026 (trailing) | manifest | 200 | 404 (not in manifest; `hist/2` 404) | 200 | 404 | 200 (all 340 listed) | 200 |
| 2027 (current) | manifest | 200 | 200 | 200 | 200 | 200 (all 224 listed) | 1 entry (preseason) |

The 2017 to 2024 row was probed for the team list in each year and the event list in
2019, 2022 and 2024; the reviewer (review-code M2) found the same for the other years.
For those years every file exists only under `hist/1/`, which nothing reads. A top-100
or Noteworthy file has never existed for a past year under any epoch. Stale unversioned
copies of the 2026 top-100 and Noteworthy files still sit at the bucket root; the
frontend never reads the root.

### Which change introduced each gap

- **Top-100 file, past years.** Never written: neither the backfill nor
  `render_site_blobs` renders it; only the current-year publish does
  ([storage.py:304-311](../../../../../backend/src/google/storage.py)). The miss began
  when the Teams page became bucket-first for every year, `032db39`, Thu 07-09
  ([teams.tsx:20-21](../../../../../frontend/src/api/teams.tsx)). Upstream never asked the
  bucket for a past year, so it had no miss: it read the API directly.
- **Top-100 and Noteworthy files, trailing year.** Removed on purpose by PR #75,
  Tue 11-24, with the fallback accepted in the spec and asserted in a test.
- **Noteworthy file, past years.** Never written and never read:
  [matches.tsx:38-39](../../../../../frontend/src/api/matches.tsx) passes `live` as the
  bucket flag. Upstream did the same (`year === CURR_YEAR`).
- **Event list file, past years.** Written, never read:
  [events.tsx:8-9](../../../../../frontend/src/api/events.tsx) passes `live` too. Upstream
  did the same. This is not among the eight problems.
- **All files for 2017 to 2024.** PR #63 raised the epoch on Thu 07-30. Something
  refilled 2002 to 2016 on Mon 08-03 and stopped before 2017. The sweep cannot finish the
  job: it reprocesses a year only on a TBA 200, and skips a year with no TBA cache
  archive without reprocessing it ([sweep.py:76-80, 99-118](../../../../../backend/src/data/sweep.py)).
  2017 to 2024 have no archive. The docs have said so since Tue 11-24; nothing tracks it.

### What a user experiences

The frontend asks the bucket, gets a 404, then asks the site API and shows its answer.
The data is correct. The time depends on whether the backend process is running a
pipeline cycle.

```mermaid
flowchart TB
  page["Teams page, year 2019"] --> m["manifest.json"]
  m --> b["hist/2/team_years/2019<br/>top-100 file"]
  b -->|"404"| api["site API<br/>one backend process"]
  api --> idle{"pipeline cycle<br/>running?"}
  idle -->|"no"| fast["about 0.5 s"]
  idle -->|"yes"| slow["30 to 90 s"]
  b -->|"200"| done["about 0.1 s"]
```

Browser loads, Tue 12-08 00:51 to 00:52 PT, `playwright-cli -s=investigate`, each in a
fresh browser context (empty HTTP cache and IndexedDB). Time to the last data response:

| Page | Run 1 | Run 2 | Run 3 | Path |
|---|---|---|---|---|
| `/teams?year=2019` | 8.4 s | 2.2 s | 2.2 s | top-100 404, API; team list 404, API (full list) |
| `/events?year=2024` | 0.9 s | 1.2 s | 0.8 s | API only; the bucket is never asked |
| `/event/2019casj` | 6.7 s | 1.2 s | 1.1 s | event file 404, API |

Run 1 of the first and third pages overlapped a current-year cycle (08:51:21 to
08:51:36 UTC); the backend logged 3.9 s for `/v3/site/team_years/2019` and 4.5 s for
`/v3/site/event/2019casj`.

### 30 s versus 1.8 s

Both figures are right. Neither is a cold start: the service was warm throughout (the
request log is continuous, `/info` answered in 1.4 s). The cause is that the site API
and the pipeline share one process, and during the 2026isios event the pipeline runs
most of the time:

- In the 24 hours to Tue 12-08 00:49 PT the backend ran 29 trailing cycles (3 to 4 min
  each), 21 chained full current-year re-renders (`reset_curr_year`, 85 to 89 s each)
  and 22 current-year cycles.
- The 2025 top-100 fallback took 0.54 to 0.67 s on eleven real-browser requests between
  Sat 12-05 and Mon 12-07, and 75.4 s and 45.7 s at Mon 12-07 23:58, each overlapping a
  `reset_curr_year` chained after a trailing cycle.
- Of 13,859 site and API requests in those 24 hours, the median took 0.16 s, the 99th
  percentile 31.5 s, and 145 took over 30 s.
- The site API sends no cache header and Cloudflare reports `cf-cache-status: DYNAMIC`,
  so every fallback reaches the process.

The designer's 29.5 s was the unlimited `/v3/site/team_years/2025` (3.8 MB), which the
2025 page does not request because the 2025 team list exists. For 2017 to 2024 the page
does request the full list from the API.

## Why nobody knew

### Common causes

1. **The fallback hides a missing file.** It returns correct data, and its log line is
   printed only outside production
   ([utils.tsx:60-64](../../../../../frontend/src/utils.tsx)). A person checking "the page
   renders" cannot tell a prepared file from a fallback. The backfill checklist asks
   exactly that ([historical-backfill.md](../../../deliverables/historical-backfill.md)
   lines 122-123).
2. **No statement of which prepared files must exist.** Each spec listed its own kinds:
   four in the 2026-07-09 spec, four "site blobs" in the trailing spec, six in the
   current-year publish. The frontend's bucket flags were set file by file. Nothing
   compares the three.
3. **Checks cover the current year only.** `make smoke` and `make verify-web` take
   `CURR_YEAR` ([Makefile:285-298](../../../rig/deploy/Makefile)). Since Thu 11-05 that
   is 2027, a season with no matches, so smoke's consistency checks compare empty data.
   Smoke also reads the bucket by its legacy unversioned path through
   `storage.googleapis.com` ([smoke.py:82-86, 137-143](../../../rig/smoke/smoke.py)), not
   the path the frontend resolves.
4. **Checks compare two copies, not each copy with the truth.** The verification harness
   and smoke compare a prepared file with the site API. That catches divergence. It
   cannot catch a file that is absent, or an error both copies share (problems 3, 4, 5).
5. **Tests assert today's behaviour, gaps included.**
   [test_trailing_cycle.py:269-290](../../../../../backend/tests/test_trailing_cycle.py)
   asserts the 2026 top-100 and Noteworthy files are removed;
   [test_offseason_records.py:54-60](../../../../../backend/tests/test_offseason_records.py)
   asserts an offseason match leaves the record at 0-0-0. No test states a promise to
   the user, such as "a team that played has a record".
6. **Known gaps live in prose.** The 2017 to 2024 gap is written in
   [backend/CLAUDE.md:179-185](../../../../../backend/CLAUDE.md) and
   [constants.py:33-36](../../../../../backend/src/constants.py); the sweep logs it nightly
   as an ordinary line. A stuck "Ongoing" was seen on Tue 07-21 and explained away.
7. **The season rollover moved the checks.** After Thu 11-05 "current year" means 2027,
   and the season with live data became the trailing year, which no check names except
   `make verify-trailing` for one event at a time.
8. **Nothing pushes.** `/info` and the logs are read on request only. The project has no
   Cloud Monitoring alert policy and no notification channel (`gcloud alpha monitoring
   policies list` and `channels list` both returned nothing, Tue 12-08 00:55 PT).

### The eight problems against the check that would have caught each

| # | Problem | Check that would have caught it | Why the existing checks did not |
|---|---|---|---|
| 1 | Prepared files missing for past years and the trailing year; Noteworthy never read | A declared list of prepared files per kind of year, checked against the fake bucket in tests, at publish time and after each ship; a fallback count | Causes 1, 2, 3, 5, 6; smoke reads only the current year by a legacy path |
| 2 | Ten finished 2026 events "Ongoing" | Invariant: no live-year event past its end date plus grace is Ongoing or Upcoming | Live-year status rule by design; cause 6 (seen Tue 07-21); no invariant |
| 3 | Offseason records 0-0-0 | Invariant: a team with completed matches at an event has a record there that counts them | Cause 5: the test asserts 0-0-0 |
| 4 | Alliance numbers never saved | Unit test of the TBA alliance reader and merge with a recorded TBA answer; invariant: at an event with playoffs, every alliance team has an alliance | `except Exception: pass` around the reader ([read_tba.py:520-533](../../../../../backend/src/tba/read_tba.py)); string keys versus integer lookup (`tba.py:480`); cause 4; upstream bug |
| 5 | "Before playoffs" EPA one match early | Unit test: `epa_pre_elim` equals the EPA before the team's first playoff match | Cause 4: prepared file and API agree because both are wrong; upstream bug |
| 6 | Running 2026isios absent from Events and Matches pages | Frontend unit test of "which events the default page lists", run at a date in the trailing window | Cause 7; the rollover's effect on these pages was never stated |
| 7 | `/apikey` "Loading..." forever | Frontend static test: every outside host in `frontend/src` is on a declared list | No test touches pages or their outside calls; the 403 from `api.statbotics.io` is swallowed |
| 8 | Manifest 128 KB, re-read each minute | Manifest size and entry count in `/info`, with a declared budget | Accepted as temporary in the trailing spec (lines 235-237); nothing measures it |

## What to change

Each proposal says where it runs. Tests run inside the container against fixed data and
reach nothing outside it. Publish-time checks run inside the pipeline in production.
Monitoring watches the live site. None adds a manual step to shipping. Ordered by risk,
riskiest first.

### C1. One declared list of prepared files (tests, publish time)

- **What.** One shared file, like the existing
  [year_from_path_vectors.json](../../../../../backend/tests/data/year_from_path_vectors.json),
  that lists for each kind of year (current, trailing, past) every prepared file that
  must exist and whether the frontend reads it from the bucket.
- **Where.** Backend tests with the existing fake bucket
  ([fake_gcs.py](../../../../../backend/tests/fake_gcs.py)): run a current-year cycle, a
  trailing cycle, a past-year publish and a window close on a small fixed year, then
  resolve every listed path through the manifest and epoch rule. Frontend test: each
  fetcher's bucket flag, moved into an import-free function, matches the list. At
  publish time: the pipeline checks the year it just published, and the daily sweep
  checks that the per-year files exist for every past year (about 100 bucket metadata
  reads). Missing files go to `/info` as `PREPARED_MISSING` and to the log as
  `HEALTH FAIL prepared …`.
- **Cost.** Milliseconds in the suite; about 100 bucket reads a day.
- **The owner sees.** A failing test before merge; in production, the C5 email.
- **Catches.** Problem 1 in full: past and trailing years, 2017 to 2024, and the
  Noteworthy and event list files that are written but never read.
- **Adds.** One shared file, one test module on each side, one `/info` field.
- **Risk.** Highest. Deciding the list is a product choice per kind of year. Passing it
  needs files no code writes today and a reprocess of every past year (review-code M3).
  The first run will report many gaps at once.

### C2. Rollover rehearsal (tests)

- **What.** The C1 and C3 tests, and the frontend "default events list" test, run at
  three controlled dates: in season; after the October rollover with a trailing-year
  event running; after window close. The year and the clock are test settings.
- **Where.** The test suite only.
- **Cost.** Each test runs three times; still milliseconds.
- **The owner sees.** A failing test.
- **Catches.** 1 (the trailing year), 2, 6, and the manifest growth in 8.
- **Adds.** No moving part in production.
- **Risk.** Feasibility. `CURR_YEAR` is a module constant read at import across the
  backend ([constants.py:25](../../../../../backend/src/constants.py)) and the frontend
  (`constants.tsx:19`). Making it a setting is a refactor.

### C3. Data invariants asserted every cycle (publish time; tested in the suite)

- **What.** Pure functions over the in-memory objects at the end of each pipeline cycle:
  - no live-year event past its end date plus grace is Ongoing or Upcoming;
  - a team with completed matches at an event has a record there that counts them;
  - at an event whose playoffs started, every alliance team has an alliance;
  - `epa_pre_elim` equals the team's EPA before its first playoff match;
  - the manifest stays under a declared size and entry count.
- **Where.** Each function has unit tests with fixed data. In production the pipeline
  writes counts and up to five example keys to `/info` as `INVARIANTS`, and logs
  `HEALTH FAIL invariant …`.
- **Cost.** Milliseconds a cycle.
- **The owner sees.** `/info`; the C5 email.
- **Catches.** 2, 3, 4, 5, 8.
- **Adds.** One module, one `/info` field. The fixes for 4 and 5 bring their own unit
  tests at the lowest level: the alliance reader with a recorded TBA answer, and the
  aggregation with a fixed match list.
- **Risk.** The record invariant contradicts today's deliberate exclusion of offseason
  matches; the owner must decide what an offseason record shows. Thresholds around an
  event's last day can raise false alarms.

### C4. A fallback count in the backend (monitoring)

- **What.** The site API counts requests for paths that the C1 list says the frontend
  reads from the bucket. Each such request is a fallback. `/info` reports
  `FALLBACKS` by kind of file and kind of year since the process started, with the top
  paths.
- **Where.** Production, in the backend. No frontend change: the backend already sees
  every fallback.
- **Cost.** A counter per request.
- **The owner sees.** `/info`; the C5 email above a threshold.
- **Catches.** 1, as users meet it, including gaps the list itself gets wrong.
- **Adds.** One counter, one `/info` field. Counts reset at each deploy.
- **Risk.** Low. Non-browser clients also call `/v3/site`; filter by the `Origin` header.

### C5. One push channel (monitoring)

- **What.** Two log-based Cloud Monitoring alert policies that email the owner, kept as
  code beside `deploy.sh`: any `HEALTH FAIL` line (C1, C3, C4), at most one email a day;
  and site API requests over 10 s more than a set number of times an hour.
- **Where.** Google Cloud, on the existing logs.
- **Cost.** Within the free tier for this volume (believed).
- **The owner sees.** An email naming the check and the first examples.
- **Catches.** Everything above in production, and the slow fallbacks of 1. The latency
  policy would have fired every day of 2026isios.
- **Adds.** Two alert policies and one email channel: the only new moving part outside
  the code.
- **Risk.** Noise. If the latency alert fires daily during events, it will be ignored.

### C6. The live list check runs at the end of `make ship` (after deploy)

- **What.** Smoke reads prepared files the way the frontend does (manifest, then epoch)
  for the current year, the trailing year when open, and three past years, against the
  C1 list. It reads the `/info` health fields. It runs automatically as the last step of
  `make ship`, and its legacy-path reads go.
- **Where.** After deploy, against the live site, about 30 GET requests.
- **Cost.** Seconds per ship.
- **The owner sees.** `make ship` ends with a non-zero exit and the missing list. The
  deploy has already rolled; this reports, it does not roll back.
- **Catches.** 1 at the next ship; 2 to 5 and 8 through `/info`.
- **Adds.** No new part: it replaces checks in smoke and removes a checklist item.
- **Risk.** Low. A data gap then fails a code deploy, which must read as a report.

### What I would not add

- **A scheduled headless-browser check of pages.** It needs a browser running in the
  cloud on a schedule, a new service that is slow and flaky. C1's daily list check, C4's
  count and C5's latency alert see the same misses and the same delays from the server.
- **A scheduled comparison with TBA.** That is a calibration run, done when there is a
  reason, not a monitor.
- **A slower end-to-end test tier.** Each behaviour above has a lower-level test.
- **A frontend telemetry beacon.** The backend already sees every fallback (C4).
- **One check per problem, or a dashboard.** A dashboard is read on request, the failure
  the project already has.

### Not a check: the shared process

The slow fallbacks come from the site API and the pipeline sharing one process, and
from each trailing cycle chaining a full current-year re-render. Fixing that is a
design choice for the owner and needs its own write-up. The checks above make it
visible; they do not fix it.

## Also degraded now

About 20 requests, Tue 12-08 00:47 to 00:53 PT (listed under "Requests used").

1. **The site API stalls for minutes during a trailing-year event.** It is shared by
   every fallback and every API client. Figures under "30 s versus 1.8 s". Not among the
   eight.
2. **The past-year Events page never reads the bucket.** `/events?year=2024` went
   straight to `/v3/site/events/2024` in all three runs. The event list files written
   for past years are never read ([events.tsx:8-9](../../../../../frontend/src/api/events.tsx)).
3. **Two 2026 events say "Upcoming" nine months after their dates.** `2026isde3`
   (ended Tue 2026-03-17) and `2026isde4` (ended Thu 2026-03-19), in
   `/v3/events?year=2026`. Distinct from problem 2's "Ongoing". Window close on
   Mon 12-28 should drop them as Invalid (believed).
4. **Every 2017 to 2024 page falls back, not only the Teams page.** Event files
   (`hist/2/event/2019casj`) and team-season files (`hist/2/team/254/2019`, `…/2024`)
   answer 404; the Teams page for those years also downloads the full team list from the
   API (3.9 s in the backend log at 00:51 PT).
5. **Smoke reads files the frontend does not.** The pipeline still writes the
   unversioned `team_years/2027` (Last-Modified Mon 12-07 01:05 PT), which smoke reads;
   stale unversioned 2026 top-100 and Noteworthy files from Thu 11-05 remain at the root.
6. **The frontend logs nothing in production**
   ([utils.tsx:60-64](../../../../../frontend/src/utils.tsx)), so a fallback is invisible
   even in a browser's console.

The 2026 and 2027 event lists agree with the manifest: every listed event has an event
file entry (340 and 224).

## What is not known

- What wrote 2002 to 2016 under `hist/2/` on Mon 08-03 16:16 to 16:32 PT, why it stopped
  before 2017, and why only those years have a TBA cache archive. The logs from then
  are past retention.
- Why each trailing cycle sets `chain_pending` and so chains a full current-year
  re-render. Believed: the 2026 team list Parquet changes every cycle. Not checked.
- When the reviewer measured 1.8 s. It matches an idle backend.
- How many readers met a slow fallback. The logs show eleven real-browser requests for
  the 2025 top-100 fallback in three days; other paths were not counted.
- That no request goes through Next's server for these pages (believed: all reads are
  in the browser).
- That the manifest shrinks to about 5,400 entries after window close (believed, from
  the trailing spec's figures; 9,250 entries today, 8,523 of them team files).
- That two alert policies fit the free tier (believed).

### Requests used

Bucket base `https://blobs-statbotics.popcornpenguins.com`, API base
`https://api-statbotics.popcornpenguins.com`. Times UTC on Tue 12-08 (PT is 8 hours
earlier, Tue 12-08 00:47 to 00:53).

- 08:47:38 GET `/manifest.json` (127,773 bytes gzip, `max-age=60`).
- 08:47:53 to 08:48:04, HEAD, 54 paths (problem 1 sweep across epochs 1 to 3 for 2015,
  2019, 2022, 2024, 2025, 2026, 2027, plus 2002, 2008, 2016 to 2023, `event/2019casj`,
  `event/2025casj`, `team/254/{2019,2025}`, and unversioned 2025 and 2026 top-100 and
  Noteworthy). Script `probe.sh` over `paths1.txt`; results as in the table above.
- 08:48:09 to 08:48:10, HEAD with Last-Modified, 10 paths (unversioned 2026 top-100 and
  Noteworthy, 2024 equivalents, `hist/1/team_years/2019`, `hist/2/team_years/{2025,2008,2016,2026}`,
  `hist/3/team_years/2015`).
- 08:49:17 to 08:49:26, HEAD of `hist/{e}/team_years/{y}` and `hist/{e}/events/{y}` for
  2002 to 2025 except 2021, `e` the year's epoch.
- 08:49:38 GET API `/info`.
- 08:51:33 to 08:52:06, browser: the three pages three times each (script `measure.js`,
  run with `playwright-cli -s=investigate run-code --filename`).
- Question D, 08:52:32 to 08:52:56: GET `v2/events/2026.b6c7fa2b9456`,
  `v2/events/2027.a0309e029719`, `v2/team_years/2026.35d37148f067`; GET API
  `/v3/events?year=2026&limit=1000`; HEAD `team_years/2027`, `events/2027`,
  `team_years/2025`, `hist/1/team_years/2021`, `hist/2/team/254/2024`,
  `hist/3/team/254/2015`, `hist/2/event/2025cc`, `hist/2/event/2016casj`,
  `hist/3/event/2016casj`; GET API `/v3/site/team_years/2019?limit=100&metric=epa`
  (2.3 s, `cf-cache-status: DYNAMIC`).
- Logs (read-only `gcloud logging read`, project `statbotics-staging`, service
  `statbotics-api`): stdout lines containing `TBA sweep` or `YEAR EPOCH` over 16 days;
  requests for `team_years/2025` over 3 days; pipeline lines and requests over 10 s from
  07:40 to 08:10 and from 08:44; all `/v3/` requests from Mon 12-07 08:00 UTC to Tue 12-08
  08:49 UTC (13,934 lines).
- `gcloud alpha monitoring policies list` and `channels list`: empty.
