"""The write right's client and the purge (the details, "Starting, deploys and
restarts", "The purge"; the interface of units 4 and 6).

The grant answers the container at the intercepted host ``starter.internal``:

- ``POST /lease {"instance": id}``: ``{"holder": n, "until_ms": t}``, or 409 naming the
  holder;
- ``POST /lease/renew {"instance": id, "holder": n}``: ``{"holder": n, "until_ms": t}``,
  or 409 when the right held is not this instance's number ``n`` (or has run out);
- ``POST /purge {"urls": [...]}``: 200 when Cloudflare accepted it, else the failure;
- from the nightly pass, ``POST /changed`` and ``POST /resync`` (``report_nightly``).

The right has no release call: it ends with the container (the grant frees it when the
instance ends) or with its time. The requests and answers are settled in
``tests/data/watcher_grant_contract.json``, which the starter's suite holds to as well.

A watcher writes nothing without a held right: ``held(now_ms)`` is true only while the
right's ``until_ms`` is ahead. The plain process (``WATCHER_GRANT=none``) is one watcher
alone: it holds the right itself, without end and with no holder number, and purges nothing.
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import requests

from src.watcher.config import STARTER_URL

TIMEOUT_S = 10.0


class GrantRefused(Exception):
    """The grant answered something other than the right or 409."""


@dataclass
class Right:
    holder: int
    until_ms: Optional[int]  # None: without end (the plain process)


class Grant:
    """The grant's client. ``post(path, body) -> (status, json)``: tests give their own."""

    purges = True

    def __init__(self, instance: str, post: Optional[Callable[[str, Dict[str, Any]], Any]] = None) -> None:
        self.instance = instance
        self._post = post or _post
        self.right: Optional[Right] = None

    def take(self) -> bool:
        """Ask for the right; True when given."""
        status, body = self._post("/lease", {"instance": self.instance})
        if status == 409:
            return False
        if status != 200 or not isinstance(body.get("holder"), int) or not isinstance(body.get("until_ms"), int):
            raise GrantRefused(f"POST /lease answered {status}")
        self.right = Right(holder=body["holder"], until_ms=body["until_ms"])
        return True

    def renew(self) -> bool:
        """Renew a held right; False when the grant refused (409): the right is lost."""
        if self.right is None:
            return False
        status, body = self._post("/lease/renew", {"instance": self.instance, "holder": self.right.holder})
        if status == 409:
            self.right = None
            return False
        if status != 200 or not isinstance(body.get("until_ms"), int):
            raise GrantRefused(f"POST /lease/renew answered {status}")
        self.right.until_ms = body["until_ms"]
        return True

    def release(self) -> None:
        self.right = None

    def held(self, now_ms: int) -> bool:
        r = self.right
        return r is not None and (r.until_ms is None or now_ms < r.until_ms)

    def holder(self) -> Optional[int]:
        return None if self.right is None else self.right.holder

    def purge(self, urls: List[str]) -> int:
        """Ask the grant to purge ``urls``; the status it answered (200: accepted). A
        refusal is recorded by the grant (``purge-failed``, source ``starter``)."""
        status, _ = self._post("/purge", {"urls": urls})
        return status


class Alone(Grant):
    """The plain process: the right held by itself, nothing purged."""

    purges = False

    def __init__(self, instance: str = "plain") -> None:
        super().__init__(instance, post=_refuse)
        self.right = Right(holder=0, until_ms=None)

    def take(self) -> bool:
        self.right = Right(holder=0, until_ms=None)
        return True

    def renew(self) -> bool:
        return self.right is not None

    def holder(self) -> Optional[int]:
        """No number: the plain process's publishes carry no holder (its row store's
        ``ROW_STORE_HOLDER`` is ``none``)."""
        return None

    def purge(self, urls: List[str]) -> int:
        raise RuntimeError("the plain process has no starter to purge through")


def report_nightly(differs: List[str], changed: Dict[str, str], post: Optional[Callable[..., Any]] = None) -> None:
    """The nightly pass's result to the grant, which hands each to the watcher at its next
    cycle, starting it if stopped: the paths whose answers changed (``POST /changed
    {"paths": {path: sha256}}``), and, when anything differed (each already recorded as
    ``watcher-differs`` by the pass), a resynchronisation (``POST /resync {}``). Nothing is
    sent for what is empty."""
    send = post or _post
    calls = ([("/changed", {"paths": changed})] if changed else []) + ([("/resync", {})] if differs else [])
    for path, body in calls:
        status, _ = send(path, body)
        if status != 200:
            raise GrantRefused(f"POST {path} answered {status}")


def _refuse(path: str, body: Dict[str, Any]) -> Any:
    raise RuntimeError(f"the plain process has no grant to call ({path})")


def _post(path: str, body: Dict[str, Any]) -> Any:
    response = requests.post(STARTER_URL + path, json=body, timeout=TIMEOUT_S)
    return response.status_code, (response.json() if response.content else {})
