"""Tests of sentry_setup.py against FakeSentry, a model of Sentry's interface built from the
calibration answers in testdata/sentry/ (interfaces 10, 10.1)."""
import copy
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from unittest import mock

import sentry_setup as ss

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDATA = os.path.join(HERE, "testdata", "sentry")
HOST = "https://us.sentry.io"
ORG = "christopher-hondl"
TOKEN = "sntryu_" + "f" * 64  # planted; must appear in no output or file
CHECK_URL = "https://statbotics-api-abc-uc.a.run.app/v3/data/failures"
NOW = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)


def seen(name: str) -> dict:
    """One calibration answer: {"request", "status", "headers", "body"}."""
    with open(os.path.join(TESTDATA, name + ".json")) as f:
        return json.load(f)


class FakeResponse:
    def __init__(self, status: int, body, content_type: str = "application/json", headers=None):
        self.status = status
        self.headers = {"content-type": content_type, **(headers or {})}
        if body is None:
            self._raw = b""
        elif isinstance(body, bytes):
            self._raw = body
        else:
            self._raw = json.dumps(body).encode()

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSentry:
    """Sentry's interface at `HOST`, as far as sentry_setup.py uses it, and the failure check.

    Called as `opener(request, timeout=…)`, like `urllib.request.urlopen`. `refuse` maps
    `(method, path pattern)` to `(status, body)`: a matching call is answered that way and
    changes nothing. `calls` records `(method, path, body)` of every call to Sentry.
    """

    SEEN = [
        # Calibration Mon 12-14 (testdata/sentry/, read-only calls, the empty organisation).
        "GET organizations/{org}/ answers 200 with one team, slug = the organisation's (organization.json)",
        "GET organizations/{org}/members/ answers one member, the owner, with user.id (members.json)",
        "GET organizations/{org}/projects/ answers [] before any project (projects.json)",
        "GET projects/{org}/{slug}/ answers 404 {'detail': 'Project does not exist'} (project-absent.json)",
        "GET organizations/{org}/detectors/ answers the one 'Issue Stream: All Projects' detector,"
        " type issue_stream, projectId null, linked to one workflow (detectors.json)",
        "GET organizations/{org}/workflows/ answers one workflow, the PR-ready mail (workflows.json)",
        "GET organizations/{org}/monitors/ and .../uptime/ answer [] (monitors.json, uptime.json)",
        "GET organizations/{org}/alert-rules/ and subscriptions/{org}/ answer 404 with an empty"
        " text/html body: alerting is detectors and workflows (alert-rules.json, subscription.json)",
        "GET customers/{org}/ answers billingPeriodStart 2026-12-14: the month starts on the 14th"
        " (customer.json)",
        "GET organizations/{org}/stats_v2/ answers 400 {'detail': 'No projects available'} while"
        " there is no project (stats-month.json, stats-month-errors-by-project.json)",
        # The first `make sentry-setup`, Tue 12-15 01:19 PT, read back with read-only calls
        # (testdata/sentry/after-setup-*.json). Every write below was accepted on the free plan.
        "POST teams/{org}/{team}/projects/ {'name', 'slug', 'platform', 'default_rules': false}"
        " creates the project with one active key named Default, scrubIPAddresses false (the"
        " setup's PUT then sets it true) and options['quotas:spike-protection-disabled'] false"
        " (after-setup-project-*.json, after-setup-keys-server.json)",
        "a new project gets two detectors of its own, type error ('Error Monitor') and"
        " issue_stream ('Issue Stream'), projectId its id as a string (after-setup-detectors.json)",
        "a new javascript project starts with browser-extensions, web-crawlers and"
        " filtered-transaction active and legacy-browsers active as the list of LEGACY_BROWSERS;"
        " a python project with only filtered-transaction (after-setup-filters-*.json)",
        "PUT projects/{org}/{slug}/ {'scrubIPAddresses': true} is accepted",
        "key['dsn']['public'] is the DSN (after-setup-keys-server.json)",
        "POST organizations/{org}/monitors/ creates the cron monitor (id a UUID, no 'type' in the"
        " answer, config gains failure_issue_threshold and recovery_threshold null) and a"
        " detector of type monitor_check_in_failure named as the monitor in its project"
        " (after-setup-monitors.json, after-setup-detectors.json)",
        "POST organizations/{org}/workflows/ with the shape the setup sends is accepted and GET"
        " shows it back with ids added (after-setup-workflows.json); the email action reads"
        " {'targetType': 'user', 'targetIdentifier': member.user.id}",
        "GET organizations/{org}/events/?dataset=errors answers {'data': [], 'meta': {...}}"
        " when nothing was seen (after-setup-events-recent.json)",
        # The second `make sentry-setup`, after the seeing ship, Tue 12-15 02:36 PT.
        "POST organizations/{org}/detectors/ answers 405 {'detail': 'Method \"POST\" not allowed.'}",
        "POST organizations/{org}/projects/{slug}/detectors/ with type uptime_domain_failure and"
        " the shape the setup sends creates the uptime monitor on the free plan; GET"
        " organizations/{org}/detectors/ shows it with dataSources[0].queryObj (url, method,"
        " intervalSeconds, timeoutMs, headers, body, traceSampling, responseCaptureEnabled,"
        " assertion) and config {mode, environment, downtimeThreshold, recoveryThreshold}"
        " (after-setup-uptime-detector.json)",
        # Log lines, read back Tue 12-15 07:26-07:36 PT.
        "GET organizations/{org}/events/?dataset=logs&project=-1&field=timestamp&field=project"
        "&field=severity&field=message&field=release&field=source&field=kind&field=subject"
        " answers {'data': [{'timestamp': '2026-12-15T15:30:41+00:00', ..., 'timestamp_precise'}],"
        " 'meta': {..., 'ingestion': {'status': 'idle', 'delaySeconds': 61.5}}}; an attribute a"
        " line lacks is null; dataset=ourlogs answers the same",
        "a log line becomes readable about a minute after Sentry accepted it (meta.ingestion"
        " delaySeconds about 61): a read sooner finds nothing",
        "query=message:*TEXT* keeps the lines whose message holds TEXT; query=kind:test the"
        " lines with that attribute",
        "once the proxy Worker's lines arrived (hundreds an hour), a read without"
        " sampling=HIGHEST_ACCURACY answered meta.dataScanned 'partial' and no row for"
        " query=kind:test; with it, 'full' and all seven test lines (Tue 12-15 07:47 PT)",
        # The issue list, Wed 12-16 07:55-08:10 PT (the review of every unresolved issue).
        "GET organizations/{org}/issues/?query=is:unresolved&project=-1&statsPeriod=90d answers a"
        " list of issues with id, shortId, title, status, substatus, count (a string), firstSeen,"
        " lastSeen, project {id, slug}; no tags and no release",
        "query terms TAG:VALUE (kind:step-failed subject:ship-check), has:TAG (has:reason) and"
        " is:unresolved, space-separated, all hold; they match the issue's event tags",
        "GET organizations/{org}/issues/{id}/events/latest/ answers the event with release"
        " {version, ...} and tags [{key, value}]",
        "PUT organizations/{org}/issues/?id=ID {'status': 'resolved', 'statusDetails': {}} answers"
        " 200 {'status': 'resolved', 'statusDetails': {}}; {'status': 'ignored', 'substatus':"
        " 'archived_forever', 'statusDetails': {}} answers 200 with the same; an id that is no"
        " issue answers 204 with no body",
        "statusDetails {'inRelease': VERSION} answers 400 {'code': 'release_not_found'} when the"
        " release has no event in the issue's project",
        # The filters for missing script files and hydration errors, Wed 12-16 07:12 PT.
        "a new project of either platform starts with options filters:chunk-load-error and"
        " filters:react-hydration-errors true; they are not entries of filters/"
        " (after-setup-project-*.json)",
        "PUT projects/{org}/{slug}/ {'options': {NAME: false, ...}} answers 200 and changes only"
        " the options named; the project's other options stay (after-filters-off-project-pages.json)",
        # Reads scoped to projects, Wed 12-16 10:5x PT (read-only; the organisation then held
        # statbotics-server, statbotics-pages and penguinslicer, another session's project).
        "a project's id in organizations/{org}/projects/ is a string",
        "the issue search, dataset=errors and dataset=logs with project=ID repeated answer only"
        " those projects' issues, events and lines; with project=-1, and dataset=errors with no"
        " project, every project's (4 unresolved issues of penguinslicer listed with -1, none with"
        " the mirror's two ids)",
        # The cutover report's read of the API Worker's lines, Sun 12-20 night (the progress
        # file's night of Sun 2026-12-20, on the synthetic test's run of that night).
        "a boolean attribute of the API Worker's log lines (its `synthetic`) is named"
        " tags[name,boolean] in field, and answers a JSON boolean (true on the synthetic test's"
        " lines); asked by its bare name (field=synthetic) it answers empty on every line",
    ]
    BELIEVED = [
        # From Sentry's documentation and its own tooling; not yet called for real.
        "POST organizations/{org}/spike-protections/ {'projects': [slug]} switches it on"
        " (never needed: new projects have it on)",
        "PUT projects/{org}/{slug}/filters/{id}/: {'active': true}, legacy-browsers by"
        " {'subfilters': [...]} (never needed: the pages project starts with them on)",
        "POST projects/{org}/{slug}/keys/ (never needed: each project has its Default key)",
        "PUT organizations/{org}/monitors/{slug}/ changes the cron monitor",
        "PUT organizations/{org}/detectors/{id}/ changes the uptime monitor",
        "PUT organizations/{org}/workflows/{id}/ with the shape GET shows",
        "a workflow linked to the issue stream detectors mails on a new issue in either project"
        " (read back at the first test errors, plan step 18)",
        "stats_v2 with groupBy=project&groupBy=outcome answers groups of {'by': {'project': id,"
        " 'outcome'}, 'totals': {'sum(quantity)': n}}",
        "GET organizations/{org}/events/?dataset=errors answers {'data': [{'title', 'project',"
        " 'release', 'last_seen()', 'count()'}]}",
        "query=event:finish source:tick (two attribute terms, space-separated) keeps the lines"
        " matching both, and field=outcome reads a run line's attribute as field=source does;"
        " per_page caps the rows at 100",
        # make api-latency (the API latency lines design); not yet tried on the real Sentry.
        "a numeric attribute of a log line is named tags[name,number] in field and sort;"
        " field=sum(tags[b_1,number]) with field=family&field=state sums it over the lines of"
        " each family and state, max(...) takes the largest, count() counts the lines",
        "sort=-tags[duration_s,number] orders the rows by that attribute, largest first;"
        " sort=family and sort=interval_start order by those fields",
        "cursor=0:100:0 reads the second page of 100 rows (cursor=0:N:0 skips N)",
        # Quantiles and aggregate sorts (once read by the publish probe's reader, removed at
        # phase 3's step 0; kept for phase 3's cutover report); not yet tried.
        "field=p50(tags[lookup_ms,number]), p90(...) and p99(...) give that quantile of the"
        " attribute over each group's lines, leaving out lines without it; the method (nearest"
        " rank here) is not known",
        "sort=-sum(tags[write_ms,number]) orders grouped rows by that aggregate, largest first",
        "query=event:summary part:server keeps the server's lines: the API Worker's carry"
        " part api-worker (interfaces 8)",
        # The cutover report and the quiet hours (phase 3, interfaces 16.7); not yet tried.
        "start=ISO&end=ISO in place of statsPeriod keep the lines whose timestamp is in"
        " [start, end)",
        "query=family:[a,b,c] (Sentry's search syntax for a list) keeps the lines whose"
        " attribute is any of the values",
        "a boolean attribute named tags[name,boolean] in field groups the rows by its value",
        "the server's slow lines' first_request (a Python bool) is a boolean attribute read as"
        " tags[first_request,boolean], as the API Worker's synthetic is; until make api-latency"
        " shows a 'first request' line",
    ]

    def __init__(self):
        self.org = seen("organization")["body"]
        self.members = seen("members")["body"]
        self.customer = seen("customer")["body"]
        self.detectors = copy.deepcopy(seen("detectors")["body"])
        self.workflows = copy.deepcopy(seen("workflows")["body"])
        self.projects: dict[str, dict] = {}
        self.keys: dict[str, list] = {}
        self.filters: dict[str, list] = {}
        self.monitors: dict[str, dict] = {}
        self.accepted: dict[str, int] = {}  # project slug -> accepted errors this month
        self.events: list[dict] = []
        # Log lines Sentry holds, each readable from the read with this index on (the
        # ingestion delay, counted in reads instead of seconds).
        self.log_lines: list[tuple[int, dict]] = []
        self.log_reads = 0
        self.refuse: dict[tuple[str, str], tuple[int, dict]] = {}
        self.calls: list[tuple[str, str, object]] = []
        self.stats_queries: list[dict] = []
        self.failure_check_status = 503
        self.failure_check_body: dict = {"ok": False}
        # Fields of log lines answered empty on every line, as `synthetic` asked by its bare
        # name was on Sun 12-20: a test's way to make a read come back empty.
        self.blank_fields: set[str] = set()
        # Issues, as GET organizations/{org}/issues/ answers them, each with the tags of its
        # latest event (`tags`) and that event's release (`release`), which only the
        # event read gives.
        self.issues: list[dict] = []
        self.issue_queries: list[dict] = []
        self.auth_headers: set[str] = set()
        self._next_id = 4500000000000001

    # -- the world, as tests set it up -------------------------------------------------
    def new_id(self) -> str:
        self._next_id += 1
        return str(self._next_id)

    def add_project(self, slug: str, platform: str) -> dict:
        pid = self.new_id()
        p = {"id": pid, "slug": slug, "name": slug, "platform": platform,
             "scrubIPAddresses": False, "options": {"quotas:spike-protection-disabled": False,
                                                    # As after-setup-project-*.json: both
                                                    # start on, in either platform.
                                                    "filters:chunk-load-error": True,
                                                    "filters:react-hydration-errors": True}}
        self.projects[slug] = p
        self.keys[slug] = [{"id": "k" + pid, "name": "Default", "label": "Default", "isActive": True,
                            "dsn": {"public": f"https://{pid[-8:]}abc@o1.ingest.us.sentry.io/{pid}"}}]
        # As after-setup-filters-*.json: a javascript project starts with the crawler,
        # extension and old-browser filters on, a python one with only filtered-transaction.
        js = platform == "javascript"
        self.filters[slug] = [
            {"id": "browser-extensions", "active": js},
            {"id": "filtered-transaction", "active": True},
            {"id": "legacy-browsers", "active": list(ss.LEGACY_BROWSERS) if js else False},
            {"id": "localhost", "active": False},
            {"id": "web-crawlers", "active": js}]
        # As after-setup-detectors.json: every project gets an error and an issue stream detector.
        for dtype, dname in (("error", "Error Monitor"), ("issue_stream", "Issue Stream")):
            self.detectors.append({"id": self.new_id(), "type": dtype, "name": dname, "projectId": pid,
                                   "enabled": True, "workflowIds": [], "config": {}, "dataSources": None})
        return p

    def add_monitor(self, body: dict) -> dict:
        project = self.projects[body["project"]]
        m = {"id": "be126a8b-63b9-4615-92ef-" + self.new_id()[-12:], "slug": body["slug"],
             "name": body["name"], "status": "active",
             "project": {"slug": project["slug"], "id": project["id"]},
             "config": {"failure_issue_threshold": None, "recovery_threshold": None,
                        **copy.deepcopy(body["config"])}}
        self.monitors[m["slug"]] = m
        self.detectors.append({"id": self.new_id(), "type": "monitor_check_in_failure",
                               "name": m["name"], "projectId": project["id"], "enabled": True,
                               "workflowIds": [], "config": {}, "dataSources": None})
        return m

    def add_uptime(self, body: dict) -> dict:
        d = {"id": self.new_id(), "type": body["type"], "name": body["name"],
             "projectId": body["projectId"], "enabled": body["enabled"], "workflowIds": [],
             "config": copy.deepcopy(body["config"]),
             "dataSources": [{"type": "uptime_subscription",
                              "queryObj": {**copy.deepcopy(body["dataSources"][0]),
                                           "responseCaptureEnabled": True, "assertion": None}}]}
        self.detectors.append(d)
        return d

    def add_workflow(self, body: dict) -> dict:
        w = copy.deepcopy(body)
        w["id"] = self.new_id()
        w["organizationId"] = self.org["id"]
        self.workflows.append(w)
        return w

    # -- the opener ---------------------------------------------------------------------
    def __call__(self, req, timeout=None):
        assert timeout is not None, "every call has a timeout"
        url = urllib.parse.urlsplit(req.full_url)
        method = req.get_method()
        if req.full_url.startswith(CHECK_URL):
            assert req.get_header("Authorization") is None, "the token never goes to the server"
            return self._answer(req.full_url, self.failure_check_status, self.failure_check_body)
        assert f"{url.scheme}://{url.netloc}" == HOST, req.full_url
        assert url.path.startswith("/api/0/"), url.path
        path = url.path[len("/api/0/"):]
        body = json.loads(req.data) if req.data else None
        self.auth_headers.add(req.get_header("Authorization"))
        self.calls.append((method, path, body))
        for (m, pattern), (status, answer) in self.refuse.items():
            if m == method and re.fullmatch(pattern, path):
                return self._answer(req.full_url, status, answer)
        status, answer, ctype = self.route(method, path, urllib.parse.parse_qs(url.query), body)
        return self._answer(req.full_url, status, answer, ctype)

    def _answer(self, url, status, body, ctype="application/json"):
        resp = FakeResponse(status, body, ctype)
        if status >= 400:
            raise urllib.error.HTTPError(url, status, "fake", resp.headers, io.BytesIO(resp.read()))
        return resp

    def route(self, method, path, query, body):
        o = re.escape(ORG)
        r = re.fullmatch
        if method == "GET" and r(f"organizations/{o}/", path):
            return 200, self.org, "application/json"
        if method == "GET" and r(f"organizations/{o}/members/", path):
            return 200, self.members, "application/json"
        if method == "GET" and r(f"organizations/{o}/projects/", path):
            return 200, list(self.projects.values()), "application/json"
        if method == "GET" and r(f"customers/{o}/", path):
            return 200, self.customer, "application/json"
        m = r(f"teams/{o}/([^/]+)/projects/", path)
        if method == "POST" and m:
            assert m.group(1) == self.org["teams"][0]["slug"]
            assert body["default_rules"] is False, "a project is created without Sentry's default alert"
            if body["slug"] in self.projects:
                return 409, {"detail": "A project with this slug already exists."}, "application/json"
            return 201, self.add_project(body["slug"], body["platform"]), "application/json"
        m = r(f"projects/{o}/([^/]+)/", path)
        if m:
            slug = m.group(1)
            if slug not in self.projects:
                return 404, seen("project-absent")["body"], "application/json"
            if method == "GET":
                return 200, self.projects[slug], "application/json"
            if method == "PUT":
                # Options named are merged into the project's others
                # (after-filters-off-project-pages.json).
                self.projects[slug]["options"].update(body.get("options", {}))
                self.projects[slug].update({k: v for k, v in body.items() if k != "options"})
                return 200, self.projects[slug], "application/json"
        m = r(f"projects/{o}/([^/]+)/keys/", path)
        if m and m.group(1) in self.projects:
            if method == "GET":
                return 200, self.keys[m.group(1)], "application/json"
            if method == "POST":
                pid = self.projects[m.group(1)]["id"]
                key = {"id": self.new_id(), "name": body["name"], "isActive": True,
                       "dsn": {"public": f"https://new{pid[-6:]}@o1.ingest.us.sentry.io/{pid}"}}
                self.keys[m.group(1)].append(key)
                return 201, key, "application/json"
        m = r(f"projects/{o}/([^/]+)/filters/", path)
        if method == "GET" and m and m.group(1) in self.projects:
            return 200, self.filters[m.group(1)], "application/json"
        m = r(f"projects/{o}/([^/]+)/filters/([^/]+)/", path)
        if method == "PUT" and m and m.group(1) in self.projects:
            for f in self.filters[m.group(1)]:
                if f["id"] == m.group(2):
                    f["active"] = body["subfilters"] if "subfilters" in body else body["active"]
                    return 204, None, "application/json"
        if method == "POST" and r(f"organizations/{o}/spike-protections/", path):
            for slug in body["projects"]:
                self.projects[slug]["options"]["quotas:spike-protection-disabled"] = False
            return 201, None, "application/json"
        if r(f"organizations/{o}/monitors/", path):
            if method == "GET":
                return 200, list(self.monitors.values()), "application/json"
            if method == "POST":
                return 201, self.add_monitor(body), "application/json"
        m = r(f"organizations/{o}/monitors/([^/]+)/", path)
        if method == "PUT" and m and m.group(1) in self.monitors:
            self.monitors[m.group(1)]["config"] = copy.deepcopy(body["config"])
            self.monitors[m.group(1)]["name"] = body["name"]
            return 200, self.monitors[m.group(1)], "application/json"
        if r(f"organizations/{o}/detectors/", path):
            if method == "GET":
                return 200, self.detectors, "application/json"
            if method == "POST":  # as Sentry answered Tue 12-15
                return 405, {"detail": 'Method "POST" not allowed.'}, "application/json"
        m = r(f"organizations/{o}/projects/([^/]+)/detectors/", path)
        if method == "POST" and m and m.group(1) in self.projects:
            assert body["projectId"] == self.projects[m.group(1)]["id"]
            return 201, self.add_uptime(body), "application/json"
        m = r(f"organizations/{o}/detectors/([^/]+)/", path)
        if method == "PUT" and m:
            for d in self.detectors:
                if d["id"] == m.group(1):
                    d["name"], d["enabled"] = body["name"], body["enabled"]
                    d["config"] = copy.deepcopy(body["config"])
                    d["dataSources"] = [{"type": "uptime_subscription",
                                         "queryObj": copy.deepcopy(body["dataSources"][0])}]
                    return 200, d, "application/json"
        if r(f"organizations/{o}/workflows/", path):
            if method == "GET":
                return 200, self.workflows, "application/json"
            if method == "POST":
                return 201, self.add_workflow(body), "application/json"
        m = r(f"organizations/{o}/workflows/([^/]+)/", path)
        if method == "PUT" and m:
            for w in self.workflows:
                if w["id"] == m.group(1):
                    w.update(copy.deepcopy(body))
                    return 200, w, "application/json"
        if method == "GET" and r(f"organizations/{o}/stats_v2/", path):
            self.stats_queries.append(query)
            if not self.projects:
                return 400, seen("stats-month")["body"], "application/json"
            groups = [{"by": {"project": int(self.projects[s]["id"]), "outcome": "accepted"},
                       "totals": {"sum(quantity)": n}} for s, n in self.accepted.items()]
            return 200, {"groups": groups, "intervals": []}, "application/json"
        if method == "GET" and r(f"organizations/{o}/issues/", path):
            self.issue_queries.append(query)
            limit = int(query.get("limit", ["100"])[0])  # one page (BELIEVED: at most 100, Sentry's documentation)
            scope = self.scope(query)
            found = [self.issue_answer(i) for i in self.issues
                     if (scope is None or i["project"]["slug"] in scope) and self.issue_matches(i, query)]
            return 200, found[:limit], "application/json"
        if method == "PUT" and r(f"organizations/{o}/issues/", path):
            changed = [i for i in self.issues if i["id"] in query["id"]]
            for i in changed:
                i["status"] = body["status"]
                i["substatus"] = body.get("substatus", "resolved" if body["status"] == "resolved" else None)
                i["statusDetails"] = body["statusDetails"]
            # SEEN: 200 with the new status for a known id, 204 and no body for none.
            if not changed:
                return 204, None, "application/json"
            return 200, {"status": body["status"], **({"substatus": body["substatus"]} if "substatus" in body else {}),
                         "statusDetails": body["statusDetails"]}, "application/json"
        m = r(f"organizations/{o}/issues/([0-9]+)/events/latest/", path)
        if method == "GET" and m:
            [i] = [i for i in self.issues if i["id"] == m.group(1)]
            return 200, {"release": {"version": i["release"]} if i["release"] else None,
                         "tags": [{"key": k, "value": v} for k, v in i["tags"].items()]}, "application/json"
        if method == "GET" and r(f"organizations/{o}/events/", path):
            self.stats_queries.append(query)
            if query["dataset"] == ["logs"]:
                return 200, self.logs_answer(query), "application/json"
            scope = self.scope(query)
            rows = [e for e in self.events if scope is None or e["project"] in scope]
            return 200, {"data": rows, "meta": {}}, "application/json"
        return 404, b"", "text/html; charset=utf-8"  # as alert-rules.json and subscription.json

    def add_issue(self, short: str, title: str, project: str = "statbotics-server", status: str = "unresolved",
                  count: int = 1, first: str = "2026-12-15T10:00:00Z", last: str = "2026-12-15T19:00:00Z",
                  release: str | None = "1bd565738341" + "a" * 28, **tags) -> dict:
        i = {"id": self.new_id(), "shortId": short, "title": title, "project": {"slug": project},
             "status": status, "substatus": "ongoing" if status == "unresolved" else None, "statusDetails": {},
             "count": str(count), "firstSeen": first, "lastSeen": last, "release": release, "tags": tags}
        self.issues.append(i)
        return i

    def scope(self, query: dict) -> set[str] | None:
        """The slugs of the projects a read covers: those whose ids `project` names (repeated),
        or None, every project, for -1 or no `project` (SEEN Wed 12-16)."""
        asked = query.get("project", ["-1"])
        if asked == ["-1"]:
            return None
        by_id = {p["id"]: slug for slug, p in self.projects.items()}
        assert all(a in by_id for a in asked), f"no project with id {asked}"
        return {by_id[a] for a in asked}

    @staticmethod
    def issue_answer(i: dict) -> dict:
        """An issue as the list answers it: no tags and no release (SEEN)."""
        return {k: v for k, v in i.items() if k not in ("tags", "release")}

    @staticmethod
    def issue_matches(i: dict, query: dict) -> bool:
        """Sentry's issue search, as far as the rig uses it: `is:unresolved`, `has:TAG`, `TAG:VALUE`
        (all must hold), over the latest event's tags (SEEN Wed 12-16)."""
        assert query["statsPeriod"] == [ss.ISSUE_PERIOD]
        for term in query["query"][0].split(" "):
            key, value = term.split(":", 1)
            if key == "is":
                assert value == "unresolved", term
                if i["status"] != "unresolved":
                    return False
            elif key == "has":
                if value not in i["tags"]:
                    return False
            elif i["tags"].get(key) != value:
                return False
        return True

    def add_log_line(self, message: str, readable_from: int = 0, **fields) -> None:
        row = {"timestamp": "2026-12-15T19:41:07+00:00", "project": "statbotics-server",
               "severity": "warn", "message": message, "release": None, "source": None,
               "kind": None, "subject": None, "event": None, "outcome": None,
               "timestamp_precise": 1797378067000000000, **fields}
        self.log_lines.append((readable_from, row))

    def logs_answer(self, query: dict) -> dict:
        read = self.log_reads
        self.log_reads += 1
        if query.get("sampling") != ["HIGHEST_ACCURACY"]:
            # As Sentry answered once the proxy Worker's lines arrived: a partial scan
            # that missed the rare lines asked for.
            return {"data": [], "meta": {"dataset": "logs", "dataScanned": "partial"}}
        scope = self.scope(query)
        rows = [row for at, row in self.log_lines if at <= read and (scope is None or row["project"] in scope)]
        if "start" in query or "end" in query:
            # A period by its two ends, never with statsPeriod (believed: see BELIEVED).
            assert "statsPeriod" not in query, query
            start, end = (datetime.fromisoformat(query[k][0].replace("Z", "+00:00")) for k in ("start", "end"))
            rows = [row for row in rows
                    if start <= datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")) < end]
        q = query.get("query", [""])[0]
        m = re.fullmatch(r"message:\*(.+)\*", q)
        if m:
            rows = [row for row in rows if m.group(1) in row["message"]]
        elif q:
            # Attribute terms, all of which a line must match; `key:[a,b]` any of a list
            # (believed: see BELIEVED).
            terms = [t.split(":", 1) for t in q.split(" ")]
            assert all(len(t) == 2 for t in terms), q

            def holds(row, k, v):
                if v.startswith("[") and v.endswith("]"):
                    return row.get(k) in v[1:-1].split(",")
                return row.get(k) == v
            rows = [row for row in rows if all(holds(row, k, v) for k, v in terms)]
        fields = query["field"]
        if any("(" in f for f in fields):
            rows = self._aggregate(rows, fields)
        else:
            rows = [{k: self._field(row, k) for k in fields} | {"timestamp_precise": row["timestamp_precise"]}
                    for row in rows]
        sort = query.get("sort", ["-timestamp"])[0]
        if sort != "-timestamp":
            # Believed (BELIEVED): any field asked for sorts, a numeric attribute as a number.
            rows.sort(key=lambda r: r[sort.lstrip("-")], reverse=sort.startswith("-"))
        cursor = query.get("cursor", ["0:0:0"])[0]
        offset = int(cursor.split(":")[1])
        rows = rows[offset: offset + int(query["per_page"][0])]
        return {"data": rows, "meta": {"dataset": "logs",
                                       "ingestion": {"status": "idle", "delaySeconds": 61.5}}}

    def _field(self, row: dict, field: str):
        return "" if field in self.blank_fields else self._value(row, field)

    @staticmethod
    def _value(row: dict, field: str):
        """A field of a line: an attribute by name, a numeric one as `tags[name,number]`, a
        boolean one as `tags[name,boolean]`; null when the line lacks it (SEEN). A boolean
        attribute asked by its bare name answers empty (SEEN)."""
        m = re.fullmatch(r"tags\[(\w+),(number|boolean)\]", field)
        if m:
            value = row.get(m.group(1))
            if m.group(2) == "boolean" and value is not None:
                assert isinstance(value, bool), (field, value)
            return value
        value = row.get(field)
        return "" if isinstance(value, bool) else value

    def _aggregate(self, rows: list, fields: list) -> list:
        """Rows grouped by the fields that are not functions; `sum(...)`, `max(...)` and
        `count()` over each group (believed: see BELIEVED)."""
        keys = [f for f in fields if "(" not in f]
        groups: dict = {}
        for row in rows:
            groups.setdefault(tuple(self._field(row, k) for k in keys), []).append(row)
        out = []
        for values, members in groups.items():
            result = dict(zip(keys, values))
            for f in fields:
                m = re.fullmatch(r"(sum|max|count|p50|p90|p99)\((.*)\)", f)
                if not m:
                    continue
                if m.group(1) == "count":
                    result[f] = len(members)
                    continue
                # Lines without the attribute are left out; null when none has it (believed).
                numbers = sorted(n for n in (self._value(r, m.group(2)) for r in members) if n is not None)
                if not numbers:
                    result[f] = None
                elif m.group(1) == "sum":
                    result[f] = sum(numbers)
                elif m.group(1) == "max":
                    result[f] = numbers[-1]
                else:
                    # The nearest rank (believed: Sentry's exact quantile method is not known).
                    p = int(m.group(1)[1:]) / 100
                    result[f] = numbers[max(0, math.ceil(p * len(numbers)) - 1)]
            out.append(result)
        return out

    # -- what tests read ----------------------------------------------------------------
    def writes(self) -> list[tuple[str, str, object]]:
        return [c for c in self.calls if c[0] != "GET"]


def copy_settings(dest: str) -> None:
    """ship.env copied to `dest` as it is: the setup writes into the real file's lines."""
    shutil.copy(os.path.join(HERE, "ship.env"), dest)


def complete(fake: FakeSentry) -> None:
    """Everything sentry_setup makes, already as it should be (a second run's world)."""
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as d:
        settings = os.path.join(d, "ship.env")
        copy_settings(settings)
        code = ss.main(["setup", "--failure-check-url", CHECK_URL, "--settings", settings],
                       opener=fake, environ={"SENTRY_AUTH_TOKEN": TOKEN}, out=out, now=lambda: NOW)
    assert code == 0, out.getvalue()
    fake.calls.clear()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.settings = os.path.join(self.dir, "ship.env")
        copy_settings(self.settings)
        self.fake = FakeSentry()

    def run_cmd(self, *args, env=None):
        out = io.StringIO()
        environ = {"SENTRY_AUTH_TOKEN": TOKEN} if env is None else env
        code = ss.main([*args, "--settings", self.settings], opener=self.fake, environ=environ,
                       out=out, now=lambda: NOW)
        return code, out.getvalue()

    def setup(self):
        return self.run_cmd("setup", "--failure-check-url", CHECK_URL)

    OTHER = "penguinslicer"

    def organisation(self):
        """The organisation as on Wed 12-16: the mirror's two projects and another session's."""
        for slug, platform in (("statbotics-server", "python"), ("statbotics-pages", "javascript"),
                               (self.OTHER, "javascript")):
            if slug not in self.fake.projects:
                self.fake.add_project(slug, platform)

    def mirror_ids(self) -> list[str]:
        return sorted(self.fake.projects[s]["id"] for s in ("statbotics-server", "statbotics-pages"))

    def assert_mirror_only(self, queries):
        """Every read named the mirror's two projects, and no other."""
        self.assertTrue(queries)
        for q in queries:
            self.assertEqual(sorted(q["project"]), self.mirror_ids(), q)


class SetupTests(Base):
    def test_setup_creates_what_is_absent(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "sentry-setup: ok")
        server, pages = self.fake.projects["statbotics-server"], self.fake.projects["statbotics-pages"]
        self.assertEqual((server["platform"], pages["platform"]), ("python", "javascript"))
        self.assertTrue(server["scrubIPAddresses"] and pages["scrubIPAddresses"])
        active = {f["id"] for f in self.fake.filters["statbotics-pages"] if f["active"]}
        self.assertLessEqual({"web-crawlers", "browser-extensions", "legacy-browsers"}, active)
        self.assertFalse(any(f["active"] for f in self.fake.filters["statbotics-server"]
                             if f["id"] in ss.PAGES_FILTERS))
        cron = self.fake.monitors["location-tables"]
        self.assertEqual(cron["project"]["slug"], "statbotics-server")
        self.assertLessEqual({"schedule_type": "crontab", "schedule": "17 14 * * 1", "checkin_margin": 30,
                              "max_runtime": 30, "timezone": "UTC"}.items(), cron["config"].items())
        [uptime] = [d for d in self.fake.detectors if d["type"] == "uptime_domain_failure"]
        self.assertEqual(uptime["projectId"], server["id"])
        q = uptime["dataSources"][0]["queryObj"]
        self.assertEqual((q["url"], q["intervalSeconds"], q["timeoutMs"]), (CHECK_URL, 300, 30000))
        self.assertEqual((uptime["config"]["downtimeThreshold"], uptime["config"]["recoveryThreshold"]), (2, 1))
        [mail] = [w for w in self.fake.workflows if w["name"] == ss.WORKFLOW_NAME]
        # The rehearsal's project is made like the server's, and its own stream is in no alert.
        matchday = self.fake.projects["statbotics-matchday"]
        self.assertEqual((matchday["platform"], matchday["scrubIPAddresses"]), ("python", True))
        streams = {d["id"] for d in self.fake.detectors if d["type"] == "issue_stream"
                   and d["projectId"] != matchday["id"]}
        self.assertEqual(len(streams), 3)  # the organisation's and each mirror project's
        cron_detector = next(d["id"] for d in self.fake.detectors if d["type"] == "monitor_check_in_failure")
        self.assertEqual(set(mail["detectorIds"]), streams | {uptime["id"], cron_detector})
        self.assertFalse(any(d["id"] in mail["detectorIds"] for d in self.fake.detectors if d["type"] == "error"))
        [action] = mail["actionFilters"][0]["actions"]
        self.assertEqual((action["type"], action["config"]["targetType"], action["config"]["targetIdentifier"]),
                         ("email", "user", "100002"))  # the organisation's one member (members.json)
        for item in ("project statbotics-server: created", "cron monitor location-tables: created",
                     "uptime monitor: created", "alerts: created"):
            self.assertIn(item, out)

    def test_setup_switches_the_missing_script_and_hydration_filters_off_in_the_pages_project(self):
        self.fake.add_project("statbotics-pages", "javascript")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn(("PUT", f"projects/{ORG}/statbotics-pages/",
                       {"options": {"filters:chunk-load-error": False, "filters:react-hydration-errors": False}}),
                      self.fake.calls)
        opts = self.fake.projects["statbotics-pages"]["options"]
        self.assertEqual((opts["filters:chunk-load-error"], opts["filters:react-hydration-errors"]), (False, False))
        self.assertEqual(opts["quotas:spike-protection-disabled"], False)  # merged, not replaced
        self.assertIn("filter chunk-load-error statbotics-pages: changed (off)", out)
        self.assertIn("filter react-hydration-errors statbotics-pages: changed (off)", out)
        # The server project's are left as Sentry made them: they match only JavaScript's errors.
        self.assertTrue(self.fake.projects["statbotics-server"]["options"]["filters:chunk-load-error"])

    def test_setup_catches_one_filter_switched_back_on(self):
        complete(self.fake)
        self.fake.projects["statbotics-pages"]["options"]["filters:react-hydration-errors"] = True
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.fake.writes(), [
            ("PUT", f"projects/{ORG}/statbotics-pages/", {"options": {"filters:react-hydration-errors": False}})])
        self.assertIn("filter chunk-load-error statbotics-pages: found (off)", out)
        self.assertIn("filter react-hydration-errors statbotics-pages: changed (off)", out)

    def test_setup_spike_protection_is_switched_on_where_it_is_off(self):
        self.fake.add_project("statbotics-pages", "javascript")["options"]["quotas:spike-protection-disabled"] = True
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn(("POST", f"organizations/{ORG}/spike-protections/", {"projects": ["statbotics-pages"]}),
                      self.fake.calls)
        self.assertIn("spike protection statbotics-pages: changed", out)
        self.assertIn("spike protection statbotics-server: found", out)

    def test_setup_corrects_what_differs_and_changes_nothing_else(self):
        complete(self.fake)
        self.fake.projects["statbotics-server"]["scrubIPAddresses"] = False
        self.fake.filters["statbotics-pages"][0]["active"] = False  # browser-extensions
        self.fake.monitors["location-tables"]["config"]["checkin_margin"] = 5
        uptime = next(d for d in self.fake.detectors if d["type"] == "uptime_domain_failure")
        uptime["dataSources"][0]["queryObj"]["intervalSeconds"] = 60
        mail = next(w for w in self.fake.workflows if w["name"] == ss.WORKFLOW_NAME)
        mail["detectorIds"] = mail["detectorIds"][:1]
        before_detectors = copy.deepcopy([d for d in self.fake.detectors if d["id"] != uptime["id"]])
        before_others = copy.deepcopy([w for w in self.fake.workflows if w["name"] != ss.WORKFLOW_NAME])
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        writes = [(m, p) for m, p, _ in self.fake.writes()]
        self.assertEqual(sorted(writes), sorted([
            ("PUT", f"projects/{ORG}/statbotics-server/"),
            ("PUT", f"projects/{ORG}/statbotics-pages/filters/browser-extensions/"),
            ("PUT", f"organizations/{ORG}/monitors/location-tables/"),
            ("PUT", f"organizations/{ORG}/detectors/{uptime['id']}/"),
            ("PUT", f"organizations/{ORG}/workflows/{mail['id']}/"),
        ]))
        self.assertEqual(self.fake.writes()[0][2], {"scrubIPAddresses": True})
        self.assertIn("project statbotics-server: changed (scrubIPAddresses)", out)
        self.assertIn("cron monitor location-tables: changed", out)
        self.assertIn("project statbotics-pages: found", out)
        self.assertEqual([d for d in self.fake.detectors if d["id"] != uptime["id"]], before_detectors)
        self.assertEqual([w for w in self.fake.workflows if w["name"] != ss.WORKFLOW_NAME], before_others)

    def test_setup_run_again_changes_nothing(self):
        self.assertEqual(self.setup()[0], 0)
        self.fake.calls.clear()
        with open(self.settings) as f:
            before = f.read()
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.fake.writes(), [])
        self.assertNotIn("created", out)
        self.assertNotIn("changed", out)
        self.assertIn("SENTRY_DSN_SERVER: found", out)
        with open(self.settings) as f:
            self.assertEqual(f.read(), before)

    def test_setup_fails_naming_what_sentry_refuses(self):
        self.fake.refuse[("POST", f"organizations/{ORG}/spike-protections/")] = (
            403, {"detail": "You do not have permission to perform this action."})
        self.fake.refuse[("POST", f"organizations/{ORG}/projects/statbotics-server/detectors/")] = (
            400, {"dataSources": ["Uptime monitors are limited on your plan."]})
        self.fake.add_project("statbotics-server", "python")["options"]["quotas:spike-protection-disabled"] = True
        code, out = self.setup()
        self.assertEqual(code, 1)
        self.assertIn("spike protection statbotics-server: refused (403: You do not have permission", out)
        self.assertIn("uptime monitor: refused (400: dataSources: Uptime monitors are limited", out)
        self.assertEqual(out.splitlines()[-1],
                         "sentry-setup: refused: spike protection statbotics-server, uptime monitor")
        # Everything else is still made.
        self.assertIn("location-tables", self.fake.monitors)
        self.assertTrue(any(w["name"] == ss.WORKFLOW_NAME for w in self.fake.workflows))

    def test_setup_a_refused_project_skips_what_depends_on_it(self):
        self.fake.refuse[("POST", f"teams/{ORG}/[^/]+/projects/")] = (403, {"detail": "Project limit"})
        ss.write_setting(self.settings, "SENTRY_DSN_SERVER", "")
        code, out = self.setup()
        self.assertEqual(code, 1)
        self.assertIn("project statbotics-server: refused (403: Project limit)", out)
        self.assertIn("cron monitor location-tables: not made (no project statbotics-server)", out)
        self.assertEqual([c for c in self.fake.writes() if not c[1].startswith("teams/")], [])
        with open(self.settings) as f:
            self.assertIn("SENTRY_DSN_SERVER=\n", f.read())

    def test_the_token_appears_in_no_output_or_file(self):
        self.fake.refuse[("PUT", f"projects/{ORG}/[^/]+/")] = (403, {"detail": f"bad token {TOKEN}"})
        self.fake.add_project("statbotics-server", "python")
        code, out = self.setup()
        self.assertEqual(code, 1)
        self.assertEqual(self.fake.auth_headers, {f"Bearer {TOKEN}"})
        self.assertNotIn(TOKEN, out)
        self.assertIn("[removed]", out)
        for root, _, files in os.walk(self.dir):
            for name in files:
                with open(os.path.join(root, name), "rb") as f:
                    self.assertNotIn(TOKEN.encode(), f.read(), name)

    def test_a_missing_token_fails_naming_it(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cmd("setup", "--failure-check-url", CHECK_URL, env={})
        self.assertIn("SENTRY_AUTH_TOKEN", str(e.exception.code))
        self.assertEqual(self.fake.calls, [])

    def test_the_uptime_monitor_is_created_only_when_the_failure_check_answers_200_or_503(self):
        for status, made in ((404, False), (500, False), (200, True)):
            with self.subTest(status=status):
                self.fake = FakeSentry()
                self.fake.failure_check_status = status
                code, out = self.setup()
                self.assertEqual(code, 0, out)
                uptimes = [d for d in self.fake.detectors if d["type"] == "uptime_domain_failure"]
                self.assertEqual(bool(uptimes), made)
                if not made:
                    self.assertIn(f"uptime monitor: not created (the failure check answered {status})", out)
                    mail = next(w for w in self.fake.workflows if w["name"] == ss.WORKFLOW_NAME)
                    self.assertEqual(len(mail["detectorIds"]), 4)  # three issue streams and cron
        self.fake = FakeSentry()
        code, out = self.run_cmd("setup")
        self.assertIn("uptime monitor: not created (no --failure-check-url)", out)

    def test_it_writes_the_two_dsns_into_the_rig_settings_file(self):
        with open(self.settings) as f:
            before = f.read().splitlines()
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        with open(self.settings) as f:
            after = f.read().splitlines()
        server = self.fake.keys["statbotics-server"][0]["dsn"]["public"]
        pages = self.fake.keys["statbotics-pages"][0]["dsn"]["public"]
        matchday = self.fake.keys["statbotics-matchday"][0]["dsn"]["public"]
        expected = [f"SENTRY_DSN_SERVER={server}" if l.startswith("SENTRY_DSN_SERVER=") else
                    f"SENTRY_DSN_PAGES={pages}" if l.startswith("SENTRY_DSN_PAGES=") else
                    f"SENTRY_DSN_MATCHDAY={matchday}" if l.startswith("SENTRY_DSN_MATCHDAY=") else l for l in before]
        self.assertEqual(after, expected)
        self.assertIn("SENTRY_DSN_SERVER: changed", out)
        self.assertIn("SENTRY_DSN_MATCHDAY: changed", out)

    def test_the_fakes_world_after_setup_matches_the_real_one(self):
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        for slug, name in (("statbotics-pages", "pages"), ("statbotics-server", "server")):
            real = {f["id"]: f["active"] for f in seen(f"after-setup-filters-{name}")["body"]}
            self.assertEqual({f["id"]: f["active"] for f in self.fake.filters[slug]}, real, slug)
        real_opts = seen("after-filters-off-project-pages")["body"]["options"]
        fake_opts = self.fake.projects["statbotics-pages"]["options"]
        self.assertEqual({k: fake_opts[k] for k in fake_opts if k in real_opts},
                         {k: real_opts[k] for k in fake_opts if k in real_opts})
        real_detectors = sorted((d["type"], d["name"], d["projectId"] is None)
                                for d in seen("after-setup-detectors")["body"])
        # The calibration predates the rehearsal's project: its detectors are left out.
        matchday_id = self.fake.projects["statbotics-matchday"]["id"]
        fake_detectors = sorted((d["type"], d["name"], d["projectId"] is None) for d in self.fake.detectors
                                if d["type"] != "uptime_domain_failure"  # not made at the first setup
                                and d["projectId"] != matchday_id)
        self.assertEqual(fake_detectors, real_detectors)
        [real_monitor] = seen("after-setup-monitors")["body"]
        self.assertEqual(self.fake.monitors["location-tables"]["config"], real_monitor["config"])
        real_mail = next(w for w in seen("after-setup-workflows")["body"] if w["name"] == ss.WORKFLOW_NAME)
        fake_mail = next(w for w in self.fake.workflows if w["name"] == ss.WORKFLOW_NAME)
        self.assertEqual(len(fake_mail["detectorIds"]), len(real_mail["detectorIds"]) + 1)  # + uptime

    def test_a_missing_setting_fails_naming_it(self):
        with open(self.settings, "w") as f:
            f.write("SENTRY_HOST=https://us.sentry.io\n")
        with self.assertRaises(SystemExit) as e:
            self.setup()
        self.assertIn("SENTRY_ORG", str(e.exception.code))


class UsageTests(Base):
    def test_usage_prints_each_projects_accepted_errors_of_5000(self):
        complete(self.fake)
        self.fake.accepted = {"statbotics-server": 12, "statbotics-pages": 1234}
        code, out = self.run_cmd("usage")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), [
            "Sentry errors accepted since Mon 12-14 (the billing month starts 2026-12-14):",
            "statbotics-server: 12 of 5,000",
            "statbotics-pages: 1,234 of 5,000",
            "the mirror: 1,246 of 5,000",
            # The rehearsal's project counts against the organisation's limit and is named so.
            "statbotics-matchday: 0 (not the mirror's)",
            "the organisation: 1,246 of 5,000 (the free plan's limit counts every project's errors)",
        ])
        [q] = self.fake.stats_queries
        self.assertEqual(q["start"], ["2026-12-14T00:00:00Z"])
        self.assertEqual(q["end"], ["2026-12-15T20:00:00Z"])
        self.assertEqual(q["category"], ["error"])
        self.assertEqual(sorted(q["groupBy"]), ["outcome", "project"])

    def test_usage_shows_the_whole_organisation_s_count_and_the_mirror_s_share(self):
        # The plan's 5,000 is the organisation's, so another project's errors count against
        # it too: shown, and named as not the mirror's.
        self.organisation()
        self.fake.accepted = {"statbotics-server": 12, "statbotics-pages": 1234, self.OTHER: 40}
        code, out = self.run_cmd("usage")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[1:], [
            "statbotics-server: 12 of 5,000",
            "statbotics-pages: 1,234 of 5,000",
            "the mirror: 1,246 of 5,000",
            "penguinslicer: 40 (not the mirror's)",
            "the organisation: 1,286 of 5,000 (the free plan's limit counts every project's errors)",
        ])
        self.assertEqual(self.fake.writes(), [])

    def test_usage_with_no_project_fails(self):
        code, out = self.run_cmd("usage")
        self.assertEqual(code, 1)
        self.assertIn("no projects", out)

    def test_recent_prints_title_project_release_and_last_seen(self):
        self.organisation()
        self.fake.events = [{"title": "Test report from the server (release 0123456789ab)", "project": "statbotics-server",
                             "release": "0123456789ab" + "c" * 28, "last_seen()": "2026-12-15T19:41:07+00:00",
                             "count()": 2},
                            {"title": "TypeError: another project's", "project": self.OTHER, "release": None,
                             "last_seen()": "2026-12-15T19:42:07+00:00", "count()": 1}]
        code, out = self.run_cmd("recent", "--minutes", "30")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), [
            "Tue 12-15 11:41 PT  statbotics-server  0123456789ab  Test report from the server (release 0123456789ab) (2)",
        ])
        [q] = self.fake.stats_queries
        self.assertEqual(q["statsPeriod"], ["30m"])
        self.assertEqual(sorted(q["field"]), ["count()", "last_seen()", "project", "release", "title"])
        self.assert_mirror_only([q])

    def test_recent_with_nothing_says_so(self):
        self.organisation()
        code, out = self.run_cmd("recent", "--minutes", "60")
        self.assertEqual((code, out), (0, "sentry-recent: nothing in the last 60 minutes\n"))


