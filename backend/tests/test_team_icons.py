"""Team icons (items 5, 6) over recorded TBA media answers
(tests/data/tba/, see be2-recordings.json): avatars re-saved as lossless WebP
with exact pixels and nothing attached; the white-avatar flag; validation;
icon files split by team number; the fallback year, 2018 for older seasons;
B-team mapping; an icon file is rewritten only when an avatar in it changed."""

import base64
import io
import json
import zlib
from pathlib import Path

import pytest
from PIL import Image

from src.data import avatars
from src.google import icons, site_store
from src.google.team_parts import TEAM_PART_STARTS
from tests.fake_gcs import FakeBucket

TBA = Path(__file__).parent / "data" / "tba"


def _answer(name):
    return json.loads((TBA / name).read_text())


CASCMP = _answer("event__2026cascmp__team_media.json")
MEDIA_4414 = _answer("team__frc4414__media__2026.json")
MEDIA_2659 = _answer("team__frc2659__media__2026.json")
MEDIA_6814 = _answer("team__frc6814__media__2026.json")


def _png(team_media, team):
    (b64,) = [
        m["details"]["base64Image"]
        for m in team_media
        if m["type"] == "avatar" and m["team_keys"] == [f"frc{team}"]
    ]
    return b64


def _pixels(data: bytes):
    im = Image.open(io.BytesIO(data))
    im.load()
    return list(im.convert("RGBA").getdata())


def _webp_bytes(entry):
    prefix = "data:image/webp;base64,"
    assert entry["icon"].startswith(prefix)
    return base64.b64decode(entry["icon"][len(prefix) :])


# ------------------------------------------------------------ one avatar


def test_extracts_every_avatar_of_an_event_answer():
    found = avatars.extract_avatars(CASCMP)
    assert len(found) == 59
    assert 4414 in found and 2659 not in found
    assert avatars.extract_avatars(MEDIA_2659) == {}


def test_icon_keeps_exact_pixels_as_lossless_webp():
    for team, b64 in list(avatars.extract_avatars(CASCMP).items())[:20]:
        entry = avatars.make_icon(b64)
        assert entry is not None, team
        assert _pixels(_webp_bytes(entry)) == _pixels(base64.b64decode(b64))


def test_icon_drops_the_attached_color_profile():
    b64 = _png(MEDIA_6814, 6814)
    assert len(base64.b64decode(b64)) > 27000  # as TBA sends it
    entry = avatars.make_icon(b64)
    webp = _webp_bytes(entry)
    assert len(webp) < 2000
    for chunk in (b"ICCP", b"EXIF", b"XMP "):
        assert chunk not in webp
    assert _pixels(webp) == _pixels(base64.b64decode(b64))


def test_jpeg_avatars_are_taken_too():
    # 4415 and 5136 send JPEG (observed in the 2026cascmp answer).
    found = avatars.extract_avatars(CASCMP)
    for team in (4415, 5136):
        assert base64.b64decode(found[team])[:3] == b"\xff\xd8\xff"
        entry = avatars.make_icon(found[team])
        assert entry is not None
        assert _pixels(_webp_bytes(entry)) == _pixels(base64.b64decode(found[team]))
    assert all(avatars.make_icon(b) is not None for b in found.values())


def test_white_avatar_flag():
    assert avatars.make_icon(_png(MEDIA_4414, 4414))["white"] is True
    flags = [avatars.make_icon(b)["white"] for b in avatars.extract_avatars(CASCMP).values()]
    assert 0 < sum(flags) <= 5  # about 3 in 100


def _encoded(img, fmt="PNG"):
    out = io.BytesIO()
    img.save(out, fmt)
    return base64.b64encode(out.getvalue()).decode()


def test_validation_refuses_wrong_size_oversized_and_non_png():
    assert avatars.make_icon(_encoded(Image.new("RGBA", (41, 40), "red"))) is None
    assert avatars.make_icon(_encoded(Image.new("RGBA", (40, 40), "red"), "GIF")) is None
    assert avatars.make_icon(_encoded(Image.new("RGB", (40, 41), "red"), "JPEG")) is None
    assert avatars.make_icon("not base64 at all!") is None
    big = base64.b64decode(_png(MEDIA_6814, 6814)) + b"\0" * avatars.MAX_AVATAR_BYTES
    assert avatars.make_icon(base64.b64encode(big).decode()) is None
    assert avatars.make_icon(_encoded(Image.new("RGBA", (40, 40), "red"))) is not None


