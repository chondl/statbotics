import calendar
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Set, Tuple, TypeVar, Union

import src.tba.main as tba_main
from src import failures
from src.data import trailing
from src.data.utils import objs_type
from src.db.models import ETag, Event, Team, TeamEvent, TeamYear, match_dict_to_objs
from src.tba import cache as tba_cache
from src.tba.clean_data import format_team
from src.tba.constants import DISTRICT_MAPPING
from src.tba.read_tba import AllianceDict, EventDict, MatchDict
from src.tba.read_tba import get_district_teams as get_district_teams_tba
from src.tba.read_tba import get_districts as get_districts_tba
from src.tba.read_tba import get_event_alliances as get_event_alliances_tba
from src.tba.read_tba import get_event_matches as get_event_matches_tba
from src.tba.read_tba import get_event_rankings as get_event_rankings_tba
from src.tba.read_tba import get_event_teams as get_event_teams_tba
from src.tba.read_tba import get_events as get_events_tba
from src.tba.read_tba import get_raw_offseason_events as get_raw_offseason_events_tba
from src.tba.read_tba import get_teams as get_teams_tba
from src.tba.read_tba import probe_offseason_event as probe_offseason_event_tba
from src.site.freshness import event_window, is_settled
from src.types.enums import CompLevel, EventStatus, MatchStatus, MatchWinner
from src.utils.utils import get_team_event_key, get_team_year_key

OS = Optional[str]
# get_event_alliances' answer: True keeps the stored list (a 304, or TBA could
# not be read); otherwise the list, or None when TBA has none.
AlliancesAnswer = Union[bool, Optional[List[AllianceDict]]]

# Freshness tiers (TBA cache design §2.3). The active tier spans
# start−1d .. end+EVENT_END_GRACE_DAYS: corrections cluster right after an
# event, so the grace side is wider than the old +1d. Current-year manifest
# entries outside the window revalidate at most once per day (the daily tier).
EVENT_END_GRACE_DAYS = 3
DAILY_REVALIDATION_HOURS = 24

# The per-event cache-key URLs the daily tier revalidates (get_tba keys).
_EVENT_TIER_SUFFIXES = ("/matches", "/rankings", "/alliances")

"""
HELPER FUNCTIONS
"""


def in_event_window(start_date: str, end_date: str, today: str) -> bool:
    """Active-tier membership: start−1d <= today <= end+3d. Dates stay naive
    UTC-less date strings compared lexically, exactly like the pre-tier code."""
    start = (datetime.strptime(start_date, "%Y-%m-%d") - timedelta(days=1)).strftime(
        "%Y-%m-%d"
    )
    end = (
        datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=EVENT_END_GRACE_DAYS)
    ).strftime("%Y-%m-%d")
    return start <= today <= end


# An event's tba-unreadable failure clears 48 hours after its end (F2.3): the
# end of its unsettled window. A partial cycle that passes over an event
# clears it during this many days after that, then stops asking.
SETTLED_CLEAR_DAYS = 7


def _clear_settled(event_obj: Event) -> None:
    """Clear the event's ``tba-unreadable`` failure once it has settled."""
    window = event_window(event_obj.start_date, event_obj.end_date)
    if window is None:
        return
    now_ms = int(failures.now().timestamp() * 1000)
    if window[1] <= now_ms < window[1] + SETTLED_CLEAR_DAYS * 86_400_000:
        tba_main.clear_unreadable(event_obj.key)


def load_teams(cache: bool = True) -> List[Team]:
    # teams/{page} pickles + etags live in the global archive (design §2.1)
    tba_cache.hydrate()
    teams = get_teams_tba(cache=cache)
    team_objs = [
        Team(
            team=int(team["team"]),
            name=team["name"],
            country=team["country"],
            state=team["state"],
            rookie_year=team["rookie_year"],
            city=team.get("city"),
            postal_code=team.get("postal_code"),
        )
        for team in teams
    ]
    return team_objs


