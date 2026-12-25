// `/info` answered by the API Worker (the watcher-in-production design details, "Failures, the
// judging of sources, and no false alert", after W3): its release, every judged source's
// record (held to the vectors in vectors.test.ts), the switch record and the group it judges,
// the grant's calendar (the starter's release, the running watcher, the holder number), the
// Worker's row store holder, the request list and the watcher's index header; and both paths
// answered at every API address from the private bucket, the server never asked.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { currYearOf, failureCheckAnswer, infoAnswer } from "../../src/failure_check";
import { rowStore } from "../../src/row_store";
import type { Env } from "../../src/types";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, BEGIN, get, load, reset } from "../w1/helpers";
import { deps, empty, plant } from "./fixture";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

const T0 = "2026-12-26T18:00:00Z";
const RECORD = {
  schema: 1, writer: "watcher", step: "settled", index_last_written_by: "watcher", holder: "required", starter: "deployed",
  release: "e933e6c0a1b2c3d4e5f60718293a4b5c6d7e8f90", at: "2026-12-26T17:00:00Z", bound_at: null,
};
const CALENDAR = {
  schema: 1, watch_windows: [], written_ms: Date.parse("2026-12-26T17:59:50Z"), release: "a".repeat(40),
  watcher: { instance: "watcher-aaaaaaaaaaaa-1", release: "a".repeat(40), ready: true }, holder: 1774116000000,
};
const REQUESTS = { schema: 1, requests: [{ id: "6f1c1b7e-5a43-4c55-9a8e-3f7d2b1c0a99", kind: "past-season", year: 2025, close: false, rows_only: false, by: "make reprocess-year", at: T0 }] };
const HEADER = { schema: 1, hist_epoch: 1, hist_epochs: { "2025": 3 } };

async function info(): Promise<Record<string, unknown>> {
  return (await (await infoAnswer(deps(T0).deps)).json()) as Record<string, unknown>;
}

afterEach(() => empty());

describe("/info", () => {
  it("shows the release, the switch record, the judged group, the calendar, the holder, the requests and the index header", async () => {
    await plant({
      objects: {
        "watcher/writer_state.json": RECORD,
        "watcher/calendar.json": CALENDAR,
        "watcher/requests.json": REQUESTS,
        "watcher/index_header.json": HEADER,
        "failures/watcher.json": { schema: 1, source: "watcher", last_started: T0, last_finished: T0, failures: [], notes: [] },
      },
      raw: {},
    });
    expect(await info()).toEqual({
      RELEASE_COMMIT: "0".repeat(40),
      WRITER_STATE: RECORD,
      JUDGED: "watcher",
      ROW_STORE_HOLDER: "none",
      CALENDAR,
      REQUESTS,
      INDEX_HEADER: HEADER,
      FAILURES: { watcher: { last_started: T0, last_finished: T0, failures: [], notes: [] } },
    });
  });

  it("shows an absent object as null and the absent switch record as a settled tick", async () => {
    await empty();
    const shown = await info();
    expect(shown.WRITER_STATE).toEqual({
      schema: 1, writer: "tick", step: "settled", index_last_written_by: "tick", holder: "none", starter: "absent",
      release: null, at: null, bound_at: null,
    });
    expect([shown.JUDGED, shown.CALENDAR, shown.REQUESTS, shown.INDEX_HEADER, shown.FAILURES]).toEqual(["tick", null, null, null, {}]);
  });

  it("shows an object that does not parse as unreadable, and judges nothing under an unreadable switch record", async () => {
    await plant({
      objects: { "failures/tick.json": { schema: 1, source: "tick", last_started: T0, last_finished: T0, failures: [], notes: [] } },
      raw: { "watcher/writer_state.json": "{", "watcher/calendar.json": "[]", "watcher/requests.json": "{", "watcher/index_header.json": "x" },
    });
    const shown = await info();
    expect(shown.WRITER_STATE).toEqual({ unreadable: true });
    expect(shown.JUDGED).toBeNull();
    expect(shown.CALENDAR).toEqual({ unreadable: true });
    expect(shown.REQUESTS).toEqual({ unreadable: true });
    expect(shown.INDEX_HEADER).toEqual({ unreadable: true });
    expect(shown.FAILURES).toEqual({});
  });

  it("a private bucket that does not answer is unreadable in /info, and the failure check raises at its alert record", async () => {
    const silent = { get: async () => { throw new Error("R2 did not answer"); } } as unknown as R2Bucket;
    const d = deps(T0, 2027, { bucket: silent }).deps;
    const shown = (await (await infoAnswer(d)).json()) as Record<string, unknown>;
    expect([shown.WRITER_STATE, shown.JUDGED, shown.CALENDAR, shown.REQUESTS, shown.INDEX_HEADER, shown.FAILURES]).toEqual([
      { unreadable: true }, null, { unreadable: true }, { unreadable: true }, { unreadable: true }, {},
    ]);
    const url = new URL("https://api-statbotics.popcornpenguins.com/v3/data/failures");
    await expect(failureCheckAnswer(url, d)).rejects.toThrow("R2 did not answer");
  });

  it("shows a judged source's record that does not parse as unreadable", async () => {
    await plant({ objects: {}, raw: { "failures/tick.json": "{" } });
    expect((await info()).FAILURES).toEqual({ tick: { unreadable: true } });
  });
});

