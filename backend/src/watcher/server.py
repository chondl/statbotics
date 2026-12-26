"""The calls the grant makes to the watcher's container, on port 8080 (the interface of
units 4 and 6): ``GET /ready`` (200 once rebuilt), ``POST /stop``, ``POST /freeze``,
``POST /resync``, ``POST /changed`` (``{"paths": {path: sha256}}``) and ``POST /past`` (a
past-season run's result, ``{"year", "serial", "epoch", "close", "rows"}``).

A call that changes the watcher's state is handed to the cycle's thread (`Calls`) and
done between two cycles, so it never meets a cycle half done; the answer waits for it.
No answer prints the environment.
"""

import json
import queue
import threading
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Tuple

# How long a call waits for the cycle's thread to take it (a cycle of week 1 is under
# 90 s, believed): past it the call answers 503 and the grant asks again.
CALL_WAIT_S = 300.0


class Calls:
    """Work the server's threads hand to the cycle's thread."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Tuple[Callable[[], Any], Future]]" = queue.Queue()

    def put(self, work: Callable[[], Any]) -> Future:
        done: Future = Future()
        self._queue.put((work, done))
        return done

    def run_waiting(self) -> int:
        """Do every call waiting (the cycle's thread, between cycles); how many."""
        n = 0
        while not self._queue.empty():
            work, done = self._queue.get_nowait()
            done.set_result(work())
            n += 1
        return n


PAST_FIELDS = ("close", "epoch", "rows", "serial", "year")


def is_past_result(body: Any) -> bool:
    """Whether ``body`` is a past-season result as the grant's contract writes it
    (``tests/data/watcher_grant_contract.json``, ``past_runs``): exactly its five fields,
    whole numbers for the season, serial and epoch, ``close`` true or false, ``rows`` true or
    ``"whole"``."""
    if not isinstance(body, dict) or sorted(body) != list(PAST_FIELDS):
        return False
    numbers = all(type(body[k]) is int for k in ("year", "serial", "epoch"))
    return numbers and type(body["close"]) is bool and (body["rows"] is True or body["rows"] == "whole")


def answer(watcher: Any, calls: Calls, method: str, path: str, body: bytes, wait_s: float = CALL_WAIT_S) -> Tuple[int, Dict[str, Any]]:
    """One call's status and JSON answer."""
    if method == "GET" and path == "/ready":
        return (200, {"ready": True}) if watcher.ready else (503, {"ready": False})
    if method != "POST":
        return 404, {"detail": f"no {method} {path}"}
    if path == "/stop":
        watcher.stop()
        return 200, {"stopping": True}
    if path == "/resync":
        watcher.resync()
        return 200, {"resync": True}
    if path == "/changed":
        # The grant sends JSON; a body that is not raises in the call's thread.
        parsed = json.loads(body or b"{}")
        paths = parsed.get("paths") if isinstance(parsed, dict) else None
        if not isinstance(paths, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in paths.items()):
            return 400, {"detail": "paths must map each path to its sha256"}
        watcher.changed_paths(paths)
        return 200, {"following": len(paths)}
    if path == "/past":
        # A past-season run's result, which the grant hands over once the nightly pass's
        # check has ended (the watcher-in-production plan, interface 6): taken now,
        # installed at the next cycle holding the right.
        parsed = json.loads(body or b"{}")
        if not is_past_result(parsed):
            return 400, {"detail": "a past-season result is {year, serial, epoch, close, rows: true | \"whole\"}"}
        watcher.past_result(parsed)
        return 200, {"taken": True}
    if path == "/freeze":
        if not watcher.ready:
            return 503, {"ready": False}
        if watcher.installing():
            # A past-season result taken and not yet installed: the pass would compare the
            # copy before it with a watcher that holds the season as last computed (a false
            # watcher-differs between a window close and its install). The grant asks again.
            return 409, {"detail": "a past-season result waits to be installed"}
        written = calls.put(watcher.freeze).result(timeout=wait_s)
        if written is None:
            # Not the holder of the write right, or it was found lost: the grant asks the
            # watcher that holds it.
            return 409, {"detail": "this watcher does not hold the write right"}
        return 200, {"written": written}
    return 404, {"detail": f"no {method} {path}"}


def serve(watcher: Any, calls: Calls, port: int) -> ThreadingHTTPServer:
    """The server, answering on its own threads from now on."""

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            status, payload = answer(watcher, calls, method, self.path, self.rfile.read(length) if length else b"")
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            self._reply("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._reply("POST")

        def log_message(self, format: str, *args: Any) -> None:
            return None

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, name="watcher-calls", daemon=True).start()
    return server
