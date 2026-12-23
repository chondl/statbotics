"""The report of a match-day rehearsal run (the design, "The report"; the pass rules and the
reported figure are the owner's page, "It passes when all of these hold").

`python -m matchday.report --run RUN --inputs gs://BUCKET --sentry-project PROJECT --project P` reads the
run's observations (`runs/{run}/` in the inputs bucket, `matchday.observations`), the
rehearsal pipeline's finish lines from its Sentry project (`matchday.run_lines`) and the row
store comparison (the output of `python -m src.row_store.fill --check-only`, at
`runs/{run}/comparison.txt`), and prints each pass rule's verdict, the reported figure and the
limits line. The judging (`judge`) is a pure function of those inputs.

Three outcomes per rule:

- **pass**: judged, and it holds.
- **fail**: judged, and it does not hold; or too little evidence to judge it (fewer than 200
  answers of a size in send windows, a tick without its finish line, a watch ended at 30
  minutes, a publish never seen committed, a comparison that printed no table). The reason is
  printed. Nothing is judged from what is missing.
- **no verdict**: an input the rule needs is missing altogether (a file of the observations,
  the finish lines, the comparison); the input is named. The run's verdict is then none.

The exit status is 1 unless all four rules pass.
"""
import argparse
import json
from collections import defaultdict
import math
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
from zoneinfo import ZoneInfo

from matchday import observations as obs
from matchday import run_lines as rl
from matchday.compare import COMPARISON
from matchday.run_lines import Missing, RunLine
from src.clock import Plan, parse_plan, rehearsal_time, wall_time

PACIFIC = ZoneInfo("America/Los_Angeles")

TICK_ROUTE = "/v3/site/update_curr_year"
BUSY = "pipeline-busy"
CYCLE_SOURCE = "cycle-current"
TICK_SOURCE = "tick"
# A send window opens 5 s before the first meta read that saw the publish writing (the
# conductor reads every 5 s).
WINDOW_LEAD_S = 5.0
# A tick's finish line belongs to the tick whose sending it started within: the conductor's
# and the pipeline's clocks are both the machines' own, a second or two apart at most.
TICK_MATCH_S = 5.0
# The trigger of the tick's own run: the conductor sends each tick with Cloud Scheduler's user
# agent (`matchday.load.user_agent`), as production's scheduler does.
GATE_TRIGGER = "scheduler"
# What the gate counts in its run: a tick run that counted none of these made no gate decision.
GATE_FIGURES = ("probes", "idle", "scheduled")
# The failure kinds a payment records (`src/data/router.py`, ROW_STORE_KINDS), and the one only
# the gate records before its decision (an unreadable snapshot, `_curr_year_gate`).
PAYMENT_KINDS = frozenset({"row-store-failed", "row-store-owed", "row-store-differs"})
GATE_ONLY_KINDS = frozenset({"snapshot-unreadable"})
ORDINARY_TARGET_S = 2.0
BULK_TARGET_S = 5.0
MIN_ANSWERS = 200
PERCENTILE = 99
VISIBLE_WITHIN_S = 360.0
CACHED_S = 60.0
# The clients whose answers rule 2 judges: every kind but the bursts (reported, not
# judged) and the ticks (the pipeline's, not a client's).
RULE_2_KINDS = ("recorded", "written", "watch")
LIMITED = 429
COMPARISON_LINE = re.compile(
    r"^row-store-fill (\d{4}) (\w+) upserts=(\d+) deletes=(\d+) count=(\d+) equal=(yes|no)$")

# Rule 3 is judged as the owner's rehearsal page states it (six minutes); the restatements
# the owner has not chosen are printed beside it, not counted (design, "Open for the owner").
ELEVEN_MINUTES_S = 660.0
# The send limit of the rehearsal pipeline's publishes (ROW_STORE_SEND_BUDGET_S as the command
# sets it: the API Worker's value, the rehearsal answering no client itself).
SEND_LIMIT_S = 30.0
# The stand-in's edge age: a read up to this long after an appearance may still get the body
# from before it.
EDGE_AGE_S = 61.0
# A judged request sent more than this long after it was due means the load fell behind.
GENERATOR_LATE_S = 1.0
# The owner's open choice of whether the disturbance hours count (design, "Open for the
# owner", choice 2); the build follows the recommendation until the owner decides.
# Choice 2, whether the disturbance hours count: True, judged with the calm hours (a); False,
# the verdict rests on the calm hours alone and the disturbed hours are figures (b).
DISTURBED_HOURS_JUDGED = True

HOUR_KINDS = ("calm", "clump", "slow")


# -- inputs -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Inputs:
    """Everything the report reads. An input that could not be read is a `Missing`."""

    run: obs.RunInfo
    ticks: Union[List[obs.Tick], Missing]
    requests: Union[List[obs.Request], Missing]
    scores: Union[List[obs.Score], Missing]
    publishes: Union[List[obs.Publish], Missing]
    run_lines: Union[List[RunLine], Missing]
    comparison: Union[str, Missing]


