"""The server's reading of the switch record (``src/writer_state.py``) against the shared
contract ``tests/data/writer_state_contract.json``, which the rig's writer (the ship's
``writer_state.py``) and, at W3, the API Worker are held to as well: a rule changed on one
side alone fails the side's own contained test."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from src import writer_state
from src.google import site_store

CONTRACT = json.loads((Path(__file__).parent / "data" / "writer_state_contract.json").read_text())
VECTORS = CONTRACT["vectors"]


def _at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def test_the_names_are_the_contract_s():
    assert writer_state.KEY == CONTRACT["key"]
    assert writer_state.SCHEMA == CONTRACT["schema"]
    assert {w: list(s) for w, s in writer_state.STEPS.items()} == CONTRACT["steps"]
    assert writer_state.ABSENT == CONTRACT["absent"]
    assert writer_state.SETTLED == {w: v for w, v in CONTRACT["settled"].items() if w != "about"}
    assert writer_state.BY_WRITER == CONTRACT["judged"]["by_writer"]
    assert {g: list(s) for g, s in writer_state.GROUPS.items()} == CONTRACT["judged"]["groups"]


@pytest.mark.parametrize("record", VECTORS["valid"], ids=lambda r: f"{r['writer']}-{r['step']}")
def test_a_valid_record_reads_as_written(record):
    assert writer_state.parse(json.dumps(record).encode()) == record


@pytest.mark.parametrize("case", VECTORS["invalid"], ids=lambda c: c["why"])
def test_an_invalid_record_is_refused_never_read_as_a_state(case):
    raw = case["raw"].encode() if "raw" in case else json.dumps(case["record"]).encode()
    with pytest.raises(writer_state.BadRecord):
        writer_state.parse(raw)


def test_an_absent_record_reads_as_the_tick_with_no_etag():
    bucket = site_store.reset_private_fake()
    assert writer_state.read(bucket) == (CONTRACT["absent"], None)


def test_a_stored_record_reads_with_its_etag_and_an_unreadable_one_raises():
    bucket = site_store.reset_private_fake()
    record = VECTORS["valid"][2]
    etag = bucket.put(CONTRACT["key"], json.dumps(record).encode(), "no-store", "application/json")
    assert writer_state.read(bucket) == (record, etag)
    bucket.put(CONTRACT["key"], b"{", "no-store", "application/json")
    with pytest.raises(writer_state.BadRecord):
        writer_state.read(bucket)


@pytest.mark.parametrize("case", VECTORS["holder"], ids=lambda c: f"{c['writer']}-{c['step']}")
def test_the_holder_follows_the_record(case):
    assert writer_state.holder({"holder": case["holder"], "writer": case["writer"], "step": case["step"]}) == case["expect"]


def test_the_judged_group_follows_the_writer():
    for writer, group in CONTRACT["judged"]["by_writer"].items():
        assert writer_state.judged_group({"writer": writer}) == group


def test_the_shared_fixture_plants_a_record_of_every_step_that_the_reader_accepts():
    """``tests/writer_fakes.py`` serves units 1, 3 and 6: every record it makes reads back."""
    import writer_fakes

    for writer, steps in writer_state.STEPS.items():
        for step in steps:
            planted, etag = writer_fakes.seed_record(writer, step)
            assert writer_state.read(site_store.PRIVATE_FAKE) == (planted, etag)
    started = writer_fakes.seed_started(sources={"tick": "2026-12-20T00:00:00Z"})
    assert started == CONTRACT["judged"]["started_file"]


@pytest.mark.parametrize("case", VECTORS["late"], ids=lambda c: f"{c['writer']}-{c['now']}")
def test_the_switch_is_late_only_in_progress_past_its_bound(case):
    assert writer_state.late({"writer": case["writer"], "bound_at": case["bound_at"]}, _at(case["now"])) is case["expect"]
