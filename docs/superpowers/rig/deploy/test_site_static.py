"""Tests of carried build files (site_static.py). A dictionary stands in for the archive,
and FakeGcloud for the `gcloud storage` commands the archive in Google issues."""
import glob
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import site_static as ss

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
KEEP = ss.KEEP_S
COMMIT = "c0ffee" + "0" * 34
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

    def put_files(self, static_dir, paths):
        self.log.append(("put_files", sorted(paths)))
        for p in paths:
            with open(os.path.join(static_dir, p), "rb") as f:
                self.files[p] = f.read()

    def get_files(self, paths, static_dir):
        self.log.append(("get_files", sorted(paths)))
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

    def test_a_staged_build_is_carried_until_7_days_after_the_next_shipped_build(self):
        # A staged build may have gone live although `shipped` then failed.
        builds = [build("a", T0 - 10 * DAY, T0 - 10 * DAY, ["a.js"]),
                  build("s", T0 - DAY, None, ["s.js"])]
        self.assertEqual(ids(ss.retained(builds, T0, KEEP)), ["a", "s"])
        builds.append(build("c", T0, T0, ["c.js"]))
        self.assertEqual(ids(ss.retained(builds, T0, KEEP)), ["a", "s", "c"])
        later = T0 + 7 * DAY
        self.assertEqual(ids(ss.retained(builds, later, KEEP)), ["c"])
        self.assertEqual(ss.files_to_drop(builds, {"a.js", "s.js", "c.js"}, later, KEEP), {"a.js", "s.js"})

    def test_a_live_build_whose_shipped_step_failed_is_carried_by_the_next_ship(self):
        builds = [build("a", T0 - 10 * DAY, T0 - 10 * DAY, ["a.js"]),
                  build("s", T0 - DAY, None, ["s.js"]),
                  build("n", T0, None, ["n.js"])]
        self.assertEqual(ss.files_to_carry(builds, {"n.js"}, T0, KEEP), {"a.js", "s.js"})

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
        self.assertEqual([k for k, _ in archive.log], ["put_files", "write_builds"])
        self.assertEqual(archive.builds[-1]["build_id"], "B2")
        self.assertIsNone(archive.builds[-1]["shipped_at"])
        self.assertEqual(sorted(archive.builds[-1]["files"]), ["B2/_buildManifest.js", "chunks/new.js"])
        ss.shipped(archive, self.out, T0 + timedelta(minutes=3), COMMIT)
        self.assertEqual(archive.builds[-1]["shipped_at"], iso(T0 + timedelta(minutes=3)))

    def test_stage_uploads_only_files_the_archive_lacks_and_carries_retained_builds(self):
        old = build("B1", T0 - DAY, T0 - DAY, ["B1/_buildManifest.js", "chunks/old.js", "chunks/same.js"])
        archive = DictArchive(builds=[old], files={"B1/_buildManifest.js": b"m1", "chunks/old.js": b"old",
                                                   "chunks/same.js": b"archived"})
        make_out(self.out, "B2", {"chunks/same.js": b"own", "chunks/new.js": b"new"})
        ss.stage(archive, self.out, T0)
        self.assertEqual(dict(archive.log)["put_files"],["B2/_buildManifest.js", "chunks/new.js"])
        self.assertEqual(self.static("chunks/old.js"), b"old")
        self.assertEqual(self.static("B1/_buildManifest.js"), b"m1")

    def test_own_files_are_never_overwritten(self):
        old = build("B1", T0 - DAY, T0 - DAY, ["chunks/same.js"])
        archive = DictArchive(builds=[old], files={"chunks/same.js": b"archived"})
        make_out(self.out, "B2", {"chunks/same.js": b"own"})
        ss.stage(archive, self.out, T0)
        self.assertEqual(self.static("chunks/same.js"), b"own")
        self.assertNotIn("get_files", dict(archive.log))

    def test_shipped_drops_builds_no_longer_retained_and_their_files(self):
        builds = [build("B0", T0 - 30 * DAY, T0 - 30 * DAY, ["b0.js"]),
                  build("B1", T0 - 20 * DAY, T0 - 20 * DAY, ["b1.js"]),
                  build("S", T0 - DAY, None, ["s.js"])]
        archive = DictArchive(builds=builds, files={"b0.js": b"", "b1.js": b"", "s.js": b""})
        make_out(self.out, "B2", {"b2.js": b"2"})
        ss.stage(archive, self.out, T0)
        ss.shipped(archive, self.out, T0, COMMIT)
        self.assertEqual(ids(archive.builds), ["B1", "S", "B2"])
        self.assertEqual(sorted(archive.files), ["B2/_buildManifest.js", "b1.js", "b2.js", "s.js"])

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
            ss.shipped(DictArchive(), self.out, T0, COMMIT)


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

    def test_listed_names_are_decoded(self):
        listing = "gs://b/site-builds/files/chunks/a.js\ngs://b/site-builds/files/pages/%5Bteam%5D-1.js\n"
        run, _ = self.runner([(["gcloud", "storage", "ls"], (0, listing, ""))])
        self.assertEqual(ss.GcsArchive("gs://b/site-builds", run).list_files(),
                         {"chunks/a.js", "pages/[team]-1.js"})

    def test_a_wildcard_character_never_reaches_gcloud(self):
        run, calls = self.runner([])
        with self.assertRaises(SystemExit):
            ss.GcsArchive("gs://b/site-[1]", run).read_builds()
        self.assertEqual(calls, [])


