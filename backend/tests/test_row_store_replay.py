"""The replay of a match day (interfaces, section 6.6; the plan's decision 11).

The season is made by the mirror's own ingest from the recorded 2026 events of
`tests/data/tba` (`tests/fake_tba.py`) and rated as a cycle rates it, standing in for
the pipeline tables the job reads (`replay.load_season`). The day replayed is
Sat 2026-04-18, the Michigan and New England championships' finals: ten scored
matches in ten minutes, after a week 1 regional and a district championship the
season already holds. The row store is its fake behind the real client, the page
exceptions' columns are W2's real ones and the rows P1's real ones."""

import copy
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
import requests

import src.data.tba as data_tba
import src.google.storage as storage
import src.tba.read_tba as read_tba
from src.data import trailing, wins
from src.data.avg import process_year as process_year_avg
from src.data.epa.main import process_year as process_year_epa
from src.data.utils import create_objs
from src.row_store import client as rc
from src.row_store import replay
from src.row_store import send as sd
from src.types.enums import MatchStatus
from tests.fake_gcs import FakeBucket
from tests.fake_row_store import FakeRowStore
from tests.fake_tba import DATA, FakeTBA, load

# The pipeline's real row store step, not conftest's recorder.
pytestmark = pytest.mark.row_store_step

TOKEN = "s3cret-row-store-token"
URL = "http://row-store.test"
SEASON = 2026
DAY = "2026-04-18"
EVENTS = ["2026txmca", "2026cancmp", "2026micmp", "2026necmp"]
ON_THE_DAY = {"2026micmp", "2026necmp"}
# After every event above ended, as the tables hold the season.
INGESTED = datetime(2026, 12, 15, 12, 0)


def _serve(fake):
    """The four events; 2026txmca stands in for a week 1 event (TBA's week 0), as the
    season's averages come from week 1 and no week 1 event was recorded."""
    listed = [e for e in load("events/2026") if e["key"] in EVENTS]
    fake.answer("events/2026", [dict(e, week=0) if e["key"] == "2026txmca" else e for e in listed])
    for key in EVENTS:
        if not (DATA / f"event/{key}/matches.json").exists():
            fake.answer(f"event/{key}/matches", load(f"event/{key}/matches/simple"))
        matches = fake.body(f"event/{key}/matches")
        teams = sorted({t for m in matches for side in ("red", "blue") for t in m["alliances"][side]["team_keys"]})
        fake.answer(f"event/{key}/teams/simple", [{"key": t} for t in teams])


