"""The six team boards of a season and the three All time boards (R4.1).

A season's team records come from its matches (``season_team_records``), by
the season record's own rule (src/data/wins.py): completed matches with a
winner, every team of the alliance (the first two before 2005), season events
only; offseason events make the separate ``off`` record. A team's run of wins
follows its matches in the order they were played, across events; a loss or
a tie ends it.

``season_summary`` keeps what the All time boards need of one season: each
team's record and three runs (its longest, the one it opened the season with
and the one it closed it with). ``all_time`` folds the seasons' summaries in
order, so a run may cross seasons, without reading any season's matches.

Every board leaves out the placeholder teams and asks for ``MIN_MATCHES``
matches in the season (All time Best records: ``ALL_TIME_BEST_MIN``).
"""

import bisect
from collections import defaultdict
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import src.constants as constants
from src.data.match_order import placement
from src.db.models import Event, Match, TeamYear
from src.models.epa import fixed_math
from src.models.epa.init import earlier_team_years, starts_from_earlier_season
from src.site.records import PLACEHOLDERS, has_breakdown, is_offseason
from src.types.enums import MatchStatus
from src.utils.utils import get_match_name

MIN_MATCHES = 12
ALL_TIME_BEST_MIN = 100
# The share of a season's teams (by EPA, among those with MIN_MATCHES) that
# Win rate against expectation ranks.
TOP_SHARE = 4
# Most improved teams: a standing above the middle counts this many times.
IMPROVED_UPPER_WEIGHT = 1.5
# Each percentile is held inside these bounds before its quantile is taken.
IMPROVED_CLIP = (0.0005, 0.9995)

Run = Dict[str, Any]
# The standard normal inverse, the same bits on every machine (`fixed_math`): CPython's own
# is compiled per platform and calls the platform's logarithm.
_quantile = fixed_math.normal_inv_cdf


def _r(x: Optional[float], n: int) -> Optional[float]:
    return None if x is None else round(x, n)


def _rate(w: int, t: int, n: int) -> Optional[float]:
    return None if n == 0 else (w + t / 2) / n


def _pct(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x * 100, 1)


def match_name(m: Match) -> str:
    return m.display_name or get_match_name(m.key)


def record_teams(m: Match, year: int, side: str) -> List[int]:
    """The teams a match counts for on one side (src/data/wins.py)."""
    teams = m.get_red() if side == "red" else m.get_blue()
    return teams[:2] if year <= 2004 else teams


# ------------------------------------------------------------------ runs


def _run(ms: List[Match], start: Callable[[Match], int]) -> Run:
    return {
        "n": len(ms),
        "first": ms[0].key,
        "last": ms[-1].key,
        "first_name": match_name(ms[0]),
        "last_name": match_name(ms[-1]),
        "first_event": ms[0].event,
        "last_event": ms[-1].event,
        "events": len({m.event for m in ms}),
        "start": start(ms[0]),
    }


def better(a: Optional[Run], b: Optional[Run]) -> Optional[Run]:
    """The longer run; of equal ones, the one that started earlier."""
    if a is None:
        return b
    if b is None:
        return a
    return b if (b["n"], -b["start"]) > (a["n"], -a["start"]) else a


def join(a: Run, b: Run) -> Run:
    """``a`` followed by ``b`` (of a later season)."""
    return {
        **a,
        "n": a["n"] + b["n"],
        "last": b["last"],
        "last_name": b["last_name"],
        "last_event": b["last_event"],
        "events": a["events"] + b["events"],
    }


def runs(seq: List[Tuple[Match, str]], start: Callable[[Match], int]) -> Dict[str, Any]:
    """A team's matches in order with their results (W, L, T): its longest
    run of wins, the run it opened with (``prefix``) and the one it closed
    with (``suffix``), each None when there is none. ``start``: a match's
    place in the season's order (its anchor, ``src/data/match_order.py``),
    which a run's ``start`` holds."""
    best: Optional[Run] = None
    pieces: List[List[Match]] = []
    current: List[Match] = []
    for m, result in seq:
        if result == "W":
            current.append(m)
        else:
            if current:
                pieces.append(current)
            current = []
    if current:
        pieces.append(current)
    for piece in pieces:
        best = better(best, _run(piece, start))
    prefix = _run(pieces[0], start) if pieces and seq and pieces[0][0] is seq[0][0] else None
    suffix = _run(pieces[-1], start) if pieces and seq and pieces[-1][-1] is seq[-1][0] else None
    return {
        "best": best,
        "prefix": prefix,
        "suffix": suffix,
        "all_wins": bool(seq) and all(r == "W" for _, r in seq),
        "last": seq[-1][0].key if seq else None,
    }


