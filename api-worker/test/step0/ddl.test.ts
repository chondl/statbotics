// The row store makes its tables from the schema both sides read (interfaces, section 3).
import { env, runInDurableObject } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { rowStore } from "../../src/row_store";
import { SCHEMA, storedColumns, TABLE_NAMES } from "../../src/schema";

type Info = { name: string; type: string; notnull: number; pk: number };

describe("the row store's tables", () => {
  it("the DDL makes the six tables and meta from schema.json, and the row store's side index", async () => {
    const stub = rowStore(env, "main");
    await runInDurableObject(stub, (_instance, state) => {
      const sql = state.storage.sql;
      const tables = sql
        .exec<{ name: string }>("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '\\_%' ESCAPE '\\' ORDER BY name")
        .toArray()
        .map((r) => r.name);
      expect(tables).toEqual([...TABLE_NAMES, "meta", "side_index"].sort());
      for (const table of TABLE_NAMES) {
        const info = sql.exec<Info>(`PRAGMA table_info("${table}")`).toArray();
        const names = info.map((c) => c.name);
        expect(names).toEqual(["rid", "k", "ord", ...storedColumns(table).map(([c]) => c), "h", "body"]);
        expect(names.length).toBeLessThanOrEqual(100);
        const kinds = Object.fromEntries(info.map((c) => [c.name, c.type]));
        for (const [c, kind] of storedColumns(table)) {
          const want = kind === "float" ? "REAL" : kind === "int" || kind === "bool" ? "INTEGER" : "TEXT";
          expect(kinds[c]).toBe(want);
        }
        const indexes = sql
          .exec<{ name: string }>(`SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = '${table}' AND sql IS NOT NULL`)
          .toArray()
          .map((r) => r.name)
          .sort();
        expect(indexes).toEqual(SCHEMA.tables[table].indexes.map((i) => `${table}_${i.join("_")}`).sort());
      }
    });
  });

  it("the DDL can run again on a row store that has its tables", async () => {
    const stub = rowStore(env, "replay");
    await runInDurableObject(stub, async (instance, state) => {
      const { ddl } = await import("../../src/schema");
      for (const statement of ddl()) state.storage.sql.exec(statement);
      expect(state.storage.sql.exec("SELECT count(*) AS n FROM meta").one().n).toBe(0);
    });
  });
});
