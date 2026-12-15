"""Icon files (items 5, 6; contract 2.3): one set per season, split by team
number, read by every page.

Logical path `icons/{year}/{start}`, one per start in TEAM_PART_STARTS, held
in the site bucket (R2) only, at the key plus `.bin`; fixed names outside
`v2/`, outside the manifest, never under `hist/`, so garbage collection never
lists them. Body: zlib JSON, as every prepared file:

    {"year": 2026, "start": 4000,
     "teams": {"4414": {"icon": "data:image/webp;base64,...", "white": true}}}

A team with no icon has no key. Written only when its bytes differ from what
R2 holds, so a browser that revalidates after its day downloads a file again
only when an avatar in it changed. A read or write that fails is recorded in
the run's failure record with the file's path (`read-failed`, `write-failed`)
and raised.

The pages built for page load read icon sheets instead (see "icon sheets"
below); the icon files keep being written for the pages of earlier builds.
"""

import base64
import hashlib
import io
import zlib
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

import orjson
from PIL import Image

from src import failures
from src.google import site_store
from src.google.team_parts import TEAM_PART_STARTS, team_part_start

ICON_CACHE = "public, max-age=86400"


def icon_key(year: int, start: int) -> str:
    return f"icons/{year}/{start}"


def _bucket() -> Any:
    from src.google.storage import _bucket as storage_bucket

    return storage_bucket()


def build_parts(year: int, entries: Dict[int, Dict[str, Any]]) -> Dict[int, bytes]:
    """Every part's body for a season: team id -> {"icon", "white"}. Keys are
    team ids as strings (packed ids for B-teams), sorted, so an unchanged set
    of icons gives the same bytes."""
    teams: Dict[int, Dict[str, Dict[str, Any]]] = {s: {} for s in TEAM_PART_STARTS}
    for team in sorted(entries):
        teams[team_part_start(team)][str(team)] = entries[team]
    out: Dict[int, bytes] = {}
    for start in TEAM_PART_STARTS:
        body = {"year": year, "start": start, "teams": teams[start]}
        out[start] = zlib.compress(orjson.dumps(body), 9)
    return out


def _md5_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.md5(data).digest()).decode("ascii")


def _r2() -> Any:
    """The site bucket's client. The icon files have no other home, so a
    process without the R2 settings cannot read or write them."""
    backend = site_store._backend()
    if backend is None:
        raise site_store.MirrorWriteError(
            "the icon files are held in R2 only and this process has no R2 settings"
        )
    return backend


@contextmanager
def _recorded(kind: str, key: str) -> Iterator[None]:
    """Record a failed store call in the run's failure record with the
    file's path, and raise it."""
    try:
        yield
    except Exception:
        failures.current().fail(kind, key)
        raise


def _read_icon_file(key: str) -> Optional[bytes]:
    with _recorded("read-failed", key):
        return _r2().get(site_store.r2_key(key))


def write_icon_files(year: int, entries: Dict[int, Dict[str, Any]]) -> List[str]:
    """Write the season's icon files whose bytes differ from R2's; return
    their keys."""
    written: List[str] = []
    for start, data in build_parts(year, entries).items():
        key = icon_key(year, start)
        if _read_icon_file(key) == data:
            continue
        with _recorded("write-failed", key):
            _r2()
            site_store.mirror_put(key, data, ICON_CACHE)
        written.append(key)
    return written


# ------------------------------------------------------------ icon sheets
#
# The pages draw icons from sheets (page-load contract 3.1, 5): one lossless
# WebP per season and team part, holding the icons of the teams of that part
# that have one, in cells of SHEET_SIZE px, SHEET_COLS to a row. The image is
# named by the hash of its bytes, outside every epoch, so a browser keeps it a
# year; the sheet index at the fixed name icon_sheets/{year}/{start} maps each
# team to [slot, white] and names the image. The image is written before its
# index, so an index never names an image that is not there.
#
# An image its index no longer names is deleted only once the index that
# replaced it has been in place for SHEET_GRACE, and the image itself is that
# old: until then Cloudflare (for up to the index's max-age) and then a
# browser (for up to max-age again) can still hold the index that named it.
# The index's own creation time in Google's storage (each write is a new
# generation) is when the old image stopped being named, or later; counting
# from the image's creation instead deleted a three-day-old image on the run
# that replaced its index (Tue 12-15).

