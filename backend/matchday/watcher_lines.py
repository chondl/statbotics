"""The watcher's own record of a run (the watcher's design details, "Interfaces between the
units", the watcher and the rehearsal; its format in `src/watcher/journal.py`): `seen`, one
line per change first seen (`path`, the TBA path, and `seen_ms`), and `written`, one line per
row committed (`row`, `{table}/{key}`, and `committed_ms`) or prepared file made readable at
its fixed address (`path`, its logical path, and `purged_ms`: when the purge of its live copy
or of the index naming it was accepted, or, in a run with no starter to purge, when that
fixed address was written). The watcher writes each cycle's lines as a part of its own,
`watcher/{year}/seen/…jsonl` and `watcher/{year}/written/…jsonl`.

The watcher keeps both in the rehearsal's private bucket. After the day the command joins
each one's parts in the order written and copies them into the run's observations
(`runs/{run}/seen.jsonl`, `runs/{run}/written.jsonl` in the inputs bucket), which the report
reads:

  python -m matchday.watcher_lines --run RUN --inputs BUCKET --season 2026

run as the fill job (the rehearsal pipeline's settings: the rehearsal's R2 key, and the
private bucket opened only through `site_store.R2Mirror`, whose guard refuses any bucket but
the rehearsal's two). A file the watcher never wrote is not invented: the copy stops naming
it, and the report then has no verdict on the rules that need it.
"""
import argparse
import json
import sys
from dataclasses import dataclass
from typing import Any, List, Optional

SEEN = "seen.jsonl"
WRITTEN = "written.jsonl"


def parts_of(name: str) -> str:
    """The watcher's record (`src/watcher/journal.py`) a copied file is made of."""
    from src.watcher import journal

    return {SEEN: journal.SEEN, WRITTEN: journal.WRITTEN}[name]


def read_parts(private: Any, year: int, name: str) -> Optional[bytes]:
    """The watcher's parts of `name` (`seen.jsonl`, `written.jsonl`) of `year` joined in the
    order written; None when it wrote none."""
    from src.watcher import journal

    parts = journal.read(private, year, parts_of(name))
    return b"".join(parts) if parts else None


@dataclass(frozen=True)
class Seen:
    """A change first seen by the watcher: the TBA path whose answer changed, and when."""

    path: str
    seen_ms: int


@dataclass(frozen=True)
class Written:
    """A row committed (`row` true, `name` `{table}/{key}`) or a prepared file made readable
    at its fixed address (`row` false, `name` its logical path), at `at_ms`."""

    name: str
    row: bool
    at_ms: int


def _lines(text: str, what: str) -> List[Any]:
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        data = json.loads(line)
        if not isinstance(data, dict):
            raise ValueError(f"watcher lines: line {n} of {what} is not an object")
        out.append((n, data))
    return out


def _ms(value: Any, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"watcher lines: {where} is not a time in milliseconds: {value!r}")
    return value


def parse_seen(text: str) -> List[Seen]:
    out = []
    for n, data in _lines(text, SEEN):
        if set(data) != {"path", "seen_ms"} or not isinstance(data["path"], str):
            raise ValueError(f"watcher lines: line {n} of {SEEN} holds {sorted(data)}, not path and seen_ms")
        out.append(Seen(data["path"], _ms(data["seen_ms"], f"line {n} of {SEEN}")))
    return out


def parse_written(text: str) -> List[Written]:
    out = []
    for n, data in _lines(text, WRITTEN):
        if set(data) == {"row", "committed_ms"} and isinstance(data["row"], str):
            out.append(Written(data["row"], True, _ms(data["committed_ms"], f"line {n} of {WRITTEN}")))
        elif set(data) == {"path", "purged_ms"} and isinstance(data["path"], str):
            out.append(Written(data["path"], False, _ms(data["purged_ms"], f"line {n} of {WRITTEN}")))
        else:
            raise ValueError(f"watcher lines: line {n} of {WRITTEN} holds {sorted(data)},"
                             f" not row and committed_ms or path and purged_ms")
    return out


def copy(private: Any, inputs: Any, run: str, year: int) -> List[str]:
    """Copies the watcher's two files of `year` from the private bucket (`private`, the
    `R2Mirror` or `FakeMirror` surface) to `runs/{run}/` in the inputs bucket (`inputs`,
    google-cloud-storage's `Bucket` surface). Returns the files copied; a file the private
    bucket does not hold is not copied, and is named in what the command prints."""
    from matchday.observations import run_prefix

    from src.watcher import journal

    copied = []
    for name in (SEEN, WRITTEN):
        body = read_parts(private, year, name)
        if body is None:
            print(f"matchday-watcher-lines: the private bucket holds no part under "
                  f"{journal.prefix(year, parts_of(name))}", flush=True)
            continue
        # Read whole before it is kept, so a line of another form stops the copy here.
        (parse_seen if name == SEEN else parse_written)(body.decode("utf-8"))
        inputs.blob(f"{run_prefix(run)}{name}").upload_from_string(body, content_type="application/x-ndjson")
        copied.append(name)
    print(f"matchday-watcher-lines: copied {', '.join(copied) or 'nothing'} for {run}", flush=True)
    return copied


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.watcher_lines", description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--inputs", required=True, help="the inputs bucket's name")
    ap.add_argument("--season", required=True, type=int)
    a = ap.parse_args(argv)
    from google.cloud import storage

    from src.google import site_store

    copied = copy(site_store.private(), storage.Client().bucket(a.inputs), a.run, a.season)
    return 0 if len(copied) == 2 else 1


if __name__ == "__main__":
    sys.exit(main())
