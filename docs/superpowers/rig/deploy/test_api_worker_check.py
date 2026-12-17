"""Tests of api_worker_check.py, the API Worker's check inside `make ship` (interfaces 11).

Cloudflare's Worker scripts list is answered from its recording (testdata/r2/workers-scripts.json,
seen Mon 12-14); the test address by a scripted transport. The clock and the wait are the test's.
"""
import io
import json
import unittest
from contextlib import redirect_stdout

import api_worker_check as check
import test_fakes as fakes

COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER = "fedcba9876543210fedcba9876543210fedcba98"
ADDRESS = "https://api-test-statbotics.popcornpenguins.com"
SCRIPTS = "https://cf.test/client/v4/accounts/ACCOUNT_ID/workers/scripts"
ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-cf-token", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "ACCOUNT_ID"}


def scripts_body(route_script="statbotics-proxy"):
    _, _, _, data = fakes.recorded("workers-scripts.json")
    body = json.loads(data)
    for s in body["result"]:
        for r in s.get("routes") or []:
            if r["pattern"] == "api-statbotics.popcornpenguins.com/*":
                r["script"] = route_script
    return json.dumps(body).encode()


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.waits = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.waits.append(s)
        self.t += s


PRIMARY = "https://api-statbotics.popcornpenguins.com"
LEGACY = "https://api-statbotics.iterativerefinement.com"


class Transport:
    """Answers the scripts list, and the test address from `v3` (a list of answers, the last
    repeating); an answer is (status, release header) or an exception to raise. The two API
    addresses answer from `api` (one list per address, the server's answer with no release
    header unless given)."""

    def __init__(self, clock, v3, scripts=None, api=None):
        self.clock, self.v3, self.scripts = clock, list(v3), scripts or scripts_body()
        self.api = {PRIMARY: [(200, None)], LEGACY: [(200, None)], **(api or {})}
        self.seen = []

    def __call__(self, url, method, timeout_s, headers):
        self.seen.append((method, url, dict(headers)))
        self.clock.t += 0.1
        if url == SCRIPTS:
            return 200, {"content-type": "application/json"}, self.scripts
        base = url[: -len("/v3/")]
        assert url.endswith("/v3/") and base in (ADDRESS, PRIMARY, LEGACY), url
        answers = self.v3 if base == ADDRESS else self.api[base]
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        status, release = answer
        headers = {"content-type": "application/json"}
        if release:
            headers["x-statbotics-release"] = release
        return status, headers, b'{"name":"V3 Router"}'


def run(transport, clock, *extra, environ=ENV, served_by="statbotics-proxy"):
    out = io.StringIO()
    argv = ["--address", ADDRESS, "--commit", COMMIT, "--served-by", served_by,
            "--api-host", "api-statbotics.popcornpenguins.com", "--legacy-host", "api-statbotics.iterativerefinement.com",
            "--api", "https://cf.test/client/v4", "--release-wait", "30", "--poll", "5", *extra]
    with redirect_stdout(out):
        try:
            rc = check.main(argv, transport=transport, environ=environ, clock=clock, sleep=clock.sleep)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue()


