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

    site_static.py check   --archive A [--write-also B]           # read each list; the ship's first read
    site_static.py stage   --archive A [--write-also B] <out_dir>                # before the upload
    site_static.py shipped --archive A [--write-also B] --commit HEX <out_dir>   # after it
    site_static.py copy    --from A --to B      # every file B lacks, then builds.json; safe to rerun
    site_static.py list    --archive A          # `id commit live_at` per retained build, oldest first
    site_static.py init    --archive A          # start a new archive: an empty builds.json

Retained builds are read from `--archive` only; `--write-also` (empty for none) receives the
same build files and `builds.json` entry (F12.5's ships that write both archives).

An archive that has recorded a build always holds `builds.json`, so every command that
reads an archive's list fails when it is absent, naming the archive, and a step reads every
list it needs before it writes anything. Only `init` starts a list, in an archive holding no
list and no build file; `copy` expects its destination to have no list on a first copy.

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
import urllib.error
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


# --------------------------------- the list ----------------------------------

def missing_list(where):
    """The error for an archive without builds.json, which only a new archive lacks."""
    return (f"site_static: the build archive {where} has no builds.json, its list of builds. An archive "
            "that has recorded a build always holds one, so the file was deleted or the address or "
            "credential is wrong: check the SITE_ARCHIVE setting in ship.env (the bucket and the prefix), "
            "that the bucket still holds builds.json, and that the credential can read it. Nothing was "
            "written. To restore the list from the other archive, or to start a new archive, see DEPLOY.md "
            "section 10, \"An archive without its list\".")


def parse_builds(where, data):
    try:
        builds = json.loads(data)
    except ValueError as e:
        sys.exit(f"site_static: {where}/builds.json is not readable JSON ({e}); nothing was written")
    if not isinstance(builds, list):
        sys.exit(f"site_static: {where}/builds.json holds a {type(builds).__name__}, not a list of builds; "
                 "nothing was written")
    return builds


# ------------------------------------ steps ----------------------------------

def _archive_own(archive, earlier, out_dir, build_id, own, now):
    """Put the build's files the archive lacks, and record the build as staged in it."""
    missing = sorted(set(own) - archive.list_files())
    if missing:
        archive.put_files(static_dir(out_dir), missing)
    builds = [b for b in earlier if b["build_id"] != build_id]
    builds.append({"build_id": build_id, "staged_at": iso(now), "shipped_at": None, "files": own})
    archive.write_builds(builds)
    return builds, missing


def check(archives):
    """Read each archive's list: the ship's first step, before anything is built or written."""
    for a in archives:
        say(f"site_static: {a.where} holds {len(a.read_builds())} build(s)")


def stage(archive, out_dir, now, also=()):
    """List the new build's own files, archive those each archive lacks, record the build
    as staged, then copy into the export every retained build's files it lacks (read from
    the first archive only). Every archive's list is read before anything is written."""
    build_id, own = own_files(out_dir)
    lists = [a.read_builds() for a in (archive, *also)]
    with open(os.path.join(out_dir, OWN_LIST), "w") as f:
        json.dump({"build_id": build_id, "files": own}, f)
    _keep_off_site(out_dir)

    builds, missing = _archive_own(archive, lists[0], out_dir, build_id, own, now)
    for other, earlier in zip(also, lists[1:]):
        _archive_own(other, earlier, out_dir, build_id, own, now)

    carry = sorted(files_to_carry(builds, own, now))
    if carry:
        archive.get_files(carry, static_dir(out_dir))
    say(f"site_static: build {build_id} staged, {len(own)} own files ({len(missing)} newly archived), "
        f"{len(carry)} carried from {len(retained(builds, now)) - 1} earlier build(s)"
        + (f"; also written to {len(also)} other archive(s)" if also else ""))


def _mark_shipped(archive, builds, build_id, now, commit):
    """Mark the build (present in builds, as `shipped` checked) shipped in this archive."""
    entry = next(b for b in builds if b["build_id"] == build_id)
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
    archives = [archive, *also]
    lists = [a.read_builds() for a in archives]
    for a, builds in zip(archives, lists):
        if not any(b["build_id"] == build_id for b in builds):
            sys.exit(f"site_static: build {build_id} is not in {a.where}; run `stage` before `shipped`")
    keep, drop = _mark_shipped(archive, lists[0], build_id, now, commit)
    for other, builds in zip(also, lists[1:]):
        _mark_shipped(other, builds, build_id, now, commit)
    say(f"site_static: build {build_id} shipped (commit {commit[:12]}); {len(keep)} build(s) retained, "
        f"{len(drop)} file(s) dropped")


def copy(src, dst):
    """Copy every file dst lacks from src, then src's builds.json; a second run changes nothing.
    src must hold its list; dst holds none on the first copy into a new archive."""
    builds = src.read_builds()
    present = dst.read_builds(missing_ok=True)
    missing = sorted(src.list_files() - dst.list_files())
    if missing:
        with tempfile.TemporaryDirectory() as tmp:
            src.get_files(missing, tmp)
            dst.put_files(tmp, missing)
    same = present == builds
    if not same:
        dst.write_builds(builds)
    say(f"site_static: copied {len(missing)} file(s); builds.json {'unchanged' if same else 'written'} "
        f"({len(builds)} build(s))")


def list_builds(archive):
    """`id commit live_at` per build, in builds.json's order (oldest first); `-` where the
    entry predates the field."""
    for b in archive.read_builds():
        print(f"{b['build_id']} {b.get('commit') or '-'} {b.get('live_at') or '-'}")


def init(archive):
    """Start a new archive: write an empty builds.json. Refuses an archive that holds a list,
    or build files without one (an archive that lost its list, not a new one)."""
    if archive.read_builds(missing_ok=True) is not None:
        sys.exit(f"site_static: {archive.where} already holds builds.json; `init` only starts a new archive")
    files = archive.list_files()
    if files:
        sys.exit(f"site_static: {archive.where} holds {len(files)} build file(s) but no builds.json: it lost "
                 "its list and is not new; restore the list instead (DEPLOY.md section 10, "
                 "\"An archive without its list\")")
    archive.write_builds([])
    say(f"site_static: started a new archive at {archive.where} (an empty builds.json)")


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
        self.url = self.where = url.rstrip("/")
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

    def read_builds(self, missing_ok=False):
        """The list of builds; an absent builds.json fails unless missing_ok, then None."""
        code, out, err = self._run(["gcloud", "storage", "cat", f"{self.url}/builds.json"])
        if code != 0:
            if not _absent(err):
                sys.exit(f"site_static: reading {self.url}/builds.json failed: {err.strip()}")
            if missing_ok:
                return None
            sys.exit(missing_list(self.url))
        return parse_builds(self.url, out)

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
        self.where = f"r2://{r2.bucket}/{self.prefix}"

    def _key(self, path):
        return f"{self.prefix}/files/{encode(path)}"

    def read_builds(self, missing_ok=False):
        """The list of builds; an absent builds.json fails unless missing_ok, then None.
        Every other failed read fails, saying which kind it was."""
        failed = f"site_static: reading {self.where}/builds.json failed: "
        try:
            data = self.r2.get(f"{self.prefix}/builds.json")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                why = (f"Cloudflare refused it (HTTP {e.code}); check that the token in {r2_api.TOKEN_VAR} "
                       f"may read the bucket {self.r2.bucket}")
            elif e.code >= 500:
                why = f"a fault at Cloudflare (HTTP {e.code}); run the command again later"
            else:
                why = f"Cloudflare answered HTTP {e.code}"
            sys.exit(failed + why + "; nothing was written")
        except r2_api.R2Error as e:
            sys.exit(failed + f"{e}; check that the SITE_ARCHIVE setting in ship.env names the right bucket; "
                     "nothing was written")
        except (urllib.error.URLError, OSError) as e:
            sys.exit(failed + f"could not reach Cloudflare ({getattr(e, 'reason', e)}); run the command "
                     "again; nothing was written")
        if data is None:
            if missing_ok:
                return None
            sys.exit(missing_list(self.where))
        return parse_builds(self.where, data)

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


def open_archive(url, r2_factory=None, api=r2_api.API):
    """`gs://BUCKET/PREFIX` (gcloud storage) or `r2://BUCKET/PREFIX` (r2_api.R2Api, from the
    environment's token at Cloudflare's interface `api` unless r2_factory gives the client)."""
    m = ARCHIVE_URL.match(url or "")
    if not m:
        sys.exit(f"site_static: an archive is gs://BUCKET/PREFIX or r2://BUCKET/PREFIX, not {url!r}")
    if m.group(1) == "gs":
        return GcsArchive(url)
    r2 = r2_factory(m.group(2)) if r2_factory else r2_api.from_environment(m.group(2), api)
    return R2Archive(r2, m.group(3))


COMMIT = re.compile(r"^[0-9a-f]{40}$")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default=r2_api.API, help=argparse.SUPPRESS)  # tests point it at a local fake
    sub = ap.add_subparsers(dest="step", required=True)
    for name in ("check", "stage", "shipped"):
        p = sub.add_parser(name)
        if name != "check":
            p.add_argument("out_dir")
        p.add_argument("--archive", required=True)
        p.add_argument("--write-also", default="", help="a second archive to write; empty for none")
    sub.choices["shipped"].add_argument("--commit", required=True)
    c = sub.add_parser("copy")
    c.add_argument("--from", dest="src", required=True)
    c.add_argument("--to", dest="dst", required=True)
    for name in ("list", "init"):
        sub.add_parser(name).add_argument("--archive", required=True)
    a = ap.parse_args(argv)
    if a.step == "shipped" and not COMMIT.match(a.commit):
        sys.exit(f"site_static: --commit is the 40-hex commit shipped, not {a.commit!r}")

    def opened(url):
        return open_archive(url, api=a.api)
    if a.step == "copy":
        return copy(opened(a.src), opened(a.dst))
    if a.step == "list":
        return list_builds(opened(a.archive))
    if a.step == "init":
        return init(opened(a.archive))
    archive = opened(a.archive)
    also = [opened(a.write_also)] if a.write_also else []
    if a.step == "check":
        return check([archive, *also])
    now = datetime.now(timezone.utc)
    if a.step == "stage":
        stage(archive, a.out_dir, now, also)
    else:
        shipped(archive, a.out_dir, now, a.commit, also)


if __name__ == "__main__":
    main()
