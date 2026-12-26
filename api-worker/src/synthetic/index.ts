// The synthetic test's generator and classifier
// (docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "The generator"
// and "How results are classified"). Pure: no clock, no randomness, no network, so the
// runner (a Node script) and the suite (the Worker's runtime) load it alike.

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

export const PARTS: readonly PartName[] = [
  "lookups",
  "parameters",
  "pairs",
  "metrics",
  "walks",
  "seasons",
  "entities",
  "http",
  "http-legacy",
  "bursts",
  "idle",
  "publish",
];

export type RequestLine = {
  part: PartName;
  id: string;
  method: string;
  path: string;
  query: string;
  headers: [string, string][];
  sides: "both" | "worker";
  walk?: { key: string; page: number; limit: number };
  // The status the answer must have, where the catalogue says it: every line of the publish
  // part and the bursts part's lines of the bursting and second clients, whose answers are
  // judged by it (404 for a lettered team, 200 otherwise; a 429 is never their status).
  status?: number;
};

export type TableName = "team_years" | "events" | "team_events" | "matches" | "teams" | "year";
export const TABLE_NAMES: readonly TableName[] = ["team_years", "events", "team_events", "matches", "teams", "year"];

// A list request's filter (its query, `metric`, `limit` and `offset` left out) and how many
// rows it holds when the catalogue was made.
export type Scope = { query: string; rows: number };

// The entities and scopes a profile uses (api-worker/scripts/synthetic/catalogue.json for
// the production profile, made by `make synthetic-catalogue`; fixture-catalogue.json for the
// fixture profile, the API fixture's entities). The synthetic test document's "The
// catalogue" says what each holds.
export type Catalogue = {
  seasons: { first: number; shortened: number; absent: number; previous: number; current: number; next: number };
  teams: {
    famous: number[];
    highest: number;
    no_events: number;
    offseason_only: number;
    lettered: number[];
    israeli: number;
    norcal: number;
    socal: number;
  };
  events: {
    regional: string;
    district: string;
    district_cmp: string;
    champs_div: string;
    einstein: string;
    offseason: string;
    israeli: string;
    no_matches: string;
    no_playoffs: string;
    busiest: string;
  };
  // A team of each event named above, as [team, event].
  team_events: [number, string][];
  // A match by what it is: `qm`, `ef`, `qf`, `sf`, `f`, `replayed`, `unplayed`; only those
  // the tables hold.
  matches: Record<string, string>;
  // For each text filter, its values with the most and the fewest rows; `spaced`, a value
  // with a space in it.
  filters: { country: string[]; state: string[]; district: string[]; spaced: string };
  // Every district of the previous season.
  districts: string[];
  // Filter values all true of one row (`team`, `year`, `event`, `country`, `state`,
  // `district`, `type`, `week`, `elim`, `active`), and the same filters of another row that
  // shares none of them.
  anchor: Record<string, string>;
  apart: Record<string, string>;
  // Per table, a scope of 200 to 400 rows that is not a district filter through events (the
  // whole table where it is smaller).
  walk_scopes: Record<TableName, Scope>;
  // A district scope through events, for the two routes that filter so.
  district_scopes: { team_events: Scope; matches: Scope };
  // One team across every season: its rows in each list that takes `team`.
  team_scope: { team: number; rows: { team_years: number; team_events: number; matches: number } };
  // The previous season's rows of the two bulk walks.
  bulk: { matches: number; team_years: number };
  // Every table's rows across every season.
  table_rows: Record<TableName, number>;
};

// The row store's schema as backend/src/row_store/schema.json holds it.
export type Schema = { tables: Record<string, { columns: [string, string][] }>; extra: Record<string, [string, string][]> };

export type Observed = {
  status: number;
  headers: [string, string][];
  body: Uint8Array;
  headersMs: number;
  endMs: number;
  // The address the side asked (its host), which a slash redirect of the API Worker names.
  host: string;
};

export type Classification = {
  kind: "equal" | "ties" | "order_undefined" | "server_defect" | "unstable" | "worker_defect";
  signature?: string;
  evidence?: "publish" | "server_varies";
  pointer?: string;
  detail?: string;
};

export { generate, partCounts } from "./generate";
export { classify, judgeAfterCommit, judgeAgain, judgeWalk, ALLOWED_HEADERS } from "./classify";
export type { Again } from "./classify";
