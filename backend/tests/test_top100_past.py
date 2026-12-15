"""The top-100 file for every past and trailing season (page-load contract
3.1): rendered with the season's other pages by render_site_blobs, so it is
published under the year epoch for a past season and versioned in the index
for the trailing one."""

import gzip
import zlib
from copy import deepcopy

import orjson
import pytest

import src.google.parquet as parquet
import src.google.snapshot as snapshot
import src.google.storage as storage
import src.google.trailing_publish as tp
from src.db.models import Team, TeamYear, Year
from src.google import year_epoch
from src.google.publish import MANIFEST_OBJECT, Manifest
from tests.fake_gcs import FakeBucket
from tests.test_trailing_cycle import TEAMS, Y, make_source

PAST = 2024
TOP = f"team_years/{PAST}.limit=100.metric=epa"


def past_objs():
    """110 counted teams, epa descending in steps of 1 with a tie at 160, and
    one high-epa team with no matches (count 0), which the season list
    leaves out."""
    tys = {}
    for i in range(110):
        epa = 160.0 if i in (40, 41) else 200.0 - i
        tys[f"{i + 1}_{PAST}"] = TeamYear(team=i + 1, year=PAST, count=1, epa=epa)
    tys[f"9000_{PAST}"] = TeamYear(team=9000, year=PAST, count=0, epa=999.0)
    return (Year(year=PAST), tys, {}, {}, {}, {})


def decode(data):
    return orjson.loads(zlib.decompress(data))


@pytest.fixture
def bucket(monkeypatch):
    b = FakeBucket()
    for module in (storage, parquet, snapshot):
        monkeypatch.setattr(module, "_bucket", lambda: b)
    return b


def test_render_site_blobs_adds_the_top_100_file():
    objs = past_objs()
    rendered = storage.render_site_blobs(PAST, objs, [Team(team=1, name="one")])
    top = decode(rendered[TOP])
    full = decode(rendered[f"team_years/{PAST}"])
    assert "unsettled" not in top and "unsettled" not in full
    assert top["year"] == full["year"]
    teams = [r["team"] for r in top["team_years"]]
    assert len(teams) == 100 and 9000 not in teams
    # Highest epa first; the tied pair at 160 keeps its input order.
    kept = sorted(full["team_years"], key=lambda r: -r["epa"]["total_points"])
    assert teams == [r["team"] for r in kept[:100]]
    assert teams.index(41) < teams.index(42)
    assert top["team_years"][0] == full["team_years"][0]


def test_a_past_season_advances_once_and_then_stays_unchanged(bucket):
    objs = past_objs()
    before = storage.render_site_blobs(PAST, objs, [])
    before.pop(TOP)
    assert year_epoch.publish_past_year(PAST, before) == "gap_filled"
    rendered = storage.render_site_blobs(PAST, objs, [])
    assert year_epoch.publish_past_year(PAST, rendered) == "advanced"
    assert year_epoch.publish_past_year(PAST, storage.render_site_blobs(PAST, objs, [])) == "unchanged"
    m = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    epoch = m.hist_epochs[str(PAST)]
    assert bucket.objects[f"hist/{epoch}/{TOP}"] == rendered[TOP]


def test_the_trailing_publish_writes_it_versioned_in_the_index(bucket, mirror, trailing_open):
    tp.trailing_publish(Y, make_source(), deepcopy(TEAMS))
    m = Manifest.from_json(gzip.decompress(bucket.objects[MANIFEST_OBJECT]))
    path = f"team_years/{Y}.limit=100.metric=epa"
    key = m.blobs[path]
    assert key.startswith(f"v2/{path}.")
    assert mirror.objects[key + ".bin"] == bucket.objects[key]
    # A live season's top-100 file carries its windows (F6.3).
    assert "unsettled" in decode(bucket.objects[key])
