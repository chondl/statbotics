#!/usr/bin/env python3
"""The rig's side of the failure record (interfaces 2, 3, 4 and 7.3). Standard library only.

    failure_check.py --url URL [--since ISO]               # ask the failure check
    failure_check.py --url URL --ran-since ISO [--sources a,b,…]
    failure_check.py --init --bucket BUCKET                # _started.json, and the judged group's missing starts
    failure_check.py --judged-since tick|watcher --bucket BUCKET
    failure_check.py --pause HOURS --by NAME --bucket BUCKET
    failure_check.py --unpause --bucket BUCKET

The failure check (`GET {URL}/v3/data/failures`) is asked up to three times, each try up to
30 s, so an instance that is still starting is waited for; no answer after the third try is
failing. One line is printed per failing or standing item; the last line is
`failure-check: ok` or `failure-check: N failing`, and the exit status is non-zero exactly
when something is failing. With `--since`, a failure first recorded before that time, or a
source already late before it, is standing and does not fail.

`--ran-since` reads `/info`'s `FAILURES` and exits 0 only when every named source (by default
every source with a scheduled job in sources.json) has its `last_finished` after that time.

Judging starts (the watcher-in-production plan, interface 3): `_started.json` holds
`"sources": {"<name>": "<iso>"}`, the moment each source began to be judged. In production the
failure check judges the group of sources the switch record (`watcher/writer_state.json`) names,
each rule counting from the later of the source's own time and its start, and a judged source
with no start is the failing item `no-start`. `--judged-since GROUP` writes every source of the
group (`tick` or `watcher`) as now, keeping every other entry: writer_switch.py calls it (or
`judged_since`) just before the record moves to that writer. `--init` (the ship's step
failure-init) writes `_started.json` when absent and adds, as the file's own `started`, the
start of each source of the group the switch record judges that has none (so the first ship
neither hides a source already going late nor restarts its clock); under `switching` and `returning` the judged
source is `writer-switch`, which is judged from the record alone and needs no start. Both write
over the ETag read (`r2_api.put_conditional`, through R2's S3 interface, which refuses a write
whose condition does not hold), reading again after another writer, three tries.

`--init`, `--judged-since`, `--pause` and `--unpause` write the private bucket through
r2_api.py with the Cloudflare token (`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`,
`POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`), the conditional writes signed with the S3 key derived
from it.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import r2_api
import writer_state

USER_AGENT = "statbotics-rig/1 (failure_check)"
TRIES = 3
TRY_TIMEOUT_S = 30.0
RETRY_WAIT_S = 10.0
SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..",
                            "backend", "src", "failures", "sources.json")
STARTED_KEY = "failures/_started.json"
PAUSE_KEY = "failures/pause.json"
# The group of sources the production failure check judges under each value of the switch
# record's `writer`, and the groups (backend/src/writer_state.py BY_WRITER and GROUPS; both held
# to backend/tests/data/writer_state_contract.json's `judged`).
BY_WRITER = {"tick": "tick", "watcher": "watcher", "switching": "writer-switch", "returning": "writer-switch"}
GROUPS = {
    "tick": ("tick", "cycle-current", "cycle-trailing", "job-blob-collection", "job-tba-sweep", "job-team-refresh",
             "job-icon-update", "job-reprocess", "job-row-store-fill", "job-replay", "job-season-figures-fill", "api"),
    "watcher": ("watcher", "watcher-nightly", "starter", "past-season-run", "api"),
    "writer-switch": ("writer-switch",),
}
# The sources judged from the switch record alone, with no judging start.
NO_START = ("writer-switch",)
WRITE_TRIES = 3


class NoAnswer(Exception):
    pass


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _get(url, opener, timeout_s, ok_statuses):
    """(status, parsed JSON) of a GET; an HTTP error whose status is in ok_statuses is an answer."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with opener(req, timeout=timeout_s) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code not in ok_statuses:
            raise
        return e.code, json.loads(e.read())


