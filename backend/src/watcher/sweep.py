"""The nightly pass's recheck of one past season (the watcher-in-production design, "Where
Google's jobs go"; its details, "Where each job goes", the TBA sweep).

Each night, after its check, the nightly pass visits one past season, round-robin over 2002
to the season before the current one, 2021 (cancelled) and a live trailing season passed
over, as the tick's daily sweep does (``src/data/sweep.py``). The cursor is
``watcher/sweep.json`` in the private bucket: ``{"schema": 1, "year": <the season to visit
next>}``, moved on after every visit, so a season that cannot be visited does not hold the
others; but not past a changed season whose request could not be written (the pass fails,
and the next night visits the season again).

The season's paths and what is stored for each are ``watcher/past/{year}/answers.json``,
written by the adoption (from the TBA cache's archives) and renewed by the watcher when it
installs a past-season run's result; the nightly pass only reads it:

    {"schema": 1, "year": 2019, "paths": {"event/2019casj/matches": {"etag": "\\"…\\"" | null,
                                                                       "sha": "<hex>"}}}

``sha`` is ``answer_digest`` of the answer's data: SHA-256 over its JSON with sorted keys
and no spaces, so a digest made from the data the TBA cache keeps (the adoption) and one
made from TBA's body (a past-season run) agree.

The visit asks each stored path but the settled ones (``src/tba/settled_paths.json``)
**serially**, one request in flight (the owner's rule of 2026-07-21), with its stored ETag,
and reads every answer as every TBA read is read (``answers.get``):

- a 304, or a 200 whose data digests to the stored ``sha``, changes nothing;
- a 200 whose data differs queues a past-season run of the season;
- a 404 for a stored path is ``tba-gone`` naming the path (its stored answer and all
  published from it stay);
- an outage or a 429 is a note naming the season, an answer it cannot read
  ``tba-unreadable`` (kept as evidence), and a refused key ``tba-rejected`` naming the
  season, which ends the visit: every other path would be refused too.

A season with no stored answers (none is expected after the adoption) is queued without
asking TBA. Nothing stored changes on a visit: the run queued recomputes the season, and the
watcher's install of its result renews the season's answers.

**Queueing** appends a ``past-season`` request (``by: watcher-nightly``) to the request list
``watcher/requests.json`` (the plan, interface 7), read and written over the ETag read
(absent: written only while still absent); a write that loses to the grant taking the list,
or to another adder, is read again and applied again, ``TRIES`` in all, then
``RequestsUnwritable``. A list that breaks the contract's rules
(``tests/data/watcher_requests_contract.json``) is refused whole (``BadRequests``) and never
written over. The grant takes the request at its next alarm and starts the run.
"""

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import src.constants as constants
import src.tba.main as tba_main
from src import failures
from src.data import trailing
from src.watcher import answers as answers_mod

CURSOR_KEY = "watcher/sweep.json"
REQUESTS_KEY = "watcher/requests.json"
SCHEMA = 1
FIRST_SEASON = 2002
SKIP_SEASONS = {2021}  # cancelled; the tick's sweep passes over it too
BY = "watcher-nightly"
TRIES = 5

_FIELDS = ("at", "by", "close", "id", "kind", "rows_only", "year")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

# One ask: (path, ETag) -> (data | True for a 304 | False for a 404, ETag, body); a fault
# raises its ``TBAFault`` (``answers.get``).
Get = Callable[[str, Optional[str]], Tuple[Any, Optional[str], Optional[bytes]]]


class BadRequests(Exception):
    """The request list, or a request in it, breaks the contract's rules."""


class RequestsUnwritable(Exception):
    """The request list changed under every try."""


@dataclass
class Visit:
    year: int
    checked: int = 0
    changed: List[str] = field(default_factory=list)
    unanswered: List[str] = field(default_factory=list)
    gone: List[str] = field(default_factory=list)
    queued: bool = False


# --- the stored answers ------------------------------------------------------------------


def answers_key(year: int) -> str:
    return f"watcher/past/{year}/answers.json"


