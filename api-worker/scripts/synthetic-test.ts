// The synthetic test's runner
// (docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "Size and
// length", "How results are classified", "Latency", "The pass condition" and "The Makefile
// target and its output").
//
//   node --import tsx api-worker/scripts/synthetic-test.ts --server <the server's own address> \
//       --public <primary API address> --legacy <legacy API address> --worker <test address> \
//       --catalogue <file> --window <HH-HH> --project <Google project> [--part <part>] [--resume <run file>]
//   node --import tsx api-worker/scripts/synthetic-test.ts --make-catalogue --server <the server's own address> \
//       --catalogue <file>
//   node --import tsx api-worker/scripts/synthetic-test.ts --count --catalogue <file>
//   node --import tsx api-worker/scripts/synthetic-test.ts --fixture-lines
//
// Side A is the server: its own address, but for the HTTP part the primary API address (as
// clients meet it). Side B is the API Worker at the test address. Side A is asked one request
// at a time, side B at the same moment; after each answer of side A the runner waits twice
// that answer's time and at least 0.25 s. A part that asks the server runs only inside the
// window (Pacific hours) and stops at its end, writing where; the run also stops when the
// median of side A's last 20 answers in a part is over three times the part's baseline (the
// median of its first 20) or three of its last 20 are 5xx or no answer. `--resume <run file>`
// goes on from the line after the last one written. `--window-override <note>` runs this
// invocation at any hour on the owner's word, the note (who said it and when) written to the
// run file first; the stop rule still holds. No pipeline path is ever sent to the
// server: `askServer` refuses it.
//
// One JSON line per request line is appended to the run file
// (docs/superpowers/rig/deploy/synthetic-runs/<UTC time>-<release 12>.jsonl); the summary is
// printed last and the exit status is 1 unless the verdict is pass. The row store's token
// (for its publish number) and the copy token (for the legacy slice's forward-test headers)
// are read from Google's secret store into the process and sent in headers only.
import schemaJson from "../../backend/src/row_store/schema.json";
import { IN_FORCE_MAX_AGE_MS } from "../src/cache_bound";
import { orderUndefined, rowKey, SORT_VALUES_MAX_KEYS, type WholeLists } from "../src/compare";
import {
  classify,
  generate,
  judgeAfterCommit,
  judgeAgain,
  judgeWalk,
  partCounts,
  PARTS,
  type Again,
  type Catalogue,
  type Classification,
  type Observed,
  type PartName,
  type RequestLine,
  type Schema,
} from "../src/synthetic";
import { bodyText, header, lineUrl } from "../src/synthetic/classify";
import {
  APP_BURST,
  BURSTS,
  burstRole,
  CLIENT_IN_FLIGHT,
  OVER_LIMIT_BURST,
  OVER_LIMIT_MOST,
  PAGE_BURSTS,
  PUBLISH_LOOKUPS,
  PUBLISH_PAGES,
  QUEUE_WAIT_MS,
} from "../src/synthetic/generate";
import { isPipelinePath } from "../src/synthetic/routes";
import { makeCatalogue } from "./synthetic/make-catalogue";

export type RunnerIo = {
  readFile: (name: string) => Promise<string>;
  fetch: (input: string, init?: RequestInit) => Promise<Response>;
  print: (line: string) => void;
  // The wall clock, for the window and the run file's times.
  now: () => number;
  // A clock that never runs backwards, in ms, for durations: an answer's times, the publish
  // watch's intervals. The wall clock can step back (a time sync), which once gave -27 ms.
  mono: () => number;
  sleep: (ms: number) => Promise<void>;
  // Added by unit S1 to the step 0 skeleton: the run file is written line by line, the
  // fixture's lines and the catalogue are written whole, and the two tokens are read from
  // Google's secret store (`gcloud secrets versions access latest`) into the process.
  appendFile: (name: string, text: string) => Promise<void>;
  writeFile: (name: string, text: string) => Promise<void>;
  secret: (project: string, name: string) => Promise<string>;
};

export const USER_AGENT = "statbotics-synthetic-test/1";
export const RUNS_DIR = "docs/superpowers/rig/deploy/synthetic-runs";
export const FIXTURE_CATALOGUE = "api-worker/scripts/synthetic/fixture-catalogue.json";
export const FIXTURE_LINES = "api-worker/scripts/synthetic/fixture-lines.jsonl";
const ROW_STORE_SECRET = "row-store-token";
const COPY_SECRET = "copy-token";

// Pacing and the stop rule (the synthetic test document, "Pacing" and "The stop rule").
export const MIN_PAUSE_MS = 250;
const PAUSE_FACTOR = 2;
const STOP_WINDOW = 20;
const STOP_SLOWER = 3;
const STOP_FAILED = 3;
// A whole list is read this many rows a page (the routes' largest limit).
const WHOLE_PAGE = 1000;
// The stop rule's size bands: every answer under SMALL_BYTES in one band (its size does not
// change its time), then bands doubling in size.
const SMALL_BYTES = 4096;
function sizeBand(bytes: number): number {
  return bytes < SMALL_BYTES ? 0 : Math.floor(Math.log2(bytes / SMALL_BYTES)) + 1;
}
function bandName(band: number): string {
  if (band === 0) return `under ${SMALL_BYTES / 1024} KB`;
  return `${(SMALL_BYTES * 2 ** (band - 1)) / 1024} to ${(SMALL_BYTES * 2 ** band) / 1024} KB`;
}

// What the slowness rule compares like with like: the route (a path's first two segments,
// so a one-row route's keys do not part it) and the size band. Routes differ in cost at one
// size (Sun 2026-12-20: a first sort of `/v3/years` about 500 ms, an `/v3/events` page of the
// same size about 170 ms, the server healthy).
export function slownessKey(path: string, bytes: number): string {
  return `${path.split("/").slice(0, 3).join("/")} ${bandName(sizeBand(bytes))}`;
}

// The slowness stop for the latest answer, or undefined: the median of the last STOP_WINDOW
// answers of its key over STOP_SLOWER times the median of the first STOP_WINDOW of that key.
export function slowness(ms: readonly number[], keys: readonly string[]): { key: string; baseline: number; recent: number } | undefined {
  const key = keys[keys.length - 1];
  const mine = ms.filter((_, i) => keys[i] === key);
  if (mine.length < STOP_WINDOW) return undefined;
  const baseline = median(mine.slice(0, STOP_WINDOW));
  const recent = median(mine.slice(-STOP_WINDOW));
  return recent > STOP_SLOWER * baseline ? { key, baseline, recent } : undefined;
}
// The server defects whose 5xx the request alone explains: not counted by the stop rule.
const EXPLAINS_5XX: ReadonlySet<string> = new Set(["path-integer-too-large"]);
// A side that has not answered within this is "no answer".
export const NO_ANSWER_MS = 60_000;
// Asked again: three times, 2 s apart; the publish watch reads the row store every 2 s and
// asks a request again 6 s after a commit, within the cache's bound, and once the bound has
// passed (IN_FORCE_MAX_AGE_MS, the API Worker's own); the idle part's two pauses.
const AGAIN_TIMES = 3;
const AGAIN_GAP_MS = 2_000;
export const META_EVERY_MS = 2_000;
// While the run only waits in the publish part, the meta is read every 0.25 s: a publish of
// few rows is open for under a second (`send_s` 0.9 s on Fri 2026-12-25 15:44 PT) and fell
// between two reads 2 s apart.
export const PUBLISH_WAIT_EVERY_MS = 250;
const AFTER_COMMIT_MS = 6_000;
export const IDLE_PAUSE_MS = 10 * 60_000;
const SECOND_CLIENT_EVERY_MS = 100;
// The owner's lines: 2 s for ordinary requests, 5 s for bulk pages, to the last byte.
export const ORDINARY_MS = 2_000;
export const BULK_MS = 5_000;

const USAGE =
  "usage: synthetic-test --server <origin> --public <origin> --legacy <origin> --worker <origin> --catalogue <file> " +
  "--window <HH-HH> --project <id> [--part <part>] [--resume <run file>] [--window-override <note>] | --make-catalogue --server <origin> --catalogue <file> " +
  "| --count --catalogue <file> | --fixture-lines";

type Args = {
  server?: string;
  public?: string;
  legacy?: string;
  worker?: string;
  catalogue?: string;
  window?: string;
  project?: string;
  part?: PartName;
  resume?: string;
  // `--window-override <note>`: the owner's word that this invocation runs outside the window
  // (who said it and when). Recorded in the run file before any request; it holds for this
  // invocation only, so a later resume keeps to the recorded window again.
  "window-override"?: string;
  mode: "run" | "make-catalogue" | "count" | "fixture-lines";
};

const VALUED = ["--server", "--public", "--legacy", "--worker", "--catalogue", "--window", "--project", "--part", "--resume", "--window-override"];

