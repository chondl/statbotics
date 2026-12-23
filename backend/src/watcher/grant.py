"""The write right's client and the purge (the details, "Starting, deploys and
restarts", "The purge"; the interface of units 4 and 6).

The grant answers the container at the intercepted host ``starter.internal``:

- ``POST /lease {"instance": id}``: ``{"holder": n, "until_ms": t}``, or 409 naming the
  holder;
- ``POST /lease/renew {"instance": id, "holder": n}``: ``{"holder": n, "until_ms": t}``,
  or 409 when the right held is not this instance's number ``n`` (or has run out);
- ``POST /purge {"urls": [...]}``: 200 when Cloudflare accepted it, else the failure;
- from the nightly pass, ``POST /changed`` and ``POST /resync`` (``report_nightly``).

The right has no release call: it ends with the container (the grant frees it when the
instance ends) or with its time. The requests and answers are settled in
``tests/data/watcher_grant_contract.json``, which the starter's suite holds to as well.

A watcher writes nothing without a held right. How long a right lasts is a duration, so
it is judged on the wall clock (`clock.wall_now`), never on the calendar clock (which a
clock plan moves to another day). The right this watcher holds ends at the earlier of the
grant's ``until_ms`` and the moment its request was sent plus ``WATCHER_LEASE_S`` (the
grant's own lease, the same setting), so a difference between the two machines' clocks
cannot lengthen it. ``held()`` is true while that end is ahead; ``writable()`` while more
than half the lease is left: every write batch, and each of its fixed-address writes, asks
``writable()`` first, so a holder whose renewals stopped stops starting writes at least
half a lease before the grant may give the right to another watcher. The right is renewed
every ``WATCHER_RENEW_S`` from a thread of its own (`Keeper`), whatever a cycle is doing;
``Settings`` holds the renewal to at most a third of the lease, so two renewals may go
unanswered before writes stop.

A call to the grant that is not answered (no connection, a time-out, a 5xx) proves nothing:
a ``POST /lease`` unanswered gives no right, a renewal unanswered leaves the right to run
out by itself, and both are asked again (the next cycle, the next renewal). Unanswered for
``WATCHER_BLIND_S`` they are the failure ``watcher-blind`` naming ``starter/lease``
(`Watcher._judge`). An unanswered ``POST /purge`` is a purge not accepted (``None``).

The plain process (``WATCHER_GRANT=none``) is one watcher alone: it holds the right itself,
without end and with no holder number, and purges nothing.
"""

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import requests

from src import clock
from src.watcher.config import STARTER_URL, Settings

TIMEOUT_S = 10.0
# The share of the lease that must be left for a write to start (`Grant.writable`).
WRITE_GUARD_SHARE = 0.5


class Unanswered(Exception):
    """The grant did not answer: no connection, a time-out, or a 5xx."""


def wall_ms() -> int:
    """The wall clock in milliseconds: how long a right lasts is a duration."""
    return int(clock.wall_now().timestamp() * 1000)


class GrantRefused(Exception):
    """The grant answered something other than the right or 409."""


@dataclass
class Right:
    holder: int
    until_ms: Optional[int]  # None: without end (the plain process)


