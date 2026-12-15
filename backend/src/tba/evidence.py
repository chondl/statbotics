"""Evidence of TBA's unreadable answers, in the private bucket (details F2.5).

An answer the code cannot read is kept as
``evidence/tba/{YYYY-MM-DD UTC}/{path}.{sha256 of the body, first 12}.json``:
one object per distinct body per path per day, holding the answer's status,
its body (JSON) and four of its headers, never the request's headers. A body
that is not JSON or is over 1 MB is not kept, and the run notes
``evidence-refused``. The TBA cache archives remain the record of what TBA
said in normal use; the blob collection deletes evidence of a closed season.
"""

import hashlib
import json
from typing import Any, Dict, Optional

from src import failures
from src.google import site_store

PREFIX = "evidence/tba/"
MAX_BYTES = 1_000_000
HEADERS = ("content-type", "etag", "date", "cache-control")


def answer_headers(headers: Optional[Any]) -> Dict[str, Optional[str]]:
    """The four kept headers of an answer (any case), each None when absent."""
    lowered = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    return {name: lowered.get(name) for name in HEADERS}


def key_for(path: str, raw: bytes, day: str) -> str:
    digest = hashlib.sha256(raw).hexdigest()[:12]
    return f"{PREFIX}{day}/{path.lstrip('/')}.{digest}.json"


def keep(
    path: str,
    status: Optional[int],
    raw: bytes,
    headers: Optional[Any],
    subject: Optional[str],
) -> Optional[str]:
    """Keep one unreadable answer; the object's key, or None when refused
    (noted in the run in progress under ``subject``, the answer's event)."""
    if len(raw) > MAX_BYTES:
        failures.current().note("evidence-refused", subject)
        return None
    try:
        body = json.loads(raw.decode("utf-8"))
    except ValueError:
        failures.current().note("evidence-refused", subject)
        return None
    key = key_for(path, raw, failures.now().strftime("%Y-%m-%d"))
    bucket = site_store.private()
    if bucket.get_tagged(key) is None:
        document = {"status": status, "body": body, "headers": answer_headers(headers)}
        bucket.put(
            key,
            json.dumps(document, sort_keys=True).encode("utf-8"),
            site_store.PRIVATE_CACHE,
            "application/json",
        )
    return key
