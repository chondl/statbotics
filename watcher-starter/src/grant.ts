// The grant: the starter's one Durable Object (details, "Where it runs", "The write right",
// "A deploy", "The nightly pass"). Its alarm runs every WATCHER_CYCLE_S, at least once each
// time (Cloudflare re-runs an alarm that throws), and is re-armed from `alarm()`:
//
// 1. ask TBA: each live season's event list always (the calendar is made from it); the rest
//    of the asking tiers only while no watcher runs, keeping a digest of each 200 answer;
//    a changed digest is a change for the watcher, kept in the same storage write as the
//    digest, so a cycle that fails after its asks loses no change;
// 2. keep a watcher instance running through each watch day, and start one on any other day
//    when there is a change (or a resynchronisation) to hand it; a watcher started for a
//    change stops by itself once it has written it; a watcher kept for the watch day is
//    asked to stop (`/stop`) when the calendar says the day is no longer one (the window's
//    end, or a stretch the rehearsal marks without play), after which the grant asks again;
// 3. hand over to the release in force in four steps: start the new instance beside the old,
//    wait for its `/ready`, ask the old one to `/stop`, give the right to the new one once
//    the old one's has ended (the new one then reads the records again before writing);
// 4. start the nightly pass at 03:00 Pacific, after the running watcher froze its answers (a
//    freeze asked, then read back done at this alarm or a later one: `frozenFor`);
// 5. take the request list (`watcher/requests.json`, requests.ts): a resynchronisation joins
//    what is pending for the watcher, a past-season run joins the queue; start the queue's runs
//    one at a time, and hand each result to the watcher when the nightly check allows (past.ts);
// 6. write the calendar's state to `watcher/calendar.json` in the private bucket, which the
//    failure check reads to judge the source `watcher`'s `late`, and the age of which judges
//    the source `starter`'s (a grant that stopped cycling writes no calendar), and the records
//    of the sources `starter` and `past-season-run`.
//
// An instance is named and saved before its container starts, and started again under the
// same name until its start is done (`starting`), so a start cut half way neither leaves a
// container unknown to the grant nor makes every later cycle fail.
//
// The container reaches the grant through StarterEntrypoint at `starter.internal`:
// `/lease`, `/lease/renew` and `/purge` (the write right and the purge), and from the
// nightly pass `/changed` and `/resync`, which the grant hands to the watcher, and from a
// past-season run `/past-done`, its result. A purge
// that is refused, by the starter or by Cloudflare, is the failure `purge-failed` of the
// source `starter`, in the record it writes beside the calendar (`failures/starter.json`,
// record.ts). The settled requests and answers are
// `backend/tests/data/watcher_grant_contract.json`, which both suites hold to.
import { DurableObject } from "cloudflare:workers";
import { absorb, askAll, duePaths, eventsOf, pathsOf, type Answer, type Kept } from "./asking";
import { dated, liveSeasons, NIGHTLY_HOUR, nightlyDue, pacific, watchDay, watchWindows, type Event } from "./calendar";
import { calendarTime, wall } from "./clock";
import type { Ended, InstanceState, Kind, Reply } from "./instance";
import { ended, lease, renew, type LeaseState } from "./lease";
import {
  closeDue,
  closeOwedByWatcher,
  closePending,
  finishedOf,
  freshPast,
  handable,
  isPast,
  pastCommand,
  pastName,
  PAST_RUN_LIMIT_MS,
  PAST_TRIES,
  queued,
  readyYears,
  refusal,
  resultKept,
  sameAsQueued,
  type PastResult,
  type PastState,
} from "./past";
import { purge } from "./purge";
import { iso, PAST_RECORD_KEY, RECORD_KEY, recordOf, type Note } from "./record";
import { BadRequests, readRequests, REQUESTS_KEY, writeBack } from "./requests";
import { settingsOf, type Env, type Settings } from "./settings";

const DAY_MS = 24 * 3_600_000;

export const CALENDAR_KEY = "watcher/calendar.json";
export const WATCHER_ENTRYPOINT = ["python", "-m", "src.watcher"];
export const NIGHTLY_ENTRYPOINT = ["python", "-m", "src.watcher", "--nightly"];
// How soon the alarm runs again when the settings cannot be read (a deploy's fault, which
// the calendar's age then shows).
export const SETTINGS_RETRY_MS = 60_000;
// A note not seen again for this long leaves the record (a path no longer asked, an
// instance's refusal never repeated); the source `starter`'s notes are visible 60 minutes.
export const NOTE_RETAIN_MS = DAY_MS;

export type { Note };

// Why a watcher runs: kept through a watch day, or started for a change on another day.
export type Reason = "watch" | "change";
type Running = {
  name: string;
  release: string;
  ready: boolean;
  reason: Reason;
  stop_asked: boolean;
  starting?: boolean;
  // When its stop was asked (the stand-down destroys one not ended STAND_DOWN_STOP_MS after),
  // and whether the stand-down has destroyed it.
  stop_asked_ms?: number;
  destroying?: boolean;
};

// How long the stand-down lets a watcher take to end after its stop was asked: its cycle in
// progress (55 s at most measured) and its writes, its freeze and its exit, with room; then it is
// destroyed.
export const STAND_DOWN_STOP_MS = 180_000;

// How long a freeze asked of the watcher may take before the grant notes it (`freeze-refused`)
// while it goes on waiting: a cycle in progress (55 s at most measured), the pause after it
// (at most WATCHER_CYCLE_S, 30 s), then the freeze itself over every live season
// (`make freeze-measure`), with room.
export const FREEZE_CONFIRM_MS = 300_000;

