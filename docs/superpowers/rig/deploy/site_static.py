#!/usr/bin/env python3
"""Carried build files: earlier builds' `_next/static/` files uploaded again beside a new build's.

A browser may keep a build's HTML for 4 hours, and a tab may stay open for days; both
load that build's script files by name. Each ship therefore archives its own files and
uploads every retained build's files with the new export.

An archive is `gs://BUCKET/site-builds` (Google's storage, through `gcloud storage`) or
`r2://BUCKET/site-builds` (an R2 bucket, through r2_api.py with the Cloudflare token). It
holds `files/{encoded path}` and `builds.json`, a list of
`{"build_id", "staged_at", "shipped_at" (null until confirmed live), "files": [path, ...]}`;
`shipped` adds `"commit"` (40 hex) and `"live_at"` (equal to `shipped_at`) to the build's entry.
`builds.json` keeps the real paths under `_next/static`; each object's name is its path
percent-encoded (`[team]` becomes `%5Bteam%5D`), because `gcloud storage` reads `[`, `]`,
`*` and `?` in any path, local or `gs://`, as wildcards, and the export's page chunks are
named `[team]`, `[event_id]` and so on. No gcloud command line ever holds a real path. Both
kinds of archive use the same names, so a copy between them keeps every name.

Retained builds: the latest shipped build, every shipped build whose next shipped build
shipped less than 7 days ago, and a staged build (shipped_at null) until 7 days after
the first build after it shipped. A staged build may have gone live although `shipped`
then failed, so it is carried as long as a shipped build would be.

    site_static.py stage   --archive A [--write-also B] <out_dir>                # before the upload
    site_static.py shipped --archive A [--write-also B] --commit HEX <out_dir>   # after it
    site_static.py copy    --from A --to B      # every file B lacks, then builds.json; safe to rerun
    site_static.py list    --archive A          # `id commit live_at` per retained build, oldest first

Retained builds are read from `--archive` only; `--write-also` (empty for none) receives the
same build files and `builds.json` entry (F12.5's ships that write both archives).

Stdlib only, plus the `gcloud storage` command for a `gs://` archive.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import r2_api

KEEP_S = 7 * 86400
OWN_LIST = ".own-static.json"  # the build's id and own files, written into the export by `stage`
ASSETS_IGNORE = ".assetsignore"  # names wrangler leaves out of the upload
CHUNK = 100  # paths per gcloud command


def say(msg):
    print(msg, flush=True)


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


# ------------------------------- pure functions ------------------------------

def retained(builds, now, keep_s=KEEP_S):
    """The builds whose files are carried, in their archive order."""
    shipped = sorted((b for b in builds if b.get("shipped_at")), key=lambda b: parse_time(b["shipped_at"]))
    keep = set()
    for i, b in enumerate(shipped):
        if i == len(shipped) - 1:
            keep.add(id(b))
        elif (now - parse_time(shipped[i + 1]["shipped_at"])).total_seconds() < keep_s:
            keep.add(id(b))
    for i, b in enumerate(builds):
        if b.get("shipped_at"):
            continue
        later = [parse_time(x["shipped_at"]) for x in builds[i + 1:] if x.get("shipped_at")]
        if not later or (now - min(later)).total_seconds() < keep_s:
            keep.add(id(b))
    return [b for b in builds if id(b) in keep]


def _listed(builds):
    return {p for b in builds for p in b["files"]}


def files_to_carry(builds, own, now, keep_s=KEEP_S):
    """Files of retained builds that the new export lacks."""
    return _listed(retained(builds, now, keep_s)) - set(own)


def files_to_drop(builds, archive_files, now, keep_s=KEEP_S):
    """Archived files no retained build lists."""
    return set(archive_files) - _listed(retained(builds, now, keep_s))


# ---------------------------------- the export -------------------------------

def static_dir(out_dir):
    return os.path.join(out_dir, "_next", "static")


def own_files(out_dir):
    """(build id, sorted paths under _next/static) of the export in out_dir."""
    root = static_dir(out_dir)
    paths, build_id = [], None
    for dirpath, _, names in os.walk(root):
        for n in names:
            rel = os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/")
            paths.append(rel)
            if n == "_buildManifest.js" and rel.count("/") == 1:
                build_id = rel.split("/")[0]
    if build_id is None:
        sys.exit(f"site_static: no _next/static/<build id>/_buildManifest.js under {out_dir}")
    return build_id, sorted(paths)


def _keep_off_site(out_dir):
    path = os.path.join(out_dir, ASSETS_IGNORE)
    lines = []
    if os.path.exists(path):
        with open(path) as f:
            lines = f.read().split("\n")
    if OWN_LIST not in lines:
        with open(path, "a") as f:
            f.write(("\n" if lines and lines[-1] else "") + OWN_LIST + "\n")


# ------------------------------------ steps ----------------------------------

def _archive_own(archive, out_dir, build_id, own, now):
    """Put the build's files the archive lacks, and record the build as staged in it."""
    missing = sorted(set(own) - archive.list_files())
    if missing:
        archive.put_files(static_dir(out_dir), missing)
    builds = [b for b in archive.read_builds() if b["build_id"] != build_id]
    builds.append({"build_id": build_id, "staged_at": iso(now), "shipped_at": None, "files": own})
    archive.write_builds(builds)
    return builds, missing


