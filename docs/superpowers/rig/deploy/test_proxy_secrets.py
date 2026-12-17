"""Tests of proxy_secrets.py, the ship's first-part step `proxy-secrets` (interfaces 16.2).

Cloudflare's interface is a scripted transport holding both accounts' Workers and their
bindings. BELIEVED (from Cloudflare's documentation; the preparatory ship's `proxy-secrets`
line calibrates it): `GET /accounts/{account}/workers/scripts/{name}/settings` answers the
Worker's `bindings`, a secret as `{"name": …, "type": "secret_text"}` with no value; a token
works only in its own account.
"""
import io
import json
import unittest
from contextlib import redirect_stdout

import proxy_secrets

API = "https://cf.test/client/v4"
ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-pp-token", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "PP",
       "CLOUDFLARE_API_TOKEN": "planted-legacy-token", "CLOUDFLARE_ACCOUNT_ID": "LEGACY"}
SECRET = {"name": "COPY_TOKEN", "type": "secret_text"}


def workers():
    return {("PP", "statbotics-api-worker"): [SECRET, {"name": "ROW_STORE_TOKEN", "type": "secret_text"},
                                              {"name": "ROW_STORE", "type": "durable_object_namespace"}],
            ("PP", "statbotics-proxy"): [SECRET],
            ("LEGACY", "statbotics-proxy"): [SECRET]}


class Transport:
    def __init__(self, held, refuse=None):
        self.held, self.refuse, self.seen = held, refuse, []

    def __call__(self, url, method, timeout_s, headers):
        self.seen.append((method, url, dict(headers)))
        account, name = url[len(API) + len("/accounts/"):].split("/workers/scripts/")
        name = name[: -len("/settings")]
        token = {"PP": "planted-pp-token", "LEGACY": "planted-legacy-token"}[account]
        if headers.get("Authorization") != f"Bearer {token}" or (account, name) == self.refuse:
            return 403, {}, json.dumps({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}).encode()
        if (account, name) not in self.held:
            return 404, {}, json.dumps({"success": False, "errors": [{"code": 10007, "message": "workers.api.error.script_not_found"}]}).encode()
        body = {"success": True, "errors": [], "result": {"bindings": self.held[(account, name)], "compatibility_date": "2026-12-01"}}
        return 200, {"content-type": "application/json"}, json.dumps(body).encode()


def run(transport, environ=ENV):
    out = io.StringIO()
    argv = ["--api-worker", "statbotics-api-worker", "--proxy", "statbotics-proxy", "--api", API]
    with redirect_stdout(out):
        try:
            rc = proxy_secrets.main(argv, transport=transport, environ=environ, sleep=lambda s: None)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue()


class ProxySecrets(unittest.TestCase):
    def test_it_passes_when_all_three_workers_hold_the_copy_token_and_writes_nothing(self):
        t = Transport(workers())
        rc, out = run(t)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[-1],
                         "proxy-secrets: COPY_TOKEN in statbotics-api-worker, statbotics-proxy, legacy statbotics-proxy")
        self.assertEqual([(m, u) for m, u, _ in t.seen], [
            ("GET", f"{API}/accounts/PP/workers/scripts/statbotics-api-worker/settings"),
            ("GET", f"{API}/accounts/PP/workers/scripts/statbotics-proxy/settings"),
            ("GET", f"{API}/accounts/LEGACY/workers/scripts/statbotics-proxy/settings")])
        self.assertNotIn("planted", out)

    def test_it_reads_the_bindings_of_both_accounts_and_fails_naming_the_worker_that_holds_no_copy_token(self):
        for account, name, shown in (("PP", "statbotics-api-worker", "statbotics-api-worker"),
                                     ("PP", "statbotics-proxy", "statbotics-proxy"),
                                     ("LEGACY", "statbotics-proxy", "legacy statbotics-proxy")):
            held = workers()
            # A binding of that name that is no secret does not count.
            held[(account, name)] = [{"name": "COPY_TOKEN", "type": "plain_text"}]
            t = Transport(held)
            rc, out = run(t)
            self.assertEqual(rc, 1, shown)
            self.assertIn(f"proxy-secrets: failed: {shown} holds no COPY_TOKEN", out)
            # Every Worker is read, so the report names every problem at once.
            self.assertEqual(len(t.seen), 3)
            self.assertTrue(all(m == "GET" for m, _, _ in t.seen))

    def test_a_worker_that_does_not_exist_or_cannot_be_read_fails_naming_it_and_cloudflare_s_answer(self):
        held = workers()
        del held[("LEGACY", "statbotics-proxy")]
        rc, out = run(Transport(held))
        self.assertEqual(rc, 1)
        self.assertIn("legacy statbotics-proxy: Cloudflare answered 404", out)
        rc, out = run(Transport(workers(), refuse=("PP", "statbotics-api-worker")))
        self.assertEqual(rc, 1)
        self.assertIn("statbotics-api-worker: Cloudflare answered 403", out)
        self.assertIn("Authentication error", out)

    def test_a_missing_environment_variable_fails_naming_it_and_reads_nothing(self):
        for name in ENV:
            t = Transport(workers())
            rc, out = run(t, environ={k: v for k, v in ENV.items() if k != name})
            self.assertEqual(rc, 1, name)
            self.assertIn(name, out)
            self.assertEqual(t.seen, [])


if __name__ == "__main__":
    unittest.main()
