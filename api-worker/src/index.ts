// The API Worker's entry: the fetch and scheduled handlers (interfaces, section 7).
//
// A path under /_row-store/ is the publish protocol (publish.ts); any other is a public
// route (routes.ts). Every answer carries `access-control-allow-origin: *` and the
// release, and one request line. A request that raises is a 500 with the server's body
// and one Sentry error, as the server's route errors are.
import * as lines from "./lines";
import { handlePublish, switchOn } from "./publish";
import { PROBE_LOOKUP } from "./queries";
import { familyOf, json, route, SERVER_ERROR } from "./routes";
import type { Answered } from "./routes";
import { percentDecode } from "./params";
import { rowStore } from "./row_store";
import { SORT_VALUES_PATH, sortValues } from "./sort_values";
import type { Env } from "./types";

export { RowStore } from "./row_store";

// The hours (UTC) of the idle probe: gaps of 1, 2, 4, 8 and 9 hours between them.
export const IDLE_PROBE_HOURS: ReadonlySet<number> = new Set([0, 1, 3, 7, 15]);

function coloOf(request: Request): string {
  const cf = request.cf as { colo?: unknown } | undefined;
  return typeof cf?.colo === "string" ? cf.colo : "none";
}

async function answered(request: Request, env: Env, ctx: ExecutionContext): Promise<Answered> {
  const url = new URL(request.url);
  if (url.pathname.startsWith("/_row-store/")) {
    const response = await handlePublish(request, env, ctx);
    return { response, family: "row_store", cached: false, storeMs: null, timing: null };
  }
  if (url.pathname === SORT_VALUES_PATH) {
    const response = await sortValues(request, env);
    return { response, family: "compare", cached: false, storeMs: null, timing: null };
  }
  return route(request, env, ctx);
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const started = performance.now();
    const url = new URL(request.url);
    const path = `${url.pathname}${url.search}`;
    let got: Answered;
    try {
      got = await answered(request, env, ctx);
    } catch (err) {
      // The server's route error: a 500 and one Sentry error per route family and cause.
      const family = url.pathname.startsWith("/_row-store/")
        ? "row_store"
        : url.pathname === SORT_VALUES_PATH
          ? "compare"
          : familyOf(percentDecode(url.pathname));
      lines.error(err, { path, family });
      got = { response: json(500, SERVER_ERROR), family, cached: false, storeMs: null, timing: null };
    }
    const response = new Response(got.response.body, got.response);
    // A preflight answer names the origin, as the server's CORS middleware does.
    if (!response.headers.has("access-control-allow-origin")) response.headers.set("access-control-allow-origin", "*");
    if (request.headers.has("origin")) response.headers.set("access-control-allow-credentials", "true");
    response.headers.set("x-statbotics-release", env.RELEASE_COMMIT);
    lines.request({
      path,
      family: got.family,
      status: response.status,
      durationMs: performance.now() - started,
      storeMs: got.storeMs,
      cached: got.cached,
      colo: coloOf(request),
      timing: got.timing,
    });
    lines.flush(ctx);
    return response;
  },

  async scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    if (!switchOn(env.IDLE_PROBE, "IDLE_PROBE")) return;
    const hourUtc = new Date(controller.scheduledTime).getUTCHours();
    if (!IDLE_PROBE_HOURS.has(hourUtc)) return;
    const started = performance.now();
    const got = await rowStore(env, "main").read({ route: PROBE_LOOKUP, params: {} });
    lines.idleProbe({ hourUtc, readMs: performance.now() - started, timing: got.timing, colo: "none" });
    lines.flush(ctx);
  },
} satisfies ExportedHandler<Env>;
