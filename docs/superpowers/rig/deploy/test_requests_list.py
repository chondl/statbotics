"""The rig's side of the request list (requests_list.py) against the shared contract
backend/tests/data/watcher_requests_contract.json, which the grant's parser
(watcher-starter/src/requests.ts) is held to as well; and the conditional add against the R2
fake's ETag preconditions, including a grant that takes the list between the read and the
write."""
import json
import os
import unittest
import uuid
from datetime import datetime, timezone

import r2_api
import requests_list
import test_fakes as fakes

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "..", "..", "..", "backend", "tests", "data", "watcher_requests_contract.json")) as f:
    CONTRACT = json.load(f)
BUCKET = "statbotics-private"
NOW = datetime(2026, 12, 31, 18, 0, 0, tzinfo=timezone.utc)


def api(model):
    return r2_api.R2Api(BUCKET, "planted-token", "ACCOUNT_ID", opener=fakes.opener(model),
                        api="https://api.cloudflare.com/client/v4")


class Contract(unittest.TestCase):
    def test_the_names_are_the_contract_s(self):
        self.assertEqual(requests_list.KEY, CONTRACT["key"])
        self.assertEqual(requests_list.EMPTY, CONTRACT["empty"])

    def test_valid_lists_parse_and_invalid_ones_are_refused_whole(self):
        for lst in CONTRACT["valid"]:
            self.assertEqual(requests_list.parse(json.dumps(lst).encode()), lst)
        for case in CONTRACT["invalid"]:
            raw = case["raw"].encode() if "raw" in case else json.dumps(case["list"]).encode()
            with self.assertRaises(requests_list.BadList, msg=case["why"]):
                requests_list.parse(raw)

    def test_a_request_is_made_with_a_fresh_uuid_and_the_time(self):
        made = requests_list.request("past-season", 2025, by="make reprocess-year", now=NOW, rows_only=True)
        self.assertEqual(str(uuid.UUID(made["id"])), made["id"])
        self.assertEqual(made, dict(made, kind="past-season", year=2025, close=False, rows_only=True,
                                    by="make reprocess-year", at="2026-12-31T18:00:00Z"))
        with self.assertRaises(requests_list.BadList):
            requests_list.request("resync", 2026, by="make reprocess-curr-year", now=NOW)


class Add(unittest.TestCase):
    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=[BUCKET])
        self.api = api(self.model)

    def stored(self):
        return json.loads(self.model.buckets[BUCKET][CONTRACT["key"]][0])

    def test_the_first_add_makes_the_list_and_the_next_appends(self):
        first = requests_list.request("resync", None, by="writer-switch", now=NOW)
        second = requests_list.request("past-season", 2024, by="make reprocess-year", now=NOW)
        requests_list.add(self.api, first)
        requests_list.add(self.api, second)
        self.assertEqual(self.stored(), {"schema": 1, "requests": [first, second]})
        puts = [r for r in self.model.requests if r[0] == "PUT"]
        self.assertEqual(puts[0][4].get("if-none-match"), "*")
        self.assertIsNotNone(puts[1][4].get("if-match"))

    def test_a_list_taken_between_the_read_and_the_write_is_read_again_and_nothing_is_lost(self):
        """The grant takes the list (writes it back empty) after the add read it: the add's
        write loses its condition, reads again and appends to what the grant left."""
        held = requests_list.request("resync", None, by="make update-curr-year", now=NOW)
        requests_list.add(self.api, held)
        mine = requests_list.request("past-season", 2023, by="make reprocess-year", now=NOW)
        real_get = self.api.get_tagged
        taken = []

        def get_then_grant_takes(key):
            got = real_get(key)
            if not taken:
                taken.append(True)
                self.model.buckets[BUCKET][key] = (json.dumps(CONTRACT["empty"]).encode(), "application/json")
            return got

        self.api.get_tagged = get_then_grant_takes
        requests_list.add(self.api, mine)
        self.assertEqual(self.stored(), {"schema": 1, "requests": [mine]})

    def test_a_list_that_keeps_changing_is_refused_after_the_last_try_naming_it(self):
        requests_list.add(self.api, requests_list.request("resync", None, by="writer-switch", now=NOW))

        def always_lost(key, data, etag, content_type="application/json"):
            raise r2_api.Conflict("put: the object is not as read (412)")

        self.api.put_conditional = always_lost
        with self.assertRaises(requests_list.Unwritable) as raised:
            requests_list.add(self.api, requests_list.request("resync", None, by="writer-switch", now=NOW))
        self.assertIn(CONTRACT["key"], str(raised.exception))

    def test_an_unreadable_list_is_refused_and_never_written_over(self):
        self.model.buckets[BUCKET][CONTRACT["key"]] = (b"[", "application/json")
        with self.assertRaises(requests_list.BadList):
            requests_list.add(self.api, requests_list.request("resync", None, by="writer-switch", now=NOW))
        self.assertEqual([r for r in self.model.requests if r[0] == "PUT"], [])


if __name__ == "__main__":
    unittest.main()
