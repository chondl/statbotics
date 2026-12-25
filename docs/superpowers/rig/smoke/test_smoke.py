"""Tests of smoke.py against a fake server and data address (a dictionary of URL to answer)."""
import json
import re
import unittest
import zlib

import smoke

API = "https://api.test"
DATA = "https://data.test"
SERVER = "https://statbotics-api-abc123-uc.a.run.app"
CURR = 2027


def z(obj):
    return zlib.compress(json.dumps(obj).encode())


def rows(n, epa=50.0):
    return [{"team": t, "epa": {"total_points": epa}} for t in range(1, n + 1)]


def world():
    """Every answer smoke reads, present and agreeing, for the current season and for 2025."""
    manifest = {"schema": 2, "cycle": "c1", "hist_epoch": 1, "hist_epochs": {"2025": 3},
                "trailing_year": None,
                "blobs": {"teams/all": "v2/teams/all.aa", "team_years/2027": "v2/team_years/2027.bb",
                          "events/2027": "v2/events/2027.cc", "event/2027empty": "v2/event/2027empty.dd",
                          "event/2027casf": "v2/event/2027casf.ee"}}
    w = {
        f"{API}/": (200, json.dumps({"Hello": "World"}).encode()),
        f"{API}/info": (200, b"{}"),
        f"{API}/v3/team/254": (200, json.dumps({"team": 254, "name": "Poofs", "norm_epa": {"current": 2000}}).encode()),
        f"{DATA}/manifest.bin": (200, z(manifest)),
        f"{DATA}/v2/teams/all.aa.bin": (200, z([{"team": 254, "name": "Poofs", "active": True}])),
    }
    for y, prefix in ((2027, "v2/"), (2025, "hist/3/")):
        events = [{"key": f"{y}empty"}, {"key": f"{y}casf"}]
        if y == 2027:
            w[f"{DATA}/v2/team_years/2027.bb.bin"] = (200, z({"team_years": rows(150)}))
            w[f"{DATA}/v2/events/2027.cc.bin"] = (200, z({"events": events}))
            w[f"{DATA}/v2/event/2027empty.dd.bin"] = (200, z({"team_events": []}))
            w[f"{DATA}/v2/event/2027casf.ee.bin"] = (200, z({"team_events": rows(30)}))
        else:
            w[f"{DATA}/hist/3/team_years/2025.bin"] = (200, z({"team_years": rows(150)}))
            w[f"{DATA}/hist/3/events/2025.bin"] = (200, z({"events": events}))
            w[f"{DATA}/hist/3/event/2025empty.bin"] = (200, z({"team_events": []}))
            w[f"{DATA}/hist/3/event/2025casf.bin"] = (200, z({"team_events": rows(30)}))
        w[f"{API}/v3/team_years?year={y}&limit=1000"] = (200, json.dumps(rows(150)).encode())
        w[f"{API}/v3/team_events?event={y}casf&limit=1000"] = (200, json.dumps(rows(30)).encode())
    return w, manifest


class Fake:
    def __init__(self, answers):
        self.answers = answers
        self.asked = []

    def get(self, url):
        self.asked.append(url)
        bare = re.sub(r"\?cb=\d+$", "", url)
        return self.answers.get(bare, (404, b""))


def run(answers, year=CURR, run_update=False):
    fake = Fake(answers)
    lines = []
    suite = smoke.Suite(fake.get, API, DATA, year, CURR, say=lines.append)
    code = suite.run(run_update=run_update)
    return code, fake, "\n".join(lines)


