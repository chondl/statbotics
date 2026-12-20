"""Tests of legacy_forward_check.py, the legacy API address's forward checked (interfaces 16.2,
16.4), with an opener stand-in for the three addresses, a stand-in for Google's secret store
(`gcloud`, its call recorded) and one for the API Worker's `client-limits` lines in Sentry.
The clock and the waits are the test's.

The stand-in answers as the deployed parts would: the legacy address forwards a request
carrying the forward-test headers with the right token to the address it names (as
proxy/legacy.js does, whose own tests are api-worker/test/q1/proxy.test.ts), and with the
routing switch at the API Worker forwards every request to the primary address. BELIEVED
(calibrated by the first `make legacy-forward-check` after the preparatory ship): a Worker's
request to a host of another account's zone runs that zone's Worker; a client-limits line's
`client` is the same for the check's direct and forwarded requests when the API Worker takes
the client from the forwarded request's headers.
"""
import io
import json
import unittest
from contextlib import redirect_stdout

import legacy_forward_check as check

LEGACY = "https://api-statbotics.iterativerefinement.com"
PRIMARY = "https://api-statbotics.popcornpenguins.com"
TEST = "https://api-test-statbotics.popcornpenguins.com"
TOKEN = "planted-copy-token-0123456789"
UA = "statbotics-legacy-forward-check/1"


class Gcloud:
    def __init__(self, out=TOKEN, code=0):
        self.out, self.code, self.calls = out, code, []

    def __call__(self, args, capture_output, text):
        self.calls.append(args)

        class P:
            returncode, stdout, stderr = self.code, self.out, "" if self.code == 0 else "PERMISSION_DENIED"
        return P()


def answer_of(host, method, path, headers):
    """What the API Worker (or the server, for the primary address under the proxy) answers."""
    common = {"content-type": "application/json", "date": "Thu, 17 Dec 2026 18:00:00 GMT", "cf-ray": f"{host}-1"}
    if method == "OPTIONS":
        return 200, {"access-control-allow-origin": headers.get("Origin", ""), "access-control-allow-methods": "*",
                     "content-length": "2", **common}, b"OK"
    if path == "/v3/":
        return 200, {"x-cloud-trace-context": host, **common}, b'{"name":"V3 Router"}'
    if path.startswith("/v3/team/254"):
        body = b'{"team":254}'
    elif path.startswith("/v3/matches"):
        body = json.dumps([{"key": f"2026m_{i}"} for i in range(1000)]).encode()
    elif path.startswith("/v3/team/"):
        return 404, common, b'{"detail":"Team not found"}'
    else:
        return 422, common, b'{"detail":[{"loc":["query","limit"]}]}'
    extra = {"x-row-store-rows-read": "3"} if host == "test-direct" else {}
    return 200, {**common, "content-length": str(len(body)), **extra}, b"" if method == "HEAD" else body


RELEASE = "a" * 40
OLD_RELEASE = "b" * 40


def worker_answer(answer, release, server_timing):
    """An answer as the API Worker gives it, through Cloudflare: the release's header and
    Cloudflare's per-request `server-timing` (seen at the preparatory ship of Thu 2026-12-17
    on every answer read over HTTP/1.1, its durations different at each request)."""
    status, h, body = answer
    return status, {**h, "x-statbotics-release": release, "server-timing": server_timing}, body


