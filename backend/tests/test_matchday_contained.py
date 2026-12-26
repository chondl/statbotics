"""The contained rehearsal on the slice (the match-day rehearsal's design, "The contained
rehearsal" and "The volume figures"; the plan's Verification, "The contained rehearsal and
the volume figures" and "The empty state").

One module fixture runs the slice once, as `make matchday-local` runs the day:
`python -m matchday.contained` in a process of its own, because the rehearsal pipeline's
setting `CURRENT_SEASON` is read when `src.constants` is imported (several modules copy the
season at their import), and this suite's process runs with the code's season. The run:
the starting data (a fake production bucket with one past season, the rehearsal buckets
and the row store as an earlier run leaves them, the setup job), the morning, the day at the
plan's rates (a stretch at rate 1, the clump hour, the slow hour with one unanswered read,
the last real-pace hour, the fast hours with the correction), the end, the comparison through
the fill's check, then the second run's setup, morning and fill. Each test reads that run's
record (`run.json`); none runs the pipeline again.

What this shows that no faster test can: the real parts (the stand-in, the gate and its
self-calls, the cycles, the publish step, the fill, the setup job) agree with each other
through a whole match day and start the same way twice.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import pytest

from matchday import contained
from matchday.recording import Recording
from matchday.stand_in import disturb, timeline

BACKEND = Path(__file__).resolve().parents[1]
SLICE = BACKEND / "tests" / "data" / "matchday" / "2026-03-21"
DAY = "2026-03-21"
GATE = "/v3/site/update_curr_year"
EDGE = timedelta(seconds=disturb.EDGE_MAX_AGE_S)
# The slow hour's share of answers never sent, for the slice on the suite's plan: its slow
# hour holds about 18 reads, so matchday.env's 0.002 draws none; at this share the seed draws
# a first unanswered read, whose 30 s time-out moves the reads after it, and they draw two more
# (test_unanswered_read_is_caught_up holds it to three).
NO_ANSWER_SHARE = "0.107"
IN_PLAY = ("2026arli", "2026txwac")  # the slice's events whose dates hold the day
EVENT_TAILS = ("matches", "rankings", "alliances")


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> Dict[str, Any]:
    out = tmp_path_factory.mktemp("contained")
    done = subprocess.run(
        [sys.executable, "-m", "matchday.contained", "--day", DAY, "--recording", f"{SLICE}/",
         "--out", str(out), "--no-answer-share", NO_ANSWER_SHARE, "--fast", "--slice"],
        cwd=BACKEND, capture_output=True, text=True, check=False)
    record = json.loads((out / "run.json").read_text()) if (out / "run.json").exists() else {}
    if done.returncode != 0 or "stopped" in record:
        log = (out / "pipeline.log").read_text() if (out / "pipeline.log").exists() else ""
        pytest.fail(f"the contained run failed: {done.stdout}{done.stderr}\n--- log tail\n{log[-4000:]}")
    return record


def at(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def day_ticks(run) -> List[Dict[str, Any]]:
    return [t for t in run["ticks"] if t["stage"] not in ("morning", "second-morning")]


def first_run_publishes(run) -> List[Dict[str, Any]]:
    """The first run's cycles' publishes (the fill's, outside every tick, left out)."""
    second = next(i for i, t in enumerate(run["ticks"]) if t["stage"] == "second-morning")
    return [p for p in run["publishes"]
            if p["source"] == "cycle-current" and p["tick"] is not None and p["tick"] < second]


def reads_of(run, tick) -> List[Dict[str, Any]]:
    return [run["reads"][i] for i in tick["reads"]]


def tick_of_publish(run, publish) -> Dict[str, Any]:
    return run["ticks"][publish["tick"]]


def unanswered_events(run, tick) -> set:
    return {r["path"].split("/")[1] for r in reads_of(run, tick) if r["status"] is None}


def rows_sent(publish) -> int:
    return sum(t["upserts"] + t["deletes"] for t in publish["tables"].values())


# ------------------------------------------------------------------------------ the morning


def test_morning_tick_without_snapshot_starts_the_full_cycle(run):
    """The plan's step 1: one tick at the held morning, with no snapshot of the season,
    starts the full cycle in process (the gate's self-call), and its publish reaches the row
    store with every scored match of the events that ended before the day."""
    first = run["ticks"][0]
    assert first["stage"] == "morning" and first["rehearsal"] == run["plan"]["segments"][0]["from"]
    assert first["http"] == 200
    assert first["answer"]["status"] == "backgrounded" and first["answer"]["reason"] == "snapshot-absent"
    cycle = [f for f in first["finished"] if f["source"] == "cycle-current"]
    assert len(cycle) == 1 and cycle[0]["full"] == 1
    assert {r["route"] for r in reads_of(run, first)} == {"/v3/data/reset_curr_year"}
    (publish,) = [run["publishes"][i] for i in first["publishes"]]
    assert publish["source"] == "cycle-current"
    assert set(publish["tables"]) == {"year", "events", "team_years", "team_events", "matches", "teams"}
    rec = Recording.open(str(SLICE))
    for key in ("2026txbel", "2026txmca"):
        for m in rec.json(f"event/{key}/matches"):
            red, blue = m["alliances"]["red"]["score"], m["alliances"]["blue"]["score"]
            if red >= 0:
                assert publish["scores"][m["key"]] == [red, blue], m["key"]


# --------------------------------------------------------------------- contained rules 3, 4


def expected_tick(run, appearance) -> int:
    """The index of the first tick of the day that must hold the score: the first starting at
    least the edge cache's 61 s after the appearance (a fresh read sees it by then), passing
    a tick whose read of that event went unanswered (it keeps its decision)."""
    for i, t in enumerate(run["ticks"]):
        if t["stage"] in ("morning", "second-morning") or at(t["rehearsal"]) < at(appearance["at"]) + EDGE:
            continue
        if appearance["event"] in unanswered_events(run, t):
            continue
        return i
    raise AssertionError(f"no tick after {appearance}")


def test_every_score_reaches_the_row_store_within_one_period(run):
    """Contained rule 3: every appearance (a correction's included) is in the row store's
    committed match rows by the publish of the first tick a fresh read can see it at, one
    publish period (300 s) after the edge cache's 61 s."""
    publishes = first_run_publishes(run)
    assert len(run["appearances"]) == 60
    for a in run["appearances"]:
        score = [a["red_score"], a["blue_score"]]
        holding = [p for p in publishes if p["scores"].get(a["match"]) == score]
        # The last publish made before the appearance (by its own rehearsal time: a tick's reads
        # can run past the appearance when the slow hour's time-outs hold them) never holds it.
        last_before = max((p for p in publishes if at(p["rehearsal"]) < at(a["at"])),
                          key=lambda p: p["tick"], default=None)
        assert last_before is None or last_before["scores"].get(a["match"]) != score, a
        first = min(p["tick"] for p in holding if at(p["rehearsal"]) >= at(a["at"]))
        assert first <= expected_tick(run, a), (a, run["ticks"][first]["rehearsal"])


def test_row_store_equals_tables_at_the_end(run):
    """Contained rule 4: after the day the fill's check finds the row store equal to the
    tables, every table of both seasons."""
    lines = run["comparison"]["lines"]
    assert run["comparison"]["equal"] is True
    assert len(lines) == 11  # 2025's five tables (no teams: 2026 is the newest), 2026's six
    assert all(line.endswith("equal=yes") and " upserts=0 deletes=0 " in line for line in lines), lines


def changes(run) -> List[datetime]:
    """Every moment the stand-in's answers to a read of the day move: each appearance
    (corrections included), each event's alliance time and its playoff matches' listings."""
    rec = Recording.open(str(SLICE))
    dist = timeline.parse_disturbances(json.dumps(run["disturbances"]))
    moments = [at(a["at"]) for a in run["appearances"]]
    for key in IN_PLAY:
        tl = timeline._timeline(rec, key, dist)
        moments += [tl.alliance_time] + list(tl.listing.values())
    return sorted(moments)


def test_tick_without_appearance_sends_nothing(run):
    """A tick that no answer change can reach (none since the previous tick's read, the edge
    cache's 61 s before it included, nor one an unanswered read held back) sends no row."""
    moments = changes(run)
    ticks = day_ticks(run)
    quiet = 0
    for prev, tick in zip(ticks, ticks[1:]):
        held_back = bool(unanswered_events(run, prev))
        since = at(prev["rehearsal"]) - EDGE - (timedelta(minutes=30) if held_back else timedelta())
        if any(since < m <= at(tick["rehearsal"]) for m in moments):
            continue
        quiet += 1
        sent = sum(rows_sent(run["publishes"][i]) for i in tick["publishes"])
        assert sent == 0, tick
    assert quiet >= 5  # the slice's quiet ticks: before the first appearance, between, after


# ------------------------------------------------------------------- the stand-in's reads


def test_stand_in_calls_per_tick(run):
    """The stand-in calls of each tick: the gate's probe reads `events/2026`, then for each
    event in play its matches, its rankings and (once its qualifications are over) its
    alliances, stopping at the first that changed; a tick that changed nothing reads one
    plus two or three an event. Each cycle a tick starts reads `events/2026` and the three
    of every event in play."""
    last_appearance = {k: max(at(a["at"]) for a in run["appearances"] if a["event"] == k) for k in IN_PLAY}
    left: set = set()  # events the probe no longer asks (Completed in the snapshot)
    for tick in day_ticks(run):
        reads = reads_of(run, tick)
        gate = [r for r in reads if r["route"] == GATE]
        cycle = [r for r in reads if r["route"] != GATE]
        assert gate[0]["path"] == "events/2026"
        probed = [r["path"].split("/") for r in gate[1:]]
        assert all(p[0] == "event" and p[1] in IN_PLAY and p[2] in EVENT_TAILS for p in probed), probed
        order = [(IN_PLAY.index(p[1]), EVENT_TAILS.index(p[2])) for p in probed]
        assert order == sorted(order) and not {p[1] for p in probed} & left
        in_play = [k for k in IN_PLAY if k not in left]
        if tick["answer"]["status"] == "skipped":
            assert not cycle and all(r["status"] == 304 for r in gate)
            per_event = {k: sum(1 for p in probed if p[1] == k) for k in in_play}
            for key, n in per_event.items():
                if n == 0:
                    assert at(tick["rehearsal"]) > last_appearance[key]
                    left.add(key)
                else:
                    assert n in (2, 3)
            assert len(gate) == 1 + sum(per_event.values())
        else:
            assert gate[-1]["status"] == 200  # the change that stopped the probe
            cycled = [k for k in in_play if any(r["path"].startswith(f"event/{k}/") for r in cycle)]
            for key in set(in_play) - set(cycled):
                assert at(tick["rehearsal"]) > last_appearance[key]
                left.add(key)
            assert [r["path"] for r in cycle] == ["events/2026"] + [
                f"event/{k}/{t}" for k in cycled for t in EVENT_TAILS]
    assert left == set(IN_PLAY)  # both events end the day Completed


def test_every_path_asked_is_recorded(run):
    """Every path the pipeline asked the stand-in, in both runs, is one the recording holds:
    no read was answered 422."""
    recorded = set(run["recorded_paths"])
    asked = {r["path"] for r in run["reads"]}
    assert asked <= recorded, sorted(asked - recorded)
    assert all(r["status"] in (200, 304, None) for r in run["reads"])


def test_unanswered_read_is_caught_up(run):
    """Each read the slow hour leaves unanswered becomes the pipeline's time-out: its tick
    still answers 200 with the decision left as it was (the note `tba-unavailable`, no
    failure), and the next tick asks the path again and is answered."""
    unanswered = [r for r in run["reads"] if r["status"] is None]
    assert len(unanswered) == 3
    slow = run["disturbances"]["slow"]
    for read in unanswered:
        assert at(slow["from"]) <= at(read["at"]) < at(slow["to"])
        tick = run["ticks"][read["tick"]]
        assert tick["http"] == 200
        noted = [f for f in tick["finished"] if "tba-unavailable" in f["note_kinds"]]
        assert noted and all(not f["failure_kinds"] for f in tick["finished"])
        after = run["ticks"][read["tick"] + 1]
        assert any(r["path"] == read["path"] and r["status"] in (200, 304) for r in reads_of(run, after))


# ------------------------------------------------------------------------- the volume figures


def test_slice_volume_figures(run):
    """The slice's own figures per publish, pinned so a change that moves them is seen (the
    design, "The volume figures"): the slice's, not the day's, and no timing."""
    publishes = first_run_publishes(run)
    morning, day = publishes[0], [p for p in publishes if tick_of_publish(run, p)["stage"] != "morning"]
    files = {i: [f for f in t["finished"] if f["source"] == "cycle-current"] for i, t in enumerate(run["ticks"])}

    # The morning's full cycle: every row of the season (five events, their 232 matches,
    # 137 team events, 121 team years, the 128 teams the season's rosters and district list
    # name, the year) in one publish; its calls: the opening, a batch per table (none over
    # ROW_STORE_BATCH_ROWS), the commit; its prepared files: every file of a full cycle, the
    # season figures file and the 11 team figures parts among them.
    # 2026txman, which starts the week after the day, adds an event, its 27 team events, the
    # team years and teams of its teams seen at no other event of the slice, and no match (its
    # schedule is `[]` before its start).
    assert {t: v["upserts"] for t, v in morning["tables"].items()} == {
        "year": 1, "events": 5, "team_years": 121, "team_events": 137, "matches": 232, "teams": 128}
    assert sum(v["deletes"] for v in morning["tables"].values()) == 0
    assert morning["calls"] == 8
    assert files[morning["tick"]][0]["files_written"] == 180

    # The day (`contained.per_publish`, which `make matchday-local` prints): one publish per
    # cycle a tick started (the slice's 20 on the suite's plan), none deleting a row (no match
    # or team leaves the season on the day).
    figures = contained.per_publish(run)
    assert len(figures) == len(day) == 20
    assert sum(f["deletes"] for f in figures) == 0

    # Matches scored per publish: each appearance once (59 matches, one corrected twice);
    # at most nine in one publish (half an hour of rehearsal time a tick at rate 6).
    scored = [f["scored"] for f in figures]
    assert sum(scored) == 60 and max(scored) == 9

    # Rows upserted per publish: a scored match moves its own row, its event, the year, the
    # predictions of its teams' matches not yet played, and the team years and team events
    # of every team whose rating, record or rank moved (49 rows a scored match over the
    # slice: fewer publishes carry more scores each, and a team's rows move once a publish; the
    # whole day's bound is 250 to 650, over a season of 3,700 teams; 2026txman's team events
    # move with their teams' ratings). A publish with nothing scored sends nothing (a played
    # match's time, a ranking that moved nothing) or a listing's and an alliance list's rows
    # (one publish, 107).
    upserts = [f["upserts"] for f in figures]
    assert sum(upserts) == 2_933 and max(upserts) == 273
    assert [n for s, n in zip(scored, upserts) if s == 0] == [0, 0, 107]

    # Row store calls per publish: the opening, a batch per table that changed (five with
    # the year, four without it), the commit; a publish that changed no row: the opening
    # and the commit.
    assert sorted({f["calls"] for f in figures}) == [2, 6, 7]

    # Prepared files written per cycle: the event's, its matches' and its teams' files, the
    # season files (the season figures file and the team figures parts whose rows moved among
    # them), the index; at most 167. The season figures file names every event file's digest
    # (`event_digests`), so a publish that rewrites an event file and moves no season figure
    # (one publish with no score, 12 files) rewrites it too.
    written = [f["files"] for f in figures]
    assert sum(written) == 2_090 and max(written) == 167


# ----------------------------------------------------------------------------- the empty state


def test_second_run_starts_from_the_same_state(run):
    """After the day, the setup job, the morning and the fill again: the rehearsal bucket,
    both R2 buckets and the row store equal the first run's morning (what no two runs can
    share left out, `matchday.contained.comparable`)."""
    second = run["second_run"]
    assert second["ran"] is True
    assert second["fill"]["equal"] is True
    assert second["differences"] == []


def test_starting_data_reads_nothing_left_out(run):
    """The setup job leaves the rehearsal bucket holding exactly production's past seasons
    (none of the earlier run's objects) and the morning's cycle reads, of the rehearsal
    bucket, nothing production holds that the copy left out."""
    production = set(run["production"])
    assert set(run["after_setup"]) == set(run["copied"]) | {"manifest.json"}
    assert set(run["copied"]) == production - {"manifest.json"}
    assert not (set(run["morning_misses"]) & production)


def test_every_day_cycle_ends_ok_and_the_errors_sent_are_the_known_ones(run):
    """Every cycle of the day ends `ok` (a cycle that failed is no publish), and the run sends
    to Sentry only what is known: each morning's note that it found no snapshot, its cycle's
    `row-store-differs` against the rows an earlier run left in the row store, until the fill
    removes them (the design, "The contained rehearsal"), one error and its log line; the slow
    hour's three unanswered reads, each a note. Anything raised after an answer started stops the run instead
    (`contained._asgi`), so the fixture would have failed."""
    for t in day_ticks(run):
        for f in t["finished"]:
            assert f["outcome"] == "ok", (t["wall"], f)
    differs = "Row store differs: row_store/matches/2026 is not as the tables hold it (cycle-current)"
    morning = ["log warn: tick: snapshot-absent 2026", differs, "log warn: cycle-current: row-store-differs row_store/matches/2026"]
    assert run["sentry_events"] == morning + [
        "log warn: cycle-current: tba-unavailable 2026arli", "log warn: cycle-current: tba-unavailable 2026arli",
        "log warn: cycle-current: tba-unavailable 2026txwac"] + morning


def test_the_row_store_keeps_seasons_the_day_does_not_touch_as_digests(run):
    """The fake row store of the run keeps whole only the rows of the day's season and the
    teams; the past season's rows (the synthesized one's team years) are kept as digests,
    which answer the fill's check and the second run's comparison the same."""
    held = run["row_store_rows"]
    assert held["digested"] > 0 and held["whole"] > 0
    assert set(held["digested_seasons"]) == {2025}
    # Every tick records the process's memory and the names the fakes keep, so a whole day's
    # record says where its memory went.
    assert [(t["rss_mb"], t["rss_peak_mb"], t["names_held"]) for t in run["ticks"]
            if not (t["rss_mb"] > 0 and t["rss_peak_mb"] > 0 and t["names_held"] > 0)] == []
    assert run["memory"]["rss_peak_mb"] >= max(t["rss_peak_mb"] for t in run["ticks"])


def _row(table: str, key: str, year: Any, body: str) -> Dict[str, Any]:
    from src.row_store.schema import schema

    s = schema()
    stored = s["tables"][table]["stored"] + s["extra"].get(table, [])
    cols: Dict[str, Any] = {name: None for name, _ in stored}
    if "year" in cols:
        cols["year"] = year
    return {"k": key, "ord": "1", "cols": cols, "h": f"hash-of-{key}", "body": body}


def _publish(store: Any, table: str, rows: List[Dict[str, Any]]) -> None:
    from src.row_store.schema import schema

    auth = {"Authorization": "Bearer t"}
    begin = {"schema": schema()["version"], "source": "test", "curr_year": 2026, "upcoming_seasons": [2026],
             "breakdown_seasons": [2026], "probe_year": 2026}
    status, opened = store.handle("POST", "/_row-store/main/publish", auth, json.dumps(begin))
    assert status == 200, opened
    n = opened["publish"]
    status, answer = store.handle("POST", f"/_row-store/main/publish/{n}/rows", auth,
                                  json.dumps({"table": table, "upserts": rows, "deletes": []}))
    assert status == 200, answer
    assert store.handle("POST", f"/_row-store/main/publish/{n}/commit", auth, None)[0] == 200


def test_fake_row_store_keeps_rows_outside_keep_whole_as_digests_answering_the_same():
    """A row `keep_whole` declines is held as its key, hash, year and a digest of its content:
    the keys and check answers equal a store holding every row whole, and two different
    contents give two different digests."""
    from tests.fake_row_store import FakeRowStore

    rows = [_row("team_years", f"{y}_{n}", y, f"body {y} {n}") for y in (2025, 2026) for n in (1, 2)]
    whole, digested = FakeRowStore("t"), FakeRowStore("t", keep_whole=lambda table, cols: cols["year"] == 2026)
    for store in (whole, digested):
        _publish(store, "team_years", rows)
    auth = {"Authorization": "Bearer t"}
    for year in (2025, 2026):
        for what in ("keys", "check"):
            path = f"/_row-store/main/{what}?table=team_years&year={year}"
            assert digested.handle("GET", path, auth, None) == whole.handle("GET", path, auth, None)
    held = digested.stores["main"].rows["team_years"]
    assert held["2026_1"] == whole.stores["main"].rows["team_years"]["2026_1"]
    assert "body 2025 1" not in json.dumps(held["2025_1"]) and held["2025_1"]["cols"] == {"year": 2025}
    other = FakeRowStore("t", keep_whole=lambda table, cols: False)
    _publish(other, "team_years", [dict(rows[0], body="another body")])
    assert other.stores["main"].rows["team_years"]["2025_1"] != held["2025_1"]


def _record(failures: List[Dict[str, Any]], notes: List[Dict[str, Any]]) -> bytes:
    def entry(kind: str, subject: Any, count: int = 1) -> Dict[str, Any]:
        return {"count": count, "first": "2027-01-05T15:30:00Z", "kind": kind, "last": "2027-01-05T15:31:00Z",
                "subject": subject}
    return json.dumps({"schema": 1, "source": "cycle-current", "failures": [entry(*f) for f in failures],
                       "notes": [entry(*n) for n in notes]}).encode()


def test_the_comparison_leaves_out_only_what_no_two_runs_share_in_the_failure_record():
    """A morning's failure record compared between two runs leaves out the notes measured
    from this process (`memory-high`, `run-slow`) and the morning's `row-store-differs`
    (its check reading the row store the previous run left, before the fill); any other
    entry, or another subject of a kept kind, still differs."""
    first = _record([("row-store-differs", "row_store/matches/2026")], [("snapshot-absent", "2026")])
    second = _record([("row-store-differs", "row_store/matches/2026", 2),
                      ("row-store-differs", "row_store/team_events/2026", 2)],
                     [("snapshot-absent", "2026"), ("memory-high", None, 5), ("run-slow", None)])

    def same(a: bytes, b: bytes) -> bool:
        return (contained.comparable("private", "failures/cycle-current.json", a, 1)
                == contained.comparable("private", "failures/cycle-current.json", b, 1))

    assert same(first, second)
    assert not same(first, _record([("write-failed", "v2/events/2026")], [("snapshot-absent", "2026")]))
    assert not same(first, _record([], [("snapshot-absent", "2025")]))


def test_the_state_comparison_catches_a_leak_while_it_leaves_out_the_expected_kinds():
    """Two mornings' stored states, as `Rig.state` makes them, that differ in the three kinds
    left out (the second morning's `memory-high` and `run-slow` notes and its pre-fill
    `row-store-differs` on another table) and in four leaks: an object of the earlier run
    left in the rehearsal bucket, one left in the private bucket, a row left in the row
    store, and the fill's own `row-store-differs` (the fill ended unequal). Exactly the four
    leaks are differences."""
    def state(cycle: bytes, fill: bytes, extra_object: bool, extra_row: bool) -> Dict[str, Any]:
        private = {"failures/cycle-current.json": cycle, "failures/job-row-store-fill.json": fill}
        rehearsal = {"manifest.json": b"{}"}
        if extra_object:
            rehearsal["v2/events/2026.bbbbbbbbbbbb"] = b"an earlier run's"
            private["failures/stray.json"] = b"{}"
        rows = {"2026zzzz_qm1": b"{}"} if extra_row else {}
        return {"rehearsal": {n: contained.comparable("rehearsal", n, d, 1) for n, d in rehearsal.items()},
                "site": {}, "private": {n: contained.comparable("private", n, d, 1) for n, d in private.items()},
                "row_store": {"matches": rows}}

    quiet_fill = _record([], [])
    first = state(_record([("row-store-differs", "row_store/matches/2026")], []), quiet_fill, False, False)
    second_cycle = _record([("row-store-differs", "row_store/matches/2026", 2),
                            ("row-store-differs", "row_store/team_events/2026", 2)],
                           [("memory-high", None, 5), ("run-slow", None)])
    assert contained.differences(first, state(second_cycle, _record([], [("memory-high", None)]), False, False)) == []
    leaked = state(second_cycle, _record([("row-store-differs", "row_store/matches/2026")], []), True, True)
    assert sorted(contained.differences(first, leaked)) == [
        "private failures/job-row-store-fill.json: differs", "private failures/stray.json: only second",
        "rehearsal v2/events/2026.bbbbbbbbbbbb: only second", "row_store matches 2026zzzz_qm1: only second"]


def test_objects_on_disk_behave_as_a_dict_one_file_a_content(tmp_path):
    """The fake buckets' objects are kept in files (`contained.OnDisk`): a dict's answers,
    one file for equal contents, and a written name in the fake Google bucket drops its
    generation as the in-memory objects do. A file goes when no name holds its content any
    more, so a replaced or deleted object leaves nothing on disk."""
    files = contained.ObjectFiles(tmp_path)
    held = contained.OnDisk(files)
    held["a"], held["b"], held["c"] = b"same", b"same", bytearray(b"other")
    assert held["a"] == b"same" and held.get("c") == b"other" and held.get("z") is None
    assert sorted(held) == ["a", "b", "c"] and len(held) == 3 and "b" in held
    assert len(list(tmp_path.iterdir())) == 2 and files.bytes == 9
    assert held.pop("a") == b"same" and "a" not in held and held["b"] == b"same"
    assert len(list(tmp_path.iterdir())) == 2
    del held["b"]
    held["c"] = b"third"
    assert len(list(tmp_path.iterdir())) == 1 and files.bytes == 5 and files.peak == 10
    del held["c"]
    bucket = contained._asked_bucket("b", files)
    first = bucket.put("x", b"one")
    assert bucket.blob("x").download_as_bytes() == b"one"
    second = bucket.put("x", b"two")
    assert second > first and bucket.objects["x"] == b"two" and bucket.blob("x", second).download_as_bytes() == b"two"
    # Without object versioning: the generation replaced is no longer readable, nor kept.
    with pytest.raises(Exception, match="No such object"):
        bucket.blob("x", first).download_as_bytes()
    assert [p.read_bytes() for p in tmp_path.iterdir()] == [b"two"]
    bucket.blob("x").delete()
    assert list(tmp_path.iterdir()) == [] and files.bytes == 0


def test_a_killed_run_s_objects_folder_is_removed_by_the_next_run(tmp_path, monkeypatch):
    """Each run's objects are under `OBJECTS_ROOT`, in a folder named by its process id; a
    run removes the folders of processes that are gone, and leaves any other."""
    monkeypatch.setattr(contained, "OBJECTS_ROOT", tmp_path)
    gone, other, alive = tmp_path / "999999999", tmp_path / "not-a-run", tmp_path / "1"
    for folder in (gone, other, alive):
        (folder / "f").parent.mkdir()
        (folder / "f").write_bytes(b"x")
    mine = contained.objects_folder()
    assert mine == tmp_path / str(os.getpid()) and mine.is_dir() and not list(mine.iterdir())
    assert not gone.exists() and other.exists() and alive.exists()


def test_the_whole_day_s_volume_bounds_fail_the_command(run):
    """`make matchday-local` fails when a volume figure is outside its bound: the slice's 44 rows
    a scored match is outside the whole day's, so judged as a day it does not hold."""
    rec = Recording.open(f"{SLICE}/")
    _, failed = contained.summary(run, rec, volume=True)
    assert any(f.startswith("upserts per scored match") for f in failed)
    _, as_slice = contained.summary(run, rec, volume=False)
    assert as_slice == []
