import json
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple, Union, cast

import src.tba.main as tba_main
from src.tba import cache as tba_cache
from src.tba.breakdown import clean_breakdown, post_clean_breakdown
from src.tba.clean_data import (
    TEAM_NUMBER_MASK,
    clean_district,
    clean_state,
    get_match_time,
    parse_team,
)
from src.tba.constants import (
    DISTRICT_OVERRIDES,
    EVENT_BLACKLIST,
    EVENT_CORRECTIONS,
    EVENT_TYPE_OVERRIDES,
    MATCH_BLACKLIST,
)
from src.tba.main import get_tba
from src.tba.types import AllianceDict, EventDict, MatchDict, TeamDict
from src.types.enums import CompLevel, EventType, MatchStatus, MatchWinner


def get_timestamp_from_str(date: str):
    return int(time.mktime(datetime.strptime(date, "%Y-%m-%d").timetuple()))


BREAKDOWN_GRACE_SECONDS = 24 * 3600


def defer_missing_breakdown(
    year: int, completed: bool, has_breakdown: bool, match_time: int, now_ts: int
) -> bool:
    return (
        year >= 2016
        and completed
        and not has_breakdown
        and now_ts - match_time < BREAKDOWN_GRACE_SECONDS
    )


def get_teams(cache: bool = True) -> List[TeamDict]:
    out: List[TeamDict] = []
    for i in range(50):
        data, _ = get_tba("teams/" + str(i), etag=None, cache=cache)
        if type(data) is bool:
            continue
        for data_team in data:
            num = data_team["key"][3:]
            new_data: TeamDict = {
                "team": num,
                "name": data_team["nickname"],
                "rookie_year": data_team["rookie_year"],
                "country": data_team["country"],
                "state": clean_state(data_team["state_prov"]),
                "city": data_team.get("city"),
                "postal_code": data_team.get("postal_code"),
            }
            out.append(new_data)
    return out


def get_districts(
    year: int, etag: Optional[str] = None, cache: bool = True
) -> Tuple[List[Tuple[str, str]], Optional[str]]:
    out: List[Tuple[str, str]] = []
    data, new_etag = get_tba("districts/" + str(year), etag=etag, cache=cache)
    if type(data) is bool:
        return out, new_etag
    for district in data:
        out.append((district["key"], district["abbreviation"]))
    return out, new_etag


def get_district_teams(
    district: str, etag: Optional[str] = None, cache: bool = True
) -> Tuple[List[int], Optional[str]]:
    out: List[int] = []
    data, new_etag = get_tba(
        "district/" + str(district) + "/teams", etag=etag, cache=cache
    )
    if type(data) is bool:
        return out, new_etag
    for team in data:
        out.append(int(team["key"][3:]))
    return out, new_etag


def get_event_teams(
    event: str,
    etag: Optional[str] = None,
    cache: bool = True,
    fresh: bool = False,
) -> Tuple[List[int], Optional[str]]:
    query_str = "event/" + str(event) + "/teams/simple"
    data, new_etag = get_tba(query_str, etag=etag, cache=cache, fresh=fresh)
    if type(data) is bool:
        return [], new_etag
    if not isinstance(data, list):
        raise _unreadable_answer(query_str, data)
    out: List[int] = []
    for row in data:
        team = _team_of(row.get("key") if isinstance(row, dict) else None)
        if team is None:
            # One unreadable roster row is left out and is a failure (F2.3).
            tba_main.unreadable(query_str, data)
            continue
        out.append(team)
    return out, new_etag


def _unreadable_answer(path: str, data: Any) -> Exception:
    """A whole 200 answer not of TBA's shape, as the fault it is."""
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return tba_main.TBAUnreadable(path, 200, raw, None)


_TEAM_KEY = re.compile(r"(?:frc)?(\d{1,5})[B-Zb-z]?")


def _team_of(key: Any) -> Optional[int]:
    """The team id of a TBA team key ("frc604", "frc604B"), or None when the
    value is not one this code can read."""
    if not isinstance(key, str):
        return None
    m = _TEAM_KEY.fullmatch(key)
    if m is None or int(m.group(1)) > TEAM_NUMBER_MASK:
        return None
    return parse_team(key)


