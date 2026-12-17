// Where a `client-limits` line goes: Sentry's server project through the lines module
// (interfaces 8.4), as every other line of the API Worker, sent at once in the queue
// object's own `waitUntil` (its alarm or the request that closed the interval).
import * as lines from "../lines";
import type { ClientLimitsLine } from "./index";

export function writeLine(line: ClientLimitsLine, ctx: Pick<ExecutionContext, "waitUntil">): void {
  lines.clientLimits(line.message, line.attributes);
  lines.flush(ctx);
}
