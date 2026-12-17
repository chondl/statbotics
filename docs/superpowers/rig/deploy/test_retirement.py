"""Tests of the decommissioning tools (requirements F3.1, F3.7, F3.8) against fake commands.

`unversioned_delete.py` runs against a fake `gcloud` holding a bucket in a JSON file;
`deploy.sh blobs-retire` and `deploy.sh proxy` against a fake `curl` that answers as
Cloudflare's interface, holding two zones in two accounts, and the same fake `gcloud`.
Nothing here reaches Google or Cloudflare.

The fakes, and what they rest on:

SEEN (from the real systems):
  - Cloudflare's answer envelope `{"success", "errors", "result"}` and the zone lookup
    `GET /zones?name=` answering `result[0].id`: what deploy.sh's dns-pp and dns-legacy
    steps have read from the real interface since 2026-08-29.
  - `gcloud run services describe … --format='value(status.url)'` printing the
    service's https address: the same steps.
BELIEVED (from documentation, not yet calibrated):
  - `gcloud storage ls URL` exits 1 with "One or more URLs matched no objects." on stderr
    when nothing matches; `gs://B/**` lists every object under a prefix, `gs://B/` the
    top-level objects and the prefixes (ending in `/`).
  - `gcloud storage rm -I` reads one URL per line on stdin and exits non-zero when one
    of them does not exist.
  - `gcloud storage cat` writes the object's bytes, possibly still gzip-encoded.
  - Cloudflare: `GET /zones/{zone}/workers/routes`, `DELETE …/workers/routes/{id}`,
    `GET /zones/{zone}/dns_records?name=`, `DELETE …/dns_records/{id}`,
    `DELETE /accounts/{account}/workers/scripts/{name}`, and a refused call answering
    a non-2xx status with `"success": false`; a token works only in its own account.
"""
import base64
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DELETE_TOOL = HERE / "unversioned_delete.py"
DEPLOY_SH = HERE / "deploy.sh"

BUCKET = "statbotics-staging-site"

