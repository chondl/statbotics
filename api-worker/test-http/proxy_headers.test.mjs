// What a client reads from a proxy over HTTP, with copying off and on (the copying proxies'
// guarantee: with copying on, a client receives exactly what it receives with copying off:
// status, every header including Content-Length, the same bytes). It shows what the suite's
// in-runtime tests (test/q1/proxy.test.ts) cannot: a header the runtime sets or drops only
// when it writes the answer to the network, as it drops Content-Length from a stream of no
// known length. Each script runs in the local Workers runtime (Miniflare) at the
// compatibility date of wrangler.toml, the date the rig uploads it with; the server and the
// API Worker are stood in for by the runtime's outbound service, so nothing leaves the
// machine, and Cloudflare's request metadata is the runtime's fixed stand-in (`cf: false`).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, describe, it } from "node:test";
import { convertV4MiniflareOptions, Miniflare, Response } from "miniflare";

const HERE = new URL(".", import.meta.url);
const DEPLOY = new URL("../../docs/superpowers/rig/deploy/", HERE);
const DATE = /^compatibility_date\s*=\s*"([0-9-]+)"/m.exec(readFileSync(new URL("../wrangler.toml", HERE), "utf8"))[1];

const API_HOST = "statbotics-api-abc123-uc.a.run.app";
const TEST_ADDRESS = "api-test-statbotics.popcornpenguins.com";
const ADDRESSES = { primary: "api-statbotics.popcornpenguins.com", legacy: "api-statbotics.iterativerefinement.com" };

function filled(name, copy, servedBy = "statbotics-proxy") {
  const values = {
    SERVED_BY: servedBy,
    API_DOMAIN: ADDRESSES.primary,
    LEGACY_API_DOMAIN: ADDRESSES.legacy,
    LEGACY_FRONTEND_DOMAIN: "statbotics.iterativerefinement.com",
    FRONTEND_DOMAIN: "statbotics.popcornpenguins.com",
    REDIRECT_STATUS: "301",
    API_HOST,
    TEST_ADDRESS,
    COPY_REQUESTS: copy,
  };
  let text = readFileSync(new URL(`proxy/${name}.js`, DEPLOY), "utf8");
  for (const [k, v] of Object.entries(values)) text = text.split(`__${k}__`).join(v);
  return text;
}

const JSON_HEADERS = { "content-type": "application/json", "x-origin": "server" };
const BULK = JSON.stringify(Array.from({ length: 3000 }, (_, i) => ({ key: `2026m_${i}`, epa: i / 7 })));

// The server's answers, one per kind of answer the API gives.
function server(request) {
  const path = new URL(request.url).pathname;
  const head = request.method === "HEAD";
  const answer = (body, status, headers = JSON_HEADERS) => new Response(head ? null : body, { status, headers: { ...headers, "content-length": String(Buffer.byteLength(body)) } });
  if (path === "/v3/team/254") return answer('{"team":254,"name":"The Cheesy Poofs"}', 200);
  if (path === "/v3/matches") return answer(BULK, 200);
  if (path === "/v3/team/99999") return answer('{"detail":"Team not found"}', 404);
  if (path === "/v3/teams") return answer('{"detail":[{"loc":["query","limit"],"msg":"bad"}]}', 422);
  if (path === "/v3/old") return new Response(null, { status: 307, headers: { location: "https://example.invalid/v3/new" } });
  if (path === "/v3/broken") return answer("Internal Server Error", 502, { "content-type": "text/plain" });
  throw new Error(`no stand-in answer for ${path}`);
}

const PATHS = ["/v3/team/254", "/v3/matches?year=2026&limit=1000", "/v3/team/99999", "/v3/teams?limit=0", "/v3/old", "/v3/broken"];

async function start(name, copy, copies, servedBy = "statbotics-proxy") {
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      cf: false,
      script: filled(name, copy, servedBy),
      modules: false,
      compatibilityDate: DATE,
      bindings: { COPY_TOKEN: "copy-token-for-tests" },
      outboundService: (request) => {
        if (new URL(request.url).hostname === TEST_ADDRESS) {
          copies.push(request.url);
          return new Response("[]");
        }
        return server(request);
      },
    }),
  );
  await mf.ready;
  return mf;
}

async function read(mf, address, path, method) {
  const r = await mf.dispatchFetch(`https://${address}${path}`, {
    method,
    redirect: "manual",
    // A client that asks for no compression (a command-line tool's default): the case where
    // the server's Content-Length reaches the client.
    headers: { "cf-connecting-ip": "203.0.113.7", "user-agent": "client/1.0", "accept-encoding": "identity" },
  });
  const headers = [...r.headers.entries()].filter(([k]) => k !== "date").sort();
  return { status: r.status, headers, body: Buffer.from(await r.arrayBuffer()).toString("base64") };
}

for (const name of ["primary", "legacy"]) {
  describe(`proxy/${name}.js over HTTP`, () => {
    const copiesOn = [];
    let off;
    let on;
    before(async () => {
      off = await start(name, "0", []);
      on = await start(name, "1", copiesOn);
    });
    after(async () => {
      await off.dispose();
      await on.dispose();
    });

    it("every kind of answer reaches the client with the same status, headers and bytes with copying on as off", async () => {
      for (const method of ["GET", "HEAD"]) {
        for (const path of PATHS) {
          const a = await read(off, ADDRESSES[name], path, method);
          const b = await read(on, ADDRESSES[name], path, method);
          assert.deepEqual(b, a, `${method} ${path}`);
          if (method === "GET" && path !== "/v3/old") {
            assert.ok(a.headers.some(([k]) => k === "content-length"), `${path}: the server's Content-Length reaches the client ${JSON.stringify(a.headers)}`);
          }
        }
      }
      // The copies were made (one per GET with a body, sent after the answer).
      for (let i = 0; i < 50 && copiesOn.length < PATHS.length; i++) await new Promise((r) => setTimeout(r, 20));
      assert.equal(copiesOn.length, PATHS.length);
    });
  });
}

// Phase 3: with the routing switch at the API Worker the legacy proxy forwards every request
// to the primary API address (stood in for by the same server answers). What its client
// reads over HTTP is what the primary address answered: status, every header, the same bytes.
describe("proxy/legacy.js forwarding over HTTP", () => {
  let primary;
  let legacy;
  before(async () => {
    primary = await start("primary", "0", []);
    legacy = await start("legacy", "0", [], "statbotics-api-worker");
  });
  after(async () => {
    await primary.dispose();
    await legacy.dispose();
  });

  it("every kind of answer reaches the legacy address's client as the primary address answered it", async () => {
    for (const method of ["GET", "HEAD"]) {
      for (const path of PATHS) {
        const a = await read(primary, ADDRESSES.primary, path, method);
        const b = await read(legacy, ADDRESSES.legacy, path, method);
        assert.deepEqual(b, a, `${method} ${path}`);
      }
    }
  });
});
