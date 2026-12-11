"""Health checks: data invariants run at the end of every cycle (item 17,
contract 3.7).

Each invariant is a pure function over the cycle's in-memory objects and
the season they belong to, returning one ``InvariantResult`` per check it
makes (``count`` 0 when it holds). BE-1's event checks
(``src/data/invariants_event.py``) and BE-2's location checks
(``src/data/locations.py`` ``location_invariants``) are found by name; this
module owns ``manifest_too_large``, the registry, the ``HEALTH FAIL`` log
line and the ``/info`` ``INVARIANTS`` field.

A failing check logs, once per cycle,

    HEALTH FAIL invariant {name} year={year} count={count} examples={k1},{k2},…

with at most five examples. An email alert on ``^HEALTH FAIL`` is owner
choice 17 and not built.
"""

import traceback
from typing import Any, Callable, Dict, List, NamedTuple, Optional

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

# The failing invariants of the last cycle, by name; {} when all held; None
# before the first cycle in this process. Read by /info.
last_results: Optional[Dict[str, Dict[str, Any]]] = None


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
    """Invariants other units supply, found by module and name."""
    found: List[Invariant] = []
    try:
        from src.data import invariants_event  # type: ignore
    except ImportError:
        invariants_event = None
    if invariants_event is not None:
        listed = getattr(invariants_event, "INVARIANTS", None)
        if listed:
            found.extend(listed)
        else:
            fn = getattr(invariants_event, "event_invariants", None)
            if fn is not None:
                found.append(fn)
    try:
        from src.data.locations import location_invariants  # type: ignore
    except ImportError:
        pass
    else:
        found.append(location_invariants)
    return found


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


def run_invariants(
    objs: objs_type, year: int, invariants: Optional[List[Invariant]] = None
) -> Dict[str, Dict[str, Any]]:
    """Run every invariant over one season's objects; log and record the
    failing ones. Never raises: an invariant that raises is itself a
    failure, named ``{function}_error``."""
    global last_results
    failing: Dict[str, Dict[str, Any]] = {}
    for fn in invariants if invariants is not None else all_invariants():
        try:
            results = list(fn(objs, year))
        except Exception as e:
            traceback.print_exc()
            name = getattr(fn, "__name__", "invariant")
            results = [InvariantResult(f"{name}_error", 1, [type(e).__name__])]
        for result in results:
            if result.count <= 0:
                continue
            print(health_line(year, result))
            failing[result.name] = {
                "year": year,
                "count": result.count,
                "examples": [str(e) for e in result.examples[:MAX_EXAMPLES]],
            }
    last_results = failing
    return failing
