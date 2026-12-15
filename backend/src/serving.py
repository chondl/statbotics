"""The server process: gunicorn's worker class, with the moment each request
was read (the API latency lines design, "Terms": a request's duration starts
when the server's code first sees it).

The API's reads run on the one event-loop thread, so a request that has been
read waits in the loop's queue until the requests before it are answered. The
earliest moment the server's code sees a request is when its bytes are handed
to the HTTP protocol (``data_received``); ``StampedProtocol`` puts that
moment in ``RECEIVED``, a context variable that the request's task inherits
(asyncio copies the context into every task it creates), so the API latency
middleware (``src/failures/api_lines.py``) measures the wait in the loop's
queue as part of the request. Time a request spends unread in the socket's
queue, while the loop thread is held, stays outside: the loop-stall line
covers it.

The Dockerfile starts gunicorn with ``-k src.serving.Worker``.
"""

import contextvars
import time
from typing import Any, Optional

from uvicorn.protocols.http.h11_impl import H11Protocol
from uvicorn.workers import UvicornWorker

# When the server read the request's bytes, on ``time.monotonic``; None
# where no stamped protocol read it (the test client, a local uvicorn).
RECEIVED: contextvars.ContextVar[Optional[float]] = contextvars.ContextVar(
    "statbotics_received", default=None
)


class StampedProtocol(H11Protocol):
    """uvicorn's h11 protocol (the one gunicorn's uvicorn worker uses here:
    httptools is not installed), with the moment of each read in
    ``RECEIVED`` before the request is parsed and its task created."""

    def data_received(self, data: bytes) -> None:
        RECEIVED.set(time.monotonic())
        super().data_received(data)


class Worker(UvicornWorker):
    """gunicorn's uvicorn worker, reading requests with ``StampedProtocol``."""

    CONFIG_KWARGS: Any = {"loop": "auto", "http": StampedProtocol}
