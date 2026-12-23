#!/usr/bin/env python3
"""The match-day rehearsal's Worker (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md,
"The rehearsal Worker and its address"). Standard library only.

`make ship` deploys it beside the API Worker, from the same source at the same commit, with a
configuration this script writes from api-worker/wrangler.toml and ship.env:

  matchday_worker.py check --address A --worker W --sentry-dsn D --production-worker PW \\
      --production-dsn PD [--production-dsn PD ...] --wrangler-toml api-worker/wrangler.toml

refuses, before anything is built, a rehearsal address or script name that is not exactly the
rehearsal's own (an allow rule: `REHEARSAL_ADDRESS`, `REHEARSAL_WORKER`), a Sentry address empty
or one of production's, and an `API_WORKER` that is not wrangler.toml's script name;

  matchday_worker.py config --wrangler-toml api-worker/wrangler.toml --out FILE.json \\
      --name W --address A --release R --limits-act 0|1 --server-origin O --sentry-dsn D

writes the rehearsal Worker's configuration as JSON (wrangler reads a `.json` configuration):
the script name W, one custom domain A and no other route, the API Worker's Durable Object
classes and migrations (a script's namespaces are its own, so its row store is not
production's), and its variables TEST_ADDRESS = A, WORKER_NAME = W, RELEASE_COMMIT,
LIMITS_ACT, SERVER_ORIGIN, SENTRY_DSN and ROW_STORE_HOLDER (`none`), and nothing else: no copy
token, so it refuses every copy. Its secret ROW_STORE_TOKEN is set by `make matchday-token`, never here.

A Durable Object binding naming another script (`script_name`) would reach that script's row
store: a wrangler.toml with one is refused, and the configuration written has none.
"""
import argparse
import json
import os
import re
import sys

# The variables the rehearsal Worker is given, all of them.
VARS = ("TEST_ADDRESS", "WORKER_NAME", "RELEASE_COMMIT", "LIMITS_ACT", "SERVER_ORIGIN", "SENTRY_DSN",
        "ROW_STORE_HOLDER")
# The row store's holder check (api-worker/src/row_store/holder.ts): `none`, as production's,
# while the rehearsal's pipeline is the tick, which sends no holder number.
ROW_STORE_HOLDER = "none"
# What the API Worker's wrangler.toml holds that the rehearsal Worker keeps as it is.
KEPT = ("compatibility_date", "workers_dev", "durable_objects", "migrations", "triggers", "observability")
# What it holds that the rehearsal Worker sets for itself.
REPLACED = ("name", "main", "routes")
# The rehearsal's own script name and address, and nothing else, are accepted: wrangler deploys
# a custom domain over an existing one, and a script over an existing one, without asking when
# its output is not a terminal (as in `make ship`), so a name that is not exactly the
# rehearsal's could take over a production host or script.
REHEARSAL_WORKER = "statbotics-api-worker-matchday"
REHEARSAL_ADDRESS = "api-matchday-statbotics.popcornpenguins.com"


class Refused(Exception):
    pass


def check(address, worker, dsn, production_dsns, production_worker, production_script):
    """Every reason the rehearsal's names cannot be shipped; empty when they can.

    `address` and `worker` must be exactly the rehearsal's own (`REHEARSAL_ADDRESS`,
    `REHEARSAL_WORKER`). `production_worker` is ship.env's `API_WORKER`, which the ship passes
    to the API Worker as `WORKER_NAME`; `production_script` the script name in
    api-worker/wrangler.toml, which wrangler deploys. A Worker without `WORKER_NAME` answers
    every cached route 500, so the two must be one non-empty name before anything is built."""
    reasons = []
    if not production_worker.strip():
        reasons.append("API_WORKER is empty in ship.env (the API Worker's WORKER_NAME)")
    elif production_worker.strip() != production_script:
        reasons.append(f"API_WORKER {production_worker} in ship.env is not the script name {production_script}"
                       " in api-worker/wrangler.toml (the API Worker's WORKER_NAME)")
    if address != REHEARSAL_ADDRESS:
        reasons.append(f"MATCHDAY_ADDRESS {address!r} in ship.env is not the rehearsal's own address {REHEARSAL_ADDRESS}")
    if worker != REHEARSAL_WORKER:
        reasons.append(f"MATCHDAY_WORKER {worker!r} in ship.env is not the rehearsal's own script {REHEARSAL_WORKER}")
    if not dsn.strip():
        reasons.append("SENTRY_DSN_MATCHDAY is empty in ship.env (make sentry-setup writes it)")
    elif dsn.strip() in {d.strip() for d in production_dsns}:
        reasons.append("SENTRY_DSN_MATCHDAY is a production project's address")
    return reasons


