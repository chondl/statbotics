"""Tests of the ship check's hosting checks (ship_check.hosting_problems), with a fake site."""
import json
import tempfile
import unittest
import urllib.parse
import zlib
from pathlib import Path
from unittest import mock

import http_reads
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
        self.assertEqual(sc.hosting_problems(fetch, SITE), [])

    def test_html_not_kept_exactly_4_hours_fails(self):
        fetch, _ = fake_site({f"{SITE}/teams": (200, {"cache-control": "public, max-age=0, must-revalidate"}, PAGE)})
        problems = sc.hosting_problems(fetch, SITE)
        self.assertEqual(len(problems), 1)
        self.assertIn("/teams", problems[0])

    def test_a_static_file_not_immutable_for_a_year_fails(self):
        joined = "public, max-age=14400, public, max-age=31536000, immutable"
        fetch, _ = fake_site({f"{SITE}/_next/static/chunks/main-abc.js": (200, {"cache-control": joined}, "")})
        problems = sc.hosting_problems(fetch, SITE)
        self.assertEqual(len(problems), 1)
        self.assertIn("main-abc.js", problems[0])

    def test_a_page_naming_no_static_file_fails(self):
        blank = (200, {"cache-control": HTML_CC}, "<html></html>")
        fetch, _ = fake_site({f"{SITE}{p}": blank for p in ("/", "/teams", "/team/254")})
        self.assertTrue(any("no /_next/static/" in p for p in sc.hosting_problems(fetch, SITE)))


JS = {"cache-control": STATIC_CC, "content-type": "text/javascript"}
CARRIED = [
    {"build_id": "old", "staged_at": "2026-12-01T00:00:00Z", "shipped_at": "2026-12-01T00:00:00Z",
     "files": ["old/_buildManifest.js", "chunks/old-1.js", "chunks/shared.js", "css/old.css",
               "media/KaTeX_Main-Regular.abc.woff2"]},
    {"build_id": "staged", "staged_at": "2026-12-05T00:00:00Z", "shipped_at": None,
     "files": ["staged/_buildManifest.js", "chunks/shared.js"]},
    {"build_id": "new", "staged_at": "2026-12-10T00:00:00Z", "shipped_at": "2026-12-10T00:00:00Z",
     "files": ["new/_buildManifest.js", "chunks/shared.js", "chunks/[team]-1.js"]},
]


def carried_site(overrides=None):
    """HEAD answers of a site serving every file of CARRIED with its type."""
    types = {"js": "text/javascript", "css": "text/css", "woff2": "font/woff2"}
    answers = {f"{SITE}/_next/static/{urllib.parse.quote(p)}": (200, {"cache-control": STATIC_CC, "content-type": types[p.rsplit('.', 1)[1]]}, b"")
               for b in CARRIED for p in b["files"]}
    answers.update(overrides or {})
    asked = []

    def read(url, method="GET", headers=None):
        asked.append((method, url))
        return answers.get(url, (404, {"content-type": "text/html"}, b""))
    return read, asked


class CarriedFiles(unittest.TestCase):
    """Every file of every build the archive lists answers at the site, so a tab open on
    any of them keeps working; checked at every ship."""

    def test_every_file_of_every_listed_build_is_asked_once_and_served(self):
        read, asked = carried_site()
        out = []
        self.assertEqual(sc.carried_problems(read, SITE, CARRIED, say=out.append), [])
        self.assertEqual(sorted(asked), sorted({("HEAD", f"{SITE}/_next/static/{urllib.parse.quote(p)}")
                                                for b in CARRIED for p in b["files"]}))
        self.assertEqual(out, ["carried: 8 files of 3 builds answer 200 with their type and a year's immutable keeping"])

    def test_a_path_with_brackets_is_asked_by_its_encoded_address(self):
        read, asked = carried_site({f"{SITE}/_next/static/chunks/%5Bteam%5D-1.js": (200, JS, b"")})
        self.assertEqual(sc.carried_problems(read, SITE, CARRIED, say=lambda s: None), [])
        self.assertIn(("HEAD", f"{SITE}/_next/static/chunks/%5Bteam%5D-1.js"), asked)

    def test_a_missing_file_fails_naming_each_build_that_lists_it(self):
        read, _ = carried_site({f"{SITE}/_next/static/chunks/shared.js": (404, {"content-type": "text/html"}, b"")})
        problems = sc.carried_problems(read, SITE, CARRIED, say=lambda s: None)
        self.assertEqual(problems, ["/_next/static/chunks/shared.js of build(s) old, staged, new answers 404"])

    def test_a_file_served_with_the_wrong_type_or_keeping_fails(self):
        read, _ = carried_site({
            f"{SITE}/_next/static/css/old.css": (200, {"cache-control": STATIC_CC, "content-type": "text/html"}, b""),
            f"{SITE}/_next/static/chunks/old-1.js": (200, {"cache-control": "public, max-age=14400",
                                                           "content-type": "text/javascript"}, b"")})
        problems = sc.carried_problems(read, SITE, CARRIED, say=lambda s: None)
        self.assertEqual(sorted(problems), [
            "/_next/static/chunks/old-1.js of build(s) old: Cache-Control 'public, max-age=14400' (want "
            f"{STATIC_CC!r})",
            "/_next/static/css/old.css of build(s) old: Content-Type 'text/html' (want text/css)"])

    def test_no_list_no_files(self):
        # An empty list asks nothing, and the ship log says that nothing was checked.
        read, asked = carried_site()
        out = []
        self.assertEqual(sc.carried_problems(read, SITE, [], say=out.append), [])
        self.assertEqual(asked, [])
        self.assertEqual(out, ["carried: 0 files of 0 builds (the archive lists none)"])


