"""The public API writes a number as Python's json does (``1e-05``), whatever encoder
FastAPI has as its default. The recorded answers hold few numbers small enough to tell."""

from typing import Any, Dict

from fastapi import FastAPI
from fastapi.testclient import TestClient

import main


def test_a_small_and_a_large_number_are_written_as_python_s_json_writes_them():
    app = FastAPI(default_response_class=main.app.router.default_response_class)

    @app.get("/numbers")
    def numbers() -> Dict[str, Any]:
        return {"small": 1e-05, "large": 1e16}

    assert TestClient(app).get("/numbers").content == b'{"small":1e-05,"large":1e+16}'
