"""The row store's fake gives every contract vector's status and answer.

The same vectors (`tests/data/row_store_protocol.json`) run against the real `RowStore`
in the API Worker's suite (`api-worker/test/w1/protocol.test.ts`), so the fake the
pipeline's tests use and the row store agree on the protocol (interfaces, section 5).
"""

import json
import re
from pathlib import Path

import pytest

from src.row_store import schema
from tests.fake_row_store import IGNORED_KEYS, FakeRowStore

VECTORS = json.loads((Path(__file__).parent / "data" / "row_store_protocol.json").read_text())


def _numbered(text: str, base: int) -> str:
    text = text.replace("{schema}", schema.version())
    return re.sub(r"\{n(?:\+(\d+))?\}", lambda m: str(base + int(m.group(1) or 0)), text)


def _expected(value, base):
    if isinstance(value, dict) and set(value) == {"rel"}:
        return base + value["rel"]
    if isinstance(value, dict):
        return {k: _expected(v, base) for k, v in value.items() if k not in IGNORED_KEYS}
    if isinstance(value, list):
        return [_expected(v, base) for v in value]
    if isinstance(value, str):
        return _numbered(value, base)
    return value


def _headers(auth: str):
    if auth == "token":
        return {"Authorization": f"Bearer {VECTORS['token']}"}
    if auth == "wrong":
        return {"Authorization": "Bearer not-the-token"}
    return {}


@pytest.mark.parametrize("case", VECTORS["cases"], ids=[c["name"] for c in VECTORS["cases"]])
def test_the_fake_gives_every_contract_vector_s_status_and_answer(case):
    store = FakeRowStore(VECTORS["token"])
    base = None
    for step in case["steps"]:
        method, path = step["call"].split(" ", 1)
        raw = step["raw_body"] if "raw_body" in step else (json.dumps(step["body"]) if "body" in step else None)
        raw = None if raw is None else raw.replace("{schema}", schema.version())
        status, answer = store.handle(method, _numbered(path, base or 0), _headers(step["auth"]), raw)
        if base is None and isinstance(answer, dict) and "publish" in answer and status == 200:
            base = answer["publish"]
        got = {k: v for k, v in answer.items() if k not in IGNORED_KEYS}
        assert (status, got) == (step["status"], _expected(step["answer"], base or 0)), step["call"]


def test_the_fake_holds_nothing_of_the_token_in_its_answers():
    store = FakeRowStore(VECTORS["token"])
    for auth in ("none", "wrong"):
        status, answer = store.handle("GET", "/_row-store/main/meta", _headers(auth), None)
        assert status == 401
        assert VECTORS["token"] not in json.dumps(answer)
