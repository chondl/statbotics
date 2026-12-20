// The API Worker's answers held to what a client received at the API addresses
// (public_answers.json: real answers through Google's front end and Cloudflare, recorded Sun
// 2026-12-20). The server's app in-process (backend/tests/data/cors_vectors.json) is the
// source for the headers its own middleware gives; for those Google's front end or Cloudflare
// adds or removes on the way to the client (a redirect's content type and length, Cloudflare's
// browser cache header) only a recorded answer is. Each recorded request is asked of the
// Worker at the address it was asked, a request to the legacy API address as the legacy
// proxy forwards it from the cutover on (interfaces 16.4).
import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ALLOWED_HEADERS } from "../../src/synthetic/classify";
import * as lines from "../w1/fake_lines";
import { API_ORIGIN, call, load, reset, row } from "../w1/helpers";
import recorded from "./public_answers.json";

vi.mock("../../src/lines", () => import("../w1/fake_lines"));

type Recorded = {
  address: "primary" | "legacy";
  method: string;
  path: string;
  request_headers: Record<string, string>;
  http: string;
  status: number;
  headers: [string, string][];
  body?: string;
  body_sha256?: string;
  body_length?: number;
  same_as?: string;
};
const ANSWERS = recorded.answers as Recorded[];
const HOSTS = recorded.addresses as Record<Recorded["address"], string>;
// The server's own address as the fixture writes it in a slash redirect's `location`.
const SERVER_IN_LOCATION = "http://server.invalid";
// Answered by Cloudflare itself, over whatever the origin answers: its managed robots.txt (a
// setting of both zones; at the test address the same bytes come over the Worker's 404).
const CLOUDFLARE_ANSWERS = new Set(["/robots.txt"]);
// The passed-through paths, whose answer is the server's (r1/server_paths.test.ts asks them).
const PASSED_THROUGH = new Set(["/info"]);

beforeEach(async () => {
  await reset("main");
  lines.clearLines();
});

async function ask(a: Pick<Recorded, "address" | "method" | "request_headers">, path: string): Promise<Response> {
  const headers = { ...a.request_headers };
  if (a.address === "legacy") {
    Object.assign(headers, {
      "x-statbotics-copy-token": env.COPY_TOKEN as string,
      "x-statbotics-client-ip": "192.0.2.40",
      "x-statbotics-client-ua": "curl/8.5.0",
      "x-statbotics-address": HOSTS.legacy,
    });
  }
  return call(a.method, path, { auth: "none", origin: API_ORIGIN, headers });
}

// Every header outside the synthetic test's allowed list. A `content-length` is the
// runtime's to measure where the answer has a body, so it is compared only where the
// recorded answer has none to measure (a `HEAD`, a redirect). `transfer-encoding` is
// HTTP/1.1's framing of a body of no stated length, which the runtime writes for a body
// given as a stream (the redirect's). An `age` beside `cf-cache-status: HIT` is Cloudflare's
// cache's count of seconds on an answer it held, which the synthetic test does not compare.
function compared(headers: Iterable<[string, string]>, measured: boolean): Record<string, string> {
  const all = [...headers].map(([k, v]) => [k.toLowerCase(), v] as const);
  const hit = all.some(([k, v]) => k === "cf-cache-status" && v === "HIT");
  const out: Record<string, string> = {};
  for (const [n, value] of all) {
    if (ALLOWED_HEADERS.has(n) || n === "connection" || n === "transfer-encoding" || (measured && n === "content-length")) continue;
    if (hit && n === "age") continue;
    out[n] = value;
  }
  return out;
}

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const label = (a: Recorded) => `${a.address} ${a.method} ${a.path} ${JSON.stringify(a.request_headers)} HTTP/${a.http}`;

describe("what a client receives at the API addresses", () => {
  it("the fixture holds the classes it is the source of truth for", () => {
    const has = (pred: (a: Recorded) => boolean) => ANSWERS.some(pred);
    expect(has((a) => a.status === 307 && a.method === "HEAD")).toBe(true);
    expect(has((a) => a.status === 307 && a.http === "1.1")).toBe(true);
    expect(has((a) => a.headers.some(([k]) => k === "cache-control"))).toBe(true);
    expect(has((a) => a.path.startsWith("//"))).toBe(true);
    expect(has((a) => a.address === "legacy")).toBe(true);
  });

  it("each recorded answer is the API Worker's: status, body and every header outside the allowed list", async () => {
    // A publish in force with no rows: the routes read nothing (no recorded answer is a row's).
    await load({});
    for (const a of ANSWERS) {
      if (a.same_as !== undefined || CLOUDFLARE_ANSWERS.has(a.path)) continue;
      const r = await ask(a, a.path);
      const text = await r.text();
      const recordedHasBody = a.method !== "HEAD" && a.status !== 307;
      const want = compared(a.headers, recordedHasBody);
      // The server's redirect names `http://` and its own address, a server defect the
      // synthetic test lists (`redirect-origin`); the Worker names `https://` and the
      // address the client asked (interfaces 16.3).
      if (want.location !== undefined) want.location = want.location.replace(SERVER_IN_LOCATION, `https://${HOSTS[a.address]}`);
      expect([label(a), r.status]).toEqual([label(a), a.status]);
      expect([label(a), compared(r.headers, recordedHasBody)]).toEqual([label(a), want]);
      if (a.body !== undefined) expect([label(a), text]).toEqual([label(a), a.body]);
      else expect([label(a), text.length, await sha256(text)]).toEqual([label(a), a.body_length, a.body_sha256]);
    }
  });

  it("a path with a run of leading slashes is answered as the path with one", async () => {
    const year = (k: string) => row("year", k, `${k}\t${k}`, { year: Number(k), cols: "{}" }, `{"year":${k}}`);
    await load({ year: [year("2023"), year("2024")] });
    for (const a of ANSWERS) {
      if (a.same_as === undefined || PASSED_THROUGH.has(a.same_as)) continue;
      const doubled = await ask(a, a.path);
      const single = await ask(a, a.same_as);
      const [td, ts] = [await doubled.text(), await single.text()];
      expect([label(a), doubled.status, compared(doubled.headers, true), td]).toEqual([label(a), single.status, compared(single.headers, true), ts]);
    }
  });

  it("`/robots.txt` carries the browser cache header Cloudflare gives an origin's answer there", async () => {
    // Cloudflare's managed robots.txt answers 200 with its own bytes over the Worker's 404,
    // keeping the Worker's headers (the test address, Sun 2026-12-20).
    const want = ANSWERS.find((a) => a.path === "/robots.txt" && a.address === "primary") as Recorded;
    const r = await ask(want, want.path);
    expect([r.status, r.headers.get("cache-control")]).toEqual([404, Object.fromEntries(want.headers)["cache-control"]]);
  });
});
