"""Trailing publish (trailing-year refresh spec §6).

While the trailing window is open the trailing year publishes like the
current year: its site blobs and its Parquet go out as versioned ``v2/``
objects through the manifest, in ONE manifest write, and no hist blob is
written. The write re-checks the window inside the manifest mutation, so a
trailing publish that commits after the window closed aborts (Review Focus
4) rather than re-adding keys window close has just removed.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from google.api_core.exceptions import NotFound

from src.data import trailing
from src.data.utils import objs_type
from src.db.models import Team
from src.google import storage
from src.google.store_calls import record
from src.google.parquet import build_parquet_uploads, parquet_logical
from src.google.publish import Manifest, plan_uploads
from src.google.year_path import year_from_path

TRAILING_STATUS_OBJECT = "trailing/status.json"


class TrailingClosed(Exception):
    """The trailing window closed before the trailing publish committed."""


# Logical site-blob paths rendered by the last trailing publish, per year.
# stamp_trailing_bootstrap removes the year's other year keys.
_last_rendered: Dict[int, Set[str]] = {}


def _require_live(year: int) -> None:
    if not trailing.is_live_year(year):
        raise TrailingClosed(f"trailing window closed for {year}")


def trailing_publish(year: int, objs: objs_type, teams: List[Team]) -> bool:
    """Publish the trailing year's site blobs and Parquet in one manifest
    write; unchanged paths upload nothing. Returns whether
    ``parquet/{year}/team_years.parquet`` changed; when it did, the same
    manifest write sets ``chain_pending``. Raises TrailingClosed
    (writing no manifest) once the window has closed, and lets a
    ManifestReadError propagate before any upload."""
    _require_live(year)
    # A ManifestReadError stops the cycle (recorded) before any upload.
    prev = storage._read_prev_manifest()
    out = storage.Rendered(prev)
    rendered = storage.render_site_blobs(year, objs, teams, live=True, out=out)
    parquet = build_parquet_uploads(year, objs, teams)

    cycle = datetime.now(timezone.utc).isoformat()
    plan = plan_uploads(rendered, prev, cycle)
    storage._fold_parquet(plan, prev, parquet)
    team_years_changed = parquet_logical(year, "team_years") in plan.blob_updates

    def mutate(m: Manifest) -> None:
        _require_live(year)
        out.apply(m)
        # Same write as the digest change: a crash before the chained
        # current-year re-render leaves the gate a record to act on.
        if team_years_changed:
            m.chain_pending = True

    list_changes = bool(out.failed or (out.retry & set(out.files)))
    if plan.uploads or plan.blob_updates or plan.blob_removals or list_changes:
        # The plan's delta is applied only to the in-memory copy; the guard
        # raising aborts the whole write.
        storage._publish(plan, mutate=mutate)
    else:
        _require_live(year)
    out.clear_built()

    # A file that could not be built keeps its index entry (its last copy):
    # stamp_trailing_bootstrap must not remove it.
    _last_rendered[year] = set(rendered) | out.failed
    return team_years_changed


def _unrendered_year_keys(manifest: Manifest, year: int, keep: Set[str]) -> List[str]:
    return [
        k
        for k in manifest.blobs
        if year_from_path(k) == year
        and not k.startswith("parquet/")
        and k not in keep
    ]


def stamp_trailing_bootstrap(year: int) -> None:
    """After a full trailing cycle's snapshot: remove the year's year keys
    the last trailing publish did not render (Parquet keys stay) and stamp
    ``trailing_year = year``, in one manifest write."""
    keep = _last_rendered.get(year)
    if keep is None:
        raise RuntimeError(f"no trailing publish of {year} in this process")

    def mutate(m: Manifest) -> None:
        _require_live(year)
        for key in _unrendered_year_keys(m, year, keep):
            m.blobs.pop(key, None)
        m.trailing_year = year

    storage.update_manifest(mutate)


def write_trailing_status(status: Dict[str, Any]) -> None:
    """``trailing/status.json`` (no-store), read by /info. A write that
    fails is recorded (``write-failed``) and raised: it stops the trailing
    cycle like any other store call (F1.1)."""
    blob = storage._bucket().blob(TRAILING_STATUS_OBJECT)
    blob.cache_control = "no-store"
    try:
        blob.upload_from_string(json.dumps(status), "application/json")
    except Exception:
        record("write-failed", TRAILING_STATUS_OBJECT)
        raise


def read_trailing_status() -> Optional[Dict[str, Any]]:
    """``trailing/status.json`` for /info; None when it does not exist. A
    read that fails, or a status that is not an object, raises."""
    try:
        raw = storage._bucket().blob(TRAILING_STATUS_OBJECT).download_as_bytes()
    except NotFound:
        return None
    status = json.loads(raw)
    if not isinstance(status, dict):
        raise ValueError(f"{TRAILING_STATUS_OBJECT} is not an object")
    return status


def chain_pending_now() -> bool:
    """The manifest's chain_pending flag. A manifest read that fails is
    recorded and raised: the trailing cycle fails, and the flag stays in
    the index for the gate to act on."""
    try:
        manifest = storage.read_manifest()
    except storage.ManifestReadError:
        record("read-failed", "manifest.json")
        raise
    return manifest is not None and manifest.chain_pending
