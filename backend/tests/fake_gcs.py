"""In-memory stand-in for the google-cloud-storage Bucket/Blob surface the
backend uses. One shared fake for every test that touches the bucket.

Semantics mirror google-cloud-storage 3.1.0 as far as the backend relies on
them:

- every write assigns a new, increasing ``generation``; old generations stay
  readable through ``bucket.blob(name, generation=g)`` (object versioning);
- ``bucket.get_blob(name)`` returns None when the object does not exist;
- ``upload_from_string(..., if_generation_match=g)`` raises
  ``PreconditionFailed`` unless the live generation is ``g`` (``0`` means
  "must not exist");
- a download of a missing object (or missing generation) raises ``NotFound``;
- ``blob.md5_hash`` is the base64 of the binary MD5 of the stored bytes;
- listed blobs carry their generation, and ``blob.delete()`` on a blob naming a
  generation deletes only that generation: once the object has been written
  again it raises ``NotFound`` and the new generation stays; a missing object
  raises ``NotFound`` (believed, from Google's documentation of a delete with
  ``generation``; the production bucket keeps no older generation).

- a download sets the blob's ``generation`` to the generation it served, as
  the client does from the answer's ``X-Goog-Generation``;
- ``bucket.copy_blob`` returns the new blob with its generation, and the copy
  keeps the source's metadata (Google's copy with no request body; seen in
  google-cloud-storage 3.1.0's ``copy_blob``, which sends none, and in
  Google's documentation of the copy, believed for the stored result);
- a blob returned by ``get_blob`` or listed carries its generation, so its
  download is pinned (the real client downloads through the ``mediaLink``,
  which names the generation: seen on Tue 12-15).

``bucket.stale_unpinned = True`` stands for Google's built-in cache of a
publicly readable object (its documentation: "downloads might continue to
receive earlier versions of an object, even after uploading a newer
version"): a download that names no generation then serves the generation
before the live one, when there is one. A download naming a generation is
never served from it (a different address; believed).

``bucket.writes`` records each write through the client surface (upload and
copy) as ``(name, cache_control)``; ``put`` and seeding ``objects`` stand for
other writers and are not recorded. Every bucket made is in ``MADE``.

Hooks for fault injection: ``bucket.before_download`` and
``bucket.before_upload`` are lists of callables ``(blob) -> None`` run before
each download / upload; a hook may raise, or write to the bucket through
``bucket.put`` to simulate a concurrent writer.
"""

import base64
import hashlib
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from google.api_core.exceptions import NotFound, PreconditionFailed


class FakeBlob:
    def __init__(
        self, bucket: "FakeBucket", name: str, generation: Optional[int] = None
    ):
        self.bucket = bucket
        self.name = name
        self.generation = generation
        self.cache_control: Optional[str] = None
        self.content_encoding: Optional[str] = None
        self.content_type: Optional[str] = None

    # ------------------------------------------------------------- reads
    def exists(self) -> bool:
        return self.name in self.bucket.objects

    def download_as_bytes(self) -> bytes:
        for hook in list(self.bucket.before_download):
            hook(self)
        self.bucket.downloads.append((self.name, self.generation))
        if self.generation is None:
            if self.name not in self.bucket.objects:
                raise NotFound(f"No such object: {self.name}")
            served = self.bucket.generation_of(self.name)
            if self.bucket.stale_unpinned:
                earlier = [g for (n, g) in self.bucket.history if n == self.name and g < served]
                if earlier:
                    served = max(earlier)
            self.generation = served
            return self.bucket.history[(self.name, served)]
        key = (self.name, self.generation)
        if key not in self.bucket.history:
            raise NotFound(f"No such object: {self.name}#{self.generation}")
        return self.bucket.history[key]

    def reload(self) -> None:
        """The object's metadata read again: its live generation (the API's table index
        sync reads it before choosing a download); a missing object raises NotFound."""
        if self.name not in self.bucket.objects:
            raise NotFound(f"No such object: {self.name}")
        self.generation = self.bucket.generation_of(self.name)

    def download_to_filename(self, filename: str) -> None:
        with open(filename, "wb") as f:
            f.write(self.download_as_bytes())

    @property
    def md5_hash(self) -> Optional[str]:
        data = self.bucket.objects.get(self.name)
        if data is None:
            return None
        return base64.b64encode(hashlib.md5(data).digest()).decode("ascii")

    @property
    def size(self) -> Optional[int]:
        data = self.bucket.objects.get(self.name)
        return None if data is None else len(data)

    @property
    def time_created(self) -> Optional[datetime]:
        return self.bucket.created.get(self.name)

    # ------------------------------------------------------------ writes
    def upload_from_string(
        self,
        data: Any,
        content_type: str = "",
        if_generation_match: Optional[int] = None,
    ) -> None:
        for hook in list(self.bucket.before_upload):
            hook(self)
        if isinstance(data, str):
            data = data.encode("utf-8")
        if if_generation_match is not None:
            live = self.bucket.generation_of(self.name)
            if live != if_generation_match:
                raise PreconditionFailed(
                    f"{self.name}: generation {live} != {if_generation_match}"
                )
        self.bucket.put(
            self.name,
            data,
            cache_control=self.cache_control,
            content_encoding=self.content_encoding,
            content_type=content_type or None,
        )
        self.bucket.uploads.append(self.name)
        self.bucket.writes.append((self.name, self.cache_control))
        self.generation = self.bucket.generation_of(self.name)

    def delete(self) -> None:
        """As Google's: a blob naming a generation deletes only that
        generation, so once the object has been written again (a bucket
        without versioning keeps no older generation) it raises NotFound and
        the new one stays; a missing object raises NotFound."""
        live = self.bucket.generation_of(self.name)
        if live == 0 or (self.generation is not None and self.generation != live):
            raise NotFound(f"No such object: {self.name}#{self.generation}")
        self.bucket.objects.pop(self.name, None)
        self.bucket.generations.pop(self.name, None)


