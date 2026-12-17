"""Tests of row_store_token.py, `make row-store-token` (interfaces 1 and 11).

`gcloud` and `wrangler` are a recording stand-in for subprocess.run, answering from a table;
Cloudflare's Worker scripts list is its recording (testdata/r2/workers-scripts.json, seen
Mon 12-14), with the API Worker added where a test needs it to exist.
"""
import builtins
import io
import json
import re
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest import mock

import row_store_token as rst
import test_fakes as fakes

PLANTED = "planted-row-store-token-Zq81mW0v"
PRIMARY = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "primary-cf-token",
           "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "PRIMARY_ACCOUNT",
           # The unprefixed names are the legacy account's in this repository.
           "CLOUDFLARE_API_TOKEN": "legacy-cf-token", "CLOUDFLARE_ACCOUNT_ID": "LEGACY_ACCOUNT",
           "PATH": "/usr/bin"}
SCRIPTS = "https://cf.test/client/v4/accounts/PRIMARY_ACCOUNT/workers/scripts"


def scripts_body(with_worker):
    _, _, _, data = fakes.recorded("workers-scripts.json")
    body = json.loads(data)
    if with_worker:
        body["result"].append({"id": "statbotics-api-worker", "routes": []})
    return json.dumps(body).encode()


class Runner:
    """subprocess.run's stand-in: records (args, input, env) and answers by the args."""

    def __init__(self, secret_exists, latest=PLANTED, fail=None):
        self.calls = []
        self.secret_exists, self.latest, self.fail = secret_exists, latest, fail

    def __call__(self, args, input=None, capture_output=False, text=False, env=None):
        self.calls.append({"args": list(args), "input": input, "env": env})
        joined = " ".join(args)
        out, code = "", 0
        if self.fail and self.fail in joined:
            return subprocess.CompletedProcess(args, 1, "", f"ERROR: {self.fail} refused\n")
        if "secrets list" in joined:
            out = "row-store-token\n" if self.secret_exists else "row-store-token-old\n"
        elif "projects describe" in joined:
            out = "123456789\n"
        elif "versions access latest" in joined:
            out = self.latest
        return subprocess.CompletedProcess(args, code, out, "")

    def by(self, *words):
        return [c for c in self.calls if all(w in c["args"] for w in words)]


def run(runner, *extra, worker=True, environ=PRIMARY):
    seen = []

    def transport(url, method, timeout_s, headers):
        seen.append((url, headers))
        assert url == SCRIPTS, url
        return 200, {"content-type": "application/json"}, scripts_body(worker)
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
    def test_with_no_secret_it_creates_one_passes_the_value_only_through_standard_input_and_grants_access(self):
        r = Runner(secret_exists=False)
        rc, out, _ = run(r, worker=False)
        self.assertEqual(rc, 0, out)
        [create] = r.by("secrets", "create", "row-store-token")
        self.assertIn("--data-file=-", create["args"])
        value = create["input"]
        self.assertRegex(value, r"^[A-Za-z0-9_-]{43}$")  # 32 random bytes
        self.assertFalse([c for c in r.calls if value in " ".join(c["args"])])
        [grant] = r.by("secrets", "add-iam-policy-binding", "row-store-token")
        self.assertIn("--member=serviceAccount:123456789-compute@developer.gserviceaccount.com", grant["args"])
        self.assertIn("--role=roles/secretmanager.secretAccessor", grant["args"])
        self.assertFalse(r.by("versions", "add"))
        self.assertEqual(out, "row-store-token: created, granted, worker absent\n")
        self.assertFalse(r.by("secret", "put"))

    def test_run_again_it_makes_no_new_value_ensures_the_grant_and_copies_google_s_latest_into_the_worker(self):
        r = Runner(secret_exists=True)
        rc, out, _ = run(r)
        self.assertEqual(rc, 0, out)
        self.assertFalse(r.by("create") or r.by("versions", "add"))
        self.assertEqual(len(r.by("add-iam-policy-binding")), 1)
        [put] = r.by("secret", "put", "ROW_STORE_TOKEN")
        self.assertEqual(put["args"][:5], ["yarn", "--cwd", "/checkout/api-worker", "-s", "wrangler"])
        self.assertEqual(put["args"][5:], ["secret", "put", "ROW_STORE_TOKEN", "--name", "statbotics-api-worker"])
        self.assertEqual(put["input"], PLANTED)
        self.assertEqual(out, "row-store-token: exists, granted, worker set\n")

    def test_rotate_adds_a_new_version_and_prints_that_a_ship_must_follow(self):
        r = Runner(secret_exists=True)
        rc, out, _ = run(r, "--rotate")
        self.assertEqual(rc, 0, out)
        [add] = r.by("secrets", "versions", "add", "row-store-token")
        self.assertIn("--data-file=-", add["args"])
        self.assertRegex(add["input"], r"^[A-Za-z0-9_-]{43}$")
        # The Worker takes Google's latest, read after the new version was added.
        self.assertLess(r.calls.index(add), r.calls.index(r.by("versions", "access")[0]))
        lines = out.splitlines()
        self.assertEqual(lines[0], "row-store-token: exists, granted, worker set")
        self.assertRegex(lines[1], r"new version added.*make ship")

    def test_the_token_appears_in_no_output_argument_or_file(self):
        r = Runner(secret_exists=True)
        writes = []
        real_open = builtins.open

        def watching_open(file, mode="r", *a, **k):
            if any(m in mode for m in "wax+"):
                writes.append(file)
            return real_open(file, mode, *a, **k)
        with mock.patch("builtins.open", watching_open):
            rc, out, seen = run(r, "--rotate")
        self.assertEqual(rc, 0, out)
        values = {PLANTED, r.by("versions", "add")[0]["input"]}
        for value in values:
            self.assertNotIn(value, out)
            self.assertFalse([c for c in r.calls if value in " ".join(c["args"])])
            self.assertFalse([c for c in r.calls if c["env"] and value in json.dumps(c["env"])])
            self.assertNotIn(value, json.dumps(seen))
        self.assertEqual(writes, [])

    def test_every_wrangler_call_maps_the_primary_account_s_variables(self):
        r = Runner(secret_exists=True)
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
            r = Runner(secret_exists=True)
            rc, out, _ = run(r, environ={k: v for k, v in PRIMARY.items() if k != name})
            self.assertEqual(rc, 1)
            self.assertIn(name, out)
            self.assertEqual(r.calls, [])

    def test_a_refused_command_stops_naming_it_and_not_the_token(self):
        r = Runner(secret_exists=True, fail="secret put")
        rc, out, _ = run(r)
        self.assertEqual(rc, 1)
        self.assertIn("wrangler secret put ROW_STORE_TOKEN", out)
        self.assertIn("refused", out)
        self.assertNotIn(PLANTED, out)
        self.assertNotRegex(out, re.compile("^row-store-token: exists", re.M))


if __name__ == "__main__":
    unittest.main()
