"""Tests of `make row-store-token` (interfaces 1 and 11): row_store_token.py and its Google half,
`deploy.sh row-store-secret`.

The step runs for real under bash with a fake `gcloud` on PATH that logs its arguments and
only the length and SHA-256 of its standard input, so a test can show the value went through
standard input and nowhere else. The script is run with a recording stand-in for
subprocess.run; Cloudflare's Worker scripts list is its recording (testdata/r2/
workers-scripts.json, seen Mon 12-14), with the API Worker added where a test needs it.
"""
import builtins
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import row_store_token as rst
import test_fakes as fakes

HERE = os.path.dirname(os.path.abspath(__file__))
PLANTED = "planted-row-store-token-Zq81mW0v"
PRIMARY = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "primary-cf-token",
           "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "PRIMARY_ACCOUNT",
           # The unprefixed names are the legacy account's in this repository.
           "CLOUDFLARE_API_TOKEN": "legacy-cf-token", "CLOUDFLARE_ACCOUNT_ID": "LEGACY_ACCOUNT",
           "PATH": "/usr/bin"}
SCRIPTS = "https://cf.test/client/v4/accounts/PRIMARY_ACCOUNT/workers/scripts"
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{43}")

FAKE_GCLOUD = r'''#!PYTHON
import hashlib, json, os, re, sys
args = sys.argv[1:]
data = sys.stdin.read() if "--data-file=-" in args else ""
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "stdin_len": len(data),
                        "stdin_sha": hashlib.sha256(data.encode()).hexdigest(),
                        "stdin_shape": bool(re.fullmatch(r"[A-Za-z0-9_-]{43}", data))}) + "\n")
joined = " ".join(args)
if "secrets list" in joined:
    sys.stdout.write(os.environ["FAKE_LISTED"])
elif "projects describe" in joined:
    sys.stdout.write("123456789\n")
elif "add-iam-policy-binding" in joined:
    sys.stdout.write("bindings:\n- members:\n  - serviceAccount:123456789-compute\n")
'''