# --------------------------------------------------------- season records


def _empty() -> Dict[str, Any]:
    return {"w": 0, "l": 0, "t": 0, "matches": 0, "events": set(), "chance": 0.0}


def season_team_records(
    year: int, events: Dict[str, Event], matches: Iterable[Match]
) -> Dict[int, Dict[str, Any]]:
    """Per team: ``season`` and ``off`` records (w, l, t, matches, events,
    the season's sum of its alliance's chance before each match) and the
    season's runs. A run follows the season's order (``match_order``, the
    EPA replay's), never ``Match.time``: a mistyped time (2025alhu's
    qualification matches 59 to 81 timed Saturday) neither breaks a run nor
    makes one."""
    every = list(matches)
    order, _ = placement(year, events, every)
    played = sorted(
        (
            m
            for m in every
            if m.status == MatchStatus.COMPLETED and m.winner is not None and m.event in events
        ),
        key=lambda m: order[m.key],
    )
    season: Dict[int, Dict[str, Any]] = defaultdict(_empty)
    off: Dict[int, Dict[str, Any]] = defaultdict(_empty)
    seqs: Dict[int, List[Tuple[Match, str]]] = defaultdict(list)
    for m in played:
        offseason = is_offseason(events[m.event])
        winner = m.winner.value
        for side in ("red", "blue"):
            result = "W" if winner == side else "T" if winner == "tie" else "L"
            for team in record_teams(m, year, side):
                rec = (off if offseason else season)[team]
                rec[{"W": "w", "L": "l", "T": "t"}[result]] += 1
                rec["matches"] += 1
                rec["events"].add(m.event)
                if offseason:
                    continue
                if m.epa_win_prob is None:
                    raise ValueError(f"{m.key}: a season match with no chance before it")
                rec["chance"] += m.epa_win_prob if side == "red" else 1 - m.epa_win_prob
                seqs[team].append((m, result))
    out: Dict[int, Dict[str, Any]] = {}
    for team in set(season) | set(off):
        out[team] = {
            "season": season[team] if team in season else _empty(),
            "off": off.get(team),
            **runs(seqs.get(team, []), lambda m: order[m.key][0]),
        }
    return out


def _open(rec: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (len(v) if k == "events" else v) for k, v in rec.items() if k != "chance"}


def season_summary(
    year: int, events: Dict[str, Event], records: Dict[int, Dict[str, Any]]
) -> Dict[str, Any]:
    """What the All time boards need of one season: each team's season
    record and runs, the names of the events those runs name, and the
    season events' dates (whose windows ``records/all/teams`` carries while
    the season is live)."""
    teams: Dict[str, Any] = {}
    named: set = set()
    for team, rec in records.items():
        if team in PLACEHOLDERS or rec["season"]["matches"] == 0:
            continue
        teams[str(team)] = {
            **_open(rec["season"]),
            "best": rec["best"],
            "prefix": rec["prefix"],
            "suffix": rec["suffix"],
            "all_wins": rec["all_wins"],
        }
        for run in (rec["best"], rec["prefix"], rec["suffix"]):
            if run is not None:
                named |= {run["first_event"], run["last_event"]}
    season_events = [e for e in events.values() if not is_offseason(e)]
    return {
        "year": year,
        "teams": teams,
        "event_names": {k: events[k].name for k in sorted(named)},
        "events": [
            {"key": e.key, "start_date": e.start_date, "end_date": e.end_date}
            for e in season_events
        ],
    }


# ------------------------------------------------------- the season boards


def from_earlier_season(
    year: int, earlier_seasons: Dict[int, Dict[int, TeamYear]]
) -> Callable[[int], bool]:
    """Whether a team's starting EPA of ``year`` was made from an earlier
    season of its own, by the EPA model's own inputs: the team years it
    looks at (``earlier_team_years``) and whether it uses them
    (``starts_from_earlier_season``). ``earlier_seasons``: the four seasons
    before ``year``, as the EPA seed holds them (season -> team -> TeamYear)."""

    def started(team: int) -> bool:
        return starts_from_earlier_season(*earlier_team_years(team, year, earlier_seasons))

    return started


