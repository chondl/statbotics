// The row store's tables, from the schema both sides read
// (backend/src/row_store/schema.json; interfaces, section 3).
import schemaJson from "../../backend/src/row_store/schema.json";

export type Kind = "int" | "bool" | "float" | "str" | "enum" | "json";
export type Column = [string, Kind];
export type Table = {
  tablename: string;
  seasonal: boolean;
  columns: Column[];
  stored: Column[];
  indexes: string[][];
};
export type Schema = { schema: number; tables: Record<string, Table>; extra: Record<string, Column[]> };

export const SCHEMA = schemaJson as unknown as Schema;
export const TABLE_NAMES: readonly string[] = Object.keys(SCHEMA.tables);

const SQL_TYPE: Record<Kind, string> = {
  int: "INTEGER",
  bool: "INTEGER",
  float: "REAL",
  str: "TEXT",
  enum: "TEXT",
  json: "TEXT",
};

const quote = (name: string) => `"${name.replaceAll('"', '""')}"`;

// The columns stored for a table besides rid, k, ord, h and body: its own, then any extra.
export function storedColumns(table: string): Column[] {
  const extra = Object.entries(SCHEMA.extra)
    .filter(([name]) => name === table)
    .flatMap(([, cols]) => cols);
  return [...SCHEMA.tables[table].stored, ...extra];
}

// Every statement that makes the row store's tables, indexes and meta; each may run again.
export function ddl(): string[] {
  const out: string[] = [];
  for (const name of TABLE_NAMES) {
    const cols = storedColumns(name).map(([c, kind]) => `${quote(c)} ${SQL_TYPE[kind]}`);
    out.push(
      `CREATE TABLE IF NOT EXISTS ${quote(name)} (rid INTEGER PRIMARY KEY, k TEXT NOT NULL UNIQUE, ` +
        `ord TEXT NOT NULL, ${cols.join(", ")}, h TEXT NOT NULL, body TEXT NOT NULL)`,
    );
    for (const index of SCHEMA.tables[name].indexes) {
      out.push(
        `CREATE INDEX IF NOT EXISTS ${quote(`${name}_${index.join("_")}`)} ON ${quote(name)} ` +
          `(${index.map(quote).join(", ")})`,
      );
    }
  }
  out.push("CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)");
  return out;
}
