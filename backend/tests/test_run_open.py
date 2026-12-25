"""A run's open window (``failures.run_open``) against the shared vectors
``tests/data/run_open_vectors.json``, which the drain of the writer switch (the rig's
``run_window.py``) is held to as well; and each source's ``open_s`` in ``sources.json``
against the vectors' table."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from src import failures

VECTORS = json.loads((Path(__file__).parent / "data" / "run_open_vectors.json").read_text())


def _at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def test_each_source_s_open_window_is_the_vectors_table():
    assert {n: s.open_s for n, s in failures.SOURCES.items() if s.open_s is not None} == VECTORS["open_s"]


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda c: c["case"])
def test_run_open(case):
    if case["expect"] == "refused":
        with pytest.raises(KeyError):
            failures.run_open(case["source"], case["record"], _at(case["now"]))
        return
    assert failures.run_open(case["source"], case["record"], _at(case["now"])) is case["expect"]