_TABLE = re.compile(r"^(\[\[?)([A-Za-z_.]+)(\]\]?)$")
_PAIR = re.compile(r'^([A-Za-z_]+)\s*=\s*(.+)$')


def _value(text, where):
    """One value of the forms wrangler.toml uses: a string, true or false, a list of strings."""
    text = text.strip()
    if re.fullmatch(r'"[^"\\]*"', text):
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    if re.fullmatch(r'\[\s*("[^"\\]*"\s*(,\s*"[^"\\]*"\s*)*,?)?\s*\]', text):
        return re.findall(r'"([^"\\]*)"', text)
    raise Refused(f"{where}: a value of a form this reader does not take: {text!r}")


def read_wrangler_toml(path):
    """api-worker/wrangler.toml, read without tomllib (the ship's python3 may predate it): the
    top-level pairs, `[table]` and `[[array of tables]]` headers with dotted names, pairs of
    strings, booleans and lists of strings, and the multi-line `routes` list, which the
    rehearsal replaces and so is skipped whole. Anything else is refused naming its line."""
    out, here = {}, None
    lines = open(path).read().splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].split("#", 1)[0].strip() if not lines[i].lstrip().startswith("#") else ""
        where = f"{path}:{i + 1}"
        i += 1
        if not line:
            continue
        m = _TABLE.match(line)
        if m:
            parts = m.group(2).split(".")
            node = out
            for p in parts[:-1]:
                node = node.setdefault(p, {})
            if m.group(1) == "[[":
                here = {}
                node.setdefault(parts[-1], []).append(here)
            else:
                here = node.setdefault(parts[-1], {})
            continue
        m = _PAIR.match(line)
        if m is None:
            raise Refused(f"{where}: a line this reader does not take: {line!r}")
        key, raw = m.group(1), m.group(2).strip()
        if here is None and key == "routes" and raw == "[":
            while i < len(lines) and lines[i].strip() != "]":
                i += 1
            i += 1
            out["routes"] = "replaced"
            continue
        (out if here is None else here)[key] = _value(raw, f"{where}: {key}")
    return out


def config(wrangler_toml, name, address, release, limits_act, server_origin, sentry_dsn):
    """The rehearsal Worker's configuration, from the API Worker's wrangler.toml."""
    if name != REHEARSAL_WORKER or address != REHEARSAL_ADDRESS:
        raise Refused(f"--name {name!r} and --address {address!r} must be the rehearsal's own,"
                      f" {REHEARSAL_WORKER} and {REHEARSAL_ADDRESS}")
    base = read_wrangler_toml(wrangler_toml)
    unknown = sorted(set(base) - set(KEPT) - set(REPLACED))
    if unknown:
        raise Refused(f"{wrangler_toml} holds {', '.join(unknown)}, which the rehearsal Worker's "
                      "configuration does not yet decide")
    for binding in base["durable_objects"]["bindings"]:
        if "script_name" in binding:
            raise Refused(f"{wrangler_toml}: the binding {binding['name']} names the script "
                          f"{binding['script_name']}, whose Durable Objects are not its own")
    for key, value in (("--release", release), ("--server-origin", server_origin), ("--sentry-dsn", sentry_dsn)):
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
                   "LIMITS_ACT": limits_act, "SERVER_ORIGIN": server_origin, "SENTRY_DSN": sentry_dsn,
                   "ROW_STORE_HOLDER": ROW_STORE_HOLDER}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("--address", required=True)
    c.add_argument("--worker", required=True)
    c.add_argument("--sentry-dsn", required=True)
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
        try:
            script = read_wrangler_toml(a.wrangler_toml)["name"]
        except Refused as e:
            sys.exit(f"ERROR: matchday_worker.py check: {e}")
        reasons = check(a.address, a.worker, a.sentry_dsn, a.production_dsn, a.production_worker, script)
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
