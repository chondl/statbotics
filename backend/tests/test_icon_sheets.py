"""Icon sheets (page-load contract 3.1, 5): one lossless WebP per season and
team part holding the icons of the teams that have one, 32 columns of 40 px
cells, at a content-hashed address, and a sheet index mapping each team to its
cell. The browser decodes the image; no icon is decompressed in script."""

import base64
import hashlib
import io
import json
import zlib
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

import src.google.storage as storage
from src.data import avatars
from src.google import icons, site_store
from src.google.team_parts import TEAM_PART_STARTS
from tests.fake_gcs import FakeBucket

B_4414 = (1 << 16) | 4414  # 4414B


def icon(color, size=(40, 40)):
    out = io.BytesIO()
    Image.new("RGBA", size, color).save(out, "PNG")
    entry = avatars.make_icon(base64.b64encode(out.getvalue()).decode("ascii"))
    assert entry is not None
    return entry


RED, BLUE, WHITE = icon("red"), icon("blue"), icon((255, 255, 255, 255))


def pixels(data):
    im = Image.open(io.BytesIO(data))
    im.load()
    return im.convert("RGBA")


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: b)
    return b


def index_of(bucket, year, start):
    return json.loads(zlib.decompress(bucket.objects[f"icon_sheets/{year}/{start}"]))


def test_cells_pack_only_teams_with_an_icon_32_columns_of_40_px():
    entries = {4000 + i: icon((i, 0, 0, 255)) for i in range(40)}
    data, index = icons.build_sheet(2027, 4000, entries)
    assert index["year"] == 2027 and index["start"] == 4000
    assert index["size"] == 40 and index["cols"] == 32
    assert sorted(index["teams"], key=int) == [str(t) for t in sorted(entries)]
    assert [index["teams"][str(4000 + i)][0] for i in range(40)] == list(range(40))
    im = pixels(data)
    assert im.size == (32 * 40, 2 * 40)
    # Slot 33 is row 1, column 1: its cell holds team 4033's colour.
    assert im.getpixel((1 * 40 + 5, 1 * 40 + 5)) == (33, 0, 0, 255)
    # Past the last slot the sheet is transparent.
    assert im.getpixel((10 * 40 + 5, 1 * 40 + 5))[3] == 0
    # Teams of other parts are not in this sheet.
    _, other = icons.build_sheet(2027, 0, entries)
    assert other["teams"] == {}


def test_identical_icons_share_a_cell():
    _, index = icons.build_sheet(2027, 4000, {4414: RED, B_4414: RED, 4400: BLUE})
    assert index["teams"]["4414"][0] == index["teams"][str(B_4414)][0]
    assert index["teams"]["4400"] == [0, 0]
    assert index["teams"]["4414"] == [1, 0]


def test_white_is_1_for_white_icons():
    _, index = icons.build_sheet(2027, 4000, {4414: WHITE, 4400: RED})
    assert WHITE["white"] is True
    assert index["teams"]["4414"][1] == 1 and index["teams"]["4400"][1] == 0


def test_the_sheet_name_is_the_hash_of_its_bytes():
    data, index = icons.build_sheet(2027, 4000, {4414: RED})
    assert index["sheet"] == f"icon_sheets/2027/4000.{hashlib.sha256(data).hexdigest()[:12]}"
    # An empty part still has a sheet: one row of transparent cells.
    empty, e_index = icons.build_sheet(2027, 5000, {})
    assert pixels(empty).size == (32 * 40, 40) and e_index["teams"] == {}


def test_bytes_stable_for_an_unchanged_set():
    entries = {4414: RED, 4400: BLUE, B_4414: RED}
    assert icons.build_sheet(2027, 4000, entries) == icons.build_sheet(2027, 4000, dict(entries))


