"""The drain's rule for a run left open (run_window.py) against the shared vectors
backend/tests/data/run_open_vectors.json, which the server's failures.run_open is held to as
well: the writer switch's drain and the failure record read one rule."""
import json
import os
import unittest
from datetime import datetime

import run_window

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "..", "..", "..", "backend", "tests", "data", "run_open_vectors.json")) as f:
    VECTORS = json.load(f)


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class RunWindow(unittest.TestCase):
    def test_the_open_windows_are_sources_json_s(self):
        self.assertEqual(run_window.open_windows(), VECTORS["open_s"])

    def test_every_case(self):
        for case in VECTORS["cases"]:
            with self.subTest(case["case"]):
                if case["expect"] == "refused":
                    with self.assertRaises(KeyError):
                        run_window.run_open(case["source"], case["record"], at(case["now"]))
                else:
                    self.assertIs(run_window.run_open(case["source"], case["record"], at(case["now"])), case["expect"])


if __name__ == "__main__":
    unittest.main()
