"""The home page's two prepared files (contract 3.5, amendment A5).

Both are fixed keys outside the manifest, zlib JSON, ``max-age=60``, built
for the current season from the cycle's in-memory objects and written to
Google's storage and R2 through ``site_store.put_fixed``:

- ``home/listing``: each candidate event's details and registered teams,
  the next events, strength and the preseason summary. Rewritten only when
  its content changes (``changed_at`` is the time it last changed).
- ``home/live``: per candidate event its stage, recent and upcoming matches,
  ranking rows and champion, by team number. Rewritten at every cycle, and
  by the gate's successful TBA probe (``stamp_checked``) while a listed
  event is within its dates, so ``checked_at`` is the last successful check
  and ``changed_at`` the last change of its content.

Both carry the current season's windows as ``unsettled``
(``src/site/freshness.py``), so the page knows whether its stored copy may
still change; the probe-only rewrite keeps the field as stored.

The backend only picks candidates with a wide window; the browser decides
which events are being played and listed (contract 5.3).
"""

import zlib
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import orjson

from src.data.locations import event_place, load_locations
from src.data.utils import objs_type
from src.db.models import Event, Match, Team, TeamEvent
from src.google import site_store
from src.site.event import PlaceLookup, coordinates
from src.site.freshness import season_windows
from src.types.enums import CompLevel, EventType, MatchStatus

LISTING = "home/listing"
LIVE = "home/live"
HOME_CACHE = "public, max-age=60"

# Candidates: start_date <= today + 5 and end_date >= today - 1 (UTC dates).
AHEAD_DAYS = 5
BEHIND_DAYS = 1
NEXT_FIVE = 5
PRESEASON_FIRST = 5
TOP_PROJECTED = 10
LAST_TOP = 5
RECENT = 3
UPCOMING = 3


def _now(now: Optional[datetime]) -> datetime:
    return now if now is not None else datetime.now(timezone.utc)


def _iso(d: date) -> str:
    return d.isoformat()


def _enum(value: Any) -> Any:
    return getattr(value, "value", value)


def zjson(data: Any) -> bytes:
    return zlib.compress(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS))


def unzjson(data: bytes) -> Any:
    return orjson.loads(zlib.decompress(data))


# ---------------------------------------------------------------- candidates


def candidates(events: List[Event], today: date) -> Tuple[List[str], List[str]]:
    """(candidate keys, next keys). ``next`` is filled only when there is no
    candidate: every event sharing the earliest start date after today."""
    hi = _iso(today + timedelta(days=AHEAD_DAYS))
    lo = _iso(today - timedelta(days=BEHIND_DAYS))
    cands = sorted(e.key for e in events if e.start_date <= hi and e.end_date >= lo)
    if cands:
        return cands, []
    later = [e for e in events if e.start_date > _iso(today)]
    if not later:
        return [], []
    first = min(e.start_date for e in later)
    return [], sorted(e.key for e in later if e.start_date == first)


def being_checked(listing_events: Dict[str, Any], now: datetime) -> bool:
    """Any listed event within its dates by the UTC window the browser uses
    without a time zone (contract 5.3): start <= date(now + 14 h) and
    end >= date(now - 12 h)."""
    hi = _iso((now + timedelta(hours=14)).date())
    lo = _iso((now - timedelta(hours=12)).date())
    return any(
        e.get("start_date", "9999") <= hi and e.get("end_date", "0000") >= lo
        for e in listing_events.values()
    )


# -------------------------------------------------------------- the listing


def _places(year: int) -> PlaceLookup:
    """Event coordinates from the location tables (contract 2.1, BE-2).
    A season without a table has every place unknown."""
    loc = load_locations(year)
    if loc is None:
        return lambda key: None
    return lambda key: event_place(loc, key)


def _event_entry(
    e: Event, teams: List[List[Any]], place: PlaceLookup
) -> Dict[str, Any]:
    return {
        "name": e.name,
        "city": getattr(e, "city", None),
        "state": e.state,
        "country": e.country,
        "district": e.district,
        "start_date": e.start_date,
        "end_date": e.end_date,
        "timezone": getattr(e, "timezone", None),
        "type": _enum(e.type),
        "week": e.week,
        **coordinates(place, e.key),
        "video": e.video,
        "teams": teams,
    }


