// One measured burst at an API address (the burst findings,
// docs/superpowers/plans/2026-12-17-server-on-cloudflare-burst-findings.md).
//
//   node api-worker/scripts/burst-measure.ts --base <origin> [--bulk 8] [--lookups 21] [--cached 4] [--cached-at 5500]
//     [--sorts 0] [--lookups-at 0]
//
// A burst is sent at once from one client (the user agent `statbotics-burst-measure`):
// `--bulk` pages of 1,000 matches and `--lookups` small lookups (a team's matches in a
// season, a team's season), all chosen at random so that the cache is unlikely to hold
// any of them (a page another run asked under the same publish number is a cache answer,
// seen by its time and its missing row store headers). Beside it, `--cached` requests from
// another client (the user agent `statbotics-burst-other`), whose answers the cache holds:
// each is asked once first, then again `--cached-at` ms into the burst. At most 33 requests
// are in flight. Prints one line per answer in the order they finished, with the row
// store's headers where the address sends them (the test address), then each kind's
// median, 90% and max, and the burst's start and end, the window to read the API Worker's
// lines for (`make limits-table`, `make sentry-recent-logs`).
//
// `--sorts` adds whole-table sorts of the matches (a random metric of the leaf page, offset
// and direction, so the cache holds none), which the row store reads in steps (the
// whole-table sorts findings, option (e1)); `--lookups-at` sends the lookups that many ms
// after the burst's start, so they arrive while the sorts are read. It then prints how many
// lookups were answered before the last sort ended: the steps let queued calls run at
// Cloudflare if nearly all were, each within about one step of its start.
export type Kind = "bulk" | "lookup" | "cached" | "sort";
export type Planned = { kind: Kind; path: string; delayMs: number; userAgent: string };
export type Measured = Planned & {
  startMs: number;
  ms: number;
  status: number;
  bytes: number;
  ageMs: string | null;
  idleMs: string | null;
  rowsRead: string | null;
};

export type Io = {
  fetch: (url: string, init: { headers: Record<string, string> }) => Promise<Response>;
  now: () => number;
  sleep: (ms: number) => Promise<void>;
  random: () => number;
  print: (line: string) => void;
};

export const MAX_IN_FLIGHT = 33;
export const BURST_AGENT = "statbotics-burst-measure";
export const OTHER_AGENT = "statbotics-burst-other";
// Longer than the isolates' 5 s hold of the publish number (src/cache.ts IN_FORCE_TTL_MS).
export const AGE_PAST_HOLD_MS = 6000;
// When the other client's cached requests are sent, from the burst's start: the burst's own
// requests make every isolate they reach read the publish number at the start, so a cached
// request meets an isolate whose number is past its hold only once that reading is 5 s old.
export const CACHED_AT_MS = 5500;
const SEASONS = [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024, 2025];
const CACHED_PATHS = ["/v3/team/254", "/v3/team/1678", "/v3/team/6238", "/v3/year/2025", "/v3/team/118", "/v3/team/2056"];

function pick<T>(xs: readonly T[], random: () => number): T {
  return xs[Math.floor(random() * xs.length)];
}

// Columns of the matches near the start of a row: a sort by one reads the table's leaf pages
// (the whole-table sorts findings, "The cause").
const SORT_METRICS = ["key", "time", "red_score", "blue_score", "epa_win_prob"];

/**
 * The burst's requests: whole-table sorts, bulk pages and lookups at once (the lookups
 * `lookupsAtMs` later), then the other client's cached ones.
 */
export function plan(bulk: number, lookups: number, cached: number, random: () => number, cachedAtMs = CACHED_AT_MS, sorts = 0, lookupsAtMs = 0): Planned[] {
  if (sorts + bulk + lookups + cached > MAX_IN_FLIGHT) throw new Error(`at most ${MAX_IN_FLIGHT} requests in flight`);
  if (cached > CACHED_PATHS.length) throw new Error(`at most ${CACHED_PATHS.length} cached requests`);
  const out: Planned[] = [];
  for (let i = 0; i < sorts; i++) {
    const metric = pick(SORT_METRICS, random);
    const offset = Math.floor(random() * 100_000);
    const order = random() < 0.5 ? "true" : "false";
    out.push({ kind: "sort", path: `/v3/matches?metric=${metric}&ascending=${order}&limit=100&offset=${offset}`, delayMs: 0, userAgent: BURST_AGENT });
  }
  for (let i = 0; i < bulk; i++) {
    const year = pick(SEASONS, random);
    const offset = 1000 * Math.floor(random() * 10);
    const order = random() < 0.5 ? "true" : "false";
    out.push({ kind: "bulk", path: `/v3/matches?year=${year}&metric=time&ascending=${order}&limit=1000&offset=${offset}`, delayMs: 0, userAgent: BURST_AGENT });
  }
  for (let i = 0; i < lookups; i++) {
    const team = 1 + Math.floor(random() * 9999);
    const year = pick(SEASONS, random);
    const path = i % 2 === 0 ? `/v3/matches?team=${team}&year=${year}` : `/v3/team_year/${team}/${year}`;
    out.push({ kind: "lookup", path, delayMs: lookupsAtMs, userAgent: BURST_AGENT });
  }
  for (let i = 0; i < cached; i++) out.push({ kind: "cached", path: CACHED_PATHS[i], delayMs: cachedAtMs, userAgent: OTHER_AGENT });
  return out;
}

