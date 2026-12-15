"""Pull Cloud Run request logs (and stdout lines) for statbotics-api, one file per UTC
6-hour window, read-only. Usage: python3 pull.py requests|stdout START_ISO END_ISO"""
import datetime as dt
import os
import subprocess
import sys

OUT = "/tmp/claude-1000/s/048246113061/scratchpad/latency/raw"
BASE = 'resource.type="cloud_run_revision" AND resource.labels.service_name="statbotics-api"'
KINDS = {
    "requests": (
        BASE + ' AND logName="projects/statbotics-staging/logs/run.googleapis.com%2Frequests"',
        "csv[no-heading](timestamp,httpRequest.latency,httpRequest.status,"
        "httpRequest.requestMethod,httpRequest.requestUrl,httpRequest.userAgent,"
        "labels.instanceId,httpRequest.remoteIp,resource.labels.revision_name,"
        "httpRequest.responseSize)",
    ),
    "stdout": (
        BASE + ' AND logName="projects/statbotics-staging/logs/run.googleapis.com%2Fstdout"'
        ' AND (textPayload:"CYCLE" OR textPayload:"PIPELINE" OR textPayload:"GC v2"'
        ' OR textPayload:"Write Snapshot" OR textPayload:"ICONS" OR textPayload:"Publish Teams"'
        ' OR textPayload:"YEAR EPOCH" OR textPayload:"Read Snapshot" OR textPayload:"TBA cache: hydrated")',
        "csv[no-heading](timestamp,labels.instanceId,textPayload)",
    ),
    "system": (
        BASE + ' AND (logName="projects/statbotics-staging/logs/run.googleapis.com%2Fvarlog%2Fsystem"'
        ' OR logName="projects/statbotics-staging/logs/run.googleapis.com%2Fstderr")'
        ' AND (textPayload:"Starting new instance" OR textPayload:"shutting down"'
        ' OR textPayload:"memory" OR textPayload:"WORKER TIMEOUT" OR textPayload:"Booting worker"'
        ' OR textPayload:"exceeded" OR textPayload:"Started server process" OR textPayload:"SIGKILL")',
        "csv[no-heading](timestamp,logName,labels.instanceId,textPayload)",
    ),
}


def main():
    kind, start, end = sys.argv[1], sys.argv[2], sys.argv[3]
    filt, fmt = KINDS[kind]
    t = dt.datetime.fromisoformat(start)
    stop = dt.datetime.fromisoformat(end)
    step = dt.timedelta(hours=6 if kind == "requests" else 24)
    os.makedirs(os.path.join(OUT, kind), exist_ok=True)
    while t < stop:
        u = min(t + step, stop)
        path = os.path.join(OUT, kind, t.strftime("%Y%m%dT%H") + ".csv")
        if os.path.exists(path) and os.path.getsize(path) > 0 and u < stop:
            t = u
            continue
        f = (filt + f' AND timestamp>="{t.isoformat()}Z" AND timestamp<"{u.isoformat()}Z"')
        with open(path + ".part", "w") as fh:
            r = subprocess.run(
                ["gcloud", "logging", "read", f, "--project", "statbotics-staging",
                 "--order=asc", "--limit", "10000000", "--format", fmt],
                stdout=fh, stderr=subprocess.PIPE, text=True)
        if r.returncode != 0:
            print("FAILED", path, r.stderr[:500], flush=True)
            sys.exit(1)
        os.replace(path + ".part", path)
        n = sum(1 for _ in open(path))
        print(path, n, flush=True)
        t = u


if __name__ == "__main__":
    main()