def _short_event(e: Event, *fields: str) -> Dict[str, Any]:
    return {f: _enum(getattr(e, f, None)) for f in ("key", "name", *fields)}


def _strength(events: List[Event], keys: List[str]) -> Dict[str, Any]:
    ranked = sorted(
        (e for e in events if e.epa_top_8 is not None), key=lambda e: -(e.epa_top_8 or 0)
    )
    position = {e.key: i + 1 for i, e in enumerate(ranked)}
    by_key = {e.key: e for e in events}
    return {
        k: {"rank": position.get(k), "of": len(ranked), "top_8_epa": by_key[k].epa_top_8}
        for k in keys
        if k in by_key
    }


PrevSeason = Callable[[int], Dict[str, Any]]


def countries_by_count(countries: Any) -> List[str]:
    """Countries with the most events first, then by name."""
    counts: Dict[str, int] = defaultdict(int)
    for c in countries:
        if c:
            counts[c] += 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _team_year_name(team: int, year: int) -> Optional[str]:
    from src.db_duckdb import get_team_year

    ty = get_team_year(team, year)
    return ty.name if ty is not None else None


def champion_names(
    teams: List[int],
    year: int,
    name_of: Callable[[int, int], Optional[str]] = _team_year_name,
) -> List[Optional[str]]:
    """Each champion's name in its winning season, parallel to ``teams``: a
    champion need not be in any top list nor entered in the new season."""
    return [name_of(t, year) for t in teams]


def prev_season(year: int) -> Dict[str, Any]:
    """Last season's champions and top teams, from the API's Parquet (they
    are not among this cycle's objects). A read of the tables is retried,
    then stops the cycle, recorded (``read-failed``, ``home/listing``); the
    next cycle writes the home files (F1.1, F1.4)."""
    from src.data.backend import get_events, get_team_years
    from src.db_duckdb import get_matches
    from src.google.store_calls import read_tables

    def read() -> Dict[str, Any]:
        out: Dict[str, Any] = {"last_champions": None, "last_top": []}
        tys = get_team_years(year=year - 1, metric="norm_epa", limit=LAST_TOP)
        out["last_top"] = [(ty.team, ty.name, ty.norm_epa) for ty in tys]
        einstein = get_events(year=year - 1, type=EventType.EINSTEIN.value)
        if einstein:
            key = einstein[0].key
            teams = champion_teams(get_matches(event=key))
            if teams:
                out["last_champions"] = {
                    "event": key,
                    "teams": teams,
                    "names": champion_names(teams, year - 1),
                }
        return out

    return read_tables(LISTING, read)


def season_weeks(events: List[Event]) -> List[Dict[str, Any]]:
    """Each week of the season: its first and last start dates, how many
    events and of which types, and its countries. The listing carries it all
    season (``weeks``, leftover 5.4: the nothing-listed card's "events that
    week" line) and in the preseason summary."""
    weeks: Dict[int, List[Event]] = defaultdict(list)
    for e in events:
        weeks[e.week].append(e)
    return [
        {
            "week": w,
            "first_start": min(e.start_date for e in weeks[w]),
            "last_start": max(e.start_date for e in weeks[w]),
            "events": len(weeks[w]),
            "types": dict(_count(_enum(e.type) for e in weeks[w])),
            "countries": countries_by_count(e.country for e in weeks[w]),
        }
        for w in sorted(weeks)
    ]


