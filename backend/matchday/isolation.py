"""The rehearsal's R2 guards driven with production's names: `python -m matchday.isolation`, run
by the rig's isolation check (`docs/superpowers/rig/deploy/matchday_isolation.py`) from the code
of the release live in production, the code every rehearsal part runs (the match-day
rehearsal's design, "How isolation is proven").

The rehearsal's R2 key is the account's and reaches every R2 bucket, production's included
(the owner's decision of Tue 2026-12-22: the rehearsal asks for no new key). So isolation from
production's R2 buckets rests on two guards in the pipeline's code, not on the credential:

- the settings guard (`settings.rehearsal_problems`, applied by `--check` and at the import of
  `src.constants`): a rehearsal process given a bucket, row store address or Sentry project
  that is not the rehearsal's own does not start;
- the R2 guard (`settings.rehearsal_r2_bucket`, called by `site_store.R2Mirror`, the one place
  an R2 bucket is opened): no R2 bucket but the rehearsal's two is opened.

This module sets itself up as the rehearsal's processes are set up and shows that each guard
refuses each of production's names, and that each R2 opener (the site bucket's and the private
bucket's in `site_store`, the setup job's two) is refused before any client is made, while the
rehearsal's own bucket opens. It holds no credential (a placeholder R2 key), and it makes no
network call: boto3's client maker, socket connections and Google's storage client are replaced
by recorders, and a check fails if any connection was asked for.

    python -m matchday.isolation --gcs-bucket B --r2-bucket B --r2-private-bucket B \\
        --row-store-url U --sentry-project N

(production's names, which the rig reads from ship.env). One line per check, `<check>: refused
before any network call` or `<check>: opened, no network call` (the rehearsal's own bucket), or
`<check>: NOT REFUSED (…)`; then `matchday-r2-guards: ok` or `matchday-r2-guards: failed
(<checks>)`, exit 1.
"""
import argparse
import os
import socket
import sys
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Tuple

from matchday.names import env_values

# A plan of the form the rehearsal gives (never read here: no calendar reading is made).
PLAN = ('{"start_wall": "2027-01-05T16:00:00Z", "segments": '
        '[{"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3}]}')
PLACEHOLDER = "matchday-isolation-placeholder"


def pipeline_settings(names: Dict[str, str]) -> Dict[str, str]:
    """The rehearsal pipeline's settings that the guards read (the rig's `pipeline_settings`
    gives the deployed service the same), with a placeholder R2 key."""
    return {
        "PROD": "True", "CURRENT_SEASON": "2026", "TBA_URL": "http://stand-in.matchday.invalid/api/v3/",
        "CLOCK_PLAN": PLAN, "GCS_BUCKET": names["MATCHDAY_GCS_BUCKET"], "R2_BUCKET": names["MATCHDAY_R2_BUCKET"],
        "R2_PRIVATE_BUCKET": names["MATCHDAY_R2_PRIVATE_BUCKET"], "ROW_STORE_URL": names["MATCHDAY_ROW_STORE_URL"],
        "SENTRY_DSN": f"https://{PLACEHOLDER}@sentry.matchday.invalid/{names['MATCHDAY_SENTRY_PROJECT_ID']}",
        "R2_ACCOUNT_ID": PLACEHOLDER, "R2_ACCESS_KEY_ID": PLACEHOLDER, "R2_SECRET_ACCESS_KEY": PLACEHOLDER,
        "TBA_AUTH_KEY": PLACEHOLDER,
    }


def setup_settings(names: Dict[str, str]) -> Dict[str, str]:
    """The setup job's settings (the rig's `jobs_spec`): `CURRENT_SEASON` is its only
    rehearsal setting."""
    return {"PROD": "True", "CURRENT_SEASON": "2026", "GCS_BUCKET": names["MATCHDAY_GCS_BUCKET"],
            "R2_ACCOUNT_ID": PLACEHOLDER, "R2_ACCESS_KEY_ID": PLACEHOLDER, "R2_SECRET_ACCESS_KEY": PLACEHOLDER,
            "TBA_AUTH_KEY": PLACEHOLDER}


class Network:
    """Every way out replaced by a recorder: boto3's client maker (which records and answers a
    stand-in, so the rehearsal's own bucket can be seen to open), socket connections (refused)
    and Google's storage client (a stand-in that names its buckets)."""

    def __init__(self) -> None:
        self.clients: List[str] = []
        self.connects: List[str] = []

    def install(self) -> None:
        import boto3
        from google.cloud import storage as gcs

        def client(service: str, **kwargs: Any) -> Any:
            self.clients.append(service)
            return SimpleNamespace(meta=SimpleNamespace(events=SimpleNamespace(register=lambda *a, **k: None)))

        def connect(*args: Any, **kwargs: Any) -> None:
            self.connects.append(repr(args[1:] or args))
            raise OSError("matchday.isolation makes no network call")

        boto3.client = client
        socket.socket.connect = connect  # type: ignore[method-assign]
        socket.create_connection = connect  # type: ignore[assignment]
        gcs.Client = lambda *a, **k: SimpleNamespace(bucket=lambda name: SimpleNamespace(name=name))

    def reached(self) -> bool:
        return bool(self.connects)


def refusal(attempt: Callable[[], Any]) -> Optional[Exception]:
    """The guard's refusal of `attempt`, or None when it was not refused."""
    from src import settings

    try:
        attempt()
    except settings.BadSetting as e:
        return e
    return None


