"""A row's stored answer (interfaces, section 4), and the JSON encoder every part of a row
is written with.

The public routes return ``model.to_dict()`` with the return annotation
``Dict[str, Any]``, so FastAPI validates and serialises it as that type (pydantic's
JSON mode) and renders it with ``JSONResponse`` (compact separators,
``ensure_ascii=False``, ``allow_nan=False``). ``answer_json`` writes the same bytes, so
the API Worker can answer a row with these bytes as stored.
``tests/test_row_store_answer.py`` holds it to the server's own app, byte for byte.

**The encoder** (``dumps``) is orjson, which writes what ``json.dumps(value,
separators=(",", ":"), ensure_ascii=False, allow_nan=False[, sort_keys=True])`` writes,
except in three places, which ``_checked`` settles before orjson sees a value that holds
one (``_to_settle``):

- a number that is not finite: ``json`` refuses it and orjson writes ``null``. In the
  row's hash columns and its board rows it is refused with ``json``'s own ``ValueError``,
  as before. In the answer it is written ``null``, as the route's pydantic step writes it:
  inside a JSON column (``Year.derived_percentiles``, ``Match.pre_epas`` and ``epas``,
  ``Event.win_event``, ``round_1_predictions``, ``alliances``, ``webcasts``,
  ``TeamYear.team_matches``), whose stored text the hash sees, the row is sent with the
  answer's ``null`` as before; in a float column the hash refuses the row, as it always
  did;
- a float outside ``[1e-4, 1e16)``: Python writes ``1e-05`` and ``1e+16``, orjson
  ``0.00001`` and ``1e16``; it is given orjson as Python's text;
- an integer outside 64 bits, which orjson refuses: given as Python's text.

``tests/test_row_store_encoding.py`` holds the encoder to the encodings it replaced
(``tests/reference_encoders.py``) over the fixture's rows and every kind of number and
text; ``make row-encoding-check`` over whole seasons.
"""

from typing import Any

import orjson

from src.db.models.main import Model

# json's own message for a number that is not finite (``allow_nan=False``).
NOT_FINITE = "Out of range float values are not JSON compliant"
# Where Python writes a float in fixed notation (``float.__repr__``); orjson's fixed
# notation reaches further, so outside it the float is given as Python's text.
_FIXED_LOW, _FIXED_HIGH = 1e-4, 1e16
# The integers orjson writes; any other is given as Python's text.
_INT_LOW, _INT_HIGH = -(2**63), 2**64


def _float(x: float, nulls: bool) -> Any:
    if x != x or x in (float("inf"), float("-inf")):
        if nulls:
            return None
        raise ValueError(NOT_FINITE)
    if x == 0.0 or _FIXED_LOW <= abs(x) < _FIXED_HIGH:
        return x
    return orjson.Fragment(float.__repr__(x))


def _checked(value: Any, nulls: bool) -> Any:
    """The value with every number orjson would write otherwise than the encoding it
    replaces settled (the module's three places); the same object when there is none."""
    t = type(value)
    if t is str or t is bool or value is None:
        return value
    if t is float:
        return _float(value, nulls)
    if t is int:
        return value if _INT_LOW <= value < _INT_HIGH else orjson.Fragment(int.__repr__(value))
    if isinstance(value, dict):
        out = None
        for k, v in value.items():
            c = _checked(v, nulls)
            if c is not v:
                if out is None:
                    out = dict(value)
                out[k] = c
        return value if out is None else out
    if isinstance(value, (list, tuple)):
        items = None
        for i, v in enumerate(value):
            c = _checked(v, nulls)
            if c is not v:
                if items is None:
                    items = list(value)
                items[i] = c
        return value if items is None else items
    if isinstance(value, int) and not isinstance(value, bool) and not _INT_LOW <= value < _INT_HIGH:
        return orjson.Fragment(int.__repr__(value))
    return value


def _to_settle(value: Any) -> bool:
    """Whether the value holds a number of the three places (``_checked`` then settles
    it): a flat loop over a stack, a few times cheaper than ``_checked``'s walk, which
    copies; nearly no row holds one."""
    stack = [value]
    while stack:
        v = stack.pop()
        for x in v.values() if isinstance(v, dict) else v:
            t = type(x)
            if t is float:
                if not (x == 0.0 or _FIXED_LOW <= abs(x) < _FIXED_HIGH):
                    return True
            elif t is str or t is bool or x is None:
                continue
            elif t is int:
                if not _INT_LOW <= x < _INT_HIGH:
                    return True
            elif isinstance(x, (dict, list, tuple)):
                stack.append(x)
            elif isinstance(x, int) and not _INT_LOW <= x < _INT_HIGH:
                return True
    return False


def dumps(value: Any, sort_keys: bool = False, not_finite_null: bool = False) -> str:
    """``value`` as ``json.dumps(value, separators=(",", ":"), ensure_ascii=False,
    allow_nan=False, sort_keys=sort_keys)`` writes it; with ``not_finite_null``, a number
    that is not finite written ``null`` where ``json`` refuses it (the answer's rule, the
    route's pydantic step). A float's subclass (numpy's ``float64``) is refused by orjson
    with ``TypeError``, where ``json`` wrote it: none is in any row (``make
    row-encoding-check``)."""
    option = orjson.OPT_NON_STR_KEYS | (orjson.OPT_SORT_KEYS if sort_keys else 0)
    if _to_settle([value]):
        value = _checked(value, not_finite_null)
    return orjson.dumps(value, option=option).decode("utf-8")


def answer_json(model: Model) -> str:
    """The bytes the server's route answers for this one row, as text: a number that is
    not finite is ``null``, as the route writes it (inside a JSON column it reaches the
    row as ``null``; in a float column the row's hash refuses the row)."""
    content = model.to_dict()
    for key in content:
        if not isinstance(key, str):
            # The route's Dict[str, Any] refuses it (pydantic's ValidationError).
            raise ValueError(f"{type(model).__name__}.to_dict() has the key {key!r}, not text")
    return dumps(content, not_finite_null=True)