def _match_teams(match: Any) -> Optional[List[int]]:
    """Both alliances' teams of one match, or None when TBA's match is not
    shaped as one this code can read."""
    alliances = match.get("alliances") if isinstance(match, dict) else None
    if not isinstance(alliances, dict):
        return None
    keys: List[Any] = []
    for side in ("red", "blue"):
        alliance = alliances.get(side)
        if not isinstance(alliance, dict) or not isinstance(alliance.get("team_keys"), list):
            return None
        keys += alliance["team_keys"]
    teams = [_team_of(k) for k in keys]
    if any(t is None for t in teams):
        return None
    return [t for t in teams if t is not None]


def _count_matches(path: str, matches: Any) -> int:
    """The readable matches of a matches answer (F2.2, F2.3): "no such thing"
    is none; an unreadable match is not counted and is a failure naming the
    event; a whole answer read clears that failure."""
    if type(matches) is bool:
        return 0
    if not isinstance(matches, list):
        raise _unreadable_answer(path, matches)
    counted = sum(1 for match in matches if _match_teams(match) is not None)
    if counted < len(matches):
        tba_main.unreadable(path, matches)
    else:
        tba_main.readable(path)
    return counted


OFFSEASON_REVALIDATION_HOURS = 24

# Probe-freshness window: start-1d .. end+1d. Inside it, rosters and
# schedules change hour to hour (day-of imports), so probes always refetch.
PROBE_WINDOW_BEFORE_DAYS = 1
PROBE_WINDOW_AFTER_DAYS = 1


def _in_probe_window(start_date: str, end_date: str) -> bool:
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d")
    except ValueError:
        return False
    now = datetime.now()
    return (
        start - timedelta(days=PROBE_WINDOW_BEFORE_DAYS)
        <= now
        <= end + timedelta(days=PROBE_WINDOW_AFTER_DAYS + 1)
    )


def _probe_mode(
    url: str, cache: bool, tier_probes: bool, in_window: bool
) -> Tuple[bool, bool]:
    """(cache, fresh) for one offseason quality-filter probe.

    Freshness tier (TBA cache design §2.3): partial cycles re-run the filters
    every cycle so that an event which failed them earlier (empty roster, no
    schedule yet) can enter once TBA fills in — but that must not mean two
    network round-trips per type-99 event per cycle, so the pickle is served
    unless the manifest says this path has gone stale. A full cycle is an
    explicit "rebuild from TBA": it must refetch every probe, or a roster
    cached while the event was still empty survives the rebuild and the event
    stays dropped (2026mirr, first deploy of the filters).

    Any probe that does go to the network goes UNCONDITIONALLY — never with
    If-None-Match. TBA's etags are not content fingerprints: 2026wvrox's
    roster went 0 -> 30 teams with no etag change, so a conditional
    revalidation 304'd and re-served the empty pickle on every cycle, keeping
    the event dropped forever. Events inside their date window skip the tier
    entirely and refetch every cycle (day-of roster/schedule imports)."""
    if in_window:
        return False, True
    if cache:
        return True, False
    if tier_probes and not tba_cache.needs_revalidation(
        url, OFFSEASON_REVALIDATION_HOURS
    ):
        return True, False
    return False, True


def get_raw_offseason_events(year: int) -> List[Dict[str, Any]]:
    """Raw TBA event dicts for the type-99 events subject to the offseason
    quality filters, served from the cached events-list pickle (no network
    when the pickle exists). Used by check_year_partial to watch events that
    were dropped by the filters — nothing else re-evaluates them, because a
    roster or schedule filling in moves neither the year's events-list etag
    nor any etag the gate otherwise checks."""
    if year < 2025:
        return []
    data, _ = get_tba("events/" + str(year), etag=None, cache=True)
    if type(data) is bool:
        return []
    out: List[Dict[str, Any]] = []
    for event in data:
        key = event["key"]
        if "tempclone" in key or key in EVENT_BLACKLIST:
            continue
        if int(event["event_type"]) != 99 or key in EVENT_TYPE_OVERRIDES:
            continue
        out.append(event)
    return out


