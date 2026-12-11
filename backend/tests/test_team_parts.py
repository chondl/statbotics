"""The R2 site index split (contract 3.3): per-team entries leave the index
into part files by team number; everything else stays in manifest.bin."""

import json
import zlib
from pathlib import Path

from src.google import team_parts
from src.google.publish import Manifest

DECLARED = json.loads(
    (Path(__file__).parent / "data" / "prepared_files.json").read_text()
)


def decode(data: bytes):
    return json.loads(zlib.decompress(data))


def test_starts_match_the_declared_list():
    assert team_parts.TEAM_PART_STARTS == DECLARED["team_part_starts"]


def test_part_start_uses_low_sixteen_bits():
    assert team_parts.team_part_start(0) == 0
    assert team_parts.team_part_start(999) == 0
    assert team_parts.team_part_start(1000) == 1000
    assert team_parts.team_part_start(6238) == 6000
    assert team_parts.team_part_start(10999) == 10000
    assert team_parts.team_part_start(25000) == 10000
    # 604B is packed as (1 << 16) | 604: its part is 604's.
    assert team_parts.team_part_start((1 << 16) | 604) == 0
    assert team_parts.team_part_start((2 << 16) | 4414) == 4000


def test_team_of_path():
    assert team_parts.team_of_path("team/6238") == 6238
    assert team_parts.team_of_path("team/6238/2026") == 6238
    assert team_parts.team_of_path("team/66140/2026") == 66140
    assert team_parts.team_of_path("teams/all") is None
    assert team_parts.team_of_path("team_years/2026") is None
    assert team_parts.team_of_path("team_to_events") is None
    assert team_parts.team_of_path("event/2026casj") is None


def manifest():
    return Manifest(
        cycle="2027-03-20T17:31:02.412000+00:00",
        hist_epoch=2,
        hist_epochs={"2025": 4},
        trailing_year=2026,
        blobs={
            "events/2027": "v2/events/2027.aaaaaaaaaaaa",
            "teams/all": "v2/teams/all.bbbbbbbbbbbb",
            "team/254": "v2/team/254.cccccccccccc",
            "team/1678": "v2/team/1678.dddddddddddd",
            "team/1678/2026": "v2/team/1678/2026.eeeeeeeeeeee",
            "team/66140": "v2/team/66140.ffffffffffff",
            "parquet/2027/matches.parquet": "v2/parquet/2027/matches.parquet.111111111111",
        },
    )


def test_index_moves_team_entries_into_parts_and_drops_parquet():
    index, parts = team_parts.build_r2_index(manifest())
    body = decode(index)
    assert body["schema"] == 2
    assert body["cycle"] == "2027-03-20T17:31:02.412000+00:00"
    assert body["hist_epoch"] == 2 and body["hist_epochs"] == {"2025": 4}
    assert body["trailing_year"] == 2026 and body["chain_pending"] is False
    assert body["blobs"] == {
        "events/2027": "v2/events/2027.aaaaaaaaaaaa",
        "teams/all": "v2/teams/all.bbbbbbbbbbbb",
    }
    # One part per start, always, so every team resolves to some part.
    assert sorted(int(s) for s in body["team_parts"]) == team_parts.TEAM_PART_STARTS
    assert set(body["team_parts"].values()) == set(parts)

    by_start = {decode(data)["start"]: decode(data) for data in parts.values()}
    assert by_start[0] == {
        "start": 0,
        "end": 1000,
        "blobs": {
            "team/254": "v2/team/254.cccccccccccc",
            "team/66140": "v2/team/66140.ffffffffffff",
        },
    }
    assert by_start[1000]["blobs"] == {
        "team/1678": "v2/team/1678.dddddddddddd",
        "team/1678/2026": "v2/team/1678/2026.eeeeeeeeeeee",
    }
    assert by_start[10000]["end"] is None and by_start[10000]["blobs"] == {}
    for key in parts:
        assert key.startswith("v2/manifest/teams/")


def test_part_keys_are_content_addressed():
    _, a = team_parts.build_r2_index(manifest())
    m = manifest()
    m.blobs["team/1678"] = "v2/team/1678.999999999999"
    _, b = team_parts.build_r2_index(m)
    changed = set(b) - set(a)
    assert len(changed) == 1 and next(iter(changed)).startswith("v2/manifest/teams/1000.")


def test_resolve_follows_the_frontend_rule():
    index, parts = team_parts.build_r2_index(manifest())
    body = decode(index)
    part_bodies = {key: decode(data) for key, data in parts.items()}

    def read_part(key):
        return part_bodies[key]

    resolve = team_parts.resolve_r2
    assert resolve("events/2027", body, read_part, curr_year=2027) == (
        "v2/events/2027.aaaaaaaaaaaa"
    )
    assert resolve("team/1678/2026", body, read_part, curr_year=2027) == (
        "v2/team/1678/2026.eeeeeeeeeeee"
    )
    assert resolve("team/66140", body, read_part, curr_year=2027) == (
        "v2/team/66140.ffffffffffff"
    )
    # A past year goes to hist under its year epoch, never to a part.
    assert resolve("team/254/2025", body, read_part, curr_year=2027) == (
        "hist/4/team/254/2025"
    )
    assert resolve("event/2019casj", body, read_part, curr_year=2027) == (
        "hist/2/event/2019casj"
    )
    assert resolve("team/9999", body, read_part, curr_year=2027) is None