def answer_digest(data: Any) -> str:
    """The digest of an answer's data (the module's text)."""
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def answers_body(year: int, paths: Dict[str, Tuple[Optional[str], str]]) -> bytes:
    """``watcher/past/{year}/answers.json``'s bytes: path -> (ETag, ``answer_digest``)."""
    body = {"schema": SCHEMA, "year": year, "paths": {p: {"etag": e, "sha": s} for p, (e, s) in sorted(paths.items())}}
    return json.dumps(body, sort_keys=True).encode("utf-8")


def read_answers(store: Any, year: int) -> Optional[Dict[str, Tuple[Optional[str], str]]]:
    """The season's stored answers, path -> (ETag, digest); None when it has none. One of
    another schema or season, or of another shape, raises: it is never read in part."""
    got = store.read(answers_key(year))
    if got is None:
        return None
    body = json.loads(got.body)
    if body.get("schema") != SCHEMA or body.get("year") != year or not isinstance(body.get("paths"), dict):
        raise ValueError(f"{answers_key(year)} is not schema {SCHEMA} answers of {year}")
    out: Dict[str, Tuple[Optional[str], str]] = {}
    for path, entry in body["paths"].items():
        etag, sha = entry["etag"], entry["sha"]
        if not (etag is None or isinstance(etag, str)) or not isinstance(sha, str):
            raise ValueError(f"{answers_key(year)}: the entry of {path} is not an ETag and a digest")
        out[path] = (etag, sha)
    return out


# --- the cursor --------------------------------------------------------------------------


def normalize(year: Optional[int]) -> int:
    """A season the recheck may visit, from ``year`` on: none or one out of range starts at
    2002; a cancelled season and a live one (the trailing season while its window is open:
    the watcher computes it) are passed over."""
    curr = constants.CURR_YEAR
    if year is None or year < FIRST_SEASON or year >= curr:
        year = FIRST_SEASON
    while year in SKIP_SEASONS or trailing.is_live_year(year):
        year += 1
        if year >= curr:
            year = FIRST_SEASON
    return year


def _read_cursor(store: Any) -> Tuple[Optional[int], Optional[str]]:
    got = store.read(CURSOR_KEY)
    if got is None:
        return None, None
    body = json.loads(got.body)
    if body.get("schema") != SCHEMA or type(body.get("year")) is not int:
        raise ValueError(f"{CURSOR_KEY} is not schema {SCHEMA} with a season")
    return body["year"], got.etag


def cursor(store: Any) -> int:
    """The season the next visit takes."""
    return normalize(_read_cursor(store)[0])


def _advance(store: Any, year: int, etag: Optional[str]) -> None:
    body = json.dumps({"schema": SCHEMA, "year": normalize(year + 1)}).encode("utf-8")
    store.write(CURSOR_KEY, body, etag)


# --- the visit ---------------------------------------------------------------------------


def _fault(year: int, fault: tba_main.TBAFault) -> None:
    """A fault recorded as the tick's sweep records it, naming the season where the reader
    names an event."""
    run = failures.current()
    if isinstance(fault, tba_main.TBAUnreadable):
        tba_main.record(fault)
    elif fault.kind in failures.KINDS_NOTE:
        run.note(fault.kind, str(year), attrs=fault.log_attrs())
    else:
        run.fail(fault.kind, str(year))


def recheck(store: Any, now: datetime, get: Optional[Get] = None) -> Visit:
    """Visit the cursor's season (the module's text); move the cursor on whatever the visit
    met, but not past a season whose request could not be written (the request list refused
    whole, or changed under every try): that raises, and the next night visits the season
    again. ``now``: the calendar time a queued request is stamped with."""
    ask = get or answers_mod.get
    stored_cursor, etag = _read_cursor(store)
    year = normalize(stored_cursor)
    visit = Visit(year=year)
    try:
        stored = _visit(store, year, visit, ask)
    except BaseException:
        _advance(store, year, etag)  # a season that cannot be visited does not hold the others
        raise
    if stored is None or visit.changed:
        queue_past_season(store, year, now)
        visit.queued = True
    _advance(store, year, etag)
    print(
        f"WATCHER SWEEP {year} checked={visit.checked} changed={len(visit.changed)} "
        f"unanswered={len(visit.unanswered)} gone={len(visit.gone)} queued={'yes' if visit.queued else 'no'}"
    )
    return visit


