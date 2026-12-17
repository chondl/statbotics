// The publish protocol asked wrongly, or a Worker holding no token (the plan's review
// focus 4): nothing is written, the answer names nothing of the request, no line holds
// the token.
import { env, runInDurableObject } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_BATCH_ROWS, rowStore } from "../../src/row_store";
import { TABLE_NAMES } from "../../src/schema";
import type { StoreName } from "../../src/types";
import * as lines from "./fake_lines";
import { BEGIN, call, load, reset, row, TOKEN } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

async function contents(store: StoreName): Promise<string> {
  return runInDurableObject(rowStore(env, store), (_i, state) => {
    const sql = state.storage.sql;
    const tables = TABLE_NAMES.map((t) => [t, sql.exec(`SELECT k, h, body FROM "${t}" ORDER BY k`).toArray()]);
    return JSON.stringify({ tables, meta: sql.exec("SELECT name, value FROM meta ORDER BY name").toArray() });
  });
}

const year = (k: string) => row("year", k, `${k}\t${k}`, { year: Number(k), cols: "{}" }, `{"year":${k}}`);

describe("the publish protocol's refusals", () => {
  beforeEach(async () => {
    await reset("main", "reset");
    await reset("replay", "reset");
    lines.clearLines();
  });

  it("each refused call writes nothing and its line holds no header", async () => {
    const n = await load({ year: [year("2025")] });
    const opened = (await (await call("POST", "/_row-store/main/publish", { body: BEGIN })).json()) as { publish: number };
    expect(opened.publish).toBe(n + 1);
    const rows = `/_row-store/main/publish/${opened.publish}/rows`;
    const tooMany = Array.from({ length: MAX_BATCH_ROWS + 1 }, (_, i) => String(3000 + i));
    const refusals: [string, string, Parameters<typeof call>[2], number][] = [
      ["POST", rows, { auth: "none", body: { table: "year", upserts: [year("2026")], deletes: [] } }, 401],
      ["POST", rows, { auth: "wrong", body: { table: "year", upserts: [year("2026")], deletes: [] } }, 401],
      ["GET", "/_row-store/main/keys?table=year&year=2025", { auth: "wrong" }, 401],
      ["POST", rows, { raw: '{"table": "year", "upserts": [' }, 400],
      ["POST", rows, { body: { table: "nope", upserts: [], deletes: [] } }, 400],
      ["POST", rows, { body: { table: "year", upserts: [{ ...year("2026"), cols: { year: 2026, cols: "{}", colour: "red" } }], deletes: [] } }, 400],
      ["POST", rows, { body: { table: "year", upserts: [], deletes: tooMany } }, 400],
      ["POST", `/_row-store/main/publish/${opened.publish + 7}/commit`, { body: {} }, 409],
      ["POST", `/_row-store/main/publish/${opened.publish + 1}/rows`, { body: { table: "year", upserts: [year("2026")], deletes: [] } }, 409],
      ["POST", "/_row-store/other/publish", { body: BEGIN }, 404],
      ["POST", `/_row-store/main/publish/x/rows`, { body: { table: "year", upserts: [], deletes: [] } }, 404],
    ];
    for (const [method, path, options, status] of refusals) {
      const before = [await contents("main"), await contents("replay")];
      const r = await call(method, path, { ...options, headers: { "x-trace": "client-header-value" } });
      expect([path, r.status]).toEqual([path, status]);
      const text = await r.text();
      expect(text).not.toContain(TOKEN);
      expect(text).not.toContain("not-the-token");
      expect(text).not.toContain("client-header-value");
      expect([await contents("main"), await contents("replay")]).toEqual(before);
    }
    const said = lines.everyLine();
    expect(said).not.toContain(TOKEN);
    expect(said).not.toContain("not-the-token");
    expect(said.toLowerCase()).not.toContain("bearer");
    expect(said).not.toContain("client-header-value");
    expect(lines.request.mock.calls.length).toBe(refusals.length + 4);
  });

  it("with `ROW_STORE_TOKEN` unset or empty every call is 401 and nothing is written", async () => {
    await load({ year: [year("2025")] });
    for (const token of [undefined, ""]) {
      const before = await contents("main");
      for (const [method, path, body] of [
        ["POST", "/_row-store/main/publish", BEGIN],
        ["POST", "/_row-store/main/publish/1/rows", { table: "year", upserts: [year("2026")], deletes: [] }],
        ["POST", "/_row-store/main/publish/1/commit", {}],
        ["GET", "/_row-store/main/meta", undefined],
        ["GET", "/_row-store/main/check?table=year&year=2025", undefined],
        ["POST", "/_row-store/main/sentry-test", {}],
      ] as const) {
        for (const auth of ["token", "none"] as const) {
          // The empty token sent as the bearer: "Bearer " must not match an empty secret.
          const headers = token === "" && auth === "none" ? { authorization: "Bearer " } : undefined;
          const r = await call(method, path, { auth, body, env: { ROW_STORE_TOKEN: token }, headers });
          expect([path, r.status, await r.json()]).toEqual([path, 401, { detail: "Not authenticated" }]);
        }
      }
      expect(await contents("main")).toEqual(before);
    }
    expect(lines.sentryTest).not.toHaveBeenCalled();
  });

  it("calls reach the store their path names, `main` or `replay`", async () => {
    await load({ year: [year("2025")] }, "main");
    await load({ year: [year("2026"), year("2024")] }, "replay");
    const keys = async (store: string, y: number) =>
      (await (await call("GET", `/_row-store/${store}/keys?table=year&year=${y}`)).json()) as { keys: string[][] };
    expect((await keys("main", 2025)).keys.length).toBe(1);
    expect((await keys("main", 2026)).keys.length).toBe(0);
    expect((await keys("replay", 2026)).keys.length).toBe(1);
    expect((await keys("replay", 2025)).keys.length).toBe(0);
    const meta = async (store: string) => (await (await call("GET", `/_row-store/${store}/meta`)).json()) as { in_force: number };
    expect((await meta("main")).in_force).toBe(1);
    expect((await meta("replay")).in_force).toBe(1);
  });

  it("`POST /_row-store/main/sentry-test` calls `lines.sentryTest` once", async () => {
    const r = await call("POST", "/_row-store/main/sentry-test", { body: {} });
    expect([r.status, await r.json()]).toEqual([200, { sent: true }]);
    expect(lines.sentryTest).toHaveBeenCalledTimes(1);
    expect((await call("POST", "/_row-store/replay/sentry-test", { body: {} })).status).toBe(404);
    expect((await call("GET", "/_row-store/main/sentry-test")).status).toBe(404);
    expect(lines.sentryTest).toHaveBeenCalledTimes(1);
  });
});
