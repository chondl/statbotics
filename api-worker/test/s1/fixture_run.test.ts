// The synthetic test's contained run (the synthetic test document, "The contained part"):
// the fixture profile's lines (api-worker/scripts/synthetic/fixture-lines.jsonl, held to the
// generator by generator.test.ts) sent to the API Worker's fetch in the local runtime over
// the API fixture's rows, each classified against the server's app's answer over the same
// fixture (backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64, held to
// backend/scripts/record_synthetic_answers.py by test_synthetic_answers_recorded.py).
// No line may be a Worker defect. Latency is not judged here.
/// <reference types="vite/client" />
import { env, SELF } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { BROWSER_CACHE_TTL_S, browserCached } from "../../src/routes";
import { storeClock } from "../../src/row_store";
import { classify, judgeWalk, type Classification, type Observed, type RequestLine } from "../../src/synthetic";
import type { UpsertRow } from "../../src/types";

// The clock the server's answers were recorded at (record_synthetic_answers.py).
const RECORDED_AT_MS = Date.UTC(2026, 2, 7, 18, 0, 0);
const ORIGIN = "https://api-test-statbotics.popcornpenguins.com";

const texts = import.meta.glob(
  ["../../../backend/tests/data/api_fixture/rows.jsonl.gz.base64", "../../../backend/tests/data/api_fixture/synthetic_answers.jsonl.gz.base64"],
  { query: "?raw", import: "default" },
) as Record<string, () => Promise<string>>;
const linesText = import.meta.glob(["../../scripts/synthetic/fixture-lines.jsonl"], { query: "?raw", import: "default" }) as Record<
  string,
  () => Promise<string>
>;

async function unpack(name: string): Promise<string> {
  const data = texts[`../../../backend/tests/data/api_fixture/${name}`];
  if (data === undefined) throw new Error(`${name} is not in the checkout`);
  const base64 = (await data()).replaceAll("\n", "");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}

type Recorded = { id: string; status: number; headers: [string, string][]; body?: string; same_as?: string };

const TABLE_OF: Record<string, string> = {
  "/v3/matches": "matches",
  "/v3/events": "events",
  "/v3/team_events": "team_events",
  "/v3/team_years": "team_years",
  "/v3/teams": "teams",
  "/v3/years": "year",
};