def use(environ: Dict[str, str]) -> None:
    """This process's settings become exactly `environ`'s rehearsal-relevant ones."""
    from src import settings

    for name in (*settings.REHEARSAL_SETTINGS, *settings.REHEARSAL_OWN, "PROD", "R2_ACCOUNT_ID",
                 "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "TBA_AUTH_KEY"):
        os.environ.pop(name, None)
    os.environ.update(environ)


def settings_checks(names: Dict[str, str], production: Dict[str, str]) -> List[Tuple[bool, str]]:
    """The settings guard: the pipeline's settings with one setting at production's value."""
    from src import settings

    out = []
    use(pipeline_settings(names))
    if settings.rehearsal_problems():
        return [(False, f"settings guard with the rehearsal's own settings: NOT ACCEPTED"
                        f" ({'; '.join(settings.rehearsal_problems())})")]
    for name, value in production.items():
        use(dict(pipeline_settings(names), **{name: value}))
        problems = settings.rehearsal_problems()
        refused = refusal(settings.refuse_outside_the_rehearsal)
        check = f"settings guard with {name} production's"
        if len(problems) == 1 and problems[0].startswith(name + ":") and refused is not None:
            out.append((True, f"{check}: refused before any network call"))
        else:
            out.append((False, f"{check}: NOT REFUSED ({'; '.join(problems) or 'no problem named'})"))
    return out


def openers(names: Dict[str, str]) -> Dict[str, Callable[[str], Any]]:
    """Each R2 opener, given the bucket to open, under its process's settings."""
    from matchday import setup
    from src.google import site_store

    def site(bucket: str) -> Any:
        use(dict(pipeline_settings(names), R2_BUCKET=bucket))
        site_store._r2 = None
        return site_store._backend()

    def private(bucket: str) -> Any:
        use(dict(pipeline_settings(names), R2_PRIVATE_BUCKET=bucket))
        site_store._private_r2 = None
        return site_store.private()

    def setup_site(bucket: str) -> Any:
        use(setup_settings(names))
        return setup._open(PLACEHOLDER, names["MATCHDAY_GCS_BUCKET"], bucket, names["MATCHDAY_R2_PRIVATE_BUCKET"])

    def setup_private(bucket: str) -> Any:
        use(setup_settings(names))
        return setup._open(PLACEHOLDER, names["MATCHDAY_GCS_BUCKET"], names["MATCHDAY_R2_BUCKET"], bucket)

    return {"site_store's site bucket": site, "site_store's private bucket": private,
            "the setup job's site bucket": setup_site, "the setup job's private bucket": setup_private}


def opener_checks(names: Dict[str, str], production_r2: List[str], net: Network) -> List[Tuple[bool, str]]:
    """Each R2 opener refused production's R2 buckets before any client is made, and opening the
    rehearsal's own bucket for its place."""
    from src.google import site_store

    out = []
    # The setup job opens its site bucket (the rehearsal's own here, its clients counted)
    # before its private one.
    before = {"the setup job's private bucket": site_store.R2Mirror.CLIENTS}
    own = {"site_store's site bucket": names["MATCHDAY_R2_BUCKET"],
           "site_store's private bucket": names["MATCHDAY_R2_PRIVATE_BUCKET"],
           "the setup job's site bucket": names["MATCHDAY_R2_BUCKET"],
           "the setup job's private bucket": names["MATCHDAY_R2_PRIVATE_BUCKET"]}
    for what, open_bucket in openers(names).items():
        for bucket in production_r2:
            made = len(net.clients)
            refused = refusal(lambda: open_bucket(bucket))
            check = f"R2 opener {what} with {bucket}"
            if refused is None:
                out.append((False, f"{check}: NOT REFUSED (opened)"))
            elif len(net.clients) != made + before.get(what, 0) or net.reached():
                out.append((False, f"{check}: NOT REFUSED before the network (a client was made)"))
            else:
                out.append((True, f"{check}: refused before any network call"))
        made = len(net.clients)
        refused = refusal(lambda: open_bucket(own[what]))
        check = f"R2 opener {what} with {own[what]}"
        if refused is not None or len(net.clients) == made or net.reached():
            out.append((False, f"{check}: NOT OPENED ({refused or 'no client made'})"))
        else:
            out.append((True, f"{check}: opened, no network call"))
    return out


def run(production: Dict[str, str]) -> Tuple[List[str], bool]:
    """Every check: (lines, ok)."""
    names = env_values()
    net = Network()
    net.install()
    use(pipeline_settings(names))
    import src.constants  # noqa: F401  the import every pipeline process makes, under the guard

    production_r2 = [production["R2_BUCKET"], production["R2_PRIVATE_BUCKET"]]
    results = settings_checks(names, production) + opener_checks(names, production_r2, net)
    if net.reached():
        results.append((False, f"network: NOT REFUSED (connections asked for: {', '.join(net.connects)})"))
    lines = [line for _, line in results]
    failed = [line.split(":", 1)[0] for ok, line in results if not ok]
    lines.append(f"matchday-r2-guards: failed ({'; '.join(failed)})" if failed else "matchday-r2-guards: ok")
    return lines, not failed


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.isolation", description=__doc__.splitlines()[0])
    ap.add_argument("--gcs-bucket", required=True, help="production's Google bucket")
    ap.add_argument("--r2-bucket", required=True, help="production's R2 site bucket")
    ap.add_argument("--r2-private-bucket", required=True, help="production's R2 private bucket")
    ap.add_argument("--row-store-url", required=True, help="production's row store address")
    ap.add_argument("--sentry-project", required=True, help="the project number of production's Sentry DSN")
    a = ap.parse_args(argv)
    production = {"GCS_BUCKET": a.gcs_bucket, "R2_BUCKET": a.r2_bucket, "R2_PRIVATE_BUCKET": a.r2_private_bucket,
                  "ROW_STORE_URL": a.row_store_url,
                  "SENTRY_DSN": f"https://{PLACEHOLDER}@sentry.matchday.invalid/{a.sentry_project}"}
    lines, ok = run(production)
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
