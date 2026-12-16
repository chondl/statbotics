# Pipeline run lines

The mirror's server sends Sentry a log line at the start and at the finish of every pipeline
run, for every source, ticks included, and one every minute while a run is open (the owner's
choices of Tue 12-15, from
[what the mirror logs today](../plans/2026-12-15-no-fallbacks/logging-today.md)). A healthy day
then leaves evidence in Sentry that the pipeline ran, and the finish line carries what is
needed to judge whether it is running well and whether it is drifting towards trouble. All
times are Pacific.

## What a run line is

A **run** is one run of the failure record (`src/failures`): the tick, a current-season or
trailing cycle, a daily job, a reprocess job. Every pipeline entry point already enters one,
so the run is the one place that writes the lines: no source can run without them, and a run
joined to another (a sweep's reprocess, a cycle's team refresh) writes none of its own.

A **run line** is a Sentry log line at level info with structured attributes, so the lines can
be searched and charted in Sentry by `source`, `outcome`, `duration_s` and any figure. Each run
sends:

- the **start line**, as the run begins, for example `cycle-current started (tick)`;
- a **progress line** every minute while the run is open, for example `cycle-current running
  for 120 s: full, 300 files written of 900 built`; a run shorter than the interval sends none;
- the **finish line**, as it ends, for example `tick finished in 14 s: 2 probes, nothing
  changed` or `cycle-current stopped after 212 s: could not write manifest`.

The attribute `event` tells them apart: `start`, `progress`, `finish`.

A run skipped because another pipeline held the pipeline lock is not a run: it writes nothing
to the failure record, and sends one **skip line** (`job-tba-sweep skipped (scheduler):
pipeline busy`, with `source`, `event` `skipped`, `trigger` and `reason`). Without it a daily job skipped as busy would be seen only when it turned late
26 hours later.

A start line with no finish line is itself evidence: the instance was stopped or killed
during the run. Its last progress line says how far the run had come.

## The start line

| Attribute | Meaning |
|---|---|
| `source` | The source, as in the failure record |
| `event` | `start` |
| `run` | Eight hex characters, the same on the run's finish line |
| `trigger` | What started the run: `scheduler` (Cloud Scheduler), `tick` (the tick's own call), `chain` (a trailing cycle's chained re-render), `hand` (any other request, a `make` target), `job` (a Cloud Run job) |
| `season` | The run's season, when it has one (the sweep, a reprocess) |
| `instance_age_s`, `cold` | Seconds since the server process started, and whether this is its first run; a cold start explains a slow run |
| `release` | The release's commit |

## The finish line

Every finish line carries the start line's attributes (with `event` `finish`) and:

| Group | Attributes |
|---|---|
| Outcome | `outcome`: `ok`, `failed` (a failure recorded) or `stopped` (an exception left the run, or its record could not be written); `failures` and `notes`, the run's calls of each; `failure_kinds` and `note_kinds`, each kind with its calls (`write-failed:1,render-failed:3`); `errors_sent`, the Sentry errors the run sent |
| Time | `duration_s`; `limit_s`, the run's limit; `limit_share`, the duration as a share of it |
| The stores | `gcs_calls`, `gcs_faults` (answers 408, 429 or 5xx, which the client retries), `gcs_slowest_s` (time to the answer); `r2_calls`, `r2_retries` (attempts beyond the first: botocore's own, and each write made again after R2's 429 for a second write of a key within a second), `r2_slowest_s` |
| The process | `rss_peak_mb`, the process's peak memory; `mem_limit_mb` and `mem_share` where the container's cgroup names a limit; `unread`, the process figures that could not be read (no cgroup memory file, one that cannot be read or does not hold a number, `getrusage` refused), each left out of the line and named here and at the end of the message (`figures not read: mem_limit_mb`) |
| Sentry | `sentry_drops`, lines and errors the process could not send; `run_lines_held`, run lines held back by the daily ceiling |
| Work | the source's figures (next section) |

**The limit** is the scheduler's attempt deadline for scheduled sources (1800 s, from
`sources.json`); for the two cycles, the lateness window of 20 minutes (1200 s), within which a
cycle must finish after its change was seen; for the reprocess job, its task timeout (3600 s).

The store figures count every call the process made while the run was open. The blob
collection and the icon update take no pipeline lock, so a tick that runs beside them is
counted in both.

## The progress line

While a run is open it sends a progress line every `RUN_PROGRESS_S` seconds (a setting,
60 by default). The line carries every attribute of the finish line as the run stands, with
`event` `progress` and `outcome` `running`: the time so far against the limit, the failures
and notes so far, the store and process figures, and the work figures counted so far.

