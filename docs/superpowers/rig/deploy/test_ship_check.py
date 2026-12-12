"""Tests of the ship check's hosting checks (ship_check.hosting_problems), with a fake site."""
import json
import unittest
import zlib

import ship_check as sc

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


if __name__ == "__main__":
    unittest.main()
