"""Avatar fetch from The Blue Alliance and the season's icon files (items 5, 6).

FIRST avatars are 40 x 40 PNGs that TBA serves as base64 in its media
answers. `/event/{key}/team_media` holds every avatar of an event in one
answer, so a season costs one request per event; a team at no event is asked
for by `/team/frc{n}/media/{year}`.

Each avatar is checked (PNG, 40 x 40, at most MAX_AVATAR_BYTES as sent) and
saved again as lossless WebP with exact pixels and nothing attached (TBA's
PNGs can carry 27 KB of color profile on 0.5 KB of picture). The entry also
says whether the avatar is drawn in white (`white`: under 8% visible ink on
white), for which the frontend draws a dark tile behind it.

Per season, each team gets its avatar of that season, else its most recent
earlier one (the previous season's icon files in R2, which hold the same
for that season); seasons before 2018, when FIRST avatars began, use 2018's
icons. A packed second-robot id (604B) gets its team's icon. An avatar
make_icon refuses (D5, kept) leaves the team that earlier icon and is logged
`ICONS {year} refused avatar`.

When it runs:
- live seasons (the current season and the trailing one while its window is
  open): the daily job `GET /v3/data/update_icons` (update_live_icons),
  conditional requests with the ETags of the last run, and once a week a full
  fetch with no ETag (TBA's ETags are not content fingerprints);
- past seasons: at their reprocess (src/data/main.py reprocess_year, after
  process_year), from the reprocess's own objects.

Fetching takes no pipeline lock; the icon files are written by nothing else.
The ETags and the converted avatars of each answer are kept in GCS at
`state/avatars/{year}`, so an answer that has not changed costs a 304.
"""

import base64
import binascii
import io
import struct
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple, Union

import orjson
from PIL import Image

import src.constants as constants
from src import failures
from src.data import trailing
from src.data.utils import objs_type
from src.google import icons, state_objects
from src.google.store_calls import record
from src.tba.clean_data import is_synthetic_team

FIRST_AVATAR_YEAR = 2018
AVATAR_SIZE = (40, 40)
MAX_AVATAR_BYTES = 64 * 1024
WHITE_INK_FRACTION = 0.08
FULL_FETCH_EVERY = timedelta(days=7)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
DATA_URI_PREFIX = "data:image/webp;base64,"

STATE_PREFIX = "state/avatars/"
LAST_FULL_KEY = STATE_PREFIX + "last_full"

Entry = Dict[str, Any]
Fetch = Callable[[str, Optional[str]], Tuple[Union[Any, bool], Optional[str]]]


def _default_fetch(path: str, etag: Optional[str]) -> Tuple[Union[Any, bool], Optional[str]]:
    from src.tba.read_tba import get_media

    return get_media(path, etag)


def _bucket() -> Any:
    from src.google.storage import _bucket as storage_bucket

    return storage_bucket()


# ------------------------------------------------------------- one avatar


def extract_avatars(media: Any) -> Dict[int, str]:
    """team number -> base64 PNG, from a TBA media answer."""
    out: Dict[int, str] = {}
    if not isinstance(media, list):
        return out
    for item in media:
        if not isinstance(item, dict) or item.get("type") != "avatar":
            continue
        b64 = (item.get("details") or {}).get("base64Image")
        keys = item.get("team_keys") or []
        if not isinstance(b64, str) or len(keys) != 1:
            continue
        # TBA names an avatar's team "frc{number}"; anything else is an answer
        # of a shape this code does not know, and raises.
        out[int(str(keys[0])[3:])] = b64
    return out


def _is_white(pixels: List[Tuple[int, int, int, int]]) -> bool:
    """Under WHITE_INK_FRACTION of the pixels differ from white once the
    avatar is laid on white."""
    # On white, a channel becomes 255 - (255 - v) * a / 255, which rounds
    # below 255 when (255 - v) * a / 255 >= 0.5.
    ink = sum(1 for r, g, b, a in pixels if (255 - min(r, g, b)) * a * 2 >= 255)
    return ink < WHITE_INK_FRACTION * len(pixels)


