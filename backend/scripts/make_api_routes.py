"""Write the server's routes and their query parameters, against which the API Worker's
route table is held (server-on-Cloudflare interfaces, section 16.3).

    PROD=False python backend/scripts/make_api_routes.py [--out backend/tests/data/api_routes.json]

Reads every public ``/v3`` route and the two page exceptions from the server's app, each
with its path parameters and its query parameters in the order its handler declares them,
and writes them as JSON. ``backend/tests/test_api_routes_file.py`` holds the file to this
script's output; ``api-worker/test/r1/route_table.test.ts`` compares it with ``ROUTES``.

Written as a skeleton at phase 3's step 0; unit R1 builds it.
"""

import sys
from typing import List


def main(argv: List[str]) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
