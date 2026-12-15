"""Tests of icons_compare.py with a fake `gcloud` and a fake Cloudflare object list.

Cloudflare's object list (`GET /accounts/{account}/r2/buckets/{bucket}/objects`):
SEEN, testdata/r2/objects-icons-2027.json, the calibration of Tue 12-15 (each object's
`etag` the hex MD5 of a single-part upload; `result_info.cursor` and `is_truncated` page
the list). BELIEVED: `gcloud storage objects list --format=json` prints a JSON list whose
objects carry `name` and `md5_hash` (base64 of the MD5)."""
import base64
import json
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import icons_compare as ic

PAGE = json.loads((Path(__file__).parent / "testdata" / "r2" / "objects-icons-2027.json").read_text())["body"]
MD5 = {"icons/2027/0": "b2382248b2f91dca6658caa62ec49b6b", "icons/2027/1000": "ae8dc8f0e3a9bf278db8af4bb741f723",
       "icons/2027/2000": "00112233445566778899aabbccddeeff"}


def b64(hexmd5):
    return base64.b64encode(bytes.fromhex(hexmd5)).decode()


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def r2_opener(last_etag="00112233445566778899aabbccddeeff"):
    """Two pages: the recorded one, then one holding icons/2027/2000.bin."""
    second = {"success": True, "errors": [], "messages": [],
              "result": [{"key": "icons/2027/2000.bin", "etag": last_etag}],
              "result_info": {"is_truncated": False, "per_page": 1000}}
    asked = []

    def opener(req, timeout=None):
        asked.append(req.full_url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)
        return Answer(second if "cursor" in q else PAGE)
    return opener, asked


def gcloud(md5=MD5):
    calls = []

    def run(args):
        calls.append(args)
        return json.dumps([{"name": k, "bucket": "b", "md5_hash": b64(v)} for k, v in md5.items()])
    return run, calls


def compare(run, opener):
    out = []
    ok = ic.compare("statbotics-staging-site", "statbotics-site", run=run, opener=opener,
                    token="t", account="acc", say=out.append)
    return ok, out


class IconsCompare(unittest.TestCase):
    def test_every_file_with_the_same_md5_passes(self):
        run, calls = gcloud()
        opener, asked = r2_opener()
        ok, out = compare(run, opener)
        self.assertTrue(ok)
        self.assertEqual(out[-1], "3 of 3 match")
        self.assertEqual(calls, [["gcloud", "storage", "objects", "list",
                                  "gs://statbotics-staging-site/icons/**", "--format=json"]])
        self.assertEqual(len(asked), 2)
        self.assertTrue(asked[0].startswith(
            "https://api.cloudflare.com/client/v4/accounts/acc/r2/buckets/statbotics-site/objects?"))
        self.assertIn("prefix=icons%2F", asked[0])

    def test_a_differing_md5_is_printed_and_fails(self):
        run, _ = gcloud()
        opener, _ = r2_opener(last_etag="ffffffffffffffffffffffffffffffff")
        ok, out = compare(run, opener)
        self.assertFalse(ok)
        self.assertIn("differs: icons/2027/2000 Google 00112233445566778899aabbccddeeff, "
                      "site bucket ffffffffffffffffffffffffffffffff", out)
        self.assertEqual(out[-1], "2 of 3 match")

    def test_a_file_without_its_copy_is_printed_and_fails(self):
        run, _ = gcloud(dict(MD5, **{"icons/2026/0": "0" * 32}))
        opener, _ = r2_opener()
        ok, out = compare(run, opener)
        self.assertFalse(ok)
        self.assertIn("no copy: icons/2026/0", out)
        self.assertEqual(out[-1], "3 of 4 match")

    def test_no_file_in_google_fails(self):
        run, _ = gcloud({})
        opener, _ = r2_opener()
        ok, out = compare(run, opener)
        self.assertFalse(ok)
        self.assertEqual(out[-1], "0 of 0 match")

    def test_a_refused_list_fails(self):
        def opener(req, timeout=None):
            return Answer({"success": False, "errors": [{"message": "Authentication error"}], "result": None})
        run, _ = gcloud()
        with self.assertRaises(SystemExit) as e:
            compare(run, opener)
        self.assertIn("Authentication error", str(e.exception))

    def test_a_missing_token_fails_naming_it(self):
        with mock.patch.dict(ic.os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as e:
                ic.cloudflare_env()
        self.assertIn("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", str(e.exception))


if __name__ == "__main__":
    unittest.main()
