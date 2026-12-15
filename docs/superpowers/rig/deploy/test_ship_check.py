"""Tests of the ship check's hosting checks (ship_check.hosting_problems), with a fake site."""
import json
import unittest
import zlib
from pathlib import Path
from unittest import mock

import r2_api
import ship_check as sc
import test_fakes

SITE = "https://site.test"
HTML_CC = "public, max-age=14400"
STATIC_CC = "public, max-age=31536000, immutable"
PAGE = '<html><script src="/_next/static/chunks/main-abc.js" defer></script></html>'


def fake_site(overrides=None):
    answers = {
        f"{SITE}/": (200, {"cache-control": HTML_CC}, PAGE),
        f"{SITE}/teams": (200, {"cache-control": HTML_CC}, PAGE),
        f"{SITE}/team/254": (200, {"cache-control": HTML_CC}, PAGE),
        f"{SITE}/_next/static/chunks/main-abc.js": (200, {"cache-control": STATIC_CC}, ""),
        f"{SITE}/_next/static/chunks/old-1.js": (200, {"cache-control": STATIC_CC}, ""),
    }
    answers.update(overrides or {})
    asked = []

    def fetch(url):
        asked.append(url)
        return answers.get(url, (404, {}, ""))
    return fetch, asked


def builds(*shipped):
    return [{"build_id": b, "staged_at": t, "shipped_at": t, "files": files} for b, t, files in shipped]


TWO = builds(("old", "2026-12-01T00:00:00Z", ["old/_buildManifest.js", "chunks/old-1.js"]),
             ("new", "2026-12-10T00:00:00Z", ["new/_buildManifest.js", "chunks/main-abc.js"]))


class HostingChecks(unittest.TestCase):
    def test_a_correct_site_has_no_problems(self):
        fetch, asked = fake_site()
        self.assertEqual(sc.hosting_problems(fetch, SITE, TWO), [])
        self.assertIn(f"{SITE}/_next/static/chunks/old-1.js", asked)

    def test_html_not_kept_exactly_4_hours_fails(self):
        fetch, _ = fake_site({f"{SITE}/teams": (200, {"cache-control": "public, max-age=0, must-revalidate"}, PAGE)})
        problems = sc.hosting_problems(fetch, SITE, TWO)
        self.assertEqual(len(problems), 1)
        self.assertIn("/teams", problems[0])

    def test_a_static_file_not_immutable_for_a_year_fails(self):
        joined = "public, max-age=14400, public, max-age=31536000, immutable"
        fetch, _ = fake_site({f"{SITE}/_next/static/chunks/main-abc.js": (200, {"cache-control": joined}, "")})
        problems = sc.hosting_problems(fetch, SITE, TWO)
        self.assertEqual(len(problems), 1)
        self.assertIn("main-abc.js", problems[0])

    def test_a_page_naming_no_static_file_fails(self):
        blank = (200, {"cache-control": HTML_CC}, "<html></html>")
        fetch, _ = fake_site({f"{SITE}{p}": blank for p in ("/", "/teams", "/team/254")})
        self.assertTrue(any("no /_next/static/" in p for p in sc.hosting_problems(fetch, SITE, TWO)))

    def test_a_missing_file_of_the_previous_shipped_build_fails(self):
        fetch, _ = fake_site({f"{SITE}/_next/static/chunks/old-1.js": (404, {}, "")})
        problems = sc.hosting_problems(fetch, SITE, TWO)
        self.assertEqual(len(problems), 1)
        self.assertIn("previous shipped build old", problems[0])

    def test_none_to_check_with_one_shipped_build(self):
        fetch, asked = fake_site()
        one = TWO[1:] + [{"build_id": "staged", "staged_at": "2026-12-11T00:00:00Z", "shipped_at": None,
                          "files": ["chunks/x.js"]}]
        self.assertEqual(sc.hosting_problems(fetch, SITE, one), [])
        self.assertNotIn(f"{SITE}/_next/static/chunks/old-1.js", asked)


DATA = "https://data.test"


def z(obj):
    return zlib.compress(json.dumps(obj).encode())


CURR = 2027


def fake_data(teams, team_files, season_rows=(), trailing_rows=()):
    """teams: teams/all rows; team_files: team -> team/{n} body (absent: not in its part);
    season_rows, trailing_rows: teams in the current and trailing season lists."""
    starts = sc.TEAM_PART_STARTS
    answers = {
        f"{DATA}/manifest.bin": z({"trailing_year": CURR - 1,
                                   "blobs": {"teams/all": "v2/teams/all.a",
                                             f"team_years/{CURR}": "v2/ty27.d",
                                             f"team_years/{CURR - 1}": "v2/ty26.e"},
                                   "team_parts": {str(s): f"v2/manifest/teams/{s}.b" for s in starts}}),
        f"{DATA}/v2/teams/all.a.bin": z(teams),
        f"{DATA}/v2/ty27.d.bin": z({"team_years": [{"team": n} for n in season_rows]}),
        f"{DATA}/v2/ty26.e.bin": z({"team_years": [{"team": n} for n in trailing_rows]}),
    }
    parts = {s: {} for s in starts}
    for n, body in team_files.items():
        parts[max(s for s in starts if s <= n % 65536)][f"team/{n}"] = f"v2/team/{n}.c"
        answers[f"{DATA}/v2/team/{n}.c.bin"] = z(body)
    for s in starts:
        answers[f"{DATA}/v2/manifest/teams/{s}.b.bin"] = z({"start": s, "blobs": parts[s]})
    asked = []

    def get(url):
        asked.append(url)
        return (200, answers[url]) if url in answers else (404, b"")
    return get, asked


