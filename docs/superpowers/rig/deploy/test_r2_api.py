"""Tests of r2_api.py: each call's request, and the answer it reads, from testdata/r2/
(the calibration's recorded answers) where one was recorded, else from CloudflareModel."""
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest import mock

import r2_api
import test_fakes as fakes

ACCOUNT = "ACCOUNT_ID"
TOKEN = "planted-cloudflare-token-0123456789"


class RecordedOpener:
    """Answers a request with the recording whose request line it matches."""

    def __init__(self, *names, extra=None):
        self.recordings = {}
        for n in names:
            line, status, headers, body = fakes.recorded(n)
            self.recordings[line] = (status, headers, body)
        self.extra = extra or {}
        self.seen = []

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        line = f"{req.get_method()} {url.path}" + (f"?{url.query}" if url.query else "")
        self.seen.append((line, dict(req.header_items()), timeout))
        status, headers, body = self.recordings.get(line) or self.extra[line]
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "recorded", headers, io.BytesIO(body))
        return fakes._Resp(status, headers, body)


def api(bucket, opener):
    return r2_api.R2Api(bucket, TOKEN, ACCOUNT, opener=opener, api="https://api.cloudflare.com/client/v4")


class RecordedCalls(unittest.TestCase):
    def test_get_reads_an_object_s_bytes(self):
        op = RecordedOpener("object-get.json")
        data = api("statbotics-site", op).get("icons/2027/0.bin")
        self.assertEqual(len(data), 390167)
        line, headers, timeout = op.seen[0]
        self.assertEqual(line, "GET /client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-site/objects/icons%2F2027%2F0.bin")
        self.assertEqual(headers["Authorization"], f"Bearer {TOKEN}")
        self.assertEqual(headers["User-agent"], r2_api.USER_AGENT)
        self.assertEqual(timeout, 30)

    def test_get_of_an_absent_object_is_none(self):
        op = RecordedOpener("object-absent.json")
        self.assertIsNone(api("statbotics-site", op).get("calibration/absent.json"))

    def test_another_error_raises(self):
        line = "GET /client/v4/accounts/ACCOUNT_ID/r2/buckets/b/objects/k"
        op = RecordedOpener(extra={line: (403, {}, b'{"success": false, "errors": [{"code": 10000}]}')})
        with self.assertRaises(urllib.error.HTTPError):
            api("b", op).get("k")

    def test_a_404_other_than_an_absent_key_raises(self):
        # Only code 10007 means "no such object"; an absent bucket (10006) is a wrong address.
        line = "GET /client/v4/accounts/ACCOUNT_ID/r2/buckets/b/objects/k"
        for body in (b'{"success": false, "errors": [{"code": 10006, "message": "The specified bucket does not exist."}]}',
                     b"<html>not found</html>"):
            op = RecordedOpener(extra={line: (404, {}, body)})
            with self.assertRaises(r2_api.R2Error):
                api("b", op).get("k")

    def test_bucket_exists_reads_the_bucket_s_answer(self):
        op = RecordedOpener("bucket-site.json", "bucket-private-absent.json")
        self.assertTrue(api("statbotics-site", op).bucket_exists())
        self.assertFalse(api("statbotics-private", op).bucket_exists())

    def test_list_follows_the_cursor(self):
        last = "GET /client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-site/objects?prefix=icons%2F2027%2F&per_page=2&cursor="
        line, status, headers, body = fakes.recorded("objects-icons-2027.json")
        import json
        cursor = json.loads(body)["result_info"]["cursor"]
        op = RecordedOpener("objects-icons-2027.json", extra={
            last + urllib.parse.quote_plus(cursor): (200, {}, b'{"success": true, "result": [{"key": "icons/2027/2000.bin"}], "result_info": {"is_truncated": false}}')})
        r2 = api("statbotics-site", op)
        r2.per_page = 2
        self.assertEqual(r2.list("icons/2027/"), ["icons/2027/0.bin", "icons/2027/1000.bin", "icons/2027/2000.bin"])
        self.assertEqual(len(op.seen), 2)


    def test_the_derived_key_is_the_token_s_id_and_the_sha256_of_its_value(self):
        # The pair production's pipeline holds (seen Tue 2026-12-22), which the rehearsal stores
        # under its own names: the id from token verify, the secret computed with no call.
        import hashlib
        op = RecordedOpener("token-verify.json")
        r2 = api(None, op)
        self.assertEqual(r2.derived_key("id"), "TOKEN_ID")
        self.assertEqual(r2.derived_key("secret"), hashlib.sha256(TOKEN.encode()).hexdigest())
        self.assertEqual([s[0] for s in op.seen], ["GET /client/v4/user/tokens/verify"])
        self.assertEqual(op.seen[0][1]["Authorization"], f"Bearer {TOKEN}")
        line = "GET /client/v4/user/tokens/verify"
        for body in (b'{"success": true, "result": {"id": "TOKEN_ID", "status": "disabled"}}',
                     b'{"success": false, "errors": [{"code": 1000}]}'):
            with self.assertRaises(r2_api.R2Error):
                api(None, RecordedOpener(extra={line: (200, {}, body)})).derived_key("id")

    def test_put_and_delete_read_the_recorded_write_answers(self):
        op = RecordedOpener("object-put.json", "object-delete.json")
        r2 = api("statbotics-private", op)
        r2.put("calibration/probe.json", b'{"probe": 1}')
        r2.delete("calibration/probe.json")
        self.assertEqual([s[0].split(" ")[0] for s in op.seen], ["PUT", "DELETE"])

    def test_delete_of_an_absent_key_leaves_it_absent_and_another_refusal_raises(self):
        line = "DELETE /client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-private/objects/calibration%2Fabsent.json"
        op = RecordedOpener("object-delete-absent.json")
        self.assertIsNone(api("statbotics-private", op).delete("calibration/absent.json"))
        refused = RecordedOpener(extra={line: (200, {}, b'{"success": false, "errors": [{"code": 10006}]}')})
        with self.assertRaises(r2_api.R2Error):
            api("statbotics-private", refused).delete("calibration/absent.json")

    def test_the_model_answers_writes_as_the_recordings_do(self):
        import json
        model = fakes.CloudflareModel(buckets=["statbotics-private"])
        answers = []
        for method in ("PUT", "DELETE"):
            status, _, body = model.handle(
                method, "/client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-private/objects/calibration%2Fprobe.json",
                {}, b'{"probe": 1}', {"content-type": "application/json"})
            answers.append((status, json.loads(body)))
        for (status, body), name in zip(answers, ("object-put.json", "object-delete.json")):
            _, rec_status, _, rec_body = fakes.recorded(name)
            rec = json.loads(rec_body)
            self.assertEqual(status, rec_status, name)
            self.assertLessEqual(set(body["result"]), set(rec["result"]), name)
            self.assertEqual({k: type(v) for k, v in body["result"].items()},
                             {k: type(rec["result"][k]) for k in body["result"]}, name)