def stage(archive, out_dir, now, also=()):
    """List the new build's own files, archive those each archive lacks, record the build
    as staged, then copy into the export every retained build's files it lacks (read from
    the first archive only)."""
    build_id, own = own_files(out_dir)
    with open(os.path.join(out_dir, OWN_LIST), "w") as f:
        json.dump({"build_id": build_id, "files": own}, f)
    _keep_off_site(out_dir)

    builds, missing = _archive_own(archive, out_dir, build_id, own, now)
    for other in also:
        _archive_own(other, out_dir, build_id, own, now)

    carry = sorted(files_to_carry(builds, own, now))
    if carry:
        archive.get_files(carry, static_dir(out_dir))
    say(f"site_static: build {build_id} staged, {len(own)} own files ({len(missing)} newly archived), "
        f"{len(carry)} carried from {len(retained(builds, now)) - 1} earlier build(s)"
        + (f"; also written to {len(also)} other archive(s)" if also else ""))


def _mark_shipped(archive, build_id, now, commit):
    builds = archive.read_builds()
    entry = next((b for b in builds if b["build_id"] == build_id), None)
    if entry is None:
        sys.exit(f"site_static: build {build_id} is not in the archive; run `stage` before `shipped`")
    entry["shipped_at"] = entry["live_at"] = iso(now)
    entry["commit"] = commit
    keep = retained(builds, now)
    archive.write_builds(keep)
    drop = sorted(files_to_drop(keep, archive.list_files(), now))
    if drop:
        archive.remove(drop)
    return keep, drop


def shipped(archive, out_dir, now, commit, also=()):
    """Mark the staged build shipped with its commit and live time in each archive; drop
    builds no longer retained and files none lists."""
    path = os.path.join(out_dir, OWN_LIST)
    if not os.path.exists(path):
        sys.exit(f"site_static: {OWN_LIST} not found in {out_dir}; run `stage` before `shipped`")
    with open(path) as f:
        build_id = json.load(f)["build_id"]
    keep, drop = _mark_shipped(archive, build_id, now, commit)
    for other in also:
        _mark_shipped(other, build_id, now, commit)
    say(f"site_static: build {build_id} shipped (commit {commit[:12]}); {len(keep)} build(s) retained, "
        f"{len(drop)} file(s) dropped")


