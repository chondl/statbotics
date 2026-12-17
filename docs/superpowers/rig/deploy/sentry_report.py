#!/usr/bin/env python3
"""The rig's and the workflows' sender to Sentry (interfaces 5.2). Standard library only.

    sentry_report.py workflow --dsn DSN --release COMMIT --name WORKFLOW --run RUN_URL --job JOB
    sentry_report.py run      --dsn DSN --release COMMIT --step NAME --log SHIP_LOG -- COMMAND ARGS...
    sentry_report.py checkin  --dsn DSN --monitor SLUG --status in_progress|ok|error
    sentry_report.py test     --dsn DSN --release COMMIT [--mark MARK]

Every report follows the report rule (DEPLOY.md, "What a report says"): its title says in
plain words what happened, to what, and the cause where known; the first thing to do, where
it is known, is the message's second line; tags `part`, `kind` and `subject`; a fingerprint
that names the fault, not the title's words.

`test` sends one error and one log line, both ending in MARK when given.

`run` runs the command and passes its output through; when the command exits non-zero it
sends one Sentry error titled `Deploy failed at NAME (release <12 hex>)` with the last 50
lines, the values of the secret variables in SECRET_VARS replaced by `[removed]`, and the
ship log's file name, and exits with the command's code; when the command passes it resolves
the step's open issue with SENTRY_AUTH_TOKEN, where that is set (resolve_passed_step). `workflow` is a failed GitHub
workflow run: `Workflow failed: WORKFLOW`, with the run's address. A send that Sentry
refuses, that fails or that times out prints `sentry: not sent: …`
and never changes an exit code (F13.4: Sentry being down must not stop the mirror), except
in `test`, whose job is to prove delivery: it exits 1 when its error is not accepted. An
empty DSN fails, naming the setting that holds it.
"""
import argparse
import collections
import http.client
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import NamedTuple

import sentry_setup

