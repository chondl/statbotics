"""Writes the normalised-EPA vectors (``tests/data/norm_epa_vectors.json``) and the page
suite's recorded season-file fixtures, from the recorded 2026 season.

    python scripts/make_norm_epa_vectors.py [--data ~/.cache/statbotics-matchday/2026-03-21]

Run by hand, outside the suite: it needs the whole recording and production's past seasons
as ``make matchday-fetch`` copies them (``recording/`` and ``production/`` under ``--data``),
and computes the season twice with the pipeline's own steps (``watcher_measure``'s, the
calendar clock and TBA as the stand-in shows them at each moment). Reaches no network.

The vectors (the season-file design's Choice 2, a copy guarded by shared vectors):

- ``season`` cases: the season's normalised-EPA table (``agg.norm_epa_table_of``) and every
  team event's ``[epa, norm_epa]`` as ``agg.py`` stored it, after the week-1 score
  (2026miche_qm25, Sat 2026-03-07) and at the end of the recorded Saturday (Sat 2026-03-21).
- ``edges``: a table with equal points, and EPAs below the first point, above the last, on
  points, on equal points and where the interpolation falls within 1e-9 of a half, each
  ``[epa, value, note]``, the value the pipeline's function rounded by ``r()``.
- ``fixture`` cases: the tables and values the page suite's fixture seasons use
  (``frontend/tests/pages/makeFixtures.mjs``): the 2026 season's table at the Saturday's end
  for the fixture events made from 2026casnv, and a table over the recorded 2024 season
  list's EPAs for 2024casj, with each fixture team event's ``[epa, value, "event:team"]``.

The page suite's recorded fixtures (``frontend/tests/pages/fixtures/recorded``), written by
the builders (``src/site/season_figures.py``) from the season at the Saturday's end:
``season-figures-2026.bin`` and ``team-figures-2026-part-0.bin``, zlib JSON as in the bucket.
"""

import argparse
import json
import math
import os
import sys
import zlib
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
OUT = BACKEND / "tests" / "data" / "norm_epa_vectors.json"
RECORDED = REPO / "frontend" / "tests" / "pages" / "fixtures" / "recorded"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=str(Path.home() / ".cache" / "statbotics-matchday" / "2026-03-21"),
                    help="the folder holding recording/ and production/")
    args = ap.parse_args()
    # watcher_measure's settings: local, no R2, the fake row store, no asking over the network.
    os.environ.update({"MEASURE_DATA": args.data, "MEASURE_INSTANCE": "vectors", "MEASURE_R2": "none",
                       "MEASURE_ROWS": "fake", "MEASURE_ASK": "none", "MEASURE_VCPU": "1"})
    from watcher_measure import settings as ms

    ms.apply()
    from watcher_measure import steps

    from matchday.stand_in import timeline
    from src.data.epa.agg import norm_epa_table_of
    from src.models.epa.unitless import norm_epa_from_table, norm_epa_table
    from src.site import season_figures as sf
    from src.utils.utils import r

    fig = steps.Figures("vectors")
    pipe = steps.Pipeline(fig)
    pipe.load()
    pipe.seed()

    def season_case(name: str, objs: Any) -> Dict[str, Any]:
        table = norm_epa_table_of(objs)
        values = sorted([te.epa, te.norm_epa] for te in objs[3].values() if te.norm_epa is not None)
        for epa, norm in values:  # what agg.py stored is the table's value
            assert r(norm_epa_from_table(table, epa)) == norm, (name, epa)
        return {"name": name, "kind": "season", "table": table, "values": values}

    week1 = steps.day_moments(ms.WEEK1_DAY, match_key=ms.WEEK1_MATCH)
    _, objs = pipe.compute(week1["tba_b"], "week1", week1["tba_b"], week1["day_start"], fresh_tba=True)
    cases = [season_case(f"2026 after {ms.WEEK1_MATCH}", objs)]
    _, end = timeline.day_window(steps.REC, date.fromisoformat(ms.DAY))
    _, objs = pipe.compute(end, "saturday_end", end, ms.DAY_START, fresh_tba=True)
    cases.append(season_case(f"2026 at the end of {ms.DAY}", objs))
    saturday_table = cases[-1]["table"]

    cases.append(edges_case(norm_epa_table, norm_epa_from_table, r))
    recorded = lambda name: json.loads(zlib.decompress((RECORDED / f"{name}.bin").read_bytes()))  # noqa: E731
    season_2024 = [row["epa"]["total_points"] for row in recorded("team-years-2024")["team_years"]]
    for name, event, table in (
        ("page fixture 2026casnv", "event-2026casnv", saturday_table),
        ("page fixture 2024casj", "event-2024casj", norm_epa_table(season_2024)),
    ):
        ev = recorded(event)
        values = [
            [te["epa"]["total_points"], r(norm_epa_from_table(table, te["epa"]["total_points"])),
             f"{ev['event']['key']}:{te['team']}"]
            for te in ev["team_events"]
        ]
        cases.append({"name": name, "kind": "fixture", "event": ev["event"]["key"], "table": table, "values": values})

    OUT.write_text(json.dumps({
        "description": "Written by backend/scripts/make_norm_epa_vectors.py; read by "
                       "backend/tests/test_season_figures.py and frontend/tests/seasonFigures.test.mjs.",
        "rounding": "Math.trunc(v + 0.5), the pipeline's r()",
        "cases": cases,
    }, separators=(",", ":")) + "\n")

    figures = sf.season_figures(objs)
    (RECORDED / "season-figures-2026.bin").write_bytes(zlib.compress(json.dumps(figures).encode()))
    part0 = sf.team_figures_parts(objs[0].year, objs[1].values())["team_figures/2026.part=0"]
    (RECORDED / "team-figures-2026-part-0.bin").write_bytes(zlib.compress(json.dumps(part0).encode()))
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes) and the two recorded fixtures")


