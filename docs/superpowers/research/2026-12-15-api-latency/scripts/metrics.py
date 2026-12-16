"""Read Cloud Monitoring time series for statbotics-api (read-only) and save JSON.
Usage: python3 metrics.py START_ISO END_ISO"""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

OUT = "/tmp/claude-1000/s/048246113061/scratchpad/latency/raw/metrics"
PROJECT = "statbotics-staging"
SVC = 'resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-api"'

# name -> (metric, per-series aligner, cross-series reducer or None, group by)
METRICS = {
    "cpu_p99": ("run.googleapis.com/container/cpu/utilizations", "ALIGN_PERCENTILE_99", None, ["resource.labels.revision_name"]),
    "cpu_p50": ("run.googleapis.com/container/cpu/utilizations", "ALIGN_PERCENTILE_50", None, ["resource.labels.revision_name"]),
    "mem_p99": ("run.googleapis.com/container/memory/utilizations", "ALIGN_PERCENTILE_99", None, ["resource.labels.revision_name"]),
    "instances": ("run.googleapis.com/container/instance_count", "ALIGN_MAX", "REDUCE_SUM", ["metric.labels.state"]),
    "max_conc_p99": ("run.googleapis.com/container/max_request_concurrencies", "ALIGN_PERCENTILE_99", None, ["resource.labels.revision_name"]),
    "startup_p99": ("run.googleapis.com/container/startup_latencies", "ALIGN_PERCENTILE_99", None, ["resource.labels.revision_name"]),
    "cpu_alloc": ("run.googleapis.com/container/cpu/allocation_time", "ALIGN_RATE", "REDUCE_SUM", []),
}


def token() -> str:
    return subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True,
                          text=True, check=True).stdout.strip()


def fetch(tok, metric, aligner, reducer, group, start, end):
    series = []
    page = None
    while True:
        q = {
            "filter": f'metric.type="{metric}" AND {SVC}',
            "interval.startTime": start, "interval.endTime": end,
            "aggregation.alignmentPeriod": "60s",
            "aggregation.perSeriesAligner": aligner,
        }
        if reducer:
            q["aggregation.crossSeriesReducer"] = reducer
        if reducer and group:
            q["aggregation.groupByFields"] = group
        if page:
            q["pageToken"] = page
        url = (f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries?"
               + urllib.parse.urlencode(q, doseq=True))
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
        try:
            with urllib.request.urlopen(req) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            return {"error": e.code, "text": e.read().decode()[:400]}
        series.extend(body.get("timeSeries", []))
        page = body.get("nextPageToken")
        if not page:
            return {"series": series}


def main():
    start, end = sys.argv[1], sys.argv[2]
    os.makedirs(OUT, exist_ok=True)
    tok = token()
    import time
    for name, (metric, aligner, reducer, group) in METRICS.items():
        path = os.path.join(OUT, name + ".json")
        if os.path.exists(path) and "error" not in json.load(open(path)):
            continue
        for attempt in range(6):
            res = fetch(tok, metric, aligner, reducer, group, start, end)
            if res.get("error") != 429:
                break
            time.sleep(65)
        with open(os.path.join(OUT, name + ".json"), "w") as fh:
            json.dump(res, fh)
        if "error" in res:
            print(name, "ERROR", res["error"], res["text"][:200])
        else:
            print(name, len(res["series"]), "series",
                  sum(len(s.get("points", [])) for s in res["series"]), "points")


if __name__ == "__main__":
    main()
