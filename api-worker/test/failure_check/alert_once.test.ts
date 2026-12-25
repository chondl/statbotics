// A source newly failing is one Sentry error (failures.alert as built, ported): remembered in
// failures/_alerted.json, written only over the ETag read, so a repeat while it stands, or a
// return within RETAIN, sends nothing, however often the check is asked; only the writer that
// wins the conditional write sends. The production sink sends one Sentry error event with the
// Python's title, first step, fingerprint and tags.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ALERTED_KEY, failureCheckAnswer, sentrySink } from "../../src/failure_check";
import { bucket, deps, empty, plant } from "./fixture";

const URL_CHECK = new URL("https://api-statbotics.popcornpenguins.com/v3/data/failures");
const START = "2026-12-20T00:00:00Z";
const T0 = "2026-12-26T18:00:00Z";

function at(base: string, seconds: number): string {
  return new Date(Date.parse(base) + seconds * 1000).toISOString().replace(/\.\d{3}Z$/, "Z");
}

// The tick's group with every source started at START, the tick late from T0's view and the
// daily jobs finished a minute before `jobsAt`.
function tickLate(jobsAt: string = T0): { objects: Record<string, unknown>; raw: Record<string, string> } {
  const sources = Object.fromEntries(
    ["tick", "cycle-current", "cycle-trailing", "job-blob-collection", "job-tba-sweep", "job-team-refresh", "job-icon-update",
     "job-reprocess", "job-row-store-fill", "job-replay", "job-season-figures-fill", "api"].map((s) => [s, START]),
  );
  const rec = (source: string, finished: string) => ({ schema: 1, source, last_started: finished, last_finished: finished, failures: [], notes: [] });
  return {
    objects: {
      "failures/_started.json": { schema: 1, started: START, sources },
      "failures/tick.json": rec("tick", "2026-12-26T17:00:00Z"),
      "failures/job-blob-collection.json": rec("job-blob-collection", at(jobsAt, -60)),
      "failures/job-tba-sweep.json": rec("job-tba-sweep", at(jobsAt, -60)),
      "failures/job-team-refresh.json": rec("job-team-refresh", at(jobsAt, -60)),
      "failures/job-icon-update.json": rec("job-icon-update", at(jobsAt, -60)),
    },
    raw: {},
  };
}

async function alerted(): Promise<{ body: unknown; etag: string } | null> {
  const got = await bucket().get(ALERTED_KEY);
  return got === null ? null : { body: await got.json(), etag: got.etag };
}

async function check(time: string): Promise<{ status: number; titles: string[] }> {
  const { deps: d, alerts } = deps(time);
  const answer = await failureCheckAnswer(URL_CHECK, d);
  return { status: answer.status, titles: alerts.map((a) => a.title) };
}

beforeEach(() => plant(tickLate()));

