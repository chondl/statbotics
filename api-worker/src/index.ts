// The API Worker's entry: the fetch and scheduled handlers (interfaces, section 7).
// Skeleton of step 0; unit W1 builds it.
import type { Env } from "./types";

export { RowStore } from "./row_store";

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    throw new Error("not built");
  },
  async scheduled(controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    throw new Error("not built");
  },
} satisfies ExportedHandler<Env>;
