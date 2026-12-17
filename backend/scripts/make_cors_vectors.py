"""Write the server's headers for the requests whose headers the API Worker must give as the
server's app gives them (server-on-Cloudflare interfaces, section 16.3): CORS (no
``Origin``, an ``Origin``, an ``Origin`` with a cookie, preflights), a slash redirect, a
method refused, a path that is no route and a request that raises.

    PROD=False python backend/scripts/make_cors_vectors.py [--out backend/tests/data/cors_vectors.json]

Asks the server's own app through its test client, so the answers carry exactly the
headers of its middleware (``CORSMiddleware(allow_origins=["*"], allow_credentials=True,
allow_methods=["*"], allow_headers=["*"])``) and of Starlette's routing. Only requests that
read no data are asked; the request that raises is a public route whose reader is made to
raise in this process alone (``server_error``), as a request the server cannot answer.
``backend/tests/test_cors_vectors.py`` holds the file to this script's output;
``api-worker/test/r1/headers.test.ts`` asks the API Worker every vector.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
os.environ.setdefault("PROD", "False")

OUT = BACKEND / "tests" / "data" / "cors_vectors.json"
ORIGIN = "https://example.org"
PREFLIGHT = {"origin": ORIGIN, "access-control-request-method": "GET"}

# Each request: its method, path, headers, and whether the route is made to raise.
REQUESTS: List[Dict[str, Any]] = [
    {"method": "GET", "path": "/", "headers": {}},
    {"method": "GET", "path": "/", "headers": {"origin": ORIGIN}},
    {"method": "GET", "path": "/", "headers": {"origin": ORIGIN, "cookie": "a=1"}},
    {"method": "GET", "path": "/v3/", "headers": {"origin": "null"}},
    {"method": "GET", "path": "/nothing", "headers": {}},
    {"method": "GET", "path": "/nothing", "headers": {"origin": ORIGIN}},
    {"method": "POST", "path": "/", "headers": {"origin": ORIGIN}},
    {"method": "HEAD", "path": "/v3/", "headers": {}},
    {"method": "HEAD", "path": "/v3/", "headers": {"origin": ORIGIN}},
    {"method": "OPTIONS", "path": "/v3/years", "headers": {"origin": ORIGIN}},
    {"method": "GET", "path": "/v3/years/?limit=1", "headers": {}},
    {"method": "GET", "path": "/v3/years/?limit=1", "headers": {"origin": ORIGIN}},
    {"method": "OPTIONS", "path": "/v3/years", "headers": PREFLIGHT},
    {"method": "OPTIONS", "path": "/v3/years", "headers": {**PREFLIGHT, "access-control-request-headers": "x-custom, content-type"}},
    {"method": "OPTIONS", "path": "/nothing", "headers": PREFLIGHT},
    {"method": "OPTIONS", "path": "/v3/years", "headers": {**PREFLIGHT, "access-control-request-method": "PROPFIND"}},
    {"method": "OPTIONS", "path": "/v3/years", "headers": {**PREFLIGHT, "access-control-request-method": "get"}},
    {"method": "GET", "path": "/v3/team/254", "headers": {}, "server_error": True},
    {"method": "GET", "path": "/v3/team/254", "headers": {"origin": ORIGIN}, "server_error": True},
]


async def _raises(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("a request the server cannot answer")


def vectors() -> List[Dict[str, Any]]:
    """Each request with the server's status, headers (names lowercase, in order) and body."""
    from fastapi.testclient import TestClient

    import main
    import src.api.team as team

    client = TestClient(main.app, raise_server_exceptions=False, base_url="http://testserver")
    out: List[Dict[str, Any]] = []
    reader = team.get_team_cached
    for asked in REQUESTS:
        team.get_team_cached = _raises if asked.get("server_error") else reader
        try:
            r = client.request(asked["method"], asked["path"], headers=asked["headers"], follow_redirects=False)
        finally:
            team.get_team_cached = reader
        out.append(
            {
                **asked,
                "status": r.status_code,
                "response_headers": [[k.lower(), v] for k, v in r.headers.multi_items()],
                "body": r.text,
            }
        )
    return out


def text() -> str:
    """The file's text."""
    return json.dumps(vectors(), indent=1) + "\n"


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    args.out.write_text(text())
    print(f"make_cors_vectors: {len(REQUESTS)} vectors written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