def test_an_avatar_whose_header_is_good_but_whose_picture_cannot_be_decoded_is_refused():
    """D5: the header checks pass (PNG, IHDR, 40 x 40), so only decoding
    finds the truncated picture data."""
    whole = base64.b64decode(_encoded(Image.effect_noise((40, 40), 64).convert("RGBA")))
    truncated = whole[: len(whole) // 2]
    assert truncated[:8] == avatars.PNG_SIGNATURE and truncated[12:16] == b"IHDR"
    assert avatars.make_icon(base64.b64encode(truncated).decode()) is None


# ---------------------------------------------------------- icon files


class FakeTBA:
    """Replays recorded answers by path; etags as TBA sends them."""

    def __init__(self, answers):
        self.answers = dict(answers)
        self.etags = {p: f'W/"{i}"' for i, p in enumerate(self.answers)}
        self.calls = []

    def change(self, path, answer):
        self.answers[path] = answer
        self.etags[path] = self.etags[path] + "x"

    def __call__(self, path, etag):
        self.calls.append((path, etag))
        if path not in self.answers:
            return False, None
        if etag is not None and etag == self.etags[path]:
            return True, etag
        return self.answers[path], self.etags[path]


def _part(year, start):
    """One icon file as R2 holds it (the conftest's fake mirror)."""
    return json.loads(zlib.decompress(site_store.FAKE.objects[f"icons/{year}/{start}.bin"]))


def _icon_objects():
    return {k: v for k, v in site_store.FAKE.objects.items() if k.startswith("icons/")}


B_4414 = (1 << 16) | 4414  # 4414B


def _run(bucket, tba, year=2026, full=False, teams=None):
    teams = teams or {4414, 2659, 254, B_4414}
    return avatars.update_icons(
        year,
        event_keys=["2026cascmp"],
        event_teams={4414, 2659, B_4414},
        all_teams=teams,
        full=full,
        fetch=tba,
        bucket=bucket,
    )


def _tba():
    return FakeTBA(
        {
            "event/2026cascmp/team_media": CASCMP,
            "team/frc254/media/2026": MEDIA_2659,  # 254 here: no avatar
        }
    )


def test_icon_files_split_by_team_number(mirror):
    _run(FakeBucket(), _tba())
    names = sorted(_icon_objects())
    assert names == sorted(f"icons/2026/{s}.bin" for s in TEAM_PART_STARTS)
    part = _part(2026, 4000)
    assert part["year"] == 2026 and part["start"] == 4000
    assert part["teams"]["4414"]["white"] is True
    assert all(
        mirror.metadata[k]["cache_control"] == "public, max-age=86400" for k in names
    )


def test_icon_files_are_read_and_written_in_r2_only_an_earlier_seasons_are_read_for_a_team_without_an_avatar(
    mirror,
):
    """F3.5: the icon files' one home is the site bucket. Google's storage
    holds an older, different 2025 file; the run reads R2's, and writes
    nothing under icons/ to Google."""
    bucket = FakeBucket()
    in_r2 = avatars.make_icon(_png(MEDIA_6814, 6814))
    icons.write_icon_files(2025, {2659: in_r2})
    stale = {"year": 2025, "start": 2000, "teams": {"2659": {"icon": "x", "white": False}}}
    bucket.put("icons/2025/2000", zlib.compress(json.dumps(stale).encode()))
    uploads = len(bucket.uploads)

    _run(bucket, _tba())

    assert _part(2026, 2000)["teams"]["2659"] == in_r2
    assert [n for n in bucket.uploads[uploads:] if n.startswith("icons/")] == []
    assert icons.read_icon_files(2025) == {"2659": in_r2}
    assert icons.read_icon_files(2024) is None


def test_a_refused_avatar_keeps_the_latest_earlier_icon_and_is_logged(mirror, capsys):
    """F10.2 (D5, kept): an avatar TBA sends that make_icon refuses leaves
    the team its latest earlier icon, and the refusal is logged."""
    earlier = avatars.make_icon(_png(MEDIA_6814, 6814))
    icons.write_icon_files(2025, {4414: earlier})
    refused = json.loads(json.dumps(CASCMP))
    for m in refused:
        if m["type"] == "avatar" and m["team_keys"] == ["frc4414"]:
            m["details"]["base64Image"] = _encoded(Image.new("RGBA", (41, 40), "blue"))
    tba = FakeTBA({"event/2026cascmp/team_media": refused, "team/frc254/media/2026": MEDIA_2659})

    _run(FakeBucket(), tba)

    assert _part(2026, 4000)["teams"]["4414"] == earlier
    assert "ICONS 2026 refused avatar of team 4414" in capsys.readouterr().out


def test_b_team_shows_its_team_icon_and_no_avatar_means_no_key(mirror):
    _run(FakeBucket(), _tba())
    part = _part(2026, 4000)
    assert part["teams"][str(B_4414)] == part["teams"]["4414"]
    assert "2659" not in _part(2026, 2000)["teams"]
    assert "254" not in _part(2026, 0)["teams"]


def test_team_at_no_event_is_fetched_by_team(mirror):
    tba = _tba()
    _run(FakeBucket(), tba)
    paths = [p for p, _ in tba.calls]
    assert paths == ["event/2026cascmp/team_media", "team/frc254/media/2026"]
    assert _icon_objects()


def test_unchanged_avatars_rewrite_nothing_and_send_etags(mirror):
    bucket, tba = FakeBucket(), _tba()
    _run(bucket, tba)
    puts = len(mirror.puts)
    tba.calls.clear()
    result = _run(bucket, tba)
    assert all(etag is not None for _, etag in tba.calls)
    assert [k for k in mirror.puts[puts:] if k.startswith("icons/")] == []
    assert result["written"] == []


def test_a_changed_avatar_rewrites_only_its_file(mirror):
    bucket, tba = FakeBucket(), _tba()
    _run(bucket, tba)
    before = _icon_objects()
    changed = json.loads(json.dumps(CASCMP))
    for m in changed:
        if m["type"] == "avatar" and m["team_keys"] == ["frc4414"]:
            m["details"]["base64Image"] = _encoded(Image.new("RGBA", (40, 40), "blue"))
    tba.change("event/2026cascmp/team_media", changed)
    result = _run(bucket, tba)
    after = _icon_objects()
    assert [n for n in after if after[n] != before[n]] == ["icons/2026/4000.bin"]
    assert result["written"] == ["icons/2026/4000"]


@pytest.mark.parametrize("code, kind", [(404, None), (401, "tba-rejected"), (403, "tba-rejected"), (503, None)])
def test_an_error_answer_to_a_media_read_keeps_every_icon(
    mirror, monkeypatch, tmp_path, failures_seen, code, kind
):
    """No error answer from TBA removes a published icon (the owner's
    decision, Tue 2026-12-15); a refused key is a failure (tba-rejected).
    The reads go through read_tba.get_media and tba_main.read_answer."""
    from src import failures
    from tests.fake_tba import FakeTBA as RepoFakeTBA

    bucket = FakeBucket()
    _run(bucket, _tba())
    before = _icon_objects()

    fake = RepoFakeTBA.install(monkeypatch, tmp_path)
    for path in ("event/2026cascmp/team_media", "team/frc254/media/2026"):
        fake.status(path, code)
    for full in (False, True):
        with failures.run("job-icon-update", long=True) as run:
            avatars.update_icons(
                2026,
                event_keys=["2026cascmp"],
                event_teams={4414, 2659, B_4414},
                all_teams={4414, 2659, 254, B_4414},
                full=full,
                bucket=bucket,
            )
        assert _icon_objects() == before
        assert run.failed is (kind is not None)
    if kind is not None:
        assert ("job-icon-update", "fail", kind, None) in failures_seen


def test_full_fetch_sends_no_etag(mirror):
    bucket, tba = FakeBucket(), _tba()
    _run(bucket, tba)
    tba.calls.clear()
    _run(bucket, tba, full=True)
    assert all(etag is None for _, etag in tba.calls)


def test_a_season_without_an_avatar_uses_the_latest_earlier_one(mirror):
    entry = avatars.make_icon(_png(MEDIA_6814, 6814))
    icons.write_icon_files(2025, {2659: entry})
    _run(FakeBucket(), _tba())
    assert _part(2026, 2000)["teams"]["2659"] == entry


def test_seasons_before_2018_use_2018_icons_without_fetching(mirror):
    entry = avatars.make_icon(_png(MEDIA_4414, 4414))
    icons.write_icon_files(2018, {4414: entry})
    tba = _tba()
    avatars.update_icons(
        2012,
        event_keys=["2012casj"],
        event_teams={4414},
        all_teams={4414, 254},
        full=True,
        fetch=tba,
        bucket=FakeBucket(),
    )
    assert tba.calls == []
    assert _part(2012, 4000)["teams"] == {"4414": entry}
    assert _part(2012, 0)["teams"] == {}


def test_a_past_seasons_icon_write_failure_is_recorded_and_fails_the_reprocess(
    mirror, failures_seen
):
    """M29 (F1.1): a store write that fails at a past season's reprocess is
    recorded with the file's path and stops the reprocess."""
    from src import failures
    from src.data.utils import create_objs

    def refuse(key):
        if key.startswith("icons/2018/"):
            raise OSError("R2 down")

    mirror.before_put.append(refuse)
    objs = create_objs(2018)
    tba = FakeTBA({})
    with pytest.raises(site_store.MirrorWriteError):
        with failures.run("job-reprocess", long=True, season=2018):
            avatars.write_past_icons(2018, objs, fetch=tba, bucket=FakeBucket())
    assert ("job-reprocess", "fail", "write-failed", "icons/2018/0") in failures_seen
    assert ("job-reprocess", "fail", "run-failed", "2018") in failures_seen


def test_a_failed_icon_file_read_is_recorded_and_raises(mirror, failures_seen, monkeypatch):
    from src import failures

    def broken(key):
        raise OSError("R2 down")

    monkeypatch.setattr(mirror, "get", broken)
    with pytest.raises(OSError):
        with failures.run("job-icon-update", long=True):
            icons.read_icon_files(2025)
    assert ("job-icon-update", "fail", "read-failed", "icons/2025/0") in failures_seen


def test_a_season_with_some_icon_files_missing_records_the_first_missing_and_raises(
    mirror, failures_seen
):
    """Stop / carry-on A17: every write writes all 11 icon files, so a season
    holding some and not others lost one. That is read-failed naming the
    first missing file, and the icon job stops; with none at all the season
    has no icon files (None)."""
    import json
    import zlib

    from src import failures
    from src.google import site_store
    from src.google.team_parts import TEAM_PART_STARTS

    assert icons.read_icon_files(2025) is None
    for start in TEAM_PART_STARTS:
        body = zlib.compress(json.dumps({"teams": {str(start + 1): {"icon": "x"}}}).encode())
        site_store.mirror_put(icons.icon_key(2025, start), body, site_store.IMMUTABLE_CACHE)
    assert len(icons.read_icon_files(2025)) == len(TEAM_PART_STARTS)
    gone = [icons.icon_key(2025, s) for s in TEAM_PART_STARTS[3:5]]
    for key in gone:
        del mirror.objects[f"{key}.bin"]
    with pytest.raises(LookupError, match="icon files missing"):
        with failures.run("job-icon-update", long=True):
            icons.read_icon_files(2025)
    assert ("job-icon-update", "fail", "read-failed", gone[0]) in failures_seen


def test_an_avatar_with_a_team_key_that_is_not_a_team_number_raises():
    media = [{"type": "avatar", "team_keys": ["frcabc"], "details": {"base64Image": "AA=="}}]
    with pytest.raises(ValueError):
        avatars.extract_avatars(media)


def test_daily_job_route(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import src.data.router as dr

    seen = []
    monkeypatch.setattr(
        avatars, "update_live_icons", lambda full=None: seen.append(full) or {"years": []}
    )
    app = FastAPI()
    app.include_router(dr.data_router, prefix="/v3/data")
    client = TestClient(app)
    assert client.get("/v3/data/update_icons").json() == {"status": "success", "years": []}
    client.get("/v3/data/update_icons?full=true")
    assert seen == [None, True]


def test_live_seasons_job_writes_the_trailing_season_first(monkeypatch, trailing_open):
    # The current season's teams without an avatar take the trailing season's
    # icon, so the trailing season's files must exist first, on the first run.
    from src import constants

    monkeypatch.setattr(constants, "CURR_YEAR", 2027)
    assert avatars.live_years() == [2026, 2027]


def test_live_seasons_job_runs_full_once_a_week(monkeypatch, mirror):
    bucket, tba = FakeBucket(), _tba()
    runs = []

    def fake_update(year, event_keys, event_teams, all_teams, full, fetch, bucket, now):
        runs.append((year, full))
        return {"year": year, "full": full, "written": []}

    monkeypatch.setattr(avatars, "update_icons", fake_update)
    monkeypatch.setattr(avatars, "_season_rows", lambda year: ([], set(), set()))
    monkeypatch.setattr(avatars, "live_years", lambda: [2027])
    from datetime import datetime, timezone

    t0 = datetime(2027, 3, 1, tzinfo=timezone.utc)
    avatars.update_live_icons(fetch=tba, bucket=bucket, now=t0)
    avatars.update_live_icons(fetch=tba, bucket=bucket, now=t0.replace(day=3))
    avatars.update_live_icons(fetch=tba, bucket=bucket, now=t0.replace(day=8))
    assert runs == [(2027, True), (2027, False), (2027, True)]
