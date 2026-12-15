"""Verify one trailing-year (or past-year) event end to end on the mirror.

Read-only: GETs the index (`manifest.bin`) and the prepared files from the data
address, and the event and its matches from the public API. Never calls a
/v3/data/* or /v3/site/* route.

Prints the index's trailing state (``trailing_year``, ``hist_epochs``, the
count of the year's non-Parquet year keys), then resolves ``events/Y`` and
``event/EVENT`` exactly as the pages do (frontend/src/api/core/resolve.ts):

- a live year's path (``CURR_YEAR`` or the index's ``trailing_year``) is read at
  the key the index's ``blobs`` names;
- any other year's under its year epoch,
  ``hist/{max(hist_epochs[year] ?? 0, hist_epoch)}/{path}``.

There is no second address: a path the index lacks, or a file that does not
answer, fails. Exits non-zero then, if the event page and the API disagree
(status, num_teams, match count), if EVENT is missing from events/Y, or if an
``--expect-*`` value differs. Run through ``make verify-trailing``.

The year-from-path rule and the hist-epoch rule are loaded from
backend/src/google/year_path.py by file path, so there is no third copy.
Stdlib only.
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
from typing import Any, Callable, Optional, Tuple

REPO = Path(__file__).resolve().parents[4]
YEAR_PATH = REPO / "backend" / "src" / "google" / "year_path.py"
CONSTANTS = REPO / "backend" / "src" / "constants.py"
USER_AGENT = "statbotics-verify-trailing"

Get = Callable[[str], Tuple[int, bytes]]


def _load_year_path() -> Any:
    spec = importlib.util.spec_from_file_location("year_path", YEAR_PATH)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {YEAR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


year_path = _load_year_path()


def _curr_year() -> int:
    match = re.search(r"^CURR_YEAR = (\d{4})", CONSTANTS.read_text(), re.M)
    if not match:
        raise SystemExit(f"CURR_YEAR not found in {CONSTANTS}")
    return int(match.group(1))


def http_get(url: str) -> Tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def fetch_index(get: Get, data_url: str) -> Optional[dict]:
    """The index, or None when it does not answer 200 or has no ``hist_epoch``."""
    # A cache-buster forces a Cloudflare miss on the index.
    status, raw = get(f"{data_url}/manifest.bin?cb={int(time.time() * 1000)}")
    if status != 200:
        return None
    index = json.loads(zlib.decompress(raw))
    if index.get("hist_epoch") is None:
        return None
    return index


def resolve(data_url: str, path: str, index: dict, curr_year: int) -> Optional[str]:
    """resolve.ts resolvePath for a year path: the URL, or None when the index lacks it."""
    year = year_path.year_from_path(path)
    trailing = index.get("trailing_year")
    live = year is None or year == curr_year or (trailing is not None and year == trailing)
    if not live:
        epoch = year_path.effective_hist_epoch(index, year)
        return f"{data_url}/hist/{epoch}/{path}.bin"
    key = (index.get("blobs") or {}).get(path)
    return f"{data_url}/{key}.bin" if key else None


def fetch_page(
    get: Get, data_url: str, path: str, index: dict, curr_year: int
) -> Tuple[Optional[Any], str]:
    """(payload, source); the payload is None on a miss, and source says why."""
    url = resolve(data_url, path, index, curr_year)
    if url is None:
        return None, f"{path} is not in the index"
    status, raw = get(url)
    if status != 200:
        return None, f"{url} (HTTP {status})"
    return json.loads(zlib.decompress(raw)), url


def main(argv: Optional[list] = None, get: Get = http_get) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--data-url", required=True, help="the data address the pages read")
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--event", required=True)
    parser.add_argument("--expect-teams", type=int)
    parser.add_argument("--expect-matches", type=int)
    args = parser.parse_args(argv)
    data_url = args.data_url.rstrip("/")
    api_url = args.api_url.rstrip("/")
    year, event = args.year, args.event
    failures = []

    index = fetch_index(get, data_url)
    if index is None:
        print("manifest.bin: unreadable, or without hist_epoch")
        return 1
    blobs = index.get("blobs") or {}
    year_keys = [
        k
        for k in blobs
        if year_path.year_from_path(k) == year and not k.startswith("parquet/")
    ]
    trailing_year = index.get("trailing_year")
    curr_year = _curr_year()
    live = year == curr_year or year == trailing_year
    print("== index ==")
    print(f"  cycle                   {index.get('cycle')}")
    print(f"  trailing_year           {json.dumps(trailing_year)}")
    print(f"  hist_epoch              {index.get('hist_epoch')}")
    print(f"  hist_epochs             {json.dumps(index.get('hist_epochs') or {})}")
    print(f"  {'year epoch of ' + str(year):<24}{year_path.effective_hist_epoch(index, year)}")
    print(f"  {'non-Parquet year keys':<24}{len(year_keys)}")
    print(f"  {'live year':<24}{live} (CURR_YEAR {curr_year})")

    print(f"== events/{year} ==")
    events_page, source = fetch_page(get, data_url, f"events/{year}", index, curr_year)
    print(f"  source                  {source}")
    if events_page is None:
        failures.append(f"events/{year} missing: {source}")
        listed = False
    else:
        listed = any(e.get("key") == event for e in events_page.get("events", []))
        print(f"  events                  {len(events_page.get('events', []))}")
    print(f"  {event + ' listed':<24}{listed}")
    if not listed:
        failures.append(f"{event} missing from events/{year}")

    print(f"== event/{event} (page) ==")
    page, source = fetch_page(get, data_url, f"event/{event}", index, curr_year)
    print(f"  source                  {source}")
    page_vals: Optional[Tuple[Any, Any, int]] = None
    if page is None:
        failures.append(f"event/{event} missing: {source}")
    else:
        ev = page.get("event") or {}
        page_vals = (ev.get("status"), ev.get("num_teams"), len(page.get("matches") or []))
        print(f"  status                  {page_vals[0]}")
        print(f"  num_teams               {page_vals[1]}")
        print(f"  matches                 {page_vals[2]}")

    print(f"== API {event} ==")
    status, raw = get(f"{api_url}/v3/event/{event}")
    api_event = json.loads(raw) if status == 200 else {}
    status_m, raw_m = get(f"{api_url}/v3/matches?event={event}")
    api_matches = json.loads(raw_m) if status_m == 200 else None
    api_vals = (
        api_event.get("status"),
        api_event.get("num_teams"),
        len(api_matches) if isinstance(api_matches, list) else None,
    )
    print(f"  /v3/event               HTTP {status}")
    print(f"  status                  {api_vals[0]}")
    print(f"  num_teams               {api_vals[1]}")
    print(f"  /v3/matches             HTTP {status_m}, count {api_vals[2]}")

    if page_vals is not None and page_vals != api_vals:
        failures.append(
            f"page (status, num_teams, matches) {page_vals} != API {api_vals}"
        )
    for name, expected, i in (
        ("num_teams", args.expect_teams, 1),
        ("matches", args.expect_matches, 2),
    ):
        if expected is None:
            continue
        for label, vals in (("page", page_vals), ("API", api_vals)):
            got = vals[i] if vals is not None else None
            if got != expected:
                failures.append(f"{label} {name} {got} != expected {expected}")

    print("== result ==")
    if failures:
        for f in failures:
            print(f"  FAIL {f}")
        return 1
    print("  OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
