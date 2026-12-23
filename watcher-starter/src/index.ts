// The starter (the watcher design, "Terms" and "Where it runs"): a Worker with two kinds of
// Durable Object, the grant and one per watcher instance. It answers no public request but
// the rehearsal's restart, on the rehearsal's starter only.
// Its cron arms the grant's alarm (a backstop: the alarm re-arms itself); containers reach
// the grant at `starter.internal` through StarterEntrypoint.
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

export default {
  // One path, on the rehearsal's starter only: `POST /rehearsal/restart`, the conductor's
  // deliberate restart (the watcher design's rehearsal rule 7), with the rehearsal token.
  // Every other request, and this one at a production starter, is 404.
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const token = settingsOf(env).rehearsalToken;
    if (token === null || url.pathname !== "/rehearsal/restart" || request.method !== "POST") {
      return json(404, { detail: "Not Found" });
    }
    if (!(await authorised(request, token))) return json(401, { detail: "Not authenticated" });
    const stopped = await grantOf(env).restart();
    return stopped === null ? json(409, { detail: "no watcher is running" }) : json(200, { stopped });
  },
  async scheduled(_controller: ScheduledController, env: Env): Promise<void> {
    await grantOf(env).ensure();
  },
} satisfies ExportedHandler<Env>;
