"""The ordered, coalescing writers (the details, "Writing", "Coalescing").

Each writer (rows, files) runs its writes on one background thread, so a cycle does not
wait for a write, with one exception: before the records are read again (a right newly
given, a resync, a past season's rows) the watcher waits, bounded, for every write handed
over (`Watcher._quiet_records`, `drain_within`). A batch is one step's output (a publish of rows, a set of files with
the index after them). An item already in flight finishes before a newer value of it
follows; a newer value of an item still waiting takes its place by the writer's rule
(`Queue`). So a writer never writes an older value after a newer one, and no cycle waits
for another's writes.

**The score's own changes first.** Batches are written in the order the cycles hand them
over, except that a batch of a score's own changes (``own``) goes ahead of every waiting
batch of changes made only through season-wide figures (``season``), behind the own
batches already waiting. A write in flight may stop early to let a waiting own batch go
first (the rows writer, at a batch boundary of a season-wide publish: `own_waiting`); what
it did not write comes back as ``Outcome.rest`` and waits again at the head of the
season-wide batches, less any key a waiting batch holds a newer value of.

The thread is joined to the watcher's run (``failures.joined``), so what a write
records is recorded in the run. An error no write expected is not caught here: it is
kept by its future and raised in the cycle's thread at the next ``collect``.
"""

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Generic, Hashable, List, Optional, Set, Tuple, TypeVar

from src import failures

K = TypeVar("K", bound=Hashable)

# A batch's step: a score's own changes, or changes made only through season-wide figures.
OWN = "own"
SEASON = "season"


@dataclass
class Batch(Generic[K]):
    """One step's items, by key. ``step``: what it is (``OWN``, ``SEASON``).
    ``cycle``: the cycle that made it. ``appeared_ms``: per key, when the change it
    carries first appeared at TBA, for ``watcher-behind`` and ``written.jsonl``."""

    step: str
    cycle: int
    items: Dict[K, Any]
    appeared_ms: Dict[K, int] = field(default_factory=dict)


@dataclass
class Outcome(Generic[K]):
    """What a write did: the keys written, those that were not (recorded already by the
    write), and the moment the batch's writes were done (committed, or purged)."""

    batch: Batch
    written: Set[Any]
    failed: Set[Any]
    done_ms: int
    # What else the write measured (files: "purged", "class_a", "urls").
    extra: Dict[str, Any] = field(default_factory=dict)
    # The items a write stopped before to let an own batch go first, neither written nor
    # failed: they wait again (`Writer`).
    rest: Dict[Any, Any] = field(default_factory=dict)


class Queue:
    """The batches waiting to be written, in the order they are written, and the rule a
    newer value follows (one definition, used by `Writer` and the week-1 simulation,
    `watcher_measure.week1_sim`). Not locked: its holder locks it.

    A newer value of a key that waits in a batch written before the place the newer batch
    takes:

    - ``in_place`` (the rows writer): replaces the waiting value at its place, keeping the
      earlier of the two appearances, so a row waiting is written within one drain of what
      waited with it however often newer values come;
    - otherwise (the files writer): is taken out of the waiting batch and written with the
      newer batch, so a batch's index still follows its files.

    A key waiting in a batch behind that place (a season-wide batch, when the newer batch is
    an own batch) always moves to the newer batch: an own change is never left behind
    season-wide ones."""

    def __init__(self, in_place: bool = False) -> None:
        self.in_place = in_place
        self.batches: List[Batch] = []

    def season_start(self) -> int:
        """Where the waiting season-wide batches begin (after every waiting own batch)."""
        for i, waiting in enumerate(self.batches):
            if waiting.step != OWN:
                return i
        return len(self.batches)

    def put(self, batch: Batch) -> bool:
        """Hand a batch over; whether it waits as a batch of its own (False: every item
        took the place of a waiting value, or it had none)."""
        at = self.season_start() if batch.step == OWN else len(self.batches)
        for i, older in enumerate(self.batches):
            for key in [k for k in batch.items if k in older.items]:
                if self.in_place and i < at:
                    older.items[key] = batch.items.pop(key)
                    appeared = [t for t in (older.appeared_ms.get(key), batch.appeared_ms.pop(key, None)) if t is not None]
                    if appeared:
                        older.appeared_ms[key] = min(appeared)
                else:
                    older.items.pop(key)
                    older.appeared_ms.pop(key, None)
        batch.appeared_ms = {k: t for k, t in batch.appeared_ms.items() if k in batch.items}
        if not batch.items:
            return False
        self.batches.insert(at, batch)
        return True

    def take(self) -> Optional[Batch]:
        """The next batch to write; None when the next one waiting has nothing left."""
        batch = self.batches.pop(0)
        return batch if batch.items else None

    def wait_again(self, batch: Batch, rest: Dict[Any, Any]) -> bool:
        """What a write left to let an own batch go first waits again at the head of the
        season-wide batches, less any key a waiting batch holds (that batch's value is
        newer); whether anything waits again."""
        for waiting in self.batches:
            for key in waiting.items:
                rest.pop(key, None)
        if not rest:
            return False
        again = Batch(batch.step, batch.cycle, dict(rest), {k: t for k, t in batch.appeared_ms.items() if k in rest})
        self.batches.insert(self.season_start(), again)
        return True

    def own_waiting(self) -> bool:
        return any(b.step == OWN and b.items for b in self.batches)

    def drop(self) -> None:
        for batch in self.batches:
            batch.items.clear()

    def keys(self) -> Set[Any]:
        out: Set[Any] = set()
        for b in self.batches:
            out |= set(b.items)
        return out