SHEET_SIZE = 40
SHEET_COLS = 32
SHEET_INDEX_MAX_AGE_S = 86400
SHEET_INDEX_CACHE = f"public, max-age={SHEET_INDEX_MAX_AGE_S}"
SHEET_GRACE = timedelta(seconds=2 * SHEET_INDEX_MAX_AGE_S)
SHEET_PREFIX = "icon_sheets/"
SHEET_SUFFIX = ".webp"


def sheet_index_key(year: int, start: int) -> str:
    return f"{SHEET_PREFIX}{year}/{start}"


def _icon_image(entry: Dict[str, Any]) -> Image.Image:
    uri = entry["icon"]
    raw = base64.b64decode(uri[uri.index(",") + 1 :])
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        return im.convert("RGBA")


def build_sheet(
    year: int, start: int, entries: Dict[int, Dict[str, Any]]
) -> Tuple[bytes, Dict[str, Any]]:
    """(image bytes, sheet index) of one season and team part. ``entries``:
    team id -> {"icon", "white"}; teams of other parts are left out. Slots go
    to distinct icons in team order, so a second robot showing its team's icon
    shares its cell, and an unchanged set gives the same bytes. An empty part
    has one row of transparent cells."""
    teams: Dict[str, List[int]] = {}
    slots: Dict[str, int] = {}
    images: List[Image.Image] = []
    for team in sorted(entries):
        if team_part_start(team) != start:
            continue
        entry = entries[team]
        slot = slots.get(entry["icon"])
        if slot is None:
            slot = slots[entry["icon"]] = len(images)
            images.append(_icon_image(entry))
        teams[str(team)] = [slot, 1 if entry.get("white") else 0]

    rows = max(1, -(-len(images) // SHEET_COLS))
    sheet = Image.new("RGBA", (SHEET_COLS * SHEET_SIZE, rows * SHEET_SIZE), (0, 0, 0, 0))
    for slot, im in enumerate(images):
        cell = im.crop((0, 0, SHEET_SIZE, SHEET_SIZE))
        sheet.paste(cell, ((slot % SHEET_COLS) * SHEET_SIZE, (slot // SHEET_COLS) * SHEET_SIZE))
    out = io.BytesIO()
    # The settings the avatars are saved with (src/data/avatars.py make_icon).
    sheet.save(out, "WEBP", lossless=True, quality=50, method=4, exact=True)
    data = out.getvalue()
    digest = hashlib.sha256(data).hexdigest()[:12]
    index = {
        "year": year,
        "start": start,
        "size": SHEET_SIZE,
        "cols": SHEET_COLS,
        "sheet": f"{sheet_index_key(year, start)}.{digest}",
        "teams": teams,
    }
    return data, index


def write_sheets(
    year: int, entries: Dict[int, Dict[str, Any]], bucket: Any = None
) -> List[str]:
    """Write the season's icon sheets and sheet indexes; return the keys of
    the indexes written (those whose bytes changed). Each image goes to R2
    and Google before its index; an image already stored is not written."""
    bucket = bucket if bucket is not None else _bucket()
    written: List[str] = []
    for start in TEAM_PART_STARTS:
        data, index = build_sheet(year, start, entries)
        site_store.put_image(index["sheet"] + SHEET_SUFFIX, data, bucket)
        key = sheet_index_key(year, start)
        body = zlib.compress(orjson.dumps(index), 9)
        stored = bucket.get_blob(key)
        if stored is not None and stored.md5_hash == _md5_b64(body):
            continue
        # R2 first, as for the icon files.
        site_store.mirror_put(key, body, SHEET_INDEX_CACHE)
        blob = bucket.blob(key)
        blob.cache_control = SHEET_INDEX_CACHE
        blob.upload_from_string(body, "application/octet-stream")
        written.append(key)
    return written


def _years_under(names: List[str], prefix: str) -> Set[int]:
    years: Set[int] = set()
    for name in names:
        head = name[len(prefix) :].split("/", 1)[0]
        if head.isdigit():
            years.add(int(head))
    return years


def sheets_for_seasons_without(bucket: Any = None) -> List[int]:
    """Build the sheets of every season that has icon files and lacks the
    sheet index of any team part (from its icon files; no TBA request), so a
    season whose sheet writing stopped part way is completed. Returns those
    seasons."""
    bucket = bucket if bucket is not None else _bucket()
    with _recorded("read-failed", "icons"):
        listed = [name for name, _ in _r2().list("icons/")]
    with_icons = _years_under(listed, "icons/")
    indexes = {b.name for b in bucket.list_blobs(prefix=SHEET_PREFIX)}
    incomplete = {
        year
        for year in with_icons
        if any(sheet_index_key(year, start) not in indexes for start in TEAM_PART_STARTS)
    }
    built: List[int] = []
    for year in sorted(incomplete):
        stored = read_icon_files(year)
        if stored is None:
            raise LookupError(f"icon files of {year} listed in R2 and then not found")
        write_sheets(year, {int(team): entry for team, entry in stored.items()}, bucket)
        built.append(year)
    return built


def gc_sheets(bucket: Any = None, now: Optional[datetime] = None) -> List[str]:
    """Delete icon sheet images that no sheet index names, from R2 and then
    Google, once both the image and the index that replaced it are at least
    SHEET_GRACE old (see "icon sheets" above). Only a part with more than one
    image is checked: its index is read to find the one it names. Returns
    the deleted keys."""
    bucket = bucket if bucket is not None else _bucket()
    now = now or datetime.now(timezone.utc)
    by_part: Dict[str, List[Any]] = defaultdict(list)
    for blob in bucket.list_blobs(prefix=SHEET_PREFIX):
        if blob.name.endswith(SHEET_SUFFIX):
            by_part[blob.name[: -len(SHEET_SUFFIX)].rsplit(".", 1)[0]].append(blob)
    stale: List[Any] = []
    for index_key, images in by_part.items():
        if len(images) < 2:
            continue
        stored = bucket.get_blob(index_key)
        if stored is None:
            continue
        replaced = stored.time_created
        if replaced is None or now - replaced < SHEET_GRACE:
            continue
        named = orjson.loads(zlib.decompress(stored.download_as_bytes()))["sheet"] + SHEET_SUFFIX
        for blob in images:
            created = blob.time_created
            if blob.name != named and created is not None and now - created >= SHEET_GRACE:
                stale.append(blob)
    if stale:
        # R2 first: a failed Google delete leaves the image listed, so the
        # next run deletes both again.
        site_store.delete_images([b.name for b in stale])
        bucket.delete_blobs(stale)
    return [b.name for b in stale]


def read_icon_files(year: int) -> Optional[Dict[str, Dict[str, Any]]]:
    """Every team entry of a season's icon files in R2, by team id string;
    None when the season has no icon files at all. A season holding some of
    its files and not others lost one: that is recorded with the first
    missing path and raised, since every write writes all of them."""
    out: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []
    for start in TEAM_PART_STARTS:
        key = icon_key(year, start)
        data = _read_icon_file(key)
        if data is None:
            missing.append(key)
            continue
        body = orjson.loads(zlib.decompress(data))
        out.update(body["teams"])
    if len(missing) == len(TEAM_PART_STARTS):
        return None
    if missing:
        failures.current().fail("read-failed", missing[0])
        raise LookupError(f"icon files missing from R2: {', '.join(missing)}")
    return out