def utc(text: str) -> datetime:
    t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"report: a time without its zone: {text!r}")
    return t.astimezone(timezone.utc)


def pacific(t: datetime) -> str:
    return t.astimezone(PACIFIC).strftime("%a %m-%d %H:%M PT")


def minutes(s: float) -> str:
    whole = int(round(s))
    return f"{whole // 60} min {whole % 60:02d} s"


def percentile(values: Sequence[float], p: float) -> float:
    """The nearest-rank percentile: the smallest value at or above `p`% of the values."""
    if not values:
        raise ValueError("report: a percentile of no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


# -- verdicts -----------------------------------------------------------------------------

@dataclass
class Verdict:
    """One rule over one scope. `state` is `pass`, `fail` or `no verdict`; `figures` the
    printed figures; `failed` why it does not hold; `short` why it could not be judged
    (too little evidence: also a fail); `missing` the inputs it lacks."""

    figures: str = ""
    failed: List[str] = field(default_factory=list)
    short: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)

    @property
    def state(self) -> str:
        if self.missing:
            return "no verdict"
        if self.failed or self.short:
            return "fail"
        return "pass"

    def text(self) -> str:
        if self.missing:
            return f"no verdict (missing: {', '.join(self.missing)})"
        out = self.state + (f" {self.figures}" if self.figures else "")
        if self.failed:
            out += "; " + "; ".join(self.failed[:5]) + (f"; and {len(self.failed) - 5} more" if len(self.failed) > 5 else "")
        if self.short:
            out += "; too little evidence: " + "; ".join(self.short[:5]) + (
                f"; and {len(self.short) - 5} more" if len(self.short) > 5 else "")
        return out


def _missing(**inputs: Any) -> List[str]:
    return [f"{name.replace('_', ' ')} ({v.why})" for name, v in inputs.items() if isinstance(v, Missing)]


# -- the run's hours ----------------------------------------------------------------------

@dataclass(frozen=True)
class Hours:
    """The real-pace hours and the disturbance hours, in rehearsal time, and the plan that
    maps wall times to them."""

    plan: Plan
    real_pace: Tuple[datetime, datetime]
    clump: Optional[Tuple[datetime, datetime]]
    slow: Optional[Tuple[datetime, datetime]]

    @staticmethod
    def of(run: obs.RunInfo) -> "Hours":
        plan = parse_plan(json.dumps(run.plan))
        dist = run.disturbances

        def span(name: str) -> Optional[Tuple[datetime, datetime]]:
            if name not in dist:
                return None
            return utc(dist[name]["from"]), utc(dist[name]["to"])

        return Hours(plan, (utc(run.real_pace_hours[0]), utc(run.real_pace_hours[1])), span("clump"), span("slow"))

    def rehearsal(self, wall: datetime) -> datetime:
        return rehearsal_time(self.plan, wall)

    def kind(self, t: datetime) -> Optional[str]:
        """The kind of real-pace hour the rehearsal time `t` falls in; None outside them."""
        if not self.real_pace[0] <= t < self.real_pace[1]:
            return None
        if self.clump and self.clump[0] <= t < self.clump[1]:
            return "clump"
        if self.slow and self.slow[0] <= t < self.slow[1]:
            return "slow"
        return "calm"

    def kinds_present(self) -> List[str]:
        """The kinds of hour the real-pace hours hold, in `HOUR_KINDS` order."""
        lo, hi = self.real_pace
        out = []
        for kind, span in (("clump", self.clump), ("slow", self.slow)):
            if span is not None and span[0] < hi and lo < span[1]:
                out.append(kind)
        covered = sum((min(hi, s[1]) - max(lo, s[0]) for s in (self.clump, self.slow)
                       if s is not None and s[0] < hi and lo < s[1]), timedelta())
        return (["calm"] if covered < hi - lo else []) + out

    def judged(self, t: datetime, kinds: Tuple[str, ...]) -> bool:
        return self.kind(t) in kinds


def judged_kinds() -> Tuple[str, ...]:
    return HOUR_KINDS if DISTURBED_HOURS_JUDGED else ("calm",)


# -- rule 1 -------------------------------------------------------------------------------