class DeployStep(unittest.TestCase):
    """`deploy.sh row-store-secret`, run for real against the fake gcloud."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        path = os.path.join(self.bin, "gcloud")
        with open(path, "w") as f:
            f.write(FAKE_GCLOUD.replace("PYTHON", sys.executable, 1))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.log = os.path.join(self.tmp, "gcloud.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def step(self, listed, rotate=""):
        env = {k: v for k, v in os.environ.items() if k not in ("ROTATE", "ROW_STORE_TOKEN_SECRET")}
        env.update(PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log, FAKE_LISTED=listed,
                   PROJECT_ID="statbotics-staging", ROTATE=rotate)
        p = subprocess.run([os.path.join(HERE, "deploy.sh"), "row-store-secret"], env=env, cwd=self.tmp,
                           capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr, fakes.read_log(self.log)

    def by(self, calls, *words):
        return [c for c in calls if all(w in c["args"] for w in words)]

    def test_with_no_secret_it_creates_one_passes_the_value_only_through_standard_input_and_grants_access(self):
        rc, out, err, calls = self.step("row-store-token-old\n")
        self.assertEqual(rc, 0, out + err)
        [create] = self.by(calls, "secrets", "create", "row-store-token")
        self.assertIn("--data-file=-", create["args"])
        self.assertEqual(create["stdin_len"], 43)   # 32 random bytes, URL-safe base64
        self.assertTrue(create["stdin_shape"])
        [grant] = self.by(calls, "secrets", "add-iam-policy-binding", "row-store-token")
        self.assertIn("--member=serviceAccount:123456789-compute@developer.gserviceaccount.com", grant["args"])
        self.assertIn("--role=roles/secretmanager.secretAccessor", grant["args"])
        self.assertFalse(self.by(calls, "versions", "add"))
        self.assertEqual(out, "row-store-secret: created, granted\nOK: row-store-secret\n")

    def test_run_again_it_makes_no_new_value_and_ensures_the_grant(self):
        rc, out, err, calls = self.step("row-store-token\n")
        self.assertEqual(rc, 0, out + err)
        self.assertFalse(self.by(calls, "create") or self.by(calls, "versions", "add"))
        self.assertEqual(len(self.by(calls, "add-iam-policy-binding")), 1)
        self.assertEqual(out, "row-store-secret: exists, granted\nOK: row-store-secret\n")

    def test_rotate_adds_a_new_version_through_standard_input(self):
        rc, out, err, calls = self.step("projects/123456789/secrets/row-store-token\n", rotate="1")
        self.assertEqual(rc, 0, out + err)
        [add] = self.by(calls, "secrets", "versions", "add", "row-store-token")
        self.assertTrue(add["stdin_shape"])
        self.assertFalse(self.by(calls, "create"))
        self.assertEqual(out.splitlines()[0], "row-store-secret: rotated, granted")

    def test_the_value_appears_in_no_output_argument_or_file(self):
        rc, out, err, calls = self.step("", rotate="")
        self.assertEqual(rc, 0, out + err)
        self.assertIsNone(TOKEN_SHAPE.search(out + err))
        for c in calls:
            self.assertFalse([a for a in c["args"] if TOKEN_SHAPE.fullmatch(a)], c["args"])
        # Nothing was written beside the fake's own files.
        self.assertEqual(sorted(os.listdir(self.tmp)), ["bin", "gcloud.jsonl"])

    def copy_step(self, listed, rotate=""):
        env = {k: v for k, v in os.environ.items() if k not in ("ROTATE", "COPY_TOKEN_SECRET")}
        env.update(PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log, FAKE_LISTED=listed,
                   PROJECT_ID="statbotics-staging", COPY_TOKEN_SECRET="copy-token", ROTATE=rotate)
        p = subprocess.run([os.path.join(HERE, "deploy.sh"), "copy-secret"], env=env, cwd=self.tmp,
                           capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr, fakes.read_log(self.log)

    def test_the_copy_secret_is_made_once_through_standard_input_and_granted_to_no_one(self):
        # The copy token is read only by the rig, into the Workers: no account of Google's needs it.
        rc, out, err, calls = self.copy_step("row-store-token\n")
        self.assertEqual(rc, 0, out + err)
        [create] = self.by(calls, "secrets", "create", "copy-token")
        self.assertIn("--data-file=-", create["args"])
        self.assertTrue(create["stdin_shape"])
        self.assertFalse(self.by(calls, "add-iam-policy-binding"))
        self.assertEqual(out, "copy-secret: created\nOK: copy-secret\n")
        open(self.log, "w").close()
        rc, out, err, calls = self.copy_step("row-store-token\ncopy-token\n")
        self.assertEqual(rc, 0, out + err)
        self.assertFalse(self.by(calls, "create") or self.by(calls, "versions", "add"))
        self.assertEqual(out, "copy-secret: exists\nOK: copy-secret\n")
        rc, out, err, calls = self.copy_step("copy-token\n", rotate="1")
        self.assertEqual(rc, 0, out + err)
        [add] = self.by(calls, "secrets", "versions", "add", "copy-token")
        self.assertTrue(add["stdin_shape"])
        self.assertEqual(out.splitlines()[0], "copy-secret: rotated")
        self.assertIsNone(TOKEN_SHAPE.search(out + err))

    def test_a_refused_grant_fails_the_step(self):
        with open(os.path.join(self.bin, "gcloud"), "a") as f:
            f.write('if "add-iam-policy-binding" in joined:\n    sys.exit(1)\n')
        rc, out, _, _ = self.step("row-store-token\n")
        self.assertNotEqual(rc, 0)
        self.assertNotIn("row-store-secret:", out)


class Runner:
    """subprocess.run's stand-in: records (args, input, env) and answers by the args."""

    def __init__(self, state="exists", latest=PLANTED, fail=None):
        self.calls = []
        self.state, self.latest, self.fail = state, latest, fail

    def __call__(self, args, input=None, capture_output=False, text=False, env=None):
        self.calls.append({"args": list(args), "input": input, "env": env})
        joined = " ".join(args)
        if self.fail and self.fail in joined:
            return subprocess.CompletedProcess(args, 1, "", f"ERROR: {self.fail} refused\n")
        out = ""
        if args[-1] == "row-store-secret":
            out = f"row-store-secret: {self.state}, granted\nOK: row-store-secret\n"
        elif args[-1] == "copy-secret":
            out = f"copy-secret: {self.state}\nOK: copy-secret\n"
        elif "versions access latest" in joined:
            out = self.latest
        return subprocess.CompletedProcess(args, 0, out, "")

    def by(self, *words):
        return [c for c in self.calls if all(w in c["args"] for w in words)]


