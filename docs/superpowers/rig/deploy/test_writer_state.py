"""The rig's side of the switch record (writer_state.py) against the shared contract
backend/tests/data/writer_state_contract.json, which the server's reader
(backend/src/writer_state.py) is held to as well; and r2_api.py's conditional calls the record
is written with, against the R2 fake's ETag preconditions.

What these show: the steps of the writer switch move the record only as the contract lists,
each version records what a put-back needs (the holder, the starter, who wrote the index last)
and the bound of the next step, and a write that lost to another writer changes nothing."""
import json
import os
import unittest
from datetime import datetime, timezone

import r2_api
import test_fakes as fakes
import writer_state

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT_PATH = os.path.join(HERE, "..", "..", "..", "..", "backend", "tests", "data", "writer_state_contract.json")
with open(CONTRACT_PATH) as f:
    CONTRACT = json.load(f)
VECTORS = CONTRACT["vectors"]
RELEASE = "0123456789abcdef0123456789abcdef01234567"
NOW = datetime(2026, 12, 26, 18, 0, 0, tzinfo=timezone.utc)
BUCKET = "statbotics-private"


def full(partial, **extra):
    """A whole record from a vector's partial one (the fields a move does not read)."""
    record = dict(CONTRACT["absent"], release="e933e6c0a1b2c3d4e5f60718293a4b5c6d7e8f90", at="2026-12-26T17:00:00Z")
    record.update(partial)
    record["bound_at"] = None if record["writer"] in ("tick", "watcher") else "2026-12-26T17:10:00Z"
    record.update(extra)
    return record


def api(model):
    return r2_api.R2Api(BUCKET, "planted-token", "ACCOUNT_ID", opener=fakes.opener(model),
                        api="https://api.cloudflare.com/client/v4")


class Contract(unittest.TestCase):
    def test_the_names_and_bounds_are_the_contract_s(self):
        self.assertEqual(writer_state.KEY, CONTRACT["key"])
        self.assertEqual({w: list(s) for w, s in writer_state.STEPS.items()}, CONTRACT["steps"])
        self.assertEqual(writer_state.ABSENT, CONTRACT["absent"])
        settings = CONTRACT["bounds"]["settings"]
        self.assertEqual(writer_state.BOUNDS, {n: s["default"] for n, s in settings.items()})
        self.assertEqual(writer_state.STEP_BOUND, CONTRACT["bounds"]["step"])
        self.assertEqual(writer_state.WATCHER_RUNS, {w: v["WATCHER_RUNS"] for w, v in CONTRACT["data_writer"].items()
                                                      if w != "about"})

    def test_valid_records_parse_and_invalid_ones_are_refused(self):
        for record in VECTORS["valid"]:
            self.assertEqual(writer_state.parse(json.dumps(record).encode()), record)
        for case in VECTORS["invalid"]:
            raw = case["raw"].encode() if "raw" in case else json.dumps(case["record"]).encode()
            with self.assertRaises(writer_state.BadRecord, msg=case["why"]):
                writer_state.parse(raw)

    def test_the_holder_and_lateness_follow_the_record(self):
        for case in VECTORS["holder"]:
            self.assertEqual(writer_state.holder({"holder": case["holder"]}), case["expect"], case)
        for case in VECTORS["late"]:
            now = datetime.fromisoformat(case["now"].replace("Z", "+00:00"))
            self.assertIs(writer_state.late({"writer": case["writer"], "bound_at": case["bound_at"]}, now),
                          case["expect"], case)

    def test_every_move_of_the_contract(self):
        for case in VECTORS["moves"]:
            with self.subTest(case["case"]):
                record = full(case["from"])
                if case["expect"] == "refused":
                    with self.assertRaises(writer_state.BadMove):
                        writer_state.advance(record, case["step"], now=NOW, release=RELEASE, bounds=writer_state.BOUNDS)
                    continue
                moved = writer_state.advance(record, case["step"], now=NOW, release=RELEASE, bounds=writer_state.BOUNDS)
                expect = dict(case["expect"])
                bound = expect.pop("bound")
                for name, value in expect.items():
                    self.assertEqual(moved[name], value, name)
                self.assertEqual(moved["release"], RELEASE)
                self.assertEqual(moved["at"], "2026-12-26T18:00:00Z")
                if bound is None:
                    self.assertIsNone(moved["bound_at"])
                else:
                    seconds = writer_state.BOUNDS[bound]
                    self.assertEqual(moved["bound_at"], writer_state.iso(NOW.timestamp() + seconds))
                # Every version a move makes is a record the readers accept.
                self.assertEqual(writer_state.parse(json.dumps(moved).encode()), moved)

    def test_the_steps_left_on_a_way_back_are_those_that_apply(self):
        for case in VECTORS["remaining"]:
            self.assertEqual(writer_state.remaining(full(case["record"])), case["expect"], case)

    def test_bounds_are_settings_a_test_sets_small(self):
        record = full({"writer": "switching", "step": "paused"})
        moved = writer_state.advance(record, "drained", now=NOW, release=RELEASE,
                                     bounds=dict(writer_state.BOUNDS, WRITER_SWITCH_ADOPT_S=0.5))
        self.assertEqual(moved["bound_at"], writer_state.iso(NOW.timestamp() + 0.5))


