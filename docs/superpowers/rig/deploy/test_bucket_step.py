"""`deploy.sh bucket` leaves the pipeline's bucket private, against a fake `gcloud`.

The bucket `statbotics-staging-site` holds the pipeline's store. No page and no client reads
it: pages read R2, the server and its jobs read it as the service account they run as, and the
rig through the operator's `gcloud`. So nobody outside the project may read it (DEPLOY.md §9).

The fake, and what it rests on:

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
import json
import sys
import unittest

from test_retirement import DEPLOY_SH, FakeCommands

FAKE_GCLOUD_BUCKETS = r'''#!/usr/bin/env python3
import json, os, sys
state_path = os.environ["FAKE_STATE"]
state = json.load(open(state_path))
args = [a for a in sys.argv[1:] if not a.startswith("--project")]
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps({"cmd": "gcloud", "args": args}) + "\n")
b = state["bucket"]
def save():
    json.dump(state, open(state_path, "w"))
def flag(name):
    return [a.split("=", 1)[1] for a in args if a.startswith(name + "=")][0]
if args[:3] == ["storage", "buckets", "create"]:
    if b["exists"]:
        sys.stderr.write("ERROR: HTTPError 409: already exists\n"); sys.exit(1)
    b["exists"] = True
    if "--public-access-prevention" in args:
        b["pap"] = "enforced"
    save(); sys.exit(0)
if args[:3] == ["storage", "buckets", "update"]:
    if "--public-access-prevention" in args:
        b["pap"] = "enforced"
    if any(a.startswith("--cors-file") for a in args):
        b["cors"] = True
    save(); sys.exit(0)
if args[:3] == ["storage", "buckets", "get-iam-policy"]:
    print(json.dumps({"bindings": b["bindings"], "etag": "CAc="})); sys.exit(0)
if args[:3] in (["storage", "buckets", "add-iam-policy-binding"], ["storage", "buckets", "remove-iam-policy-binding"]):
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

SA_ADMIN = {"role": "roles/storage.objectAdmin",
            "members": ["serviceAccount:630091002690-compute@developer.gserviceaccount.com"]}
PUBLIC = {"role": "roles/storage.objectViewer", "members": ["allUsers"]}


class BucketStepTest(FakeCommands):
    def setUp(self):
        super().setUp()
        path = self.bin / "gcloud"
        path.write_text(FAKE_GCLOUD_BUCKETS.replace("/usr/bin/env python3", sys.executable, 1))

    def bucket_step(self, bucket):
        self.write_state({"bucket": bucket})
        res = self.run_cmd(["bash", str(DEPLOY_SH), "bucket"])
        return res, self.read_state()["bucket"]

    def public_members(self, bucket):
        return [m for x in bucket["bindings"] for m in x["members"]
                if m in ("allUsers", "allAuthenticatedUsers")]

    def test_the_live_public_bucket_is_made_private_keeping_the_service_account(self):
        res, after = self.bucket_step({"exists": True, "pap": "inherited", "cors": False,
                                       "bindings": [json.loads(json.dumps(SA_ADMIN)), dict(PUBLIC)]})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(after["pap"], "enforced")
        self.assertEqual(self.public_members(after), [])
        self.assertIn(SA_ADMIN, after["bindings"])
        self.assertIn("OK: bucket", res.stdout)

    def test_a_new_bucket_is_made_private_and_a_second_run_changes_nothing(self):
        res, after = self.bucket_step({"exists": False, "pap": "inherited", "cors": False, "bindings": []})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual((after["exists"], after["pap"]), (True, "enforced"))
        self.assertEqual(self.public_members(after), [])
        self.write_state({"bucket": after})
        res = self.run_cmd(["bash", str(DEPLOY_SH), "bucket"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.read_state()["bucket"]["bindings"], after["bindings"])

    def test_no_step_grants_public_read(self):
        text = DEPLOY_SH.read_text()
        self.assertNotRegex(text, r"add-iam-policy-binding[^\n]*\n?[^\n]*--member=all(Authenticated)?Users")


if __name__ == "__main__":
    unittest.main()