def _preseason(
    year: int,
    events: List[Event],
    team_years: List[Any],
    names: Dict[int, str],
    today: date,
    prev: PrevSeason,
) -> Optional[Dict[str, Any]]:
    first = min((e.start_date for e in events), default=None)
    if first is not None and _iso(today) >= first:
        return None
    by_start = sorted(events, key=lambda e: (e.start_date, e.key))
    by_type: Dict[str, int] = defaultdict(int)
    for e in events:
        by_type[_enum(e.type)] += 1
    by_country: Dict[str, int] = defaultdict(int)
    for ty in team_years:
        if ty.country:
            by_country[ty.country] += 1
    einstein = [e for e in events if e.type == EventType.EINSTEIN]
    top = sorted(
        (ty for ty in team_years if ty.norm_epa is not None), key=lambda ty: -ty.norm_epa
    )[:TOP_PROJECTED]
    last = prev(year)
    return {
        "first_start_date": first,
        "counts": {
            "events": len(events),
            "teams": len(team_years),
            "rookies": sum(1 for ty in team_years if ty.rookie_year == year),
            "countries": len(by_country),
        },
        "weeks": season_weeks(events),
        "events_by_type": dict(sorted(by_type.items())),
        "teams_by_country": dict(sorted(by_country.items(), key=lambda kv: (-kv[1], kv[0]))),
        "championship": (
            {
                **_short_event(einstein[0], "start_date", "end_date", "state"),
                "city": getattr(einstein[0], "city", None),
            }
            if einstein
            else None
        ),
        "first_events": [
            _short_event(e, "start_date", "state", "country") for e in by_start[:PRESEASON_FIRST]
        ],
        "top_projected": [
            {
                "team": ty.team,
                "name": names.get(ty.team, ty.name),
                "norm_epa": ty.norm_epa,
                "first_event": (
                    {
                        "key": ty.next_event_key,
                        "name": ty.next_event_name,
                        "week": ty.next_event_week,
                    }
                    if ty.next_event_key
                    else None
                ),
            }
            for ty in top
        ],
        "last_champions": last["last_champions"],
        "last_top": [
            {"team": t, "name": names.get(t, n), "norm_epa": e} for t, n, e in last["last_top"]
        ],
    }


def _count(values: Any) -> Dict[str, int]:
    out: Dict[str, int] = defaultdict(int)
    for v in values:
        out[v] += 1
    return dict(sorted(out.items()))


def build_listing(
    objs: objs_type,
    teams: List[Team],
    today: date,
    place: Optional[PlaceLookup] = None,
    prev: Optional[PrevSeason] = None,
) -> Dict[str, Any]:
    """The listing file's content, without ``changed_at``."""
    year = objs[0].year
    events = [e for e in objs[2].values()]
    place = place or _places(year)
    prev = prev or prev_season
    names = {t.team: t.name for t in teams}
    cands, next_keys = candidates(events, today)
    by_key = {e.key: e for e in events}

    rosters: Dict[str, List[List[Any]]] = defaultdict(list)
    for te in sorted(objs[3].values(), key=lambda te: te.team):
        rosters[te.event].append([te.team, names.get(te.team, te.team_name)])

    later = sorted(
        (e for e in events if e.start_date > _iso(today)), key=lambda e: (e.start_date, e.key)
    )
    return {
        "year": year,
        "events": {
            k: _event_entry(by_key[k], rosters.get(k, []), place) for k in cands + next_keys
        },
        "next": next_keys,
        "next_five": [
            _short_event(e, "start_date", "week", "state", "country") for e in later[:NEXT_FIVE]
        ],
        "strength": _strength(events, next_keys),
        "weeks": season_weeks(events),
        "preseason": _preseason(year, events, list(objs[1].values()), names, today, prev),
        "unsettled": season_windows(events),
    }


# ----------------------------------------------------------------- the live


def _result(m: Match) -> bool:
    return m.status == MatchStatus.COMPLETED


def match_row(m: Match) -> Dict[str, Any]:
    """A MatchRowData (contract 5.4)."""
    d = m.to_dict()
    done = _result(m)
    pred = _enum(m.epa_winner)
    return {
        "key": m.key,
        "name": d.get("display_name") or d.get("match_name"),
        "red": m.get_red(),
        "blue": m.get_blue(),
        "red_alliance": d.get("red_alliance"),
        "blue_alliance": d.get("blue_alliance"),
        "red_score": m.red_score if done else None,
        "blue_score": m.blue_score if done else None,
        "winner": _enum(m.winner) if done else None,
        "pred_winner": pred if pred in ("red", "blue") else None,
        "red_win_prob": m.epa_win_prob,
        "red_score_pred": m.epa_red_score_pred,
        "blue_score_pred": m.epa_blue_score_pred,
        "time": m.time,
        "predicted_time": m.predicted_time,
        "status": _enum(m.status),
    }


def _finals_winner(matches: List[Match]) -> Optional[str]:
    wins: Dict[str, int] = defaultdict(int)
    for m in matches:
        if m.comp_level == CompLevel.FINAL and _result(m) and m.winner is not None:
            wins[_enum(m.winner)] += 1
    for color in ("red", "blue"):
        if wins[color] >= 2:
            return color
    return None