class Writer(Generic[K]):
    def __init__(
        self, name: str, write: Callable[[Batch], Outcome], run: Callable[[], failures.Run], in_place: bool = False
    ) -> None:
        """``in_place``: a newer value takes a waiting one's place (`Queue`; the rows
        writer)."""
        self.name = name
        self._write = write
        self._run = run
        self._lock = threading.Lock()
        self._queue = Queue(in_place)
        self._in_flight: Optional[Batch] = None
        self._futures: List[Future] = []
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"watcher-{name}")

    def submit(self, batch: Batch) -> None:
        """Hand a batch over; it waits behind the batches handed over before it, an own
        batch only behind the own batches."""
        if not batch.items:
            return
        with self._lock:
            if self._queue.put(batch):
                self._futures.append(self._pool.submit(self._next, self._run()))

    def own_waiting(self) -> bool:
        """Whether an own batch with items waits (a season-wide write may stop for it)."""
        with self._lock:
            return self._queue.own_waiting()

    def _next(self, run: failures.Run) -> Optional[Outcome]:
        with self._lock:
            batch = self._queue.take()
            if batch is None:
                return None
            self._in_flight = batch
        try:
            with failures.joined(run):
                outcome = self._write(batch)
            if outcome.rest:
                with self._lock:
                    if self._queue.wait_again(batch, dict(outcome.rest)):
                        self._futures.append(self._pool.submit(self._next, run))
            return outcome
        finally:
            with self._lock:
                self._in_flight = None

    def drop_pending(self) -> None:
        """Empty every batch still waiting (the write right is gone): each finishes as
        nothing to write. A batch in flight asks the right itself before each write."""
        with self._lock:
            self._queue.drop()

    def pending_keys(self) -> Set[Any]:
        """Keys waiting or in flight."""
        with self._lock:
            keys = self._queue.keys()
            if self._in_flight is not None:
                keys |= set(self._in_flight.items)
            return keys

    def collect(self) -> List[Outcome]:
        """The outcomes of the writes finished since the last call, in order; an error a
        write raised is raised here."""
        with self._lock:
            done = [f for f in self._futures if f.done()]
            self._futures = [f for f in self._futures if not f.done()]
        return [o for o in (f.result() for f in done) if o is not None]

    def drain(self) -> List[Outcome]:
        """Wait for every write handed over (the stop, the freeze, tests), and for what a
        write left to wait again, then collect."""
        outcomes, _ = self.drain_within(None)
        return outcomes

    def drain_within(self, timeout_s: Optional[float]) -> Tuple[List[Outcome], bool]:
        """`drain` bounded by ``timeout_s`` (None: no bound): the outcomes collected, and
        whether every write handed over had finished within it."""
        until = None if timeout_s is None else time.monotonic() + timeout_s
        while True:
            with self._lock:
                futures = [f for f in self._futures if not f.done()]
            if not futures:
                return self.collect(), True
            left = None if until is None else until - time.monotonic()
            if left is not None and left <= 0:
                return self.collect(), False
            wait(futures, timeout=left)

    def close(self) -> None:
        self._pool.shutdown(wait=True)