function parseArgs(argv: string[]): Args {
  const args: Args = { mode: "run" };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--make-catalogue") args.mode = "make-catalogue";
    else if (arg === "--count") args.mode = "count";
    else if (arg === "--fixture-lines") args.mode = "fixture-lines";
    else if (VALUED.includes(arg)) {
      const value = argv[++i];
      if (value === undefined || value === "") throw new Error(`synthetic-test: ${arg} needs a value; ${USAGE}`);
      (args as Record<string, string>)[arg.slice(2)] = value;
    } else throw new Error(`synthetic-test: unknown argument ${arg}; ${USAGE}`);
  }
  if (args.part !== undefined && !PARTS.includes(args.part)) throw new Error(`synthetic-test: no part ${args.part}; the parts: ${PARTS.join(", ")}`);
  const need = (names: (keyof Args)[]) => {
    const missing = names.filter((n) => args[n] === undefined);
    if (missing.length > 0) throw new Error(`synthetic-test: missing ${missing.map((n) => `--${n}`).join(", ")}; ${USAGE}`);
  };
  if (args.mode === "run") need(["server", "public", "legacy", "worker", "catalogue", "window", "project"]);
  if (args.mode === "make-catalogue") need(["server", "catalogue"]);
  if (args.mode === "count") need(["catalogue"]);
  return args;
}

// The window, in Pacific hours: [start, end), across midnight when end < start.
export function parseWindow(text: string): { start: number; end: number } {
  const m = /^(\d{2})-(\d{2})$/.exec(text);
  if (m === null) throw new Error(`synthetic-test: --window ${text} is not HH-HH`);
  const [start, end] = [Number(m[1]), Number(m[2])];
  if (start > 23 || end > 24 || start === end) throw new Error(`synthetic-test: --window ${text} is no window of hours`);
  return { start, end };
}

const PACIFIC_HOUR = new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", hour: "2-digit", hourCycle: "h23" });

export function pacificHour(ms: number): number {
  return Number(PACIFIC_HOUR.format(new Date(ms)));
}

function inWindow(w: { start: number; end: number }, ms: number): boolean {
  const h = pacificHour(ms);
  return w.start < w.end ? h >= w.start && h < w.end : h >= w.start || h < w.end;
}

const median = (xs: number[]): number => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length % 2 === 1 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2;
};

export function percentile(xs: number[], p: number): number {
  const s = [...xs].sort((a, b) => a - b);
  return s[Math.max(0, Math.ceil((p / 100) * s.length) - 1)];
}

async function sha256(bytes: Uint8Array): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return [...digest].map((x) => x.toString(16).padStart(2, "0")).join("");
}

// What the run file keeps of one answer.
type Kept = { status: number; headers: [string, string][]; sha256: string; headers_ms: number; end_ms: number; location?: string };

export type RunLine = {
  id: string;
  part: PartName;
  method: string;
  path: string;
  query: string;
  sides: "both" | "worker" | "legacy";
  a: Kept | null;
  b: Kept;
  class: Classification["kind"] | "asked";
  signature?: string;
  evidence?: string;
  pointer?: string;
  detail?: string;
  again?: number;
  publish?: number;
  // A read after a publish's commit: the time from the commit seen to the read's sending.
  after_commit_ms?: number;
  bulk: boolean;
  // A line of the bursts part: when its burst started (the latest start of a burst holds,
  // so a burst asked again on a resume is judged whole), and when the request was sent, in ms
  // from its burst's start.
  burst_at?: string;
  started_ms?: number;
};
type StopLine = { stop: string; at: string; reason: string; time: string };
// The run file's first line: the window the run started in, which every resume keeps to, and
// the moment it started, from which the bursts part's requests are made (`runOf`).
type WindowLine = { window: string; time: string };
// A line written when an invocation runs outside the run's window on the owner's word: the
// window overridden, the owner's note (who said it and when), and when the invocation began.
type OverrideLine = { window_overridden: string; note: string; time: string };
// Every hour: the window of an invocation that carries `--window-override`.
const ALL_HOURS = { start: 0, end: 24 };

/** The run's value for the generator: the minute the run started, from its window line's time. */
export function runOf(time: string): number {
  const ms = Date.parse(time);
  if (Number.isNaN(ms)) throw new Error(`synthetic-test: the run file's start ${time} is no time`);
  return Math.floor(ms / 60_000);
}

async function kept(o: Observed): Promise<Kept> {
  const k: Kept = { status: o.status, headers: o.headers, sha256: await sha256(o.body), headers_ms: o.headersMs, end_ms: o.endMs };
  const ray = header(o, "cf-ray");
  if (ray !== undefined) k.location = ray.split("-").at(-1);
  return k;
}

// Lines asked at most CLIENT_IN_FLIGHT at a time, the next sent as one is answered: one
// client within its limit. Every one of `lines`, then lines of `supply` while `wanted()`
// holds. The answers in the order they came.
async function withinLimit<T>(
  lines: readonly RequestLine[],
  ask: (l: RequestLine) => Promise<T>,
  supply: readonly RequestLine[] = [],
  wanted: () => boolean = () => false,
): Promise<T[]> {
  const out: T[] = [];
  let next = 0;
  let more = 0;
  const take = (): RequestLine | undefined => {
    if (next < lines.length) return lines[next++];
    if (more < supply.length && wanted()) return supply[more++];
    return undefined;
  };
  const one = async (): Promise<void> => {
    for (let l = take(); l !== undefined; l = take()) out.push(await ask(l));
  };
  await Promise.all(Array.from({ length: Math.min(CLIENT_IN_FLIGHT, lines.length + supply.length) }, one));
  return out;
}

// An answer the row store made (its timing headers; `fromRowStore` for a run line).
function observedFromRowStore(o: Observed): boolean {
  return header(o, "x-row-store-rows-read") !== undefined;
}

/**
 * How many requests of the over-limit client must wait in its queue so that the last of them
 * cannot be let through within the queue's QUEUE_WAIT_MS: the queue lets one through as each
 * request in flight is answered, so at `perSecond` answers a second it lets through
 * perSecond × QUEUE_WAIT_MS / 1000 in that time; OVER_LIMIT_MARGIN times as many wait.
 */
export function overLimitWaiting(perSecond: number): number {
  return Math.ceil(OVER_LIMIT_MARGIN * perSecond * (QUEUE_WAIT_MS / 1000));
}
export const OVER_LIMIT_MARGIN = 2;
// The over-limit client's rate of answers is read over the burst and over its last 5 s, the
// higher of the two, so a rate that rises as its sorts give way to pages is seen at once.
const RATE_WINDOW_MS = 5_000;

// A line's position in its part, from its id (`<part>/<position>`).
function lineIndex(line: { id: string }): number {
  return Number(line.id.split("/")[1]);
}

function isBulk(line: RequestLine): boolean {
  const url = lineUrl(line);
  return url.searchParams.getAll("limit").at(-1) === "1000";
}

class Stopped extends Error {
  constructor(readonly at: string, readonly reason: string) {
    super(`stopped at ${at}: ${reason}`);
  }
}

class Runner {
  private records: (RunLine | StopLine)[] = [];
  private aTimes = new Map<PartName, { ms: number[]; failed: boolean[]; key: string[] }>();
  private tokens = new Map<string, string>();
  private lastMeta = -Infinity;
  // The publish watch: the publish open, when its commit was seen, the request asked again,
  // the publishes seen; the previous publish's answer to that request (asked when the publish
  // was seen opening), and whether the read within the cache's bound was asked; the publish
  // number in force and since when the watch has seen it so.
  private watch: {
    open: number | null;
    committedAt: number | null;
    reaskLine: RequestLine | null;
    seen: number[];
    previous: Observed | null;
    withinAsked: boolean;
    inForce: { n: number; since: number } | null;
  } = {
    open: null,
    committedAt: null,
    reaskLine: null,
    seen: [],
    previous: null,
    withinAsked: false,
    inForce: null,
  };
  sortReads = 0;

  constructor(
    private io: RunnerIo,
    private args: Args,
    private runFile: string,
    private window: { start: number; end: number },
    private publishLines: RequestLine[],
  ) {}

  private async token(name: string): Promise<string> {
    const held = this.tokens.get(name);
    if (held !== undefined) return held;
    const value = (await this.io.secret(this.args.project as string, name)).trim();
    if (value === "") throw new Error(`synthetic-test: Google's latest version of ${name} is empty`);
    this.tokens.set(name, value);
    return value;
  }

  async write(record: RunLine | StopLine): Promise<void> {
    this.records.push(record);
    await this.io.appendFile(this.runFile, JSON.stringify(record) + "\n");
  }

  // A burst's records in one write, so a run that ends meanwhile leaves the burst whole or
  // not at all.
  async writeAll(records: RunLine[]): Promise<void> {
    this.records.push(...records);
    await this.io.appendFile(this.runFile, records.map((r) => JSON.stringify(r) + "\n").join(""));
  }

  resumeFrom(records: (RunLine | StopLine)[]): void {
    this.records.push(...records);
  }

