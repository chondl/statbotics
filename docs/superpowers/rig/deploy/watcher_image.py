#!/usr/bin/env python3
"""The match-day watcher's image, built with no Docker daemon and pushed to Cloudflare's
registry (the watcher plan's unit 7; the watcher's design, "Where it runs"), run by
`deploy.sh watcher-image`.

    python3 watcher_image.py --commit SHA --repository NAME [--work DIR]

prints, on its last line, the pushed image's reference with its digest
(`registry.cloudflare.com/<account>/<repository>@sha256:…`).

The image is `backend/Dockerfile.watcher` at the commit `--commit`, never the working tree:
`git archive <commit> backend/` is the build's context, so an image names exactly the code of
one commit (its tag is the commit's first 12 characters). The Dockerfile is read here and only
its own instructions are accepted (`plan`): FROM with `--platform`, WORKDIR, ENV, COPY from the
context, one RUN `pip install --no-cache-dir --target DIR -r FILE` (installed here for the
image's platform with `uv pip install --python-platform`, as a layer at DIR), EXPOSE and
ENTRYPOINT in JSON form. Each COPY and the RUN is one layer, appended to the base with crane,
whose registry password comes from a credential helper that asks wrangler for push
credentials at each push (nothing is written to disk): the way the container measurements of
Wed 2026-12-16 and the watcher plan's unit 1 (backend/watcher_measure/image.py) push theirs.

The repository must be the rehearsal's starter's (`statbotics-watcher-matchday`) or
production's (ship.env's `WATCHER_STARTER`, `make ship`'s watcher-image step); any other name is
refused before anything is built. Needs `crane`, `uv`, `npx` (wrangler), git, and
POPCORNPENGUINS_CLOUDFLARE_API_TOKEN, POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID. Standard library
only."""
import argparse
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
DOCKERFILE = "backend/Dockerfile.watcher"
REGISTRY = "registry.cloudflare.com"
WRANGLER = ["npx", "--yes", "wrangler@4"]


def _production_starter():
    """ship.env's WATCHER_STARTER, the production starter (the watcher-in-production plan, unit 2)."""
    for line in (HERE / "ship.env").read_text().splitlines():
        if line.startswith("WATCHER_STARTER="):
            return line.split("=", 1)[1].strip()
    raise Refused(f"no WATCHER_STARTER in {HERE / 'ship.env'}")


class Refused(Exception):
    """The Dockerfile holds something this build does not do, or a name is not allowed."""


# The two repositories this script pushes to: the rehearsal's starter's (matchday.env's
# MATCHDAY_STARTER) and production's (ship.env's WATCHER_STARTER, every ship's watcher-image
# step), each the repository its starter's container application starts the image from.
REPOSITORIES = ("statbotics-watcher-matchday", _production_starter())
HELPER_NAME = "statbotics-watcher"
HELPER = """#!/usr/bin/env python3
# A docker credential helper: answers `get` with registry credentials wrangler makes for one
# push (they last 30 minutes), so no password is stored.
import json, subprocess, sys
if sys.argv[1:] != ["get"]:
    sys.exit(0)
sys.stdin.read()
out = subprocess.run(%r + ["containers", "registries", "credentials", %r, "--push", "--pull", "--json",
                     "--expiration-minutes", "30"], check=True, capture_output=True, text=True).stdout
got = json.loads(out)
print(json.dumps({"Username": got["username"], "Secret": got["password"]}))
""" % (WRANGLER, REGISTRY)
PIP_RUN = re.compile(r"pip install --no-cache-dir --target (/\S+) -r (/\S+)")


def repository(name):
    if name not in REPOSITORIES:
        raise Refused(f"{name!r} is neither the rehearsal's nor production's watcher image repository"
                      f" ({', '.join(REPOSITORIES)})")
    return name


def plan(text):
    """The Dockerfile's instructions as steps: {"base", "platform", "python", "workdir", "env",
    "layers": [("copy", src, dest) | ("pip", target, requirements)], "expose", "entrypoint"}.
    Anything else is refused, naming the line."""
    out = {"env": {}, "layers": [], "expose": [], "workdir": None, "entrypoint": None}
    copied = {}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        word, _, rest = line.partition(" ")
        if word == "FROM":
            m = re.fullmatch(r"--platform=(\S+) (python:(\d+\.\d+)-slim@sha256:[0-9a-f]{64})", rest)
            if not m or "base" in out:
                raise Refused(f"line {number}: FROM must be once, `--platform=P python:X.Y-slim@sha256:<digest>`")
            out.update(platform=m.group(1), base=m.group(2), python=m.group(3))
        elif "base" not in out:
            raise Refused(f"line {number}: {word} before FROM")
        elif word == "WORKDIR":
            out["workdir"] = rest
        elif word == "ENV":
            for pair in shlex.split(rest):
                name, sep, value = pair.partition("=")
                if not sep:
                    raise Refused(f"line {number}: ENV takes NAME=value pairs")
                out["env"][name] = value
        elif word == "COPY":
            parts = rest.split()
            if len(parts) != 2 or parts[0].startswith(("/", "..")) or ".." in parts[0].split("/") \
                    or not parts[1].startswith("/"):
                raise Refused(f"line {number}: COPY takes a path inside backend/ and an absolute destination")
            out["layers"].append(("copy", parts[0], parts[1]))
            copied[parts[1]] = parts[0]
        elif word == "RUN":
            m = PIP_RUN.fullmatch(rest)
            if not m:
                raise Refused(f"line {number}: the only RUN is `pip install --no-cache-dir --target DIR -r FILE`")
            if m.group(2) not in copied:
                raise Refused(f"line {number}: {m.group(2)} is not COPY'd before the RUN")
            out["layers"].append(("pip", m.group(1), copied[m.group(2)]))
        elif word == "EXPOSE":
            out["expose"] += rest.split()
        elif word == "ENTRYPOINT":
            try:
                entry = json.loads(rest)
            except ValueError as e:
                raise Refused(f"line {number}: ENTRYPOINT must be a JSON list of strings") from e
            if not (isinstance(entry, list) and entry and all(isinstance(x, str) for x in entry)):
                raise Refused(f"line {number}: ENTRYPOINT must be a JSON list of strings")
            out["entrypoint"] = entry
        else:
            raise Refused(f"line {number}: {word} is not an instruction this build does")
    for key in ("base", "workdir", "entrypoint"):
        if not out.get(key):
            raise Refused(f"the Dockerfile names no {key}")
    return out