async function call(path: string, body: unknown): Promise<Record<string, unknown>> {
  const r = await SELF.fetch(`${ORIGIN}/_row-store/main${path}`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.ROW_STORE_TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const text = await r.text();
  if (r.status !== 200) throw new Error(`${path}: ${r.status} ${text}`);
  return JSON.parse(text);
}

const encoder = new TextEncoder();

/**
 * The headers of an in-process answer as the runtime sends them over HTTP. The runtime
 * measures a body it holds and sends its `content-length` with a `GET`'s answer; to a `HEAD`
 * it sends only a length the Worker names itself (routes.ts `jsonFor`). Seen in workerd
 * over HTTP at the phase 3 join (interfaces, "Settled at the phase 3 join"); the synthetic
 * test's HTTP part sees it at Cloudflare.
 */
// A slash redirect's empty body is given as a stream (routes.ts `slashRedirect`), which the
// runtime sends with no stated length.
function asSent(method: string, status: number, headers: Headers, body: Uint8Array): [string, string][] {
  const out = [...headers];
  if (method !== "HEAD" && status !== 307 && !headers.has("content-length")) out.push(["content-length", String(body.length)]);
  return out;
}

/**
 * An in-process answer of the server's app as a client receives it at the API addresses,
 * where Google's front end and Cloudflare shape it (interfaces 16.3; each rule held to real
 * answers by r1/public_answers.test.ts): a slash redirect carries `content-type: text/html`
 * and no length; an answer Cloudflare's cache takes by default carries the zone's browser
 * cache header. (A run of leading slashes, made one before the app, is the recorder's:
 * record_synthetic_answers.py asks the app the path as a client's request reaches it.)
 */
function asReceived(line: RequestLine, a: Observed): Observed {
  let headers = a.headers;
  if (a.status === 307) {
    headers = [...headers.filter(([k]) => k !== "content-length" && k !== "content-type"), ["content-type", "text/html"]];
  }
  if (browserCached(line.method, line.path, a.status) && !headers.some(([k]) => k === "cache-control")) {
    headers = [...headers, ["cache-control", `max-age=${BROWSER_CACHE_TTL_S}`]];
  }
  return { ...a, headers };
}

describe("the synthetic test's fixture run", () => {
  it("the fixture profile's set sent to the API Worker over rows.jsonl classifies with no Worker defect", async () => {
    const rows = (await unpack("rows.jsonl.gz.base64")).split("\n").filter((l) => l !== "");
    const { publish } = await call("/publish", JSON.parse(rows[0]));
    const cols = new Map<string, Map<string, UpsertRow["cols"]>>();
    for (const line of rows.slice(1)) {
      const batch = JSON.parse(line) as { table: string; upserts: UpsertRow[] };
      const table = cols.get(batch.table) ?? new Map();
      for (const u of batch.upserts) table.set(u.k, u.cols);
      cols.set(batch.table, table);
      await call(`/publish/${publish}/rows`, batch);
    }
    await call(`/publish/${publish}/commit`, {});

    const lines = (await linesText["../../scripts/synthetic/fixture-lines.jsonl"]()).split("\n").filter((l) => l !== "").map((l) => JSON.parse(l) as RequestLine);
    const bodies = new Map<string, string>();
    const recorded = new Map<string, Observed>();
    for (const text of (await unpack("synthetic_answers.jsonl.gz.base64")).split("\n")) {
      if (text === "") continue;
      const r = JSON.parse(text) as Recorded;
      const body = r.body ?? bodies.get(r.same_as as string);
      if (body === undefined) throw new Error(`synthetic_answers.jsonl: ${r.id} names no earlier body`);
      bodies.set(r.id, body);
      recorded.set(r.id, { status: r.status, headers: r.headers, body: encoder.encode(body), headersMs: 0, endMs: 0, host: "testserver" });
    }
    expect(recorded.size).toBe(lines.length);

    const sortValuesFor = (line: RequestLine) => {
      const url = new URL(`${ORIGIN}${line.path}?${line.query}`);
      const metric = url.searchParams.getAll("metric").at(-1);
      const table = cols.get(TABLE_OF[url.pathname]);
      if (metric === undefined || table === undefined) return undefined;
      return (key: string) => {
        const c = table.get(key);
        if (c === undefined) return undefined;
        return "cols" in c && metric !== "year" ? JSON.parse(c.cols as string)[metric] : c[metric];
      };
    };

    storeClock.now = () => RECORDED_AT_MS;
    const defects: string[] = [];
    const counts = new Map<string, number>();
    const note = (line: RequestLine, c: Classification) => {
      counts.set(c.kind, (counts.get(c.kind) ?? 0) + 1);
      if (c.kind === "worker_defect") defects.push(`${line.id} ${line.method} ${line.path}?${line.query}: ${c.pointer ?? ""} ${c.detail ?? ""}`.slice(0, 300));
    };
    try {
      const walks = new Map<string, { lines: RequestLine[]; a: Observed[]; b: Observed[] }>();
      for (const line of lines) {
        const r = await SELF.fetch(`${ORIGIN}${line.path}${line.query === "" ? "" : `?${line.query}`}`, {
          method: line.method,
          headers: line.headers,
          redirect: "manual",
        });
        const body = new Uint8Array(await r.arrayBuffer());
        const b: Observed = { status: r.status, headers: asSent(line.method, r.status, r.headers, body), body, headersMs: 0, endMs: 0, host: new URL(ORIGIN).host };
        const a = asReceived(line, recorded.get(line.id) as Observed);
        if (line.walk !== undefined) {
          const w = walks.get(line.walk.key) ?? { lines: [], a: [], b: [] };
          w.lines.push(line);
          w.a.push(a);
          w.b.push(b);
          walks.set(line.walk.key, w);
          continue;
        }
        note(line, classify(line, a, b, sortValuesFor(line)));
      }
      for (const w of walks.values()) {
        const sortValueOf = sortValuesFor(w.lines[0]);
        const whole = judgeWalk(w.lines, w.a, w.b, sortValueOf);
        w.lines.forEach((l, i) => {
          const own = classify(l, w.a[i], w.b[i], sortValueOf);
          note(l, own.kind === "equal" || (own.kind === "ties" && (whole.kind === "equal" || whole.kind === "ties")) ? own : whole);
        });
      }
    } finally {
      storeClock.now = () => Date.now();
    }
    const summary = [...counts.entries()].map(([k, n]) => `${n} ${k}`).join(", ");
    // The data's defects first, then the HTTP part's.
    defects.sort((x, y) => Number(x.startsWith("http/")) - Number(y.startsWith("http/")));
    expect(defects.length, `${lines.length} lines: ${summary}; Worker defects:\n${defects.slice(0, 40).join("\n")}`).toBe(0);
  }, 900_000);
});
