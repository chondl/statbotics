// The cache and the publish number (interfaces, section 7.3).
// Skeleton of step 0; unit W1 builds it.
import type { Env } from "./types";

export async function answerCached(
  request: Request,
  env: Env,
  ctx: ExecutionContext,
  answer: () => Promise<Response>,
): Promise<Response> {
  throw new Error("not built");
}