def ask(url, opener, timeout_s, wait, ok_statuses=(200,)):
    """The answer of the first of TRIES tries that answers; NoAnswer after the last."""
    for attempt in range(TRIES):
        try:
            return _get(url, opener, timeout_s, ok_statuses)
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"try {attempt + 1} of {TRIES}: {getattr(e, 'code', '') or type(e).__name__}", flush=True)
            if attempt + 1 < TRIES:
                wait(RETRY_WAIT_S)
    raise NoAnswer(url)


def _line(prefix, it):
    """`failing: SOURCE REASON KIND SUBJECT since AT`, `-` where the item has no kind or subject."""
    words = [it["source"], it["reason"], it["kind"] or "-", it["subject"] or "-"]
    return f"{prefix}: {' '.join(words)}" + (f" since {it['at']}" if it["at"] else "")


def check(url, since, opener, timeout_s, wait):
    query = "?" + urllib.parse.urlencode({"since": since}) if since else ""
    try:
        _, answer = ask(f"{url}/v3/data/failures{query}", opener, timeout_s, wait, ok_statuses=(200, 503))
    except NoAnswer:
        print(f"failing: no answer from the failure check after {TRIES} tries")
        print("failure-check: 1 failing", flush=True)
        sys.exit(1)
    if not (isinstance(answer, dict) and isinstance(answer.get("failing"), list)
            and isinstance(answer.get("standing"), list)):
        print(f"failing: the failure check answered something other than its report: {str(answer)[:200]}")
        print("failure-check: 1 failing", flush=True)
        sys.exit(1)
    failing, standing = answer["failing"], answer["standing"]
    for it in failing:
        print(_line("failing", it))
    for it in standing:
        print(_line("standing", it))
    if answer.get("paused_until"):
        print(f"paused until {answer['paused_until']}")
    print("failure-check: ok" if not failing else f"failure-check: {len(failing)} failing")
    return 1 if failing else 0


def scheduled_sources(path=SOURCES_FILE):
    with open(path) as f:
        sources = json.load(f)["sources"]
    return [s["name"] for s in sources if s["job"]], [s["name"] for s in sources]


def ran_since(url, since, names, opener, timeout_s, wait):
    try:
        _, info = ask(f"{url}/info", opener, timeout_s, wait)
    except NoAnswer:
        print(f"ran-since: no answer from {url}/info after {TRIES} tries", flush=True)
        sys.exit(1)
    record = info["FAILURES"]
    behind = 0
    for name in names:
        finished = (record.get(name) or {}).get("last_finished")
        if finished:
            print(f"{name}: last finished {finished}")
        else:
            print(f"{name}: never finished")
        if not finished or parse_iso(finished) <= parse_iso(since):
            behind += 1
    print("ran-since: ok" if not behind else f"ran-since: {behind} not finished since {since}")
    return 1 if behind else 0


def _update_started(r2, now, change):
    """Read `_started.json` (a new one started now when absent), apply `change(body)` to it, and
    write it over the ETag read if `change` answered True; another writer between the read and
    the write is read again, WRITE_TRIES tries, then `r2_api.Conflict` is raised. Answers
    (body as written or left, whether it was written, whether it was absent)."""
    for attempt in range(WRITE_TRIES):
        got = r2.get_tagged(STARTED_KEY)
        if got is None:
            body, etag = {"schema": 1, "started": iso(now)}, None
        else:
            body, etag = json.loads(got[0]), got[1]
            if not (isinstance(body, dict) and body.get("schema") == 1 and isinstance(body.get("started"), str)
                    and isinstance(body.get("sources", {}), dict)):
                raise ValueError(f"{STARTED_KEY} is not a schema 1 start file; nothing written")
        body.setdefault("sources", {})
        if not change(body) and got is not None:
            return body, False, False
        try:
            r2.put_conditional(STARTED_KEY, json.dumps(body, sort_keys=True).encode(), etag)
            return body, True, got is None
        except r2_api.Conflict:
            print(f"failure-check: {STARTED_KEY} changed since it was read (try {attempt + 1} of {WRITE_TRIES})")
    raise r2_api.Conflict(f"{STARTED_KEY}: changed by another writer at each of {WRITE_TRIES} tries")


