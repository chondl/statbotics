"""The split of the R2 site index (contract 3.3, amendment A2).

Google's ``manifest.json`` keeps the full ``blobs`` map (schema 1, A1). The
index Cloudflare serves to the new frontend, ``manifest.bin``, is schema 2:
its ``blobs`` hold everything but the per-team entries (``team/{n}`` and
``team/{n}/{y}``) and the Parquet entries, and ``team_parts`` names one part
file per team-number range. A team page reads the one part that holds its
team. Part files exist only in R2, at ``v2/manifest/teams/{start}.{hash}``.

Pure functions, no I/O: ``site_store.publish_index`` writes what
``build_r2_index`` returns.
"""

import re
import zlib
from typing import Any, Callable, Dict, Optional, Tuple

import orjson

from src.google.publish import content_hash, versioned_key
from src.google.year_path import effective_hist_epoch, year_from_path

# Shared with the icon files (contract 2.3) and frontend/src/api/core/
# teamParts.ts; both are checked against tests/data/prepared_files.json.
TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]

R2_INDEX_SCHEMA = 2
PART_PREFIX = "manifest/teams"

_TEAM_PATH = re.compile(r"^team/(\d+)(?:/|$)")


def team_part_start(num: int) -> int:
    """The part holding team ``num``: chosen by ``num % 65536``, so a packed
    B-team id (604B = (1 << 16) | 604) shares its team's part."""
    low = num % 65536
    start = TEAM_PART_STARTS[0]
    for s in TEAM_PART_STARTS:
        if s <= low:
            start = s
    return start


def part_end(start: int) -> Optional[int]:
    i = TEAM_PART_STARTS.index(start)
    return TEAM_PART_STARTS[i + 1] if i + 1 < len(TEAM_PART_STARTS) else None


def team_of_path(path: str) -> Optional[int]:
    """The team number of a per-team logical path, else None."""
    match = _TEAM_PATH.match(path)
    return int(match.group(1)) if match else None


def part_logical(start: int) -> str:
    return f"{PART_PREFIX}/{start}"


def zjson(data: Any) -> bytes:
    """zlib-compressed JSON, the body of every prepared file."""
    return zlib.compress(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS))


def build_r2_index(manifest: Any) -> Tuple[bytes, Dict[str, bytes]]:
    """(manifest.bin body, {part key: part body}) for a Manifest."""
    rest: Dict[str, str] = {}
    parts: Dict[int, Dict[str, str]] = {s: {} for s in TEAM_PART_STARTS}
    for logical in sorted(manifest.blobs):
        key = manifest.blobs[logical]
        if logical.startswith("parquet/"):
            continue
        team = team_of_path(logical)
        if team is None:
            rest[logical] = key
        else:
            parts[team_part_start(team)][logical] = key

    part_files: Dict[str, bytes] = {}
    team_parts: Dict[str, str] = {}
    for start in TEAM_PART_STARTS:
        body = zjson({"start": start, "end": part_end(start), "blobs": parts[start]})
        key = versioned_key(part_logical(start), content_hash(body))
        part_files[key] = body
        team_parts[str(start)] = key

    index = {
        "schema": R2_INDEX_SCHEMA,
        "cycle": manifest.cycle,
        "hist_epoch": manifest.hist_epoch,
        "hist_epochs": dict(manifest.hist_epochs),
        "trailing_year": manifest.trailing_year,
        "trailing_windows": dict(manifest.trailing_windows),
        "chain_pending": manifest.chain_pending,
        "blobs": rest,
        "team_parts": team_parts,
    }
    return zjson(index), part_files


def index_entry_count(manifest: Any) -> int:
    """Entries in manifest.bin's ``blobs`` (what every page reads)."""
    return sum(
        1
        for logical in manifest.blobs
        if not logical.startswith("parquet/") and team_of_path(logical) is None
    )


def resolve_r2(
    path: str,
    index: Dict[str, Any],
    read_part: Callable[[str], Dict[str, Any]],
    curr_year: int,
) -> Optional[str]:
    """The object key (without ``.bin``) a page reads for ``path``, by the
    frontend's rule (contract 3.4); None when missing. Fixed paths are not
    resolved here (their key is the path)."""
    year = year_from_path(path)
    live = {curr_year}
    if index.get("trailing_year") is not None:
        live.add(int(index["trailing_year"]))
    if year is not None and year not in live:
        return f"hist/{effective_hist_epoch(index, year)}/{path}"
    blobs = index.get("blobs") or {}
    if path in blobs:
        return blobs[path]
    team = team_of_path(path)
    if team is not None:
        part_key = (index.get("team_parts") or {}).get(str(team_part_start(team)))
        if part_key is None:
            return None
        return (read_part(part_key).get("blobs") or {}).get(path)
    return None
