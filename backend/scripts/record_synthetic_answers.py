"""Record the server's answers to the synthetic test's fixture profile, over the API fixture
(docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "The contained
part").

    PROD=False python backend/scripts/record_synthetic_answers.py \
        [--out backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64]

Asks the server's own app, over the API fixture's Parquet, every line of the generator's
fixture profile that is asked of both sides, with the clock fixed as ``answers.jsonl``'s,
and writes one line per request, gzipped and kept as base64 text as ``answers.jsonl`` is.
``backend/tests/test_synthetic_answers_recorded.py`` holds the file to this script's output.

Written as a skeleton at phase 3's step 0; unit S1 builds it.
"""

import sys
from typing import List


def main(argv: List[str]) -> int:
    raise NotImplementedError("not built")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