def is_payment(line: RunLine) -> bool:
    """Whether a tick finish line is a payment run's, not a tick's own (the gate's). A tick that
    scheduled a cycle pays after it in a tick run of its own: inside the server's own request
    `GET /v3/data/pay_owed`, trigger `tick`; before that request existed, in the tick's
    background task, with the tick's trigger and none of the gate's figures. A gate run always
    counts one (idle, a probe, a cycle started) unless it failed or stopped before deciding.
    With the tick's trigger and no gate figure: outcome `ok` is a payment; a failure only of the
    row store's kinds is a payment (a gate that did not decide paid nothing); one naming
    `snapshot-unreadable` is the gate's (only the gate records it). Anything else, or a line
    without its trigger or with a gate figure absent, cannot be told apart: it raises, naming
    it."""
    if not line.trigger:
        raise ValueError(f"report: the tick finish line of run {line.run} carries no trigger: "
                         f"a tick's own run cannot be told from a payment run")
    if line.trigger != GATE_TRIGGER:
        return True
    figures = {name: getattr(line, name) for name in GATE_FIGURES}
    if any(figures.values()):
        return False
    blind = [name for name, value in figures.items() if value is None]
    if blind:
        raise ValueError(f"report: the tick finish line of run {line.run} carries no {', '.join(blind)}: "
                         f"a tick's own run cannot be told from a payment run")
    if line.outcome == "ok":
        return True
    kinds = {k.split(":", 1)[0] for k in line.failure_kinds.split(",") if k}
    if kinds and kinds <= PAYMENT_KINDS:
        return True
    if GATE_ONLY_KINDS & kinds:
        return False
    raise ValueError(f"report: the tick finish line of run {line.run} ended {line.outcome}"
                     f" ({line.failure_kinds or 'no failure kind'}) with no gate figure: a tick's own run"
                     f" cannot be told from a payment run")


def _tick_lines(ticks: List[obs.Tick], lines: List[RunLine]) -> Dict[int, RunLine]:
    """Each tick's finish line, by the tick's index: the tick's own run (not a payment run,
    `is_payment`) that started while the tick was being sent. Two such runs for one tick
    raise, naming them."""
    out: Dict[int, RunLine] = {}
    own = [x for x in lines if x.source == TICK_SOURCE and not is_payment(x)]
    for i, t in enumerate(ticks):
        sent = utc(t.wall)
        lo, hi = sent - timedelta(seconds=TICK_MATCH_S), sent + timedelta(seconds=t.seconds + TICK_MATCH_S)
        found = [x for x in own if lo <= x.start <= hi]
        if len(found) > 1:
            raise ValueError(f"report: {len(found)} tick finish lines (runs {', '.join(x.run for x in found)}) "
                             f"for the tick sent at {t.wall}")
        if found:
            out[i] = found[0]
    return out


def current_cycles(lines: List[RunLine]) -> List[RunLine]:
    """The current season's cycles: the finish lines of the source `cycle-current`, which is
    the current season's by its name (its lines carry no season; only the reprocess job's do)."""
    return [x for x in lines if x.source == CYCLE_SOURCE]


def rule_1(ticks: List[obs.Tick], lines: List[RunLine], hours: Hours, kinds: Tuple[str, ...]) -> Verdict:
    """Every publish ends before the next is due: no tick in scope answered `pipeline-busy`,
    and every current-season cycle a tick started finished, with outcome `ok`, before the next
    tick."""
    v = Verdict()
    gate = sorted((t for t in ticks if t.route == TICK_ROUTE), key=lambda t: utc(t.wall))
    own = _tick_lines(gate, lines)
    cycles = current_cycles(lines)
    scope = [i for i, t in enumerate(gate) if hours.judged(utc(t.rehearsal), kinds)]
    if not scope:
        v.short.append("no tick in the hours judged")
    busy = n_cycles = failed_cycles = 0
    longest = 0.0
    for i in scope:
        t = gate[i]
        sent = utc(t.wall)
        when = pacific(sent)
        if t.http is None:
            v.short.append(f"the tick at {when} was not answered")
            continue
        if t.status is None:
            v.short.append(f"the tick at {when} answered {t.http} without the gate's status")
            continue
        # A busy tick enters no run (the gate sends a skip line, `failures.skipped`), so it has
        # no finish line and starts no cycle; a cycle in its interval (a chained one) still counts.
        is_busy = t.reason == BUSY
        if is_busy:
            busy += 1
            v.failed.append(f"the tick at {when} answered {BUSY}")
        elif i not in own:
            v.short.append(f"the tick at {when} has no finish line")
        elif own[i].outcome != "ok":
            # The tick's own run failed or stopped: its publish is not known to have run.
            v.failed.append(f"the tick at {when} ended {own[i].outcome}"
                            + (f" ({own[i].failure_kinds})" if own[i].failure_kinds else ""))
        if i + 1 >= len(gate):
            v.short.append(f"the tick at {when} has no next tick")
            continue
        nxt = utc(gate[i + 1].wall)
        started = [c for c in cycles if sent <= c.start < nxt]
        scheduled = own[i].scheduled if i in own else 0.0
        if scheduled is None:
            v.short.append(f"the finish line of the tick at {when} carries no scheduled")
        elif scheduled > 0 and not started and not is_busy:
            v.short.append(f"a cycle the tick at {when} started has no finish line")
        for c in started:
            n_cycles += 1
            longest = max(longest, c.duration_s)
            if c.outcome != "ok":
                # A cycle that failed or was stopped published nothing whole: it did not end in
                # time, however short it was.
                failed_cycles += 1
                v.failed.append(f"the cycle started at {pacific(c.start)} ended {c.outcome}"
                                + (f" ({c.failure_kinds})" if c.failure_kinds else ""))
            if c.at >= nxt:
                v.failed.append(f"the cycle started at {pacific(c.start)} ended at {pacific(c.at)}, "
                                f"after the next tick at {pacific(nxt)}")
    v.figures = (f"ticks={len(scope)} busy={busy} cycles={n_cycles} longest={int(round(longest))} s"
                 + (f" not ok={failed_cycles}" if failed_cycles else ""))
    return v


