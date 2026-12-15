"""The server process: gunicorn's worker class, with the moment each request
was first seen (the API latency lines design, "Terms": a request's duration
starts when the server's code first sees it).

The API's reads run on the one event-loop thread, so a request that has been
read waits in the loop's queue until the requests before it are answered. The
earliest moment the server's code sees a request is when its bytes are handed
to the HTTP protocol; ``StampedProtocol`` puts that moment in ``RECEIVED``, a
context variable that the request's task inherits (asyncio copies the context
into every task it creates), so the API latency middleware
(``src/failures/api_lines.py``) measures the wait in the loop's queue as part
of the request, and counts the request in flight from then.

Time a request spends unread in the kernel's queues while the loop thread is
held is not visible to the process. What is known is when the loop stopped
being seen and when it ran again: a request first seen in the turns right
after such a stall may have waited any part of it. ``HOOK.seen`` (set by
``api_lines``) gives that stall's length, the upper bound of the request's
unseen wait, which the request carries as ``Read.waited_s``. The first request
on a connection set up right after a stall is timed from the connection's
set-up, as its bytes are read a few loop turns later.

A pipelined request (h11 starts it from the earlier request's task, when that
answer is complete) is stamped when it is started; its bytes may have been
read earlier, so its time from then to its start is outside its duration.
Cloud Run's front end does not pipeline.

The Dockerfile starts gunicorn with ``-k src.serving.Worker``.
"""

import contextvars
import time
from typing import Any, Optional

from uvicorn.protocols.http.h11_impl import H11Protocol
from uvicorn.workers import UvicornWorker


class Read:
    """One request as the protocol first saw it: ``t`` when (``time.monotonic``:
    its bytes read, or its connection set up right after a stall),
    ``waited_s`` the upper bound of its unseen wait before then (0 when it was
    not first seen right after a stall; ``t - waited_s`` is then when the loop
    was last seen running before the stall), ``counted`` whether it is
    counted in flight from then, ``in_flight`` the requests then in flight
    before it, and ``claimed`` once the middleware has taken it as its own (a
    pipelined request's task inherits the earlier one's)."""

    __slots__ = ("t", "waited_s", "counted", "in_flight", "claimed")

    def __init__(self, t: float, waited_s: float) -> None:
        self.t = t
        self.waited_s = waited_s
        self.counted = False
        self.in_flight = 0
        self.claimed = False


# The request this task serves, as the protocol first saw it; None where no
# stamped protocol read it (the test client, a local uvicorn).
RECEIVED: contextvars.ContextVar[Optional[Read]] = contextvars.ContextVar(
    "statbotics_received", default=None
)


class Hook:
    """What the protocol tells the API latency lines, on the event loop: this
    class does nothing; ``api_lines`` installs its own at import."""

    def seen(self, t: float) -> float:
        """The upper bound of the unseen wait of something first seen at ``t``."""
        return 0.0

    def started(self, read: Read) -> None:
        """A request read and started: count it in flight (``read.counted``)."""


HOOK: Hook = Hook()


class StampedProtocol(H11Protocol):
    """uvicorn's h11 protocol (the one gunicorn's uvicorn worker uses here:
    httptools is not installed), with each request's ``Read`` in ``RECEIVED``
    before its task is created."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._opened = time.monotonic()
        self._opened_wait = HOOK.seen(self._opened)
        self._requests = 0
        self._read_at: Optional[float] = None

    def data_received(self, data: bytes) -> None:
        self._read_at = time.monotonic()
        super().data_received(data)

    def handle_events(self) -> None:
        now = self._read_at if self._read_at is not None else time.monotonic()
        self._read_at = None
        if self._requests == 0 and self._opened_wait > 0:
            read = Read(self._opened, self._opened_wait)
        else:
            read = Read(now, HOOK.seen(now))
        RECEIVED.set(read)
        before = self.cycle
        super().handle_events()
        if self.cycle is not before and self.cycle is not None:
            self._requests += 1
            HOOK.started(read)


class Worker(UvicornWorker):
    """gunicorn's uvicorn worker, reading requests with ``StampedProtocol``."""

    CONFIG_KWARGS: Any = {"loop": "auto", "http": StampedProtocol}