def run(runner, *extra, worker=True, environ=PRIMARY):
    seen = []

    def transport(url, method, timeout_s, headers):
        seen.append((url, headers))
        assert url == SCRIPTS, url
        _, _, _, data = fakes.recorded("workers-scripts.json")
        body = json.loads(data)
        if worker:
            body["result"].append({"id": "statbotics-api-worker", "routes": []})
        return 200, {"content-type": "application/json"}, json.dumps(body).encode()
    out = io.StringIO()
    argv = ["--project", "statbotics-staging", "--secret", "row-store-token", "--worker", "statbotics-api-worker",
            "--wrangler", "yarn --cwd /checkout/api-worker -s wrangler", "--api", "https://cf.test/client/v4", *extra]
    with redirect_stdout(out):
        try:
            rc = rst.main(argv, run=runner, transport=transport, environ=environ)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), seen


class RowStoreToken(unittest.TestCase):
    def test_the_google_half_is_deploy_sh_s_step_with_the_project_the_secret_and_rotate(self):
        for extra, rotate in (((), ""), (("--rotate",), "1")):
            r = Runner()
            rc, out, _ = run(r, *extra)
            self.assertEqual(rc, 0, out)
            [step] = [c for c in r.calls if c["args"][-1] == "row-store-secret"]
            self.assertEqual(step["args"], [os.path.join(HERE, "deploy.sh"), "row-store-secret"])
            self.assertEqual((step["env"]["PROJECT_ID"], step["env"]["ROW_STORE_TOKEN_SECRET"], step["env"]["ROTATE"]),
                             ("statbotics-staging", "row-store-token", rotate))
            self.assertLess(r.calls.index(step), r.calls.index(r.by("versions", "access")[0]))

    def test_with_no_worker_it_reports_the_secret_and_leaves_the_worker_alone(self):
        r = Runner(state="created")
        rc, out, _ = run(r, worker=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out, "row-store-token: created, granted, worker absent\n")
        self.assertFalse(r.by("secret", "put") or r.by("versions", "access"))

    def test_run_again_it_copies_google_s_latest_into_the_worker_when_the_worker_exists(self):
        r = Runner()
        rc, out, _ = run(r)
        self.assertEqual(rc, 0, out)
        [access] = r.by("versions", "access")
        self.assertEqual(access["args"], ["gcloud", "--project", "statbotics-staging", "secrets", "versions",
                                          "access", "latest", "--secret=row-store-token"])
        [put] = r.by("secret", "put", "ROW_STORE_TOKEN")
        self.assertEqual(put["args"], ["yarn", "--cwd", "/checkout/api-worker", "-s", "wrangler", "secret", "put",
                                       "ROW_STORE_TOKEN", "--name", "statbotics-api-worker"])
        self.assertEqual(put["input"], PLANTED)
        self.assertEqual(out, "row-store-token: exists, granted, worker set\n")

    def test_rotate_prints_that_a_ship_must_follow(self):
        rc, out, _ = run(Runner(state="rotated"), "--rotate")
        self.assertEqual(rc, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "row-store-token: exists, granted, worker set")
        self.assertRegex(lines[1], r"new version added.*make ship")

    def test_the_token_appears_in_no_output_argument_or_file(self):
        r = Runner()
        writes = []
        real_open = builtins.open

        def watching_open(file, mode="r", *a, **k):
            if any(m in mode for m in "wax+"):
                writes.append(file)
            return real_open(file, mode, *a, **k)
        with mock.patch("builtins.open", watching_open):
            rc, out, seen = run(r)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(PLANTED, out)
        self.assertFalse([c for c in r.calls if PLANTED in " ".join(c["args"])])
        self.assertFalse([c for c in r.calls if c["env"] and PLANTED in json.dumps(c["env"])])
        self.assertNotIn(PLANTED, json.dumps(seen))
        self.assertEqual(writes, [])

    def test_every_wrangler_call_maps_the_primary_account_s_variables(self):
        r = Runner()
        rc, out, seen = run(r)
        self.assertEqual(rc, 0, out)
        wrangler = [c for c in r.calls if "wrangler" in c["args"]]
        self.assertTrue(wrangler)
        for c in wrangler:
            self.assertEqual(c["env"]["CLOUDFLARE_API_TOKEN"], "primary-cf-token")
            self.assertEqual(c["env"]["CLOUDFLARE_ACCOUNT_ID"], "PRIMARY_ACCOUNT")
            self.assertEqual(c["env"]["PATH"], "/usr/bin")
        self.assertEqual([h["Authorization"] for _, h in seen], ["Bearer primary-cf-token"])

    def test_a_missing_environment_variable_fails_naming_it(self):
        for name in ("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"):
            r = Runner()
            rc, out, _ = run(r, environ={k: v for k, v in PRIMARY.items() if k != name})
            self.assertEqual(rc, 1)
            self.assertIn(name, out)
            self.assertEqual(r.calls, [])

    def test_a_refused_command_stops_naming_it_and_not_the_token(self):
        for fail, named in (("secret put", "wrangler secret put ROW_STORE_TOKEN"),
                            ("row-store-secret", "deploy.sh row-store-secret")):
            r = Runner(fail=fail)
            rc, out, _ = run(r)
            self.assertEqual(rc, 1)
            self.assertIn(named, out)
            self.assertIn("refused", out)
            self.assertNotIn(PLANTED, out)
            self.assertNotRegex(out, re.compile("^row-store-token: exists", re.M))


