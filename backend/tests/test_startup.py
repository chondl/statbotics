"""The image's start command checks the settings before gunicorn (F5.2).

It runs the Dockerfile's real ``CMD`` in a shell, with ``python3`` the test's
interpreter and ``gunicorn`` a stand-in on ``PATH`` that only leaves a mark,
so it shows the order of the two steps without starting a server. That a
revision whose container exits before it listens never serves is Cloud Run's
documented behaviour, believed (requirements F5).

The real-server tests below run the same ``CMD`` with the real gunicorn and
the image's worker class (``src.serving.Worker``) on the real app, in
production mode with every setting a stand-in, a fake Sentry on this machine
and every name outside it refused (``tests/data/serving/sitecustomize.py``).
What they show that no faster test can: that gunicorn loads the worker
class, the worker boots the app and serves with the stamped protocol, the
API latency lines leave the process at a clean shutdown, and a client gone
mid-request and Cloud Run's SIGTERM end as gunicorn and uvicorn make them
end; a worker class that cannot be loaded stops the start. Each server costs
a real start of the app (1 to 3 s), so the two start together and each is
shared by the steps it serves.
"""

import gzip
import http.client
import http.server
import json
import os
import re
import resource
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

import pytest

BACKEND = Path(__file__).resolve().parent.parent
SERVICE = (
    "GCS_BUCKET",
    "TBA_AUTH_KEY",
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET",
    "R2_PRIVATE_BUCKET",
    "SENTRY_DSN",
    "BACKEND_URL",
    "RELEASE_COMMIT",
    "ROW_STORE_URL",
    "ROW_STORE_TOKEN",
    "ROW_STORE_SEND_BUDGET_S",
    "ROW_STORE_RECORDS",
)


def _cmd() -> str:
    """The Dockerfile's CMD, its continuation lines joined (shell form)."""
    text = (BACKEND / "Dockerfile").read_text()
    m = re.search(r"^CMD (.*?)(?<!\\)$", text, re.M | re.S)
    assert m, "the Dockerfile's CMD"
    return re.sub(r"\\\n\s*", " ", m.group(1))


def _start(tmp_path, env):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(sys.executable)
    mark = tmp_path / "gunicorn-started"
    gunicorn = bin_dir / "gunicorn"
    gunicorn.write_text(f'#!/bin/sh\necho "$@" > "{mark}"\n')
    gunicorn.chmod(gunicorn.stat().st_mode | stat.S_IXUSR)
    done = subprocess.run(
        ["/bin/sh", "-c", _cmd()],
        cwd=BACKEND,
        env={
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            "PORT": "8080",
            **env,
        },
        capture_output=True,
        text=True,
    )
    return done, mark


def _production():
    env = {n: f"value-of-{n}" for n in SERVICE}
    env["PROD"] = "True"
    env["ROW_STORE_SEND_BUDGET_S"] = "15"
    env["ROW_STORE_RECORDS"] = "google"
    return env


@pytest.mark.parametrize("value", [None, "", "fifteen", "0", "-15", "inf"])
def test_the_start_command_exits_naming_a_missing_or_malformed_send_budget(tmp_path, value):
    """The roll sets ROW_STORE_SEND_BUDGET_S from the routing switch; a server without a
    usable one never starts, and says which setting it lacks."""
    env = _production()
    (tmp_path / "whole").mkdir()
    assert _start(tmp_path / "whole", env)[0].returncode == 0
    if value is None:
        del env["ROW_STORE_SEND_BUDGET_S"]
    else:
        env["ROW_STORE_SEND_BUDGET_S"] = value
    done, mark = _start(tmp_path, env)
    assert done.returncode == 1
    word = "missing" if not value else "malformed"
    assert done.stdout.splitlines() == [f"{word} setting: ROW_STORE_SEND_BUDGET_S"]
    assert not mark.exists()


def test_the_start_command_exits_before_gunicorn_starts(tmp_path):
    env = _production()
    del env["TBA_AUTH_KEY"]
    done, mark = _start(tmp_path, env)
    assert done.returncode == 1
    assert "missing setting: TBA_AUTH_KEY" in done.stdout
    assert not mark.exists()


def test_the_start_command_refuses_without_prod(tmp_path):
    env = _production()
    del env["PROD"]
    done, mark = _start(tmp_path, env)
    assert done.returncode == 1
    assert "missing setting: PROD" in done.stdout
    assert not mark.exists()


