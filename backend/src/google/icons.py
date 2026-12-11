"""Icon files (items 5, 6; contract 2.3): one set per season, split by team
number, read by every page.

Logical path and GCS key `icons/{year}/{start}`, one per start in
TEAM_PART_STARTS; fixed names outside `v2/`, outside the manifest, never under
`hist/`, so garbage collection never lists them. Body: zlib JSON, as every
prepared file:

    {"year": 2026, "start": 4000,
     "teams": {"4414": {"icon": "data:image/webp;base64,...", "white": true}}}

A team with no icon has no key. Written to the R2 mirror
(site_store.mirror_put) and then GCS, only when its bytes differ from what
GCS holds, so a browser that revalidates after its day
downloads a file again only when an avatar in it changed.
"""

import base64
import hashlib
import zlib
from typing import Any, Dict, List, Optional

import orjson

from src.google import site_store
from src.google.team_parts import TEAM_PART_STARTS, team_part_start

ICON_CACHE = "public, max-age=86400"


def icon_key(year: int, start: int) -> str:
    return f"icons/{year}/{start}"


def _bucket() -> Any:
    from src.google.storage import _bucket as storage_bucket

    return storage_bucket()


def build_parts(year: int, entries: Dict[int, Dict[str, Any]]) -> Dict[int, bytes]:
    """Every part's body for a season: team id -> {"icon", "white"}. Keys are
    team ids as strings (packed ids for B-teams), sorted, so an unchanged set
    of icons gives the same bytes."""
    teams: Dict[int, Dict[str, Dict[str, Any]]] = {s: {} for s in TEAM_PART_STARTS}
    for team in sorted(entries):
        teams[team_part_start(team)][str(team)] = entries[team]
    out: Dict[int, bytes] = {}
    for start in TEAM_PART_STARTS:
        body = {"year": year, "start": start, "teams": teams[start]}
        out[start] = zlib.compress(orjson.dumps(body), 9)
    return out


def _md5_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.md5(data).digest()).decode("ascii")


def write_icon_files(
    year: int, entries: Dict[int, Dict[str, Any]], bucket: Any = None
) -> List[str]:
    """Write the season's icon files whose bytes changed; return their keys."""
    bucket = bucket if bucket is not None else _bucket()
    written: List[str] = []
    for start, data in build_parts(year, entries).items():
        key = icon_key(year, start)
        stored = bucket.get_blob(key)
        if stored is not None and stored.md5_hash == _md5_b64(data):
            continue
        # R2 first: a failed R2 write leaves Google's copy old, so the next
        # attempt sees a difference and writes both (see site_store.put_fixed).
        site_store.mirror_put(key, data, ICON_CACHE)
        blob = bucket.blob(key)
        blob.cache_control = ICON_CACHE
        blob.upload_from_string(data, "application/octet-stream")
        written.append(key)
    return written


def read_icon_files(year: int, bucket: Any = None) -> Optional[Dict[str, Dict[str, Any]]]:
    """Every team entry of a season's icon files, by team id string; None when
    the season has no icon files at all."""
    bucket = bucket if bucket is not None else _bucket()
    out: Dict[str, Dict[str, Any]] = {}
    found = False
    for start in TEAM_PART_STARTS:
        blob = bucket.get_blob(icon_key(year, start))
        if blob is None:
            continue
        found = True
        body = orjson.loads(zlib.decompress(blob.download_as_bytes()))
        out.update(body["teams"])
    return out if found else None