  get all(): readonly (RunLine | StopLine)[] {
    return this.records;
  }

  // One request to one origin, timed to its headers and its last byte. No answer within
  // NO_ANSWER_MS, or a failed connection, is status 0: the classification counts it (a
  // server's is `transient-5xx` when the later asks agree; the API Worker's is a defect).
  async ask(origin: string, line: RequestLine, extra: [string, string][] = []): Promise<Observed> {
    const headers = new Headers();
    headers.set("user-agent", USER_AGENT);
    for (const [k, v] of [...line.headers, ...extra]) headers.set(k, v);
    const url = `${origin.replace(/\/$/, "")}${line.path}${line.query === "" ? "" : `?${line.query}`}`;
    const host = new URL(origin).host;
    const started = this.io.mono();
    // One timer a request, cleared once its answer is read: a timer left to run out holds
    // for 60 s, and thousands of them pile up (Cloudflare's runtime refuses past 10,000).
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(new Error(`no answer within ${NO_ANSWER_MS} ms`)), NO_ANSWER_MS);
    try {
      let response: Response;
      try {
        response = await this.io.fetch(url, { method: line.method, headers, redirect: "manual", signal: abort.signal });
      } catch (e) {
        const ms = this.io.mono() - started;
        return { status: 0, headers: [["x-synthetic-no-answer", String(e).slice(0, 200)]], body: new Uint8Array(), headersMs: ms, endMs: ms, host };
      }
      const headersMs = this.io.mono() - started;
      const body = new Uint8Array(await response.arrayBuffer());
      const endMs = this.io.mono() - started;
      return { status: response.status, headers: [...response.headers], body, headersMs, endMs, host };
    } finally {
      clearTimeout(timer);
    }
  }

  // The server is asked only here: never a pipeline path, and each answer paced.
  async askServer(origin: string, line: RequestLine): Promise<Observed> {
    // The one guard of the pass condition's item 7: a pipeline path is refused here, before
    // any request, so none can reach the server.
    if (isPipelinePath(line.path)) {
      throw new Error(`synthetic-test: ${line.id} ${line.path} is a pipeline path; it is never sent to the server`);
    }
    const o = await this.ask(origin, line);
    const times = this.aTimes.get(line.part) ?? { ms: [], failed: [], key: [] };
    times.ms.push(o.endMs);
    times.failed.push(o.status === 0 || o.status >= 500);
    times.key.push(slownessKey(line.path, o.body.length));
    this.aTimes.set(line.part, times);
    await this.pause(Math.max(MIN_PAUSE_MS, PAUSE_FACTOR * o.endMs));
    return o;
  }

  // Both sides at the same moment; side A paced after its answer.
  async askBoth(line: RequestLine): Promise<{ a: Observed; b: Observed }> {
    const serverOrigin = line.part === "http" ? (this.args.public as string) : (this.args.server as string);
    const [a, b] = await Promise.all([this.askServer(serverOrigin, line), this.ask(this.args.worker as string, line)]);
    return { a, b };
  }

  checkStop(part: PartName, at: string): void {
    const t = this.aTimes.get(part);
    if (t === undefined) return;
    const lastFailed = t.failed.slice(-STOP_WINDOW).filter(Boolean).length;
    if (lastFailed >= STOP_FAILED) throw new Stopped(at, `${lastFailed} of the server's last ${STOP_WINDOW} answers were 5xx or none`);
    // Slowness is judged among answers of the latest answer's route and size band: the
    // server's time grows with its answer's size (a 1 MB list takes 1.5 s where an empty one
    // takes 0.2 s, Sat 2026-12-19) and differs by route, so only like answers show whether
    // it is slowing.
    const slow = slowness(t.ms, t.key);
    if (slow !== undefined) {
      throw new Stopped(at, `the median of the server's last ${STOP_WINDOW} answers of ${slow.key}, ${Math.round(slow.recent)} ms, is over ${STOP_SLOWER} times the part's baseline for those of ${Math.round(slow.baseline)} ms`);
    }
  }

  checkWindow(at: string): void {
    if (!inWindow(this.window, this.io.now())) throw new Stopped(at, `the window ${this.args.window} PT ended`);
  }

  // A pause in steps of at most META_EVERY_MS, watching for publishes meanwhile.
  async pause(ms: number): Promise<void> {
    let left = ms;
    while (left > 0) {
      const step = Math.min(left, META_EVERY_MS);
      await this.io.sleep(step);
      left -= step;
      if (left > 0) await this.watchPublish();
    }
  }

  async meta(): Promise<{ in_force: number; writing: number | null }> {
    const token = await this.token(ROW_STORE_SECRET);
    const r = await this.io.fetch(`${(this.args.worker as string).replace(/\/$/, "")}/_row-store/main/meta`, {
      headers: { authorization: `Bearer ${token}`, "user-agent": USER_AGENT },
    });
    const text = await r.text();
    if (r.status !== 200) throw new Error(`synthetic-test: the row store's meta answered ${r.status}: ${text.slice(0, 200).replaceAll(token, "[removed]")}`);
    return JSON.parse(text) as { in_force: number; writing: number | null };
  }

  // The publish part (the synthetic test document, "The parts"): every 2 s the row store's
  // meta; while a publish is open, 20 lookups and 5 bulk pages, and the previous publish's
  // answer to a request asked before the publish; 6 s after its commit that request asked
  // again of both sides (within the cache's bound), and again once the bound has passed.
  async watchPublish(every: number = META_EVERY_MS): Promise<void> {
    if (this.args.part !== undefined && this.args.part !== "publish") return;
    // The watch asks the server (its later read), whose pause would watch again.
    if (this.watching) return;
    const now = this.io.mono();
    if (now - this.lastMeta < every) return;
    this.lastMeta = now;
    this.watching = true;
    try {
      await this.watchOnce(now);
    } finally {
      this.watching = false;
    }
  }

  private watching = false;

  private async watchOnce(now: number): Promise<void> {
    const w = this.watch;
    if (w.reaskLine === null) {
      w.reaskLine = this.publishLines[this.publishLines.length - 1];
      await this.ask(this.args.worker as string, w.reaskLine);
    }
    if (w.committedAt !== null) {
      const since = now - w.committedAt;
      const n = w.open as number;
      if (!w.withinAsked) {
        // Within the cache's bound: the new publish's answer or the previous publish's.
        if (since < AFTER_COMMIT_MS) return;
        const line = { ...w.reaskLine, id: `${w.reaskLine.id}@${n}` };
        const { a, b } = await this.askBoth(line);
        const first = await this.withSortValues(line, a, b, classify(line, a, b));
        const c = judgeAfterCommit(line, { a, b, sinceCommitMs: since, previous: w.previous }, first.sortValueOf);
        await this.record(line, a, b, c, { publish: n, after_commit_ms: since });
        if (c.kind === "unstable") this.io.print(`synthetic-test: publish ${n}: ${c.detail ?? ""}`.slice(0, 600));
        w.withinAsked = true;
        return;
      }
      // Once the bound has passed: only the new publish's answer, judged as every other line.
      if (since < IN_FORCE_MAX_AGE_MS) return;
      const line = { ...w.reaskLine, id: `${w.reaskLine.id}@${n}/bound` };
      const publishBefore = await this.publishNumber();
      const { a, b } = await this.askBoth(line);
      const { c, again } = await this.judged(line, a, b, publishBefore);
      await this.record(line, a, b, c, again > 0 ? { publish: n, again, after_commit_ms: since } : { publish: n, after_commit_ms: since });
      w.seen.push(n);
      w.open = null;
      w.committedAt = null;
      w.previous = null;
      w.withinAsked = false;
      return;
    }
    const meta = await this.meta();
    if (w.inForce === null || w.inForce.n !== meta.in_force) w.inForce = { n: meta.in_force, since: now };
    if (w.open === null && meta.writing !== null && !w.seen.includes(meta.writing)) {
      w.open = meta.writing;
      // The previous publish's answer: only once it has been in force for the whole bound
      // (as the watch saw it) is every isolate's number that publish's.
      if (now - w.inForce.since >= IN_FORCE_MAX_AGE_MS) {
        const line = { ...w.reaskLine, id: `${w.reaskLine.id}@${w.open}/previous` };
        w.previous = await this.ask(this.args.worker as string, line);
        await this.recordWorkerOnly(line, w.previous, { publish: w.open });
      }
      for (const l of this.publishLines.slice(0, PUBLISH_LOOKUPS + PUBLISH_PAGES)) {
        const line = { ...l, id: `${l.id}@${w.open}` };
        const b = await this.ask(this.args.worker as string, line);
        await this.recordWorkerOnly(line, b, { publish: w.open });
      }
    }
    if (w.open !== null && meta.writing !== w.open && meta.in_force >= w.open) w.committedAt = this.io.mono();
  }

  // The catalogue checked against production before the run asks anything else: each line of
  // the publish part, whose stated status no other part compares with the server, asked once
  // of the server's own address (paced) and of the test address, with no publish. Each must
  // answer the status its line states at both sides, and the two answers must agree (equal,
  // or equal under ties by the row store's sort values). Otherwise the catalogue names an
  // entity production no longer holds as it did (Fri 2026-12-25: its team with no events,
  // team 0, gone from the teams table), and the run refuses to start, naming every such
  // line, rather than failing at its end after a publish was spent on it.
  async checkCatalogue(lines: readonly RequestLine[]): Promise<void> {
    const stale: string[] = [];
    const asked = new Set<string>();
    for (const line of lines) {
      // A request the part asks twice (a team in two lookups) is checked once.
      const key = `${line.method} ${line.path}?${line.query}`;
      if (asked.has(key)) continue;
      asked.add(key);
      const a = await this.askServer(this.args.server as string, line);
      const b = await this.ask(this.args.worker as string, line);
      const c = (await this.withSortValues(line, a, b, classify(line, a, b))).c;
      const agree = c.kind === "equal" || c.kind === "ties";
      if (a.status !== line.status || b.status !== line.status || !agree) {
        stale.push(`${line.id} ${line.path}${line.query === "" ? "" : `?${line.query}`}: the server ${a.status}, the test address ${b.status}, its line states ${line.status}${agree ? "" : `; the sides differ (${c.detail ?? c.kind})`}`.slice(0, 400));
      }
    }
    if (stale.length > 0) {
      throw new Error(`synthetic-test: the catalogue is stale; the run does not start:\n  ${stale.join("\n  ")}\nmake the catalogue again (make synthetic-catalogue) and check in what changed`);
    }
    this.io.print(`synthetic-test: the catalogue holds: ${lines.length} lines of the publish part answered as stated at both sides`);
  }

  publishesSeen(): number {
    return this.watch.seen.length;
  }

  async record(line: RequestLine, a: Observed | null, b: Observed, c: Classification | "asked", more: Partial<RunLine> = {}): Promise<void> {
    const rec: RunLine = {
      id: line.id,
      part: line.part,
      method: line.method,
      path: line.path,
      query: line.query,
      sides: line.part === "http-legacy" ? "legacy" : line.sides,
      a: a === null ? null : await kept(a),
      b: await kept(b),
      class: c === "asked" ? "asked" : c.kind,
      bulk: isBulk(line),
      ...more,
    };
    if (c !== "asked") {
      if (c.signature !== undefined) rec.signature = c.signature;
      if (c.evidence !== undefined) rec.evidence = c.evidence;
      if (c.pointer !== undefined) rec.pointer = c.pointer;
      if (c.detail !== undefined) rec.detail = c.detail;
    }
    await this.write(rec);
    if (c !== "asked" && c.kind === "worker_defect") {
      this.io.print(`worker-defect ${line.id} ${line.method} ${line.path}${line.query === "" ? "" : `?${line.query.slice(0, 120)}`} ${c.pointer ?? "-"} ${c.detail ?? ""}`.slice(0, 600));
    }
    if (c !== "asked" && c.kind === "server_defect") this.io.print(`server-defect ${line.id} ${c.signature} ${c.detail ?? ""}`.slice(0, 600));
  }

  async recordWorkerOnly(line: RequestLine, b: Observed, more: Partial<RunLine> = {}): Promise<void> {
    await this.record(line, null, b, "asked", more);
  }

  // The record of a line asked of the test address alone, not yet written.
  async askedRecord(line: RequestLine, b: Observed, more: Partial<RunLine>): Promise<RunLine> {
    return { id: line.id, part: line.part, method: line.method, path: line.path, query: line.query, sides: line.sides, a: null, b: await kept(b), class: "asked", bulk: isBulk(line), ...more };
  }

  // The sort values of a list's rows, read from the test address (one read per 100 keys).
  async sortValues(line: RequestLine, bodies: string[]): Promise<(key: string) => unknown> {
    const url = lineUrl(line);
    const metric = url.searchParams.getAll("metric").at(-1) as string;
    const keys = new Set<string>();
    for (const body of bodies) {
      const rows = JSON.parse(body) as unknown[];
      for (const r of rows) {
        const k = rowKey(url.pathname, r);
        if (k !== undefined) keys.add(k);
      }
    }
    const values = new Map<string, unknown>();
    const all = [...keys];
    for (let i = 0; i < all.length; i += SORT_VALUES_MAX_KEYS) {
      const q = new URLSearchParams([["path", url.pathname], ["metric", metric]]);
      for (const k of all.slice(i, i + SORT_VALUES_MAX_KEYS)) q.append("key", k);
      this.sortReads += 1;
      const r = await this.io.fetch(`${(this.args.worker as string).replace(/\/$/, "")}/_compare/sort-values?${q}`, {
        headers: { "user-agent": USER_AGENT },
      });
      const text = await r.text();
      if (r.status !== 200) throw new Error(`synthetic-test: the sort values for ${line.id} answered ${r.status}: ${text.slice(0, 200)}`);
      for (const [k, v] of Object.entries((JSON.parse(text) as { values: Record<string, unknown> }).values)) values.set(k, v);
    }
    return (key) => values.get(key);
  }

  // A differing metric page is judged again with the row store's sort values.
  async withSortValues(line: RequestLine, a: Observed, b: Observed, c: Classification): Promise<{ c: Classification; sortValueOf?: (k: string) => unknown }> {
    const metric = lineUrl(line).searchParams.getAll("metric").at(-1);
    if (c.kind !== "worker_defect" || metric === undefined || a.status !== 200 || b.status !== 200) return { c };
    const bodies = [bodyText(a), bodyText(b)];
    if (!bodies.every((t) => t.startsWith("["))) return { c };
    const sortValueOf = await this.sortValues(line, bodies);
    return { c: classify(line, a, b, sortValueOf), sortValueOf };
  }

  // A differing page of a list whose order the server leaves to its plan (`/v3/matches` with
  // a district, `/v3/team_events` with a half, no metric) is judged again against both
  // sides' whole lists (interfaces 9.4, rule (c); the live differences, cause B), read as
  // `compare-live` reads them: the request without its limit and offset, 1,000 rows a page.
  // The server's pages are asked through its pacing and counted by the stop rule.
  async withWholeLists(line: RequestLine, a: Observed, b: Observed, c: Classification, sortValueOf?: (k: string) => unknown): Promise<Classification> {
    const url = lineUrl(line);
    if (c.kind !== "worker_defect" || a.status !== 200 || b.status !== 200 || url.searchParams.has("metric") || !orderUndefined(url)) return c;
    return classify(line, a, b, sortValueOf, await this.wholeLists(line));
  }

  // Both sides' whole lists of a line's request: without its limit and offset, WHOLE_PAGE
  // rows a page, the server's pages through its pacing.
  async wholeLists(line: RequestLine): Promise<WholeLists> {
    const url = lineUrl(line);
    const whole: WholeLists = { a: [], b: [] };
    const query = new URLSearchParams(url.search);
    query.delete("limit");
    query.delete("offset");
    for (const side of ["a", "b"] as const) {
      for (let offset = 0, page = 0; ; offset += WHOLE_PAGE, page += 1) {
        const q = new URLSearchParams(query);
        q.set("limit", String(WHOLE_PAGE));
        q.set("offset", String(offset));
        const pageLine: RequestLine = { ...line, id: `${line.id}#whole-${page}`, query: q.toString() };
        delete pageLine.walk;
        const o = side === "a" ? await this.askServer(this.args.server as string, pageLine) : await this.ask(this.args.worker as string, pageLine);
        if (o.status !== 200) throw new Error(`synthetic-test: the whole list of ${line.id} from side ${side.toUpperCase()} answered ${o.status}`);
        const rows = JSON.parse(bodyText(o)) as unknown[];
        whole[side].push(...rows);
        if (rows.length < WHOLE_PAGE) break;
      }
    }
    return whole;
  }

  // One line's answers of both sides judged: classified, with the row store's sort values
  // and both sides' whole lists where they decide, and asked again when it still differs.
  // Every line asked of both sides goes through here, the publish part's included.
  async judged(line: RequestLine, a: Observed, b: Observed, publishBefore: number): Promise<{ c: Classification; again: number }> {
    const first = await this.withSortValues(line, a, b, classify(line, a, b));
    let c = await this.withWholeLists(line, a, b, first.c, first.sortValueOf);
    if (c.kind !== "worker_defect" && c.signature !== "transient-5xx") return { c, again: 0 };
    const asks: Again[] = [];
    for (let i = 0; i < AGAIN_TIMES; i++) {
      await this.pause(AGAIN_GAP_MS);
      const before = await this.publishNumber();
      const x = await this.askBoth(line);
      asks.push({ publishBefore: before, a: x.a, b: x.b });
    }
    c = judgeAgain(line, { publishBefore, a, b }, asks, first.sortValueOf);
    return { c, again: AGAIN_TIMES };
  }

  // A line asked of both sides: classified, and asked again when it differs.
  async bothSides(line: RequestLine): Promise<void> {
    this.checkWindow(line.id);
    const publishBefore = await this.publishNumber();
    const from = this.aTimes.get(line.part)?.failed.length ?? 0;
    const { a, b } = await this.askBoth(line);
    const { c, again } = await this.judged(line, a, b, publishBefore);
    await this.record(line, a, b, c, again > 0 ? { again } : {});
    // The stop rule guards the server's health: a 5xx a listed server defect explains by the
    // request alone (the line's every ask) is not counted. `transient-5xx` is a stall, the
    // very thing the rule watches for, so it still counts.
    if (c.signature !== undefined && EXPLAINS_5XX.has(c.signature)) {
      const t = this.aTimes.get(line.part);
      if (t !== undefined) for (let i = from; i < t.failed.length; i++) t.failed[i] = false;
    }
    this.checkStop(line.part, line.id);
  }

  private async publishNumber(): Promise<number> {
    return (await this.meta()).in_force;
  }

  // One walk: its generated pages, then further pages while either side's last page is full.
  async walk(lines: RequestLine[]): Promise<void> {
    const pages = [...lines];
    const as: Observed[] = [];
    const bs: Observed[] = [];
    for (let i = 0; ; i++) {
      if (i >= pages.length) {
        const last = pages[pages.length - 1];
        const full = (o: Observed) => {
          const t = bodyText(o);
          return o.status === 200 && t.startsWith("[") && (JSON.parse(t) as unknown[]).length === (last.walk as { limit: number }).limit;
        };
        if (!full(as[as.length - 1]) && !full(bs[bs.length - 1])) break;
        const w = last.walk as { key: string; page: number; limit: number };
        const nextOffset = (w.page + 1) * w.limit;
        pages.push({
          ...last,
          id: `${lines[lines.length - 1].id}+${pages.length - lines.length + 1}`,
          query: last.query.replace(/offset=\d+$/, `offset=${nextOffset}`),
          walk: { ...w, page: w.page + 1 },
        });
      }
      this.checkWindow(pages[i].id);
      const { a, b } = await this.askBoth(pages[i]);
      as.push(a);
      bs.push(b);
      this.checkStop(pages[i].part, pages[i].id);
    }
    const metric = lineUrl(pages[0]).searchParams.getAll("metric").at(-1);
    const perPage = pages.map((p, i) => classify(p, as[i], bs[i]));
    let sortValueOf: ((k: string) => unknown) | undefined;
    const lists = [...as, ...bs].every((o) => o.status === 200 && bodyText(o).startsWith("["));
    if (metric !== undefined && lists && perPage.some((c) => c.kind === "worker_defect")) {
      sortValueOf = await this.sortValues(pages[0], [...as, ...bs].map(bodyText));
    }
    // A walk with no metric of a list whose order the server leaves to its plan, with a page
    // that differs: both sides' whole lists, by which judgeWalk tells an order the server
    // keeps from one it does not.
    let bothWhole: WholeLists | undefined;
    if (metric === undefined && lists && orderUndefined(lineUrl(pages[0])) && perPage.some((c) => c.kind === "worker_defect")) {
      bothWhole = await this.wholeLists(pages[0]);
    }
    const whole = judgeWalk(pages, as, bs, sortValueOf, bothWhole);
    for (let i = 0; i < pages.length; i++) {
      const own = sortValueOf === undefined ? perPage[i] : classify(pages[i], as[i], bs[i], sortValueOf);
      const c = own.kind === "equal" || (own.kind === "ties" && (whole.kind === "equal" || whole.kind === "ties")) ? own : whole;
      await this.record(pages[i], as[i], bs[i], c);
    }
  }

  async legacy(line: RequestLine): Promise<void> {
    const copyToken = await this.token(COPY_SECRET);
    const forward: [string, string][] = [
      ["x-statbotics-forward-test", copyToken],
      ["x-statbotics-forward-target", "test"],
    ];
    const [l, b] = await Promise.all([this.ask(this.args.legacy as string, line, forward), this.ask(this.args.worker as string, line)]);
    await this.record(line, l, b, classify(line, l, b));
    // Paced as side A is, so the runner's client stays well within the API Worker's own limits
    // (two requests a line at the test address, about 340 a minute against 600; the synthetic
    // test document, "Pacing").
    await this.pause(Math.max(MIN_PAUSE_MS, PAUSE_FACTOR * l.endMs));
  }

  // The bursts part (the synthetic test document, "The bursts and the limits"). Each burst's
  // own clients: in a page burst the bursting client, at most CLIENT_IN_FLIGHT at a time (its
  // limit, so none of its pages waits in the limits' queue); in the app burst the four app
  // clients together, each at most CLIENT_IN_FLIGHT at a time; in the over-limit burst the
  // over-limit client, past its limit. Beside each, the second client's lookups one at a time,
  // from the burst's start until its own clients have every answer.
  //
  // Each burst lasts by its own measure, never by a wait: the bursting client and each app
  // client ask every fixed line, then go on from their supply while the second client has
  // fewer than SECOND_FROM_ROW_STORE_MIN lookups from the row store, so the second client is
  // judged on enough lookups however fast the row store answers; the over-limit client sends
  // its fixed lines at once, then, as each answer comes, more from its supply while fewer of
  // its requests wait than the queue could let through in its 30 s at the rate its answers
  // come (`overLimitWaiting`), until one is refused; at most OVER_LIMIT_MOST in all, half its
  // budget, so every refusal is the queue's. A burst whose fixed own lines are all written
  // (`written`, on a resume) is not asked again; any other is asked whole.
  async bursts(lines: RequestLine[], written: ReadonlySet<string>): Promise<void> {
    const groups = new Map<number, RequestLine[]>();
    for (const l of lines) {
      const { burst } = burstRole(lineIndex(l));
      groups.set(burst, [...(groups.get(burst) ?? []), l]);
    }
    const worker = this.args.worker as string;
    for (const [n, burst] of [...groups].sort((x, y) => x[0] - y[0])) {
      const roleOf = (l: RequestLine) => burstRole(lineIndex(l));
      const fixed = burst.filter((l) => roleOf(l).client !== "second" && roleOf(l).more === undefined);
      const more = burst.filter((l) => roleOf(l).client !== "second" && roleOf(l).more === true);
      const supply = burst.filter((l) => roleOf(l).client === "second");
      if (fixed.every((l) => written.has(l.id))) continue;
      const burstAt = new Date(this.io.now()).toISOString();
      const t0 = this.io.mono();
      const timed = async (l: RequestLine): Promise<{ l: RequestLine; o: Observed; s: number }> => {
        const s = this.io.mono() - t0;
        return { l, o: await this.ask(worker, l), s };
      };
      let done = false;
      let secondStored = 0;
      const second = (async () => {
        const out: { l: RequestLine; o: Observed; s: number }[] = [];
        for (const l of supply) {
          if (done) break;
          const x = await timed(l);
          out.push(x);
          if (x.o.status === 200 && observedFromRowStore(x.o)) secondStored += 1;
          await this.io.sleep(SECOND_CLIENT_EVERY_MS);
        }
        return out;
      })();
      const short = () => secondStored < SECOND_FROM_ROW_STORE_MIN;
      let sent: Promise<{ l: RequestLine; o: Observed; s: number }[]>;
      if (n === OVER_LIMIT_BURST) sent = this.overLimit(fixed, more, timed);
      else if (n === APP_BURST) {
        const byApp = new Map<number, { fixed: RequestLine[]; more: RequestLine[] }>();
        for (const l of [...fixed, ...more]) {
          const r = roleOf(l);
          const mine = byApp.get(r.app as number) ?? { fixed: [], more: [] };
          (r.more ? mine.more : mine.fixed).push(l);
          byApp.set(r.app as number, mine);
        }
        sent = Promise.all([...byApp.values()].map((a) => withinLimit(a.fixed, timed, a.more, short))).then((xs) => xs.flat());
      } else sent = withinLimit(fixed, timed, more, short);
      const answered = await sent;
      done = true;
      const looked = await second;
      const records: RunLine[] = [];
      for (const x of [...answered, ...looked]) records.push(await this.askedRecord(x.l, x.o, { burst_at: burstAt, started_ms: x.s }));
      await this.writeAll(records);
    }
  }

  // The over-limit client: its fixed lines at once; then at each answer, until one is a
  // refusal, more lines of its supply while fewer of its requests wait (sent, not answered,
  // past its CLIENT_IN_FLIGHT) than `overLimitWaiting` of its rate of answers. Ends when every
  // request sent has its answer.
  async overLimit<T extends { o: Observed }>(fixed: readonly RequestLine[], more: readonly RequestLine[], timed: (l: RequestLine) => Promise<T>): Promise<T[]> {
    const t0 = this.io.mono();
    const answered: T[] = [];
    const answeredAt: number[] = [];
    const pending: Promise<void>[] = [];
    let sent = 0;
    let next = 0;
    let refused = false;
    const send = (l: RequestLine): void => {
      sent += 1;
      pending.push(
        timed(l).then((x) => {
          answered.push(x);
          answeredAt.push(this.io.mono());
          if (x.o.status === 429) refused = true;
          if (!refused) topUp();
        }),
      );
    };
    const topUp = (): void => {
      const now = this.io.mono();
      const overall = answered.length / Math.max(0.001, (now - t0) / 1000);
      const recent = answeredAt.filter((t) => now - t <= RATE_WINDOW_MS).length / (RATE_WINDOW_MS / 1000);
      const target = overLimitWaiting(Math.max(overall, now - t0 >= RATE_WINDOW_MS ? recent : 0));
      while (next < more.length && sent - answered.length - CLIENT_IN_FLIGHT < target) send(more[next++]);
    };
    for (const l of fixed) send(l);
    // Every request sent has its answer, those sent while waiting included.
    for (let i = 0; i < pending.length; i++) await pending[i];
    return answered;
  }

  async idle(lines: RequestLine[]): Promise<void> {
    for (let i = 0; i < lines.length; i++) {
      if (i > 0 && i % 2 === 0) await this.pause(IDLE_PAUSE_MS);
      await this.recordWorkerOnly(lines[i], await this.ask(this.args.worker as string, lines[i]));
    }
  }

  // The publish part alone: watching until one publish has been seen opening and committing.
  async publishPart(): Promise<void> {
    while (this.publishesSeen() === 0) {
      await this.watchPublish(PUBLISH_WAIT_EVERY_MS);
      await this.io.sleep(PUBLISH_WAIT_EVERY_MS);
    }
  }
}