def test_a_reprocess_job_starts_with_only_the_job_settings_and_the_release():
    """What a reprocess job does before its work, in production mode: the
    Makefile's driver imports and ``sentry.init`` with exactly the settings
    ``make reprocess-year`` gives it (``--list job`` plus ``RELEASE_COMMIT``,
    which ``sentry.init`` stamps on every event). Only a real process shows
    that no module asks at import for a setting a job does not hold."""
    from src import settings

    env = {n: f"value-of-{n}" for n in settings.REQUIRED_JOB}
    env.update(
        PROD="True",
        RELEASE_COMMIT="0123456789abcdef" * 2 + "01234567",
        # Parses as a DSN; nothing is sent, so nothing reaches it.
        SENTRY_DSN="https://public@127.0.0.1:9/1",
        ROW_STORE_RECORDS="google",
        PATH=os.environ.get("PATH", "/usr/bin:/bin"),
    )
    code = (
        "import src.db.models, src.data.main as dm; "
        "from src.failures import sentry; sentry.init(); print('started')"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "started"


def test_the_start_command_runs_gunicorn_when_every_setting_is_held(tmp_path):
    done, mark = _start(tmp_path, _production())
    assert done.returncode == 0, done.stdout + done.stderr
    assert "main:app" in mark.read_text()
    assert "--bind :8080" in mark.read_text()


# --- the real server ---------------------------------------------------------------

SERVING = BACKEND / "tests" / "data" / "serving"
# A real process's waits are bounded only so that a broken server fails the
# test instead of hanging it; nothing passes or fails by how long it took.
BOUND_S = 120.0
READY = "Application startup complete"


class FakeSentry:
    """Sentry's envelope address on this machine: keeps every log line."""

    def __init__(self) -> None:
        self.items: List[dict] = []
        self.envelopes: List[bytes] = []
        lock = threading.Lock()
        items = self.items
        envelopes = self.envelopes

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if self.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                with lock:
                    envelopes.append(body)
                for line in body.splitlines():
                    if b'"items"' in line:
                        with lock:
                            items.extend(json.loads(line)["items"])
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.dsn = f"http://public@127.0.0.1:{self.server.server_address[1]}/1"

    def lines(self, event: str) -> List[Dict[str, object]]:
        out = []
        for item in list(self.items):
            attrs = {k: v["value"] for k, v in item.get("attributes", {}).items()}
            if attrs.get("event") == event:
                out.append(attrs)
        return out


def _no_core_file() -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Served:
    """The Dockerfile's CMD (``cmd``, as edited by the test) run by a shell,
    as the image runs it: its log in a file, gunicorn the real one."""

    def __init__(self, tmp: Path, name: str, cmd: str, env: Dict[str, str]) -> None:
        bin_dir = tmp / f"{name}-bin"
        bin_dir.mkdir()
        (bin_dir / "python3").symlink_to(sys.executable)
        self.port = _free_port()
        self.log_path = tmp / f"{name}.log"
        self._log = open(self.log_path, "w")
        self.proc = subprocess.Popen(
            ["/bin/sh", "-c", cmd],
            cwd=BACKEND,
            env={
                "PATH": f"{bin_dir}:{Path(sys.executable).parent}:{os.environ['PATH']}",
                "PORT": str(self.port),
                "PYTHONPATH": str(SERVING),
                **env,
            },
            stdout=self._log,
            stderr=subprocess.STDOUT,
            # Its own process group, so ``kill`` ends gunicorn's workers with it.
            start_new_session=True,
            # No core file: gunicorn ends a timed-out worker with SIGABRT, whose
            # default action (uvicorn's worker restores it) writes one into the checkout.
            preexec_fn=_no_core_file,
        )

    def log(self) -> str:
        return self.log_path.read_text()

    def wait_for(self, text: str, count: int = 1) -> None:
        deadline = time.monotonic() + BOUND_S
        while self.log().count(text) < count:
            assert self.proc.poll() is None, f"the server exited waiting for {text!r}:\n{self.log()}"
            assert time.monotonic() < deadline, f"no {text!r} in the log:\n{self.log()}"
            time.sleep(0.05)

    def get(self, path: str) -> "tuple[int, bytes]":
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=BOUND_S)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def stop(self) -> Optional[int]:
        """SIGTERM, as Cloud Run sends it; the exit code."""
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
        try:
            return self.proc.wait(BOUND_S)
        finally:
            self._log.close()

    def kill(self) -> None:
        """The master and every worker it started, whatever state they are in."""
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # the group has already exited
        self.proc.wait(BOUND_S)
        self._log.close()


def _edited(old: str, new: str, cmd: Optional[str] = None) -> str:
    cmd = _cmd() if cmd is None else cmd
    assert old in cmd, f"{old!r} is no longer in the Dockerfile's CMD: {cmd}"
    return cmd.replace(old, new)


