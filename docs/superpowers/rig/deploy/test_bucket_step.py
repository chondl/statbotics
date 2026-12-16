"""The pipeline bucket's access through `deploy.sh`, against a fake `gcloud`.

The bucket `statbotics-staging-site` holds the pipeline's store. No page reads it: pages read
R2, the server and its jobs read it as the service account they run as, and the rig through the
operator's `gcloud`. Its last readers without credentials are the two old blob addresses
(Worker `statbotics-blob-proxy`), which answer from it until the decommissioning retires them.
So the bucket stays publicly readable until `deploy.sh blobs-retire` (decommissioning step 8)
has deleted them, and that step then makes it private (DEPLOY.md §7 and §11). `deploy.sh
bucket` leaves an existing bucket's access as it is and creates a new bucket private; `make
ship` runs neither step.

The fake (`FAKE_GCLOUD` in test_retirement.py), and what it rests on:

SEEN (from the real bucket, Wed 12-16):
  - `gcloud storage buckets get-iam-policy gs://B --format=json` prints `{"bindings": [{"role",
    "members"}], "etag"}`; the bucket had `allUsers` as `roles/storage.objectViewer` and the
    service account `…-compute@developer.gserviceaccount.com` as `roles/storage.objectAdmin`.
  - `gcloud storage buckets describe gs://B --format=json` shows `public_access_prevention`
    `inherited` for a bucket that does not enforce it.
BELIEVED (Google's documentation):
  - `gcloud storage buckets update gs://B --public-access-prevention` enforces it, after which
    no `allUsers` or `allAuthenticatedUsers` binding has effect or can be added.
  - `gcloud storage buckets remove-iam-policy-binding` exits non-zero when the binding is absent.
  - `gcloud storage buckets create` exits non-zero when the bucket exists.
"""
import re
import unittest

from test_retirement import CF_ENV, DEPLOY_SH, HERE, FakeCommands, cloudflare, public_bucket

SA_ADMIN = public_bucket()["bindings"][0]


def public_members(bucket):
    return [m for x in bucket["bindings"] for m in x["members"]
            if m in ("allUsers", "allAuthenticatedUsers")]


class BucketAccessTest(FakeCommands):
    def deploy(self, step, bucket):
        self.write_state({"bucket": bucket, "cloudflare": cloudflare()})
        res = self.run_cmd(["bash", str(DEPLOY_SH), step],
                           extra_env=CF_ENV | {"PROXY_LOGS": str(self.bin / "proxy_logs.py")})
        return res, self.read_state()["bucket"]

    def test_the_bucket_step_leaves_the_live_public_bucket_s_access_as_it_is(self):
        before = public_bucket()
        before["cors"] = False
        res, after = self.deploy("bucket", before)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual((after["pap"], after["bindings"]), (before["pap"], before["bindings"]))
        self.assertTrue(after["cors"])
        self.assertIn("OK: bucket", res.stdout)

    def test_a_new_bucket_is_created_private(self):
        res, after = self.deploy("bucket", {"exists": False, "pap": "inherited", "cors": False,
                                            "bindings": []})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual((after["exists"], after["pap"]), (True, "enforced"))
        self.assertEqual(public_members(after), [])

    def test_blobs_retire_makes_the_bucket_private_after_the_blob_addresses_keeping_the_service_account(self):
        res, after = self.deploy("blobs-retire", public_bucket())
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(after["pap"], "enforced")
        self.assertEqual(public_members(after), [])
        self.assertIn(SA_ADMIN, after["bindings"])
        self.assertIn("blobs-retire: bucket statbotics-staging-site private", res.stdout)
        # The bucket changes only once both addresses are gone: its first call comes after
        # the last Cloudflare call.
        log = self.log.read_text().splitlines()
        last_curl = max(i for i, line in enumerate(log) if '"cmd": "curl"' in line)
        first_bucket = min(i for i, line in enumerate(log) if '"buckets"' in line)
        self.assertGreater(first_bucket, last_curl)

    def test_no_step_grants_public_read(self):
        text = DEPLOY_SH.read_text()
        self.assertNotRegex(text, r"add-iam-policy-binding[^\n]*\n?[^\n]*--member=all(Authenticated)?Users")

    def test_make_ship_changes_no_bucket_s_access(self):
        # Nothing `make ship` runs reaches deploy.sh's bucket steps or changes a bucket's
        # access: the Makefile calls deploy.sh only for `scheduler`, and no rig script the
        # ship runs names a bucket's access.
        makefile = (HERE / "Makefile").read_text()
        self.assertEqual(re.findall(r"\$\(DEPLOY_SH\) (\S+)", makefile), ["scheduler"])
        for path in [HERE / "Makefile", *sorted(HERE.glob("*.py"))]:
            if path.name.startswith("test_"):
                continue
            self.assertNotRegex(path.read_text(), r"public.access.prevention|iam-policy|allUsers",
                                path.name)


if __name__ == "__main__":
    unittest.main()
