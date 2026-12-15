"""Confirm every season carries what the change-over shims stood in for
(F8.1, F8.3), before the shims are removed.

Reads the pipeline's Google bucket (``GCS_BUCKET``, with Application Default
Credentials) and prints one line per season:

- every event file the season's ``events/{year}`` lists carries
  ``alliances``, a ``display_name`` on each match and ``pre_elim`` in each
  team event's EPA stats;
- a live season's snapshot (one whose ``events/{year}`` the index names) is
  in the current format (zstd);
- every one of the season's ``events``, ``team_years`` and ``teams`` tables
  has the column ``ca_half``.

The last line is ``check-shims: ok`` or ``check-shims: N seasons to
reprocess: …``; each season named is reprocessed (``make reprocess-year``)
and the script run again until it prints ``ok``.

Usage, from ``backend/``:

    GCS_BUCKET=statbotics-staging-site uv run --no-project --python 3.11 \
        --with-requirements requirements.txt python scripts/check_shims.py

Standalone (no ``src`` import), so it needs no other setting.
"""

import gzip
import io
import json
import os
import re
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
TABLES = ("events", "team_years", "teams")
_PARQUET = re.compile(r"^parquet/(\d{4})/([a-z_]+)\.parquet$")
WORKERS = 16


def _download(bucket: Any, name: str) -> Optional[bytes]:
    """The object's bytes, or None when it does not exist."""
    blob = bucket.get_blob(name)
    return None if blob is None else blob.download_as_bytes()


def _json(raw: bytes) -> Any:
    return json.loads(zlib.decompress(raw))


def _event_problems(body: Dict[str, Any]) -> List[str]:
    missing = []
    if "alliances" not in body:
        missing.append("alliances")
    if any("display_name" not in m for m in body.get("matches") or []):
        missing.append("display_name")
    if any(
        "pre_elim" not in ((te.get("epa") or {}).get("stats") or {})
        for te in body.get("team_events") or []
    ):
        missing.append("pre_elim")
    return missing


def _columns(raw: bytes) -> List[str]:
    import pyarrow.parquet as pq

    return list(pq.read_schema(io.BytesIO(raw)).names)


def check_season(
    bucket: Any, manifest: Dict[str, Any], year: int, tables: Dict[str, str]
) -> List[str]:
    """What is wrong with one season, as printable phrases; [] when nothing."""
    blobs = manifest["blobs"]
    epoch = max(int((manifest.get("hist_epochs") or {}).get(str(year), 0)), int(manifest["hist_epoch"]))
    live = f"events/{year}" in blobs

    def key_of(path: str) -> str:
        return blobs[path] if live else f"hist/{epoch}/{path}"

    problems: List[str] = []
    events_raw = _download(bucket, key_of(f"events/{year}"))
    if events_raw is None:
        problems.append("no events file")
        keys: List[str] = []
    else:
        keys = sorted(e["key"] for e in _json(events_raw).get("events") or [])

    def read_event(key: str) -> Tuple[str, Optional[List[str]]]:
        path = f"event/{key}"
        if live and path not in blobs:
            return key, None
        raw = _download(bucket, key_of(path))
        return key, None if raw is None else _event_problems(_json(raw))

    by_field: Dict[str, List[str]] = {}
    absent: List[str] = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for key, missing in pool.map(read_event, keys):
            if missing is None:
                absent.append(key)
                continue
            for field in missing:
                by_field.setdefault(field, []).append(key)
    if absent:
        problems.append("event files missing: " + ", ".join(absent))
    for field in ("display_name", "alliances", "pre_elim"):
        if field in by_field:
            problems.append(f"event files without {field}: " + ", ".join(by_field[field]))

    without = []
    for name in sorted(tables):
        raw = _download(bucket, tables[name])
        if raw is None or "ca_half" not in _columns(raw):
            without.append(name)
    if without:
        problems.append("tables without ca_half: " + ", ".join(without))

    if live:
        snapshot = _download(bucket, f"state/snapshot.{year}")
        if snapshot is None or snapshot[:4] != ZSTD_MAGIC:
            problems.append("snapshot not in the current format")
    return problems


def check(bucket: Any) -> int:
    raw = _download(bucket, "manifest.json")
    if raw is None:
        print("check-shims: no manifest.json")
        return 1
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    manifest = json.loads(raw)
    seasons: Dict[int, Dict[str, str]] = {}
    for logical, key in manifest["blobs"].items():
        m = _PARQUET.match(logical)
        if m:
            tables = seasons.setdefault(int(m.group(1)), {})
            if m.group(2) in TABLES:
                tables[m.group(2)] = key
    failing = []
    for year in sorted(seasons):
        problems = check_season(bucket, manifest, year, seasons[year])
        print(f"{year}: " + ("; ".join(problems) if problems else "ok"))
        if problems:
            failing.append(year)
    if failing:
        names = ", ".join(str(y) for y in failing)
        print(f"check-shims: {len(failing)} seasons to reprocess: {names}")
        return 1
    print("check-shims: ok")
    return 0


def main() -> int:
    name = os.environ["GCS_BUCKET"] if "GCS_BUCKET" in os.environ else ""
    if not name:
        print("check-shims: missing setting: GCS_BUCKET")
        return 2
    from google.cloud import storage

    return check(storage.Client().bucket(name))


if __name__ == "__main__":
    sys.exit(main())