// The answer of `GET /freeze` (the contract's `freeze`), or null when it is not that shape.
export type FreezeState =
  | { night: null; state: "none" }
  | { night: string; state: "asked" }
  | { night: string; state: "frozen"; written: string[]; freeze_s: number }
  | { night: string; state: "refused"; detail: string };

export function freezeOf(body: string): FreezeState | null {
  let v: unknown;
  try {
    v = JSON.parse(body);
  } catch {
    return null;
  }
  if (typeof v !== "object" || v === null) return null;
  const o = v as Record<string, unknown>;
  const night = o.night;
  if (o.state === "none" && night === null) return { night: null, state: "none" };
  if (typeof night !== "string") return null;
  if (o.state === "asked") return { night, state: "asked" };
  if (o.state === "frozen" && Array.isArray(o.written) && typeof o.freeze_s === "number") {
    return { night, state: "frozen", written: o.written as string[], freeze_s: o.freeze_s };
  }
  if (o.state === "refused" && typeof o.detail === "string") return { night, state: "refused", detail: o.detail };
  return null;
}

export type GrantState = {
  lease: LeaseState;
  // The watcher instance in force, and during a handover the one it replaces.
  watcher: Running | null;
  old: Running | null;
  serial: number;
  // What is still to be handed to the watcher: changed paths with their digests, and a
  // resynchronisation (read the records again, write every difference).
  pending: { paths: Record<string, string>; resync: boolean };
  // `freeze`: the freeze asked of the running watcher for the night's pass, not yet confirmed.
  nightly: {
    date: string | null;
    name: string | null;
    frozen: boolean;
    starting?: boolean;
    stopping?: boolean;
    freeze?: { watcher: string; night: string; asked_ms: number };
  };
  record: Record<string, Note>;
  // Past-season runs: the queue, the run in progress, results waiting for the watcher (past.ts).
  past: PastState;
  // When a `stand-down` request was taken (the starter is about to be removed, `standDown`), or
  // null.
  standing_down_since: number | null;
};

export type ContainerReply = { status: number; body: unknown };

// The settings a container starts with: those WATCHER_SETTING_NAMES names, with the
// Worker's values, and three the grant sets itself for each start: the right comes from the
// grant (WATCHER_GRANT), the instance's own name (WATCHER_INSTANCE, which the intercept
// fixes for its requests) and the data address the purge names (WATCHER_DATA_URL).
export function containerEnvOf(s: Settings, name: string): Record<string, string> {
  return { ...s.containerEnv, WATCHER_GRANT: "starter", WATCHER_INSTANCE: name, WATCHER_DATA_URL: `https://${s.dataAddress}` };
}

const fresh = (): GrantState => ({
  lease: { right: null, highest: 0, designated: null },
  watcher: null,
  old: null,
  serial: 0,
  pending: { paths: {}, resync: false },
  nightly: { date: null, name: null, frozen: false },
  record: {},
  past: freshPast(),
  standing_down_since: null,
});

// The role an instance's notes are kept under: a watcher's names change at every start, so a
// note keyed by the name could never clear.
function roleOf(name: string): Kind {
  return name.startsWith("nightly-") ? "nightly" : name.startsWith("past-") ? "past" : "watcher";
}

export function line(fields: Record<string, unknown>): void {
  console.log(JSON.stringify({ source: "starter", ...fields }));
}

export class Grant extends DurableObject<Env> {
  // Every change of the state runs in turn (`locked`): read, change, save, with no other
  // change between, so a lease granted while a cycle runs is not lost when the cycle saves.
  // The asks of TBA, the slow part of a cycle, run before its turn.
  private turn: Promise<unknown> = Promise.resolve();

  private locked<T>(f: () => Promise<T>): Promise<T> {
    const run = this.turn.then(f);
    // The next turn waits for this one to end, whatever its outcome; the caller gets it.
    this.turn = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  }

  // The stored state; an empty storage is the grant's first start. A state stored by a release
  // before past-season runs (a rehearsal's starter deployed over its own storage) holds no
  // `past`: it has queued none, so it starts with an empty one.
  private async load(): Promise<GrantState> {
    const stored = await this.ctx.storage.get<GrantState>("state");
    if (stored === undefined) return fresh();
    if (!("past" in stored)) (stored as GrantState).past = freshPast();
    // A state stored by a release before the stand-down has taken no `stand-down` request.
    if (!("standing_down_since" in stored)) (stored as GrantState).standing_down_since = null;
    return stored;
  }

  private async save(state: GrantState): Promise<void> {
    await this.ctx.storage.put("state", state);
  }

  private instance(name: string) {
    return this.env.INSTANCE.get(this.env.INSTANCE.idFromName(name));
  }

  private note(state: GrantState, kind: string, subject: string, detail: string, now: number): void {
    const key = `${kind} ${subject}`;
    const before = state.record[key];
    state.record[key] = { kind, subject, first_ms: before?.first_ms ?? now, last_ms: now, count: (before?.count ?? 0) + 1, detail };
    if (before === undefined) line({ note: kind, subject, detail });
  }

  private clear(state: GrantState, kind: string, subject: string): void {
    delete state.record[`${kind} ${subject}`];
  }

  // Notes not seen for NOTE_RETAIN_MS leave the record, so it holds what is still happening.
  private prune(state: GrantState, now: number): void {
    for (const [key, n] of Object.entries(state.record)) if (now - n.last_ms > NOTE_RETAIN_MS) delete state.record[key];
  }

  // Arms the alarm when none is set; true when it did. A deploy's arm (`POST /arm`, index.ts)
  // calls it at once, and the Worker's cron every minute, a backstop that keeps the grant going.
  async ensure(): Promise<boolean> {
    if ((await this.ctx.storage.getAlarm()) !== null) return false;
    await this.ctx.storage.setAlarm(Date.now());
    return true;
  }

