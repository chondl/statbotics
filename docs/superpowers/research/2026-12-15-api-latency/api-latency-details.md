# API latency: how the figures were drawn

Method, definitions and queries behind [the API latency report](api-latency.md). Everything
was read-only, on Tue 12-15 between 10:26 and 12:30 PT. All times are Pacific.

## Sources

| Source | What it gave | Period |
|---|---|---|
| Cloud Run request log (`run.googleapis.com/requests`) of `statbotics-api` | Every request: start time, latency, status, method, address with query string, user agent, instance, revision, response size. 661,208 requests | Sun 11-15 10:28 (the oldest entry kept: the log bucket keeps 30 days) to Tue 12-15 10:39 |
| Cloud Run stdout, stderr and system logs | Cycle lines (`CYCLE COMPLETE`, `GC v2/: scanned …`), gunicorn's `WORKER TIMEOUT` lines, `Starting new instance` with its reason | The same |
| Cloud Monitoring | Per minute: CPU utilisation (50th and 99th percentile of the samples), memory utilisation (99th), instance count (active, idle), maximum concurrent requests (99th), start-up latency, CPU allocation time | The same; all readable |
| `gcloud run services describe` | The configuration | Tue 12-15 |
| `gcloud run jobs executions list` | The reprocess jobs (Fri 12-11 17:22 to 19:36, one per past season) | |
| Cloud Run's pricing page | List prices for us-central1 | Read Tue 12-15 |

## Definitions

- **Start** of a request is the log entry's timestamp; Cloud Run stamps a request entry with the
  moment the request arrived (checked: in the stall of Sat 12-13, every entry's timestamp plus
  its latency falls on the same second, the moment the new worker answered).
- **Class and route family**: by path. `/v3/site/update_curr_year` and `/v3/data/*` except the
  failure check are the pipeline; `/v3/site/noteworthy_matches` and `/v3/site/upcoming_matches`
  the filtered page routes; other `/v3/site/*` the page routes retired on Thu 12-10; `/v3/<entity>`
  the public API, singular and plural together.
- **A pipeline run** is a pipeline request, from its start to its start plus its latency, on its
  instance. Each cycle the tick starts is its own request to the service (through
  `BACKEND_URL`, with the user agent `python-requests`), so cycles appear in the log with their
  full length; the longest seen, 588 s, is past Cloudflare's 100 s limit on a waiting client,
  and Cloud Run logged it whole.
- **Run open**: a pipeline run in progress on the same instance at a request's start. "Tick,
  30 s or shorter" separates the ordinary tick from ticks stuck in a stall.
- **Instance's first three minutes**: the request started within 180 s of the first request
  logged for its instance.
- **Episode**: consecutive public API or filtered requests of 10 s or more with gaps under ten
  minutes.
- **In flight**: requests on the same instance that had started and not finished when a request
  started.
- Percentiles are linear interpolations over the sorted latencies.

## Queries

Request log, pulled in six-hour windows, ordered by time, with
`gcloud logging read --project statbotics-staging --order=asc` and a CSV format of the fields
above:

```
resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-api"
AND logName="projects/statbotics-staging/logs/run.googleapis.com%2Frequests"
AND timestamp>="<window start>" AND timestamp<"<window end>"
```

Stdout lines, the same with `run.googleapis.com%2Fstdout` and
`(textPayload:"CYCLE" OR textPayload:"PIPELINE" OR textPayload:"GC v2" OR textPayload:"Write Snapshot" OR textPayload:"ICONS" OR textPayload:"Publish Teams" OR textPayload:"YEAR EPOCH" OR textPayload:"Read Snapshot" OR textPayload:"TBA cache: hydrated")`.

System and stderr lines, with `run.googleapis.com%2Fvarlog%2Fsystem` or
`run.googleapis.com%2Fstderr` and
`(textPayload:"Starting new instance" OR textPayload:"WORKER TIMEOUT" OR textPayload:"Booting worker" OR textPayload:"exceeded" OR textPayload:"memory" OR textPayload:"SIGKILL")`.

Cloud Monitoring, through its `timeSeries` interface, filter
`resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-api"`, a
60-second alignment, for `run.googleapis.com/container/cpu/utilizations`,
`container/memory/utilizations`, `container/instance_count`,
`container/max_request_concurrencies`, `container/startup_latencies` and
`container/cpu/allocation_time`.

## Scripts

In [scripts/](scripts/), run with `python3`; they write and read under the session's scratch
folder named at their top.

- `pull.py` pulls the logs by window (`requests`, `stdout`, `system`).
- `metrics.py` reads the monitoring series; `metrics_analyse.py` prints their distributions and
  their values during each episode.
- `analyse.py` produces every table of the report; its full output for the period is
  [analysis-output.txt](analysis-output.txt).
- `causes.py` splits the slow public API requests by cause; `hourly.py` counts slow requests by
  Pacific day.

## Checks on the figures

- The request counts per day agree with the counts in
  [what the mirror logs to Sentry today](../../plans/2026-12-15-no-fallbacks/logging-today.md)
  (for example 29,020 for Mon 12-14 here, Pacific day, against 29,827 there, UTC day).
- The stall of Sat 12-13 20:30 was read entry by entry: requests from 20:30:41 to 20:44:00 all
  ended at 20:44:31, after `WORKER TIMEOUT` at 20:44:02 and a new worker at 20:44:06; no request
  was answered between.
- The blob collection's nightly runs from Wed 12-09 to Mon 12-14 have no `GC v2/` line in
  stdout, so none finished; the last before them, Mon 12-07, listed 67,894 objects, and
  Tue 12-08 listed 143,368 and deleted 4.
