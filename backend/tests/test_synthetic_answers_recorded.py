"""The server's answers the synthetic test's fixture run is classified against (the
synthetic test document, "The contained part").

`backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64` holds the server's
answer, status, headers and body, to every line of the generator's fixture profile
(`api-worker/scripts/synthetic/fixture-lines.jsonl`), made by the server's own app over the
API fixture's Parquet with the clock fixed as `answers.jsonl`'s. The API Worker's suite
(`api-worker/test/s1/fixture_run.test.ts`) sends the same lines to the Worker and classifies
each answer against the recorded one. Remake the file with
`backend/scripts/record_synthetic_answers.py`.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import record_synthetic_answers as recorder  # noqa: E402


def test_synthetic_answers_jsonl_holds_the_servers_answers_over_the_api_fixture_for_the_fixture_profiles_set_the_clock_fixed_as_answers_jsonls():
    lines = recorder.fixture_lines()
    assert len(lines) > 1000
    with recorder.server() as client:
        got = recorder.record(client, lines)
    assert recorder.OUT.exists(), "run backend/scripts/record_synthetic_answers.py"
    want = recorder.unpack(recorder.OUT.read_bytes())
    if got != want:
        old = {json.loads(x)["id"]: x for x in want.splitlines()}
        new = {json.loads(x)["id"]: x for x in got.splitlines()}
        changed = [i for i in new if old.get(i) != new[i]] + [i for i in old if i not in new]
        pytest.fail(f"{len(changed)} answers differ from {recorder.OUT.name}, first {changed[:5]}; "
                    "run backend/scripts/record_synthetic_answers.py")


def test_the_record_keeps_a_repeated_body_once_and_every_header_in_order():
    class Resp:
        def __init__(self, body):
            self.status_code = 200
            self.content = body.encode()
            self.headers = type("H", (), {"raw": [(b"content-type", b"application/json"), (b"vary", b"Origin")]})()

    class Client:
        def request(self, method, url, headers, follow_redirects):
            assert follow_redirects is False
            return Resp("[]" if "a" in url else "{}")

    lines = [{"id": f"x/{i}", "method": "GET", "path": p, "query": "", "headers": []} for i, p in enumerate(["/a", "/a", "/b"])]
    out = [json.loads(x) for x in recorder.record(Client(), lines).splitlines()]
    assert out[0]["body"] == "[]" and out[1]["same_as"] == "x/0" and out[2]["body"] == "{}"
    assert out[0]["headers"] == [["content-type", "application/json"], ["vary", "Origin"]]


def test_the_app_is_asked_the_path_as_a_client_reaches_it_a_run_of_leading_slashes_made_one():
    asked = []

    class Client:
        def request(self, method, url, headers, follow_redirects):
            asked.append(url)
            return type("R", (), {"status_code": 200, "content": b"{}", "headers": type("H", (), {"raw": []})()})()

    paths = ["//v3/years", "///v3/years", "/v3//years", "/v3/years//", "//"]
    lines = [{"id": f"x/{i}", "method": "GET", "path": p, "query": "limit=2" if i == 0 else "", "headers": []} for i, p in enumerate(paths)]
    recorder.record(Client(), lines)
    assert asked == ["/v3/years?limit=2", "/v3/years", "/v3//years", "/v3/years//", "/"]
