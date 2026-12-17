// The passed-through paths (interfaces 16.5): `/info` and `/v3/data/failures`, answered with
// the server's own answer, read from its own address (`SERVER_ORIGIN`). One definition of
// both stays the server's while the pipeline runs there (the plan's decision 23); phase 4
// moves them.
import { notAllowed } from "./routes";
import type { Env } from "./types";

export const SERVER_PATHS: ReadonlySet<string> = new Set(["/info", "/v3/data/failures"]);

// How long the server is given to answer a passed-through path.
export const SERVER_PATH_TIMEOUT_MS = 30_000;
// The time-out in force, which the tests replace with a fraction of a second.
export const timing = { timeoutMs: SERVER_PATH_TIMEOUT_MS };

/**
 * The server's answer to a passed-through path: its status, `content-type` and bytes, never
 * cached. A `GET` is sent with the query as received, the client's `user-agent` and
 * `accept: application/json`, and nothing else of the client's; another method is the
 * server's 405, and the server is not asked. No answer within the time-out, or no HTTP,
 * raises, so the caller answers it as every request that raises: the server's 500 body and
 * one `lines.error` (index.ts).
 */
export async function passThrough(request: Request, env: Env): Promise<Response> {
  if (request.method !== "GET") return notAllowed(request.method);
  const origin = env.SERVER_ORIGIN;
  if (origin === undefined || origin === "") throw new Error("the setting SERVER_ORIGIN is not set");
  const url = new URL(request.url);
  const headers: Record<string, string> = { accept: "application/json" };
  const agent = request.headers.get("user-agent");
  if (agent !== null) headers["user-agent"] = agent;
  const ms = timing.timeoutMs;
  const controller = new AbortController();
  const timer = setTimeout(
    () => controller.abort(new Error(`the server's own address did not answer ${url.pathname} within ${ms} ms`)),
    ms,
  );
  try {
    const answer = await fetch(`${origin}${url.pathname}${url.search}`, {
      headers,
      signal: controller.signal,
      redirect: "manual",
    });
    const body = await answer.arrayBuffer();
    const out = new Headers();
    const type = answer.headers.get("content-type");
    if (type !== null) out.set("content-type", type);
    return new Response(body, { status: answer.status, headers: out });
  } finally {
    clearTimeout(timer);
  }
}
