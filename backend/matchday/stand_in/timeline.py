"""What the stand-in answers at a moment (the match-day rehearsal's design, "What it serves at
a moment" and "The disturbances"). One pure function decides it, so the HTTP service, the
contained rehearsal and the conductor's score watches read the same decisions.

The rules, for an event of the recording, at the rehearsal time `t` less the edge age:

- A match's **appearance** is its `post_result_time`, moved by the clump hour. A match that
  is a correction first appears with the red score one point high and is served as recorded
  `after_s` later (the correction's appearance).
- Before the event's start (its `start_date`, 00:00 in its time zone, UTC for none), its
  matches are `[]` and its rankings and alliances `null`: an event after the day.
- From its start, every qualification match is listed, unscored in TBA's shape until its
  appearance; a playoff match is absent until its listing time, then unscored until its
  appearance. Once every match is listed and shown as recorded, the recorded bytes are
  served: an event that ended before the day, and every event after the day.
- Rankings: `null` before the first qualification appearance, then rebuilt from the
  qualification matches that have appeared (`ranks.py`), then from the last qualification
  appearance on, as recorded.
- Alliances: `null` until the alliance time, then as recorded.
- Every other path (`events/…`, `districts/…`, `district/…/teams`, `teams/…`,
  `event/…/teams/simple`) and any path whose recorded answer is not a 200 of the expected
  shape: as recorded, all day.
- In a watcher run, the posting scenario (`Postings`, the watcher's design details, "The
  stand-in's posting scenario"): a posted event's `teams/simple` is `[]` until its team list
  is posted, then as recorded; its `matches` is `[]` until its schedule is posted, then its
  qualification matches unscored until its start.
- A path of a past season's recording (`past_answer`): as recorded, at every time.

The stand-in's own rules, where the recording says nothing, are listed as believed in
`app.py`'s docstring.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from matchday.recording import Recording, sha256
from matchday.stand_in import disturb, ranks


@dataclass(frozen=True)
class Clump:
    """The clump hour: a score whose appearance falls in `[start, end)` (rehearsal times)
    appears at the next multiple of `release_every_s` from `start`. JSON `from`, `to`,
    `release_every_s`."""

    start: datetime
    end: datetime
    release_every_s: int


@dataclass(frozen=True)
class Slow:
    """The slow hour: in `[start, end)` each answer waits an extra time drawn from a
    log-normal of median `extra_ms_p50` and 95th percentile `extra_ms_p95`; a share
    `no_answer_share` of answers is never sent. JSON `from`, `to`, `extra_ms_p50`,
    `extra_ms_p95`, `no_answer_share`."""

    start: datetime
    end: datetime
    extra_ms_p50: int
    extra_ms_p95: int
    no_answer_share: float


@dataclass(frozen=True)
class Corrections:
    """A share of scores first appears with the red score one point higher, and as recorded
    `after_s` later. JSON `share`, `after_s`."""

    share: float
    after_s: int


@dataclass(frozen=True)
class Posting:
    """One event's postings (the watcher's design details, "The stand-in's posting
    scenario"): `event/{event}/teams/simple` answers `[]` before `teams_at` and the recorded
    list from then; `event/{event}/matches` answers `[]` before `schedule_at` and the recorded
    qualification schedule, unscored, from then until the event's start. JSON `event`,
    `teams_at`, `schedule_at`."""

    event: str
    teams_at: datetime
    schedule_at: datetime


@dataclass(frozen=True)
class Postings:
    """The posting scenario of a watcher run: the stretch `[stopped_from, stopped_to)`
    (rehearsal times) in which the conductor stops the watcher, and each posted event. JSON
    `{"stopped": {"from", "to"}, "events": [Posting, ...]}`."""

    stopped_from: datetime
    stopped_to: datetime
    events: Tuple[Posting, ...]

    def of(self, event: str) -> Optional[Posting]:
        return next((p for p in self.events if p.event == event), None)

    def stopped(self, at: datetime) -> bool:
        return self.stopped_from <= at < self.stopped_to


@dataclass(frozen=True)
class Disturbances:
    """The setting `STAND_IN_DISTURBANCES` (JSON `{"seed", "clump", "slow", "corrections"}`,
    and `"postings"` for a run of the watcher); every draw comes from `seed`, so a run
    repeats exactly. With no postings (the tick's runs) every team list and schedule is
    served as recorded."""

    seed: int
    clump: Clump
    slow: Slow
    corrections: Corrections
    postings: Optional[Postings] = None


def _bad(message: str) -> Exception:
    from src.settings import BadSetting

    return BadSetting(f"STAND_IN_DISTURBANCES: {message}")


def _time(value: object, where: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise _bad(f"{where} is not a UTC time ending in Z: {value!r}")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise _bad(f"{where} is not a time: {value!r}") from None


def _number(value: object, where: str, kind: type, low: float, high: float) -> Any:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind is int:
        ok = ok and isinstance(value, int)
    if not ok or not low <= value <= high:  # type: ignore[operator]
        raise _bad(f"{where} is not a number from {low} to {high}: {value!r}")
    return value


def _keys(data: object, where: str, keys: set) -> Dict[str, Any]:
    if not isinstance(data, dict) or set(data) != keys:
        raise _bad(f"{where} needs exactly the keys {', '.join(sorted(keys))}")
    return data


def parse_disturbances(text: str) -> Disturbances:
    """The disturbances in `text`; raises `src.settings.BadSetting` naming what is wrong."""
    try:
        data = json.loads(text)
    except ValueError:
        raise _bad("not JSON") from None
    base = {"seed", "clump", "slow", "corrections"}
    d = _keys(data, "the value", base | {"postings"} if isinstance(data, dict) and "postings" in data else base)
    c = _keys(d["clump"], "clump", {"from", "to", "release_every_s"})
    s = _keys(d["slow"], "slow", {"from", "to", "extra_ms_p50", "extra_ms_p95", "no_answer_share"})
    k = _keys(d["corrections"], "corrections", {"share", "after_s"})
    clump = Clump(_time(c["from"], "clump.from"), _time(c["to"], "clump.to"),
                  _number(c["release_every_s"], "clump.release_every_s", int, 1, 86_400))
    slow = Slow(_time(s["from"], "slow.from"), _time(s["to"], "slow.to"),
                _number(s["extra_ms_p50"], "slow.extra_ms_p50", int, 1, 600_000),
                _number(s["extra_ms_p95"], "slow.extra_ms_p95", int, 1, 600_000),
                float(_number(s["no_answer_share"], "slow.no_answer_share", float, 0, 1)))
    if clump.end <= clump.start or slow.end <= slow.start:
        raise _bad("an hour that does not end after it starts")
    if slow.extra_ms_p95 < slow.extra_ms_p50:
        raise _bad("slow.extra_ms_p95 is below slow.extra_ms_p50")
    corrections = Corrections(float(_number(k["share"], "corrections.share", float, 0, 1)),
                              _number(k["after_s"], "corrections.after_s", int, 0, 86_400))
    postings = _parse_postings(d["postings"]) if "postings" in d else None
    return Disturbances(_number(d["seed"], "seed", int, 0, 2**63), clump, slow, corrections, postings)


def _parse_postings(data: object) -> Postings:
    p = _keys(data, "postings", {"stopped", "events"})
    s = _keys(p["stopped"], "postings.stopped", {"from", "to"})
    start, end = _time(s["from"], "postings.stopped.from"), _time(s["to"], "postings.stopped.to")
    if end <= start:
        raise _bad("postings.stopped does not end after it starts")
    if not isinstance(p["events"], list):
        raise _bad("postings.events is not a list")
    events = []
    for i, e in enumerate(p["events"]):
        k = _keys(e, f"postings.events[{i}]", {"event", "teams_at", "schedule_at"})
        if not isinstance(k["event"], str) or not k["event"]:
            raise _bad(f"postings.events[{i}].event is not an event key")
        teams_at = _time(k["teams_at"], f"postings.events[{i}].teams_at")
        schedule_at = _time(k["schedule_at"], f"postings.events[{i}].schedule_at")
        if schedule_at < teams_at:
            raise _bad(f"postings.events[{i}] posts its schedule before its team list")
        events.append(Posting(k["event"], teams_at, schedule_at))
    if len({e.event for e in events}) != len(events):
        raise _bad("postings.events names an event twice")
    return Postings(start, end, tuple(events))


def _z(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dump_disturbances(dist: Disturbances) -> str:
    """The setting's JSON for `dist` (`parse_disturbances` reads it back)."""
    data: Dict[str, Any] = {
        "seed": dist.seed,
        "clump": {"from": _z(dist.clump.start), "to": _z(dist.clump.end),
                  "release_every_s": dist.clump.release_every_s},
        "slow": {"from": _z(dist.slow.start), "to": _z(dist.slow.end), "extra_ms_p50": dist.slow.extra_ms_p50,
                 "extra_ms_p95": dist.slow.extra_ms_p95, "no_answer_share": dist.slow.no_answer_share},
        "corrections": {"share": dist.corrections.share, "after_s": dist.corrections.after_s},
    }
    if dist.postings is not None:
        p = dist.postings
        data["postings"] = {
            "stopped": {"from": _z(p.stopped_from), "to": _z(p.stopped_to)},
            "events": [{"event": e.event, "teams_at": _z(e.teams_at), "schedule_at": _z(e.schedule_at)}
                       for e in p.events],
        }
    return json.dumps(data)


@dataclass(frozen=True)
class Answer:
    """The stand-in's answer to one read: HTTP `status` and `body`, its weak `etag`
    (`W/"<40 hex>"`), the time to wait before answering (`wait_ms`, the drawn answer time and
    any slow-hour wait), and `no_answer`, true when the answer is never sent."""

    status: int
    body: bytes
    etag: str
    wait_ms: int
    no_answer: bool


@dataclass(frozen=True)
class Appearance:
    """A score's appearance: the earliest moment (`at`, rehearsal time) any reader asking
    afresh could see it, after the disturbances. `correction` true for a correction's
    appearance (the recorded score after a wrong one); `red_score` and `blue_score` the
    score shown from `at`."""

    match: str
    event: str
    at: datetime
    correction: bool
    red_score: int
    blue_score: int


def etag_of(body: bytes) -> str:
    return f'W/"{sha256(body)[:40]}"'


def _dumps(data: Any) -> bytes:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _ts(seconds: Optional[int]) -> Optional[datetime]:
    return None if seconds is None else datetime.fromtimestamp(seconds, timezone.utc)


def _zone(event: Dict[str, Any]) -> Any:
    return ZoneInfo(event["timezone"]) if event.get("timezone") else timezone.utc


def _scored(match: Dict[str, Any]) -> bool:
    a = match["alliances"]
    return not (a["red"]["score"] == -1 and a["blue"]["score"] == -1)


def _qual(match: Dict[str, Any]) -> bool:
    return match["comp_level"] == "qm"


_LEVELS = {"ef": 1, "qf": 2, "sf": 3, "f": 4}


@dataclass
class _Timeline:
    """One event's moments under one set of disturbances."""

    start: datetime
    matches: List[Dict[str, Any]]
    appearance: Dict[str, datetime]  # first appearance of every scored match with a posted time
    correct_from: Dict[str, datetime]  # a correction's appearance
    listing: Dict[str, datetime]  # every playoff match
    first_qual: Optional[datetime]
    last_qual: Optional[datetime]
    alliance_time: datetime
    done: datetime  # from here on every match is listed and shown as recorded
    unposted: Optional[str]  # the first scored match with no post_result_time

    def asked(self, at: datetime) -> bool:
        """Whether the event has started at `at`; raises `Unposted` when it has and holds a
        match the stand-in cannot place."""
        if at < self.start:
            return False
        if self.unposted is not None:
            raise Unposted(f"{self.unposted} is scored but carries no post_result_time")
        return True


class Unposted(ValueError):
    """An event asked from its start holds a scored match with no `post_result_time`: the
    stand-in has no moment to show its score at, and stops naming it rather than guess.
    In the recording of Mon 2026-12-21 only offseason events after March hold such matches
    (17 events, 500 matches), so no rehearsal of a March day asks one from its start."""


def _appearance_base(match: Dict[str, Any]) -> Optional[datetime]:
    """When a match's score was posted at TBA; None for a match TBA never scored or one
    scored with no `post_result_time` (see `Unposted`)."""
    posted = match.get("post_result_time")
    if not _scored(match) or posted is None:
        return None
    return _ts(posted)


def _unposted(match: Dict[str, Any]) -> bool:
    return _scored(match) and match.get("post_result_time") is None


def _timeline(rec: Recording, key: str, dist: Disturbances) -> Optional[_Timeline]:
    """The event's timeline, or None when its matches are not recorded as a 200 list (then
    every path of it is served as recorded)."""
    memo_key = ("timeline", key, dist)
    if memo_key in rec.memo:
        return rec.memo[memo_key]
    result = None
    events = _events(rec)
    answer = rec.answer(f"event/{key}/matches")
    if key in events and answer is not None and answer[0] == 200:
        matches = json.loads(answer[1])
        if isinstance(matches, list):
            result = _build(events[key], matches, dist)
    rec.memo[memo_key] = result
    return result


def _build(event: Dict[str, Any], matches: List[Dict[str, Any]], dist: Disturbances) -> _Timeline:
    zone = _zone(event)
    start = datetime.combine(date.fromisoformat(event["start_date"]), datetime.min.time(), zone)
    start = start.astimezone(timezone.utc)
    c = dist.clump
    appearance: Dict[str, datetime] = {}
    correct_from: Dict[str, datetime] = {}
    for m in matches:
        base = _appearance_base(m)
        if base is None:
            continue
        at = disturb.clumped(base, c.start, c.end, c.release_every_s)
        appearance[m["key"]] = at
        if disturb.corrected(dist.seed, m["key"], dist.corrections.share):
            correct_from[m["key"]] = at + timedelta(seconds=dist.corrections.after_s)

    def shown(key: str) -> datetime:
        return correct_from.get(key, appearance[key])

    quals = [m for m in matches if _qual(m) and m["key"] in appearance]
    first_qual = min((appearance[m["key"]] for m in quals), default=None)
    last_qual = max((shown(m["key"]) for m in quals), default=None)
    playoffs = sorted((m for m in matches if not _qual(m)),
                      key=lambda m: (m.get("actual_time") is None, m.get("actual_time") or m.get("time") or 0,
                                     _LEVELS.get(m["comp_level"], 9), m["set_number"], m["match_number"]))
    first_played = next((_ts(m["actual_time"]) for m in playoffs if m.get("actual_time") is not None), None)
    # The alliance time: halfway between the last qualification appearance and the first
    # playoff match played; with only one of the two, that one; with neither, the event's start.
    if last_qual is not None and first_played is not None:
        alliance_time = last_qual + (first_played - last_qual) / 2
    else:
        alliance_time = last_qual or first_played or start
    listing: Dict[str, datetime] = {}
    if playoffs:
        lowest = min(_LEVELS.get(m["comp_level"], 9) for m in playoffs)
        double = event.get("playoff_type") == 10

        def first_round(m: Dict[str, Any]) -> bool:
            if double:
                return m["comp_level"] == "sf" and m["set_number"] <= 4
            return _LEVELS.get(m["comp_level"], 9) == lowest

        before: Optional[Dict[str, Any]] = None
        for m in playoffs:
            if first_round(m) or before is None:
                listing[m["key"]] = alliance_time
            else:
                listing[m["key"]] = appearance.get(before["key"], listing[before["key"]])
            before = m
    moments = [start, alliance_time] + list(appearance.values()) + list(correct_from.values()) + \
        list(listing.values())
    unposted = next((m["key"] for m in matches if _unposted(m)), None)
    return _Timeline(start, matches, appearance, correct_from, listing, first_qual, last_qual,
                     alliance_time, max(moments), unposted)


def _events(rec: Recording) -> Dict[str, Dict[str, Any]]:
    if "events" not in rec.memo:
        rec.memo["events"] = {e["key"]: e for e in rec.json(f"events/{rec.manifest.season}")}
    return rec.memo["events"]


def _unscored(m: Dict[str, Any], at: datetime) -> Dict[str, Any]:
    """TBA's shape of a match not yet posted at `at`: no score, no breakdown, no
    `post_result_time`; `actual_time` once the match has been played (TBA shows it for a
    played, unposted match: seen, 2026isios Tue 2026-12-08)."""
    out = json.loads(json.dumps(m))
    for side in ("red", "blue"):
        out["alliances"][side]["score"] = -1
    out["score_breakdown"] = None
    out["winning_alliance"] = ""
    out["predicted_time"] = m.get("actual_time")
    played = _ts(m.get("actual_time"))
    out["actual_time"] = m.get("actual_time") if played is not None and at >= played else None
    out["post_result_time"] = None
    return out


def _wrong(m: Dict[str, Any]) -> Dict[str, Any]:
    out = json.loads(json.dumps(m))
    out["alliances"]["red"]["score"] += 1
    return out


def _matches_at(tl: _Timeline, recorded: bytes, at: datetime) -> bytes:
    if not tl.asked(at):
        return b"[]"
    if at >= tl.done:
        return recorded
    out = []
    for m in tl.matches:
        k = m["key"]
        if not _qual(m) and at < tl.listing[k]:
            continue
        appeared = tl.appearance.get(k)
        if appeared is None:
            out.append(m)  # never scored at TBA: as recorded
        elif at < appeared:
            out.append(_unscored(m, at))
        elif k in tl.correct_from and at < tl.correct_from[k]:
            out.append(_wrong(m))
        else:
            out.append(m)
    return _dumps(out)


def _rankings_at(tl: _Timeline, recorded: bytes, at: datetime) -> bytes:
    if not tl.asked(at):
        return b"null"
    final = json.loads(recorded)
    if not isinstance(final, dict) or tl.first_qual is None or tl.last_qual is None:
        return recorded
    if at < tl.first_qual:
        return b"null"
    if at >= tl.last_qual:
        return recorded
    appeared = [m for m in tl.matches if _qual(m) and m["key"] in tl.appearance and at >= tl.appearance[m["key"]]]
    return _dumps(ranks.rebuild(appeared, final))


def _posting(dist: Disturbances, event: str) -> Optional[Posting]:
    return None if dist.postings is None else dist.postings.of(event)


def _schedule_at(tl: _Timeline, at: datetime) -> bytes:
    """A posted event's qualification schedule before its start: every qualification match
    in TBA's unscored shape (believed: TBA posts it whole at once)."""
    return _dumps([_unscored(m, at) for m in tl.matches if _qual(m)])


def _body_at(rec: Recording, path: str, status: int, recorded: bytes, at: datetime, dist: Disturbances) -> bytes:
    parts = path.split("/")
    if status != 200 or parts[0] != "event":
        return recorded
    if len(parts) == 4 and parts[2:] == ["teams", "simple"]:
        posted = _posting(dist, parts[1])
        return b"[]" if posted is not None and at < posted.teams_at else recorded
    if len(parts) != 3:
        return recorded
    tl = _timeline(rec, parts[1], dist)
    if tl is None:
        return recorded
    if parts[2] == "matches":
        posted = _posting(dist, parts[1])
        if posted is not None and not tl.asked(at):
            return b"[]" if at < posted.schedule_at else _schedule_at(tl, at)
        return _matches_at(tl, recorded, at)
    if parts[2] == "rankings":
        return _rankings_at(tl, recorded, at)
    if parts[2] == "alliances":
        return recorded if tl.asked(at) and at >= tl.alliance_time else b"null"
    return recorded


def answer(rec: Recording, path: str, at: datetime, dist: Disturbances) -> Optional[Answer]:
    """The answer to `GET /api/v3/{path}` at the rehearsal time `at`; None when the
    recording does not hold `path` (the HTTP service answers 422 and lists it)."""
    recorded = rec.answer(path)
    if recorded is None:
        return None
    status, raw = recorded
    seen = at - timedelta(seconds=disturb.edge_age_s(dist.seed, path, at))
    body = _body_at(rec, path, status, raw, seen, dist)
    return _sent(status, body, path, at, dist, rec.manifest.answer_ms)


def past_answer(rec: Recording, path: str, at: datetime, dist: Disturbances,
                measured: Sequence[int]) -> Optional[Answer]:
    """The answer to `GET /api/v3/{path}` from a past season's recording: a past season is
    settled, so its recorded answer at every rehearsal time, none of the rules above applied
    (they place a score at its `post_result_time`, which many matches of a past season lack:
    `Unposted`). Only the transport is as for every path: the wait drawn from `measured`, the
    main recording's answer times (a past recording made from the TBA cache holds none), and
    the slow hour. None when the recording does not hold `path`."""
    recorded = rec.answer(path)
    if recorded is None:
        return None
    status, body = recorded
    return _sent(status, body, path, at, dist, measured)


def _sent(status: int, body: bytes, path: str, at: datetime, dist: Disturbances, measured: Sequence[int]) -> Answer:
    wait = disturb.answer_ms(dist.seed, measured, path, at)
    no_answer = False
    s = dist.slow
    if s.start <= at < s.end:
        wait += disturb.slow_extra_ms(dist.seed, s.extra_ms_p50, s.extra_ms_p95, path, at)
        no_answer = disturb.unanswered(dist.seed, s.no_answer_share, path, at)
    return Answer(status, body, etag_of(body), wait, no_answer)


def _of_the_day(event: Dict[str, Any], match: Dict[str, Any], day: date) -> bool:
    t = match.get("time")
    return t is not None and datetime.fromtimestamp(t, _zone(event)).date() == day


def appearances(rec: Recording, day: date, dist: Disturbances) -> List[Appearance]:
    """Every appearance of the day's matches (a match is of the day when its scheduled time
    falls on `day` in its event's time zone, UTC for an event with none), corrections
    included, in order of `at`."""
    out: List[Appearance] = []
    events = _events(rec)
    for key in sorted(events):
        tl = _timeline(rec, key, dist)
        if tl is None:
            continue
        for m in tl.matches:
            k = m["key"]
            if k not in tl.appearance or not _of_the_day(events[key], m, day):
                continue
            red, blue = m["alliances"]["red"]["score"], m["alliances"]["blue"]["score"]
            if k in tl.correct_from:
                out.append(Appearance(k, key, tl.appearance[k], False, red + 1, blue))
                out.append(Appearance(k, key, tl.correct_from[k], True, red, blue))
            else:
                out.append(Appearance(k, key, tl.appearance[k], False, red, blue))
    out.sort(key=lambda a: (a.at, a.match, a.correction))
    return out


@dataclass(frozen=True)
class PostingAppearance:
    """A posting's appearance: `kind` `teams` (the team list filled) or `schedule` (the
    qualification schedule posted) of `event`, at the rehearsal time `at`; `stopped` true
    when it falls in the stretch in which the watcher is stopped."""

    kind: str
    event: str
    at: datetime
    stopped: bool


def posting_appearances(dist: Disturbances) -> List[PostingAppearance]:
    """Every posting of the scenario, in order of `at`; none without postings."""
    if dist.postings is None:
        return []
    p = dist.postings
    out = [PostingAppearance(kind, e.event, at, p.stopped(at))
           for e in p.events for kind, at in (("teams", e.teams_at), ("schedule", e.schedule_at))]
    out.sort(key=lambda a: (a.at, a.event, a.kind))
    return out


def next_week_events(rec: Recording, day: date) -> List[str]:
    """The events that start in the seven days after `day` whose team list and
    qualification schedule the recording holds (the events the posting scenario posts)."""
    out = []
    for key, event in sorted(_events(rec).items()):
        if not day < date.fromisoformat(event["start_date"]) <= day + timedelta(days=7):
            continue
        teams, matches = rec.answer(f"event/{key}/teams/simple"), rec.answer(f"event/{key}/matches")
        if teams is None or matches is None or teams[0] != 200 or matches[0] != 200:
            continue
        listed, scheduled = json.loads(teams[1]), json.loads(matches[1])
        if isinstance(listed, list) and listed and isinstance(scheduled, list) and any(_qual(m) for m in scheduled):
            out.append(key)
    return out


def day_matches(rec: Recording, day: date) -> List[Tuple[str, datetime]]:
    """The day's matches that TBA scored, each with its `post_result_time`."""
    out = []
    for key, event in sorted(_events(rec).items()):
        answer = rec.answer(f"event/{key}/matches")
        if answer is None or answer[0] != 200:
            continue
        matches = json.loads(answer[1])
        if not isinstance(matches, list):
            continue
        for m in matches:
            if not _of_the_day(event, m, day):
                continue
            if _unposted(m):
                raise Unposted(f"{m['key']} is scored but carries no post_result_time")
            base = _appearance_base(m)
            if base is not None:
                out.append((m["key"], base))
    return out


def day_window(rec: Recording, day: date) -> Tuple[datetime, datetime]:
    """The day's window in UTC: from 30 minutes before its first appearance to 15 minutes
    after its last."""
    times = [t for _, t in day_matches(rec, day)]
    if not times:
        raise ValueError(f"the recording holds no scored match of {day.isoformat()}")
    return min(times) - timedelta(minutes=30), max(times) + timedelta(minutes=15)
