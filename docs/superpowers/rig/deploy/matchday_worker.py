#!/usr/bin/env python3
"""The match-day rehearsal's Worker (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md,
"The rehearsal Worker and its address"). Standard library only.

`make ship` deploys it beside the API Worker, from the same source at the same commit, with a
configuration this script writes from api-worker/wrangler.toml and ship.env:

  matchday_worker.py check --address A --worker W --sentry-dsn D \\
      --production-address P [--production-address P ...] --production-worker PW \\
      --production-dsn PD [--production-dsn PD ...]

refuses, before anything is built, a rehearsal address that is empty or one of production's
(the primary and legacy API addresses, the test address, the route-test address), a script name
empty or production's, and a Sentry address empty or one of production's;

  matchday_worker.py config --wrangler-toml api-worker/wrangler.toml --out FILE.json \\
      --name W --address A --release R --limits-act 0|1 --server-origin O --sentry-dsn D

writes the rehearsal Worker's configuration as JSON (wrangler reads a `.json` configuration):
the script name W, one custom domain A and no other route, the API Worker's Durable Object
classes and migrations (a script's namespaces are its own, so its row store is not
production's), and its variables TEST_ADDRESS = A, WORKER_NAME = W, RELEASE_COMMIT,
LIMITS_ACT, SERVER_ORIGIN and SENTRY_DSN, and nothing else: no copy token, so it refuses every
copy. Its secret ROW_STORE_TOKEN is set by `make matchday-token`, never here.

A Durable Object binding naming another script (`script_name`) would reach that script's row
store: a wrangler.toml with one is refused, and the configuration written has none.
"""
import argparse
import json
import os
import sys
import tomllib

# The variables the rehearsal Worker is given, all of them.
VARS = ("TEST_ADDRESS", "WORKER_NAME", "RELEASE_COMMIT", "LIMITS_ACT", "SERVER_ORIGIN", "SENTRY_DSN")
# What the API Worker's wrangler.toml holds that the rehearsal Worker keeps as it is.
KEPT = ("compatibility_date", "workers_dev", "durable_objects", "migrations", "triggers", "observability")
# What it holds that the rehearsal Worker sets for itself.
REPLACED = ("name", "main", "routes")


class Refused(Exception):
    pass


def check(address, worker, dsn, production_addresses, production_worker, production_dsns, production_script=None):
    """Every reason the rehearsal's names cannot be shipped; empty when they can.

    `production_worker` is ship.env's `API_WORKER`, which the ship passes to the API Worker as
    `WORKER_NAME`; `production_script` the script name in api-worker/wrangler.toml, which
    wrangler deploys. A Worker without `WORKER_NAME` answers every cached route 500, so the
    two must be one non-empty name before anything is built."""
    reasons = []
    if not production_worker.strip():
        reasons.append("API_WORKER is empty in ship.env (the API Worker's WORKER_NAME)")
    elif production_script is not None and production_worker.strip() != production_script:
        reasons.append(f"API_WORKER {production_worker} in ship.env is not the script name {production_script}"
                       " in api-worker/wrangler.toml (the API Worker's WORKER_NAME)")
    own = address.strip().lower()
    if not own:
        reasons.append("MATCHDAY_ADDRESS is empty in ship.env")
    elif own in {a.strip().lower() for a in production_addresses}:
        reasons.append(f"MATCHDAY_ADDRESS {address} is a production address")
    if not worker.strip():
        reasons.append("MATCHDAY_WORKER is empty in ship.env")
    elif worker.strip() == production_worker.strip():
        reasons.append(f"MATCHDAY_WORKER {worker} is the API Worker's own name")
    if not dsn.strip():
        reasons.append("SENTRY_DSN_MATCHDAY is empty in ship.env (make sentry-setup writes it)")
    elif dsn.strip() in {d.strip() for d in production_dsns}:
        reasons.append("SENTRY_DSN_MATCHDAY is a production project's address")
    return reasons


def config(wrangler_toml, name, address, release, limits_act, server_origin, sentry_dsn):
    """The rehearsal Worker's configuration, from the API Worker's wrangler.toml."""
    with open(wrangler_toml, "rb") as f:
        base = tomllib.load(f)
    unknown = sorted(set(base) - set(KEPT) - set(REPLACED))
    if unknown:
        raise Refused(f"{wrangler_toml} holds {', '.join(unknown)}, which the rehearsal Worker's "
                      "configuration does not yet decide")
    for binding in base["durable_objects"]["bindings"]:
        if "script_name" in binding:
            raise Refused(f"{wrangler_toml}: the binding {binding['name']} names the script "
                          f"{binding['script_name']}, whose Durable Objects are not its own")
    for key, value in (("--name", name), ("--address", address), ("--release", release),
                       ("--server-origin", server_origin), ("--sentry-dsn", sentry_dsn)):
        if not value:
            raise Refused(f"{key} is empty")
    if limits_act not in ("0", "1"):
        raise Refused(f"--limits-act must be 0 or 1, not {limits_act!r}")
    out = {"name": name,
           "main": os.path.join(os.path.dirname(os.path.abspath(wrangler_toml)), base["main"]),
           "routes": [{"pattern": address, "custom_domain": True}]}
    for key in KEPT:
        out[key] = base[key]
    out["vars"] = {"TEST_ADDRESS": address, "WORKER_NAME": name, "RELEASE_COMMIT": release,
                   "LIMITS_ACT": limits_act, "SERVER_ORIGIN": server_origin, "SENTRY_DSN": sentry_dsn}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("--address", required=True)
    c.add_argument("--worker", required=True)
    c.add_argument("--sentry-dsn", required=True)
    c.add_argument("--production-address", action="append", required=True)
    c.add_argument("--production-worker", required=True)
    c.add_argument("--production-dsn", action="append", required=True)
    c.add_argument("--wrangler-toml", required=True, help="the API Worker's wrangler.toml, whose name it deploys")
    g = sub.add_parser("config")
    g.add_argument("--wrangler-toml", required=True)
    g.add_argument("--out", required=True)
    for name in ("--name", "--address", "--release", "--limits-act", "--server-origin", "--sentry-dsn"):
        g.add_argument(name, required=True)
    a = ap.parse_args(argv)
    if a.command == "check":
        with open(a.wrangler_toml, "rb") as f:
            script = tomllib.load(f)["name"]
        reasons = check(a.address, a.worker, a.sentry_dsn, a.production_address, a.production_worker,
                        a.production_dsn, script)
        if reasons:
            sys.exit("ERROR: the rehearsal Worker cannot be shipped: " + "; ".join(reasons))
        return 0
    try:
        out = config(a.wrangler_toml, a.name, a.address, a.release, a.limits_act, a.server_origin, a.sentry_dsn)
    except Refused as e:
        sys.exit(f"ERROR: matchday_worker.py config: {e}")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    print(f"matchday-worker: {a.name} at {a.address}, configuration {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