def _refused(log: str) -> List[str]:
    return sorted(set(re.findall(r"^network refused: (\S+)$", log, re.M)))


@pytest.fixture(scope="module")
def servers(tmp_path_factory):
    """Two servers, started at once (each start imports the app): ``real``,
    the CMD unchanged on ``main:app``; ``probe``, the same CMD on
    ``probe_app:app`` (the real app and two test routes).

    gunicorn's worker timeout is not tested here: its clock runs from the
    worker's start, through the app's import, so any timeout short enough
    for the suite kills a worker still importing on a loaded machine. The
    timeout's behaviour under this worker class was compared with the stock
    worker's by hand (the second feedback release's build record)."""
    tmp = tmp_path_factory.mktemp("served")
    sentry_ = FakeSentry()
    env = {
        **_production(),
        "SENTRY_DSN": sentry_.dsn,
        "RELEASE_COMMIT": "0123456789abcdef" * 2 + "01234567",
        # Every request a slow-request line, so each can be read at the fake Sentry.
        "API_SLOW_S": "0",
    }
    started = {
        "real": Served(tmp, "real", _cmd(), env),
        "probe": Served(tmp, "probe", _edited("main:app", "probe_app:app"), env),
    }
    yield started, sentry_
    for s in started.values():
        s.kill()
    sentry_.server.shutdown()


def test_the_real_start_command_boots_the_app_with_the_worker_class_and_stops_on_sigterm(servers):
    started, sentry_ = servers
    real = started["real"]
    assert "-k src.serving.Worker" in _cmd()
    real.wait_for(READY)
    status, body = real.get("/")
    assert (status, json.loads(body)) == (200, {"Hello": "World"})
    assert real.get("/v3/no-such-route")[0] == 404

    assert real.stop() == 0, real.log()
    log = real.log()
    assert "Application shutdown complete" in log and "Shutting down: Master" in log, log
    assert "Traceback" not in log, log
    # Production mode reaches for the metadata server (the lines' instance) and nothing else.
    assert _refused(log) == ["metadata.google.internal"], log
    # The lines left the process at the clean shutdown: each request's, timed
    # from when the stamped protocol read it, and the open interval's summaries.
    slow = [a for a in sentry_.lines("slow") if a["path"] in ("/", "/v3/no-such-route")]
    assert {(a["path"], a["status"], a["timed_from"]) for a in slow} == {
        ("/", 200, "read"), ("/v3/no-such-route", 404, "read"),
    }, (sentry_.envelopes, log)
    assert {a["instance"] for a in slow} == {"unread"}
    families = {a["family"] for a in sentry_.lines("summary")}
    assert {"docs", "other"} <= families, families


def test_a_client_gone_mid_request_changes_nothing_and_sigterm_lets_a_request_finish(servers):
    started, _ = servers
    probe = started["probe"]
    probe.wait_for(READY)
    # Gone after sending a whole request, gone halfway through one, gone at once.
    for sent in (b"GET /probe/pause?seconds=0.2 HTTP/1.1\r\nHost: t\r\n\r\n", b"GET / HT", b""):
        with socket.create_connection(("127.0.0.1", probe.port), timeout=BOUND_S) as s:
            s.sendall(sent)
    assert probe.get("/")[0] == 200

    # A request in flight when SIGTERM arrives gets its answer before the worker exits.
    answer: Dict[str, object] = {}

    def slow_request() -> None:
        answer["got"] = probe.get("/probe/pause?seconds=1")

    t = threading.Thread(target=slow_request)
    t.start()
    probe.wait_for("probe: pausing 1.0 s")  # the route is running
    assert probe.stop() == 0, probe.log()
    t.join(BOUND_S)
    status, body = answer["got"]
    assert (status, json.loads(body)) == (200, {"paused": 1.0})
    log = probe.log()
    assert "Traceback" not in log and "Exception in ASGI application" not in log, log
    assert "Application shutdown complete" in log, log


@pytest.mark.parametrize("worker", ["src.serving_absent.Worker", "broken_worker.Worker", "src.serving.Absent"])
def test_a_worker_class_that_cannot_be_loaded_stops_the_start_loudly(tmp_path, worker):
    served = Served(tmp_path, "broken", _edited("-k src.serving.Worker", f"-k {worker}"), _production())
    # A silent hang fails here, at the bound, instead of exiting.
    code = served.proc.wait(BOUND_S)
    served.kill()
    log = served.log()
    assert code != 0, log
    assert worker in log or "ImportError" in log, log
    assert READY not in log, log
