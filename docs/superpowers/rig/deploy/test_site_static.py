"""Tests of carried build files (site_static.py). A dictionary stands in for the archive,
and FakeGcloud for the `gcloud storage` commands the archive in Google issues."""
import glob
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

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
    """The archive as a dictionary of file path to bytes, plus builds.json; logs each call.
    As the real archives, an absent builds.json fails a read unless the caller allows it."""

    where = "dict://archive"

    def __init__(self, builds=(), files=None, pages=None):
        self.builds = None if builds is None else list(builds)  # None: builds.json absent
        self.files = dict(files or {})
        self.page_files = dict(pages or {})
        self.log = []
        self.page_log = []

    def pages(self):
        """The archive's area of the last shipped build's pages, `{build id}/{path}`."""
        area = DictArchive.__new__(DictArchive)
        area.files, area.log, area.builds, area.page_files = self.page_files, self.page_log, self.builds, {}
        return area

    def read_builds(self, missing_ok=False):
        if self.builds is None:
            if missing_ok:
                return None
            raise SystemExit("site_static: no builds.json")
        return [dict(b) for b in self.builds]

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
    def test_an_empty_list_retains_and_carries_nothing(self):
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


class OldTabs(unittest.TestCase):
    """The owner's rule: a tab opened on any build live within the carry period keeps
    working after any number of later ships, because every upload holds every file such a
    build names. A sequence of ships over three weeks (some an hour apart, some days apart;
    some with a failed `shipped` step) is played through stage, the upload's file set and
    shipped, against one archive."""

    def test_every_upload_holds_every_file_of_every_build_live_within_the_period(self):
        import random
        rng = random.Random(6238)
        archive = DictArchive(builds=[])
        t = T0
        live_from = {}  # build id -> (went live, its files); a failed `shipped` still went live
        for n in range(40):
            t += timedelta(hours=rng.choice([1, 2, 5, 20, 50, 100]))
            bid = f"B{n}"
            # A build shares a framework chunk with every other, and some of its pages' chunks
            # with the build before it; its manifest and a few chunks are its own.
            files = {"chunks/framework.js": b"f", f"chunks/page-{n // 3}.js": b"p", f"chunks/lazy-{n}.js": b"l",
                     f"chunks/worker-{n // 5}.js": b"w", f"media/font-{n // 10}.woff2": b"t", f"css/{n // 4}.css": b"c"}
            with tempfile.TemporaryDirectory() as out:
                make_out(out, bid, files)
                ss.stage(archive, out, t)
                upload = {os.path.relpath(p, os.path.join(out, "_next", "static")).replace(os.sep, "/")
                          for p in glob.glob(os.path.join(out, "_next", "static", "**", "*"), recursive=True)
                          if os.path.isfile(p)}
                live_from[bid] = (t, {f"{bid}/_buildManifest.js", *files})
                # The upload replaces the site's files: a build whose next build went live
                # less than the period ago (or the newest) must find all of its files in it.
                order = sorted(live_from, key=lambda b: live_from[b][0])
                for prev, nxt in zip(order, order[1:] + [None]):
                    superseded = live_from[nxt][0] if nxt else t
                    if (t - superseded).total_seconds() < KEEP:
                        missing = live_from[prev][1] - upload
                        self.assertEqual(missing, set(), f"ship {bid}: build {prev} lacks {sorted(missing)}")
                if rng.random() < 0.85:  # otherwise `shipped` failed after the upload
                    ss.shipped(archive, out, t + timedelta(minutes=3), COMMIT)
            listed = {p for b in archive.builds for p in b["files"]}
            self.assertLessEqual(listed, set(archive.files), "a listed file is not in the archive")
        self.assertLess(len(archive.builds), 40, "builds past the period are dropped from the list")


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
        archive = DictArchive(builds=[])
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

    def test_an_archive_without_its_list_stops_each_step_before_it_writes(self):
        # An archive that has recorded builds always holds builds.json; without it a ship
        # would stage the new build alone and `shipped` would drop every earlier build's files.
        make_out(self.out, "B2", {"b2.js": b"2"})
        old = {"b1.js": b"1"}
        for steps in (lambda a, also: ss.stage(a, self.out, T0, also),
                      lambda a, also: ss.shipped(a, self.out, T0, COMMIT, also)):
            with open(os.path.join(self.out, ss.OWN_LIST), "w") as f:
                json.dump({"build_id": "B2", "files": []}, f)
            lost, whole = DictArchive(builds=None, files=old), DictArchive(builds=[], files=old)
            for first, second in ((lost, whole), (whole, lost)):
                with self.assertRaises(SystemExit):
                    steps(first, [second])
                self.assertEqual((lost.log, whole.log), ([], []))
                self.assertEqual((lost.files, whole.files), (old, old))

    def test_check_reads_each_archive_s_list(self):
        ss.check([DictArchive(builds=[]), DictArchive(builds=[build("B1", T0, T0, [])])])
        with self.assertRaises(SystemExit):
            ss.check([DictArchive(builds=[]), DictArchive(builds=None)])


