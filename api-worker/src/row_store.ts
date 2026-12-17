// The row store: a SQLite-backed Durable Object (interfaces, sections 3, 5 and 7.2).
// Step 0 makes its tables; unit W1 builds its methods.
import { DurableObject } from "cloudflare:workers";
import { ddl } from "./schema";
import type { BeginBody, Env, Meta, ReadAnswer, ReadRequest, RowsBody, StoreName } from "./types";

export class RowStore extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    for (const statement of ddl()) ctx.storage.sql.exec(statement);
  }

  async publishBegin(body: BeginBody): Promise<{ publish: number; in_force: number }> {
    throw new Error("not built");
  }

  async publishRows(
    n: number,
    body: RowsBody,
  ): Promise<{ upserted: number; deleted: number; rows_written: number }> {
    throw new Error("not built");
  }

  async publishCommit(n: number): Promise<{ publish: number }> {
    throw new Error("not built");
  }

  async check(table: string, year: number | null): Promise<{ count: number; checksum: string }> {
    throw new Error("not built");
  }

  async keys(table: string, year: number | null): Promise<[string, string][]> {
    throw new Error("not built");
  }

  async meta(): Promise<Meta> {
    throw new Error("not built");
  }

  async inForce(): Promise<number> {
    throw new Error("not built");
  }

  async read(req: ReadRequest): Promise<ReadAnswer> {
    throw new Error("not built");
  }
}

// Every stub of a row store is got here, with the eastern North America hint
// (an object never moves once created; the hint matters at its first request).
export function rowStore(env: Env, name: StoreName): DurableObjectStub<RowStore> {
  return env.ROW_STORE.get(env.ROW_STORE.idFromName(name), { locationHint: "enam" });
}
