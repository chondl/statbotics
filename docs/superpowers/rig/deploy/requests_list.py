#!/usr/bin/env python3
"""The request list, the rig's side (the watcher-in-production plan, interface 7; the contract
backend/tests/data/watcher_requests_contract.json). Standard library only.

`watcher/requests.json` in the private bucket is how a make target or writer-switch asks the
production grant for a past-season run or a resynchronisation, and how writer-switch (or the
rehearsal's watcher-remove) asks it to stand down before the starter is removed. `add` reads the list, appends one
request and writes it over the ETag read (If-None-Match: * while absent); a write that lost to
the grant taking the list, or to another adder, is read again and applied again, TRIES in all,
then `Unwritable` naming the key. A list that breaks the contract is `BadList` and is never
written over. The grant takes entries (watcher-starter/src/requests.ts)."""
import json
import re
import uuid

import r2_api

KEY = "watcher/requests.json"
SCHEMA = 1
EMPTY = {"schema": SCHEMA, "requests": []}
KINDS = ("past-season", "resync", "stand-down")
# Who may ask the grant to stand down: the ship's writer-switch and the rehearsal's
# watcher-remove, each just before it removes the starter.
STAND_DOWN_BY = ("writer-switch", "watcher-remove")
FIELDS = ("id", "kind", "year", "close", "rows_only", "by", "at")
FIRST_SEASON = 2002
TRIES = 5
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


class BadList(Exception):
    """The list, or a request, breaks the contract."""


class Unwritable(Exception):
    """The list kept changing under every try."""


def _entry_problem(e):
    if not isinstance(e, dict) or sorted(e) != sorted(FIELDS):
        return f"a request's fields are not {', '.join(FIELDS)}"
    if not (isinstance(e["id"], str) and _UUID.fullmatch(e["id"])):
        return f"id {e['id']!r} is not a UUID"
    if e["kind"] not in KINDS:
        return f"kind {e['kind']!r} is not one of {', '.join(KINDS)}"
    if not (isinstance(e["close"], bool) and isinstance(e["rows_only"], bool)):
        return "close and rows_only must be true or false"
    if e["kind"] == "stand-down" and e["by"] not in STAND_DOWN_BY:
        return f"a stand-down is asked only by {' or '.join(STAND_DOWN_BY)}, not {e['by']!r}"
    if e["kind"] in ("resync", "stand-down") and (e["year"] is not None or e["close"] or e["rows_only"]):
        return f"a {e['kind']} has no year, close or rows_only"
    if e["kind"] == "past-season":
        if not (type(e["year"]) is int and e["year"] >= FIRST_SEASON):
            return f"year {e['year']!r} is not a season from {FIRST_SEASON}"
        if e["close"] and e["rows_only"]:
            return "close and rows_only together"
    if not (isinstance(e["by"], str) and e["by"]):
        return "by is empty"
    if not (isinstance(e["at"], str) and _ISO.fullmatch(e["at"])):
        return f"at {e['at']!r} is not a UTC time"
    return None


def _problem(obj):
    if not isinstance(obj, dict) or sorted(obj) != ["requests", "schema"]:
        return "not an object of schema and requests"
    if obj["schema"] != SCHEMA:
        return f"schema {obj['schema']!r} is not {SCHEMA}"
    if not isinstance(obj["requests"], list):
        return "requests is not a list"
    for e in obj["requests"]:
        problem = _entry_problem(e)
        if problem is not None:
            return problem
    ids = [e["id"] for e in obj["requests"]]
    if len(ids) != len(set(ids)):
        return "the same id twice"
    return None


def parse(raw):
    try:
        obj = json.loads(raw)
    except ValueError as e:
        raise BadList(f"{KEY}: not JSON ({e})") from None
    problem = _problem(obj)
    if problem is not None:
        raise BadList(f"{KEY}: {problem}")
    return obj


def request(kind, year, by, now, close=False, rows_only=False):
    """A new request with a fresh UUID, asked at `now`; one that breaks the contract is BadList."""
    made = {"id": str(uuid.uuid4()), "kind": kind, "year": year, "close": close, "rows_only": rows_only,
            "by": by, "at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
    problem = _entry_problem(made)
    if problem is not None:
        raise BadList(f"{KEY}: not added: {problem}")
    return made


def add(api, made):
    """Append `made` to the list, conditionally (see the module's text)."""
    for _ in range(TRIES):
        got = api.get_tagged(KEY)
        current, etag = (dict(EMPTY), None) if got is None else (parse(got[0]), got[1])
        current = {"schema": SCHEMA, "requests": current["requests"] + [made]}
        problem = _problem(current)
        if problem is not None:
            raise BadList(f"{KEY}: not added: {problem}")
        try:
            api.put_conditional(KEY, json.dumps(current).encode(), etag)
            return
        except r2_api.Conflict:
            continue
    raise Unwritable(f"{KEY}: changed under each of {TRIES} tries; the request was not added")
