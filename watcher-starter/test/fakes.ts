// The suite's fakes for what is outside the starter: TBA, Cloudflare's purge interface and
// the containers. TBA and the purge are answered by replacing the isolate's `fetch` (the
// grant runs in the suite's isolate); the containers by replacing `machines.of`. Time is
// the wall clock `wall`, which the suite moves.
import { env, listDurableObjectIds, reset, runInDurableObject } from "cloudflare:test";
import { vi } from "vitest";
import { wall } from "../src/clock";
import { machines, type Machine, type StartSpec } from "../src/machine";
import type { Grant } from "../src/grant";
import { settingsOf } from "../src/settings";
import { sha256Hex } from "../src/asking";
import productionContract from "../../backend/tests/data/watcher_production_contract.json";

export const TBA = "https://tba.test/api/v3/";
// TBA's own address, which a production starter asks (the fake answers it as it answers TBA).
export const TBA_OWN = "https://www.thebluealliance.com/api/v3/";
export const PURGE = "https://api.cloudflare.com/client/v4/zones/zone-for-tests/purge_cache";
export const DATA = "https://data-matchday-statbotics.popcornpenguins.com";

// A size of ship.env (`2x6144x8000`: processors, memory in MiB, disk in MB) as the deploy gives
// it to the starter, {"vcpu", "memoryMib", "diskMb"} as JSON.
export function sizeOf(size: string): string {
  const [vcpu, memoryMib, diskMb] = size.split("x").map(Number);
  return JSON.stringify({ vcpu, memoryMib, diskMb });
}

// A production starter's settings as the production deploy gives them
// (backend/tests/data/watcher_production_contract.json, `ship_env` and `starter_settings`): TBA's
// own address, production's data address, the season 2027, both sizes from ship.env, and no
// setting of the rehearsal's, none of which is passed to a container.
export const PRODUCTION: Partial<Cloudflare.Env> = {
  CURRENT_SEASON: "2027",
  TBA_URL: TBA_OWN,
  DATA_ADDRESS: "data-statbotics.popcornpenguins.com",
  WATCHER_INSTANCE_TYPE: sizeOf(productionContract.ship_env.WATCHER_SIZE),
  NIGHTLY_INSTANCE_TYPE: sizeOf(productionContract.ship_env.NIGHTLY_SIZE),
  WATCHER_SETTING_NAMES: "TBA_AUTH_KEY",
  WITHOUT_PLAY: undefined,
  STARTER_REHEARSAL_TOKEN: undefined,
};

// The grant reads its own settings (`this.env`) for a container's request: a test of another
// starter than the suite's gives the grant those settings, and `null` gives back the suite's.
export async function grantSettings(settings: Partial<Cloudflare.Env> | null): Promise<void> {
  await runInDurableObject(grant(), (g: unknown) => {
    (g as { env: Cloudflare.Env }).env = settings === null ? env : { ...env, ...settings };
  });
}

// An entry of the request list (backend/tests/data/watcher_requests_contract.json), a
// past-season run unless `fields` say otherwise.
export function request(fields: Record<string, unknown>): Record<string, unknown> {
  return { id: crypto.randomUUID(), kind: "past-season", year: null, close: false, rows_only: false, by: "make reprocess-year", at: "2026-06-10T18:00:00Z", ...fields };
}

// The request list as the rig writes it, in the suite's private bucket.
export async function putRequests(requests: Record<string, unknown>[]): Promise<void> {
  await env.PRIVATE.put("watcher/requests.json", JSON.stringify({ schema: 1, requests }));
}

export async function storedRequests(): Promise<unknown> {
  const o = await env.PRIVATE.get("watcher/requests.json");
  return o === null ? null : o.json();
}

// A request from a container to the grant, as the intercept hands it on (the instance fixed),
// for an instance the test has no container of.
export async function fromInstance(instance: string, path: string, body: unknown): Promise<{ status: number; body: unknown }> {
  return runInDurableObject(grant(), (g: Grant) => g.fromContainer(instance, "POST", path, body));
}

export function at(iso: string): void {
  const ms = Date.parse(iso);
  wall.now = () => ms;
}

export function advance(ms: number): void {
  const t = wall.now() + ms;
  wall.now = () => t;
}

// A fake TBA: each path's body and ETag, set by the test; every ask recorded.
export class FakeTba {
  bodies = new Map<string, { body: string; etag: string }>();
  statuses = new Map<string, number>();
  asked: { path: string; ifNoneMatch: string | null; key: string | null }[] = [];

