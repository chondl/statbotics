// The live answer comparison (interfaces, section 9.3).
//
//   node --import tsx api-worker/scripts/compare-live.ts --a <origin> --b <origin> \
//       --requests <file>… [--headers]
//
// Each request line of the files (path and query) is asked of both origins, one at a time,
// and the two answers judged by equalUnderTies (src/compare). A difference is asked again
// once of both: a publish between the two asks is not a difference when the second answers
// agree. Prints one line per difference and the summary
// `compare-live: N requests, E equal, T equal under ties, D differ`; the exit status is 1
// when D > 0. With --headers it also prints, for the first request of each route family,
// every response header that differs between the two, other than the ones the API Worker
// adds on purpose (interfaces 7.1).
import { equalUnderTies } from "../src/compare";
import type { Answer, Verdict } from "../src/types";

export type Io = {
  readFile: (name: string) => Promise<string>;
  fetch: (input: string) => Promise<Response>;
  print: (line: string) => void;
};

// Headers the API Worker adds on purpose (interfaces 7.1).
const ADDED_ON_PURPOSE = new Set([
  "x-statbotics-release",
  "x-row-store-query-ms",
  "x-row-store-age-ms",
  "x-row-store-idle-ms",
]);

const USAGE = "usage: compare-live --a <origin> --b <origin> --requests <file>… [--headers]";
const VALUE_CHARS = 200;

// A request's route family, as the server's latency lines name it (api_lines.family).
const ENTITIES: Record<string, string> = {
  team: "team", teams: "teams", team_year: "team_year", team_years: "team_year",
  event: "event", events: "event", team_event: "team_event", team_events: "team_event",
  match: "match", matches: "match", team_match: "team_match", team_matches: "team_match",
  year: "year", years: "year",
};

export function family(path: string): string {
  if (path.startsWith("/v3/site/noteworthy_matches")) return "noteworthy";
  if (path.startsWith("/v3/site/upcoming_matches")) return "upcoming";
  const m = /^\/v3\/([a-z_]+)(\/|$)/.exec(path);
  return (m && ENTITIES[m[1]]) || "other";
}

type Args = { a: string; b: string; requests: string[]; headers: boolean };

function parseArgs(argv: string[]): Args {
  const args: Partial<Args> = { requests: [], headers: false };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--a" || arg === "--b") {
      args[arg === "--a" ? "a" : "b"] = argv[++i];
    } else if (arg === "--requests") {
      while (i + 1 < argv.length && !argv[i + 1].startsWith("--")) args.requests!.push(argv[++i]);
    } else if (arg === "--headers") {
      args.headers = true;
    } else {
      throw new Error(`compare-live: unknown argument ${arg}; ${USAGE}`);
    }
  }
  if (!args.a || !args.b || args.requests!.length === 0) throw new Error(USAGE);
  return args as Args;
}

async function ask(io: Io, origin: string, request: string): Promise<{ answer: Answer; headers: Headers }> {
  const r = await io.fetch(origin.replace(/\/$/, "") + request);
  const body = await r.text();
  const contentType = r.headers.get("content-type");
  return { answer: { status: r.status, contentType: contentType === null ? "(absent)" : contentType, body }, headers: r.headers };
}

const cut = (v: string | undefined) => (v === undefined ? "(absent)" : v.slice(0, VALUE_CHARS));

function differenceLine(request: string, v: Verdict): string {
  const pointer = v.pointer === undefined ? "-" : v.pointer === "" ? '""' : v.pointer;
  return `differ ${request} ${pointer} a=${cut(v.a)} b=${cut(v.b)}`;
}

export async function main(argv: string[], io: Io = nodeIo()): Promise<number> {
  const args = parseArgs(argv);
  const seen = new Set<string>();
  const requests: string[] = [];
  for (const file of args.requests) {
    for (const line of (await io.readFile(file)).split("\n")) {
      if (line !== "" && !seen.has(line)) {
        seen.add(line);
        requests.push(line);
      }
    }
  }
  const counts = { equal: 0, ties: 0, differ: 0 };
  const families = new Set<string>();
  for (const request of requests) {
    const url = new URL(request, "https://request.invalid");
    let a = await ask(io, args.a, request);
    let b = await ask(io, args.b, request);
    let verdict = equalUnderTies(url, a.answer, b.answer);
    if (verdict.kind === "differ") {
      a = await ask(io, args.a, request);
      b = await ask(io, args.b, request);
      verdict = equalUnderTies(url, a.answer, b.answer);
    }
    counts[verdict.kind] += 1;
    if (verdict.kind === "differ") io.print(differenceLine(request, verdict));
    const fam = family(url.pathname);
    if (args.headers && !families.has(fam)) {
      families.add(fam);
      const names = new Set([...a.headers.keys(), ...b.headers.keys()]);
      for (const name of [...names].sort()) {
        if (ADDED_ON_PURPOSE.has(name)) continue;
        const va = a.headers.get(name);
        const vb = b.headers.get(name);
        if (va !== vb) io.print(`header ${fam} ${request} ${name}: a=${va ?? "(absent)"} b=${vb ?? "(absent)"}`);
      }
    }
  }
  io.print(
    `compare-live: ${requests.length} requests, ${counts.equal} equal, ${counts.ties} equal under ties, ${counts.differ} differ`,
  );
  return counts.differ > 0 ? 1 : 0;
}

type NodeProcess = { argv: string[]; exitCode?: number };
const proc = (globalThis as { process?: NodeProcess }).process;

function nodeIo(): Io {
  return {
    readFile: async (name) => {
      // node:fs, named at run time so the Worker's type set (no Node types) checks this file.
      const fs = (await import(/* @vite-ignore */ ["node", "fs/promises"].join(":"))) as {
        readFile: (path: string, encoding: "utf8") => Promise<string>;
      };
      return fs.readFile(name, "utf8");
    },
    fetch: (input) => fetch(input),
    print: (line) => console.log(line),
  };
}

// Run as a script (node --import tsx …/compare-live.ts …), not when imported by the tests.
if (proc !== undefined && proc.argv[1] !== undefined && proc.argv[1].endsWith("compare-live.ts")) {
  proc.exitCode = await main(proc.argv.slice(2));
}