# -- rule 2 -------------------------------------------------------------------------------

def send_windows(publishes: List[obs.Publish]) -> List[Tuple[datetime, Optional[datetime], int]]:
    """Each publish's send window `[opened_seen_wall - 5 s, committed_at]` as the row store
    saw it, cycles' publishes and ticks' payments alike; the end None when it was never seen
    committed."""
    return [(utc(p.opened_seen_wall) - timedelta(seconds=WINDOW_LEAD_S),
             None if p.committed_at is None else utc(p.committed_at), p.publish) for p in publishes]


def rule_2(requests: List[obs.Request], publishes: List[obs.Publish], hours: Hours,
           kinds: Tuple[str, ...]) -> Verdict:
    """Answers inside the targets while publishes write: over every answer to a client of
    `RULE_2_KINDS` whose request overlaps a send window, cached or not, the 99th percentile at
    most 2 s for `ordinary` and 5 s for `bulk`, each over at least 200 answers; the same
    without cached answers printed beside. Such a request refused 429, answered 5xx or not
    answered fails the rule, counted by cause (the limits line counts every kind's 429s)."""
    v = Verdict()
    windows = send_windows(publishes)
    for start, end, number in windows:
        if end is None and hours.judged(hours.rehearsal(start + timedelta(seconds=WINDOW_LEAD_S)), kinds):
            v.short.append(f"publish {number}, seen writing at {pacific(start + timedelta(seconds=WINDOW_LEAD_S))}, "
                           f"was never seen committed")
    closed = [(s, e) for s, e, _ in windows if e is not None]
    chosen: Dict[str, List[obs.Request]] = {"ordinary": [], "bulk": []}
    unanswered: Dict[str, int] = {"refused 429": 0, "5xx": 0, "no answer": 0}
    behind: List[obs.Request] = []
    for r in requests:
        if r.kind not in RULE_2_KINDS:
            continue
        sent = utc(r.wall)  # when it was due: `seconds` runs from then
        if not hours.judged(hours.rehearsal(sent), kinds):
            continue
        done = sent + timedelta(seconds=r.seconds)
        if not any(s <= done and sent <= e for s, e in closed):
            continue
        if r.late_s > GENERATOR_LATE_S:
            behind.append(r)
        # A request of a client the rule judges that got no answer (refused by the limits,
        # an error, none at all) is outside the targets whatever its time: it fails the rule,
        # counted by cause, and is not timed into the percentile.
        if r.status is None:
            unanswered["no answer"] += 1
        elif r.status == LIMITED:
            unanswered["refused 429"] += 1
        elif r.status >= 500:
            unanswered["5xx"] += 1
        else:
            chosen[r.size].append(r)
    if any(unanswered.values()):
        v.failed.append("requests in send windows not answered: "
                        + ", ".join(f"{k} {n}" for k, n in unanswered.items() if n))
    if behind:
        # The load did not keep its schedule: latency is timed from when each request was due,
        # so the lateness is in the figures, but a rule judged on a load that fell behind does
        # not show what the planned load would have met.
        # What held them: the conductor's own loop (it handed the request to a thread late), or
        # every thread of its lane busy with earlier requests.
        loop = sum(1 for r in behind if r.loop_late_s > GENERATOR_LATE_S)
        v.short.append(f"the load fell behind its schedule: {len(behind)} judged requests in send windows sent over "
                       f"{GENERATOR_LATE_S:g} s late (latest {max(r.late_s for r in behind):.1f} s): "
                       f"{loop} held by the conductor's own loop, {len(behind) - loop} waiting for a free thread")
    parts = []
    for size, target in (("ordinary", ORDINARY_TARGET_S), ("bulk", BULK_TARGET_S)):
        rows = chosen[size]
        if len(rows) < MIN_ANSWERS:
            v.short.append(f"{len(rows)} {size} answers in send windows, {MIN_ANSWERS} needed")
            parts.append(f"{size} n={len(rows)}")
            continue
        p = percentile([r.seconds for r in rows], PERCENTILE)
        uncached = [r.seconds for r in rows if not r.cached]
        beside = f"uncached {percentile(uncached, PERCENTILE):.2f} s" if uncached else "uncached none"
        # The watches' polls, mostly cached answers of one row, beside: without them.
        others = [r.seconds for r in rows if r.kind != "watch"]
        if len(others) < len(rows):
            beside += f", without watches {percentile(others, PERCENTILE):.2f} s" if others else ", without watches none"
        parts.append(f"{size} p{PERCENTILE}={p:.2f} s n={len(rows)} ({beside})")
        if p > target:
            v.failed.append(f"{size} p{PERCENTILE} {p:.2f} s is over {target:g} s")
    v.figures = ", ".join(parts)
    return v


