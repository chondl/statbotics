"""Tests of check_prepared.py against a fake data address (a dictionary of URL to answer).

The fake answers as R2's public custom domain does for the site bucket: 200 with the
object's bytes, 404 for an absent key (SEEN: the ship check's and check-prepared's runs
against data-statbotics.popcornpenguins.com, Fri 12-11 and Sat 12-12). The files it
holds follow the real declared list (`backend/tests/data/prepared_files.json`)."""
import argparse
import contextlib
import io
import json
import re
import socket
import threading
import unittest
import zlib
from datetime import datetime, timezone
from unittest import mock

import check_prepared as cp
import http_reads

DATA = "https://data.test"
CURR = 2027
TRAILING = 2026
FIRST = 2024
NOW = int(datetime(2026, 12, 12, 18, 0, tzinfo=timezone.utc).timestamp() * 1000)  # before the trailing close
STARTS = cp.TEAM_PART_STARTS
DECLARED = cp.load_declared(cp.DECLARED_PATH)
UPCOMING = [e["path"] for e in DECLARED["files"] if e["path"].startswith("upcoming_matches")]
RECORD_FILES = ("holders", "matches", "teams", "teams_full", "regions")
# A season's normalised-EPA table: the points 0 to 100, the value 1500 + 5 x the point.
TABLE = {"epa": [float(i) for i in range(101)], "norm": [1500.0 + 5 * i for i in range(101)]}
# Two team events of each past event: inside the table (10.4 gives 1552) and above it.
PAST_TEAM_EVENTS = [{"team": 254, "epa": {"total_points": 10.4, "norm": 1552.0}},
                    {"team": 1, "epa": {"total_points": 250.0, "norm": 2000.0}}]
ROW_KEYS = cp.team_row_keys()
MARKER = "state/season_figures_filled"
MARKER_URL = f"{DATA}/{MARKER}.bin"


def year_of(y):
    return {"year": y, "score_mean": 60.0}


def row(team, y):
    """A team's whole row of one season in `team/{n}`."""
    return {**dict.fromkeys(ROW_KEYS), "year": y, "team": team, "norm_epa": 1600.0}


def z(obj):
    return zlib.compress(json.dumps(obj).encode())


def world(teams=(1, 254, 1001, 6631, 66140), past_events=("2025ddd", "2024eee"), trailing_live=True):
    """Every file the declared list names for seasons 2024 to 2027, present and correct.
    Epochs: 2024 under 3 (its own), 2025 under the global 1. A live season's files that a
    page judges by their windows carry them (`unsettled`)."""
    w = {}
    windows = {"unsettled": []}

    def put(key, body=None):
        if body is None:
            live_key = re.match(r"v2/(team_years|noteworthy_matches|team/\d+)/\d{4}", key)
            team_events = key.startswith("v2/team_to_events.")
            body = windows if live_key or team_events or key.startswith("home/") else {}
        w[f"{DATA}/{key}.bin"] = (200, {}, z(body))

    live = [CURR, TRAILING] if trailing_live else [CURR]
    past = [y for y in range(FIRST, CURR) if y not in live]
    epoch = {2024: 3, 2025: 1, 2026: 2}
    live_events = {
        2027: [{"key": "2027aaa", "start_date": "2026-12-11", "end_date": "2026-12-13"},   # unsettled
               {"key": "2027bbb", "start_date": "2026-11-01", "end_date": "2026-11-03"}],  # settled
        2026: [{"key": "2026ccc", "start_date": "2026-12-12", "end_date": "2026-12-12"}],  # unsettled
    }
    if not trailing_live:
        past_events = tuple(past_events) + ("2026ccc",)
    blobs = {}
    for path in ["teams/all", "events/all", "team_to_events"] + UPCOMING:
        blobs[path] = f"v2/{path}.aa"
    for y in live:
        for path in (f"events/{y}", f"team_years/{y}", f"noteworthy_matches/{y}"):
            blobs[path] = f"v2/{path}.bb"
        for e in live_events.get(y, []):
            blobs[f"event/{e['key']}"] = f"v2/event/{e['key']}.cc"
            put(blobs[f"event/{e['key']}"])
    if trailing_live:
        blobs[f"team_years/{TRAILING}.limit=100.metric=epa"] = f"v2/team_years/{TRAILING}.limit=100.metric=epa.dd"
    for path, key in blobs.items():
        if not path.startswith("event/"):
            put(key)
    for y in live:
        put(blobs[f"events/{y}"], {"events": live_events.get(y, [])})

    part_blobs = {s: {} for s in STARTS}
    for t in teams:
        start = max(s for s in STARTS if s <= t % 65536)
        part_blobs[start][f"team/{t}"] = f"v2/team/{t}.ee"
        # Every season's row whole but the current one's, which may keep only `year`,
        # `team` and `ca_half` (the old fields left out).
        put(f"v2/team/{t}.ee", {"team_years": [row(t, 2025), row(t, TRAILING),
                                               {"year": CURR, "team": t, "ca_half": None}]})
        if trailing_live:
            part_blobs[start][f"team/{t}/{TRAILING}"] = f"v2/team/{t}/{TRAILING}.ff"
            put(f"v2/team/{t}/{TRAILING}.ff")
    team_parts = {str(s): f"v2/manifest/teams/{s}.gg" for s in STARTS}
    for s in STARTS:
        put(team_parts[str(s)], {"start": s, "blobs": part_blobs[s]})

    put(blobs["teams/all"], [{"team": t, "name": "x"} for t in teams])
    all_events = [e["key"] for y in live for e in live_events.get(y, [])] + list(past_events)
    put(blobs["events/all"], [{"key": k, "name": "x"} for k in all_events])

    hist_epochs = {"2024": 3}
    if not trailing_live:
        hist_epochs["2026"] = 2
    for y in past:
        e = epoch[y]
        for path in (f"events/{y}", f"team_years/{y}", f"team_years/{y}.limit=100.metric=epa",
                     f"noteworthy_matches/{y}", f"team/254/{y}"):
            put(f"hist/{e}/{path}")
    for k in past_events:
        put(f"hist/{epoch[int(k[:4])]}/event/{k}", {"key": k, "year": year_of(int(k[:4])),
                                                    "team_events": PAST_TEAM_EVENTS})

    # The season figures files: a live season's at its live copy, a past season's under its
    # epoch; the team figures parts of each live season through the index.
    for y in range(FIRST, CURR + 1):
        figures = {"year": year_of(y), "norm_epa": TABLE}
        if y in live:
            # A live season's file names each event file of the season by the digest the
            # same publish's index names it by (the end of its versioned key).
            figures["event_digests"] = {e["key"]: "cc" for e in live_events.get(y, [])}
            w[f"{DATA}/live/season_figures/{y}.bin"] = (200, {}, z(figures))
            blobs[f"season_figures/{y}"] = f"v2/season_figures/{y}.ii"
            put(blobs[f"season_figures/{y}"], figures)
        else:
            put(f"hist/{epoch[y]}/season_figures/{y}", figures)
    # The fill's marker: every season's season figures file is there (the declared list's
    # `until_marker`).
    w[MARKER_URL] = (200, {}, z({"filled": "2026-12-24T12:00:00+00:00"}))
    for y in live:
        for s in STARTS:
            blobs[f"team_figures/{y}.part={s}"] = f"v2/team_figures/{y}.part={s}.hh"
            put(blobs[f"team_figures/{y}.part={s}"], {"year": y, "start": s, "teams": {}})

    w[f"{DATA}/live/team_years/{CURR}.limit=100.metric=epa.bin"] = (200, {}, z(windows))
    for s in STARTS:
        w[f"{DATA}/live/team_years/{CURR}.part={s}.bin"] = (200, {}, z(windows))
    w[f"{DATA}/live/event/2027aaa.bin"] = (200, {}, b"")
    w[f"{DATA}/live/event/2027bbb.bin"] = (404, {"cf-cache-status": "HIT"}, b"")
    if trailing_live:
        w[f"{DATA}/live/event/2026ccc.bin"] = (200, {}, b"")

    put("home/listing")
    put("home/live")
    # The record files: at their own fixed addresses for every season; a live season's carry
    # their windows, a past season's none, and All time's always.
    for y in range(FIRST, CURR + 1):
        for name in RECORD_FILES:
            put(f"records/{y}/{name}", windows if y in live else {"year": y})
    for name in ("teams", "teams_full"):
        put(f"records/all/{name}", windows)
    # The Events order files of every season but the current one, at fixed addresses; the
    # trailing season's carry their windows while it is live.
    for y in range(FIRST, CURR):
        put(f"team_to_events/{y}", {"teams": {}, **(windows if y in live else {})})
        put(f"event_places/{y}", {"places": {}, **(windows if y in live else {})})
    for y in range(FIRST, CURR + 1):
        for s in STARTS:
            w[f"{DATA}/icons/{y}/{s}.bin"] = (200, {}, b"")
            sheet = f"icon_sheets/{y}/{s}.0123456789ab"
            put(f"icon_sheets/{y}/{s}", {"year": y, "start": s, "size": 40, "cols": 32,
                                          "sheet": sheet, "teams": {str(s + 1): [0, 0]}})
            w[f"{DATA}/{sheet}.webp"] = (200, {}, b"")

    manifest = {"schema": 2, "hist_epoch": 1, "hist_epochs": hist_epochs, "blobs": blobs,
                "trailing_year": TRAILING if trailing_live else None, "team_parts": team_parts}
    w[f"{DATA}/manifest.bin"] = (200, {}, z(manifest))
    return w


