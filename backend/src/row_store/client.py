"""The publish protocol's client (interfaces, sections 5 and 6.2).

Every call goes to ``{ROW_STORE_URL}/_row-store/{store}`` with the token as a bearer
header. A call answered 5xx, or not answered within its time-out, is tried again after
each wait of ``ROW_STORE_RETRY_S``, ``TRIES`` tries in all, and then raises; a call
answered only on a later try counts ``row_store_retries``. A 4xx is never tried again.

The budget: ``start_budget(seconds)`` bounds everything the client does from then on,
its calls, its waits between tries and the pauses the sender asks for
(``pause``). Each call's time-out is the smaller of ``ROW_STORE_TIMEOUT_S`` and what is
left, and no call or wait starts once it is spent (``RowStoreRefused`` naming the
budget), but for the commit's first try (``_call``'s ``closing``). ``None`` is no budget
(the fill and the replay). The stop rule (``nearly_spent``) keeps back one batch at the
longest call of the budget so far, and the commit and the check's calls at what their own
kinds' calls took (``observed_s``).

Nothing raised here holds the token: a refusal names the call (method and path, which
hold no secret), its status or the kind of failure, never the request's headers.
"""

import json
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

import requests

from src import failures, settings
from src.row_store.rows import Row

# Tries of one call in all (the first and its retries).
TRIES = 3

_sleep: Callable[[float], None] = time.sleep
_monotonic: Callable[[], float] = time.monotonic

# How many of each kind's newest calls price it (``observed_s``).
PRICED_CALLS = 20
# The kinds of call the stop rule keeps time back for.
PRICED_KINDS: Tuple[str, ...] = ("rows", "commit", "check")


def new_observed() -> Dict[str, Deque[float]]:
    return {kind: deque(maxlen=PRICED_CALLS) for kind in PRICED_KINDS}


# Each try's time of the newest calls of each kind in this process, every budget's and
# every store's together; tests give each test a fresh one.
_observed: Dict[str, Deque[float]] = new_observed()


def observed_s(kind: str) -> Optional[float]:
    """The slowest of the newest ``PRICED_CALLS`` calls of this kind, or None before one."""
    seen = _observed[kind]
    return max(seen) if seen else None


def closing_s(checks: int) -> float:
    """One rows call, the commit and ``checks`` check calls at their observed prices (a
    kind not yet seen counts nothing): what a payment keeps back beside its read."""
    rows, commit, check = (observed_s(k) or 0.0 for k in PRICED_KINDS)
    return rows + commit + checks * check


def new_session() -> requests.Session:
    """The transport; tests mount the row store's fake on it."""
    return requests.Session()


class PublishStepFailed(Exception):
    """What the publish step's outer edge takes in phases 1 and 2 (``send.publish_rows``):
    the row store refused, did not answer or answered another shape, or the last-sent
    record could not be read or written. ``table`` names the table it happened at, when
    known."""

    table: Optional[str] = None


class RowStoreRefused(PublishStepFailed):
    """A call answered 4xx or 200 of another shape, or not answered after its retries
    or within the budget; ``str(e)`` names the call, never the token."""


def rows_body(table: str, upserts: List[Row], deletes: List[str]) -> Dict[str, Any]:
    """The body of ``POST /publish/{n}/rows``."""
    return {
        "table": table,
        "upserts": [{"k": r.k, "ord": r.ord, "cols": r.cols, "h": r.h, "body": r.body} for r in upserts],
        "deletes": list(deletes),
    }


