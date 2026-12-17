"""Write the page exceptions' vectors for the API Worker's suite (server-on-Cloudflare
interfaces, sections 3 and 7.5).

    PROD=False python backend/scripts/make_board_vectors.py \
        [--out backend/tests/data/row_store_board_vectors.json]

Runs the pipeline over recorded 2026 events of ``tests/data/tba`` (no network: the
recorded answers are replayed by ``tests/fake_tba.py``), writes the season's events and
matches tables as the pipeline writes them, and asks the server's own app for the two
page exceptions' answers over them, with the clock fixed. The file holds:

- ``rows``: the events and matches rows as the row store holds them (``k``, ``ord``,
  ``cols`` with the matches' extra columns of ``src.row_store.boards``, and ``body``,
  the server's bytes for the row alone);
- ``meta``: the row store's ``meta`` values the answers depend on;
- ``upcoming`` and ``noteworthy``: each request's parsed parameters (as the API Worker
  hands them to ``answerUpcoming`` and ``answerNoteworthy``), the server's status, the
  SHA-256 and length of its bytes, and the match keys it lists, in order; an Upcoming
  answer (a few rows) also its bytes, since the server's order among matches of equal
  sort value is DuckDB's and not specified, so the suite compares those runs as sets.

The test ``tests/test_row_store_boards.py`` runs the same recorded season through
``recorded_season``.
"""

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urlencode

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
os.environ.setdefault("PROD", "False")

import pytest  # noqa: E402

from src.data.utils import objs_type  # noqa: E402

YEAR = 2026
OUT = BACKEND / "tests" / "data" / "row_store_board_vectors.json"
# The recorded events: one with full matches (score breakdowns), others in the simple
# form (no breakdown), and 2026isios as recorded at 02:11:05 UTC Tue 2026-12-08, with
# its playoff matches scheduled and not yet played (the Upcoming answers' matches).
FULL = ("2026cancmp",)
SIMPLE = ("2026txmca", "2026micmp", "2026necmp", "2026cmptx", "2026cc", "2026catstd")
LIVE = "2026isios"
LIVE_AT = "20261208T021105"
# The clock of the run and of the server's answers: the live recording's moment.
NOW_S = int(datetime(2026, 12, 8, 2, 11, 5, tzinfo=timezone.utc).timestamp())

UPCOMING = [
    {},
    {"metric": "max_epa"},
    {"metric": "sum_epa"},
    {"metric": "diff_epa"},
    {"metric": "time"},
    {"minutes": 30},
    {"minutes": 480},
    {"minutes": 480, "metric": "time"},
    {"limit": 1},
    {"limit": 5, "metric": "max_epa"},
    {"elim": "elim"},
    {"elim": "qual"},
    {"country": "Israel"},
    {"country": "USA"},
    {"state": "CA"},
    {"district": "ca"},
    {"district": "regionals"},
    {"country": "Israel", "elim": "elim", "metric": "sum_epa", "limit": 3},
]
NOTEWORTHY = [
    {},
    {"week": 9},
    {"week": 6},
    {"week": 7},
    {"week": 2},
    {"week": 8},
    {"week": 0},
    {"elim": "qual"},
    {"elim": "elim"},
    {"district": "fim"},
    {"district": "ca"},
    {"district": "fit"},
    {"district": "regionals"},
    {"district": "norcal"},
    {"state": "CA"},
    {"state": "MI"},
    {"country": "USA"},
    {"country": "Israel"},
    {"state": "CA", "elim": "elim"},
    {"week": 9, "elim": "qual"},
    {"district": "fit", "week": 2, "elim": "qual"},
]
UPCOMING_DEFAULTS = {"minutes": -1, "limit": 100, "metric": "predicted_time"}


class _Clock(datetime):
    """The run's clock: the live recording's moment (UTC)."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        at = datetime.fromtimestamp(NOW_S, tz=timezone.utc)
        return at if tz is not None else at.replace(tzinfo=None)


class _ServerClock(datetime):
    """The server's clock for its answers, aware so its timestamp is the run's."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
        return datetime.fromtimestamp(NOW_S, tz=tz or timezone.utc)


def recorded_season() -> objs_type:
    """The 2026 season of the recorded events, through the pipeline's ingest, averages,
    records and EPA, as the existing tests over recorded events run it."""
    import src.data.tba as data_tba
    import src.tba.read_tba as read_tba
    from src.data.avg import process_year as process_year_avg
    from src.data.epa.main import process_year as process_year_epa
    from src.data.utils import create_objs
    from src.data.wins import process_year as process_year_wins
    from tests.fake_tba import FakeTBA, load, rec

    keys = (*FULL, *SIMPLE, LIVE)
    with pytest.MonkeyPatch.context() as mp, tempfile.TemporaryDirectory() as cache:
        mp.setattr(read_tba, "datetime", _Clock)
        mp.setattr(data_tba, "datetime", _Clock)
        fake = FakeTBA.install(mp, cache)
        fake.answer("events/2026", [e for e in load("events/2026") if e["key"] in keys])
        for key in keys:
            if key == LIVE:
                matches = rec(LIVE, f"matches-simple-{LIVE_AT}")
                fake.answer(f"event/{LIVE}/alliances", rec(LIVE, f"alliances-{LIVE_AT}"))
                fake.answer(f"event/{LIVE}/rankings", rec(LIVE, "rankings-20261208T012324"))
            elif key in FULL:
                matches = load(f"event/{key}/matches")
            else:
                matches = load(f"event/{key}/matches/simple")
            fake.answer(f"event/{key}/matches", matches)
            # Synthesised: the teams the matches name.
            teams = sorted(
                {t for m in matches for side in ("red", "blue") for t in m["alliances"][side]["team_keys"]}
            )
            fake.answer(f"event/{key}/teams/simple", [{"key": t} for t in teams])
        _, objs = data_tba.process_year(YEAR, [], create_objs(YEAR), partial=False, cache=False)
        # The season's averages come from week 1 matches; these events have none, so
        # their own matches are averaged as if they were week 1's.
        as_week_1 = [copy.copy(m) for m in objs[4].values()]
        for m in as_week_1:
            m.week = 1
        objs = (process_year_avg(objs[0], as_week_1), *objs[1:])
        objs = process_year_wins(objs)
        objs = process_year_epa(objs, {})
    return objs