def add_tree(tar, src, dest):
    """`src` (a file or folder) at `dest` in the layer, owned by root, without caches."""
    paths = [src] if src.is_file() else [src] + sorted(src.rglob("*"))
    for path in paths:
        rel = path.relative_to(src).as_posix() if path != src else ""
        if "__pycache__" in rel.split("/") or path.suffix == ".pyc" or (path.is_symlink() and not path.exists()):
            continue
        info = tar.gettarinfo(str(path), dest.lstrip("/") + (f"/{rel}" if rel else ""))
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        info.mtime = 0
        if path.is_file():
            with open(path, "rb") as f:
                tar.addfile(info, f)
        else:
            tar.addfile(info)


def layer(work, name, src, dest):
    out = work / f"{name}.tar"
    with tarfile.open(out, "w") as tar:
        add_tree(tar, src, dest)
    return out


def tool(name):
    found = shutil.which(name)
    if found is None:
        raise Refused(f"{name} is not on the path; the image is built with it")
    return found


def need(name):
    if name not in os.environ or not os.environ[name]:
        raise Refused(f"{name} is not set")
    return os.environ[name]


def run(argv, env=None, capture=True):
    done = subprocess.run(argv, env=env, capture_output=capture, text=True, timeout=3600)
    if done.returncode != 0:
        raise Refused(f"{os.path.basename(argv[0])} {' '.join(argv[1:3])} failed (exit {done.returncode}):"
                      f" {(done.stderr or '').strip()[-800:]}")
    return done.stdout


def build(commit, repo_name, work, repo_dir=REPO):
    """Builds and pushes; answers the reference with its digest."""
    repo_name = repository(repo_name)
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Refused(f"--commit must be a full commit id, not {commit!r}")
    crane, uv, git = tool("crane"), tool("uv"), tool("git")
    tool("npx")
    token, account = need("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"), need("POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID")
    context = work / "context"
    context.mkdir(parents=True)
    archive = work / "backend.tar"
    run([git, "-C", str(repo_dir), "archive", "--format=tar", "-o", str(archive), commit, "backend"])
    with tarfile.open(archive) as tar:
        tar.extractall(context, filter="data")
    archive.unlink()
    backend = context / "backend"
    steps = plan((backend / "Dockerfile.watcher").read_text())
    layers = []
    for i, (kind, a, b) in enumerate(steps["layers"]):
        if kind == "copy":
            src = backend / a
            if not src.exists():
                raise Refused(f"COPY {a}: not in backend/ at {commit[:12]}")
            layers.append(layer(work, f"layer{i}", src, b))
        else:
            site = work / f"site{i}"
            platform = {"linux/amd64": "x86_64-manylinux_2_28", "linux/arm64": "aarch64-manylinux_2_28"}
            if steps["platform"] not in platform:
                raise Refused(f"no package platform for {steps['platform']}")
            # Wheels only: a package built here would be built for this machine's processor.
            run([uv, "pip", "install", "--quiet", "--only-binary", ":all:", "--python-platform", platform[steps["platform"]],
                 "--python-version", steps["python"], "--target", str(site), "-r", str(backend / b)])
            layers.append(layer(work, f"layer{i}", site, a))
    helper_dir = work / "helper"
    helper_dir.mkdir()
    helper = helper_dir / f"docker-credential-{HELPER_NAME}"
    helper.write_text(HELPER)
    helper.chmod(helper.stat().st_mode | stat.S_IXUSR)
    (helper_dir / "config.json").write_text(json.dumps({"credHelpers": {REGISTRY: HELPER_NAME}}))
    env = dict(os.environ, DOCKER_CONFIG=str(helper_dir), PATH=f"{helper_dir}{os.pathsep}{os.environ['PATH']}",
               CLOUDFLARE_API_TOKEN=token, CLOUDFLARE_ACCOUNT_ID=account)
    ref = f"{REGISTRY}/{account}/{repo_name}:{commit[:12]}"
    cmd = [crane, "append", "--platform", steps["platform"], "--base", steps["base"], "--new_tag", ref]
    for tar in layers:
        cmd += ["--new_layer", str(tar)]
    run(cmd, env=env)
    mutate = [crane, "mutate", ref, "--workdir", steps["workdir"], "--entrypoint", ",".join(steps["entrypoint"])]
    for name, value in steps["env"].items():
        mutate += ["--env", f"{name}={value}"]
    for port in steps["expose"]:
        mutate += ["--exposed-ports", port]
    mutate += ["--label", f"org.opencontainers.image.revision={commit}"]
    run(mutate, env=env)
    digest = run([crane, "digest", ref], env=env).strip()
    if not digest.startswith("sha256:"):
        raise Refused(f"crane digest gave {digest!r}")
    return f"{ref.rsplit(':', 1)[0]}@{digest}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--repository", required=True)
    args = ap.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="watcher-image-") as work:
            print(build(args.commit, args.repository, Path(work)))
    except Refused as e:
        sys.exit(f"watcher-image: refused: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