  set(path: string, value: unknown, etag = `"${path}-${JSON.stringify(value).length}"`): void {
    this.bodies.set(path, { body: JSON.stringify(value), etag });
  }

  answer(path: string, headers: Headers): Response {
    const ifNoneMatch = headers.get("if-none-match");
    this.asked.push({ path, ifNoneMatch, key: headers.get("x-tba-auth-key") });
    const status = this.statuses.get(path);
    if (status !== undefined) return new Response("{}", { status });
    const b = this.bodies.get(path);
    if (b === undefined) return new Response('{"Errors": ["not found"]}', { status: 404 });
    if (ifNoneMatch === b.etag) return new Response(null, { status: 304, headers: { etag: b.etag } });
    return new Response(b.body, { status: 200, headers: { etag: b.etag, "content-type": "application/json" } });
  }

  paths(): string[] {
    return this.asked.map((a) => a.path);
  }
}

// A fake purge interface: every request kept; answers success unless told otherwise.
export class FakePurge {
  requests: { auth: string | null; files: string[] }[] = [];
  answer: { status: number; body: unknown } = { status: 200, body: { success: true, errors: [] } };
}

export function fakeOutside(tba: FakeTba, purge: FakePurge): void {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    for (const prefix of [TBA, TBA_OWN]) if (req.url.startsWith(prefix)) return tba.answer(req.url.slice(prefix.length), req.headers);
    if (req.url === PURGE && req.method === "POST") {
      const body = (await req.json()) as { files: string[] };
      purge.requests.push({ auth: req.headers.get("authorization"), files: body.files });
      return new Response(JSON.stringify(purge.answer.body), { status: purge.answer.status });
    }
    throw new Error(`the suite's fakes do not answer ${req.method} ${req.url}`);
  });
}

// A fake container: started with a spec, answering the watcher's calls as the test sets.
export class FakeMachine implements Machine {
  running = false;
  spec: StartSpec | null = null;
  intercepts = new Map<string, Fetcher>();
  calls: { path: string; method: string; body: unknown }[] = [];
  // Each call's status by `${method} ${path}`, or by path for every method; its body by
  // `${method} ${path}` (`{}` when none is set).
  answers = new Map<string, number>();
  bodies = new Map<string, unknown>();
  private stop: ((clean: boolean) => void) | null = null;

  async intercept(host: string, target: Fetcher): Promise<void> {
    this.intercepts.set(host, target);
  }

  // Faults the test sets for the next starts: a start refused before the container runs,
  // and a start cut after it began (its keep fails), as an eviction mid-start would.
  static refuseStarts = 0;
  static cutStarts = 0;
  starts = 0;

  start(spec: StartSpec): void {
    if (this.running) throw new Error("already running");
    if (FakeMachine.refuseStarts > 0) {
      FakeMachine.refuseStarts -= 1;
      throw new Error("the container could not start");
    }
    this.running = true;
    this.starts += 1;
    this.spec = spec;
  }

  async keep(): Promise<void> {
    if (FakeMachine.cutStarts > 0) {
      FakeMachine.cutStarts -= 1;
      throw new Error("the start was cut");
    }
  }

  async fetch(path: string, init?: RequestInit): Promise<Response> {
    if (!this.running) throw new Error("container not running");
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    const method = init?.method ?? "GET";
    this.calls.push({ path, method, body });
    const status = this.answers.get(`${method} ${path}`) ?? this.answers.get(path);
    if (status === undefined) throw new Error("connection refused");
    return new Response(JSON.stringify(this.bodies.get(`${method} ${path}`) ?? this.defaultBody(method, path)), { status });
  }

  // The body a call answers when the test set none: a ready watcher's (the contract's
  // `grant_to_container`) holding no season the window close reads; a freeze asked answered
  // as asked, and read back as done at once (a watcher whose freeze is quick: the contract's
  // `freeze` states); `{}` for every other call.
  defaultBody(method: string, path: string): unknown {
    if (method === "GET" && path === "/ready") return { ready: true, live_years: [] };
    if (path === "/freeze") {
      const asked = this.calls.filter((c) => c.method === "POST" && c.path === "/freeze").at(-1);
      const night = (asked?.body as { night?: string } | null)?.night ?? null;
      if (method === "POST") return { night, state: "asked" };
      return night === null ? { night: null, state: "none" } : { night, state: "frozen", written: [], freeze_s: 0.1 };
    }
    return {};
  }

  monitor(): Promise<void> {
    return new Promise((resolve, reject) => {
      this.stop = (clean) => (clean ? resolve() : reject(new Error("exit code 1")));
    });
  }

