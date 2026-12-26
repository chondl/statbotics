"""The containers' watcher's cycle lines read from Sentry and the short measurement's figures
(`matchday/cycle_lines.py`)."""
from datetime import datetime, timezone
from types import SimpleNamespace

from matchday import cycle_lines as cl
from matchday.run_lines import Missing

T = datetime(2027, 1, 5, 16, tzinfo=timezone.utc)


def row(n, at, rebuild, **figures):
    base = {name: None for name in cl.NUMBERS}
    base.update(cycle=n, rebuild_s=rebuild, changes=1, cycle_s=10.0, rows_upserted=0, rows_send_s=0.0)
    base.update(figures)
    out = {f"tags[{k},number]": v for k, v in base.items()}
    out.update(timestamp=at, release="c")
    return out


def lines(rows):
    return [cl.line_from_row(r) for r in rows]


def test_starts_split_where_the_numbering_or_the_rebuild_changes():
    got = cl.starts(lines([row(1, "2027-01-05T16:00:00Z", 60.0), row(2, "2027-01-05T16:00:30Z", 60.0),
                           row(1, "2027-01-05T16:10:00Z", 100.0), row(2, "2027-01-05T16:10:30Z", 100.0),
                           row(3, "2027-01-05T16:11:00Z", 101.0)]))
    assert [len(g) for g in got] == [2, 2, 1]


def test_the_summary_gives_steps_send_rate_and_memory_by_start():
    rows = [row(1, "2027-01-05T16:00:00Z", 60.0, compute_s=4.0, render_s=1.0, rows_upserted=900, rows_send_s=3.0,
                watcher_peak_mb=2400.0, upload_peak_mb=300.0),
            row(2, "2027-01-05T16:00:30Z", 60.0, compute_s=6.0, render_s=2.0, rows_upserted=300, rows_send_s=1.0,
                watcher_peak_mb=2500.0, upload_peak_mb=320.0),
            row(1, "2027-01-05T16:10:00Z", 100.0, changes=0, compute_s=0.0)]
    out = cl.summary(lines(rows))
    assert out[0] == "cycle lines: 3 in 2 starts"
    assert out[1] == "start 1 at 2027-01-05T16:00:00Z, rebuild 60.0 s: 2 cycles, 2 with a change"
    assert "  compute_s p50=4.00 max=6.00" in out
    assert "  send 300 rows a second (rows 1200 over 4.0 s)" in out
    assert "  watcher_peak_mb 2500" in out and "  upload_peak_mb 320" in out
    second = out.index("start 2 at 2027-01-05T16:10:00Z, rebuild 100.0 s: 1 cycles, 0 with a change")
    assert out[second + 1] == "  cycle_s none" and "  send none timed (rows 0 over 0.0 s)" in out
    assert out[-1].startswith("  upload_peak_mb") and any(line.startswith("all starts:") for line in out)
    assert cl.summary(Missing("no token")) == ["cycle lines: none read (no token)"]


def test_read_pages_through_sentry():
    asked = []

    def get(url, headers=None, params=None, timeout=None):
        asked.append((url, params))
        if url.endswith("/projects/"):
            return SimpleNamespace(status_code=200, json=lambda: [{"slug": "statbotics-matchday", "id": 7}])
        page = int(params["cursor"].split(":")[1]) // cl.PAGE
        data = [row(i, "2027-01-05T16:00:00Z", 1.0) for i in range(cl.PAGE if page == 0 else 3)]
        return SimpleNamespace(status_code=200, json=lambda: {"data": data})

    got = cl.read("statbotics-matchday", (T, T), "tok", "https://sentry.invalid", "org", get)
    assert len(got) == cl.PAGE + 3
    assert asked[1][1]["query"] == "source:watcher event:cycle" and asked[1][1]["project"] == ["7"]
    assert isinstance(cl.read("statbotics-matchday", (T, T), None, "h", "o", get), Missing)