function isRunLine(r: RunLine | StopLine): r is RunLine {
  return "class" in r;
}

const seconds = (ms: number): string => `${(ms / 1000).toFixed(2)} s`;

// An answer the row store made: at the test address its timing headers come with every answer
// read from the row store (routes.ts `fromStore`), and the cache takes them off every answer
// it gives (cache.ts `answerCached`). An answer from the cache never reached the row store.
export function fromRowStore(r: RunLine): boolean {
  return r.b.headers.some(([k]) => k.toLowerCase() === "x-row-store-rows-read");
}
// Of each group of answers judged by time, the share that must come from the row store; and
// the fewest lookups of the second client from the row store in each burst, which the
// bursting client and the app clients keep each burst going for (`bursts`).
export const FROM_ROW_STORE_SHARE = 0.9;
export const SECOND_FROM_ROW_STORE_MIN = 5;

/**
 * The bursts part judged (the synthetic test document, "The pass condition", item 5): its
 * run records, the part's generated lines, and whether the part was asked. A burst holds
 * when every rule of item 5 for it holds; the burst's latest start is judged (a burst asked
 * again on a resume). A refusal of a client within its limits is never a success, however
 * fast; an answer from the cache is not judged by its time.
 */
export function judgeBursts(records: readonly RunLine[], generated: readonly RequestLine[], asked: boolean): { holds: number; failures: string[]; report: string[] } {
  const failures: string[] = [];
  const report: string[] = [];
  if (!asked) return { holds: 0, failures, report };
  const stated = new Map(generated.filter((l) => l.status !== undefined).map((l) => [l.id, l.status as number]));
  const role = (r: { id: string }) => burstRole(lineIndex(r));
  const latest = new Map<number, string>();
  for (const r of records) {
    const n = role(r).burst;
    if ((r.burst_at ?? "") >= (latest.get(n) ?? "")) latest.set(n, r.burst_at ?? "");
  }
  const end = (r: RunLine): number => (r.started_ms ?? 0) + r.b.end_ms;
  let holds = 0;
  for (let n = 0; n < BURSTS; n++) {
    const name = n < PAGE_BURSTS ? `page burst ${n + 1}` : n === APP_BURST ? "the app burst" : "the over-limit burst";
    const mine = records.filter((r) => role(r).burst === n && (r.burst_at ?? "") === (latest.get(n) ?? ""));
    const own = mine.filter((r) => role(r).client !== "second");
    const looked = mine.filter((r) => role(r).client === "second");
    // Every fixed own line must be asked; a line of an own client's supply is asked by the
    // burst's own measure, and judged like the rest when it is.
    const fixedIds = new Set(generated.filter((l) => role(l).burst === n && role(l).client !== "second" && role(l).more === undefined).map((l) => l.id));
    const ownExpected = fixedIds.size;
    const fixedAsked = own.filter((r) => fixedIds.has(r.id)).length;
    const problems: string[] = [];
    const refusedNote = (status: number) => (status === 429 ? " (refused within its limits)" : "");
    if (fixedAsked < ownExpected) problems.push(`${ownExpected - fixedAsked} of its ${ownExpected} own requests not asked`);
    let ownText: string;
    if (n === OVER_LIMIT_BURST) {
      const other = own.filter((r) => r.b.status !== 200 && r.b.status !== 429);
      const refusals = own.filter((r) => r.b.status === 429);
      for (const r of other) problems.push(`the over-limit client's ${r.id} answered ${r.b.status}, neither 200 nor 429`);
      if (refusals.length === 0) {
        problems.push(`no request of the over-limit client was refused (${own.length} sent, at most ${OVER_LIMIT_MOST}, half its budget)`);
      }
      for (const r of refusals.filter((x) => x.b.end_ms < QUEUE_WAIT_MS)) {
        problems.push(`the over-limit client's ${r.id} was refused after ${seconds(r.b.end_ms)}, before its ${seconds(QUEUE_WAIT_MS)} in the limits' queue`);
      }
      const answered = own.filter((r) => r.b.status === 200).map((r) => r.b.end_ms);
      const waits = refusals.map((r) => r.b.end_ms);
      ownText =
        `over-limit client ${own.length} requests (${fixedAsked} at once, ${own.length - fixedAsked} more as its answers came), ${answered.length} × 200 ` +
        `(median ${answered.length === 0 ? "-" : seconds(median(answered))}, max ${answered.length === 0 ? "-" : seconds(Math.max(...answered))}, not judged), ` +
        `${refusals.length} × 429${refusals.length === 0 ? "" : ` after ${seconds(Math.min(...waits))} to ${seconds(Math.max(...waits))}`}`;
    } else {
      const who = n === APP_BURST ? "an app client's" : "the bursting client's";
      const wrong = own.filter((r) => r.b.status !== stated.get(r.id));
      for (const r of wrong) problems.push(`${who} ${r.id} answered ${r.b.status}, not ${stated.get(r.id)}${refusedNote(r.b.status)}`);
      // Every answer of its stated status is judged by its time, from the cache or not (a
      // cached answer can wait on the publish number); and of each kind, pages and ordinary
      // requests, the share from the row store is held, so the row store's load is what
      // the times show.
      const judged = own.filter((r) => r.b.status === stated.get(r.id));
      for (const [kind, bulk] of [["bulk pages", true], ["ordinary requests", false]] as const) {
        // Of the fixed lines, or of those asked when the supply added more.
        const expectedKind = Math.max(
          generated.filter((l) => fixedIds.has(l.id) && isBulk(l) === bulk).length,
          own.filter((r) => r.bulk === bulk).length,
        );
        if (expectedKind === 0) continue;
        const stored = judged.filter((r) => r.bulk === bulk && fromRowStore(r)).length;
        const needed = Math.ceil(FROM_ROW_STORE_SHARE * expectedKind);
        if (stored < needed) problems.push(`only ${stored} of its ${expectedKind} ${kind} came from the row store; at least ${needed} are needed to judge`);
      }
      const pages = judged.filter((r) => r.bulk);
      const slow = pages.filter((r) => r.b.end_ms > BULK_MS);
      if (slow.length > 0) problems.push(`${slow.length} of the bulk pages over ${seconds(BULK_MS)}, the slowest ${seconds(Math.max(...slow.map((r) => r.b.end_ms)))}`);
      const small = judged.filter((r) => !r.bulk).map((r) => r.b.end_ms);
      const smallP99 = small.length === 0 ? 0 : percentile(small, 99);
      if (smallP99 > ORDINARY_MS) problems.push(`the ordinary requests' 99th ${seconds(smallP99)}, over ${seconds(ORDINARY_MS)}`);
      const ms = pages.map((r) => r.b.end_ms);
      ownText =
        (n === APP_BURST ? `app clients ${own.length} requests, each client within its limit of ${CLIENT_IN_FLIGHT} in flight` : `bursting client ${own.length} pages within its limit of ${CLIENT_IN_FLIGHT} in flight`) +
        `, ${own.length - wrong.length} as stated, ${own.filter(fromRowStore).length} from the row store, pages median ${ms.length === 0 ? "-" : seconds(median(ms))}, max ${ms.length === 0 ? "-" : seconds(Math.max(...ms))}, ${slow.length} over ${seconds(BULK_MS)}` +
        (n === APP_BURST ? `, ordinary 99th ${small.length === 0 ? "-" : seconds(smallP99)}` : "");
    }
    // The second client, beside every burst.
    const wrongLook = looked.filter((r) => r.b.status !== stated.get(r.id));
    for (const r of wrongLook) problems.push(`the second client's ${r.id} answered ${r.b.status}, not ${stated.get(r.id)}${refusedNote(r.b.status)}`);
    // Every lookup of its stated status is judged, from the cache or not; the share from the
    // row store is held. The second client asks one at a time, so a stall of any length is
    // one lookup: its slowest is judged against the 2 s line (a 99th percentile over the 100
    // to 400 lookups of a burst would leave out the slowest one to four), the 99th printed.
    const judgedLook = looked.filter((r) => r.b.status === stated.get(r.id));
    const storedLook = judgedLook.filter(fromRowStore).length;
    const neededLook = Math.max(SECOND_FROM_ROW_STORE_MIN, Math.ceil(FROM_ROW_STORE_SHARE * looked.length));
    if (storedLook < neededLook) problems.push(`only ${storedLook} of the second client's ${looked.length} lookups came from the row store; at least ${neededLook} are needed to judge`);
    const lookMs = judgedLook.map((r) => r.b.end_ms);
    const lookP99 = lookMs.length === 0 ? 0 : percentile(lookMs, 99);
    const lookMax = lookMs.length === 0 ? 0 : Math.max(...lookMs);
    if (lookMax > ORDINARY_MS) problems.push(`the second client's slowest lookup ${seconds(lookMax)}, over ${seconds(ORDINARY_MS)} (99th ${seconds(lookP99)})`);
    const ownEnd = own.length === 0 ? 0 : Math.max(...own.map(end));
    const lookEnd = looked.length === 0 ? -Infinity : Math.max(...looked.map(end));
    if (own.length > 0 && lookEnd + SECOND_CLIENT_EVERY_MS < ownEnd) {
      problems.push(`the second client's last lookup ended at ${looked.length === 0 ? "-" : seconds(lookEnd)}, before the burst's last answer at ${seconds(ownEnd)}`);
    }
    for (const p of problems) failures.push(`${name}: ${p}`);
    if (problems.length === 0) holds += 1;
    report.push(
      `bursts: ${name}: ${ownText}; second client ${looked.length} lookups, ${storedLook} from the row store, max ${lookMs.length === 0 ? "-" : seconds(lookMax)}, 99th ${lookMs.length === 0 ? "-" : seconds(lookP99)}, ` +
        `${looked.filter((r) => r.b.status === 429).length} refused, the last ending at ${looked.length === 0 ? "-" : seconds(lookEnd)} of ${seconds(ownEnd)}; ${problems.length === 0 ? "holds" : "does not hold"}`,
    );
  }
  return { holds, failures, report };
}

