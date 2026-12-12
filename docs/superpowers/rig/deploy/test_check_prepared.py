"""Tests of check_prepared.py against a fake data address (a dictionary of URL to answer)."""
import json
import unittest
import zlib
from datetime import datetime, timezone

import check_prepared as cp

DATA = "https://data.test"
CURR = 2027
NOW = int(datetime(2026, 12, 12, 18, 0, tzinfo=timezone.utc).timestamp() * 1000)  # before the trailing close
STARTS = cp.TEAM_PART_STARTS


def z(obj):
    return zlib.compress(json.dumps(obj).encode())


def world(now_trailing_live=True):
    """Every file check_prepared reads, present and correct, for seasons 2024 to 2027."""
    events = {
        2027: [{"key": "2027aaa", "start_date": "2026-12-11", "end_date": "2026-12-13"},
               {"key": "2027bbb", "start_date": "2026-11-01", "end_date": "2026-11-03"},
               {"key": "2027bad", "start_date": None, "end_date": "2026-11-03"}],
        2026: [{"key": "2026ccc", "start_date": "2026-12-12", "end_date": "2026-12-12"}],
    }
    blobs = {"events/2027": "v2/events/2027.aa", "events/2026": "v2/events/2026.bb",
             "team_years/2026.limit=100.metric=epa": "v2/team_years/2026.limit=100.metric=epa.cc",
             "teams/all": "v2/teams/all.dd"}
    # Listed teams, 6631 inactive: each has team/{n} in its team part file.
    teams = [1, 254, 1001, 6631, 66140]
    team_parts = {str(s): f"v2/manifest/teams/{s}.ee" for s in STARTS}
    manifest = {"schema": 2, "hist_epoch": 1, "hist_epochs": {"2024": 3}, "blobs": blobs,
                "trailing_year": 2026 if now_trailing_live else None, "team_parts": team_parts}
    if not now_trailing_live:
        manifest["hist_epochs"]["2026"] = 2
    w = {f"{DATA}/manifest.bin": (200, {}, z(manifest)),
         f"{DATA}/v2/events/2027.aa.bin": (200, {}, z({"events": events[2027]})),
         f"{DATA}/v2/events/2026.bb.bin": (200, {}, z({"events": events[2026]})),
         f"{DATA}/live/team_years/2027.limit=100.metric=epa.bin": (200, {}, b""),
         f"{DATA}/live/event/2027aaa.bin": (200, {}, b""),
         f"{DATA}/live/event/2026ccc.bin": (200, {}, b""),
         f"{DATA}/live/event/2027bbb.bin": (404, {"cf-cache-status": "HIT"}, b""),
         f"{DATA}/v2/team_years/2026.limit=100.metric=epa.cc.bin": (200, {}, b""),
         f"{DATA}/hist/3/team_years/2024.limit=100.metric=epa.bin": (200, {}, b""),
         f"{DATA}/hist/1/team_years/2025.limit=100.metric=epa.bin": (200, {}, b""),
         f"{DATA}/hist/2/team_years/2026.limit=100.metric=epa.bin": (200, {}, b"")}
    for s in STARTS:
        w[f"{DATA}/live/team_years/2027.part={s}.bin"] = (200, {}, b"")
    w[f"{DATA}/v2/teams/all.dd.bin"] = (200, {}, z([{"team": t, "name": "x"} for t in teams]))
    part_blobs = {s: {} for s in STARTS}
    for t in teams:
        start = max(s for s in STARTS if s <= t % 65536)
        part_blobs[start][f"team/{t}"] = f"v2/team/{t}.ff"
        w[f"{DATA}/v2/team/{t}.ff.bin"] = (200, {}, b"")
    for s in STARTS:
        w[f"{DATA}/v2/manifest/teams/{s}.ee.bin"] = (200, {}, z({"start": s, "blobs": part_blobs[s]}))
    # 2027 has icon files for two parts; 2025 for one; 2024 and 2026 none.
    for y, s in [(2027, 0), (2027, 1000), (2025, 0)]:
        sheet = f"icon_sheets/{y}/{s}.0123456789ab"
        w[f"{DATA}/icons/{y}/{s}.bin"] = (200, {}, b"")
        w[f"{DATA}/icon_sheets/{y}/{s}.bin"] = (200, {}, z({"year": y, "start": s, "size": 40, "cols": 32,
                                                           "sheet": sheet, "teams": {str(s + 1): [0, 0]}}))
        w[f"{DATA}/{sheet}.webp"] = (200, {}, b"")
    return w


