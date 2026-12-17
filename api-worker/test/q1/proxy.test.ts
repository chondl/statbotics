// The two proxy Workers' scripts (docs/superpowers/rig/deploy/proxy/), run in the local
// runtime with a stand-in for the parts of the Workers runtime a service-worker script
// reaches through its globals: `addEventListener`, `fetch`, the secret `COPY_TOKEN` and
// the clock. `crypto.subtle`, `Response`, `Headers` and `URL` are the runtime's own.
// Each script is filled here as deploy.sh fills it (its `__NAME__` placeholders);
// test_proxy_scripts.py holds deploy.sh's fill to the same names.
import { describe, expect, it } from "vitest";

const sources = import.meta.glob("../../../docs/superpowers/rig/deploy/proxy/*.js", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

function source(name: "primary" | "legacy"): string {
  const text = sources[`../../../docs/superpowers/rig/deploy/proxy/${name}.js`];
  if (text === undefined) throw new Error(`proxy/${name}.js is missing`);
  return text;
}

const API_DOMAIN = "api-statbotics.popcornpenguins.com";
const LEGACY_API_DOMAIN = "api-statbotics.iterativerefinement.com";
const LEGACY_FRONTEND_DOMAIN = "statbotics.iterativerefinement.com";
const FRONTEND_DOMAIN = "statbotics.popcornpenguins.com";
const API_HOST = "statbotics-api-abc123-uc.a.run.app";
const TEST_ADDRESS = "api-test-statbotics.popcornpenguins.com";
const TOKEN = "copy-token-for-tests";

function fill(text: string, values: Record<string, string>): string {
  let out = text;
  for (const [name, value] of Object.entries(values)) out = out.split(`__${name}__`).join(value);
  const left = out.match(/__[A-Z_]+__/g);
  if (left) throw new Error(`placeholders left unfilled: ${left.join(", ")}`);
  return out;
}

type Call = { url: string; init: RequestInit | Request | undefined };
type FetchStub = (url: string, init: RequestInit | Request | undefined) => Promise<Response>;

type Proxy = {
  // The client's answer, and the promises the script handed to waitUntil.
  ask(url: string, init?: RequestInit): Promise<{ answer: Response; background: Promise<unknown>[] }>;
  calls: Call[];
};

function load(
  name: "primary" | "legacy",
  opts: {
    copy: "0" | "1";
    server: FetchStub;
    worker?: FetchStub;
    // The routing switch (phase 3), "statbotics-proxy" unless given.
    servedBy?: string;
    // Stands in for the primary API address, which the legacy proxy forwards to.
    primary?: FetchStub;
    token?: string | undefined;
    clock?: number[];
    // Stands in for the runtime's DigestStream (a hash made to fail).
    digestStream?: typeof crypto.DigestStream;
  },
): Proxy {
  const text = fill(source(name), {
    API_DOMAIN,
    LEGACY_API_DOMAIN,
    LEGACY_FRONTEND_DOMAIN,
    FRONTEND_DOMAIN,
    API_HOST,
    TEST_ADDRESS,
    REDIRECT_STATUS: "301",
    COPY_REQUESTS: opts.copy,
    SERVED_BY: opts.servedBy ?? "statbotics-proxy",
  });
  const calls: Call[] = [];
  let handler: ((e: unknown) => void) | undefined;
  const addEventListener = (type: string, fn: (e: unknown) => void) => {
    if (type !== "fetch") throw new Error(`unexpected listener ${type}`);
    handler = fn;
  };
  const fetchStub = (input: string, init?: RequestInit | Request) => {
    const url = String(input);
    calls.push({ url, init });
    if (new URL(url).hostname === TEST_ADDRESS) {
      if (!opts.worker) throw new Error("no copy expected");
      return opts.worker(url, init);
    }
    if (new URL(url).hostname === API_DOMAIN) {
      if (!opts.primary) throw new Error("no forward to the primary API address expected");
      return opts.primary(url, init);
    }
    return opts.server(url, init);
  };
  const ticks = opts.clock ? [...opts.clock] : undefined;
  const clock = {
    now: () => {
      if (!ticks) return Date.now();
      const t = ticks.shift();
      if (t === undefined) throw new Error("the test's clock ran out");
      return t;
    },
  };
  const globals: Record<string, unknown> = { addEventListener, fetch: fetchStub, Date: clock };
  if (opts.digestStream) globals.crypto = { subtle: crypto.subtle, DigestStream: opts.digestStream };
  if ("token" in opts) {
    if (opts.token !== undefined) globals.COPY_TOKEN = opts.token;
  } else {
    globals.COPY_TOKEN = TOKEN;
  }
  // A secret of a service-worker script is a global; an unset one is no binding at all,
  // so reading it is a ReferenceError, as in the runtime.
  const names = Object.keys(globals);
  new Function(...names, text)(...names.map((n) => globals[n]));
  if (!handler) throw new Error("the script added no fetch listener");
  const run = handler;
  return {
    calls,
    async ask(url: string, init?: RequestInit) {
      const background: Promise<unknown>[] = [];
      let answered: Promise<Response> | undefined;
      run({
        request: new Request(url, init),
        respondWith: (p: Promise<Response>) => {
          answered = Promise.resolve(p);
        },
        waitUntil: (p: Promise<unknown>) => {
          // Kept for the test to inspect; a rejection here stands for an exception of the
          // proxy's waitUntil, which the runtime reports.
          p.catch(() => undefined);
          background.push(p);
        },
      });
      if (!answered) throw new Error("the script did not respond");
      return { answer: await answered, background };
    },
  };
}

const BODY = JSON.stringify([{ team: 254, year: 2026, epa: 61.5, name: "Cheesy Poofs ✓" }]);

function serverAnswer(body = BODY, status = 200): FetchStub {
  return async () =>
    new Response(body, { status, headers: { "content-type": "application/json", "x-origin": "server" } });
}

async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

// A server answer of `chunks` chunks of `size` bytes, made only as its reader pulls them
// (no chunk is made ahead), counting how many the proxy has taken.
function paged(chunks: number, size: number, seed = 0) {
  let made = 0;
  const chunkOf = (i: number) => new Uint8Array(size).fill((seed * 31 + i) % 251);
  const body = new ReadableStream<Uint8Array>(
    {
      pull(controller) {
        if (made === chunks) {
          controller.close();
          return;
        }
        controller.enqueue(chunkOf(made));
        made += 1;
      },
    },
    { highWaterMark: 0 },
  );
  return {
    response: new Response(body, { status: 200, headers: { "content-type": "application/json" } }),
    sent: () => made,
    async sha256(): Promise<string> {
      const all = new Uint8Array(chunks * size);
      for (let i = 0; i < chunks; i++) all.set(chunkOf(i), i * size);
      const digest = await crypto.subtle.digest("SHA-256", all);
      return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
    },
  };
}

function headersOf(call: Call): Headers {
  const init = call.init;
  if (init instanceof Request) return init.headers;
  return new Headers(init?.headers);
}

const CLIENT = {
  "cf-connecting-ip": "203.0.113.7",
  "user-agent": "statbotics-client/1.0",
};

for (const name of ["primary", "legacy"] as const) {
  const address = name === "primary" ? API_DOMAIN : LEGACY_API_DOMAIN;
  const base = `https://${address}`;

  describe(`proxy/${name}.js`, () => {
    it("the client's answer is the server's, byte for byte, returned before the copy completes", async () => {
      const copyAnswer = deferred<Response>();
      const proxy = load(name, { copy: "1", server: serverAnswer(), worker: () => copyAnswer.promise });
      const { answer, background } = await proxy.ask(`${base}/v3/team_years?team=254&limit=10`, { headers: CLIENT });
      expect(answer.status).toBe(200);
      expect(answer.headers.get("x-origin")).toBe("server");
      expect(answer.headers.get("content-type")).toBe("application/json");
      expect(await answer.text()).toBe(BODY);
      // The server was asked at its own address, with the client's request as it came.
      expect(proxy.calls[0].url).toBe(`https://${API_HOST}/v3/team_years?team=254&limit=10`);
      // The copy is still waiting on the API Worker's answer.
      expect(background.length).toBe(1);
      let settled = false;
      background[0].then(() => (settled = true));
      await Promise.resolve();
      expect(settled).toBe(false);
      copyAnswer.resolve(new Response("[]", { status: 200 }));
      await background[0];
      expect(settled).toBe(true);
    });

    it("a copy that throws or hangs leaves the answer and its timing unchanged", async () => {
      for (const worker of [
        async () => {
          throw new Error("API Worker unreachable");
        },
        () => new Promise<Response>(() => undefined),
      ] as FetchStub[]) {
        const proxy = load(name, { copy: "1", server: serverAnswer(), worker });
        const { answer, background } = await proxy.ask(`${base}/v3/event/2026casj`, { headers: CLIENT });
        expect(answer.status).toBe(200);
        expect(await answer.text()).toBe(BODY);
        expect(background.length).toBe(1);
      }
      // A copy that throws is an exception of the proxy's waitUntil, not swallowed.
      const proxy = load(name, {
        copy: "1",
        server: serverAnswer(),
        worker: async () => {
          throw new Error("API Worker unreachable");
        },
      });
      const { answer, background } = await proxy.ask(`${base}/v3/event/2026casj`, { headers: CLIENT });
      // The copy is sent once the client has read the whole answer.
      expect(await answer.text()).toBe(BODY);
      await expect(background[0]).rejects.toThrow("API Worker unreachable");
    });

    it("a copy the API Worker refuses for its token is an exception of waitUntil", async () => {
      const proxy = load(name, {
        copy: "1",
        server: serverAnswer(),
        worker: async () => new Response('{"detail":"Not authenticated"}', { status: 401 }),
      });
      const { answer, background } = await proxy.ask(`${base}/v3/teams`, { headers: CLIENT });
      expect(await answer.text()).toBe(BODY);
      await expect(background[0]).rejects.toThrow(/401/);
    });

    it("a copy with no COPY_TOKEN set fails in waitUntil, naming it, and the answer is the server's", async () => {
      for (const token of [undefined, ""]) {
        const proxy = load(name, { copy: "1", server: serverAnswer(), worker: serverAnswer(), token });
        const { answer, background } = await proxy.ask(`${base}/v3/teams`, { headers: CLIENT });
        expect(await answer.text()).toBe(BODY);
        await expect(background[0]).rejects.toThrow(/COPY_TOKEN/);
        expect(proxy.calls.length).toBe(1);
      }
    });

    it("requests under /v3/data/ and /v3/site/update_curr_year, and every method but GET, are not copied", async () => {
      const proxy = load(name, { copy: "1", server: serverAnswer(), worker: serverAnswer() });
      const asks: [string, RequestInit][] = [
        [`${base}/v3/data/failures`, { headers: CLIENT }],
        [`${base}/v3/data/update_curr_year?partial=true`, { headers: CLIENT }],
        [`${base}/v3/site/update_curr_year`, { headers: CLIENT }],
        [`${base}/v3/teams`, { method: "HEAD", headers: CLIENT }],
        [`${base}/v3/teams`, { method: "OPTIONS", headers: CLIENT }],
        [`${base}/v3/teams`, { method: "POST", headers: CLIENT, body: "{}" }],
      ];
      for (const [url, init] of asks) {
        const { answer, background } = await proxy.ask(url, init);
        expect(answer.status, url).toBe(200);
        expect(background, `${init.method ?? "GET"} ${url}`).toEqual([]);
      }
      expect(proxy.calls.every((c) => new URL(c.url).hostname === API_HOST)).toBe(true);
      // A neighbour of the excluded paths is copied.
      const { background } = await proxy.ask(`${base}/v3/site/upcoming_matches?limit=5`, { headers: CLIENT });
      expect(background.length).toBe(1);
    });

    it("the copy carries the client's address, user agent, the address asked, and the server's status, SHA-256 and time", async () => {
      const body = '{"detail":"Not Found"}';
      const proxy = load(name, {
        copy: "1",
        server: serverAnswer(body, 404),
        worker: async () => new Response("{}", { status: 404 }),
        clock: [1_000, 1_042],
      });
      const { answer, background } = await proxy.ask(`${base}/v3/team/99999?x=%20y&x=2`, { headers: CLIENT });
      expect(answer.status).toBe(404);
      expect(await answer.text()).toBe(body);
      await background[0];
      const copy = proxy.calls[1];
      expect(copy.url).toBe(`https://${TEST_ADDRESS}/v3/team/99999?x=%20y&x=2`);
      const method = copy.init instanceof Request ? copy.init.method : (copy.init?.method ?? "GET");
      expect(method).toBe("GET");
      const h = headersOf(copy);
      expect(h.get("x-statbotics-copy-token")).toBe(TOKEN);
      expect(h.get("x-statbotics-client-ip")).toBe("203.0.113.7");
      expect(h.get("x-statbotics-client-ua")).toBe("statbotics-client/1.0");
      expect(h.get("x-statbotics-address")).toBe(address);
      expect(h.get("x-statbotics-server-status")).toBe("404");
      expect(h.get("x-statbotics-server-sha256")).toBe(await sha256Hex(body));
      expect(h.get("x-statbotics-server-ms")).toBe("42");
    });

    it("a client with no user agent is copied with an empty one, and one with no address fails the copy", async () => {
      const proxy = load(name, { copy: "1", server: serverAnswer(), worker: async () => new Response("[]") });
      const first = await proxy.ask(`${base}/v3/teams`, { headers: { "cf-connecting-ip": "203.0.113.8" } });
      expect(await first.answer.text()).toBe(BODY);
      await first.background[0];
      expect(headersOf(proxy.calls[1]).get("x-statbotics-client-ua")).toBe("");
      const second = await proxy.ask(`${base}/v3/teams`, { headers: { "user-agent": "x" } });
      expect(await second.answer.text()).toBe(BODY);
      await expect(second.background[0]).rejects.toThrow(/CF-Connecting-IP/);
    });

    it("an x-statbotics-* header sent by the client is not passed into the copy", async () => {
      const proxy = load(name, { copy: "1", server: serverAnswer(), worker: async () => new Response("[]") });
      const { answer, background } = await proxy.ask(`${base}/v3/teams`, {
        headers: {
          ...CLIENT,
          // The primary proxy copies no request carrying a copy token (shown below).
          ...(name === "legacy" ? { "x-statbotics-copy-token": "forged" } : {}),
          "x-statbotics-client-ip": "198.51.100.1",
          "x-statbotics-client-ua": "forged-agent",
          "x-statbotics-address": "forged.example",
          "x-statbotics-server-sha256": "0".repeat(64),
          "x-statbotics-extra": "forged",
          authorization: "Bearer client-secret",
          cookie: "a=b",
        },
      });
      expect(await answer.text()).toBe(BODY);
      await background[0];
      const h = headersOf(proxy.calls[1]);
      expect(h.get("x-statbotics-copy-token")).toBe(TOKEN);
      expect(h.get("x-statbotics-client-ip")).toBe("203.0.113.7");
      expect(h.get("x-statbotics-client-ua")).toBe("statbotics-client/1.0");
      expect(h.get("x-statbotics-address")).toBe(address);
      expect(h.get("x-statbotics-server-sha256")).toBe(await sha256Hex(BODY));
      expect(h.get("x-statbotics-extra")).toBeNull();
      expect(h.get("authorization")).toBeNull();
      expect(h.get("cookie")).toBeNull();
      // The legacy proxy asks the server with the client's request as it came; the primary
      // proxy drops every x-statbotics-* header first (phase 3) and keeps the others.
      const server = proxy.calls[0].init as Request;
      expect(server.headers.get("x-statbotics-extra")).toBe(name === "legacy" ? "forged" : null);
      expect(server.headers.get("cookie")).toBe("a=b");
    });

    it("with COPY_REQUESTS 0 nothing is copied", async () => {
      const proxy = load(name, { copy: "0", server: serverAnswer() });
      const { answer, background } = await proxy.ask(`${base}/v3/teams`, { headers: CLIENT });
      expect(await answer.text()).toBe(BODY);
      expect(background).toEqual([]);
      expect(proxy.calls.length).toBe(1);
    });

    it("with COPY_REQUESTS 0 the client gets the very answer the server's fetch returned, as before the copy existed", async () => {
      const served = new Response(BODY, { status: 200, headers: { "content-type": "application/json", "content-length": "77" } });
      const proxy = load(name, { copy: "0", server: async () => served });
      const { answer, background } = await proxy.ask(`${base}/v3/team_years?limit=1000`, { headers: CLIENT });
      expect(answer).toBe(served);
      expect(background).toEqual([]);
    });

    it("a copied answer reaches the client chunk by chunk as the server sends it, and the server is read no faster than the client reads", async () => {
      const page = paged(8, 64 * 1024);
      const proxy = load(name, { copy: "1", server: async () => page.response, worker: async () => new Response("[]") });
      const { answer, background } = await proxy.ask(`${base}/v3/matches?year=2026&limit=1000`, { headers: CLIENT });
      const reader = answer.body!.getReader();
      // The first chunk arrives before the server has sent the second: nothing waits for
      // the whole answer.
      const first = await reader.read();
      expect(first.value!.byteLength).toBe(64 * 1024);
      let read = 1;
      expect(page.sent()).toBeLessThanOrEqual(read + 2);
      for (;;) {
        const { done } = await reader.read();
        if (done) break;
        read += 1;
        // The proxy holds no more than the chunk in hand and the one the stream reads ahead.
        expect(page.sent()).toBeLessThanOrEqual(read + 2);
      }
      expect(read).toBe(8);
      await background[0];
      expect(headersOf(proxy.calls[1]).get("x-statbotics-server-sha256")).toBe(await page.sha256());
    });

    it("33 bulk pages copied at once are each whole, each copy's SHA-256 is its page's, and no proxy reads ahead of its client", async () => {
      const pages = Array.from({ length: 33 }, (_, i) => paged(16, 64 * 1024, i));
      let next = 0;
      const proxy = load(name, {
        copy: "1",
        server: async () => pages[next++].response,
        worker: async () => new Response("[]"),
      });
      const asked = await Promise.all(
        pages.map(() => proxy.ask(`${base}/v3/matches?year=2026&limit=1000`, { headers: CLIENT })),
      );
      const readers = asked.map((a) => a.answer.body!.getReader());
      const lengths = new Array<number>(pages.length).fill(0);
      let ahead = 0;
      // The clients read in turn, one chunk each, as slow clients on one isolate would.
      for (let round = 0; round <= 16; round++) {
        await Promise.all(
          readers.map(async (r, i) => {
            const { done, value } = await r.read();
            if (!done) lengths[i] += value!.byteLength;
            ahead = Math.max(ahead, pages[i].sent() - (round + 1));
          }),
        );
      }
      expect(lengths).toEqual(new Array(pages.length).fill(16 * 64 * 1024));
      expect(ahead).toBeLessThanOrEqual(2);
      await Promise.all(asked.map((a) => a.background[0]));
      const sent = proxy.calls.filter((c) => new URL(c.url).hostname === TEST_ADDRESS).map((c) => headersOf(c).get("x-statbotics-server-sha256"));
      expect(new Set(sent)).toEqual(new Set(await Promise.all(pages.map((p) => p.sha256()))));
    });

    it("a client that stops reading before the end leaves no copy and nothing reported", async () => {
      const page = paged(8, 1024);
      const proxy = load(name, { copy: "1", server: async () => page.response, worker: async () => new Response("[]") });
      const { answer, background } = await proxy.ask(`${base}/v3/matches?year=2026`, { headers: CLIENT });
      const reader = answer.body!.getReader();
      await reader.read();
      await reader.cancel("client went away");
      await expect(background[0]).resolves.toBeUndefined();
      expect(proxy.calls.length).toBe(1);
    });

    it("a hash that fails leaves the client's answer whole and abandons the copy with an exception of waitUntil", async () => {
      // The hash's third write fails.
      class FailingDigest extends crypto.DigestStream {
        constructor(algorithm: string) {
          super(algorithm);
          let writes = 0;
          const writer = super.getWriter();
          this.getWriter = () =>
            ({
              write: (chunk: Uint8Array) => {
                writes += 1;
                if (writes === 3) return Promise.reject(new Error("hash broke"));
                return writer.write(chunk);
              },
              close: () => writer.close(),
            }) as unknown as WritableStreamDefaultWriter;
        }
      }
      const page = paged(16, 64 * 1024);
      const proxy = load(name, {
        copy: "1",
        server: async () => page.response,
        worker: async () => new Response("[]"),
        digestStream: FailingDigest as unknown as typeof crypto.DigestStream,
      });
      const { answer, background } = await proxy.ask(`${base}/v3/matches?year=2026&limit=1000`, { headers: CLIENT });
      const bytes = new Uint8Array(await answer.arrayBuffer());
      expect(bytes.byteLength).toBe(16 * 64 * 1024);
      await expect(background[0]).rejects.toThrow(/hash failed.*hash broke/);
      expect(proxy.calls.length).toBe(1);
    });

    it("a hash that cannot be made leaves the client's answer whole", async () => {
      class NoDigest {
        constructor() {
          throw new Error("no digest here");
        }
      }
      const proxy = load(name, {
        copy: "1",
        server: serverAnswer(),
        worker: async () => new Response("[]"),
        digestStream: NoDigest as unknown as typeof crypto.DigestStream,
      });
      const { answer, background } = await proxy.ask(`${base}/v3/teams`, { headers: CLIENT });
      expect(await answer.text()).toBe(BODY);
      await expect(background[0]).rejects.toThrow(/hash failed.*no digest here/);
    });

    it("a server stream that fails part way breaks the client's answer there, as with copying off, and is reported", async () => {
      let n = 0;
      const broken = new ReadableStream<Uint8Array>({
        pull(controller) {
          n += 1;
          if (n === 3) controller.error(new Error("server went away"));
          else controller.enqueue(new Uint8Array(1024));
        },
      });
      const proxy = load(name, {
        copy: "1",
        server: async () => new Response(broken, { status: 200 }),
        worker: async () => new Response("[]"),
      });
      const { answer, background } = await proxy.ask(`${base}/v3/matches?year=2026`, { headers: CLIENT });
      await expect(answer.arrayBuffer()).rejects.toThrow();
      await expect(background[0]).rejects.toThrow(/server went away/);
    });

    it("an address the map does not name is 404 and neither forwarded nor copied", async () => {
      const proxy = load(name, { copy: "1", server: serverAnswer(), worker: serverAnswer() });
      const { answer, background } = await proxy.ask("https://other.example/v3/teams", { headers: CLIENT });
      expect(answer.status).toBe(404);
      expect(background).toEqual([]);
      expect(proxy.calls).toEqual([]);
    });
  });
}

describe("proxy/legacy.js", () => {
  it("the legacy script still redirects the legacy site's host", async () => {
    const proxy = load("legacy", { copy: "1", server: serverAnswer(), worker: serverAnswer() });
    const { answer, background } = await proxy.ask(`https://${LEGACY_FRONTEND_DOMAIN}/team/254?tab=2026`, {
      headers: CLIENT,
    });
    expect(answer.status).toBe(301);
    expect(answer.headers.get("location")).toBe(`https://${FRONTEND_DOMAIN}/team/254?tab=2026`);
    expect(background).toEqual([]);
    expect(proxy.calls).toEqual([]);
  });
});

describe("proxy/primary.js", () => {
  it("does not redirect the legacy site's host", async () => {
    const proxy = load("primary", { copy: "1", server: serverAnswer(), worker: serverAnswer() });
    const { answer } = await proxy.ask(`https://${LEGACY_FRONTEND_DOMAIN}/team/254`, { headers: CLIENT });
    expect(answer.status).toBe(404);
    expect(proxy.calls).toEqual([]);
  });

  it("drops every x-statbotics-* header before asking the server and copies no request that carries the copy token", async () => {
    const proxy = load("primary", { copy: "1", server: serverAnswer(), worker: serverAnswer() });
    const { answer, background } = await proxy.ask(`https://${API_DOMAIN}/v3/teams?limit=2`, {
      headers: {
        ...CLIENT,
        "x-statbotics-copy-token": TOKEN,
        "x-statbotics-client-ip": "198.51.100.1",
        "x-statbotics-client-ua": "a-client/2",
        "x-statbotics-address": LEGACY_API_DOMAIN,
        "X-Statbotics-Other": "x",
      },
    });
    expect(answer.status).toBe(200);
    expect(await answer.text()).toBe(BODY);
    expect(background).toEqual([]);
    expect(proxy.calls.length).toBe(1);
    const server = proxy.calls[0].init as Request;
    expect([...server.headers.keys()].filter((k) => k.startsWith("x-statbotics-"))).toEqual([]);
    expect(server.headers.get("user-agent")).toBe("statbotics-client/1.0");
    expect(proxy.calls[0].url).toBe(`https://${API_HOST}/v3/teams?limit=2`);
  });
});

// Phase 3: the routing switch and the forward (interfaces 16.4).
describe("proxy/legacy.js, the routing switch", () => {
  const LEGACY = `https://${LEGACY_API_DOMAIN}`;
  const primaryAnswer: FetchStub = async () =>
    new Response('{"from":"primary"}', { status: 200, headers: { "content-type": "application/json", "x-origin": "primary" } });

  it("with statbotics-api-worker every request, any method, is sent to the primary API address with the copy token, the client's address and user agent and the legacy address, and nothing is copied", async () => {
    for (const method of ["GET", "HEAD", "OPTIONS", "POST", "DELETE"]) {
      const proxy = load("legacy", { copy: "1", servedBy: "statbotics-api-worker", server: serverAnswer(), worker: serverAnswer(), primary: primaryAnswer });
      const init: RequestInit = {
        method,
        headers: {
          ...CLIENT,
          origin: "https://example.org",
          "x-statbotics-copy-token": "forged",
          "x-statbotics-client-ip": "198.51.100.1",
          "x-statbotics-server-status": "200",
        },
      };
      if (method === "POST") init.body = '{"a":1}';
      const { answer, background } = await proxy.ask(`${LEGACY}/v3/team_years?team=254&x=%20y`, init);
      expect(answer.status, method).toBe(200);
      expect(answer.headers.get("x-origin")).toBe("primary");
      expect(background).toEqual([]);
      expect(proxy.calls.length).toBe(1);
      const call = proxy.calls[0];
      expect(call.url).toBe(`https://${API_DOMAIN}/v3/team_years?team=254&x=%20y`);
      const init2 = call.init as RequestInit;
      expect(init2.method).toBe(method);
      expect(init2.redirect).toBe("manual");
      const h = headersOf(call);
      expect(h.get("x-statbotics-copy-token")).toBe(TOKEN);
      expect(h.get("x-statbotics-client-ip")).toBe("203.0.113.7");
      expect(h.get("x-statbotics-client-ua")).toBe("statbotics-client/1.0");
      expect(h.get("x-statbotics-address")).toBe(LEGACY_API_DOMAIN);
      // The client's own headers pass, its x-statbotics-* headers and host do not.
      expect(h.get("origin")).toBe("https://example.org");
      expect(h.get("user-agent")).toBe("statbotics-client/1.0");
      expect(h.get("x-statbotics-server-status")).toBeNull();
      expect(h.get("host")).toBeNull();
      if (method === "POST") expect(await new Response(init2.body).text()).toBe('{"a":1}');
    }
  });

  it("a forwarded answer is returned as it comes, a redirect included, and a client with no user agent is forwarded with an empty one", async () => {
    const redirect = new Response(null, { status: 307, headers: { location: `https://${LEGACY_API_DOMAIN}/v3/years?limit=1` } });
    const proxy = load("legacy", { copy: "0", servedBy: "statbotics-api-worker", server: serverAnswer(), primary: async () => redirect });
    const { answer } = await proxy.ask(`${LEGACY}/v3/years/?limit=1`, { headers: { "cf-connecting-ip": "203.0.113.8" } });
    expect(answer).toBe(redirect);
    expect(headersOf(proxy.calls[0]).get("x-statbotics-client-ua")).toBe("");
  });

  it("with statbotics-proxy it answers from the server's own address and copies as in phase 2", async () => {
    const proxy = load("legacy", { copy: "1", servedBy: "statbotics-proxy", server: serverAnswer(), worker: async () => new Response("[]") });
    const { answer, background } = await proxy.ask(`${LEGACY}/v3/teams`, { headers: CLIENT });
    expect(await answer.text()).toBe(BODY);
    await background[0];
    expect(proxy.calls.map((c) => new URL(c.url).hostname)).toEqual([API_HOST, TEST_ADDRESS]);
  });

  it("the legacy site's redirect is the same under both values", async () => {
    for (const servedBy of ["statbotics-proxy", "statbotics-api-worker"]) {
      const proxy = load("legacy", { copy: "1", servedBy, server: serverAnswer() });
      const { answer } = await proxy.ask(`https://${LEGACY_FRONTEND_DOMAIN}/teams?x=1`, { headers: CLIENT });
      expect(answer.status).toBe(301);
      expect(answer.headers.get("location")).toBe(`https://${FRONTEND_DOMAIN}/teams?x=1`);
      expect(proxy.calls).toEqual([]);
    }
  });

  it("a legacy proxy holding no copy token, with the switch at the API Worker, answers 500 naming the missing secret and forwards nothing", async () => {
    for (const token of [undefined, ""]) {
      const proxy = load("legacy", { copy: "1", servedBy: "statbotics-api-worker", server: serverAnswer(), primary: primaryAnswer, token });
      const { answer, background } = await proxy.ask(`${LEGACY}/v3/teams`, { headers: CLIENT });
      expect(answer.status).toBe(500);
      expect(await answer.json()).toEqual({ detail: "the legacy proxy holds no COPY_TOKEN" });
      expect(background).toEqual([]);
      expect(proxy.calls).toEqual([]);
    }
  });

  it("a routing switch other than the two Workers' names does not load", () => {
    expect(() => load("legacy", { copy: "0", servedBy: "statbotics-site", server: serverAnswer() })).toThrow(/SERVED_BY/);
  });

  it("under either value, a request carrying the forward-test headers with a valid token is forwarded to the target it names, and one with a wrong token is answered as any request", async () => {
    const testAnswer: FetchStub = async () => new Response('{"from":"test"}', { status: 200 });
    for (const servedBy of ["statbotics-proxy", "statbotics-api-worker"]) {
      for (const [target, host] of [["primary", API_DOMAIN], ["test", TEST_ADDRESS]] as const) {
        const proxy = load("legacy", { copy: "1", servedBy, server: serverAnswer(), worker: testAnswer, primary: primaryAnswer });
        const { answer, background } = await proxy.ask(`${LEGACY}/v3/team/254`, {
          method: "HEAD",
          headers: { ...CLIENT, "x-statbotics-forward-test": TOKEN, "x-statbotics-forward-target": target },
        });
        expect(answer.status).toBe(200);
        expect(background).toEqual([]);
        expect(proxy.calls.map((c) => c.url)).toEqual([`https://${host}/v3/team/254`]);
        const h = headersOf(proxy.calls[0]);
        expect((proxy.calls[0].init as RequestInit).method).toBe("HEAD");
        expect(h.get("x-statbotics-forward-test")).toBeNull();
        expect(h.get("x-statbotics-forward-target")).toBeNull();
        expect(h.get("x-statbotics-copy-token")).toBe(TOKEN);
        expect(h.get("x-statbotics-address")).toBe(LEGACY_API_DOMAIN);
        expect(h.get("x-statbotics-client-ua")).toBe("statbotics-client/1.0");
      }
      // A wrong token, a missing target and an unknown one: answered as any request.
      for (const headers of <Record<string, string>[]>[
        { "x-statbotics-forward-test": "wrong-token", "x-statbotics-forward-target": "test" },
        { "x-statbotics-forward-test": TOKEN },
        { "x-statbotics-forward-test": TOKEN, "x-statbotics-forward-target": "server" },
      ]) {
        const proxy = load("legacy", { copy: "0", servedBy, server: serverAnswer(), worker: testAnswer, primary: primaryAnswer });
        const { answer } = await proxy.ask(`${LEGACY}/v3/team/254`, { headers: { ...CLIENT, ...headers } });
        expect(answer.status).toBe(200);
        const host = new URL(proxy.calls[0].url).hostname;
        expect(host, `${servedBy} ${JSON.stringify(headers)}`).toBe(servedBy === "statbotics-proxy" ? API_HOST : API_DOMAIN);
        if (servedBy === "statbotics-api-worker") {
          // A plain forwarded request: the forward-test headers are not passed on.
          expect(headersOf(proxy.calls[0]).get("x-statbotics-forward-test")).toBeNull();
        }
      }
    }
  });

  it("a test forward with no copy token on the proxy is answered as any request", async () => {
    const proxy = load("legacy", { copy: "0", servedBy: "statbotics-proxy", server: serverAnswer(), token: undefined });
    const { answer } = await proxy.ask(`${LEGACY}/v3/team/254`, {
      headers: { ...CLIENT, "x-statbotics-forward-test": "", "x-statbotics-forward-target": "test" },
    });
    expect(await answer.text()).toBe(BODY);
    expect(new URL(proxy.calls[0].url).hostname).toBe(API_HOST);
  });
});
