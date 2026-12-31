// The API Worker's entry: the fetch handler (interfaces, section 7).
//
// At the test address a path under /_row-store/ is the publish protocol (publish.ts) and
// `/_compare/sort-values` the sort values read; at the API addresses (a request with the
// copy token: a copy, a forwarded request) both are the server's 404 (interfaces 16.3). Any
// other path is a public one (routes.ts), `/info` and the failure check answered from the
// private bucket (failure_check/) at every address, passed through phase 2's two observers: the limits
// (limits/, which with `LIMITS_ACT` 0 only log) and the copy comparison (copy/, for a copy a
// proxy sent). Every answer carries the server's headers for the request (its CORS headers
// included), the release, and one request line; the row store's timing headers only at the
// test address. A request that raises is a 500 with the server's body and one Sentry error,
// as the server's route errors are.
import * as copy from "./copy";
import { answerPath as answerFailurePath, PATHS as FAILURE_CHECK_PATHS } from "./failure_check";
import { admit, clientOf, realClock } from "./limits";
import type { Latency, Named, QueueFacts } from "./limits";
import * as lines from "./lines";
import { storeWaitMs } from "./latency";
import type { Observer } from "./lines";
import { handlePublish, switchOn } from "./publish";
import { familyOf, isPreflight, json, publicPathname, route, SERVER_ERROR } from "./routes";
// (`/info` and the failure check: answered by ./failure_check, no longer passed through.)
import type { Answered } from "./routes";
import { percentDecode } from "./params";
import { carriesCopyToken, requestClass } from "./request_class";
import { SORT_VALUES_PATH, sortValues } from "./sort_values";
import { retriesOf } from "./store_read";
import type { Env } from "./types";

export { RowStore } from "./row_store";
export { ClientQueue } from "./limits";

// An answer with what the limits' queue added to it (null when it did not wait on it), and the
// queue's account of that time when its object gave one.
type Made = Answered & { queueMs: number | null; queue?: QueueFacts | null };

const COPY_SINK: copy.CopySink = {
  line: (message, attributes) => lines.copyLine(message, attributes),
  flush: (ctx) => lines.flush(ctx),
};

const ROW_STORE_HEADERS = ["x-row-store-rows-read", "x-row-store-age-ms", "x-row-store-idle-ms"];

// The address the client asked: the API address a forwarded request or a copy carries
// (only a request with the copy token is believed), else the request's own host.
function askedHost(request: Request, url: URL, trusted: boolean): string {
  const carried = trusted ? request.headers.get("x-statbotics-address") : null;
  return carried === null || carried === "" ? url.host : carried;
}

/**
 * The headers the server's CORS middleware adds to an answer that is not a preflight
 * (`CORSMiddleware(allow_origins=["*"], allow_credentials=True, …)`): none without an
 * `Origin`; with one, any origin and credentials, the origin itself with `vary: Origin`
 * when the request carries a cookie. A 500 carries none: the server answers a request that
 * raises from its exception handler, outside the middleware
 * (backend/tests/data/cors_vectors.json).
 */
function withCors(request: Request, response: Response): void {
  const origin = request.headers.get("origin");
  if (origin === null || isPreflight(request) || response.status === 500) return;
  response.headers.set("access-control-allow-origin", "*");
  response.headers.set("access-control-allow-credentials", "true");
  if (request.headers.has("cookie")) {
    response.headers.set("access-control-allow-origin", origin);
    const vary = response.headers.get("vary");
    response.headers.set("vary", vary === null ? "Origin" : `${vary}, Origin`);
  }
}

function coloOf(request: Request): string {
  const cf = request.cf as { colo?: unknown } | undefined;
  return typeof cf?.colo === "string" ? cf.colo : "none";
}

// Where a request was asked, as the request's handling needs it (interfaces 16.3).
type Where = {
  // At the test address (not a copy, a forwarded request or a test-forwarded one): the
  // publish protocol, the sort values read and the row store's timing headers are there.
  atTest: boolean;
  // The address the client asked, which a slash redirect names.
  host: string;
};

function familyFor(url: URL, where: Where): string {
  if (where.atTest && url.pathname.startsWith("/_row-store/")) return "row_store";
  if (where.atTest && url.pathname === SORT_VALUES_PATH) return "compare";
  return familyOf(percentDecode(publicPathname(url.pathname)));
}

async function answered(request: Request, env: Env, ctx: ExecutionContext, where: Where): Promise<Answered> {
  const url = new URL(request.url);
  if (where.atTest && url.pathname.startsWith("/_row-store/")) {
    const response = await handlePublish(request, env);
    return { response, family: "row_store", cached: false, storeMs: null, timing: null, inForceMs: null, storeRetries: 0 };
  }
  if (where.atTest && url.pathname === SORT_VALUES_PATH) {
    const response = await sortValues(request, env);
    return { response, family: "compare", cached: false, storeMs: null, timing: null, inForceMs: null, storeRetries: 0 };
  }
  // `/info` and the failure check, answered here from the private bucket at every address
  // (the watcher-in-production plan, unit 6); a preflight is the router's, as for every path.
  const path = percentDecode(publicPathname(url.pathname));
  if (FAILURE_CHECK_PATHS.has(path) && !isPreflight(request)) {
    const response = await answerFailurePath(path, request, env, ctx);
    return { response, family: familyOf(path), cached: false, storeMs: null, timing: null, inForceMs: null, storeRetries: 0 };
  }
  // At an API address both are paths of no route: the server's 404 (the plan's decision 25).
  return route(request, env, ctx, where.host);
}