  async alarm(): Promise<void> {
    let next = SETTINGS_RETRY_MS;
    try {
      const s = settingsOf(this.env);
      next = s.cycleMs;
      await this.cycle(s);
    } finally {
      await this.ctx.storage.setAlarm(Date.now() + next);
    }
  }

  // One cycle of the grant (the alarm's work), exposed for the suite.
  async cycle(s: Settings): Promise<void> {
    const now = wall.now();
    const cal = calendarTime(s.plan, now);
    const live = liveSeasons(s.currentSeason, cal);
    const seasons: Record<number, Event[]> = {};
    // A season whose event list was never answered has no events yet.
    for (const y of live) seasons[y] = (await this.ctx.storage.get<Event[]>(`events/${y}`)) ?? [];
    const watching = (await this.load()).watcher !== null;
    const { answers, changed, kept } = await this.ask(s, seasons, live, cal, now, watching);
    const watch = live.some((y) => watchDay(seasons[y], cal, s));
    const state = await this.locked(async () => {
      const state = await this.load();
      this.recordAnswers(state, answers, now);
      if (!watching) Object.assign(state.pending.paths, changed);
      // The digests kept, the seasons' events and the changes found, in one write.
      const events = Object.fromEntries(live.map((y) => [`events/${y}`, seasons[y]]));
      await this.ctx.storage.put({ state, kept, ...events });
      await this.takeRequests(state, now);
      await this.refresh(state, now);
      if (state.standing_down_since !== null) await this.standDown(state, now);
      else {
        await this.keepWatcher(state, s, watch, cal, now);
        await this.nightly(state, s, cal, now);
        await this.pastRuns(state, s, cal, now);
      }
      this.prune(state, now);
      await this.save(state);
      return state;
    });
    await this.writeCalendar(state, s, seasons, live, watch, cal, now);
  }

  // Each launched instance's state; an ended one is let go (its right freed). One still
  // starting is started again by its step.
  private async refresh(state: GrantState, now: number): Promise<void> {
    for (const r of [state.watcher, state.old]) {
      if (r === null || r.starting) continue;
      const st = await this.instance(r.name).status();
      if (st === null || st.ended !== null) this.let_go(state, r.name, st?.ended ?? null, now);
    }
    if (state.nightly.name !== null && !state.nightly.starting) {
      const st = await this.instance(state.nightly.name).status();
      if (st === null || st.ended !== null) this.let_go(state, state.nightly.name, st?.ended ?? null, now);
    }
    const run = state.past.running;
    if (run !== null && !run.starting) {
      const st = await this.instance(run.name).status();
      if (st === null || st.ended !== null) this.let_go(state, run.name, st?.ended ?? null, now);
    }
  }

  private let_go(state: GrantState, name: string, end: Ended | null, now: number): void {
    ended(state.lease, name);
    if (state.watcher?.name === name) state.watcher = null;
    if (state.old?.name === name) state.old = null;
    if (state.nightly.name === name) state.nightly.name = null;
    if (state.past.running?.name === name) this.pastEnded(state, end, now);
    if (state.lease.designated === name) state.lease.designated = state.old?.name ?? state.watcher?.name ?? null;
    // A result handed to it and not reported installed is handed to the next watcher, whose
    // install writes only what differs.
    for (const w of state.past.results) if (w.handed === name) delete w.handed;
    const role = roleOf(name);
    if (end !== null && !end.clean) this.note(state, "instance-ended", role, `${name}: ${end.detail}`, now);
    else if (role !== "watcher") this.clear(state, "instance-ended", role);
    // A watcher that did not stop by itself (a host restart, a crash) froze nothing at its end
    // and may have left writes half done: the next watcher reads the records again, writes the
    // difference and freezes at its own stop, which a night with no watcher compares.
    if (role === "watcher" && (end === null || !end.clean)) state.pending.resync = true;
    line({ instance: name, ended: end });
  }

  // A past-season run's container ended. Without its result it is the failure `past-run-ended`
  // (subject the season); its request runs once more at the next start, then is dropped.
  private pastEnded(state: GrantState, end: Ended | null, now: number): void {
    const run = state.past.running!;
    state.past.running = null;
    if (run.done) return;
    if (state.standing_down_since !== null) {
      // Stopped by the stand-down: the starter is being removed, with its queue.
      line({ instance: run.name, year: run.year, ended: "stopped: the starter stood down", request: run.id });
      return;
    }
    const q = state.past.queue.find((x) => x.id === run.id)!;
    q.ended += 1;
    const how = end === null ? "the container was gone" : end.detail;
    this.pastNote(state, "past-run-ended", String(run.year), `${run.name}: ended without a result (${how}), run ${q.ended} of ${PAST_TRIES}`, now);
    if (q.ended >= PAST_TRIES) {
      state.past.queue = state.past.queue.filter((x) => x.id !== q.id);
      // A window close dropped: the season stays unretired (the watcher keeps it live, the
      // failure stands) until a run of it, which is then a window close.
      if (q.close) state.past.close_owed = q.year;
      line({ past_request: q.id, year: q.year, dropped: `ended without a result ${q.ended} times`, close_owed: q.close });
    }
  }

  private pastNote(state: GrantState, kind: string, subject: string, detail: string, now: number): void {
    const key = `${kind} ${subject}`;
    const before = state.past.record[key];
    state.past.record[key] = { kind, subject, first_ms: before?.first_ms ?? now, last_ms: now, count: (before?.count ?? 0) + 1, detail };
    line({ source: "past-season-run", failure: kind, subject, detail });
  }