def champion_teams(matches: List[Match]) -> List[int]:
    """The winning alliance's teams over its finals matches (backups
    included), in order of first appearance; [] before the final is
    decided."""
    color = _finals_winner(matches)
    if color is None:
        return []
    out: List[int] = []
    for m in sorted(matches, key=lambda m: m.time):
        if m.comp_level != CompLevel.FINAL:
            continue
        for t in m.get_red() if color == "red" else m.get_blue():
            if t not in out:
                out.append(t)
    return out


def _champion(matches: List[Match]) -> Optional[Dict[str, Any]]:
    color = _finals_winner(matches)
    if color is None:
        return None
    finals = [m for m in matches if m.comp_level == CompLevel.FINAL]
    chip = None
    for m in finals:
        chip = m.to_dict().get(f"{color}_alliance") or chip
    name = None
    if chip and chip.startswith("A") and chip[1:].isdigit():
        name = f"Alliance {chip[1:]}"
    return {"chip": chip, "name": name, "teams": champion_teams(matches)}


def _stage(matches: List[Match]) -> str:
    quals = [m for m in matches if m.comp_level == CompLevel.QUAL]
    elims = [m for m in matches if m.comp_level != CompLevel.QUAL]
    if _finals_winner(matches) is not None:
        return "finished"
    if any(_result(m) for m in elims):
        return "playoffs"
    if quals and all(_result(m) for m in quals):
        return "selection"
    if any(_result(m) for m in quals):
        return "quals"
    return "not_started"


def recent_and_upcoming(matches: List[Match]) -> Tuple[List[Match], List[Match]]:
    """Recent: the last three matches with a result, plus any match without
    a result scheduled before the latest result that has fewer than three
    later results; newest first. Upcoming: the next three of the rest without
    a result, by predicted time."""
    ordered = sorted(matches, key=lambda m: m.time)
    results = [m for m in ordered if _result(m)]
    recent = results[-RECENT:]
    pending: List[Match] = []
    if results:
        latest = results[-1].time
        for m in ordered:
            if _result(m) or m.time >= latest:
                continue
            later = sum(1 for r in results if r.time > m.time)
            if later < RECENT:
                pending.append(m)
    recent_all = sorted(recent + pending, key=lambda m: -m.time)
    taken = {m.key for m in pending}
    rest = [m for m in ordered if not _result(m) and m.key not in taken]
    rest.sort(key=lambda m: (m.predicted_time or m.time, m.time))
    return recent_all, rest[:UPCOMING]


def _ranking(team_events: List[TeamEvent], season_started: bool) -> List[List[Any]]:
    def epa(te: TeamEvent) -> Any:
        return te.epa if season_started else te.norm_epa

    rows = [
        [te.team, te.rank, te.qual_wins, te.qual_losses, te.qual_ties, epa(te), te.rps_per_match]
        for te in team_events
    ]
    if any(te.rank is not None for te in team_events):
        rows.sort(key=lambda r: (r[1] is None, r[1] or 0, r[0]))
    else:
        rows.sort(key=lambda r: (r[5] is None, -(r[5] or 0), r[0]))
    return rows


def build_live_events(objs: objs_type, keys: List[str]) -> Dict[str, Any]:
    matches: Dict[str, List[Match]] = defaultdict(list)
    for m in objs[4].values():
        matches[m.event].append(m)
    team_events: Dict[str, List[TeamEvent]] = defaultdict(list)
    for te in objs[3].values():
        team_events[te.event].append(te)
    season_started = any(_result(m) for m in objs[4].values())

    out: Dict[str, Any] = {}
    for key in keys:
        ms = matches.get(key, [])
        recent, upcoming = recent_and_upcoming(ms)
        out[key] = {
            "stage": _stage(ms),
            "qual_played": sum(1 for m in ms if m.comp_level == CompLevel.QUAL and _result(m)),
            "qual_total": sum(1 for m in ms if m.comp_level == CompLevel.QUAL),
            "playoff_played": sum(1 for m in ms if m.comp_level != CompLevel.QUAL and _result(m)),
            "recent": [match_row(m) for m in recent],
            "upcoming": [match_row(m) for m in upcoming],
            "ranking": _ranking(team_events.get(key, []), season_started),
            "champion": _champion(ms),
        }
    return out