class Stored(unittest.TestCase):
    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=[BUCKET])
        self.api = api(self.model)

    def test_an_absent_record_reads_as_the_tick(self):
        self.assertEqual(writer_state.read(self.api), (CONTRACT["absent"], None))

    def test_the_first_write_is_made_only_while_absent_and_each_next_only_over_the_etag_read(self):
        first = full({"writer": "tick", "step": "settled"})
        etag = writer_state.write(self.api, first, None)
        self.assertEqual(writer_state.read(self.api), (first, etag))
        with self.assertRaises(writer_state.Lost):
            writer_state.write(self.api, first, None)  # another writer made it first
        moved = writer_state.advance(first, "prepared", now=NOW, release=RELEASE, bounds=writer_state.BOUNDS)
        etag2 = writer_state.write(self.api, moved, etag)
        with self.assertRaises(writer_state.Lost):
            writer_state.write(self.api, moved, etag)  # the ETag read is no longer the object's
        self.assertEqual(writer_state.read(self.api), (moved, etag2))
        put = [r for r in self.model.requests if r[0] == "PUT"]
        self.assertEqual(put[0][4].get("if-none-match"), "*")
        self.assertEqual(put[2][4].get("if-match"), etag)

    def test_a_record_that_does_not_parse_is_refused_and_never_written_over(self):
        self.model.buckets[BUCKET][CONTRACT["key"]] = (b"{", "application/json")
        with self.assertRaises(writer_state.BadRecord):
            writer_state.read(self.api)
        self.assertEqual([r for r in self.model.requests if r[0] == "PUT"], [])

    def test_the_shared_fixture_plants_records_the_reader_accepts(self):
        """test_fakes.writer_record and CloudflareModel.seed serve the writer switch's tests."""
        for writer, step in (("tick", "settled"), ("watcher", "settled"), ("switching", "drained"),
                             ("returning", "begun")):
            planted = fakes.writer_record(writer, step)
            self.model.seed(BUCKET, CONTRACT["key"], planted)
            self.assertEqual(writer_state.read(self.api)[0], planted)
            self.assertEqual(self.model.stored(BUCKET, CONTRACT["key"]), planted)

    def test_a_record_that_breaks_the_contract_is_never_written(self):
        bad = dict(full({"writer": "tick", "step": "settled"}), holder="required")
        with self.assertRaises(writer_state.BadRecord):
            writer_state.write(self.api, bad, None)
        self.assertEqual([r for r in self.model.requests if r[0] == "PUT"], [])


class ConditionalCalls(unittest.TestCase):
    def test_get_tagged_answers_the_bytes_and_the_etag_or_none(self):
        model = fakes.CloudflareModel(buckets=[BUCKET])
        a = api(model)
        self.assertIsNone(a.get_tagged("k"))
        etag = a.put_conditional("k", b"one", None)
        self.assertEqual(a.get_tagged("k"), (b"one", etag))
        self.assertTrue(etag.startswith('"') and etag.endswith('"'))

    def test_a_put_whose_condition_fails_raises_conflict_and_changes_nothing(self):
        model = fakes.CloudflareModel(buckets=[BUCKET])
        a = api(model)
        etag = a.put_conditional("k", b"one", None)
        with self.assertRaises(r2_api.Conflict):
            a.put_conditional("k", b"two", '"00000000000000000000000000000000"')
        with self.assertRaises(r2_api.Conflict):
            a.put_conditional("k", b"two", None)
        self.assertEqual(a.get_tagged("k"), (b"one", etag))
        # A 412 is a refusal to judge again, never a passing fault to try again.
        self.assertEqual(len([r for r in model.requests if r[0] == "PUT"]), 3)


if __name__ == "__main__":
    unittest.main()
