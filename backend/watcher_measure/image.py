"""The measurement's image, built with no Docker daemon and pushed to Cloudflare's registry,
the way the container measurements of Wed 2026-12-16 built theirs: `python:3.11-slim`
(linux/amd64) plus three layers written here, pushed with crane, whose password comes from a
credential helper that asks wrangler for registry credentials at each push (nothing is
written to disk).

  /app/site      the backend's packages, amd64 wheels (`uv pip install --python-platform
                 x86_64-manylinux_2_28 --target`)
  /app/backend   src/, matchday/, watcher_measure/ and the two test fakes the measurement
                 uses (tests/fake_gcs.py, tests/fake_row_store.py)
  /data          the recorded Saturday and production's past seasons, as matchday-fetch
                 copied them (recording/, production/)

The entry is `python -m watcher_measure serve --port 8080`, from /app/backend.

  python3 image.py --backend DIR --data DIR --repository NAME --tag TAG --work DIR

prints the pushed image's reference with its digest on its last line. Needs `crane` and
`uv` on the path, `npx` for wrangler, and CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID in the
environment (the rig passes the Popcorn Penguins token under those names)."""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

BASE = "python:3.11-slim"
PLATFORM = "linux/amd64"
REGISTRY = "registry.cloudflare.com"
WRANGLER = ["npx", "--yes", "wrangler@4"]
# The backend's parts the image holds (paths under backend/).
BACKEND_PARTS = ("src", "matchday", "watcher_measure", "tests/fake_gcs.py", "tests/fake_row_store.py")
HELPER_NAME = "statbotics-measure"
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


def need(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        sys.exit(f"ERROR: {name} is not on the path; the image is built with it")
    return found


def need_env(name: str) -> None:
    if not os.environ.get(name):
        sys.exit(f"ERROR: {name} is not set; the push needs it")


def add_tree(tar: tarfile.TarFile, src: Path, dest: str) -> None:
    """`src` (a file or folder) at `dest` in the layer, owned by root, without caches."""
    if src.is_file():
        info = tar.gettarinfo(str(src), dest)
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        with open(src, "rb") as f:
            tar.addfile(info, f)
        return
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src).as_posix()
        if "__pycache__" in rel.split("/") or path.suffix == ".pyc" or path.is_symlink() and not path.exists():
            continue
        info = tar.gettarinfo(str(path), f"{dest}/{rel}")
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        if path.is_file():
            with open(path, "rb") as f:
                tar.addfile(info, f)
        else:
            tar.addfile(info)


def layer(work: Path, name: str, parts) -> Path:
    out = work / f"{name}.tar"
    with tarfile.open(out, "w") as tar:
        for src, dest in parts:
            add_tree(tar, src, dest)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", required=True, type=Path)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--repository", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--work", required=True, type=Path)
    args = ap.parse_args()
    crane = need("crane")
    uv = need("uv")
    need("npx")
    need_env("CLOUDFLARE_API_TOKEN")
    need_env("CLOUDFLARE_ACCOUNT_ID")
    for part in ("recording", "production"):
        if not (args.data / part).is_dir():
            sys.exit(f"ERROR: {args.data / part} is absent; make matchday-fetch DAY=2026-03-21 copies it")
    work = args.work
    work.mkdir(parents=True, exist_ok=True)
    site = work / "site"
    if not site.is_dir():
        subprocess.run([uv, "pip", "install", "--quiet", "--python-platform", "x86_64-manylinux_2_28",
                        "--python-version", "3.11", "--target", str(site), "-r",
                        str(args.backend / "requirements.txt")], check=True)
    layers = [
        layer(work, "site", [(site, "app/site")]),
        layer(work, "backend", [(args.backend / p, f"app/backend/{p}") for p in BACKEND_PARTS]),
        layer(work, "data", [(args.data / "recording", "data/recording"), (args.data / "production", "data/production")]),
    ]
    helper_dir = work / "helper"
    helper_dir.mkdir(exist_ok=True)
    helper = helper_dir / f"docker-credential-{HELPER_NAME}"
    helper.write_text(HELPER)
    helper.chmod(helper.stat().st_mode | stat.S_IXUSR)
    (helper_dir / "config.json").write_text(json.dumps({"credHelpers": {REGISTRY: HELPER_NAME}}))
    env = dict(os.environ, DOCKER_CONFIG=str(helper_dir), PATH=f"{helper_dir}{os.pathsep}{os.environ['PATH']}")
    ref = f"{REGISTRY}/{os.environ['CLOUDFLARE_ACCOUNT_ID']}/{args.repository}:{args.tag}"
    cmd = [crane, "append", "--platform", PLATFORM, "--base", BASE, "--new_tag", ref]
    for tar in layers:
        cmd += ["--new_layer", str(tar)]
    subprocess.run(cmd, check=True, env=env)
    subprocess.run([crane, "mutate", ref, "--workdir", "/app/backend",
                    "--env", "PYTHONPATH=/app/site:/app/backend", "--env", "PYTHONUNBUFFERED=1",
                    "--env", "MEASURE_DATA=/data", "--entrypoint", "python3,-m,watcher_measure,serve,--port,8080"],
                   check=True, env=env, capture_output=True)
    digest = subprocess.run([crane, "digest", ref], check=True, env=env, capture_output=True, text=True).stdout.strip()
    for tar in layers:
        tar.unlink()
    print(f"{ref.rsplit(':', 1)[0]}@{digest}")


if __name__ == "__main__":
    main()
