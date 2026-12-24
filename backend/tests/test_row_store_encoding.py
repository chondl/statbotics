"""The row store's JSON encodings (orjson) write exactly the bytes of the encodings they
replaced (`tests/reference_encoders.py`): a row's columns, body and hash are the same, so
no API answer changes and no row is sent because of the encoder alone.

- Every row of the API fixture (a slice of production's tables: 2002, 2019, 2026, 2027,
  every table, the board columns included), built both ways.
- The numbers and text the rows can hold: floats across every magnitude (orjson writes
  ``1e-05`` as ``0.00001`` and ``1e+16`` as ``1e16`` where ``json`` writes Python's text),
  integers past 64 bits, every control character, and each site's options.
- A number that is not finite is refused with the ``ValueError`` ``json`` raises, at each of
  the three sites, never written as ``null`` (orjson's own rule).

Every row the tick builds at every cycle of the recorded slice, its week-1 event 2026txbel
included, is held to the reference where the slice's tests already compute it
(`tests/watcher_harness.py`, ``Slice.tick_publish``); whole seasons by
``make row-encoding-check``, outside the suite.
"""

import json
import math
import random
import struct
from pathlib import Path

import numpy as np
import pytest

from src.db.models import Year
from src.db_duckdb import main as duck
from src.row_store import answer, boards
from src.row_store import rows as rs
from tests import reference_encoders as ref

FIXTURE = Path(__file__).parent / "data" / "api_fixture"
SEASONS = (2002, 2019, 2026, 2027)


@pytest.fixture
def fixture_tables(monkeypatch):
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    monkeypatch.setattr(duck, "_con", None)
    return str(FIXTURE)


def _season_rows(year):
    objs = rs.objs_from_tables(year)
    teams = rs.teams_from_tables() if year == rs.newest_season() else None
    return rs.with_boards(year, objs, rs.build_rows(year, objs, teams))


def test_every_fixture_row_is_the_reference_row(fixture_tables):
    counted = 0
    for year in SEASONS:
        mine = ref.as_tuples(_season_rows(year))
        with ref.reference():
            theirs = ref.as_tuples(_season_rows(year))
        assert mine == theirs, year
        counted += sum(len(t) for t in mine.values())
    assert counted == 1999


def _floats(n):
    """Doubles from random bit patterns (every exponent), and the edges of the range where
    Python writes fixed notation."""
    rnd = random.Random(6238)
    out = [struct.unpack("<d", struct.pack("<Q", rnd.getrandbits(64)))[0] for _ in range(n)]
    out += [rnd.uniform(-1, 1) * 10.0 ** rnd.randint(-8, 20) for _ in range(n)]
    out += [round(rnd.uniform(-500, 500), rnd.randint(0, 6)) for _ in range(n)]
    out += [1e-4, 9.999999999999999e-05, 1e16, 9999999999999998.0, 1e15, 0.1 + 0.2, -0.0, 0.0, 5e-324]
    out += [1.7976931348623157e308, -1e-7, 123456789012345678.0, 1e12, 1e6]
    return [x for x in out if math.isfinite(x)]


def test_numbers_and_text_are_written_as_the_reference_writes_them():
    floats = _floats(4000)
    ints = [0, -1, 2**53 + 1, 2**63 - 1, 2**63, 2**64 - 1, 2**64, -(2**63), -(2**63) - 1, 10**30]
    text = [
        "".join(chr(c) for c in range(0, 0xA0)), "\u2028\u2029", "é ü ß 東京", "\ud7ff\ue000\U0001f427", "a\"b\\c",
        "nan inf 1e-05 12345678901234567890",  # text that looks like a number to settle
    ]
    value = {
        "floats": floats,
        "ints": ints,
        "text": text,
        "nested": {"b": [{"x": f, "i": i} for f, i in zip(floats[:50], ints * 5)], "a": (1.5, None, True, False)},
        "keys": {7: "int", 2.5: "float", True: "bool", None: "none"},
    }
    assert answer.dumps(value) == ref.dumps(value)
    sortable = {k: v for k, v in value.items() if k != "keys"}
    assert answer.dumps(sortable, sort_keys=True) == ref.dumps(sortable, sort_keys=True)
    assert boards.fastapi_json(sortable) == ref.fastapi_json(sortable)
    for f in floats:
        assert answer.dumps(f) == json.dumps(f), f
        assert answer.dumps({"a": [f]}) == json.dumps({"a": [f]}, separators=(",", ":")), f
    # Plain values, no number to settle: written by orjson alone.
    plain = {"x": [0.5, 12.25, -3.0, 1e15, 0.0001], "t": "frc254", "n": None, "b": True}
    assert not answer._to_settle([plain]) and answer.dumps(plain) == ref.dumps(plain)
    # A numpy scalar, which json wrote as its number, is refused by orjson: none is in any row.
    with pytest.raises(TypeError):
        answer.dumps({"x": np.float64(0.25)})


def test_a_number_that_is_not_finite_is_refused_at_every_site():
    """Where today's encoders raise (``json``'s ``allow_nan=False``), the row is refused the
    same way; the answer, whose pydantic step wrote ``null``, is refused too, so a row never
    stores ``null`` for a number."""
    for bad in (float("nan"), float("inf"), -float("inf")):
        for value in ({"x": bad}, {"x": [1.0, {"y": bad}]}, {"x": (bad,)}):
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                ref.dumps(value, sort_keys=True)
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                rs.row_hash("o", value, "{}")
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                boards.fastapi_json(value)
        with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
            answer.answer_json(Year(year=2026, score_mean=bad))
    assert '"score_mean":null' in ref.answer_json(Year(year=2026, score_mean=float("nan")))
    with pytest.raises(TypeError):  # numpy's NaN: refused too, never null
        answer.dumps({"x": np.float64("nan")})