class LogTests(Base):
    def run_logs(self, *args):
        out = io.StringIO()
        code = ss.main([*args, "--settings", self.settings], opener=self.fake,
                       environ={"SENTRY_AUTH_TOKEN": TOKEN}, out=out, now=lambda: NOW,
                       sleep=self.slept.append, run=self.gcloud)
        return code, out.getvalue()

    def gcloud(self, cmd, capture_output, text):
        """The server's request logs as `gcloud logging read` gives them: `self.requests`."""
        self.gcloud_calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(self.requests), stderr="")

    def request(self, ts, path, user_agent):
        self.requests.append({"timestamp": ts, "httpRequest": {
            "requestUrl": f"https://statbotics-api-abc.a.run.app{path}", "userAgent": user_agent}})

    def setUp(self):
        super().setUp()
        self.slept: list[float] = []
        self.requests: list[dict] = []
        self.gcloud_calls: list[list[str]] = []
        self.organisation()

    def test_recent_logs_prints_time_project_level_source_and_message(self):
        self.fake.add_log_line("tick: tba-unavailable 2027casf", source="tick", kind="tba-unavailable",
                               release="0123456789ab" + "c" * 28)
        self.fake.add_log_line("GET https://api-statbotics.popcornpenguins.com/v3/teams?limit=5",
                               severity="info", source="cloudflare-workers-observability")
        self.fake.add_log_line("another project's line", project=self.OTHER, source="tick")
        code, out = self.run_logs("recent-logs", "--minutes", "30")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), [
            "Tue 12-15 11:41 PT  statbotics-server  warn  tick  tick: tba-unavailable 2027casf",
            "Tue 12-15 11:41 PT  statbotics-server  info  cloudflare-workers-observability"
            "  GET https://api-statbotics.popcornpenguins.com/v3/teams?limit=5",
        ])
        [q] = self.fake.stats_queries
        self.assertEqual((q["dataset"], q["statsPeriod"]), (["logs"], ["30m"]))
        self.assert_mirror_only([q])

    def test_runs_api_latency_and_logs_arrived_read_only_the_mirror_s_lines(self):
        # Another project's lines with the same attributes would count as the mirror's.
        self.fake.add_log_line("tick finished in 900 s: elsewhere", project=self.OTHER, severity="info",
                               source="tick", event="finish", outcome="failed")
        self.fake.add_log_line("job-tba-sweep skipped: elsewhere", project=self.OTHER, severity="info",
                               source="job-tba-sweep", event="skipped")
        self.summary("2026-12-15T19:00:00Z", "match", "none", {"b_0_1": 6}, 0.1)
        self.fake.add_log_line("API latency: match", project=self.OTHER, severity="info", event="summary",
                               family="match", state="none", interval_start="2026-12-15T19:00:00Z", interval_s=300,
                               instance="x", count=4, count_4xx=0, count_5xx=4, count_429=0, max_s=99.0,
                               **({b: 0 for b in ss.BUCKETS} | {"b_inf": 4}))
        self.fake.add_log_line("Test log line elsewhere st-9", project=self.OTHER)
        code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        rows = {line.split()[0]: line.split() for line in out.splitlines()[1:-1]}
        self.assertEqual(rows["tick"][1:7], ["0", "0", "0", "0", "-", "none"])
        self.assertEqual(out.splitlines()[-1], "skipped as busy: none")
        code, out = self.run_logs("api-latency", "--hours", "1")
        self.assertEqual(code, 0, out)
        match = next(line.split() for line in out.splitlines() if line.startswith("match "))
        self.assertEqual(match[1:3], ["server", "6"])
        self.assertNotIn("99.0", out)
        code, out = self.run_logs("logs-arrived", "--mark", "st-9", "--expect", "1")
        self.assertEqual(code, 1, out)
        self.assert_mirror_only(self.fake.stats_queries)
        self.assertEqual(self.fake.writes(), [])

    def test_recent_logs_with_nothing_says_so(self):
        code, out = self.run_logs("recent-logs", "--minutes", "60")
        self.assertEqual((code, out), (0, "sentry-recent-logs: no log lines in the last 60 minutes\n"))

    def test_logs_arrived_waits_out_sentrys_ingestion_delay(self):
        # Readable only from the third read, as a line is about a minute after it was accepted.
        self.fake.add_log_line("Test log line from the server (release 0123456789ab) st-1", readable_from=2)
        self.fake.add_log_line("Test log line from the deploy rig (release 0123456789ab) st-1", readable_from=2)
        self.fake.add_log_line("Test log line from the deploy rig (release 0123456789ab) st-0")  # an earlier test's
        code, out = self.run_logs("logs-arrived", "--mark", "st-1", "--expect", "2")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.slept, [ss.LOG_POLL_S] * 2)
        self.assertEqual(out.splitlines()[-1], "sentry-logs-arrived: 2 of 2 log lines marked st-1 arrived")
        self.assertIn("Test log line from the server (release 0123456789ab) st-1", out)
        self.assertNotIn("st-0", out)
        self.assertEqual(self.fake.stats_queries[0]["query"], ["message:*st-1*"])

    def test_runs_prints_each_source_s_finish_lines_and_the_busy_skips(self):
        for msg, outcome in [("tick finished in 14 s: 2 probes, nothing changed", "ok"),
                             ("tick finished in 3 s: idle, nothing probed", "ok")]:
            self.fake.add_log_line(msg, severity="info", source="tick", event="finish", outcome=outcome)
        self.fake.add_log_line("cycle-current stopped after 212 s: could not write manifest",
                               severity="info", source="cycle-current", event="finish", outcome="stopped")
        self.fake.add_log_line("cycle-current started (tick)", severity="info", source="cycle-current",
                               event="start")
        self.fake.add_log_line("job-tba-sweep skipped (scheduler): pipeline busy", severity="info",
                               source="job-tba-sweep", event="skipped")
        for i in range(101):
            self.fake.add_log_line(f"job-icon-update finished in {i} s: 0 icon files and 0 sheets written",
                                   severity="info", source="job-icon-update", event="finish", outcome="ok")
        code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0].split(), ["source", "runs", "ok", "failed", "stopped", "slowest",
                                            "last", "finish"])
        rows = {line.split()[0]: line.split() for line in lines[1:-1]}
        self.assertEqual(rows["tick"][1:7], ["2", "2", "0", "0", "14", "s"])
        self.assertEqual(rows["cycle-current"][1:7], ["1", "0", "0", "1", "212", "s"])
        self.assertEqual(rows["cycle-trailing"][1:7], ["0", "0", "0", "0", "-", "none"])
        # Past one page, every line of the period is read and counted.
        self.assertEqual(rows["job-icon-update"][1:3], ["101", "101"])
        # Every source with runs, the row store's fill, the replay and the season figures
        # fill among them, the match-day watcher's three (watcher, watcher-nightly, starter) and
        # past-season runs, and the writer switch's adoption and return job
        # (writer-switch-jobs); not writer-switch, which no process runs under.
        self.assertEqual(len(rows), 16)
        self.assertEqual(rows["writer-switch-jobs"][1:7], ["0", "0", "0", "0", "-", "none"])
        self.assertEqual(rows["past-season-run"][1:7], ["0", "0", "0", "0", "-", "none"])
        self.assertNotIn("writer-switch", rows)
        self.assertEqual(rows["job-season-figures-fill"][1:7], ["0", "0", "0", "0", "-", "none"])
        self.assertEqual([rows[s][1] for s in ("watcher", "watcher-nightly", "starter")], ["0", "0", "0"])
        self.assertEqual(rows["job-row-store-fill"][1:7], ["0", "0", "0", "0", "-", "none"])
        self.assertEqual(lines[-1], "skipped as busy: job-tba-sweep 1")
        self.assertEqual(self.fake.stats_queries[0]["query"], ["event:finish source:tick"])
        self.assertEqual((self.fake.stats_queries[0]["start"], self.fake.stats_queries[0]["end"]),
                         (["2026-12-14T20:00:00Z"], ["2026-12-15T20:00:00Z"]))

    def test_runs_counts_failures_older_than_the_newest_hundred_lines(self):
        # Thu 12-17: 62 ticks failed in a row, then 100 more ticks ended ok; reading only
        # the newest 100 lines showed no failure at all.
        for i in range(100):
            self.fake.add_log_line(f"tick finished in 1 s: idle, nothing probed #{i}", severity="info",
                                   source="tick", event="finish", outcome="ok")
        for i in range(62):
            self.fake.add_log_line("tick failed after 25 s: the row store has been owed row_store/2026",
                                   severity="info", source="tick", event="finish", outcome="failed")
        code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        tick = next(line.split() for line in out.splitlines() if line.startswith("tick "))
        self.assertEqual(tick[1:7], ["162", "100", "62", "0", "25", "s"])
        self.assertNotIn("not read", out)

    def test_runs_prints_the_publish_step_s_figures_of_the_runs_whose_step_planned(self):
        # Cutover condition (ii) reads a day of these: a publish after a scored match fits its
        # budget, and no row-store-owed of the changed kind stands.
        self.fake.add_log_line("cycle-current finished in 40 s: partial, 30 files written of 40 built",
                               severity="info", source="cycle-current", event="finish", outcome="ok",
                               row_store_plan_s=1.5, row_store_send_s=6.0, row_store_digested=2522,
                               note_kinds="", failure_kinds="")
        self.fake.add_log_line("cycle-current finished in 90 s: full, 900 files written of 900 built"
                               " (notes: row-store-behind)", severity="info", source="cycle-current",
                               event="finish", outcome="ok", row_store_plan_s=4.0, row_store_send_s=15.0,
                               row_store_digested=40293, note_kinds="row-store-behind:1", failure_kinds="")
        self.fake.add_log_line("tick failed after 20 s: the row store has been owed row_store/2026/changed"
                               " for over 15 min", severity="info", source="tick", event="finish",
                               outcome="failed", row_store_plan_s=2.5, row_store_send_s=12.0,
                               row_store_digested=0, note_kinds="", failure_kinds="row-store-owed:1")
        self.fake.add_log_line("tick finished in 1 s: idle, nothing probed", severity="info", source="tick",
                               event="finish", outcome="ok", note_kinds="", failure_kinds="")
        code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        at = lines.index("row store step, the runs whose publish step planned:")
        self.assertEqual(lines[at - 1], "skipped as busy: none")
        self.assertEqual(lines[at + 1:], [
            "  tick                 1 planned  plan_s p50 2.5 max 2.5  send_s max 12.0  digested max 0"
            "  row-store-behind 0  row-store-owed 15 min 1, 26 h 0",
            "  cycle-current        2 planned  plan_s p50 1.5 max 4.0  send_s max 15.0  digested max 40,293"
            "  row-store-behind 1  row-store-owed 15 min 0, 26 h 0",
        ])

    def test_runs_prints_no_publish_step_lines_when_no_run_planned(self):
        self.fake.add_log_line("tick finished in 1 s: idle, nothing probed", severity="info", source="tick",
                               event="finish", outcome="ok")
        code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        self.assertNotIn("row store step", out)

    def test_runs_says_plainly_when_a_source_has_more_lines_than_it_reads(self):
        for i in range(150):
            self.fake.add_log_line(f"tick finished in 1 s: idle, nothing probed #{i}", severity="info",
                                   source="tick", event="finish", outcome="ok")
        with mock.patch.object(ss, "RUN_PAGES", 1):
            code, out = self.run_logs("runs", "--hours", "24")
        self.assertEqual(code, 0, out)
        tick = next(line.split() for line in out.splitlines() if line.startswith("tick "))
        self.assertEqual(tick[1:3], ["100+", "100"])
        self.assertIn("tick: more than 100 finish lines in the last 24 h; only the newest 100 were read and"
                      " counted, the older ones were not", out)

    def summary(self, start, family, state, buckets, max_s, c5xx=0, c429=0, after=0, stalled_s=0.0, stalls=0,
                old=False, c4xx=0):
        """A summary line of the server; ``old``, one sent before the server counted stalls."""
        attrs = {b: 0 for b in ss.BUCKETS} | buckets
        if not old:
            attrs |= {"read_after_stall": after, "stalled_s": stalled_s, "stalls": stalls}
        self.fake.add_log_line(f"API latency: {family}", severity="info", event="summary", family=family,
                               state=state, interval_start=start, interval_s=300, instance="00c61b117cab",
                               count=sum(buckets.values()), count_4xx=c4xx, count_5xx=c5xx, count_429=c429,
                               max_s=max_s, part="server", **attrs)

    def worker_summary(self, start, family, buckets, max_s, c5xx=0, c4xx=0, c429=0):
        """A summary line of the API Worker (interfaces 8.1): state "none", an isolate and a colo
        in place of the instance, no stall figures."""
        attrs = {b: 0 for b in ss.BUCKETS} | buckets
        self.fake.add_log_line(f"API latency: {family}", severity="info", event="summary", family=family,
                               state="none", interval_start=start, interval_s=300, isolate="5f0c2a9e13b4",
                               colo="SJC", cache_hits=1, store_ms_p99=40.0, lines_dropped=0,
                               count=sum(buckets.values()), count_4xx=c4xx, count_5xx=c5xx, count_429=c429,
                               max_s=max_s, part="api-worker", **attrs)

    def test_api_latency_prints_the_server_s_and_the_api_worker_s_lines_side_by_side_by_part(self):
        self.summary("2026-12-15T19:00:00Z", "match", "none", {"b_0_1": 6, "b_0_25": 4}, 0.2)
        self.worker_summary("2026-12-15T19:00:00Z", "match", {"b_0_05": 9, "b_1": 1}, 0.8, c4xx=2)
        self.worker_summary("2026-12-15T19:05:00Z", "match", {"b_0_05": 5}, 0.04)
        self.worker_summary("2026-12-15T19:05:00Z", "team_year", {"b_0_1": 3}, 0.09)
        self.fake.add_log_line("Slow API answer: /v3/matches?year=2026 took 1.4 s (API Worker, 200)", event="slow",
                               part="api-worker", family="match", duration_s=1.4, status=200,
                               path="/v3/matches?year=2026", store_ms=1300, cached=False, colo="SJC",
                               timestamp="2026-12-15T19:31:00+00:00")
        self.fake.add_log_line("Slow API answer: GET /v3/team/{team} took 3.8 s (1 in flight)", event="slow",
                               part="server", duration_s=3.8, status=200, path="/v3/team/254", pipeline_open="",
                               in_flight=1, first_request=False, waited_s=0.0)
        code, out = self.run_logs("api-latency", "--hours", "1")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        rows = [line.split() for line in lines]
        header = next(r for r in rows if r[:2] == ["family", "part"])
        self.assertEqual(header[2], "requests")
        match = [r for r in rows if r[:1] == ["match"]][:2]
        # The server's row, then the API Worker's, each from its own part's buckets.
        self.assertEqual([r[1:3] for r in match], [["server", "10"], ["api-worker", "15"]])
        # 4xx, 5xx, 429; "-": the API Worker reads no request after a stall.
        self.assertEqual(match[1][-4:], ["13.3%", "0.0%", "0.0%", "-"])
        public = [r for r in rows if r[:2] == ["public", "API"]][:2]
        self.assertEqual([r[2:4] for r in public], [["server", "10"], ["api-worker", "18"]])
        self.assertIn(["team_year", "api-worker", "3"], [r[:3] for r in rows])
        self.assertNotIn(["team_year", "server"], [r[:2] for r in rows])
        slow = [line for line in lines if "/v3/" in line]
        self.assertIn("  3.8 s  200  /v3/team/254  1 in flight", slow[0])
        self.assertIn("server", slow[0])
        # The API Worker's slow line has no instance figures: none are printed for it.
        self.assertIn("api-worker", slow[1])
        self.assertTrue(slow[1].rstrip().endswith("1.4 s  200  /v3/matches?year=2026"), slow[1])
        self.assertIn("part", self.fake.stats_queries[0]["field"])

    def test_api_latency_reads_stalls_and_gaps_from_the_server_s_lines_only(self):
        # The server answered nothing at 19:20 and 19:25; the API Worker's lines there do not
        # fill the gap, and its lines carry no stall figure.
        for minute in (0, 5, 10, 15, 30, 35, 40, 45, 50):
            self.summary(f"2026-12-15T19:{minute:02d}:00Z", "failure_check", "none", {"b_2": 1}, 1.2,
                         stalled_s=2.0 if minute == 10 else 0.0, stalls=1 if minute == 10 else 0)
        for minute in (20, 25):
            self.worker_summary(f"2026-12-15T19:{minute:02d}:00Z", "team", {"b_0_1": 1}, 0.07)
        code, out = self.run_logs("api-latency", "--hours", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("loop stalled: 2.0 s in 1 stall (the heartbeat late by 0.1 s or more)", out)
        self.assertEqual(out.splitlines()[-2:], ["gaps (no summary line from any server instance):",
                                                 "  Tue 12-15 11:20 PT, 2 intervals (10 min)"])
        stall_and_gap_queries = [q for q in self.fake.stats_queries if q.get("cursor")]
        self.assertTrue(stall_and_gap_queries)
        self.assertTrue(all(q["query"] == ["event:summary part:server"] for q in stall_and_gap_queries))

    def limits_line(self, client, ua, requests, max_in_flight, max_per_minute, would_wait=0, refuse_queue=0,
                    refuse_budget=0, start="2026-12-15T19:40:00Z", wait_ms_max=0, state=None, wait_ms_total=None,
                    dropped=0):
        """A client-limits line (interfaces 8.4); ``state``, its `limits_state` (lines written
        before the state carry none)."""
        extra = {} if state is None else {"limits_state": state}
        self.fake.add_log_line(f"Client limits: {client}", severity="info", event="client-limits",
                               client=client, user_agent=ua, country="US", as_org="Example", interval_start=start,
                               requests=requests, max_in_flight=max_in_flight, max_per_minute=max_per_minute,
                               would_wait=would_wait, would_wait_ms_max=wait_ms_max,
                               would_wait_ms_total=wait_ms_max if wait_ms_total is None else wait_ms_total,
                               would_refuse_queue=refuse_queue, would_refuse_budget=refuse_budget,
                               tickets_dropped=dropped, acting=1, part="api-worker", **extra)

    def test_limits_table_orders_clients_by_nearness_to_a_limit(self):
        # a: at most 2 in flight (0.5 of 4) and 50 a minute; b: 540 a minute (0.9 of 600) in its
        # second interval; c: 6 in flight (1.5 of 4), 3 would have waited and 1 been refused.
        self.limits_line("a" * 16, "scouting-app/2.1", 40, 2, 50)
        self.limits_line("b" * 16, "python-requests/2.32", 300, 1, 120)
        self.limits_line("b" * 16, "python-requests/2.32", 900, 1, 540, start="2026-12-15T19:45:00Z")
        self.limits_line("c" * 16, "bulk-reader", 33, 6, 33, would_wait=3, refuse_queue=1, wait_ms_max=31_000)
        # The rig's own clients are left out: the synthetic test and the burst measure.
        self.limits_line("d" * 16, "statbotics-synthetic-test/1", 500, 33, 500)
        self.limits_line("e" * 16, "statbotics-burst-measure", 33, 33, 33)
        code, out = self.run_logs("limits-table", "--hours", "72")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Clients by nearness to a limit, last 72 h (client-limits lines; nearness is the"
                                   " larger of the most in flight over 4 and the most in a minute over 600):")
        # What the figures can show under each value of the routing switch (the phase 2 review,
        # finding 10).
        self.assertEqual(lines[1], "While the routing switch names statbotics-proxy the limits see the proxies'"
                                   " copies, each sent after its client has its answer, so in_flight and the waits"
                                   " understate a client's own; once it names statbotics-api-worker they are the"
                                   " client's own requests. The rig's and the synthetic test's clients are left out.")
        self.assertEqual(lines[2].split(), ["nearness", "in_flight", "a_minute", "requests", "would_wait",
                                            "wait_ms_max", "refuse_queue", "refuse_budget", "client", "user_agent"])
        rows = [line.split() for line in lines[3:6]]
        self.assertEqual(rows, [["1.50", "6", "33", "33", "3", "31,000", "1", "0", "c" * 16, "bulk-reader"],
                                ["0.90", "1", "540", "1,200", "0", "0", "0", "0", "b" * 16, "python-requests/2.32"],
                                ["0.50", "2", "50", "40", "0", "0", "0", "0", "a" * 16, "scouting-app/2.1"]])
        self.assertEqual(lines[6], "3 clients in the last 72 h, all shown")
        q = [x for x in self.fake.stats_queries if "-max" in x["sort"][0]]
        self.assertTrue(all(x["query"] == ["event:client-limits"] and x["statsPeriod"] == ["4320m"] for x in q))
        self.assertEqual({x["sort"][0] for x in q},
                         {"-max(tags[max_in_flight,number])", "-max(tags[max_per_minute,number])"})

    def latency_line(self, client, start, max_in_flight, requests, buckets, slow=0, max_s=0.0, wait_ms=0, ua="app",
                     bulk=None, bulk_max_s=0.0):
        """A client-limits line with its client's latency (the burst findings, fault D);
        ``bulk``, the bulk pages' buckets of a line split by size (lines before carry none)."""
        lat = {f"lat_{b}": buckets.get(b, 0) for b in ss.BUCKETS}
        if bulk is not None:
            n_bulk = sum(bulk.values())
            lat |= {f"lat_bulk_{b}": bulk.get(b, 0) for b in ss.BUCKETS} | {
                "answered_bulk": n_bulk, "answered_ordinary": sum(buckets.values()) - n_bulk,
                "lat_bulk_max_s": bulk_max_s}
        self.fake.add_log_line(f"Client limits: {client}", severity="info", event="client-limits", client=client,
                               user_agent=ua, interval_start=start, requests=requests, max_in_flight=max_in_flight,
                               max_per_minute=requests, would_wait=0, would_wait_ms_max=0, would_refuse_queue=0,
                               would_refuse_budget=0, answered=sum(buckets.values()), lat_slow=slow, lat_max_s=max_s,
                               store_wait_ms_max=wait_ms, part="api-worker", **lat)

    def run_slow_line(self, ts, reads_before, rows_before):
        """An API Worker slow line with its place in the row store's run."""
        self.fake.add_log_line("Slow API answer", severity="info", event="slow", part="api-worker", timestamp=ts,
                               run_reads_before=reads_before, run_rows_before=rows_before)

    def test_limits_table_compares_other_clients_during_a_burst_with_outside_one(self):
        # 19:40: client b sends 30 at once (30 in flight); a's 10 requests meet it, two of
        # them slow. 19:45 and 19:50: a alone, all fast.
        # b's 30 are 20 bulk pages and 10 ordinary requests, all 2 to 5 s.
        self.latency_line("b" * 16, "2026-12-15T19:40:00Z", 30, 30, {"b_5": 30}, slow=30, max_s=4.8, wait_ms=4500,
                          bulk={"b_5": 20}, bulk_max_s=4.8)
        self.latency_line("a" * 16, "2026-12-15T19:40:00Z", 1, 10, {"b_0_1": 8, "b_2": 2}, slow=2, max_s=1.9, wait_ms=1800)
        self.latency_line("a" * 16, "2026-12-15T19:45:00Z", 1, 10, {"b_0_1": 10}, max_s=0.09, wait_ms=20)
        self.latency_line("a" * 16, "2026-12-15T19:50:00Z", 1, 10, {"b_0_1": 10}, max_s=0.08, wait_ms=20)
        # The synthetic test in the burst, slow: no other client.
        self.latency_line("f" * 16, "2026-12-15T19:40:00Z", 2, 5, {"b_10": 5}, slow=5, max_s=9.0,
                          ua="statbotics-synthetic-test/1")
        # An older line without latency figures.
        self.limits_line("c" * 16, "old-app", 3, 1, 3, start="2026-12-15T19:45:00Z")
        # Slow lines in the burst: two behind other reads of their run, one first in its run,
        # one written before the run was carried.
        self.run_slow_line("2026-12-15T19:41:07+00:00", 3, 52_000)
        self.run_slow_line("2026-12-15T19:42:00+00:00", 0, 0)
        self.run_slow_line("2026-12-15T19:43:00+00:00", 5, 1_000)
        self.fake.add_log_line("Slow API answer", severity="info", event="slow", part="api-worker",
                               timestamp="2026-12-15T19:44:00+00:00")
        # The summary lines counted 55 of the 68 public requests (and a publish's call, not limited).
        for family, count in (("team", 40), ("match", 15), ("row_store", 4)):
            self.fake.add_log_line("API latency", severity="info", event="summary", part="api-worker",
                                   family=family, count=count)
        code, out = self.run_logs("limits-table", "--hours", "24")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[lines.index("3 clients in the last 24 h, all shown") + 1:][:3], [
            "Impact of the limits by Pacific day, last 24 h (client-limits lines; the rig's and the synthetic test's"
            " clients left out):",
            "  6 client intervals without a state (written before the lines carried one) left out",
            "  no client was queued or refused",
        ])
        tail = lines[lines.index("  no client was queued or refused") + 1:]
        self.assertEqual(tail, [
            "Other clients during a burst (an interval in which a client had more than 4 in flight), last 24 h"
            " (client-limits lines; the rig's and the synthetic test's clients are no other client):",
            "  1 client interval without latency figures (written before the release that counts them) left out",
            "  during 1 burst interval: 10 answered, median 0.08 s, 99% 1.9 s, max 1.9 s, 2 of 1 s or more,"
            " longest wait on the row store 1,800 ms",
            "  outside them: 20 answered, median 0.07 s, 99% 0.09 s, max 0.09 s, 0 of 1 s or more,"
            " longest wait on the row store 20 ms",
            f"  {ss.pacific('2026-12-15T19:40:00Z')}: bursting {'b' * 16}; others 10 answered, max 1.9 s,"
            " 2 of 1 s or more",
            # The bursting client's own latency, each size against its line.
            "    the bursting: 30 answered, 99% 4.8 s, max 4.8 s; ordinary 10 at 99% 4.8 s over 2 s,"
            " bulk 20 at 99% 4.8 s",
            "    waves: 2 of 3 slow lines behind other reads in the row store's run, median 1,000 rows read ahead"
            " of each",
            "Requests counted, last 24 h: 68 by the client-limits lines, 55 by the summary lines; the summaries"
            " lost 13 (19%), so their figures are a lower bound",
        ])

    def test_limits_table_prints_who_was_queued_or_refused_how_often_and_for_how_long(self):
        # Tue 12-15 11:40 and 11:45 PT. a queued twice, b refused, c close, d clear; the
        # synthetic test refused (left out); an older line with no state.
        self.limits_line("a" * 16, "scouting-app/2.1", 40, 5, 40, would_wait=3, wait_ms_max=2500, wait_ms_total=4000,
                         state="queued")
        self.limits_line("a" * 16, "scouting-app/2.1", 20, 5, 20, would_wait=1, wait_ms_max=500, state="queued",
                         start="2026-12-15T19:45:00Z")
        self.limits_line("b" * 16, "bulk-reader", 33, 6, 33, would_wait=2, refuse_queue=1, wait_ms_max=30_000,
                         wait_ms_total=60_000, state="refused", dropped=1)
        self.limits_line("c" * 16, "near/1", 500, 4, 500, state="close")
        self.limits_line("d" * 16, "calm/1", 3, 1, 3, state="clear")
        self.limits_line("e" * 16, "statbotics-synthetic-test/1", 900, 33, 900, refuse_budget=300, state="refused")
        self.limits_line("f" * 16, "old-app", 3, 1, 3)
        code, out = self.run_logs("limits-table", "--hours", "24")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        at = lines.index("Impact of the limits by Pacific day, last 24 h (client-limits lines; the rig's and the"
                         " synthetic test's clients left out):")
        self.assertEqual(lines[at + 1:at + 6], [
            "  1 client interval without a state (written before the lines carried one) left out",
            "  Tue 12-15: refused 1 clients (33 requests), queued 1 clients (60 requests), close 1 clients"
            " (500 requests), clear 1 clients (3 requests); 6 waited, in all 64.5 s, the longest 30.0 s;"
            " 1 refused (429); 1 tickets dropped",
            "  queued or refused, by client (most waiting first):",
            f"    {'b' * 16}  1 interval, 2 waited (in all 60.0 s, the longest 30.0 s), 1 refused  bulk-reader",
            f"    {'a' * 16}  2 intervals, 4 waited (in all 4.5 s, the longest 2.5 s), 0 refused  scouting-app/2.1",
        ])

    def slow_line(self, ts, client, duration_s, path="/v3/team/254", size="ordinary", address="primary",
                  synthetic=False, **attrs):
        """An API Worker slow line (interfaces 8.1): its figures only where they apply."""
        self.fake.add_log_line(f"Slow API answer: {path}", severity="info", event="slow", part="api-worker",
                               timestamp=ts, client=client, duration_s=duration_s, path=path, size=size,
                               address=address, synthetic=synthetic, **attrs)

    def test_slow_requests_groups_real_clients_slow_requests_by_cause(self):
        self.limits_line("a" * 16, "scouting-app/2.1", 40, 2, 40)
        self.limits_line("r" * 16, "statbotics-burst-measure", 33, 33, 33)
        a = "a" * 16
        self.slow_line("2026-12-15T19:41:00+00:00", a, 4.2, queue_ms=3000, queue_wait_ms=2900)
        self.slow_line("2026-12-15T19:42:00+00:00", a, 1.5, path="/v3/team/1678", in_force_ms=900, first=True)
        self.slow_line("2026-12-15T19:43:00+00:00", a, 6.0, path="/v3/matches?metric=epa&offset=240000", size="bulk",
                       walk="sorted:epa", passes=2)
        self.slow_line("2026-12-15T19:44:00+00:00", a, 1.2, path="/v3/matches?year=2026", walk="index:year",
                       passes=1, queue_ms=10)
        self.slow_line("2026-12-15T07:30:00+00:00", a, 1.1, path="/v3/year/2026")
        # Left out: the synthetic test's, the test address's and the rig's.
        self.slow_line("2026-12-15T19:45:00+00:00", "s" * 16, 9.0, synthetic=True)
        self.slow_line("2026-12-15T19:45:00+00:00", a, 9.0, address="test")
        self.slow_line("2026-12-15T19:45:00+00:00", "r" * 16, 9.0)
        code, out = self.run_logs("slow-requests", "--hours", "24")
        self.assertEqual(code, 0, out)

        def row(label, n, over, worst=""):
            return f"  {label:<48} {n:>8} {over:>6}" + (f"  {worst}" if worst else "")
        self.assertEqual(out.splitlines(), [
            "Slow requests of real clients at the API Worker (1 s or more), last 24 h: 5 (left out: 1 synthetic,"
            " 1 at the test address, 1 of the rig's clients)",
            "A request counts under every cause that applies; over: past its line, 2 s (5 s for a bulk page).",
            f"  {'cause':<48} {'requests':>8} {'over':>6}  worst",
            row("queued by the limits", 1, 1, "Tue 12-15 11:41 PT  4.2 s  /v3/team/254"),
            row("reaching the client's queue object", 0, 0),
            row("queue time, wait and reach not told apart", 0, 0),
            row("waited for the publish number (behind a write)", 1, 0, "Tue 12-15 11:42 PT  1.5 s  /v3/team/1678"),
            row("a sort of a whole table", 1, 1, "Tue 12-15 11:43 PT  6.0 s  /v3/matches?metric=epa&offset=240000"),
            row("a deep offset (extra passes)", 1, 1, "Tue 12-15 11:43 PT  6.0 s  /v3/matches?metric=epa&offset=240000"),
            row("a first answer after a quiet spell", 1, 0, "Tue 12-15 11:42 PT  1.5 s  /v3/team/1678"),
            row("other", 2, 0, "Tue 12-15 11:44 PT  1.2 s  /v3/matches?year=2026"),
            "by Pacific day:",
            "  Mon 12-14: 1 slow, 0 over their line; queued 0, queue_object 0, queue_unsplit 0, publish_number 0,"
            " whole_table 0, deep_offset 0, first 0, other 1",
            "  Tue 12-15: 4 slow, 2 over their line; queued 1, queue_object 0, queue_unsplit 0, publish_number 1,"
            " whole_table 1, deep_offset 1, first 1, other 1",
        ])
        slow_query = next(q for q in self.fake.stats_queries if q["query"] == ["event:slow part:api-worker"])
        self.assertIn("tags[synthetic,boolean]", slow_query["field"])
        self.assertEqual(self.fake.writes(), [])

    def test_slow_requests_tells_the_time_reaching_the_queue_object_from_the_wait_for_a_turn(self):
        # Wed 12-23 05:06 PT: queue_ms 7.7 s with no wait for a turn is the time reaching the
        # client's queue object, not the limits; a line written before queue_wait_ms cannot tell.
        a = "a" * 16
        self.limits_line(a, "blue-banner/1.0", 30, 1, 30)
        self.slow_line("2026-12-23T13:06:29+00:00", a, 7.7, path="/v3/matches?event=2026mttd&limit=1000", size="bulk",
                       queue_ms=7722, queue_wait_ms=0, queue_object_ms=12, queue_reach_ms=7710)
        self.slow_line("2026-12-23T13:07:00+00:00", a, 3.1, queue_ms=3000, queue_wait_ms=2900)
        self.slow_line("2026-12-23T13:08:00+00:00", a, 3.9, queue_ms=3840)
        code, out = self.run_logs("slow-requests", "--hours", "24")
        self.assertEqual(code, 0, out)
        rows = {line[2:50].rstrip(): line[50:].split() for line in out.splitlines() if line.startswith("  ")}
        self.assertEqual(rows["queued by the limits"][:2], ["1", "1"])
        self.assertEqual(rows["reaching the client's queue object"][:2], ["1", "1"])
        self.assertEqual(rows["queue time, wait and reach not told apart"][:2], ["1", "1"])
        self.assertEqual(rows["other"][:2], ["0", "0"])

    def test_slow_requests_says_how_many_come_from_clients_it_cannot_name(self):
        # A slow line of the last five minutes: its client's client-limits line is not written yet.
        self.slow_line("2026-12-15T19:58:00+00:00", "n" * 16, 1.4)
        code, out = self.run_logs("slow-requests", "--hours", "24")
        self.assertEqual(code, 0, out)
        self.assertIn("  1 of them from clients with no client-limits line in the period (a line of the last five"
                      " minutes is not written yet), counted as real", out.splitlines())

    def mismatch_line(self, timestamp, waited_ms, mismatches, reread="season-figures", outcome="data"):
        """A pages' season-figures-mismatch note (frontend/src/api/errorReports.ts): its
        attributes are text, as the collector sends them."""
        self.fake.add_log_line("Page read a matching season figures file again: event/2026casj",
                               project="statbotics-pages", timestamp=timestamp,
                               kind="season-figures-mismatch", subject="event/2026casj", page="/event/2026casj",
                               waited_ms=str(waited_ms), mismatches=str(mismatches), reread=reread,
                               outcome=outcome, read="page")

    def test_figures_mismatch_counts_browsers_pairs_and_waits_by_pacific_day(self):
        # Mon 12-14 PT (two lines), Tue 12-15 PT (one, the visitor saw the status line); a
        # store-silent note is not counted.
        self.mismatch_line("2026-12-15T05:10:00+00:00", 120, 1)
        self.mismatch_line("2026-12-15T06:00:00+00:00", 400, 3, reread="both")
        self.mismatch_line("2026-12-15T19:00:00+00:00", 90, 2, outcome="status-line")
        self.fake.add_log_line("Page read past a browser store that did not answer: event/2026casj",
                               project="statbotics-pages", kind="store-silent", waited_ms="2000")
        code, out = self.run_logs("figures-mismatch")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("figures-mismatch: the last 7 days by Pacific day"), out)
        self.assertEqual(lines[1].split(), ["day", "browsers", "mismatches", "wait", "median", "wait", "90%",
                                            "wait", "max", "status", "line"])
        self.assertEqual(lines[2].split(), ["Mon", "12-14", "2", "4", "120", "ms", "400", "ms", "400", "ms", "0"])
        self.assertEqual(lines[3].split(), ["Tue", "12-15", "1", "2", "90", "ms", "90", "ms", "90", "ms", "1"])
        self.assertEqual(len(lines), 4)

    def test_figures_mismatch_with_none_says_so(self):
        code, out = self.run_logs("figures-mismatch", "--days", "3")
        self.assertEqual((code, out), (0, "figures-mismatch: no season-figures-mismatch lines in the last 3 days\n"))

    def test_limits_table_with_none_says_so(self):
        code, out = self.run_logs("limits-table")
        self.assertEqual((code, out), (0, "limits-table: no client-limits lines in the last 24 h\n"))

    def copy_summary(self, address, copies, equal, ties, differ, changed=0, failed=0, unordered=0, uncompared=0):
        """A copy-summary line (interfaces 8.5)."""
        self.fake.add_log_line(f"Copy comparison: {address}", severity="info", event="copy-summary",
                               address=address, copies=copies, equal=equal, equal_under_ties=ties,
                               differ=differ, server_changed=changed, copy_failed=failed,
                               order_undefined=unordered, not_compared=uncompared, part="api-worker")

    def copy_difference(self, family, path, pointer, server_value, worker_value, timestamp="2026-12-15T19:41:07+00:00",
                        server_status=200, worker_status=200):
        """A copy-difference line (interfaces 8.5)."""
        self.fake.add_log_line(f"Copy differs: {path} at {pointer}", severity="info", event="copy-difference",
                               timestamp=timestamp, address="api-statbotics.popcornpenguins.com", family=family,
                               path=path, pointer=pointer, server_value=server_value, worker_value=worker_value,
                               server_status=server_status, worker_status=worker_status, in_force=41,
                               part="api-worker")

    def test_copy_differences_groups_lines_by_route_family_and_pointer(self):
        self.copy_summary("api-statbotics.popcornpenguins.com", 900, 880, 10, 8, changed=2)
        self.copy_summary("api-statbotics.popcornpenguins.com", 100, 95, 0, 2, unordered=2, uncompared=1)
        self.copy_summary("api-statbotics.iterativerefinement.com", 50, 50, 0, 0, failed=1)
        # Three differences at the epa of some row of /v3/team_years, one at a team's name.
        self.copy_difference("team_year", "/v3/team_years?year=2026", "/3/epa", "30.25", "30.5",
                             timestamp="2026-12-15T19:00:00+00:00")
        self.copy_difference("team_year", "/v3/team_years?year=2026&offset=100", "/17/epa", "1.0", "1",
                             timestamp="2026-12-15T19:30:00+00:00")
        self.copy_difference("team_year", "/v3/team_years?team=254", "/0/epa", "2", "2.5",
                             timestamp="2026-12-15T19:10:00+00:00")
        self.copy_difference("team", "/v3/team/254", "/name", '"The Cheesy Poofs"', '"Cheesy Poofs"')
        self.copy_difference("team", "/v3/team/99999", "", '{"detail":"Team not found"}', None,
                             server_status=404, worker_status=500)
        code, out = self.run_logs("copy-differences", "--hours", "24")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Copies compared, last 24 h (copy-summary lines):")
        # The summaries' totals are a lower bound (the phase 2 review, finding 14).
        self.assertEqual(lines[1], "(an isolate writes its last interval's counts only when a later copy reaches it,"
                                   " so these totals are a lower bound; every difference has its own line below)")
        rows = {r[0]: r[1:] for r in (line.split() for line in lines[2:7]) if r and r[0].startswith("api-")}
        # copies, equal, equal under ties, differ, server changed, failed, order undefined, not compared
        self.assertEqual(rows["api-statbotics.popcornpenguins.com"], ["1,000", "975", "10", "10", "2", "0", "2", "1"])
        self.assertEqual(rows["api-statbotics.iterativerefinement.com"], ["50", "50", "0", "0", "0", "1", "0", "0"])
        at = lines.index("Differences by route family and pointer, last 24 h (5 copy-difference lines):")
        self.assertEqual(lines[at + 1:], [
            "  3  team_year  /*/epa",
            "     Tue 12-15 11:30 PT  /v3/team_years?year=2026&offset=100  /17/epa  server 1.0  API Worker 1",
            "  1  team  (the whole answer)",
            "     Tue 12-15 11:41 PT  /v3/team/99999  status 404 and 500  server {\"detail\":\"Team not found\"}"
            "  API Worker -",
            "  1  team  /name",
            "     Tue 12-15 11:41 PT  /v3/team/254  /name  server \"The Cheesy Poofs\"  API Worker \"Cheesy Poofs\"",
        ])
        queries = [q["query"] for q in self.fake.stats_queries]
        self.assertEqual(queries, [["event:copy-summary"], ["event:copy-difference"]])
        self.assert_mirror_only(self.fake.stats_queries)

    def test_copy_differences_with_no_lines_says_so(self):
        code, out = self.run_logs("copy-differences", "--hours", "72")
        self.assertEqual((code, out), (0, "copy-differences: no copy-summary lines in the last 72 h\n"
                                          "copy-differences: no copy-difference lines in the last 72 h\n"))

    def test_copy_differences_says_when_more_lines_were_written_than_read(self):
        for i in range(ss.COPY_PAGES * ss.PAGE + 1):
            self.copy_difference("team", f"/v3/team/{i}", "/name", '"a"', '"b"')
        code, out = self.run_logs("copy-differences")
        self.assertEqual(code, 0, out)
        self.assertIn(f"  {ss.COPY_PAGES * ss.PAGE:,}  team  /name", out)
        self.assertIn(f"only the newest {ss.COPY_PAGES * ss.PAGE:,} copy-difference lines were read", out)

    def test_api_latency_reads_percentiles_from_the_summed_buckets_and_lists_slowest_stalls_and_gaps(self):
        # One stall of 14 s in the 19:00 interval: both of its lines carry it, counted once.
        self.summary("2026-12-15T19:00:00Z", "match", "none", {"b_0_1": 6, "b_0_25": 4}, 0.2,
                     stalled_s=14.0, stalls=1)
        self.summary("2026-12-15T19:00:00Z", "match", "open", {"b_30": 2}, 25.0, after=2, stalled_s=14.0, stalls=1)
        self.summary("2026-12-15T19:05:00Z", "team_year", "none", {"b_0_5": 10}, 0.45, c5xx=1, old=True,
                     c4xx=3)
        for minute in (5, 10, 15, 30, 35, 40, 45, 50):  # none at 19:20 and 19:25
            self.summary(f"2026-12-15T19:{minute:02d}:00Z", "failure_check", "none", {"b_2": 1}, 1.2)
        self.fake.add_log_line("Slow API answer: GET /v3/team/{team} took 3.8 s (1 in flight)", event="slow",
                               duration_s=3.8, status=200, path="/v3/team/254", pipeline_open="",
                               in_flight=1, first_request=False, waited_s=0.0)
        self.fake.add_log_line("Slow API answer: GET /v3/matches took up to 18.4 s, 14.0 s of it unread behind"
                               " a stall while cycle-current was running",
                               event="slow", duration_s=18.4, status=200, path="/v3/matches?year=2026",
                               pipeline_open="cycle-current", in_flight=23, first_request=True, waited_s=14.0,
                               timestamp="2026-12-15T19:30:00+00:00")
        # A stall line gives each frame its own attribute (stack_00 innermost); a frame that
        # Sentry's scrubber filtered shows as such and costs only itself.
        self.fake.add_log_line("Server stalled", event="stall-start", stall="ab12cd34", stall_s=6.0,
                               pipeline_open="job-blob-collection", stack_00="src/google/storage.py:120 list_blobs",
                               stack_01="[Filtered]", stack_02="main.py:1 run", stack_03="x.py:2 y",
                               timestamp="2026-12-15T19:20:41+00:00")
        self.fake.add_log_line("Server stall ended", event="stall-end", stall="ab12cd34", stall_s=840.0,
                               pipeline_open=None, stack=None)
        # A line sent before (Tue 12-15) carries the joined stack.
        self.fake.add_log_line("Server stalled", event="stall-start", stall="99999999", stall_s=7.0,
                               pipeline_open="", stack="a.py:1 f", timestamp="2026-12-15T19:45:00+00:00")
        code, out = self.run_logs("api-latency", "--hours", "1")
        self.assertEqual(code, 0, out)
        rows = {}
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0] in ("public", "match", "team_year", "failure_check") and "in" not in parts[:1]:
                rows.setdefault(" ".join(parts[:2]) if parts[0] == "public" else parts[0], parts)
        self.assertEqual(rows["public API"][2:4], ["server", "22"])
        self.assertEqual(rows["match"][1:6], ["server", "12", "0.10", "s", "16.0"])
        # Client errors (4xx) and server errors (5xx) apart; "-": sent before stalls were counted.
        self.assertEqual(rows["team_year"][-4:], ["30.0%", "10.0%", "0.0%", "-"])
        self.assertIn(" 4xx    5xx    429", out)
        self.assertEqual(rows["match"][-1], "2")
        self.assertIn("match open", out)
        self.assertIn("public API none", out)
        self.assertEqual(out.splitlines()[1:1 + len(ss.LATENCY_MEANING)], list(ss.LATENCY_MEANING))
        self.assertIn("Cloud Run's request log remains the measure of what the client saw", out)
        self.assertIn("loop stalled: 14.0 s in 1 stall (the heartbeat late by 0.1 s or more)", out)
        slow = [line for line in out.splitlines() if "/v3/" in line]
        self.assertTrue(slow[0].strip().startswith("Tue 12-15 11:30 PT"), slow)
        self.assertIn("up to 18.4 s (14.0 s behind a stall)  200  /v3/matches?year=2026  while cycle-current"
                      "  23 in flight  first request", slow[0])
        self.assertIn("3.8 s  200  /v3/team/254  1 in flight", slow[1])
        self.assertIn("  Tue 12-15 11:20 PT  14 min  job-blob-collection  src/google/storage.py:120 list_blobs"
                      " | [Filtered] | main.py:1 run", out)
        self.assertIn("  Tue 12-15 11:45 PT  no end line (worker killed, or still stalled)  no run  a.py:1 f", out)
        self.assertEqual(out.splitlines()[-2:], ["gaps (no summary line from any server instance):",
                                                 "  Tue 12-15 11:20 PT, 2 intervals (10 min)"])
        q = self.fake.stats_queries
        self.assertEqual(q[0]["query"], ["event:summary"])
        self.assertIn("sum(tags[b_inf,number])", q[0]["field"])
        self.assertIn("max(tags[stalled_s,number])", q[1]["field"])
        self.assertEqual(q[2]["sort"], ["-tags[duration_s,number]"])

    def test_api_latency_with_no_summary_line_says_so(self):
        code, out = self.run_logs("api-latency", "--days", "7")
        self.assertEqual((code, out), (0, "sentry-api-latency: no summary lines in the last 168 h\n"))
        self.assertEqual(self.fake.stats_queries[0]["statsPeriod"], ["10080m"])

    def test_api_latency_reads_every_page_of_intervals_for_the_gaps(self):
        for i in range(288):  # a day of intervals, three pages
            t = datetime.fromtimestamp(NOW.timestamp() - 86400 + 300 * i, timezone.utc)
            self.summary(t.strftime("%Y-%m-%dT%H:%M:%SZ"), "failure_check", "none", {"b_2": 1}, 1.2)
        code, out = self.run_logs("api-latency", "--hours", "24")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "gaps: none")
        # The stalls and the gaps each read every page of intervals.
        cursors = [q.get("cursor") for q in self.fake.stats_queries if q.get("cursor")]
        self.assertEqual(cursors, [["0:0:0"], ["0:100:0"], ["0:200:0"]] * 2)
        self.assertIn("loop stalled: 0.00 s in 0 stalls (the heartbeat late by 0.1 s or more)", out)

    # -- phase 3: the cutover report and the quiet hours (interfaces 16.7) --------------------
    AT = "2026-12-15T08:00:00Z"  # Tue 12-15 00:00 PT

    def line(self, ts, family, part, buckets, max_s, c4xx=0, c5xx=0, **attrs):
        """A summary line sent at `ts`: the server's (no size, address or synthetic) or the API
        Worker's (with them, interfaces 16.7)."""
        counts = {b: 0 for b in ss.BUCKETS} | buckets
        self.fake.add_log_line(f"API latency: {family}", severity="info", event="summary", family=family,
                               state="none", interval_start=ts.replace("+00:00", "Z"), interval_s=300, part=part,
                               count=sum(buckets.values()), count_4xx=c4xx, count_5xx=c5xx, count_429=0,
                               max_s=max_s, timestamp=ts, **counts, **attrs)

    def worker(self, ts, family, buckets, max_s, size="ordinary", address="primary", synthetic=False, **more):
        self.line(ts, family, "api-worker", buckets, max_s, size=size, address=address, synthetic=synthetic,
                  isolate="5f0c2a9e13b4", colo="SJC", **({"cache_hits": 0} | more))

    def refused(self, ts, family, status, keys, path, address="primary", synthetic=False):
        self.fake.add_log_line(f"Refused API request: {family} {status}", severity="info", event="refused",
                               family=family, status=status, keys=keys, path=path, address=address,
                               synthetic=synthetic, part="api-worker", timestamp=ts)

    def cutover_world(self):
        # The server over the bake, and one line before it that is left out.
        self.line("2026-12-14T10:00:00+00:00", "match", "server", {"b_0_5": 90, "b_5": 10}, 4.0, c4xx=5, c5xx=2)
        self.line("2026-12-11T00:00:00+00:00", "match", "server", {"b_inf": 1000}, 900.0)
        # At 03:00 UTC, an hour of the day the 12 h after (08:00 to 20:00 UTC) does not cover:
        # in the server's block over the bake, not in its like hours.
        self.line("2026-12-13T03:00:00+00:00", "match", "server", {"b_0_5": 100}, 0.4)
        # In the synthetic test's hours (Sun 12-13 10:00 to 12:00 UTC): left out of every block.
        self.line("2026-12-13T10:00:00+00:00", "match", "server", {"b_30": 400}, 29.0, c4xx=300)
        # The API Worker's copies over the bake, at both API addresses.
        self.worker("2026-12-14T10:00:00+00:00", "match", {"b_0_1": 150}, 0.09, c4xx=3, cache_hits=60)
        self.worker("2026-12-14T11:00:00+00:00", "match", {"b_0_1": 50}, 0.08, address="legacy")
        self.worker("2026-12-14T10:00:00+00:00", "match", {"b_2": 20}, 1.5, size="bulk")
        # Left out of the blocks: the test address, the synthetic test's, a line with no address.
        self.worker("2026-12-14T10:00:00+00:00", "match", {"b_10": 500}, 9.0, address="test")
        self.worker("2026-12-13T10:00:00+00:00", "match", {"b_30": 300}, 29.0, synthetic=True)
        self.worker("2026-12-13T11:05:00+00:00", "match", {"b_0_1": 100}, 0.09, address="test", synthetic=True)
        # A copy in the synthetic test's hours, not itself synthetic: left out with them.
        self.worker("2026-12-13T10:30:00+00:00", "match", {"b_0_1": 1000}, 0.05)
        self.fake.add_log_line("API latency: match", severity="info", event="summary", family="match", state="none",
                               interval_start="2026-12-13T13:00:00Z", interval_s=300, part="api-worker",
                               count=7, count_4xx=0, count_5xx=0, count_429=0, max_s=0.09, cache_hits=0,
                               timestamp="2026-12-13T13:05:00+00:00", **({b: 0 for b in ss.BUCKETS} | {"b_0_1": 7}))
        # The API Worker at the API addresses after the cutover.
        self.worker("2026-12-15T09:00:00+00:00", "match", {"b_0_25": 80, "b_5": 40}, 4.5, c5xx=6, address="legacy")
        self.worker("2026-12-15T09:00:00+00:00", "server_path", {"b_0_5": 200}, 0.4, c5xx=50)

    def test_cutover_report_prints_the_three_blocks_per_family_and_size_with_their_verdicts(self):
        self.cutover_world()
        code, out = self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "Cutover report at Tue 12-15 00:00 PT: the server's lines and the API Worker's"
                                   " copies over the 72 h before, the API Worker at the API addresses over the 12 h"
                                   " after.")
        rows = [line.split() for line in lines]
        # The summary lines' blocks are labelled a lower bound.
        self.assertTrue(lines[2].startswith("The API Worker's blocks are from its summary lines, a lower bound"))
        self.assertEqual(rows[3], ["family", "size", "block", "requests", "median", "90%", "99%", "max", "4xx",
                                   "5xx", "cache"])
        match = [r for r in rows if r[:1] == ["match"]]
        # The server's block holds every size (its lines carry none); the API Worker's per size.
        # The synthetic test's hours are left out of the server's block and the copies (the
        # phase 3 review's finding 5); the block after is judged against the server's like
        # hours, the bake's 08:00 to 20:00 UTC.
        self.assertEqual([r[:4] for r in match], [["match", "all", "server", "200"],
                                                  ["match", "all", "like", "100"],
                                                  ["match", "ordinary", "copies", "200"],
                                                  ["match", "ordinary", "after", "120"],
                                                  ["match", "bulk", "copies", "20"],
                                                  ["match", "bulk", "after", "0"]])
        # requests, p50, p90, p99, max, 4xx, 5xx, cache hits
        self.assertEqual(match[0][-3:], ["2.5%", "1.0%", "-"])
        self.assertEqual(match[1][-3:], ["5.0%", "2.0%", "-"])
        self.assertEqual(match[2][-3:], ["1.5%", "0.0%", "30.0%"])
        self.assertEqual(match[3][8:10], ["4.4", "s"])
        verdicts = [line.strip() for line in lines if line.strip().startswith("verdict")]
        self.assertEqual(verdicts, [
            "verdict copies: within 2 s; 4xx 1.5%, not above the server's 2.5%; 5xx 0.0%, not above the server's 1.0%",
            "verdict after: over (99% 4.4 s, the bound 2 s); 4xx 0.0%, not above the server's 5.0%;"
            " 5xx 5.0%, above the server's 2.0%",
            "verdict copies: too few (20 requests, fewer than 100)",
            "verdict after: too few (0 requests, fewer than 100)",
        ])
        # The passed-through paths in their own row, outside the verdicts.
        at = lines.index("Passed-through paths (family server_path), outside the verdicts:")
        self.assertEqual([r[:4] for r in rows[at + 1:at + 3]], [["server_path", "ordinary", "copies", "0"],
                                                                ["server_path", "ordinary", "after", "200"]])
        self.assertEqual(rows[at + 2][-3:-1], ["0.0%", "25.0%"])
        self.assertIn("synthetic test runs left out of the bake's blocks: Sun 12-13 02:00 to 04:00 PT (400 requests)",
                      lines)
        self.assertIn("left out: 7 requests of API Worker lines with no address (written before phase 3's lines)",
                      lines)
        self.assert_mirror_only(self.fake.stats_queries)
        self.assertEqual(self.fake.writes(), [])
        for q in self.fake.stats_queries:
            self.assertNotIn("statsPeriod", q)
        # The bake around the synthetic test's hours, the 12 h after, and the like hours.
        self.assertEqual({(q["start"][0], q["end"][0]) for q in self.fake.stats_queries
                          if q["query"] == ["event:summary"]},
                         {("2026-12-12T08:00:00Z", "2026-12-13T10:00:00Z"),
                          ("2026-12-13T12:00:00Z", "2026-12-15T08:00:00Z"),
                          ("2026-12-15T08:00:00Z", "2026-12-15T20:00:00Z")})
        self.assertEqual({(q["start"][0], q["end"][0]) for q in self.fake.stats_queries
                          if q["query"] == ["event:summary part:server"]},
                         {("2026-12-12T08:00:00Z", "2026-12-12T20:00:00Z"),
                          ("2026-12-13T08:00:00Z", "2026-12-13T10:00:00Z"),
                          ("2026-12-13T12:00:00Z", "2026-12-13T20:00:00Z"),
                          ("2026-12-14T08:00:00Z", "2026-12-14T20:00:00Z")})

    def test_cutover_report_reads_synthetic_as_a_boolean_attribute(self):
        # The night of Sun 2026-12-20: Sentry answers the bare field `synthetic` empty on every
        # line and `tags[synthetic,boolean]` true on the synthetic test's (SEEN). Read by the
        # bare name, the report left none of the synthetic test's hours out.
        self.assertEqual(FakeSentry._value({"synthetic": True}, "synthetic"), "")
        self.assertIs(FakeSentry._value({"synthetic": True}, "tags[synthetic,boolean]"), True)
        self.cutover_world()
        code, out = self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        self.assertIn("synthetic test runs left out of the bake's blocks: Sun 12-13 02:00 to 04:00 PT (400 requests)",
                      out.splitlines())
        fields = [f for q in self.fake.stats_queries for f in q.get("field", [])]
        self.assertIn("tags[synthetic,boolean]", fields)
        self.assertNotIn("synthetic", fields)

    def test_cutover_report_fails_naming_the_field_when_synthetic_comes_back_empty(self):
        # Every line the API Worker writes with an address carries a boolean `synthetic`: an
        # empty answer is a broken read, which counted the synthetic test's hours as a
        # client's on Sun 12-20. The report stops, naming the field, instead.
        self.cutover_world()
        self.fake.blank_fields = {"tags[synthetic,boolean]"}
        with self.assertRaises(SystemExit) as stop:
            self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                          "--min-requests", "100", "--min-sample", "100")
        self.assertIn("tags[synthetic,boolean]", str(stop.exception))
        self.assertIn("answered ''", str(stop.exception))

    def test_cutover_report_reads_synthetic_strictly_on_the_refused_lines_too(self):
        self.cutover_world()
        self.refused("2026-12-15T11:30:00+00:00", "event", 422, "week", "/v3/events?week=x", synthetic=None)
        with self.assertRaises(SystemExit) as stop:
            self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                          "--min-requests", "100", "--min-sample", "100")
        self.assertIn("tags[synthetic,boolean] answered None", str(stop.exception))

    def test_a_share_is_above_the_server_s_only_past_one_request_in_the_minimum_sample(self):
        # The phase 3 review's finding 5: one 5xx in 100 against a server's none is no verdict.
        self.assertEqual(ss._share_verdict("5xx", 1, 100, 0, 1000, 100), "5xx 1.0%, not above the server's 0.0%")
        self.assertEqual(ss._share_verdict("5xx", 2, 100, 0, 1000, 100), "5xx 2.0%, above the server's 0.0%")
        self.assertEqual(ss._share_verdict("5xx", 2, 100, 0, 99, 100),
                         "5xx 2.0%, too few to compare (the server's 99 requests, fewer than 100)")

    def test_cutover_report_prints_the_user_agents_and_the_new_refused_forms(self):
        # Each user agent's requests before at 10:00 UTC, inside the hours of the day the 12 h
        # after covers (08:00 to 20:00 UTC), but the evening client's, at 00:00 UTC.
        for ua, before, after, hour in (("scouting-app/2.1", 3000, 5, "10"), ("python-requests/2.32", 600, None, "10"),
                                        ("tiny/1", 150, 40, "10"), ("statbotics-synthetic-test/1", 900, 900, "10"),
                                        ("evening-client/1", 600, None, "00")):
            self.limits_line("a" * 16, ua, before, 1, 10, start=f"2026-12-14T{hour}:00:00Z")
            self.fake.log_lines[-1][1]["timestamp"] = f"2026-12-14T{hour}:05:00+00:00"
            if after is not None:
                self.limits_line("b" * 16, ua, after, 1, 10, start="2026-12-15T10:00:00Z")
                self.fake.log_lines[-1][1]["timestamp"] = "2026-12-15T10:05:00+00:00"
        self.limits_line("c" * 16, "new-client/1", 999, 1, 10, start="2026-12-15T10:00:00Z")
        self.fake.log_lines[-1][1]["timestamp"] = "2026-12-15T10:05:00+00:00"
        self.refused("2026-12-14T09:00:00+00:00", "team", 404, "", "/v3/team/99999")
        self.refused("2026-12-15T09:00:00+00:00", "team", 404, "", "/v3/team/99998")
        self.refused("2026-12-15T09:00:00+00:00", "teams", 422, "limit,offset", "/v3/teams?offset=1&limit=x")
        self.refused("2026-12-15T10:00:00+00:00", "teams", 422, "limit,offset", "/v3/teams?limit=1.0&offset=2",
                     address="legacy")
        self.refused("2026-12-15T11:00:00+00:00", "match", 422, "elim", "/v3/matches?elim=maybe")
        # The synthetic test's refused lines are left out on both sides (settled at the phase 3
        # join): one in the bake hides no client's form, one after it is no client's.
        self.refused("2026-12-14T11:00:00+00:00", "match", 422, "elim", "/v3/matches?elim=x", synthetic=True)
        self.refused("2026-12-15T11:30:00+00:00", "event", 422, "week", "/v3/events?week=x", synthetic=True)
        self.worker("2026-12-14T10:00:00+00:00", "match", {"b_0_1": 150}, 0.09)
        code, out = self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        at = lines.index("User agents of the client-limits lines with at least 100 requests a day before;"
                         " `fell to none` when the like hours made at least 10 expected after:")
        # Like hours: the bake's 08:00 to 20:00 UTC, 36 h. The evening client asked none in
        # them, so its silence after is no verdict (the phase 3 review's finding 6).
        self.assertEqual([line.split() for line in lines[at + 1:at + 6]], [
            ["a", "day", "like,", "/h", "after,", "/h", "expected", "user", "agent"],
            ["1,000", "83.3", "0.4", "1,000", "scouting-app/2.1"],
            ["300", "25.0", "75.0", "300", "statbotics-synthetic-test/1"],
            ["200", "0.0", "0.0", "0", "evening-client/1"],
            ["200", "16.7", "0.0", "200", "python-requests/2.32", "fell", "to", "none"],
        ])
        at = lines.index("Refused request forms after the cutover that no refused line of the bake holds:")
        self.assertEqual(lines[at + 1:], [
            "  teams  422  keys limit,offset  2 lines, the newest Tue 12-15 02:00 PT  /v3/teams?limit=1.0&offset=2"
            "  (legacy)",
            "  match  422  keys elim  1 line, the newest Tue 12-15 03:00 PT  /v3/matches?elim=maybe  (primary)",
        ])

    def test_cutover_report_before_the_cutover_has_an_empty_after_block_and_judges_no_user_agent(self):
        self.line("2026-12-15T19:00:00+00:00", "team", "server", {"b_0_5": 150}, 0.4)
        self.worker("2026-12-15T19:00:00+00:00", "team", {"b_0_1": 150}, 0.09)
        self.limits_line("a" * 16, "scouting-app/2.1", 3000, 1, 10, start="2026-12-15T19:00:00Z")
        self.fake.log_lines[-1][1]["timestamp"] = "2026-12-15T19:05:00+00:00"
        code, out = self.run_logs("cutover-report", "--at", "2026-12-15T20:00:00Z", "--before-hours", "24",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        rows = [line.split() for line in lines]
        self.assertIn(["team", "ordinary", "after", "0"], [r[:4] for r in rows])
        self.assertIn("verdict after: too few (0 requests, fewer than 100)", [line.strip() for line in lines])
        self.assertIn(["3,000", "-", "-", "-", "scouting-app/2.1"], rows)
        self.assertIn("no hours after the cutover yet: the user agents' requests after are not read", lines)
        self.assertIn("Refused request forms after the cutover that no refused line of the bake holds: none", lines)

    def test_cutover_report_judges_latency_after_from_the_complete_client_limits_lines_per_size(self):
        # After the cutover (the 12 h from Tue 12-15 08:00 UTC): a client's 190 ordinary requests
        # under 0.1 s and 150 bulk pages of 5 to 10 s; the synthetic test's slow ones left out.
        self.latency_line("a" * 16, "2026-12-15T19:40:00Z", 2, 340, {"b_0_1": 190, "b_10": 150}, max_s=9.0,
                          bulk={"b_10": 150}, bulk_max_s=9.0)
        self.latency_line("s" * 16, "2026-12-15T19:40:00Z", 2, 500, {"b_30": 500}, max_s=29.0,
                          ua="statbotics-synthetic-test/1", bulk={"b_30": 500}, bulk_max_s=29.0)
        code, out = self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        at = lines.index("Latency after the cutover, the verdict (client-limits lines, complete; the rig's and the"
                         " synthetic test's clients left out):")
        ordinary, bulk = lines[at + 1:at + 3]
        self.assertTrue(ordinary.startswith("  ordinary: 190 answered,") and ordinary.endswith("; within 2 s"), ordinary)
        self.assertTrue(bulk.startswith("  bulk: 150 answered,") and "99% 9.0 s" in bulk
                        and bulk.endswith("; over (the bound 5 s)"), bulk)

    def test_cutover_report_gives_no_latency_verdict_from_lines_without_the_split_by_size(self):
        self.latency_line("a" * 16, "2026-12-15T19:40:00Z", 2, 340, {"b_0_1": 190, "b_10": 150}, max_s=9.0,
                          bulk={"b_10": 150}, bulk_max_s=9.0)
        # A line of the release before the split: its requests cannot be placed by size.
        self.latency_line("b" * 16, "2026-12-15T19:40:00Z", 2, 50, {"b_0_1": 50}, max_s=0.09)
        code, out = self.run_logs("cutover-report", "--at", self.AT, "--before-hours", "72", "--after-hours", "12",
                                  "--min-requests", "100", "--min-sample", "100")
        self.assertEqual(code, 0, out)
        self.assertIn("  no verdict: some lines count requests in neither size (written before the split by size);"
                      " read a period that starts after the release that brought it", out.splitlines())

    def test_cutover_report_needs_at_with_a_time_zone(self):
        with self.assertRaises(SystemExit) as e:
            self.run_logs("cutover-report")
        self.assertIn("--at", str(e.exception.code))
        with self.assertRaises(SystemExit) as e:
            self.run_logs("cutover-report", "--at", "2026-12-15T08:00:00")
        self.assertIn("--at", str(e.exception.code))

    def test_quiet_hours_names_the_quietest_window_of_the_server_s_public_requests(self):
        # Two days of the server's lines, one an hour: 100 public requests, 10 from 01:00 to 07:00 PT.
        for i in range(48):
            t = datetime.fromtimestamp(NOW.timestamp() - 48 * 3600 + i * 3600, timezone.utc)
            hour = t.astimezone(ss.PACIFIC).hour
            ts = t.isoformat()
            self.line(ts, "team", "server", {"b_0_1": 10 if 1 <= hour < 7 else 100}, 0.09)
            # Not the server's public requests: a pipeline family, and the API Worker's lines.
            self.line(ts, "failure_check", "server", {"b_0_1": 1000 if hour == 3 else 0}, 0.09)
            self.worker(ts, "team", {"b_0_1": 5000 if hour == 3 else 0}, 0.09)
        code, out = self.quiet("--days", "2", "--window", "01-07")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "The server's public API requests per Pacific hour, a day on average over the"
                                   " last 2 days, the synthetic test's and the rig's own requests left out:")
        hours = {r[0]: r[1] for r in (line.split() for line in lines[1:25])}
        self.assertEqual(len(hours), 24)
        self.assertEqual((hours["00:00"], hours["03:00"], hours["07:00"]), ("100", "10", "100"))
        self.assertEqual(lines[-3:], ["quiet-hours: the quietest 6 hours: 01:00 to 07:00 PT",
                                      "quiet-hours: the window 01:00 to 07:00 PT has 10 public requests an hour; the run"
                                      " asks the server at most about 9,360 an hour, paced to a third of its time",
                                      "quiet-hours: the window 01:00 to 07:00 PT is the quietest; it holds"])
        [q, *_] = self.fake.stats_queries
        self.assertEqual(q["query"], ["event:summary part:server family:[" + ",".join(ss.PUBLIC) + "]"])
        self.assertEqual(q["statsPeriod"], ["2880m"])

    def test_quiet_hours_window_may_cross_midnight(self):
        for i in range(24):
            t = datetime.fromtimestamp(NOW.timestamp() - 24 * 3600 + i * 3600, timezone.utc)
            hour = t.astimezone(ss.PACIFIC).hour
            self.line(t.isoformat(), "match", "server", {"b_0_1": 1 if hour in (22, 23, 0, 1) else 50}, 0.09)
        # One day read holds one whole instance of each window: no day-to-day noise to judge by,
        # so no window is known to hold, the quietest included.
        code, out = self.quiet("--days", "1", "--window", "22-02")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-3], "quiet-hours: the quietest 4 hours: 22:00 to 02:00 PT")
        self.assertEqual(out.splitlines()[-1], "quiet-hours: the window 22:00 to 02:00 PT cannot be judged against"
                                               " 22:00 to 02:00 PT: fewer than 2 whole days of both windows read")
        code, out = self.quiet("--days", "1", "--window", "10-14")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-1], "quiet-hours: the window 10:00 to 14:00 PT cannot be judged against"
                                               " 22:00 to 02:00 PT: fewer than 2 whole days of both windows read")

    def test_quiet_hours_with_no_server_line_fails(self):
        code, out = self.quiet("--days", "7", "--window", "11-17")
        self.assertEqual((code, out), (1, "quiet-hours: no summary lines of the server in the last 7 days\n"))

    def test_quiet_hours_needs_a_window_of_hours(self):
        for args in ((), ("--window", "11"), ("--window", "11-11"), ("--window", "25-03")):
            with self.assertRaises(SystemExit) as e:
                self.quiet("--days", "7", *args)
            self.assertIn("--window", str(e.exception.code))

    def quiet(self, *args):
        return self.run_logs("quiet-hours", *args, "--project", "a-project", "--service", "statbotics-api",
                             "--region", "us-central1")

    def test_quiet_hours_leave_out_the_synthetic_test_s_and_the_rig_s_own_requests(self):
        # Two days: 10 public requests an hour from 01:00 to 07:00 PT, 50 from 13:00 to 19:00, 100
        # otherwise; on the second day the synthetic test and the rig asked 900 public requests
        # an hour from 01:00 to 07:00, which the server's lines count with the rest.
        for i in range(48):
            t = datetime.fromtimestamp(NOW.timestamp() - 48 * 3600 + i * 3600, timezone.utc)
            hour = t.astimezone(ss.PACIFIC).hour
            own = 900 if i >= 24 and 1 <= hour < 7 else 0
            base = 10 if 1 <= hour < 7 else 50 if 13 <= hour < 19 else 100
            self.line(t.isoformat(), "team", "server", {"b_0_1": base + own}, 0.09)
            for k in range(own):
                ua = "statbotics-synthetic-test/1" if k % 3 else "statbotics-rig/ship-check"
                path = "/v3/team/254" if k % 2 else "/v3/matches?year=2026&limit=5"
                self.request(t.replace(minute=k % 60).isoformat(), path, ua)
        # Not public requests, so not in the server's public lines: never subtracted.
        self.request(NOW.replace(hour=11).isoformat(), "/v3/data/failures", "statbotics-rig/failure-check")
        self.request(NOW.replace(hour=11).isoformat(), "/info", "statbotics-rig/ship-check")
        code, out = self.quiet("--days", "2", "--window", "01-07")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        hours = {r[0]: r[1] for r in (line.split() for line in lines[1:25])}
        self.assertEqual((hours["03:00"], hours["14:00"]), ("10", "50"))
        self.assertEqual(lines[-1], "quiet-hours: the window 01:00 to 07:00 PT is the quietest; it holds")
        [cmd] = self.gcloud_calls
        self.assertEqual(cmd[:6], ["gcloud", "--project", "a-project", "logging", "read", cmd[5]])
        self.assertIn('resource.labels.service_name="statbotics-api"', cmd[5])
        self.assertIn('httpRequest.userAgent=~"^(statbotics-synthetic-test/|statbotics-rig)"', cmd[5])
        self.assertIn('timestamp>="2026-12-13T20:00:00Z"', cmd[5])

    def test_a_stated_window_within_the_day_to_day_noise_of_the_quietest_holds(self):
        # Two-hour windows: 01:00 to 03:00 PT holds 20 requests on Mon 12-14 and 30 on Tue 12-15
        # (25 a day); 13:00 to 15:00 holds 26 every day. The quietest wins by 1 request a day,
        # while the daily differences of the two (-4 and 6) spread by 7, so the noise of their
        # mean is 5: which one is quietest changes from day to day, as 11:00 to 17:00 and 21:00
        # to 03:00 PT did on Sun 2026-12-20 and Mon 12-21, so the stated window holds.
        for i in range(48):
            t = datetime.fromtimestamp(NOW.timestamp() - 48 * 3600 + i * 3600, timezone.utc)
            p = t.astimezone(ss.PACIFIC)
            n = (10 if p.day == 14 else 15) if p.hour in (1, 2) else 13 if p.hour in (13, 14) else 100
            self.line(t.isoformat(), "match", "server", {"b_0_1": n}, 0.09)
        code, out = self.quiet("--days", "2", "--window", "13-15")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-3], "quiet-hours: the quietest 2 hours: 01:00 to 03:00 PT")
        self.assertEqual(out.splitlines()[-1], "quiet-hours: the window 13:00 to 15:00 PT holds: 01:00 to 03:00 PT"
                                               " has 1 request a day fewer, within the noise of the mean, 5")

    def test_a_stated_window_busier_than_the_quietest_by_more_than_the_noise_does_not_hold(self):
        # 01:00 to 03:00 PT holds 20 requests each day; 13:00 to 15:00 holds 60 on Sun 12-13 and
        # 50 on Mon 12-14: 35 a day more, the daily differences (30 and 40) spread by 7, the
        # noise of their mean 5.
        for i in range(48):
            t = datetime.fromtimestamp(NOW.timestamp() - 48 * 3600 + i * 3600, timezone.utc)
            p = t.astimezone(ss.PACIFIC)
            n = 10 if p.hour in (1, 2) else (25 if p.day == 14 else 30) if p.hour in (13, 14) else 100
            self.line(t.isoformat(), "match", "server", {"b_0_1": n}, 0.09)
        code, out = self.quiet("--days", "2", "--window", "13-15")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-1], "quiet-hours: the window 13:00 to 15:00 PT does not hold: it has 35"
                                               " requests a day more than 01:00 to 03:00 PT, over the noise of the mean,"
                                               " 5; a person moves SYNTHETIC_WINDOW in the rig's Makefile")

    def step_days(self, latest_per_hour):
        # Seven days: 01:00 to 03:00 PT holds 20 requests an hour every day; 13:00 to 15:00 holds
        # 10 or 30 an hour on alternate days (daily differences -20 and 20 against the quietest)
        # until its latest whole day, Mon 12-14, which holds `latest_per_hour` an hour.
        for i in range(7 * 24):
            t = datetime.fromtimestamp(NOW.timestamp() - 7 * 24 * 3600 + i * 3600, timezone.utc)
            p = t.astimezone(ss.PACIFIC)
            busy = latest_per_hour if p.day == 14 else 10 if p.day % 2 == 0 else 30
            n = 20 if p.hour in (1, 2) else busy if p.hour in (13, 14) else 100
            self.line(t.isoformat(), "match", "server", {"b_0_1": n}, 0.09)
        return self.quiet("--days", "7", "--window", "13-15")

    def test_a_shift_in_traffic_is_refused_on_the_first_whole_day_it_shows(self):
        # The latest day's difference, 100, is past the earlier days' mean of 0 by more than
        # twice their standard deviation of 22; the mean over all seven days, 14, is still
        # within the noise of the mean, 16.
        code, out = self.step_days(70)
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-1], "quiet-hours: the window 13:00 to 15:00 PT does not hold: on the latest"
                                               " whole day it had 100 requests more than 01:00 to 03:00 PT, past the"
                                               " earlier days' mean of 0 by more than 2 of their standard deviations of"
                                               " 22; a person moves SYNTHETIC_WINDOW in the rig's Makefile")

    def test_the_same_days_without_the_shift_hold(self):
        # The latest day at 30 an hour, a difference of 20 as on the busier earlier days.
        code, out = self.step_days(30)
        self.assertEqual(code, 0, out)
        self.assertIn("quiet-hours: the window 13:00 to 15:00 PT holds:", out.splitlines()[-1])

    def test_quiet_hours_fail_when_the_request_logs_cannot_be_read(self):
        self.line(NOW.isoformat(), "team", "server", {"b_0_1": 5}, 0.09)
        self.gcloud = lambda cmd, capture_output, text: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="denied")
        code, out = self.quiet("--days", "1", "--window", "11-17")
        self.assertEqual(code, 1)
        self.assertIn("quiet-hours: gcloud logging read failed (exit 1): denied", out)

    def test_api_latency_reads_size_and_address(self):
        self.summary("2026-12-15T19:00:00Z", "match", "none", {"b_0_1": 6}, 0.1)
        self.worker("2026-12-15T19:00:00+00:00", "match", {"b_0_05": 9}, 0.04)
        self.worker("2026-12-15T19:00:00+00:00", "match", {"b_2": 4}, 1.8, size="bulk", address="legacy")
        code, out = self.run_logs("api-latency", "--hours", "1")
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        at = lines.index("by size and address (the API Worker's lines):")
        rows = [line.split() for line in lines[at + 2:at + 4]]
        self.assertEqual([r[:4] for r in rows], [["match", "ordinary", "primary", "9"],
                                                 ["match", "bulk", "legacy", "4"]])
        self.assertIn("size", self.fake.stats_queries[0]["field"])
        self.assertIn("address", self.fake.stats_queries[0]["field"])

    def test_logs_arrived_fails_naming_how_many_arrived(self):
        self.fake.add_log_line("Test log line from the server (release 0123456789ab) st-2")
        code, out = self.run_logs("logs-arrived", "--mark", "st-2", "--expect", "2")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.slept), ss.LOG_WAIT_S // ss.LOG_POLL_S)
        self.assertEqual(out.splitlines()[-1],
                         f"sentry-logs-arrived: only 1 of 2 log lines marked st-2 arrived in {ss.LOG_WAIT_S} s")


