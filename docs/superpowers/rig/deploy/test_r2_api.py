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


class ConditionalWrites(unittest.TestCase):
    """put_conditional through R2's S3 interface, signed with the key derived from the token."""

    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=["statbotics-private"])
        self.log = []
        self.r2 = api("statbotics-private", fakes.opener(self.model, self.log))

    def flaky(self, faults):
        """The model's opener behind `faults`, one per S3 request in turn (an HTTP status or an
        exception), then the model's own answer."""
        inner = fakes.opener(self.model, self.log)
        left = list(faults)

        def open_(req, timeout=None):
            if "r2.cloudflarestorage" in req.full_url and left:
                fault = left.pop(0)
                self.log.append((req.get_method(), req.full_url, {}, req.data, timeout))
                if isinstance(fault, int):
                    raise urllib.error.HTTPError(req.full_url, fault, "fake", {}, io.BytesIO(b"<Error><Code>X</Code></Error>"))
                raise fault
            return inner(req, timeout)
        self.r2.opener = open_
        self.slept = []
        self.r2.sleep = self.slept.append
        self.r2.say = lambda line: None

    def s3_puts(self):
        return [e for e in self.log if e[0] == "PUT" and "r2.cloudflarestorage" in e[1]]

    def test_a_passing_fault_of_the_s3_interface_is_tried_again_bounded(self):
        """A 5xx or no answer from R2's S3 interface is tried again (TRIES requests in all, the
        rig's waits between), each try signed anew; a condition that does not hold is never
        tried again; the last fault raises naming it."""
        self.flaky([503, urllib.error.URLError(TimeoutError("timed out"))])
        etag = self.r2.put_conditional("failures/_started.json", b"1", None)
        self.assertEqual(self.r2.get_tagged("failures/_started.json"), (b"1", etag))
        self.assertEqual((len(self.s3_puts()), self.slept), (3, list(r2_api.WAITS_S)))
        self.log.clear()
        self.flaky([])
        with self.assertRaises(r2_api.Conflict):
            self.r2.put_conditional("failures/_started.json", b"2", None)
        self.assertEqual((len(self.s3_puts()), self.slept), (1, []))
        self.log.clear()
        self.flaky([502, 503, 504])
        with self.assertRaises(r2_api.R2Error) as cm:
            self.r2.put_conditional("failures/_started.json", b"3", etag)
        self.assertIn("504", str(cm.exception))
        self.assertEqual(len(self.s3_puts()), r2_api.TRIES)
        self.log.clear()
        self.flaky([urllib.error.URLError(TimeoutError("timed out"))] * 3)
        with self.assertRaises(r2_api.R2Error) as cm:
            self.r2.put_conditional("failures/_started.json", b"3", etag)
        self.assertIn("no answer", str(cm.exception))
        self.assertEqual(self.r2.get("failures/_started.json"), b"1")

    def test_the_v4_interface_writes_whatever_the_condition_says_as_seen(self):
        # testdata/r2/conditional-match-stale.json and -existing-none-match.json: 200, written.
        for name in ("conditional-match-stale.json", "conditional-existing-none-match.json"):
            self.assertEqual(fakes.recorded(name)[1], 200, name)
        self.r2.put("k", b"1")
        path = "/client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-private/objects/k"
        for headers in ({"if-match": '"stale"'}, {"if-none-match": "*"}):
            status, _, _ = self.model.handle("PUT", path, {}, b"2", headers)
            self.assertEqual(status, 200)
        self.assertEqual(self.r2.get("k"), b"2")

    def test_a_condition_that_does_not_hold_is_a_conflict_and_writes_nothing(self):
        etag = self.r2.put_conditional("watcher/writer_state.json", b"1", None)
        self.assertEqual(self.r2.get_tagged("watcher/writer_state.json"), (b"1", etag))
        with self.assertRaises(r2_api.Conflict):
            self.r2.put_conditional("watcher/writer_state.json", b"2", None)
        newer = self.r2.put_conditional("watcher/writer_state.json", b"3", etag)
        with self.assertRaises(r2_api.Conflict):
            self.r2.put_conditional("watcher/writer_state.json", b"4", etag)
        self.assertEqual(self.r2.get_tagged("watcher/writer_state.json"), (b"3", newer))
        self.r2.delete("watcher/writer_state.json")
        with self.assertRaises(r2_api.Conflict):
            self.r2.put_conditional("watcher/writer_state.json", b"5", newer)
        self.assertIsNone(self.r2.get("watcher/writer_state.json"))

    def test_a_json_record_is_written_over_the_etag_read_whatever_its_size(self):
        """Cloudflare's v4 GET answers a JSON object of 51 bytes or more with a weak ETag, W/"…",
        which R2's S3 interface refuses as If-Match (seen Sat 2026-12-26: every second
        conditional write of the switch record, the request list and the judging starts would
        be refused). The ETag a conditional write is made over is read at the S3 interface."""
        record = json.dumps({"schema": 1, "writer": "tick", "step": "settled", "pad": "x" * 200}).encode()
        self.r2.put_conditional("watcher/writer_state.json", record, None)
        body, etag = self.r2.get_tagged("watcher/writer_state.json")
        self.assertEqual(body, record)
        self.assertFalse(etag.startswith("W/"), etag)
        newer = self.r2.put_conditional("watcher/writer_state.json", record + b" ", etag)
        self.assertEqual(self.r2.get_tagged("watcher/writer_state.json"), (record + b" ", newer))
        self.assertIsNone(self.r2.get_tagged("watcher/absent.json"))
        recorded = fakes.recorded("object-get-weak-etag.json")
        self.assertTrue(recorded[2]["etag"].startswith('W/"'), recorded[2])

    def test_the_put_goes_to_r2_s_s3_interface_signed_with_the_derived_key_never_carrying_a_secret(self):
        self.r2.put_conditional("watcher/requests.json", b"{}", None)
        method, url, headers, _, _ = self.log[-1]
        self.assertEqual((method, url), ("PUT", "https://ACCOUNT_ID.r2.cloudflarestorage.com/statbotics-private/watcher/requests.json"))
        self.assertTrue(headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=planted-token-id/"))
        self.assertIn("/auto/s3/aws4_request, SignedHeaders=content-type;host;if-none-match;x-amz-content-sha256;x-amz-date,",
                      headers["authorization"])
        import hashlib
        secret = hashlib.sha256(TOKEN.encode()).hexdigest()
        every = json.dumps([[str(x) for x in entry] for entry in self.log])
        self.assertNotIn(secret, every)
        self.assertNotIn(TOKEN, json.dumps([str(e[2].get("authorization")) for e in self.log if "r2.cloudflarestorage" in e[1]]))
        # The key id is asked of token verify once, however many writes.
        self.r2.put_conditional("watcher/requests.json", b"[]", self.r2.get_tagged("watcher/requests.json")[1])
        self.assertEqual(sum(1 for e in self.log if e[1].endswith("/user/tokens/verify")), 1)

    def test_the_signature_is_fixed_by_its_inputs_and_covers_the_condition(self):
        # The real interface accepting the signature is the calibration's to show (seen Thu
        # 2026-12-24); here: the same request at the same moment signs the same, and a change
        # of the condition changes the signature.
        self.r2.now = lambda: 1798761600.0  # Thu 2026-12-31 16:00 PT
        self.r2._key_id = "planted-token-id"
        a = self.r2._s3_request("PUT", "k", b"x", {"Content-Type": "application/json", "If-Match": '"a"'})
        b = self.r2._s3_request("PUT", "k", b"x", {"Content-Type": "application/json", "If-Match": '"a"'})
        c = self.r2._s3_request("PUT", "k", b"x", {"Content-Type": "application/json", "If-Match": '"b"'})
        self.assertEqual(a.get_header("Authorization"), b.get_header("Authorization"))
        self.assertNotEqual(a.get_header("Authorization"), c.get_header("Authorization"))
        self.assertEqual(a.get_header("X-amz-date"), "20270101T000000Z")

    def test_another_refusal_raises_naming_s3_s_code(self):
        r2 = r2_api.R2Api("statbotics-private", TOKEN, ACCOUNT, opener=fakes.opener(self.model))
        r2._key_id = "another-id"
        with self.assertRaises(r2_api.R2Error) as cm:
            r2.put_conditional("k", b"1", None)
        self.assertIn("401 Unauthorized", str(cm.exception))  # as testdata/r2/s3-get-other-key-id.json

    def test_the_model_answers_as_the_recordings_do(self):
        r2 = r2_api.R2Api("statbotics-private", TOKEN, ACCOUNT, opener=fakes.opener(self.model))
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out)
        self.assertTrue(r2_api.calibrate_conditional(r2, out, out=lambda line: None))
        for name in sorted(r2_api.CONDITIONAL_CASES):
            with open(os.path.join(out, f"s3-conditional-{name}.json")) as f:
                got = json.load(f)
            with open(os.path.join(fakes.TESTDATA_R2, f"s3-conditional-{name}.json")) as f:
                seen = json.load(f)
            self.assertEqual((got["status"], got["body"], sorted(got["headers"])),
                             (seen["status"], seen["body"], sorted(seen["headers"])), name)
            self.assertEqual(got["request"], seen["request"], name)


