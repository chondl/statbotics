// The container a watcher instance's Durable Object owns, behind the few calls the starter
// makes of it. In production it is the Durable Object's own `ctx.container` under the
// `durable_object` scheduling policy (Cloudflare's "Durable Object Container" API); the
// suite replaces `machines.of` with a fake, since the local runtime under test runs no
// container.
import type { Instance } from "./settings";

export type StartSpec = { instance: Instance; env: Record<string, string>; entrypoint: string[] };

export interface Machine {
  readonly running: boolean;
  // Outbound HTTP from the container to `host` goes to `target` (registered before start).
  intercept(host: string, target: Fetcher): Promise<void>;
  start(spec: StartSpec): void;
  // How long the container keeps running after its Durable Object goes quiet.
  keep(ms: number): Promise<void>;
  // An HTTP request to the container's port 8080.
  fetch(path: string, init?: RequestInit): Promise<Response>;
  // Settles when the container stops: resolves on a clean exit, rejects otherwise.
  monitor(): Promise<void>;
  // Stops the container at once, with no grace, as a host restart does: the rehearsal's
  // deliberate restart, a past-season run past its limit, and the stand-down (grant.ts).
  destroy(reason: string): Promise<void>;
}

// The image every container starts from: wrangler.toml's `[containers.images.watcher]`.
export const IMAGE = "watcher";
export const PORT = 8080;

export function containerMachine(ctx: DurableObjectState): Machine {
  const c = ctx.container;
  if (c === undefined) throw new Error("no container is configured for the watcher instance's Durable Object");
  return {
    get running() {
      return c.running;
    },
    intercept: (host, target) => c.interceptOutboundHttp(host, target),
    start: (spec) => {
      const image = c.images[IMAGE];
      if (image === undefined) throw new Error(`the container has no image named ${IMAGE}`);
      c.start({ image, instance: spec.instance, env: spec.env, entrypoint: spec.entrypoint, enableInternet: true });
    },
    keep: (ms) => c.setInactivityTimeout(ms),
    fetch: (path, init) => c.getTcpPort(PORT).fetch(`http://watcher${path}`, init),
    monitor: () => c.monitor(),
    destroy: (reason) => c.destroy(reason),
  };
}

export const machines = { of: (ctx: DurableObjectState): Machine => containerMachine(ctx) };
