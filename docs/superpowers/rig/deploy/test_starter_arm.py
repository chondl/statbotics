"""The grant armed at deploy (backend/tests/data/watcher_production_contract.json,
`resources.starter.arm`): every starter deploy asks `POST /arm` at the starter's workers.dev
address once its secrets are set, so the grant's first alarm does not wait for the Worker's cron
(seen 8.0 and 9.5 minutes after a deploy). Against a fake opener; the starter's side is
watcher-starter/test/arm.test.ts, held to the same vectors."""
import contextlib
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import matchday_watcher as mw  # noqa: E402
import watcher_deploy  # noqa: E402

with open(os.path.join(HERE, "..", "..", "..", "..", "backend", "tests", "data", "watcher_production_contract.json")) as f:
    ARM = json.load(f)["resources"]["starter"]["arm"]


class Answer(io.BytesIO):
    def __init__(self, status, body):
        super().__init__(json.dumps(body).encode())
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Opener:
    """Answers each request from `answers` in order: a status and body, or an exception."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.requests = []

    def __call__(self, req, timeout):
        self.requests.append(req)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        status, body = a
        if status != 200:
            raise urllib.error.HTTPError(req.full_url, status, "refused", {}, io.BytesIO(json.dumps(body).encode()))
        return Answer(status, body)


class Arm(unittest.TestCase):
    def test_the_bearer_token_is_the_contract_s(self):
        self.assertEqual((mw.ARM_PATH, mw.ARM_PREFIX), (ARM["path"], ARM["token_prefix"]))
        for v in ARM["vectors"]:
            self.assertEqual(mw.arm_token(v["deploy_token"]), v["bearer"])
        self.assertEqual(mw.ARM_TRIES * mw.ARM_WAIT_S, ARM["bound_s"])

    def test_arms_once_the_address_answers(self):
        """A new workers.dev address may answer nothing or 404 for a moment: asked again, 5 s
        apart, until the starter answers; the token itself is never sent."""
        opener = Opener([urllib.error.URLError("no route"), (404, {}), (200, {"armed": True})])
        waits, said = [], []
        armed = mw.arm("https://statbotics-watcher.sub.workers.dev", "planted-token", opener=opener,
                       sleep=waits.append, say=said.append)
        self.assertTrue(armed)
        self.assertEqual(waits, [mw.ARM_WAIT_S, mw.ARM_WAIT_S])
        for req in opener.requests:
            self.assertEqual((req.get_method(), req.full_url), ("POST", "https://statbotics-watcher.sub.workers.dev/arm"))
            self.assertEqual(req.get_header("Authorization"), f"Bearer {ARM['vectors'][0]['bearer']}")
            self.assertNotIn("planted-token", json.dumps(req.header_items()))
        self.assertEqual(said[-1], "starter-arm: the grant's alarm set at once")

    def test_an_alarm_already_set_is_said_so(self):
        said = []
        self.assertFalse(mw.arm("https://a.sub.workers.dev", "t", opener=Opener([(200, {"armed": False})]),
                               sleep=lambda s: None, say=said.append))
        self.assertEqual(said, ["starter-arm: the grant's alarm was already set"])

    def test_a_refusal_of_the_token_fails_at_once(self):
        with self.assertRaises(mw.Refused) as e:
            mw.arm("https://a.sub.workers.dev", "t", opener=Opener([(401, {"detail": "Not authenticated"})]),
                   sleep=lambda s: None, say=lambda line: None)
        self.assertIn("401", str(e.exception))

    def test_no_answer_within_the_bound_fails_the_deploy(self):
        opener = Opener([(404, {})] * mw.ARM_TRIES)
        waits = []
        with self.assertRaises(mw.Refused) as e:
            mw.arm("https://a.sub.workers.dev", "t", opener=opener, sleep=waits.append, say=lambda line: None)
        self.assertEqual(len(opener.requests), mw.ARM_TRIES)
        self.assertEqual(sum(waits), ARM["bound_s"] - mw.ARM_WAIT_S)
        self.assertIn("404", str(e.exception))


class RehearsalDeployArms(unittest.TestCase):
    def test_the_rehearsal_s_starter_is_armed_after_its_secrets(self):
        steps = []
        cf = mock.Mock(token="planted-token", account="acct")
        with mock.patch.object(mw.Cloudflare, "from_environment", lambda: cf), \
                mock.patch.object(mw, "starter_config", lambda *a: {"name": "statbotics-watcher-matchday"}), \
                mock.patch.object(mw, "secret_values", lambda s, project: {n: "v" for n in mw.STARTER_SECRETS}), \
                mock.patch.object(mw, "wrangler", lambda args, env, input_text=None: steps.append(("wrangler", args[0]))), \
                mock.patch.object(mw, "starter_address", lambda cf, s: "https://statbotics-watcher-matchday.sub.workers.dev"), \
                mock.patch.object(mw, "arm", lambda address, token, say: steps.append(("arm", address, token))):
            mw.deploy({"image": "registry/x@sha256:" + "d" * 64, "vars": {}}, {}, "project", say=lambda line: None)
        self.assertEqual(steps[0], ("wrangler", "deploy"))
        self.assertEqual(steps[-1], ("arm", "https://statbotics-watcher-matchday.sub.workers.dev", "planted-token"))
        self.assertEqual([s for s in steps if s == ("wrangler", "secret")], [("wrangler", "secret")] * len(mw.STARTER_SECRETS))


class RehearsalPastRequest(unittest.TestCase):
    def test_a_past_season_request_goes_on_the_rehearsal_s_request_list_only(self):
        """`make matchday-past-request YEAR=2025`: what a rehearsal needs to show a watcher, a
        nightly pass and a past-season run at once (the request added a few minutes before 03:00
        Pacific of a watch day); it writes the rehearsal's private bucket alone."""
        import requests_list

        added, opened = [], []

        def bucket(name):
            opened.append(name)
            return "the rehearsal's bucket"

        printed = io.StringIO()
        with mock.patch.object(mw.r2_api, "from_environment", bucket), \
                mock.patch.object(requests_list, "add", lambda api, made: added.append((api, made))), \
                contextlib.redirect_stdout(printed):
            mw.main(["past-request", "--year", "2025"])
        self.assertIn("for 2025 on the rehearsal's request list", printed.getvalue())
        self.assertEqual(opened, ["statbotics-matchday-private"])
        ((api, made),) = added
        self.assertEqual((api, made["kind"], made["year"], made["close"], made["rows_only"], made["by"]),
                         ("the rehearsal's bucket", "past-season", 2025, False, False, "matchday-past-request"))


class ProductionDeployArms(unittest.TestCase):
    def test_the_production_starter_is_armed_after_its_secrets_at_its_workers_dev_address(self):
        steps = []
        cf = mock.Mock()
        cf.call = lambda method, path: steps.append(("cloudflare", method, path)) or {"subdomain": "sub"}
        cfg = mock.Mock(starter="statbotics-watcher", workers_dev="https://{starter}.{subdomain}.workers.dev")
        with mock.patch.dict(os.environ, {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-token"}), \
                mock.patch.object(mw, "arm", lambda address, token, say: steps.append(("arm", address, token)) or True):
            watcher_deploy.arm_starter(cf, cfg, say=lambda line: None)
            # Never a rehearsal starter.
            with self.assertRaises(watcher_deploy.Refused):
                watcher_deploy.arm_starter(cf, mock.Mock(starter="statbotics-watcher-matchday", workers_dev=cfg.workers_dev))
        self.assertEqual(steps, [("cloudflare", "GET", "/workers/subdomain"),
                                 ("arm", "https://statbotics-watcher.sub.workers.dev", "planted-token")])


if __name__ == "__main__":
    unittest.main()