class ConditionalCalibration(unittest.TestCase):
    """The calibration of conditional writes through R2's S3 interface (the watcher-in-production
    plan, "Outside systems"), run here against the model, which answers as the recordings."""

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
        self.assertEqual(kept, [f"s3-conditional-{n}.json" for n in sorted(r2_api.CONDITIONAL_CASES)])
        answers = {}
        for name in kept:
            with open(os.path.join(self.out, name)) as f:
                rec = json.load(f)
            self.assertEqual(sorted(rec), ["body", "headers", "request", "status"])
            self.assertNotIn("planted-account-0123", json.dumps(rec))
            self.assertEqual("PUT https://ACCOUNT_ID.r2.cloudflarestorage.com/statbotics-private/calibration/conditional-probe.json",
                             rec["request"])
            answers[name] = rec["status"]
        self.assertEqual(answers, {"s3-conditional-absent-none-match.json": 200, "s3-conditional-match-current.json": 200,
                                   "s3-conditional-match-stale.json": 412, "s3-conditional-existing-none-match.json": 412,
                                   "s3-conditional-match-absent.json": 412})
        self.assertEqual(lines[-1], "conditional-writes: honoured (If-Match and If-None-Match: * refused with 412,"
                                    " nothing written)")
        # The probe is gone after the run; the token is printed nowhere.
        self.assertIsNone(self.r2.get(r2_api.CONDITIONAL_KEY))
        for n in kept:
            with open(os.path.join(self.out, n)) as f:
                self.assertNotIn(TOKEN, f.read())
        self.assertNotIn(TOKEN, "\n".join(lines))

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
        self.assertEqual(len(os.listdir(self.out)), 5)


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
