// The API Worker's entry: the fetch handler (interfaces, section 7).
//
// At the test address a path under /_row-store/ is the publish protocol (publish.ts) and
// `/_compare/sort-values` the sort values read; at the API addresses (a request with the
// copy token: a copy, a forwarded request) both are the server's 404 (interfaces 16.3). Any
// other path is a public one (routes.ts), passed through phase 2's two observers: the limits
// (limits/, which with `LIMITS_ACT` 0 only log) and the copy comparison (copy/, for a copy a
// proxy sent). Every answer carries the server's headers for the request (its CORS headers
// included), the release, and one request line; the row store's timing headers only at the
// test address. A request that raises is a 500 with the server's body and one Sentry error,
// as the server's route errors are.
import * as copy from "./copy";
import { admit } from "./limits";
import * as lines from "./lines";
import type { Observer } from "./lines";
import { handlePublish, switchOn } from "./publish";
import { familyOf, isPreflight, json, route, SERVER_ERROR } from "./routes";
import type { Answered } from "./routes";
import { percentDecode } from "./params";
import { carriesCopyToken, requestClass } from "./request_class";
import { SORT_VALUES_PATH, sortValues } from "./sort_values";
import type { Env } from "./types";

export { RowStore } from "./row_store";
export { ClientQueue } from "./limits";

// An answer with what the limits' queue added to it (null when it did not wait on it).
type Made = Answered & { queueMs: number | null };

const COPY_SINK: copy.CopySink = {
  line: (message, attributes) => lines.copyLine(message, attributes),
  flush: (ctx) => lines.flush(ctx),
};

const ROW_STORE_HEADERS = ["x-row-store-query-ms", "x-row-store-age-ms", "x-row-store-idle-ms"];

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
  return familyOf(percentDecode(url.pathname));
}

async function answered(request: Request, env: Env, ctx: ExecutionContext, where: Where): Promise<Answered> {
  const url = new URL(request.url);
  if (where.atTest && url.pathname.startsWith("/_row-store/")) {
    const response = await handlePublish(request, env);
    return { response, family: "row_store", cached: false, storeMs: null, timing: null };
  }
  if (where.atTest && url.pathname === SORT_VALUES_PATH) {
    const response = await sortValues(request, env);
    return { response, family: "compare", cached: false, storeMs: null, timing: null };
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
      return { response, family: familyFor(url, where), cached: false, storeMs: null, timing: null, queueMs: null };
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
async function answeredUnderLimits(request: Request, env: Env, ctx: ExecutionContext, url: URL, path: string, where: Where): Promise<Made> {
  if (switchOn(env.LIMITS_ACT, "LIMITS_ACT")) {
    const admission = await admit(request, env, ctx);
    if (admission.response !== null) {
      return {
        response: admission.response,
        family: familyFor(url, where),
        cached: false,
        storeMs: null,
        timing: null,
        queueMs: admission.queueMs,
      };
    }
    // The request leaves its queue however its answer ends, a raised one included.
    try {
      const made = await answeredAndCompared(request, env, ctx, url, path, where);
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
    return await answeredAndCompared(request, env, ctx, url, path, where);
  } finally {
    answerMade();
  }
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
    const got = await orServerError(url, path, where, async () =>
      where.atTest && url.pathname.startsWith("/_row-store/")
        ? { ...(await answered(request, env, ctx, where)), queueMs: null }
        : answeredUnderLimits(request, env, ctx, url, path, where),
    );
    const response = new Response(got.response.body, got.response);
    withCors(request, response);
    // The row store's timing of one read, for the rig's measurements at the test address.
    if (!where.atTest) for (const name of ROW_STORE_HEADERS) response.headers.delete(name);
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
      ...counted,
    });
    lines.flush(ctx);
    return response;
  },
} satisfies ExportedHandler<Env>;