def probe_offseason_event(key: str) -> Optional[Tuple[List[int], int]]:
    """Fresh (unconditional — see _probe_mode on why never conditional)
    quality-filter probe for one offseason event: (parsed team ids, readable
    match count). None when TBA did not answer readably: the event stays
    unjudged and the fault is in the failure record (F2.1, F2.3)."""

    def probe() -> Tuple[List[int], int]:
        teams = get_event_teams(key, etag=None, cache=False, fresh=True)[0]
        path = "event/" + key + "/matches"
        matches = get_tba(path, etag=None, cache=False, fresh=True)[0]
        return teams, _count_matches(path, matches)

    result = tba_main.answered(probe)
    return None if isinstance(result, tba_main.Unanswered) else result


def _offseason_viable(event: Dict[str, Any], cache: bool, tier_probes: bool) -> bool:
    """The offseason quality filters for one event: at least 6 teams, and a
    readable match unless the event is still to come or ended under a day
    ago. "No such thing" (a 404 or an empty list) is not viable (F2.2); a
    fault raises for the caller to record (F2.1)."""
    key = event["key"]
    teams_path = f"event/{key}/teams/simple"
    matches_path = f"event/{key}/matches"
    in_window = _in_probe_window(event["start_date"], event["end_date"])
    teams_cache, teams_fresh = _probe_mode(teams_path, cache, tier_probes, in_window)
    event_teams = get_event_teams(key, etag=None, cache=teams_cache, fresh=teams_fresh)[0]
    if len(event_teams) < 6:
        return False
    # Placeholder teams (FIRST's 9970-9999 demo entries) are NOT grounds to
    # drop the event: they routinely pad rosters at otherwise healthy
    # offseason events. The EPA protection sits a layer down —
    # src/models/template.py sets skip_update for any match containing one,
    # and offseason events are frozen regardless. Stripping them here is not
    # an option either: get_event_matches drops any alliance with <3 teams, so
    # removing a demo team would delete the real match with it.
    matches_cache, matches_fresh = _probe_mode(matches_path, cache, tier_probes, in_window)
    matches = get_tba(matches_path, etag=None, cache=matches_cache, fresh=matches_fresh)[0]
    # B/C/D teams parse into packed ids rather than raising, so they no
    # longer take the event down with them; a match still unreadable is not
    # counted and is a failure (F2.3).
    counted = _count_matches(matches_path, matches)
    end_date = datetime.strptime(event["end_date"], "%Y-%m-%d")
    return not (counted == 0 and (datetime.now() - end_date).days >= 1)


def _timezone(key: str, event: Dict[str, Any]) -> Optional[str]:
    """TBA's time zone for the event, unless the event correction table
    replaces it (F6.4)."""
    correction = EVENT_CORRECTIONS.get(key)
    if correction is not None and "timezone" in correction:
        return correction["timezone"]
    return event.get("timezone")


def youtube_webcasts(webcasts: List[Dict[str, Any]]) -> List[Dict[str, Optional[str]]]:
    """TBA's YouTube webcasts in TBA's order, as {channel, date}. The channel
    is the video id; date is the day TBA files it under, or None."""
    out: List[Dict[str, Optional[str]]] = []
    for webcast in webcasts or []:
        if webcast.get("type") != "youtube" or not webcast.get("channel"):
            continue
        out.append({"channel": webcast["channel"], "date": webcast.get("date")})
    return out