def _mid_rank(values: List[float]) -> Dict[float, float]:
    ordered = sorted(values)
    n = len(ordered)
    return {
        v: (bisect.bisect_left(ordered, v) + (bisect.bisect_right(ordered, v) - bisect.bisect_left(ordered, v)) / 2) / n
        for v in set(ordered)
    }


def standing(p: float) -> float:
    """A percentile's place on the bell curve, counted IMPROVED_UPPER_WEIGHT
    times above the middle."""
    lo, hi = IMPROVED_CLIP
    q = _quantile(min(max(p, lo), hi))
    return q * IMPROVED_UPPER_WEIGHT if q > 0 else q


def most_improved(
    team_years: List[TeamYear], started: Callable[[int], bool]
) -> Tuple[List[int], Dict[int, Dict[str, float]]]:
    """Most improved teams: (the order, each ranked team's ``improved``).

    The field is the season's teams with MIN_MATCHES season matches whose
    starting EPA came from an earlier season of their own (``started``,
    from ``from_earlier_season``), placeholders left out. A team's
    percentile at the start is the mid-rank share of the field with a lower
    starting EPA (half of those level with it counted), now the same for its
    current EPA; the score is ``standing(now) - standing(start)``. Equal
    scores: higher EPA now first."""
    field = [
        ty
        for ty in team_years
        if ty.count >= MIN_MATCHES and ty.team not in PLACEHOLDERS and started(ty.team)
    ]
    start = _mid_rank([ty.epa_start for ty in field])
    now = _mid_rank([ty.epa for ty in field])
    scored = []
    for ty in field:
        ps, pn = start[ty.epa_start], now[ty.epa]
        scored.append((standing(pn) - standing(ps), ty, ps, pn))
    scored.sort(key=lambda s: (-s[0], -s[1].epa, s[1].team))
    improved = {
        ty.team: {
            "pct_start": round(ps * 100, 1),
            "pct_now": round(pn * 100, 1),
            "epa_start": round(ty.epa_start, 1),
            "epa_now": round(ty.epa, 1),
            "score": round(score, 2),
        }
        for score, ty, ps, pn in scored
    }
    return [s[1].team for s in scored], improved


def parts_of(year: int) -> List[str]:
    """EPA leaders' variants: the season's parts, or ``total`` without a
    breakdown."""
    if not has_breakdown(year):
        return ["total"]
    return ["auto", "teleop", "endgame", "rp_1", "rp_2"] + (["rp_3"] if year >= 2025 else [])


def _parts(ty: TeamYear, year: int) -> Dict[str, Optional[float]]:
    if not has_breakdown(year):
        return {}
    return {p: _r(getattr(ty, f"{p}_epa"), 2 if p.startswith("rp_") else 1) for p in parts_of(year)}


def _streak_fields(run: Optional[Run]) -> Dict[str, Any]:
    return {
        "streak": run["n"] if run else 0,
        "streak_first": run["first"] if run else None,
        "streak_last": run["last"] if run else None,
        "streak_first_name": run["first_name"] if run else None,
        "streak_last_name": run["last_name"] if run else None,
        "streak_first_event": run["first_event"] if run else None,
        "streak_last_event": run["last_event"] if run else None,
        "streak_events": run["events"] if run else 0,
    }


def _record_fields(rec: Dict[str, Any]) -> Dict[str, Any]:
    n = rec["matches"]
    return {
        "w": rec["w"],
        "l": rec["l"],
        "t": rec["t"],
        "matches": n,
        "events": len(rec["events"]) if isinstance(rec["events"], set) else rec["events"],
        "win_rate": _pct(_rate(rec["w"], rec["t"], n)),
    }