  async destroy(): Promise<void> {
    this.exit(false);
  }

  // The container's process ends (cleanly, or as on a host restart with `clean` false).
  exit(clean = true): void {
    this.running = false;
    this.stop?.(clean);
  }

  calledPaths(): string[] {
    return this.calls.map((c) => c.path);
  }

  // A request from the container to the grant at starter.internal.
  async toStarter(path: string, body: unknown): Promise<Response> {
    const target = this.intercepts.get("starter.internal");
    if (target === undefined) throw new Error("no intercept for starter.internal");
    return target.fetch(`http://starter.internal${path}`, { method: "POST", body: JSON.stringify(body) });
  }
}

// One fake machine per instance name, made as the instance's Durable Object first asks.
export class Machines {
  byName = new Map<string, FakeMachine>();
  private byId = new Map<string, FakeMachine>();

  install(): void {
    machines.of = (ctx: DurableObjectState) => {
      const id = ctx.id.toString();
      let m = this.byId.get(id);
      if (m === undefined) {
        m = new FakeMachine();
        this.byId.set(id, m);
      }
      return m;
    };
  }

  // The machine of the instance named `name` (after the grant started it).
  of(name: string): FakeMachine {
    const m = this.byId.get(env.INSTANCE.idFromName(name).toString());
    if (m === undefined) throw new Error(`no machine for ${name}`);
    return m;
  }

  names(): string[] {
    return [...this.byId.keys()];
  }

  // A request from the container of `name` to the grant at starter.internal, made inside the
  // instance's Durable Object, whose intercept it goes through.
  async toStarter(name: string, path: string, body: unknown): Promise<{ status: number; body: Record<string, unknown> }> {
    const m = this.of(name);
    return runInDurableObject(env.INSTANCE.get(env.INSTANCE.idFromName(name)), async () => {
      const res = await m.toStarter(path, body);
      return { status: res.status, body: (await res.json()) as Record<string, unknown> };
    });
  }

  // The container of `name` stops, inside its own Durable Object (as a real container's
  // monitor settles there), and the instance's report to the grant runs.
  async exit(name: string, clean = true): Promise<void> {
    const m = this.of(name);
    await runInDurableObject(env.INSTANCE.get(env.INSTANCE.idFromName(name)), async () => {
      m.exit(clean);
      await settle();
    });
  }
}

// A fresh start for each test: every Durable Object's memory and every stored value gone.
export async function fresh(): Promise<void> {
  await reset();
  // The local runtime's reset leaves a Durable Object's storage while it is still in memory,
  // so each object's storage is emptied from inside it.
  for (const ns of [env.GRANT, env.INSTANCE] as unknown as DurableObjectNamespace[]) {
    for (const id of await listDurableObjectIds(ns)) {
      await runInDurableObject(ns.get(id), async (_o: unknown, state: DurableObjectState) => {
        await state.storage.deleteAlarm();
        await state.storage.deleteAll();
      });
    }
  }
}

export function grant() {
  return env.GRANT.get(env.GRANT.idFromName("grant"));
}

// One cycle of the grant, as its alarm runs it, at the suite's clock.
export async function cycle(settings: Partial<Cloudflare.Env> = {}): Promise<void> {
  await runInDurableObject(grant(), async (g: Grant) => {
    await g.cycle(settingsOf({ ...env, ...settings }));
  });
}

// Gives the grant what it would hold after asking every path TBA answers now, long ago: the
// season's events and each path's digest and ETag, so that the next cycle sees only what
// changes after this call.
export async function seen(tba: FakeTba, year: number): Promise<void> {
  const kept: Record<string, { asked_ms: number; etag: string | null; digest: string | null }> = {};
  for (const [path, b] of tba.bodies) {
    kept[path] = { asked_ms: 0, etag: b.etag, digest: await sha256Hex(new TextEncoder().encode(b.body).buffer as ArrayBuffer) };
  }
  const events = JSON.parse((tba.bodies.get(`events/${year}`) as { body: string }).body);
  await runInDurableObject(grant(), async (_g: Grant, state: DurableObjectState) => {
    await state.storage.put("kept", kept);
    await state.storage.put(`events/${year}`, events.map((e: { key: string; start_date: string; end_date: string }) => ({ key: e.key, start_date: e.start_date, end_date: e.end_date })));
  });
}

export function event(key: string, start: string, end: string) {
  return { key, start_date: start, end_date: end, name: key };
}

// Lets the instances' monitors settle (their `then` runs on the next turns).
export async function settle(): Promise<void> {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
}