# The build just shipped ("new", marked with the commit by site_static's `shipped`) names
# two files no earlier build names; chunks/shared.js is in every build.
ROLLOUT_COMMIT = "c" * 40
ROLLOUT = [dict(b, commit=ROLLOUT_COMMIT) if b["build_id"] == "new" else dict(b) for b in CARRIED]
NEW_OWN = [f"{SITE}/_next/static/new/_buildManifest.js", f"{SITE}/_next/static/chunks/%5Bteam%5D-1.js"]
NOT_FOUND = (404, {"content-type": "text/html", "cache-control": STATIC_CC}, b"")


class CarriedRollout(unittest.TestCase):
    """Wed 12-16 08:33 PT: seconds after the upload, 7 of the 15 scripts new in the shipped
    build answered 404 (HEAD, one location) and the same addresses answered 200 minutes
    later. Cloudflare documents why: a deployment takes time to reach every location, and
    meanwhile a request can be served by the previous version, whose manifest lacks the new
    build's files. So a 404 for a file only the build just shipped names is asked again,
    bounded; any other 404, or one past the bound, still fails."""

    def check(self, late_until, commit=ROLLOUT_COMMIT, late=NEW_OWN, bound=60.0, poll=5.0):
        clock = Clock()
        read, asked = carried_site()

        def rolling(url, method="GET", headers=None):
            if url in late and clock.t < late_until:
                asked.append((method, url))
                return NOT_FOUND
            return read(url, method, headers)
        out = []
        problems = sc.carried_problems(rolling, SITE, ROLLOUT, commit, bound, poll, clock, clock.sleep,
                                       say=out.append)
        return problems, out, clock, asked

    def test_the_new_build_s_files_served_a_little_late_pass_saying_how_long(self):
        problems, out, clock, asked = self.check(late_until=12.0)
        self.assertEqual(problems, [])
        self.assertEqual(clock.waits, [5.0, 5.0, 5.0])
        self.assertEqual(len([u for _, u in asked if u in NEW_OWN]), 2 * 4)
        self.assertEqual(out, [
            "carried: 2 files new in build new answered 404 at first (the new version not yet in place "
            "where asked); asked again 3 times over 15 s: all served",
            "carried: 8 files of 3 builds answer 200 with their type and a year's immutable keeping"])

    def test_a_new_file_still_missing_at_the_bound_fails(self):
        problems, out, clock, _ = self.check(late_until=1e9, late=NEW_OWN[:1], bound=30.0)
        self.assertEqual(sum(clock.waits), 30.0)
        self.assertEqual(problems, ["/_next/static/new/_buildManifest.js of build(s) new answers 404, "
                                    "still after 30 s of asking again (bound 30 s)"])
        self.assertEqual(out, ["carried: 1 file new in build new answered 404 at first (the new version not yet "
                               "in place where asked); asked again 6 times over 30 s: 1 still 404"])

    def test_a_missing_file_an_earlier_build_also_names_fails_at_once(self):
        # chunks/shared.js was served by the previous version too: its 404 is not the roll-out.
        problems, out, clock, _ = self.check(late_until=1e9, late=[f"{SITE}/_next/static/chunks/shared.js"])
        self.assertEqual(clock.waits, [])
        self.assertEqual(problems, ["/_next/static/chunks/shared.js of build(s) old, staged, new answers 404"])

    def test_without_the_commit_nothing_is_asked_again(self):
        # `make ship-check` by hand: no build is the one just shipped, so a 404 is final.
        problems, _, clock, _ = self.check(late_until=1e9, commit=None)
        self.assertEqual(clock.waits, [])
        self.assertEqual(len(problems), 2)

    def test_a_new_file_served_late_is_judged_on_its_type_and_keeping(self):
        clock = Clock()
        read, _ = carried_site()
        wrong = (200, {"content-type": "text/javascript", "cache-control": HTML_CC}, b"")

        def rolling(url, method="GET", headers=None):
            if url == NEW_OWN[0]:
                return NOT_FOUND if clock.t < 5.0 else wrong
            return read(url, method, headers)
        problems = sc.carried_problems(rolling, SITE, ROLLOUT, ROLLOUT_COMMIT, 60.0, 5.0, clock, clock.sleep,
                                       say=lambda s: None)
        self.assertEqual(problems, [f"/_next/static/new/_buildManifest.js of build(s) new: Cache-Control "
                                    f"{HTML_CC!r} (want {STATIC_CC!r})"])