FAKE_GCLOUD = r'''#!/usr/bin/env python3
import base64, json, os, sys
state_path = os.environ["FAKE_STATE"]
state = json.load(open(state_path))
args = sys.argv[1:]
if args[:1] == ["--project"]:
    args = args[2:]
elif args and args[0].startswith("--project="):
    args = args[1:]
stdin = sys.stdin.read() if args[:3] == ["storage", "rm", "-I"] else ""
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps({"cmd": "gcloud", "args": args, "stdin": stdin}) + "\n")
objects = state.setdefault("objects", {})
def save():
    json.dump(state, open(state_path, "w"))
def split(url):
    rest = url[len("gs://"):]
    bucket, _, name = rest.partition("/")
    return bucket, name
if args[:2] == ["storage", "cat"]:
    _, name = split(args[2])
    if name not in objects:
        sys.stderr.write("ERROR: No URLs matched: " + args[2] + "\n"); sys.exit(1)
    sys.stdout.buffer.write(base64.b64decode(objects[name])); sys.exit(0)
if args[:2] == ["storage", "ls"]:
    if state.get("fail_ls"):
        sys.stderr.write("ERROR: permission denied\n"); sys.exit(1)
    bucket, name = split(args[2])
    if name.endswith("/**"):
        prefix = name[:-2]
        out = sorted(n for n in objects if n.startswith(prefix))
        lines = ["gs://%s/%s" % (bucket, n) for n in out]
    elif name == "":
        tops = set()
        for n in objects:
            tops.add(n if "/" not in n else n.split("/", 1)[0] + "/")
        lines = ["gs://%s/%s" % (bucket, t) for t in sorted(tops)]
    else:
        sys.stderr.write("fake gcloud: unsupported ls " + args[2] + "\n"); sys.exit(2)
    if not lines:
        sys.stderr.write("ERROR: One or more URLs matched no objects.\n"); sys.exit(1)
    print("\n".join(lines)); sys.exit(0)
if args[:3] == ["storage", "rm", "-I"]:
    if state.get("fail_rm"):
        sys.stderr.write("ERROR: service unavailable\n"); sys.exit(1)
    for url in stdin.split():
        _, name = split(url)
        if name not in objects:
            sys.stderr.write("ERROR: No URLs matched: " + url + "\n"); sys.exit(1)
        del objects[name]
    save(); sys.exit(0)
if args[:3] == ["run", "services", "describe"]:
    print("https://" + state["services"][args[3]]); sys.exit(0)
# The service's creation and settings (step_backend): logged above, answered ok.
if args[:2] == ["run", "deploy"] or args[:3] == ["run", "services", "update"]:
    sys.exit(0)
# The pipeline's bucket and its access (test_bucket_step.py says what this rests on).
def flag(name):
    return [a.split("=", 1)[1] for a in args if a.startswith(name + "=")][0]
if args[:2] == ["storage", "buckets"]:
    b = state["bucket"]
    if args[2] == "create":
        if b["exists"]:
            sys.stderr.write("ERROR: HTTPError 409: already exists\n"); sys.exit(1)
        b["exists"] = True
        if "--public-access-prevention" in args:
            b["pap"] = "enforced"
        save(); sys.exit(0)
    if args[2] == "update":
        if "--public-access-prevention" in args:
            b["pap"] = "enforced"
        if any(a.startswith("--cors-file") for a in args):
            b["cors"] = True
        save(); sys.exit(0)
    if args[2] == "get-iam-policy":
        print(json.dumps({"bindings": b["bindings"], "etag": "CAc="})); sys.exit(0)
    if args[2] in ("add-iam-policy-binding", "remove-iam-policy-binding"):
        member, role = flag("--member"), flag("--role")
        found = [x for x in b["bindings"] if x["role"] == role and member in x["members"]]
        if args[2].startswith("add"):
            if member in ("allUsers", "allAuthenticatedUsers") and b["pap"] == "enforced":
                sys.stderr.write("ERROR: public access prevention is enforced\n"); sys.exit(1)
            if not found:
                b["bindings"].append({"role": role, "members": [member]})
        else:
            if not found:
                sys.stderr.write("ERROR: Policy binding not found\n"); sys.exit(1)
            found[0]["members"].remove(member)
            b["bindings"] = [x for x in b["bindings"] if x["members"]]
        save(); sys.exit(0)
sys.stderr.write("fake gcloud: unsupported " + " ".join(args) + "\n"); sys.exit(2)
'''

