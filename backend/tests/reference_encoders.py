"""The row store's three JSON encodings as they were before orjson, kept as the reference
the encoders in `src/row_store/` are held to, byte for byte
(`tests/test_row_store_encoding.py`, the slice's cycles in `tests/watcher_harness.py`,
`make row-encoding-check`).

- ``answer_json``: a public route's answer for one row: ``model.to_dict()`` validated and
  dumped as ``Dict[str, Any]`` in pydantic's JSON mode, rendered by FastAPI's
  ``JSONResponse``.
- ``fastapi_json``: the board rows: FastAPI's ``jsonable_encoder``, then ``json.dumps``
  compact, ``ensure_ascii=False``, ``allow_nan=False``.
- ``dumps``: the row hash's columns: ``json.dumps`` sorted, compact, ``ensure_ascii=False``,
  ``allow_nan=False``.

``reference()`` builds rows with these in place of the production encoders, so a row built
inside it is the row as it was built before.
"""

import json
from contextlib import contextmanager
from typing import Any, Dict, Iterator

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter

_ANSWER = TypeAdapter(Dict[str, Any])


def answer_json(model: Any) -> str:
    content = _ANSWER.dump_python(_ANSWER.validate_python(model.to_dict()), mode="json")
    return bytes(JSONResponse(content).body).decode("utf-8")


def fastapi_json(content: Any) -> str:
    return json.dumps(jsonable_encoder(content), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def dumps(value: Any, sort_keys: bool = False) -> str:
    return json.dumps(value, sort_keys=sort_keys, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


@contextmanager
def reference() -> Iterator[None]:
    """Rows built inside are built with the reference encoders."""
    from unittest import mock

    from src.row_store import boards, rows

    with mock.patch.object(rows, "answer_json", answer_json), mock.patch.object(
        rows, "_dumps", lambda value: dumps(value, sort_keys=True)
    ), mock.patch.object(boards, "fastapi_json", fastapi_json):
        yield


def as_tuples(tables: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Every row as (ord, cols, h, body), by table and key: what two builds compare."""
    return {t: {k: (r.ord, r.cols, r.h, r.body) for k, r in rows.items()} for t, rows in tables.items()}