def dumps(body: Any) -> str:
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class RowStoreClient:
    def __init__(self, url: str, token: str, store: str = "main") -> None:
        self.store = store
        self._base = f"{url.rstrip('/')}/_row-store/{store}"
        self._token = token
        self._session = new_session()
        self._deadline: Optional[float] = None
        # The longest call of this budget: what the stop rule keeps back for the next batch.
        self.slowest_s = 0.0

    # --- the budget ---------------------------------------------------------

    def start_budget(self, seconds: Optional[float]) -> None:
        self._deadline = None if seconds is None else _monotonic() + seconds
        self.slowest_s = 0.0

    def left(self) -> Optional[float]:
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - _monotonic())

    def priced_s(self, kind: str) -> float:
        """What the stop rule keeps back for one call of this kind: the slowest of its
        newest calls in this process (``observed_s``); before one is seen, the longest call
        of this budget so far."""
        seen = observed_s(kind)
        return self.slowest_s if seen is None else seen

    def nearly_spent(self, *, batches: int = 1, commit: bool = True, checks: int = 0, before_s: float = 0.0) -> bool:
        """Less is left than ``before_s`` (the work before the batch: building its rows),
        ``batches`` rows calls each as long as the longest call of this budget so far, and
        the calls that must follow (the commit and ``checks`` check calls), each priced by
        its own kind's observed times (``priced_s``)."""
        left = self.left()
        if left is None:
            return False
        reserve = batches * self.slowest_s + checks * self.priced_s("check")
        reserve += self.priced_s("commit") if commit else 0.0
        return left <= 0.0 or left <= before_s + reserve

    def pause(self, seconds: float) -> None:
        """A wait inside the budget: cut to what is left."""
        left = self.left()
        wait = seconds if left is None else min(seconds, left)
        if wait > 0:
            _sleep(wait)

    # --- one call -----------------------------------------------------------

    def _timeout(self, call: str, closing: bool = False) -> float:
        timeout = float(settings.tunable("ROW_STORE_TIMEOUT_S"))
        left = self.left()
        if left is None or closing:
            return timeout
        if left <= 0.0:
            raise RowStoreRefused(f"{call}: the send's budget is spent")
        return min(timeout, left)

    def _call(
        self, method: str, path: str, body: Optional[Dict[str, Any]] = None, kind: str = "", closing: bool = False
    ) -> Dict[str, Any]:
        """``kind``: the call's kind in ``_observed`` (none for the others). ``closing``:
        the commit, whose first try runs with its whole time-out whatever is left, so a
        publish whose reserve was short still closes (overrunning by the reserve's error);
        its retries wait inside the budget as any call's."""
        call = f"{method} {path.split('?')[0]}"
        retry_s = float(settings.tunable("ROW_STORE_RETRY_S"))
        headers = {"Authorization": f"Bearer {self._token}"}
        data = None
        if body is not None:
            headers["content-type"] = "application/json"
            data = dumps(body).encode("utf-8")
        problem = "not tried"
        for attempt in range(TRIES):
            if attempt:
                left = self.left()
                if left is not None and left < retry_s:
                    raise RowStoreRefused(f"{call}: {problem}; the send's budget is spent")
                _sleep(retry_s)
            timeout = self._timeout(call, closing and not attempt)
            started = _monotonic()
            try:
                response = self._session.request(
                    method, self._base + path, data=data, headers=headers, timeout=timeout
                )
            except requests.RequestException as e:
                problem = f"not answered ({type(e).__name__})"
                self._took(kind, _monotonic() - started)
                continue
            self._took(kind, _monotonic() - started)
            if response.status_code >= 500:
                problem = f"answered {response.status_code}"
                continue
            if response.status_code != 200:
                raise RowStoreRefused(f"{call}: answered {response.status_code} {_detail(response)}")
            if attempt:
                failures.count("row_store_retries")
            try:
                answer = response.json()
            except ValueError as e:
                raise RowStoreRefused(f"{call}: answered 200, not JSON") from e
            if not isinstance(answer, dict):
                raise RowStoreRefused(f"{call}: answered 200, not a JSON object")
            return answer
        raise RowStoreRefused(f"{call}: {problem} after {TRIES} tries")

    def _took(self, kind: str, seconds: float) -> None:
        self.slowest_s = max(self.slowest_s, seconds)
        if kind:
            _observed[kind].append(seconds)

    # --- the protocol ---------------------------------------------------------

    # Each answer is read through ``_int`` and ``_str``: an answer of another shape (a
    # wrong address, a Worker of another version) is a refusal naming the call and the
    # field, as a 4xx is.

    def begin(self, source: str, meta: Dict[str, Any]) -> int:
        return _int(self._call("POST", "/publish", {"source": source, **meta}), "POST /publish", "publish")

    def rows(self, n: int, table: str, upserts: List[Row], deletes: List[str]) -> Dict[str, int]:
        answer = self._call("POST", f"/publish/{n}/rows", rows_body(table, upserts, deletes), kind="rows")
        return {key: _int(answer, "POST /publish/{n}/rows", key) for key in ("upserted", "deleted", "rows_written")}

    def commit(self, n: int) -> None:
        _int(self._call("POST", f"/publish/{n}/commit", {}, kind="commit", closing=True),"POST /publish/{n}/commit", "publish")

    def check(self, table: str, year: Optional[int]) -> Tuple[int, str]:
        answer = self._call("GET", "/check" + _query(table, year), kind="check")
        return _int(answer, "GET /check", "count"), _str(answer, "GET /check", "checksum")

    def keys(self, table: str, year: Optional[int]) -> Dict[str, str]:
        listed = self._call("GET", "/keys" + _query(table, year)).get("keys")
        pairs = listed if isinstance(listed, list) else None
        if pairs is None or not all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p) for p in pairs
        ):
            raise RowStoreRefused("GET /keys: answered 200 without `keys` as a list of [key, hash] pairs")
        return {k: h for k, h in pairs}


def _int(answer: Dict[str, Any], call: str, key: str) -> int:
    value = answer.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise RowStoreRefused(f"{call}: answered 200 without `{key}` as a whole number")
    return value


def _str(answer: Dict[str, Any], call: str, key: str) -> str:
    value = answer.get(key)
    if not isinstance(value, str):
        raise RowStoreRefused(f"{call}: answered 200 without `{key}` as text")
    return value


def _query(table: str, year: Optional[int]) -> str:
    return f"?table={table}" + ("" if year is None else f"&year={year}")


def _detail(response: requests.Response) -> str:
    """The refusal's own words (the Worker's bodies name nothing of the request), cut short."""
    return response.text[:200]
