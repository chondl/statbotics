"""The week-1 simulation's figures (`watcher_measure/week1_sim.py`): the worst lateness of a
week-1 score's rows in the API over the recorded first Saturday, slow host, TBA's copy at its
oldest, the API's cache included, following the watcher's own order (`handover.order`) and
queue (`writers.Queue`). The figures are the model's deterministic output from the recorded
step times, not a time bound: a change of rules or step times that moves them shows here.
"""

from src.watcher import handover
from watcher_measure import week1_sim as ws


def _worst(figures):
    return {k: figures[k]["max"] for k in ("own", "playing", "start_only")}


def test_reorder_figure():
    """As built the score's own rows waited for every row to be built and the files
    rendered: 207 s, the rest 229 s. Handed over first, before the render: 160 s and at most
    185 s; with orjson's build time, about 155 s, playing rows about 165 s, start-only rows
    at most 180 s."""
    times = ws.score_times()
    assert len(times) == 1167
    built = ws.simulate(ws.load("slow", "as_built"), times, ws.as_built(2026), in_place=False)
    assert _worst(built) == {"own": 207, "playing": 229, "start_only": 229}
    assert built["commits_per_cycle"] == 2.0
    order = ws.simulate(ws.load("slow", "as_built"), times, handover.order([2026]), in_place=False)
    assert _worst(order) == {"own": 160, "playing": 171, "start_only": 185}
    fast = ws.simulate(ws.load("slow", "orjson"), times, handover.order([2026]), in_place=True)
    assert _worst(fast) == {"own": 154, "playing": 163, "start_only": 177}
    assert fast["commits_per_cycle"] == 3.0  # one commit per priority group, never one a batch


def test_slow_store_figure():
    """In-place coalescing changes nothing at 800 rows a second (no send is longer than a
    cycle); at 400, no row's value waits longer than one drain of every row."""
    times = ws.score_times()
    order = handover.order([2026])
    moved = ws.simulate(ws.load("slow", "orjson"), times, order, in_place=False)
    kept = ws.simulate(ws.load("slow", "orjson"), times, order, in_place=True)
    assert _worst(kept) == _worst(moved)
    slow = ws.simulate(ws.load("slow", "orjson", rows_per_s=400.0), times, order, in_place=True)
    assert slow["drain_s"] == 44.1 and slow["max_wait_s"] == 41.2
    assert _worst(slow) == {"own": 154, "playing": 171, "start_only": 199}