def edit_manifest(w, change):
    m = json.loads(zlib.decompress(w[f"{DATA}/manifest.bin"][2]))
    change(m)
    w[f"{DATA}/manifest.bin"] = (200, {}, z(m))


def run(w, now=NOW, declared=DECLARED, only=None):
    asked = []

    def get(url, method="GET"):
        # R2's custom domain ignores the query string at the origin (SEEN Tue 12-15): an
        # answer set for the URL with its query is Cloudflare's cache and R2 disagreeing.
        asked.append((method, url))
        return w.get(url, w.get(url.split("?")[0], (404, {}, b"")))
    out = []
    misses, judged = cp.check(get, DATA, CURR, now, declared, first_year=FIRST, say=out.append, only=only)
    return misses, out, asked, judged


# For each path of the declared list, one URL of the complete world whose absence must be
# a miss naming it. A new entry in the declared list fails test_each_declared_file_is_checked
# until it is added here.
ONE_OF_EACH = {
    "teams/all": f"{DATA}/v2/teams/all.aa.bin",
    "events/all": f"{DATA}/v2/events/all.aa.bin",
    "team_to_events": f"{DATA}/v2/team_to_events.aa.bin",
    "home/listing": f"{DATA}/home/listing.bin",
    "home/live": f"{DATA}/home/live.bin",
    "icons/{year}/{start}": f"{DATA}/icons/2025/6000.bin",
    "icon_sheets/{year}/{start}": f"{DATA}/icon_sheets/2024/2000.bin",
    "events/{year}": f"{DATA}/hist/3/events/2024.bin",
    "team_years/{year}": f"{DATA}/v2/team_years/2027.bb.bin",
    "team_years/{year}.limit=100.metric=epa": f"{DATA}/hist/1/team_years/2025.limit=100.metric=epa.bin",
    "team_years/{year}.part={start}": f"{DATA}/live/team_years/2027.part=9000.bin",
    "event/{event}": f"{DATA}/hist/1/event/2025ddd.bin",
    "noteworthy_matches/{year}": f"{DATA}/v2/noteworthy_matches/2026.bb.bin",
    "team/{team}": f"{DATA}/v2/team/1001.ee.bin",
    "team/{team}/{year}": f"{DATA}/v2/team/254/2026.ff.bin",
}
for _p in UPCOMING:
    ONE_OF_EACH[_p] = f"{DATA}/v2/{_p}.aa.bin"