class HostingRollout(unittest.TestCase):
    """The one script the hosting rule reads (the first the home page names) can be new in
    the build just shipped (a framework or polyfills upgrade changes it): its 404 is asked
    again within the same bound as the carried files'."""

    def check(self, new, late_until=10.0):
        clock = Clock()
        fetch, asked = fake_site()

        def rolling(url):
            if url.endswith("main-abc.js") and clock.t < late_until:
                asked.append(url)
                return (404, {"cache-control": STATIC_CC}, "")
            return fetch(url)
        out = []
        problems = sc.hosting_problems(rolling, SITE, new, 60.0, 5.0, clock, clock.sleep, say=out.append)
        return problems, out, clock

    def test_a_new_script_served_a_little_late_passes_saying_how_long(self):
        problems, out, clock = self.check({"chunks/main-abc.js"})
        self.assertEqual(problems, [])
        self.assertEqual(out, ["hosting: /_next/static/chunks/main-abc.js, new in this build, answered 404 at first; "
                               "asked again 2 times over 10 s: served"])

    def test_a_script_not_new_in_this_build_fails_at_once(self):
        problems, _, clock = self.check(set())
        self.assertEqual(clock.waits, [])
        self.assertEqual(problems, ["/_next/static/chunks/main-abc.js: status 404, Cache-Control "
                                    f"{STATIC_CC!r} (want {STATIC_CC!r})"])

    def test_a_new_script_still_missing_at_the_bound_fails(self):
        problems, out, _ = self.check({"chunks/main-abc.js"}, late_until=1e9)
        self.assertEqual(len(problems), 1)
        self.assertIn("status 404", problems[0])
        self.assertIn("still 404", out[0])