// The verdict and the summary line (the synthetic test document, "The pass condition").
export function summarise(
  records: readonly (RunLine | StopLine)[],
  lines: readonly RequestLine[],
  parts: readonly PartName[],
): { line: string; pass: boolean; failures: string[]; report: string[] } {
  const runLines = records.filter(isRunLine);
  // The last record of an id holds (a resumed walk writes its pages again).
  const byId = new Map<string, RunLine>();
  for (const r of runLines) byId.set(r.id, r);
  const judged = [...byId.values()].filter((r) => r.class !== "asked");
  const count = (k: string) => judged.filter((r) => r.class === k).length;
  const unstable = judged.filter((r) => r.class === "unstable");
  const legacy = judged.filter((r) => r.part === "http-legacy");
  const legacyEqual = legacy.filter((r) => r.class === "equal" || r.class === "ties").length;
  const askedAgain = judged.filter((r) => r.again !== undefined).length;
  const stops = records.filter((r) => !isRunLine(r)).length;
  const failures: string[] = [];

  if (count("worker_defect") > 0) failures.push(`${count("worker_defect")} Worker defects`);
  if (unstable.some((r) => r.evidence === undefined)) failures.push("an unstable line without evidence");
  if (judged.some((r) => r.class === "server_defect" && r.signature === undefined)) failures.push("a server defect with no signature");
  if (legacyEqual !== legacy.length) failures.push(`${legacy.length - legacyEqual} lines of the legacy slice differ`);

  const both = [...byId.values()].filter((r) => r.sides === "both" && r.part !== "publish");
  // A refusal is never within a line, however fast: these clients are within their limits.
  const within = (r: RunLine) => r.b.status !== 0 && r.b.status !== 429 && r.b.end_ms <= (r.bulk ? BULK_MS : ORDINARY_MS);
  const ordinary = both.filter((r) => !r.bulk).map((r) => r.b.end_ms);
  const bulk = both.filter((r) => r.bulk).map((r) => r.b.end_ms);
  if (ordinary.length > 0 && percentile(ordinary, 99) > ORDINARY_MS) failures.push(`ordinary p99 ${percentile(ordinary, 99)} ms`);
  if (bulk.length > 0 && percentile(bulk, 99) > BULK_MS) failures.push(`bulk p99 ${percentile(bulk, 99)} ms`);

  const bursts = parts.includes("bursts") ? BURSTS : 0;
  // Every record of the part, not the last of an id: a burst asked again is judged by its latest start.
  const judgedBursts = judgeBursts(runLines.filter((r) => r.part === "bursts"), lines.filter((l) => l.part === "bursts"), bursts > 0);
  failures.push(...judgedBursts.failures);
  const idle = [...byId.values()].filter((r) => r.part === "idle");
  if (!idle.every(within)) failures.push("an idle answer over its line");

  const publishes = new Set(runLines.filter((r) => r.publish !== undefined).map((r) => r.publish));
  if (parts.includes("publish")) {
    if (publishes.size === 0) failures.push("no publish seen");
    const during = [...byId.values()].filter((r) => r.part === "publish");
    // Each answer is held to the status its generated line states (404 for a lettered team).
    const stated = new Map(lines.filter((l) => l.part === "publish").map((l) => [l.id, l.status]));
    const expected = (r: RunLine): number => {
      const status = stated.get(r.id.split("@")[0]);
      if (status === undefined) throw new Error(`synthetic-test: ${r.id} is no line of the publish part that states its status`);
      return status;
    };
    // A read after the commit within the cache's bound may give the previous publish's answer
    // (`unstable` with the evidence of the publish); the read once the bound has passed may not.
    const withinBound = (r: RunLine) => r.class === "unstable" && r.evidence === "publish" && r.after_commit_ms !== undefined && r.after_commit_ms < IN_FORCE_MAX_AGE_MS;
    if (!during.every((r) => (r.class === "asked" || r.class === "equal" || r.class === "ties" || withinBound(r)) && r.b.status === expected(r) && within(r))) {
      failures.push("a publish's answer not its expected status within its line, or its read after the commit not the new publish's by the cache's bound");
    }
  }
  // The second client's lines and the own clients' supplies: those a burst did not need are not asked.
  const supply = (l: RequestLine) => {
    if (l.part !== "bursts") return false;
    const r = burstRole(lineIndex(l));
    return r.client === "second" || r.more === true;
  };
  const unfinished = lines.filter((l) => parts.includes(l.part) && l.part !== "publish" && !supply(l) && !byId.has(l.id));
  if (unfinished.length > 0) failures.push(`${unfinished.length} lines not asked, from ${unfinished[0].id}`);

  const pass = failures.length === 0;
  const line =
    `synthetic-test: ${judged.length} lines, ${count("equal")} equal, ${count("ties")} equal under ties, ` +
    `${count("order_undefined")} order undefined at the server, ${count("server_defect")} server defect, ` +
    `${unstable.length} unstable (${unstable.filter((r) => r.evidence === "publish").length} publish, ` +
    `${unstable.filter((r) => r.evidence === "server_varies").length} server varies), ${count("worker_defect")} Worker defect; ` +
    `${askedAgain} asked again; legacy ${legacyEqual}/${legacy.length} equal; bursts ${judgedBursts.holds}/${bursts} hold; publishes ${publishes.size} seen; stops ${stops}; verdict ${pass ? "pass" : "fail"}`;
  return { line, pass, failures, report: judgedBursts.report };
}

