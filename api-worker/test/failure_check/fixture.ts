// What the failure check's tests share: the vectors the Python wrote
// (backend/tests/data/failure_check_vectors.json, interface 11), the private bucket of the
// local runtime emptied and planted per case, and the module's dependencies with a clock and
// a current season the test sets and the alerts recorded.
import { env } from "cloudflare:test";
import vectorsJson from "../../../backend/tests/data/failure_check_vectors.json";
import type { Alert, Deps } from "../../src/failure_check";
import { privateBucket } from "../../src/failure_check";
import type { Env } from "../../src/types";

export type Item = { source: string; reason: string; kind: string | null; subject: string | null; at: string | null };
export type Case = {
  name: string;
  from: "python" | "contract";
  objects: Record<string, unknown>;
  raw: Record<string, string>;
  curr_year: number;
  now: string;
  since: string | null;
  expect: {
    status: number;
    verdict: { ok: boolean; checked: string; paused_until: string | null; failing: Item[]; standing: Item[] };
    failures: Record<string, unknown>;
    titles: string[];
  };
};

export const CASES = (vectorsJson as unknown as { cases: Case[] }).cases;

export function bucket(): R2Bucket {
  return privateBucket(env as unknown as Env);
}

// The keys a sorted-keys JSON text holds, as the Python writes its objects.
function sortedJson(value: unknown): string {
  return JSON.stringify(value, (_k, v: unknown) =>
    v !== null && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v as Record<string, unknown>).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)))
      : v,
  );
}

export async function empty(): Promise<void> {
  const b = bucket();
  for (;;) {
    const listed = await b.list();
    if (listed.objects.length === 0) return;
    await b.delete(listed.objects.map((o) => o.key));
  }
}

export async function plant(c: Pick<Case, "objects" | "raw">): Promise<void> {
  await empty();
  const b = bucket();
  for (const [key, value] of Object.entries(c.objects)) await b.put(key, sortedJson(value));
  for (const [key, text] of Object.entries(c.raw)) await b.put(key, text);
}

export type Recorded = { deps: Deps; alerts: Alert[] };

export function deps(at: string, currYear: number | null = 2027, extra: Partial<Deps> = {}): Recorded {
  const alerts: Alert[] = [];
  return {
    alerts,
    deps: {
      bucket: bucket(),
      now: () => Date.parse(at),
      currYear: async () => {
        if (currYear === null) throw new Error("no current season in this test");
        return currYear;
      },
      release: "0".repeat(40),
      holder: "none",
      alert: (a) => alerts.push(a),
      retryWaitMs: 0,
      ...extra,
    },
  };
}