class Addresses:
    """The three addresses. `served_by` is the deployed legacy proxy's switch; `break_forward`
    makes the forwarded answers differ (a header the API Worker should not add)."""

    def __init__(self, served_by, break_forward=False, stale_direct=0):
        self.served_by, self.break_forward, self.seen = served_by, break_forward, []
        # The first `stale_direct` answers of the test address asked directly come from the
        # API Worker's previous version, still answering at that location after the upload
        # (Cloudflare's version skew): the previous release's header and its headers
        # (`access-control-allow-origin: *` on every answer, the cache's `age`), as the
        # preparatory ship of Thu 2026-12-17 met them.
        self.stale_direct = stale_direct
        self.timings = 0

    def worker(self, answer, stale=False):
        self.timings += 1
        timing = f"cfEdge;dur={self.timings},cfOrigin;dur=0,cfWorker;dur={self.timings * 7}"
        if stale:
            status, h, body = worker_answer(answer, OLD_RELEASE, timing)
            return status, {**h, "access-control-allow-origin": "*", "age": "14207"}, body
        return worker_answer(answer, RELEASE, timing)

    def __call__(self, url, method, timeout_s, headers):
        self.seen.append((method, url, dict(headers)))
        for base, host in ((LEGACY, "legacy"), (PRIMARY, "primary"), (TEST, "test")):
            if url.startswith(base):
                path = url[len(base):]
                break
        if host == "legacy":
            target = None
            if headers.get("x-statbotics-forward-test") == TOKEN:
                target = {"primary": "primary", "test": "test-forwarded"}.get(headers.get("x-statbotics-forward-target"))
            elif self.served_by == "statbotics-api-worker":
                target = "primary-forwarded"
            if target is None:
                return 200, {"content-type": "application/json", "x-origin": "server"}, b'{"from":"server"}'
            status, h, body = answer_of(target, method, path, headers)
            if self.break_forward:
                h = {**h, "x-extra": "1"}
            if target in ("test-forwarded", "primary-forwarded"):
                return self.worker((status, h, body))
            return status, h, body
        if host == "test":
            stale = self.stale_direct > 0
            self.stale_direct -= 1 if stale else 0
            return self.worker(answer_of("test-direct", method, path, headers), stale)
        if host == "primary" and self.served_by == "statbotics-api-worker":
            return self.worker(answer_of(host, method, path, headers))
        return answer_of(host, method, path, headers)


class Lines:
    """The API Worker's client-limits lines in Sentry: none until `after` reads, then `rows`."""

    def __init__(self, rows, after=1):
        self.rows, self.after, self.reads = rows, after, 0

    def __call__(self, since):
        self.reads += 1
        return self.rows if self.reads > self.after else []


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0
        self.waits = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.waits.append(s)
        self.t += s


ONE_CLIENT = [{"timestamp": "2027-01-15T08:05:00+00:00", "client": "a1b2c3d4e5f60718", "user_agent": UA},
              {"timestamp": "2027-01-15T08:10:00+00:00", "client": "a1b2c3d4e5f60718", "user_agent": UA}]


def run(served_by, addresses=None, gcloud=None, lines=None, environ=None):
    clock = Clock()
    out = io.StringIO()
    addresses = addresses or Addresses(served_by)
    gcloud = gcloud or Gcloud()
    lines = lines or Lines(ONE_CLIENT)
    argv = ["--served-by", served_by, "--legacy", LEGACY, "--primary", PRIMARY, "--test", TEST,
            "--project", "statbotics-staging", "--secret", "copy-token", "--release", RELEASE]
    with redirect_stdout(out):
        try:
            rc = check.main(argv, transport=addresses, run=gcloud, lines=lines, clock=clock, sleep=clock.sleep,
                            environ={"SENTRY_AUTH_TOKEN": "planted-sentry"} if environ is None else environ)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue(), addresses, gcloud, clock


