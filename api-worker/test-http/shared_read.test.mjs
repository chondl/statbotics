// A read shared between requests whose maker is gone (src/shared_read.ts). It shows what the
// suite's in-runtime tests cannot: requests that really end, and what the runtime then does
// to the promises they made. The module itself runs in the local Workers runtime (Miniflare)
// at the compatibility date of wrangler.toml; nothing leaves the machine.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { after, before, describe, it } from "node:test";
import { convertV4MiniflareOptions, Miniflare } from "miniflare";

const HERE = new URL(".", import.meta.url);
const DATE = /^compatibility_date\s*=\s*"([0-9-]+)"/m.exec(readFileSync(new URL("../wrangler.toml", HERE), "utf8"))[1];

// Requests share one read as cache.ts does. The read never ends by itself: `/go` ends it.
const SCRIPT = `
import { GONE, share, waitFor } from "./shared_read.js";
let shared = null, reads = 0, go = false, fail = false;
const read = async () => {
  const n = ++reads;
  while (!go) await scheduler.wait(5);
  if (fail) throw new Error("the read failed");
  return "read " + n;
};
const start = () => (shared ??= share(read, (r) => { if (shared === r) shared = null; }));
export default { async fetch(request) {
  const url = new URL(request.url);
  if (url.pathname === "/leave") { start(); return new Response("gone"); }
  if (url.pathname === "/go") { go = true; fail = url.search === "?fail"; return new Response("ok"); }
  if (url.pathname === "/state") return Response.json({ reads, waiting: shared?.waiting ?? 0 });
  try {
    for (;;) {
      const r = start();
      const value = await waitFor(r);
      if (value !== GONE) return new Response(value);
      if (shared === r) shared = null;
    }
  } catch (err) { return new Response(err.message, { status: 500 }); }
} };`;

describe("a shared read whose maker is gone", () => {
  let mf;
  const get = async (path) => {
    const r = await mf.dispatchFetch(`http://worker.invalid${path}`);
    return `${r.status} ${await r.text()}`;
  };
  const until = async (state) => {
    while ((await get("/state")) !== `200 ${JSON.stringify(state)}`) await new Promise((r) => setTimeout(r, 5));
  };
  before(() => (process.env.CLOUDFLARE_CF_FETCH_ENABLED = "false"));
  const fresh = async () => {
    await mf?.dispose();
    mf = new Miniflare(convertV4MiniflareOptions({
      cf: false,
      workers: [{
        name: "shared-read",
        compatibilityDate: DATE,
        modules: [
          { type: "ESModule", path: "main.js", contents: SCRIPT },
          { type: "ESModule", path: "shared_read.js", contents: stripTypeScriptTypes(readFileSync(new URL("../src/shared_read.ts", HERE), "utf8")) },
        ],
      }],
    }));
  };
  after(() => mf?.dispose());

  it("the requests that share it make one of their own, and it is not left behind", async () => {
    await fresh();
    assert.equal(await get("/leave"), "200 gone"); // read 1, whose request has ended
    const sent = [get("/wait"), get("/wait"), get("/wait")];
    await until({ reads: 2, waiting: 3 });
    await get("/go");
    assert.deepEqual(await Promise.all(sent), ["200 read 2", "200 read 2", "200 read 2"]);
    assert.equal(await get("/wait"), "200 read 3");
  });

  it("a read that ends by failing fails each request that shares it, once", async () => {
    await fresh();
    const sent = [get("/wait"), get("/wait")];
    await until({ reads: 1, waiting: 2 });
    await get("/go?fail");
    assert.deepEqual(await Promise.all(sent), ["500 the read failed", "500 the read failed"]);
    assert.equal(await get("/state"), '200 {"reads":1,"waiting":0}');
  });
});
