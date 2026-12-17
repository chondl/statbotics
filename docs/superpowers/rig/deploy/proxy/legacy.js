// The legacy zone's Worker `statbotics-proxy`, in the legacy account. It redirects the
// site's legacy address to the primary site (path and query kept, REDIRECT_STATUS 301,
// or 302 for a staged cutover) and proxies the legacy API address to the server's
// run.app origin, for API clients that may not follow redirects.
//
// The copy (the server on Cloudflare, phase 2), as in primary.js: with COPY_REQUESTS "1",
// a GET to the API address that is not one of the pipeline's own calls is answered with
// the server's answer as it is with copying off (status, every header, Content-Length
// included, the same bytes, streamed: passedThrough) and, in event.waitUntil once the
// client has read the whole answer, sent again to the API Worker at the test address with
// the server's status, SHA-256 and time and the client's address and user agent. Nothing
// in the copy can change, delay, truncate or fail the client's answer; a copy that fails
// is an exception of waitUntil, which this account's log export sends to Sentry.
//
// The routing switch (the server on Cloudflare, phase 3; ship.env's API_ADDRESSES_SERVED_BY,
// written in as SERVED_BY): with `statbotics-proxy` the legacy API address is answered as
// above; with `statbotics-api-worker` every request to it, any method, is a forwarded
// request: sent on to the primary API address (FORWARD_TO) with its method, path, query,
// body and headers, `host` and every `x-statbotics-*` header the client sent left out, and
// the copy token, the client's address and user agent and the legacy address added, so the
// API Worker counts the client and not this proxy. Its answer is returned as it comes, and
// nothing is copied. With no COPY_TOKEN it answers 500 naming the secret and forwards
// nothing.
//
// The test forward, under either value: a request carrying `x-statbotics-forward-test:
// <COPY_TOKEN>` and `x-statbotics-forward-target: primary` or `test` is forwarded the same
// way to the primary API address or to the test address (`make legacy-forward-check`). One
// with a wrong token, or no target, is answered as any request.
//
// deploy.sh fills each placeholder below (a capitalised name between double underscores)
// and uploads the script with the compatibility date of api-worker/wrangler.toml, the
// date api-worker/test/q1/proxy.test.ts runs it at. The secret COPY_TOKEN is a binding of
// the Worker (`make copy-token`), a global of this script.
const REDIRECT_HOST = "__LEGACY_FRONTEND_DOMAIN__";
const REDIRECT_TO = "https://__FRONTEND_DOMAIN__";
const REDIRECT_STATUS = __REDIRECT_STATUS__;
const MAP = {
  "__LEGACY_API_DOMAIN__": "__API_HOST__",
};
const COPY_REQUESTS = "__COPY_REQUESTS__";
const COPY_TO = "https://__TEST_ADDRESS__";
const SERVED_BY = "__SERVED_BY__";
const FORWARD_TO = "https://__API_DOMAIN__";
if (SERVED_BY !== "statbotics-proxy" && SERVED_BY !== "statbotics-api-worker") {
  throw new Error(`the routing switch SERVED_BY is '${SERVED_BY}', not statbotics-proxy or statbotics-api-worker`);
}

addEventListener("fetch", (event) => event.respondWith(handle(event)));

async function handle(event) {
  const request = event.request;
  const url = new URL(request.url);
  if (url.hostname === REDIRECT_HOST) {
    return Response.redirect(REDIRECT_TO + url.pathname + url.search, REDIRECT_STATUS);
  }
  const address = url.hostname;
  const origin = MAP[address];
  if (!origin) return new Response("Not found", { status: 404 });
  const target = await forwardTestTarget(request);
  if (target !== null) return forward(request, url, address, target);
  if (SERVED_BY === "statbotics-api-worker") return forward(request, url, address, FORWARD_TO);
  url.hostname = origin; url.protocol = "https:"; url.port = "";
  const started = Date.now();
  const answer = await fetch(url.toString(), request);
  if (!copied(request, url)) return answer;
  const serverMs = Date.now() - started;
  const passing = passedThrough(answer);
  event.waitUntil(copy(request, url, address, answer.status, passing.digest, serverMs));
  return passing.response;
}

// The client's answer, passed through as the server sends it. Each chunk is written to the
// client first and handed to the hash after, so the hash can neither delay nor break the
// client's stream; the proxy reads the server no faster than the client reads, so it never
// holds an answer whole. An answer the server sent with Content-Length and no
// Content-Encoding goes through a FixedLengthStream of that length, so the client gets the
// header as with copying off (a stream made in the script has no length of its own; with
// Content-Encoding the header counts the encoded bytes, which the runtime sends without a
// length either way). `digest` resolves with the answer's SHA-256 once the client has the
// whole answer, with null when the client stopped reading first (no copy), and rejects
// when the hash failed (the client's answer is whole) or the server's stream failed (the
// client's answer breaks there, as it would with copying off).
function passedThrough(answer) {
  if (answer.body === null) {
    const hash = new crypto.DigestStream("SHA-256");
    return { response: answer, digest: hash.getWriter().close().then(() => hash.digest) };
  }
  const length = answer.headers.get("content-length");
  const fixed = length !== null && /^[0-9]+$/.test(length) && answer.headers.get("content-encoding") === null;
  const { readable, writable } = fixed ? new FixedLengthStream(Number(length)) : new TransformStream();
  return { response: new Response(readable, answer), digest: pump(answer.body.getReader(), writable.getWriter()) };
}