def get_event_status(matches: List[MatchDict], year: int) -> EventStatus:
    num_matches = len(matches)
    num_qual_matches = len([m for m in matches if m["comp_level"] == CompLevel.QUAL])
    finals_matches = [m for m in matches if m["comp_level"] == CompLevel.FINAL]

    red_final_match_wins = len(
        [m for m in finals_matches if m["winner"] == MatchWinner.RED]
    )
    blue_final_match_wins = len(
        [m for m in finals_matches if m["winner"] == MatchWinner.BLUE]
    )
    max_finals_winner = max(red_final_match_wins, blue_final_match_wins)

    num_upcoming_matches = 0
    for match in matches:
        if match["status"] == MatchStatus.UPCOMING:
            num_upcoming_matches += 1

    elim_started = num_matches > num_qual_matches
    finals_finished = num_upcoming_matches == 0 or max_finals_winner >= 2

    event_status: EventStatus = EventStatus.COMPLETED
    if trailing.is_live_year(year):
        if num_matches == 0:
            event_status = EventStatus.UPCOMING
        elif not elim_started or not finals_finished:
            event_status = EventStatus.ONGOING
        else:
            event_status = EventStatus.COMPLETED
    elif num_matches == 0:
        return EventStatus.INVALID
    return event_status


def settle(status: EventStatus, settled: bool) -> EventStatus:
    """Once an event is settled (its unsettled window has ended,
    ``freshness.is_settled``), an event that played is Completed, whatever its
    playoff results: TBA may never fill in an off-season event's playoffs, and
    the mirror goes with the data it has (owner decision, the requirements'
    "Settled events"). An event that played no match stays as it is."""
    if settled and status == EventStatus.ONGOING:
        return EventStatus.COMPLETED
    return status


def _now_ms() -> int:
    """This module's clock (``datetime``, which tests replace), in ms. A
    naive time is read as UTC."""
    return calendar.timegm(datetime.now(timezone.utc).utctimetuple()) * 1000


def settle_events(
    event_objs: Dict[str, Event], team_event_objs: Dict[str, TeamEvent]
) -> None:
    """``settle`` every event and its team events: the one place an event's
    status changes when it settles, so a partial cycle that passes an event
    over completes it too."""
    now_ms = _now_ms()
    settled: Dict[str, EventStatus] = {}
    for event_obj in event_objs.values():
        status = settle(
            event_obj.status, is_settled(event_obj.start_date, event_obj.end_date, now_ms)
        )
        if status != event_obj.status:
            event_obj.status = status
            settled[event_obj.key] = status
    for te in team_event_objs.values():
        if te.event in settled:
            te.status = settled[te.event]


"""
MAIN FUNCTIONS
"""