class NewFilesCheck(unittest.TestCase):
    """`files-check`, between the upload's two steps: every file of the new build is asked
    at the site until each answers 200 with its type and keeping, bounded; past the bound
    the step fails, before the new pages are uploaded."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        (self.tmp / ".own-static.json").write_text(json.dumps(
            {"build_id": "new", "files": ["new/_buildManifest.js", "chunks/[team]-1.js", "css/a.css"]}))

    def run_check(self, late, late_until, bound=60.0, old_answers=None):
        """`late` files answer 404 before `late_until`; `old_answers(round)` says whether the
        previous version answers a late file's request in that round (both versions in
        service, as seen Wed 12-16)."""
        clock = Clock()
        types = {"js": "text/javascript", "css": "text/css"}

        def read(url, method="GET", headers=None):
            path = urllib.parse.unquote(url[len(f"{SITE}/_next/static/"):])
            old = old_answers(clock.t) if old_answers else clock.t < late_until
            if path in late and old:
                return NOT_FOUND
            return (200, {"cache-control": STATIC_CC, "content-type": types[path.rsplit('.', 1)[1]]}, b"")
        out = []
        problems = sc.new_files_problems(read, SITE, str(self.tmp), bound, 5.0, clock, clock.sleep, say=out.append,
                                         rounds_needed=3)
        return problems, out, clock

    def test_files_served_at_once_pass_after_three_whole_rounds(self):
        problems, out, clock = self.run_check(set(), 0)
        self.assertEqual((problems, clock.waits), ([], [5.0, 5.0]))
        self.assertEqual(out, ["files: 3 files of build new answered 200 with their type and a year's immutable "
                               "keeping in 3 whole rounds in a row, 5 s apart, after 10 s (3 rounds)"])

    def test_files_served_late_pass_once_three_whole_rounds_follow(self):
        problems, out, _ = self.run_check({"chunks/[team]-1.js", "css/a.css"}, 22.0)
        self.assertEqual(problems, [])
        self.assertEqual(out, ["files: 3 files of build new answered 200 with their type and a year's immutable "
                               "keeping in 3 whole rounds in a row, 5 s apart, after 35 s (8 rounds); 2 answered 404 "
                               "in an earlier round (the new version not yet in place where asked)"])

    def test_both_versions_answering_never_passes_though_every_file_answers_200_at_times(self):
        """Review 2, F1: a file's first 200 proves only that one request reached the new
        version. With the previous version answering every other round the files answer
        200 again and again, and the check still fails at its bound."""
        problems, out, _ = self.run_check({"css/a.css"}, 0, bound=60.0,
                                          old_answers=lambda t: int(t / 5.0) % 2 == 0)
        self.assertEqual(out, ["files: build new's files did not answer 200 in 3 whole rounds in a row within 60 s "
                               "(13 rounds, at most 1 in a row): the previous version still answers where asked"])
        self.assertEqual(problems, ["/_next/static/css/a.css of build new answers 404 in the last round, after "
                                    "60 s (bound 60 s)"])

    def test_a_streak_cut_by_a_404_starts_again(self):
        # 200 in rounds 0 and 1, a 404 in round 2, then 200 on: passes at round 5.
        problems, out, clock = self.run_check({"css/a.css"}, 0, old_answers=lambda t: t == 10.0)
        self.assertEqual(problems, [])
        self.assertEqual(sum(clock.waits), 25.0)

    def test_a_file_still_missing_at_the_bound_fails(self):
        problems, out, clock = self.run_check({"css/a.css"}, 1e9, bound=30.0)
        self.assertEqual(sum(clock.waits), 30.0)
        self.assertEqual(problems, ["/_next/static/css/a.css of build new answers 404 in the last round, after "
                                    "30 s (bound 30 s)"])
        self.assertIn("did not answer 200 in 3 whole rounds in a row within 30 s (7 rounds, at most 0 in a row)",
                      out[0])

    def test_the_outcome_names_that_the_new_pages_were_not_uploaded(self):
        err = []
        with mock.patch.object(sc, "run_new_files", return_value=["x answers 404"]), \
                mock.patch.object(sc.sys, "exit", side_effect=lambda m=0: err.append(m) or (_ for _ in ()).throw(SystemExit(m))):
            with self.assertRaises(SystemExit):
                sc.main(["--site", SITE, "--api-host", API_HOST, "--new-files", str(self.tmp)])
        self.assertEqual(err, ["\nFILES CHECK FAILED: 1 problem(s); the new pages were not uploaded, so the site "
                               "keeps the live build's pages:\n  x answers 404"])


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


def scripts_answer():
    return json.loads((TESTDATA / "workers-scripts.json").read_text())["body"]


def read_for(body, status=200):
    asked = []

    def read(url, method="GET", headers=None):
        asked.append((url, method, headers))
        return status, {}, json.dumps(body).encode()
    return read, asked


class WorkerRule(unittest.TestCase):
    def test_the_worker_rule_reads_the_configuration_with_no_wait(self):
        read, asked = read_for(scripts_answer())
        with mock.patch.object(sc.time, "sleep", side_effect=AssertionError("waited")):
            problems = sc.worker_rule(SITE_HOST, DATA_HOST, read, "statbotics-site", token="t", account="acc")
        self.assertEqual(problems, [])
        self.assertEqual(asked, [("https://api.cloudflare.com/client/v4/accounts/acc/workers/scripts", "GET",
                                  {"Authorization": "Bearer t"})])

    def test_a_refusal_with_an_error_status_is_a_problem_not_a_traceback(self):
        read, _ = read_for({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]},
                           status=403)
        problems = sc.worker_rule(SITE_HOST, DATA_HOST, read, "statbotics-site", token="t", account="acc")
        self.assertEqual(problems, ["Cloudflare refused the Worker scripts list (status 403): Authentication error"])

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
        read, _ = read_for({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}],
                            "result": None})
        problems = sc.worker_rule(SITE_HOST, DATA_HOST, read, "statbotics-site", token="t", account="acc")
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


INFO = f"https://{API_HOST}/info"
HOME = f"{SITE}/"


class Clock:
    """A clock that moves only by the waits and by each read's own time."""

    def __init__(self):
        self.t = 0.0
        self.waits = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.waits.append(s)
        self.t += s