function quantile(sorted: number[], q: number): number {
  return sorted[Math.min(sorted.length - 1, Math.max(0, Math.ceil(q * sorted.length) - 1))];
}

/** Each kind's count, median, 90% and max, in milliseconds. */
export function summary(measured: Measured[]): string[] {
  const out: string[] = [];
  for (const kind of ["sort", "bulk", "lookup", "cached"] as Kind[]) {
    const ms = measured.filter((m) => m.kind === kind).map((m) => m.ms).sort((a, b) => a - b);
    if (ms.length === 0) continue;
    out.push(`burst-measure: ${kind} n=${ms.length} median ${quantile(ms, 0.5)} ms, 90% ${quantile(ms, 0.9)} ms, max ${ms[ms.length - 1]} ms`);
  }
  const sorts = measured.filter((m) => m.kind === "sort");
  const lookups = measured.filter((m) => m.kind === "lookup");
  if (sorts.length > 0 && lookups.length > 0) {
    // Only a lookup sent while a sort still ran says anything: each is judged by its own
    // time against the time the sorts still had to run when it was sent.
    const sortsEnd = Math.max(...sorts.map((m) => m.startMs + m.ms));
    const during = lookups.filter((m) => m.startMs < sortsEnd);
    if (during.length === 0) {
      out.push(`burst-measure: every lookup was sent after the last sort ended (at ${sortsEnd} ms): nothing measured; send them earlier (LOOKUPS_AT)`);
    } else {
      const before = during.filter((m) => m.ms < sortsEnd - m.startMs).length;
      const longest = Math.max(...during.map((m) => m.ms));
      out.push(
        `burst-measure: lookups sent while a sort ran: ${during.length} of ${lookups.length}; answered before the last sort ended: ${before} of ${during.length}; their longest ${longest} ms`,
      );
    }
  }
  return out;
}

async function one(io: Io, base: string, p: Planned, t0: number): Promise<Measured> {
  await io.sleep(p.delayMs);
  const startMs = io.now() - t0;
  const r = await io.fetch(`${base}${p.path}`, { headers: { "user-agent": p.userAgent } });
  const body = await r.arrayBuffer();
  return {
    ...p,
    startMs,
    ms: io.now() - t0 - startMs,
    status: r.status,
    bytes: body.byteLength,
    ageMs: r.headers.get("x-row-store-age-ms"),
    idleMs: r.headers.get("x-row-store-idle-ms"),
    rowsRead: r.headers.get("x-row-store-rows-read"),
  };
}

export async function run(io: Io, base: string, bulk: number, lookups: number, cached: number, cachedAtMs = CACHED_AT_MS, sorts = 0, lookupsAtMs = 0): Promise<Measured[]> {
  const planned = plan(bulk, lookups, cached, io.random, cachedAtMs, sorts, lookupsAtMs);
  // The other client's answers are put in the cache first, then left until the publish
  // number every isolate holds is older than its hold.
  for (const p of planned.filter((x) => x.kind === "cached")) {
    const r = await io.fetch(`${base}${p.path}`, { headers: { "user-agent": p.userAgent } });
    await r.arrayBuffer();
  }
  if (cached > 0) await io.sleep(AGE_PAST_HOLD_MS);
  const t0 = io.now();
  io.print(`burst-measure: start ${new Date(t0).toISOString()}`);
  const measured = await Promise.all(planned.map((p) => one(io, base, p, t0)));
  const done = [...measured].sort((a, b) => a.startMs + a.ms - (b.startMs + b.ms));
  for (const m of done) {
    const store = m.ageMs === null ? "" : ` age_ms=${m.ageMs} idle_ms=${m.idleMs} rows_read=${m.rowsRead}`;
    io.print(`${String(m.startMs).padStart(5)} +${String(m.ms).padStart(5)} ms ${m.status} ${m.kind.padEnd(6)} ${String(m.bytes).padStart(8)} B${store} ${m.path}`);
  }
  for (const line of summary(measured)) io.print(line);
  io.print(`burst-measure: end ${new Date(io.now()).toISOString()}`);
  return measured;
}

function argOf(argv: string[], name: string, fallback: number | null): number | string {
  const i = argv.indexOf(name);
  if (i === -1) {
    if (fallback === null) throw new Error(`burst-measure: ${name} is required`);
    return fallback;
  }
  return argv[i + 1];
}

async function main(argv: string[]): Promise<void> {
  const base = String(argOf(argv, "--base", null)).replace(/\/$/, "");
  const io: Io = {
    fetch: (url, init) => fetch(url, init),
    now: () => Date.now(),
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    random: Math.random,
    print: (line) => console.log(line),
  };
  await run(
    io,
    base,
    Number(argOf(argv, "--bulk", 8)),
    Number(argOf(argv, "--lookups", 21)),
    Number(argOf(argv, "--cached", 4)),
    Number(argOf(argv, "--cached-at", CACHED_AT_MS)),
    Number(argOf(argv, "--sorts", 0)),
    Number(argOf(argv, "--lookups-at", 0)),
  );
}

// Run as a script, not when imported by the tests (as compare-live.ts).
type NodeProcess = { argv: string[]; exitCode?: number };
const proc = (globalThis as { process?: NodeProcess }).process;
if (proc !== undefined && proc.argv[1] !== undefined && proc.argv[1].endsWith("burst-measure.ts")) {
  await main(proc.argv.slice(2));
}
