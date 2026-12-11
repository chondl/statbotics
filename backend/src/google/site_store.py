# STUB written by BE-2 with exactly the signatures of contract amendment A2,
# so the icon files can call the R2 mirror. BE-3 owns this module and builds
# the real one (boto3 behind R2_* settings, an in-memory fake otherwise):
# keep BE-3's version at merge.
#
# Reading assumed here: `key` is the GCS key (e.g. "icons/2026/4000"); the
# mirror stores it under key + ".bin".
from typing import Dict, List, Tuple

# In-memory stand-in: R2 key -> (bytes, Cache-Control).
FAKE_MIRROR: Dict[str, Tuple[bytes, str]] = {}


def mirror_put(key: str, data: bytes, cache_control: str) -> None:
    FAKE_MIRROR[key + ".bin"] = (data, cache_control)


def mirror_delete(keys: List[str]) -> None:
    for key in keys:
        FAKE_MIRROR.pop(key + ".bin", None)
