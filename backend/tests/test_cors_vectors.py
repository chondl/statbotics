"""The server's headers as the API Worker's suite reads them (`tests/data/cors_vectors.json`,
server-on-Cloudflare interfaces 16.3) are `scripts/make_cors_vectors.py`'s output: a change
to the server's middleware or routing that changes a header fails here with the command
that remakes the file, and then `api-worker/test/r1/headers.test.ts` fails until the API
Worker gives the new headers too."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_cors_vectors  # noqa: E402


def test_the_vectors_are_the_script_s_output():
    assert make_cors_vectors.OUT.read_text() == make_cors_vectors.text(), "run backend/scripts/make_cors_vectors.py"


def test_without_an_origin_an_answer_has_no_cors_header():
    # The file, which the test above holds to the server's app.
    for v in json.loads(make_cors_vectors.OUT.read_text()):
        if "origin" not in v["headers"]:
            names = [name for name, _ in v["response_headers"]]
            assert not [n for n in names if n.startswith("access-control-")], v