def make_icon(b64: str) -> Optional[Entry]:
    """{"icon": data URI of a lossless WebP, "white": bool}, or None when the
    avatar is refused: not base64, over the size cap, not a PNG or JPEG, not
    40 x 40 (all checked before the picture is decoded). Most avatars are PNG;
    2 of the 59 at 2026cascmp are JPEG."""
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) > MAX_AVATAR_BYTES:
        return None
    if raw[:8] == PNG_SIGNATURE:
        if raw[12:16] != b"IHDR" or struct.unpack(">II", raw[16:24]) != AVATAR_SIZE:
            return None
    elif raw[:3] != JPEG_SIGNATURE:
        return None
    try:
        with Image.open(io.BytesIO(raw)) as im:
            # Image.open reads the header only: size is known before decoding.
            if im.format not in ("PNG", "JPEG") or im.size != AVATAR_SIZE:
                return None
            im.load()
            rgba = im.convert("RGBA")
    except Exception:
        return None
    if rgba.size != AVATAR_SIZE:
        return None
    # A fresh image carries no profile, EXIF or text from the PNG.
    clean = Image.frombytes("RGBA", rgba.size, rgba.tobytes())
    out = io.BytesIO()
    # Lossless effort: measured on the 59 avatars of 2026cascmp, method 4 at
    # quality 50 averages 914 bytes in 0.4 ms an icon; the most effort
    # (method 6, quality 100) saves 3% at 60 times the time.
    clean.save(out, "WEBP", lossless=True, quality=50, method=4, exact=True)
    return {
        "icon": DATA_URI_PREFIX + base64.b64encode(out.getvalue()).decode("ascii"),
        "white": _is_white(list(clean.getdata())),
    }


# -------------------------------------------------------------- state


def _read_json(bucket: Any, key: str) -> Optional[Any]:
    """Read by generation (``state_objects``); a read that would get an
    older copy is recorded ``read-failed`` naming the object and raised."""
    try:
        pinned = state_objects.read(bucket, key)
    except state_objects.StaleRead:
        record("read-failed", key)
        raise
    return None if pinned is None else orjson.loads(zlib.decompress(pinned[0]))


def _write_json(bucket: Any, key: str, data: Any) -> None:
    state_objects.upload(bucket, key, zlib.compress(orjson.dumps(data)), "application/octet-stream")


def _state_key(year: int) -> str:
    return f"{STATE_PREFIX}{year}"


# -------------------------------------------------------------- season


def _base_team(team: int) -> int:
    return team % 65536


def season_paths(
    year: int, event_keys: Iterable[str], event_teams: Set[int], all_teams: Set[int]
) -> List[str]:
    """The media answers a season's avatars come from: one per event, plus
    one per real team at no event."""
    paths = [f"event/{key}/team_media" for key in sorted(event_keys)]
    lone = sorted(
        t
        for t in all_teams
        if t not in event_teams and t <= 65535 and not is_synthetic_team(t)
    )
    paths += [f"team/frc{t}/media/{year}" for t in lone]
    return paths


