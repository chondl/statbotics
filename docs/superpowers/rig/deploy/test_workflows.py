"""Tests of the GitHub workflow files (F13.9, interfaces 5.3): GitHub itself is not needed,
the files are read as text. The step shapes are fixed by the interfaces, so the tests split
each job's steps by their indentation rather than parse YAML (the rig uses the standard
library only)."""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
LOCATION = "location-tables.yml"

REPORT_STEP = """\
      - name: Report a failed run to Sentry
        if: failure()
        run: >-
          python3 docs/superpowers/rig/deploy/sentry_report.py error
          --dsn "$(grep '^SENTRY_DSN_SERVER=' docs/superpowers/rig/deploy/ship.env | cut -d= -f2-)"
          --release "${{ github.sha }}" --title "workflow failed: ${{ github.workflow }}"
          --tag "run=${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}"
          --tag "job=${{ github.job }}"
"""


def workflow_files() -> list[str]:
    return sorted(f for f in os.listdir(WORKFLOWS) if f.endswith((".yml", ".yaml")))


def read(name: str) -> str:
    with open(os.path.join(WORKFLOWS, name)) as f:
        return f.read()


def jobs(text: str) -> dict[str, list[str]]:
    """Each job's steps, as the text of each step (its lines, blank lines left out)."""
    lines = text.splitlines()
    start = lines.index("jobs:")
    out: dict[str, list[str]] = {}
    job = None
    steps_indent = None
    for line in lines[start + 1:]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            job = m.group(1)
            out[job] = []
            steps_indent = None
            continue
        if job is None:
            continue
        if re.match(r"^    steps:\s*$", line):
            steps_indent = 6
            continue
        if steps_indent is None:
            continue
        indent = len(line) - len(line.lstrip())
        if indent == steps_indent and line.lstrip().startswith("- "):
            out[job].append(line + "\n")
        elif indent > steps_indent and out[job]:
            out[job][-1] += line + "\n"
        else:
            steps_indent = None
    return out


def step_named(steps: list[str], pattern: str) -> int:
    hits = [i for i, s in enumerate(steps) if re.search(pattern, s)]
    if len(hits) != 1:
        raise AssertionError(f"{len(hits)} steps match {pattern!r}")
    return hits[0]


class WorkflowTests(unittest.TestCase):
    def test_every_workflow_ends_with_the_step_that_reports_a_failed_run(self):
        files = workflow_files()
        self.assertIn(LOCATION, files)
        for name in files:
            found = jobs(read(name))
            self.assertTrue(found, name)
            for job, steps in found.items():
                with self.subTest(file=name, job=job):
                    self.assertTrue(steps, "no steps")
                    self.assertEqual(steps[-1], REPORT_STEP)
                    self.assertIn("uses: actions/checkout@", steps[0])

    def test_the_location_workflow_checks_in_after_checkout_and_before_the_report_step(self):
        steps = jobs(read(LOCATION))["tables"]
        self.assertIn("uses: actions/checkout@", steps[0])
        start = steps[1]
        self.assertIn("sentry_report.py checkin", start)
        self.assertIn("--status in_progress", start)
        self.assertIn("grep '^SENTRY_CRON_MONITOR=' docs/superpowers/rig/deploy/ship.env", start)
        ok = steps[-2]
        self.assertIn("sentry_report.py checkin", ok)
        self.assertIn("--status ok", ok)
        self.assertNotIn("if:", ok)  # runs only when every earlier step succeeded
        self.assertEqual(sum("sentry_report.py checkin" in s for s in steps), 2)

    def test_its_test_step_sets_prod_to_false(self):
        steps = jobs(read(LOCATION))["tables"]
        test = steps[step_named(steps, r"name: Test the remade tables")]
        self.assertRegex(test, r"\n        env:\n(          \w+: .*\n)*          PROD: \"False\"\n")

    def test_no_workflow_names_a_sentry_secret(self):
        for name in workflow_files():
            with self.subTest(file=name):
                self.assertIsNone(re.search(r"secrets\.\w*SENTRY", read(name), re.IGNORECASE))
                self.assertNotIn("SENTRY_AUTH_TOKEN", read(name))

    def test_the_step_splitter_reads_a_job(self):
        text = "on: push\njobs:\n  a:\n    runs-on: x\n    steps:\n      - uses: actions/checkout@v4\n" \
               "      - name: b\n        run: c\n\n  d:\n    steps:\n      - run: e\n"
        self.assertEqual(jobs(text), {"a": ["      - uses: actions/checkout@v4\n",
                                            "      - name: b\n        run: c\n"],
                                      "d": ["      - run: e\n"]})


if __name__ == "__main__":
    unittest.main()