def info(commit):
    return (200, {}, json.dumps({"RELEASE_COMMIT": commit}).encode())


def home(commit):
    meta = f'<meta name="statbotics-release" content="{commit}"/>' if commit else ""
    return (200, {}, f"<html><head>{meta}</head></html>".encode())


def releasing(clock, plan):
    """A fake server and site: `plan[url]` is a list of (until_t, answer): the answer given
    while the clock is before until_t (the last holds after); an answer that is an
    exception is raised after `took` seconds of the clock, as a read that times out."""
    asked = []

    def read(url, method="GET", headers=None):
        asked.append((clock.t, url))
        for until, answer in plan[url]:
            if clock.t < until:
                break
        if isinstance(answer, tuple) and isinstance(answer[0], float):
            took, error = answer
            clock.t += took
            raise error
        return answer
    return read, asked


def no_answer(url, took=45.0):
    return (took, http_reads.NoAnswer(url, 1, ["timed out"], took))


class Commit(unittest.TestCase):
    """The commit rule waits, bounded, for the new release; a release that is not served
    within the bound still fails it. Measured: a new instance answered /info after 23.7 s
    (Tue 12-15 22:02 PT), and the home page showed the new build about a minute after the
    upload (19:22 PT)."""

    def wait(self, plan, bound=180.0, poll=5.0):
        clock = Clock()
        read, asked = releasing(clock, plan)
        out = []
        sc.commit_problems(read, SITE, API_HOST, COMMIT, bound, poll, clock, clock.sleep, say=out.append)
        return out, asked, clock

    def test_a_server_and_page_naming_the_commit_pass_at_once(self):
        out, asked, clock = self.wait({INFO: [(1e9, info(COMMIT))], HOME: [(1e9, home(COMMIT))]})
        self.assertEqual(out, [f"commit: {COMMIT[:12]} on the server after 0 s and the pages after 0 s"])
        self.assertEqual(len(asked), 2)
        self.assertEqual(clock.waits, [])

    def test_a_slow_new_instance_then_the_commit_passes(self):
        # Two reads time out (the new instance's first requests), then /info names the commit.
        plan = {INFO: [(60.0, no_answer(INFO)), (1e9, info(COMMIT))], HOME: [(1e9, home(COMMIT))]}
        out, asked, _ = self.wait(plan)
        self.assertEqual(len([u for _, u in asked if u == INFO]), 3)
        self.assertRegex(out[0], r"on the server after 10\d s and the pages after 0 s")

    def test_the_previous_build_s_page_then_the_new_one_passes(self):
        """Tue 12-15 19:22 PT: the home page named the previous release seconds after the
        upload and the new one a minute later."""
        plan = {INFO: [(1e9, info(COMMIT))], HOME: [(60.0, home(OTHER)), (1e9, home(COMMIT))]}
        out, asked, _ = self.wait(plan)
        self.assertEqual(len([u for _, u in asked if u == HOME]), 13)
        self.assertIn("the pages after 60 s", out[0])

    def test_a_page_still_naming_another_commit_after_the_bound_fails_saying_what_it_saw(self):
        plan = {INFO: [(1e9, info(COMMIT))], HOME: [(1e9, home(OTHER))]}
        with self.assertRaises(sc.NotServed) as e:
            self.wait(plan, bound=30.0)
        msg = str(e.exception)
        self.assertIn(f"{HOME}: the statbotics-release meta not {COMMIT} after 30 s (bound 30 s", msg)
        self.assertIn(f"last seen: {OTHER!r} (status 200)", msg)

    def test_a_server_that_never_answers_fails_saying_the_reads_timed_out(self):
        plan = {INFO: [(1e9, no_answer(INFO))], HOME: [(1e9, home(COMMIT))]}
        with self.assertRaises(sc.NotServed) as e:
            self.wait(plan, bound=100.0)
        msg = str(e.exception)
        self.assertIn("RELEASE_COMMIT not", msg)
        self.assertIn("with no answer); last seen: timed out", msg)
        self.assertRegex(msg, r" (\d) reads, \1 with no answer\)")
        # A read that is already under way when the bound passes ends at its own timeout.
        self.assertRegex(msg, r"after 1[0-4]\d s \(bound 100 s")

    def test_a_server_naming_another_commit_fails(self):
        plan = {INFO: [(1e9, info(OTHER))], HOME: [(1e9, home(COMMIT))]}
        with self.assertRaises(sc.NotServed) as e:
            self.wait(plan, bound=10.0)
        self.assertIn(OTHER, str(e.exception))
        self.assertIn("/info", str(e.exception))

    def test_a_page_without_the_release_meta_fails(self):
        plan = {INFO: [(1e9, info(COMMIT))], HOME: [(1e9, home(None))]}
        with self.assertRaises(sc.NotServed) as e:
            self.wait(plan, bound=10.0)
        self.assertIn("last seen: None (status 200)", str(e.exception))

    def test_without_commit_it_prints_commit_not_asked(self):
        out = []
        asked = []

        def read(url, method="GET", headers=None):
            asked.append(url)
            return (404, {}, b"")
        self.assertEqual(sc.commit_problems(read, SITE, API_HOST, None, say=out.append), [])
        self.assertEqual(out, ["commit: not asked"])
        self.assertEqual(asked, [])


