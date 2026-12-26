// The starter (the watcher design, "Terms" and "Where it runs"): a Worker with two kinds of
// Durable Object, the grant and one per watcher instance. It answers no public request but
// the deploy's arm (`POST /arm`, on every starter, with a bearer token derived from the deploy
// token) and the conductor's three controls, on the rehearsal's starter only.
// The arm sets the grant's alarm at deploy; the cron arms it every minute when none is set (a
// backstop: the alarm re-arms itself); containers reach the grant at `starter.internal`
// through StarterEntrypoint.
import { WorkerEntrypoint } from "cloudflare:workers";
import type { ContainerReply } from "./grant";
import { STARTER_HOST } from "./instance";
import { settingsOf, type Env } from "./settings";

export { Grant } from "./grant";
export { WatcherInstance } from "./instance";

export function grantOf(env: Env) {
  return env.GRANT.get(env.GRANT.idFromName("grant"));
}

// Requests from one container, fixed to its instance by the intercept's props: a body's
// `instance` that is not that instance is refused, so no container acts as another.
export class StarterEntrypoint extends WorkerEntrypoint<Env, { instance: string }> {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const instance = this.ctx.props.instance;
    const answer = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
    if (url.hostname !== STARTER_HOST) return answer(403, { detail: `not ${STARTER_HOST}` });
    const text = await request.text();
    let body: unknown = null;
    if (text !== "") {
      try {
        body = JSON.parse(text);
      } catch {
        return answer(400, { detail: "body is not JSON" });
      }
    }
    if (url.pathname === "/lease" || url.pathname === "/lease/renew") {
      const claimed = (body as { instance?: unknown } | null)?.instance;
      if (claimed !== instance) return answer(403, { detail: `the request names instance ${String(claimed)}, not its own` });
    }
    const reply = (await grantOf(this.env).fromContainer(instance, request.method, url.pathname, body)) as ContainerReply;
    return answer(reply.status, reply.body);
  }
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

async function digest(text: string): Promise<ArrayBuffer> {
  return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
}

// The bearer token compared in constant time with the rehearsal token.
async function authorised(request: Request, token: string): Promise<boolean> {
  const given = request.headers.get("authorization");
  if (given === null) return false;
  const [a, b] = await Promise.all([digest(given), digest(`Bearer ${token}`)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

// The conductor's controls, on the rehearsal's starter only, each with the rehearsal token:
// `stop` and `start` at the stopped stretch's edges (the evidence rule 6 needs, answered by
// the grant's own calendar) and `restart`, the deliberate restart of rule 7.
export const REHEARSAL_PATHS = ["/rehearsal/stop", "/rehearsal/start", "/rehearsal/restart"];

// The arm at deploy (backend/tests/data/watcher_production_contract.json, `resources.starter.arm`):
// every starter deploy asks it once its secrets are set, so the grant's first alarm does not
// wait for the cron (seen 8.0 and 9.5 minutes after a deploy). Its bearer token is derived from
// the starter's name (the first label of the address it is asked at, its script's name) and the
// deploy token the starter holds as PURGE_TOKEN, so the deploy needs no new credential, never
// sends the token itself, and the rehearsal's starter and production's never take each other's;
// arming is all it can do.
export const ARM_PATH = "/arm";
const ARM_PREFIX = "statbotics-starter-arm:";

export async function armToken(deployToken: string, starter: string): Promise<string> {
  const bytes = new Uint8Array(await digest(`${ARM_PREFIX}${starter}:${deployToken}`));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export default {
  // The arm, on every starter; the rehearsal's three controls; every other request, and the
  // controls at a production starter, is 404.
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === ARM_PATH && request.method === "POST") {
      const starter = url.hostname.split(".")[0];
      if (!(await authorised(request, await armToken(settingsOf(env).purgeToken, starter)))) return json(401, { detail: "Not authenticated" });
      return json(200, { armed: await grantOf(env).ensure() });
    }
    const token = settingsOf(env).rehearsalToken;
    if (token === null || !REHEARSAL_PATHS.includes(url.pathname) || request.method !== "POST") {
      return json(404, { detail: "Not Found" });
    }
    if (!(await authorised(request, token))) return json(401, { detail: "Not authenticated" });
    if (url.pathname === "/rehearsal/restart") {
      const stopped = await grantOf(env).restart();
      return stopped === null ? json(409, { detail: "no watcher is running" }) : json(200, { stopped });
    }
    const reply = (await grantOf(env).rehearsalControl(url.pathname === "/rehearsal/stop" ? "stop" : "start")) as {
      status: number;
      body: Record<string, unknown>;
    };
    return json(reply.status, reply.body);
  },
  async scheduled(_controller: ScheduledController, env: Env): Promise<void> {
    await grantOf(env).ensure();
  },
} satisfies ExportedHandler<Env>;
