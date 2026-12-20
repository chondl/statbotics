/// <reference types="vite/client" />
// The row store keeps the publish protocol (interfaces, sections 3 and 5): the contract
// vectors the pipeline's fake also passes (backend/tests/test_row_store_protocol.py),
// sent through the Worker to `RowStore` in the local runtime.
import { env, runInDurableObject } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import vectors from "../../../backend/tests/data/row_store_protocol.json";
import { RowStore, rowStore } from "../../src/row_store";
import { SCHEMA } from "../../src/schema";
import type { Env } from "../../src/types";
import { BEGIN, call, load, reset, row } from "./helpers";

vi.mock("../../src/lines", () => import("./fake_lines"));

// `side_index`: how far the row store's own fill has come, which its alarms move.
const IGNORED = new Set(["rows_written", "committed_at", "side_index"]);

const numbered = (text: string, base: number) =>
  text
    .replaceAll("{schema}", SCHEMA.version)
    .replace(/\{n(?:\+(\d+))?\}/g, (_m, k: string | undefined) => String(base + Number(k === undefined ? 0 : k)));
// A body with {schema} in its texts given the schema's column version.
const withSchema = (body: unknown): unknown =>
  body === undefined ? undefined : JSON.parse(JSON.stringify(body).replaceAll("{schema}", SCHEMA.version));

function expected(value: unknown, base: number): unknown {
  if (typeof value === "object" && value !== null && !Array.isArray(value)) {
    const keys = Object.keys(value);
    if (keys.length === 1 && keys[0] === "rel") return base + (value as { rel: number }).rel;
    return Object.fromEntries(
      Object.entries(value)
        .filter(([k]) => !IGNORED.has(k))
        .map(([k, v]) => [k, expected(v, base)]),
    );
  }
  if (Array.isArray(value)) return value.map((v) => expected(v, base));
  if (typeof value === "string") return numbered(value, base);
  return value;
}

type Step = { call: string; auth: "token" | "wrong" | "none"; body?: unknown; raw_body?: string; status: number; answer: unknown };

describe("the publish protocol", () => {
  beforeEach(async () => {
    await reset("main", "reset");
    await reset("replay", "reset");
  });

  it.each(vectors.cases.map((c) => [c.name, c.steps as Step[]] as const))(
    "every contract vector of row_store_protocol.json gives its status and answer: %s",
    async (_name, steps) => {
      let base: number | null = null;
      for (const step of steps) {
        const [method, path] = step.call.split(" ");
        const r = await call(method, numbered(path, base === null ? 0 : base), {
          auth: step.auth,
          body: withSchema(step.body),
          raw: step.raw_body,
        });
        const answer = (await r.json()) as Record<string, unknown>;
        if (base === null && r.status === 200 && "publish" in answer) base = answer.publish as number;
        const got = Object.fromEntries(Object.entries(answer).filter(([k]) => !IGNORED.has(k)));
        expect([r.status, got], step.call).toEqual([step.status, expected(step.answer, base === null ? 0 : base)]);
      }
    },
  );

  it("a boolean column is stored as 0 or 1", async () => {
    await load({
      teams: [
        row("teams", "254", "254", { team: 254, active: 1 }, "{}"),
        row("teams", "1678", "1678", { team: 1678, active: 0 }, "{}"),
      ],
    });
    const stored = await runInDurableObject(rowStore(env, "main"), (_i, state) =>
      state.storage.sql.exec("SELECT k, typeof(active) AS kind, active FROM teams ORDER BY k").toArray(),
    );
    expect(stored).toEqual([
      { k: "1678", kind: "integer", active: 0 },
      { k: "254", kind: "integer", active: 1 },
    ]);
  });

  it("a batch is one transaction: a batch with one bad row writes none", async () => {
    // A row the protocol refuses: nothing of its batch is written.
    const opened = (await (await call("POST", "/_row-store/main/publish", { body: BEGIN })).json()) as { publish: number };
    const good = row("year", "2026", "2026\t2026", { year: 2026, cols: "{}" }, "{}");
    const bad = { ...row("year", "2025", "2025\t2025", { year: 2025, cols: "{}" }, "{}"), h: 7 };
    const refused = await call("POST", `/_row-store/main/publish/${opened.publish}/rows`, {
      body: { table: "year", upserts: [good, bad], deletes: [] },
    });
    expect(refused.status).toBe(400);
    // A write that fails inside the row store, after the first row of the batch was
    // written: the transaction leaves none of the batch.
    await runInDurableObject(rowStore(env, "main"), async (instance: RowStore, state) => {
      const sql = state.storage.sql;
      const exec = sql.exec.bind(sql);
      let inserts = 0;
      sql.exec = ((query: string, ...bindings: unknown[]) => {
        if (query.startsWith('INSERT INTO "year"') && ++inserts === 2) throw new Error("the disk is full");
        return exec(query, ...bindings);
      }) as typeof sql.exec;
      const second = { ...good, k: "2025", ord: "2025\t2025", cols: { year: 2025, cols: "{}" } };
      await expect(instance.publishRows(opened.publish, { table: "year", upserts: [good, second], deletes: [] })).rejects.toThrow(
        "the disk is full",
      );
      sql.exec = exec;
      expect(exec("SELECT count(*) AS n FROM year").one().n).toBe(0);
    });
  });

  it("a row store made with an older schema takes a batch of the newer one", async () => {
    // Phase 1 review, finding 7: a table made before a column was added gains it.
    await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      state.storage.sql.exec('ALTER TABLE "teams" DROP COLUMN "name"');
    });
    await load({ teams: [row("teams", "254", "254", { team: 254, name: "The Cheesy Poofs" }, "{}")] });
    const stored = await runInDurableObject(rowStore(env, "main"), (_i, state) =>
      state.storage.sql.exec('SELECT name FROM "teams" WHERE k = ?', "254").one(),
    );
    expect(stored).toEqual({ name: "The Cheesy Poofs" });
  });

  it("a table the schema cannot reach by adding columns makes every publish a 409 naming it", async () => {
    await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      state.storage.sql.exec('ALTER TABLE "teams" ADD COLUMN "gone" TEXT');
    });
    const r = await call("POST", "/_row-store/main/publish", { body: BEGIN });
    expect(r.status).toBe(409);
    expect(((await r.json()) as { detail: string }).detail).toContain("teams.gone is not in the schema");
    await runInDurableObject(rowStore(env, "main"), (_i, state) => {
      state.storage.sql.exec('ALTER TABLE "teams" DROP COLUMN "gone"');
    });
    expect((await call("POST", "/_row-store/main/publish", { body: BEGIN })).status).toBe(200);
  });

  it("every stub is got through `rowStore`, which passes `locationHint: enam`", async () => {
    const got: unknown[] = [];
    const fake = {
      ROW_STORE: {
        idFromName: (name: string) => `id:${name}`,
        get: (id: unknown, options: unknown) => {
          got.push([id, options]);
          return {};
        },
      },
    } as unknown as Env;
    rowStore(fake, "main");
    rowStore(fake, "replay");
    expect(got).toEqual([
      ["id:main", { locationHint: "enam" }],
      ["id:replay", { locationHint: "enam" }],
    ]);
    // No other module of the Worker gets a stub of its own.
    const sources = import.meta.glob("../../src/**/*.ts", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    const getters = Object.entries(sources)
      .filter(([, text]) => /ROW_STORE\.(get|getByName|idFromName|newUniqueId)\(/.test(text))
      .map(([file]) => file);
    expect(getters).toEqual(["../../src/row_store.ts"]);
    expect(Object.keys(sources).length).toBeGreaterThan(5);
  });
});
