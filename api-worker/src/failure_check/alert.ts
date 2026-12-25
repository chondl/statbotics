// One Sentry error per `{source}:{reason}` newly failing, ported from
// backend/src/failures/__init__.py (`alert`, `_write`): remembered in failures/_alerted.json
// with the time it was last seen failing (moved at most every ALERT_REFRESH); an entry
// leaves RETAIN after that, so an item that leaves `failing` and comes back meanwhile is no
// new error, however often the check is asked. The object is written only over the ETag
// read (If-None-Match: * when absent); a lost write reads again and applies again, TRIES
// times, then raises. Only the writer that wins the write sends.
import { checkTitle } from "./titles";
import { ALERTED_KEY, parseAlerted, SCHEMA } from "./stored";
import type { Alerted } from "./stored";
import { parseIso } from "./verdict";
import type { Item, Verdict } from "./verdict";

export const TRIES = 5;
export const RETAIN_MS = 7 * 86_400_000;
export const ALERT_REFRESH_MS = 86_400_000;
export const PRIVATE_CACHE = "private, max-age=0";
export const FAILURE_CHECK_FIRST_STEP = "First step: run `make failure-check`.";

export type Alert = { title: string; source: string; reason: string; kind: string | null; subject: string | null };
export type AlertSink = (alert: Alert) => void;

// JSON with every object's keys sorted, as the Python writes the record (`sort_keys=True`).
export function sortedJson(value: unknown): string {
  return JSON.stringify(value, (_k, v: unknown) =>
    v !== null && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v as Record<string, unknown>).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)))
      : v,
  );
}

function wait(ms: number): Promise<void> {
  return ms <= 0 ? Promise.resolve() : new Promise((resolve) => setTimeout(resolve, ms));
}

export async function alert(v: Verdict, bucket: R2Bucket, sink: AlertSink, retryWaitMs: number): Promise<void> {
  const items = new Map<string, Item>();
  for (const i of v.failing) items.set(`${i.source}:${i.reason}`, i);
  const checked = parseIso(v.checked);
  let fresh: string[] = [];

  const apply = (current: Alerted | null): Alerted | null => {
    // No record yet (the first alert ever) holds no entry.
    const stored: Record<string, string> = {};
    if (current !== null) Object.assign(stored, current.alerted);
    const kept: Record<string, string> = {};
    for (const [k, t] of Object.entries(stored)) {
      const seen = parseIso(t);
      if (items.has(k)) kept[k] = checked < seen + ALERT_REFRESH_MS ? t : v.checked;
      else if (checked <= seen + RETAIN_MS) kept[k] = t;
    }
    fresh = [...items.keys()].filter((k) => !(k in stored));
    for (const k of fresh) kept[k] = v.checked;
    if (current !== null && sortedJson(kept) === sortedJson(stored)) return null;
    if (current === null && Object.keys(kept).length === 0) return null;
    return { schema: SCHEMA, alerted: kept };
  };

  for (let attempt = 0; attempt < TRIES; attempt += 1) {
    if (attempt > 0) await wait(retryWaitMs);
    const got = await bucket.get(ALERTED_KEY);
    const current = got === null ? null : parseAlerted(await got.text());
    const next = apply(current);
    if (next === null) return;
    const written = await bucket.put(ALERTED_KEY, sortedJson(next), {
      httpMetadata: { contentType: "application/json", cacheControl: PRIVATE_CACHE },
      onlyIf: got === null ? new Headers({ "if-none-match": "*" }) : { etagMatches: got.etag },
    });
    if (written === null) continue;
    for (const k of fresh) {
      const i = items.get(k) as Item;
      sink({ title: checkTitle(i), source: i.source, reason: i.reason, kind: i.kind, subject: i.subject });
    }
    return;
  }
  throw new Error(`${ALERTED_KEY}: lost ${TRIES} conditional writes in a row`);
}