def get_events(
    year: int,
    etag: Optional[str] = None,
    cache: bool = True,
    tier_probes: bool = False,
) -> Tuple[List[EventDict], Optional[str]]:
    out: List[EventDict] = []
    data, new_etag = get_tba("events/" + str(year), etag=etag, cache=cache)
    if type(data) is bool:
        return out, new_etag

    for event in data:
        key: str = event["key"]

        if "tempclone" in key:
            continue

        # filters out partial/missing events
        if key in EVENT_BLACKLIST:
            continue

        unjudged = False
        event_type_int = int(event["event_type"])
        if event_type_int in (99, 100) and key not in EVENT_TYPE_OVERRIDES:
            if event_type_int == 100:
                continue  # preseason
            # offseason events are ingested for 2025+ with quality filters
            if year < 2025:
                continue
            viable = tba_main.answered(
                lambda: _offseason_viable(event, cache, tier_probes)
            )
            if isinstance(viable, tba_main.Unanswered):
                # TBA did not answer: the caller keeps the event only if it
                # was included before (F2.1).
                unjudged = True
            elif not viable:
                continue

        event_type_dict: Dict[int, EventType] = defaultdict(lambda: EventType.INVALID)
        event_type_dict[0] = EventType.REGIONAL
        event_type_dict[1] = EventType.DISTRICT
        event_type_dict[2] = EventType.DISTRICT_CMP
        event_type_dict[3] = EventType.CHAMPS_DIV
        event_type_dict[4] = EventType.EINSTEIN
        # rename district divisions to district championship
        event_type_dict[5] = EventType.DISTRICT_CMP
        # rename festival of championships to einsteins
        event_type_dict[6] = EventType.EINSTEIN
        event_type_dict[99] = EventType.OFFSEASON

        event_type = event_type_dict[event_type_int]
        if key in EVENT_TYPE_OVERRIDES:
            event_type = EVENT_TYPE_OVERRIDES[key]

        if event["district"] is not None:
            event["district"] = event["district"]["abbreviation"]

        if event["key"] in DISTRICT_OVERRIDES:
            event["district"] = DISTRICT_OVERRIDES[event["key"]]

        # assigns worlds to week 8
        if event_type.is_champs():
            event["week"] = 8

        if event_type == EventType.OFFSEASON:
            event["week"] = 9

        # filter out incomplete events
        if "week" not in event or event["week"] is None:
            continue

        # bug in TBA API
        if year != 2016 and event_type in [
            EventType.REGIONAL,
            EventType.DISTRICT,
            EventType.DISTRICT_CMP,
        ]:
            event["week"] += 1

        video: Optional[str] = None
        webcasts = event["webcasts"]
        if len(webcasts) > 0:
            video_type = webcasts[0]["type"]
            if video_type == "twitch":
                video = "https://www.twitch.tv/" + webcasts[0]["channel"]
            elif video_type == "youtube":
                video = "https://www.youtube.com/watch?v=" + webcasts[0]["channel"]

            if video is not None and len(video) > 50:
                video = None

        new_data: EventDict = {
            "year": year,
            "key": key,
            "name": cast(str, event["name"])[:100],
            "country": cast(str, event["country"]),
            "state": clean_state(event["state_prov"]),
            "district": clean_district(event["district"]),
            "start_date": cast(str, event["start_date"]),
            "end_date": cast(str, event["end_date"]),
            "time": get_timestamp_from_str(event["start_date"]),
            "type": event_type,
            "week": cast(int, event["week"]),
            "video": video,
            "timezone": _timezone(key, event),
            "playoff_type": event.get("playoff_type"),
            "first_event_code": event.get("first_event_code"),
            "webcasts": youtube_webcasts(webcasts),
            "city": event.get("city"),
        }
        if unjudged:
            new_data["unjudged"] = True

        out.append(new_data)

    return out, new_etag


# Rounds in the order they are played.
_ROUND_ORDER = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}


def _timed(m: Dict[str, Any]) -> bool:
    return isinstance(m.get("time"), int) and not isinstance(m["time"], bool) and m["time"] != 0