class Outcome(unittest.TestCase):
    """The check's outcome is its last line and exit status, never a traceback."""

    def main(self, raises):
        err = []
        with mock.patch.object(sc, "run", side_effect=raises), \
                mock.patch.object(sc.sys, "exit", side_effect=lambda m=0: err.append(m) or (_ for _ in ()).throw(SystemExit(m))):
            with self.assertRaises(SystemExit):
                sc.main(["--site", SITE, "--api-host", API_HOST])
        return err[0]

    def test_a_read_with_no_answer_ends_in_a_named_failure(self):
        msg = self.main(http_reads.NoAnswer(INFO, 3, ["timed out"] * 3, 45))
        self.assertEqual(msg, f"\nSHIP CHECK FAILED: could not finish: {INFO}: no answer after 3 tries, "
                              "timed out each time (45 s a try)")

    def test_a_release_not_served_ends_in_a_named_failure(self):
        self.assertTrue(self.main(sc.NotServed("x")).startswith("\nSHIP CHECK FAILED: x"))

    def test_an_answer_it_cannot_read_ends_in_a_named_failure(self):
        msg = self.main(ValueError("Expecting value"))
        self.assertIn("could not finish: an answer the check cannot read (ValueError: Expecting value)", msg)


class PageWait(unittest.TestCase):
    def test_a_slow_page_is_waited_for_until_its_content_is_drawn(self):
        clock = Clock()
        states = iter(["", "", "", "drawn"])
        self.assertEqual(sc.wait_drawn(lambda js: next(states), 20, 0.5, clock, clock.sleep), "drawn")
        self.assertEqual(clock.waits, [0.5, 0.5, 0.5])

    def test_a_page_never_drawn_is_judged_at_the_bound(self):
        clock = Clock()
        self.assertIsNone(sc.wait_drawn(lambda js: None, 2, 0.5, clock, clock.sleep))
        self.assertLessEqual(clock.t, 2)

    def test_a_page_is_judged_once_drawn_and_quiet_not_after_a_fixed_wait(self):
        # The wait runs in the page (one call): drawn, then no new request for the quiet
        # time, at most the bound; the old fixed --wait always ran to its bound.
        asked = []

        def ev(js):
            asked.append(js)
            return "drawn"

        self.assertEqual(sc.wait_settled(ev, 6.0, 1.0), "drawn")
        (js,) = asked
        self.assertIn("collectorStart", js)
        self.assertIn("getEntriesByType('resource')", js)
        self.assertIn("1000", js)  # the quiet time, in ms
        self.assertIn("6000", js)  # the bound, in ms

    def test_a_page_not_drawn_within_the_settle_bound_reads_as_not_drawn(self):
        self.assertIsNone(sc.wait_settled(lambda js: "", 6.0, 1.0))
        self.assertIsNone(sc.wait_settled(lambda js: None, 6.0, 1.0))

    def test_an_empty_answer_from_the_page_is_read_as_not_yet_drawn(self):
        out = '### Result\n""\n###'
        with mock.patch.object(sc, "cli", return_value=out):
            self.assertEqual(sc.evaluate(sc.DRAWN), "")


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