class Grant:
    """The grant's client. ``post(path, body) -> (status, json)``: tests give their own, and
    their own wall clock (``now_ms``)."""

    purges = True

    def __init__(
        self,
        instance: str,
        post: Optional[Callable[[str, Dict[str, Any]], Any]] = None,
        lease_s: float = Settings.lease_s,
        now_ms: Callable[[], int] = wall_ms,
    ) -> None:
        self.instance = instance
        self._post = post or _post
        self._lease_ms = int(lease_s * 1000)
        self._now_ms = now_ms
        self._lock = threading.Lock()
        self.right: Optional[Right] = None
        # When the grant last left a call unanswered, with none answered since (wall ms).
        self.unanswered_since_ms: Optional[int] = None
        # Called after every change of the right (given, renewed, refused, given up): the
        # watcher tells the upload process until when it may start a put.
        self.listeners: List[Callable[[], None]] = []

    def _changed(self) -> None:
        for listener in list(self.listeners):
            listener()

    def _call(self, path: str, body: Dict[str, Any]) -> Any:
        """The grant's answer ``(status, json)``; ``Unanswered`` when it gave none."""
        try:
            status, answer = self._post(path, body)
        except (requests.ConnectionError, requests.Timeout) as e:
            self._unanswered(path, type(e).__name__)
            raise Unanswered(path) from e
        if status >= 500:
            self._unanswered(path, f"status {status}")
            raise Unanswered(path)
        with self._lock:
            self.unanswered_since_ms = None
        return status, answer

    def _unanswered(self, path: str, why: str) -> None:
        print(f"WATCHER GRANT: POST {path} unanswered ({why})")
        with self._lock:
            if self.unanswered_since_ms is None:
                self.unanswered_since_ms = self._now_ms()

    def unanswered_ms(self) -> Optional[int]:
        """How long the grant has left its calls unanswered, with none answered since (wall
        ms); None when its last call was answered."""
        with self._lock:
            since = self.unanswered_since_ms
        return None if since is None else self._now_ms() - since

    def _until(self, sent_ms: int, given_ms: int) -> int:
        return min(given_ms, sent_ms + self._lease_ms)

    def take(self) -> bool:
        """Ask for the right; True when given. False when refused (409) or unanswered."""
        sent = self._now_ms()
        try:
            status, body = self._call("/lease", {"instance": self.instance})
        except Unanswered:
            return False
        if status == 409:
            return False
        if status != 200 or not isinstance(body.get("holder"), int) or not isinstance(body.get("until_ms"), int):
            raise GrantRefused(f"POST /lease answered {status}")
        with self._lock:
            self.right = Right(holder=body["holder"], until_ms=self._until(sent, body["until_ms"]))
        self._changed()
        return True

    def renew(self) -> bool:
        """Renew a held right; False when the grant refused (409: the right is lost) or did
        not answer (the right runs out by itself unless a later renewal is answered)."""
        with self._lock:
            right = self.right
        if right is None:
            return False
        sent = self._now_ms()
        try:
            status, body = self._call("/lease/renew", {"instance": self.instance, "holder": right.holder})
        except Unanswered:
            return False
        with self._lock:
            if self.right is not right:
                return False  # given up or taken again meanwhile
            if status == 409:
                self.right = None
            elif status != 200 or not isinstance(body.get("until_ms"), int):
                raise GrantRefused(f"POST /lease/renew answered {status}")
            else:
                right.until_ms = self._until(sent, body["until_ms"])
        self._changed()
        return status != 409

    def release(self) -> None:
        with self._lock:
            self.right = None
        self._changed()

    def _left_ms(self) -> Optional[float]:
        """How long the right held has left (wall ms); None without end; -1 with none."""
        with self._lock:
            r = self.right
        if r is None:
            return -1
        return None if r.until_ms is None else r.until_ms - self._now_ms()

    def held(self) -> bool:
        left = self._left_ms()
        return left is None or left > 0

    def writable(self) -> bool:
        """Whether a write may start: the right is held with more than half the lease left."""
        left = self._left_ms()
        return left is None or left > self._lease_ms * WRITE_GUARD_SHARE

    def writable_until_ms(self) -> float:
        """Until when a write may start (wall ms), as ``writable`` judges it: the right's end
        less half the lease; without end for the plain process; 0 with no right."""
        with self._lock:
            r = self.right
        if r is None:
            return 0.0
        if r.until_ms is None:
            return float("inf")
        return r.until_ms - self._lease_ms * WRITE_GUARD_SHARE

    def holder(self) -> Optional[int]:
        with self._lock:
            return None if self.right is None else self.right.holder

    def purge(self, urls: List[str]) -> Optional[int]:
        """Ask the grant to purge ``urls``; the status it answered (200: accepted), None when
        it did not answer. A refusal is recorded by the grant (``purge-failed``, source
        ``starter``); either way the edge keeps the old copies until their lifetime ends, and
        a score's files count as not purged (judged by ``watcher-behind``'s deadline)."""
        try:
            status, _ = self._call("/purge", {"urls": urls})
        except Unanswered:
            return None
        return status


class Keeper:
    """Renews the right every ``renew_s`` of wall time from a thread of its own, so a cycle
    longer than the lease keeps it. An error the grant's client raises (an answer outside
    the contract) stops the thread and is raised in the cycle's thread (``check``)."""

    def __init__(self, grant: Grant, renew_s: float) -> None:
        self.grant = grant
        self.renew_s = renew_s
        self._stop = threading.Event()
        self._pool: Optional[ThreadPoolExecutor] = None
        self._running: Optional[Future] = None

    def step(self) -> None:
        """One renewal, when a right is held (tests call it in place of the thread)."""
        if self.grant.right is not None:
            self.grant.renew()

    def _loop(self) -> None:
        while not self._stop.wait(self.renew_s):
            self.step()

    def start(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="watcher-keeper")
        self._running = self._pool.submit(self._loop)

    def stop(self) -> None:
        self._stop.set()
        if self._pool is not None:
            self._pool.shutdown(wait=False)

    def check(self) -> None:
        """Raise what stopped the thread, if anything did."""
        if self._running is not None and self._running.done() and not self._stop.is_set():
            self._running.result()


class Alone(Grant):
    """The plain process: the right held by itself, nothing purged."""

    purges = False

    def __init__(self, instance: str = "plain") -> None:
        super().__init__(instance, post=_refuse)
        self.right = Right(holder=0, until_ms=None)

    def take(self) -> bool:
        self.right = Right(holder=0, until_ms=None)
        self._changed()
        return True

    def renew(self) -> bool:
        return self.right is not None

    def holder(self) -> Optional[int]:
        """No number: the plain process's publishes carry no holder (its row store's
        ``ROW_STORE_HOLDER`` is ``none``)."""
        return None

    def purge(self, urls: List[str]) -> Optional[int]:
        raise RuntimeError("the plain process has no starter to purge through")


def report_nightly(differs: List[str], changed: Dict[str, str], post: Optional[Callable[..., Any]] = None) -> None:
    """The nightly pass's result to the grant, which hands each to the watcher at its next
    cycle, starting it if stopped: the paths whose answers changed (``POST /changed
    {"paths": {path: sha256}}``), and, when anything differed (each already recorded as
    ``watcher-differs`` by the pass), a resynchronisation (``POST /resync {}``). Nothing is
    sent for what is empty."""
    send = post or _post
    calls = ([("/changed", {"paths": changed})] if changed else []) + ([("/resync", {})] if differs else [])
    for path, body in calls:
        status, _ = send(path, body)
        if status != 200:
            raise GrantRefused(f"POST {path} answered {status}")


def _refuse(path: str, body: Dict[str, Any]) -> Any:
    raise RuntimeError(f"the plain process has no grant to call ({path})")


def _post(path: str, body: Dict[str, Any]) -> Any:
    response = requests.post(STARTER_URL + path, json=body, timeout=TIMEOUT_S)
    return response.status_code, (response.json() if response.content else {})
