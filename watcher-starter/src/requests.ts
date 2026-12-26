// The request list, the grant's side (the watcher-in-production plan, interface 7; the contract
// backend/tests/data/watcher_requests_contract.json, which the rig's adder
// docs/superpowers/rig/deploy/requests_list.py is held to as well). `watcher/requests.json` in the
// private bucket is how a make target or writer-switch asks the production grant for a past-season
// run or a resynchronisation, and how writer-switch (or the rehearsal's watcher-remove) asks it to
// stand down (grant.ts, `standDown`) before the starter is removed. The grant takes every entry at an alarm into its own storage and
// writes the list back without them, over the ETag it read (grant.ts, `takeRequests`). A list or
// an entry that breaks the contract is refused whole, never read in part.

export const REQUESTS_KEY = "watcher/requests.json";
export const REQUESTS_SCHEMA = 1;
const FIRST_SEASON = 2002;
const FIELDS = ["at", "by", "close", "id", "kind", "rows_only", "year"];
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const ISO = /^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$/;

export type Request = {
  id: string;
  kind: "past-season" | "resync" | "stand-down";
  year: number | null;
  close: boolean;
  rows_only: boolean;
  by: string;
  at: string;
};

export type RequestList = { schema: 1; requests: Request[] };

export class BadRequests extends Error {}

function sameKeys(o: object, keys: string[]): boolean {
  return JSON.stringify(Object.keys(o).sort()) === JSON.stringify(keys);
}

function entryProblem(e: unknown): string | null {
  if (typeof e !== "object" || e === null || Array.isArray(e) || !sameKeys(e, FIELDS)) {
    return `a request's fields are not ${FIELDS.join(", ")}`;
  }
  const r = e as Record<string, unknown>;
  if (typeof r.id !== "string" || !UUID.test(r.id)) return `id ${JSON.stringify(r.id)} is not a UUID`;
  if (r.kind !== "past-season" && r.kind !== "resync" && r.kind !== "stand-down") {
    return `kind ${JSON.stringify(r.kind)} is not past-season, resync or stand-down`;
  }
  if (typeof r.close !== "boolean" || typeof r.rows_only !== "boolean") return "close and rows_only must be true or false";
  if (r.kind === "stand-down" && r.by !== "writer-switch" && r.by !== "watcher-remove") {
    return `a stand-down is asked only by writer-switch or watcher-remove, not ${JSON.stringify(r.by)}`;
  }
  if ((r.kind === "resync" || r.kind === "stand-down") && (r.year !== null || r.close || r.rows_only)) {
    return `a ${r.kind} has no year, close or rows_only`;
  }
  if (r.kind === "past-season") {
    if (typeof r.year !== "number" || !Number.isInteger(r.year) || r.year < FIRST_SEASON) {
      return `year ${JSON.stringify(r.year)} is not a season from ${FIRST_SEASON}`;
    }
    if (r.close && r.rows_only) return "close and rows_only together";
  }
  if (typeof r.by !== "string" || r.by === "") return "by is empty";
  if (typeof r.at !== "string" || !ISO.test(r.at)) return `at ${JSON.stringify(r.at)} is not a UTC time`;
  return null;
}

export type ReadList = { list: RequestList; etag: string };

// The list in the private bucket with the ETag read, or null when there is none; BadRequests
// for a list that breaks the contract.
export async function readRequests(bucket: R2Bucket): Promise<ReadList | null> {
  const o = await bucket.get(REQUESTS_KEY);
  if (o === null) return null;
  return { list: parseRequests(await o.text()), etag: o.etag };
}

// Writes the list read back without the entries `taken`, over the ETag read. False when the
// list changed since (the rig added an entry): it is left as it is, and the next alarm reads it
// again.
export async function writeBack(bucket: R2Bucket, read: ReadList, taken: Set<string>): Promise<boolean> {
  const left: RequestList = { schema: REQUESTS_SCHEMA, requests: read.list.requests.filter((r) => !taken.has(r.id)) };
  const put = await bucket.put(REQUESTS_KEY, JSON.stringify(left), {
    onlyIf: { etagMatches: read.etag },
    httpMetadata: { contentType: "application/json" },
  });
  return put !== null;
}

// The list stored at REQUESTS_KEY, checked; BadRequests naming the first fault otherwise.
export function parseRequests(text: string): RequestList {
  let obj: unknown;
  try {
    obj = JSON.parse(text);
  } catch (e) {
    throw new BadRequests(`${REQUESTS_KEY}: not JSON (${(e as Error).message})`);
  }
  if (typeof obj !== "object" || obj === null || Array.isArray(obj) || !sameKeys(obj, ["requests", "schema"])) {
    throw new BadRequests(`${REQUESTS_KEY}: not an object of schema and requests`);
  }
  const list = obj as { schema: unknown; requests: unknown };
  if (list.schema !== REQUESTS_SCHEMA) throw new BadRequests(`${REQUESTS_KEY}: schema ${JSON.stringify(list.schema)} is not 1`);
  if (!Array.isArray(list.requests)) throw new BadRequests(`${REQUESTS_KEY}: requests is not a list`);
  for (const e of list.requests) {
    const problem = entryProblem(e);
    if (problem !== null) throw new BadRequests(`${REQUESTS_KEY}: ${problem}`);
  }
  const ids = (list.requests as Request[]).map((r) => r.id);
  if (new Set(ids).size !== ids.length) throw new BadRequests(`${REQUESTS_KEY}: the same id twice`);
  return list as RequestList;
}