class BelievedCalls(unittest.TestCase):
    """Calls through CloudflareModel, whose write answers follow the second calibration."""

    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=["statbotics-private"])
        self.r2 = api("statbotics-private", fakes.opener(self.model))

    def test_put_get_list_delete(self):
        self.r2.put("failures/a.json", b"{}")
        self.assertEqual(self.r2.get("failures/a.json"), b"{}")
        self.assertEqual(self.r2.list("failures/"), ["failures/a.json"])
        method, path, _, body, headers = self.model.requests[0]
        self.assertEqual((method, path), ("PUT", "/client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-private/objects/failures%2Fa.json"))
        self.assertEqual(headers["content-type"], "application/json")
        self.r2.delete("failures/a.json")
        self.assertIsNone(self.r2.get("failures/a.json"))

    def test_put_many_puts_every_item(self):
        self.r2.put_many([(f"k/{i}", bytes([i])) for i in range(20)], workers=4)
        self.assertEqual(len(self.r2.list("k/")), 20)

    def test_a_refused_write_raises(self):
        self.model.fail[("PUT", "/client/v4")] = 403
        with self.assertRaises(urllib.error.HTTPError):
            self.r2.put("x", b"1")

    def test_create_bucket_posts_only_its_name(self):
        r2 = api("statbotics-new", fakes.opener(self.model))
        self.assertFalse(r2.bucket_exists())
        r2.create_bucket()
        self.assertTrue(r2.bucket_exists())
        posts = [r for r in self.model.requests if r[0] == "POST"]
        self.assertEqual(posts[0][3], b'{"name": "statbotics-new"}')

    def test_probe_prints_statuses_and_headers_never_the_token(self):
        lines = []
        r2_api.probe(self.r2, out=lines.append)
        text = "\n".join(lines)
        self.assertIn("PUT /statbotics-private/objects/calibration%2Fprobe.json -> 200", text)
        self.assertIn("DELETE ", text)
        self.assertNotIn(TOKEN, text)
        self.assertIsNone(self.r2.get(r2_api.PROBE_KEY))


