#!/usr/bin/env python3
"""Set Sentry up for the mirror, and read it (F13.7, F13.10; interfaces 7.3, 7.4).

  sentry_setup.py setup [--failure-check-url URL]   make sentry-setup
  sentry_setup.py usage                             make sentry-usage
  sentry_setup.py recent [--minutes N]              make sentry-recent
  sentry_setup.py recent-logs [--minutes N]         make sentry-recent-logs
  sentry_setup.py logs-arrived --mark M --expect N  (inside make sentry-test)
  sentry_setup.py runs [--hours N]                  make runs
  sentry_setup.py api-latency [--hours N|--days N]  make api-latency [HOURS=N|DAYS=N]
  sentry_setup.py copy-differences [--hours N]      make copy-differences [HOURS=N]
  sentry_setup.py limits-table [--hours N]          make limits-table [HOURS=N]
  sentry_setup.py cutover-report --at ISO [--before-hours N] [--after-hours N]
                  [--min-requests N] [--min-sample N]   make cutover-report AT=…
  sentry_setup.py quiet-hours --window HH-HH [--days N]   make quiet-hours [DAYS=N]
  sentry_setup.py figures-mismatch [--days N]       make figures-mismatch [DAYS=N]
  sentry_setup.py open --failure-check-url URL      make sentry-open
  sentry_setup.py archive-tests                     (inside make sentry-test)

`setup` creates what is absent and corrects what differs, and changes nothing else:

  * the projects `SENTRY_PROJECT_SERVER` (platform python) and `SENTRY_PROJECT_PAGES`
    (javascript), each set not to store visitors' network addresses and with spike
    protection on; on the pages project the inbound filters for web crawlers, browser
    extensions and old browsers on, and those for script files that could not load
    (`chunk-load-error`) and React's hydration errors off;
  * the cron monitor `SENTRY_CRON_MONITOR` in the server project, on the location
    workflow's schedule (Mondays 14:17 UTC), margin and longest run 30 minutes;
  * the uptime monitor (a detector) on the failure check, only when the failure check
    answers 200 or 503: every 5 minutes, 30 s timeout, alert after 2 failures in a row,
    recovery after 1;
  * one alert (a workflow) mailing the organisation's one member on a new issue in either
    project and on either monitor;
  * the match-day rehearsal's project `MATCHDAY_SENTRY_PROJECT` (matchday.env; platform
    python, network addresses not stored, spike protection on), in no alert and in no read
    of the mirror's projects;
  * the three DSNs written into the rig settings file (`ship.env`): `SENTRY_DSN_SERVER`,
    `SENTRY_DSN_PAGES`, `SENTRY_DSN_MATCHDAY`;
  * every unresolved test report (tag `kind` `test`) archived for good.

`open` answers "is anything wrong now?" (the issue hygiene design,
docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md): it archives test reports,
resolves each alert of the failure check (tag `reason`) whose source the failure check no
longer names, and lists every other unresolved issue: id, project, events, first seen and
age, last seen, the latest event's release, title. `archive-tests` archives test reports.

It prints one line per item, `found`, `created`, `changed (…)`, `not created (…)` or
`refused (…)`, and exits 1 naming every item Sentry refused. Run it again after a refusal:
it only changes what still differs.

The organisation holds projects other than the mirror's (penguinslicer, Wed 12-16). Every
read but `usage` names the mirror's two projects, `SENTRY_PROJECT_SERVER` and
`SENTRY_PROJECT_PAGES` (by id, from `organizations/{org}/projects/`), so no other project's
issue, event or log line is listed, counted or changed; a missing one stops the read naming
it. `usage` reads the whole organisation, because the free plan's limit is shared.

`usage` prints the billing month's accepted errors of the mirror's two projects and their
sum, of the free plan's 5,000, then any other project's, named as not the mirror's, and the
organisation's total, which is what the limit counts.
`recent` prints the issues seen in the last N minutes: last seen, project, release, title.
`recent-logs` prints the log lines of the last N minutes: time, project,
level, source, message. `logs-arrived` reads until N log lines whose message holds M are
readable (Sentry makes a line readable about a minute after accepting it), up to 5 minutes,
and exits 1 when fewer arrived. `runs` prints the server's run lines of the last N hours as a
table per source: finish lines read, ended ok, failed and stopped, the slowest and the last;
then the runs skipped as busy (the run lines design,
docs/superpowers/specs/2026-12-15-pipeline-run-lines-design.md). `api-latency` prints the API
latency lines of the last N hours: per route family and for the public API together, requests,
median, 90th and 99th percentile, maximum and 5xx and 429 shares, read from the summary lines'
summed buckets, then the same by state, each row once per part, the server's (`server`) and the
API Worker's (`api-worker`) side by side; the slowest requests; the stalls; the five-minute
intervals with no summary line from any server instance (the API latency lines design,
docs/superpowers/specs/2026-12-15-api-latency-lines-design.md). The stalls and the gaps are read
from the server's lines only, so the API Worker's lines never fill a gap of the server's.
`copy-differences` prints the copy comparison of phase 2 (8.5): the copy-summary lines summed per
API address (copies, equal, equal under ties, differ, the server's answer changed, failed), then
the copy-difference lines grouped by route family and JSON pointer, each list index as `*`, the
largest group first with its newest line; when more lines were written than it reads, it says so.
`limits-table` prints the API Worker's client-limits lines (8.4) of the last N
hours, one row per client nearest a limit first (the larger of its most requests in flight over
the cap of 4 and its most in a minute over the budget of 600), with its requests and how many
would have waited or been refused; the lines hold no address.
`figures-mismatch` prints the pages' note `season-figures-mismatch` of the last N days (7), by
Pacific day: the browsers that sent one (one a browser a UTC day, in the reporting share), the
pairs of two publishes they met (each line's `mismatches`, every pair since that browser's
previous line), the wait for the read again (`waited_ms`: median, 90th percentile, maximum) and
the lines whose visitor saw the status line (the season-file design's Choice 3).
`api-latency` also prints the API Worker's lines by size and address (phase 3).
`cutover-report` (phase 3, interfaces 16.7) prints, per route family and size, three blocks:
the server's summary lines over the `--before-hours` before `--at` (its lines carry no size, so
its block holds every size), the API Worker's lines from copies (the two API addresses) over
the same hours, and its lines from the API addresses after `--at`; each with requests, median,
90th and 99th percentile, maximum, 4xx, 5xx and cache hit shares, and for the API Worker's a
verdict: `too few` under `--min-sample` requests, else its 99th percentile against 2 s
(ordinary) or 5 s (bulk) and its 4xx and 5xx shares against the server's over like hours (the
copies against the server's block; the block after against the server's lines in the bake's
hours of the day the period after covers, the row `like`), `above` only past one request in
`--min-sample` and with the server's block at the minimum sample too. The passed-through
paths (`server_path`) are printed apart, outside the verdicts; the synthetic test's lines,
and every line of the hours of its runs, are left out of the bake's blocks and those hours
named. Then each user agent of the client-limits lines with at least `--min-requests` a day
before, its requests an hour in like hours and after, and `fell to none` only where its like
hours made at least FELL_MIN requests expected after; then the refused request forms after
`--at` that no refused line of the bake holds. `quiet-hours` prints the server's public API requests per Pacific hour over
`--days`, a day on average, then the quietest window as long as `--window` (the synthetic
test's window, a stated setting), its requests an hour beside the most the run asks, then
whether `--window` holds (`_window_verdict`: not when its mean daily difference from the
quietest is over the noise of the mean, or its latest whole day's is past the earlier days'
by more than LATEST_DAY_DEVIATIONS standard deviations, or fewer than 2 whole days were
read), and when it does not, the command exits 1.

Sentry's interface is `SENTRY_HOST`/api/0/, organisation `SENTRY_ORG`, both from the rig
settings file. The token is `SENTRY_AUTH_TOKEN` from the environment; it is never printed
or written, and never sent anywhere but Sentry. Standard library only.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import time
from datetime import datetime, timedelta, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ship.env")
MATCHDAY_SETTINGS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..",
                                                 "backend", "matchday", "matchday.env"))
NEEDED = ("SENTRY_ORG", "SENTRY_HOST", "SENTRY_PROJECT_SERVER", "SENTRY_PROJECT_PAGES",
          "SENTRY_CRON_MONITOR")
MONTHLY_ERRORS = 5000
TIMEOUT_S = 30
USER_AGENT = "statbotics-rig/sentry-setup"
PACIFIC = ZoneInfo("America/Los_Angeles")

PAGES_FILTERS = ("web-crawlers", "browser-extensions", "legacy-browsers")
# Sentry's missing-chunk filter and hydration filter (React's hydration errors) start on
# in a new javascript project, and are project options, not entries of filters/.
# Both stay off in the pages project: each such report is a fault of a page (the issue
# hygiene design, "Reports from outside the mirror").
PAGES_OFF_OPTIONS = ("filters:chunk-load-error", "filters:react-hydration-errors")
# legacy-browsers is set by its sub-filters, not `active` (Sentry's documentation). The list
# is the one a new javascript project starts with, in Sentry's order (seen Tue 12-15).
LEGACY_BROWSERS = ["android", "chrome", "edge", "firefox", "ie", "opera", "opera_mini", "safari"]
CRON_CONFIG = {"schedule_type": "crontab", "schedule": "17 14 * * 1", "checkin_margin": 30,
               "max_runtime": 30, "timezone": "UTC"}
UPTIME_NAME = "statbotics failure check"
UPTIME_INTERVAL_S = 300
UPTIME_TIMEOUT_MS = 30000
UPTIME_DOWN_AFTER = 2
UPTIME_UP_AFTER = 1
WORKFLOW_NAME = "statbotics: mail on a new issue or a monitor"
WORKFLOW_TRIGGERS = ("first_seen_event", "regression_event", "reappeared_event")


class Sentry:
    """Sentry's interface: `call` answers (status, parsed body); it never raises on a status."""

    def __init__(self, host: str, token: str, opener, timeout_s: float = TIMEOUT_S):
        self.base = host.rstrip("/") + "/api/0/"
        self.token = token
        self.opener = opener
        self.timeout_s = timeout_s

    def call(self, method: str, path: str, body=None, query: dict | None = None):
        url = self.base + path + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/json",
            "Content-Type": "application/json", "User-Agent": USER_AGENT})
        return status_and_body(self.opener, req, self.timeout_s)


def status_and_body(opener, req, timeout_s):
    try:
        with opener(req, timeout=timeout_s) as resp:
            answer = (resp.status, resp.headers, resp.read())
    except urllib.error.HTTPError as e:
        answer = (e.code, e.headers, e.read())
    status, headers, raw = answer
    ctype = headers.get("content-type") or ""
    if raw and "json" in ctype:
        return status, json.loads(raw)
    return status, raw.decode("utf-8", "replace")[:200]


def read_settings(path: str) -> dict[str, str]:
    values = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                values[name] = value
    missing = [n for n in NEEDED if not values.get(n)]
    if missing:
        sys.exit(f"sentry-setup: missing setting {', '.join(missing)} in {path}")
    return values


def read_matchday_project(path: str) -> str:
    """The match-day rehearsal's Sentry project, `MATCHDAY_SENTRY_PROJECT` of matchday.env."""
    with open(path) as f:
        found = [l.strip().split("=", 1)[1] for l in f if l.startswith("MATCHDAY_SENTRY_PROJECT=")]
    if len(found) != 1 or not found[0]:
        sys.exit(f"sentry-setup: {path} has no one MATCHDAY_SENTRY_PROJECT")
    return found[0]


def write_setting(path: str, name: str, value: str) -> bool:
    """Set `NAME=value` in the rig settings file; True when the file changed."""
    with open(path) as f:
        lines = f.read().splitlines(keepends=True)
    hits = [i for i, l in enumerate(lines) if l.startswith(name + "=")]
    if len(hits) != 1:
        sys.exit(f"sentry-setup: {path} has {len(hits)} lines for {name}, expected one")
    new = f"{name}={value}\n"
    if lines[hits[0]] == new:
        return False
    lines[hits[0]] = new
    with open(path, "w") as f:
        f.writelines(lines)
    return True


