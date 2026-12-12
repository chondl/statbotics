"""/info health fields (item 17) and the API reference text with no key
code left (item 2)."""

from pathlib import Path

import main
from src.data import invariants
from src.data.invariants import InvariantResult
from src.db.models import Year


def test_info_invariants_field(monkeypatch):
    monkeypatch.setattr(main, "_read_hist_epochs", lambda: {})
    monkeypatch.setattr(invariants, "last_results", None)
    info = main.get_info()
    assert info["INVARIANTS"] is None
    assert info["R2_MIRROR"] == "fake"
    assert info["HOME_FILES_ERROR"] is None
    assert info["LIVE_COPIES_ERROR"] is None

    objs = (Year(year=2027), {}, {}, {}, {}, {})
    invariants.run_invariants(objs, 2027, [lambda o, y: [InvariantResult("x", 0, [])]])
    assert main.get_info()["INVARIANTS"] == {}

    invariants.run_invariants(
        objs, 2027, [lambda o, y: [InvariantResult("ca_team_without_half", 3, ["254"])]]
    )
    assert main.get_info()["INVARIANTS"] == {
        "ca_team_without_half": {"year": 2027, "count": 3, "examples": ["254"]}
    }


def test_api_text_says_no_key_and_key_code_is_gone():
    assert "No key is needed" in main.app.description
    assert "statbotics.popcornpenguins.com/docs/api" in main.app.description
    assert "CSV exports" not in main.app.description
    paths = {r.path for r in main.app.routes}
    assert not any("generate_key" in p for p in paths)
    root = Path(main.__file__).parent
    assert not (root / "src" / "auth.py").exists()
    assert "AUTH_KEY_BLACKLIST" not in (root / "src" / "constants.py").read_text()