function utcStamp(ms: number): string {
  return new Date(ms).toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
}

const SCHEMA = schemaJson as unknown as Schema;

/** The run's exit status: 0 when the verdict is pass, 1 otherwise. */
export async function run(argv: string[], io: RunnerIo): Promise<number> {
  const args = parseArgs(argv);
  if (args.mode === "fixture-lines") {
    const catalogue = JSON.parse(await io.readFile(FIXTURE_CATALOGUE)) as Catalogue;
    const lines = generate("fixture", catalogue, SCHEMA);
    await io.writeFile(FIXTURE_LINES, lines.map((l) => JSON.stringify(l)).join("\n") + "\n");
    io.print(`synthetic-test: ${lines.length} fixture lines written to ${FIXTURE_LINES}`);
    return 0;
  }
  if (args.mode === "make-catalogue") {
    const catalogue = await makeCatalogue(args.server as string, io);
    await io.writeFile(args.catalogue as string, JSON.stringify(catalogue, null, 2) + "\n");
    io.print(`synthetic-test: catalogue written to ${args.catalogue}`);
    return 0;
  }
  const catalogue = JSON.parse(await io.readFile(args.catalogue as string)) as Catalogue;
  if (args.mode === "count") {
    const lines = generate("production", catalogue, SCHEMA);
    const counts = partCounts(lines);
    for (const p of PARTS) io.print(`${p} ${counts[p]}`);
    io.print(`synthetic-test: ${lines.length} lines`);
    return 0;
  }
  const parts = args.part === undefined ? PARTS : [args.part];

  // A run's window is fixed at its start and recorded as its run file's first line; a resume
  // keeps to it, so a later reading of the quiet hours cannot move the window under a run.
  let runFile: string;
  const resumed: (RunLine | StopLine)[] = [];
  let recorded: string | undefined;
  let started: string;
  if (args.resume !== undefined) {
    runFile = args.resume;
    let at: string | undefined;
    for (const text of (await io.readFile(runFile)).split("\n")) {
      if (text === "") continue;
      const record = JSON.parse(text) as RunLine | StopLine | WindowLine | OverrideLine;
      if ("window" in record) {
        recorded = record.window;
        at = record.time;
      } else if ("window_overridden" in record) {
        io.print(`synthetic-test: an earlier invocation ran outside the window ${record.window_overridden} PT at ${record.time}: ${record.note}`);
      } else resumed.push(record);
    }
    if (recorded === undefined) throw new Error(`synthetic-test: ${runFile} records no window; a resume keeps to the window its run started in`);
    if (recorded !== args.window) io.print(`synthetic-test: the run's window ${recorded} PT, recorded at its start, holds; --window ${args.window} is not used`);
    args.window = recorded;
    started = at as string;
  } else {
    const probe = await io.fetch(`${(args.worker as string).replace(/\/$/, "")}/v3/`, { headers: { "user-agent": USER_AGENT } });
    await probe.arrayBuffer();
    const release = probe.headers.get("x-statbotics-release");
    if (release === null || !/^[0-9a-f]{40}$/.test(release)) {
      throw new Error(`synthetic-test: the test address's /v3/ carries no x-statbotics-release (${release}); which release would the run test?`);
    }
    runFile = `${RUNS_DIR}/${utcStamp(io.now())}-${release.slice(0, 12)}.jsonl`;
    parseWindow(args.window as string);
    const line: WindowLine = { window: args.window as string, time: new Date(io.now()).toISOString() };
    await io.appendFile(runFile, JSON.stringify(line) + "\n");
    started = line.time;
  }
  // The bursts part's requests are made from the run's start, so a resume asks what its run asked.
  const lines = generate("production", catalogue, SCHEMA, runOf(started));
  parseWindow(args.window as string);
  const override = args["window-override"];
  if (override !== undefined) {
    const line: OverrideLine = { window_overridden: args.window as string, note: override, time: new Date(io.now()).toISOString() };
    await io.appendFile(runFile, JSON.stringify(line) + "\n");
    io.print(`synthetic-test: the window ${args.window} PT is overridden for this invocation, recorded in ${runFile}: ${override}`);
  }
  const window = override === undefined ? parseWindow(args.window as string) : ALL_HOURS;
  const publishLines = lines.filter((l) => l.part === "publish");
  const runner = new Runner(io, args, runFile, window, publishLines);
  runner.resumeFrom(resumed);
  const written = new Set(resumed.filter(isRunLine).map((r) => r.id));
  // The line after the last one written: a walk's pages are written together, after the walk.
  let lastIndex = -1;
  lines.forEach((l, i) => {
    if (written.has(l.id)) lastIndex = i;
  });

  if (parts.includes("publish")) await runner.checkCatalogue(publishLines);
  try {
    for (const part of parts) {
      if (part === "publish") continue;
      // The bursts part is asked burst by burst: a burst not whole in the run file is asked whole.
      const mine = lines.map((l, i) => ({ l, i })).filter(({ l, i }) => l.part === part && (part === "bursts" || i > lastIndex)).map(({ l }) => l);
      if (mine.length === 0) continue;
      if (mine.some((l) => l.sides === "both") && !inWindow(window, io.now())) {
        throw new Stopped(mine[0].id, `${part} asks the server, outside the window ${args.window} PT; not started`);
      }
      if (part === "bursts") await runner.bursts(mine, written);
      else if (part === "idle") await runner.idle(mine);
      else if (part === "http-legacy") for (const l of mine) await runner.legacy(l);
      else {
        for (let i = 0; i < mine.length; ) {
          const l = mine[i];
          if (l.walk !== undefined) {
            const pages = [l];
            while (i + pages.length < mine.length && mine[i + pages.length].walk?.key === l.walk.key) pages.push(mine[i + pages.length]);
            await runner.walk(pages);
            i += pages.length;
          } else {
            if (l.sides === "both") await runner.bothSides(l);
            else await runner.recordWorkerOnly(l, await runner.ask(args.worker as string, l));
            i += 1;
          }
          await runner.watchPublish();
        }
      }
    }
    if (parts.includes("publish")) await runner.publishPart();
  } catch (e) {
    if (!(e instanceof Stopped)) throw e;
    await runner.write({ stop: "synthetic-test", at: e.at, reason: e.reason, time: new Date(io.now()).toISOString() });
    io.print(`synthetic-test: stopped at ${e.at}: ${e.reason}; go on with --resume ${runFile}`);
  }
  const s = summarise(runner.all, lines, parts);
  io.print(`synthetic-test: sort value reads: ${runner.sortReads}; run file ${runFile}`);
  for (const r of s.report) io.print(`synthetic-test: ${r}`);
  for (const f of s.failures) io.print(`synthetic-test: not passed: ${f}`);
  io.print(s.line);
  return s.pass ? 0 : 1;
}

