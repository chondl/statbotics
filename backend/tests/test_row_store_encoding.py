"""The row store's JSON encodings (orjson) write exactly the bytes of the encodings they
replaced (`tests/reference_encoders.py`): a row's columns, body and hash are the same, so
no API answer changes and no row is sent because of the encoder alone.

- Every row of the API fixture (a slice of production's tables: 2002, 2019, 2026, 2027,
  every table, the board columns included), built both ways.
- The numbers and text the rows can hold: floats across every magnitude (orjson writes
  ``1e-05`` as ``0.00001`` and ``1e+16`` as ``1e16`` where ``json`` writes Python's text),
  integers past 64 bits, every control character, and each site's options.
- A number that is not finite gives what the encoding before gave, at every place it can
  sit: refused with ``json``'s ``ValueError`` in the hash's columns and the board rows (a
  float column's row is refused), written ``null`` in the answer, so a row whose JSON column
  holds one is sent as before with the answer's ``null``. Each JSON column and each float
  column of every table is planted with a NaN and both infinities, and the row built both
  ways.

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


NOT_FINITE = (float("nan"), float("inf"), -float("inf"))


def test_a_number_that_is_not_finite_is_written_or_refused_as_the_reference_does():
    """Each encoder does with a number that is not finite what the encoding it replaced
    did: the hash's columns and the board rows (``json``'s ``allow_nan=False``) refuse it
    with ``json``'s ``ValueError``; the answer writes ``null``, as the route's pydantic step
    does."""
    for bad in NOT_FINITE:
        for value in ({"x": bad}, {"x": [1.0, {"y": bad}]}, {"x": (bad,)}):
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                ref.dumps(value, sort_keys=True)
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                rs.row_hash("o", value, "{}")
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                ref.fastapi_json(value)
            with pytest.raises(ValueError, match="Out of range float values are not JSON compliant"):
                boards.fastapi_json(value)
        model = Year(year=2026, score_mean=bad, derived_percentiles={"x": {"p99": bad, "p90": 1.5}})
        assert answer.answer_json(model) == ref.answer_json(model)
        assert '"score_mean":null' in answer.answer_json(model)
    with pytest.raises(TypeError):  # numpy's NaN: refused, never null
        answer.dumps({"x": np.float64("nan")})


def _outcome(build):
    """What building gives: its rows (key, ord, cols, h, body), or json's refusal."""
    try:
        return ("rows", build())
    except ValueError as e:
        return ("refused", str(e))


def _rows_both_ways(year, table, objects, objs):
    """The rows of these objects built by the encoders and by the reference encoders, each
    as ``_outcome`` gives it; a matches row with its board columns."""
    def build():
        order = boards.season_order(year, objs) if table == "matches" else None
        return {k: (r.ord, r.cols, r.h, r.body) for k, r in rs.build_some(year, table, objects, objs, order).items()}

    mine = _outcome(build)
    with ref.reference():
        theirs = _outcome(build)
    return mine, theirs


def _plant(value, bad):
    """``value`` (a JSON column's value) with ``bad`` in place of its first number, or, where
    it holds none, added where a number can sit: in a dict under a new key, in a list as a
    new item. None for a value with no place."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return None
    if isinstance(value, (int, float)):
        return bad
    if isinstance(value, dict):
        for k, v in value.items():
            p = _plant(v, bad)
            if p is not None:
                return {**value, k: p}
        return {**value, "planted": bad}
    if isinstance(value, list):
        for i, v in enumerate(value):
            p = _plant(v, bad)
            if p is not None:
                return value[:i] + [p] + value[i + 1:]
        return value + [bad]
    return None


def _columns_of(table, kind):
    from src.db_duckdb.schema import SPECS, columns

    return [name for name, k, _ in columns(SPECS[table][1]) if k == kind]


YEAR_OF_PLACES = 2026


@pytest.fixture(scope="module")
def season_of_places():
    """A season of the API fixture (2026, every table holding rows), read once a module."""
    from unittest import mock

    with mock.patch.object(duck, "_sync", lambda: str(FIXTURE)), mock.patch.object(duck, "_con", None):
        return rs.objs_from_tables(YEAR_OF_PLACES), rs.teams_from_tables()


def _objects(objs, teams, table):
    return list(teams) if table == "teams" else rs._season_objects(objs, table)


TABLES_OF_PLACES = ("year", "events", "team_years", "team_events", "matches", "teams")


def test_the_json_columns_are_the_ones_named():
    """The JSON columns the next test plants in are every JSON column of every table, so a new
    one is planted in too."""
    found = {t: sorted(_columns_of(t, "json")) for t in TABLES_OF_PLACES}
    assert {t: c for t, c in found.items() if c} == {
        "year": ["derived_percentiles"],
        "events": sorted(["win_event", "round_1_predictions", "alliances", "webcasts"]),
        "team_years": ["team_matches"],
        "matches": ["epas", "pre_epas"],
    }


@pytest.mark.parametrize("table", TABLES_OF_PLACES)
def test_every_place_a_number_that_is_not_finite_can_sit(table, season_of_places):
    """In every JSON column and every float column of every table, a NaN, an infinity and a
    negative infinity give exactly what the encodings before orjson gave: the same row
    (columns, hash and answer, the answer writing ``null`` inside a JSON column as the
    route's pydantic step does) or the same refusal (a float column, which the row's hash
    refuses); board rows included, as a match row is built with its board columns."""
    import copy

    objs, teams = season_of_places
    objects = _objects(objs, teams, table)
    assert objects, table
    planted = 0
    for bad in NOT_FINITE:
        for column in _columns_of(table, "json"):
            obj = next((o for o in objects if _plant(getattr(o, column), bad) is not None), None)
            if obj is None:
                obj = objects[0]
                value = [bad]
            else:
                value = _plant(getattr(obj, column), bad)
            o2 = copy.deepcopy(obj)
            setattr(o2, column, value)
            mine, theirs = _rows_both_ways(YEAR_OF_PLACES, table, [o2], objs)
            assert mine == theirs, (table, column, bad, mine[0], theirs[0])
            assert mine[0] == "rows", (table, column, bad, mine)
            planted += 1
        for column in _columns_of(table, "float"):
            o2 = copy.deepcopy(objects[0])
            setattr(o2, column, bad)
            mine, theirs = _rows_both_ways(YEAR_OF_PLACES, table, [o2], objs)
            assert mine == theirs == ("refused", answer.NOT_FINITE), (table, column, bad, mine, theirs)
            planted += 1
    assert planted > 0, table