def edges_case(norm_epa_table: Any, norm_epa_from_table: Any, r: Any) -> Dict[str, Any]:
    """A table with equal points (30 equal EPAs among 200), and the EPAs where the
    arithmetic has edges."""
    epas = [10.0] * 30 + [10.0 + 0.37 * i for i in range(1, 171)]
    table = norm_epa_table(epas)
    xs, ys = table["epa"], table["norm"]
    assert any(xs[i] == xs[i + 1] for i in range(100))
    value = lambda x: r(norm_epa_from_table(table, x))  # noqa: E731
    out: List[List[Any]] = [
        [xs[0] - 1.0, value(xs[0] - 1.0), "below"],
        [xs[0] - 1e-9, value(xs[0] - 1e-9), "below"],
        [xs[100] + 1e-9, value(xs[100] + 1e-9), "above"],
        [xs[100] + 50.0, value(xs[100] + 50.0), "above"],
        [xs[0], value(xs[0]), "equal_points"],
        [xs[0] + 1e-9, value(xs[0] + 1e-9), "equal_points"],
    ]
    out += [[xs[i], value(xs[i]), "on_point"] for i in (1, 25, 50, 75, 99, 100)]
    halves = 0
    for i in range(1, 101):
        x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
        if x1 == x0 or math.floor(y1 - 0.5) <= math.floor(y0 - 0.5):
            continue
        target = math.floor(y0 - 0.5) + 1.5  # the first half above y0
        x = x0 + (target - y0) * (x1 - x0) / (y1 - y0)
        for nudge in (0.0, -1e-12, 1e-12):
            v = norm_epa_from_table(table, x + nudge)
            if abs(v - (math.floor(v) + 0.5)) < 1e-9:
                out.append([x + nudge, r(v), "near_half"])
                halves += 1
        if halves >= 12:
            break
    assert halves, "no interpolation fell within 1e-9 of a half"
    return {"name": "edges", "kind": "edges", "table": table, "values": out}


if __name__ == "__main__":
    main()
