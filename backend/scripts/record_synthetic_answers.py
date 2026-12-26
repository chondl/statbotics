"""Record the server's answers to the synthetic test's fixture profile, over the API fixture
(docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "The contained
part").

    PROD=False python backend/scripts/record_synthetic_answers.py \
        [--out backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64]

Asks the server's own app, over the API fixture's Parquet, every line of the generator's
fixture profile (``api-worker/scripts/synthetic/fixture-lines.jsonl``, which the API
Worker's suite holds to the generator), with its method and its headers, the clock fixed as
``answers.jsonl``'s (Sat 2026-03-07 18:00 UTC), DuckDB on several threads as the server
runs (every list read is ordered, its ties included, so the answers are the same at every
run), and writes one line per request line:
``{"id", "status", "headers", "body"}``, the headers as the app gave them, in order; a body
equal to an earlier line's is kept once, the later line carrying ``"same_as"`` (the earlier
line's id) in place of ``body``. The lines are gzipped and kept as base64 text in lines of
76 characters, as ``answers.jsonl`` is. ``backend/tests/test_synthetic_answers_recorded.py``
holds the file to this script's output; ``api-worker/test/s1/fixture_run.test.ts`` classifies
the API Worker's answers against it.
"""

import argparse
import base64
import contextlib
import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterator, List

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FIXTURE = BACKEND / "tests" / "data" / "api_fixture"
LINES = REPO / "api-worker" / "scripts" / "synthetic" / "fixture-lines.jsonl"
OUT = FIXTURE / "synthetic_answers.jsonl.gz.base64"
CLOCK = datetime(2026, 3, 7, 18, 0, tzinfo=timezone.utc)


class _CacheNeverHolds(datetime):
    """`datetime` for the routes' two-minute answer cache: each reading is a day after the
    last, so no entry is ever fresh and every answer is read from the tables."""

    _ticks = 0

    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        cls._ticks += 1
        return datetime(2100, 1, 1) + timedelta(days=cls._ticks)


def fixture_lines() -> List[dict]:
    return [json.loads(x) for x in LINES.read_text().splitlines() if x]


@contextlib.contextmanager
def server() -> Iterator[object]:
    """The server's app reading the API fixture at the fixed clock, as a test client; every
    setting it changes is put back on leaving."""
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    import duckdb
    from fastapi.testclient import TestClient

    import main
    from src import clock
    from src.data import trailing
    from src.db_duckdb import main as duck
    from src.utils import alru_cache

    if clock.plan_in_force() is not None:
        raise SystemExit("record_synthetic_answers: CLOCK_PLAN is set; the answers are recorded at CLOCK")
    con = duckdb.connect(config={"threads": 4})
    base = str(FIXTURE)
    patches = [
        (duck, "_sync", lambda: base),
        (duck, "_con", con),
        # The answers read the calendar clock (the API's upcoming cut): held at CLOCK.
        (clock, "_wall_s", CLOCK.timestamp),
        (alru_cache, "datetime", _CacheNeverHolds),
        (trailing, "trailing_window_open", lambda now=None: trailing._window_open_at(now or CLOCK)),
    ]
    saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
    for obj, name, value in patches:
        setattr(obj, name, value)
    try:
        yield TestClient(main.app, raise_server_exceptions=False)
    finally:
        for obj, name, value in saved:
            setattr(obj, name, value)
        con.close()


def as_routed(path: str) -> str:
    """The path as it reaches the app from a client at the API addresses: a run of leading
    slashes is one before the app sees it (`//v3/years` answers as `/v3/years`, while the app
    itself answers it 404); slashes elsewhere stay
    (api-worker/test/r1/public_answers.json, recorded Sun 2026-12-20)."""
    return "/" + path.lstrip("/")


def record(client, lines: List[dict]) -> str:
    """One JSON line per request line, in the lines' order."""
    first_of: Dict[str, str] = {}
    out = []
    for line in lines:
        url = as_routed(line["path"]) + (f"?{line['query']}" if line["query"] else "")
        resp = client.request(line["method"], url, headers=dict(line["headers"]), follow_redirects=False)
        entry: Dict[str, object] = {
            "id": line["id"],
            "status": resp.status_code,
            "headers": [[k.decode("latin-1"), v.decode("latin-1")] for k, v in resp.headers.raw],
        }
        body = resp.content.decode("utf-8")
        if body in first_of:
            entry["same_as"] = first_of[body]
        else:
            first_of[body] = line["id"]
            entry["body"] = body
        out.append(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    return "".join(out)


def pack(text: str) -> bytes:
    return base64.encodebytes(gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0))


def unpack(data: bytes) -> str:
    return gzip.decompress(base64.decodebytes(data)).decode("utf-8")


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    lines = fixture_lines()
    with server() as client:
        text = record(client, lines)
    a.out.write_bytes(pack(text))
    print(f"record_synthetic_answers: {len(lines)} answers written to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
