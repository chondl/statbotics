#!/usr/bin/env python3
"""The watcher's size and speed in a Cloudflare container (the watcher plan's unit 1), run by
`make watcher-measure` through `deploy.sh matchday-measure`.

    python3 measure_watcher.py measure --out DIR --data DIR [--sizes 1x2048,1x4096,2x4096]
                                       [--restart-only 1x8192]
    python3 measure_watcher.py remove   # the Worker, the container application, the image and
                                        # every object under measure/, whatever is left

Not named watcher_measure: that is the backend's measurement package, and a backend test puts
this folder on the import path.

`measure` builds the measurement image (backend/watcher_measure/image.py), deploys the
measuring Worker with its container application, sets its secrets from the rehearsal's own,
runs the measurement once per size (one after another: each run sends rows to the rehearsal's
row store), then stops one instance mid-run and times a new start, writes one JSON file per
run into DIR, and removes everything it made, also when a step fails.

Every name it creates, changes or removes is the rehearsal's: the Worker, the container
application and the image repository are `statbotics-matchday-measure`, the bucket is
`statbotics-matchday-site` (objects under `measure/` only), and each is checked by
`rehearsal_name` before any call. The rehearsal's secrets it reads from Google's secret store
are matchday.env's `MATCHDAY_R2_KEY_ID_SECRET`, `MATCHDAY_R2_SECRET_SECRET`,
`MATCHDAY_ROW_STORE_TOKEN_SECRET` and `MATCHDAY_TBA_KEY_SECRET` (the stand-in's key, which
the cycles' asking sends to the rehearsal's stand-in); each value goes from one process's output to another's
input and is never printed or passed as an argument.

Needs `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`,
`PROJECT_ID`, gcloud, crane, uv and npx. Standard library only."""
import argparse
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_api  # noqa: E402

REPO = HERE.parents[3]
BACKEND = REPO / "backend"
WORKER_DIR = BACKEND / "watcher_measure" / "worker"
MATCHDAY_ENV = BACKEND / "matchday" / "matchday.env"
NAME = "statbotics-matchday-measure"
IMAGE_NAME = "measure"
SITE_BUCKET_VAR = "MATCHDAY_R2_BUCKET"
PREFIX = "measure/"
WRANGLER = ["npx", "--yes", "wrangler@4"]
COMPATIBILITY_DATE = "2026-12-01"
# The plan's shapes (1 vCPU with 2 GiB, 1 vCPU with 4 GiB, 2 vCPU with 4 GiB; the nightly
# pass's 4 GiB is the second), and larger shapes of 1 and 2 vCPU, because the full render as
# built held over 4 GiB (measured before the first full run), so that the cycle on one and on
# two vCPU is timed whatever the smaller shapes hold. Every shape has 8 GB of disk.
DEFAULT_SIZES = "1x2048,1x4096,2x4096,1x6144,1x8192,2x8192"
PHASE_BOUND_S = 40 * 60
PINNED_S = 180
POLL_S = 3.0
USER_AGENT = "statbotics-rig/1 (watcher_measure)"
# Cloudflare's error code for "This Worker does not exist on your account." (seen Wed 2026-12-23).
ABSENT_WORKER = 10007


def rehearsal_name(name):
    """`name`, refused unless it is the rehearsal's own (`statbotics-matchday…` or
    `matchday-…`), as deploy.sh's `matchday_name`."""
    if name == "statbotics-matchday" or name.startswith("statbotics-matchday-") or name.startswith("matchday-"):
        return name
    raise SystemExit(f"ERROR: {name!r} is not a name of the match-day rehearsal; refused")


def need(name):
    if name not in os.environ or not os.environ[name]:
        raise SystemExit(f"ERROR: {name} is not set")
    return os.environ[name]


def matchday_names(path=MATCHDAY_ENV):
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            k, _, v = line.partition("=")
            out[k] = v
    return out


def parse_sizes(text):
    """`1x2048,2x4096` as [(vcpu, memory_mib, label)]."""
    out = []
    for part in text.split(","):
        vcpu, _, mib = part.partition("x")
        if not vcpu.isdigit() or not mib.isdigit():
            raise SystemExit(f"ERROR: size {part!r} is not VCPUxMEMORY_MIB")
        v, m = int(vcpu), int(mib)
        label = f"{v}vcpu-{m // 1024}gib" if m % 1024 == 0 else f"{v}vcpu-{m}mib"
        out.append((v, m, label))
    return out


