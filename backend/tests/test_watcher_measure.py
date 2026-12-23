"""The measurement entry's choices of what to write and where (backend/watcher_measure): the
qualification-like set is made like the qualification score's changed files, and no key or
listing leaves the `measure/` prefix of the rehearsal's site bucket."""
import pytest

from watcher_measure import select


def render(events=400, teams=2000, others=40):
    files = {}
    for i in range(events):
        files[f"event/2026e{i:04d}"] = b"e" * 30
    for i in range(teams):
        files[f"team/{i}"] = b"t" * 3
    for i in range(others):
        files[f"team_years/2026.part={i}"] = b"o" * (i + 1)
    files["fixed:records/2026/teams"] = b"r" * 500
    return files


def test_qualification_like_set_has_the_qualification_scores_make():
    chosen = select.qualification_like(render())
    kinds = [select.kind(p) for p in chosen]
    assert len(chosen) == 2200
    assert (kinds.count("event"), kinds.count("team"), kinds.count("other")) == (342, 1837, 21)
    # The largest other files: the record file first, then the largest season parts.
    assert "fixed:records/2026/teams" in chosen
    assert "team_years/2026.part=39" in chosen and "team_years/2026.part=0" not in chosen


def test_qualification_like_set_refuses_a_render_too_small():
    with pytest.raises(ValueError, match="event files"):
        select.qualification_like(render(events=10))


def test_keys_stay_under_the_prefix():
    keys = select.r2_keys("measure/", "1vcpu-2gib", "busy", {"event/2026casj": b"x", "fixed:home/live": b"y"})
    assert set(keys) == {"measure/1vcpu-2gib/busy/event/2026casj.bin", "measure/1vcpu-2gib/busy/fixed/home/live.bin"}


@pytest.mark.parametrize("prefix,instance,path", [
    ("/measure/", "a", "p"),
    ("measure", "a", "p"),
    ("measure/", "../x", "p"),
    ("measure/", "A", "p"),
    ("measure/", "a", "../../v2/manifest"),
    ("measure/", "a", "/v2/manifest"),
])
def test_keys_refuse_what_could_leave_the_prefix(prefix, instance, path):
    with pytest.raises(ValueError, match="refused"):
        select.r2_keys(prefix, instance, "busy", {path: b"x"})


@pytest.mark.parametrize("prefix", ["", "v2/", "measure", "measure/../v2/", "live/"])
def test_listing_and_deleting_refuse_other_prefixes(prefix):
    with pytest.raises(ValueError, match="refused"):
        select.check_prefix(prefix, "measure/")


def test_listing_takes_the_prefix_and_below():
    assert select.check_prefix("measure/1vcpu-2gib/", "measure/") == "measure/1vcpu-2gib/"
