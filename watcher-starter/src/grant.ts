// The grant: the starter's one Durable Object (details, "Where it runs", "The write right",
// "A deploy", "The nightly pass"). Its alarm runs every WATCHER_CYCLE_S, at least once each
// time (Cloudflare re-runs an alarm that throws), and is re-armed from `alarm()`:
//
// 1. ask TBA: each live season's event list always (the calendar is made from it); the rest
//    of the asking tiers only while no watcher runs, keeping a digest of each 200 answer;
//    a changed digest is a change for the watcher;
// 2. keep a watcher instance running through each watch day, and start one on any other day
//    when there is a change (or a resynchronisation) to hand it; a watcher started for a
//    change stops by itself once it has written it;
// 3. hand over to the release in force in four steps: start the new instance beside the old,
//    wait for its `/ready`, ask the old one to `/stop`, give the right to the new one once
//    the old one's has ended (the new one then reads the records again before writing);
// 4. start the nightly pass at 03:00 Pacific, after the running watcher froze its answers;
// 5. write the calendar's state to `watcher/calendar.json` in the private bucket, which the
//    failure check reads to judge the source `watcher`'s `late`.
//
// The container reaches the grant through StarterEntrypoint at `starter.internal`:
// `/lease`, `/lease/renew` and `/purge` (the write right and the purge), and from the
// nightly pass `/changed` and `/resync`, which the grant hands to the watcher. A purge
// Cloudflare refuses is the failure `purge-failed` of the source `starter`, in the record it
// writes beside the calendar (`failures/starter.json`, record.ts). The settled requests and
// answers are `backend/tests/data/watcher_grant_contract.json`, which both suites hold to.
import { DurableObject } from "cloudflare:workers";
import { absorb, askAll, duePaths, eventsOf, type Answer, type Kept } from "./asking";
import { dated, liveSeasons, NIGHTLY_HOUR, nightlyDue, pacific, watchDay, watchWindows, type Event } from "./calendar";

const DAY_MS = 24 * 3_600_000;
import { calendarTime, wall } from "./clock";
import type { Ended, InstanceState, Kind, Reply } from "./instance";
import { ended, lease, renew, type LeaseState } from "./lease";
import { purge } from "./purge";
import { RECORD_KEY, recordOf, type Note } from "./record";
import { settingsOf, type Env, type Settings } from "./settings";

export const CALENDAR_KEY = "watcher/calendar.json";
export const WATCHER_ENTRYPOINT = ["python", "-m", "src.watcher"];
export const NIGHTLY_ENTRYPOINT = ["python", "-m", "src.watcher", "--nightly"];

export type { Note };

type Running = { name: string; release: string; ready: boolean };