  // The asks due, made outside the state's turn. An event list answered updates `seasons` in
  // place; the digests kept are returned, to be written with the changes they found. What is
  // kept of a path no live season's event names any more is dropped.
  private async ask(
    s: Settings,
    seasons: Record<number, Event[]>,
    live: number[],
    cal: number,
    now: number,
    watching: boolean,
  ): Promise<{ answers: Answer[]; changed: Record<string, string>; kept: Record<string, Kept> }> {
    // Nothing kept yet is the grant's first ask.
    const kept = (await this.ctx.storage.get<Record<string, Kept>>("kept")) ?? {};
    let asks = duePaths(seasons, live, cal, now, kept, s);
    // While a watcher runs it asks for itself; the grant asks only the event lists.
    if (watching) asks = asks.filter((a) => a.path.startsWith("events/"));
    const answers = await askAll(asks, kept, s);
    const changed = absorb(answers, kept, now);
    for (const a of answers) {
      if (a.status !== 200 || !("body" in a) || !a.path.startsWith("events/")) continue;
      const year = Number(a.path.slice("events/".length));
      seasons[year] = eventsOf(a.body, a.path);
    }
    const named = pathsOf(seasons, live);
    for (const path of Object.keys(kept)) if (!named.has(path)) delete kept[path];
    return { answers, changed, kept };
  }

  // A refused or failed ask is a note of the source `starter`, cleared once it is answered.
  private recordAnswers(state: GrantState, answers: Answer[], now: number): void {
    for (const a of answers) {
      const ok = a.status === 200 || a.status === 304;
      const kind = ok ? null : a.status === 429 ? "tba-limited" : a.status === 0 || a.status >= 500 ? "tba-unavailable" : "tba-status";
      for (const other of ["tba-limited", "tba-unavailable", "tba-status"]) if (other !== kind) this.clear(state, other, a.path);
      if (kind !== null) this.note(state, kind, a.path, "error" in a && a.error ? a.error : `status ${a.status}`, now);
    }
  }

  // Starts the container of a named, saved instance; a container of that name already
  // running (a start cut after it began) counts as started.
  // A past-season run starts at the nightly pass's size with a watcher's settings.
  private async launch(s: Settings, kind: Kind, name: string, entrypoint: string[]): Promise<void> {
    const spec = {
      instance: kind === "watcher" ? s.watcherInstanceType : s.nightlyInstanceType,
      env: containerEnvOf(s, name),
      entrypoint,
    };
    await this.instance(name).launch({ name, kind, release: s.release, spec });
    line({ instance: name, started: kind, release: s.release });
  }

  private nextName(state: GrantState, s: Settings): string {
    state.serial += 1;
    return `watcher-${s.release.slice(0, 12)}-${state.serial}`;
  }

  private async keepWatcher(state: GrantState, s: Settings, watch: boolean, cal: number, now: number): Promise<void> {
    const handing = state.past.results.some((w) => w.handed === undefined && handable(w, watch, state.nightly));
    const wanted = watch || Object.keys(state.pending.paths).length > 0 || state.pending.resync || handing;
    if (state.watcher === null && wanted) {
      const name = this.nextName(state, s);
      state.watcher = { name, release: s.release, ready: false, reason: watch ? "watch" : "change", stop_asked: false, starting: true };
      // During a handover the old instance keeps the right until it has been asked to stop.
      if (state.old === null) state.lease.designated = name;
      await this.save(state);
    }
    // A deploy: the instance in force runs an older release. Its successor starts beside it
    // (step 1) and the old one keeps the right meanwhile; at once, whatever is pending, so the
    // ship that deployed the release sees it take over (its step handover-check).
    if (state.watcher !== null && state.watcher.release !== s.release && state.old === null && !state.watcher.stop_asked) {
      state.old = state.watcher;
      const name = this.nextName(state, s);
      state.watcher = { name, release: s.release, ready: false, reason: state.old.reason, stop_asked: false, starting: true };
      await this.save(state);
    }
    if (state.watcher?.starting) {
      await this.launch(s, "watcher", state.watcher.name, WATCHER_ENTRYPOINT);
      delete state.watcher.starting;
      await this.save(state);
    }
    const w = state.watcher;
    if (w !== null && watch) w.reason = "watch";
    if (w !== null && !w.ready) {
      const r = await this.instance(w.name).call("GET", "/ready");
      const years = r.status === 200 ? readyYears(r.body) : null;
      if (r.status === 200 && years === null) {
        // A ready answer that does not say what the watcher holds is not of the contract: the
        // watcher is not taken as ready (no right, no hand-over), asked again next cycle, and
        // the note `ready-refused` stands in the source `starter`'s record, as each other
        // refused answer of a container's does.
        this.note(state, "ready-refused", "watcher", `${w.name}: ${r.body.slice(0, 200)}`, now);
      } else if (years !== null) {
        w.ready = true;
        this.clear(state, "instance-ended", "watcher");
        this.clear(state, "ready-refused", "watcher");
        line({ instance: w.name, ready: true, live_years: years });
        if (closeOwedByWatcher(state.past, years, s.currentSeason, cal)) {
          line({ request: "window close owed", year: s.currentSeason - 1, by: w.name, live_years: years });
        }
      }
    }
    // The day is no longer a watch day: a watcher kept for it is asked to stop, and the grant
    // asks TBA again once it has ended. One started for a change stops by itself.
    if (w !== null && w.reason === "watch" && !watch && state.old === null && !w.stop_asked) await this.askStop(state, w, now);
    if (state.old !== null && w?.ready) {
      // Step 2: the new one is ready; the old one stops, finishing its writes. Step 3: the
      // right goes to the new one once the old one's has ended (`let_go`) or run out.
      if (!state.old.stop_asked) await this.askStop(state, state.old, now);
      if (state.old?.stop_asked) state.lease.designated = w.name;
    }
    if (w?.ready && !w.stop_asked && state.old === null) await this.deliver(state, watch, now);
  }

