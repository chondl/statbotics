#!/usr/bin/env python3
"""Shared rig smoke suite: fast pass/fail, stdlib only (no test framework).

Reads the prepared files the way a page does, through the index (`manifest.bin`)
at the data address, and compares them with the public API. It reads no page
route of the server and no copy in Google's storage. Non-zero exit if any check
fails.

    python3 smoke.py \
        --base-url https://api-statbotics.popcornpenguins.com \
        --data-url https://data-statbotics.popcornpenguins.com \
        --writer tick|switching|watcher|returning \   # the switch record's writer
        [--year 2027] \
        [--server-url https://<the server's own run.app address>] \
        [--run-update]      # trigger one cycle at --server-url, assert the index advanced
                            # (only under --writer tick: otherwise the server refuses it)

Checks:
  1. liveness            /  and /info  -> 200
  2. API reads           /v3/team/254 (team==254 + EPA fields) and
                         /v3/team_years?year=Y (non-empty). The norm_epa.current
                         check doubles as the canary for db-less Team
                         post-processing (a wiped or stale teams publish nulls it).
  3. file reads          the index, teams/all, team_years/Y and one event/KEY,
                         each resolved through the index exactly as the pages
                         resolve it (frontend/src/api/core/resolve.ts): a live
                         year's path by the index's `blobs`, any other year's
                         under its year epoch `hist/{e}/`. A path the index
                         lacks, or a file that does not answer, fails.
  4. consistency probe   a sampled team's EPA in the event/KEY file matches
                         /v3/team_events?event=KEY, and team_years/Y matches
                         /v3/team_years?year=Y (guards against stale files).
  5. --run-update        GET /v3/data/update_curr_year at --server-url (the
                         server's own address: the pipeline's paths are not
                         answered at the API addresses), then assert the index
                         changed.

The year-from-path rule and the hist-epoch rule are loaded from
backend/src/google/year_path.py by file path, so there is no third copy.
"""
import argparse
import importlib.util
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
YEAR_PATH = REPO / "backend" / "src" / "google" / "year_path.py"
CONSTANTS = REPO / "backend" / "src" / "constants.py"

# Send a browser-like User-Agent on every request. Cloudflare (which fronts the
# mirror) returns 403 to the default Python-urllib UA as suspected-bot traffic.
_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) statbotics-smoke/1.0"

TOL = 0.5  # EPA point tolerance for file-vs-API equality
API_LIMIT = 1000  # the public API's largest page
# Paths whose address is the path itself (resolve.ts FIXED_PREFIXES).
FIXED_PREFIXES = ("home/", "icons/", "icon_sheets/")