@pytest.fixture(scope="module")
def season(tmp_path_factory):
    """The season as the tables hold it after its last event: ingested, then rated."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return INGESTED

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(trailing, "trailing_window_open", lambda now=None: True)
        mp.setattr(read_tba, "datetime", Frozen)
        mp.setattr(data_tba, "datetime", Frozen)
        fake = FakeTBA.install(mp, tmp_path_factory.mktemp("tba"))
        _serve(fake)
        _, objs = data_tba.process_year(SEASON, [], create_objs(SEASON), partial=False, cache=False)
        objs = (process_year_avg(objs[0], list(objs[4].values())), *objs[1:])
        objs = wins.process_year(objs)
        objs = process_year_epa(objs, {})
    return objs


@pytest.fixture(scope="module")
def day_start(season):
    """The rows' hashes of the season as at the day's start, made once for the file:
    every match on the day or after it unplayed, the season rated again."""
    masked = {k for k, m in season[4].items() if m.event in ON_THE_DAY}
    return _hashes(replay.tables_at(SEASON, replay.season_at(copy.deepcopy(season), masked, {})))


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(rc, "_monotonic", c.monotonic)
    monkeypatch.setattr(rc, "_sleep", c.sleep)
    return c


@pytest.fixture
def store(monkeypatch, clock):
    """The fake row store behind the real client; every call costs 0.25 s of the clock."""
    monkeypatch.setenv("ROW_STORE_URL", URL)
    monkeypatch.setenv("ROW_STORE_TOKEN", TOKEN)
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0")
    monkeypatch.delenv("ROW_STORE_BATCH_ROWS", raising=False)
    fake = FakeRowStore(TOKEN)
    inner = fake.adapter()
    sent = []

    class Counting(type(inner)):
        def send(self, request, **kwargs):  # type: ignore[override]
            clock.t += 0.25
            sent.append((request.method, request.path_url, request.body))
            return inner.send(request, **kwargs)

    def session():
        s = requests.Session()
        s.mount(URL, Counting())
        return s

    monkeypatch.setattr(rc, "new_session", session)
    fake.sent = sent
    return fake


@pytest.fixture
def job(monkeypatch, season):
    """The job's two reads of Google's storage stood in for: the season's tables and
    the EPA seed (an empty seed, as the season was rated with)."""
    monkeypatch.setattr(replay, "load_season", lambda year: copy.deepcopy(season))
    monkeypatch.setattr(replay, "epa_seed", lambda year: {})
    monkeypatch.setattr(trailing, "trailing_window_open", lambda now=None: True)


def _client():
    return rc.RowStoreClient(URL, TOKEN, replay.STORE)


def _held(fake, table):
    return {k: r["h"] for k, r in fake.stores["replay"].rows.get(table, {}).items()}


def _hashes(tables):
    return {t: {k: r.h for k, r in rows.items()} for t, rows in tables.items()}


def _diff(before, after):
    """Per table, the rows a publish from ``before`` to ``after`` must send."""
    out = {}
    for t in after:
        b, a = before.get(t, {}), after[t]
        out[t] = {
            "upserts": sum(1 for k, h in a.items() if b.get(k) != h),
            "deletes": sum(1 for k in b if k not in a),
        }
    return out


def _local_day(match, events):
    zone = events[match.event].timezone
    when = datetime.fromtimestamp(match.time, timezone.utc)
    return when.astimezone(ZoneInfo(zone)).date().isoformat()


# --- the day's plan ---------------------------------------------------------------


def test_list_days_prints_each_match_day_of_the_season_with_its_scored_matches(job, store, capsys):
    assert replay.main(["--season", str(SEASON), "--list-days"]) == 0
    base = replay.load_season(SEASON)
    counts, weeks = Counter(), defaultdict(set)
    for m in base[4].values():
        if m.status == MatchStatus.COMPLETED:
            day = _local_day(m, base[2])
            counts[day] += 1
            weeks[day].add(m.week)
    expected = [f"{d} {counts[d]} week={min(weeks[d])}" for d in sorted(counts)]
    lines = [ln for ln in capsys.readouterr().out.splitlines() if not ln.startswith("RUN ")]
    assert lines == expected
    assert f"{DAY} 10 week={min(weeks[DAY])}" in lines
    assert store.sent == []


def test_each_later_publish_holds_the_matches_of_one_minute_of_the_day(season):
    plan = replay.day_plan(season, DAY)
    on_the_day = {k for k, m in season[4].items() if m.event in ON_THE_DAY}
    assert plan.masked == on_the_day
    assert sorted(k for minute in plan.minutes for k in minute) == sorted(on_the_day)
    starts = [season[4][minute[0]].time // 60 for minute in plan.minutes]
    assert starts == sorted(set(starts)) and len(starts) == 10
    for minute in plan.minutes:
        assert len({season[4][k].time // 60 for k in minute}) == 1

    # Two matches in one minute are one publish.
    moved = copy.deepcopy(season)
    moved[4]["2026necmp_f1m1"].time = moved[4]["2026micmp_sf4m1"].time + 30
    plan = replay.day_plan(moved, DAY)
    assert len(plan.minutes) == 9
    assert ["2026micmp_sf4m1", "2026necmp_f1m1"] in plan.minutes


def test_a_day_with_no_scored_match_is_refused_naming_it(season):
    with pytest.raises(ValueError, match="2026-04-19"):
        replay.day_plan(season, "2026-04-19")


def test_a_day_whose_start_holds_no_scored_week_1_match_is_refused_naming_why(season):
    """The season's score spread is made from week 1's scored matches
    (``avg.process_year``) and every starting rating divides by it: on the first day of
    week 1 the day's start holds none, so the season cannot be rated as at that start.
    A cycle never meets it: a season before its first week 1 match runs on its
    placeholder means, which the code keeps only for the season to come."""
    first = replay.match_days(season)[0]
    assert first[2] == 1
    with pytest.raises(ValueError, match=f"{first[0]}.*no scored week 1 match"):
        replay.day_plan(season, first[0])
    # The next day of week 1 starts with the first day's matches scored.
    assert replay.day_plan(season, replay.match_days(season)[1][0]).minutes


# --- the publishes ----------------------------------------------------------------


def test_publish_0_brings_the_replay_row_store_to_the_season_as_at_the_day_s_start_from_its_own_keys(
    job, store, season, day_start
):
    # The replay row store as an earlier replay left it: the season at its end, one
    # row missing and one row the season does not hold.
    end = replay.tables_at(SEASON, copy.deepcopy(season))
    end["matches"].pop("2026txmca_qm1")
    extra = copy.copy(end["matches"]["2026txmca_qm2"])
    end["matches"]["2026txmca_qm999"] = type(extra)(
        k="2026txmca_qm999", ord=extra.ord + "9", cols=extra.cols, h=extra.h, body=extra.body
    )
    sd.send_season(SEASON, end, previous=lambda t, y: {}, client=_client(), source="test", budget_s=None)
    held = {t: _held(store, t) for t in end}

    r = replay.Replay(SEASON, DAY, _client(), replay.load_season(SEASON), {})
    line = r.publish_zero()

    start = day_start
    assert r.plan.masked == set(replay.day_plan(season, DAY).masked)
    assert {t: _held(store, t) for t in start} == start
    expected = _diff(held, start)
    assert {t: {"upserts": s["upserts"], "deletes": s["deletes"]} for t, s in r.results[0].tables.items()} == expected
    assert expected["matches"]["deletes"] == 1
    assert line.startswith(f"replay {DAY} publish=0 matches=0 ")
    assert {t: h.rows for t, h in r.record.items()} == start
    # Every match of the day and after is unplayed at the day's start.
    rows = store.stores["replay"].rows["matches"]
    for k in r.plan.masked:
        assert rows[k]["cols"]["status"] == MatchStatus.UPCOMING.value
        assert rows[k]["cols"]["red_score"] is None
    assert rows["2026cancmp_f1m1"]["cols"]["status"] == MatchStatus.COMPLETED.value


def test_one_match_after_another_changes_the_rows_the_next_publish_sends_counted_per_table(
    job, store, season, day_start
):
    """The suite's measured write figures: each publish sends exactly the rows whose
    hash changed between the two runs' tables, table by table."""
    r = replay.Replay(SEASON, DAY, _client(), replay.load_season(SEASON), {})
    r.publish_zero()
    masked = set(r.plan.masked)
    before = day_start
    for i in (1, 2):
        minute = r.plan.minutes[i - 1]
        line = r.publish(i)
        masked -= set(minute)
        after = _hashes(replay.tables_at(SEASON, replay.season_at(replay.load_season(SEASON), masked, {})))
        expected = _diff(before, after)
        got = {t: {"upserts": s["upserts"], "deletes": s["deletes"]} for t, s in r.results[i].tables.items()}
        assert got == expected
        total = sum(e["upserts"] for e in expected.values())
        assert line.startswith(f"replay {DAY} publish={i} matches={len(minute)} upserts={total} deletes=0 ")
        # The match played and its teams' event rows are among the rows sent.
        acked = r.results[i].acknowledged
        assert set(minute) <= set(acked["matches"])
        for k in minute:
            m = season[4][k]
            for team in (m.red_1, m.red_2, m.red_3, m.blue_1, m.blue_2, m.blue_3):
                if team is not None:
                    assert f"{team}_{m.event}" in acked["team_events"]
        assert {t: _held(store, t) for t in after} == after
        before = after