  // The stand-down: the starter is about to be removed (a `stand-down` request, which only the
  // ship's writer-switch and the rehearsal's watcher-remove add; the watcher-in-production
  // details, "The way back, as steps", step 1). Deleting a starter does not stop its containers
  // (a watcher cycled 10.5 and 15 minutes after its container application was deleted, seen in
  // the short measurement of Fri 2026-12-25), so the grant stops them first and the ship waits
  // for its calendar to say `stood_down`: no right is given to anyone from now (renewals of the
  // right held are still answered, so the watcher finishes its writes), each watcher is asked to
  // stop (it finishes its cycle and writes, freezes and exits), a nightly pass or past-season run
  // is stopped at once (each writes only its own keys), and nothing new starts. A watcher that
  // has not ended STAND_DOWN_STOP_MS after it was asked to stop, or that refuses the stop for
  // as long, is destroyed, as a host restart ends one: its writes end with its container.
  private async standDown(state: GrantState, now: number): Promise<void> {
    state.lease.designated = null;
    state.standing_down_since ??= now;
    for (const r of [state.old, state.watcher]) {
      if (r === null) continue;
      if (r.starting) {
        // Named and saved, its start not done: whatever container it began is stopped.
        await this.instance(r.name).destroy("the starter is standing down");
        delete r.starting;
        continue;
      }
      if (!r.stop_asked) await this.askStop(state, r, now);
      const since = r.stop_asked_ms ?? state.standing_down_since;
      if (!r.destroying && now - since >= STAND_DOWN_STOP_MS) {
        r.destroying = true;
        await this.instance(r.name).destroy(`did not end within ${STAND_DOWN_STOP_MS / 1000} s of the stand-down`);
        line({ instance: r.name, stopped: `destroyed: not ended ${STAND_DOWN_STOP_MS / 1000} s into the stand-down` });
      }
    }
    if (state.nightly.name !== null && !state.nightly.stopping) {
      await this.instance(state.nightly.name).destroy("the starter is standing down");
      state.nightly.stopping = true;
      delete state.nightly.starting;
      line({ instance: state.nightly.name, stopped: "the starter is standing down" });
    }
    const run = state.past.running;
    if (run !== null && !run.stopping) {
      await this.instance(run.name).destroy("the starter is standing down");
      run.stopping = true;
      delete run.starting;
      line({ instance: run.name, stopped: "the starter is standing down" });
    }
  }

  // Stood down: asked to stand down, no instance running and no right held (the ship's evidence
  // that nothing it started can still write; writer_switch.py `_stood_down`).
  private stoodDown(state: GrantState): boolean {
    const p = state.past;
    return state.standing_down_since !== null && state.watcher === null && state.old === null && state.nightly.name === null && p.running === null && state.lease.right === null;
  }

  private async askStop(state: GrantState, r: Running, now: number): Promise<void> {
    const reply = await this.instance(r.name).call("POST", "/stop");
    if (reply.status === 200) {
      r.stop_asked = true;
      r.stop_asked_ms = now;
      this.clear(state, "stop-refused", "watcher");
      line({ instance: r.name, stop: "asked" });
    } else this.note(state, "stop-refused", "watcher", `${r.name}: status ${reply.status}: ${reply.body.slice(0, 200)}`, now);
  }