def init(r2, now):
    """The ship's failure-init: `_started.json` when absent, and the judging start, as the file's own `started`, of
    each source of the group the switch record judges that has none. A switch record that does
    not parse raises (`writer_state.BadRecord`), writing nothing."""
    record, _ = writer_state.read(r2)
    group = BY_WRITER[record["writer"]]
    wanted = [n for n in GROUPS[group] if n not in NO_START]
    added = []

    def change(body):
        # The file's own start, the moment the check began judging every source: a source already
        # going late keeps its clock (a start written as now would restart it and hide it again).
        added[:] = [n for n in wanted if n not in body["sources"]]
        for name in added:
            body["sources"][name] = body["started"]
        return bool(added)

    body, written, was_absent = _update_started(r2, now, change)
    if was_absent:
        print(f"failure-check: {STARTED_KEY} written (started {iso(now)}, {len(added)} judging starts of {group})")
    elif written:
        print(f"failure-check: {STARTED_KEY}: judging starts added for {', '.join(added)} ({group}, "
              f"{body['started']}, the file's start)")
    else:
        print(f"failure-check: {STARTED_KEY} already present (started {body['started']}, every source of {group} "
              f"has its judging start)")
    return 0


def judged_since(r2, group, now):
    """Every source of `group` (`tick` or `watcher`) judged from `now`: its judging start
    written as now, every other entry kept. writer_switch.py runs it just before the switch
    record moves to that writer."""
    names = list(GROUPS[group])

    def change(body):
        for name in names:
            body["sources"][name] = iso(now)
        return True

    _update_started(r2, now, change)
    print(f"failure-check: judging starts of {group} written ({len(names)} sources, {iso(now)})")
    return 0


def pause(r2, hours, by, now):
    until = now + timedelta(hours=hours)
    r2.put(PAUSE_KEY, json.dumps({"schema": 1, "until": iso(until), "by": by, "written": iso(now)}).encode())
    print(f"pause window written: until {iso(until)} ({by})")
    return 0


def unpause(r2):
    r2.delete(PAUSE_KEY)
    print("pause window deleted")
    return 0


def main(argv=None, opener=urllib.request.urlopen, r2=None, now=lambda: datetime.now(timezone.utc),
         wait=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url")
    ap.add_argument("--since")
    ap.add_argument("--ran-since")
    ap.add_argument("--sources")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--judged-since", choices=["tick", "watcher"], metavar="GROUP")
    ap.add_argument("--pause", type=float, metavar="HOURS")
    ap.add_argument("--by", choices=["pause-cron", "reprocess-year", "row-store-fill"])
    ap.add_argument("--unpause", action="store_true")
    ap.add_argument("--bucket")
    ap.add_argument("--try-timeout", type=float, default=TRY_TIMEOUT_S)
    ap.add_argument("--sources-file", default=SOURCES_FILE, help=argparse.SUPPRESS)
    ap.add_argument("--api", default=r2_api.API, help=argparse.SUPPRESS)  # tests point it at a local fake
    ap.add_argument("--s3", help=argparse.SUPPRESS)  # R2's S3 interface; tests point it at a local fake
    a = ap.parse_args(argv)

    if a.init or a.judged_since or a.pause is not None or a.unpause:
        if not a.bucket:
            ap.error("--init, --judged-since, --pause and --unpause need --bucket")
        bucket = r2 or r2_api.from_environment(a.bucket, a.api, a.s3)
        if a.init:
            return init(bucket, now())
        if a.judged_since:
            return judged_since(bucket, a.judged_since, now())
        if a.unpause:
            return unpause(bucket)
        if not a.by:
            ap.error("--pause needs --by")
        return pause(bucket, a.pause, a.by, now())

    if not a.url:
        ap.error("--url is required")
    url = a.url.rstrip("/")
    if a.ran_since:
        with_job, every = scheduled_sources(a.sources_file)
        names = a.sources.split(",") if a.sources else with_job
        unknown = [n for n in names if n not in every]
        if unknown:
            sys.exit(f"failure_check: no such source: {', '.join(unknown)}")
        return ran_since(url, a.ran_since, names, opener, a.try_timeout, wait)
    return check(url, a.since, opener, a.try_timeout, wait)


if __name__ == "__main__":
    sys.exit(main())
