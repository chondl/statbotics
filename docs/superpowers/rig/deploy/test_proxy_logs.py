"""Tests of proxy_logs.py against a fake of Cloudflare's interface (a fake opener), built from
the calibration answers in testdata/r2/ (interfaces 10)."""
import copy
import io
import json
import os
import re
import shutil
import tempfile
import unittest
import urllib.error
import urllib.parse

import proxy_logs as pl

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDATA = os.path.join(HERE, "testdata", "r2")
TOKEN = "cf" + "e" * 38  # planted; must appear in no output
ACCOUNT = "acct0123456789"
DSN = "https://abc123def456@o1.ingest.us.sentry.io/4500000000000002"
ENV = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": TOKEN, "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": ACCOUNT}


def seen(name: str) -> dict:
    with open(os.path.join(TESTDATA, name + ".json")) as f:
        return json.load(f)


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self.headers = {"content-type": "application/json"}
        self._raw = json.dumps(body).encode()

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeCloudflare:
    """Cloudflare's Workers interface, as far as proxy_logs.py uses it."""

    SEEN = [
        # Calibration Mon 12-14 (testdata/r2/).
        "GET workers/scripts/statbotics-proxy/script-settings answers logpush false and"
        " observability, tags, tail_consumers null (workers-proxy-script-settings.json)",
        "GET workers/observability/destinations answers 403, code 10000 'Authentication error',"
        " with the token the rig holds (workers-observability-destinations.json)",
        # The first `make proxy-logs-export` with a token allowed to write, Tue 12-15 07:31 PT.
        "POST workers/observability/destinations creates the destination (printed `created`)",
        "PATCH workers/scripts/statbotics-proxy/script-settings {observability} is applied, and"
        " its answer adds Cloudflare's own defaults: redact_query_string false, logs.persist"
        " true and traces {enabled false, persist true, head_sampling_rate 1} (CF_DEFAULTS); a"
        " GET afterwards shows the same",
        "with redact_query_string false, an exported line's message is the request with its"
        " query string, e.g. 'GET https://api-statbotics.popcornpenguins.com/v3/team_events"
        "?event=2025nyli2&limit=100' (read from Sentry Tue 12-15 07:36 PT)",
        "with the export on, Cloudflare sends one log line 'Hello from Cloudflare 👋"
        " (statbotics-sentry-logs)' to the destination, and Sentry's server project accepts it",
        "with invocation_logs true the export sends one line per request: 24,042 lines and"
        " 36.5 MB reached Sentry from Tue 12-15 07:31 to Tue 12-15 23:50 PT",
        # A temporary Worker `statbotics-logtest` on Wed 12-16 07:52 PT (deleted after).
        "with invocation_logs false and both head_sampling_rate 1, a request that throws exports"
        " one line, severity error, message the exception's, with the Worker's resource"
        " attributes and no request header, address or place (about 800 bytes); a request that"
        " answers exports nothing",
        "a PUT of the Worker's script (deploy.sh put_proxy_script) resets observability to null,"
        " after which nothing is exported",
    ]
    BELIEVED = [
        # Cloudflare's documentation; not yet called this way.
        "GET workers/observability/destinations answers 200 with result a list of"
        " {slug, name, enabled, configuration: {type, logpushDataset, url}} (headers not shown)",
        "PATCH workers/observability/destinations/{slug} corrects a destination",
        "PATCH workers/scripts/{name}/script-settings changes only the keys given",
    ]
    # What Cloudflare adds to an observability setting it is given (seen Tue 12-15 07:31 PT).
    CF_DEFAULTS = {"redact_query_string": False,
                   "traces": {"enabled": False, "persist": True, "head_sampling_rate": 1}}
    CF_LOG_DEFAULTS = {"persist": True}

    def __init__(self, destinations_allowed: bool = True):
        self.settings = copy.deepcopy(seen("workers-proxy-script-settings")["body"]["result"])
        self.destinations: list[dict] = []
        self.destinations_allowed = destinations_allowed
        self.calls: list[tuple[str, str, object]] = []
        self.auth: set[str] = set()

    def __call__(self, req, timeout=None):
        assert timeout is not None
        url = urllib.parse.urlsplit(req.full_url)
        assert url.netloc == "api.cloudflare.com", req.full_url
        prefix = f"/client/v4/accounts/{ACCOUNT}/workers/"
        assert url.path.startswith(prefix), url.path
        path = url.path[len(prefix):]
        method = req.get_method()
        body = json.loads(req.data) if req.data else None
        self.calls.append((method, path, body))
        self.auth.add(req.get_header("Authorization"))
        status, answer = self.route(method, path, body)
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "fake", {"content-type": "application/json"},
                                         io.BytesIO(json.dumps(answer).encode()))
        return FakeResponse(status, answer)

    def ok(self, result):
        return {"success": True, "errors": [], "messages": [], "result": result}

    def route(self, method, path, body):
        if path.startswith("observability/destinations") and not self.destinations_allowed:
            return 403, seen("workers-observability-destinations")["body"]
        if path == "observability/destinations":
            if method == "GET":
                return 200, self.ok([{k: v for k, v in d.items() if k != "headers"} for d in self.destinations])
            if method == "POST":
                d = {"slug": body["name"], "name": body["name"], "enabled": body["enabled"],
                     "configuration": copy.deepcopy(body["configuration"])}
                self.destinations.append(d)
                return 200, self.ok(d)
        m = re.fullmatch(r"observability/destinations/([^/]+)", path)
        if m and method == "PATCH":
            for d in self.destinations:
                if d["slug"] == m.group(1):
                    d["enabled"] = body["enabled"]
                    d["configuration"] = copy.deepcopy(body["configuration"])
                    return 200, self.ok(d)
        if path == "scripts/statbotics-proxy/script-settings":
            if method == "GET":
                return 200, self.ok(self.settings)
            if method == "PATCH":
                self.settings.update(copy.deepcopy(body))
                obs = self.settings["observability"]
                if obs is not None:
                    for k, v in self.CF_DEFAULTS.items():
                        obs.setdefault(k, copy.deepcopy(v))
                    if obs.get("logs") is not None:
                        for k, v in self.CF_LOG_DEFAULTS.items():
                            obs["logs"].setdefault(k, v)
                return 200, self.ok(self.settings)
        return 404, {"success": False, "errors": [{"code": 10007, "message": "not found"}], "result": None}

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


class ProxyLogsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.settings = os.path.join(self.dir, "ship.env")
        with open(os.path.join(HERE, "ship.env")) as f:
            text = f.read()
        with open(self.settings, "w") as f:
            f.write(re.sub(r"(?m)^SENTRY_DSN_SERVER=.*$", f"SENTRY_DSN_SERVER={DSN}", text))
        self.fake = FakeCloudflare()

    def run_cmd(self, env=ENV):
        out = io.StringIO()
        code = pl.main(["--settings", self.settings], opener=self.fake, environ=env, out=out)
        return code, out.getvalue()

    def test_it_changes_the_log_export_and_nothing_else_of_the_script(self):
        before = copy.deepcopy(self.fake.settings)
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        script_writes = [c for c in self.fake.writes() if c[1].startswith("scripts/")]
        self.assertEqual([(m, p) for m, p, _ in script_writes],
                         [("PATCH", "scripts/statbotics-proxy/script-settings")])
        body = script_writes[0][2]
        self.assertEqual(list(body), ["observability"])
        obs = body["observability"]
        self.assertTrue(obs["enabled"])
        self.assertEqual(obs["logs"]["destinations"], [pl.DESTINATION])
        # Exceptions only (F13.8): no line per request.
        self.assertTrue(obs["logs"]["enabled"])
        self.assertIs(obs["logs"]["invocation_logs"], False)
        for key in ("logpush", "tags", "tail_consumers"):
            self.assertEqual(self.fake.settings[key], before[key])
        self.assertEqual(out.splitlines()[-1], "proxy-logs: ok")

    def test_the_destination_is_the_server_projects_log_address(self):
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        [d] = self.fake.destinations
        self.assertEqual(d["name"], pl.DESTINATION)
        cfg = d["configuration"]
        self.assertEqual((cfg["type"], cfg["logpushDataset"]), ("logpush", "opentelemetry-logs"))
        self.assertEqual(cfg["url"], "https://o1.ingest.us.sentry.io/api/4500000000000002/integration/otlp/v1/logs")
        self.assertEqual(cfg["headers"], {"x-sentry-auth": "sentry sentry_key=abc123def456"})
        self.assertIn(f"destination {pl.DESTINATION}: created", out)

    def test_run_again_changes_nothing(self):
        self.assertEqual(self.run_cmd()[0], 0)
        self.fake.calls.clear()
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.fake.writes(), [])
        self.assertIn(f"destination {pl.DESTINATION}: found", out)
        self.assertIn("statbotics-proxy log export: found", out)

    def test_every_exception_is_exported_and_other_observability_settings_are_kept(self):
        # Sampling picks requests, so a rate under 1 would drop exceptions.
        self.fake.settings["observability"] = {"enabled": True, "head_sampling_rate": 0.5,
                                               "traces": {"enabled": True, "head_sampling_rate": 0.1},
                                               "logs": {"enabled": False, "invocation_logs": True,
                                                        "head_sampling_rate": 0.25}}
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        obs = self.fake.settings["observability"]
        self.assertEqual(obs["head_sampling_rate"], 1)
        self.assertEqual(obs["logs"]["head_sampling_rate"], 1)
        self.assertTrue(obs["logs"]["enabled"])
        self.assertIs(obs["logs"]["invocation_logs"], False)
        self.assertEqual(obs["traces"], {"enabled": True, "head_sampling_rate": 0.1})

    def test_the_live_setting_of_tue_12_15_is_changed_to_exceptions_only(self):
        self.fake.settings["observability"] = {
            "enabled": True, "head_sampling_rate": 1, "redact_query_string": False,
            "logs": {"enabled": True, "destinations": [pl.DESTINATION], "head_sampling_rate": 1,
                     "persist": True, "invocation_logs": True},
            "traces": {"enabled": False, "persist": True, "head_sampling_rate": 1}}
        self.fake.destinations = [{"slug": pl.DESTINATION, "name": pl.DESTINATION, "enabled": True,
                                   "configuration": {"url": pl.sentry_log_address(DSN)[0]}}]
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        self.assertIn("statbotics-proxy log export: changed", out)
        [(_, _, body)] = [c for c in self.fake.writes()]
        self.assertIs(body["observability"]["logs"]["invocation_logs"], False)
        self.assertEqual(body["observability"]["logs"]["destinations"], [pl.DESTINATION])

    def test_a_refusal_is_named_and_nothing_is_written(self):
        self.fake = FakeCloudflare(destinations_allowed=False)  # as the calibration saw it
        out = io.StringIO()
        with self.assertRaises(SystemExit) as e:
            pl.main(["--settings", self.settings], opener=self.fake, environ=ENV, out=out)
        self.assertEqual(e.exception.code, 1)
        out = out.getvalue()
        self.assertEqual(self.fake.writes(), [])
        self.assertIn("refused (403: Authentication error)", out)
        self.assertIn("Workers Observability", out)

    def test_the_fake_adds_cloudflares_defaults_as_the_real_one_did(self):
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        obs = self.fake.settings["observability"]
        self.assertEqual(obs["traces"], {"enabled": False, "persist": True, "head_sampling_rate": 1})
        self.assertTrue(obs["logs"]["persist"])

    def test_defaults_cloudflare_adds_are_not_a_refusal(self):
        # Tue 12-15 07:31 PT: the first run printed `refused (Cloudflare kept …)` for a
        # setting Cloudflare had applied, because it compared the whole answer.
        code, out = self.run_cmd()
        self.assertEqual(code, 0, out)
        self.assertIn("statbotics-proxy log export: changed", out)
        self.assertNotIn("refused", out)

    def test_a_value_cloudflare_did_not_keep_is_a_refusal(self):
        real = self.fake.route

        def drops_destinations(method, path, body):
            status, answer = real(method, path, body)
            if method == "PATCH" and path.startswith("scripts/"):
                answer["result"]["observability"]["logs"]["destinations"] = []
            return status, answer

        self.fake.route = drops_destinations
        with self.assertRaises(SystemExit) as e:
            self.run_cmd()
        self.assertEqual(e.exception.code, 1)

    def test_the_live_setting_is_found_and_its_query_string_setting_left_as_it_is(self):
        # The setting as this script leaves it, as Cloudflare answers it. The query string
        # setting is not this script's to change (F13.3 allows query strings in Sentry).
        live = {
            "enabled": True, "head_sampling_rate": 1, "redact_query_string": False,
            "logs": {"enabled": True, "destinations": [pl.DESTINATION], "head_sampling_rate": 1,
                     "persist": True, "invocation_logs": False},
            "traces": {"enabled": False, "persist": True, "head_sampling_rate": 1}}
        for redact in (False, True):
            with self.subTest(redact_query_string=redact):
                self.fake = FakeCloudflare()
                self.fake.settings["observability"] = copy.deepcopy(live) | {"redact_query_string": redact}
                self.fake.destinations = [{"slug": pl.DESTINATION, "name": pl.DESTINATION, "enabled": True,
                                           "configuration": {"url": pl.sentry_log_address(DSN)[0]}}]
                code, out = self.run_cmd()
                self.assertEqual(code, 0, out)
                self.assertIn("statbotics-proxy log export: found", out)
                self.assertEqual(self.fake.writes(), [])
                self.assertIs(self.fake.settings["observability"]["redact_query_string"], redact)

    def test_the_token_appears_in_no_output(self):
        code, out = self.run_cmd()
        self.assertEqual(self.fake.auth, {f"Bearer {TOKEN}"})
        self.assertNotIn(TOKEN, out)

    def test_a_missing_variable_or_dsn_fails_naming_it(self):
        for name in ENV:
            with self.subTest(name=name):
                env = {k: v for k, v in ENV.items() if k != name}
                with self.assertRaises(SystemExit) as e:
                    self.run_cmd(env)
                self.assertIn(name, str(e.exception.code))
        with open(self.settings, "w") as f:
            f.write("SENTRY_DSN_SERVER=\n")
        with self.assertRaises(SystemExit) as e:
            self.run_cmd()
        self.assertIn("SENTRY_DSN_SERVER", str(e.exception.code))
        self.assertEqual(self.fake.calls, [])


    def prove(self, *argv):
        out = io.StringIO()
        code = pl.main(["--settings", self.settings, "--prove", *argv], opener=self.fake, environ=ENV, out=out)
        return code, out.getvalue()

    def test_prove_writes_the_destination_as_it_is_and_changes_nothing_of_the_script(self):
        # Made by an earlier export; --prove writes it again with the same values.
        self.run_cmd()
        destinations, settings = copy.deepcopy(self.fake.destinations), copy.deepcopy(self.fake.settings)
        self.fake.calls.clear()
        code, out = self.prove()
        self.assertEqual(code, 0, out)
        self.assertEqual([(m, p) for m, p, _ in self.fake.writes()],
                         [("PATCH", f"observability/destinations/{pl.DESTINATION}")])
        self.assertEqual(self.fake.destinations, destinations)
        self.assertEqual(self.fake.settings, settings)
        self.assertIn("proxy-logs: permission proven", out)

    def test_prove_with_no_destination_yet_creates_it_and_touches_no_script(self):
        settings = copy.deepcopy(self.fake.settings)
        code, out = self.prove()
        self.assertEqual(code, 0, out)
        self.assertEqual([(m, p) for m, p, _ in self.fake.writes()], [("POST", "observability/destinations")])
        self.assertEqual(self.fake.settings, settings)

    def test_prove_refused_fails_naming_the_permission_and_writes_nothing(self):
        self.fake.destinations_allowed = False
        with self.assertRaises(SystemExit):
            self.prove()
        self.assertEqual(self.fake.writes(), [])

    def test_the_legacy_account_s_proxy_is_exported_with_the_legacy_account_s_own_variables(self):
        # The legacy proxy's failing copies are exceptions of its waitUntil too: its account
        # exports them to the same Sentry project (the phase 2 review, finding 6).
        legacy = {"CLOUDFLARE_API_TOKEN": TOKEN, "CLOUDFLARE_ACCOUNT_ID": ACCOUNT}
        out = io.StringIO()
        code = pl.main(["--settings", self.settings, "--account", "legacy"], opener=self.fake, environ=legacy, out=out)
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("proxy-logs: ok", out.getvalue())
        self.assertEqual(self.fake.settings["observability"]["logs"]["destinations"], [pl.DESTINATION])
        self.assertNotIn(TOKEN, out.getvalue())
        # The primary account's names are not read for it, nor the legacy ones for the primary.
        for argv, env, name in ((["--account", "legacy"], ENV, "CLOUDFLARE_API_TOKEN"),
                                ([], legacy, "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN")):
            with self.assertRaises(SystemExit) as e:
                pl.main(["--settings", self.settings, *argv], opener=self.fake, environ=env, out=io.StringIO())
            self.assertIn(name, str(e.exception.code))


if __name__ == "__main__":
    unittest.main()
