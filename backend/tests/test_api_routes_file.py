"""The server's route table as the API Worker's suite reads it
(`tests/data/api_routes.json`, server-on-Cloudflare interfaces 16.3) is
`scripts/make_api_routes.py`'s output: a route or a parameter added to the server and not
carried into the file fails here with the command that remakes it, and then
`api-worker/test/r1/route_table.test.ts` fails until the API Worker's `ROUTES` has it."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_api_routes  # noqa: E402


def test_the_file_is_the_script_s_output():
    assert make_api_routes.OUT.read_text() == make_api_routes.text(), "run backend/scripts/make_api_routes.py"


def test_the_file_names_the_public_routes_with_their_parameters_in_order():
    # The file, which the test above holds to the server's app.
    by_path = {r["path"]: r for r in json.loads(make_api_routes.OUT.read_text())}
    assert by_path["/v3/teams"]["query_params"] == [
        "country",
        "state",
        "district",
        "active",
        "metric",
        "ascending",
        "limit",
        "offset",
    ]
    assert by_path["/v3/team_year/{team}/{year}"]["path_params"] == ["team", "year"]
    assert by_path["/v3/data/failures"]["query_params"] == ["since"]