export type GrantState = {
  lease: LeaseState;
  // The watcher instance in force, and during a handover the one it replaces.
  watcher: Running | null;
  old: (Running & { stop_asked: boolean }) | null;
  serial: number;
  // What is still to be handed to the watcher: changed paths with their digests, and a
  // resynchronisation (read the records again, write every difference).
  pending: { paths: Record<string, string>; resync: boolean };
  nightly: { date: string | null; name: string | null; frozen: boolean };
  record: Record<string, Note>;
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
});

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

  // The stored state; an empty storage is the grant's first start.
  private async load(): Promise<GrantState> {
    const stored = await this.ctx.storage.get<GrantState>("state");
    return stored === undefined ? fresh() : stored;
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

  // Arms the alarm when none is set: the Worker's cron calls it, a backstop that starts the
  // grant after a deploy and keeps it going.
  async ensure(): Promise<void> {
    if ((await this.ctx.storage.getAlarm()) === null) await this.ctx.storage.setAlarm(Date.now());
  }

  async alarm(): Promise<void> {
    const s = settingsOf(this.env);
    try {
      await this.cycle(s);
    } finally {
      await this.ctx.storage.setAlarm(Date.now() + s.cycleMs);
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
    const { answers, changed } = await this.ask(s, seasons, live, cal, now, watching);
    const watch = live.some((y) => watchDay(seasons[y], cal, s));
    const state = await this.locked(async () => {
      const state = await this.load();
      this.recordAnswers(state, answers, now);
      if (!watching) Object.assign(state.pending.paths, changed);
      await this.refresh(state, now);
      await this.keepWatcher(state, s, watch, now);
      await this.nightly(state, s, cal, now);
      await this.save(state);
      return state;
    });
    await this.writeCalendar(state, s, seasons, live, watch, cal, now);
  }

  // Each instance's state; an ended one is let go (its right freed).
  private async refresh(state: GrantState, now: number): Promise<void> {
    for (const r of [state.watcher, state.old]) {
      if (r === null) continue;
      const st = await this.instance(r.name).status();
      if (st === null || st.ended !== null) this.let_go(state, r.name, st?.ended ?? null, now);
    }
    if (state.nightly.name !== null) {
      const st = await this.instance(state.nightly.name).status();
      if (st === null || st.ended !== null) this.let_go(state, state.nightly.name, st?.ended ?? null, now);
    }
  }

  private let_go(state: GrantState, name: string, end: Ended | null, now: number): void {
    ended(state.lease, name);
    if (state.watcher?.name === name) state.watcher = null;
    if (state.old?.name === name) state.old = null;
    if (state.nightly.name === name) state.nightly.name = null;
    if (state.lease.designated === name) state.lease.designated = state.watcher?.name ?? null;
    if (end !== null && !end.clean) this.note(state, "instance-ended", name, end.detail, now);
    else this.clear(state, "instance-ended", name);
    line({ instance: name, ended: end });
  }

  // The asks due, made outside the state's turn; only the cycle writes what it keeps of each
  // path and the seasons' events. An event list answered updates `seasons` in place.
  private async ask(
    s: Settings,
    seasons: Record<number, Event[]>,
    live: number[],
    cal: number,
    now: number,
    watching: boolean,
  ): Promise<{ answers: Answer[]; changed: Record<string, string> }> {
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
      await this.ctx.storage.put(`events/${year}`, seasons[year]);
    }
    await this.ctx.storage.put("kept", kept);
    return { answers, changed };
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

  private async launch(state: GrantState, s: Settings, kind: Kind, name: string): Promise<void> {
    const spec = {
      instance: kind === "watcher" ? s.watcherInstanceType : s.nightlyInstanceType,
      env: containerEnvOf(s, name),
      entrypoint: kind === "watcher" ? WATCHER_ENTRYPOINT : NIGHTLY_ENTRYPOINT,
    };
    await this.instance(name).launch({ name, kind, release: s.release, spec });
    line({ instance: name, started: kind, release: s.release });
  }

  private nextName(state: GrantState, s: Settings): string {
    state.serial += 1;
    return `watcher-${s.release.slice(0, 12)}-${state.serial}`;
  }

  private async keepWatcher(state: GrantState, s: Settings, watch: boolean, now: number): Promise<void> {
    const wanted = watch || Object.keys(state.pending.paths).length > 0 || state.pending.resync;
    if (state.watcher === null && wanted) {
      const name = this.nextName(state, s);
      await this.launch(state, s, "watcher", name);
      state.watcher = { name, release: s.release, ready: false };
      state.lease.designated = name;
      await this.save(state);
    }
    // A deploy: the instance in force runs an older release. Its successor starts beside it
    // (step 1) and the old one keeps the right meanwhile.
    if (state.watcher !== null && state.watcher.release !== s.release && state.old === null && wanted) {
      state.old = { ...state.watcher, stop_asked: false };
      const name = this.nextName(state, s);
      await this.launch(state, s, "watcher", name);
      state.watcher = { name, release: s.release, ready: false };
      await this.save(state);
    }
    if (state.watcher !== null && !state.watcher.ready) {
      const r = await this.instance(state.watcher.name).call("GET", "/ready");
      if (r.status === 200) {
        state.watcher.ready = true;
        line({ instance: state.watcher.name, ready: true });
      }
    }
    if (state.old !== null && state.watcher?.ready) {
      // Step 2: the new one is ready; the old one stops, finishing its writes. Step 3: the
      // right goes to the new one once the old one's has ended (`let_go`) or run out.
      if (!state.old.stop_asked) {
        const r = await this.instance(state.old.name).call("POST", "/stop");
        if (r.status === 200) state.old.stop_asked = true;
        else this.note(state, "stop-refused", state.old.name, `status ${r.status}: ${r.body.slice(0, 200)}`, now);
      }
      if (state.old?.stop_asked) {
        this.clear(state, "stop-refused", state.old.name);
        state.lease.designated = state.watcher.name;
      }
    }
    if (state.watcher?.ready && state.old === null) await this.deliver(state, now);
  }

  // Hands the pending changes and resynchronisation to the ready watcher.
  private async deliver(state: GrantState, now: number): Promise<void> {
    const w = state.watcher as Running;
    const paths = { ...state.pending.paths };
    if (Object.keys(paths).length > 0) {
      const r = await this.instance(w.name).call("POST", "/changed", { paths });
      if (r.status === 200) {
        for (const [p, d] of Object.entries(paths)) if (state.pending.paths[p] === d) delete state.pending.paths[p];
        this.clear(state, "changed-refused", w.name);
      } else this.note(state, "changed-refused", w.name, `status ${r.status}: ${r.body.slice(0, 200)}`, now);
    }
    if (state.pending.resync) {
      const r = await this.instance(w.name).call("POST", "/resync");
      if (r.status === 200) {
        state.pending.resync = false;
        this.clear(state, "resync-refused", w.name);
      } else this.note(state, "resync-refused", w.name, `status ${r.status}: ${r.body.slice(0, 200)}`, now);
    }
  }

  // The nightly pass at 03:00 Pacific: the running watcher first freezes the answers it
  // holds; on a night with no watcher running the pass reads what it froze when it stopped.
  private async nightly(state: GrantState, s: Settings, cal: number, now: number): Promise<void> {
    if (state.nightly.date === null) {
      // The grant's first cycle starts no pass: the first is at the next 03:00 Pacific.
      const p = pacific(cal);
      state.nightly.date = p.hour >= NIGHTLY_HOUR ? p.date : pacific(cal - DAY_MS).date;
      return;
    }
    const date = nightlyDue(cal, state.nightly.date);
    if (date === null || state.nightly.name !== null) return;
    const w = state.watcher;
    if (w !== null) {
      if (!w.ready) return;
      const r = await this.instance(w.name).call("POST", "/freeze");
      if (r.status !== 200) {
        this.note(state, "freeze-refused", w.name, `status ${r.status}: ${r.body.slice(0, 200)}`, now);
        return;
      }
      this.clear(state, "freeze-refused", w.name);
    }
    const name = `nightly-${date}`;
    await this.launch(state, s, "nightly", name);
    state.nightly = { date, name, frozen: w !== null };
    await this.save(state);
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
      nightly: state.nightly,
    };
    await this.env.PRIVATE.put(CALENDAR_KEY, JSON.stringify(body), { httpMetadata: { contentType: "application/json" } });
    // The source `starter`'s record, written when it changed (a note's `last` moves with
    // each occurrence, so a standing failure stays visible to the failure check).
    const record = JSON.stringify(recordOf(Object.values(state.record)));
    if (record !== (await this.ctx.storage.get<string>("record_written"))) {
      await this.env.PRIVATE.put(RECORD_KEY, record, { httpMetadata: { contentType: "application/json" } });
      await this.ctx.storage.put("record_written", record);
    }
  }

  // A request from a container (StarterEntrypoint), the instance it came from fixed by the
  // intercept's props.
  async fromContainer(instance: string, method: string, path: string, body: unknown): Promise<ContainerReply> {
    const s = settingsOf(this.env);
    if (method !== "POST") return { status: 405, body: { detail: "only POST" } };
    if (path === "/purge") {
      // The purge request runs outside the state's turn; its outcome is recorded in it.
      const r = await purge(body, s);
      if (r.status === 403 || r.status === 400) line({ purge_refused: r.detail, instance });
      if (r.status === 502 || r.status === 200) {
        await this.locked(async () => {
          const state = await this.load();
          if (r.status === 502) this.note(state, "purge-failed", "purge", r.detail, wall.now());
          else this.clear(state, "purge-failed", "purge");
          await this.save(state);
        });
      }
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
    if (w === null) return null;
    await this.instance(w.name).destroy("the rehearsal's deliberate restart");
    line({ instance: w.name, restart: "rehearsal" });
    return w.name;
  }

  async state(): Promise<GrantState> {
    return this.load();
  }
}

export type { InstanceState, Reply };
