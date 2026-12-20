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
export type Schema = {
  schema: number;
  // The column version (backend/src/row_store/schema.py `columns_version`): each publish's
  // opening carries the pipeline's, and a different one is refused.
  version: string;
  tables: Record<string, Table>;
  extra: Record<string, Column[]>;
};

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

// The columns every table holds besides its stored ones.
const OWN_COLUMNS: Record<string, string> = { rid: "INTEGER", k: "TEXT", ord: "TEXT", h: "TEXT", body: "TEXT" };

// Brings tables made with an older schema to this one: a stored column a table lacks is
// added (empty until the next fill or publish writes it). What cannot be applied this way,
// a column the schema no longer has or one of another type, is returned, and the row
// store refuses every publish naming it until the tables are made again.
export function reconcile(sql: SqlStorage): string[] {
  const problems: string[] = [];
  for (const name of TABLE_NAMES) {
    const have = new Map(
      sql
        .exec<{ name: string; type: string }>(`SELECT name, type FROM pragma_table_info(?)`, name)
        .toArray()
        .map((c) => [c.name, c.type.toUpperCase()]),
    );
    const want = new Map<string, string>(Object.entries(OWN_COLUMNS));
    for (const [c, kind] of storedColumns(name)) want.set(c, SQL_TYPE[kind]);
    for (const [c, type] of want) {
      if (!have.has(c)) sql.exec(`ALTER TABLE ${quote(name)} ADD COLUMN ${quote(c)} ${type}`);
      else if (have.get(c) !== type) problems.push(`${name}.${c} is ${have.get(c)}, the schema's ${type}`);
    }
    for (const c of have.keys()) {
      if (!want.has(c)) problems.push(`${name}.${c} is not in the schema`);
    }
  }
  return problems;
}

// The columns of a table that an index of the row store holds (its key `k` aside, which an
// upsert never changes): an upsert that leaves them unchanged writes none of its indexes.
export function indexedColumns(table: string): ReadonlySet<string> {
  return new Set(SCHEMA.tables[table].indexes.flat());
}

/**
 * The side index: the row store's own table of a filter's value → the rows holding it, for
 * the public routes' filters that no index of the schema serves and that would otherwise
 * read every row of a season or more (the burst findings, "The row store's filters"). Each
 * filter is a route parameter and the columns it matches: `team` of `matches` is any of the
 * six team columns. The row store keeps it on every row it writes, and fills it for the
 * rows it already holds in bounded steps (`RowStore.alarm`). The pipeline sends nothing for
 * it.
 */
export const SIDE_FILTERS: Readonly<Record<string, Readonly<Record<string, readonly string[]>>>> = {
  matches: { team: ["red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3"] },
  team_events: { district: ["district"], state: ["state"], type: ["type"], country: ["country"] },
  team_years: { district: ["district"], state: ["state"], country: ["country"] },
  teams: { district: ["district"], state: ["state"], country: ["country"] },
};
// The tables the side index serves, in the order their existing rows are filled.
export const SIDE_TABLES: readonly string[] = Object.keys(SIDE_FILTERS);
export const SIDE_INDEX_DDL =
  "CREATE TABLE IF NOT EXISTS side_index (tbl TEXT NOT NULL, col TEXT NOT NULL, val NOT NULL, " +
  "yr INTEGER NOT NULL, rid INTEGER NOT NULL, PRIMARY KEY (tbl, col, val, yr, rid)) WITHOUT ROWID";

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
  out.push(SIDE_INDEX_DDL);
  return out;
}
