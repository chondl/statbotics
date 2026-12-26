"""Trailing publish (trailing-year refresh spec §6).

While the trailing window is open the trailing year publishes like the
current year: its site blobs and its Parquet go out as versioned ``v2/``
objects through the manifest, in ONE manifest write, and no hist blob is
written. The write re-checks the window inside the manifest mutation, so a
trailing publish that commits after the window closed aborts (Review Focus
4) rather than re-adding keys window close has just removed.
"""

import json
from typing import Any, Dict, List, Optional, Set

import src.constants as constants
from src import clock
from src.data import trailing
from src.data.utils import objs_type
from src.db.models import Team
from src.google import state_objects, storage
from src.google.store_calls import record
from src.google.parquet import ParquetBuild, build_parquet, parquet_logical
from src.google.publish import Manifest, plan_uploads
from src.google.year_path import year_from_path
from src.site.freshness import event_window

TRAILING_STATUS_OBJECT = "trailing/status.json"


class TrailingClosed(Exception):
    """The trailing window closed before the trailing publish committed."""


# Logical site-blob paths rendered by the last trailing publish, per year.
# stamp_trailing_bootstrap removes the year's other year keys.
_last_rendered: Dict[int, Set[str]] = {}


def _require_live(year: int) -> None:
    if not trailing.is_live_year(year):
        raise TrailingClosed(f"trailing window closed for {year}")


def unsettled_windows(events: List[Any], now_ms: int) -> Dict[str, List[int]]:
    """The window of each event whose window has not ended at ``now_ms``, by
    key (``Manifest.trailing_windows``). An event without two valid dates
    has no window and fails the health check ``event_without_valid_dates``."""
    out: Dict[str, List[int]] = {}
    for e in sorted(events, key=lambda e: e.key):
        window = event_window(e.start_date, e.end_date)
        if window is not None and now_ms < window[1]:
            out[e.key] = list(window)
    return out


def trailing_publish(
    year: int, objs: objs_type, teams: List[Team], built: Optional[ParquetBuild] = None
) -> bool:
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
    rendered = storage.render_site_blobs(
        year, objs, teams, live=True, out=out, digest_of=(prev or Manifest()).hash_for
    )
    # The four Upcoming files hold the live seasons' matches together (leftover
    # 5.2): this season's from its objects, the current season's from its
    # published files. ``rendered`` is ``out.files``, so they join the plan.
    out.many(*storage.upcoming_files(objs, prev, constants.CURR_YEAR))
    # ``built``: the tables the caller built from these objects, handed on to the row
    # store's step too.
    parquet = (built or build_parquet(year, objs, teams)).uploads

    cycle = clock.now().isoformat()
    plan = plan_uploads(rendered, prev, cycle)
    storage._fold_parquet(plan, prev, parquet)
    team_years_changed = parquet_logical(year, "team_years") in plan.blob_updates
    windows = unsettled_windows(list(objs[2].values()), clock.now_ms())

    def mutate(m: Manifest) -> None:
        _require_live(year)
        out.apply(m)
        m.trailing_windows = windows
        # Same write as the digest change: a crash before the chained
        # current-year re-render leaves the gate a record to act on.
        if team_years_changed:
            m.chain_pending = True

    list_changes = bool(out.failed or (out.retry & set(out.files)))
    windows_changed = prev is None or prev.trailing_windows != windows
    if (
        plan.uploads
        or plan.blob_updates
        or plan.blob_removals
        or list_changes
        or windows_changed
    ):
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
    try:
        state_objects.upload(storage._bucket(), TRAILING_STATUS_OBJECT, json.dumps(status), "application/json")
    except Exception:
        record("write-failed", TRAILING_STATUS_OBJECT)
        raise


def read_trailing_status() -> Optional[Dict[str, Any]]:
    """``trailing/status.json`` for /info, read by generation
    (``state_objects``); None when it does not exist. A read that fails (a
    read that would get an older copy included: ``StaleRead``), or a status
    that is not an object, raises."""
    pinned = state_objects.read(storage._bucket(), TRAILING_STATUS_OBJECT)
    if pinned is None:
        return None
    status = json.loads(pinned[0])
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
