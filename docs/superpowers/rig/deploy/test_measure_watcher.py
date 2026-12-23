"""The watcher measurement's rig step (measure_watcher.py, `deploy.sh matchday-measure`), against
fakes: every name it deploys or removes is the rehearsal's, its image is digest-pinned, and its
removal deletes only objects under measure/. Nothing here reaches Cloudflare or Google."""
import os
import subprocess
import unittest
from pathlib import Path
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
