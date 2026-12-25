#!/usr/bin/env python3
"""A run's open window, the rig's side (the watcher-in-production plan, interface 14; the shared
vectors backend/tests/data/run_open_vectors.json, which the server's failures.run_open is held
to as well). Standard library only. The writer switch's drain (writer_switch.py) reads each
source's record in the private bucket and waits while `run_open` says a run is open.

A record holds a run open while its last_started is after its last_finished (or it has none)
and the time is before last_started plus the source's `open_s` in sources.json, the longest the
request or job carrying the run can last. Asking about a source without `open_s` raises
KeyError naming it."""
import json
import os
from datetime import datetime, timedelta

SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..",
                            "backend", "src", "failures", "sources.json")


def open_windows():
    """{source: open_s} of every source of sources.json that has one."""
    with open(SOURCES_FILE) as f:
        table = json.load(f)["sources"]
    return {s["name"]: s["open_s"] for s in table if "open_s" in s}


def _at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def run_open(source, record, now, windows=None):
    windows = open_windows() if windows is None else windows
    if source not in windows:
        raise KeyError(f"{source}: no open_s in sources.json, so its record cannot say whether a run is open")
    if record is None or record["last_started"] is None:
        return False
    started, finished = record["last_started"], record["last_finished"]
    if finished is not None and _at(finished) >= _at(started):
        return False
    return now < _at(started) + timedelta(seconds=windows[source])