class FakeGcloud:
    """`gcloud storage` over a dictionary of objects and the real local disk, as far as
    site_static uses it: cat, ls, cp (local to gs, gs to a local folder), rsync -r
    (local folder to gs prefix) and rm.

    Seen from the real thing (Google Cloud SDK 584.0.0, a calibration run on Sat
    2026-12-12 against a scratch prefix):
    - `[`, `]`, `*` and `?` in a local path are wildcards: `cp` of a file literally named
      `[team]-x.js` fails with exit 1 and "The following URLs matched no objects or files".
    - `%5B` and `%5D` in names are plain characters, locally and in gs://; `ls` prints them
      as stored.
    - `cat`, `cp` and `rm` of an absent object exit 1 with "(gcloud.storage.VERB) The
      following URLs matched no objects or files:" and the URL on the next line; `ls` of
      a prefix with no objects exits 1 with "One or more URLs matched no objects."
    - `rsync -r DIR gs://.../files` into an empty prefix puts DIR's contents directly
      under `files/`; `cp` to `gs://.../builds.json` names the object exactly.
    - `cp` of objects to a local `DIR/` fails unless DIR exists ("Destination URL must
      name an existing directory if it ends with a delimiter").
    Believed, not seen: a wildcard character in a gs:// destination, or in rsync's
    arguments, fails the command."""

    def __init__(self):
        self.objects = {}  # "gs://bucket/name" -> bytes
        self.calls = []

    @staticmethod
    def _regex(pattern):
        out, i = "", 0
        while i < len(pattern):
            c = pattern[i]
            if pattern.startswith("**", i):
                out, i = out + ".*", i + 2
                continue
            if c == "*":
                out += "[^/]*"
            elif c == "?":
                out += "[^/]"
            elif c == "[" and "]" in pattern[i + 1:]:
                j = pattern.index("]", i + 1)
                out, i = out + "[" + re.escape(pattern[i + 1:j]) + "]", j + 1
                continue
            else:
                out += re.escape(c)
            i += 1
        return re.compile(out + r"\Z")

    def _match(self, url):
        if url.startswith("gs://"):
            rx = self._regex(url)
            return sorted(k for k in self.objects if rx.match(k))
        return sorted(p for p in glob.glob(url) if os.path.isfile(p) or os.path.isdir(p))

    @staticmethod
    def _missing(verb, urls):
        return (1, "", f"ERROR: (gcloud.storage.{verb}) The following URLs matched no objects or files:\n"
                + "\n".join(urls) + "\n")

    def __call__(self, args, stdin_text=None):
        self.calls.append(list(args))
        assert args[:2] == ["gcloud", "storage"], args
        verb, rest = args[2], [a for a in args[3:] if a != "-r"]
        if verb == "cat":
            found = self._match(rest[0])
            if not found:
                return self._missing("cat", rest)
            return (0, self.objects[found[0]].decode(), "")
        if verb == "ls":
            found = self._match(rest[0])
            if not found:
                return (1, "", "ERROR: (gcloud.storage.ls) One or more URLs matched no objects.\n")
            return (0, "".join(k + "\n" for k in found), "")
        if verb == "rm":
            lost = [u for u in rest if not self._match(u)]
            if lost:
                return self._missing("rm", lost)
            for u in rest:
                for k in self._match(u):
                    del self.objects[k]
            return (0, "", "")
        if verb == "rsync":
            src, dst = rest
            if ss.WILDCARDS & set(src + dst) or not os.path.isdir(src):
                return self._missing("rsync", [src])
            for dirpath, _, names in os.walk(src):
                for n in names:
                    rel = os.path.relpath(os.path.join(dirpath, n), src).replace(os.sep, "/")
                    with open(os.path.join(dirpath, n), "rb") as f:
                        self.objects[f"{dst.rstrip('/')}/{rel}"] = f.read()
            return (0, "", "")
        if verb == "cp":
            srcs, dst = rest[:-1], rest[-1]
            if ss.WILDCARDS & set(dst):
                return self._missing("cp", [dst])
            found = {u: self._match(u) for u in srcs}
            lost = [u for u, m in found.items() if not m]
            if lost:
                return self._missing("cp", lost)
            for matches in found.values():
                for m in matches:
                    name = os.path.basename(m)
                    if dst.startswith("gs://"):
                        key = dst + name if dst.endswith("/") else dst
                        with open(m, "rb") as f:
                            self.objects[key] = f.read()
                    else:
                        target = os.path.join(dst, name) if dst.endswith("/") else dst
                        if not os.path.isdir(os.path.dirname(target)):
                            return (1, "", "ERROR: (gcloud.storage.cp) Destination URL must name an existing "
                                    f"directory if it ends with a delimiter. Provided: {dst}.\n")
                        with open(target, "wb") as f:
                            f.write(self.objects[m])
            return (0, "", "")
        raise AssertionError(f"FakeGcloud: unmodelled command {args}")


