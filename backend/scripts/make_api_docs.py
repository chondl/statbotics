"""Write the API Worker's copies of the server's documentation pages (server-on-Cloudflare
interfaces, section 16.6).

    PROD=False python backend/scripts/make_api_docs.py [--out api-worker/src/docs/copies.ts]

Asks the server's own app (its test client) for ``/openapi.json``, ``/docs``, ``/redoc`` and
``/docs/oauth2-redirect`` and writes each answer's bytes and content type into a TypeScript
module the API Worker serves them from, with the app's answer to another method (its 405).
``backend/tests/test_api_docs_copy.py`` holds the module to this script's output.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
OUT = REPO / "api-worker" / "src" / "docs" / "copies.ts"

# The four documentation paths of FastAPI's app, in the order the module lists them.
PATHS = ["/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"]

HEADER = """\
// The server's documentation pages, as its app answers them (interfaces 16.6).
// Written by backend/scripts/make_api_docs.py from the server's app; do not edit.
// backend/tests/test_api_docs_copy.py holds this file to the script's output.

export interface Page {
  contentType: string;
  body: string;
}

export interface NotAllowed {
  status: number;
  contentType: string;
  allow: string;
  body: string;
}

export interface Copies {
  pages: Record<string, Page>;
  notAllowed: NotAllowed;
}

"""


def copies() -> Dict[str, Any]:
    """Each page's body and content type from the server's app, and its 405."""
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    from fastapi.testclient import TestClient

    import main

    client = TestClient(main.app)
    pages: Dict[str, Dict[str, str]] = {}
    for path in PATHS:
        answer = client.get(path)
        if answer.status_code != 200:
            raise RuntimeError(f"the app answered {path} with {answer.status_code}")
        pages[path] = {"contentType": answer.headers["content-type"], "body": answer.content.decode("utf-8")}
    refused = client.post(PATHS[0])
    if refused.status_code != 405:
        raise RuntimeError(f"the app answered POST {PATHS[0]} with {refused.status_code}")
    # Starlette builds `allow` from a set, so the server names GET and HEAD in either order
    # from one process to the next; the copy names them sorted, so the output is stable.
    not_allowed = {
        "status": 405,
        "contentType": refused.headers["content-type"],
        "allow": ", ".join(sorted(refused.headers["allow"].split(", "))),
        "body": refused.text,
    }
    return {"pages": pages, "notAllowed": not_allowed}


def render() -> str:
    """The module's text."""
    value = json.dumps(copies(), ensure_ascii=True, indent=2)
    return HEADER + f"export const COPIES: Copies = {value};\n"


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    args.out.write_text(render())
    print(f"make_api_docs: wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