class InactiveTeam(unittest.TestCase):
    def test_a_listed_inactive_team_with_seasons_is_chosen(self):
        # 4498 is inactive but in the trailing season's list: not the kind looked for.
        teams = [{"team": 254, "active": True}, {"team": 0, "active": False},
                 {"team": 4498, "active": False}, {"team": 6631, "active": False},
                 {"team": 8087, "active": False}]
        files = {254: {"team_years": [{"year": 2027}]}, 0: {"team_years": []},
                 4498: {"team_years": [{"year": 2026}]},
                 6631: {"team_years": [{"year": 2024}]}, 8087: {"team_years": [{"year": 2023}]}}
        get, _ = fake_data(teams, files, season_rows=[254], trailing_rows=[254, 4498])
        team, problem = sc.inactive_team(get, DATA, CURR)
        self.assertIsNone(problem)
        self.assertIn(team, (6631, 8087))  # never active, never live-season, never seasonless

    def test_an_inactive_team_without_its_team_file_is_a_problem(self):
        teams = [{"team": 254, "active": True}, {"team": 6631, "active": False}]
        get, _ = fake_data(teams, {254: {"team_years": [{"year": 2027}]}}, season_rows=[254])
        team, problem = sc.inactive_team(get, DATA, CURR)
        self.assertIsNone(team)
        self.assertIn("6631 has no team/{n}", problem)

    def test_an_unreadable_index_is_a_problem(self):
        team, problem = sc.inactive_team(lambda url: (404, b""), DATA, CURR)
        self.assertIsNone(team)
        self.assertIn("manifest", problem)


TESTDATA = Path(__file__).parent / "testdata" / "r2"
SITE_HOST = "statbotics.popcornpenguins.com"
DATA_HOST = "data-statbotics.popcornpenguins.com"

# The fake Cloudflare interface answers `GET /accounts/{account}/workers/scripts` with
# the recorded answer. SEEN: testdata/r2/workers-scripts.json, the calibration of
# Tue 12-15 (each script with its routes, `has_modules` false for the assets-only site).
# BELIEVED: a script's `routes` lists every route that names it, in every zone.


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def scripts_answer():
    return json.loads((TESTDATA / "workers-scripts.json").read_text())["body"]


def opener_for(body):
    asked = []

    def opener(req, timeout=None):
        asked.append(req)
        return Answer(body)
    return opener, asked