def _load_year_path():
    spec = importlib.util.spec_from_file_location("year_path", YEAR_PATH)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {YEAR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


year_path = _load_year_path()


def curr_year():
    match = re.search(r"^CURR_YEAR = (\d{4})", CONSTANTS.read_text(), re.M)
    if not match:
        raise SystemExit(f"CURR_YEAR not found in {CONSTANTS}")
    return int(match.group(1))


def http_get(url):
    """(status, body); an HTTP error answer is its status with no body."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


class Suite:
    """One run of the checks. `get(url) -> (status, body)` is the only way out."""

    def __init__(self, get, base_url, data_url, year, curr, server_url=None, say=print):
        self.get = get
        self.base = base_url.rstrip("/")
        self.server = server_url.rstrip("/") if server_url else None
        self.data = data_url.rstrip("/")
        self.year = year
        self.curr = curr
        self.say = say
        self.results = []
        self._index = None

    def check(self, name, fn):
        try:
            detail = fn()
            self.results.append((True, name, detail))
            self.say(f"  PASS  {name}  {detail or ''}")
        # Each check's failure is recorded and printed, and the run exits 1.
        except Exception as e:  # noqa: BLE001
            self.results.append((False, name, str(e)))
            self.say(f"  FAIL  {name}  {e}")

    # --- reads -----------------------------------------------------------

    def api(self, path):
        url = self.base + path
        status, body = self.get(url)
        assert status == 200, f"HTTP {status} for {url}"
        return json.loads(body)

    def index_bytes(self):
        # A cache-buster forces a Cloudflare miss on the index.
        url = f"{self.data}/manifest.bin?cb={int(time.time() * 1000)}"
        status, body = self.get(url)
        assert status == 200, f"HTTP {status} for {self.data}/manifest.bin"
        return body

    def index(self):
        if self._index is None:
            index = json.loads(zlib.decompress(self.index_bytes()))
            assert index.get("hist_epoch") is not None, "the index has no hist_epoch"
            self._index = index
        return self._index

    def resolve(self, path):
        """The address a page reads `path` at (resolve.ts resolvePath)."""
        if path.startswith(FIXED_PREFIXES):
            return f"{self.data}/{path}.bin"
        index = self.index()
        year = year_path.year_from_path(path)
        trailing = index.get("trailing_year")
        live = year is None or year == self.curr or (trailing is not None and year == trailing)
        if not live:
            return f"{self.data}/hist/{year_path.effective_hist_epoch(index, year)}/{path}.bin"
        key = (index.get("blobs") or {}).get(path)
        assert key, f"{path} is not in the index"
        return f"{self.data}/{key}.bin"

    def read(self, path):
        url = self.resolve(path)
        status, body = self.get(url)
        assert status == 200, f"HTTP {status} for {path} at {url}"
        return json.loads(zlib.decompress(body))

    def discover_event(self):
        """The first event of events/Y whose event file has team events."""
        d = self.read(f"events/{self.year}")
        events = d["events"] if isinstance(d, dict) else d
        for e in events:
            key = e["key"] if isinstance(e, dict) else e
            if self.read(f"event/{key}").get("team_events"):
                return key
        raise AssertionError(f"no event of events/{self.year} has team events")

    # --- the suite -------------------------------------------------------

    def run(self, run_update=False):
        y = self.year
        self.say(f"Smoke suite -> api={self.base} data={self.data} year={y}")

        self.say("[1] liveness")
        self.check("GET /", lambda: _eq(self.api("/"), {"Hello": "World"}))
        self.check("GET /info 200", lambda: _is(self.get(self.base + "/info")[0], 200))

        self.say("[2] API reads")

        def _team254():
            d = self.api("/v3/team/254")
            assert d["team"] == 254, f"team != 254: {d.get('team')}"
            assert "norm_epa" in d and d["norm_epa"].get("current") is not None, "no EPA"
            return f"254={d['name']} norm={d['norm_epa']['current']}"

        self.check("/v3/team/254 sane", _team254)

        def _api_team_years():
            tys = self.api(f"/v3/team_years?year={y}&limit={API_LIMIT}")
            assert len(tys) > 100, f"only {len(tys)} team_years"
            return f"{len(tys)} team_years"

        self.check(f"/v3/team_years?year={y} non-empty", _api_team_years)

        self.say("[3] file reads through the index")
        self.check("index manifest.bin", lambda: f"cycle {self.index().get('cycle')}")
        self.check("file teams/all", lambda: _nonempty(self.read("teams/all"), "teams/all"))

        def _file_team_years():
            tys = self.read(f"team_years/{y}")["team_years"]
            assert len(tys) > 100, f"only {len(tys)}"
            return f"{len(tys)} team_years"

        self.check(f"file team_years/{y}", _file_team_years)

        found = {}

        def _file_event():
            found["key"] = self.discover_event()
            d = self.read(f"event/{found['key']}")
            return f"{found['key']}: {len(d['team_events'])} team_events"

        self.check(f"file event/<first of events/{y} with team events>", _file_event)

        self.say("[4] consistency probe (file vs public API)")

        def _event_consistency():
            assert "key" in found, "no event to compare"
            key = found["key"]
            b = {te["team"]: te for te in self.read(f"event/{key}")["team_events"]}
            s = {te["team"]: te for te in self.api(f"/v3/team_events?event={key}&limit={API_LIMIT}")}
            return _compare(b, s, 25, f"event {key}")

        self.check("event file epa == API epa", _event_consistency)

        def _ty_consistency():
            b = {t["team"]: t for t in self.read(f"team_years/{y}")["team_years"]}
            s = {t["team"]: t for t in self.api(f"/v3/team_years?year={y}&limit={API_LIMIT}")}
            return _compare(b, s, 50, f"team_years/{y}")

        self.check(f"team_years file epa == API epa ({y})", _ty_consistency)

        if run_update:
            self.say("[5] update trigger + index advance")

            def _update_advances():
                before = self.index_bytes()
                assert self.server, "no --server-url for the update call"
                code = self.get(f"{self.server}/v3/data/update_curr_year")[0]
                assert code == 200, f"update endpoint HTTP {code}"
                after = self.index_bytes()
                assert after != before, "the index did not change"
                cycle = json.loads(zlib.decompress(after)).get("cycle")
                return f"index advanced to cycle {cycle}"

            self.check("update cycle advances the index", _update_advances)

        failed = [r for r in self.results if not r[0]]
        self.say(f"\n{'FAILED' if failed else 'OK'}: "
                 f"{len(self.results) - len(failed)}/{len(self.results)} checks passed")
        return 1 if failed else 0


def _compare(file_rows, api_rows, sample, label):
    common = sorted(set(file_rows) & set(api_rows))[:sample]
    assert common, f"no common teams between the {label} file and the API"
    worst, worst_team = 0.0, None
    for t in common:
        diff = abs(_epa_total(file_rows[t]["epa"]) - _epa_total(api_rows[t]["epa"]))
        if diff > worst:
            worst, worst_team = diff, t
    assert worst <= TOL, f"team {worst_team} file/API epa diff {worst:.3f} > {TOL}"
    return f"{len(common)} teams checked, max diff {worst:.4f}"


def _epa_total(epa):
    if isinstance(epa, dict):
        for k in ("total_points", "total", "norm", "unitless"):
            if k in epa and isinstance(epa[k], (int, float)):
                return float(epa[k])
    if isinstance(epa, (int, float)):
        return float(epa)
    raise AssertionError(f"cannot extract epa total from {type(epa)}")


def _eq(got, want):
    assert got == want, f"got {got} != {want}"
    return "ok"


def _is(got, want):
    assert got == want, f"got {got} != {want}"
    return str(got)


def _nonempty(obj, label):
    n = len(obj) if hasattr(obj, "__len__") else 0
    assert n > 0, f"{label} empty"
    return f"{n} items"


def main(argv=None, get=http_get):
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True, help="the API address: liveness and the public API")
    p.add_argument("--data-url", required=True, help="the data address the pages read")
    p.add_argument("--server-url", help="the server's own address, where --run-update asks the update trigger")
    p.add_argument("--year", type=int, help="the season to check (default: CURR_YEAR)")
    p.add_argument("--writer", required=True, choices=("tick", "switching", "watcher", "returning"),
                   help="who writes production's data: the switch record's writer (make smoke reads it)")
    p.add_argument("--run-update", action="store_true")
    a = p.parse_args(argv)
    if a.run_update and a.writer != "tick":
        sys.exit(f"smoke: no update call: the switch record names {a.writer}, and only while the tick writes does"
                 " the server take it (otherwise it answers 409 watcher-writes)")
    if a.run_update and not a.server_url:
        sys.exit("smoke: --run-update needs --server-url (the update trigger is answered at the server's own address)")
    curr = curr_year()
    suite = Suite(get, a.base_url, a.data_url, a.year or curr, curr, server_url=a.server_url)
    return suite.run(run_update=a.run_update)


if __name__ == "__main__":
    sys.exit(main())
