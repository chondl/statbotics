"""A row's stored answer (interfaces, section 4).

The public routes return ``model.to_dict()`` with the return annotation
``Dict[str, Any]``, so FastAPI validates and serialises it as that type (pydantic's
JSON mode) and renders it with ``JSONResponse`` (compact separators,
``ensure_ascii=False``, ``allow_nan=False``). ``answer_json`` does the same steps, so
the API Worker can answer a row with these bytes as stored.
``tests/test_row_store_answer.py`` holds it to the server's own app, byte for byte."""

from typing import Any, Dict

from fastapi.responses import JSONResponse
from pydantic import TypeAdapter

from src.db.models.main import Model

_ANSWER = TypeAdapter(Dict[str, Any])


def answer_json(model: Model) -> str:
    """The bytes the server's route answers for this one row, as text."""
    content = _ANSWER.dump_python(_ANSWER.validate_python(model.to_dict()), mode="json")
    return bytes(JSONResponse(content).body).decode("utf-8")