FAKE_CURL = r'''#!/usr/bin/env python3
import json, os, re, sys, urllib.parse
state_path = os.environ["FAKE_STATE"]
state = json.load(open(state_path))
cf = state["cloudflare"]
args = sys.argv[1:]
method, url, data, out, write, headers = "GET", None, None, None, None, []
form = {}
i = 0
while i < len(args):
    a = args[i]
    if a in ("-X", "--request"):
        method = args[i + 1]; i += 2
    elif a in ("-F", "--form"):
        # name=@FILE;type=…: a multipart part read from a file (a Worker script and its
        # metadata); the script's text is recorded as the call's data.
        name, value = args[i + 1].split("=", 1)
        part = value.split(";")
        form[name] = {"text": open(part[0][1:]).read(), "type": part[1].split("=", 1)[1] if len(part) > 1 else None}
        if name == "script":
            data = form[name]["text"]
        i += 2
    elif a in ("-H", "--header"):
        headers.append(args[i + 1]); i += 2
    elif a in ("-d", "--data", "--data-binary", "--data-raw"):
        v = args[i + 1]
        data = open(v[1:]).read() if v.startswith("@") else v
        if method == "GET":
            method = "POST"
        i += 2
    elif a in ("-o", "--output"):
        out = args[i + 1]; i += 2
    elif a in ("-w", "--write-out"):
        write = args[i + 1]; i += 2
    elif a.startswith("-"):
        i += 1
    else:
        url = a; i += 1
token = ""
for h in headers:
    if h.lower().startswith("authorization: bearer "):
        token = h.split(" ", 2)[2]
parsed = urllib.parse.urlsplit(url)
path = parsed.path.replace("/client/v4", "", 1)
query = dict(urllib.parse.parse_qsl(parsed.query))
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps({"cmd": "curl", "method": method, "path": path, "query": query,
                          "token": token, "data": data, "form": form}) + "\n")
def answer(status, result=None, errors=None):
    body = json.dumps({"success": 200 <= status < 300, "errors": errors or [], "result": result})
    if out:
        open(out, "w").write(body)
    else:
        sys.stdout.write(body)
    if write:
        sys.stdout.write(write.replace("%{http_code}", str(status)))
    json.dump(state, open(state_path, "w"))
    sys.exit(0)
def zone_of(zid):
    for name, z in cf["zones"].items():
        if z["id"] == zid:
            return name, z
    answer(404, errors=[{"message": "no such zone"}])
def account_token(account):
    return cf["accounts"][account]["token"]
refuse = cf.get("refuse")
if refuse and refuse["method"] == method and re.search(refuse["path"], path):
    answer(403, errors=[{"code": 10000, "message": "Authentication error"}])
if method == "GET" and path == "/zones":
    z = cf["zones"].get(query.get("name"))
    if z is None or account_token(z["account"]) != token:
        answer(200, result=[])
    answer(200, result=[{"id": z["id"], "name": query["name"]}])
m = re.fullmatch(r"/zones/([^/]+)/(workers/routes|dns_records)(?:/([^/]+))?", path)
if m:
    name, z = zone_of(m.group(1))
    if account_token(z["account"]) != token:
        answer(403, errors=[{"message": "token not valid for this zone"}])
    kind = "routes" if m.group(2) == "workers/routes" else "dns"
    items = z[kind]
    if method == "GET" and m.group(3) is None:
        found = [x for x in items if kind == "routes" or "name" not in query or x["name"] == query["name"]]
        answer(200, result=found)
    if method == "DELETE" and m.group(3):
        keep = [x for x in items if x["id"] != m.group(3)]
        if len(keep) == len(items):
            answer(404, errors=[{"message": "not found"}])
        z[kind] = keep
        answer(200, result={"id": m.group(3)})
    if method in ("POST", "PUT"):
        answer(200, result={"id": "new"})
m = re.fullmatch(r"/accounts/([^/]+)/workers/scripts/([^/]+)", path)
if m:
    acct = cf["accounts"].get(m.group(1))
    if acct is None or acct["token"] != token:
        answer(403, errors=[{"message": "token not valid for this account"}])
    if method == "DELETE":
        if m.group(2) not in acct["scripts"]:
            answer(404, errors=[{"message": "no such script"}])
        del acct["scripts"][m.group(2)]
        answer(200, result=None)
    if method == "PUT":
        acct["scripts"][m.group(2)] = data
        answer(200, result={"id": m.group(2)})
    if method == "GET":
        answer(200, result=acct["scripts"].get(m.group(2)))
answer(400, errors=[{"message": "fake curl: unsupported " + method + " " + path}])
'''

# Stands for proxy_logs.py (tested against its own fake in test_proxy_logs.py): notes the call.
FAKE_PROXY_LOGS = r'''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps({"cmd": "proxy_logs", "args": sys.argv[1:]}) + "\n")
print("proxy-logs: ok")
'''