def check_year_partial(
    year_num: int, event_objs: List[Event], etags: List[ETag]
) -> bool:
    etags_dict = {etag.path: etag for etag in etags}
    default_etag = ETag(year_num, "NA", "NA")

    def changed(read: Callable[[], Tuple[object, OS]], prev: OS) -> bool:
        """Whether a probe's etag moved. TBA answering nothing readable is no
        change: the gate keeps its decision until TBA answers (F2.1)."""
        got = tba_main.answered(read)
        if isinstance(got, tba_main.Unanswered):
            return False
        new = got[1]
        return new != prev and new is not None

    prev_etag = etags_dict.get(str(year_num) + "/events", default_etag).etag
    got = tba_main.answered(lambda: get_events_tba(year_num, etag=prev_etag, cache=False))
    if not isinstance(got, tba_main.Unanswered) and got[1] != prev_etag:
        return True  # If any new events

    for event_obj in event_objs:
        if event_obj.status == EventStatus.COMPLETED:
            continue

        start_date = datetime.strptime(event_obj.start_date, "%Y-%m-%d")
        end_date = datetime.strptime(event_obj.end_date, "%Y-%m-%d")
        if start_date - timedelta(days=1) > datetime.now():
            continue

        if end_date + timedelta(days=EVENT_END_GRACE_DAYS) < datetime.now():
            continue

        key, event_time = event_obj.key, event_obj.time
        prev_etag = etags_dict.get(key + "/matches", default_etag).etag
        if changed(
            lambda: get_event_matches_tba(year_num, key, event_time, prev_etag, cache=False),
            prev_etag,
        ):
            return True  # If any event has new matches, return True

        qual_matches = event_obj.qual_matches or 0
        current_match = event_obj.current_match or 0

        if event_obj.status != EventStatus.UPCOMING:
            prev_etag = etags_dict.get(key + "/rankings", default_etag).etag
            if changed(
                lambda: get_event_rankings_tba(key, prev_etag, cache=False), prev_etag
            ):
                return True  # If any event has new rankings, return True

        # Alliances: after the last qualification match, and at any event in
        # its window with no qualification matches. Division-alliance events
        # (2026cmptx, 2026micmp, 2026necmp) never have any, and are Upcoming
        # until their first playoff match, so without the second case their
        # alliances would never move the gate.
        quals_over = qual_matches > 0 and current_match >= qual_matches
        if not quals_over and qual_matches > 0:
            continue

        prev_etag = etags_dict.get(key + "/alliances", default_etag).etag
        if changed(
            lambda: get_event_alliances_tba(key, prev_etag, cache=False), prev_etag
        ):
            return True  # If any event has new alliances, return True

    # Offseason events dropped by the quality filters are invisible to every
    # check above: they are not in event_objs, and a roster or schedule
    # filling in does not move the year's events-list etag. Without this
    # block, such an event only re-enters when something unrelated fires the
    # gate (2026wvrox went live and stayed missing all day). Probe in-window
    # candidates FRESH — TBA etags are not content fingerprints, see
    # read_tba._probe_mode — and escalate once one would pass the filters.
    ingested = {event_obj.key for event_obj in event_objs}
    today = datetime.now().strftime("%Y-%m-%d")
    raw_events = tba_main.answered(lambda: get_raw_offseason_events_tba(year_num))
    if isinstance(raw_events, tba_main.Unanswered):
        # Unjudged: TBA did not answer the events list readably. The fault is
        # in the failure record (a note for an outage, src/tba/main.py) and no
        # candidate escalates (F2.1); nothing is stored, so the next tick
        # reads the list again.
        return False
    for raw_event in raw_events:
        key = raw_event["key"]
        if key in ingested:
            continue
        if not in_event_window(raw_event["start_date"], raw_event["end_date"], today):
            continue
        probe = probe_offseason_event_tba(key)
        if probe is None:
            continue  # unjudged: TBA did not answer readably (F2.1, F2.3)
        teams, num_matches = probe
        if len(teams) < 6:
            continue
        # Mirror get_events' matchless-past drop: escalating for an event the
        # filters would still reject would loop a full recompute every cycle.
        end_date = datetime.strptime(raw_event["end_date"], "%Y-%m-%d")
        if num_matches == 0 and (datetime.now() - end_date).days >= 1:
            continue
        return True  # A dropped offseason event would now pass the filters

    return False  # Otherwise return False


