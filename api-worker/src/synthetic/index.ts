// The synthetic test's generator and classifier
// (docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "The generator"
// and "How results are classified"). Written as a skeleton at phase 3's step 0; unit S1
// builds it. Pure: no clock, no randomness, no network.

export type PartName =
  | "lookups"
  | "parameters"
  | "pairs"
  | "metrics"
  | "walks"
  | "seasons"
  | "entities"
  | "http"
  | "http-legacy"
  | "bursts"
  | "idle"
  | "publish";

export type RequestLine = {
  part: PartName;
  id: string;
  method: string;
  path: string;
  query: string;
  headers: [string, string][];
  sides: "both" | "worker";
  walk?: { key: string; page: number; limit: number };
};

// The entities and scopes a profile uses (api-worker/scripts/synthetic/catalogue.json).
export type Catalogue = Record<string, unknown>;
// The row store's schema as backend/src/row_store/schema.json holds it.
export type Schema = { tables: Record<string, { columns: [string, string][] }> };

export type Observed = {
  status: number;
  headers: [string, string][];
  body: Uint8Array;
  headersMs: number;
  endMs: number;
};

export type Classification = {
  kind: "equal" | "ties" | "order_undefined" | "server_defect" | "unstable" | "worker_defect";
  signature?: string;
  evidence?: "publish" | "server_varies";
  pointer?: string;
  detail?: string;
};

export function generate(profile: "production" | "fixture", catalogue: Catalogue, schema: Schema): RequestLine[] {
  void profile;
  void catalogue;
  void schema;
  throw new Error("not built");
}

export function classify(
  line: RequestLine,
  a: Observed,
  b: Observed,
  sortValueOf?: (key: string) => unknown,
): Classification {
  void line;
  void a;
  void b;
  void sortValueOf;
  throw new Error("not built");
}

export function judgeWalk(
  lines: RequestLine[],
  a: Observed[],
  b: Observed[],
  sortValueOf?: (key: string) => unknown,
): Classification {
  void lines;
  void a;
  void b;
  void sortValueOf;
  throw new Error("not built");
}