def test_the_sheet_is_written_before_its_index_and_an_existing_sheet_is_not_written_again(
    bucket, mirror
):
    written = icons.write_sheets(2027, {4414: RED, 254: BLUE}, bucket)
    assert written == [f"icon_sheets/2027/{s}" for s in TEAM_PART_STARTS]
    index = index_of(bucket, 2027, 4000)
    sheet = index["sheet"] + ".webp"
    assert mirror.puts.index(sheet) < mirror.puts.index("icon_sheets/2027/4000.bin")
    assert bucket.uploads.index(sheet) < bucket.uploads.index("icon_sheets/2027/4000")
    assert mirror.objects[sheet] == bucket.objects[sheet]
    assert mirror.metadata[sheet] == {
        "cache_control": "public, max-age=31536000, immutable",
        "content_type": "image/webp",
    }
    assert bucket.metadata[sheet]["content_type"] == "image/webp"
    assert bucket.metadata["icon_sheets/2027/4000"]["cache_control"] == "public, max-age=86400"
    assert mirror.objects["icon_sheets/2027/4000.bin"] == bucket.objects["icon_sheets/2027/4000"]
    data, _ = icons.build_sheet(2027, 4000, {4414: RED})
    assert site_store.put_image(sheet, data, bucket) is False
    # Nothing changed: nothing is written again.
    puts, uploads = len(mirror.puts), len(bucket.uploads)
    assert icons.write_sheets(2027, {4414: RED, 254: BLUE}, bucket) == []
    assert len(mirror.puts) == puts and len(bucket.uploads) == uploads


def test_sheets_are_built_from_the_r2_icon_files(bucket, mirror, monkeypatch):
    """F3.5: a season with icon files in R2 and no sheets gets its sheets
    from R2's files; an icon file left in Google's storage is not read."""

    monkeypatch.setattr(avatars, "live_years", lambda: [])
    icons.write_icon_files(2019, {4414: RED})
    stale = {"year": 2020, "start": 4000, "teams": {"4414": BLUE}}
    bucket.put("icons/2020/4000", zlib.compress(json.dumps(stale).encode()))
    avatars.update_live_icons(fetch=lambda path, etag: (False, None), bucket=bucket)
    assert index_of(bucket, 2019, 4000)["teams"] == {"4414": [0, 0]}
    assert "icon_sheets/2020/4000" not in bucket.objects
    assert icons.sheets_for_seasons_without(bucket) == []


def test_the_icon_job_writes_sheets_with_the_icon_files(bucket, mirror):
    # A season before 2018 takes 2018's icons: no fetch at all.
    icons.write_icon_files(2018, {4414: RED})
    result = avatars.update_icons(2012, [], set(), {4414, 254}, True, bucket=bucket)
    assert result["sheets"] == [f"icon_sheets/2012/{s}" for s in TEAM_PART_STARTS]
    assert index_of(bucket, 2012, 4000)["teams"] == {"4414": [0, 0]}
    assert index_of(bucket, 2012, 0)["teams"] == {}


def test_the_icon_job_builds_sheets_for_a_season_with_icon_files_and_no_sheets(
    bucket, mirror, monkeypatch
):
    def no_tba(path, etag):
        raise AssertionError(f"reached TBA: {path}")

    monkeypatch.setattr(avatars, "live_years", lambda: [])
    icons.write_icon_files(2019, {4414: RED, 254: BLUE})
    avatars.update_live_icons(fetch=no_tba, bucket=bucket)
    assert index_of(bucket, 2019, 4000)["teams"] == {"4414": [0, 0]}
    assert index_of(bucket, 2019, 0)["teams"] == {"254": [0, 0]}
    # A second run finds the sheets and writes nothing.
    uploads = len(bucket.uploads)
    avatars.update_live_icons(fetch=no_tba, bucket=bucket)
    assert [n for n in bucket.uploads[uploads:] if n.startswith("icon_sheets/")] == []


def test_a_season_holding_only_some_of_its_sheet_indexes_is_repaired(bucket, mirror):
    # A reprocess whose write_sheets failed part way.
    icons.write_icon_files(2019, {4414: RED, 254: BLUE})
    icons.write_sheets(2019, {4414: RED, 254: BLUE}, bucket)
    lost = [icons.sheet_index_key(2019, s) for s in TEAM_PART_STARTS[5:]]
    for key in lost:
        del bucket.objects[key]
    assert icons.sheets_for_seasons_without(bucket) == [2019]
    assert all(key in bucket.objects for key in lost)
    assert index_of(bucket, 2019, 4000)["teams"] == {"4414": [0, 0]}
    assert icons.sheets_for_seasons_without(bucket) == []