# --- the rows a minute changes ----------------------------------------------------
#
# A publish's rows are those whose hash moved between the season rated before and after
# the minute, rated as a cycle rates it (the test above holds the sends to that). What
# moves is the rating's own, so a replay's row count per publish reads against the
# design's figures: after week 1 a scored match changes about 1,140 rows of the 2026
# season; in week 1 every row the season holds, as week 1's matches make the season's
# score average, from which every team's starting rating is made.

# 2026cancmp's first qualification day, a day of week 6.
LATER_WEEK_DAY = "2026-04-10"


def test_after_week_1_a_minute_sends_its_own_match_the_matches_of_its_teams_and_the_team_rows_and_builds_only_what_moved(
    job, store
):
    """Bound per publish on a day after week 1: of the played matches only the minute's,
    of the unplayed ones only those that share a team with it (their predictions use its
    teams' ratings), the year row, the minute's event, and team rows (a team's
    normalised rating and ranks place it among every team's ratings); on the recorded
    events 1 + 1 + 106 + 106 + 62 to 73 rows of the season's 414. Each later publish
    builds, as the pipeline's publish does, only the rows whose inputs moved (their
    sends equal a whole-season build diffed: the test above)."""

    def teams_of(m):
        return set(m.get_red() + m.get_blue())

    r = replay.Replay(SEASON, LATER_WEEK_DAY, _client(), replay.load_season(SEASON), {})
    r.publish_zero()
    season_rows = sum(len(b) for b in r.results[0].built.values())
    masked = set(r.plan.masked)
    for i in (1, 2, 3):
        minute = r.plan.minutes[i - 1]
        r.publish(i)
        masked -= set(minute)
        matches = replay.season_at(replay.load_season(SEASON), masked, {})[4]
        result = r.results[i]
        sent = {t: {k for k, h in acked.items() if h is not None} for t, acked in result.acknowledged.items()}
        teams = set().union(*(teams_of(matches[k]) for k in minute))
        played = {k for k in sent["matches"] if matches[k].status == MatchStatus.COMPLETED}
        assert played == set(minute)
        assert all(teams & teams_of(matches[k]) for k in sent["matches"] - played)
        assert len(sent["year"]) == 1
        assert sent["events"] == {matches[k].event for k in minute}
        assert sum(len(v) for v in sent.values()) <= 300
        built = sum(len(b) for b in result.built.values())
        assert all(sent[t] <= set(result.built[t]) for t in sent)
        assert built < season_rows * 0.8