def team_boards(
    year: int,
    team_years: Dict[int, TeamYear],
    records: Dict[int, Dict[str, Any]],
    started: Callable[[int], bool],
) -> Tuple[Dict[str, Dict[str, List[int]]], List[Dict[str, Any]], List[str]]:
    """(``orders``, the TeamRows of every ranked team, the event keys the
    rows name). ``started``: as for ``most_improved``."""
    recs = {t: r for t, r in records.items() if t not in PLACEHOLDERS}
    eligible = [t for t, r in recs.items() if r["season"]["matches"] >= MIN_MATCHES]
    off_eligible = [
        t for t, r in recs.items() if r["off"] is not None and r["off"]["matches"] >= MIN_MATCHES
    ]

    def season(t: int, k: str) -> Any:
        return recs[t]["season"][k]

    def rate(t: int, which: str = "season") -> float:
        rec = recs[t][which]
        return _rate(rec["w"], rec["t"], rec["matches"])  # type: ignore

    def gap(t: int) -> float:
        n = season(t, "matches")
        return rate(t) - season(t, "chance") / n

    epa = {t: team_years[t].epa for t in eligible}
    by_epa = sorted(eligible, key=lambda t: -epa[t])
    quarter = len(by_epa) // TOP_SHARE
    top = [t for t in eligible if quarter and epa[t] >= epa[by_epa[quarter - 1]]]
    streaks = [t for t in eligible if recs[t]["best"] is not None]
    improved_order, improved = most_improved(
        list(team_years.values()), started
    )

    orders: Dict[str, Dict[str, List[int]]] = {
        "best_records": {
            "all": sorted(eligible, key=lambda t: (-rate(t), -season(t, "w"), t)),
            "offseason": sorted(
                off_eligible, key=lambda t: (-rate(t, "off"), -recs[t]["off"]["w"], t)
            ),
        },
        "win_rate_vs_expected": {
            "above": sorted(top, key=lambda t: (-gap(t), -season(t, "matches"), t)),
            "below": sorted(top, key=lambda t: (gap(t), -season(t, "matches"), t)),
        },
        "win_streaks": {
            "all": sorted(
                streaks, key=lambda t: (-recs[t]["best"]["n"], recs[t]["best"]["start"], t)
            )
        },
        "most_matches": {
            "all": sorted(eligible, key=lambda t: (-season(t, "matches"), -season(t, "w"), t)),
            "offseason": sorted(
                off_eligible,
                key=lambda t: (-recs[t]["off"]["matches"], -recs[t]["off"]["w"], t),
            ),
        },
        "epa_leaders": {},
        "most_improved": {"all": improved_order},
    }
    for part in parts_of(year):

        def part_key(t: int, part: str = part) -> Any:
            v = team_years[t].epa if part == "total" else getattr(team_years[t], f"{part}_epa")
            return (v is None, -(v or 0), -epa[t], t)

        orders["epa_leaders"][part] = sorted(eligible, key=part_key)

    ranked = sorted({t for board in orders.values() for ts in board.values() for t in ts})
    rows: List[Dict[str, Any]] = []
    named: set = set()
    running_season = year == constants.CURR_YEAR
    for t in ranked:
        ty, rec = team_years[t], recs[t]
        n = rec["season"]["matches"]
        best = rec["best"]
        chance = rec["season"]["chance"]
        row = {
            "team": t,
            "name": ty.name,
            "country": ty.country,
            "state": ty.state,
            "district": ty.district,
            "ca_half": ty.ca_half,
            "epa": _r(ty.epa, 1) if n else None,
            **_record_fields(rec["season"]),
            "expected": _pct(chance / n) if n else None,
            "gap": _r(gap(t) * 100, 1) if n else None,
            "extra_wins": _r(rec["season"]["w"] + rec["season"]["t"] / 2 - chance, 1) if n else None,
            **_streak_fields(best),
            "running": bool(running_season and best and best["last"] == rec["last"]),
            "parts": _parts(ty, year),
            "improved": improved.get(t),
            "off": _record_fields(rec["off"]) if rec["off"] is not None else None,
        }
        if best is not None:
            named |= {best["first_event"], best["last_event"]}
        rows.append(row)
    return orders, rows, sorted(named)


# ---------------------------------------------------------------- All time


_TOTALS = ("w", "l", "t", "matches", "events")


