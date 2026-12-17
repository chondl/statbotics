"""Tests of edge_copy_check.py, `make edge-copy-check` (interfaces 11, 12).

An opener stand-in (test_fakes.opener) over a model of the site bucket, Cloudflare's edge in
front of the data address, and the zone's purge. The model is BELIEVED, not yet seen: the edge
keeps a copy for `s-maxage` and says `cf-cache-status: HIT` when it answers from it; a purge
of the file's address drops the copy after `purge_lag` more reads; a token without the purge
permission is answered 403 with Cloudflare's code 10000. The edge check itself, in production,
is the calibration run.
"""
import io
import json
import unittest
import urllib.parse
from contextlib import redirect_stdout

import edge_copy_check as ecc
import test_fakes as fakes

KEY = "test/edge-copy-check.bin"
DATA = "https://data-statbotics.popcornpenguins.com"
ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-cf-token", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "ACCOUNT_ID"}


def _json(status, body):
    return status, {"content-type": "application/json"}, json.dumps(body).encode()


class EdgeModel:
    def __init__(self, cacheable=True, holds=True, purge_status=200, purge_lag=2):
        self.objects = {}        # key -> (bytes, headers given)
        self.edge = None         # the edge's copy of the test file: bytes
        self.cacheable, self.holds = cacheable, holds
        self.purge_status, self.purge_lag = purge_status, purge_lag
        self.purged_at = None
        self.calls = []          # (method, path, headers, body)

    def handle(self, method, path, query, body, headers):
        self.calls.append((method, path, headers, body))
        if path == "/client/v4/zones":
            return _json(200, {"success": True, "errors": [], "result": [{"id": "zone-pp", "name": query["name"]}]})
        if path == "/client/v4/zones/zone-pp/purge_cache":
            if self.purge_status != 200:
                return _json(self.purge_status, {"success": False, "result": None,
                                                 "errors": [{"code": 10000, "message": "Authentication error"}]})
            self.purged_at = len(self.calls)
            return _json(200, {"success": True, "errors": [], "result": {"id": "zone-pp"}})
        prefix = "/client/v4/accounts/ACCOUNT_ID/r2/buckets/statbotics-site/objects/"
        if path.startswith(prefix):
            key = urllib.parse.unquote(path[len(prefix):])
            if method == "PUT":
                self.objects[key] = (body, headers)
                if not self.holds:
                    self.edge = None
                return _json(200, {"success": True, "errors": [], "result": {"key": key}})
            if method == "DELETE":
                self.objects.pop(key, None)
                return _json(200, {"success": True, "errors": [], "result": {"key": key}})
        if path == "/" + KEY and method == "GET":
            if self.purged_at is not None and len(self.calls) - self.purged_at > self.purge_lag:
                self.edge, self.purged_at = None, None
            if self.edge is not None:
                return 200, {"cf-cache-status": "HIT", "cache-control": ecc.CACHE}, self.edge
            if KEY not in self.objects:
                return _json(404, {"detail": "absent"})
            data, given = self.objects[KEY]
            if self.cacheable:
                self.edge = data
            return 200, {"cf-cache-status": "MISS", "cache-control": given.get("cache-control", "")}, data
        return _json(404, {"success": False, "errors": [{"code": 7003, "message": "Could not route"}]})


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def run(model, environ=ENV):
    clock = Clock()
    out = io.StringIO()
    argv = ["--data-url", DATA, "--bucket", "statbotics-site", "--zone", "popcornpenguins.com",
            "--api", "https://cf.test/client/v4", "--hold-wait", "10", "--purge-wait", "20", "--poll", "1"]
    with redirect_stdout(out):
        try:
            rc = ecc.main(argv, opener=fakes.opener(model), environ=environ, clock=clock, sleep=clock.sleep)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue()


class EdgeCopyCheck(unittest.TestCase):
    def test_written_with_its_cache_control_held_rewritten_read_old_purged_and_the_time_to_new_bytes_printed(self):
        m = EdgeModel()
        rc, out = run(m)
        self.assertEqual(rc, 0, out)
        puts = [(h, b) for meth, p, h, b in m.calls if meth == "PUT"]
        self.assertEqual(len(puts), 2)
        for headers, _ in puts:
            self.assertEqual(headers["cache-control"], "public, s-maxage=86400, max-age=60")
        self.assertNotEqual(puts[0][1], puts[1][1])
        order = [(meth, p.rsplit("/", 1)[-1]) for meth, p, _, _ in m.calls]
        first_put, second_put = [i for i, c in enumerate(order) if c[0] == "PUT"]
        purge = order.index(("POST", "purge_cache"))
        reads = [i for i, c in enumerate(order) if c == ("GET", "edge-copy-check.bin")]
        self.assertTrue([i for i in reads if first_put < i < second_put])
        self.assertTrue([i for i in reads if second_put < i < purge])
        self.assertTrue([i for i in reads if i > purge])
        purge_body = json.loads([b for meth, p, h, b in m.calls if p.endswith("purge_cache")][0])
        self.assertEqual(purge_body, {"files": [f"{DATA}/{KEY}"]})
        self.assertIn("the edge held the old copy until the purge", out)
        self.assertRegex(out, r"new bytes \d+\.\d s after the purge")
        self.assertEqual(out.splitlines()[-1], "edge-copy-check: ok")
        self.assertNotIn("planted-cf-token", out)

    def test_the_file_is_deleted_at_the_end_also_after_a_failure(self):
        for model in (EdgeModel(), EdgeModel(cacheable=False), EdgeModel(purge_status=403), EdgeModel(holds=False)):
            run(model)
            self.assertEqual(model.objects, {})
            self.assertEqual(model.calls[-1][0], "DELETE")

    def test_an_edge_that_never_holds_the_copy_fails_within_its_bound(self):
        rc, out = run(EdgeModel(cacheable=False))
        self.assertEqual(rc, 1)
        self.assertIn("never answered from its copy within 10 s", out)

    def test_an_edge_that_serves_the_new_bytes_before_the_purge_fails(self):
        rc, out = run(EdgeModel(holds=False))
        self.assertEqual(rc, 1)
        self.assertIn("the edge did not hold the old copy", out)

    def test_a_refused_purge_fails_naming_the_missing_permission(self):
        rc, out = run(EdgeModel(purge_status=403))
        self.assertEqual(rc, 1)
        self.assertIn("Cache Purge", out)
        self.assertIn("popcornpenguins.com", out)
        self.assertIn("403", out)

    def test_a_missing_environment_variable_fails_naming_it(self):
        for name in ENV:
            m = EdgeModel()
            rc, out = run(m, environ={k: v for k, v in ENV.items() if k != name})
            self.assertEqual(rc, 1)
            self.assertIn(name, out)
            self.assertEqual(m.calls, [])


if __name__ == "__main__":
    unittest.main()