def match_times(matches: List[Any], event_time: int) -> Dict[str, int]:
    """The time the mirror gives each match, by key: the order every reader,
    the EPA replay first, rates and lists an event's matches in. An event
    plays its rounds in order, so every match of a later round is placed
    after the event's latest match of an earlier round.

    TBA's ``time`` is the scheduled time, kept when it is in round order. A
    qualification match TBA gives no time is placed from the event's start
    (``get_match_time`` adds the round, set and match). A later round with a
    match that is untimed, or timed at or before the latest match of an
    earlier round, is placed whole after that match, in bracket order.
    2026miwyo's finals have no time; 2025alhu's last qualification matches
    keep scheduled times among the playoff matches though they were played
    the evening before; 2024micmp2's playoff matches keep times a day early;
    2006nh's are timed in 1900. Placed by TBA's times, the EPA replay rated
    playoff matches before qualification matches."""
    rounds: Dict[str, List[Dict[str, Any]]] = {level: [] for level in _ROUND_ORDER}
    for m in matches:
        if isinstance(m, dict) and m.get("comp_level") in _ROUND_ORDER:
            rounds[m["comp_level"]].append(m)
    out: Dict[str, int] = {}
    latest = event_time
    for level, members in rounds.items():
        whole = level != "qm" and not all(_timed(m) and m["time"] > latest for m in members)
        for m in members:
            if whole or not _timed(m):
                out[m["key"]] = get_match_time(
                    CompLevel(level), m["set_number"], m["match_number"], latest
                )
            else:
                out[m["key"]] = m["time"]
        latest = max([latest] + [out[m["key"]] for m in members])
    return out


def get_event_matches(
    year: int,
    event: str,
    event_time: int,
    etag: Optional[str] = None,
    cache: bool = True,
) -> Tuple[List[MatchDict], Optional[str]]:
    out: List[MatchDict] = []
    query_str = "event/" + str(event) + "/matches"
    matches, new_etag = get_tba(query_str, etag=etag, cache=cache)

    if type(matches) is bool:
        return out, new_etag
    if not isinstance(matches, list):
        raise _unreadable_answer(query_str, matches)

    now_ts = int(datetime.now().timestamp())
    unreadable = False
    times = match_times(matches, event_time)

    for match in matches:
        if _match_teams(match) is None:
            # Not counted, and a failure naming the event (F2.3).
            unreadable = True
            continue
        red_teams: List[str] = match["alliances"]["red"]["team_keys"]
        red_dq_teams: List[str] = match["alliances"]["red"]["dq_team_keys"]
        red_surrogate_teams: List[str] = match["alliances"]["red"][
            "surrogate_team_keys"
        ]
        blue_teams: List[str] = match["alliances"]["blue"]["team_keys"]
        blue_dq_teams: List[str] = match["alliances"]["blue"]["dq_team_keys"]
        blue_surrogate_teams: List[str] = match["alliances"]["blue"][
            "surrogate_team_keys"
        ]

        if match["key"] in MATCH_BLACKLIST:
            continue

        if year <= 2004 and (len(set(red_teams)) < 2 or len(set(blue_teams)) < 2):
            continue

        if year > 2004 and (len(set(red_teams)) < 3 or len(set(blue_teams)) < 3):
            continue

        if len(set(red_teams).intersection(set(blue_teams))) > 0:
            continue

        red_score = match.get("alliances", {}).get("red", {}).get("score", None)
        blue_score = match.get("alliances", {}).get("blue", {}).get("score", None)
        status = MatchStatus.UPCOMING
        if red_score >= 0 and blue_score >= 0:
            status = MatchStatus.COMPLETED

        winner = None
        if status == MatchStatus.COMPLETED:
            raw_winner: Optional[str] = match.get("winning_alliance", None)
            if raw_winner == "red":
                winner = MatchWinner.RED
            elif raw_winner == "blue":
                winner = MatchWinner.BLUE
            elif red_score > blue_score:
                winner = MatchWinner.RED
            elif blue_score > red_score:
                winner = MatchWinner.BLUE
            else:
                winner = MatchWinner.TIE

            if year == 2015 and match["comp_level"] == "qm":
                winner = None

        red_teams = [str(parse_team(team)) for team in red_teams]
        blue_teams = [str(parse_team(team)) for team in blue_teams]

        breakdown = match.get("score_breakdown", {}) or {}
        red_breakdown = clean_breakdown(
            match["key"], "red", year, breakdown.get("red", None), red_score
        )
        blue_breakdown = clean_breakdown(
            match["key"], "blue", year, breakdown.get("blue", None), blue_score
        )

        red_breakdown, blue_breakdown = post_clean_breakdown(
            match["key"], year, red_breakdown, blue_breakdown
        )

        video = None
        if "videos" in match:
            if len(match["videos"]) > 0:
                if match["videos"][0]["type"] == "youtube":
                    video = match["videos"][0]["key"].split("&")[0].split("?")[0]
                    if len(video) > 20:
                        video = None

        time: int = times[match["key"]]

        if defer_missing_breakdown(
            year,
            status == MatchStatus.COMPLETED,
            breakdown.get("red") is not None and breakdown.get("blue") is not None,
            time,
            now_ts,
        ):
            status = MatchStatus.UPCOMING
            winner = None
            red_score = None
            blue_score = None

        comp_level = CompLevel.INVALID
        if match["comp_level"] == "qm":
            comp_level = CompLevel.QUAL
        elif match["comp_level"] == "ef":
            comp_level = CompLevel.EIGHTH
        elif match["comp_level"] == "qf":
            comp_level = CompLevel.QUARTER
        elif match["comp_level"] == "sf":
            comp_level = CompLevel.SEMI
        elif match["comp_level"] == "f":
            comp_level = CompLevel.FINAL

        match_data: MatchDict = {
            "event": event,
            "key": cast(str, match["key"]),
            "comp_level": comp_level,
            "set_number": cast(int, match["set_number"]),
            "match_number": cast(int, match["match_number"]),
            "status": status,
            "video": video,
            "red_1": int(red_teams[0]),
            "red_2": int(red_teams[1]),
            "red_3": int(red_teams[2]) if len(red_teams) > 2 else None,
            "red_dq": ",".join([str(parse_team(t)) for t in red_dq_teams]),
            "red_surrogate": ",".join(
                [str(parse_team(t)) for t in red_surrogate_teams]
            ),
            "blue_1": int(blue_teams[0]),
            "blue_2": int(blue_teams[1]),
            "blue_3": int(blue_teams[2]) if len(blue_teams) > 2 else None,
            "blue_dq": ",".join([str(parse_team(t)) for t in blue_dq_teams]),
            "blue_surrogate": ",".join(
                [str(parse_team(t)) for t in blue_surrogate_teams]
            ),
            "winner": winner,
            "time": time,
            "predicted_time": cast(Optional[int], match["predicted_time"]),
            "red_score": red_score,
            "blue_score": blue_score,
            "red_score_breakdown": red_breakdown,
            "blue_score_breakdown": blue_breakdown,
        }
        out.append(match_data)

    if unreadable:
        tba_main.unreadable(query_str, matches)
    else:
        tba_main.readable(query_str)
    return out, new_etag


