#!/usr/bin/env python3
"""Export the API's proxy Worker's exceptions to Sentry (F13.8; make proxy-logs-export).

An exception in the Worker `statbotics-proxy` reaches Sentry through Cloudflare's own export
of Worker logs; a request that does not throw sends nothing. This script

  * creates, or corrects, the log destination `statbotics-sentry-logs`: Sentry's log
    address of the server project, from `SENTRY_DSN_SERVER` in the rig settings file;
  * turns on the Worker's logs with that destination and its invocation logs (one line per
    request) off, so that only exceptions and the code's own console lines (it has none) are
    exported, by changing only the Worker's `observability` setting (its code, routes,
    bindings and other settings stay as they are). Cloudflare adds defaults of its own to
    the setting; only the values this script sets are compared.

An upload of the Worker's script resets the setting, so `deploy.sh` runs this script after
each upload.

It prints `found`, `created` or `changed` per item and `proxy-logs: ok`, or exits 1 naming
what Cloudflare refused. Run it again after a refusal: it only changes what still differs.
Needs `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` (with Workers Observability and Workers Scripts
write) and `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` in the environment, or with `--account
legacy` the legacy account's `CLOUDFLARE_API_TOKEN` (the same permissions) and
`CLOUDFLARE_ACCOUNT_ID`, for that account's proxy; the token is never printed. Standard
library only.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ship.env")
API = "https://api.cloudflare.com/client/v4/accounts/{account}/workers/"
SCRIPT = "statbotics-proxy"
DESTINATION = "statbotics-sentry-logs"
TIMEOUT_S = 30
# Each account's variables: the primary account's (the default) and the legacy account's,
# whose proxy exports its exceptions to the same Sentry project (phase 2: its failing copies).
ACCOUNTS = {
    "primary": ("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"),
    "legacy": ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"),
}
ENV = ACCOUNTS["primary"]


class Refused(Exception):
    pass


class Cloudflare:
    def __init__(self, token: str, account: str, opener, timeout_s: float = TIMEOUT_S):
        self.base = API.format(account=account)
        self.token = token
        self.opener = opener
        self.timeout_s = timeout_s

    def call(self, what: str, method: str, path: str, body=None):
        """The answer's `result`; raises Refused naming `what` on any refusal."""
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json",
                                              "User-Agent": "statbotics-rig/proxy-logs"})
        try:
            with self.opener(req, timeout=self.timeout_s) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        answer = json.loads(raw) if raw.strip().startswith(b"{") else {}
        if status >= 300 or answer.get("success") is not True:
            errors = answer.get("errors") or [{"message": raw.decode("utf-8", "replace")[:200]}]
            reason = "; ".join(str(e.get("message")) for e in errors)
            raise Refused(f"{what}: refused ({status}: {reason})")
        return answer["result"]


def sentry_log_address(dsn: str) -> tuple[str, dict]:
    """Sentry's OTLP log address and header for a DSN `https://KEY@HOST/PROJECT`."""
    u = urllib.parse.urlsplit(dsn)
    if not (u.scheme == "https" and u.username and u.hostname and u.path.strip("/").isdigit()):
        sys.exit("proxy-logs: SENTRY_DSN_SERVER is not a Sentry DSN")
    url = f"https://{u.hostname}/api/{u.path.strip('/')}/integration/otlp/v1/logs"
    return url, {"x-sentry-auth": f"sentry sentry_key={u.username}"}


def read_dsn(path: str) -> str:
    with open(path) as f:
        values = [l.strip().split("=", 1)[1] for l in f if l.startswith("SENTRY_DSN_SERVER=")]
    if len(values) != 1 or not values[0]:
        sys.exit(f"proxy-logs: SENTRY_DSN_SERVER is empty in {path} (make sentry-setup writes it)")
    return values[0]


def wanted_observability(current: dict | None) -> dict:
    """The Worker's observability setting with its exceptions, and only those, exported to
    DESTINATION: invocation logs (a line per request) off, and both sampling rates 1, since
    sampling picks requests and a rate under 1 would drop exceptions. Every other value is
    kept (`redact_query_string` and `traces` among them)."""
    obs = dict(current or {})
    obs["enabled"] = True
    obs["head_sampling_rate"] = 1
    logs = dict(obs["logs"] if obs.get("logs") else {})
    logs["enabled"] = True
    logs["invocation_logs"] = False
    logs["head_sampling_rate"] = 1
    logs["destinations"] = sorted(set(logs["destinations"] if logs.get("destinations") else []) | {DESTINATION})
    obs["logs"] = logs
    return obs


