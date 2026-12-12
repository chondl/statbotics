#!/usr/bin/env python3
"""Carried build files: earlier builds' `_next/static/` files uploaded again beside a new build's.

A browser may keep a build's HTML for 4 hours, and a tab may stay open for days; both
load that build's script files by name. Each ship therefore archives its own files in
Google's storage and uploads every retained build's files with the new export.

The archive (`--archive gs://BUCKET/site-builds`) holds `files/{path under _next/static}`
and `builds.json`, a list of
`{"build_id", "staged_at", "shipped_at" (null until confirmed live), "files": [path, ...]}`.

Retained builds: the latest shipped build, every shipped build whose next shipped build
shipped less than 7 days ago, and a staged build (shipped_at null) only while it is the
newest entry.

    site_static.py stage   --archive A <out_dir>   # before the upload to Cloudflare
    site_static.py shipped --archive A <out_dir>   # after a successful upload

Stdlib only, plus the `gcloud storage` command.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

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
    if builds and not builds[-1].get("shipped_at"):
        keep.add(id(builds[-1]))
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

def stage(archive, out_dir, now):
    """List the new build's own files, archive those the archive lacks, record the build
    as staged, then copy into the export every retained build's files it lacks."""
    build_id, own = own_files(out_dir)
    with open(os.path.join(out_dir, OWN_LIST), "w") as f:
        json.dump({"build_id": build_id, "files": own}, f)
    _keep_off_site(out_dir)

    missing = sorted(set(own) - archive.list_files())
    if missing:
        archive.upload(static_dir(out_dir), missing)
    builds = [b for b in archive.read_builds() if b["build_id"] != build_id]
    builds.append({"build_id": build_id, "staged_at": iso(now), "shipped_at": None, "files": own})
    archive.write_builds(builds)

    carry = sorted(files_to_carry(builds, own, now))
    if carry:
        archive.download(carry, static_dir(out_dir))
    say(f"site_static: build {build_id} staged, {len(own)} own files ({len(missing)} newly archived), "
          f"{len(carry)} carried from {len(retained(builds, now)) - 1} earlier build(s)")


def shipped(archive, out_dir, now):
    """Mark the staged build shipped; drop builds no longer retained and files none lists."""
    try:
        with open(os.path.join(out_dir, OWN_LIST)) as f:
            build_id = json.load(f)["build_id"]
    except FileNotFoundError:
        sys.exit(f"site_static: {OWN_LIST} not found in {out_dir}; run `stage` before `shipped`")
    builds = archive.read_builds()
    entry = next((b for b in builds if b["build_id"] == build_id), None)
    if entry is None:
        sys.exit(f"site_static: build {build_id} is not in the archive; run `stage` before `shipped`")
    entry["shipped_at"] = iso(now)
    keep = retained(builds, now)
    archive.write_builds(keep)
    drop = sorted(files_to_drop(keep, archive.list_files(), now))
    if drop:
        archive.remove(drop)
    say(f"site_static: build {build_id} shipped; {len(keep)} build(s) retained, {len(drop)} file(s) dropped")


# ----------------------------- the archive in Google -------------------------

def run_command(args, stdin_text=None):
    r = subprocess.run(args, input=stdin_text, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def _absent(stderr):
    return "matched no objects" in stderr or "No URLs matched" in stderr or "NotFound" in stderr


def _by_folder(paths):
    groups = {}
    for p in sorted(paths):
        groups.setdefault(os.path.dirname(p), []).append(p)
    return groups


class GcsArchive:
    def __init__(self, url, run=run_command):
        self.url = url.rstrip("/")
        self.run = run

    def _ok(self, args):
        code, out, err = self.run(args)
        if code != 0:
            sys.exit(f"site_static: {' '.join(args[:3])} failed: {err.strip()}")
        return out

    def read_builds(self):
        code, out, err = self.run(["gcloud", "storage", "cat", f"{self.url}/builds.json"])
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
        code, out, err = self.run(["gcloud", "storage", "ls", f"{prefix}**"])
        if code != 0:
            if _absent(err):
                return set()
            sys.exit(f"site_static: listing the archive failed: {err.strip()}")
        return {line[len(prefix):] for line in out.splitlines() if line.startswith(prefix)}

    def upload(self, local_static, paths):
        for folder, group in _by_folder(paths).items():
            dst = f"{self.url}/files/{folder}/" if folder else f"{self.url}/files/"
            for i in range(0, len(group), CHUNK):
                srcs = [os.path.join(local_static, p) for p in group[i:i + CHUNK]]
                self._ok(["gcloud", "storage", "cp", *srcs, dst])

    def download(self, paths, local_static):
        for folder, group in _by_folder(paths).items():
            dst_dir = os.path.join(local_static, folder)
            os.makedirs(dst_dir, exist_ok=True)
            for i in range(0, len(group), CHUNK):
                srcs = [f"{self.url}/files/{p}" for p in group[i:i + CHUNK]]
                self._ok(["gcloud", "storage", "cp", *srcs, dst_dir.rstrip("/") + "/"])

    def remove(self, paths):
        paths = sorted(paths)
        for i in range(0, len(paths), CHUNK):
            self._ok(["gcloud", "storage", "rm", *[f"{self.url}/files/{p}" for p in paths[i:i + CHUNK]]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["stage", "shipped"])
    ap.add_argument("out_dir")
    ap.add_argument("--archive", required=True, help="gs://BUCKET/site-builds")
    a = ap.parse_args(argv)
    archive = GcsArchive(a.archive)
    now = datetime.now(timezone.utc)
    (stage if a.step == "stage" else shipped)(archive, a.out_dir, now)


if __name__ == "__main__":
    main()