describe("the failure check's query", () => {
  it("answers 400 to a since that is not a UTC time, as the server's route does", async () => {
    await empty();
    const url = new URL("https://api-statbotics.popcornpenguins.com/v3/data/failures?since=yesterday");
    const answer = await failureCheckAnswer(url, deps(T0).deps);
    expect(answer.status).toBe(400);
    expect(await answer.json()).toEqual({ detail: "since must be YYYY-MM-DDTHH:MM:SSZ" });
  });

  it("takes an empty since as none", async () => {
    await plant({ objects: { "failures/_started.json": { schema: 1, started: T0, sources: { tick: T0 } } }, raw: {} });
    const url = new URL("https://api-statbotics.popcornpenguins.com/v3/data/failures?since=");
    const body = (await (await failureCheckAnswer(url, deps(T0).deps)).json()) as Record<string, unknown>;
    expect(body.since).toBeNull();
  });
});

describe("the current season", () => {
  beforeEach(() => reset("main"));

  it("is the row store's, which every publish sets, and its absence raises", async () => {
    await expect(currYearOf(env as unknown as Env)).rejects.toThrow("the row store `main` names no current season");
    await load({}, "main", BEGIN);
    expect(await currYearOf(env as unknown as Env)).toBe(2027);
    expect((await rowStore(env as unknown as Env, "main").meta()).curr_year).toBe(2027);
  });
});

describe("at the API addresses", () => {
  let asked = 0;
  beforeEach(async () => {
    lines.clearLines();
    asked = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      asked += 1;
      return new Response("{}");
    });
    await plant({
      objects: {
        "watcher/writer_state.json": RECORD,
        "failures/_started.json": { schema: 1, started: "2026-12-20T00:00:00Z", sources: { watcher: "2026-12-20T00:00:00Z", "watcher-nightly": "2026-12-20T00:00:00Z", starter: "2026-12-20T00:00:00Z", "past-season-run": "2026-12-20T00:00:00Z", api: "2026-12-20T00:00:00Z" } },
        "failures/watcher-nightly.json": { schema: 1, source: "watcher-nightly", last_started: null, last_finished: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"), failures: [], notes: [] },
        "watcher/calendar.json": { ...CALENDAR, written_ms: Date.now() },
      },
      raw: {},
    });
  });
  afterEach(() => vi.restoreAllMocks());

  it("answer /info and the failure check from the private bucket, never asking the server", async () => {
    for (const origin of [API_ORIGIN, undefined]) {
      const check = await get("/v3/data/failures", { origin });
      expect([check.status, check.response.headers.get("content-type")]).toEqual([200, "application/json"]);
      expect(JSON.parse(check.body)).toMatchObject({ ok: true, failing: [], since: null, release: env.RELEASE_COMMIT });
      const shown = await get("/info", { origin });
      expect(shown.status).toBe(200);
      expect(JSON.parse(shown.body)).toMatchObject({ RELEASE_COMMIT: env.RELEASE_COMMIT, JUDGED: "watcher" });
    }
    expect(asked).toBe(0);
  });

  it("answer another method 405, as the server's routes do", async () => {
    const { call } = await import("../w1/helpers");
    const r = await call("POST", "/info", { origin: API_ORIGIN, auth: "none" });
    expect(r.status).toBe(405);
    expect(asked).toBe(0);
  });
});
