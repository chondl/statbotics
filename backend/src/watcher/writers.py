"""The ordered, coalescing writers (the details, "Writing", "Coalescing").

Each writer (rows, files) runs its writes on one background thread, in the order the
cycles hand them over, so a cycle never waits for a write. A batch is one step's output
(a publish of rows, a set of files with the index after them). A newer batch takes an
item out of every batch still waiting that holds the same key: a newer value replaces a
pending one, and an item already in flight finishes before the newer one follows it. So
a writer never writes an older value after a newer one, and no cycle waits for
another's writes.

The thread is joined to the watcher's run (``failures.joined``), so what a write
records is recorded in the run. An error no write expected is not caught here: it is
kept by its future and raised in the cycle's thread at the next ``collect``.
"""

import threading
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, Generic, Hashable, List, Optional, Set, TypeVar

from src import failures

K = TypeVar("K", bound=Hashable)


@dataclass
class Batch(Generic[K]):
    """One step's items, by key. ``step``: what it is (``own``, ``season``).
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


class Writer(Generic[K]):
    def __init__(self, name: str, write: Callable[[Batch], Outcome], run: Callable[[], failures.Run]) -> None:
        self.name = name
        self._write = write
        self._run = run
        self._lock = threading.Lock()
        self._pending: Deque[Batch] = deque()
        self._in_flight: Optional[Batch] = None
        self._futures: List[Future] = []
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"watcher-{name}")

    def submit(self, batch: Batch) -> None:
        """Hand a batch over; it waits behind the batches handed over before it."""
        if not batch.items:
            return
        with self._lock:
            for older in self._pending:
                for key in batch.items:
                    older.items.pop(key, None)
            self._pending.append(batch)
            self._futures.append(self._pool.submit(self._next, self._run()))

    def _next(self, run: failures.Run) -> Optional[Outcome]:
        with self._lock:
            batch = self._pending.popleft()
            if not batch.items:
                return None
            self._in_flight = batch
        try:
            with failures.joined(run):
                return self._write(batch)
        finally:
            with self._lock:
                self._in_flight = None

    def drop_pending(self) -> None:
        """Empty every batch still waiting (the write right is gone): each finishes as
        nothing to write. A batch in flight asks the right itself before each write."""
        with self._lock:
            for batch in self._pending:
                batch.items.clear()

    def pending_keys(self) -> Set[Any]:
        """Keys waiting or in flight."""
        with self._lock:
            keys: Set[Any] = set()
            for b in self._pending:
                keys |= set(b.items)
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
        """Wait for every write handed over (the stop, the freeze, tests), then collect."""
        with self._lock:
            futures = list(self._futures)
        wait(futures)
        return self.collect()

    def close(self) -> None:
        self._pool.shutdown(wait=True)