describe("the alert", () => {
  it("is sent once for a source newly failing and remembered with the time it was seen", async () => {
    expect(await check(T0)).toEqual({ status: 503, titles: ["Job late: tick has not finished for 15 min"] });
    const first = await alerted();
    expect(first?.body).toEqual({ schema: 1, alerted: { "tick:late": T0 } });
    const stored = await bucket().get(ALERTED_KEY);
    expect(stored?.httpMetadata).toEqual({ contentType: "application/json", cacheControl: "private, max-age=0" });
    expect(await stored?.text()).toBe(`{"alerted":{"tick:late":"${T0}"},"schema":1}`);
    // Asked again while it stands: nothing sent, nothing written.
    expect(await check(at(T0, 300))).toEqual({ status: 503, titles: [] });
    expect((await alerted())?.etag).toBe(first?.etag);
  });

  it("moves a standing entry's time at most once a day, sending nothing", async () => {
    await check(T0);
    expect(await check(at(T0, 86_399))).toEqual({ status: 503, titles: [] });
    expect((await alerted())?.body).toEqual({ schema: 1, alerted: { "tick:late": T0 } });
    expect(await check(at(T0, 86_400))).toEqual({ status: 503, titles: [] });
    expect((await alerted())?.body).toEqual({ schema: 1, alerted: { "tick:late": at(T0, 86_400) } });
  });

  it("is not sent again for an item that leaves and comes back within seven days, and is after", async () => {
    const entry = JSON.stringify({ schema: 1, alerted: { "tick:late": T0 } });
    // A tick that finished at `finished`, with the entry of T0's alert stored.
    const world = async (finished: string) => {
      const w = tickLate(finished);
      (w.objects["failures/tick.json"] as { last_finished: string }).last_finished = finished;
      await plant(w);
      await bucket().put(ALERTED_KEY, entry);
    };
    // The tick finished: nothing fails, the entry is kept.
    await world(at(T0, 3600));
    expect(await check(at(T0, 3600))).toEqual({ status: 200, titles: [] });
    expect((await alerted())?.body).toEqual({ schema: 1, alerted: { "tick:late": T0 } });
    // Late again within seven days of the entry: no new alert.
    await world(at(T0, 6 * 86_400 - 3600));
    expect(await check(at(T0, 6 * 86_400))).toEqual({ status: 503, titles: [] });
    // Healthy more than seven days after the entry: the entry is dropped.
    await world(at(T0, 7 * 86_400 + 60));
    expect(await check(at(T0, 7 * 86_400 + 61))).toEqual({ status: 200, titles: [] });
    expect((await alerted())?.body).toEqual({ schema: 1, alerted: {} });
    // Failing again then is a new alert.
    expect(await check(at(T0, 8 * 86_400))).toEqual({ status: 503, titles: ["Job late: tick has not finished for 15 min"] });
  });

  it("writes nothing when nothing fails and nothing was alerted", async () => {
    const healthy = tickLate();
    (healthy.objects["failures/tick.json"] as { last_finished: string }).last_finished = at(T0, -60);
    await plant(healthy);
    expect(await check(T0)).toEqual({ status: 200, titles: [] });
    expect(await alerted()).toBeNull();
  });

  it("is sent only by the writer that wins: a lost write reads again and finds it alerted", async () => {
    const real = bucket();
    let puts = 0;
    // Another check writes the entry between this one's read and its write.
    const racing = {
      get: (key: string) => real.get(key),
      put: async (key: string, value: string, options?: R2PutOptions) => {
        puts += 1;
        if (puts === 1) await real.put(key, JSON.stringify({ schema: 1, alerted: { "tick:late": T0 } }));
        return real.put(key, value, options);
      },
    } as unknown as R2Bucket;
    const { deps: d, alerts } = deps(T0, 2027, { bucket: racing });
    const answer = await failureCheckAnswer(URL_CHECK, d);
    expect(answer.status).toBe(503);
    expect(alerts).toEqual([]);
    expect((await alerted())?.body).toEqual({ schema: 1, alerted: { "tick:late": T0 } });
  });

  it("raises after five lost writes in a row, sending nothing", async () => {
    const real = bucket();
    let n = 0;
    const alwaysLost = {
      get: (key: string) => real.get(key),
      put: async (key: string, value: string, options?: R2PutOptions) => {
        n += 1;
        await real.put(key, JSON.stringify({ schema: 1, alerted: { [`other:${n}`]: T0 } }));
        return real.put(key, value, options);
      },
    } as unknown as R2Bucket;
    const { deps: d, alerts } = deps(T0, 2027, { bucket: alwaysLost });
    await expect(failureCheckAnswer(URL_CHECK, d)).rejects.toThrow(`${ALERTED_KEY}: lost 5 conditional writes in a row`);
    expect(n).toBe(5);
    expect(alerts).toEqual([]);
  });

  it("raises on an alert record that does not parse, sending nothing", async () => {
    await bucket().put(ALERTED_KEY, '{"schema": 1, "alerted": {"tick:late": "yesterday"}}');
    const { deps: d, alerts } = deps(T0);
    await expect(failureCheckAnswer(URL_CHECK, d)).rejects.toThrow(`${ALERTED_KEY}: not a schema 1 object`);
    expect(alerts).toEqual([]);
  });
});

describe("the production sink", () => {
  let sent: { url: string; body: string }[] = [];
  beforeEach(() => {
    sent = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = new Request(input, init);
      sent.push({ url: request.url, body: await request.text() });
      return new Response("{}", { status: 200 });
    });
  });
  afterEach(async () => {
    vi.restoreAllMocks();
    await empty();
  });

  it("sends one Sentry error with the title, the first step, the fingerprint and the tags", async () => {
    const waits: Promise<unknown>[] = [];
    const sink = sentrySink({ dsn: "https://key@o1.ingest.sentry.io/2", release: "b".repeat(40) }, { waitUntil: (p) => waits.push(p) });
    sink.alert({ title: "Job late: tick has not finished for 15 min", source: "tick", reason: "late", kind: null, subject: null });
    sink.flush();
    await Promise.all(waits);
    expect(sent).toHaveLength(1);
    expect(sent[0].url).toContain("o1.ingest.sentry.io/api/2/envelope/");
    const event = JSON.parse(sent[0].body.split("\n")[2]) as Record<string, unknown>;
    expect(event.level).toBe("error");
    expect(event.message).toBe("Job late: tick has not finished for 15 min\nFirst step: run `make failure-check`.");
    expect(event.fingerprint).toEqual(["failure-check", "tick", "late"]);
    expect(event.release).toBe("b".repeat(40));
    expect(event.tags).toEqual({ part: "pipeline", source: "tick", reason: "late" });
  });

  it("sends nothing with no DSN, as the server does", async () => {
    const waits: Promise<unknown>[] = [];
    const sink = sentrySink({ dsn: "", release: "b".repeat(40) }, { waitUntil: (p) => waits.push(p) });
    sink.alert({ title: "t", source: "tick", reason: "late", kind: "write-failed", subject: "team/1" });
    sink.flush();
    await Promise.all(waits);
    expect(sent).toEqual([]);
  });
});
