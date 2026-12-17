// Where a `client-limits` line goes: Sentry's server project through the lines module
// (interfaces 8), as every other line of the API Worker. The lines module has no call for
// this line yet; until it has, writing one is an error, never a line silently lost.
import type { ClientLimitsLine } from "./index";

export function writeLine(line: ClientLimitsLine): void {
  throw new Error(`limits: no writer for the ${String(line.attributes.event)} line: the lines module has no call for it`);
}