# ------------------------------------------------------------------ publish


def _stored(key: str) -> Optional[Dict[str, Any]]:
    """The stored home file, or None when it does not exist. A read that
    fails is recorded (``read-failed``) and raised; a stored file that does
    not parse raises (this module is its only writer)."""
    from src.google.store_calls import record

    try:
        raw = site_store.get_fixed(key)
    except Exception:
        record("read-failed", key)
        raise
    if raw is None:
        return None
    return unzjson(raw)


def _write(key: str, data: bytes) -> bool:
    """``put_fixed`` of a home file; a write that fails is recorded
    (``write-failed``) and raised: the cycle stops before its snapshot, and
    the next cycle writes the home files (F1.4)."""
    from src.google.store_calls import record

    try:
        return site_store.put_fixed(key, data, HOME_CACHE)
    except Exception:
        record("write-failed", key)
        raise


def _built_in(run: Any, build: Callable[[], Any]) -> Optional[Any]:
    """``build()`` for a cycle: None when it raised, recorded in ``run`` as
    ``render-failed`` for both home files, whose last copies stay (F1.9);
    a build that succeeds clears that failure."""
    import traceback

    try:
        built = build()
    except Exception:
        traceback.print_exc()
        print("RENDER FAILED: home/listing, home/live; their last copies stay")
        run.fail("render-failed", LISTING)
        run.fail("render-failed", LIVE)
        return None
    run.clear("render-failed", LISTING)
    run.clear("render-failed", LIVE)
    return built


def publish_home(
    objs: objs_type,
    teams: List[Team],
    now: Optional[datetime] = None,
    place: Optional[PlaceLookup] = None,
    prev: Optional[PrevSeason] = None,
    run: Optional[Any] = None,
) -> Dict[str, bool]:
    """Write the listing file when its content changed and the live file
    always. Returns which were written.

    ``run`` (a cycle's run of the failure record): the files are built
    inside it, so files that cannot be built from the data read keep their
    last copies and are recorded as ``render-failed`` (F1.9), and the
    cycle goes on; they are built again at the next cycle, which clears the
    failure. Without a run a builder that raises goes up. A store read or
    write that fails always goes up, recorded."""
    now = _now(now)
    stamp = now.isoformat()
    # Last season's summary is read (retried, then the cycle stops) only
    # while the season has not started, before anything is built.
    prev = prev or prev_season
    starts = [e.start_date for e in objs[2].values()]
    year = objs[0].year
    last = prev(year) if not starts or now.date().isoformat() < min(starts) else None

    def build() -> Tuple[Dict[str, Any], Dict[str, Any]]:
        listing = build_listing(objs, teams, now.date(), place, lambda y: last)
        return listing, build_live_events(objs, list(listing["events"]))

    if run is None:
        listing, events = build()
    else:
        built = _built_in(run, build)
        if built is None:
            return {"listing": False, "live": False}
        listing, events = built

    old_listing = _stored(LISTING)
    old_body = dict(old_listing or {})
    old_body.pop("changed_at", None)
    wrote_listing = False
    if old_listing is None or old_body != orjson.loads(orjson.dumps(listing)):
        listing_out = {"year": listing["year"], "changed_at": stamp, **listing}
        wrote_listing = _write(LISTING, zjson(listing_out))

    old_live = _stored(LIVE)
    same = old_live is not None and old_live.get("events") == orjson.loads(orjson.dumps(events))
    live = {
        "year": listing["year"],
        "changed_at": old_live.get("changed_at") if same and old_live else stamp,
        "checked_at": stamp,
        "events": events,
        "unsettled": listing["unsettled"],
    }
    wrote_live = _write(LIVE, zjson(live))
    return {"listing": wrote_listing, "live": wrote_live}


def stamp_checked(now: Optional[datetime] = None) -> bool:
    """A gate probe succeeded with nothing new: rewrite only ``checked_at``
    in the stored live file, while a listed event is within its dates.
    Returns whether it wrote."""
    now = _now(now)
    listing = _stored(LISTING)
    live = _stored(LIVE)
    if listing is None or live is None:
        return False
    if not being_checked(listing.get("events") or {}, now):
        return False
    live["checked_at"] = now.isoformat()
    return _write(LIVE, zjson(live))
