"""Health checks: data invariants run at the end of every cycle (item 17,
contract 3.7).

Each invariant is a pure function over the cycle's in-memory objects and
the season they belong to, returning ``InvariantResult``s (a check that
holds gives ``count`` 0, or no result). The event checks
(``src/data/invariants_event.py``) and the location checks
(``src/data/locations.py`` ``location_invariants``) are found by name; this
module owns ``manifest_too_large``, the registry and the ``HEALTH FAIL`` log
line.

A failing check logs, once per cycle,

    HEALTH FAIL invariant {name} year={year} count={count} examples={k1},{k2},…

with at most five examples, and the cycle's run records
``health-check-failed`` with the season, which the failure check shows and
Sentry is told of (``src/failures``). ``scripts/check_health.py`` runs the
same checks read-only over the live seasons' snapshots.
"""

import importlib
from typing import Any, Callable, Dict, List, NamedTuple, Optional

from src import failures
from src.data.utils import objs_type


class InvariantResult(NamedTuple):
    name: str
    count: int
    examples: List[str]


Invariant = Callable[[objs_type, int], List[InvariantResult]]

MAX_EXAMPLES = 5
# Entries in the site index every page reads (manifest.bin's blobs).
MANIFEST_LIMIT = 1000

_registered: List[Invariant] = []


def register(fn: Invariant) -> Invariant:
    if fn not in _registered:
        _registered.append(fn)
    return fn


@register
def manifest_too_large(objs: objs_type, year: int) -> List[InvariantResult]:
    """The site index every page reads stays under MANIFEST_LIMIT entries
    (per-team entries live in the team parts)."""
    from src.google import site_store

    n = site_store.last_index_entries
    if n is None:
        return []
    over = n > MANIFEST_LIMIT
    return [
        InvariantResult(
            "manifest_too_large",
            n if over else 0,
            [f"entries={n}", f"limit={MANIFEST_LIMIT}"] if over else [],
        )
    ]


def _external() -> List[Invariant]:
    """Invariants other units supply, found by module and name:
    ``src.data.invariants_event.INVARIANTS`` and ``SHAPE_INVARIANTS`` (lists) and
    ``src.data.locations.location_invariants``. Imported here, at call time,
    because both modules import this one for ``InvariantResult``. Looked up
    through ``importlib`` (``sys.modules``), not as attributes of the
    ``src.data`` package."""
    event_module = importlib.import_module("src.data.invariants_event")
    location_module = importlib.import_module("src.data.locations")
    return [
        *event_module.INVARIANTS,
        *event_module.SHAPE_INVARIANTS,
        location_module.location_invariants,
    ]


def all_invariants() -> List[Invariant]:
    out = list(_registered)
    for fn in _external():
        if fn not in out:
            out.append(fn)
    return out


def health_line(year: int, result: InvariantResult) -> str:
    examples = ",".join(str(e) for e in result.examples[:MAX_EXAMPLES])
    return (
        f"HEALTH FAIL invariant {result.name} year={year} "
        f"count={result.count} examples={examples}"
    )


def check(
    objs: objs_type, year: int, invariants: Optional[List[Invariant]] = None
) -> Dict[str, Dict[str, Any]]:
    """Run every invariant over one season's objects and log the failing
    ones; record nothing. An invariant that raises is not caught: a check
    that cannot judge fails its run (``run-failed``)."""
    failing: Dict[str, Dict[str, Any]] = {}
    for fn in invariants if invariants is not None else all_invariants():
        for result in fn(objs, year):
            failures.count("health_checks")
            if result.count <= 0:
                continue
            failures.count("health_checks_failed")
            print(health_line(year, result))
            failing[result.name] = {
                "year": year,
                "count": result.count,
                "examples": [str(e) for e in result.examples[:MAX_EXAMPLES]],
            }
    return failing


def run_invariants(
    objs: objs_type, year: int, invariants: Optional[List[Invariant]] = None
) -> Dict[str, Dict[str, Any]]:
    """``check``, then a failing season is ``health-check-failed`` with the
    season as subject in the run this thread is in (F4.2: kept per season,
    because each cycle source's object holds its own seasons). Every
    pipeline entry point runs inside a run; a direct call outside one (a test
    driving a cycle function) has no source to record under, and its
    ``HEALTH FAIL`` lines are its record."""
    failing = check(objs, year, invariants)
    if failing and failures.in_run():
        failures.current().fail("health-check-failed", str(year))
    return failing
