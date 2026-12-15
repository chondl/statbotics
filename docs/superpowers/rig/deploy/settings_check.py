#!/usr/bin/env python3
"""Before the roll: does the live service hold every setting it must? (F5.3, interfaces 7.2)

    settings_check.py --service NAME --region REGION --project PROJECT --backend-dir DIR

Reads the live service's setting names, read-only (`gcloud run services describe … --format=json`:
plain values and secrets alike), and compares them with `python3 -m src.settings --list service`
run in the backend (the settings the service must hold, less those the roll itself sets).
Prints `missing setting on the service: NAME` for each one missing and exits 1; else prints
`settings-check: ok (N settings)`. No value is read or printed, only names.
"""
import argparse
import json
import subprocess
import sys


def run(args, cwd=None):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"settings-check: {' '.join(args[:4])} failed (exit {p.returncode}): {p.stderr.strip()}")
    return p.stdout


def service_names(describe_json):
    """The names of every setting of the service's container, plain or from a secret."""
    containers = json.loads(describe_json)["spec"]["template"]["spec"]["containers"]
    return {e["name"] for c in containers for e in c.get("env", [])}


def required_names(backend_dir):
    out = run([sys.executable, "-m", "src.settings", "--list", "service"], cwd=backend_dir)
    return [line.strip() for line in out.splitlines() if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--service", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--backend-dir", required=True)
    a = ap.parse_args(argv)
    held = service_names(run(["gcloud", "run", "services", "describe", a.service, "--region", a.region,
                              "--project", a.project, "--format=json"]))
    needed = required_names(a.backend_dir)
    missing = [n for n in needed if n not in held]
    for n in missing:
        print(f"missing setting on the service: {n}")
    if missing:
        print(f"settings-check: the roll is refused; {a.service} lacks {len(missing)} setting(s) it must hold")
        return 1
    print(f"settings-check: ok ({len(needed)} settings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
