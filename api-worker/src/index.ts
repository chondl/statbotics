// The API Worker's entry: the fetch and scheduled handlers (interfaces, section 7).
//
// A path under /_row-store/ is the publish protocol (publish.ts); any other is a public
// route (routes.ts), passed through phase 2's two observers: the limits (limits/, which
// with `LIMITS_ACT` 0 only log) and the copy comparison (copy/, for a copy a proxy sent).
// Every answer carries `access-control-allow-origin: *` and the release, and one request
// line. A request that raises is a 500 with the server's body and one Sentry error, as the
// server's route errors are.
import * as copy from "./copy";
import { admit } from "./limits";
import * as lines from "./lines";
import type { Observer } from "./lines";
import { handlePublish, switchOn } from "./publish";
import { PROBE_LOOKUP } from "./queries";
import { familyOf, json, route, SERVER_ERROR } from "./routes";
import type { Answered } from "./routes";
import { percentDecode } from "./params";
import { rowStore } from "./row_store";
import { SORT_VALUES_PATH, sortValues } from "./sort_values";
import type { Env } from "./types";

export { RowStore } from "./row_store";
export { ClientQueue } from "./limits";

// The hours (UTC) of the idle probe: gaps of 1, 2, 4, 8 and 9 hours between them.
export const IDLE_PROBE_HOURS: ReadonlySet<number> = new Set([0, 1, 3, 7, 15]);

// An answer with what the limits' queue added to it (null when it did not wait on it).
type Made = Answered & { queueMs: number | null };

const COPY_SINK: copy.CopySink = {
  line: (message, attributes) => lines.copyLine(message, attributes),
  flush: (ctx) => lines.flush(ctx),
};

function coloOf(request: Request): string {
  const cf = request.cf as { colo?: unknown } | undefined;
  return typeof cf?.colo === "string" ? cf.colo : "none";
}

function familyFor(url: URL): string {
  if (url.pathname.startsWith("/_row-store/")) return "row_store";
  if (url.pathname === SORT_VALUES_PATH) return "compare";
  return familyOf(percentDecode(url.pathname));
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

// The server's route error: a request that raises is a 500 and one Sentry error per route
// family and cause.
async function orServerError(url: URL, path: string, work: () => Promise<Made>): Promise<Made> {
  try {
    return await work();
  } catch (err) {
    const family = familyFor(url);
    lines.error(err, { path, family });
    return { response: json(500, SERVER_ERROR), family, cached: false, storeMs: null, timing: null, queueMs: null };
  }
}

/**
 * The one boundary of phase 2's observers (the design's "How it is built and rolled out",
 * phase 2: "a fault in it must not reach the client's answer"; allowed-fallbacks, kept).
 * A failure inside the copy comparison or the limits is counted (`observe_failed` on the
 * summary lines) and is a Sentry error through `lines.observeFailed`; the request is
 * answered as if the observer were not there, and `undefined` says so to the caller.
 */
async function observed<T>(what: Observer, path: string, work: () => Promise<T>): Promise<T | undefined> {
  try {
    return await work();
  } catch (err) {
    lines.observeFailed(err, { path, what });
    return undefined;
  }
}

// A public route's answer through the copy comparison: a copy (a request with the copy
// token) is answered as any request and compared with the server's in the background. The
// route's own failure is the server's 500 inside `answer`, never the comparison's.
async function answeredAndCompared(request: Request, env: Env, ctx: ExecutionContext, url: URL, path: string): Promise<Made> {
  const held: { made: Made | null } = { made: null };
  const answerMade = async (): Promise<Made> => {
    const made = await orServerError(url, path, async () => ({ ...(await answered(request, env, ctx)), queueMs: null }));
    held.made = made;
    return made;
  };
  const answer = async (): Promise<Response> => (await answerMade()).response;
  // The comparison runs in waitUntil; a failure there is the observer's too.
  const watched: copy.Background = {
    waitUntil: (p: Promise<unknown>) => ctx.waitUntil(observed("copy", path, () => p)),
  };
  const response = await observed("copy", path, () => copy.answerWithCopy(request, env, watched, answer, COPY_SINK));
  if (response !== undefined) {
    if (held.made === null) {
      // Refused before any answer was made: a copy with an invalid token (401).
      return { response, family: familyFor(url), cached: false, storeMs: null, timing: null, queueMs: null };
    }
    return { ...held.made, response };
  }
  // The comparison failed before it asked for the answer (a copy that names no server
  // status, SHA-256 or address): the request is answered as any request.
  if (held.made === null) return answerMade();
  // copy.answerWithCopy reads the answer's body and raises nothing after it.
  throw new Error("the copy comparison failed after the answer's body was read");
}

// A public route's answer through the limits. With `LIMITS_ACT` 0 the request is admitted
// to its client's queue beside its answer, never before it, and leaves once the answer is
// made: the queue counts what would have waited or been refused, and its failure or delay
// cannot reach the answer. With 1 (phase 3 on, by the owner's word) the request waits its
// turn or is refused 429.
async function answeredUnderLimits(request: Request, env: Env, ctx: ExecutionContext, url: URL, path: string): Promise<Made> {
  if (switchOn(env.LIMITS_ACT, "LIMITS_ACT")) {
    const admission = await admit(request, env, ctx);
    if (admission.response !== null) {
      return {
        response: admission.response,
        family: familyFor(url),
        cached: false,
        storeMs: null,
        timing: null,
        queueMs: admission.queueMs,
      };
    }
    // The request leaves its queue however its answer ends, a raised one included.
    try {
      const made = await answeredAndCompared(request, env, ctx, url, path);
      return { ...made, queueMs: admission.queueMs };
    } finally {
      void admission.done();
    }
  }
  let answerMade!: () => void;
  const made = new Promise<void>((resolve) => {
    answerMade = resolve;
  });
  ctx.waitUntil(
    observed("limits", path, async () => {
      const admission = await admit(request, env, ctx);
      await made;
      await admission.done();
    }),
  );
  try {
    return await answeredAndCompared(request, env, ctx, url, path);
  } finally {
    answerMade();
  }
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const started = performance.now();
    const url = new URL(request.url);
    const path = `${url.pathname}${url.search}`;
    const got = await orServerError(url, path, async () =>
      url.pathname.startsWith("/_row-store/")
        ? { ...(await answered(request, env, ctx)), queueMs: null }
        : answeredUnderLimits(request, env, ctx, url, path),
    );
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
      queueMs: got.queueMs,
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