def update_icons(
    year: int,
    event_keys: Iterable[str],
    event_teams: Set[int],
    all_teams: Set[int],
    full: bool,
    fetch: Optional[Fetch] = None,
    bucket: Any = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Fetch a season's avatars and write its icon files (only those whose
    bytes changed)."""
    fetch = fetch or _default_fetch
    bucket = bucket if bucket is not None else _bucket()
    all_teams = set(all_teams)

    if year < FIRST_AVATAR_YEAR:
        source = icons.read_icon_files(FIRST_AVATAR_YEAR)
        if source is None:
            # Past seasons are reprocessed from 2002 up: make 2018's first.
            keys, ev_teams, teams = _season_rows(FIRST_AVATAR_YEAR)
            update_icons(FIRST_AVATAR_YEAR, keys, ev_teams, teams, True, fetch, bucket)
            source = icons.read_icon_files(FIRST_AVATAR_YEAR)
            if source is None:
                raise LookupError(f"{FIRST_AVATAR_YEAR}'s icon files were written and not found")
        entries = {
            t: source[str(_base_team(t))]
            for t in all_teams
            if str(_base_team(t)) in source
        }
        written = icons.write_icon_files(year, entries)
        sheets = icons.write_sheets(year, entries, bucket)
        failures.count("icon_files_written", len(written))
        failures.count("icon_sheets_written", len(sheets))
        print(
            f"ICONS {year} from={FIRST_AVATAR_YEAR} teams={len(entries)} "
            f"written={len(written)} sheets={len(sheets)}"
        )
        return {
            "year": year,
            "full": full,
            "written": written,
            "sheets": sheets,
            "avatars": len(entries),
        }

    state = _read_json(bucket, _state_key(year)) or {"paths": {}}
    old_paths: Dict[str, Any] = state.get("paths", {})
    new_paths: Dict[str, Any] = {}
    failed = 0
    for path in season_paths(year, event_keys, event_teams, all_teams):
        previous = old_paths.get(path)
        etag = None if full or previous is None else previous.get("etag")
        answer, new_etag = fetch(path, etag)
        if answer is True and previous is not None:
            new_paths[path] = previous
        elif answer is False or answer is True:
            failed += 1
            if previous is not None:
                new_paths[path] = previous
        else:
            converted: Dict[str, Entry] = {}
            for team, b64 in extract_avatars(answer).items():
                entry = make_icon(b64)
                if entry is None:
                    print(f"ICONS {year} refused avatar of team {team} ({path})")
                    continue
                converted[str(team)] = entry
            new_paths[path] = {"etag": new_etag, "icons": converted}

    found: Dict[int, Entry] = {}
    for path in sorted(new_paths):
        for team, entry in new_paths[path]["icons"].items():
            found[int(team)] = entry

    earlier = icons.read_icon_files(year - 1) if year > FIRST_AVATAR_YEAR else None
    earlier = earlier or {}
    entries: Dict[int, Entry] = {}
    for team in all_teams:
        base = _base_team(team)
        entry = found.get(base) or earlier.get(str(base))
        if entry is not None:
            entries[team] = entry

    written = icons.write_icon_files(year, entries)
    sheets = icons.write_sheets(year, entries, bucket)
    _write_json(bucket, _state_key(year), {"paths": new_paths})
    failures.count("avatars_read", len(found))
    failures.count("avatar_paths_failed", failed)
    failures.count("icon_files_written", len(written))
    failures.count("icon_sheets_written", len(sheets))
    print(
        f"ICONS {year} full={full} avatars={len(found)} teams={len(entries)} "
        f"written={len(written)} sheets={len(sheets)} failed={failed}"
    )
    return {
        "year": year,
        "full": full,
        "written": written,
        "sheets": sheets,
        "avatars": len(found),
        "failed": failed,
    }


def _season_rows(year: int) -> Tuple[List[str], Set[int], Set[int]]:
    """A season's event keys, teams at events and all teams, from the
    published Parquet."""
    from src.data.backend import get_events, get_team_events, get_team_years

    keys = [e.key for e in get_events(year=year)]
    event_teams = {te.team for te in get_team_events(year=year)}
    teams = {ty.team for ty in get_team_years(year=year)}
    return keys, event_teams, teams


def live_years() -> List[int]:
    """The live seasons, oldest first: a current-season team without an
    avatar takes the trailing season's icon, so those files come first."""
    years = [constants.CURR_YEAR]
    if trailing.trailing_window_open():
        years.insert(0, trailing.trailing_year())
    return years


def update_live_icons(
    full: Optional[bool] = None,
    fetch: Optional[Fetch] = None,
    bucket: Any = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """The daily avatar job for the live seasons. `full` None: a full fetch
    when the season's last one is a week old or more."""
    bucket = bucket if bucket is not None else _bucket()
    now = now or datetime.now(timezone.utc)
    last_full: Dict[str, str] = _read_json(bucket, LAST_FULL_KEY) or {}
    results = []
    for year in live_years():
        seen = last_full.get(str(year))
        due = seen is None or now - datetime.fromisoformat(seen) >= FULL_FETCH_EVERY
        run_full = due if full is None else full
        keys, event_teams, teams = _season_rows(year)
        results.append(
            update_icons(year, keys, event_teams, teams, run_full, fetch, bucket, now)
        )
        if run_full:
            last_full[str(year)] = now.isoformat()
            _write_json(bucket, LAST_FULL_KEY, last_full)
    built = icons.sheets_for_seasons_without(bucket)
    deleted = icons.gc_sheets(bucket, now)
    failures.count("icon_sheets_deleted", len(deleted))
    if built or deleted:
        print(f"ICON SHEETS built for {built}, deleted {len(deleted)} unnamed")
    return {"years": results, "sheets_built": built, "sheets_deleted": len(deleted)}


def write_past_icons(
    year: int, objs: objs_type, fetch: Optional[Fetch] = None, bucket: Any = None
) -> Dict[str, Any]:
    """A past season's icon files, at its reprocess, from the reprocess's own
    objects: a full fetch of the season's avatars. A store call that fails
    is recorded with the file's path (src/google/icons.py) and raised, so the
    reprocess fails (F1.1)."""
    return update_icons(
        year,
        list(objs[2].keys()),
        {te.team for te in objs[3].values()},
        {ty.team for ty in objs[1].values()},
        True,
        fetch,
        bucket,
    )
