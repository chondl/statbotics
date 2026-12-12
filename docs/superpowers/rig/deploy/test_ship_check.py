"""Tests of the ship check's hosting checks (ship_check.hosting_problems), with a fake site."""
import unittest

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


if __name__ == "__main__":
    unittest.main()
