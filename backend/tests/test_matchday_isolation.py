"""`python -m matchday.isolation`, the module the rig's isolation check runs from the release's
code: with production's names every guard check refuses and the rehearsal's own buckets open,
with no credential and no network call; with the R2 guard taken out, the module fails.

Each run is a process of its own: the module replaces boto3's client maker, socket connections
and Google's storage client for its whole process. What this shows that no faster test can: the
module run as the rig runs it, with its own settings, makes every opener meet the guard.
"""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ARGS = ["--gcs-bucket", "statbotics-staging-site", "--r2-bucket", "statbotics-site",
        "--r2-private-bucket", "statbotics-private", "--row-store-url", "https://api-test-statbotics.popcornpenguins.com",
        "--sentry-project", "4512604901081088"]


def run(code):
    return subprocess.run([sys.executable, "-c", code, *ARGS], cwd=BACKEND, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin"}, timeout=120)


def test_every_guard_refuses_production_s_names_before_any_network_call():
    got = run("import sys, runpy; sys.argv[0] = 'isolation'; runpy.run_module('matchday.isolation', run_name='__main__')")
    assert got.returncode == 0, got.stdout + got.stderr
    lines = got.stdout.splitlines()
    assert lines[-1] == "matchday-r2-guards: ok"
    for setting in ("GCS_BUCKET", "R2_BUCKET", "R2_PRIVATE_BUCKET", "ROW_STORE_URL", "SENTRY_DSN"):
        assert f"settings guard with {setting} production's: refused before any network call" in lines
    openers = ("site_store's site bucket", "site_store's private bucket", "the setup job's site bucket",
               "the setup job's private bucket")
    for opener in openers:
        for bucket in ("statbotics-site", "statbotics-private"):
            assert f"R2 opener {opener} with {bucket}: refused before any network call" in lines
    assert sum(line.endswith(": opened, no network call") for line in lines) == len(openers)
    assert len(lines) == 5 + 3 * len(openers) + 1


def test_without_the_r2_guard_the_module_fails():
    got = run("import sys, runpy; from src import settings; settings.rehearsal_r2_bucket = lambda b: b;"
              " sys.argv[0] = 'isolation'; runpy.run_module('matchday.isolation', run_name='__main__')")
    assert got.returncode == 1
    lines = got.stdout.splitlines()
    assert lines[-1].startswith("matchday-r2-guards: failed (R2 opener site_store's site bucket with statbotics-site;")
    assert "R2 opener site_store's site bucket with statbotics-site: NOT REFUSED (opened)" in lines
