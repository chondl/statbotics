"""Tests of api_worker_sentry_test.py, the first half of `make api-worker-sentry-test` (interfaces 7.1, 11).

`gcloud` is a recording stand-in for subprocess.run; the API Worker's route a recording transport.
"""
import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout

import api_worker_sentry_test as awst

PLANTED = "planted-row-store-token-Zq81mW0v"
ADDRESS = "https://api-test-statbotics.popcornpenguins.com"


def run(answer=(200, b'{"sent":true}'), gcloud_code=0):
    calls, sent = [], []

    def runner(args, input=None, capture_output=False, text=False, env=None):
        calls.append({"args": list(args), "input": input})
        return subprocess.CompletedProcess(args, gcloud_code, PLANTED if gcloud_code == 0 else "", "denied\n")

    def transport(url, method, timeout_s, headers):
        sent.append((url, method, dict(headers)))
        return answer[0], {"content-type": "application/json"}, answer[1]
    out = io.StringIO()
    with redirect_stdout(out):
        try:
            rc = awst.main(["--address", ADDRESS, "--project", "statbotics-staging", "--secret", "row-store-token"],
                           run=runner, transport=transport)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), calls, sent


class ApiWorkerSentryTest(unittest.TestCase):
    def test_the_token_is_read_from_google_s_secret_store_into_the_process_and_sent_in_a_header(self):
        rc, out, calls, sent = run()
        self.assertEqual(rc, 0, out)
        [call] = calls
        self.assertEqual(call["args"], ["gcloud", "--project", "statbotics-staging", "secrets", "versions", "access",
                                        "latest", "--secret=row-store-token"])
        [(url, method, headers)] = sent
        self.assertEqual((url, method), (f"{ADDRESS}/_row-store/main/sentry-test", "POST"))
        self.assertEqual(headers["Authorization"], f"Bearer {PLANTED}")
        self.assertEqual(out, "api-worker-sentry-test: the API Worker answered 200 {\"sent\":true}\n")

    def test_the_token_is_never_on_a_command_line_or_in_output(self):
        for answer in ((200, b'{"sent":true}'), (401, b'{"detail":"Not authenticated"}')):
            rc, out, calls, _ = run(answer)
            self.assertNotIn(PLANTED, out)
            self.assertFalse([c for c in calls if PLANTED in json.dumps(c)])

    def test_a_refusal_fails_naming_the_status(self):
        rc, out, _, _ = run((401, b'{"detail":"Not authenticated"}'))
        self.assertEqual(rc, 1)
        self.assertIn("401", out)
        self.assertIn("Not authenticated", out)
        rc, out, _, _ = run((200, b'{"sent":false}'))
        self.assertEqual(rc, 1)

    def test_a_secret_that_cannot_be_read_stops_it_before_any_request(self):
        rc, out, _, sent = run(gcloud_code=1)
        self.assertEqual(rc, 1)
        self.assertIn("row-store-token", out)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
