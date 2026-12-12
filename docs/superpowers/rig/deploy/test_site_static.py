"""Tests of carried build files (site_static.py). A dictionary stands in for the archive."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import site_static as ss

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
KEEP = ss.KEEP_S
ss.say = lambda msg: None  # a passing run is quiet


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def build(bid, staged, shipped, files):
    return {"build_id": bid, "staged_at": iso(staged), "shipped_at": iso(shipped) if shipped else None,
            "files": list(files)}


def ids(builds):
    return [b["build_id"] for b in builds]


class DictArchive:
    """The archive as a dictionary of file path to bytes, plus builds.json; logs each call."""

    def __init__(self, builds=None, files=None):
        self.builds = builds  # None: builds.json absent
        self.files = dict(files or {})
        self.log = []

    def read_builds(self):
        return [dict(b) for b in self.builds] if self.builds is not None else []

    def write_builds(self, builds):
        self.log.append(("write_builds", [dict(b) for b in builds]))
        self.builds = [dict(b) for b in builds]

    def list_files(self):
        return set(self.files)

    def upload(self, static_dir, paths):
        self.log.append(("upload", sorted(paths)))
        for p in paths:
            with open(os.path.join(static_dir, p), "rb") as f:
                self.files[p] = f.read()

    def download(self, paths, static_dir):
        self.log.append(("download", sorted(paths)))
        for p in paths:
            dst = os.path.join(static_dir, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(self.files[p])

    def remove(self, paths):
        self.log.append(("remove", sorted(paths)))
        for p in paths:
            del self.files[p]


def make_out(root, build_id, files):
    """An export directory with a build manifest under _next/static/{build_id}/ and the given files."""
    static = os.path.join(root, "_next", "static")
    for p, body in {f"{build_id}/_buildManifest.js": b"m", **files}.items():
        dst = os.path.join(static, p)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(body)
    with open(os.path.join(root, "index.html"), "w") as f:
        f.write("<html></html>")
    return root


class Retention(unittest.TestCase):
    def test_an_absent_builds_json_is_an_empty_list(self):
        self.assertEqual(DictArchive().read_builds(), [])
        self.assertEqual(ss.retained([], T0, KEEP), [])
        self.assertEqual(ss.files_to_carry([], {"a.js"}, T0, KEEP), set())

    def test_the_latest_shipped_build_is_always_carried(self):
        builds = [build("a", T0 - 100 * DAY, T0 - 100 * DAY, ["a.js"])]
        self.assertEqual(ids(ss.retained(builds, T0, KEEP)), ["a"])

    def test_a_shipped_build_is_carried_until_7_days_after_the_next_shipped_build(self):
        def at(gap):
            builds = [build("a", T0 - 30 * DAY, T0 - 30 * DAY, ["a.js"]),
                      build("b", T0 - gap, T0 - gap, ["b.js"])]
            return ids(ss.retained(builds, T0, KEEP))
        self.assertEqual(at(6 * DAY + timedelta(hours=23)), ["a", "b"])
        self.assertEqual(at(7 * DAY), ["b"])

    def test_a_staged_build_is_carried_only_while_newest_and_is_dropped_at_the_next_shipped(self):
        builds = [build("a", T0 - 10 * DAY, T0 - 10 * DAY, ["a.js"]),
                  build("s", T0 - DAY, None, ["s.js"])]
        self.assertEqual(ids(ss.retained(builds, T0, KEEP)), ["a", "s"])
        builds.append(build("c", T0, T0, ["c.js"]))
        self.assertEqual(ids(ss.retained(builds, T0, KEEP)), ["a", "c"])
        self.assertEqual(ss.files_to_drop(builds, {"a.js", "s.js", "c.js"}, T0, KEEP), {"s.js"})

    def test_own_files_are_never_carried(self):
        builds = [build("a", T0 - DAY, T0 - DAY, ["shared.js", "a.js"])]
        self.assertEqual(ss.files_to_carry(builds, {"shared.js", "c.js"}, T0, KEEP), {"a.js"})

    def test_files_no_retained_build_lists_are_dropped(self):
        builds = [build("a", T0 - 30 * DAY, T0 - 30 * DAY, ["a.js", "both.js"]),
                  build("b", T0 - 8 * DAY, T0 - 8 * DAY, ["b.js", "both.js"])]
        archive = {"a.js", "b.js", "both.js", "stray.js"}
        self.assertEqual(ss.files_to_drop(builds, archive, T0, KEEP), {"a.js", "stray.js"})


class StageAndShipped(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def static(self, p):
        with open(os.path.join(self.out, "_next", "static", p), "rb") as f:
            return f.read()

    def test_stage_archives_the_build_s_own_files_before_it_is_marked_shipped(self):
        make_out(self.out, "B2", {"chunks/new.js": b"new"})
        archive = DictArchive(builds=None)
        ss.stage(archive, self.out, T0)
        self.assertEqual(archive.files["chunks/new.js"], b"new")
        self.assertEqual([k for k, _ in archive.log], ["upload", "write_builds"])
        self.assertEqual(archive.builds[-1]["build_id"], "B2")
        self.assertIsNone(archive.builds[-1]["shipped_at"])
        self.assertEqual(sorted(archive.builds[-1]["files"]), ["B2/_buildManifest.js", "chunks/new.js"])
        ss.shipped(archive, self.out, T0 + timedelta(minutes=3))
        self.assertEqual(archive.builds[-1]["shipped_at"], iso(T0 + timedelta(minutes=3)))

    def test_stage_uploads_only_files_the_archive_lacks_and_carries_retained_builds(self):
        old = build("B1", T0 - DAY, T0 - DAY, ["B1/_buildManifest.js", "chunks/old.js", "chunks/same.js"])
        archive = DictArchive(builds=[old], files={"B1/_buildManifest.js": b"m1", "chunks/old.js": b"old",
                                                   "chunks/same.js": b"archived"})
        make_out(self.out, "B2", {"chunks/same.js": b"own", "chunks/new.js": b"new"})
        ss.stage(archive, self.out, T0)
        self.assertEqual(dict(archive.log)["upload"], ["B2/_buildManifest.js", "chunks/new.js"])
        self.assertEqual(self.static("chunks/old.js"), b"old")
        self.assertEqual(self.static("B1/_buildManifest.js"), b"m1")

    def test_own_files_are_never_overwritten(self):
        old = build("B1", T0 - DAY, T0 - DAY, ["chunks/same.js"])
        archive = DictArchive(builds=[old], files={"chunks/same.js": b"archived"})
        make_out(self.out, "B2", {"chunks/same.js": b"own"})
        ss.stage(archive, self.out, T0)
        self.assertEqual(self.static("chunks/same.js"), b"own")
        self.assertNotIn("download", dict(archive.log))

    def test_shipped_drops_builds_no_longer_retained_and_their_files(self):
        builds = [build("B0", T0 - 30 * DAY, T0 - 30 * DAY, ["b0.js"]),
                  build("B1", T0 - 20 * DAY, T0 - 20 * DAY, ["b1.js"]),
                  build("S", T0 - DAY, None, ["s.js"])]
        archive = DictArchive(builds=builds, files={"b0.js": b"", "b1.js": b"", "s.js": b""})
        make_out(self.out, "B2", {"b2.js": b"2"})
        ss.stage(archive, self.out, T0)
        ss.shipped(archive, self.out, T0)
        self.assertEqual(ids(archive.builds), ["B1", "B2"])
        self.assertEqual(sorted(archive.files), ["B2/_buildManifest.js", "b1.js", "b2.js"])

    def test_the_build_s_file_list_is_kept_off_the_site(self):
        make_out(self.out, "B2", {})
        ss.stage(archive := DictArchive(), self.out, T0)
        with open(os.path.join(self.out, ss.OWN_LIST)) as f:
            self.assertEqual(json.load(f)["build_id"], "B2")
        with open(os.path.join(self.out, ".assetsignore")) as f:
            self.assertIn(ss.OWN_LIST, f.read().split("\n"))
        self.assertEqual(len(archive.builds), 1)

    def test_shipped_without_stage_fails(self):
        make_out(self.out, "B2", {})
        with self.assertRaises(SystemExit):
            ss.shipped(DictArchive(), self.out, T0)


class GcloudCommands(unittest.TestCase):
    """The archive over `gcloud storage`, with a fake command runner."""

    def runner(self, answers):
        calls = []

        def run(args, stdin_text=None):
            calls.append(args)
            for prefix, answer in answers:
                if args[:len(prefix)] == prefix:
                    return answer
            return (0, "", "")
        return run, calls

    def test_an_absent_builds_json_reads_as_empty(self):
        run, _ = self.runner([(["gcloud", "storage", "cat"],
                               (1, "", "ERROR: (gcloud.storage.cat) The following URLs matched no objects"))])
        self.assertEqual(ss.GcsArchive("gs://b/site-builds", run).read_builds(), [])

    def test_another_read_failure_stops(self):
        run, _ = self.runner([(["gcloud", "storage", "cat"], (1, "", "ERROR: permission denied"))])
        with self.assertRaises(SystemExit):
            ss.GcsArchive("gs://b/site-builds", run).read_builds()

    def test_files_are_listed_under_files_and_copied_by_folder(self):
        listing = "gs://b/site-builds/files/chunks/a.js\ngs://b/site-builds/files/css/x.css\n"
        run, calls = self.runner([(["gcloud", "storage", "ls"], (0, listing, ""))])
        a = ss.GcsArchive("gs://b/site-builds", run)
        self.assertEqual(a.list_files(), {"chunks/a.js", "css/x.css"})
        with tempfile.TemporaryDirectory() as static:
            a.download(["chunks/a.js", "chunks/b.js", "css/x.css"], static)
            self.assertTrue(os.path.isdir(os.path.join(static, "chunks")))
        cps = [c for c in calls if c[:3] == ["gcloud", "storage", "cp"]]
        self.assertEqual(cps, [
            ["gcloud", "storage", "cp", "gs://b/site-builds/files/chunks/a.js",
             "gs://b/site-builds/files/chunks/b.js", f"{static}/chunks/"],
            ["gcloud", "storage", "cp", "gs://b/site-builds/files/css/x.css", f"{static}/css/"],
        ])


if __name__ == "__main__":
    unittest.main()