def detail(status: int, body) -> str:
    """Sentry's reason for a refusal, short: its `detail`, else its field errors."""
    if isinstance(body, dict) and "detail" in body:
        text = str(body["detail"])
    elif isinstance(body, dict):
        text = "; ".join(f"{k}: {' '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in body.items())
    else:
        text = str(body).strip() or "no reason given"
    return f"{status}: {text[:200]}"


class Report:
    def __init__(self, out, token: str):
        self.out = out
        self.token = token
        self.refused: list[str] = []

    def say(self, line: str) -> None:
        self.out.write(line.replace(self.token, "[removed]") + "\n")

    def item(self, name: str, outcome: str) -> None:
        self.say(f"{name}: {outcome}")

    def refuse(self, name: str, status: int, body) -> None:
        self.refused.append(name)
        self.item(name, f"refused ({detail(status, body)})")


class Setup:
    def __init__(self, api: Sentry, settings: dict, settings_path: str, report: Report, opener):
        self.api = api
        self.s = settings
        self.path = settings_path
        self.r = report
        self.opener = opener
        self.org = settings["SENTRY_ORG"]

    def need(self, path: str):
        """A read the setup cannot go on without: its body, or exit naming it."""
        status, body = self.api.call("GET", path)
        if status != 200:
            sys.exit(f"sentry-setup: GET {path} answered {detail(status, body)}".replace(self.api.token, "[removed]"))
        return body

    def write(self, name: str, method: str, path: str, body, ok=(200, 201, 202, 204)):
        """A change: its answer's body, or None after recording the refusal."""
        status, answer = self.api.call(method, path, body)
        if status not in ok:
            self.r.refuse(name, status, answer)
            return None
        return answer if answer != "" else {}

    def run(self, failure_check_url: str | None) -> None:
        org = self.need(f"organizations/{self.org}/")
        if len(org["teams"]) != 1:
            sys.exit(f"sentry-setup: the organisation has {len(org['teams'])} teams, expected one")
        team = org["teams"][0]["slug"]
        server = self.project(self.s["SENTRY_PROJECT_SERVER"], "python", team, filters=())
        pages = self.project(self.s["SENTRY_PROJECT_PAGES"], "javascript", team, filters=PAGES_FILTERS)
        # The match-day rehearsal's own project (its pipeline's and its Worker's errors and
        # lines), so a rehearsal never counts against the pipeline's per-process caps or opens
        # an issue in production's list. It is in no read of the mirror's projects. Its errors
        # do count toward the organisation's monthly error limit, which every project shares.
        self.project(self.s["MATCHDAY_SENTRY_PROJECT"], "python", team, filters=())
        if server is None:
            for item in (f"cron monitor {self.s['SENTRY_CRON_MONITOR']}", "uptime monitor", "alerts"):
                self.r.item(item, f"not made (no project {self.s['SENTRY_PROJECT_SERVER']})")
            return
        self.cron(server)
        self.uptime(server, failure_check_url)
        self.alerts(server, pages)
        mirror = Mirror(self.org, [str(p["id"]) for p in (server, pages) if p is not None])
        if archive_tests(self.api, mirror, self.r, prefix="test reports: ") == 0:
            self.r.item("test reports", "none open")

    # -- projects ---------------------------------------------------------------------
    def project(self, slug: str, platform: str, team: str, filters: tuple):
        name = f"project {slug}"
        status, p = self.api.call("GET", f"projects/{self.org}/{slug}/")
        created = status == 404
        if created:
            if self.write(name, "POST", f"teams/{self.org}/{team}/projects/",
                          {"name": slug, "slug": slug, "platform": platform,
                           # No default alert rule: the one alert is the workflow below.
                           "default_rules": False}) is None:
                return None
            self.r.item(name, "created")
            p = self.need(f"projects/{self.org}/{slug}/")
        elif status != 200:
            self.r.refuse(name, status, p)
            return None
        want = {"platform": platform, "scrubIPAddresses": True}
        diff = {k: v for k, v in want.items() if p[k] != v}
        if diff:
            if self.write(name, "PUT", f"projects/{self.org}/{slug}/", diff) is not None:
                self.r.item(name, f"changed ({', '.join(diff)})")
        elif not created:
            self.r.item(name, "found")
        self.spike_protection(slug, p)
        if filters:
            self.inbound_filters(slug, filters)
            self.options_off(slug, p, PAGES_OFF_OPTIONS)
        self.dsn(slug, p)
        return p

    def options_off(self, slug: str, p: dict, names: tuple) -> None:
        """Each option in `names` set False; Sentry merges the options a PUT names into the
        project's others (seen Wed 12-16, after-filters-off-project-pages.json)."""
        on = [n for n in names if p["options"].get(n) is not False]
        for n in names:
            if n not in on:
                self.r.item(f"filter {n.split(':', 1)[1]} {slug}", "found (off)")
        if not on:
            return
        if self.write(f"filters {', '.join(on)} {slug}", "PUT", f"projects/{self.org}/{slug}/",
                      {"options": {n: False for n in on}}) is not None:
            for n in on:
                self.r.item(f"filter {n.split(':', 1)[1]} {slug}", "changed (off)")

    def spike_protection(self, slug: str, p: dict) -> None:
        name = f"spike protection {slug}"
        if p["options"]["quotas:spike-protection-disabled"] is not True:
            self.r.item(name, "found")
            return
        if self.write(name, "POST", f"organizations/{self.org}/spike-protections/", {"projects": [slug]}) is not None:
            self.r.item(name, "changed (on)")

    def inbound_filters(self, slug: str, wanted: tuple) -> None:
        listed = {f["id"]: f for f in self.need(f"projects/{self.org}/{slug}/filters/")}
        for fid in wanted:
            name = f"filter {fid} {slug}"
            if fid not in listed:
                self.r.refused.append(name)
                self.r.item(name, "refused (Sentry lists no such filter)")
                continue
            if listed[fid]["active"]:
                self.r.item(name, "found")
                continue
            body = {"subfilters": LEGACY_BROWSERS} if fid == "legacy-browsers" else {"active": True}
            if self.write(name, "PUT", f"projects/{self.org}/{slug}/filters/{fid}/", body) is not None:
                self.r.item(name, "changed (on)")

    def dsn(self, slug: str, p: dict) -> None:
        setting = {self.s["SENTRY_PROJECT_SERVER"]: "SENTRY_DSN_SERVER", self.s["SENTRY_PROJECT_PAGES"]: "SENTRY_DSN_PAGES",
                   self.s["MATCHDAY_SENTRY_PROJECT"]: "SENTRY_DSN_MATCHDAY"}[slug]
        keys = [k for k in self.need(f"projects/{self.org}/{slug}/keys/") if k["isActive"]]
        if not keys:
            key = self.write(f"key {slug}", "POST", f"projects/{self.org}/{slug}/keys/", {"name": "statbotics"})
            if key is None:
                return
            self.r.item(f"key {slug}", "created")
            keys = [key]
        changed = write_setting(self.path, setting, keys[0]["dsn"]["public"])
        self.r.item(setting, "changed" if changed else "found")

    # -- monitors ---------------------------------------------------------------------
    def cron(self, server: dict) -> None:
        slug = self.s["SENTRY_CRON_MONITOR"]
        name = f"cron monitor {slug}"
        want = {"name": slug, "slug": slug, "type": "cron_job", "project": server["slug"],
                "config": CRON_CONFIG}
        found = [m for m in self.need(f"organizations/{self.org}/monitors/") if m["slug"] == slug]
        if not found:
            if self.write(name, "POST", f"organizations/{self.org}/monitors/", want) is not None:
                self.r.item(name, "created")
            return
        m = found[0]
        diff = [k for k, v in CRON_CONFIG.items() if m["config"].get(k) != v]
        if m["project"]["slug"] != server["slug"]:
            diff.append("project")
        if not diff:
            self.r.item(name, "found")
        elif self.write(name, "PUT", f"organizations/{self.org}/monitors/{slug}/", want) is not None:
            self.r.item(name, f"changed ({', '.join(diff)})")

    def failure_check_status(self, url: str) -> int:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        return status_and_body(self.opener, req, TIMEOUT_S)[0]

    def uptime(self, server: dict, url: str | None) -> None:
        name = "uptime monitor"
        if not url:
            self.r.item(name, "not created (no --failure-check-url)")
            return
        found = [d for d in self.need(f"organizations/{self.org}/detectors/")
                 if d["type"] == "uptime_domain_failure" and d["projectId"] == server["id"]]
        want = {"type": "uptime_domain_failure", "name": UPTIME_NAME, "projectId": server["id"],
                "enabled": True,
                "dataSources": [{"url": url, "intervalSeconds": UPTIME_INTERVAL_S,
                                 "timeoutMs": UPTIME_TIMEOUT_MS, "method": "GET", "headers": [],
                                 "body": None, "traceSampling": False}],
                "config": {"mode": 1, "environment": None, "downtimeThreshold": UPTIME_DOWN_AFTER,
                           "recoveryThreshold": UPTIME_UP_AFTER}}
        if not found:
            status = self.failure_check_status(url)
            if status not in (200, 503):
                self.r.item(name, f"not created (the failure check answered {status})")
                return
            # Sentry creates a detector only under its project: a POST to the
            # organisation's detectors/ answers 405 (seen Tue 12-15).
            if self.write(name, "POST", f"organizations/{self.org}/projects/{server['slug']}/detectors/",
                          want) is not None:
                self.r.item(name, "created")
            return
        d = found[0]
        q = d["dataSources"][0]["queryObj"]
        diff = [k for k, v in (("url", url), ("intervalSeconds", UPTIME_INTERVAL_S),
                               ("timeoutMs", UPTIME_TIMEOUT_MS), ("method", "GET")) if q[k] != v]
        diff += [k for k in ("downtimeThreshold", "recoveryThreshold") if d["config"][k] != want["config"][k]]
        if not d["enabled"]:
            diff.append("enabled")
        if not diff:
            self.r.item(name, "found")
        elif self.write(name, "PUT", f"organizations/{self.org}/detectors/{d['id']}/", want) is not None:
            self.r.item(name, f"changed ({', '.join(diff)})")

    # -- the alert ----------------------------------------------------------------------
    def alerts(self, server: dict, pages: dict | None) -> None:
        """The workflow is linked to the organisation's issue stream, each project's own issue
        stream (Sentry makes one with every project) and the server project's monitors."""
        name = "alerts"
        members = self.need(f"organizations/{self.org}/members/")
        if len(members) != 1:
            self.r.refused.append(name)
            self.r.item(name, f"refused (the organisation has {len(members)} members, expected one)")
            return
        user = members[0]["user"]["id"]
        detectors = self.need(f"organizations/{self.org}/detectors/")
        streams = []
        for project_id, label in [(None, "all projects")] + [
                (p["id"], p["slug"]) for p in (server, pages) if p is not None]:
            found = [d["id"] for d in detectors if d["type"] == "issue_stream" and d["projectId"] == project_id]
            if len(found) != 1:
                self.r.refused.append(name)
                self.r.item(name, f"refused ({len(found)} issue stream detectors for {label}, expected one)")
                return
            streams += found
        monitors = [d["id"] for d in detectors if d["projectId"] == server["id"]
                    and d["type"] in ("uptime_domain_failure", "monitor_check_in_failure")]
        wanted_ids = sorted(streams + monitors)
        want = {
            "name": WORKFLOW_NAME, "enabled": True, "environment": None, "config": {"frequency": 0},
            "triggers": {"logicType": "any-short", "actions": [], "conditions": [
                {"type": t, "comparison": True, "conditionResult": True} for t in WORKFLOW_TRIGGERS]},
            "actionFilters": [{"logicType": "any-short", "conditions": [], "actions": [
                {"type": "email", "config": {"targetType": "user", "targetIdentifier": user}, "data": {}}]}],
            "detectorIds": wanted_ids,
        }
        found = [w for w in self.need(f"organizations/{self.org}/workflows/") if w["name"] == WORKFLOW_NAME]
        if not found:
            if self.write(name, "POST", f"organizations/{self.org}/workflows/", want) is not None:
                self.r.item(name, "created")
            return
        w = found[0]
        diff = []
        if sorted(w["detectorIds"]) != wanted_ids:
            diff.append("detectors")
        if sorted(c["type"] for c in w["triggers"]["conditions"]) != sorted(WORKFLOW_TRIGGERS):
            diff.append("triggers")
        actions = [(a["type"], a["config"]["targetType"], a["config"]["targetIdentifier"])
                   for f in w["actionFilters"] for a in f["actions"]]
        if actions != [("email", "user", user)]:
            diff.append("mail")
        if not w["enabled"]:
            diff.append("enabled")
        if not diff:
            self.r.item(name, "found")
        elif self.write(name, "PUT", f"organizations/{self.org}/workflows/{w['id']}/", want) is not None:
            self.r.item(name, f"changed ({', '.join(diff)})")


# -- reading ------------------------------------------------------------------------------
def pacific(iso: str) -> str:
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(PACIFIC)
    return t.strftime("%a %m-%d %H:%M PT")


def mirror_slugs(settings: dict) -> list[str]:
    """The mirror's two Sentry projects, from the rig settings: the only list of them."""
    return [settings["SENTRY_PROJECT_SERVER"], settings["SENTRY_PROJECT_PAGES"]]


class Mirror(NamedTuple):
    """Where a read of the mirror's issues, events and log lines looks: the organisation and
    the ids of the mirror's two projects."""
    org: str
    projects: list[str]


def mirror_projects(api: Sentry, settings: dict) -> tuple[Mirror | None, str]:
    """(the mirror, "") or (None, why). The organisation holds other projects (penguinslicer,
    Wed 12-16), so every read but `usage` names these two ids (`project`, repeated) and never
    asks the whole organisation (`-1`)."""
    org = settings["SENTRY_ORG"]
    status, projects = api.call("GET", f"organizations/{org}/projects/")
    if status != 200:
        return None, f"projects answered {detail(status, projects)}"
    ids = {p["slug"]: str(p["id"]) for p in projects}
    missing = [s for s in mirror_slugs(settings) if s not in ids]
    if missing:
        return None, f"no project {', '.join(missing)} in Sentry (make sentry-setup makes it)"
    return Mirror(org, [ids[s] for s in mirror_slugs(settings)]), ""


def usage(api: Sentry, settings: dict, report: Report, now: datetime) -> int:
    """The month's accepted errors. The free plan's limit is the organisation's, so this one
    read covers every project: the mirror's two, their sum, any other project named as not the
    mirror's, and the organisation's total."""
    org = settings["SENTRY_ORG"]
    status, projects = api.call("GET", f"organizations/{org}/projects/")
    if status != 200:
        report.say(f"sentry-usage: projects answered {detail(status, projects)}")
        return 1
    if not projects:
        report.say("sentry-usage: no projects (make sentry-setup makes them)")
        return 1
    status, customer = api.call("GET", f"customers/{org}/")
    if status != 200:
        report.say(f"sentry-usage: the billing month answered {detail(status, customer)}")
        return 1
    start = customer["billingPeriodStart"]  # "YYYY-MM-DD", the month's first day (the 14th)
    status, stats = api.call("GET", f"organizations/{org}/stats_v2/", query={
        "field": "sum(quantity)", "interval": "1d", "category": "error",
        "start": f"{start}T00:00:00Z", "end": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "groupBy": ["project", "outcome"]})
    if status != 200:
        report.say(f"sentry-usage: the month's stats answered {detail(status, stats)}")
        return 1
    names = {str(p["id"]): p["slug"] for p in projects}
    accepted = {slug: 0 for slug in names.values()}
    for g in stats["groups"]:
        if g["by"]["outcome"] == "accepted":
            pid = str(g["by"]["project"])
            slug = names[pid] if pid in names else f"project {pid}"
            accepted[slug] = accepted.setdefault(slug, 0) + g["totals"]["sum(quantity)"]
    day = datetime.strptime(start, "%Y-%m-%d").strftime("%a %m-%d")
    report.say(f"Sentry errors accepted since {day} (the billing month starts {start}):")
    mirror = mirror_slugs(settings)
    for slug in mirror:
        report.say(f"{slug}: {accepted.get(slug, 0):,} of {MONTHLY_ERRORS:,}")
    report.say(f"the mirror: {sum(accepted.get(s, 0) for s in mirror):,} of {MONTHLY_ERRORS:,}")
    for slug in sorted(s for s in accepted if s not in mirror):
        report.say(f"{slug}: {accepted[slug]:,} (not the mirror's)")
    report.say(f"the organisation: {sum(accepted.values()):,} of {MONTHLY_ERRORS:,}"
               " (the free plan's limit counts every project's errors)")
    return 0


def recent(api: Sentry, mirror: Mirror, report: Report, minutes: int) -> int:
    status, body = api.call("GET", f"organizations/{mirror.org}/events/", query={
        "dataset": "errors", "field": ["title", "project", "release", "last_seen()", "count()"],
        "statsPeriod": f"{minutes}m", "sort": "-last_seen", "per_page": "100", "project": mirror.projects})
    if status != 200:
        report.say(f"sentry-recent: Sentry answered {detail(status, body)}")
        return 1
    if not body["data"]:
        report.say(f"sentry-recent: nothing in the last {minutes} minutes")
        return 0
    for row in body["data"]:
        release = (row["release"] or "no release")[:12]
        report.say(f"{pacific(row['last_seen()'])}  {row['project']}  {release}  {row['title']} ({row['count()']})")
    return 0


LOG_FIELDS = ["timestamp", "project", "severity", "message", "source"]


def _log_rows(api: Sentry, mirror: Mirror, minutes: int | None, query: str | None = None, fields=None,
              sort: str = "-timestamp", per_page: int = 100, cursor: str | None = None,
              period: tuple[datetime, datetime] | None = None):
    """Log lines of the last `minutes`, or of `period` (its start and end) in their place."""
    # Without HIGHEST_ACCURACY Sentry scans only part of the lines once there are many, and
    # misses a rare one (seen Tue 12-15, when the proxy Worker's lines arrived).
    q = {"dataset": "logs", "field": fields or LOG_FIELDS,
         "project": mirror.projects, "sort": sort, "per_page": str(per_page), "sampling": "HIGHEST_ACCURACY"}
    if period is not None:
        q["start"], q["end"] = (t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in period)
    else:
        q["statsPeriod"] = f"{minutes}m"
    if query is not None:
        q["query"] = query
    if cursor is not None:
        q["cursor"] = cursor
    return api.call("GET", f"organizations/{mirror.org}/events/", query=q)


def _log_text(row: dict) -> str:
    return f"{pacific(row['timestamp'])}  {row['project']}  {row['severity']}  {row['source'] or '-'}  {row['message']}"


def recent_logs(api: Sentry, mirror: Mirror, report: Report, minutes: int) -> int:
    status, body = _log_rows(api, mirror, minutes)
    if status != 200:
        report.say(f"sentry-recent-logs: Sentry answered {detail(status, body)}")
        return 1
    if not body["data"]:
        report.say(f"sentry-recent-logs: no log lines in the last {minutes} minutes")
        return 0
    for row in body["data"]:
        report.say(_log_text(row))
    return 0


def logs_arrived(api: Sentry, mirror: Mirror, report: Report, mark: str, expect: int, sleep) -> int:
    """Read Sentry until `expect` log lines whose message holds `mark` are readable, for up to
    LOG_WAIT_S: a line becomes readable about a minute after Sentry accepted it (seen Tue 12-15)."""
    rows: list = []
    for attempt in range(LOG_WAIT_S // LOG_POLL_S + 1):
        if attempt:
            sleep(LOG_POLL_S)
        status, body = _log_rows(api, mirror, 60, query=f"message:*{mark}*")
        if status != 200:
            report.say(f"sentry-logs-arrived: Sentry answered {detail(status, body)}")
            return 1
        rows = body["data"]
        if len(rows) >= expect:
            break
    for row in rows:
        report.say(_log_text(row))
    if len(rows) < expect:
        report.say(f"sentry-logs-arrived: only {len(rows)} of {expect} log lines marked {mark} arrived"
                   f" in {LOG_WAIT_S} s")
        return 1
    report.say(f"sentry-logs-arrived: {len(rows)} of {expect} log lines marked {mark} arrived")
    return 0


SOURCES_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..",
                            "backend", "src", "failures", "sources.json")
RUN_FIELDS = ["timestamp", "source", "outcome", "message"]
# The publish step's figures on a finish line (backend/src/failures/figures.py); a run whose
# step planned carries `row_store_plan_s`, any other run none.
STEP_FIELDS = ["tags[row_store_plan_s,number]", "tags[row_store_send_s,number]",
               "tags[row_store_digested,number]", "note_kinds", "failure_kinds"]
PAGE = 100


def _sources() -> list[str]:
    """The sources with run lines: every one but `api`, whose note is recorded outside any run,
    and `writer-switch`, judged from the switch record alone (no process runs under it)."""
    with open(SOURCES_JSON) as f:
        return [s["name"] for s in json.load(f)["sources"] if s["name"] not in ("api", "writer-switch")]


def _seconds(message: str) -> int | None:
    """A finish line's duration, from its message (`… finished in 14 s: …`)."""
    m = re.search(r" (?:in|after) (\d+) s", message)
    return int(m.group(1)) if m else None


# Pages of run lines read per source and period: 3,000 lines, ten days of the five-minute
# tick. The table counts every line of the period up to it, and says so when it stopped.
RUN_PAGES = 30


def runs(api: Sentry, mirror: Mirror, report: Report, hours: int, now: datetime) -> int:
    """The run lines of the last `hours` (the run lines design): per source, the finish
    lines of the whole period (paged, up to RUN_PAGES pages), how many ended ok, failed
    and stopped, the slowest, and the last; then the skip lines. A source with more lines
    than that is shown as `N+`, and a line under the table says that the older lines were
    not read and not counted."""
    period = (now - timedelta(hours=hours), now)
    report.say(f"{'source':<20} {'runs':>5} {'ok':>4} {'failed':>6} {'stopped':>7} {'slowest':>8}  last finish")
    unread: list[str] = []
    steps: list[str] = []
    for source in _sources():
        refused, rows, complete = _paged(api, mirror, period, f"event:finish source:{source}",
                                         RUN_FIELDS + STEP_FIELDS, "-timestamp", RUN_PAGES)
        if refused is not None:
            report.say(f"sentry-runs: Sentry answered {refused}")
            return 1
        n = str(len(rows)) if complete else f"{len(rows)}+"
        if not complete:
            unread.append(source)
        count = {o: sum(1 for r in rows if r["outcome"] == o) for o in ("ok", "failed", "stopped")}
        secs = [s for s in (_seconds(r["message"]) for r in rows) if s is not None]
        slowest = f"{max(secs)} s" if secs else "-"
        last = pacific(rows[0]["timestamp"]) if rows else "none"
        report.say(f"{source:<20} {n:>5} {count['ok']:>4} {count['failed']:>6} {count['stopped']:>7}"
                   f" {slowest:>8}  {last}")
        planned = [r for r in rows if r["tags[row_store_plan_s,number]"] is not None]
        if planned:
            steps.append(_step_line(source, planned))
    for source in unread:
        report.say(f"{source}: more than {RUN_PAGES * PAGE:,} finish lines in the last {hours} h; only the newest"
                   f" {RUN_PAGES * PAGE:,} were read and counted, the older ones were not")
    refused, rows, complete = _paged(api, mirror, period, "event:skipped", RUN_FIELDS, "-timestamp", RUN_PAGES)
    if refused is not None:
        report.say(f"sentry-runs: Sentry answered {refused}")
        return 1
    skipped: dict[str, int] = {}
    for r in rows:
        skipped[r["source"]] = skipped.get(r["source"], 0) + 1
    report.say("skipped as busy: " + (", ".join(f"{s} {n}" for s, n in sorted(skipped.items())) or "none")
               + ("" if complete else f" (the newest {RUN_PAGES * PAGE:,} skip lines; older ones not read)"))
    if steps:
        report.say("row store step, the runs whose publish step planned:")
        for line in steps:
            report.say(line)
    return 0


def _kinds(text) -> set[str]:
    """The kinds of a finish line's `note_kinds` or `failure_kinds` (`kind:count,…`)."""
    return {part.split(":")[0] for part in (text or "").split(",") if part}


def _step_line(source: str, planned: list) -> str:
    """One source's publish step figures over its runs whose step planned: the step's fixed
    cost before its first call (`row_store_plan_s`), its whole send (`row_store_send_s`), the
    rows digested again, the runs that noted `row-store-behind`, and those that recorded
    `row-store-owed` by its bound (the finish line's message names the bound). A figure no
    line of the source carries (a step stopped before its send) is printed `-`."""
    plan = sorted(float(r["tags[row_store_plan_s,number]"]) for r in planned)
    send = [float(r["tags[row_store_send_s,number]"]) for r in planned
            if r["tags[row_store_send_s,number]"] is not None]
    digested = [int(r["tags[row_store_digested,number]"]) for r in planned
                if r["tags[row_store_digested,number]"] is not None]
    behind = sum(1 for r in planned if "row-store-behind" in _kinds(r["note_kinds"]))
    owed = [r for r in planned if "row-store-owed" in _kinds(r["failure_kinds"])]
    live = sum(1 for r in owed if "for over 15 min" in r["message"])
    p50 = plan[(len(plan) + 1) // 2 - 1]
    send_max = f"{max(send):.1f}" if send else "-"
    digested_max = f"{max(digested):,}" if digested else "-"
    return (f"  {source:<20} {len(planned)} planned  plan_s p50 {p50:.1f} max {plan[-1]:.1f}"
            f"  send_s max {send_max}  digested max {digested_max}"
            f"  row-store-behind {behind}  row-store-owed 15 min {live}, 26 h {len(owed) - live}")


# The API latency lines (docs/superpowers/specs/2026-12-15-api-latency-lines-design.md); the
# histogram and the families are backend/src/failures/api_lines.py's.
BOUNDS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 300.0)
BUCKETS = ("b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300",
           "b_inf")
PUBLIC = ("team", "teams", "team_year", "event", "team_event", "match", "team_match", "year")
FAMILIES = PUBLIC + ("noteworthy", "upcoming", "info", "failure_check", "pipeline", "docs", "other")
SLOWEST = 20
# Pages of interval rows read for the gaps: a week of five-minute intervals.
GAP_PAGES = 21


def _num(name: str) -> str:
    """A numeric attribute of a log line, as Sentry's interface names it (believed)."""
    return f"tags[{name},number]"


def _bool(name: str) -> str:
    """A boolean attribute of a log line, as Sentry's interface names it: by its bare name it
    answers empty on every line (seen, Sun 2026-12-20, on the API Worker's `synthetic`;
    believed for the server's `first_request`, a Python bool)."""
    return f"tags[{name},boolean]"


def _percentile(counts: list, p: float, max_s: float) -> float:
    """As api_lines.percentile: the bucket where the rank falls, interpolated inside it."""
    total = sum(counts)
    if total == 0:
        return 0.0
    rank, seen = p * total, 0
    for i, c in enumerate(counts):
        if c and seen + c >= rank:
            lo = 0.0 if i == 0 else BOUNDS[i - 1]
            hi = BOUNDS[i] if i < len(BOUNDS) else max_s
            if lo <= max_s < hi:
                hi = max_s
            return min(lo + (hi - lo) * (rank - seen) / c, max_s)
        seen += c
    return max_s


def _secs(s: float) -> str:
    if s < 1:
        return f"{s:.2f} s"
    if s < 100:
        return f"{s:.1f} s"
    return f"{int(round(s)):,} s"


def _span(s: float) -> str:
    return f"{int(round(s))} s" if s < 90 else f"{int(round(s / 60))} min"


def _share(n: float, of: float) -> str:
    return f"{100 * n / of:.1f}%" if of else "-"


def _latency_row(name: str, part: str, t: dict) -> str:
    counts = t["counts"]
    after = "-" if t["after"] is None else f"{t['after']:,}"
    return (f"{name:<20} {part:<10} {t['n']:>9,} {_secs(_percentile(counts, 0.5, t['max'])):>9}"
            f" {_secs(_percentile(counts, 0.9, t['max'])):>9} {_secs(_percentile(counts, 0.99, t['max'])):>9}"
            f" {_secs(t['max']):>9} {_share(t['c4xx'], t['n']):>6} {_share(t['c5xx'], t['n']):>6}"
            f" {_share(t['c429'], t['n']):>6} {after:>11}")


def _total() -> dict:
    return {"n": 0, "c4xx": 0, "c5xx": 0, "c429": 0, "max": 0.0, "counts": [0] * len(BUCKETS), "after": 0}


def _add(t: dict, row: dict) -> None:
    def f(name, how="sum"):
        return float(row[f"{how}({_num(name)})"])
    t["n"] += int(f("count"))
    # 4xx counts the client errors (429 among them), 5xx the server's.
    t["c4xx"] += int(f("count_4xx"))
    t["c5xx"] += int(f("count_5xx"))
    t["c429"] += int(f("count_429"))
    t["max"] = max(t["max"], f("max_s", "max"))
    t["counts"] = [a + int(f(b)) for a, b in zip(t["counts"], BUCKETS)]
    # Summary lines sent before the server counted requests read after a stall carry no such
    # figure: a group of only those shows "-", never 0.
    after = row[f"sum({_num('read_after_stall')})"]
    t["after"] = None if after is None or t["after"] is None else t["after"] + int(float(after))


# What the durations are, printed above the table (the design's "Terms").
LATENCY_MEANING = (
    "Durations are the server's: from when it first saw each request to its answer's last byte;"
    " a request read after a loop stall counts the whole stall (an upper bound).",
    "Left out: time before the request reached the process and requests never answered."
    " Cloud Run's request log remains the measure of what the client saw.",
    "The API Worker's lines (part api-worker) time each request it answered inside the Worker,"
    " cached answers included; it has no pipeline runs and no loop stalls (state none, after"
    " stall -).",
    "The API Worker's summary lines are a lower bound: an isolate that ends loses its open interval's"
    " figures (make limits-table counts them against the complete client-limits lines), so its latency"
    " is judged from the client-limits lines (make cutover-report) and its slow lines (make slow-requests).",
)
# The server's own lines (part server): the stalls and the gaps are read from these alone,
# so an interval the server did not answer stays a gap whatever the API Worker answered.
SERVER_SUMMARY = "event:summary part:server"
# The parts, in the order printed side by side (interfaces 8.1).
PARTS = ("server", "api-worker")


def _stalled(api: Sentry, mirror: Mirror, minutes: int, report: Report) -> int:
    """The period's stalls from the summary lines, each instance's interval counted once (every
    line of an interval carries the instance's `stalled_s` and `stalls`)."""
    total_s, count, known = 0.0, 0, False
    for page in range(GAP_PAGES):
        status, body = _log_rows(api, mirror, minutes, query=SERVER_SUMMARY,
                                 fields=["instance", "interval_start", f"max({_num('stalled_s')})",
                                         f"max({_num('stalls')})"],
                                 sort="interval_start", cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"sentry-api-latency: Sentry answered {detail(status, body)}")
            return 1
        for row in body["data"]:
            seconds, n = row[f"max({_num('stalled_s')})"], row[f"max({_num('stalls')})"]
            if seconds is not None and n is not None:
                known = True
                total_s += float(seconds)
                count += int(float(n))
        if len(body["data"]) < PAGE:
            break
    if known:
        report.say(f"loop stalled: {_secs(total_s)} in {count:,} stall{'' if count == 1 else 's'}"
                   " (the heartbeat late by 0.1 s or more)")
    else:
        report.say("loop stalled: not counted by the summary lines of this period")
    return 0


def _gaps(api: Sentry, mirror: Mirror, minutes: int, now: datetime, report: Report) -> int:
    """Intervals of the period with no summary line from any instance. The last two intervals
    are left out: their lines leave with the next request and are readable a minute later."""
    seen: set[int] = set()
    interval_s = 0
    for page in range(GAP_PAGES):
        status, body = _log_rows(api, mirror, minutes, query=SERVER_SUMMARY,
                                 fields=["interval_start", _num("interval_s"), "count()"],
                                 sort="interval_start", cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"sentry-api-latency: Sentry answered {detail(status, body)}")
            return 1
        for row in body["data"]:
            start = datetime.fromisoformat(row["interval_start"].replace("Z", "+00:00"))
            seen.add(int(start.timestamp()))
            interval_s = int(row[_num("interval_s")])
        if len(body["data"]) < PAGE:
            break
    if not seen:
        report.say("gaps: no summary line read")
        return 0
    end = int(now.timestamp()) // interval_s * interval_s - 2 * interval_s
    first = -(-(int(now.timestamp()) - minutes * 60) // interval_s) * interval_s
    missing = [t for t in range(first, end + 1, interval_s) if t not in seen]
    runs: list[list[int]] = []
    for t in missing:
        if runs and t == runs[-1][-1] + interval_s:
            runs[-1].append(t)
        else:
            runs.append([t])
    if not runs:
        report.say("gaps: none")
        return 0
    report.say("gaps (no summary line from any server instance):")
    for r in runs:
        when = pacific(datetime.fromtimestamp(r[0], timezone.utc).isoformat())
        report.say(f"  {when}, {len(r)} interval{'' if len(r) == 1 else 's'} ({len(r) * interval_s // 60} min)")
    return 0


def api_latency(api: Sentry, mirror: Mirror, report: Report, hours: int, now: datetime) -> int:
    """The API latency of the last `hours`, from Sentry's log lines: per route family and for
    the public API together, requests, median, 90th and 99th percentile, maximum, 4xx (client
    errors), 5xx (server errors) and 429 shares, from the summed buckets of the summary lines;
    the same by state; each row once per part, the server's (`server`) and the API Worker's
    (`api-worker`) side by side; the slowest requests of both; the server's stalls and gaps."""
    minutes = hours * 60
    fields = ["family", "part", "state", "size", "address", f"sum({_num('count')})", f"sum({_num('count_4xx')})",
              f"sum({_num('count_5xx')})", f"sum({_num('count_429')})", f"max({_num('max_s')})",
              f"sum({_num('read_after_stall')})"] + [f"sum({_num(b)})" for b in BUCKETS]
    status, body = _log_rows(api, mirror, minutes, query="event:summary", fields=fields, sort="family")
    if status != 200:
        report.say(f"sentry-api-latency: Sentry answered {detail(status, body)}")
        return 1
    if not body["data"]:
        report.say(f"sentry-api-latency: no summary lines in the last {hours} h")
        return 0
    by_family: dict[tuple[str, str], dict] = {}
    by_state: dict[tuple[str, str, str], dict] = {}
    # The API Worker's lines by size and address (interfaces 16.7); the server's carry neither.
    by_size: dict[tuple[str, str, str], dict] = {}
    public: dict[str, dict] = {}
    for row in body["data"]:
        part = row["part"] or "-"
        _add(by_family.setdefault((row["family"], part), _total()), row)
        _add(by_state.setdefault((row["family"], part, row["state"]), _total()), row)
        if part == "api-worker":
            _add(by_size.setdefault((row["family"], row["size"] or "-", row["address"] or "-"), _total()), row)
        if row["family"] in PUBLIC:
            _add(public.setdefault(part, _total()), row)
            _add(by_state.setdefault(("public API", part, row["state"]), _total()), row)
    families = {f for f, _ in by_family}
    order = [f for f in FAMILIES if f in families] + sorted(f for f in families if f not in FAMILIES)
    seen_parts = {p for _, p in by_family}
    parts = [p for p in PARTS if p in seen_parts] + sorted(p for p in seen_parts if p not in PARTS)
    head = (f"{'part':<10} {'requests':>9} {'median':>9} {'90%':>9} {'99%':>9} {'max':>9} {'4xx':>6} {'5xx':>6}"
            f" {'429':>6} {'after stall':>11}")
    report.say(f"API latency, last {hours} h:")
    for line in LATENCY_MEANING:
        report.say(line)
    report.say(f"{'family':<20} {head}")
    for p in parts:
        if p in public:
            report.say(_latency_row("public API", p, public[p]))
    for f in order:
        for p in parts:
            if (f, p) in by_family:
                report.say(_latency_row(f, p, by_family[(f, p)]))
    if by_size:
        report.say("by size and address (the API Worker's lines):")
        report.say(f"{'family size':<20} {'address':<10}{head[10:]}")
        for f in order:
            for size in SIZES + ("-",):
                for address in ADDRESSES + ("-",):
                    if (f, size, address) in by_size:
                        report.say(_latency_row(f"{f} {size}", address, by_size[(f, size, address)]))
    report.say("by state (open: a pipeline run open on the instance when the request arrived):")
    report.say(f"{'family':<20} {head}")
    for f in ["public API"] + order:
        for state in ("open", "none"):
            for p in parts:
                if (f, p, state) in by_state:
                    report.say(_latency_row(f"{f} {state}", p, by_state[(f, p, state)]))
    if _stalled(api, mirror, minutes, report):
        return 1

    status, body = _log_rows(api, mirror, minutes, query="event:slow", per_page=SLOWEST,
                             sort=f"-{_num('duration_s')}",
                             fields=["timestamp", "part", _num("duration_s"), _num("status"), "path", "pipeline_open",
                                     _num("in_flight"), _bool("first_request"), _num("waited_s")])
    if status != 200:
        report.say(f"sentry-api-latency: Sentry answered {detail(status, body)}")
        return 1
    if not body["data"]:
        report.say("slowest requests: none")
    else:
        report.say(f"slowest requests (at most {SLOWEST}):")
        for r in body["data"]:
            # The API Worker's slow lines carry no run, no count in flight and no stall.
            first = "  first request" if _is_true(r[_bool("first_request")]) else ""
            run = f"  while {r['pipeline_open']}" if r["pipeline_open"] else ""
            in_flight = f"  {int(r[_num('in_flight')])} in flight" if r[_num("in_flight")] is not None else ""
            waited = float(r[_num("waited_s")]) if r[_num("waited_s")] is not None else 0.0
            took = _secs(float(r[_num("duration_s")]))
            took = f"up to {took} ({_secs(waited)} behind a stall)" if waited > 0 else took
            report.say(f"  {pacific(r['timestamp'])}  {r['part'] or '-':<10}  {took:>8}"
                       f"  {int(r[_num('status')])}  {r['path']}{run}{in_flight}{first}")

    stalls = {}
    for event in ("stall-start", "stall-end"):
        status, body = _log_rows(api, mirror, minutes, query=f"event:{event}",
                                 fields=["timestamp", "stall", _num("stall_s"), "pipeline_open", *STALL_TOP,
                                         "stack"])
        if status != 200:
            report.say(f"sentry-api-latency: Sentry answered {detail(status, body)}")
            return 1
        for r in body["data"]:
            stalls.setdefault(r["stall"], {})[event] = r
    starts = sorted((s for s in stalls.values() if "stall-start" in s), key=lambda s: s["stall-start"]["timestamp"])
    if not starts:
        report.say("stalls: none")
    else:
        report.say("stalls:")
        for s in starts:
            start = s["stall-start"]
            length = (_span(float(s["stall-end"][_num("stall_s")])) if "stall-end" in s
                      else "no end line (worker killed, or still stalled)")
            top = [start[k] for k in STALL_TOP if start.get(k) is not None]
            # A line sent before the frames were apart (until Tue 12-15) carries `stack`.
            frames = " | ".join(top or (start["stack"] or "").splitlines()[:3])
            run = start["pipeline_open"] or "no run"
            report.say(f"  {pacific(start['timestamp'])}  {length}  {run}  {frames}")
    return _gaps(api, mirror, minutes, now, report)


# -- the copy comparison (phase 2; interfaces 8.5) ---------------------------------------------
COPY_COUNTS = ("copies", "equal", "equal_under_ties", "differ", "server_changed", "copy_failed", "order_undefined",
               "not_compared")
# Pages of copy-difference lines read, newest first: the API Worker writes at most 1,000 a
# UTC day per isolate, so a busy day can hold more than are read; the reader says so.
COPY_PAGES = 30
COPY_DIFFERENCE_FIELDS = ["timestamp", "address", "family", "path", "pointer", "server_value", "worker_value",
                          _num("server_status"), _num("worker_status")]


def _pointer_shape(pointer: str) -> str:
    """A JSON pointer with each list index as `*`, so the differences at one field of a list's
    rows are one group (`/3/epa` and `/17/epa` are `/*/epa`)."""
    return "/".join("*" if part.isdigit() else part for part in pointer.split("/"))


def copy_differences(api: Sentry, mirror: Mirror, report: Report, hours: int) -> int:
    """The copy-summary lines of the last `hours` summed per API address, then the
    copy-difference lines grouped by route family and pointer (list indices as `*`), the
    largest group first, each with its newest line."""
    minutes = hours * 60
    fields = ["address"] + [f"sum({_num(c)})" for c in COPY_COUNTS]
    status, body = _log_rows(api, mirror, minutes, query="event:copy-summary", fields=fields, sort="address")
    if status != 200:
        report.say(f"copy-differences: Sentry answered {detail(status, body)}")
        return 1
    if not body["data"]:
        report.say(f"copy-differences: no copy-summary lines in the last {hours} h")
    else:
        report.say(f"Copies compared, last {hours} h (copy-summary lines):")
        report.say("(an isolate writes its last interval's counts only when a later copy reaches it,"
                   " so these totals are a lower bound; every difference has its own line below)")
        report.say(f"{'address':<40} {'copies':>9} {'equal':>9} {'ties':>9} {'differ':>9} {'changed':>9}"
                   f" {'failed':>9} {'unordered':>9} {'uncompared':>10}")
        for r in body["data"]:
            cells = " ".join(f"{int(r[f'sum({_num(c)})']):>9,}" for c in COPY_COUNTS)
            report.say(f"{r['address']:<40} {cells}")
        report.say("(ties: equal under ties; changed: the server's answer changed before it was fetched again;"
                   " unordered: a page of a list whose order the server leaves to its plan, not judged;"
                   " uncompared: past the ceiling on asking the server again)")

    rows: list = []
    full = True
    for page in range(COPY_PAGES):
        status, body = _log_rows(api, mirror, minutes, query="event:copy-difference",
                                 fields=COPY_DIFFERENCE_FIELDS, cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"copy-differences: Sentry answered {detail(status, body)}")
            return 1
        rows += body["data"]
        if len(body["data"]) < PAGE:
            full = False
            break
    if not rows:
        report.say(f"copy-differences: no copy-difference lines in the last {hours} h")
        return 0
    groups: dict = {}
    for r in rows:
        # The root's pointer is the empty text, which Sentry may hold as no value (believed).
        if r["pointer"] is None:
            r["pointer"] = ""
        groups.setdefault((r["family"], _pointer_shape(r["pointer"])), []).append(r)
    report.say(f"Differences by route family and pointer, last {hours} h ({len(rows):,} copy-difference"
               f" line{'' if len(rows) == 1 else 's'}):")
    for (family, shape), members in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        report.say(f"  {len(members):,}  {family}  {shape or '(the whole answer)'}")
        newest = max(members, key=lambda r: r["timestamp"])
        server_status, worker_status = newest[_num("server_status")], newest[_num("worker_status")]
        if server_status != worker_status:
            where = f"status {int(server_status)} and {int(worker_status)}"
        else:
            where = newest["pointer"] or "(the whole answer)"
        report.say(f"     {pacific(newest['timestamp'])}  {newest['path']}  {where}"
                   f"  server {newest['server_value'] or '-'}  API Worker {newest['worker_value'] or '-'}")
    if full:
        report.say(f"only the newest {len(rows):,} copy-difference lines were read; older ones are not counted")
    return 0


# -- the limits' table (the design's "Heavy clients"; interfaces 8.4, 11) -----------------------
# The cap on one client's requests in flight and its budget a minute (api-worker/src/limits).
CAP_IN_FLIGHT = 4
BUDGET_PER_MINUTE = 600
LIMITS_SUMS = ("requests", "would_wait", "would_refuse_queue", "would_refuse_budget")
LIMITS_MAXES = ("max_in_flight", "max_per_minute", "would_wait_ms_max")
# The rig's own clients, left out of the limits' readers and the slow requests: the
# synthetic test, the rig's commands and the burst measure's two (api-worker/scripts).
RIG_USER_AGENTS = ("statbotics-synthetic-test/", "statbotics-rig", "statbotics-burst-")
# A client-limits line's `limits_state`, the first that holds (api-worker/src/limits,
# limitsState): refused (a 429), queued (a request waited), close (4 in flight, or 480 or
# more in a minute), clear.
LIMITS_STATES = ("refused", "queued", "close", "clear")


def _rig(user_agent) -> bool:
    return (user_agent or "").startswith(RIG_USER_AGENTS)


def limits_table(api: Sentry, mirror: Mirror, report: Report, hours: int) -> int:
    """The clients of the client-limits lines of the last `hours`, nearest a limit first: the
    larger of the most requests in flight over the cap and the most in a minute over the budget.
    The clients nearest a limit are among the first PAGE by either figure, so two reads, one
    sorted by each, hold every client shown."""
    minutes = hours * 60
    fields = ["client", "user_agent"] + [f"sum({_num(a)})" for a in LIMITS_SUMS] + [
        f"max({_num(a)})" for a in LIMITS_MAXES]
    clients: dict = {}
    more = rig = False
    for by in ("max_in_flight", "max_per_minute"):
        status, body = _log_rows(api, mirror, minutes, query="event:client-limits", fields=fields,
                                 sort=f"-max({_num(by)})", per_page=PAGE)
        if status != 200:
            report.say(f"limits-table: Sentry answered {detail(status, body)}")
            return 1
        more = more or len(body["data"]) == PAGE
        rig = rig or any(_rig(r["user_agent"]) for r in body["data"])
        for r in body["data"]:
            if not _rig(r["user_agent"]):
                clients[(r["client"], r["user_agent"])] = r

    if not clients:
        others = " but the rig's" if rig else ""
        report.say(f"limits-table: no client-limits lines{others} in the last {hours} h")
        return 0

    def figure(r: dict, f: str, name: str) -> int:
        return int(r[f"{f}({_num(name)})"])

    def nearness(r: dict) -> float:
        return max(figure(r, "max", "max_in_flight") / CAP_IN_FLIGHT,
                   figure(r, "max", "max_per_minute") / BUDGET_PER_MINUTE)

    rows = sorted(clients.values(), key=lambda r: (-nearness(r), r["client"]))[:PAGE]
    report.say(f"Clients by nearness to a limit, last {hours} h (client-limits lines; nearness is the larger of"
               f" the most in flight over {CAP_IN_FLIGHT} and the most in a minute over {BUDGET_PER_MINUTE}):")
    report.say("While the routing switch names statbotics-proxy the limits see the proxies' copies, each sent after"
               " its client has its answer, so in_flight and the waits understate a client's own; once it names"
               " statbotics-api-worker they are the client's own requests. The rig's and the synthetic test's clients"
               " are left out.")
    report.say(f"{'nearness':>8} {'in_flight':>9} {'a_minute':>8} {'requests':>10} {'would_wait':>10} {'wait_ms_max':>11}"
               f" {'refuse_queue':>12} {'refuse_budget':>13}  {'client':<16}  user_agent")
    for r in rows:
        report.say(f"{nearness(r):>8.2f} {figure(r, 'max', 'max_in_flight'):>9,} {figure(r, 'max', 'max_per_minute'):>8,}"
                   f" {figure(r, 'sum', 'requests'):>10,} {figure(r, 'sum', 'would_wait'):>10,}"
                   f" {figure(r, 'max', 'would_wait_ms_max'):>11,}"
                   f" {figure(r, 'sum', 'would_refuse_queue'):>12,} {figure(r, 'sum', 'would_refuse_budget'):>13,}"
                   f"  {r['client']:<16}  {r['user_agent']}")
    if more:
        report.say(f"more than {PAGE} clients in the last {hours} h; the {len(rows)} nearest a limit shown")
    else:
        report.say(f"{len(rows)} client{'' if len(rows) == 1 else 's'} in the last {hours} h, all shown")
    return burst_neighbours(api, mirror, report, hours)


# -- the limits' impact, and other clients during a burst (the burst findings, fault D) ---------
# A burst: a five-minute interval in which a client had more than CAP_IN_FLIGHT requests in
# flight. Each client-limits line carries its client's latency at the API Worker in the
# latency lines' buckets, prefixed `lat_`, the bulk pages' apart, prefixed `lat_bulk_`, and
# its answered requests by size (api-worker/src/limits). These lines are the complete record:
# each client's queue object writes them by an alarm, so no isolate's end loses one.
LAT_BUCKETS = tuple(f"lat_{b}" for b in BUCKETS)
LAT_BULK_BUCKETS = tuple(f"lat_bulk_{b}" for b in BUCKETS)
NEIGHBOUR_PAGES = 30
IMPACT_SUMS = ("would_wait", "would_wait_ms_total", "would_refuse_queue", "would_refuse_budget", "tickets_dropped")
# The latency of a client-limits line by size: what a verdict per size is read from.
SIZE_FIELDS = ([f"sum({_num('answered')})", f"sum({_num('answered_ordinary')})", f"sum({_num('answered_bulk')})",
                f"max({_num('lat_max_s')})", f"max({_num('lat_bulk_max_s')})"]
               + [f"sum({_num(b)})" for b in LAT_BUCKETS + LAT_BULK_BUCKETS])
NEIGHBOUR_FIELDS = (["interval_start", "client", "user_agent", "limits_state", f"max({_num('max_in_flight')})",
                     f"sum({_num('requests')})", f"sum({_num('lat_slow')})", f"max({_num('store_wait_ms_max')})",
                     f"max({_num('would_wait_ms_max')})"] + [f"sum({_num(a)})" for a in IMPACT_SUMS] + SIZE_FIELDS)
# The summary lines' families that are no public request, which the limits do not see.
UNLIMITED_FAMILIES = ("row_store", "compare")
# A slow line's place in the row store's run: the reads of its run that ended ahead of it and
# the rows they read (StoreTiming's `run_reads_before`, `run_rows_before`).
WAVE_FIELDS = ["timestamp", _num("run_reads_before"), _num("run_rows_before")]


def _figure(r: dict, f: str, name: str):
    return r[f"{f}({_num(name)})"]


def _sum(members: list, f: str, name: str) -> int:
    return sum(int(float(_figure(r, f, name))) for r in members)


def _by_size(members: list) -> dict | None:
    """The members' latency by size, {size: (counts, max_s)}; None when a member counts
    requests in neither size (a line written before the split by size, or an interval kept
    over the deploy that brought it), since no verdict by size can place them. The ordinary
    pages' top is the lines' maximum, an upper bound of theirs."""
    if any(_figure(r, "sum", "answered_bulk") is None for r in members):
        return None
    if _sum(members, "sum", "answered") != _sum(members, "sum", "answered_ordinary") + _sum(members, "sum", "answered_bulk"):
        return None
    total = [_sum(members, "sum", b) for b in LAT_BUCKETS]
    bulk = [_sum(members, "sum", b) for b in LAT_BULK_BUCKETS]
    max_s = max((float(_figure(r, "max", "lat_max_s")) for r in members), default=0.0)
    bulk_max = max((float(_figure(r, "max", "lat_bulk_max_s")) for r in members), default=0.0)
    return {"ordinary": ([t - b for t, b in zip(total, bulk)], max_s), "bulk": (bulk, bulk_max)}


def _size_verdicts(by_size: dict | None) -> str:
    """Each size's answered requests and 99th percentile, `over` past its bound (2 s, 5 s)."""
    if by_size is None:
        return "no split by size (a line written before it)"
    said = []
    for size in SIZES:
        counts, max_s = by_size[size]
        if sum(counts):
            p99 = _percentile(counts, 0.99, max_s)
            over = f" over {BOUND_S[size]:g} s" if p99 > BOUND_S[size] else ""
            said.append(f"{size} {sum(counts):,} at 99% {_secs(p99)}{over}")
    return ", ".join(said) or "none answered"


def _pacific_day(iso: str) -> tuple[str, str]:
    """(sortable date, `Mon 12-21`) of the Pacific day a UTC time falls in."""
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(PACIFIC)
    return t.strftime("%Y-%m-%d"), t.strftime("%a %m-%d")


def limits_impact(report: Report, rows: list, hours: int) -> None:
    """Who the limits queued or refused, how often and for how long: per Pacific day the
    clients and requests in each state, the waits, the 429s and the tickets dropped; then
    each client queued or refused. The rig's and the synthetic test's clients are left out."""
    stated = [r for r in rows if r["limits_state"] in LIMITS_STATES and not _rig(r["user_agent"])]
    unstated = sum(1 for r in rows if r["limits_state"] not in LIMITS_STATES)
    report.say(f"Impact of the limits by Pacific day, last {hours} h (client-limits lines; the rig's and the synthetic"
               " test's clients left out):")
    if unstated:
        report.say(f"  {unstated:,} client interval{'' if unstated == 1 else 's'} without a state (written before the"
                   " lines carried one) left out")
    days: dict = {}
    for r in stated:
        days.setdefault(_pacific_day(r["interval_start"]), []).append(r)
    for (_, label), members in sorted(days.items()):
        states = []
        for state in LIMITS_STATES:
            of = [r for r in members if r["limits_state"] == state]
            states.append(f"{state} {len({r['client'] for r in of}):,} clients ({_sum(of, 'sum', 'requests'):,} requests)")
        refused = _sum(members, "sum", "would_refuse_queue") + _sum(members, "sum", "would_refuse_budget")
        longest = max(float(_figure(r, "max", "would_wait_ms_max")) for r in members) / 1000
        report.say(f"  {label}: " + ", ".join(states) + f"; {_sum(members, 'sum', 'would_wait'):,} waited, in all"
                   f" {_secs(_sum(members, 'sum', 'would_wait_ms_total') / 1000)}, the longest {_secs(longest)};"
                   f" {refused:,} refused (429); {_sum(members, 'sum', 'tickets_dropped'):,} tickets dropped")
    hit: dict = {}
    for r in stated:
        if r["limits_state"] in ("refused", "queued"):
            hit.setdefault((r["client"], r["user_agent"] or ""), []).append(r)
    if not hit:
        report.say("  no client was queued or refused")
        return
    report.say("  queued or refused, by client (most waiting first):")
    for (client, ua), members in sorted(hit.items(), key=lambda kv: (-_sum(kv[1], "sum", "would_wait_ms_total"), kv[0])):
        refused = _sum(members, "sum", "would_refuse_queue") + _sum(members, "sum", "would_refuse_budget")
        longest = max(float(_figure(r, "max", "would_wait_ms_max")) for r in members) / 1000
        report.say(f"    {client}  {len(members):,} interval{'' if len(members) == 1 else 's'},"
                   f" {_sum(members, 'sum', 'would_wait'):,} waited (in all"
                   f" {_secs(_sum(members, 'sum', 'would_wait_ms_total') / 1000)}, the longest {_secs(longest)}),"
                   f" {refused:,} refused  {ua or '(none)'}")


def _waves(api: Sentry, mirror: Mirror, minutes: int) -> tuple[str | None, dict[str, list], bool]:
    """(refusal or None, the API Worker's slow lines carrying their run, by the five-minute
    interval they fell in, as the client-limits lines' `interval_start`, every line read)."""
    by_interval: dict[str, list] = {}
    for page in range(NEIGHBOUR_PAGES):
        status, body = _log_rows(api, mirror, minutes, query="event:slow part:api-worker", fields=WAVE_FIELDS,
                                 per_page=PAGE, cursor=f"0:{page * PAGE}:0")
        if status != 200:
            return detail(status, body), by_interval, False
        for r in body["data"]:
            if r[_num("run_reads_before")] is None:
                continue
            t = int(datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp()) // 300 * 300
            key = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:00Z")
            by_interval.setdefault(key, []).append(r)
        if len(body["data"]) < PAGE:
            return None, by_interval, True
    return None, by_interval, False


def burst_neighbours(api: Sentry, mirror: Mirror, report: Report, hours: int) -> int:
    """Other clients' latency in the intervals of a burst against every other interval, from
    the client-limits lines (which each client's queue object writes by an alarm, so no
    isolate's end loses one); then the requests the summary lines lost, counted against them."""
    minutes = hours * 60
    rows: list = []
    complete = False
    for page in range(NEIGHBOUR_PAGES):
        status, body = _log_rows(api, mirror, minutes, query="event:client-limits", fields=NEIGHBOUR_FIELDS,
                                 sort="interval_start", per_page=PAGE, cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"limits-table: Sentry answered {detail(status, body)}")
            return 1
        rows += body["data"]
        if len(body["data"]) < PAGE:
            complete = True
            break
    # Lines written before the release that counts latency carry none.
    measured = [r for r in rows if _figure(r, "sum", "answered") is not None]
    unmeasured = len(rows) - len(measured)
    bursting: dict = {}
    for r in measured:
        if _figure(r, "max", "max_in_flight") > CAP_IN_FLIGHT:
            bursting.setdefault(r["interval_start"], set()).add(r["client"])

    def merged(members: list) -> tuple:
        counts = [sum(int(_figure(r, "sum", b)) for r in members) for b in LAT_BUCKETS]
        max_s = max((float(_figure(r, "max", "lat_max_s")) for r in members), default=0.0)
        slow = sum(int(_figure(r, "sum", "lat_slow")) for r in members)
        wait = max((float(_figure(r, "max", "store_wait_ms_max")) for r in members), default=0.0)
        return counts, max_s, slow, wait

    def say(label: str, members: list) -> None:
        counts, max_s, slow, wait = merged(members)
        n = sum(counts)
        if n == 0:
            report.say(f"  {label}: no answered request")
            return
        report.say(f"  {label}: {n:,} answered, median {_secs(_percentile(counts, 0.5, max_s))},"
                   f" 99% {_secs(_percentile(counts, 0.99, max_s))}, max {_secs(max_s)}, {slow:,} of 1 s or more,"
                   f" longest wait on the row store {int(round(wait)):,} ms")

    if not complete:
        report.say(f"more than {NEIGHBOUR_PAGES * PAGE:,} client intervals; the earliest {len(rows):,} read, and the"
                   " impact and the bursts below count those only")
    limits_impact(report, rows, hours)
    report.say(f"Other clients during a burst (an interval in which a client had more than {CAP_IN_FLIGHT} in flight),"
               f" last {hours} h (client-limits lines; the rig's and the synthetic test's clients are no other client):")
    if unmeasured:
        report.say(f"  {unmeasured:,} client interval{'' if unmeasured == 1 else 's'} without latency figures"
                   " (written before the release that counts them) left out")
    during = [r for r in measured if r["interval_start"] in bursting
              and r["client"] not in bursting[r["interval_start"]] and not _rig(r["user_agent"])]
    outside = [r for r in measured if r["interval_start"] not in bursting and not _rig(r["user_agent"])]
    say(f"during {len(bursting)} burst interval{'' if len(bursting) == 1 else 's'}", during)
    say("outside them", outside)
    refused, waves, waves_complete = _waves(api, mirror, minutes) if bursting else (None, {}, True)
    if refused is not None:
        report.say(f"limits-table: Sentry answered {refused}")
        return 1
    if not waves_complete:
        report.say(f"  more than {NEIGHBOUR_PAGES * PAGE:,} slow lines; the waves count the newest read only")
    for start in sorted(bursting):
        others = [r for r in during if r["interval_start"] == start]
        own = [r for r in measured if r["interval_start"] == start and r["client"] in bursting[start]]
        counts, max_s, slow, _ = merged(others)
        own_counts, own_max, _, _ = merged(own)
        report.say(f"  {pacific(start)}: bursting {', '.join(sorted(bursting[start]))};"
                   f" others {sum(counts):,} answered, max {_secs(max_s)}, {slow:,} of 1 s or more")
        report.say(f"    the bursting: {sum(own_counts):,} answered, 99% {_secs(_percentile(own_counts, 0.99, own_max))},"
                   f" max {_secs(own_max)}; {_size_verdicts(_by_size(own))}")
        slow_lines = waves.get(start, [])
        behind = sorted(int(float(r[_num("run_rows_before")])) for r in slow_lines
                        if float(r[_num("run_reads_before")]) > 0)
        ahead = f", median {behind[(len(behind) - 1) // 2]:,} rows read ahead of each" if behind else ""
        report.say(f"    waves: {len(behind):,} of {len(slow_lines):,} slow lines behind other reads in the row"
                   f" store's run{ahead}")
    return summaries_lost(api, mirror, report, hours, sum(int(_figure(r, "sum", "requests")) for r in rows))


def summaries_lost(api: Sentry, mirror: Mirror, report: Report, hours: int, limited: int) -> int:
    """The public requests the summary lines count against those the client-limits lines
    count: an isolate that ends loses the figures of its open interval, at most five minutes
    of its own requests."""
    fields = ["family", f"sum({_num('count')})"]
    status, body = _log_rows(api, mirror, hours * 60, query="event:summary part:api-worker", fields=fields,
                             sort="family", per_page=PAGE)
    if status != 200:
        report.say(f"limits-table: Sentry answered {detail(status, body)}")
        return 1
    summarised = sum(int(r[f"sum({_num('count')})"]) for r in body["data"] if r["family"] not in UNLIMITED_FAMILIES)
    lost = limited - summarised
    report.say(f"Requests counted, last {hours} h: {limited:,} by the client-limits lines, {summarised:,} by the"
               f" summary lines; the summaries lost {lost:,} ({lost / limited:.0%}), so their figures are a lower"
               " bound" if limited else
               f"Requests counted, last {hours} h: none by the client-limits lines, {summarised:,} by the summary lines")
    return 0


# -- real clients' slow requests by cause (the API Worker's slow lines) --------------------------
# A request is slow at 1 s or more (api-worker/src/latency.ts API_SLOW_S): its slow line, sent
# with its request, so none is lost. A wait is a cause from half a second. Every cause that
# applies is counted; `other` when none does.
CAUSE_WAIT_MS = 500
# The limits' queue's time (`queue_ms`) has two parts the slow line tells apart since the queue
# object gives its account (`queue_wait_ms`): the wait for a turn, which is the limits acting,
# and the rest, reaching the client's queue object and its answer coming back (the object's
# start, its write's confirmation: `queue_object_ms`, `queue_reach_ms`, `queue_sync_ms`). A
# line written before carries `queue_ms` alone, which cannot tell them apart.
SLOW_CAUSES = (("queued", "queued by the limits"),
               ("queue_object", "reaching the client's queue object"),
               ("queue_unsplit", "queue time, wait and reach not told apart"),
               ("publish_number", "waited for the publish number (behind a write)"),
               ("whole_table", "a sort of a whole table"),
               ("deep_offset", "a deep offset (extra passes)"),
               ("first", "a first answer after a quiet spell"),
               ("other", "other"))
# A walk of a whole table (StoreTiming.walk): by row id, in the server's order, or sorted.
WHOLE_TABLE_WALKS = ("rid", "ord")
SLOW_FIELDS = ["timestamp", "path", "size", "address", "client", "walk", _bool("synthetic"),
               _bool("first"), _num("duration_s"), _num("queue_ms"), _num("queue_wait_ms"), _num("in_force_ms"),
               _num("passes")]


def _at_least(r: dict, name: str, bound: float) -> bool:
    """Whether a figure is at least `bound`; a slow line carries `queue_ms` only when the limits
    act, `in_force_ms` only when the publish number was read and `passes` only for a list read."""
    value = r[_num(name)]
    return value is not None and float(value) >= bound


def slow_causes(r: dict) -> list[str]:
    found = []
    queue_ms, wait_ms = r[_num("queue_ms")], r[_num("queue_wait_ms")]
    if queue_ms is not None and wait_ms is None:
        if float(queue_ms) >= CAUSE_WAIT_MS:
            found.append("queue_unsplit")
    elif queue_ms is not None:
        if float(wait_ms) >= CAUSE_WAIT_MS:
            found.append("queued")
        if float(queue_ms) - float(wait_ms) >= CAUSE_WAIT_MS:
            found.append("queue_object")
    if _at_least(r, "in_force_ms", CAUSE_WAIT_MS):
        found.append("publish_number")
    walk = r["walk"] or ""
    if walk in WHOLE_TABLE_WALKS or walk.startswith("sorted:"):
        found.append("whole_table")
    if _at_least(r, "passes", 2):
        found.append("deep_offset")
    if _is_true(r[_bool("first")]):
        found.append("first")
    return found or ["other"]


def slow_requests(api: Sentry, mirror: Mirror, report: Report, hours: int) -> int:
    """Every slow request of a real client at the API Worker in the last `hours`, by cause: the
    synthetic test's, the test address's and the rig's clients (named by the client-limits
    lines' user agents) left out; per cause the requests, those over their line (2 s, 5 s for
    a bulk page) and the worst; then per Pacific day."""
    minutes = hours * 60
    agents: dict[str, str] = {}
    agents_complete = False
    for page in range(NEIGHBOUR_PAGES):
        status, body = _log_rows(api, mirror, minutes, query="event:client-limits",
                                 fields=["client", "user_agent", "count()"], sort="client", per_page=PAGE,
                                 cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"slow-requests: Sentry answered {detail(status, body)}")
            return 1
        agents |= {r["client"]: r["user_agent"] or "" for r in body["data"]}
        if len(body["data"]) < PAGE:
            agents_complete = True
            break
    rows: list = []
    complete = False
    for page in range(NEIGHBOUR_PAGES):
        status, body = _log_rows(api, mirror, minutes, query="event:slow part:api-worker", fields=SLOW_FIELDS,
                                 per_page=PAGE, cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"slow-requests: Sentry answered {detail(status, body)}")
            return 1
        rows += body["data"]
        if len(body["data"]) < PAGE:
            complete = True
            break
    synthetic = [r for r in rows if _is_true(r[_bool("synthetic")])]
    rest = [r for r in rows if not _is_true(r[_bool("synthetic")])]
    test = [r for r in rest if r["address"] == "test"]
    # A client with no client-limits line in the period is not known to be the rig's: kept.
    rig = [r for r in rest if r["address"] != "test" and _rig(agents.get(r["client"]))]
    real = [r for r in rest if r["address"] != "test" and not _rig(agents.get(r["client"]))]
    report.say(f"Slow requests of real clients at the API Worker (1 s or more), last {hours} h: {len(real):,}"
               f" (left out: {len(synthetic):,} synthetic, {len(test):,} at the test address, {len(rig):,} of the"
               " rig's clients)")
    if not complete:
        report.say(f"  more than {NEIGHBOUR_PAGES * PAGE:,} slow lines; the newest {len(rows):,} read")
    if not agents_complete:
        report.say(f"  more than {NEIGHBOUR_PAGES * PAGE:,} clients in the client-limits lines; the rig's are known"
                   f" among the first {len(agents):,} only")
    unknown = sum(1 for r in real if r["client"] not in agents)
    if unknown:
        report.say(f"  {unknown:,} of them from clients with no client-limits line in the period (a line of the last"
                   " five minutes is not written yet), counted as real")
    if not real:
        return 0

    def over(r: dict) -> bool:
        return float(r[_num("duration_s")]) > BOUND_S["bulk" if r["size"] == "bulk" else "ordinary"]

    tagged = [(r, slow_causes(r)) for r in real]
    report.say("A request counts under every cause that applies; over: past its line, 2 s (5 s for a bulk page).")
    report.say(f"  {'cause':<48} {'requests':>8} {'over':>6}  worst")
    for key, label in SLOW_CAUSES:
        of = [r for r, causes in tagged if key in causes]
        if not of:
            report.say(f"  {label:<48} {0:>8} {0:>6}")
            continue
        worst = max(of, key=lambda r: float(r[_num("duration_s")]))
        report.say(f"  {label:<48} {len(of):>8,} {sum(1 for r in of if over(r)):>6,}  {pacific(worst['timestamp'])}"
                   f"  {_secs(float(worst[_num('duration_s')]))}  {worst['path']}")
    report.say("by Pacific day:")
    days: dict = {}
    for r, causes in tagged:
        days.setdefault(_pacific_day(r["timestamp"]), []).append((r, causes))
    for (_, label), members in sorted(days.items()):
        counts = ", ".join(f"{key} {sum(1 for _, c in members if key in c):,}" for key, _ in SLOW_CAUSES)
        report.say(f"  {label}: {len(members):,} slow, {sum(1 for r, _ in members if over(r)):,} over their line;"
                   f" {counts}")
    return 0


# -- the cutover report and the quiet hours (phase 3; interfaces 16.7) ----------------------------
# The API Worker's lines carry a size, an address and `synthetic` (api-worker/src/lines), a
# boolean attribute read as `tags[synthetic,boolean]`.
SYNTHETIC = _bool("synthetic")
SIZES = ("ordinary", "bulk")
ADDRESSES = ("primary", "legacy", "test")
API_ADDRESSES = ("primary", "legacy")
# The latency targets by size: a 99th percentile of at most 2 s, 5 s for a bulk page.
BOUND_S = {"ordinary": 2.0, "bulk": 5.0}
SERVER_PATH = "server_path"
# The passed-through paths: the API Worker's family, and the server's own two families.
PASSED = (SERVER_PATH, "info", "failure_check")
# Pages of grouped rows a read of the cutover report takes at most.
CUTOVER_PAGES = 30
SUMMARY_FIELDS = (["family", "part", "size", "address", SYNTHETIC]
                  + [f"sum({_num(c)})" for c in ("count", "count_4xx", "count_5xx", "cache_hits")]
                  + [f"max({_num('max_s')})"] + [f"sum({_num(b)})" for b in BUCKETS])


def _paged(api: Sentry, mirror: Mirror, period, query: str, fields: list, sort: str, pages: int):
    """(None, rows, every row read) or (Sentry's refusal, rows so far, False): up to `pages`
    pages of the lines of `period`."""
    rows: list = []
    for page in range(pages):
        status, body = _log_rows(api, mirror, None, query=query, fields=fields, sort=sort,
                                 cursor=f"0:{page * PAGE}:0", period=period)
        if status != 200:
            return detail(status, body), rows, False
        rows += body["data"]
        if len(body["data"]) < PAGE:
            return None, rows, True
    return None, rows, False


MISMATCH_PAGES = 50


def _quantile(values: list, p: float) -> int:
    """The nearest-rank `p` quantile of a non-empty list of numbers."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * p) - 1)]


def figures_mismatch(api: Sentry, mirror: Mirror, report: Report, days: int, now: datetime) -> int:
    """The pages' note `season-figures-mismatch` of the last `days` days, by Pacific day: a page
    met an event file and a season figures file of two publishes and read the matching pair
    again (the season-file design's Choice 3). Each line is one browser's first of its UTC day
    in the share of browsers that report; its `mismatches` counts every pair the browser met
    since its previous line, so the day's sum is how often visitors waited, and `waited_ms`
    how long the read again took."""
    period = (now - timedelta(days=days), now)
    fields = ["timestamp", "waited_ms", "mismatches", "reread", "outcome", "read"]
    refused, rows, whole = _paged(api, mirror, period, "kind:season-figures-mismatch", fields, "-timestamp",
                                  MISMATCH_PAGES)
    if refused:
        report.say(f"figures-mismatch: Sentry answered {refused}")
        return 1
    if not rows:
        report.say(f"figures-mismatch: no season-figures-mismatch lines in the last {days} days")
        return 0
    by_day: dict = {}
    for r in rows:
        day = by_day.setdefault(_pacific_day(r["timestamp"]), {"browsers": 0, "met": 0, "waits": [], "status": 0})
        day["browsers"] += 1
        day["met"] += int(r["mismatches"])
        day["waits"].append(int(r["waited_ms"]))
        day["status"] += r["outcome"] == "status-line"
    report.say(f"figures-mismatch: the last {days} days by Pacific day; a line is a browser's first of its day,"
               " mismatches every pair met since that browser's previous line")
    report.say(f"{'day':<10} {'browsers':>8} {'mismatches':>10} {'wait median':>12} {'wait 90%':>9}"
               f" {'wait max':>9} {'status line':>11}")
    for (_, label), d in sorted(by_day.items()):
        w = d["waits"]
        report.say(f"{label:<10} {d['browsers']:>8} {d['met']:>10} {_quantile(w, 0.5):>9} ms"
                   f" {_quantile(w, 0.9):>6} ms {max(w):>6} ms {d['status']:>11}")
    if not whole:
        report.say(f"figures-mismatch: more lines than the {MISMATCH_PAGES * PAGE} read; the oldest days are short")
        return 1
    return 0


def _is_true(value) -> bool:
    """A boolean attribute read as `tags[name,boolean]` (_bool) on a line that need not carry
    it (the server's slow lines' `first_request`): a JSON boolean, or null without it."""
    return str(value).lower() == "true"


def _synthetic(row: dict) -> bool:
    """Whether a line of the API Worker is the synthetic test's. Every line it writes with an
    address carries `synthetic`, a JSON boolean (api-worker/src/lines); a line with no
    address was written before those attributes and carries neither. Any other value means
    the read is broken, as the bare field name's empty answer was on Sun 2026-12-20, which
    counted the synthetic test's hours as clients': the report stops, naming the field."""
    value = row[SYNTHETIC]
    if row["address"] is None and value is None:
        return False
    if not isinstance(value, bool):
        sys.exit(f"cutover-report: {SYNTHETIC} answered {value!r} on an API Worker line"
                 f" (address {row['address']!r}); every line of the API Worker with an address carries a"
                 " boolean, so the read is broken")
    return value


def _block() -> dict:
    return {"n": 0, "c4xx": 0, "c5xx": 0, "cache": 0, "cache_known": False, "max": 0.0,
            "counts": [0] * len(BUCKETS)}


def _block_add(t: dict, row: dict) -> None:
    def f(name, how="sum"):
        return float(row[f"{how}({_num(name)})"])
    t["n"] += int(f("count"))
    t["c4xx"] += int(f("count_4xx"))
    t["c5xx"] += int(f("count_5xx"))
    t["max"] = max(t["max"], f("max_s", "max"))
    t["counts"] = [a + int(f(b)) for a, b in zip(t["counts"], BUCKETS)]
    # The server's lines carry no cache figure: its block shows "-".
    if row[f"sum({_num('cache_hits')})"] is not None:
        t["cache_known"] = True
        t["cache"] += int(f("cache_hits"))


CUTOVER_HEAD = (f"{'family':<14} {'size':<9} {'block':<7} {'requests':>9} {'median':>9} {'90%':>9} {'99%':>9}"
                f" {'max':>9} {'4xx':>6} {'5xx':>6} {'cache':>6}")


def _block_row(family: str, size: str, block: str, t: dict) -> str:
    c = t["counts"]
    cache = _share(t["cache"], t["n"]) if t["cache_known"] else "-"
    return (f"{family:<14} {size:<9} {block:<7} {t['n']:>9,} {_secs(_percentile(c, 0.5, t['max'])):>9}"
            f" {_secs(_percentile(c, 0.9, t['max'])):>9} {_secs(_percentile(c, 0.99, t['max'])):>9}"
            f" {_secs(t['max']):>9} {_share(t['c4xx'], t['n']):>6} {_share(t['c5xx'], t['n']):>6} {cache:>6}")


def _share_verdict(name: str, n: int, of: int, server_n: int, server_of: int, min_sample: int) -> str:
    """A share against the server's over like hours. `above` only past what one request in
    the minimum sample can move a share (1 / min_sample: one 5xx in 100 requests against a
    server's none is no verdict), and only when the server's block holds the minimum sample
    too (the phase 3 review's finding 5)."""
    mine = _share(n, of)
    if server_of < min_sample:
        return f"{name} {mine}, too few to compare (the server's {server_of:,} requests, fewer than {min_sample:,})"
    word = "above" if n / of - server_n / server_of > 1 / min_sample else "not above"
    return f"{name} {mine}, {word} the server's {_share(server_n, server_of)}"


def _verdict(block: str, size: str, t: dict, server: dict, min_sample: int) -> str:
    """The block's verdict: `too few` under `min_sample` requests; else its 99th percentile
    against its size's bound, and its 4xx and 5xx shares against the server's over the same
    hours (``server``: its block over the bake for the copies, over the bake's hours of the
    day the block after covers for the block after; the synthetic test's hours left out of
    both)."""
    if t["n"] < min_sample:
        return f"{'':<14} verdict {block}: too few ({t['n']:,} requests, fewer than {min_sample:,})"
    p99 = _percentile(t["counts"], 0.99, t["max"])
    bound = BOUND_S[size]
    timing = f"within {bound:g} s" if p99 <= bound else f"over (99% {_secs(p99)}, the bound {bound:g} s)"
    shares = [_share_verdict(name, t[c], t["n"], server[c], server["n"], min_sample)
              for name, c in (("4xx", "c4xx"), ("5xx", "c5xx"))]
    return f"{'':<14} verdict {block}: {timing}; " + "; ".join(shares)


def _hour_starts(period) -> list[int]:
    """Epoch seconds of the start of every hour a period touches."""
    first = int(period[0].timestamp()) // 3600 * 3600
    return list(range(first, int(period[1].timestamp()), 3600))


def _periods(hours: set[int], within) -> list:
    """Runs of consecutive hours (epoch seconds of their starts) as periods, clipped to
    `within`."""
    out = []
    for h in sorted(hours):
        start = max(datetime.fromtimestamp(h, timezone.utc), within[0])
        end = min(datetime.fromtimestamp(h + 3600, timezone.utc), within[1])
        if end <= start:
            continue
        if out and out[-1][1] == start:
            out[-1] = (out[-1][0], end)
        else:
            out.append((start, end))
    return out


def _like_hours(before, after, synthetic: set[int]) -> set[int]:
    """The bake's hours at the hours of the day the period after covers, the synthetic test's
    hours left out (the phase 3 review's findings 5 and 6: like windows)."""
    of_day = {(h // 3600) % 24 for h in _hour_starts(after)}
    return {h for h in _hour_starts(before) if (h // 3600) % 24 in of_day and h not in synthetic}


# A user agent "fell to none" only when the hours of the day after held at least this many of
# its requests before, by its rate then: a Poisson count expected at 10 is 0 about one time in
# 22,000, so a client that asked in those hours and asks no more has stopped.
FELL_MIN = 10


def _hour_runs(hours: dict[int, int]) -> str:
    """Consecutive hours (epoch seconds of each hour's start, with its requests) as Pacific
    spans: `Mon 12-14 02:00 to 04:00 PT (400 requests)`."""
    runs: list[list[int]] = []
    for h in sorted(hours):
        if runs and h == runs[-1][-1] + 3600:
            runs[-1].append(h)
        else:
            runs.append([h])
    spans = []
    for r in runs:
        start = datetime.fromtimestamp(r[0], timezone.utc).astimezone(PACIFIC)
        end = datetime.fromtimestamp(r[-1] + 3600, timezone.utc).astimezone(PACIFIC)
        n = sum(hours[h] for h in r)
        spans.append(f"{start.strftime('%a %m-%d %H:%M')} to {end.strftime('%H:%M')} PT ({n:,} requests)")
    return "; ".join(spans)


def cutover_report(api: Sentry, mirror: Mirror, report: Report, at: datetime, before_hours: int,
                   after_hours: int, min_requests: int, min_sample: int, now: datetime) -> int:
    """The cutover report (interfaces 16.7): per family and size, the server's lines over the
    hours before `at`, the API Worker's lines from copies (the API addresses) over the same
    hours, and the API Worker's lines from the API addresses after `at`, each with its verdict;
    the passed-through paths apart; the synthetic test's hours; the user agents of the
    client-limits lines before and after; the refused request forms the bake did not see."""
    before = (at - timedelta(hours=before_hours), min(at, now))
    after_end = min(at + timedelta(hours=after_hours), now)
    after = (at, after_end) if after_end > at else None
    shown_after = 0 if after is None else int(round((after_end - at).total_seconds() / 3600))
    shown_before = int(round((before[1] - before[0]).total_seconds() / 3600))
    report.say(f"Cutover report at {pacific(at.isoformat())}: the server's lines and the API Worker's copies over"
               f" the {shown_before} h before, the API Worker at the API addresses over the {shown_after} h after.")
    report.say(f"Verdicts: the 99th percentile within 2 s (ordinary) or 5 s (bulk), on at least {min_sample:,}"
               " requests; the 4xx and 5xx shares against the server's over like hours, `above` past one request in"
               f" {min_sample:,}. The synthetic test's requests and hours are left out.")
    report.say("The API Worker's blocks are from its summary lines, a lower bound (an isolate that ends loses its open"
               " interval's figures); the latency verdict after the cutover is the complete client-limits lines',"
               " below the table.")

    # The synthetic test's hours inside the bake: the server's lines cannot tell its requests
    # apart, the API Worker's can, so those hours are left out of every block of the bake.
    refused, rows, complete = _paged(api, mirror, before, "event:summary part:api-worker",
                                     ["interval_start", "address", SYNTHETIC, f"sum({_num('count')})"], "interval_start",
                                     before_hours * 24 // PAGE + 2)
    if refused is not None:
        report.say(f"cutover-report: Sentry answered {refused}")
        return 1
    if not complete:
        report.say("cutover-report: not every interval of the API Worker's lines was read")
        return 1
    synthetic: dict[int, int] = {}
    for row in rows:
        if _synthetic(row):
            start = datetime.fromisoformat(row["interval_start"].replace("Z", "+00:00"))
            hour = int(start.timestamp()) // 3600 * 3600
            synthetic[hour] = synthetic.get(hour, 0) + int(float(row[f"sum({_num('count')})"]))
    bake = _periods({h for h in _hour_starts(before) if h not in synthetic}, before)

    server: dict[str, dict] = {}
    like: dict[str, dict] = {}
    copies: dict[tuple[str, str], dict] = {}
    later: dict[tuple[str, str], dict] = {}
    left_out = 0
    reads = [(p, "bake", "event:summary") for p in bake]
    if after is not None:
        reads.append((after, "after", "event:summary"))
        reads += [(p, "like", "event:summary part:server")
                  for p in _periods(_like_hours(before, after, set(synthetic)), before)]
    for period, kind, query in reads:
        refused, rows, complete = _paged(api, mirror, period, query, SUMMARY_FIELDS, "family", CUTOVER_PAGES)
        if refused is not None:
            report.say(f"cutover-report: Sentry answered {refused}")
            return 1
        if not complete:
            report.say(f"cutover-report: more than {CUTOVER_PAGES * PAGE:,} groups of summary lines; the blocks"
                       " would be short")
            return 1
        for row in rows:
            if row["part"] == "server":
                if kind != "after":
                    _block_add((server if kind == "bake" else like).setdefault(row["family"], _block()), row)
                continue
            if row["part"] != "api-worker" or _synthetic(row):
                continue
            if row["address"] is None:
                left_out += int(float(row[f"sum({_num('count')})"]))
            elif row["address"] in API_ADDRESSES:
                _block_add((copies if kind == "bake" else later).setdefault((row["family"], row["size"]), _block()),
                           row)

    worker_keys = set(copies) | set(later)
    families = {f for f, _ in worker_keys} | set(server)
    order = [f for f in FAMILIES if f in families] + sorted(f for f in families if f not in FAMILIES)
    report.say(CUTOVER_HEAD)

    def blocks(family: str, judged: bool) -> None:
        if family in server:
            report.say(_block_row(family, "all", "server", server[family]))
        if family in like:
            report.say(_block_row(family, "all", "like", like[family]))
        sizes = {s for f, s in worker_keys if f == family}
        for size in [s for s in SIZES if s in sizes] + sorted(s for s in sizes if s not in SIZES):
            for block, held, base in (("copies", copies, server), ("after", later, like)):
                t = held[(family, size)] if (family, size) in held else _block()
                report.say(_block_row(family, size, block, t))
                if judged:
                    report.say(_verdict(block, size, t, base[family] if family in base else _block(), min_sample))

    for family in order:
        if family not in PASSED:
            blocks(family, judged=True)
    report.say(f"Passed-through paths (family {SERVER_PATH}), outside the verdicts:")
    passed = [f for f in PASSED if f in families]
    if not passed:
        report.say("  none")
    for family in passed:
        blocks(family, judged=False)
    if after is not None and complete_verdict(api, mirror, report, after, min_sample):
        return 1

    report.say("synthetic test runs left out of the bake's blocks: " + (_hour_runs(synthetic) or "none"))
    if left_out:
        report.say(f"left out: {left_out:,} requests of API Worker lines with no address (written before phase 3's"
                   " lines)")

    like_periods = [] if after is None else _periods(_like_hours(before, after, set()), before)
    if _user_agents(api, mirror, report, before, after, like_periods, min_requests):
        return 1
    return _new_refused(api, mirror, report, before, after)


def complete_verdict(api: Sentry, mirror: Mirror, report: Report, after, min_sample: int) -> int:
    """The latency verdict after the cutover per size, from the client-limits lines, the
    complete record (each client's queue object writes them by an alarm, where an isolate that
    ends loses its summary lines' open interval); the rig's and the synthetic test's clients
    left out."""
    refused, rows, complete = _paged(api, mirror, after, "event:client-limits", ["user_agent"] + SIZE_FIELDS,
                                     "user_agent", CUTOVER_PAGES)
    if refused is None and not complete:
        refused = f"more than {CUTOVER_PAGES * PAGE:,} user agents"
    if refused is not None:
        report.say(f"cutover-report: the client-limits lines: {refused}")
        return 1
    report.say("Latency after the cutover, the verdict (client-limits lines, complete; the rig's and the synthetic"
               " test's clients left out):")
    by_size = _by_size([r for r in rows if not _rig(r["user_agent"]) and _figure(r, "sum", "answered") is not None])
    if by_size is None:
        report.say("  no verdict: some lines count requests in neither size (written before the split by size);"
                   " read a period that starts after the release that brought it")
        return 0
    for size in SIZES:
        counts, max_s = by_size[size]
        n, p99, bound = sum(counts), _percentile(counts, 0.99, max_s), BOUND_S[size]
        if n < min_sample:
            verdict = f"too few ({n:,} requests, fewer than {min_sample:,})"
        else:
            verdict = f"within {bound:g} s" if p99 <= bound else f"over (the bound {bound:g} s)"
        report.say(f"  {size}: {n:,} answered, median {_secs(_percentile(counts, 0.5, max_s))}, 99% {_secs(p99)},"
                   f" max {_secs(max_s)}; {verdict}")
    return 0


def _requests_by_agent(api: Sentry, mirror: Mirror, periods) -> tuple[str | None, dict[str, float]]:
    """(refusal or None, requests by user agent) of the client-limits lines of `periods`."""
    total = f"sum({_num('requests')})"
    out: dict[str, float] = {}
    for period in periods:
        refused, rows, complete = _paged(api, mirror, period, "event:client-limits", ["user_agent", total],
                                         f"-{total}", CUTOVER_PAGES)
        if refused is None and not complete:
            refused = f"more than {CUTOVER_PAGES * PAGE:,} user agents"
        if refused is not None:
            return refused, out
        for row in rows:
            ua = row["user_agent"] or ""
            out[ua] = out.get(ua, 0.0) + float(row[total])
    return None, out


def _hours(periods) -> float:
    return sum((p[1] - p[0]).total_seconds() for p in periods) / 3600


def _user_agents(api: Sentry, mirror: Mirror, report: Report, before, after, like_periods,
                 min_requests: int) -> int:
    """Each user agent with at least `min_requests` a day before: its requests a day before,
    an hour in the bake's hours of the day the period after covers (like hours), and an hour
    after. `fell to none` only when it asked none after and its rate in like hours makes at
    least FELL_MIN expected over the hours after (the phase 3 review's finding 6)."""
    refused, before_n = _requests_by_agent(api, mirror, [before])
    like_n: dict[str, float] = {}
    after_n: dict[str, float] | None = None
    if refused is None and after is not None:
        refused, like_n = _requests_by_agent(api, mirror, like_periods)
        if refused is None:
            refused, after_n = _requests_by_agent(api, mirror, [after])
    if refused is not None:
        report.say(f"cutover-report: the client-limits lines: {refused}")
        return 1
    days = _hours([before]) / 24
    report.say(f"User agents of the client-limits lines with at least {min_requests:,} requests a day before;"
               f" `fell to none` when the like hours made at least {FELL_MIN} expected after:")
    report.say(f"{'a day':>10} {'like, /h':>10} {'after, /h':>10} {'expected':>9}  user agent")
    rates = {ua: n / days for ua, n in before_n.items()}
    listed = sorted(((ua, r) for ua, r in rates.items() if r >= min_requests), key=lambda x: (-x[1], x[0]))
    like_h = _hours(like_periods)
    after_h = 0.0 if after is None else _hours([after])
    for ua, rate in listed:
        if after_n is None:
            report.say(f"{rate:>10,.0f} {'-':>10} {'-':>10} {'-':>9}  {ua or '(none)'}")
            continue
        like_rate = (like_n[ua] if ua in like_n else 0.0) / like_h if like_h else 0.0
        now = after_n[ua] if ua in after_n else 0.0
        expected = like_rate * after_h
        fell = "  fell to none" if now == 0 and expected >= FELL_MIN else ""
        report.say(f"{rate:>10,.0f} {like_rate:>10,.1f} {now / after_h:>10,.1f} {expected:>9,.0f}  {ua or '(none)'}{fell}")
    if not listed:
        report.say("  none")
    if after_n is None:
        report.say("no hours after the cutover yet: the user agents' requests after are not read")
    return 0


def _new_refused(api: Sentry, mirror: Mirror, report: Report, before, after) -> int:
    """The refused lines after the cutover whose family, status and keys no refused line of the
    bake holds, grouped by that form, the largest group first, each with its newest line."""
    title = "Refused request forms after the cutover that no refused line of the bake holds"
    if after is None:
        report.say(f"{title}: none")
        return 0
    status_field = _num("status")
    # The synthetic test's refused lines are left out on both sides: in the bake they would
    # hide a client's form, after the cutover they are no client's.
    refused, rows, complete = _paged(api, mirror, before, "event:refused",
                                     ["family", status_field, "keys", "address", SYNTHETIC, "count()"], "family",
                                     CUTOVER_PAGES)
    if refused is None and not complete:
        refused = f"more than {CUTOVER_PAGES * PAGE:,} refused forms in the bake"
    if refused is not None:
        report.say(f"cutover-report: the refused lines: {refused}")
        return 1
    # An empty set of keys may come back from Sentry as no value (believed, as a root pointer).
    seen = {(r["family"], int(float(r[status_field])), r["keys"] or "") for r in rows if not _synthetic(r)}
    refused, rows, complete = _paged(api, mirror, after, "event:refused",
                                     ["timestamp", "family", status_field, "keys", "path", "address", SYNTHETIC],
                                     "-timestamp", CUTOVER_PAGES)
    if refused is not None:
        report.say(f"cutover-report: the refused lines: {refused}")
        return 1
    groups: dict[tuple[str, int, str], list] = {}
    for r in rows:
        form = (r["family"], int(float(r[status_field])), r["keys"] or "")
        if form not in seen and not _synthetic(r):
            groups.setdefault(form, []).append(r)
    if not groups:
        report.say(f"{title}: none")
    else:
        report.say(f"{title}:")
    for (family, status, keys), members in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        newest = max(members, key=lambda r: r["timestamp"])
        n = len(members)
        report.say(f"  {family}  {status}  keys {keys or '(none)'}  {n:,} line{'' if n == 1 else 's'}, the newest"
                   f" {pacific(newest['timestamp'])}  {newest['path']}  ({newest['address']})")
    if not complete:
        report.say(f"only the newest {len(rows):,} refused lines after the cutover were read")
    return 0


# The user agents of the synthetic test and of the rig's own commands: their requests are left
# out of the quiet hours, so a run (or a catalogue, a check) cannot move the window it runs in.
OWN_USER_AGENTS = ("statbotics-synthetic-test/", "statbotics-rig")
# A path's first segment after /v3/ that names a public family (the server's `api_lines`).
PUBLIC_SEGMENTS = {f: f for f in PUBLIC} | {"team_years": "team_year", "events": "event",
                                            "team_events": "team_event", "matches": "match",
                                            "team_matches": "team_match", "years": "year"}


def own_requests(run, project: str, service: str, region: str, since: datetime) -> dict[int, int] | str:
    """The server's public requests from the synthetic test's and the rig's user agents since
    `since`, by the epoch second of each hour's start, read from the service's request logs
    (their user agent is there; the server's summary lines do not carry it); or why not."""
    agents = "|".join(OWN_USER_AGENTS)
    query = " AND ".join([
        'resource.type="cloud_run_revision"', f'resource.labels.service_name="{service}"',
        f'resource.labels.location="{region}"', f'logName="projects/{project}/logs/run.googleapis.com%2Frequests"',
        f'timestamp>="{since.strftime("%Y-%m-%dT%H:%M:%SZ")}"', f'httpRequest.userAgent=~"^({agents})"'])
    p = run(["gcloud", "--project", project, "logging", "read", query,
             "--format=json(timestamp,httpRequest.requestUrl,httpRequest.userAgent)"],
            capture_output=True, text=True)
    if p.returncode != 0:
        return f"gcloud logging read failed (exit {p.returncode}): {(p.stderr or '').strip()}"
    found: dict[int, int] = {}
    for e in json.loads(p.stdout or "[]"):
        req = e["httpRequest"]
        if not req["userAgent"].startswith(OWN_USER_AGENTS):
            raise ValueError(f"quiet-hours: the request logs answered a user agent the query left out: {req['userAgent']}")
        m = re.match(r"/v3/([a-z_]+)(/|$)", urllib.parse.urlsplit(req["requestUrl"]).path)
        if m is None or m.group(1) not in PUBLIC_SEGMENTS:
            continue
        t = datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00"))
        hour = int(t.timestamp()) // 3600 * 3600
        found[hour] = found.get(hour, 0) + 1
    return found


def parse_window(text: str) -> tuple[int, int]:
    """The synthetic test's window `HH-HH` in Pacific hours, [start, end), across midnight
    when end < start (as the runner's `--window`)."""
    if text is None:
        sys.exit("quiet-hours: --window HH-HH is needed (the synthetic test's window, SYNTHETIC_WINDOW)")
    m = re.fullmatch(r"(\d{2})-(\d{2})", text)
    if m is None or int(m.group(1)) > 23 or int(m.group(2)) > 24 or int(m.group(1)) % 24 == int(m.group(2)) % 24:
        sys.exit(f"quiet-hours: --window {text} is not a window of hours HH-HH")
    return int(m.group(1)), int(m.group(2)) % 24


# How far the latest whole day's difference may pass the earlier days' mean, in their standard
# deviations, before the window is refused on that day alone: by chance about 1 day in 40.
LATEST_DAY_DEVIATIONS = 2
# The run's pacing (the synthetic test document, "Pacing"): at the server's median answer of
# 0.13 s, about 2.6 requests a second, the server held at most a third of the time.
RUN_REQUESTS_PER_SECOND = 2.6


def _window_verdict(by_hour: dict[int, int], window: int, best: int, per_hour: list[int], hours: int,
                    days: int, start: int, end: int) -> tuple[bool, str]:
    """Whether the stated window holds, and the line that says why. The daily differences are
    the window's requests less the quietest window's, whole window against whole window, the
    latest of each paired with the latest of the other; at least 2 whole days of both are
    needed to judge. The window does not hold when (a) the mean difference is over the noise
    of the mean (the differences' sample standard deviation over the square root of their
    number), so a difference that lasts is refused, or (b) the latest whole day's difference
    is over the earlier days' mean by more than LATEST_DAY_DEVIATIONS of their standard
    deviations (with at least 2 earlier days), so a shift is refused on the first whole day it
    shows. The windows' order within the noise changes from day to day (Sun 2026-12-20 and
    Mon 12-21), so only a difference past it says the stated window is busier."""
    def total(s):
        return sum(per_hour[(s + i) % 24] for i in range(hours))

    def name(s):
        return f"{s:02d}:00 to {(s + hours) % 24:02d}:00 PT"

    def instances(s):
        out = []
        for h0 in sorted(by_hour):
            if datetime.fromtimestamp(h0, timezone.utc).astimezone(PACIFIC).hour != s:
                continue
            span = [h0 + i * 3600 for i in range(hours)]
            if span[0] >= start and span[-1] + 3600 <= end:
                out.append(sum(by_hour.get(h, 0) for h in span))
        return out[::-1]
    pairs = list(zip(instances(window), instances(best)))
    if len(pairs) < 2:
        return False, (f"quiet-hours: the window {name(window)} cannot be judged against {name(best)}:"
                       " fewer than 2 whole days of both windows read")
    if total(window) <= total(best):
        return True, f"quiet-hours: the window {name(window)} is the quietest; it holds"
    move = "; a person moves SYNTHETIC_WINDOW in the rig's Makefile"
    diffs = [w - b for w, b in pairs]  # the latest day first

    def spread(xs):
        m = sum(xs) / len(xs)
        return m, (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5
    mean, deviation = spread(diffs)
    noise = deviation / len(diffs) ** 0.5
    more = round(mean)
    requests = f"{abs(more):,} request{'' if abs(more) == 1 else 's'} a day"
    if more > noise:
        return False, (f"quiet-hours: the window {name(window)} does not hold: it has {requests} more than"
                       f" {name(best)}, over the noise of the mean, {noise:,.0f}{move}")
    if len(diffs) >= 3:
        earlier_mean, earlier_deviation = spread(diffs[1:])
        if diffs[0] - earlier_mean > LATEST_DAY_DEVIATIONS * earlier_deviation:
            return False, (f"quiet-hours: the window {name(window)} does not hold: on the latest whole day it had"
                           f" {diffs[0]:,} requests more than {name(best)}, past the earlier days' mean of"
                           f" {earlier_mean:,.0f} by more than {LATEST_DAY_DEVIATIONS} of their standard deviations"
                           f" of {earlier_deviation:,.0f}{move}")
    return True, (f"quiet-hours: the window {name(window)} holds: {name(best)} has {requests} "
                  f"{'fewer' if more >= 0 else 'more'}, within the noise of the mean, {noise:,.0f}")


def quiet_hours(api: Sentry, mirror: Mirror, report: Report, days: int, window: tuple[int, int], own,
                now: datetime) -> int:
    """The server's public API requests per Pacific hour over the last `days`, from its summary
    lines, the synthetic test's and the rig's own requests (`own`: `own_requests` for a start
    time) left out, a day on average; then the quietest window as long as `window` (the
    synthetic test's, a stated setting), midnight crossed where it is quietest; then, as the
    last line, whether `window` holds (`_window_verdict`). Exits 1 when it does not."""
    start_hour, end_hour = window
    hours = (end_hour - start_hour) % 24
    query = "event:summary part:server family:[" + ",".join(PUBLIC) + "]"
    total = f"sum({_num('count')})"
    by_hour: dict[int, int] = {}
    seen = False
    for page in range(days * 288 // PAGE + 2):
        status, body = _log_rows(api, mirror, days * 1440, query=query, fields=["interval_start", total],
                                 sort="interval_start", cursor=f"0:{page * PAGE}:0")
        if status != 200:
            report.say(f"quiet-hours: Sentry answered {detail(status, body)}")
            return 1
        for row in body["data"]:
            start = datetime.fromisoformat(row["interval_start"].replace("Z", "+00:00"))
            hour = int(start.timestamp()) // 3600 * 3600
            by_hour[hour] = by_hour.get(hour, 0) + int(float(row[total]))
            seen = True
        if len(body["data"]) < PAGE:
            break
    else:
        report.say(f"quiet-hours: more intervals than {days} days hold; not every one was read")
        return 1
    if not seen:
        report.say(f"quiet-hours: no summary lines of the server in the last {days} days")
        return 1
    since = now - timedelta(days=days)
    mine = own(since)
    if isinstance(mine, str):
        report.say(f"quiet-hours: {mine}")
        return 1
    for hour, n in mine.items():
        by_hour[hour] = by_hour.get(hour, 0) - n
    per_hour = [0] * 24
    for hour, n in by_hour.items():
        per_hour[datetime.fromtimestamp(hour, timezone.utc).astimezone(PACIFIC).hour] += n
    report.say(f"The server's public API requests per Pacific hour, a day on average over the last {days} days,"
               " the synthetic test's and the rig's own requests left out:")
    for h in range(24):
        report.say(f"  {h:02d}:00 {per_hour[h] / days:>10,.0f}")
    best = min(range(24), key=lambda s: (sum(per_hour[(s + i) % 24] for i in range(hours)), s))
    report.say(f"quiet-hours: the quietest {hours} hours: {best:02d}:00 to {(best + hours) % 24:02d}:00 PT")
    an_hour = sum(per_hour[(start_hour + i) % 24] for i in range(hours)) / days / hours
    report.say(f"quiet-hours: the window {start_hour:02d}:00 to {end_hour:02d}:00 PT has {an_hour:,.0f} public requests an"
               f" hour; the run asks the server at most about {RUN_REQUESTS_PER_SECOND * 3600:,.0f} an hour, paced to a"
               " third of its time")
    holds, line = _window_verdict(by_hour, start_hour, best, per_hour, hours, days,
                                  int(since.timestamp()) // 3600 * 3600, int(now.timestamp()))
    report.say(line)
    return 0 if holds else 1


# -- the issue list (docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md) --------
# How far back the issue list reaches: beyond the free plan's 30 days of retention.
ISSUE_PERIOD = "90d"
RESOLVED = {"status": "resolved", "statusDetails": {}}
ARCHIVED_FOR_GOOD = {"status": "ignored", "substatus": "archived_forever", "statusDetails": {}}
TITLE_MAX = 100
ISSUE_PAGE = 100  # the most issues one search answers


def _issues(api: Sentry, mirror: Mirror, query: str):
    """(status, issues) of Sentry's issue search over the mirror's two projects, one page of
    ISSUE_PAGE. No other project's issue is listed or changed."""
    return api.call("GET", f"organizations/{mirror.org}/issues/",
                    query={"query": query, "project": mirror.projects, "statsPeriod": ISSUE_PERIOD,
                           "limit": str(ISSUE_PAGE)})


def _latest(api: Sentry, org: str, issue: dict):
    """(tags, release) of an issue's latest event: the list gives neither."""
    status, ev = api.call("GET", f"organizations/{org}/issues/{issue['id']}/events/latest/")
    if status != 200:
        sys.exit(f"sentry-open: the latest event of {issue['shortId']} answered {detail(status, ev)}")
    tags = {t["key"]: t["value"] for t in ev["tags"]}
    return tags, (ev["release"] or {}).get("version")


def _change(api: Sentry, org: str, issue: dict, body: dict, report: Report) -> bool:
    status, answer = api.call("PUT", f"organizations/{org}/issues/", body, query={"id": issue["id"]})
    if status not in (200, 204):
        report.refuse(issue["shortId"], status, answer)
        return False
    return True


def _short_title(issue: dict) -> str:
    t = issue["title"]
    return t if len(t) <= TITLE_MAX else t[:TITLE_MAX - 1] + "…"


def archive_tests(api: Sentry, mirror: Mirror, report: Report, prefix: str = "") -> int:
    """Archive for good every unresolved test report (tag `kind` `test`) of the mirror's
    projects: a later test adds an event to it and opens nothing, mails nothing. Answers how
    many were archived."""
    status, found = _issues(api, mirror, "is:unresolved kind:test")
    if status != 200:
        report.refuse("test reports", status, found)
        return 0
    n = 0
    for issue in found:
        if _change(api, mirror.org, issue, ARCHIVED_FOR_GOOD, report):
            report.say(f"{prefix}archived {issue['shortId']}: a test report ({_short_title(issue)})")
            n += 1
    return n


def _failing_sources(api: Sentry, url: str) -> set[str]:
    """The sources the failure check names now, failing or standing. Exits when it gives no
    verdict: without one no alert can be judged cleared."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        status, body = status_and_body(api.opener, req, TIMEOUT_S)
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"sentry-open: the failure check did not answer ({type(e).__name__}); run make failure-check")
    if status not in (200, 503) or not isinstance(body, dict):
        sys.exit(f"sentry-open: the failure check answered {status}; run make failure-check")
    return {i["source"] for i in body["failing"] + body["standing"]}


def _age(first: str, now: datetime) -> str:
    s = int((now - datetime.fromisoformat(first.replace("Z", "+00:00"))).total_seconds())
    h = s // 3600
    return f"{s // 60} min" if h < 1 else f"{h} h" if h < 48 else f"{h // 24} d"


def open_issues(api: Sentry, mirror: Mirror, report: Report, failure_check_url: str, now: datetime) -> int:
    """Is anything wrong now? Every unresolved issue of the mirror's two projects, after two
    mechanical tidyings: a test report is archived for good, and an alert of the failure check
    (tag `reason`) whose source the failure check no longer names is resolved (its state
    cleared; a new alert reopens it as a regression). Every other issue is listed for a
    person."""
    org = mirror.org
    status, found = _issues(api, mirror, "is:unresolved")
    if status != 200:
        report.say(f"sentry-open: Sentry answered {detail(status, found)}")
        return 1
    failing = None
    listed = []
    for issue in found:
        tags, release = _latest(api, org, issue)
        if tags.get("kind") == "test":
            if _change(api, org, issue, ARCHIVED_FOR_GOOD, report):
                report.say(f"archived {issue['shortId']}: a test report ({_short_title(issue)})")
            continue
        if "reason" in tags and "source" in tags:
            if failing is None:
                failing = _failing_sources(api, failure_check_url)
            if tags["source"] not in failing:
                if _change(api, org, issue, RESOLVED, report):
                    report.say(f"resolved {issue['shortId']}: the failure check no longer names"
                               f" {tags['source']} ({_short_title(issue)})")
                continue
        listed.append((issue, release))
    for issue, release in listed:
        events = int(issue["count"])
        report.say(f"{issue['shortId']}  {issue['project']['slug']}  {events} event{'' if events == 1 else 's'}"
                   f"  first {pacific(issue['firstSeen'])} ({_age(issue['firstSeen'], now)} ago)"
                   f"  last {pacific(issue['lastSeen'])}  release {(release or 'none')[:12]}")
        report.say(f"  {_short_title(issue)}")
    if report.refused:
        report.say(f"sentry-open: refused: {', '.join(report.refused)}")
        return 1
    if len(found) >= ISSUE_PAGE:
        # The search is not paged: a full page may not be the whole list.
        report.say(f"sentry-open: {len(listed)} listed, Sentry's search gives {ISSUE_PAGE} at a time,"
                   " so more may be unresolved than are listed")
        return 1
    if not listed:
        report.say("sentry-open: nothing open")
    else:
        report.say(f"sentry-open: {len(listed)} open. Each is something wrong now: fix it, or resolve it in"
                   " Sentry with a comment saying why.")
    return 0


# The top three frames of a stall line, each its own attribute (api_lines.stack_attributes).
STALL_TOP = ["stack_00", "stack_01", "stack_02"]

# How long `logs-arrived` reads, and how often.
LOG_WAIT_S = 300
LOG_POLL_S = 15


def _parse_at(text: str | None) -> datetime:
    """The cutover's time: ISO 8601 with its zone, or exit naming --at."""
    usage_text = "an ISO 8601 time with its zone, such as 2026-12-18T08:00:00Z"
    if not text:
        sys.exit(f"sentry-cutover-report: --at is needed ({usage_text})")
    try:
        at = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        sys.exit(f"sentry-cutover-report: --at {text} is not {usage_text}")
    if at.tzinfo is None:
        sys.exit(f"sentry-cutover-report: --at {text} has no zone ({usage_text})")
    return at.astimezone(timezone.utc)


def main(argv=None, *, opener=urllib.request.urlopen, environ=os.environ, out=sys.stdout,
         now=lambda: datetime.now(timezone.utc), sleep=time.sleep, run=subprocess.run) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("setup", "usage", "recent", "recent-logs", "logs-arrived", "runs",
                                        "api-latency", "copy-differences",
                                        "limits-table", "slow-requests", "cutover-report", "quiet-hours",
                                        "figures-mismatch", "open", "archive-tests"))
    ap.add_argument("--failure-check-url", help="the failure check at the server's run.app address")
    ap.add_argument("--minutes", type=int, default=60)
    ap.add_argument("--hours", type=int, default=24, help="the period in hours (24)")
    ap.add_argument("--window", help="quiet-hours: the synthetic test's window, HH-HH in Pacific hours")
    ap.add_argument("--days", type=int, help="api-latency: a period of whole days, in place of --hours;"
                                             " quiet-hours: the days read (7)")
    ap.add_argument("--at", help="cutover-report: the cutover's time, ISO 8601 with its zone")
    ap.add_argument("--before-hours", type=int, default=72)
    ap.add_argument("--after-hours", type=int, default=24)
    ap.add_argument("--min-requests", type=int, default=100)
    ap.add_argument("--min-sample", type=int, default=100)
    ap.add_argument("--project", help="quiet-hours: the Google project whose request logs name the own requests")
    ap.add_argument("--service", help="quiet-hours: the server's Cloud Run service")
    ap.add_argument("--region", help="quiet-hours: the service's region")
    ap.add_argument("--mark")
    ap.add_argument("--expect", type=int, default=1)
    ap.add_argument("--settings", default=SETTINGS, help=argparse.SUPPRESS)
    ap.add_argument("--matchday-settings", default=MATCHDAY_SETTINGS, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    window = parse_window(args.window) if args.command == "quiet-hours" else None
    at = None
    if args.command == "cutover-report":
        at = _parse_at(args.at)
    if "SENTRY_AUTH_TOKEN" not in environ or not environ["SENTRY_AUTH_TOKEN"]:
        sys.exit("sentry-setup: missing environment variable SENTRY_AUTH_TOKEN")
    token = environ["SENTRY_AUTH_TOKEN"]
    settings = read_settings(args.settings)
    api = Sentry(settings["SENTRY_HOST"], token, opener)
    report = Report(out, token)
    if args.command == "usage":
        return usage(api, settings, report, now())
    if args.command == "setup":
        settings["MATCHDAY_SENTRY_PROJECT"] = read_matchday_project(args.matchday_settings)
        Setup(api, settings, args.settings, report, opener).run(args.failure_check_url)
        if report.refused:
            report.say(f"sentry-setup: refused: {', '.join(report.refused)}")
            return 1
        report.say("sentry-setup: ok")
        return 0
    if args.command == "open" and not args.failure_check_url:
        sys.exit("sentry-open: --failure-check-url is needed")
    if args.command == "quiet-hours" and not (args.project and args.service and args.region):
        sys.exit("quiet-hours: --project, --service and --region are needed (the request logs)")
    if args.command == "logs-arrived" and not args.mark:
        sys.exit("sentry-logs-arrived: --mark is needed")
    # Every other command reads only the mirror's two projects.
    mirror, why = mirror_projects(api, settings)
    if mirror is None:
        report.say(f"sentry-{args.command}: {why}")
        return 1
    if args.command == "recent":
        return recent(api, mirror, report, args.minutes)
    if args.command == "recent-logs":
        return recent_logs(api, mirror, report, args.minutes)
    if args.command == "runs":
        return runs(api, mirror, report, args.hours, now())
    if args.command == "api-latency":
        return api_latency(api, mirror, report, args.days * 24 if args.days else args.hours, now())
    if args.command == "copy-differences":
        return copy_differences(api, mirror, report, args.hours)
    if args.command == "limits-table":
        return limits_table(api, mirror, report, args.hours)
    if args.command == "figures-mismatch":
        return figures_mismatch(api, mirror, report, args.days or 7, now())
    if args.command == "slow-requests":
        return slow_requests(api, mirror, report, args.hours)
    if args.command == "cutover-report":
        return cutover_report(api, mirror, report, at, args.before_hours, args.after_hours, args.min_requests,
                              args.min_sample, now())
    if args.command == "quiet-hours":
        return quiet_hours(api, mirror, report, args.days or 7, window,
                           lambda since: own_requests(run, args.project, args.service, args.region, since), now())
    if args.command == "open":
        return open_issues(api, mirror, report, args.failure_check_url, now())
    if args.command == "archive-tests":
        archive_tests(api, mirror, report)
        return 1 if report.refused else 0
    return logs_arrived(api, mirror, report, args.mark, args.expect, sleep)


if __name__ == "__main__":
    sys.exit(main())