class ApiWorkerCheck(unittest.TestCase):
    def test_the_check_passes_when_the_test_address_answers_v3_with_the_release_s_header_within_its_bound(self):
        clock = Clock()
        t = Transport(clock, [(200, OTHER), (200, OTHER), (200, COMMIT)])
        rc, out = run(t, clock)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{ADDRESS}/v3/ serves release {COMMIT[:12]}", out)
        self.assertIn("api-statbotics.popcornpenguins.com/* names statbotics-proxy", out)
        self.assertEqual(out.splitlines()[-1], "api-worker-check: ok")
        self.assertEqual(clock.waits, [5, 5])
        # The token goes to Cloudflare only, in its header, and is never printed.
        [cf] = [h for m, u, h in t.seen if u == SCRIPTS]
        self.assertEqual(cf["Authorization"], "Bearer planted-cf-token")
        self.assertFalse([h for m, u, h in t.seen if u != SCRIPTS and "Authorization" in h])
        self.assertNotIn("planted-cf-token", out)

    def test_it_fails_when_the_release_is_not_served_within_the_bound(self):
        clock = Clock()
        rc, out = run(Transport(clock, [(200, OTHER)]), clock)
        self.assertEqual(rc, 1)
        self.assertIn(f"{ADDRESS}/v3/ did not serve release {COMMIT[:12]} within 30 s", out)
        self.assertIn(f"last answer: 200, release {OTHER[:12]}", out)
        self.assertLessEqual(sum(clock.waits), 30)

    def test_it_fails_when_an_api_address_s_route_names_another_worker_than_api_addresses_served_by(self):
        clock = Clock()
        t = Transport(clock, [(200, COMMIT)], scripts=scripts_body("statbotics-api-worker"))
        rc, out = run(t, clock)
        self.assertEqual(rc, 1)
        self.assertIn("api-statbotics.popcornpenguins.com/* names statbotics-api-worker, not statbotics-proxy", out)
        # The test address was still checked, so the report names every problem at once.
        self.assertIn(f"serves release {COMMIT[:12]}", out)

    def test_an_api_address_with_no_route_fails(self):
        clock = Clock()
        body = json.loads(scripts_body())
        for s in body["result"]:
            s["routes"] = [r for r in s.get("routes") or [] if r["pattern"] != "api-statbotics.popcornpenguins.com/*"]
        rc, out = run(Transport(clock, [(200, COMMIT)], scripts=json.dumps(body).encode()), clock)
        self.assertEqual(rc, 1)
        self.assertIn("api-statbotics.popcornpenguins.com/*: no Worker route", out)

    def test_with_the_api_worker_the_primary_route_names_it_and_each_api_address_serves_the_release_within_the_bound(self):
        clock = Clock()
        t = Transport(clock, [(200, COMMIT)], scripts=scripts_body("statbotics-api-worker"),
                      api={PRIMARY: [(200, OTHER), (200, COMMIT)], LEGACY: [(503, None), (200, None), (200, COMMIT)]})
        rc, out = run(t, clock, served_by="statbotics-api-worker")
        self.assertEqual(rc, 0, out)
        self.assertIn("api-statbotics.popcornpenguins.com/* names statbotics-api-worker", out)
        for base in (ADDRESS, PRIMARY, LEGACY):
            self.assertIn(f"{base}/v3/ serves release {COMMIT[:12]}", out)
        self.assertLessEqual(sum(clock.waits), 3 * 30 + 30)
        # The legacy address is judged by its answer: no route of the other account is read.
        self.assertEqual([u for _, u, _ in t.seen if "cf.test" in u], [SCRIPTS])

    def test_with_the_api_worker_an_api_address_not_serving_the_release_fails_naming_it(self):
        for base in (PRIMARY, LEGACY):
            clock = Clock()
            api = {PRIMARY: [(200, COMMIT)], LEGACY: [(200, COMMIT)]}
            api[base] = [(200, None)]
            t = Transport(clock, [(200, COMMIT)], scripts=scripts_body("statbotics-api-worker"), api=api)
            rc, out = run(t, clock, served_by="statbotics-api-worker")
            self.assertEqual(rc, 1, base)
            self.assertIn(f"{base}/v3/ did not serve release {COMMIT[:12]} within 30 s", out)
            self.assertIn("last answer: 200, release (no header)", out)

    def test_with_the_proxy_the_api_addresses_v3_carries_no_release_header(self):
        clock = Clock()
        rc, out = run(Transport(clock, [(200, COMMIT)]), clock)
        self.assertEqual(rc, 0, out)
        for base in (PRIMARY, LEGACY):
            self.assertIn(f"{base}/v3/ is answered by the server (no x-statbotics-release)", out)
        for base in (PRIMARY, LEGACY):
            clock = Clock()
            t = Transport(clock, [(200, COMMIT)], api={base: [(200, COMMIT)]})
            rc, out = run(t, clock)
            self.assertEqual(rc, 1, base)
            self.assertIn(f"{base}/v3/ carries x-statbotics-release {COMMIT[:12]}: the API Worker answers it, "
                          "not the server", out)
            # One read decides it: there is nothing to wait for.
            self.assertEqual(len([u for _, u, _ in t.seen if u == f"{base}/v3/"]), 1)

    def test_a_slow_or_refused_read_is_tried_again_within_the_bound(self):
        clock = Clock()
        t = Transport(clock, [TimeoutError("timed out"), (503, None), (502, None), (200, COMMIT)])
        rc, out = run(t, clock)
        self.assertEqual(rc, 0, out)
        self.assertLessEqual(sum(clock.waits), 30)
        self.assertEqual(len([1 for m, u, h in t.seen if u.startswith(ADDRESS)]), 4)

    def test_a_missing_environment_variable_fails_naming_it(self):
        clock = Clock()
        for name in ENV:
            env = {k: v for k, v in ENV.items() if k != name}
            rc, out = run(Transport(clock, [(200, COMMIT)]), clock, environ=env)
            self.assertEqual(rc, 1)
            self.assertIn(name, out)

    def test_a_refused_scripts_list_fails_naming_cloudflare_s_answer(self):
        clock = Clock()
        t = Transport(clock, [(200, COMMIT)])
        refused = json.dumps({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]})

        def transport(url, method, timeout_s, headers):
            if url == SCRIPTS:
                return 403, {}, refused.encode()
            return t(url, method, timeout_s, headers)
        rc, out = run(transport, clock)
        self.assertEqual(rc, 1)
        self.assertIn("403", out)
        self.assertIn("Authentication error", out)


if __name__ == "__main__":
    unittest.main()
