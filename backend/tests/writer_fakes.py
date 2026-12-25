"""Shared fixtures of the watcher-in-production build (unit 0): switch records and judging
starts planted in the suite's private bucket (``site_store.PRIVATE_FAKE``, reset for every test
by ``tests/conftest.py``), for the failure check's judging (unit 1), the adoption's permission
(unit 3) and the vectors of the API Worker's port (unit 6). No test lives here.

- ``record(writer, step, **fields)``: a valid switch record (``tests/data/writer_state_contract.json``)
  with the fields a record at that step holds, any of them overridden.
- ``seed_record(...)``: the same, written to the private bucket; answers ``(record, etag)``.
- ``seed_started(started, sources)``: ``failures/_started.json`` with per-source judging starts.
"""

import json
from typing import Any, Dict, Optional, Tuple

from src import failures, writer_state
from src.google import site_store

RELEASE = "e933e6c0a1b2c3d4e5f60718293a4b5c6d7e8f90"
AT = "2026-12-26T18:00:00Z"
BOUND_AT = "2026-12-26T18:30:00Z"

# What each step leaves in the record's facts (holder, starter, who wrote the index last), from a
# switch begun at a settled tick: a put-back begun at that step keeps them.
_SWITCH_FACTS = {
    "prepared": ("none", "absent", "tick"),
    "refusing": ("none", "absent", "tick"),
    "paused": ("none", "absent", "tick"),
    "drained": ("none", "absent", "tick"),
    "adopted": ("none", "absent", "tick"),
    "holder": ("required", "absent", "tick"),
    "starter": ("required", "deployed", "watcher"),
    "first-cycle": ("required", "deployed", "watcher"),
}
# The way back from a settled watcher.
_RETURN_FACTS = {
    "begun": ("required", "deployed", "watcher"),
    "starter-removed": ("required", "absent", "watcher"),
    "returned": ("required", "absent", "watcher"),
    "holder-none": ("none", "absent", "watcher"),
    "rolled": ("none", "absent", "watcher"),
    "resumed": ("none", "absent", "watcher"),
    "full-cycle": ("none", "absent", "tick"),
}


def record(writer: str = "tick", step: Optional[str] = None, **fields: Any) -> Dict[str, Any]:
    step = step if step is not None else writer_state.STEPS[writer][0]
    if writer in writer_state.SETTLED:
        facts = dict(writer_state.SETTLED[writer])
        bound = None
    else:
        holder, starter, index = (_SWITCH_FACTS if writer == "switching" else _RETURN_FACTS)[step]
        facts = {"holder": holder, "starter": starter, "index_last_written_by": index}
        bound = BOUND_AT
    out = {"schema": writer_state.SCHEMA, "writer": writer, "step": step, **facts, "release": RELEASE, "at": AT,
           "bound_at": bound}
    out.update(fields)
    return out


def seed_record(writer: str = "tick", step: Optional[str] = None, **fields: Any) -> Tuple[Dict[str, Any], str]:
    """A record written to the private bucket as writer_switch.py writes it (sorted keys)."""
    planted = record(writer, step, **fields)
    etag = site_store.PRIVATE_FAKE.put(writer_state.KEY, json.dumps(planted, sort_keys=True).encode(), "no-store",
                                       "application/json")
    return planted, etag


def seed_started(started: str = "2026-12-20T00:00:00Z", sources: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """``failures/_started.json`` with the global start and, when given, per-source starts
    (interface 3: ``"sources": {name: iso}``)."""
    body: Dict[str, Any] = {"schema": failures.SCHEMA, "started": started}
    if sources is not None:
        body["sources"] = dict(sources)
    site_store.PRIVATE_FAKE.put(failures.STARTED_KEY, json.dumps(body).encode(), "no-store", "application/json")
    return body