def copy(src, dst):
    """Copy every file dst lacks from src, then src's builds.json; a second run changes nothing."""
    missing = sorted(src.list_files() - dst.list_files())
    if missing:
        with tempfile.TemporaryDirectory() as tmp:
            src.get_files(missing, tmp)
            dst.put_files(tmp, missing)
    builds = src.read_builds()
    same = dst.read_builds() == builds
    if not same:
        dst.write_builds(builds)
    say(f"site_static: copied {len(missing)} file(s); builds.json {'unchanged' if same else 'written'} "
        f"({len(builds)} build(s))")


def list_builds(archive):
    """`id commit live_at` per build, in builds.json's order (oldest first); `-` where the
    entry predates the field."""
    for b in archive.read_builds():
        print(f"{b['build_id']} {b.get('commit') or '-'} {b.get('live_at') or '-'}")


# ----------------------------- the archive in Google -------------------------

def run_command(args, stdin_text=None):
    r = subprocess.run(args, input=stdin_text, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def _absent(stderr):
    return "matched no objects" in stderr or "No URLs matched" in stderr or "NotFound" in stderr


WILDCARDS = set("[]*?")


def encode(path):
    """The archive object name of a path under _next/static: free of gcloud's wildcards."""
    return urllib.parse.quote(path, safe="/")


def decode(name):
    return urllib.parse.unquote(name)


def _by_folder(paths):
    groups = {}
    for p in sorted(paths):
        groups.setdefault(os.path.dirname(p), []).append(p)
    return groups


class GcsArchive:
    def __init__(self, url, run=run_command):
        self.url = url.rstrip("/")
        self.run = run

    def _run(self, args):
        """Run a gcloud command; refuse one whose arguments hold a wildcard character,
        other than the `**` that lists the archive, since gcloud would match it as a
        pattern rather than read it as a name."""
        for a in args[3:]:
            body = a[:-2] if args[2] == "ls" and a.endswith("**") else a
            if WILDCARDS & set(body):
                sys.exit(f"site_static: refusing a gcloud argument with a wildcard character: {a}")
        return self.run(args)

    def _ok(self, args):
        code, out, err = self._run(args)
        if code != 0:
            sys.exit(f"site_static: {' '.join(args[:3])} failed: {err.strip()}")
        return out

    def read_builds(self):
        code, out, err = self._run(["gcloud", "storage", "cat", f"{self.url}/builds.json"])
        if code != 0:
            if _absent(err):
                return []
            sys.exit(f"site_static: reading builds.json failed: {err.strip()}")
        return json.loads(out)

    def write_builds(self, builds):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(builds, f, indent=1)
            tmp = f.name
        try:
            self._ok(["gcloud", "storage", "cp", tmp, f"{self.url}/builds.json"])
        finally:
            os.unlink(tmp)

    def list_files(self):
        prefix = f"{self.url}/files/"
        code, out, err = self._run(["gcloud", "storage", "ls", f"{prefix}**"])
        if code != 0:
            if _absent(err):
                return set()
            sys.exit(f"site_static: listing the archive failed: {err.strip()}")
        return {decode(line[len(prefix):]) for line in out.splitlines() if line.startswith(prefix)}

    def put_files(self, local_static, paths):
        """Copy the files into a temporary tree under their encoded names, then send the
        tree to `files/` with one `rsync -r` (adds and replaces, never deletes)."""
        with tempfile.TemporaryDirectory() as tmp:
            tree = os.path.join(tmp, "files")
            for p in paths:
                dst = os.path.join(tree, encode(p))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(local_static, p), dst)
            self._ok(["gcloud", "storage", "rsync", "-r", tree, f"{self.url}/files"])

    def get_files(self, paths, local_static):
        """Copy the objects into a temporary tree of encoded folder names, then move each
        file to its real path under local_static."""
        with tempfile.TemporaryDirectory() as tmp:
            for folder, group in _by_folder(paths).items():
                stage_dir = os.path.join(tmp, encode(folder)) if folder else tmp
                os.makedirs(stage_dir, exist_ok=True)
                for i in range(0, len(group), CHUNK):
                    srcs = [f"{self.url}/files/{encode(p)}" for p in group[i:i + CHUNK]]
                    self._ok(["gcloud", "storage", "cp", *srcs, stage_dir.rstrip("/") + "/"])
                for p in group:
                    dst = os.path.join(local_static, p)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.move(os.path.join(stage_dir, os.path.basename(encode(p))), dst)

    def remove(self, paths):
        names = [f"{self.url}/files/{encode(p)}" for p in sorted(paths)]
        for i in range(0, len(names), CHUNK):
            self._ok(["gcloud", "storage", "rm", *names[i:i + CHUNK]])