# --- the job ----------------------------------------------------------------------


def test_the_job_replays_the_day_into_the_replay_row_store_alone(
    job, store, clock, season, monkeypatch, tmp_path, capsys, private, mirror
):
    """One run of the job, the day's eleven publishes (one whole run is the costly
    part of this file, so its several statements share it):
    - it sends only to the replay row store, asks TBA nothing, keeps its record in
      memory and writes nothing to Google's storage or the site bucket (its failure
      record in the private bucket excepted);
    - ``--batch-rows`` and ``--pause-s`` override the settings for this run alone;
    - rankings and alliances stay as at the day's start, and the last publish leaves
      the replay row store holding the season;
    - each line's ``send_s`` is the send's own time, publish 0's reading of keys left out."""
    bucket = FakeBucket()
    monkeypatch.setattr(storage, "_bucket", lambda: bucket)
    tba = FakeTBA.install(monkeypatch, tmp_path)
    monkeypatch.setenv("ROW_STORE_BATCH_ROWS", "500")
    monkeypatch.setenv("ROW_STORE_PAUSE_S", "0.05")

    assert (
        replay.main(
            ["--day", DAY, "--season", str(SEASON), "--max-publishes", "10", "--batch-rows", "40", "--pause-s", "0.5"]
        )
        == 0
    )

    lines = capsys.readouterr().out.splitlines()
    replay_lines = [ln for ln in lines if ln.startswith("replay ") and " publish=" in ln]
    assert [ln.split()[2] for ln in replay_lines] == [f"publish={i}" for i in range(11)]
    # Only the replay row store, nothing of TBA, Google's storage or the site bucket.
    assert {path.split("?")[0].split("/")[2] for _, path, _ in store.sent} == {"replay"}
    assert store.stores["main"].rows == {}
    assert tba.calls == []
    assert bucket.objects == {} and bucket.uploads == []
    assert mirror.objects == {}
    assert set(private.objects) == {"failures/job-replay.json"}
    assert not any(TOKEN in ln for ln in lines)
    # The batch and the pause of this run, the settings as they were after it.
    batches = [json.loads(body) for _, path, body in store.sent if path.endswith("/rows")]
    sizes = [len(b["upserts"]) + len(b["deletes"]) for b in batches]
    assert max(sizes) == 40
    assert clock.slept == [0.5] * len(batches)
    assert os.environ["ROW_STORE_BATCH_ROWS"] == "500"
    assert os.environ["ROW_STORE_PAUSE_S"] == "0.05"
    # The season at its end; rankings and alliances never moved.
    end = _hashes(replay.tables_at(SEASON, replay.season_at(replay.load_season(SEASON), set(), {})))
    assert {t: _held(store, t) for t in end} == end
    events = store.stores["replay"].rows["events"]
    team_events = store.stores["replay"].rows["team_events"]
    for key in EVENTS:
        alliances = season[2][key].alliances
        assert events[key]["cols"]["alliances"] == (None if alliances is None else json.dumps(alliances))
    for k, te in season[3].items():
        assert team_events[k]["cols"]["rank"] == te.rank
    assert any(te.rank is not None for te in season[3].values())
    assert any(season[2][key].alliances for key in ON_THE_DAY)
    # send_s: every call costs 0.25 s and every pause 0.5 s of the clock.
    for ln, n_batches in zip(replay_lines, _batches_per_publish(store.sent)):
        fields = dict(f.split("=") for f in ln.split()[2:])
        assert set(fields) == {"publish", "matches", "upserts", "deletes", "rows_written", "send_s"}
        assert float(fields["send_s"]) == pytest.approx((n_batches + 2) * 0.25 + n_batches * 0.5)


