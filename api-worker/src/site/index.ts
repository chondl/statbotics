// The two page exceptions' answers (interfaces, section 7.5).
// Skeleton of step 0; unit W2 builds it.
import type { Meta } from "../types";

export type UpcomingParams = {
  country?: string;
  state?: string;
  district?: string;
  elim?: "qual" | "elim";
  minutes: number;
  limit: number;
  metric: "predicted_time" | "max_epa" | "sum_epa" | "diff_epa" | "time";
};

export type NoteworthyParams = {
  country?: string;
  state?: string;
  district?: string;
  elim?: "qual" | "elim";
  week?: number;
};

export function answerUpcoming(
  sql: SqlStorage,
  p: UpcomingParams,
  meta: Meta,
  nowMs: number,
): { status: number; body: string } {
  throw new Error("not built");
}

export function answerNoteworthy(
  sql: SqlStorage,
  year: number,
  p: NoteworthyParams,
  meta: Meta,
): { status: number; body: string } {
  throw new Error("not built");
}
