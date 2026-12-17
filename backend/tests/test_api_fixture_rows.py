"""The two files the API Worker's suite loads into a row store are their scripts' output
(server-on-Cloudflare interfaces, 9.1, and the plan's coordinator step 1):

- `tests/data/api_fixture/rows.jsonl.gz.base64`, the API fixture's rows as the publish
  step sends them (`scripts/make_fixture_rows.py`), over which
  `api-worker/test/c1/answers.test.ts` asks every recorded request;
- `tests/data/row_store_board_vectors.json`, the page exceptions' rows and the server's
  answers over them (`scripts/make_board_vectors.py`), read by `api-worker/test/w2/`.

So a change to the row builder, the stored answer or the boards' columns that is not
carried into these files fails here, in the backend suite, with the command that remakes
them.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_board_vectors  # noqa: E402
import make_fixture_rows  # noqa: E402


def test_rows_jsonl_is_make_fixture_rows_output():
    stored = (make_fixture_rows.FIXTURE / make_fixture_rows.ROWS_NAME).read_bytes()
    assert make_fixture_rows.unpack(stored) == make_fixture_rows.make_text(), (
        "run backend/scripts/make_fixture_rows.py"
    )


def test_rows_jsonl_opens_with_the_publish_body_at_the_fixture_s_clock():
    first = make_fixture_rows.unpack((make_fixture_rows.FIXTURE / make_fixture_rows.ROWS_NAME).read_bytes())
    begin = json.loads(first.split("\n", 1)[0])
    assert begin["curr_year"] == 2027
    assert begin["upcoming_seasons"] == [2027, 2026]


def test_the_board_vectors_are_make_board_vectors_output():
    want = json.dumps(make_board_vectors.vectors(), ensure_ascii=False, indent=None) + "\n"
    assert make_board_vectors.OUT.read_text() == want, "run backend/scripts/make_board_vectors.py"