# ------------------------------ the archive in R2 -------------------------------

class R2Archive:
    """The archive under a prefix of an R2 bucket, through Cloudflare's object interface."""

    WORKERS = 8

    def __init__(self, r2, prefix):
        self.r2 = r2
        self.prefix = prefix.strip("/")

    def _key(self, path):
        return f"{self.prefix}/files/{encode(path)}"

    def read_builds(self):
        data = self.r2.get(f"{self.prefix}/builds.json")
        return [] if data is None else json.loads(data)

    def write_builds(self, builds):
        self.r2.put(f"{self.prefix}/builds.json", json.dumps(builds, indent=1).encode())

    def list_files(self):
        start = f"{self.prefix}/files/"
        return {decode(k[len(start):]) for k in self.r2.list(start)}

    def put_files(self, local_static, paths):
        items = []
        for p in sorted(paths):
            with open(os.path.join(local_static, p), "rb") as f:
                items.append((self._key(p), f.read()))
        self.r2.put_many(items, workers=self.WORKERS)

    def get_files(self, paths, local_static):
        def fetch(p):
            data = self.r2.get(self._key(p))
            if data is None:
                sys.exit(f"site_static: {p} is listed but not in the archive")
            dst = os.path.join(local_static, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
        with ThreadPoolExecutor(max_workers=self.WORKERS) as pool:
            for _ in pool.map(fetch, sorted(paths)):
                pass

    def remove(self, paths):
        for p in sorted(paths):
            self.r2.delete(self._key(p))


ARCHIVE_URL = re.compile(r"^(gs|r2)://([a-z0-9][a-z0-9._-]*)/(.+)$")


def open_archive(url, r2_factory=r2_api.from_environment):
    """`gs://BUCKET/PREFIX` (gcloud storage) or `r2://BUCKET/PREFIX` (r2_api.R2Api)."""
    m = ARCHIVE_URL.match(url or "")
    if not m:
        sys.exit(f"site_static: an archive is gs://BUCKET/PREFIX or r2://BUCKET/PREFIX, not {url!r}")
    if m.group(1) == "gs":
        return GcsArchive(url)
    return R2Archive(r2_factory(m.group(2)), m.group(3))


COMMIT = re.compile(r"^[0-9a-f]{40}$")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    for name in ("stage", "shipped"):
        p = sub.add_parser(name)
        p.add_argument("out_dir")
        p.add_argument("--archive", required=True)
        p.add_argument("--write-also", default="", help="a second archive to write; empty for none")
    sub.choices["shipped"].add_argument("--commit", required=True)
    c = sub.add_parser("copy")
    c.add_argument("--from", dest="src", required=True)
    c.add_argument("--to", dest="dst", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--archive", required=True)
    a = ap.parse_args(argv)
    if a.step == "shipped" and not COMMIT.match(a.commit):
        sys.exit(f"site_static: --commit is the 40-hex commit shipped, not {a.commit!r}")
    if a.step == "copy":
        return copy(open_archive(a.src), open_archive(a.dst))
    if a.step == "list":
        return list_builds(open_archive(a.archive))
    archive = open_archive(a.archive)
    also = [open_archive(a.write_also)] if a.write_also else []
    now = datetime.now(timezone.utc)
    if a.step == "stage":
        stage(archive, a.out_dir, now, also)
    else:
        shipped(archive, a.out_dir, now, a.commit, also)


if __name__ == "__main__":
    main()