class FakeCommands(unittest.TestCase):
    """A temporary folder with the fake commands first on PATH, a state file and a call log."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        self.bin = root / "bin"
        self.bin.mkdir()
        for name, text in (("gcloud", FAKE_GCLOUD), ("curl", FAKE_CURL), ("proxy_logs.py", FAKE_PROXY_LOGS)):
            path = self.bin / name
            path.write_text(text.replace("/usr/bin/env python3", sys.executable, 1))
            path.chmod(0o755)
        self.state = root / "state.json"
        self.log = root / "calls.jsonl"
        self.log.write_text("")

    def tearDown(self):
        self.dir.cleanup()

    def write_state(self, state):
        self.state.write_text(json.dumps(state))

    def read_state(self):
        return json.loads(self.state.read_text())

    def calls(self, cmd):
        return [c for c in map(json.loads, self.log.read_text().splitlines()) if c["cmd"] == cmd]

    def run_cmd(self, argv, extra_env=None):
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "HOME": self.dir.name,
               "FAKE_STATE": str(self.state), "FAKE_LOG": str(self.log)}
        env.update(extra_env or {})
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)


def obj(data):
    return base64.b64encode(data if isinstance(data, bytes) else data.encode()).decode()


class UnversionedDeleteTest(FakeCommands):
    LISTED_PRESENT = ["event/2027casf", "events/2027", "team/254", "team/254/2027", "teams/all",
                      "upcoming_matches"]
    LISTED_ABSENT = ["event/2026mmr"]
    UNLISTED = ["manifest.json", "v2/teams/all.aa", "v2/event/2027casf.bb", "hist/3/event/2025casf",
                "parquet/2027/teams", "state/2027/snapshot", "icons/2027/0", "home/listing",
                "site-builds/builds.json", "event/2019old", "team/9999", "noteworthy_matches/2019"]

    def bucket(self, extra_blobs=None, gzip_index=True):
        blobs = {p: f"v2/{p}.aa" for p in self.LISTED_PRESENT + self.LISTED_ABSENT}
        blobs["parquet/2027/teams"] = "v2/parquet/2027/teams.cc"
        blobs.update(extra_blobs or {})
        index = json.dumps({"schema": 1, "hist_epoch": 1, "blobs": blobs}).encode()
        objects = {name: obj(b"x") for name in self.LISTED_PRESENT + self.UNLISTED}
        objects["manifest.json"] = obj(gzip.compress(index) if gzip_index else index)
        return {"objects": objects}

    def delete(self, *extra):
        return self.run_cmd([sys.executable, str(DELETE_TOOL), "--project", "statbotics-staging",
                             "--bucket", BUCKET, *extra])

    def test_unversioned_delete_deletes_exactly_the_paths_the_index_lists_and_no_other_object(self):
        for gzip_index in (True, False):
            self.write_state(self.bucket(gzip_index=gzip_index))
            before = set(self.read_state()["objects"])
            res = self.delete()
            self.assertEqual(res.returncode, 0, res.stderr)
            after = set(self.read_state()["objects"])
            self.assertEqual(before - after, set(self.LISTED_PRESENT))
            self.assertEqual(after, set(self.UNLISTED))
            self.assertIn("manifest.json lists 7 unversioned path(s) (1 Parquet entries left out)", res.stdout)
            self.assertIn("6 of them exist", res.stdout)
            self.assertIn("deleted 6 object(s)", res.stdout)
            rm = [c for c in self.calls("gcloud") if c["args"][:2] == ["storage", "rm"]]
            self.assertEqual(len(rm), 1)
            self.assertEqual(rm[0]["stdin"].split(), [f"gs://{BUCKET}/{p}" for p in self.LISTED_PRESENT])
            for c in self.calls("gcloud"):
                self.assertNotIn("--recursive", c["args"])
            self.log.write_text("")

    def test_a_dry_run_counts_and_deletes_nothing(self):
        self.write_state(self.bucket())
        before = self.read_state()["objects"]
        res = self.delete("--dry-run")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.read_state()["objects"], before)
        self.assertIn("6 of them exist", res.stdout)
        self.assertIn("nothing deleted (dry run)", res.stdout)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["storage", "rm"]])

    def test_an_index_listing_a_path_under_the_pipeline_s_own_prefixes_deletes_nothing(self):
        self.write_state(self.bucket(extra_blobs={"hist/1/event/2025casf": "v2/x.dd"}))
        before = self.read_state()["objects"]
        res = self.delete()
        self.assertEqual(res.returncode, 1)
        self.assertIn("'hist/1/event/2025casf'; nothing deleted", res.stderr)
        self.assertEqual(self.read_state()["objects"], before)

    def test_a_failed_listing_or_deletion_fails_the_run(self):
        for switch, why in (("fail_ls", "cannot list"), ("fail_rm", "gcloud storage rm failed")):
            state = self.bucket()
            state[switch] = True
            self.write_state(state)
            res = self.delete()
            self.assertEqual(res.returncode, 1, res.stdout)
            self.assertIn(why, res.stderr)
            self.assertNotIn("deleted 6", res.stdout)

    def test_an_unreadable_index_fails_the_run(self):
        state = self.bucket()
        del state["objects"]["manifest.json"]
        self.write_state(state)
        res = self.delete()
        self.assertEqual(res.returncode, 1)
        self.assertIn(f"cannot read gs://{BUCKET}/manifest.json", res.stderr)


PP_TOKEN, LEGACY_TOKEN = "pp-token-0000", "legacy-token-0000"
PP_ACCOUNT, LEGACY_ACCOUNT = "acct-pp", "acct-legacy"
API_HOST = "statbotics-api-abc123-uc.a.run.app"
WEB_HOST = "statbotics-web-pp-abc123-uc.a.run.app"
CF_ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": PP_TOKEN,
          "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": PP_ACCOUNT,
          "CLOUDFLARE_API_TOKEN": LEGACY_TOKEN, "CLOUDFLARE_ACCOUNT_ID": LEGACY_ACCOUNT}


def cloudflare():
    """Both zones as deploy.sh's setup steps left them, the blob addresses included."""
    def zone(zid, account, host_zone, extra_routes):
        routes = [{"id": f"{zid}-r-api", "pattern": f"api-statbotics.{host_zone}/*", "script": "statbotics-proxy"},
                  {"id": f"{zid}-r-blob", "pattern": f"blobs-statbotics.{host_zone}/*",
                   "script": "statbotics-blob-proxy"}] + extra_routes
        dns = [{"id": f"{zid}-d-{n}", "name": f"{n}.{host_zone}", "type": "AAAA"}
               for n in ("statbotics", "api-statbotics", "blobs-statbotics")]
        return {"id": zid, "account": account, "routes": routes, "dns": dns}

    return {
        "accounts": {
            PP_ACCOUNT: {"token": PP_TOKEN, "scripts": {"statbotics-proxy": "old", "statbotics-blob-proxy": "old",
                                                        "statbotics-site": "assets"}},
            LEGACY_ACCOUNT: {"token": LEGACY_TOKEN, "scripts": {"statbotics-proxy": "old",
                                                                "statbotics-blob-proxy": "old"}},
        },
        "zones": {
            "popcornpenguins.com": zone("zone-pp", PP_ACCOUNT, "popcornpenguins.com",
                                        [{"id": "zone-pp-r-site", "pattern": "statbotics.popcornpenguins.com/*",
                                          "script": "statbotics-site"}]),
            "iterativerefinement.com": zone("zone-legacy", LEGACY_ACCOUNT, "iterativerefinement.com",
                                            [{"id": "zone-legacy-r-site",
                                              "pattern": "statbotics.iterativerefinement.com/*",
                                              "script": "statbotics-proxy"}]),
        },
    }