async function pump(server, client) {
  let fault = null;
  let hash = null;
  let hashing = null;
  try {
    hash = new crypto.DigestStream("SHA-256");
    hashing = hash.getWriter();
  } catch (e) {
    fault = e;
  }
  for (;;) {
    let part;
    try {
      part = await server.read();
    } catch (e) {
      // The server's stream failed: the client's breaks at the same place.
      client.abort(e).catch(() => undefined);
      throw e;
    }
    if (part.done) break;
    try {
      await client.write(part.value);
    } catch {
      // The client stopped reading: an ordinary end, with no copy and nothing reported.
      server.cancel().catch(() => undefined);
      return null;
    }
    if (fault === null) {
      try {
        hashing.write(part.value).catch((e) => {
          if (fault === null) fault = e;
        });
      } catch (e) {
        fault = e;
      }
    }
  }
  await client.close();
  if (fault === null) {
    try {
      await hashing.close();
      return await hash.digest;
    } catch (e) {
      fault = e;
    }
  }
  throw new Error(`copy: the answer's hash failed, so no copy was sent (${fault})`);
}

// The pipeline's own calls (/v3/data/…, /v3/site/update_curr_year) and every method but
// GET are not copied.
function copied(request, url) {
  return COPY_REQUESTS === "1" && request.method === "GET" &&
    !url.pathname.startsWith("/v3/data/") && url.pathname !== "/v3/site/update_curr_year";
}

// The copy is built afresh: only these headers, none of the client's passed through.
// It waits first for the client to have read the whole answer, so the digest's outcome is
// always awaited.
async function copy(request, url, address, status, hashed, serverMs) {
  const digest = await hashed;
  if (digest === null) return;
  if (typeof COPY_TOKEN !== "string" || COPY_TOKEN === "") {
    throw new Error("copy: the Worker's secret COPY_TOKEN is not set");
  }
  const ip = request.headers.get("cf-connecting-ip");
  if (ip === null) throw new Error("copy: the request has no CF-Connecting-IP header");
  const headers = new Headers({
    "x-statbotics-copy-token": COPY_TOKEN,
    "x-statbotics-client-ip": ip,
    // A client that sends no user agent is copied with an empty one, as it asked.
    "x-statbotics-client-ua": request.headers.get("user-agent") === null ? "" : request.headers.get("user-agent"),
    "x-statbotics-address": address,
    "x-statbotics-server-status": String(status),
    "x-statbotics-server-sha256": hex(digest),
    "x-statbotics-server-ms": String(serverMs),
  });
  const reply = await fetch(COPY_TO + url.pathname + url.search, { method: "GET", headers, redirect: "manual" });
  if (reply.body) await reply.body.cancel();
  if (reply.status === 401) throw new Error("copy: the API Worker refused the copy token (401)");
}

function holdsToken() {
  return typeof COPY_TOKEN === "string" && COPY_TOKEN !== "";
}

// The test forward's target address, or null: the forward-test header must equal the copy
// token (compared in constant time, over both values' SHA-256 so their lengths agree) and
// the target must be `primary` or `test`.
async function forwardTestTarget(request) {
  const given = request.headers.get("x-statbotics-forward-test");
  const target = request.headers.get("x-statbotics-forward-target");
  if (given === null || !holdsToken()) return null;
  const to = target === "primary" ? FORWARD_TO : target === "test" ? COPY_TO : null;
  if (to === null) return null;
  const encode = (text) => crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  const [a, b] = await Promise.all([encode(given), encode(COPY_TOKEN)]);
  return crypto.subtle.timingSafeEqual(a, b) ? to : null;
}

// A forwarded request (or a test-forwarded one) to `to`: the client's request, its own
// x-statbotics-* headers and host left out, with the copy token and the client's identity.
async function forward(request, url, address, to) {
  if (!holdsToken()) {
    return new Response(JSON.stringify({ detail: "the legacy proxy holds no COPY_TOKEN" }), {
      status: 500,
      headers: { "content-type": "application/json" },
    });
  }
  const ip = request.headers.get("cf-connecting-ip");
  if (ip === null) throw new Error("forward: the request has no CF-Connecting-IP header");
  const headers = new Headers();
  for (const [name, value] of request.headers) {
    if (name === "host" || name.startsWith("x-statbotics-")) continue;
    headers.append(name, value);
  }
  headers.set("x-statbotics-copy-token", COPY_TOKEN);
  headers.set("x-statbotics-client-ip", ip);
  // A client that sends no user agent is forwarded with an empty one, as it asked.
  headers.set("x-statbotics-client-ua", request.headers.get("user-agent") === null ? "" : request.headers.get("user-agent"));
  headers.set("x-statbotics-address", address);
  return fetch(to + url.pathname + url.search, {
    method: request.method,
    headers,
    body: request.body,
    redirect: "manual",
  });
}

function hex(buffer) {
  return [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
