"""The upload process (the details, "Writing", "Prepared files"; the plan's "Before the
real rehearsal", item 2).

The files writer hands the puts of each batch (its versioned files, then its fixed-name
files) to a process of its own, which makes ``WATCHER_UPLOAD_WORKERS`` puts at a time
through ``site_store.mirror_put``. An upload waits on R2's put time, not on the processor,
so many go at once; in the watcher's own process the put threads' request signing and TLS
took the processor from the next computation (measured on 1 vCPU: 14.5 s became 33.8 s),
and in a process of their own they run on the container's second vCPU.

**What the process writes, and in what order.** It holds its own R2 client, made by
``site_store`` as every client is (``R2Mirror``, through the settings guard at the import
of ``src.constants`` and the R2 guard), from the settings it inherits. It makes only the
puts it is handed, one batch at a time, and the files writer waits for each batch's
answer before the next step: the write order stays the writer's (versioned files, then
the index over its last ETag, the private manifest, the fixed-name files, the purge; all
but the puts in the writer's own thread), and nothing queues inside the process. What
waits, waits in the writer's coalescing queue, where the newest state of a file wins.

**The right.** Before each put the process compares the wall clock with the moment until
which a write may start (``allow_until``): the end of the right held less half the lease,
as ``Grant.writable`` judges it. The watcher tells the process that moment at every change
of the right (given, renewed, refused, given up) and before every batch, and 0 at once
when a write meets another writer's version. A put in flight finishes; no put starts after
the moment the process was last told of, which is at least half a lease before the grant
may give the right to another watcher. A put not started for want of the right is
``refused``: not written, no failure, and handed over again by the next holder's cycles.

**R2's one write a second to a key.** Each put goes through ``R2Mirror.put``, which tries
a refused one again after ``SAME_KEY_WAIT_S`` (as built); a batch names each key once.

**Its end.** A process that ends while the watcher runs (killed, out of memory, an error
no put expected, whose traceback it prints to the watcher's log) is ``UploadsDied`` in the
files writer's thread, which the cycle raises at its next collect: the watcher's run fails
(``run-failed``, a Sentry error) and its process exits, so the grant starts a new watcher,
which reads the records again and writes every difference (the details, "A host
restart"). Uploads never stop silently.

**Figures**: each batch's puts written and its slowest put, which the files writer adds up
for the cycle line.

    python -m src.watcher.uploads --fd N --workers W [--folder PATH]

is the process itself, started by `Uploads.start`. ``--folder`` is for local runs and
tests, whose site bucket is in memory (``site_store.FAKE``): the process keeps it as files
in that folder, where the starting process reads them (`FolderMirror`).
"""

import argparse
import queue
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

from src.google import site_store
from src.watcher.grant import wall_ms

# A put: ``site_store.mirror_put``'s (key, data, cache_control).
Job = Tuple[str, bytes, str]

BACKEND = Path(__file__).resolve().parents[2]
NO_END = float("inf")
# How long a put took (tests set their own).
_monotonic = time.monotonic


class UploadsDied(Exception):
    """The upload process ended while the watcher ran."""


class _Moment:
    """The moment until which a put may start (wall ms)."""

    def __init__(self) -> None:
        self.value = 0.0


def _put(job: Job, until: _Moment) -> Optional[float]:
    """One put, timed; None when the right did not allow it to start."""
    if wall_ms() >= until.value:
        return None
    began = _monotonic()
    site_store.mirror_put(*job)
    return _monotonic() - began


def run_batch(jobs: List[Job], until: _Moment, pool: ThreadPoolExecutor) -> Dict[str, Any]:
    """Every put of the batch, ``pool``'s workers at a time: the keys written, the keys whose
    put failed after the mirror's own tries (with the error), the keys not started for want of
    the right, and the slowest put. An error a put did not expect is raised."""
    futures = [(job[0], pool.submit(_put, job, until)) for job in jobs]
    written: List[str] = []
    failed: Dict[str, str] = {}
    refused: List[str] = []
    slowest = 0.0
    for key, future in futures:
        error = future.exception()
        if error is None:
            took = future.result()
            if took is None:
                refused.append(key)
            else:
                written.append(key)
                slowest = max(slowest, took)
        elif isinstance(error, site_store.MirrorWriteError):
            failed[key] = str(error)
        else:
            raise error
    return {"written": written, "failed": failed, "refused": refused, "slowest_s": round(slowest, 3)}


