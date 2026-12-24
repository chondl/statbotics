"""The real watcher's contained run (`matchday.contained_real`): the parts no whole-day run
should be the first to exercise. The stand-in behind TBA's session answers as the
watcher's client meets TBA (304 on its ETag, a read time-out for an answer never sent, 404
and a record for a path the recording lacks), and the comparison names each difference with
its row or file and the fields that differ."""
import json
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

import src.tba.main as tba_main
from matchday import contained_real as cr
from matchday.recording import Recording
from matchday.stand_in import timeline
from src import clock
from src.row_store.rows import Row

SLICE = Path(__file__).parent / "data" / "matchday" / "2026-03-21"
AT = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)


def disturbances(no_answer_share: float) -> timeline.Disturbances:
    far = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return timeline.Disturbances(
        seed=1, clump=timeline.Clump(far, far + timedelta(seconds=1), 60),
        slow=timeline.Slow(AT - timedelta(hours=1), AT + timedelta(hours=1), 1, 1, no_answer_share),
        corrections=timeline.Corrections(0.0, 0))


def session(monkeypatch, share: float) -> tuple:
    rec = Recording.open(str(SLICE))
    adapter = cr.StandInTBA(rec, disturbances(share))
    s = requests.Session()
    s.mount(tba_main.read_prefix, adapter)
    monkeypatch.setattr(clock, "_wall_s", lambda: AT.timestamp())
    return rec, adapter, s


def test_stand_in_answers_as_tba_does(monkeypatch):
    rec, adapter, s = session(monkeypatch, 0.0)
    path = next(p for p in rec.paths() if p.endswith("/matches"))
    first = s.get(tba_main.read_prefix + path)
    assert first.status_code == 200 and first.headers["ETag"]
    again = s.get(tba_main.read_prefix + path, headers={"If-None-Match": first.headers["ETag"]})
    assert again.status_code == 304 and again.content == b""
    assert s.get(tba_main.read_prefix + "event/2026none/matches").status_code == 404
    assert adapter.unrecorded == ["event/2026none/matches"] and adapter.asks == 3


def test_an_answer_never_sent_is_a_read_time_out(monkeypatch):
    rec, _, s = session(monkeypatch, 1.0)
    path = next(p for p in rec.paths() if p.endswith("/matches"))
    with pytest.raises(requests.exceptions.ReadTimeout):
        s.get(tba_main.read_prefix + path)


def zjson(data) -> bytes:
    return zlib.compress(json.dumps(data).encode())


def test_comparison_names_each_difference_with_its_fields():
    def row(h: str, body: dict, cols: dict) -> Row:
        return Row(k="", ord="0", cols=cols, h=h, body=json.dumps(body))

    def held(r: Row) -> dict:
        return {"ord": r.ord, "cols": r.cols, "h": r.h, "body": r.body}

    same = row("a", {"x": 1}, {"year": 2026})
    theirs_rows = {"matches/m1": same, "matches/m2": row("b", {"epa": {"total": 10.5}, "n": 1}, {"year": 2026}),
                   "teams/1": row("c", {}, {})}
    mine_rows = {"matches/m1": held(same), "matches/m2": held(row("d", {"epa": {"total": 10.0}, "n": 1}, {"year": 2026})),
                 "events/e": held(row("e", {}, {}))}
    theirs_files = {"event/e": zjson({"matches": [{"key": "m2", "pred": 0.6}]}), "teams/all": zjson([])}
    mine_files = {"event/e": zjson({"matches": [{"key": "m2", "pred": 0.5}]}), "events/2026": zjson([])}
    assert cr.Comparison.describe(mine_rows, theirs_rows, mine_files, theirs_files) == [
        "row events/e: only in the watcher",
        "row matches/m2: .epa.total: 10.0 vs 10.5",
        "row teams/1: only in the tick",
        "file event/e: .matches[0].pred: 0.5 vs 0.6",
        "file events/2026: only in the watcher",
        "file teams/all: only in the tick",
    ]


def test_the_site_bucket_shared_with_the_upload_process(tmp_path):
    """What the upload process writes (as `FolderMirror` names it) is read here, and listed
    once its batch's answer notes it; what this process writes is listed at once."""
    from src.google.site_store import FakeMirror
    from src.watcher.uploads import FolderMirror

    site = FakeMirror()
    objects = cr.FolderObjects(tmp_path / "site")
    cr.share_site(site, objects)
    FolderMirror(str(tmp_path / "site")).put("v2/event/2026a.abc.bin", b"x", "immutable")
    assert site.get("v2/event/2026a.abc.bin") == b"x"
    objects.noted(["v2/event/2026a.abc.bin"])
    site.put("live/event/2026a.bin", b"y", "public, max-age=60")
    assert [k for k, _ in site.list("")] == ["live/event/2026a.bin", "v2/event/2026a.abc.bin"]
    assert [k for k, _ in site.list("live/")] == ["live/event/2026a.bin"]
    site.delete(["live/event/2026a.bin"])
    assert [k for k, _ in site.list("")] == ["v2/event/2026a.abc.bin"]


def test_figures_keep_each_watcher_process_s_cycles_apart():
    """Each start numbers its cycles from 1: cycle 1 of the second process is not added to
    cycle 1 of the first (the whole-day run's first record joined them)."""
    f = cr.Figures()
    f.rebuilds.append(5.0)
    f.add(f.key(1), "rows_sent", 100)
    f.rebuilds.append(6.0)
    f.add(f.key(1), "rows_sent", 7)
    assert sorted((c["process"], c["cycle"], c["rows_sent"]) for c in f.cycles.values()) == [(1, 1, 100), (2, 1, 7)]


def test_equivalence_line_counts_points_not_comparisons():
    one = {"points": ["13:00"], "equal": True}
    two = {"points": ["14:00", "15:00"], "equal": True}
    assert cr.equivalence_line([one, two], 3) == "equivalence: 3 points equal"
    assert cr.equivalence_line([one, {**two, "equal": False}], 3) == (
        "equivalence: 1 of 3 points equal (3 compared, 2 differ)")
    assert cr.equivalence_line([one], 3) == "equivalence: 1 of 3 points equal (1 compared, 0 differ)"
