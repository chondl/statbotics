"""The API Worker's copies of the server's documentation pages are
`scripts/make_api_docs.py`'s output from the server's app (server-on-Cloudflare
interfaces, 16.6): `/openapi.json`, `/docs`, `/redoc` and `/docs/oauth2-redirect`, each its
bytes and content type, and the app's answer to another method.

So a change to a route, a parameter, the API's description or FastAPI itself that is not
carried into `api-worker/src/docs/copies.ts` fails here, with the command that remakes it.
"""

import json
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

import main

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_api_docs  # noqa: E402


def _copies_in_module(text: str) -> dict:
    """The JSON value the module exports as COPIES."""
    found = re.search(r"export const COPIES: Copies = (\{.*\});\n", text, re.S)
    assert found, "copies.ts holds no COPIES"
    return json.loads(found.group(1))


def test_the_copies_are_make_api_docs_output():
    assert make_api_docs.OUT.read_text() == make_api_docs.render(), (
        "run PROD=False python backend/scripts/make_api_docs.py"
    )


def test_each_copy_is_the_app_s_bytes_and_content_type():
    client = TestClient(main.app)
    copies = _copies_in_module(make_api_docs.OUT.read_text())
    assert sorted(copies["pages"]) == sorted(make_api_docs.PATHS)
    for path in make_api_docs.PATHS:
        answer = client.get(path)
        assert answer.status_code == 200
        page = copies["pages"][path]
        assert page["body"].encode("utf-8") == answer.content, path
        assert page["contentType"] == answer.headers["content-type"], path


def test_another_method_is_the_app_s_405():
    client = TestClient(main.app)
    copies = _copies_in_module(make_api_docs.OUT.read_text())
    for path in make_api_docs.PATHS:
        answer = client.post(path)
        assert answer.status_code == 405
        held = dict(copies["notAllowed"])
        # The server names the methods in a set's order, which changes between processes.
        assert set(held.pop("allow").split(", ")) == set(answer.headers["allow"].split(", "))
        assert held == {"status": 405, "contentType": answer.headers["content-type"], "body": answer.text}


def test_the_swagger_page_names_the_openapi_file_by_path_alone():
    """The page asks `/openapi.json` at the address it was served from, so the API
    Worker's copy reads the API Worker's own copy of the file."""
    copies = _copies_in_module(make_api_docs.OUT.read_text())
    assert "url: '/openapi.json'" in copies["pages"]["/docs"]["body"]
    assert '<redoc spec-url="/openapi.json">' in copies["pages"]["/redoc"]["body"]
