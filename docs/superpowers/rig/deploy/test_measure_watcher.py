"""The watcher measurement's rig step (measure_watcher.py, `deploy.sh matchday-measure`), against
fakes: every name it deploys or removes is the rehearsal's, its image is digest-pinned, and its
removal deletes only objects under measure/. Nothing here reaches Cloudflare or Google."""
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import measure_watcher as wm

HERE = Path(__file__).resolve().parent
IMAGE = "registry.cloudflare.com/acct/statbotics-matchday-measure@sha256:" + "a" * 64


class NamesTest(unittest.TestCase):
    def test_rehearsal_names_pass(self):
        for name in ("statbotics-matchday", "statbotics-matchday-measure", "statbotics-matchday-site", "matchday-x"):
            self.assertEqual(wm.rehearsal_name(name), name)

    def test_other_names_are_refused(self):
        for name in ("statbotics-site", "statbotics-private", "statbotics-api-worker", "statbotics-matchdayx",
                     "statbotics-proxy", ""):
            with self.assertRaises(SystemExit):
                wm.rehearsal_name(name)

    def test_the_config_names_only_the_rehearsal_s_resources(self):
        config = wm.wrangler_config(IMAGE, "acct", "https://stand-in.example")
        self.assertEqual(config["name"], "statbotics-matchday-measure")
        self.assertEqual([c["name"] for c in config["containers"]], ["statbotics-matchday-measure"])
        self.assertEqual(config["containers"][0]["scheduling_policy"], "durable_object")
        self.assertEqual(config["containers"][0]["images"], {"measure": {"image": IMAGE}})
        self.assertNotIn("routes", config)

    def test_an_image_by_tag_alone_is_refused(self):
        with self.assertRaises(SystemExit):
            wm.wrangler_config("registry.cloudflare.com/acct/statbotics-matchday-measure:t", "acct", "https://s")

    def test_sizes(self):
        self.assertEqual(wm.parse_sizes("1x2048,2x4096,1x2500"),
                         [(1, 2048, "1vcpu-2gib"), (2, 4096, "2vcpu-4gib"), (1, 2500, "1vcpu-2500mib")])
        with self.assertRaises(SystemExit):
            wm.parse_sizes("1g")


class FakeBucket:
    def __init__(self, keys):
        self.keys = list(keys)
        self.deleted = []

    def list(self, prefix):
        return [k for k in self.keys if k.startswith(prefix)]

    def delete(self, key):
        self.deleted.append(key)
        self.keys.remove(key)


class RemoveTest(unittest.TestCase):
    def test_removal_deletes_the_worker_app_image_and_only_measure_objects(self):
        bucket = FakeBucket(["measure/1vcpu-2gib/busy/a.bin", "measure/x.bin", "v2/manifest.bin", "manifest.bin"])
        calls = []
        apps = ['[{"id": "app-1", "name": "statbotics-matchday-measure"}, {"id": "app-2", "name": "other"}]', "[]"]

        class CF:
            token, account = "t", "acct"

            def clean_measure(self):
                # The backend's clean, whose prefix rule backend/tests/test_watcher_measure.py holds.
                for key in bucket.list("measure/"):
                    bucket.delete(key)
                return "MEASURE removed 2 objects under measure/"

            def delete_worker(self, name):
                calls.append(["delete-worker", name])
                return "deleted"

            def wrangler(self, args, input_text=None, check=True):
                calls.append(args)
                if args[:2] == ["containers", "list"]:
                    out = apps.pop(0)
                elif args[:3] == ["containers", "images", "list"]:
                    out = '[{"name": "statbotics-matchday-measure", "tags": ["t1"]}, {"name": "other", "tags": ["z"]}]'
                else:
                    out = ""
                return subprocess.CompletedProcess(args, 0, out, "")

        lines = []

        class Out:
            def write(self, text):
                lines.append(text)

        with mock.patch.object(wm.r2_api, "R2Api", lambda b, t, a: bucket):
            wm.remove(CF(), Out())
        self.assertIn(["delete-worker", "statbotics-matchday-measure"], calls)
        self.assertIn(["containers", "delete", "app-1"], calls)
        self.assertNotIn(["containers", "delete", "app-2"], calls)
        self.assertIn(["containers", "images", "delete", "statbotics-matchday-measure:t1"], calls)
        self.assertNotIn(["containers", "images", "delete", "other:z"], calls)
        self.assertEqual(sorted(bucket.deleted), ["measure/1vcpu-2gib/busy/a.bin", "measure/x.bin"])
        self.assertEqual(bucket.keys, ["v2/manifest.bin", "manifest.bin"])