LIVE = "1ive" + "0" * 36
SITE = "https://site.test"
# The live build's manifest names its pages, as Next writes it.
LIVE_MANIFEST = (b'self.__BUILD_MANIFEST=function(s){return{"/":[s],sortedPages:["/","/_app","/_error",'
                 b'"/team/[team]"]}}(1);self.__BUILD_MANIFEST_CB&&self.__BUILD_MANIFEST_CB();')


def page(commit, body=""):
    return f'<html><head><meta name="statbotics-release" content="{commit}"/></head>{body}</html>'.encode()


def write(root, rel, data):
    dst = os.path.join(root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(data)


def tree(root):
    out = {}
    for dirpath, _, names in os.walk(root):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = f.read()
    return out


class TwoStepUpload(unittest.TestCase):
    """The upload is two versions of the site (DEPLOY.md section 10, "The two-step upload").
    Step one serves the live build's pages with every retained build's files and the new
    build's; step two serves the new pages. Whichever version answers during either
    roll-out, the HTML it serves names only files every version then in service has."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "out")
        self.step = os.path.join(self.tmp.name, "out-step-one")
        make_out(self.out, "B2", {"chunks/new.js": b"new"})
        write(self.out, "index.html", page(COMMIT, "new home"))
        write(self.out, "team/[team].html", page(COMMIT, "new team"))
        write(self.out, "spline.png", b"png2")
        write(self.out, "_headers", b"/*\n")

    def tearDown(self):
        self.tmp.cleanup()

    def live_archive(self, pages=True):
        b1 = dict(build("B1", T0 - DAY, T0 - DAY, ["B1/_buildManifest.js", "chunks/old.js"]), commit=LIVE)
        stored = {}
        if pages:
            b1["pages"] = ["index.html", "team/[team].html", "spline.png", "_headers"]
            stored = {"B1/index.html": page(LIVE, "old home"), "B1/team/[team].html": page(LIVE, "old team"),
                      "B1/spline.png": b"png1", "B1/_headers": b"/*\n"}
        return DictArchive(builds=[b1], files={"B1/_buildManifest.js": LIVE_MANIFEST, "chunks/old.js": b"old"},
                           pages=stored)

    def test_shipped_keeps_the_build_s_pages_and_drops_the_previous_build_s(self):
        archive = self.live_archive()
        ss.stage(archive, self.out, T0)
        ss.shipped(archive, self.out, T0, COMMIT)
        entry = {b["build_id"]: b for b in archive.builds}
        self.assertEqual(sorted(entry["B2"]["pages"]), [".assetsignore", "_headers", "index.html", "spline.png",
                                                       "team/[team].html"])
        self.assertNotIn("pages", entry["B1"])
        self.assertEqual(sorted(archive.page_files), sorted(f"B2/{p}" for p in entry["B2"]["pages"]))
        self.assertEqual(archive.page_files["B2/index.html"], page(COMMIT, "new home"))
        # The new pages are in place before the list names them, and the old ones go after.
        self.assertEqual([k for k, _ in archive.page_log], ["put_files", "remove"])

    def test_step_one_serves_the_live_build_s_pages_with_every_file_under_next_static(self):
        archive = self.live_archive()
        ss.stage(archive, self.out, T0)
        ss.step_one(archive, self.out, self.step, read=None, site=SITE)
        got = tree(self.step)
        self.assertEqual(got["index.html"], page(LIVE, "old home"))
        self.assertEqual(got["team/[team].html"], page(LIVE, "old team"))
        self.assertEqual(got["spline.png"], b"png1")
        self.assertEqual({p for p in got if p.startswith("_next/static/")},
                         {"_next/static/B2/_buildManifest.js", "_next/static/chunks/new.js",
                          "_next/static/B1/_buildManifest.js", "_next/static/chunks/old.js"})
        self.assertNotIn(ss.OWN_LIST, got)

    def test_step_one_replaces_what_an_earlier_step_one_left(self):
        write(self.step, "stale.html", b"left by a ship that failed")
        archive = self.live_archive()
        ss.stage(archive, self.out, T0)
        ss.step_one(archive, self.out, self.step, read=None, site=SITE)
        self.assertNotIn("stale.html", tree(self.step))

    def test_without_the_live_build_s_pages_they_are_read_from_the_site_and_each_read_is_verified(self):
        # The first ship after the archive began keeping pages: the live build has none there.
        asked = []

        def read(url):
            asked.append(url)
            return {f"{SITE}/": (200, {}, page(LIVE, "live home")),
                    f"{SITE}/team/%5Bteam%5D": (200, {}, page(LIVE, "live team"))}[url]
        archive = self.live_archive(pages=False)
        ss.stage(archive, self.out, T0)
        said = []
        with mock.patch.object(ss, "say", said.append):
            ss.step_one(archive, self.out, self.step, read=read, site=SITE)
        got = tree(self.step)
        self.assertEqual(sorted(asked), [f"{SITE}/", f"{SITE}/team/%5Bteam%5D"])
        self.assertEqual(got["index.html"], page(LIVE, "live home"))
        self.assertEqual(got["team/[team].html"], page(LIVE, "live team"))
        self.assertEqual(got["spline.png"], b"png2")  # a file that names no script: this build's
        self.assertIn("_next/static/chunks/new.js", got)
        self.assertEqual(said[-1], f"site_static: step one: build B1 has no pages in the archive, so its 2 pages "
                                   f"were read from {SITE}, each naming its commit {LIVE[:12]}; 0 pages new in this "
                                   "build left out; 3 other files are this build's")

    def test_the_beacon_cloudflare_writes_into_a_served_page_is_taken_out(self):
        # Seen Wed 12-16: with it taken out, the 26 pages read from the site were byte for
        # byte the live build's export.
        exported = page(LIVE, "<body>home</body>").replace(b"</body>", b"<script>x</script></body>")
        beacon = (b'<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/v1" '
                  b'integrity="sha512-a" data-cf-beacon=\'{"token":"t"}\' crossorigin="anonymous"></script>\n')
        served = exported.replace(b"</body>", beacon + b"</body>")
        archive = self.live_archive(pages=False)
        ss.stage(archive, self.out, T0)
        ss.step_one(archive, self.out, self.step, read=lambda url: (200, {}, served), site=SITE)
        self.assertEqual(tree(self.step)["index.html"], exported)

    def seed(self, read, archive=None):
        archive = archive or self.live_archive(pages=False)
        ss.stage(archive, self.out, T0)
        said = []
        with mock.patch.object(ss, "say", said.append):
            ss.step_one(archive, self.out, self.step, read=read, site=SITE)
        return said

    def stops(self, read, archive=None):
        with self.assertRaises(SystemExit) as cm:
            self.seed(read, archive)
        self.assertFalse(os.path.exists(os.path.join(self.step, "index.html")))
        return str(cm.exception)

    def test_a_page_new_in_this_build_is_left_out_of_step_one_by_the_site_s_404(self):
        # records.html is not among the live build's pages (its manifest's sortedPages).
        write(self.out, "records.html", page(COMMIT, "new page"))

        def read(url):
            return (404, {}, b"") if url == f"{SITE}/records" else (200, {}, page(LIVE))
        said = self.seed(read)
        self.assertNotIn("records.html", tree(self.step))
        self.assertIn("1 page new in this build left out (records.html)", said[-1])

    def test_a_404_for_a_page_the_live_build_has_stops_step_one(self):
        """Review 2, F2: a 404 is a page new in this build only when the live build's
        manifest does not name it; otherwise the site is failing or the address is wrong."""
        msg = self.stops(lambda url: (404, {}, b"") if "team" in url else (200, {}, page(LIVE)))
        self.assertIn("/team/%5Bteam%5D answered 404, but the live build has that page (its manifest names "
                      "/team/[team])", msg)

    def test_every_page_answering_404_stops_step_one(self):
        msg = self.stops(lambda url: (404, {}, b""))
        self.assertIn("answered 404, but the live build has that page", msg)

    def test_a_shell_page_answering_404_stops_step_one(self):
        write(self.out, "_shell/team.html", page(COMMIT, "shell"))
        msg = self.stops(lambda url: (404, {}, b"") if "_shell" in url else (200, {}, page(LIVE)))
        self.assertIn("/_shell/team answered 404", msg)

    def test_without_the_live_build_s_manifest_step_one_stops(self):
        archive = self.live_archive(pages=False)
        archive.files["B1/_buildManifest.js"] = b"no list of pages"
        msg = self.stops(lambda url: (200, {}, page(LIVE)), archive)
        self.assertIn("no sortedPages", msg)

    def test_pages_of_two_commits_stop_step_one(self):
        # A mix: the site was mid-roll-out, so a page may name a script the other version lacks.
        msg = self.stops(lambda url: (200, {}, page(LIVE if url == f"{SITE}/" else COMMIT)))
        self.assertIn("name 2 commits", msg)

    def test_a_page_naming_a_script_step_one_lacks_stops_it(self):
        msg = self.stops(lambda url: (200, {}, page(LIVE, '<script src="/_next/static/chunks/gone.js"></script>')))
        self.assertIn("names /_next/static/chunks/gone.js, which step one would not serve", msg)

    def test_after_a_ship_whose_shipped_step_failed_the_served_build_s_pages_are_used(self):
        """Review 2, F3: step two put build S live, then `shipped` failed, so the archive's
        last shipped build is still B1, with no pages, and S is a staged entry. Every page
        the site serves names S's commit; those pages come from the version in service and
        name only S's files, which are carried (a staged build is retained), so step one
        serves them and says so, and the next ship goes on."""
        served = "5e7ed" + "0" * 35
        archive = self.live_archive(pages=False)
        archive.builds.append(build("S", T0 - timedelta(hours=1), None, ["S/_buildManifest.js", "chunks/s.js"]))
        archive.files.update({"S/_buildManifest.js": b"ms", "chunks/s.js": b"s"})
        body = page(served, '<script src="/_next/static/chunks/s.js"></script>')
        said = self.seed(lambda url: (200, {}, body), archive)
        self.assertEqual(tree(self.step)["index.html"], body)
        self.assertTrue(any(f"the site serves commit {served[:12]}, not {LIVE[:12]}" in s for s in said), said)

    def test_a_read_page_answering_otherwise_stops_step_one(self):
        archive = self.live_archive(pages=False)
        ss.stage(archive, self.out, T0)
        with self.assertRaises(SystemExit) as cm:
            ss.step_one(archive, self.out, self.step, read=lambda url: (503, {}, b""), site=SITE)
        self.assertIn("answered 503", str(cm.exception))

    def test_with_no_shipped_build_step_one_stops_naming_why(self):
        archive = DictArchive(builds=[])
        ss.stage(archive, self.out, T0)
        with self.assertRaises(SystemExit) as cm:
            ss.step_one(archive, self.out, self.step, read=None, site=SITE)
        self.assertIn("no shipped build", str(cm.exception))

    def test_staging_a_build_id_already_shipped_keeps_its_entry(self):
        # Review 2, M2: replacing the entry would drop its commit and pages, sending the next
        # ship to read pages from the site with nothing to check them against.
        archive = self.live_archive()
        again = make_out(os.path.join(self.tmp.name, "again"), "B1", {"chunks/new.js": b"new"})
        ss.stage(archive, again, T0)
        entry = next(b for b in archive.builds if b["build_id"] == "B1")
        self.assertEqual((entry["commit"], entry["shipped_at"]), (LIVE, iso(T0 - DAY)))
        self.assertIn("pages", entry)
        self.assertIn("chunks/new.js", entry["files"])

    def test_copy_copies_the_pages_too(self):
        src, dst = self.live_archive(), DictArchive(builds=None)
        ss.copy(src, dst)
        self.assertEqual(dst.page_files, src.page_files)

    def test_the_address_of_each_page(self):
        self.assertEqual(ss.page_address("index.html"), "/")
        self.assertEqual(ss.page_address("blog/epa.html"), "/blog/epa")
        self.assertEqual(ss.page_address("team/[team]/[year].html"), "/team/%5Bteam%5D/%5Byear%5D")

    def test_every_version_in_service_has_every_file_the_html_of_another_names(self):
        """The invariant, played over the three versions of one ship: the version before
        step one (V0), step one (V1) and step two (V2). During step one's roll-out V0 and V1
        serve; during step two's, V1 and V2."""
        archive = self.live_archive()
        v0_html = {p: archive.page_files[f"B1/{p}"] for p in archive.builds[0]["pages"]}
        v0_static = {"B1/_buildManifest.js", "chunks/old.js"}
        ss.stage(archive, self.out, T0)
        ss.step_one(archive, self.out, self.step, read=None, site=SITE)
        v1 = tree(self.step)
        v2 = tree(self.out)
        names = {"B1": v0_static, "B2": {"B2/_buildManifest.js", "chunks/new.js"}}  # what a build's HTML names

        def html_builds(files):
            return {"B1" if LIVE.encode() in body else "B2" for p, body in files.items() if p.endswith(".html")}

        def static(files):
            return {p[len("_next/static/"):] for p in files if p.startswith("_next/static/")}
        versions = {"V0": ({"B1"}, v0_static), "V1": (html_builds(v1), static(v1)),
                    "V2": (html_builds(v2), static(v2))}
        self.assertEqual(versions["V1"][0], {"B1"})
        self.assertEqual(html_builds(v0_html), {"B1"})
        for a, b in (("V0", "V1"), ("V1", "V0"), ("V1", "V2"), ("V2", "V1")):
            for bid in versions[a][0]:
                self.assertLessEqual(names[bid], versions[b][1], f"HTML of {a} names a file {b} lacks")


class FirstBuild(unittest.TestCase):
    """A new archive is started by one deliberate step, `init`; nothing else creates a list."""

    def test_init_writes_an_empty_list_into_a_new_archive(self):
        archive = DictArchive(builds=None)
        ss.init(archive)
        self.assertEqual(archive.builds, [])
        self.assertEqual(archive.log, [("write_builds", [])])

    def test_init_refuses_an_archive_holding_a_list_or_any_build_file(self):
        for archive in (DictArchive(builds=[]), DictArchive(builds=[build("B1", T0, T0, ["a.js"])]),
                        DictArchive(builds=None, files={"a.js": b"a"})):
            with self.assertRaises(SystemExit) as cm:
                ss.init(archive)
            self.assertIn(archive.where, str(cm.exception))
            self.assertEqual(archive.log, [])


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

    def test_an_absent_builds_json_stops_the_read_naming_the_archive(self):
        run, _ = self.runner([(["gcloud", "storage", "cat"],
                               (1, "", "ERROR: (gcloud.storage.cat) The following URLs matched no objects"))])
        archive = ss.GcsArchive("gs://b/site-builds", run)
        with self.assertRaises(SystemExit) as cm:
            archive.read_builds()
        self.assertIn("gs://b/site-builds has no builds.json", str(cm.exception))
        self.assertIsNone(archive.read_builds(missing_ok=True))

    def test_another_read_failure_stops(self):
        run, _ = self.runner([(["gcloud", "storage", "cat"], (1, "", "ERROR: permission denied"))])
        with self.assertRaises(SystemExit) as cm:
            ss.GcsArchive("gs://b/site-builds", run).read_builds(missing_ok=True)
        self.assertIn("permission denied", str(cm.exception))

    def test_an_unparseable_list_stops(self):
        run, _ = self.runner([(["gcloud", "storage", "cat"], (0, "{not json", ""))])
        with self.assertRaises(SystemExit) as cm:
            ss.GcsArchive("gs://b/site-builds", run).read_builds()
        self.assertIn("not readable JSON", str(cm.exception))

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
        ss.init(self.archive)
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

    def test_the_last_shipped_build_s_pages_are_kept_and_read_back_with_bracketed_names(self):
        out1 = self.out("one", "B1", {"chunks/a.js": b"a"})
        write(out1, "team/[team].html", b"t1")
        ss.init(self.archive)
        ss.stage(self.archive, out1, T0)
        ss.shipped(self.archive, out1, T0, COMMIT)
        self.assertEqual(self.archive.pages().list_files(), {"B1/index.html", "B1/team/[team].html", "B1/.assetsignore"})
        out2 = self.out("two", "B2", {"chunks/b.js": b"b"})
        ss.stage(self.archive, out2, T0 + DAY)
        step = os.path.join(self.tmp.name, "step")
        ss.step_one(self.archive, out2, step, read=None, site=SITE)
        self.assertEqual(tree(step)["team/[team].html"], b"t1")
        ss.shipped(self.archive, out2, T0 + DAY, COMMIT)
        self.assertEqual({p.split("/")[0] for p in self.archive.pages().list_files()}, {"B2"})
        self.assertFalse([k for k in self.gcloud.objects if "[" in k])


import contextlib  # noqa: E402
import io  # noqa: E402
from unittest import mock  # noqa: E402

import urllib.error  # noqa: E402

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
            ss.init(archive)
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

    def test_the_last_shipped_build_s_pages_are_kept_and_read_back_in_the_private_bucket(self):
        model = fakes.CloudflareModel(buckets=["statbotics-private"])
        archive = r2_archive(model)
        out1 = self.out("one", "B1", {"chunks/a.js": b"a"})
        write(out1, "team/[team].html", b"t1")
        ss.init(archive)
        ss.stage(archive, out1, T0)
        ss.shipped(archive, out1, T0, COMMIT)
        self.assertIn("site-builds/pages/B1/team/%5Bteam%5D.html", model.buckets["statbotics-private"])
        out2 = self.out("two", "B2", {"chunks/b.js": b"b"})
        ss.stage(archive, out2, T0 + DAY)
        step = os.path.join(self.tmp.name, "step")
        ss.step_one(archive, out2, step, read=None, site=SITE)
        self.assertEqual(tree(step)["team/[team].html"], b"t1")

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
        # A destination with no list yet is expected: that is the first copy into a new archive.
        src = DictArchive(builds=[build("B1", T0, T0, ["a.js", "b.js"])], files={"a.js": b"a", "b.js": b"b"})
        dst = DictArchive(builds=None, files={"a.js": b"a"})
        ss.copy(src, dst)
        self.assertEqual(dst.log[-1][0], "write_builds")
        self.assertEqual([k for k, _ in dst.log], ["put_files", "write_builds"])
        self.assertEqual(dict(dst.log)["put_files"], ["b.js"])
        self.assertEqual(dst.files, src.files)
        self.assertEqual(dst.builds, src.builds)
        dst.log.clear()
        ss.copy(src, dst)
        self.assertEqual(dst.log, [])

    def test_copy_from_an_archive_without_its_list_copies_nothing(self):
        src = DictArchive(builds=None, files={"a.js": b"a"})
        dst = DictArchive(builds=[build("B1", T0, T0, ["b.js"])], files={"b.js": b"b"})
        with self.assertRaises(SystemExit):
            ss.copy(src, dst)
        self.assertEqual(dst.log, [])

    def test_copy_from_google_to_the_private_bucket(self):
        gcloud = FakeGcloud()
        google = ss.GcsArchive("gs://b/site-builds", gcloud)
        out = self.out("o", "B1", {BRACKETED: b"y", "chunks/a.js": b"a"})
        ss.init(google)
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

    def test_open_archive_passes_the_interface_address_to_the_r2_client(self):
        made = []

        def from_environment(bucket, api):
            made.append((bucket, api))
            return r2_api.R2Api(bucket, "t", "a", api=api)
        with mock.patch.object(r2_api, "from_environment", from_environment):
            ss.open_archive("r2://statbotics-private/site-builds", api="http://127.0.0.1:1/client/v4")
        self.assertEqual(made, [("statbotics-private", "http://127.0.0.1:1/client/v4")])

    def test_open_archive_takes_gs_and_r2_addresses_only(self):
        self.assertIsInstance(ss.open_archive("gs://b/site-builds"), ss.GcsArchive)
        self.assertIsInstance(r2_archive(fakes.CloudflareModel()), ss.R2Archive)
        with self.assertRaises(SystemExit):
            ss.open_archive("https://example/site-builds")


ADDRESS = "r2://statbotics-private/site-builds"
OBJECTS = "/client/v4/accounts/a/r2/buckets/statbotics-private/objects/"


class R2ListRead(unittest.TestCase):
    """Each way reading builds.json from the R2 archive can fail is an error of its own,
    never an empty list (r2_api and the archive real, Cloudflare's interface faked)."""

    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=["statbotics-private"])

    def stored(self, data):
        self.model.buckets["statbotics-private"]["site-builds/builds.json"] = (data, "application/json")

    def refused(self, archive=None):
        archive = archive or r2_archive(self.model)
        self.waits = []
        archive.r2.sleep = self.waits.append  # r2_api's waits between tries, not real
        archive.r2.say = self.waits.append
        with self.assertRaises(SystemExit) as cm:
            archive.read_builds()
        return str(cm.exception)

    def test_a_stored_empty_list_is_read_as_no_builds(self):
        self.stored(b"[]")
        self.assertEqual(r2_archive(self.model).read_builds(), [])

    def test_an_absent_list_names_the_archive_the_file_and_what_to_check(self):
        self.model.buckets["statbotics-private"]["site-builds/files/a.js"] = (b"a", "text/javascript")
        msg = self.refused()
        self.assertIn(f"{ADDRESS} has no builds.json", msg)
        for what in ("SITE_ARCHIVE", "bucket", "credential", "DEPLOY.md"):
            self.assertIn(what, msg)
        self.assertIsNone(r2_archive(self.model).read_builds(missing_ok=True))

    def test_an_absent_bucket_is_named_as_such(self):
        self.model.buckets.clear()
        msg = self.refused()
        self.assertIn("10006", msg)
        self.assertIn("SITE_ARCHIVE", msg)
        with self.assertRaises(SystemExit):
            r2_archive(self.model).read_builds(missing_ok=True)

    def test_a_refused_read_names_the_token(self):
        self.model.fail[("GET", OBJECTS)] = 403
        msg = self.refused()
        self.assertIn("HTTP 403", msg)
        self.assertIn(r2_api.TOKEN_VAR, msg)

    def test_a_fault_at_cloudflare_says_so(self):
        self.model.fail[("GET", OBJECTS)] = 503
        msg = self.refused()
        self.assertIn("HTTP 503", msg)
        self.assertIn("fault at Cloudflare", msg)
        # Tried again before it is judged: a passing fault does not stop the ship.
        self.assertEqual([w for w in self.waits if isinstance(w, str)],
                         [f"r2_api: GET answered 503; try {n} of {r2_api.TRIES}" for n in range(2, r2_api.TRIES + 1)])
        self.assertEqual(len(self.model.requests), r2_api.TRIES)

    def test_a_network_fault_says_cloudflare_could_not_be_reached(self):
        def unreachable(req, timeout=None):
            raise urllib.error.URLError("Name or service not known")
        archive = ss.R2Archive(r2_api.R2Api("statbotics-private", "t", "a", opener=unreachable), "site-builds")
        msg = self.refused(archive)
        self.assertIn("could not reach Cloudflare", msg)
        self.assertIn("Name or service not known", msg)

    def test_an_unparseable_or_wrong_shaped_list_says_so(self):
        self.stored(b"[{")
        self.assertIn("not readable JSON", self.refused())
        self.stored(b'{"builds": []}')
        self.assertIn("not a list", self.refused())


if __name__ == "__main__":
    unittest.main()