class ConditionalCalibration(unittest.TestCase):
    """The one-off calibration of the v4 object interface's conditional writes (the
    watcher-in-production plan, "Outside systems"): run against the model here, whose honouring
    of If-Match and If-None-Match: * is the belief the calibration tests."""

    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=["statbotics-private"])
        self.r2 = r2_api.R2Api("statbotics-private", TOKEN, "planted-account-0123", opener=fakes.opener(self.model))
        self.out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.out)

    def test_each_conditional_answer_is_kept_and_the_verdict_printed(self):
        lines = []
        honoured = r2_api.calibrate_conditional(self.r2, self.out, out=lines.append)
        self.assertTrue(honoured)
        kept = sorted(os.listdir(self.out))
        self.assertEqual(kept, [f"conditional-{n}.json" for n in sorted(r2_api.CONDITIONAL_CASES)])
        answers = {}
        for name in kept:
            with open(os.path.join(self.out, name)) as f:
                rec = json.load(f)
            self.assertEqual(sorted(rec), ["body", "headers", "request", "status"])
            self.assertNotIn("planted-account-0123", json.dumps(rec))
            self.assertIn("/accounts/ACCOUNT_ID/r2/buckets/statbotics-private/objects/calibration%2Fconditional-probe.json",
                          rec["request"])
            answers[name] = rec["status"]
        self.assertEqual(answers, {"conditional-absent-none-match.json": 200, "conditional-match-current.json": 200,
                                   "conditional-match-stale.json": 412, "conditional-existing-none-match.json": 412})
        self.assertEqual(lines[-1], "conditional-writes: honoured (If-Match and If-None-Match: * refused with 412,"
                                    " nothing written)")
        # The probe is gone after the run; the token is printed nowhere.
        self.assertIsNone(self.r2.get(r2_api.CONDITIONAL_KEY))
        self.assertNotIn(TOKEN, "\n".join(lines) + "".join(open(os.path.join(self.out, n)).read() for n in kept))

    def test_a_write_that_ignores_the_condition_is_not_honoured(self):
        # As if Cloudflare's v4 interface took a PUT whatever its condition: the verdict says so,
        # naming the case, and the answers are kept all the same.
        real = self.model.handle

        def careless(method, path, query, body, headers):
            headers = {k: v for k, v in headers.items() if k not in ("if-match", "if-none-match")}
            return real(method, path, query, body, headers)

        self.model.handle = careless
        lines = []
        self.assertFalse(r2_api.calibrate_conditional(self.r2, self.out, out=lines.append))
        self.assertIn("conditional-writes: NOT honoured", lines[-1])
        self.assertIn("match-stale answered 200", lines[-1])
        self.assertEqual(len(os.listdir(self.out)), 4)


class Environment(unittest.TestCase):
    def test_each_missing_variable_fails_naming_it(self):
        with mock.patch.dict(os.environ, {r2_api.TOKEN_VAR: "", r2_api.ACCOUNT_VAR: "a"}):
            with self.assertRaises(SystemExit) as cm:
                r2_api.from_environment("b")
            self.assertIn(r2_api.TOKEN_VAR, str(cm.exception))
        env = {k: v for k, v in os.environ.items() if k != r2_api.ACCOUNT_VAR}
        env[r2_api.TOKEN_VAR] = "t"
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(SystemExit) as cm:
                r2_api.from_environment("b")
            self.assertIn(r2_api.ACCOUNT_VAR, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