class AllTimeFold:
    """The All time boards' running state over the seasons folded so far, oldest first: each
    team's totals, its best run, the run still open at the end of the last season folded and
    that season, and every event name. Past seasons do not change, so a long-running process
    folds them once (``copy``) and continues the fold with the live seasons each time; the
    result is the fold of every season from the start, since folding is in season order."""

    def __init__(self) -> None:
        self.total: Dict[int, Dict[str, int]] = {}
        self.best: Dict[int, Optional[Run]] = {}
        self.open_run: Dict[int, Optional[Run]] = {}
        self.last_season: Dict[int, int] = {}
        self.names: Dict[str, str] = {}
        self.played = False
        self.last_year: Optional[int] = None

    def copy(self) -> "AllTimeFold":
        """A fold to continue, leaving this one as it is: ``add`` replaces a team's totals and
        runs, never changes them in place, so the copy shares them."""
        out = AllTimeFold()
        out.total = dict(self.total)
        out.best, out.open_run = dict(self.best), dict(self.open_run)
        out.last_season, out.names = dict(self.last_season), dict(self.names)
        out.played, out.last_year = self.played, self.last_year
        return out

    def add(self, summary: Dict[str, Any]) -> None:
        """Fold one season's summary, which must come after every season folded."""
        year = summary["year"]
        if self.last_year is not None and year <= self.last_year:
            raise ValueError(f"season {year} folded after {self.last_year}")
        self.last_year = year
        self.played = self.played or bool(summary["teams"])
        self.names.update(summary["event_names"])
        total, best, open_run = self.total, self.best, self.open_run
        for key, s in summary["teams"].items():
            t = int(key)
            before = total.get(t)
            total[t] = {k: (before[k] if before else 0) + s[k] for k in _TOTALS}
            self.last_season[t] = year
            opened = open_run.get(t)
            if s["all_wins"]:
                open_run[t] = s["best"] if opened is None else join(opened, s["best"])
            else:
                b = best.get(t)
                if opened is not None and s["prefix"] is not None:
                    b = better(b, join(opened, s["prefix"]))
                b = better(b, opened)
                best[t] = better(b, s["best"])
                open_run[t] = s["suffix"]
            best[t] = better(best.get(t), open_run[t])


def all_time(
    summaries: List[Dict[str, Any]], teams: Dict[int, Any], start: Optional[AllTimeFold] = None
) -> Tuple[Dict[str, Dict[str, List[int]]], List[Dict[str, Any]], Dict[str, str]]:
    """The three All time boards from the seasons' summaries (any order;
    folded oldest first): (``orders``, AllTimeRows, ``event_names``).
    ``teams``: Team rows by number, for each team's current name and home.
    ``start``: the fold of the seasons before every one of ``summaries``, continued (not
    changed)."""
    fold = start.copy() if start is not None else AllTimeFold()
    for summary in sorted(summaries, key=lambda s: s["year"]):
        fold.add(summary)
    total, best, open_run, last_season, names = fold.total, fold.best, fold.open_run, fold.last_season, fold.names

    def rate(t: int) -> float:
        return _rate(total[t]["w"], total[t]["t"], total[t]["matches"])  # type: ignore

    counted = [t for t in total if t not in PLACEHOLDERS]
    twelve = [t for t in counted if total[t]["matches"] >= MIN_MATCHES]
    orders = {
        "best_records": {
            "all": sorted(
                [t for t in counted if total[t]["matches"] >= ALL_TIME_BEST_MIN],
                key=lambda t: (-rate(t), -total[t]["w"], t),
            )
        },
        "win_streaks": {
            "all": sorted(
                [t for t in twelve if best[t] is not None],
                key=lambda t: (-best[t]["n"], best[t]["start"], t),  # type: ignore
            )
        },
        "most_matches": {
            "all": sorted(twelve, key=lambda t: (-total[t]["matches"], -total[t]["w"], t))
        },
    }
    ranked = sorted({t for board in orders.values() for ts in board.values() for t in ts})
    rows = []
    named: Dict[str, str] = {}
    for t in ranked:
        team = teams[t]
        run = best[t]
        running = bool(
            run is not None
            and open_run[t] is not None
            and run["last"] == open_run[t]["last"]
            and last_season[t] >= constants.CURR_YEAR - 1
        )
        rows.append(
            {
                "team": t,
                "name": team.name,
                "country": team.country,
                "state": team.state,
                "district": team.district,
                "ca_half": team.ca_half,
                **_record_fields(total[t]),
                **_streak_fields(run),
                "running": running,
            }
        )
        if run is not None:
            for k in (run["first_event"], run["last_event"]):
                named[k] = names[k]
    return orders, rows, dict(sorted(named.items()))