Why: a run killed at its limit (a blob collection past Cloud Scheduler's 30 minutes, a
reprocess job past its task timeout) otherwise leaves a start line and silence, with no
word of what it did. With progress lines it leaves its figures up to its last minute. Two
progress lines in a row with the same work figures show a run that is stuck, not slow.

How it is kept from changing a run:

- **One thread per run, which only reads.** The run starts a daemon thread that waits for
  the interval, builds the line from a copy of the run's figures, failures and notes, and
  sends it. It takes no lock of the pipeline (not the pipeline lock), so a run never waits
  for it, and it records nothing: no note, no outcome.
- **Copies without tearing.** The run's thread changes its figures, failures and notes
  under a lock of the run, and the progress line copies them under the same lock; the store
  figures are copied under the lock their counting holds. A line shows the run as it stood
  at one moment, never half of one change (two figures counted together are both in it or
  both out).
- **It stops when the run closes.** The run's last step, in every outcome including an
  exception, tells the thread to stop and does not wait for it; a thread woken after the run
  closed sends nothing.
- **A Sentry that does not answer piles up nothing.** Each progress line is flushed at once
  with the start line's bound (2 seconds). While one progress line is being sent, in any run
  of the process, every other run's progress line is dropped, printed `sentry: not sent:
  progress line` and counted in `sentry_drops`, so at most one thread waits on Sentry.
- **It has a ceiling of its own**, the setting `RUN_PROGRESS_LINES_PER_DAY` (default 1,500
  a UTC day per process; one run open all day sends 1,440), apart from the 3,000 start,
  finish and skip lines, so a stuck run's progress lines never take a finish line's place.
  Past it a progress line is printed once and counted in `run_lines_held`.
- **It never follows its run's finish line.** It is built and handed to the library under a
  lock the closing run takes to set its outcome, and none is built once the outcome is set;
  a send that does not return within 2 seconds does not hold the run.

`make runs` reads the finish lines (`event:finish`), so it still prints one row per source,
whatever the progress lines.

## Work figures per source

Each source's finish line always carries these figures, 0 when nothing was counted, so a zero
is never confused with a figure that was not measured. A figure counted in a joined run is
carried too: a sweep that reprocesses a season carries the reprocess's files.

| Source | Figures |
|---|---|
| `tick` | `probes`, `probes_changed` (seasons probed at TBA, and those with new data), `scheduled` (cycles and chains it started), `idle` (1 when nothing was due), TBA answers, `live_copied`, `live_deleted` |
| `cycle-current`, `cycle-trailing` | `full` (1 full, 0 partial), `events`, `matches`, TBA answers, `files_built`, `files_unchanged`, `files_written`, `bytes_written`, `index_entries`, `live_copied`, `live_deleted`, `health_checks`, `health_checks_failed`, `snapshot_bytes` |
| `job-blob-collection` | `objects_listed`, `objects_referenced`, `objects_in_grace` (unnamed, the index stopped naming them less than the grace ago), `objects_stale` (to delete), `objects_deleted`, `backlog_left`, `bytes_freed`, `team_parts_deleted`, `evidence_deleted` |
| `job-tba-sweep` | `season`, `paths_checked`, `paths_changed`, `paths_unanswered`, `paths_gone` (paths the mirror holds that TBA answered 404 for), TBA answers |
| `job-team-refresh` | `teams_read`, `teams_changed`, TBA answers, `files_written`, `bytes_written` |
| `job-icon-update` | `avatars_read`, `avatar_paths_failed`, `icon_files_written`, `icon_sheets_written`, `icon_sheets_deleted`, TBA answers |
| `job-reprocess` | `season`, `events`, `matches`, TBA answers, `files_built`, `files_written`, `bytes_written`, `health_checks`, `health_checks_failed` |

**TBA answers** are `tba_200`, `tba_304`, `tba_404`, `tba_429` and `tba_fault` (no answer, a
5xx, a refusal, or an answer that cannot be read). `backlog_left` falls as each batch of the
blob collection is deleted, so a collection stopped part way says how much it left.

The figures are declared in one table, `src/failures/figures.py`. Pipeline code adds to the
open run with `failures.count(name, n)` or `failures.gauge(name, value)`; a name not in the
table is a test failure.

## The questions the lines answer

- **Did the pipeline run?** Each source's start and finish lines, and their count per day.
- **Were there errors?** `outcome`, `failure_kinds`, `note_kinds`; the message names the first
  failure in words.
- **What did it do?** The work figures: probes and what they saw; files built, written and
  unchanged; objects deleted; paths that changed; teams and icons changed.
- **Was it slow, and why?** `duration_s` and `limit_share`; `cold`; the store figures (a slow
  store call, retries); `rss_peak_mb`.
- **Was work skipped?** Skip lines; a start line with no finish line.
- **Is a change coming that will need work?** The leading indicators below, and the figures
  charted over days in Sentry: `index_entries`, `snapshot_bytes`, `objects_stale`, durations.

## Leading indicators

When a finish line's figure crosses its threshold, the run records a **note** of the
indicator's kind. Like every note it is visible in the failure record (`/info`) and in Sentry,
and never counts as a failure. Its Sentry log line is sent once while the note stands: the note
stays in the record until it has not recurred for 7 days, as TBA's notes do.

| Note | Threshold | Evidence |
|---|---|---|
| `run-slow` | The tick: 15% of its limit (270 s). Every other source: 50% of its limit | Cloud Run's request log, Thu 12-11 08:15 to Tue 12-15 08:10: 1,117 scheduled ticks, median 0.4 s, 95% within 8.7 s, slowest 51 s, except four that ran beside the blob collection on the evenings of Fri 12-11 to Sun 12-14 (20:30 to 20:35), which took 579 to 1,045 s. 270 s is about five times the slowest ordinary tick and under the tick's five-minute period. The other sources' slowest runs used at most 23% of their limits: team refresh 47 s, sweep 29 s, icon update 207 s, partial cycle 30 s, full current-season cycle 261 s, trailing cycle 280 s. The blob collection's requests on those evenings ended after 834 to 1,013 s (46% to 56%), and its run by hand on Tue 12-15, with its backlog, took 65 minutes (over 200%). At 50% a run can double before it fails |
| `memory-high` | The process's peak memory at 75% of the container's limit (6,144 of 8,192 MiB) | A full cycle ran out of memory at 2,055 MiB with a 2 GiB limit and at 4,166 MiB with 4 GiB (`deploy.sh`), so it needs more than 4.1 GiB; 75% leaves 2 GiB before the instance is killed |
| `store-retrying` | At least 5 R2 retries and Google retried answers in one run, and at least 1% of its store calls | No retry has been measured: no store call has failed since the failure record began (Tue 12-15). A full cycle makes thousands of calls; the share keeps a single blip quiet, the floor keeps a short run quiet. A rising count is trouble at a store arriving before a call fails after its retries |
| `collection-backlog` | The blob collection finds 20,000 objects to delete | On Tue 12-15 it deleted 76,702 objects in 65 minutes, about 20 a second. 20,000 objects take about 17 minutes, half its limit |

A TBA limit needs no new indicator: a 429 is already the note `tba-limited`.

## What a line never does

- **It never changes what a run does.** Counting adds to a dictionary of the open run and
  never raises outside a test. A line that cannot be built is printed with its traceback and
  counted in `sentry_drops`; the run, its record and its route's answer are unchanged. That is
  a designed degradation, on the allowed-fallbacks list. Gathering the figures cannot fail a
  run either: a process figure that cannot be read is left out and named in `unread` (two
  more entries of the list), and the rest of the figures are the run's own counts.
- **It never fails or slows a run.** A line Sentry refuses or does not take is printed
  `sentry: not sent: …` and counted, as every report is (F13.4).
- **It leaves the process before the run returns.** The Sentry library holds log lines and
  sends them every five seconds from a thread to which Cloud Run gives no CPU once the request
  has answered. So the run hands what the library holds to Sentry as it finishes, still inside
  the request, and waits at most 2 seconds for it to go; a long run does the same after its
  start line and after each progress line, so a run killed part way still leaves its start
  line and its figures up to its last minute. A test starts the real library with an
  in-memory transport and finds both lines delivered when the run returns; another holds the
  transport, as a Sentry that does not answer would, and the run returns regardless. The
  reprocess job (`make reprocess-year`, a Cloud Run job whose process ends when the work
  ends) needs nothing more: its run flushes the start line, each progress line and the
  finish line before `reprocess_year` returns, and the Sentry library's exit hook flushes
  once more as the process ends.
- **It holds no secret.** Every line is scrubbed as every report is (F13.3): no secret value,
  no storage host. A failure's subject is a season, an event key or a file's path.
- **It cannot spend the allowance.** One process sends at most 3,000 start, finish and skip
  lines and 1,500 progress lines in a UTC day: 4,500 lines, about 5 MB at the 1.1 KB a line
  billed, 3% of the month's 5 GB. A normal day sends about 600 and an event day under 2,000;
  past a ceiling a line is printed and counted in `run_lines_held`, which the next finish line
  carries.

## What it costs

Sentry bills a log line by its size. Measured with the Sentry library on the built lines, and
scaled by the server test line whose billed size is known (380 bytes):

| Line | Attributes | Billed size |
|---|---|---|
| Start, or skip | 13 to 15 | about 470 bytes |
| Tick finish | 46 | about 1,120 bytes |
| Cycle finish | 53 | about 1,310 bytes |
| Daily job finish | 44 to 48 | about 1,150 bytes |

A quiet day has 287 ticks (574 lines, 458 KB), 1 to 4 cycles and 4 daily jobs (about 16
lines, 14 KB): about 590 lines and 0.47 MB a day, 14 MB a month, **0.28% of the 5 GB**. An event
day with a hundred cycles adds about 180 KB: 0.65 MB a day, 0.4% if every day were one. The
ceiling bounds a runaway at about 3.3 MB a day, 2%.

A progress line is about the size of its source's finish line, and a run sends one for each
whole minute it lasts. From the durations measured (section "Leading indicators"): an
ordinary tick (95% within 9 s, slowest 51 s), the team refresh (47 s), the sweep (29 s) and a
partial cycle (30 s) send none; the icon update up to 3 (207 s); a full current-season cycle
4 (261 s); a trailing cycle 4 (280 s); the nightly blob collection 13 to 16 (834 to 1,013 s);
a tick that ran beside it 9 to 17 (579 to 1,045 s). A quiet day with 1 to 4 full cycles then
adds about 20 to 50 lines (about 30 to 60 KB), 0.04% of the 5 GB at most. A heavy rebuild day
adds more: the blob collection with a backlog (65 lines for its 65 minutes on Tue 12-15), and
4 or 5 lines per full cycle, and 6 to 10 per reprocess job (its duration is not measured
here; a reprocess with its chained full cycle is believed to last 6 to 10 minutes): 20 full cycles,
5 reprocess jobs and such a collection come to about 200 lines (about 250 KB). Either stays
far inside the day's ceiling and adds under 0.2% of the 5 GB in a month of such days.

The flush adds the time of one send to Sentry to each run, typically a fraction of a second,
2 seconds at most.

## What is left out

- **Time waiting for the pipeline lock.** No run waits: the lock is tried and a busy run is
  skipped, so skip lines are the measure.
- **Each run's own peak memory.** Only the process's peak since it started is cheap to read;
  it reflects the largest run since the instance started.
- **Trends that need the previous run's figure**, such as a backlog that is not shrinking. The
  server keeps no history of figures; Sentry's charts of the finish lines show it, and the
  threshold on `objects_stale` stands in for the backlog.
- **Sentry's own allowance.** The server would need a Sentry token, a credential it does not
  hold, to read the month's usage. `make sentry-usage` reports the month's errors; each finish
  line carries `sentry_drops` and `run_lines_held`.
- **A line per API request or page view.** Not chosen (the owner's choice of streams).
- **CPU throttling and Cloud Run's request latency.** Cloud Run's own logs hold them.

## Open choice: whether a leading indicator sends mail

**What it is.** A leading indicator's note is a Sentry log line, which Sentry shows on its Logs
page and `make runs` and `/info` show; a log line sends no mail. Only Sentry errors mail the
owner.

**Today's code.** A note is never a Sentry error, so `run-slow` on the blob collection is seen
only by someone who looks.

**The options.**

- **Leave it a log line.** No cost. The owner hears of a trend when reading Sentry or `/info`.
- **Send one Sentry error when an indicator's note first stands** (the same rule a failure
  follows). It mails once per indicator and source until the note drops after 7 quiet days:
  a few errors a month of the 5,000. The owner hears of a trend without looking; the mail says
  it is a warning, not a failure, and the failure check stays green.

**Recommendation.** One Sentry error when an indicator's note first stands: the indicators
exist so the owner hears before a failure, and a log line nobody reads does not do that.

**Not known.** How often each indicator will fire in event season; the thresholds may need
moving after the first weeks of lines.

## Differences from the code before this design

- `/info` shows, for each source, `last_run`: the last run's outcome, duration and time.
- Four note kinds join the failure record: `run-slow`, `memory-high`, `store-retrying`,
  `collection-backlog`.
- The server's own calls to itself carry the header `X-Statbotics-Trigger` (`tick` or
  `chain`), which only names the trigger on the lines.
- `make runs` prints a day's finish lines per source as a short table.
- Progress lines (`event` `progress`) every `RUN_PROGRESS_S` (60 s) while a run is open.