def _visit(store: Any, year: int, visit: Visit, ask: Get) -> Optional[Dict[str, Tuple[Optional[str], str]]]:
    """The season's stored paths asked (the module's text) into ``visit``; the stored answers,
    None when the season has none."""
    stored = read_answers(store, year)
    if stored is None:
        print(f"WATCHER SWEEP {year}: no stored answers; queued for a past-season run")
        return None
    for path in sorted(p for p in stored if p not in tba_main.SETTLED):  # serial, by rule
        held_etag, held_sha = stored[path]
        visit.checked += 1
        failures.count("paths_checked")
        try:
            data, _, _ = ask(path, held_etag)
        except tba_main.TBAFault as fault:
            _fault(year, fault)
            failures.count("paths_unanswered")
            visit.unanswered.append(path)
            if isinstance(fault, tba_main.TBARejected):
                break
            continue
        if data is False:
            tba_main.gone(path)
            failures.count("paths_gone")
            visit.gone.append(path)
            continue
        tba_main.answered_again(path)
        if data is not True and answer_digest(data) != held_sha:
            failures.count("paths_changed")
            visit.changed.append(path)
    return stored


# --- the request list --------------------------------------------------------------------


def _request_problem(e: Any) -> Optional[str]:
    if not isinstance(e, dict) or sorted(e) != list(_FIELDS):
        return f"a request's fields are not {', '.join(_FIELDS)}"
    if not (isinstance(e["id"], str) and _UUID.fullmatch(e["id"])):
        return f"id {e['id']!r} is not a UUID"
    if e["kind"] not in ("past-season", "resync", "stand-down"):
        return f"kind {e['kind']!r} is not past-season, resync or stand-down"
    if not (isinstance(e["close"], bool) and isinstance(e["rows_only"], bool)):
        return "close and rows_only must be true or false"
    if e["kind"] == "stand-down" and e["by"] not in ("writer-switch", "watcher-remove"):
        return f"a stand-down is asked only by writer-switch or watcher-remove, not {e['by']!r}"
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


def parse_requests(raw: bytes) -> Dict[str, Any]:
    """The request list, checked whole; ``BadRequests`` naming the first fault."""
    try:
        obj = json.loads(raw)
    except ValueError as e:
        raise BadRequests(f"{REQUESTS_KEY}: not JSON ({e})") from None
    if not isinstance(obj, dict) or sorted(obj) != ["requests", "schema"]:
        raise BadRequests(f"{REQUESTS_KEY}: not an object of schema and requests")
    if obj["schema"] != SCHEMA:
        raise BadRequests(f"{REQUESTS_KEY}: schema {obj['schema']!r} is not {SCHEMA}")
    if not isinstance(obj["requests"], list):
        raise BadRequests(f"{REQUESTS_KEY}: requests is not a list")
    for e in obj["requests"]:
        problem = _request_problem(e)
        if problem is not None:
            raise BadRequests(f"{REQUESTS_KEY}: {problem}")
    ids = [e["id"] for e in obj["requests"]]
    if len(ids) != len(set(ids)):
        raise BadRequests(f"{REQUESTS_KEY}: the same id twice")
    return obj


def queue_past_season(store: Any, year: int, now: datetime) -> Dict[str, Any]:
    """Append a past-season request for ``year`` to the request list (the module's text);
    the request added."""
    from src.watcher.store import StoreConflict

    made = {
        "id": str(uuid.uuid4()), "kind": "past-season", "year": year, "close": False, "rows_only": False,
        "by": BY, "at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for _ in range(TRIES):
        got = store.read(REQUESTS_KEY)
        current = {"schema": SCHEMA, "requests": []} if got is None else parse_requests(got.body)
        body = json.dumps({"schema": SCHEMA, "requests": current["requests"] + [made]}).encode("utf-8")
        parse_requests(body)
        try:
            store.write(REQUESTS_KEY, body, None if got is None else got.etag)
        except StoreConflict:
            continue
        print(f"WATCHER SWEEP {year}: past-season run requested ({made['id']})")
        return made
    raise RequestsUnwritable(f"{REQUESTS_KEY}: changed under each of {TRIES} tries; {year} was not requested")