def test_the_job_refuses_a_day_without_its_bound_and_sends_nothing(job, store, capsys):
    """No run is unbounded by accident: a day needs ``--max-publishes``, at least 1."""
    for extra in ([], ["--max-publishes", "0"]):
        with pytest.raises(SystemExit) as stopped:
            replay.main(["--day", DAY, "--season", str(SEASON), *extra])
        assert stopped.value.code != 0
        assert "--max-publishes" in capsys.readouterr().err
    assert store.sent == []


def test_the_bound_stops_the_run_and_the_projection_printed_first_is_what_the_row_store_receives(
    job, store, capsys
):
    """``--max-publishes 3``: publish 0 and the day's first three minutes, no more. The
    projected line comes before any write, and its upserts and deletes are those the
    row store then receives."""
    assert replay.main(["--day", DAY, "--season", str(SEASON), "--max-publishes", "3"]) == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("replay ")]
    assert [ln.split()[2] for ln in lines] == ["projected"] + [f"publish={i}" for i in range(4)]
    projected = dict(f.split("=") for f in lines[0].split()[3:])
    assert projected == {
        "publishes": "4",
        "minutes": f"3/{len(replay.day_plan(replay.load_season(SEASON), DAY).minutes)}",
        "upserts": projected["upserts"],
        "deletes": projected["deletes"],
    }
    first_write = next(i for i, (method, _, _) in enumerate(store.sent) if method == "POST")
    assert all(method == "GET" for method, _, _ in store.sent[:first_write])
    batches = [json.loads(body) for _, path, body in store.sent if path.endswith("/rows")]
    assert int(projected["upserts"]) == sum(len(b["upserts"]) for b in batches) > 0
    assert int(projected["deletes"]) == sum(len(b["deletes"]) for b in batches)
    assert sum(1 for _, path, _ in store.sent if path.endswith("/publish")) == 4


def _batches_per_publish(sent):
    """The batches of each publish, in turn, from the calls made."""
    counts = []
    for _, path, _ in sent:
        if path.endswith("/publish"):
            counts.append(0)
        elif path.endswith("/rows"):
            counts[-1] += 1
    return counts