class WorkerRule(unittest.TestCase):
    def test_the_worker_rule_reads_the_configuration_with_no_wait(self):
        opener, asked = opener_for(scripts_answer())
        with mock.patch.object(sc.time, "sleep", side_effect=AssertionError("waited")):
            problems = sc.worker_rule(SITE_HOST, DATA_HOST, "statbotics-site", token="t", account="acc",
                                      opener=opener)
        self.assertEqual(problems, [])
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0].full_url, "https://api.cloudflare.com/client/v4/accounts/acc/workers/scripts")
        self.assertEqual(asked[0].get_method(), "GET")

    def test_a_route_on_the_site_or_data_host_naming_another_worker_fails(self):
        body = scripts_answer()
        proxy = next(s for s in body["result"] if s["id"] == "statbotics-proxy")
        proxy["routes"].append({"id": "x", "pattern": f"{DATA_HOST}/*", "script": "statbotics-proxy"})
        blob = next(s for s in body["result"] if s["id"] == "statbotics-blob-proxy")
        blob["routes"].append({"id": "y", "pattern": f"{SITE_HOST}/team/*", "script": "statbotics-blob-proxy"})
        problems = sc.worker_problems(body["result"], SITE_HOST, DATA_HOST, "statbotics-site")
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(any(DATA_HOST in p and "statbotics-proxy" in p for p in problems))
        self.assertTrue(any(SITE_HOST in p and "statbotics-blob-proxy" in p for p in problems))

    def test_a_script_on_the_site_worker_fails(self):
        body = scripts_answer()
        site = next(s for s in body["result"] if s["id"] == "statbotics-site")
        site["has_modules"] = True
        problems = sc.worker_problems(body["result"], SITE_HOST, DATA_HOST, "statbotics-site")
        self.assertEqual(len(problems), 1)
        self.assertIn("runs a script", problems[0])

    def test_a_missing_site_worker_fails(self):
        body = scripts_answer()
        body["result"] = [s for s in body["result"] if s["id"] != "statbotics-site"]
        problems = sc.worker_problems(body["result"], SITE_HOST, DATA_HOST, "statbotics-site")
        self.assertTrue(any("no Worker statbotics-site" in p for p in problems), problems)

    def test_an_answer_cloudflare_refuses_fails(self):
        opener, _ = opener_for({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}],
                                "result": None})
        problems = sc.worker_rule(SITE_HOST, DATA_HOST, "statbotics-site", token="t", account="acc",
                                  opener=opener)
        self.assertEqual(len(problems), 1)
        self.assertIn("Authentication error", problems[0])

    def test_a_missing_token_fails_naming_it(self):
        with mock.patch.dict(sc.os.environ, {"POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "acc"}, clear=True):
            with self.assertRaises(SystemExit) as e:
                sc.cloudflare_env()
        self.assertIn("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", str(e.exception))


COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER = "fedcba9876543210fedcba9876543210fedcba98"
API_HOST = "api.test"


def release_site(page_commit=COMMIT, server_commit=COMMIT):
    meta = f'<meta name="statbotics-release" content="{page_commit}"/>' if page_commit else ""
    answers = {
        f"{SITE}/": (200, {}, f"<html><head>{meta}</head></html>"),
        f"https://{API_HOST}/info": (200, {}, json.dumps({"RELEASE_COMMIT": server_commit})),
    }
    return lambda url: answers.get(url, (404, {}, ""))


class Commit(unittest.TestCase):
    def test_a_server_and_page_naming_the_commit_pass(self):
        out = []
        self.assertEqual(sc.commit_problems(release_site(), SITE, API_HOST, COMMIT, say=out.append), [])
        self.assertEqual(out, [f"commit: {COMMIT[:12]} on the server and the pages"])

    def test_a_server_or_page_naming_another_commit_fails_the_check(self):
        problems = sc.commit_problems(release_site(server_commit=OTHER), SITE, API_HOST, COMMIT, say=lambda s: None)
        self.assertEqual(len(problems), 1)
        self.assertIn(OTHER, problems[0])
        self.assertIn("/info", problems[0])
        problems = sc.commit_problems(release_site(page_commit=OTHER), SITE, API_HOST, COMMIT, say=lambda s: None)
        self.assertEqual(len(problems), 1)
        self.assertIn("statbotics-release", problems[0])

    def test_a_page_without_the_release_or_a_server_without_it_fails(self):
        problems = sc.commit_problems(release_site(page_commit=None, server_commit=None), SITE, API_HOST, COMMIT,
                                      say=lambda s: None)
        self.assertEqual(len(problems), 2, problems)

    def test_without_commit_it_prints_commit_not_asked(self):
        out = []
        asked = []

        def fetch(url):
            asked.append(url)
            return (404, {}, "")
        self.assertEqual(sc.commit_problems(fetch, SITE, API_HOST, None, say=out.append), [])
        self.assertEqual(out, ["commit: not asked"])
        self.assertEqual(asked, [])


class Archive(unittest.TestCase):
    def test_the_previous_build_is_read_from_an_r2_archive(self):
        # The real site_static.open_archive and r2_api, with only Cloudflare's interface faked.
        model = test_fakes.CloudflareModel(["statbotics-private"])
        model.buckets["statbotics-private"]["site-builds/builds.json"] = (json.dumps(TWO).encode(), "application/json")
        real = r2_api.R2Api

        def faked(bucket, token, account, **kw):
            return real(bucket, token, account, opener=test_fakes.opener(model))
        env = {r2_api.TOKEN_VAR: "planted-token", r2_api.ACCOUNT_VAR: "ACCOUNT_ID"}
        with mock.patch.dict("os.environ", env), mock.patch.object(r2_api, "R2Api", faked):
            self.assertEqual(sc.read_builds("r2://statbotics-private/site-builds"), TWO)
        self.assertEqual([(r[0], r[1].rsplit("/objects/", 1)[-1]) for r in model.requests],
                         [("GET", "site-builds%2Fbuilds.json")])

    def test_an_archive_without_its_list_fails_the_check_rather_than_finding_no_previous_build(self):
        model = test_fakes.CloudflareModel(["statbotics-private"])
        real = r2_api.R2Api

        def faked(bucket, token, account, **kw):
            return real(bucket, token, account, opener=test_fakes.opener(model))
        env = {r2_api.TOKEN_VAR: "planted-token", r2_api.ACCOUNT_VAR: "ACCOUNT_ID"}
        with mock.patch.dict("os.environ", env), mock.patch.object(r2_api, "R2Api", faked):
            with self.assertRaises(SystemExit) as cm:
                sc.read_builds("r2://statbotics-private/site-builds")
        self.assertIn("r2://statbotics-private/site-builds has no builds.json", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