# -- rule 3 -------------------------------------------------------------------------------

def carrying_publish(appeared: datetime, ticks: List[obs.Tick],
                     publishes: List[obs.Publish]) -> Optional[obs.Publish]:
    """The publish that should carry a score: that of the first cycle a fresh read can see it
    in, the first tick sent at least the stand-in's edge age after the appearance, and the first
    publish seen opening after that tick. None when there is none."""
    after = appeared + timedelta(seconds=EDGE_AGE_S)
    gate = sorted((utc(t.wall) for t in ticks if t.route == TICK_ROUTE))
    tick = next((t for t in gate if t >= after), None)
    if tick is None:
        return None
    opened = [p for p in publishes if utc(p.opened_seen_wall) >= tick]
    return min(opened, key=lambda p: utc(p.opened_seen_wall)) if opened else None


def rule_3(scores: List[obs.Score], publishes: List[obs.Publish], ticks: List[obs.Tick], hours: Hours,
           kinds: Tuple[str, ...]) -> Verdict:
    """A new score visible within six minutes of appearing at the stand-in, as the owner's
    rehearsal page states rule 3: `visible_wall - appeared_wall` at most 360 s for every
    appearance in scope. The owner has not chosen among the restatements on the
    staying-current page; their figures are printed beside, marked not chosen and not counted
    in the verdict: (1) a fixed 11 minutes; (2) behind the publish that should carry the score
    by at most the send limit and the cached minute, no score left for a later publish. With
    them the distribution of the scores' times to the API, by whole minute."""
    v = Verdict()
    scope = [s for s in scores if hours.judged(utc(s.appeared_rehearsal), kinds)]
    if not scope:
        v.short.append("no score appeared in the hours judged")
    waits: List[float] = []
    late = within_11 = behind_ok = behind_none = 0
    for s in scope:
        appeared = utc(s.appeared_wall)
        label = f"{s.match}{' (correction)' if s.correction else ''} at {pacific(appeared)}"
        if s.visible_wall is None:
            v.short.append(f"the watch of {label} ended at 30 minutes")
            continue
        visible = utc(s.visible_wall)
        wait = (visible - appeared).total_seconds()
        waits.append(wait)
        if wait > VISIBLE_WITHIN_S:
            late += 1
            v.failed.append(f"{label} visible after {minutes(wait)}")
        if wait <= ELEVEN_MINUTES_S:
            within_11 += 1
        carrier = carrying_publish(appeared, ticks, publishes)
        if carrier is None or carrier.committed_at is None:
            behind_none += 1
            continue
        opened, committed = utc(carrier.opened_seen_wall), utc(carrier.committed_at)
        sent_in = (committed - opened).total_seconds() <= SEND_LIMIT_S + WINDOW_LEAD_S
        if sent_in and visible <= committed + timedelta(seconds=CACHED_S):
            behind_ok += 1
    figures = f"scores={len(scope)} late={late}"
    if waits:
        figures += (f" p50={minutes(percentile(waits, 50))} p90={minutes(percentile(waits, 90))}"
                    f" p99={minutes(percentile(waits, 99))} max={minutes(max(waits))}")
        by_minute: Dict[int, int] = defaultdict(int)
        for w in waits:
            by_minute[int(w // 60)] += 1
        figures += ("; to the API by minute " + " ".join(f"{m}-{m + 1}:{n}" for m, n in sorted(by_minute.items()))
                    + f"; not chosen, not counted: within 11 min {within_11} of {len(waits)},"
                    f" behind the publish that should carry it by at most {SEND_LIMIT_S:g} s"
                    f" and the cached minute {behind_ok} of {len(waits)}"
                    + (f" ({behind_none} with no such publish)" if behind_none else ""))
    v.figures = figures
    return v


# -- rule 4 -------------------------------------------------------------------------------

def rule_4(comparison: str, season: int) -> Verdict:
    """The row store equals the pipeline's tables: `equal=yes` for every table of every
    season the comparison printed, the current season among them."""
    v = Verdict()
    tables = []
    for line in comparison.splitlines():
        if not line.startswith("row-store-fill "):
            continue
        m = COMPARISON_LINE.match(line.strip())
        if m is None:
            raise ValueError(f"report: a comparison line of another form: {line!r}")
        tables.append((int(m.group(1)), m.group(2), m.group(6) == "yes"))
    if not tables:
        v.short.append("the comparison printed no table")
    elif season not in {y for y, _, _ in tables}:
        v.short.append(f"the comparison printed no table of {season}")
    for year, table, equal in tables:
        if not equal:
            v.failed.append(f"{year} {table} not equal")
    v.figures = f"tables={len(tables)} equal={sum(1 for *_, e in tables if e)}"
    return v


# -- the reported figure ------------------------------------------------------------------

@dataclass
class Figure:
    text: List[str]


def _late_scores(scores: List[obs.Score], spans: List[Tuple[datetime, datetime]]) -> Tuple[int, float, int]:
    """Scores that appeared before one of `spans` started and became visible after it ended:
    how many, the latest's wait, and how many such watches ended unseen."""
    late: Dict[Tuple[str, bool], float] = {}
    unseen = set()
    for s in scores:
        appeared = utc(s.appeared_wall)
        for start, end in spans:
            if appeared >= start:
                continue
            if s.visible_wall is None:
                unseen.add((s.match, s.correction))
            elif utc(s.visible_wall) > end:
                late[(s.match, s.correction)] = (utc(s.visible_wall) - appeared).total_seconds()
    return len(late), max(late.values(), default=0.0), len(unseen)


def owed_rows_figure(lines: List[RunLine], scores: List[obs.Score], hours: Hours) -> Figure:
    """The current-season cycles whose finish line has `row_store_owed` above 0 (the budget
    stopped their send with rows owed), the whole day and the real-pace hours apart, the owed
    rows of each, and the scores that appeared before such a cycle and became visible after
    it, with the latest's wait. Tick payments are not cycles and are not counted."""
    cycles = current_cycles(lines)
    unknown = [c for c in cycles if c.row_store_owed is None]
    if unknown:
        return Figure([f"figure owed rows: no figure ({len(unknown)} cycle finish lines without row_store_owed)"])
    owing = sorted((c for c in cycles if (c.row_store_owed or 0) > 0), key=lambda c: c.start)
    real = [c for c in owing if hours.kind(hours.rehearsal(c.start)) is not None]
    n, latest, unseen = _late_scores(scores, [(c.start, c.at) for c in owing])
    text = [f"figure owed rows: cycles leaving owed rows {len(owing)} (real-pace {len(real)}), "
            f"scores late by them {n}, latest {minutes(latest)}"
            + (f", watches ended unseen {unseen}" if unseen else "")]
    text += [f"  cycle {pacific(c.start)} owed={int(c.row_store_owed or 0):,}" for c in owing]
    return Figure(text)


def unsent_figure(publishes: List[obs.Publish], ticks: List[obs.Tick], scores: List[obs.Score],
                  hours: Hours) -> Figure:
    """With no send budget (phase 4): the publishes whose send window had not closed when the
    next tick came, the whole day and the real-pace hours apart."""
    gate = sorted(utc(t.wall) for t in ticks if t.route == TICK_ROUTE)
    open_at_tick = []
    no_next = 0
    for p in publishes:
        opened = utc(p.opened_seen_wall)
        nxt = next((t for t in gate if t > opened), None)
        if nxt is None:
            no_next += 1
            continue
        if p.committed_at is None or utc(p.committed_at) > nxt:
            open_at_tick.append((p, opened, nxt))
    real = [x for x in open_at_tick if hours.kind(hours.rehearsal(x[1])) is not None]
    n, latest, unseen = _late_scores(scores, [(opened, nxt) for _, opened, nxt in open_at_tick])
    text = [f"figure unsent rows: publishes still sending at the next tick {len(open_at_tick)} (real-pace {len(real)}), "
            f"scores late by them {n}, latest {minutes(latest)}"
            + (f", watches ended unseen {unseen}" if unseen else "")
            + (f", publishes with no next tick {no_next}" if no_next else "")]
    text += [f"  publish {p.publish} seen writing at {pacific(o)}" for p, o, _ in open_at_tick]
    return Figure(text)


# -- the whole report ---------------------------------------------------------------------

TITLES = {
    1: "publishes end before the next is due",
    2: "answers inside targets while publishes write",
    3: "new score visible within 6 min",
    4: "row store equals the pipeline's tables",
}


@dataclass
class Report:
    lines: List[str]
    verdicts: Dict[int, Verdict]
    # A run that stopped before its plan's end has no verdict, whatever its rules show: scores
    # whose watches had not ended were never written, so a rule could pass on what is missing.
    stopped: bool = False

    @property
    def exit_status(self) -> int:
        return 0 if not self.stopped and all(v.state == "pass" for v in self.verdicts.values()) else 1


def _per_kind(rule: int, judge_one: Any, present: List[str]) -> List[str]:
    return [f"  rule {rule} {kind}: {judge_one((kind,)).text()}" for kind in present]


def judge(inputs: Inputs, budget: bool, pipeline: str) -> Report:
    """The report of a run. `budget` is whether the pipeline sends rows within a budget
    (the pipeline at Google); without one (phase 4) the figure counts the publishes still
    sending when the next tick came."""
    run = inputs.run
    hours = Hours.of(run)
    season = int(run.day[:4])
    kinds = judged_kinds()
    window = (utc(run.window[0]), utc(run.window[1]))
    rp = hours.real_pace
    out = [
        f"matchday {run.day} run={run.run} release={run.release[:12]} pipeline={pipeline}",
        f"window {pacific(window[0])} to {pacific(window[1])}; daily jobs in it: "
        + (", ".join(run.daily_jobs_not_sent) + " (not sent)" if run.daily_jobs_not_sent else "none"),
        f"real-pace hours {pacific(rp[0])[:-3]}-{rp[1].astimezone(PACIFIC).strftime('%H:%M')} PT "
        f"(wall {pacific(wall_time(hours.plan, rp[0]))[:-3]}-"
        f"{wall_time(hours.plan, rp[1]).astimezone(PACIFIC).strftime('%H:%M')} PT)",
        f"recorded traffic {run.traffic_file} at {run.multiplier} times; "
        f"left out, naming a season after {season}: {run.left_out_later_season}",
    ]
    if run.stopped is not None:
        out.append(f"the run stopped before the plan's end: {run.stopped}")
    if not DISTURBED_HOURS_JUDGED:
        out.append("rules 1 to 3 judged on the calm hours; the clump and slow hours are figures")
    present = hours.kinds_present()
    verdicts: Dict[int, Verdict] = {}

    def add(rule: int, v: Verdict, judge_one: Any) -> None:
        verdicts[rule] = v
        out.append(f"rule {rule} {TITLES[rule]}: {v.text()}")
        if judge_one is not None and not v.missing:
            out.extend(_per_kind(rule, judge_one, present))

    miss = _missing(ticks=inputs.ticks, run_lines=inputs.run_lines)
    if miss:
        add(1, Verdict(missing=miss), None)
    else:
        assert not isinstance(inputs.ticks, Missing) and not isinstance(inputs.run_lines, Missing)
        ticks, lines = inputs.ticks, inputs.run_lines
        add(1, rule_1(ticks, lines, hours, kinds), lambda k: rule_1(ticks, lines, hours, k))

    miss = _missing(requests=inputs.requests, publishes=inputs.publishes)
    if miss:
        add(2, Verdict(missing=miss), None)
    else:
        assert not isinstance(inputs.requests, Missing) and not isinstance(inputs.publishes, Missing)
        reqs, pubs = inputs.requests, inputs.publishes
        add(2, rule_2(reqs, pubs, hours, kinds), lambda k: rule_2(reqs, pubs, hours, k))

    miss = _missing(scores=inputs.scores, publishes=inputs.publishes, ticks=inputs.ticks)
    if miss:
        add(3, Verdict(missing=miss), None)
    else:
        assert not isinstance(inputs.scores, Missing) and not isinstance(inputs.publishes, Missing)
        assert not isinstance(inputs.ticks, Missing)
        scs, pubs3, ticks3 = inputs.scores, inputs.publishes, inputs.ticks
        add(3, rule_3(scs, pubs3, ticks3, hours, kinds), lambda k: rule_3(scs, pubs3, ticks3, hours, k))

    if isinstance(inputs.comparison, Missing):
        add(4, Verdict(missing=_missing(comparison=inputs.comparison)), None)
    else:
        add(4, rule_4(inputs.comparison, season), None)

    if budget:
        miss = _missing(run_lines=inputs.run_lines, scores=inputs.scores)
        if miss:
            out.append(f"figure owed rows: no figure (missing: {', '.join(miss)})")
        else:
            assert not isinstance(inputs.run_lines, Missing) and not isinstance(inputs.scores, Missing)
            out.extend(owed_rows_figure(inputs.run_lines, inputs.scores, hours).text)
    else:
        miss = _missing(publishes=inputs.publishes, ticks=inputs.ticks, scores=inputs.scores)
        if miss:
            out.append(f"figure unsent rows: no figure (missing: {', '.join(miss)})")
        else:
            assert not isinstance(inputs.publishes, Missing) and not isinstance(inputs.ticks, Missing)
            assert not isinstance(inputs.scores, Missing)
            out.extend(unsent_figure(inputs.publishes, inputs.ticks, inputs.scores, hours).text)

    if isinstance(inputs.requests, Missing):
        out.append(f"limits: no figure (missing: {', '.join(_missing(requests=inputs.requests))})")
    else:
        limited = [r for r in inputs.requests if r.status == LIMITED]
        queued = [r for r in inputs.requests if r.queued]
        # Requests no answer came to within the conductor's time-out, whole day: rule 2 fails
        # on those in send windows, and this line keeps every other one in sight.
        unanswered = sum(1 for r in inputs.requests if r.status is None)
        out.append(f"limits: 429 answers {len(limited)} (bursts {sum(1 for r in limited if r.kind == 'burst')}), "
                   f"queued {len(queued)} (bursts {sum(1 for r in queued if r.kind == 'burst')}); "
                   f"no answer {unanswered}")

    no_verdict = [str(r) for r, v in verdicts.items() if v.state == "no verdict"]
    failed = [str(r) for r, v in verdicts.items() if v.state == "fail"]
    if run.stopped is not None:
        out.append("matchday: no verdict (the run stopped before the plan's end)"
                   + (f"; failed: rule {', '.join(failed)}" if failed else ""))
    elif no_verdict:
        out.append(f"matchday: no verdict (rule {', '.join(no_verdict)} missing an input"
                   + (f"; failed: rule {', '.join(failed)})" if failed else ")"))
    elif failed:
        out.append(f"matchday: fail (rule {', '.join(failed)})")
    else:
        out.append("matchday: pass")
    return Report(out, verdicts, stopped=run.stopped is not None)


# -- reading the inputs -------------------------------------------------------------------

BUDGETED = {"google": True}


def pipeline_of(pipeline: str) -> Tuple[str, bool]:
    """The pipeline's place and whether it sends within a budget, from `run.json`'s
    `pipeline`. Only the pipeline at Google is known today; phase 4 adds `cloudflare`, with no
    send budget."""
    if pipeline not in BUDGETED:
        raise SystemExit(f"report: the pipeline {pipeline!r} is not one this report knows; phase 4 adds"
                         f" cloudflare")
    return pipeline, BUDGETED[pipeline]


def read_part_file(bucket: Any, run: str, file: str) -> Union[List[Any], Missing]:
    """A part-folder file of the observations, or `Missing` when it has no part."""
    if not list(bucket.list_blobs(prefix=f"{obs.run_prefix(run)}{file}/")):
        return Missing(f"no part of runs/{run}/{file}/")
    return obs.read_file(bucket, run, file)


def read_comparison(bucket: Any, run: str) -> Union[str, Missing]:
    name = f"{obs.run_prefix(run)}{COMPARISON}"
    blob = bucket.get_blob(name)
    if blob is None:
        return Missing(f"no {name}: the comparison did not run")
    return blob.download_as_bytes().decode("utf-8")


def read_inputs(bucket: Any, run: str, lines: Any) -> Inputs:
    """`lines` reads the finish lines of the run's wall period: `(start, end) -> list or
    Missing`."""
    if bucket.get_blob(f"{obs.run_prefix(run)}{obs.RUN_FILE}") is None:
        raise SystemExit(f"matchday: no verdict (missing: runs/{run}/{obs.RUN_FILE})")
    info = obs.read_run(bucket, run)
    plan = parse_plan(json.dumps(info.plan))
    # From the start of the starting data (the plan's start is 20 minutes after the command
    # began) to three ticks past the plan's end.
    period = (plan.start_wall - timedelta(hours=1), plan.end_wall + timedelta(minutes=30))
    return Inputs(
        run=info,
        ticks=read_part_file(bucket, run, "ticks"),
        requests=read_part_file(bucket, run, "requests"),
        scores=read_part_file(bucket, run, "scores"),
        publishes=read_part_file(bucket, run, "publishes"),
        run_lines=lines(period),
        comparison=read_comparison(bucket, run),
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m matchday.report")
    parser.add_argument("--run", required=True)
    parser.add_argument("--inputs", required=True, help="the inputs bucket, gs://<name>")
    parser.add_argument("--sentry-project", required=True)
    parser.add_argument("--project", required=True, help="the Google project the inputs bucket is read in (the rig's PROJECT_ID)")
    args = parser.parse_args(argv)
    if not args.inputs.startswith("gs://"):
        raise SystemExit(f"report: --inputs is not gs://<bucket>: {args.inputs!r}")
    import requests
    from google.cloud import storage

    bucket = storage.Client(project=args.project).bucket(args.inputs[len("gs://"):].rstrip("/"))
    settings = rl.read_settings()
    token = os.environ["SENTRY_AUTH_TOKEN"] if "SENTRY_AUTH_TOKEN" in os.environ else None

    def lines(period: Tuple[datetime, datetime]) -> Union[List[RunLine], Missing]:
        return rl.read(args.sentry_project, period, token, settings["SENTRY_HOST"], settings["SENTRY_ORG"],
                       requests.get)

    inputs = read_inputs(bucket, args.run, lines)
    pipeline, budget = pipeline_of(inputs.run.pipeline)
    report = judge(inputs, budget, pipeline)
    for line in report.lines:
        print(line)
    return report.exit_status


if __name__ == "__main__":
    sys.exit(main())