def kept(answer, wanted) -> bool:
    """Whether Cloudflare's answer holds every value of `wanted`. Keys Cloudflare adds of its
    own (its defaults, such as `traces` and `logs.persist`, seen Tue 12-15) do not count."""
    if isinstance(wanted, dict):
        return isinstance(answer, dict) and all(k in answer and kept(answer[k], v) for k, v in wanted.items())
    return answer == wanted


def export(cf: Cloudflare, dsn: str, say) -> None:
    url, headers = sentry_log_address(dsn)
    config = {"type": "logpush", "logpushDataset": "opentelemetry-logs", "url": url, "headers": headers}
    what = f"destination {DESTINATION}"
    listed = [d for d in cf.call(what, "GET", "observability/destinations") if d["name"] == DESTINATION]
    if not listed:
        cf.call(what, "POST", "observability/destinations",
                {"name": DESTINATION, "enabled": True, "configuration": config})
        say(f"{what}: created")
    elif listed[0]["enabled"] is not True or listed[0]["configuration"]["url"] != url:
        cf.call(what, "PATCH", f"observability/destinations/{listed[0]['slug']}",
                {"enabled": True, "configuration": config})
        say(f"{what}: changed")
    else:
        say(f"{what}: found")

    what = f"{SCRIPT} log export"
    settings = cf.call(what, "GET", f"scripts/{SCRIPT}/script-settings")
    want = wanted_observability(settings["observability"])
    if kept(settings["observability"], want):
        say(f"{what}: found")
        return
    after = cf.call(what, "PATCH", f"scripts/{SCRIPT}/script-settings", {"observability": want})
    if not kept(after["observability"], want):
        raise Refused(f"{what}: refused (Cloudflare kept {json.dumps(after['observability'])})")
    say(f"{what}: changed")


def prove(cf: Cloudflare, dsn: str, say) -> None:
    """Proves the token may write the account's log destination, the one permission an
    upload does not prove, without changing what any Worker does: the destination is written
    with the values it holds (created, unused by any Worker, when there is none yet). Its
    Workers Scripts write, which the script's log setting needs, is the upload's own."""
    url, headers = sentry_log_address(dsn)
    config = {"type": "logpush", "logpushDataset": "opentelemetry-logs", "url": url, "headers": headers}
    what = f"destination {DESTINATION}"
    listed = [d for d in cf.call(what, "GET", "observability/destinations") if d["name"] == DESTINATION]
    if not listed:
        cf.call(what, "POST", "observability/destinations", {"name": DESTINATION, "enabled": True, "configuration": config})
        say(f"{what}: created")
        return
    d = listed[0]
    if d["configuration"]["url"] != url:
        # Another address there: writing ours would change where the logs go.
        raise Refused(f"{what}: holds another address; run make proxy-logs-export to correct it")
    cf.call(what, "PATCH", f"observability/destinations/{d['slug']}", {"enabled": d["enabled"], "configuration": config})
    say(f"{what}: written as it was")


def main(argv=None, *, opener=urllib.request.urlopen, environ=os.environ, out=sys.stdout) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--settings", default=SETTINGS, help=argparse.SUPPRESS)
    ap.add_argument("--account", choices=sorted(ACCOUNTS), default="primary",
                    help="whose proxy: the primary account's (default) or the legacy account's")
    ap.add_argument("--prove", action="store_true",
                    help="only prove the token may write the log destination, changing no Worker (the ship's preflight)")
    args = ap.parse_args(argv)
    token_var, account_var = ACCOUNTS[args.account]
    missing = [n for n in (token_var, account_var) if n not in environ or not environ[n]]
    if missing:
        sys.exit(f"proxy-logs: missing environment variable {', '.join(missing)}")
    token = environ[token_var]
    dsn = read_dsn(args.settings)

    def say(line: str) -> None:
        out.write(line.replace(token, "[removed]") + "\n")

    cf = Cloudflare(token, environ[account_var], opener)
    try:
        (prove if args.prove else export)(cf, dsn, say)
    except Refused as e:
        say(str(e))
        say(f"proxy-logs: failed ({args.account} account, {token_var}): the token needs Workers Observability"
            " and Workers Scripts write (an owner setting in Cloudflare's dashboard), or Cloudflare refused the"
            " value above")
        sys.exit(1)
    say("proxy-logs: permission proven" if args.prove else "proxy-logs: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
