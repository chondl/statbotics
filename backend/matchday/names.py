"""The rehearsal's names and values, `matchday.env` beside this module: the one file that
names them, read by the rig (`matchday.mk`, its scripts) and, inside the image, by the setup
job and the plan."""
from pathlib import Path
from typing import Dict

ENV_FILE = Path(__file__).resolve().parent / "matchday.env"


def env_values(path: Path = ENV_FILE) -> Dict[str, str]:
    """The `NAME=value` lines of `matchday.env`."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, sep, value = line.partition("=")
            if not sep:
                raise ValueError(f"{path}: not NAME=value: {line!r}")
            out[name.strip()] = value.strip()
    return out