class HostCheckTest(unittest.TestCase):
    def test_the_google_payload_holds_this_checkout_s_three_modules_and_no_delimiter(self):
        import base64
        import re
        import zlib

        script = wm.google_payload()
        self.assertNotIn(wm.ARGS_DELIMITER, script)
        compile(script, "payload", "exec")
        parts = dict(re.findall(r"\('([\w.]+)', '([A-Za-z0-9+/=]+)'\)", script))
        self.assertEqual(sorted(parts), sorted(name for name, _ in wm.PAYLOAD_MODULES))
        for name, path in wm.PAYLOAD_MODULES:
            self.assertEqual(zlib.decompress(base64.b64decode(parts[name])), (wm.BACKEND / path).read_bytes(), name)

    def test_the_google_execution_is_deleted_even_when_it_printed_no_line(self):
        calls = []

        def gcloud(args, timeout=900):
            calls.append(args[:3])
            if args[:3] == ["run", "jobs", "execute"]:
                self.assertIn("statbotics-matchday-fill", args)
                return json.dumps({"metadata": {"name": "statbotics-matchday-fill-abc"}})
            if args[:2] == ["logging", "read"]:
                return "[]"
            return ""

        with mock.patch.object(wm, "gcloud", gcloud), mock.patch.object(wm.time, "sleep", lambda s: None), \
                mock.patch.dict(os.environ, {"PROJECT_ID": "p"}), tempfile.TemporaryDirectory() as out:
            with self.assertRaises(SystemExit):
                wm.hostcheck_google(SimpleNamespace(out=out, region="us-central1"), io.StringIO())
        self.assertEqual(calls[-1], ["run", "jobs", "executions"])

    def test_the_comparison_names_any_host_that_differs(self):
        def run(core, seasons=None, machine="x86_64"):
            d = {"core": core, "host": {"machine": machine, "cpu": "c", "avx512f": False}}
            if seasons:
                d["seasons_all"] = seasons
            return {"digests": d}

        with tempfile.TemporaryDirectory() as folder:
            for name, body in (("local", run("a", "s", "aarch64")), ("google", run("a")),
                               ("cloudflare-1", run("a", "s")), ("cloudflare-2", run("a", "s"))):
                Path(folder, f"{name}.json").write_text(json.dumps(body))
            self.assertTrue(wm.hostcheck_compare(folder, io.StringIO()))
            Path(folder, "cloudflare-3.json").write_text(json.dumps(run("b", "s")))
            out = io.StringIO()
            self.assertFalse(wm.hostcheck_compare(folder, out))
            self.assertIn("cloudflare-3", out.getvalue())
            self.assertIn("the hosts DIFFER", out.getvalue())


class DeployStepTest(unittest.TestCase):
    def test_the_step_refuses_a_bucket_that_is_not_the_rehearsal_s(self):
        env_file = HERE / "testdata" / "watcher-measure-wrong.env"
        env_file.write_text((HERE.parents[3] / "backend/matchday/matchday.env").read_text()
                            .replace("MATCHDAY_R2_BUCKET=statbotics-matchday-site", "MATCHDAY_R2_BUCKET=statbotics-site"))
        self.addCleanup(env_file.unlink)
        env = dict(os.environ, MATCHDAY_ENV_FILE=str(env_file), POPCORNPENGUINS_CLOUDFLARE_API_TOKEN="x",
                   POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID="y", MEASURE_OUT="/nonexistent", MEASURE_DATA="/nonexistent",
                   PATH="/nonexistent-bin:/usr/bin:/bin")
        out = subprocess.run([str(HERE / "deploy.sh"), "matchday-measure-remove"], env=env, capture_output=True,
                             text=True, timeout=60)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("'statbotics-site' is not a name of the match-day rehearsal", out.stderr)


if __name__ == "__main__":
    unittest.main()
