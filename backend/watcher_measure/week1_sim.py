"""The week-1 simulation: how late a week-1 score's rows reach the API, worst case, from
measured and derived step times (the season-file plan, Unit 8; the week-1 investigation of
Wed 2026-12-23).

A discrete-event model of the watcher's cycle loop and its rows writer over the recorded
scores of Sat 2026-03-07 (`tests/data/week1_scores.json`) at their recorded times. It
follows the watcher's own rules, not a copy of them: a cycle's steps come from
`handover.order` (or ``AS_BUILT``, the order before it, for comparison), and the rows
writer's queue is `writers.Queue`, with its own-first rule, its give-way at a batch
boundary and its coalescing.

- A score that appears at TBA at ``t`` is seen by the first cycle starting at least
  ``tba_age_s`` later (61 s: TBA's edge copy at its oldest).
- A cycle that sees a week-1 score asks, computes the season, then walks the order's steps:
  finding the changed rows (``plan_s``), building each group's rows (rows x the build time a
  row), handing a batch to the rows writer, rendering (``render_s``). The next cycle
  starts ``interval_s`` after this one did, or when it ends if later. A cycle that sees no
  score hands nothing over.
- Every week-1 score changes the same rows (``rows``: the score's own, the playing rows, the
  start-only rows; 17,624 in all at the recorded score 2026miche_qm25). They are modelled
  as blocks of ``batch_rows``; the own rows of each cycle are rows of their own.
- The rows writer takes a batch from the queue and sends it a block at a time, each block
  taking ``max(min_batch_s, rows / rows_per_s)``; before each block after the first, a
  season-wide batch gives way when an own batch waits (commits what it sent; the rest
  waits again). A batch is committed when its last block is sent.
- A row is in the API's answers ``api_cache_s`` after the commit that holds it.

Per score, the lateness of its own rows, of the playing rows and of the start-only rows: from
its appearance at TBA to the moment every row of the group holds a value from a cycle that
saw it, plus the API's cache. ``max_wait_s``: the longest any row's value waited from being
handed over to its commit; ``drain_s``: the time to send every row once. The figures are
the model's deterministic output, not a measurement.

``python -m watcher_measure.week1_sim`` prints each variant's figures.
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.watcher import handover
from src.watcher.handover import BUILD, HAND_ROWS, OWN_ROWS, PLAN, PLAYING_ROWS, RENDER, START_ONLY_ROWS, Step
from src.watcher.writers import SEASON, Batch, Queue

DATA = Path(__file__).resolve().parents[1] / "tests" / "data"
GROUPS = (OWN_ROWS, PLAYING_ROWS, START_ONLY_ROWS)


def as_built(year: int) -> List[Step]:
    """The order before `handover.order`: every changed row built, the files rendered, then
    the own rows and all the other rows handed over as one season-wide batch."""
    return [
        Step(PLAN, year),
        *[Step(BUILD, year, (g,)) for g in GROUPS],
        Step(RENDER, year),
        Step(HAND_ROWS, None, (OWN_ROWS,)),
        Step(HAND_ROWS, None, (PLAYING_ROWS, START_ONLY_ROWS)),
    ]


@dataclass
class Host:
    ask_s: float
    compute_s: float
    plan_s: float
    render_s: float
    build_ms_per_row: float


@dataclass
class Model:
    """What a run is given: the steps' times and the row store's pace."""

    host: Host
    rows: Dict[str, int]
    rows_per_s: float
    batch_rows: int
    min_batch_s: float
    tba_age_s: float
    api_cache_s: float
    interval_s: float


def load(host: str, encoder: str, rows_per_s: Optional[float] = None) -> Model:
    """The recorded step times (`tests/data/week1_step_times.json`) for a host (``slow``,
    ``fast``) and a row encoder (``as_built``, ``orjson``)."""
    d = json.loads((DATA / "week1_step_times.json").read_text())
    h = d["hosts"][host]
    send = d["send"]
    return Model(
        host=Host(h["ask_s"], h["compute_s"], h["plan_s"], h["render_s"], h["build_ms_per_row"][encoder]),
        rows=dict(d["rows"]),
        rows_per_s=send["rows_per_s"] if rows_per_s is None else rows_per_s,
        batch_rows=send["batch_rows"],
        min_batch_s=send["min_batch_s"],
        tba_age_s=d["tba_age_s"],
        api_cache_s=d["api_cache_s"],
        interval_s=d["interval_s"],
    )


def score_times() -> List[float]:
    return sorted(json.loads((DATA / "week1_scores.json").read_text())["times"])


@dataclass
class _Writer:
    """The rows writer: one batch at a time from the queue, a block at a time."""

    m: Model
    queue: Queue
    at: float = 0.0
    batch: Optional[Batch] = None
    blocks: List[Any] = field(default_factory=list)
    sent: List[Any] = field(default_factory=list)
    committed: Dict[Any, int] = field(default_factory=dict)
    handed: Dict[Any, List[Tuple[int, float]]] = field(default_factory=dict)
    max_wait_s: float = 0.0
    commits: int = 0
    on_commit: Any = None

    def put(self, batch: Batch, t: float) -> None:
        for key, (version, _) in batch.items.items():
            self.handed.setdefault(key, []).append((version, t))
        self.queue.put(batch)

    def _commit(self) -> None:
        assert self.batch is not None
        self.commits += 1
        for key in self.sent:
            version = self.batch.items[key][0]
            self.committed[key] = max(self.committed.get(key, 0), version)
            left = []
            for v, t in self.handed.get(key, []):
                if v <= version:
                    self.max_wait_s = max(self.max_wait_s, self.at - t)
                else:
                    left.append((v, t))
            self.handed[key] = left
        self.on_commit(self.at, self.sent)
        self.sent = []

    def advance(self, until: float) -> None:
        """Everything the writer starts before ``until`` (a block started finishes)."""
        while self.at < until:
            if self.batch is None:
                if not self.queue.batches:
                    self.at = until
                    return
                self.batch = self.queue.take()
                self.blocks = [] if self.batch is None else list(self.batch.items)
                continue
            if not self.blocks:
                self._commit()
                self.batch = None
                continue
            if self.sent and self.batch.step == SEASON and self.queue.own_waiting():
                self._commit()
                rest = {k: self.batch.items[k] for k in self.blocks}
                self.queue.wait_again(self.batch, rest)
                self.batch, self.blocks = None, []
                continue
            key = self.blocks.pop(0)
            self.at += max(self.m.min_batch_s, self.batch.items[key][1] / self.m.rows_per_s)
            self.sent.append(key)


def _blocks(group: str, n: int, batch_rows: int) -> List[Tuple[Tuple[str, int], int]]:
    return [((group, i), min(batch_rows, n - i * batch_rows)) for i in range(math.ceil(n / batch_rows))]


def simulate(m: Model, times: Sequence[float], order: Sequence[Step], in_place: bool) -> Dict[str, Any]:
    """One run over the scores; the figures named in the module's text."""
    seen = sorted((t + m.tba_age_s, t) for t in times)
    blocks = {g: _blocks(g, m.rows[g], m.batch_rows) for g in (PLAYING_ROWS, START_ONLY_ROWS)}
    group_keys = {g: [k for k, _ in b] for g, b in blocks.items()}
    reached: Dict[str, Dict[int, float]] = {g: {} for g in group_keys}
    low = {g: 0 for g in group_keys}
    own_done: Dict[int, float] = {}

    def on_commit(at: float, keys: List[Any]) -> None:
        for key in keys:
            if key[0] == OWN_ROWS:
                own_done.setdefault(key[1], at)
        for g, ks in group_keys.items():
            now = min(writer.committed.get(k, 0) for k in ks)
            for v in range(low[g] + 1, now + 1):
                reached[g][v] = at
            low[g] = max(low[g], now)

    writer = _Writer(m, Queue(in_place), at=seen[0][0] - 5, on_commit=on_commit)
    t = seen[0][0] - 5
    end = seen[-1][0] + 3600
    cycle = 0
    i = 0
    cycle_of: List[Tuple[float, int]] = []
    seeing = 0
    while t < end:
        start = t
        cycle += 1
        new = []
        while i < len(seen) and seen[i][0] <= start:
            new.append(seen[i][1])
            i += 1
        if not new:
            t = start + m.interval_s
            writer.advance(t)
            continue
        seeing += 1
        cycle_of += [(s, cycle) for s in new]
        at = start + m.host.ask_s + m.host.compute_s
        for step in order:
            if step.kind == PLAN:
                at += m.host.plan_s
            elif step.kind == BUILD:
                (group,) = step.groups
                n = m.rows[group]
                at += n * m.host.build_ms_per_row / 1000
            elif step.kind == HAND_ROWS:
                writer.advance(at)
                items: Dict[Any, Tuple[int, int]] = {}
                for group in step.groups:
                    if group == OWN_ROWS:
                        items[(OWN_ROWS, cycle)] = (cycle, m.rows[OWN_ROWS])
                    else:
                        items.update({k: (cycle, n) for k, n in blocks[group]})
                writer.put(Batch(handover.batch_step(step.groups), cycle, items), at)
            elif step.kind == RENDER:
                at += m.host.render_s
        t = max(start + m.interval_s, at)
        writer.advance(t)
    writer.advance(end + 3600)

    def summary(values: List[float]) -> Dict[str, Any]:
        v = sorted(values)
        return {"n": len(v), "p50": round(v[len(v) // 2]), "p90": round(v[int(len(v) * 0.9)]), "max": round(v[-1])}

    late = {
        "own": [own_done[c] + m.api_cache_s - s for s, c in cycle_of],
        "playing": [reached[PLAYING_ROWS][c] + m.api_cache_s - s for s, c in cycle_of],
        "start_only": [reached[START_ONLY_ROWS][c] + m.api_cache_s - s for s, c in cycle_of],
    }
    late["rest"] = [max(a, b) for a, b in zip(late["playing"], late["start_only"])]
    total = sum(m.rows[g] for g in GROUPS)
    return {
        **{k: summary(v) for k, v in late.items()},
        "max_wait_s": round(writer.max_wait_s, 1),
        "drain_s": round(total / m.rows_per_s, 1),
        "commits_per_cycle": round(writer.commits / seeing, 2),
        "cycles": cycle,
    }


def variants() -> Dict[str, Dict[str, Any]]:
    """The figures of the plan's table: the order and queue as built, change 1 (the
    hand-over order), with change 2 (orjson's build time) and with change 3 (in-place
    coalescing), on the slow host at 800 rows a second; and the slow row store, 400 rows a
    second, with each queue rule."""
    times = score_times()
    year = 2026
    out = {}
    for name, encoder, order, in_place, rate in [
        ("as_built", "as_built", as_built(year), False, None),
        ("order", "as_built", handover.order([year]), False, None),
        ("order+orjson", "orjson", handover.order([year]), False, None),
        ("order+orjson+in_place", "orjson", handover.order([year]), True, None),
        ("slow_store/as_built_queue", "orjson", handover.order([year]), False, 400.0),
        ("slow_store/in_place", "orjson", handover.order([year]), True, 400.0),
    ]:
        out[name] = simulate(load("slow", encoder, rate), times, order, in_place)
    return out


if __name__ == "__main__":
    for name, figures in variants().items():
        print(name, json.dumps(figures))