class LegacyForwardCheck(unittest.TestCase):
    def test_with_the_switch_at_the_proxy_it_sends_test_forwarded_requests_and_compares_each_with_the_address_named(self):
        rc, out, a, gcloud, _ = run("statbotics-proxy")
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[-1], "legacy-forward-check: ok")
        legacy = [(m, u[len(LEGACY):], h.get("x-statbotics-forward-target")) for m, u, h in a.seen if u.startswith(LEGACY)]
        self.assertEqual(legacy, [
            ("GET", "/v3/", "primary"), ("GET", "/v3/team/254", "test"),
            ("GET", "/v3/matches?year=2026&limit=1000", "test"), ("GET", "/v3/team/99999", "test"),
            ("GET", "/v3/teams?limit=abc", "test"), ("HEAD", "/v3/team/254", "test"), ("OPTIONS", "/v3/team/254", "test")])
        # Each is compared with the address it names, asked directly.
        direct = [(m, u) for m, u, h in a.seen if not u.startswith(LEGACY)]
        self.assertEqual(direct[0], ("GET", f"{PRIMARY}/v3/"))
        self.assertTrue(all(u.startswith(TEST) for _, u in direct[1:]), direct)
        self.assertEqual(len(direct), 7)
        # Every request carries the check's user agent; the preflight its Origin.
        self.assertTrue(all(h["User-Agent"] == UA for _, _, h in a.seen))
        [preflight] = [h for m, u, h in a.seen if m == "OPTIONS" and u.startswith(LEGACY)]
        self.assertEqual(preflight["Origin"], "https://example.org")
        self.assertEqual(preflight["Access-Control-Request-Method"], "GET")
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("legacy-forward-check: ") and " equal" in l]), 7)

    def test_the_copy_token_is_read_from_google_s_secret_store_and_sent_in_a_header_only(self):
        rc, out, a, gcloud, _ = run("statbotics-proxy")
        self.assertEqual(rc, 0, out)
        self.assertEqual(gcloud.calls, [["gcloud", "--project", "statbotics-staging", "secrets", "versions", "access",
                                         "latest", "--secret=copy-token"]])
        self.assertNotIn(TOKEN, out)
        for _, url, headers in a.seen:
            self.assertNotIn(TOKEN, url)
            if url.startswith(LEGACY):
                self.assertEqual(headers["x-statbotics-forward-test"], TOKEN)
            else:
                self.assertNotIn(TOKEN, json.dumps(headers))
        # A token that cannot be read fails before any request.
        rc, out, a, _, _ = run("statbotics-proxy", gcloud=Gcloud("", 1))
        self.assertEqual(rc, 1)
        self.assertIn("copy-token could not be read", out)
        self.assertEqual(a.seen, [])

    def test_with_the_switch_at_the_api_worker_it_sends_the_same_set_as_plain_requests_and_compares_with_the_primary(self):
        rc, out, a, gcloud, _ = run("statbotics-api-worker")
        self.assertEqual(rc, 0, out)
        legacy = [(m, u[len(LEGACY):]) for m, u, h in a.seen if u.startswith(LEGACY)]
        self.assertEqual(legacy, [("GET", "/v3/team/254"), ("GET", "/v3/matches?year=2026&limit=1000"),
                                  ("GET", "/v3/team/99999"), ("GET", "/v3/teams?limit=abc"), ("HEAD", "/v3/team/254"),
                                  ("OPTIONS", "/v3/team/254")])
        self.assertFalse([h for _, _, h in a.seen if any(k.startswith("x-statbotics-") for k in h)])
        self.assertTrue(all(u.startswith((LEGACY, PRIMARY)) for _, u, _ in a.seen))
        self.assertEqual(gcloud.calls, [])

    def test_a_difference_outside_the_allowed_headers_fails_naming_the_request_after_asking_again_once(self):
        for served in ("statbotics-proxy", "statbotics-api-worker"):
            rc, out, a, _, _ = run(served, addresses=Addresses(served, break_forward=True))
            self.assertEqual(rc, 1, served)
            self.assertIn("GET /v3/team/254", out)
            self.assertIn("x-extra", out)
            self.assertEqual(out.splitlines()[-1], "legacy-forward-check: failed")
            # Each differing request was asked of both sides twice.
            asked = [u for m, u, _ in a.seen if m == "GET" and u == f"{LEGACY}/v3/team/254"]
            self.assertEqual(len(asked), 2)

    def test_cloudflare_s_server_timing_header_differing_at_each_request_is_no_difference(self):
        # Every API Worker answer above carries a server-timing different from the last.
        for served in ("statbotics-proxy", "statbotics-api-worker"):
            rc, out, a, _, _ = run(served)
            self.assertEqual(rc, 0, out)
            self.assertNotIn("server-timing", out)
        self.assertIn("server-timing", check.ALLOWED)

    def test_an_answer_of_the_previous_release_is_asked_again_until_this_release_answers(self):
        # The preparatory ship of Thu 2026-12-17: the check ran seconds after the API Worker's
        # upload, and the test address asked directly was answered by the previous version
        # (its `access-control-allow-origin: *` and the cache's `age`) while the forwarded
        # request met the new one. Only this release's answers are compared.
        rc, out, a, _, clock = run("statbotics-proxy", addresses=Addresses("statbotics-proxy", stale_direct=3))
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[-1], "legacy-forward-check: ok")
        self.assertIn(f"answered by release {'b' * 12}, not {'a' * 12}", out)
        self.assertNotIn("access-control-allow-origin", out)
        self.assertEqual(clock.waits[:3], [check.RELEASE_POLL_S] * 3)

    def test_the_previous_release_answering_past_the_bound_fails_naming_it(self):
        rc, out, a, _, clock = run("statbotics-proxy", addresses=Addresses("statbotics-proxy", stale_direct=10_000))
        self.assertEqual(rc, 1)
        self.assertIn(f"still answered by release {'b' * 12} after {check.RELEASE_WAIT_S} s", out)
        self.assertEqual(out.splitlines()[-1], "legacy-forward-check: failed")
        release_waits = [w for w in clock.waits if w == check.RELEASE_POLL_S]
        self.assertLessEqual(sum(release_waits), check.RELEASE_WAIT_S)

    def test_the_forward_not_reaching_the_named_address_fails(self):
        # A legacy proxy without the test forward answers from the server: not the test address's answer.
        class NoForward(Addresses):
            def __call__(self, url, method, timeout_s, headers):
                if url.startswith(LEGACY):
                    self.seen.append((method, url, dict(headers)))
                    return 200, {"content-type": "application/json"}, b'{"from":"server"}'
                return super().__call__(url, method, timeout_s, headers)
        rc, out, _, _, _ = run("statbotics-proxy", addresses=NoForward("statbotics-proxy"))
        self.assertEqual(rc, 1)
        self.assertIn("legacy-forward-check: failed", out)

    def test_it_reads_back_its_own_client_limits_line_and_fails_when_the_client_is_the_proxy_s(self):
        rc, out, _, _, clock = run("statbotics-proxy", lines=Lines(ONE_CLIENT, after=3))
        self.assertEqual(rc, 0, out)
        self.assertIn("legacy-forward-check: the API Worker counted one client for the check's user agent", out)
        # It read until the line arrived and a settling read after it, then stopped.
        self.assertLessEqual(sum(clock.waits), check.LINES_WAIT_S)
        two = ONE_CLIENT + [{"timestamp": "2027-01-15T08:05:00+00:00", "client": "ffff0000ffff0000", "user_agent": UA}]
        rc, out, _, _, _ = run("statbotics-proxy", lines=Lines(two))
        self.assertEqual(rc, 1)
        self.assertIn("2 clients", out)
        self.assertIn("the proxy's", out)

    def test_its_wait_is_one_limits_interval_sentry_s_minute_and_half_a_minute(self):
        # The phase 3 review's finding 3: the API Worker writes a client's client-limits line
        # at the end of the five-minute interval its requests fell in (limits/index.ts
        # INTERVAL_MS, intervals on the clock's five minutes), so at most 300 s after the
        # check's first request; Sentry makes a line readable about a minute after it is
        # accepted (DEPLOY.md §7); 30 s for a late read. It was 600 s.
        self.assertEqual(check.LINES_WAIT_S, 300 + 60 + 30)
        self.assertEqual(check.LINES_SETTLE_S, 30)

    def test_no_line_read_back_within_the_bound_fails(self):
        rc, out, _, _, clock = run("statbotics-api-worker", lines=Lines(ONE_CLIENT, after=10_000))
        self.assertEqual(rc, 1)
        self.assertIn("no client-limits line", out)
        self.assertLessEqual(sum(clock.waits), check.LINES_WAIT_S)
        self.assertGreaterEqual(sum(clock.waits), check.LINES_WAIT_S - check.LINES_POLL_S)

    def test_a_missing_sentry_token_or_a_routing_switch_other_than_the_two_fails_before_any_request(self):
        rc, out, a, gcloud, _ = run("statbotics-proxy", environ={})
        self.assertEqual(rc, 1)
        self.assertIn("SENTRY_AUTH_TOKEN", out)
        self.assertEqual((a.seen, gcloud.calls), ([], []))
        rc, out, a, gcloud, _ = run("statbotics-site")
        self.assertEqual(rc, 1)
        self.assertIn("statbotics-site", out)
        self.assertEqual((a.seen, gcloud.calls), ([], []))


if __name__ == "__main__":
    unittest.main()