CLIENT = "statbotics-rig/1"
LAST_LINES = 50
SECRET_VARS = ("TBA_AUTH_KEY", "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "CLOUDFLARE_API_TOKEN",
               "SENTRY_AUTH_TOKEN", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")


class Dsn(NamedTuple):
    raw: str
    scheme: str
    public_key: str
    host: str
    project: str

    @property
    def base(self):
        return f"{self.scheme}://{self.host}"


def parse_dsn(dsn):
    if not dsn:
        sys.exit("sentry_report: the DSN is empty; SENTRY_DSN_SERVER in docs/superpowers/rig/deploy/ship.env "
                 "is written by make sentry-setup")
    u = urllib.parse.urlsplit(dsn)
    host = u.hostname + (f":{u.port}" if u.port else "")
    project = u.path.strip("/").split("/")[-1]
    if not (u.scheme and u.username and project):
        sys.exit("sentry_report: the DSN is not of the form SCHEME://KEY@HOST/PROJECT")
    return Dsn(dsn, u.scheme, u.username, host, project)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def event(title, release, tags, fingerprint, lines=None, first_step=None, environment=None):
    """One Sentry error. Sentry titles an event with no exception by its message's first
    line; `fingerprint` groups it, so a title can be reworded without opening a new issue.
    `environment` `test` marks a test report (the issue hygiene design)."""
    ev = {
        "event_id": uuid.uuid4().hex,
        "timestamp": now_iso(),
        "platform": "other",
        "level": "error",
        "logger": "rig",
        "release": release,
        "logentry": {"formatted": title if first_step is None else f"{title}\n{first_step}"},
        "fingerprint": list(fingerprint),
        "tags": dict(tags),
    }
    if lines is not None:
        ev["extra"] = {"lines": lines}
    if environment is not None:
        ev["environment"] = environment
    return ev


def envelope(ev, dsn):
    header = {"event_id": ev["event_id"], "dsn": dsn.raw, "sent_at": now_iso()}
    body = json.dumps(ev).encode()
    item = {"type": "event", "length": len(body)}
    return b"\n".join([json.dumps(header).encode(), json.dumps(item).encode(), body]) + b"\n"


def log_line(body, release, attributes=None):
    """One Sentry log line at level warn, its attributes typed as the SDK types them. It needs
    a trace id: Sentry answers 200 to a line without one and then discards it (seen Tue 12-15)."""
    attrs = {k: {"value": v, "type": "string"} for k, v in dict(attributes or {}).items()}
    attrs["sentry.release"] = {"value": release, "type": "string"}
    attrs["sentry.severity_text"] = {"value": "warn", "type": "string"}
    attrs["sentry.severity_number"] = {"value": 13, "type": "integer"}
    return {"timestamp": datetime.now(timezone.utc).timestamp(), "level": "warn", "body": body,
            "attributes": attrs, "trace_id": uuid.uuid4().hex}


def log_envelope(line):
    """An envelope of one log line, as sentry-sdk 2.78.0 builds one (seen accepted Tue 12-15)."""
    payload = json.dumps({"version": 2, "items": [line]}).encode()
    item = {"type": "log", "item_count": 1, "content_type": "application/vnd.sentry.items.log+json"}
    return b"\n".join([json.dumps({"sent_at": now_iso()}).encode(), json.dumps(item).encode(), payload]) + b"\n"


def _reason(e):
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        return f"{type(e.reason).__name__}: {e.reason}"
    if isinstance(e, TimeoutError):  # socket.timeout is TimeoutError
        return "timeout"
    return type(e).__name__


def send(url, body, opener=urllib.request.urlopen, timeout_s=10.0, headers=None, method="POST"):
    """True when Sentry accepted; otherwise prints why and answers False."""
    req = urllib.request.Request(url, data=body if method == "POST" else None, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    req.add_header("User-Agent", CLIENT)
    try:
        with opener(req, timeout=timeout_s) as resp:
            resp.read()
        return True
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"sentry: not sent: {_reason(e)}", flush=True)
        return False


def send_envelope(body, dsn, opener):
    auth = f"Sentry sentry_version=7, sentry_key={dsn.public_key}, sentry_client={CLIENT}"
    return send(f"{dsn.base}/api/{dsn.project}/envelope/", body, opener=opener,
                headers={"Content-Type": "application/x-sentry-envelope", "X-Sentry-Auth": auth})


def send_event(ev, dsn, opener):
    return send_envelope(envelope(ev, dsn), dsn, opener)


def redact(text):
    for name in SECRET_VARS:
        if name in os.environ and os.environ[name]:
            text = text.replace(os.environ[name], "[removed]")
    return text


# Steps of `make ship` that are checks a person can run again on their own.
RERUNNABLE = ("ship-check", "check-prepared", "failure-check")


def step_failed(step, release, ship_log, lines):
    """A failed step of `make ship`. Its fingerprint is the first reports' title, so each
    step keeps the one issue it has had since the first ship."""
    first_step = f"First step: read the ship log {ship_log}"
    if step in RERUNNABLE:
        first_step += f"; run `make {step}`"
    return event(f"Deploy failed at {step} (release {release[:12]})", release,
                 {"part": "deploy", "kind": "step-failed", "subject": step, "ship_log": ship_log},
                 [f"ship step failed: {step}"], lines=lines, first_step=first_step + ".")


def workflow_failed(name, release, run, job):
    """A failed GitHub workflow run; fingerprint as `step_failed`'s."""
    return event(f"Workflow failed: {name}", release,
                 {"part": "workflow", "kind": "workflow-failed", "subject": name, "run": run, "job": job},
                 [f"workflow failed: {name}"], first_step=f"First step: open the run {run}.")


def resolve_passed_step(step, environ, opener):
    """A step that passed resolves its own open issue (`Deploy failed at STEP`), so the issue
    list holds a deploy failure only until the step next passes (the issue hygiene design,
    docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md); a later failure of the
    step reopens it as a regression. It reads Sentry's interface with SENTRY_AUTH_TOKEN; a
    missing token, or a Sentry that cannot be asked, is printed and changes no exit code
    (F13.4). Prints nothing when the step has no open issue."""
    if "SENTRY_AUTH_TOKEN" not in environ or not environ["SENTRY_AUTH_TOKEN"]:
        print("sentry: a passed step's issue not looked at: SENTRY_AUTH_TOKEN is not set", flush=True)
        return
    settings = sentry_setup.read_settings(sentry_setup.SETTINGS)
    org = settings["SENTRY_ORG"]
    api = sentry_setup.Sentry(settings["SENTRY_HOST"], environ["SENTRY_AUTH_TOKEN"], opener)
    try:
        # Only the mirror's two projects: another project's issue with the same tags stays.
        mirror, why = sentry_setup.mirror_projects(api, settings)
        if mirror is None:
            print(f"sentry: a passed step's issue not looked at: {why}", flush=True)
            return
        status, found = sentry_setup._issues(api, mirror, f"is:unresolved kind:step-failed subject:{step}")
        if status != 200:
            print(f"sentry: a passed step's issue not looked at: {sentry_setup.detail(status, found)}", flush=True)
            return
        for issue in found:
            status, answer = api.call("PUT", f"organizations/{org}/issues/", sentry_setup.RESOLVED,
                                      query={"id": issue["id"]})
            if status in (200, 204):
                print(f"sentry: resolved {issue['shortId']}: {step} passed", flush=True)
            else:
                print(f"sentry: {issue['shortId']} not resolved: {sentry_setup.detail(status, answer)}", flush=True)
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
        # HTTPException: an answer cut short (IncompleteRead) or not HTTP at all.
        print(f"sentry: a passed step's issue not looked at: {_reason(e)}", flush=True)


def run_command(args, step, ship_log, dsn, release, opener, environ):
    last = collections.deque(maxlen=LAST_LINES)
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                          bufsize=1) as proc:
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            last.append(line.rstrip("\n"))
        code = proc.wait()
    if code != 0:
        lines = redact("\n".join(last))
        send_event(step_failed(step, release, os.path.basename(ship_log), lines), dsn, opener)
    else:
        resolve_passed_step(step, environ, opener)
    return code


