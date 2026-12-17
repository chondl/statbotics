"""Tests of outside_callers.py (interfaces 16.9; the plan's phase 3 line 7), with a fake
`gcloud logging read` and a stand-in for the two published address lists.

BELIEVED (from documentation; the first `make outside-callers` after the preparatory ship
calibrates it, its lines kept in the progress file): Cloud Run's request log entries
(`run.googleapis.com%2Frequests`) carry `httpRequest.requestUrl`, `remoteIp` and `userAgent`;
`gcloud logging read FILTER --format=json` prints them as a JSON list; Cloudflare publishes its
addresses at `/client/v4/ips` (`ipv4_cidrs`, `ipv6_cidrs`) and Google its own at
`gstatic.com/ipranges/goog.json` (`prefixes`, each `ipv4Prefix` or `ipv6Prefix`).
"""
import io
import json
import unittest
from contextlib import redirect_stdout

import outside_callers as oc

CF_IPS = {"success": True, "result": {"ipv4_cidrs": ["104.16.0.0/13", "172.64.0.0/13"], "ipv6_cidrs": ["2606:4700::/32"]}}
GOOG = {"prefixes": [{"ipv4Prefix": "34.0.0.0/9"}, {"ipv6Prefix": "2600:1900::/28"}]}
SERVER = "https://statbotics-api-abc123-uc.a.run.app"


def entry(path, ip, ua, host=SERVER):
    return {"httpRequest": {"requestUrl": f"{host}{path}", "remoteIp": ip, "userAgent": ua, "status": 200}}


ENTRIES = [
    entry("/v3/site/update_curr_year", "34.1.2.3", "Google-Cloud-Scheduler"),
    entry("/v3/site/update_curr_year", "34.1.2.3", "Google-Cloud-Scheduler"),
    entry("/v3/data/update_curr_year?partial=true", "34.9.9.9", "statbotics-pipeline/0123456789ab"),
    entry("/v3/data/reset_curr_year", "203.0.113.7", "statbotics-rig (make reprocess-curr-year)"),
    entry("/v3/data/failures?since=2026-12-18T17:00:00Z", "104.16.1.1", "Sentry-Uptime/1"),
    entry("/v3/data/failures", "104.16.1.1", "statbotics-rig (ship checks)"),
]


class Gcloud:
    def __init__(self, entries, code=0):
        self.entries, self.code, self.calls = entries, code, []

    def __call__(self, args, capture_output, text):
        self.calls.append(args)

        class P:
            returncode = self.code
            stdout = json.dumps(self.entries) if self.code == 0 else ""
            stderr = "" if self.code == 0 else "PERMISSION_DENIED: logging.entries.list"
        return P()


def transport(url, method, timeout_s, headers):
    assert method == "GET"
    if url == "https://api.cloudflare.com/client/v4/ips":
        return 200, {}, json.dumps(CF_IPS).encode()
    if url == "https://www.gstatic.com/ipranges/goog.json":
        return 200, {}, json.dumps(GOOG).encode()
    raise AssertionError(url)


def run(entries, code=0):
    gcloud = Gcloud(entries, code)
    out = io.StringIO()
    with redirect_stdout(out):
        try:
            rc = oc.main(["--since", "2026-12-18T17:00:00Z", "--project", "statbotics-staging", "--service",
                          "statbotics-api", "--region", "us-central1"], run=gcloud, transport=transport,
                         sleep=lambda s: None)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), gcloud


class OutsideCallers(unittest.TestCase):
    def test_it_reads_the_request_logs_read_only_and_prints_each_caller_by_network_and_user_agent(self):
        rc, out, gcloud = run(ENTRIES)
        self.assertEqual(rc, 0, out)
        [args] = gcloud.calls
        self.assertEqual(args[:5], ["gcloud", "--project", "statbotics-staging", "logging", "read"])
        query = args[5]
        for part in ('resource.type="cloud_run_revision"', 'resource.labels.service_name="statbotics-api"',
                     'resource.labels.location="us-central1"',
                     'logName="projects/statbotics-staging/logs/run.googleapis.com%2Frequests"',
                     'timestamp>="2026-12-18T17:00:00Z"', 'httpRequest.requestUrl:"/v3/data/"',
                     'httpRequest.requestUrl:"/v3/site/update_curr_year"'):
            self.assertIn(part, query)
        self.assertIn("--format=json", args)
        lines = out.splitlines()
        self.assertIn("outside-callers: google 2 Google-Cloud-Scheduler (Cloud Scheduler)", lines)
        self.assertIn("outside-callers: google 1 statbotics-pipeline/0123456789ab (the pipeline)", lines)
        self.assertIn("outside-callers: other 1 statbotics-rig (make reprocess-curr-year) (the rig)", lines)
        # The failure check is left out: the uptime monitor and the rig read it through the proxies.
        self.assertFalse([l for l in lines if "Sentry-Uptime" in l])
        self.assertEqual(lines[-1], "outside-callers: 4 requests for the pipeline's paths since 2026-12-18T17:00:00Z"
                                    " (2 of the failure check left out); 0 from Cloudflare's addresses")

    def test_a_request_from_cloudflare_s_addresses_is_named_an_outside_caller_whatever_its_user_agent(self):
        found = ENTRIES + [entry("/v3/site/update_curr_year", "172.64.5.5", "statbotics-pipeline/0123456789ab"),
                           entry("/v3/data/reset_all_years", "2606:4700:10::1", "curl/8.4.0")]
        rc, out, _ = run(found)
        self.assertEqual(rc, 1)
        self.assertIn("outside-callers: cloudflare 1 statbotics-pipeline/0123456789ab (the pipeline) OUTSIDE CALLER", out)
        self.assertIn("outside-callers: cloudflare 1 curl/8.4.0 OUTSIDE CALLER", out)
        self.assertTrue(out.splitlines()[-1].endswith("; 2 from Cloudflare's addresses"))

    def test_a_log_read_that_fails_fails_naming_it(self):
        rc, out, _ = run([], code=1)
        self.assertEqual(rc, 1)
        self.assertIn("PERMISSION_DENIED", out)


if __name__ == "__main__":
    unittest.main()
