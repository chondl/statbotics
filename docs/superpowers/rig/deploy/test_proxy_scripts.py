"""deploy.sh's fill and upload of the two proxy Workers' scripts (proxy/primary.js and
proxy/legacy.js), against the fake `curl` and `gcloud` of test_retirement.py. What the
scripts do once filled is api-worker/test/q1/proxy.test.ts's; here, that deploy.sh fills
every placeholder those tests fill, with the values a step holds, and uploads the result
to the right account, and that the copy switch has no default. Nothing here reaches
Cloudflare or Google."""
import json
import re
import unittest
from pathlib import Path

import compatibility_date
from test_retirement import API_HOST, CF_ENV, DEPLOY_SH, LEGACY_ACCOUNT, LEGACY_TOKEN, PP_ACCOUNT, PP_TOKEN, \
    FakeCommands, cloudflare

HERE = Path(__file__).resolve().parent
PROXY = HERE / "proxy"
WRANGLER_TOML = HERE.parents[3] / "api-worker" / "wrangler.toml"
TEST_ADDRESS = "api-test-statbotics.popcornpenguins.com"

# The placeholders api-worker/test/q1/proxy.test.ts fills, and their values in a deploy.
PRIMARY = {"API_DOMAIN": "api-statbotics.popcornpenguins.com", "API_HOST": API_HOST,
           "TEST_ADDRESS": TEST_ADDRESS}
LEGACY = {"LEGACY_FRONTEND_DOMAIN": "statbotics.iterativerefinement.com",
          "FRONTEND_DOMAIN": "statbotics.popcornpenguins.com", "REDIRECT_STATUS": "301",
          "LEGACY_API_DOMAIN": "api-statbotics.iterativerefinement.com", "API_HOST": API_HOST,
          "TEST_ADDRESS": TEST_ADDRESS, "API_DOMAIN": "api-statbotics.popcornpenguins.com",
          "SERVED_BY": "statbotics-proxy"}


def filled(name, values):
    text = (PROXY / name).read_text()
    for key, value in values.items():
        text = text.replace(f"__{key}__", value)
    return text


