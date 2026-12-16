"""``Match.time`` is production's: the season's order (src/data/match_order.py)
is computed where it is needed and never written into a match or published
(owner, Tue 2026-12-15).

``tests/data/match_times_production.json`` holds, for every recorded TBA
answer of an event's matches, each match's stored ``time`` as production's
ingest (``read_tba.get_event_matches`` on ``cph-staging`` at 016b9624, which
this reader equals) gave it from the same answer, with the event's start at
00:00 UTC of 03-01 of its season (the stand-in's base for a match TBA gives no
time). The rehearsal (``tests/test_rollover_rehearsal.py``) shows the files
publish the stored time; the 2025alhu pipeline test in
``tests/test_match_order.py`` shows the replay and the checks leave it alone.
"""

import ast
import calendar
import json
from pathlib import Path
from typing import Dict

import src.tba.read_tba as read_tba
from tests.fake_tba import DATA, FakeTBA, load

GOLDEN = Path(__file__).parent / "data" / "match_times_production.json"
SRC = Path(__file__).parent.parent / "src"


def recorded_events() -> Dict[str, str]:
    """Each event with a recorded matches answer: the full answer where one
    was recorded, else the simple one."""
    out: Dict[str, str] = {}
    for path in sorted((DATA / "event").iterdir()):
        if (path / "matches.json").exists():
            out[path.name] = f"event/{path.name}/matches"
        elif (path / "matches" / "simple.json").exists():
            out[path.name] = f"event/{path.name}/matches/simple"
    return out


def stored_times(monkeypatch, tmp_path) -> Dict[str, Dict[str, int]]:
    out: Dict[str, Dict[str, int]] = {}
    for key, answer in recorded_events().items():
        year = int(key[:4])
        fake = FakeTBA.install(monkeypatch, tmp_path / key)
        fake.answer(f"event/{key}/matches", load(answer))
        start = calendar.timegm((year, 3, 1, 0, 0, 0))
        dicts, _ = read_tba.get_event_matches(year, key, start, cache=False)
        out[key] = {d["key"]: d["time"] for d in dicts}
    return out


def test_every_recorded_event_s_stored_times_are_production_s(monkeypatch, tmp_path):
    golden = json.loads(GOLDEN.read_text())
    for required in ("2025alhu", "2024micmp2", "2019isde3", "2006nh", "2024lake", "2026miwyo", "2026azrl"):
        assert required in golden, required
    assert stored_times(monkeypatch, tmp_path) == golden


def test_no_code_writes_a_match_s_time():
    """No assignment to a ``time`` attribute or ``["time"]`` item anywhere in
    the backend's code: the order is a computed key, never a stored time."""
    found = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                targets = [node.target]
            for t in targets:
                if isinstance(t, ast.Attribute) and t.attr == "time":
                    found.append(f"{path.relative_to(SRC)}:{node.lineno}")
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value == "time":
                    found.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert found == []