BRACKETED = "chunks/pages/team/[team]/[year]-755285a8.js"
BRACKETED2 = "chunks/pages/team/[team]-9455c283.js"


class ArchiveOverFakeGcloud(unittest.TestCase):
    """GcsArchive's real commands against FakeGcloud, with the export's bracketed names."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gcloud = FakeGcloud()
        self.archive = ss.GcsArchive("gs://b/site-builds", self.gcloud)

    def tearDown(self):
        self.tmp.cleanup()

    def out(self, name, build_id, files):
        return make_out(os.path.join(self.tmp.name, name), build_id, files)

    def test_the_fake_rejects_a_bracketed_name_as_gcloud_does(self):
        out = self.out("raw", "B1", {BRACKETED: b"y"})
        src = os.path.join(out, "_next", "static", BRACKETED)
        code, _, err = self.gcloud(["gcloud", "storage", "cp", src, "gs://b/x/"])
        self.assertEqual(code, 1)
        self.assertIn("matched no objects or files", err)

    def test_bracketed_names_are_archived_carried_and_dropped(self):
        out1 = self.out("one", "B1", {BRACKETED: b"y1", BRACKETED2: b"t1", "chunks/a.js": b"a"})
        ss.stage(self.archive, out1, T0)
        ss.shipped(self.archive, out1, T0, COMMIT)
        self.assertEqual(self.archive.list_files(), {"B1/_buildManifest.js", BRACKETED, BRACKETED2, "chunks/a.js"})
        self.assertFalse([k for k in self.gcloud.objects if "[" in k])

        out2 = self.out("two", "B2", {"chunks/b.js": b"b"})
        ss.stage(self.archive, out2, T0 + DAY)
        with open(os.path.join(out2, "_next", "static", BRACKETED), "rb") as f:
            self.assertEqual(f.read(), b"y1")
        with open(os.path.join(out2, "_next", "static", BRACKETED2), "rb") as f:
            self.assertEqual(f.read(), b"t1")
        ss.shipped(self.archive, out2, T0 + DAY, COMMIT)

        out3 = self.out("three", "B3", {"chunks/c.js": b"c"})
        ss.stage(self.archive, out3, T0 + 9 * DAY)
        ss.shipped(self.archive, out3, T0 + 9 * DAY, COMMIT)
        self.assertEqual(self.archive.list_files(), {"B2/_buildManifest.js", "chunks/b.js",
                                                     "B3/_buildManifest.js", "chunks/c.js"})
        for c in self.gcloud.calls:
            body = [a[:-2] if c[2] == "ls" else a for a in c[3:]]
            self.assertFalse([a for a in body if ss.WILDCARDS & set(a)], c)


import contextlib  # noqa: E402
import io  # noqa: E402
from unittest import mock  # noqa: E402

import r2_api  # noqa: E402
import test_fakes as fakes  # noqa: E402


def r2_archive(model, url="r2://statbotics-private/site-builds"):
    r2 = r2_api.R2Api("statbotics-private", "t", "a", opener=fakes.opener(model),
                      api="https://api.cloudflare.com/client/v4")
    return ss.open_archive(url, r2_factory=lambda bucket: r2)


def no_gcloud(args, stdin_text=None):
    raise AssertionError(f"a gcloud command ran: {args}")


class Releases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def out(self, name, build_id, files):
        return make_out(os.path.join(self.tmp.name, name), build_id, files)

    def test_shipped_writes_the_commit_and_the_live_time_into_the_build_s_entry(self):
        archive = DictArchive()
        out = self.out("o", "B1", {"a.js": b"a"})
        ss.stage(archive, out, T0)
        self.assertNotIn("commit", archive.builds[-1])
        ss.shipped(archive, out, T0 + timedelta(minutes=2), COMMIT)
        entry = archive.builds[-1]
        self.assertEqual(entry["commit"], COMMIT)
        self.assertEqual(entry["live_at"], iso(T0 + timedelta(minutes=2)))
        self.assertEqual(entry["shipped_at"], entry["live_at"])  # what the previous release reads

    def test_the_command_line_refuses_a_commit_that_is_not_40_hex(self):
        with self.assertRaises(SystemExit):
            ss.main(["shipped", "--archive", "gs://b/site-builds", "--commit", "abc", self.tmp.name])

    def test_the_archive_is_read_and_written_in_the_private_bucket_with_no_gcloud_storage_command(self):
        model = fakes.CloudflareModel(buckets=["statbotics-private"])
        archive = r2_archive(model)
        with mock.patch.object(ss, "run_command", no_gcloud):
            out1 = self.out("one", "B1", {BRACKETED: b"y1", "chunks/a.js": b"a"})
            ss.stage(archive, out1, T0)
            ss.shipped(archive, out1, T0, COMMIT)
            out2 = self.out("two", "B2", {"chunks/b.js": b"b"})
            ss.stage(archive, out2, T0 + DAY)
            with open(os.path.join(out2, "_next", "static", BRACKETED), "rb") as f:
                self.assertEqual(f.read(), b"y1")
        objects = model.buckets["statbotics-private"]
        self.assertIn("site-builds/builds.json", objects)
        self.assertIn("site-builds/files/" + ss.encode(BRACKETED), objects)
        self.assertEqual(archive.list_files(), {"B1/_buildManifest.js", BRACKETED, "chunks/a.js",
                                                "B2/_buildManifest.js", "chunks/b.js"})

    def test_while_both_archives_are_written_a_build_is_in_both(self):
        google, private = DictArchive(), DictArchive()
        out = self.out("o", "B1", {"a.js": b"a"})
        ss.stage(google, out, T0, also=[private])
        ss.shipped(google, out, T0, COMMIT, also=[private])
        for archive in (google, private):
            self.assertEqual(ids(archive.builds), ["B1"])
            self.assertEqual(archive.builds[0]["commit"], COMMIT)
            self.assertEqual(sorted(archive.files), ["B1/_buildManifest.js", "a.js"])
        # Retained builds are read from the first archive only.
        google.files["old.js"] = b"o"
        google.builds.insert(0, build("B0", T0 - DAY, T0 - DAY, ["old.js"]))
        out2 = self.out("o2", "B2", {})
        ss.stage(google, out2, T0 + timedelta(hours=1), also=[private])
        self.assertTrue(os.path.exists(os.path.join(out2, "_next", "static", "old.js")))
        self.assertNotIn("get_files", [k for k, _ in private.log])

    def test_copy_copies_only_what_is_missing_builds_json_last_and_a_second_run_changes_nothing(self):
        src = DictArchive(builds=[build("B1", T0, T0, ["a.js", "b.js"])], files={"a.js": b"a", "b.js": b"b"})
        dst = DictArchive(files={"a.js": b"a"})
        ss.copy(src, dst)
        self.assertEqual(dst.log[-1][0], "write_builds")
        self.assertEqual([k for k, _ in dst.log], ["put_files", "write_builds"])
        self.assertEqual(dict(dst.log)["put_files"], ["b.js"])
        self.assertEqual(dst.files, src.files)
        self.assertEqual(dst.builds, src.builds)
        dst.log.clear()
        ss.copy(src, dst)
        self.assertEqual(dst.log, [])

    def test_copy_from_google_to_the_private_bucket(self):
        gcloud = FakeGcloud()
        google = ss.GcsArchive("gs://b/site-builds", gcloud)
        out = self.out("o", "B1", {BRACKETED: b"y", "chunks/a.js": b"a"})
        ss.stage(google, out, T0)
        ss.shipped(google, out, T0, COMMIT)
        model = fakes.CloudflareModel(buckets=["statbotics-private"])
        private = r2_archive(model)
        ss.copy(google, private)
        self.assertEqual(private.list_files(), google.list_files())
        self.assertEqual(private.read_builds(), google.read_builds())

    def test_list_prints_the_same_lines_for_two_archives_holding_the_same_builds(self):
        builds = [build("B0", T0 - DAY, T0 - DAY, ["x.js"]), dict(build("B1", T0, T0, ["y.js"]), commit=COMMIT, live_at=iso(T0))]
        gcloud = FakeGcloud()
        google = ss.GcsArchive("gs://b/site-builds", gcloud)
        google.write_builds(builds)
        private = r2_archive(fakes.CloudflareModel(buckets=["statbotics-private"]))
        private.write_builds(builds)

        def listing(a):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ss.list_builds(a)
            return out.getvalue()
        self.assertEqual(listing(google), listing(private))
        self.assertEqual(listing(google).splitlines(), ["B0 - -", f"B1 {COMMIT} {iso(T0)}"])

    def test_open_archive_takes_gs_and_r2_addresses_only(self):
        self.assertIsInstance(ss.open_archive("gs://b/site-builds"), ss.GcsArchive)
        self.assertIsInstance(r2_archive(fakes.CloudflareModel()), ss.R2Archive)
        with self.assertRaises(SystemExit):
            ss.open_archive("https://example/site-builds")


if __name__ == "__main__":
    unittest.main()
