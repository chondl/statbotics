"""Tests of route_flip_check.py, a route's Worker changed under requests (interfaces 16.9,
16.12), with a stand-in for Cloudflare's interface and the route-test address whose answers
follow the route's Worker, and a clock the test moves.

BELIEVED (from Cloudflare's documentation; `make route-flip-check` after the preparatory
ship calibrates it): a route takes its new Worker by one write; the proxy answers a host its
map does not name `404 Not found`; the API Worker answers every request with
`x-statbotics-release`.
"""
import io
import json
import threading
import unittest
from contextlib import redirect_stdout

import route_flip_check as check

API = "https://cf.test/client/v4"
HOST = "api-route-test-statbotics.popcornpenguins.com"
ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-pp-token"}


class Cloudflare:
    """The zone, its routes and the route-test address. `gap` answers 522 to that many requests
    after each write (a moment with no Worker); `refuse_put` refuses the second write."""

    def __init__(self, script="statbotics-proxy", gap=0, refuse_put=None, routes=None):
        self.script, self.gap, self.left = script, gap, 0
        self.refuse_put = refuse_put
        self.routes = routes if routes is not None else [{"id": "r-rt", "pattern": f"{HOST}/*"}]
        self.writes, self.asked, self.lock = [], [], threading.Lock()

    def __call__(self, url, method, timeout_s, headers, body=None):
        with self.lock:
            if url.startswith(f"https://{HOST}/"):
                self.asked.append((url, headers.get("User-Agent")))
                if self.left:
                    self.left -= 1
                    return 522, {"server": "cloudflare", "content-type": "text/html"}, b"<html>522</html>"
                if self.script == "statbotics-proxy":
                    return 404, {"content-type": "text/plain;charset=UTF-8"}, b"Not found"
                return 200, {"content-type": "application/json", "x-statbotics-release": "0" * 40}, b'{"name":"V3 Router"}'
            assert headers["Authorization"] == "Bearer planted-pp-token"
            if method == "GET" and url == f"{API}/zones?name=popcornpenguins.com":
                return 200, {}, json.dumps({"success": True, "result": [{"id": "zone-pp"}]}).encode()
            if method == "GET" and url == f"{API}/zones/zone-pp/workers/routes":
                routes = [dict(r, script=self.script) for r in self.routes]
                return 200, {}, json.dumps({"success": True, "result": routes}).encode()
            if method == "PUT" and url == f"{API}/zones/zone-pp/workers/routes/r-rt":
                body = json.loads(body)
                self.writes.append(body)
                if self.refuse_put is not None and len(self.writes) == self.refuse_put:
                    return 403, {}, json.dumps({"success": False, "errors": [{"message": "Authentication error"}]}).encode()
                self.script = body["script"]
                self.left = self.gap
                return 200, {}, json.dumps({"success": True, "result": body}).encode()
            raise AssertionError(f"unexpected {method} {url}")


class Clock:
    def __init__(self):
        self.t = 0.0
        self.waits = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.waits.append(s)
        self.t += s


def run(cf, environ=ENV, *extra):
    clock = Clock()
    out = io.StringIO()
    argv = ["--zone", "popcornpenguins.com", "--host", HOST, "--api", API, "--lead-s", "2", "--hold-s", "3", *extra]
    with redirect_stdout(out):
        try:
            rc = check.main(argv, transport=cf, environ=environ, clock=clock, sleep=clock.sleep)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), clock


class RouteFlipCheck(unittest.TestCase):
    def test_it_sends_10_requests_a_second_writes_the_route_to_the_api_worker_and_back_and_passes(self):
        cf = Cloudflare()
        rc, out, clock = run(cf)
        self.assertEqual(rc, 0, out)
        self.assertEqual(cf.writes, [{"pattern": f"{HOST}/*", "script": "statbotics-api-worker"},
                                     {"pattern": f"{HOST}/*", "script": "statbotics-proxy"}])
        # 10 a second over the lead, the hold after the first write and the hold after the second.
        self.assertEqual(len(cf.asked), 10 * (2 + 3 + 3))
        self.assertEqual({w for w in clock.waits}, {0.1})
        self.assertTrue(all(ua == check.USER_AGENT for _, ua in cf.asked))
        # The phase 3 review's finding 12: the API Worker counts these as the synthetic
        # test's (request_class.ts SYNTHETIC_AGENT_PREFIX), out of the cutover report's
        # latency blocks, not as a client of the primary API address.
        self.assertTrue(check.USER_AGENT.startswith("statbotics-synthetic-test/"))
        self.assertEqual(cf.script, "statbotics-proxy")
        self.assertRegex(out, r"route-flip-check: 80 requests, \d+ answered by statbotics-proxy, [1-9]\d* by "
                              r"statbotics-api-worker, 0 not a Worker's")
        self.assertEqual(out.splitlines()[-1], "route-flip-check: ok")

    def test_any_answer_that_is_not_a_worker_s_fails(self):
        cf = Cloudflare(gap=2)
        rc, out, _ = run(cf)
        self.assertEqual(rc, 1)
        self.assertIn("522", out)
        self.assertIn("not a Worker's", out)
        self.assertEqual(out.splitlines()[-1], "route-flip-check: failed")
        self.assertEqual(cf.script, "statbotics-proxy")

    def test_no_answer_fails(self):
        cf = Cloudflare()
        calls = {"n": 0}

        def transport(url, method, timeout_s, headers, body=None):
            if url.startswith(f"https://{HOST}/"):
                with cf.lock:
                    calls["n"] += 1
                    n = calls["n"]
                if n == 30:
                    raise TimeoutError("timed out")
            return cf(url, method, timeout_s, headers, body)
        clock = Clock()
        out = io.StringIO()
        with redirect_stdout(out):
            rc = check.main(["--zone", "popcornpenguins.com", "--host", HOST, "--api", API, "--lead-s", "2",
                             "--hold-s", "3"], transport=transport, environ=ENV, clock=clock, sleep=clock.sleep)
        self.assertEqual(rc, 1)
        self.assertIn("no answer", out.getvalue())

    def test_a_route_that_does_not_name_the_proxy_or_is_absent_writes_nothing(self):
        cf = Cloudflare(script="statbotics-api-worker")
        rc, out, _ = run(cf)
        self.assertEqual(rc, 1)
        self.assertIn(f"{HOST}/* names statbotics-api-worker, not statbotics-proxy", out)
        self.assertEqual((cf.writes, cf.asked), ([], []))
        cf = Cloudflare(routes=[])
        rc, out, _ = run(cf)
        self.assertEqual(rc, 1)
        self.assertIn("deploy.sh route-test-address", out)
        self.assertEqual(cf.writes, [])

    def test_the_route_is_left_naming_the_proxy_when_a_write_fails(self):
        cf = Cloudflare(refuse_put=2)
        rc, out, _ = run(cf)
        self.assertEqual(rc, 1)
        self.assertIn("Cloudflare answered 403", out)
        # The refused write back is written again once, so the route names the proxy.
        self.assertEqual([w["script"] for w in cf.writes],
                         ["statbotics-api-worker", "statbotics-proxy", "statbotics-proxy"])
        self.assertEqual(cf.script, "statbotics-proxy")

    def test_a_missing_token_fails_naming_it(self):
        cf = Cloudflare()
        rc, out, _ = run(cf, {})
        self.assertEqual(rc, 1)
        self.assertIn("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", out)
        self.assertEqual(cf.asked, [])


if __name__ == "__main__":
    unittest.main()