  // Hands the pending changes and resynchronisation, and each past-season result now handable,
  // to the ready watcher.
  private async deliver(state: GrantState, watch: boolean, now: number): Promise<void> {
    const w = state.watcher as Running;
    const paths = { ...state.pending.paths };
    if (Object.keys(paths).length > 0) {
      const r = await this.instance(w.name).call("POST", "/changed", { paths });
      if (r.status === 200) {
        for (const [p, d] of Object.entries(paths)) if (state.pending.paths[p] === d) delete state.pending.paths[p];
        this.clear(state, "changed-refused", "watcher");
      } else this.note(state, "changed-refused", "watcher", `${w.name}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
    }
    if (state.pending.resync) {
      const r = await this.instance(w.name).call("POST", "/resync");
      if (r.status === 200) {
        state.pending.resync = false;
        this.clear(state, "resync-refused", "watcher");
      } else this.note(state, "resync-refused", "watcher", `${w.name}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
    }
    // In the order the results came, each not yet handed to this watcher; one refused keeps it
    // and those after it for the next cycle. A handed result is kept until this watcher reports
    // its install finished.
    for (const waiting of state.past.results) {
      if (waiting.handed === w.name) continue;
      if (!handable(waiting, watch, state.nightly)) break;
      const r = await this.instance(w.name).call("POST", "/past", waiting.result);
      if (r.status !== 200) {
        this.note(state, "past-refused", "watcher", `${w.name}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
        break;
      }
      waiting.handed = w.name;
      this.clear(state, "past-refused", "watcher");
      line({ instance: w.name, past_handed: waiting.result });
    }
    if (state.past.results.some((x) => x.handed === w.name)) await this.pastReport(state, w, now);
  }

  // The watcher's report of the results handed to it (`GET /past`): each it reports finished is
  // let go. An answer refused or not of the contract's shape is a note, asked again next cycle.
  private async pastReport(state: GrantState, w: Running, now: number): Promise<void> {
    const r = await this.instance(w.name).call("GET", "/past");
    const finished = r.status === 200 ? finishedOf(r.body) : null;
    if (finished === null) {
      this.note(state, "past-report-refused", "watcher", `${w.name}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
      return;
    }
    this.clear(state, "past-report-refused", "watcher");
    const done = new Set(finished.map((x) => `${x.year}-${x.serial}`));
    const left = state.past.results.filter((x) => !(x.handed === w.name && done.has(`${x.result.year}-${x.result.serial}`)));
    for (const x of state.past.results) if (!left.includes(x)) line({ instance: w.name, past_installed: x.result });
    state.past.results = left;
  }

  // The nightly pass at 03:00 Pacific: the running watcher first freezes the answers it
  // holds; on a night with no watcher running the pass reads what it froze when it stopped.
  // During a handover it waits: the instance in force is not yet the one writing.
  private async nightly(state: GrantState, s: Settings, cal: number, now: number): Promise<void> {
    if (state.nightly.date === null) {
      // The grant's first cycle starts no pass: the first is at the next 03:00 Pacific.
      const p = pacific(cal);
      state.nightly.date = p.hour >= NIGHTLY_HOUR ? p.date : pacific(cal - DAY_MS).date;
      return;
    }
    if (state.nightly.name !== null && state.nightly.starting) {
      await this.launch(s, "nightly", state.nightly.name, NIGHTLY_ENTRYPOINT);
      delete state.nightly.starting;
      await this.save(state);
      return;
    }
    const date = nightlyDue(cal, state.nightly.date);
    if (date === null || state.nightly.name !== null) return;
    // A handover, a window close not yet installed (past.ts `closePending`) or a result handed
    // and not yet reported installed: the pass waits, and a freeze asked before it is dropped,
    // since it was made before what the pass would compare (the review of pull request 207,
    // M1); the next freeze is asked once nothing is pending.
    if (state.old !== null || closePending(state.past) || state.past.results.some((x) => x.handed !== undefined)) {
      delete state.nightly.freeze;
      return;
    }
    const w = state.watcher;
    if (w !== null) {
      if (!w.ready) return;
      if (!(await this.frozenFor(state, w.name, date, now))) return;
    }
    const name = `nightly-${date}`;
    state.nightly = { date, name, frozen: w !== null, starting: true };
    await this.save(state);
    await this.launch(s, "nightly", name, NIGHTLY_ENTRYPOINT);
    delete state.nightly.starting;
    await this.save(state);
  }

  // The running watcher's freeze for the night's pass, asked then confirmed (the contract's
  // `freeze`): `POST /freeze` names the night and is answered at once; the watcher freezes on
  // its cycle's thread after the cycle in progress, which over a whole season takes longer
  // than one call may (CALL_MS); `GET /freeze`, at this alarm and the next ones, says when it
  // is done. True once the watcher names the night frozen. A refusal, an ask the watcher does
  // not hold (it restarted) or an unreadable answer is the note `freeze-refused` and the
  // freeze is asked again; an ask still not done FREEZE_CONFIRM_MS after it was made is the
  // same note, and is waited for.
  private async frozenFor(state: GrantState, watcher: string, night: string, now: number): Promise<boolean> {
    const asked = state.nightly.freeze;
    if (asked === undefined || asked.watcher !== watcher || asked.night !== night) {
      const r = await this.instance(watcher).call("POST", "/freeze", { night });
      if (r.status !== 200) {
        this.note(state, "freeze-refused", "watcher", `${watcher}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
        return false;
      }
      state.nightly.freeze = { watcher, night, asked_ms: now };
    }
    const ask = state.nightly.freeze!;
    const r = await this.instance(watcher).call("GET", "/freeze");
    const got = r.status === 200 ? freezeOf(r.body) : null;
    if (got === null) {
      this.note(state, "freeze-refused", "watcher", `${watcher}: status ${r.status}: ${r.body.slice(0, 200)}`, now);
      return false;
    }
    if (got.state === "refused" || got.state === "none" || got.night !== night) {
      delete state.nightly.freeze;
      const why = got.state === "refused" && got.night === night ? got.detail : `it holds no freeze asked for ${night}`;
      this.note(state, "freeze-refused", "watcher", `${watcher}: ${why}`, now);
      return false;
    }
    if (got.state === "asked") {
      if (now - ask.asked_ms > FREEZE_CONFIRM_MS) {
        this.note(state, "freeze-refused", "watcher", `${watcher}: the freeze asked for ${night} is not done after ${FREEZE_CONFIRM_MS / 1000} s`, now);
      }
      return false;
    }
    this.clear(state, "freeze-refused", "watcher");
    delete state.nightly.freeze;
    line({ instance: watcher, frozen: night, freeze_s: got.freeze_s, asked_s: (now - ask.asked_ms) / 1000 });
    return true;
  }

  // The request list taken: every entry not taken at the last read goes into the grant's
  // storage (a past-season request onto the queue, a resynchronisation to what is pending), the
  // state is saved, then the list is written back without them over the ETag read. A list
  // changed meanwhile keeps them; the next read finds them in `taken` and takes them no more.
  // A list that breaks the contract is refused whole and left as it is, a note of the source
  // `starter` naming the fault until it is put right.
  private async takeRequests(state: GrantState, now: number): Promise<void> {
    let read;
    try {
      read = await readRequests(this.env.PRIVATE);
    } catch (e) {
      if (!(e instanceof BadRequests)) throw e;
      this.note(state, "requests-refused", REQUESTS_KEY, e.message, now);
      return;
    }
    this.clear(state, "requests-refused", REQUESTS_KEY);
    if (read === null || read.list.requests.length === 0) return;
    const ids = new Set(read.list.requests.map((r) => r.id));
    const taken = new Set(state.past.taken.filter((id) => ids.has(id)));
    for (const r of read.list.requests) {
      if (taken.has(r.id)) continue;
      taken.add(r.id);
      if (r.kind === "stand-down") state.standing_down_since ??= now;
      else if (r.kind === "resync") state.pending.resync = true;
      else if (sameAsQueued(state.past, r)) {
        line({ request: r.id, kind: r.kind, year: r.year, by: r.by, at: r.at, dropped: "the same as a request queued" });
        continue;
      } else state.past.queue.push(queued(r));
      line({ request: r.id, kind: r.kind, year: r.year, close: r.close, rows_only: r.rows_only, by: r.by, at: r.at });
    }
    state.past.taken = [...taken];
    await this.save(state);
    if (await writeBack(this.env.PRIVATE, read, taken)) state.past.taken = [];
    else line({ requests: "changed since read; written back at the next alarm" });
  }

  // Past-season runs, one at a time: the trailing season's window close queued at Dec 28 00:00
  // Pacific; a run still starting started again under its name; else, with none running, the
  // queue's first request started. A request for a season that is not past (a live one) is
  // refused, a note of the source `starter`, and dropped.
  private async pastRuns(state: GrantState, s: Settings, cal: number, now: number): Promise<void> {
    const p = state.past;
    const close = closeDue(p, s.currentSeason, cal);
    if (close !== null) {
      const at = iso(now);
      p.queue.push({ id: crypto.randomUUID(), year: close, close: true, rows_only: false, by: "the grant", at, ended: 0 });
      p.closed = close;
      line({ request: "window close", year: close, at });
    }
    if (p.running === null) {
      for (const q of p.queue.filter((x) => !isPast(x.year, s.currentSeason, cal))) {
        this.note(state, "request-refused", String(q.year), `${q.by} at ${q.at} asked a past-season run of ${q.year}, a live season`, now);
      }
      p.queue = p.queue.filter((x) => isPast(x.year, s.currentSeason, cal));
      // The first request of a season with no result kept: a second run of a season waits until
      // the first's result is installed (it reads the season's epoch at its start).
      const q = p.queue.find((x) => !resultKept(p, x.year));
      if (q === undefined) return;
      if (p.close_owed === q.year && !q.close && !q.rows_only) {
        q.close = true;
        line({ past_request: q.id, year: q.year, close: "a window close the grant dropped" });
      }
      p.serial += 1;
      p.running = { name: pastName(q.year, p.serial), id: q.id, year: q.year, serial: p.serial, done: false, starting: true };
      await this.save(state);
    }
    const run = p.running;
    if (!run.starting) {
      // Past its time limit: stopped; its end is recorded as a run that ended without a result.
      if (!run.done && !run.stopping && run.started_ms !== undefined && now - run.started_ms >= PAST_RUN_LIMIT_MS) {
        run.stopping = true;
        await this.save(state);
        await this.instance(run.name).destroy(`ran past its limit of ${PAST_RUN_LIMIT_MS / 1000} s`);
        line({ instance: run.name, stopped: `past its limit of ${PAST_RUN_LIMIT_MS / 1000} s` });
      }
      return;
    }
    const q = p.queue.find((x) => x.id === run.id)!;
    await this.launch(s, "past", run.name, pastCommand(q));
    delete run.starting;
    run.started_ms = now;
    await this.save(state);
  }

  // A past-season run's result (`POST /past-done`), kept for the watcher.
  private pastDone(state: GrantState, instance: string, body: unknown, s: Settings, now: number): ContainerReply {
    const refused = refusal(state.past, instance, body, s.currentSeason, calendarTime(s.plan, now));
    if (refused !== null) return refused;
    const run = state.past.running!;
    const result = body as PastResult;
    run.done = true;
    state.past.queue = state.past.queue.filter((x) => x.id !== run.id);
    state.past.results.push({ result, night: state.nightly.date, during_pass: state.nightly.name !== null });
    delete state.past.record[`past-run-ended ${result.year}`];
    if (result.close && state.past.close_owed === result.year) state.past.close_owed = null;
    line({ instance, past_done: result });
    return { status: 200, body: {} };
  }

  private async writeCalendar(
    state: GrantState,
    s: Settings,
    seasons: Record<number, Event[]>,
    live: number[],
    watch: boolean,
    cal: number,
    now: number,
  ): Promise<void> {
    const body = {
      schema: 1,
      watch_windows: watchWindows(
        live.flatMap((y) => seasons[y]),
        s,
      ),
      written_ms: now,
      calendar_ms: cal,
      release: s.release,
      cycle_s: s.cycleMs / 1000,
      live_seasons: live,
      watch_day: watch,
      events: Object.fromEntries(live.map((y) => [y, seasons[y].length])),
      undated: live.flatMap((y) => seasons[y].filter((e) => !dated(e)).map((e) => e.key)),
      watcher: state.watcher && { instance: state.watcher.name, release: state.watcher.release, ready: state.watcher.ready },
      handing_over_from: state.old && state.old.name,
      holder: state.lease.right && { holder: state.lease.right.holder, instance: state.lease.right.instance, until_ms: state.lease.right.until_ms },
      pending_paths: Object.keys(state.pending.paths).length,
      pending_resync: state.pending.resync,
      nightly: { date: state.nightly.date, name: state.nightly.name, frozen: state.nightly.frozen },
      stood_down: this.stoodDown(state),
    };
    await this.env.PRIVATE.put(CALENDAR_KEY, JSON.stringify(body), { httpMetadata: { contentType: "application/json" } });
    // The source `starter`'s record, written when it changed (a note's `last` moves with
    // each occurrence, so a standing failure stays visible to the failure check).
    const record = JSON.stringify(recordOf(Object.values(state.record), "starter"));
    if (record !== (await this.ctx.storage.get<string>("record_written"))) {
      await this.env.PRIVATE.put(RECORD_KEY, record, { httpMetadata: { contentType: "application/json" } });
      await this.ctx.storage.put("record_written", record);
    }
    // The source `past-season-run`'s record, the same way.
    const past = JSON.stringify(recordOf(Object.values(state.past.record), "past-season-run"));
    if (past !== (await this.ctx.storage.get<string>("past_record_written"))) {
      await this.env.PRIVATE.put(PAST_RECORD_KEY, past, { httpMetadata: { contentType: "application/json" } });
      await this.ctx.storage.put("past_record_written", past);
    }
  }

  // A request from a container (StarterEntrypoint), the instance it came from fixed by the
  // intercept's props.
  async fromContainer(instance: string, method: string, path: string, body: unknown): Promise<ContainerReply> {
    const s = settingsOf(this.env);
    if (method !== "POST") return { status: 405, body: { detail: "only POST" } };
    if (path === "/purge") {
      // The purge request runs outside the state's turn; its outcome is recorded in it.
      // Every outcome but 200 is the failure `purge-failed`: a list the starter refuses is the
      // watcher's own list, never a caller's mistake.
      const r = await purge(body, s);
      await this.locked(async () => {
        const state = await this.load();
        if (r.status === 200) this.clear(state, "purge-failed", "purge");
        else this.note(state, "purge-failed", "purge", r.detail, wall.now());
        await this.save(state);
      });
      return r.status === 200 ? { status: 200, body: { purged: (body as { urls: string[] }).urls.length } } : { status: r.status, body: { detail: r.detail } };
    }
    return this.locked(async () => {
      const state = await this.load();
      const now = wall.now();
      let reply: ContainerReply;
      if (path === "/lease") reply = lease(state.lease, instance, now, s.leaseMs);
      else if (path === "/lease/renew") {
        const holder = (body as { holder?: unknown } | null)?.holder;
        if (typeof holder !== "number" || !Number.isInteger(holder) || holder < 1) return { status: 400, body: { detail: "holder must be the whole number of the right renewed" } };
        reply = renew(state.lease, instance, holder, now, s.leaseMs);
      }
      else if (path === "/changed" || path === "/resync") reply = this.handed(state, instance, path, body);
      else if (path === "/past-done") reply = this.pastDone(state, instance, body, s, now);
      else return { status: 404, body: { detail: "Not Found" } };
      await this.save(state);
      return reply;
    });
  }

  // The nightly pass hands the grant new answers and resynchronisations for the watcher.
  private handed(state: GrantState, instance: string, path: string, body: unknown): ContainerReply {
    if (instance !== state.nightly.name) return { status: 403, body: { detail: `instance ${instance} is not the nightly pass` } };
    if (path === "/resync") {
      state.pending.resync = true;
      return { status: 200, body: {} };
    }
    const paths = (body as { paths?: unknown } | null)?.paths;
    const ok =
      typeof paths === "object" &&
      paths !== null &&
      !Array.isArray(paths) &&
      Object.entries(paths).every(([p, d]) => typeof d === "string" && /^[0-9a-f]{64}$/.test(d) && /^[a-z0-9_/]+$/.test(p));
    if (!ok) return { status: 400, body: { detail: 'paths must be {"path": sha256}' } };
    Object.assign(state.pending.paths, paths);
    return { status: 200, body: {} };
  }

  // The container's end, from its instance's monitor.
  async instanceEnded(name: string, end: Ended): Promise<void> {
    await this.locked(async () => {
      const state = await this.load();
      this.let_go(state, name, end, wall.now());
      await this.save(state);
    });
  }

  // The rehearsal's deliberate restart (rule 7): the running watcher's container stops at
  // once, as on a host restart, and the next cycle starts a new instance. The name of the
  // instance stopped, or null when none runs.
  async restart(): Promise<string | null> {
    const state = await this.load();
    const w = state.watcher;
    if (w === null || w.starting) return null;
    await this.instance(w.name).destroy("the rehearsal's deliberate restart");
    line({ instance: w.name, restart: "rehearsal" });
    return w.name;
  }

  // The conductor's stop and start around the rehearsal's stopped stretch, the evidence its
  // rule 6 needs: each answers what the grant did by its own calendar, which marks the
  // stretch without play (WITHOUT_PLAY). `stop`, inside the stretch: the watcher kept for the
  // watch day asked to stop (200, the instance or null when none runs; 502 when it refused);
  // `start`, outside it: a watcher started if none runs (200, the instance). Asked on the
  // wrong side of the stretch's edge, 409 naming the calendar's time.
  async rehearsalControl(action: "stop" | "start"): Promise<{ status: number; body: Record<string, unknown> }> {
    const s = settingsOf(this.env);
    const now = wall.now();
    const cal = calendarTime(s.plan, now);
    const live = liveSeasons(s.currentSeason, cal);
    const seasons: Record<number, Event[]> = {};
    for (const y of live) seasons[y] = (await this.ctx.storage.get<Event[]>(`events/${y}`)) ?? [];
    const watch = live.some((y) => watchDay(seasons[y], cal, s));
    const when = new Date(cal).toISOString();
    if (action === "stop" && watch) return { status: 409, body: { detail: `the calendar (${when}) is not in a stretch without play` } };
    if (action === "start" && !watch) return { status: 409, body: { detail: `the calendar (${when}) is not a watch day` } };
    return this.locked(async () => {
      const state = await this.load();
      let reply: { status: number; body: Record<string, unknown> };
      if (action === "stop") {
        const w = state.watcher;
        if (w !== null && !w.stop_asked && !w.starting) await this.askStop(state, w, now);
        reply =
          w === null || w.stop_asked
            ? { status: 200, body: { stopped: w?.name ?? null } }
            : { status: 502, body: { detail: `${w.name} did not take /stop` } };
      } else {
        await this.keepWatcher(state, s, true, cal, now);
        reply = { status: 200, body: { watcher: state.watcher?.name ?? null } };
      }
      line({ rehearsal: action, ...reply.body });
      await this.save(state);
      return reply;
    });
  }

  async state(): Promise<GrantState> {
    return this.load();
  }
}

export type { InstanceState, Reply };