def run(w, now=NOW):
    def get(url, method="GET"):
        return w.get(url, (404, {}, b""))
    out = []
    misses = cp.check(get, DATA, CURR, now, first_year=2024, say=out.append)
    return misses, out


class CheckPrepared(unittest.TestCase):
    def test_a_complete_data_address_has_no_misses(self):
        misses, out = run(world())
        self.assertEqual(misses, [])
        self.assertTrue(any("2027bbb" in line and "cf-cache-status HIT" in line for line in out), out)

    def test_an_unreadable_index_is_one_miss(self):
        w = world()
        del w[f"{DATA}/manifest.bin"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("manifest.bin", misses[0])

    def test_a_missing_season_part_or_top_100_live_copy_is_a_miss(self):
        w = world()
        del w[f"{DATA}/live/team_years/2027.part=4000.bin"]
        del w[f"{DATA}/live/team_years/2027.limit=100.metric=epa.bin"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 2)
        self.assertTrue(any("part=4000" in m for m in misses))

    def test_an_unsettled_event_without_its_live_copy_is_a_miss(self):
        w = world()
        del w[f"{DATA}/live/event/2026ccc.bin"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("live/event/2026ccc.bin", misses[0])

    def test_a_settled_event_whose_live_address_answers_200_is_a_miss(self):
        w = world()
        w[f"{DATA}/live/event/2027bbb.bin"] = (200, {}, b"")
        misses, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("2027bbb", misses[0])

    def test_a_past_or_trailing_season_without_its_top_100_file_is_a_miss(self):
        w = world()
        del w[f"{DATA}/hist/3/team_years/2024.limit=100.metric=epa.bin"]
        del w[f"{DATA}/v2/team_years/2026.limit=100.metric=epa.cc.bin"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 2)

    def test_a_season_with_icon_files_needs_its_sheet_indexes_and_sheets(self):
        w = world()
        del w[f"{DATA}/icon_sheets/2027/1000.bin"]
        del w[f"{DATA}/icon_sheets/2025/0.0123456789ab.webp"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 2)
        self.assertTrue(any("icon_sheets/2027/1000.bin" in m for m in misses))
        self.assertTrue(any("icon_sheets/2025/0.0123456789ab.webp" in m for m in misses))

    def test_a_listed_team_without_its_team_file_is_a_miss(self):
        w = world()
        part = f"{DATA}/v2/manifest/teams/6000.ee.bin"
        w[part] = (200, {}, z({"start": 6000, "blobs": {}}))
        misses, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("1 of 5 listed team(s)", misses[0])
        self.assertIn("6631", misses[0])

    def test_a_sampled_team_file_that_does_not_answer_is_a_miss(self):
        w = world()
        del w[f"{DATA}/v2/team/254.ff.bin"]
        misses, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("v2/team/254.ff.bin", misses[0])

    def test_after_the_trailing_close_the_trailing_season_is_past(self):
        self.assertEqual(cp.trailing_close_ms(2026), 1798444800000)
        self.assertEqual(cp.trailing_close_ms(2027), 1829980800000)
        w = world(now_trailing_live=False)
        del w[f"{DATA}/live/event/2026ccc.bin"]
        w[f"{DATA}/live/event/2027aaa.bin"] = (404, {}, b"")  # settled by then too
        misses, _ = run(w, now=cp.trailing_close_ms(2026))
        self.assertEqual(misses, [])

    def test_event_windows_follow_the_shared_rule(self):
        self.assertEqual(cp.event_window("2027-03-05", "2027-03-07"), (1804154400000, 1804680000000))
        self.assertIsNone(cp.event_window("2027-03-05", None))
        self.assertIsNone(cp.event_window("bad", "2027-03-07"))


if __name__ == "__main__":
    unittest.main()
