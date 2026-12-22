"""The row store, in memory, as the pipeline's tests see it through the publish protocol.

The protocol is fixed in docs/superpowers/plans/2026-12-17-server-on-cloudflare-interfaces.md
(section 5) and pinned by the contract vectors `tests/data/row_store_protocol.json`, which
this fake and the API Worker's `RowStore` both pass (`tests/test_row_store_protocol.py`,
`api-worker/test/w1/protocol.test.ts`).

`FakeRowStore.handle(method, path, headers, body)` answers one call; `adapter()` gives a
`requests` transport adapter to mount on a `requests.Session` at the row store's address,
so the pipeline's real client talks to the fake.

What is seen from the real thing and what is only believed (the calibration run of the
plan's coordinator step 4 moves entries from BELIEVED to SEEN, with its date):
"""

import hashlib
import hmac
import json
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

import requests
from requests.adapters import BaseAdapter

from src.row_store.schema import schema

SEEN: List[str] = []
BELIEVED: List[str] = [
    "every answer of the contract vectors, status and body, from the row store as built (none sent to Cloudflare yet)",
    "a batch is one transaction: a refused batch writes no row",
    "a boolean is sent and kept as 0 or 1",
    "the publish number answered at a publish's start is the largest opened + 1",
]

# Answer keys the vectors do not compare: they depend on the runtime or the clock
# (`side_index`: how far the Worker's own fill of its side index has come, which its
# alarms move; the fake keeps no side index).
IGNORED_KEYS = ("rows_written", "committed_at", "side_index")
# The most upserts and deletes one batch may hold (the Worker's own bound).
MAX_BATCH_ROWS = 1000
STORES = ("main", "replay")
BEGIN_FIELDS = (
    ("schema", str),
    ("source", str),
    ("curr_year", int),
    ("upcoming_seasons", list),
    ("breakdown_seasons", list),
    ("probe_year", int),
)
META_KEYS = ("curr_year", "upcoming_seasons", "breakdown_seasons", "probe_year")