def process_year(
    year_num: int,
    teams: List[Team],
    objs: objs_type,
    partial: bool,
    cache: bool = True,
) -> Tuple[List[Team], objs_type]:
    (
        year_obj,
        team_year_objs_dict,
        event_objs_dict,
        team_event_objs_dict,
        match_objs_dict,
        etags_dict,
    ) = objs

    default_etag = ETag(year_num, "NA", "NA")
    new_etags_dict: Dict[str, ETag] = {}

    T = TypeVar("T")

    def call_tba(
        func: Callable[..., Tuple[T, OS]],
        path: str,
        revalidate: bool = False,
        trust: bool = False,
    ) -> Tuple[Union[T, tba_main.Unanswered], bool]:
        """One TBA read. A partial cycle keeps what it has when TBA does not
        answer readably (UNANSWERED, F2.1); a full cycle builds from TBA and
        has nothing to keep, so it stops (the fault is recorded first)."""
        prev_etag = etags_dict.get(path, default_etag).etag
        if partial and not revalidate:
            got = tba_main.answered(lambda: func(prev_etag, False))
        elif partial:
            # Daily tier (design §2.3): manifest-backed conditional GET
            # (etag=None + cache=False makes get_tba send the stored etag).
            # A 304 serves the cached pickle — real data, not a bool — and a
            # 200 returns fresh data; either way the event flows through the
            # normal processing path below, so revalidation can never refresh
            # the manifest while dropping the data.
            got = tba_main.answered(lambda: func(None, False))
        else:
            # Full mode. trust=True (current-year event outside the active
            # window, validated within 24h) serves the pickle with zero TBA
            # requests; otherwise get_tba's manifest-backed conditional GET
            # revalidates — never more requests than the pre-tier refetch.
            got = tba_main.recorded(lambda: func(None, cache or trust))
        if isinstance(got, tba_main.Unanswered):
            return got, False
        out, new_etag = got
        if partial and new_etag is not None:
            new_etag_obj = ETag(year_num, path, new_etag)
            new_etags_dict[new_etag_obj.pk()] = new_etag_obj
        return out, new_etag is not None and new_etag != prev_etag

    today = datetime.now().strftime("%Y-%m-%d")

    teams_dict: Dict[int, Team] = {team.team: team for team in teams}
    team_first_event_dict: Dict[int, Tuple[OS, int]] = {}

    # maps team to district_abbrev (or None if not in a district)
    team_to_district: Dict[int, OS] = {}

    all_teams: Set[int] = set()

    if not partial:

        def get_districts_tba_year(
            etag: OS, cache: bool
        ) -> Tuple[List[Tuple[str, str]], OS]:
            return get_districts_tba(year_num, etag=etag, cache=cache)

        districts, _ = call_tba(get_districts_tba_year, str(year_num) + "/districts")
        # A full cycle raises on a fault instead of answering UNANSWERED.
        assert not isinstance(districts, tba_main.Unanswered)

        for district_key, district_abbrev in districts:
            district_teams, _ = tba_main.recorded(
                lambda: get_district_teams_tba(district_key, cache=cache)
            )
            for team in district_teams:
                team_to_district[team] = DISTRICT_MAPPING.get(
                    district_abbrev, district_abbrev
                )

    def get_events_tba_year(etag: OS, cache: bool) -> Tuple[List[EventDict], OS]:
        # tier_probes only on partial cycles: a full cycle is an explicit
        # rebuild and must revalidate every offseason probe against TBA.
        return get_events_tba(year_num, etag=etag, cache=cache, tier_probes=partial)

    # Manifest-backed even in partial cycles. On the explicit-etag path a 304
    # makes get_tba return a bool, so get_events bails out with an EMPTY list
    # and no event is re-evaluated at all. That matters because the offseason
    # quality filters live inside get_events, and the data they judge (rosters,
    # schedules) sits at other URLs with their own etags: the year's event list
    # only changes on event metadata, so a roster going up never moves it.
    # An event dropped for "<6 teams" while its roster was empty could then
    # never re-enter, no matter how many cycles ran (2026mirr, July 2026).
    # revalidate=True serves the cached list on a 304, so the filters re-run;
    # read_tba tiers the per-event probes so this stays cheap.
    events_read, _ = call_tba(
        get_events_tba_year, str(year_num) + "/events", revalidate=True
    )
    # UNANSWERED (partial only): every stored event stays as it is.
    events = [] if isinstance(events_read, tba_main.Unanswered) else events_read

    for event in events:
        key = event["key"]
        if event.get("unjudged") is True and key not in event_objs_dict:
            # An offseason event TBA did not answer for, met for the first
            # time, stays out until TBA answers (F2.1).
            continue
        curr_obj = event_objs_dict.get(key, None)
        curr_status = EventStatus.UPCOMING if curr_obj is None else curr_obj.status
        event_objs_dict[key] = Event(
            key=key,
            year=year_num,
            name=event["name"],
            time=event["time"],
            country=event["country"],
            state=event["state"],
            district=event["district"],
            start_date=event["start_date"],
            end_date=event["end_date"],
            type=event["type"],
            week=event["week"],
            video=event["video"],
            status=curr_status,
            timezone=event.get("timezone"),
            playoff_type=event.get("playoff_type"),
            first_event_code=event.get("first_event_code"),
            webcasts=event.get("webcasts", []),
            city=event.get("city"),
            # Not from the events list: kept from the previous cycle until
            # re-read (alliances below; ca_half by the location tables).
            ca_half=None if curr_obj is None else curr_obj.ca_half,
            alliances=None if curr_obj is None else curr_obj.alliances,
        )

    full_live_year = not partial and trailing.is_live_year(year_num)

    for event_obj in event_objs_dict.values():
        event_key, event_time = event_obj.key, event_obj.time
        event_active = (
            in_event_window(event_obj.start_date, event_obj.end_date, today)
            or event_obj.status == EventStatus.ONGOING
        )

        revalidate_event = False
        if partial and not event_active:
            # Daily tier (design §2.3): out-of-window current-year events
            # whose manifest state has gone >24h without validation get one
            # conditional-GET pass this cycle. Only events that already hold
            # manifest etag state qualify, so a cold manifest adds zero
            # requests, and each pass refreshes last_validated — the load
            # spreads naturally across the day's cycles.
            revalidate_event = any(
                tba_cache.needs_revalidation(
                    "event/" + event_key + suffix, DAILY_REVALIDATION_HOURS
                )
                for suffix in _EVENT_TIER_SUFFIXES
            )
            if not revalidate_event:
                _clear_settled(event_obj)
                continue

        def trust_path(suffix: str) -> bool:
            # Completed tier (design §2.3): on full current-year runs, trust
            # the pickle for out-of-window events validated within 24h.
            # Active-window paths always revalidate; partial cycles and
            # historical years are unaffected (trust is OR-ed with `cache`).
            return (
                full_live_year
                and not event_active
                and tba_cache.validated_within(
                    "event/" + event_key + suffix, DAILY_REVALIDATION_HOURS
                )
            )

        def get_event_matches_tba_year(
            etag: OS, cache: bool
        ) -> Tuple[List[MatchDict], OS]:
            return get_event_matches_tba(year_num, event_key, event_time, etag, cache)

        matches, matches_changed = call_tba(
            get_event_matches_tba_year,
            event_key + "/matches",
            revalidate=revalidate_event,
            trust=trust_path("/matches"),
        )

        event_teams: Set[int] = set()
        rankings: Dict[int, int] = {}

        def get_event_rankings_tba_year(
            etag: OS, cache: bool
        ) -> Tuple[Dict[int, int], OS]:
            return get_event_rankings_tba(event_key, etag, cache)

        def get_event_alliances_tba_year(
            etag: OS, cache: bool
        ) -> Tuple[AlliancesAnswer, OS]:
            return get_event_alliances_tba(event_key, etag, cache)

        def read_rankings() -> Dict[int, int]:
            raw_rankings, _ = call_tba(
                get_event_rankings_tba_year,
                event_key + "/rankings",
                revalidate=revalidate_event,
                trust=trust_path("/rankings"),
            )
            # A 304 (bool) or no readable answer (UNANSWERED) leaves the
            # stored ranks as they are.
            return raw_rankings if isinstance(raw_rankings, dict) else {}

        def read_alliances() -> None:
            raw_alliances, _ = call_tba(
                get_event_alliances_tba_year,
                event_key + "/alliances",
                revalidate=revalidate_event,
                trust=trust_path("/alliances"),
            )
            # True: a 304 or an unreadable answer; UNANSWERED: no readable
            # answer. Either way keep the stored list.
            if raw_alliances is not True and not isinstance(
                raw_alliances, tba_main.Unanswered
            ):
                event_obj.alliances = raw_alliances

        def add_team_event(team: int):
            all_teams.add(team)
            event_teams.add(team)
            event_week = event_obj.week

            # Store first event
            if team not in team_first_event_dict:
                # first event for team
                team_first_event_dict[team] = (event_key, event_week)
            elif (team_first_event_dict[team][1] or -1) > event_week:
                # event is closer than previous closest event
                team_first_event_dict[team] = (event_key, event_week)

        # Daily-tier events skip this shortcut even when matches are
        # unchanged: their stale rankings/alliances entries still need the
        # conditional GETs below, and the 304-served pickle data makes the
        # normal path recompute the same objects.
        #
        # An active event's rankings and alliances are read BEFORE the
        # shortcut, and a change in either is applied even when the matches
        # did not change. Alliances are posted between the last qualification
        # match and the playoff schedule with no match change, and TBA's
        # rankings often move a cycle after the match that changed them;
        # skipping on matches alone left both a step behind (item 1; choice
        # 16, the ranks at 2026isios).
        def keep_team_events() -> None:
            for te in team_event_objs_dict.values():
                if te.event == event_key:
                    add_team_event(te.team)
                    te.rank = rankings.get(te.team, te.rank)

        side_read = False
        if partial and not revalidate_event:
            rankings = read_rankings()
            read_alliances()
            side_read = True
            if not matches_changed:
                keep_team_events()
                continue

        if isinstance(matches, tba_main.Unanswered):
            # TBA did not answer readably: the event keeps what it has (F2.1).
            keep_team_events()
            continue

        event_status = get_event_status(matches, year_num)
        event_obj.status = event_status

        if event_status == EventStatus.INVALID:
            continue

        elif event_status == EventStatus.UPCOMING:

            def get_event_teams_tba_year(etag: OS, cache: bool) -> Tuple[List[int], OS]:
                return get_event_teams_tba(event_key, etag, cache)

            temp_event_teams, _ = call_tba(
                get_event_teams_tba_year,
                event_key + "/teams",
                revalidate=revalidate_event,
                trust=trust_path("/teams/simple"),
            )

            if isinstance(temp_event_teams, tba_main.Unanswered):
                keep_team_events()  # the stored roster stays (F2.1)
            else:
                for team in temp_event_teams:
                    add_team_event(team)

            # Division-alliance events (Einstein, district championship
            # finals) have no qualification matches: their alliances are
            # posted while the event is still Upcoming. Read them inside the
            # event's date window.
            if event_active and not side_read:
                read_alliances()

        elif event_status in [EventStatus.ONGOING, EventStatus.COMPLETED]:
            for match in matches:
                match_obj = match_dict_to_objs(match, year_num, event_obj.week)
                match_objs_dict[match_obj.key] = match_obj
                for team in match_obj.get_red() + match_obj.get_blue():
                    add_team_event(team)

            if not side_read:
                rankings = read_rankings()
                read_alliances()

        # For Upcoming, Ongoing, and Completed events
        for team in event_teams:
            if team not in teams_dict:
                # B/C/D teams have no TBA team entry, so they always land here.
                # format_team turns the packed id back into "604B" for display;
                # plain numbers are unaffected.
                teams_dict[team] = Team(
                    team=team,
                    name=format_team(team),
                    country=None,
                    state=None,
                    rookie_year=None,
                )

            team_obj = teams_dict[team]

            team_event_key = get_team_event_key(team, event_key)
            curr_te = team_event_objs_dict.get(team_event_key, None)
            if curr_te is None:
                curr_te = TeamEvent(
                    id=None,
                    team=team,
                    year=year_num,
                    event=event_key,
                    time=event_time,
                    team_name=team_obj.name[:100],
                    event_name=event_obj.name[:100],
                    country=event_obj.country,
                    state=event_obj.state,
                    district=event_obj.district,
                    type=event_obj.type,
                    week=event_obj.week,
                    status=event_status,
                    first_event=False,
                    rank=None,
                    num_teams=None,
                    elim_alliance=None,
                    is_captain=None,
                )

            curr_te.rank = rankings.get(team, curr_te.rank)
            curr_te.num_teams = len(event_teams)
            # elim_alliance / is_captain come from event_obj.alliances in
            # src/data/playoffs.py, every cycle.
            team_event_objs_dict[team_event_key] = curr_te

    settle_events(event_objs_dict, team_event_objs_dict)

    if not partial:
        # update is_first_event after iterating through all events
        for pk, team_event in team_event_objs_dict.items():
            team_event_objs_dict[pk].first_event = (
                team_first_event_dict[team_event.team][0] == team_event.event
            )

    for team in all_teams:
        team_obj = teams_dict[team]

        team_year_key = get_team_year_key(team, year_num)
        curr_ty = team_year_objs_dict.get(team_year_key, None)
        if curr_ty is None:
            curr_ty = TeamYear(
                id=None,
                year=year_num,
                team=team,
                name=team_obj.name,
                country=team_obj.country,
                state=team_obj.state,
                district=None,
                rookie_year=team_obj.rookie_year,
                next_event_key=None,
                next_event_name=None,
                next_event_week=None,
                next_event_start_date=None,
            )

        curr_ty.district = team_to_district.get(team, curr_ty.district)
        team_year_objs_dict[team_year_key] = curr_ty

    orig_teams = set([team.team for team in teams])
    new_teams = [team for team in teams_dict.values() if team.team not in orig_teams]

    return new_teams, (
        year_obj,
        team_year_objs_dict,
        event_objs_dict,
        team_event_objs_dict,
        match_objs_dict,
        new_etags_dict,
    )