class Uploads:
    """The files writer's puts. ``separate``: in the process of its own (the watcher); else
    in the calling thread, by the same `run_batch` (the tests of the cycle's rules, which run
    many writers and read the fake bucket in memory)."""

    def __init__(self, workers: int, separate: bool, folder: Optional[str] = None) -> None:
        self.workers = workers
        self.separate = separate
        self.folder = folder
        self._until = _Moment()
        self._proc: Optional[subprocess.Popen] = None
        self._conn: Optional[Connection] = None
        self._send_lock = threading.Lock()
        self._batch_lock = threading.Lock()

    def start(self) -> None:
        """Start the process (with the watcher)."""
        if not self.separate:
            return
        mine, theirs = socket.socketpair()
        args = [sys.executable, "-m", "src.watcher.uploads", "--fd", str(theirs.fileno()), "--workers", str(self.workers)]
        if self.folder is not None:
            args += ["--folder", self.folder]
        self._proc = subprocess.Popen(args, cwd=BACKEND, pass_fds=[theirs.fileno()])
        theirs.close()
        self._conn = Connection(mine.detach())
        self._send(("allow", self._until.value))

    def _send(self, message: Any) -> None:
        if self._conn is None:
            raise RuntimeError("the upload process was not started")
        with self._send_lock:
            try:
                self._conn.send(message)
            except (BrokenPipeError, ConnectionResetError) as e:
                raise UploadsDied(self._ended()) from e

    def _ended(self) -> str:
        code = None if self._proc is None else self._proc.wait()
        return f"the upload process ended (exit code {code}); its output is in the watcher's log"

    def allow_until(self, ms: float) -> None:
        """The moment until which a put may start (wall ms; ``NO_END`` for the plain process,
        0 with no right), told to the process at once."""
        self._until.value = ms
        if self.separate and self._conn is not None:
            self._send(("allow", ms))

    def put(self, jobs: List[Job]) -> Dict[str, Any]:
        """The batch's puts (`run_batch`'s answer), when the process has made them all."""
        if not jobs:
            return {"written": [], "failed": {}, "refused": [], "slowest_s": 0.0}
        with self._batch_lock:
            if not self.separate:
                with ThreadPoolExecutor(max_workers=self.workers) as pool:
                    return run_batch(jobs, self._until, pool)
            self._send(("batch", jobs))
            assert self._conn is not None
            try:
                kind, answer = self._conn.recv()
            except (EOFError, ConnectionResetError) as e:
                raise UploadsDied(self._ended()) from e
            return answer

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def pid(self) -> Optional[int]:
        """The upload process's id while it runs; None when the puts run in the caller's
        thread (``separate`` off), so it has no memory of its own to report."""
        if not self.separate:
            return None
        if self._proc is None:
            raise RuntimeError("the upload process was not started")
        return self._proc.pid

    def close(self) -> None:
        """Stop the process (with the watcher, after its writes are drained)."""
        if self._proc is None or self._conn is None:
            return
        if self._proc.poll() is None:
            self._send(("stop", None))
            self._proc.wait()
        self._conn.close()
        self._conn = None


# --- the process ------------------------------------------------------------------------


class FolderMirror(site_store.FakeMirror):
    """The fake site bucket kept as files in a folder (a local run's or a test's upload
    process), so the process that started it reads what it wrote."""

    def __init__(self, folder: str) -> None:
        super().__init__()
        self.folder = Path(folder)

    def put(self, key: str, data: bytes, cache_control: str, *args: Any, **kwargs: Any) -> str:
        for hook in list(self.before_put):
            hook(key)
        (self.folder / quote(key, safe="")).write_bytes(data)
        return ""

    def get(self, key: str) -> Optional[bytes]:
        path = self.folder / quote(key, safe="")
        return path.read_bytes() if path.exists() else None

    def keys(self) -> List[str]:
        return sorted(unquote(p.name) for p in self.folder.iterdir() if p.is_file())


def _serve(conn: Connection, workers: int) -> None:
    until = _Moment()
    batches: "queue.Queue[Optional[List[Job]]]" = queue.Queue()

    def read() -> None:
        # The right is told while a batch runs, so the messages are read on their own thread.
        # It ends at "stop", or with EOFError when the watcher's process is gone; either way
        # nothing more is written and the process exits.
        try:
            while True:
                kind, body = conn.recv()
                if kind == "allow":
                    until.value = body
                elif kind == "batch":
                    batches.put(body)
                else:
                    return
        finally:
            batches.put(None)

    threading.Thread(target=read, name="uploads-read", daemon=True).start()
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="uploads") as pool:
        while True:
            jobs = batches.get()
            if jobs is None:
                return
            conn.send(("done", run_batch(jobs, until, pool)))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.watcher.uploads")
    parser.add_argument("--fd", type=int, required=True)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--folder", default=None)
    args = parser.parse_args(argv)
    mode = site_store.mirror_mode()
    if mode == "fake" and args.folder is None:
        sys.exit("the upload process of a local run keeps its bucket in a folder: --folder")
    if mode == "r2" and args.folder is not None:
        sys.exit("the upload process writes to R2 with the R2 settings: --folder is for local runs")
    if args.folder is not None:
        site_store.FAKE = FolderMirror(args.folder)
    # One connection per put at a time, set before the client is made.
    site_store.POOL_CONNECTIONS = args.workers
    _serve(Connection(args.fd), args.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