class _Refused(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _checksum(pairs: List[Tuple[str, str]]) -> str:
    return hashlib.sha256("".join(f"{k}\t{h}\n" for k, h in sorted(pairs)).encode()).hexdigest()


def _kind_ok(kind: str, value: Any) -> bool:
    if value is None:
        return True
    if kind == "bool":
        return type(value) is int and value in (0, 1)
    if kind == "int":
        return type(value) is int
    if kind == "float":
        return type(value) in (int, float)
    return isinstance(value, str)  # str, enum, json (JSON text)


class _Store:
    def __init__(self) -> None:
        self.rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.in_force = 0
        self.writing: Optional[int] = None
        self.opened = 0
        self.values: Dict[str, Any] = {k: None for k in META_KEYS}
        self.pending: Dict[str, Any] = {}
        self.committed_at: Optional[str] = None


class FakeRowStore:
    """`keep_whole(table, cols)`, when given, says which upserted rows are held whole; any
    other row is held as its key, `ord`, hash, year and a digest of its content (`body`
    `sha256:…` over its `ord`, columns and body), which answers every call of the protocol
    as the whole row does (the keys and check read only keys, hashes and years). The
    contained rehearsal keeps the seasons its day does not touch so: every row of 25 seasons
    held whole did not fit its machine's memory."""

    def __init__(self, token: str, keep_whole: Optional[Callable[[str, Dict[str, Any]], bool]] = None):
        self.token = token
        self.stores = {name: _Store() for name in STORES}
        self.schema = schema()
        self.calls: List[Tuple[str, str]] = []
        self.keep_whole = keep_whole
        self._year_cols: Dict[Any, Dict[str, Any]] = {}

    def _held(self, table: str, row: Dict[str, Any]) -> Dict[str, Any]:
        if self.keep_whole is None or self.keep_whole(table, row["cols"]):
            return {"ord": row["ord"], "cols": dict(row["cols"]), "h": row["h"], "body": row["body"]}
        content = json.dumps([row["ord"], row["cols"], row["body"]], sort_keys=True).encode()
        year = row["cols"]["year"]
        # One columns object per year, shared by every digested row of it (nothing changes it).
        cols = self._year_cols.setdefault(year, {"year": year})
        return {"ord": row["ord"], "cols": cols, "h": row["h"], "body": "sha256:" + hashlib.sha256(content).hexdigest()}

    # --- one call ---------------------------------------------------------------

    def handle(
        self, method: str, path: str, headers: Dict[str, str], body: Optional[str]
    ) -> Tuple[int, Dict[str, Any]]:
        self.calls.append((method, path))
        try:
            return 200, self._answer(method, path, headers, body)
        except _Refused as r:
            return r.status, {"detail": r.detail}

    def _authorised(self, headers: Dict[str, str]) -> bool:
        given = {k.lower(): v for k, v in headers.items()}.get("authorization", "")
        if not self.token:
            return False
        return hmac.compare_digest(given.encode(), f"Bearer {self.token}".encode())

    def _answer(self, method: str, path: str, headers: Dict[str, str], body: Optional[str]) -> Dict[str, Any]:
        if not self._authorised(headers):
            raise _Refused(401, "Not authenticated")
        parts = urlsplit(path)
        segments = parts.path.strip("/").split("/")
        query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
        if len(segments) < 3 or segments[0] != "_row-store" or segments[1] not in self.stores:
            raise _Refused(404, "Not Found")
        store = self.stores[segments[1]]
        rest = segments[2:]
        if method == "GET" and rest == ["meta"]:
            return self._meta(store)
        if method == "GET" and rest in (["check"], ["keys"]):
            table, year = self._table_and_year(query)
            pairs = sorted((k, r["h"]) for k, r in self._season(store, table, year).items())
            if rest == ["keys"]:
                return {"keys": [list(p) for p in pairs]}
            return {"table": table, "year": year, "count": len(pairs), "checksum": _checksum(pairs)}
        if method == "POST" and rest == ["publish"]:
            return self._begin(store, self._json(body))
        if method == "POST" and len(rest) == 3 and rest[0] == "publish" and rest[1].isdigit():
            n = int(rest[1])
            if rest[2] == "rows":
                return self._rows(store, n, self._json(body))
            if rest[2] == "commit":
                return self._commit(store, n)
        raise _Refused(404, "Not Found")

    # --- the calls --------------------------------------------------------------

    @staticmethod
    def _json(body: Optional[str]) -> Dict[str, Any]:
        try:
            value = json.loads(body or "")
        except ValueError:
            raise _Refused(400, "body is not JSON")
        if not isinstance(value, dict):
            raise _Refused(400, "body is not JSON")
        return value

    def _meta(self, store: _Store) -> Dict[str, Any]:
        return {
            "in_force": store.in_force,
            "writing": store.writing,
            **store.values,
            "committed_at": store.committed_at,
        }

    def _begin(self, store: _Store, body: Dict[str, Any]) -> Dict[str, Any]:
        for name, kind in BEGIN_FIELDS:
            value = body.get(name)
            if not isinstance(value, kind) or isinstance(value, bool):
                raise _Refused(400, f"bad field: {name}")
        if body["schema"] != self.schema["version"]:
            raise _Refused(409, f"schema {body['schema']} is not the row store's {self.schema['version']}")
        store.opened += 1
        store.writing = store.opened
        store.pending = {k: body[k] for k in META_KEYS}
        return {"publish": store.opened, "in_force": store.in_force}

    def _commit(self, store: _Store, n: int) -> Dict[str, Any]:
        if n > store.opened or n < 1:
            raise _Refused(409, f"publish {n} was never opened")
        if store.writing == n:
            store.in_force = max(store.in_force, n)
            store.values.update(store.pending)
            store.writing = None
            store.committed_at = "fake"
        return {"publish": n}

    def _rows(self, store: _Store, n: int, body: Dict[str, Any]) -> Dict[str, Any]:
        table = body.get("table")
        if table not in self.schema["tables"]:
            raise _Refused(400, f"unknown table: {table}")
        upserts = body.get("upserts")
        deletes = body.get("deletes")
        if not isinstance(upserts, list):
            raise _Refused(400, "bad row: upserts")
        if not isinstance(deletes, list) or not all(isinstance(k, str) for k in deletes):
            raise _Refused(400, "bad row: deletes")
        if len(upserts) + len(deletes) > MAX_BATCH_ROWS:
            raise _Refused(400, f"batch over {MAX_BATCH_ROWS} rows")
        stored = self.schema["tables"][table]["stored"] + self.schema["extra"].get(table, [])
        for row in upserts:
            self._check_row(table, stored, row)
        if store.writing != n:
            raise _Refused(409, f"publish {n} is not open")
        rows = store.rows.setdefault(table, {})
        for row in upserts:
            rows[row["k"]] = self._held(table, row)
        deleted = 0
        for k in deletes:
            if rows.pop(k, None) is not None:
                deleted += 1
        return {"upserted": len(upserts), "deleted": deleted, "rows_written": len(upserts) + deleted}

    @staticmethod
    def _check_row(table: str, stored: List[List[str]], row: Any) -> None:
        if not isinstance(row, dict):
            raise _Refused(400, "bad row: upserts")
        for field in ("k", "ord", "cols", "h", "body"):
            want = dict if field == "cols" else str
            if not isinstance(row.get(field), want):
                raise _Refused(400, f"bad row: {field}")
        names = [c for c, _ in stored]
        for name in row["cols"]:
            if name not in names:
                raise _Refused(400, f"unknown column: {table}.{name}")
        for name in names:
            if name not in row["cols"]:
                raise _Refused(400, f"missing column: {table}.{name}")
        for name, kind in stored:
            if not _kind_ok(kind, row["cols"][name]):
                raise _Refused(400, f"bad value: {table}.{name}")

    def _table_and_year(self, query: Dict[str, str]) -> Tuple[str, Optional[int]]:
        table = query.get("table")
        if table not in self.schema["tables"]:
            raise _Refused(400, f"unknown table: {table}")
        if not self.schema["tables"][table]["seasonal"]:
            return table, None
        year = query.get("year")
        if year is None or not year.isdigit():
            raise _Refused(400, "bad field: year")
        return table, int(year)

    @staticmethod
    def _season(store: _Store, table: str, year: Optional[int]) -> Dict[str, Dict[str, Any]]:
        rows = store.rows.get(table, {})
        if year is None:
            return rows
        return {k: r for k, r in rows.items() if r["cols"].get("year") == year}

    # --- a transport for requests ---------------------------------------------------

    def adapter(self) -> BaseAdapter:
        fake = self

        class _Adapter(BaseAdapter):
            def send(self, request, **kwargs):  # type: ignore[override]
                parts = urlsplit(request.url)
                path = parts.path + (f"?{parts.query}" if parts.query else "")
                body = request.body.decode() if isinstance(request.body, bytes) else request.body
                status, answer = fake.handle(request.method, path, dict(request.headers), body)
                response = requests.Response()
                response.status_code = status
                response._content = json.dumps(answer).encode()
                response.headers["content-type"] = "application/json"
                response.url = request.url
                response.request = request
                return response

            def close(self) -> None:
                return None

        return _Adapter()