def get_event_rankings(
    event: str, etag: Optional[str] = None, cache: bool = True
) -> Tuple[Dict[int, int], Optional[str]]:
    """(team -> rank, etag). An event with no rankings yet (`null`, or a 404:
    some older events are not populated) has none. A row that does not name
    a team and a rank is dropped from the ranks and is a failure naming the
    event (F2.3); a fault raises for the caller, who keeps the stored ranks
    (F2.1)."""
    out: Dict[int, int] = {}
    query_str = "event/" + str(event) + "/rankings"
    data, new_etag = get_tba(query_str, etag=etag, cache=cache)
    if type(data) is bool or data is None:
        return out, new_etag
    if not isinstance(data, dict):
        raise _unreadable_answer(query_str, data)
    rankings = data.get("rankings")
    if rankings is None:
        return out, new_etag
    if not isinstance(rankings, list):
        raise _unreadable_answer(query_str, data)
    unreadable = False
    for ranking in rankings:
        # Per row: one unreadable row once truncated the rest of the table
        # (2026sunshow: frc5507B ranked 10th of 31, so 22 teams showed -1).
        team = _team_of(ranking.get("team_key") if isinstance(ranking, dict) else None)
        rank = ranking.get("rank") if isinstance(ranking, dict) else None
        if team is None or not isinstance(rank, int) or isinstance(rank, bool):
            unreadable = True
            continue
        out[team] = rank
    if unreadable:
        tba_main.unreadable(query_str, data)
    else:
        tba_main.readable(query_str)
    return out, new_etag