LEGACY_SCRIPTS = "https://cf.test/client/v4/accounts/LEGACY_ACCOUNT/workers/scripts"


def run_copy(runner, *extra, absent=(), environ=PRIMARY):
    """`make copy-token`: the script in its copy mode, both accounts' Worker lists answered from the
    recording (the primary's with the API Worker added), less the (account, Worker) pairs in `absent`."""
    seen = []

    def transport(url, method, timeout_s, headers):
        seen.append((url, headers))
        account = {SCRIPTS: "primary", LEGACY_SCRIPTS: "legacy"}[url]
        _, _, _, data = fakes.recorded("workers-scripts.json")
        body = json.loads(data)
        if account == "primary":
            body["result"].append({"id": "statbotics-api-worker", "routes": []})
        body["result"] = [s for s in body["result"] if (account, s["id"]) not in absent]
        return 200, {"content-type": "application/json"}, json.dumps(body).encode()
    out = io.StringIO()
    argv = ["--project", "statbotics-staging", "--secret", "copy-token", "--worker", "statbotics-api-worker",
            "--proxy", "statbotics-proxy", "--wrangler", "yarn --cwd /checkout/api-worker -s wrangler",
            "--api", "https://cf.test/client/v4", *extra]
    with redirect_stdout(out):
        try:
            rc = rst.main(argv, run=runner, transport=transport, environ=environ)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), seen


