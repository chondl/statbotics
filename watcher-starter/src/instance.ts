// One watcher instance's Durable Object (details, "Where it runs"): it owns one container,
// since a container is reachable only through its own Durable Object, so a handover needs
// two. The grant names each instance (`watcher-{release}-{n}`, `nightly-{date}`,
// `past-{year}-{serial}`), starts it,
// asks it for its state at each alarm (which keeps it awake), and calls the container's
// port through it. When the container stops, the instance tells the grant.
import { DurableObject } from "cloudflare:workers";
import { machines, type Machine, type StartSpec } from "./machine";
import type { Env } from "./settings";
import { wall } from "./clock";

// The host the container reaches the grant at (interceptOutboundHttp).
export const STARTER_HOST = "starter.internal";
// How long a container keeps running once its Durable Object goes quiet. The grant asks
// every instance for its state each cycle, so a running instance is never quiet that long.
export const KEEP_MS = 10 * 60 * 1000;
// The longest the grant waits for a container's answer to one call.
export const CALL_MS = 10_000;

export type Kind = "watcher" | "nightly" | "past";
export type Launch = { name: string; kind: Kind; release: string; spec: StartSpec };
export type Ended = { at_ms: number; clean: boolean; detail: string };
export type InstanceState = { name: string; kind: Kind; release: string; started_ms: number; ended: Ended | null };
export type Reply = { status: number; body: string };

export class WatcherInstance extends DurableObject<Env> {
  private machineOf(): Machine {
    return machines.of(this.ctx);
  }

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    // A monitor does not survive the object's restart: watch a running container again.
    ctx.blockConcurrencyWhile(async () => {
      const state = await ctx.storage.get<InstanceState>("state");
      if (state !== undefined && state.ended === null && this.machineOf().running) this.watch(state.name);
    });
  }

  // The container's end, recorded once (a second monitor of the same container, after the
  // object restarted, finds it recorded) and told to the grant.
  private watch(name: string): void {
    const settle = async (clean: boolean, detail: string) => {
      const state = (await this.ctx.storage.get<InstanceState>("state")) as InstanceState;
      if (state.ended !== null) return;
      state.ended = { at_ms: wall.now(), clean, detail };
      await this.ctx.storage.put("state", state);
      await this.env.GRANT.get(this.env.GRANT.idFromName("grant")).instanceEnded(name, state.ended);
    };
    this.ctx.waitUntil(
      this.machineOf()
        .monitor()
        .then(
          () => settle(true, "exited"),
          (err: unknown) => settle(false, String(err)),
        ),
    );
  }

  // Starts the instance's container. Its container already running (a start the grant asked
  // before and did not see end: the object is this name's alone) is that start, done: its
  // state is kept and its end watched, and nothing is started twice.
  async launch(l: Launch): Promise<InstanceState> {
    const m = this.machineOf();
    if (m.running) {
      const held = await this.ctx.storage.get<InstanceState>("state");
      if (held !== undefined && held.ended === null) return held;
      const state: InstanceState = { name: l.name, kind: l.kind, release: l.release, started_ms: wall.now(), ended: null };
      await this.ctx.storage.put("state", state);
      this.watch(l.name);
      return state;
    }
    const target = (this.ctx.exports as unknown as { StarterEntrypoint: (o: { props: { instance: string } }) => Fetcher })
      .StarterEntrypoint({ props: { instance: l.name } });
    await m.intercept(STARTER_HOST, target);
    m.start(l.spec);
    await m.keep(KEEP_MS);
    const state: InstanceState = { name: l.name, kind: l.kind, release: l.release, started_ms: wall.now(), ended: null };
    await this.ctx.storage.put("state", state);
    this.watch(l.name);
    return state;
  }

  // The instance's state; a container found stopped with no end recorded (a host restart
  // the monitor did not see) is recorded as ended here.
  async status(): Promise<InstanceState | null> {
    const state = await this.ctx.storage.get<InstanceState>("state");
    if (state === undefined) return null;
    if (state.ended === null && !this.machineOf().running) {
      state.ended = { at_ms: wall.now(), clean: false, detail: "the container was found stopped" };
      await this.ctx.storage.put("state", state);
    }
    return state;
  }

  // Stops the container at once (the rehearsal's deliberate restart, a past-season run past its
  // limit, the stand-down); its monitor reports the end to the grant as it would a host
  // restart's.
  async destroy(reason: string): Promise<void> {
    await this.machineOf().destroy(reason);
  }

  // A request to the container's port. No answer (the container not yet listening, or gone)
  // is status 0 with the error, which the grant reads as "not yet".
  async call(method: "GET" | "POST", path: string, body?: unknown): Promise<Reply> {
    // The grant calls in its state's turn, so a container that does not answer must not hold
    // it: past CALL_MS the call is "no answer".
    const init: RequestInit = { method, signal: AbortSignal.timeout(CALL_MS) };
    if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers = { "content-type": "application/json" };
    }
    let res: Response;
    try {
      res = await this.machineOf().fetch(path, init);
    } catch (err) {
      return { status: 0, body: String(err) };
    }
    return { status: res.status, body: await res.text() };
  }
}
