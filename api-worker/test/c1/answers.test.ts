// The suite's answer comparison (interfaces 9.2): the API fixture's rows are published to
// the row store through the publish protocol, every request of the recorded answers is
// sent to the Worker's fetch, and each answer must be equal under ties to the server's.
//
// The rows are `backend/scripts/make_fixture_rows.py`'s output, kept gzipped as base64
// text (`rows.jsonl.gz.base64`); `backend/tests/test_api_fixture_rows.py` holds them to
// the script.
/// <reference types="vite/client" />
import { env, SELF } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { equalUnderTies } from "../../src/compare";
import { storeClock } from "../../src/row_store";
import type { Answer, UpsertRow } from "../../src/types";

// The clock the server's answers were recorded at (test_api_answers_recorded.py).
const RECORDED_AT_MS = Date.UTC(2026, 2, 7, 18, 0, 0);

const FIXTURE = "../../../backend/tests/data/api_fixture/";
// The recorded answers are kept gzipped as base64 text (about 22 MB as plain text, more
// than the test runtime takes as one module).
// The rows (about 21 MB) are kept the same way.
const texts = import.meta.glob(["../../../backend/tests/data/api_fixture/*.base64"], {
  query: "?raw",
  import: "default",
}) as Record<string, () => Promise<string>>;
const rowsData = texts[`${FIXTURE}rows.jsonl.gz.base64`];
const answersData = texts[`${FIXTURE}answers.jsonl.gz.base64`];

async function unpack(data: () => Promise<string>): Promise<string> {
  const base64 = (await data()).replaceAll("\n", "");
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).text();
}

const answersFile = () => unpack(answersData);
const rowsFile = rowsData === undefined ? undefined : () => unpack(rowsData);

const ORIGIN = "https://api-test-statbotics.popcornpenguins.com";

// The row store's table behind each list route, whose columns give a metric's value.
const TABLE_OF: Record<string, string> = {
  "/v3/matches": "matches",
  "/v3/events": "events",
  "/v3/team_events": "team_events",
  "/v3/team_years": "team_years",
  "/v3/teams": "teams",
  "/v3/years": "year",
};

type Recorded = { request: string; status: number; content_type: string; body?: string; same_as?: string };

export function readAnswers(text: string): { request: string; answer: Answer }[] {
  const bodies = new Map<string, string>();
  return text.split("\n").filter((l) => l !== "").map((line) => {
    const r = JSON.parse(line) as Recorded;
    const body = r.body ?? bodies.get(r.same_as as string);
    if (body === undefined) throw new Error(`answers.jsonl: ${r.request} names no earlier body`);
    bodies.set(r.request, body);
    return { request: r.request, answer: { status: r.status, contentType: r.content_type, body } };
  });
}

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

describe("the answer comparison", () => {
  it("every recorded answer of both request sets is equal under ties to the Worker's", async () => {
    if (rowsFile === undefined) throw new Error("rows.jsonl.gz.base64 is not in the checkout: run backend/scripts/make_fixture_rows.py");
    const lines = (await rowsFile()).split("\n").filter((l) => l !== "");
    const { publish } = await call("/publish", JSON.parse(lines[0]));
    // Each table's columns by key, for a metric's value.
    const cols = new Map<string, Map<string, UpsertRow["cols"]>>();
    for (const line of lines.slice(1)) {
      const batch = JSON.parse(line) as { table: string; upserts: UpsertRow[] };
      const table = cols.get(batch.table) ?? new Map();
      for (const u of batch.upserts) table.set(u.k, u.cols);
      cols.set(batch.table, table);
      await call(`/publish/${publish}/rows`, batch);
    }
    await call(`/publish/${publish}/commit`, {});

    const differences: string[] = [];
    const verdicts = { equal: 0, ties: 0 };
    const answers = readAnswers(await answersFile());
    // The row store answers at the clock the server's answers were recorded at, so the
    // comparison does not depend on the day it runs.
    storeClock.now = () => RECORDED_AT_MS;
    try {
    for (const { request, answer } of answers) {
      const url = new URL(ORIGIN + request);
      const r = await SELF.fetch(url);
      const got: Answer = { status: r.status, contentType: r.headers.get("content-type") ?? "", body: await r.text() };
      const metric = url.searchParams.getAll("metric").at(-1);
      const table = cols.get(TABLE_OF[url.pathname]);
      const sortValueOf = metric === undefined || table === undefined
        ? undefined
        : (key: string) => {
            const c = table.get(key);
            if (c === undefined) return undefined;
            return "cols" in c && metric !== "year" ? JSON.parse(c.cols as string)[metric] : c[metric];
          };
      const verdict = equalUnderTies(url, answer, got, sortValueOf);
      if (verdict.kind === "differ") {
        differences.push(`${request}: ${verdict.pointer ?? ""} server ${verdict.a} worker ${verdict.b}`.slice(0, 400));
      } else {
        verdicts[verdict.kind] += 1;
      }
    }
    } finally {
      storeClock.now = () => Date.now();
    }
    const counted = `${answers.length} answers: ${verdicts.equal} equal, ${verdicts.ties} equal under ties`;
    expect(differences.length, `${counted}, ${differences.length} differ:\n${differences.slice(0, 20).join("\n")}`).toBe(0);
    // Every answer is equal byte for byte: the server orders every list wholly, its ties
    // and its seasons included, in the row store's order (backend/tests/test_list_order.py),
    // and the recorded answers were made on several threads.
    expect(verdicts.ties, counted).toBe(0);
  }, 600_000);
});

describe("reading the recorded answers", () => {
  it("a body kept once is read for every request that names it", () => {
    const text = [
      { request: "/a", status: 200, content_type: "application/json", body: "[]" },
      { request: "/b", status: 200, content_type: "application/json", same_as: "/a" },
    ].map((x) => JSON.stringify(x)).join("\n") + "\n";
    expect(readAnswers(text).map((x) => x.answer.body)).toEqual(["[]", "[]"]);
    expect(() => readAnswers(JSON.stringify({ request: "/c", status: 200, content_type: "x", same_as: "/z" })))
      .toThrow("names no earlier body");
  });

  it("answers.jsonl.gz.base64 is in the checkout and every line of it reads", async () => {
    expect(answersData).toBeDefined();
    const answers = readAnswers(await answersFile());
    expect(answers.length).toBeGreaterThan(2000);
    expect(new Set(answers.map((a) => a.request)).size).toBe(answers.length);
  });
});