type NodeProcess = { argv: string[]; exitCode?: number };
const proc = (globalThis as { process?: NodeProcess }).process;

async function nodeIo(): Promise<RunnerIo> {
  // Node's modules, named at run time so the Worker's type set (no Node types) checks this file.
  const fs = (await import(/* @vite-ignore */ ["node", "fs/promises"].join(":"))) as {
    readFile: (p: string, e: "utf8") => Promise<string>;
    appendFile: (p: string, t: string) => Promise<void>;
    writeFile: (p: string, t: string) => Promise<void>;
    mkdir: (p: string, o: { recursive: boolean }) => Promise<unknown>;
  };
  const path = (await import(/* @vite-ignore */ ["node", "path"].join(":"))) as {
    resolve: (...p: string[]) => string;
    dirname: (p: string) => string;
  };
  const url = (await import(/* @vite-ignore */ ["node", "url"].join(":"))) as { fileURLToPath: (u: string) => string };
  const child = (await import(/* @vite-ignore */ ["node", "child_process"].join(":"))) as {
    execFile: (
      file: string,
      args: string[],
      opts: { maxBuffer: number },
      cb: (err: Error | null, stdout: string, stderr: string) => void,
    ) => void;
  };
  // Paths on the command line and the run file are the repository's, from its root.
  const root = path.resolve(path.dirname(url.fileURLToPath(import.meta.url)), "..", "..");
  const at = (name: string) => path.resolve(root, name);
  return {
    readFile: (name) => fs.readFile(at(name), "utf8"),
    appendFile: async (name, text) => {
      await fs.mkdir(path.dirname(at(name)), { recursive: true });
      await fs.appendFile(at(name), text);
    },
    writeFile: async (name, text) => {
      await fs.mkdir(path.dirname(at(name)), { recursive: true });
      await fs.writeFile(at(name), text);
    },
    fetch: (input, init) => fetch(input, init),
    print: (line) => console.log(line),
    now: () => Date.now(),
    mono: () => performance.now(),
    sleep: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    secret: (project, name) =>
      new Promise((resolve, reject) => {
        child.execFile(
          "gcloud",
          ["--project", project, "secrets", "versions", "access", "latest", `--secret=${name}`],
          { maxBuffer: 1 << 20 },
          (err, stdout, stderr) => {
            if (err !== null) reject(new Error(`synthetic-test: Google's latest version of ${name} could not be read: ${stderr.trim()}`));
            else resolve(stdout);
          },
        );
      }),
  };
}

// Run as a script (node --import tsx …/synthetic-test.ts …), not when imported by the tests.
if (proc !== undefined && proc.argv[1] !== undefined && proc.argv[1].endsWith("synthetic-test.ts")) {
  proc.exitCode = await run(proc.argv.slice(2), await nodeIo());
}
