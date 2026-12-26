"""Each part of the match-day rehearsal starts with exactly the settings the rig gives it
(docs/superpowers/rig/deploy/matchday_command.py): the rehearsal pipeline passes the image's
settings check (`python3 -m src.settings --check server`, which the image runs before gunicorn)
and its modules import; the setup job, the fill and comparison jobs, the conductor and the
stand-in import, or find every setting they read, with no other setting in the environment.

What it shows that no faster test can: the rig's specification and the backend's settings are
two programs, and only a process started with the one's output shows the other accepts it.
Three short processes, one per set of settings."""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RIG = BACKEND.parent / "docs" / "superpowers" / "rig" / "deploy"
sys.path.insert(0, str(RIG))
import matchday_command as mc  # noqa: E402
import matchday_isolation as iso  # noqa: E402

from matchday.stand_in import __main__ as stand_in_main  # noqa: E402
from src import settings  # noqa: E402

DIGEST = "us-central1-docker.pkg.dev/p/r/statbotics-api@sha256:" + "a" * 64
PLAN = ('{"start_wall":"2027-01-06T15:40:00Z","segments":[{"from":"2026-03-21T13:30:00Z",'
        '"to":"2026-03-22T04:15:00Z","rate":3}]}')


def revision():
    """Production's live revision as `settings-check` holds it: every setting the service
    must hold, plain or from a secret."""
    secret = {"TBA_AUTH_KEY", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "ROW_STORE_TOKEN"}
    values = {"PROD": "True", "GCS_BUCKET": "statbotics-staging-site", "R2_ACCOUNT_ID": "acct",
              "R2_BUCKET": "statbotics-site", "R2_PRIVATE_BUCKET": "statbotics-private",
              "SENTRY_DSN": "https://k@o1.ingest.us.sentry.io/1", "BACKEND_URL": "https://statbotics-api-x.a.run.app",
              "RELEASE_COMMIT": "c" * 40, "ROW_STORE_URL": "https://api-test-statbotics.popcornpenguins.com",
              "ROW_STORE_SEND_BUDGET_S": "15", "ROW_STORE_RECORDS": "google"}
    env = [{"name": n, "valueFrom": {"secretKeyRef": {"name": n.lower(), "key": "latest"}}} if n in secret
           else {"name": n, "value": values[n]} for n in settings.REQUIRED_SERVICE]
    return {"metadata": {"name": "statbotics-api-00001", "annotations": {"autoscaling.knative.dev/maxScale": "2"}},
            "spec": {"containerConcurrency": 80, "timeoutSeconds": 3600,
                     "containers": [{"env": env, "resources": {"limits": {"cpu": "2", "memory": "8Gi"}}}]},
            "status": {"imageDigest": DIGEST}}


def names():
    """matchday.env and ship.env's rehearsal names: the address and the DSN's project are the
    ones the pipeline's isolation guard accepts (test_matchday_rig.py holds matchday.env's copy
    of each equal to ship.env's)."""
    s = iso.read_env(iso.MATCHDAY_ENV)
    s.update({"MATCHDAY_ADDRESS": "api-matchday-statbotics.popcornpenguins.com",
              "MATCHDAY_WORKER": "statbotics-api-worker-matchday",
              "SENTRY_DSN_MATCHDAY": f"https://k@o1.ingest.us.sentry.io/{s['MATCHDAY_SENTRY_PROJECT_ID']}",
              "ROW_STORE_SEND_BUDGET_S_API_WORKER": "30"})
    return s


def config():
    cfg = {"project": "statbotics-staging", "project_number": "123456789", "region": "us-central1",
           "day": "2026-03-21", "season": 2026, "run": "2026-03-21-20270105T1600Z", "plan_text": PLAN,
           "disturbances_text": '{"seed":1}', "image": DIGEST, "release": "c" * 40,
           "recording": "gs://statbotics-matchday-inputs/recordings/2026/",
           "production_bucket": "statbotics-staging-site", "pipeline": "google",
           "stand_in_url": "https://statbotics-matchday-tba-x.a.run.app", "watcher_writes": False}
    cfg["pipeline_url"] = mc.pipeline_url(names(), cfg)
    return cfg


def environment(part):
    """Exactly the part's settings, each secret a stand-in value, and nothing of this process's
    but what finds Python."""
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "PYTHONPATH": str(BACKEND)}
    env.update(part["env"])
    env.update({name: f"value-of-{ref.split(':')[0]}" for name, ref in part["secrets"].items()})
    return env


def starts(part, code):
    done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=environment(part),
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, f"{part['name']}: {done.stdout}{done.stderr}"


def test_a_part_given_production_s_bucket_does_not_start():
    # The isolation guard refuses the rig's own specification with one setting production's.
    s, cfg, rev = names(), config(), revision()
    pipeline = mc.pipeline_spec(rev, s, cfg)
    for setting, value in (("R2_BUCKET", "statbotics-site"), ("R2_PRIVATE_BUCKET", "statbotics-private"),
                           ("GCS_BUCKET", "statbotics-staging-site")):
        part = dict(pipeline, env=dict(pipeline["env"], **{setting: value}))
        done = subprocess.run([sys.executable, "-m", "src.settings", "--check", "server"], cwd=BACKEND,
                              env=environment(part), capture_output=True, text=True, check=False)
        assert done.returncode == 1
        assert done.stdout.startswith(f"bad setting: {setting}: {value!r} is not the rehearsal's"), done.stdout


def test_each_part_starts_with_the_settings_the_rig_gives_it():
    s, cfg, rev = names(), config(), revision()
    jobs = {j["name"]: j for j in mc.jobs_spec(rev, s, cfg)["jobs"]}
    pipeline = mc.pipeline_spec(rev, s, cfg)
    # The rehearsal pipeline: the image's settings check, then its modules; the fill and the
    # comparison run as the fill job, whose settings are the pipeline's.
    assert jobs[s["MATCHDAY_FILL_JOB"]]["env"] == pipeline["env"]
    starts(pipeline, "import sys; from src.settings import main; code = main(('--check', 'server'));"
                     " import main as app, src.row_store.fill, matchday.compare; sys.exit(code)")
    # The setup job imports the pipeline's modules that read settings at their import.
    starts(jobs[s["MATCHDAY_SETUP_JOB"]], "import matchday.setup")
    # The conductor reads its settings in its run; its module imports with its own alone.
    starts(jobs[s["MATCHDAY_CONDUCTOR_JOB"]], "import matchday.conductor")
    # The stand-in reads each of its settings by name (Cloud Run sets PORT).
    stand_in = mc.stand_in_spec(rev, s, cfg)
    given = set(stand_in["env"]) | set(stand_in["secrets"]) | {"PORT"}
    assert set(stand_in_main.NAMES) <= given


def test_no_rig_module_shares_a_name_with_a_backend_module():
    # This module puts the rig's folder first on the suite's import path, so a rig script
    # named like a backend package or module would hide it from every later test.
    rig = {p.stem for p in RIG.glob("*.py")}
    backend = {p.stem for p in BACKEND.glob("*.py")} | {p.parent.name for p in BACKEND.glob("*/__init__.py")}
    assert not rig & backend
