// What the Records page reads (the Records interface, sections 2 and 3): one source per
// view, a record file at its fixed address or, for a match board with a week, a region or
// a Comp Level chosen, the mirror's server. Erasable TypeScript; it imports only other
// import-free modules, by their .ts path. Tested by tests/recordsReads.test.mjs.
//
// `readRecordsView` is the page's first read, in the form of the functions of
// `pageReads.ts` (one function per page kind, given `read`), so that intent reads and head
// starts can call the same function.
import type { Fetched } from "./fetched";
import type { Freshness } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { OWN_WINDOWS, SETTLED } from "./store.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { noteworthyPath } from "./serverQuery.ts";

export const recordsPaths = {
  holders: (year: number) => `records/${year}/holders`,
  matches: (year: number) => `records/${year}/matches`,
  // The team boards' pairs: the first 30 of every ranking, and every qualifying team.
  teams: (year: number) => `records/${year}/teams`,
  teamsFull: (year: number) => `records/${year}/teams_full`,
  regions: (year: number) => `records/${year}/regions`,
  allTeams: () => "records/all/teams",
  allTeamsFull: () => "records/all/teams_full",
};

export type ServerFilters = {
  country: string | null;
  state: string | null;
  district: string | null;
  elim: string | null;
  week: number | null;
};

export type RecordsSource =
  | { kind: "file"; path: string }
  | { kind: "server"; year: number; filters: ServerFilters };

// What of the open view decides its source: the board's key and group (null: the All
// records view) and the parameters of its address.
type BoardLike = { group: "match" | "team" | "region" } | null;
type ViewParams = {
  year: number | "all";
  week: number | null;
  country: string | null;
  state: string | null;
  district: string | null;
  playoff: string | null;
};

// A team board reads the first-30 file of its pair unless a region is set, when it reads
// the file of every qualifying team and narrows it; a view never reads both.
export function recordsSource(board: BoardLike, p: ViewParams, currYear: number): RecordsSource {
  const region = p.country !== null || p.state !== null || p.district !== null;
  if (p.year === "all") {
    if (board?.group !== "team") throw new Error("records: All time is a team board's");
    return { kind: "file", path: region ? recordsPaths.allTeamsFull() : recordsPaths.allTeams() };
  }
  const year = p.year;
  void currYear;
  if (board === null) return { kind: "file", path: recordsPaths.holders(year) };
  if (board.group === "team") {
    return { kind: "file", path: region ? recordsPaths.teamsFull(year) : recordsPaths.teams(year) };
  }
  if (board.group === "region") return { kind: "file", path: recordsPaths.regions(year) };
  const filtered = p.week !== null || p.country !== null || p.state !== null || p.district !== null || p.playoff !== null;
  if (!filtered) return { kind: "file", path: recordsPaths.matches(year) };
  return {
    kind: "server",
    year,
    filters: { country: p.country, state: p.state, district: p.district, elim: p.playoff, week: p.week },
  };
}

// The current season's files and All time hold their windows (`unsettled`); every other
// season's files are settled (the details' freshness table).
export function recordsFreshness(path: string, currYear: number): Freshness<unknown> {
  if (path.startsWith("records/all/") || path.startsWith(`records/${currYear}/`)) return OWN_WINDOWS;
  return SETTLED;
}

// One key per source: results of a page are kept by it.
export function sourceKey(s: RecordsSource): string {
  return s.kind === "file" ? s.path : `server:${noteworthyPath(s.year, s.filters)}`;
}

// The server's answer as the page reads it: its `records` key (the nine boards for these
// filters). A failed answer stays as it is; an answer without `records` is missing, so the
// page shows the status line (with the answer's path) and never an empty board.
export function answerRecords<T>(answer: Fetched<unknown>, path: string): Fetched<T> {
  if (answer.status !== "ok") return answer as Fetched<T>;
  const records = (answer.data as { records?: unknown } | null)?.records;
  if (!records || typeof records !== "object") return { status: "missing", path, httpStatus: 200 };
  return { status: "ok", data: records as T };
}

export type RecordsReadDeps = {
  currYear: number;
  read: <T>(path: string, freshness: Freshness<T>) => Promise<Fetched<T>>;
  readServer: (year: number, filters: ServerFilters) => Promise<Fetched<unknown>>;
};

// The view's one read.
export async function readRecordsView<T>(s: RecordsSource, deps: RecordsReadDeps): Promise<Fetched<T>> {
  if (s.kind === "file") return deps.read<T>(s.path, recordsFreshness(s.path, deps.currYear) as Freshness<T>);
  const path = noteworthyPath(s.year, s.filters);
  if (path === null) throw new Error("records: a server read with no filter");
  return answerRecords<T>(await deps.readServer(s.year, s.filters), path);
}