class SmokeTest(unittest.TestCase):
    def test_smoke_reads_through_the_index_and_the_public_api(self):
        for year in (CURR, 2025):
            answers, _ = world()
            code, fake, out = run(answers, year=year)
            self.assertEqual(code, 0, out)
            for url in fake.asked:
                self.assertNotIn("/v3/site/", url)
                self.assertNotIn("storage.googleapis.com", url)
                self.assertTrue(url.startswith((f"{API}/", f"{DATA}/")), url)
            data_reads = [u for u in fake.asked if u.startswith(DATA)]
            self.assertTrue(any(u.startswith(f"{DATA}/manifest.bin?cb=") for u in data_reads))
            prefix = f"{DATA}/v2/" if year == CURR else f"{DATA}/hist/3/"
            self.assertIn(f"{prefix}event/{year}casf{'.ee' if year == CURR else ''}.bin", data_reads)
            self.assertIn(f"{API}/v3/team_events?event={year}casf&limit=1000", fake.asked)

    def test_a_path_the_index_lacks_fails_and_no_other_address_is_asked(self):
        answers, manifest = world()
        del manifest["blobs"]["team_years/2027"]
        answers[f"{DATA}/manifest.bin"] = (200, z(manifest))
        code, fake, out = run(answers)
        self.assertEqual(code, 1)
        self.assertIn("FAIL  file team_years/2027  team_years/2027 is not in the index", out)
        self.assertFalse(any("team_years/2027" in u and u.startswith(DATA) for u in fake.asked))

    def test_a_file_that_does_not_answer_fails(self):
        answers, _ = world()
        answers[f"{DATA}/v2/event/2027empty.dd.bin"] = (404, b"")
        code, _, out = run(answers)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 404 for event/2027empty", out)
        self.assertIn("FAIL  event file epa == API epa  no event to compare", out)

    def test_an_index_without_hist_epoch_fails(self):
        answers, manifest = world()
        del manifest["hist_epoch"]
        answers[f"{DATA}/manifest.bin"] = (200, z(manifest))
        code, _, out = run(answers)
        self.assertEqual(code, 1)
        self.assertIn("the index has no hist_epoch", out)

    def test_the_update_call_goes_to_server_url_and_passes_only_when_the_index_changes(self):
        answers, manifest = world()
        fake = Fake(answers)
        changed = dict(manifest, cycle="c2")

        def get(url):
            if url == f"{SERVER}/v3/data/update_curr_year":
                answers[f"{DATA}/manifest.bin"] = (200, z(changed))
                return 200, b"{}"
            return fake.get(url)

        lines = []
        suite = smoke.Suite(get, API, DATA, CURR, CURR, server_url=SERVER, say=lines.append)
        self.assertEqual(suite.run(run_update=True), 0, "\n".join(lines))
        self.assertIn("index advanced to cycle c2", "\n".join(lines))
        # The pipeline's paths are answered at the server's own address only (phase 3).
        self.assertFalse([u for u in fake.asked if "/v3/data/" in u])

        answers, _ = world()
        answers[f"{SERVER}/v3/data/update_curr_year"] = (200, b"{}")
        fake = Fake(answers)
        lines = []
        code = smoke.Suite(fake.get, API, DATA, CURR, CURR, server_url=SERVER, say=lines.append).run(run_update=True)
        self.assertEqual(code, 1)
        self.assertIn("the index did not change", "\n".join(lines))
        self.assertIn(f"{SERVER}/v3/data/update_curr_year", fake.asked)

    def test_run_update_needs_the_server_url(self):
        with self.assertRaises(SystemExit) as e:
            smoke.main(["--base-url", API, "--data-url", DATA, "--writer", "tick", "--run-update"],
                       get=Fake(world()[0]).get)
        self.assertIn("--server-url", str(e.exception.code))

    def test_no_update_call_unless_the_tick_writes(self):
        # Under the watcher (or while a writer switch is in progress) the server refuses its
        # writing routes (409 watcher-writes): the suite makes no update call, saying why, and
        # still runs every read.
        for writer in ("watcher", "switching", "returning"):
            with self.subTest(writer):
                fake = Fake(world()[0])
                with self.assertRaises(SystemExit) as e:
                    smoke.main(["--base-url", API, "--data-url", DATA, "--writer", writer, "--server-url", SERVER,
                                "--run-update"], get=fake.get)
                self.assertIn(f"the switch record names {writer}", str(e.exception.code))
                self.assertFalse(fake.asked)
                fake = Fake(world()[0])
                self.assertEqual(smoke.main(["--base-url", API, "--data-url", DATA, "--writer", writer, "--year",
                                             str(CURR)], get=fake.get), 0)
                self.assertFalse([u for u in fake.asked if "update_curr_year" in u])
        # Who writes is said every time: the option is required.
        with self.assertRaises(SystemExit):
            smoke.main(["--base-url", API, "--data-url", DATA], get=Fake(world()[0]).get)


if __name__ == "__main__":
    unittest.main()
