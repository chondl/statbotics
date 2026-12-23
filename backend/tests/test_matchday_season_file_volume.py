"""`matchday.season_file_volume` (`make season-file-volume`), without the recording: its cases
are the season-file design's "Counts" table, a case passes at or under the design's files and
writes and fails above either, and the run over every case starts a process a case and fails
when one case fails or its process does. The real watcher's counts on the recording are the
target's own run, outside the suite."""

import json
import subprocess
from pathlib import Path

from matchday import season_file_volume as sfv

DESIGN = Path(__file__).resolve().parents[2] / "docs/superpowers/specs/2026-12-23-season-file-design-details.md"


def test_cases_are_the_design_s_counts():
    text = DESIGN.read_text(encoding="utf-8")
    for case in sfv.CASES:
        assert f"| {case.files}, {case.writes}, " in text, case
    assert [(c.files, c.writes, c.scores) for c in sfv.CASES] == [(45, 64, 1), (91, 117, 3), (337, 384, 22),
                                                                   (388, 437, 1)]
    for c in sfv.CASES:
        assert c.first < c.second


def test_verdict_passes_at_or_under_the_design_and_fails_above_either():
    q = sfv.BY_NAME["qualification"]
    assert sfv.verdict(q, 45, 64, 1) == ("season-file-volume qualification: 1 score, 45 files (design 45),"
                                         " 64 writes (design 64): pass")
    assert sfv.verdict(q, 40, 60, 1).endswith(": pass")
    assert sfv.verdict(q, 46, 64, 1).endswith(": FAIL")
    assert sfv.verdict(q, 45, 65, 1).endswith(": FAIL")
    assert "22 scores" in sfv.verdict(sfv.BY_NAME["busy-5min"], 1, 1, 22)


def test_every_case_runs_in_its_own_process_and_one_failing_fails_the_run(monkeypatch, tmp_path, capsys):
    counts = {"qualification": (45, 64), "cycle-30s": (91, 117), "busy-5min": (338, 384), "week-1": None}
    started = []

    def fake_run(argv, **kwargs):
        name = argv[argv.index("--case") + 1]
        started.append(name)
        if counts[name] is None:
            return subprocess.CompletedProcess(argv, 1)
        files, writes = counts[name]
        (tmp_path / f"{name}.json").write_text(json.dumps({"files": files, "writes": writes,
                                                           "scores": sfv.BY_NAME[name].scores}))
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(sfv.subprocess, "run", fake_run)
    rc = sfv.main(["--recording", "r/", "--production", "p/", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 1
    assert started == [c.name for c in sfv.CASES]
    assert "cycle-30s: 3 scores, 91 files (design 91), 117 writes (design 117): pass" in out
    assert "busy-5min: 22 scores, 338 files (design 337), 384 writes (design 384): FAIL" in out
    assert "week-1: the run failed (exit 1)" in out
