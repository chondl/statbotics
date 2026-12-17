// Equal under ties: whether two answers to one request count as the same
// (interfaces, section 9.4). Skeleton of step 0; unit C1 builds it.
import type { Answer, Verdict } from "../types";

export function equalUnderTies(
  req: URL,
  a: Answer,
  b: Answer,
  sortValueOf?: (key: string) => unknown,
): Verdict {
  throw new Error("not built");
}