class _Objects(dict):
    """Live bytes by name. Seeding a name directly is a write as Google's storage sees
    it: the name's generation is dropped, so the next use gives it a new one (every write
    of a real object makes a new generation)."""

    def __init__(self, generations: Dict[str, int]) -> None:
        super().__init__()
        self._generations = generations

    def __setitem__(self, name: str, data: bytes) -> None:
        self._generations.pop(name, None)
        super().__setitem__(name, data)


class FakeBucket:
    def __init__(self) -> None:
        # Live bytes by object name. Tests may seed this dict directly; such
        # objects get a new generation on first use.
        self.generations: Dict[str, int] = {}
        self.objects: Dict[str, bytes] = _Objects(self.generations)
        self.history: Dict[Tuple[str, int], bytes] = {}
        self.metadata: Dict[str, Dict[str, Optional[str]]] = {}
        self.created: Dict[str, datetime] = {}
        self.uploads: List[str] = []
        self.downloads: List[Tuple[str, Optional[int]]] = []
        self.before_download: List[Callable[[FakeBlob], None]] = []
        self.before_upload: List[Callable[[FakeBlob], None]] = []
        self.writes: List[Tuple[str, Optional[str]]] = []
        self.stale_unpinned = False
        self._next_generation = 1
        MADE.append(self)

    # ----------------------------------------------------------- helpers
    def _new_generation(self) -> int:
        g = self._next_generation
        self._next_generation += 1
        return g

    def generation_of(self, name: str) -> int:
        """Live generation of ``name``; 0 when it does not exist."""
        if name not in self.objects:
            return 0
        if name not in self.generations:
            # Seeded directly through ``objects``.
            g = self._new_generation()
            self.generations[name] = g
            self.history[(name, g)] = self.objects[name]
        return self.generations[name]

    def put(self, name: str, data: bytes, **metadata: Optional[str]) -> int:
        """Write ``data`` unconditionally (bypassing hooks); returns the new
        generation. Simulates another writer."""
        g = self._new_generation()
        self.objects[name] = data
        self.generations[name] = g
        self.history[(name, g)] = data
        self.metadata[name] = dict(metadata)
        # Each generation has its own creation time, as Google gives it: seen
        # with `gsutil stat` on Tue 12-15, an overwritten sheet index showed
        # the overwrite's time as its creation time.
        self.created[name] = datetime.now(timezone.utc)
        return g

    # ------------------------------------------------- google API surface
    def blob(self, name: str, generation: Optional[int] = None) -> FakeBlob:
        return FakeBlob(self, name, generation)

    def get_blob(self, name: str) -> Optional[FakeBlob]:
        if name not in self.objects:
            return None
        blob = FakeBlob(self, name, self.generation_of(name))
        meta = self.metadata.get(name, {})
        blob.cache_control = meta.get("cache_control")
        blob.content_encoding = meta.get("content_encoding")
        blob.content_type = meta.get("content_type")
        return blob

    def list_blobs(self, prefix: str = "") -> List[FakeBlob]:
        """Listed blobs carry their live generation, as Google's do."""
        return [
            self.blob(n, self.generation_of(n)) for n in sorted(self.objects) if n.startswith(prefix)
        ]

    def delete_blobs(self, blobs: List[FakeBlob]) -> None:
        for b in blobs:
            b.delete()

    def copy_blob(self, blob: FakeBlob, bucket: "FakeBucket", new_name: str) -> FakeBlob:
        meta = self.metadata.get(blob.name, {})
        g = bucket.put(new_name, self.objects[blob.name], **meta)
        bucket.writes.append((new_name, meta.get("cache_control")))
        return FakeBlob(bucket, new_name, g)


# Every FakeBucket made, so a check after a test can read each one's writes.
MADE: List[FakeBucket] = []