# A record file of a past season, of the trailing and of the current one: every season has
# its files.
ONE_OF_EACH.update({
    "records/{year}/holders": f"{DATA}/records/2024/holders.bin",
    "records/{year}/matches": f"{DATA}/records/2025/matches.bin",
    "records/{year}/teams": f"{DATA}/records/2026/teams.bin",
    "records/{year}/teams_full": f"{DATA}/records/2027/teams_full.bin",
    "records/{year}/regions": f"{DATA}/records/2025/regions.bin",
    "records/all/teams": f"{DATA}/records/all/teams.bin",
    "records/all/teams_full": f"{DATA}/records/all/teams_full.bin",
    # The Events order files: a past season's and the trailing season's.
    "team_to_events/{year}": f"{DATA}/team_to_events/2024.bin",
    "event_places/{year}": f"{DATA}/event_places/2026.bin",
    # The season figures file of a past season and a live season's team figures part.
    "season_figures/{year}": f"{DATA}/hist/3/season_figures/2024.bin",
    "team_figures/{year}.part={start}": f"{DATA}/v2/team_figures/2027.part=4000.hh.bin",
})


def past_event_url(key="2025ddd", epoch=1):
    return f"{DATA}/hist/{epoch}/event/{key}.bin"


class CheckPrepared(unittest.TestCase):
    def test_a_complete_data_address_has_no_misses(self):
        misses, out, _, judged = run(world())
        self.assertEqual(misses, [])
        self.assertTrue(any("2027bbb" in line and "cf-cache-status HIT" in line for line in out), out)
        self.assertEqual(cp.last_line(misses, judged), f"check-prepared: ok ({judged} files)")
        self.assertGreater(judged, 200)

    def test_the_last_line_counts_the_misses(self):
        self.assertEqual(cp.last_line(["a", "b"], 10), "check-prepared: 2 misses")

    def test_an_unreadable_index_is_one_miss(self):
        w = world()
        del w[f"{DATA}/manifest.bin"]
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("manifest.bin", misses[0])

    def test_unreadable_dates_are_a_miss(self):
        w = world()
        bad = [{"key": "2027aaa", "start_date": "2026-12-11", "end_date": "2026-12-13"},
               {"key": "2027bbb", "start_date": "2026-11-01", "end_date": "2026-11-03"},
               {"key": "2027bad", "start_date": None, "end_date": "2026-11-03"},
               {"key": "2027feb", "start_date": "2027-02-30", "end_date": "2027-03-01"}]
        w[f"{DATA}/v2/events/2027.bb.bin"] = (200, {}, z({"events": bad}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 2, misses)
        self.assertTrue(any("2027bad" in m and "dates" in m for m in misses))
        self.assertTrue(any("2027feb" in m and "dates" in m for m in misses))

    def test_no_default_epoch(self):
        w = world()
        edit_manifest(w, lambda m: m.pop("hist_epoch"))
        misses, _, asked, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("hist_epoch", misses[0])
        # Nothing was read at an epoch the index does not name.
        self.assertFalse([u for _, u in asked if "/hist/1/" in u])

    def test_each_file_the_declared_list_names_for_the_pages_is_checked(self):
        declared = {e["path"] for e in DECLARED["files"]} - {"manifest.json"}
        self.assertEqual(set(ONE_OF_EACH), declared)
        for path, url in ONE_OF_EACH.items():
            with self.subTest(path=path):
                w = world()
                self.assertIn(url, w)
                del w[url]
                misses, _, _, _ = run(w)
                key = url[len(DATA) + 1:-len(".bin")]
                self.assertTrue(misses, f"no miss without {url}")
                self.assertTrue(any(key in m or url in m for m in misses), misses)

    def test_a_file_the_index_does_not_name_is_a_miss(self):
        w = world()
        edit_manifest(w, lambda m: m["blobs"].pop("noteworthy_matches/2027"))
        misses, _, _, _ = run(w)
        self.assertEqual(misses, ["MISS noteworthy_matches/2027: not in the index"])

    def test_presence_comes_from_the_index(self):
        teams = list(range(1, 9000, 30))  # 300 listed teams
        past = [f"2025e{i:03d}" for i in range(60)] + [f"2024e{i:03d}" for i in range(60)]
        w = world(teams=teams, past_events=past)
        misses, _, asked, _ = run(w)
        self.assertEqual(misses, [])
        entity = [u for _, u in asked
                  if re.search(r"/(team|event)/", u) and "/live/event/" not in u]
        self.assertEqual(len(entity), cp.SAMPLE)
        parts = [u for _, u in asked if "/v2/manifest/teams/" in u]
        self.assertEqual(sorted(parts), sorted(set(parts)))
        self.assertEqual(len(parts), len(STARTS))
        self.assertEqual(len([u for _, u in asked if u.endswith("/manifest.bin")]), 1)
        # Each kind of entity file is in the sample.
        self.assertTrue(any(re.search(r"/v2/team/\d+\.ee", u) for u in entity))
        self.assertTrue(any("/event/" in u for u in entity))
        self.assertTrue(any(re.search(r"/team/\d+/\d{4}", u) for u in entity))

    def test_a_listed_team_without_its_team_file_is_a_miss_with_no_request(self):
        w = world()
        w[f"{DATA}/v2/manifest/teams/6000.gg.bin"] = (200, {}, z({"start": 6000, "blobs": {}}))
        misses, _, asked, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("1 of 5 listed team(s)", misses[0])
        self.assertIn("6631", misses[0])

    def test_a_listed_event_of_a_live_season_not_in_the_index_is_a_miss(self):
        w = world()
        edit_manifest(w, lambda m: m["blobs"].pop("event/2027bbb"))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("2027bbb", misses[0])

    def test_a_sampled_file_that_does_not_answer_is_a_miss(self):
        w = world()
        del w[f"{DATA}/v2/team/254.ee.bin"]
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("v2/team/254.ee.bin", misses[0])

    def test_a_season_without_its_11_icon_files_is_a_miss(self):
        w = world()
        del w[f"{DATA}/icons/2026/3000.bin"]
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("icons/2026/3000.bin", misses[0])

    def test_2021_has_no_icon_files_to_check(self):
        _, _, asked, _ = run(world())
        self.assertFalse([u for _, u in asked if "/2021" in u])
        self.assertIn(2021, cp.NO_SEASON)

    def test_a_sheet_index_naming_no_sheet_or_a_missing_sheet_is_a_miss(self):
        w = world()
        w[f"{DATA}/icon_sheets/2027/1000.bin"] = (200, {}, z({"teams": {"1001": [0, 0]}}))
        del w[f"{DATA}/icon_sheets/2025/0.0123456789ab.webp"]
        misses, _, _, _ = run(w)
        # The index naming no sheet is a miss for each copy: Cloudflare's and R2's.
        self.assertEqual(len(misses), 3, misses)
        self.assertEqual(len([m for m in misses if "icon_sheets/2027/1000.bin" in m]), 2)
        self.assertTrue(any("icon_sheets/2025/0.0123456789ab.webp" in m for m in misses))

    def test_both_copies_of_a_sheet_index_must_name_a_sheet_that_r2_holds(self):
        """Tue 12-15: Cloudflare served a sheet index whose image the collection had
        deleted; R2's new index named another. Each copy's image is asked for past the
        cache, so neither a cached index nor a cached image hides a missing one."""
        origin = f"?origin={NOW}"
        index = f"{DATA}/icon_sheets/2027/7000.bin"
        old, new = "icon_sheets/2027/7000.0123456789ab", "icon_sheets/2027/7000.dcf7e881a6d8"
        w = world()
        w[index + origin] = (200, {}, z({"sheet": new, "teams": {}}))
        w[f"{DATA}/{new}.webp"] = (200, {}, b"")
        # The old image: cached at Cloudflare, gone from R2.
        w[f"{DATA}/{old}.webp" + origin] = (404, {}, b"")
        misses, _, asked, _ = run(w)
        self.assertEqual(misses, [f"MISS {DATA}/{old}.webp{origin}: answers 404, want 200"])
        self.assertIn(("HEAD", f"{DATA}/{new}.webp{origin}"), asked)
        # The other way round: the image only R2's copy names is missing.
        w[f"{DATA}/{old}.webp" + origin] = (200, {}, b"")
        del w[f"{DATA}/{new}.webp"]
        misses, _, _, _ = run(w)
        self.assertEqual(misses, [f"MISS {DATA}/{new}.webp{origin}: answers 404, want 200"])

    def test_an_unsettled_event_without_its_live_copy_is_a_miss(self):
        w = world()
        del w[f"{DATA}/live/event/2026ccc.bin"]
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("live/event/2026ccc.bin", misses[0])

    def test_a_settled_event_whose_live_address_answers_200_is_a_miss(self):
        w = world()
        w[f"{DATA}/live/event/2027bbb.bin"] = (200, {}, b"")
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1)
        self.assertIn("2027bbb", misses[0])

    def test_after_the_trailing_close_the_trailing_season_is_past(self):
        self.assertEqual(cp.trailing_close_ms(2026), 1798444800000)
        self.assertEqual(cp.trailing_close_ms(2027), 1829980800000)
        w = world(trailing_live=False)
        w[f"{DATA}/live/event/2027aaa.bin"] = (404, {}, b"")  # settled by then too
        misses, _, _, _ = run(w, now=cp.trailing_close_ms(2026))
        self.assertEqual(misses, [])

    def test_event_windows_follow_the_shared_rule(self):
        self.assertEqual(cp.event_window("2027-03-05", "2027-03-07"), (1804154400000, 1804680000000))
        self.assertIsNone(cp.event_window("2027-03-05", None))
        self.assertIsNone(cp.event_window("bad", "2027-03-07"))
        self.assertIsNone(cp.event_window("2027-02-29", "2027-03-07"))
        self.assertIsNotNone(cp.event_window("2028-02-29", "2028-03-07"))

    def test_a_live_season_s_file_without_its_windows_is_a_miss(self):
        """A page reads such a file as missing data ("Could not load this page's data"):
        the season lists, top-100 files, season parts, Noteworthy files, team-year files and
        record files of the live seasons, the home files and All time's record files. A past
        season's carry none."""
        bare = [
            f"{DATA}/v2/team_years/{TRAILING}.bb.bin",
            f"{DATA}/v2/team_years/{TRAILING}.limit=100.metric=epa.dd.bin",
            f"{DATA}/live/team_years/{CURR}.limit=100.metric=epa.bin",
            f"{DATA}/live/team_years/{CURR}.part=3000.bin",
            f"{DATA}/v2/noteworthy_matches/{CURR}.bb.bin",
            f"{DATA}/v2/noteworthy_matches/{TRAILING}.bb.bin",
            f"{DATA}/v2/team/254/{TRAILING}.ff.bin",
            f"{DATA}/home/live.bin",
            f"{DATA}/records/{CURR}/holders.bin",
            f"{DATA}/records/{TRAILING}/teams_full.bin",
            f"{DATA}/records/all/teams.bin",
            f"{DATA}/records/all/teams_full.bin",
            f"{DATA}/v2/team_to_events.aa.bin",
            f"{DATA}/team_to_events/{TRAILING}.bin",
            f"{DATA}/event_places/{TRAILING}.bin",
        ]
        for url in bare:
            with self.subTest(url=url):
                w = world()
                w[url] = (200, {}, z({"team_years": []}))
                misses, _, _, _ = run(w)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(url, misses[0])
                self.assertIn("unsettled", misses[0])
        # A past season's files carry no windows, and none is asked of them.
        self.assertEqual(json.loads(zlib.decompress(world()[f"{DATA}/hist/1/team_years/2025.bin"][2])), {})
        self.assertNotIn("unsettled", json.loads(zlib.decompress(world()[f"{DATA}/records/2025/teams.bin"][2])))
        self.assertEqual(run(world())[0], [])

    def test_a_file_declared_from_a_first_season_is_not_asked_of_an_earlier_one(self):
        """`event_places/{year}` exists from 2012: a season before its `first_season` is
        not asked for it, every later one is."""
        declared = json.loads(json.dumps(DECLARED))
        entry = next(e for e in declared["files"] if e["path"] == "event_places/{year}")
        entry["first_season"] = 2025
        w = world()
        del w[f"{DATA}/event_places/2024.bin"]
        asked = []

        def get(url, method="GET"):
            asked.append(url)
            return w.get(url, w.get(url.split("?")[0], (404, {}, b"")))
        misses, _ = cp.check(get, DATA, CURR, NOW, declared, first_year=FIRST, say=lambda s: None)
        self.assertEqual(misses, [])
        self.assertNotIn(f"{DATA}/event_places/2024.bin", asked)
        self.assertIn(f"{DATA}/event_places/2025.bin", asked)
        self.assertEqual(entry["first_season"], 2025)
        self.assertEqual(next(e for e in DECLARED["files"] if e["path"] == "event_places/{year}")["first_season"], 2012)

    def test_the_declared_list_is_read_from_the_backend_tests(self):
        self.assertTrue(str(cp.DECLARED_PATH).endswith("backend/tests/data/prepared_files.json"))
        self.assertTrue(any(e.get("for_each") == "listed_team" for e in DECLARED["files"]))

    def test_a_windowless_file_s_miss_names_the_publish_that_writes_its_windows(self):
        """Tue 12-15 18:44 PT: a release whose pages first judged `team_to_events` by its
        windows shipped before any publish had written them; the miss was real (pages read
        the file as missing until the republish), and now says which command writes them."""
        for url, command in ((f"{DATA}/v2/team_to_events.aa.bin", "make reprocess-curr-year"),
                             (f"{DATA}/team_to_events/{TRAILING}.bin", f"make reprocess-year YEAR={TRAILING}"),
                             (f"{DATA}/v2/team/254/{TRAILING}.ff.bin", f"make reprocess-year YEAR={TRAILING}")):
            with self.subTest(url=url):
                w = world()
                w[url] = (200, {}, z({"teams": {}}))
                misses, _, _, _ = run(w)
                self.assertEqual(len(misses), 1, misses)
                self.assertIn(f"a publish of its season writes them ({command})", misses[0])