def fastapi_json(content: Any) -> str:
    """``content`` as the server's FastAPI ``JSONResponse`` serialises a route's answer."""
    from src.row_store.boards import fastapi_json as as_server

    return as_server(content)


def _cell(kind: str, value: Any) -> Any:
    """A column's value as the row store holds it (interfaces, section 3)."""
    if value is None:
        return None
    if kind == "bool":
        return 1 if value else 0
    if kind == "enum":
        return getattr(value, "value", value)
    if kind == "json":
        return json.dumps(value)
    if kind == "float":
        return float(value)
    return value


def table_rows(table: str, objs: objs_type) -> List[Dict[str, Any]]:
    """A seasonal table's rows as the row store holds them; the matches with the page
    exceptions' columns."""
    from src.db_duckdb.schema import SPECS, columns
    from src.row_store.boards import season_board_columns, stored_model

    model, orm = SPECS[table]
    cols = columns(orm)
    objs_of = {"events": objs[2], "matches": objs[4]}[table]
    extra = season_board_columns(YEAR, objs) if table == "matches" else {}
    out = []
    for obj in sorted(objs_of.values(), key=lambda o: o.pk()):
        stored = stored_model(model, cols, obj)
        row_cols = {name: _cell(kind, getattr(stored, name, None)) for name, kind, _ in cols}
        row_cols.update(extra.get(obj.pk(), {}))
        out.append(
            {
                "k": obj.pk(),
                "ord": f"{YEAR:04d}\t{obj.pk()}",
                "cols": row_cols,
                "body": fastapi_json(stored.to_dict()),
            }
        )
    return out


def _listed_keys(path: str, answer: Any) -> Any:
    if path.startswith("/v3/site/upcoming_matches"):
        return [row["match"]["key"] for row in answer]
    return {
        board: (
            {b: [r["key"] for r in rs] for b, rs in rows.items()}
            if board == "records"
            else [r["key"] for r in rows]
        )
        for board, rows in answer.items()
    }


def server_answers(objs: objs_type, base: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The server's answers to the vectors' requests over the season's tables."""
    from fastapi.testclient import TestClient

    import main
    import src.constants as constants
    import src.site.noteworthy as noteworthy
    from src.db.models.event import EventORM
    from src.db.models.match import MatchORM
    from src.db_duckdb import main as duck
    from src.google.parquet import serialize_table

    folder = Path(base, duck.PARQUET_PREFIX, str(YEAR))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "events.parquet").write_bytes(serialize_table(list(objs[2].values()), EventORM))
    (folder / "matches.parquet").write_bytes(serialize_table(list(objs[4].values()), MatchORM))

    def ask(client: Any, path: str, params: Dict[str, Any], whole: bool) -> Dict[str, Any]:
        url = f"{path}?{urlencode(params)}" if params else path
        res = client.get(url)
        out = {
            "request": url,
            "status": res.status_code,
            "sha256": hashlib.sha256(res.content).hexdigest(),
            "length": len(res.content),
            "keys": _listed_keys(path, res.json()) if res.status_code == 200 else None,
        }
        if whole:
            out["body"] = res.content.decode("utf-8")
        return out

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(constants, "CURR_YEAR", YEAR + 1)
        mp.setattr(duck, "_sync", lambda: base)
        mp.setattr(duck, "_con", None)
        mp.setattr(duck, "datetime", _ServerClock)
        mp.setattr(noteworthy, "upcoming_seasons", lambda: [YEAR])
        client = TestClient(main.app)
        upcoming = [
            {"params": {**UPCOMING_DEFAULTS, **p}, **ask(client, "/v3/site/upcoming_matches", p, True)}
            for p in UPCOMING
        ]
        noteworthy_answers = [
            {"year": YEAR, "params": p, **ask(client, f"/v3/site/noteworthy_matches/{YEAR}", p, False)}
            for p in NOTEWORTHY
        ]
    return upcoming, noteworthy_answers


def vectors() -> Dict[str, Any]:
    from src.row_store.boards import breakdown_seasons

    objs = recorded_season()
    with tempfile.TemporaryDirectory() as base:
        upcoming, noteworthy_answers = server_answers(objs, base)
    return {
        "now_ms": NOW_S * 1000,
        "year": YEAR,
        "meta": {
            "in_force": 1,
            "writing": None,
            "curr_year": YEAR + 1,
            "upcoming_seasons": [YEAR],
            "breakdown_seasons": breakdown_seasons(YEAR + 1),
            "probe_year": YEAR,
            "committed_at": None,
        },
        "rows": {"events": table_rows("events", objs), "matches": table_rows("matches", objs)},
        "upcoming": upcoming,
        "noteworthy": noteworthy_answers,
    }


def main_() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    args.out.write_text(json.dumps(vectors(), ensure_ascii=False, indent=None) + "\n")
    print(f"make_board_vectors: wrote {args.out}")


if __name__ == "__main__":
    main_()