class OpenTests(Base):
    """`make sentry-open`: the issue hygiene design
    (docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md)."""

    def setUp(self):
        super().setUp()
        self.organisation()

    def test_open_lists_and_changes_only_the_mirror_s_issues(self):
        # Another project's issues of every kind open handles: listed, a test report, an alert
        # whose source the failure check does not name. None is listed or changed.
        self.healthy()
        self.fake.add_issue("PENGUINSLICER-4", "TypeError: elsewhere", project=self.OTHER)
        other_test = self.fake.add_issue("PENGUINSLICER-5", "Test report", project=self.OTHER, kind="test")
        other_alert = self.fake.add_issue("PENGUINSLICER-6", "Job late", project=self.OTHER, source="tick",
                                          reason="late")
        mine = self.fake.add_issue("STATBOTICS-PAGES-3", "Error: a page", project="statbotics-pages")
        code, out = self.open_()
        self.assertEqual(code, 0, out)
        self.assertNotIn("PENGUINSLICER", out)
        self.assertTrue(out.startswith("STATBOTICS-PAGES-3  statbotics-pages  "), out)
        self.assertEqual(out.splitlines()[-1][:20], "sentry-open: 1 open.")
        self.assertEqual((other_test["status"], other_alert["status"], mine["status"]),
                         ("unresolved", "unresolved", "unresolved"))
        self.assertEqual(self.fake.writes(), [])
        self.assert_mirror_only(self.fake.issue_queries)

    def test_archiving_test_reports_leaves_another_project_s_alone(self):
        other_test = self.fake.add_issue("PENGUINSLICER-5", "Test report", project=self.OTHER, kind="test")
        mine = self.fake.add_issue("STATBOTICS-SERVER-2", "Test report from the deploy rig", kind="test")
        code, out = self.run_cmd("archive-tests")
        self.assertEqual(code, 0, out)
        self.assertEqual((other_test["status"], mine["status"]), ("unresolved", "ignored"))
        self.assert_mirror_only(self.fake.issue_queries)

    def test_a_missing_mirror_project_fails_naming_it(self):
        del self.fake.projects["statbotics-pages"]
        self.healthy()
        code, out = self.open_()
        self.assertEqual(code, 1, out)
        self.assertEqual(out, "sentry-open: no project statbotics-pages in Sentry (make sentry-setup makes it)\n")
        self.assertEqual(self.fake.issue_queries, [])

    def healthy(self):
        self.fake.failure_check_status = 200
        self.fake.failure_check_body = {"ok": True, "failing": [], "standing": []}

    def open_(self):
        return self.run_cmd("open", "--failure-check-url", CHECK_URL)

    def test_open_lists_each_unresolved_issue_with_count_first_and_last_seen_and_release(self):
        self.healthy()
        self.fake.add_issue("STATBOTICS-SERVER-7", "MirrorWriteError: Update stopped (cycle-trailing)", count=2,
                            first="2026-12-14T21:00:00Z", last="2026-12-15T19:59:30Z",
                            release="016b962407999a1d181ada145f3e7a196358b464", part="pipeline",
                            kind="write-failed", source="cycle-trailing")
        self.fake.add_issue("STATBOTICS-PAGES-1", "Error: page test error", project="statbotics-pages",
                            status="resolved")
        code, out = self.open_()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), [
            "STATBOTICS-SERVER-7  statbotics-server  2 events  first Mon 12-14 13:00 PT (23 h ago)"
            "  last Tue 12-15 11:59 PT  release 016b96240799",
            "  MirrorWriteError: Update stopped (cycle-trailing)",
            "sentry-open: 1 open. Each is something wrong now: fix it, or resolve it in Sentry with a"
            " comment saying why.",
        ])
        [q] = self.fake.issue_queries
        self.assertEqual(q["query"], ["is:unresolved"])

    def test_open_with_a_full_page_of_issues_says_more_may_be_unlisted_and_fails(self):
        # One page of Sentry's search holds 100: past that the list is not the whole.
        self.healthy()
        for n in range(101):
            self.fake.add_issue(f"STATBOTICS-SERVER-{n}", f"Error {n}")
        code, out = self.open_()
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-1], "sentry-open: 100 listed, Sentry's search gives 100 at a time,"
                                                " so more may be unresolved than are listed")

    def test_open_gives_an_age_in_minutes_hours_or_days(self):
        self.assertEqual([ss._age(t, NOW) for t in ("2026-12-15T19:35:00Z", "2026-12-14T21:00:00Z",
                                                    "2026-12-10T20:00:00Z")], ["25 min", "23 h", "5 d"])

    def test_open_with_nothing_open_says_so(self):
        self.healthy()
        code, out = self.open_()
        self.assertEqual((code, out), (0, "sentry-open: nothing open\n"))

    def test_open_resolves_a_failure_check_alert_whose_source_fails_no_more(self):
        """An alert reports a state; when the failure check no longer names its source, the
        state has cleared and the alert is resolved (a new alert reopens it)."""
        self.fake.failure_check_body = {"ok": False, "standing": [], "failing": [
            {"source": "cycle-trailing", "reason": "failed", "kind": "write-failed", "subject": None, "at": None}]}
        late = self.fake.add_issue("STATBOTICS-SERVER-6", "Job late: tick has not finished for 15 min",
                                   part="pipeline", source="tick", reason="late")
        stands = self.fake.add_issue("STATBOTICS-SERVER-8", "Failure check failing (cycle-trailing)",
                                     part="pipeline", source="cycle-trailing", reason="failed")
        code, out = self.open_()
        self.assertEqual(code, 0, out)
        self.assertEqual((late["status"], stands["status"]), ("resolved", "unresolved"))
        lines = out.splitlines()
        self.assertEqual(lines[0], "resolved STATBOTICS-SERVER-6: the failure check no longer names tick"
                                   " (Job late: tick has not finished for 15 min)")
        self.assertTrue(lines[1].startswith("STATBOTICS-SERVER-8  "))
        self.assertTrue(lines[-1].startswith("sentry-open: 1 open."))

    def test_open_archives_test_reports_for_good(self):
        self.healthy()
        test = self.fake.add_issue("STATBOTICS-SERVER-1", "Test report from the server (release 1bd565738341)",
                                   part="server", kind="test")
        code, out = self.open_()
        self.assertEqual(code, 0, out)
        self.assertEqual((test["status"], test["substatus"]), ("ignored", "archived_forever"))
        self.assertEqual(out.splitlines(), [
            "archived STATBOTICS-SERVER-1: a test report (Test report from the server (release 1bd565738341))",
            "sentry-open: nothing open"])

    def test_open_exits_naming_the_failure_check_when_it_gives_no_verdict(self):
        self.fake.failure_check_status = 502
        self.fake.failure_check_body = {"detail": "bad gateway"}
        self.fake.add_issue("STATBOTICS-SERVER-6", "Job late", part="pipeline", source="tick", reason="late")
        with self.assertRaises(SystemExit) as cm:
            self.open_()
        self.assertIn("the failure check answered 502", str(cm.exception))
        self.assertEqual(self.fake.writes(), [])

    def test_setup_archives_test_reports(self):
        test = self.fake.add_issue("STATBOTICS-SERVER-2", "Test report from the deploy rig", kind="test")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertEqual(test["status"], "ignored")
        self.assertIn("test reports: archived STATBOTICS-SERVER-2", out)

    def test_a_refused_change_is_named_and_fails(self):
        self.healthy()
        self.fake.add_issue("STATBOTICS-SERVER-1", "Test report", kind="test")
        self.fake.refuse[("PUT", f"organizations/{ORG}/issues/")] = (403, {"detail": "no"})
        code, out = self.open_()
        self.assertEqual(code, 1)
        self.assertIn("STATBOTICS-SERVER-1: refused (403: no)", out)


if __name__ == "__main__":
    unittest.main()
