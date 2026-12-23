"""The publish protocol's client (interfaces, sections 5 and 6.2).

Every call goes to ``{ROW_STORE_URL}/_row-store/{store}`` with the token as a bearer
header. A call answered 5xx, or not answered within its time-out, is tried again after
each wait of ``ROW_STORE_RETRY_S``, ``TRIES`` tries in all, and then raises; a call
answered only on a later try counts ``row_store_retries``. A 4xx is never tried again.

The budget: ``start_budget(seconds)`` bounds everything the client does from then on,
its calls, its waits between tries and the pauses the sender asks for
(``pause``). Each call's time-out is the smaller of ``ROW_STORE_TIMEOUT_S`` and what is
left, and no call or wait starts once it is spent (``RowStoreRefused`` naming the
budget). ``None`` is no budget (the fill and the replay). The stop rule
(``nearly_spent``) prices each call it keeps back at the longest call of this budget so
far: a slow call is forgotten at the next budget.

Nothing raised here holds the token: a refusal names the call (method and path, which
hold no secret), its status or the kind of failure, never the request's headers.
"""

import json
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from src import failures, settings
from src.row_store.rows import Row

# Tries of one call in all (the first and its retries).
TRIES = 3

_sleep: Callable[[float], None] = time.sleep
_monotonic: Callable[[], float] = time.monotonic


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
    or within the budget; ``str(e)`` names the call, never the token. A 4xx keeps its
    status and the ``code`` its answer carries (None when it carries none)."""

    def __init__(self, message: str, status: Optional[int] = None, code: Optional[str] = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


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

    def nearly_spent(self, calls: int, before_s: float = 0.0) -> bool:
        """Less is left than ``before_s`` (the work before the batch: building its rows)
        and ``calls`` calls, each as long as the longest call of this budget so far (or
        nothing at all, before the first)."""
        left = self.left()
        return left is not None and (left <= 0.0 or left <= before_s + calls * self.slowest_s)

    def pause(self, seconds: float) -> None:
        """A wait inside the budget: cut to what is left."""
        left = self.left()
        wait = seconds if left is None else min(seconds, left)
        if wait > 0:
            _sleep(wait)

    # --- one call -----------------------------------------------------------

    def _timeout(self, call: str) -> float:
        timeout = float(settings.tunable("ROW_STORE_TIMEOUT_S"))
        left = self.left()
        if left is None:
            return timeout
        if left <= 0.0:
            raise RowStoreRefused(f"{call}: the send's budget is spent")
        return min(timeout, left)

    def _call(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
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
            timeout = self._timeout(call)
            started = _monotonic()
            try:
                response = self._session.request(
                    method, self._base + path, data=data, headers=headers, timeout=timeout
                )
            except requests.RequestException as e:
                problem = f"not answered ({type(e).__name__})"
                self.slowest_s = max(self.slowest_s, _monotonic() - started)
                continue
            self.slowest_s = max(self.slowest_s, _monotonic() - started)
            if response.status_code >= 500:
                problem = f"answered {response.status_code}"
                continue
            if response.status_code != 200:
                status = response.status_code
                try:
                    refusal = json.loads(response.text)
                except ValueError as e:
                    raise RowStoreRefused(f"{call}: answered {status} {_detail(response)}", status) from e
                code = refusal.get("code") if isinstance(refusal, dict) else None
                raise RowStoreRefused(f"{call}: answered {status} {_detail(response)}", status, code if isinstance(code, str) else None)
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

    # --- the protocol ---------------------------------------------------------

    # Each answer is read through ``_int`` and ``_str``: an answer of another shape (a
    # wrong address, a Worker of another version) is a refusal naming the call and the
    # field, as a 4xx is.

    def begin(self, source: str, meta: Dict[str, Any]) -> int:
        return _int(self._call("POST", "/publish", {"source": source, **meta}), "POST /publish", "publish")

    def rows(self, n: int, table: str, upserts: List[Row], deletes: List[str]) -> Dict[str, int]:
        answer = self._call("POST", f"/publish/{n}/rows", rows_body(table, upserts, deletes))
        return {key: _int(answer, "POST /publish/{n}/rows", key) for key in ("upserted", "deleted", "rows_written")}

    def commit(self, n: int) -> None:
        _int(self._call("POST", f"/publish/{n}/commit", {}), "POST /publish/{n}/commit", "publish")

    def check(self, table: str, year: Optional[int]) -> Tuple[int, str]:
        answer = self._call("GET", "/check" + _query(table, year))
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
