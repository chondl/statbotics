"""Tests of trailing.py against a fake data address and API (a dictionary of URL to answer)."""
import contextlib
import io
import json
import re
import unittest
import zlib

import trailing

API = "https://api.test"
DATA = "https://data.test"
CURR = trailing._curr_year()
TRAILING = CURR - 1
PAST = CURR - 2


def z(obj):
    return zlib.compress(json.dumps(obj).encode())


def world():
    index = {"schema": 2, "cycle": "c1", "hist_epoch": 1, "hist_epochs": {str(PAST): 4},
             "trailing_year": TRAILING,
             "blobs": {f"events/{TRAILING}": f"v2/events/{TRAILING}.aa",
                       f"event/{TRAILING}mmr": f"v2/event/{TRAILING}mmr.bb"}}
    event = {"event": {"status": "Completed", "num_teams": 32}, "matches": [{}] * 40}
    w = {f"{DATA}/manifest.bin": (200, z(index)),
         f"{DATA}/v2/events/{TRAILING}.aa.bin": (200, z({"events": [{"key": f"{TRAILING}mmr"}]})),
         f"{DATA}/v2/event/{TRAILING}mmr.bb.bin": (200, z(event)),
         f"{DATA}/hist/4/events/{PAST}.bin": (200, z({"events": [{"key": f"{PAST}mmr"}]})),
         f"{DATA}/hist/4/event/{PAST}mmr.bin": (200, z(event))}
    for y in (TRAILING, PAST):
        w[f"{API}/v3/event/{y}mmr"] = (200, json.dumps({"status": "Completed", "num_teams": 32}).encode())
        w[f"{API}/v3/matches?event={y}mmr"] = (200, json.dumps([{}] * 40).encode())
    return w, index


def run(answers, year, event):
    asked = []

    def get(url):
        asked.append(url)
        return answers.get(re.sub(r"\?cb=\d+$", "", url), (404, b""))

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = trailing.main(["--data-url", DATA, "--api-url", API, "--year", str(year),
                              "--event", event, "--expect-teams", "32", "--expect-matches", "40"], get=get)
    return code, asked, out.getvalue()


class TrailingTest(unittest.TestCase):
    def test_a_resolved_event_that_agrees_with_the_api_passes(self):
        for year in (TRAILING, PAST):
            answers, _ = world()
            code, asked, out = run(answers, year, f"{year}mmr")
            self.assertEqual(code, 0, out)
            self.assertTrue(asked[0].startswith(f"{DATA}/manifest.bin?cb="))
            prefix = f"{DATA}/v2/" if year == TRAILING else f"{DATA}/hist/4/"
            self.assertTrue(any(u.startswith(prefix + "event/") for u in asked), asked)

    def test_a_miss_at_the_data_address_fails_with_no_second_address(self):
        cases = []
        answers, _ = world()
        answers[f"{DATA}/v2/event/{TRAILING}mmr.bb.bin"] = (404, b"")
        cases.append((answers, TRAILING, f"event/{TRAILING}mmr missing: {DATA}/v2/event/{TRAILING}mmr.bb.bin (HTTP 404)"))
        answers, index = world()
        del index["blobs"][f"event/{TRAILING}mmr"]
        answers[f"{DATA}/manifest.bin"] = (200, z(index))
        cases.append((answers, TRAILING, f"event/{TRAILING}mmr missing: event/{TRAILING}mmr is not in the index"))
        answers, _ = world()
        answers[f"{DATA}/hist/4/events/{PAST}.bin"] = (404, b"")
        cases.append((answers, PAST, f"events/{PAST} missing: {DATA}/hist/4/events/{PAST}.bin (HTTP 404)"))
        for answers, year, why in cases:
            code, asked, out = run(answers, year, f"{year}mmr")
            self.assertEqual(code, 1, out)
            self.assertIn(f"FAIL {why}", out)
            others = [u for u in asked if not u.startswith(DATA)
                      and u not in (f"{API}/v3/event/{year}mmr", f"{API}/v3/matches?event={year}mmr")]
            self.assertEqual(others, [], "no second address is asked")

    def test_an_index_without_hist_epoch_fails(self):
        answers, index = world()
        del index["hist_epoch"]
        answers[f"{DATA}/manifest.bin"] = (200, z(index))
        code, asked, out = run(answers, TRAILING, f"{TRAILING}mmr")
        self.assertEqual(code, 1)
        self.assertIn("manifest.bin: unreadable, or without hist_epoch", out)
        self.assertEqual(len(asked), 1)


if __name__ == "__main__":
    unittest.main()