def public_bucket():
    """The pipeline's bucket as production holds it until `blobs-retire` (read Wed 12-16)."""
    return {"exists": True, "pap": "inherited", "cors": True,
            "bindings": [{"role": "roles/storage.objectAdmin",
                          "members": ["serviceAccount:630091002690-compute@developer.gserviceaccount.com"]},
                         {"role": "roles/storage.objectViewer", "members": ["allUsers"]}]}


class DeployStepsTest(FakeCommands):
    def deploy(self, step):
        # COPY_REQUESTS: the proxies' copy switch, required by every step that uploads one
        # (test_proxy_scripts.py).
        return self.run_cmd(["bash", str(DEPLOY_SH), step],
                            extra_env=CF_ENV | {"PROXY_LOGS": str(self.bin / "proxy_logs.py"), "COPY_REQUESTS": "0"})

    def mutations(self):
        return [c for c in self.calls("curl") if c["method"] != "GET"]

    def test_blobs_retire_deletes_the_two_workers_their_routes_and_records_and_checks_each_answer(self):
        self.write_state({"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST},
                          "bucket": public_bucket()})
        res = self.deploy("blobs-retire")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        deleted = {(c["path"], c["token"]) for c in self.mutations()}
        self.assertTrue(all(c["method"] == "DELETE" for c in self.mutations()), self.mutations())
        self.assertEqual(deleted, {
            ("/zones/zone-pp/workers/routes/zone-pp-r-blob", PP_TOKEN),
            ("/zones/zone-pp/dns_records/zone-pp-d-blobs-statbotics", PP_TOKEN),
            (f"/accounts/{PP_ACCOUNT}/workers/scripts/statbotics-blob-proxy", PP_TOKEN),
            ("/zones/zone-legacy/workers/routes/zone-legacy-r-blob", LEGACY_TOKEN),
            ("/zones/zone-legacy/dns_records/zone-legacy-d-blobs-statbotics", LEGACY_TOKEN),
            (f"/accounts/{LEGACY_ACCOUNT}/workers/scripts/statbotics-blob-proxy", LEGACY_TOKEN),
        })
        cf = self.read_state()["cloudflare"]
        self.assertEqual(set(cf["accounts"][PP_ACCOUNT]["scripts"]), {"statbotics-proxy", "statbotics-site"})
        self.assertEqual(set(cf["accounts"][LEGACY_ACCOUNT]["scripts"]), {"statbotics-proxy"})

        # Each answer is checked: a refused call stops the step with a non-zero exit,
        # and nothing after it runs.
        for refused in (r"/workers/routes/zone-pp-r-blob$", r"/dns_records/zone-legacy-d-blobs",
                        r"/accounts/acct-pp/workers/scripts/statbotics-blob-proxy$"):
            state = {"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST},
                     "bucket": public_bucket()}
            state["cloudflare"]["refuse"] = {"method": "DELETE", "path": refused}
            self.write_state(state)
            self.log.write_text("")
            res = self.deploy("blobs-retire")
            self.assertNotEqual(res.returncode, 0, refused)
            self.assertNotIn("OK: blobs-retire", res.stdout)
            muts = self.mutations()
            self.assertRegex(muts[-1]["path"], refused)
            # The bucket stays as it was while a blob address may still read it.
            self.assertEqual(self.read_state()["bucket"], public_bucket(), refused)

    def test_proxy_uploads_one_script_whose_map_names_only_the_api_s_address(self):
        self.write_state({"cloudflare": cloudflare(),
                          "services": {"statbotics-api": API_HOST, "statbotics-web-pp": WEB_HOST}})
        res = self.deploy("proxy")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        muts = self.mutations()
        self.assertEqual([(c["method"], c["path"], c["token"]) for c in muts],
                         [("PUT", f"/accounts/{PP_ACCOUNT}/workers/scripts/statbotics-proxy", PP_TOKEN)])
        script = muts[0]["data"]
        self.assertIn(f'"api-statbotics.popcornpenguins.com": "{API_HOST}"', script)
        self.assertNotIn("statbotics.popcornpenguins.com\":", script.replace("api-statbotics.popcornpenguins.com\":", ""))
        self.assertNotIn(WEB_HOST, script)
        self.assertNotIn("statbotics-web-pp", " ".join(" ".join(c["args"]) for c in self.calls("gcloud")))
        # An upload of the script resets the Worker's observability setting (seen Wed 12-16 on
        # a temporary Worker), so the step sets the log export again, after the upload.
        order = [c["cmd"] for c in map(json.loads, self.log.read_text().splitlines())
                 if c["cmd"] == "proxy_logs" or (c["cmd"] == "curl" and c["method"] == "PUT")]
        self.assertEqual(order, ["curl", "proxy_logs"])

        self.log.write_text("")
        state = {"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST}}
        state["cloudflare"]["refuse"] = {"method": "PUT", "path": r"/workers/scripts/statbotics-proxy$"}
        self.write_state(state)
        res = self.deploy("proxy")
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("OK: proxy", res.stdout)
        self.assertEqual(self.calls("proxy_logs"), [])

    def test_proxy_fails_when_the_log_export_cannot_be_set_again(self):
        self.write_state({"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST}})
        failing = self.bin / "proxy_logs_failing.py"
        failing.write_text(f"#!{sys.executable}\nimport sys\nsys.exit('proxy-logs: failed')\n")
        res = self.run_cmd(["bash", str(DEPLOY_SH), "proxy"],
                           extra_env=CF_ENV | {"PROXY_LOGS": str(failing), "COPY_REQUESTS": "0"})
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("OK: proxy", res.stdout)
        self.assertIn("proxy-logs: failed", res.stderr)


class OldServiceGoneTest(unittest.TestCase):
    """The text of the Makefile, deploy.sh and site_route.py (requirements F3.1, the
    way-back table's rows for the Makefile and deploy.sh). The two decommissioning
    steps' answers are checked by DeployStepsTest against the fake interface."""

    OLD = ("statbotics-web", "WEB_SERVICE", "IMAGE_WEB", "WEB_MEMORY", "WEB_CPU", "build_web_image",
           "step_frontend", "build-web", "deploy-web", "site-route-back", "put_blob_target")

    def read(self, name):
        return (HERE / name).read_text()

    def test_no_target_or_deploy_sh_step_names_the_old_service_and_every_cloudflare_call_checks_its_answer(self):
        makefile, deploy, route = self.read("Makefile"), self.read("deploy.sh"), self.read("site_route.py")
        for text, name in ((makefile, "Makefile"), (deploy, "deploy.sh")):
            for word in self.OLD:
                self.assertNotIn(word, text, f"{name} names {word}")
        # The route-switching target goes; the read-only `site-route-show` stays until the
        # decommissioning has run, and site_route.py keeps only `show`.
        self.assertIsNone(re.search(r"^site-route:", makefile, re.M))
        self.assertRegex(makefile, r"(?m)^site-route-show:")
        self.assertNotIn('"point"', route)
        self.assertNotIn("POST", route)
        self.assertNotIn("PUT", route)
        # deploy.sh calls curl in one place, cf_call, which checks every answer.
        curl_lines = [l for l in deploy.splitlines() if re.search(r"\bcurl\s", l) and not l.lstrip().startswith("#")]
        self.assertEqual(len(curl_lines), 1, curl_lines)
        body = deploy[deploy.index("cf_call() {"):]
        body = body[: body.index("\n}\n")]
        self.assertIn('answer.get("success") is True', body)
        self.assertIn("return 1", body)
        self.assertNotIn("api.cloudflare.com/client/v4/", deploy.replace('CF_API="${CF_API:-https://api.cloudflare.com/client/v4}"', ""))
        self.assertNotIn("api.cloudflare.com", makefile.replace("CF_API       ?= https://api.cloudflare.com/client/v4", ""))
        # The decommissioning steps are named in deploy.sh's step list, and never in `all`.
        for step in ("proxy", "blobs-retire"):
            self.assertRegex(deploy, rf"(?m)^  {step}\) step_")
        all_line = re.search(r"(?ms)^  all\)\n(.*?);;", deploy).group(1)
        self.assertNotIn("proxy", all_line.replace("step_dns", ""))
        self.assertNotIn("blobs", all_line)

    def test_the_cleanup_policy_keeps_only_the_server_s_images(self):
        policy = json.loads(self.read("artifact-cleanup-policy.json"))
        prefixes = [p for rule in policy for p in rule.get("mostRecentVersions", {}).get("packageNamePrefixes", [])]
        self.assertEqual(prefixes, ["statbotics-api"])


if __name__ == "__main__":
    unittest.main()