class ProxyScriptsTest(FakeCommands):
    def deploy(self, step, **env):
        # The routing switch, required (no default) by every step that uploads the legacy proxy.
        given = {"API_ADDRESSES_SERVED_BY": "statbotics-proxy"} | env
        given = {k: v for k, v in given.items() if v is not None}
        return self.run_cmd(["bash", str(DEPLOY_SH), step],
                            extra_env=CF_ENV | {"PROXY_LOGS": str(self.bin / "proxy_logs.py")} | given)

    def puts(self):
        return [c for c in self.calls("curl") if c["method"] == "PUT"]

    def setUp(self):
        super().setUp()
        self.write_state({"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST}})

    def test_every_proxy_upload_names_the_compatibility_date_the_tests_run_at_and_keeps_the_secrets(self):
        # The phase 2 review, finding 1: an upload with no date runs at the oldest one, under
        # which the copying path fails; the tests run the scripts at wrangler.toml's date.
        date = compatibility_date.compatibility_date(str(WRANGLER_TOML))
        self.assertRegex(date, r"^\d{4}-\d{2}-\d{2}$")
        for step in ("proxy", "proxy-legacy", "dns-pp", "dns-legacy"):
            self.log.write_text("")
            res = self.deploy(step, COPY_REQUESTS="1")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            uploads = [c for c in self.puts() if c["path"].endswith("/workers/scripts/statbotics-proxy")]
            self.assertEqual(len(uploads), 1, step)
            form = uploads[0]["form"]
            self.assertEqual(set(form), {"metadata", "script"}, step)
            self.assertEqual(form["metadata"]["type"], "application/json")
            self.assertEqual(form["script"]["type"], "application/javascript")
            self.assertEqual(json.loads(form["metadata"]["text"]),
                             {"body_part": "script", "compatibility_date": date, "keep_bindings": ["secret_text"]}, step)

    def test_the_legacy_proxy_s_upload_sets_its_log_export_with_the_legacy_account_s_variables(self):
        res = self.deploy("proxy-legacy", COPY_REQUESTS="0")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        exports = [c["args"] for c in self.calls("proxy_logs")]
        self.assertEqual(exports, [["--account", "legacy"]])

    def test_each_script_s_placeholders_are_the_ones_deploy_sh_fills(self):
        for name, values in (("primary.js", PRIMARY), ("legacy.js", LEGACY)):
            found = set(re.findall(r"__([A-Z_]+)__", (PROXY / name).read_text()))
            self.assertEqual(found, set(values) | {"COPY_REQUESTS"}, name)

    def test_proxy_uploads_primary_js_filled_with_the_copy_switch(self):
        for copy in ("0", "1"):
            self.log.write_text("")
            res = self.deploy("proxy", COPY_REQUESTS=copy)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            puts = self.puts()
            self.assertEqual([(c["path"], c["token"]) for c in puts],
                             [(f"/accounts/{PP_ACCOUNT}/workers/scripts/statbotics-proxy", PP_TOKEN)])
            self.assertEqual(puts[0]["data"], filled("primary.js", PRIMARY | {"COPY_REQUESTS": copy}))

    def test_proxy_legacy_uploads_legacy_js_alone_to_the_legacy_account(self):
        res = self.deploy("proxy-legacy", COPY_REQUESTS="1")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("OK: proxy-legacy", res.stdout)
        muts = [c for c in self.calls("curl") if c["method"] != "GET"]
        self.assertEqual([(c["method"], c["path"], c["token"]) for c in muts],
                         [("PUT", f"/accounts/{LEGACY_ACCOUNT}/workers/scripts/statbotics-proxy", LEGACY_TOKEN)])
        self.assertEqual(muts[0]["data"], filled("legacy.js", LEGACY | {"COPY_REQUESTS": "1"}))

    def test_dns_legacy_uploads_the_same_legacy_script(self):
        res = self.deploy("dns-legacy", COPY_REQUESTS="0")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        puts = [c for c in self.puts() if c["path"].endswith("/workers/scripts/statbotics-proxy")]
        self.assertEqual(len(puts), 1)
        self.assertEqual(puts[0]["data"], filled("legacy.js", LEGACY | {"COPY_REQUESTS": "0"}))

    def test_every_step_that_uploads_a_proxy_refuses_a_copy_switch_other_than_0_or_1_naming_it(self):
        for step in ("proxy", "proxy-legacy", "dns-pp", "dns-legacy"):
            for value in (None, "", "yes", "2"):
                self.log.write_text("")
                env = {} if value is None else {"COPY_REQUESTS": value}
                res = self.deploy(step, **env)
                self.assertNotEqual(res.returncode, 0, f"{step} {value!r}")
                self.assertIn("COPY_REQUESTS", res.stderr, f"{step} {value!r}")
                self.assertNotIn(f"OK: {step}", res.stdout)
                self.assertEqual(self.puts(), [], f"{step} {value!r}")

    def test_the_legacy_proxy_is_filled_with_the_routing_switch_and_the_primary_api_address(self):
        for served in ("statbotics-proxy", "statbotics-api-worker"):
            for step in ("proxy-legacy", "dns-legacy"):
                self.log.write_text("")
                res = self.deploy(step, COPY_REQUESTS="1", API_ADDRESSES_SERVED_BY=served)
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                [put] = [c for c in self.puts() if c["path"].endswith("/workers/scripts/statbotics-proxy")]
                self.assertEqual(put["data"], filled("legacy.js", LEGACY | {"COPY_REQUESTS": "1", "SERVED_BY": served}))
                self.assertIn('const FORWARD_TO = "https://api-statbotics.popcornpenguins.com";', put["data"])

    def test_every_step_that_uploads_the_legacy_proxy_refuses_a_routing_switch_other_than_the_two_workers(self):
        for step in ("proxy-legacy", "dns-legacy", "upload-proxies"):
            for value in (None, "", "statbotics-site", "statbotics-api-worker "):
                self.log.write_text("")
                res = self.deploy(step, COPY_REQUESTS="1", API_ADDRESSES_SERVED_BY=value)
                self.assertNotEqual(res.returncode, 0, f"{step} {value!r}")
                self.assertIn("API_ADDRESSES_SERVED_BY", res.stderr, f"{step} {value!r}")
                self.assertEqual(self.puts(), [], f"{step} {value!r}")
        # The primary proxy's upload alone does not read it.
        res = self.deploy("proxy", COPY_REQUESTS="1", API_ADDRESSES_SERVED_BY=None)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_no_secret_reaches_a_script_or_the_output(self):
        res = self.deploy("proxy", COPY_REQUESTS="1")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        res2 = self.deploy("proxy-legacy", COPY_REQUESTS="1")
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        for c in self.puts():
            self.assertNotIn(PP_TOKEN, c["data"])
            self.assertNotIn(LEGACY_TOKEN, c["data"])
        for text in (res.stdout, res.stderr, res2.stdout, res2.stderr):
            self.assertNotIn(PP_TOKEN, text)
            self.assertNotIn(LEGACY_TOKEN, text)


if __name__ == "__main__":
    unittest.main()
