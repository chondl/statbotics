"""The answers the API Worker is held to (server-on-Cloudflare interfaces, 9.1 and 9.2).

`backend/tests/data/api_fixture/answers.jsonl.gz.base64` (interfaces 9.1's
`answers.jsonl`) holds the server's answer to every line of the real-request set
(`requests_real.txt`) and of the edge-case set (`requests_edge.txt`), made by the server's own app over the API fixture's Parquet with
the clock fixed at Sat 2026-03-07 18:00 UTC. The API Worker's suite
(`api-worker/test/c1/answers.test.ts`) sends the same requests to the Worker and compares
each answer with the recorded one.

One line per distinct request, in the order of the two files (the real set first):
`{"request", "status", "content_type", "body"}`. A body equal to an earlier line's is kept
once: the later line carries `"same_as"`, the earlier line's request, in place of `body`.
The lines are kept gzipped, as base64 text in lines of 76 characters: they are about
22 MB as text, past what the Worker's test runtime takes as one module (the module is sent
to it in one message), about 2.4 MB gzipped, and the Worker's suite reads a data file only
as text.

The record is remade by running this file with `RECORD_ANSWERS=1` (B1 with the
variable set); the test then writes the file instead of comparing it.
"""

import base64
import gzip
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

import duckdb
import pytest
from fastapi.testclient import TestClient

FIXTURE = Path(__file__).resolve().parent / "data" / "api_fixture"
ANSWERS = FIXTURE / "answers.jsonl.gz.base64"
REQUEST_FILES = (FIXTURE / "requests_real.txt", FIXTURE / "requests_edge.txt")
CLOCK = datetime(2026, 3, 7, 18, 0, tzinfo=timezone.utc)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_edge_requests  # noqa: E402


def request_lines() -> List[str]:
    seen, lines = set(), []
    for path in REQUEST_FILES:
        for line in path.read_text().splitlines():
            if line and line not in seen:
                seen.add(line)
                lines.append(line)
    return lines


class _FixedClock(datetime):
    """`datetime` with `now` held at CLOCK, for the modules whose answers read the time."""

    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        if tz is None:
            return CLOCK.astimezone().replace(tzinfo=None)
        return CLOCK.astimezone(tz)


class _CacheNeverHolds(datetime):
    """`datetime` for the routes' two-minute answer cache: each reading is a day after the
    last, so no entry is ever fresh and every answer is read from the tables (an entry
    made by an earlier test, over other tables, is never answered)."""

    _ticks = 0

    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        cls._ticks += 1
        return datetime(2100, 1, 1) + timedelta(days=cls._ticks)


@pytest.fixture
def server(monkeypatch):
    """The server's app reading the API fixture, at the fixed clock."""
    import main
    from src.data import trailing
    from src.db_duckdb import main as duck
    from src.utils import alru_cache

    base = str(FIXTURE)
    monkeypatch.setattr(duck, "_sync", lambda: base)
    # One thread: tied rows of a metric sort come in an order DuckDB leaves undefined,
    # which with several threads changes from run to run. With one they come the same at
    # every run, so the record can be compared byte for byte; the order is still one the
    # server may give (equal under ties, interfaces 9.4).
    con = duckdb.connect(config={"threads": 1})
    monkeypatch.setattr(duck, "_con", con)
    monkeypatch.setattr(duck, "datetime", _FixedClock)
    monkeypatch.setattr(alru_cache, "datetime", _CacheNeverHolds)
    # The trailing window as the code decides it at the clock (the suite's default holds
    # it closed whatever the time).
    monkeypatch.setattr(trailing, "trailing_window_open",
                        lambda now=None: trailing._window_open_at(now or CLOCK))
    yield TestClient(main.app, raise_server_exceptions=False)
    con.close()


def record(client: TestClient) -> str:
    first_of: Dict[str, str] = {}
    out = []
    for line in request_lines():
        resp = client.get(line)
        entry = {"request": line, "status": resp.status_code,
                 "content_type": resp.headers.get("content-type")}
        body = resp.content.decode("utf-8")
        if body in first_of:
            entry["same_as"] = first_of[body]
        else:
            first_of[body] = line
            entry["body"] = body
        out.append(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    return "".join(out)


def test_requests_edge_is_the_scripts_output():
    want = "".join(line + "\n" for line in make_edge_requests.edge_requests())
    assert REQUEST_FILES[1].read_text() == want, "run backend/scripts/make_edge_requests.py"


def test_answers_jsonl_holds_the_servers_answer_over_the_api_fixture_for_every_line_of_both_request_files_with_the_clock_fixed(
    server,
):
    got = record(server)
    if os.environ.get("RECORD_ANSWERS") == "1":
        packed = gzip.compress(got.encode("utf-8"), compresslevel=9, mtime=0)
        ANSWERS.write_bytes(base64.encodebytes(packed))
        return
    want = gzip.decompress(base64.decodebytes(ANSWERS.read_bytes())).decode("utf-8")
    if got != want:
        old = {json.loads(x)["request"]: x for x in want.splitlines()}
        new = {json.loads(x)["request"]: x for x in got.splitlines()}
        changed = [r for r in new if old.get(r) != new[r]] + [r for r in old if r not in new]
        pytest.fail(f"{len(changed)} answers differ from {ANSWERS.name}, first {changed[:5]}; "
                    "remake it with RECORD_ANSWERS=1")