def main(argv=None, opener=urllib.request.urlopen, environ=os.environ):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        i = argv.index("--")
        argv, command = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("workflow")
    w.add_argument("--name", required=True)
    w.add_argument("--run", required=True)
    w.add_argument("--job", required=True)
    r = sub.add_parser("run")
    r.add_argument("--step", required=True)
    r.add_argument("--log", required=True)
    c = sub.add_parser("checkin")
    c.add_argument("--monitor", required=True)
    c.add_argument("--status", required=True, choices=["in_progress", "ok", "error"])
    t = sub.add_parser("test")
    t.add_argument("--mark", default="")
    for p in (w, r, c, t):
        p.add_argument("--dsn", required=True)
    for p in (w, r, t):
        p.add_argument("--release", required=True)
    a = ap.parse_args(argv)
    dsn = parse_dsn(a.dsn)
    if a.cmd == "run":
        if not command:
            sys.exit("sentry_report: run needs a command after --")
        return run_command(command, a.step, a.log, dsn, a.release, opener, environ)
    if a.cmd == "workflow":
        send_event(workflow_failed(a.name, a.release, a.run, a.job), dsn, opener)
    elif a.cmd == "test":
        # The test's job is to prove delivery: a send not accepted fails it. One issue for
        # every test report, whatever its release or mark.
        mark = f" {a.mark}" if a.mark else ""
        ev = event(f"Test report from the deploy rig (release {a.release[:12]}){mark}", a.release,
                   {"part": "deploy", "kind": "test"}, ["rig test error"], environment="test")
        line = log_line(f"Test log line from the deploy rig (release {a.release[:12]}){mark}", a.release,
                        {"part": "deploy", "kind": "test"})
        sent = [send_event(ev, dsn, opener), send_envelope(log_envelope(line), dsn, opener)]
        if not all(sent):
            return 1
    else:
        url = f"{dsn.base}/api/{dsn.project}/cron/{a.monitor}/{dsn.public_key}/?status={a.status}"
        send(url, None, opener=opener, method="GET")
    return 0


if __name__ == "__main__":
    sys.exit(main())
