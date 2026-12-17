"""Write the server's routes and their parameters, against which the API Worker's route
table is held (server-on-Cloudflare interfaces, section 16.3).

    PROD=False python backend/scripts/make_api_routes.py [--out backend/tests/data/api_routes.json]

Reads every route of the server's app (FastAPI's own documentation pages aside, which the
API Worker serves as copies, interfaces 16.6), each with its methods, whether it is in the
API reference, its path parameters and its query parameters in the order its handler
declares them (the order of a 422's list), and writes them as JSON in the app's order.
``backend/tests/test_api_routes_file.py`` holds the file to this script's output;
``api-worker/test/r1/route_table.test.ts`` holds ``ROUTES`` to it: every public ``/v3``
route and the two page exceptions are routes of the API Worker's table with these
parameters, and every other route is one the API Worker answers otherwise (``/``, the
``/v3/`` roots, the passed-through paths, the pipeline's paths).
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

OUT = BACKEND / "tests" / "data" / "api_routes.json"


def routes() -> List[Dict[str, Any]]:
    """Every API route of the server's app, in the app's order."""
    from fastapi.routing import APIRoute

    import main

    out: List[Dict[str, Any]] = []
    for route in main.app.routes:
        if not isinstance(route, APIRoute):
            continue
        out.append(
            {
                "path": route.path,
                "methods": sorted(route.methods),
                "in_schema": route.include_in_schema,
                "path_params": [p.name for p in route.dependant.path_params],
                "query_params": [p.name for p in route.dependant.query_params],
            }
        )
    return out


def text() -> str:
    """The file's text."""
    return json.dumps(routes(), indent=1) + "\n"


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    args.out.write_text(text())
    print(f"make_api_routes: {len(routes())} routes written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