def wrangler_config(image_ref, account_id, stand_in_url):
    """The measuring Worker's configuration: one Durable Object class with one container
    application under the `durable_object` scheduling policy, the image digest-pinned."""
    if "@sha256:" not in image_ref:
        raise SystemExit(f"ERROR: the image {image_ref!r} is not digest-pinned")
    return {
        "name": rehearsal_name(NAME),
        "main": str(WORKER_DIR / "index.js"),
        "account_id": account_id,
        "compatibility_date": COMPATIBILITY_DATE,
        "workers_dev": True,
        "vars": {"IMAGE_NAME": IMAGE_NAME, "STAND_IN_URL": stand_in_url},
        "containers": [{
            "name": rehearsal_name(NAME),
            "class_name": "MeasureBox",
            "scheduling_policy": "durable_object",
            "images": {IMAGE_NAME: {"image": image_ref}},
        }],
        "durable_objects": {"bindings": [{"name": "MEASURE_BOX", "class_name": "MeasureBox"}]},
        "migrations": [{"tag": "v1", "new_sqlite_classes": ["MeasureBox"]}],
    }


class Cloudflare:
    """wrangler and Cloudflare's interface with the Popcorn Penguins token."""

    def __init__(self):
        self.token = need("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN")
        self.account = need("POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID")
        self.env = dict(os.environ, CLOUDFLARE_API_TOKEN=self.token, CLOUDFLARE_ACCOUNT_ID=self.account)

    def wrangler(self, args, input_text=None, check=True):
        # stdin is always given (empty when there is nothing to send): wrangler waited on an
        # inherited stdin that never closed when run from a background job (Wed 2026-12-23).
        return subprocess.run(WRANGLER + args, env=self.env, input=input_text if input_text is not None else "",
                              capture_output=True, text=True, check=check, timeout=900)

    def api(self, path):
        req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{self.account}{path}",
                                     headers={"Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def delete_worker(self, name):
        """`deleted` or `absent`. Through Cloudflare's interface, not `wrangler delete`, which
        also asks for the account's KV namespaces, a right this token does not hold (it
        answered 10000, Authentication error, after deleting the script)."""
        req = urllib.request.Request(
            f"https://api.cloudflare.com/client/v4/accounts/{self.account}/workers/scripts/{rehearsal_name(name)}"
            "?force=true", method="DELETE",
            headers={"Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return "deleted" if json.loads(r.read())["success"] else "not deleted"
        except urllib.error.HTTPError as e:
            answer = Box.body(e.read())
            if [x.get("code") for x in answer.get("errors") or []] == [ABSENT_WORKER]:
                return "absent"
            raise SystemExit(f"ERROR: deleting the Worker {name} answered {e.code}: {json.dumps(answer)[:500]}")

    def clean_measure(self):
        """Every object under measure/ of the rehearsal's site bucket removed by the backend's
        `python -m watcher_measure clean` (S3 deletes of 1,000 keys a call through
        `site_store.R2Mirror`, whose guard holds it to the rehearsal's buckets), with the
        rehearsal's R2 key from Google's secret store in its environment. Cloudflare's object
        interface deletes one key a request, under its 1,200 requests in 5 minutes: thousands
        of objects took most of an hour (Wed 2026-12-23). Returns its last line."""
        names = matchday_names()
        project = need("PROJECT_ID")
        env = dict(os.environ, MEASURE_R2_ACCOUNT_ID=self.account,
                   MEASURE_R2_KEY_ID=google_secret(names["MATCHDAY_R2_KEY_ID_SECRET"], project),
                   MEASURE_R2_SECRET=google_secret(names["MATCHDAY_R2_SECRET_SECRET"], project))
        done = subprocess.run(["uv", "run", "--directory", str(BACKEND), "--no-project", "--python", "3.11",
                               "--with-requirements", "requirements.txt", "python", "-m", "watcher_measure", "clean"],
                              env=env, input="", capture_output=True, text=True, timeout=900)
        del env
        if done.returncode != 0:
            raise SystemExit(f"ERROR: removing measure/ failed: {done.stderr.strip()[-800:]}")
        return done.stdout.strip().splitlines()[-1]

    def workers_dev_host(self):
        sub = self.api("/workers/subdomain")["result"]["subdomain"]
        return f"{rehearsal_name(NAME)}.{sub}.workers.dev"


def google_secret(name, project):
    out = subprocess.run(["gcloud", "secrets", "versions", "access", "latest", f"--secret={rehearsal_name(name)}",
                          f"--project={project}"], capture_output=True, text=True, timeout=120)
    if out.returncode != 0 or not out.stdout:
        raise SystemExit(f"ERROR: the rehearsal's secret {name} could not be read: {out.stderr.strip()[:300]}")
    return out.stdout


def stand_in_address(names, project):
    """The rehearsal's stand-in's address (its Cloud Run service, matchday.env's name)."""
    out = subprocess.run(["gcloud", "run", "services", "describe", rehearsal_name(names["MATCHDAY_STAND_IN_SERVICE"]),
                          "--region=us-central1", f"--project={project}", "--format=value(status.url)"],
                         capture_output=True, text=True, timeout=120)
    url = out.stdout.strip()
    if out.returncode != 0 or not url.startswith("https://"):
        raise SystemExit(f"ERROR: the stand-in's address could not be read: {out.stderr.strip()[:300]}")
    return url


class Box:
    """Requests to the measuring Worker."""

    def __init__(self, host, key):
        self.host = host
        self.key = key

    def call(self, method, path, timeout=360):
        req = urllib.request.Request(f"https://{self.host}{path}", method=method, data=b"" if method == "POST" else None,
                                     headers={"Authorization": f"Bearer {self.key}", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, self.body(r.read())
        except urllib.error.HTTPError as e:
            return e.code, self.body(e.read())

    @staticmethod
    def body(data):
        """The answer's JSON; an answer that is not JSON (Cloudflare's own error page) is
        kept as its first 2,000 characters under `not_json`, for the run's record."""
        text = data.decode("utf-8", "replace")
        if not text.lstrip().startswith(("{", "[")):
            return {"not_json": text[:2000]}
        return json.loads(text)


def wait_for(box, name, states, out, bound_s=PHASE_BOUND_S, limit_mb=None):
    """Polls the instance until its process reaches one of `states`, fails, or the instance
    exits; returns the last answer. Each answer's process state and phase go to `out`. A
    process whose memory stays at 97% of `limit_mb` or more for `PINNED_S` (it neither ends
    nor is killed: seen on 2 GiB, Wed 2026-12-23) is reported with `held_at_limit_s`."""
    t0 = time.monotonic()
    last = None
    pinned_since = None
    while time.monotonic() - t0 < bound_s:
        status, body = box.call("GET", f"/status?name={name}")
        if status == 200:
            last = body
            proc = body.get("process") or {}
            if limit_mb is not None and (proc.get("rss_mb") or 0) >= 0.97 * limit_mb:
                pinned_since = pinned_since or time.monotonic()
                if time.monotonic() - pinned_since >= PINNED_S:
                    last["held_at_limit_s"] = round(time.monotonic() - pinned_since, 1)
                    return last
            else:
                pinned_since = None
            out.write(f"  {name}: running={body.get('running')} state={proc.get('state')} phase={proc.get('phase')}"
                      f" rss={proc.get('rss_mb')} hwm={proc.get('rss_hwm_mb')}\n")
            out.flush()
            if proc.get("state") in states or proc.get("state") == "failed":
                return last
            if (body.get("life") or {}).get("exit") or not body.get("running"):
                return last
        time.sleep(POLL_S)
    raise SystemExit(f"ERROR: {name} reached none of {states} within {bound_s} s; last answer {json.dumps(last)[:500]}")


def wait_worker(box, bound_s=180):
    """Seconds until a new Worker's workers.dev address answers a status request (no
    container is started by it); SystemExit with its last answer past the bound."""
    t0 = time.monotonic()
    last = None
    for _ in range(max(bound_s // 5, 1)):
        try:
            last = box.call("GET", "/status?name=probe", timeout=30)
        except urllib.error.URLError as e:
            last = (None, {"error": str(e)[:300]})
        if last[0] == 200:
            return round(time.monotonic() - t0, 1)
        time.sleep(5)
    raise SystemExit(f"ERROR: the Worker did not answer within {bound_s} s; last answer {json.dumps(last)[:800]}")


def one_run(box, vcpu, mib, label, rows, r2, out):
    name = f"{label}-{int(time.time())}"
    t0 = time.monotonic()
    status, started = box.call(
        "POST", f"/start?name={name}&vcpu={vcpu}&memory_mib={mib}&rows={rows}&r2={r2}&ask=stand-in&label={label}")
    result = {"label": label, "vcpu": vcpu, "memory_mib": mib, "name": name, "start": started,
              "start_http": status, "rows": rows, "r2": r2}
    if status != 200:
        result["outcome"] = "no first answer"
        return result
    ready = wait_for(box, name, ("ready",), out, limit_mb=mib)
    result["ready_seen_s"] = round(time.monotonic() - t0, 1)
    result["at_ready"] = ready
    if (ready.get("process") or {}).get("state") != "ready":
        result["outcome"] = "held at the memory limit" if "held_at_limit_s" in ready else "did not reach ready"
        box.call("POST", f"/stop?name={name}&kill=1")
        return result
    box.call("POST", f"/run?name={name}")
    done = wait_for(box, name, ("done",), out, limit_mb=mib)
    result["final"] = done
    result["outcome"] = ("held at the memory limit" if "held_at_limit_s" in done
                         else (done.get("process") or {}).get("state") or "exited")
    box.call("POST", f"/stop?name={name}&kill=1")
    return result


def restart_run(box, vcpu, mib, label, out):
    """Starts an instance, lets it rebuild and begin measuring, kills it (SIGKILL, as a host
    stop that gives no time), and starts the same instance again: the second start's first
    answer and ready are the new start after a stop."""
    name = f"{label}-restart-{int(time.time())}"
    q = f"name={name}&vcpu={vcpu}&memory_mib={mib}&rows=fake&r2=none&ask=none&label={label}"
    first = {"start": box.call("POST", f"/start?{q}")}
    first["at_ready"] = wait_for(box, name, ("ready",), out)
    box.call("POST", f"/run?name={name}")
    # Killed mid-cycle: while the busy cycle renders its files.
    t0 = time.monotonic()
    while time.monotonic() - t0 < PHASE_BOUND_S:
        proc = box.call("GET", f"/status?name={name}")[1].get("process") or {}
        if proc.get("phase") == "render_all_busy" or proc.get("state") in ("done", "failed"):
            break
        time.sleep(1)
    first["at_kill"] = box.call("GET", f"/status?name={name}")[1]
    kill_at = time.monotonic()
    first["kill"] = box.call("POST", f"/stop?name={name}&kill=1")
    while box.call("GET", f"/status?name={name}")[1].get("running"):
        time.sleep(0.5)
    first["stopped_after_kill_s"] = round(time.monotonic() - kill_at, 2)
    t0 = time.monotonic()
    second = {"start": box.call("POST", f"/start?{q}")}
    second["at_ready"] = wait_for(box, name, ("ready",), out)
    second["ready_seen_s"] = round(time.monotonic() - t0, 1)
    box.call("POST", f"/stop?name={name}&kill=1")
    return {"label": label, "vcpu": vcpu, "memory_mib": mib, "name": name, "first": first, "after_kill": second}


def remove(cf, out):
    """The Worker, the container application, the image repository's tags and every object under
    measure/ of the rehearsal's site bucket. Prints what it removed; names checked first."""
    rehearsal_name(NAME)
    site = rehearsal_name(matchday_names()[SITE_BUCKET_VAR])
    out.write(f"remove: Worker {NAME}: {cf.delete_worker(NAME)}\n")
    apps = json.loads(cf.wrangler(["containers", "list", "--json"]).stdout or "[]")
    for app in apps:
        if app.get("name") == NAME:
            cf.wrangler(["containers", "delete", app["id"]], input_text="y\n")
            out.write(f"remove: container application {NAME} ({app['id']}) deleted\n")
    left = [a.get("name") for a in json.loads(cf.wrangler(["containers", "list", "--json"]).stdout or "[]")
            if a.get("name") == NAME]
    images = json.loads(cf.wrangler(["containers", "images", "list", "--json"]).stdout or "[]")
    for image in images:
        if image.get("name") == NAME:
            for tag in image.get("tags", []):
                cf.wrangler(["containers", "images", "delete", f"{NAME}:{tag}"], input_text="y\n")
                out.write(f"remove: image {NAME}:{tag} deleted\n")
    out.write(f"remove: {cf.clean_measure()}\n")
    bucket = r2_api.R2Api(site, cf.token, cf.account)
    if left:
        raise SystemExit(f"ERROR: the container application {NAME} is still listed after its delete")
    if bucket.list(PREFIX):
        raise SystemExit(f"ERROR: objects are still listed under {site}/{PREFIX}")


def measure(args, out):
    cf = Cloudflare()
    project = need("PROJECT_ID")
    names = matchday_names()
    sizes = parse_sizes(args.sizes)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    tag = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")
    with tempfile.TemporaryDirectory(prefix="watcher-measure-") as work:
        try:
            built = subprocess.run(
                [sys.executable, str(BACKEND / "watcher_measure" / "image.py"), "--backend", str(BACKEND),
                 "--data", args.data, "--repository", rehearsal_name(NAME), "--tag", tag, "--work", work],
                env=cf.env, capture_output=True, text=True, timeout=3600)
            if built.returncode != 0:
                raise SystemExit(f"ERROR: the image build failed: {built.stderr.strip()[-1500:]}")
            ref = built.stdout.strip().splitlines()[-1]
            out.write(f"measure: image {ref}\n")
            config = Path(work) / "wrangler.json"
            config.write_text(json.dumps(wrangler_config(ref, cf.account, stand_in_address(names, project)), indent=1))
            deployed = cf.wrangler(["deploy", "--config", str(config)], check=False)
            if deployed.returncode != 0:
                raise SystemExit(f"ERROR: wrangler deploy failed: {(deployed.stdout + deployed.stderr).strip()[-2500:]}")
            out.write(f"measure: Worker and container application {NAME} deployed\n")
            key = secrets.token_urlsafe(32)
            values = {
                "MEASURE_KEY": key,
                "R2_ACCOUNT_ID": cf.account,
                "R2_KEY_ID": google_secret(names["MATCHDAY_R2_KEY_ID_SECRET"], project),
                "R2_SECRET": google_secret(names["MATCHDAY_R2_SECRET_SECRET"], project),
                "ROW_STORE_TOKEN": google_secret(names["MATCHDAY_ROW_STORE_TOKEN_SECRET"], project),
                "STAND_IN_KEY": google_secret(names["MATCHDAY_TBA_KEY_SECRET"], project),
            }
            for secret_name, value in values.items():
                put = cf.wrangler(["secret", "put", secret_name, "--config", str(config)], input_text=value, check=False)
                if put.returncode != 0:
                    raise SystemExit(f"ERROR: the Worker secret {secret_name} was not set: {put.stderr.strip()[-500:]}")
            del values
            box = Box(cf.workers_dev_host(), key)
            answered = wait_worker(box)
            out.write(f"measure: the Worker answers at its workers.dev address after {answered} s\n")
            if args.restart_only:
                vcpu, mib, label = parse_sizes(args.restart_only)[0]
                out.write(f"measure: restart only, on {label}\n")
                (outdir / f"{label}-restart.json").write_text(
                    json.dumps(restart_run(box, vcpu, mib, label, out), indent=1))
                return
            finished = []
            for vcpu, mib, label in sizes:
                out.write(f"measure: {label}\n")
                result = one_run(box, vcpu, mib, label, args.rows, "r2", out)
                (outdir / f"{label}.json").write_text(json.dumps(result, indent=1))
                out.write(f"measure: {label} {result['outcome']}\n")
                if result["outcome"] == "done":
                    finished.append((vcpu, mib, label))
            if not finished:
                raise SystemExit("ERROR: no size finished the measurement; no restart was timed")
            # The new start after a stop, on the smallest size of 1 vCPU that finished (else
            # the smallest that did).
            one = [s for s in finished if s[0] == 1]
            vcpu, mib, label = min(one or finished, key=lambda s: (s[1], s[0]))
            out.write(f"measure: restart on {label}\n")
            (outdir / f"{label}-restart.json").write_text(json.dumps(restart_run(box, vcpu, mib, label, out), indent=1))
        finally:
            remove(cf, out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--out", required=True)
    m.add_argument("--data", required=True)
    m.add_argument("--sizes", default=DEFAULT_SIZES)
    m.add_argument("--rows", choices=("send", "fake"), default="send",
                   help="send: rows to the rehearsal's row store; fake: the suite's in-memory row store in the container")
    m.add_argument("--restart-only",help="VCPUxMEMORY_MIB: time only the new start after a stop, on this shape")
    sub.add_parser("remove")
    args = ap.parse_args(argv)
    # A stop (SIGTERM, or SIGINT, which a shell's background job ignores by default) ends the
    # run through its `finally`, so what it made is removed.
    for signo in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signo, lambda n, _frame: sys.exit(f"stopped by signal {n}"))
    if args.cmd == "measure":
        measure(args, sys.stdout)
    else:
        remove(Cloudflare(), sys.stdout)


if __name__ == "__main__":
    main()