// The server's route error: a request that raises is a 500 and one Sentry error per route
// family and cause.
async function orServerError(url: URL, path: string, where: Where, work: () => Promise<Made>): Promise<Made> {
  try {
    return await work();
  } catch (err) {
    const family = familyFor(url, where);
    lines.error(err, { path, family });
    // A read that failed at each of its tries still counts its retries (store_read.ts).
    return { response: json(500, SERVER_ERROR), family, cached: false, storeMs: null, timing: null, inForceMs: null, queueMs: null, storeRetries: retriesOf(err) };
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
async function answeredAndCompared(request: Request, env: Env, ctx: ExecutionContext, url: URL, path: string, where: Where): Promise<Made> {
  const held: { made: Made | null } = { made: null };
  const answerMade = async (): Promise<Made> => {
    const made = await orServerError(url, path, where, async () => ({ ...(await answered(request, env, ctx, where)), queueMs: null }));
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
      return { response, family: familyFor(url, where), cached: false, storeMs: null, timing: null, inForceMs: null, queueMs: null, storeRetries: 0 };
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
// The request leaves its queue with its latency, which `fetch` gives once the answer is
// made; it is given for every request that reached here, a raised one included, because
// `orServerError` answers a raised request.
async function answeredUnderLimits(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
  url: URL,
  path: string,
  where: Where,
  named: Promise<Named>,
  answeredIn: Promise<Latency>,
): Promise<Made> {
  if (switchOn(env.LIMITS_ACT, "LIMITS_ACT")) {
    const admission = await admit(request, env, ctx, realClock, named);
    // The leave runs after the answer is made: its failure (a ticket that then holds a
    // slot until it is dropped) is reported as the limits' (`observeFailed`), never lost.
    const leave = () => ctx.waitUntil(observed("limits", path, () => answeredIn.then((latency) => admission.done(latency))));
    if (admission.response !== null) {
      leave();
      return {
        response: admission.response,
        family: familyFor(url, where),
        cached: false,
        storeMs: null,
        timing: null,
        inForceMs: null,
        queueMs: admission.queueMs,
        queue: admission.queue,
        storeRetries: 0,
      };
    }
    leave();
    const made = await answeredAndCompared(request, env, ctx, url, path, where);
    return { ...made, queueMs: admission.queueMs, queue: admission.queue };
  }
  ctx.waitUntil(
    observed("limits", path, async () => {
      const admission = await admit(request, env, ctx, realClock, named);
      await admission.done(await answeredIn);
    }),
  );
  return answeredAndCompared(request, env, ctx, url, path, where);
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    const started = performance.now();
    const url = new URL(request.url);
    const path = `${url.pathname}${url.search}`;
    // What the request's lines are counted under (interfaces 16.3, 16.7).
    const trusted = await carriesCopyToken(request, env);
    const counted = requestClass(request, env, trusted);
    const where: Where = { atTest: counted.address === "test", host: askedHost(request, url, trusted) };
    const protocol = where.atTest && url.pathname.startsWith("/_row-store/");
    // The client is named once, for the limits and for the request's line.
    const named = protocol ? null : clientOf(request, env);
    let answeredIn!: (latency: Latency) => void;
    const latencyKnown = new Promise<Latency>((resolve) => {
      answeredIn = resolve;
    });
    const got = await orServerError(url, path, where, async () =>
      named === null
        ? { ...(await answered(request, env, ctx, where)), queueMs: null }
        : answeredUnderLimits(request, env, ctx, url, path, where, named, latencyKnown),
    );
    const durationMs = performance.now() - started;
    answeredIn({ durationMs, storeWaitMs: storeWaitMs(got), bulk: counted.size === "bulk", storeRetries: got.storeRetries });
    // A client the limits could not name is their failure, reported by their observer; the
    // line then goes without a client.
    const [client] = named === null ? [null] : await Promise.allSettled([named]);
    const response = new Response(got.response.body, got.response);
    withCors(request, response);
    // The row store's timing of one read, for the rig's measurements at the test address.
    if (!where.atTest) for (const name of ROW_STORE_HEADERS) response.headers.delete(name);
    response.headers.set("x-statbotics-release", env.RELEASE_COMMIT);
    lines.request({
      path,
      family: got.family,
      status: response.status,
      durationMs,
      storeMs: got.storeMs,
      inForceMs: got.inForceMs,
      client: client !== null && client.status === "fulfilled" ? client.value.client : null,
      cached: got.cached,
      colo: coloOf(request),
      timing: got.timing,
      queueMs: got.queueMs,
      queue: got.queue,
      ...counted,
    });
    lines.flush(ctx);
    return response;
  },
} satisfies ExportedHandler<Env>;
