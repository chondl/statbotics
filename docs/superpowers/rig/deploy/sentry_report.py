#!/usr/bin/env python3
"""The rig's and the workflows' sender to Sentry (interfaces 5.2). Standard library only.

    sentry_report.py error   --dsn DSN --release COMMIT --title TEXT [--tag k=v ...] [--file LINES_FILE]
    sentry_report.py run     --dsn DSN --release COMMIT --step NAME -- COMMAND ARGS...
    sentry_report.py checkin --dsn DSN --monitor SLUG --status in_progress|ok|error
    sentry_report.py test    --dsn DSN --release COMMIT [--mark MARK]

`test` sends one error and one log line, both ending in MARK when given.

`run` runs the command and passes its output through; when the command exits non-zero it
sends one Sentry error titled `ship step failed: NAME` with the last 50 lines, the values of
the secret variables in SECRET_VARS replaced by `[removed]`, and exits with the command's
code. A send that Sentry refuses, that fails or that times out prints `sentry: not sent: …`
and never changes an exit code (F13.4: Sentry being down must not stop the mirror), except
in `test`, whose job is to prove delivery: it exits 1 when its error is not accepted. An
empty DSN fails, naming the setting that holds it.
"""
import argparse
import collections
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

CLIENT = "statbotics-rig/1"
LAST_LINES = 50
SECRET_VARS = ("TBA_AUTH_KEY", "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "SENTRY_AUTH_TOKEN",
               "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")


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


def event(title, release, tags=None, lines=None):
    ev = {
        "event_id": uuid.uuid4().hex,
        "timestamp": now_iso(),
        "platform": "other",
        "level": "error",
        "logger": "rig",
        "release": release,
        "logentry": {"formatted": title},
        "fingerprint": [title],
        "tags": dict(tags or {}),
    }
    if lines is not None:
        ev["extra"] = {"lines": lines}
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


def run_command(args, step, dsn, release, opener):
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
        send_event(event(f"ship step failed: {step}", release, {"step": step}, lines), dsn, opener)
    return code


def _tags(pairs):
    out = {}
    for p in pairs or []:
        k, sep, v = p.partition("=")
        if not sep:
            sys.exit(f"sentry_report: a tag is k=v, not {p!r}")
        out[k] = v
    return out


def main(argv=None, opener=urllib.request.urlopen):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        i = argv.index("--")
        argv, command = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("error")
    e.add_argument("--title", required=True)
    e.add_argument("--tag", action="append")
    e.add_argument("--file")
    r = sub.add_parser("run")
    r.add_argument("--step", required=True)
    c = sub.add_parser("checkin")
    c.add_argument("--monitor", required=True)
    c.add_argument("--status", required=True, choices=["in_progress", "ok", "error"])
    t = sub.add_parser("test")
    t.add_argument("--mark", default="")
    for p in (e, r, c, t):
        p.add_argument("--dsn", required=True)
    for p in (e, r, t):
        p.add_argument("--release", required=True)
    a = ap.parse_args(argv)
    dsn = parse_dsn(a.dsn)
    if a.cmd == "run":
        if not command:
            sys.exit("sentry_report: run needs a command after --")
        return run_command(command, a.step, dsn, a.release, opener)
    if a.cmd == "error":
        lines = None
        if a.file:
            with open(a.file) as f:
                lines = redact("\n".join(f.read().splitlines()[-LAST_LINES:]))
        send_event(event(a.title, a.release, _tags(a.tag), lines), dsn, opener)
    elif a.cmd == "test":
        # The test's job is to prove delivery: a send not accepted fails it.
        mark = f" {a.mark}" if a.mark else ""
        sent = [send_event(event(f"rig test error{mark}", a.release, {"test": "rig"}), dsn, opener),
                send_envelope(log_envelope(log_line(f"rig test log line{mark}", a.release, {"kind": "test"})),
                              dsn, opener)]
        if not all(sent):
            return 1
    else:
        url = f"{dsn.base}/api/{dsn.project}/cron/{a.monitor}/{dsn.public_key}/?status={a.status}"
        send(url, None, opener=opener, method="GET")
    return 0


if __name__ == "__main__":
    sys.exit(main())
