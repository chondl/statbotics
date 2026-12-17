// The API Worker's log lines and errors to Sentry (interfaces, section 8).
// Skeleton of step 0; unit W3 builds it.
import type { StoreTiming } from "../types";

export type RequestFacts = {
  path: string;
  family: string;
  status: number;
  durationMs: number;
  storeMs: number | null;
  cached: boolean;
  colo: string;
  timing: StoreTiming | null;
};

export type PublishProbeFacts = {
  store: string;
  publish: number;
  table: string;
  batchRows: number;
  writeMs: number;
  lookupMs: number | null;
  pageMs: number | null;
  lookupStoreMs: number | null;
  pageStoreMs: number | null;
  probeFailed: "lookup" | "page" | "both" | null;
  colo: string;
};

export type IdleProbeFacts = {
  hourUtc: number;
  readMs: number;
  timing: StoreTiming;
  colo: string;
};

export function request(e: RequestFacts): void {
  throw new Error("not built");
}

export function publishProbe(e: PublishProbeFacts): void {
  throw new Error("not built");
}

export function idleProbe(e: IdleProbeFacts): void {
  throw new Error("not built");
}

export function error(err: unknown, facts: { path: string; family: string }): void {
  throw new Error("not built");
}

export function sentryTest(): void {
  throw new Error("not built");
}

export function flush(ctx: ExecutionContext): void {
  throw new Error("not built");
}