def replaced_long_after_written(bucket, written_at, replaced_at):
    """A sheet (and its index) written at ``written_at``, replaced by a new
    sheet and index at ``replaced_at``. Returns (old sheet, new sheet)."""
    icons.write_sheets(2027, {4414: RED}, bucket)
    old_sheet = index_of(bucket, 2027, 4000)["sheet"] + ".webp"
    for start in TEAM_PART_STARTS:
        bucket.created[icons.sheet_index_key(2027, start)] = written_at
    for name in [n for n in bucket.objects if n.endswith(".webp")]:
        bucket.created[name] = written_at
    icons.write_sheets(2027, {4414: BLUE}, bucket)
    new_sheet = index_of(bucket, 2027, 4000)["sheet"] + ".webp"
    assert old_sheet != new_sheet
    bucket.created[new_sheet] = replaced_at
    bucket.created[icons.sheet_index_key(2027, 4000)] = replaced_at
    return old_sheet, new_sheet


def test_a_sheet_written_long_ago_and_replaced_now_stays_for_the_grace_after_the_replacement(
    bucket, mirror
):
    """Tue 12-15: a sheet three days old was deleted on the run that replaced
    its index, while Cloudflare still served the old index naming it. The
    grace counts from when the index stopped naming the sheet."""
    written_at = datetime(2027, 3, 1, tzinfo=timezone.utc)
    replaced_at = written_at + timedelta(days=30)
    old_sheet, new_sheet = replaced_long_after_written(bucket, written_at, replaced_at)

    assert icons.gc_sheets(bucket, now=replaced_at) == []
    assert icons.gc_sheets(bucket, now=replaced_at + icons.SHEET_GRACE - timedelta(seconds=1)) == []
    assert old_sheet in bucket.objects and old_sheet in mirror.objects

    assert icons.gc_sheets(bucket, now=replaced_at + icons.SHEET_GRACE) == [old_sheet]
    assert old_sheet not in bucket.objects and old_sheet not in mirror.objects
    assert new_sheet in bucket.objects and new_sheet in mirror.objects


def test_a_sheet_its_index_names_is_never_deleted(bucket, mirror):
    written_at = datetime(2027, 3, 1, tzinfo=timezone.utc)
    replaced_at = written_at + timedelta(days=30)
    old_sheet, new_sheet = replaced_long_after_written(bucket, written_at, replaced_at)
    assert icons.gc_sheets(bucket, now=replaced_at + timedelta(days=1000)) == [old_sheet]
    assert new_sheet in bucket.objects and new_sheet in mirror.objects
    assert icons.gc_sheets(bucket, now=replaced_at + timedelta(days=2000)) == []


def test_a_new_sheet_not_yet_named_is_not_deleted_under_an_old_index(bucket, mirror):
    """A run that wrote its image and has not yet written its index: the
    image is younger than the grace, so the collection leaves it."""
    written_at = datetime(2027, 3, 1, tzinfo=timezone.utc)
    icons.write_sheets(2027, {4414: RED}, bucket)
    named = index_of(bucket, 2027, 4000)["sheet"] + ".webp"
    for name in list(bucket.objects):
        bucket.created[name] = written_at
    data, index = icons.build_sheet(2027, 4000, {4414: BLUE})
    pending = index["sheet"] + ".webp"
    site_store.put_image(pending, data, bucket)
    now = written_at + timedelta(days=30)
    bucket.created[pending] = now
    assert icons.gc_sheets(bucket, now=now + icons.SHEET_GRACE - timedelta(seconds=1)) == []
    assert pending in bucket.objects and named in bucket.objects


def test_the_grace_covers_cloudflares_and_a_browsers_copy_of_the_index(bucket, mirror):
    """The grace is the index's cache lifetime twice over (Cloudflare's copy,
    then a browser's), read from the header the index is written with, so
    the two cannot drift apart."""
    icons.write_sheets(2027, {4414: RED}, bucket)
    key = icons.sheet_index_key(2027, 4000)
    for header in (
        bucket.metadata[key]["cache_control"],
        mirror.metadata[key + ".bin"]["cache_control"],
    ):
        max_age = int(header.split("max-age=")[1].split(",")[0])
        assert icons.SHEET_GRACE >= timedelta(seconds=2 * max_age)