class UnreadableAlliances(ValueError):
    """An alliance answer not of TBA's shape."""


def parse_alliances(data: Any) -> Optional[List[AllianceDict]]:
    """TBA's alliance list, normalized, in TBA's (bracket) order.

    None when TBA has no alliances (`null` during qualifications, and every
    event before 2010; `[]` at events that played playoffs without uploading
    a selection, such as 2025bc). A partial list during selection carries only `picks`
    and `declines` (2026isios, Tue 12-08 01:16 PT), so name and backup are
    optional; an alliance with no parseable pick is kept with no teams so the
    list position (the alliance number) stays right.

    Raises UnreadableAlliances for an answer not of TBA's shape (not a list,
    an alliance that is not an object, `picks` missing or not a list of
    strings, a backup that is not an object): a list read from it could put
    teams in the wrong alliance, so the caller keeps what it has."""
    if data is None or data == []:
        return None
    if not isinstance(data, list):
        raise UnreadableAlliances(f"not a list: {type(data).__name__}")
    out: List[AllianceDict] = []
    for position, alliance in enumerate(data, start=1):
        if not isinstance(alliance, dict):
            raise UnreadableAlliances(f"alliance {position} is {type(alliance).__name__}")
        raw_picks = alliance.get("picks")
        if not isinstance(raw_picks, list) or not all(isinstance(p, str) for p in raw_picks):
            raise UnreadableAlliances(f"alliance {position} picks: {raw_picks!r}"[:200])
        picks: List[int] = []
        for pick in raw_picks:
            try:
                picks.append(parse_team(pick))
            except ValueError:
                continue
        backup: Optional[Dict[str, int]] = None
        raw_backup = alliance.get("backup")
        if raw_backup is not None and not isinstance(raw_backup, dict):
            raise UnreadableAlliances(f"alliance {position} backup: {raw_backup!r}"[:200])
        if raw_backup and raw_backup.get("in") and raw_backup.get("out"):
            try:
                backup = {
                    "in": parse_team(raw_backup["in"]),
                    "out": parse_team(raw_backup["out"]),
                }
            except (ValueError, TypeError, AttributeError):
                backup = None
        name = alliance.get("name")
        out.append(
            {
                "name": name if isinstance(name, str) and name else None,
                "picks": picks,
                "backup": backup,
            }
        )
    return out


def get_event_alliances(
    event: str, etag: Optional[str] = None, cache: bool = True
) -> Tuple[Union[bool, Optional[List[AllianceDict]]], Optional[str]]:
    """(alliances, etag). `True` means "keep what you have": a 304, a 404, or
    an answer that could not be read (D7). Otherwise the normalized list, or
    None when TBA has none. A fault raises for the caller, who keeps the
    stored list (F2.1)."""
    query_str = "event/" + str(event) + "/alliances"
    data, new_etag = get_tba(query_str, etag=etag, cache=cache)
    if data is True or data is False:
        return True, new_etag
    try:
        return parse_alliances(data), new_etag
    except Exception as e:
        # One event's odd answer must not fail the season's cycle: keep the
        # stored list, and drop the ETag so the next read asks again.
        print(f"ALLIANCES UNREADABLE {event} ({type(e).__name__}: {e}); keeping the stored list")
        return True, None


def get_media(path: str, etag: Optional[str]) -> Tuple[Union[Any, bool], Optional[str]]:
    """A media answer for the avatar fetch (items 5, 6): `event/{key}/team_media`
    or `team/frc{n}/media/{year}`. Straight to TBA, conditional when `etag` is
    given, never through the pickle cache or its GCS archives (an event's
    media answer is about 150 KB and only its avatars are kept). Returns
    (answer, etag), (True, etag) on 304, (False, None) on a 404 or when TBA
    did not answer readably (the fault is recorded; the caller keeps the
    previous icons)."""
    answer = tba_main.answered(lambda: tba_main._get_tba(path, etag))
    if isinstance(answer, tba_main.Unanswered):
        return False, None
    return answer