class SeasonFigures(unittest.TestCase):
    """The season-file design's ship's check: every season's season figures file and each
    live season's 11 team figures parts present and decoding; for the sampled event files of
    past seasons, the season's table gives every team event's stored `epa.norm` and the
    file's `year` is theirs; a sampled `team/{n}` holds every season's figures but the
    current one's."""

    def test_the_complete_world_compares_its_sampled_past_events(self):
        misses, out, asked, _ = run(world())
        self.assertEqual(misses, [])
        self.assertIn("2 sampled event file(s) of past seasons agree with their season figures file", out)
        # Every season figures file and team figures part is read whole.
        self.assertIn(("GET", f"{DATA}/hist/3/season_figures/2024.bin"), asked)
        self.assertIn(("GET", f"{DATA}/live/season_figures/{CURR}.bin"), asked)
        self.assertIn(("GET", f"{DATA}/v2/team_figures/{TRAILING}.part=10000.hh.bin"), asked)

    def test_a_live_season_s_figures_file_missing_at_its_live_copy_is_a_miss(self):
        w = world()
        del w[f"{DATA}/live/season_figures/{TRAILING}.bin"]
        misses, _, _, _ = run(w)
        self.assertEqual(misses, [f"MISS {DATA}/live/season_figures/{TRAILING}.bin: answers 404, want 200"])

    def test_a_team_figures_part_the_index_does_not_name_is_a_miss(self):
        w = world()
        edit_manifest(w, lambda m: m["blobs"].pop(f"team_figures/{CURR}.part=0"))
        misses, _, _, _ = run(w)
        self.assertEqual(misses, [f"MISS team_figures/{CURR}.part=0: not in the index"])

    def test_a_part_of_another_range_is_a_miss(self):
        w = world()
        w[f"{DATA}/v2/team_figures/{CURR}.part=4000.hh.bin"] = (200, {}, z({"year": CURR, "start": 5000, "teams": {}}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"team_figures/{CURR}.part=4000", misses[0])

    def test_a_figures_file_that_does_not_decode_stops_the_check(self):
        w = world()
        w[f"{DATA}/hist/1/season_figures/2025.bin"] = (200, {}, b"not zlib")
        with self.assertRaises(cp.Undecodable):
            run(w)

    def test_a_sampled_value_the_table_does_not_give_is_a_miss(self):
        w = world()
        tes = json.loads(json.dumps(PAST_TEAM_EVENTS))
        tes[0]["epa"]["norm"] = 1553.0
        w[past_event_url()] = (200, {}, z({"key": "2025ddd", "year": year_of(2025), "team_events": tes}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(past_event_url(), misses[0])
        self.assertIn("team 254", misses[0])
        self.assertIn("1553.0", misses[0])
        self.assertIn("1552.0", misses[0])

    def test_a_sampled_event_whose_year_differs_is_a_miss(self):
        w = world()
        w[past_event_url()] = (200, {}, z({"key": "2025ddd", "year": {**year_of(2025), "score_mean": 61.0},
                                          "team_events": PAST_TEAM_EVENTS}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(past_event_url(), misses[0])
        self.assertIn("`year`", misses[0])

    def test_a_season_with_no_table_has_no_normalised_epa(self):
        w = world()
        none = [{"team": 254, "epa": {"total_points": 10.4, "norm": None}}]
        w[f"{DATA}/hist/1/season_figures/2025.bin"] = (200, {}, z({"year": year_of(2025), "norm_epa": None}))
        w[past_event_url()] = (200, {}, z({"key": "2025ddd", "year": year_of(2025), "team_events": none}))
        self.assertEqual(run(w)[0], [])
        w[past_event_url()] = (200, {}, z({"key": "2025ddd", "year": year_of(2025), "team_events": PAST_TEAM_EVENTS}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("team 254", misses[0])

    def test_the_table_is_applied_as_the_pipeline_applies_it(self):
        """`norm_epa_from_table`, then `r()`: the first value below the table, the last above
        it, the line between the points around it, equal points never dividing by zero."""
        table = {"epa": [0.0, 1.0, 1.0] + [float(i) for i in range(2, 100)], "norm": [float(10 * i) for i in range(101)]}
        self.assertEqual(cp.norm_epa(table, -5.0), 0.0)
        self.assertEqual(cp.norm_epa(table, 500.0), 1000.0)
        self.assertEqual(cp.norm_epa(table, 1.0), 10.0)  # bisect_left: 0 < 1 <= 1
        self.assertEqual(cp.norm_epa(table, 0.45), 5.0)  # 4.5 rounds half up
        self.assertEqual(cp.norm_epa(TABLE, 10.4), 1552.0)

    def test_the_table_is_applied_as_the_shared_vectors_say(self):
        """The ship's check's copy of the computation is held to the shared vectors
        (backend/tests/data/norm_epa_vectors.json), as the pipeline's and the pages' copies
        are, so the three copies cannot drift apart."""
        from pathlib import Path

        vectors = json.loads((Path(cp.DECLARED_PATH).parent / "norm_epa_vectors.json").read_text())
        checked = 0
        for case in vectors["cases"]:
            for epa, norm, *_label in case["values"]:
                self.assertEqual(cp.norm_epa(case["table"], epa), norm, (case["name"], epa))
                checked += 1
        self.assertGreater(checked, 1000)

    def test_a_sampled_team_file_lacking_a_past_season_s_figures_is_a_miss(self):
        """At a season's turn every `team/{n}` is rendered whole again: the row of a season
        other than the current one keeps every field."""
        w = world()
        bare = {"year": TRAILING, "team": 254, "ca_half": None}
        w[f"{DATA}/v2/team/254.ee.bin"] = (200, {}, z({"team_years": [row(254, 2025), bare]}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"{DATA}/v2/team/254.ee.bin", misses[0])
        self.assertIn(str(TRAILING), misses[0])

    def test_the_row_keys_are_the_shapes_file_s(self):
        self.assertTrue(str(cp.SHAPES_PATH).endswith("backend/tests/data/season_file_shapes.json"))
        self.assertEqual(len(ROW_KEYS), 15)


def figures_with(w, y, change):
    """The season figures file the index names for live season `y`, changed by `change`."""
    u = f"{DATA}/v2/season_figures/{y}.ii.bin"
    content = json.loads(zlib.decompress(w[u][2]))
    change(content)
    w[u] = (200, {}, z(content))


class EventDigests(unittest.TestCase):
    """A live season's season figures file names, for each event file the index names, the
    digest the index names it by (the end of its versioned key): a page joins an event file
    only with the season figures file naming its digest (the season-file design's Choice 3),
    so a writer that publishes the two out of step leaves pages re-reading or on the status
    line. The file read is the one the same index names, so a publish between two reads is
    never taken for a mismatch."""

    def test_the_complete_world_agrees_with_its_index(self):
        misses, out, asked, _ = run(world())
        self.assertEqual(misses, [])
        for y in (CURR, TRAILING):
            self.assertIn(("GET", f"{DATA}/v2/season_figures/{y}.ii.bin"), asked)
        self.assertIn(f"season_figures/{CURR}: names the index's digest of each of its 2 event file(s)", out)
        self.assertIn(f"season_figures/{TRAILING}: names the index's digest of each of its 1 event file(s)", out)
        # A past season's file names no digests and is not asked for them.
        self.assertNotIn(("GET", f"{DATA}/v2/season_figures/2025.ii.bin"), asked)

    def test_another_digest_is_a_miss_naming_the_file_and_the_event(self):
        w = world()
        figures_with(w, CURR, lambda c: c["event_digests"].update({"2027bbb": "0123456789ab"}))
        misses, _, _, _ = run(w)
        self.assertEqual(misses, [
            f"MISS {DATA}/v2/season_figures/{CURR}.ii.bin: 1 of the 2 event file(s) the index names are not named "
            "by the index's digest: event 2027bbb: the file names '0123456789ab', the index 'cc'"])

    def test_an_event_the_file_does_not_name_is_a_miss_naming_it(self):
        w = world()
        figures_with(w, TRAILING, lambda c: c["event_digests"].pop("2026ccc"))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn(f"{DATA}/v2/season_figures/{TRAILING}.ii.bin", misses[0])
        self.assertIn("event 2026ccc: the file names none, the index 'cc'", misses[0])

    def test_a_file_written_before_the_digests_is_printed_waiting_for_its_publish(self):
        """A live season's file the writers before the matching ship wrote names no
        `event_digests`; this release's pages join only event files without the old fields,
        which only writers that add the digests write, so it is no miss: the line names the
        publish that writes them."""
        w = world()
        figures_with(w, CURR, lambda c: c.pop("event_digests"))
        figures_with(w, TRAILING, lambda c: c.pop("event_digests"))
        misses, out, _, _ = run(w)
        self.assertEqual(misses, [])
        self.assertIn(f"season_figures/{CURR}: names no event_digests yet (written before the writers that add "
                      "them); the season's next publish writes them (make reprocess-curr-year)", out)
        self.assertIn(f"season_figures/{TRAILING}: names no event_digests yet (written before the writers that "
                      f"add them); the season's next publish writes them (make reprocess-year YEAR={TRAILING})", out)

    def test_event_digests_that_are_not_a_mapping_are_a_miss(self):
        w = world()
        figures_with(w, CURR, lambda c: c.update({"event_digests": ["cc"]}))
        misses, _, _, _ = run(w)
        self.assertEqual(len(misses), 1, misses)
        self.assertIn("`event_digests` is not a mapping of event key to digest", misses[0])

    def test_a_live_season_s_figures_file_the_index_does_not_name_is_a_miss(self):
        w = world()
        edit_manifest(w, lambda m: m["blobs"].pop(f"season_figures/{TRAILING}"))
        misses, _, _, _ = run(w)
        self.assertEqual(misses, [f"MISS season_figures/{TRAILING}: not in the index; its event files' digests "
                                  "cannot be checked"])

    def test_after_the_close_instant_before_window_close_the_trailing_figures_are_read_through_the_index(self):
        """From the trailing close instant the writers' live set holds no live copy of the
        trailing season (the clock rule, `desired_live_copies`), while the index names the
        season until window close retires it; pages then read its season figures file through
        the index (`isLiveYearAt`), and so does the check."""
        w = world()
        del w[f"{DATA}/live/season_figures/{TRAILING}.bin"]
        del w[f"{DATA}/live/event/2026ccc.bin"]
        # Every event of the world has settled by then: no event keeps its live copy.
        w[f"{DATA}/live/event/2027aaa.bin"] = (404, {"cf-cache-status": "MISS"}, b"")
        after_close = cp.trailing_close_ms(TRAILING) + 60_000
        misses, _, asked, _ = run(w, now=after_close)
        self.assertEqual(misses, [])
        self.assertNotIn(("GET", f"{DATA}/live/season_figures/{TRAILING}.bin"), asked)
        self.assertIn(("GET", f"{DATA}/v2/season_figures/{TRAILING}.ii.bin"), asked)

    def test_after_the_trailing_close_only_the_current_season_is_checked(self):
        misses, out, asked, _ = run(world(trailing_live=False))
        self.assertEqual(misses, [])
        self.assertNotIn(("GET", f"{DATA}/v2/season_figures/{TRAILING}.ii.bin"), asked)
        self.assertFalse(any(line.startswith(f"season_figures/{TRAILING}:") for line in out), out)

    def test_the_precondition_before_the_ship_does_not_read_the_digests(self):
        """`--only` (pages-precondition) checks that the files are there before anything
        changes; the release before this one wrote no digests."""
        w = world()
        figures_with(w, CURR, lambda c: c["event_digests"].update({"2027bbb": "0123456789ab"}))
        misses, _, asked, _ = run(w, only=["season_figures/{year}"])
        self.assertEqual(misses, [])
        self.assertNotIn(("GET", f"{DATA}/v2/season_figures/{CURR}.ii.bin"), asked)


def without_live_figures(w, years=(CURR, TRAILING)):
    """The data address as the writers before ship 1 leave it for these live seasons: no
    season figures file (nor its live copy) and no team figures part, none in the index."""
    def drop(m):
        for y in years:
            m["blobs"].pop(f"season_figures/{y}")
            for s in STARTS:
                m["blobs"].pop(f"team_figures/{y}.part={s}")
    edit_manifest(w, drop)
    for y in years:
        del w[f"{DATA}/live/season_figures/{y}.bin"]
        del w[f"{DATA}/v2/season_figures/{y}.ii.bin"]
        for s in STARTS:
            del w[f"{DATA}/v2/team_figures/{y}.part={s}.hh.bin"]


FAMILIES = ("season_figures/{year}", "team_figures/{year}.part={start}")


def ship_1_declared():
    """The declared list as ship 1 carries it: both season-file families marked
    `until_marker`, whatever the checkout's own list says (ship 2's drops the mark)."""
    out = json.loads(json.dumps(DECLARED))
    for e in out["files"]:
        if e["path"] in FAMILIES:
            e["until_marker"] = MARKER
    return out


def without_past_figures(w):
    for key in [k for k in w if re.fullmatch(rf"{DATA}/hist/\d+/season_figures/\d{{4}}\.bin", k)]:
        del w[key]


class UntilTheFill(unittest.TestCase):
    """The declared list's `until_marker` (the season-file design's ship 1): until the fill's
    marker is at the data address, no past season's season figures file is required (they
    exist only after the fill, which needs ship 1's image), and a live season's season
    figures file and team figures parts are required once the index names any of them (its
    first publish by ship 1's writers writes them all, and nothing at the ship makes that
    publish happen). From the marker on, every one is required. An entry without
    `until_marker` (ship 2's, whose pages read the files) is required at once."""

    def test_ship_1_before_any_publish_or_fill_has_no_misses(self):
        w = world()
        del w[MARKER_URL]
        without_past_figures(w)
        without_live_figures(w)
        misses, out, asked, _ = run(w, declared=ship_1_declared())
        self.assertEqual(misses, [])
        self.assertFalse([u for _, u in asked if "figures/" in u])
        self.assertIn(f"{MARKER}: not written yet: season_figures/{{year}} is not required of a past season", out)
        self.assertIn(f"{MARKER}: not written yet: team_figures/{{year}}.part={{start}} is not required of "
                      f"{TRAILING}, {CURR}, not yet named by the index", out)

    def test_before_the_marker_a_live_season_the_index_names_is_required_whole(self):
        """One publish of ship 1's writers names all of a live season's files: a part or a live
        copy missing then is a real miss."""
        w = world()
        del w[MARKER_URL]
        without_past_figures(w)
        without_live_figures(w, years=(TRAILING,))
        edit_manifest(w, lambda m: m["blobs"].pop(f"team_figures/{CURR}.part=0"))
        del w[f"{DATA}/live/season_figures/{CURR}.bin"]
        misses, _, _, _ = run(w, declared=ship_1_declared())
        self.assertEqual(sorted(misses), sorted([f"MISS team_figures/{CURR}.part=0: not in the index",
                                                 f"MISS {DATA}/live/season_figures/{CURR}.bin: answers 404, want 200"]))

    def test_after_the_marker_every_season_s_file_is_required(self):
        w = world()
        without_past_figures(w)
        without_live_figures(w, years=(CURR,))
        misses, _, _, _ = run(w, declared=ship_1_declared())
        self.assertIn(f"MISS {DATA}/hist/3/season_figures/2024.bin: answers 404, want 200", misses)
        self.assertIn(f"MISS {DATA}/hist/1/season_figures/2025.bin: answers 404, want 200", misses)
        self.assertIn(f"MISS {DATA}/live/season_figures/{CURR}.bin: answers 404, want 200", misses)
        self.assertIn(f"MISS team_figures/{CURR}.part=0: not in the index", misses)
        self.assertEqual(len(misses), 2 + 1 + len(STARTS), misses)

    def test_an_entry_without_until_marker_is_required_without_the_marker(self):
        """Ship 2's declared list, the pages reading both families: no marker is asked, and a
        missing file is a miss."""
        declared = json.loads(json.dumps(DECLARED))
        for e in declared["files"]:
            e.pop("until_marker", None)
        w = world()
        del w[MARKER_URL]
        del w[f"{DATA}/hist/1/season_figures/2025.bin"]
        misses, _, asked, _ = run(w, declared=declared)
        self.assertEqual(misses, [f"MISS {DATA}/hist/1/season_figures/2025.bin: answers 404, want 200"])
        self.assertNotIn(("GET", MARKER_URL), asked)

    def test_a_marker_that_answers_a_fault_is_a_miss_and_requires_every_file(self):
        w = world()
        w[MARKER_URL] = (503, {}, b"")
        del w[f"{DATA}/hist/1/season_figures/2025.bin"]
        misses, _, _, _ = run(w, declared=ship_1_declared())
        self.assertEqual(sorted(misses), sorted([
            f"MISS {MARKER_URL}: {cp.said(503)}, want 200 or 404",
            f"MISS {DATA}/hist/1/season_figures/2025.bin: answers 404, want 200"]))

    def test_only_checks_the_named_entries(self):
        """`--only`, the ship's check before anything changes (`pages-precondition`): the
        index, the marker and the named entries, nothing else."""
        only = list(FAMILIES)
        w = world()
        ship1 = ship_1_declared()
        misses, out, asked, judged = run(w, declared=ship1, only=only)
        self.assertEqual(misses, [])
        urls = {u for _, u in asked}
        self.assertEqual({u for u in urls if "figures/" not in u}, {f"{DATA}/manifest.bin", MARKER_URL})
        self.assertIn(f"{DATA}/hist/3/season_figures/2024.bin", urls)
        self.assertEqual(judged, 2 + (CURR - FIRST + 1) + 2 * len(STARTS))
        del w[f"{DATA}/hist/1/season_figures/2025.bin"]
        self.assertEqual(run(w, declared=ship1, only=only)[0], [f"MISS {DATA}/hist/1/season_figures/2025.bin: answers 404, want 200"])
        with self.assertRaises(ValueError):
            run(w, declared=ship1, only=["no/such/{year}"])


# --- the reads: retries, pacing and stops, through http_reads.Reader with a fake transport ---


class Clock:
    """A clock only the waits move (the check's reads run in threads: the moves are locked)."""

    def __init__(self):
        self.t = 0.0
        self.waits = []
        self._lock = threading.Lock()

    def __call__(self):
        return self.t

    def sleep(self, s):
        with self._lock:
            self.waits.append(s)
            self.t += s


def reader_over(w, failing=None, tries=3):
    """A real Reader whose transport answers from the world `w`; `failing` maps a URL to the
    exceptions its first tries raise (then it answers from the world)."""
    failing = {u: list(errs) for u, errs in (failing or {}).items()}
    sent = []
    clock = Clock()

    def transport(url, method, timeout_s, headers):
        sent.append((method, url))
        if failing.get(url):
            raise failing[url].pop(0)
        return w.get(url, w.get(url.split("?")[0], (404, {}, b"")))
    return http_reads.Reader(tries=tries, waits=(0.01, 0.02), timeout_s=0.05, rate=1000,
                             transport=transport, clock=clock, sleep=clock.sleep), sent, clock


def run_main(w, failing=None, tries=3):
    reader, sent, clock = reader_over(w, failing, tries)
    a = argparse.Namespace(data_url=DATA, curr=CURR, first_year=FIRST, declared=str(cp.DECLARED_PATH), workers=4,
                           only=None)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), mock.patch.object(cp, "load_declared", lambda p: DECLARED):
        with self_raises_exit() as code:
            cp.run(a, reader, now=lambda: datetime.fromtimestamp(NOW / 1000, timezone.utc))
    return code.value, out.getvalue(), sent, clock


class self_raises_exit:
    """Catches the SystemExit `run` ends with; `.value` is its code (0, 1 or the message)."""

    def __enter__(self):
        return self

    def __exit__(self, kind, e, tb):
        if kind is SystemExit:
            self.value = e.code
            return True
        return False


TIMEOUT = socket.timeout("The read operation timed out")


class Reads(unittest.TestCase):
    def test_a_file_that_times_out_once_then_answers_is_no_miss(self):
        slow = f"{DATA}/icons/2025/6000.bin"
        code, out, sent, clock = run_main(world(), failing={slow: [TIMEOUT]})
        self.assertEqual(code, 0, out)
        self.assertEqual(len([u for _, u in sent if u == slow]), 2)
        self.assertIn("1 retried, 1 timed out", out)
        self.assertTrue(out.splitlines()[-1].startswith("check-prepared: ok ("), out)

    def test_an_absent_file_is_a_miss_at_its_first_try(self):
        w = world()
        gone = f"{DATA}/icons/2025/6000.bin"
        del w[gone]
        code, out, sent, _ = run_main(w)
        self.assertEqual(code, 1)
        self.assertIn(f"MISS {gone}: answers 404, want 200", out)
        self.assertEqual(len([u for _, u in sent if u == gone]), 1)
        self.assertIn("0 retried", out)
        self.assertEqual(out.splitlines()[-1], "check-prepared: 1 misses")

    def test_a_file_that_never_answers_stops_the_check_saying_it_timed_out(self):
        slow = f"{DATA}/icons/2025/6000.bin"
        code, out, _, _ = run_main(world(), failing={slow: [TIMEOUT] * 3})
        self.assertEqual(code, f"check-prepared: failed: {slow}: no answer after 3 tries, "
                               "timed out each time (0.05 s a try)")
        self.assertIn("check-prepared: ", out)  # the reads' summary is printed first

    def test_a_file_that_answers_503_at_every_try_is_a_miss_saying_so(self):
        w = world()
        bad = f"{DATA}/icons/2025/6000.bin"
        w[bad] = (503, {}, b"")
        code, out, sent, _ = run_main(w)
        self.assertEqual(code, 1)
        self.assertIn(f"MISS {bad}: answers 503 at every try (a fault at Cloudflare or R2, not an absent file)", out)
        self.assertEqual(len([u for _, u in sent if u == bad]), 3)

    def test_a_file_that_does_not_decode_stops_the_check_naming_it(self):
        w = world()
        bad = f"{DATA}/v2/team_years/2027.bb.bin"
        w[bad] = (200, {}, b"not zlib")
        code, _, _, _ = run_main(w)
        self.assertIsInstance(code, str)
        self.assertTrue(code.startswith(f"check-prepared: failed: {bad} answered 200 but does not decode"), code)

    def test_the_reads_are_paced(self):
        _, out, sent, clock = run_main(world())
        # 1,000 reads a second at most: the clock moved at least a millisecond per request.
        self.assertGreaterEqual(clock.t, (len(sent) - 1) / 1000 - 1e-9)
        self.assertIn(f"{len(sent)} requests", out)
        self.assertIn("at most 1000 a second", out)


if __name__ == "__main__":
    unittest.main()
