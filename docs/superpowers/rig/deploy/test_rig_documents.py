"""Tests of DEPLOY.md against the review lens and the Makefile (G5, F9)."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
REMOVED_TARGETS = ("mirror-env", "mirror-copy", "job-mirror-check", "row-store-timing", "idle-probes")


def read(*parts):
    with open(os.path.join(*parts)) as f:
        return f.read()


def section(markdown, number):
    """The text of the `## N.` section."""
    m = re.search(rf"^## {number}\. .*?(?=^## |\Z)", markdown, re.M | re.S)
    return m.group(0) if m else ""


def targets(makefile):
    return set(re.findall(r"^([a-zA-Z][a-zA-Z0-9_-]*):", makefile, re.M))


class DeployDocument(unittest.TestCase):
    def setUp(self):
        self.deploy = read(HERE, "DEPLOY.md")
        # The Makefile and the rehearsal's targets it includes (matchday.mk).
        self.makefile = read(HERE, "Makefile") + read(HERE, "matchday.mk")

    def test_deploy_md_section_2_s_reviewed_item_points_to_the_lens(self):
        checklist = section(self.deploy, 2)
        reviewed = [line for line in checklist.splitlines() if "**Reviewed.**" in line]
        self.assertEqual(len(reviewed), 1)
        item = checklist[checklist.index(reviewed[0]):].split("\n- [ ]")[0]
        self.assertIn("review lens", item)
        self.assertIn("../../../../CLAUDE.md#fallbacks", item)
        # The lens it points to is where the link says.
        self.assertIn("**The review lens**", read(REPO, "CLAUDE.md"))

    def test_deploy_md_names_no_removed_make_target(self):
        self.assertEqual([n for n in REMOVED_TARGETS if n in self.deploy], [])
        known = targets(self.makefile)
        named = set(re.findall(r"(?:`|^|^\$ |&& )make ([a-z][a-z0-9-]*)", self.deploy, re.M))
        self.assertIn("ship", named)
        self.assertEqual(sorted(named - known), [])

    def test_deploy_md_documents_the_api_worker_s_targets_and_steps(self):
        for name in ("row-store-fill", "replay-match-day", "row-store-token",
                     "api-worker-sentry-test", "edge-copy-check", "compare-live"):
            self.assertIn(f"make {name}", self.deploy, name)
        for step in ("api-worker-deps", "deploy-api-worker", "api-worker-check"):
            self.assertIn(f"`{step}`", section(self.deploy, 1), step)

    def test_deploy_md_documents_phase_3_s_switch_steps_and_targets(self):
        for step in ("proxy-secrets", "api-routes", "legacy-forward-check"):
            self.assertIn(f"`{step}`", section(self.deploy, 1), step)
        for name in ("legacy-forward-check", "route-flip-check", "outside-callers", "synthetic-test",
                     "synthetic-catalogue", "cutover-report", "quiet-hours"):
            self.assertTrue(f"make {name}" in self.deploy, name)
        cutover = section(self.deploy, 3)
        for words in ("API_ADDRESSES_SERVED_BY", "`statbotics-proxy`", "`statbotics-api-worker`",
                      "x-statbotics-forward-test", "deploy.sh route-test-address", "statbotics-pipeline/",
                      "15 minutes", "26 h"):
            self.assertTrue(words in cutover, words)

    def test_the_documents_of_phase_3_name_where_the_pipeline_s_own_calls_go(self):
        refresh = read(HERE, "..", "DATA-REFRESH.md")
        self.assertIn("statbotics-pipeline/<release 12>", refresh)
        self.assertIn("pays the row store's live debts", refresh)
        root = read(REPO, "CLAUDE.md")
        self.assertIn("API_ADDRESSES_SERVED_BY", root)
        self.assertIn("after 15 minutes", root)
        self.assertIn("--server-url", read(HERE, "..", "RIG.md"))

    def test_deploy_md_reads_no_service_mirror_setting(self):
        self.assertFalse("R2_MIRROR" in self.deploy, "DEPLOY.md names R2_MIRROR")

    def test_the_checklist_reads_the_month_s_sentry_use(self):
        self.assertIn("make sentry-usage", section(self.deploy, 2))


if __name__ == "__main__":
    unittest.main()
