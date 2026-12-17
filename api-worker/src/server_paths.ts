// The passed-through paths (interfaces 16.5): `/info` and `/v3/data/failures`, answered with
// the server's own answer, read from its own address (`SERVER_ORIGIN`). One definition of
// both stays the server's while the pipeline runs there (the plan's decision 23); phase 4
// moves them. Written as a skeleton at phase 3's step 0; unit R1 builds it.
import type { Env } from "./types";

export const SERVER_PATHS: ReadonlySet<string> = new Set(["/info", "/v3/data/failures"]);

// How long the server is given to answer a passed-through path; the tests replace it.
export const SERVER_PATH_TIMEOUT_MS = 30_000;

/**
 * The server's answer to a passed-through path: its status, `content-type` and bytes, never
 * cached. No answer within `SERVER_PATH_TIMEOUT_MS`, or no HTTP, is the server's 500 body and
 * one `lines.error`.
 */
export async function passThrough(request: Request, env: Env): Promise<Response> {
  void request;
  void env;
  throw new Error("not built");
}
