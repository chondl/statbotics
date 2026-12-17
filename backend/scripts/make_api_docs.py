"""Write the API Worker's copies of the server's documentation pages (server-on-Cloudflare
interfaces, section 16.6).

    PROD=False python backend/scripts/make_api_docs.py [--out api-worker/src/docs/copies.ts]

Asks the server's own app (its test client) for ``/openapi.json``, ``/docs``, ``/redoc`` and
``/docs/oauth2-redirect`` and writes each answer's bytes and content type into a TypeScript
module the API Worker serves them from. ``backend/tests/test_api_docs_copy.py`` holds the
module to this script's output.

Written as a skeleton at phase 3's step 0; unit O1 builds it.
"""

import sys
from typing import List


def main(argv: List[str]) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