class CopyToken(unittest.TestCase):
    """`make copy-token` (interfaces 1, 10 and 11): one value in Google's secret store, put into the
    API Worker and both accounts' proxies."""

    def puts(self, r):
        return [c for c in r.calls if c["args"][-3:-1] == ["COPY_TOKEN", "--name"]]

    def test_it_puts_one_value_into_the_three_workers_through_standard_input_and_is_safe_to_run_twice(self):
        for state in ("created", "exists"):
            r = Runner(state=state)
            rc, out, _ = run_copy(r)
            self.assertEqual(rc, 0, out)
            [step] = [c for c in r.calls if c["args"][-1] == "copy-secret"]
            self.assertEqual(step["args"], [os.path.join(HERE, "deploy.sh"), "copy-secret"])
            self.assertEqual((step["env"]["COPY_TOKEN_SECRET"], step["env"]["ROTATE"]), ("copy-token", ""))
            [access] = r.by("versions", "access")
            self.assertEqual(access["args"][-1], "--secret=copy-token")
            puts = self.puts(r)
            self.assertEqual([(c["args"][-1], c["env"]["CLOUDFLARE_ACCOUNT_ID"], c["env"]["CLOUDFLARE_API_TOKEN"])
                              for c in puts],
                             [("statbotics-api-worker", "PRIMARY_ACCOUNT", "primary-cf-token"),
                              ("statbotics-proxy", "PRIMARY_ACCOUNT", "primary-cf-token"),
                              ("statbotics-proxy", "LEGACY_ACCOUNT", "legacy-cf-token")])
            for c in puts:
                self.assertEqual(c["args"][:7], ["yarn", "--cwd", "/checkout/api-worker", "-s", "wrangler",
                                                 "secret", "put"])
                self.assertEqual(c["input"], PLANTED)
            self.assertEqual(out, f"copy-token: {state}, set in statbotics-api-worker, statbotics-proxy, "
                                  "legacy statbotics-proxy\n")
            # No row store token is touched.
            self.assertFalse([c for c in r.calls if "row-store-secret" in c["args"] or "ROW_STORE_TOKEN" in c["args"]])

    def test_rotate_adds_a_version_and_puts_it_into_the_three_workers(self):
        r = Runner(state="rotated")
        rc, out, _ = run_copy(r, "--rotate")
        self.assertEqual(rc, 0, out)
        [step] = [c for c in r.calls if c["args"][-1] == "copy-secret"]
        self.assertEqual(step["env"]["ROTATE"], "1")
        self.assertEqual(len(self.puts(r)), 3)
        self.assertEqual(out.splitlines(), ["copy-token: rotated, set in statbotics-api-worker, statbotics-proxy, "
                                            "legacy statbotics-proxy"])

    def test_both_accounts_lists_are_read_each_with_its_own_token(self):
        rc, out, seen = run_copy(Runner())
        self.assertEqual(rc, 0, out)
        self.assertEqual([(u, h["Authorization"]) for u, h in seen],
                         [(SCRIPTS, "Bearer primary-cf-token"), (LEGACY_SCRIPTS, "Bearer legacy-cf-token")])

    def test_a_worker_that_does_not_exist_stops_it_naming_the_worker_before_any_put(self):
        # wrangler's `secret put` on an absent Worker would make a new one.
        for absent, named in ((("primary", "statbotics-api-worker"),), "statbotics-api-worker"), \
                             ((("legacy", "statbotics-proxy"),), "legacy account's statbotics-proxy"):
            r = Runner()
            rc, out, _ = run_copy(r, absent=absent)
            self.assertEqual(rc, 1, out)
            self.assertIn(named, out)
            self.assertEqual(self.puts(r), [])

    def test_a_missing_legacy_variable_fails_naming_it_before_anything_runs(self):
        for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
            r = Runner()
            rc, out, _ = run_copy(r, environ={k: v for k, v in PRIMARY.items() if k != name})
            self.assertEqual(rc, 1)
            self.assertIn(name, out)
            self.assertEqual(r.calls, [])

    def test_the_token_appears_in_no_output_argument_or_file(self):
        r = Runner()
        writes = []
        real_open = builtins.open

        def watching_open(file, mode="r", *a, **k):
            if any(m in mode for m in "wax+"):
                writes.append(file)
            return real_open(file, mode, *a, **k)
        with mock.patch("builtins.open", watching_open):
            rc, out, seen = run_copy(r)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(PLANTED, out)
        self.assertFalse([c for c in r.calls if PLANTED in " ".join(c["args"])])
        self.assertFalse([c for c in r.calls if c["env"] and PLANTED in json.dumps(c["env"])])
        self.assertNotIn(PLANTED, json.dumps(seen))
        self.assertEqual(writes, [])

    def test_a_refused_put_stops_naming_it_and_not_the_token(self):
        r = Runner(fail="secret put COPY_TOKEN")
        rc, out, _ = run_copy(r)
        self.assertEqual(rc, 1)
        self.assertIn("wrangler secret put COPY_TOKEN", out)
        self.assertNotIn(PLANTED, out)


if __name__ == "__main__":
    unittest.main()
